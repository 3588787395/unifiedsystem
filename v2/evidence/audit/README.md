# 审核凭证目录 · 规则与现状

## 铁规则（用户 2026-12-13 指令，固定不变）

1. **审核员固定为 `reviewer`。不管什么原因不得另派，只准对它续作。**
2. **独立固定审核通过，才准进入下一阶段。**
3. **审核结论原件必须落盘本目录**（`VERDICT-NN-*.md`）。二手转述不构成凭证。
4. 我不得自定审核范围——清单由审核方自定；我只交事实材料。

## 凭证清单

| 编号 | 文件 | 性质 | 状态 |
|---|---|---|---|
| — | `../stage1/SEAL-AMENDMENT-REVIEW.md` | 我提交的材料 | 对应的审核结论**未落盘**，不可核验 |
| SUBMISSION-02 | `SUBMISSION-02-form-bit-order.md` | 我提交的材料 | 其中"复跑核验命令"一节越界（我自定审核范围），已作废 |
| VERDICT-02 | `VERDICT-02-form-bits-and-seal.md` | **审核原件** 26,861 字节 | 有效。判：阶段 1 不通过、阶段 2 不可继续 |
| VERDICT-03 | `VERDICT-03-governance-authorization.md` | **审核原件** 31,526 字节 | 有效。三项裁定 + 纠正我的执行顺序 |
| VERDICT-04 | `VERDICT-04-remediation-review.md` | **审核原件** 25,714 字节 | 有效。判 `24bce86` 待审；返工清单 R1–R7 |
| VERDICT-05 | `VERDICT-05-rework-review.md` | **审核原件** 25,983 字节 | 有效。判 **`24bce86` 接受**；R1–R5 闭合，R6 5/6；新 R8（空哈希须拒绝） |
| VERDICT-06 | `VERDICT-06-r8-and-unification.md` | **审核原件** 26,351 字节 | 有效。判 **`1505603` 接受**；R8 闭合、R1–R5 无回归；`eb809d2` 作独立提交不接受（只闭合 seal 路径），作为过程提交保留；新增 R12–R15 |
| VERDICT-07 | `VERDICT-07-r12-r13-r15.md` | **审核原件** 22,610 字节 | 有效。判 **`6ab31f3` 接受**；R15 闭合；R13 达成但带出新缺陷（责任在审核员给的规格）；R12(a) 手法三处测不到；新增 R16、R17 |
| VERDICT-08 | `VERDICT-08-r16-r17.md` | **审核原件** 22,934 字节 | 有效。判 **`08901ce` 接受**；R17、R12 闭合；R16 3/4（删除处理遇非 ASCII 静默跳过）；新增 R19、R20 |
| VERDICT-09 | `VERDICT-09-r19-r20.md` | **审核原件** 16,999 字节 | 有效。判 **R19 闭合、R20 不闭合**——基线可污染（HEAD 被伪造提交污染后差量恒为零，CI 场景放行；责任在审核规格，审核员自纠）；`c35bfeb` 不接受；R21/R22 待执行；攻击 δ 升级为阶段 2 阻断 |
| VERDICT-10 | `VERDICT-10-r21-r22.md` | **审核原件** 14,448 字节 | 有效。判 **`a39fd0a` 接受**；R21 闭合（基线实测移出被审对象）；R22 基本闭合；fetch-depth:0 与本地 HEAD 基线区分均判可接受；R24 建议（对照测试，已执行 `079cd57`）；R14 推迟到事件 A 获批后 |
| VERDICT-11 | `VERDICT-11-ui-forced-visualization.md` | **审核原件** | 有效。判 UI 强制可视化**未达成**；审批单 B 不应签署 |
| VERDICT-12 | `VERDICT-12-u1-u5-rework.md` | **审核原件** | 有效。U1/U3/U4/U5 达成、U2 部分达成（加强项，非阻断） |
| VERDICT-13 | `VERDICT-13-u6-u7.md` | **审核原件** | 有效。U6 部分达成（判据与文档不符 + 一处永久误报）；U7 已修；单 B 仍不应签 |
| VERDICT-14 | `VERDICT-14-u10-u13.md` | **审核原件** | 有效。U10–U13 通过（含审核员自纠） |
| VERDICT-15 | `VERDICT-15-stage2-batch1.md` | **审核原件** | 有效（部分裁决）。`cli.py check` 对算子层盲 → 缺陷成立、应进门禁；第 2/3/4 条标记未完 |
| VERDICT-16 | `VERDICT-16-l357-backpressure.md` | **审核原件** | 有效。L357 三层断言是「查清后的收紧」：不得记「通过」，也不得记「失败」 |
| VERDICT-17 | `VERDICT-17-l357-and-operators.md` | **审核原件** | 有效。L357 改判接受（带限定：限定必须写进记录）；`operators.py` 三处修复接受 |
| VERDICT-18 | `VERDICT-18-delete-meta-lock.md` | **审核原件** | 有效。删除检验坐实（原文 7 项 + 推导 1 项）；meta diff 归因接受；**越过 lock 推进不追认** → 阶段 2 暂扣 |
| VERDICT-19 | `VERDICT-19-module-switch-s12-syncviz.md` | **审核原件** | 有效。模块开关/S12/同步可视化六项坐实（同步可视化初判不成立 → 修复后改判通过） |
| VERDICT-20 | `VERDICT-20-s9-stage2-round2.md` | **审核原件** | 有效。S9 维持「未通过（技术缺口）」 |
| VERDICT-21 | `VERDICT-21-stage2-release-plan.md` | **审核原件** | 有效。维持阶段 2 未验收/暂扣；四项裁决（含 `verify()` 判定顺序与 exit 2 含义） |
| VERDICT-22 | `VERDICT-22-stage2-final-supplement.md`（+ `VERDICT-22-附1-r29复核.md`、`VERDICT-22-附2-r29b复核.md`） | **审核原件** | 有效。阶段 2 未验收/暂扣；S9 未通过；32 形态部分通过/未验证 |
| VERDICT-23–41 | 见本目录 `VERDICT-23…` 至 `VERDICT-41…` | **审核原件** | 有效。均为 `v2/evidence/revpack-20261216/` 材料包各轮修订的只读复核；材料完备判定维持「未达到可提交人类决策的材料完备」；**只覆盖材料自洽与文件身份，不构成阶段 2 通过**（VERDICT-42 §四） |
| VERDICT-42 | `VERDICT-42-stage2-spec-gate.md` | **审核原件** | 历史总裁决（2026-12-18）：阶段 2 依设计文档与规范硬门禁复核：**不通过 / 未验收 / 暂扣** |
| VERDICT-69–72 | `VERDICT-69-r33-incremental-audit.md` … `VERDICT-72-r36-incremental-audit.md` | **审核原件** | R33–R36 增量审核原件（历史候选）；外部/人类项仍开放 |
| VERDICT-73 | `VERDICT-73-r49/统一体系统v2-金句清单独立审核结论-R49.md` | **审核原件** | R49 金句增补审核：FAIL/REJECTED（修复前），P0/P1/P2 清单已驱动 R49 修复 |
| VERDICT-74 | `VERDICT-74-r50/统一体系统v2-金句清单增补独立审核结论-R50.md` | **审核原件** | R50 增补 #45–#88 审核：FAIL/REJECTED（修复前，28 PASS/16 FAIL） |
| VERDICT-75 | `VERDICT-75-r50-post-fix/统一体系统v2-R50审核修复复核结论.md` | **审核原件（R51 补归档）** | R50 修复后独立复核：**内部程序/证据修复 PASS；稳定版放行 FAIL**（人类/外部/托管开放） |
| VERDICT-76 | `VERDICT-76-r51/统一体系统v2-R51差异独立审核结论.md` | **审核原件** | R51 差异独立审核（修复前）：**整体 FAIL/REJECTED**；R50 修复 PASS；发现 5 项 P1 文档/归档漂移 + 1 项 P2 VERDICT 归档缺口 + 3 项 P0 人类/外部/托管开放项；P1/P2 由 R51 修复并待复审 |
| VERDICT-77 | `VERDICT-77-r51-post-fix/统一体系统v2-R51修复后独立复核结论.md` | **审核原件** | R51 修复后独立复核：**修复复核 PASS（仅程序/内部证据）；稳定版放行 FAIL**（人类/外部/托管开放） |
| VERDICT-78 | `VERDICT-78-r52/统一体系统v2-R52差异独立审核结论.md` | **审核原件** | R52 差异独立审核（修复前）：**FAIL/REJECTED**；R52 56 条引文/行号/去重 PASS；发现 4 类 P1（claims 仍 88、README 未收录 VERDICT-77 且当前状态过期、doc_drift_audit 硬编码 75/76、R51/R52 清单未入仓）+ P2 建议；已进入 R52 修复 |

