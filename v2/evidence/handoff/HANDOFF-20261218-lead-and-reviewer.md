# 交接文档 · 统一体系统 v2 阶段 2 审核与实现状态

- 用途：新会话启动上下文。后续代理先读本文件，再动手。
- 基准时间：2026-12-18（+08:00）；**本轮清理与复核时间 2026-12-18 20:00 前后（+08:00）**
- 当前生效裁决：`v2/evidence/audit/VERDICT-42-stage2-spec-gate.md`
- 当前结论：**阶段 2 不通过 / 未验收 / 暂扣。**

> **工作原则**：人类只看结果。裁决/验收是**工作完成后的结论**，不是开工前置条件。不存在“先等人裁决再干活”。所有在本机可完成的工作——只读审核、补证、实现、测试、修工具、重跑证据、写报告——直接做完并交付结果。

> **用语更正（2026-12-18，按 `v2/spec.md` §10）**：
> - **造锁（seal）= 写锁**：`python v2/tools/lock.py seal [--decision ID]`，重扫七组写 `v2/locks/seal.lock.json`。
> - **用锁（verify）= 只读校验**：`python v2/tools/lock.py`（默认）/ `status`、CI `.github/workflows/v2-seal.yml`、预提交钩子（→ `python v2/tools/verify_staged.py`）。
> - 禁止只写「锁红」二字。必须写清：用锁校验 **exit 几** + **差异文件有哪些** + 差异属「磁盘已改而锁未重封」还是「锁已重封但改动无审批单」。
> - 退出码：`0` = 一致且无待审批（**唯一**可宣布通过的状态）；`1` = 不一致 / 审批单无效 / 锁变化未经批准（门禁事实，**不证明「锁坏了/造假」**）；`2` = 一致但有待审批（流程态，不是错误，也不是绿）。
> - 当前实测：`python v2/tools/lock.py status` → **exit 1 / 8 MISMATCH**（见 §3.3）。
> - **VERDICT-42 原件不改**：其 L62「锁红」、L106「前置锁红」、L111 前置条件序列中的「人类审批 A/B/C + 重封锁」等措辞按本条解释；裁决原件保持原样（历史件不重写）。
> - 详细依据：`v2/spec.md` §10（L240–260）、`v2/evidence/audit/SPEC-LOCK-REWRITE-20261218.md`。

---

## 0. 新会话启动协议

1. 读本文件。
2. 读 ST2 设计原文 `docs/deepseek_txt_20261211_dccfef.txt` 的 L153–207（6 体 / 15 语义 / 10 场景 / T2-1~T2-8 / 退出硬门禁）。
3. 读 `v2/docs/2-约束总表.md`（128 条），重点 A5、E7、M1–M11、G1–G7、T1–T6、C1–C5。
4. 读 `v2/evidence/audit/VERDICT-42-stage2-spec-gate.md`。
5. 读 `v2/spec.md` §10（造锁与用锁、exit 0/1/2 语义、引擎零改动判据）。
6. 默认状态是“不通过”，然后**直接继续干活**：把缺口证清、把能修的实现修掉、把能跑的证据跑出来、把结果报出来。不要以“需要谁决定”为理由停工。

### 禁止的偷懒结论

- “三件 sha 一致 → 阶段 2 通过”。
- “lock/check/verify 绿 → 设计符合”。
- “p24 exit 0 → ST2 通过”。
- “材料自洽/边界未变/渲染无 pageerror → 15 语义全过”。
- “产物头写着 meta.self → 就是元统一体生成”。
- “沙箱补丁/提案/探针输出 → 生产实现已通过”。
- “等价体自动等于 ST2 指定六体”。
- “S9 是 0/0 但可以按弱覆盖算过”。
- “锁红 → 功能已通过”或“锁红 → 锁坏了/造假”（按 §10 必须写 exit 码与差异文件）。
- “审批单 pending → 不能开工”（审批是完成后的结论事件）。
- “`lock.py status` exit 0 → 阶段 2 通过”（只证明锁与磁盘一致且无待审批，不证明设计符合）。

---

## 1. 规范与证据优先级

### 1.1 阶段 2 主规范

`docs/deepseek_txt_20261211_dccfef.txt`：

