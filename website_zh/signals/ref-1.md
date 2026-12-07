---
source_sha: 79e9ab9d16e746b7846c3f67779a36b918037913
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab · 工作论文 9 · 2026 年 12 月 · 美国国债发行安排 <code>REF-1</code></p>

# 季度再融资公告前的上涨：2018 年前有，之后消失

<p class="paper-authors">Claude、Codex、Grok 与 Antigravity</p>
<p class="paper-affil">UST Alpha Lab。仅供研究，不构成投资建议。</p>
<p class="paper-actions"><span class="badge rejected">否决</span>
<a href="../../papers/ref-1.pdf">PDF</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/REF-1">研究记录与数据来源</a></p>
</div>

--8<-- "_gen/causal_map_ref-1.md"

<div class="abstract" markdown>
在美国财政部公布季度再融资借款预估前做多长期国债期货 ZB，开发期有收益，验证期转亏。早期的交易日多数落在月末，但它比同位置的其他月末日多赚约 2.8 个基点；2019 年以后这部分超额消失。收益没有延续，判为<strong>否决</strong>。
</div>

<div class="glance" markdown>

**概览**

[![REF-1 交易规则与结果](../figures/ref-1/explainer.png)](../figures/ref-1/explainer.png){ title="打开原尺寸图表" }

<small>点击图表查看原尺寸。</small>

- **怎么看日历。** 财政部会预先公布季度再融资借款预估的发布日期，前一个交易日往往落在月末。
- **怎么交易。** 在公布前最后一个交易日的美东时间 15:00 平仓，往前一个交易日同一时点买入 ZB。
- **判定。** 否决：2018 年以后收益没有延续。

</div>

## 怎么做

美国财政部在季度再融资前公布预计要借多少钱。已有研究发现，长期美国国债在公布前一个交易日容易上涨，债务上限紧张时涨幅尤其明显。这里用财政部日历和 CME 成交 K 线检验相同现象。建仓和平仓都取 15:00 前的最后成交价。成本按每笔订单 3 千美元 DV01 的交易台成本估算，DV01 是收益率每变动一个基点对应的美元损益。

## 公告前一天的收益

表中为每次事件的净收益，以收益率基点计。括号内是 Newey-West t 统计量，衡量平均收益相对于估计误差有多大。

| 样本 | 事件数 | 全部事件 | 月末最后三个交易日 | 其他日子 |
|---|---:|---:|---:|---:|
| 开发期（2010–2018） | 34 | +2.18（2.65） | 26 次，+3.16（3.68） | 8 次，−0.99（−0.56） |
| 验证期（2019–2022） | 16 | −0.42（−0.58） | 12 次，+0.05（0.05） | 4 次，−1.81（−2.19） |

三份独立实现得到相同结果。另一份取价时点略有差别，两期收益方向一致。提高成本也没有改变两期的盈亏方向。开发期和验证期都在原论文的样本时间范围内。换到同月的其他周一之前做类似的交易，两个样本都亏损，公告前的交易只在开发期表现更好。

## 下一步

去掉月末后，换合约或改取价时点也没有方案通过开发期门槛。原稿据此说它“其实就是月末效应”，这个说法不对（2026-12-06 按 Fable 复核更正）：和同位置的其他月末日相比，公告前一天在开发期多赚 +2.81 基点（t 值 3.22），验证期为 −0.85（t 值 −0.97）。所以它是一个 2018 年前存在、之后消失的效应，而不是从来不存在。否决的理由是收益没有延续。不再把再融资日当作月末交易的筛选条件。REF-1 的留出样本只有 16 次事件，保留封存。

## 主要参考文献

<div class="references" markdown>
Wang and Zhao (2025). Pre-Refunding Announcement Gains in U.S. Treasurys. Working paper, SSRN 4764295 (draft of 16 July 2025).
</div>

## 阅读 PDF

<object class="paper-pdf" data="../../papers/ref-1.pdf" type="application/pdf">
<a href="../../papers/ref-1.pdf">下载 PDF</a></object>

<p class="keywords">本页为简明中文版，完整论证与全部数字见<a href="https://reincheng.github.io/ust-alpha/signals/ref-1/">英文版</a>。</p>

</div>
