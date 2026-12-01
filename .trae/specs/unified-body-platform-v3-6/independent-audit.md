# 独立审核报告：unifiedsystem vs 四份设计文档（v3.0 / v4.0 / v5.0 / v6.0）

- 审核对象：`F:\Downloads\allsystem\unifiedsystem`（Python 标准库 HTTP 服务 + 单页 JS）
- 审核基准：`docs/deepseek_txt_20261123_361760.txt`(A v3.0)、`docs/deepseek_txt_20261123_100f4f.txt`(B v4.0)、`docs/deepseek_txt_20261123_8c4c78.txt`(C v5.0)、`docs/deepseek_txt_20261123_2962bd.txt`(D v6.0)，四份全文逐条比对
- 取证方式：`grep`/`read` 逐条定位实现 + 只读内存探针（不落盘、不改文件）验证运行时行为
- 判定口径：只认代码实际行为；注释与文档自述不作为证据；注释与代码冲突时以代码为准并列在"违背文档语义"章节
- 审核动作：仅读，未修改仓库任何文件

---

## 总结论（完成度判断，一段话）

**代码是一个"可用的事件驱动量化图引擎 + 一个脱离引擎的独立 JSON 设计器 UI"，而不是四份文档描述的"统一体平台"。** 四份文档的共同前提是"引擎 + 统一体，界面/设计器/校验器/编译器/看板/日志也都是统一体，全在同一引擎上跑事件流"，这一前提在代码里被彻底反置：引擎是真的（`engine/core.py` 349 行，无分支、按 `body.fn` 派发、字节级快照、单定时器堆，这部分质量不错且与 A §2 / B §2.2 基本吻合），但**"统一体"退化成了一个只有 `id/subscribe/produce/state/fn/label` 七个字段的 `Body` dataclass（`engine/body.py:18-24`）**，六项骨架里 version/contract/modules 三项根本不存在；**设计器/校验器/编译器/看板/日志/动态图一个都没有作为统一体存在**，它们是 `run.py`（2754 行 HTTP 路由）+ `config/designer.py`（2148 行纯函数）+ `ui/ops.js`（42 万字节浏览器脚本）组成的、与引擎完全平行的第二套系统——恰好是 A §4 与 A §9.7 明令禁止的"第二套数据通道 / 外挂界面层"（`/api/telemetry` 直读 `engine.iteration`、`bus.watermarks()`、`store.digest()`，`run.py:1789-1868`）。模块开关 M1–M11 是**纸面开关**：11 个键里只有 subscribe/produce/timers 三个产生真实运行时效果，另外 7 个只写进 `body.modules` 镜像字典（`config/graph.py:161-162` 注释自己承认"四键编译生效、七键声明镜像"），且 `children=false` 被直接判为配置错误（`config/graph.py:208-209`），与 B §3.1 M4"关闭即无子体"语义相反。v5.0 的"定义即数据"完全没有落地：DSL 里根本没有 `fn`/`fnRef`/`tests`/`version`/`contract` 字段（`grep '"fn"' config/graph.py` 零命中），统一体的行为只能来自 91 个硬编码 Python 类型的工厂表（`config/graph.py:2350` 区域），**用户无法定义任何新统一体，只能在固定品类里挑选并填参数**——这使得 v5.0 的 A1/A2/A10/A11/A13/A14/A17/A18/A19/A20 与 v6.0 的"不写代码创建统一体"从根上不成立；七类生成目标只实现 2 类（`config/generate.py:22`），且"无 UI 单文件脚本"既不内联引擎也不内联事件字典与定时注册，而是 `from run import System`（`config/generate.py:91`）、运行时要求仓库根存在 `run.py`/`engine/`（`config/generate.py:74-81`），测试甚至把它跑在 `cwd=ROOT` 下并断言 `from run import System` 存在（`tests/test_generate.py:124,135`）——"单文件可独立运行"是表面实现；发布/回滚无门禁、无乐观锁、无状态机、无审计（`config/designer.py:1958-1992`、`run.py:2314-2336`），UI 缺 3 个模式页、缺模块开关页、缺审查/审计/协作/diff/AI 面板。综合判断：**文档 A 完成度约 25%（引擎部分达标、界面即统一体部分 0%），文档 B 约 35%（引擎侧对称性达标、模块开关与双目标基本不达标），文档 C 约 12%（只有"确定性生成 + 版本快照/回滚 + 重构日志"三个孤岛），文档 D 约 30%（20 行矩阵里真正满足的约 6 行，H1–H25 约 9 条满足）**；四份文档的核心承诺——"一个构件、一个引擎、一条管线"——未实现，且现有架构方向与之相反：所有平台能力都长在引擎外面。

---

## 逐文档差距表

### 文档 A（v3.0《界面即统一体》）

| 编号 | 文档原文摘录 | 代码证据 / 缺失 | 分级 |
|---|---|---|---|
| A-1 | §9.1「系统只有引擎和统一体」 | 引擎存在（`engine/core.py`），但平台是 `run.py`2754 行 HTTP 路由 + `config/designer.py`2148 行纯函数 + `ui/ops.js` 42 万字节，均非 `Body`。`Body` 只有 7 字段（`engine/body.py:18-24`） | ❌ |
| A-2 | §9.2「同一签名 fn(state,[events])->(state,[events])」 | ✅ 引擎侧唯一派发：`engine/core.py:194 _deliver` 调 `body.fn`；`_check_contract:253` 校验签名/返回形状。但 DSL 无法表达 fn（无 `fn` 字段），只能由工厂给定 | ⚠️ |
| A-3 | §9.3「统一体之间只能经事件流」 | ✅ 跨体只经 `bus`；子体直接调用属内聚（`sdk/composite.py`）。但 `/api/telemetry` 用 `hasattr(body,"entity_summary"/"pool_summary"/"audit_records")` 旁路读体内部（`run.py:1811-1819`） | ⚠️ |
| A-4 | §9.4「引擎代码行数为常数；设计器不修改引擎」 | ✅ 引擎 349 行、无 `if body.type` 分支；设计器与 UI 未改动 engine。但平台能力全部长在引擎外，无法证明"增长不侵入" | ⚠️ |
| A-5 | §9.5「设计画布 state = 设计模型」 | ❌ 设计模型存在浏览器内存 `OPS.designDsl` 与 `ui/ops.js` 变量里，不是任何体的 state | ❌ |
| A-6 | §9.6「看板/日志/动态图 = 视图角色统一体」 | ❌ `grep class (DashboardBody|LogBody|DynamicGraphBody)` 零命中；只有通用 `bodies/view.py ViewBody`（`config/graph.py:107,2350` 注册为 `view`），且 `BUSINESS_DSL` 91 个体中 0 个 `view` 体；`"type":"view"` 只出现在 `tests/test_view.py:52` | ❌ |
| A-7 | §9.7「没有第二套数据通道；没有外挂界面层」 | ❌ `run.py:1789-1868 telemetry()` 直读 `self.engine.iteration`、`self.bus.watermarks()`、`self.store.digest()`、`self.timer.snapshot_now()` 并鸭子类型取体内部字段 | ❌ |
| A-8 | §9.8「可回放/可撤销/可协作/可远程/可测试/可脚本化」 | 撤销重做 ✅（`ui/ops.js:2511` 内存栈、`3918 dsUndoLast`/`3929 dsRedo`）；其余 ❌：无设计器事件日志（无 `UserInputEvent`/`ModelChangedEvent`）、无协作、无远程视图体、设计器不可注入事件测试；脚本化仅命令面板 15 条命令（`ui/ops.js:6699-6716`） | ⚠️ |
| A-9 | §9.9「卡片/端口/连线/折叠语法完全一致」 | ⚠️ 卡片渲染统一（同一 `dsCard*`），折叠 ✅（`ui/index.html:402-409`、`ops.js:6009-6200`）；但"State 摘要/schema 版本/定时徽标"对不同类型走不同兜底，且无 schema 语义 | ⚠️ |
| A-10 | §9.10「新增看板/日志，不改引擎不改契约」 | ❌ 新增"看板"需在 `config/graph.py` 手工加工厂 + 在 `bodies/` 写 Python；DSL 无法新增类型。删除检验工具仅离线跑 demo DSL（`tools/coupling_check.py:106-116`） | ❌ |
| A-11 | §9.11「删除任一顶层统一体（含设计器）仍编译运行」 | ⚠️ 删业务体可（`config/designer.py:1373 detect_cycles`、UI `dsInspDeleteBody` 删后自动校验、`tests/test_m2.py:355`）；但"含设计器"无意义——设计器不是统一体；`tools/coupling_check.py` 是 demo 专用、非门禁 | ⚠️ |
| A-12 | §9.12「唯一定时器：设计器自动保存也走同一 TimerEvent」 | ⚠️ 引擎单定时器堆 ✅（`run.py:1318-1322` 快进）；设计器无自动保存、无定时注册 → 该项半空 | ⚠️ |
| A-13 | §3.1 `BodyDesigner`：id=designer，state=model/view/history，定时 autosave 30s / autovalidate 2s | ❌ 无 designer 体；autosave 不存在（UI "保存"只把内存 DSL 写回文本框并清 dirty，`ui/ops.js:6757-6766`）；autovalidate 是每次编辑后前端调 `/api/designer/validate`（`ops.js` 39 处 `dsValidate()`），不是 TimerEvent | ❌ |
| A-14 | §3.3 `BodyUserInputSource` 产出 `UserInputEvent` | ❌ 全仓无 `UserInputEvent`/`UserInputSource`；用户输入是 DOM 事件直接改内存 DSL | ❌ |
| A-15 | §3.4 `BodyValidator` 订阅 ModelChangedEvent 产 ProblemEvent | ❌ 无 `ModelChangedEvent`/`ProblemEvent` kind；校验是 `config/designer.py:1436 validate_design` 同步函数 + `/api/designer/validate` | ❌ |
| A-16 | §3.5 `BodyCompiler` 订阅 CompileRequest 产 ExecutionPlanEvent | ❌ 无该体、无该事件；编译是 `config/designer.py:1545 compile_view` + `/api/designer/compile` | ❌ |
| A-17 | §4 统一体树 designer(canvas/selection/history/model)+renderer+user_input+validator+compiler+6 个 view 体 | ❌ 12 个逻辑体全部不存在（`grep` 无 `DesignerBody/RendererBody/...`） | ❌ |
| A-18 | §4「界面层只是 RenderSnapshotEvent 的消费端」 | ❌ 无 `RenderSnapshotEvent`；浏览器直接 DOM 渲染内存模型 | ❌ |
| A-19 | §7.1-7.3 DashboardBody/LogBody/DynamicGraphBody state 与订阅 | ❌ 均不存在；现有"看板/日志"是 `ui/app.js` 面板直接读 `/api/telemetry` | ❌ |
| A-20 | §5「可审计：ModelChangedEvent 流落盘即审计」 | ❌ 无该事件、无落盘审计 | ❌ |

