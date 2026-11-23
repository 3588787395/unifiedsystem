# 规格复审（第 3 轮）· `close-audit-gaps-v3-6` v3

复核人：独立审核工程师（非实现方）
复核对象：`.trae/specs/close-audit-gaps-v3-6/{spec.md,tasks.md,checklist.md}` v3
复核依据：用户给出的七条放行条件 P1–P7（源自 `spec-review-round2.md`），准据仍为四份设计文档
复核方式：只读（`read` / `grep` / Python `ast` 对 `run.py` 实测 / `git` 只读取证）；仓库未改动一字
本轮脚本：`F:\Downloads\allsystem\_probe_r3{,b,c,d}.py`（仓库外）

---

## 0 结论

**不通过（窄口径，第 3 轮）。**

- 方向已 **7/7 对齐**：P1–P7 每一条都能在 v3 里找到对应落纸，且上一轮我提的"仅 DSL 声明 / 无 source / 六组直读 / 五断言悬空 / grep 判据 / 别名 / 债务表"全部被正面处理。本轮的否定**不是**方向问题。
- 阻断五组（B1–B5），全部落在同一类：**"要做什么"写对了，"在哪里做、用什么签名做、拿什么命令证明"仍与仓库现状不符**。无架构级返工。
- 一句话根因：v3 把判据写得更硬了，但**硬化后的判据有三组直接不可执行/不可实现**（P1 落点、P5 白名单、G6 命令），另两组是内部口径互相打架（P1 发布条件、§8 并行边界）。
- 我上一轮的行数指控是**我错**，v3 照我的错改了一处数字（见 §2）。这是我必须在本轮收回的。

| 门 | 结论 | 依据 |
|---|---|---|
| G1 指标通道 R1 | **未闭合** | B1（落点不可实现 + 发布口径三重矛盾） |
| G2 M5 零引擎改动 | 落实 | §2(d) 编译期置空 `snapshot_parts`；`engine/core.py:279-294` 空 parts 天然零写入；`grep -c "^@@"`=0 判据 |
| G3 UI 纯渲染 | 落实 | 5.5.3-② 改 500 负例 + `Object.keys(window.DS)` 白名单 |
| G4 九体 9/9 | 半闭合 | 五断言齐，但③不可验证（B3.3）、①口径与 +ReplayBody 冲突（MF-R3-3） |
| G5 M7/M8/M9/M11 | 半闭合 | 条目齐；M5/M8 判据可执行；M9/M11 命令跑不通（B4） |
| G6 MF-1~25 | **未闭合** | 五条 checklist 命令实测恒真/恒假/非零（B4） |
| G7 Task 0 基线 | 半闭合 | 0.1/0.3/入库声明齐；0.2 命令实测输出 0（B4.1） |

---

## 1 复核对象与实测指纹

| 文件 | 字节 | LF 行 | SHA256 前 16 | 与 v3 自述 |
|---|---|---|---|---|
| `spec.md` | 20494 | **163** | `AAC7C752C8DE4487` | 字节✅ / 行数见 §2 |
| `tasks.md` | 18895 | **154** | `9CFE5692505B1048` | 同上 |
| `checklist.md` | 11786 | **95** | `B1D970F53C518E3A` | 同上 |
| `spec-review-round1.md`（存档） | 52975 | **460** | `5D882C08BA724F61` | **与 `:3` 的"283 行"不符** |
| `spec-review-round2.md`（存档） | 24804 | **194** | `E83D477EFE573129` | 与 `:3` 一致 |

仓库状态（只读）：`HEAD ea778c6`（2026-11-22 08:49）；`git status --porcelain` = **116** 项；`git diff HEAD -- engine/ sdk/` = **0 行**（实现仍冻结，符合我的要求）。

---

## 2 我上一轮的错：行数，收回

第二轮 `R2-M6(1)` 我断言 `spec-review-round1.md` 实际 283 行、v2 的"460"写错。**实测：460 行是对的，283 是错的。**

同一份文件四种读法：

| 读法 | 结果 |
|---|---|
| `python` 计 `b.count(b"\n")` | **460** |
| `[System.IO.File]::ReadAllLines()` | **460** |
| `bash wc -l` | **460** |
| `Get-Content -Encoding utf8` | **460** |
| `Get-Content`（PS 5.1 默认，无 `-Encoding`） | **283** |

