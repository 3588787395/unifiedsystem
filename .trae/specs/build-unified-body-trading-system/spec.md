# 统一体量化交易系统 规范

## Why

把"统一体（Unified Body）+ 单一引擎契约 + 事件流"的架构意向落成一套可执行、可验收、可回放的量化交易系统。四份源文档（需求 v0.7、执行计划 v0.5、实施计划 v0.2、数学形式化）内容重叠且分散；本规范把它们收敛为唯一权威表述，作为后续实现的验收基线。

源文档映射：

| 来源 | 吸收内容 |
|---|---|
| 需求与意向 v0.7 | 术语、原则、功能需求 F-*、可视化 V-*、非功能 N-*、验收 50 条 |
| 执行计划 v0.5 | 容器分类 A–I、100 个功能算子、11 列可视化、M0–M6 里程碑 |
| 实施计划 v0.2 | 可视化强制交付规则、E/N/O/T 四类调试视图、S0–S24 步骤 |
| 数学形式化 | 七元组 𝕋、事件/流/统一体/引擎/定时器/池的形式定义、I1–I14 |

## What Changes

- 从零建立新工程（不改动任何既有仓库）：Python 核心引擎 + 本地网页可视化工作台。
- 引擎为常数行数、无业务状态、无 kind 分支的单一循环，职责仅五项：事件投递、背压、字节级树形快照存取、图版本切换、唯一定时器触发。
- 统一体是唯一节点类型，可递归组合；算子/池只是角色描述；折叠/展开是粒度选择。
- 交付规范文档、跟踪文档、里程碑实现；每个功能同时交付业务可视化与 E/N/O/T 调试可视化（强制验收项）。

## Impact

- 新增能力：engine-core、unified-body-tree、unified-timer、streams-backpressure、pool-lifecycle、design-tools、visualization-workbench、market-backtest。
- 新增代码：`engine/`、`sdk/`、`bodies/`、`config/`、`ui/`、`tests/`。
- 无破坏性变更（全新工程）。

---

## 1. 术语表（强制统一）

| 术语 | 定义 | 禁止用法 |
|---|---|---|
| 事件 Event | 状态变化或消息的不可变记录 | 不得把标的当作事件 |
| 事件信封 Envelope | `id, ts, seq, cat, kind, subject, payload, meta` | 不得增删字段 |
| 流 Stream | 图上一条边，有 schema、缓冲、顺序、背压语义 | 不得把流等同事件 |
| schema | 流上的事件类型契约（允许 kind 集合） | 不得运行时切换 |
| 背压 | 下游拥塞向上游传导的减速信号 | 不得无界增长 |
| subject | 载荷作用对象（标的/账户/策略） | — |
| 行情热点 | 外生驱动源 | 不得用随机游走替代 |
| 场 Field | 热点叠加形成的方向性引力，以事件传播 | 不得内建进引擎 |
| 注意力 Attention | 统一体被当前服务标的数表征的重要性 | 不得是预设属性 |
| 折叠 | 内层池标的来自外层池子集，数量递减 | 不是预设参数 |
| 引擎契约 NodeContract | `fn(state, [events]) -> (state, [events])` | 无第二签名 |
| 引擎不变判据 | 任何新需求先问"引擎代码是否要改"；要改即抽象错误 | — |
| 共享信息 | 经事件流传递、订阅者按 schema 消费的信息 | 引擎不持有、不缓存、不解释 |
| 算子库组件 SDK | 开发期依赖，提供通用语义；统一体函数内部使用 | 引擎不感知 |
| 引擎无状态 | 不持跨事件业务状态；流缓冲属流实现，state 属统一体 | — |
| 实体状态 Entity State | 统一体 state 中的标准 schema，由 EntityStore 承载 | 不是运行时对象 |
| 状态更新原语 | `put / apply_delta / remove / upsert`；统一体只能调用 | 不得自造合并规则 |
| 流载荷语义 | `snapshot / delta / command`，由流契约声明 | — |
| 物化统一体 | 订阅 delta、维护全量 state、产出 snapshot 的叶子统一体 | 不得新建引擎 |
| 激活 Activation | 订阅事件到达导致 fn 被调用 | ≠ 计算 |
| 计算 Computation | fn 内按事件类型与 state 决定是否产出 | ≠ 激活 |
| 视图 View | 统一体在自身 state 内维护的局部全局观 | 是缓存，不是本体 |
| 统一体 Unified Body | 引擎唯一认识的节点类型；基本构件，可递归 | 不是包装层 |
| 子统一体 Child Body | 父统一体 state 中递归包含的统一体 | — |
| 复合/叶子统一体 | 含/不含子统一体 | — |
| 统一体树 | 顶层统一体 + 递归子统一体；图 = 统一体树 + 树间事件流 | — |
| 算子角色 / 池角色 | 统一体在某个粒度下的角色描述 | 不是节点类型 |
| 折叠态 / 展开态 | 复合统一体显示为单卡片 / 内部显示子统一体 | 不是两种节点 |
| 提升 / 降合 | 子统一体提升为独立统一体 / 反向合并；重构操作 | 不是类型切换 |
| 唯一定时器 | 引擎单一全局定时器堆；先续订、再发布 TimerEvent | 不是业务调度器 |
| 定时注册 | `(body_id, kind, interval, end_time)` | 统一体不得返回 next_trigger |
| 到时事件 TimerEvent | 定时器发布的事件；是输入 | — |
| 定时器自闭环 | 只发事件，不调用统一体、不等待处理结果 | — |
| 时间源适配 | 回测=事件时间；实盘=wall clock；差异仅在适配器 | — |

强制规则：引擎 ≠ 统一体 ≠ 执行后端；系统只有一个引擎。场/反馈/惯性/折叠 = 事件或统一体或 SDK 组件。折叠态内部直接访问 = 内聚；统一体之间必须经事件流。

---

## 2. 系统契约

系统是七元组：

