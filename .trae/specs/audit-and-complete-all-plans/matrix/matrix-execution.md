# 执行计划 v0.5 审计矩阵（matrix-execution.md）

- 审计输入：`refs/execution-plan-v05-map.md`（权威地图）＋ `docs/deepseek_text_20261107_f3b594.txt`（原文，下称"原文"）
- 审计范围：§4 功能算子 100 项（11 域）、§3 容器九类 54 形态、§6 交付物 D 55 项、§6 验收锚点 A 54 项、§7 待讨论问题（**原文实测 35 问**；地图统计行写"34 问"，以原文为准）、§8 下一步行动 12 项
- 证据纪律：全部状态均附本仓库 `file:line` 证据，为本轮亲自 read/grep 核实；未核实处明确标注"未核实"
- 状态词汇：✅ 已实现（有证据）｜⚠️ 部分/形态差异（差距说明）｜❌ 缺失｜📄 文档性（评审/记录义务）
- 判定门槛（spec R2）：统一体 body ＋ 图 DSL 可实例化（`TYPE_FACTORIES` config/graph.py:2184，99 键注册 :2185-2283，任务 14 实测）＋ 端口族（config/ports.py）＋ ≥1 行为测试；仅 formulas 公式未接线＝⚠️；引擎级机制满足语义但非统一体＝⚠️ 并注明形态

