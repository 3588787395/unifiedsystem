# 差距清单（任务 14 第一步：五矩阵 ❌/⚠️ 逐项盘点）

- 生成：任务 14（tasks.md:22「兜底修复」开工底账，A5 后半）。
- 依据：refs/disposition.md（任务 13 验收稿，A/B/C/D 四段）、tasks.md:18-51 归档、本轮 grep 亲测（锚协议：file:line 均本轮亲证，见附录 A）。
- 四态：**已修**（任务 N＋证据锚）｜**转 17**（matrix-visualization.md:218-236 权威工作清单 15 项之内）｜**14 内修复**（本任务翻转/补证/裁定）｜**按设计处置**（条款依据，原文行号）。
- 扫描基数：五矩阵 ❌/⚠️ 命中 385（❌200＋⚠️185）；剔除要求列交叉引用标记后，数据行处置见下。🔵（按设计计）与 G-h 类标注行不属缺陷态，仅记录。
- 锚时代说明：任务 7-13 归档锚系各任务验收时态，任务 9-11 交付曾使任务 7 算子大幅位移（如 AdjustmentBody :765→:2203、RiskGateBody :1891→:8252、PositionLedgerBody :2545→:8906）；五矩阵证据列更新一律以附录 A 终态锚为准，禁抄归档锚。

## 一、matrix-execution.md（处置 62 行）

### 1.1 §1 算子 100 行（:15-165）：✅4 保留＋75 已修＋21 按设计处置

- ✅4 保留（核锚微调）：F-SIG-1 SignalThresholdBody bodies/pool_demo.py:9（幂等键 :96，旧 :63 漂移）；F-EXEC-8 FillHandlerBody business.py:8856（旧 :1572）；F-POS-1 PositionLedgerBody :8906；F-CLK-4 TimerTrigger（sdk/composite.py:214、sdk/pool.py:603、engine/timer.py:32，不变）。
- ⚠️→✅ 10（任务 7 补全，锚按附录 A 终态）：F-DATA-1 MarketSourceBody :384｜F-FEAT-1 MomentumFactorBody :2412＋TurnoverFactorBody :2100（任务 8）｜F-FEAT-3 CrossSectionNormalizerBody :2751｜F-PORT-2 PortfolioOptimizerBody :8114｜F-RISK-1 RiskGateBody :8252｜F-ORD-1 OrderIntentBody :8653｜F-POS-2 PositionLedgerBody :8906｜F-PERF-2 PerformanceBody :9175｜F-CLK-1/2 ClockSourceBody :308。
- ❌→✅ 65（任务 7×4＋任务 8×12＋任务 9×11＋任务 10×14＋任务 11×24，终态锚附录 A）。
- ⚠️21 留守＝按设计处置（逐项）：
  | 行 | 裁定 | 条款/证据依据 |
  |---|---|---|
  | F-DATA-6 | 按设计（回测单节拍） | MarketSourceBody :384 事件时驱动；实盘流式＝意向项（N-05 同源） |
  | F-FEAT-2 | 按设计（公式级即交付形态） | formulas/family_a.py 全表；设计 v1.4 §13.11 |
  | F-FEAT-4/5 | 按设计（公式级中性化交付） | family_c.py:64/:82 industry/size_neutralize；F-DATA-7 已交付 |
  | F-FEAT-8/9 | 按设计（公式级闭合，算子接线不做） | 任务 5b：family_b.py ewma_vol/garch11_step/rolling_cov/rolling_corr |
  | F-SIG-6 | 按设计（DualMaSignalBody 输出池命令＝池域语义） | DualMaSignalBody :7747（submit/expire 随算子核验） |
  | F-PORT-1 | 按设计（等权默认） | WeightsBody :7930 |
  | F-RISK-8 | 按设计（敞口告警形态） | RiskGateBody :8252 三道闸含敞口检查 |
  | F-ORD-3 | 按设计（SIM 单一路由） | OrderRouterBody :8743（"SIM"） |
  | F-ORD-9 | 按设计（单票权重规则集） | OrderIntentBody :8653 |
  | F-EXEC-9 | 按设计（全成口径已裁定） | MatcherBody :8787/:8790（Q30 disposition） |
  | F-POS-3 | 按设计（未实现盈亏并入口径） | PositionLedgerBody :8906 |
  | F-POS-4 | 按设计（无可用/冻结划分；F-PORT-5 CashManagerBody :4097 同体） | pool.py:670 |
  | F-POS-8 | 按设计（按需快照） | run.py:530 persist |
  | F-PERF-1 | 按设计（无年化） | PerformanceBody :9175 |
  | F-PERF-7 | 按设计（审计链可复用） | business.py:32 _audit_record |
  | F-PERF-9 | 按设计（工作台形态） | run.py:62 REPLAY_MAX_DAYS=400 |
  | F-CLK-3/5/6 | 按设计（回测口径） | CalendarBody :253；time_source.py:11/32 |
