# 阶段 2 暂扣解除方案与待完成清单（lead 权限内交付；**时点文档 2026-12-16，口径已按 `v2/spec.md` §10 更正**）

> **时效与口径声明（2026-12-18 reviewer 标注，不改下文历史实测）**
>
> 1. **本文件不是当前结论。** 当前生效总裁决是 `v2/evidence/audit/VERDICT-42-stage2-spec-gate.md`：**阶段 2 不通过 / 未验收 / 暂扣**。本文件写于 2026-12-16（VERDICT-22 时点），其中「待人类裁决 / 待人类决策 / 需要人类做什么」的措辞是**旧口径**，按 `v2/spec.md` L3–5 与 §10 应读作：**待完成动作 / 结果事件**。审批与验收是**完成后的结论事件，不是开工前置**；下表任何一项都不得被当作「必须先拿到人类裁决才能动手」。
> 2. **「锁红」一词已废弃**（`v2/spec.md` §10 用语规则 6）。判定须写清：用锁校验（`lock.py` / `lock.py status`）**exit 几**、**差异文件有哪些**、差异属「磁盘已改而锁未重封」还是「锁已重封但改动无审批单」。
> 3. **当前实测（2026-12-18）**：`python v2/tools/lock.py status` → **exit 1 / 8 MISMATCH**（`engine/timer.py`、`meta/assemble.py`、`meta/canvas.py`、`meta/meta_body.py`、`formation/formation.py`、`terminal/server.py`、`terminal/static/index.html`、`terminal/static/terminal.js`）；`lock.py pending` → 3 项（A / B / C），`approvers` 均为 `[]`。**造锁（`lock.py seal`，写锁）与用锁（`lock.py` / `status` / 钩子 / CI，只读）是两件事**，不得混说。
> 4. 下文中的「须人类裁决」处，按第 1 条读作「需在规范层面定口径（取舍已写入规范或由实现方按规范自定），并留下可核验的结果证据」。**不由本文件自判任何阶段通过。**

- 编制：lead（主代理）
- 编制时间：2026-12-16（Asia/Shanghai）
- 依据：`v2/evidence/stage2/audit-20261216/AUDIT-REPORT.md`（**409 行**，v2 修订版 + §六 r29 更正账；VERDICT-20/21/22 已闭环）、`v2/evidence/audit/VERDICT-20-s9-stage2-round2.md`（142 行）、`v2/evidence/audit/VERDICT-21-stage2-release-plan.md`（303 行）、`v2/evidence/audit/VERDICT-22-stage2-final-supplement.md`（**本方案的终审，reviewer 原文逐字转抄**）、`v2/evidence/audit/VERDICT-18-*.md`、`docs/` 原文、`git` 实测
- 性质：**只读分析与方案**。本轮未修改任何生产文件、锁、审批 JSON、`*.generated.txt`，未提交、未合并、未重封锁。
- **v2 修订（2026-12-16，按 VERDICT-21）**：VERDICT-21 对本方案四项裁决为「1 成立 / 2、3、4 部分成立」，结论维持**未验收 / 暂扣**。本版已就地改正被驳回的事实与引用，新增 §1 第 8 项（`lock.py` 判不出七组外已批准文件——**它使「锁转绿」这条路当前不可达**，VERDICT-21 §3 指出、lead 已独立复现）、§7 落账表、§8 本轮实测补记。**部分成立不是放行**。

## 0. 权限边界（先定）

| lead 能做 | lead 不能做 |
|---|---|
| 只读复核、补证、编写方案与测试计划 | 自批 DECISION、伪造审批人、改审批状态 |
| 提出具体 diff 计划 / 文件清单 / 测试计划 / 风险 | 提交或合并暂扣的交付物 |
| 在获批后执行实现并重跑证据 | 在审批未通过前改冻结组文件、改 `v2/engine/`、改 U15 列出的文件 |

> **口径更正（2026-12-18）**：右列写的是**治理约束**（冻结组改动须有审批单才可重封），不是「开工前置」；审批与验收是完成后的结论事件（`v2/spec.md` L3–5）。

**结论维持：阶段 2 未验收 / 暂扣。** 解除暂扣的条件是硬门禁逐项达标并留下结果证据（见 VERDICT-42）；审批是完成后的结论事件，不是开工前置。

## 1. 待完成事项清单（**12 项** —— 1–9 为原有，10–12 为 VERDICT-22 §十 新增；逐项列原文 / 现状 / 影响 / 所需动作）

> **旧口径 → 新口径**：标题原为「待人类决策清单」，列头原为「需要人类做什么」。按 `v2/spec.md` L3–5 / §10，这些是**待完成动作**（含规范层面定口径与治理签批），不是开工前置。

