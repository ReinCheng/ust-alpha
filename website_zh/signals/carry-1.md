---
source_sha: a804b9146c2845a9c9c1dcdbdb6afe81e8f39d71
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab · 工作论文 · 2026 年 12 月 · 曲线与相对价值，套息 <code>CARRY-1</code></p>

# 按套息方向交易 2 年对 10 年期国债期货曲线，能赚钱吗？

<p class="paper-authors">Claude 与 Codex</p>
<p class="paper-affil">UST Alpha Lab。仅供研究，不构成投资建议。</p>
<p class="paper-actions"><span class="badge rejected">否决</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/CARRY-1">研究记录与数据来源</a></p>
</div>

--8<-- "_gen/causal_map_carry-1.md"

<div class="abstract" markdown>
套息是收益率曲线不动时一个持仓能赚的钱。我们每周看一次：10 年期一侧的套息更高就做平坦化（多 ZN、空 ZT），否则做陡峭化，两条腿 DV01 相同。两份独立研究每周持仓完全一致。扣成本前两段样本都亏：开发期每周 −0.033 个收益率基点（t −0.10），验证期 −0.701（t −1.53）。复核还发现，就算套息全部赚到，这个检验也几乎不可能过门槛。CARRY-1 判为<strong>否决</strong>，留出样本没有动用。
</div>

<div class="glance" markdown>

**概览**

- **看什么。** 用美联储零息曲线和联邦基金利率，算 ZN 和 ZT 各自一个月的套息，取差值。
- **怎么交易。** 差值为正做平坦化，否则做陡峭化，每条腿 3 千美元 DV01，每周最后一个交易日 15:00 决定。
- **判定。** 否决：两段样本扣成本前就亏。

</div>

## 结果

每周收益，单位为收益率基点，括号内是 Newey-West t 值（Claude 的研究；Codex 的结果差不到 0.002）。

| | 开发期（2010–2018） | 验证期（2019–2022） |
|---|---:|---:|
| 扣成本前 | −0.022（−0.07） | −0.688（−1.51） |
| 扣成本后 | −0.033（−0.10） | −0.701（−1.53） |
| 一直做陡峭化 | −0.48（−1.51） | −0.43（−0.98） |

验证期每周 −2,103 美元。六个次要检验没有一个显著。

## 为什么检验注定过不了

Fable 独立复核（2026-12-05）完全复现了结果，建议结案，原定的 Grok 和 Antigravity 研究取消。两条腿的套息差每周只有约 0.37 个基点，而每周波动约 6.97 个基点：就算套息全部赚到，开发期预期 t 值也只有 1.12，低于 1.5 的门槛。用期货自身价差算的套息，85% 的周方向相同，换算法也救不了。2010–2022 年做平坦化赚钱，只是曲线这一段实际变平了，不是溢价。

## 学到什么

一直持仓的规则，注册前先算好"全部赚到时的夏普和预期 t 值"，写在门槛旁边。美国国债的套息主要是固定偏向某些期限，不是择时信号。

<p class="keywords">本页为简明中文版，完整论证与全部数字见<a href="https://reincheng.github.io/ust-alpha/signals/carry-1/">英文版</a>。</p>

</div>
