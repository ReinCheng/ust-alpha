---
source_sha: 27c24d7e052677597edee757ccce2ccbc4b45cd0
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab · 工作论文 · 2026 年 12 月 · 宏观事件，经济数据发布 <code>ANN-1</code></p>

# 10 年期国债期货的数据发布日溢价

<p class="paper-authors">Claude、Codex 与 Grok</p>
<p class="paper-affil">UST Alpha Lab。仅供研究，不构成投资建议。</p>
<p class="paper-actions"><span class="badge rejected">否决</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/ANN-1">研究记录与数据来源</a></p>
</div>

--8<-- "_gen/causal_map_ann-1.md"

<div class="abstract" markdown>
文献发现，就业、CPI、PPI 数据发布的日子，债券收益更高，像是投资者因承担宏观风险而得到补偿。我们在 ZN 上测试最简单的做法：发布前一天 15:00 做多，发布日 15:00 平仓，避开 FOMC 和月末。扣交易台成本后，2010-2018 年每次 +0.442 bp（265 次），大小和文献相当，但 t 只有 1.30，低于事先定的 1.5。ANN-1 判为<strong>否决</strong>，08:30 留出样本没有动用。
</div>

<div class="glance" markdown>

**概览**

- **逻辑。** 持有久期穿过数据发布要承担风险，可能在发布当天得到补偿。
- **做多：** 就业、CPI、PPI 发布前一天 15:00 到发布日 15:00 的 ZN。
- **做空：** 不做。
- **判定。** 否决：溢价大小和文献相当，但统计上分不出是不是零。

</div>

## 怎么做

数据用 CME 的一分钟 K 线，按 15:00 定价。每次 3 千美元 DV01（收益率变动一个基点的美元损益），一次开平仓按交易台成本计两笔订单。事先定好：开发期净收益不大于零或 Newey-West t 小于 1.5，或验证期不大于零，就否决。

## 结果

收益以收益率基点计，括号内是 t 值。

| | 开发期 2010-2018 | 验证期 2019-2023 |
|---|---:|---:|
| 次数 | 265 | 162 |
| 扣成本后每次收益 | +0.442（1.30） | +0.220（0.41） |
| 加压成本后 | +0.269（0.79） | +0.044（0.08） |

验证期的收益几乎全来自 2022-11-10 一次 CPI；去掉它只剩 +0.026。

## 为什么第一轮的“通过”被撤回

两项研究只在一次非农上有分歧：2013-07-05。Codex 把“前一交易时段”读成 7 月 4 日，没有 15:00 价格，于是剔除了这次大亏损，t 变成 1.54，刚好过线。后来发现数据里根本没有 7 月 4 日的交易时段，交易所日历也没有，所以这种读法不成立。Grok 的第三项研究按原文读，t 1.30，未通过。2026-12-06 结案，判为否决。

## 教训

事先登记时要写清用哪一个交易日历；数据商缺了节假日早盘，“前一交易时段”就变了，门槛结果也跟着变。

<p class="keywords">本页为简明中文版，完整论证与全部数字见<a href="https://reincheng.github.io/ust-alpha/signals/ann-1/">英文版</a>。</p>

</div>
