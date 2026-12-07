"""Charts with matplotlib (Agg backend, no display needed).

v1.1.4 (user decision 2026-12-07 19:33): ALL text INSIDE chart
images is ENGLISH (Latin script) — Persian renders garbled inside
matplotlib images. Titles, axis labels, tick labels, legends and
annotations are English; date ticks are Gregorian month
abbreviations («Dec 7», via utils.fmt_chart_date). Bot TEXT
(messages, captions, buttons, Shamsi dates) stays Persian/Shamsi —
only the inside of the chart images changed. The font is DejaVu
Sans (matplotlib's default Latin font, covers A–Z, digits and the
em dash), NOT Noto Sans Arabic: that font was missing Latin glyphs
and the journal showed «Glyph 8212 (EM DASH) / 108 (l) / 112 (p)
missing from font(s) Noto Sans Arabic» on every render. The
arabic_reshaper / python-bidi shaping is gone with the Persian
labels — there is nothing left to shape. Any Persian string passed
to a chart function raises ValueError (fail fast, never render a
garbled chart).

v1.1.3 (performance): matplotlib rendering is SYNC CPU work
(measured 168–386 ms per chart) and used to run inline in the async
event loop, freezing BOTH platforms' polling for the whole render —
a chart page alone nearly consumed the 500 ms reply KPI. Charts are
now PRE-RENDERED once per refresh round (cache.refresh_all, data
only changes then) and cached as PNG files under data/charts/;
handlers serve the cached PNG (a few ms of file IO) and only render
in asyncio.to_thread as a fallback when the cache is missing/stale.
The cache is keyed by the sales_history cache_meta timestamp, so a
chart can never be served for newer data than it was rendered from.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

logger = logging.getLogger(__name__)

CHARTS_DIR = Path(__file__).resolve().parent / "data" / "charts"
CHART_KINDS = ("sales", "forecast")

# Persian/Arabic Unicode ranges — any char in them inside a chart
# string means a garbled label. (Arabic block, Arabic Supplement,
# Arabic Presentation Forms-A/B, Arabic-Indic + Extended Arabic-Indic
# digits, Arabic diacritics.)
_PERSIAN_RANGES = (
    (0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF),
    (0xFB50, 0xFDFF), (0xFE70, 0xFEFF),
)


def _assert_english(text: str) -> str:
    """Fail fast if a Persian/Arabic string reaches a chart (v1.1.4).
    Chart text must be English only — a garbled label must never be
    rendered and silently served from the cache."""
    text = str(text)
    for ch in text:
        cp = ord(ch)
        if any(lo <= cp <= hi for lo, hi in _PERSIAN_RANGES):
            raise ValueError(f"Persian text in chart (v1.1.4): {text!r}")
    return text


def _set_chart_font() -> None:
    """DejaVu Sans — matplotlib's default Latin font, covers A–Z,
    digits and the em dash used in chart titles. Explicitly NOT
    Noto Sans Arabic (missing Latin glyphs: EM DASH, 'l', 'p', …)."""
    try:
        for f in font_manager.fontManager.ttflist:
            if "DejaVuSans" in f.fname and f.fname.endswith("DejaVuSans.ttf"):
                font_manager.fontManager.addfont(f.fname)
                plt.rcParams["font.family"] = font_manager.FontProperties(
                    fname=f.fname).get_name()
                return
    except Exception:
        pass
    plt.rcParams["font.family"] = "DejaVu Sans"


_set_chart_font()


def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", dpi=150)
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def sales_chart(days: list[str], amounts: list[float], title: str = "Daily Sales") -> bytes:
    # v1.1.4: English only inside the chart — days are Gregorian
    # «Dec 7» labels (utils.fmt_chart_date), title/ylabel English.
    for d in days:
        _assert_english(d)
    _assert_english(title)
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(list(days), amounts)
    ax.set_title(title)
    ax.set_ylabel("Amount (Toman)")
    ax.tick_params(axis="x", rotation=45)
    fig.tight_layout()
    return _png(fig)


def forecast_chart(history: list[float], forecast_values: list[float], title: str = "Sales Forecast") -> bytes:
    # v1.1.4: English only — legend «Past» / «Forecast», title/ylabel English.
    _assert_english(title)
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(range(len(history)), history, marker="o", label="Past")
    if history:
        start = len(history) - 1
        ax.plot(
            range(start, start + len(forecast_values) + 1),
            [history[-1]] + list(forecast_values),
            marker="s",
            linestyle="--",
            label="Forecast",
        )
    else:
        ax.plot(range(len(forecast_values)), forecast_values, marker="s", linestyle="--", label="Forecast")
    ax.set_title(title)
    ax.set_ylabel("Amount (Toman)")
    ax.legend()
    fig.tight_layout()
    return _png(fig)


# --- v1.1.3 chart cache: pre-render once per refresh, serve from disk ---
def _chart_path(kind: str) -> Path:
    return CHARTS_DIR / f"{kind}.png"


def _stamp_path(kind: str) -> Path:
    return CHARTS_DIR / f"{kind}.json"


def load_cached_chart(kind: str, stamp: str | None) -> bytes | None:
    """Return the cached PNG if it was rendered for exactly this
    sales_history stamp (cache_meta last_updated_at); else None.
    A stamp mismatch means the data moved on — never serve a chart
    rendered from older data."""
    try:
        if not stamp:
            return None
        stamp_file = _stamp_path(kind)
        if not stamp_file.exists() or stamp_file.read_text(encoding="utf-8").strip() != stamp:
            return None
        png = _chart_path(kind)
        if not png.exists():
            return None
        data = png.read_bytes()
        return data if len(data) > 1000 else None
    except Exception as exc:
        logger.warning("chart cache read failed (%s): %s", kind, exc)
        return None


def save_cached_chart(kind: str, png: bytes, stamp: str) -> None:
    """Persist a rendered chart + its data stamp (atomic-ish: write
    temp then replace, so a reader never sees a half-written PNG)."""
    try:
        CHARTS_DIR.mkdir(parents=True, exist_ok=True)
        tmp = _chart_path(kind).with_suffix(".png.tmp")
        tmp.write_bytes(png)
        tmp.replace(_chart_path(kind))
        _stamp_path(kind).write_text(stamp, encoding="utf-8")
    except Exception as exc:
        logger.warning("chart cache write failed (%s): %s", kind, exc)


async def get_chart_png(kind: str, stamp: str | None, render) -> bytes:
    """Serve the cached chart, or render it off the event loop as a
    fallback (cache miss / stale stamp). `render` is a sync callable
    returning PNG bytes. Handler-side cost is a file read (~1 ms)
    on the hot path."""
    cached = load_cached_chart(kind, stamp)
    if cached is not None:
        return cached
    png = await asyncio.to_thread(render)
    if stamp:
        save_cached_chart(kind, png, stamp)
    return png


async def render_and_cache_charts(db_path: str, stamp: str) -> dict[str, int]:
    """Pre-render BOTH charts from the DB sales history (called at the
    end of a refresh round, when the data just changed). Renders run
    in threads so the event loop never blocks; returns {kind: bytes}."""
    from db import list_sales_history_db
    from forecast import forecast_series
    from utils import fmt_chart_date

    history = await list_sales_history_db(db_path, 30)
    amounts = [float(h["amount"]) for h in history]
    # v1.1.4: English date ticks («Dec 7») — NOT fmt_jalali_short.
    labels = [fmt_chart_date(h["day"]) for h in history[-14:]]
    sales_png, forecast_png = await asyncio.gather(
        asyncio.to_thread(sales_chart, labels, amounts[-14:], "Daily Sales — Last 14 Days"),
        asyncio.to_thread(forecast_chart, amounts, forecast_series(amounts, 30), "Sales Forecast — Next 30 Days"),
    )
    save_cached_chart("sales", sales_png, stamp)
    save_cached_chart("forecast", forecast_png, stamp)
    return {"sales": len(sales_png), "forecast": len(forecast_png)}
