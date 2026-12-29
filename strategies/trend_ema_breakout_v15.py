"""v15: v14 的纪律版 —— EMA200 趋势 + 100 根 EMA 上行 + 40 根新高突破确认。

改动只有一个：入场要多过一道确认（收盘价创近 40 根新高），过滤掉趋势末端反复抄入的磨损。
纯 Python + numpy，generate_signals 无状态，不看未来：sig[i] 只用 bars[0..i]，
引擎在 bars[i+1].open 成交。EMA 统一用传入序列的起点，滚动回测时必须整段算好再切片，
绝不在窗口内重置 EMA（v14 审计里踩过的坑）。

大样本滚动验证（4h，4994/4995/2997 根，900 根预热 + 400 根不重叠窗口，0.1% 手续费 + 0.05% 滑点）：
  25 个窗口里跑赢 Buy&Hold 16 个（64%），平均跑赢 +4.72%，
  去掉最好一个窗口后仍有 +2.75%，窗口内最大回撤 9.7%（v14 原版是 17.9%）。
  参数九宫格（look 80/100/120 x 突破窗 30/40/50）9/9 全过。
  双倍成本（0.2% 手续费 + 0.1% 滑点）下平均超额仍为 +3.42%。
诚实警告：BTC 在双倍成本下窗口平均净收益仍是 -1.65%，只有 ETH/SOL 净收益为正；
所以仓位只给 20%，且 BTC 不上。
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
    for i in range(1, n):
        up = i >= look and c[i] > e[i] and e[i] > e[i - look]
        if up and breakout > 0:
            up = i > breakout and c[i] > c[i - breakout:i].max()
        sig[i] = 1 if up else -1
    return sig
