# R115 活的生命系统说明书 — 验证汇总

基线：`814c062`（R114 独立审核 PASS）。本轮全部工作在云主机仓库完成，未修改 Windows 本地仓库。

## 实现产物

- `v2/living_system/life_model.json`：生命十环、99 条约束、基线模块/类/函数与历史冗余候选模型。
- `v2/living_system/manual.py`：实时解析仓库 Python AST，自动归类函数/方法/嵌套闭包，生成调用方/被调用方、生命环、约束成就与可完善项；不依赖手写函数清单，新增或删除文件后自动变化。
- `v2/terminal/server.py`：新增只读接口 `/api/living-system/overview`、`/api/living-system/functions`、`/api/living-system/function`。
- `v2/terminal/static/index.html`、`living-system.js`、`living-system.css`：主导航“生命说明书”入口，六个页签：系统说明书、生命循环系统、系统架构图、全部函数与生命对应、约束成就、可完善与精简。
- `v2/tools/verify_living_system.py`：真实 Workbench + Chromium 交互验证脚本。
- `v2/tests/test_living_system.py`：6 项单元/HTTP/静态测试；`v2/tools/test_layers_report.py` 将新测试归入 L4。

## 实机验证（verify.json）

- 真实仓库实时扫描：888 模块、334 类、6966 函数、全部已映射、游离函数 0、10 生命环、99 约束、架构层级→生命环连接 13 条、完备检查全 true。
- 真实 Chromium + 真实 Workbench：23 项检查全部通过（十环卡片、环详情、生命循环 SVG 10 节点/10 边与播放暂停、架构图 4 层级/10 环/13 连线与筛选、函数搜索与调用方/被调用方详情、99 条约束与分组筛选、可完善项筛选、重新扫描）。
- 产出 7 张界面截图（`01-handbook.png` 至 `07-improvements.png`）。

## 测试与门禁

- `python3 -m pytest -q v2/tests` 收集 957 项，按区间完整执行并留档于 `pytest-full.log`：最终全部区间通过，累计 957/957 通过。
  - 区间 481–580 首次出现 `test_v10_config_to_canvas_server_push_under_25ms` 性能时序波动失败，单测复跑通过，随后拆分区间重跑全部通过（35+40+25 项）。
  - 区间 881–930 发现 `test_unittest_protocol_bridge.py` 对 L4 文件数硬编码 60 的断言未随新测试更新，已更新为 61 并重建 `test-first-manifest.json`，该区间 50 项重跑全通过。
- `test_first_gate.py check`：270 对，`ok=true`，`violations=0`。
- `ci_r1_r7.py`：R1–R7 全 `true`，`ok=true`，写入 `ci-r1-r7.json`。
- `claims_audit.py --json`：404 条，400 PASS、4 OPEN、0 FAIL；开放项仍为 #40/#42/#44/#69，未代签。
- R114 遗留边界保持不变：阶段2锁 `LOCK_MISMATCH` 未启用、正式人类签核 `false`、审核包 `DRAFT_UNSIGNED`、`stable_release_blocked=true`；未宣称稳定版或独立签核。