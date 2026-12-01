# close-audit-gaps-v3-6 · 任务清单 v6

依据 spec.md v6（第五轮放行条件 **P13'–P14'** + 必修 MF-R5-1 落实；P9'、P11' 与 MF-R4-1～7 已经第五轮确认落地（11 项复核 9 项），本版不回退；P10'/P12' 的 v5 版由 P14'/P13' 修正）。每项验收"命令+期望输出"在 checklist.md（全部 Git Bash 实跑）。依赖：0 前置；2←1；3←2；4←3 且 4←2；5←1；6.1–6.8∥1、6.9 在 Task 1/2 验收后；7-14←4/5/6；15-21←14；22←全部。

## Task 0｜基线提交 + golden 采集（G7/P7）
- [x] 0.1 `git add -A && git commit -m "audit baseline"`（Git Bash）；记录提交哈希与 `git status --porcelain` 清空证据。**探测脚本一律放仓库外**；仓库内临时脚本先入 `.gitignore` 再 `git add -A`（MF-R3-6）。**生成物入库声明**：`artifacts/` 随基线入库（可复现）；git diff 判据仅作用于 `engine/` 及声明路径，artifacts diff 永不作判据。
- [x] 0.2 记录基线：HEAD 哈希、`def test_` 计数（**缩进方法**，实测命令见 checklist 0.2 → 1503）、`git diff --quiet HEAD -- engine/ sdk/` 退出码 0。
- [x] 0.3 **golden 采集（6.4 只对此文件比对）**：基线提交后、动代码前，同一张图采集 `evidence/golden/telemetry-baseline.json`（`/api/telemetry`）与 `evidence/golden/graph-baseline.json`（`/api/graph`）并提交；验证其提交时间早于所有实现提交。
- [x] 0.4 **创建后继 spec（P11'/R4-B3）**：新建 `.trae/specs/deferred-h10-h23/spec.md`——抄入 spec §10 七行欠账表（含处置列）+ 与本规格的接口约束（不得回退九体/单一通道/引擎零改动/冻结 `ui/app.js`）+ 条目编号规则（沿用 H 编号递增）；`git add .trae/specs/deferred-h10-h23 && git commit -m "deferred spec h10-h23"`。22.1 的存在性判据以本任务为**唯一生产者**（Task 22 只读复核，无创建动作）。

## Task 1｜P0-4 六项骨架 + fn（MF-20/21）
- [x] 1.1 单一漏斗：`ensure_skeleton(body)` 只在 `_CompileContext.build`（`config/graph.py:2450-2472`）构造后调用；幂等默认**六项**：`role`←`dsl_role`、`version`←定义语义化版本（doc C §2.1:47；DSL `version` 值，缺省 `"1.0.0"`）、`schemaVersion`←定义元模型版本（doc C §2.1:48；缺省 `"1"`）、`contract`=`{"signature","lifecycle","fnRef"}`（doc C §2.1:51-54）、`modules`=`{k:True for k in MODULE_KEYS}`、`fn`（`ref/expr`）。**不造 `definitionVersion`**（与 doc C §2.1:47-48 相反，R3-B3.2 作废）；体级状态版本用 `state.version`（doc C:59）。
- [x] 1.2 禁 `dataclasses.asdict/replace` 传播骨架（实例属性）；引擎门（P5/R2-M2）：`git diff HEAD -- engine/ | grep -c '^@@'` → **0**（验收时点引擎无 hunk；"零改动"实质=无模块语义分支，非字节不变）。
- [x] 1.3 全量断言：仓库内**每一份** DSL（`config/*.json`、designs、测试内联图、`expand=True` 展开图、复合体子体递归）逐个断言六项齐全。
- [x] 1.4 DSL `fn.ref`（`module:attr`，importlib，失败→ConfigError 含体 id）/`fn.expr`（compile 表达式，vars `state/events/e`；tuple→(state,out_events) 否则 (result,[])）；`contract.fnRef` 与 `fn.ref` 同源。
- [x] 1.5 `_body_dict` 暴露 role/version/schemaVersion/contract/modules/fn——**`_body_dict` 在 `config/graph.py:2722`**（被 `dsl_to_dict` :2773 用于 `/api/graph.design`，递归子体 :2749），不是 `run.py` 方法（R3-B3.1）。

