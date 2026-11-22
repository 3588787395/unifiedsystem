# 执行计划 v0.5 全量地图（审计输入）

来源：`docs/deepseek_text_20261107_f3b594.txt`（1849 行）。行号均为该文档真实行号。

统计：硬约束 6 组｜讨论结论 10 项｜容器 9 类 54 个｜算子 11 域 100 个｜里程碑 M0-M6（D 项 55、A 项 54）｜待讨论 35 问（P0 15/P1 12/P2 8；原文实测 Q1–Q35 无跳号，原统计行误写 34，以原文为准）｜行动项 12 条｜三批优先算子 17 个｜V5 验收 10 条。

## §1 硬约束（六组）

1.1 引擎（6 条）：引擎常数性；引擎无状态；唯一定时器堆；扩展点仅两个；树形快照字节级；引擎不认识业务词。
1.2 统一体（6 条）：统一 fn 契约；算子/池是角色非节点类型；折叠/展开是粒度选择；统一体不返回 next_trigger；状态按 body_id 独立；订阅唯一路径。
1.3 设计时（5 条）：设计期 DSL+编译期绑定；容器是标注非节点类型；提升/降合是重构；模式库可生成可运行配置；linter 三分类完备。
1.4 已关闭问题（2 项）：next_trigger→定时器自闭环；池管理算子取消。
1.5 容器（5 条）：容器标注在节点/边；9 类候选集；消除等价（I12）；群组递归；ProcessBoundary 跨进程。
1.6 可视化（6 条）：同一语法不同粒度；嵌套表达内聚；流粒子；先续订再发布的可视化；暂停冻结；三部分交付（E/N/O/T）。

## §2 讨论结论（10 项，Q→A→产出）

含：唯一定时器自续订；图 DSL 编译期绑定；容器为标注；池角色模板；SDK dispatch 表；折叠态内聚调用合法；物化统一体契约；耦合检验脚本化；提升信号量化阈值（子体数>5/fn 行数>200/订阅数>8）；linter 完备性三分类表。

## §3 容器分类（9 类 54 个，模式库候选集）

| 类 | 语义 | 容器（数） |
|---|---|---|
| A 纯组织(4) | 仅标注，可消除 | Group, Layer, Strategy, View |
| B 路由/分发(7) | 事件流导向 | Router, Splitter, Merger, Balancer, Sharder, Switch, Conditional |
| C 状态/缓冲(9) | 内部缓冲状态 | Buffer, Window, Dedup, Cache, History, SnapshotHolder, Counter, Sampler, Throttler |
| D 批处理(5) | 攒批 | Batcher, Materializer, Aggregator, Sorter, Aligner |
| E 控制流(8) | 执行模式 | Sequencer, Parallel, ConditionalExec, Retry, CircuitBreaker, Timeout, Delay, TimerTrigger |
| F 生命周期(6) | 池角色模板 | Pool, Universe, Watchlist, PositionBook, OrderBook, PoolSegment |
| G 组合/编排(6) | 子图编排 | Pipeline, Fanout, Fanin, Join, Group, Stage |
| H 观测/风控(6) | 旁路观测 | Monitor, Probe, Tracer, Gate, FilterChain, Auditor |
| I 部署(3) | 跨边界 | ProcessBoundary, ReplicaSet, MigrationGroup |

## §4 基本功能算子清单（11 域 100 个）

### F-DATA（8）数据接入
MarketDataSource｜FundamentalSource｜AltDataSource｜MacroSource｜CorporateActionSource｜CalendarSource｜IndexConstituentSource｜DataSnapshotter

### F-CLEAN（8）清洗
TimeAligner｜MissingValueHandler｜OutlierDetector｜AdjustmentProcessor｜FieldNormalizer｜Deduplicator｜LookaheadChecker｜SurvivorshipAdjuster

### F-FEAT（12）特征
PriceVolumeFactor｜TechnicalIndicator｜CrossSectionalNormalizer｜IndustryNeutralizer｜SizeNeutralizer｜FactorCombiner｜FactorICTracker｜VolatilityEstimator｜CorrelationEstimator｜LiquidityEstimator｜EventFeature｜MLInference

### F-SIG（9）信号
ThresholdSignal｜RankingSignal｜TimingSignal｜EventDrivenSignal｜MeanReversionSignal｜TrendFollowingSignal｜SignalSmoother｜SignalConflictResolver｜SignalDecay

### F-PORT（7）组合
WeightAllocator｜PortfolioOptimizer｜ConstraintHandler｜RebalanceScheduler｜CashManager｜StrategyAllocator｜TargetPositionGenerator

