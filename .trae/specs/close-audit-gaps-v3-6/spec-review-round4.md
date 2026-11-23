# 规格复审（第 4 轮）· `close-audit-gaps-v3-6` 规格 v4

审核人：独立审核工程师（第 1–4 轮同一口径，唯一判据 = `docs/deepseek_txt_20261123_{361760,100f4f,8c4c78,2962bd}.txt` 四份设计文档）
复核对象：`.trae/specs/close-audit-gaps-v3-6/{spec,tasks,checklist}.md` v4
基线：HEAD `ea778c6`（2026-11-22，`ea778c629da99073d39057ec65e381a04bc154b1`），实现侧零提交；`sys.metrics` / `INTERNAL_STREAMS` / `Mtr` 在 `engine/`、`run.py`、`config/` 实测 **0 命中**（载体未动，纯规格）
判定：**不通过（窄口径）**

---

## 0 结论

第三轮 §10 约定的窄口径是：只核 **P1'–P8'（8 条）+ 最小编辑清单 14 条 + MF-R3-1～9**，其余 141 条独立审核结论不动，`_probe` 复测由审核方自行决定。按这个口径，v4 的字面工作**全部落实**：8/8、14/14、9/9（逐条见 §3–§5）。v3 的 B1–B5 五个阻断全部消除，checklist 里 v3 那些跑不通/恒真/恒假的命令也都改成了可执行形式（`0.2` 的 1503 我本轮独立复算一致；2 hunk 门我用仓库外模拟补丁实测可达成）。

但"落实"之后浮出 **4 个 B 级**问题，性质一致：**判据/口令落地后没有把副作用算进去**，不是方向错误。

| # | 阻断 | 一句话 | 修复成本 |
|---|---|---|---|
| **B1** | `body.stats` 被写进禁用集 | §1.5:73 把 `body.stats` 列入 13 项禁用集，而 §1.4 第 9 行要求卡片"改读该体 state"——`body.stats()` 正是该体 state 的只读投影，且是 `/api/graph.bodies[].stats` 的唯一来源；冻结的 `ui/app.js` 的 stats 块、关注度徽章、热点动态层全靠它。禁它 = AST 测试必红，或删字段静默砸掉已交付的界面 | 改 2 处文本 |
| **B2** | 恒定注册的三个副作用没主人 | `sys.metrics` 进了**每一张**编译图的 `compiled.streams` ⇒ ①`config/linter.py:521-533` 会对它恒发 L7「无生产者」**warning**（问题面板与 `/api/linter` 常驻一条内部流告警，违反 §1.4:69「一切外向视图统一过滤」）；②`tests/test_m6.py:769/771/774` 三条既有断言必红（精确值 1 / 精确列表 `["L7"]` / 精确集合三流）；③`/api/designer/compile` 经 `config/designer.py:1545 compile_view`（:1596/:1609 读 `compiled.streams`）把内部流带进 `subscription_table`/`stream_contracts`/`counts.streams`。三处都不在任何任务的触碰面里 | linter + designer 过滤、触碰面、3 条断言改写 |
| **B3** | 后继 spec 没有任何任务创建 | tasks:158 与 checklist:96 的第一条判据是「`.trae/specs/deferred-h10-h23/spec.md` 存在且含 §10 表条目」，实测该目录不存在，22 个任务无一创建它，而 Task 22 本身是**只读**复核 ⇒ 该判据恒假，G6 无法闭合 | 加 1 个任务（0.4 或 22.0） |
| **B4** | golden 的「list 逐元素一致」不可满足 | 6.4「list 值 = 剥离 `sys.metrics` 后逐元素与基线一致」若覆盖 `frames`，则必然失败：`frame` 八键（`core.py:154-163`）含 `deliveries/fn_ms/snapshot_bytes`，MonitorBody 每帧多一次投递、每 `snapshot_every` 多一个 part；`ui/app.js`（`renderFrames`/OPS 图）与未提交的 `ui/ops.js:205+` 都在直接消费这些数值 | 把判据拆成 3 条 |

B1 里有我自己的责任，先认（§2）。

---

## 1 复核对象与实测指纹

| 文件 | 行（LF） | 字节 | SHA256 前 16 | 与你的申报 |
|---|---|---|---|---|
| `spec.md` | 187 | 28,887 | `FC300D1078464FCC` | ✅ 完全一致 |
| `tasks.md` | 160 | 23,272 | `E6F069E4647092D4` | ✅ 完全一致 |
| `checklist.md` | 97 | 14,822 | `EA37D943B3E7388A` | ✅ 完全一致 |

