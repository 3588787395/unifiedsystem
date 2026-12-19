# R18 整改报告（HEAD 6d2f4a9）

## 整改项
1. **真实浏览器端到端（UI）**：新增 `v2/tools/ui_e2e_browser.py`（Chromium headless + Playwright），真实 spawn 引擎 + TerminalServer + Workbench（临时配置副本）；步骤全部通过：
   - 页面加载画布、打开配置工作台
   - 表单新建统一体 `probe.ui_r18` → 表单→JSON
   - 校验 ok；测试 ok（outputs_count=26）
   - 保存+生成+应用：生成 `probe.ui_r18.generated.py`（含 `def build(params=None)`）
   - 审查+发布 ok；审计时间线 ok；撤销/重做
   - 关闭工作台后运行期引擎包含 `probe.ui_r18`，ExportSink 收到帧
   - 证据：`v2/evidence/ui-e2e-r18/ui-e2e-evidence.json`（all_ok=true）+ 4 张真实浏览器截图；测试 `v2/tests/test_ui_e2e_browser.py`（归 L1）。
2. **纯配置运行期不回落手写注册表**：
   - `v2/meta/codegen.py` 删除 `from v2.resources.operators import factory` 回落；无 behavior 测试探针生成不可执行占位（明确抛 RuntimeError）；重新 `v2/cli.py apply`，`verify_artifacts --all` exit 0。
   - 新测试 `test_loader_prefers_generated_and_never_calls_legacy_factory_for_14_configured`：monkeypatch `operators.factory` 必抛 + `loader.invalidate_generated()`；14 个引擎常驻体 fnRef 全部命中 `_generated_refs()`/builtin，`loader.lookup` 全部 callable，engine.tick/deliver 正常。
3. **规范静态/结构证据**：`v2/tests/test_constraint_static_r18.py`（4 项）：
   - S5：`v2/engine/*.py` 不含业务体/算子/流标识符；引擎文件固定 6 个。
   - V6：`meta.self` 的 `ui.画布` = infinite/world/4 层/8 图元/连线贝塞尔+particles。
   - V7：增量帧 diff：首次 541 add；同配置 0 ops；单点改 role 仅 1 条 update。
   - V11：terminal/server.py 不 import engine/core/meta，on_frame 仅登记+广播；terminal.js 仅消费 WS RenderFrame。

## 基线（本地实测，HEAD 6d2f4a9）
- 全量 pytest：**574 passed / 0 failed**（189.13s）
- unittest discover：OK（10 tests）
- layers：L1 7 / L2 3 / L3 6 / L4 30 / L5 3，unclassified=[]
- test_first_gate check：21 对 ok
- verify_artifacts --all：exit 0
- P0-6 / P2-c / P2-e 治理事实未动：lock exit1 MISMATCH12；三单 pending、approvers=[]、无 signer、未 seal；未代签/未伪造。

## 证据
- `v2/evidence/ui-e2e-r18/`：ui-e2e-evidence.json、01-canvas.png、02-validated.png、03-applied.png、04-canvas-after-apply.png
- `v2/evidence/h-wb/V10-latency.json`
- `v2/evidence/audit/T2-8-handwritten-vs-generated.json`
- `v2/evidence/ci/hosted-r17/`