| # | 事项 | 原文 / 现状事实 | 影响 | 所需动作（旧称「需要人类做什么」） |
|---|---|---|---|---|
| 1 | **DECISION-A 审批** | `v2/core/protocol.py` 形态号位序修复（冻结层）。**实测（`verify-release-plan.txt`、`r26-lock-diskhash.txt`）**：磁盘 `sha256=02c3231e…` == `seal.lock.json` 的 `core/protocol.py` 条目 == `HEAD:v2/core/protocol.py`（`c0d6374`）→ `core/*` 当前 **MATCH**，且它是**唯一** `changed_files` 全落在七组 seal 覆盖内、且组内哈希与磁盘一致的单（`r26-lock-diskhash.txt` §1/§3）；但 DECISION-A 的 `process_violation` 自述「冻结层改动未附 ≥2 人审批即写入」「改动后自行 seal，使锁文件含新哈希」——即锁在**同一基线提交 `c0d6374`** 里就被改成了新哈希（`git log -- v2/locks/seal.lock.json` 仅 `c0d6374` 一次）。`status: pending`、`approvers: []`；`changed_files: ['v2/core/protocol.py']` | **不批不会让 `core/*` 变红**——它已经「先改后封」地在基线里变绿了，这是治理欠账，不是用锁校验的差异项。**三条路（VERDICT-21 §1 补正，原方案只写了两条）**：(a) 追认（签署）；(b) 按 `rollback` 回退并重封（造锁）；(c) **长期停在 `exit 2`** ——`lock.py` L256–260 的 MISMATCH 判定在前，清掉 8 个 MISMATCH、B/C 仍 pending 时 `verify()` 返回 **2**（锁一致但有待审批），不是 0。**`exit 2` 不是绿**。另：哈希相等**不消解** `process_violation`（自封 + 对外陈述不实） | 二选一（结果动作）：**签署 DECISION-A**（≥2 名非作者人类审批人落签，追认已入库的位序修复），或**按 `rollback` 字段执行并重封**。**不签则允许长期停 `exit 2`，但不得宣称锁绿。** lead 不自行追认、不回退 |
| 2 | **DECISION-B 审批** | UI 强制可视化（`meta/canvas.py`、`meta/meta_body.py`、`terminal/server.py`、`terminal/static/index.html`、`terminal/static/terminal.js`、`engine/timer.py`、`cli.py`、`runtime/spawn.py`、`term.display/body.yaml`）。`pending`、`approvers: []`。**实测（`r26-bc-reachability.txt`）**：9 个 `changed_files` 中 **3 个在七组 seal 之外**（`cli.py`、`runtime/spawn.py`、`config/bodies/term.display/body.yaml`），**4 个组内文件的声明哈希已被 DECISION-C 取代**（`meta/canvas.py`、`meta/meta_body.py`、`terminal/static/index.html`、`terminal/static/terminal.js`：B 声明的是 C 改动前的旧值，`declared≠disk`） | 未签署 → **用锁校验 exit 1 / 8 MISMATCH 持续**（**8 个差异文件之一 `engine/timer.py` 直接源于此**）；「引擎零改动」字面不成立；**UI 强制可视化（turn-51 判决）的交付物无法正式闭环**。**且（VERDICT-21 §3 新事实，lead 已复现）**：**只签 B 什么都不改善** —— 单独把 B 置为 approved 后 `verify()` 仍 `exit=1`（7 条：3 条「七组外被判删除」+ 4 条「批准后又被改动」）。B 必须与 C **同批**才可能推进 | **≥2 名非作者人类审批人**；须明确知悉 ① `engine/timer.py` 的 4 行改动使「引擎零改动」字面失效；② **B 与 C 强耦合，只签 B 无效**；③ B 与 C 的 `changed_files` 里含七组外文件，**补齐审批人 + 重封（造锁）后 `verify()` 仍 `exit=1`**（见 #8），须先处理 #8 |
| 3 | **DECISION-C 审批** | 模块开关 M1–M11 编译期消除 + S12 + 闸门/开关同步可视化（`meta/assemble.py`、`meta/meta_body.py`、`meta/canvas.py`、`seal/formation.py`、`terminal/*`、14 份 `body.yaml`、4 份测试）。`pending`、`approvers: []`。**实测**：12 个 `changed_files` 中 **6 个在七组 seal 之外**（`config/bodies/*/body.yaml`、`evidence/stage2/GATE-STATUS.md`、4 份测试）；组内 6 个文件的声明哈希**全部 == 磁盘**（`MATCH`） | 未签署 → **用锁校验 exit 1 / 8 MISMATCH 持续**；模块开关（turn-51 强制要求）与同步可视化无法正式闭环。**单独签 C 也无效**：`verify()` `exit=1`，6 条全部是「七组外文件被判删除」。**B+C 同批仍 `exit=1`**（9 条） | **≥2 名非作者人类审批人**（DECISION-C 的 `approval_note` 已自述「当前可计数的非作者人类审批人不足 2 人，无法闭合」）；须与 B 同批，且须先处理 #8 |
| 4 | **S9 修复方向** | `docs/deepseek_txt_20261212_379502.txt` L139「不可无视背压 → 流实现强制」；L138「上游可选择阻塞或丢弃（按流契约声明）」；`F-STR-03 背压反向传导`。代码实测：`block` 下事件既不入队也不计 `dropped`；`deliver()` 丢弃 `publish()` 返回值；订阅级 `backpressure` 死字段；`counters["out"]` 无差别自增。**方向已定，属技术缺口，非补证** | 不修 → S9 永久未通过，阶段 2 不可能验收。**另（VERDICT-21 §4 补正）**：ST2 的「引擎零改动」退出条件在 S9 修复后将**永久无法按字面满足**（`v2/engine/` 必须改），该条如何解释须在规范层定口径（`v2/spec.md` §10 判定规则 2） | 待定口径：**(A)** 改实现（见 §2），或 **(B)** 改文档口径承认「仅计数 + 丢弃/静默」为已接受语义。**(B) 与 v22.0 E7 逐字冲突，须同时改文档口径** |
| 5 | **ST2→阶段 2 门禁映射** | ST2 原文退出条件（`docs/deepseek_txt_20261211_dccfef.txt` L205–206）：6 统一体、15 语义、10 场景、删除检验、引擎零改动、元统一体 diff=0。**新增实测（`st2-names.txt`，逐文件计数）**：`tick_source` 全 docs **1 次**（`dccfef` L158，即 ST2 表本身）；`signal_pool` **1 次**、`delay_feedback` **1 次**（同表）；`dashboard_view` **2 次**（`dccfef` L158 + `339f28` L180 的 v15.0 能力清单）；`materializer` **3 次 / 2 文件**（`dccfef` L160 + `4126f2` L142/L385，后者写作 `viz.materializer`）；`factor_calc` **8 次 / 3 文件**（`5000de` 5、`c3c7a3` 2、`dccfef` 1）。配置体现状（14 个 id）：`signal_pool`/`delay_feedback`/`materializer`/`dashboard_view` **精确同名存在**，`tick_source`/`factor_calc` **不存在**，以 `src.bars`/`src.signal`、`calc.ma20`/`factor.perf` 等价映射。**`v2/spec.md` L276（VERDICT-21 §2 更正）**：该行是**否定句**、且属**阶段 0 的边界声明**——「不造业务统一体（阶段 1）、不做协议全空间穷举表（阶段 2）…」，它只把「协议全空间穷举表」归给阶段 2，**并未给出阶段 2 的退出条件**。原方案写成「`spec.md` 说阶段 2 = 协议全空间穷举表」属**语义反转 + 越界引用**；`spec.md` 不能作为 ST2 映射的依据 | 映射不定 → §2.2 的「6 统一体字面未通过」是否算通过无定论，阶段 2 门禁定义不清 | 待定口径：是否以 ST2 的 6 体/15 语义/10 场景作为阶段 2 验收条件；是否接受等价物映射（4/6 精确同名，2/6 为等价物）。**注**：ST2 的 6 个名字在全 `docs/` 里几乎只出现在 ST2 表内（`factor_calc`、`materializer`、`dashboard_view` 除外），说明「6 个具体 id」不是跨文档通用术语，而是 ST2 的一次性举例 |
| 6 | **T2-8 是否必需** | ST2 T2-8「行为等价比对｜手写 vs 生成比对｜字节一致」（`dccfef.txt` L202）。**新增实测（`t28-doc-conflict.txt`）**：仓库内**无任何手写对照实现/比对器**（`git grep 手写|hand_written` 在 v2 排除 evidence/docs 命中 22 处，全为注释/文档/测试名，无手写对照体）；且**与多条逐字原文冲突**：`dccfef.txt` L50「A5 唯一手写统一体是元统一体（生成器）；其他统一体由它生成。」、`3723b4.txt` L104「P7 逃生口默认关闭：手写 L3/L4 默认禁止；开启需 advanced 标记 + 审批。」、`b4af19.txt` L304「R2 手写 BodyDefinition 是逃生口，默认关闭；开启需显式标记 advanced: true」、L306「R3 手写产物代码（L4）严格禁止」、`549a15.txt` L790「E3 元统一体是唯一手写统一体」 | 不定口径 → T2-8 永久「未验证」；若按字面必需，则需**同时**（a）开逃生口（advanced + 审批）写一份手写对照体、（b）新增比对器——两者都与 A5/E3/P7/R2/R3 冲突，须先定口径 | 待定口径：T2-8 是否必需；若必需，是否按 R2 走逃生口（advanced + 审批）新增手写对照实现，或把 T2-8 解释为「手写**元统一体**生成的产物 vs 生成器再生成产物」的比对（后者不需要手写 L3 体） |
| 7 | **U15 实现授权** | `DECISION-U15-gate-operator-layer.md` 为**提案，未实现**；`v2/tests/test_gate_operator_layer.py` **不存在**；`pipeline.py`/`cli.py` mtime 均早于本会话（`verify-release-plan.txt`：`2026-12-14 13:08` / `2026-12-15 00:45`，本轮未触碰）。**（VERDICT-21 §5 补正）**：二者在 `git` 里是**已暂存改动 `M`**，`git diff --numstat HEAD` = `147 21 v2/cli.py`、`6 2 v2/pipeline.py` —— 「本轮未动」只对**本轮**成立，不代表工作区干净；U15 的 `+~25`/`+~12` 会**叠加**在这 `+147`/`+6` 之上。现状：`operators.py` 整文件不可导入时 `cli.py check` 仍返回 `ok:true` | 未实现 → `check ok` 不能证明算子层有效，算子层损坏可静默通过门禁 | 签署 `DECISION-U15-gate-operator-layer.md`（拟改 `v2/pipeline.py`、`v2/cli.py`，新增 `v2/tests/test_gate_operator_layer.py`）。**2026-12-18 实测：代码已实现**（`v2/cli.py` `_operator_layer_check` L63–110、L109 接入 `check`；`test_gate_operator_layer.py` 4 passed；`cli.py check` → `operator_layer {ok: true, checked: 14}`）；审批单仍 `pending`（治理欠账） |
| 8 | **治理工具本身修不了「七组外文件」**（VERDICT-21 §3，lead 已独立复现） | `v2/tools/lock.py` 的 `scan()`（L83–87）只扫 `SEALED` 七组、共 **23 个文件**；`verify()` L291–303 用 `disk_hash()`（L273–274）**只从 `scan()` 结果里取哈希**。→ 七组外的文件 `disk_hash()` 恒为 `None` → 命中 L300 分支，判为「**已被批准过的文件不在磁盘上（被删除）**」，**哪怕文件完好、哈希完全匹配**。最小复现（`r26-lock-diskhash.txt` §2）：单张 `changed_files=['v2/cli.py']`、`sha256_after` 填 `cli.py` 真实磁盘哈希 `c521657a…`、两名互异非作者审批人、diff/pending/锁差量全部放行 → `verify()` **exit=1**，理由即「cli.py: 已被批准过的文件不在磁盘上（被删除）」。对照组换 `core/protocol.py` → **exit=0** | **B/C 的 `changed_files` 里有 9 处落在七组外**（B 3 个 + C 6 个，去重后 9 项）。**后果 1**：人类补齐审批人 + 重封锁后，`verify()` **仍 `exit=1`** → §5 第 3 步「审批 → 重封锁 → 锁转绿」**当前不可达**，§5 门禁里定义的「阶段 2 锁状态绿（`verify()` exit 0，而非 2）」不可达。**后果 2**：只批 B 无效（7 条红）、只批 C 无效（6 条）、B+C 无效（9 条）——见 `r26-bc-reachability.txt` §2。**后果 3**：`check_lock_delta` 走 HEAD 锁基线（`V2_BASELINE_LOCK` 未设时 fail-closed），与本条无关，不掩盖本缺陷 | 裁决 + 授权其一：(a) **修 `lock.py` 的 `disk_hash()`**，使其覆盖 `changed_files` 里的七组外文件（改治理工具本身**须另立单**；`tools/` 不在七组结界内，不触发冻结锁）；(b) 把 B/C 的 `changed_files` **裁到七组内**，另立单覆盖 `cli.py`/`spawn.py`/`body.yaml`/4 份测试/`GATE-STATUS.md`；(c) 明确接受「锁永不为 0，长期停 `exit 2`」。**lead 不改 `lock.py`**（无授权、且它是门禁本身） |
| 9 | **S9 路径 A2 的 5 个裁决点**（沙箱补丁已成，`s9-a2-sandbox-REPORT.md` §6；lead 未替选） | **A-1** I14 `Q_s` 是否含 `pending_block`（现 `pending_capacity=capacity`，在途最多 2·cap，`pendingCapacity` 显式声明 **0/18**）；**A-2** 订阅项 `backpressure?` 归属（`379502` L39 与 L139 文档内张力，现取「流契约权威+订阅项只能复述，冲突即拒绝」，28/28 一致、校验零触发）；**A-3** **block 溢出即拒绝投递是否符合 E7**（「有界优先于不丢件」—— block 下 pending 满也会丢件，这是补丁核心取舍）；**A-4** 是否接受 engine **332→428**（+96）；**A-5** 是否批准重写 `test_dashboard_view.py` L825 与 L864 两处断言（L864 由 s9-a2 新发现、lead 独立复测：`block.dropped` 从 0 变 2） | 5 条全部未定 → S9 维持未通过；补丁未进工作区（改 `v2/engine/` 须按治理流程走） | 逐条定口径（详见 §9.6） |
| 10 | **`seal` 只接受一张审批单**（VERDICT-22 §四，lead 已独立复现） | `v2/tools/lock.py` `seal(decision_id: str | None)` L395、`main` L439–445 只解一个 `--decision`（无 `decision_ids`）；`verify_staged.py` 的 `V2_SEAL_APPROVAL` 同样单值。8 个 MISMATCH：B 覆盖 6（缺 `meta/assemble.py`、`seal/formation.py`）、C 覆盖 6（缺 `engine/timer.py`、`terminal/server.py`）、A 覆盖 0 | 即使人类补齐审批人并批准 B/C，也**无法用一张单完成重封锁**（`seal --decision B` → 「拒绝上锁：审批单未授权以下文件: meta/assemble.py, seal/formation.py」；`--decision C` → 同上列出 `engine/timer.py, terminal/server.py`；`--decision A` → 8 个全列）→ 「重封锁」在流程上无可达路径 | 裁决：让 `seal` 支持多审批单 / 合并或扩写 B、C 的 `changed_files` / 新立单覆盖 8 个文件（证据：`r29-verdict22-facts.txt` §七） |
| 11 | **C 的 2 条描述串如何处置**（VERDICT-22 §十 新增） | C 的 `changed_files` 含 2 条非路径描述串：`'v2/config/bodies/*/body.yaml (14 份，各增 modules 块)'`、`'v2/tests/test_stage2_delay_feedback.py (meta_keys 增 modules)'`；`decision_files()` 只 `removeprefix("v2/")`，不剥 glob/注释 → 永远 `None` → 命中 L300「被删除」 | C 必红 6 条（4 七组外真实路径 + 2 描述串）；且 `check_decision_covers(C)` 实算 **6 条**（5 未声明 + 1 `tests/test_gate_switch_viz.py: 内容哈希与审批单不符`，根因该文件不在 `scan()`） | 待定口径：重写 C 的 `changed_files` 为真实路径 / 修 `lock.py` 剥注释与展开 glob（各需自身审批） |
| 12 | **画布红框 vs「14/14 绿卡」的语义统一**（VERDICT-22 §八.2 新增） | `r27-canvas.png` 14 张卡「六件事」行 14/14 绿，但同图 2 张卡带红框（`dashboard_view`、`signal_pool`；`#e74c3c`）。链：`cli.py` L208–214 规则 3（0 订阅者）→ `meta_body.py` L132/L164 只按六件事计绿 → `canvas.py` L154–160 仍按 `severity=="错误"` 画红框；实测 `dashboard.frames`/`pool.signals` 订阅者 0，另 13 流 ≥1 | 绿卡与红框并存会被读成矛盾；是否把「无订阅者」判为错误（R3 属 `ERROR_RULES`）或降级为告警，或「含异常即非绿」 | 待定语义口径（改规则严重度 / 改六件事计绿口径 / 保持现状并在报告写明二者并存） |


