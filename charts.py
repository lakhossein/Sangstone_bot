"""Charts with matplotlib (Agg backend, no display needed).

v1.1.0: all chart text is Persian (Shamsi dates, Persian digits) —
rendered with Noto Sans Arabic + arabic_reshaper + python-bidi, which
shape and order Persian text correctly in headless rendering (verified
by rendering a test chart and reading it back). If those libraries or
the font are missing, labels fall back to plain text rather than
crashing the chart. Values are the same numbers shown in the Persian
bot text.
"""
from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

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