- 工作树有 13 个未提交的既有修改（`config/graph.py` +164、`config/linter.py` +83、`run.py` +251、`ui/ops.js` +6308、`ui/style.css` +2564、`tests/` 5 个微调、`config/slots.py`、`artifacts/linter/report.json`）与若干未跟踪件。**Task 0.1 的 `git add -A` 会把它们整体纳入基线**，所以本轮一切"现状"读数都以工作树为准；`engine/`、`sdk/` 无改动，0.2 的 `git diff --quiet HEAD -- engine/ sdk/` 在基线提交后仍为 0 ✅。
- 本轮全程只读（`read`/`git log`/`git diff`/`git status`）；临时脚本与模拟补丁全部在仓库外 `F:\Downloads\allsystem\_probe_r4\`，仓库内未落任何文件。

---

## 2 先说我的错：`body.stats`

第三轮 §5 MF-R3-2 我给的原文是「禁用集补 `body.stats` **或**写明例外」。v4 选了"补"（§1.5:73、tasks 6.5、checklist 6.5 的 13 项），而实测正解是"例外"。这是我把二选一里的次优项排在了前面，责任在我。

事实链（每一条都可复现）：

1. `Body` 基类（`engine/body.py:10-41`）**没有** `stats` 方法，只有 `serialize/state_bytes/snapshot_parts`。`stats()` 是各体自带的**只读 state 投影**：`CompositeBody.stats`（`sdk/composite.py:163-174`）docstring 原文「复合体只读摘要：路由计数与各子体当前状态（取自父体 state.children）」。
2. `run.py:1627` 的 `"stats": body.stats() if hasattr(body, "stats") else ...` 是 `/api/graph` → `bodies[].stats` 的**唯一来源**；`graph()` 其余字段没有第二处能提供同形数据。
3. 冻结的 `ui/app.js` 消费链：`statsBlock`/`statRows`（:276、:290-297）、关注度 `attentionCount`（:251-259，读 `stats.positions/symbols/hot/points`）、热点动态层 `fieldHotSamples`（:569-587，读 `stats.hot`/`stats.last.score`）+ 图例「热点分数（stats.hot/last）驱动」（:1487）、检查器「业务 stats」段（:2450-2451、:4311）。
4. doc A §7.1:249 禁的是「读**引擎**内部」，`body.stats()` 读的是**体自己**的 state，属于 doc A §9.7「界面只读体 state」的合规实现。§1.4 第 9 行原本写的就是这个意思。

结论：13 项禁用集与第 9 行自相矛盾。**最小修正**（二选一，建议 a）：

- **(a)** §1.5:73 回到 12 项，并在其后加一句「体自身只读 API（`body.stats()` / `body.meta`）不属于引擎内部，不在禁用集；禁用集的语义 = 禁 `bus.*` / `store.*` / `timer.*` / `engine.*` 的私有读取」；§1.4 第 9 行改成「`_body_view` 保留 `body.stats()`（= 该体 state 投影），仅把 `1629` 的 five-segment 改读 MonitorBody」；tasks 6.5 与 checklist 6.5 的「13 项」同步回 12 项。
- **(b)** 若坚持 13 项，则第 9 行必须写明「stats 改由 MonitorBody 的 per-body 摘要提供」，并在 §9 偏离声明里登记「V-DYN-01/02 热点动态层与卡片关注度降级」，同时给出 MonitorBody 侧 `stats.{hot,last,positions,symbols,points}` 的等价结构——这实际是把一条只读投影搬进一个新体，成本比 (a) 高一个量级。

---

## 3 P1'–P8' 逐条

| 条件 | 判据要点 | v4 落点 | 判定 |
|---|---|---|---|
| **P1'** | 注册在 `:2655` 前、`StreamSpec` 真实签名、`metrics_stream` 参数化且 `_mount` 按「有无订阅」计算、单一抑制、`_publish_metrics` 紧随 `iterate()`、digest 采样 | spec:27（注册点 + `schema=frozenset({"Mtr"})` + `BUFFER_LATEST` + `capacity=64` + 「无 `policy` 字段」）、:28（参数 + `_mount` + 单一抑制 `if not self.metrics_stream: return`）、:29（位置写死）、:34（2 hunk 结构判据）、:41（`_digest_cache`/`snapshot_every`） | ✅ 文本落地；2 hunk 实测可达成（§8.2）；副作用见 **B2**、插入点精度见 **MF-R4-3** |
| **P2'** | `watermarks` 元素结构按 `bus.py:84-97` 十键 | spec:40（十键结构与 bus.py 行号）、:42（M7/6.4 断言按元素键）、checklist:49 | ✅ 引用准确（我复算 `StreamQueue.stats()` 确为十键，§8.3） |
| **P3'** | §1.4 补 5 行、端点归属、禁用集、外向统一 | spec:50-63 十二行表（第 8 行 `graph()`→`self.compiled`，第 9 行 `_body_view`，第 10-12 行 `lag_view`/`replay_payload`/`_api`）、:65 `_run_once_demo`、:67 装配白名单 4 段、:69 `INTERNAL_STREAMS` | ⚠ 表齐、端点齐；但 :69 的过滤清单只点了 `dsl_to_dict`/stream 表/streams 面板/telemetry，漏 linter、漏 designer ⇒ **B2**；第 9 行与 :73 冲突 ⇒ **B1** |
| **P4'** | ③ 拆 a/b、① 与 `+ReplayBody` 口径统一 | spec:117（`replay` 不入九体表）、:119（①十类注册 ②九 id ③a 角色逐字/③b 自洽 ④六项骨架 ⑤端到端）、tasks:128、checklist:81 | ✅ 落地；③a 缺 `role` 取值来源 ⇒ **MF-R4-5** |
| **P5'** | 白名单按方法名列全 10 + `_run_once_demo`、12 端点一一对应、AST 作用域写死 | spec:75-77（10 方法 + `_run_once_demo`，12 方法 0 命中，全文件扫描）、:79、tasks:92 | ⚠ 白名单与端点对应 ✅；禁用集 13 项含 `body.stats` ⇒ **B1** |
| **P6'** | 保持 | tasks 4.5/5.5、spec §5 | ✅ 未被动过 |
| **P7'** | `_body_dict` 三处归属、`version/schemaVersion`、§4.2 标题号、行数 460 | spec:15（`config/graph.py:2722`，递归 :2749，`dsl_to_dict` :2773）、:97（无 `definitionVersion`）、:98（§4.2 标题号更正）、:174（460 并附收回说明）、tasks:15、checklist:14/51 | ✅ 三处齐、无 `definitionVersion` 残留 |
| **P8'** | checklist 每条 Git Bash 实跑 + 实测期望 | checklist:3（Git Bash 横幅）、:7（0.2 命令 → 1503）、:40（5.2 `timer`/id 过滤）、:22（2.11 20 用例）、:34/:76（4.4/11.1 九体 id）、:39（5.1 try/finally）、:48（6.3 12 方法 + 删 2 + replay id）、:51（6.7 `_body_dict` 改文件） | ✅ 修订全覆盖；残余精度问题 **MF-R4-1/2/3** |

---

## 4 最小编辑清单 14 条

| # | 第三轮要求 | v4 位置 | 判定 |
|---|---|---|---|
| 1 | `spec.md:3` 行数改 460 或删 | :3 现在写了三轮复核的 460/194/307 与「收回 283 指控」，:174 复述 | ✅ |
| 2 | 注册改 `:2655` 前、`StreamSpec` 补 `schema/buffer/capacity`、删「编译产物写 engine 属性」 | :27 全含，并显式否掉 v3 的 `_CompileContext.build` 落点 | ✅ |
| 3 | 测试拆 A/B、前提改「图内无体订阅该流」 | :30-33、tasks:103、checklist:57 | ✅（前提措辞与恒定注册自洽） |
| 4 | 删一个抑制口径 | :28 单一 `if not self.metrics_stream: return`，并写明「订阅表为空 → 装配侧传 `None`」 | ✅ |
| 5 | `_publish_metrics` 紧随 `iterate()` | spec:29、tasks:101③、checklist:56 | ✅ |
| 6 | `digest` 采样口径 | spec:41（`_digest_cache` 按 `snapshot_every`，其余拍 O(1)） | ✅ 与 `_snapshot` 的 `iteration % snapshot_every` 门一致（`core.py:281`） |
| 7 | §1.4 补 5 行 + 端点归属 | :50-63 十二行，第 8 行 `/api/graph`、第 9 行 `_body_view` | ✅（第 9 行内容见 B1） |
| 8 | 白名单 10 + `_run_once_demo`、12 端点对应、禁用集补 `body.stats` 或写例外 | :75-77 白名单齐；:73 选了"补" | ⚠ **B1** |
| 9 | `_body_dict` → `config/graph.py:2722` | spec:15、tasks:15、checklist:14/51 全部改到 `config.graph` | ✅ |
| 10 | `version/schemaVersion` 按 doc C §2.1:47-48 或 §9 偏离 | spec:97、tasks:11、§9:158「不造 `definitionVersion`」 | ✅ |
| 11 | 12.7③ 拆 ③a/③b、①②口径 | spec:119、tasks:128、checklist:81 | ✅ |
| 12 | 三方法 → 七方法 + pump 删除 + 新事件 | spec:102（触碰面 12 方法 + `pump:722`）、tasks:92 #3 | ✅ |
| 13 | checklist 六条命令改判据 | :7/:40/:22/:34/:76/:39 全部按 B4 表改 | ✅ |
| 14 | 全 checklist 标注 Git Bash + 实测值 | :3 横幅 + 各条期望值 | ✅ |

---

## 5 MF-R3-1～9

| 编号 | 要求 | v4 落点 | 判定 |
|---|---|---|---|
| 1 | 恒定注册会被 `dsl_to_dict`/`_stream_views` 带进外向视图，须统一过滤 | spec:69 `INTERNAL_STREAMS = frozenset({"sys.metrics"})` + 拒绝 `StreamSpec.internal=True` + 「一切外向视图统一过滤」；tasks:93、checklist:49/58 | ⚠ 落地但**列举不全**（漏 linter/designer）⇒ **B2** |
| 2 | `/api/control` 重写后 `_api` 的 `iteration` 来源 | tasks:92 #12、spec:98 2.6a（AST 禁 Assign **或 Read**，`iteration` 改读 MonitorBody） | ✅ |
| 3 | ①「九类注册」与 `+ReplayBody` 冲突 | spec:117 + :119 ①（十类注册、九 id、`replay` 另册） | ✅ |
| 4 | `watermarks` 元素结构 | spec:40 + checklist:49 | ✅ |
| 5 | golden 对 list 值无比较语义 | spec:83「剥离 `sys.metrics` 后逐元素一致」 | ⚠ 有语义但作用域过宽 ⇒ **B4** |
| 6 | `0.1 git add -A` 会吞探测脚本 | tasks:6（探测脚本一律仓外；仓内临时脚本先入 `.gitignore`）、checklist:6 | ✅ |
| 7 | 后继 spec 命名 + Task 22 检查存在 | spec:160、tasks:158、checklist:96 | ⚠ 有名字、有检查、**无人创建** ⇒ **B3** |
| 8 | 2.11 表末备注 | tasks:28（`#4/#7/#8` 走结构断言，不进 `_MODULE_DEPENDS`） | ✅ |
| 9 | `_track_slots`/`inject_fault` 属结构枚举 | spec:77 白名单 10 方法内含二者 + 「只枚举体身份，不读运行语义」 | ✅ |