原因：PowerShell 5.1 对无 BOM 的 UTF-8 中文按 ANSI/GBK 解码，会吞掉部分换行；`-Encoding utf8` 正确；`read` 工具的 460 是 literal LF 计数，也是对的。v3 `:3` 的 "283 行 / 52,975 B" 与另一处 "108/60/31/115" 同源，应改为 **163 / 154 / 95 / 194**（或直接删掉行数，只留字节+哈希）。

除这一条，v3 的字节数、哈希、存档一致性**全部为真**。v3 把 `spec-review-round2.md` 只标 SHA 不标行数，是对的。

---

## 3 P1–P7 逐条复核

| # | 条件摘要（第二轮原文口径） | v3 落纸位置 | 我核到的证据 | 判定 |
|---|---|---|---|---|
| P1 | R1 通道落点写死 + 结构判据（2 hunk）+ 无流图不炸 | spec §1.1（`:25-30`）、tasks 6.9 | `_CompileContext.build` 无 bus；`compile_graph` 无 engine；`StreamSpec` 无 `policy`；"无条件发布" vs "订阅表空不发" | **不闭合**（B1） |
| P2 | `MetricEvent.source` 分隔引擎/体指标 | spec §1.2（`:34`） | 10 字段齐；M7=`source==<body_id>` 计数；observe 门控语义正确 | ✅（补 MF-R3-4） |
| P3 | 直读点四列表逐点裁决 + 白名单行段 | spec §1.4（`:40-54`） | 9 行 5 列齐（`:44-52`）；但禁用集实测命中 **22** 方法，表只裁 9 组 → 漏 5 处；`/api/streams` 不存在 | **不闭合**（B2） |
| P4 | 九体五断言 | spec §3 表、tasks 12.7 / checklist 12.7 | 五断言齐；③"与 doc C §9:340-348 逐字对应"无对象（§9 只有角色，无 subscribe/produce）；①"九类注册"与 +ReplayBody 冲突 | **半闭合**（B3.3、MF-R3-3） |
| P5 | AST 12 项禁用集 + 方法名锚定 | spec §1.5（`:56-58`） | 12 项集合正确；白名单"四个方法"与 22 个命中方法矛盾 → 18 个必红；`body.stats` 不在集合 → 漏检 | **不闭合**（B2） |
| P6 | `PATCH /api/definitions/{id}` ≡ `kind=patch_definition` | spec §4 P1-8、tasks 4.5/8.4、checklist 5.5.3-② | 三处一致；500 负例 + `Object.keys(window.DS)` 行为判据成立 | ✅ |
| P7 | 引用修正 / 债务表 / 偏离声明 / 不新增文档 | spec §10、§9、§12；三文件 | 引用**全部为真**（见 §6）；债务 7 行齐；偏离缺 `definitionVersion` 一条（B3.2）；仍三文件 | ✅（除 B3.2） |

---

## 4 阻断项

### R3-B1（P1）落点不可实现 + 发布口径三重矛盾

**原文**（`spec.md:27`）：

> `config/graph.py` 在 `_CompileContext.build` 收尾处注册系统流：`if "sys.metrics" not in bus.streams(): bus.add_stream(StreamSpec("sys.metrics", capacity=…, policy="latest"))`；**编译产物把流名写进引擎属性** `engine.metrics_stream = "sys.metrics"`。

三段全不成立：

1. **`build` 里没有 `bus`。** `config/graph.py:2445`：`__init__(self, stream_map, expand=False)`；`:2450` `build(self, node)` 逐节点被工厂递归调用（`:2463-2472`）。`bus` 在 `run.py:349` 才创建。写在这 = NameError；写在"收尾" = 每体一次（N 次）。
2. **`StreamSpec` 没有 `policy`，且 `schema` 必填。** `engine/bus.py:24-37` 字段为 `name / schema / key / order / buffer / semantics / capacity`；"latest" 语义是 `buffer=BUFFER_LATEST`（`bus.py:56-59`），不是 `policy`。`capacity=…` 是字面省略号 —— 有界队列必须定值。
3. **"编译产物写 engine 属性"不可能。** `compile_graph` 返回 `CompiledGraph`（`bodies/streams/dsl/version/issues`，见 `graph.py:2755-2775`），没有 engine；`Engine` 在 `run.py:357-363` 才构造。

**而且少了最关键的一步**：注册必须发生在 `graph.py:2655`（`stream_map = {spec.name: spec for spec in streams}`）**之前**。否则 `_validate_streams`（`graph.py:2474-2481`）会把 MonitorBody 对 `sys.metrics` 的订阅判成"订阅了未注册的流" → **编译直接失败**。v3 完全没写这条，而它决定了落点只能是 streams 列表构造处（不是 `build`）。