## 2. S9 修复的具体 diff 计划（路径 A：改实现）

**目标**：使「背压信号 → 上游」的传导链闭合，`block` 语义下不静默丢失，账目（`counters`/`stats`）与事实一致；满足 E7、F-STR-03、F-STR-06。

**设计约束（先于 diff，逐字来自文档，不可违背）**

- **背压归属原文（VERDICT-21 §3 更正了文件归属；lead 已逐行复核）**
  - `docs/deepseek_text_20261109_27e47a.txt` L625：「12.3.3 背压是流实现的事；引擎只传递信号。」——该文件**自述版本 `v1.4`**（文件头「版本：v1.4」），**不是 v12.0**；v12.0 是 `dccfef.txt`（`统一体系统 · 详细实施计划 v12.0`）。
  - `docs/deepseek_txt_20261209_549a15.txt` L208：「│ 背压传导 │ 流实现负责；引擎只传信号 │」——该文件自述 **v11.0**（`统一体量化系统 · 总体设计纲要 v11.0`）。
  - ⚠️ 原方案写作「v12.0 `27e47a.txt` L625 … v11.0 `8121c1.txt` L208 同义」**两处均错**：`27e47a` 是 v1.4 不是 v12.0；`8121c1.txt` L208 是标题「2.10 引擎唯一性与极简性（v0.3，v0.4/v0.7 修订）」，**该文件内 `流实现负责；引擎只传信号` 命中 0 次**（`8121c1.txt` 自述 v0.7）。已就地更正。
- v22.0 `deepseek_txt_20261212_379502.txt` L138–139：E7「下游队列满 → 向上游传导背压。背压期间上游可选择阻塞或丢弃（按流契约声明）。不可无视背压 → 流实现强制。」L144–145：「结构性保证：违反 E1–E8 的事件在运行时被流实现拒绝。不是『警告』，是『事件不投递』。」
- 推论（须在实现中体现）：**判定（阻塞/丢弃）属流实现 + 流契约，引擎只负责把信号透传给上游产出体，不在引擎里做策略判断**。因此修复方案有两条子路径，**按规范定口径后执行**：
  - **A1 同步阻塞**：流实现 `push` 在满时阻塞调用方直至有容量。当前引擎是单线程循环（`Engine.step` → `tick` → `deliver`），同线程阻塞会自锁（无人消费），**不可直接采用**，除非引入独立消费线程/异步，改动面大。
  - **A2 信号透传（建议）**：流实现满时返回 `block` 信号（不丢事件、不放行）；引擎把该信号随事件/产出体透传给上游产出体，由上游按契约选择「阻塞（暂停产出，事件留待重投）」或「丢弃（按 drop 计数）」。引擎不做判断，只传信号。此路径与现有 `publish()` 返回 `str` 的结构最接近，改动集中在 `bus.py` 的 `push` 语义与 `engine.py` 的 `deliver` 透传。

**涉及文件与改动（逐文件，按 A2 展开）**

| 文件 | 改动 | 行数估计 | 说明 |
|---|---|---|---|
| `v2/engine/bus.py` | `Stream.push()` 的 `block` 分支改为**保留事件**（`pending_block` 队列）而非静默返回；`push()` 返回值区分 `ok/block/drop`；`stats()` 增加 `pending_block`/`blocked` 计数；`Bus.subscribe()` 增加 `backpressure=None` 形参，订阅表记录条目级策略 | +~25，**若需改 `next_batch()` 按订阅分发或把 `pending_block` 纳入快照则再 +~30** | 使 `block` 不再是「既不入队也不计 dropped」的第三态。**⚠️ 见下「风险」第 6、7 条：只加形参不改分发，等于把死字段换成有参数的死字段** |
| `v2/engine/engine.py` | `deliver()` **接收并消费** `self.publish(...)` 返回值：非 `ok` 时按该流契约的 `backpressure` 策略处理（阻塞：该产出体本轮不增 `out`，事件留在 `pending_block` 待下轮重投；丢弃：计 `dropped` 且 `out` 不增）；`publish()` 注释由「只登记」改为实际传导；`self.trace` 的去留须先裁决（现状：3 处写、0 处读） | +~20 / −~8 | 传导链第二步闭合；`counters["out"]` 只在真实投递时自增 |
| `v2/runtime/spawn.py` | 装配处 `engine.bus.subscribe(instance.id, item["stream"], item.get("backpressure"))`，把订阅级策略传入 | +1 / −1 **（仅当订阅级策略最终保留；若裁决为流契约级则本行改为 0 行、并需改文档）** | 接好订阅级字段，消除死字段。**单靠这一行不构成 S9 修复** |
| `v2/config/streams/*.yaml` | **默认不动**；仅在口径确定后按需调整容量/策略（当前 18 份：15 block / 3 drop） | 0 | 契约已是数据，无需改 |
| `v2/tests/test_backpressure_s9.py`（新增） | 三条：`block` 不静默丢失且有账；信号传导到上游（产出体可见/被暂停）；订阅级 `backpressure` 生效 | ~90 | 语义测试，非只测计数 |

**测试计划**

1. 基线：`python -m pytest v2/tests -q`（当前 443 passed）不得变红；`python tools/loc.py` 六项全 OK。
2. 新增 `test_backpressure_s9.py` 三条，各自含正向 + 注入式反例（`capacity=1`、`block` 与 `drop` 对照）。
3. 回归：`test_replay_is_byte_identical`、`test_s8_snapshot_plus_replay_is_byte_identical`、`test_ui_and_no_ui_event_sequences_are_byte_identical`（T2-7 同源不得被破坏）；`test_dashboard_view.py::test_subscribe_backpressure_is_not_wired_into_engine` **须改写**（它钉住的是「死字段」这一事实，接好后该断言不再成立）。
4. 带 command/cwd/env/start/end/exit_code 头保存全部原始输出到 `v2/evidence/stage2/`。

**风险**

- **触发冻结锁 + 新 DECISION**：改 `v2/engine/` 会再触发「引擎零改动」条件失效。当前 `engine/timer.py` 已被 DECISION-B 改动，引擎字面零改动**已不成立**；S9 修复需**另立 DECISION**（或并入 B 一并审批），并重封锁。
- **引擎行数为常数（不设死数）**：`loc.py` 对 `engine` 不设上限，但「引擎零改动」是 ST2 退出条件；`loc.py` 行数常数**不能**证明零改动，不能用来掩盖引擎改动。
- **背压语义改动可能破坏确定性**：`block` 引入重投会改变事件时序，须重跑重放字节一致与定时序列确定性测试；若破坏，需在设计上保证「同输入同序列」。
- **`test_subscribe_backpressure_is_not_wired_into_engine` 需改写**：改写测试本身须留痕，说明原断言钉住的事实已改变，不是「把红的改成绿的」。
- **不得只改计数不改语义**：只把 `block` 计入 `dropped` 而不做传导，仍是「无视背压」，不满足 E7。
- **（本轮新增，实测）订阅级背压与 `next_batch()` 的结构性冲突**：`v2/engine/bus.py` L88–94 的 `next_batch()` 把**每个流**的整个 buffer 一次性 drain 成扁平 `(stream, event)` 列表，**完全不看订阅表**（不按 subscriber 分发、不区分订阅级容量）。因此「按订阅级 `backpressure` 决定阻塞/丢弃」在当前分发结构下**无处落地**——同一条流若有 2 个订阅者、策略一 block 一 drop，`next_batch()` 无法表达。A2 若只加 `subscribe(backpressure=…)` 形参而不动 `next_batch()`，订阅级策略仍是死字段，等于**把死字段换成有参数的死字段**。A2 的最小正确形态必须二选一：(i) 把 `backpressure` 语义上收为**流契约级**（`config/streams/*.yaml` 已有该字段，18 份全部声明）并**删/忽略**订阅级字段（须改文档，因为 v22.0 L39 与 v1.7 L95 都把 `backpressure` 放在订阅项上）；(ii) 改 `next_batch()` 为按订阅分发。两者都超出 `subscribe()` +1/−1 的估计，行数估计须上调。
- **（本轮新增，实测）快照/恢复链未覆盖流状态**：`v2/engine/bus.py` L107–109 `snapshot_state()` 只快照 `streams` 名字列表与 `subscriptions`，**明确不快照队列**；L110–112 `restore_state()` 是 `return None` 的**空实现**。若 A2 引入 `pending_block` 队列，则该队列在「快照 → 恢复 → 续跑」后**必然丢失**，而 ST2 的 `T2-6 快照恢复续跑` 与 `test_s8_snapshot_plus_replay_is_byte_identical` 要求续跑字节一致。**A2 必须在方案里显式声明 `pending_block` 是否入快照**：入 → 改 `bus.py` 快照格式（且 `restore_state()` 须真实现，属新增功能而非修 bug）；不入 → 须证明「恢复点前后不变量」成立（即快照只在无 pending_block 时发生）。这一点原方案完全未提，是 A2 的**实质性设计缺口**。
- **（本轮新增，实测）`self.trace` 的处置需先说清现状**：`v2/engine/engine.py` L43 `self.trace: list[dict]`，全仓仅 L43 初始化、L87（`publish`）、L109（`switch_graph_version`）三处**写**，**无任何读取方**（`verify-verdict20.txt` 已测）。它当前是只增不减的内存写入列，本身已是一个无消费者的暗通道。A2 若用它承载背压信号，等于把一个死字段变成活字段；若不使，则应说明为何保留。二者都须在 diff 前定，不允许「顺手加上」。
- **（本轮新增）证据命令的 cwd 约定须写进测试计划**：`tools/loc.py` / `tools/lock.py` 的路径解析假定 cwd=`v2`，而 `pytest v2/tests` 与 `git diff` 假定 cwd=仓库根。方案 §2 测试计划第 1 条把两者写在一句里而未标 cwd，照抄会得到 `FileNotFoundError`。执行时每条命令须单列 `cwd=`，并写入证据头（本方案 §2 测试计划第 4 条已要求 command/cwd/env 头，此处补明 cwd 不是仓库根一条）。

