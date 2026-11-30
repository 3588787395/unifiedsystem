# close-audit-gaps-v3-6 · 验收清单 v6

每条=命令+期望输出（三档证据：测试断言/HTTP 探针/DOM 断言；截图只作附件）。对照 spec.md v6 / tasks.md v6（P1'–P8' 落实索引 spec §12 + P9'–P12' 落实索引 spec §13 + P13'–P14'/MF-R5-1 落实索引 spec §14）。**全部命令在 Git Bash（仓库根 `F:\Downloads\allsystem\unifiedsystem`）实跑（P8'）**；`$` 为提示符，服务默认 `http://127.0.0.1:8801`。

## Task 0｜基线 + golden
- [x] 0.1 `$ git add -A && git commit -m "audit baseline" && git status --porcelain` → 输出空、有提交哈希。探测脚本在仓库外；仓库内临时脚本先入 `.gitignore`（MF-R3-6）。声明：artifacts/ 随基线入库；git diff 判据仅作用 engine/ 及声明路径。
- [x] 0.2 `$ git log -1 --format=%H` → 哈希记录。`$ python -c "import glob,re;print(sum(len(re.findall(r'^\s+def test_',open(f,encoding='utf-8').read(),re.M)) for f in glob.glob('tests/*.py')))"` → **1503**（缩进方法；非 `^def`，R3-B4.1 实测）。`$ git diff --quiet HEAD -- engine/ sdk/ && echo CLEAN` → `CLEAN`（基线时点）。
- [x] 0.3 golden 采集（动代码前）：启动服务→`$ curl -s http://127.0.0.1:8801/api/telemetry > evidence/golden/telemetry-baseline.json; curl -s http://127.0.0.1:8801/api/graph > evidence/golden/graph-baseline.json; git add evidence/golden && git commit -m "golden baseline"` → 两文件存在且非空；`$ git log --format=%ad -- evidence/golden/telemetry-baseline.json` 早于所有实现提交。
- [x] 0.4 创建后继 spec（P11'/R4-B3）：`$ test -f .trae/specs/deferred-h10-h23/spec.md && echo OK` → `OK`；`$ grep -c "^| H" .trae/specs/deferred-h10-h23/spec.md` → **7**（七行欠账齐全）；已 `git add` + `git commit`（Task 22 只读复核，不创建）。

## Task 1｜六项骨架 + fn
- [x] 1.1 `$ python -m unittest tests.test_skeleton_fn -v` → 全绿（每一份 DSL、展开图、子体递归均六项齐全：role/version/schemaVersion/contract/modules/fn；无 definitionVersion）。
- [ ] 1.2 `$ grep -rn "dataclasses" config/ engine/ bodies/ | grep -E "asdict|replace"` → 0 命中。`$ git diff HEAD -- engine/ | grep -c "^@@"` → **0**（P5：验收时点引擎无 hunk）。
- [x] 1.4 DSL `fn.ref` 缺失：`$ python -m unittest tests.test_skeleton_fn -v` → ConfigError 用例全绿（报错含体 id）。
- [x] 1.5 `$ python -c "import config.graph as g; print(g._body_dict.__module__)"` → `config.graph`（**`_body_dict` 在 `config/graph.py:2722`，不是 run.py 方法**，R3-B3.1）；断言由 tests.test_skeleton_fn 覆盖（_body_dict 暴露六项）。

## Task 2｜M1–M11
- [x] 2.1-2.5/2.7/2.8 十一键表：`$ python -m unittest tests.test_modules_runtime -v` → 全绿；单项抽查：observe 关→`sys.metrics` 中 `source==<body_id>` 条目 **0**；observe 开→该计数 >0。
- [x] 2.3 M5 零引擎改动：`$ git diff HEAD -- engine/ | grep -c "^@@"` → 0；`$ python -m unittest tests.test_no_snapshot_no_persist -v` → 全绿（store.ids 不含、恢复提示、快照 slot 剔除）。
- [x] 2.6a ControlEvent：`$ python -m unittest tests.test_control_events -v` → 全绿。AST：`/api/control` 分支无对 `self.paused/self.interval/self.window/…` 的 Assign **或 Read**（MF-R3-2；断言在测试内）。行为：`$ curl -s -X POST http://127.0.0.1:8801/api/control -d '{"action":"disable","target":"<id>"}'; curl -s http://127.0.0.1:8801/api/telemetry | python -m json.tool | grep control_events` → 计数 ≥1。
- [x] 2.6b control=off：投 ControlEvent 后 state/订阅不变（测试断言）。
- [x] 2.10 十四组合：`$ python -m unittest tests.test_module_combinations -v` → 14 参数化用例全绿（doc B §4:178-193）。
- [x] 2.11 linter 十条（P5，tasks 2.11 表逐条）：`$ python -m unittest tests.test_linter_rules -v` → **10 条规则各 1 正例 + 1 反例，20 用例全绿**（判据只看用例结果，不看 `_MODULE_DEPENDS` 键数——#4/#7/#8 走结构断言、#1/#2/#3 为负向规则，均不进 `_MODULE_DEPENDS`，MF-R3-8）。
- [x] 2.12 `$ python -m unittest discover -s tests` → 全绿（1503+新增，零失败）。