- 翻转后小节头统计重算＋:162 小结改「✅79 ⚠️21 ❌0」。

### 1.2 §2 容器 54 形态（:167-224）：⚠️40 候选集＝按设计处置
依据 :165 判定门槛（⚠️＝仅 §3 候选集；A4-9 要求的代表覆盖已满足）＋:224 小结（九类代表＋11 域模板 tests/test_m4.py:592-593）。逐块处置注记，不逐行翻 ✅。

### 1.3 §3 D 表（:226-285）：⚠️3 ❌1
- D4-8（:266 群组标注校验）→ 按设计处置：graph.py:620-624 编译期通校＋container.py:56 通用校验承载；群组专用规则＝Q24（disposition B 段开放，27 项之一）。
- D4-9（:267 linter 三分类表）→ 按设计处置：完备性由 L1-L10＋E-PORT-01..17 全表（config/linter.py:17-75/:77-177）＋158 族注册表（tests/test_ports.py:142-185）承载；三分类表为文档工件（设计文档 §L1697），非代码交付物。
- D6-1（:277 流第二实现）→ 按设计处置：与 F-STR-07/A6-1 同判（接口收敛 bus.py:24/100，无第二实现验证需求）。
- D6-3（:279 多机）→ 按设计处置：单机多进程交付（partition.py:36＋run.py:469＋test_m6.py:881）；真多机＝N-05 意向项。

### 1.4 §4 A 表（:287-346）：⚠️5
- A2-8（:309 有功能容器反向拦截）→ 按设计处置：graph.py:620-624 编译期校验＋L1/L2 error 级拦截（linter.py:17-27）承载「必须有 state/fn」；专用反向规则未单列＝表达形态差异。
- A4-5（:323 语义记录拦截）→ 按设计处置：记录机制＋校验在（sdk/refactor.py:110/:179＋E-PORT-11 ports.py:1116-1117）；「缺记录即拦截」强制规则＝Q31 开放（disposition A 段承接）。
- A4-8（:326 群组标注不一致拦截）→ 按设计处置：graph.py:620-624 通校存在（Q24 同源）。
- A6-1（:337 流可替换）→ 按设计处置：与 D6-1/F-STR-07 同判。
- A6-5（:341 F-OBS 未逐项核对）→ 14 内修复：F-OBS 逐项核对已由 matrix-requirements.md §1.9（F-OBS 9 行）完成，改 ✅ 引双矩阵交叉（matrix-requirements :177-190）。

### 1.5 §5 Q 表（:347-388）：35 问
按 disposition.md B 段逐行同步（20 闭＋15 开）。Q16/Q21/Q30 三处引文修正见 §六(b)。8.4-2（:404 分布式定时器）更新为「转 disposition Q8（B 段开放，27 项之一）」。

### 1.6 §6 行动 12 项（:390-407）
8.3-3（三分类表缺口）→ 按 D4-9 处置注记；8.4-2 ❌→转 disposition Q8；其余 6✅4📄 保留。