```
𝕋 ≜ ⟨ ℬ, 𝒮, Σ, ℋ, 𝒬, 𝒮𝒯, ⟶ ⟩
ℬ   统一体全集（运行时扁平 body 表；树是逻辑概念）
𝒮   流全集（schema, key, order, buffer, semantics, capacity）
Σ   订阅映射：𝒮 → 2^ℬ
ℋ   唯一全局定时器堆（多重集 {(body, kind, Δ, end, next)}）
𝒬   事件队列（总线缓冲；∀s: |Q_s| ≤ cap_s）
𝒮𝒯  状态存储（body_id ↦ serialize(state)，字节级）
⟶   全局转移关系，由 R1 定时触发 / R2 事件投递 / R3 快照定义
```

设计原则（全部为规范约束）：感知—决策—执行—反馈闭环；回测与实盘同构；解耦优先；事件五类收敛；核心圈固定、外围可配；一切动态机制以统一体/事件/SDK 实现；图是 DAG + 显式延迟打断反馈；统一表示（一张卡片语法覆盖所有形态）。

---

## 3. 引擎契约

### 3.1 数据结构

```
Body = { id, role_label, state, children(ids), subscribe(streams+filters),
         produce(streams), timers(registrations), fn, serialize, deserialize }
Engine = { body_table(flat), subscription_table(stream → body_ids),
           timer_heap(single), bus, store, graph_version, trace_sink }
```

### 3.2 循环（代码行数常数，不随 |ℬ|、|𝒮|、|kind| 增长）

```
loop:
  1 Tick:    h* = argmin(next); while h*.next <= now:
               next' = next + Δ
               if next' <= end: heap.push(h*, next')      # 先续订
               bus.publish(TimerEvent(h*))                # 再发布
               trace(T)
  2 Deliver: batch = bus.next_batch(); for stream, events in batch:
               for body in subs[stream]: state, out = body.fn(state, events)
                 body.state = state; bus.push_all(out); trace(N/E/O)
  3 Snapshot: if due: for body_id in body_table: store.put(id, serialize(state))
  4 Switch:  if batch contains cat=Ctrl with graph_version: switch at batch boundary
```

透明钩子（trace_sink）是只读旁路，不改变引擎语义、不持有业务状态。

### 3.3 引擎职责与禁止

职责：事件投递、背压传导、字节级树形快照存取（不解析内容）、图版本切换（确定性边界）、唯一定时器（注册/触发/先续订/再发布）。

禁止：按角色或事件 kind 分派；持有业务状态/共享上下文/事件历史；解析 state；内建动态机制；多引擎 + 调度器；每统一体独立定时器；运行时热改拓扑（仅图版本切换点）；定时器等待处理结果；统一体返回 next_trigger。

扩展点仅两个：新增统一体（注册到注册表）、替换流实现。

### 3.4 引擎不变判据（验收用）

新增需求若要求修改 `engine/` 代码，判定抽象错误，必须改写为统一体、事件、流契约或 SDK 组件。

---

## 4. 事件与流 schema

### 4.1 事件信封

| 字段 | 类型 | 说明 |
|---|---|---|
| id | uuid | 幂等键 |
| ts | float | 事件时间（回测=事件时间，实盘=墙钟） |
| seq | int | 全局单调序号 |
| cat | enum | `Cmd / Evt / St / Tmr / Ctrl`（五类正交） |
| kind | str | 事件类型，schema 版本化 |
| subject | str | 作用对象 |
| payload | JSON 对象 | 参数化载荷；不可变 |
| meta | JSON 对象 | 幂等键、优先级、版本、trace 等 |

规则：不可变；去重按幂等键；优先级 `pri` 行情类可丢旧快照、订单/成交不可丢；kind 注册表带版本与兼容检查。

### 4.2 标准 kind 基线

| cat | kind | 用途 |
|---|---|---|
| Tmr | `timer.tick` | 到时事件 |
| Ctrl | `ctrl.timer.register/update/cancel` | 定时注册/改周期/取消 |
| Ctrl | `ctrl.graph.switch` | 图版本切换（批次边界） |
| Evt | `market.bar` | 行情 Bar |
| Evt | `field.update` | 场/热点快照 |
| Evt | `attention.update` | 注意力统计 |
| Evt | `pool.snapshot / pool.delta / pool.sorted / pool.alert` | 池读接口 |
| Cmd | `pool.command` | 池写接口唯一入口 |
| Evt | `factor.value` | 因子值 |
| Evt | `signal.value` | 信号 |
| Evt | `order.intent` | 订单意图 |
| Evt | `order.report` | 订单状态回报 |
| Evt | `fill.report` | 成交回报 |
| Evt | `position.update` | 持仓变化 |
| Evt | `risk.alert` | 风控告警/拦截 |
| Evt | `metrics.update` | 绩效指标 |

新增 kind = 新增字典项 + schema + 流 + 订阅；**不修改引擎**。

### 4.3 流六元组

```
s ≜ ⟨ schema(kind 集合), key(分区键), order(FIFO|Causal),
      buffer(Bounded|Latest), semantics(Snapshot|Delta|Command), capacity ⟩
```

- 默认有界队列；背压反向传导；`Bounded` 满时阻塞/告警，`Latest` 覆盖旧快照。
- 载荷语义与状态原语匹配：Snapshot→put；Delta→apply_delta；Command→command_handler。
- 订阅可声明过滤（按 kind/subject），过滤在流契约中标准化；引擎只按订阅表投递。
- 流实现可替换（扩展点之一）；流暴露水位、延迟、丢弃数、背压次数。

---

## 5. 唯一定时器契约

注册：SDK 经 `ctrl.timer.*` 事件写入 `(body_id, kind, interval, end_time)`。

触发（严格顺序）：

```
now  = 时间源适配器当前时间
next = now + interval
if next <= end_time: heap.push(body_id, kind, next, end_time)   # 先续订
bus.publish(TimerEvent(body_id, kind, ts=now))                  # 再发布
```

不变式：唯一堆；`next <= end_time`；触发顺序按 `(next, seq)` 字典序；先续订后发布；发布后立即返回不等待；统一体只消费 TimerEvent，不参与续订；定时器堆无业务状态、不快照，回放靠重放 TimerEvent 或重建注册堆（两实现确定性等价）；动态改周期/取消走 Control 事件。

---

## 6. 统一体、递归与折叠/展开

