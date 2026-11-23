# 规格复审 · 第六轮 · close-audit-gaps-v3-6（v6 复核：P13'–P14' + MF-R5-1）

- 复核人：独立审核工程师（第六轮，仓库外只读复核）
- 日期：2026-11-24
- 对象：`.trae/specs/close-audit-gaps-v3-6/` v6 三件套
- 基线：HEAD `ea778c629da99073d39057ec65e381a04bc154b1`（2026-11-22 08:49:19 +0800）、116 脏项——与来件一致，复核期间未变（实测 `git log -1`、`git status --porcelain` 计数 116，仓库零改动）

## 0 指纹核对（实测）

| 文件 | 行数 | 字节 | SHA256 | 与来件 |
|---|---|---|---|---|
| spec.md | 207 LF | 39,454 B | `ebf827a12bb2f380e0492adbd3a214c38a465e325f0734354d3ad974c7c59918` | ✅ |
| tasks.md | 162 LF | 28,861 B | `165f80dd380bfd345828dedae798f657738f6e67a8a36ba8b6a07d81a9fd2420` | ✅ |
| checklist.md | 99 LF | 18,422 B | `9634158cb0b0d1f5c202e6f67cb236cd46ef83e6498f85117503b4fb906bbf4b` | ✅ |

- 第五轮报告归档 `spec-review-round5.md`：176 LF / 22,300 B / `087b4916…FFAD132`——与仓库外原件逐字节一致 ✅。
- `.trae/specs/deferred-h10-h23/` 现不存在——正确（Task 0.4 唯一生产者，Task 22 只读）。

## 1 结论

**通过（窄口径）。**

第五轮放行条件 **P13'（关 B5）+ P14'（关 B6）** 与必修 **MF-R5-1** 在 v6 全部落实：

- **P13'** ✅——golden (iii) 三处同构改为稳定键比较（spec.md:84 / tasks.md:94 / checklist.md:50），spec §14:205 索引、§13:199 交叉注记；本轮独立验证断言可满足性成立（§3）。
- **P14'** ✅（方案 a）——designer 过滤面扩为四处（补 `execution_plan.streams` `config/designer.py:1635`），`tests/test_designer.py` 入触碰面并改写断言；本轮全量走查 `test_designer.py:984-1200` 证实敏感断言恰为 v6 认领的五个位置、无第六处；探针零泄漏证据链闭合（§4）。
- **MF-R5-1** ✅（取 (a)）——6.10 探针请求体钉死为不含 MonitorBody 的 DSL；「一切外向视图」改枚举口径 + 枚举外如实显示；22.2 三处补「MonitorBody 为基础设施体，不入九体清点」；`config/demo_graph.py` 实测全文 0 次 monitor/`sys.metrics`，DEMO_DSL 示例引用属实（§5）。

本轮**未发现新阻断、未发现新必修**。顺带完整性核查：v5 已放行的 9 项（P9'、P11'、MF-R4-1～7）对应段落未被 v6 修订破坏（§6）。可以进入实施。

## 2 复核范围

仅第五轮放行条件 P13'–P14' 与必修 MF-R5-1。第一～五轮其余结论（141 条、P1'–P12'、14 条最小编辑清单、MF-R3-1～9、MF-R4-1～7、B1–B6）不复检，仅顺带核查其落点段落未被本轮修订破坏。

## 3 P13'（R5-B5）——✅ 落实且可满足

### 3.1 文本落实（三处同构 + 索引）

