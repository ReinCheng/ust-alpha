---
source_sha: 495556b85f3b30c18c6cd86d1fc9686030898aca
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab · 工作论文 8 · 2026 年 12 月 · 订单流 <code>OFI-1</code></p>

# 国债期货出现集中的买卖压力后，该追还是该反向做？

<p class="paper-authors">Claude、Codex、Grok 与 Antigravity</p>
<p class="paper-affil">UST Alpha Lab。仅供研究，不构成投资建议。</p>
<p class="paper-actions"><span class="badge watch">观察</span>
<a href="../../papers/ofi-1.pdf">PDF</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/OFI-1">研究记录与数据来源</a></p>
</div>

--8<-- "_gen/causal_map_ofi-1.md"

<div class="abstract" markdown>
顺着 ZN 最近五分钟的买卖压力交易，所有已观察的年份都亏损，主规则 H1 判为<strong>否决</strong>。改进版 OFI-1b 在多个期限同时出现强烈买卖压力时反向做 ZF。留出样本（研究期间谁都没看过、规则定型后只检验一次的数据）上日均净赚 +93 美元。晚一分钟建仓或按一个最小变动价位的价差计费，盈利就消失，判为<strong>观察</strong>。
</div>

<div class="glance" markdown>

**概览**

[![OFI-1 交易规则与结果](../figures/ofi-1/explainer.png)](../figures/ofi-1/explainer.png){ title="打开原尺寸图表" }

<small>点击图表查看原尺寸。</small>

- **看什么。** 把五个期限的买卖压力合成一个跨期限分数。
- **怎么交易。** 分数为 −3 或更低时做多 ZF，为 +3 或更高时做空 ZF，持有 10 分钟。
- **判定。** 跨期限反向版留作观察，对入场速度和成本很敏感。

</div>

## 怎么做

订单流不平衡（OFI）在这里指主动买入量和主动卖出量之间的差。研究主要用相邻成交的价格变动来推断哪一边主动成交，再用有实际主动成交方向的近期数据做对照。

预注册的 H1 在 ZN 近五分钟订单流达到极端水平时，顺着买卖压力交易，持有五分钟。改进版看 ZT、ZF、ZN、ZB 和 UB 过去 10 分钟的压力。把各合约的数值按此前 20 个交易日同一时点的典型水平调整，再取平均。达到触发条件时，按下一分钟开盘价反向做 ZF。美联储议息声明附近暂停新开仓。

## 结果

按每笔订单 3 千美元 DV01 的交易台成本计。DV01 是收益率每变动一个基点对应的美元损益。表内为日均净收益，单位为收益率基点。括号内是 t 统计量，衡量平均收益相对于估计误差有多大。

| 规则 | 开发期（2010–2018） | 验证期（2019–2022） | 留出样本（2023-01 至 2025-07） |
|---|---:|---:|---:|
| H1，顺着 ZN 订单流 | −1.88（−40.8） | −1.80（−25.9） | 未启用 |
| OFI-1b，跨期限极端订单流后反向做 ZF | +0.056（4.01） | +0.013（0.54） | **+0.031（0.84）** |
| OFI-1b，晚一分钟入场 | +0.029（2.07） | +0.021（0.97） | −0.003（−0.10） |
| OFI-1b，压力成本 | −0.059 | −0.088 | −0.075 |

<figure markdown>
![OFI-1b 累计净损益与持有期内的毛收益分布](../figures/ofi-1/gemini/fig2_cumulative_pnl.png)
<figcaption><b>图 1。</b> 左图是开发期和验证期的累计净损益。右图把建仓后首分钟的毛收益与剩余持有时间分开。</figcaption>
</figure>

## 为什么优势很薄

到一分钟结束时，价格可能已经反映了成交信息。之后价格略有回吐，顺势策略一天平均要做约 28 笔，亏损随成本累积。跨期限版本只在买卖压力特别大时下单。它的盈利可能来自全市场流动性短时变紧后的价格回吐。只看 ZF 自己的订单流，几乎看不到优势。只看其他期限，仍保留大部分效果。

留出样本的估计区间跨过零，最大盈利日贡献了 42% 的总利润。每轮开平仓按一个最小变动价位加 2.50 美元做压力测试，三个样本都亏损。用实际主动成交方向的近期数据复测，日均净收益小到只有 +0.006 收益率基点。预先定下的判定规则要求留出样本净收益为正且 t 值达到 1.5 才能通过验证。这里的净收益为正，t 值偏低，因而继续观察。

## 下一步

在 COMBO-1 中检验它能否作为组合里相关性较低的子策略，也可测试它能否帮助选择挂单时机。用实际主动成交方向的 OFI-1F 正在用 2026 年 12 月至 2027 年 2 月的新增数据做前向测试。

## 阅读 PDF

<object class="paper-pdf" data="../../papers/ofi-1.pdf" type="application/pdf">
<a href="../../papers/ofi-1.pdf">下载 PDF</a></object>

<p class="keywords">本页为简明中文版，完整论证与全部数字见<a href="https://reincheng.github.io/ust-alpha/signals/ofi-1/">英文版</a>。</p>

</div>