## Task 2｜P0-3 M1–M11 真实生效（MF-2/5/6/8）
- [x] 2.1 M1 `subscribe=off`：订阅表条目数 0；M2 `produce=off`：编译期清空产出声明（下游收到 0 事件；删运行期 ContractError 路径）。
- [x] 2.2 M3 `timers=off`：定时注册空、堆不含该体；M4 `children=off`：子体数 0，**合法**（删 `config/graph.py:208-209` ConfigError 与 `config/linter.py:864-874`）。
- [x] 2.3 M5 `snapshot=off`（**零引擎改动**）：编译期置空 `snapshot_parts`（与 `graph.py:238-242` 同构）；`engine/core.py:279-294` 对空 parts 天然零写入；`run.py:1218` persist 按体过滤；`generate.py` execution-plan 快照 slot 按开关剔除；`store.ids()` 不含该体；恢复路径明确提示"该体不参与快照，恢复后状态为初值"（消除 `run.py:1301-1304` 静默副作用）；引擎门 `git diff HEAD -- engine/ | grep -c '^@@'` → 0。
- [x] 2.4 M6 `migration=off`：配置期 ConfigError。
- [x] 2.5 M10 `persist=off`：不落盘（文件不存在）。
- [x] 2.6 M11：**2.6a** 新建 `ControlEvent`（`{target, action: enable|disable|hot_update, payload, expectedVersion}`），DSL 事件类型+流契约，`/api/control`（`run.py:2105-2138`）改投事件、不再直改 System 字段——**AST 断言（MF-R3-2）**：`/api/control` 分支无对 `self.paused/self.interval/self.window/…` 的 Assign **或 Read**；响应中的 `iteration` 改读 MonitorBody（spec §1.4 第 12 行）；**行为断言**：`POST /api/control{"action":"disable"}` 后该体 state/订阅变化可在 MonitorBody `control_events` 计数中观察；**2.6b** `control=off` 既收不到 ControlEvent 也不被禁用/热更新（投事件后 state/订阅不变）。
- [x] 2.7 M7 `observe=off`：**`sys.metrics` 中 `source==<body_id>` 条目数 0**；observe=on 时该计数 >0（doc B §3.3:173 正反两面；P2 措辞统一）。
- [x] 2.8 M8 `view=off`：不产出 RenderSnapshotEvent、UI 无渲染项；M9 `ui=off`：从 ui-package 产物剔除、headless-script 保留（`config/generate.py:22`）。
- [x] 2.9 十一键单键可观测效果表测试（M1 订阅表条目数/M2 下游 0/M3 堆大小/M4 子体数/M5 store.ids/M6 ConfigError/M7 `source==<body_id>` 计数/M8 RenderSnapshot 计数/M9 产物文本/M10 文件不存在/M11 ControlEvent 计数）。
- [x] 2.10 十四组合参数化测试（doc B §4:178-193，未列出键按关闭处理）。
- [x] 2.11 `config/linter.py` 依赖规则扩为**十行表（P5/R2-M5，逐条枚举）**，每条带反例测试：

| # | 规则名 | 判据 | 触发反例 | doc 行号 |
|---|---|---|---|---|
| 1 | produce-off-allowed | `produce=off` 单独出现不报错（纯消费统一体） | lint 对纯 produce-off 体报错 → 违规 | B:165 |
| 2 | subscribe-off-allowed | `subscribe=off` 单独不报错（靠 timers/被动） | 对 subscribe-off 体报错 → 违规 | B:166 |
| 3 | inner-child-allowed | `subscribe=off 且 timers=off` 不报错（内聚子体） | 对该组合报错 → 违规 | B:167 |
| 4 | children-declared | `children=on` → 必须有子体声明，子体同守则 | children=on 无 children 声明 → 报错 | B:168 |
| 5 | view-produces | `view=on` → `produce=on`（视图要产出渲染快照） | view=on,produce=off → 报错 | B:169 |
| 6 | ui-needs-view | `ui=on` → `view=on`（UI 需要渲染快照） | ui=on,view=off → 报错 | B:170 |
| 7 | snapshot-schema | `snapshot=on` → 必须有 state schema（或显式空 schema） | snapshot=on 无 schema → 报错 | B:171 |
| 8 | migration-declared | `migration=on` → 必须有 version 与迁移声明 | migration=on 无声明 → 报错 | B:172 |
| 9 | observe-produces | `observe=on` → `produce=on`（指标是事件） | observe=on,produce=off → 报错 | B:173 |
| 10 | control-subscribes | `control=on` → `subscribe=on`（Control 是事件） | control=on,subscribe=off → 报错 | B:174 |