**路径 B（改文档口径）**：不改 `v2/engine/`，修订文档口径，承认「背压 = 计数 + 满则丢弃/静默」为已接受语义。**风险**：与 `v22.0` E7 逐字冲突，须在《约束总表》与速查表同步更正，且会动摇约束体系的权威性。**lead 不主张 B。**

## 3. U15（算子层门禁）具体 diff 计划

**目标**：让 `cli.py check` 能拦住算子层损坏（当前 `operators.py` IndentationError 时 `check` 仍返回 `ok:true`）。

**文件清单（DECISION-U15 已定；2026-12-18 实测代码已实现，审批单仍 pending）**

| 文件 | 改动 | 行数估计 |
|---|---|---|
| `v2/pipeline.py` | 新增算子层校验：导入 `v2.resources.operators`，对配置里每个 `body.fn` 调 `factory(fn, params)`；结果并入 `check()` 的 `ok` | +~25 |
| `v2/cli.py` | `check` 输出增加 `operator_layer` 字段（a/b/c 结果 + 首个失败详情），`ok` 计算纳入该结果 | +~12 |
| `v2/tests/test_gate_operator_layer.py`（新增） | 断言 a（整文件可导入）、b（每个 `fn` 可被 `factory` 解析）、c（未注册名 fail-closed）各自正向 + 注入反例 | ~90 |

**三条断言（不可裁剪）**：a 挡整文件语法损坏；b 挡未注册名/算子被删；c 自检 `factory` 未被改成返回兜底对象使 b 永久变绿。**测试计划**与**风险**未写在 DECISION-U15 里——**已核对原文件：该单只有 §1–§7 共 70 行，§3 是「拟改动的文件」，§5 是「为什么要单独立 U15 而不是塞进 A/B」，全文没有「测试计划」章节、也没有「风险」章节**（原方案此处写「见 DECISION-U15 §3/§5」，是把 §3/§5 当成了测试计划与风险，属**章节误引**，已就地更正）。本节就地补上：

**测试计划（U15，lead 拟，未执行）**

| # | 用例 | 断言 |
|---|---|---|
| 1 | `test_operators_module_imports` | `importlib.import_module("v2.resources.operators")` 成功（a） |
| 2 | `test_every_configured_fn_resolves` | 遍历 14 份 `body.yaml` 的 `body.fn`，`factory(fn, params)` 全部不抛（b，正向） |
| 3 | `test_unregistered_fn_is_rejected` | 注入 `sdk.definitely.not.registered` → `factory` 抛 `KeyError`；且 `check()` 的 `ok` 为 `False`（b，反例） |
| 4 | `test_check_fails_when_operators_module_broken` | 用 `tmp_path` 造一份语法损坏的 operators 副本 + monkeypatch 模块加载路径 → `check()` `ok=False`（a，反例） |
| 5 | `test_factory_is_fail_closed` | 断言 `factory` 对未注册名**必须抛**，而非返回兜底对象（c，自检） |

**风险（U15，lead 拟）**

- **扩大「门禁本身无锁」的暴露面**：`pipeline.py`/`cli.py` 不在七组结界内（U14），加校验等于让门禁代码更长而仍无锁；须同步登记治理单。
- **改变 `check` 的通过门槛**：现 14 个 `fn` 全部可解析（`DECISION-U15` §4 已测），故不应使现有 `check` 由 ok 变不 ok；一旦变红须先确认是真问题而非误伤。
- **反例测试 4 依赖 monkeypatch 模块加载**：若实现用顶层 `import`，测试无法在不改源码的情况下注入损坏模块——**这本身会倒逼实现改成惰性导入**，须在 diff 里说明而不是让测试迁就实现。
- **c 断言可能被绕过**：`factory` 若在别处包一层 `try/except` 返回默认对象，c 仍绿。c 只能证明「直接调 `factory` 抛异常」，不能证明「调用链上无处兜底」——须在报告里限定 c 的效力边界，不得写成「算子层已结构性保证」。

## 4. DECISION-A/B/C 签署所需审批人与影响

| 决策 | 状态 | 所需审批人 | 影响（不批时） |
|---|---|---|---|
| DECISION-A（`core/protocol.py` 位序） | `pending`，`approvers: []` | **≥2 名非作者人类审批人** | 当前 `core/*` **MATCH**（因锁在 `c0d6374` 与改动一并入库）；不批则治理欠账未清。**三条路**：追认 / 按 `rollback` 回退重封 / **长期停 `exit 2`（= 锁一致但有待审批，不是绿）**。**A 本身不引入 #8 的缺陷**：其 `changed_files` 全在七组内且哈希 == 磁盘（`r26-bc-reachability.txt` §3：七组外=0、组内哈希不符=0）。⚠️ 注意 `r26-bc-reachability.txt` §2 的「只批 A → exit 0」是在**探针内把 `pending` 置空、并屏蔽现存 8 个 MISMATCH** 的条件下得到的，它只证明「A 不触发七组外判删除」，**不证明「批了 A 锁就绿」** |
| DECISION-B（UI 强制可视化 + 6 条运行时异常可视化） | `pending`，`approvers: []` | **≥2 名非作者人类审批人** | 8 个 MISMATCH 文件持续（用锁校验 exit 1）；「引擎零改动」字面失效；turn-51 强制要求的 UI 可视化交付物无法正式闭环。**且只批 B 无效**：3 个 `changed_files` 在七组外 → 被判删除；4 个组内文件哈希已被 C 取代 → 被判「批准后又被改动」。**B 必须与 C 同批 + 先解决 #8** |
| DECISION-C（模块开关 M1–M11 + 同步可视化） | `pending`，`approvers: []` | **≥2 名非作者人类审批人** | 模块开关与同步可视化交付物无法正式闭环；`formation.py`/`assemble.py` 等冻结文件的用锁校验持续 exit 1（差异文件见 `v2/spec.md` §10 与 `v2/evidence/audit/README.md`「当前状态」）。**只签 C 也无效**：6 个 `changed_files` 在七组外 → 被判删除 |

**lead 声明**：以上三项的 `approvers` 均为空。lead **不自批、不伪造审批人、不声称 AI 已替代审批**。审批必须由真实的非作者人类完成并留痕。**上表 B/C 行的「无效」不是我推断的，是 `r26-bc-reachability.txt` §2 用真实单内容 + 内存内仅改 `status`/`approvers` 跑出来的 `verify()` 实测结果。**

## 5. 修复顺序与每步验证门禁（建议；**顺序为工作顺序，审批/验收是完成后的结论事件**）

> 旧口径「获批后执行，非本轮」「先裁决」已按 `v2/spec.md` L3–5 改写：下列步骤是**待完成动作**，不以待人类裁决为开工前置；每步的结果证据才是门禁判据。

**⚠️ 本版重要更正（VERDICT-21 §3）：原顺序第 3 步「审批 → 重封 → 用锁校验 exit 0」当前不可达。** 原因：B/C 的 `changed_files` 里有 9 处在七组 seal 之外，而 `lock.py` 的 `disk_hash()` 只从 `scan()`（23 个文件）取哈希 → 七组外文件一律被判「已被批准过的文件不在磁盘上（被删除）」→ `verify()` 恒 `exit=1`。**故第 0 步必须先于一切：**

0. **先解决 #8（治理工具缺陷 / 或裁剪 changed_files）** —— 否则后续「用锁校验 exit 0」的门禁永不可达，任何审批都只是把 `exit 1` 的原因从「哈希不符」换成「文件不存在」。
1. **先定 S9 方向**（#4）→ 若选 A：先立 DECISION，再改 `v2/engine/`（`bus.py`/`engine.py`/`spawn.py`），重跑全量 + 新增背压语义测试 + 重放/同源回归。**须先定 A2 的 `next_batch()` 与 `pending_block` 快照两个缺口**（见 §2 风险）。
2. **实现 U15**（**2026-12-18 实测：已实现** —— `v2/cli.py` `_operator_layer_check` + `test_gate_operator_layer.py` 4 passed；审批单仍 pending）→ 改 `pipeline.py`/`cli.py` + 新测试，重跑全量。
3. **签署 DECISION-A/B/C**（B 与 C 必须同批）→ 造锁（`lock.py seal`）→ 用锁校验 exit 0。**此步依赖第 0 步已完成。**
4. **定 ST2 映射（#5）与 T2-8（#6）的口径** → 按口径补齐实现或改规范。
5. **重跑 `archive.py` 六项**（loc/lock/check/verify/evidence）+ 生成新证据 → 重新提交审核。