**三重矛盾**（只能留一个口径）：

- `:27` 无条件注册 ⇒ 任何图都含 `sys.metrics`；
- `:29` 与 `tasks:97④` 却以"构造一张**不含** `sys.metrics` 的图（`metrics_stream` 保持 None 的装配路径）"为前提 ⇒ 前提不可达；
- `:34` "`source:"engine"`… **每拍无条件发布**" vs `tasks:97②` "**订阅表空不发**" ⇒ 两个抑制条件，机制只定义了一个（`metrics_stream`）。

**最小修法（唯一自洽的一种）**：

- 注册恒定：`graph.py:2655` 之前 `streams = list(streams) + [StreamSpec("sys.metrics", schema=frozenset({"Mtr"}), buffer=BUFFER_LATEST, capacity=64)]`（或 DSL 里声明，但需保证`_validate_streams`能过）。
- 发布由**单一开关**决定：`Engine.__init__(..., metrics_stream=None)` 传参（`run.py:357-363`），值 = `"sys.metrics" if <该图有体 subscribe "sys.metrics"> else None`（`self.compiled.bodies` 是编译期数据，不读引擎内部）；引擎内只 `if not self.metrics_stream: return`。**删掉"订阅表空不发"这个第二口径**，或改写为"装配侧订阅表为空 → 传 None"。
- 测试拆两条：(A) 无 MonitorBody 的图 → `metrics_stream is None` → 跑 1 帧无发布、无 KeyError、`/api/telemetry` 200、`watermarks`/`backtest.events` 无 `sys.metrics`；(B) 裸 `Engine(...)` 不传参 → 同上。现在的 ④ 把两条混成一条，且前提被 `:27` 破坏。

**两条附带必改**：

- **2-hunk 判据要写死位置**：`_publish_metrics` 必须紧跟 `iterate()`（`core.py:146-165`）定义、调用点放 `iterate` 尾部，才能与 `__init__` 改动合成 2 hunk；若把方法放到 `_tick`（`:167`）之后，就是 3 hunk。`spec:30` 与 `checklist:53` 没写位置，实现者按最自然写法（放在 `_tick` 附近）会直接触发 3 hunk 判据失败。
- **`digest` 每拍算的代价**：`store.digest()` 现在只出现在请求路径（`run.py:1330/1451/1839`）。搬进每拍 payload 后 = 每帧对全量快照做哈希；Task 18 的性能目标下这是新增的每帧 O(全量) 成本。要么按 `snapshot_every` 采样，要么由 `_snapshot()`（`core.py:279-294`）顺带产出，并在 §1.2 字段表写"digest = 最近一次快照摘要"。

### R3-B2（P3/P5）禁用集实测命中 22 个方法，白名单只有 4 个；表外 5 处；`/api/streams` 不存在

用 `ast` 遍历 `run.py` 全部 `Attribute` 节点，按 §1.5 的 12 项禁用集统计（完整表见附录 A）：

- 命中 **22 个方法**；
- §1.5 白名单 = "四个方法（图校验与装配 / 持久化 / 恢复 / 补流注册）" ⇒ **18 个方法直接红**：`register_timers / inject / submit_event / inject_order / _track_slots / lag_view / inject_fault / _monitor_metrics / _archive_replay / replay_payload / _stream_views / _five_segment_view / graph / telemetry / data_source / _metrics_stats / _api / _run_once_demo`。

**表外 5 处（§1.4 九行没有，AST 会红）**：

| 位置 | 端点 | 直读 |
|---|---|---|
| `graph()` `1644-1760` | `/api/graph` | `engine.body_table` 1659/1668/1710、`engine.graph_version` 1747 |
| `_body_view()` `1578-1633` | `/api/graph`（卡片，`1653` 调用） | `body.stats()` **1627**（**不在 12 项禁用集里 → 规则漏检**）、`_five_segment_view` 1629 |
| `lag_view()` `969-…` | `/api/lag` | `engine.body_table` 1010 |
| `replay_payload()` `1441-1453` | `/api/replay` | `store.digest()` 1451 |
| `_api()` `2129/2145`、`_run_once_demo()` `2560-2652` | `/api/control`、`/api/inject`、CLI 自检 | `engine.iteration`、`bus.stream("demo.in").stats()`、`store.*`、`timer.snapshot_now`、`body_table` |

