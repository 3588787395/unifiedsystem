# 规格审核结论：**不通过**

审核对象：`.trae/specs/close-audit-gaps-v3-6/`（`spec.md` 7215 B / 72 行，`tasks.md` 5772 B / 68 行，`checklist.md` 4343 B / 71 行）
唯一判据：四份设计文档（v3.0 `docs/deepseek_txt_20261123_361760.txt`、v4.0 `..._100f4f.txt`、v5.0 `..._8c4c78.txt`、v6.0 `..._2962bd.txt`）
对照材料：`审核报告_unifiedsystem_v3-v6.md`（54600 B / SHA256 `7A05342A…C9417C1D`）
审核方式：只读。本轮**未修改仓库任何文件**；全部结论由源码行号与只读探针支撑。

---

## 一、结论

**不通过。** 规格把审核报告的 22 项修复优先级**标题级**全覆盖了（P0-1～P0-6、P1-7～15、P2-16～22 一条不缺，`spec.md:7-14`），方向对、编号可追溯，`independent-audit.md` 存档与我的原件**逐字节一致**（已核哈希），"1503 测试"基线也**核对无误**（`tests/*.py` 中 `def test_` 实测 1503）。

但按当前文本实施，Task 22 复审**必然仍不通过**，原因是四类硬伤：

1. **三个约束互相矛盾，形成不可满足三元组**：P0-2 要求"消灭第二数据通道" + `checklist.md:45` 要求 `engine/` 与 `ui/app.js` 零改动 + `spec.md:60`/`checklist.md:44` 要求 telemetry JSON 键结构不变。这三件事**在文档语义下不能同时成立**（推导见 §2.3–§2.4，证据 `run.py:1832-1870`、`engine/bus.py:148-154`、`config/generate.py:22`）。规格没有裁决，只写了"System 每泵周期投系统指标事件"，等于把第二通道从 `telemetry()` 搬进泵循环。
2. **豁免开错了地方**：唯一被明文允许的引擎改动给了 **M5**（`spec.md:25`、`tasks.md:2.3`），而 M5 **根本不需要改引擎**（`engine/core.py:279-294` + `engine/body.py:39` 已证明空 `parts` 即零节点）；真正需要引擎出一行的地方（指标事件）却被 `checklist.md:45` 的"engine/ 零改动"堵死。
3. **两处文档级缺口未进入任务**：doc C §9 九个平台统一体**七个没有落点**（Registry/Tester/Generator/Gate/Audit/DefinitionBrowser/AiGateway），而 `spec.md:15`/`checklist.md:69-70` 却承诺"已知 ❌/🎭 清零"——自相矛盾；doc D H24 要求"界面本身是统一体（含测试/生成/审查/发布/审计视图）"同样落空。
4. **界面并没有变成统一体的消费端**：Task 5 只要求"/api/designer* 改事件适配"（`tasks.md:37`），没有任何一条要求 `ui/ops.js` 放弃浏览器自有模型（`ui/ops.js:2484-2512` 的 `DS` 容器、`ui/ops.js:2647` 的 `dsCommitText` 文本源），而 doc A §9.1/§9.7/§10 与 D H24/H25 的主题正是这件事。按现规格做完，`designer` 体会存在、`/api/graph` 能看到它，但画布仍是"浏览器里的模型 + 后端多了一个没人喂事件的空壳体"——这是**换位置的表表面实现**，不是消除。

另有 24 条必改项（§4），其中 9 条属"验收可被廉价造假"（§6）：截图判据、`definitions/ 存在且被读写`、路径限定 grep、`清零或逐项说明` 的"或"字逃生门等。

结论：**打回修改**。修完 §10 的 G1–G7 门槛后方可放行开工。

---

## 二、四个待裁决定：逐条裁决

### 2.1 决定 (a) 顺序重排 `P0-4→P0-3→P0-5→P0-6→P0-1→P0-2` —— **有条件放行**

**放行。** 依赖链成立且理由充分：Task 2 的 M9 过滤要等七目标生成（Task 3 依赖 Task 2，`tasks.md:63`）；Task 4 的"生成一致性门禁"要等 Task 3（`tasks.md:64`）；Task 5 的 fn/骨架要等 Task 1（`tasks.md:65`）。把 P0-6 排在 P0-1 之前也合理——定义库/门禁是数据前提，平台体是执行前提。

**条件（必须写进 tasks.md，否则按现顺序会返工，见 MF-19）：** 顺序重排后，Task 4 若仍以"HTTP 层直接实现门禁/状态机/审计"，则 Task 5 之后 `run.py` 里会同时存在"HTTP 直调的门禁"和"GateBody/AuditBody"两套，直接违反 doc C §4.1「唯一入口」与 §7.4「禁止旁路 API」。**Task 4 必须一开始就以 GateBody/AuditBody/RegistryBody 为实现载体**（doc C §9:340/344/345 已给出角色）。这样"先 P0-6 后 P0-1"才不产生双实现。

同时，(a) 的顺序**加剧**了 §2.3 的矛盾：P0-2 排在最后，意味着 telemetry 的通道问题被推到所有平台体都建完之后才能修，届时 `bodies/monitor.py` 与 System 泵循环已经互相依赖，改动面翻倍。建议把"指标事件归属"的裁决提前到 Task 1 之前定（本报告 §2.3 已给出裁决文本）。

### 2.2 决定 (b-1) 骨架用构造后 `setattr`、不改 `engine/body.py` —— **放行**（附三条约束）

**技术上成立，且是本仓既有惯例**：`engine/body.py` 是普通 `@dataclass`（无 `slots=True`、非 frozen），运行时挂属性可行；`config/graph.py:157-158` 已经在用同样手法挂 `dsl_type`/`dsl_role`，`config/graph.py:225` 挂 `body.modules`，`config/graph.py:238-242` 甚至用 `setattr` 把 `timer_registrations` 换成 lambda。所以"零改 `engine/`"不是新发明，是延续。

**文档依据也支持不改引擎**：doc B §2.2:117「引擎代码行数为常数」+ §2.2:100-116「引擎只看 id/字节级 state slot/订阅表/产出/定时注册/fn，不看 role 语义、不看模块开关语义」。六项骨架里的 `role/version/contract/modules` 属于**声明性字段**，引擎本就不该读，因此不需要进 `engine/body.py`。

**三条必须补的约束（对应 MF-20）：**

1. **单一漏斗 + 幂等默认填充**。注入点只能是 `_CompileContext.build()`（`config/graph.py:2450-2472`，101 个工厂 100% 经此），并在其后调用 `ensure_skeleton(body)`：`role` 缺省取 `body.dsl_role`、`version` 缺省 `"1"`、`contract` 缺省 `{"signature":{},"lifecycle":{},"fnRef":None}`、`modules` 缺省 `{k:True for k in MODULE_KEYS}`。没有这个函数，`dataclasses.replace(body)`、`copy.deepcopy`、测试里直接 `Body(...)` 出来的体全会丢六项。
2. **禁止依赖 `asdict`/`replace` 传播骨架**。规格必须写明"骨架字段是实例属性，不得通过 `dataclasses.asdict/replace` 传递"，并在 `tests/test_skeleton_fn.py` 加一条：`replace(body).version` 之类操作后**重新注入**，或断言不使用该路径。
3. **全量断言而非抽样**。`checklist.md:6` 只说"编译后每个 Body 实例 dir() 可见"——必须落成：对仓库内**每一份** DSL（`config/*.json`、`designs`、测试内联图、`expand=True` 展开图、复合体子体递归）逐个断言六项齐全。否则"每个"会被理解成"测了一个图"。

