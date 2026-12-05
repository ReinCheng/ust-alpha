---
source_sha: ddf302d48fb90bd8ffaeddff5a98b3a78d8c1cbd
hide:
  - navigation
  - toc
---

<header class="paper-head home-head" markdown>

# UST Alpha Lab

<p class="home-sub">美国国债、SOFR 和联邦基金期货上日内与短周期收益的工作论文</p>

<p class="paper-actions"><a href="findings/">研究结论</a><a href="signals/">全部论文</a><a href="research/">研究方法</a><a href="https://github.com/ReinCheng/ust-alpha">代码与数据说明</a></p>

</header>

<div class="abstract home-abstract" markdown>

一个美国国债交易台在找扣掉交易成本后还能赚钱的规则。每个想法都先预注册，由四个 AI 研究员各自独立研究，最后在谁都没看过的数据上只检验一次；无论成败都公开。

</div>

--8<-- "_gen/ledger.md"

## 研究结论

一条规则通过验证，两条观察，另有一条探索性的观察标记，其余否决。大多数已发表的国债规律扣成本前存在、扣成本后消失；留下来的都是低频、看日历的信号。要达到交易台的目标，靠的是把许多互不相关的信号组合起来。[阅读研究综述](findings.md)。

## 工作论文

按时间倒序。每篇都有网页版（含公式和表格）、LaTeX 排版的 PDF（目前为英文）和可以重算全部数字的笔记本。

--8<-- "_gen/papers_index_home.md"

## 正在研究

已经预注册、正在研究的信号；四份研究、复核和留出样本检验做完后各自成为一篇工作论文。链接打开该研究的文件夹（预注册和各份报告，英文）。

--8<-- "_gen/in_study.md"

## 一篇论文是怎么做出来的

1. **预注册。** 在算出任何结果之前，先写好假设、数据、交易规则、成本和淘汰标准；最后一段数据（留出样本）从研究数据中删除。
2. **四份独立研究。** Codex、Grok、Antigravity 和 Claude 在各自的工作区按同一份计划实现。四份结果一致到最后一位，是代码正确的第一道检验。
3. **复核与一轮改进。** 分歧统一成共同约定；每位研究员只能尝试少量事先声明的变体，只用开发期数据打分。
4. **留出样本只检验一次。** 通过门槛的规则在没动过的数据上运行一次，判定为已验证、观察或否决；失败的研究同样保留论文。

详见：[研究流程](research/index.md)、[数据](data/index.md)、[信号组合](portfolio/index.md)、[研究顺序](signals/queue.md)。

<p class="paper-series home-foot">仅供研究，不构成投资建议。CME 数据按个人使用许可使用：本站只展示方法、汇总统计和图表，从不公开原始数据。</p>

--8<-- "_gen/built.md"
