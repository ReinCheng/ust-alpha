---
source_sha: 2835b783c8394c7ae17b8c6fb279017c7a14b7b4
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab · 工作论文 · 2026 年 12 月 · 订单流与微观结构，成交流 <code>ONI-1</code></p>

# 尾盘订单失衡与 10 年期国债期货的隔夜反转

<p class="paper-authors">Claude、Codex、Grok 与 Antigravity</p>
<p class="paper-affil">UST Alpha Lab。仅供研究，不构成投资建议。</p>
<p class="paper-actions"><span class="badge rejected">否决</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/ONI-1">研究记录与数据来源</a></p>
</div>

--8<-- "_gen/causal_map_oni-1.md"

<div class="abstract" markdown>
美国下午如果国债期货各期限的成交明显一边倒，交易商可能把这批仓位带过夜，等流动性回来时让价卸掉。我们从 18:30 夜盘开盘到 03:00 反向持有 ZN。扣交易台成本后，开发期每笔 +0.164 bp（387 笔，t 2.18），验证期 +0.209，四项独立研究结果一致。唯一一次留出检验（2023-2026 年，172 笔）每笔 −0.033 bp（t −0.22）。ONI-1 判为<strong>否决</strong>。
</div>

<div class="glance" markdown>

**概览**

- **逻辑。** 交易商吸收尾盘的单边卖盘（或买盘），隔夜让价卸货，所以隔夜走势会反向。
- **做多：** 下午明显偏卖时，18:30 到 03:00 做多 ZN。
- **做空：** 下午明显偏买时，同一时段做空 ZN。
- **判定。** 否决：开发期和验证期赚钱，留出样本上持平偏亏。

</div>

## 留出检验

计划和脚本在运行前提交，先只按成交流数出 172 个信号，再看价格。收益以收益率基点计。

| 成本 | 每笔收益 | t |
|---|---:|---:|
| 交易台成本（决策线） | −0.03306 | −0.22 |
| 两边都吃价差（0.2232 bp） | −0.20192 | −1.35 |
| 扣成本前 | +0.02128 | 0.14 |

扣成本前的效应已经消失，隔夜收益也不再随失衡变化（斜率 t 0.20）。按年份看有赚有亏，推迟 30 或 60 分钟入场也没有帮助。

## 一次崩溃

第一次运行在报价回放这一附带步骤崩溃，原因是没有时区的报价时间戳碰上 UTC 时间；没有写出也没有打印任何数字。修了一行（规则、窗口、成本、门槛都没改）后，从提交 50e52d7 重跑一次，这次是正式结果，两次记录都保留。

## 教训

四套代码结果一致只能证明代码没错，不能证明效应存在，因为它们读的是同一批数据。留出检验事先定好压力成本、斜率检验和用途，结果就不会有歧义。本类规则 2023-2026 年的数据已经用完，以后只能用 2026 年 12 月起的前向数据检验。

<p class="keywords">本页为简明中文版，完整论证与全部数字见<a href="https://reincheng.github.io/ust-alpha/signals/oni-1/">英文版</a>。</p>

</div>
