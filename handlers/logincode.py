"""On-demand Digikala login-code check (v1.1.0) + forwarding (v1.2.3).

ON-DEMAND ONLY (user decision 2026-12-07 17:07, «هر وقت خودم در ربات
گفتم»): NO automatic Gmail polling at any interval. The user triggers
the check himself in the bot — /logincode, or the «🔐 کد ورود
دیجی‌کالا» button in «➕ بیشتر» — and the bot checks Gmail ONCE under
the one-time authorization (2026-12-07 17:00), with ZERO per-check
approvals required.

Alert-only (email side): if a NEW Digikala code email is found, the
bot replies in this chat with sender + time and tells the user to open
Gmail for the code itself. The code digits are never forwarded, stored
or logged (Gmail redacts them to a [credential] placeholder in every
output path — verified on the 2026-11-16 email). If there is no new
code email, the bot says so. Deduplication by Gmail message id, same
as the watcher (login_code_watcher.py). v1.2.7 (user decision
2026-12-09 00:05, «هشدار رو به همه ارسال کن»): the arrival alert is
ALSO broadcast to all recipients (owner chats + Heydar on Bale —
login_code_watcher.send_arrival_alert, same hardcoded
FALLBACK_RECIPIENTS as the code-forwarding fallback, never the users
table); the in-chat reply alone used to reach only the triggering
chat, and the watcher's own check_and_alert path was dead code that
nothing ever called.

Forwarding (v1.2.3, user request 2026-12-08 23:32): the bot CANNOT
tell who requested a code from the email — the email carries only
metadata (id, date, subject, sender), no requester identity. The
requester is therefore the bot user who tapped the login-code request
IN THE BOT (the update carries their chat id):
- A tap registers a pending request (metadata only,
  db.login_code_requests — NO code column). A tap by a non-owner also
  notifies the owner chats with who requested and when. An owner tap
  registers the OWNER as the requester (v1.2.8) — but only when no
  LIVE pending request from a non-owner exists: an owner checking
  Gmail must never wipe someone else's pending request, so with one
  live the owner tap registers nothing and the owner just sees the
  manual-send UI.
- The owner taps «📤 ارسال کد» on the result card, confirms the
  destination, types the code, and the bot delivers it ONCE to the
  recorded requester's chat. If the requester is the owner themself,
  the bot says so plainly instead of sending a redundant copy.
- FALLBACK (user instruction 2026-12-08 23:38, extended 2026-12-08
  23:54 to reach Heydar too): if no specific pending requester can
  be identified (none registered, or the request expired), the code
  goes to the fallback recipients — the two owner chats (Telegram
  2031059511, Bale 2128791021) PLUS Heydar on Bale (1549620209),
  verified from the users table 2026-12-08. "All" means ONLY those
  three (platform, chat_id) pairs, hardcoded in FALLBACK_RECIPIENTS
  below — never the whole users table (any future unknown user is
  NOT included) and never strangers. Heydar has NO Telegram chat
  (he never sent /start to @sangstonebot on Telegram, and Telegram
  forbids messaging a user who never started the bot), so no
  Telegram copy to him exists or is claimed. The fallback is used
  only when no specific requester exists, only after the owner
  explicitly confirms it on the confirm screen, and the reply text
  names the actual recipients.
- The code lives ONLY in a handler-local variable while it is being
  forwarded: never assigned to user_data/bot_data, never written to
  the DB (no code column exists), never logged (not even masked, not
  even its length), never snapshotted. Single-use via the atomic DB
  claim; pending requests expire after 10 minutes; the code-entry
  wait expires after 5 minutes. Delivery failures that prove
  non-delivery release the claim (the owner must retype — the bot
  never re-sends a stored copy); unknown outcomes are never retried
  with the same code.

Automatic send (v1.2.6, user request 2026-12-08 23:56; v1.2.8
extends it to owner taps): the owner no longer has to type the code.
When anyone taps the request — a non-owner, or the owner themself
(v1.2.8, only when no live non-owner request exists) — the bot
registers the pending request, and a hook
(hooks/sangstone-logincode-watch.sh, poll 30 s, local DB only, never
Gmail) wakes the main agent, who reads the code from the Gmail WEB
UI in the live browser (mail.google.com — the Gmail API connector
redacts the digits, so only the browser can see them) and sends it
to the requester with tools/send_bot_message.py. (Before 2026-12-09
00:50 a hook worker did the read itself; it failed three times — a
background worker has no Gmail session and cannot use the saved
login or pass Google's phone approval — so the main agent now does
this part on every request.) The code lives only in the main agent's
memory and in the single --text argument of the send call; it is
never written to disk/DB/logs/snapshots. On any failure the v1.2.3
manual flow above remains the fallback (the owner types the code).
The trigger is the in-bot tap only — still NO automatic Gmail
polling: the hook polls the LOCAL DB, never Gmail. The button is one
tap away now (main keyboard row 2, v1.2.6).

Design B, v1.1.1 (audit H4 + M15): the reply EDITs the
«در حال بررسی…» message in place (one message, not two), and the
sender address is extracted/escaped — the old code interpolated
`Digikala Info <info@digikala.com>` raw, which broke on Bale and
risked Telegram HTML parsing.
"""
from __future__ import annotations