## Task 3｜七生成目标
- [x] 3.1 `$ python -c "from config.generate import TARGETS; print(sorted(TARGETS))"` → 7 目标名集合。
- [x] 3.2/3.3 `$ python -m unittest tests.test_generate -v` → 全绿（产物头四行、逐目标内容断言、headless 反向断言全过）。
- [x] 3.5 `$ grep -n "assertIn(\"from run import System\"" tests/test_generate.py` → **0 命中**（已改 assertNotIn）；`$ grep -n "test_headless_script_runs_inside_repo" tests/test_generate.py` → 1 命中。
- [x] 3.7 `$ python -m unittest tests.test_interop_two_targets -v` → 双向 digest 一致 + 看板计数用例全绿。
- [x] 3.8 `$ sed -n '2348,2349p' run.py` → 空或无"生成入口"谎言注释。

## Task 4｜生命周期
- [x] 4.2/4.3 `$ python -m unittest tests.test_lifecycle -v` → 全绿（六态进入门禁、非法跳转拒绝+审计、Archived 恢复、semver/破坏性变更）。
- [x] 4.4 `$ curl -s http://127.0.0.1:8801/api/graph | python -c "import json,sys; g=json.load(sys.stdin); ids=[x.get('id','') for x in g['bodies']]; print([i for i in ids if i in ('registry','audit','gate')])"` → 含 `registry/audit/gate` 三 id（R3-B4.4：grep 类名恒假，改 grep 体 id）；`$ ls artifacts/audit.jsonl` 或等价路径存在。
- [x] 4.5 无旁路：`$ grep -rn "open(.*definitions/" --include="*.py" . | grep -v test | grep -v definition_store` → 0 命中；链路表（tasks 4.5 七行）各动作 curl 探针→返回 200 且 audit.jsonl 有对应记录；`PATCH /api/definitions/{id}` 与 `POST /api/designer/event{kind:patch_definition}` 产生同一条定义版本+同一条审计（测试断言两路径等价）。
- [x] 4.6 `$ python -m unittest tests.test_seven_layers -v` → 七层路径全绿；旧 designs 迁移后 `artifacts/designs/*.json` 双写者 0。

## Task 5 / 5.5｜平台体 + UI 纯渲染化
- [x] 5.1 `$ python -c "import os; os.rename('ui','ui.bak'); ...` **写成一段 try/finally 脚本**：rename `ui→ui.bak` → `import run` → finally rename 还原（禁止裸 `mv`+`/tmp`——失败会把 `ui/` 留在外，R3-B4.5）→ import 成功；`$ curl -s http://127.0.0.1:8801/api/graph | python -c "import json,sys; g=json.load(sys.stdin); print(any(x.get('id','')=='designer' for x in g['bodies']))"` → `True`。
- [x] 5.2 `$ curl -s http://127.0.0.1:8801/api/graph | python -c "import json,sys; g=json.load(sys.stdin); b=[x for x in g['bodies'] if x.get('id','')=='designer']; print(len(b), b[0].get('timer') if b else None)"` → `1` + timer 信息含 `(designer, autosave, 30s, end_time)` 与 `(designer, autovalidate, 2s, end_time)`（R3-B4.2：`bodies` 元素无 `timers` 字段、过滤用 `id`，体卡片的 timer 字段来自 `_timer_info`）。
- [x] 5.5.3-① `$ curl -s -X POST http://127.0.0.1:8801/api/designer/event -d '{"kind":"add_node","payload":{"type":"compute","name":"x1"}}'; sleep 0.5; curl -s http://127.0.0.1:8801/api/designer/render | grep x1` → render 出现 x1。
- [x] 5.5.3-②（P6 行为判据，取代 grep）：桩 `/api/designer/event` 返回 500（实现前用测试桩注入）→ 无头浏览器截图/DOM 断言界面**无**该改动；`Object.keys(window.DS)` 不含 `model/nodes/edges/undo/redo`。辅助：`$ grep -n "dsCommitText(" ui/ops.js` → 0 命中（辅助证据，不作主判据）。
- [x] 5.5.3-③ 刷新后模型仍在：`$ curl -s http://127.0.0.1:8801/api/designer/render | grep x1` → 刷新后仍在（后端 state）。
- [x] 5.5.3-④ 删 `ui/` 后 `python -c "import run"` 与 `/api/graph` 正常（复用 5.1 脚本，服务级）。

