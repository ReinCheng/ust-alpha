---
source_sha: 772cdc05758b1b07a21d12b68144a550f67e28c8
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab · 工作论文 · 2026 年 12 月 · 动量，时间序列动量 <code>TSM-1</code></p>

# 2 年期国债期货上个月涨，下周还会涨吗？

<p class="paper-authors">Claude 与 Codex</p>
<p class="paper-affil">UST Alpha Lab。仅供研究，不构成投资建议。</p>
<p class="paper-actions"><span class="badge rejected">否决</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/TSM-1">研究记录与数据来源</a></p>
</div>

--8<-- "_gen/causal_map_tsm-1.md"

<div class="abstract" markdown>
一篇 2024 年的论文发现：短期美国国债过去一个月的涨跌能预测下个月，因为美联储调息是渐进的、市场总是低估一轮周期能走多远。我们每周看一次 2 年期国债期货 ZT 过去 21 个交易日的累计涨跌，涨就做多、跌就做空。开发期扣成本前就亏（每周 −0.401 个收益率基点，扣成本后 −0.412，t −1.60），还不如一直持有 ZT。验证期的盈利来自 2020 和 2022 年的三周政策冲击。论文附录本身就说这个效应在金融危机后变弱了。TSM-1 判为<strong>否决</strong>。
</div>

<div class="glance" markdown>

**概览**

- **看什么。** ZT 过去 21 个交易日的累计收益。
- **怎么交易。** 每周最后一个交易日 15:00 决定做多或做空，3 千美元 DV01，持有一周。
- **判定。** 否决：开发期扣成本前就亏。

</div>

## 结果

每周收益，单位为收益率基点，括号内是 Newey-West t 值（Claude 的研究）。

| | 开发期（2010–2018） | 验证期（2019–2022） |
|---|---:|---:|
| 扣成本后 | −0.412（−1.60） | +0.650（0.71） |
| 一直做多 ZT | +0.255 | −0.890 |

开发期九年里有六年亏。验证期 34 个议息周每周 +4.71，其余周 −0.143：赚的是政策冲击，不是稳定的趋势。Codex 的研究结果相同方向（−0.231，t −1.32）。

## 复核发现了什么

Fable 独立复核（2026-12-05）逐字节复现了结果并用独立代码重算了每一周，建议结案，原定的 Grok 和 Antigravity 研究取消。论文附录写明：一个月动量在金融危机后明显变弱，做空那一边在所有期限上都拉低夏普，2 年期多空版本的夏普约 0.39，不如一直持有。2016–2018 年加息时 2 年期收益率升了约 150 个基点，但做空 ZT 只赚 43 个基点，因为加息路径早已反映在远期价格里。复核还发现留出样本并不干净：FOMC-1 的留出检验已经算过 2023–2026 年议息前 ZT 的趋势方向。

## 学到什么

先读论文附录；趋势规则要和"一直持有"比；验证期靠几周政策冲击赚的钱，不是趋势。

<p class="keywords">本页为简明中文版，完整论证与全部数字见<a href="https://reincheng.github.io/ust-alpha/signals/tsm-1/">英文版</a>。</p>

</div>
