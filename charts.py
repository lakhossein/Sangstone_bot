"""Charts with matplotlib (Agg backend, no display needed).

v1.1.0: all chart text is Persian (Shamsi dates, Persian digits) —
rendered with Noto Sans Arabic + arabic_reshaper + python-bidi, which
shape and order Persian text correctly in headless rendering (verified
by rendering a test chart and reading it back). If those libraries or
the font are missing, labels fall back to plain text rather than
crashing the chart. Values are the same numbers shown in the Persian
bot text.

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

try:
    import arabic_reshaper as _reshaper
    from bidi.algorithm import get_display as _bidi_display

    def _fa(text: str) -> str:
        return _bidi_display(_reshaper.reshape(str(text)))
except Exception:  # pragma: no cover - fallback: plain text
    def _fa(text: str) -> str:
        return str(text)


def _set_persian_font() -> None:
    try:
        for f in font_manager.fontManager.ttflist:
            if "NotoSansArabic" in f.fname and "Regular" in f.fname:
                font_manager.fontManager.addfont(f.fname)
                plt.rcParams["font.family"] = font_manager.FontProperties(
                    fname=f.fname).get_name()
                return
    except Exception:
        pass


_set_persian_font()


def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", dpi=150)
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def sales_chart(days: list[str], amounts: list[float], title: str = "فروش روزانه") -> bytes:
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar([_fa(d) for d in days], amounts)
    ax.set_title(_fa(title))
    ax.set_ylabel(_fa("مبلغ (تومان)"))
    ax.tick_params(axis="x", rotation=45)
    fig.tight_layout()
    return _png(fig)


def forecast_chart(history: list[float], forecast_values: list[float], title: str = "پیش‌بینی فروش") -> bytes:
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(range(len(history)), history, marker="o", label=_fa("گذشته"))
    if history:
        start = len(history) - 1
        ax.plot(
            range(start, start + len(forecast_values) + 1),
            [history[-1]] + list(forecast_values),
            marker="s",
            linestyle="--",
            label=_fa("پیش‌بینی"),
        )
    else:
        ax.plot(range(len(forecast_values)), forecast_values, marker="s", linestyle="--", label=_fa("پیش‌بینی"))
    ax.set_title(_fa(title))
    ax.set_ylabel(_fa("مبلغ (تومان)"))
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
    from utils import fmt_jalali_short

    history = await list_sales_history_db(db_path, 30)
    amounts = [float(h["amount"]) for h in history]
    labels = [fmt_jalali_short(h["day"]) for h in history[-14:]]
    sales_png, forecast_png = await asyncio.gather(
        asyncio.to_thread(sales_chart, labels, amounts[-14:], "فروش روزانه — ۱۴ روز گذشته"),
        asyncio.to_thread(forecast_chart, amounts, forecast_series(amounts, 30), "پیش‌بینی فروش — ۳۰ روز آینده"),
    )
    save_cached_chart("sales", sales_png, stamp)
    save_cached_chart("forecast", forecast_png, stamp)
    return {"sales": len(sales_png), "forecast": len(forecast_png)}