### 2.3 决定 (b-2) 系统指标事件由 `run.py` 的 `System`（组合根）投递 —— **驳回**

**这是本轮最重要的一条。结论：必须改回"引擎在其自身职责内发布 MetricEvent"，并由观测体聚合；System 只做装配，不得读引擎私有状态后转手投递。**

文档依据（全部为原文行号）：

- doc A §7.1:249：「**看板不直接读引擎内部，不另建数据通道**。它和其他统一体一样订阅事件。」
- doc A §9.1:294：「**系统只有引擎和统一体**。」§9.7:300：「**没有第二套数据通道**；没有第二套调度；没有外挂界面层。」§10:310 同义。
- doc A §7.1:245：`DashboardBody.subscribe: MetricEvent, …` —— **MetricEvent 是文档预设的流**，文档默认它有生产者。
- doc B §2.3:121-127：引擎侧恒定项含「**事件投递 / 背压传导** / 字节级树形快照存取 / 图版本切换 / 唯一定时器触发」。backpressure、watermark、iteration、digest、timer 堆规模**全部是这五项职责自己的计量**，由引擎发布不算越界、不算"看视图"。
- doc B §2.2:115 只禁止引擎"看模块开关的语义"——引擎无条件按节拍发布、有没有订阅者是**订阅表数据**决定的，不是 `if observe_on:` 分支，符合"无分支"。

代码证据（System 现在到底在读什么）：

```
run.py:1832  "iteration": self.engine.iteration
run.py:1833  "graph_version": self.engine.graph_version
run.py:1836  "backpressure": self.bus.backpressure_total()
run.py:1837  "watermarks": self.bus.watermarks()
run.py:1838  "store_bytes": self.store.total_bytes()
run.py:1839  "digest": self.store.digest()
run.py:1799  timers = self.timer.snapshot_now()
run.py:1868  bus.stream(name).stats()["pushed"] for name in bus.streams()
run.py:1337/1347/1349/1354  _monitor_metrics 再读 watermarks/body_table/timer/store
run.py:1361/1884/1898  直接读业务体 state（data.market_source / metrics.performance）
run.py:1807-1822  hasattr(body,"entity_summary"/"pool_summary"/"audit_records") 鸭子类型直读
```

`watermarks()`（`engine/bus.py:148-150`）返回**每条流的 pushed/backpressure/dropped/depth**，其中 `pushed`/`backpressure`/`dropped` 是**入队时**累加的计数（`engine/bus.py:51-65`、`152-154`）。订阅者只能看到**被投递**的事件，"被丢弃"的事件永远不会到达任何体——**任何体都不可能从事件推出 dropped/backpressure 的真实值**。同理 `store.digest()` 覆盖所有体的落盘字节、`timer.snapshot_now()` 覆盖全堆，体都只能看见自己那份。

所以规格 `tasks.md:41`「System 每泵周期投系统指标事件（engine/ 零改动）」的实际实现只有两种：

- 把 `run.py:1832-1868` 的**同一批直读**搬进泵循环，再 `bus.push` 出去 → 数据通道的**位置**变了、**性质**没变：仍是"非体组件读引擎私有状态、再喂给界面"。`checklist.md:42` 的路径扫描（"telemetry 路径源码无直读"）会**完美通过**，因为那些行已经不在 `telemetry()` 里了。这就是我上一轮给 🎭 判定用的同一手法，规格把它制度化了。
- 或者真让体算 → `watermarks/backpressure/digest/store_bytes/timer_entries` 五个字段必然失真 → 又违反 `spec.md:60`/`checklist.md:44` 的 JSON 冻结。

而且这条路还有个规格未提的硬钉子：`bus.push` 只校验"流是否注册"（`engine/bus.py:128-130` → `stream()` → 未注册抛 `KeyError`），**不做 kind/schema 校验**（对比体产出走 `_route_output`，`engine/core.py:268-277` 有严格校验）。System 注入的事件因此是**免检通道**：把一个 `MetricEvent` 塞进 `schema:{"BarEvent"}` 的流，引擎照单全收、照常投递给订阅体——这正是"第二通道"最有害的形态（它绕过了唯一一处契约校验）。

**裁决与修法（二选一，必须写死，不许"注意 bus 的 kind 校验机制"这种提示语了事）：**

- **推荐（R1）**：允许 `engine/core.py` **唯一一处**最小改动：在既有的快照/交付节拍后，向**已在 DSL 声明**的指标流发布一条 `MetricEvent`（`{"iteration","graph_version","now","backpressure","watermarks","store_bytes","digest","timer_entries","stream_pushed"}`），**无任何模块语义分支**，订阅表为空时不发（数据驱动）；观测体（`bodies/monitor.py`）订阅聚合成自己的 state；`/api/telemetry` 只读该体。改动量 ≤15 行，证据里记 `git diff engine/` 全文。准据：doc A §7.1:245/249、doc B §2.3:121-127。
- **备选（R2）**：明确"指标不进入总线"，则必须在 spec 里承认**这不是文档要求的形态**，并把 Task 22 对应条款的判据从"无第二通道 ✅"降级为"⚠️ 以组合根计量，文档 A §9.7 未满足"，同时解除 `spec.md:60` 的 JSON 冻结（允许 `app.js` 对上述五字段容错）。

无论选哪条：`checklist.md:42` 的扫描必须**从 telemetry 路径扩到全仓**，且明确列出必须被清除的六组直读点（`1832-1870`、`1799`、`1807-1822`、`1334-1356`、`1358-1383`、`1884/1898`）。范围之外的装配用途（`body_table` 遍历挂载、快照持久化 `1251/1285/1301`）允许保留，但 spec 必须写出这条边界，否则实施者要么改不干净、要么改坏挂载。

### 2.4 决定 (c) 冻结 `ui/app.js` 的 `/api/telemetry` JSON 兼容为硬约束 —— **有条件放行，但当前文本下与 (b-2)/"零改动"互斥**

冻结本身可以接受（`ui/app.js` 确有消费：`watermarks` 2 处、`backpressure` 8 处、`digest` 3 处、`store_bytes` 2 处、`timer_entries` 1 处、`entity_stores`/`pools`/`monitor` 各 1-2 处）。但**"键结构一致"这条验收与任何指标通道方案相撞**：

```
engine/bus.py:148-150  watermarks() → [queue.stats() for queue in self._queues.values()]
engine/bus.py:124-126  streams()   → list(self._queues)
run.py:1837            "watermarks": self.bus.watermarks()
run.py:1867-1870       "events": {name: ... for name in self.bus.streams()}
```

**只要指标是新开的一条流，`telemetry.watermarks` 就多一项、`telemetry.backtest.events` 就多一个键** → 键结构变了 → `checklist.md:44` 的 golden 对比直接失败。实施者的"自然反应"就是在 `telemetry()` 里过滤掉这条流——于是**键集合的裁剪逻辑又回到了 System 里**，且扫 grep 也查不出来（它只是过滤，不是直读）。规格必须显式裁定这一点。

**修法：**把验收从"键结构完全一致"改为：
1. `app.js` 现有**消费到的**键（上列 9 组）全部保留、类型不变、语义不变；
2. **允许** telemetry 增加内部键、允许对内部指标流做**显式白名单排除**（需在 spec 写明排除哪个流名、为什么），golden 对比改为"既有键子集一致 + 新增键清单"；
3. 明确禁止的只有一件事：为了凑 JSON 而在 System/端点上直读引擎私有状态（§2.3 已裁决）。

