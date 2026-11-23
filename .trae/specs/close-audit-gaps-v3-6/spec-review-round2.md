# 规格复审（第二轮）结论：**不通过**（窄口径）

审核对象：`.trae/specs/close-audit-gaps-v3-6/` v2 —— `spec.md`(17,414 B/131 行)、`tasks.md`(14,611 B/128 行)、`checklist.md`(9,651 B/84 行)、`spec-review-round1.md`(52,975 B/283 行)
唯一判据：四份设计文档（A/v3.0、B/v4.0、C/v5.0、D/v6.0）
方式：只读。**本轮未修改仓库任何文件**（`git status --porcelain` 仍 116 项，HEAD 仍 `ea778c6`，无新提交）。

---

## 0 先给结论的形状

v2 是**实质性重写**，不是打补丁：R1 指标通道写死、M5 例外删除、5.5 UI 纯渲染化、九体入表、Task 0 基线、MF-1~25 逐条结论、验收改"命令+期望输出"——我第一轮 7 个门槛里有 **4 个（G2/G3/G6/G7）基本落实**，G5 落实 3/4，G4 落实"范围"但没落实"可验"，**G1 仍未落实（架构级）**。

所以判**不通过**，但要说清楚性质：**缺口全部是判据级与一致性级，不是方向级**。按 R2-B1~B4 + R2-M1~M10 改完（工作量约半天，不动一行实施代码），可以直接放行。

**核验声明**：`spec-review-round1.md` 与我的原件逐字节一致（52,975 B / SHA256 `5D882C08…DEBF5EB`，本轮重核 ✅）；v2 声明的基线（HEAD `ea778c6`、116 项、`engine/`+`sdk/` 干净、1503 测试）**全部复核为真**；`checklist.md:7` 的 1503 计数命令我**实测通过**（输出 `1503`）。

---

## 1 逐门核对表（G1–G7）

| 门 | 判定 | 依据 | 缺口 |
|---|---|---|---|
| **G1 指标通道（R1）** | **未落实** | `spec.md:16-24`、`tasks.md:53-59`、`checklist.md:53-59` | **4 处**：流注册/崩溃（B1）、M7 与 6.2 语义冲突（B2）、六组直读无替代链路且漏第 7/8 组（B3）、`checklist.md:54` 的 grep **物理上不可能通过**（M1） |
| **G2 M5 零引擎改动** | **落实，但判据自相矛盾** | `spec.md:34`、`tasks.md:20`、`checklist.md:16` | M5 结论正确（我复核 `engine/core.py:285-291` 仍成立）；但 `checklist.md:11/16` 的 `git diff --quiet HEAD -- engine/` 与"Task 6∥Task 1 且 Task 6 改 engine/core.py"冲突 → 谁先合并谁把对方的门打红（M2） |
| **G3 UI 纯渲染化** | **落实** | `spec.md:42`、`tasks.md:46-54`、`checklist.md:47-51` | 2 处收紧：`PATCH /api/definitions` 与 `POST /api/designer/event` **双写路径**未统一（M3）；`grep dsCommitText(` 是函数名判据，改名即过（M4） |
| **G4 九体 9/9 + H24 升 P0** | **范围落实，验收不可信** | `spec.md:44-56`、`checklist.md:36/38/65/66/67` | 九体全部有落点 ✅、H24 升 P0 ✅；但验收全是 `grep -rn "class X" bodies/` ≥1 → **9 个空类即 9/9**，正是 MF-4 要消灭的 🎭（B4） |
| **G5 M7/M8/M9/M11** | **3/4 落实** | `tasks.md:23-26`、`checklist.md:17-21` | M8/M9/M11（含 ControlEvent）✅；**M7 与 6.2 冲突未解**（B2）；2.11 "linter 4→10 条"未枚举 → 不可证伪（M5） |
| **G6 MF-1~25 逐条** | **落实（表齐、结论齐）** | `spec.md:103-131` | 2 处引用错（`spec.md:3` 的"460 行"、`spec.md:49` 的 ValidatorBody 契约出处）+ 1 处标注失实（MF-14 标"采纳"实为部分）+ 欠账登记缺位（M6/M7） |
| **G7 Task 0 基线** | **落实** | `tasks.md:5-7`、`checklist.md:5-7` | 命令实测 ✅；补 1 项：Task 6.4 的"改动前 golden"没有采集任务（M8）；`git add -A` 会纳入 87 个生成物需声明（M8） |

