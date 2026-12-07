---
source_sha: 1a95107a0120ddb7fff1126d150720a373315df9
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab · 工作论文 · 2026 年 12 月 · 宏观事件，经济数据发布 <code>ATT-1</code></p>

# 数据发布前市场越忙，发布后几天会反转吗？

<p class="paper-authors">Claude 与 Codex</p>
<p class="paper-affil">UST Alpha Lab。仅供研究，不构成投资建议。</p>
<p class="paper-actions"><span class="badge rejected">否决</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/ATT-1">研究记录与数据来源</a></p>
</div>

--8<-- "_gen/causal_map_att-1.md"

<div class="abstract" markdown>
一篇美联储工作论文认为：大家都盯着一项数据时，收益率会反应过度、之后几天回吐；没人关注时，走势会延续。我们在非农、CPI、PPI 发布日，用 08:30 之前 ZN 的成交量代表"关注度"。忙碌早晨后反向交易大幅波动，开发期每笔只赚 +0.28 个收益率基点（t 0.21），验证期亏 −2.72；清淡早晨后顺势交易两段都亏。第二轮各自挑出的最佳版本也在验证期亏损。复核发现，早盘成交量并不是论文说的"关注度"。ATT-1 判为<strong>否决</strong>。
</div>

<div class="glance" markdown>

**概览**

- **H1（反向）。** 早盘很忙且 08:30–08:35 波动大，第二天 15:00 起反向持有 ZN 到第五个交易日。
- **H2（顺势）。** 早盘清淡且波动大，08:45 起顺势持有到第五个交易日。
- **判定。** 否决：两条都不成立。

</div>

## 结果

每笔交易的收益率基点，括号内是 Newey-West t 值（Codex 的研究）。

| 规则 | 开发期（2010–2018） | 验证期（2019–2023） |
|---|---:|---:|
| H1 反向 | +0.28（0.21） | −2.72（−1.45） |
| H2 顺势 | −2.65（−1.80） | −0.76（−0.35） |

2022–2023 年通胀时期，大幅波动之后往往继续走，H1 每笔亏 −4.70。第二轮 Claude 只做 CPI 日（开发期 +1.80，验证期 −0.16），Codex 只做清淡早晨（开发期 +2.09，验证期 −0.28），都没过验证期。

## 复核发现了什么

Fable 独立复核（2026-12-05）完全复现了四个脚本，建议结案，原定的 Grok 和 Antigravity 研究取消。论文里的关注度是发布前五个交易日彭博新闻里这个话题的占比，是一个慢变量；我们用的是当天早盘成交量，它几乎预测不了反应的大小，2022 年 CPI 反应是平时的五倍，早盘成交量却没有升高。就算有完美的关注度数据，论文的估计也只剩约 1.5 个基点的回吐，远小于持有几天的波动。

复核还看到一个事后发现：CPI 日的大幅波动，从第二天到第八天反向交易，两段样本都赚。但它是在约 130 个组合里挑出来的，没有机制解释，干净样本也太少，只记作前向跟踪的线索。

## 学到什么

先确认代理变量真的像它要代表的东西（关注度至少应该放大反应），再去测它能预测什么。

<p class="keywords">本页为简明中文版，完整论证与全部数字见<a href="https://reincheng.github.io/ust-alpha/signals/att-1/">英文版</a>。</p>

</div>