若坚持"键结构逐字一致"，则**必须**选择 §2.3 的 R2 并把 Task 22 对应判据降级——不能既冻结又不许改动又不许过滤。

### 2.5 决定 (d) M5 `snapshot=off` 例外条款"必要时最小引擎改动" —— **删除**

**这条豁免不仅不必要，而且与文档直接冲突。**

代码证据（零改动即可达成）：

```
engine/core.py:279-294  _snapshot():
    if self.iteration % self.snapshot_every != 0: return 0
    for body in self.body_table.values():
        parts = body.snapshot_parts(body.state)
        for part_id, data in parts.items():   # ← 空 dict 一个都不写
            self.store.put(part_id, data); total += len(data)
engine/body.py:39   def snapshot_parts(self, state) -> dict: return {self.id: self.serialize(state)}
```

把实例属性 `snapshot_parts` 置为 `lambda state: {}`（与 `config/graph.py:238-242` 关 timers 的写法同构），`_snapshot` 自然**不写 store、不产生快照树节点、不记 trace**，`store.ids()` 里没有它 —— 满足 doc B §3.1:144「不参与快照；不占快照树节点；不可回放该节点」与 §3.2:157「运行时该模块没有…快照位」、:158「引擎侧没有对应条目」。

反过来，**在引擎里加 `if snapshot_off: continue` 才是违规**：doc B §2.2:110-115 明写「引擎不看：…模块开关的语义」，§3.2:160-161「零成本不是'代码里 if 判断'，而是'编译期不生成'」「引擎'无分支'原则」。`checklist.md:45` 又要求 `engine/` 零改动——所以 `spec.md:25` 那句"如 M5 快照跳过"的括注，是**唯一允许的例外开在了唯一不需要它的地方**。

**修法：**
1. 删除 `spec.md:25` 的 M5 括注与 `tasks.md:2.3` 的"必要时最小跳过"，把 `tasks.md:2.3` 改为："编译期置空 `snapshot_parts`；`_snapshot` 对空 parts 天然零写入（`engine/core.py:285-291` 已验证）；`run.py:1218` persist 按体过滤；`generate.py` 的 execution-plan 快照 slot 列表按开关剔除；`engine/` `git diff` 为空。"
2. 附加一条规格未cover的副作用：`run.py:1301-1304` 恢复时只回填 store 里有的分片，`snapshot=off` 的体会**静默停留在初始 state**。必须要求 linter 或恢复路径给出明确提示（"该体不参与快照，恢复后状态为初值"），否则回放/恢复的正确性会被误判。
3. 把"最小引擎改动"的门改到 §2.3 的指标事件上，并注明是**唯一一处**、附行数差与文档依据。

---

## 三、阻断项（不修完不许开工）

### B1｜P0-2 的三元约束不可满足（诚实 × JSON 冻结 × engine/零改动）
详见 §2.3/§2.4。规格必须新增一节"指标通道裁决"，把 R1 或 R2 写死，并同步改 `tasks.md:41`、`checklist.md:42-45`、`spec.md:25/60`。**这是唯一的架构级阻断**，其余多为覆盖与验收问题。

### B2｜界面没有变成统一体的消费端（doc A §9.1/§9.7/§10、D H24/H25）
`tasks.md:37` 只要求 HTTP 层把请求转成 `UserInputEvent`，**没有一条**要求浏览器放弃自有模型。现状证据：

```
ui/ops.js:2484-2513   const DS = { view:{zoom,panX,panY,grid,snap}, sel, issues, undo, redo, ... }  ← 界面状态自持
ui/ops.js:2647         dsCommitText  ×8 处（文本区是模型真相来源）
全仓 0 命中           UserInputEvent / MetricEvent / RenderSnapshotEvent / /api/events
```

做完 Task 5 后若 ops.js 不改：`/api/graph` 有 `designer` 体 ✅、删 `ui/` 能跑 ✅ —— 两个验收都过，而画布仍是"浏览器模型 + 后端空壳体"，doc A §10:312「界面渲染是它产出的物化事件」依旧不成立。**必须补 5.5**（见 MF-3）。

### B3｜doc C §9 九个平台统一体缺七个，而验收承诺"清零"
doc C §9:340-348 列 9 个：`RegistryBody / ValidatorBody / TesterBody / GeneratorBody / GateBody / AuditBody / ProblemViewBody / DefinitionBrowserBody / AiGatewayBody`。规格落点只有 2 个（`validator`、`problem_view`，`tasks.md:35`）；Task 4 的四门禁/状态机/审计、Task 10 的测试器、Task 3 的生成器、Task 12 的网关**全部以普通模块/HTTP 路由实现**，`RegistryBody/TesterBody/GeneratorBody/GateBody/AuditBody/DefinitionBrowserBody` **零落点**（全仓代码也 0 命中，与我的负证据一致）。而 doc C A20:374 与 D H24:313 都要求"平台自身即统一体"。**Task 22 的"已知 ❌ 清零"因此不可达。**

### B4｜M7/M8/M9 被合成一条（概念偷换）
`tasks.md:16`「M7/M8/M9 observe/view/ui=off：观测注册与生成产物按目标过滤体」——把 M9（编译期剔除）的效果套在 M7（不产出指标）、M8（不产出渲染快照）上。文档语义互不相同：doc B §3.1:146-148。合成一条的结果是**测试只会断言"产物里没有该体"**，M7/M8 的运行时效果仍然零覆盖（等于把 3 个 ⚠️ 洗成 1 个 ✅）。

### B5｜M11 `control=off` 没有前提（控制通道不存在）
`tasks.md:17`「控制注册跳过」——但全仓 **`ControlEvent` 0 命中**，`/api/control`（`run.py:2105-2138`）是直接改 `System` 字段（`paused`/`interval`/`window`…），不是事件。没有"控制注册"这个对象，"跳过"就是空操作。规格必须先造 `ControlEvent`（DSL 声明 + 契约校验 + HTTP→事件路由），再谈 `control=off`。

---

## 四、必改项（file + 条目 + 具体修法）

> 编号 MF-x；每条给"位置 / 问题 / 证据 / 修法"。B1–B5 的落地条目在 MF-1～MF-6。

### MF-1｜指标事件归属（对应 B1）——**必改，阻断**
- **位置**：`spec.md:25`「系统指标事件由 System 组合根投递」、`spec.md:60`、`tasks.md:41`、`checklist.md:42-45`。
- **问题**：把第二通道从 `telemetry()` 平移到泵循环；`bus.push` 无 kind/schema 校验（`engine/bus.py:128-130`），注入即成免检通道。
- **修法**：按 §2.3 二选一写死。若选 R1：在 `tasks.md` 新增 6.2 的子条——"`engine/core.py` 在既有节拍后向 DSL 已声明的指标流发布 `MetricEvent`（字段表逐一列出），订阅表为空则不发；`git diff engine/` 全文入证据；`/api/telemetry` 只读观测体 state"；`checklist.md:45` 改为"`engine/` 仅此一处 ≤15 行改动，`ui/app.js` 零改动"。

### MF-2｜删除 M5 引擎例外（对应 §2.5）——**必改，阻断**
- **位置**：`spec.md:25` 括注、`tasks.md:2.3`、`checklist.md:16`。
- **修法**：见 §2.5 三条；`checklist.md:16` 补"`snapshot=off` 的体在 `store.ids()` 中不存在、恢复时明确提示状态不参与快照"。

