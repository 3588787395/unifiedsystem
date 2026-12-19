# VERDICT-46 · 阶段 2 可视化审核包独立复核裁决（reviewer，实现/规范侧，供人类终审）

- 复核人：reviewer（独立审核侧，AI，非人类，未自批、未代签）
- 复核时间：2026-12-18 23:35（+08:00）
- 工作树：`/home/user/Doubao/chats/38461119290187010/unifiedsystem`；HEAD `84d8786d6f71187d2a5e7789d5ea62717f2774e0`（main）
- 被复核包：`v2/evidence/stage2/visual-review-20261218/`
- 复核方式：只读独立复跑 + 独立 playwright 渲染 + 独立活画布采集；未修改生产实现、锁/审批 JSON、VERDICT-42/43/44/45、revpack 与历史证据；**未执行 `lock.py seal`**。
- 本轮复核日志目录：`v2/evidence/audit/reviewer-20261218-visual/`（脚本、原始输出、截图、JSON 均可追溯）。

## 裁决结论

**阶段 2 复核通过（实现/规范侧，供人类终审）。**

依据：本轮独立复跑的六项 ST2 实现/规范门禁全部满足，可视化审核包 HTML 自包含、可渲染、4 张活画布截图真实且两次采样 HUD 确有变化，包内数据与 raw 原始日志及独立实测一致。

**阶段性质口径（用户 2026-12-18）**：当前是程序设计/实现阶段，冻结锁尚未正确造好、未经人类审核、未启用，未到用锁阶段；本轮复核**不以** `lock.py status/seal` 作为阶段 2 门禁。人类终审与后续锁启用/解锁治理另行按规范办理。本件不把材料自洽升格为设计通过；通过依据是下列独立复跑的实现门禁与可视化证据。

---

## ① HTML 渲染与自包含复核（独立 playwright）

脚本：`check_html_reviewer.py`；输出：`html-render.json`、`16-html-render.log`（exit 0）。

| 检查项 | 实测 |
|---|---|
| title | `统一体系统 v2 · 阶段2复核可视化审核包（人类终审）` |
| h1 | 1：`统一体系统 v2 · 阶段 2 复核可视化审核包` |
| h2 | 8（总览 / 六项门禁 / 活画布 / T2-8 明细 / 语义场景矩阵 / 命令证据 / 审核工程师复核 / 人类终审签署区） |
| 表格 | 5 |
| 图片 | 4，`complete && naturalWidth>0` 全为真；natural 1600×950 ×4 |
| pageerror | `[]` |
| console error（本地 file:// 包页） | `[]` |
| 外部依赖 | 无 `http(s)://` 外链、无 `<link>`、无 `<script>`；4 张图均为内嵌 `data:image/png;base64,` |
| 自包含判定 | **是**：单文件 HTML 脱离网络可完整渲染 |

**关于包内 `capture_visual.log` 的 404**：该 404 发生在**活画布服务页** `http://127.0.0.1:8791/?ws=8792`，不是本审核 HTML。独立复核时对临时服务逐一探活：根路径 200、`terminal.js` 200、`/favicon.ico` 404（静态目录无 favicon，浏览器自动请求所致）。该 404 不影响画布绘制与 14/14 绿卡显示；审核 HTML 自身零 console error。

**HTML 数据与 raw 一致性核对**：总览卡片 14 配置 / 478 测试 / 117 违规 / 13 删除 / 13 S9 / 14/14 T2-8 / 332 引擎 / 659 元统一体，与 `raw/` 日志及本轮独立实测一致；T2-8 明细 14 行全 ✔（`raw/t28-report.json`，14/14 再生成、14/14 参考编码器、6/6 变异分辨力、hash 自洽）；语义/场景矩阵 S9 强=14、SC1=1 … SC10=1，与 `raw/07-semantic-matrix.log` 一致。

### ① 附注（非阻塞）
- HTML 第六节全量测试耗时硬编码为 `127.84s`，而 `raw/11-pytest-full.log` 为 `126.65s`（本轮独立复跑 `126.08s`）；通过数 478 正确，仅 elapsed 秒数不一致，不影响门禁判定。
- HTML 7.2 节在打包时嵌入占位文本「（审核工程师复核中/见 VERDICT-46 原件）」：这是打包顺序所致（HTML 先于本裁决生成）；复核结论以本件 `VERDICT-46` 及其 `raw/` 逐字节副本为准，未改动 lead 包内 HTML。

---

## ② 六项实现门禁独立复跑（cwd=仓库根，全部 exit 0）

