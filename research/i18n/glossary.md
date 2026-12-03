# UST Alpha Lab 英汉术语表（定稿，2026-12-02）

由 Claude（`glossary_claude.md`）与 Codex（下表正文，附来源）各自独立起草后合并。中文版是**简明通俗版**
（见 `STYLE.md`）：术语第一次出现时可用半句话解释，之后统一使用本表译法。

## 两稿分歧的定稿

| English | 定稿 | Claude 初稿 | Codex 初稿 | 理由 |
|---|---|---|---|---|
| holdout | 留出样本（首现解释：研究期间谁都没看过、最后只检验一次的数据） | 留出样本（期） | 留出期 | 读者更容易理解“样本” |
| kill criteria | 淘汰标准 | 否决标准 | 淘汰判据 | 取 Codex 的“淘汰”，“标准”比“判据”通俗 |
| round trip | 一轮开平仓 | 一次往返交易 | 一轮开平仓 | 交易员的说法 |
| forward test | 前向测试 | 前瞻检验 | 前向测试 | 有中文用例（Codex 附来源） |
| auction | 招标（国债招标） | 拍卖 | 招标 | 中国国债发行的通行说法 |
| strip-wide | 跨期限（五个期限的合约同时） | 全合约链同步的 | 跨期限 | 更短更准 |
| verdict | 判定 | 结论 | 判定 | 与“结论”一节区分 |
| validated / watch / rejected | 已验证 / 观察 / 否决 | 同左 | 通过验证 / 观察 / 否决 | 徽章用两三个字 |
| bar | K 线 | K 线 | 成交 K 线 / 时间柱 | 通俗 |
| basis points of yield / price basis points | 收益率基点 / 价格基点 | 同左 | 同左；表中也用 bp（收益率口径） | 一致 |
| desk cost | 交易台成本 | 同左 | 交易台成本 | 一致 |
| stress cost | 压力成本（一个最小变动价位加 2.50 美元） | 压力成本 | 压力情景成本 | 更短 |
| Globex reopen (18:00) | 夜盘开盘 | 夜盘开盘 | 复市 | 国内交易员熟悉 |
| dates | 2026 年 12 月 | 同左 | 2026 年十二月 | 数字月份是通行写法 |
| USD amounts in prose | 600 美元；每笔订单 3 千美元 DV01 | 同左 | USD 600 | 正文用中文更易读，表格可写 USD |
| deflated Sharpe ratio | 折减夏普比率（首现附英文） | 同左 | 见下表 | 简明版一般不出现 |

---

# Codex 术语表正文（附来源）

## 研究流程与站内标签

| English | 中文 | Alternatives considered | Why this choice | Established Chinese usage (source) |
|---|---|---|---|---|
| working paper | 工作论文 | 研究报告、讨论稿 | 适用于可公开引用、仍可修订的研究论文系列。 | [中国人民银行工作论文][pbc] |
| research protocol / backtesting protocol | 研究规程／回测规程 | 工作流程、回测协议 | 覆盖事先确定的假设、数据、检验和判定方式。 | [中科院期刊的研究计划用语][prereg]、[回测规程原文][arnott] |
| pre-registration / pre-registered | 预注册／已预注册的 | 预登记、事先注册 | 对应分析或计算前登记假设、设计和判据的研究制度。 | [《心理科学进展》][prereg] |
| hypothesis / primary hypothesis | 研究假设／主要研究假设 | 假说、主假设 | H1、H2 等是拟检验的研究命题，加上「研究」可与统计原假设区分。 | [《心理科学进展》][prereg] |
| development window | 开发期 | 建模期、训练期 | 这一时段用于策略设计及变体选择，规则可以完全没有训练环节。 | [留出法与训练用途][split]、[站内流程][lab-eom] |
| validation window | 验证期 | 确认窗口、校验期 | 检查预注册规则及效应方向和大小，位于最终留出检验之前。 | [Google 验证集][google]、[站内流程][lab-eom] |
| holdout / holdout window | 留出期 | 留出窗口、测试期、保留样本期 | 表示从研究数据中剔除且在设计冻结后才解封的时间段。数据集合写「留出样本」。 | [留出法][split]、[站内流程][lab-eom] |
| study extract / holdout exclusion | 研究数据子集／剔除留出期数据 | 研究提取件、隐藏留出期 | 指交给研究员的数据副本，剔除意味着数据实际隔离。 | [数据集划分术语][google]、[站内流程][lab-eom] |
| design freeze / frozen rule | 设计冻结／已冻结的规则 | 方案锁定、固定规则 | 冻结时点之后，既定规则方可进入留出期检验。 | [预注册研究计划][prereg]、[站内流程][lab-eom] |
| in-sample / out-of-sample | 样本内／样本外 | 训练内／训练外、外样本 | 表明观察值相对于拟合或设计样本的位置。站内验证期和留出期各有独立用途。 | [《证券投资学》][investor]、[北大汇丰量化金融研究][pku-forecast] |
| backtest / replay | 回测／回放 | 历史测试、重演 | 回测用历史数据评估交易规则，回放按时序重现报价或成交。 | [《证券投资学》][investor]、[DolphinDB 行情回放][replay] |
| forward test | 前向测试 | 前推检验、实盘测试 | 用方案冻结后继续到来的数据检验，范围涵盖模拟跟踪。 | [MQL5 中文前向测试用例][forward-cn]、[站内后续安排][lab-findings] |
| independent replication / implementation | 独立复现／独立实现 | 重复实验、独立复制 | 区分核对结果的研究活动与各研究者编写的实现。 | [中国社科大应用经济学院][ucass]、[站内流程][lab-findings] |
| reproducibility | 可复现性 | 可重复性 | 已公开的流程、代码及相应数据可重现报告中的计算结果。 | [北大机构知识库][pku-repro] |
| blinded replication | 盲态复现 | 盲测、双盲复现 | 保留复现时研究者对原结果的盲态，具体隔离范围由论文说明。 | [复现用语][ucass]、[站内说明][lab-findings] |
| peer review / referee report | 同行评审／审稿意见 | 同行审查、评审报告 | 分别指同行审阅过程及其书面意见。 | [《图书情报工作》][peer]、[《心理学报》审稿实例][review] |
| amendment / protocol deviation | 方案修订／偏离既定方案 | 补充条款、偏差 | 前者是有记录的正式调整，后者是实际执行与原设计的差异。 | [预注册研究计划][prereg]、[站内设计][lab-gk] |
| secondary family / variant / test grid | 次级检验族／规则变体／检验网格 | 附属模型、备选规则、参数矩阵 | 检验族定义多重比较的范围。网格的一格是一组规则设定。 | [北大多重比较讲义][holm]、[站内设计][lab-auc] |
| trial / trials log | 试验／试验日志 | 尝试、试跑记录 | 日志记录试过的设定和结果，包括失败项。 | [中文教材的回测试验][dsr-cn]、[站内研究规程][lab-rules] |
| kill criteria / gate | 淘汰判据／准入门槛 | 终止规则、通关条件 | 判据触发否决等预设结论。准入门槛决定能否继续检验。 | [预注册研究计划][prereg]、[站内判据][lab-eom] |
| verdict | 判定 | 裁决、评级 | 表示研究程序得出的状态，用于表头和摘要。 | 站内标签，[判定规则][lab-eom] |
| validated | 通过验证 | 已证实、获验证 | 表示达到了预先约定的门槛，语气与研究证据相称。 | 站内标签，[判定规则][lab-eom] |
| watch | 观察 | 观望、待验证、列入观察名单 | 简洁状态名，正文写「列为观察」。 | 站内标签，[判定规则][lab-eom] |
| rejected | 否决 | 拒绝、未通过、无效 | 用于研究信号或规则的判定。统计语境仍称「拒绝原假设」。 | [统计检验用语][ustc]、[站内判据][lab-eom] |
| desk cost / realized all-in execution cost | 交易台成本／实际总执行成本 | 柜台成本、真实执行费、实盘手续费 | 站内基准是决策规模下实际发生的全口径执行成本。 | [交易成本构成][investor]、[站内成本口径][lab-eom] |
| stress cost / one-tick stress | 压力情景成本／一个最小变动价位的压力情景 | 应激成本、一跳压力 | 指压力测试所假设的成本，按各论文写明档位及费用。 | [期货报价档位][cme-zn]、[站内压力情景][lab-ofi] |
| research cost / one-tick cost | 研究成本假设／一个最小变动价位的成本 | 回测费用、一个点的成本 | 还原预注册的执行成本口径。「一个点」易与合约价格点数混淆。 | [期货报价档位][cme-zn]、[站内成本口径][lab-eom] |

## 收益计量与统计检验

