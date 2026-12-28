"""Causal counterpart to regime_hybrid_v12, for 4h closed bars.

Preserve the original trend activation/reset and first qualifying buy per
trend. The engine owns fills and hard stops. Optional trail_atr uses the
prior close-based ratchet, not an intrabar fill or an assumed position.
"""
import numpy as np


def _ema(x, period):
    y = x.copy()
    alpha = 2.0 / (period + 1)
    for t in range(1, len(x)):
        y[t] = y[t - 1] + alpha * (x[t] - y[t - 1])
    return y


def _wilder(x, period):
    y = np.zeros_like(x, dtype=float)
    if len(x) >= period:
        y[period - 1] = x[:period].mean()
        for t in range(period, len(x)):
            y[t] = (y[t - 1] * (period - 1) + x[t]) / period
    return y


def _adx(high, low, period):
    up, down = np.diff(high), -np.diff(low)
    pos = _wilder(np.where((up > down) & (up > 0), up, 0.0), period)
    neg = _wilder(np.where((down > up) & (down > 0), down, 0.0), period)
    total = pos + neg
    dx = np.divide(100 * np.abs(pos - neg), total, out=np.zeros_like(total), where=total > 0)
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


def _first_in_regime(setup, bull):
    """Only the first eligible observation since the last non-bullish bar."""
    idx = np.arange(len(bull))
    reset = np.maximum.accumulate(np.where(~bull, idx, -1))
    last = np.maximum.accumulate(np.where(setup, idx, -1))
    return setup & (np.r_[-1, last[:-1]] <= reset)


def _trail_exit(close, atr, bull, buy, multiple):
    """A price indicator anchored to a signal, independent of the fill path."""
    # Compare close[t] with the ratchet through t-1, then update the line.
    line = np.full(len(close), -np.inf)
    for t in range(len(close)):
        if buy[t]:
            line[t] = close[t] - multiple * atr[t]
        elif t and bull[t] and np.isfinite(line[t - 1]):
            line[t] = max(line[t - 1], close[t] - multiple * atr[t])
    return close <= np.r_[-np.inf, line[:-1]]


def generate_signals(bars, params=None) -> list[int]:
    """Evaluate close[t] for execution by the engine at open[t+1]."""
    p = params or {}
    fast = int(p.get("ema_fast", 20))
    mid = int(p.get("ema_mid", 50))
    slow = int(p.get("ema_long", 200))
    lookback = int(p.get("slope_lookback", 24))
    adx_n = int(p.get("adx_length", 14))
    atr_n = int(p.get("atr_length", 14))
    rsi_n = int(p.get("rsi_length", 14))
    trend = float(p.get("adx_trend", 25.0))
    atr_mult = float(p.get("pullback_atr", 1.5))
    trail_atr = float(p.get("trail_atr", 0.0))  # 0 to disable
    if not 0 < fast < mid < slow or min(lookback, adx_n, atr_n, rsi_n) < 1:
        raise ValueError("Invalid periods")
    if not np.isfinite([trend, atr_mult, trail_atr]).all() or not (
        5 < trend < 100 and atr_mult > 0 and trail_atr >= 0
    ):
        raise ValueError("Invalid ADX or ATR parameters")
    n = len(bars)
    first = max(slow, adx_n * 2, lookback, rsi_n, atr_n) + 1
    if n <= first:
        return [0] * n
    h, l, c = (np.array([b[k] for b in bars], dtype=float)
               for k in ("high", "low", "close"))
    if not (np.isfinite([h, l, c]).all() and
            np.all((l > 0) & (l <= c) & (c <= h))):
        raise ValueError("Expected finite positive low <= close <= high")

    f, m, long_ema = (_ema(c, length) for length in (fast, mid, slow))
    adx = _adx(h, l, adx_n)
    rsi = _rsi(c, rsi_n)
    previous = np.r_[c[0], c[:-1]]
    atr = _wilder(np.maximum(h, previous) - np.minimum(l, previous), atr_n)
    rising = np.zeros(n, dtype=bool)
    rising[lookback:] = long_ema[lookback:] > long_ema[:-lookback]

    # A trend persists until a reset. A stop or ignored buy does not
    # authorize another buy within the same trend.
    activate = ((f > m) & (m > long_ema) & rising & (adx > trend)
                & np.r_[False, adx[1:] > adx[:-1]])
    reset = (f < long_ema) | (adx < trend - 5.0)
    activate[:first] = False
    reset[:first] = False
    idx = np.arange(n)
    last_on = np.maximum.accumulate(np.where(activate, idx, -1))
    last_off = np.maximum.accumulate(np.where(reset, idx, -1))
    bull = last_on > last_off
    setup = bull & (c >= m - atr_mult * atr) & (rsi < 65)
    buy = _first_in_regime(setup, bull)
    sell = reset.copy()
    if trail_atr:
        sell |= _trail_exit(c, atr, bull, buy, trail_atr)
    return np.where(sell, -1, buy).tolist()