### MF-3｜补 Task 5.5：UI 降级为纯渲染端（对应 B2）——**必改，阻断**
- **位置**：`tasks.md:34-38`。
- **修法**：新增 5.5 与验收：
  - `ui/ops.js` 的一切编辑动作改为 `POST /api/designer/event`（`UserInputEvent` 信封：`{kind, target, payload, seq}`），本地只保留**纯视图**（缩放/框选/临时拖影），模型与撤销栈移入 designer 体 state（doc A §3.1:98-100 明确 state = model+view+history）；
  - 画布/检查器/问题面板**只由** `GET /api/designer/render` 返回的 `RenderSnapshotEvent` 重建；
  - 验收（可机器验证）：① `curl -XPOST /api/designer/event` 注入"新增体"事件后，`/api/designer/render` 中出现该体；② `grep -n "dsCommitText(" ui/ops.js` 为 0（或仅剩"把渲染快照序列化成文本预览"一处）；③ 刷新页面后模型仍在（来自后端 state，不是 localStorage）；④ 删除 `ui/` 后 `python -c "import run"` 与 `/api/graph` 正常。
  - 注意：`localStorage` 不得作为模型真相来源（与 MF-9 的草稿持久化冲突时，草稿只能是 designer 体 state 的落盘副本）。

### MF-4｜doc C §9 九体落点（对应 B3）——**必改，阻断**
- **位置**：`spec.md:11/15`、`tasks.md:5/28-38`、`checklist.md:69-70`。
- **修法**：新增 §"平台组件统一体化"要求，逐体给出契约（照 doc C §6.3:244-249、§5.3:211-216、§9:340-348 抄角色/订阅/产出）：
  | 平台组件 | 体 | 落点任务 | 关键契约 |
  |---|---|---|---|
  | 注册表 | `RegistryBody` | Task 4 | `subscribe: DefinitionChangedEvent` / `produce: IndexUpdatedEvent, DependencyGraphEvent, StatusEvent` |
  | 发布门禁 | `GateBody` | Task 4 | `subscribe: GateRequestEvent` / `produce: GateResultEvent`（四门禁结果） |
  | 审计 | `AuditBody` | Task 4/11 | 订阅全部变更事件，`produce: AuditRecordEvent`（`audit.jsonl` 由它落盘） |
  | 测试器 | `TesterBody` | Task 10 | doc C §5.3 原文契约 |
  | 生成器 | `GeneratorBody` | Task 3 | doc C §6.3 原文契约（`ArtifactEvent` 含哈希） |
  | 定义浏览器 | `DefinitionBrowserBody` | Task 11 | 视图角色，订阅注册表事件 |
  | AI 网关 | `AiGatewayBody` | Task 12 | 控制角色，白名单 11 工具 |

  若不愿在本次范围做全部七个（可接受，但要诚实）：**必须**删掉 `spec.md:15`/`checklist.md:69-70` 的"清零"，改成"分级：文档条款级 ✅/⚠️ + 平台组件级计数（本次 2/9 → 目标 N/9）"，并把我报告的 C-25/C-35 明确标注为"本次不修，留待下一 spec"。**不允许**一边列九个缺七个、一边写清零。

### MF-5｜M7/M8/M9 拆开（对应 B4）——**必改**
- **位置**：`tasks.md:16`、`checklist.md:17`。
- **修法**：三条独立断言：
  - M7 `observe=off`：该体**不产出任何 MetricEvent**（探针：指标流中该体计数为 0；doc B §3.3:173「observe 开 → 必须 produce 开（指标是事件）」同时要求 observe=on 时确有指标事件——正反两面都要测）；
  - M8 `view=off`：该体**不产出 RenderSnapshotEvent**，UI 端无该体渲染项；
  - M9 `ui=off`：该体**从 ui-package 产物中剔除**，仅出现在 headless-script（`config/generate.py:22` 目标过滤）。
  合成一条视为未完成（M7/M8 会重新变成 🎭）。

### MF-6｜M11 先建控制事件（对应 B5）——**必改**
- **位置**：`tasks.md:17`。
- **修法**：拆成 2.6a"新增 `ControlEvent`（`{target, action: enable|disable|hot_update, payload, expectedVersion}`），DSL 中声明为事件类型 + 流契约，`/api/control` 改为向控制流投事件（不再直改 `System` 字段）"；2.6b"`control=off` 的体既收不到 ControlEvent、也不被禁用/热更新（探针：投事件后该体 state/订阅不变）"。准据 doc B §3.1:150、§3.3:174「control 开 → 必须 subscribe 开（Control 是事件）」。

### MF-7｜设计器自动保存必须走 TimerEvent（doc A §9.12）——**必改**
- **位置**：`tasks.md:46`（Task 9 迁移向导）、`tasks.md:50`（Task 13 草稿持久化）。
- **问题**：doc A §3.1:108-110 明确规定 `timers: (designer, autosave, 30s, end_time)`、`(designer, autovalidate, 2s, end_time)`；§9.12:306「唯一定时器：设计器自动保存也走同一 TimerEvent；不新建定时机制」。规格只有"草稿持久化（自动保存+崩溃恢复）"，**没有 TimerEvent、没有 30s/2s、没有唯一堆**——我报告 P1-13 里我写的"或 localStorage"是软化的表述，规格沿用了软化，而文档是硬要求（我认这部分责任，见 §8）。
- **修法**：Task 5.1 的 designer 体契约写死两条 timer；Task 13 验收改为"断开后 ≤30s 自动落草稿，落盘由 TimerEvent 触发（证据：`/api/telemetry.timer_log` 中出现 `designer.autosave` 条目，且 `timer` 堆唯一）"；`localStorage` 仅可作**额外**保险，不得替代。

### MF-8｜doc B §4 十四个开关组合无任何验收——**必改**
- **位置**：`tasks.md:20`（2.9 只测 11 个单键）。
- **修法**：新增 2.10：把 doc B §4:178-193 的 14 个组合写成参数化测试（纯计算 M1M2 / 纯源 M2M3 / 纯池 M1M2M3M5M6 / 复合 / 物化 M1M2M5 / 看板 M1M2M8M9 / 日志 +M10 / 动态图 / 设计器 10 键 / 校验器 M1M2M7M8 / 编译器 M1M2M7 / 三种无 UI 脚本），每条：编译通过 + 跑 1 帧 + 生成 execution-plan + 断言模块效果与文档表一致。spec 还需明确"组合表中未列出的键按关闭处理"（否则 14 组无法定义）。

### MF-9｜V4 §5.4 两种目标互操作（快照互通/事件互通）无任务——**必改**
- **位置**：`tasks.md:21-27`（Task 3 只验"7 目标可生成"）。
- **问题**：doc B §5.4:241「快照互通：UI 包产出的快照可被无 UI 脚本恢复；反之亦然」、:242「事件互通：无 UI 脚本产出的事件可被 UI 包的看板统一体订阅」。这两条是"同源/同引擎/同事件"的**可执行判据**，也是我报告 B-27/C-35/A15 的落点，规格完全没提。
- **修法**：新增 3.7：① 用 ui-package 生成的快照目录喂给 headless-script 恢复，断言 digest 一致（反向再做一次）；② headless 产出的流事件被 ui-package 看板体消费（同一流契约、同一 kind），断言看板 state 有对应计数。

