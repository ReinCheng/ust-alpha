---
source_sha: 03b559d9154c5d7ea7e5f9b9c6e3aa0ab60486a6
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab · 工作论文 10 · 2026 年 12 月 · 跨资产领先滞后关系 <code>XA-1</code></p>

# 股指、商品和外汇期货能预测国债期货吗？

<p class="paper-authors">Claude、Codex、Grok 与 Antigravity</p>
<p class="paper-affil">UST Alpha Lab。仅供研究，不构成投资建议。</p>
<p class="paper-actions"><span class="badge rejected">否决</span>
<a href="../../papers/xa-1.pdf">PDF</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/XA-1">研究记录与数据来源</a></p>
</div>

--8<-- "_gen/causal_map_xa-1.md"

<div class="abstract" markdown>
用股指期货的涨跌判断 10 年期国债期货 ZN 会不会补涨或补跌，开发期每笔毛收益为 +0.026 收益率基点，但 2026 年 12 月 6 日 Fable 复核显示扣成本前也不存在跨资产领先：只看股指的规则开发期每笔 −0.001 基点（t −0.2）、验证期 −0.014（t −2.4），零斜率的 ZN 自身反转贡献了 +0.026 中的 +0.023（全部毛收益来自 ZN 自身第一分钟的成交反转），且大约只够付一半交易成本。扣成本后，两段样本均亏损。换成黄金或日元来预测 ZF 的规则（本质上也是 ZF 自身的 15 分钟反转）也在验证期亏损。XA-1 判为<strong>否决</strong>。
</div>

<div class="glance" markdown>

**概览**

[![XA-1 交易规则与结果](../figures/xa-1/explainer.png)](../figures/xa-1/explainer.png){ title="打开原尺寸图表" }

<small>点击图表查看原尺寸。</small>

- **看什么。** 用标普 500 股指期货 ES 的变动估算 ZN 应该怎么走，再与 ZN 的实际变动比较。
- **怎么交易。** 偏差达到两个标准差，也就是平时偏差波动尺度的两倍，就朝预期补涨或补跌的方向交易，持有五分钟。
- **判定。** 否决。扣成本前不存在股指领先，毛收益全是 ZN 自身反转，且不够付交易成本；黄金和日元版本也在验证期亏损。

</div>

## 怎么做

不同市场消化消息的速度可能不同。研究用 CME Globex 的一分钟成交 K 线，比较股指、原油、黄金、欧元和日元期货对美国国债期货的预测能力。主规则 H1 用过去 20 个交易日的数据估计 ZN 通常如何跟随 ES，再对照这两个合约最近五分钟的涨跌。算出的预期涨幅高于实际涨幅，才考虑做多。实际涨幅超过预期，就考虑做空。偏差够大才在下一分钟开盘建仓。美联储议息声明附近暂停新开仓。

一轮开平仓按每笔订单 3 千美元 DV01 的交易台成本计算。DV01 是收益率每变动一个基点对应的美元损益。压力成本是一个最小变动价位加 2.50 美元。

## 结果

净收益按日平均，以收益率基点计。括号是 Newey-West t 统计量，衡量平均收益相对于估计误差有多大。

| 规则 | 开发期日均净收益（2010–2018） | 验证期日均净收益（2019–2022） |
|---|---:|---:|
| H1，ES 预测 ZN（Claude） | **−0.218（−5.87）** | **−0.373（−5.63）** |
| H1，独立复现（Antigravity） | −0.239（−6.43） | −0.380（−5.75） |
| 黄金 GC 预测 ZF（Claude） | +0.049（2.10） | −0.018（−0.36） |
| 日元 6J 预测 ZF（Antigravity） | +0.037（2.15） | −0.027（−0.72） |
| 黄金 GC 预测 ZF（Grok） | +0.039（2.24） | −0.032（−0.81） |
| 黄金 GC 预测 ZF（Codex） | +0.044（2.53） | −0.051（−1.56） |

## 为什么没赚到

2026 年 12 月 6 日 Fable 复核显示，扣成本前不存在跨资产领先：只看股指的规则开发期毛收益为 −0.001 基点（t −0.2）、验证期为 −0.014（t −2.4）；把 ES 的斜率设为零（ZN 自身反转）就贡献了 +0.026 中的 +0.023，大部分发生在第一分钟的成交上。四位研究员先各自只用开发期挑选改进规则，结果都用黄金或日元最近 15 分钟的涨跌来预测 ZF，本质上也是 ZF 自身的 15 分钟反转（只看 ZF 的对照毛 t 值 3.41，与原规则日净收益差 +0.007 基点，t 0.52）。偏差较大时才交易，持有时间与回看时间相同。扣除交易台成本，开发期略赚，验证期全部亏损，连开发期达到预设 t 值门槛的方案也未能通过。按压力成本重算都亏损，推迟一分钟建仓也会降低开发期的统计把握。

## 下一步

这些检验不能说明跨资产涨跌一定能用来筛选其他信号。XA-1 的留出样本（研究期间谁都没看过、最后只检验一次的数据）没有动用。

## 阅读 PDF

<object class="paper-pdf" data="../../papers/xa-1.pdf" type="application/pdf">
<a href="../../papers/xa-1.pdf">下载 PDF</a></object>

<p class="keywords">本页为简明中文版，完整论证与全部数字见<a href="https://reincheng.github.io/ust-alpha/signals/xa-1/">英文版</a>。</p>

</div>