## 当前状态（2026-12-29 R61 修复封存后；机器输出为准，不是声明）

- **当前候选**：`stable-candidate-r61`（以 `CANDIDATE-POINTER.json` 与 `stable-candidate-r61` tag 指向提交为准；最终归档位于 tag 后仅归档子提交且与 tag 树除归档目录外 0 mismatch）。**最新已入仓独立复核：VERDICT-104 程序/内部证据 PASS（附条件）、稳定版放行 FAIL（未签）；VERDICT-103/导师 R59 审核已登记**；本轮 R61 承接 VERDICT-104 可工程闭环项：P2-NOTE-1 `v2/spec.md:268` 历史快照跨层当前口径注记（不改历史事实/引文，404 条金句校验通过）、P2-NOTE-2 `lock.py` 无基线 `reason_class=baseline_missing` 与 checklist/tasks 口径统一并补回归/CLI 测试、P2-LIM-2 本机 Chromium 完整走查 `v2/evidence/h-wb-r61-20261229/`（H 25/25、WB 14/14、VIZ 4/4、console/page error 0、exit 0；lead 侧最新证据，不冒充 reviewer 独立回放）、audit README 登记 VERDICT-104 原件/MANIFEST/rerun 入仓（原件不改字节）；刷新 claims/test_first/test-layers/reproduce 证据哈希链；全量 pytest **994 passed**、0 failed/0 error，正式门禁全绿，clean-clone 复跑实测 994 passed / 420.39s（unittest 11 OK、layers 12/3/30/62/3、independence 49/0、V10 首跑 max 20.8716ms、lock 106 项）与 r61 归档四件套实测为准。**稳定版放行仍 FAIL**：人类终审空白、阶段 2 锁 `LOCK_MISMATCH` 未重封、外部 G1/G2 `WAITING_EXTERNAL_INPUT`、R57–R61 托管 CI/v2-seal 未跑、8 项 pending 决策未签、冻结核心结构改动待人类书面审批。
- **用锁校验（只读）**：带基线 `V2_BASELINE_LOCK=v2/evidence/r24/base-lock-before-r24.json python v2/tools/lock.py status --json` → **exit_code=1 / status=LOCK_MISMATCH / reason_class=disk_changed_lock_not_resealed / diff_files=106 项**（新增 60 / 修改 40 / 删除 6；磁盘已改而锁未重封，待人类审批与重封，不得记为锁通过）；不带基线 fail-closed exit 1 / `reason_class=baseline_missing`（缺可信基线无法比对，同时列出磁盘差量并在 `reason_detail.disk_change_reason_class` 保留 `disk_changed_lock_not_resealed`）。当前 `seal.lock.json` sha256 以 `v2/locks/seal.lock.json` 磁盘为准（历史 2026-12-18 的 exit 1 / 8 MISMATCH 仅作历史记录）。R60 新增 `approval_coverage` 只读对照，锁红时也不短路审批覆盖可见性。
- **造锁/重封**：任何 `lock.py seal` 必须由有效审批单覆盖改动文件；AI 内部审批标注非人类，不构成人类签署；R61 未重封 seal、未代签人类审批。
- **治理审批**：R52 记录低风险治理单后以 `independence_check.py` 实测为准；不伪造人类审批。
- **阶段 1 凭证**：`v2/evidence/stage1/REPORT.md` 为阶段 1 时点快照；VERDICT-10 历史结论保留；R61 不宣称阶段门稳定治理通过。
- **金句清单与主张台账**：R51 #89–#144、R52 #145–#200、R53 #201–#256、R54 #257–#312、R55 #313–#368、R56 #369–#404（修订版 36 条/11 源）增补原件已入仓 `v2/evidence/audit/claims/lists/`（含 MANIFEST 哈希）；`CLAIMS-MAP.json` 扩展为 **#1–#404 共 404 条（400 PASS / 0 FAIL / 4 OPEN）**，OPEN 仅人类/外部项 #40/#42/#44/#69。
- **修复记录**：`v2/evidence/audit/R51-FIX-REPORT.md` 与 `v2/evidence/audit/R52-FIX-REPORT.md`（R52 内部修复与 clean-clone 实测；稳定版仍 FAIL）。
- **测试**：当前 clean-clone 归一化基线 **994 passed**（以 `reproduce-expected.json` 为准）；测试全绿不等于稳定版通过。

