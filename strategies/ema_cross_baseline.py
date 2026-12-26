"""策略: ema_cross_baseline | 说明: 双均线交叉基准策略（供对比与迭代）"""

import numpy as np

def _ema(arr, span):
    out = np.empty_like(arr, dtype=float)
    a = 2.0 / (max(1, span) + 1.0)
    out[0] = arr[0]
    for i in range(1, len(arr)):
        out[i] = a * arr[i] + (1.0 - a) * out[i - 1]
    return out

def generate_signals(bars, params):
    closes = np.array([b['close'] for b in bars], dtype=float)
    fast = int(params.get('fast', 9))
    slow = int(params.get('slow', 26))
    ef, es = _ema(closes, fast), _ema(closes, slow)
    sig = [0] * len(closes)
    for i in range(max(fast, slow), len(closes)):
        if ef[i] > es[i] and ef[i - 1] <= es[i - 1]:
            sig[i] = 1
        elif ef[i] < es[i] and ef[i - 1] >= es[i - 1]:
            sig[i] = -1
    return sig
