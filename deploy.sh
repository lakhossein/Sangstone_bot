#!/usr/bin/env bash
# Deploy a Sangstone bot release — the ONLY supported way to promote a
# version to the live tree (v1.2.1).
#
#   ./deploy.sh <version> --from <copy-dir> [--dry-run]
#   e.g. ./deploy.sh 1.2.1 --from work/v121
#
# Why this script exists: on 2026-12-07 20:29 a half-finished v1.1.5 edit
# in the live tree made preflight fail on the not-yet-installed SF Pro
# font, and Restart=on-failure looped the bot into downtime until a
# human rolled back to v1.1.4. Preflight alone cannot prevent that —
# it only turns a bad deploy into a down bot. This script enforces the
# standing rule (work in a copy, deploy only when preflight passes):
# every step below is a hard gate. Any failure stops the deploy with
# the live tree and service untouched.
set -euo pipefail
# Resolve the LIVE tree: this script lives in the live root after
# promotion, or in work/<copy>/ before it. --from is relative to the
# live tree either way.
_SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
if [ "$(basename "$(dirname "$_SCRIPT_DIR")")" = "work" ]; then
    LIVE_DIR="$(cd "$_SCRIPT_DIR/../.." && pwd)"
else
    LIVE_DIR="$_SCRIPT_DIR"
fi
cd "$LIVE_DIR"

VERSION="${1:-}"
FROM=""
DRY_RUN=0
shift || true
while [ $# -gt 0 ]; do
    case "$1" in
        --from) FROM="${2:-}"; shift 2 ;;
        --dry-run) DRY_RUN=1; shift ;;
        *) echo "Usage: $0 <version> --from <copy-dir> [--dry-run]" >&2; exit 2 ;;
    esac
done

fail() { echo "DEPLOY REFUSED: $*" >&2; exit 1; }

[ -n "$VERSION" ] || fail "no version given"
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || fail "version must be X.Y.Z, got '$VERSION'"
[ -n "$FROM" ] || fail "--from <copy-dir> is required (never deploy from the live tree itself)"
[ -d "$FROM" ] || fail "copy dir '$FROM' does not exist"
# The copy must not BE the live tree and must not carry live state.
[ "$(cd "$FROM" && pwd)" != "$(pwd)" ] || fail "copy dir is the live tree itself"
[ "$(cat "$FROM/VERSION" 2>/dev/null || echo MISSING)" = "$VERSION" ] || fail "copy VERSION is not $VERSION"
[ ! -e "$FROM/secrets" ] || fail "copy contains secrets/ — never copy live secrets into a dev copy"
[ ! -e "$FROM/data" ] || fail "copy contains data/ — never copy the live DB into a dev copy"
[ ! -e "$FROM/.env" ] || fail "copy contains .env"
# Live tree must be a known release (refuse to overwrite unknown state).
CURRENT="$(cat VERSION)"
[ -d "releases/v$CURRENT" ] || fail "live tree is v$CURRENT but releases/v$CURRENT is missing — live state is unknown, refusing"
if ! diff -rq --exclude='releases' --exclude='data' --exclude='secrets' --exclude='.env' --exclude='.venv' --exclude='__pycache__' --exclude='work' --exclude='fonts' "releases/v$CURRENT" . >/dev/null 2>&1; then
    echo "WARNING: live tree differs from releases/v$CURRENT (see diff above); continuing only because the snapshot below preserves it." >&2
fi
[ "$DRY_RUN" = 1 ] && { echo "DRY RUN OK: $VERSION from $FROM would deploy (all gates passed)."; exit 0; }

# 1. Snapshot live first, so a failed deploy is reversible.
SNAP="releases/.pre-deploy-v$CURRENT-$(date +%Y%m%dT%H%M%S)"
mkdir -p "$SNAP"
rsync -a --exclude='releases/' --exclude='data/' --exclude='secrets/' --exclude='.env' --exclude='.venv/' --exclude='__pycache__/' --exclude='work/' --exclude='fonts/' --exclude='fonts' ./ "$SNAP/" \
    || fail "live snapshot failed"
echo "Live snapshot: $SNAP"

# 1b. Install the unit file FIRST if it changed: preflight check 14
# (reliability) compares the installed /etc unit against the copy's
# canonical unit, so the gate cannot pass until the unit is in place.
# Installing the file + daemon-reload is safe — the running service
# is untouched until step 3 restarts it.
if ! diff -q sangstonebot.service "$FROM/sangstonebot.service" >/dev/null 2>&1; then
    cp "$FROM/sangstonebot.service" /etc/systemd/system/sangstonebot.service
    systemctl daemon-reload
    echo "Unit file changed — reinstalled + daemon-reload (service not yet restarted)."
fi

