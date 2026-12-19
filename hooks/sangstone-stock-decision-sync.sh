#!/usr/bin/env bash
# Hook polling script: wake the main agent when the stock user
# records a stock decision in the bot (v1.8.0). Polls ONLY the local
# SQLite DB (stock_confirmations.decision_seq); the main agent then
# creates the Digikala variant with the confirmed stock/price under
# the confirmed rules (confirmed) or records no-stock. Registered as
# hook sangstone-stock-decision-sync, 60s, delivery side chat
# 679b5205-4f6b-42c3-8720-a9a5154ba214 — same pattern as
# sangstone-manual-match-sync.
set -euo pipefail
source "$HATCH_HOOK_RUNTIME"
DB="$HOME/workspace/sangstonebot/data/sangstone.db"
STATE="$HATCH_HOOK_STATE_DIR/last_stock_decision_seq"
LAST=0
if [ -f "$STATE" ]; then LAST=$(cat "$STATE" 2>/dev/null || echo 0); fi
case "$LAST" in ''|*[!0-9]*) LAST=0;; esac
if [ ! -f "$DB" ]; then
  silent "bot db missing" '{}'
  exit 0
fi
ROWS=$(sqlite3 -readonly -json "$DB" "SELECT decision_seq, dkp, title, basalam_pid, status, confirmed_stock, confirmed_price_rial, proposed_price_rial, decided_by_platform, decided_by_chat_id, decided_at FROM stock_confirmations WHERE decision_seq IS NOT NULL AND decision_seq > $LAST ORDER BY decision_seq;" 2>/dev/null || true)
if [ -z "$ROWS" ]; then ROWS='[]'; fi
COUNT=$(printf '%s' "$ROWS" | jq 'length')
if [ "$COUNT" -gt 0 ]; then
  MAXSEQ=$(printf '%s' "$ROWS" | jq '[.[].decision_seq] | max')
  if [ "${HATCH_HOOK_DRY_RUN:-0}" != "1" ]; then
    printf '%s' "$MAXSEQ" > "$STATE"
  fi
  wake "new stock decision(s) registered in bot" "{\"decisions\": $ROWS}"
else
  silent "no new stock decisions" '{}'
fi
