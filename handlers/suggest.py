"""Price audit «💡 بررسی قیمت» (v1.15.1 target rule; v1.10.0 audit).

Seller rule 2026-12-20: target sale price is expressed on the
purchase price only — target = max(2.43 x purchase,
(purchase + 22,000 Toman) / 0.448), rounded up to 100 Rial,
purchase = 70% of the exact Basalam undiscounted price
(javaheri_masih only). Below-target variants reach it by the
weekly 5% ramp. Groups: زیر قیمت هدف (with gap% + weeks
remaining) / حاشیه کم نسبت به خرید / خیلی بالاتر از قیمت هدف
(see pricing.py for thresholds). Target/step/status are read
from canonical pricing_ramp when available, else computed from
cached Basalam prices. AV01 DKP-23188873 and onakit
DKP-14052042 are guarded/excluded. Suggestion only — no price
is ever written here. Managers only (access gate).
/priceaudit and the old /suggest both open it; old
«زیر کف قیمت» buttons open «زیر قیمت هدف».
"""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import settings
from db import freshness_line, list_price_audit_rows, load_pricing_ramp
from handlers.format import (
    PAGE_SIZE, answer_query, breadcrumb, card, empty_state,
    footer_rows, home_row, join_blocks, kv, page_text, remember_view,
    rich, section,
)
from pricing import (
    AUDIT_GROUP_ALIASES, AUDIT_GROUP_FA, AUDIT_GROUPS, audit_prices,
)
from utils import fa_num, fmt_rial, fmt_toman

GROUP_EMOJI = {"below_target": "⬇️", "low_margin": "⚠️", "too_high": "⬆️"}


async def _audit() -> tuple[dict, str]:
    rows = await list_price_audit_rows(settings.database_path)
    fresh = await freshness_line(settings.database_path, "products")
    return audit_prices(rows, load_pricing_ramp()), fresh


def _overview_text(audit: dict, fresh: str) -> str:
    lines = [
        section("🔎 پوشش بررسی"),
        kv("تنوع فعال بررسی‌شده", fa_num(audit["checked"])),
        kv("بدون تطبیق باسلام", fa_num(audit["unmapped"])),
    ]
    if audit["mapped_uncached"]:
        lines.append(kv("تطبیق دارد، قیمت باسلام هنوز کش نشده",
                        fa_num(audit["mapped_uncached"])))
    if audit.get("excluded"):
        lines.append(kv("مستثنا و نگه‌داشته‌شده", fa_num(audit["excluded"])))
    lines += ["", section("⚠️ گروه‌ها")]
    for group in AUDIT_GROUPS:
        lines.append(kv(f"{GROUP_EMOJI[group]} {AUDIT_GROUP_FA[group]}",
                        f"{fa_num(len(audit['groups'][group]))} کالا"))
    lines += [
        "",
        "قیمت هدف بر مبنای قیمت خرید است: حداکثرِ «۲٫۴۳ برابر خرید» و "
        "«(خرید + ۲۲٬۰۰۰ تومان) ÷ ۰٫۴۴۸»، گرد شده به بالای ۱۰۰ ریال. "
        "زیر هدف‌ها با رشد هفتگی ۵٪ به هدف می‌رسند.",
        "حاشیه نسبت به قیمت خرید (۷۰٪ باسلام بدون تخفیف) حساب می‌شود؛ "
        "کمیسیون واقعی هر کالا در داده‌ها نیست.",
    ]
    below = len(audit["groups"]["below_target"])
    if audit["problem_total"] == 0:
        key = "✅ همه قیمت‌های بررسی‌شده به هدف رسیده‌اند."
    elif below:
        key = (f"⬇️ {fa_num(below)} کالا زیر قیمت هدف — در مسیر رشد هفتگی ۵٪. "
               "فقط بررسی است، قیمت هیچ کالایی تغییر نمی‌کند.")
    else:
        key = (f"⚠️ {fa_num(audit['problem_total'])} کالای مشکل‌دار — "
               "فقط بررسی است، قیمت هیچ کالایی تغییر نمی‌کند.")
    return card("💡", "بررسی قیمت", key=key, lines=lines, fresh=fresh,
                crumb=breadcrumb("home", "بررسی قیمت"))


def _overview_keyboard(audit: dict) -> InlineKeyboardMarkup:
    rows = []
    for group in AUDIT_GROUPS:
        n = len(audit["groups"][group])
        if n:
            rows.append([InlineKeyboardButton(
                f"{GROUP_EMOJI[group]} {AUDIT_GROUP_FA[group]} ({fa_num(n)})",
                callback_data=f"priceaudit:{group}:0")])
    rows.append(home_row())
    return InlineKeyboardMarkup(rows)