import asyncio
import re
import time
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from config import settings
from db import (
    add_login_code_request,
    claim_login_code_request,
    get_login_code_request,
    get_pending_login_code_request,
    log_login_code_delivery,
    release_login_code_request,
    resolve_login_code_request,
)
from handlers.format import answer_query, fmt_jalali_dt, home_row, title
from login_code_watcher import _load_seen, _save_seen, _search_code_emails, send_arrival_alert

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")

# Owner chats — verified from the users table 2026-12-08 (both belong
# to Ekhtesasi). Used for is_owner / _owner_gate ONLY — the fallback
# recipient set is NOT this (see FALLBACK_RECIPIENTS below).
OWNER_CHATS = {"telegram": 2031059511, "bale": 2128791021}

# Fallback recipients (v1.2.5, user decision 2026-12-08 23:54): the
# two owner chats PLUS Heydar on Bale (1549620209, username
# mjavadmasoumi, verified from the users table). Hardcoded ordered
# (platform, chat_id) pairs on purpose — the users table is an open
# registry (every /start adds a row, is_admin is 0 for all rows), so
# a table query would leak login codes to any future stranger who
# starts the bot. Heydar has NO Telegram chat: he never sent /start
# to @sangstonebot on Telegram. If he ever does, his new Telegram
# chat id appears in the users table but is NOT auto-added here —
# adding it is a deliberate one-line patch, not a query change.
FALLBACK_RECIPIENTS = (
    ("telegram", 2031059511),  # owner (Ekhtesasi)
    ("bale", 2128791021),      # owner (Ekhtesasi)
    ("bale", 1549620209),      # Heydar — Bale only; no Telegram chat exists
)
HEYDAR_BALE = 1549620209
PLATFORM_FA = {"telegram": "تلگرام", "bale": "بله"}

# v1.2.3 forwarding constants.
REQUEST_TTL_SECONDS = 600          # pending request lives 10 minutes
CONVERSATION_WAIT_SECONDS = 300    # code-entry wait lives 5 minutes
CODE_MIN_DIGITS = 4                # Digikala code length is not stated
CODE_MAX_DIGITS = 8                # anywhere in the repo — permissive
MAX_FORMAT_ATTEMPTS = 3            # window, narrowed only from real codes
CONFIRM, ASK_CODE = 0, 1

_FA_DIGITS = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _display_name(user) -> str:
    """Requester display name, getattr-safe: real PTB users always
    carry first_name, but test doubles / future callers may not —
    an AttributeError here used to be swallowed by the registration
    try/except and silently dropped the pending request (smoke
    failure 2026-12-08)."""
    if user is None:
        return ""
    return getattr(user, "first_name", None) or getattr(user, "username", None) or ""


