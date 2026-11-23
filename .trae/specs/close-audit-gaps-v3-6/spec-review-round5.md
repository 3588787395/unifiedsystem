# 规格复审 · 第五轮 · close-audit-gaps-v3-6（v5 复核：P9'–P12' + MF-R4-1～7）

- 复核人：独立审核工程师（第五轮，仓库外只读复核）
- 日期：2026-11-24
- 对象：`.trae/specs/close-audit-gaps-v3-6/` v5 三件套
- 基线：HEAD `ea778c629da99073d39057ec65e381a04bc154b1`（2026-11-22 08:49:19 +0800）、116 脏项——与来件一致，复核期间未变（实测 `git log -1`、`git status --porcelain` 计数 116，仓库零改动）

## 0 指纹核对（实测）

| 文件 | 行数 | 字节 | SHA256 | 与来件 |
|---|---|---|---|---|
| spec.md | 199 LF | 35,020 | `d6c5f46df23c1e08e84d16d2515fdd535b4fee9592d696a2efd37be6a3599e58` | ✅ |
| tasks.md | 162 LF | 27,293 | `9a4f70e70791ea487a7744b0e6dc0bb7235844332e0d13c0ac0f66bce05f4c03` | ✅ |
| checklist.md | 99 LF | 17,481 | `61612850e950ff77ddf3b5c9d6d9ead57a286475d4916c2084f67b6e06bf25ee` | ✅ |

- 第四轮报告归档 `spec-review-round4.md`：233 LF / 30,065 B / `1A7B0D8B…17B20E5`——与仓库外原件逐字节一致（spec.md:3 声明属实）；第三轮归档 307 LF / 28,869 B / `F0F25B66…1A571F` 亦逐字节一致（顺带核对）。
- `.trae/specs/deferred-h10-h23/` 现不存在——正确（tasks.md:9：Task 0.4 是唯一生产者，Task 22 只读）。

## 1 结论

**不通过（窄口径）。**

复核 11 项：**9 项落地**（P9'、P11'、MF-R4-1～7 全部）；**2 项文本落地但验收设计自身矛盾**：

- **P10' → 新阻断 B6**：6.10② 的 designer 三表过滤（含 `counts.streams`）会打红 `tests/test_designer.py` 五处既有断言；`execution_plan.streams`（config/designer.py:1635）不在过滤清单；`tests/test_designer.py` 不在触碰面（tasks.md:90）且无任务认领改写——21.1「discover 全绿」与 6.10② 互斥。与 R4-B2 同构。
- **P12' → 新阻断 B5**：(iii)「watermarks …元素**逐键相等**」「backtest.events …**元素相等**」按字面是值相等；watermarks 元素十键中五键每帧必变（engine/bus.py:84-97）、backtest.events 值是全流 pushed 单调计数（run.py:1867-1870），而基线与新遥测是两个实例、两个时刻的采样——断言永不可满足。
- 另有 **MF-R5-1（必修）**：MonitorBody 按 6.9②（tasks.md:101）必为 DSL 体，其 `sys.metrics` 订阅外泄进 `/api/graph.bodies[].subscribe`（run.py:1609；冻结 UI 检查器渲染，ui/app.js:2464-2466）与 `/api/graph.ports` 派生入端口行（run.py:1754 → config/ports.py:2793/:2082-2114）；checklist.md:60 的 designer-compile 探针未钉死请求体——含 MonitorBody 的 DSL 会使 `body_table[].subscribe`（config/designer.py:1574）外泄、探针必红；与 spec.md:70「过滤范围 = 一切外向视图」自述冲突。
- **两处阻断均源自第四轮报告我方文本**（P12'(iii) 措辞；B2 修复②与触碰面漏列），v5 忠实抄录——详见 §8。
- 放行条件：**P13'（关 B5）+ P14'（关 B6）+ MF-R5-1**，均为窄幅文本修订（§6），不动 P9'–P12' 既有结构。

## 2 复核范围

仅第四轮放行条件 P9'–P12' 与必修 MF-R4-1～7。第一～三轮 141 条、P1'–P8'、14 条最小编辑清单、MF-R3-1～9 不复检。

## 3 P9'–P12' 逐条

### 3.1 P9' `body.stats()` 保留——✅ 落地