### F-RISK（12）风控
PositionLimit｜ConcentrationLimit｜IndustryExposureLimit｜DrawdownController｜VolatilityTargeting｜LiquidityRisk｜CorrelationRisk｜ExposureLimit｜ComplianceCheck｜CircuitBreaker｜StressTester｜RiskBudgetAllocator

### F-ORD（10）订单
OrderGenerator｜OrderSplitter｜OrderRouter｜OrderStateTracker｜OrderRetrier｜OrderAmender｜OrderPrioritizer｜ExecutionAlgoSelector｜PreTradeCheck｜OrderAuditor

### F-EXEC（10）执行
VWAPExecutor｜TWAPExecutor｜POVExecutor｜IcebergExecutor｜SmartOrderRouter｜SlippageEstimator｜ExecutionAnalyzer｜FillProcessor｜SimulatedMatcher｜TransactionCostModel

### F-POS（9）持仓
PositionTracker｜CostBasisCalculator｜PnLCalculator｜CashManager｜MarginCalculator｜AccountReconciler｜CorporateActionProcessor｜PositionSnapshotter｜MultiAccountManager

### F-PERF（9）绩效
ReturnCalculator｜RiskMetrics｜AttributionAnalyzer｜TCAAnalyzer｜RealtimeMonitor｜StrategyHealthMonitor｜AuditLogger｜MetricsExporter｜ReplayController

### F-CLK（6）时钟
BacktestClock｜LiveClock｜TradingCalendarClock｜TimerTrigger｜ReplaySource｜SyntheticSource

### §4.12 功能算子实现优先级三批（L1257–1267）

- **第一批（M0–M1 验证用，7 个）**：F-DATA-1 行情源 MarketDataSource、F-CLEAN-1 时间对齐 TimeAligner、F-FEAT-1 价量因子 PriceVolumeFactor、F-SIG-1 阈值信号 ThresholdSignal、F-POS-1 持仓跟踪 PositionTracker、F-CLK-1 回测时钟 BacktestClock、F-CLK-2 实盘时钟 LiveClock
- **第二批（M2 折叠态验证，加 5 个）**：F-CLEAN-4 复权 AdjustmentProcessor、F-FEAT-3 横截面标准化 CrossSectionalNormalizer、F-RISK-1 仓位限制 PositionLimit、F-ORD-1 订单生成 OrderGenerator、F-EXEC-8 成交回报处理 FillProcessor
- **第三批（M3 池角色验证，再加 5 个）**：F-FEAT-7 因子有效性跟踪 FactorICTracker、F-PORT-2 组合优化 PortfolioOptimizer、F-RISK-4 回撤控制 DrawdownController、F-POS-2 成本基础计算 CostBasisCalculator、F-PERF-2 风险指标 RiskMetrics
- **其余（L1267）**："其余随 M4–M6 逐步补齐。"（未列具体名单）

## §5 可视化设计（5.1-5.12）

5.2 视觉语法表 21 行；5.3 色板 11 色；5.4 代表算子（容器 9+功能 11）；5.5 主画布 11 列布局；5.6 各列卡片样式；5.7 动态效果 11 项；5.8 交易要素可视化 12 项；5.9 容器交互+子体构成表 9 行；5.10 交互 10 项；5.11 读图路径 13 条。

### §5.12 可视化验收标准 V5-1~V5-10 完整原文（L1577–1595）

- V5-1 一个视图同时显示功能算子、容器、池内标的、流关系（V-CORE-01）
- V5-2 折叠/展开是同一卡片语法的粒度变化，无专用图形（V-CORE-13、V-NO-17）
- V5-3 容器内部子体协作以嵌套面板表达，不画成跨节点事件流（V-NO-18）
- V5-4 可视化消费引擎同一批事件与状态快照，无专用通道（V-CORE-07、V-NO-11）
- V5-5 纯视觉动画不影响回测状态（V-CORE-08、V-NO-12）
- V5-6 纯组织容器与有功能容器视觉可区分，依据配置标注，不靠视觉猜测（V-CORE-14、D4-8）
- V5-7 已消除的纯组织容器可通过交互追溯原始边界（D5-9）
- V5-8 定时器可视化对应"先续订、再发布"，不伪造处理语义（V-DYN-12、V-NO-19）
- V5-9 暂停时所有动画冻结，鼠标交互仍可用
- V5-10 容器展开时，外部事件流从容器顶边入、底边出，能看出"整个容器对外是一个 I/O 节点"

## §6 里程碑 M0-M6 与交付项

### D 项 55（D0-1..D6-7）

