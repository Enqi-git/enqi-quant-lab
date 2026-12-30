"""v17 Donchian 突破 + EMA200 趋势过滤 + 仅 EMA200 离场（4h 单标的）。

v16 复盘结论（本地滚动：900 预热 / 400 窗口不重叠 / 0.1%+0.05% 成本）：
  离场条件逐个拆开做留一对照：
    - 三条件全开（跌破 15 根低点 + 自高回撤 3×ATR + 跌破 EMA200）：ETH +2.97 / BTC +3.00 / SOL +10.54，ETH 最差窗口 DD 21%
    - 只留 EMA200 离场：ETH +7.09（DD 17.3%）/ BTC +3.46 / SOL +12.78，成交数从 44 降到 25
  说明 v16 的 ATR 吊灯止损和「跌破 N 根新低」在 4h 上主要是被震荡洗出，越止越乱。
  也试过：成交量 1.1x 过滤（ETH +2.22，变差）、ATR 相对扩张 1.0x（ETH -2.63，更差）、
  冷却 6 根（几乎无改进）、时间止损 30 根（ETH +1.53，变差）、加仓版（拒绝）。
  因此 v17 就一件事：入场还是 20 根新高 + 收盘在 EMA200 上方，离场只认「收盘跌回 EMA200 下方」。

参数：entry_n=20, ema_len=200，无其他可调旋钮（故意少参数，防过拟合）。
"""
import numpy as np


def _ema(x, period):
    a = 2.0 / (period + 1)
    y = np.empty_like(x)
    y[0] = x[0]
    for t in range(1, len(x)):
        y[t] = y[t - 1] + a * (x[t] - y[t - 1])
    return y


def generate_signals(bars, params=None) -> list[int]:
    p = params or {}
    entry_n = int(p.get("entry_n", 20))
    ema_len = int(p.get("ema_len", 200))
    buf = float(p.get("exit_buf", 0.0))  # 离场需跌破 EMA200*(1-buf)，0 表示收盘低于 EMA 即走
    if entry_n < 5 or ema_len < 10:
        raise ValueError("invalid params")

    c = np.array([b["close"] for b in bars], dtype=float)
    h = np.array([b["high"] for b in bars], dtype=float)
    n = len(c)

    e = _ema(c, ema_len)
    sig = [0] * n
    holding = False
    start = max(entry_n, ema_len) + 1
    for i in range(start, n):
        if not holding:
            upper = h[i - entry_n:i].max()
            if c[i] > e[i] and c[i] > upper:
                sig[i] = 1
                holding = True
        else:
            if c[i] < e[i] * (1.0 - buf):
                sig[i] = -1
                holding = False
    return sig
