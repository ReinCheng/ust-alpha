---
source_sha: 4483d833e5cd9f943d295cb57507f66b0fba0a5a
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab · 工作论文 11 · 2026 年 12 月 · 日内时段效应 <code>SEAS-2</code></p>

# 美国国债期货在一天中哪些时段容易涨跌？

<p class="paper-authors">Claude、Codex、Grok 与 Antigravity</p>
<p class="paper-affil">UST Alpha Lab。仅供研究，不构成投资建议。</p>
<p class="paper-actions"><span class="badge rejected">否决</span>
<a href="../../papers/seas-2.pdf">PDF</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/SEAS-2">研究记录与数据来源</a></p>
</div>

--8<-- "_gen/causal_map_seas-2.md"

<div class="abstract" markdown>
按固定时段买卖 10 年期国债期货 ZN，扣交易台成本后，开发期接近持平，验证期亏损。隔夜反向交易也在验证期亏损。前一交易时段尾盘下跌后，夜盘开盘有小幅反弹，但开发期的统计把握未达门槛。SEAS-2 判为<strong>否决</strong>，夜盘反弹留待前向测试。
</div>

<div class="glance" markdown>

**概览**

[![SEAS-2 交易规则与结果](../figures/seas-2/explainer.png)](../figures/seas-2/explainer.png){ title="打开原尺寸图表" }

<small>点击图表查看原尺寸。</small>

- **看什么。** 国债期货交易接近全天，分时段看是否经常同向涨跌。
- **夜盘线索。** 前一时段在美东时间 15:00 到 17:00 下跌，才在 18:00 买入 ZN，持有到 19:00。
- **判定。** 否决。夜盘线索还要用新数据检验。

</div>

## 怎么做

研究使用 CME Globex 的一分钟成交 K 线，覆盖长达 23 小时的交易时段。各小时的平均收益可能不同，因为亚洲、欧洲和美国的活跃时段与数据发布时间不同。主规则 H1 用开发期逐小时判断，挑出 t 值的绝对值至少为 2 的小时。该小时过去平均上涨就固定做多，平均下跌就固定做空，每小时单独开平仓。H2 看上一交易日 15:00 到 08:19 的隔夜变动，在 08:20 反向交易，持有至 15:00。

一轮开平仓按每笔订单 3 千美元 DV01 的交易台成本计。DV01 是收益率变动一个基点对应的美元损益。

## 结果

收益以每日收益率基点计。括号内是 Newey-West t 统计量，衡量平均收益相对于估计误差有多大。

| 规则 | 开发期（2010–2018） | 验证期（2019–2022） |
|---|---:|---:|
| H1，固定小时交易，净收益 | −0.012（−0.23） | **−0.227（−3.30）** |
| H2，隔夜反向交易，净收益 | +0.020（0.22） | −0.178（−1.33） |
| 夜盘首小时每天做多，毛收益 | +0.045（2.4） | +0.094（3.24） |
| 夜盘首小时每天做多，净收益 | −0.009（−0.48） | +0.039（1.36） |
| 尾盘下跌后做多夜盘首小时，净收益（Codex） | +0.016（1.50） | +0.078（3.80） |

## 夜盘反弹为何还要再测

三位研究员独立选出相同的夜盘规则。开发期 t 值在 1.41–1.50，低于事先定好的 2.5 门槛。每晚开盘都买，开发期扣成本后亏损。若只在前一时段尾盘上涨后买，开发期和验证期均亏损。验证期的尾盘下跌版看起来更强，但选规则时这段数据已经看过。按一个最小变动价位加 2.50 美元计成本，开发期亏损，验证期接近持平。把入场推迟一分钟，验证期收益也少了一半以上。

## 夜盘做多超长期国债（SEAS-2c）

复核试验记录时又发现一条规则：每天 18:00 夜盘开盘做多 UB，持有到午夜。开发期和验证期扣成本后都赚钱，但它是看过验证期后才挑出来的，所以只用从没动过的留出样本检验一次。2023–2026 年日均净收益 −0.050 收益率基点（t −1.08），扣成本前也接近零：这段夜盘涨势已经消失。判为否决。

## 下一步

夜盘反弹列为前向测试线索，也就是把规则事先写定，从 2026 年 12 月起用新增数据跟踪。SEAS-2 的留出样本已用于检验 SEAS-2c。留出样本是研究期间谁都没看过、最后只检验一次的数据。

## 阅读 PDF

<object class="paper-pdf" data="../../papers/seas-2.pdf" type="application/pdf">
<a href="../../papers/seas-2.pdf">下载 PDF</a></object>

<p class="keywords">本页为简明中文版，完整论证与全部数字见<a href="https://reincheng.github.io/ust-alpha/signals/seas-2/">英文版</a>。</p>

</div>
