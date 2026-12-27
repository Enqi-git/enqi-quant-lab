"""EMA + BBW v2. One optional fast-EMA reclaim per qualifying bullish cross.

Evaluate closed bars only. The engine fills at the next open and must ignore
buy signals while long. No fill history, position state or extra signal shift.
"""

import numpy as np


def _ema(close, period):
    out = close.copy()
    alpha = 2.0 / (period + 1)
    for i in range(1, close.size):
        out[i] = out[i - 1] + alpha * (close[i] - out[i - 1])
    return out


def _bbw_allowed(close):
    period, lookback = 20, 72
    first = period - 1 + lookback
    allowed = np.zeros(close.size, dtype=bool)
    if close.size <= first:
        return allowed

    windows = np.lib.stride_tricks.sliding_window_view
    prices = windows(close, period)
    width = 4.0 * prices.std(axis=1) / prices.mean(axis=1)
    # Each row ends with the current width. Exclude it from the threshold.
    rows = windows(width, lookback + 1)
    threshold = np.percentile(rows[:, :-1], 25, axis=1)
    allowed[first:] = rows[:, -1] > threshold
    return allowed


def generate_signals(bars, params=None):
    """Return 1 (buy), -1 (exit) or 0 (no order) for each bar, as in v1."""
    p = params or {}
    fast, slow = int(p.get("fast", 12)), int(p.get("slow", 26))
    if not 0 < fast < slow:
        raise ValueError("Require 0 < fast < slow")
    close = np.array([bar["close"] for bar in bars], dtype=float)
    if not np.all(np.isfinite(close) & (close > 0)):
        raise ValueError("Expected finite positive close prices")
    if close.size < 2:
        return [0] * close.size

    fast_ema = _ema(close, fast)
    gap = fast_ema - _ema(close, slow)
    up = np.r_[False, (gap[:-1] <= 0) & (gap[1:] > 0)]
    down = np.r_[False, (gap[:-1] >= 0) & (gap[1:] < 0)]
    allowed = _bbw_allowed(close)
    entry = up & allowed

    # A rejected crossover cannot open a second entry path. Index 0 is
    # always ineligible and serves as the sentinel before the first cross.
    idx = np.arange(close.size)
    last_up = np.maximum.accumulate(np.where(up, idx, 0))
    reclaim = np.r_[False, (close[:-1] <= fast_ema[:-1]) & (close[1:] > fast_ema[1:])]
    candidate = (gap > 0) & ~up & entry[last_up] & allowed & reclaim

    # Count opportunities, not fills. Even an ignored buy consumes this chance.
    last_candidate = np.maximum.accumulate(np.where(candidate, idx, 0))
    previous = np.r_[0, last_candidate[:-1]]
    retry = candidate & (previous < last_up)
    return np.where(down, -1, entry | retry).tolist()