- L153–155：ST2 语义完备试验系统（硬门禁），目标 6 体覆盖 15 语义、10 场景全过、全部由元统一体生成。
- L157–163：指定 6 体 `tick_source`、`factor_calc`、`signal_pool`、`delay_feedback`、`materializer`、`dashboard_view`。
- L165–180：S1–S15，S9 为“背压：下游拥塞反压上游”。
- L182–192：SC1–SC10。
- L195–203：T2-1~T2-8，T2-8 为“手写 vs 生成比对，字节一致”。
- L205–207：退出硬门禁——15 语义＋10 场景全过；6 体全部由元统一体生成；删除检验通过；引擎零改动；元统一体 diff=0；不过不得进 ST3。

### 1.2 约束总表（与本轮直接相关）

- A5：唯一手写统一体是元统一体，其他由其生成。
- E1–E10：引擎五件事常数、订阅数据化、字节级快照、无业务状态、唯一时钟、先续订后发布、定时器不调用 fn、定时器堆不快照、背压不可无视。
- M1–M11：元统一体六件通用事为常数；只读 8 槽填 8 槽；代码线无具体算子/模板/schema/流名；新增业务不改元统一体；三线分离；模块关闭零成本；纯组织容器编译期消除。
- G1–G7：阵法→色身→生活环境三层无旁路；输出规则号；结界上锁；故意违规必须被拦。
- T1–T6：测试是统一体、五层测试、先测后开发、回放字节一致、定时序列一致、删除检验。
- C1–C5：完成看六件事、看系统证据不看声明、进度由系统算、红=未完成、配置变更当拍同步。

### 1.3 阶段 0 文档边界

`v2/spec.md`、`v2/tasks.md`、`v2/checklist.md` 是阶段 0 文档。阶段 0 通过不能推出阶段 2 通过；`v2/spec.md` 中出现的“阶段 2”字样在阶段 0 边界声明语境里，不能替代 ST2 直接规范。

---

## 2. 两层口径必须分开

### 2.1 材料包自洽口径（VERDICT-23–41）

检查对象：PACK / REVSION / AUDIT-PAGE 的字节、行数、sha、mtime、自指、控制字符、渲染链、pageerror，以及材料制作是否动了锁/审批/HEAD/冻结文件。

这些结论在自身范围内有效：只能证明材料文件可追溯、自洽。

### 2.2 设计/规范符合性口径（VERDICT-42 起）

主轴：ST2 硬门禁 + 128 条约束，直接对实现和测试取证。

结论：**阶段 2 不通过。** 这不是推翻 2.1 的测量，而是说明 2.1 根本不回答“阶段 2 是否合格”。

**今后阶段 2 的通过与否，一律以 2.2 判定。**

---

## 3. 当前状态

### 3.1 生效裁决文件

- `v2/evidence/audit/VERDICT-42-stage2-spec-gate.md`：124 行 / 10030 B / sha256 `45805ed05211beaa254c2d57623438465ba5a5723de490f0e777c7fb95c82e9c`。当前阶段 2 结论：不通过。
- `v2/evidence/audit/VERDICT-41-revpack-seventeenth-round-final.md`：sha256 `02f77afe1e7beb229167ffa5e11094645ba016774fc87b4407a6970bf537bcfe`。仅材料自洽口径历史结论，不能覆盖 VERDICT-42。
- 审计总索引：`v2/evidence/audit/README.md`（127 行 / 13190 B / sha256 前缀 `e852f2ab…`），其「当前状态（2026-12-18；机器输出为准，不是声明）」一节是当前事实入口。
- 阶段 2 门禁状态表：`v2/evidence/stage2/GATE-STATUS.md`（395 行 / 38669 B / sha256 前缀 `c09a6a4a…`），头部有时效声明块，§2 表已按 VERDICT-42 标注。

### 3.2 revpack 文件终值（lead 最后报告；仅作文件身份追踪）