**实现方式备注（MF-R3-8）**：#5/#6/#9/#10 进 `_MODULE_DEPENDS`（`config/linter.py:802` 现有 4 条）；**#4/#7/#8 走结构断言**（children 声明存在性、state schema 存在性、migration 声明存在性），**不进 `_MODULE_DEPENDS`**——实现者不要去找不存在的键；#1/#2/#3 为负向规则（允许项不报错，用反例守护）。
- [x] 2.12 回归：全量 `python -m unittest discover -s tests`；新增 `tests/test_modules_runtime.py`。

## Task 3｜P0-5 七生成目标（MF-9/15/16/23）
- [x] 3.1 TARGETS 2→7（`config/generate.py:22`）：sdk-skeleton/library/headless-script/ui-package/execution-plan/test-stub/docs；名称集合断言。
- [x] 3.2 产物头四行原文（doc C §6.4:253-257）：`// GENERATED - DO NOT EDIT` / `// source: <definition-id>@<version>` / `// generator: <name> vX` / `// hash: <sha256>`。
- [x] 3.3 逐目标内容断言（MF-15 全表）：sdk-skeleton（六项骨架/fn 存根/模块声明/state 类型）；library（可 import、`__all__`、体函数可调用）；ui-package（index.html+JS 入口+RenderSnapshotEvent 契约说明）；execution-plan（四段：扁平体表/订阅表/定时注册/快照 slot）；test-stub（unittest 可发现并 skip）；docs（定义文档+schema 文档两节）；headless-script（**空目录运行**+内联断言 `load_config`/`restore_snapshot_if_any`/`class Engine`/`TimerRegistry`/事件字典字面量/流契约字面量+反向断言 `from run import System` 0/`_find_root` 0/无绝对路径/无 `os.getcwd`）。
- [x] 3.4 产物落盘 `artifacts/<id>/<version>/<target>/` + manifest（与 4.6 一致，禁止双写者）。
- [x] 3.5 `tests/test_generate.py` 改写（MF-23）：`:57`→`assertEqual(7, len(TARGETS))`+名称集合；`:119-124` `assertIn("from run import System")`→`assertNotIn(...)`+`assertIn("// GENERATED - DO NOT EDIT", …)`；`:126-144` standalone→`TemporaryDirectory`+`cwd=tmp`+无 PYTHONPATH；现"仓库内跑"测试重命名 `test_headless_script_runs_inside_repo`（保留）。
- [x] 3.6 GeneratorBody 落地（ArtifactEvent 含哈希，doc C §6.3:244-249）。
- [x] 3.7 两目标互操作（doc B §5.4:241-242）：①ui-package 快照→headless 恢复 digest 一致（双向）②headless 事件被 ui-package 看板体消费（同一流契约/同一 kind），断言看板 state 计数。
- [x] 3.8 删 `run.py:2348-2349` 注释谎言（生成入口唯一化）。

## Task 4｜P0-6 生命周期（载体=体；MF-10/11/12/19/24；依赖 T3、T2）
- [x] 4.1 定义库全字段+目录树（doc C §2.1:43-90 / §2.3:101-109；JSON 等价+偏离声明 spec §9）。**字段语义按 doc C §2.1:47-48**：`version`=定义语义化版本、`schemaVersion`=定义元模型版本。
- [x] 4.2 四门禁以 **GateBody** 实现（subscribe: GateRequestEvent / produce: GateResultEvent）；semver 校验+破坏性变更检测（流契约/state schema/定时变更→强制主版本+存在迁移脚本，否则阻断）。
- [x] 4.3 六态状态机（doc C §8:325-334）：进入条件逐一门禁；非法跳转（Draft→Published、Validated→Tested）拒绝且审计留痕；Archived 软删除可恢复（doc C §4.1:156）。
- [x] 4.4 **RegistryBody**（定义库唯一写者；测试结果回写 doc C §5.2:206）+ **AuditBody**（订阅全部变更事件，produce: AuditRecordEvent，audit.jsonl 落盘）。
- [x] 4.5 expectedVersion 乐观锁；禁止旁路（源码扫描：除 DefinitionStore 外无第二处写 `definitions/`；无 CLI-only 入口 doc D H2:291）。**链路表（P6/R2-M3；doc C §4.1:153-160 七函数、§4.2:170-179 四入口同一管线——标题号更正 R3 §6）**：