```
b ≜ ⟨ id, role, S(复合 state), C(子统一体), sub, prod, Tm, f ⟩
role ∈ {Operator, Pool, Composite}   # 仅是描述，引擎不读
f : S × ℰ* → S × ℰ*
```

- 递归：引擎只调顶层统一体 fn，递归在 fn 内；子体有自己的 subscribe/produce 声明，父体负责路由；子体快照按 body_id 独立存取；子体定时由父转发或直接注册（SDK 约定）。
- 折叠态：子体不独立订阅、不独立注册定时，父 fn 内直接调用（内聚）。
- 展开态：子体独立声明订阅/定时，跨统一体经事件流。
- 提升/降合：重构操作；记录 state 迁移、订阅迁移、定时迁移、语义差异（内聚 vs 解耦、快照边界、版本迁移）。
- 纯组织容器：`S=∅ ∧ prod=∅ ∧ Tm=∅ ∧ Hist=∅ ∧ f=forward`；可在图编译期消除为订阅表重写（外部行为等价）。
- 有功能容器：有本层 state / 产出 / 定时 / 历史 / fn 逻辑之一。
- 耦合检验：删除任一顶层统一体，其余仍编译运行；展开态删除池统一体，业务体走默认分支；折叠态是单一编译单元。

容器分类 A–I（模式库候选）：A 纯组织（Group/Layer/Strategy/View）；B 路由（Router/Splitter/Merger/Balancer/Sharder/Switch/Conditional）；C 状态缓冲（Buffer/Window/Dedup/Cache/History/SnapshotHolder/Counter/Sampler/Throttler）；D 批处理（Batcher/Materializer/Aggregator/Sorter/Aligner）；E 控制流（Sequencer/Parallel/ConditionalExec/Retry/CircuitBreaker/Timeout/Delay/TimerTrigger）；F 生命周期（Pool/Universe/Watchlist/PositionBook/OrderBook/PoolSegment）；G 组合编排（Pipeline/Fanout/Fanin/Join/Group/Stage）；H 观测风控（Monitor/Probe/Tracer/Gate/FilterChain/Auditor）；I 部署（ProcessBoundary/ReplicaSet/MigrationGroup）。

---

## 7. 池角色与生命周期状态机

```
S_pool = ⟨ E(实体集合), Φ(阶段函数), T(转换函数), I(不变式) ⟩
Φ = {Candidate, Admitted, Resident, Leaving, Terminated}
→ ⊆ Φ × Trigger × Φ
Candidate --admit--> Admitted --reside--> Resident --expire--> Leaving --exit--> Terminated
Resident --alert--> Resident（产出 PoolAlert）
Resident --sector_change--> Resident（字段更新）
```

- 状态机定义在池角色统一体 state schema 内；SDK 提供转换原语与不变式检查。
- 读接口：PoolEvent（snapshot/delta/sorted/alert），多对多订阅。
- 写接口：PoolCommand 单一入口；多写者经同一流汇入，按流契约顺序应用；幂等键 + 期望版本可选。
- 定时驱动：注册 `expire_tick / alert_tick / sector_check_tick` 到唯一定时器；业务统一体静默时生命周期仍按节律推进。
- 不变式：阶段单调（终态不再接受非 Reset）；实体阶段唯一；转换函数全定义；容量上限。

---

## 8. 十四条不变式（验收基线）

| 编号 | 不变式 | 可执行检验 |
|---|---|---|
| I1 | 引擎唯一：\|Engines\|=1 | 代码中仅一个 Engine 类实例化入口 |
| I2 | 签名唯一：∀b, signature(f_b)=(S×ℰ*)→(S×ℰ*) | 类型检查 + 运行时校验返回值 |
| I3 | 引擎无业务状态：EngineState_business=∅ | 引擎字段审计 |
| I4 | 引擎不感知角色：行为不依赖 role_b | 引擎源码无 role 读取 |
| I5 | 状态独立快照：∀b，按 body_id 独立存取 | 快照含全部 body_id 且互不覆盖 |
| I6 | 定时器唯一：\|ℋ\|=1 | 单堆实例 |
| I7 | 先续订后发布 | 定时器事件日志顺序断言 |
| I8 | 定时器不等待 | 触发调用栈不含 fn |
| I9 | 订阅唯一路径：b₁→b₂ 仅当 ∃s∈prod₁∩sub₂ | 图编译校验 |
| I10 | 内聚允许：同父子体直接访问合法 | 折叠态运行 |
| I11 | 折叠/展开外部行为等价 | 同一输入跑两配置，事件序列一致 |
| I12 | 消除等价：Exec(𝕋,E)=Exec(Elim(𝕋),E) | 纯组织消除前后对比 |
| I13 | 重放确定：Replay(E,G,S₀)=Exec(E,G,S₀) | 逐字节状态比较 |
| I14 | 背压有界：∀s，\|Q_s\|≤cap_s | 队列水位断言 |

引擎常数性：`|code(𝕋)| = O(1)` 关于 |ℬ|,|𝒮|,|K|,|T|,|Φ|。

---

## 9. 可视化规范（强制）

### 9.1 双轨交付规则（每一步都适用）

每个功能交付必须同时包含：功能实现 + 业务可视化 + 调试可视化（E/N/O/T）。缺一项视为未完成。

- **E-类（事件）**：EventTracer 显示最近事件 `[seq][ts][cat/kind][subject][payload摘要][状态]`，可展开完整信封与处理链，点击定位到消费 body。
- **N-类（引擎）**：EngineLoop 每帧 `[迭代][取事件数][投递数][fn耗时][快照大小][背压][定时器触发数][图版本]`；可暂停/单步。
- **O-类（算子）**：BodyInspector 显示 fn 签名、订阅/产出流、state schema 与字节数、最近 10 次调用（输入/state diff/输出/耗时）。
- **T-类（定时器）**：TimerHeap 显示全部注册项 `[body][kind][next][interval][end_time]`，最早触发高亮，续订日志严格"续订→发布"。

### 9.2 业务可视化语法