| English | 中文 | Alternatives considered | Why this choice | Established Chinese usage (source) |
|---|---|---|---|---|
| gross return / gross P&L | 毛收益／毛损益 | 总回报、税前收益 | 站内口径为扣除执行成本前的收益或损益。 | [交易成本课本术语][investor]、[口径实例][lab-eom] |
| net return / net P&L | 净收益／净损益 | 实际收益、税后收益 | 站内口径为扣除该项研究所采用的执行成本后所得结果。 | [交易成本课本术语][investor]、[口径实例][lab-eom] |
| excess return | 超额收益 | 额外收益、超额回报 | 含义由各文给定的基准决定。ZQ-1 按入场期货隐含利率与合约月实现利率之差定义。 | [《金融研究》][options-info]、[站内 ZQ-1][lab-zq] |
| P&L / PnL | 损益 | 盈亏、利润 | 用于可正可负的交易结果。原有 P&L 或 PnL 记法照录。 | [期货业统计指标][csrc-fut] |
| mean / median | 均值／中位数 | 平均数／中值 | 分别用于算术平均和第 50 百分位数，符合数据表用语。 | [国家统计局统计术语][stats-median] |
| standard deviation / volatility | 标准差／波动率 | 标准偏差／波幅 | 前者是统计量，后者是价格或收益变动幅度的风险度量。 | [DolphinDB 期货波动率研究][replay]、[MATLAB 标准化][zscore] |
| pairwise correlation | 两两相关系数 | 成对相关、配对相关度 | 指逐对信号盈亏序列的相关系数。 | [北大金融时间序列讲义][pku-multi-ts]、[站内组合公式][lab-findings] |
| point estimate / confidence interval | 点估计／置信区间 | 单点估算／可信区间 | 保持频率学派的估计术语，置信区间按原文报告。 | [中国科大概率统计][ustc] |
| t-statistic / t-test | t 统计量／t 检验 | t 值、t 测试 | 表格可用原符号 t，首次叙述给出统计量全称。 | [中文金融论文 t 统计量用例][nw] |
| Newey-West t / NW t | Newey-West t 统计量 | 纽威–韦斯特 t、NW t 值 | 保留文献中的姓氏拼写，中文补足统计量类别。 | [中文金融论文 Newey-West-t 用例][nw] |
| heteroskedasticity and autocorrelation consistent (HAC) | 异方差与自相关一致的（HAC） | 异方差自相关稳健的 | 描述协方差估计方法。短句可写「HAC 稳健标准误」。 | [厦大王亚南经济研究院][hac] |
| standard error / long-run variance | 标准误／长期方差 | 标准误差／长程方差 | Newey-West 的长期方差进入均值标准误的计算。 | [厦大王亚南经济研究院][hac]、[站内公式][lab-eom] |
| lag / sample autocovariance | 滞后阶数／样本自协方差 | 延迟量／样本序列协方差 | 公式中的 L 是截断滞后阶数，样本自协方差对应各阶估计量。 | [北大样本自协方差讲义][acov] |
| statistical significance / significance level | 统计显著性／显著性水平 | 统计意义／显著门槛 | 区分显著性结论与事先约定的检验水平。 | [北大多重比较讲义][holm] |
| statistical power | 检验功效 | 检验效能、统计功效 | 表示在设定备择条件下拒绝原假设的概率。 | [中国科大功效函数][ustc] |
| Sharpe ratio / annual Sharpe | 夏普比率／年化夏普比率 | 夏普率、夏普指数、年度夏普值 | 使用投资绩效报告的常用译法，annual 在此表示年化口径。 | [清华五道口绩效研究][sharpe] |
| deflated Sharpe ratio | 平减夏普比率 | 收缩夏普率、折减夏普比率、经校正的夏普比率 | 采用已有中文教材译名。指标以概率刻画多次试验和非正态性校正后的证据。 | [《因子投资：方法与实践》用例][dsr-cn]、[Bailey 与 López de Prado 原文][dsr-en] |
| hit rate / hit | 胜率 | 命中率、盈利比例 | 此处计数单位是交易或事件，指标为净收益为正的比例。 | [中国期货业协会绩效指标][win] |
| multiple testing / family of tests | 多重检验／检验族 | 重复检验、多次检验 | 按预先定义的一族假设控制整族错误。 | [北大多重比较讲义][holm] |
| Holm correction / Holm adjustment | Holm 校正 | 霍尔姆修正、Holm–Bonferroni 校正 | 保留作者姓氏，指逐步向下的多重比较校正。 | [北大多重比较讲义][holm] |
| selection bias / data snooping | 选择偏差／数据窥探 | 筛选偏误、数据挖掘偏差 | 分别指按结果筛选带来的偏差和反复利用同一批数据搜寻规律。 | [《证券投资学》的回测偏差][investor]、[回测规程原文][arnott] |
| overfitting | 过拟合 | 过度拟合、过度训练 | 同样适用于在开发期反复挑选规则而获取的偶然拟合。 | [Google 过拟合][google-overfit]、[中文因子投资教材][dsr-cn] |
| look-ahead bias / causal construction | 前视偏差／仅用当时可得信息构造 | 未来函数、前瞻偏误／因果构造 | 易于说明时间对齐要求，因果构造在站内语境指输入仅来自当时及此前。 | [《证券投资学》][investor]、[站内规则][lab-rules] |
| placebo / placebo test | 安慰剂检验 | 伪处理检验、虚拟对照检验 | 在替代日期、时段或随机化处理下复用原交易逻辑。 | [《财经研究》][placebo] |
| matched control day | 匹配对照日 | 对照交易日、基准日 | 与事件日按星期等特征匹配后作比较。 | [《财经研究》对照组术语][placebo]、[站内匹配方法][lab-auc] |
| robustness / robustness checks | 稳健性／稳健性检验 | 鲁棒性／稳健测试 | 采用实证财经论文的章节名称和方法用语。 | [《财经研究》][robust] |
| subsample / pooled sample | 子样本／合并样本 | 分段样本、样本子集／混合样本 | 子样本按时间、品种或市场状态划分，合并样本则将多个窗口或组的数据汇总。 | [《财经研究》子样本检验][subsample] |
| winsorization / winsorized mean | 缩尾处理／缩尾均值 | 温莎化、截尾均值 | 将极端值压至分位点，样本量维持原值。 | [《财经研究》][robust] |
| leave-one-out t / single-event concentration | 逐一剔除后的 t 统计量／对单一事件的集中依赖 | 留一法 t、删一法统计量／单事件集中度 | 每次剔除一场会议后重算统计量，以检查整体结论是否依赖一场会议。 | [清华大学出版社「留一法」][loo]、[站内会议检验][lab-fomc] |
| ordinary least squares (OLS) / slope coefficient | 普通最小二乘法（OLS）／斜率系数 | 最小平方估计、最小二乘回归／回归斜率 | 方法名称明确采用普通最小二乘，斜率系数表示解释变量变化对应的边际变化。 | [厦大计量经济学说明][hac]、[站内预测模型][lab-zq] |
| rolling window / trailing lookback | 滚动窗口／回看期 | 滑动窗口、历史回溯窗口 | 指计算所用窗口或窗口长度。前视约束决定最后可用的观测。 | [华泰期货时间窗口][rolling]、[DolphinDB 窗口计算][window] |
| z-score / standardization | z 分数／标准化 | z 值、标准分数／归一化 | 原文符号照录。站内有些分数仅除以历史尺度量，具体计算按公式。 | [MATLAB 中文 zscore][zscore]、[站内订单流公式][lab-ofi] |
| percentile / tercile | 百分位数／三分位组 | 百分位点／三等分组 | 用「组」描述低、中、高三组波动率样本。 | [中文财经论文分位数用例][pku-quantile]、[站内波动率分组][lab-gk] |
| Rank IC | 秩相关信息系数（Rank IC） | 排名 IC、秩 IC | 指用秩相关衡量预测信号和未来收益的关系，保留统计标记。 | [DolphinDB 秩相关信息系数][rank] |
| forecast error / fitted value | 预测误差／拟合值 | 预报误差、拟合结果 | 区分预测与实现值之差以及模型给出的条件估计值。 | [北大汇丰量化金融研究][pku-forecast]、[站内 ZQ-1][lab-zq] |
| overlapping trades / non-overlapping windows | 重叠交易／互不重叠的窗口 | 交叠交易、无重合时间段 | 时段重叠会影响序列依赖与方差估计。 | [长期方差术语][hac]、[站内重叠交易处理][lab-zq] |

## 美国国债、合约与短端利率