| 文件 | 行 | 字节 | sha256 |
|---|---:|---:|---|
| `REVIEW-MATERIAL-PACK.md` | 606 | 121033 | `fb8d8a8f4decafb7d84cba4f3ba60b5772e2698a12810570cb74e5d07adfc575` |
| `REVSION-24.md` | 319 | 75682 | `7126aa3715dcd7c2351a3d68e74923e162f88a7c10ed258844c4e3e3522f4627` |
| `AUDIT-PAGE.html` | 384 | 79706 | `ed9d3d48e389f73073c1a26fc668cf5214307fa1054a099652b779cda72a5ca8` |
| raw/68 | 39 | 2059 | `26f1ea56ccdef2aef476409c082b9b44b9905cf9d8915f4b0dad2ec60deda132` |

要用这些数字就重新只读测量；不得当成 ST2 验收结果。

### 3.3 边界状态（2026-12-18 20:00 前后实测；机器输出为准）

- HEAD：`84d8786d6f71187d2a5e7789d5ea62717f2774e0`（`84d8786 v2(cli): U6 真实异常源 + U7 UI 用例端到端`）。
- `seal.lock.json`：39 行 / 2318 B，sha256 `6c42de22903d…`，mtime 12-13 15:05:32。**本轮未造锁**（未执行 `lock.py seal`）。
- `PENDING-APPROVALS.json`：47 行 / 1664 B，sha256 `3acc7e6bca29…`。
- **用锁校验** `python v2/tools/lock.py status`：**exit 1 / 8 MISMATCH**（末行 `LOCK_MISMATCH`）——
  `engine/engine/timer.py`、`meta/meta/assemble.py`、`meta/meta/canvas.py`、`meta/meta/meta_body.py`、
  `formation/seal/formation.py`、`terminal/terminal/server.py`、`terminal/terminal/static/index.html`、
  `terminal/terminal/static/terminal.js`。
  **读法**：这是**磁盘 ≠ 冻结锁**（锁未重封），不是「锁坏了」也不是「造假」；差异含 `engine/` ⇒ ST2「引擎零改动」不满足（判据见 `v2/spec.md` §10 判定规则 2）。
- `python v2/tools/lock.py pending`：**exit 0**，3 项待签署（`approvers: []`）：
  `A-form-bit-order`、`B-ui-forced-visualization`、`C-module-switch-compile-elimination-syncviz`。
- `engine/timer.py`：锁登记 sha `8fdc706aec1a0ec552d14a7ac04868006743f766e9a07465c93fabef9e4c686d`；磁盘 sha `86ea90e31522cf1dde0dc2a415de47f27f2fb799e154814e8538bcad58990b12`；不等；git status `M`（staged）。**会话开始前已漂移**（见 `v2/evidence/stage2/s9-a2-sandbox-REPORT.md` §9 第 4 条）。
- `operators.py`：工作树含阶段 2 算子实现改动，未构成已提交/已封存的生产闭环。
- **`python -m pytest v2/tests -q` → 447 passed**（2026-12-18 复核，约 230 s）。
- **U15 算子层门禁已实现**：`v2/cli.py` `_operator_layer_check`（L63–110，L109 接入 `check`）；`v2/tests/test_gate_operator_layer.py` 4 passed；`python v2/cli.py check` → `operator_layer {ok: true, errors: [], checked: 14}`（exit 0）。`DECISION-U15-gate-operator-layer.md` 仍 `pending`（治理欠账）。
- `python v2/tools/loc.py` 实测：engine 332（常数）/ meta 657（≤660）/ seed 157（≤800）/ formation 286（≤300）/ body_form 104（≤200）/ stub 27（≤100）。
- 无今日提交；未造锁（未执行 seal）；未改审批 JSON；未改冻结文件。

---

## 4. 阶段 2 硬门禁逐项结论

### 4.1 15 语义＋10 场景全过：**不满足**

`v2/evidence/stage2/r27-semantic-matrix.txt` 实测：

- S9 背压：强=0、弱=0，0 命中（矩阵 L43/L97）。
- 矩阵自述“docstring 命中 ≠ 断言成立”，有命中也不能直接算通过。
- 0 命中语义含 S9；10 场景同样没有“全过”的实测结论。

对应规范：ST2 L174（S9）、L205；v22.0 E7「不可无视背压 → 流实现强制」。

### 4.2 6 体全部由元统一体生成：**不满足**