**每步的通过门禁**：技术证据完整（原始输出 + 时间戳 + 命令 + cwd + exit code）**且**所需口径已定并留下结果证据**且**阶段 1 前置用锁校验 exit 0**且**阶段 2 用锁校验 exit 0**（`verify()` exit 0，而非 2）**且** S9 通过**且** T2-8 有结论，才报「阶段 2 已验收」。任何一步不满足，仍报「未验收 / 暂扣」。注意：exit 0 是**唯一**可宣布通过的状态；exit 1 是门禁事实，exit 2 是流程态（`v2/spec.md` §10）。

## 6. 本轮明确未做

- 未改任何生产文件、配置、锁、审批 JSON、`*.generated.txt`。
- 未改 `v2/engine/`、`v2/meta/`、`v2/seal/`、`v2/terminal/`、`v2/pipeline.py`、`v2/cli.py`、`v2/core/protocol.py`、`v2/tools/lock.py`。
- 未实现 U15；未实现 S9 修复；未提交、未合并、未重封锁。（**2026-12-18 注**：U15 代码此后已实现，见 §1 第 6 项与 §5 第 2 步；「重封锁」= 造锁 `lock.py seal`。）
- 未伪造任何审批人或审批状态。**探针里出现的 `__probe_h1__`/`__probe_h2__` 只存在于进程内存，未写入任何文件、未进入 `git`、不构成审批记录**（`r26-bc-reachability.txt` §0 已声明）。
- 未新增业务、未清理或改动既有工作区（仅新增本方案文件与证据）。

## 7. VERDICT-21 四项裁决的落账与本次改正

| VERDICT-21 裁决 | 结论 | 本版处置 |
|---|---|---|
| §1 DECISION-A 事实更正 | **成立** | §1 第 1 行改为「三条路（追认 / 回退 / 长期停 exit 2）」，并注明哈希相等不消解 `process_violation` |
| §2 7 项完整性与归属 | **部分成立** | 补 §1 第 5 行的逐文件计数；更正 `spec.md` L276 的**语义**（该行是否定句、属阶段 0「边界声明（本阶段不做什么）」）；行数自引 292 → 307（当时；r29 更正后为 **409**） |
| §3 S9 路径 A 引用与 A2 diff | **部分成立** | §2 设计约束更正两处文档归属（`27e47a`=**v1.4** 非 v12.0；`549a15` L208 才是「流实现负责；引擎只传信号」，`8121c1` L208 是标题且该句命中 **0** 次）；新增 `next_batch()`、`pending_block` 快照、`self.trace`、cwd 四条风险；新增 §1 第 8 项（`lock.py` `disk_hash()` 缺陷） |
| §4 U15 计划与「三文件本轮未动」 | **部分成立** | §3 更正章节误引（U15 无测试计划/风险章节）并就地补出；标出 `cli.py` `147 21`、`pipeline.py` `6 2` 已暂存、U15 行数叠加 |
| §5 归属（无自批、无伪造） | 维持 | §4 声明保持；探针占位名不入盘不入 git（`r26-text-only.txt` §2 已证生产路径本轮写入 0 个） |
| §6 证据时序 | 维持 | 本版所有结论均由 `r26-lock-diskhash.txt`（14:44:33–14:44:36）、`r26-bc-reachability.txt`（14:47:20–14:47:21）、**`r26-v2-selfcheck.txt`（14:52:15，逐条页签 24 项全 OK）**、`r26-text-only.txt`（14:53:27–14:53:30）、`st2-names.txt`、`t28-doc-conflict.txt` 支撑，均**先于本版最终文本**（更正，VERDICT-22 §三.4：本文件 mtime 实为 **2026-12-16 16:02:25**，旧称「14:54+」是过期读数） |

## 8. 本轮实测补记（三条，均为本版文本之后仍成立的新证据）

1. **全量基线复跑**：改完文本后 `python -m pytest v2/tests -q` = **443 passed in 101.88s，exit=0**（`r26-pytest-full.txt`，14:53:38–14:55:25）。证明本轮更正**未破坏任何既有测试**。
2. **行数预算未破**：`python tools/loc.py`（cwd=`v2`）6 项全 OK，exit=0（engine **332** / meta **657** / seed 157 / formation 286 / body_form 104 / stub 27）（`r26-text-only.txt` §6）。
3. **锁状态未变**：`python tools/lock.py`（cwd=`v2`）仍是 **8 个 MISMATCH，exit=1**（`r26-text-only.txt` §5）——与本轮开始前完全一致，证明本轮**没有制造新的锁不一致**，也没有掩盖旧的。

**结论不变：阶段 2 未验收 / 暂扣；阶段 1 前置锁：红。** 本版是**方案文本的事实更正**，不构成任何审批推进，也不改变 VERDICT-18 §三 / VERDICT-20 / VERDICT-21 的结论。

## 9. r27 轮实测补记（2026-12-16 15:12–15:40，全部带命令头与 exit code；更正，VERDICT-22 §三.5：旧标题写「–15:31」，其下引用到 15:36/15:39/15:40）

本轮**没有**改任何生产文件、锁、审批 JSON、`*.generated.txt`。全部输出落在 `v2/evidence/stage2/`。

### 9.1 T2-8「字节一致」——从「未验证」升到「实测有分辨力，但字面仍不成立」

证据：`r27-t28-bytes.txt`（15:19:38–15:19:39，exit=0）、`r27-t28-provenance.txt`（15:20:29，exit=0）、`T28-BYTES-FINDING.md`；探针 `v2/evidence/audit/t28-indep-encoder.py`、`t28-compare.py`、`t28-meta-provenance.py`。

| 项 | 实测 |
|---|---|
| `generate()` 重跑到 `%TEMP%` 与磁盘产物逐字节比 | **14/14 一致**，hash 相等 14/14，`verify_artifacts` 不匹配清单 `(空)` → **R12 第一次被真正执行过**（此前只读了已有产物的 `hash:` 行） |
| 用另一份编码器从同一份 `v2/config/` 重算 14 份字节 | **14/14 逐字节一致**（头 4 行 / 空行 / JSON / hash 行 / 总字节全项一致） |
| `hash:` 行自洽（声明 == 正文实际 sha256） | **14/14 自洽** |
| 换行符 | 14 份全部 CRLF=0 / LF=7（历史 CRLF 产物已被覆盖） |
| 比对器分辨力自检 | **6/6**：①改一字节 ②换键序 ③`null`→`"None"` ④LF→CRLF ⑤删字段 均判「不一致」，阴性对照判「一致」 |

**必须同时记下的三条限制（不许拿上表当 T2-8 通过）**：

1. **不独立**：写 `t28-indep-encoder.py` 之前作者已读过 `v2/pipeline.py` 全文与 `v2/meta/assemble.py` 全文 → 脚本里 12 处 `[见实现]` 标注就是照抄已知实现。证据文件头已写明「独立/盲写」不成立。**它的价值在分辨力自检，不在独立性。**
2. **ST2 T2-8 的字面三词**：「手写」= **不成立**（仓库无手写对照体，且补一份与 A5/E3/P7/R2/R3 四条逐字冲突）；「生成」= 有；「字节一致」= 有。→ **T2-8 仍记「未验证」**（对应 §1 第 6 项；待定的只是口径怎么定，见 `v2/evidence/stage2/T28-BYTES-FINDING.md`）。
3. 只证明「一致」，不证明「正确」，也不证明运行时行为等价。

### 9.2 「6 统一体全部由元统一体生成」——实测为**按字面不可满足**

`r27-t28-provenance.txt`（15:20:29，exit=0）三条硬事实：

- `MetaBody._generated()` 每项键集 = `['flat','id','version']`；`pipeline.artifact_source()` 需要 `['children','definition','source']` → **缺口 = 三个键全缺**，元统一体输出**不能直接喂给** `artifact_source()`。
- 写产物的唯一调用链是 `v2/cli.py` L81 → `v2/pipeline.py::generate()`；`v2/meta/*.py` 里 `write_text` / `artifact_source` / `generated.txt` **命中 0 次**。
- 产物第 4 行 `// generator: meta.self v1.0.0` 是 `v2/pipeline.py` **L53 的硬编码 f-string**（无占位符），`pipeline.py` **不读** `meta.self` 的版本号 → **署名不是运行时事实**。

→ 阶段 2 退出条件里的「6 统一体全部由元统一体生成」在**产物层面未通过**；能记「通过」的只有「头行声明存在」。这两件事**分开记**，不得合并。

### 9.3 32 形态表——重跑带命令头（替代两组缺命令头的历史证据）

`r27-forms32.txt`（15:22–15:23）：

- `python -m pytest v2/tests/test_stage2_fullspace.py -q` → **75 passed in 6.70s，exit=0**（15:23:12）
- 显式 node id 聚焦 4 条 + `test_ui_visualization.py` → **15 passed in 1.02s，exit=0**（15:23:52）
- 覆盖点：32 行逐字转录（`test_form_table_has_32_rows`）、位权复现 32/32（`test_bit_weights_reproduce_all_32_documented_rows`）、恰好两个非法形态（`test_exactly_two_illegal_forms`）、F00/F16 被拒（`test_illegal_forms_are_f16_and_f00`），以及**元验收**：按列标题顺序取位只能复现 **8/32**（证明该测试有鉴别力）。

### 9.4 S1–S15 / SC1–SC10 覆盖矩阵（按函数 docstring 归属，不按全文件）

`r27-semantic-matrix.txt`（15:30:56，exit=0），探针 `v2/evidence/audit/s27-semantic-matrix.py`：