---

## 6 阻断项

### B1 `body.stats` 禁令与第 9 行、与冻结 UI 冲突

见 §2 全部事实链。判据（改完可验）：

1. `grep -n "body.stats" .trae/specs/close-audit-gaps-v3-6/*.md` 只应出现在"例外"句，不出现在禁用集枚举里；
2. `spec.md:73` 的禁用集计数为 **12**；tasks 6.5 与 checklist 6.5 同步为 12；
3. §1.4 第 9 行明确写出「保留 `body.stats()`」或（方案 b）给出 MonitorBody 的等价 stats 结构 + §9 降级声明。

### B2 恒定注册的三个副作用（linter / 既有测试 / designer）

**事实 1：L7 恒发 warning。** `config/linter.py:517-533`：

```
517     producers = {}
518     for body in compiled.bodies:
519         for name in body.produce:
520             producers.setdefault(name, []).append(body.id)
521     for spec in compiled.streams:
522         if not producers.get(spec.name):
523             hits.append(spec.name)
524             issues.append(_issue("L7", "warning", spec.name,
529                 "流 %s 无生产者（无生产者）" % spec.name, ...))
```

`sys.metrics` 由**引擎**发布，`compiled.bodies` 里永远没有生产者 ⇒ 每一张图恒有 1 条 L7 warning。它经 `/api/linter`（`run.py:2085`）进 UI 问题面板（`ui/app.js:3535` 轮询、:3329/:3332 渲染计数），并且 `hits.append(spec.name)` 会把一个**流名**塞进"命中体"列表。这与 §1.4:69「一切外向视图统一过滤」直接冲突——内部流在 linter 里成了永久噪音。