## Task 6｜单一数据通道（R1）
- [x] 6.1/6.2 `$ python -m unittest tests.test_telemetry_channel -v` → 全绿（MonitorBody 收指标→state 有指标）。
- [x] 6.3 **12 方法与 spec §1.4 表一致（R3-B4.6）**：改读/删核对——`$ grep -n "def data_source\|def _metrics_stats\|def _stream_views\|def _five_segment_view\|def graph\|def _body_view\|def lag_view\|def replay_payload\|def _api" run.py` → 各函数体已改读 MonitorBody/事件/编译期数据（代码走查+测试；**#9 `_body_view` 保留 `body.stats()`，仅 1629 `_five_segment_view` 改读 MonitorBody——P9'/R4-B1；#8 卡片集合 = 编译期 bodies ∪ 守卫包装体——MF-R4-7**）；`$ grep -n "def _monitor_metrics\|def _archive_replay" run.py` → **0 命中**（已删除）；`$ grep -n "_archive_replay(" run.py` → 0 命中（722 调用点已删）；`$ curl -s http://127.0.0.1:8801/api/graph | python -c "import json,sys; g=json.load(sys.stdin); print(any(x.get('id','')=='replay' for x in g['bodies']))"` → `True`；`$ curl -s http://127.0.0.1:8801/api/telemetry | python -c "import json,sys; t=json.load(sys.stdin); print('data_source' in t)"` → data_source 字段来自 SourceSummaryEvent（meta 四字段断言在测试）。
- [x] 6.4 golden（**三条断言，P12'/R4-B4 + P13'/R5-B5**）：`$ python -m unittest tests.test_telemetry_golden -v` → 全绿：**只对 `evidence/golden/telemetry-baseline.json`**——(i) 键集合 `set(基线)⊆set(新)` + 事前登记的新增键清单（基线 22 顶层键实测清单见 spec §1.6——MF-R4-1，不写"9 组"）；(ii) 基线每键类型一致（**数值键只比类型不比值**：`frames`（含 `deliveries/fn_ms/snapshot_bytes`）/`store_bytes`/`digest` 必变且有 UI 消费者，不得删字段）；(iii) 仅 `watermarks` 与 `backtest.events` 逐元素（**稳定键比较，P13'/R5-B5**）：`watermarks` 逐元素——①十键键集与基线元素一致（十键结构=`StreamQueue.stats()`，bus.py:84-97，P2'）；②稳定键（`stream/capacity/buffer/order/semantics`）值相等；③易变键（`depth/pushed/backpressure/dropped/watermark`）只比类型（五键每帧必变）；`backtest.events`——非内部流键集合相等（流名单一致），值只比类型（int；run.py:1865-1871 单调计数）；`frames`/`timer_log`/`audit.records`/`routes`/`recent_routes` 只断言「长度 > 0 且首元素键集与基线一致」；`sys.metrics` 不出现在 `watermarks` 与 `backtest.events`；`source=="engine"` 条目存在且字段齐全；整条 `sys.metrics` 不进 telemetry 输出。
- [x] 6.5 AST 扫描（P5'+P9'）：`$ python -m unittest tests.test_no_direct_engine_reads -v` → 全绿：**12 项**禁用集全文件扫描（**例外**：体自身只读 API `body.stats()`/`body.meta` 不属于引擎内部、不在禁用集——P9'/R4-B1；禁用集语义 = 禁 `bus.*`/`store.*`/`timer.*`/`engine.*` 私有读取）；白名单按方法名 = 装配/注入/持久化/恢复 10 个 + `_run_once_demo`；spec §1.4 的 12 个端点/视图方法 0 命中（与表一一对应）。
- [x] 6.7 并行约束自检：`$ git diff HEAD -- config/graph.py | grep -E '^[+-].*_body_dict' | wc -l` → **0**（**数改动行不数上下文行**——MF-R4-2；`_body_dict` 在 config/graph.py:2722，R3-B3.1；config/graph.py 的改动仅 `INTERNAL_STREAMS` 定义（钉死在 `compile_graph` 函数定义前，远离 :2722/:2755 上下文窗）与 `dsl_to_dict` 过滤 + :2655 注册）；`$ git diff --stat HEAD -- run.py config/linter.py config/designer.py tests/test_m6.py tests/test_designer.py` → 触碰面 = 6.3 十二方法 + 722 删除 + linter `_check_l7` + designer `compile_view` 四处 + test_m6 三断言 + test_designer 四处断言（:1007/:1032-1039/:1040-1048/:1164-1166——P14'）+ 新增文件（代码走查）。
- [x] 6.9 R1 引擎块（P1'，Task 1/2 验收后单独时点）：
  - 注册：`$ sed -n '2650,2660p' config/graph.py` → `sys.metrics` 注册在 `stream_map` 构造前、`_validate_streams` 可过（测试断言 MonitorBody 图编译成功）。
  - `$ git diff HEAD -- engine/ | grep -c "^@@"` → **2**（`__init__` 1 hunk + `_publish_metrics` 方法与 `iterate` 尾调用 1 hunk，均属 metrics 块）。
  - `$ git diff HEAD -- engine/core.py | grep -Ec "modules|observe|snapshot_off|persist|migration|control"` → **0**。
  - 位置（插入点钉死，MF-R4-3）：签名 `metrics_stream=None` 插 `timer=None`（:38）后；属性 `self.metrics_stream`/`self._digest_cache` 紧随 `self.snapshot_every`（:43）后（不得插 `self._staged`:48 后）；`_publish_metrics` 紧跟 `iterate()`（core.py:146-165）定义、调用点在 `return frame`（:165）前；docstring 含「另向内部指标流发布自身计数（不读业务字段）」（MF-R4-4）；`watermarks` 元素以 `self.metrics_stream` 自行排除该流自身（MF-R4-6，测试断言）。
  - `$ python -m unittest tests.test_metrics_stream_absent -v` → 全绿，两用例：(A) 图内无体订阅 `sys.metrics`（无 MonitorBody）→ 装配传 `None` → 跑 1 帧：退出码 0、无 KeyError、`/api/telemetry` 200、`watermarks` 与 `backtest.events` 均无 `sys.metrics`；(B) 裸 `Engine(...)` 不传 `metrics_stream` → 同上。
  - `$ curl -s http://127.0.0.1:8801/api/telemetry | python -c "import json,sys; t=json.load(sys.stdin); print('sys.metrics' in json.dumps(t))"` → `False`（整条流不进输出）。