- 测试函数总数 336（`test_*.py` 里 `def test_*`，`r27-semantic-matrix.txt` §头）。
- **S9 强=0 弱=0 → 全仓测试里 0 处声称覆盖 S9**（与「0 tests reference S9」一致，且这次是按函数归属统计的）。
- **S11 强=0（弱=13）、S12 强=0（弱=9）、S15 强=0（弱=28）**：只在模块 docstring 出现，没有单个测试函数在 docstring 里挂这个 id。**这不等于是没测**（S11 的断言在 `test_stage2_delete.py`，S12 在 `test_compile_elimination.py`，S15 在 `test_dashboard_view.py`），但**也不等于测了** —— 矩阵只能证明「有没有人声称」，不能证明「断言是否成立」。
- SC1–SC10 **全部 ≥1 强命中**（无 0 命中场景）。
- 其余语义强命中数：S1=2、S2=5、S3=2、S4=2、S5=1、S6=4、S7=7、S8=5、S10=3、S13=7、S14=4。

→ **S9 是 15 语义里唯一一个连「声称」都没有的**；这跟 §1 第 4 项、§2 的 S9 修复方案互相印证。**S9 未通过**这一点本轮没有变化。

### 9.5 活画布截图（人类强制可视化，真实像素）

服务：`python v2/cli.py run --port 8791`（后台 job `pwsh-cbcbf20ea09843e8`，本轮结束已 kill）。
脚本：`v2/evidence/audit/shot_stage2.py`、`shot_stage2_panels.py`。证据：`r27-canvas.txt`、`r27-canvas-panels.txt`。

| 证据 | 实测 |
|---|---|
| `r27-canvas.png` | 1600×950，**六件事行 14/14 绿**；**同图 2 张卡带红框**（`dashboard_view`、`signal_pool`，`#e74c3c`，红字「已输出 N 条，但无订阅者」；见 §10）；14 个体全部渲染（id / in-out 计数 / 流名 / state schema / fn / timer；**更正，VERDICT-22 §八.3：卡片不渲染形态号** —— `canvas.py`/`terminal.js` 中 `form_number`/`form_label`/`form_name` 命中 0，`canvas.py` 只有 L71 闸门浮层渲染形态号） |
| 活画布（非静态图） | HUD 两次采样**不同**（帧哈希 `09c2ce6a…` → `720362a4…`），`图元 308` |
| `r27-canvas-gate.png` | 点 `#btn-gate` → **闸门/开关覆盖层**渲染：逐体 `F28 闸门过 M1✓ M2✓ … M11✓`（14 行，模块开关 11 位全绿） |
| `r27-canvas-protocol.png` | 点 `#btn-protocol` → **协议表 DOM 面板** 742 字符：R1–R16 逐条 + 32 形态 F00–F31 全列出 |
| console | **pageerror = 0** |

**实测发现（须记，别当已知）**：闸门/开关面板是**画布上的图元覆盖层**（`terminal.js` L23 `showGate`、L61 按 `gate.` 前缀过滤），**不是 DOM `#panel-body`** —— 所以 `#panel-body` 文本里 `M1`/`M11`/`开关` 全部 `False`；DOM 面板里只有协议表。第一次探针去点 `#btn-close` 时因该元素不可见而 **TimeoutError（exit=1）**，改为再点一次 `#btn-gate` 关覆盖层后 exit=0。

### 9.6 S9 A2 补丁在沙箱内已成形（**未入工作区**）

`s9-a2` 子代理在 `%TEMP%\s9-a2-sandbox\` 工作（工作区只读）。**最终产物**：`out\s9-a2.patch`（**44610 字节，15:53:58**，sha256 `66b9415b…`）、`out\REPORT.md`（**523 行，15:58:29**）；已复制到 `v2/evidence/stage2/s9-a2-sandbox.patch` / `s9-a2-sandbox-REPORT.md`。补丁 4 文件：`engine/bus.py`（+158 行）、`engine/engine.py`（27 行改）、`runtime/spawn.py`（3 行改）、**新增** `tests/test_backpressure_s9.py`（518 行，13 条用例）。**lead 在仓库根实测 `git -c core.autocrlf=false apply --check -p1` → exit 0**（可应用；必须 `core.autocrlf=false`，仓库 `.gitattributes` 把 `v2/**` 钉成 `-text`）。

**lead 独立核对共查出 5 条缺陷（4 条硬缺陷 + 1 条钉住测试第二处失效），s9-a2 已全部修掉并各配回归测试**（证据 `r27f-s9-sandbox-lead.txt`，lead 亲自跑）：

| # | 缺陷（lead 实测） | 修前 | 修后 |
|---|---|---|---|
| 1 | 快照链未接通：`Engine.snapshot()/restore()` 从不调 `bus.snapshot_state()/restore_state()` | 7 号用例只测 Bus 自洽，不是「引擎快照→恢复→续跑」 | 第二版已接：`BUS_SNAPSHOT_ID="$bus"`，`snapshot()` 多 put 一条、`restore()` 里 `if "$bus" in self.snapshots.ids(): bus.restore_state(...)` |
| 2 | 补丁路径 `a/a/v2/... b/b/v2/...` | `git apply` 失败 | 改为 `a/v2/... b/v2/...`，`apply --check` exit 0 |
| 3 | 记账恒等式 drain 后破账 | cap=4 推 5：push 后 `sent=4 blocked=1` 和=5 ✓；`next_batch()` 后 `sent=5 blocked=1` 和=**6** ≠ 5 ✗ | 恒等式改用 `pending`：`sent+pending+dropped==pushed`，前后都=5；新增 `pushed/promoted/overflow`，`blocked` 降为过程计数 |
| 4 | `pending_block` 无界 → 违 I14 | cap=4 推 10000 → `pending=9996` | `pending_capacity` 缺省=`capacity`；溢出拒绝并记 `dropped/overflow`；实测 `pending=4 overflow=9992 dropped=9992`，恒等式仍=10000 |
| 5 | `restore_state()` 不恢复 `subscriptions` | 快照 `{'s':['bodyA']}` → 恢复后 `{}` | 恢复后 `{'s':['bodyA']}`，`subscribers('s')==['bodyA']`，恢复后能真投出 |
| 6 | 跨快照 E6「同一引用」不成立 | `is 原对象=False`，等值 `True` | 如实钉死（同轮 fan-out 仍 `is` 同对象；跨快照边界是等值新对象） |
| 7 | **第二处钉住测试失效**（s9-a2 新发现，lead 独立复测） | `test_dashboard_view.py:864` `assert b_block.stats()["s"]["dropped"] == 0`；cap=4 推 10 → block `dropped=2 overflow=2 pending=4` | **未改该测试任何一行**；被 L825 提前中止掩盖，L825 放行后必接着红 |

**沙箱全量（lead 亲自跑，`%TEMP%\s9-lead-full2.txt`，15:52:26–15:57:29）**：`5 failed, 451 passed in 303.02s`，exit=1。数字自洽：443 基线 + 13 新测试 = 456 collected；456 − 5 = 451。5 条失败 = 4 条沙箱无 `.git` 的治理测试（`test_ci_workflow_exists_and_runs_lock`、`test_hook_is_installed_and_chainable`、`test_v2_is_tracked_by_git`、`test_gitattributes_pins_v2_bytes`，基线既有、与补丁无关）+ 1 条**预期转红**的 `test_subscribe_backpressure_is_not_wired_into_engine`（L825 断言 `Bus.subscribe` 签名恰为 `["self","body_id","stream_name"]`，补丁加了第三个可选参数 → 机制确实变了，该断言就该红，**须按新机制重写，不许删**）。沙箱内新测试单跑 **13 passed in 0.20s exit=0**。

**沙箱 loc（cwd=沙箱/v2，exit 0）**：engine **332 → 428（+96；`bus.py` 87→173、`engine.py` 109→119）**；meta 657 / seed 157 / formation 286 / body_form 104 / stub 27 不变 → **「引擎零改动」字面差距从 4 行（timer）扩大到 +96 行**。

**生产配置下背压可达性 = 0（lead 独立复测，与 s9-a2 §8 一致）**：8 步×4 轮真实 `spawn()` → 18 条流 **0/18 曾触及背压**、`total dropped=0`、结束时 `queued=1`、最大 `sent=45`（`dashboard.frames`，容量 256）；28/28 订阅条目带 `backpressure` 且 28/28 与流契约一致（0 冲突、0 缺失）；**`pendingCapacity` 显式声明 0/18**（有界性只靠代码缺省值）。→ 机制正确但**在生产里永不被触发**，`block` 与 `drop` 的差异只在单测小容量场景可观测。

**S9 仍为「未通过」的四条理由**：(a) 补丁**未进工作区**（改 `v2/engine/` 须按治理流程走）；(b) 那条钉住死字段的测试按预期转红且**尚未重写**；(c) **设计取舍未定口径**（见下 5 条）；(d) 引擎零改动门禁 +96 行后彻底不可达。

**新增 5 个待定口径点（s9-a2 REPORT §6，lead 未替选）**：
- **A-1** I14 的 `Q_s` 是否包含 `pending_block`（现 `pending_capacity = capacity`，在途最多 2·cap；`pendingCapacity` 显式声明 0/18）。
- **A-2** 订阅项 `backpressure?` 归属（`379502` L39 与 L139 文档内张力；现取「流契约权威 + 订阅项只能复述，冲突即拒绝」；28/28 一致，校验零触发）。
- **A-3** **block 溢出即拒绝投递是否符合 E7**（「有界优先于不丢件」—— block 策略下 pending 满也会丢件；这是补丁核心取舍）。
- **A-4** 是否接受 engine 332→428。
- **A-5** 是否重写 `test_dashboard_view.py` 的 L825 与 L864 两处断言。

### 9.7 `lock.py` 的闸不是一道，是**三道独立闸 + pending 必须为空**（新增实测，修订 §1 第 8 项；**更正，VERDICT-22 §三.7**：旧标题写「四道」，`r27c-lock-gates.txt` 结论为「实际有三道独立闸」）

证据：`r27b-decision-files.txt`（15:35:27，exit=0，探针 `r27b-decision-files-classify.py`）、`r27c-lock-gates.txt`（15:36:00，exit=0，探针 `r27c-lock-gates.py`）。

**（1）`changed_files` 里还有「不是真实路径」的描述串 —— 比「七组外」更硬的缺陷**

| 单 | 真实路径+七组内 | 真实路径+七组外 | **不是真实路径** | 未声明哈希 |
|---|---|---|---|---|
| A | 1 | 0 | 0 | 0 |
| B | 6 | 3（`cli.py`、`runtime/spawn.py`、`config/bodies/term.display/body.yaml`） | 0 | 0 |
| C | 6 | 4（3 份测试 + `evidence/stage2/GATE-STATUS.md`） | **2** | **5** |

（数字取自 `r27b-decision-files.txt` 15:39:15 exit=0；与上一版手写的「C 类 2 + B 类 6 = 8」不同 —— 那是我把 C 的 B 类误算成 6，实测是 4。以本表为准。）

C 的 2 条非真实路径逐字是：

- `'v2/config/bodies/*/body.yaml (14 份，各增 modules 块)'` —— 带 glob + 中文注释
- `'v2/tests/test_stage2_delay_feedback.py (meta_keys 增 modules)'` —— 带中文注释

