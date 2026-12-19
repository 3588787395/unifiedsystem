# VERDICT-47 · 阶段 2 协议可视化（r3 交互设计界面）独立复核裁决

- 复核身份：固定 reviewer（独立审核工程师，AI，**非人类审批人**；不代人类签署）
- 复核日期：2026-12-19（UTC+8）
- 工作树：`/home/user/Doubao/chats/38461119290187010/unifiedsystem`
- HEAD：`84d8786d6f71187d2a5e7789d5ea62717f2774e0`（分支 `main`）
- 被复核包：`v2/evidence/stage2/visual-review-20261218/`
- lead r3 证据目录：`v2/evidence/stage2/lead-20261218-r3/`
- reviewer 独立复核目录：`v2/evidence/audit/reviewer-20261219-r3/`

## 0. 阶段定性与门禁口径（用户 2026-12-18 / 2026-12-19 口径）

当前处于**程序设计 / 实现阶段**。冻结锁尚未正确造好、未经人类审核、未启用，未到用锁阶段；本轮复核**不以** `lock.py status / seal` 作为阶段 2 门禁。锁的启用、解锁及治理动作留待人类终审后按规范另行办理。本裁决不伪造审批人，不执行 seal，不改生产实现与历史裁决。

本裁决的「通过」依据是 reviewer 独立复跑的实现/规范门禁与可视化证据；材料自洽本身不升格为「设计通过」。

---

## 1. 新版审核包 HTML 独立复核（playwright/chromium，独立脚本与目录）

脚本：`reviewer-20261219-r3/check_html_reviewer.py`；结果：`html-review.json`；日志：`16-html-render.log`（exit 0）。

### 1.1 结构与加载（独立打开 `VISUAL-REVIEW.html` file://）

| 项 | 独立实测 | 包内 `check_html.log` 声称 | 一致 |
|---|---|---|---|
| title | `统一体系统 v2 · 阶段2复核可视化审核包（人类终审）` | 同 | 是 |
| h1 | 1（`统一体系统 v2 · 阶段 2 复核可视化审核包`） | 1 | 是 |
| h2 | 9 | 9 | 是 |
| table | 6 | 6 | 是 |
| img | 9，`complete && naturalWidth>0` 全部为真 | 9 全部加载 | 是 |
| 外部资源（script[src]/link[href]/img[src]，http(s)） | **0** | external 0 | 是 |
| pageerror | `[]` | `[]` | 是 |
| console error | `[]` | — | 是 |

HTML 自包含：无 `<link>`；2 个内联 `<script>`（内嵌生产 `design-view.js` + 挂载脚本）；生产 `design-view.css` 完整内嵌于内联 `<style>`（子串核验为真）。正文散文中出现的 `http://127.0.0.1:8791/?ws=8792` 为说明文字、不发起网络请求；`http://www.w3.org/2000/svg` 为 SVG 命名空间标识符，非网络资源。

### 1.2 内嵌交互协议图数据（非静态占位）

独立读取内嵌 `__PV_TABLE__`，与 `raw/protocol-visual.json` 逐对象相等（`embedded == raw json: True`）；r3 `07-protocol-visual.json` 与包内 `raw/protocol-visual.json` 逐字节一致。

| 指标 | 内嵌 JSON 实测 | 包内声称 | 一致 |
|---|---|---|---|
| 节点 nodes | 14 | 14 | 是 |
| 边 edges | 20 | 20 | 是 |
| 外部端口 external | 3 | 3 | 是 |
| 打断点 breakpoints | 1 | 1 | 是 |
| 断流 broken | 0 | 0 | 是 |
| 闭环 loops | 2 | 2 | 是 |
| 规则 rules | 16 | 16 | 是 |
| 形态 forms | 32 | 32 | 是 |

### 1.3 交互行为独立核验（在包内 HTML 内嵌视图上点击）