- M0：D0-1 事件信封与五类事件｜D0-2 内存流｜D0-3 StateStore｜D0-4 引擎主循环｜D0-5 统一体注册表与叶子示例｜D0-6 汇统一体｜D0-7 最小可观测
- M1：D1-1 唯一定时器｜D1-2 定时器 Control 事件｜D1-3 时间源适配器｜D1-4 树形快照接口｜D1-5 图版本切换点｜D1-6 扁平 body 表｜D1-7 引擎常数性测试
- M2：D2-1 图 DSL 最小骨架｜D2-2 SDK 子统一体路由+dispatch 表｜D2-3 折叠态示例｜D2-4 EntityStore｜D2-5 流契约载荷语义｜D2-6 物化统一体｜D2-7 容器分类表（A–I）模式库候选｜D2-8 容器标注校验基础
- M3：D3-1 生命周期状态机 SDK｜D3-2 池角色统一体模板｜D3-3 展开态示例｜D3-4 提升/降合配置工具｜D3-5 池角色定时驱动｜D3-6 耦合检验脚本｜D3-7 F 类生命周期容器模板｜D3-8 展开态容器标注校验
- M4：D4-1 图 DSL 类型系统｜D4-2 结构 linter（L1–L10）｜D4-3 模式库｜D4-4 演进规则检查｜D4-5 提升信号量化阈值｜D4-6 容器标注 linter｜D4-7 纯组织容器消除｜D4-8 群组容器标注校验｜D4-9 linter 完备性三分类表
- M5：D5-1 统一体卡片｜D5-2 折叠/展开/提升/降合交互｜D5-3 流粒子｜D5-4 生命周期阶段动画｜D5-5 定时器可视化｜D5-6 数据通道｜D5-7 视觉与状态分界｜D5-8 容器性质可视化｜D5-9 已消除容器可追溯显示
- M6：D6-1 流实现可替换｜D6-2 StateStore 持久化｜D6-3 多进程/多机｜D6-4 风控审计｜D6-5 监控｜D6-6 失败隔离｜D6-7 I 类部署容器

### A 项 54 全文（A0-1..A6-7，编号连续无缺口）

**M0 走通闭环（验收段 L1612–1617）**
- A0-1 重放逐字节一致（N-01）
- A0-2 背压不无界增长（F-STR-02/03、N-04）
- A0-3 引擎无按 kind 分支、无 state 解析（F-ENG-03/09/10）
- A0-4 统一体示例不依赖引擎内部（F-OP-01/12）
- A0-5 引擎代码行数基线（F-ENG-02）

**M1 引擎成型（验收段 L1630–1637）**
- A1-1 定时器顺序由 (time, seq) 确定，先续订再发布（F-ENG-15）
- A1-2 定时器不调用 fn、不等待结果（F-ENG-15）
- A1-3 时间源差异只在适配器（F-BT-08）
- A1-4 树形快照按 body_id 独立存取（F-ENG-23）
- A1-5 图版本切换在确定性边界（F-OP-15）
- A1-6 新增统一体形态不改引擎代码（F-ENG-18、N-11）
- A1-7 定时器堆不快照（F-ENG-24）

**M2 统一体树与折叠态（验收段 L1652–1661）**
- A2-1 子体不独立订阅时由父 fn 路由（F-OP-16）
- A2-2 删除父统一体，子体不残留订阅（F-BIND-13）
- A2-3 状态更新只经 SDK 原语（F-OP-22）
- A2-4 流出语义由流契约声明（F-OP-23）
- A2-5 物化统一体是普通叶子统一体（F-OP-02）
- A2-6 折叠到展开是配置变化（N-24）
- A2-7 纯组织容器运行时无本层 state 写入与 I/O 产出
- A2-8 有功能容器有本层 state 或 fn 逻辑
- A2-9 dispatch 表可表达事件→子体映射

**M3 池角色与展开态（验收段 L1675–1683）**
- A3-1 生命周期状态机在池角色 state schema 内（F-OP-27）
- A3-2 池读多对多、写单一入口（F-OP-30）
- A3-3 展开态删除池统一体，业务统一体走默认分支（F-BIND-13）
- A3-4 折叠态删除业务统一体，池统一体仍运行（F-BIND-13）
- A3-5 提升/降合语义差异有记录（N-26）
- A3-6 池生命周期由唯一定时器驱动（N-21）
- A3-7 F 类模板可实例化
- A3-8 提升后容器标注正确

**M4 设计时工具（验收段 L1698–1707）**
- A4-1 schema 不匹配配置期报错（N-13）
- A4-2 折叠/展开违规被 linter 拦下（F-OP-29）
- A4-3 定时注册违规被 linter 拦下（F-ENG-25）
- A4-4 模式库模板可生成可运行配置（F-OP-03/04）
- A4-5 提升/降合缺语义记录被 linter 拦下（N-26）
- A4-6 纯组织容器消除后订阅表等价
- A4-7 有功能容器不被误消除
- A4-8 群组容器标注与实现不一致被 linter 拦下
- A4-9 A–I 类模式库模板覆盖第 3 节代表形态