- 指定六体：`tick_source`、`factor_calc`、`signal_pool`、`delay_feedback`、`materializer`、`dashboard_view`。
- `v2/config/bodies/` 现 14 个 id：`calc.ma20`、`dashboard_view`、`delay_feedback`、`delta.gen`、`exec.order`、`factor.perf`、`materializer`、`materializer.record`、`meta.self`、`signal_pool`、`sink.factor`、`src.bars`、`src.signal`、`term.display`。
- `tick_source`、`factor_calc` **不存在**，用 `src.bars`/`src.signal`、`calc.ma20`/`factor.perf` 替代——严格字面即缺口。
- `v2/pipeline.py` L44–46 只封送固定 10 键 + children id 列表。
- `v2/pipeline.py` L53 硬编码 `f"// generator: meta.self v1.0.0"`：产物署名是字面量，不是 meta.self 运行时产物。
- 即“由元统一体生成”没有可验证的真实生成链，不能靠产物头行宣称成立。

对应规范：ST2 L155/L157–163/L205；A5、E3。

### 4.3 删除检验：**有局部证据，不构成硬门禁通过**

已有删除/展开测试与报告，但补不上 S9、命名缺口、真实生成链、T2-8、引擎零改动（用锁校验 exit 1 / 8 MISMATCH）。不得写成“ST2 全门禁已过”。

### 4.4 引擎零改动：**不满足**

`engine/timer.py` 锁登记 sha 与磁盘 sha 不等，用锁校验 exit 1 / 8 MISMATCH。工作树与 HEAD 行数相同不改变这个事实：冻结锁字节已不一致。对 ST2 L206“引擎零改动”足以判不满足（判据：`v2/spec.md` §10 判定规则 2 —— 用锁校验的差异文件里含 `engine/` 即不满足）。对应 G6：结界代码上锁，改动需审批闭环。

### 4.5 元统一体 diff=0：**未证明**

需要“新增六体后元统一体 diff=0”的可复核基线与 diff 输出。现有材料不构成验收证据；“行数看起来没变”不能替代 diff。

### 4.6 T2-8 手写 vs 生成字节一致：**未实施（且「手写」半边按字面不成立）**

仓库无手写对照实现、无比对器。直接新增手写 L3/L4 对照体会撞 A5/E3/P7/R2/R3。合法做法是立刻设计并落地“元统一体产物 vs 再生成产物”的字节比对，产出 T2-8 证据；在此之前记“未实施/不通过”。
补充实测（`v2/evidence/stage2/T28-BYTES-FINDING.md`，113 行 / 6544 B）：产物可重新生成且 **14/14 逐字节一致**、`hash:` 行 14/14 自洽、比对器分辨力 6/6；但「手写」= **不成立**（无手写对照体，且补一份与四条约束逐字冲突）。口径三选一待定（开逃生口 / 解释为「元统一体产物 vs 再生成」比对 / 改文档口径），**不是开工前置**。

### 4.7 算子层门禁 U15：**已实现（2026-12-18 实测）；审批单仍 pending**

实测（2026-12-18）：`v2/cli.py` 含 `_operator_layer_check(config, operators_path=None)`（L63–110），L109 接入 `check`；`python v2/cli.py check` → `operator_layer: {ok: true, errors: [], checked: 14}`（exit 0）；`v2/tests/test_gate_operator_layer.py` **4 passed**；全量 `python -m pytest v2/tests -q` → **447 passed**。
治理状态：`v2/locks/decisions/DECISION-U15-gate-operator-layer.md` 的 `status` 仍 `pending`、`approvers: []`（**治理欠账，不是未实现**；按 `v2/spec.md` L3–5 审批是完成后的结论事件）。
注：VERDICT-42 的 §4.7 写「未实现，门禁失效」是 2026-12-18 早先时点结论，已被上述实测超越；**总裁决不改**，结论位仍为「阶段 2 不通过 / 未验收 / 暂扣」。

---

## 5. 治理与实现阻断（要在本机直接处理完）

### 5.1 `lock.py` 七组外文件判定缺陷

`scan()` 只覆盖七组 23 个冻结文件；`verify()` 对审批单 `changed_files` 中的七组外文件拿不到磁盘 hash，会把存在且 hash 正确的文件判成“被删除”。B/C 单的 glob/中文描述串、未声明哈希同样导致永不到 exit 0。