---

## 2 阻断项（4 条）

### R2-B1｜G1：`sys.metrics` 从未被注册 —— R1 按字面实现会让**每一张现存图**在第一个 tick 崩溃

- **位置**：`spec.md:20`（"向 **DSL 已声明的指标流**发布"）、`tasks.md:55`（6.2）。
- **证据**：
  - `engine/bus.py:128-130`：`push(stream, event)` → `return self.stream(stream).push(event)`；`stream()`（`bus.py:114`）对未注册流名**抛 KeyError**。`engine/core.py:136` 的 `Engine.submit` 同路径。
  - 全仓代码检索 `sys.metrics` = **0 命中**（`run.py`/`engine/*.py`/`config/*.py`/`ui/*.js`/`bodies/*.py`/`tests/*.py`）。也就是说**没有任何一张 DSL 声明过这条流**——包括 `config/graph.py` 的 `BUSINESS_DSL`（91 体）、`tests/` 里上百张内联图、`artifacts/designs/*.json`。
  - `spec.md:20` 只写了"**订阅表为空则不发**"。这是**分发**条件，不是**注册**条件；`KeyError` 发生在注册检查，早于分发。
- **后果**：实施者只有三条路——(i) 每张 DSL 手工补流（上百个文件，且用户新建的图仍会崩）；(ii) 在 `config` 层全局注册（正确，但规格没要求，且必须同时定"引擎怎么知道流名"）；(iii) 在引擎里 `if stream in bus.streams()`（把检查塞进引擎热路径，且是字符串判断）。规格把选择权留给实施者 = 把架构决定留给实施者。
- **修法（写进 `spec.md` §1.1 与 `tasks.md` 6.2）**：
  1. `config/graph.py` 在 `_CompileContext.build` 收尾处注册系统流：`if "sys.metrics" not in bus.streams(): bus.add_stream(StreamSpec("sys.metrics", capacity=…, policy="latest"))`（`bus.add_stream` 已存在，`engine/bus.py:106`）；**编译产物把流名写进引擎属性** `engine.metrics_stream = "sys.metrics"`。
  2. 引擎侧 `__init__` 设 `self.metrics_stream = None`；发布块首行 `if not self.metrics_stream: return`。**引擎不认识任何流名**（流名是数据），这也是 doc B §2.2:117「引擎代码行数为常数」的形式化。
  3. 验收新增 `tests/test_metrics_stream_absent.py`：构造一张**不含** `sys.metrics` 的 DSL → 跑 1 帧 → 退出码 0、`/api/telemetry` 200、该图 `watermarks` 与 `backtest.events` 中**均无** `sys.metrics`（白名单对两处都生效，不止 `watermarks`）。
  4. 把"≤15 行"改成**结构判据**：`git diff HEAD -- engine/` 仅 1 个方法 + 1 处调用；`grep -E "modules|observe|snapshot_off|persist|migration|control" <(git diff HEAD -- engine/core.py)` → 0 命中。行数是脆弱判据（格式化即失败），结构才是 doc B §2.2 的要求。

### R2-B2｜G1+G5：`tasks 2.7`（M7）与 `checklist 6.2`（R1）**在同一流上互相否定**