### MF-10｜定义库字段与目录树不全（doc C §2.1/§2.3）——**必改**
- **位置**：`tasks.md:29`（只有 `definition.json + CHANGELOG`）、`checklist.md:29`（"存在且被读写"）。
- **问题**：doc C §2.1:43-90 定义含 `schemaVersion / contract{signature,lifecycle,fnRef} / state{schema,version,migration} / params / tags / docs / tests{contract,snapshot,property,integration} / targets / generators`；§2.3:101-109 目录含 `body.definition.yaml / state.schema.yaml / tests/ / docs/ / migrations/ / CHANGELOG.md`。规格只列 2 项，`tests/`、`migrations/`、`docs/`、`state.schema` 全缺，而 A4（测试与定义同版本）、A11（迁移脚本）都依赖它们。
- **修法**：Task 4.1 逐字段+逐子目录列出；若用 JSON 替代 YAML（stdlib 无 YAML，合理），必须在 spec 写"偏离声明 + 理由 + 映射表"（`body.definition.yaml → definition.json` 等），不得默认读者从文档看是 YAML、实现是 JSON。

### MF-11｜doc C §7.4 三条防错机制缺失——**必改**
- **位置**：`spec.md:10`、`tasks.md:28-33`。
- **问题**：doc C §7.4:317-321 要求"定义变更必须走 PR/评审"、"语义化版本：**破坏性变更必须升主版本 + 迁移**"、"迁移脚本受控：**必须可回放、可测试**"、"**禁止旁路 API**：无入口可绕过管线"。规格四门禁里没有 semver/破坏性检测，Task 9 的迁移向导没有回放测试按钮，全篇没有"禁止旁路"的断言。
- **修法**：Task 4.2 增"semver 校验 + 破坏性变更检测（流契约/state schema/定时变更 → 强制主版本 + 存在迁移脚本，否则门禁阻断）"；Task 9 增"迁移向导三栏（旧 schema → 迁移脚本 → 新 schema）+ 回放测试按钮（用快照重放验证迁移幂等）"；新增一条"禁止旁路"断言：仓库内除 `DefinitionStore` 外无第二处写 `definitions/`（源码扫描）+ 每个 UI 动作都有对应 API（对照 doc C §4.1 七个函数）+ 无 CLI-only 入口（D H2:291）。

### MF-12｜状态机转换未按"进入条件"设门禁（doc C §8）——**必改**
- **位置**：`tasks.md:31`、`checklist.md:32`。
- **问题**：doc C §8:325-334 每个状态都有**进入条件**（Draft→Validated 需 schema+linter；→Generated 需生成一致性；→Tested 需测试全过；→Published 需门禁+回滚点+审计）与"状态转换只能经 API；每次转换写审计"。规格只要求"六态 + 每次转换写 audit"，**没有任何一条要求拒绝非法跳转**。
- **修法**：`checklist.md:32` 改为"六态齐全 + 4 个进入条件逐一被门禁校验 + 非法跳转（Draft→Published、Validated→Tested）被拒且审计留痕"；`Archived` 补软删除与可恢复（doc C §4.1:156）。

### MF-13｜测试面板"7 层"与 doc C §5.1"8 层"不一致 + 结果回写缺失——**必改**
- **位置**：`tasks.md:47`、`checklist.md:52`。
- **问题**：doc C §5.1:192-201 是 **8 层**（契约/快照/属性/模块/集成/回放/生成一致性/删除检验）；§5.2:206「**测试结果写回注册表，作为发布门禁**」；§5.3:211-216 要求测试器是 `TesterBody`。规格写 7 层（把删除检验挪到 P2-21 可接受，但未说明并集 = 8），且**没有任何"结果写回注册表"的要求** → A4 仍然 ⚠️。
- **修法**：Task 10 明确列出 8 层来源与并集关系（含 Task 20 的删除检验）；要求 `results.json` 写回注册表（`RegistryBody`）并作为发布门禁输入；测试器以 `TesterBody` 实现（并入 MF-4 表）。

### MF-14｜人机入口缺口：fn/version/contract 无表单入口（doc D H3/H2）——**必改**
- **位置**：`tasks.md:5-10`（Task 1 只做数据层）、`tasks.md:45`（Task 8 只加模块页）。
- **问题**：doc D H3:292「所有配置只在检查器/表单完成，**无需手写配置文件**」、H2:291「所有 Definition API 操作都有界面入口；**无 CLI-only 操作**」。Task 1 让 `fn.ref/fn.expr/version/contract` 进入 DSL 层，但**没有任何任务让它们在检查器里可编辑**：现状 `ui/index.html:378` 注释「函数＝只读提示」、`ui/ops.js:5245-5288` 的 identity 页 `type` 只读。做完 Task 1，用户仍只能手写 JSON 才能给体装 fn —— 这正是我报告 🎭#15「fn 不可编辑」的延续。
- **修法**：Task 8 扩为"检查器 +3 页"：① 身份页（id 只读 / role / version / contract.signature / contract.lifecycle）可编辑；② 函数页（`fn.ref` 下拉取 fixtures 目录、`fn.expr` 表达式输入 + 语法即时校验 + 试跑按钮）；③ 模块页（原 Task 8）。提交全部走 `PATCH /api/definitions/{id}`（optimistic lock）。验收：**不打开 DSL 文本框**也能新建一个 `fn.ref` 体并跑通（录屏/自动化脚本 + DOM 断言）。

### MF-15｜七目标只验"能生成+确定性"，内容可为空壳——**必改**
- **位置**：`tasks.md:22`、`checklist.md:22`。
- **问题**：按现有验收，`docs` 目标只吐一行标题、`test-stub` 只吐一个空类、`library` 只吐一个 `pass` 模块，都能通过"可生成 + 两次同哈希"。doc C §6.2:236-240 对每个目标规定了内容。
- **修法**：逐目标内容断言（写成测试）：
  - `sdk-skeleton`：含六项骨架类/结构体、`fn` 存根、模块声明、`state` 类型；
  - `library`：可 `import`，含 `__all__`，体函数可调用；
  - `ui-package`：含 `index.html` + JS 入口 + `RenderSnapshotEvent` 契约说明；
  - `execution-plan`：**四段齐全**——扁平体表 / 订阅表 / 定时注册 / 快照 slot（doc C §6.2:238）；
  - `test-stub`：含契约测试骨架（可被 `unittest` 发现并 skip）；
  - `docs`：含定义文档 + schema 文档两节；
  - `headless-script`：**空目录运行** + 内联断言（`load_config` / `restore_snapshot_if_any` / `class Engine` / `TimerRegistry` / 事件字典字面量 / 流契约字面量）+ **反向断言**（`from run import System` 0 次、`_find_root` 0 次、无绝对路径、无 `os.getcwd` 依赖）——现状 `tests/test_generate.py:119-124` 断言的恰是相反的东西，必须在该任务里显式改写（见 MF-23）。

### MF-16｜产物头格式与 doc C §6.4 原文不符——**必改**
- **位置**：`spec.md:9`、`tasks.md:24`、`checklist.md:24`（"GENERATED BY … vX FROM …@version"）。
- **问题**：doc C §6.4:253-257 的四行是字面规定：
  ```
  // GENERATED - DO NOT EDIT
  // source: <definition-id>@<version>
  // generator: <name> vX
  // hash: <sha256>
  ```
  规格的"GENERATED BY … FROM …"**不是文档原文**（这是我上一轮报告 C-16 的引用误差被继承，见 §8）。
- **修法**：按四行逐字实现并在 `checklist.md:24` 写断言（`assertIn("// GENERATED - DO NOT EDIT", text)`、`assertRegex(text, r"// source: [\w.\-]+@\S+")`、`// generator: … v\d+`、`// hash: [0-9a-f]{64}`）。

