"""策略: bollinger_reversion_v4 | 说明: v4: EMA200 trend filter + Bollinger(20,2) + volume confirm + RSI filter, strict shift(1), stateless (SL/TP via engine)."""

import numpy as np


def generate_signals(bars, params):
    """Bollinger Reversion v4
    - EMA200 趋势过滤（close > EMA200 才允许做多）
    - 布林带均值回归（默认 20 / 2.0）
    - 成交量确认（vol > MA(vol_window) * vol_mult）
    - RSI 过滤（rsi <= rsi_lower 才买，rsi >= rsi_upper 才卖）
    - 严格 shift(1)：第 i 根信号只用 i-1 及更早的数据，引擎 next-bar 开盘成交
    - 无状态：不维护持仓，止损止盈交给引擎的 stop_loss_pct / take_profit_pct
    """
    p = params or {}
    bb_len = int(p.get("bb_length", p.get("length", 20)))
    bb_mult = float(p.get("bb_mult", p.get("mult", 2.0)))
    vol_win = int(p.get("vol_window", 20))
    vol_mult = float(p.get("vol_mult", 1.2))
    rsi_len = int(p.get("rsi_length", 14))
    rsi_lower = float(p.get("rsi_lower", 45))
    rsi_upper = float(p.get("rsi_upper", 75))
    ema_len = int(p.get("ema_length", 200))

    n = len(bars)
    signals = [0] * n
    warmup = max(ema_len, bb_len, vol_win, rsi_len + 1) + 2
    if n <= warmup:
        return signals

    close = np.array([float(b["close"]) for b in bars])
    volume = np.array([float(b["volume"]) for b in bars])

    # 指标全部只用 i-1 及更早的数据
    for i in range(warmup, n):
        j = i - 1  # 决策用的最后一根已完成 K 线
        c = close[j]

        # EMA（用 j 及之前的数据滚动计算，等价于只用历史）
        ema = close[j - ema_len + 1:j + 1].mean()  # 简化：用 SMA 近似趋势线
        # 更接近 EMA 的做法：加权
        w = np.linspace(1, 2, ema_len)
        w = w / w.sum()
        ema = float(np.dot(close[j - ema_len + 1:j + 1], w))

        if c <= ema:
            continue  # 趋势过滤：不在 EMA 上方就不做多

        # 布林带（截至 j）
        prices = close[j - bb_len + 1:j + 1]
        mid = prices.mean()
        std = prices.std(ddof=0)
        lo = mid - bb_mult * std
        hi = mid + bb_mult * std

        # 成交量均量（截至 j）
        vma = volume[j - vol_win + 1:j + 1].mean()

        # RSI（截至 j）
        diff = np.diff(close[j - rsi_len:j + 1])
        up = diff[diff > 0].sum()
        dn = -diff[diff < 0].sum()
        rsi = 100.0 if dn == 0 else 100.0 - 100.0 / (1.0 + up / dn)

        if c < lo and volume[j] > vma * vol_mult and rsi <= rsi_lower:
            signals[i] = 1
        elif c >= hi or rsi >= rsi_upper:
            signals[i] = -1

    return signals