处理方式：直接修 `disk_hash()`/`changes` 解析，或把 `changed_files` 规范化为真实路径——做完出证据，不等人点头。
（证据：`v2/evidence/stage2/STAGE2-BLOCKERS-RELEASE-PLAN.md` §1 第 8 项、§10.1；该文件已按 `v2/spec.md` §10 改写口径，头部有时效声明。）

### 5.2 S9 未实现

S9 是技术缺口。先实现不触碰冻结引擎的路径（算子/流侧记账、容量、判据、认证测试），把 0/0 变成有强认证的实现；账要能对上：`sent + pending + dropped == pushed`，`pending ≤ cap`，快照恢复订阅与在途。
（沙箱可行性报告：`v2/evidence/stage2/s9-a2-sandbox-REPORT.md`（528 行 / 28884 B），§6 五个待定口径点；补丁未进工作区。）

### 5.3 审批单与治理欠账（不是开工前置）

- `lock.py pending` → 3 项 `pending`（A / B / C），`approvers: []`。
- `DECISION-U15` 亦 `pending`（但代码已实现，见 §4.7）。
- 这些是**治理欠账**（未签署），按 `v2/spec.md` L3–5 不构成开工前置；签署是完成后的结论事件。

---

## 6. 推进顺序（做完即交结果；审批与验收是结果事件，不是前置）

顺序只表示依赖，不表示等人：

0. 修治理工具/规范化 `changed_files`，跑出锁与审批门禁结果。
1. 实现 S9 并落强认证测试（尽量不动冻结引擎；确需动引擎字节才另行记录）。
2. **实现 U15 算子层门禁 + `test_gate_operator_layer.py`** —— **2026-12-18 已实现**（4 passed、`cli check` operator_layer ok checked=14），审批单仍 pending。
3. 补齐 A/B/C 变更证据、处理 `engine/timer.py` 去留，**造锁**（`lock.py seal`）后重跑用锁校验；重封后重跑故意违规测试。
4. 按严格字面处理 ST2 命名缺口与 T2-8：落“元统一体产物 vs 再生成”字节比对证据。
5. 重跑六项：15 语义、10 场景、删除检验、引擎零改动、元统一体 diff=0、T2-8；每项带命令、cwd、时间戳、exit code、原始输出。
6. 出新的独立审核裁决，替换 VERDICT-42 的结论位（**这是完成后的结果事件**）。

> **不得**把第 0–5 步写成「等人类审批后才能开始」。审批单 pending 是治理欠账，开工不以其为前置。

---

## 7. 结论用语规范

可以说：

- “材料包自洽/文件身份测量通过（仅此范围）。”
- “该项有局部证据，但 ST2 退出条件未证明；继续补。”
- “S9 仍未通过；阶段 2 暂扣。”
- “用锁校验 exit 1 / 8 MISMATCH（差异含 `engine/timer.py`），引擎零改动不满足。”
- “锁文件一致但存在 3 项待审批（exit 2），不得据此宣布通过。”
- “当前证据支持不通过/未证明/缺口；按上文继续做完交结果。”

不可以说：

- “三件同步所以阶段 2 通过。”
- “边界干净所以 ST2 通过。”
- “锁红但功能已通过。”（按 §10 禁用「锁红」二字，须写 exit 码与差异文件）
- “锁红 = 锁坏了/造假。”
- “S9 0/0 按弱覆盖算过。”
- “等价体自动等于指定六体。”
- “产物头写 meta.self 所以是元统一体生成。”
- “审批材料已整理所以审批已完成。”
- “审批单 pending 所以不能开工。”
- “沙箱/探针通过所以生产已通过。”

---

## 8. 角色

### lead（实现侧）

做只读复核、补证、写方案、实现、测试、重跑证据。不伪造审批人、不虚报通过、不把提案当完成。

### reviewer（独立审核侧）

按设计/规范判断实现是否合格；写裁决、做只读测量、归档证据；不把材料自洽升格为设计通过、不改生产实现。

### 人类

只看结果。裁决与验收是工作完成之后的结论事件，不是开工前置条件。不存在“等人裁决后才开始”。