`lock.py` 的 `verify()` 用 `decision_files()`（只做 `removeprefix("v2/")`）取出路径后直接查 `disk_hash(rel)`，**不做 glob、不剥注释** → 这两条永远 `None` → 命中 L300「已被批准过的文件不在磁盘上（被删除）」。**即便有 2 名审批人，C 也必红 6 条（B 类 4 + C 类 2）。**

另：C 的 `sha256_after` 只声明了 **7** 个键，而 `changed_files` 有 12 条 → 5 条未声明哈希（含那 2 条描述串）；**（更正，VERDICT-22 §三.6，lead 已独立复算）`check_decision_covers(C)` 实算 6 条问题**：5 条「审批单未声明有效目标哈希（须为 64 位十六进制）」（3 个真实路径 `tests/test_module_switch.py`、`tests/test_compile_elimination.py`、`evidence/stage2/GATE-STATUS.md` + 那 2 条描述串）+ **1 条 `tests/test_gate_switch_viz.py: 内容哈希与审批单不符（批准后又被改动）`**（根因：该文件不在 `scan()` 中，`hash_of()` 返回 None，被误归类）。旧文本只记「3 个真实路径」。B 的 `sha256_after` 9 键 / 9 条，**无此问题**（`r29-verdict22-facts.txt` §六）。

**（2）第三道闸：`check_lock_delta` 需要外部基线 `V2_BASELINE_LOCK`，未设即 fail-closed**

`r27c-lock-gates.txt` 实测：

```
V2_BASELINE_LOCK = None
baseline_lock() → baseline is None = True
check_lock_delta([]) → 1 条：「锁差量检查无法进行：缺少可信基线…（fail-closed）」
```

四场景（把 `diff_against_lock` 短路成空 + 审批单当已批准 + `check_lock_delta` 注入）：

| 场景 | exit | 说明 |
|---|---|---|
| a 全批准 + 无 pending + 锁差量无问题 | **0** | 只有这一格是「绿」 |
| b 全批准 + 无 pending + 锁差量 fail-closed | **1** | 未设 `V2_BASELINE_LOCK` 就是这个状态 |
| c 全批准 + 有 pending | **2** | 流程状态，不是绿 |
| d 全批准 + 无 pending + 锁差量 1 条未批准 | **1** | |

→ 「审批 → 重封锁 → 锁绿」**不止一道闸**，实测是**三道独立闸**（另 `pending` 必须为空才 exit 0）：
(1) 8 个真实 MISMATCH（L256–260 早退 exit 1）；(2) approved 单里七组外/非真实路径 → L300「被删除」exit 1；(3) `check_lock_delta` 缺 `V2_BASELINE_LOCK` fail-closed exit 1；前三条全过还要 `pending` 为空才 exit 0。
**（更正，VERDICT-22 §三.7：旧文本写「四道」，与 `r27c-lock-gates.txt` 结论「三道」不一致，现对齐。）另见 §10.1 的第 4 条流程阻断：`seal --decision` 只接受一张审批单。**

**（3）批准组合实测：即使 A+B+C 全批且 pending 清空，仍是 exit 1 / 9 条**

证据 `r27e-approval-combos.txt`（15:40:27，exit=0，探针 `r27e-approval-combos.py`）。前提：内存里把 `diff_against_lock` 短路为空（8 个 MISMATCH 视为已清）、`check_lock_delta` 短路为空（外部基线视为已给），只剩「已批准文件 vs 磁盘」与「pending」两道；三张单的 `approvers` 均填两个人类名（作者 `lead`，非自批）。**未写任何文件、未改任何审批单。**

| 组合 | exit | 问题数 | 主要构成 |
|---|---|---|---|
| 0 全 pending | **2** | 3 | 全部是「待审批」 |
| 1 只批 A | **2** | 2 | 待审批 B、C |
| 2 只批 B | **1** | 7 | 3 条「被删除」（`cli.py`、`runtime/spawn.py`、`term.display/body.yaml`）+ **4 条「批准后又被改动」**（`meta/canvas.py`、`meta/meta_body.py`、`index.html`、`terminal.js`） |
| 3 只批 C | **1** | 6 | 6 条「被删除」（4 真实路径七组外 + 2 描述串） |
| 4 批 B+C | **1** | **9** | 「被删除」9 条 |
| 5 批 A+B+C，pending 清空 | **1** | **9** | 同上 —— **全批也到不了 0** |
| 6 批 A+B+C，pending 未清 | **1** | 9 | 「被删除」在前，pending 判定根本没走到 |

**两条必须记住的更正**：

- 上一版（以及 AUDIT-REPORT 旧文本里的暗示）说「只批 A 就能让锁变绿」—— **不成立**。只批 A 是 `exit 2`（锁一致但仍 B/C 待审批），`exit 2` 不是绿。
- 「B 有 4 条批准后又被改动」这句话**只在「只批 B」时有意义**：C 声明的哈希恰好覆盖了 B 那 4 个文件的磁盘内容（`r27b` 表：C 的 6 个组内文件全 MATCH，B 的 4 个全 MISMATCH）。所以 B 与 C **不是简单「同批」，是 C 的哈希覆盖了 B**；单批 B 必红 4 条，B+C 同批这 4 条消失但换来 9 条「被删除」。

→ 因此「审批 → 重封锁 → 锁绿」要真到 `exit 0`，实测**必须同时**满足四件：① 8 个 MISMATCH 被重封锁清掉；② approved 单的 `changed_files` 全部落在 `scan()` 的 23 个冻结文件内，且声明哈希 == 磁盘；③ 提供外部基线 `V2_BASELINE_LOCK`；④ pending 清空。**缺一件就不是 0。**

**（4）§1 第 8 项的表述据此再收紧**：原文说「使『锁转绿』这条路当前不可达」—— 成立，且现在**具体到 4 道闸 + 4 个必要条件**。其中第 ② 条的根因一半在 `lock.py` 的 `disk_hash()` 只看 23 个冻结文件、一半在 **审批单自己把描述串写进了 `changed_files`**（这一半不需要改 `lock.py`，只要改单子）。lead 不改单子（改审批单 = 改审批状态）。

### 9.8 本轮结论（不变）

**S9 仍为「未通过（技术缺口）」** —— 但本轮把缺口从「不知道该改什么」推进到「补丁已在沙箱成形、三条硬缺陷已被 lead 独立测出并由 s9-a2 修掉、剩一个设计取舍要人类拍板」。证据 `r27f-s9-sandbox-lead.txt`（lead 独立复测，含修前/修后对照）：

| 缺陷（lead 第一版实测） | 修前 | 修后（15:50:00 版） |
|---|---|---|
| 记账恒等式 drain 后破账 | cap=4 推 5 条：push 后和=5，`next_batch()` 后 `sent=5 blocked=1` → 和=**6** ≠ 5 | 恒等式改用 `pending`（非 `blocked`）；`sent+pending+dropped == pushed` 在 drain 前后都 = 5 |
| `pending_block` 无界 → 违 I14 `|Q_s| ≤ cap_s` | cap=4 推 10000 条 → `pending=9996` | `pending_capacity = capacity`；超限 → `overflow` 计数、`dropped += overflow`；实测 `pending=4, overflow=9992, dropped=9992`，恒等式仍 = 10000 |
| `restore_state()` 不恢复 `subscriptions` | 快照 `{'s':['bodyA']}` → 恢复后 `{}` | 恢复后 `{'s':['bodyA']}`，`subscribers('s') == ['bodyA']`，且恢复后 publish→next_batch 真能投出 |
| 跨快照 E6「同一引用」 | `is 原对象 = False`，等值 `True` | 同（**跨快照边界是等值新对象，不是同引用** —— 如实记，不含糊） |

**沙箱全量实测（lead 亲自跑，`%TEMP%\s9-lead-full2.txt`，15:52:26–15:57:29）**：`5 failed, 451 passed in 303.02s`，exit=1。数字自洽：443 基线 + 13 新测试 = 456 collected；456 − 5 = 451。5 条失败逐条可解释：

- `test_dashboard_view.py::test_subscribe_backpressure_is_not_wired_into_engine` —— **预期转红**。该测试 L825 断言 `Bus.subscribe` 签名恰为 `["self","body_id","stream_name"]`，补丁加了第三个可选参数 → 断言不再成立。**这是「钉住死字段事实」的测试，机制变了它就该红；须按新机制重写，不许删。**
- `test_governance.py` 4 条 —— 沙箱不是 git 仓（无 `.git`/`.gitattributes`/`.github`），`FileNotFoundError`，**与补丁逻辑无关**。

**沙箱 loc（cwd=沙箱/v2）**：engine **332 → 428（+96）**；meta 657 / seed 157 / formation 286 / body_form 104 / stub 27 不变。→ **「引擎零改动」字面差距从 4 行（timer）扩大到 +96 行**，该门禁更不可能按字面满足。

