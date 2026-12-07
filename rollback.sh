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
cd "$(dirname "$0")"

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

echo "Restoring code from $RELEASE (secrets/, .env, data/, .venv, releases/ untouched)…"
# Copy release files over the working tree, excluding runtime state.
rsync -a --delete --exclude='releases/' --exclude='data/' --exclude='secrets/' \
  --exclude='.env' --exclude='.venv/' --exclude='__pycache__/' \
  "$RELEASE/" ./

echo "Restarting sangstonebot…"
sudo systemctl restart sangstonebot
sleep 5
if systemctl is-active --quiet sangstonebot; then
  echo "OK: sangstonebot is active (running) on v$VERSION."
  systemctl status sangstonebot --no-pager -l | head -12
else
  echo "ERROR: sangstonebot did not come back up. Check: journalctl -u sangstonebot -n 100" >&2
  exit 1
fi