### 文档 B（v4.0《完备性：六项骨架 + 模块开关》）

| 编号 | 文档原文摘录 | 代码证据 / 缺失 | 分级 |
|---|---|---|---|
| B-1 | §1.1/§2.1 骨架「id/role/version/contract/state/modules」 | `engine/body.py:18-24` 只有 id/subscribe/produce/state/fn/label/filters；`config/graph.py:147-158 _apply_common` 仅写 id/label/subscribe/produce/`dsl_type`/`dsl_role`。role ✅（纯字符串）、state ✅（裸 dict，无 schema/version）、**version ❌、contract ❌、modules ⚠️（镜像）** | ⚠️ |
| B-2 | §1.1 生命周期「init/step/snapshot/restore/destroy」 | ❌ 引擎只调 `body.fn`（`engine/core.py:194`）与 `body.snapshot_parts`（`core.py:286`）；`grep '\.init\(|\.destroy\(|lifecycle'` 在 engine/ 零命中；`sdk/lifecycle.py` 是池元素 5 态（Candidate…Terminated），与体契约生命周期无关 | ❌ |
| B-3 | §1.1「零包装：统一体不被包装成节点」 | ✅ 引擎直接持有 `Body` 对象表，无包装层 | ✅ |
| B-4 | M1 subscribe 关「无订阅；不占订阅表条目」 | ✅ 真实生效：`config/graph.py:233 body.subscribe=[]`，订阅表按 subscribe 派生 | ✅ |
| B-5 | M2 produce 关「fn 返回空输出；不占下游订阅」 | 🎭 探针：`modules:{produce:false}` + 正常 fn → 抛 `ContractError 统一体 src 产出的事件 kind=demo.mapped 不匹配任何产出流 schema`（`engine/core.py:268-277`）。代码是"清空 produce 声明"（`graph.py:235-237`），不是"抑制 fn 输出"，结果是**配置期能过、运行期必炸**，与文档语义（安全关闭）相反 | 🎭 |
| B-6 | M3 timers 关「无定时注册；不占定时器堆」 | ✅ 真实：`graph.py:210-211` 删节点定时声明、`238-242 timer_specs=[]`/`timer_registrations=lambda: []`；探针确认注册表为空 | ✅ |
| B-7 | M4 children 关「无子体；state 无子体引用；不可折叠」 | 🎭 反向实现：`config/graph.py:208-209` 直接 `raise ConfigError("children 模块不支持关闭（子体即复合体本身，统一体 %s）")`，`config/linter.py:864-874` 再把 `children=off` 判为 lint error。文档说"可关"，代码说"不许关" | 🎭 |
| B-8 | M5 snapshot 关「不参与快照；不占快照树节点」 | 🎭 探针：`modules:{snapshot:false}` 下 `store` 仍收到 `['sink','src']` 共 34 字节，与默认完全一致。`engine/core.py:279-294 _snapshot` 无条件遍历全部体，从不看开关 | 🎭 |
| B-9 | M6 migration 关「无版本迁移；schema 版本固定」 | ❌ 无 migration 概念（无 `state.schema`/`version`/迁移声明），开关=死键 | ❌ |
| B-10 | M7 observe 关「不产出指标；不占观测流」 | 🎭 探针：`observe:false` 与默认的 `body.state` 逐字节相同，唯一差别是 `body.modules` 镜像；指标由 `/api/telemetry` 外部旁路产出，与体无关 | 🎭 |
| B-11 | M8 view 关「不产出渲染快照；不可视化」 | 🎭 同上，纯镜像键；且全仓无 `RenderSnapshotEvent` 生产者，无从"关" | 🎭 |
| B-12 | M9 ui 关「不参与 UI 编译；只进无 UI 脚本」 | 🎭 构造性失败：两个生成目标都原样 dump 整份 DSL，探针含 `view` 体 `dash`/`designer` 时 `headless-script` 与 `execution-plan` 文本里 `dash`/`designer`/`"view"` 全部存在（`config/generate.py:58-111` 内嵌 `DSL = json.loads(...)`、`:140` dump `compile_view` 全量）。无任何按开关裁剪产物的代码路径 | 🎭 |
| B-13 | M10 persist 关「不持久化；只内存运行」 | 🎭 `persist_snapshots`（`run.py:1204-1268`）遍历 `store.ids()`，不看任何体开关；`{snapshot:false,persist:false}` 探针仍落盘同样分片 | 🎭 |
| B-14 | M11 control 关「不接受 Control 事件」 | 🎭 无 `ControlEvent` 概念；控制走 HTTP `/api/control`（`run.py:2105-2138` 直接改 `System`/`Engine` 字段），任何体都无法"拒绝" | 🎭 |
| B-15 | §3.2「零成本不是 if 判断，而是编译期不生成」 | 🎭 7 个键的"编译期不生成"根本没实现——`config/graph.py:225 body.modules=dict(flags)` 是唯一留痕；`config/linter.py`/`generate.py`/`engine/` 无任何开关分支 | 🎭 |
| B-16 | §3.3 依赖规则 10 条（produce关→下游不可订阅；children开→须有子体；snapshot开→须有 schema；migration开→须有 version；observe开→须 produce；control开→须 subscribe…） | ⚠️ 只实现 4 条：`config/linter.py:802 _MODULE_DEPENDS={"view":"produce","ui":"view","control":"subscribe","observe":"produce"}`，执行见 `851-863`；缺 children-on→须子体、snapshot→state schema、migration→version+迁移声明、produce-off 的下游校验 | ⚠️ |
| B-17 | §4 14 种开关组合（纯计算/纯源/纯池/复合/物化/看板/日志/动态图/设计器/校验器/编译器/三种无 UI 脚本） | ❌ 组合表依赖的 view/ui/observe/persist/control 全是死键，14 行里能"跑通"的组合都是因为开关被忽略，不是被实现 | ❌ |
| B-18 | §5.2 目标A UI 包含设计器/渲染/输入源/看板统一体 | ❌ 无 `ui-package` 目标（`ValueError 未知生成目标 'ui-package'（可用: execution-plan, headless-script）`）；UI 是手写静态文件，不经生成 | ❌ |
| B-19 | §5.3 目标B 无 UI 单文件脚本：内联引擎/流/快照 + 事件字典 + 流契约 + 定时注册 + 读配置/加载快照/跑循环 | 🎭 `config/generate.py:58-111`：脚本 = `json.loads(DSL)` + `_find_root()`（74-81，要求存在 `run.py`/`engine/`）+ `from run import System`（91）+ 泵循环（95-98）。探针标记全 False：`load_config`/`restore_snapshot_if_any`/`class Engine`/`def _compile`/`snapshot_tree`/`TimerRegistry` 均不存在。自述"单文件可执行"（`tests/test_generate.py:98`）但测试在 `cwd=ROOT` 运行并断言 `from run import System`（`:124,135`） | 🎭 |
| B-20 | §5.4「快照互通 / 事件互通」 | ❌ 无 UI 包可与之互通；快照格式只有一份（`run.py:1204` parts/inflight/meta），互通无从验证 | ❌ |
| B-21 | C1「六项骨架在代码中可见」 | ⚠️ 见 B-1：3 项缺 | ⚠️ |
| B-22 | C2「任一模块关闭：产物无该模块代码；运行时无该模块字段」 | 🎭 见 B-5…B-15 | 🎭 |
| B-23 | C3/C4 纯计算（M1M2）、纯源（M2M3）可独立运行 | ⚠️ 表面成立：普通体天然如此；但"其余模块关"被忽略，属空过 | ⚠️ |
| B-24 | C5「复合体子体也是完备统一体」 | ✅ `sdk/composite.py:100` 子体为 `Body` 实例，快照递推 `204-211` | ✅ |
| B-25 | C6/C7「设计器统一体（M9开）与无 UI 脚本（M9关）同源；脚本不含设计器/渲染/输入源/看板」 | 🎭 无设计器统一体；M9 无效果；两目标产物都完整包含 `view` 体（探针证据见 B-12） | 🎭 |
| B-26 | C8「同事件字典/流契约/快照格式」 | ⚠️ 同 DSL 同 `compile_view` → 一致；但"事件字典"在代码里不是数据（无 `events:` 段），无法内联 | ⚠️ |
| B-27 | C9「UI 包快照可被无 UI 脚本恢复」 | ❌ 无 UI 包 | ❌ |
| B-28 | C10「引擎行数在两目标下相同；引擎不感知开关」 | ✅ 恒成立（两目标都 `from run import System`，同一引擎文件且引擎不读开关） | ✅ |
| B-29 | C11「删除任一统一体（含设计器），其他仍编译运行」 | ⚠️ 同 A-11 | ⚠️ |
| B-30 | C12「新增看板/日志只新增定义与开关」 | ❌ 需改 Python 工厂表 | ❌ |
| B-31 | C13「模块依赖规则由 linter 校验，非法组合配置期报错」 | ⚠️ 仅 4/10 条，且多出一条文档没有的"禁止 children=off" | ⚠️ |
| B-32 | C14/C15「定义+快照可异机恢复、行为一致；脚本可无网络/无库运行」 | ⚠️ 快照恢复有真实实现（`run.py:1270-1332`：分片+inflight+时钟+定时堆快进），但**无哈希校验**（`meta.json` 只有 iteration/next_seq/now/bodies/parts，`1251-1254`；恢复只校验体集合与文件存在，`1287-1300`）；脚本依赖仓库 → C15 ❌ | ⚠️ |

