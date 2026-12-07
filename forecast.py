"""Sales forecast: simple, explainable moving-average + linear trend.

No ML dependency, no invented seasonality. Given daily amounts (oldest
first), returns 7-day and 30-day totals and the daily series used for charts.
"""
from __future__ import annotations


def _trend(daily: list[float]) -> float:
    """Slope per day from a least-squares line; 0 when not enough data."""
    n = len(daily)
    if n < 2:
        return 0.0
    xs = list(range(n))
    mx = sum(xs) / n
    my = sum(daily) / n
    denom = sum((x - mx) ** 2 for x in xs)
    if denom == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, daily)) / denom


def forecast(daily_amounts: list[float]) -> dict:
    """Return {'avg_7d', 'daily_forecast', 'total_7d', 'total_30d', 'trend_per_day'}."""
    if not daily_amounts:
        return {"avg_7d": 0.0, "daily_forecast": 0.0, "total_7d": 0.0, "total_30d": 0.0, "trend_per_day": 0.0}
    recent = daily_amounts[-7:]
    avg = sum(recent) / len(recent)
    slope = _trend(daily_amounts)
    # Daily forecast: recent average nudged by trend, never negative.
    daily = max(0.0, avg + slope)
    return {
        "avg_7d": avg,
        "daily_forecast": daily,
        "total_7d": daily * 7,
        "total_30d": daily * 30,
        "trend_per_day": slope,
    }


def forecast_series(daily_amounts: list[float], days: int = 7) -> list[float]:
    """Per-day forecast series for charting (flat daily forecast)."""
    f = forecast(daily_amounts)
    return [f["daily_forecast"]] * days
