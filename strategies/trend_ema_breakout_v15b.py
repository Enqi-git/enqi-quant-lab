"""v15b: 把「突破确认」只放在入场，离场只看趋势是否失效。

GPT 审阅 v15 时发现一个我没想到的点：v15 里 `sig = 1 if up else -1` 意味着
只要下一根没有继续创 40 根新高，即使 EMA200 趋势还完好也会卖出 ——
结果 42 笔交易全部在「原趋势仍然成立」时离场，平均持仓只有 2 根 Bar，
策略实际上被我改造成了短周期动量，而不是趋势跟随。

v15 与 v15b 的唯一区别：
  - v15  ：趋势 且 突破 → 持有；否则空仓（无状态，纯函数）
  - v15b ：空仓时需「趋势 且 突破」才入场；已持仓时只在「趋势失效」才离场
           （持有状态机写在函数内部，逐根推进，仍只用 bar[0..i]，不看未来）

大样本滚动验证（4h，4994/4995/2997 根，900 根预热 + 400 根不重叠窗口，0.1% + 0.05%）：
  25 窗口跑赢 16 个，平均超额 +9.16%，去最佳窗口后 +7.38%，窗口内最大回撤 18.9%
  参数九宫格 9/9 通过
  双倍成本（0.2% + 0.1%）下 ETH +8.06% / BTC +5.88% / SOL +16.94% —— 成本几乎不吃肉
  代价：回撤比 v15 大一倍（18.9% vs 9.7%），但胜在交易次数少一半（成本几乎无感）
双重统计（16 个跑赢窗口里）：ETH 有持仓赢3 输4 + 全空仓避跌3；SOL 有持仓赢3 输1 + 空仓避跌1
诚实警告：ETH/BTC 有仓位时其实是 3 胜 4 负，超额主要来自「空仓躲跌」那几段，
不是主动交易真的强。所以仍只配得上模拟观察，不是实盘。
"""
import numpy as np


def _ema(x, period):
    y = np.empty_like(x)
    y[0] = x[0]
    a = 2.0 / (period + 1)
    for t in range(1, len(x)):
        y[t] = y[t - 1] + a * (x[t] - y[t - 1])
    return y


def generate_signals(bars, params=None) -> list[int]:
    p = params or {}
    period = int(p.get("ema_period", 200))
    look = int(p.get("slope_lookback", 100))
    breakout = int(p.get("breakout_n", 40))
    if period < 5 or look < 1 or breakout < 0:
        raise ValueError("invalid params")

    c = np.array([b["close"] for b in bars], dtype=float)
    n = len(c)
    e = _ema(c, period)
    sig = [-1] * n
    holding = 0
    for i in range(1, n):
        trend = i >= look and c[i] > e[i] and e[i] > e[i - look]
        if holding:
            if not trend:
                sig[i] = -1
                holding = 0
            else:
                sig[i] = 0      # 趋势还在就继续拿着
        else:
            brk = breakout == 0 or (i > breakout and c[i] > c[i - breakout:i].max())
            if trend and brk:
                sig[i] = 1
                holding = 1
            else:
                sig[i] = -1
    return sig