| 落点 | 文本 |
|---|---|
| spec.md:61（§1.4 第 9 行） | `_body_view` **保留 `body.stats()`**（`run.py:1627` 是 `/api/graph.bodies[].stats` 唯一来源…仅 1629 `_five_segment_view` 消费改读 MonitorBody——P9'/R4-B1） |
| spec.md:74（§1.5） | 例外语义：`body.stats()`/`body.meta` 不在禁用集 |
| spec.md:150（§7） | P9' 专节 |
| tasks.md:93（6.3 #9）、tasks.md:95（6.5） | 同构；AST 例外语义落地 |
| checklist.md:49（6.3 #9 注记）、checklist.md:51（6.5） | 同构 |

实测：run.py:1627 `"stats": body.stats() if hasattr(body, "stats") else None`——v5 断言的「唯一来源」与现码一致。判定：与第四轮 P9' 逐点一致，无走样。

### 3.2 P10' 恒定注册副作用治理——⚠️ 文本落地，验收设计破既有测试（B6）

落地证据：
- spec.md:70（§1.4 末）：`INTERNAL_STREAMS = frozenset({"sys.metrics"})`，config/graph.py 模块级、钉死在 `compile_graph` 函数定义（实测 :2643）之前、远离 `_body_dict`(:2722)/`dsl_to_dict`(:2755)；过滤面枚举 = dsl_to_dict/流表/streams 面板/§1.6 白名单/linter `_check_l7`/designer `compile_view` 三表；否决 `StreamSpec.internal=True` 的理由（碰 engine/bus.py、破 2-hunk 门）成立。
- tasks.md:105（6.10）四步：①linter 跳过（函数内惰性 import，无环）②designer 三表过滤③test_m6 三断言④checklist 探针。
- checklist.md:52（6.7）、checklist.md:60（6.10 探针）、tasks.md:90（触碰面）。

靶点核对（实测）：
- `_check_l7` 生产者循环确实在 config/linter.py:517-533（`for spec in compiled.streams:` :521 起，无生产者 → `hits.append(spec.name)` + L7 warning）；DSL 半（:489-516）按 `_stream_map(compiled)`（:231-233）校验声明面——sys.metrics 已注册故 MonitorBody 的声明订阅通过，只有生产者循环开火。**v5 只跳 L7 的靶点选择正确**。
- linter 模块级仅 import `inspect`/`sdk.composite`/`sdk.container`（config/linter.py:5-8）——函数内 `from config.graph import INTERNAL_STREAMS` 惰性导入无环。L5(:358+)/L8(:536+)/L10(:605+) 均迭代 `compiled.bodies`，不触 sys.metrics。
- `lint_graph`（config/linter.py:877-939）返回 `rules[].hits` 与 `issues`（:927/:934）；:913-916 合并 `port_issues(compiled, dsl)`——本轮逐条实测 E-PORT-01…17（config/ports.py:2228-2710）：全部按显式端口声明或定向面（池 :2417-2439、折叠 :2442-2463、消除 :2478-2504、定时 :2539 起、版本迁移 :2696-2710）判定，MonitorBody 无 sys.metrics 端口声明，**无一开火**——`/api/linter` 探针（checklist.md:60 第一项）在 L7 跳过后可满足。
- test_m6 三断言（实测 tests/test_m6.py:764-775）：:769 `warnings==1`、:770 `rules==33`、:771 `["L7"]`、:773-775 精确集合比较——6.9① 恒定注册后 `compiled.streams` 必含 `sys.metrics`，v5 ③ 的改法（:774 左侧剔除 `INTERNAL_STREAMS` 再比 `{"i.in","i.cross","i.out"}`）正确且必要；L7 跳过消掉的是新增的 sys.metrics 告警，:769/:771 自然保持。
- `/api/graph` 运行面：`_stream_views`（run.py:1482-1491）迭代 `self.compiled.streams`——task 6.3 #4（tasks.md:93）已改靶「DSL 声明+MonitorBody stream 表」，sys.metrics 非 DSL 声明，自动排除；generate 模块复用 `compile_view` 的 `stream_contracts`（config/generate.py:40/:49）——designer 过滤自动传导，无独立缺口。

但 ② 的验收设计与既有测试冲突 → **B6（§5.2）**。判定：文本落地 ✅；按 v5 现文执行会让 `python -m unittest discover` 红——不可按现文放行。

### 3.3 P11' deferred spec 唯一生产者——✅ 落地