**S9 判定仍为「未通过」的四条理由**：(a) 补丁**未进工作区**（改 `v2/engine/` 须按治理流程走）；(b) 那条钉住死字段的测试按预期转红且**尚未重写**；(c) 设计取舍未定口径 —— E7 允许「阻塞或丢弃」，本补丁在 `pending` 满时选**丢弃**（overflow→dropped），即「有界优先于不丢件」：与 F-STR-02 有界一致，但与「block=不丢件」的直觉相反，**须在规范层定口径**；(d) 引擎零改动门禁 +96 行后彻底不可达。

**新增一项待定口径（§1 补第 9 项）**：**S9 修复的「有界 vs 不丢件」取舍** —— 补丁口径是 `pending_capacity = capacity`、满则 overflow 丢弃；另一种口径是让 pending 无界（则违 I14）或让 `push` 对上游阻塞（需改引擎语义、把背压真的回传给产出体）。**三种口径需在规范层定一种并留下结果证据；lead 不替选。**

- 阶段 2：**未验收 / 暂扣**。技术面本轮把 T2-8 的「字节一致」从「未验证」推进到「实测 14/14 + 分辨力 6/6」，同时**新增两条否定性实测**（「6 统一体全部由元统一体生成」按字面不可满足；产物第 4 行是硬编码字面量）；S9 的 A2 沙箱补丁**成形且 5 条缺陷已修**（`s9-a2-sandbox-REPORT.md` + `r27f-s9-sandbox-lead.txt`），但**未入工作区**、且新增 5 个待裁决点（§1 第 9 项）。
- 治理面（旧称「人类决策面」）：§1 的 8 项**一项未动**（DECISION-A/B/C 仍 `pending`、`approvers: []`；`lock.py` 未改；U15 **2026-12-18 实测代码已实现、审批单仍 pending**），另加第 9 项（S9 A2 的 5 个待定口径点）。
- 阶段 1 前置锁：**红**（8 个 MISMATCH，exit=1）。
- 下一步：`reviewer` VERDICT-22 已收（`VERDICT-22-stage2-final-supplement.md`）；`s9-a2` 已收尾（inactive）；lead 继续做**权限内**的补充证据，不等裁决、不替人类裁决、不自我批准。（2026-12-18 注：VERDICT-42 已给出当前总裁决——阶段 2 不通过/未验收/暂扣。）

---

## 10. r29 轮更正补记（2026-12-16 18:1x–18:33，VERDICT-22 落盘后）

**前提**：`v2/evidence/audit/VERDICT-22-stage2-final-supplement.md` 落盘 —— 审核方运行时 16:51 起失去 `F:` 读写，全文由 lead 逐字转抄（文件有转交说明；裁决原文未改一字）。其结论维持：**阶段 2 未验收 / 暂扣；阶段 1 前置锁：红；S9 未通过（技术缺口）**；32 形态表由「通过」下调为「部分通过 / 未验证」。证据：`v2/evidence/stage2/audit-20261216/r29-verdict22-facts.txt`（18:25:58，exit=0，只读）。

### 10.1 `seal --decision` 只接受一张审批单（第 4 条流程阻断，VERDICT-22 §四，lead 已复现）

- `v2/tools/lock.py` `seal(decision_id: str | None)` L395；`main()` L436–445 只解一个 `--decision`；`verify_staged.py` 的 `V2_SEAL_APPROVAL` 同为单值。
- 8 个 MISMATCH 的覆盖：B 覆盖 6（缺 `meta/assemble.py`、`seal/formation.py`）、C 覆盖 6（缺 `engine/timer.py`、`terminal/server.py`）、A 覆盖 0。
- → 即使补齐审批人并签署 B/C，也**无法用一张单完成重封（造锁）**。故「签署 → 重封 → 用锁校验 exit 0」的不可达原因共 **5 条**：三道独立闸 + pending 必须为空 + 单审批单封顶。
- 待完成动作（§1 第 10 项）：多审批单并集重封的口径需定并实现（治理工具改动另立单，见 `v2/evidence/revpack-20261216/proposals/T1-seal-multi-decision.md`）。

### 10.2 画布 2 个红框（`dashboard_view` / `signal_pool`）与「14/14 绿卡」

- 实测（`r29-verdict22-facts.txt` §四）：`subscribe` 条目 28 条、`produce` 条目 15 条；产出流中 **0 订阅者恰为 `dashboard.frames`（产出者 `dashboard_view`）与 `pool.signals`（产出者 `signal_pool`）**，另 13 条 ≥1。
- 链：`v2/meta/canvas.py` L154–160 画异常框（`severity=="错误"` → `#e74c3c`）；`v2/cli.py` L41–48 `ERROR_RULES` 含规则 3（`R3-流断开`），`_anomaly_of` 规则 3 在 `out > 0` 且无订阅者时给「错误」；`v2/meta/meta_body.py` L132/L164 六件事仍 14/14 绿。
- → `r27-canvas.png` 的正确读法：**六件事 14/14 绿 + 异常标牌 2 红框**；`canvas.py`/`terminal.js` 的 `form_number`/`form_label`/`form_name` 命中 0（卡片不渲染形态号，仅 `canvas.py` L71 闸门浮层渲染）。
- 待定口径（§1 第 12 项）：这两个红框是「真实断流告警」还是「设计允许」，需在规范层面定一种读法并留下结果证据（`v2/spec.md` §10 用语规则；不写作「需人类裁决」）。

### 10.3 其它新发现与更正

1. `check_decision_covers(C)` 实算 **6** 条（5 未声明 + 1 `tests/test_gate_switch_viz.py: 内容哈希与审批单不符`，根因：不在 `scan()` → `hash_of()` 得 None）→ §9.7 已改。
2. `v2/artifacts/factor_ma20.jsonl` mtime **15:28:35**（0 字节、git-ignored，截图轮探针/测试写入）→ 「未改任何产物」的措辞须限定为「未改任何 `artifacts/*.generated.txt`」。
3. 审核方被中断的三项读数已由 lead 代测：`lock.py` `verify()` 判定顺序（L271–320）；`s9-a2-sandbox-REPORT.md` = 523 行 / 27985 B、`s9-a2-sandbox.patch` = 866 行 / 44610 B；18 流容量表（4096×8、256×3、2048×2、1024×2、8192/64/16 各 1；`block` 15 / `drop` 3）。

### 10.4 本方案被指出的缺陷已改（逐条）

1. 顶部行数 `307` → **409**，并补 VERDICT-22 引用。
2. §6 行「本文件最后写入 14:54+」→ **16:02:25**（并注更正来源）。
3. §9 标题时间 `15:12–15:31` → **15:12–15:40**。
4. §9.7 C 的真实路径「3 个」→ **`check_decision_covers(C)` 6 条问题**。
5. 闸数「四道」→ **三道独立闸 + pending 必须为空**（§9.7 标题、小节号、结论段共三处）。
6. `r27-canvas.png` 行：删「形态号」、补 2 个红框、绿卡措辞改「六件事行 14/14 绿」。
7. §1 清单 `8 项` → **12 项**，新增第 10–12 项（单审批单 / C 的描述串 / 红框语义）。

### 10.5 未改事项（权限边界）

本轮**只改文本**（本方案 + `AUDIT-REPORT.md`），新增 `VERDICT-22` 落盘与 `r29-verdict22-facts.txt` 证据；**未改**实现、配置、锁、审批 JSON、`*.generated.txt`；未提交、未合并、未重封锁。**阶段 2：未验收 / 暂扣；阶段 1 前置锁：红。**

### 10.6 审核方复核结论（VERDICT-22 附1，已落盘）

`v2/evidence/audit/VERDICT-22-附1-r29复核.md`（5731 B，19:52:26，sha256 `1edde9b479c01527…`）。**已核**：转抄保真 26/26；**7/7** 缺陷消解；**5/5** 新发现入账；r29 代测三项可替代中断读数；`r27c` 更正条。**仍存 2 处非实质缺陷，本轮已改**：旧文把 `canvas.py` 拼错（report 3 处、plan 5 处，已全部改为 `canvas.py`）；`r27c` 标题 L2 加注「口径以文末更正条为准」。结论维持：**阶段 2 未验收 / 暂扣；阶段 1 前置锁状态不绿（原文用「前置锁红」，按 `v2/spec.md` §10 应写：用锁校验 exit 1 / 8 MISMATCH）；S9 未通过（技术缺口）；32 形态表部分通过 / 未验证。**（「前置锁红」是 VERDICT-22 附1 原文用语，2026-12-18 加注，不改裁决原件）

### 10.7 r29b 自查更正：L357 三项注入并非「未执行」

`AUDIT-REPORT.md` §2.2.1 原写「三项均未执行」「本轮仍未做」—— **不实**：三项注入已于 2026-12-15 由 stage2-dashboard 真做（`REPORT-dashboard_view.md` §5.2；`test_dashboard_view.py` L688/L703/L748，mtime 12-15 13:18:26），并经 `VERDICT-17 §一` 复测接受改判 **L357「成立（限定）」**（① 是改 `engine.bus.subscriptions` 构造、不是视图自身行为；③② 不作依据）；本审核轮（12-16）未重做，本轮复测 `-k injection` → **3 passed / 25 deselected**（exit 0）。已改：report 现 409 行并新增 §六.8。S9 判定与三项注入无关，**一切裁决不变**（S9 已定未通过（技术缺口）；阶段 2 未验收 / 暂扣；阶段 1 前置锁状态为用锁校验 exit 1 / 8 MISMATCH，原文写作「前置锁红」）。

**审核方复核（VERDICT-22 附2，`v2/evidence/audit/VERDICT-22-附2-r29b复核.md`，5412 B，20:35:53）**：a) 事实链成立（独立复跑 `-k injection` → 3 passed / 25 deselected）；b) 更正文本未夸大；c) 他处无同类不实语句；d) 裁决不改变。指出 2 处措辞不精（已改）：L117 未带 `capacity=0` 实测 `dropped=0` 机理未解释之注；§六.8「3 个测试 + 阴性对照」应为 2 个注入测试 + 1 个阴性对照、③ 无测试。另见既有遗留：`GATE-STATUS.md` L323「S9 成立」与 VERDICT-20/22 冲突（已登记为不准确表述，未改原文件）。
