# 阶段 2 复核 · lead 自审报告（2026-12-18，供人类终审）

- 工作树：`/home/user/Doubao/chats/38461119290187010/unifiedsystem`（Linux 云端）
- HEAD：`84d8786d6f71187d2a5e7789d5ea62717f2774e0`；分支 `main`
- 阶段性质：**程序设计/实现阶段**。冻结锁尚未正确造好、未启用、未到用锁阶段；本轮自审与审核工程师复核均不以 `lock.py status/seal` 作为阶段 2 门禁（用户 2026-12-18 口径）。锁与人类启用/解锁流程留待人类终审后执行。

## 1. ST2 退出硬门禁自审结论

| ST2 退出条件（docs/deepseek_txt_20261211_dccfef.txt L205–207） | 实测结果 | 结论 |
|---|---|---|
| 15 语义 + 10 场景全过 | 语义矩阵 371 个测试函数，S1–S15 / SC1–SC10 强命中均非空（S9=14）；全量 `pytest v2/tests -q` → **485 passed**，exit 0 | 通过 |
| 6 统一体全部由元统一体生成 | ConfigChange 产出 14/14 体 artifact 字节与磁盘逐字节一致；头行来自 MetaBody 实例 `self.id/self.version`；`pipeline.py` 无 generator 字面量；ST2 六名 `tick_source/factor_calc/signal_pool/delay_feedback/materializer/dashboard_view` 全部落地 | 通过 |
| 删除检验通过 | `pytest v2/tests/test_stage2_delete.py -q` → 13 passed，exit 0 | 通过 |
| 引擎零改动 | `git diff HEAD -- v2/engine` 为空；`git status --short -- v2/engine` 为空；engine 332 行 | 通过 |
| 元统一体 diff=0 | 生成 14 体前后 `v2/meta/*.py` 7 文件 sha256 diff=`[]` → `META_DIFF_0`，exit 0 | 通过 |
| T2-8 手写 vs 生成字节一致 | 手写参考编码器（只读 YAML，不 import meta/pipeline/seal）与元统一体生成产物 14/14 逐字节一致；6/6 变异分辨力；exit 0 | 通过 |

## 2. 门禁命令与原始证据（包内 raw/）

| 证据 | 命令 | 结果 | 文件 |
|---|---|---|---|
| 全量测试 | `python3 -m pytest v2/tests -q` | 485 passed，exit 0 | `raw/11-pytest-full.log` |
| 语义/场景矩阵 | `python3 v2/evidence/audit/s27-semantic-matrix.py` | S1–S15 / SC1–SC10 强命中非空，exit 0 | `raw/07-semantic-matrix.log` |
| 删除检验 | `python3 -m pytest v2/tests/test_stage2_delete.py -q` | 13 passed，exit 0 | `raw/12-delete-pytest.log` |
| 故意违规 | 五文件故意违规/结界套件 | 117 passed，exit 0 | `raw/13-violation-pytest.log` |
| meta.self 生成 | `python3 check_meta_generation.py` | 14/14 artifact 字节一致，`META_SELF_GENERATES_ARTIFACTS` | `raw/09-meta-generation.log` |
| meta diff=0 | `python3 check_meta_diff_zero.py` | `diff=[]`，`META_DIFF_0` | `raw/10-meta-diff-zero.log` |
| 引擎零改动 | `git diff --stat HEAD -- v2/engine` + sha256 | 输出空、差异清单不含 engine | `raw/06-engine-zero-change.log` |
| T2-8 | `python3 v2/tools/t28_compare.py --json ...` | 14/14 再生成一致、14/14 手写参考一致、6/6 变异识别 | `raw/05-t28-compare.log`、`raw/t28-report.json` |
| 行数常数 | `python3 v2/tools/loc.py` | engine 332 / meta 573 / seed 157 / formation 286 / body_form 104 / stub 27 全 OK | `raw/03-loc.log` |
| 算子层+配置检查 | `python3 v2/cli.py check` | ok=true，rules=[]，operator_layer ok checked=14 | `raw/04-cli-check.log` |

## 3. 活画布可视化证据

- `shots/01-live-canvas.png` / `02-live-canvas-later.png`：真实 `v2.runtime.spawn` + `TerminalServer` 活画布；14/14 绿卡；两次采样 HUD 帧哈希变化证明是活画布（`capture_visual.log`）。
- `shots/03-gate-panel.png`：闸门/开关面板（M1–M11 与协议闸门）。
- 协议可视化已按用户 2026-12-19 反馈重做为可交互设计界面（见第 5 节）；旧 `04-protocol-panel.png` 仅历史留存，不再作为协议可视化主证据。
- 说明：`run_visual.py` 仅将 stage1 evidence 旧键 `src.bars→tick_source`、`calc.ma20→factor_calc` 映射到 ST2 指定六名，使六个指定体的六件事证据如实显示；生产运行时/引擎/终端代码未为截图改动。