| 门禁 | 命令 | 本轮实测 | 日志 |
|---|---|---|---|
| 全量测试 | `python3 -m pytest v2/tests -q` | **478 passed**（126.08s） | `11-pytest-full.log` |
| T2-8 字节一致 | `python3 v2/tools/t28_compare.py --json …/t28-report.json` | 14/14 再生成一致、14/14 参考编码器一致、6/6 变异分辨力、ok=true；14 行 hash 自洽 | `05-t28-compare.log`、`t28-report.json` |
| meta.self 真实生成 | `check_meta_generation.py` | `pipeline_has_generator_literal=False`；`meta_body_has_render_artifact=True`；**14/14** artifact 字节与磁盘逐字节一致；`META_SELF_GENERATES_ARTIFACTS` | `09-meta-generation.log` |
| 引擎零改动 | `git diff --stat HEAD -- v2/engine`；`git status --short -- v2/engine`；`sha256sum v2/engine/*.py` | diff 空、status 空；6 文件 sha 与基线一致；`timer.py=8fdc706aec1a…c686d`；engine 332 行 | `06-engine-zero-change.log` |
| 元统一体 diff=0 | `check_meta_diff_zero.py` | 7 个 meta 文件、14 体生成前后 sha256 diff=`[]`，`META_DIFF_0`；meta 659≤660 | `10-meta-diff-zero.log` |
| 行数常数 | `python3 v2/tools/loc.py` | engine 332 / meta 659 / seed 157 / formation 286 / body_form 104 / stub 27，全 OK | `03-loc.log` |
| 配置/算子检查 | `python3 v2/cli.py check` | ok=true，rules=[]，problems=[]，`operator_layer.ok=true, checked=14` | `04-cli-check.log` |
| 语义/场景矩阵 | `python3 v2/evidence/audit/s27-semantic-matrix.py` | 371 测试函数；S1–S15、SC1–SC10 强命中均非空（S9=14） | `07-semantic-matrix.log` |
| 删除检验 | `pytest v2/tests/test_stage2_delete.py -q` | **13 passed** | `12-delete-pytest.log` |
| 故意违规/结界 | 五文件套件 | **117 passed** | `13-violation-pytest.log` |
| S9 背压 | `pytest v2/tests/test_backpressure_s9.py -q` | **13 passed** | `13a-s9-tests.log` |

**矩阵口径沿用 VERDICT-45**：矩阵只统计测试 docstring 声称覆盖；逐条断言由 478 passed 套件与独立探针支撑。S9 实现为真实守恒（sent+pending+dropped==pushed、pending 有界、快照恢复、拥塞信号回传上游），非 docstring 命中。

**六项 ST2 退出条件对应判定**：
1. 15 语义 + 10 场景全过 —— 满足（矩阵非空 + 478 passed）。
2. 6 体全部由元统一体生成（真实生成链）—— 满足（14/14 字节一致、头行取自实例 `self.id/self.version`、pipeline 无 generator 字面量；ST2 六名 `tick_source/factor_calc/signal_pool/delay_feedback/materializer/dashboard_view` 全部落地）。
3. 删除检验通过 —— 满足（13 passed，8 维删除）。
4. 引擎零改动 —— 满足（diff/status 空，6/6 锁登记一致）。
5. 元统一体 diff=0 —— 满足（diff=`[]`）。
6. T2-8 字节一致 —— 满足（14/14 + 6/6 分辨力）。**口径保留项**：T2-8「手写」半边落地为独立参考编码器（只读 YAML，不 import meta/pipeline/seal），不是手写 L3/L4 统一体（A5/E3/P7/R2/R3 禁止）；该口径是否等同规范字面要求，留人类终审裁定。

---

## ③ 活画布截图真实性与脚本审查

### ③.1 包内截图核验（`shots/`）

| 截图 | 内容核验 |
|---|---|
| `01-live-canvas.png`（sha256 `0a33123df67aa43c`，177081 B） | 顶栏「进度 14 / 14 绿卡」；14 张体卡；每卡 C1产物…C6删除 六枚绿卡「已完成（六件事全过）」；HUD `图元 312 · 相机 (0,0) ×1.00` |
| `02-live-canvas-later.png`（`c7b4ab6efc3461a9`，177365 B） | 二次采样；各卡计数前进（如 dashboard_view 52/52、meta.self 286/286、signal_pool 59/51）；像素级与 01 差异 7156 px，mean 0.153，非静态图 |
| `03-gate-panel.png`（`7521d5bccde45236`，239531 B） | 闸门/开关面板：逐体列 F 形态与 M1–M11 闸门过检标记 |
| `04-protocol-panel.png`（`8c8b96618e5ee76f`，282349 B） | 协议表 R1–R16 + 32 形态 F00–F31；F16/F00 标红「无能力且无 children」；面板文本 742 字符，与 `capture_visual.log` 一致 |
| `05-audit-package-page.png`（`268b143ac9e326b0`，178220 B） | 审核 HTML 顶部渲染：口径框、总览 8 卡、六项门禁表，与本包 HTML 一致 |

