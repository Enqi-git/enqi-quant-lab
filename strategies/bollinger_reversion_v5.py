"""策略: bollinger_reversion_v5 | 说明: v5: 标准递推EMA200趋势过滤 + BB(16,1.25)收回带内买入 + 量能确认(0.8) + Wilder RSI(55/70)，严格shift(1)、无状态。"""

import numpy as np


def _ema(values, length):
    """标准递推 EMA，返回与 values 等长的数组（前段为 SMA 初始化）。"""
    out = np.empty_like(values, dtype=float)
    alpha = 2.0 / (length + 1.0)
    out[0] = values[0]
    for i in range(1, len(values)):
        out[i] = out[i - 1] + alpha * (values[i] - out[i - 1])
    return out


def _rsi_wilder(close, length):
    """Wilder 平滑 RSI，返回与 close 等长数组，前 length 根为 50。"""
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
        if avg_loss == 0:
            out[i] = 100.0
        else:
            rs = avg_gain / avg_loss
            out[i] = 100.0 - 100.0 / (1.0 + rs)
    return out


def generate_signals(bars, params):
    """Bollinger Reversion v5
    - 标准递推 EMA200 趋势过滤：close > EMA200 才允许买入
    - 布林带 16 / 1.25：跌破下轨后收回带内（前一根在下轨外、当前收回）触发买入
    - 成交量确认：vol > MA(vol_window) * vol_mult（默认 0.8，较宽松）
    - Wilder RSI 过滤：rsi <= rsi_lower(55) 才买，rsi >= rsi_upper(70) 卖出
    - 常规退出：上穿中轨 或 RSI 超买
    - 严格 shift(1)：第 i 根信号只用 i-1 及更早的数据，引擎 next-bar 开盘成交
    - 无状态：不维护持仓，止损止盈交给引擎 stop_loss_pct / take_profit_pct
    """
    p = params or {}
    bb_len = int(p.get("bb_length", 16))
    bb_mult = float(p.get("bb_mult", 1.25))
    vol_win = int(p.get("vol_window", 20))
    vol_mult = float(p.get("vol_mult", 0.8))
    rsi_len = int(p.get("rsi_length", 14))
    rsi_lower = float(p.get("rsi_lower", 55))
    rsi_upper = float(p.get("rsi_upper", 70))
    ema_len = int(p.get("ema_length", 200))

    n = len(bars)
    signals = [0] * n
    warmup = max(ema_len, bb_len + 1, vol_win, rsi_len + 1) + 2
    if n <= warmup:
        return signals

    close = np.array([float(b["close"]) for b in bars])
    volume = np.array([float(b["volume"]) for b in bars])

    ema = _ema(close, ema_len)
    rsi = _rsi_wilder(close, rsi_len)

    for i in range(warmup, n):
        j = i - 1  # 决策只用 j 及更早的数据

        c = close[j]
        if c <= ema[j]:
            continue

        prices = close[j - bb_len + 1:j + 1]
        mid = prices.mean()
        std = prices.std(ddof=0)
        lo = mid - bb_mult * std
        hi = mid + bb_mult * std

        prev_c = close[j - 1]
        prev_prices = close[j - bb_len:j]
        prev_mid = prev_prices.mean()
        prev_lo = prev_mid - bb_mult * prev_prices.std(ddof=0)

        vma = volume[j - vol_win + 1:j + 1].mean()

        # 买入：前一根跌破下轨，当前收回带内，且量能配合、RSI 未过热
        if prev_c < prev_lo and c >= lo and volume[j] > vma * vol_mult and rsi[j] <= rsi_lower:
            signals[i] = 1
        # 退出：上穿中轨 或 RSI 超买
        elif c > mid or rsi[j] >= rsi_upper:
            signals[i] = -1

    return signals
