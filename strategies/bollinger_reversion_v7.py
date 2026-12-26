"""策略: bollinger_reversion_v7 | 说明: v7 修复 v6 在 close<=EMA200 时 continue 跳过卖出判断导致的大回撤；趋势过滤只限制买入，卖出独立判断；ATR 波动过滤 + 跌破下轨/上穿中轨止盈。"""

import numpy as np


def _ema(values, length):
    out = np.empty_like(values, dtype=float)
    alpha = 2.0 / (length + 1.0)
    out[0] = values[0]
    for i in range(1, len(values)):
        out[i] = out[i - 1] + alpha * (values[i] - out[i - 1])
    return out


def _rsi_wilder(close, length):
    out = np.full(len(close), 50.0)
    if len(close) <= length:
        return out
    delta = np.diff(close)
    gain = np.where(delta > 0, delta, 0.0)
    loss = np.where(delta < 0, -delta, 0.0)
    avg_gain = gain[:length].mean()
    avg_loss = loss[:length].mean()
    for i in range(length, len(close)):
        avg_gain = (avg_gain * (length - 1) + gain[i - 1]) / length
        avg_loss = (avg_loss * (length - 1) + loss[i - 1]) / length
        out[i] = 100.0 if avg_loss == 0 else 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)
    return out


def _atr(bars, length):
    n = len(bars)
    out = np.zeros(n)
    tr = np.zeros(n)
    for i in range(n):
        h = float(bars[i]["high"])
        l = float(bars[i]["low"])
        c_prev = float(bars[i - 1]["close"]) if i > 0 else float(bars[i]["close"])
        tr[i] = max(h - l, abs(h - c_prev), abs(l - c_prev))
    for i in range(n):
        if i < length:
            out[i] = tr[:i + 1].mean()
        else:
            out[i] = (out[i - 1] * (length - 1) + tr[i]) / length
    return out


def generate_signals(bars, params):
    """Bollinger Reversion v7
    - 买入：close > EMA200 趋势过滤 + 接近下轨/回踩中轨 + 量能 + RSI 不过热 + ATR 波动率下限
    - 卖出：完全独立于趋势过滤，跌破下轨一定卖或 RSI 过热/触及上轨卖
    - 严格 shift(1)：只用 i-1 及更早数据，无状态，止损止盈交给引擎
    """
    p = params or {}
    bb_len = int(p.get("bb_length", 20))
    bb_mult = float(p.get("bb_mult", 2.0))
    vol_win = int(p.get("vol_window", 20))
    vol_mult = float(p.get("vol_mult", 0.8))
    rsi_len = int(p.get("rsi_length", 14))
    rsi_lower = float(p.get("rsi_lower", 60))
    rsi_upper = float(p.get("rsi_upper", 65))
    ema_len = int(p.get("ema_length", 200))
    atr_len = int(p.get("atr_length", 14))
    min_atr_ratio = float(p.get("min_atr_ratio", 0.006))

    n = len(bars)
    signals = [0] * n
    warmup = max(ema_len, bb_len + 1, vol_win, rsi_len + 1, atr_len + 1) + 5
    if n <= warmup:
        return signals

    close = np.array([float(b["close"]) for b in bars])
    volume = np.array([float(b["volume"]) for b in bars])
    ema = _ema(close, ema_len)
    rsi = _rsi_wilder(close, rsi_len)
    atr = _atr(bars, atr_len)

    for i in range(warmup, n):
        j = i - 1
        c = close[j]
        prices = close[j - bb_len + 1:j + 1]
        mid = prices.mean()
        std = prices.std(ddof=0)
        lo = mid - bb_mult * std
        hi = mid + bb_mult * std
        vma = volume[j - vol_win + 1:j + 1].mean()
        atr_ratio = atr[j] / c if c > 0 else 0.0

        # 卖出判断独立于趋势过滤：跌破下轨止损式退出或 RSI 过热/触上轨止盈
        if c < lo or c >= hi * 0.98 or rsi[j] >= rsi_upper:
            signals[i] = -1
            continue

        # 买入：需要趋势向上 + 波动率不过低 + 量能 + RSI 不过热
        if c <= ema[j] or atr_ratio < min_atr_ratio:
            continue
        if c <= lo * 1.02 and volume[j] > vma * vol_mult and rsi[j] <= rsi_lower:
            signals[i] = 1
        elif c < mid * 1.005 and close[j - 1] > mid and volume[j] > vma * vol_mult and rsi[j] <= rsi_lower:
            signals[i] = 1

    return signals