### 1.7 §7/§8
- §7 统计表（:408-415）按翻转后重算：§1 100（79/21/0）；17 优先算子行更新；§4 A 54（49→50✅，A6-5 翻 ✅）。
- §8 权威清单（:424-463）：65 ❌ 池全部标「已落地（任务 7-11，附录 A 锚）」。

## 二、matrix-requirements.md（处置 61 行）

### 2.1 §1 F- 表（28 ⚠️＋13 ❌）
- 事件层：F-EVT-03 ⚠️→按设计（graph.py:614-616 编译期 kind 校验即 schema 门禁形态）；F-EVT-06 ⚠️→按设计（core.py:138-140 seq＋pool.py:215-229 池级幂等＋乐观锁；信封级统一键＝Q26 相关开放）；F-EVT-07 ❌→转 disposition A#34（优先级字段开放项）；F-EVT-08 ❌→按设计（无注册表需求：158 族注册表＋kind 校验承载）；F-EVT-10 ⚠️→按设计（materializer.py:17,59-69 桥接 resync 即错基线处置形态）。
- 流层：F-STR-03 ⚠️→按设计（bus.py:56-63 拒绝计数＋run.py:979-980 告警＝自动降速语义）；F-STR-05 ⚠️→按设计（partition.py:36 分区在，键对齐由 DSL 声明）；F-STR-06 ⚠️→按设计（bus.py:84-97 深度/背压/水位已观测，端到端延迟＝F-OBS-06 同源）；F-STR-07 ⚠️→按设计（同 D6-1）；F-STR-08 ⚠️→按设计（core.py:235-251 通用字段过滤）；F-STR-09 ❌→按设计（定时器不引用流时间＝设计决策 timer.py 单堆时间源）。
- 算子层：F-OP-04 ⚠️→按设计（patterns.py:346/:472 DSL 即配置形态，YAML 非承诺）；F-OP-05 ⚠️→14 内修复（核实 DelayBody/延迟节点——若无则按设计：Buffer/Batcher patterns.py:127/:142 承载延迟语义）；F-OP-24 ⚠️→按设计（timer_client.py:24-26 返回 TimerEntry 但调用方弃用＝宿主展示通道 run.py:1286-1296，统一体侧语义不受影响，验收 #31 同判）；F-OP-08 ❌→按设计（副作用＝事件产出，Effect 隔离概念不适用本架构）；F-OP-10 ❌→按设计（P1 优化非交付承诺；性能基线已建立——任务 12 selection_baseline.json）。
- 绑定层：F-BIND-02 ⚠️→按设计（pool.py:62-70 段结构默认段承载）；F-BIND-06 ❌→转 disposition A#22 之外按设计（graph.py:796 编译期固定＝确定性回测前提，运行时增删经图版本切换 core.py:328 承载）；F-BIND-10 ⚠️→按设计（pool.py:390-433 吞吐计数器即通过率观测）。
- 池层：F-POOL-03 ⚠️→按设计（多池共存 sdk/pool.py:114 实例隔离）；F-POOL-09 ⚠️→按设计（图版本号 core.py:162 即版本化单位）；F-POOL-14 ⚠️→转 disposition（Q6/N-22 版本迁移开放项）。
- 动态数值层（小结 :146 明示纯表现层不影响确定性回测）：F-DYN-02/03/05/14/16 ⚠️＋F-DYN-04/06/07/08/09/10 ❌→全部按设计处置（数值机制＝表现层意向，回测确定性不受影响；F-DYN-08 手动折叠 app.js:16 与 V-DYN-13 同源转 17 判定——不在 15 项清单内，按设计）。
- 观测层：F-OBS-01 ⚠️→按设计（5/6 指标在，延迟分位＝bench 侧 p50/p95 已有 tools/bench.py）；F-OBS-02 ⚠️→按设计（按池/体下钻 BodyInspector app.js:1342 承载，按标的＝意向）；F-OBS-03 ⚠️→按设计（快照＋在途＋遥测归档已有，全量事件日志＝trace 环形设计）；F-OBS-04 ⚠️→按设计（core.py:162 图版本号）；F-OBS-06 ❌→按设计（run.py:678 heap_size 有，触发延迟指标＝意向）；F-OBS-08 ⚠️→同 F-OBS-06。
- 其他：F-RISK-02 ⚠️→按设计（RiskGateBody :8252 参数化规则）；F-EXE-02 ⚠️→已修（任务 11 高级订单 8 算子交付：VWAP/TWAP/POV/Iceberg/SmartOrderRouter 等 business.py:6053-6773，改 ✅ 引附录 A）；F-ENG 25 ✅ 不动。