**两处端点归属写错**：

- §1.4 第 8 行"`/api/streams`（1751）"：**仓库没有这条路由**（全文件 44 处 `/api/*` 字面量，`/api/graph`、`/api/telemetry`、`/api/lag`、`/api/replay`… 均无 `/api/streams`）。1751 在 `graph()` 内 → 端点 = `/api/graph`。
- §1.4 第 9 行"1629 消费端"：1629 在 `_body_view` 内，`_body_view` 被 `graph()` 在 1653 调用 → 端点 = `/api/graph`。

**判定**：按现文实现，`tests/test_no_direct_engine_reads.py` **当天必红**；若把白名单扩到 10 个装配/注入方法，`graph / lag_view / replay_payload / _api / _body_view` 仍红。P3 的"逐点裁决"在数量上仍未闭合（第二轮我说"六组"，v3 改到九组，实际 22 个方法/9 组端点 + 5 处表外）。

**最小修法（二选一，必须落纸）**：

- (a) 表补 5 行（`graph` 的结构枚举 + `graph_version` / `_body_view.stats` / `lag_view` / `replay_payload` / `_api` 两处 + `_run_once_demo`）；禁用集补 `body.stats`（或明确"端点读体 stats 者一律改读 MonitorBody"）；白名单按**方法名逐一列名**（10 个：`_mount / register_timers / inject / submit_event / inject_order / inject_fault / expand_config / _track_slots / persist_snapshots / restore_snapshots`）+ 演示 `_run_once_demo`。
- (b) AST 作用域限定到"§1.4 表内端点方法与视图方法"清单（12 个），装配/注入/持久化/演示白名单列名，且**端点清单与表一一对应**（表改一处，测试清单跟着改，否则又漂）。

### R3-B3（P4/P7）三处硬错，各自让自家验收跑不通

**(1) `_body_dict` 不在 `run.py`，在 `config/graph.py:2722`。**

实测：`run.py` 无此方法（`def _body_dict` 不存在；`System` 无该属性）；真身是 `config/graph.py:2722 def _body_dict(body, state=None)`，被 `dsl_to_dict`（`:2773`）用于 `/api/graph.design`，递归用于子体（`2749`）。

- `spec.md:76`："`run.py _body_dict` 暴露全部" ❌（写错文件）。
- `tasks.md:15`："`run.py _body_dict` 暴露 version/contract/…" ❌。
- `checklist.md:14`：`s=run.System(...); s._body_dict('designer')` ❌ → `AttributeError`。
- `checklist.md:51`：`git diff HEAD -- run.py | grep -c "_body_dict"` → 恒 0（看错文件），"并行约束：`_body_dict` 未改"**形同虚设**。

修：三处改指 `config/graph.py:2722`；`checklist:14` 改 `python -c "from config.graph import _body_dict; print(sorted(_body_dict(<body>).keys()))"`；`checklist:51` 改 `git diff HEAD -- config/graph.py | grep -c "_body_dict"`。

**(2) `definitionVersion` 与 doc C §2.1:47-48 相反，且 `schemaVersion` 丢失。**

doc C 原文（本轮实读）：

```
47: version:      语义化版本（定义版本）
48: schemaVersion: 定义元模型版本
```

`spec.md:76` 却把 `version` 保留为 `"1"`（"体级 schema 版本"）—— 这其实是 doc 的 `schemaVersion`；另造 `definitionVersion` 承接 doc 的 `version`；doc 的 `schemaVersion` 直接消失。这是"定义即数据"里与文档**字段语义相反**的一处，而 §9 偏离声明只有 YAML→JSON、Task 18、artifacts 入库三条，**没有这一条**。

修（首选按 doc）：`version` = 定义 semver（doc:47）、`schemaVersion` = 元模型（doc:48）、体级状态版本用 `state.version`（doc C:59）。如坚持现命名，§9 必须加一行"字段命名偏离 doc C §2.1:47-48"+理由（否则 v6 的定义导入/导出、semver 破坏性检测会按错字段读）。

**(3) `tasks 12.7③` 的"逐字对应"没有对象。**