### 文档 C（v5.0《定义即数据 / 生成即产物》）

| 编号 | 文档原文摘录 | 代码证据 / 缺失 | 分级 |
|---|---|---|---|
| C-1 | P1/P2「定义是结构化数据，可 schema 校验；定义即数据」 | ⚠️ DSL 是 JSON/YAML 且可编译，但**定义不含 fn/version/contract/tests/state.schema**（`grep '"fn"' config/graph.py` 零命中）；"定义"实为"类型实例化清单" | ⚠️ |
| C-2 | P3「生成即产物，产物不可手改」 | 🎭 产物仅内存字符串、从不落盘（`config/generate.py:125-150` 返回 `{target,name,sha256,bytes,text,source_digest}`）；无只读校验、无手改拦截 | 🎭 |
| C-3 | P4「四道门禁：schema/linter/生成一致性/测试」 | ⚠️ 有 schema（`config/typesystem.py:435 assert_types`）、有 linter（`config/linter.py:877 lint_graph`）；**生成一致性 ❌、测试门禁 ❌**；且两者都不在发布路径上 | ⚠️ |
| C-4 | P5/§2.1 BodyDefinition 元模型（id/role/version/schemaVersion/contract{signature,lifecycle,fnRef}/state{schema,version,migration}/modules/params/tags/docs/tests/targets/generators） | ❌ 全仓无 `BodyDefinition` 类（`grep` 仅在文档命中）；DSL 无 `contract`/`tests`/`targets`/`generators` 键；`version` 只出现在**发布快照 manifest**，不在体内 | ❌ |
| C-5 | §2.3「`definitions/<namespace>/<body-id>/body.definition.yaml` + CHANGELOG」 | ❌ 无 `definitions/` 目录（`glob` 零命中）；定义只有整图 `designs/<N>.json` | ❌ |
| C-6 | §3.1/§3.2 `RegistryBody`（索引/依赖图/版本/校验状态/发布状态/引用完整性） | ❌ 无该体；`grep RegistryBody` 代码零命中。`tests/test_m17_gap8_registry.py` 是 UI 卡片注册表，无关 | ❌ |
| C-7 | §3.3 存储分层 7 层（定义/生成物/快照/测试/迁移/发布/审计库） | ⚠️ 只有 3 层且都畸轻：定义 ⚠️（`designs/*.json` 整图快照 + `manifest.json`）、快照 ✅（`run.py:1204` parts/inflight/meta，但无哈希）、审计 ⚠️（重构日志 `designer.py:2047`）；生成物/测试/迁移/发布库 ❌ | ⚠️ |
| C-8 | §4.1 Definition API 7 端点（create/update/delete/validate/test/generate/publish） | ❌ 现有路由是 `/api/designer/{compile,validate,apply,publish,rollback,generate,designs,refactor,yaml}`（`run.py:2246-2360`），**无 create/update/delete/test 定义端点**，无 `expectedVersion`（`grep expectedVersion` 仅在 `sdk/pool.py:218` 的池乐观锁） | ❌ |
| C-9 | §4.1「API 强制：乐观锁、schema、linter、生成一致性、测试门禁、审计」 | 🎭 `run.py:2314-2329 /api/designer/publish` 无条件写新版本：不校验 schema、不跑 linter、不比对哈希、不跑测试、不写审计、无锁 | 🎭 |
| C-10 | §4.2「UI/CLI/AI/API 四入口同一管线，无旁路」 | ❌ 四个入口不存在（无 AI、无 CLI 定义命令）；UI 直接 POST 各阶段端点，任意阶段都可跳过 | ❌ |
| C-11 | §4.3「配置只有一处：定义；禁止散落代码/环境变量」 | ❌ 配置三处散落：DSL params、`TYPE_META` 默认值（`ui/ops.js` 目录）、Python 工厂构造默认值（`config/graph.py` 各 `_factory_*`） | ❌ |
| C-12 | §5.1 测试 8 层（契约/快照/属性/模块/集成/回放/生成一致性/删除检验） | ❌ 无定义级测试；`run.py:505-553 start_tests` 跑的是**全局** `python -m unittest discover -s tests`（与哪个定义无关），结果不写回任何注册表 | ❌ |
| C-13 | §5.2「测试用例写在定义目录内 tests/，与定义同版本」 | ❌ DSL 无 `tests` 字段，无按定义组织的测试目录 | ❌ |
| C-14 | §5.3 `TesterBody` | ❌ 不存在 | ❌ |
| C-15 | §6.1「同定义+同生成器版本 → 同字节；产物带哈希头」 | ⚠️ 确定性 ✅（探针两次同 sha256 `df2b73bd…`、40428 字节；`tests/test_generate.py:54-95`）；**哈希头 ❌**：`config/generate.py:25-35` 头只有 target/源摘要/regenerate 提示 | ⚠️ |
| C-16 | §6.1/6.4「GENERATED BY <generator> vX FROM <id>@<version>；// hash: <sha256>；// generator: <name> vX」 | ❌ 探针标记全 False；实际头是 `GENERATED ARTIFACT — 生成即产物（v5.0 §4）；请勿手改`（`config/generate.py:21,29`），无生成器名/版本、无 `@version`、无 `hash:` 行 | ❌ |
| C-17 | §6.2 7 个生成目标（sdk-skeleton/library/headless-script/ui-package/execution-plan/test-stub/docs） | ❌ 只有 2 个：`config/generate.py:22 TARGETS=("execution-plan","headless-script")`；其余 5 个探针全部 `ValueError 未知生成目标`。`run.py:2348-2349` 注释自称"v4.0 §5/v5.0 §6 双目标" | ❌ |
| C-18 | §6.3 `GeneratorBody` | ❌ 不存在 | ❌ |
| C-19 | §6.4「CI 重新生成比对哈希；预提交钩子拦截手改」 | ❌ 无 `.github/`、无 CI 配置、无 `.pre-commit-config`/hooks、无哈希比对实现（`grep GENERATED|verify_artifact|generation_consistency` 仅命中 `generate.py` 自身与测试） | ❌ |
| C-20 | §7.1 AI 白名单 11 工具 | ❌ 无 `AiGatewayBody`、无工具集、无 AI 面板（`ui/index.html:304-363` 左栏无 AI 区） | ❌ |
| C-21 | §7.2 AI 修改流程（patch→临时分支→四道自动校验→修改报告→人工审查→合并/回滚） | ❌ 无实现 | ❌ |
| C-22 | §7.4 人工防错 7 机制（预提交钩子/CI 哈希/PR 评审/语义化版本/受控迁移/删除检验/禁止旁路） | ❌ 7 项中 6 项零实现；删除检验仅离线 demo 工具（`tools/coupling_check.py:106-116`） | ❌ |
| C-23 | §8 六态状态机（Draft/Validated/Generated/Tested/Published/Archived） | ❌ `publish_design` 的 manifest 只有 `version/created/digest/parent/note/operator`（`config/designer.py:1975-1982`），**无 status 字段**；无状态转换端点 | ❌ |
| C-24 | §8「状态转换只能经 API；每次转换写审计」 | ❌ 无转换 API、无审计流 | ❌ |
| C-25 | §9 平台 9 组件皆统一体（Registry/Validator/Tester/Generator/Gate/Audit/ProblemView/DefinitionBrowser/AiGateway） | ❌ 9 个全不存在（`grep` 代码零命中，仅文档命中） | ❌ |
| C-26 | A1「所有统一体有且只有一份定义，可 schema 校验」 | ⚠️ 只有整图一份 DSL；无按体定义，schema 校验只覆盖图结构与类型参数 | ⚠️ |
| C-27 | A2「UI/CLI/AI/API 四入口走同一 Definition API」 | ❌ 无 Definition API | ❌ |
| C-28 | A3/A18「配置只在定义一处；定义/state schema/流契约/产物格式独立版本化」 | ❌ 见 C-11；只有图级 version（`designs/manifest`），无 state schema 版本、无产物格式版本 | ❌ |
| C-29 | A4「测试用例与定义同版本；结果写回注册表」 | ❌ 见 C-12/C-13 | ❌ |
| C-30 | A5/A6/A7「产物确定性；带生成标记与哈希头；CI 校验；钩子拦截手改」 | ⚠️ A5 ✅；A6/A7 ❌ | ⚠️ |
| C-31 | A8/A9/A10「AI 只经白名单操作定义；产出 diff+测试+风险；人审 diff」 | ❌ 全无 | ❌ |
| C-32 | A11/A19「破坏性变更须升主版本+迁移脚本+回放测试」 | ❌ 无迁移机制；`designs` 版本号是自增整数（`designer.py:1969`），无破坏性判定 | ❌ |
| C-33 | A12「回滚基于定义版本；回滚后重新生成产物」 | 🎭 `config/designer.py:2010-2029 rollback` 只校验 digest 并返回 `{dsl,manifest}`；不重新生成、不写审计、不切运行图（前端拿到 DSL 后仅覆盖编辑器） | 🎭 |
| C-34 | A13「删除检验：删除任一定义，其他仍生成与测试」 | ⚠️ 仅 demo 专用离线工具，非门禁 | ⚠️ |
| C-35 | A14/A15/A16/A17/A20「平台组件即统一体；无 UI 脚本与 UI 包同源、快照互通、事件互通；引擎行数不增；状态转换经 API 写审计；平台遵守 v4.0 骨架与开关」 | ❌ A14 ❌、A15 🎭（无 UI 包）、A16 ✅（引擎未变）、A17 ❌、A20 ❌（平台无一体） | ❌ |

