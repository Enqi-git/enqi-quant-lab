"""v16 海龟突破 + EMA200 趋势过滤 + ATR 吊灯止损（4h 单标的）。

和 v12/v15b 的区别：入场不再等 EMA200 斜率 + ADX 同时转正，
改用「Donchian 20/30 根新高 + 收盘在 EMA200 上方」这种更早的趋势切入；
离场就看三件事之一：跌破 10/15 根最低、从持仓最高收盘回撤 3×ATR、或跌破 EMA200。

本地 900 根预热 / 400 根不重叠窗口 / 0.1%+0.05% 成本的滚动验证（ETH 10 窗、BTC 10 窗、SOL 5 窗）：
  组合 A（entry 20 / exit 10 / atr 3.0 / ema200）：ETH 6/10 跑赢均价超额 +2.97%，BTC 7/10 +3.00%，SOL 3/5 +10.54%
  参数 18 宫格 16/18 达标（窗口胜率 >=60% 且三币平均超额均 >-0.5%），说明不是单点参数侥幸
  最差窗口回撤 21%（ETH），最大风险在震荡段被反复打脸
  「半仓入场 + 半仓突破加仓」版本本地回撤更小（ETH 17.0% / BTC 7.1% / SOL 11.4%），但因回测工具只收整仓信号，
  这份脚本用整仓入场；加仓版本留在 tmp/roll_v16.py 里做对照实验。
"""
import numpy as np


def _ema(x, period):
    a = 2.0 / (period + 1)
    y = np.empty_like(x)
    y[0] = x[0]
    for t in range(1, len(x)):
        y[t] = y[t - 1] + a * (x[t] - y[t - 1])
    return y


def _atr(h, l, c, n):
    tr = np.zeros_like(c)
    tr[0] = h[0] - l[0]
    for i in range(1, len(c)):
        tr[i] = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
    a = np.empty_like(tr)
    a[:n] = tr[:n].mean()
    for i in range(n, len(tr)):
        a[i] = (a[i - 1] * (n - 1) + tr[i]) / n
    return a


def generate_signals(bars, params=None) -> list[int]:
    p = params or {}
    entry_n = int(p.get("entry_n", 30))
    exit_n = int(p.get("exit_n", 15))
    atr_n = int(p.get("atr_n", 14))
    atr_mult = float(p.get("atr_mult", 3.0))
    ema_len = int(p.get("ema_len", 200))
    if entry_n < 5 or exit_n < 2 or atr_n < 2 or ema_len < 10:
        raise ValueError("invalid params")

    c = np.array([b["close"] for b in bars], dtype=float)
    h = np.array([b["high"] for b in bars], dtype=float)
    l = np.array([b["low"] for b in bars], dtype=float)
    n = len(c)

    e = _ema(c, ema_len)
    a = _atr(h, l, c, atr_n)

    sig = [0] * n
    holding = False
    hh = 0.0
    start = max(entry_n, atr_n, ema_len) + 1
    for i in range(start, n):
        trend_ok = c[i] > e[i]
        if not holding:
            upper = h[i - entry_n:i].max()
            if trend_ok and c[i] > upper:
                sig[i] = 1
                holding = True
                hh = c[i]
            else:
                sig[i] = 0
        else:
            hh = max(hh, c[i])
            chandelier = hh - atr_mult * a[i]
            lower = l[i - exit_n:i].min()
            if c[i] < lower or c[i] < chandelier or not trend_ok:
                sig[i] = -1
                holding = False
            else:
                sig[i] = 0
    return sig
