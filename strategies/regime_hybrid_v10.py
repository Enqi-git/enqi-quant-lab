"""Long-only v10. Evaluate closed bar t, fill at open[t+1] in the engine.

A pullback requires rising EMA200, strong ADX and price support at EMA50.
Emit once per contiguous setup. The engine owns positions, fees and TP/SL.
"""
import numpy as np


def _ema(x, period):
    y = x.copy()
    alpha = 2.0 / (period + 1)
    for t in range(1, len(x)):
        y[t] = y[t - 1] + alpha * (x[t] - y[t - 1])
    return y


def _wilder(x, period):
    """Seed with one full window, then use only the latest observation."""
    y = np.zeros_like(x, dtype=float)
    if len(x) >= period:
        y[period - 1] = x[:period].mean()
        for t in range(period, len(x)):
            y[t] = (y[t - 1] * (period - 1) + x[t]) / period
    return y


def _adx(high, low, period):
    # The common smoothed true-range denominator cancels in DX.
    up, down = np.diff(high), -np.diff(low)
    pos = _wilder(np.where((up > down) & (up > 0), up, 0.0), period)
    neg = _wilder(np.where((down > up) & (down > 0), down, 0.0), period)
    total = pos + neg
    dx = np.divide(100 * np.abs(pos - neg), total,
                   out=np.zeros_like(total), where=total > 0)
    # Match v9's first ADX at index 2*period, using DX[period+1:2*period+1].
    adx = np.zeros_like(high)
    adx[period + 1:] = _wilder(dx[period:], period)
    return adx


def _rsi(close, period):
    change = np.diff(close)
    gain = _wilder(np.maximum(change, 0.0), period)
    loss = _wilder(np.maximum(-change, 0.0), period)
    total = gain + loss
    rsi = np.full_like(close, 50.0)
    np.divide(100 * gain, total, out=rsi[1:], where=total > 0)
    return rsi


def generate_signals(bars, params=None) -> list[int]:
    """Return 1 for a buy event, -1 for exit and 0 for no order."""
    p = params or {}
    fast = int(p.get("ema_fast", 20))
    mid = int(p.get("ema_mid", 50))
    slow = int(p.get("ema_long", 200))
    lookback = int(p.get("slope_lookback", 24))
    adx_n = int(p.get("adx_length", 14))
    atr_n = int(p.get("atr_length", 14))
    rsi_n = int(p.get("rsi_length", 14))
    bb_n = int(p.get("bb_length", 20))
    trend = float(p.get("adx_trend", 25.0))
    weak = float(p.get("adx_range", 20.0))
    floor = float(p.get("min_atr_ratio", 0.005))
    band_mult = float(p.get("bb_mult", 2.0))
    atr_mult = float(p.get("trail_atr", 2.5))
    if not 0 < fast < mid < slow or min(lookback, adx_n, atr_n, rsi_n, bb_n) < 1:
        raise ValueError("Require positive periods and ema_fast < ema_mid < ema_long")
    if not (0 <= weak < trend <= 100 and floor >= 0 and band_mult > 0 and atr_mult > 0):
        raise ValueError("Invalid ADX, volatility or band parameters")

    n = len(bars)
    # Same first observation as v9 (228 by default), without its internal lag.
    first = max(slow + lookback, bb_n + 1, atr_n + 2, 2 * adx_n + 2, rsi_n + 2) + 4
    if n <= first:
        return [0] * n
    high, low, close = (np.array([bar[k] for bar in bars], dtype=float)
                        for k in ("high", "low", "close"))
    if not (np.isfinite([high, low, close]).all() and
            np.all((low > 0) & (low <= close) & (close <= high))):
        raise ValueError("Expected finite positive prices with low <= close <= high")

    f, m, long_ema = (_ema(close, period) for period in (fast, mid, slow))
    prev = np.r_[close[0], close[:-1]]
    tr = np.maximum(high, prev) - np.minimum(low, prev)
    atr = _wilder(tr, atr_n)
    adx = _adx(high, low, adx_n)
    rsi = _rsi(close, rsi_n)
    rising = np.zeros(n, dtype=bool)
    rising[lookback:] = long_ema[lookback:] > long_ema[:-lookback]

    # Keep v9's low-ADX profit-taking logic. An ATR floor gates buys only.
    windows = np.lib.stride_tricks.sliding_window_view(close, bb_n)
    mean = windows.mean(axis=1)
    upper = mean + band_mult * windows.std(axis=1)
    tail = close[bb_n - 1:]
    range_exit = np.zeros(n, dtype=bool)
    range_exit[bb_n - 1:] = (((tail >= mean) & (rsi[bb_n - 1:] > 55))
                             | (tail >= 0.99 * upper))
    # EMA minus ATR is a moving threshold, not a ratcheting trailing stop.
    sell = ((f <= m) | (close < f - atr_mult * atr) | (rsi > 78)
            | ((adx <= weak) & range_exit))
    setup = (rising & (adx >= trend) & (f > m) & (close >= m)
             & (close <= f * 1.005) & (rsi < 70) & (atr / close >= floor)
             & ~sell)
    setup[:first] = False
    buy = setup & ~np.r_[False, setup[:-1]]
    sell[:first] = False
    return np.where(sell, -1, buy).tolist()