- tasks.md:9（Task 0.4）：创建 `.trae/specs/deferred-h10-h23/spec.md`（抄 spec §10 七行欠账表含处置列+接口约束+H 编号规则），`git add`+`git commit`；「22.1 的存在性判据以本任务为唯一生产者（Task 22 只读复核，无创建动作）」。
- tasks.md:160（22.1）、checklist.md:98（22.1）：只读检查「存在且含七行条目」；checklist.md:9（0.4）探针 `test -f … → OK` + `grep -c "^| H" → 7`。
- checklist.md:99（22.2/22.3）与 spec.md:163（§10 七行表：H10/H13/H15/H17/H18/H19/H23）自洽。
- 实测：`.trae/specs/deferred-h10-h23/` 现不存在——与「Task 0.4 唯一生产者」自洽（生产发生在实现期，不在规格期）。

判定：单生产者/只读复核结构成立，与第四轮 P11' 一致。

### 3.4 P12' golden 三条断言——⚠️ 结构落地，(iii) 按字面不可满足（B5）

- spec.md:84（§1.6）：**22 键实测清单**（`ui/app.js` `t.<key>` 消费口径）；(i) 键集合 `set(基线) ⊆ set(新)` + 事前登记新增键清单；(ii) `type(新[k]) is type(基线[k])`、数值键只比类型不比值、`frames`/`store_bytes`/`digest` 不得删字段；(iii)（见 B5）；`frames`/`timer_log`/`audit.records`/`routes`/`recent_routes` 只断「长度>0 且首元素键集与基线一致」；禁为凑 JSON 直读引擎私有状态。
- tasks.md:94（6.4）、checklist.md:50（6.4）：同构，补 `source=="engine"` 条目存在且字段齐全、整条 `sys.metrics` 不进 telemetry 输出、`watermarks` 排除由引擎侧 `_publish_metrics` 自行完成（MF-R4-6）。
- 「9 组」已清除（实测：仅 spec.md:84/:199、tasks.md:94、checklist.md:50 的否定性提及）。

判定：结构落地 ✅；(iii) 的值相等措辞不可满足 → **B5（§5.1）**。

## 4 MF-R4-1～7 逐条——全部 ✅

| 项 | 第四轮要求 | v5 落点（实测核对） | 判定 |
|---|---|---|---|
| MF-R4-1 | 22 键实测清单，不写「9 组」 | spec.md:84（22 键 + 「不写'9 组'这类非实测数字」）、tasks.md:94、checklist.md:50 | ✅ |
| MF-R4-2 | grep -E `'^[+-].*_body_dict'` 数改动行不数上下文行；`INTERNAL_STREAMS` 位置钉死 | checklist.md:52（`wc -l` → 0 + 语义注记）、tasks.md:97；定义钉死在 `compile_graph` 函数定义前（实测 config/graph.py:2643），远离 :2722/:2755 上下文窗 | ✅ |
| MF-R4-3 | 插入点钉死（:38 后/:43 后/:165 前/不得插 :48 后）+ hunk 头双写 | tasks.md:102（6.9③）含 hunk 头 `@@ -36,11 +36,14 @@`/`@@ -162,8 +165,29 @@`；checklist.md:57；spec.md:29 | ✅ |
| MF-R4-4 | `_publish_metrics` docstring 措辞；不动 core.py:1-4 模块 docstring | tasks.md:102「含'另向内部指标流发布自身计数（不读业务字段）'…不改 core.py:1-4 模块 docstring，否则破 2-hunk 门」；checklist.md:57；spec.md:29 | ✅ |
| MF-R4-5 | §3 九体表加「DSL `role` 字面值」列；③a 只比角色文本 | spec.md:106-118（role 列 + :118 注记：doc C:346「问题面板」vs 本表「问题视图」）、:122（③a）；tasks.md:130（12.7）、checklist.md:83（12.7）；九字面值与 doc C §9:340-348 逐字一致 | ✅ |
| MF-R4-6 | watermarks 引擎侧自排除（`self.metrics_stream`），MonitorBody 纯聚合 | tasks.md:102（6.9③「不引入 config 依赖」）、tasks.md:101（②）、spec.md:42/:84、checklist.md:57 | ✅ |
| MF-R4-7 | 卡片集合 = 编译期 bodies ∪ 守卫包装体（run.py:347-348）；故障注入态 `fn_lines/families` 取守卫包装体字段 | spec.md:60（§1.4 第 8 行）、tasks.md:93（6.3 #8）、checklist.md:49（6.3 注记） | ✅ |

## 5 新发现