| UI 动作 | 事件 kind | 处理体 | doc C §4.1 函数 |
|---|---|---|---|
| 新建定义 | create_definition | RegistryBody | `createDefinition(def)` |
| 画布/检查器修改 | patch_definition | RegistryBody | `updateDefinition(id, patch, expectedVersion)` |
| 删除/归档 | archive_definition | RegistryBody | `deleteDefinition(id, expectedVersion)`（软删除先归档） |
| 校验请求 | validate | ValidatorBody | `validateDefinition(id)` |
| 测试请求 | run_tests | TesterBody | `testDefinition(id, suites)` |
| 生成请求 | generate | GeneratorBody | `generateArtifacts(id, targets)` |
| 发布请求 | publish | GateBody | `publishDefinition(id, releaseMeta)` |

（`PATCH /api/definitions/{id}` ≡ `kind=patch_definition` 的传输别名：同 expectedVersion、同审计；HTTP 层不得直通 store。CLI/AI/API-外部一律走七函数，无旁路。）
- [x] 4.6 七层存储路径表（doc C §3.3:139-147）+ 旧 `artifacts/designs/*.json` 迁移入 `definitions/` + 禁止双写者。
- [x] 4.7 回归：生命周期相关全量测试。

## Task 5｜P0-1 平台交互体（六体；MF-19；依赖 T1）
- [x] 5.1 designer/input_source/validator/compiler/renderer/problem_view 六体（`/api/graph` 可见 designer；删 `ui/` 后系统仍可运行——python 脚本 rename 两次、try/finally 还原）。
- [x] 5.2 designer 体契约写死两条 timer：`(designer, autosave, 30s, end_time)`、`(designer, autovalidate, 2s, end_time)`（doc A §3.1:108-110）；唯一堆（§9.12:306）。
- [x] 5.3 `config/designer.py` 保留纯函数（`validate_design`/`compile_view`/`eval_expression`）供体调用，不再承载发布逻辑。

## Task 5.5｜UI 纯渲染化（MF-3/B2）
- [x] 5.5.1 ops.js 一切编辑动作改 `POST /api/designer/event`（UserInputEvent 信封 `{kind,target,payload,seq}`）；本地只留纯视图（缩放/框选/临时拖影）；模型+撤销栈移入 designer 体 state（state = model+view+history，doc A §3.1:98-100）。
- [x] 5.5.2 画布/检查器/问题面板**只由** `GET /api/designer/render` 的 RenderSnapshotEvent 重建。
- [x] 5.5.3 四条机器验收：①curl 注入"新增体"事件→render 出现该体；②**500 负例（P6/R2-M4）**：`/api/designer/event` 桩返回 500 时界面不得出现该改动 + 无头浏览器 `Object.keys(window.DS)` 不含 `model/nodes/edges/undo/redo`（仅允许缩放/平移/网格/吸附/选区/临时层类键；`grep -n "dsCommitText(" ui/ops.js` 降为辅助）；③刷新后模型仍在（后端 state，非 localStorage）；④删 `ui/` 后 `python -c "import run"` 与 `/api/graph` 正常。
- [x] 5.5.4 localStorage 不得作模型真相（仅 designer 体 state 落盘副本的额外保险）。