- **位置**：`tasks.md:24`「M7 observe=off：该体不产出 MetricEvent（**指标流计数 0**）」 vs `spec.md:20`/`tasks.md:55`「引擎每拍向指标流发布一条 MetricEvent」。
- **证据**：两条判据指向同一个流名（规格只有 `sys.metrics` 一个指标流）。引擎每拍必发 ⇒ 指标流计数恒 ≥1 ⇒ **2.7 的"计数 0"永远不可能绿**；反之若按 2.7 收窄成"该体的指标消失"，则 2.9 的"M7 指标流计数"与 6.4 的"`sys.metrics` 白名单整条排除"又说不通。
- **文档判据**：doc B §3.1:144「observe 关：不产出指标事件」+ §3.3:173「observe 开 → 必须 produce 开（**指标是事件**）」——文档说的是**体侧**指标；doc A §7.1:245 `DashboardBody.subscribe: MetricEvent` 说的是**看板消费**。二者共用 `MetricEvent` 类型，但**来源不同**。
- **修法**：在 `spec.md` §1 增加一行**事件规格**：`MetricEvent` 必带 `source` 字段 —— `"engine"`（R1 系统计量，无条件）或 `<body_id>`（observe 模块门控的业务指标）。同时改四处措辞：`tasks.md:24`（2.7）→「`sys.metrics` 中 `source==<body_id>` 的条目数：observe=off → 0，observe=on → >0」；`tasks.md:26`（2.9）、`checklist.md:19/21`（2.7/2.9）同；`checklist.md:57`（6.4）→「`source=="engine"` 条目存在且字段齐全；整条 `sys.metrics` 不进 telemetry 输出」。这样 M7 才是**可执行且不可伪造**的。

### R2-B3｜G1：六组直读点只写了"删"，没写"谁替代" —— 删完 `/api/data_source`、`/api/metrics`、回放归档全部失效

- **位置**：`spec.md:23`、`tasks.md:54`（6.1）、`checklist.md:54`。
- **证据（逐点，全部本轮实测）**：
  | 直读点 | 现在被谁用 | 读的东西能不能从事件恢复 | 删掉后的后果 |
  |---|---|---|---|
  | `run.py:1882-1894` `data_source()` | `/api/telemetry`（`1860`）与 `_backtest` 视图（`1452`） | **不能**：读 `body.stats()` **和 `body.meta`**（`tdx_dir`/`csv_path`/`requested_start`/`requested_end`），`meta` 是**实例属性、不在 state**，体不发事件就永远拿不到 | `/api/data_source` 返回 `{}` |
  | `run.py:1896-1901` `_metrics_stats()` | `1422`、`1866` | 不能：读 `metrics.performance` 的 `stats()` | 绩效面板空 |
  | `run.py:1358-1383` `_archive_replay()` | `722`（泵循环内） | 不能：读 `source.state["index"]` 做归档 | 回放归档停摆 |
  | `run.py:1334-1356` `_monitor_metrics()` | `1840` | 能（并入 MonitorBody） | telemetry 少一段 |
  | `run.py:1799/1807-1822/1832-1870` | telemetry 自身 | 能 | — |
  | **`run.py:1482-1491` `_stream_views()`（被 `1751` 调）** | 另一端点（`streams` 列表） | 不能：读 `bus.stream(spec.name).stats()` | **规格"六组"漏了它** |
  | **`run.py:1505-1551` `_five_segment_view()`（被 `1629` 调）** | 另一端点 | 不能：`1547` 读 `bus.stream(name).stats()` 的背压 | **规格漏了它** |
- **结论**：spec 把"清直读"当成"删代码"，但其中 **4 处有生产端缺口**（`meta`、`stats()`、`index`、bus stats），删了就是功能回退；实施者一定会把直读加回来换成另一种写法——**这轮修完就是新的 🎭**。而"第六组之外"还有 `_stream_views`/`_five_segment_view` 两组直读，`checklist.md:54` 的扫描会把它们扫出来，但 `spec.md:24` 的"允许保留"清单里没有它们 ⇒ 实施者面对**两条互相矛盾的指令**。
- **修法**：`spec.md` §1.4 改成一张**四列表**（直读点 / 现用途 / 替代生产者 / 替代消费者·端点归属），逐点给结论。已可定的：
  - `data_source`：`data.market_source` 在 `observe` 开时发 `SourceSummaryEvent{stats, meta}`（**必须含 meta 四字段**，否则功能不可能等价）；`/api/telemetry.data_source` 与 `_backtest` 均改读 MonitorBody state。
  - `_metrics_stats`：`metrics.performance` 发 `MetricEvent{source:"metrics.performance", …}`；端点读 MonitorBody。
  - `_archive_replay`：改由 `SourceProgressEvent`（或新 `ReplayBody`）消费；若判定该功能属"平台装配"，则**明确写入允许边界**（`spec.md:24` 允许清单加 `run.py:722/1358-1383`），别让实施者猜。
  - `_stream_views`/`_five_segment_view`：要么并入第六组（改成读 DSL + MonitorBody 的 stream 表），要么写明"结构视图只准读 DSL 的 streams 声明，不准读运行期 `stats()`"并给出对应实现要求。**二者必须择一，不能只写"六组"。**