| English | 中文 | Alternatives considered | Why this choice | Established Chinese usage (source) |
|---|---|---|---|---|
| U.S. Treasuries / Treasury securities | 美国国债 | 美债、美国公债 | 首次用全称，语境明确后可简写「国债」。 | [芝商所美债期货基础][cme-basics] |
| cash Treasuries / cash bonds | 美国国债现券／债券现券 | 实物国债、现金国债 | 中国债券交易使用「现券」描述和期货相对的现货债券。 | [中证监统计指标][csrc-fut]、[国债期货基差实例][basis] |
| Treasury futures | 美国国债期货 | 美债期货、美国公债期货 | 与芝商所简体中文产品名称相符。 | [芝商所 ZN 合约规格][cme-zn] |
| Treasury note / Treasury bond / Treasury bill | 美国中期国债／美国长期国债／美国国库券 | 中票／长债／短债 | 保留美国财政部的期限品类区分。特指期货时加「期货」。 | [芝商所美债基础][cme-basics]、[美国财政部品类表][treas-securities] |
| nominal fixed-coupon / coupon Treasury | 名义固定票息／付息美国国债 | 固息名义债／息票国债 | nominal 说明通胀口径。coupon 用于有票息的国债及其发行。 | [芝商所交割说明][cme-delivery]、[美国财政部品类表][treas-securities] |
| floating-rate note (FRN) | 浮息国债（FRN） | 浮动利率票据、浮动息票债 | 在美国财政部发行语境可写「浮动利率国债」。 | [中金海外债券市场研究][cicc]、[美国财政部品类表][treas-securities] |
| contract root / product code | 合约品种代码 | 合约根、根符号 | 品种代码对应产品根，如 ZN。到期合约代码如 ZNU5 含月份和年份。 | [芝商所 ZN 产品代码][cme-zn] |
| listed month / contract month / delivery month | 挂牌月份／合约月份／交割月份 | 上市月／到期月／履约月 | 分别指挂牌的月份序列、合约对应月份和交割月份。 | [芝商所合约规格][cme-zn]、[芝商所展期指南][cme-roll] |
| front contract / front month | 近月合约／近月 | 当月合约、主力合约 | 按该研究的到期先后选择。主力合约按流动性口径选取。 | [芝商所展期与日历价差][cme-delivery] |
| second contract / next contract / deferred contract | 次近月合约／下一到期合约／远月合约 | 第二合约／下一合约／延后合约 | 逐一表达合约在到期序列中的位置。 | [芝商所展期指南][cme-roll]、[芝商所跨期价差][cme-cal] |
| most traded contract / front-contract selection | 成交量最大的合约／近月选约 | 主力合约、成交最活跃的合约／选券 | 精确给出成交量准则，保留论文指定的取样时间。 | [芝商所行情字段][cme-data]、[站内选约方法][lab-eom] |
| roll / contract switch | 换月／切换合约 | 展期、移仓换月、滚动 | 数据选约写「换月」，实际持仓迁移可写「移仓换月」或「展期」。 | [芝商所展期指南][cme-roll] |
| expiry / last trading day | 到期日／最后交易日 | 失效日／交易截止日 | 分别保留各合约的到期和停止交易日期。 | [芝商所 ZN 合约规格][cme-zn] |
| first notice day (FND) / first-notice month | 首次通知日（FND）／首次通知日所在月份 | 第一通知日、首个交割通知日／交割月 | FND 是交割通知的首日，可能早于交割月。 | [芝商所首个通知日定义][cme-fnd]、[直达国际首次通知日用例][fnd] |
| physical delivery / deliverable basket | 实物交割／可交割券篮子 | 实货交割、交券清单 | 强调用合格现券履行期货合约。 | [芝商所交割说明][cme-delivery]、[中金所教学资料][cffex] |
| cheapest-to-deliver (CTD) | 最便宜可交割券（CTD） | 最廉交割债券、最低交割价证券 | 采用国内期货与监管文件惯用全称，指空头交割经济成本最低的合资格债券。 | [证监会统计指标][csrc-basis]、[中金所教学资料][cffex] |
| conversion factor | 转换因子 | 折算系数、交割换算因子 | 采用交易所对可交割债券用于计算交割货款的术语。 | [中金所教学资料][cffex] |
| tenor / remaining maturity | 期限／剩余期限 | 年期／剩余年期 | 招标按发行期限分组，交割资格通常按剩余到期期限界定。 | [芝商所 ZN 合约规格][cme-zn] |
| duration / modified duration | 久期／修正久期 | 存续期／调整久期 | 内地固收实务常用「久期」。利率敏感度口径需要时注明「修正」。 | [芝商所「久期」产品用语][cme-zncn]、[芝商所敏感度定义][cme-risk] |
| DV01 / DV01 unit | DV01／DV01 单位 | 美元基点价值、每基点美元价值 | 保留标识。解释时指收益率变化 1 bp 对应的美元价值变动。 | [芝商所 DV01 定义][cme-risk] |
| DV01-neutral / duration-weighted / equal-DV01 basket | DV01 中性／按久期加权／等 DV01 篮子 | 利率风险中性／久期权重／等名义金额篮子 | 三种口径分别描述净敏感度、权重计算和各成分的基点风险配置。 | [芝商所国债对冲][cme-hedge]、[站内组合构造][lab-crv] |
| basis points of yield / yield-equivalent bp | 收益率基点／折合收益率基点 | 收益基点、利率点 | 用于收益率变化或按久期折算的交易收益。论文的盈亏方向按原公式。 | [芝商所基点定义][cme-risk]、[站内折算公式][lab-eom] |
| price basis points / price bps | 价格基点 | 价格点数、价格变动基点 | 站内定义为相对价格变动乘以 10⁴。源文有 bps 时可写「bps（价格口径）」。 | 站内计量，[计算公式][lab-eom]、[收益率基点用例][cme-risk] |
| basis points of rate | 利率基点 | 利率点、收益率基点 | 用于 ZQ 或 SOFR 对应的利率口径，如期货隐含利率减实现利率。 | [芝商所 SOFR 合约规格][cme-sr3]、[站内 ZQ-1 定义][lab-zq] |
| tick / tick size | 最小变动价位 | 最小价格变动、跳动点、最小报价单位 | 成本的 one tick 是一个最小变动价位。行情中的 tick data 另译「逐笔数据」。 | [芝商所 ZN 最小价格波幅][cme-zn] |
| yield curve / term structure | 收益率曲线／期限结构 | 殖利率曲线／利率年期结构 | 曲线是可观察的期限—收益率关系，期限结构用于更广义的模型和叙述。 | [人民银行工作论文][pbc]、[芝商所曲线交易][cme-curve] |
| short end / long end / belly / wings | 短端／长端／中段／两翼 | 短期端／远端／腹部／翼端 | 按期限表达相对位置。蝶式的中段和两翼对应三条交易腿。 | [芝商所曲线交易][cme-curve]、[投资者教育国债期货蝶式][fly] |
| curve spread / 2s10s | 曲线价差／2s10s（2 年与 10 年期限组合） | 曲线利差、期限利差 | 交易收益可按期货腿价差计算。收益率口径的符号顺序用各文的定义。 | [芝商所曲线价差][cme-curve]、[站内曲线公式][lab-crv] |
| curve steepener / steepening | 曲线趋陡交易／曲线趋陡 | 陡峭化交易、曲线变陡 | 策略名称对应期限利差走阔的方向。 | [芝商所曲线交易][cme-curve]、[中国银行收益率曲线研究][boc] |
| curve flattener / flattening | 曲线趋平交易／曲线趋平 | 平坦化交易、曲线变平 | 策略名称对应期限利差收窄的方向。 | [芝商所收益率曲线研究][cme-flat]、[中国银行收益率曲线研究][boc] |
| butterfly / fly / convexity trade | 蝶式价差／蝶式交易／凸性交易 | 蝴蝶组合、蝶形利差 | 三期限曲线交易，将中间期限与两端进行比较。 | [投资者教育国债期货蝶式][fly]、[华泰期货策略研究][ht-fly] |
| cash-futures basis / basis trade | 期现基差／基差交易 | 期现利差、价差套利 | 国债期货基差须按转换因子口径计算。 | [证监会统计指标][csrc-basis]、[国债期货期现基差实例][basis] |
| relative value (RV) | 相对价值（RV） | 关联估值、相对估价 | 指利用相关合约或期限间相对定价的交易。 | [《固定收益证券相对价值分析》][fixed-rv]、[站内曲线研究][lab-crv] |
| calendar spread / futures strip | 跨期价差／期货合约序列 | 日历价差／期货条带 | 价差用于同品种不同交割月的两腿交易。strip 强调一组合约，可依语境指相邻交割月或多个国债期限。 | [芝商所日历价差][cme-cal]、[站内跨期限定义][lab-ofi] |
| risk premium / term premium | 风险溢价／期限溢价 | 风险补偿／期限补偿 | 期限溢价特指持有较长期限利率风险所要求的补偿。 | [国际清算银行年报][bis]、[人民银行工作论文][pbc] |
| fed funds futures / 30-day fed funds futures | 联邦基金期货／30 天联邦基金期货 | 美联储基金期货、联邦基金利率合约 | 遵循芝商所产品名。ZQ 保持原样。 | [芝商所 SOFR 与联邦基金合约比较][cme-sofr-trade] |
| effective federal funds rate (EFFR) | 有效联邦基金利率（EFFR） | 实际联邦基金利率、有效联邦资金利率 | 指实际隔夜交易所形成的有效利率序列。 | [芝商所简体中文 SOFR 产品页][cme-sofr] |
| secured overnight financing rate (SOFR) / SOFR futures | 有担保隔夜融资利率（SOFR）／SOFR 期货 | 有抵押隔夜融资利率／隔夜融资利率期货 | 采用芝商所简体中文页面主标题。原有 SOFR、SR1、SR3 按原文保留。 | [芝商所简体中文产品页][cme-sofr]、[3 个月合约规格][cme-sr3] |
| short-term interest rates (STIR) | 短期利率（STIR） | 短端利率、短息 | 「短期利率」适用于跨市场品种类别。 | [芝商所利率产品概览][cme-rates] |
| futures-implied rate / realized rate | 期货隐含利率／实现利率 | 期货预期利率／实际利率 | 前者由合约报价推算，后者为事后实现的参考利率。 | [芝商所 FedWatch 指南][fedwatch]、[站内结算定义][lab-zq] |
| final settlement / daily settlement / cash settlement | 最终结算／每日结算／现金结算 | 到期清算／日结／现金交割 | 区分合约最终定值、日常盯市口径与用现金履约的方式。 | [芝商所合约规格][cme-zn]、[站内联邦基金结算][lab-zq] |

