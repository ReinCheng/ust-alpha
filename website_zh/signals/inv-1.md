---
source_sha: 3e73bfc98b26ba0d54096179766372f3cf8e704b
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab · 工作论文 · 2026 年 12 月 · 宏观事件，国债供给 <code>INV-1</code></p>

# 交易商接下新发国债后，下一周能赚到补偿吗？

<p class="paper-authors">Claude 与 Codex</p>
<p class="paper-affil">UST Alpha Lab。仅供研究，不构成投资建议。</p>
<p class="paper-actions"><span class="badge rejected">否决</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/INV-1">研究记录与数据来源</a></p>
</div>

--8<-- "_gen/causal_map_inv-1.md"

<div class="abstract" markdown>
Fleming、Nguyen 和 Rosenberg（2024）发现：一级交易商在国债招标中接下终端投资者不要的部分，之后一周价格上涨，算是对他们持仓的补偿，但金融危机后补偿变小。我们在每次附息国债交割日 15:00 做多 10 年期国债期货 ZN，持有五个交易日，交易商接得越多仓位越大。2011–2018 年基本不赚钱（扣成本后每次 +0.009 个收益率基点，t 0.02，两份独立研究结果相同），2019–2022 年亏损（每次 −0.80）。扣成本前收益就是零，也和交易商接了多少无关，这正是论文自己 2010 年后的结论。INV-1 判为<strong>否决</strong>。
</div>

<div class="glance" markdown>

**概览**

- **看什么。** 每次交割日一级交易商接下的新券数量。
- **怎么交易。** 交割日 15:00 做多 ZN，最多 3 千美元 DV01，持有五个交易日，避开月末窗口。
- **判定。** 否决：扣成本前就是零。

</div>

## 结果

每次持仓的收益，单位为收益率基点，括号内是 Newey-West t 值。

| | Claude | Codex |
|---|---:|---:|
| 开发期扣成本后 | +0.009（0.02） | +0.009（0.018） |
| 验证期扣成本后 | −0.803（−0.98） | −0.800（−0.971） |

开发期那一点正收益全部来自 2011 年下半年；去掉 2011 年，t 值是 −0.99。六个变体没有一个开发期 t 值超过 0.3。成本每次只有 0.03 个基点，不是失败原因。

## 复核发现了什么

Fable 独立复核（2026-12-05）从头重写了规则，得到同样的 277 次持仓，建议结案，原定的 Grok 和 Antigravity 研究取消。复核又按论文的思路检验了几种更好的做法：收益不随交易商接券多少变化；改在招标日入场也没用，月末那部分收益属于 EOM-1；交割周和其他时间的收益一样。论文给出了原因：投资基金取代了交易商在招标中的角色。交易商在附息国债中标中的份额从 2010–2012 年的 46% 降到 2025–2026 年的 10%。未用的留出样本只有 98 次交割，也测不出这么小的效应。

## 学到什么

注册前先看论文的危机后结果；把论文的时间点翻译成交易规则时要小心（论文的“一周”从招标开始，不是从交割开始）。

<p class="keywords">本页为简明中文版，完整论证与全部数字见<a href="https://reincheng.github.io/ust-alpha/signals/inv-1/">英文版</a>。</p>

</div>