---

## 9. 证据索引

- ST2 设计：`docs/deepseek_txt_20261211_dccfef.txt`
- 128 条约束：`v2/docs/2-约束总表.md`
- 阶段 0 边界 + **造锁/用锁规范**：`v2/spec.md`（§10 在 L240–260；sha256 前缀 `13e189ee…`）
- 规范重写说明：`v2/evidence/audit/SPEC-LOCK-REWRITE-20261218.md`（51 行 / 4953 B）
- 审计总索引（当前状态入口）：`v2/evidence/audit/README.md`（127 行 / 13190 B / sha `e852f2ab…`）
- 阻断总表：`v2/evidence/stage2/STAGE2-BLOCKERS-RELEASE-PLAN.md`（419 行 / 70390 B / sha `9513f286…`；已按 §10 改口径）
- 阶段 2 门禁状态：`v2/evidence/stage2/GATE-STATUS.md`（395 行 / 38669 B / sha `c09a6a4a…`）
- 语义/场景矩阵：`v2/evidence/stage2/r27-semantic-matrix.txt`
- ST2 命名实测：`v2/evidence/stage2/st2-names.txt`
- S9 沙箱报告：`v2/evidence/stage2/s9-a2-sandbox-REPORT.md`（528 行 / 28884 B / sha `4560e1f8…`）
- T2-8 字节实测：`v2/evidence/stage2/T28-BYTES-FINDING.md`（113 行 / 6544 B / sha `ae66b869…`）
- 2026-12-16 审计报告：`v2/evidence/stage2/audit-20261216/AUDIT-REPORT.md`（417 行 / 80184 B / sha `f3f67099…`）
- 形态号位序提交件（历史）：`v2/evidence/audit/SUBMISSION-02-form-bit-order.md`（128 行 / 6426 B / sha `4a67332a…`）
- 设计级裁决：`v2/evidence/audit/VERDICT-42-stage2-spec-gate.md`（124 行 / 10030 B）
- 裁决全表：`v2/evidence/audit/VERDICT-10`…`VERDICT-42`（含 `VERDICT-22-附1-r29复核.md`、`VERDICT-22-附2-r29b复核.md`）
- 材料自洽历史：`v2/evidence/audit/VERDICT-23…VERDICT-41`
- 阶段 1 审核收尾：`v2/evidence/audit/STAGE1-REVIEW-CLOSED.json`
- revpack：`v2/evidence/revpack-20261216/`（提案 T1–T4 为草案，未签署；不改历史件）
- 只读探针：`v2/evidence/audit/tmp/m42a.py`（tmp 下另有约 106 个探针文件）

---

## 10. 交接声明