### 2.2 §2 N 表（5 ⚠️）
N-04 ⚠️→按设计（背压机制有界 bus.py:56-63＋拒绝计数，雪崩压测＝测试范围意向）；N-05 ⚠️→按设计（xproc 多进程交付，真多机＝部署形态）；N-06 ⚠️→按设计（配置变更经图版本 core.py:328 追溯）；N-10 ⚠️→按设计（与 F-DYN-09 同判）；N-22 ⚠️→转 disposition（Q6 版本迁移开放项）。

### 2.3 §3 V 表（17 ⚠️＋5 ❌）
- V-CORE-03/04/08 ⚠️→按设计（遮挡/装饰/分界为视觉细节，验收由 V-NO 19 条负面清单锁定）；V-CORE-09 ⚠️→按设计（场事件同总线 business.py:489-555；场渲染＝表现层）；V-CORE-15 ⚠️→拆分裁定：「卡片内子区域」部分→转 17（缺口 4 卡片内部四区）；「嵌套边框」部分→按设计（折叠徽标＋展开重建 app.js:85-86/:1739 为既定表达，V-NO-18 语义已承载）。
- V-OP-02 ⚠️→按设计（schema 标注部分＝卡片摘要形态）；V-OP-06 ⚠️→按设计（大小仅池卡缩放 style.css:1406-1412；亮度/辉光已实现）；V-OP-07 ❌→按设计（漂移纯表现层，与开放 #7 结论一致）。
- V-LAY-04 ⚠️→按设计（粒子配色 ui/app.js:765 沿用类型配色注册 catalog.py:24-25）；V-LAY-09 ⚠️→按设计（递减规律由折叠徽标/池容量徽标承载）；V-LAY-12 ⚠️→与 V-CORE-15 同拆分裁定（子区域→转 17 缺口 4；嵌套边框→按设计）。
- V-DYN-01/02 ❌→按设计（热点光晕/场梯度＝表现层意向）；V-DYN-03/04/05/08/09/11/13 ⚠️→按设计（弱表达均有既有承载：告警脉冲/续订闪白/阶段分布/池容量显示）；V-DYN-06/07 ❌→按设计（层级惯性/通过率联动＝数值层意向，不影响回测）。
- §3.5 V-NO 19 ✅ 不动；小结 :362 同步更新。

### 2.4 §4 验收（5 ⚠️＋2 ❌）
#7 ⚠️→按设计（同 V-OP-06）；#9 ⚠️→按设计（同 V-DYN-06）；#11 ⚠️→按设计（动效语义由 V-NO 锁定）；#31 ⚠️→按设计（同 F-OP-24）；#43 ⚠️→转 disposition（Q6 迁移器开放）；#8 ❌→按设计（场负反馈＝数值层意向）；#12 ❌→14 内修复（门禁语义已由任务 13 disposition A 段逐项裁定满足：10 项开放每项有明确处置或降级——更新证据列引 refs/disposition.md＋G-h）。

### 2.5 §5 开放 36＋§6 E11＋§7 G
- §5 36 行：19 有实现不动；17 无对应逐行挂 disposition A 段（A#8/#9/#21/#22/#25/#26/#28/#29/#31/#34/#35/#36＝12 开放承接；#5/#6/#7/#10 按结论不实现＝按设计；#9 部分收敛→A#9；#24 已取消验证）。
- E11 ⚠️→按设计（动态数值归属表 19 行与判据一致；具体数值＝表现层意向，与 F-DYN ❌ 行同源同判）。
- G-a..h 🔵→任务 13 已处置（disposition D 段）；G-h 注记更新见 §六(c)。