**M5 可视化（验收段 L1721–1730）**
- A5-1 一个视图同时显示统一体、池角色、股票、流关系（V-CORE-01）
- A5-2 折叠/展开同一卡片语法（V-CORE-13）
- A5-3 内部子体协作以嵌套表达（V-NO-18）
- A5-4 可视化消费引擎事件与快照（V-CORE-07）
- A5-5 纯视觉动画不影响回测状态（V-CORE-08）
- A5-6 生命周期转换动画语义正确（V-DYN-11）
- A5-7 定时器可视化对应先续订再发布（V-DYN-12）
- A5-8 纯组织与有功能容器视觉可区分，依据配置标注
- A5-9 已消除容器可追溯
- 补充（L1731–1732）：M5 的交付物包括第 5 节 5.2–5.11 的全部设计；M5 的验收标准包括 5.12 的 V5-1~V5-10。

**M6 生产化（验收段 L1744–1751）**
- A6-1 替换流实现不改引擎与统一体代码（F-STR-07）
- A6-2 快照恢复后重放一致（N-01/02）
- A6-3 单策略故障不影响其他（N-08）
- A6-4 风控拦截可审计（N-06）
- A6-5 监控覆盖 F-OBS
- A6-6 生产压测达基线
- A6-7 I 类容器模板可实例化

**里程碑结构备注**：M0 进入条件＝需求文档 v0.7 第 1–3 节评审通过；M1/M2/M3 进入条件＝上一里程碑退出；M4 进入条件＝M2 退出；M5/M6 未单列进入条件；各里程碑均未单列"退出条件"字段（以验收通过为退出，M1 进入条件"＝M0 退出"为文中唯一退出锚点）。

## §7 待讨论问题清单（35 问：P0 15 / P1 12 / P2 8）【更正：原写 34 问，原文实测 Q1–Q35 无跳号，以原文为准】

P0（15）：Q1-Q8、Q21、Q22、Q31-Q35
P1（12）：Q9-Q16、Q23-Q26
P2（8，L1795–1805）：

| 编号 | 行号 | 问题内容 | 文中是否有结论 |
|---|---|---|---|
| Q17 | L1796 | 统一体树递归深度上限与告警阈值 | 无结论 |
| Q18 | L1797 | 子统一体独立读接口的暴露方式 | 无结论 |
| Q19 | L1798 | 回放时重放 TimerEvent 与重建注册堆的边界条件 | 无结论（相关约束 A1-7：定时器堆不快照，回放须重建堆） |
| Q20 | L1799 | 总线拥塞时 TimerEvent 的优先级策略 | 无结论 |
| Q27 | L1800 | 第 4 节的 100 个功能算子是否过全？哪些可以先不做？ | 无结论（§4.12 末句仅为排期表述，未回答取舍） |
| Q28 | L1801 | 三批实现优先级是否合理？ | 无结论（三批方案见 §4.12，文中无评审结论） |
| Q29 | L1802-1803 | 功能算子与容器算子的边界（如 F-CLEAN-2 是算子还是 C 类 Buffer 的使用场景） | 无结论 |
| Q30 | L1804-1805 | 回测撮合模型（F-EXEC-9）复杂度：简单滑点 vs 逐笔撮合 | 无结论（仅列撮合参数可配） |

已知结论状态（P0/P1）：Q14 有结论（阈值：子体数>5/fn 行数>200/订阅数>8）；Q25 部分结论（S15 消除显示默认策略）；Q28 如上（三批为方案、无评审结论）；Q33 部分结论（S21 空格暂停、冻结可悬停展开）；其余按矩阵逐条核对。

## §8 下一步行动（L1811–1829，12 条）

**8.1 立即（L1811–1815）**：L1812 评审第 2 节讨论记录｜L1813 评审第 3 节容器分类｜L1814 评审第 4 节功能算子清单与第 5 节可视化设计｜L1815 逐条讨论 P0 问题（Q1–Q8、Q21–Q22、Q31–Q35）

**8.2 短期 M0–M1（L1817–1820）**：L1818 按 6.1/6.2 交付物推进｜L1819 建立引擎代码行数基线（A0-5）｜L1820 建立确定性测试与耦合检验测试最小集

**8.3 中期 M2–M4（L1822–1825）**：L1823 M2 验证折叠态、dispatch 表、容器标注校验、模式库候选｜L1824 M3 验证提升/降合、F 类容器｜L1825 M4 建立 linter 三分类表、纯组织容器消除、模式库模板

**8.4 长期 M5–M6（L1827–1829）**：L1828 M5 可视化按第 5 节设计实现，通过 V5-1~V5-10 验收｜L1829 M6 前讨论分布式定时器唯一语义（Q8）