### 文档 D（v6.0《人类入口 / 界面规格》）

| 编号 | 文档原文摘录 | 代码证据 / 缺失 | 分级 |
|---|---|---|---|
| D-1 | §1 20 行完备性矩阵「任何一项标否，本规格不通过」 | 逐行核验（下 D-2…D-21），实际"是"的约 6 行 | ❌ |
| D-2 | 矩阵行「不写代码创建统一体」 | 🎭 只能从 91 个内置类型里选一个卡片并填参数；**类型只读**（`ui/ops.js:5243,5261` `<span class="ds-insp-ro">`）、无 fn 编辑、无新建定义入口（`ui/index.html:378` 自注"函数＝只读提示"） | 🎭 |
| D-3 | 矩阵行「定义即数据 / 生成即产物 / 产物不可手改」 | 🎭 见 C-2/C-17 | 🎭 |
| D-4 | 矩阵行「边界即契约 / 契约即测试」 | ❌ 无契约对象、无测试与定义绑定 | ❌ |
| D-5 | 矩阵行「界面即系统构件 / 自举」 | ❌ 界面纯前端，不在引擎内 | ❌ |
| D-6 | 矩阵行「AI 同一入口」 | ❌ 无 AI 入口 | ❌ |
| D-7 | 矩阵行「一个引擎 / 一个定时器 / 一个管线」 | ⚠️ 引擎与定时器 ✅；管线 ❌ | ⚠️ |
| D-8 | §2 顶栏 7 段模式条（设计/校验/测试/生成/审查/发布/观测） | ❌ `ui/index.html:14-21` 顶栏是 `运行/设计/调试/回放/仿真/展示`；设计区内部阶段条只有 4 段 `设计/校验/编译/观测`（`ui/index.html:281-284`）——缺 **测试、生成（独立阶段）、审查、发布** 4 段 | ❌ |
| D-9 | §2 左栏「资源库 + AI 面板（建议/问题）」 | ❌ 左栏 9 项（`ui/index.html:304-363`），无 AI 面板；`#ds-lib-search:307` 只是资源搜索 | ❌ |
| D-10 | §2 右栏检查器「身份/State Schema/订阅产出/模块开关/函数参数/定时注册/折叠版本/快照迁移」 | ⚠️ 6 页存在（`ui/index.html:402-409`：identity/state/io/fn/timer/fold），但 **无"模块开关"页**（`grep 'modules|模块' ui/ops.js` 仅 4 处无关注释）、**无 State Schema 编辑器/迁移向导**（`ui/ops.js:5410-5463` 只读六槽摘要，简单体显示"状态由类型定义"）、无订阅/产出独立页 | ⚠️ |
| D-11 | §2 底栏 8 区（问题/测试结果/定义diff/生成产物/定时器堆/快照差异/审计时间线/协作评论） | ⚠️ 10 页存在但只有 5 项对口：问题(7051)/定时器堆(7581)/快照差异(7668)/编译产物(7228)/观测(7943)；**缺 测试结果、定义 diff、生成产物对比、审计时间线、协作评论** | ⚠️ |
| D-12 | §2 状态栏「引擎不变\|定时器唯一\|无第二通道\|校验\|测试\|生成哈希\|发布状态」 | ❌ `ui/index.html:451-461` 只有 zoom/pos/sel/check/count/dirty/depth；缺 引擎不变指示、测试态、生成哈希、发布状态；"无第二通道"恰与 `telemetry` 直读内部相反 | ❌ |
| D-13 | §3.1 五条创建路径（拖拽/双击/右键/命令面板/从模板） | ✅ 拖拽+画布右键菜单+调色板（`ui/index.html:365-397,513-516`、`ops.js:6432+`）+命令面板（`ops.js:6699-6716`）；"从模板库"为类型目录 | ✅ |
| D-14 | §3.2 四条修改路径（表单/表达式/批量/patch） | ⚠️ 表单 ✅、批量 ⚠️（`ops.js:6447-6624` 批量改参数字段）、表达式 ⚠️（`config/designer.py:1846 eval_expression` 沙箱试算，只用于参数文本框）、patch ❌ | ⚠️ |
| D-15 | §3.3 模块页 11 开关 + 依赖提示 + "将从产物中移除"确认 | ❌ 整页不存在；后端即便收到 `modules` 也只有 3 键有效（见 B-5…B-14） | ❌ |
| D-16 | §3.4 State Schema 编辑器 + 迁移向导 | ❌ 无 schema 编辑、无字段增删、无迁移向导（`ops.js:5410-5463`） | ❌ |
| D-17 | §3.5 订阅/产出编辑器 + Control 策略 + next_trigger 预告 | ⚠️ 订阅/产出可编辑（io 页、连线）；**next_trigger 预告** ✅（定时器堆页 `ops.js:7581` 有注册表与下次触发）；Control 策略 ❌（无 ControlEvent） | ⚠️ |
| D-18 | §3.6 折叠/提升/降合/合并 + 重构日志 | ✅ 提升/降合/折叠/批量（`ops.js:6009-6200`）+重构日志（`ops.js:7876`、`designer.py:2047 record_refactor`）；"合并两个统一体"无独立操作（降合近似） | ⚠️ |
| D-19 | §3.7 实时校验 + 一键修复安全项 | ⚠️ 实时 ✅（每次编辑后 `dsValidate()`，39 处调用点）+问题页定位；一键修复只有"环→插入延迟体"（`ops.js:3826`）与修复建议文案，**不是通用安全修复** | ⚠️ |
| D-20 | §3.8 测试面板 7 层 + tests/ 双向 | ❌ 无测试面板；底部"测试结果"页不存在；测试是全局 `unittest discover`（`run.py:505-553`、`ops.js:1881`） | ❌ |
| D-21 | §3.9 生成面板：7 目标 + 名称/大小/哈希/生成器版本 + 只读预览含 GENERATED 头 + 与上次哈希比对 | 🎭 面板存在（`ops.js:8409-8458`）但只有 2 个 option（`ui/index.html:499-505`），展示 sha256 前 16 位与字节数，**无生成器版本、无上次哈希比对、预览不可只读保护**（可复制/编辑） | 🎭 |
| D-22 | §3.10 审查模式三栏 + 通过/驳回/要求修改/指派 | ❌ 无审查模式、无 diff、无审批动作 | ❌ |
| D-23 | §3.11 发布向导 6 步 + 门禁未过红色阻断 + 版本标签/回滚点/审计 | 🎭 发布对话框只有 备注/操作人/发布/刷新/列表（`ui/index.html:482-495`）；无向导、无门禁、无回滚点；`run.py:2314` 无条件成功 | 🎭 |
| D-24 | §3.12 审计时间线（按时间轴/版本/人/动作过滤） | ❌ 无审计时间线页签（底部 10 页无此项），无审计数据 | ❌ |
| D-25 | §3.13 协作（评论/任务/变更集/锁定） | ❌ 全无 | ❌ |
| D-26 | §3.14 AI 面板 + 白名单工具可见 | ❌ 全无 | ❌ |
| D-27 | §5 UI 状态机与定义状态表对齐（Draft…Published 在 UI 可见） | ❌ UI 无状态字段（`designs` 只有自增版本号），无状态流转 | ❌ |
| D-28 | H1「不写代码不读 YAML 不开终端完成创建/修改/配置」 | 🎭 可拖卡填参（不需写代码），但"创建统一体"只能是既有类型；真正新增统一体必须改 Python（`config/graph.py` 工厂表） | 🎭 |
| D-29 | H2「五条创建路径」 | ✅ 见 D-13 | ✅ |
| D-30 | H3「四条修改路径」 | ⚠️ 见 D-14 | ⚠️ |
| D-31 | H4「11 模块开关可见可切，切换即改产物」 | ❌ 见 D-15 | ❌ |
| D-32 | H5「State Schema 可视化编辑 + 迁移向导」 | ❌ 见 D-16 | ❌ |
| D-33 | H6「订阅/产出/定时/Control 全部可视化可编辑」 | ⚠️ 前三 ✅，Control ❌ | ⚠️ |
| D-34 | H7「折叠/提升/降合/合并 + 重构留痕」 | ⚠️ 见 D-18 | ⚠️ |
| D-35 | H8「实时校验 + 底部问题面板可定位可修复」 | ✅ 自动校验+定位+建议（`ops.js:7051` 问题页、`3718/3826` 连线着色与环修复） | ✅ |
| D-36 | H9「一层编辑即校验，错误定位字段，安全修复一键」 | ⚠️ 校验是整图 POST 往返、错误定位到体/流级、非字段级；一键修复仅环 | ⚠️ |
| D-37 | H10「7 层测试面板，tests/ 双向」 | ❌ 见 D-20 | ❌ |
| D-38 | H11「生成面板 7 目标 + 哈希 + 只读预览」 | 🎭 见 D-21 | 🎭 |
| D-39 | H12「发布向导 + 门禁阻断 + 版本标签 + 回滚点」 | 🎭 见 D-23 | 🎭 |
| D-40 | H13「审计时间线可查每一次变更」 | ❌ 见 D-24 | ❌ |
| D-41 | H14「审查模式三栏 + 审批动作」 | ❌ 见 D-22 | ❌ |
| D-42 | H15「AI 面板建议/问题，白名单外不可执行」 | ❌ 见 D-26 | ❌ |
| D-43 | H16「协作评论/任务/变更集/锁定」 | ❌ 见 D-25 | ❌ |
| D-44 | H17「搜索/命令面板/快捷键覆盖全部操作」 | ⚠️ 单个快捷键很多（`ops.js:4255+` keymap）、命令面板 15 条（`ops.js:6699-6716`）；但只覆盖 设计/版本/布局/观测，**未覆盖测试/生成目标选择/审查/发布向导/审计** | ⚠️ |
| D-45 | H18「全局搜索可定位统一体/流/事件/问题/产物」 | ⚠️ 资源库搜索仅搜类型目录（`#ds-lib-search`）；无跨体/流/问题/产物全局搜索 | ⚠️ |
| D-46 | H19「画布支持网格/吸附/对齐/自动布局/小地图」 | ✅ 网格/吸附（`ui/index.html:372-375`）、小地图(377)、5 种布局（`ops.js:6707-6711`） | ✅ |
| D-47 | H20「画布 2 万统一体不卡」 | ⚠️ 未测；DOM 全量渲染（无虚拟化证据），风险高（`ui/ops.js` 无 windowing 代码） | ⚠️ |→ D-47 更正：doc D H20 实为状态栏条款（:309），无 2万/5000体要求；该项标"不适用/自定"——自定工程指标，不作为文档达标判据
| D-48 | H21「自动保存草稿；崩溃恢复」 | 🎭 "保存"= 把内存 DSL 写回 textarea 并置 dirty=false（`ops.js:6757-6766`），无服务端保存端点、无 localStorage 草稿（仅最近/收藏 `ops.js:4300-4315`）→ 刷新即全丢 | 🎭 |
| D-49 | H22「所有面板可折叠/拖拽/停靠；布局按用户保存」 | ❌ 左右栏固定、底部页签可切换但无拖拽/停靠/布局持久化（5 种"布局"是图的自动布局算法，不是面板布局） | ❌ |
| D-50 | H23「操作可撤销重做；会话内不丢」 | ⚠️ 撤销/重做 ✅（内存栈 `ops.js:2511,3918,3929`），刷新即丢（见 D-48） | ⚠️ |
| D-51 | H24「演示模式：可交互演示从定义到运行全链路」 | ❌ 无演示模式（顶栏"展示"是运行时大屏，非定义→发布演示）；且全链路（测试/审查/发布门禁）不存在 | ❌ |
| D-52 | H25「所有面板可折叠 + 拖拽布局 + 布局保存」 | ❌ 同 D-49 | ❌ |
| D-53 | §4.1-4.7 极简性（一屏完成/三步创建/零弹窗零跳转/键盘优先/即时反馈/可撤销/无嵌套超过两层） | ⚠️ 三步创建 ✅、键盘 ✅、即时反馈 ✅、可撤销 ✅；但有发布/生成/YAML 三个模态弹窗，且检查器 6 页 + 底部 10 页信息分层较深 | ⚠️ |
| D-54 | §7 一段话总结「人只做三件事：画、审、发」 | ❌ "审"与"发"无载体（无审查模式、无发布门禁） | ❌ |

