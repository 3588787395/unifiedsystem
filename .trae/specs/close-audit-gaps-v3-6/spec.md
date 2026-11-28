# close-audit-gaps-v3-6 · 修复规格 v6

修订依据：规格审核第一轮结论**不通过**（`spec-review-round1.md`，460 行 / 52,975 B / SHA256 `5D882C08…DEBF5EB`，与原件逐字节一致）→ 规格复审第二轮结论**不通过（窄口径）**（`spec-review-round2.md`，194 行 / 24,804 B / SHA256 `E83D477E…0107A02`，与原件逐字节一致）→ v3 → 规格复审第三轮结论**不通过（窄口径）**（`spec-review-round3.md`，307 行 / 28,869 B / SHA256 `F0F25B66…D1A571F`，与原件逐字节一致；判定：方向 7/7 对齐，阻断五组 B1–B5 全为"落点/判据/命令"级；审核方收回第二轮"283 行"指控——实测 460 行，`Get-Content`（PS 5.1 无 `-Encoding`）对无 BOM UTF-8 中文按 ANSI 解码吞换行所致）。v4 逐条落实其修订后放行条件 **P1'–P8'**（均阻断级；P6' 保持）与最小编辑清单 14 条、附带必改 MF-R3-1～9——第四轮确认 **8/8、14/14、9/9 全部落实**，v3 的 B1–B5 消除。→ 规格复审第四轮结论**不通过（窄口径）**（`spec-review-round4.md`，233 行 / 30,065 B / SHA256 `1A7B0D8B…17B20E5`，与原件逐字节一致；新阻断四组 B1–B4 全为"判据/触碰面落地副作用"级，放行条件收敛为 **P9'–P12'**，另 7 条必修 MF-R4-1～7）；v5 逐条落实第四轮放行条件 **P9'–P12'** 与 MF-R4-1～7——第五轮确认 11 项复核中 **9 项落地**（P9'、P11'、MF-R4-1～7），P10'/P12' 文本落地但验收设计自身矛盾 → 规格复审第五轮结论**不通过（窄口径）**（`spec-review-round5.md`，176 行 / 22,300 B / SHA256 `087b4916…FFAD132`，与原件逐字节一致；新阻断 **B5**：golden (iii)「逐键相等/元素相等」按字面对 `bus.py:84-97` 五个每帧必变键与 `run.py:1865-1871` 单调计数永不可满足；**B6**：designer 三表过滤打红 `tests/test_designer.py` 五处既有断言、`execution_plan.streams`（`config/designer.py:1635`）缺口、该测试不在触碰面无认领——两处均源自第四轮报告文本；放行条件 **P13' + P14'** + 必修 **MF-R5-1**）。本版 v6 逐条落实第五轮放行条件 **P13'–P14'** 与 MF-R5-1。未获审核工程师复核通过前禁止实施。

## 0 判据与基线

- 唯一判据（无红线豁免）：
  - A/v3.0 界面即统一体 `docs/deepseek_txt_20261123_361760.txt`
  - B/v4.0 完备性骨架与模块开关 `docs/deepseek_txt_20261123_100f4f.txt`
  - C/v5.0 生命周期/定义即数据 `docs/deepseek_txt_20261123_8c4c78.txt`
  - D/v6.0 人工界面完整度 `docs/deepseek_txt_20261123_2962bd.txt`