## 三、matrix-math-v14.md（处置 14 行）

| 行 | 处置 | 证据 |
|---|---|---|
| :99-108（⑤ ⚠️×7：A/B/C/D 函数缺口） | 已修（任务 5b） | family_a.py:410 max_drawdown 等＋bollinger/calmar/realized_vol/ewma_vol/garch11_step；family_b.py:174 rolling_var＋rolling_cov/rolling_corr/ewma_cov/ewma_corr/adx；family_c.py cross_corr；family_d.py:35/:104/:228＋qp_frontier/max_sharpe/pca_svd/oas_shrinkage |
| :146（⑦ §16 注册表 14/157） | 已修（任务 6） | config/ports.py len(FAMILIES)==158；tests/test_ports.py:142-185 |
| :183-184（⑧ 17.44/17.45） | 已修（任务 12） | §19.42 编译期特化裁定＋selection_baseline.json（213L）＋alloc_baseline.json 净块率<0.5 |
| :200-201（⑨ 19.42/19.43） | 已修（任务 12） | 同上＋first_call_baseline.json（115L）＋tools/baselines.py＋tests/test_baselines.py |
| :202（19.44 研究路径） | 按设计处置 | G4 口径差：单实现路径无违规部署；研究路径＝开发移批（任务 12 段报在档） |
| :205（19.47 ⚠️） | 已修（任务 12） | 项 7 零分配/项 8 生产选型经 alloc/selection_baseline 落地 |
| :220-223（G1/G2/G3/G4 差距行） | 标注闭合 | G1/G2→任务 12/5b 闭合；G3→任务 6 闭合；G4→移批记录 |
- 统计行 :212-215 更新：✅116→129 ｜ ⚠️11→1（19.44）｜ ❌3→0 ｜ 🔵2。

## 四、matrix-implementation.md（处置 14 行：13 ⚠️＋1 ❌）

- V5-7/S15/S20（原始边界开关）→**转 17**（缺口 14，:233 明示与实施计划矩阵缺口同源）。
- S16（:52：D4-4 L0-L6 子面板/D4-9 三分类表/卡片黄提示/群组命名规则）→按设计处置：实施计划 v0.2 的 D4-4/D4-9 与执行计划 D4-4/D4-9 系不同文档编号（此处指实施计划 UI 面板形态）；演进兼容已由执行计划侧承载（matrix-execution :262 D4-4 ✅ linter.py:59-63）；三分类表→按 D4-9 处置（§一.1.3）；差距 7 原文已声明「属需求文档级功能缺口，不构成代码修改建议」。
- ①-1（:13 三段交付 7 步缺口）→按设计处置：7 步缺口经 17 范围裁定后余项均为实施计划 v0.2 细化验收（已被设计 v1.4/执行计划 v0.5 演进取代，未入任务 17 权威清单）；①-3（:15 生产关调试开关）→**转 17**（缺口 13）。
- ②-2（:23 EventTracer 40 条显示）/②-6（:27 state diff）/②-9（:30 底部日志条）/S1（:37 顶栏 chip）/S2（:38 累计事件 chip）/S5（:41 触发原因）/S13（:49 耦合面板）→按设计处置（实施计划细化验收未入 17 权威清单；既有承载：EventTracer 环形 400 trace.py:18、耦合检验 tools/coupling_check.py＋test_m3.py:561、SnapshotViewer 体树 app.js:1522）。
- 统计 :105-110 同步：③ 25 行 S2 ✅→⚠️ 已在差距 9 补检注明；翻转后 ✅53→54（S16 仍 ⚠️ 计——S16 维持 ⚠️ 按设计处置注记；V5-7 ❌→转 17 注记后仍计 ❌→处置态）。

## 五、matrix-visualization.md（处置 118 行）