---

## 🎭 表面实现清单（有形无神，按危害排序）

1. **M5 snapshot 开关**——`engine/core.py:279-294 _snapshot` 无条件遍历全部体；探针 `{snapshot:false}` 与默认落盘字节完全一致（`['sink','src']` 34 字节）。开关只在 `body.modules` 字典里留个 `False`。
2. **M7/M8/M10/M11 observe/view/persist/control 四个开关**——探针逐键关闭后 `body.state` 逐字节相同，唯一差异是 `body.modules` 镜像；`config/graph.py:161-162` 注释直言"四键编译生效…七键声明镜像…引擎零改动"。四个键在 `engine/`、`config/generate.py`、`run.py` 中无任何消费者。
3. **M2 produce 开关**——文档语义是"fn 返回空输出"（安全降级），代码是"清空产出声明"（`graph.py:235-237`），运行时 `_route_output` 直接抛 `ContractError`（`engine/core.py:268-277`）。开关把可运行图变成"配置通过、一跑就炸"的图。
4. **M4 children 开关**——`config/graph.py:208-209` 直接 `ConfigError("children 模块不支持关闭")`，`config/linter.py:864-874` 再判 lint error。文档说"关闭即无子体"，代码说"不许关"，方向相反。
5. **"无 UI 单文件脚本"**——`config/generate.py:58-111`：脚本 = `json.loads(DSL)` + `_find_root()` 找含 `run.py`/`engine/` 的仓库根（74-81）+ `from run import System`（91）。没有内联引擎、没有事件字典、没有定时注册表、没有 `load_config()`/`restore_snapshot_if_any()`（探针全 False）。测试自己承认：`tests/test_generate.py:126-144` 用 `cwd=ROOT` 运行并断言 `from run import System`。
6. **双编译目标 / M9 ui 开关**——两个目标都是整份 DSL 原样 dump（`generate.py:140` → `compile_view`），探针证明含 `view` 体时 `dash`/`designer`/`"view"` 在两份产物里都存在。所谓"目标差异"只是同一份 JSON 外面套不同外壳。
7. **`GENERATED_MARK` 头**——`config/generate.py:21` 是一句中文说明，不是 `GENERATED BY <generator> vX FROM <id>@<version>` + `hash:` 行；`tests/test_generate.py:104` 断言的正是这个假头。
8. **发布按钮**——`run.py:2314-2329` 无条件写新版本号；无 schema、无 linter、无哈希、无测试、无锁、无审计（`config/designer.py:1975-1982` 的 manifest 只有 6 个字段，连 `status` 都没有）。UI 的发布对话框（`ui/index.html:482-495`）只收集备注与操作人。
9. **回滚按钮**——`config/designer.py:2010-2029` 校验 digest 后把 `{dsl,manifest}` 返回给前端覆盖编辑器；不重新生成产物、不切运行图、不写审计。文档 A12 要"回滚后重新生成产物"。
10. **"保存工作台"命令**——`ui/ops.js:6757-6766` 只 `dsCommitText()` + `dsValidate()` + `DS.dirty=false`。无 `/api/designer/save` 路由，无 localStorage 草稿。刷新页面即全丢，"已保存"是假的。
11. **交付的"测试结果"页签**——底栏有"观测""编译产物"，但没有"测试结果"；`/api/tests` 跑的是仓库全局 `unittest discover`（`run.py:505-553`），任何设计都不影响测试内容，结果也不回写。
12. **`tests/test_generate.py:57 test_targets_are_exactly_two`**——把"只有 2 个目标"这一违约事实写成断言固化下来，形成"测试通过 ≠ 合规"的假绿。
13. **"删除检验"**——`tools/coupling_check.py:106-116` 只对 demo DSL 的固定顶层体做删除+跑帧，未接入任何门禁、不能对任意定义执行；UI 里的"删除检验"只是删卡片后自动 validate（`ops.js:6046-6048`）。
14. **`/api/control`**——`run.py:2105-2138` 是 HTTP 直改 `System` 字段，没有任何 `ControlEvent` 进入事件流，任何体都无法"拒绝 Control"（M11 无从生效）。
15. **"类型只读也够了"的身份页**——`ui/ops.js:5243-5264` 把类型/角色/父体全做成 `ds-insp-ro` 只读展示，`fn` 全仓无编辑入口（`ui/index.html:378` 自注"函数＝只读提示"），于是"创建统一体"退化为"给已有类型起名填参"。
16. **`/api/telemetry`**——`run.py:1789-1868` 直读引擎内部 + `hasattr` 鸭子类型取体内部字段（`1811-1819`），正是文档 A §5/§9.7 明令禁止的"第二数据通道"，却被当作观测能力的实现。