### MF-17｜验收方式不可机器验证——**必改**
- **位置**：`checklist.md:29`（"存在且被读写"）、`:42`（路径扫描）、`:49-56/59-64`（几乎全靠"截图"）、`:65`（"审查清单"）。
- **问题**：截图不是判据；"存在且被读写"用空 JSON 即可满足；路径扫描可被搬位置绕过（§2.3 已证明）。
- **修法**：统一三档证据——① 测试断言（首选，必须能红→绿）；② HTTP 探针（curl 输出 + 断言字段）；③ DOM 断言（用无头浏览器或 JSON 化的 DOM 快照，不用像素截图）。截图只作附件。`checklist.md` 每条都要写"命令 + 期望输出片段"。

### MF-18｜Task 22 的"清零**或**逐项说明"是逃生门——**必改**
- **位置**：`checklist.md:69-70`、`spec.md:15`。
- **修法**：改为两级判据，取消"或"：
  1. **文档条款级**：四文档 141 条逐条给 ✅/⚠️/❌，每条 ⚠️/❌ 必须**引用文档原文行号**说明为何本次不做（不许写"后续"）；凡我报告中标 ❌ 且本 spec 未覆盖的，逐条列出并标注"已知欠账"，任务列表里必须有对应条目或明确移出范围。
  2. **平台组件级**：`RegistryBody/TesterBody/GeneratorBody/GateBody/AuditBody/DefinitionBrowserBody/AiGatewayBody/ValidatorBody/ProblemViewBody` 九体计数（本次目标值写死）。
  3. 新增"**不得新增 🎭**"硬门槛：复审若发现新造的"能跑但语义未兑现"实现，直接不通过并回退。

### MF-19｜Task 4 与 Task 5 边界重叠 / 双实现风险——**必改**
- **位置**：`spec.md:10-11`、`tasks.md:28-38`。
- **问题**：Task 4 把"发布/门禁/状态机/审计"落在 `config/designer.py`+HTTP；Task 5 之后这些又该是体。规格既没写"Task 4 即以体实现"，也没写"Task 5 负责把它们搬进体"，两头落空。
- **修法**：写死 Task 4 的载体 = `GateBody/AuditBody/RegistryBody`（见 MF-4 表），Task 5 只做 designer/input_source/validator/compiler/renderer/problem_view 六个交互体；`config/designer.py` 保留纯函数（`validate_design`/`compile_view`/`eval_expression`）供体调用，不再承载发布逻辑。

### MF-20｜骨架 setattr 缺"单一漏斗/默认填充/全量断言"——**必改**
- **位置**：`tasks.md:6`、`checklist.md:6-7`。
- **修法**：见 §2.2 三条约束；`checklist.md:7` 的"前后行数/内容对比"改为"`git diff --quiet HEAD -- engine/` 退出码 0（当前 `engine/` 对 HEAD 本就干净，可直接作为基线）"。

### MF-21｜`contract` 缺 `fnRef`；`version` 语义混淆——**必改**
- **位置**：`tasks.md:6`（`contract（signature+lifecycle）`）。
- **问题**：doc C §2.1:54 的 `contract` 含 `fnRef`；doc B §2.1:67 的 `version` 是"schema 版本"，doc C §2.1:47 的 `version` 是"定义语义化版本"——两者不同层。规格把二者混成一个 `version`（默认 `"1"`）。
- **修法**：`contract` 补 `fnRef`（与 `fn.ref` 同源）；`version` 说明"体级 schema 版本"，并新增 `definitionVersion`（定义库语义化版本）分开存放，避免 Task 1 与 Task 4 对同一键赋不同含义。

### MF-22｜前端自算哈希（现状与规格的隐性冲突）——**必改**
- **位置**：`tasks.md:52`（Task 15 生成面板"上次哈希比对"）。
- **问题**：`ui/ops.js:8409-8458` 现在自己算 `sha256[:16]`，与后端产物哈希不是一回事；规格只说"加比对"，没说哈希必须来自后端。
- **修法**：写死"生成面板展示的哈希只能取自 `/api/generate` 响应（后端计算、含 `// hash:` 行），前端禁止自算"；验收：篡改产物末字节后前端比对必须变红。

### MF-23｜`tests/test_generate.py` 的改写未写具体断言——**必改**
- **位置**：`tasks.md:27`、`spec.md:20`、`checklist.md:26`。
- **修法**：给出具体改法：`tests/test_generate.py:57` `assertEqual(2, len(TARGETS))` → `assertEqual(7, …)` 并按名集合断言；`:119-124` 把 `assertIn("from run import System", text)` 反转为 `assertNotIn(...)`，新增 `assertIn("// GENERATED - DO NOT EDIT", …)`；`:126-144` 的 standalone 测试改为 `TemporaryDirectory` + `cwd=tmp` + 不注入 `PYTHONPATH`，并把现有"在仓库内跑"的测试**重命名**为 `test_headless_script_runs_inside_repo`（诚实保留，不删）。

### MF-24｜存储路径定址与既有目录的关系——**必改**
- **位置**：`tasks.md:25`（`artifacts/<id>/<version>/<target>`）、`tasks.md:29`（`definitions/`）。
- **问题**：现网发布写在 `artifacts/designs/`（`config/designer.py:1898` `DEFAULT_DESIGN_DIR="artifacts/designs"`、`1958-1991`），新方案 `artifacts/<id>/<version>/` 会与 `artifacts/designs/` 同级甚至同名冲突；`definitions/` 与 `artifacts/` 的职责边界（源 vs 产物）也没写。doc C §3.3:139-147 要求七层存储分开（定义库/生成物库/快照库/测试库/迁移库/发布库/审计库）。
- **修法**：给出七层路径表 + 迁移说明（旧 `artifacts/designs/*.json` 如何迁入 `definitions/`，manifest 字段如何并入），并禁止两个写入者同时存在。

### MF-25｜回归基线：1503 已核对，但缺"不得新增 🎭"门槛——**必改（可并入 MF-18）**
- **位置**：`spec.md:26`、`checklist.md:71`。
- **说明**：`tests/*.py` 中 `def test_` 计数实测 **1503**，与规格声明的基线**一致**（这一条规格是对的，予以确认）。但"全绿"不等于"不新增表面实现"，需与 MF-18 的硬门槛合并。

---

## 五、覆盖矩阵（我报告 22 项 → 规格落点 → 判定）

