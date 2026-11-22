# 任务分解与里程碑跟踪

> 状态：`[ ]` 未开始 / `[~]` 进行中 / `[x]` 完成
> 每个任务同时交付：功能实现 + 业务可视化 + 调试可视化（E/N/O/T），缺一不算完成。

## M0 走通闭环（引擎骨架 + 最小可观测）

- [x] Task 1: 工程骨架与可视化工作台外壳（S0）
  - [x] 建立目录：`engine/ sdk/ bodies/ config/ ui/ tests/ tools/`（证据：七个目录均存在，含 `engine/*.py`、`sdk/*.py`、`ui/index.html`、`tools/lint.py` 等）
  - [x] 提供 `run.py`（Python 标准库启动 HTTP 服务 + 引擎），零第三方依赖（证据：`run.py:1-13` 仅 argparse/copy/hashlib/json/os/threading/time/http.server/urllib）
  - [x] UI 外壳：11 列布局占位、22 张灰色卡片、顶部状态栏、右侧六个空面板、底部日志（证据：`config/catalog.py` COLUMNS 11 项 + CARDS 22 条；`ui/index.html` 顶栏、6 个 `<details>` 面板（EventTracer/EngineLoop/TimerHeap/SubscriptionTable/BodyInspector/SnapshotViewer）、`#logbar`；灰色占位已由实际卡片渲染替代）
  - [x] 验收：浏览器打开可见 11 列 + 22 卡片 + 面板可折叠（证据：`tests/test_m5.py::test_all_catalog_cards_active`、`tests/test_m5_visual.py::test_cards_expose_container_annotation`（22 张活跃卡）；工作台自检 `columns=11 cards=22`；面板用原生 `<details>` 折叠）
- [x] Task 2: 事件信封 + 内存流 + StateStore + 引擎主循环 + 叶子统一体/汇（M0）
  - [x] `engine/envelope.py`：八字段信封、五类 cat、JSON 确定性序列化、seq 分配（证据：`engine/envelope.py` FIELDS/CATS；`tests/test_m0.py::EnvelopeTests`（八字段、roundtrip、确定性序列化、非法 cat）；seq 分配在 `engine/core.py::submit`）
  - [x] `engine/bus.py`：流六元组、有界队列、`push/next_batch`、背压计数、丢弃策略、替换接口（证据：`engine/bus.py` StreamSpec/StreamQueue/EventBus.push/next_batch/watermarks；引擎只经 bus 接口访问流，故流实现由 EventBus 统一封装；`tests/test_m0.py::BackpressureTests`、`BusBatchTests`）
  - [x] `engine/store.py`：`put/get` 字节级状态存取（证据：`engine/store.py` put/get/ids/digest；`tests/test_m0.py::test_store_contains_both_bodies`）
  - [x] `engine/core.py`：单循环（投递→快照），扁平 body 表 + 订阅表，trace 只读钩子（证据：`engine/core.py::iterate/_deliver/_snapshot/_trace_*`；`tests/test_m0.py::ContractTests`、`RoutingTests`、`SnapshotTests`）
  - [x] `bodies/demo.py`：示例映射叶子统一体 + 汇统一体（证据：`bodies/demo.py` DemoMapper/DemoSink/HotspotScan/HotspotScore/DemoClock；`tests/test_m0.py::build_demo_engine`）
  - [x] 测试：重放逐字节一致、背压有界、引擎无 kind 分支/无 state 解析（证据：`tests/test_m0.py::test_two_runs_same_digest`（重放）、`::BackpressureTests`（有界）、`::test_no_business_kinds_in_engine`（无 kind 分支）、`::test_engine_does_not_parse_state`（本项核对时新增：core/store 无 json.loads、无 state 键读取））
  - [x] 可视化：EventTracer 上线、EngineLoop 面板上线（暂停/单步）、SubscriptionTable 空表、BodyInspector（证据：`ui/index.html` 四个面板；`ui/app.js` renderEvents/renderFrames/renderSubscriptions/renderInspector；暂停/单步经 `/api/control` pause/step）