## 招标、政策公告与月末资金流

| English | 中文 | Alternatives considered | Why this choice | Established Chinese usage (source) |
|---|---|---|---|---|
| Treasury auction / coupon auction | 国债招标／付息国债招标 | 国债拍卖、标售／附息券招标 | 中国财政部发行规则采用「招标」，美债语境同样适用。 | [财政部国债招标规则][mof]、[美国财政部招标安排][treas-auction] |
| Treasury supply / supply announcement | 美国国债供给／发行安排公告 | 美债供应、供债公告 | 涵盖计划发行的品种、期限及规模。 | [交易商协会季度再融资文章][naf-dealer]、[美国财政部季度再融资][refund-en] |
| primary dealer | 一级交易商 | 主要经销商、首级交易商 | 美债市场的正式参与者称谓。 | [《金融市场研究》一级交易商研究][naf-dealer] |
| auction price pressure | 国债招标价格压力 | 拍卖压价、标售价格冲击 | 包括招标前后的收益率变动，可有阶段性的方向反转。 | 构词及原义，[国债招标规则][mof]、[纽约联储原研究][auc-en] |
| when-issued (WI) yield / when-issued trading | 发行前交易收益率（WI）／发行前交易 | 预发行收益率、发行前市场收益率 | 以发行前市场实际报价为基准，可用于计算招标尾差。 | [财联社发行前交易用例][wi]、[纽约联储原研究][auc-en] |
| auction tail | 招标尾差 | 拍卖尾差、标售尾差、尾部利差 | 指最高中标收益率减招标截止时发行前市场买方报价对应的收益率。简称「尾差」。 | [美债市场尾差用例][tail]、[纽约联储尾差定义][tail-en] |
| auction concession | 招标前让利 | 招标折让、拍卖让步 | 指为消化新供给在招标前形成的价格折让或收益率抬升。 | [发行定价术语][mof]、[纽约联储原研究][auc-en] |
| bid-to-cover ratio | 投标倍数 | 认购倍数、投标覆盖率 | 对应投标额相对于中标额的倍数，金额口径按发行方说明。 | [美债市场用例][tail]、[美国财政部术语表][treas-gloss] |
| stop-out yield / high yield at auction | 最高中标收益率 | 截止收益率、中标利率 | 对应竞争性投标仍可获配的收益率上限。 | [财政部最高中标利率][mof]、[美国财政部术语表][treas-gloss] |
| competitive close | 竞争性投标截止时点 | 竞价关盘、招标结束 | 用于区别竞争性和非竞争性投标的截止时间。 | [财政部竞争性投标][mof]、[TreasuryDirect 招标时间][treas-auction] |
| allotment / dealer share | 获配量／一级交易商获配占比 | 配售量／交易商份额 | 指发行分配结果，后者以一级交易商获配份额衡量。 | [一级交易商用语][naf-dealer]、[美国财政部分配术语][treas-gloss] |
| reopening / new issue | 续发行／新发行 | 重开招标、增发／首发 | 续发行沿用已有债券品种和识别代码。 | [财政部国债招标规则][mof]、[TreasuryDirect 续发安排][treas-reopen] |
| quarterly refunding / refunding statement | 季度再融资／季度再融资声明 | 季度债务续作、季度再筹资公告 | 采用中文机构用语，特指美国财政部定期公布的融资安排。 | [交易商协会季度再融资文章][naf-dealer]、[美国财政部制度说明][refund-en] |
| quarterly refunding borrowing estimates | 季度再融资前的借款规模预估 | 季度再融资声明、融资目标 | REF-1 的事件是借款估算的发布，通常早于正式再融资声明。简称语境可写「再融资公告前」。 | [交易商协会季度再融资用语][naf-dealer]、[站内事件定义][lab-ref] |
| offering size / issuance size | 发行规模 | 发售量、供给规模 | 指拟向市场发行的金额，按各文口径与实际获配量区分。 | [财政部国债招标规则][mof]、[纽约联储原研究][auc-en] |
| debt ceiling | 债务上限 | 举债天花板、政府债务限额 | 特指美国联邦政府法定债务上限。 | [中国银行研究院][debt] |
| FOMC / scheduled FOMC meeting | 联邦公开市场委员会（FOMC）／例行 FOMC 会议 | 联邦公开市场会议／预定议息会议 | 保留 FOMC。强调已排定的例行会议。 | [芝商所 FOMC 释义][fomc-cme] |
| FOMC statement / minutes | FOMC 声明／FOMC 会议纪要 | 议息声明／会议记录 | 区分决议当天发布的声明和随后披露的纪要。 | [芝商所 FOMC 释义][fomc-cme] |
| press conference / press-conference regime | 新闻发布会／新闻发布会阶段 | 记者会、新闻发布会机制 | findings 的 H2 指会议的发布会阶段。建模确指市场状态时可用「状态」。 | [美联储发布会目录][fed-press]、[中文 FOMC 用例][press-cn]、[站内 H2][lab-fomc] |
| monetary-policy surprise / repricing | 货币政策意外／重新定价 | 非预期政策冲击／再定价 | 意外是相对市场预期的变化，重新定价指市场随后调整。 | [《云南财经大学学报》][surprise]、[芝商所 FedWatch][fedwatch] |
| policy path / rate hike / rate cut | 政策利率路径／加息／降息 | 政策路线、升息、减息 | 用于描述利率随未来会议推进的轨迹及调整。 | [芝商所政策路径研究][macro-cme]、[易方达 FedWatch 用例][efunds] |
| zero lower bound (ZLB) | 零利率下限（ZLB） | 零下限、利率零界 | 与国内货币政策论文的术语一致。 | [《财经研究》][zlb] |
| macroeconomic announcement / macro release | 宏观经济数据发布 | 宏观新闻、宏观公告 | GK-112 研究的是排定时间公布的经济数据。涉及央行决议时用「货币政策公告」。 | [芝商所宏观数据研究][macro-cme]、[站内事件定义][lab-gk] |
| Employment Situation / nonfarm payrolls (NFP) | 就业形势报告／非农就业数据（NFP） | 就业状况报告、非农人数 | 会议窗中 payrolls 指数据发布。模型变量按定义可写「非农就业人数」或「非农就业增长」。 | [芝商所非农用例][macro-cme]、[美国劳工统计局报告][bls] |
| CPI / PPI | 居民消费价格指数（CPI）／生产者价格指数（PPI） | 消费者物价指数／生产者物价指数 | 美国 PPI 涵盖行业广于中国工业生产者出厂价格指数。 | [国家统计局 CPI、PPI 释义][cpi-ppi]、[美国劳工统计局 PPI][bls-ppi] |
| Employment Cost Index / import and export prices | 就业成本指数／进出口价格 | 劳工成本指数／进出口物价 | 正式指标名可加「指数」。保留原文所列数据发布类型。 | [Trading Economics 中文指标][eci-cn]、[美国劳工统计局指标][bls] |
| data vintage / latest vintage | 数据版本／最新修订版 | 数据年份、最新数据 | 区分观察所属月份和下载时可见的修订版本。 | [中文数据版本用例][vintage-cn]、[圣路易斯联储 ALFRED][alfred] |
| month-end effect / quarter end | 月末效应／季末 | 月底效应／季度末 | 保留日历边界的范围。月末效应可由资金流或交易时点形成。 | [华泰证券美债月末研究][ht-eom]、[《金融市场研究》日历效应][calendar] |
| fixed-income index / benchmarked bond investor | 固定收益指数／以指数为业绩基准的债券投资者 | 固收指数／指数投资人 | benchmarked 涵盖以指数考核的主动和被动投资者。 | [标普固定收益指数方法][sp-index]、[基金招募说明书][icbc] |
| index rebalancing | 指数再平衡 | 指数调仓、指数重新调整 | 可包括成分券与权重变化。「基金调仓」用于投资者的后续交易。 | [基金招募说明书][icbc]、[中信证券月末用例][citics-eom] |
| month-end index extension / duration extension | 月末指数久期延长／久期延长 | 月底延展、拉长久期 | extension 指再平衡使指数久期上升，或管理人提高组合久期。 | [中信证券月末指数再平衡][citics-eom]、[华泰证券月末久期研究][ht-eom] |
| month-end duration bid / buy duration | 月末久期买盘／增加久期敞口 | 月末长债需求、买入久期 | 买盘指延长久期的需求，可由买入长久期债券或做多国债期货实现。 | [中信证券再平衡买盘用例][citics-eom]、[Hartley 与 Schwarz 原研究][hartley] |

