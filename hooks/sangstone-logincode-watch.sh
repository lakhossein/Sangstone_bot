#!/usr/bin/env bash
# Hook polling script: wake a worker when a Digikala login-code request
# is pending in the bot's local DB (v1.2.6 automatic send).
#
# Polls ONLY the local SQLite DB (~/workspace/sangstonebot/data/
# sangstone.db, table login_code_requests) — it NEVER touches Gmail:
# the user's 2026-12-07 decision forbids automatic Gmail polling, and
# the trigger is the in-bot tap only. Wakes at most once per request
# (last-seen id tracked in ~/hooks/state/). The woken worker claims
# the request, reads the code from the Gmail WEB UI in the live
# browser, and sends it to the requester — the code never passes
# through this script, the DB, or any file.
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"

DB="$HOME/workspace/sangstonebot/data/sangstone.db"
STATE_DIR="$HOME/hooks/state"
STATE_FILE="$STATE_DIR/sangstone-logincode-auto.json"

LAST=0
if [ -f "$STATE_FILE" ]; then
    LAST=$(jq -r '.last_seen_id // 0' "$STATE_FILE" 2>/dev/null || echo 0)
fi

ROW=$(sqlite3 -readonly -separator '|' "$DB" \
    "SELECT id, requester_platform, requester_chat_id, requester_name, expires_at \
     FROM login_code_requests \
     WHERE status='pending' AND expires_at > strftime('%s','now') \
     ORDER BY id DESC LIMIT 1;" 2>/dev/null || true)

if [ -z "$ROW" ]; then
    silent "no pending login-code request"
    exit 0
fi

ID=$(printf '%s' "$ROW" | cut -d'|' -f1)
PLATFORM=$(printf '%s' "$ROW" | cut -d'|' -f2)
CHAT_ID=$(printf '%s' "$ROW" | cut -d'|' -f3)
NAME=$(printf '%s' "$ROW" | cut -d'|' -f4)
EXPIRES=$(printf '%s' "$ROW" | cut -d'|' -f5)

if [ "$ID" -le "$LAST" ]; then
    silent "login-code request $ID already seen"
    exit 0
fi

PAYLOAD=$(jq -n \
    --argjson request_id "$ID" \
    --arg platform "$PLATFORM" \
    --argjson chat_id "$CHAT_ID" \
    --arg name "$NAME" \
    --argjson expires_at "$EXPIRES" \
    '{request_id: $request_id, requester_platform: $platform, requester_chat_id: $chat_id, requester_name: $name, expires_at: $expires_at}')

if [ "${HATCH_HOOK_DRY_RUN:-0}" = "1" ]; then
    # Dry run: report the decision, do NOT advance state.
    wake "dry-run: new pending login-code request $ID" "$PAYLOAD"
    exit 0
fi

mkdir -p "$STATE_DIR"
printf '{"last_seen_id": %s}' "$ID" > "$STATE_FILE"
wake "new pending login-code request $ID" "$PAYLOAD"
