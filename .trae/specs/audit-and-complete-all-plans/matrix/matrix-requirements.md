# 需求规格 v0.7 ↔ 仓库实现对照矩阵（任务 1）

- **输入**：`refs/requirements-v07-map.md`（236 行映射，下称「映射」）＋ `docs/deepseek_text_20261107_8121c1.txt`（需求规格 v0.7 原文，下称「原文」；行号 L 均指此文）。
- **对照仓库**：`engine/ sdk/ config/ bodies/ runtime/ backtest/ ui/ tests/ tools/ run.py`（本会话只读审计，engine/ 与 sdk/ 零改动）。
- **口径**：F-146 ／ N-31 ／ V-71 ／ 验收 50 ／ 开放 36 ／ E-14 ／ G(a)-(h)，共 356 行。
- **状态图例**：✅ 已实现（附本会话 read/grep 的 file:line 证据）｜⚠️ 部分实现或有出入｜❌ 未实现｜🔵 按设计处置（意向/待评审项）｜📄 文档性条目。
- **判定基准**（同任务 3）：统一体＝body 实现＋图 DSL 可实例化＋端口族已注册＋≥1 行为测试；仅公式未接线＝⚠️；未能核实处写「未核实」，不臆造。
- **测试基线**（任务 12 后）：`Ran 1014 tests in ~232s, OK`（全量 1014；另有 E2E `Ran 32 tests, OK`；原始基线 `Ran 344 tests in 137.600s, OK` 系任务 7 前旧值）。

## 1. 功能需求 F（146 条）｜✅113 ⚠️27 ❌6（任务 14 兜底处置后：F-EXE-02 ⚠️→✅ 任务 11 交付；其余 40 ⚠️/❌ 行逐项按设计处置或开放承接；任务 19 将 F-DYN-04/06/07/08/09/10 六行 ❌→✅——场动态数值层，见 §1.6 各行；任务 20 将 F-OBS-06 ❌→✅ 并对 F-EVT-07 终局评估保持 ❌ 加固——滞后/跳过只读观测，见 §1.9 各行）

### 1.1 事件与信封 F-EVT（11 条）｜✅6 ⚠️3 ❌2

| 编号 | 原文行 | 要求 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-EVT-01 | L778-788 | 统一信封：跨统一体信息皆为事件 | ✅ | engine/envelope.py:13,17 | 八字段 id/ts/seq/cat/kind/subject/payload/meta |
| F-EVT-02 | L778-788 | 类别收敛为五类 | ✅ | engine/envelope.py:10 | CATS=("Cmd","Evt","St","Tmr","Ctrl") |
| F-EVT-03 | L778-788 | 每 kind 有 schema 定义并版本化 | ⚠️ | config/graph.py:614-616 | kind 编译期校验即 schema 门禁形态，与流契约 SEM_*（config/ports.py:148-303）共同承载。按设计处置（任务 14 兜底裁定） |
| F-EVT-04 | L778-788 | 差异经 kind+subject+payload 参数化 | ✅ | engine/envelope.py:13-27 | |
| F-EVT-05 | L778-788 | 事件不可变 | ✅ | engine/envelope.py:16-27 | frozen dataclass；id=uuid4 |
| F-EVT-06 | L778-788 | 去重（幂等键）与重放 | ⚠️ | engine/core.py:138-140；sdk/pool.py:215-217,218-229 | seq 全局单调＋池级幂等键＋乐观锁承载；信封级统一键＝Q26 相关开放。按设计处置（任务 14 兜底裁定） |
| F-EVT-07 | L778-788 | 事件带优先级 | ❌ | engine/envelope.py:13 | 任务 20 评估终局（2026-11-22，条款 :784「F-EVT-07 事件带优先级」）：信封恰八字段冻结无优先级字段（envelope.py:13）、总线纯 FIFO 注册序投递（bus.py:141-146；core.py:199-203）、背压只拒不排（bus.py:56-63）——真实现必改信封八字段不变量或投递序，破事件计数/顺序确定性锚（test_bench.py:85-86,120-122）；meta 带优先级无消费方＝装饰，config 级仅流/kind 级配置非事件本体＝硬凑。保持 ❌ 开放承接：A#34（disposition.md:50，开放记录非裁定）＋Q20（:81，P2 无结论） |
| F-EVT-08 | L778-788 | 事件字典注册表＋版本兼容检查 | ❌ | config/graph.py:614-616 | 按设计处置（任务 14 兜底裁定）：158 端口族注册表（config/ports.py；tests/test_ports.py:142-185）＋kind 编译期校验承载版本兼容语义，无独立事件字典需求 |
| F-EVT-09 | L778-788 | 流契约声明载荷语义 | ✅ | engine/bus.py:20-33；config/ports.py:148-303 | StreamSpec.semantics＋14 端口族 SEM_* |
| F-EVT-10 | L778-788 | delta 流声明基线；错基线 resync 全量 | ⚠️ | sdk/materializer.py:17,59-69 | Snapshot/Delta 桥接 resync 即错基线处置形态。按设计处置（任务 14 兜底裁定） |
| F-EVT-11 | L778-788 | 订阅可声明过滤条件 | ✅ | engine/core.py:235-251；bodies/business.py:555 | 通用字段白名单过滤（不涉业务值），HotspotScore 在用 |

小结（任务 14 兜底处置后；任务 20 评估收口）：信封/五类/不可变/流契约扎实；事件元数据层缺口逐项处置——F-EVT-03/06/10 按设计（既有机制承载）、F-EVT-07 开放承接（disposition A#34；任务 20 评估终局保持 ❌：改信封八字段或投递序必破确定性锚，见该行）、F-EVT-08 按设计（158 族注册表＋kind 校验承载）。零未处置。

### 1.2 流 F-STR（9 条）｜✅3 ⚠️5 ❌1

| 编号 | 原文行 | 要求 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-STR-01 | L791-799 | 流声明 schema/分区键/顺序/缓冲/投递语义 | ✅ | engine/bus.py:24-33 | StreamSpec 六元组 |
| F-STR-02 | L791-799 | 默认有界队列 | ✅ | engine/bus.py:31-33 | BUFFER_BOUNDED＋capacity=64 默认 |
| F-STR-03 | L791-799 | 背压反向传导 | ⚠️ | engine/bus.py:56-63；run.py:979-980 | 满则拒绝＋计数告警＝自动降速语义。按设计处置（任务 14 兜底裁定） |
| F-STR-04 | L791-799 | 行情可丢弃旧快照；订单/成交阻塞或告警 | ✅ | engine/bus.py:52-63 | BUFFER_LATEST 满则丢最旧＋dropped++；BOUNDED 拒绝＋backpressure++ |
| F-STR-05 | L791-799 | 分区键与池分组键可对齐 | ⚠️ | engine/bus.py:29；runtime/partition.py:36 | key 默认 subject，键对齐由 DSL 声明。按设计处置（任务 14 兜底裁定） |
| F-STR-06 | L791-799 | 水位/延迟/丢弃数/背压次数可暴露 | ⚠️ | engine/bus.py:84-97 | 深度/背压/水位已观测，端到端延迟＝F-OBS-06 同源。按设计处置（任务 14 兜底裁定） |
| F-STR-07 | L791-799 | 流实现可替换 | ⚠️ | engine/bus.py:24-33 | 接口收敛即交付（与 D6-1/A6-1 同判）。按设计处置（任务 14 兜底裁定） |
| F-STR-08 | L791-799 | 流契约声明载荷语义与过滤点 | ⚠️ | engine/bus.py:20-33；engine/core.py:235-251 | core.py:235-251 通用字段过滤承载过滤点。按设计处置（任务 14 兜底裁定） |
| F-STR-09 | L791-799 | 流维护待发事件时间供定时器参考 | ❌ | engine/bus.py:80-82；run.py:559-566 | 定时器不引用流时间＝设计决策（engine/timer.py 单堆时间源）。按设计处置（任务 14 兜底裁定） |

小结（任务 14 兜底处置后）：六元组与丢弃/背压策略扎实；F-STR-03/05/06/07/08 按设计（既有机制承载）、F-STR-09 按设计（单堆时间源决策）。零未处置。

### 1.3 统一体与算子 F-OP（30 条）｜✅25 ⚠️3 ❌2

| 编号 | 原文行 | 要求 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-OP-01 | L802-840 | 统一节点契约 | ✅ | engine/body.py:39；engine/core.py:212 | fn(state,events)→(state,events) |
| F-OP-02 | L802-840 | 递归包含子统一体所有形态＝组合 | ✅ | sdk/composite.py:32,45 | 子统一体内嵌列表 |
| F-OP-03 | L802-840 | 统一体注册表：配置即图 | ✅ | config/graph.py:562-593,796 | TYPE_FACTORIES 30 类＋compile_graph |
| F-OP-04 | L802-840 | 图描述 DSL/YAML/代码 | ⚠️ | config/patterns.py:346,472 | DSL 即配置形态，YAML 非承诺。按设计处置（任务 14 兜底裁定） |
| F-OP-05 | L802-840 | 分支/汇聚/旁路/延迟节点 | ⚠️ | bodies/business.py:581；config/patterns.py:24,137 | 分支（BarRouterBody :581）/汇聚/旁路有；延迟节点核实（任务 14）：无独立 DelayBody（grep「Delay」零命中）——延迟语义由 buffer 流语义模板（patterns.py:24）＋c.buffer 计数缓冲（:137）承载。按设计处置 |
| F-OP-06 | L802-840 | 引擎负责拓扑/背压/树形快照/回放/唯一定时器 | ✅ | engine/core.py:146-192；engine/timer.py:209-241 | iterate 单循环五阶段 |
| F-OP-07 | L802-840 | 有状态统一体 state 外置 StateStore | ✅ | engine/store.py:8；run.py:544-549 | 字节级分片 |
| F-OP-08 | L802-840 | 副作用经 Effect 隔离 | ❌ | 全仓 grep「Effect」无匹配 | 按设计处置（任务 14 兜底裁定）：副作用＝事件产出，Effect 隔离概念不适用本架构 |
| F-OP-09 | L802-840 | 统一体无绝对前后 | ✅ | engine/core.py:150,199-203 | 按流顺序与订阅表顺序投递 |
| F-OP-10 | L802-840 | 融合优化（P1） | ❌ | 全仓 grep「融合」无匹配 | 按设计处置（任务 14 兜底裁定）：P1 优化非交付承诺；性能基线已建立（任务 12 artifacts/bench/bench_baseline.json） |
| F-OP-11 | L802-840 | 订单状态机/撮合/清算＝受约束状态机统一体 | ✅ | bodies/business.py:8653,8743,8787,8856 | OrderIntent/OrderRouter/Matcher/FillHandler（任务 14 锚勘正：原 :1383-1572 系任务 8 扩容前旧锚） |
| F-OP-12 | L802-840 | 引擎契约唯一 fn(state,events)→(state,events) | ✅ | engine/core.py:212-216 | _deliver 调 body.fn |
| F-OP-13 | L802-840 | 循环内禁止按角色/类型分派 | ✅ | tests/test_m0.py:260 | BANNED 词表测试锁定 |
| F-OP-14 | L802-840 | 新动态机制必须作统一体/事件/算子库组件 | ✅ | bodies/business.py:489-555 | 热点扫描/打分均为统一体 |
| F-OP-15 | L802-840 | 图版本切换只在引擎唯一变更点 | ✅ | engine/core.py:153,297,328,337 | iterate 帧尾 _switch_version；stage/apply 两段式 |
| F-OP-16 | L802-840 | 统一体间不直接调用/不共享可变状态 | ✅ | tests/test_m2.py:357 | 解耦检验；内部子体直接访问＝内聚（composite） |
| F-OP-17 | L802-840 | 执行计划编译期生成 | ✅ | config/graph.py:796 | compile_graph 产订阅表/路由表 |
| F-OP-18 | L802-840 | state schema 由统一体定义，引擎不感知 | ✅ | engine/store.py:8；engine/core.py:210 | 引擎只经 serialize 拿字节 |
| F-OP-19 | L802-840 | 通用语义由算子库组件提供 | ✅ | sdk/（pool/lifecycle/entity_store/timer_client）；config/patterns.py | SDK 统一保证 |
| F-OP-20 | L802-840 | 共享信息必须建模为事件 | ✅ | bodies/business.py:545-555 | field.update 事件（热点打分） |
| F-OP-21 | L802-840 | 实体状态 EntityStore | ✅ | sdk/entity_store.py:20,58 | schema/version/entities |
| F-OP-22 | L802-840 | 状态更新 SDK 受控原语 | ✅ | sdk/entity_store.py:58；sdk/lifecycle.py:83,88 | 原语变更并 version+1 |
| F-OP-23 | L802-840 | 流出语义流契约声明；桥接由物化统一体 | ✅ | sdk/materializer.py:17,59-69 | Snapshot→Delta 桥接 |
| F-OP-24 | L802-840 | SDK 注册 (body_id,kind,interval,end_time)，不返回 next_trigger | ⚠️ | sdk/timer_client.py:24-26；engine/timer.py:106,132 | register 返回 TimerEntry 但调用方弃用＝宿主展示通道（run.py:1286-1296），统一体侧语义不受影响（验收 #31 同判）；续订闭环仍在引擎。按设计处置（任务 14 兜底裁定） |
| F-OP-25 | L802-840 | 激活与计算区分 | ✅ | engine/core.py:203-212 | 激活＝订阅匹配送达；计算＝fn 处理 |
| F-OP-26 | L802-840 | 算子/池是角色描述非节点类型 | ✅ | config/catalog.py:24-25；sdk/pool.py:64 | 角色＝schema 标注；折叠内嵌/展开独立均可 |
| F-OP-27 | L802-840 | 生命周期状态机定义在池角色 state schema | ✅ | sdk/pool.py:64,270-496 | 阶段转换全在 state 操作内 |
| F-OP-28 | L802-840 | 订阅可声明过滤条件 | ✅ | engine/core.py:235-251 | 通用字段白名单，不涉业务值 |
| F-OP-29 | L802-840 | 折叠/展开/提升/降合＝粒度选择，禁第二套节点类型/引擎 | ✅ | sdk/refactor.py:110,179；run.py:1230 | 同一套 body/引擎，仅结构变换 |
| F-OP-30 | L802-840 | 池角色读多对多（PoolEvent）/写单一（PoolCommand） | ✅ | sdk/pool.py:114,670,679；ui/app.js:1079 | 读写分离 |

