"""Per-tank consumption forecasting and run-out risk.

Model: multiplicative weekday profile x exponentially smoothed level (a light Holt-Winters
without trend), fitted per tank on daily telemetry. Uncertainty comes from the
empirical spread of one-step-ahead errors, so P90 run-out dates reflect each tank's own noise.
A backtest over the last 14 days compares the model with the naive "last-7-day average"
that a planner's spreadsheet would use.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

Z90 = 1.2816


@dataclass
class TankForecast:
    customer_id: str
    daily_mean: list[float]  # forecast kg/day for horizon days, starting today
    daily_sigma: float  # sd of daily error (kg)
    weekday_factors: list[float]
    mape_model: float
    mape_naive: float

    def cumulative(self, days: float, quantile: float = 0.5) -> float:
        """Expected kg used over ``days`` from now (fractional days allowed)."""
        whole = int(days)
        used = sum(self.daily_mean[:whole])
        if whole < len(self.daily_mean):
            used += self.daily_mean[whole] * (days - whole)
        if quantile != 0.5:
            z = Z90 if quantile >= 0.9 else -Z90 if quantile <= 0.1 else 0.0
            used += z * self.daily_sigma * math.sqrt(max(days, 1e-9))
        return max(used, 0.0)


def _fit(series: np.ndarray, start_weekday: int, alpha: float = 0.25) -> tuple[float, list[float], list[float]]:
    """Return final smoothed level, weekday factors, one-step errors."""
    n = len(series)
    wd = [(start_weekday + i) % 7 for i in range(n)]
    base = series[: min(28, n)].mean() or 1.0
    factors = []
    for d in range(7):
        vals = [series[i] for i in range(min(28, n)) if wd[i] == d]
        factors.append((np.mean(vals) / base) if vals else 1.0)
    mean_f = float(np.mean(factors))
    factors = [f / mean_f for f in factors]
    level = base
    errors: list[float] = []
    for i in range(n):
        pred = level * factors[wd[i]]
        errors.append(float(series[i] - pred))
        level = alpha * (series[i] / max(factors[wd[i]], 1e-6)) + (1 - alpha) * level
    return level, factors, errors


def _mape(actual: list[float], pred: list[float]) -> float:
    pairs = [(a, p) for a, p in zip(actual, pred) if a > 1]
    return float(np.mean([abs(a - p) / a for a, p in pairs])) if pairs else 0.0


def forecast_tank(
    customer_id: str, history: list[float], weekday_today: int, horizon: int = 14, backtest_days: int = 14
) -> TankForecast:
    series = np.asarray(history, dtype=float)
    n = len(series)
    start_wd = (weekday_today - n) % 7

    # backtest: fit on the first n - backtest_days, predict the rest one day at a time
    train = series[: n - backtest_days]
    level, factors, _ = _fit(train, start_wd)
    preds, naive = [], []
    for j in range(backtest_days):
        i = n - backtest_days + j
        wd = (start_wd + i) % 7
        preds.append(level * factors[wd])
        naive.append(float(series[max(0, i - 7): i].mean()))
        level = 0.25 * (series[i] / max(factors[wd], 1e-6)) + 0.75 * level
    mape_model = _mape(list(series[n - backtest_days:]), preds)
    mape_naive = _mape(list(series[n - backtest_days:]), naive)

    level, factors, errors = _fit(series, start_wd)
    sigma = float(np.std(errors[7:])) if len(errors) > 8 else float(level * 0.15)
    daily = [float(level * factors[(weekday_today + h) % 7]) for h in range(horizon)]
    return TankForecast(customer_id, daily, sigma, [float(f) for f in factors], float(mape_model), float(mape_naive))


def runout_day(level_kg: float, threshold_kg: float, fc: TankForecast, quantile: float = 0.9) -> float:
    """Fractional days until the tank reaches ``threshold_kg`` (inf if beyond the horizon)."""
    if level_kg <= threshold_kg:
        return 0.0
    lo, hi = 0.0, float(len(fc.daily_mean))
    if level_kg - fc.cumulative(hi, quantile) > threshold_kg:
        return math.inf
    for _ in range(40):
        mid = (lo + hi) / 2
        if level_kg - fc.cumulative(mid, quantile) > threshold_kg:
            lo = mid
        else:
            hi = mid
    return round(hi, 3)


def forecast_all(history: dict[str, list[float]], weekday_today: int, horizon: int = 14) -> dict[str, TankForecast]:
    return {cid: forecast_tank(cid, h, weekday_today, horizon) for cid, h in history.items()}