### 5.1 B5（阻断）：P12'(iii) 按字面不可满足

**断言原文**（三处同构）：spec.md:84「(iii) 列表仅两处逐元素：`watermarks`（按 `stream` 取交集后非 `sys.metrics` 元素**逐键相等**）与 `backtest.events`（非内部流**元素相等**）」；tasks.md:94/checklist.md:50 补「每元素含 `stream/backpressure/watermark`，十键=`StreamQueue.stats()`，bus.py:84-97」。

**实测**：
- engine/bus.py:84-97 `stats()` 十键 = `stream/depth/capacity/buffer/order/semantics/pushed/backpressure/dropped/watermark`。易变键 `depth`(:88)、`pushed/backpressure/dropped/watermark`(:93-96) 每帧必变；稳定键 `stream/capacity/buffer/order/semantics`。`watermarks()`(:148-150) = 逐队列 `stats()`；run.py:1837 `"watermarks": self.bus.watermarks()`。
- run.py:1865-1871 `"backtest": {"events": {name: self.bus.stream(name).stats()["pushed"] for name in self.bus.streams()}}`——覆盖全部已注册流，值为 pushed 计数，自服务启动单调递增。
- 基线（checklist 0.3：启动服务→curl 采集）与 6.4 的新遥测是两个实例、两个时刻的采样。

**判定**：「逐键相等」按字面 = 元素每键值相等（本规格对键集比较另有专门措辞——「首元素键集一致」「十键键集一致」，可见「逐键相等」不含此意）——五易变键 + 单调计数使断言永假。v5 自身 (ii) 已对顶层数值键写明「只比类型不比值」，(iii) 却对更易变的嵌套值要求相等，口径自相矛盾。checklist.md:50 的 `tests.test_telemetry_golden` 不可能按现文全绿。

### 5.2 B6（阻断）：P10' designer 过滤面与既有测试冲突，触碰面缺认领

**v5 指令**：tasks.md:105②「`config/designer.py::compile_view`（:1545）三表过滤：`subscription_table`（:1596）/`stream_contracts`（:1609）/`counts.streams`」；spec.md:70 同；checklist.md:60 探针「`POST /api/designer/compile` …响应 `json.dumps` 内 0 次 `sys.metrics`」。

**实测**（tests/test_designer.py 既有断言，五处，全部直接调 `compile_view(DEMO_DSL)`）：
- :1007 `assertEqual(len(compiled.streams), view["counts"]["streams"])`——`counts.streams`（config/designer.py:1643）过滤后 N≠N+1，红。
- :1032-1035 `[spec.name for spec in compiled.streams]` vs `view["stream_contracts"]` 名单——右侧已滤，红。
- :1036-1039 同上 vs `view["subscription_table"]` 的 `row["stream"]`——红。
- :1040-1048 `by_name` + `for spec in compiled.streams:` + `next(item for item in view["stream_contracts"] if item["name"] == spec.name)`(:1042-1044)——sys.metrics 无行，`StopIteration`，红。
- :1164-1166 `assertEqual(view["counts"]["streams"], view["execution_plan"]["streams"])`——`execution_plan.streams`（config/designer.py:1635）不在 v5 过滤清单，N+1≠N，红。

**判定**：6.10② 落地 → 五处红；触碰面（tasks.md:90 = `run.py`+`config/linter.py`+`config/designer.py`+`tests/test_m6.py`+新增文件；checklist.md:52 `git diff --stat` 清单同）**不含 tests/test_designer.py**，无任何任务认领改写——21.1「discover 全绿」与 6.10② 互斥。与 R4-B2 同构（当年 B2 正是「过滤落地→既有测试红→无认领」）。本轮另实测波及面收口：测试目录内 `compile_view` 调用点全部集中在 tests/test_designer.py（tests/test_view.py:191 `test_compile_view_body` 测的是 bodies/view.py 经 `compile_graph`，与 designer 无关；test_m5_visual.py:829-874 只断 ops.js 源串；test_generate.py:116/:144 只断键存在或相对值）——B6 波及面 = tests/test_designer.py 五处。

### 5.3 MF-R5-1（必修）：MonitorBody 外向可见面与 6.10 探针请求体未钉死

**触发链**：tasks.md:101（6.9②）「`System._mount` 按'该图有无体订阅 `sys.metrics`'计算（读 `self.compiled.bodies` 编译期数据）」+ tasks.md:91（6.1「骨架由 Task 1 `ensure_skeleton` 注入，不手写」）→ MonitorBody 必为 DSL 体（TYPE_FACTORIES 注册 + 平台 DSL 节点），非装配侧对象。