---

## 违背文档语义的项（代码不光缺，还与文档相反）

| 项 | 文档语义 | 代码事实 | 证据 |
|---|---|---|---|
| 1 | 统一体六项骨架含 version/contract/modules，模块是"体的组成" | `Body` 只有 7 字段，`modules` 是体上的一个 dict 镜像，`version`/`contract` 不存在 | `engine/body.py:18-24`、`config/graph.py:147-158,225` |
| 2 | M4「children 关闭 → 无子体」是合法配置 | 显式报错禁止关闭，linter 再判违规 | `config/graph.py:208-209`、`config/linter.py:864-874` |
| 3 | M2「produce 关闭 → fn 返回空输出」（安全降级） | 清空产出声明 → 运行期 `ContractError` 崩 | `config/graph.py:235-237`、`engine/core.py:268-277` |
| 4 | §3.2「零成本 = 编译期不生成，不是 if 判断」 | 7 个键连 if 判断都没有；只有 3 个键有编译期效果 | `config/graph.py:161-162,233-242`（注释自认） |
| 5 | §5.3「无 UI 单文件脚本：内联引擎/流/定时/事件字典」 | 产物 `from run import System`，必须在仓库根运行 | `config/generate.py:74-91`、`tests/test_generate.py:124,135` |
| 6 | §6.2 七个生成目标 | 只有 2 个，其余抛"未知生成目标" | `config/generate.py:22,125-150` |
| 7 | §6.4 头必须 `GENERATED BY … vX FROM …@version` + `hash:` | 头是一句中文提示，无生成器版本、无 hash 行 | `config/generate.py:21,25-35` |
| 8 | §4.1 API 强制乐观锁 + 四道门禁 + 审计 | publish 无条件成功，无 expectedVersion | `run.py:2314-2329`、`config/designer.py:1958-1992` |
| 9 | §8 六态状态机，转换只能经 API 且写审计 | 无 status 字段、无转换 API、无审计 | `config/designer.py:1975-1982` |
| 10 | A12「回滚 = 切回上一版定义 + 重新生成」 | 只返回 DSL 文本 | `config/designer.py:2010-2029` |
| 11 | A §9.7「没有第二套数据通道；没有外挂界面层」 | telemetry 直读引擎内部 + DOM 直读内存模型 | `run.py:1789-1868` |
| 12 | A §3–§5「设计器/校验器/编译器/看板/日志/动态图都是统一体，跑在同一引擎」 | 12 个逻辑体一个都不存在；它们是 Python 函数 + 浏览器脚本 | `grep` 无 `DesignerBody/ValidatorBody/CompilerBody/DashboardBody/LogBody/DynamicGraphBody` |
| 13 | C §2.1 定义含 `contract.fnRef`（函数引用可外部化） | DSL 无 `fn`/`fnRef` 字段，行为锁死在 91 个 Python 工厂 | `grep '"fn"' config/graph.py` 零命中、`config/graph.py:2350` |
| 14 | C §3.3 定义库按体分目录（`definitions/<ns>/<id>/`） | 只有整图快照 `designs/<N>.json` | `glob definitions/**` 零命中 |
| 15 | D §2 顶栏 7 段模式条 | 顶栏 6 个完全不同的功能（运行/设计/调试/回放/仿真/展示） | `ui/index.html:14-21` |
| 16 | D §3.3 模块页 11 开关 + "将从产物中移除"确认 | 无模块页；即便有，7 个键也不会改变产物 | `ui/index.html:402-409`、`grep '模块' ui/ops.js` 仅 4 处无关注释 |
| 17 | D H21「自动保存草稿；崩溃恢复」 | "保存"不落盘，刷新即丢 | `ui/ops.js:6757-6766` |
| 18 | D §2 状态栏含"无第二通道"指示 | 状态栏无此项，而 telemetry 恰是第二通道 | `ui/index.html:451-461` vs `run.py:1789-1868` |