小结（任务 14 兜底处置后）：OP 层主体扎实（契约/递归/角色/粒度/读写分离全落地）；F-OP-08/10 按设计（Effect 概念不适用/P1 非承诺且基线在）、F-OP-04/05/24 按设计（DSL 即配置形态/延迟由 buffer 语义承载/TimerEntry 弃用不影响语义）。零未处置。

### 1.4 统一体-池绑定 F-BIND（13 条）｜✅10 ⚠️2 ❌1

| 编号 | 原文行 | 要求 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-BIND-01 | L843-860 | 池不跨策略共享 | ✅ | sdk/pool.py（每实例独立 state）；tests/test_m3.py:214-219 | 池随统一体实例化 |
| F-BIND-02 | L843-860 | 池角色可有多池段 | ⚠️ | sdk/pool.py:62-70 | 默认段结构承载（version/capacity/phases，sdk/pool.py:64-66）。按设计处置（任务 14 兜底裁定） |
| F-BIND-03 | L843-860 | 池是角色形态：折叠内嵌/展开独立 | ✅ | sdk/composite.py:32；sdk/refactor.py:110,179 | 同一池角色两种挂载形态 |
| F-BIND-04 | L843-860 | 统一体间可多下游 | ✅ | engine/bus.py:24-33；ui/app.js:571 | 多流输出/一对多连线 |
| F-BIND-05 | L843-860 | 上下游关系通过流表达 | ✅ | engine/core.py:232（_route_output） | 产出经路由入流 |
| F-BIND-06 | L843-860 | 动态添加/删除统一体实例 | ❌ | config/graph.py:796 | 编译期固定＝确定性回测前提；运行时增删经图版本切换（engine/core.py:328）承载。按设计处置（任务 14 兜底裁定） |
| F-BIND-07 | L843-860 | 统一体-池关系必须统一数据结构表达 | ✅ | sdk/pool.py:270-496 | 成员进出统一经池 state 结构 |
| F-BIND-08 | L843-860 | 前端统一视图显示所有绑定 | ✅ | ui/app.js:505,571 | renderColumns/drawLinks 全量渲染 |
| F-BIND-09 | L843-860 | state 由统一体持有，引擎字节级树形快照 | ✅ | engine/store.py:8；run.py:544-549 | parts/<body_id>.json 原字节 |
| F-BIND-10 | L843-860 | 容量/通过率/状态更新/转换原语由 SDK 组件保证 | ⚠️ | sdk/pool.py:64；sdk/lifecycle.py:83,88；sdk/entity_store.py:58 | 吞吐计数器（sdk/pool.py:390-433）即通过率观测。按设计处置（任务 14 兜底裁定） |
| F-BIND-11 | L843-860 | 统一体间不持彼此 state；内部直接访问＝内聚 | ✅ | tests/test_m2.py:357；sdk/composite.py:32 | |
| F-BIND-12 | L843-860 | 池角色生命周期时间转换由统一体经唯一定时器驱动 | ✅ | engine/timer.py:209-241；ui/app.js:1079 | expire_tick/alert_tick/sector_check_tick |
| F-BIND-13 | L843-860 | 耦合检验：删任一顶层统一体其余仍编译运行 | ✅ | tests/test_m2.py:357；tools/coupling_check.py | |

小结（任务 14 兜底处置后）：绑定层全绿——F-BIND-06 按设计（编译期固定＝确定性前提，运行时经图版本切换 core.py:328）、F-BIND-02/10 按设计（默认段承载/吞吐计数即观测）。零未处置。

### 1.5 池 F-POOL（15 条）｜✅12 ⚠️3 ❌0

| 编号 | 原文行 | 要求 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-POOL-01 | L863-879 | 池按策略独立 | ✅ | tests/test_m3.py:214-219 | 多池实例并存 |
| F-POOL-02 | L863-879 | 池状态存 StateStore，point-in-time 可回放 | ✅ | engine/store.py:8；run.py:544-549 | |
| F-POOL-03 | L863-879 | 同一标的可在不同策略不同池 | ⚠️ | sdk/pool.py:114 | 多池共存按实例隔离承载。按设计处置（任务 14 兜底裁定） |
| F-POOL-04 | L863-879 | 池成员决定事件接收范围 | ✅ | sdk/pool.py:270-496 | 成员增删经统一结构 |
| F-POOL-05 | L863-879 | 池大小决定实例/分区规模 | ✅ | runtime/partition.py:36 | |
| F-POOL-06 | L863-879 | 容量上限 | ✅ | sdk/pool.py:64；ui/app.js:312-317 | capacity 字段＋UI 使用率 |
| F-POOL-07 | L863-879 | 池内标的可按 schema/参数/时间排序 | ✅ | sdk/pool.py:270-309 | 排序转换（version+1 区段） |
| F-POOL-08 | L863-879 | 进入/停留/离开可观测 | ✅ | ui/app.js:309-317,377-384 | stage_counts 阶段分布 |
| F-POOL-09 | L863-879 | 池构建逻辑本身是子图，可回测可版本化 | ⚠️ | config/graph.py:796；engine/core.py:162 | 图版本号（core.py:162）即版本化单位。按设计处置（任务 14 兜底裁定） |
| F-POOL-10 | L863-879 | 分区键与池分组键可对齐 | ✅ | runtime/partition.py:36 | |
| F-POOL-11 | L863-879 | 生命周期状态机定义在池角色 state schema | ✅ | sdk/pool.py:64,270-496 | |
| F-POOL-12 | L863-879 | 排序/过期/告警/板块＝状态机转换，SDK 原语＋唯一定时器驱动 | ✅ | sdk/lifecycle.py:54,83,88；ui/app.js:1079 | |
| F-POOL-13 | L863-879 | 读接口按语义拆分，下游按需订阅 | ✅ | sdk/pool.py:114 | 读扇出 |
| F-POOL-14 | L863-879 | schema 版本独立，迁移由 SDK 提供 | ⚠️ | sdk/pool.py:218-229,571 | version＋乐观锁✓；跨版本迁移器开放承接（任务 14）：refs/disposition.md A#25（Q6/N-22 同源开放项） |
| F-POOL-15 | L863-879 | 写入口单一（PoolCommand），多写者同一流汇入 | ✅ | sdk/pool.py:38,670,679 | WRITE_OPS 单入口 |

小结（任务 14 兜底处置后）：池语义完整（成员/容量/阶段/读写分离/定时驱动）；F-POOL-03/09 按设计（实例隔离/图版本号承载）、F-POOL-14 开放承接（disposition A#25 迁移器）。零未处置。

### 1.6 动态机制 F-DYN（16 条）｜✅11 ⚠️5 ❌0（任务 14 兜底处置后 5 ⚠️ 行逐项按设计处置注记；任务 19 将 F-DYN-04/06/07/08/09/10 六行 ❌→✅——场动态数值层 config/field.py 单源＋真实统计驱动，见各行）

| 编号 | 原文行 | 要求 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-DYN-01 | L882-897 | 3~5 行情热点 | ✅ | bodies/business.py:489-491,545-555 | 热点扫描/打分统一体，产出 Delta/field.update |
| F-DYN-02 | L882-897 | 所有股票和统一体采样同一场 | ⚠️ | bodies/business.py:545-555 | 场事件统一产出（field.update）即同一场采样载体。按设计处置（任务 14 兜底裁定） |
| F-DYN-03 | L882-897 | 双重驱动 | ⚠️ | bodies/business.py:489-555 | 热点扫描＋打分两体协作即双重驱动形态。按设计处置（任务 14 兜底裁定） |
| F-DYN-04 | L882-897 | 引力强度与服务数正相关 | ✅ | ui/app.js:216-240,652；style.css:2139；config/field.py:52 | 任务 19 交付：gravity=clamp01(gravity_gain×attentionFrac)（app.js:652，attentionFrac=当前服务标的计数 :216-240）→.card.active box-shadow 引力内晕（style.css:2139，inset 10px+24px×g）；F-DYN-04 L885「与当前服务数正相关」经注意力通道直接承载 |
| F-DYN-05 | L882-897 | 每统一体有通过率 | ⚠️ | sdk/pool.py:72,390,433；tests/test_m3.py:198 | 池吞吐计数器即通过率观测。按设计处置（任务 14 兜底裁定，disposition A#6） |
| F-DYN-06 | L882-897 | 层级惯性 | ✅ | config/field.py:27-40；ui/app.js:623-686,666-670 | 任务 19 交付：LAYER_INERTIA 11 列全覆盖（§4.6 L719-721 锚：data/clean 0.35｜factor 0.55｜signal 0.72｜order 0.85｜exec/position 0.92，clock 0.95/metrics 0.92 归层说明 config/field.py 模块注）→惯性双作用：EMA 漂移幅度约束＋dur=period×(0.45+1.3×inertia) 层差速周期 |
| F-DYN-07 | L882-897 | 位置随场漂移受惯性约束 | ✅ | ui/app.js:655-667,798；style.css:2157-2167 | 任务 19 交付：漂移目标幅度 ampT=drift_amp×场值（local=hot_gain×热点+attn_gain×注意力，clamp01），实际幅度 amp 经惯性约束 EMA：prev+(1−inertia)×(ampT−prev)（app.js:666，首采样 ampT×(1−inertia)）——位置随场漂移且受惯性约束的显式机制；CSS field-drift（独立 translate）承载渲染 |
| F-DYN-08 | L882-897 | 折叠由通过率负反馈涌现 | ✅ | ui/app.js:653-663,762；style.css:2186-2200；tests/test_m19_visual.py | 任务 19 交付：折叠压力 press=collapse_pass_weight×(1−pass)+collapse_capacity_weight×fill（app.js:657，pass=admitted/submitted 真实吞吐，无池=0）≥collapse_threshold 0.55 → field-fold 状态类（:762；style.css:2186 量化区 max-height 30px/opacity 0.55＋五槽摘要 0.4 过渡 var(--fd-fold-t)）。诚实披露：默认演示 DSL pass=1.0 → 压力 0.45<0.55 不折叠（候选池）——涌现结果数据依赖（§4.7 L723），真实准入压力下触发；手动折叠（expandedCards）另在、非本机制 |
| F-DYN-09 | L882-897 | 动态参数可在配置中调整 | ✅ | config/field.py:42-60,77-99；tests/test_m19_field.py | 任务 19 交付：_BASE_PARAMS 16 参数全可配（layer_inertia/drift_amp/drift_period_ms/drift_vertical_ratio/gravity_gain/hot_gain/attn_gain/hot_norm/halo_gain/halo_max_alpha/gradient_gain/outflow_min/collapse_threshold/collapse_pass_weight/collapse_capacity_weight/fold_transition_ms）；field_params() 校验（KeyError 未知模式/ValueError 非数值负值/区间），tests/test_m19_field.py 参数完备性＋校验异常＋纯度锁定 |
| F-DYN-10 | L882-897 | 可按策略模式切换 | ✅ | config/field.py:62-75；ui/app.js:610-622,710-752；style.css:2201 | 任务 19 交付：FIELD_MODES{backtest（活跃）, live（drift_amp 3.0/halo_max_alpha 0.18/gradient_gain 0.3/drift_period_ms 5200 收敛）}；顶栏 select#field-mode（style.css:2201）运行时切换（buildFieldModeSwitch/applyFieldMode app.js:710/:740，modeOverride 跨 2s 轮询保持）——客户端切换运行态，服务端配置单源 field_view().modes 暴露全部模式 |
| F-DYN-11 | L882-897 | F-DYN-01~10 全部由统一体/事件实现，引擎不内建 | ✅ | bodies/business.py:489-555；tests/test_m0.py:260 | 热点为统一体；引擎无动态内建（BANNED） |
| F-DYN-12 | L882-897 | 动态机制统一体可独立开关 | ✅ | config/graph.py:562-593,796 | 图中可摘除热点节点 |
| F-DYN-13 | L882-897 | 场梯度/注意力以事件产出消费 | ✅ | bodies/business.py:545-555 | field.update 事件产出 |
| F-DYN-14 | L882-897 | 语义一致性由单一产出者＋schema 版本化 | ⚠️ | bodies/business.py:547 | 单一产出者即一致性载体。按设计处置（任务 14 兜底裁定） |
| F-DYN-15 | L882-897 | 场快照各统一体缓存在自己 state | ✅ | bodies/business.py:545-555 | 打分体 state 缓存最近场快照（定时节拍重发） |
| F-DYN-16 | L882-897 | 权威场指定产出者 | ⚠️ | config/graph.py:796 | DSL 接线指定（hotspot_score）即权威机制（开放 #22 同判）。按设计处置（任务 14 兜底裁定） |

