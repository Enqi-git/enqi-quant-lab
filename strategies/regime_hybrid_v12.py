"""Long-only v12. One entry per trend, trailing stop optional, better ADX momentum filter to reduce over-trading in SOL like assets. Pure numpy, closed bar eval, open[t+1] fill."""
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

def generate_signals(bars, params=None) -> list[int]:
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
    o = np.array([b['open'] for b in bars])
    h = np.array([b['high'] for b in bars])
    l = np.array([b['low'] for b in bars])
    c = np.array([b['close'] for b in bars])
    emaf = _ema(c, fast)
    emam = _ema(c, mid)
    emas = _ema(c, slow)
    adx_val = _adx(h, l, adx_n)
    rsi_val = _rsi(c, rsi_n)
    tr = np.maximum(h - l, np.maximum(np.abs(h - np.roll(c, 1)), np.abs(l - np.roll(c, 1))))
    atr = _wilder(tr, atr_n)
    atr = np.maximum(atr, 1e-8)
    slope = np.zeros(len(c))
    for i in range(lookback, len(c)):
        slope[i] = (emas[i] - emas[i - lookback]) / lookback
    adx_mom = np.zeros(len(c))
    for i in range(1, len(c)):
        adx_mom[i] = adx_val[i] - adx_val[i - 1]
    signals = [0] * len(bars)
    in_trend = False
    entry_price = 0.0
    for i in range(max(slow, adx_n * 2, lookback) + 1, len(bars) - 1):
        if emaf[i] > emam[i] and emam[i] > emas[i] and adx_val[i] > trend and slope[i] > 0 and adx_mom[i] > 0:
            in_trend = True
        elif emaf[i] < emas[i] or adx_val[i] < trend - 5:
            in_trend = False
            if signals[i] == 0:
                signals[i] = -1
            entry_price = 0.0
            continue
        if not in_trend:
            continue
        pullback = emam[i] - atr_mult * atr[i]
        if c[i] >= pullback and rsi_val[i] < 65 and signals[i] == 0 and entry_price == 0.0:
            signals[i] = 1
            entry_price = o[i + 1]  # approx
        if trail_atr > 0 and entry_price > 0:
            trail_level = c[i] - trail_atr * atr[i]
            if l[i] < trail_level:
                signals[i] = -1
                entry_price = 0.0
    return signals
