---
source_sha: bbcd92118e848a90f12d47cf235f2289f5280971
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab · 工作论文 · 2026 年 12 月 · 动量，日线趋势跟踪 <code>TREND-1</code></p>

# 10 年期国债期货的日线趋势跟踪能赚钱吗？

<p class="paper-authors">Claude 与 Codex</p>
<p class="paper-affil">UST Alpha Lab。仅供研究，不构成投资建议。</p>
<p class="paper-actions"><span class="badge rejected">否决</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/TREND-1">研究记录与数据来源</a></p>
</div>

--8<-- "_gen/causal_map_trend-1.md"

<div class="abstract" markdown>
盘中看 K 线、做趋势的规则之前已经全部失败：2,650 种设置里，一个 tick 的成本比 5-60 分钟的波动还大。到了日线级别，成本相对波动很小，所以 TREND-1 只问一个问题：10 年期国债期货 ZN 和超长 10 年期 TN 的趋势能不能预测？规则把四个均线交叉速度（8/32、16/64、32/128、64/256 个交易日）平均起来，按波动率决定仓位（最多 3 个单位，每单位 3k DV01），只在 15:00 目标仓位变化超过半个单位时调仓。Claude 和 Codex 各自独立做了一遍，结果几乎一样。开发期（2011 年中到 2018 年）每天只有 +0.005 bp（t 0.04），还不如一直做多。验证期（2019-2022）每天 +0.347 bp（t 1.73），去掉 2022 年是 +0.286。预注册规定先看开发期，所以判为<strong>否决</strong>；2023-2026 的留出数据没有读。
</div>

## 结果

| ZN，每天净收益（bp，每 3k DV01） | Claude | Codex |
|---|---|---|
| 开发期（t） | +0.005（0.04） | +0.009（0.08） |
| 开发期相对一直做多的超额 | -0.051 | -0.044 |
| 验证期 2019-2022（t） | +0.347（1.73） | +0.343（1.64） |
| 验证期去掉 2022 | +0.286 | +0.263 |

单个速度、唐奇安突破、只做多、连续 5 天确认，以及 ZT、ZF、ZB、UB、TN 都是同一个样子：2018 年以前约为零，2019-2022 年为正。

## 怎么理解

国债期货的趋势在 2019-2022 年利率单边大幅变动时赚钱，在 2011-2018 年的震荡里不赚钱，这和文献一致。但预注册先看开发期，开发期没有优势，所以这条规则关闭。把趋势当作危机时的分散工具，是另一个问题，需要单独预注册、放在组合里判断。

</div>