| 位置 | 内容（实测逐字） |
|---|---|
| spec.md:84（§1.6 (iii)） | 「列表仅两处逐元素（**稳定键比较，P13'/R5-B5**）：`watermarks` 逐元素——①十键键集与基线元素一致（`StreamQueue.stats()` 十键，`bus.py:84-97`）；②稳定键（`stream/capacity/buffer/order/semantics`）值相等；③易变键（`depth/pushed/backpressure/dropped/watermark`）只比类型（五键每帧必变，值相等永不可满足）；`backtest.events`——非内部流**键集合**相等（流名单一致），值只比类型（int；`run.py:1865-1871` 全流 pushed 单调计数）」 |
| tasks.md:94（6.4） | 同构（+「`sys.metrics` 不出现在 `watermarks` 与 `backtest.events`（`watermarks` 排除由引擎侧 `_publish_metrics` 自行完成，6.9③/MF-R4-6）；`source=="engine"` 条目存在且字段齐全、整条 `sys.metrics` 不进 telemetry 输出」） |
| checklist.md:50（6.4） | 同构（`$ python -m unittest tests.test_telemetry_golden -v` → 全绿判据） |
| spec.md:205（§14 索引行） | P13' 全文索引 ✅；spec.md:199（§13 P12' 行）加注「v5 版 (iii) 的「逐键相等/元素相等」由 P13' 修正为稳定键比较，§14」 |

(i)/(ii)、五列表「长度>0+首元素键集」判据均未改动 ✅。

### 3.2 可满足性独立验证（本轮实测+推演）

- **稳定键值相等可满足**：`stream/capacity/buffer/order/semantics` 是 DSL 声明属性（engine/bus.py:84-97 实测稳定键行），基线（Task 0.3）与新遥测用同一张图 → 恒相等。
- **易变键只比类型可满足**：`depth/pushed/backpressure/dropped/watermark` 实测均为 int → 恒可满足。
- **元素一一对应成立**：基线在实现前采集（无恒定注册）= N 条业务流；新遥测 `watermarks` 由引擎侧 `_publish_metrics` 以 `self.metrics_stream` 排除自身（tasks.md:102/MF-R4-6）= N 条业务流；注册序 = DSL 声明序（`sys.metrics` 尾部追加且被剔除）→ 位置一一对应。
- **backtest.events 键集合可满足**：新遥测含 `sys.metrics`（恒定注册），断言剔除非内部流后与基线（N 业务流）集合一致。
- B5 消除 ✅。

## 4 P14'（R5-B6，方案 a）——✅ 落实且可满足

### 4.1 文本落实（四处过滤 + 触碰面 + 断言改写）

| 位置 | 内容（实测逐字） |
|---|---|
| spec.md:70（§1.4 末） | 「designer `compile_view` 四处（`config/designer.py:1545`：`subscription_table`（:1596）/`stream_contracts`（:1609）/`execution_plan.streams`（:1635）/`counts.streams`（:1643）——四处数字一致，外向输出与基线不可区分，P14' 方案 a）」 |
| spec.md:103（§3 P0-2 触碰面） | 「+ `tests/test_designer.py` 四处断言改写（:1007/:1032-1039/:1040-1048/:1164-1166，见 tasks 6.10）」 |
| tasks.md:90（Task 6 触碰面） | 同（含 `git diff --stat` 认领，tests/test_designer.py 入列） |
| tasks.md:105（6.10②④） | ②「四处过滤（P14' 方案 a）……四处数字一致」；④「`tests/test_designer.py` 四处断言改写（**入触碰面，P14'/R5-B6**）：`:1007` 左侧剔除 `INTERNAL_STREAMS`；`:1032-1035`/`:1036-1039` 左侧剔除；`:1040-1048` 迭代源（`for spec in compiled.streams:`）与 `next(...)` 查找源剔除；`:1164-1166` 两侧均过滤后自然相等——五处既有断言全保绿（21.1 discover 全绿不再互斥）」 |
| tasks.md:97（6.7） | `git diff --stat HEAD -- run.py config/linter.py config/designer.py tests/test_m6.py tests/test_designer.py` 含 tests/test_designer.py ✅ |
| checklist.md:52（6.7）、checklist.md:60（6.10） | 同构（:60 加 `$ python -m unittest tests.test_designer -v` → 全绿判据） |
| spec.md:206（§14 索引行） | P14' 全文索引 ✅；spec.md:197（§13 P10' 行）加注「v5 版由 P14' 修正为四处过滤 + tests/test_designer.py 入触碰面，§14」 |

### 4.2 改写面完整性实测（本轮核心增量验证）

全量走查 `tests/test_designer.py:984-1200`（CompileViewTests 全部断言）：