- **R9 规则高亮**：点击 `.pdv-rule[data-rule="R9"]` → dim 节点 10、点亮节点 4；dim 边 16、点亮边 4；检查器列出 4 个统一体（delay_feedback、exec.order、factor.perf、src.signal）与 4 条连线（factor.perf→delay_feedback、src.signal→exec.order、exec.order→factor.perf、delay_feedback→src.signal）。与 `capture_visual.log`（R9 dim_nodes=10）一致。
- **节点检查器**：点击 `delay_feedback` → 检查器含「◆ R9 打断点」「闭环成员」、`timer flush_delay@1s`、输入端口 factor.perf（block）与 engine.to_bus（block·外部）、输出 feedback.signal（2 消费）、C1–C6 ✓。与声称一致。
- **边 / 闭环检查器**：回边 feedback.signal（delay_feedback→src.signal）标「R9 闭环」、路由「底部回环（延迟打断后回注）」、backpressure block。
- **外部端口高亮**：点击 `ext.engine.to_bus` → 点亮 5 个消费体（delay_feedback、delta.gen、signal_pool、src.signal、tick_source），检查器 capacity 8192；其余 9 节点 dim。与声称「5 消费体、dim=9」一致。
- **缩放/平移**：viewport transform 由 `translate(12.00 58.70) scale(0.4802)` 变为 `translate(-39.00 24.53) scale(0.5379)`，缩放生效；搜索框输入 `signal` → 点亮 3 个节点。
- **内嵌代码一致性**：内嵌 JS 与生产 `v2/terminal/static/design-view.js` 字节相等（sha256 前 16 `a934b25279ae8a72`）；内嵌 CSS 与生产 `design-view.css` 子串相等（sha256 前 16 `726598d40975add3`）。

## 2. 新实现与测试实测（源码阅读 + 独立复跑）

### 2.1 源码核查（只读）

- `v2/ui/protocol_visual.py`：`build_protocol_visual()` 纯派生；统计由节点/边/外部列表现算，stats = 14 / 20 / 3 / 断点 1 / 断流 0 / 闭环 2 / 规则 16 / 形态 32；`rule_targets` 将 R1–R16 映射到目标节点/边，R9 命中 4 节点 4 边；外部端口消费者清单由配置推导。
- `v2/ui/canvas_design.py`：`graph_cycles()` DFS 识别闭环/回边；`breakpoint_nodes()` 在闭环内选带 state+timer 的延迟打断点；`layout_positions()` 三行分层不重叠；`route_paths()` 正交走线（self/back/jog/lane，底部回环）。
- `v2/terminal/static/design-view.js`（569 行）：含选中/筛选/查询/规则/形态/外部/视口状态；筛选 all/loop/broken/green；搜索；R1–R16 与 32 形态点击高亮；非目标 dim；右侧检查器；滚轮缩放、拖拽平移；标签按缩放显隐。
- `meta/canvas.py`、`meta/meta_body.py` 改用新布局，`protocol_table()` 返回 `{rules, forms, visual}`；meta 573 行、engine 332 行。
- 闭环边实测：`link.signal_pool->signal_pool`（自环）、`link.delay_feedback->src.signal`（回边）；打断点节点：delay_feedback。
- 三个外部端口：`ext.engine.runtime`（RuntimeSample，cap 16，2 消费）、`ext.engine.to_bus`（Envelope，cap 8192，5 消费）、`ext.meta.config.changes`（body[8]，cap 4096，1 消费）。

### 2.2 独立复跑（日志均在 reviewer 目录，exit 0）

| 命令 | 独立实测结果 | 日志 |
|---|---|---|
| `python3 -m pytest v2/tests/test_protocol_visual.py -q` | **7 passed**（1.13s） | `02-protocol-visual-tests.log` |
| `python3 -m pytest v2/tests -q` | **485 passed**（101.73s） | `01-pytest-full.log` |
| `python3 v2/tools/loc.py` | engine 332 / meta **573** / seed 157 / formation 286 / body_form 104 / stub 27，全 OK | `03-loc.log` |
| `python3 v2/cli.py check` | ok=true、problems=[]、`operator_layer.checked=14` | `04-cli-check.log` |
| `git diff --stat HEAD -- v2/engine` | 空 | `06-engine-zero-change.log` |
| `git status --short -- v2/engine` | 空（engine 零改动） | 同上 |