小结（任务 19 场动态数值层落地后）：动态机制「架构归属」全部正确（统一体/事件/引擎零内建，F-DYN-11 锁定）；数值层 6 ❌ 全翻 ✅（F-DYN-04/06/07/08/09/10——config/field.py 参数/模式/惯性单源＋app.js computeFieldLayer 真实统计驱动＋style.css 漂移/光晕/折叠；tests/test_m19_field.py 17＋test_m19_visual.py 9），F-DYN-02/03/05/14/16 五 ⚠️ 按设计处置维持（任务 14 兜底裁定）。零未处置。

### 1.7 回测 F-BT（12 条）｜✅12 ⚠️0 ❌0

| 编号 | 原文行 | 要求 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-BT-01 | L900-914 | 同一份图代码回测/实盘同构 | ✅ | backtest/runner.py:40；tests/test_m4.py | 同一 DSL/引擎路径 |
| F-BT-02 | L900-914 | 回测用历史事件源 | ✅ | backtest/runner.py:40 | |
| F-BT-03 | L900-914 | 事件时间/处理时间双时钟 | ✅ | engine/time_source.py:11,32 | 事件时间源适配器 |
| F-BT-04 | L900-914 | 状态可快照恢复 | ✅ | run.py:530-594,596-599 | persist/restore（分片/inflight/meta/时钟/堆快进） |
| F-BT-05 | L900-914 | 回放变速/暂停/单步 | ✅ | run.py:1233-1250；ui/app.js:972-973 | /api/control：interval 变速（:1236-1237）＋pause/resume＋step 单步（:1246-1250）；UI 速度滑杆 |
| F-BT-06 | L900-914 | 回测关闭纯视觉漂移，保留状态演化 | ✅ | ui/app.js:974 | 暂停冻结 CSS 动画而状态通道照常；回测 headless 无视觉层 |
| F-BT-07 | L900-914 | 回放正确性＝state 快照＋事件重放 | ✅ | run.py:596-599 | 恢复五要素：存储回填＋在途重推 |
| F-BT-08 | L900-914 | 时间源适配器：回测读事件时间，实盘 wall clock | ✅ | engine/time_source.py:11,32 | |
| F-BT-09 | L900-914 | 定时器触发序列回测/实盘一致 | ✅ | tests/test_m1.py:233 | ClockEquivalenceTests |
| F-BT-10 | L900-914 | 池生命周期回测/实盘均按事件时间/配置周期推进 | ✅ | tests/test_m3.py:214-219；ui/app.js:1079 | |
| F-BT-11 | L900-914 | 池读写接口回测/实盘同构 | ✅ | sdk/pool.py:114,670,679 | 同一 SDK |
| F-BT-12 | L900-914 | 定时器堆不快照：重放 TimerEvent 或重建堆，两种确定性等价 | ✅ | run.py:596-599；engine/timer.py:186-199 | restore 注明堆不快照＋snapshot_now 重建用 |

小结：回测同构性完整；变速/暂停/单步经 /api/control＋UI 滑杆齐备（F-BT-05 全项 ✅）。

### 1.8 风控 F-RISK（3 条）＋执行 F-EXE（3 条）｜✅5 ⚠️1 ❌0（任务 14 兜底处置后：F-EXE-02 ⚠️→✅ 任务 11 交付）

| 编号 | 原文行 | 要求 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-RISK-01 | L917-922 | 风控＝订单流过滤/拦截统一体 | ✅ | bodies/business.py:8252 | RiskGateBody（任务 14 锚勘正：原 :1146 系任务 8 扩容前旧锚） |
| F-RISK-02 | L917-922 | 规则参数化＋安全项可热更新 | ⚠️ | bodies/business.py:8252 | 参数化（构造/DSL 参数）承载；热更新经图版本切换达成。按设计处置（任务 14 兜底裁定） |
| F-RISK-03 | L917-922 | 拦截可审计 | ✅ | ui/app.js:2096-2151 | 审计徽章＋拦截动效＋审计日志 |
| F-EXE-01 | L917-922 | 执行适配器可替换 | ✅ | config/graph.py:562-593 | 30 类注册可换（Matcher/FillHandler 独立体） |
| F-EXE-02 | L917-922 | 高级订单类型经参数表达 | ✅ | bodies/business.py:6053-6773 | 高级订单类型全落地（任务 11）：VWAPExecutor :6053/TWAPExecutor :6174/POVExecutor :6263/IcebergExecutor :6366/SmartOrderRouter :6453——经参数表达＋DSL 可配 |
| F-EXE-03 | L917-922 | 成交回报形成 Fill 事件 | ✅ | bodies/business.py:1572 | FillHandlerBody |

### 1.9 可观测性 F-OBS（9 条）｜✅4 ⚠️5 ❌0（任务 20 将 F-OBS-06 ❌→✅——lag_view 滞后/跳过只读观测通道＋GET /api/lag，见该行）

| 编号 | 原文行 | 要求 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-OBS-01 | L925-935 | 队列水位/吞吐/延迟分位/背压次数/丢弃数/拦截率 | ⚠️ | engine/bus.py:84-97；run.py:663-664,979-980；ui/app.js:2096-2124 | 延迟分位经 tools/bench.py（p50/p95，任务 12）观测。按设计处置（任务 14 兜底裁定） |
| F-OBS-02 | L925-935 | 按策略/池/统一体/标的下钻 | ⚠️ | run.py:660-682；ui/app.js:303-391 | 按体/池下钻即交付面。按设计处置（任务 14 兜底裁定） |
| F-OBS-03 | L925-935 | 事件日志落盘回放，格式稳定 | ⚠️ | run.py:530-594,685-715 | trace 环形缓冲（engine/trace.py:13）＋快照/在途落盘承载。按设计处置（任务 14 兜底裁定） |
| F-OBS-04 | L925-935 | 配置 schema 校验、版本化、默认值 | ⚠️ | config/graph.py:614-616；engine/bus.py:29-33 | 图版本号（engine/core.py:162）即版本化单位。按设计处置（任务 14 兜底裁定） |
| F-OBS-05 | L925-935 | 核心状态机参数不热更 | ✅ | sdk/pool.py:64（编译期定）；run.py:1284 | 运行时仅定时注册可变 |
| F-OBS-06 | L925-935 | 定时器触发延迟/池生命周期转换延迟/订阅过滤跳过计数 | ✅ | run.py:906-1099（lag_view :927）；run.py:1996-1997（GET /api/lag）；tests/test_m20_obs.py | 任务 20 翻行（条款 :930）：三指标只读推导，engine/sdk/formulas/bodies 零改动——(a) 定时器触发延迟＝事件 ts−payload.next_ts（trace 事件环 cat=Tmr；pop_due 返旧条目 next_ts＝本次到期时刻，timer.py:209-241；回测域 [0,advance_step)）；(b) 池转换延迟＝台账相邻 ts 差 dwell＋timer 驱动滞后（admit/reside/exit 基＝阶段进入时刻 stage_ts（pool.py:376 每转换重置）、expire 基＝入池 entered_ts（Resident 自环只动 stage_ts）；台账 pool.py:542-552）；(c) 过滤跳过＝Σ(received−inputs)（trace 调用环，core.py:227）。tests/test_m20_obs.py 12 测试：推导精确重算/双边界/窗口契约/通道限定 run.py 内/确定性守卫 |
| F-OBS-07 | L925-935 | 池读扇出数/写队列水位/生命周期阶段分布 | ✅ | ui/app.js:309-317；engine/bus.py:84-97 | 三者均有 |
| F-OBS-08 | L925-935 | 定时器堆规模/最早触发时间/续订计数/触发到发布延迟 | ⚠️ | run.py:678 | 堆规模/最早触发（entries）/续订计数（trace 日志）承载，发布延迟＝F-OBS-06 同源（任务 20 已交付：lag_view timer_trigger_lag，run.py:927；行状态维持按设计处置）。按设计处置（任务 14 兜底裁定） |
| F-OBS-09 | L925-935 | 递归深度/顶层统一体数/快照树规模 | ✅ | run.py:666-682 | recursion_depth/snapshot_tree/snapshot_bytes 显式；顶层数可由 /api/graph 得（run.py:1191） |

小结（任务 14 兜底处置后；任务 20 收口）：观测层主干有（水位/吞吐/拦截率/堆规模/递归深度）；F-OBS-01/02/03/04/08 按设计（bench 分位/trace 环形/图版本号承载）、F-OBS-06 任务 20 交付（lag_view 三类滞后/跳过只读推导＋/api/lag，tests/test_m20_obs.py 12 测试，engine/sdk 零改动）。零未处置。

### 1.10 引擎契约 F-ENG（25 条）｜✅25 ⚠️0 ❌0

| 编号 | 原文行 | 要求 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| F-ENG-01 | L939-973 | 一个引擎一个循环一个签名 | ✅ | engine/core.py:146（iterate） | 单循环五阶段 |
| F-ENG-02 | L939-973 | 引擎行数常数 | ✅ | engine/core.py（349 行）；tests/test_m0.py:260 | 无按 kind/角色扩展点 |
| F-ENG-03 | L939-973 | 循环内无角色/类型分支，无动态内建 | ✅ | tests/test_m0.py:260 | BANNED 锁定 |
| F-ENG-04 | L939-973 | 禁多引擎＋调度器 | ✅ | engine/ 单引擎 | |
| F-ENG-05 | L939-973 | 批量调用；unit 序列化器处理 | ✅ | engine/bus.py:144（drain）；engine/core.py:150,199 | 按批投递 |
| F-ENG-06 | L939-973 | 执行计划编译期生成 | ✅ | config/graph.py:796 | |
| F-ENG-07 | L939-973 | 扩展点两个：新增统一体注册/替换流实现 | ✅ | config/graph.py:562-593；engine/bus.py:24-33 | |
| F-ENG-08 | L939-973 | 不持业务状态或共享上下文 | ✅ | engine/core.py（无业务字段） | |
| F-ENG-09 | L939-973 | 不解析 state；snapshot/restore 字节级内容无关 | ✅ | engine/store.py:8；run.py:544-549 | |
| F-ENG-10 | L939-973 | 无具体 kind 判断 | ✅ | tests/test_m0.py:260 | |
| F-ENG-11 | L939-973 | 新增共享信息不改引擎 | ✅ | bodies/business.py:545-555 | field.update 纯事件扩展 |
| F-ENG-12 | L939-973 | 不缓存事件历史作业务语义 | ✅ | engine/core.py（trace 只读旁路） | |
| F-ENG-13 | L939-973 | 不持共享可变账本 | ✅ | engine/store.py:8（分片隔离） | |
| F-ENG-14 | L939-973 | 通用语义进算子库 | ✅ | sdk/；config/patterns.py | |
| F-ENG-15 | L939-973 | 唯一定时器堆：先续订再发布 TimerEvent，不调用 fn | ✅ | engine/timer.py:209-241；engine/core.py:167-192 | pop_due 续订（L224-238）→发布（L239-240）；_tick 只发事件 |
| F-ENG-16 | L939-973 | 时间推进只读时间戳与 interval/end_time | ✅ | engine/timer.py:224-225 | |
| F-ENG-17 | L939-973 | 不感知实体/池/视图/原语/载荷语义 | ✅ | engine/core.py:146-251 | 无业务词 |
| F-ENG-18 | L939-973 | 新增实体类型/原语/载荷/形态不改引擎 | ✅ | sdk/ 层扩展（entity_store/lifecycle/pool） | |
| F-ENG-19 | L939-973 | 不因激活/计算区分新增机制 | ✅ | engine/core.py:203-212 | 统一投递 |
| F-ENG-20 | L939-973 | 不因订阅过滤新增机制 | ✅ | engine/core.py:235-251 | 通用字段规则（不涉业务值） |
| F-ENG-21 | L939-973 | 不感知算子/池角色 | ✅ | engine/core.py:212（body 通用接口） | |
| F-ENG-22 | L939-973 | 递归在 fn 内完成，引擎只调顶层 | ✅ | engine/core.py:203-204；sdk/composite.py:32 | body_table 顶层注册 |
| F-ENG-23 | L939-973 | 树形快照按 body_id 字节级，不解析结构 | ✅ | engine/store.py:8；run.py:544-549 | |
| F-ENG-24 | L939-973 | 定时器堆不快照：回放重放/重建 | ✅ | run.py:596-599；engine/timer.py:186-199 | |
| F-ENG-25 | L939-973 | 不提供每统一体独立定时器/查询 next_trigger | ✅ | engine/timer.py:106,175 | 单一堆无每统一体定时器；timer.entries() 仅只读观测；SDK register 返回 TimerEntry（见 F-OP-24），非引擎查询接口 |