- **敏感位置恰五处，全部被 v6 认领的四个改写动作覆盖**：
  1. :1007 `len(compiled.streams)` vs `counts.streams`——左侧剔除（认领 ✅）；
  2. :1032-1035 名单 vs `stream_contracts`——左侧剔除（认领 ✅）；
  3. :1036-1039 名单 vs `subscription_table`——左侧剔除（认领 ✅）；
  4. :1040-1060 `by_name` 构造 + `for spec in compiled.streams:`（:1041）+ `next(...)`（:1042-1044）+ `by_name[spec.name]`（:1051）——迭代源剔除后 :1045-1060 的 schema/semantics/capacity/key/order/buffer/subscribers/producers 断言自动安全（认领 ✅，无 StopIteration）；
  5. :1164-1166 `counts.streams` == `execution_plan.streams`——两侧均过滤后自然相等（认领 ✅）。
- **其余断言实测安全（无第六处）**：:989-1004 键集断言（过滤不增删键）；:1006 bodies 计数（恒定注册只加流不加体）；:1010-1027 body_table（DEMO_DSL 无 MonitorBody，:1024-1025 subscribe/produce 名单为 DSL 声明）；:1062-1173 timer_registry/eliminations/expand/snapshot_slots/execution_plan 其余字段（:1167-1169 timers/expanded/eliminated 均非流名断言）；:1182 `json.dumps(view)` 只验可序列化不验内容。

### 4.3 探针零泄漏证据链闭合（checklist.md:60 designer-compile 探针可满足）

- `compile_view` 返回九键全集（config/designer.py:1639-1653 实测）：`ok/counts/body_table/subscription_table/timer_registry/stream_contracts/eliminations/snapshot_slots/execution_plan`——四处过滤后，可能携带流名的只剩 `body_table[].subscribe/produce`（:1574/:1575，枚举外如实显示）。
- 探针请求体钉死为不含 MonitorBody 的 DSL → `body_table` 无 `sys.metrics`；其余键实测均不携带流名（`snapshot_slots` 为六槽视图、`eliminations` 为消除记录、`timer_registry` 为声明定时器、`execution_plan` 其余字段为 order/timers/expanded/eliminated）。
- 路由包装层实测（run.py:2266-2279）：`POST /api/designer/compile` 原样透传 `designer_compile_view(payload.get("dsl"), expand, eliminate_pure)`，200/400 直接返回，**无附加结构**。
- → 响应 `json.dumps` 内 0 次 `sys.metrics` 可满足 ✅。B6 消除 ✅（五处断言改写后全绿，21.1 与 6.10 不再互斥）。

## 5 MF-R5-1（必修，取 (a)）——✅ 落实

| 子句 | v6 落点（实测） | 判定 |
|---|---|---|
| checklist 6.10 探针请求体钉死为不含 MonitorBody 的 DSL（如 DEMO_DSL） | checklist.md:60「**请求体钉死为不含 MonitorBody 的 DSL（如 `DEMO_DSL`）——MF-R5-1**」；tasks.md:105⑤ 同 | ✅ 示例实测属实：`config/demo_graph.py` 全文 239 行 **0 次** monitor/`sys.metrics`（DEMO_DSL 自 :11 定义，8 体均为业务体） |
| spec:70「一切外向视图」改枚举口径 | spec.md:70「过滤范围 = **以下枚举的外向视图（枚举口径，MF-R5-1）**」（dsl_to_dict/第 4 行 stream 表/streams 面板/§1.6 白名单/linter `_check_l7`/designer 四处） | ✅ v5 的「一切」措辞已消除 |
| 枚举外如实显示（体契约 `subscribe/produce`：`_body_view` :1609、`compile_view` body_table :1574；端口视图 `derive_in_ports`，`config/ports.py:2082-2114`）——与 `TimerControlBody` 同一透明度，不过滤 | spec.md:70「**枚举外如实显示（MF-R5-1(a)）**」逐字落实；tasks.md:105⑤/checklist.md:60 同 | ✅ 行号实测精确（第五轮已验，本轮未变） |
| 22.2 补「MonitorBody 为基础设施体，不入九体清点」 | spec.md:70、tasks.md:161（22.2）、checklist.md:99（22.2）三处 | ✅ |
| 连带口径：`config/generate.py:104` `/api/generate` 计数含 `sys.metrics` 不红不改；tools/ CLI 为开发面 | spec.md:70 连带口径逐字落实（「测试仅相对断言，不红，不改」；「`tools/lint.py`、`tools/bench.py` 等为开发面，不在过滤口径」） | ✅ |
| spec §14 索引 | spec.md:207（MF-R5-1 全文索引，取 (a)，含连带口径） | ✅ |