## Task 6｜P0-2 单一数据通道（R1；6.1–6.8 ∥ Task 1；6.9 在 Task 1/2 验收后）
**触碰面（R3-B5 + R4-B2 + P14'）**：spec §1.4 表 12 个端点/视图方法体 + `pump` 一处删除（`run.py:722`）+ `config/graph.py` 的 `INTERNAL_STREAMS` 定义与 `dsl_to_dict` 过滤 + `config/linter.py::_check_l7` + `config/designer.py::compile_view`（四处过滤）+ `tests/test_m6.py` 三断言（6.10③）+ `tests/test_designer.py` 四处断言改写（6.10④，:1007/:1032-1039/:1040-1048/:1164-1166——P14'）+ 新增文件；**禁改**：装配白名单 10 方法（spec §1.5）、`_run_once_demo`、`_body_dict`（`config/graph.py:2722`）。
- [x] 6.1 MonitorBody（`bodies/monitor.py`）订阅 `sys.metrics` 聚合（骨架由 Task 1 `ensure_skeleton` 注入，不手写）。
- [x] 6.2 `/api/telemetry` 只读 MonitorBody state（直读四列表 spec §1.4 逐点替换）。
- [x] 6.3 **12 个端点/视图方法改造（spec §1.4 全表 12 行，与表一一对应）**：#1 telemetry（含 1799/1807-1822）并 R1+MonitorBody；#2 `_monitor_metrics` 并入后**删除**；#3 `_archive_replay` **删除**（`data.market_source` 增发 `SourceProgressEvent{index,…}`，ReplayBody 订阅承接归档；删 `run.py:722` 调用点与 1358-1383）；#4 `_stream_views` 改读 DSL 声明+MonitorBody stream 表（端点 `/api/graph`）；#5 `_five_segment_view` 同上（消费端 `_body_view` 1629→`/api/graph`）；#6 `data_source` → `SourceSummaryEvent{stats, meta 四字段}`，消费者 `/api/telemetry.data_source`（1860）与 `_backtest`（1452）改读 MonitorBody；#7 `_metrics_stats` → `MetricEvent{source:"metrics.performance"}`；#8 `graph()` 卡片集合 = 编译期 bodies ∪ 守卫包装体（装配侧对象，`run.py:347-348` 创建；等价于现运行体表排除 `sys.timer.control`；故障注入态 `fn_lines/families` 取守卫包装体字段，不改丢守卫视图——MF-R4-7）、`graph_version` 取 MonitorBody（1747）；#9 `_body_view` **保留 `body.stats()`**（体 state 只读投影，doc A §9.7；`run.py:1627` 是 `/api/graph.bodies[].stats` 唯一来源，冻结 UI stats 块/关注度/热点层依赖——P9'/R4-B1），仅 1629 `_five_segment_view` 消费改读 MonitorBody；#10 `lag_view` 改读编译期数据+MonitorBody（1010）；#11 `replay_payload` 的 `digest` 取 MonitorBody（1451，spec §1.2 digest=最近一次快照摘要）；#12 `_api` 的 `iteration` 取 MonitorBody、流 stats 改读 MonitorBody stream 表（2129/2145，MF-R3-2）。
- [x] 6.4 golden 对比（**三条断言，P12'/R4-B4 + P13'/R5-B5**）：**只对 Task 0.3 的 `evidence/golden/telemetry-baseline.json`**——(i) 键集合 `set(基线.keys()) ⊆ set(新.keys())` + 事前登记的新增键清单（基线 22 顶层键实测清单见 spec §1.6；**不写"9 组"**——MF-R4-1）；(ii) 基线每键 `type(新[k]) is type(基线[k])`（**数值键只比类型不比值**：`frames`（八键含 `deliveries/fn_ms/snapshot_bytes`）、`store_bytes`、`digest` 因 MonitorBody 投递/快照 part 必变且有真实 UI 消费者，不得删字段）；(iii) 列表仅两处逐元素（**稳定键比较，P13'/R5-B5**）：`watermarks` 逐元素——①十键键集与基线元素一致（十键=`StreamQueue.stats()` bus.py:84-97，P2'）；②稳定键（`stream/capacity/buffer/order/semantics`）值相等；③易变键（`depth/pushed/backpressure/dropped/watermark`）只比类型（五键每帧必变，值相等永不可满足）；`backtest.events`——非内部流**键集合**相等（流名单一致），值只比类型（int；`run.py:1865-1871` 全流 pushed 单调计数）；`frames`/`timer_log`/`audit.records`/`routes`/`recent_routes` 只断言「长度 > 0 且首元素键集与基线一致」。`sys.metrics` 不出现在 `watermarks` 与 `backtest.events`（`watermarks` 排除由引擎侧 `_publish_metrics` 自行完成，6.9③/MF-R4-6）；`source=="engine"` 条目存在且字段齐全、整条 `sys.metrics` 不进 telemetry 输出。
- [x] 6.5 AST 扫描（`tests/test_no_direct_engine_reads.py`，spec §1.5，P5'+P9'）：**12 项**禁用集全文件扫描（**例外语义**：体自身只读 API `body.stats()`/`body.meta` 不属于引擎内部、不在禁用集——P9'/R4-B1；禁用集语义 = 禁 `bus.*`/`store.*`/`timer.*`/`engine.*` 私有读取）；白名单按方法名列名——装配/注入/持久化/恢复 10 个（`_mount / register_timers / inject / submit_event / inject_order / _track_slots / inject_fault / persist_snapshots / restore_snapshots / expand_config`）+ 演示 `_run_once_demo`；12 个端点/视图方法在 6.3 改造后对禁用集 0 命中（端点方法与 spec §1.4 表一一对应，表改测试跟着改）。
- [x] 6.6 `tests/test_telemetry_channel.py`（MonitorBody 收指标→state 有指标+golden 子集断言）。
- [x] 6.7 指标通道裁决三处一致（spec §1/tasks 6.2→6.9/checklist Task 6）；并行约束自检：触碰面 = 6.3 十二方法 + `pump` 删除 + `config/graph.py` 的 `INTERNAL_STREAMS`/`dsl_to_dict` 过滤 + `config/linter.py::_check_l7` + `config/designer.py::compile_view` + `tests/test_m6.py` 三断言 + `tests/test_designer.py` 四处断言（:1007/:1032-1039/:1040-1048/:1164-1166——P14'）+ 新增文件；`_body_dict` 未改（`git diff HEAD -- config/graph.py | grep -E '^[+-].*_body_dict' | wc -l` → **0**——**数改动行不数上下文行**，MF-R4-2；R3-B3.1：`_body_dict` 在 config/graph.py，不在 run.py；`INTERNAL_STREAMS` 定义钉死在 `compile_graph` 函数定义前，远离 :2722/:2755 上下文窗）；合并后重跑 `tests/test_skeleton_fn.py`+`tests/test_telemetry_channel.py`。
- [x] 6.8 `MetricEvent.source` 语义四处统一（2.7/2.9/6.9/6.4，spec §1.2）。
- [x] 6.9 **R1 引擎块（单独时点，Task 1/2 验收后；P1'/P5'，按 spec §1.1）**：
  ①**注册**：`config/graph.py:2655`（`stream_map` 构造）之前向 streams 列表追加 `StreamSpec("sys.metrics", schema=frozenset({"Mtr"}), buffer=BUFFER_LATEST, capacity=64)`——必须在 `_validate_streams`（`graph.py:2474-2481`）之前，否则 MonitorBody 订阅被判未注册、编译失败；
  ②**参数传递**：`Engine.__init__(..., metrics_stream=None)`（`engine/core.py:30-62`）；`System._mount` 按"该图有无体订阅 `sys.metrics`"计算（读 `self.compiled.bodies` 编译期数据）：有 → `"sys.metrics"`，无 → `None`；引擎内唯一抑制 `if not self.metrics_stream: return`（单一口径；删"订阅表空不发"）；
  ③**位置写死（插入点钉死，MF-R4-3）**：`_publish_metrics` 紧跟 `iterate()`（`core.py:146-165`）定义、调用点放 `iterate` 尾部（`return frame` :165 前）；签名参数 `metrics_stream=None` 插 `timer=None`（:38）后、新属性 `self.metrics_stream`/`self._digest_cache` 紧随 `self.snapshot_every`（:43）后（不得插 `self._staged`（:48）后——裂 3 hunk；审核方仓库外模拟补丁实测按此 = 2 hunk：`@@ -36,11 +36,14 @@`、`@@ -162,8 +165,29 @@`）；`_publish_metrics` docstring 含「另向内部指标流发布自身计数（不读业务字段）」（MF-R4-4；不改 `core.py:1-4` 模块 docstring，否则破 2-hunk 门）；发布 `MetricEvent{source:"engine", 字段表 spec §1.2}`，`digest` 按 `_digest_cache`/`snapshot_every` 采样（缓存初始化并入 `__init__` hunk），`watermarks` 元素以 `self.metrics_stream` 名**自行排除该流自身**（MF-R4-6，不引入 config 依赖；MonitorBody 纯聚合）；
  ④**结构判据**：`git diff HEAD -- engine/` 仅 2 hunk 且均属 metrics 块（`__init__` 1 hunk + `_publish_metrics` 方法与 `iterate` 尾调用 1 hunk）；`grep -E "modules|observe|snapshot_off|persist|migration|control"` 对 diff → 0 命中；
  ⑤**回归拆 A/B**：(A) `tests/test_metrics_stream_absent.py`：**图内无体订阅 `sys.metrics`**（无 MonitorBody）→ 装配传 `None` → 跑 1 帧 → 退出码 0、无 KeyError、`/api/telemetry` 200、`watermarks` 与 `backtest.events` 均无 `sys.metrics`；(B) 裸 `Engine(...)` 不传 `metrics_stream` → 同上。前提写"图内无体订阅该流"（注册恒定，不写"图不含该流"）。