**实测**：
1. 外泄 ①：`/api/graph` 体视图 `_body_view` 含 `"subscribe": list(body.subscribe)`（run.py:1609）→ MonitorBody 行含 `sys.metrics`；冻结 UI 检查器直接渲染（ui/app.js:2464-2466 `body.subscribe.map(esc).join(", ")`）。
2. 外泄 ②：`/api/graph` 的 `"ports": graph_port_view(self.compiled)`（run.py:1754）→ config/ports.py:2793-2808 → `derive_in_ports`(:2082-2114) 为每条订阅自动派生入端口行 → MonitorBody 的 `sys.metrics` 入端口行可见（edges 因无生产者体恒空，:2176-2186）。
3. 探针悬空：checklist.md:60 `POST /api/designer/compile`「按现有设计器编译入口构造请求体」——请求体未钉死；若 DSL 含 MonitorBody，`body_table[].subscribe`（config/designer.py:1574）外泄 `sys.metrics` → 探针必红。
4. 自述冲突：spec.md:70「过滤范围 = **一切外向视图**」——①② 两处外向视图既不在枚举内也无过滤/探针。
5. 连带（不构成阻断，但应写明）：config/generate.py:104 `"streams": len(system.compiled.streams)`（/api/generate 计数含 sys.metrics，测试仅相对断言 test_generate.py:144，不红）；tools/ CLI（tools/lint.py:28/67/78、tools/bench.py:179 等）为开发面，不在 P10' 口径；22.2 九体清点不受影响（checklist.md:99 以 `tests.test_platform_bodies` 五断言为准、判「含九 id」非「恰九体」），但应写明 MonitorBody 为基础设施体、不入九体。

## 6 放行条件

### P13'（关 B5）——golden (iii) 改为可满足的稳定键比较

spec.md:84、tasks.md:94、checklist.md:50 三处同步改 (iii)：
- `watermarks` 逐元素：①十键键集与基线元素一致；②稳定键（`stream/capacity/buffer/order/semantics`）值相等；③易变键（`depth/pushed/backpressure/dropped/watermark`）只比类型。
- `backtest.events`：非内部流**键集合**相等（流名单一致）；值只比类型（int）。
- 其余不变：(i)(ii)、`frames`/`timer_log`/`audit.records`/`routes`/`recent_routes` 首元素键集判据、`source=="engine"` 条目存在且字段齐全、`sys.metrics` 不出现在 `watermarks`/`backtest.events`/整条 telemetry 输出。

### P14'（关 B6）——designer 过滤面收敛 + tests/test_designer.py 改写进触碰面

二选一并四文件同步（spec.md:70/:103、tasks.md:90/:97/:105、checklist.md:52/:60）：
- **方案 a（推荐，外向输出与基线不可区分）**：维持三表过滤，补 `execution_plan.streams`（config/designer.py:1635）→ 四处数字一致；tests/test_designer.py 入触碰面并改写四处断言（:1007 左侧剔除 `INTERNAL_STREAMS`；:1032-1035/:1036-1039 左侧剔除；:1041 迭代源剔除；:1164-1166 两侧均过滤后自然相等）。
- **方案 b（最小 diff）**：过滤面收敛为两张带名字的表（`subscription_table`/`stream_contracts`）；`counts.streams`/`execution_plan.streams` 保持原值——:1007/:1164-1166 自然保持，只改写 :1032-1039/:1040-1048；tests/test_designer.py 入触碰面。代价：设计器面板 count 与表长差 1（N+1 vs N），与基线行为有差。
- 两案下 checklist.md:60 探针均可满足（整数与字符串判据无关）。

### MF-R5-1（必修）——钉死 MonitorBody 可见面与探针请求体

三选一并写死（推荐 (a)，改动最小、体契约保持诚实、探针可满足）：
- (a) checklist.md:60 designer-compile 探针钉死请求体 = 不含 MonitorBody 的 DSL（如 `DEMO_DSL`）；spec.md:70「一切外向视图」改为枚举口径（体契约 `subscribe/produce` 与端口视图如实显示 MonitorBody 的内部流订阅——与 `TimerControlBody` 同一透明度）；22.2 补一句「MonitorBody 为基础设施体，不入九体清点」。
- (b) `_body_view`(:1609)/`compile_view` body_table(:1574)/`derive_in_ports`(:2082) 三处 `subscribe/produce`/端口行同步过滤 `INTERNAL_STREAMS`，并补对应探针（全遮蔽，触碰面扩大）。
- (c) MonitorBody 改装配侧挂载（`TimerControlBody` 先例 run.py:355）——6.9② 的 `compiled.bodies` 判定需同步改，`/api/telemetry` 语义重排，结构变化最大。