- [x] Task 3: 唯一定时器 + 时间源 + 树形快照 + 图版本 + 常数性（M1）
  - [x] `engine/timer.py`：单堆、`(next,seq)` 顺序、先续订后发布、不调用 fn、取消/改周期（证据：`engine/timer.py` register/update/cancel/pop_due（renew 日志先于 publish）；`tests/test_m1.py::RenewBeforePublishTests`、`TimerOrderTests`、`EndTimeBoundaryTests`、`UpdateCancelTests`、`TimerDoesNotCallFnTests`）
  - [x] `engine/time_source.py`：回测（事件时间）/ 实盘（wall clock）适配器（证据：`engine/time_source.py` BacktestClock/LiveClock；`tests/test_m1.py::ClockEquivalenceTests`）
  - [x] 树形快照：按 body_id 独立存取，子体递归（证据：`engine/core.py::_snapshot` + `Body.snapshot_parts` + `CompositeBody.snapshot_parts`；`tests/test_m1.py::TreeSnapshotTests`、`tests/test_m2.py::TreeSnapshotTests`）
  - [x] 图版本切换：仅批次边界；`ctrl.graph.switch`（证据：`engine/core.py` stage_graph/apply_graph_version/_switch_version；`tests/test_m1.py::GraphVersionTests::test_switch_after_delivery`）
  - [x] 引擎常数性测试 + 定时器序列测试（回测/实盘一致）（证据：`tests/test_m1.py::ConstancyTests`（test_core_line_baseline）、`tests/test_m5.py::test_engine_line_budget_unchanged`；`tests/test_m1.py::test_iterate_source_identical`）
  - [x] 可视化：TimerHeap 面板（注册项/最早高亮/续订日志）、业务定时器卡片环形倒计时（证据：`ui/index.html` TimerHeap 面板；`ui/app.js::renderTimers` 最早高亮、卡片 `.ring.countdown` 倒计时；`ui/style.css` `.ring`）
  - [x] 里程碑报告：核心引擎最小示例可运行（证据：MS-2 已上报；`tests/test_m5.py::test_demo_once_cli_still_works`）

## M2 统一体树与折叠态

- [x] Task 4: SDK 基础与复合统一体（M2）
  - [x] `sdk/entity_store.py`：`put/apply_delta/remove/upsert` + schema 版本 + 迁移（证据：`sdk/entity_store.py` SCHEMA/put/upsert/patch/remove/apply_delta/migrate；`tests/test_m2.py::EntityStoreTests`）
  - [x] `sdk/composite.py`：子体列表、dispatch 表（when stream/kind/subject → children）、折叠/展开声明、定时代理（证据：`sdk/composite.py` CompositeBody/_route_event/_dispatch_fn/timer_proxy/timer_registrations；`tests/test_m2.py::FoldedCompositeTests`、`TimerProxyTests`）
  - [x] `sdk/container.py`：容器标注（PureOrganizer/Functional）、本层 state schema 名、校验（证据：`sdk/container.py` ContainerSpec/validate_container；`tests/test_m2.py::ContainerAnnotationTests`）
  - [x] `sdk/materializer.py`：delta→snapshot 物化统一体（普通叶子）（证据：`sdk/materializer.py` MaterializerBody；`tests/test_m2.py::MaterializerTests`）
  - [x] `config/graph.py`：图 DSL（JSON）编译为扁平 body 表 + 订阅表（证据：`config/graph.py` compile_graph/_CompileContext/_expand_body；`tests/test_m2.py::ConfigValidationTests`、`ExpandedCompileTests`）
  - [x] 测试：折叠态父路由、删除父体无残留订阅、状态更新只经原语、载荷语义声明（证据：`tests/test_m2.py::test_parent_routes_and_children_are_hidden`、`::test_removed_composite_has_no_children_subscriptions`、`::test_materializer_only_uses_primitives`；载荷语义 `tests/test_m2.py::test_delta_to_snapshot`、`tests/test_m4.py::test_bad_semantics_raises`、`::test_materializer_snapshot_input_raises`）
  - [x] 可视化：BodyInspector 增加 dispatcher 规则表与路由记录；EntityStore 面板；流语义标签（证据：`ui/app.js::renderInspector` 分发表、子体路由计数、实体状态块、“最近路由”记录（本项核对时补齐）、连线/图例流语义标签；`run.py::telemetry` 提供 `routes/recent_routes/entity_stores`）
  - [x] 里程碑报告：统一体树 + 折叠态可运行（证据：MS-3 已上报；`tests/test_m2.py::test_folded_and_expanded_event_sequences_match`）

## M3 池角色与展开态

- [x] Task 5: 生命周期状态机与池角色（M3）
  - [x] `sdk/lifecycle.py`：阶段枚举、转换表、触发（事件/时间）、副作用事件、不变式
  - [x] `sdk/pool.py`：池角色统一体模板（读写接口、容量/通过率、快照/版本、池段）
  - [x] 展开态：子体独立订阅/定时；提升/降合工具 + 语义差异 JSON 记录
  - [x] F 类容器模板：Pool / PositionBook / OrderBook
  - [x] 耦合检验脚本：删顶层体、删池体、展开/折叠等价
  - [x] 测试：生命周期在 state schema 内、读写接口分离、业务静默时池仍推进
  - [x] 可视化：池卡片阶段分布与 transition 记录、T 类池定时注册、提升/降合操作记录
  - [x] 里程碑报告：池角色 + 展开态可运行