### R2-B4｜G4：九体验收 = `grep class` ⇒ 9 个空类即 9/9

- **位置**：`checklist.md:31`（`grep "class GeneratorBody"`）、`:36`（GateBody）、`:38`（RegistryBody/AuditBody）、`:65`（TesterBody）、`:66`（DefinitionBrowserBody/AuditBody）、`:67`（AiGatewayBody）、`:17`（ControlEvent）。
- **文档判据**：doc C §9:336-348 给的是**统一体角色**（注册/校验/测试/生成/**控制**/视图×3/控制），doc C A20:374「管理平台自身也遵循同一规范」，doc D H24:313「界面本身是统一体…**运行在同一引擎**」。定义空类不构成"统一体"。
- **为什么这不是苛求**：本轮实测 `bodies/view.py`、`bodies/delay.py` 已是"有类无注册"的先例——定义即过的话，仓库现在就能刷出 9/9 而平台一条事件链都不通。
- **修法**：新增 `tests/test_platform_bodies.py`，五条断言（`grep` 降为辅助）：
  1. 九个类名均在 `config/graph.py` `TYPE_FACTORIES` 注册（可被 DSL 编译）；
  2. 平台自身 DSL 编译后 `/api/graph` 的 `bodies` 含九个 id（运行在同一引擎）；
  3. 每体 `subscribe`/`produce` 与 doc C §9:340-348 的角色**逐字对应**（GateBody 控制、AuditBody 视图且订阅全部变更、ProblemViewBody 视图、DefinitionBrowserBody 视图、AiGatewayBody 控制且白名单）；
  4. 每体六项骨架齐全（复用 `tests/test_skeleton_fn.py` 的断言函数，不另写）；
  5. 至少一条端到端链：`DefinitionChangedEvent → RegistryBody → IndexUpdatedEvent → DefinitionBrowserBody` 的 state 有计数。
  `checklist.md` 对应 6 处改为"`python -m unittest tests.test_platform_bodies -v` 全绿 + 九体 id 出现在 `/api/graph`"。

---

## 3 必改项（非阻断，但放行前要落地）

### R2-M1｜`checklist.md:54` 的扫描命令**不可能通过**，必须重写
- 现值：`grep -n "bus\.\|timer\.snapshot_now\|hasattr(self,'bus')" run.py` → **0 命中**。
- 实测：`run.py` 有 **16 处** `self.bus.*` —— `streams`×6（`612/638/665/1234/1324/1869`）、`stream`×4（`1486/1547/1869/1943`）、`watermarks`×2（`1337/1837`）、`add_stream`×2、`backpressure_total`×1（`1836`）、`peek`×1（`1236`）。其中 `612/638/665/1324/1943`（装配与图校验）、`1234-1236`（快照 inflight 落盘）是**允许边界内的正当用途**，`0 命中` 永远做不到；而 `hasattr(self,'bus')` 在 `run.py` 里本就不出现，这条是空条件。
- 改法：用 AST 断言替代 grep —— `tests/test_no_direct_engine_reads.py`：遍历 `run.py` 的 `Call` 节点，禁用集合
  `{bus.watermarks, bus.streams, bus.backpressure_total, bus.peek, bus.stream(*).stats, store.ids, store.total_bytes, store.digest, timer.snapshot_now, engine.body_table, engine.iteration, engine.graph_version}`
  只允许出现在装配白名单行号段（`612-670`、`1204-1268`、`1270-1332`、`1943`）；其余任一处出现即失败。**这才是"全仓扫描"的可执行版本**，也是 doc A §9.7 的形式化。