**事实 2：既有绿测必红。** `tests/test_m6.py:764-775`（当前工作树）：

```
769         self.assertEqual(report["summary"]["warnings"], 1)
770         self.assertEqual(report["summary"]["rules"], 33)
771         self.assertEqual([item["rule"] for item in report["issues"]], ["L7"])
774         self.assertEqual({spec.name for spec in compiled.streams}, {"i.in", "i.cross", "i.out"})
```

恒定注册后：warnings = 2（:769 红）、issues = `["L7","L7"]`（:771 红）、集合多一个 `sys.metrics`（:774 红）。我把全仓 30 处 `compiled.streams` / `streams` 相关断言扫了一遍，这三条是唯一的"精确计数/精确集合"，其余要么是迭代（`tests/test_m2.py:314`、`test_m4.py:117`、`test_m6.py:777`），要么是双源同源比较（`tests/test_designer.py:1007` `len(compiled.streams)` vs `view["counts"]["streams"]`、:1032-1039 两张表都来自 `compiled.streams`），变更后仍自洽。另外 `tests/test_m4.py:266` 与 `tests/test_m17_gap11_negrules.py:159` 是"两图 warnings 相等"的相对断言，不受影响。**但 v4 的触碰面里没有"改写这 3 条断言"这一项**，也没把它们列进任何 checklist，实现者会先撞红墙。