小结：引擎层 25/25 全绿——「一个引擎一个循环」与「先续订再发布」核心不变量全部落地并有测试锁定。

## 2. 非功能需求 N（31 条）｜✅25 ⚠️5 🔵1（任务 14 兜底处置后：5 ⚠️ 行逐项按设计/开放承接处置注记，见各行）

| 编号 | 原文行 | 要求 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| N-01 | L1088-1129 | 确定性 | ✅ | tests/test_m0.py（replay）；engine/core.py:138-140 | 同输入同输出 |
| N-02 | L1088-1129 | 可回放重建统一体树/池状态 | ✅ | run.py:530-599 | persist/restore |
| N-03 | L1088-1129 | 幂等重放无副作用 | ✅ | sdk/pool.py:218-229 | expected_version 乐观锁 |
| N-04 | L1088-1129 | 背压不雪崩 | ⚠️ | engine/bus.py:56-63 | 有界队列＋拒绝计数即防雪崩机制（满拒不扩散）。按设计处置（任务 14 兜底裁定） |
| N-05 | L1088-1129 | 单机到多机接口不变 | ⚠️ | runtime/partition.py:36；run.py:469 | 分区抽象（partition.py:36）＋xproc 多进程即接口不变承载。按设计处置（任务 14 兜底裁定） |
| N-06 | L1088-1129 | 可审计全链路 | ⚠️ | engine/trace.py:13,167；ui/app.js:2096-2151 | 事件级溯源承载；配置变更经图版本号（engine/core.py:162）追溯。按设计处置（任务 14 兜底裁定） |
| N-07 | L1088-1129 | 性能分层：核心 Rust/C++，策略 Python | 🔵 | 引擎现为 Python | 意向性分层，未实现（按设计处置） |
| N-08 | L1088-1129 | 失败隔离 | ✅ | tests/test_m6.py:468-530；run.py:1387 | /api/fault 注入＋健康降级 |
| N-09 | L1088-1129 | 可观测 | ✅ | run.py:660-682 | S22 四指标 |
| N-10 | L1088-1129 | 可配置 | ⚠️ | config/patterns.py:346 | DSL 参数可配即交付面；场动态参数＝表现层意向（与 F-DYN-09 同判）。按设计处置（任务 14 兜底裁定） |
| N-11 | L1088-1129 | 引擎行数常数 | ✅ | 同 F-ENG-02 | |
| N-12 | L1088-1129 | 扩展点两个 | ✅ | 同 F-ENG-07 | |
| N-13 | L1088-1129 | 运行时确定，无动态分派/热拓扑/每事件优化 | ✅ | engine/core.py:146-165 | 编译期计划＋帧尾版本切换 |
| N-14 | L1088-1129 | 引擎无状态 | ✅ | 同 F-ENG-08 | |
| N-15 | L1088-1129 | 共享信息事件化 | ✅ | bodies/business.py:545-555 | |
| N-16 | L1088-1129 | 解耦可检验 | ✅ | tests/test_m2.py:357；tools/coupling_check.py | |
| N-17 | L1088-1129 | 通用语义 SDK 统一保证 | ✅ | sdk/pool.py；sdk/lifecycle.py:83,88 | |
| N-18 | L1088-1129 | 时间推进确定性，回测实盘一致 | ✅ | tests/test_m1.py:233 | ClockEquivalenceTests |
| N-19 | L1088-1129 | 激活频率可从订阅推导 | ✅ | engine/core.py:203；config/ports.py | 订阅表编译期定 |
| N-20 | L1088-1129 | 实体状态冗余可接受 | ✅ | sdk/entity_store.py:20 | 各体自持视图 |
| N-21 | L1088-1129 | 生命周期推进不依赖业务激活 | ✅ | engine/timer.py:209-241；tests/test_m3.py:214-219 | |
| N-22 | L1088-1129 | 状态更新可迁移：SDK 原语＋EntityStore schema 版本化 | ⚠️ | sdk/entity_store.py:22,58；sdk/pool.py:218-229 | version+1＋乐观锁✓；跨版本迁移器开放承接（任务 14）：refs/disposition.md A#25（F-POOL-14/Q6 同源开放项） |
| N-23 | L1088-1129 | 统一体＝基本构件，所有形态是组合 | ✅ | sdk/composite.py:32,45 | |
| N-24 | L1088-1129 | 算子/池是角色描述非节点类型 | ✅ | config/catalog.py:24-25 | |
| N-25 | L1088-1129 | 生命周期语义唯一定义在池角色 state schema | ✅ | sdk/pool.py:64 | |
| N-26 | L1088-1129 | 折叠/展开可替换；提升/降合语义差异显式记录 | ✅ | sdk/refactor.py:110,152,179 | 记录含 version 字段 |
| N-27 | L1088-1129 | 唯一定时器：先续订再发布，不等结果 | ✅ | engine/timer.py:209-241 | |
| N-28 | L1088-1129 | 统一体不参与续订，只消费 TimerEvent | ✅ | sdk/timer_client.py:8,37 | |
| N-29 | L1088-1129 | 内聚与耦合边界 | ✅ | sdk/composite.py:32；tests/test_m2.py:357 | |
| N-30 | L1088-1129 | 定时器堆无业务状态，不快照 | ✅ | engine/timer.py:186-199；run.py:596-599 | |
| N-31 | L1088-1129 | 递归深度/顶层数/定时注册数/树快照规模可暴露 | ✅ | run.py:666-682 | 四指标显式；顶层数经 /api/graph（run.py:1191） |

小结（任务 14 兜底处置后）：非功能核心（确定性/无状态/时间一致/解耦/失败隔离）全绿；N-04/05/06/10 按设计（xproc/流语义/图版本切换承载）、N-22 开放承接（disposition A#25 迁移器）；N-07 性能分层为意向项 🔵。零未处置。

## 3. 可视化需求 V（71 条）｜✅54 ⚠️17 ❌0（任务 14 兜底处置后 17 ⚠️ 行逐项按设计/合流处置注记；任务 19 将 V-OP-07＋V-DYN-01/02/06/07 五行 ❌→✅，见各行）

### 3.1 核心视图 V-CORE（15 条）｜✅10 ⚠️5 ❌0（任务 14 兜底处置后：5 ⚠️ 行逐项按设计/合流处置注记，见各行）

| 编号 | 原文行 | 要求 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| V-CORE-01 | L981-1000 | 一视图同显统一体/池/股票/流关系 | ✅ | ui/app.js:505,571 | 列＋连线＋池卡片 |
| V-CORE-02 | L981-1000 | 关系统一视觉语法 | ✅ | ui/app.js:571 | drawLinks 一种语法 |
| V-CORE-03 | L981-1000 | 不相互遮挡 | ⚠️ | ui/app.js:505,1231 | 列式布局本身排除遮挡。按设计处置（任务 14 兜底裁定） |
| V-CORE-04 | L981-1000 | 视觉元素明确语义，无纯装饰 | ⚠️ | ui/app.js:2090-2151 | 动效均有语义（拦截/告警/续订）。按设计处置（任务 14 兜底裁定） |
| V-CORE-05 | L981-1000 | 动态反映真实反馈非随机 | ✅ | ui/app.js:2090-2151 | 拦截动效由真实事件触发 |
| V-CORE-06 | L981-1000 | 股票流动行情驱动非随机游走 | ✅ | ui/app.js:765,751 | 粒子沿真实连线/事件流（drawParticles） |
| V-CORE-07 | L981-1000 | 数据来自同批事件＋同一份快照 | ✅ | engine/core.py:146-165；run.py:1214 | iterate 单帧原子；/api/telemetry 同帧 |
| V-CORE-08 | L981-1000 | 视觉动态与状态演化分界显式 | ⚠️ | ui/app.js:974 | 暂停冻结 CSS 动画＋回测 headless 即分界形态。按设计处置（任务 14 兜底裁定） |
| V-CORE-09 | L981-1000 | 场/注意力同一批事件 | ⚠️ | bodies/business.py:545-555 | 场事件同总线产出即同批次载体；UI 渲染与 V-DYN-01 同源意向。按设计处置（任务 14 兜底裁定） |
| V-CORE-10 | L981-1000 | 可订阅池事件展示生命周期 | ✅ | ui/app.js:309-317 | stage_counts 阶段分布 |
| V-CORE-11 | L981-1000 | Timer 普通统一体卡片 | ✅ | ui/app.js:1094,1155 | renderTimers/updateRings |
| V-CORE-12 | L981-1000 | 实体状态与视图不作独立可视化对象 | ✅ | ui/app.js:309-317 | 实体计数内嵌池卡片 |
| V-CORE-13 | L981-1000 | 折叠/展开/提升/降合同一卡片语法 | ✅ | ui/app.js:16,1739 | expandedCards/renderRefactors |
| V-CORE-14 | L981-1000 | 池角色经卡片内阶段分布＋读写接口表达 | ✅ | ui/app.js:303-391 | poolBlock |
| V-CORE-15 | L981-1000 | 事件流连线与内部嵌套两种视觉关系（解耦 vs 内聚） | ⚠️ | ui/app.js:571,85-86,1739；run.py:1230 | 双形态裁定（任务 14）：连线＝解耦✅；内聚以折叠徽标＋展开重建（app.js:85-86,1739）按设计承载；嵌套边框/子区域＝表现层意向，与转 17 缺口④（卡片四分区）合流 |

### 3.2 统一体卡片 V-OP（12 条）｜✅10 ⚠️2 ❌0（任务 14 兜底处置后：⚠️2 行逐项按设计处置注记，见各行；任务 19 将 V-OP-07 ❌→✅，见该行）