### R2-M2｜G2 的"engine 零改动"判据与并行冲突
- 现值：`checklist.md:11`（1.2）与 `:16`（2.3）要求 `git diff --quiet HEAD -- engine/` → `0`；`spec.md:96` 又允许 Task 6 ∥ Task 1，而 Task 6 的 R1 块**就是要改 `engine/core.py`**。若 Task 6 先合并，1.2/2.3 必红；若 1.2/2.3 先跑，等于把 Task 6 的引擎部分串行化——并行声明失效。
- 改法：把 R1 的引擎块**独立成 `tasks.md` 6.9**，明确"排在 Task 1/2 验收之后"；6.1–6.8（MonitorBody、端点改读、白名单、测试）仍可与 Task 1 并行。1.2/2.3 的门写成 `git diff HEAD -- engine/ | grep -c '^@@'` → `0`（此时 engine 无任何 hunk）。6.9 完成后该门改为"仅 2 个 hunk 且均属 metrics 块"。**"零改动"的实质是"无模块语义分支、无类型系统改动"**，不是"文件字节不变"——把它写成 byte-level 会逼出"改 `engine/body.py` 之外的地方偷偷加分支"的绕行。

### R2-M3｜G3 的**双写路径**必须统一（doc C §4.1:170「四入口同一管线」/ §7.4:321「禁止旁路」）
- 冲突：`spec.md:61`（P1-8）说检查器提交走 `PATCH /api/definitions/{id}`；`spec.md:42`（5.5）说一切编辑动作走 `POST /api/designer/event`。同一字段（如 `version`）两条写入口、两套乐观锁、两处审计 ⇒ 管线分裂。
- 改法：二选一写死——(i) `PATCH /api/definitions/{id}` 定义成 designer 事件的**传输别名**（同 `kind=patch_definition`、同 `expectedVersion`、同审计记录），HTTP 层不得直通 store；或 (ii) PATCH 仅对"已发布定义"开放且由 `RegistryBody` 处理，画布编辑一律走事件。并在 `tasks.md` 4.5 的对照表里给出完整链路：**UI 动作 → 事件 kind → 处理体 → doc C §4.1 七动作中的哪一个**（现在的 4.5 只写"对照表入证据"，没写链路，实施时无法落）。

### R2-M4｜G3 的函数名判据改成行为判据
- 现值：`checklist.md:48` `grep -n "dsCommitText(" ui/ops.js` → 0 命中。改名 `dsApplyText` 即过，零证明力。
- 改法：加**两向行为断言**：① `/api/designer/event` 被 stub 成 500 时，界面**不得**出现该改动（证明没有本地模型写入）；② 无头浏览器里 `Object.keys(window.DS)` **不含** `model`/`nodes`/`edges`/`undo`/`redo`（只允许 `zoom/panX/panY/grid/snap/sel/temp`）。①比任何 grep 都硬。

### R2-M5｜`tasks.md:28`（2.11）"linter 4→10 条"未枚举
- doc B §3.3:171-176 共 6 条依赖规则，`config/linter.py` 现有 4 条，4+6=10 对得上，但规格没列：**哪 6 条新增、规则名、反例**。不可枚举 = 不可证伪。
- 改法：`tasks.md` 2.11 后附十行表（规则名 / 判据 / 触发反例 / doc 行号），`checklist.md:23` 改为逐条断言。

### R2-M6｜三处引用/标注需修正
1. `spec.md:3`「全文存档 spec-review-round1.md，**460 行**」→ 实测 **283 行**（52,975 B 与哈希都对，只是行数写错）。证据敏感文档里不宜有这种数字错。
2. `spec.md:49` ValidatorBody 契约引「doc C §6.3:244-249」→ 那是 **GeneratorBody**；ValidatorBody 在 **doc C §9:341**。
3. `spec.md:56` ProblemViewBody 无行号 → **doc C §9:346**。
4. `spec.md:120` MF-14 标"采纳"→ 实为**部分采纳**（只落 H2/H3；见 R2-M7）。改为"部分采纳"并列出残余。