## 交易执行、市场微观结构与数据

| English | 中文 | Alternatives considered | Why this choice | Established Chinese usage (source) |
|---|---|---|---|---|
| trading desk / desk | 交易台 | 柜台、投资台、交易部门 | 指承担交易与执行的机构团队，符合固收实务用法。 | [广东金融学院债券交易台用例][desk-cn]、[站内成本说明][lab-eom] |
| execution cost / transaction costs | 执行成本／交易成本 | 执行费用、交易手续费 | 两词在站内多指价差、手续费和冲击等全口径成本。 | [《证券投资学》][investor]、[北大学术期刊库执行成本研究][execution] |
| commission / exchange fee | 佣金／交易所手续费 | 经纪费／交易费用 | 费用和价差是不同成本项，纸面成本按原文逐项列示。 | [《证券投资学》][investor] |
| slippage / market impact | 滑点／市场冲击 | 滑价、成交偏移／价格冲击 | 滑点是相对参考价格的成交偏差。市场冲击是下单引起的价格变化。 | [《证券投资学》的滑价、市场冲击][investor]、[《高频交易》中文译本][hft] |
| gross-to-net / cost drag | 扣除交易成本前后／成本拖累 | 毛净转换、成本耗损 | 可直接写「扣除成本后净收益为……」，适合论文表述。 | [《证券投资学》交易成本][investor]、[站内综述][lab-findings] |
| round trip / round-trip cost | 一轮开平仓／一轮开平仓成本 | 往返交易／双边交易成本 | 清楚说明一次建仓和一次平仓组成一轮。成本包含原文列出的两边费用。 | [上海国际能源交易中心开仓与平仓用语][orders]、[站内成本公式][lab-auc] |
| trade leg / pre-leg / post-leg | 交易腿／招标前交易段／招标后交易段 | 交易分腿／前腿／后腿 | 多腿价差中用「腿」。AUC-1 的前后腿是先后完成的两次完整交易。 | [芝商所多腿策略][cme-options]、[站内交易段定义][lab-auc] |
| long / short / flat | 做多／做空／空仓 | 看多、看空、平盘 | 动作用「做多、做空」。名词可用「多头、空头」，无头寸时用「空仓」。 | [芝商所价差交易的多头与空头][cme-cal]、[中金所教学资料][cffex] |
| entry / exit | 建仓／平仓 | 入场／离场、进场／退出 | 指实际订单行为时用「建仓、平仓」，时间条件内可写「入场」。 | [上海国际能源交易中心交易细则][orders] |
| fill / fill price | 成交／成交价 | 撮合、执行价 | 用「成交」强调订单已经实际或按模型发生执行。 | [上海国际能源交易中心交易细则][orders] |
| holding period / holding window | 持有期／持仓窗口 | 持仓期限、持有区间 | 持有期可表示长度，持仓窗口明确开平仓日期和时间。 | [《证券投资学》持有期][investor]、[站内持仓设计][lab-eom] |
| hedge / unwind / dealer inventory | 对冲／解除头寸／交易商持仓 | 套保／反向平仓／交易商库存 | 已知获配量后可解除原有对冲，交易商持仓体现其暂时吸收的供给。 | [芝商所国债对冲][cme-hedge]、[交易商持仓与国债流动性][dealer-liq] |
| order size / position sizing | 订单规模／仓位规模设定 | 下单量／配仓、头寸规模配置 | 站内通常用 DV01 报告风险规模，交易所亦可按手数报告。 | [期货交易规则中的下单量][orders]、[芝商所 DV01 仓位计算][cme-hedge] |
| outright / stand-alone trade | 单合约方向交易／独立交易策略 | 裸头寸、纯多空／独立交易 | outright 是相对曲线或价差的单腿交易，stand-alone 强调策略可独自实施。 | [芝商所价差与直接交易][cme-cal]、[站内判定][lab-auc] |
| market microstructure | 市场微观结构 | 微观市场构造 | 指订单、撮合、报价和流动性等微观机制。 | [《高频交易》中文译本][hft]、[《财经论丛》订单流论文][ofi-cn] |
| liquidity / liquidity provision / market depth | 流动性／提供流动性／市场深度 | 流动程度／流动性供给／盘口深度 | 提供流动性常指挂单或吸收买卖压力。市场深度以若干价位的可交易量衡量。 | [中国期货业协会流动性研究][cfa-liq]、[《财经论丛》][ofi-cn] |
| order flow / trade flow | 订单流／成交流 | 委托流／交易流 | 用「成交流」明确是成交数据形成的序列。原文用订单流指主动成交代理量时沿用。 | [《财经论丛》订单流论文][ofi-cn]、[RESSET 逐笔成交][resset] |
| order-flow imbalance (OFI) / order-book imbalance | 订单流不平衡（OFI）／订单簿不平衡 | 订单流失衡／挂单失衡 | 区分一段时间的订单或成交流量与某一时点的订单簿状态。 | [《财经论丛》订单流论文][ofi-cn]、[站内 OFI-1][lab-ofi] |
| order book / limit order book | 订单簿／限价订单簿 | 委托簿、挂单簿／限价委托簿 | 涵盖按价位和优先级排列的未成交订单。 | [《高频交易》中文译本][hft]、[RESSET 订单簿用例][resset] |
| best bid and offer (BBO) / displayed bid and offer | 最优买卖报价（BBO）／盘口买卖报价 | 买一卖一／挂单报价 | BBO 指最优边。displayed 指当时公开显示的买卖盘。 | [芝商所期货行情字段][cme-data]、[RESSET 买一卖一用例][resset] |
| bid / offer / midquote | 买价／卖价／买卖报价中间价 | 买入报价／卖出报价／中间价 | 双边报价中用中间价表明参照，不涉及交易是否成交。 | [上海黄金交易所中间价][sge] |
| bid-ask spread | 买卖价差 | 买卖盘差、报价点差 | 描述同一时点买卖两边的价格差。 | [《财经论丛》买卖价差用例][ofi-cn] |
| aggressor flow / true aggressor flow | 主动成交订单流／实际主动成交的订单流 | 发起方流量、真实冲击流 | 表示交易方向由主动成交一方给出。true 强调使用实测方向。 | [RESSET 主动成交用例][resset]、[站内代理与实测区分][lab-ofi] |
| signed volume | 按买卖方向赋号的成交量 | 有符号成交量、净主动成交量 | 先为成交量赋买卖方向符号，汇总后可得到净值。 | [RESSET 成交方向用例][resset]、[站内 OFI-1 定义][lab-ofi] |
| tick rule | 逐笔价格变动判别规则 | tick 规则、跳动规则 | 按相邻成交价格变化推断方向，用于缺少主动成交标记的样本。 | [中文 tick 规则用例][tick-rule]、[站内 OFI-1][lab-ofi] |
| passive execution / limit order / market order | 被动执行／限价单／市价单 | 被动成交／限价委托／市价委托 | 用于描述执行方式与订单类型。被动执行强调订单留在簿中等待对手方。 | [《高频交易》中文译本][hft]、[上海国际能源交易中心交易细则][orders] |
| trading day / trading session / regular trading hours (RTH) / early close | 交易日／交易时段／正常交易时段（RTH）／提前收市 | 营业日／会话／日盘／提前收盘 | Globex 交易时段可能跨两个自然日。时间归属与提前收市按交易所日历确定。 | [芝商所交易时段和时区][cme-ub] |
| overnight session / reopen | 隔夜交易时段／复市 | 夜盘／重开盘 | reopen 指例行休市后重启交易。 | [芝商所 Globex 交易时间][cme-ub]、[站内复市规则][lab-seas2] |
| closing price / settlement price | 收盘价／结算价 | 尾盘价／算价 | 结算价按交易所规则确定。研究采用固定时点的最后成交时据实写明。 | [芝商所结算数据说明][cme-settle] |
| decision clock / pricing clock | 决策时点／取价时点 | 决策钟、定价钟 | 表示使用特定交易时段内某个时刻作决策或取价。 | [芝商所时间与报价用语][cme-settle]、[站内取价定义][lab-eom] |
| scheduled blackout / entry block | 禁止新开仓时段 | 交易禁窗、冷静期 | 规则暂停新开仓的预设时段，通常围绕 FOMC 公告。 | [交易所开仓术语][orders]、[站内日内规则][lab-crv] |
| trade bar / one-minute trade bar | 成交 K 线／一分钟成交 K 线 | 成交时间柱／一分钟行情柱 | 指将逐笔成交聚合为固定时长行情。 | [DolphinDB 高频时间聚合][window]、[站内成交数据][lab-eom] |
| bar-boundary look-ahead | K 线边界上的前视偏差 | 时间柱边界偷看、K 线未来函数 | 常见情形是把尚未结束的区间统计量用于区间起点的决策。 | [《证券投资学》前视偏差][investor]、[站内复现总结][lab-findings] |
| one-minute entry delay / decision latency | 建仓延迟一分钟／决策延迟 | 入场滞后、落后一根 K 线 | 延迟应按原文规定的时钟、时间单位或数据条数表述。 | [执行时点与成交成本][execution]、[站内延迟检验][lab-ofi] |
| exchange data feed / feed era | 交易所行情数据流／行情系统版本对应时期 | 行情馈送／数据源时代 | MDP 2 与 MDP 3 保留原标识，版本变化可形成检验分组。 | [芝商所市场数据平台][cme-feed]、[站内版本分组][lab-gk] |
| turnover / trade count | 换手率／交易笔数 | 周转率／成交次数 | turnover 报金额时可写「换手金额」。trade count 依站内规则计量完整交易笔数。 | [《外国经济与管理》换手率用例][turnover]、[站内计数口径][lab-ofi] |

