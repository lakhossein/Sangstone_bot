"""Bale Bot subclass (python-telegram-bot).

Root cause of the Bale bold bug (reported 2026-12-07): every handler
sends parse_mode="HTML", and Bale has NO parse_mode — official docs
(docs.bale.ai): ALL message text in Bale is rendered as Markdown
(bold is *text*, italic _text_, links [text](url)). HTML tags are
shown literally («<b>📦 سفارش‌ها:</b>»).

This subclass converts every outgoing text/caption from the bot's HTML
subset to Bale Markdown (utils.to_bale_markdown) and drops parse_mode,
so the SAME handlers render correctly on both platforms: Telegram gets
HTML, Bale gets Markdown. It covers send_message, edit_message_text,
send_photo (caption), edit_message_caption, send_document
(caption, v1.7.0 PDF report) and send_media_group
(album captions, v1.4.3 — Bale's tapi.bale.ai documents
sendMediaGroup with 2-10 media, caption ≤1024) — every path handlers
use (reply_text / edit_message_text / reply_photo / reply_media_group /
bot.send_message).
"""
from __future__ import annotations

from telegram.ext import ExtBot

from utils import to_bale_markdown


class BaleBot(ExtBot):
    """PTB Bot for the Bale app: HTML in → Bale Markdown out."""

    async def send_message(self, *args, **kwargs):
        args, kwargs = self._convert(args, kwargs, "text")
        return await super().send_message(*args, **kwargs)

    async def edit_message_text(self, *args, **kwargs):
        args, kwargs = self._convert(args, kwargs, "text")
        return await super().edit_message_text(*args, **kwargs)

    async def send_photo(self, *args, **kwargs):
        args, kwargs = self._convert(args, kwargs, "caption")
        return await super().send_photo(*args, **kwargs)

    async def edit_message_caption(self, *args, **kwargs):
        args, kwargs = self._convert(args, kwargs, "caption")
        return await super().edit_message_caption(*args, **kwargs)

    async def send_document(self, *args, **kwargs):
        # v1.7.0 open-orders PDF: caption HTML -> Bale Markdown.
        args, kwargs = self._convert(args, kwargs, "caption")
        return await super().send_document(*args, **kwargs)

    async def send_media_group(self, *args, **kwargs):
        # v1.4.3 album captions: each InputMediaPhoto carries its own
        # caption/parse_mode — convert HTML → Bale Markdown and drop
        # parse_mode, same as send_photo. InputMedia objects are
        # immutable in PTB, so captioned items are rebuilt.
        from telegram import InputMediaPhoto

        kwargs = dict(kwargs)
        media = kwargs.get("media")
        if media is None and len(args) >= 2:
            media = args[1]
        converted = []
        for item in media or []:
            caption = getattr(item, "caption", None)
            if caption and isinstance(item, InputMediaPhoto):
                item = InputMediaPhoto(
                    media=item.media,
                    caption=to_bale_markdown(caption),
                    filename=getattr(item, "filename", None),
                    has_spoiler=getattr(item, "has_spoiler", None),
                )
            converted.append(item)
        if "media" in kwargs:
            kwargs["media"] = converted
        elif len(args) >= 2:
            args = (args[0], converted) + args[2:]
        return await super().send_media_group(*args, **kwargs)

    @staticmethod
    def _convert(args, kwargs, field):
        kwargs = dict(kwargs)
        kwargs.pop("parse_mode", None)  # Bale has no parse_mode; ignore it
        if field in kwargs and kwargs[field] is not None:
            kwargs[field] = to_bale_markdown(kwargs[field])
        elif field == "text" and len(args) >= 2 and args[1] is not None:
            args = list(args)
            args[1] = to_bale_markdown(args[1])
            args = tuple(args)
        elif field == "caption" and len(args) >= 3 and args[2] is not None:
            args = list(args)
            args[2] = to_bale_markdown(args[2])
            args = tuple(args)
        return args, kwargs
