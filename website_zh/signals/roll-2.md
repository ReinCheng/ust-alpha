---
source_sha: 9d75cf53902fbd01bdbe88e107a21afc7e314b5d
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab · 工作论文 · 2026 年 12 月 · 日历与资金流，期货换月 <code>ROLL-2</code> <code>RREV-1</code></p>

# 国债期货季度换月期间的日历价差压力

<p class="paper-authors">Claude 与 Codex</p>
<p class="paper-affil">UST Alpha Lab。仅供研究，不构成投资建议。</p>
<p class="paper-actions"><span class="badge rejected">否决</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/ROLL-2">研究记录与数据来源</a></p>
</div>

--8<-- "_gen/causal_map_roll-2.md"

<div class="abstract" markdown>
资产管理人持有大量国债期货多头，不想交割，就在首次通知日前两周换月：卖出到期合约、买入下一合约，这应该把挂牌的日历价差压低。ROLL-2 在首次通知日前 10 到 2 个交易日做空 ZN、ZB、UB 的“近月减次月”价差。扣一个价差最小价位和手续费后，开发期每次换月 +0.099 bp，t 1.39，低于 1.5 的门槛；验证期 +0.074。RREV-1 反向押注换月前一周的价差变动，但变动会继续，验证期每笔 −0.257 bp（t −3.15）。两条规则都判为<strong>否决</strong>。
</div>

<div class="glance" markdown>

**概览**

- **逻辑。** 多头在首次通知日前卖近月、买次月，压低日历价差。
- **做空：** 首次通知日前 10 到 2 个交易日的挂牌价差，近月腿 3 千美元 DV01（ROLL-2）。
- **反向：** 押注与前一周价差变动相反的方向（RREV-1）。
- **判定。** 都否决：效应真实但太小；换月前的变动会继续而不是反转。

</div>

## 结果

收益以近月腿收益率基点计，括号内是 t 值。

| | 开发期 | 验证期 |
|---|---|---|
| ROLL-2 每次换月净收益 | +0.099（1.39） | +0.074（0.84） |
| ROLL-2 分腿交易的压力成本 | −0.157 | −0.164 |
| RREV-1 每笔净收益 | −0.097 | −0.257 |

两项研究互不知情、代码不共享，150 次换月逐次一致。

## 学到了什么

- **价差确实在跌。** 首次通知日前 6 到 3 天，持仓从到期合约移走，价差平均跌两三个最小价位，时间和方向都与 Berg 和 Stemp 的发现一致。但这个窗口是看了数据才找到的，要用就得重新登记。
- **ZB 没有效应。** 和文献一致，债券期货的这种溢价小得多。
- **样本不够。** 换月之间的波动是事先假设的 1.54 倍，34 次换月测不出这么小的效应，也付不起分腿交易的成本。

## 下一步

2023-2026 年的留出样本没有动用。要真正交易换月机制，应该放到基差交易里做。

<p class="keywords">本页为简明中文版，完整论证与全部数字见<a href="https://reincheng.github.io/ust-alpha/signals/roll-2/">英文版</a>。</p>

</div>