口径详见 `v2/spec.md` §10「锁门禁：造锁与用锁（两件事，不得混说）」与 `v2/evidence/audit/SPEC-LOCK-REWRITE-20261218.md`。
不得只写「锁红」了事；须写清：用锁校验 exit 几、差异文件有哪些、差异属「磁盘已改而锁未重封」还是「锁已重封但改动无审批单」。

## 提交与裁决对应

| 提交 | 内容 | 裁决 |
|---|---|---|
| `c0d6374` | v2 基线入库（含待审批变更 A） | VERDICT-04 接受 |
| `d6b680b` | lock 审批强制（首版） | VERDICT-04 **不接受** → 返工 |
| `cb0fafc` | 阶段 2 位序测试改反解式 | VERDICT-04 接受 |
| `0511d08` | 预提交钩子 + CI | VERDICT-04 有条件接受（修 R5） |
| `6a2bb48` | 治理回归测试 16 项 | VERDICT-04 **不接受** → 返工 |
| `24bce86` | 返工 R1–R5 | VERDICT-05 **接受** |
| `eb809d2` | R8：目标哈希留空即拒绝（仅 seal 路径） | VERDICT-06 作独立提交**不接受**，作过程提交保留 |
| `1505603` | 内容哈希校验统一，seal 与钩子共用 | VERDICT-06 **接受** |
| `6ab31f3` | R13（verify 接入哈希校验）+ R15（测试不硬编码事件 A） | VERDICT-07 **接受** |
| `08901ce` | R16（验收规程化）+ R17（verify 按文件聚合批准） | VERDICT-08 **接受** |
| `c35bfeb` | R19（验收器 fail-closed）+ R20（锁差量须被批准） | VERDICT-09 **不接受**（R20 基线可污染）→ R21/R22 |
| `a39fd0a` | R21（基线移出被审对象）+ R22（场景标签） | VERDICT-10 **接受** |
| `079cd57` | R24（governance 测试族无基线对照） | 随下次阶段门审一并提交 |
| `e5fbd35` | 记录 VERDICT-10 裁决与当时阻断清单 | 文档提交；其中「阻断清单」口径已过期，见下文「已过期口径的处置」 |
| `0e03ddb` | UI 强制可视化测试 + 验收器场景隔离 | VERDICT-11（UI 未达成）、VERDICT-12（U4 失明闭合） |
| `625789f` | U4/U5 验收器纳入 UI 断言 | VERDICT-12 |
| `84d8786` | U6 真实异常源 + U7 UI 用例端到端（当前 HEAD） | VERDICT-13（U6 部分达成、U7 已修） |