`capture_visual.log` 两帧 HUD：`98fd3ab12f50` → `ff4e7bc954b1`，`hud_changed=true`。

### ③.2 独立复跑活画布（临时端口 8801，已关闭）

脚本：`capture_reviewer.py`；输出：`rv-01-live-canvas.png`、`rv-02-live-canvas-later.png`、`rv-live-canvas.json`、`15-live-canvas.log`（exit 0）。

- 后台启动 `python3 v2/evidence/stage2/visual-review-20261218/run_visual.py 8801`；探活根 200、`terminal.js` 200、`favicon.ico` 404。
- 两次独立采样 HUD：`帧 95ac7aef2fc6`（图元 312）→ `帧 59773265d62e`（图元 308），`hud_changed=true`；两帧像素差异 12747 px、mean 0.558。
- 截图复核：rv-01 顶栏「进度 14 / 14 绿卡」、14 卡、六枚绿卡/卡，与包内截图一致。
- 采集结束后确认 8801 端口已停（再探 `http_code=000`），无 reviewer 进程残留。

**渲染机制备注**：体卡由 `terminal.js` 绘制到 `<canvas id="c">`（2D ctx，`fillText`），不在 DOM innerText；因此以截图作为卡片/绿卡证据，DOM 文本计数不适用（reviewer 采集脚本内 `done_tags` 计数为 0 属机制原因，不代表缺卡）。

### ③.3 `run_visual.py` 生产改动核查

只读审查 `run_visual.py`：
- 仅 import `v2.cli._load/_anomaly_of`、`v2.runtime.spawn.spawn`、`v2.terminal.server.TerminalServer`；把 stage1 `evidence.json` 旧键 `src.bars→tick_source`、`calc.ma20→factor_calc` 映射后写入内存 `meta.state["证据"]`。
- **无文件写操作、无引擎/终端/元统一体源码改动**；未改 `v2/engine`、`v2/terminal`、`v2/meta`、`v2/pipeline.py`、`v2/runtime`。
- 证据映射只改键名，不伪造 `done/test_ok`；stage1 证据 14 体六件事均为 True（`raw`/`evidence.json` 可查），其真实性由本轮 478 passed 套件独立支撑。

---

## ④ 自洽性 / 虚报核对

| 核对项 | 结果 |
|---|---|
| 包内 `raw/` 日志 vs 本轮独立复跑 | 关键数字全部一致：478、13、117、13(S9)、14/14、6/6、332、659、157、286、104、27、operator 14、S9 强=14 |
| `raw/t28-report.json` vs reviewer 独立生成 | 逐字节一致（SAME）；14 行全 `byte_identical/reference_identical/hash_self_consistent` |
| `raw/VERDICT-45…md` vs 原件 | **逐字节一致**，sha256 `f0a93623bd70d6e94a3c8df7121da8dbdb91b56d384a0f5c4dafee265a8441ca`（`cmp` IDENTICAL） |
| T2-8 口径披露 | HTML 与 SELF-REVIEW 均如实写明「手写半边为独立参考编码器，非手写 L3/L4 体」，未掩盖保留项 |
| 夸大/无证据声明 | 未发现。badge「lead 自审通过 / 审核工程师复核：六项实现门禁满足」与独立实测相符；未把提案/探针当生产实现 |
| 已知非阻塞不一致 | ① HTML 全量测试耗时 `127.84s` vs raw `126.65s`（通过数正确）；② HTML 7.2 为打包顺序占位文本，结论以本件为准 |

### SELF-REVIEW-lead.md 逐项比对
- 六项门禁结论（§1）与本轮实测一致；§2 证据表路径与 raw/ 文件对应；§3 活画布说明与截图/采集日志一致；§4 明确「待人类终审，锁启用/解锁另行办理」，口径与本件相同。未发现 lead 自审虚报。

---

## 五、复核披露与边界

- 本轮仅新增 `VERDICT-46` 原件、`raw/VERDICT-46…md` 逐字节副本，以及 `v2/evidence/audit/reviewer-20261218-visual/` 下的只读脚本、原始日志、截图与 JSON；未改生产实现、锁、审批 JSON、VERDICT-42/43/44/45 与历史证据。
- 本件为 reviewer 独立复核意见，**不构成人类终审签署**；终审人、日期、签署意见须由人类在终审环节填写。
- 待人类终审后，锁启用/解锁治理按 `VERDICT-45` 与 `reviewer-20261218-governance-check.md` 所列最小动作清单办理；本轮不触发 seal。
