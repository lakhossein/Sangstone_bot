#!/usr/bin/env bash
# Roll back the live Sangstone bot to a saved release.
# Usage: ./rollback.sh <version> [--dry-run]
#   e.g. ./rollback.sh 1.0.0
# Versions live under releases/v<version>/ (code + unit + docs only —
# never secrets/, .env, the live DB, or any token).
# The script stops the service, restores that release's code, restarts
# the service and verifies it is running. --dry-run only checks
# arguments and that the release exists; it changes nothing.
set -euo pipefail
# Resolve the LIVE tree (see deploy.sh): this script lives in the live
# root after promotion, or in work/<copy>/ before it.
_SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
if [ "$(basename "$(dirname "$_SCRIPT_DIR")")" = "work" ]; then
    cd "$_SCRIPT_DIR/../.."
else
    cd "$_SCRIPT_DIR"
fi

VERSION="${1:-}"
DRY_RUN=0
[ "${2:-}" = "--dry-run" ] && DRY_RUN=1

if [ -z "$VERSION" ]; then
  echo "Usage: $0 <version> [--dry-run]   e.g. $0 1.0.0" >&2
  exit 2
fi
if ! [[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "Error: version must be X.Y.Z (e.g. 1.0.0), got '$VERSION'." >&2
  exit 2
fi
RELEASE="releases/v$VERSION"
if [ ! -d "$RELEASE" ]; then
  echo "Error: release '$RELEASE' does not exist." >&2
  exit 1
fi
if [ ! -f "$RELEASE/VERSION" ] || [ "$(cat "$RELEASE/VERSION")" != "$VERSION" ]; then
  echo "Error: release '$RELEASE' has no matching VERSION file." >&2
  exit 1
fi

echo "Rolling back to v$VERSION from $RELEASE"
if [ "$DRY_RUN" = 1 ]; then
  echo "DRY RUN: would stop sangstonebot, restore $RELEASE, restart and verify. Nothing changed."
  exit 0
fi

echo "Stopping sangstonebot…"
sudo systemctl stop sangstonebot

# v1.2.1: snapshot the CURRENT tree before overwriting it — the old
# script destroyed the current version with rsync --delete and no
# backup, so a bad rollback was irreversible.
CURRENT="$(cat VERSION 2>/dev/null || echo unknown)"
SNAP="releases/.pre-rollback-v$CURRENT-$(date +%Y%m%dT%H%M%S)"
mkdir -p "$SNAP"
rsync -a --exclude='releases/' --exclude='data/' --exclude='secrets/' \
  --exclude='.env' --exclude='.venv/' --exclude='__pycache__/' --exclude='work/' \
  ./ "$SNAP/" || { echo "ERROR: snapshot failed; refusing to overwrite the live tree." >&2; exit 1; }
echo "Current tree snapshotted to $SNAP."

echo "Restoring code from $RELEASE (secrets/, .env, data/, .venv, releases/ untouched)…"
# Copy release files over the working tree, excluding runtime state.
rsync -a --delete --exclude='releases/' --exclude='data/' --exclude='secrets/' \
  --exclude='.env' --exclude='.venv/' --exclude='__pycache__/' --exclude='work/' \
  "$RELEASE/" ./

echo "Restarting sangstonebot…"
# v1.2.1: reset-failed first — a start-limit-hit unit refuses to start
# until reset. And poll instead of a fixed `sleep 5`: preflight alone
# takes ~11s, so the old sleep-5 check falsely reported ERROR on a
# successful rollback. Verify preflight + both pollings, not just
# is-active.
sudo systemctl reset-failed sangstonebot || true
sudo systemctl restart sangstonebot
ok=0
for _ in $(seq 1 24); do
    sleep 5
    systemctl is-active --quiet sangstonebot || continue
    # v1.2.1 fix: NEVER `journalctl | grep -q` under `set -o pipefail`
    # (grep -q exits on first match, journalctl dies with SIGPIPE 141,
    # pipefail fails the check even when the lines ARE present — this
    # bug auto-rolled-back a healthy v1.2.1 deploy). Capture once and
    # match with bash patterns (no pipes); 10-min window so lines do
    # not age out during the 120s loop.
    _journal="$(journalctl -u sangstonebot --since "10 minutes ago" --no-pager 2>/dev/null || true)"
    if [[ "$_journal" == *"PREFLIGHT: "* && "$_journal" == *"checks passed"* \
       && "$_journal" == *"Polling started for telegram"* \
       && "$_journal" == *"Polling started for bale"* ]]; then
        ok=1; break
    fi
done
if [ "$ok" = 1 ]; then
  echo "OK: sangstonebot is active (running) on v$VERSION (preflight + both pollings verified)."
  systemctl status sangstonebot --no-pager -l | head -12
else
  echo "ERROR: sangstonebot did not come back up. Check: journalctl -u sangstonebot -n 100" >&2
  exit 1
fi
