v12 on 4h 4300 bars: ETH +8.57% DD5.34%, BTC -2.24% DD7.54%, SOL +13.62% DD3.85%. Paper reset after small SOL test with minor loss. Next: implement rolling windows in code for true OOS without peeking.


## 12-28 晚 滚动窗口检验 v12（4h，1000 根，滑窗 400、步长 200）

ETH/BTC/SOL 各 4 个窗口，全部只有 2/4 跑赢 Buy&Hold，而且规律很扎心：
- start=0、200（上涨段）：三币全输，超额 -22% ~ -41%。ETH +4.15% vs +45.72%，SOL +11.57% vs +50.20%。
- start=400、600（下跌段）：全赢，但 start=600 那格 trades=0，纯空仓躺赢（excess +35%~+43%）。

结论：v12 的“优势”本质是行情差时敢空仓，而不是真正抓住了趋势段的利润——牛市段入场太晚（要等 EMA200 斜率+ADX 同时转正），反弹基本吃不到。所以它不是 alpha，是防守型择时。下一步该想的是：怎么在趋势初起时更早给出小仓位（比如半仓试水 + 加仓），而不是等所有确认全齐。