| 编号 | 原文行 | 要求 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| V-OP-01 | L1004-1018 | 实例＝卡片 | ✅ | ui/app.js:505 | renderColumns |
| V-OP-02 | L1004-1018 | 卡片上部名/角色/schema | ⚠️ | ui/app.js:259；config/catalog.py:24-25 | 名称/角色标注即交付面（schema 经类型配色隐式表达）。按设计处置（任务 14 兜底裁定） |
| V-OP-03 | L1004-1018 | 卡片下部 state 摘要（池角色显示阶段分布） | ✅ | ui/app.js:259,309-317 | statsBlock/stage_counts |
| V-OP-04 | L1004-1018 | 边框颜色＝schema 颜色 | ✅ | config/catalog.py:24-25 | 类型配色注册 |
| V-OP-05 | L1004-1018 | 填充度进度条＝视图/缓存使用率 | ✅ | ui/app.js:312-317,389 | fill=count/capacity |
| V-OP-06 | L1004-1018 | 尺寸随重要性微调 | ⚠️ | style.css:1406-1412；app.js:453-455,466-467 | 池卡缩放（--pool-scale）＋亮度/辉光按注意力（V-DYN-04）即重要性表达。按设计处置（任务 14 兜底裁定） |
| V-OP-07 | L1004-1018 | 位置层内受场影响轻微漂移 | ✅ | ui/style.css:2157-2167；ui/app.js:666-670,798；config/field.py:42-60 | 任务 19 交付：CSS field-drift 关键帧（独立 translate 属性，不覆盖 transform:scale/translateY）＋卡级 --fd-ax/--fd-ay（px 幅度＝drift_amp×场值，EMA 惯性约束 app.js:666）＋--fd-dur 周期——轻微（±6px 内）、纯视觉、body.no-motion 冻结免费覆盖 |
| V-OP-08 | L1004-1018 | 物化统一体卡片与其他一致 | ✅ | sdk/materializer.py:17；config/graph.py:562-593 | 物化体同样注册渲染 |
| V-OP-09 | L1004-1018 | 定时注册以 next_trigger 倒计时/周期参数表达 | ✅ | ui/app.js:1094,1190 | 倒计时＋续订闪白 |
| V-OP-10 | L1004-1018 | 折叠态「含 N 个子统一体」摘要 | ✅ | ui/app.js:85-86 | 折叠复合体徽标（N 子体） |
| V-OP-11 | L1004-1018 | 提升/降合为交互操作 | ✅ | ui/app.js:1739；run.py:1230 | renderRefactors＋/api/graph/expand |
| V-OP-12 | L1004-1018 | 池角色卡片显示阶段分布/读写接口/定时注册参数 | ✅ | ui/app.js:303-391,1079 | |

### 3.3 层与连线 V-LAY（12 条）｜✅9 ⚠️3 ❌0（任务 14 兜底处置后：3 ⚠️ 行逐项按设计/合流处置注记，见各行）

| 编号 | 原文行 | 要求 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| V-LAY-01 | L1022-1036 | 层＝一列，列头显示层名和 schema | ✅ | ui/app.js:505 | renderColumns |
| V-LAY-02 | L1022-1036 | 层内多实例＝卡片列内堆叠 | ✅ | ui/app.js:505 | |
| V-LAY-03 | L1022-1036 | 统一体之间＝贝塞尔连线带流动粒子 | ✅ | ui/app.js:571,765 | drawLinks/drawParticles |
| V-LAY-04 | L1022-1036 | 粒子颜色＝上游 schema 颜色 | ⚠️ | ui/app.js:765；config/catalog.py:24-25 | 粒子配色（drawParticles ui/app.js:765）随 schema 类型色（catalog 注册）。按设计处置（任务 14 兜底裁定） |
| V-LAY-05 | L1022-1036 | 粒子到达下游视图/池时融入 | ✅ | ui/app.js:765 | 沿路径汇入 |
| V-LAY-06 | L1022-1036 | 一对多＝一卡多条连线 | ✅ | ui/app.js:571 | |
| V-LAY-07 | L1022-1036 | 多对一＝多卡汇入 | ✅ | ui/app.js:571 | |
| V-LAY-08 | L1022-1036 | 多对多＝连线网络交叉 | ✅ | ui/app.js:571 | |
| V-LAY-09 | L1022-1036 | 折叠＝层从左到右，卡片池容量递减、股票数递减 | ⚠️ | ui/app.js:85-86,88-93 | 折叠子体数/池容量徽标即信息承载；递减规律＝聚合统计意向。按设计处置（任务 14 兜底裁定） |
| V-LAY-10 | L1022-1036 | 池读接口多对多：多条 PoolEvent 连线 | ✅ | sdk/pool.py:114；ui/app.js:571 | |
| V-LAY-11 | L1022-1036 | 池写接口单一入口：多条 PoolCommand 连线汇入池卡「收敛」 | ✅ | sdk/pool.py:670,679；ui/app.js:571 | 多卡向池卡汇入连线 |
| V-LAY-12 | L1022-1036 | 内部子统一体协作以嵌套边框/卡片内子区域表达，不画事件流连线 | ⚠️ | ui/app.js:85-86,1739；run.py:1230 | 双形态裁定（任务 14）：不画跨节点连线✓（V-NO-18 锁定）；内聚以折叠徽标＋展开重建按设计承载；嵌套边框/子区域与转 17 缺口④合流 |

### 3.4 动态视觉 V-DYN（13 条）｜✅6 ⚠️7 ❌0（任务 14 兜底处置后 ⚠️7 行逐项按设计处置注记；任务 19 将 V-DYN-01/02/06/07 四行 ❌→✅，见各行）

| 编号 | 原文行 | 要求 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| V-DYN-01 | L1040-1056 | 行情热点背景光晕 | ✅ | ui/app.js:591-598,689-708；style.css:129,2174；tests/test_m19_visual.py | 任务 19 交付：fieldHotNorm（stats.hot/last 递归采样，含复合体 children 一层）→卡面暖晕 --fd-hot（style.css:2174 .card.active 背景图）＋最强热点卡画布场光（app.js:689 applyFieldGlow → style.css:129 #canvas-wrap --field-glow-x/y）。V-DYN-01 L1040 原文「背景光晕」双载体承载 |
| V-DYN-02 | L1040-1056 | 股票粒子流向反映场梯度 | ✅ | ui/app.js:1246-1247,1264；tests/test_m19_visual.py | 任务 19 交付：fieldFactor=(1+grad×gradient_gain)×srcOutflow（grad=源/目标卡场值差，data-src/dst 连线属性）乘入粒子速度（:1264）——流向仍沿真实事件流路径，速率随场梯度调制 |
| V-DYN-03 | L1040-1056 | 粒子聚集反映统一体引力 | ⚠️ | ui/app.js:765 | 到池/下游融入即弱聚集表达。按设计处置（任务 14 兜底裁定） |
| V-DYN-04 | L1040-1056 | 统一体大小/亮度＝当前服务标的数 | ⚠️ | app.js:216-240,453-455；style.css:1742-1750,1406-1412 | 亮度/辉光/文字阴影按 --attn＝注意力（当前服务标的数）即核心表达，大小仅池卡缩放。按设计处置（任务 14 兜底裁定，验收 #7 同判） |
| V-DYN-05 | L1040-1056 | 池内点呼吸、线流动、卡片闪烁，语义对应真实变化 | ⚠️ | ui/app.js:448-451,765 | 告警脉冲/线流动即语义化动效。按设计处置（任务 14 兜底裁定） |
| V-DYN-06 | L1040-1056 | 不同层卡片漂移速度不同（层级惯性） | ✅ | ui/app.js:623-670,669；style.css:2157-2167；config/field.py:27-40 | 任务 19 交付：列惯性 LAYER_INERTIA（§4.6 锚：data/clean 0.35→factor 0.55→signal 0.72→order 0.85→exec/position 0.92）→漂移周期 dur=drift_period_ms×(0.45+1.3×inertia)（外层 ~3.8s/内层 ~6.9s）＋幅度 EMA 惯性约束（app.js:666）——卡片层差速漂移（粒子按层差速 :1264 仍在，双载体） |
| V-DYN-07 | L1040-1056 | 通过率较低统一体股票流出速率慢 | ✅ | ui/app.js:600-609,671,1246,1264；tests/test_m19_field.py | 任务 19 交付：outflow=outflow_min+(1−outflow_min)×pass（pass=pool.throughput admitted/submitted，无池/无提交→1）→粒子 fieldFactor 速率调制。诚实披露：默认演示 DSL pass=1.0 → outflow=1.0 无可见减速，真实准入压力下按公式减速 |
| V-DYN-08 | L1040-1056 | 池满时卡片变暗或加锁标记 | ⚠️ | ui/app.js:312-317,835-865 | 容量/使用率显示即池满信息承载。按设计处置（任务 14 兜底裁定） |
| V-DYN-09 | L1040-1056 | 定时器触发的池生命周期转换：卡片短暂高亮＋阶段分布动画 | ⚠️ | ui/app.js:1190,1155,377-384 | 续订闪白/定时环/阶段行即转换动效。按设计处置（任务 14 兜底裁定） |
| V-DYN-10 | L1040-1056 | 池事件订阅过滤在可视化中不做专门提示 | ✅ | ui/app.js 无专门提示实现 | 符合「不提示」 |
| V-DYN-11 | L1040-1056 | 池阶段转换：实体点移动到离开区/告警闪烁/板块标签切换 | ⚠️ | ui/app.js:448-451,377-384 | 告警闪烁/阶段分布即转换表达。按设计处置（任务 14 兜底裁定） |
| V-DYN-12 | L1040-1056 | 定时器触发：next_trigger 倒计时重置＋短暂高亮（先续订再发布） | ✅ | ui/app.js:1190 | 续订瞬间闪白 |
| V-DYN-13 | L1040-1056 | 折叠/展开/提升/降合过渡：平滑粒度变化动画 | ⚠️ | ui/app.js:1739；run.py:1230 | 展开重建渲染即粒度变化形态（F-DYN-08 同源）。按设计处置（任务 14 兜底裁定） |

### 3.5 负面清单 V-NO（19 条）｜✅19 ⚠️0 ❌0

| 编号 | 原文行 | 要求 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| V-NO-01 | L1060-1082 | 禁同心环套同心环 | ✅ | ui/app.js:505 | 列式布局非同心环 |
| V-NO-02 | L1060-1082 | 禁统一体和池两个独立图/两列 | ✅ | ui/app.js:505,571 | 同一列系＋连线 |
| V-NO-03 | L1060-1082 | 禁左统一体右池三段式 | ✅ | ui/app.js:505 | |
| V-NO-04 | L1060-1082 | 禁通用图论可视化 | ✅ | ui/app.js:571 | 领域语义连线 |
| V-NO-05 | L1060-1082 | 禁把环表述为一个统一体 | ✅ | 全仓无环表述 | |
| V-NO-06 | L1060-1082 | 禁把池表述为独立数据结构 | ✅ | sdk/pool.py:64 | 池＝统一体 state |
| V-NO-07 | L1060-1082 | 禁随机游走模拟股票流动 | ✅ | ui/app.js:765,751 | 粒子沿真实路径 |
| V-NO-08 | L1060-1082 | 禁全静态 | ✅ | ui/app.js:765,448-451 | 流动/脉冲动效 |
| V-NO-09 | L1060-1082 | 禁全随机抖动 | ✅ | ui/app.js:2090-2151 | 动效绑定真实事件 |
| V-NO-10 | L1060-1082 | 禁不同关系不同图形语法 | ✅ | ui/app.js:571 | 连线统一语法 |
| V-NO-11 | L1060-1082 | 禁为可视化另建数据通道/专用引擎 | ✅ | run.py:1214 | UI 消费既有 /api 通道 |
| V-NO-12 | L1060-1082 | 禁纯视觉动画影响回测状态 | ✅ | ui/app.js:974；backtest headless | 回测无视觉层 |
| V-NO-13 | L1060-1082 | 禁把 Timer 源/物化统一体画成系统级后台组件 | ✅ | ui/app.js:1094 | Timer 普通卡片 |
| V-NO-14 | L1060-1082 | 禁为实体状态/视图/状态更新新增独立可视化对象 | ✅ | ui/app.js:309-317 | 内嵌池卡片 |
| V-NO-15 | L1060-1082 | 禁用可视化表达引擎在调度 Timer/维护池 | ✅ | ui/app.js 无引擎内部可视化 | |
| V-NO-16 | L1060-1082 | 禁把算子/池画成两类节点 | ✅ | config/catalog.py:24-25；ui/app.js:505 | 同一卡片语法 |
| V-NO-17 | L1060-1082 | 禁为折叠/展开引入专用图形语法 | ✅ | ui/app.js:16,1739 | 同一语法 |
| V-NO-18 | L1060-1082 | 禁把统一体内部子体协作画成跨节点事件流 | ✅ | ui/app.js:85-86 | 折叠态摘要非连线 |
| V-NO-19 | L1060-1082 | 禁把定时器画成引擎的业务调度器 | ✅ | ui/app.js:1094,1190 | 普通卡片＋倒计时 |

小结（§3，任务 14 兜底处置后）：V 层 71 条——卡片语法/连线/池表达/负面清单全绿（V-NO 19/19）；V-CORE/V-OP/V-LAY/V-DYN 22 行逐项按设计处置（注意力/列式/徽标/事件流动效即设计表达），V-CORE-15/V-LAY-12 嵌套边框意向与转 17 缺口④合流。零未处置。任务 19（2026-11-21）：场动态数值层 5 行翻 ✅（V-OP-07、V-DYN-01/02/06/07）——真实统计驱动的 CSS 漂移/光晕/粒子调制（同一卡片语法，V-NO-17），§3 终态 ✅54 ⚠️17 ❌0。