---

## 修复优先级

### P0（不修则四份文档的核心命题不可能成立；按顺序做）

1. **把"平台"搬进引擎：实现 `designer`/`validator`/`compiler`/`problem_view` 等体，删掉平行实现。**
   做法：新增 `bodies/designer.py`（`DesignerBody`，state=`{model,view,history}`，`subscribe=[UserInputEvent,TimerEvent]`，`produce=[ModelChangedEvent]`）、`bodies/input_source.py`（`BodyUserInputSource`）、`bodies/validator.py`（`BodyValidator`，订阅 `ModelChangedEvent` 产 `ProblemEvent`）、`bodies/compiler.py`（`BodyCompiler`，订阅 `CompileRequestEvent` 产 `ExecutionPlanEvent`）；把 `config/designer.py` 的 `validate_design/compile_view` 改成这些体内部调用的纯函数；把 `ui/ops.js` 的 DOM 直改模型改为"POST `/api/events` 投 `UserInputEvent` → 轮询/SSE 消费 `RenderSnapshotEvent`"。验收：`curl /api/graph` 能看到 `designer` 体在 `body_table` 里，且删除 `ui/` 目录后服务仍能编译运行（A §9.11）。
2. **消灭第二数据通道。**
   做法：`run.py:1789-1868` 改为：新增 `bodies/monitor.py` 的 `MetricsBody`（订阅 `MetricEvent`），由引擎在 `_snapshot` 后发布 `MetricEvent`；`/api/telemetry` 只读该体产出的 `RenderSnapshotEvent` 落盘文件（或 `store` 中的 `metrics` 分片）。删除 `hasattr(body,"entity_summary"...)` 分支。验收：`grep -n "self.engine.iteration\|bus.watermarks()" run.py` 在 telemetry 路径上零命中。
3. **让 M1–M11 真正编译期生效（当前 3/11）。**
   做法：(a) 在 `config/graph.py` 的 `_apply_module_switches` 后加 `_prune_modules(body, flags)`：`snapshot:false` → `body.snapshot_parts = lambda s: {}` 且 `engine/core.py:_snapshot` 跳过空 parts；`persist:false` → 体上打 `body.persist=False`，`run.py:1218` 过滤；`observe:false` → 不注册指标发射器；`view/ui:false` → 生成期从 DSL 中删除该体（`generate.py` 增加 `filter_by_target(dsl, target)`）；`control:false` → 不注册控制处理器；`migration:false` + 有 `state.version` → 配置期报错。(b) 删除 `graph.py:208-209` 与 `linter.py:864-874` 的"禁止 children=off"，改为 `children:false` 时清空 `body.children` 并把子体状态并入父体 state。(c) `produce:false` 改为在 `fn` 外包一层 `lambda s,e: (s, [])`（与文档 M2 完全一致），而不是清空声明。验收：新增 `tests/test_modules_runtime.py`，对 11 个键各建一图，断言关闭后：产物文本不含该体/该 key、`store.ids()` 不含该体、`timer.registrations()` 为空、`body.state` 无该模块字段。
4. **补齐骨架三项：version / contract / modules 进 `Body`，并把 `fn` 提到数据层。**
   做法：`engine/body.py` 增字段 `role: str`、`version: str`、`contract: dict`（`{signature, lifecycle, fnRef}`）、`modules: dict`；`config/graph.py:147-158` 写入 `node["version"]`（缺省 `"1"`）；**新增 DSL `fn` 支持**：`{"fn": {"ref": "bodies.signals:my_fn"}}` 或 `{"fn": {"expr": "..."}}`，在 `_factory_*` 之后覆盖 `body.fn`，让"新统一体"无需改 Python。验收：写一份只含 `fn.ref` 指向新函数文件的 DSL，能编译并运行（这是 C-1/C-27/D-2 共同的前置）。
5. **生成管线重做：7 目标 + 真自包含 + 真哈希头 + 落盘 + 一致性校验。**
   做法：(a) `config/generate.py` 扩 `TARGETS` 到 7 个，`sdk-skeleton` 输出 `fn` 存根/state 类型/模块声明，`test-stub` 输出契约测试骨架，`docs` 输出 markdown，`library` 输出可 import 模块，`ui-package` 输出 `index.html+js` 打包（按模块过滤体）。(b) `headless-script` 真正的内联：把 `engine/core.py`+`bus.py`+`timer.py`+`store.py` 源码字符串拼进产物，事件字典与 `timer_registrations` 以字面量内联，`main` 段实现 `load_config()`/`restore_snapshot_if_any()`/`engine.run()`（照 B §5.5 骨架），删除 `from run import System` 与 `_find_root`。(c) 头改成 `GENERATED BY <gen> vX FROM <id>@<version>` + `// hash: <sha256>`（按 C §6.4 四行）。(d) `generate_artifact` 落盘到 `artifacts/<id>/<version>/<target>`，写 `manifest.json` 记录 hash/generator version。(e) 新增 `tools/verify_artifacts.py`：重生成→比 hash，作为 `run.py --verify` 与 CI 入口。验收：`tests/test_generate.py:57` 改为 `assertEqual(7, len(TARGETS))`，并新增"在空临时目录（无 run.py）运行 headless 产物"的测试。
6. **发布/回滚/状态机/审计闭环。**
   做法：`config/designer.py` 增 `DefinitionStore`：`designs/<id>/definition.json`（含 `id/version/status/contract/state/modules/tests/targets`）+ `CHANGELOG`；`publish_definition(dsl, expected_version)` 依次跑 `assert_types` → `lint_graph` → `generate_all` + `verify hash` → `run_tests(definition)` → 写 `status=Published` + `audit.jsonl`；新增路由 `/api/definitions/{id}` 7 个动作（create/update/delete/validate/test/generate/publish）+ `If-Match: <version>` 乐观锁；`rollback` 改为"切回上一版 definition → 重新生成 → 新版本 Published → 写审计"。验收：构造一份 lint 有错的 DSL，`POST /api/definitions/x/publish` 必须 409/422 且 `designs/x/` 无新版本文件；`audit.jsonl` 有 6 条状态转换记录。