### 2.3 原六项门禁关键证据复核（无回退）

| 门禁 | 独立实测 | 日志 |
|---|---|---|
| T2-8 对比 | `t28_compare.py --json`：14/14 再生成一致、14/14 参考编码器一致、6/6 变异分辨力，ok=True；`t28-report.json` 在 reviewer 目录 | `05-t28-compare.log` |
| meta 自生成 | pipeline 无 generator 字面量（False）；MetaBody 含渲染产物；**14/14** artifact 字节一致；`META_SELF_GENERATES_ARTIFACTS` | `09-meta-generation.log` |
| meta diff=0 | `META_DIFF_0`，生成前后 `v2/meta/*.py` diff 为空 | `10-meta-diff-zero.log` |
| 删除检验 | **13 passed**（7.23s） | `12-delete-pytest.log` |
| 语义/场景矩阵 | 脚本 exit 0；S1–S15 / SC1–SC10 强命中非空，**S9 强=14**；371 个测试函数 | `13-semantic-matrix.log` |
| 故意违规套件（五文件） | **117 passed**（20.65s） | `15-violation-exact.log` |

未发现 r3 改动导致任何原门禁回退。

## 3. 活画布截图与真实性复核

### 3.1 包内截图 Read 核验

- `01-live-canvas.png`：进度 **14/14 绿卡**，14 张卡片各带 C1–C6 绿标；HUD `图元 501 · 相机 (14, 8) ×0.96 · 帧 6e47f9c62a7a`，与 `capture_visual.log` hud1 一致。
- `02-live-canvas-later.png`：二次采样，计数前进（如 delta.gen 786/142 → 804/145），HUD 帧 `511873321713`，与 hud2 一致。
- 程序化比对：01/02 差分像素 2723、均值 0.0479，非空 → 两帧确有变化，非静态截图。
- `04-protocol-design-overview.png`：14 卡三行布局，每条流独立左入/右出端口；蓝色正交走线；琥珀色 R9 回环沿底部（`R9 闭环 · feedback.signal`）；delay_feedback 右上带「◆ R9 延迟打断点」徽标；左栏筛选/搜索/外部端口/规则/形态，右栏总览；顶部统计 14/20/3/1 断点/0 断流/2 闭环。
- `05-protocol-rule-r9.png`：R9 点击后点亮 4 节点（delay_feedback、factor.perf、src.signal、exec.order），其余 dim；检查器 4 统一体 + 4 连线。
- `06-protocol-node-delay.png`：delay_feedback 检查器含 R9 打断点、闭环成员、`flush_delay@1s`、7 项字段与六件事 ✓。
- `07-protocol-edge-loop.png`：回边检查器 R9 闭环、来源/目的端口、payload snapshot、backpressure block、底部回环路由。
- `08-protocol-dashboard-ports.png`：dashboard_view 7 个输入端口逐行（factor.ma20、pool.signals.drain、entity.snapshots、factor.signal、exec.order、factor.perf、feedback.signal），输出 dashboard.frames 0 消费。
- `09-protocol-zoom-labels.png`：放大后节点卡片与边标签（factor.ma20、entity.snapshots、factor.signal、exec.order、pool.signals.drain、market.bars）显示。

### 3.2 reviewer 独立活服务对照（8791/8792，未杀 lead 进程）

脚本：`probe_live_reviewer.py`；结果：`live-probe.json`；截图：`live-01.png`、`live-protocol-overview.png`、`live-zoom.png`；日志：`17-live-probe.log`（exit 0）。

- HUD 两帧不同（hud_changed=true）；overlay 显示 flex；计数 **node 14 / edge 20 / rule 16 / form 32 / ext 3**。
- R9：dim 10、点亮 4；4 目标节点齐全；delay_feedback 检查器含 R9 打断点 + flush_delay@1s；回边含 R9 闭环；dashboard 端口行 8（7 输入 + 输出行）；缩放 transform 变化（`translate(12.00 118.57) scale(0.7356)` → `translate(-118.20 31.04) scale(0.8827)`）；engine.to_bus 5 消费体齐全、dim 9；关闭后 overlay=none；**errors=[]**。
- 与包内 `capture_visual.log` 关键项逐项一致；包内截图与活服务同一构建。