**事实 3：designer 编译视图外泄。** `/api/designer/compile`（`run.py:2266`）→ `compile_view`（`config/designer.py:1545`），`:1596` 与 `:1609` 都遍历 `compiled.streams` 生成 `subscription_table` 与 `stream_contracts`，`:1007` 的 `counts.streams` 也来自它 ⇒ 内部流进入设计器编译预览。`config/designer.py` 不在 Task 6 触碰面内。

**修正（择一，建议 A）：**

- **A（推荐，最小）**：注册点保持 `:2655` 前，但
  ① `config/linter.py::_check_l7` 跳过 `INTERNAL_STREAMS`（该文件只 import `sdk.composite`/`sdk.container`，不 import `config.graph`，无环；用函数内 `from config.graph import INTERNAL_STREAMS` 或新建零依赖 `config/streams_meta.py` 承载常量最稳）；
  ② `compile_view` 的 `subscription_table`/`stream_contracts`/`counts.streams` 同步过滤；
  ③ 触碰面补 `config/linter.py`、`config/designer.py`、`tests/test_m6.py`，并在 tasks 6.x 增一条「改写 `test_m6.py:769/771/774` 三条断言（warnings 基线 +1、issues 列表含两条 L7、集合加 `sys.metrics`，或改成"剔除 `INTERNAL_STREAMS` 后比较"）」；
  ④ checklist 6.x 补探针：`curl -s /api/linter | python -c "...print('sys.metrics' in json.dumps(r))"` → `False`，以及 `POST /api/designer/compile` 的 `stream_contracts` 不含该名。
- **B**：内部流不进 `compiled.streams`，只在 `_mount` 里 `bus.add_stream` + 传 `metrics_stream`。**不可行**：MonitorBody 的 DSL 会写 `subscribe: ["sys.metrics"]`，`_check_l7`（:490-503）会判「订阅了未声明的流」→ **error**，编译失败。要走 B 必须同时改 linter 允许"订阅内部流"，等于回到 A。

### B3 `deferred-h10-h23/spec.md` 无人生成

- spec:160 标题即写「后继 spec 命名 `deferred-h10-h23`，Task 22.1 检查该文件存在并含本表条目」，:162-170 给出 7 条欠账（H13/H15/H17/H18/H23 留后继，H10/H19 并入 Task 10/11）。
- tasks:158 22.1 与 checklist:96 都把「检查该文件存在且含该表条目」写成了**验收判据**。
- 实测 `.trae/specs/` 只有 6 个目录（`audit-and-complete-all-plans`、`build-unified-body-trading-system`、`close-audit-gaps-v3-6`、`finish-production-and-v14-contracts`、`free-design-workbench-v2`、`unified-body-platform-v3-6`），**没有** `deferred-h10-h23`；22 个任务里没有创建它的动作，Task 22 是只读复核。

⇒ G6 的第一条判据恒假，任何实现者跑到 22.1 都会卡住，且**无法通过改实现绕过**。

**修正**：新增 `0.4`（或 `22.0`，放在 Task 22 之前）「创建 `.trae/specs/deferred-h10-h23/spec.md`：抄入 spec §10 的 7 行 + 与 v3-6 的接口约束（不得回退九体/单一通道/引擎零改动）+ 条目编号规则」，并在 checklist 补 `test -f .trae/specs/deferred-h10-h23/spec.md && echo OK`；或把 22.1 判据降级为「spec §10 表存在且 7 行齐全」。

