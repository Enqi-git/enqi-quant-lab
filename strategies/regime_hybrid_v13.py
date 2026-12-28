"""Long-only v13. Fix v12's real flaw: in strong uptrends price never pulls back, so v12 stayed in cash while the market ran. Add a breakout branch (close > prior N-bar high) on top of pullback entry, plus ATR chandelier trailing stop. Closed-bar evaluation only, fills at next bar open."""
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
    if len(high) > 2 * period + 1:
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
    p = params or {}
    fast = int(p.get("ema_fast", 20))
    mid = int(p.get("ema_mid", 50))
    slow = int(p.get("ema_long", 200))
    brk_n = int(p.get("breakout_len", 24))
    adx_n = int(p.get("adx_length", 14))
    atr_n = int(p.get("atr_length", 14))
    rsi_n = int(p.get("rsi_length", 14))
    adx_min = float(p.get("adx_min", 20.0))
    trail_atr = float(p.get("trail_atr", 3.0))
    use_pullback = bool(p.get("use_pullback", True))
    if not 0 < fast < mid < slow or min(brk_n, adx_n, atr_n, rsi_n) < 1:
        raise ValueError("invalid periods")

    h = np.array([b["high"] for b in bars], dtype=float)
    l = np.array([b["low"] for b in bars], dtype=float)
    c = np.array([b["close"] for b in bars], dtype=float)
    n = len(bars)
    emaf = _ema(c, fast)
    emam = _ema(c, mid)
    emas = _ema(c, slow)
    adx_val = _adx(h, l, adx_n)
    rsi_val = _rsi(c, rsi_n)
    tr = np.maximum(h - l, np.maximum(np.abs(h - np.roll(c, 1)), np.abs(l - np.roll(c, 1))))
    atr = np.maximum(_wilder(tr, atr_n), 1e-8)
    slope = np.zeros(n)
    for i in range(slow, n):
        slope[i] = emas[i] - emas[i - slow]

    signals = [0] * n
    in_pos = False
    peak = 0.0
    start = max(slow, adx_n * 2, brk_n) + 1
    for i in range(start, n - 1):
        trend_up = emam[i] > emas[i] and slope[i] > 0
        if not in_pos:
            if trend_up and adx_val[i] >= adx_min:
                high_prior = h[i - brk_n:i].max()
                breakout = c[i] > high_prior
                pullback = use_pullback and c[i] > emam[i] and c[i] <= emam[i] + 0.6 * atr[i] and rsi_val[i] < 65
                if breakout or pullback:
                    signals[i] = 1
                    in_pos = True
                    peak = c[i]
        else:
            if c[i] > peak:
                peak = c[i]
            stop_level = peak - trail_atr * atr[i]
            broke_trend = emaf[i] < emam[i] or emam[i] < emas[i]
            if c[i] < stop_level or broke_trend:
                signals[i] = -1
                in_pos = False
                peak = 0.0
    return signals