- [x] 6.10 **恒定注册副作用治理（P10'/R4-B2 + P14'/R5-B6 + MF-R5-1，方案 A/a）**：① `config/linter.py::_check_l7`（:521-533）跳过 `INTERNAL_STREAMS`（函数内惰性 `from config.graph import INTERNAL_STREAMS`；linter 现仅 import `sdk.composite`/`sdk.container`，无环）——消除内部流恒发 L7 warning 与 `hits` 噪音；② `config/designer.py::compile_view`（:1545）**四处过滤（P14' 方案 a）**：`subscription_table`（:1596）/`stream_contracts`（:1609）/`execution_plan.streams`（:1635）/`counts.streams`（:1643）——四处数字一致，外向输出与基线不可区分；③ `tests/test_m6.py` 三断言新期望写清：`:769` `warnings==1`、`:771` `["L7"]` **不变**（linter 跳过内部流后无新增），`:774` 改为**剔除 `INTERNAL_STREAMS` 后比较** `{"i.in","i.cross","i.out"}`（原精确集合含 `sys.metrics` 必红）；④ `tests/test_designer.py` 四处断言改写（**入触碰面，P14'/R5-B6**）：`:1007` 左侧剔除 `INTERNAL_STREAMS`；`:1032-1035`/`:1036-1039` 左侧剔除；`:1040-1048` 迭代源（`for spec in compiled.streams:`）与 `next(...)` 查找源剔除；`:1164-1166` 两侧均过滤后自然相等——五处既有断言全保绿（21.1 discover 全绿不再互斥）；⑤ checklist 6.10 探针：`/api/linter` 与 `POST /api/designer/compile`（**请求体钉死为不含 MonitorBody 的 DSL（如 `DEMO_DSL`）——MF-R5-1**）响应 0 次 `sys.metrics`；体契约 `subscribe/produce`（`_body_view` :1609、`compile_view` body_table :1574）与端口视图（`derive_in_ports`，`config/ports.py:2082-2114`）**如实显示** MonitorBody 内部流订阅（与 `TimerControlBody` 同一透明度，不过滤——MF-R5-1(a)）；22.2 补「MonitorBody 为基础设施体，不入九体清点」。