doc C §9:338-348 只有角色名（注册/校验/测试/生成/控制/视图×3/控制），**没有 subscribe/produce**。`12.7③` "各体 subscribe/produce 与 doc C §9:340-348 逐字对应"不可验证；`GateBody` 的 `GateRequestEvent/GateResultEvent` 是本规格新定义的契约，文档里没有。
修：③拆 ③a 角色文本与 §9:340-348 逐字一致（9 行可比）；③b subscribe/produce 与 spec §3 九体表自洽（新事件需在表里标注"本规格定义"）。

**(4) 引用小错**：`§4.1:170-179 四入口` 实为 **§4.2:170-179**（doc C:170 段标题即 "4.2 四个入口，同一管线"）。其余新增引用全部为真（见 §6）。

### R3-B4（G6）五条验收命令实测跑不通/恒真/恒假

| 条目 | 原文命令 | 实测 | 应改为 |
|---|---|---|---|
| 0.2 | `grep -c "^def test_" tests/*.py \| awk -F: '{s+=$2} END {print s}'` | **0**（48 个测试文件全是缩进 `    def test_`；python 复核 col0=0 / 缩进=1503；spec `:13` 自己也写 1503） | `python -c "import glob,re;print(sum(len(re.findall(r'^\\s+def test_',open(f,encoding='utf-8').read(),re.M)) for f in glob.glob('tests/*.py')))"` → 1503 |
| 5.2 | `b[0].get('timers',[])` | 两个错：`_body_view`（`:1604-1633`）字段表**无 `timers`**（只有 `timer`，`_timer_info(entry)`）；`if 'designer' in x` 判的是 dict 的**键**，永远 False → `b` 为空 → `IndexError` | `x.get('id','')` 过滤 + 读 `timer` 字段（或先在 1.5 把 timers 列进卡片） |
| 2.11 | `grep -n "_MODULE_DEPENDS" config/linter.py` → 含 4 旧 + 新增 6 | `linter.py:802` 只有 4 条**依赖对**（`view→produce / ui→view / control→subscribe / observe→produce`）；#4/#7/#8 是结构声明规则（children-declared / snapshot-schema / migration-declared），**不可能**出现在该 dict | `grep -c "def _rule_" config/linter.py` ≥10，或只用"20 用例全绿" |
| 4.4 / 11.1 | `grep -E "RegistryBody\|AuditBody\|GateBody"` 于 `/api/graph` | 卡片只给 `id/label/type/role`，`type` 是 DSL 工厂名（`getattr(body,'dsl_type','leaf')`），类名不出现 → 恒假 | grep 九体 **id**（与 spec §3 表 id 列一致） |
| 0.1 / 5.1 | `git add -A && git commit …`；`mv ui /tmp/ui.bak && python -c "import run" && mv /tmp/ui.bak ui` | bash-only；PS 5.1 无 `&&`、`mv` 是 `Move-Item`、无 `/tmp`；且 `&&` 短路 → import 失败时 `ui/` 留在 `/tmp`，仓库半残 | 统一标 **Git Bash**，或 PS 等价（`if ($LASTEXITCODE -eq 0)`、`Move-Item`、`$env:TEMP`）；5.1 改 python 脚本 rename 两次（`finally` 还原） |

**另**：`6.3` 的命令列出 `def data_source / _metrics_stats / _monitor_metrics / _stream_views / _five_segment_view / _archive_replay` 六个函数"已改读事件"，但 §1.4 第 2/3 行要求**删除** `_monitor_metrics`（并入第 1 行）与 `_archive_replay`（1358-1383 删）⇒ 命令与裁决冲突，实现后 grep 只会看到四个。

### R3-B5（并行边界）`§8:131` 与 §1.4 九行冲突

`spec.md:131` / `tasks.md:95`：

> Task 6 只触碰 `run.py` **`telemetry()/_monitor_metrics()/_archive_replay()` 三方法体**+新增文件，禁改 `_body_dict`。

但 §1.4 表内还要改：`data_source()`（`:49` 第 6 行）、`_metrics_stats()`（`:50` 第 7 行）、`_stream_views()`（`:51` 第 8 行）、`_five_segment_view()`（`:52` 第 9 行）、删 `run.py:722` 调用、新增 ReplayBody 与 `SourceProgressEvent/SourceSummaryEvent`（`:46/49`）。⇒ 白名单与实际改动面差 4 个方法 + 1 处删除 + 2 个新事件。

修：改为"Task 6 触碰 `telemetry/_monitor_metrics/_archive_replay/data_source/_metrics_stats/_stream_views/_five_segment_view` 七方法体 + `pump` 一处删除 + 新增文件"，或按 6.x 子任务分列各自白名单。

---