### B4 golden 的 list 语义不可满足

6.4（tasks:93、checklist:49）写「**list 值 = 剥离 `sys.metrics` 后逐元素与基线一致**（非整表全等）」。问题：

1. `frame` 的键是 `iteration/events_in/deliveries/fn_ms/snapshot_bytes/backpressure/timer_fired/graph_version`（`core.py:154-163`）。MonitorBody 订阅 `sys.metrics` 后每帧多 1 次投递（`deliveries` +1）、fn 时间计入（`fn_ms` 变）；`snapshot_bytes` 在快照拍因多一个 part 而变（`Body.snapshot_parts` 默认 `{self.id: bytes}`，`engine/body.py:39-41`）。⇒ `frames` 的逐元素比较**必红**，不是"可能"。
2. 这些数值有真实消费者：`ui/app.js` 的 `renderFrames(t)` 与 `OPS.ingest(t)`（`ui/ops.js:205+` 读 `f.deliveries/fn_ms/backpressure/snapshot_bytes`、`t.now/t.paused/t.timer_entries` 做吞吐/延迟/背压/快照字节四条 sparkline），所以不能靠"删字段"绕过。
3. 同理 `store_bytes`（store 里多了 MonitorBody 的 part）、`digest`（快照摘要变）也一定变；「既有键子集**一致**」若被读成"值相等"，同样不可满足。

**修正**：把 6.4 判据拆成三条可执行断言，并同步 tasks 6.4 / checklist 6.4：

- (i) **键集合**：`set(基线.keys()) ⊆ set(新.keys())`，且新增键在事前登记的"新增键清单"里；
- (ii) **类型/语义**：对基线的每个键断言 `type(新[k]) is type(基线[k])`（数值键只比类型，不比数值）；
- (iii) **列表**：仅两处做逐元素比较——`watermarks`（按 `stream` 取交集后，非 `sys.metrics` 元素逐键相等）与 `backtest.events`（非内部流元素相等）；`frames`/`timer_log`/`audit.records`/`routes`/`recent_routes` 只断言「长度 > 0 且首元素键集与基线一致」。

---

## 7 必修（非阻断，但不改实现期会踩）