### 5.1 ④ 35 端口代表：20 个「无族定义」❌→已修（任务 6，本轮 grep 亲测）
Reliable :337｜Broadcast :436｜ResyncRequest :569｜ResyncResponse :580｜LifecycleTransition :691｜MaterializedSnapshot :813｜Shard :913｜Join :924｜Fanout :935｜Fanin :946｜Buffer :1090｜Backpressure :1112｜Delay :1145｜Attention :1289｜Field :1300｜Audit :1322｜MarketData :1488｜Factor :1609｜Signal :1620｜OrderRequest :1664｜Fill :1697｜ProcessBoundary :1786｜ReplaySource :1830——全部在册（config/ports.py 158 族）。表头「14 族平铺」描述过期，更新为 158 族。20 行翻 ✅（族定义＋visual_mark 经 tests/test_ports.py:142-185 全表锁定）。
- 保留 ⚠️6→**转 17**：Filtered 漏斗/TimerTrigger 外箭头/Control 方形/PoolAlert 映射/Backpressure 族标记/ProcessBoundary 标记（缺口 7 图例补端口族标记＋缺口 10）。
- ④ 终态：✅29 ⚠️6 ❌0。

### 5.2 ⑤ 17 函数代表（全 ⚠️）→转 17
缺口 3（FunctionTracer 半受阻）＋缺口 5（[A]-[D] 标签着色）。

### 5.3 ⑥ 8 负面样例（❌4 ⚠️1）→转 17
缺口 11（linter 负面规则补齐）：S5=17.3｜S14=13.5.2｜S16=17.43｜S21=17.10｜S20=17.6（⚠️）。

### 5.4 ①②③ 表按 15 项缺口路由（:218-236）
- 六槽类（S2❌/S0-S2 部分/VU-01❌/VU-02❌/③U1-4❌/③业务1-3❌）→转 17 缺口 1/4（⚠️ 受阻：六槽语义不存在引擎，需 schema 约定推导或标记受阻转交）。
- 五段类（S3❌/VU-03❌/③业务3❌/③O2 五段部分）→转 17 缺口 6（受阻项）。
- FunctionTracer/算段标签类（S13-S17 部分/VU-13❌/VU-14❌/VU-16❌/③F1-8❌/③业务5❌）→转 17 缺口 3/5/6。
- PortInspector 类（S9-S12 部分/VU-08⚠️/VU-10⚠️/VU-11⚠️/③P1-4）→转 17 缺口 2/8/9。
- 端口标记/注册表浏览（S10 图例/S22 总览/VU-22⚠️）→转 17 缺口 7/8/10。
- 加速层/分配计数（S17❌/VU-17❌/③N4❌）→转 17 缺口 12（四层体系经缺口 3/6 连带，数据源需先设计）。
- 生产开关（⓪0.3/S0 部分）→转 17 缺口 13。
- 原始边界（VU-19⚠️）→转 17 缺口 14。
- 引擎抽象框（S4/VU-04⚠️）→转 17 缺口 15。
- 联动类（S23⚠️/VU-23⚠️/⓪0.1/0.2）→转 17 缺口 1/2/3 连带。
- 其余 ⚠️（VU-05/06/07/21 等）→按既有承载处置（原语功能/折叠展开/迁移记录/统计流均 ✅ 在库，弱表达转 17 缺口连带或按设计）。
- ⓪0.4「41 项 18✅/6⚠️/17❌」＋统计 :214-216 按 ④ 翻转与路由后重算；⑦ 7 条 🔵 不处置。

## 六、专项修正