## 5 必修（非阻断，但不改实现期必踩）

| # | 问题 | 修法 |
|---|---|---|
| MF-R3-1 | `sys.metrics` 恒注册后，`dsl_to_dict`（`graph.py:2773`）与 `_stream_views`（`run.py:1485`，读 `compiled.streams`）会把它带进 `/api/graph.design.streams` 与 streams 面板；§1.6 白名单只覆盖 `watermarks`+`backtest.events` 两处 | 补第三/四处，或给 `StreamSpec` 加 `internal=True` 在**所有外向视图**统一过滤（doc A §9.7 界面只读体 state） |
| MF-R3-2 | `_api` `2129` `system.engine.iteration` 在 `/api/control` 重写后仍需返回 iteration ⇒ AST 仍红 | 写明 iteration 新来源（ControlEvent 结果 / MonitorBody state），并把"读"也写进 2.6a 的 AST 断言（现在只禁 `Assign`） |
| MF-R3-3 | `12.7①` "TYPE_FACTORIES 九类注册" vs §7 "**+ReplayBody**" | 说明九体 = doc C §9 平台组件（ReplayBody 是数据管线体、另注册），断言改"九体 id 全在 + replay 另注册" |
| MF-R3-4 | §1.2 未给 `watermarks` 元素结构 | 引用 `StreamQueue.stats()`（`bus.py:84-97`）十键，断言写"每元素含 `stream/backpressure/watermark`" |
| MF-R3-5 | golden 对 **list 值** 无比较语义 | 写"剥离 `sys.metrics` 后逐元素与基线一致"（而非整表全等） |
| MF-R3-6 | `0.1 git add -A` 会把 `.trae/specs/*`、脚本等一并入库 | 限定声明路径，或 `.gitignore` 排除探测脚本 |
| MF-R3-7 | §10 "留下一 spec" 是"后续"式逃生 | 给出后继 spec 名（占位 `deferred-h10-h23`）+ Task 22 检查该文件存在 |
| MF-R3-8 | 2.11 表末备注需补一句 | "#4/#7/#8 走结构断言，不进 `_MODULE_DEPENDS`"，免得实现者找不存在的键 |
| MF-R3-9 | `_track_slots`(824)/`inject_fault`(1182) 读 `engine.body_table` 属"结构枚举"，但 §1.5 白名单没点名 | 归入装配白名单并注明"只枚举体身份，不读运行期数据" |

---

## 6 引用核对（本轮逐条实读文档原文）

| 引用 | 文档原文 | 结论 |
|---|---|---|
| A §7.1:245 / :249 | `subscribe: MetricEvent, …`；"看板不直接读引擎内部，不另建数据通道" | ✅ 精确 |
| B §3.3:165-174 | 十条逐条（produce-off / subscribe-off / inner-child / children / view→produce / ui→view / snapshot→schema / migration→version / observe→produce / control→subscribe） | ✅ 十条全对，2.11 表逐行一致 |
| C §4.1:153-160 | `createDefinition / updateDefinition / deleteDefinition / validateDefinition / testDefinition / generateArtifacts / publishDefinition` | ✅ 七函数全对 |
| C §4.1:162-168 | 六项强制（乐观锁/schema/linter/一致性/门禁/审计） | ✅ |
| C §2.1:43-54 | `version`（定义版本）:47、`schemaVersion`（元模型）:48、`contract:{signature,lifecycle,fnRef}`:51-54 | ✅ 原文如此（与 B3.2 的命名相反问题成立） |
| C §9:338-348 | 九组件 + 角色（无 subscribe/produce） | ✅（因此 B3.3 成立） |
| C §2.1 标题号 | `4.2 四个入口，同一管线` 在 :170 | §4.1:170-179 应为 §4.2 |
| 前轮已核（本轮未重读） | C §3.3:139-147 七层、§5.1 八层、§6.4:253-257 产物头、§8:325-334 六态、§7.1:267-278 十一工具、B §4:178-193 十四组合、D H10:299 / H19:308 | 维持前轮结论 ✅ |

资产核对：`engine/bus.py` `StreamSpec`:24-37、`add_stream`:106、`stream()`:114、`push`:128-130、`watermarks`:148-150、`backpressure_total`:152-154、`StreamQueue.stats`:84-97；`engine/core.py` `__init__`:30-62、`iterate`:146-165、`_tick`:167-192、`_snapshot`:279-294；`config/graph.py` `build`:2450-2472、`_validate_streams`:2474-2481、`stream_map`:2655、`_body_dict`:2722、`dsl_to_dict`:2755-2775；`config/linter.py` `_MODULE_DEPENDS`:802（恰 4 条）；`run.py` 全部行号见附录 A。