| 报告项 | 规格落点 | 判定 | 说明 |
|---|---|---|---|
| P0-1 平台即统一体 | Task 5（`tasks.md:34-38`） | **⚠️ 部分** | 六体有落点；但缺"UI 纯渲染化"（B2）、缺 C §9 七体（B3）、`state` 只要求 model 不含 view/history |
| P0-2 单一通道 | Task 6 | **❌ 不成立** | 三元约束（B1）；路径扫描可绕；六组直读点未列全 |
| P0-3 模块开关 | Task 2 | **⚠️ 部分** | M2/M4/M10 明确；M5 结论对但多写例外（B2）；M7/M8/M9 合并（B4）；M11 无前提（B5）；缺 14 组合（MF-8） |
| P0-4 骨架+fn | Task 1 | **✅ 基本达成**（补 MF-20/21） | setattr 可行；缺默认填充/全量断言/fnRef |
| P0-5 七目标 | Task 3 | **⚠️ 部分** | 目标数对；内容断言缺（MF-15）、头格式错（MF-16）、互通缺（MF-9）、`execution-plan` 四段未提 |
| P0-6 生命周期 | Task 4 | **⚠️ 部分** | 四门禁有；语义版本/迁移回放/禁止旁路缺（MF-11）、状态机进入条件缺（MF-12）、七层存储缺（MF-24）、定义字段缺（MF-10） |
| P1-7 顶栏/状态栏 | Task 7 | ✅（补证据方式） | 需 `/api/status` 字段清单 + DOM 断言（MF-17） |
| P1-8 模块页 | Task 8 | ⚠️ | 只做模块页；fn/version/contract 仍无表单（MF-14） |
| P1-9 Schema 编辑器+迁移向导 | Task 9 | ⚠️ | 迁移向导无三栏/无回放测试（MF-11） |
| P1-10 测试面板 | Task 10 | ⚠️ | 7 vs 8 层（MF-13）；结果回写注册表缺失 |
| P1-11 审查+diff+审计+协作 | Task 11 | ⚠️ | 缺"风险标记/生成 diff"（doc D H12:301）、缺审批四动作与指派（doc D §3.10） |
| P1-12 AI 面板+网关 | Task 12 | ⚠️ | 11 工具未枚举（doc C §7.1:267-278）；缺"修改报告四项"细节与 §7.3 五机制；网关须为 `AiGatewayBody`（MF-4） |
| P1-13 草稿持久化 | Task 13 | ❌ 软化 | 无 TimerEvent/30s/2s（MF-7） |
| P1-14 CI+钩子 | Task 14 | ⚠️ | 钩子只要求"存在且可执行"，缺"手改产物被拒"的负例（doc C §7.4:315） |
| P1-15 linter 10 条 | Task 2.8 | ✅（搬进 Task 2 可接受） | 需每条反例测试（已有，`checklist.md:18`） |
| P2-16 表面入口兑现 | Task 15 | ⚠️ | 缺"删除 `run.py:2348-2349` 的注释谎言"、缺前端哈希来源约束（MF-22） |
| P2-17 快照哈希 | Task 16 | ✅ | 建议补"篡改即报错"的负例（已有 `checklist.md:60`） |
| P2-18 快照树 | Task 17 | ⚠️ | 只要求 `snapshot_tree()` 输出；未要求"按父子路径建树"（`sdk/composite.py:204-211` 现为拍平）+ 快照差异页按子树对比 |
| P2-19 画布性能 | Task 18 | **⚠️ 依据有误** | 见 §8：文档无"5000/2万体"要求，此项目标属自定工程指标，不得计入文档达标判据 |
| P2-20 面板布局 | Task 19 | ✅ | doc D H22:311 |
| P2-21 删除检验 | Task 20 | ✅ | doc C §5.1:201 |
| P2-22 套件诚实化 | Task 21 | ⚠️ | "审查清单"非判据；需 MF-23 的具体断言 |

**统计：✅ 6 / ⚠️ 13 / ❌ 3。** 标题级覆盖 22/22，实质级覆盖 6/22。

---

## 六、验收可验证性：逐任务的"最低成本造假路径"

> 这一节是给复审用的：假设实施者只想让 checklist 变绿，他能怎么糊弄？逐条堵住。

| 任务 | 现文本可如何"低成本通过" | 必须增加的断言 |
|---|---|---|
| T1 | 只在一个测试图里挂六项 | 全仓每份 DSL + 展开图 + 复合子体递归断言（MF-20） |
| T2 | 每个键只断言"有差异"而不定义差异 | 11 键各自的"可观测效果"表（M1 订阅表条目数、M2 下游收到 0、M3 堆大小、M4 子体数、M5 store.ids、M6 配置期报错、M7 指标流计数、M8 RenderSnapshot 计数、M9 产物文本、M10 落盘文件、M11 收到 ControlEvent 次数） |
| T3 | 五个新目标返回 `"// stub"` | 逐目标内容断言（MF-15）+ 空目录运行 + 反向断言 |
| T4 | `definitions/x/definition.json` 写 `{}` | 字段全量断言 + 七层路径 + 非法跳转 + semver 阻断（MF-10/11/12/24） |
| T5 | 建 6 个体但不接 UI | 5.5 的四条机器验收（MF-3） |
| T6 | 把直读搬进泵循环，grep 变绿 | 全仓扫描 + 六组点位清单 + `engine/` 只有一处指标 diff + golden 键子集（MF-1） |
| T7–T14 | 截图 + 手工验证 | 每条给 `curl` 命令 + JSON 字段 + DOM 选择器（MF-17） |
| T15–T21 | "功能在"即勾 | 负例：篡改产物→比对变红；删定义→其他仍生成；手改生成物→钩子拒绝 |
| T22 | "或逐项说明" | 取消"或"，两级判据 + 不得新增 🎭（MF-18） |

---

## 七、任务依赖与并行度

**Task 1 ∥ Task 6 是否成立：名义成立，实际有冲突，需要加约束。**

- 名义上：Task 1 改 `config/graph.py` + `run.py:362 _body_dict` + 新增测试；Task 6 改 `run.py:telemetry`/`_monitor_metrics` + 新增 `bodies/monitor.py` + 新测试。文件集**有交集**（`run.py`），并行实现必然在同一文件反复冲突。
- 更实质的冲突：Task 6 的 `bodies/monitor.py` 若按 Task 1 的骨架规范写，需要 `version/contract/modules` 已存在；并行时只能用旧骨架，合并后要返工。
- **裁决**：可保留"Task 6 不阻塞 Task 1"的调度关系，但必须写明：① Task 6 只允许触碰 `run.py` 的 `telemetry()/_monitor_metrics()/_archive_replay()` 三个方法体与新增文件，禁止改 `_body_dict`；② `bodies/monitor.py` 的骨架字段由 Task 1 的 `ensure_skeleton` 统一注入，Task 6 不手写；③ 合并后必须重跑 `tests/test_skeleton_fn.py` 与 `tests/test_telemetry_channel.py`。
- 其余依赖（T2←T1、T3←T2、T4←T3、T5←T1、T7–14←T4/5/6、T22←全部）**成立**，但 T4←T3 之外还应加 **T4←T2**（门禁里的 linter 依赖规则会影响 lint 门禁结果）——现文本漏了这条，实施时会出现"门禁用的 linter 还是旧 4 条规则"的时序错。

---

## 八、我上一轮报告自身的两处引用错误（自查更正）

审核规格时发现我在 Round 1 报告里给 doc D 的部分 H 编号**标错**，规格继承了误差，必须先更正，否则 Task 22 的"清零"基线不可信：

1. **D-47（原写"H20 画布 2 万统一体不卡"）→ 错。** doc D 的 H20 实际是「状态栏显示校验/测试/生成哈希/发布状态」（`..._2962bd.txt:309`），全文**没有任何"2 万/5000 体"的性能要求**（四文档检索"万"零命中）。
   → 影响：`tasks.md:55` 的 **5000 体压测没有文档依据**，属"自定工程指标"。修法：Task 18 保留但改写为"自定性能目标（不作为文档达标判据）"，并在 D 文档条款表中把该项标为"不适用/自定"。
2. **D-51（原写"H24 演示模式"）→ 错。** doc D 的 H24 是「界面本身是统一体（设计器/渲染/输入源/校验/测试/生成/审查/发布/审计视图），运行在同一引擎」（`:313`）。
   → 影响：这条**不是**"演示模式"问题，而是 B3 的核心判据；规格把 H24 当成可有可无的 P2 装饰，才导致 §9 七体落空。修法：把 H24 升为 P0 级要求，并入 MF-4。