### P1（补齐人类入口与验收项）

7. **顶栏 7 段模式条 + 状态栏 7 项**：改 `ui/index.html:14-21` 为 `设计/校验/测试/生成/审查/发布/观测`（运行/调试/回放并入观测页的二级 tab），`451-461` 增加 `引擎不变|定时器唯一|无第二通道|校验|测试|生成哈希|发布状态` 7 个指示，数据从新 API `/api/status` 取（全部来自事件落盘，不直读引擎）。
8. **检查器增"模块"页**：`ui/index.html:402-409` 加第 7 个 tab；`ui/ops.js` 新增 `dsInspModulesHtml`：11 个 checkbox + 依赖图提示（复用 `config/linter.py:_MODULE_DEPENDS` 的完整化版本）+ 关闭时弹"将从产物中移除 X 行/该体不进入 UI 包"确认，提交走 `PATCH /api/definitions/{id}`。
9. **State Schema 编辑器 + 迁移向导**：`ops.js:5410-5463` 从只读改为可编辑字段表（name/type/default/schemaVersion），迁移向导三栏（旧 schema→迁移脚本→新 schema）+ 回放测试按钮，落 `definitions/<id>/migrations/`。
10. **测试面板 7 层 + tests/ 双向**：底部新增"测试结果"页；后端 `run.py:505-553` 改为 `test_definition(id, suites)`，跑 `definitions/<id>/tests/` 下 7 类文件，结果写 `results.json` 并进注册表；UI 支持"从面板生成测试文件→写回 tests/"。
11. **审查模式 + 定义 diff + 审计时间线 + 协作**：新增 `/api/definitions/{id}/diff/{a}/{b}`（返回 definition diff + artifact diff）、`/api/audit?definition=`、`/api/comments`；UI 底部加"定义 diff/审计时间线/协作评论"三页，顶栏"审查"为三栏视图（左=定义 diff、中=产物 diff、右=测试结果 + 通过/驳回/要求修改/指派）。
12. **AI 面板 + 网关**：新增 `AiGatewayBody`（白名单 11 工具，`patch` 语义、乐观锁、自动跑四道门禁、产出修改报告），UI 左栏加 AI 面板（建议/问题两段），所有 AI 动作必须显示"定义 diff + 生成 diff + 测试结果 + 风险标记"。
13. **草稿持久化**：`ui/ops.js` 增加每 2s `localStorage.setItem("ds.draft", JSON.stringify(dsl))` + 启动恢复提示；或按文档 A §3.1 让 `designer` 体注册 30s autosave Timer，把草稿写 `drafts/<id>.json`。
14. **CI 与钩子**：加 `.github/workflows/audit.yml`（`python -m unittest` + `python tools/verify_artifacts.py`）、`.pre-commit-config.yaml`（对 `artifacts/**` 重生成比对 + 拒收手改），并在 `README` 写明"改生成物唯一正确做法：改定义重生成"。
15. **linter 补齐 10 条模块依赖规则**（`config/linter.py:802` 由 4 条扩到 10 条，含 `children开→须有 children 声明`、`snapshot开→须有 state.schema`、`migration开→须有 state.version+迁移声明`、`produce关→下游不得订阅该体产出`），并给每条规则写反例测试。

### P2（打磨与真实性校验）

16. **删掉或兑现所有"表面"入口**：`run.py:2347-2349` 注释改为实际能力；`generated` 面板加"生成器版本 + 与上次哈希比对 + 只读预览"（`ops.js:8409-8458`）；命令面板补测试/审查/发布向导/审计条目（`ops.js:6699-6716`）。
17. **快照哈希**：`run.py:1241-1254` 的 `meta.json` 增加每分片 `sha256` 与总 `digest`，`restore_snapshots` 恢复前逐片校验，不一致明确报错（当前只校验体集合与文件存在，`1287-1300`）。
18. **快照树形化**：`engine/store.py` 从平铺 `body_id→bytes` 改为按父子路径建树节点（`sdk/composite.py:204-211` 已按 `child.id` 拍平），提供 `snapshot_tree()` 返回节点树，供"快照差异"页按子树对比。
19. **H20 性能**：画布加视口裁剪/虚拟化（只渲染可视区卡片 + 边），用 `requestAnimationFrame` 批量重绘；补一个 5000 体压测脚本记录 FPS。
20. **面板拖拽/停靠/布局持久化**（H22/H25）：左右栏与底栏改成可拖动分隔条 + 停靠区，布局存 `localStorage` + 服务端 `layout.json`；与现有 5 种"图布局"命令区分命名。
21. **删除检验产品化**：把 `tools/coupling_check.py` 泛化为 `check_deletion(definition_id, all_ids)`，接入发布门禁（C §5.1 第 8 层）并出现在审查模式右栏。
22. **测试套件诚实化**：`tests/test_generate.py:57` 改名/改断言为 7 目标；`:126` 的 "runs_standalone" 改为在 `TemporaryDirectory` 且 `cwd=tmp`、无仓库路径的环境下运行，否则该测试应改名 `test_headless_script_runs_inside_repo`。

---

### 附：本次审核的实证清单（只读探针，未修改任何文件）

- `modules:{produce:false}` → `ContractError 统一体 src 产出的事件 kind=demo.mapped 不匹配任何产出流 schema`
- `modules:{snapshot:false}` 与 `{snapshot:false,persist:false}` → `store` 仍为 `['sink','src']` 34 字节（与默认一致）
- `modules:{observe,view,ui,persist,control}={false}` → `body.state` 逐字节相同，仅 `body.modules` 镜像不同
- `modules:{children:false}` → `ConfigError children 模块不支持关闭（子体即复合体本身，统一体 src）`
- `modules:{timers:false}` → `timer_specs=[]`、`registrations=[]`（唯一真实效果）
- `generate_artifact(dsl,"headless-script")` 两次同 `sha256 df2b73bdc744665b…`，40428 字节；标记 `load_config`/`restore_snapshot_if_any`/`GENERATED BY`/`hash:`/`class Engine`/`def _compile`/`snapshot_tree`/`TimerRegistry` 全部 False
- `execution-plan` 149791 字节、同源同哈希；`ui-package`/`sdk-skeleton`/`library`/`test-stub`/`docs` → `ValueError 未知生成目标`
- 含 `view` 体（`dash`/`designer`）的 DSL：`headless-script` 与 `execution-plan` 产物中 `dash`/`designer`/`"view"` 均存在（无按开关裁剪）
- `BUSINESS_DSL`：91 个统一体、0 个 `view` 体；`"view"` 已注册为 DSL 类型（`config/graph.py:2350`）
- 负证据：无 `definitions/` 目录、无 `.github`/CI、无 pre-commit；无 `RenderSnapshotEvent`/`ModelChangedEvent`/`ProblemEvent`/`MetricEvent`/`UserInputEvent`/`ControlEvent`；无 `expectedVersion`（定义级）；`grep '"fn"' config/graph.py` 零命中；`RegistryBody/ValidatorBody/TesterBody/GeneratorBody/GateBody/AuditBody/AiGatewayBody/ProblemViewBody/DefinitionBrowserBody` 代码零命中

---

### 附：四份文档分级计数

| 文档 | ✅ | ⚠️ | ❌ | 🎭 | 条款数 |
|---|---|---|---|---|---|
| A（v3.0） | 1 | 9 | 10 | 0 | 20 |
| B（v4.0） | 6 | 11 | 6 | 9 | 32 |
| C（v5.0） | 1 | 7 | 19 | 8 | 35 |
| D（v6.0） | 4 | 16 | 21 | 13 | 54 |
| 合计 | 12 | 43 | 56 | 30 | 141 |