---

## 7 修订后放行条件（P1'–P8'）

| 条件 | 级别 | 判据（可执行） |
|---|---|---|
| **P1'** | 阻断 | 注册落点改 `config/graph.py:2655` 之前（先过 `_validate_streams`）；`StreamSpec(...)` 用真实签名（`schema` + `buffer=BUFFER_LATEST` + `capacity=<整数>`）；`metrics_stream` 由 `Engine.__init__` 参数传入、`System._mount` 按"该图有无体订阅"计算；**单一抑制口径**；删掉"订阅表空不发"或改写为装配侧语义；"`_publish_metrics` 紧随 `iterate()`"写死以保 2 hunk；`digest` 采样口径写明 |
| **P2'** | 阻断 | §1.2 补 `watermarks` 元素结构（`bus.py:84-97` 十键），M7/6.4 断言按元素键写 |
| **P3'** | 阻断 | §1.4 补 5 行（`graph`/`_body_view.stats`/`lag_view`/`replay_payload`/`_api`+`_run_once_demo`）；端点归属 `streams`→`/api/graph`、`1629`→`/api/graph`；禁用集补 `body.stats` 或写明例外；外向可见性统一（MF-R3-1） |
| **P4'** | 阻断 | `12.7③` 拆 ③a/③b；`12.7①` 与 `+ReplayBody` 口径统一（MF-R3-3） |
| **P5'** | 阻断 | 白名单**按方法名列全**（10 个装配/注入/持久化/恢复 + `_run_once_demo`）；端点 12 个与方法名一一对应；AST 作用域写死（方案 a 全文件 / 方案 b 端点清单） |
| **P6'** | — | 保持（`PATCH ≡ kind=patch_definition`、500 负例、`Object.keys(window.DS)`） |
| **P7'** | 阻断 | `_body_dict` 三处改 `config/graph.py:2722`；`definitionVersion` 按 doc C §2.1:47-48 改或以 §9 偏离声明补；`§4.2` 标题号；行数 460（或删） |
| **P8'** | 阻断（新，G6） | checklist 每条命令在 **Git Bash** 实跑一次并填实测期望：0.2=1503、5.2 用 `timer`、2.11 改判据、4.4/11.1 用九体 id、0.1/5.1 环境口径、6.3 与第 2/3 行一致、`_body_dict` 改文件 |

---

## 8 附录 A：`run.py` 禁用集实测（22 方法）

| # | 方法 | 命中行 | 命中的禁用 API | 分类 | 处置 |
|---|---|---|---|---|---|
| 1 | `_mount` | 367 | `engine.body_table` | 装配 | 白名单 |
| 2 | `register_timers` | 594 | `engine.body_table` | 装配 | 白名单 |
| 3 | `inject` | 612 | `bus.streams` | 注入 | 白名单 |
| 4 | `submit_event` | 638 | `bus.streams` | 注入 | 白名单 |
| 5 | `inject_order` | 664/665 | `engine.body_table` / `bus.streams` | 注入 | 白名单 |
| 6 | `_track_slots` | 824 | `engine.body_table` | trace 采样 | 白名单（仅结构枚举） |
| 7 | `lag_view` | 1010 | `engine.body_table` | 端点 `/api/lag` | **表外** |
| 8 | `inject_fault` | 1182 | `engine.body_table` | 故障注入 | 白名单 |
| 9 | `persist_snapshots` | 1218/1234/1236/1242/1251 | `store.ids`/`bus.streams`/`bus.peek`/`engine.iteration`/`engine.body_table` | 持久化 | 白名单 |
| 10 | `restore_snapshots` | 1285/1301/1310/1324/1329/1330 | `body_table`/`iteration`/`streams`/`store.digest` | 恢复 | 白名单 |
| 11 | `_monitor_metrics` | 1337/1347/1349/1354/1355 | `watermarks`/`body_table`/`snapshot_now`/`ids`/`total_bytes` | 端点 | 删（第 2 行） |
| 12 | `_archive_replay` | 1361 | `engine.body_table` | 端点 | 删（第 3 行） |
| 13 | `replay_payload` | 1451 | `store.digest` | 端点 `/api/replay` | **表外** |
| 14 | `_stream_views` | 1486 | `bus.stream(*).stats` | 端点 | 删（第 8 行） |
| 15 | `_five_segment_view` | 1547 | `bus.stream(*).stats` | 端点 | 删（第 9 行） |
| 16 | `graph` | 1659/1668/1710/1747 | `body_table`×3 / `graph_version` | 端点 `/api/graph` | **表外** |
| 17 | `telemetry` | 1799/1807/1832/1833/1836/1837/1838/1839/1868/1869 | 全部 12 项中的 10 项 | 端点 | 删（第 1 行） |
| 18 | `data_source` | 1884（+1887 `body.stats` 不在集合） | `engine.body_table` | 端点 | 删（第 6 行） |
| 19 | `_metrics_stats` | 1898（+1901 `body.stats` 不在集合） | `engine.body_table` | 端点 | 删（第 7 行） |
| 20 | `expand_config` | 1951 | `engine.body_table` | 补流注册 | 白名单 |
| 21 | `_api` | 2129/2145 | `engine.iteration` / `bus.stream(*).stats` | 端点 `/api/control`、`/api/inject` | **表外** |
| 22 | `_run_once_demo` | 2570/2572/2574/2577/2603/2604/2652 | `store.*`/`snapshot_now`/`iteration`/`backpressure_total`/`body_table` | CLI 自检 | 白名单 |