## Task 7｜P1-7 顶栏/状态栏
- [x] 7.1 `/api/status` 字段清单 + DOM 断言（模式条 7 段、状态栏 doc D H20:309 四项）。

## Task 8｜P1-8 检查器 +3 页（MF-14）
- [x] 8.1 身份页（id 只读/role/version/schemaVersion/contract.signature/contract.lifecycle 可编辑）；8.2 函数页（`fn.ref` 下拉取 fixtures、`fn.expr` 输入+语法即时校验+试跑）；8.3 模块页（M1–M11 开关表单）。
- [x] 8.4 提交走 `PATCH /api/definitions/{id}`（**传输别名**，tasks 4.5：≡ `kind=patch_definition`，同 expectedVersion/同审计，HTTP 层不直通 store）；验收：**不打开 DSL 文本框**新建 `fn.ref` 体并跑通。

## Task 9｜P1-9 Schema 编辑器 + 迁移向导（MF-11）
- [x] 9.1 三栏：旧 schema → 迁移脚本 → 新 schema。9.2 回放测试按钮：快照重放验证迁移幂等。

## Task 10｜P1-10 测试面板（MF-13；+H10）
- [x] 10.1 **8 层**（doc C §5.1:192-201：契约/快照/属性/模块/集成/回放/生成一致性/删除检验；含 Task 20 并集注明）。
- [x] 10.2 `results.json` 写回 RegistryBody 并作发布门禁输入（doc C §5.2:206）。
- [x] 10.3 TesterBody（doc C §5.3:211-216）。
- [x] 10.4 **H10**：测试失败详情四项（输入/期望/实际/diff，doc D H10:299）。

## Task 11｜P1-11 审查 + diff + 审计 + 协作（+H19）
- [x] 11.1 DefinitionBrowserBody（订阅注册表事件）+ AuditBody 落地（audit.jsonl）。
- [x] 11.2 风险标记/生成 diff（doc D H12:301）；审批四动作与指派（doc D §3.10）。
- [x] 11.3 **H19**：底部面板 8 类（doc D H19:308）。

