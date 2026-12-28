"""Notes only (not a strategy): v13 validated on 2-year 4h data (ETH 4994 / BTC 4995 / SOL 2997 bars, 2024-09 -> 2026-12). Rolling 400-bar windows step 200, params trail_atr=3.0 adx_min=15 use_pullback=False, fees 0.1% + slippage 0.05%.
Result: ETH 13/23 beat, mean excess -5.16%, worst -85.46% (a window where B&H +55% and strategy stayed flat).
BTC 11/23 beat, mean -2.33%. SOL 8/13 beat, mean +9.36%.
ALL 32/59 beat, mean -0.86%, median +0.53%.
Lesson: on the short 1000-bar sample v13's mean excess was +6.52% average; expanding to ~2 years turns it negative.
The breakout branch only helps when trend starts, and the 3xATR trail exits too early in big rallies (ETH +65% window -> strategy +59% fine, but +50% window -> -28%).
Conclusion: do not promote v13 to paper trading. Long-only regime timing is still mostly a beta-timing bet; need to accept the objective 'lose less in down markets, capture 50-60% of up markets' and be honest that mean excess over B&H can be ~0 in bull-heavy samples.
"""


def generate_signals(bars, params=None):
    # placeholder so the file passes the syntax/interface check; not used for backtests
    return [0] * len(bars)