合计：白名单类 10（#1-5、8、9、10、20）+ 演示 1（#22）= 11；表内删除 7（#11、12、14、15、17、18、19）；**表外 4（#7、13、16、21）**。§1.5 只认 4 个白名单 ⇒ 18 红。

---

## 9 附录 B：下一轮核对指纹（供你自查）

```
spec.md     20494 B  163 LF  AAC7C752C8DE4487CA01688D9CCF033B2FAEA10140F2862CEFE2637CAEAD58DD
tasks.md    18895 B  154 LF  9CFE5692505B104805C84F227E2EBC6A65D5FEBDA37D193C56457A10AC57E0F4
checklist.md11786 B   95 LF  B1D970F53C518E3A22638E30D261B0A544307FD9AF7048069B429F8E1816043B
```

---

## 10 给实现者的最小编辑清单（改完即可进第 4 轮）

1. `spec.md:3`：283 行 → 460 行（或删行数）。
2. `spec.md:27`：注册改 `config/graph.py:2655` 之前；`StreamSpec` 补 `schema`/`buffer=BUFFER_LATEST`/`capacity=<整数>`；删"编译产物写 engine 属性"。
3. `spec.md:29`、`tasks:97④`：测试拆 A/B，前提改为"图内无体订阅 sys.metrics"，不写"图不含该流"。
4. `spec.md:34` 或 `tasks:97②`：删掉其中一个抑制口径（建议留 `metrics_stream`，把"订阅表空不发"改为装配侧传 None）。
5. `spec.md:30`、`checklist:53`：写"`_publish_metrics` 紧随 `iterate()` 定义、调用点放 iterate 尾部"。
6. `spec.md:30`、§1.2 字段表：`digest` 采样口径。
7. `spec.md:44-54`：补 5 行；第 8 行端点改 `/api/graph`，第 9 行消费者改 `_body_view → /api/graph`。
8. `spec.md:58`：白名单改按方法名列 10 个 + `_run_once_demo`；端点 12 个与方法名一一对应；禁用集补 `body.stats` 或写例外。
9. `spec.md:76`、`tasks:15`、`checklist:14/51`：`_body_dict` → `config/graph.py:2722`。
10. `spec.md:76`：`version/schemaVersion` 按 doc C §2.1:47-48，或 §9 补偏离。
11. `tasks:12.7③`、`spec.md §3`：拆 ③a/③b；①②口径（MF-R3-3）。
12. `spec.md:131`、`tasks:95`：三方法 → 七方法 + pump 删除 + 新事件。
13. `checklist:7`（0.2）、`40`（5.2）、`22`（2.11）、`34`（4.4）、`74`（11.1）、`39`（5.1）：按 §4 B4 表改命令与期望。
14. 全 checklist：标注 **Git Bash**（或给 PS 等价），并实跑补实测值。

---

**第 4 轮我会做什么**：只核 P1'–P8' 这 8 条（含新增的 5 处表外与 22 方法白名单），并确认 `_probe` 复测不再出现"表外直读"；其余 141 条审计结论不动。这 5 组闭合即放行，不需要再改架构。