### 3.3 `run_visual.py` 只读审查

`run_visual.py` 仅做 stage1 evidence 旧键映射（`src.bars→tick_source`、`calc.ma20→factor_calc`）并把映射后的证据写入 `meta.state["证据"]`，随后启动 `TerminalServer`；未修改 runtime / engine / terminal / meta 生产源码。该说明与 SELF-REVIEW §3 披露一致。

### 3.4 旧版证据未冒充新版

旧 `04-protocol-panel.png`（282349 B，2026-12-18 23:26）在 `VISUAL-REVIEW.html` 中**未被引用**（grep 无命中）；HTML 内嵌 9 图为新 r3 截图。SELF-REVIEW §3 已注明该旧图仅历史留存、不再作为协议可视化主证据。

## 4. 自洽性 / 虚报核对

### 4.1 包内证据与 lead r3 目录逐字节一致

- `capture_visual.log` ≡ `lead-20261218-r3/05-capture-visual.log`（cmp 相同）
- `check_html.log` ≡ `lead-20261218-r3/06-check-html.log`（cmp 相同）
- `raw/protocol-visual.json` ≡ `lead-20261218-r3/07-protocol-visual.json`（cmp 相同；sha256 前 16 `6c6d4e22de47d295`）
- 包内 `raw/11-pytest-full.log` 实际为 **485 passed in 103.90s**，与 reviewer 独立复跑 485 一致。

### 4.2 数字交叉核对

| 声称 | 独立实测 | 结论 |
|---|---|---|
| 全量 485 passed | 485 passed（101.73s） | 一致 |
| protocol 测试 7 passed | 7 passed（1.13s） | 一致 |
| 删除检验 13 passed | 13 passed（7.23s） | 一致 |
| 违规套件 117 passed | 117 passed（20.65s） | 一致 |
| T2-8 14/14/14 + 6/6 | 14/14/14 + 6/6，ok=True | 一致 |
| meta 14/14、diff=0 | 14/14、META_DIFF_0 | 一致 |
| loc 332/573/157/286/104/27 | 同 | 一致 |
| operator_layer checked=14 | checked=14 | 一致 |
| S9 强=14 | 强=14 | 一致 |
| 14 节点 / 20 边 / 3 外部 / 1 断点 / 2 闭环 / 16 规则 / 32 形态 | 同（HTML 内嵌 JSON 与活服务双重复核） | 一致 |

### 4.3 非阻塞不一致（文案滞后，非门禁虚报）

- SELF-REVIEW §2 表格「全量测试」一行文字仍写「**478** passed」，但同一包内 `raw/11-pytest-full.log` 实测为 **485 passed**，且 §1 与 §5.2 均写 485。判定：表格文案未随 r3 更新的滞后；底层证据与独立复跑均为 485，不构成门禁虚报。建议 lead 后续清理该行文案。
- 未发现把旧版静态协议表证据冒充新版交互设计界面的情况；未发现夸大、未经证据支持的声明。
- T2-8「手写半边」口径：以独立只读手写参考编码器（不 import meta/pipeline/seal）与生成产物 14/14 逐字节一致落地，披露如实。

## 5. 边界核对（历史裁决 / 锁 / 审批 / 生产实现）

### 5.1 历史裁决原件未被改动（sha256 记录）

| 文件 | sha256 | 基线核对 |
|---|---|---|
| `v2/evidence/audit/VERDICT-42-stage2-spec-gate.md` | `45805ed05211beaa254c2d57623438465ba5a5723de490f0e777c7fb95c82e9c` | 一致 |
| `v2/evidence/audit/VERDICT-43-stage2-lead-recheck.md` | `4f8ffee23858b544d711e908de5a227d5a509fe75e951362ed2ad861c0c5a6d1` | 前缀与历史记录一致 |
| `v2/evidence/audit/VERDICT-44-stage2-lead-r2.md` | `66a0c6f83dc29bc16a1c9cfc4c25cca9716a4afce7a735518fab871431792660` | 一致 |
| `v2/evidence/audit/VERDICT-45-stage2-independent-review.md` | `f0a93623bd70d6e94a3c8df7121da8dbdb91b56d384a0f5c4dafee265a8441ca` | 一致 |
| `v2/evidence/audit/VERDICT-46-stage2-visual-review.md` | `c763bc29a795e2179405bb0507ffddc12d27997d11249cacc5b42e41113445a7` | 一致（任务指定基线） |