- 一张卡片 = 一个统一体：上部名称/角色/schema，中部子体（折叠隐藏），下部 state 摘要（池角色为阶段分布）。
- 层 = 一列；11 列：时钟→数据→清洗→因子→信号→组合→风控→订单→执行→持仓→绩效。
- 统一体之间 = 贝塞尔连线 + 流动粒子；粒子颜色 = 上游 schema；线型 = snapshot 实线 / delta 点线 / command 虚线 / 旁路细点线。
- 卡片形状：功能算子直角矩形；容器圆角（纯组织虚线、有功能粗实线）；交易要素圆形。
- 卡片尺寸/辉光 ∝ 服务标的数；不同层漂移速度不同（惯性差异）；池卡片内圆点 = 标的，填充度 = 容量使用率；定时器环 = next_trigger 倒计时。
- 动态必须对应真实机制（场梯度、正负反馈、生命周期转换），不得随机动画；纯视觉动画不影响回测状态。

禁止：同心环；统一体与池两个独立图；三段式布局；通用图论图替代统一体树；随机游走；为折叠/展开新增图形语法；把定时器画成业务调度器；另建可视化数据通道。

### 9.3 工作台组成

主画布（业务可视化）+ 右侧开发者视图（EventTracer/EngineLoop/TimerHeap/SubscriptionTable/BodyInspector/SnapshotViewer/Linter）+ 底部日志。数据全部来自引擎同一批事件与 state 快照（只读 trace 旁路）。

---

## 10. 里程碑与交付映射

| 里程碑 | 内容 | 可视化强制项 |
|---|---|---|
| M0 | 信封/五类事件、内存流、StateStore、引擎主循环、叶子统一体、汇、最小可观测 | E、N |
| M1 | 唯一定时器、Control 事件、时间源、树形快照、图版本、扁平表、常数性测试 | T、N |
| M2 | 递归/折叠态、dispatch、EntityStore、载荷语义、物化体、容器标注、linter 基础 | O、E |
| M3 | 生命周期状态机、池角色、展开态、提升/降合、F 类容器、耦合检验 | O、T |
| M4 | 类型系统、结构 linter L1–L10、模式库、纯组织消除、提升阈值 | Linter |
| M5 | 业务可视化完备（11 列/卡片/粒子/折叠展开/生命周期动画/暂停调速）+ 四类调试视图联动 | 全部 |
| M6（本次不展开） | 持久化、多进程、审计、监控 | 生产视图 |

---

## ADDED Requirements

### Requirement: 引擎唯一与常数性

系统 SHALL 只包含一个引擎、一个事件循环、一个统一体签名 `fn(state, [events]) -> (state, [events])`；引擎代码行数 SHALL 与统一体数量、流数量、事件类型数量无关。

#### Scenario: 新增事件类型
- **WHEN** 注册新 kind 与流并新增订阅者
- **THEN** `engine/` 不变，事件正常投递，引擎常数性测试通过

#### Scenario: 循环无分派
- **WHEN** 静态检查引擎源码
- **THEN** 不存在对具体 kind 的判断、不存在对 role 的分派、不存在 state 内容解析

### Requirement: 唯一定时器

所有到时事件 SHALL 注册到唯一全局定时器堆；触发 SHALL 先续订、再发布 TimerEvent；定时器 SHALL NOT 调用统一体 fn 或等待处理结果；统一体 SHALL NOT 返回 next_trigger。

#### Scenario: 触发顺序
- **WHEN** 两个注册在同时刻到期
- **THEN** 按 (next, seq) 字典序触发；日志中续订记录先于发布记录

#### Scenario: 取消与改周期
- **WHEN** 发出 `ctrl.timer.cancel` / `ctrl.timer.update`
- **THEN** 堆中对应项被移除/更新，之后不再触发旧周期

### Requirement: 统一体递归与折叠/展开

统一体 SHALL 可递归包含子统一体；所有形态（纯算子/纯池/一算一池/多算一池/一算多池/多算多池/群组）SHALL 由统一体组合表达；折叠/展开 SHALL 是同一统一体的粒度选择，不得引入第二套节点类型或引擎。

#### Scenario: 折叠态内聚
- **WHEN** 复合统一体处于折叠态
- **THEN** 子体无独立订阅/定时，父 fn 内直接调用，引擎只调用父体

#### Scenario: 展开与提升
- **WHEN** 配置改为展开态或执行提升
- **THEN** 子体获得独立订阅/定时；订阅表与定时器堆中 body_id 相应变化；外部行为等价

#### Scenario: 删除检验
- **WHEN** 删除任一顶层统一体
- **THEN** 其余统一体仍可运行；不残留其订阅

### Requirement: 池角色与生命周期

池角色 SHALL 是统一体的角色形态；生命周期状态机 SHALL 定义在其 state schema 内；读接口 SHALL 为多对多 PoolEvent，写接口 SHALL 为单一入口 PoolCommand；生命周期推进 SHALL 由唯一定时器驱动，且不依赖业务统一体激活。

#### Scenario: 业务静默
- **WHEN** 所有业务统一体不产生事件
- **THEN** 池阶段分布仍随定时器推进，并产出 PoolEvent

### Requirement: 事件与流

所有事件 SHALL 使用统一信封与五类正交分类；事件 SHALL 不可变、可去重、可重放；流 SHALL 声明 schema/分区键/顺序/缓冲/载荷语义/容量；队列 SHALL 有界且背压可传导。

#### Scenario: 背压
- **WHEN** 下游消费不足，队列达到容量上限
- **THEN** 水位不超过容量，产生背压计数，上游可见减速信号

#### Scenario: 重放确定
- **WHEN** 同一事件序列、同一图版本、同一初始快照重放
- **THEN** 最终各 body 序列化状态逐字节一致

#### Scenario: 载荷语义
- **WHEN** 流声明为 delta 且下游应用
- **THEN** 只经 `apply_delta` 原语更新；物化统一体可将 delta 桥接为 snapshot

### Requirement: 可视化双轨强制交付

每个功能交付 SHALL 同时提供业务可视化与 E/N/O/T 调试可视化，并消费引擎同一批事件与状态快照，不得另建数据通道。

#### Scenario: 事件可追踪
- **WHEN** 任意事件产生
- **THEN** EventTracer 出现该行，状态从排队→投递→已处理，可展开完整信封与处理链

#### Scenario: 算子可检查
- **WHEN** 点击任意业务卡片
- **THEN** BodyInspector 显示该 body 的签名/订阅/产出/schema/state 大小与最近 10 次调用（输入、state diff、输出、耗时）

