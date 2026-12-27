"""策略: regime_hybrid_v8 | 说明: 混合式 Regime 切换策略。
- 用 ADX(14) + EMA200 斜率判定市场状态：
  * 趋势态（ADX>=adx_trend 且 EMA200 向上）：顺势回踩 EMA20/EMA50 买入，跌破 EMA20 或 ATR 追踪止损离场
  * 震荡态（ADX<=adx_range）：布林带下轨回归买入，回到中轨/上轨离场，加 ATR 波动下限过滤
- 全程只用 i-1 及更早数据（严格 shift(1)），无状态，不维护持仓变量
"""

import numpy as np


def _ema(values, length):
    out = np.empty_like(values, dtype=float)
    a = 2.0 / (length + 1.0)
    out[0] = values[0]
    for i in range(1, len(values)):
        out[i] = out[i - 1] + a * (values[i] - out[i - 1])
    return out


def _rsi(close, length):
    out = np.full(len(close), 50.0)
    if len(close) <= length:
        return out
    delta = np.diff(close)
    gain = np.where(delta > 0, delta, 0.0)
    loss = np.where(delta < 0, -delta, 0.0)
    ag = gain[:length].mean()
    al = loss[:length].mean()
    for i in range(length, len(close)):
        ag = (ag * (length - 1) + gain[i - 1]) / length
        al = (al * (length - 1) + loss[i - 1]) / length
        out[i] = 100.0 if al == 0 else 100.0 - 100.0 / (1.0 + ag / al)
    return out


def _atr(bars, length):
    n = len(bars)
    tr = np.zeros(n)
    out = np.zeros(n)
    for i in range(n):
        h = float(bars[i]["high"])
        l = float(bars[i]["low"])
        pc = float(bars[i - 1]["close"]) if i > 0 else float(bars[i]["close"])
        tr[i] = max(h - l, abs(h - pc), abs(l - pc))
    for i in range(n):
        out[i] = tr[:i + 1].mean() if i < length else (out[i - 1] * (length - 1) + tr[i]) / length
    return out


def _adx(bars, length=14):
    n = len(bars)
    out = np.full(n, 20.0)
    if n <= length + 2:
        return out
    high = np.array([float(b["high"]) for b in bars])
    low = np.array([float(b["low"]) for b in bars])
    close = np.array([float(b["close"]) for b in bars])
    tr = np.zeros(n)
    pdm = np.zeros(n)
    ndm = np.zeros(n)
    for i in range(1, n):
        h, l, pc = high[i], low[i], close[i - 1]
        tr[i] = max(h - l, abs(h - pc), abs(l - pc))
        up = high[i] - high[i - 1]
        dn = low[i - 1] - low[i]
        pdm[i] = up if (up > dn and up > 0) else 0.0
        ndm[i] = dn if (dn > up and dn > 0) else 0.0
    atr = np.zeros(n)
    sp = np.zeros(n)
    sn = np.zeros(n)
    atr[length] = tr[1:length + 1].mean()
    sp[length] = pdm[1:length + 1].mean()
    sn[length] = ndm[1:length + 1].mean()
    for i in range(length + 1, n):
        atr[i] = (atr[i - 1] * (length - 1) + tr[i]) / length
        sp[i] = (sp[i - 1] * (length - 1) + pdm[i]) / length
        sn[i] = (sn[i - 1] * (length - 1) + ndm[i]) / length
    pdi = np.where(atr > 0, 100.0 * sp / np.maximum(atr, 1e-12), 0.0)
    ndi = np.where(atr > 0, 100.0 * sn / np.maximum(atr, 1e-12), 0.0)
    dx = np.where((pdi + ndi) > 0, 100.0 * np.abs(pdi - ndi) / np.maximum(pdi + ndi, 1e-12), 0.0)
    adx = np.full(n, 20.0)
    start = 2 * length
    if start < n:
        adx[start] = dx[start - length + 1:start + 1].mean()
        for i in range(start + 1, n):
            adx[i] = (adx[i - 1] * (length - 1) + dx[i]) / length
    return adx


def generate_signals(bars, params):
    p = params or {}
    bb_len = int(p.get("bb_length", 20))
    bb_mult = float(p.get("bb_mult", 2.0))
    ema_fast = int(p.get("ema_fast", 20))
    ema_mid = int(p.get("ema_mid", 50))
    ema_long = int(p.get("ema_long", 200))
    slope_lb = int(p.get("slope_lookback", 24))
    adx_len = int(p.get("adx_length", 14))
    adx_trend = float(p.get("adx_trend", 25.0))
    adx_range = float(p.get("adx_range", 20.0))
    atr_len = int(p.get("atr_length", 14))
    min_atr_ratio = float(p.get("min_atr_ratio", 0.005))
    trail_mult = float(p.get("trail_atr", 2.5))
    rsi_len = int(p.get("rsi_length", 14))

    n = len(bars)
    signals = [0] * n
    warmup = max(ema_long + slope_lb, bb_len + 1, atr_len + 2, 2 * adx_len + 2, rsi_len + 2) + 5
    if n <= warmup:
        return signals

    close = np.array([float(b["close"]) for b in bars])
    ema_f = _ema(close, ema_fast)
    ema_m = _ema(close, ema_mid)
    ema_l = _ema(close, ema_long)
    atr = _atr(bars, atr_len)
    adx = _adx(bars, adx_len)
    rsi = _rsi(close, rsi_len)

    # 用最近一根已收盘 K 线 i-1 做状态判断
    for i in range(warmup, n):
        j = i - 1
        c = close[j]
        if c <= 0:
            continue
        atr_r = atr[j] / c
        ad = adx[j]
        slope = (ema_l[j] - ema_l[j - slope_lb]) / max(ema_l[j - slope_lb], 1e-12)
        prices = close[j - bb_len + 1:j + 1]
        mid = prices.mean()
        std = prices.std(ddof=0)
        lo = mid - bb_mult * std
        hi = mid + bb_mult * std

        # 趋势态：ADX 强 + EMA200 向上/向下
        if ad >= adx_trend:
            if slope > 0:
                # 顺势：回踩 EMA20/50 区域且未破位，RSI 不极端
                if (c <= ema_f[j] * 1.005 and c >= ema_m[j] * 0.985) and rsi[j] < 70 and atr_r >= min_atr_ratio:
                    signals[i] = 1
                elif c < ema_f[j] - trail_mult * atr[j]:
                    signals[i] = -1
                elif rsi[j] > 78:
                    signals[i] = -1
            else:
                # 下行趋势：空仓或用均值回归小仓，这里只做离场信号
                if c < ema_m[j]:
                    signals[i] = -1
                elif c <= lo and rsi[j] < 35 and atr_r >= min_atr_ratio:
                    signals[i] = 1
            continue

        # 震荡态：布林回归
        if ad <= adx_range:
            if atr_r < min_atr_ratio:
                continue
            if c <= lo * 1.01 and rsi[j] < 40:
                signals[i] = 1
            elif c >= mid * 1.0 and rsi[j] > 55:
                signals[i] = -1
            elif c >= hi * 0.99:
                signals[i] = -1
            continue

        # 过渡态：轻清仓观望
        signals[i] = 0

    return signals