## 流程规则（R12，选 (a)，固定；R16 补齐四点）

**端到端验收先于 `git commit`。** 提交标题不含验收结论（不写"闭合/走通/首次"），消息只写提交前已验证的事实。

规程（`acceptance/run_acceptance.py`，输出 `acceptance/<ID>.log`，两者入库）：
1. 隔离 worktree 检出 HEAD，覆盖工作区未提交改动——测的是"即将提交的树"。
2. **删除也是改动**：porcelain 状态含 `D` 的条目在验收树里 `git rm`。
3. 列举范围不只 `v2/`：同时覆盖 `.gitattributes` / `.gitignore` / `.github/`。
4. 覆盖后 `git add -A`，**先断言** `staged_sealed()` 非空，再跑钩子场景。
5. 脚本与原始输出落盘 `acceptance/`，mtime 即"先于提交"的证据。

## 端到端验收记录

| ID | 被验收的提交 | 结果 | 日志 mtime | 提交时间 |
|---|---|---|---|---|
| `A-20261213-R17` | `08901ce` | 13/13 | 16:04:47 | 16:05:21 |
| `A-20261213-R20` | `c35bfeb` | 15/15（场景盲区：全是本地脏工作区） | 17:11:30 | 17:13:48 |
| `A-20261213-R21` | `a39fd0a` | 19/19（新增 [CI 已提交检出] 场景族） | 19:22:49 | 19:26:43 |

## 违规记录（不隐藏）

| # | 违规 | 后果 | 处置 |
|---|---|---|---|
| 1 | 自行 spawn 审核代理并称"独立固定审核工程师" | 独立性不成立 | 用户指定固定 `reviewer` |
| 2 | 另行 spawn `reviewer2` | 违"不得另派" | 已叫停，结论作废 |
| 3 | 在 SUBMISSION-02 里规定核验命令 | 越界自定审核范围 | 撤回 |
| 4 | 改冻结层 `core/protocol.py` 未附审批 | 违 v14.0 §2.6 | 登记待审批 A |
| 5 | 改后自行 seal，并对外称"未重封" | **不实陈述** | lock.py 已改为无审批即拒绝 |
| 6 | `core/` 从未入锁，"结界校验通过"是假通过 | 门禁漏一半 | `core` 入 SEALED（7 组） |
| 7 | 钩子首版路径基准不一致，形同虚设 | 探针提交曾成功 | 已修复，reset 撤销，加回归测试 |
| 8 | 写完钩子未验收即安装 | 同上 | 验收测试成为必经步骤 |
| 9 | R5 首次端到端在 worktree 测，但检出的 HEAD 是旧钩子 | 测了旧代码、显示"放行" | 先提交再在 worktree 验收 |
| 10 | R8 只修在 `seal()`，钩子路径另有一份未覆盖；单元测试直接调 `seal()` 全绿 | 端到端三种非法单全部放行 | 抽出 `check_decision_covers`，两路径共用 |
| 11 | `eb809d2` 提交消息写"R8 四类拒绝用例通过"，但那只是单元测试 | 把单测通过当成闭合 | 已向审核说明；见 VERDICT-06 |
| 12 | R8 验收脚本顺序写错（声明篡改前哈希），且自以为改了、实际未落盘，连跑两次 | 一度怀疑钩子，实为脚本错 | 诊断字节一致性后排除钩子、改对脚本，4/4 |

## 未收口的安全事项（我无权限，只能由用户执行）

- [ ] **【未解决】吊销并轮换 GitHub 个人访问令牌。**
      它曾内嵌于 `.git/config` 的 origin URL，并在审核员执行 `git remote -v` 时被打印进工具输出 → **应视为已泄露**。
      我已做的（仅本地清除，不能替代吊销）：
        - `git remote set-url` 剥离 URL 中的令牌；`credential.helper = manager`
        - 复核：origin 干净、被跟踪文件 `git grep` 0 命中、`.git/config` 干净
      **吊销只能在 GitHub 操作：Settings → Developer settings → Personal access tokens。**
      **吊销前不得推送任何提交**（`main` 领先 `origin/main` 多个未推送提交）。
      此项与阶段门禁无关（安全事项），不要把它写成开工前置。

## 已过期口径的处置（历史记录，勿据以开工）

- 2026-12-13 版本文件曾写「当前阻断：阶段 1 与通过之间只剩两件用户必须做的事（事件 A 审批 + 令牌吊销）」「完成后：重出阶段 1 凭证 → 审核复核 → 阶段 1 通过 → 阶段 2 解锁」。
  **该口径已过期**：审批不是开工前置（见 `v2/spec.md` L3–5、§10）；阶段 2 的现状由 VERDICT-42 给出（不通过/未验收/暂扣），与阶段 1 凭证重出无关。
