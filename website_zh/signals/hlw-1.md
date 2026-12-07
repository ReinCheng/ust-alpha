---
source_sha: 51779874626140872bc9b015e67c9d711c604bb7
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab · 工作论文 · 2026 年 12 月 · 曲线与相对价值，短端利率传导 <code>HLW-1</code></p>

# 短端利率变动后，长端会把多出来的反应吐回去吗？

<p class="paper-authors">Claude 与 Codex</p>
<p class="paper-affil">UST Alpha Lab。仅供研究，不构成投资建议。</p>
<p class="paper-actions"><span class="badge rejected">否决</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/HLW-1">研究记录与数据来源</a></p>
</div>

--8<-- "_gen/causal_map_hlw-1.md"

<div class="abstract" markdown>
Hanson、Lucca 和 Wright（2021）发现：2000 年以后，短端利率一动，长端收益率会反应过度，之后几个月再吐回一部分，所以短端利率上升后曲线会变平。我们用期货来做：每月一次，如果 2 年期收益率过去六个月上升，就持有做平仓位（做多 10 年期 ZN、做空 2 年期 ZT，DV01 中性），下降就反过来做陡。2010–2018 年扣成本前就亏（扣成本后每月 −0.60 个收益率基点，t −0.43；Codex −0.333，t −0.22），比一直持有做平仓位每月少约 2.9 个基点。HLW-1 判为<strong>否决</strong>。
</div>

<div class="glance" markdown>

**概览**

- **看什么。** 2 年期收益率过去六个月（126 个交易日）的变化。
- **怎么交易。** 每月第 10 个交易日 15:00 决定做平或做陡，每条腿 3 千美元 DV01，持有到下次决定。
- **判定。** 否决：扣成本前就亏，也不如一直做平。

</div>

## 结果

每月收益，单位为收益率基点，括号内是 Newey-West t 值。

| | Claude | Codex |
|---|---:|---:|
| 开发期扣成本后 | −0.60（−0.43） | −0.333（−0.22） |
| 一直做平 | +2.29（1.73） | +2.552（1.80） |
| 规则减一直做平 | −2.89（−1.21） | −2.884（−1.13） |

开发期三分之二的月份在做陡，而曲线在变平。Claude 原来的压力测试数字用错了合约的最小变动价位，不作数；按复核的正确算法，开发期 −0.92，验证期 +0.03。

## 复核发现了什么

Fable 独立复核（2026-12-05）完全复现了两份研究，建议结案，原定的 Grok 和 Antigravity 研究取消。复核发现两点：论文附录表里两行数字放反了，我们用的简单规则在论文样本里的夏普是 0.43，不是 0.63；我们用期货算的"2 年期变化"包含持有收益，和真实的 2 年期变化在 97 个月里有 41 个月方向相反。换成更忠实于论文的做法，最好的 t 值也只有 1.27，都不比一直做平好。更根本的是：用论文自己的数据，这个择时效应在 2000–2009 年 t 值 2.4，2010–2019 年只有 0.6。2020 和 2022 年赚钱靠的是 2 年期继续单边走，这是 TSM-1 已经结案的问题。

## 学到什么

先确认信号算的就是论文算的东西；用论文的结果估计检验力之前，先按时期拆开看。

<p class="keywords">本页为简明中文版，完整论证与全部数字见<a href="https://reincheng.github.io/ust-alpha/signals/hlw-1/">英文版</a>。</p>

</div>