### R2-M7｜D 文档 6 条已知欠账必须在**放行前**登记（不能留到 Task 22.1 才暴露）
- 现状：`spec.md` §5.1 要求"审核报告标 ❌ 且未覆盖的逐条列已知欠账"，但**没有表**，等于把发现推迟到实施完成后的复审。
- 实测未覆盖项（本轮逐行核对 doc D:290-314）：**H10:299**（测试失败详情含输入/期望/实际/diff）、**H13:302**（发布向导/门禁/回滚点/发布说明）、**H15:304**（审计时间线筛选/跳转）、**H17:306**（AI 建议卡片一键采纳/拒绝，仅落了网关）、**H18:307**（命令面板/全局搜索）、**H19:308**（底部面板 8 类）、**H23:312**（同一卡片语法）——共 7 条，其中 6 条无任何任务落点。
- **责任划分（我认）**：这几条我第一轮只写在"§5 覆盖矩阵 ⚠️ 备注"里，**没有进 MF 清单**，v2 无从照办。所以本轮**不算 v2 的违规**，但必须在 `spec.md` 新增 §10"已知欠账登记"表（条目 / doc 行号 / 不做的理由 / 后续归属），并让 Task 22.1 直接引用该表；否则复审时会被当成新增 ❌。
- 建议：H10（失败详情四项）与 H19（底部面板）成本低、且直接支撑 P1-10/P1-11，建议并入 Task 10/11 而不是欠账。

### R2-M8｜G7：golden 的"改动前"没有采集任务
- `checklist.md:57`（6.4）要求"既有 9 组键保留 + 类型/语义不变"，但**没有"前"的来源**。Task 6 ∥ Task 1 期间代码一直在动，"改动后"才有 JSON ⇒ 无法对比。
- 改法：`tasks.md` 加 **0.3**：在 0.1 基线提交后、动任何代码前，用同一张图跑 `/api/telemetry` 与 `/api/graph`，存 `evidence/golden/telemetry-baseline.json`、`graph-baseline.json`；6.4 只与该文件对比（并断言 `git log` 显示该文件早于所有实现提交）。
- 顺带：0.1 的 `git add -A` 会纳入 87 个 `artifacts/`（含 `artifacts/refactor/*.json` 运行期文件）。二选一并写进 spec：① 声明"生成物入库以保证可复现"；② 基线只提交源码（`git add` 排除 `artifacts/`，`definitions/` 另行处理）。**不要既提交生成物、又在后面用 `git diff` 判"生成物未变"。**

### R2-M9｜`checklist.md:17`（2.6a）的"字段不再被直改"证不清
- 现值：`grep -n "paused\|window\|interval" run.py` 的 `/api/control` 处理函数内"无直接赋值"——`grep` 分不清**别的函数**里的赋值，也分不清 `setattr`。
- 改法：AST 断言 `/api/control` 分支内不出现对 `self.paused/self.interval/self.window/...` 的 `Assign`；并加行为断言：`POST /api/control{"action":"disable"}` 后，`/api/telemetry` 中该体 `state`/`subscribe` **由某体 fn 改变**（可从 MonitorBody 的 `control_events` 计数看出），而非 System 字段翻转。

### R2-M10｜`spec.md:24` 的"允许保留装配边界"要按行号清单化
- 现在只举 `1251/1285/1301` 三处，实测正当装配/持久化用途至少还有 `612/638/665`（图校验）、`1234-1236`（inflight 落盘）、`1324`（恢复时的流校验）、`1361`（回放归档读 state——按 B3 另行裁决）、`1943`（补流注册）。清单不全 → R2-M1 的 AST 白名单写不出来。

---

## 4 已确认落实（点名，避免误伤）

1. **R1 主体正确**：`spec.md:16-24` 的因果链（`bus.push` 无校验 vs `core.py:268-277` 有校验）与我的第一轮判定一致；"System 只装配"写进 `spec.md:22`；M5 例外已从三处删除；`checklist.md:16` 保留"零引擎改动 + 恢复提示"。
2. **G2 的 M5 技术判断正确**：`tasks.md:20` 的"编译期置空 `snapshot_parts` + `run.py:1218` 过滤 + execution-plan 剔除 slot"正是"零改动"的正解，我复核 `engine/core.py:285-291`（空 `parts` 不写 store）与 `engine/body.py:39`（实例属性）仍成立。
3. **G3 的 5.5 框架正确**：事件信封、`state=model+view+history`、`GET /api/designer/render`、四条机器验收、localStorage 降级为辅助——方向与我第一轮 B2 完全一致。
4. **G4 的范围正确**：九体全部有落点任务（4/5/10/11/12/3），H24 升 P0，契约引 C §5.3/§6.3/§7.1 基本准确。
5. **G6 的 25 条表诚实**：MF-5 落到 2.7/2.8（拆分），MF-6 落到 2.6a/2.6b，MF-21 的 `contract.fnRef` + `definitionVersion` 分离，MF-22/23/24 都有具体落点。
6. **G7 的基线意识正确**：Task 0 前置、`git diff --quiet HEAD -- engine/ sdk/` 作为形式判据、1503 命令**实测通过**。
7. **偏离声明规范**：YAML→JSON 映射表（`spec.md:100`）与 Task 18"自定性能指标"（`:101`）都按我的自查更正处理，没有拿 D-47 的错当依据。
8. **归档诚实**：`spec-review-round1.md` 与原件 SHA256 一致，没有"优化"我的报告。

