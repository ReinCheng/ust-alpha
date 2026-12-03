# English → 简体中文 glossary (Claude's independent draft, 2026-12-02)

Rules: Simplified Chinese in the register of a Chinese academic finance paper. Keep unchanged:
tickers and contract codes (ZN, ZF, ZT, TN, ZB, UB, SR1, SR3, ZQ, ES), signal IDs (EOM-1), numbers,
signs, formulas, statistic symbols (t, p), units bp and USD, author names, titles and journals of
references. On the first use in a page, give the English in parentheses for the terms marked *.

## Research process

| English | 中文 | Note |
|---|---|---|
| pre-registration* | 预注册 | standard in Chinese methodology writing (预注册研究) |
| pre-registered | 预先注册的 | |
| holdout (window, sample)* | 留出样本（期） | "holdout run" = 留出样本检验; ML usage 留出集 |
| development window | 开发期（样本内） | |
| validation window | 验证期 | |
| in sample / out of sample | 样本内 / 样本外 | |
| study extract | 研究数据抽取（已剔除留出样本） | |
| kill criteria* | 否决标准 | |
| gate | 门槛 | "passes the gate" = 通过门槛 |
| round 1 / round 2 | 第一轮 / 第二轮 | |
| review (of round 1) | 第一轮复核 | |
| amendment | 修订（注明日期） | |
| peer review | 同行评审 | |
| referee / referee report | 审稿人 / 审稿报告 | |
| major / minor revision | 大修 / 小修 | standard journal usage |
| independent study | 独立研究 | |
| blind replication | 盲复现 | |
| variant; declared variants | 变体；预先声明的变体 | |
| trials log | 试验日志 | |
| look-ahead (bias)* | 前视偏差 | standard 前视偏差 (look-ahead bias) |
| causality check | 因果性检验 | |
| placebo (test) | 安慰剂检验 | |
| multiple testing | 多重检验 | |
| Holm correction | Holm 校正 | |
| deflated Sharpe ratio* | 折减夏普比率 | first use: 折减夏普比率（deflated Sharpe ratio, DSR） |
| Newey-West t | Newey-West t 值 | |
| annual Sharpe ratio | 年化夏普比率 | |
| hit rate | 胜率 | |
| confidence interval | 置信区间 | |
| winsorised mean | 缩尾均值 | |
| leave-one-out | 留一法 | |
| robustness | 稳健性 | |
| conditioner | 条件变量 | |
| exploratory | 探索性 | |
| verdict | 结论 | |
| validated / watch / rejected | 已验证 / 观察 / 否决 | site badges |
| lead (for a forward test) | 线索（供前瞻检验） | |
| forward test | 前瞻检验（实盘前跟踪） | |
| working paper | 工作论文 | |
| abstract / keywords / references | 摘要 / 关键词 / 参考文献 | |
| reproducibility | 可复现性 | |

## Trading, costs and P&L

| English | 中文 | Note |
|---|---|---|
| signal / rule | 信号 / 规则 | |
| edge | 优势（超额收益） | "edge per trade" = 每笔交易的优势 |
| gross / net | 毛收益（扣成本前）/ 净收益（扣成本后） | |
| desk cost* | 交易台成本 | the desk's realised all-in execution cost |
| stress cost | 压力成本（一个最小价位加 2.50 美元） | |
| round trip | 一次往返交易 | |
| one tick | 一个最小变动价位（一跳） | |
| order | 订单 | "USD 3k DV01 per order" = 每笔订单 3 千美元 DV01 |
| fill / passive / aggressive | 成交 / 被动挂单 / 主动吃单 | |
| slippage | 滑点 | |
| long / short / flat | 做多 / 做空 / 空仓（不交易） | |
| fade | 反向交易（逆势） | "fade the move" = 逆着该方向交易 |
| follow / ride (a move) | 顺势交易 | |
| position | 头寸 | |
| hold (period) | 持有（期） | |
| sleeve | 子策略 | |
| book | 策略组合 | |
| netting | 轧差 | |
| breadth | 广度（信号数量） | |
| P&L | 盈亏 | |
| drawdown | 回撤 | |
| quote replay | 报价回放 | |
| spread (bid-ask) | 买卖价差 | |

## Treasury and rates markets

| English | 中文 | Note |
|---|---|---|
| Treasury futures | 美国国债期货 | |
| 10-year Treasury future (ZN) | 10 年期美国国债期货（ZN） | |
| Ultra bond (UB) / long bond (ZB) | 超长期国债期货（UB）/ 长期国债期货（ZB） | |
| 5-year (ZF), 2-year (ZT) | 5 年期（ZF）、2 年期（ZT） | |
| basis points of yield* | 收益率基点（bp） | |
| price basis points | 价格基点 | always say which |
| DV01* | DV01（基点价值） | |
| duration | 久期 | |
| yield curve | 收益率曲线 | |
| steepener / flattener | 陡峭化交易 / 平坦化交易 | |
| butterfly (fly) | 蝶式组合 | |
| 2s10s | 2s10s（2 年与 10 年期利差） | |
| cheapest-to-deliver* | 最便宜可交割券（CTD） | CFFEX usage |
| conversion factor | 转换因子 | |
| first notice day | 首次通知日 | |
| last trading day | 最后交易日 | |
| delivery | 交割 | |
| roll | 移仓 | |
| front contract / second contract | 近月合约 / 次近月合约 | |
| settlement (price) | 结算（价） | "the 15:00 settlement" = 15:00 结算 |
| session (CME) | 交易时段 | |
| Globex reopen | Globex 夜盘开盘（18:00） | |
| fed funds futures | 联邦基金期货 | |
| SOFR futures | SOFR 期货 | |
| effective fed funds rate | 有效联邦基金利率 | |
| risk premium / term premium | 风险溢价 / 期限溢价 | |
| zero lower bound | 零利率下限 | |
| FOMC | 联邦公开市场委员会（FOMC） | |
| statement / press conference / minutes | 政策声明 / 新闻发布会 / 会议纪要 | |
| rate hike / cut | 加息 / 降息 | |
| quarterly refunding | 季度再融资（quarterly refunding） | |
| borrowing estimates | 借款预估 | |
| auction / reopening / tail | 拍卖 / 增发 / 拍卖尾差 | |
| primary dealer | 一级交易商 | |
| month end | 月末 | |
| index extension | 指数久期延长 | |
| rebalancing | 再平衡 | |
| order flow / order-flow imbalance | 订单流 / 订单流不平衡 | |
| signed volume / aggressor | 带方向成交量 / 主动方 | |
| strip-wide | 全合约链同步的 | |
| lead-lag | 领先-滞后 | |
| liquidity / market depth | 流动性 / 市场深度 | |
| macro release (08:30) | 宏观数据发布（08:30） | |
| payrolls / CPI | 非农就业 / CPI | |
| basis trade | 基差交易 | |

## Site labels

| English | 中文 |
|---|---|
| At a glance | 概览 |
| What drives it / Long / Short / Verdict | 驱动因素 / 做多 / 做空 / 结论 |
| Findings | 研究发现 |
| Papers / Portfolio / Data / Research / Team / Updates | 论文 / 组合 / 数据 / 研究 / 团队 / 更新 |
| Read the PDF | 阅读 PDF |
| Studies and data trail | 研究与数据记录 |