## M4 设计时工具

- [x] Task 6: 类型系统、linter、模式库（M4）
  - [x] DSL 类型系统：body/stream schema 校验，配置期报错
  - [x] 结构 linter L1–L10（含纯组织无本层 state/IO、定时注册唯一、折叠展开合法性、提升记录）
  - [x] 模式库：A–I 类代表模板 + 11 功能域代表，可生成可运行配置
  - [x] 纯组织容器消除（图编译期订阅表重写）+ 等价性测试
  - [x] 提升信号阈值（子体数>5 / fn 行数>200 / 订阅数>8）
  - [x] 可视化：Linter 面板（规则列表/命中详情/修复建议/消除记录/提升建议）
  - [x] 里程碑报告：设计时校验可用

## 业务链路（行情、策略、回测）

- [x] Task 7: 行情与交易链路统一体（M2/M3 业务验证）
  - [x] 行情源（确定性合成 Bar + CSV 回放）、交易日历时钟、行情热点/场事件、注意力事件
  - [x] 因子（动量/波动率/量比）、横截面标准化、排序/阈值信号
  - [x] 组合权重、风控闸门（仓位/回撤）、订单生成、模拟撮合、成交回报、持仓跟踪、绩效指标
  - [x] 池链路：候选池 → 停留池 → 到期淘汰（通过率负反馈、容量约束）
  - [x] 回测运行器：事件时间推进、快照/恢复、结果统计（净值/回撤/换手）
  - [x] 测试：确定性、回放一致、背压不雪崩、结局指标可复现
  - [x] 可视化：业务卡片数据面板、池内标的点、场光晕、注意力缩放

## M5 可视化完备

- [x] Task 8: 业务可视化完备（S17–S20）
  - [x] 11 列 + 22 卡 + 域色 + schema 连线 + 贝塞尔粒子 + 线型语义
  - [x] 折叠/展开/提升/降合交互；展开面板内聚连线；纯组织/有功能视觉区分；已消除容器追溯
  - [x] 生命周期动画（阶段分区移动/离开淡出/告警闪烁）、定时器环、注意力缩放与层级惯性漂移
  - [x] 交互：悬停 tooltip、点击高亮上下游、空格暂停、滚轮调速、图例、帮助
- [x] Task 9: 调试可视化完备与联动（S19–S21）
  - [x] EventTracer ↔ 粒子高亮；TimerHeap ↔ 定时器环高亮；BodyInspector ↔ 卡片/子体
  - [x] SnapshotViewer（按 body_id 字节查看）、Linter 面板、底部结构化日志
  - [x] 暂停/单步与业务画布同步；视觉与状态分界开关
  - [x] 里程碑报告：业务可视化 + 调试视图可用

## M6 真实行情 + 动画主体可视化

- [x] Task 11: 真实行情数据源接入
  - [x] `market/tdx.py`：32 字节日线解析、标的归一、区间过滤、缺失标的显式记录（证据：`market/tdx.py::read_day_file/load_tdx_bars`；`tests/test_real_data.py::TestTdxFileFormat`、`TestTdxLoader.test_meta_and_ranges`、`::test_tdx_dir_missing_symbol_reported`）
  - [x] 行情源改为通达信本地日线优先，CSV/Parquet 兜底；合成 Bar 仅单测基线（证据：`bodies/business.py::MarketSourceBody`（tdx/csv/parquet 分支）、`load_csv_bars/load_parquet_bars/load_bar_file`；`tests/test_real_data.py::TestRealBacktest.test_csv_pipeline`）
  - [x] 遥测标注来源与区间：`source/label/start/end/requested_start/requested_end/days/bars/total_bars/missing`（证据：`bodies/business.py::MarketSourceBody.stats`；`run.py::telemetry`）
  - [x] 里程碑报告：真实行情可用，工作台显示"通达信本地日线"