## 交易信号与组合

| English | 中文 | Alternatives considered | Why this choice | Established Chinese usage (source) |
|---|---|---|---|---|
| signal / signal family | 交易信号／信号类别 | 买卖指标／信号家族 | 信号是形成交易决策的规则或观测量。编号按原文保留。 | [《证券投资学》交易信号][investor]、[站内研究综述][lab-findings] |
| alpha / short-horizon alpha | 阿尔法／短周期阿尔法 | α 收益、短期超额收益 | 用于策略的增量收益来源，统计模型中原有 α 符号照录。 | [投教阿尔法收益用例][alpha] |
| market anomaly | 市场异象 | 市场异常、异常现象 | 资产定价的惯用术语，用于反复观察到的系统性收益模式。 | [清华关于动量和反转的研究][momentum] |
| trading edge / tradability | 交易优势／可交易性 | 优势收益、可盈利性 | 优势是规则可利用的期望收益，可交易性还受成本与执行条件约束。 | [《证券投资学》执行约束][investor]、[站内综述][lab-findings] |
| continuation / follow / ride | 趋势延续／顺势交易 | 持续、跟随、追涨杀跌 | continuation 指原方向延续，动词写「顺势交易」。 | [清华趋势延续与动量用例][momentum]、[站内发布后交易][lab-gk] |
| fade | 反向交易 | 逆势交易、淡化、做反转 | 指建立与原价格变动或订单流方向相反的头寸。 | [清华反转策略研究][momentum]、[站内反向规则][lab-ofi] |
| reversal / post-release reversal / first-minute jump | 反转／数据发布后反转／首分钟价格跳变 | 逆转、回吐／首分钟急涨急跌 | 反转描述先前走势逆转，价格跳变可向上或向下。 | [《经济学报》日内反转][intraday-rev]、[站内发布后反转][lab-gk] |
| strip-wide order-flow fade | 跨期限订单流极值反向交易 | 全市场订单流反转、整条合约序列逆势交易 | 信号取多个国债期限的订单流，交易在指定合约上执行。 | [订单流术语][ofi-cn]、[站内 OFI-1b 定义][lab-ofi] |
| drift / announcement drift / time-of-day drift | 价格漂移／公告前后价格漂移／日内时段漂移 | 缓慢变动、公告后漂移、日内时段趋势 | 保留系统性价格漂移含义。公告前、后或跨窗口由各文界定。 | [云南财经大学学报公告溢价用例][surprise]、[站内 FOMC 论文][lab-fomc] |
| momentum / close momentum | 动量／收盘前动量 | 趋势惯性、尾盘惯性 | 「动量」为标准金融术语，收盘和结算时间分别按原文。 | [清华五道口动量论文][trend]、[站内结算前动量][lab-seas1] |
| mean reversion / retracement | 均值回归／部分回吐或收复 | 均值反转、回调 | 均值回归是向估计的常态回归，retracement 叙述前一段变动部分抵消，可按方向写「回吐涨幅」或「收复跌幅」。 | [《固定收益证券相对价值分析》][fixed-rv]、[站内曲线回归][lab-crv] |
| intraday seasonality / time-of-day effect | 日内季节性／日内时段效应 | 日内周期性、时点效应 | 按同一交易日内反复出现的时间模式刻画。 | [《系统工程理论与实践》][season]、[《管理科学学报》][calendar-intra] |
| overnight reversal / reopen-hour reversal | 隔夜反转／复市首小时反转 | 夜盘回转、重开反转 | 后者的观察窗口从复市时点起算。 | [《经济学报》隔夜—日内反转][intraday-rev]、[站内复市规则][lab-seas2] |
| lead-lag / leader / lagging contract | 领先滞后关系／领先品种／滞后合约 | 先行滞后、领涨品种、后行合约 | 领先可同时适用于上涨或下跌，不限于涨势。 | [北航学报国债期现货和利率互换][leadlag]、[站内 XA-1][lab-xa] |
| cross-asset predictability | 跨资产可预测性 | 跨品种预测、资产联动 | 指一种资产的历史走势预测另一种的后续变化。 | [北航学报的跨市场价格研究][leadlag]、[站内 XA-1][lab-xa] |
| conditioner / conditioning variable / regime | 筛选条件／条件变量／市场状态 | 过滤器、控制变量／市场体制 | 用来决定在何种状态下交易或分组报告。制度发生改变时可写「市场机制」。 | [北大金融时间序列条件模型][pku-ts]、[站内条件检验][lab-eom] |
| spillover / cross-curve spillover | 溢出效应／跨期限溢出效应 | 外溢、曲线传导 | 表示某期限的招标影响收益率曲线其他部分。 | [《财经问题研究》政策外溢用例][sufe-spill]、[纽约联储原研究][auc-en] |
| effect decay | 效应衰减 | 效应消退、失效 | 描述随时间变弱。完全消失则另据原文结论表述。 | [清华五道口动量衰减研究][trend]、[站内综述][lab-findings] |
| book / intraday book | 交易组合／日内交易组合 | 交易账簿、投资簿 | 站内 book 指一组共同管理的策略或头寸。 | [《金融市场研究》银行交易账簿用例][naf-book]、[站内综述][lab-findings] |
| sleeve / diversifying sleeve | 子策略／有助于分散风险的子策略 | 组合分项、投资单元 | 表明该信号在组合中承担有限、可单独计量的作用。 | 构词及原义，[清华投资组合研究][sharpe]、[站内 EOM-1 结论][lab-eom] |
| diversification / weakly correlated | 分散风险／弱相关 | 多元配置、弱关联 | 以相关性较低的信号改善组合的风险收益表现。 | [投资者教育资产配置][asset-allocation]、[站内组合公式][lab-findings] |
| equally weighted book | 等权重组合 | 等权组合、同权交易簿 | 直接描述组合各信号的权重相同。 | [标普等权重指数用语][equal]、[站内组合公式][lab-findings] |
| shrinkage weights | 收缩权重 | 缩减权重、平滑权重 | 表达向预设目标收缩的估计思路，具体目标留给 COMBO-1 设计。 | [《金融期货》收缩估计用例][shrink]、[站内 COMBO-1][lab-findings] |
| volatility-adjusted DV01 sizing | 按波动率调整 DV01 仓位规模 | 波动缩放仓位、波动率配权 | 将信号波动率用于调节以 DV01 计的风险预算。 | [DolphinDB 波动率仓位][vol-size]、[芝商所 DV01 用例][cme-hedge] |
| netting of trades between signals | 信号间交易轧差 | 头寸抵销、交易净额化 | 在下单前将不同信号的相反订单相抵，交易量按净额计算。 | [上海清算所「净额轧差」][netting]、[站内组合设计][lab-findings] |
| synchronized daily P&L / realised correlation | 按日期对齐的每日损益／实际相关性 | 同步日盈亏／实现相关系数 | 先把各信号的每日损益按同一日期配对，再估计相关性。 | [DolphinDB 时间对齐与窗口][window]、[站内组合设计][lab-findings] |
| options-implied information | 期权隐含信息 | 期权内含信息、期权暗示信息 | 从期权价格或相关量推得的市场信息。 | [《金融研究》期权隐含信息][options-info] |
| cost stress / stress test | 成本压力测试／压力测试 | 成本敏感性测试、情景检验 | 用较高的假设执行成本重算，检验盈利对成本的敏感度。 | [人民银行金融压力测试用例][stress]、[站内成本压力检验][lab-eom] |

