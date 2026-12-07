"""Answer a transcribed Persian text with the bot's Q&A logic (DB-first).

Used by the voice-transcription worker: after Muse transcribes a
voice message, the worker runs this to get the bot's answer for the
transcribed text (same questions the text Q&A handles), then sends
transcription + answer to the user.

Usage: python tools/answer_text.py --text "تسویه بعدی کیه؟"
Prints JSON: {"answer": "..."} or {"answer": null}.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


async def answer_for_text(text: str, db_path: str) -> str | None:
    from db import freshness_line, list_settlements_cache
    from utils import fmt_jalali, fmt_toman

    t = (text or "").strip()
    if "تسویه" in t:
        settlements = await list_settlements_cache(db_path)
        fresh = await freshness_line(db_path, "settlements")
        if not settlements:
            return f"تسویه‌ای در راه نیست.\n\n{fresh}"
        s = settlements[0]
        return (f"💰 <b>تسویه بعدی: {fmt_jalali(s['due_date'])}</b>\n"
                f"مبلغ: {fmt_toman(s['amount'])} — وضعیت: {s['status']}\n\n{fresh}")
    if "سفارش" in t and ("دوباره" in t or "چی" in t):
        return "برای پیشنهاد سفارش مجدد، /reorder را بزن — بر اساس فروش و موجودی باسلام محاسبه می‌شود."
    return None


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", required=True)
    ap.add_argument("--db", default=None)
    args = ap.parse_args()
    from config import settings
    db_path = args.db or settings.database_path
    print(json.dumps({"answer": await answer_for_text(args.text, db_path)}, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