# 2. Test in the copy, with live secrets/DB reached read-only via
# symlinks (preflight never writes; smoke uses a temp DB). The copy's
# own secrets/ and data/ were refused above, so link them in, test,
# then remove the links again — the copy stays secret-free.
ln -sfn ../../secrets "$FROM/secrets"
# Test isolation (review P0): gates run on TEMP copies of both DBs,
# never the live data/ dir; live canonical checksum asserted after.
# v1.25.0: test DB copies live under work/ — /tmp is a 512M tmpfs
# and canonical.db alone is ~148M, so deploy gates died with
# "database or disk is full" when /tmp held parallel backups.
mkdir -p "$LIVE_DIR/work"
TEST_DATA="$(mktemp -d "$LIVE_DIR/work/.deploy-test.XXXXXX")"
cleanup_links() { rm -f "$FROM/secrets"; rm -rf "$FROM/data"; rm -rf "$TEST_DATA"; }
trap cleanup_links EXIT
mkdir -p "$FROM/data"
sqlite3 data/sangstone.db ".backup '$TEST_DATA/bot.db'"
sqlite3 data/canonical.db ".backup '$TEST_DATA/canonical.db'"
LIVE_CANON_SUM="$(sha256sum data/canonical.db | cut -d' ' -f1)"
# Smoke runs WITHOUT vault tokens (its no-token test needs that);
# preflight runs WITH them (its getMe checks need real tokens).
(cd "$FROM" && DATABASE_PATH="$TEST_DATA/bot.db" CANONICAL_DB_PATH="$TEST_DATA/canonical.db" ../../.venv/bin/python smoke_test.py) \
    || fail "smoke_test.py failed in the copy"
(cd "$FROM" && DATABASE_PATH="$TEST_DATA/bot.db" CANONICAL_DB_PATH="$TEST_DATA/canonical.db" USE_VAULT_TOKENS=1 ../../.venv/bin/python preflight.py) \
    || fail "preflight.py failed in the copy"
[ "$(sha256sum data/canonical.db | cut -d' ' -f1)" = "$LIVE_CANON_SUM" ] \
    || fail "live canonical changed during deploy gates (test isolation breach or concurrent refresh) — retry"
cleanup_links
trap - EXIT
echo "Gates passed in copy: smoke + preflight OK."

# 2b. Snapshot the release (code + unit + docs, no secrets/tokens/
# .env/DB) so the new version is itself a known release — the guard
# above refuses to deploy over an unsnapshotted live tree.
rm -rf "releases/v$VERSION"
mkdir -p "releases/v$VERSION"
rsync -a --exclude='releases/' --exclude='data/' --exclude='secrets/' --exclude='.env' --exclude='.venv/' --exclude='__pycache__/' --exclude='work/' --exclude='fonts/' --exclude='fonts' "$FROM/" "releases/v$VERSION/" \
    || fail "release snapshot failed"
[ "$(cat "releases/v$VERSION/VERSION")" = "$VERSION" ] || fail "snapshot VERSION mismatch"
./rollback.sh "$VERSION" --dry-run >/dev/null || fail "rollback dry-run failed for v$VERSION"
echo "Release snapshot: releases/v$VERSION (rollback dry-run OK)."

# 3. Promote: stop, copy, start. (Unit file already installed in
# step 1b; the diff here re-checks /etc against the copy.)
systemctl stop sangstonebot || fail "could not stop sangstonebot"
sleep 2
pgrep -f 'sangstonebot/.venv/bin/python bot.py' >/dev/null && fail "bot process still alive after stop"
diff -q /etc/systemd/system/sangstonebot.service "$FROM/sangstonebot.service" >/dev/null 2>&1 || fail "installed unit changed between gates and promotion — refusing"
rsync -a --delete --exclude='releases/' --exclude='data/' --exclude='secrets/' --exclude='.env' --exclude='.venv/' --exclude='__pycache__/' --exclude='work/' --exclude='fonts/' --exclude='fonts' "$FROM/" ./ \
    || fail "promotion rsync failed"
[ "$(cat VERSION)" = "$VERSION" ] || fail "VERSION after promotion is not $VERSION"

# 4. Verify before declaring success (preflight alone takes ~11s, so
# poll — never a fixed sleep-5 check).
systemctl reset-failed sangstonebot
systemctl start sangstonebot || fail "service failed to start"
ok=0
for _ in $(seq 1 24); do
    sleep 5
    systemctl is-active --quiet sangstonebot || continue
    # v1.2.1 fix: NEVER `journalctl | grep -q` under `set -o pipefail` —
    # grep -q exits on first match, journalctl then dies with SIGPIPE
    # (exit 141), pipefail turns that into a pipeline failure, and the
    # check fails even when the lines ARE in the journal (this exact
    # bug auto-rolled-back a healthy v1.2.1 deploy). Capture once and
    # match with bash patterns (no pipes). Window is 10 min: preflight
    # runs at start and the loop itself takes up to 120s, so a 2-min
    # window would age the lines out mid-loop.
    _journal="$(journalctl -u sangstonebot --since "10 minutes ago" --no-pager 2>/dev/null || true)"
    if [[ "$_journal" == *"PREFLIGHT: "* && "$_journal" == *"checks passed"* \
       && "$_journal" == *"Polling started for telegram"* \
       && "$_journal" == *"Polling started for bale"* ]]; then
        ok=1; break
    fi
done
[ "$ok" = 1 ] || { echo "DEPLOY VERIFICATION FAILED — rolling back to v$CURRENT" >&2; ./rollback.sh "$CURRENT"; exit 1; }
echo "OK: sangstonebot deployed on v$VERSION."
systemctl status sangstonebot --no-pager -l | head -12