## Task 12｜P1-12 AI 面板 + AiGatewayBody
- [x] 12.1 11 工具白名单枚举（doc C §7.1:267-278）＋§7.1:281-285 五禁负向边界断言（无第 12 工具、不写生成物、不改快照库、不绕校验发布、不碰引擎与注册表内部——仅经 API 面）。12.2 修改报告四项 + doc C §7.3 九机制全数（:301-309；读法 C 书面裁定——「五」为计数笔误）。
- [x] 12.7 **平台九体统一验收（P4'/R3-B3.3）**：`tests/test_platform_bodies.py` 五断言——①**十类注册**：九体类（doc C §9 平台组件）+ ReplayBody 全部在 `config/graph.py` `TYPE_FACTORIES` 注册（DSL 可编译）；②平台 DSL 编译后 `/api/graph` 含九 id（spec §3 表 id 列：`registry/validator/gate/audit/tester/generator/definition_browser/ai_gateway/problem_view`；`replay` 另注册）；③**③a** 九体 DSL `role` 字面值与 doc C §9:340-348 括号内原文逐字一致（九行可比；**只比角色文本，不比组件名**——doc C:346「问题面板」vs spec 表「问题视图」；role 字面值清单 = spec §3 表「DSL `role` 字面值」列，MF-R4-5）；**③b** 各体 `subscribe/produce` 与 spec §3 九体表自洽（doc C §9 无 subscribe/produce；`GateRequestEvent/GateResultEvent` 等标注"本规格定义"）；④六项骨架齐全（复用 tests/test_skeleton_fn.py 断言函数）；⑤端到端链 `DefinitionChanged→Registry→IndexUpdated→DefinitionBrowser`（state 计数断言）。`grep -rn "class X" bodies/` 降为辅助。

## Task 13｜P1-13 草稿持久化（MF-7）
- [x] 13.1 TimerEvent autosave 30s / autovalidate 2s（doc A §3.1:108-110）；唯一堆（§9.12:306）。13.2 验收：断开后 ≤30s 自动落草稿；timer_log 出现 `designer.autosave` 且堆唯一；localStorage 仅额外保险。

## Task 14｜P1-14 CI + 钩子
- [x] 14.1 钩子负例：手改产物→钩子拒绝（doc C §7.4:315）。

## Task 15｜P2-16 表面入口兑现（MF-22）
- [x] 15.1 删 `run.py:2348-2349` 注释谎言（若 3.8 未覆盖）。15.2 生成面板哈希只取 `/api/generate` 响应（含 `// hash:` 行）；前端禁自算；篡改产物末字节→比对变红。

## Task 16｜P2-17 快照哈希
- [x] 16.1 篡改负例：篡改即报错。

## Task 17｜P2-18 快照树
- [x] 17.1 按父子路径建树（`sdk/composite.py:204-211` 现拍平）；快照差异页按子树对比。

## Task 18｜P2-19 画布性能（自定工程指标）
- [ ] 18.1 压测目标保留，标注"自定性能目标，不作为文档达标判据"（D-47 更正）。

## Task 19｜P2-20 面板布局（doc D H22:311）
- [ ] 19.1 布局兑付 + DOM 断言。

## Task 20｜P2-21 删除检验（doc C §5.1:201）
- [ ] 20.1 删定义→其余仍生成/运行。

## Task 21｜P2-22 套件诚实化（MF-23）
- [ ] 21.1 按 3.5 改写后全量回归；"审查清单"不作判据。

## Task 22｜独立复审核验（MF-18；全新审核工程师，中性指令，只读）
- [ ] 22.1 文档条款级：141 条逐条 ✅/⚠️/❌，⚠️/❌ 引文档原文行号，不许"后续"；未覆盖项**直接引用 spec §10 欠账表**，并**检查后继 spec `.trae/specs/deferred-h10-h23/spec.md` 存在且含本表七行条目**（由 Task 0.4 创建——P11'/R4-B3；Task 22 只读复核，不创建，MF-R3-7）。
- [ ] 22.2 平台组件级：九体计数 9/9（以 `tests/test_platform_bodies.py` 五断言为准）；**MonitorBody 为基础设施体，不入九体清点**（MF-R5-1）。
- [ ] 22.3 硬门槛：**不得新增 🎭**，发现即不通过并回退。