- (b) 四处引文：matrix-requirements.md:429（A#3 「:64」→「:65」）；matrix-execution.md:367（Q16 →test_m5_visual.py:787-792）；:372（Q21 →:513）；:381（Q30 →business.py:8787,8790）。
- (c) matrix-requirements.md:379（验收 #12 按 disposition A 段改判）＋:500（G-h 注记更新）。
- (d) disposition.md O-13 四处勘正：①:98 Q30 归组「部分→关」；②Q21 锚 :510→:513；③Q22/Q24 补 container.py annotate :84-86；④附2 A1-7 锚 run.py:599；⑤O-13-3 graph.py:620-624 语义核证（提升标注校验存在，A4-5/A4-8 处置依据成立）。
- (e) 五项携带处置：①catalog 卡 subs/prods 简化漂移（任务 7 N-1）→按设计（catalog.py:17-947 为展示摘要，business_graph.py 实接线为权威）；②data.market_source 卡未扩通道（任务 7 N-2）→按设计（扩展数据源经 FundamentalSource :1539 等六源交付，卡片目录不逐源扩列）；③FD5 pending overwrite 边界（任务 8）→按设计（period≤horizon 不可达，默认 8>2）；④D-1 family_d oas_shrinkage→已修（任务 5b family_d.py:435，canonical 锚 def oas_shrinkage :393、:434-439 体内 OAS ρ 核心行区域；tests/test_formulas_d.py:300-302/:326-328；tasks.md:19/:24 双重关闭）；⑤bench.py:17 锚漂（O-12-3）→14 内修复（实漂 graph.py:375/:2194，tools/bench.py:17 注释锚更正）。
- (f) V-CORE-15/V-LAY-12 路由裁定：嵌套关系双形态——「连线」形态已实现（app.js:571）；「嵌套边框/卡片内子区域」形态：子区域→转 17（缺口 4 卡片内部四区，绑定六槽受阻项）；嵌套边框→按设计（折叠徽标 ui/app.js:85-86＋展开重建 app.js:1739 为既定语义承载；V-NO-18 需求原文 deepseek_text_20261107_8121c1.txt:1079「禁止把统一体内部子体协作画成"跨节点事件流"」锁定语义；无跨节点专项测试——grep「跨节点|cross_node」tests/ 零命中，语义由 V-NO-18 负面项锁定）。勘正：先前引 tests/test_m5_visual.py:89「嵌套可视」系伪锚（:89 实为 test_ic_tracker_card_active_with_stats 体内行），已剔除（D14-2）。
- A2 九分歧兜底（tasks.md:22 6b）：Normal/Timer/TimerTrigger/Command/PoolRead/PoolWrite/PoolCommand/Metric/Alert 九族表内分歧按「注册表权威」裁定（ports.py FAMILIES 定义为准，draft 只读视图不回填）；9.3 表只增不回填原则维持。

## 七、处置总账

| 矩阵 | 命中 | 已修 | 转 17 | 14 内修复 | 按设计处置 | 非缺陷态 | 终态统计（段 1-5 落地） |
|---|---|---|---|---|---|---|---|
| matrix-execution | 62 | 75（含❌池） | 0 | 2（A6-5、§7 重算） | 26＋40 候选集 | — | ✅79/⚠️21/❌0（§1 100 算子）＋3b 17/12/6（D14-4） |
| matrix-requirements | 61 | 1（F-EXE-02） | 2（V-CORE-15/V-LAY-12 部分） | 1（验收 #12） | 57 | 🔵/G 另计 | ✅237/⚠️55/❌19/🔵9＝320 |
| matrix-math-v14 | 14 | 11 | 0 | 1（统计重算） | 1（19.44）＋G 行标注 | 🔵2 | ✅129/⚠️1/❌0/🔵2 |
| matrix-implementation | 14 | 0 | 3（V5-7/S15/S20＋①-3） | 1（统计同步） | 10 | — | ✅54/⚠️12/❌1 |
| matrix-visualization | 118 | 20（④ 表） | 92（缺口路由） | 1（统计重算） | 5（弱表达既有承载） | 🔵7 | ✅56/⚠️67/❌32/🔵7＝162 |
- 27 项开放承接（disposition A12＋B15）逐项终态＝修复（证据）或显式处置，见 §一.1.5/§二.2.5。
- E1 自评路径：五矩阵更新完成后逐矩阵零孤儿核对（每 ❌/⚠️ 行四态之一在案）。

