"""Charts with matplotlib (Agg backend, no display needed).

Labels are in English to avoid Persian-font issues in headless rendering;
values are the same numbers shown in the Persian bot text.
"""
from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", dpi=150)
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def sales_chart(days: list[str], amounts: list[float], title: str = "Daily sales") -> bytes:
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(days, amounts)
    ax.set_title(title)
    ax.set_ylabel("Amount (Toman)")
    ax.tick_params(axis="x", rotation=45)
    fig.tight_layout()
    return _png(fig)


def forecast_chart(history: list[float], forecast_values: list[float], title: str = "Sales forecast") -> bytes:
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(range(len(history)), history, marker="o", label="History")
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
