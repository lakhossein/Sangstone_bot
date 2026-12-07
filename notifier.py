"""Dual delivery: Telegram + Bale. Both get the same notification.

Telegram renders HTML (parse_mode="HTML" — the fix for the missing
parse_mode: notifier sends previously showed raw <b> tags). Bale has NO
parse_mode (official docs, docs.bale.ai): all Bale text is Markdown,
so Bale-bound text is converted HTML → Bale Markdown first
(utils.to_bale_markdown) and NO parse_mode is sent — sending HTML to
Bale shows the tags literally (bug reported 2026-12-07).
Telegram uses python-telegram-bot's Bot. If a token is missing, that
channel is skipped (logged, not fatal) — the bot must still run on the
other platform.
"""
from __future__ import annotations

import asyncio
import logging
import os

import httpx
from telegram import Bot

from utils import to_bale_markdown

logger = logging.getLogger(__name__)

# httpx crashes on bracketed-IPv6 NO_PROXY entries this VM sets; normalise.
for _proxy_var in ("NO_PROXY", "no_proxy"):
    if "[" in os.environ.get(_proxy_var, ""):
        os.environ[_proxy_var] = "localhost,127.0.0.1"
BALE_BASE = "https://tapi.bale.ai/bot"


class DualNotifier:
    def __init__(self, telegram_token: str = "", bale_token: str = "", db_path: str = "data/sangstone.db"):
        self.telegram_token = telegram_token
        self.bale_token = bale_token
        self.db_path = db_path
        self._tg_bot = Bot(token=telegram_token) if telegram_token else None
        # v1.1.3 (performance): ONE shared httpx client for Bale.
        # send_bale used to build a fresh AsyncClient per send — a new
        # TCP+TLS handshake every time (measured +~750 ms vs pooled).
        self._bale_client: httpx.AsyncClient | None = None

    def _get_bale_client(self) -> httpx.AsyncClient:
        if self._bale_client is None:
            self._bale_client = httpx.AsyncClient(timeout=20)
        return self._bale_client

    async def close(self) -> None:
        if self._bale_client is not None:
            try:
                await self._bale_client.aclose()
            except Exception:
                pass
            self._bale_client = None

    async def send_telegram(self, chat_id: int, text: str, reply_markup=None) -> bool:
        if not self._tg_bot:
            logger.warning("Telegram token missing; skipping Telegram send to %s", chat_id)
            return False
        try:
            await self._tg_bot.send_message(chat_id=chat_id, text=text, parse_mode="HTML",
                                            reply_markup=reply_markup)
            return True
        except Exception as exc:  # network / blocked / bad chat
            logger.warning("Telegram send failed: %s", exc)
            return False

    async def send_bale(self, chat_id: int, text: str, reply_markup=None) -> bool:
        if not self.bale_token:
            logger.warning("Bale token missing; skipping Bale send to %s", chat_id)
            return False
        # Bale has no parse_mode and renders Markdown — convert first,
        # never send raw HTML tags to Bale.
        bale_text = to_bale_markdown(text)
        payload = {"chat_id": chat_id, "text": bale_text}
        if reply_markup is not None:
            # Bale expects the same inline-keyboard JSON shape.
            payload["reply_markup"] = reply_markup.to_dict() if hasattr(reply_markup, "to_dict") else reply_markup
        url = f"{BALE_BASE}{self.bale_token}/sendMessage"
        try:
            resp = await self._get_bale_client().post(url, json=payload)
            resp.raise_for_status()
            return True
        except Exception as exc:
            logger.warning("Bale send failed: %s", exc)
            return False

    async def notify_all(self, telegram_chat_id: int | None, bale_chat_id: int | None, text: str,
                         reply_markup=None) -> dict:
        """Send to both platforms; returns {'telegram': bool, 'bale': bool}.

        v1.1.3: the two sends run IN PARALLEL (asyncio.gather) instead
        of Telegram-then-Bale sequentially — an alert burst used to
        pay both round-trips back to back."""
        result = {"telegram": False, "bale": False}
        jobs = []
        if telegram_chat_id:
            jobs.append(("telegram", self.send_telegram(telegram_chat_id, text, reply_markup)))
        if bale_chat_id:
            jobs.append(("bale", self.send_bale(bale_chat_id, text, reply_markup)))
        if not jobs:
            return result
        outcomes = await asyncio.gather(*(j[1] for j in jobs), return_exceptions=True)
        for (name, _), ok in zip(jobs, outcomes):
            result[name] = ok is True
        return result