[acov]: https://math.pku.edu.cn/teachers/lidf/course/atsa/atsanotes/html/_atsanotes/atsa-estacv.html
[alfred]: https://alfred.stlouisfed.org/
[alpha]: https://www.investor.org.cn/learning_center/gmjytx/bk/kj/202302/P020230228422544808750.pdf#page=14
[arnott]: https://scholars.duke.edu/publication/1518184
[asset-allocation]: https://www.investor.org.cn/xxzx/tjzl/tjnrgmjytx/bk/kj/jyxl_3351/202302/P020230216399572129163.pdf#page=35
[auc-en]: https://www.newyorkfed.org/research/staff_reports/sr1188.html
[basis]: https://docs.dolphindb.cn/zh/tutorials/treasury_futures_ctd_basis_arbitrage.html
[bis]: https://www.bis.org/publ/arpdf/ar2014_zh.pdf#page=39
[bls]: https://www.bls.gov/bls/newsrels.htm
[bls-ppi]: https://www.bls.gov/ppi/
[boc]: https://www.bocusa.com/zh-hans/meilianchujinsuohuobizhengceheshouyiluquxiandeguanxijiqihanyi
[calendar]: https://www.nafmii.org.cn/yj/jrscyj/qk/2024/202405/202406/P020250324547851409721.pdf#page=1
[calendar-intra]: https://jmsc.tju.edu.cn/jmsc/article/abstract/201709111147
[cfa-liq]: https://www.cfachina.org/servicesupport/researchandpublishin/publication/chinafutures/2011/zgqh2011_5_23/201201/t20120116_16911.html
[cffex]: https://www.e-cffex.com.cn/u/cms/www/202007/231658479i3m.pdf#page=56
[cicc]: https://www.sohu.com/a/587210235_121118716
[citics-eom]: https://www.citics.com.hk/upload/files/report/20241230020725_6068.pdf#page=7
[cme-basics]: https://www.cmegroup.com/cn-s/files/basics-of-us-treasury-sc.pdf#page=3
[cme-cal]: https://www.cmegroup.cn/education/futuresspread/18756.htm
[cme-curve]: https://www.cmegroup.com/cn-s/education/courses/introduction-to-treasuries/trading-the-treasury-yield-curve.html
[cme-data]: https://www.cmegroup.cn/futures-market/
[cme-delivery]: https://www.cmegroup.com/cn-s/education/courses/introduction-to-treasuries/learn-about-the-treasuries-delivery-process.html
[cme-feed]: https://www.cmegroup.com/cn-s/market-data.html
[cme-flat]: https://www.cmegroup.cn/report/economicreports/4445.htm
[cme-fnd]: https://www.cmegroup.com/cn-s/trading/about-listings.html
[cme-hedge]: https://www.cmegroup.cn/education/treasuries-hedging-and-risk-management.htm
[cme-options]: https://www.cmegroup.com/cn-s/markets/options.html
[cme-rates]: https://www.cmegroup.com/cn-s/markets/interest-rates.html
[cme-risk]: https://www.cmegroup.cn/education/measure-risk-in-treasuries.htm
[cme-roll]: https://www.cmegroup.com/cn-s/trading/interest-rates/paceoftheroll/user-guide.html
[cme-settle]: https://www.cmegroup.com/cn-s/trading/about-settlements.html
[cme-sofr]: https://www.cmegroup.com/cn-s/trading/interest-rates/secured-overnight-financing-rate-futures.html
[cme-sofr-trade]: https://www.cmegroup.cn/education/trading-sofr-futures.htm
[cme-sr3]: https://www.cmegroup.cn/3-month-sofr/
[cme-ub]: https://www.cmegroup.com/cn-s/markets/interest-rates/us-treasury/ultra-t-bond.contractSpecs.html
[cme-zn]: https://www.cmegroup.com/cn-s/markets/interest-rates/us-treasury/10-year-us-treasury-note.contractSpecs.html
[cme-zncn]: https://www.cmegroup.cn/10-year-us-treasury-note/
[cpi-ppi]: https://www.stats.gov.cn/xw/tjxw/tzgg/202302/P020230202401909231437.pdf#page=62
[csrc-basis]: https://www.sse.com.cn/lawandrules/regulations/csrcannoun/c/10117293/files/0480848187cc42e19f444bf81c887c38.pdf#page=177
[csrc-fut]: https://www.sse.com.cn/lawandrules/regulations/csrcannoun/c/10117293/files/0480848187cc42e19f444bf81c887c38.pdf
[dealer-liq]: https://www.nafmii.org.cn/yj/jrscyj/qk/2022/20220801/202209/P020260813626151467186.pdf#page=4
[debt]: https://pic.bankofchina.com/bocappd/rareport/202307/P020230703351632426660.pdf#page=35
[desk-cn]: https://gnafi.gduf.edu.cn/info/1016/1188.htm
[dsr-cn]: https://asset.quant-wiki.com/pdf/%E7%9F%B3%E5%B7%9D_%20%E5%88%98%E6%B4%8B%E6%BA%A2_%20%E8%BF%9E%E7%A5%A5%E6%96%8C%20-%20%E5%9B%A0%E5%AD%90%E6%8A%95%E8%B5%84%EF%BC%9A%E6%96%B9%E6%B3%95%E4%B8%8E%E5%AE%9E%E8%B7%B5-%E7%94%B5%E5%AD%90%E5%B7%A5%E4%B8%9A%E5%87%BA%E7%89%88%E7%A4%BE%20%282020%29.pdf#page=289
[dsr-en]: https://doi.org/10.2139/ssrn.2460551
[eci-cn]: https://zh.tradingeconomics.com/united-states/employment-cost-index
[efunds]: https://edu.efunds.com.cn/c/46/46157.shtml
[equal]: https://www.spglobal.com/spdji/zh/indices/equity/sp-500-equal-weight-index/
[execution]: https://ccj.pku.edu.cn/Article/DownLoad?id=301276822&type=ArticleFile#page=4
[fed-press]: https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
[fedwatch]: https://www.cmegroup.cn/fed-watch-use/
[fixed-rv]: https://www.tup.tsinghua.edu.cn/booksCenter/book_09054201.html
[fly]: https://www.investor.org.cn/xxzx/tjzl/tjnrgmjytx/bk/kj/jyxl_3469/202302/P020230227572140065809.pdf#page=52
[fnd]: https://www.directaccess.com.hk/callcenter/futures_contract.html?lang=GD
[fomc-cme]: https://www.cmegroup.com/cn-s/education/courses/learn-about-key-economic-events/understanding-the-fomc-report.html
[forward-cn]: https://www.mql5.com/zh/articles/16758
[google]: https://developers.google.com/machine-learning/crash-course/overfitting/dividing-datasets?hl=zh-cn
[google-overfit]: https://developers.google.com/machine-learning/crash-course/overfitting/overfitting?hl=zh-cn
[hac]: https://wise.xmu.edu.cn/info/1891/73571.htm
[hartley]: https://rodneywhitecenter.wharton.upenn.edu/wp-content/uploads/2019/12/17-19.Schwarz.pdf#page=1
[hft]: https://blog.alltick.co/wp-content/uploads/2024/06/%E9%AB%98%E9%A2%91%E4%BA%A4%E6%98%93%EF%BC%88%E5%8E%9F%E4%B9%A6%E7%AC%AC2%E7%89%88%EF%BC%89-%E8%89%BE%E7%90%B3%C2%B7%E5%A5%A5%E5%B0%94%E5%BE%B7%E9%87%8C%E5%A5%87%EF%BC%88Irene-Aldridge%EF%BC%89.pdf#page=69
[holm]: https://math.pku.edu.cn/teachers/lidf/course/mvr/mvrnotes/html/_mvrnotes/multcomp.html
[ht-eom]: https://crm.htsc.com.cn/doc/2018/10760102/d740c0ea-e2bd-4985-845b-25b738172756.pdf#page=13
[ht-fly]: https://www.htfc.com/wz_upload/png_upload/20180817/153446258368217b7b9.pdf#page=12
[icbc]: https://www.icbc.com.cn/icbc/%E7%BD%91%E4%B8%8A%E5%9F%BA%E9%87%91/%E5%9F%BA%E9%87%91%E5%B9%B3%E5%8F%B0/%E5%9F%BA%E9%87%91%E5%85%AC%E5%91%8A/DECLARE_LAW_100050_%E5%AF%8C%E5%9B%BD%E5%85%A8%E7%90%83%E5%80%BA%E5%88%B8%E8%AF%81%E5%88%B8%E6%8A%95%E8%B5%84%E5%9F%BA%E9%87%91QDII%E6%8B%9B%E5%8B%9F%E8%AF%B4%E6%98%8E%E4%B9%A6%EF%BC%88%E6%9B%B4%E6%96%B0%EF%BC%89%EF%BC%88%E4%BA%8C0%E4%BA%8C%E4%BA%8C%E5%B9%B4%E7%AC%AC%E4%BA%8C%E5%8F%B7_2930255.htm
[intraday-rev]: https://tsjj.cbpt.cnki.net/portal/journal/portal/client/paper/748143d862e9d9e62f0045cd24482197
[investor]: https://www.investor.org.cn/xxzx/tjzl/tjnrgmjytx/bk/jcdb/202302/P020230222415326090585.pdf#page=340
[lab-auc]: https://github.com/ReinCheng/ust-alpha/blob/main/website/signals/auc-1.md
[lab-crv]: https://github.com/ReinCheng/ust-alpha/blob/main/website/signals/crv-1.md
[lab-eom]: eom-1.md
[lab-findings]: findings.md
[lab-fomc]: https://github.com/ReinCheng/ust-alpha/blob/main/website/signals/fomc-1.md
[lab-gk]: https://github.com/ReinCheng/ust-alpha/blob/main/website/signals/gk-112.md
[lab-ofi]: https://github.com/ReinCheng/ust-alpha/blob/main/website/signals/ofi-1.md
[lab-ref]: https://github.com/ReinCheng/ust-alpha/blob/main/website/signals/ref-1.md
[lab-rules]: https://github.com/ReinCheng/ust-alpha/blob/main/AGENTS.md
[lab-seas1]: https://github.com/ReinCheng/ust-alpha/blob/main/website/signals/seas-1.md
[lab-seas2]: https://github.com/ReinCheng/ust-alpha/blob/main/website/signals/seas-2.md
[lab-xa]: https://github.com/ReinCheng/ust-alpha/blob/main/website/signals/xa-1.md
[lab-zq]: https://github.com/ReinCheng/ust-alpha/blob/main/website/signals/zq-1.md
[leadlag]: https://bhxb.buaa.edu.cn/bhsk/cn/article/doi/10.13766/j.bhsk.1008-2204.2019.0386
[loo]: https://www.tup.tsinghua.edu.cn/booksCenter/bookcatalog?id=09365001
[macro-cme]: https://www.cmegroup.cn/report/fx/30209.htm
[mof]: https://yn.mof.gov.cn/tongzhitonggao/202206/t20220623_3820920.htm
[momentum]: https://newetds.lib.tsinghua.edu.cn/qh/paper/summary?dbCode=ETDQH&sysId=304185
[naf-book]: https://www.nafmii.org.cn/yj/jrscyj/qk/2026/202610/202611/P020261119617625535418.pdf#page=5
[naf-dealer]: https://www.nafmii.org.cn/yj/jrscyj/qk/2025/202502/202502/P020250211361221639370.pdf#page=4
[netting]: https://www.shclearing.com.cn/scfw/400wdzl/jzqsyw/xyysp/
[nw]: https://qks.sufe.edu.cn/J/PDFFull/3eb0a44b-3488-4293-94b7-bc0330f0ff2c.pdf#page=10
[ofi-cn]: https://cjlc.zufe.edu.cn/CN/abstract/abstract910.shtml
[options-info]: https://www.jryj.org.cn/CN/abstract/abstract1297.shtml
[orders]: https://www.shfe.com.cn/regulation/ineregulation/businessmethods/trade/202609/t20260914_833389.html
[pbc]: https://www.pbc.gov.cn/yanjiuju/fileDir/resource/cms/2016/02/2016022317100379242.pdf#page=2
[peer]: https://www.lis.ac.cn/EN/10.13266/j.issn.0252-3116.2021.18.003
[pku-forecast]: https://siqef.phbs.pku.edu.cn/paper/20240906.pdf#page=24
[pku-multi-ts]: https://math.pku.edu.cn/teachers/lidf/course/fts/ftsnotes/html/_ftsnotes/fts-mults.html
[pku-quantile]: https://qks.shufe.edu.cn/J/PDFFullDown/A0802e7127-16f3-4bfe-a5c9-435f05f8e7c5?lang=cn#page=7
[pku-repro]: https://ir.pku.edu.cn/handle/20.500.11897/683521
[pku-ts]: https://math.pku.edu.cn/teachers/lidf/course/fts/ftsnotes/html/_ftsnotes/fts-tslin.html
[placebo]: https://qks.sufe.edu.cn/J/j00001/Article/Html/Dl3MsNS8-TvFj-Jc0Z-OMa5-ZltcQ5To2GuK
[prereg]: https://journal.psych.ac.cn/xlkxjz/CN/10.3724/SP.J.1042.2024.00715
[press-cn]: https://www.cmelitegroup.com/zh/knowledge-hub/fed-minutes/
[rank]: https://oss.dolphindb.cn/zh/tutorials/copula.html
[refund-en]: https://home.treasury.gov/policy-issues/financing-the-government/quarterly-refunding
[replay]: https://docs.dolphindb.cn/zh/tutorials/stream_processing_volatility_fitting.html
[resset]: https://lib.uibe.edu.cn/docs/2024-03/01bba9bdc5814eb58b5299a3b0d83ea4.pdf#page=52
[review]: https://journal.psych.ac.cn/xlxb/fileup/0439-755X/PingShen/1676342680187-437248894_review.pdf#page=29
[robust]: https://qks.sufe.edu.cn/J/PDFFullDown/b1475aee-f902-4c86-970a-8e9b24a2ebaa#page=10
[rolling]: https://htfc.com/wz_upload/png_upload/20180508/1525744319302c6c819.pdf#page=1
[season]: https://sysengi.cjoe.ac.cn/CN/10.12011/1000-6788%282008%298-63
[sge]: https://www.sge.com.cn/h5_sjzx/wzxq/10001027?topic=fxts
[sharpe]: https://www.pbcsf.tsinghua.edu.cn/__local/B/43/31/0C83277084C0C44B3FFBF31F0DE_F06E9EF8_1DE492.pdf#page=20
[shrink]: https://cnki.istiz.org.cn/kcms/detail/detailall.aspx?dbcode=CJFD&dbname=CJFD2025&filename=jrqh202510033
[sp-index]: https://www.spglobal.com/spdji/zh/documents/methodologies/methodology-sp-fixed-income-policies-practices-chinese.pdf#page=6
[split]: https://dbba.sacinfo.org.cn/attachment/downloadStdFile?pk=d3ceac230e218cec20a094650dcef31ca34461cb1e78556758bf80b38f5d192c#page=13
[stats-median]: https://www.stats.gov.cn/zs/tjws/tjbk/202301/t20230101_1912927.html
[stress]: https://wuhan.pbc.gov.cn/goutongjiaoliu/113456/113469/2025122616592613805/2025123019161895262.pdf#page=73
[subsample]: https://qks.sufe.edu.cn/J/PDFFullDown/56cd15e6-49a9-411b-99c0-f5612f3f37e5?lang=cn#page=8
[sufe-spill]: https://zzs.dufe.edu.cn/file/2fcbcbae-46ad-11f1-8b6b-005056a49984/%E4%B8%89%E5%85%83%E6%82%96%E8%AE%BA_%E7%8E%8B%E6%B0%B8%E9%92%A6_L.pdf#page=6
[surprise]: https://www.ynufe.edu.cn/__local/D/C6/D3/214A2A63C8DDF4C401037C82881_B5106B89_10D162.pdf#page=2
[tail]: https://structxdelta.com/briefing/archive/2026-11-25-1815.html
[tail-en]: https://libertystreeteconomics.newyorkfed.org/2015/01/frn_follow-up_who_are_the_market_participants/
[tick-rule]: https://www.marketmaker.cc/zh/blog/order-flow-imbalance-prediction/
[treas-auction]: https://www.treasurydirect.gov/auctions/general-auction-timing/
[treas-gloss]: https://www.treasurydirect.gov/help-center/glossary-for-marketable-securities/
[treas-reopen]: https://treasurydirect.gov/auctions/when-auctions-happen/schedule-auction-reopenings/
[treas-securities]: https://treasurydirect.gov/auctions/when-auctions-happen/table-of-treasury-securities/
[trend]: https://www.pbcsf.tsinghua.edu.cn/__local/F/D5/7A/66259A0664B091F2A94F23D78AD_C6E23DF5_21B1EF.pdf?e=.pdf#page=12
[turnover]: https://qks.sufe.edu.cn/mv_html/j00003/201805/136942e3-4ab3-4dff-a60f-99e23aec1b58_WEB.htm
[ucass]: https://fae.ucass.edu.cn/info/1239/3762.htm
[ustc]: https://rshiny.ustc.edu.cn/
[vintage-cn]: https://analess.com/zh/articles/data-vintages-when-the-numbers-get-revised/
[vol-size]: https://docs.dolphindb.cn/zh/3.00.6/tutorials/risk_parity_strategy.html
[wi]: https://www.cls.cn/detail/1728934
[win]: https://www.cfachina.org/servicesupport/researchandpublishin/publication/lhyjjhktj/2016_4696/202012/P020201213567813815365.pdf#page=459
[window]: https://docs.dolphindb.cn/zh/tutorials/window_cal.html
[zlb]: https://qks.sufe.edu.cn/J/j00001/Article/Html/A170119000004
[zscore]: https://ww2.mathworks.cn/help/stats/zscore.html
