---
source_sha: f64ebe77526a7f95e129c1f84373de6d25eb59c2
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab · 工作论文 3 · 2026 年 12 月 · 月末资金流 <code>EOM-1</code></p>

# 月末做多美国国债期货，还有收益吗？

<p class="paper-authors">Claude、Codex、Grok 与 Antigravity</p>
<p class="paper-affil">UST Alpha Lab。仅供研究，不构成投资建议。</p>
<p class="paper-actions"><span class="badge watch">观察</span>
<a href="../../papers/eom-1.pdf">PDF</a>
<a href="../../notebooks/08_eom1_month_end/">研究笔记本</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/EOM-1">研究记录与数据来源</a></p>
</div>

<div class="abstract" markdown>
月末持有 10 年期美国国债期货 ZN，早期样本每月净赚 +17.35 价格基点。2022 年 7 月至 2026 年 10 月的留出样本（研究期间谁都没看过、最后只检验一次的数据）上，月均仍有 +5.94，t 值（衡量平均收益相对于估计误差的大小）为 0.88，低于预注册的验证门槛。最后两个交易日贡献了大部分收益，近期优势明显变薄，判定为<strong>观察</strong>。
</div>

<div class="glance" markdown>

**概览**

[![EOM-1 交易规则与结果](../figures/eom-1/explainer.png)](../figures/eom-1/explainer.png){ title="打开原尺寸图表" }

<small>点击图表查看原尺寸。</small>

- **为什么看月末。** 债券指数在月末调整，跟踪指数的投资者往往要买入期限较长的债券。
- **怎么交易。** 从月末最后一个交易日往前数三个交易日，美东时间 15:00 买入 ZN。最后一个交易日同一时点平仓。
- **判定。** 观察。留出样本仍有正收益，波动较大。

</div>

## 怎么做

固定收益指数在月末再平衡，也就是更新所纳入的债券。新发的长期债券纳入，部分旧券移出，指数久期随之上升。久期越长，收益率变动对债券价格的影响越大。跟踪指数的投资者需要调整持仓，这就可能在月末带来额外买盘。

以往的研究发现，10 年期国债期货在每月最后三个交易日往往上涨。本研究关心的是，这种提前知道交易日期的规则，在论文所用样本之后、扣除执行成本后，是否还赚得到。选每月同样的持有期，也便于和平时做多同一合约的收益对照。假期和周末会改变月末最后一个交易日的位置，所以建仓日期按期货交易日历来数。

研究使用 2010 年 6 月至 2026 年 10 月的 CME Globex 成交 K 线和交易日历。入场时选择成交量最大的 ZN 合约。如果它的首次通知日落在持有期内，就改用下一到期合约。首次通知日与期货交割通知有关，所以选约时就避开它，整笔交易持有同一张合约。建仓和平仓都取 15:00 前的最后成交价。一轮开平仓按一个最小变动价位加 2.50 美元计。

研究在看结果前写定交易规则、样本期和淘汰标准。独立实现发现，原先的选约规则在换月附近漏掉部分月份。统一首次通知日的处理后，研究员复算出一致结果。

## 每月赚多少

毛收益和净收益的单位是每月价格基点。括号内为 Newey-West t 统计量。最后一列将净收益换算为收益率基点。

| 样本 | 月数 | 毛收益（t 值） | 净收益（t 值） | 净收益（收益率基点） |
|---|---:|---:|---:|---:|
| 开发期（2010-06 至 2018-12） | 103 | +18.79（4.52） | **+17.35（4.17）** | +2.75 |
| 验证期（2019-01 至 2022-06） | 41 | +17.24（2.06） | +15.85（1.90） | +2.52 |
| 留出样本（2022-07 至 2026-10） | 52 | +7.57（1.12） | **+5.94（0.88）** | +0.94 |

<figure markdown>
![ZN 在月末前后各交易日的平均收益](../figures/eom-1/claude/profile_eom1.png)
<figcaption><b>图 1。</b> 开发期的涨幅集中在月末最后两个交易日。</figcaption>
</figure>

<figure markdown>
![EOM-1 在留出样本上的表现](../figures/eom-1/holdout_eom1.png)
<figcaption><b>图 2。</b> 留出样本只检验一次。月末做多的平均收益仍为正，各年的表现有起伏。</figcaption>
</figure>

## 为什么继续观察

以月内其他日期作为平仓日，持有同样长的时间，表现明显较弱。留出样本上，这样做每月平均为 −10.6 价格基点（t 值 −3.1）。即使在 2022–2023 年国债下跌的那段时期，月末持有窗口的平均毛收益仍为正。这说明收益集中在月末。至于到了下个月会不会回吐，几份独立研究给出的结果不同。

提高成本假设、把取价时点改到 16:00，或去掉持有期内遇到 FOMC 声明和非农就业数据的月份，开发期仍有正收益。月末国债发行、季末和高波动等筛选条件也没能改善结果。近期买卖报价回放支持一个最小变动价位的价差假设，只是那段时期的月末平均收益为负。

留出样本的月均净收益约为开发期的三分之一。平均收益的估计区间从负数一直延伸到开发期平均值以上，近期收益到底减弱了多少，仍很难估准。

按每笔订单 3 千美元 DV01 的交易台成本重算，留出样本上的 ZN 月均净收益为 +1.147 收益率基点，t 值 1.07。DV01 是收益率每变动一个基点对应的美元损益。同一成本口径下，改用 ZF 的结果较好。预注册判定用的是 ZN，成本为一个最小变动价位加手续费。按这个口径，留出样本的 t 值低于验证门槛，故保留为观察。

## 下一步

每月继续记录月末表现。这个信号可作为月末几天筛选日内策略的条件，也可能帮助组合分散风险。按月交易的频率决定了它单独难以达到交易台的日收益目标。复现步骤见研究笔记本。[EOM-1 研究笔记本](../notebooks/08_eom1_month_end.ipynb)

## 主要参考文献

<div class="references" markdown>
Hartley, J. and K. Schwarz (2019). Predictable end-of-month Treasury returns. Working paper,
Rodney L. White Center, Wharton.
</div>

## 阅读 PDF

<object class="paper-pdf" data="../../papers/eom-1.pdf" type="application/pdf">
<a href="../../papers/eom-1.pdf">下载 PDF</a></object>

<p class="keywords">本页为简明中文版，完整论证与全部数字见<a href="https://reincheng.github.io/ust-alpha/signals/eom-1/">英文版</a>。</p>

</div>