## 4. 结论
- lead 自审：**阶段 2 六项实现/规范门禁满足，复核通过**（T2-8 手写半边以独立手写参考编码器口径落地）。
- 审核工程师复核：见 `raw/VERDICT-45-stage2-independent-review.md`（独立复跑六项门禁均满足）及后续 `VERDICT-46`（可视化审核包复核）。
- 待人类终审：阅读本可视化审核包（`VISUAL-REVIEW.html`）后签署终审意见；通过后再由人类按规范完成锁的启用/解锁治理动作。


## 5. r3 增量：协议可视化设计界面（2026-12-19，响应“协议表不能代替协议可视化”）

用户反馈原文：协议表虽有但不能代替协议可视化；端口混乱、连线混乱、看不见断点、无法交互，不符合“元统一体 UI 是设计界面”的要求。本轮重做如下：

### 5.1 实现改动
- 新增 `v2/ui/canvas_design.py`：14 卡拓扑分层布局（3 行 × 最多 5 列，不重叠）；每个输入/输出流逐行独立端口（`in_port.<i>` / `out_port.<i>`）；正交避障走线（单拐/行间 lane/同列 jog/底部回环 back/自环 self）；箭头、端口断点空心圆、断流红虚线+断口十字；R9 延迟角色节点按 `delay` 标打断点；闭环识别 `graph_cycles`。
- 新增 `v2/ui/protocol_visual.py`：`build_protocol_visual()` 生成交互设计界面数据（14 节点 / 20 边 / 3 外部边界端口 / 1 个 R9 打断点 / 2 闭环（含自环）/ 16 规则 / 32 形态 / 断流 0）；每条边带正交 points、端口索引、payload、backpressure、适用规则；`rule_targets` 将 R1–R16 映射到目标节点/边（R9 命中 4 节点 4 边）。
- `v2/meta/canvas.py` 委托新布局，保留兼容接口；`v2/meta/meta_body.py` 改用新布局与 `protocol_table()` 返回 `{rules, forms, visual}`（meta 573 行 ≤660，engine 仍 332）。
- 新增 `v2/terminal/static/design-view.js` + `design-view.css`：全屏交互式「协议可视化 · 设计界面」——SVG 节点/独立端口/正交连线，R9 徽标与琥珀回环、自环紫线、断流红虚线；左栏搜索/筛选（全部、R9 闭环、断流、仅绿卡）、R1–R16 点击高亮、32 形态点击高亮、外部边界端口点击高亮消费节点；右栏检查器（总览、节点 8 字段/六件事/端口、边契约、规则、外部端口、形态、断点）；滚轮缩放、拖拽平移、适应视图；标签默认仅 hover/选中/闭环/断流或缩放后显示。
- `terminal/static/index.html` + `terminal.js` 接入 overlay 与返回画布，画布首屏自动适配视野，端口逐行清晰。

### 5.2 实测（真实运行截图 + 真实 Playwright 交互）
- 截图：`shots/04-protocol-design-overview.png`、`05-protocol-rule-r9.png`、`06-protocol-node-delay.png`、`07-protocol-edge-loop.png`、`08-protocol-dashboard-ports.png`、`09-protocol-zoom-labels.png`；活画布 `01-live-canvas.png`、`02-live-canvas-later.png`、`03-gate-panel.png`。
- `capture_visual.log`（真实 `8791/8792` 活服务）：errors=[]；`nodes=14 edges=20 rules=16 forms=32 external=3`；点击 R9 高亮 4 节点 4 边；click `delay_feedback` 检查器含 `R9 打断点` 与 `flush_delay@1s`；click 回边含 `R9 闭环`；`dashboard_view` 7 个输入端口逐行；缩放后 label opacity=1；外部 `engine.to_bus` 高亮 5 个消费节点；关闭返回画布；画布滚轮/拖拽改变 HUD 相机；全部 true。
- 新测试 `v2/tests/test_protocol_visual.py`：7 passed。全量 `pytest v2/tests -q`：**485 passed in 103.90s**，exit 0。`loc.py` 全 OK（engine 332 / meta 573 / seed 157 / formation 286 / body_form 104 / stub 27）；`cli.py check` ok=true、operator_layer checked=14。
- 审核包 `VISUAL-REVIEW.html` 已内嵌同一份 `design-view.js/css` 与真实 `protocol_table` JSON（`raw/protocol-visual.json`）：`check_html.log` 实测 1 个 h1 / 9 个 h2 / 6 张表 / 9 张图全部加载；外部资源 0；页内交互节点 14 / 边 20 / 规则 16 / 形态 32；R9 点击 dim=10；节点检查器含 R9 打断点；缩放交互生效；pageerror=[]。

### 5.3 结论（r3）
- lead 自审：协议可视化已从静态协议表升级为可交互设计界面，端口清晰、正交走线、断点可见、支持缩放/平移/筛选/规则与形态高亮/检查器，满足“元统一体 UI 是设计界面”的要求；阶段 2 实现/规范门禁仍全部满足，复核通过（供人类终审）。
- 审核工程师：固定 reviewer 复核见 `raw/VERDICT-47-protocol-visual-review.md`；历史 VERDICT-45/46 原件保留不改。
- 锁仍为设计阶段背景物（A–H 全部 pending、approvers=[]、未执行 seal）；待人类终审后按规范办理锁的启用/解锁，不伪造审批人。