#### Scenario: 定时器可观察
- **WHEN** 定时器触发
- **THEN** TimerHeap 最早触发项高亮，续订日志顺序为"续订→发布"，对应卡片环形倒计时重置

#### Scenario: 纯视觉不影响状态
- **WHEN** 暂停/调速或关闭调试视图
- **THEN** 回测状态与事件序列不受影响

### Requirement: 设计时校验

图 DSL SHALL 在配置期进行 schema 类型校验与结构 linter；纯组织容器 SHALL NOT 有本层 state 写入或 I/O 产出；提升/降合 SHALL 留下语义差异记录。

#### Scenario: 违规配置
- **WHEN** 配置声明纯组织容器但含本层 state
- **THEN** linter 命中并报错，画布不渲染该图并给出修复建议

### Requirement: 回测与实盘同构

同一份策略/统一体图 SHALL 同时用于回测与实盘；差异只在时间源适配器与执行适配器；回测按事件时间推进，实盘按 wall clock。

#### Scenario: 时间源切换
- **WHEN** 切换回测/实盘时间源
- **THEN** 引擎循环与定时器触发逻辑不变，仅状态栏时间源标签与时间值变化

---

## 开放问题清单（保留，实现期给出结论或降级方案）

| # | 问题 | 本次处理 |
|---|---|---|
| 1 | 池段设计 | 池 state schema 内分组字段 `segment`；折叠态内嵌 |
| 2 | 跨列流动展示 | 统一贝塞尔语法，允许跳层 |
| 3 | 池容量上限 | 不变式 + SDK 检查，配置注入 |
| 4 | 热点生成 | 独立统一体产出 `field.update` |
| 5 | 引力与容量冲突 | 显式 `pool.alert` 拒收事件 |
| 6 | 通过率与回测关系 | 统一体筛选逻辑参数化 |
| 7 | 位置漂移影响回测 | 纯视觉，不改状态 |
| 8 | 多策略共存 | 逻辑隔离，视觉对照可选 |
| 9 | 大规模布局 | 折叠 + zoom（本次 22 卡片基线） |
| 10 | 场耦合与独立性 | 删除产出者后订阅者走默认分支 |
| 11 | 折叠内层子集可视化 | 溯源高亮（交互功能，M5 可选） |
| 12 | 淘汰去向 | 显式离开事件 + 离开动画 |
| 13 | 共享信息扇出性能 | 流实现承担 |
| 14 | SDK 版本兼容 | schema 版本 + 迁移 |
| 15 | 产出者故障隔离 | "无场"与"零场"区分 |
| 16 | next_trigger 暴露 | 已关闭：定时器自闭环 |
| 17 | 订阅过滤标准化 | 流契约声明 kind/subject 过滤 |
| 18 | 池分区 | state schema 与分区键对齐 |
| 19 | PoolCommand 幂等顺序 | 幂等键 + 期望版本 |
| 20 | 下游禁用时积压 | 背压 + 丢弃策略 |
| 21 | 物化体分区 | 单分区基线，分区后续 |
| 22 | 权威实体状态产出者 | 单一产出者 + 版本化 |
| 23 | 定时器序列等价验证 | 回测/实盘触发序列对比测试 |
| 24 | 池自驱动 vs 算子驱动 | 已取消：所有统一体可注册定时 |
| 25 | 池 schema 迁移 | 版本字段 + 迁移函数 |
| 26 | 读接口拆分粒度 | snapshot/delta/sorted/alert 四条 |
| 27 | 多策略共享池 | 提升为独立统一体 + 多对多订阅 |
| 28 | 阶段按策略配置 | 阶段枚举由 schema 配置 |
| 29 | 多写者顺序 | 流 FIFO + seq |
| 30 | 递归深度/快照增量 | 深度告警阈值 + 全量快照基线 |
| 31 | 提升/降合语义记录 | JSON 记录写入 `artifacts/refactor/*.json` |
| 32 | 定时器堆规模 | 二叉堆基线，分层堆后续 |
| 33 | 重放两实现等价 | 单测覆盖对比 |
| 34 | TimerEvent 优先级 | 不丢弃 TimerEvent；行情可丢 |
| 35 | 子体数量与 fn 复杂度 | SDK dispatch 表脚手架 |
| 36 | 子体读接口暴露 | 父代理基线（可配置直接订阅） |

---

## 实现进度（跟踪，随实现更新）

| 里程碑 | 状态 | 证据 |
|---|---|---|
| MS-1 规范与跟踪文档 | 完成 | spec.md / tasks.md / checklist.md 定稿 |
| M0 引擎闭环 | 完成 | 19 项单测；重放 digest 一致；工作台 11 列 22 卡 |
| M1 唯一定时器 | 完成 | 34 项单测；先续订后发布日志；TimerHeap/倒计时环浏览器实测 |
| M2 复合统一体与实体状态 | 完成 | 60 项单测；折叠态递归路由、树形快照、EntityStore、物化体、图 DSL、展开等价测试 |
| M3 池角色与展开态 | 完成 | 100 项单测；生命周期五阶段/读写分离/三定时推进；候选池→停留池链路；运行中展开/折叠与状态/订阅/定时迁移、Refactor 面板；`--once` digest 6c4f4233…9b62 两次一致 |
| M4 设计时工具 | 完成 | 133 项单测；类型系统 T1–T5 配置期报错；L1–L10 巡检（0 error/3 warning）；9 类 + 11 域模式模板全部可运行；纯组织消除与等价验证；Linter 面板可用 |
| M5 业务链路 | 完成（Task 7） | 167 项单测；22 卡全部激活并跑通行情→绩效全链路；CSV 回放（`--csv`）与因子批次横截面 z-score；回测净值 1001318.773096、收益率 0.001319、回撤 -0.004322、成交 281；`--restore-check ok=True`；digest `cc3ce7e2…8a2a` 两次一致 |
| M5 可视化完备与验收 | 完成（Task 8/9/10） | 173 项单测全绿；22 卡业务 stats + 容器/本层 state 徽标；24 条 schema 连线 + 59 个流动粒子（暂停/动效开关冻结）；图例/帮助/tooltip/点击上下游高亮、Ctrl+滚轮调速；EventTracer↔流粒子、TimerHeap↔定时环、BodyInspector↔卡片联动；`GET /api/snapshot?id=` 按 body_id 查看 state 字节；工作台自检 11 列/22 卡/2 池/E/N/O/T 面板均有数据；checklist H1–H15、I1–I3 全部通过 |
| M6 真实行情与真实回测 | 完成（Task 11/12） | 通达信本地日线 6 标的 198 交易日 1188 Bar；成交 33；净值 970436.768041、收益率 -2.9563%、最大回撤 -8.1697%、净值点 178；digest `ce70790e…363f`（PYTHONHASHSEED 0/1 两次一致）；`tests/test_real_data.py` 7 项 |
| M6 动画主体可视化 | 完成（Task 13/14/15） | 引擎节拍/事件链路/定时器堆/全局统计/净值五块持续动画 + 每卡收发/频率/耗时三分布 + 折叠态微型图；按钮化启动/暂停/单步/调速/切换图/导入/回测/测试/设计/演示；`ui/ops.js` |
| M6 单界面多模式 | 完成（Task 16） | `OPS.setMode` 六模式（run/design/debug/replay/simulate/present）；单一 RAF 循环承载粒子/连线/五块动画/三分布；回放按日下采样覆盖 198 日、可切当日 20 帧细粒度并标注窗口区间，digest 只读；仿真走历史行情同引擎并支持 ×1/×2/×4/×8 快进；设计视图点击增删统一体/连线；回测口径显式标注实时/完整，成交只取 `fill.report`/撮合 `fills`；前端固定 4 文件、总行数 7300（≤7300） |