## 7 实测记录（本轮全部只读；探针在仓库外 `F:\Downloads\allsystem\_probe_r5\`）

| 探针 | 内容 |
|---|---|
| specs_listing.py | `.trae/specs` 全清单+SHA256：三件指纹 ✅、round4/round3 归档逐字节一致、`deferred-h10-h23/` 缺席 |
| linter_l7.py、linter_scan.py、linter_scan2.py | config/linter.py:487-535（`_check_l7` 生产者循环 :517-533）、`lint_graph` :877-939（rules[].hits/issues/summary）、模块 import 面、L5/L8/L10 迭代面 |
| eport_rules.py、eport_rules2.py、ports_check.py | config/ports.py E-PORT-01…17 判定面（:2228-2710，无一开火于 sys.metrics）、`derive_ports`/`derive_in_ports`/`graph_port_view`（:2793-2808） |
| compile_view_head.py、designer_tail.py | config/designer.py `compile_view` :1545-1653（body_table subscribe :1574、两张流表 :1580-1610、execution_plan.streams :1635、counts.streams :1643） |
| designer_tests.py、view1485.py、consumers.py | tests/test_designer.py 五处断言与 12 处 `compile_view` 调用点；test_view.py:191 与 designer 无关；config/generate.py:40/:49/:104 复用面；run.py:1485 `_stream_views`；tools/ 消费面 |
| run_bus.py | run.py:1837/:1865-1871；engine/bus.py stats() :84-97 十键、watermarks() :148-150、streams() |
| anchors.py | config/graph.py 锚点（compile_graph :2643、streams :2654、stream_map :2655、_body_dict :2722、dsl_to_dict :2755、TYPE_FACTORIES :2337）；tests 全目录 `dsl_to_dict`/`["streams"]`/`execution_plan` 扫描（`dsl_to_dict` 在测试中 0 引用）；「9 组」扫描 |
| spec_tail.py、cl6.py、cl58.py、last_probe.py、t127.py | v5 关键段落逐字（spec §1.6/§3/③a、tasks 6.3-6.10/12.7/22.x、checklist 5.5.3/6.x/12.7/22.x）；test_designer :183-190（DSL 字典面，安全）/:1029-1048；graph.py `_validate_streams` 调用点 :2465 |
| ui_sub_git.py | ui/app.js subscribe 渲染（:164/:2464-2466/:2635-2636）；git HEAD/脏数（116，零改动） |

## 8 本轮我改过的判断（第四轮文本失误披露）

1. **B5 源自我方 P12'(iii) 措辞**。第四轮我写「watermarks …逐键相等」「backtest.events …元素相等」，又在同一报告证据里记录了 `stats()` 十键与 `backtest.events` 单调计数——值相等语义不可满足这一矛盾由我方引入；v5 逐字抄录并补全出处（bus.py:84-97），未改语义。本轮按可满足性判为阻断。
2. **B6 源自我方 B2 修复②与触碰面漏列**。第四轮 B2 事实 2 断言「tests/test_designer.py:1007/:1032-1039 变更后仍自洽」——该论断在仅做 linter 跳过时成立，被我同一报告修复②（designer 三表过滤含 `counts.streams`）推翻；且第四轮触碰面只列了 tests/test_m6.py，漏列 tests/test_designer.py。v5 忠实执行，冲突由我方文本引入。
3. 其余判断未变：P9'/P11' 与 MF-R4-1～7 的复核结论与第四轮预设一致，未发现 v5 抄录走样。

## 9 范围声明

本轮仅复核第四轮放行条件 P9'–P12' 与必修 MF-R4-1～7 的 v5 落实。第一～三轮 141 条、P1'–P8'、14 条最小编辑清单、MF-R3-1～9 不复检。新增 B5/B6 与 MF-R5-1 均在 P10'/P12' 验收设计内部，未扩散到已放行项。仓库零改动（HEAD `ea778c629da99073d39057ec65e381a04bc154b1`，116 脏项与来件一致）。