---

## 5 放行条件（窄口径 7 条，全部落纸即可放行）

| # | 条件 | 对应 |
|---|---|---|
| P1 | `sys.metrics` 的注册/短路/引擎属性三件事写死；新增"图未声明该流"回归测试；"≤15 行"改结构判据 | R2-B1 |
| P2 | `MetricEvent.source` 语义定死；2.7/2.9/6.2/6.4 四处措辞统一 | R2-B2 |
| P3 | 六组直读改成"四列表"（含替代生产者/消费者），并把 `_stream_views`/`_five_segment_view` 纳入或明确排除 | R2-B3 |
| P4 | 九体验收改为 `tests/test_platform_bodies.py` 五断言（`grep` 降为辅助） | R2-B4 |
| P5 | `checklist.md:54` 扫描改 AST 禁用清单 + 装配白名单；`tasks 6.9` 隔离引擎 R1 块 | R2-M1/M2 |
| P6 | 双写路径统一（事件化或 RegistryBody 收口）+ 4.5 链路表；5.5 加"500 时界面不得变更"负例 | R2-M3/M4 |
| P7 | `spec.md` 三处引用修正 + §10 已知欠账表（D 文档 7 条）+ Task 0.3 golden 采集 | R2-M6/M7/M8 |

P1–P4 是**阻断级**（不改完不算落实 G1/G4）；P5–P7 是**判据级**（不改完则验收不可执行/不可审计）。全部完成 → 我出「通过」。

---

## 6 附录：本轮只读探针输出（可复现）

```
$ Get-ChildItem .trae\specs\close-audit-gaps-v3-6
checklist.md 9651 B / spec-review-round1.md 52975 B / spec.md 17414 B / tasks.md 14611 B
$ (Get-FileHash spec-review-round1.md -Algorithm SHA256).Hash
5D882C08BA724F612F404D646E3E492CC33C34DCFDE4D3A24128F61F9DEBF5EB   ← 与原件一致
$ git status --porcelain | Measure-Object  → 116      # 本轮未改动仓库
$ git log -1 --format="%h %ad %s"          → ea778c6 2026-11-22 08:49:19
$ python -c "…re.match(r'^    def test_')…" → 1503     # checklist 0.2 命令实测通过
$ Select-String run.py "self\.bus\." -AllMatches | Measure-Object → 16
     streams×6 (612,638,665,1234,1324,1869)  stream×4 (1486,1547,1869,1943)
     watermarks×2 (1337,1837)  add_stream×2  backpressure_total×1 (1836)  peek×1 (1236)
$ grep -rn "sys.metrics" run.py engine/*.py config/*.py ui/*.js bodies/*.py tests/*.py → 0 命中
$ engine/bus.py:106 def add_stream(self, spec: StreamSpec)   ← 注册路径存在
$ engine/bus.py:128-130 push() → self.stream(stream).push(event)  ← 未注册即 KeyError
$ run.py:1751 "streams": self._stream_views()    ← 另一端点直读 bus stats（规格漏列）
$ run.py:1629 "five": self._five_segment_view(…) ← 同上
$ run.py:1882-1894 data_source() 读 body.stats() + body.meta（tdx_dir/csv_path/… 不在 state）
$ run.py:1896-1901 _metrics_stats() 读 metrics.performance.stats()
$ run.py:1358-1383 _archive_replay() 读 source.state["index"]；调用点 run.py:722（泵内）
$ docs/..._2962bd.txt:299/302/304/306/307/308/312 → H10/H13/H15/H17/H18/H19/H23
$ docs/..._8c4c78.txt:338-348 → 九体角色表；:341 ValidatorBody（非 §6.3）
```