---

## 真实行情与回测（M6 补充）

### Requirement: 行情源必须为真实数据

验收链路 SHALL 使用本地真实行情，不得以确定性合成 Bar 充当验收数据。行情源优先级：
1. 通达信本地日线 `vipdoc/<market>/lday/<market><code>.day`（32 字节记录 `date/open/high/low/close/amount/volume/reserved`，价格 ×100）；
2. CSV / Parquet 行情文件导入（列 `symbol/open/high/low/close/volume`，可选 `date/index`）；
3. 合成 Bar 仅保留为引擎单测基线，工作台与验收报告 SHALL NOT 标为真实回测。

行情源 SHALL 在遥测中输出 `source/label/start/end/days/bars/total_bars/symbols/missing`，缺失标的 SHALL 显式记入 `missing` 而非静默跳过。行情源 `index` SHALL 表示已消费交易日；`exhausted=True` 后 SHALL 停在 `days`，不得继续随 `market.session` 增长，遥测/状态栏 SHALL NOT 出现 `index > days` 的自相矛盾数值。

#### Scenario: 本地目录不可用
- **WHEN** 通则信目录缺失或标的日线文件不存在
- **THEN** 加载器报错或缺项列表非空，不回落合成行情

### Requirement: 真实标的全链路可核对

`行情 → 清洗 → 因子 → 信号 → 委托/成交 → 持仓与净值` SHALL 用真实行情逐日回放，成交与净值 SHALL 来自撮合与持仓账本，SHALL NOT 使用估算值。回测末端 SHALL 补足结算帧，保证区间最后一个交易日的行情与净值计入结果。

#### Scenario: 参数可配置
- **WHEN** 指定 `--fast/--slow/--symbols/--start/--end/--notional/--cash`
- **THEN** 双均线算子按新参数运行，结果 JSON 的 `strategy` 字段回显实际参数

#### Scenario: 结果可核对
- **WHEN** 运行真实回测
- **THEN** 输出收益率、最大回撤、成交次数、净值曲线（含日期轴），并断言 `净值 = 初始资金 × (1 + 收益率)`、`净值点数 = 交易日数 - 21`

### 验收数据（2026-11-08 实测）

| 项 | 值 |
|---|---|
| 数据来源 | 通达信本地日线 `H:\GTJA\RichEZ\newVer\vipdoc`（source=`tdx`） |
| 标的 | 600000.SH、600036.SH、601318.SH、600519.SH、000001.SZ、000858.SZ |
| 回测区间 | 请求 2026-01-01..2026-10-31（默认），实际 2026-01-05..2026-10-30 |
| 交易日 / Bar | 198 日 / 1188 条（198×6，`total_bars=1188`，`missing=[]`） |
| 引擎帧 | 3980（198×20 + 20 结算帧，`frames_per_day=20`） |
| 策略 | 双均线 fast=5 slow=20 min_spread=0，名义 1,000,000，初始资金 1,000,000 |
| 成交次数 | 33 |
| 期末净值 | 970,436.768041（cash 342,803.168041、持仓 3、已实现 -56,991.195941） |
| 收益率 | -2.9563%（`net_return=-0.029563`） |
| 最大回撤 | -8.1697%（`max_drawdown=-0.08169746`） |
| 换手 | 6,538,781.192985 |
| 净值曲线 | 178 点（首点初始资金，2026-02-03..2026-10-30） |
| digest | `f5d8431bd4092d8def84e961f5865a8ce9020213be294becbef675dc5d665bac`（绩效计数改名 `valuation_updates` 后的基线；数值与旧基线一致） |
| 产物 | `artifacts/real_backtest.json` |

---

## 可视化规范（动画主体，M6 补充）

动画 SHALL 是可视化的主体，文字与面板为辅助；动画数据 SHALL 全部来自 `/api/telemetry` 与 `/api/graph` 只读快照，SHALL NOT 反向写入引擎状态、SHALL NOT 建立独立数据通道。

### 动画清单与数据来源