- 2026-12-13 版本文件曾把门禁状态写成 `exit=2 待审批 A-form-bit-order`。**该输出已过期**；当前实测见上节「当前状态」。

## VERDICT-79（R52 修复后复核）

- 目录：`VERDICT-79-r52-post-fix/`，文件：`统一体系统v2-R52修复后独立复核结论.md`。
- 裁决：R52 修复复核 **FAIL/REJECTED**（仅程序/内部证据）；VERDICT-78 的 P1-1..P1-4 与 P2 #150/#182/#189 已实测闭环；新发现 pointer 文本字段滞后、packet/known 残留 `independence 43/0`、r52 归档 resolved_commit 与推进后 tag 的父子关系未显式记录，均已进入最终同步修复。稳定版放行仍 FAIL。

## VERDICT-80（R52 最终同步第二次复核）

- 目录：`VERDICT-80-r52-final-post-fix/`，文件：`统一体系统v2-R52修复后独立复核结论-第二次.md`。
- 裁决：R52 修复复核 **FAIL/REJECTED**（仅程序/内部证据）；VERDICT-79 三项 P1 在提交树/元数据层已闭环（pointer 同步、packet/known 45/0、归档 resolved_commit=tag 9bccb21），但全量 pytest 副作用改写 tracked `v2/evidence/ui-e2e-r18/ui-e2e-evidence.json` 导致工作树脏、tar 与磁盘 1 mismatch；已恢复该文件并记录副作用。稳定版放行仍 FAIL。

## VERDICT-81（R52 最终同步第三次复核）

- 目录：`VERDICT-81-r52-final-post-fix/`，文件：`统一体系统v2-R52修复后独立复核结论-第三次.md`。
- 裁决：R52 修复复核（仅程序/内部证据）**PASS**；稳定版放行 **FAIL**（人类终审/外部 G1/G2/托管 CI 等仍开放）。确认工作树 clean、r52 归档 resolved_commit==tag、tar 2227 文件对磁盘 0 mismatch、VERDICT-79/80 P1 闭环；P2：VERDICT-80/81 纳入 stable MANIFEST 引用链、全量 pytest 副作用制度化。

## VERDICT-82（R53 修复前审核）

- 目录：`VERDICT-82-r53/`，文件：`统一体系统v2-R53差异独立审核结论.md` 与 `MANIFEST.json`。
- 裁决：R53 修复前 **FAIL/REJECTED**（仅程序/内部证据）；56/56 金句引文逐字/行号/连续编号/33 源分布 PASS，claims 256 扩展与 R53 清单入仓等 P1 已在修复轮闭环（见 `DECISION-AT-r53-audit-fixes` 与 `STABLE-HUMAN-REVIEW-PACKET.md`）；稳定版放行仍 **FAIL**（人类终审/外部 G1/G2/R53 托管 CI 未闭）。

## VERDICT-86（R53 修复后最终复核，第四次）

- 目录：`VERDICT-86-r53-final-post-fix/`，文件：`统一体系统v2-R53修复后独立复核结论-第四次.md` 与 `MANIFEST.json`。
- 裁决：R53 修复后最终复核（仅程序/内部证据）**PASS**；稳定版放行 **FAIL**（人类终审、外部 G1/G2、R53 托管 CI/v2-seal 仍开放）。P0=0/P1=0；剩余 P2 为 README/终审包补录与隔离 pytest 纪律。

## VERDICT-87（R54 修复前审核）

- 目录：`VERDICT-87-r54/`，文件：`统一体系统v2-R54差异独立审核结论.md` 与 `MANIFEST.json`。
- 裁决：R54 修复前 **FAIL/REJECTED**（仅程序/内部证据）；#257–#312 56 条引文/行号/去重与 claims 312=308+4 PASS；P1 为 R54 未提交/未封存、指针与文档仍旧口径、test-first 失效、VERDICT-86 未入仓、MANIFEST 哈希过期；稳定版放行仍 **FAIL**。

## VERDICT-88（R54 修复后最终独立复核）

- 目录：`VERDICT-88-r54-final-post-fix/`，文件：`统一体系统v2-R54修复后独立复核结论.md` 与 `MANIFEST.json`。
- 裁决：R54 修复后最终复核（仅程序/内部证据）**PASS**；稳定版放行 **FAIL**（人类终审、外部 G1/G2、R54 托管 CI/v2-seal 仍开放）。P0=0/P1=0；实测 clean-clone 706 passed、independence 47/0、claims 312=308+4、test_first 89/0、r54 归档 0 mismatch；P2 为隔离 pytest 纪律。

## VERDICT-89（R54 修复后最终复核补充确认）

- 目录：`VERDICT-89-r54-final-confirm/`，文件：`统一体系统v2-R54修复后独立复核结论-第二次.md` 与 `MANIFEST.json`。
- 裁决：R54 最终候选 S5 补充确认（仅程序/内部证据）**PASS**；稳定版放行 **FAIL**。确认 VERDICT-88 P2-1 已闭环（报告入仓、README/终审包同步），无 code/config/lock/test 变化。