def _safe_sender(raw: str) -> str:
    """Show only the bare email address, HTML-escaped — never a raw
    «Name <addr>» string (angle brackets break Bale/Telegram)."""
    m = _EMAIL_RE.search(raw or "")
    return escape(m.group(0)) if m else escape(raw or "—")


def is_owner(platform: str | None, chat_id: int | None, user_id: int | None = None) -> bool:
    """Owner = Ekhtesasi, on either platform. Chat ids are distinct
    across platforms, so the chat id alone identifies the owner; the
    TELEGRAM_ADMIN_IDS env (settings.admin_ids) is honoured too."""
    if chat_id in (OWNER_CHATS["telegram"], OWNER_CHATS["bale"]):
        return True
    return bool(user_id) and user_id in (settings.admin_ids or [])


def _platform_of(context, chat_id: int | None) -> str:
    """Platform of this update: bot_data in real runs; owner chat ids
    as a fallback (they are distinct per platform)."""
    app = getattr(context, "application", None)
    if app is not None:
        p = (getattr(app, "bot_data", None) or {}).get("platform")
        if p:
            return p
    p = (getattr(context, "bot_data", None) or {}).get("platform")
    if p:
        return p
    if chat_id == OWNER_CHATS["telegram"]:
        return "telegram"
    if chat_id == OWNER_CHATS["bale"]:
        return "bale"
    return "telegram"


def _user_data(context) -> dict:
    """Conversation scratch (metadata only — request id, mode, timers).
    Never holds a code. Real PTB contexts always have user_data; test
    doubles get one created so the flow can be driven directly."""
    ud = getattr(context, "user_data", None)
    if not isinstance(ud, dict):
        ud = {}
        try:
            context.user_data = ud
        except Exception:
            pass
    return ud


def _clear_logincode_state(context) -> None:
    for key in ("logincode_mode", "logincode_req_id", "logincode_prompted_at",
                "logincode_attempts"):
        _user_data(context).pop(key, None)


def _normalize_code(raw: str) -> str:
    """Persian/Arabic digits → Latin; spaces, hyphens, ZWNJ stripped."""
    s = (raw or "").translate(_FA_DIGITS)
    return re.sub(r"[\s\-_\u200c]+", "", s)


def _valid_code(code: str) -> bool:
    return code.isdigit() and CODE_MIN_DIGITS <= len(code) <= CODE_MAX_DIGITS


def _shamsi_epoch(epoch: int) -> str:
    return fmt_jalali_dt(datetime.fromtimestamp(epoch, tz=ZoneInfo("Asia/Tehran")).isoformat())


