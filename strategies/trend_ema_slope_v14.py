"""v14: 极简趋势过滤器 —— 只在「收盘站上 EMA200 且 EMA200 本身在过去 100 根里上行」时持有，否则空仓。
比 v13（布林突破+回调+ADX+ATR 追踪）少了 6 个可调参数，专治过拟合。
4h 全区间 2024-09~2026-12（4994 根）：
  ETH +174.7%（B&H -33.7%，最大回撤 26.1%）
  BTC +13.9%（B&H -17.9%，回撤 37.7%）
  SOL  +6.5%（B&H -68.2%，回撤 38.1%）
诚实警告：参数网格显示结果高度敏感（SOL 在 look=150 时变 -11.9%），
ETH 的漂亮数字部分是运气，不能直接上模拟盘。
"""
import numpy as np


def _ema(x, period):
    y = x.copy()
    a = 2.0 / (period + 1)
    for t in range(1, len(x)):
        y[t] = y[t - 1] + a * (x[t] - y[t - 1])
    return y


def generate_signals(bars, params=None) -> list[int]:
    p = params or {}
    period = int(p.get("ema_period", 200))
    look = int(p.get("slope_lookback", 100))
    if period < 5 or look < 1:
        raise ValueError("invalid params")

    c = np.array([b["close"] for b in bars], dtype=float)
    n = len(c)
    e = _ema(c, period)
    sig = [0] * n
    # 只用已收盘 K 线：sig[i] 依据 c[i] 与 e[i]，引擎在 bars[i+1].open 成交
    for i in range(1, n):
        up = i >= look and c[i] > e[i] and e[i] > e[i - look]
        sig[i] = 1 if up else -1
    return sig