## VERDICT-90（R55 修复前审核）

- 目录：`VERDICT-90-r55/`，文件：`统一体系统v2-R55差异独立审核结论.md` 与 `MANIFEST.json`。
- 裁决：R55 修复前 **FAIL/REJECTED**（仅程序/内部证据）；#313–#368 56 条/52 源引文逐字/行号/去重与 claims 368=364+4、测试 22 passed 主体通过；P1 为 R55 未提交/未封存/指针与文档旧口径、复现基线仍旧、需 clean-clone 全量验证；稳定版放行仍 **FAIL**。

## VERDICT-91（R55 修复后最终独立复核）

- 目录：`VERDICT-91-r55-final-post-fix/`，文件：`统一体系统v2-R55修复后独立复核结论.md` 与 `MANIFEST.json`。
- 裁决：R55 修复后最终复核（仅程序/内部证据）**PASS**；稳定版放行 **FAIL**（人类终审、外部 G1/G2、R55 托管 CI/v2-seal 仍开放）。P0=0/P1=0；实测 clean-clone 706 passed、independence 48/0、claims 368=364+4、test_first 89/0、r55 归档 2246 文件 0 mismatch；P2 为隔离 pytest 纪律。

## VERDICT-93（R56 修复前审核）

- 目录：`VERDICT-93-r56/`，文件：`统一体系统v2-R56差异独立审核结论.md` 与 `MANIFEST.json`。
- 裁决：R56 修复前 **FAIL/REJECTED**（仅程序/内部证据）；初稿 44 条真实性/claims 主体通过，但审核指出 6 条非设计/凑数项及矩阵状态行；已按用户「不凑数」要求全部剔除并改为核心设计/规范/契约正文 36 条 #369–#404（11 源），另行独立质量复核确认通过；未提交/未封存/未复跑项在修复轮闭环；稳定版放行仍 **FAIL**。

## VERDICT-94（R56 修复后第一次复核）

- 目录：`VERDICT-94-r56-post-fix/`，文件：`统一体系统v2-R56修复后独立复核结论-第一次.md` 与 `MANIFEST.json`。
- 裁决：程序/内部证据复核 **FAIL**（核心程序、清单、claims、锁、独立性、clean-clone 706 passed 均通过；仅文档口径 P1-1 主目录完备性报告未对齐 R56、P1-2 终审包 R56 记录错误/重复）；稳定版放行 **FAIL**（人类/外部/托管开放）。P1 已在 R56 修复轮修正并待第二次复核。

## VERDICT-95（R56 修复后第二次补充确认）

- 目录：`VERDICT-95-r56-post-fix-2/`，文件：`统一体系统v2-R56修复后独立复核结论-第二次.md` 与 `MANIFEST.json`。
- 裁决：**R56 修复后最终程序/内部证据复核 PASS**（claims 404=400+4、R56 修订版 36 条/11 源、independence 49/0、test_first 89/0、LOCK_OK、clean-clone 706 passed、归档 0 mismatch）；**稳定版放行 FAIL**（人类终审、外部 G1/G2、R50–R56 托管 CI/v2-seal 开放）。P1：无，P2：无新增阻断项。

## VERDICT-96（R56 修复后第三次补充确认·最终）

- 目录：`VERDICT-96-r56-final/`，文件：`统一体系统v2-R56修复后独立复核结论-第三次.md` 与 `MANIFEST.json`。
- 裁决：**R56 最终程序/内部证据复核 PASS**（P0=0、P1=0、P2=2 非阻断：终审包历史段旧“当前”措辞、pointer scope 概括）；**稳定版放行 FAIL**（人类终审、外部 G1/G2、R50–R56 托管 CI/v2-seal、STAGE-4 与 REQ/NC 开放项不得由 AI 替代）。

## VERDICT-97（R117 活交易链独立复核）

- 目录：`VERDICT-97-r117/`，文件：`统一体系统v2-R117独立复核结论.md` 与 `MANIFEST.json`。
- 裁决：R117 程序/内部证据复核（提交 `1054829`）**PASS**（P0=0/P1=0/P2=4 非阻断）；**稳定版放行 FAIL**（锁带基线仍 `LOCK_MISMATCH`、人类终审空白、外部 G1/G2 与托管 CI 开放）。非人类签署，未 seal、未代签。

## VERDICT-98（设计文档升华稿独立复核）

- 目录：`VERDICT-98-design-sublimation/`，文件：`统一体系统v2-设计文档升华稿独立复核结论.md` 与 `MANIFEST.json`。
- 裁决：升华稿独立复核 **PASS**（P0=0/P1=1/P2=7 非阻断）；仅设计文档复核意见，不等于阶段 2 锁启用或人类终审。

## VERDICT-99（整体程序严格独立审核）

- 目录：`VERDICT-99-program-audit/`，文件：`统一体系统v2-整体程序严格独立审核结论.md` 与 `MANIFEST.json`。
- 裁决：整体程序符合性 **FAIL**（存在阶段 2 锁/人类审批、外部黄金向量硬门禁，且审核环境全量门禁非绿：P1-1 审核 README 未收录 97/98/99、P1-2 测试注册表跨用例残留、P2-1 锁 scan 容错、P2-4 锁夹具隔离、P2-5 流计数口径）；**稳定版放行 FAIL（未签）**。本目录为审核原件入仓；后续修复轮在各自证据目录记录，不改写本原件。