def _remaining_text(expires_at: int) -> str:
    mins = max(0, (int(expires_at) - int(time.time())) // 60)
    return f"{mins} دقیقه دیگر" if mins else "کمتر از یک دقیقه دیگر"


async def _resolve_destination(db_path: str):
    """Resolve where an owner-entered code must go.

    Returns (mode, req, reason): mode 'specific' (a live pending
    request from another user) or 'fallback' (no identifiable
    requester — reason 'none' / 'expired' / 'owner-self')."""
    req = await get_pending_login_code_request(db_path)
    now = int(time.time())
    if req and req["expires_at"] > now:
        if is_owner(req["requester_platform"], req["requester_chat_id"],
                    req["requester_user_id"]):
            return ("fallback", req, "owner-self")
        return ("specific", req, None)
    if req:
        return ("fallback", req, "expired")
    return ("fallback", None, "none")


def _confirm_text(mode: str, req: dict | None, reason: str | None) -> str:
    head = title("📤", "ارسال کد ورود")
    if mode == "specific" and req is not None:
        return (
            f"{head}\n"
            f"درخواست‌کننده: {escape(req.get('requester_name') or '—')} "
            f"({PLATFORM_FA.get(req['requester_platform'], req['requester_platform'])})\n"
            f"ثبت‌شده در: {_shamsi_epoch(req['created_epoch'])}\n"
            f"مهلت درخواست: {_remaining_text(req['expires_at'])}\n\n"
            "کد فقط یک بار به همین مقصد فرستاده می‌شود و جایی ذخیره نمی‌شود."
        )
    if reason == "expired" and req is not None:
        why = (f"درخواست ثبت‌شده منقضی شده است "
               f"({escape(req.get('requester_name') or '—')}، {_shamsi_epoch(req['created_epoch'])}"
               f" — کد به آن درخواست فرستاده نمی‌شود).")
    elif reason == "owner-self":
        why = ("درخواست‌کننده خودت هستی؛ کد همین‌جاست و نیازی به ارسال نیست.")
    else:
        why = "درخواست مشخصی برای کد ثبت نشده است."
    return (
        f"{head}\n"
        f"{why}\n\n"
        "در صورت تأیید، کد به این سه مقصد فرستاده می‌شود:\n"
        "• تلگرام مدیر\n"
        "• بله مدیر\n"
        "• بله حیدر\n\n"
        "به حیدر در تلگرام فرستاده نمی‌شود؛ چون هنوز ربات را در تلگرام "
        "شروع نکرده است و تلگرام اجازهٔ پیام‌دادن به او را نمی‌دهد.\n"
        "این ارسال جایگزین است چون درخواست‌کننده مشخصی نیست.\n"
        "کد فقط یک بار فرستاده می‌شود و جایی ذخیره نمی‌شود."
    )


async def _deliver(update: Update, sent, text: str, kb) -> None:
    """Edit the «در حال بررسی…» message in place; if the sent message
    object is unavailable (test doubles), send a fresh reply instead."""
    if sent is not None:
        await sent.edit_text(text, reply_markup=kb, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=kb, parse_mode="HTML")


async def logincode_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    chat = update.effective_chat
    chat_id = chat.id if chat is not None else None
    platform = _platform_of(context, chat_id)
    owner = bool(user) and is_owner(platform, chat_id, user.id)
    # v1.2.3: a tap registers a pending request (the tapper IS the
    # requester — the update carries their chat id). A tap by a
    # NON-owner also notifies the owner. v1.2.8: an owner tap registers
    # the OWNER as the requester — but only when no LIVE pending
    # request from a non-owner exists (an owner checking Gmail must
    # never wipe someone else's pending request; add_login_code_request
    # supersedes all pending rows, so the live-other check comes
    # first). Registration must never break the Gmail check, so
    # failures are swallowed.
    owner_registered = False
    if user is not None and chat_id is not None:
        try:
            if not owner:
                await add_login_code_request(
                    settings.database_path, platform, chat_id, user.id,
                    _display_name(user))
                notifier = (getattr(context, "bot_data", None) or {}).get("notifier")
                if notifier is not None:
                    await notifier.notify_all(
                        OWNER_CHATS["telegram"], OWNER_CHATS["bale"],
                        "🔐 درخواست کد ورود دیجی‌کالا\n"
                        f"{escape(_display_name(user) or '—')} "
                        f"({PLATFORM_FA.get(platform, platform)}) در "
                        f"{fmt_jalali_dt(datetime.now(ZoneInfo('Asia/Tehran')).isoformat())} "
                        "درخواست کد کرد.\n"
                        "کد به‌صورت خودکار خوانده و برایش فرستاده می‌شود؛ "
                        "اگر ارسال خودکار انجام نشد، برای ارسال دستی /logincode را بزن و «📤 ارسال کد» را انتخاب کن.")
            else:
                pending = await get_pending_login_code_request(settings.database_path)
                live_other = (
                    pending is not None
                    and pending["expires_at"] > int(time.time())
                    and not is_owner(pending["requester_platform"],
                                     pending["requester_chat_id"],
                                     pending["requester_user_id"]))
                if not live_other:
                    await add_login_code_request(
                        settings.database_path, platform, chat_id, user.id,
                        _display_name(user))
                    owner_registered = True
        except Exception:
            pass
    sent = await update.message.reply_text("🔐 در حال بررسی جیمیل…")
    # v1.1.3 (performance): _search_code_emails runs a SYNC subprocess
    # (measured ~640 ms, worst case 60 s timeout) — it used to run
    # inline in the async handler, freezing BOTH platforms' polling
    # for the whole check. Run it in a thread: the loop stays free
    # and only this user waits for the Gmail answer.
    emails = await asyncio.to_thread(_search_code_emails, 2)
    seen = _load_seen()
    new = [e for e in emails if e["id"] and e["id"] not in seen]
    # v1.1.2 (audit P1-8): retry button — a «no new code» result used
    # to cost a full re-navigation (Home → بیشتر → p.3 → logincode).
    # v1.2.3: the owner also gets a «📤 ارسال کد» button on this card.
    rows = []
    if owner:
        rows.append([InlineKeyboardButton("📤 ارسال کد", callback_data="logincode:send")])
    rows.append([InlineKeyboardButton("🔄 بررسی دوباره", callback_data="logincode:retry")])
    rows.append(home_row())
    kb = InlineKeyboardMarkup(rows)
    if not new:
        text = (f"{title('🔐', 'کد ورود دیجی‌کالا')}\nکد جدیدی نرسیده است.")
        if not owner:
            text += ("\n\nدرخواستت ثبت شد؛ کد به‌صورت خودکار خوانده و برایت "
                     "فرستاده می‌شود. اگر ارسال خودکار انجام نشد، مدیر خبر می‌شود و کد را برایت می‌فرستد.")
        elif owner_registered:
            # v1.2.8: the owner's own request is registered — the code
            # is on its way to this chat.
            text += ("\n\nدرخواستت ثبت شد؛ کد به‌صورت خودکار خوانده و همین‌جا "
                     "برایت فرستاده می‌شود.")
        await _deliver(update, sent, text, kb)
        return
    e = new[0]
    seen.add(e["id"])
    _save_seen(seen)
    text = (
        f"{title('🔐', 'کد ورود دیجی‌کالا رسید')}\n"
        f"فرستنده: {_safe_sender(e['from'])}\n"
        f"زمان: {fmt_jalali_dt(e['date'])}\n\n"
        "کد در ایمیل است؛ لطفاً جیمیل را باز کن و کد را از آنجا بردار.")
    if not owner:
        text += ("\n\nدرخواستت ثبت شد؛ کد به‌صورت خودکار خوانده و برایت "
                 "فرستاده می‌شود. اگر ارسال خودکار انجام نشد، مدیر خبر می‌شود و کد را برایت می‌فرستد.")
    elif owner_registered:
        text += ("\n\nدرخواستت ثبت شد؛ کد به‌صورت خودکار خوانده و همین‌جا "
                 "برایت فرستاده می‌شود.")
    await _deliver(update, sent, text, kb)
    # v1.2.7: broadcast the arrival alert to ALL recipients (owner
    # chats + Heydar on Bale) — the in-chat card above reaches only
    # the triggering chat. Best-effort: it must never break the reply
    # above, so failures are swallowed. The email is already marked
    # seen, so this calls send_arrival_alert directly (NOT
    # check_and_alert, which would find nothing new and send nothing).
    try:
        _notifier = (getattr(context, "bot_data", None) or {}).get("notifier")
        if _notifier is not None:
            await send_arrival_alert(_notifier, e)
    except Exception:
        pass


async def logincode_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """«🔄 بررسی دوباره» — re-run the on-demand check in place."""
    from types import SimpleNamespace
    query = update.callback_query
    answer_query(query)
    shim = SimpleNamespace(message=query.message, effective_user=query.from_user,
                           callback_query=query, effective_chat=query.message.chat)
    await logincode_command(shim, context)


def _owner_gate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Only the owner may enter the send-code flow (either platform).
    The ConversationHandler entry and every step re-check this — a
    crafted callback from a non-owner must be refused, not handled."""
    query = getattr(update, "callback_query", None)
    user = query.from_user if query is not None else update.effective_user
    chat = query.message.chat if query is not None and query.message is not None else update.effective_chat
    platform = _platform_of(context, chat.id if chat is not None else None)
    return bool(user) and is_owner(platform, chat.id if chat is not None else None, user.id)


async def send_code_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """«📤 ارسال کد» — confirm screen: shows the resolved destination
    (specific requester, or the all-owner-chats fallback with its
    reason) BEFORE any code exists. No code is typed yet."""
    query = update.callback_query
    answer_query(query)
    if not _owner_gate(update, context):
        await query.edit_message_text(
            "این بخش فقط برای مدیر فروشگاه است.",
            reply_markup=InlineKeyboardMarkup([home_row()]))
        return ConversationHandler.END
    mode, req, reason = await _resolve_destination(settings.database_path)
    ud = _user_data(context)
    ud["logincode_mode"] = mode
    ud["logincode_req_id"] = req["id"] if (req is not None and mode == "specific") else None
    ud["logincode_attempts"] = 0
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ تأیید و ادامه", callback_data="logincode:confirm")],
        [InlineKeyboardButton("❌ لغو", callback_data="logincode:cancel")],
    ])
    await query.edit_message_text(_confirm_text(mode, req, reason),
                                  reply_markup=kb, parse_mode="HTML")
    return CONFIRM


async def send_code_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Confirm tap — re-checks the specific request (it may have
    expired between the confirm screen and this tap). An expired
    request is REJECTED here, never silently switched to the fallback:
    the owner must start again and confirm the fallback explicitly."""
    query = update.callback_query
    answer_query(query)
    if not _owner_gate(update, context):
        await query.edit_message_text(
            "این بخش فقط برای مدیر فروشگاه است.",
            reply_markup=InlineKeyboardMarkup([home_row()]))
        _clear_logincode_state(context)
        return ConversationHandler.END
    ud = _user_data(context)
    if ud.get("logincode_mode") == "specific" and ud.get("logincode_req_id"):
        req = await get_login_code_request(settings.database_path, ud["logincode_req_id"])
        if req is None or req["status"] != "pending" or req["expires_at"] <= int(time.time()):
            await query.edit_message_text(
                "⏰ مهلت درخواست تمام شد.\n\nکد ارسال نشد. درخواست جدید باید ثبت شود و بعد /logincode را بزن.",
                reply_markup=InlineKeyboardMarkup([home_row()]))
            _clear_logincode_state(context)
            return ConversationHandler.END
    ud["logincode_prompted_at"] = time.monotonic()
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("❌ لغو", callback_data="logincode:cancel")],
    ])
    await query.edit_message_text(
        "🔐 کد را بفرست\n\n"
        "کد را از جیمیل بردار و همین‌جا فقط عدد کد را بفرست؛ چیز دیگری ننویس.\n"
        "کد فقط یک بار ارسال می‌شود و ذخیره نمی‌شود. بعد از ارسال، پیامِ کد را از همین گفت‌وگو پاک کن.",
        reply_markup=kb, parse_mode="HTML")
    return ASK_CODE