def _item_lines(item: dict, index: int = 1) -> list[str]:
    title = " ".join(str(item.get("title") or "—").split())
    dkp = str(item.get("dkp") or "").strip()
    lines = [f"<b>{fa_num(index)}. {rich(title)}</b>"]
    if dkp:
        lines.append(kv("شناسه", f"DKP-{dkp}"))
    lines.append(kv("قیمت فعلی دیجی‌کالا", fmt_rial(item["current_rial"])))
    lines.append(kv("قیمت خرید (۷۰٪ باسلام)", fmt_rial(item["purchase_rial"])))
    lines.append(kv("قیمت هدف", fmt_rial(item["target_rial"])))
    if "below_target" in item.get("groups", []):
        step = item.get("step_pct") or 5.0
        lines.append(kv(
            "فاصله تا هدف",
            f"{fa_num(round(item['gap_pct'], 1))}٪ — "
            f"{fa_num(item['weeks_remaining'])} هفته با رشد هفتگی "
            f"{fa_num(step)}٪"))
        if item.get("ramp_status") == "blocked":
            lines.append(kv("وضعیت رشد", "مسدود — گام هفتگی کمتر"))
    elif item.get("above_target_pct", 0) > 0:
        lines.append(kv("بالاتر از هدف",
                        f"{fa_num(round(item['above_target_pct'], 1))}٪"))
    basalam = fmt_toman(item.get("basalam_price_toman") or 0)
    if (item.get("basalam_primary_toman") or 0) != (item.get("basalam_price_toman") or 0):
        basalam += f" (بدون تخفیف {fmt_toman(item['basalam_primary_toman'])})"
    lines.append(kv("قیمت باسلام", basalam))
    lines.append(kv("حاشیه نسبت به خرید",
                    f"{fa_num(round(item['margin_vs_purchase_pct'], 1))}٪"))
    return lines


def _group_view(audit: dict, group: str, page: int, fresh: str):
    group = AUDIT_GROUP_ALIASES.get(group, group)
    items = audit["groups"].get(group, [])
    total_pages = max(1, (len(items) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    rows = items[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
    blocks = ["\n".join(_item_lines(item, page * PAGE_SIZE + i))
              for i, item in enumerate(rows, start=1)]
    lines = join_blocks(blocks)
    if not rows:
        lines = ["در این گروه کالایی نیست."]
    else:
        lines += ["", page_text(page + 1, total_pages, len(items))]
    text = card(
        "💡", f"بررسی قیمت — {AUDIT_GROUP_FA[group]}",
        key=f"<b>{fa_num(len(items))} کالا</b> در این گروه",
        lines=lines, fresh=fresh,
        crumb=breadcrumb("home", "بررسی قیمت", AUDIT_GROUP_FA[group]))
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(
            "قبلی ▶", callback_data=f"priceaudit:{group}:{page - 1}"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(
            "◀ بعدی", callback_data=f"priceaudit:{group}:{page + 1}"))
    kb_rows = ([nav] if nav else []) + footer_rows("priceaudit:home")
    return text, InlineKeyboardMarkup(kb_rows)


async def price_audit_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    remember_view(context, "suggest", 0)
    audit, fresh = await _audit()
    if audit["active_total"] == 0:
        await update.message.reply_text(
            empty_state("💡", "بررسی قیمت", "هنوز تنوع فعالی در دیتابیس نیست.", fresh),
            reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML")
        return
    await update.message.reply_text(
        _overview_text(audit, fresh),
        reply_markup=_overview_keyboard(audit), parse_mode="HTML")


# Old name kept: /suggest, more:suggest and refresh reopen call it.
suggest_command = price_audit_command


async def price_audit_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    answer_query(query)
    data = query.data or ""
    audit, fresh = await _audit()
    if data == "priceaudit:home":
        await query.edit_message_text(
            _overview_text(audit, fresh),
            reply_markup=_overview_keyboard(audit), parse_mode="HTML")
        return
    parts = data.split(":")
    group = parts[1] if len(parts) > 1 else ""
    group = AUDIT_GROUP_ALIASES.get(group, group)
    try:
        page = int(parts[2]) if len(parts) > 2 else 0
    except ValueError:
        page = 0
    if group not in AUDIT_GROUPS:
        await query.edit_message_text(
            _overview_text(audit, fresh),
            reply_markup=_overview_keyboard(audit), parse_mode="HTML")
        return
    text, kb = _group_view(audit, group, page, fresh)
    await query.edit_message_text(text, reply_markup=kb, parse_mode="HTML")
