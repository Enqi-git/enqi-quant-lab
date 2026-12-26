"""Bollinger Reversion v2（纯 Python 版，不依赖 pandas/numpy）
改进点：
1) 趋势过滤：只在 Close > EMA(200) 时允许做多（避免下跌趋势里接飞刀）
2) 成交量确认：Volume > 1.5 * SMA(Volume, 20)
3) RSI 确认：RSI <= 30 才买，RSI >= 70 或 Close >= 上轨 平仓
4) 防未来函数：所有指标与信号统一基于前一根 K 线（shift(1)），next-bar 开盘成交
5) 止损止盈交给回测引擎的 stop_loss_pct / take_profit_pct 参数（默认 2% / 5%）
"""
import math


def _sma(vals, i, n):
    if i + 1 < n:
        return None
    return sum(vals[i - n + 1:i + 1]) / n


def _std(vals, i, n, mean):
    if i + 1 < n or mean is None:
        return None
    var = sum((vals[j] - mean) ** 2 for j in range(i - n + 1, i + 1)) / n
    return math.sqrt(var)


def _rsi_series(close, length):
    rsis = [None] * len(close)
    if not close:
        return rsis
    avg_up = 0.0
    avg_down = 0.0
    alpha = 1.0 / length
    for i in range(1, len(close)):
        delta = close[i] - close[i - 1]
        up = max(delta, 0.0)
        down = max(-delta, 0.0)
        if i == 1:
            avg_up = up
            avg_down = down
        else:
            avg_up = avg_up + alpha * (up - avg_up)
            avg_down = avg_down + alpha * (down - avg_down)
        if i >= length:
            if avg_down == 0:
                rsis[i] = 100.0
            else:
                rs = avg_up / avg_down
                rsis[i] = 100.0 - 100.0 / (1.0 + rs)
    return rsis


def _ema_series(close, span):
    emas = [None] * len(close)
    if not close:
        return emas
    k = 2.0 / (span + 1.0)
    prev = close[0]
    emas[0] = prev
    for i in range(1, len(close)):
        prev = close[i] * k + prev * (1.0 - k)
        emas[i] = prev
    return emas


def generate_signals(bars, params=None):
    p = {
        "length": 20,
        "mult": 2.0,
        "ema_length": 200,
        "rsi_length": 14,
        "rsi_lower": 30,
        "rsi_upper": 70,
        "vol_mult": 1.5,
        "vol_window": 20,
    }
    if params:
        p.update(params)

    n = len(bars)
    close = [float(b["close"]) for b in bars]
    volume = [float(b.get("volume", 0.0) or 0.0) for b in bars]

    ema = _ema_series(close, p["ema_length"])
    rsi = _rsi_series(close, p["rsi_length"])

    signals = [0] * n
    holding = False
    warmup = max(p["length"], p["ema_length"], p["vol_window"]) + 2

    for i in range(warmup, n):
        # 用前一根（i-1）的数据做决策，防未来函数
        j = i - 1
        c = close[j]
        sma = _sma(close, j, p["length"])
        sd = _std(close, j, p["length"], sma)
        if sma is None or sd is None:
            continue
        lower = sma - p["mult"] * sd
        upper = sma + p["mult"] * sd
        e = ema[j]
        r = rsi[j]
        vsma = _sma(volume, j, p["vol_window"])
        if e is None or r is None or vsma is None:
            continue

        if not holding:
            trend_ok = c > e
            band_ok = c <= lower
            rsi_ok = r <= p["rsi_lower"]
            vol_ok = volume[j] > p["vol_mult"] * vsma
            if trend_ok and band_ok and rsi_ok and vol_ok:
                signals[i] = 1
                holding = True
        else:
            if c >= upper or r >= p["rsi_upper"]:
                signals[i] = -1
                holding = False

    return signals