| # | 动画 | 画面元素 | 数据来源 | 折叠态行为 |
|---|---|---|---|---|
| V1 | 引擎节拍 | 帧条带 + 扫描线、快照环扩散、事件传送带粒子、底部 `取事件/投递/耗时/快照字节/背压` 滚动数值 | `telemetry.frames`、`engine`、`streams` | 卡片 `summary` 内保留 `mini-spark` 微型帧率图 |
| V2 | 事件链路 | 按 pushed 排序的流车道、按流类型的粒子、点击事件后的追踪带（流 → bodies → 完成） | `telemetry.events`、`streams.pushed` | 保留流计数迷你条形 |
| V3 | 定时器堆 | 二叉堆树（最小堆布局）+ 到期顺序条、倒计时弧、续订白环闪光、堆规模 | `telemetry.timers`（`entries/log/heap_size`） | 保留最近到期数迷你图 |
| V4 | 全局统计 | 吞吐脉冲、积压/背压水位、延迟 p50/p95、池五阶段迁移、注意力变化 | `telemetry.streams/engine/pools/attention` | 保留吞吐迷你曲线 |
| V5 | 净值曲线 | 净值折线 + 回撤阴影 + 末端脉冲，回测结果优先于仿真 | `/api/backtest` 结果 `equity_curve/equity_dates` | 保留净值迷你曲线 |
| V6 | 每卡收发分布 | 上下堆叠的收/发柱，按来源与去向 | `events[k].bodies`、`body.prods` | `mini-spark` 收发微型图 |
| V7 | 每卡事件频率 | 衰减直方图（频谱）滚动刷新 | 每轮新事件按 kind 计数 | `mini-spark` 频率微型图 |
| V8 | 每卡计算时长 | 直方图（短青长橙热力）+ p50/p95 分位竖线 | `calls`（按 iteration 取 ms） | `mini-spark` 耗时微型图 |
| V9 | 生命周期/注意力 | 池阶段点移动、离开淡出、告警闪烁、卡片辉光随标的数缩放 | `pools.stage_counts`、`attention` | 卡片徽标保留阶段数字 |

### 折叠态行为

- 面板折叠时 SHALL 保留可见微型动效与关键数值（`canvas.mini-spark`），SHALL NOT 退化为一行标题；折叠标题 SHALL 带脉冲点。
- 卡片内三分布画布 SHALL 常驻，不随面板折叠消失。
- 暂停（空格/按钮）、动效关闭、页面隐藏时动画 SHALL 冻结，且统计口径不变。

### 可执行验收标准

1. 打开工作台后，V1–V5 五块画布在同一屏内持续刷新（≥2 fps），暂停后立即静止，恢复后继续。
2. 任一卡片可见 V6/V7/V8 三块画布且随事件更新；卡片数 × 3 的画布全部存在。
3. 点击任一事件行，V2 追踪带画出该事件的流与经过的统一体，再次点击或 Esc 清除。
4. 定时器条目在到期时环归零并有白色续订闪光；`next` 递增。
5. 折叠任一 `<details>` 面板，其标题旁可见微型图/脉冲点，且关键数值仍可读；微型图在折叠期间持续更新。
6. 回测完成后 V5 出现真实净值曲线，`#run-summary` 显示口径行（实时/完整、区间、进度）、策略参数、净值/收益/回撤/成交/点数；实时成交取 `fill.report` 计数。
7. 所有控制与测试（启动/暂停/单步/调速、切换图、导入行情、运行回测、运行测试、设计视图、演示模式）均可点击完成，无需控制台执行 JS。
8. 同一页面内六个模式按钮可见；设计/调试自动暂停并展开对应面板，展示隐藏文字但画布继续运动，仿真显示快进控件且时间源为历史行情。
9. 回放模式拖动时间轴后，`#stat-iteration`、事件列表、卡片三分布与顶部动画随帧变化；`#replay-digest` 显示 digest 前 12 位。
10. 全局仅一处持续 `requestAnimationFrame`（`ui/ops.js`）；前端固定 4 文件且总行数 ≤7300。
11. 「收起动画」后顶部动画压缩为迷你条，五块画布的动画与关键数值仍持续更新，不能整块隐藏。
12. 设计视图可点击新增统一体、新增连线、逐行删除；每次操作经同一 `/api/design` 编译应用，设计模式保持暂停。
13. 右侧摘要在实时与完整回测之间切换口径标记，且两者数据来源与语义可区分（实时=至今/未完成，完整=198日/已落盘/digest）。

### Requirement: 平台可编排/可运行/可调试/可展示

工作台 SHALL 支持在设计视图中增删统一体/连线/定时器（`GET/POST /api/design`），支持演示模式隐藏文字只留动画（`body.present`）。

#### Scenario: 演示模式
- **WHEN** 点击模式栏「展示」或按 `P`
- **THEN** 隐藏侧栏、日志、卡片文字与徽标，动画画布继续运行；再次点击回到「运行」

---

## 单界面多模式（强制架构约束，与动画要求同级）

编排、运行、调试、展示、回放、仿真 SHALL 在同一界面完成，通过一个模式状态机改变同一套视图的行为与可见性；SHALL NOT 为模式复制页面、复制渲染代码或建立第二条数据链路。

### Requirement: 六个模式与一份状态

模式枚举固定为 `design / run / debug / present / replay / simulate`，状态仅存于 `OPS.mode`，模式只控制三件事：

| 模式 | 能否编辑 | 显示什么 | 时间源 | 引擎 |
|---|---|---|---|---|
| run | 否 | 全部视图 + 动画 | `/api/telemetry` 实时 | 运行 |
| design | 是（点击编排 + 设计视图 DSL） | 设计抽屉 + 同一套卡片/动画 | 引擎暂停 | 暂停 |
| debug | 否 | 全部侧栏面板展开 + 动画 | 引擎暂停 | 暂停/单步 |
| replay | 否 | 回放时间轴 + 同一套视图 | 冻结遥测切片 | 暂停 |
| simulate | 否 | 全部视图 + 快进倍速 | 历史行情（真实/CSV） | 运行 |
| present | 否 | 只留画布与微型动效 | 实时或当前冻结源 | 运行 |

切换模式 SHALL 只调用 `OPS.setMode(name)`；禁止每个模式各写一份 `renderXxx`。

### Requirement: 单一渲染循环与单一数据源

