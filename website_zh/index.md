---
source_sha: d00df6e59681eda993eda06c7126cc4b4a5ecadc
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

一个美国国债交易台在找扣掉交易成本后还能赚钱的规则。每个想法都先预注册，在各自的工作区独立实现（早期论文为四份独立研究，2026 年 12 月起改为分工实现加红队复核），通过开发期和验证期后，在谁都没看过的留出样本上只检验一次；无论成败都公开。

</div>

--8<-- "_gen/ledger.md"

## 研究结论

两条规则通过验证但优势很薄（`FOMC-1`、`OPS-1`，均为前向观察），三条列为观察（`EOM-1`，另有 `OFI-1` 和 `AUC-2` 已结题停用；`EQS-1` 仍在研究中、列为观察），其余否决（`GK-112C` 已于 2026 年 12 月 6 日更正为否决）。大多数已发表的国债规律扣成本前存在、扣成本后消失；留下来的都是低频、看日历的信号。要达到交易台的目标，靠的是把许多互不相关的信号组合起来。[阅读研究综述](findings.md)。

## 工作论文

按时间倒序。全部 29 篇论文都有网页版（含公式和表格）；其中 11 篇附有 LaTeX 排版的 PDF（目前为英文），7 篇附有可重算数字的笔记本。

--8<-- "_gen/papers_index_home.md"

## 尚未写成工作论文的研究

已预注册、目前仍在研究、已冻结等待前向跟踪，或第一轮后已结题的信号（2026 年 12 月 6 日取消 Grok 和 Antigravity 的 L2 复现；开发期或验证期被否决的规则不再跑留出样本）。链接打开该研究的文件夹（预注册和各份报告，英文）。

--8<-- "_gen/in_study.md"

## 一篇论文是怎么做出来的

1. **预注册。** 在算出任何结果之前，先写好假设、数据、交易规则、成本和淘汰标准；最后一段数据（留出样本）从研究数据中删除。
2. **独立实现与红队复核。** 早期论文在四个独立工作区由 Codex、Grok、Antigravity 和 Claude 各自完成；2026 年 12 月 6–7 日起改为两份独立实现（Claude 与 Codex 逐笔对账），加上 Grok 或 Antigravity 的红队复核，并在留出检验前做盲态复现。
3. **复核与一轮改进。** 分歧统一成共同约定；通过初筛的规则只能尝试少量事先声明的变体，只用开发期数据打分。
4. **留出样本只检验一次。** 开发期或验证期被否决的规则直接结题，不动用留出样本；通过门槛的规则在没动过的数据上运行一次，判定为已验证、观察或否决，失败的研究同样保留记录。

详见：[研究流程](research/index.md)、[数据](data/index.md)、[信号组合](portfolio/index.md)、[研究顺序](signals/queue.md)。

<p class="paper-series home-foot">仅供研究，不构成投资建议。CME 数据按个人使用许可使用：本站只展示方法、汇总统计和图表，从不公开原始数据。</p>

--8<-- "_gen/built.md"