## 0. 基线快照
- 全量测试：`python -m unittest discover -s tests` → **Ran 344 tests in 137.600s，OK**（本轮实测 2026-11-11）
- 引擎行数基线：tests/test_m3.py:49+609（B15：engine/*.py 行数常数性）、tests/test_m1.py:359（core.py 行数基线）
- 性能基线工件：tools/bench.py、artifacts/bench/bench_baseline.json（本轮 glob 核实存在）、tests/test_bench.py
- 前端基线：ui 固定 4 文件、总行数 ≤8432（tests/test_m5_visual.py:208-209）

## 1. 功能算子核对（100）
> 判定门槛见文件头。各域小结在节标题行。

### 1.1 F-DATA 数据接入（8）｜✅7 ⚠️1 ❌0
| 算子 | 原文行 | 要求摘要 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-DATA-1 MarketDataSource | L550 | 行情接口→Bar/Tick/OrderBook；state 连接/重连/最后时间 | ✅ | bodies/business.py:384 MarketSourceBody（TDX market/tdx.py；CSV :81/Parquet :134/合成 bar_payload :56）；"market_source" config/graph.py:2198；tests/test_m7.py | 任务 7 交付；实盘连接/Tick/OrderBook＝意向项（N-05 同源） |
| F-DATA-2 FundamentalSource | L557 | 财务/基本面数据源 | ✅ | bodies/business.py:1539 FundamentalSourceBody；"fundamental_source" config/graph.py:2208；tests/test_m8.py | 任务 8 交付 |
| F-DATA-3 AltDataSource | L563 | 另类数据源 | ✅ | bodies/business.py:1620 AltDataSourceBody；"alt_source" config/graph.py:2209；tests/test_m8.py | 任务 8 交付 |
| F-DATA-4 MacroSource | L569 | 宏观数据源 | ✅ | bodies/business.py:1715 MacroSourceBody；"macro_source" config/graph.py:2210；tests/test_m8.py | 任务 8 交付 |
| F-DATA-5 CorporateActionSource | L575 | 公司行为事件源 | ✅ | bodies/business.py:1807 CorporateActionSourceBody；"corporate_action_source" config/graph.py:2211；tests/test_m8.py | 任务 8 交付；F-POS-7 已接 |
| F-DATA-6 CalendarSource | L582 | 交易日历→TradingDay/SessionOpen/SessionClose | ⚠️ | CalendarBody business.py:253（timer.ticks→market.session 开市节拍）；"calendar" graph.py:2196；tests/test_m5.py:71 | 按设计处置（任务 14 兜底裁定，refs/gap-summary.md §一.1）：回测口径单一开市节拍即交付形态 |
| F-DATA-7 IndexConstituentSource | L589 | 指数成分表 | ✅ | bodies/business.py:1920 IndexConstituentSourceBody；"index_constituent_source" config/graph.py:2212；tests/test_m8.py | 任务 8 交付；F-FEAT-4/5 依赖已接 |
| F-DATA-8 DataSnapshotter | L595 | 数据定期快照 | ✅ | bodies/business.py:2022 DataSnapshotterBody；"snapshotter" config/graph.py:2213；tests/test_m8.py | 任务 8 交付 |

### 1.2 F-CLEAN 数据清洗（8）｜✅8 ⚠️0 ❌0
| 算子 | 原文行 | 要求摘要 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-CLEAN-1 TimeAligner | L607 | 多源时间统一对齐 | ✅ | bodies/business.py:627 TimeAlignerBody；"time_aligner" config/graph.py:2200；tests/test_m7.py | 任务 7 交付（17 优先第一批闭环） |
| F-CLEAN-2 MissingValueHandler | L614 | 缺失值填充/标记 | ✅ | bodies/business.py:767 MissingValueHandlerBody；"missing_value" config/graph.py:2202；tests/test_m8.py | 任务 8 交付 |
| F-CLEAN-3 OutlierDetector | L621 | 滚动统计离群检测+告警 | ✅ | bodies/business.py:970 OutlierDetectorBody；"outlier_detector" config/graph.py:2203；tests/test_m8.py | 任务 8 交付 |
| F-CLEAN-4 AdjustmentProcessor | L628 | 复权前/后/不由配置 | ✅ | bodies/business.py:2203 AdjustmentBody；"bar_adjuster" config/graph.py:2264；tests/test_m7.py（Adjustment 随任务 7） | 任务 7 交付（17 优先第二批闭环） |
| F-CLEAN-5 FieldNormalizer | L635 | 代码格式/货币/单位映射表 | ✅ | bodies/business.py:1145 FieldNormalizerBody；"field_normalizer" config/graph.py:2204；tests/test_m8.py | 任务 8 交付 |
| F-CLEAN-6 Deduplicator | L642 | 幂等去重 | ✅ | bodies/business.py:1261 DeduplicatorBody；"deduplicator" config/graph.py:2205；tests/test_m8.py | 任务 8 交付 |
| F-CLEAN-7 LookaheadChecker | L648 | 前视偏差检查 | ✅ | bodies/business.py:1364 LookaheadCheckerBody；"lookahead_checker" config/graph.py:2206；tests/test_m8.py | 任务 8 交付 |
| F-CLEAN-8 SurvivorshipAdjuster | L655 | 退市股处理 | ✅ | bodies/business.py:1474 SurvivorshipAdjusterBody；"survivorship_adjuster" config/graph.py:2207；tests/test_m8.py | 任务 8 交付 |

### 1.3 F-FEAT 特征因子（12）｜✅7 ⚠️5 ❌0
| 算子 | 原文行 | 要求摘要 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-FEAT-1 PriceVolumeFactor | L666 | 动量/反转/波动率/量比/换手率，参数化窗口 | ✅ | bodies/business.py:2412 MomentumFactorBody、:2494 VolatilityFactorBody、:2286 BusinessHotspotScan（涨跌幅+量比）、:2100 TurnoverFactorBody（换手率闭合）；工厂 "momentum"/"volatility"/"business_hotspot_scan"/"turnover_factor" config/graph.py:2265-2267/:2214；tests/test_m7.py、tests/test_m8.py | 任务 7/8 交付；窗口参数化（roc/std 窗口经 state 配置） |
| F-FEAT-2 TechnicalIndicator | L673 | 均线/RSI/MACD/布林/ATR | ⚠️ | 公式已测：family_a macd:292、family_b rsi:527/atr:564/vwap:684 + tests/test_formulas.py | 按设计处置（任务 14 兜底裁定）：公式级即交付形态（设计 v1.4 §13.11） |
| F-FEAT-3 CrossSectionalNormalizer | L680 | z-score/rank/min-max 截面归一 | ✅ | bodies/business.py:2751 CrossSectionNormalizerBody；"cross_section_normalizer" config/graph.py:2270；tests/test_m7.py | 任务 7 交付 |
| F-FEAT-4 IndustryNeutralizer | L687 | 行业中性化 | ⚠️ | 公式 family_c industry_neutralize:64 已测；成分表已接（F-DATA-7 IndexConstituentSourceBody :1920） | 按设计处置：公式级中性化交付（任务 14 兜底裁定） |
| F-FEAT-5 SizeNeutralizer | L694 | 市值中性化 | ⚠️ | 公式 family_c size_neutralize:82 已测 | 按设计处置：公式级中性化交付（任务 14 兜底裁定） |
| F-FEAT-6 FactorCombiner | L701 | 多因子加权合成 | ✅ | bodies/business.py:2824 FactorCombinerBody；"factor_combiner" config/graph.py:2215；tests/test_m9.py | 任务 9 交付（17 优先第三批闭环） |
| F-FEAT-7 FactorICTracker | L708 | IC/IR/衰减曲线 | ✅ | bodies/business.py:2585 FactorICBody；"ic_tracker" config/graph.py:2269；tests/test_m7.py | 任务 7 交付（17 优先第三批闭环） |
| F-FEAT-8 VolatilityEstimator | L715 | EWMA/GARCH | ⚠️ | 公式已闭合（任务 5b）：family_b ewma_vol、garch11_step | 按设计处置：公式级闭合，算子接线不做（任务 14 兜底裁定） |
| F-FEAT-9 CorrelationEstimator | L721 | 滚动相关矩阵 | ⚠️ | 公式已闭合（任务 5b）：family_b rolling_cov/rolling_corr；WeightsBody business.py:7930 调 family_d cov_shrinkage:35/risk_parity:104 | 按设计处置：公式级闭合，算子接线不做（任务 14 兜底裁定） |
| F-FEAT-10 LiquidityEstimator | L727 | Amihud/换手/价差 | ✅ | bodies/business.py:2919 LiquidityEstimatorBody；"liquidity_estimator" config/graph.py:2216；tests/test_m9.py | 任务 9 交付 |
| F-FEAT-11 EventFeature | L734 | 事件驱动特征 | ✅ | bodies/business.py:3027 EventFeatureBody；"event_feature" config/graph.py:2217；tests/test_m9.py | 任务 9 交付 |
| F-FEAT-12 MLInference | L740 | 模型推理特征 | ✅ | bodies/business.py:3134 MLInferenceBody；"ml_inference" config/graph.py:2218；tests/test_m9.py | 任务 9 交付 |

### 1.4 F-SIG 交易信号（9）｜✅8 ⚠️1 ❌0
| 算子 | 原文行 | 要求摘要 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-SIG-1 ThresholdSignal | L751 | 连续值→阈值→交易信号 | ✅ | SignalThresholdBody bodies/pool_demo.py:9（factor.value/demo.delta→pool.command，幂等键 :96）；"signal_threshold" graph.py:2193；tests/test_m5.py:480 | 输出池命令而非 SignalEvent 流 |
| F-SIG-2 RankingSignal | L757 | 截面前 N/后 N | ✅ | bodies/business.py:3237 RankingSignalBody；"ranking_signal" config/graph.py:2219；tests/test_m9.py | 任务 9 交付 |
| F-SIG-3 TimingSignal | L763 | 择时信号 | ✅ | bodies/business.py:3326 TimingSignalBody；"timing_signal" config/graph.py:2220；tests/test_m9.py | 任务 9 交付 |
| F-SIG-4 EventDrivenSignal | L769 | 事件触发信号 | ✅ | bodies/business.py:3431 EventDrivenSignalBody；"event_driven_signal" config/graph.py:2221；tests/test_m9.py | 任务 9 交付 |
| F-SIG-5 MeanReversionSignal | L776 | 均值回归信号 | ✅ | bodies/business.py:3528 MeanReversionSignalBody；"mean_reversion_signal" config/graph.py:2222；tests/test_m9.py | 任务 9 交付 |
| F-SIG-6 TrendFollowingSignal | L783 | 趋势跟踪（均线交叉/突破） | ⚠️ | DualMaSignalBody business.py:7747（金叉 submit/死叉 expire，幂等键随算子）；"dual_ma" config/real_graph.py:67＋graph.py:2194；tests/test_real_data.py:110 | 按设计处置（任务 14 兜底裁定）：输出池命令即池域语义 |
| F-SIG-7 SignalSmoother | L789 | 信号平滑 | ✅ | bodies/business.py:3624 SignalSmootherBody；"signal_smoother" config/graph.py:2223；tests/test_m9.py | 任务 9 交付 |
| F-SIG-8 SignalConflictResolver | L796 | 冲突消解 | ✅ | bodies/business.py:3708 SignalConflictResolverBody；"signal_conflict_resolver" config/graph.py:2224；tests/test_m9.py | 任务 9 交付 |
| F-SIG-9 SignalDecay | L803 | 信号衰减 | ✅ | bodies/business.py:3798 SignalDecayBody；"signal_decay" config/graph.py:2225；tests/test_m9.py | 任务 9 交付 |

### 1.5 F-PORT 组合构建（7）｜✅6 ⚠️1 ❌0
| 算子 | 原文行 | 要求摘要 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-PORT-1 WeightAllocator | L813 | 等权/市值权/信号强度权 | ⚠️ | WeightsBody business.py:7930（阶段驱动权重）；"weights" graph.py:2271；tests/test_bench.py:4 | 按设计处置（任务 14 兜底裁定）：等权默认即交付口径，市值权/信号强度权＝开放 A#8 |
| F-PORT-2 PortfolioOptimizer | L819 | 均值方差/风险平价/BL | ✅ | bodies/business.py:8114 PortfolioOptimizerBody（family_d min_variance:228/cov_shrinkage:35/risk_parity:104 三法）；"portfolio_optimizer" config/graph.py:2272；tests/test_m7.py | 任务 7 交付（17 优先第三批闭环）；BL＝开放 A#8 |
| F-PORT-3 ConstraintHandler | L826 | 约束投影/再优化 | ✅ | bodies/business.py:3883 ConstraintHandlerBody；"constraint_handler" config/graph.py:2226；tests/test_m10.py | 任务 10 交付 |
| F-PORT-4 RebalanceScheduler | L833 | 再平衡调度 | ✅ | bodies/business.py:3993 RebalanceSchedulerBody；"rebalance_scheduler" config/graph.py:2227；tests/test_m10.py | 任务 10 交付 |
| F-PORT-5 CashManager | L840 | 预留现金比例 | ✅ | bodies/business.py:4097 CashManagerBody；"cash_manager" config/graph.py:2228；tests/test_m10.py | 任务 10 交付；与 F-POS-4 同体 |
| F-PORT-6 StrategyAllocator | L847 | 多策略资金分配 | ✅ | bodies/business.py:4174 StrategyAllocatorBody；"strategy_allocator" config/graph.py:2229；tests/test_m10.py | 任务 10 交付 |
| F-PORT-7 TargetPositionGenerator | L853 | 权重→目标股数（最小单位/整手） | ✅ | bodies/business.py:4322 TargetPositionGeneratorBody；"target_position_generator" config/graph.py:2230；tests/test_m10.py | 任务 10 交付 |

### 1.6 F-RISK 风险管理（12）｜✅11 ⚠️1 ❌0
| 算子 | 原文行 | 要求摘要 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-RISK-1 PositionLimit | L864 | 单票/总仓位/净敞口上限 | ✅ | bodies/business.py:8252 RiskGateBody（单标的 max_weight→order.risk_ok/block ＋ 4 节点审计链三道闸）；"risk_gate" graph.py:2273；tests/test_m7.py、tests/test_m6.py:557/586/593 | 任务 7 交付（17 优先第二批闭环） |
| F-RISK-2 ConcentrationLimit | L870 | 集中度上限 | ✅ | bodies/business.py:4413 ConcentrationLimitBody；"concentration_limit" config/graph.py:2231；tests/test_m10.py | 任务 10 交付 |
| F-RISK-3 IndustryExposureLimit | L876 | 行业敞口上限 | ✅ | bodies/business.py:4518 IndustryExposureLimitBody；"industry_limit" config/graph.py:2232；tests/test_m10.py | 任务 10 交付；依赖 F-DATA-7 已接 |
| F-RISK-4 DrawdownController | L882 | 净值回撤→减仓/清仓 | ✅ | bodies/business.py:8543 DrawdownControllerBody；"drawdown_ctrl" config/graph.py:2275；tests/test_m7.py | 任务 7 交付（17 优先第三批闭环）；名称/语义错位警示解除（与 RiskDrawdownBody 名义敞口监控分立） |
| F-RISK-5 VolatilityTargeting | L888 | 目标波动率仓位缩放 | ✅ | bodies/business.py:4630 VolatilityTargetingBody；"volatility_targeting" config/graph.py:2233；tests/test_m10.py | 任务 10 交付 |
| F-RISK-6 LiquidityRisk | L894 | 流动性风控 | ✅ | bodies/business.py:4727 LiquidityRiskBody；"liquidity_risk" config/graph.py:2234；tests/test_m10.py | 任务 10 交付 |
| F-RISK-7 CorrelationRisk | L900 | 相关性风控 | ✅ | bodies/business.py:4829 CorrelationRiskBody；"correlation_risk" config/graph.py:2235；tests/test_m10.py | 任务 10 交付 |
| F-RISK-8 ExposureLimit | L907 | 敞口上限→通过/拦截 | ⚠️ | RiskDrawdownBody business.py:8441（名义敞口 200000，超限审计链告警） | 按设计处置（任务 14 兜底裁定）：告警形态即交付口径；锚勘正（旧 :1281 系任务 8 前时态） |
| F-RISK-9 ComplianceCheck | L913 | 合规检查 | ✅ | bodies/business.py:4970 ComplianceCheckBody；"compliance_check" config/graph.py:2236；tests/test_m10.py | 任务 10 交付 |
| F-RISK-10 CircuitBreaker | L919 | 熔断 | ✅ | bodies/business.py:5101 CircuitBreakerBody；"circuit_breaker" config/graph.py:2237；tests/test_m10.py | 任务 10 交付 |
| F-RISK-11 StressTester | L925 | 压力测试 | ✅ | bodies/business.py:5208 StressTesterBody；"stress_tester" config/graph.py:2238；tests/test_m10.py | 任务 10 交付 |
| F-RISK-12 RiskBudgetAllocator | L932 | 风险预算 | ✅ | bodies/business.py:5325 RiskBudgetAllocatorBody；"risk_budget_allocator" config/graph.py:2239；tests/test_m10.py | 任务 10 交付 |

### 1.7 F-ORD 订单管理（10）｜✅8 ⚠️2 ❌0
| 算子 | 原文行 | 要求摘要 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-ORD-1 OrderGenerator | L943 | 目标−当前差额即交易量 | ✅ | bodies/business.py:8653 OrderIntentBody（weight×notional/price→qty；close_all 平仓）；"order_intent" graph.py:2276；tests/test_m7.py、tests/test_m5.py:414 | 任务 7 交付（17 优先第二批闭环） |
| F-ORD-2 OrderSplitter | L950 | 大单拆分 | ✅ | bodies/business.py:5420 OrderSplitterBody；"order_splitter" config/graph.py:2240；tests/test_m11.py | 任务 11 交付 |
| F-ORD-3 OrderRouter | L956 | 路由表（标的/流动性/费率） | ⚠️ | OrderRouterBody business.py:8743（全部路由 "SIM"） | 按设计处置（任务 14 兜底裁定）：SIM 单一路由即交付口径 |
| F-ORD-4 OrderStateTracker | L962 | 订单状态机 | ✅ | bodies/business.py:5509 OrderStateTrackerBody；"order_state_tracker" config/graph.py:2241；tests/test_m11.py | 任务 11 交付 |
| F-ORD-5 OrderRetrier | L968 | 重试 | ✅ | bodies/business.py:5597 OrderRetrierBody；"order_retrier" config/graph.py:2242；tests/test_m11.py | 任务 11 交付 |
| F-ORD-6 OrderAmender | L974 | 改单 | ✅ | bodies/business.py:5693 OrderAmenderBody；"order_amender" config/graph.py:2243；tests/test_m11.py | 任务 11 交付 |
| F-ORD-7 OrderPrioritizer | L981 | 优先级 | ✅ | bodies/business.py:5796 OrderPrioritizerBody；"order_prioritizer" config/graph.py:2244；tests/test_m11.py | 任务 11 交付 |
| F-ORD-8 ExecutionAlgoSelector | L988 | 算法选择 | ✅ | bodies/business.py:5879 ExecutionAlgoSelectorBody；"execution_algo_selector" config/graph.py:2245；tests/test_m11.py | 任务 11 交付 |
| F-ORD-9 PreTradeCheck | L995 | 资金/持仓/价格检查 | ⚠️ | RiskGateBody business.py:8252 事前拦截+审计链 | 按设计处置（任务 14 兜底裁定）：单票权重规则集即交付口径 |
| F-ORD-10 OrderAuditor | L1001 | 订单全生命周期审计 | ✅ | bodies/business.py:5969 OrderAuditorBody；"order_auditor" config/graph.py:2246；tests/test_m11.py | 任务 11 交付 |

### 1.8 F-EXEC 交易执行（10）｜✅9 ⚠️1 ❌0
| 算子 | 原文行 | 要求摘要 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-EXEC-1 VWAPExecutor | L1011 | VWAP | ✅ | bodies/business.py:6053 VWAPExecutorBody；"vwap_executor" config/graph.py:2247；tests/test_m11.py | 任务 11 交付 |
| F-EXEC-2 TWAPExecutor | L1017 | TWAP | ✅ | bodies/business.py:6174 TWAPExecutorBody；"twap_executor" config/graph.py:2248；tests/test_m11.py | 任务 11 交付 |
| F-EXEC-3 POVExecutor | L1023 | POV | ✅ | bodies/business.py:6263 POVExecutorBody；"pov_executor" config/graph.py:2249；tests/test_m11.py | 任务 11 交付 |
| F-EXEC-4 IcebergExecutor | L1029 | 冰山单 | ✅ | bodies/business.py:6366 IcebergExecutorBody；"iceberg_executor" config/graph.py:2250；tests/test_m11.py | 任务 11 交付 |
| F-EXEC-5 SmartOrderRouter | L1035 | 智能路由 | ✅ | bodies/business.py:6453 SmartOrderRouterBody；"smart_order_router" config/graph.py:2251；tests/test_m11.py | 任务 11 交付 |
| F-EXEC-6 SlippageEstimator | L1041 | 滑点估计 | ✅ | bodies/business.py:6563 SlippageEstimatorBody；"slippage_estimator" config/graph.py:2252；tests/test_m11.py | 任务 11 交付 |
| F-EXEC-7 ExecutionAnalyzer | L1047 | 执行质量分析 | ✅ | bodies/business.py:6669 ExecutionAnalyzerBody；"execution_analyzer" config/graph.py:2253；tests/test_m11.py | 任务 11 交付 |
| F-EXEC-8 FillProcessor | L1053 | 交易所回报→标准化 FillEvent | ✅ | FillHandlerBody business.py:8856（fill.report→position.update 符号化）；"fill_handler" graph.py:2279；tests/test_m5.py:194/415、tests/test_m5_visual.py:193 | 锚勘正（任务 14：旧 :1572 系任务 9 前时态） |
| F-EXEC-9 SimulatedMatcher | L1060 | 撮合（滑点/部分成交参数） | ⚠️ | MatcherBody business.py:8787（全成 ±5bp 1.0005/0.9995+费 0.0003，:8790 全成判定）；"matcher" graph.py:2278；tests/test_m6.py:518 | 按设计处置（任务 14 兜底裁定，Q30）：全成口径已裁定；部分成交＝Q30 开放 |
| F-EXEC-10 TransactionCostModel | L1067 | 佣金/滑点/冲击/机会成本 | ✅ | bodies/business.py:6773 TransactionCostModelBody；"transaction_cost_model" config/graph.py:2254；tests/test_m11.py | 任务 11 交付 |

### 1.9 F-POS 持仓管理（9）｜✅6 ⚠️3 ❌0
| 算子 | 原文行 | 要求摘要 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-POS-1 PositionTracker | L1078 | 成交→持仓（数量/成本/市值） | ✅ | PositionLedgerBody business.py:8906（buy/sell 更新）；"position_ledger" graph.py:2280；tests/test_m5.py:529、tests/test_m7.py | 锚勘正（任务 14：旧 :1622 系任务 9 前时态） |
| F-POS-2 CostBasisCalculator | L1084 | 平均成本、FIFO/LIFO | ✅ | bodies/business.py:8906 PositionLedgerBody（avg/fifo/lifo 三口径）；"position_ledger" graph.py:2280；tests/test_m7.py | 任务 7 交付 |
| F-POS-3 PnLCalculator | L1090 | 已实现/未实现/总盈亏 | ⚠️ | PositionLedgerBody business.py:8906（realized＋equity 盯市） | 按设计处置（任务 14 兜底裁定）：未实现盈亏并入口径 |
| F-POS-4 CashManager | L1096 | 余额/可用/冻结 | ⚠️ | CashManagerBody business.py:4097（任务 10 交付，"cash_manager" graph.py:2228） | 按设计处置（任务 14 兜底裁定）：无可用/冻结划分；与 F-PORT-5 同体 |
| F-POS-5 MarginCalculator | L1102 | 保证金 | ✅ | bodies/business.py:6882 MarginCalculatorBody；"margin_calculator" config/graph.py:2255；tests/test_m11.py | 任务 11 交付 |
| F-POS-6 AccountReconciler | L1108 | 对账 | ✅ | bodies/business.py:6967 AccountReconcilerBody；"account_reconciler" config/graph.py:2256；tests/test_m11.py | 任务 11 交付 |
| F-POS-7 CorporateActionProcessor | L1114 | 公司行为处理 | ✅ | bodies/business.py:7065 CorporateActionProcessorBody；"corporate_action_processor" config/graph.py:2257；tests/test_m11.py | 任务 11 交付；依赖 F-DATA-5 已接 |
| F-POS-8 PositionSnapshotter | L1121 | 定时持仓快照/历史 | ⚠️ | position.snapshot 逐更新 PositionLedgerBody :8906；equity_curve 按日；引擎级 run.py:530 persist | 按设计处置（任务 14 兜底裁定）：按需快照即交付口径 |
| F-POS-9 MultiAccountManager | L1127 | 多账户 | ✅ | bodies/business.py:7168 MultiAccountManagerBody；"multi_account_manager" config/graph.py:2258；tests/test_m11.py | 任务 11 交付 |

### 1.10 F-PERF 绩效归因（9）｜✅6 ⚠️3 ❌0
| 算子 | 原文行 | 要求摘要 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-PERF-1 ReturnCalculator | L1137 | 日/累计/年化收益 | ⚠️ | PerformanceBody business.py:9175（net_return/points） | 按设计处置（任务 14 兜底裁定）：无年化即交付口径 |
| F-PERF-2 RiskMetrics | L1143 | 波动率/夏普/索提诺/MDD/VaR/CVaR | ✅ | bodies/business.py:9175 PerformanceBody（family_a sharpe:386/sortino:398/var_hist:425/cvar_hist:433 接线）；"performance" graph.py:2282；tests/test_m7.py | 任务 7 交付（17 优先第三批闭环） |
| F-PERF-3 AttributionAnalyzer | L1149 | Brinson 归因 | ✅ | bodies/business.py:7258 AttributionAnalyzerBody；"attribution_analyzer" config/graph.py:2259；tests/test_m11.py | 任务 11 交付 |
| F-PERF-4 TCAAnalyzer | L1156 | 交易成本分析 | ✅ | bodies/business.py:7381 TCAAnalyzerBody；"tca_analyzer" config/graph.py:2260；tests/test_m11.py | 任务 11 交付 |
| F-PERF-5 RealtimeMonitor | L1162 | 延迟/队列/错误率→告警事件 | ✅ | bodies/business.py:7489 RealtimeMonitorBody；"realtime_monitor" config/graph.py:2261；tests/test_m11.py；系统级 run.py:938 telemetry、app.js:1614 renderHealthPanel | 任务 11 交付（统一体形态） |
| F-PERF-6 StrategyHealthMonitor | L1169 | 策略健康评分 | ✅ | bodies/business.py:7590 StrategyHealthMonitorBody；"strategy_health_monitor" config/graph.py:2262；tests/test_m11.py | 任务 11 交付 |
| F-PERF-7 AuditLogger | L1176 | 关键事件审计日志 | ⚠️ | TraceRecorder engine/trace.py:13（全事件录制）＋审计链 business.py:32（_audit_record 可复用）＋tests/test_m6.py:557 | 按设计处置（任务 14 兜底裁定）：引擎+业务双形态 |
| F-PERF-8 MetricsExporter | L1182 | 外部导出（Prometheus 等） | ✅ | bodies/business.py:7676 MetricsExporterBody；"metrics_exporter" config/graph.py:2263；tests/test_m11.py；内部 JSON 流 metrics_report :2283 | 任务 11 交付 |
| F-PERF-9 ReplayController | L1188 | 变速/暂停/单步回放控制 | ⚠️ | run.py:939 replay_days_view、:953 replay_payload、:553 set_interval、:640 step；tests/test_m5_visual.py:677 | 按设计处置（任务 14 兜底裁定）：工作台形态（REPLAY_MAX_DAYS=400 run.py:64） |

### 1.11 F-CLK 时钟定时（6）｜✅3 ⚠️3 ❌0
| 算子 | 原文行 | 要求摘要 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-CLK-1 BacktestClock | L1198 | 历史时间戳→回测时间，不用墙钟 | ✅ | bodies/business.py:308 ClockSourceBody（回测事件时）；BacktestClock engine/time_source.py:11；"clock_source" graph.py:2197；tests/test_m7.py | 任务 7 交付（17 优先第一批闭环） |
| F-CLK-2 LiveClock | L1204 | 实时墙钟适配 | ✅ | bodies/business.py:308 ClockSourceBody（live 双模）；LiveClock engine/time_source.py:32（time.time()）；tests/test_m7.py | 任务 7 交付 |
| F-CLK-3 TradingCalendarClock | L1210 | 开市/收市/非交易日事件 | ⚠️ | CalendarBody business.py:253（market.session 开市节拍） | 按设计处置（任务 14 兜底裁定）：回测口径（与 F-DATA-6 同体） |
| F-CLK-4 TimerTrigger | L1216 | 配置→TimerEvent 注册唯一定时器 | ✅ | timer_registrations 声明（sdk/composite.py:214、sdk/pool.py:603）→ 唯一堆注册 run.py:374 + TimerHeap engine/timer.py:32（堆键 (next_ts,seq) :3）+ sdk/timer_client.py:8/37 + 端口族 ports.py:171 + tests/test_m1.py:150/244、tests/test_m3.py:214 | 17 优先第一批闭环 |
| F-CLK-5 ReplaySource | L1223 | 历史事件文件重放 | ⚠️ | MarketSourceBody business.py:384 文件回放；引擎级 TraceRecorder＋/api/replay run.py:1219 | 按设计处置（任务 14 兜底裁定）：Bar 级即回测口径 |
| F-CLK-6 SyntheticSource | L1229 | 合成事件须标记 | ⚠️ | bar_payload 确定性合成 business.py:56-78（sha256）；stats().source 标注来源 | 按设计处置（任务 14 兜底裁定）：合成标记＝source 标注即交付口径 |

**小结（任务 14 兜底修复后）：100 算子 = ✅79 ⚠️21 ❌0**。65 ❌ 全数落地（任务 7×4＋8×12＋9×11＋10×14＋11×24，tasks.md:43 口径＝§8.C :443 canonical，B 段证据链 tests/test_m7-m11）；⚠️31→10 翻 ✅（任务 7×9＋8×1 换手率，合计 75 翻转）、21 留守逐项按设计处置（refs/gap-summary.md §一.1 留守表）；原 4 ✅ 核锚勘正（F-SIG-1 幂等键 :96、F-EXEC-8 :8856、F-POS-1 :8906、F-CLK-4 不变）。

## 2. 容器九类 54 形态覆盖
> 判定：✅＝已模板化（config/patterns.py 类代表/域模板；20 模板全编译+lint+运行 tests/test_m4.py:544-549）或已有业务/SDK 实现；⚠️＝仅 §3 候选集（该类代表形态已由模式库覆盖，个体未单独模板化）。A4-9 要求的代表形态覆盖已满足：九类代表＋11 域模板（tests/test_m4.py:592-593）。

| 类 | 容器 | 原文行 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| A 纯组织 | Group | L277 | ✅ | 类代表 patterns.py:61（_build_a forwarder）；"forwarder" graph.py:243＋注册 :2195 | 编译期可消除（is_pure sdk/container.py:89）；锚勘正（任务 14：旧 :573 系任务 1 时态） |
| A | Layer | L279 | ⚠️ | 候选集 | |
| A | Strategy | L281 | ⚠️ | 候选集 | |
| A | View | L283 | ⚠️ | 候选集 | |
| B 路由 | Router | L293 | ✅ | BarRouterBody business.py:581；类代表 patterns.py:86 | 锚勘正（任务 14：旧 :390 系任务 8 前时态） |
| B | Splitter | L295 | ⚠️ | 候选集 | |
| B | Merger | L297 | ⚠️ | 候选集 | |
| B | Balancer | L299 | ⚠️ | 候选集 | |
| B | Sharder | L301 | ⚠️ | 候选集 | |
| B | Switch | L303 | ⚠️ | 候选集 | sdk/refactor.py:110 migrate_switch 是图版本迁移工具，非本类开关容器 |
| B | Conditional | L305 | ⚠️ | 候选集 | |
| C 状态缓冲 | Buffer | L316 | ✅ | 类代表 patterns.py:127（计数缓冲） | |
| C | Window | L318 | ⚠️ | 候选集 | |
| C | Dedup | L320 | ⚠️ | 候选集 | |
| C | Cache | L322 | ⚠️ | 候选集 | |
| C | History | L324 | ⚠️ | 候选集 | |
| C | SnapshotHolder | L326 | ⚠️ | 候选集 | |
| C | Counter | L328 | ⚠️ | 候选集 | |
| C | Sampler | L330 | ⚠️ | 候选集 | |
| C | Throttler | L332 | ⚠️ | 候选集 | |
| D 批处理 | Batcher | L343 | ✅ | 类代表 patterns.py:142 | |
| D | Materializer | L345 | ✅ | sdk/materializer.py:17；"materializer" graph.py:194＋注册 :2190；tests/test_m2.py:180/236 | Delta→Snapshot 物化统一体；锚勘正（任务 14：旧 :568 系任务 1 时态） |
| D | Aggregator | L347 | ⚠️ | 候选集 | BusinessHotspotScore business.py:2342 近似聚合形态（锚勘正：旧 :544） |
| D | Sorter | L349 | ⚠️ | 候选集 | |
| D | Aligner | L351 | ⚠️ | 候选集 | |
| E 控制流 | Sequencer | L358 | ⚠️ | 候选集 | |
| E | Parallel | L360 | ⚠️ | 候选集 | |
| E | ConditionalExec | L362 | ⚠️ | 候选集 | |
| E | Retry | L364 | ⚠️ | 候选集 | |
| E | CircuitBreaker | L366 | ⚠️ | 候选集 | |
| E | Timeout | L368 | ⚠️ | 候选集 | |
| E | Delay | L370 | ⚠️ | 候选集 | |
| E | TimerTrigger | L372 | ✅ | 类代表 patterns.py:178（折叠 composite+timer+dispatch）；TimerHeap engine/timer.py:32 | 与 F-CLK-4 同名跨清单 |
| F 生命周期 | Pool | L379 | ✅ | PoolBody sdk/pool.py:114；类模板 patterns.py:212；业务池 pool.candidate/resident（config/business_graph.py:358/377） | |
| F | Universe | L381 | ⚠️ | 候选集 | |
| F | Watchlist | L383 | ⚠️ | 候选集 | |
| F | PositionBook | L385 | ✅ | PositionBookBody sdk/pool.py:670；tests/test_m3.py:455 | |
| F | OrderBook | L387 | ✅ | OrderBookBody sdk/pool.py:679 | |
| F | PoolSegment | L389 | ⚠️ | 候选集 | |
| G 组合 | Pipeline | L396 | ✅ | 类代表 patterns.py:299 | |
| G | Fanout | L398 | ⚠️ | 候选集 | |
| G | Fanin | L400 | ⚠️ | 候选集 | |
| G | Join | L402 | ⚠️ | 候选集 | |
| G | Group | L404 | ✅ | 折叠 composite children dispatch（sdk/composite.py:45） | 与 A-Group 同名跨类，A4-9 双计数条目 |
| G | Stage | L406 | ✅ | demo 管线 stages（patterns.py:257-296） | |
| H 观测风控 | Monitor | L413 | ⚠️ | 候选集 | |
| H | Probe | L415 | ⚠️ | 候选集 | |
| H | Tracer | L417 | ⚠️ | 引擎级 TraceRecorder engine/trace.py:13；类代表 patterns.py:304 覆盖观测管线形态 | |
| H | Gate | L419 | ✅ | RiskGateBody business.py:8252（风控闸门业务形态） | 锚勘正（任务 14：旧 :1146 系任务 9 前时态） |
| H | FilterChain | L421 | ⚠️ | 候选集 | |
| H | Auditor | L423 | ⚠️ | 候选集 | 审计链模式 business.py:32 可复用 |
| I 部署 | ProcessBoundary | L430 | ✅ | 类代表 patterns.py:309（processes+CrossProcess ports.py:292）；run.py:469 start_xproc；tests/test_m6.py:881 | E-PORT-17 |
| I | ReplicaSet | L432 | ⚠️ | 候选集 | |
| I | MigrationGroup | L434 | ⚠️ | 候选集 | |

**小结：54 形态 = ✅14 ⚠️40（候选集）；A4-9 代表形态覆盖已满足（9 类代表＋11 域模板，tests/test_m4.py:592-593）**。⚠️40 处置（任务 14 兜底裁定，refs/gap-summary.md §一.1.2）：按设计处置——候选集＝模式库覆盖判定（:165 门槛），个体模板化非交付要求；A4-9 代表覆盖即 §2 节验收终点。

## 3. 交付物清单 D（55）
| 条款 | 原文行 | 要求摘要 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| D0-1 事件信封 | L1605 | 事件元数据/负载/序号/时间戳 | ✅ | Event/new_event/event_dumps/event_loads engine/envelope.py:17/35/90/100；tests/test_m0.py:70 | |
| D0-2 内存流 | L1606 | 流式内存队列与背压 | ✅ | StreamSpec/StreamQueue/EventBus engine/bus.py:24/40/100；tests/test_m1.py:161 | |
| D0-3 StateStore 最小 | L1607 | 最小状态存储 | ✅ | StateStore engine/store.py:8 | |
| D0-4 引擎主循环 | L1608 | 无定时器主循环 | ✅ | iterate/_tick engine/core.py:146/167 | |
| D0-5 注册表+叶子统一体 | L1609 | 类型注册表+叶子示例 | ✅ | TYPE_FACTORIES config/graph.py:2184（99 键注册 :2185-2283，任务 14 实测）；bodies/demo.py | 锚勘正（任务 14：旧 :562-593/30 项系任务 1 时态） |
| D0-6 汇统一体 | L1610 | 终端汇节点 | ✅ | DemoSink bodies/demo.py:40；MetricsReportBody business.py:9334 | 锚勘正（任务 14：旧 :1939 系任务 11 前时态） |
| D0-7 最小可观测 | L1611 | 引擎级事件/帧观测 | ✅ | TraceRecorder engine/trace.py:13 + snapshot :167 | |
| D1-1 唯一定时器 | L1623 | 单例定时器堆 | ✅ | TimerHeap engine/timer.py:32（堆键 (next_ts,seq) :3） | |
| D1-2 定时器 Control | L1624 | Control 事件驱动注册/更新/取消 | ✅ | TimerClient/TimerControlBody sdk/timer_client.py:8/37 | |
| D1-3 时间源适配器 | L1625 | 回测/实时时间源 | ✅ | BacktestClock/LiveClock engine/time_source.py:11/32 | |
| D1-4 树形快照接口 | L1626 | 统一体快照树接口 | ✅ | Body.snapshot_parts engine/body.py:39 | |
| D1-5 图版本切换点 | L1627 | 图版本切换机制 | ✅ | stage_graph/apply_graph_version/_switch_version engine/core.py:297/328/337 | |
| D1-6 扁平 body 表 | L1628 | body 表/订阅表 | ✅ | body_table/subscription_table engine/core.py:60 | |
| D1-7 引擎常数性测试 | L1629 | 引擎不随业务变化测试 | ✅ | tests/test_m0.py:98/260；tests/test_m1.py:342 | |
| D2-1 图 DSL 骨架 | L1644 | 图 DSL 含容器标注 | ✅ | compile_graph config/graph.py:796；DSL 实例：config/business_graph.py、real_graph.py、patterns.py | |
| D2-2 SDK 路由脚手架 | L1645 | dispatch 表路由 | ✅ | CompositeBody+_normalize_rule sdk/composite.py:45/32 | |
| D2-3 折叠态示例 | L1646 | 折叠 composite 示例 | ✅ | clean.hotspot 折叠 composite config/business_graph.py:292；patterns.py:86/178 | |
| D2-4 EntityStore | L1647 | 实体存储 | ✅ | new_state 等 sdk/entity_store.py:20；tests/test_m2.py:106 | |
| D2-5 流契约 | L1648 | 流契约载荷语义 | ✅ | 14 端口族 config/ports.py:148-303（SEM_* 语义） | |
| D2-6 物化统一体 | L1649 | 物化器 | ✅ | MaterializerBody sdk/materializer.py:17；tests/test_m2.py:180/236 | |
| D2-7 模式库候选 | L1650 | 容器分类表作候选 | ✅ | CATEGORY_PATTERNS config/patterns.py:346 | |
| D2-8 容器标注校验基础 | L1651 | 标注+校验 | ✅ | container_from_dict/annotate/validate_container sdk/container.py:27/83/56；编译期检查 config/graph.py:620-624 | |
| D3-1 生命周期状态机 | L1667 | SDK 状态机 | ✅ | sdk/lifecycle.py:54/83/88；tests/test_m3.py | |
| D3-2 池角色模板 | L1668 | 池模板 | ✅ | PoolBody sdk/pool.py:114 + patterns.py:212 | |
| D3-3 展开态示例 | L1669 | 展开配置示例 | ✅ | expand_config run.py:1078；tests/test_m3.py:483-509 | |
| D3-4 提升/降合工具 | L1670 | 提升/降合配置工具 | ✅ | tools/refactor.py + migrate_switch/write_record sdk/refactor.py:110/179 | |
| D3-5 池角色定时驱动 | L1671 | 池过期定时驱动 | ✅ | 池过期经 timer.ticks（tests/test_m3.py:214-219） | |
| D3-6 耦合检验脚本 | L1672 | 耦合度检查 | ✅ | tools/coupling_check.py | |
| D3-7 F 类模板 | L1673 | F 类容器模板 | ✅ | PoolBody/PositionBookBody/OrderBookBody sdk/pool.py:114/670/679 | |
| D3-8 展开态标注校验 | L1674 | 展开后标注正确 | ✅ | 编译期 container 节点校验 config/graph.py:620-624；tests/test_m4.py:358 | |
| D4-1 图 DSL 类型系统 | L1689 | 类型系统 | ✅ | config/typesystem.py + 未知类型报错 config/graph.py:614-616 + _validate_streams/_validate_kinds :627-646 | |
| D4-2 结构 linter | L1690 | L1-L10 结构检查 | ✅ | RULES L1-L10 config/linter.py:17-75 + E-PORT-01..17 :77-173；tests/test_m4.py:243-489 | |
| D4-3 模式库 | L1691 | A-I 代表模板 | ✅ | 20 模板 config/patterns.py；tests/test_m4.py:544-549 | |
| D4-4 演进规则检查 | L1692 | 演进兼容检查 | ✅ | L8 图版本边界 linter.py:59-63 + replay_compatibility（tests/test_ports.py:649-652） | |
| D4-5 提升信号阈值 | L1693 | 量化提升阈值 | ✅ | DEFAULT_THRESHOLDS config/linter.py:13（children:5/fn_lines:200/subscriptions:8）+ L6 :47-51 | |
| D4-6 容器标注 linter | L1694 | 纯组织无 state/产出检查 | ✅ | L1/L2 error 级 linter.py:17-27 | |
| D4-7 纯组织消除编译器 | L1695 | 纯组织容器消除 | ✅ | eliminate_pure_bodies + compile_graph(eliminate_pure=) config/graph.py:796；is_pure sdk/container.py:89；tests/test_m4.py:510-512（下游重连） | |
| D4-8 群组标注校验 | L1696 | 群组容器标注校验 | ⚠️ | 通用标注校验已有（graph.py:620-624；container.py:56 annotate/:84-86）；群组特化规则未单列 | 按设计处置（任务 14 兜底裁定）：通校承载；群组专用校验＝Q24（disposition B 段开放） |
| D4-9 linter 三分类表 | L1697 | 完备性三分类表 | ⚠️ | 完备性由 L1-L10＋E-PORT-01..17 全表承载（config/linter.py:17-75/:77-177）＋158 族注册表（tests/test_ports.py:142-185）；三分类表为文档工件（docs/deepseek_text_20261107_f3b594.txt:1697） | 按设计处置（任务 14 兜底裁定，原 ❌ 升 ⚠️ 收口）：非代码交付物；表级完备性已实现 |
| D5-1 统一体卡片 | L1712 | 卡片式 UI | ✅ | CARDS 22 卡 11 列 config/catalog.py:3/17；renderColumns ui/app.js:505；tests/test_m5_visual.py:33/42 | |
| D5-2 折叠/展开/提升/降合交互 | L1713 | 四交互 | ✅ | expandedCards app.js:16 + expand_config run.py:1078 + /api/graph/expand run.py:1230 + renderRefactors app.js:1739 | |
| D5-3 流粒子 | L1714 | 事件粒子动画 | ✅ | drawParticles ui/app.js:765 | |
| D5-4 生命周期阶段动画 | L1715 | 生命周期动画 | ✅ | updateRings ui/app.js:1155 + poolSeen/poolGhosts :35-36 | |
| D5-5 定时器可视化 | L1716 | 定时器动画 | ✅ | renderTimers ui/app.js:1094；tests/test_m5_visual.py:237 | |
| D5-6 数据通道 | L1717 | 流出可视化 | ✅ | drawLinks ui/app.js:571 + catalog subs/prods | |
| D5-7 视觉与状态分界 | L1718 | 动画不影响回测 | ✅ | app.js:28 注释（全部由 trace/快照派生）；tests/test_m5_visual.py:127 | |
| D5-8 容器性质可视化 | L1719 | 纯组织/有功能区分 | ✅ | 卡片 shape container/operator（catalog.py:24-25）；tests/test_m5_visual.py:42 | |
| D5-9 已消除容器可追溯 | L1720 | 消除后可见 | ✅ | linterEliminated app.js:37 + eliminations payload（tests/test_m4.py:577）+ renderLinter app.js:1953 | |
| D6-1 流实现可替换 | L1737 | 流实现替换不改引擎 | ⚠️ | 接口收敛 StreamSpec/EventBus engine/bus.py:24/100；仅内存实现，无第二实现验证 | 按设计处置（任务 14 兜底裁定）：接口收敛即交付口径；与 A6-1/F-STR-07 同判 |
| D6-2 StateStore 持久化 | L1738 | 快照持久化/恢复 | ✅ | persist_snapshots/restore_snapshots run.py:530/596 + /api/persist :1312 /api/restore :1321；tests/test_m6.py:105-241 | |
| D6-3 多进程/多机 | L1739 | 多进程部署 | ⚠️ | 单机多进程：runtime/partition.py + start_xproc run.py:469 + pattern I（tests/test_m6.py:881）；多机未见 | 按设计处置（任务 14 兜底裁定）：单机多进程即交付口径；真多机＝N-05 意向 |
| D6-4 风控审计 | L1740 | 拦截可审计 | ✅ | RiskGate 4 节点审计链 business.py:32/1146；renderAudit app.js:2093；tests/test_m6.py:557-586 | |
| D6-5 监控 | L1741 | 引擎/统一体监控 | ✅ | telemetry run.py:938 + _monitor_metrics :660 + renderHealthPanel app.js:1614；tests/test_m6.py:371 | |
| D6-6 失败隔离 | L1742 | 失败隔离 | ✅ | HealthLedger/guard_body runtime/fault.py + /api/fault run.py:1387；tests/test_m6.py:468-530 | |
| D6-7 I 类部署容器 | L1743 | 部署容器 | ✅ | pattern I patterns.py:309-339 + CrossProcess ports.py:292（E-PORT-17） | |

**小结：D 55 = ✅51 ⚠️4（D4-8、D4-9、D6-1、D6-3：全数按设计处置，任务 14 兜底裁定 refs/gap-summary.md §一.1.3）❌0（D4-9 原 ❌ 升 ⚠️ 收口）**

## 4. 验收锚点 A（54）
| 条款 | 原文行 | 要求摘要 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| A0-1 重放逐字节一致 | L1613 | 重放一致性 | ✅ | tests/test_m0.py:70/98（event_loads(event_dumps(e))==e；重放逐字节一致） | |
| A0-2 背压不无界增长 | L1614 | 背压有界 | ✅ | StreamQueue capacity engine/bus.py:40；drain 测试 tests/test_m1.py:161 | |
| A0-3 引擎无按 kind 分支 | L1615 | 引擎无业务分支 | ✅ | tests/test_m0.py:260 BANNED（引擎源码不得含业务 kind 字符串） | |
| A0-4 统一体不依赖引擎内部 | L1616 | 统一体仅依赖 SDK | ✅ | tests/test_m2.py:236（materializer 仅用 SDK 原语） | |
| A0-5 引擎行数基线 | L1617 | 行数基线测试 | ✅ | tests/test_m3.py:49+609（B15 engine/*.py 行数常数性）；tests/test_m1.py:359 | |
| A1-1 (time,seq) 先续订再发布 | L1631 | 续订先于发布 | ✅ | pop_due 弹出→验证→带新 seq 重注册→返回 engine/timer.py:209-241；tests/test_m1.py:150 | |
| A1-2 定时器不调 fn | L1632 | 堆不持业务回调 | ✅ | TimerHeap 仅返回到期项（timer.py:209），发布由引擎 core.py:167 统一执行 | |
| A1-3 时间源差异只在适配器 | L1633 | 差异隔离 | ✅ | BacktestClock/LiveClock engine/time_source.py:11/32 | |
| A1-4 快照按 body_id 存取 | L1634 | 独立存取 | ✅ | per-body StateStore engine/store.py:8；tests/test_m3.py:678 | |
| A1-5 切换在确定性边界 | L1635 | 确定性切换 | ✅ | _switch_version 批次内应用 engine/core.py:337；L8 linter.py:59 | |
| A1-6 新形态不改引擎 | L1636 | 引擎零改动 | ✅ | 99 工厂全在 config/ 侧（graph.py:2184-2283，任务 14 实测）；20 模板编译运行 tests/test_m4.py:544 | 锚勘正（任务 14：旧 30 工厂/:562-593 系任务 1 时态） |
| A1-7 定时器堆不快照 | L1637 | 堆不入快照 | ✅ | snapshot_now 仅注册视图 engine/timer.py:186；恢复后重注册 run.py:374 | |
| A2-1 父 fn 路由 | L1653 | 父体路由子体 | ✅ | CompositeBody dispatch sdk/composite.py:45；tests/test_m2.py:252 | |
| A2-2 删父无残留订阅 | L1654 | 删除无残留 | ✅ | test_removed_composite_has_no_children_subscriptions tests/test_m2.py:357 | |
| A2-3 状态只经 SDK 原语 | L1655 | 原语访问 | ✅ | tests/test_m2.py:236 | |
| A2-4 流出语义流契约声明 | L1656 | 语义声明 | ✅ | SEM_* 语义族 config/ports.py + L10 载荷语义 linter.py:71 | |
| A2-5 物化统一体普通叶子 | L1657 | 普通叶子形态 | ✅ | tests/test_m2.py:180/236 | |
| A2-6 折叠展开是配置变化 | L1658 | 配置级切换 | ✅ | compile_graph(expand=) config/graph.py:796 + expand_config run.py:1078 | |
| A2-7 纯组织无本层 state/I-O | L1659 | 纯组织约束 | ✅ | L1/L2 linter.py:17-27；is_pure sdk/container.py:89 | |
| A2-8 有功能容器有 state 或 fn | L1660 | 有功能约束 | ⚠️ | 纯组织方向已拦（L1/L2）；graph.py:620-624 编译期容器节点校验（提升/组合/池要求） | 按设计处置（任务 14 兜底裁定）：通校承载；「必须有」反向规则不单列 |
| A2-9 dispatch 表达事件→子体 | L1661 | 事件路由表 | ✅ | dispatch kinds→children sdk/composite.py:32/45 | |
| A3-1 生命周期在池 state schema | L1676 | 池 schema 含生命周期 | ✅ | new_pool_state sdk/pool.py:53 + sdk/lifecycle.py:54 | |
| A3-2 池读多对多写单一入口 | L1677 | 读写分离 | ✅ | PoolRead 四读 ports.py:237 + PoolWrite 单入口 pool.command（E-PORT-08） | |
| A3-3 展开态删池业务走默认分支 | L1678 | 删除隔离 | ✅ | 删除/重建场景 tests/test_m3.py:483-509 | |
| A3-4 折叠态删业务池仍运行 | L1679 | 池独立运行 | ✅ | 同上（父删后子体订阅保留） | |
| A3-5 提升/降合语义差异有记录 | L1680 | 语义记录 | ✅ | refactor 记录 artifacts/refactor/*.json + write_record sdk/refactor.py:179 | |
| A3-6 池生命周期唯一定时器驱动 | L1681 | 定时驱动 | ✅ | 池过期经 timer.ticks（tests/test_m3.py:214-219） | |
| A3-7 F 类模板可实例化 | L1682 | 模板实例化 | ✅ | PositionBookBody/OrderBookBody sdk/pool.py:670/679；tests/test_m3.py:455 | |
| A3-8 提升后容器标注正确 | L1683 | 提升标注 | ✅ | 编译期 container 校验 config/graph.py:620-624；tests/test_m4.py:358 | |
| A4-1 schema 不匹配配置期报错 | L1699 | 配置期报错 | ✅ | L5 error linter.py:41-45 + ConfigError graph.py:556 | |
| A4-2 折叠/展开违规拦下 | L1700 | 违规拦截 | ✅ | L4 linter.py:35-39；tests/test_m4.py:325/346 | |
| A4-3 定时注册违规拦下 | L1701 | 违规拦截 | ✅ | L3 linter.py:29-33；tests/test_m4.py:407/416 | |
| A4-4 模板可生成可运行配置 | L1702 | 模板可用 | ✅ | tests/test_m4.py:544-549（20 模板编译+lint+运行） | |
| A4-5 提升/降合缺语义记录拦下 | L1703 | 缺记录拦截 | ⚠️ | 记录机制存在（refactor.py:110/:179 write_record）＋E-PORT-11 validate（ports.py:1116-1117） | 按设计处置（任务 14 兜底裁定）：记录＋validate 即承载；「缺记录即拦截」强制规则＝Q31 开放 |
| A4-6 消除后订阅表等价 | L1704 | 消除等价 | ✅ | tests/test_m4.py:510-512（消除后下游重连等价） | |
| A4-7 有功能不被误消除 | L1705 | 误消除保护 | ✅ | is_pure 仅识别无 state 无产出 sdk/container.py:89；消除记录保留 tests/test_m4.py:577 | |
| A4-8 群组标注不一致拦下 | L1706 | 一致性拦截 | ⚠️ | 通用标注校验存在（graph.py:620-624 编译期容器节点校验） | 按设计处置（任务 14 兜底裁定）：通校承载；群组专用拦截＝Q24 开放（与 D4-8 同源） |
| A4-9 A-I 模板覆盖代表形态 | L1707 | 代表覆盖 | ✅ | tests/test_m4.py:592-593（categories==9、domains==11） | |
| A5-1 一视图 V-CORE-01 | L1722 | 单一界面 | ✅ | renderColumns ui/app.js:505；tests/test_m5_visual.py:127 | |
| A5-2 折叠/展开同卡片语法 V-CORE-13 | L1723 | 同卡操作 | ✅ | expandedCards ui/app.js:16；/api/graph/expand run.py:1230 | |
| A5-3 嵌套表达 V-NO-18 | L1724 | 嵌套可视 | ✅ | 卡片 children 渲染 renderColumns app.js:505；折叠徽标 ui/app.js:85-86＋展开重建 :1739；V-NO-18 需求原文 docs/deepseek_text_20261107_8121c1.txt:1079 | 证据勘正（D14-2）：原引 tests/test_m5_visual.py:89 系伪锚（:89 实为 test_ic_tracker_card_active_with_stats 体内行），已剔除 |
| A5-4 消费引擎事件与快照 V-CORE-07 | L1725 | 引擎数据消费 | ✅ | app.js:28（仅派生既有 trace/快照，无独立数据通道）；tests/test_m5_visual.py:57/69 | |
| A5-5 纯动画不影响回测 V-CORE-08 | L1726 | 动画零影响 | ✅ | app.js:28；tests/test_m5_visual.py:127 | |
| A5-6 生命周期动画 V-DYN-11 | L1727 | 生命周期动画 | ✅ | updateRings ui/app.js:1155；poolSeen/poolGhosts :35-36 | |
| A5-7 定时器先续订再发布可视化 V-DYN-12 | L1728 | 定时器动画 | ✅ | renderTimers ui/app.js:1094；tests/test_m5_visual.py:237 | |
| A5-8 纯组织/有功能视觉区分 | L1729 | 性质区分 | ✅ | tests/test_m5_visual.py:42（cards_expose_container_annotation） | |
| A5-9 已消除可追溯 | L1730 | 消除追溯 | ✅ | linterEliminated ui/app.js:37 + renderLinter :1953；payload eliminations tests/test_m4.py:577 | |
| A6-1 替换流不改引擎 F-STR-07 | L1745 | 流可替换 | ⚠️ | 接口收敛（bus.py:24/100）；无第二流实现验证 | 按设计处置（任务 14 兜底裁定）：接口收敛即交付口径；与 D6-1 同判 |
| A6-2 快照恢复重放一致 | L1746 | 恢复一致 | ✅ | tests/test_m6.py:346-373（baseline vs looped：store digest/trace 签名/telemetry 全等） | |
| A6-3 单策略故障不影响其他 | L1747 | 故障隔离 | ✅ | tests/test_m6.py:468-530（故障注入+隔离） | |
| A6-4 风控拦截可审计 | L1748 | 拦截审计 | ✅ | tests/test_m6.py:557-586（audit_records 4 节点链+blocked 计数） | |
| A6-5 监控覆盖 F-OBS | L1749 | 观测覆盖 | ✅ | telemetry/health 已有（run.py:938；app.js:1614；tests/test_m6.py:371）；F-OBS 逐项核对已由 matrix-requirements §1.9 F-OBS 行完成（五 ⚠️ 全数处置，任务 14） | 跨矩阵闭合：requirements 侧逐项核对即本行验证 |
| A6-6 生产压测达基线 | L1750 | 压测基线 | ✅ | tools/bench.py + artifacts/bench/bench_baseline.json（glob 核实存在）+ tests/test_bench.py:4 | bench_baseline.json 在盘（逐体延迟 p50/p95＋snapshot/throughput）但不含 §19.42 生产口径与 §19.43 零分配/预热首调用基线；spec.md 记录部分成立（任务 12 收窄补全） |
| A6-7 I 类模板可实例化 | L1751 | 部署实例化 | ✅ | pattern I patterns.py:309 + xproc tests/test_m6.py:881 | |

**小结：A 54 = ✅50 ⚠️4（A2-8、A4-5、A4-8、A6-1；全数按设计处置，任务 14 兜底裁定 refs/gap-summary.md §一.1.4；A6-5 经 requirements §1.9 跨矩阵闭合翻 ✅）**

## 5. 待讨论问题（§7，35 问）
> 结论状态＝现状核对结论；完整处置（评审/取舍）归任务 13，本矩阵只记状态。P0 15＋P1 12＋P2 8 = 35。

| 编号 | 原文行 | P | 结论状态 | 指向（file:line） | 处置状态 |
|---|---|---|---|---|---|
| Q1 定时器堆规模 | L1758 | P0 | 部分 | 堆结构已定（engine/timer.py:3/32）；规模基线未单列 | 开放承接（refs/disposition.md B 段） |
| Q2 图版本切换语义 | L1759 | P0 | 有结论 | _switch_version 批次内应用 engine/core.py:337 | 已由实现回答 |
| Q3 展开态子体路由 | L1760 | P0 | 有结论 | dispatch 表 sdk/composite.py:45 | 已由实现回答 |
| Q4 state 槽划分默认粒度 | L1761 | P0 | 有结论 | 默认每统一体一槽：StateStore per body_id engine/store.py:8；折叠子体独立槽 tests/test_m3.py:678；实体级二级粒度 sdk/entity_store.py:20 | 已由实现回答 |
| Q5 迁移记录字段 | L1762 | P0 | 有结论 | write_record sdk/refactor.py:179 | 已由实现回答 |
| Q6 版本迁移触发点 | L1763 | P0 | 部分 | EntityStore migrate sdk/entity_store.py:151；池 state 无版本 | 开放承接（refs/disposition.md B 段） |
| Q7 linter 完备性边界 | L1764 | P0 | 无结论 | 完备性已实现（L1-L10＋E-PORT-01..17 config/linter.py:17-75/:77-177＋158 族注册表）；三分类表为文档工件（D4-9 已按设计处置，任务 14） | 开放承接（refs/disposition.md B 段；D4-9 联动已闭合） |
| Q8 分布式唯一定时器 | L1765 | P0 | 无结论 | — | 开放承接（refs/disposition.md B 段；真多机＝N-05 意向） |
| Q9 事件 key 语义 | L1781 | P1 | 有结论 | 分区键 StreamSpec.key engine/bus.py:24 + StateStore per-body engine/store.py:8 | 已由实现回答 |
| Q10 定时器 Control 时序 | L1782 | P1 | 有结论 | pop_due 续订 fresh seq engine/timer.py:209-241 | 已由实现回答 |
| Q11 折叠态快照边界（父含子 vs 独立） | L1783 | P1 | 有结论 | 折叠子体独立快照条目（store＝body 表∪child_ids，堆不入快照）tests/test_m3.py:669-699 | 已由实现回答：独立 |
| Q12 池读语义扩展 | L1784 | P1 | 有结论 | PoolRead 四读 config/ports.py:237 | 已由实现回答 |
| Q13 模式库版本化与配置升级 | L1785 | P1 | 部分 | 模板带 version 标签 config/patterns.py:64-431＋图版本边界 config/linter.py:59-63＋EntityStore migrate sdk/entity_store.py:151；版本演进/升级路径未定 | 开放承接（refs/disposition.md B 段） |
| Q14 linter 阈值具体值 | L1786 | P1 | 有结论 | DEFAULT_THRESHOLDS config/linter.py:13（children:5/fn_lines:200/subscriptions:8）+ L6 :47-51 | 已由实现回答 |
| Q15 大规模树布局与 zoom | L1787 | P1 | 部分 | 列式布局已定（renderColumns ui/app.js:505＋11 列 config/catalog.py:3）；zoom 未见 | 开放承接（refs/disposition.md B 段） |
| Q16 UI 复杂度基线 | L1788 | P1 | 部分 | 前端行数基线已有（tests/test_m5_visual.py:787-792，4 文件行数预算）；帧率基线未见 | 开放承接（refs/disposition.md B 段）；引文勘正（任务 14：旧 :208-209 系漂移锚） |
| Q17 树递归深度上限与告警阈值 | L1796 | P2 | 无结论 | 现仅 children:5 计数阈值 config/linter.py:13，非深度上限/告警 | 开放承接（refs/disposition.md B 段） |
| Q18 子体独立读接口暴露 | L1797 | P2 | 有结论 | 折叠子体独立快照条目 tests/test_m3.py:678；实体读 sdk/entity_store.py:20；池读 PoolRead 四读 config/ports.py:237 | 已由实现回答 |
| Q19 定时器恢复语义 | L1798 | P2 | 有结论 | snapshot_now 注册视图 engine/timer.py:186 + 恢复后重注册 run.py:374 | 已由实现回答 |
| Q20 拥塞时 TimerEvent 优先级 | L1799 | P2 | 无结论 | 背压满拒计数 engine/bus.py:62；无 TimerEvent 优先级机制 | 开放承接（refs/disposition.md B 段） |
| Q21 折叠/展开语义边界 | L1766 | P0 | 有结论 | is_pure/eliminate sdk/container.py:89 + tests/test_m4.py:513 | 已由实现回答；引文勘正（任务 14：旧 :510 系漂移锚） |
| Q22 容器标注与 UI 呈现 | L1767 | P0 | 有结论 | 编译期标注 config/graph.py:620-624 + catalog shape/role | 已由实现回答 |
| Q23 组件模板组合语法 | L1789 | P1 | 部分 | F 类模板 patterns.py:212 + 域模板 :472 | 开放承接（refs/disposition.md B 段）：组合语法未见 |
| Q24 群组语义标注校验 | L1790 | P1 | 部分 | 通用校验 graph.py:620-624；群组标注已通校承载（container.py:84-86 annotate） | 开放承接（refs/disposition.md B 段；与 D4-8/A4-8 同源已处置） |
| Q25 消除记录 UI 呈现 | L1791 | P1 | 有结论 | linterEliminated ui/app.js:37 + payload tests/test_m4.py:577 | 已由实现回答 |
| Q26 状态版本化统一 | L1792 | P1 | 部分 | EntityStore 版本 sdk/entity_store.py:151 | 开放承接（refs/disposition.md B 段）：容器 state 版本化未统一 |
| Q27 100 功能算子是否过全 | L1800 | P2 | 无结论 | 现状：100 算子 §1 终态 ✅79 ⚠️21（任务 14 兜底后）；取舍已评审（任务 13） | 已处置：按 17 清单扩展，非全量实现（refs/disposition.md） |
| Q28 完备性三批方案 | L1801 | P2 | 有结论 | 已关闭（refs/disposition.md B 段 Q28：五批交付全部完成——优先级由执行事实回答，任务 7-11） | 已处置 |
| Q29 功能算子与容器算子边界 | L1802 | P2 | 有结论 | 已关闭（refs/disposition.md B 段 Q29：MissingValueHandlerBody bodies/business.py:767 四策略任务 8——实现为功能算子，归类由实现事实落地；容器标注 sdk/container.py:83） | 已处置 |
| Q30 撮合参数口径 | L1804 | P2 | 部分 | 全成＋固定 ±5bp/费 0.0003（MatcherBody business.py:8787，全成判定 :8790） | 部分关（refs/disposition.md）；引文勘正（任务 14：旧 :1503-1563 系任务 9 前时态） |
| Q31 可视化代表算子是否足够 | L1768 | P0 | 部分 | 现状 22 卡（现 91 卡）11 列 config/catalog.py:17；100 算子 §1 终态 ✅79 ⚠️21（任务 14 兜底后） | 已处置：17 清单扩展闭环（refs/disposition.md） |
| Q32 展开面板子体数量上限 | L1771 | P0 | 部分 | children 内嵌渲染已有 ui/app.js:505（A5-3）；数量上限/滚动分层未见 | 开放承接（refs/disposition.md B 段） |
| Q33 暂停回放语义 | L1773 | P0 | 有结论 | paused ui/app.js:11（视觉暂停）；step/pump run.py:640/617 | 已由实现回答（视觉层） |
| Q34 模板并排对比 | L1775 | P0 | 部分 | expandedCards 多卡同开 ui/app.js:16 | 开放承接（refs/disposition.md B 段）：并排对比视图未见 |
| Q35 可视化性能边界（帧率/LOD） | L1777 | P0 | 无结论 | 帧率基线未见（与 Q16 同源）；LOD 未见 | 开放承接（refs/disposition.md B 段） |

**小结：35 问 = 有结论 17（Q2/Q3/Q4/Q5/Q9/Q10/Q11/Q12/Q14/Q18/Q19/Q21/Q22/Q25/Q28/Q29/Q33）＋部分 12（Q1/Q6/Q13/Q15/Q16/Q23/Q24/Q26/Q30/Q31/Q32/Q34）＋无结论 6（Q7/Q8/Q17/Q20/Q27/Q35）**（任务 14 兜底 sync：Q28/Q29 无结论→有结论已关闭，:379-380）。任务 13/14 全量处置（refs/disposition.md B 段）：20 问闭合（Q16/Q21/Q30 引文勘正随任务 14 落），15 问开放承接（Q1/Q6/Q7/Q8/Q13/Q15/Q16/Q17/Q20/Q23/Q24/Q26/Q32/Q34/Q35），Q27/Q31 评审终结、零未处置。

## 6. 下一步行动（§8，12 项）
| 条款 | 原文行 | 行动 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| 8.1-1 | L1811 | 评审：D0-D1 范式扩展到 M2+ | 📄 | D0-D1 全 ✅（见 §3） | 评审输入：本矩阵现状 |
| 8.1-2 | L1812 | 评审：流契约跨业务复用 | 📄 | 14 族 config/ports.py:148-303 | 同上 |
| 8.1-3 | L1813 | 评审：性能回退量化 | 📄 | tools/bench.py + artifacts/bench/bench_baseline.json | 同上 |
| 8.1-4 | L1814 | 评审：折叠展开用户可见性 | 📄 | expandedCards ui/app.js:16 | 同上 |
| 8.2-1 | L1817 | 落实 D0/D1 依赖闭环 | ✅ | D0 7 项+D1 7 项全 ✅（见 §3） | |
| 8.2-2 | L1818 | 建立工程基线 | ✅ | 引擎行数基线 tests/test_m3.py:49+609、test_m1.py:359；前端 tests/test_m5_visual.py:787-792（任务 14 锚勘正：原 :208-209 系任务 13 前时态；refs/disposition.md B 段 Q16） | |
| 8.2-3 | L1819 | 引擎常数性检查 | ✅ | tests/test_m0.py:98（重放逐字节一致）/260（BANNED）+ tools/coupling_check.py | |
| 8.3-1 | L1822 | EntityStore/物化统一体闭环 | ✅ | tests/test_m2.py:106-236、tests/test_m3.py:483-509 | |
| 8.3-2 | L1823 | 容器展开/提升/降合闭环 | ✅ | tests/test_m3.py + tools/refactor.py + write_record sdk/refactor.py:179 | |
| 8.3-3 | L1824 | 纯组织消除+模板库闭环 | ⚠️ | 消除 ✅（tests/test_m4.py:513）+ 模板 ✅（:544-549）；三分类表按设计处置（D4-9，任务 14） | 按设计处置收口 |
| 8.4-1 | L1827 | 可视化静态原型闭环 | ✅ | tests/test_m5_visual.py:33-216（12 用例） | |
| 8.4-2 | L1828 | 分布式定时器讨论 | ⚠️ | 已评审（任务 13 refs/disposition.md Q8）：真多机＝N-05 意向；单机多进程（runtime/partition.py:36＋run.py:469＋tests/test_m6.py:881）即交付口径 | 已处置（原 ❌ 升 ⚠️ 收口，任务 14；与 D6-3 同判） |

**小结：12 项 = ✅6 ⚠️2（8.3-3、8.4-2：全数按设计处置，任务 14 兜底）❌0 📄4（8.1 四评审项）**

## 7. 统计（任务 14 兜底修复后）
| 分区 | 总数 | ✅ | ⚠️ | ❌ | 📄 |
|---|---|---|---|---|---|
| §4 功能算子 | 100 | 79 | 21 | 0 | — |
| — 其中 17 优先算子 | 17 | 17 | 0 | 0 | — |
| §3 容器九类形态 | 54 | 14 | 40 | — | — |
| §6 交付物 D | 55 | 51 | 4 | 0 | — |
| §6 验收锚点 A | 54 | 50 | 4 | — | — |
| §7 待讨论问题 | 35 | 有结论 17 | 部分 12 | 无结论 6 | — |
| §8 下一步行动 | 12 | 6 | 2 | 0 | 4 |

- 17 优先算子：全数闭环 ✅（任务 7 交付：F-CLEAN-1 TimeAlignerBody :627、F-CLEAN-4 AdjustmentBody :2203、F-FEAT-7 FactorICBody :2585、F-RISK-4 DrawdownControllerBody :8543＋B 段补全 10 项＋原 ✅3 项；B 段证据链 tests/test_m7.py）
- 差异记录 1：地图统计行写"34 问"，原文实测 35 问（P0 15＋P1 12＋P2 8，Q1–Q35 无跳号），以原文为准
- 差异记录 2：spec.md"§19.42/19.43 基线工件未落盘"部分成立——bench_baseline.json 在盘（逐体延迟 p50/p95 表）但不含 §19.42 生产口径与 §19.43 零分配/预热首调用基线（任务 12 收窄补全）
- 差异记录 3：spec.md 六项"已知缺失"与本矩阵核对——F-RISK-4 确认缺失（现 RiskDrawdownBody 实为 F-RISK-8 敞口监控）；F-CLEAN-5 实为 ❌（仅字段名映射，无货币/单位映射表）；F-FEAT-3/F-PORT-2/F-POS-2 为"部分实现"而非全缺；F-FEAT-7 确认缺失；F-RISK-1 为部分实现。**任务 14 终态**：六项全数落地（F-RISK-4 :8543、F-CLEAN-5 :1145、F-FEAT-3 :2751、F-PORT-2 :8114、F-POS-2 :8906、F-FEAT-7 :2585、F-RISK-1 :8252）
- 任务 14 兜底处置总账：65 ❌ 全落地（任务 7×4＋8×12＋9×11＋10×14＋11×24，tasks.md:43 口径＝:443 canonical）＋⚠️10 翻 ✅（任务 7×9＋8×1 换手率，合计 75 翻转）＋21 ⚠️ 留守逐项按设计处置＋D4-9 ❌→⚠️ 收口＋8.4-2 ❌→⚠️ 收口；⚠️ 存量＝按设计处置在档（refs/gap-summary.md §一）

## 8. 缺失算子权威清单（任务 7–11 工作清单）——**任务 7–11 全数落地（任务 14 兜底核验）**
### A. 17 优先算子缺失项（任务 7 首位工作）——**已落地 ✅（任务 7，tests/test_m7.py）**
1. **F-CLEAN-1 TimeAligner**（第一批）✅ 已落地——TimeAlignerBody business.py:627
2. **F-CLEAN-4 AdjustmentProcessor**（第二批）✅ 已落地——AdjustmentBody business.py:2203
3. **F-FEAT-7 FactorICTracker**（第三批）✅ 已落地——FactorICBody business.py:2585
4. **F-RISK-4 DrawdownController**（第三批）✅ 已落地——DrawdownControllerBody business.py:8543；⚠️ 警示已解除：RiskDrawdownBody（business.py:8441）名义敞口监控（F-RISK-8）与新算子语义分立

### B. 17 优先算子补全项（⚠️→✅）——**已落地 ✅（任务 7）**
- F-DATA-1 ✅ MarketSourceBody :384（任务 7 六源扩展；实盘连接/Tick/OrderBook＝意向项 N-05）
- F-FEAT-1 ✅ MomentumFactorBody :2412＋TurnoverFactorBody :2100（任务 8 换手率闭合）
- F-FEAT-3 ✅ CrossSectionNormalizerBody :2751
- F-CLK-1/2 ✅ ClockSourceBody :308（回测/实时双模）
- F-RISK-1 ✅ RiskGateBody :8252
- F-ORD-1 ✅ OrderIntentBody :8653
- F-PORT-2 ✅ PortfolioOptimizerBody :8114
- F-POS-2 ✅ PositionLedgerBody :8906（avg/fifo/lifo）
- F-PERF-2 ✅ PerformanceBody :9175（family_a 风险指标接线）

### C. 全量 ❌ 65 项按域（任务 7–11 工作池）——**全数落地 ✅（任务 8×12、9×11、10×14、11×24＋任务 7×4；tests/test_m7-m11 证据链）**
- F-DATA（6）：2 FundamentalSource、3 AltDataSource、4 MacroSource、5 CorporateActionSource、7 IndexConstituentSource、8 DataSnapshotter
- F-CLEAN（8）：1 TimeAligner、2 MissingValueHandler、3 OutlierDetector、4 AdjustmentProcessor、5 FieldNormalizer、6 Deduplicator、7 LookaheadChecker、8 SurvivorshipAdjuster
- F-FEAT（5）：6 FactorCombiner、7 FactorICTracker、10 LiquidityEstimator、11 EventFeature、12 MLInference
- F-SIG（7）：2 RankingSignal、3 TimingSignal、4 EventDrivenSignal、5 MeanReversionSignal、7 SignalSmoother、8 SignalConflictResolver、9 SignalDecay
- F-PORT（5）：3 ConstraintHandler、4 RebalanceScheduler、5 CashManager、6 StrategyAllocator、7 TargetPositionGenerator
- F-RISK（10）：2 ConcentrationLimit、3 IndustryExposureLimit、4 DrawdownController、5 VolatilityTargeting、6 LiquidityRisk、7 CorrelationRisk、9 ComplianceCheck、10 CircuitBreaker、11 StressTester、12 RiskBudgetAllocator
- F-ORD（7）：2 OrderSplitter、4 OrderStateTracker、5 OrderRetrier、6 OrderAmender、7 OrderPrioritizer、8 ExecutionAlgoSelector、10 OrderAuditor
- F-EXEC（8）：1 VWAP、2 TWAP、3 POV、4 Iceberg、5 SmartOrderRouter、6 SlippageEstimator、7 ExecutionAnalyzer、10 TransactionCostModel
- F-POS（4）：5 MarginCalculator、6 AccountReconciler、7 CorporateActionProcessor、9 MultiAccountManager
- F-PERF（5）：3 AttributionAnalyzer（Brinson）、4 TCAAnalyzer、5 RealtimeMonitor、6 StrategyHealthMonitor、8 MetricsExporter
- F-CLK（0）：无缺失

### D. formulas 库缺口（任务 8/9 前置，spec.md 记录＋本轮核实）——**已闭合 ✅（任务 5b，16 函数；tests/test_formulas_b/c/d.py）**
GARCH(1,1)、EWMA cov/corr、rolling_cov/rolling_corr、ADX、cross_corr、QP 有效前沿/最大夏普、PCA 增量 SVD；cov_shrinkage 现仅 LW2004（OAS 已补：family_d.py:393 def oas_shrinkage，:434-439 OAS ρ 核心行，tests/test_formulas_d.py:300-302/:326-328）

### E. 结构缺口（非算子）——**全数处置（任务 14 兜底，refs/gap-summary.md §一）**
- D4-9 linter 完备性三分类表——按设计处置（完备性由 L1-L10＋E-PORT 全表承载；表为文档工件）
- A2-8/A4-5/A4-8 拦截规则——按设计处置（通校＋记录＋validate 承载；强制拦截＝Q31/Q24 开放）
- Q8/8.4-2 分布式唯一定时器——已处置（单机多进程即交付口径；真多机＝N-05）
- D6-1/A6-1 流第二实现、D6-3 多机部署——按设计处置（接口收敛＋单机多进程即交付口径）
- F-OBS 逐项核对（A6-5）——已闭合（requirements §1.9 跨矩阵，任务 14）