- 全站 SHALL 只有一套持续 `requestAnimationFrame` 循环，位于 `ui/ops.js` 的 `frame()`；`app.js` 的粒子推进改为 `window.drawParticles(now)`、连线重排改为 `window.drainGraphDirty()` 脏位，由该循环排空。
- 所有动画 SHALL 只读 `/api/telemetry` 与 `/api/graph` 快照；回放 SHALL 把冻结的遥测切片保持同一 schema（`frames/events/calls/timers/watermarks/digest`），交给同一个 `applyTelemetry()`。按日归档帧与逐帧流计数同样由该遥测采集产生，不做第二份状态复制。
- 回放数据可由 `/api/telemetry` 或同源只读投影 `/api/replay` 取得；两者共用同一 `System` 采集与 digest，`/api/replay` 只是按日视图的 schema 子集，SHALL NOT 建立第二套事件采集或第二条渲染链路。`digest` 只读输出，用于核对重放可复现性。

### Requirement: 回放与仿真走同一引擎路径

- 回放：进入模式时取按日时间轴（每日末帧）冻结；`#replay-range` 在“按日全览 / 日内细帧”两种粒度下分别覆盖 198 日与当日 20 帧，拖动或播放都逐帧切片后调用 `OPS.applyReplayIndex()`；卡片三分布由逐帧流计数按卡片 `subs/prods` 重算，SHALL NOT 伪造未记录事件。回放条 SHALL 显示当前窗口所属交易日序号/日期/迭代区间与粒度。
- 历史归档未就绪时（如无行情源的演示图），回退为最近 `frames/events/calls` 环形缓冲切片，并对齐最早可回放事件，避免前段出现无事件空白帧。
- 仿真：`OPS.setMode('simulate')` 确保图切到 `real/csv` 历史行情，沿用同一引擎与事件流；`#opt-mult` 只改推进间隔（150ms 基准，最小 20ms），不新写假链路。

### Requirement: 回测口径必须显式标注

- 右侧回测摘要 SHALL 有一行口径标记，明确区分“实时运行 · 未完成”与“完整回测 · 已完成”，并给出数据源、区间、已处理日/总日、已处理 Bar/总 Bar。
- 实时口径的收益/回撤 SHALL 标注 `(至今)`，其成交数 SHALL 取 `fill.report` 事件计数；绩效统一体不再暴露 `fills` 字段（该计数已更名 `valuation_updates`，统计净值更新事件，不等于成交）。真实成交笔数 SHALL 来自 `MatcherBody.stats()["fills"]` 或 `fill.report` 事件计数，并由 `tests/test_m5_visual.py::test_fill_semantics_guard` 断言两者一致、绩效统一体无 `fills`。
- 已完成口径 SHALL 标注交易日、帧/日与 digest 前 10 位，数据来自 `/api/backtest` 的 job summary（与 `artifacts/real_backtest.json` 同源）。
- 两个统一体的计数口径 SHALL 分离：`MatcherBody.fills` = 真实成交笔数（每产出一次 `fill.report` 自增 1）；`PerformanceBody.valuation_updates` = 净值更新次数（`metrics.update`/`position.snapshot`）。任何界面、接口字段与文档 SHALL NOT 把后者当作成交笔数。
- 实时策略参数 SHALL 由 `/api/telemetry` 的只读 `strategy`（DSL 参数摘要：策略名、快慢线、名义本金、标的数）提供，禁止前端硬编码。

### Requirement: 回放窗口与扩容代价

- 现状对照：遥测环形缓冲仍为 200 帧 / 400 事件；按 20 帧/交易日计算，仅覆盖最近约 10 个交易日（198 日的约 5%），不足以回放全程。实测单帧 JSON ≈ 159B、单事件（含 envelope）≈ 513B；把原始帧与事件线性扩到全程（约 3,960 帧、6,000 事件）单次轮询 ≈ 3.8MB（当前约 0.33MB，约 11 倍），并会带来 deepcopy/序列化抖动，因此 SHALL NOT 直接扩环形缓冲。
- 采用方案：服务端在 `System.pump()` 后按交易日归档精简遥测帧——每日一帧用于“按日全览”，日内逐帧保留 `iteration/deliveries/fn_ms/snapshot_bytes/backpressure/timer_fired/graph_version/ts` 与逐帧流计数（流名只在 payload 出现一次，帧内为数组）；不保留事件原文，也不复制引擎状态。实测 198 日 / 3,960 帧的 `/api/replay` 时间轴载荷 ≈ 78KB，单日细帧载荷 ≈ 23KB，均远低于线性扩容的 3.8MB。
- 前端 `#replay-bar` 提供“按日全览（198 日）/ 日内细帧（当日 20 帧）”切换，拖动与播放仍走 `OPS.applyReplayIndex()`、`window.applyTelemetry()` 与唯一 `frame()` RAF；回放条显式显示当前窗口的交易日序号/日期/迭代区间与粒度，便于判断所处区间。
- `/api/replay` 与 `/api/telemetry` 共用同一采集与 digest 输出，无第二套事件源；无可归档行情源时回退到环形缓冲。

### Requirement: 组件复用与前端收敛基线

- 顶部动画单元由 `OPS.OPS_VIEWS` 配置表驱动；每卡三分布由 `CARD_VIZ = [{key,label,draw}]` 统一组件驱动，`app.js` 只遍历配置生成画布。新增一种分布应主要增加配置与一个绘制策略，不复制卡片模板。
- 设计视图的点击式编排 SHALL 复用同一份 DSL：`renderDesign()` 只从 DSL 生成树，`addDzBody/addDzLink/delDzBody` 只改 DSL，再走同一个 `applyDesign()` 编译入口；禁止另写第二套图编辑器或独立渲染器。
- 前端文件数量基线：固定 4 个（`ui/index.html`、`ui/app.js`、`ui/ops.js`、`ui/style.css`），SHALL NOT 新增前端文件。
- 前端总行数基线：当前 7300 行，上限 7300 行。本轮增量用于点击式编排、口径标注与“按日下采样 + 日内细帧”回放（含归档帧解析与区间标注），均复用现有组件、单一编译入口与唯一 RAF；后续新增视图应主要加配置，若需特化必须在 tasks.md 写明理由。

### 禁止事项

1. 禁止为 `replay/simulate/present/debug/design` 各写一套页面或渲染函数。
2. 禁止在 `app.js`/其他脚本再起第二套持续 RAF 或独立轮询通道。
3. 禁止把动画统计写回引擎状态或修改 `engine/` 的不变判据。
4. 禁止在模式切换时重建组件树；只改 body class、可见性与数据切片。