- [x] 6.10 恒定注册副作用（P10'/R4-B2 + P14'/R5-B6 + MF-R5-1）：`$ curl -s http://127.0.0.1:8801/api/linter | python -c "import json,sys; print('sys.metrics' in json.dumps(json.load(sys.stdin)))"` → **False**；`POST /api/designer/compile`（**请求体钉死为不含 MonitorBody 的 DSL（如 `DEMO_DSL`）——MF-R5-1**）响应 `json.dumps` 内 0 次 `sys.metrics` → **False**；`$ python -m unittest tests.test_m6 -v` → 全绿（:769 `warnings==1`、:771 `["L7"]` 不变——linter 跳过内部流；:774 剔除 `INTERNAL_STREAMS` 后比较 `{"i.in","i.cross","i.out"}`）；`$ python -m unittest tests.test_designer -v` → 全绿（五处既有断言保绿：:1007/:1032-1035/:1036-1039 左侧剔除 `INTERNAL_STREAMS`、:1040-1048 迭代源剔除、:1164-1166 两侧均过滤后自然相等——P14' 方案 a；体契约 subscribe/produce 与端口视图如实显示 MonitorBody 内部流订阅、22.2 MonitorBody 不入九体清点——MF-R5-1）。

## Task 7｜状态栏
- [x] 7.1 `$ curl -s http://127.0.0.1:8801/api/status | python -m json.tool` → 字段清单（模式 7 段/状态栏四项）；DOM 断言全绿。

## Task 8｜检查器 +3 页
- [x] 8.1-8.3 DOM 断言：三页存在且字段绑定。
- [x] 8.4 `PATCH /api/definitions/{id}` 传输别名：`$ curl -s -X PATCH http://127.0.0.1:8801/api/definitions/<id> -d '{"fn":{"ref":"fixtures:fx1"}}'` → 200；随后 `POST /api/designer/event{kind:patch_definition,同内容}` 与之产生同版本+同审计（等价断言在测试）。不开 DSL 文本框新建 `fn.ref` 体并跑通（DOM 断言）。