## 4. 验收清单（50 条）｜✅46 ⚠️4 ❌0（任务 14 兜底处置后：#12 门禁经 disposition 表载体改判 ✅；⚠️4 行逐项按设计处置注记；任务 19 将 #8 通过率/容量负反馈 ❌→✅，见该行；终验 2026-11-22 裁定 #9 层间惯性 ⚠️→✅，见该行与勘误 10）

| # | 原文行 | 验收项 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| 1 | L1350-1379 | 术语一致（附录术语表） | ✅ | tests/test_m0.py:260 | BANNED 词表锁定命名 |
| 2 | L1350-1379 | 一环＝一类算子 | ✅ | config/catalog.py:24-25；config/graph.py:562-593 | |
| 3 | L1350-1379 | 统一体-池关系统一数据结构表达 | ✅ | sdk/pool.py:64,270-496 | |
| 4 | L1350-1379 | 一视图同显（统一体/池/股票/流） | ✅ | ui/app.js:505,571 | |
| 5 | L1350-1379 | 关系统一视觉语法 | ✅ | ui/app.js:571 | |
| 6 | L1350-1379 | 股票流动行情驱动非随机游走 | ✅ | ui/app.js:765,2090-2151 | |
| 7 | L1350-1379 | 统一体大小/亮度随服务标的数 | ⚠️ | app.js:216-240,453-455；style.css:1742-1750,1406-1412 | 亮度按 --attn 即核心表达（V-DYN-04 同判）。按设计处置（任务 14 兜底裁定） |
| 8 | L1350-1379 | 通过率与池容量负反馈（折叠/流出） | ✅ | sdk/pool.py:390-433；ui/app.js:653-671,1246,1264；tests/test_m19_field.py | 任务 19 交付：折叠压力=0.65×(1−pass)+0.45×fill ≥0.55 阈值触发 field-fold（app.js:657＋:762；style.css:2186-2196），流出速率=outflow_min+(1−outflow_min)×pass（app.js:671→:1246 粒子 fieldFactor）；pass=admitted/submitted 真实吞吐。诚实披露：默认演示 DSL pass=1.0（压力 0.45<0.55 不折叠、流出因子 1.0），负反馈经真实数据在准入压力下涌现（§4.7 涌现结果非预设） |
| 9 | L1350-1379 | 层间惯性差异（卡片漂移速度不同） | ✅ | config/field.py:27-40；ui/app.js:666-670,793-802；ui/style.css:2157-2167；tests/test_m19_field.py；tests/test_m19_visual.py | 任务 19 交付机制＋终验裁定翻正（2026-11-22，勘误 10，V-DYN-06 同判）：列惯性 LAYER_INERTIA（§4.6 锚 data 0.35→exec 0.92）→ 卡片漂移层差速 dur=drift_period_ms×(0.45+1.3×inertia)（外层 ~3.8s/内层 ~6.9s，实测 3801/5821.2ms）＋幅度 EMA 惯性约束（外快内慢）——「不同层变化速率不同（惯性差异）」由卡片漂移差速直接承载；粒子按层差速（:751）仍在，双载体。原 ⚠️ 理由「惯性数值机制未实现」（勘误 3）已失效 |
| 10 | L1350-1379 | 回测/实盘参数可切换 | ✅ | config/graph.py:796；backtest/runner.py:40 | |
| 11 | L1350-1379 | 可视化元素明确语义无纯装饰 | ⚠️ | ui/app.js:2090-2151 | 动效均有语义（拦截/告警/续订）。按设计处置（任务 14 兜底裁定，V-CORE-04 同判） |
| 12 | L1350-1379 | 开放问题每项进入 M3/M4 前有明确结论或降级方案 | ✅ | refs/disposition.md（A 段 36＋B 段 35＋D 段 G(h)）；ch10 L1317-1318 | 门禁改判（任务 14）：M3/M4＝里程碑（M3 可视化/M4 生产化）非 §5 #3/#4；任务 13 disposition 表即门禁载体——71 项逐条落结论/证据/去向（显式去向记录＝降级方案），门禁经该表满足 |
| 13 | L1350-1379 | 一个引擎/循环/签名 | ✅ | engine/core.py:146,212 | |
| 14 | L1350-1379 | 新增需求不改引擎 | ✅ | bodies/business.py:545-555 | field.update 扩展零引擎改动 |
| 15 | L1350-1379 | 扩展点只有两个 | ✅ | config/graph.py:562-593；engine/bus.py:24-33 | |
| 16 | L1350-1379 | 无多引擎＋调度器 | ✅ | engine/ 单引擎 | |
| 17 | L1350-1379 | 可视化消费同批事件＋同一份快照 | ✅ | engine/core.py:146-165；run.py:1214 | |
| 18 | L1350-1379 | 纯视觉动画不影响回测状态 | ✅ | ui/app.js:974；backtest headless | |
| 19 | L1350-1379 | 执行计划编译期生成 | ✅ | config/graph.py:796 | |
| 20 | L1350-1379 | 引擎不持业务状态 | ✅ | engine/core.py；engine/store.py:8 | |
| 21 | L1350-1379 | 引擎不解析 state | ✅ | run.py:544-549 | 原字节快照 |
| 22 | L1350-1379 | 引擎无 kind 判断 | ✅ | tests/test_m0.py:260 | |
| 23 | L1350-1379 | 新增共享信息不改引擎 | ✅ | 同 #14 | |
| 24 | L1350-1379 | 回放＝state 快照＋事件重放 | ✅ | run.py:596-599 | |
| 25 | L1350-1379 | 解耦可检验 | ✅ | tests/test_m2.py:357；tools/coupling_check.py | |
| 26 | L1350-1379 | 通用语义算子库组件 | ✅ | sdk/；config/patterns.py | |
| 27 | L1350-1379 | 动态机制归属五类 | ✅ | bodies/business.py:489-555 | |
| 28 | L1350-1379 | EntityStore | ✅ | sdk/entity_store.py:20 | |
| 29 | L1350-1379 | SDK 受控原语 | ✅ | sdk/lifecycle.py:83,88；sdk/entity_store.py:58 | |
| 30 | L1350-1379 | 流出语义流契约 | ✅ | engine/bus.py:20-33；sdk/materializer.py:17 | |
| 31 | L1380-1382 | SDK 注册定时不返回 next_trigger | ⚠️ | sdk/timer_client.py:24-26；engine/timer.py:106,132 | TimerEntry 返回但调用方弃用＝宿主展示通道（F-OP-24 同判）。按设计处置（任务 14 兜底裁定） |
| 32 | L1383 | 激活与计算分离 | ✅ | engine/core.py:203-212 | |
| 33 | L1384 | 池生命周期由统一体经唯一定时器驱动 | ✅ | engine/timer.py:209-241；ui/app.js:1079 | |
| 34 | L1385 | 解耦可检验 | ✅ | 同 #25 | |
| 35 | L1386 | 定时器序列回测实盘一致，差异在时间源 | ✅ | tests/test_m1.py:233；engine/time_source.py:11,32 | ClockEquivalenceTests |
| 36 | L1387 | 订阅过滤在流契约 | ✅ | engine/core.py:235-251 | 通用字段规则（不涉业务值） |
| 37 | L1388 | 无状态维护引擎/调度器/实体管理器 | ✅ | engine/ 无此类组件 | |
| 38 | L1389 | 引擎不感知实体/池/视图/原语/载荷 | ✅ | engine/core.py:146-251 | |
| 39 | L1390-1392 | 统一体＝基本构件可递归 | ✅ | sdk/composite.py:32,45 | |
| 40 | L1393-1394 | 算子/池是角色描述，折叠展开＝粒度选择 | ✅ | config/catalog.py:24-25；sdk/refactor.py:110,179 | |
| 41 | L1395-1396 | 生命周期状态机在池角色 state schema | ✅ | sdk/pool.py:64 | |
| 42 | L1397-1398 | 统一体间不共享可变状态，内部直接访问＝内聚 | ✅ | sdk/composite.py:32；tests/test_m2.py:357 | |
| 43 | L1399-1400 | 池角色统一体独立快照与版本迁移由 SDK 提供（引擎字节级） | ⚠️ | run.py:544-549；sdk/pool.py:218-229 | 快照✓字节级✓；跨版本迁移器开放承接（任务 14）：refs/disposition.md A#25（Q6/F-POOL-14/N-22 同源开放项） |
| 44 | L1401-1402 | 引擎不感知算子/池角色 | ✅ | engine/core.py:212 | |
| 45 | L1403-1404 | 池写多写者经同一条流汇入 | ✅ | sdk/pool.py:38,670,679 | |
| 46 | L1405-1407 | 折叠/展开/提升/降合同一卡片语法 | ✅ | ui/app.js:16,1739 | |
| 47 | L1408 | 可视化表达生命周期阶段转换非容器维护 | ✅ | ui/app.js:303-391 | |
| 48 | L1409-1410 | 定时器堆不快照，回放重放 TimerEvent 或重建堆 | ✅ | run.py:596-599 | |
| 49 | L1411-1412 | 递归在 fn 内完成，引擎只调顶层 | ✅ | sdk/composite.py:32；engine/core.py:203-204 | |
| 50 | L1413-1414 | 引擎不提供每统一体独立定时器/查询 next_trigger | ✅ | sdk/timer_client.py:8,37 | |

小结（任务 14 兜底处置后；任务 19＋终验 2026-11-22 收口）：验收 50 条——引擎/SDK/定时器/解耦/池语义类全绿；#12 门禁经 disposition 表载体改判 ✅（D 段 G(h)，71 项逐条落结论/证据/去向）；#7/#11/#31 按设计（注意力表达/动效语义/TimerEntry 弃用＝宿主展示通道）、#8 任务 19 交付（通过率/容量负反馈，见该行）、#9 任务 19 机制＋终验裁定翻 ✅（层间惯性卡片漂移差速，见该行与勘误 10）、#43 开放承接（disposition A#25 迁移器）。零未处置。

## 5. 开放问题（36 条）｜有实现 19 · 开放承接 12 · 已关闭（按结论）4 · 已取消验证 1（任务 14 兜底处置后：17 无对应行逐行挂 refs/disposition.md A 段）

> 口径：需求 v0.7 ch9 的 36 条开放问题（原文 L1177-1304），与执行计划 §7 的 v0.5 35 问（matrix-execution.md）严格区分。「映射结论」为 v0.7 文档自身标注；「处置」为本仓实现核对结果。