- 本文件是新会话启动上下文，不是阶段 2 通过证书。
- 当前唯一有效实质结论：**阶段 2 不通过 / 未验收 / 暂扣**。
- 材料自洽结论保留原范围，不得污染设计/规范验收口径。
- 任何后续会话发现本文件与规范原文冲突，以规范原文为准并立即更正，不默默改口。
- **本轮（2026-12-18 20:00 前后）只做文档清理，未改生产代码、配置、锁、审批 JSON、冻结文件、证据包**：
  - 已清理（只改过期口径/时效标注，不删历史实测内容）：
    - `v2/evidence/audit/README.md`（补 VERDICT-11..42 凭证表、加「当前状态（机器输出为准）」节、把「待用户执行」改为「未收口的安全事项」并注明与阶段门禁无关、新增「已过期口径的处置」节、补 4 条提交行）
    - `v2/evidence/stage2/GATE-STATUS.md`（395 行 / 38669 B / sha `c09a6a4a…`；头部时效声明块、§2 表按 VERDICT-42 加删除线标注、全量测试补 447 passed、§4 U15 补已实现、§8 两处「须由人类审批人清/唯一剩余阻塞是审批」加 2026-12-18 注（被 VERDICT-42 取代、改为待完成动作）、§9.3 S9 判为不实并加删除线）
    - `v2/evidence/stage2/STAGE2-BLOCKERS-RELEASE-PLAN.md`（419 行 / 70390 B / sha `9513f286…`；头部时效与口径声明；「待人类决策/需要人类做什么/人类二选一/在获批后执行/需人类裁决/锁红」→ 待完成动作/结果事件/用锁校验 exit 1 / 8 MISMATCH；U15 状态更新为已实现；§6「未实现 U15」加 2026-12-18 注）
    - `v2/evidence/stage2/audit-20261216/AUDIT-REPORT.md`（417 行 / 80184 B / sha `f3f67099…`；头部 5 条时效与口径声明、判定标签「待人类决策」加读法注、§四.C 修复顺序去「获授权后」并改「签署 → 造锁 → 用锁校验 exit 0」、§五 表标签与尾条「前置锁红」按 §10 改写）
    - `v2/evidence/stage2/s9-a2-sandbox-REPORT.md`（528 行 / 28884 B / sha `4560e1f8…`；头部口径声明；§6 标题与 A-1..A-5 去裁决化；§9 第 4 条「未重封」改写并注明 timer.py 会话前已漂移）
    - `v2/evidence/stage2/T28-BYTES-FINDING.md`（113 行 / 6544 B / sha `ae66b869…`；L99「待人类决策/所有者裁决」→ 待定口径）
    - `v2/locks/decisions/DECISION-U15-gate-operator-layer.md`（72 行 / 4499 B / sha `4fe44751…`；状态行与 §6「未实现」改为已实现事实，注明审批单仍 pending；**未改 JSON 锁单**）
    - `v2/evidence/ui-forced-visualization.md`（141 行 / 5462 B / sha `1639e2e4…`；头部口径声明、§5 标题改「未签署清单」、门禁输出标为 2026-12-14 时点并注明当前 exit 1 / 8 MISMATCH）
    - `v2/evidence/stage1/REPORT.md`（125 行 / 6421 B / sha `b71ea0da…`；标题/状态改时点快照、头部时效声明、lock.py 行与 §10 门禁句按 §10 改写）
    - `v2/evidence/stage1/SEAL-AMENDMENT-REVIEW.md`（99 行 / 4730 B / sha `e7682779…`；标为历史件、审核已结束）
    - `v2/evidence/stage0/REPORT.md`（114 行 / 6465 B / sha `0354aaaf…`；「已批准」→「生效」、头部时效声明、上锁句标时点）
    - `v2/evidence/audit/SUBMISSION-02-form-bit-order.md`（128 行 / 6426 B / sha `4a67332a…`；头部时效声明：争点已有 VERDICT-02/03/04 裁决，「请裁决/等审核后再封」为旧口径）
    - `v2/spec.md`（重写，含 §10 造锁/用锁；346 行 / 22157 B / sha `13e189ee78c5…`）
    - `v2/tasks.md`（阶段 2 退出补「相对冻结锁（判据见 spec §10）」与当前实测；187 行 / 14051 B / sha `3e1b9692…`）
    - `v2/checklist.md`（97 行 / 4813 B / sha `7fd2749f…`；头部时效声明；F 节「磁盘 sha256 与锁文件一致」由 `[x]` 改 `[ ]` 并注明当前 exit 1 / 8 MISMATCH；七组含 `core/`；A 节与 F 节口径指向 §10）
    - `v2/README.md`（46 行 / 2554 B / sha `bae2799c…`；代码结构行数更新为 loc.py 实测）
  - 已删除：异常命名的临时文件（`…oopsdummy`，非证据）已不在工作区；当前全仓扫描 `oops|dummy|非 ASCII 文件名` 0 命中；`v2/evidence/audit/tmp/` 余 106 个探针/截图文件（`m40a.py`…`m42a.py` 等只读探针保留）。
  - 未改（历史件保留原文）：`v2/evidence/audit/VERDICT-*`、`v2/evidence/revpack-20261216/*`、`v2/locks/*.json`、所有 `v2/engine/**`、`v2/meta/**`、`v2/seal/**`、`v2/config/**`、`v2/artifacts/**`。
  - 历史件（VERDICT-42 等）中的「锁红」「人类审批 A/B/C + 重封锁」等措辞按 `v2/spec.md` §10 解释，**原件不改**。

---

**新会话从这里开始：按 ST2 规范继续审核与实现，阶段 2 当前不通过。**
