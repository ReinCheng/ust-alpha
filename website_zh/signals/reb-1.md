---
source_sha: f4c9ea5efe443d71fc7ecd428ddb006a64c768c9
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab · 工作论文 · 2026 年 12 月 · 日历与资金流，再平衡 <code>REB-1</code></p>

# 抢跑 60/40 基金的再平衡：只做国债这一边行不行？

<p class="paper-authors">Claude 与 Codex</p>
<p class="paper-affil">UST Alpha Lab。仅供研究，不构成投资建议。</p>
<p class="paper-actions"><span class="badge rejected">否决</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/REB-1">研究记录与数据来源</a></p>
</div>

--8<-- "_gen/causal_map_reb-1.md"

<div class="abstract" markdown>
股票涨多了，60/40 基金就要卖股票、买国债，这种交易可以从公开价格提前算出来。论文发现它能预测第二天"股票减国债"的收益。交易台只能做国债，所以我们只做 ZN 这一边，从 15:00 持有到下一交易日 15:00。两份独立研究在开发期每天只赚 +0.067 和 +0.071 个收益率基点，t 值 0.63 和 0.70，远低于 2.0 的门槛；第二轮各自挑出的最佳版本也不过关。复核发现这点收益其实只是"平均偏多国债"赚的，信号本身的择时贡献为零。REB-1 判为<strong>否决</strong>。
</div>

<div class="glance" markdown>

**概览**

- **看什么。** 用 ES 和 ZN 期货价格模拟 60/40 组合，算出再平衡的方向和大小。
- **怎么交易。** 预计基金要买国债就做多 ZN，要卖就做空，每笔订单 3 千美元 DV01。
- **判定。** 否决：开发期 t 值 0.63 和 0.70，门槛 2.0。

</div>

## 结果

每日收益，单位为收益率基点，括号内是 Newey-West t 值。

| 规则 | 开发期（2010–2018） | 验证期（2019–2023） |
|---|---:|---:|
| H1，Claude | +0.067（0.63） | −0.055（−0.32） |
| H1，Codex | +0.071（0.70） | +0.028（0.17） |
| 第二轮 Claude：ZB，只用阈值信号 | +0.126（1.29） | +0.085（0.56） |
| 第二轮 Codex：UB，信号够大才交易 | +0.071（1.17） | −0.033（−0.28） |

## 复核发现了什么

Fable 独立复核（2026-12-05）逐字节复现了两份研究，建议结案，原定的 Grok 和 Antigravity 研究取消。H1 有 75% 的日子做多 ZN，而这段时间国债整体上涨：开发期的收益完全来自"平均偏多"，信号的择时部分是 −0.000。一直做多 ZN 反而多赚一倍。按论文自己的回归（加上动量控制），开发期 ZN 对信号的系数只有 +0.012（t 0.29），论文是 +0.084。再平衡效应主要在股票上，交易台做不了。

## 后续：EMR-1

复核 XMOM-1 时发现同一机制的另一种表现：月末再平衡之后的下一个交易日，国债会回吐一部分。这条规则是搜出来的，所以单独登记为 EMR-1（2026-12-06），只用从未看过的 2023–2026 年月末来判定。2026-12-07 的唯一一次留出检验每笔净收益 −0.597 个基点（t −0.69），EMR-1 被拒（[EMR-1](emr-1.md)）；此次运行也邻居暴露了 REB-1 的 2023–2026 年月末日期，后续任何 REB-1 衍生规则都需要前向窗口。

## 学到什么

规则平均偏向一边时，要拿"同样平均仓位的固定持仓"做基准，单独报告择时部分。

<p class="keywords">本页为简明中文版，完整论证与全部数字见<a href="https://reincheng.github.io/ust-alpha/signals/reb-1/">英文版</a>。</p>

</div>