- 对照材料：独立审核报告 `.trae/specs/unified-body-platform-v3-6/independent-audit.md`（54,600 B，与原件逐字节一致，哈希已核）；规格审核三轮全文（本目录 `spec-review-round1.md`、`spec-review-round2.md`、`spec-review-round3.md`）。
- 基线事实：HEAD `ea778c6`；`tests/*.py`（50 文件）缩进 `def test_` 计数 **1503**（实测命令见 checklist 0.2）全绿；工作区对 HEAD 有 116 项历史未提交改动；`engine/` 与 `sdk/` 对 HEAD 干净。
- **Task 0（G7，前置，未完成不得动工）**：
  - 0.1 `git add -A && git commit -m "audit baseline"`（Git Bash）。**探测脚本一律放仓库外**（如本轮 `_probe_r3*.py` 均在 `F:\Downloads\allsystem\` 而非仓库内）；若实现期产生仓库内临时脚本，先写入 `.gitignore` 再 `git add -A`（MF-R3-6）。
  - **生成物入库声明（P7/R2-M8）**：选①——`artifacts/`（87 项）随基线入库以保证可复现；**所有 git diff 判据仅作用于 `engine/`（及明确声明的源码路径），`artifacts/` 的 diff 从不作为任何判据**；运行期再生成的 artifacts 脏状态不阻断验收，evidence 提交时随 `git add -A` 一并入库。
  - 0.3 **golden 采集（P7/R2-M8）**：基线提交后、动任何代码前，用同一张图采集 `evidence/golden/telemetry-baseline.json`（`/api/telemetry`）与 `evidence/golden/graph-baseline.json`（`/api/graph`）；6.4 的 golden 对比**只对这两个文件**；其提交时间必须早于所有实现提交（`git log --format=%ad -- evidence/golden/` 验证）。

## 1 指标通道裁决（B1/MF-1，R1 写死；P1'/P2'/P3' 全落实；三处一致）

采用 **R1**（准据 doc A §7.1:245、§7.1:249、doc B §2.3:121-127）：

### 1.1 流注册与引擎短路（P1'/R3-B1，取代"仅 DSL 声明"与 v3 的不可实现落点）

`sys.metrics` 当前全仓 **0 命中**（`engine/bus.py:128-130` push→`stream()`（:114）对未注册流名抛 KeyError），故：

1. **注册落点（恒定注册，且必须先过流校验）**：`config/graph.py:2655`（`stream_map = {spec.name: spec for spec in streams}`）**之前**，向 streams 列表追加 `StreamSpec("sys.metrics", schema=frozenset({"Mtr"}), buffer=BUFFER_LATEST, capacity=64)`（事件 kind `Mtr`=MetricEvent）。用真实签名：`StreamSpec` 字段为 `name/schema/key/order/buffer/semantics/capacity`（`engine/bus.py:24-37`），**无 `policy` 字段**；"最新"语义即 `buffer=BUFFER_LATEST`（`bus.py:56-59`）；`capacity` 定值 64。注册必须发生在 `_validate_streams`（`graph.py:2474-2481`）之前，否则 MonitorBody 对 `sys.metrics` 的订阅被判"订阅了未注册的流"→ 编译直接失败。**不写**"`_CompileContext.build` 收尾注册"（`build` 无 `bus`、逐体调用；v3 落点作废）。
2. **`metrics_stream` 由 `Engine.__init__(..., metrics_stream=None)` 参数传入**（`engine/core.py:30-62` 签名扩展）；`System._mount`（装配侧，白名单方法）按"**该图有无体订阅 `sys.metrics`**"计算：`"sys.metrics" if <self.compiled.bodies 中有体订阅该流> else None`（`self.compiled.bodies` 是编译期数据，不读引擎内部）。**删"编译产物写 engine 属性"**（`compile_graph` 返回 `CompiledGraph`，无 engine）。**单一抑制口径**：引擎内唯一判断 `if not self.metrics_stream: return`；删除"订阅表空不发"第二口径（其语义并入装配侧：订阅表为空 → 传 `None`）。
3. **引擎块位置写死（保 2 hunk；插入点钉死，MF-R4-3）**：`_publish_metrics` 必须紧跟 `iterate()`（`core.py:146-165`）定义、调用点放 `iterate` 尾部（`return frame` :165 之前）——与 `__init__` 改动合成 **2 个 hunk**；若把方法放到 `_tick`（:167）之后则为 3 hunk，判据失败。插入点（审核方仓库外模拟补丁实测 2 hunk 可达成）：签名参数 `metrics_stream=None` 插在 `timer=None`（:38）之后；新属性 `self.metrics_stream`/`self._digest_cache` 紧随 `self.snapshot_every`（:43）之后（**不得**插到 `self._staged`（:48）之后——间隔超 6 行裂成 3 hunk）。`_publish_metrics` docstring 含「另向内部指标流发布自身计数（不读业务字段）」（MF-R4-4：就近澄清模块 docstring `core.py:1-4`「只认识标准定时器流」的表述；**不改模块 docstring**——那会破 2-hunk 门）。
4. **回归测试拆两条（v3 的 ④ 前提被恒定注册破坏，作废）**：
   - (A) `tests/test_metrics_stream_absent.py`：构造**图内无体订阅 `sys.metrics`** 的图（如无 MonitorBody）→ 装配侧传 `None` → 跑 1 帧 → 退出码 0、无 KeyError、`/api/telemetry` 200、`watermarks` 与 `backtest.events` **均无** `sys.metrics`；
   - (B) 裸 `Engine(...)` 不传 `metrics_stream` → 同上（无发布、无 KeyError）。
   - 前提写"图内无体订阅该流"，**不写**"图不含该流"（注册恒定，任何编译图都含）。
5. **结构判据（取代"≤15 行"）**：`git diff HEAD -- engine/` 仅 2 个 hunk 且均属 metrics 块（`__init__` 签名+属性 1 hunk；`_publish_metrics` 方法+`iterate` 尾部调用点 1 hunk）；`grep -E "modules|observe|snapshot_off|persist|migration|control"` 对 `git diff HEAD -- engine/core.py` → **0 命中**。行数会被格式化破坏，结构才是 doc B §2.2:117「引擎代码行数为常数」的形式。

### 1.2 MetricEvent 事件规格（P2'/R2-B2/R3-B2）

`MetricEvent` **必须带 `source` 字段**：`"engine"`（R1 系统指标，每拍发布——唯一抑制是 `metrics_stream` 未设）或 `"<body_id>"`（业务体指标，observe 门控）。字段表：`{source, iteration, graph_version, now, backpressure, watermarks, store_bytes, digest, timer_entries, stream_pushed}`。其中：

- **`watermarks` 元素结构（P2'）**：`StreamQueue.stats()`（`engine/bus.py:84-97`）返回的**十键**结构 `{stream, depth, capacity, buffer, order, semantics, pushed, backpressure, dropped, watermark}`；M7/6.4 相关断言按**元素键**写——"每元素含 `stream/backpressure/watermark`（十键完整清单即 bus.py:84-97）"，不写整表全等。
- **`digest` 采样口径（R3-B1 附带）**：`digest` = **最近一次快照摘要**，非每拍重算全量哈希（每帧 O(全量) 不可接受）——`_publish_metrics` 维护 `self._digest_cache`，按 `snapshot_every` 节拍刷新，其余拍只读缓存（O(1)）；缓存初始化并入 `__init__` hunk。
- **`watermarks` 自排除（MF-R4-6）**：`sys.metrics` 在 bus 里是真实注册流（§1.1 恒定注册），`_publish_metrics` 组 payload 时须以 `self.metrics_stream` 名把该流自身从 `watermarks` 元素中**就地排除**（引擎侧完成，不引入 `config` 依赖；MonitorBody 只做纯聚合）——否则 §1.6「`sys.metrics` 不出现在 `watermarks`」恒假。
- 四处措辞统一（tasks 2.7/2.9/6.9/checklist 对应处）：M7 断言 = **`sys.metrics` 中 `source==<body_id>` 的条目数**（observe=off → 0；observe=on → >0）；6.4 断言 = `source=="engine"` 条目存在且字段齐全、整条 `sys.metrics` 流不进 telemetry 输出。

### 1.3 System 只做装配

**禁止**读引擎私有状态后转手投递（`engine/bus.py:128-130` push 无 kind/schema 校验——注入即免检通道）。

### 1.4 直读点四列表（P3'/R3-B2：逐点"谁替代"裁决；12 个端点/视图方法与表一一对应，无表外）

| # | 直读点 | 现用途 | 替代生产者 | 替代消费者·端点归属 |
|---|---|---|---|---|
| 1 | `run.py:1832-1870` telemetry() 直读（含 1799 `timer.snapshot_now`、1807-1822 hasattr） | `/api/telemetry` JSON | R1 引擎 `MetricEvent{source:"engine"}`（6.9） | MonitorBody 聚合；`/api/telemetry` 只读其 state |
| 2 | `run.py:1334-1356` `_monitor_metrics()` | telemetry.monitor 字段 | 并入第 1 行 | 同上 |
| 3 | `run.py:1358-1383` `_archive_replay()`（读 `source.state["index"]`；泵内 `run.py:722` 调用） | 归档回放落盘 | `data.market_source` 增发 `SourceProgressEvent{index,…}`；新增 **ReplayBody** 订阅承接（doc A §9.1/§9.7 无第二套通道） | 删除 `run.py:722` 调用点与 1358-1383；归档由 ReplayBody 落盘 |
| 4 | `run.py:1482-1491` `_stream_views()`（被 1751 调；读 `bus.stream(spec.name).stats()`） | streams 列表 | **并入第 1 组**：视图改读 DSL streams 声明 + MonitorBody stream 表（R1 payload 承载运行期数据），**结构视图不准读运行期 stats()** | `/api/graph`（1751 在 `graph()` 内；仓库无 `/api/streams` 路由） |
| 5 | `run.py:1505-1551` `_five_segment_view()`（被 1629 调；1547 读 `bus.stream(name).stats()` 背压） | five-segment 视图 | 同上（背压由 R1 payload 的 `backpressure/watermarks` 承载） | 消费端 `_body_view()`（1629）→ `/api/graph` |
| 6 | `run.py:1882-1894` `data_source()`（读 `body.stats()` 与 `body.meta`：`tdx_dir/csv_path/requested_start` 是实例属性、不在 state） | `/api/telemetry.data_source`（1860）与 `_backtest` 视图（1452） | `data.market_source`（observe=on）发 `SourceSummaryEvent{stats, meta}`，**必须含 meta 四字段**（tdx_dir/csv_path/requested_start/requested_end） | 两处消费者改读 MonitorBody state |
| 7 | `run.py:1896-1901` `_metrics_stats()`（读 `metrics.performance.stats()`） | 1422、1866 | `metrics.performance` 发 `MetricEvent{source:"metrics.performance",…}` | 端点改读 MonitorBody |
| 8 | `run.py:1644-1760` `graph()`（`engine.body_table` 1659/1668/1710、`engine.graph_version` 1747） | `/api/graph` 体卡片/图结构 | 卡片集合 = **编译期 bodies ∪ 守卫包装体**（守卫体为装配侧对象，`run.py:347-348` 创建；等价于现运行体表排除 `sys.timer.control`；故障注入态 `fn_lines/families` 取守卫包装体字段，不得改丢守卫视图——MF-R4-7）；`graph_version` 取 R1 payload 的 `graph_version`（MonitorBody） | `/api/graph` 只读编译期数据 + 守卫包装体 + MonitorBody state |
| 9 | `run.py:1578-1633` `_body_view()`（被 1653 调；1627 `body.stats()`） | `/api/graph` 体卡片 stats | **保留 `body.stats()`**（P9'/R4-B1：体 state 的只读投影，doc A §9.7 合规实现；`run.py:1627` 是 `/api/graph.bodies[].stats` 唯一来源，冻结 `ui/app.js` 的 stats 块/关注度徽章/热点动态层依赖，禁删字段）；仅 1629 `_five_segment_view` 消费改读 MonitorBody | `/api/graph` |
| 10 | `run.py:969-1015` `lag_view()`（1010 `engine.body_table`） | `/api/lag` | 体身份改读编译期数据；延迟数据取 MonitorBody（R1 payload `watermarks` 十键） | `/api/lag` 只读 MonitorBody + 编译期数据 |
| 11 | `run.py:1441-1453` `replay_payload()`（1451 `store.digest()`） | `/api/replay` | `digest` 取 MonitorBody（R1 payload `digest`=最近一次快照摘要，§1.2） | `/api/replay` |
| 12 | `run.py:2129/2145` `_api()`（`engine.iteration`、`bus.stream("demo.in").stats()`） | `/api/control`、`/api/inject` 响应 | `iteration` 取 MonitorBody（R1 payload `iteration`；见 2.6a——AST 断言同时禁"读"，MF-R3-2）；流 stats 改读 MonitorBody stream 表 | 同左端点，只读 MonitorBody |

另：`_run_once_demo()`（`run.py:2560-2652`，CLI 自检演示）**白名单保留，不改造**（演示路径，见 §1.5）。

**允许保留的装配边界（行号清单化，P7/R2-M10）**：`run.py:612-670`（图校验与装配，含 612/638/665）、`1204-1268`（inflight 持久化，含 1234-1236）、`1270-1332`（恢复，含 1324）、`1943-1951`（补流注册）。

**外向可见性统一（MF-R3-1 + R4-B2 + P14' + MF-R5-1）**：`config/graph.py` 模块级定义 `INTERNAL_STREAMS = frozenset({"sys.metrics"})`——**定义位置钉死在 `compile_graph` 函数定义之前**，远离 `_body_dict`（:2722）/`dsl_to_dict`（:2755）的 diff 上下文窗（MF-R4-2）。过滤范围 = **以下枚举的外向视图（枚举口径，MF-R5-1）**：`dsl_to_dict`（`graph.py:2755-2775`）、第 4 行改造后的 stream 表、streams 面板、§1.6 telemetry 白名单、**linter `_check_l7`（`config/linter.py:521-533` 跳过 `INTERNAL_STREAMS`，消除内部流恒发 L7 warning 与 `hits` 噪音——函数内惰性 `from config.graph import INTERNAL_STREAMS`；linter 现仅 import `sdk.composite`/`sdk.container`，无环）**、**designer `compile_view` 四处（`config/designer.py:1545`：`subscription_table`（:1596）/`stream_contracts`（:1609）/`execution_plan.streams`（:1635）/`counts.streams`（:1643）——四处数字一致，外向输出与基线不可区分，P14' 方案 a）**。**枚举外如实显示（MF-R5-1(a)）**：体契约 `subscribe/produce`（`run.py` `_body_view` :1609、`config/designer.py` `compile_view` body_table :1574）与端口视图（`derive_in_ports`，`config/ports.py:2082-2114`）如实显示 MonitorBody 的内部流订阅——与 `TimerControlBody` 同一透明度，**不过滤**；22.2 清点中 **MonitorBody 为基础设施体，不入九体清点**。连带口径：`config/generate.py:104` `/api/generate` 的 streams 计数含 `sys.metrics`（测试仅相对断言，不红，不改）；tools/ CLI（`tools/lint.py`、`tools/bench.py` 等）为开发面，不在过滤口径。（不选 `StreamSpec.internal=True` 方案：需改 `engine/bus.py`，破坏 §1.1 的 engine 2-hunk 门。）

### 1.5 AST 扫描（P5'/R3-B2，取代不可通过的 grep）

`tests/test_no_direct_engine_reads.py`：AST 遍历 `run.py`（**全文件，方案 a**）Call/Attribute 节点，禁用集 **12 项** `{bus.watermarks, bus.streams, bus.backpressure_total, bus.peek, bus.stream(*).stats, store.ids, store.total_bytes, store.digest, timer.snapshot_now, engine.body_table, engine.iteration, engine.graph_version}`。**例外语义（P9'/R4-B1，取代 v4 的 13 项）**：体自身只读 API（`body.stats()` / `body.meta`）**不属于引擎内部，不在禁用集**——禁用集语义 = 禁 `bus.*`/`store.*`/`timer.*`/`engine.*` 的私有读取；`body.stats()` 是体 state 的只读投影（doc A §9.7 合规实现，§1.4 第 9 行保留）。命中**仅允许出现在按方法名列名的白名单**：

- 装配/注入/持久化/恢复 **10 个**：`_mount / register_timers / inject / submit_event / inject_order / _track_slots / inject_fault / persist_snapshots / restore_snapshots / expand_config`；
- 演示 **1 个**：`_run_once_demo`；
- 注记（MF-R3-9）：`_track_slots`（:824）与 `inject_fault`（:1182）只枚举体身份，不读运行期数据；`expand_config` 即补流注册（:1943-1951）。

§1.4 表的 **12 个端点/视图方法**（telemetry、_monitor_metrics、_archive_replay、_stream_views、_five_segment_view、data_source、_metrics_stats、graph、_body_view、lag_view、replay_payload、_api）在 Task 6 改造后对禁用集 **0 命中**——方法名与表一一对应（表改一处，测试清单跟着改，不允许漂移）。

### 1.6 telemetry JSON 验收（决定 (c) 修订版 + P2'）

**基线顶层键集合全保留（MF-R4-1，不写"9 组"这类非实测数字）**：实测 **22 键**（`ui/app.js` 以 `t.<key>` 消费）：`audit/backpressure/calls/events/expand/frames/graph_version/health/interval/iteration/monitor/now/paused/persist/refactors/snapshots/store_bytes/subscriptions/time_source/timer_entries/timers/watermarks`。**显式白名单排除**内部流 `sys.metrics`（平台内部指标流而非业务事件流；外向过滤按 §1.4 末 `INTERNAL_STREAMS` 统一口径，对 `watermarks` 与 `backtest.events` **两处**都生效；`watermarks` 的排除由引擎侧 `_publish_metrics` 以 `self.metrics_stream` 自行完成，§1.2 MF-R4-6）。**golden 对比拆三条断言（P12'/R4-B4 + P13'/R5-B5）**：(i) 键集合 `set(基线.keys()) ⊆ set(新.keys())`，新增键在事前登记的"新增键清单"里；(ii) 类型/语义：基线每键 `type(新[k]) is type(基线[k])`（**数值键只比类型不比值**——`frames`（八键含 `deliveries/fn_ms/snapshot_bytes`，`core.py:154-163`）、`store_bytes`、`digest` 因 MonitorBody 投递/快照 part 必变，且 `ui/app.js`（renderFrames/OPS 图表）有真实消费者，不得删字段）；(iii) 列表仅两处逐元素（**稳定键比较，P13'/R5-B5**）：`watermarks` 逐元素——①十键键集与基线元素一致（`StreamQueue.stats()` 十键，`bus.py:84-97`）；②稳定键（`stream/capacity/buffer/order/semantics`）值相等；③易变键（`depth/pushed/backpressure/dropped/watermark`）只比类型（五键每帧必变，值相等永不可满足）；`backtest.events`——非内部流**键集合**相等（流名单一致），值只比类型（int；`run.py:1865-1871` 全流 pushed 单调计数）；`frames`/`timer_log`/`audit.records`/`routes`/`recent_routes` 只断言「长度 > 0 且首元素键集与基线一致」。禁止为凑 JSON 在 System/端点直读引擎私有状态。

## 2 四项决定的裁决落实（第一轮 §2，不变）

| 决定 | 裁决 | 本规格落实 |
|---|---|---|
| (a) 顺序 P0-4→P0-3→P0-5→P0-6→P0-1→P0-2 | 有条件放行 | 顺序保留；Task 4 载体从一开始就是体（GateBody/AuditBody/RegistryBody）；补依赖 T4←T2 |
| (b-1) 骨架 setattr | 放行 | 单一漏斗 `_CompileContext.build`（`config/graph.py:2450-2472`）+ 幂等 `ensure_skeleton`；禁 `dataclasses.asdict/replace` 传播；全量断言 |
| (b-2) System 投递指标 | 驳回 | §1 R1 取代 |
| (c) 冻结 app.js JSON | 有条件放行 | §1.6（golden 对 0.3 基线） |
| (d) M5 引擎例外 | 删除 | M5 零引擎改动：编译期置空 `snapshot_parts`（与 `graph.py:238-242` 同构）；`engine/core.py:279-294` 对空 parts 天然零写入；恢复路径明确提示（消除 `run.py:1301-1304` 静默副作用） |

## 3 What Changes（P0，阻断级）

- **P0-4 六项骨架 + fn**（Task 1）：`ensure_skeleton` 幂等默认六项——`role`←`dsl_role`、`version`←定义语义化版本（doc C §2.1:47；DSL `version` 字段值，缺省起步 `"1.0.0"`）、`schemaVersion`←定义元模型版本（doc C §2.1:48；缺省 `"1"`）、`contract`=`{"signature","lifecycle","fnRef"}`（doc C §2.1:51-54，与 `fn.ref` 同源）、`modules`=`{k:True}`、`fn`（`ref/expr` 照 v2）。**不造 `definitionVersion`**（v3 字段与 doc C §2.1:47-48 语义相反，作废）；体级状态版本用 `state.version`（doc C:59）。`_body_dict` 暴露全部——**注意：`_body_dict` 在 `config/graph.py:2722`（被 `dsl_to_dict` :2773 用于 `/api/graph.design`，递归子体 :2749），不是 `run.py` 方法**（R3-B3.1）。
- **P0-3 模块开关 M1–M11 真实生效**（Task 2）：11 键可观测效果表（v2 §3 不变，M7 按 §1.2 改 `source==<body_id>` 计数）；**2.6a** ControlEvent 新建（`{target, action: enable|disable|hot_update, payload, expectedVersion}`，DSL 事件类型+流契约，`/api/control`（`run.py:2105-2138`）改投事件、不再直改 System 字段；**AST 断言（MF-R3-2）**：`/api/control` 分支无对 `self.paused/self.interval/self.window/…` 的 Assign **或 Read**，响应中的 `iteration` 改读 MonitorBody（§1.4 第 12 行）；**行为断言**：`POST /api/control{"action":"disable"}` 后该体 state/订阅变化可在 MonitorBody 的 `control_events` 计数中观察）；**2.6b** `control=off` 既收不到 ControlEvent 也不被禁用/热更新；**2.10** 十四组合（doc B §4:178-193）；**2.11 linter 十行表见 tasks.md 附表**。
- **P0-5 七生成目标**（Task 3）：TARGETS 2→7；逐目标内容断言（v2 §3 不变）；产物头四行原文（doc C §6.4:253-257）；3.7 两目标互操作（doc B §5.4:241-242）；`tests/test_generate.py` 按 MF-23 改写；GeneratorBody 落地（ArtifactEvent 含哈希）。
- **P0-6 生命周期**（Task 4，载体=体）：GateBody/AuditBody/RegistryBody；定义库全字段+目录树（doc C §2.1:43-90 / §2.3:101-109，JSON 等价+偏离声明 §8）；semver+破坏性变更检测+迁移可回放+禁止旁路（doc C §4.1:153-168 七函数强制项、**§4.2**:170-179 四入口同一管线·无旁路（标题号更正：":170" 的标题是 **4.2 四个入口，同一管线**，R3 §6）、§7.4:315-321；D H2:291）；六态进入条件门禁+非法跳转拒绝+审计留痕+Archived 软删除可恢复（doc C §4.1:156、§8:325-334）；4.6 七层存储（doc C §3.3:139-147）+旧 `artifacts/designs/*.json` 迁移+禁止双写者。
- **P0-1 平台即统一体**（Task 5 + 5.5）：交互六体 + designer 两条 timer（doc A §3.1:108-110）；`config/designer.py` 纯函数化（MF-19）；**5.5 UI 纯渲染化**（v2 §3 不变；**5.5.3-② 改行为判据（P6/R2-M4）**：①`/api/designer/event` 桩返回 500 时界面不得出现该改动（证明无本地模型写入）；②无头浏览器 `Object.keys(window.DS)` 不含 `model/nodes/edges/undo/redo`（仅允许缩放/平移/网格/吸附/选区/临时层类键）；grep `dsCommitText(` 降为辅助证据）。
- **P0-2 单一数据通道**（Task 6）：按 §1 执行；**R1 引擎块独立为 6.9，排在 Task 1/2 验收之后**（P5/R2-M2）；Task 1.2 与 2.3 的引擎门改为 `git diff HEAD -- engine/ | grep -c '^@@'` → 0（验收时点引擎无 hunk）；6.9 完成后该门改为"仅 2 个 hunk 且均属 metrics 块"。**触碰面（R3-B5 + R4-B2 + P14'）**：§1.4 表 12 个端点/视图方法体 + `pump` 一处删除（`run.py:722`）+ `config/graph.py` 的 `INTERNAL_STREAMS` 定义与 `dsl_to_dict` 过滤（不碰 `_body_dict`）+ `config/linter.py::_check_l7`（跳过内部流）+ `config/designer.py::compile_view`（四处过滤）+ `tests/test_m6.py` 三条断言改写（:769/:771/:774，见 tasks 6.10）+ `tests/test_designer.py` 四处断言改写（:1007/:1032-1039/:1040-1048/:1164-1166，见 tasks 6.10）+ 新增文件；禁改装配白名单 10 方法、`_run_once_demo`、`_body_dict`。"零改动"的实质是**无模块语义分支、无类型系统改动**，不是字节不变。
- **平台组件统一体化**（doc C §9:340-348 九体；H24 升 P0）：

| id（/api/graph） | 平台组件 | 体 | DSL `role` 字面值（MF-R4-5） | 落点任务 | 关键契约 |
|---|---|---|---|---|---|
| `registry` | 注册表 | RegistryBody | `注册角色` | Task 4 | 定义库唯一写者；测试结果回写（doc C §5.2:206） |
| `validator` | 校验器 | ValidatorBody | `校验角色` | Task 5 | doc C §9:341 |
| `gate` | 发布门禁 | GateBody | `控制角色` | Task 4 | subscribe: GateRequestEvent / produce: GateResultEvent |
| `audit` | 审计 | AuditBody | `视图角色，订阅所有变更事件` | Task 4/11 | 订阅全部变更事件，produce: AuditRecordEvent（audit.jsonl 落盘） |
| `tester` | 测试器 | TesterBody | `测试角色` | Task 10 | doc C §5.3:211-216 |
| `generator` | 生成器 | GeneratorBody | `生成角色` | Task 3 | ArtifactEvent 含哈希 |
| `definition_browser` | 定义浏览器 | DefinitionBrowserBody | `视图角色` | Task 11 | 视图角色，订阅注册表事件 |
| `ai_gateway` | AI 网关 | AiGatewayBody | `控制角色，白名单工具` | Task 12 | 控制角色，白名单 11 工具（doc C §7.1:267-278） |
| `problem_view` | 问题视图 | ProblemViewBody | `视图角色` | Task 5 | doc C §9:346 |

「DSL `role` 字面值」列 = doc C §9:340-348 括号内原文；**③a 只比角色文本，不比组件名**（doc C:346 原文「问题面板」，本表记「问题视图」，名字口径不同——MF-R4-5）。

**另：`replay`（ReplayBody）为数据管线体（§1.4 第 3 行），非 doc C §9 平台组件，单独注册，不入九体表（MF-R3-3）。**

**九体验收（P4'/R3-B3.3，`grep class` 降为辅助）**：`tests/test_platform_bodies.py` 五断言——①**十类注册**：九体类（doc C §9 平台组件）+ ReplayBody 全部在 `config/graph.py` `TYPE_FACTORIES` 注册（DSL 可编译）②平台 DSL 编译后 `/api/graph` 含九 id（`registry/validator/gate/audit/tester/generator/definition_browser/ai_gateway/problem_view`，同一引擎运行；`replay` 另注册）③**③a** 九体 DSL `role` 字面值与 doc C §9:340-348 括号内原文逐字一致（九行可比；**只比角色文本，不比组件名**——取值清单 = §3 九体表「DSL `role` 字面值」列，MF-R4-5）；**③b** 各体 `subscribe/produce` 与本节九体表自洽——doc C §9 只有角色、无 subscribe/produce，`GateRequestEvent/GateResultEvent` 等为本规格新定义事件，在表中标注"本规格定义"④六项骨架齐全（复用 tests/test_skeleton_fn.py 断言函数）⑤至少一条端到端链 `DefinitionChanged→Registry→IndexUpdated→DefinitionBrowser`。落点：Task 12.7（最后一个体落地后）。

## 4 What Changes（P1/P2）

- P1-7（Task 7）顶栏/状态栏：`/api/status` 字段清单+DOM 断言（MF-17）。
- P1-8（Task 8）检查器 +3 页（MF-14）：身份页/函数页/模块页；提交走 `PATCH /api/definitions/{id}`——**传输别名声明（P6/R2-M3）**：`PATCH /api/definitions/{id}` ≡ designer 事件 `kind=patch_definition` 的传输别名（同 `expectedVersion` 乐观锁、同审计记录；HTTP 层**不得直通 store**）。
- P1-9（Task 9）Schema 编辑器 + 迁移向导三栏 + 回放测试（快照重放验证迁移幂等）。
- P1-10（Task 10）测试面板 8 层（doc C §5.1:192-201）；`results.json` 写回 RegistryBody（doc C §5.2:206）；TesterBody；**+ H10：测试失败详情四项（输入/期望/实际/diff，doc D H10:299）**（P7/R2-M7）。
- P1-11（Task 11）审查+diff+审计+协作：DefinitionBrowserBody/AuditBody；风险标记/生成 diff（doc D H12:301）；审批四动作与指派（doc D §3.10）；**+ H19：底部面板 8 类（doc D H19:308）**（P7/R2-M7）。
- P1-12（Task 12）AI 面板 + AiGatewayBody：11 工具白名单枚举（doc C §7.1:267-278）＋§7.1:281-285 五禁负向边界断言（无第 12 工具、不写生成物、不改快照库、不绕校验发布、不碰引擎与注册表内部——仅经 API 面）；修改报告四项＋§7.3 九机制全数（doc C §7.3:301-309；读法 C——审核工程师 2026-11-28 书面裁定：「五」为计数笔误）；**12.7 平台九体统一验收（P4'）**。
- P1-13（Task 13）草稿持久化：TimerEvent autosave 30s/autovalidate 2s（doc A §3.1:108-110；唯一堆 §9.12:306）；localStorage 仅额外保险。
- P1-14（Task 14）CI+钩子+负例（doc C §7.4:315）。
- P2-16（Task 15）表面入口兑现 + 删 `run.py:2348-2349` 注释谎言 + MF-22（面板哈希只取 `/api/generate` 响应；篡改末字节→比对变红）。
- P2-17（Task 16）快照哈希+篡改负例；P2-18（Task 17）快照树按父子路径建树（`sdk/composite.py:204-211`）+子树对比；P2-19（Task 18）画布性能：**自定性能目标（不作为文档达标判据，D-47 更正）**；P2-20（Task 19）面板布局（doc D H22:311）；P2-21（Task 20）删除检验（doc C §5.1:201）；P2-22（Task 21）套件诚实化（MF-23）。

## 5 双写路径收口（P6/R2-M3）

doc C **§4.2**:170-179「四个入口，同一管线；无入口可绕过管线；无入口可直接写生成物」（标题号更正，R3 §6）。收口裁决：**画布编辑与检查器表单共用一条管线**——一切模型写路径都是 designer 事件（`POST /api/designer/event`）；`PATCH /api/definitions/{id}` 是 `kind=patch_definition` 的传输别名（§4 P1-8）。CLI/AI/API-外部一律走 doc C §4.1:153-160 七函数，无旁路。**链路表（tasks.md 4.5）**：UI 动作 → 事件 kind → 处理体 → 七函数之一。

## 6 Task 22 独立复审核验（MF-18，取消"或"）

1. 文档条款级：四文档 141 条逐条 ✅/⚠️/❌，⚠️/❌ 引用文档原文行号说明（不许"后续"）；审核报告 ❌ 且本 spec 未覆盖项逐条列"已知欠账"（**直接引用 §10 欠账表**）。
2. 平台组件级：九体计数，目标 9/9（以 `tests/test_platform_bodies.py` 五断言为准）；**MonitorBody 为基础设施体，不入九体清点**（MF-R5-1）。
3. **不得新增 🎭**：发现即不通过并回退。
4. 复审由全新独立审核工程师执行（中性指令、无引导、只读）。

## 7 BREAKING

与 v2 相同（children=off 合法化、produce=off 编译期清空、`test_generate.py:57/119-124/126-144` 改写、telemetry 白名单+golden 子集、ops.js DS 模型退役），另增：`_stream_views()/_five_segment_view()` 改读声明+MonitorBody（§1.4 第 4/5 行）；`_archive_replay` 移入 ReplayBody（§1.4 第 3 行）；`graph()/lag_view()/replay_payload()/_api()` 改读编译期数据/MonitorBody，`_body_view()` 保留 `body.stats()` 仅改 `_five_segment_view` 消费（§1.4 第 8-12 行，P9'）；`PATCH /api/definitions/{id}` 语义收窄为传输别名。

## 8 Impact

- **engine/**：仅 6.9 R1 块（§1.1 结构判据：2 hunk 均属 metrics 块，`_publish_metrics` 紧随 `iterate()`，语义 grep 0 命中）；Task 1/2 时点 `grep -c '^@@'` → 0。**ui/app.js 零改动**。
- 测试基线 1503 全绿；全绿≠达标（不得新增 🎭）。
- 验收证据三档（MF-17）：测试断言/HTTP 探针/DOM 断言；截图只作附件；checklist 每条"命令+期望输出"（**全部在 Git Bash 实跑**，P8'）。
- 并行约束（第一轮 §7，R3-B5 + R4-B2 + P14' 修订）：Task 6 触碰面 = §1.4 表 12 个端点/视图方法体 + `pump` 删除（:722）+ `config/graph.py` 的 `INTERNAL_STREAMS` 与 `dsl_to_dict` 过滤 + `config/linter.py::_check_l7` + `config/designer.py::compile_view` + `tests/test_m6.py` 三断言（:769/:771/:774）+ `tests/test_designer.py` 四处断言（:1007/:1032-1039/:1040-1048/:1164-1166）+ 新增文件（`bodies/monitor.py`、`bodies/replay.py`、事件类型、tests/*）；**禁改**：装配白名单 10 方法、`_run_once_demo`、`_body_dict`（`config/graph.py:2722`）；`bodies/monitor.py` 骨架由 Task 1 `ensure_skeleton` 注入；合并后重跑 `tests/test_skeleton_fn.py`+`tests/test_telemetry_channel.py`。**6.9 例外**：引擎块单独时点实施（Task 1/2 验收后）。

## 9 偏离声明

与 v2 相同：YAML→JSON 映射（doc C §2.3 目录树，stdlib 无 YAML：`body.definition.yaml→definition.json`、`state.schema.yaml→state.schema.json`、CHANGELOG.md 保留）；Task 18 自定性能目标。另：`artifacts/` 入库声明（§0 Task 0）。**骨架字段无新增偏离**——`version/schemaVersion` 严格按 doc C §2.1:47-48，不造 `definitionVersion`（v3 的相反命名已作废）。

## 10 已知欠账登记（P7/R2-M7；后继 spec 命名 `deferred-h10-h23`，**该文件由 Task 0.4 创建**（抄本表七行 + 接口约束 + 编号规则），Task 22.1 检查其存在与内容——MF-R3-7 + P11'/R4-B3）

| 条目 | doc 行号 | 处置 | 理由/后续归属 |
|---|---|---|---|
| H10 测试失败详情四项（输入/期望/实际/diff） | D:299 | **并入 Task 10** | 成本低，直接支撑 P1-10 |
| H13 发布向导/门禁/回滚点/发布说明 | D:302 | 后继 spec `deferred-h10-h23` | 门禁与状态机在 Task 4；向导 UI 留后继 |
| H15 审计时间线筛选/跳转 | D:304 | 后继 spec `deferred-h10-h23` | AuditBody 落地（Task 4/11）；筛选/跳转 UI 留后继 |
| H17 AI 建议卡片一键采纳/拒绝 | D:306 | 部分落地；余量 → `deferred-h10-h23` | 网关在 Task 12；卡片交互留后继 |
| H18 命令面板/全局搜索 | D:307 | 后继 spec `deferred-h10-h23` | 与 5.5 重构强耦合，留后继 |
| H19 底部面板 8 类 | D:308 | **并入 Task 11** | 成本低，直接支撑 P1-11 |
| H23 同一卡片语法 | D:312 | 后继 spec `deferred-h10-h23` | 低优，留后继 |

## 11 MF 处理结论（G6，25 条）

与 v2 相同，三处更正（P7'/R3）：MF-14「采纳」→**部分采纳**（Task 8 落 H2/H3 入口；D 文档其余未覆盖项见 §10）；引用修正（ValidatorBody→doc C §9:341、ProblemViewBody→§9:346、§4.2:170-179 标题号）；round-1 存档行数→**460**（第二轮"283"为 `Get-Content` ANSI 解码错误，第三轮 §2 已收回）。

## 12 第三轮放行条件落实索引（P1'–P8'）

| 条件 | 落点 |
|---|---|
| P1' 注册落点 :2655 先过 `_validate_streams`；`StreamSpec` 真实签名；`metrics_stream` 参数传入、`_mount` 计算；单一抑制口径；`_publish_metrics` 紧随 `iterate()`；digest 采样 | §1.1；tasks 6.9；checklist 6.9 |
| P2' `watermarks` 元素结构（bus.py:84-97 十键）+断言按元素键 | §1.2；checklist 6.4 |
| P3' §1.4 补 5 行（第 8-12 行）；`streams`→`/api/graph`、1629→`/api/graph`；禁用集补 `body.stats`；`INTERNAL_STREAMS` 外向统一 | §1.4；tasks 6.3 |
| P4' 12.7③ 拆 ③a/③b；① 与 +ReplayBody 口径统一（十类注册、九 id+replay） | §3；tasks 12.7；checklist 12.7 |
| P5' 白名单按方法名列全（10+`_run_once_demo`）；12 端点方法与表一一对应；AST 全文件（v4 曾扩为 13 项，第四轮 P9' 改回 12 项 + 体只读 API 例外） | §1.5；tasks 6.5 |
| P6' 保持 | §5；§4 P1-8；tasks 4.5/5.5 |
| P7' `_body_dict` 三处改 `config/graph.py:2722`；`version/schemaVersion` 按 doc C §2.1:47-48；§4.2 标题号；行数 460 | §3 P0-4；§5；§9；tasks 1.1/1.5；checklist 1.5/6.7 |
| P8' checklist 命令 Git Bash 实跑、实测期望（0.2=1503、5.2 用 timer、2.11 判据、4.4/11.1 九体 id、5.1 脚本还原、6.3 与表一致、`_body_dict` 改文件） | checklist 全文修订 |

## 13 第四轮放行条件落实索引（P9'–P12'，R4 §7）

| 条件 | 落点 |
|---|---|
| P9'（R4-B1）`body.stats` 例外化：禁用集 **12 项** + 例外句（§1.5）；§1.4 第 9 行**保留 `body.stats()`** | §1.4 第 9 行；§1.5；§7；tasks 6.3/6.5；checklist 6.5 |
| P10'（R4-B2）恒定注册副作用治理：linter `_check_l7`（:521-533）与 designer `compile_view`（:1545 三表）过滤（§1.4 末）；触碰面补 `config/linter.py`/`config/designer.py`/`tests/test_m6.py`；test_m6 :769/:771/:774 新期望写清（:769/:771 不变——linter 跳过；:774 剔除 `INTERNAL_STREAMS` 后比较）；checklist 6.10 探针（`/api/linter`、`POST /api/designer/compile` 0 次 `sys.metrics`）（v5 版由 P14' 修正为四处过滤 + `tests/test_designer.py` 入触碰面，§14） | §1.4 末；§3 P0-2；§8；tasks 6.7/6.10；checklist 6.7/6.10 |
| P11'（R4-B3）后继 spec 由 **Task 0.4** 创建（含 §10 七行 + 接口约束 + 编号规则），checklist `test -f` 判据；Task 22 只读 | §10；tasks 0.4/22.1；checklist 0.4/22.1 |
| P12'（R4-B4）golden 拆三条断言（键集合 / 类型语义 / 仅 `watermarks`+`backtest.events` 逐元素）；删"9 组键"数字（实测 22 键，MF-R4-1）（v5 版 (iii) 的「逐键相等/元素相等」由 P13' 修正为稳定键比较，§14） | §1.6；tasks 6.4；checklist 6.4 |

## 14 第五轮放行条件落实索引（P13'–P14' + MF-R5-1，R5 §6）

| 条件 | 落点 |
|---|---|
| P13'（R5-B5）golden (iii) 改稳定键比较：`watermarks` 逐元素——①十键键集与基线元素一致（`StreamQueue.stats()` 十键，bus.py:84-97）②稳定键（`stream/capacity/buffer/order/semantics`）值相等③易变键（`depth/pushed/backpressure/dropped/watermark`）只比类型（五键每帧必变）；`backtest.events` 非内部流**键集合**相等（流名单一致），值只比类型（int；run.py:1865-1871 全流 pushed 单调计数）；其余判据（(i)/(ii)/五列表「长度>0+首元素键集」）不变 | §1.6；tasks 6.4；checklist 6.4 |
| P14'（R5-B6，方案 a）designer 过滤面收敛为**四处**：`subscription_table`（:1596）/`stream_contracts`（:1609）/`execution_plan.streams`（:1635）/`counts.streams`（:1643）——四处数字一致，外向输出与基线不可区分；`tests/test_designer.py` 入触碰面并改写四处断言（:1007 左侧剔除；:1032-1035/:1036-1039 左侧剔除；:1040-1048 迭代源剔除；:1164-1166 两侧均过滤后自然相等）——五处既有断言保绿，21.1 discover 全绿不再互斥 | §1.4 末；§3 P0-2；§8；tasks 6.7/6.10；checklist 6.7/6.10 |
| MF-R5-1（必修，取 (a)）checklist 6.10 designer-compile 探针请求体**钉死为不含 MonitorBody 的 DSL（如 `DEMO_DSL`）**；§1.4 末「一切外向视图」改**枚举口径**——枚举外（体契约 `subscribe/produce`：`_body_view` :1609、`compile_view` body_table :1574；端口视图 `derive_in_ports`，config/ports.py:2082-2114）如实显示 MonitorBody 内部流订阅（与 `TimerControlBody` 同一透明度，不过滤）；22.2 补「MonitorBody 为基础设施体，不入九体清点」；连带口径写明（config/generate.py:104 `/api/generate` 计数含 `sys.metrics` 不红不改；tools/ CLI 为开发面不在过滤口径） | §1.4 末；§6.2；tasks 6.10/22.2；checklist 6.10/22.2 |