## Task 9｜Schema 编辑器
- [x] 9.1/9.2 DOM 断言：三栏渲染；回放按钮触发快照重放且迁移幂等（测试断言）。

## Task 10｜测试面板
- [x] 10.1 `$ curl -s http://127.0.0.1:8801/api/test/panel | python -c "import json,sys; print(len(json.load(sys.stdin)['layers']))"` → 8。
- [x] 10.2 `$ python -m unittest tests.test_results_writeback -v` → results.json 写回 RegistryBody 且作门禁输入。
- [x] 10.4 H10：失败详情四项——DOM/JSON 断言含 输入/期望/实际/diff 四字段（doc D H10:299）。

## Task 11｜审查 + 审计 + 协作
- [x] 11.1 `$ curl -s http://127.0.0.1:8801/api/graph | python -c "import json,sys; g=json.load(sys.stdin); ids=[x.get('id','') for x in g['bodies']]; print([i for i in ids if i in ('definition_browser','audit')])"` → 含 `definition_browser/audit` 两 id（R3-B4.4）。
- [x] 11.3 H19：底部面板 8 类——DOM 断言 8 个页签/类目（doc D H19:308）。

## Task 12｜AI 面板 + 九体统一验收
- [x] 12.1 `$ python -m unittest tests.test_ai_gateway -v` → 11 工具白名单断言全绿。
- [x] 12.2 `$ python -m unittest tests.test_ai_gateway -v` → 修改报告四项（doc C §7.2:293）＋§7.3 九机制（doc C §7.3:301-309）＋§7.1:281-285 五禁负向断言全绿。
- [x] 12.7（P4'）`$ python -m unittest tests.test_platform_bodies -v` → **五断言全绿**：①**十类注册**（九体+ReplayBody 全在 TYPE_FACTORIES，DSL 可编译）②`/api/graph` 含九 id（`registry/validator/gate/audit/tester/generator/definition_browser/ai_gateway/problem_view`；`replay` 另注册）③**③a** 九体 DSL `role` 字面值与 doc C §9:340-348 括号内原文逐字一致（只比角色文本不比组件名——doc C:346「问题面板」vs spec 表「问题视图」，MF-R4-5；role 字面值清单 = spec §3 表「DSL `role` 字面值」列）；**③b** 各体 subscribe/produce 与 spec §3 表自洽（GateRequestEvent 等标注"本规格定义"）④六项骨架复用 test_skeleton_fn 断言 ⑤`DefinitionChanged→Registry→IndexUpdated→DefinitionBrowser` 端到端链。辅助：`$ grep -rln "class RegistryBody" bodies/` → ≥1。

## Task 13｜草稿持久化
- [x] 13.1/13.2 `$ curl -s http://127.0.0.1:8801/api/graph | python -c "import json,sys; g=json.load(sys.stdin); b=[x for x in g['bodies'] if x.get('id','')=='designer']; print(b[0].get('timer') if b else None)"` → 含 `designer.autosave` 30s / `designer.autovalidate` 2s 且堆唯一（timer_log 核对）；断开→≤30s 落草稿（DOM 断言）；localStorage 仅副本。

## Task 14｜钩子负例
- [x] 14.1 手改产物→`$ git commit` 触发钩子 → 拒绝并提示（负例测试）。

## Task 15｜表面入口
- [ ] 15.1 `$ sed -n '2348,2349p' run.py` → 无谎言注释。15.2 篡改产物末字节 → 面板比对变红（DOM 断言）；哈希只取 `/api/generate` 响应。

## Task 16/17/18/19/20/21
- [ ] 16.1 篡改快照→报错（测试）。17.1 快照树按父子路径；子树对比 DOM 断言。18.1 压测目标标注"自定性能目标，不作文档达标判据"。19.1 布局 DOM 断言。20.1 删定义→其余仍生成/运行（测试）。21.1 全量回归全绿。

## Task 22｜独立复审核验
- [ ] 22.1 全新审核工程师只读复审：141 条逐条 ✅/⚠️/❌ + 引文档行号；未覆盖项直接引用 spec §10 欠账表；**检查 `.trae/specs/deferred-h10-h23/spec.md` 存在且含该表七行条目**（由 Task 0.4 创建——P11'/R4-B3；Task 22 只读复核，MF-R3-7）。
- [ ] 22.2 九体 9/9（以 tests.test_platform_bodies 五断言为准）；MonitorBody 为基础设施体，不入九体清点（MF-R5-1）。22.3 不得新增 🎭（发现即不通过并回退）。