| 编号 | 事实 | 修正 |
|---|---|---|
| **MF-R4-1** | §1.6:83 与 6.4 的「app.js 现有消费的 **9 组键**」不是实测值。实测 `ui/app.js` 用 `t.<key>` 直接读 **22** 个顶层键：`audit, backpressure, calls, events, expand, frames, graph_version, health, interval, iteration, monitor, now, paused, persist, refactors, snapshots, store_bytes, subscriptions, time_source, timer_entries, timers, watermarks`；另有 `state.telemetry` 下钻与 `OPS.ingest(t)`（`ui/ops.js`）再读 `frames[].*`/`timer_entries`/`now`/`paused`。文件里本来就没数过，写 9 会误导实现者按 9 条去保 | 删掉"9 组"这个数字，改「基线键集合全保留（实测 22 键，见本表清单）+ 新增键清单」 |
| **MF-R4-2** | checklist:51 的 `git diff HEAD -- config/graph.py \| grep -c "_body_dict"` 数的是**上下文行**，不是改动行。当前 `_body_dict` 在 2722，注册点 2655、过滤点 2755-2775 都在 3 行上下文之外，暂时安全；但 `dsl_to_dict` 的过滤一旦落在 2769-2775 就会误红 | 改成 `git diff HEAD -- config/graph.py \| grep -E '^[+-].*_body_dict' \| wc -l` → `0`；并把 `INTERNAL_STREAMS` 的定义位置钉死（建议紧邻 2653 或 2754 之后），避免落进 2722/2749/2773 的上下文窗 |
| **MF-R4-3** | 2 hunk 门（spec:29/:34、checklist:54）没钉**属性插入点**。我模拟实测：`metrics_stream=None,` 插在 `timer=None,`（:38）之后、`self._digest_cache`/`metrics_kind` 插在 `self.snapshot_every`（:43）之后、调用点放 `return frame`（:165）前 ⇒ `git diff --no-index --unified=3` 得 **2 hunk**（`@@ -36,11 +36,14 @@`、`@@ -162,8 +165,29 @@`）；若把属性插到 `self._staged`（:48）之后，间隔超过 6 行 ⇒ **3 hunk**，判据必红 | 在 §1.1 第 3 条与 tasks 6.9③ 写明「`__init__` 内新属性紧随 `self.snapshot_every = ...`（:43）之后」 |
| **MF-R4-4** | `engine/core.py:1-4` 的模块 docstring 原文「引擎只认识标准定时器流与信封，不读任何业务字段」；引擎开始发 `Mtr` 之后这句话就成了半个谎（读业务字段仍为假，只认识定时器流为假） | 在第 2 个 hunk 内补半句：「另向内部指标流发布自身计数（不读业务字段）」；或把 1.2 的引擎门从「`engine/` 0 hunk」改成「≤3 hunk 且全部位于 metrics 块」——前者更省 |
| **MF-R4-5** | 12.7③a 要求「九体角色文本与 doc C §9:340-348 逐字一致」，但 §3 表（:105-115）只有 `id`/组件/角色文本三列，**没有 DSL `role` 取值**；而 Task 1.1 规定 `role ← dsl_role`，平台 DSL 若不把 `role` 写成 doc C 括号内原文（`注册角色`…`视图角色，订阅所有变更事件`、`控制角色，白名单工具`），③a 永远不可能通过 | 表加一列「DSL `role` 字面值」，逐行取 doc C §9:340-348 括号内文本；并注明 ③a **只比角色文本**，不比组件名（doc C:346 原文是「问题面板」，spec:115 记为「问题视图」，名字口径不同） |
| **MF-R4-6** | `MetricEvent.watermarks` 由引擎在 `_publish_metrics` 里生成，其中会含 `sys.metrics` 自己（bus 里它是一条真流）。要满足 6.4「`sys.metrics` 不出现在 `watermarks`」，必须有人在某处剔除；可 `INTERNAL_STREAMS` 定义在 `config/graph.py`，MonitorBody 在 `bodies/`，`bodies → config` 的依赖方向没被声明 | 写死落点（建议引擎侧）：`_publish_metrics` 组 payload 时用 `self.metrics_stream` 名自行排除，不引入任何 config 依赖；MonitorBody 只做纯聚合 |
| **MF-R4-7** | §1.4 第 8 行把 `graph()` 的结构枚举从 `self.engine.body_table`（`run.py:1659/1668/1710`）改成 `self.compiled.bodies`，但运行体表还含两类编译期没有的体：`TimerControlBody`（`run.py:355-358` 注入，`/api/graph` 已显式不展卡 :1710-1711 ✅ 无碍）与 `guard_body` 守卫包装（`run.py:347-348`，注入故障后 `body_table` 里是包装体，`fn_lines`/`families` 与裸体不同） | 卡片集合写成「运行体表中排除 `sys.timer.control`」或「编译期 bodies ∪ 守卫包装体」，并说明故障注入态 `fn_lines` 的来源，别让"结构枚举改编译期数据"把守卫视图一起改掉 |

---

## 8 本轮实测记录（可复现）