3. 附带：**C-16 的产物头引用**（"GENERATED BY <gen> vX FROM <id>@<version>"）不是 doc C §6.4:253-257 的原文，原文是四行 `// GENERATED - DO NOT EDIT` / `// source:` / `// generator:` / `// hash:`。规格 `tasks.md:24` 照抄了我的错。修法见 MF-16。我对此负责。
4. 另外说明：P1-13 我在报告里写了"或 localStorage"，属**我自己软化**；doc A §9.12:306 是硬要求（唯一 TimerEvent）。规格沿用了软化，按 MF-7 改回硬要求。

（其余 D 文档条目编号（H1–H25）与四文档分级计数不受影响；A/B/C 三文档的引用经抽查与原文一致。）

---

## 九、需要删除 / 新增的条目

**删除：**
1. `spec.md:25` 的 M5 括号例外（§2.5）。
2. `tasks.md:2.3` 的"必要时最小跳过"（§2.5）。
3. `checklist.md:42` 的"路径限定"扫描（改全仓，MF-1）。
4. `checklist.md:69-70` 的"或逐项说明"（MF-18）。
5. `spec.md:15`/`checklist.md:69-70` 的"已知 ❌/🎭 清零"表述（在 C §9 七体未入范围前不可达，MF-4）。
6. `tasks.md:3` 里"语义与验收不变"的自我声明——顺序重排**已经**改变了 P0-6 与 P0-1 的耦合语义（MF-19），请改成"语义不变，但 Task 4 的载体改为体实现"。

**新增：**
1. 5.5 UI 纯渲染化（MF-3）。
2. 2.10 十四组合测试（MF-8）。
3. 3.7 两目标互操作（MF-9）。
4. 4.6 存储七层路径与迁移（MF-24）。
5. 6.5 指标通道裁决 + 六组直读点清单（MF-1）。
6. 检查器"身份/函数"两页（MF-14）。
7. 一条全局质量门："不得新增 🎭"（MF-18）。

---

## 十、放行条件（Gate G1–G7）

规格按下表改完后，我复核通过即放行；任一项未落实，仍判"不通过"。

| 门 | 条件 | 对应 |
|---|---|---|
| **G1** | 指标通道裁决写死（R1 或 R2），`tasks.md`/`checklist.md`/`spec.md` 三处一致；六组直读点清单入 checklist；扫描改全仓 | B1 / MF-1 |
| **G2** | M5 例外删除；`engine/` 零改动以 `git diff --quiet HEAD -- engine/` 为唯一判据 | §2.5 / MF-2 |
| **G3** | 新增 5.5 且给出四条机器验收；明确 `state = model+view+history` | B2 / MF-3 |
| **G4** | doc C §9 九体落点表（或明确降级判据，删"清零"）；H24 升 P0 | B3 / MF-4 |
| **G5** | M7/M8/M9/M11 四条各自独立可观测断言；M11 含 ControlEvent 前置 | B4/B5 / MF-5/6 |
| **G6** | 24 条 MF 的处理结论逐条落纸（采纳/拒绝+理由）；验收一律"命令 + 期望输出"，截图不作判据 | §4/§6 / MF-17 |
| **G7** | 基线提交：动工前 `git add -A && git commit -m "audit baseline"`（当前工作区相对 HEAD 有 116 项改动，含 `config/graph.py`/`run.py`/`ui/*`，不建基线则所有"改动前后"证据不可审计） | 本轮新发现 |

**G7 补充说明（本轮新发现，必须处理）：** 仓库当前**并非"零实施改动"**状态——`git status --porcelain` 有 **116 项**（`artifacts/` 87、`tests/` 9、`config/` 6（含 `graph.py`/`linter.py`）、`run.py` 1、`ui/` 3（含 `index.html`/`ops.js`/`style.css`）、`bodies/` 2 个新增未跟踪文件）。`engine/` 与 `sdk/` 对 HEAD **干净**（这点对 MF-2/MF-20 的"零改动"判据是好消息，可以直接用 `git diff` 验证）。但 Task 1–6 的目标文件**全都已经处于修改状态**，"改动前基线"无从建立，实施者与审查者将无法区分"规格实施"与"历史未提交工作"。**必须先提交一次基线**，否则 `checklist.md` 里所有"前后对比"证据都是不可信的。

---

## 附录 A｜本轮只读探针（新增证据）

- `git status --porcelain` → 116 项；按目录：artifacts 87、tests 9、config 6、docs 5、.trae 3、ui 3、bodies 2、run.py 1；`engine/`、`sdk/` 干净；HEAD = `ea778c6 2026-11-22 08:49 统一体量化交易系统：全案完成态`。
- `tests/*.py` 中 `^    def test_` 计数 = **1503**（规格基线声明一致）。
- `Get-FileHash` 对比：`审核报告_unifiedsystem_v3-v6.md` 与 `.trae/specs/unified-body-platform-v3-6/independent-audit.md` → **SHA256 相同、54600 B**（规格 `spec.md:4`「未删改一字」属实）。
- `engine/core.py:279-294`：`_snapshot` 对 `body.snapshot_parts()` 返回的空 dict **不写任何 store 条目**（M5 零改动可达成）。
- `engine/bus.py:128-130`：`push()` → `stream()`，**只校验流存在**，无 kind/schema 校验；`Engine.submit`（`engine/core.py:136-145`）同理。
- `engine/bus.py:148-154`：`watermarks()` = 全部队列 stats；`run.py:1867-1870` 用 `bus.streams()` 生成 `backtest.events` 键 → **新增流必然改变 telemetry 键结构**。
- 全仓命中数：`ControlEvent` = 0、`MetricEvent` = 0、`UserInputEvent` = 0、`RenderSnapshotEvent` = 0、`/api/events` = 0。
- `ui/ops.js:2484-2513`：`DS` 自持 view/sel/issues/undo/redo；`ui/ops.js:2647` `dsCommitText` 8 处 → 界面模型真相仍在前端。
- `config/designer.py:1898` `DEFAULT_DESIGN_DIR="artifacts/designs"`；`1958-1991` 发布写 `<version>.json` + `manifest.json`（字段 version/created/digest/parent/note/operator，**无 status**）。

## 附录 B｜关键行号索引（供实施者直接跳转）

- 骨架注入漏斗：`config/graph.py:2450-2472`（`_CompileContext.build`）、`:147-158`（`_apply_common`）、`:215-242`（`_apply_module_switches`，setattr 先例在 225/238-242）
- 引擎快照：`engine/core.py:279-294`；`engine/body.py:39`
- 总线：`engine/bus.py:23-37`（StreamSpec）、`:51-65`（push/背压）、`:128-130`（无校验注入）、`:141-154`（batch/watermarks/backpressure）
- 遥测与直读：`run.py:1789-1875`（telemetry）、`:1334-1356`（_monitor_metrics）、`:1358-1383`（_archive_replay）、`:1884/1898`（读业务体 state）、`:1807-1822`（hasattr 直读）
- 持久化/恢复：`run.py:1204-1268`、`1270-1332`（1285-1300 只校验体集合与文件存在）
- 控制/发布/生成端点：`run.py:2105-2138`、`2314-2329`、`2347-2360`
- 生成器：`config/generate.py:22`（TARGETS 2 个）、`25-35`（头）、`58-111`（headless 模板，`91` `from run import System`、`74-81` `_find_root`）、`125-150`（generate_artifact 不落盘）
- UI：`ui/index.html:14-21`（模式条）、`:378`（"函数＝只读提示"）、`:402-409`（检查器 tab）、`:451-461`（状态栏）；`ui/ops.js:2484-2513`、`2647`、`5245-5288`、`5410-5463`、`6699-6716`、`8409-8458`
- 测试：`tests/test_generate.py:57`、`:104`、`:119-124`、`:126-144`