- [x] Task 12: 真实标的业务链路与回测结果
  - [x] 双均线策略算子（fast/slow/min_spread 可配置，金叉 submit、死叉 expire）（证据：`bodies/business.py::DualMaSignalBody`；`tests/test_real_data.py::TestDualMaSignal`）
  - [x] 真实回测装配：`build_real_dsl` 替换行情源与信号算子，其余链路不变（证据：`config/real_graph.py::build_real_dsl`）
  - [x] 逐日回放 + 末端结算帧，区间末日计入净值（证据：`backtest/runner.py::run_real_backtest`（`frames = days*frames_per_day + frames_per_day`））
  - [x] 独立子进程回测入口，避免与 HTTP/引擎争抢 GIL（证据：`backtest/cli.py`；`run.py::System.start_backtest`）
  - [x] 结果落盘与工作台展示：来源/净值/收益/回撤/成交/净值曲线（证据：`artifacts/real_backtest.json`；`run.py::GET/POST /api/backtest`；`ui/ops.js::drawEquity/watchJob`）
  - [x] 里程碑报告：真实回测指标（净值 970436.768041、收益 -2.9563%、回撤 -8.1697%、成交 33、净值点 178，digest `ce70790e…363f`）

- [x] Task 13: 引擎/事件/定时器/全局动画
  - [x] 引擎节拍动画：帧条带 + 扫描线 + 快照环 + 传送带粒子 + 取事件/投递/耗时/快照/背压滚动数值（证据：`ui/ops.js::drawEngine`）
  - [x] 事件链路动画：流车道粒子 + 点击事件追踪带（流→bodies→完成）（证据：`ui/ops.js::drawFlow`、`state.trackEventId`）
  - [x] 定时器堆动画：二叉最小堆树 + 到期顺序条 + 倒计时弧 + 续订闪光（证据：`ui/ops.js::drawTimers`）
  - [x] 全局统计动画：吞吐/背压/延迟分位/池阶段/注意力（证据：`ui/ops.js::drawGlobal`）
  - [x] 每卡收发/频率/耗时三分布动画（证据：`ui/app.js::cardHTML .card-viz`、`ui/ops.js::drawCardViz`；`tests/test_m5_visual.py`）
  - [x] 折叠态保留微型动效与关键数值（证据：`ui/index.html` `.mini-spark`；`ui/ops.js::drawMiniSparks`；`ui/style.css` `.mini-spark`/`panelPulse`）

- [x] Task 14: 按钮化控制与测试面板
  - [x] 启动/暂停/单步/调速、切换 DSL 图、导入行情（tdx/csv）、运行回测、运行测试套件、设计视图、演示模式、收起动画区（证据：`ui/index.html` `.ops-bar` 与抽屉；`ui/ops.js::bindButtons/paramsFromForm/watchJob`；`run.py::/api/control`、`/api/dsl`、`/api/data/import`、`/api/data/probe`、`/api/backtest`、`/api/tests`、`/api/design`）
  - [x] 结果就地展示：`#run-summary` 与 `#jobs.job.ok/.failed`（证据：`ui/ops.js::renderJobs`、`ui/style.css` `.ops-summary/.ops-jobs`）

- [x] Task 15: 平台编排与演示
  - [x] 设计视图：读取/写回图 JSON（增删统一体、连线、定时器）（证据：`run.py::GET/POST /api/design`；`ui/index.html` `#design-panel`）
  - [x] 演示模式隐藏文字只留动画，入口并入统一模式栏（证据：`ui/style.css` `body.present`；`ui/ops.js::togglePresent/OPS.setMode`）