1. **0.2 计数**：`python -c "import glob,re;print(sum(len(re.findall(r'^\s+def test_',open(f,encoding='utf-8').read(),re.M)) for f in glob.glob('tests/*.py')))"` → **1503**，与 checklist:7 期望一致（第三轮我申报的也是 1503，本轮复算无偏差）。
2. **2 hunk 可行性**：仓库外 `_probe_r4/` 复制 `engine/core.py`，按 §1.1 打补丁（签名 `metrics_stream=None,` 插 :38 后；`self.metrics_stream`/`self._digest_cache` 插 `self.snapshot_every` :43 之后；`_publish_metrics` 紧跟 `iterate()`；调用点插 `return frame` 前），`git diff --no-index --unified=3` ⇒ **2 hunk**：`@@ -36,11 +36,14 @@`、`@@ -162,8 +165,29 @@`。属性若改插到 `self._staged`（:48）之后 ⇒ 3 hunk。结论：spec:34 的判据可实现，但插入点必须写死（MF-R4-3）。
3. **`StreamQueue.stats()` 十键**：`engine/bus.py:84-97` = `stream/depth/capacity/buffer/order/semantics/pushed/backpressure/dropped/watermark`，与 spec:40 引用一致 ✅。
4. **doc C §9:336-352 原文**（③a 的比对对象，我逐字抄录）：:340 注册表→`RegistryBody（注册角色）`、:341 校验器→`ValidatorBody（校验角色）`、:342 测试器→`TesterBody（测试角色）`、:343 生成器→`GeneratorBody（生成角色）`、:344 发布门禁→`GateBody（控制角色）`、:345 审计→`AuditBody（视图角色，订阅所有变更事件）`、:346 问题面板→`ProblemViewBody（视图角色）`、:347 定义浏览器→`DefinitionBrowserBody（视图角色）`、:348 AI 工具网关→`AiGatewayBody（控制角色，白名单工具）`；:350「平台不是外挂系统；平台是统一体树 + 引擎。」九体表与此逐行对得上 ✅（名字口径见 MF-R4-5）。
5. **`.trae/specs/` 目录**：6 个，无 `deferred-h10-h23`（`Get-ChildItem` 与 `glob` 双查）⇒ B3。
6. **`tests/test_m6.py:764-775`** 原文见 B2 事实 2；`report["summary"]["rules"] == 33` 不受影响（规则数是静态表）。
7. **app.js 顶层遥测键**：脚本取 `telemetry()` update 块内的字面键 ∩ `app.js` 的 `t.<key>` 正则，得 22 个（清单见 MF-R4-1）；`ui/ops.js:205 ingest` 另读 `frames[].deliveries/fn_ms/backpressure/snapshot_bytes/iteration` 与 `t.now/t.paused/t.timer_entries`。
8. **引擎 kind 路由**：`engine/core.py:271-277` 用「产出流 schema」校验体产出 kind，引擎自己发布的事件不经过该分支 ⇒ spec:27 的 `schema=frozenset({"Mtr"})` + `new_event("Evt","Mtr",...)` 不会自检失败 ✅。
9. **digest 刷新口**：`_snapshot`（`core.py:279-294`）首行 `if self.iteration % self.snapshot_every != 0: return 0` ⇒ spec:41「按 `snapshot_every` 节拍刷新缓存」有确切挂点 ✅。
10. **linter 依赖方向**：`config/linter.py` 仅 import `sdk.composite`/`sdk.container`，与 `config.graph` 无环 ⇒ B2 方案 A 的惰性 import 可行 ✅。
11. **`/api/designer/compile` 消费者**：路由在 `run.py:2266`；`ui/app.js` 里 **0 命中**（设计器页另有消费方），故 B2 事实 3 的暴露面限于 API 与设计器页，排在 linter 之后处理，但仍属 §1.4:69「一切外向视图」范围内。

---

## 9 放行条件（第 5 轮只看这四条）

| 条件 | 可执行判据 |
|---|---|
| **P9'（B1）** | `grep -c "body.stats" spec.md` 只出现在例外句；spec:73 / tasks 6.5 / checklist 6.5 的禁用集计数 = **12**；§1.4 第 9 行明确「保留 `body.stats()`」或给出 MonitorBody 等价 stats 结构 + §9 降级声明 |
| **P10'（B2）** | ①`config/linter.py::_check_l7` 跳过 `INTERNAL_STREAMS`，且 `/api/linter` 响应 `json.dumps` 内 0 次 `sys.metrics`；②`compile_view` 三表过滤，`POST /api/designer/compile` 响应 0 次 `sys.metrics`；③触碰面含 `config/linter.py`/`config/designer.py`/`tests/test_m6.py`，并写清 `test_m6.py:769/771/774` 三条断言的新期望值（改写或"剔除内部流后比较"二选一） |
| **P11'（B3）** | 存在一个明确任务创建 `.trae/specs/deferred-h10-h23/spec.md`（含 spec §10 七行），checklist 有 `test -f` 判据；或 22.1 判据降级为「§10 表 7 行齐全」 |
| **P12'（B4）** | 6.4 拆成 §6-B4 的三条断言（键集合 / 类型语义 / 仅 `watermarks`+`backtest.events` 逐元素），tasks 6.4 与 checklist 6.4 同步；删掉「9 组键」这个数字（MF-R4-1） |

**范围声明**：第 1–3 轮已闭合的 141 条独立审核结论、以及本轮已确认的 P1'–P8' 文本落实（8/8）、14 条编辑（14/14）、MF-R3-1～9（9/9，除已并入 B2/B3/B4 的三条），第 5 轮**不再复核**。本轮不再要求改架构；四条阻断全部是"判据/触碰面/口径"级，改文本 + 补 1 个任务即可。

---

**附：本轮我改过的判断**（供你核对，避免把旧结论当新要求）

1. 第三轮 §5 MF-R3-2 把"禁用集补 `body.stats`"排在"写明例外"之前——**是我的排序错误**，正解是"例外"（§2）。
2. 第三轮"必定 2 hunk"当时只是推理；本轮用仓库外模拟补丁**实测**确认，同时发现插入点必须钉死（MF-R4-3）。
3. 第三轮我预计 L7 影响"可能"；本轮落到具体文件行与三条断言（B2），并把 designer 一并查出。