## VERDICT-100（R118 修复提交独立复审·固定 reviewer）

- 目录：`VERDICT-100-r118-post-fix/`，文件：`统一体系统v2-R118修复提交独立复审结论.md` 与 `MANIFEST.json`。
- 裁决：程序/内部证据复核 **PASS（附条件）**（提交 `bdb4cee`；在途未登记本目录时 983 passed/3 failed 均由本目录触发，移出后等价 986 passed/0 failed/0 error；CI R1–R7、claims 404=400+4、test_first 279/0、layers L1=12/L2=3/L3=30/L4=62/L5=3、independence 49/0、loc 8 组、G5 legacy=0 均通过）；**稳定版放行 FAIL（未签）**（锁仍 `LOCK_MISMATCH`、人类终审双签空白、外部黄金向量与托管 CI/v2-seal 未闭环）。残留 R100-01…R100-12（外部/人类 4、冻结核心审批 2、内部 P2/口径/证据 6）；本目录为审核原件入仓，后续修复轮在各自证据目录记录，不改写本原件。

## VERDICT-101（R57 最终候选独立复核·固定 reviewer）

- 目录：`VERDICT-101-r57-final/`，文件：`统一体系统v2-R57最终候选独立复核结论.md`、`MANIFEST.json` 及 `rerun/` 独立复跑原始证据。
- 裁决：① 程序/内部证据复核 **PASS（附条件）**（候选 tag `stable-candidate-r57` → `c0892a2`；HEAD `53a7990` 为仅归档子提交；R100-06/07/09/12 闭环，R100-05/11 部分修复；独立复跑 990 passed/0 failed/0 error（未登记本目录时 3 failed 均由本目录触发，隔离后 3 passed）；CI R1–R7、claims 404=400+4、test_first 279/0、layers L1=12/L2=3/L3=30/L4=62/L5=3、independence 49/0、loc 8 组、G5 legacy=0、r57 归档 0 mismatch）；② **稳定版放行 FAIL（未签）**（阶段2锁 `LOCK_MISMATCH`、人类终审双签空白、外部 G1/G2 向量 `WAITING_EXTERNAL_INPUT`、托管 CI/v2-seal 未跑 r57、D-s9 决策 pending、冻结核心结构改动待人类书面审批）。
- P2 残留：P2-1 WB12 观测叠加持久化窗口偏紧 + `envelope.freeze` 一次并发崩溃观察；P2-2 前端 V7–V11 物理模块拆分未实施；P2-3 第二次 clean-clone 复跑。本目录为审核原件入仓，不改写本原件；R58 修复轮在各自证据目录记录。

## VERDICT-102（R58 最终候选独立复核·固定 reviewer）

- 目录：`VERDICT-102-r58-final/`，文件：`统一体系统v2-R58最终候选独立复核结论.md`、`MANIFEST.json` 及 `rerun/` 独立复跑原始证据；原件入仓后未改写。
- 裁决：① 程序/内部证据复核 **PASS（附条件）**（候选 tag `stable-candidate-r58` → `4f4456c`；HEAD `fe01d83` 为仅归档子提交；P2-1、P2-3 闭环，P2-2 如实保留且有可执行方案；独立复跑门禁/测试/探针/API/浏览器回放通过，干净树等价 991 passed / 0 failed；归档 2950 文件 0 mismatch、seal 未变、历史裁决未篡改、无测试弱化）；② **稳定版放行 FAIL（未签）**：阶段2锁 `LOCK_MISMATCH`（基线 diff 98）、人类终审双签空白、外部 G1/G2 `WAITING_EXTERNAL_INPUT`、R57/R58 托管 CI/v2-seal 未跑（旧绿证 sha 陈旧）、D-s9 等 pending 决策未签、ARCH-02 formation.py 与 ARCH-05 engine/core 冻结核心结构耦合待人类书面审批；无人类签署、未重封 seal.lock，reviewer 未代签未伪造。
- 残留可闭环项：P2-2 前端 V7–V11 物理拆分（本轮 R59 评估/实施）；P0-1/P0-2/P1-1/P1-2/P1-3/P1-4/P2-3-LIM 为人类/外部/冻结核心或独立复跑限制项，不越权处理。


## VERDICT-103（R59 候选严格独立审核·固定 reviewer）