async def code_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """The owner typed the code. The code lives ONLY in the local
    variable `code` below: validated → claimed → sent → cleared in
    `finally`. It is never logged, stored, echoed or masked."""
    ud = _user_data(context)
    mode = ud.get("logincode_mode")
    if mode not in ("specific", "fallback"):
        await update.message.reply_text(
            "کدی برای ارسال ثبت نشده است. اگر کدی را اینجا فرستادی، پیامش را پاک کن و از /logincode شروع کن.",
            reply_markup=InlineKeyboardMarkup([home_row()]))
        return ConversationHandler.END
    platform = _platform_of(context, update.effective_chat.id if update.effective_chat else None)
    user = update.effective_user
    if not _owner_gate(update, context):
        await update.message.reply_text(
            "این بخش فقط برای مدیر فروشگاه است.",
            reply_markup=InlineKeyboardMarkup([home_row()]))
        _clear_logincode_state(context)
        return ConversationHandler.END
    prompted_at = ud.get("logincode_prompted_at")
    if prompted_at is not None and time.monotonic() - prompted_at > CONVERSATION_WAIT_SECONDS:
        await update.message.reply_text(
            "⏰ مهلت وارد کردن کد تمام شد.\n\nکد ارسال نشد. دوباره /logincode را بزن.",
            reply_markup=InlineKeyboardMarkup([home_row()]))
        _clear_logincode_state(context)
        return ConversationHandler.END
    code = _normalize_code(update.message.text or "")
    if not _valid_code(code):
        attempts = int(ud.get("logincode_attempts") or 0) + 1
        ud["logincode_attempts"] = attempts
        if attempts >= MAX_FORMAT_ATTEMPTS:
            await update.message.reply_text(
                "سه بار کد نامعتبر فرستادی؛ لغو شد. برای تلاش دوباره /logincode را بزن.",
                reply_markup=InlineKeyboardMarkup([home_row()]))
            _clear_logincode_state(context)
            return ConversationHandler.END
        await update.message.reply_text(
            "عدد کد درست نیست؛ فقط عدد کد را بفرست (بدون حرف یا فاصله).",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("❌ لغو", callback_data="logincode:cancel")]]))
        return ASK_CODE
    # Valid code — local variable only from here on.
    delivered = False
    outcome = "unknown"
    dest_label = ""
    partial_note = ""  # fallback only: set if Heydar's copy failed
    req_id = ud.get("logincode_req_id")
    try:
        notifier = (getattr(context, "bot_data", None) or {}).get("notifier")
        if notifier is None:
            raise RuntimeError("no notifier in bot_data")
        now_text = fmt_jalali_dt(datetime.now(ZoneInfo("Asia/Tehran")).isoformat())
        delivery_text = (
            "🔐 کد ورود دیجی‌کالا\n\n"
            f"{code}\n\n"
            "فقط یک بار قابل استفاده است؛ بعد از استفاده این پیام را پاک کن.\n"
            f"زمان: {now_text}")
        if mode == "specific" and req_id:
            claimed = await claim_login_code_request(settings.database_path, req_id)
            if not claimed:
                await update.message.reply_text(
                    "⏰ مهلت درخواست تمام شد یا درخواست قبلاً انجام شده است.\n\n"
                    "کد ارسال نشد. درخواست جدید باید ثبت شود و بعد /logincode را بزن.",
                    reply_markup=InlineKeyboardMarkup([home_row()]))
                _clear_logincode_state(context)
                return ConversationHandler.END
            dest = await get_login_code_request(settings.database_path, req_id)
            if dest is None:
                raise RuntimeError("claimed request vanished")
            if dest["requester_platform"] == "telegram":
                ok = await notifier.send_telegram(dest["requester_chat_id"], delivery_text)
            else:
                ok = await notifier.send_bale(dest["requester_chat_id"], delivery_text)
            dest_label = (f"{dest.get('requester_name') or '—'} "
                          f"({PLATFORM_FA.get(dest['requester_platform'], dest['requester_platform'])})")
        else:
            # v1.2.5 fallback: owner chats via notify_all + Heydar on
            # Bale via a separate send (notify_all takes one Bale id
            # only). Delivered = ANY of the three landed; the owner is
            # told if Heydar's copy failed while the code was delivered.
            res = await notifier.notify_all(
                OWNER_CHATS["telegram"], OWNER_CHATS["bale"], delivery_text)
            heydar_ok = await notifier.send_bale(HEYDAR_BALE, delivery_text)
            ok = bool(res.get("telegram") or res.get("bale") or heydar_ok)
            if not heydar_ok:
                partial_note = "⚠️ به بله حیدر نرسید؛ کد به دو چت مدیر رسید."
            dest_label = "تلگرام مدیر، بله مدیر، بله حیدر — بدون درخواست مشخص"
        if ok:
            delivered = True
            if mode == "specific" and req_id:
                await resolve_login_code_request(settings.database_path, req_id, "delivered")
            await log_login_code_delivery(
                settings.database_path,
                f"req-{req_id}" if (mode == "specific" and req_id)
                else f"fallback-{int(time.time())}")
        else:
            outcome = "failed"
            if mode == "specific" and req_id:
                await release_login_code_request(settings.database_path, req_id)
    except Exception:
        # Unknown outcome: the send may or may not have landed — never
        # retry the same code, and never log the exception text (it
        # could echo the send payload). Only the outcome enum is kept.
        outcome = "unknown"
        if mode == "specific" and req_id:
            try:
                await resolve_login_code_request(settings.database_path, req_id, "failed")
            except Exception:
                pass
    finally:
        code = ""
    if delivered:
        # Best-effort delete of the owner's typed code message; failure
        # is ignored silently and never claimed as success.
        try:
            await update.message.delete()
        except Exception:
            pass
        _confirm = (
            "✅ کد ارسال شد.\n"
            f"مقصد: {dest_label}\n"
            f"زمان: {fmt_jalali_dt(datetime.now(ZoneInfo('Asia/Tehran')).isoformat())}")
        if partial_note:
            _confirm += f"\n{partial_note}"
        await update.message.reply_text(
            _confirm,
            reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML")
    elif outcome == "failed":
        await update.message.reply_text(
            "⚠️ ارسال نشد — مقصد در دسترس نیست.\n\n"
            "کد به مقصد نرسید و جایی ذخیره نشده است. اتصال مقصد را بررسی کن، "
            "بعد کد تازه را از جیمیل بردار و دوباره بفرست.",
            reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML")
    else:
        await update.message.reply_text(
            "⚠️ وضعیت ارسال مشخص نیست.\n\n"
            "ممکن است کد رسیده باشد؛ برای امنیت، همین کد را دوباره نفرست. "
            "کد تازه بگیر و درخواست جدید ثبت کن.",
            reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML")
    _clear_logincode_state(context)
    return ConversationHandler.END


async def cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Inline «❌ لغو» — ends the conversation, nothing was sent."""
    query = update.callback_query
    answer_query(query)
    await query.edit_message_text("لغو شد.", reply_markup=InlineKeyboardMarkup([home_row()]))
    _clear_logincode_state(context)
    return ConversationHandler.END


async def cancel_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("لغو شد.", reply_markup=InlineKeyboardMarkup([home_row()]))
    _clear_logincode_state(context)
    return ConversationHandler.END


def logincode_conversation():
    """Send-code flow (v1.2.3): entry «📤 ارسال کد» → confirm the
    destination → type the code (ASK_CODE) → deliver once. Stateful,
    so it keeps PTB's default block=True (see bot.py). Registered
    BEFORE the generic logincode: callback handler, so the send /
    confirm / cancel callbacks are claimed here and «logincode:retry»
    still falls through to logincode_callback."""
    return ConversationHandler(
        entry_points=[CallbackQueryHandler(send_code_start, pattern=r"^logincode:send$")],
        states={
            CONFIRM: [
                CallbackQueryHandler(send_code_confirm, pattern=r"^logincode:confirm$"),
                CallbackQueryHandler(cancel_callback, pattern=r"^logincode:cancel$"),
            ],
            ASK_CODE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, code_received),
                CallbackQueryHandler(cancel_callback, pattern=r"^logincode:cancel$"),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel_command),
                   CallbackQueryHandler(cancel_callback, pattern=r"^logincode:cancel$")],
    )