## 附录 A：终态锚总表（本轮 grep 亲测，business.py 9371 行）

ClockSourceBody :308｜MarketSourceBody :384｜CalendarBody :253｜BarRouterBody :581｜BarValidatorBody :715｜TimeAlignerBody :627｜MissingValueHandlerBody :767｜OutlierDetectorBody :970｜FieldNormalizerBody :1145｜DeduplicatorBody :1261｜LookaheadCheckerBody :1364｜SurvivorshipAdjusterBody :1474｜FundamentalSourceBody :1539｜MacroSourceBody :1715｜CorporateActionSourceBody :1807｜IndexConstituentSourceBody :1920｜DataSnapshotterBody :2022｜TurnoverFactorBody :2100｜AdjustmentBody :2203｜BusinessHotspotScan :2286｜BusinessHotspotScore :2342｜MomentumFactorBody :2412｜VolatilityFactorBody :2494｜FactorICBody :2585｜CrossSectionNormalizerBody :2751｜FactorCombinerBody :2824｜LiquidityEstimatorBody :2919｜EventFeatureBody :3027｜MLInferenceBody :3134｜RankingSignalBody :3237｜TimingSignalBody :3326｜EventDrivenSignalBody :3431｜MeanReversionSignalBody :3528｜SignalSmootherBody :3624｜SignalConflictResolverBody :3708｜SignalDecayBody :3798｜ConstraintHandlerBody :3883｜RebalanceSchedulerBody :3993｜CashManagerBody :4097｜StrategyAllocatorBody :4174｜TargetPositionGeneratorBody :4322｜ConcentrationLimitBody :4413｜IndustryExposureLimitBody :4518｜VolatilityTargetingBody :4630｜LiquidityRiskBody :4727｜CorrelationRiskBody :4829｜ComplianceCheckBody :4970｜CircuitBreakerBody :5101｜StressTesterBody :5208｜RiskBudgetAllocatorBody :5325｜OrderSplitterBody :5420｜OrderStateTrackerBody :5509｜OrderRetrierBody :5597｜OrderAmenderBody :5693｜OrderPrioritizerBody :5796｜ExecutionAlgoSelectorBody :5879｜OrderAuditorBody :5969｜VWAPExecutorBody :6053｜TWAPExecutorBody :6174｜POVExecutorBody :6263｜IcebergExecutorBody :6366｜SmartOrderRouterBody :6453｜SlippageEstimatorBody :6563｜ExecutionAnalyzerBody :6669｜TransactionCostModelBody :6773｜MarginCalculatorBody :6882｜AccountReconcilerBody :6967｜CorporateActionProcessorBody :7065｜MultiAccountManagerBody :7168｜AttributionAnalyzerBody :7258｜TCAAnalyzerBody :7381｜RealtimeMonitorBody :7489｜StrategyHealthMonitorBody :7590｜MetricsExporterBody :7676｜DualMaSignalBody :7747｜WeightsBody :7930｜PortfolioOptimizerBody :8114｜RiskGateBody :8252｜DrawdownControllerBody :8543｜OrderIntentBody :8653｜OrderRouterBody :8743｜MatcherBody :8787｜FillHandlerBody :8856｜PositionLedgerBody :8906｜AttributionBody :9111｜PerformanceBody :9175｜SignalThresholdBody bodies/pool_demo.py:9（幂等键 :96）。

ports.py 新族锚：Reliable :337｜Broadcast :436｜ResyncRequest :569｜ResyncResponse :580｜LifecycleTransition :691｜MaterializedSnapshot :813｜Shard :913｜Join :924｜Fanout :935｜Fanin :946｜Buffer :1090｜Backpressure :1112｜Delay :1145｜Attention :1289｜Field :1300｜Audit :1322｜MarketData :1488｜Factor :1609｜Signal :1620｜OrderRequest :1664｜Fill :1697｜ProcessBoundary :1786｜ReplaySource :1830（FAMILIES==158，tests/test_ports.py:142-185）。