### 5.2 锁与审批

- `v2/locks/seal.lock.json`：**2318 B**，sha256 `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890`，与基线一致，未被改动。
- `v2/locks/PENDING-APPROVALS.json`：3 张审批单（A-form-bit-order、B-ui-forced-visualization、C-module-switch-compile-elimination-syncviz）均 `pending`，`approvers` 为空、无 signer。
- 本轮**未执行 seal**；未伪造任何人类审批人；未改动锁/审批 JSON。

### 5.3 生产实现未被 reviewer 修改

- `git diff --stat HEAD -- v2/engine`、`git status --short -- v2/engine` 均为空；engine 零改动。
- reviewer 仅在独立目录 `reviewer-20261219-r3/` 下写入测量脚本、日志、对照截图与本裁决；未改生产 runtime/engine/terminal/meta/ui 代码、未改历史证据与 revpack。

---

## 6. 裁决结论

**阶段 2 实现/规范侧复核通过，供人类终审。**

依据：reviewer 独立打开并交互核验新版自包含审核包（14/20/3/1/0/2/16/32，R9 高亮 4 节点 4 边，节点/边/外部端口检查器齐备，缩放/平移/搜索生效，pageerror=[]、console error=[]、外部资源 0）；独立复跑全量 485 passed、protocol 7 passed、删除 13 passed、违规 117 passed、T2-8 14/14/14 + 6/6、meta 14/14 且 diff=0、loc 与 operator_layer 达标；原六项门禁无回退；活服务对照与包内截图一致；历史裁决、锁与审批 JSON 未被改动。

**边界说明（沿用用户口径）**：当前为程序设计/实现阶段，锁尚未正确造好、未经人类审核、未启用；本轮不以 `lock.py status/seal` 作为阶段 2 门禁。人类终审通过后，锁的启用、解锁及治理动作按规范另行办理；本裁决由 AI 独立审核工程师出具，不构成人类签署。

### 需人类终审的最小动作

1. 打开 `VISUAL-REVIEW.html`，在交互设计界面上抽查：R9 规则高亮、delay_feedback 断点检查器、回边 R9 闭环、dashboard 7 输入端口、engine.to_bus 5 消费体、缩放后标签。
2. 核对独立复跑记录（reviewer 目录日志）与本裁决第 2、4 节数字。
3. 确认无遗留门禁问题后，由人类按规范办理锁启用/解锁；本 reviewer 不代为签署。

### 非阻塞跟进项（不影响本轮通过结论）

- SELF-REVIEW §2 表格「478 passed」文案应更新为 485（证据日志已为 485）。

### 复核证据索引

- 独立目录：`v2/evidence/audit/reviewer-20261219-r3/`
- 关键日志：`01-pytest-full.log`、`02-protocol-visual-tests.log`、`03-loc.log`、`04-cli-check.log`、`05-t28-compare.log`、`06-engine-zero-change.log`、`09-meta-generation.log`、`10-meta-diff-zero.log`、`12-delete-pytest.log`、`13-semantic-matrix.log`、`15-violation-exact.log`、`16-html-render.log`、`17-live-probe.log`
- 交互/活服务结果：`html-review.json`、`live-probe.json`；对照截图：`live-01.png`、`live-protocol-overview.png`、`live-zoom.png`
- 被复核包：`v2/evidence/stage2/visual-review-20261218/VISUAL-REVIEW.html`（sha256 `e8373c525e195576127270ac980a00de9f8363ff141dd29243bdc29bcad17796`，5,959,016 B）、`SELF-REVIEW-lead.md`（sha256 `83f020b9f7fa8a09a1390381b0c63dfd18d732d865c183ea6681d80b9c1f6fa0`）