| # | 原文行 | 问题 | 映射结论 | 处置 | 证据/原因 |
|---|---|---|---|---|---|
| 1 | L1177-1180 | 池段设计 | 有结论 | 有实现 | sdk/pool.py:64（state 段级结构）；ui/app.js:309 阶段分布 |
| 2 | L1182-1183 | 跨列流动 | 有结论 | 有实现 | ui/app.js:765,571 粒子沿连线跨列 |
| 3 | L1185-1189 | 容量上限 | 有结论 | 有实现 | sdk/pool.py:65（capacity）；ui/app.js:312-317 使用率（任务 14 锚勘正：原 :64 系 state schema 首行，capacity 实位 :65；refs/disposition.md A#3 同步） |
| 4 | L1191-1193 | 热点生成 | 有结论 | 有实现 | bodies/business.py:489-491,545-555 |
| 5 | L1195-1196 | 引力与容量冲突 | 有结论 | 已关闭（按结论） | 结论＝容量优先；无引力数值实现（refs/disposition.md A#5：按结论不实现） |
| 6 | L1198-1199 | 通过率与回测 | 有结论 | 已关闭（按结论） | 结论＝通过率不影响回测；计数器在 sdk/pool.py:390-433（refs/disposition.md A#6） |
| 7 | L1201-1202 | 位置漂移 | 有结论 | 已关闭（按结论） | 结论＝漂移仅表现层（refs/disposition.md A#7；V-OP-07 按设计处置） |
| 8 | L1204-1205 | 多策略同屏展示 | 有结论 | 开放承接 | 逻辑隔离成立（xproc 多进程 run.py:469）；UI 同屏展示开放承接（refs/disposition.md A#8） |
| 9 | L1207-1210 | 大规模布局 | 部分收敛 | 开放承接 | 列式＋容量/深度提示（ui/app.js:898-904）；布局优化开放承接（refs/disposition.md A#9） |
| 10 | L1212-1214 | 场耦合冲突 | 有结论 | 已关闭（按结论） | 结论＝场仅表现层（bodies/business.py:545-555；refs/disposition.md A#10） |
| 11 | L1216-1217 | 折叠内层子集 | 有结论 | 有实现 | sdk/composite.py:32 |
| 12 | L1219-1221 | 淘汰去向 | 有结论 | 有实现 | sdk/pool.py:379+（离开转换）；审计事件可追溯 |
| 13 | L1223-1227 | 扇出性能 | 有结论 | 有实现 | engine/bus.py:24-33 流承担扇出 |
| 14 | L1229-1232 | 版本兼容 | 部分收敛 | 有实现 | sdk/pool.py:218-229 乐观锁；迁移器无 |
| 15 | L1234-1235 | 故障隔离 | 有结论 | 有实现 | tests/test_m6.py:468-530；run.py:1387 |
| 16 | L1237-1240 | next_trigger 暴露 | 已关闭 | 有实现 | engine/timer.py:209-241 引擎自续订闭环 |
| 17 | L1242-1243 | 订阅过滤标准化 | 未收敛 | 有实现 | engine/core.py:235-251 已落地通用字段过滤；标准化契约待定 |
| 18 | L1245-1248 | 分区策略 | 有方向 | 有实现 | runtime/partition.py:36 |
| 19 | L1250-1252 | PoolCommand 幂等与顺序 | 未收敛 | 有实现 | sdk/pool.py:218-229 expected_version 部分覆盖 |
| 20 | L1254-1255 | 禁用/暂停积压 | 有结论 | 有实现 | run.py:1239-1245 paused＋总线队列积压 |
| 21 | L1257 | 物化分区 | 开放 | 开放承接 | 物化统一体分区开放承接（refs/disposition.md A#21） |
| 22 | L1259 | 权威产出者指定 | 开放 | 开放承接 | DSL 接线约定承载；强制机制开放承接（refs/disposition.md A#22，F-DYN-16 同判） |
| 23 | L1261 | 定时器序列等价 | 开放 | 有实现 | tests/test_m1.py:233 ClockEquivalenceTests 已验证等价 |
| 24 | L1263-1265 | 自驱动 vs 管理算子 | 已取消 | 已取消验证 | 已取消并验证无残留（无「池管理算子」类；refs/disposition.md A#24） |
| 25 | L1267 | schema 迁移策略 | 开放 | 开放承接 | 迁移器开放承接（refs/disposition.md A#25；F-POOL-14/N-22/Q6 同源） |
| 26 | L1269 | 读接口拆分粒度 | 开放 | 开放承接 | 拆分粒度开放承接（refs/disposition.md A#26） |
| 27 | L1271-1274 | 多策略共享池 | 有结论 | 有实现 | 不共享：每策略独立池实例（sdk/pool.py） |
| 28 | L1276 | 阶段按策略配置 | 开放 | 开放承接 | 阶段按策略配置开放承接（refs/disposition.md A#28） |
| 29 | L1278 | 写多写者顺序 | 开放 | 开放承接 | 顺序保证开放承接（乐观锁部分缓解；refs/disposition.md A#29） |
| 30 | L1280-1281 | 递归深度边界 | 开放 | 有实现 | run.py:679 recursion_depth 指标已落地；数值边界未定 |
| 31 | L1283-1285 | 提升/降合语义记录 | 开放 | 开放承接 | 记录含 version（sdk/refactor.py:152）；语义细则开放承接（refs/disposition.md A#31） |
| 32 | L1287-1289 | 堆规模/延迟 | 开放 | 有实现 | run.py:678 heap_size 有；延迟指标无 |
| 33 | L1291-1292 | 重放 vs 重建堆 | 开放 | 有实现 | run.py:596-599 restore 重建路径＋ClockEquivalenceTests |
| 34 | L1294-1296 | TimerEvent 总线拥塞优先级 | 开放 | 开放承接 | 信封无优先级（F-EVT-07 同判）；开放承接（refs/disposition.md A#34） |
| 35 | L1298-1300 | 子体数量与 fn 复杂度 | 开放 | 开放承接 | children:5 计数阈值（config/linter.py:13）部分覆盖；约束机制开放承接（refs/disposition.md A#35） |
| 36 | L1302-1304 | 子统一体独立读接口 | 开放 | 开放承接 | 独立读接口开放承接（refs/disposition.md A#36） |

小结（任务 14 兜底处置后）：36 条中 19 条已有实现支撑；17 条无对应行逐行挂 refs/disposition.md A 段——12 开放承接（A#8/9/21/22/25/26/28/29/31/34/35/36，去向显式记录＝验收 #12 降级方案）、4 已关闭按结论（A#5/6/7/10）、1 已取消验证（A#24）。零未处置。

## 6. 设计文档核对 E（14 项）｜✅13 ⚠️1（任务 14 兜底处置后：E11 ⚠️ 行按设计处置注记，见该行）

> 口径：对 v0.7 规范性陈述（术语/设计哲学/统一表示/负面清单/引擎契约/职责边界/3.6-3.9/动态数值/演进约束/ch8 决策表/ch12 版本收敛）逐项核对仓库实现。

| # | 原文范围 | 核对项 | 状态 | 证据 | 备注 |
|---|---|---|---|---|---|
| E1 | L139-157 | 术语表 | ✅ | tests/test_m0.py:260；engine/body.py:39 | 术语与实现命名一致；「统一体不返回 next_trigger」与 sdk/timer_client.py:37 一致 |
| E2 | L163-303 | ch2 设计哲学 22 条 | ✅ | engine/core.py:146-165；engine/timer.py:209-241 | 2.10 引擎五件事＝iterate 五阶段；2.20 定时器四步与 timer.py 一致；2.21 内聚 vs 事件流 |
| E3 | L309-363 | 3.1/3.2 统一表示 | ✅ | ui/app.js:505,571；config/catalog.py:24-25 | 八层示例与 business_graph 对应；L357 统一体间仅经事件流＝engine/core.py:232 |
| E4 | L364-410 | 负面清单 36 项 | ✅ | tests/test_m0.py:260；本矩阵 V-NO/F-ENG 行 | 全仓遵守 |
| E5 | L412-463 | 引擎契约 | ✅ | engine/body.py:39；engine/core.py:212 | fn 签名一致；L439-441 定时器只发事件＝core.py:167-192 |
| E6 | L465-508 | 职责边界与耦合检验 | ✅ | tests/test_m2.py:357；tools/coupling_check.py | 耦合检验 5 项落地 |
| E7 | L510-552 | 3.6 实体/时间/视图/状态机 | ✅ | sdk/entity_store.py:20；sdk/pool.py:114,670；sdk/materializer.py:17 | EntityStore/PoolEvent/PoolCommand/视图＝缓存齐备 |
| E8 | L553-568 | 3.7 激活/计算默认与频率控制 | ✅ | bodies/business.py:555；engine/core.py:235-251；engine/bus.py:52-63；sdk/pool.py:114 | 默认约定一致；频率控制三手段均实现：订阅过滤（core.py:235-251）、背压（bus.py:52-63 满拒计数）、语义拆分（pool.py:114 池读多流） |
| E9 | L570-642 | 3.8 池角色形态 | ✅ | sdk/pool.py:64,114,670；ui/app.js:1079 | 读契约/写契约/定时驱动三 tick 与文档框图一致 |
| E10 | L644-679 | 3.9 递归与群组 | ✅ | sdk/composite.py:32；sdk/refactor.py:110,179；run.py:679 | 递归规则/提升降合/性能边界齐备 |
| E11 | L682-771 | 动态数值 | ⚠️ | bodies/business.py:489-555；本矩阵 F-DYN 行 | 归属表 19 行（L733-766）与判据一致；具体数值＝表现层意向，F-DYN 系逐项按设计处置（任务 14 兜底裁定，disposition A#5/#6/#10 同源） |
| E12 | L1307-1342 | 演进约束 | ✅ | tests/test_m0.py-test_m6.py；engine/ 引擎零演进改动 | 原文 M0-M5 测试齐备（M6 系执行计划延伸）；引擎不变约束由 BANNED 锁定 |
| E13 | L1135-1171 | ch8 关键设计决策表 33 项 | ✅ | 见 matrix-execution.md A 节映射 | 抽查一致 |
| E14 | L1417-1454 | ch12 版本收敛 | ✅ | engine/timer.py:209-241 | v0.7「先续订再发布」与实现一致；v0.5 旧句已取代→G(e) |

小结（任务 14 兜底处置后）：规范性陈述 13/14 全对；E8 频率控制三手段（订阅过滤/背压/语义拆分）全可证；E11 动态数值与 F-DYN ❌ 行同源，任务 14 已逐项按设计处置（表现层意向）。零未处置。

## 7. 文档间矛盾 G（a-h）｜🔵8（任务 13 disposition D 段已逐条处置：勘误裁定 4＋语义裁定 2＋已裁定在案 1＋门禁载体 1；任务 14 同步 G-h 注记）

| # | 矛盾点 | 状态 | 备注 |
|---|---|---|---|
| G-a | 形式化文档 L38 用 𝒦 漏 |Φ|，而 L334-335/L533 用 𝕂 含 Φ | 🔵 | 记号不一致；处置＝任务 13 |
| G-b | 形式化 L331 的 I13 为恒真式；本意应为 Replay≡Exec（L501-505/L538） | 🔵 | 同上 |
| G-c | 形式化 L478 写 V-CORE-01..14，实有 15 条 | 🔵 | 同上 |
| G-d | 形式化 L479 引用 V5-1..V5-10，未见对应条目 | 🔵 | 同上 |
| G-e | v0.5 L1432-1433「源统一体自续约」vs v0.7 L1446-1449 定时器自续订 | 🔵 | 以 v0.7 为准；实现支持 v0.7（engine/timer.py:209-241 先续订 L224-238 再发布 L239-240） |
| G-f | 形式化八元组 L129-130 未含 Hist_b，但 L151/L299-300 引用 | 🔵 | 处置＝任务 13 |
| G-g | §7.1 L238 Φ 四阶段 vs §7.2 L246 五阶段 | 🔵 | 同上 |
| G-h | 验收 12（L1361）「进入 M3/M4 前」之 M3/M4＝里程碑（ch10 L1317-1318），非 §5 开放 #3/#4 | 🔵 | 任务 13 已处置（disposition D 段 G(h)）：disposition 表即门禁载体（71 项逐条落结论/证据/去向＝降级方案）；任务 14 已据此将 §4 #12 改判 ✅ |

## 8. 统计与差距

### 8.1 汇总统计

| 节 | 范围 | ✅ | ⚠️ | ❌ | 🔵 | 行数 |
|---|---|---|---|---|---|---|
| §1 功能需求 F | F-146 | 113 | 27 | 6 | – | 146 |
| §2 非功能需求 N | N-31 | 25 | 5 | – | 1 | 31 |
| §3 可视化需求 V | V-71 | 54 | 17 | 0 | – | 71 |
| §4 验收清单 | 50 条 | 46 | 4 | 0 | – | 50 |
| §5 开放问题 | 36 条 | 有实现 19 | 开放承接 12 | 已关闭 4＋已取消 1 | – | 36 |
| §6 设计文档核对 E | 14 项 | 13 | 1 | – | – | 14 |
| §7 文档间矛盾 G | (a)-(h) | – | – | – | 8 | 8 |
| **合计（状态行）** | | **251** | **54** | **6** | **9** | **320** |

总行数 356（320 状态行＋36 开放处置行）。测试基线（任务 20 后，2026-11-22）：`Ran 1306 tests in 631.762s, OK`（任务 12 基线 1014→任务 17 后 1133＋E2E 32→任务 18 后 1268→任务 19 增 test_m19_field.py 9＋test_m19_visual.py 17——原记 17/9 系两文件计数对调，终验 2026-11-22 实测更正，见勘误 10→任务 20 增 test_m20_obs.py 12（631s 系并发验证进程抢占 CPU 所致，结果绿零回退）；引擎/回测确定性零回退，test_bench 锚点全绿）。终验复跑（2026-11-22，审核 4cb0a254）：unittest `Ran 1294 tests in 533.639s, OK`；pytest `1294 passed, 32 subtests passed in 291.94s`；test_m5_visual 聚焦 `82 passed in 16.04s`。

### 8.2 ❌ 全量清单（6 条，按差距簇；任务 14 兜底处置后 19 条携带处置注记——任务 19 将场动态簇 12 条 ❌→✅ 簇清空移除、任务 20 将 F-OBS-06 ❌→✅ 移出并对 F-EVT-07 终局评估加固，余 6 条全部终定（5 行设计终局＋F-EVT-07 开放承接加固），见 §1–§4 各行）

