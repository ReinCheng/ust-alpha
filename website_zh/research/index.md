---
source_sha: 5b34abbb88829ade4d3b41841b580671e3b1982e
---

# 研究流程

## 流程一览（2026 年 12 月 6–7 日起改为分工实现）

早期工作论文由四位研究员（Claude、Codex、Grok、Antigravity）在独立工作区各做一份。按下方 `PROCESS.md` 的现行规程，新研究先过 Day-0 检验力门槛，再由两份独立实现加红队复核完成；开发期或验证期被否决的规则直接结题，不再运行留出样本。

```mermaid
flowchart LR
    D0["Day-0 卡片 + 检验力门槛<br/>（L0 筛查 / 预注册）"] --> C1["Claude<br/>机制与 H1"]
    D0 --> C2["Codex<br/>实现与 H1"]
    C1 & C2 --> ID["逐笔对账与复核"]
    ID --> RT["红队审查<br/>（Grok 或 Antigravity）"]
    RT --> R2["第二轮（可选）<br/>开发期选择，验证期否决"]
    R2 --> BR["留出前盲态复现"]
    BR --> H["留出样本，只检验一次<br/>（2026-12-07 起 NW t ≥ 2.0）"]
    H --> W["FINAL + decision.json + 论文"]
```

--8<-- "_gen/process.md"

## 现行状态与判定规则摘要

依据上方 `PROCESS.md` 第 4 节和第 6 节：

- **留出样本门槛：** 2026-12-07 起新登记的研究须在留出样本达到 Newey-West $t \ge 2.0$ 才判为 `validated`（$1.0 \le t < 2.0$ 为 `watch` 并转入前向账本）；此前已冻结的研究沿用各自预注册门槛。
- **三字段状态（`decision.json`）：**
  - `stage`（阶段）：`queued` · `pre-registered` · `in study` · `in review` · `round 2` · `holdout` · `closed`
  - `verdict`（统计判定）：`rejected`（否决）· `watch`（观察）· `validated`（已验证）
  - `use`（组合用途）：`none` · `research benchmark` · `combination candidate` · `forward watch`
- **不直接进入实盘：** 本仓库中没有任何内容直接下单，实盘交易由负责人另行决定和执行。

## 每项研究都遵守的规则

- **不能用未来数据。** *t* 时刻的值只能用 *t* 之前收到的数据；目标从 *t* 加上延迟后开始；每个因子都有自动的因果性测试：篡改未来数据，确认输出不变。
- **留出样本只用一次**，在最后由 Claude 运行。
- **每次试验都记录**，包括失败的：[试验日志](trials.md)。
- **始终计入成本。** 不报告只有毛收益的结果。