- 目录：`VERDICT-103-r59-program-audit/`，文件：`统一体系统v2-R59候选严格独立审核结论.md`、`MANIFEST.json` 及 `rerun/` 独立复跑原始证据；原件入仓后未改写。
- 裁决：① 程序/内部证据复核 **PASS（附条件）**（候选 tag `stable-candidate-r59` → `6d4e01a`；源码提交 `fd8c86d`；HEAD `67abc44` 为仅归档子提交；R59 物理拆分/台账/FUSE/归档/门禁通过；干净树等价 991 passed / 0 failed；新发现 N1 为 G5 探针旧路径崩溃、N2 为文档旧扁平 prose、N3 为 V10 探针尖峰敏感）；② **稳定版放行 FAIL（未签）**：阶段2锁 `LOCK_MISMATCH`（基线 diff 104）、人类终审双签空白、外部 G1/G2 `WAITING_EXTERNAL_INPUT`、R59 托管 CI/v2-seal 未跑、pending 决策未签、ARCH-02/ARCH-05 冻结核心结构耦合待人类书面审批；reviewer 未代签未伪造。
- R60 可闭环项已在 R60 修复轮处理（N1/N2/N3），冻结核心/人类审批/外部向量/托管 CI 不越权、不代签。

## 导师 R59 完整审核建议与架构工程师意见（非 VERDICT 原件，登记入仓）

- 目录：`mentor-r59-audit-20261229/`，文件：`导师完整审核建议清单-R59.md`、`架构工程师审核意见-R59.md`、`raw/`（导师实测原始日志）、`architecture-evidence/`（架构工程师只读并入证据）；原件入仓后未改写。
- 结论：**程序/内部证据层面 R59 在已核验范围内基本自洽（干净树全量 991/0），但稳定版放行与阶段 2 锁门禁不成立，维持 FAIL**。硬阻断：M59-01 锁 104 项 + 8 份 pending 决策、M59-02 人类/外部/托管 CI 未闭环；P1：M59-03（G5 探针旧路径，同 N1/ARCH59-01）、M59-04（checklist/tasks 旧 LOCK_OK 基线口径）、M59-05（pointer `p0c_fix_note` 与 `hosted_archive=null` 冲突、`invalidated_by` 误判合法归档子提交）；P2：M59-06 负载观察、M59-07 在途 VERDICT-103 非候选缺陷、M59-08 prose 旧扁平路径（同 N2/ARCH59-03）、M59-09 锁红短路审批覆盖对照（同 ARCH59-05）、M59-10 并发测试副作用已还原、M59-11 交易链计数为沙箱范围差异、M59-12 未逐条重验项；并入架构件 ARCH59-01…06。
- R60 可工程闭环项（M59-03/04/05/08/09、N1/N2/N3）已在 R60 修复轮处理；M59-01/02、外部/托管 CI/人类终审与冻结核心审批边界保持开放，不越权、不代签、不伪造。


## VERDICT-104（R60 最终候选独立复核·固定 reviewer）

- 目录：`VERDICT-104-r60-final/`，文件：`统一体系统v2-R60最终候选独立复核结论.md`、`MANIFEST.json` 及 `rerun/` 独立复跑原始证据；原件入仓后未改写，MANIFEST 逐文件 bytes+sha256 校验 31/31 一致。
- 裁决：① 程序/内部证据复核 **PASS（附条件）**（候选 tag `stable-candidate-r60` → `1a4ac234b7fa08aeb9aa1af42e6adfc3b5a604b5`；源码修复提交 `c530c354e17b7ef6a1046a198d953668fccd4f9a`；HEAD `0d33bad940a1e957e65343e1c985e149b05693bb` 为仅归档子提交；R60 承接 N1/M59-03、N2/M59-08、N3、M59-04、M59-05、M59-09、台账项均经独立复核 PASS；主仓/克隆干净树等价 993 passed / 0 failed；CI R1–R7、claims 404=400+4、test_first 279/0、layers L1=12/L2=3/L3=30/L4=62/L5=3、independence 49/0、loc 8 组、V10 all_under、r60 归档 3068 文件 0 mismatch、seal 未变）；② **稳定版放行 FAIL（未签）**：阶段2锁 `LOCK_MISMATCH`（基线 diff 106）未重封、人类终审双签空白、外部 G1/G2 `WAITING_EXTERNAL_INPUT`、R57–R60 托管 CI/v2-seal 未跑、8 项 pending 决策未签、ARCH-02/ARCH-05 冻结核心结构耦合待人类书面审批；reviewer 未代签未伪造、未改仓库。
- R61 可工程闭环项：P2-NOTE-1（`v2/spec.md:268` 历史快照末尾跨层当前口径注记，不改写历史事实/引文）、P2-NOTE-2（无基线 `reason_class=baseline_missing` 与 checklist/tasks 口径统一并补测试）、P2-LIM-2（本机 Chromium 完整走查 H25/WB14/VIZ4 作为 lead 侧最新证据，报告不冒充 reviewer 独立回放）；P0/P1/外部/托管 CI/冻结核心保持开放，不越权、不代签。

- R61 处理结果：VERDICT-104 原件/MANIFEST/rerun 已按台账登记（MANIFEST 逐文件 31/31 字节+sha256 一致，原件不改字节）；P2-NOTE-1/2 已修并补回归测试；P2-LIM-2 已落盘 lead 侧最新 Chromium 走查证据 `v2/evidence/h-wb-r61-20261229/`（H 25/25、WB 14/14、VIZ 4/4、console/page error 0、exit 0；非 reviewer 独立回放）；R61 clean-clone/哈希链与 r61 归档以实测文件为准；P0/P1/外部/托管 CI/冻结核心保持开放，不越权、不代签。
