# Enqi Quant Lab

蒽七的量化交易学习与策略实验仓库（用于保存策略脚本、回测报告，并与网页版 GPT 协作评审代码）。

## 目录结构
- `strategies/`：自定义 Python 策略脚本（实现 `generate_signals(bars, params)`，严格防未来函数 next-bar 成交）
- `reports/`：真实主网 K 线回测报告（含 0.1% 手续费 + 0.05% 滑点 + 70/30 样本内外对比）
