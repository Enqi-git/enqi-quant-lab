# EMA Cross + BBW 评审与 v2 实验

基于 [7953f73](https://github.com/Enqi-git/enqi-quant-lab/commit/7953f73b7fe1cc435cca5ed0062517f94f9b4fec) 的 [v1](../strategies/ema_cross_bbw_v1.py)、[回测报告](ETHUSDT_1h_ema_cross_bbw_v1_1798381827.json) 和 [ETH 1h 快照](../data/ETHUSDT_1h.csv)。以下均用从 0 开始的全局索引。

**保留 v1 作基线，单独验证 [v2](../strategies/ema_cross_bbw_v2.py)。** v1 信号未发现前视或错位。后 300 根的 4 次金叉中，BBW 只过滤了最后一次。更大的影响来自提前离场后，趋势延续时没有新的金叉。v2 在这段多做了两次交易，恰好都止盈。前 700 根收益下降，BTC 后段也退步，不能据此认定 v2 更稳健。

## 1. 索引与数据边界

- [v1 第 24–30 行](https://github.com/Enqi-git/enqi-quant-lab/blob/7953f73b7fe1cc435cca5ed0062517f94f9b4fec/strategies/ema_cross_bbw_v1.py#L24-L30) 中，`width[k]` 来自 `close[k:k+20]`，对应第 `k+19` 根。首个判断是 `width[72]` 对比 `width[0:72]` 的 P25，即第 91 根对比第 19–90 根。历史阈值不含当前值。输入长度 N ≥ 92 时，两侧均为 N−91 项。
- EMA 只用当前及过去收盘价。交叉数组第 `t-1` 项写入 `sig[t]`，第 `t+1` 根开盘执行。前 91 根禁止买入，死叉仍可发出退出信号。无需再移位。
- ETH 两版均通过 0 到 1,000 根的全部前缀测试。三个币种的带宽过滤和信号另用逐根实现核对，覆盖 EMA 12/26、9/26 和 3/7。追加未来数据不改变已收盘历史信号。
- 三份 CSV 均为 1,000 根，时间戳逐小时连续。若 `ts` 为开盘时间，ETH 尾根在报告生成时只走了 1,827 秒。去掉它并保持切点 700，两版后段收益不变，买持从 +15.48% 降到 +14.77%。建议只取已收盘 K 线，记录最后一根的时间戳。

## 2. 为什么后段落后 14.52 个百分点

仓库没有撮合引擎和逐笔日志。按 README 的单边手续费 0.1%、滑点 0.05%，再假设以含滑点的买价设置 **6% 止盈、3% 止损**，用 high/low 判触发，可以复现三段的期末权益、收益、买持、超额、最大回撤、手续费、成交次数和胜率。退出规则由数值反推，需用本地日志确认。Sharpe 的计算口径未核实。

| 金叉 | BBW / 历史 P25 | 买入 → 退出 | 推断原因 | 单次净收益 |
| ---: | ---: | --- | --- | ---: |
| 749 | 7.48% / 3.07% | 750 → 759 | 触及止盈，下一次死叉在 832 | +5.74% |
| 835 | 2.46% / 2.31% | 836 → 839 | 838 死叉 | −1.32% |
| 886 | 6.46% / 2.22% | 887 → 891 | 触及止损，下一次死叉在 966 | −3.24% |
| 977 | 2.60% / 2.86% | 未买入 | BBW 未达标 | — |

复算中全段 18 次成交对应 9 次完整往返，后段 6 次成交对应 3 次往返。后段只有 18/300 根发生持仓（包含盘中止盈止损所在根，不含开盘卖出所在根）。前段买持 −24.37%，后段买持 +15.48%，低持仓比例在两段的效果相反。仅用后 300 根冷启动会错过第一笔，复算为 −4.52%，与报告不符。应继承切点前的指标历史。

### 固定同一份 ETH 数据，逐项对照

| 设置 | 前 700 收益 | 后 300 收益 | 后 300 最大回撤 |
| --- | ---: | ---: | ---: |
| v1，按推断规则 | +4.45% | +0.96% | 4.52% |
| 只去掉 BBW，保留 91 根预热 | +8.20% | +2.01% | 4.87% |
| 只去掉固定止盈 | −4.16% | +4.53% | 7.20% |
| 只去掉固定止损 | +6.75% | +4.74% | 4.94% |
| 只靠死叉离场 | −2.04% | +8.44% | 7.60% |

去掉 BBW 多出的第 978 根买入按期末收盘价估值，尚未卖出。仅把 P25 改成 P20 或 P30，后段分别为 +0.96% 和 +2.31%，后者只少做了第 836 根的亏损交易。去掉费用与滑点后 v1 后段为 +1.77%。这些差额不能直接相加，也不足以支持取消风控。仓库的 [EMA 基线](../strategies/ema_cross_baseline.py) 默认 9/26，且[同期报告](ETHUSDT_1h_ema_cross_1798381693.json)的买持基准不同，不能直接据其差额归因于 BBW。

## 3. v2 只增加一次回踩机会

沿用 12/26、20 根带宽、过去 72 根 P25 和原死叉。合格金叉之后，快线持续高于慢线，前收盘不高于前快线、本收盘重新高于本快线且本根 BBW 通过时，仅首次再发出买入信号。被过滤的金叉没有补买机会。策略只读价格历史，持仓时引擎必须忽略重复买单。即使信号被忽略，机会也会消耗。若只靠死叉退出且不加仓，ETH 两版后段均为 +8.44%。

| 币种 | 全段收益 v1 → v2 | 前 700 收益 v1 → v2 | 后 300 收益 v1 → v2 | 后 300 最大回撤 v1 → v2 | 后 300 买持 |
| --- | ---: | ---: | ---: | ---: | ---: |
| ETH | +5.45% → +14.07% | +4.45% → +1.06% | +0.96% → +12.87% | 4.52% → 6.31% | +15.48% |
| BTC | −5.27% → −5.70% | −9.20% → −9.20% | +4.33% → +3.85% | 4.78% → 4.78% | +5.39% |
| SOL | −0.42% → −0.89% | −2.11% → −3.17% | +1.73% → +2.36% | 6.06% → 7.34% | +4.85% |

ETH 新增成交为 183 → 185（−3.24%）、780 → 790 和 902 → 947（各 +5.74%）。后段完整往返从 3 次增至 5 次，手续费从 6.21 增至 10.83，持仓涉及 75 根。ETH 全段最大回撤从 9.40% 升至 9.58%。BTC 和 SOL 快照比 ETH 早结束 8 小时，仅作对照。

**验证边界**　3 次往返无法判定 v1 是否过拟合。已对照过不同分位数、退出规则和回踩次数，后 300 根已经参与 v2 的设计。冻结参数，在未使用的已收盘数据上分段前推，保留历史预热，记录每笔的信号、成交、退出原因与忽略的买单。优先比较净收益、回撤和交易次数，检查去掉最大盈利交易后结论是否改变。关于反复用留出集选策略的风险，参见 [Bailey 等，The Probability of Backtest Overfitting](https://escholarship.org/uc/item/4w1110bb)。

## 4. 最小复算脚本

在本次提交的仓库根目录运行。每段从 1,000 现金空仓开始，先用全历史生成信号，开盘执行前一根的订单，再检查盘中止损和止盈。按收盘权益计算回撤。仅用于复核当前快照，未模拟跳空穿价或同根先后触发的真实成交路径。

```python
import csv
import numpy as np
from strategies.ema_cross_bbw_v1 import generate_signals as v1
from strategies.ema_cross_bbw_v2 import generate_signals as v2


def replay(bars, signals, start, end, tp=0.06, sl=0.03):
    cash, qty, fees, fills = 1000.0, 0.0, 0.0, 0
    curve = [cash]
    for i in range(start, end):
        o, h, l, c = (float(bars[i][k]) for k in ("open", "high", "low", "close"))
        order = signals[i-1] if i > start else 0
        if order == 1 and not qty:
            entry = o * 1.0005
            qty = cash * 0.999 / entry
            fees += cash * 0.001
            cash = 0.0
            fills += 1
        if qty:
            price = None
            if order == -1:
                price = o
            elif sl and l <= entry * (1 - sl):
                price = entry * (1 - sl)
            elif tp and h >= entry * (1 + tp):
                price = entry * (1 + tp)
            if price is not None:
                gross = qty * price * 0.9995
                cash = gross * 0.999
                fees += gross * 0.001
                qty = 0.0
                fills += 1
        curve.append(cash + qty * c)
    dd = np.max(1 - np.array(curve) / np.maximum.accumulate(curve))
    return round(curve[-1], 2), round(100 * dd, 2), round(fees, 2), fills


for symbol in ("ETH", "BTC", "SOL"):
    with open(f"data/{symbol}USDT_1h.csv", newline="") as f:
        bars = list(csv.DictReader(f))
    for fn in (v1, v2):
        s = fn(bars, {})
        for a, z in [(0, 1000), (0, 700), (700, 1000)]:
            print(symbol, fn.__module__, a, z, replay(bars, s, a, z))
```