- [x] Task 16: 单界面多模式（强制架构约束）
  - [x] 统一模式状态机：`OPS.mode` + `MODES` 六模式（run/design/debug/replay/simulate/present），只控制编辑权/可见性/时间源（证据：`ui/ops.js::MODES/paintMode/OPS.setMode`；`ui/index.html` `#mode-bar`）
  - [x] 单一渲染循环：仅 `ui/ops.js::frame` 持续 RAF；粒子改 `window.drawParticles(now)`、连线改 `window.drainGraphDirty()` 脏位（证据：`ui/app.js::drawParticles/drainGraphDirty`）
  - [x] 单一数据源：回放按日归档帧与逐帧流计数同由遥测采集产生，经 `/api/replay`（同源只读投影）保持同一 schema 交给 `applyTelemetry`；`digest` 只读输出（证据：`run.py::System._archive_replay/replay_payload`；`ui/ops.js::captureReplay/applyReplayIndex/rebuildReplayHist/rebuildAggHist`）
  - [x] 回放覆盖全程：按日下采样 198 日 / 3,960 帧（实测时间轴载荷 ≈78KB），可切到当日 20 帧细粒度；`#replay-label` 显示交易日序号/日期/迭代区间/粒度；拖动与播放仍走唯一 RAF（证据：实测 198 日首日 2026-01-05、末日 2026-10-30；`ui/ops.js::loadReplayDay/showReplayTimeline`）
  - [x] 成交口径修正：绩效统一体 `fills` 更名 `valuation_updates`，真实成交保留在 `MatcherBody.fills` 且与 `fill.report` 计数一致；UI 不再读取 `m.fills`（证据：`bodies/business.py::PerformanceBody`；`tests/test_m5_visual.py::test_fill_semantics_guard`）
  - [x] 行情索引收敛：非循环行情源到末端后 `index` 钉在 `days`、`exhausted=True`，不再出现 `index > days`（证据：`bodies/business.py::MarketSourceBody._run`；`tests/test_m5.py::CsvReplayTests.test_exhausted_index_stays_within_days`）
  - [x] 回放：可拖动 `#replay-range`，帧切片驱动 5 块动画 + 卡片三分布；播放/暂停/回到最新（证据：`ui/index.html` `#replay-bar`；`ui/ops.js::toggleReplayPlay/stepReplay`）
  - [x] 仿真：切到 `real/csv` 历史行情同引擎路径，`#opt-mult` ×1/×2/×4/×8 改推进间隔（证据：`ui/ops.js::ensureSimulateSource`；`run.py::/api/control` interval）
  - [x] 组件复用：顶部动画 `OPS_VIEWS` 配置表、每卡分布 `CARD_VIZ` 配置表；耗时分布升级热力直方图 + p50/p95 分位线（证据：`ui/ops.js::OPS_VIEWS/CARD_VIZ/drawLatencyDistribution`；`ui/app.js::cardHTML`）
  - [x] 回测口径标注：`#run-summary` 增加 `.rs-caliber` 区分实时/完整，实时成交改用 `fill.report` 事件计数，`/api/telemetry` 只读输出 `strategy` 参数摘要（证据：`ui/ops.js::renderRunSummary`；`run.py::System._strategy_summary`）
  - [x] 点击式编排：设计抽屉结构树 + 新增统一体/新增连线/逐行删除，全部只改同一份 DSL 并走 `applyDesign()`；设计模式应用后自动重新暂停（证据：`ui/ops.js::renderDesign/addDzBody/addDzLink/delDzBody/applyDesign`；`ui/index.html` `#design-tree`）
  - [x] 折叠态保留动画：侧栏 `<details>` 折叠后微型图持续更新且数值可读；「收起动画」改为迷你条而非 `display:none`（证据：`ui/style.css` `body.deck-off`；实测微型图签名变化）
  - [x] 前端收敛基线：固定 4 文件、总行数 7300 ≤ 7300；本轮增量用于点击式编排、口径标注与全程回放，测试断言文件数与 RAF 单点（证据：`tests/test_m5_visual.py`）
  - [x] 验证：`python -m unittest discover -s tests -p "test_*.py"` → 187 项 OK；`tests.test_m5_visual` 11 项 OK；UI 实测见 checklist L1–L17

## 验收

- [x] Task 10: 端到端验收
  - [x] 逐条核对 `checklist.md` 与 spec 的 I1–I14、可视化 V5-1~V5-10
  - [x] 运行 `python -m pytest`（或等价测试脚本）全部通过
  - [x] 启动工作台截图/自检：11 列、粒子、池阶段、E/N/O/T 面板均有数据
  - [x] 输出最终验收报告（规范符合性 + 已知开放问题）

## 任务依赖

- Task 1 → Task 2 → Task 3（引擎冻结）
- Task 3 → Task 4 → Task 5 → Task 6
- Task 4 → Task 7（业务链路可用 SDK/复合体）
- Task 3/4 → Task 8 → Task 9
- Task 10 依赖全部

## 里程碑上报节点

| 节点 | 上报内容 |
|---|---|
| MS-1 | 规范与跟踪文档定稿 |
| MS-2 | 核心引擎可运行的最小示例（M0） |
| MS-3 | 第一个业务可视化与调试视图可用（M1/M2） |
| MS-4 | 池角色与展开态可运行（M3） |
| MS-5 | 设计时工具可用（M4） |
| MS-6 | 业务链路回测可运行 |
| MS-7 | 可视化完备与端到端验收 |
| MS-8 | 可视化规范定稿（动画清单/数据来源/折叠态/验收标准） |
| MS-9 | 引擎循环 / 事件流 / 定时器堆三类动画可看 |
| MS-10 | 算子三分布动画（收发/频率/耗时）就绪 |
| MS-11 | 按钮化控制与测试面板可用 |
| MS-12 | 真实行情回测指标 + 平台整体验收 |
| MS-13 | 单界面六模式（回放时间轴/仿真快进/单一循环与组件复用）验收 |
