"""Long-only v11. Better regime with ADX slope and dynamic pullback using ATR, evaluate closed bar t, fill at open[t+1].

Pullback requires rising EMA200 (positive slope), strong ADX with positive momentum, price above EMA50 - dynamic ATR band.
Emit once per contiguous setup. Pure numpy, no future leak.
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

def generate_signals(bars, params=None) -> list[int]:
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
    atr_mult = float(p.get("pullback_atr", 1.0))  # new dynamic pullback
    if not 0 < fast < mid < slow or min(lookback, adx_n, atr_n, rsi_n, bb_n) < 1:
        raise ValueError("Require positive periods and ema_fast < ema_mid < ema_long")
    if not (0 < trend < 100) or not (0 < weak < trend) or floor <= 0 or atr_mult <= 0:
        raise ValueError("Invalid filter params")
    o = np.array([b['open'] for b in bars])
    h = np.array([b['high'] for b in bars])
    l = np.array([b['low'] for b in bars])
    c = np.array([b['close'] for b in bars])
    emaf = _ema(c, fast)
    emam = _ema(c, mid)
    emas = _ema(c, slow)
    adx_val = _adx(h, l, adx_n)
    rsi_val = _rsi(c, rsi_n)
    atr = _wilder(np.maximum(h - l, np.maximum(np.abs(h - np.roll(c, 1)), np.abs(l - np.roll(c, 1)))), atr_n)
    atr = np.maximum(atr, 1e-8)
    slope = (emas[lookback:] - emas[:-lookback]) / lookback
    slope = np.concatenate((np.zeros(lookback), slope))
    bb_mid = _ema(c, bb_n)
    bb_std = np.zeros_like(c)
    for i in range(bb_n, len(c)):
        bb_std[i] = np.std(c[i - bb_n:i])
    bb_upper = bb_mid + band_mult * bb_std
    bb_lower = bb_mid - band_mult * bb_std
    signals = [0] * len(bars)
    in_setup = False
    for i in range(max(slow, adx_n * 2, bb_n, lookback) + 1, len(bars) - 1):
        if adx_val[i] < trend or slope[i] <= 0 or emaf[i] <= emam[i]:
            in_setup = False
            if signals[i] == 0 and emaf[i] <= emas[i]:  # exit on trend break
                signals[i] = -1
            continue
        pullback_level = emam[i] - atr_mult * atr[i]
        if c[i] >= pullback_level and rsi_val[i] < 70 and l[i] > bb_lower[i]:
            if not in_setup:
                signals[i] = 1
                in_setup = True
        else:
            in_setup = False
    return signals
