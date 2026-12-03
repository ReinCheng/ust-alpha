---
source_sha: 82f89efd931689a405f1bb497d19bf86b9f0d899
hide:
  - navigation
  - toc
---

<div class="lab-masthead" markdown>

<svg class="lab-curve" viewBox="0 0 820 150" role="img" aria-label="美国国债收益率曲线示意图：从 3 个月到 30 年">
  <line class="axis" x1="20" y1="130" x2="800" y2="130"/>
  <path class="curve-old" d="M20,118 C120,102 210,90 320,84 S560,70 800,64"/>
  <path class="curve" d="M20,52 C80,70 150,96 240,98 C360,101 470,82 600,62 S760,36 800,30"/>
  <circle class="node" cx="20" cy="52" r="4"/><circle class="node" cx="240" cy="98" r="4"/>
  <circle class="node" cx="400" cy="92" r="4"/><circle class="node" cx="600" cy="62" r="4"/>
  <circle class="node" cx="800" cy="30" r="4"/>
  <text x="20" y="146">3M</text><text x="232" y="146">2Y</text><text x="392" y="146">5Y</text>
  <text x="588" y="146">10Y</text><text x="780" y="146">30Y</text>
</svg>

# UST Alpha Lab

<p class="lede">一个美国国债交易台在国债、SOFR 和联邦基金期货上寻找日内和短周期收益的研究论文。<strong>每个想法都先预注册，由四个 AI 研究员独立研究，用谁都没看过的数据做最终检验；无论成败都公开发表。</strong></p>

--8<-- "_gen/ledger.md"

</div>

## 我们发现了什么

一条规则通过验证，四条观察，其余否决：大多数已发表的国债规律扣成本前存在、扣成本后消失，留下来的都是低频、看日历的信号。[阅读研究综述](findings.md)。

## 工作论文

按时间倒序。每篇论文都有网页版（含公式和表格）、LaTeX 排版的 PDF（目前为英文）以及可以重算全部数字的笔记本。

--8<-- "_gen/papers_index_home.md"

## 一篇论文是怎么做出来的

1. **预注册。** 在算出任何结果之前，先写好假设、数据、交易规则、成本和淘汰标准；最后一段数据（留出样本）从研究数据中删除。
2. **四份独立研究。** Codex、Grok、Antigravity 和 Claude 在各自的工作区按同一份计划实现。四份结果一致到最后一位，是代码正确的第一道检验。
3. **复核与一轮改进。** 分歧统一成共同约定；每位研究员最多尝试二十个事先声明的变体，只用开发期数据打分。
4. **留出样本只检验一次。** 通过门槛的规则在没动过的数据上运行一次，判定为已验证、观察或否决；失败的研究同样保留论文。

详见：[研究流程](research/index.md)、[数据](data/index.md)、[信号组合](portfolio/index.md)。

<p class="paper-series">仅供研究，不构成投资建议。CME 数据按个人使用许可使用：本站只展示方法、汇总统计和图表，从不公开原始数据。</p>

--8<-- "_gen/built.md"