1. **事件元数据层**（3）：F-EVT-07 事件优先级（任务 20 评估终局保持 ❌：信封八字段冻结＋FIFO 投递序，真实现必破确定性锚，开放承接 A#34，见 :22 行）｜F-EVT-08 事件字典注册表｜F-STR-09 流时间供定时器参考（关联开放 #34 TimerEvent 拥塞优先级无优先级字段可用）。
2. **副作用与优化**（2）：F-OP-08 Effect 隔离｜F-OP-10 融合优化（P1）。
3. **运行时动态**（1）：F-BIND-06 动态增删统一体实例（图编译期固定）。
4. ~~**场动态数值层**（12）~~：任务 19 落地清空——F-DYN-04/06/07/08/09/10、V-OP-07、V-DYN-01/02/06/07、验收 #8 全部 ❌→✅（勘误 9：config/field.py＋app.js computeFieldLayer 真实统计驱动＋style.css field-drift/光晕/折叠；套件 1294 全绿）。
5. ~~**观测延迟类**（1）~~：任务 20 落地清空——F-OBS-06 定时器触发延迟/转换延迟/过滤跳过计数 ❌→✅（run.py lag_view :906-1099 只读推导＋GET /api/lag :1996-1997；tests/test_m20_obs.py 12；套件 1306 全绿，engine/sdk/formulas/bodies 零改动；见勘误 11）。
6. **过程门禁**（1，任务 14 改判 ✅）：验收 #12——门禁载体＝refs/disposition.md（任务 13：A 段 36＋B 段 35 逐条落结论/证据/去向，显式去向记录＝降级方案；D 段 G(h)），门禁经该表满足，移出 ❌ 清单。

### 8.3 ⚠️ 主要部分实现项（54 条要点；任务 14 兜底处置后：F-EXE-02 翻 ✅ 移出，54 条全部携带处置注记——见 §1–§4 各行）

- 引擎无关的工程配套：F-OP-04 YAML 图描述｜F-RISK-02 风控规则热更新｜F-OBS-03 全量事件日志落盘（快照＋在途＋遥测归档已有）｜N-22/F-POOL-14 跨版本迁移器（version＋乐观锁已有）｜N-05 多机（分区＋xproc 已有）。
- 事件语义深化：F-EVT-03 per-kind schema 版本化｜F-EVT-06 事件级幂等键（seq＋池级幂等＋乐观锁已有）｜F-EVT-10 错基线 resync｜F-OP-24 SDK 注册返回 TimerEntry 含 next_ts（验收 #31 同判；调用方弃用，续订闭环在引擎）｜开放 #17 订阅过滤标准化（机制已落地 engine/core.py:235-251）。
- 观测补全：F-OBS-01 延迟分位｜F-OBS-02 按标的下钻｜F-OBS-04 配置版本化｜F-OBS-08 触发到发布延迟。
- 场动态弱表达（任务 19＋终验后仍 ⚠️ 部分）：F-DYN-02/03/05/14/16、V-OP-06（尺寸仅池卡缩放）、V-DYN-03/04/05/08/09/11/13、V-LAY-04/09/12、验收 #7/#11/#43——任务 19 已将 F-DYN-04/06/07/08/09/10、V-OP-07、V-DYN-01/02/06/07、验收 #8 翻 ✅（见勘误 9），终验 2026-11-22 裁定验收 #9 层间惯性 ⚠️→✅（卡片漂移差速真证据，见勘误 10），本行其余按设计处置维持。
- 其他：F-STR-03/05/06/07/08（背压传导/键对齐/延迟观测/第二实现/过滤点声明）、F-BIND-02/10、F-POOL-03/09、F-OP-05 延迟节点、N-04/06/10、V-CORE-03/04/08/09/15、V-OP-02、E11（F-EXE-02 高级订单类型已翻 ✅，任务 11 交付，移出）。

### 8.4 勘误与说明

1. F-EVT-11/F-OP-28/验收 #36（订阅条件过滤）**已实现**：engine/core.py:235-251 按订阅方声明 filters 对通用字段白名单过滤（不涉业务值），bodies/business.py:555 在用——早期「仅 kind 级订阅」判断有误，据实修正为 ✅。
2. F-DYN-05（通过率）：池有吞吐计数器（sdk/pool.py:72,390,433；tests/test_m3.py:198 submitted/admitted/rejected…），无逐统一体通过率机制与流出联动——按部分实现计 ⚠️。
3. V-DYN-06 与验收 #9：ui/app.js:751 为粒子按层差速，非卡片漂移惯性；惯性数值机制未实现（V-DYN-06 ❌，验收 #9 ⚠️）。
4. 开放 #8/#9 原文行号：映射记录两者均标 L1207-1210，经原文核对 #8＝多策略展示 L1204-1205、#9＝大规模布局 L1207-1210（映射笔误，已按原文修正）；#19 起于 L1250。
5. N-07 性能分层（Rust/C++）为意向项，按设计处置计 🔵。
6. 验收 #12（原文 L1361「进入 M3/M4 前」）：M3/M4＝演进里程碑（ch10 L1317-1318：M3 可视化/M4 生产化），非 §5 开放 #3/#4——原判「绑定开放 3/4 已有结论故 ✅」系误读；§5 自证 10 项开放无结论而 M3/M4 已进入，验收未满足，1c 改判 ❌（G-h 同步改写）。
7. 任务 1b 复核修正：F-OP-24/验收 #31——sdk/timer_client.py:24-26→engine/timer.py:106,132 register 实返回 TimerEntry（含 next_ts），原「注册返回 bool」备注不实，按字面「不返回 next_trigger」改判 ⚠️（统一体侧调用方弃用：timer_client.py:67、run.py:1112、backtest/runner.py:88；仅宿主 API run.py:1286-1296 序列化展示；续订闭环仍在引擎）。F-BT-05——/api/control 变速（run.py:1236-1237）＋单步（:1246-1250）＋UI 滑杆（app.js:972-973）上调 ✅。F-OP-03/F-EXE-01——TYPE_FACTORIES 实数 30 类（graph.py:562-592，原写 31）。F-EVT-06 补引池级幂等键（pool.py:215-217）。F-OBS-01 证据改 run.py:663-664,979-980（watermarks/backpressure）。F-DYN-06/07、V-OP-07 措辞改「代码无对应机制」（app.js:714,750 注释含「惯性/漂移」字样，*.py 零匹配）。
8. 任务 1c 复核修正（§3–§7 八缺陷＋微瑕，级联重算至终态）：①§4 #34-50 原文行号按验收 map 左移修正、#1-30 组范围 L1350-1379；②V-NO 组范围 L1060-1082（L1084 起系原文 §7）；③V-OP-06/V-DYN-04/验收 #7 ❌→⚠️——注意力＝当前服务标的数（app.js:216-240）经 --attn（:453-455）驱动亮度/辉光/文字阴影（style.css:1742-1750），池卡缩放 --pool-scale（style.css:1406-1412；app.js:466-467）：亮度已实现、大小仅池卡；V-DYN-01 ❌ 维持（辉光系按卡注意力非行情热点背景）；④验收 #12 ✅→❌（见勘误 6）；⑤E8 ⚠️→✅——频率控制三手段＝订阅过滤（engine/core.py:235-251）/背压（engine/bus.py:52-63 满拒计数）/语义拆分（sdk/pool.py:114 池读多流）均实现；⑥E11 归属表 13→19 行（原文 L733-766）；⑦折叠徽标引用改 app.js:85-86（原 88-93 系池容量徽标）；⑧V-LAY-09 证据改 :85-86/:88-93（原 898-904 系图例流深度/容量）；微瑕：E12 注「原文 M0-M5（M6 系执行计划延伸）」、事件流粒子证据改 drawParticles ui/app.js:765（原 :2193 系审计拦截飞行粒子）。终态（任务 14 兜底处置后）：§1 106/27/13、§2 25/5/–/1、§3 49/17/5、§4 44/5/1、§6 13/1、合计 237/55/19/9＝320（F-EXE-02/#12 两项翻转；40 ⚠️/❌ 行逐项按设计处置或开放承接，零未处置）、§8.2 19 条、§8.3 55 条。
9. 任务 19（场动态数值层落地，2026-11-21）：§8.2 场动态簇 12 行 ❌→✅（F-DYN-04/06/07/08/09/10、V-OP-07、V-DYN-01/02/06/07、验收 #8）——实现＝config/field.py（参数/模式/惯性单源）＋run.py graph["field"] 接线＋ui/app.js computeFieldLayer/applyFieldGlow/applyFieldMode（真实统计驱动：attentionFrac、stats.hot/last 递归采样、pool.throughput admitted/submitted、pool.fill）＋ui/style.css field-drift 关键帧/热点光晕/引力辉光/折叠压缩/画布场光（同一卡片语法，V-NO-17）；engine/sdk/formulas 零改动，套件 1294 全绿（1268 基线＋tests/test_m19_field.py 17＋test_m19_visual.py 9）。诚实披露：折叠压力与流出减速为数据依赖涌现——默认演示 DSL 通过率 1.0（pool.candidate 4/4 admitted、pool.resident 3/3），折叠压力 0.45×<0.55 阈值不折叠、流出因子 1.0 不减速；机制经真实吞吐通道在准入压力（真实数据/live DSL）下涌现，非预设参数（§4.7 L723-724 折叠＝通过率负反馈涌现结果）。模式切换为客户端运行时态（state.field.modeOverride 跨轮询保持），服务端配置单源不变（config/field.py FIELD_MODES/ACTIVE_MODE）。终态：§1 112/27/7、§3 54/17/0、§4 45/5/0、合计 249/55/7/9＝320。
10. 任务 19 终验收口（审核 4cb0a254，2026-11-22）：开发报 12 行 ❌→✅ 逐项核实成立（条款原文/实现锚点/测试/翻行注记五要素齐全；套件 1294 双口径亲跑绿、engine/sdk/formulas/bodies 零改动亲核、预算 11512 亲算、10 张截图 PIL/尺寸抽核、实测/推导互证精确）。兄弟行三候补裁量：验收 #9 ⚠️→✅——层间惯性机制已由任务 19 落地（LAYER_INERTIA＋dur=drift_period_ms×(0.45+1.3×inertia) 层差速＋幅度 EMA 惯性约束），勘误 3「惯性数值机制未实现」理由失效，非硬凑；验收 #7/V-DYN-04 维持 ⚠️（「大小」仅池卡缩放，全局尺寸未随服务数）；V-DYN-08 维持 ⚠️（「变暗/加锁」未实现，容量显示为诚实部分承载）。记录更正：开发报/勘误 9/§8.1 原记「test_m19_field.py 17＋test_m19_visual.py 9」系两文件计数对调，实测 field 9＋visual 17（总数 26 不变）；§4 小结漏同步 #8 翻行已补。终态（终验后）：§4 46/4/0、合计 250/54/7/9＝320。
11. 任务 20 收口（滞后/跳过只读观测，2026-11-22）：F-OBS-06 ❌→✅——实现＝run.py lag_view（:906-1099，def :927）三类只读推导＋GET /api/lag（:1996-1997）：(a) 定时器触发延迟＝事件 ts−payload.next_ts（pop_due 先续订 fresh 再返旧条目，next_ts＝本次到期时刻，engine/timer.py:209-241；回测域 [0,advance_step) 非恒 0）；(b) 池转换延迟＝台账相邻 ts 差 dwell＋timer 驱动滞后（admit/reside/exit 基＝阶段进入时刻 stage_ts——_apply 每转换重置 sdk/pool.py:376，Candidate/Admitted/Leaving 无重置 stage_ts 的自环；expire 基＝入池 entered_ts，Resident 自环 update/sector 只动 stage_ts 不动 entered_ts；台账 sdk/pool.py:542-552）；(c) 订阅过滤跳过＝Σ(received−inputs)（trace 调用环，engine/core.py:227；received 过滤前/inputs 过滤后）。tests/test_m20_obs.py 12 测试（推导精确重算/边界 [0,advance_step) 与 [0,expire_interval+advance_step)/窗口契约/通道限定 run.py 内/确定性守卫）。F-EVT-07 评估终局保持 ❌ 加固（:22 行注；信封八字段 envelope.py:13＋FIFO bus.py:141-146/core.py:199-203＋A#34 disposition.md:50＋Q20 :81＋条款 :784）。套件 1294→1306（`Ran 1306 tests in 631.762s, OK`，631s 系并发验证进程抢占 CPU，结果绿零回退）；engine/sdk/formulas/bodies/ui 零改动，m5 钉 11512 不变。终态：§1 113/27/6、合计 251/54/6/9＝320；§8.2 全行终定（余 6 ❌：5 行设计终局＋F-EVT-07 开放承接加固）。
12. 任务 20 终验记录更正（审核 4cb0a254，2026-11-22）：§8.3 头部「55 条要点／55 条全部携带处置注记」系任务 14 终态计数，勘误 10 裁定验收 #9 ⚠️→✅ 后未同步（:533 正文已记该翻转）；本次复计现行 ⚠️ 行数＝54（分节 27＋5＋17＋4＋1＝54，与 §8.1 合计一致），头部两处 55→54 更正；矩阵 548→549 行。
