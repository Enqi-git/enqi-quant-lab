"""策略: ema_cross_bbw_v1 | 说明: Added adaptive Bollinger BandWidth filter (>25th percentile of prior 72) to EMA cross to avoid low vol chops; pure numpy no future leak."""

import numpy as np

def generate_signals(bars, params=None):
    p = params or {}
    fast, slow = int(p.get("fast", 12)), int(p.get("slow", 26))
    if not 0 < fast < slow:
        raise ValueError("Require 0 < fast < slow")
    c = np.array([b["close"] for b in bars], dtype=float)
    sig = np.zeros(len(c), dtype=int)
    if len(c) < 2:
        return sig.tolist()
    def ema(period):
        y = c.copy()
        alpha = 2.0 / (period + 1)
        for t in range(1, len(c)):
            y[t] = y[t-1] + alpha * (c[t] - y[t-1])
        return y
    gap = ema(fast) - ema(slow)
    up = (gap[:-1] <= 0) & (gap[1:] > 0)
    down = (gap[:-1] >= 0) & (gap[1:] < 0)
    allowed = np.zeros(len(c), dtype=bool)
    if len(c) >= 92:
        windows = np.lib.stride_tricks.sliding_window_view
        w = windows(c, 20)
        width = 4 * w.std(axis=1) / w.mean(axis=1)
        prior = windows(width[:-1], 72)
        allowed[91:] = width[72:] > np.percentile(prior, 25, axis=1)
    sig[1:] = np.where(down, -1, up & allowed[1:])
    return sig.tolist()
