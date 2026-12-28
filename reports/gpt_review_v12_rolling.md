# Regime hybrid v12 on 4h bars

**Keep v12 frozen for validation.** SOL's 13.62% gain came from four round trips in the first 700 bars. The last 300 bars had no trades on any symbol. Avoiding the selloff helped relative returns, but that window gives no estimate of win rate or profit per trade.

## Report and replay checks

Source snapshot [136c3fa](https://github.com/Enqi-git/enqi-quant-lab/commit/136c3fae9e8c1570aea284c0c49f9bf8fbf7a866). Each row uses the 1,000-bar JSON. The columns headed DD show maximum drawdown. The reports count a buy and its sale as two fills.

| Asset | v11 return / DD | v12 return / DD | v12 net wins | First 700 buy and hold | Last 300 buy and hold |
| --- | ---: | ---: | ---: | ---: | ---: |
| [ETH](ETHUSDT_4h_regime_hybrid_v12_1798423794.json) | +5.13% / 7.40% | +8.57% / 5.34% | 3/5 | +24.48% | −30.13% |
| [BTC](BTCUSDT_4h_regime_hybrid_v12_1798423796.json) | +1.72% / 9.41% | −2.24% / 7.54% | 1/5 | +20.80% | −35.81% |
| [SOL](SOLUSDT_4h_regime_hybrid_v12_1798423796.json) | −13.73% / 25.67% | +13.62% / 3.85% | 3/4 | +18.46% | −33.43% |

The independent replay matched v12 ending equity, drawdown, fees, win rates and fill counts. Assumptions inferred from the reports include 1,000 starting cash per asset, full allocation, one position, 0.10% fees and 0.05% slippage each way, 3% stop and 8% target from the slipped buy price. Check these against the local engine. The final bar opened at 1798416000 and was still forming at report time. Removing it leaves strategy results unchanged, but changes benchmark returns.

### SOL diagnosis

v11 had two wins followed by nine consecutive stop-outs. Seven of the nine losing signals closed more than one ATR above EMA20. Its one-sided price floor allowed extended prices and its setup could reactivate multiple times in a trend. v12 restricts repeat buys. Keeping that constraint is a reasonable hypothesis, though the versions changed several rules together.

| v12 buy → sell, zero-based | Exit in replay | Net |
| --- | --- | ---: |
| 239 → 249 | Target | +7.73% |
| 303 → 315 | Strategy | +1.18% |
| 406 → 414 | Target | +7.73% |
| 480 → 481 | Stop | −3.24% |

Both large winners matter. SOL still lagged buy and hold by 4.84 percentage points during the first 700 bars. The reported full-period excess came from sitting out the decline. Across all three assets the EMA200 slope failed the positive 24-bar test throughout the last 300 bars. A 24-bar lookback represents four days on 4h data.

## Signal timing and paper status

The [original source](../strategies/regime_hybrid_v12.py) is preserved. Its loop skips the last bar. A paper runner that passes closed bars and reads only the last element will always see zero. Check what the runner actually passes before changing it. The next-open lookup is used as a flag with positive prices, and the first true range wraps to the final close via NumPy roll. Neither is needed. The original optional trail compares the current low with a level derived from the same close, which can fall and can overwrite a buy.

The [causal implementation](../strategies/regime_hybrid_v12_causal.py) uses closed prices, previous observations and a first-event mask. It evaluates every closed bar including the newest. The engine fills at the following open. No fill price or position is inferred. The one opportunity is spent even if a buy is ignored. Use a stable history start or persist indicator history when processing new bars. Default signals matched the original at indices 0–998 on all three snapshots. The original returned 0 on the unclosed final bar while the corrected function evaluated it as −1. Do not trade an incomplete bar.

The corrected optional trail computes `close[t] − k × ATR[t]` on each bar and takes the running maximum of these levels from the buy signal. At t it compares close[t] with the line through t−1. This creates a next-open exit signal, not a guaranteed intrabar execution price. The line resets on the original trend reset. The default is off.

The commit mentions SOL paper trading. The [ignore rules](../.gitignore) exclude paper_portfolio.json, paper_trades.jsonl and paper_equity_history.jsonl. No running process, position, order or paper P&L is established by the commit. Verify the last processed closed timestamp, signal timestamp, pending order, fill timestamp, open units, equity and heartbeat locally. Keep raw account logs private.

## Rolling validation

The [script](../scripts/rolling_v12.py) uses only the Python standard library and NumPy. Run from the repository root with ascending UTC Unix-second ts, open, high, low, close columns. All files must have the same 4h timestamps. It runs one fixed configuration and never chooses parameters using later returns.

Current snapshot check, excluding the last row by default:

```bash
python scripts/rolling_v12.py data/ETHUSDT_4h.csv data/BTCUSDT_4h.csv data/SOLUSDT_4h.csv --warmup 201 --window 300
```

The 201-bar warmup reproduces the strategy trade path. Its benchmark begins at the first evaluated open, unlike the full JSON benchmark. With 700 warmup bars only 299 closed evaluation bars remain. The partial window appears in folds but is excluded from complete-window statistics.

For exactly 4,300 **confirmed closed** bars per asset, about 717 days:

```bash
python scripts/rolling_v12.py data/ETHUSDT_4h.csv data/BTCUSDT_4h.csv data/SOLUSDT_4h.csv --last-closed --warmup 700 --window 300 --reserve 600 --out rolling_base.json
```

Omit --last-closed for exports ending in a forming bar. Use a fresh output name per run. Here 700 bars initialize indicators, ten consecutive 300-bar windows score a fixed model, and 600 tail observations are excluded before signal generation. A previously reviewed tail remains development data even if reserved now. For a genuine forward test freeze settings first and collect unseen bars. Mark overlap with these reports. A synthetic 4,300-bar run tested window accounting only.

The account starts flat at the evaluation boundary, with the previous close's order eligible at the first open. Indicator history includes warmup. Holdings and orders continue across subsequent windows. The script marks open positions to each close, assigns closed trades to their exit window and charges fees when incurred. It processes signal exits at the open, then gapped stops at the open and gapped targets at the target. If both levels are touched intrabar with unknown order it assumes stop first. It includes entry-bar stops. Check actual execution rules before comparing other engines.

### Precommit the comparison

1. Keep the original defaults as the primary run. Review median complete-window excess, aggregate net return, maximum drawdown across the continuous account, exposure, flat windows, round trips and net win rate by asset. Empty windows have undefined win rate. A trade crossing windows can contribute return without closing in that window.
2. Stress costs with --fee 0.002 --slip 0.001. Compare a single shared --trail-atr 3 trial separately. With the same 201-bar warmup, double costs produced ETH +4.47%, BTC −3.55%, SOL +12.43%. The corrected 3 ATR trial produced ETH +8.57%, BTC +0.22%, SOL +13.62%. BTC was the only beneficiary. This is exploratory.
3. If more data justify tuning, test one factor at a time, for example ADX 20/25/30 with all other inputs fixed. At each outer boundary select using only earlier inner windows, lock one common setting across assets, then score the next untouched block exactly once. The supplied script deliberately runs fixed parameters only. Keep the baseline if gains rely on one asset, a handful of trades or flat periods alone.