## 6 顺带完整性核查（v5 已放行 9 项未被破坏）

- spec.md §1.5（:72-80，P9'/AST 12 项/白名单 10+1）、§1.4 第 8/9 行（:60/:61，MF-R4-7/P9'）、§1.6 标题行（:82）与 v5 结构一致；spec.md:70 的 dsl_to_dict 引用「`graph.py:2755-2775`」实测精确（`dsl_to_dict` 定义 :2755，函数体至 :2775 = 文件末行）。
- tasks.md:93-104（6.3/6.4/6.5/6.7/6.8/6.9①-⑤）、checklist.md:49/:51/:53-59（6.3/6.5/6.9 探针与回归）与 v5 已确认内容逐字一致（6.4/6.10 为 P13'/P14' 修订，:197/:199 交叉注记指明修订来源）。
- 22.1（tasks.md:160/checklist.md:98：deferred spec 检查、Task 0.4 唯一生产者）未动 ✅。
- 代码基线未变（HEAD `ea778c629da99073d39057ec65e381a04bc154b1`、116 脏项、`engine/`/`sdk/` 对 HEAD 干净）——v6 引用的全部代码行号（`config/designer.py:1596/:1609/:1635/:1643`、`config/linter.py:521-533`、`config/ports.py:2082-2114`、`run.py:1609/:1865-1871`、`engine/bus.py:84-97`、`config/graph.py:2655/:2722/:2755`、`tests/test_m6.py:769/:771/:774`、`tests/test_designer.py:1007/:1032-1039/:1040-1048/:1164-1166`）沿用第五轮实测有效值，本轮抽查全部吻合。

## 7 实测记录（本轮全部只读；探针在仓库外 `F:\Downloads\allsystem\_probe_r6\`）

| 探针 | 内容 |
|---|---|
| fingerprints.py | v6 三件指纹核对 ✅；round5 归档与原件逐字节一致 ✅；deferred-h10-h23 缺席 ✅；git HEAD/116 脏项未变 ✅ |
| compile_view_tail.py | config/designer.py:1606-1653——snapshot_slots（六槽视图，无流名）/execution_plan（order/timers/streams/expanded/eliminated）/counts/return 九键全集 |
| demo_dsl.py、demo_graph.py | test_designer.py:37 `from config.demo_graph import DEMO_DSL`；DEMO_DSL 全部出现位置；config/demo_graph.py 239 行、DEMO_DSL :11 起、**0 次 monitor/`sys.metrics`** |
| dsl_to_dict_bound.py | config/graph.py:2755-2775——`dsl_to_dict` 定义与函数体边界（至文件末行），spec.md:70 引用精确 |
| test_designer_scan.py | tests/test_designer.py:984-1200 CompileViewTests 全断言走查——敏感五位置与安全断言论证（§4.2） |
| designer_route.py | run.py:2266-2279 `/api/designer/compile` 包装层透传，无附加结构（§4.3） |
| spec/tasks/checklist 逐段读 | spec :70/:82-84/:103/:195-207/:72-80；tasks :88-105/:155-162；checklist :44-64/:95-99 |

## 8 范围声明

本轮仅复核第五轮放行条件 P13'–P14' 与必修 MF-R5-1 的 v6 落实。第一～五轮其余结论不复检；仅顺带核查其落点段落未被本轮修订破坏（§6，未发现破坏）。本轮无新阻断、无新必修、无第六轮放行条件——**复核范围内放行，可进入实施**。仓库零改动（HEAD `ea778c629da99073d39057ec65e381a04bc154b1`，116 脏项与来件一致）。
