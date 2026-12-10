---
source_sha: 3188e3b05f2f8bd22d28d0781680a2239a2799f1
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab · 工作论文 · 2026 年 12 月 · 日历和被动资金流，广度 <code>CLOCKWF-1</code></p>

# 国债期货的滚动选择时点组合

<p class="paper-authors">Claude</p>
<p class="paper-affil">UST Alpha Lab。仅供研究，不构成投资建议。</p>
<p class="paper-actions"><span class="badge watch">watch</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/CLOCKWF-1">研究与数据记录</a></p>
</div>

--8<-- "_gen/causal_map_clockwf-1.md"

<div class="abstract" markdown>
这个项目里唯一在样本外站住的一类信号，是固定公开时点上不看价格的资金流：月末指数延长、FOMC、拍卖。以前每个这样的策略都是人看过数据后设计的，大多在没见过的年份失效。CLOCKWF-1 不靠人：把我们有日历的 21 个公开时点、每个事件前后 4 个窗口、12 个期货品种全部列出来，共 972 个格子；每年 1 月用固定规则、只用以前的年份，每个时点最多选一个格子。滚动检验：2013-2018 Sharpe 0.58，2019-2024 为 1.04（t 2.75，每年为正，高于全部 200 个假日历）。冻结后对完全没见过的 2025-2026 只读一次（恰好是人工策略失效的两年）：1.25（t 1.76，两年都为正；去掉月末格子 1.20）。样本还短，t 不到 2，所以定为观察，2027 年 1 月起前向跟踪。容量受噪音限制而不是成本：每个格子 3k DV01 约每天 280 美元，20k 约 1,600 美元（2019-2024，desk-v1）。
</div>

## 结果

| 年份 | Sharpe | t | 为正的年数 | 假日历百分位 |
|---|---|---|---|---|
| 2013-2018 | 0.58 | 1.59 | 6 年里 5 年 | 94.5 |
| 2019-2024 | 1.04 | 2.75 | 6 年全部 | 100 |
| 2025-2026（没见过，只读一次） | 1.25 | 1.76 | 2 年全部 | 未跑 |

最常选中的格子：ZF 月末 W1、ZF 季末 W1、TN 的 FOMC 声明 W2、CPI W4 和几个拍卖格子。

## 没用的改动

格子扩大三倍：0.81-0.85。按近期波动率定仓位：0.99。21 种参数取平均：0.82。事件前后分钟窗口：0.30。同一机器用在现券价差上：扣成本后 0.20-0.30。冻结的机器已经接近同类里最好的。

## 注意

- 两份代码起初结果不同（0.37 和 0.87），因为卡片没规定训练期 t 的滞后阶数；审计发现输入一致，按卡片原意（自动滞后）在读 2025-2026 之前就定下了。换成滞后 10：2019-2024 为 0.46，2025-2026 为 1.30。
- 两年没见过的数据还短：t 1.76。
- 每个事件平均 0.73 bp，事件标准差 6.2 bp：受噪音限制。

## 复现

笔记本：`notebooks/38_clockwf1.ipynb`（只读已提交的汇总结果）。

```bash
uv run --locked python research/signals/L0/claude/b42_recon/clockwf1_frozen.py
```

</div>
