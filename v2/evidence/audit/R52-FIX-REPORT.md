# 统一体系统 v2 · R52 差异审核结论与修复报告

- 日期：2026-12-21（Asia/Shanghai）
- 角色：lead / MainAgent（AI 内部工程修复；非人类审批、非稳定版放行）
- 基线：R51 最终候选 `stable-candidate-r51` = `1ff82cbdd8c9fa64ae5de048ce8e700825000d13`，seal.lock sha256 `db5b76d5…`
- 审核原件：`v2/evidence/audit/VERDICT-78-r52/统一体系统v2-R52差异独立审核结论.md`（修复前 **FAIL/REJECTED**；R52 56 条金句引文/行号/去重 PASS，发现 4 类 P1 + 3 项 P2 + 3 项 P0 人类/外部/托管开放项）
- 最终候选：`stable-candidate-r52`（clean-clone 实测提交 `7f3981d`；最终同步提交仅更新归一化基线、MANIFEST/pointer/claims、修复报告与 `--ref` r52 只读归档，不改代码/配置/锁/测试）
- 金句增补：主目录 `统一体系统v2-设计金句名言决定观点完整清单-R52增补.md`，**#145–#200 共 56 条 / 13 份文件**，逐条原文按源文件连续行嵌入，与 #1–#144 零重复；已随 R51/R50/原清单共 4 份原件入仓 `v2/evidence/audit/claims/lists/` 并附 `MANIFEST.json`。

## 一、修复结论

- **R52 可机械修复项（P1/P2）：PASS（内部证据闭环）**。
- **R52 修复后独立复审（第一次 VERDICT-79）**：FAIL/REJECTED（仅程序/内部证据）。VERDICT-78 的 P1-1..P1-4 与 P2 #150/#182/#189 经其复测 PASS；另发现 3 项 P1 元数据不一致（pointer 文本字段滞后、packet/known 残留 independence 43/0、r52 归档 resolved_commit 与推进后 tag 的父子关系未显式记录），已在本最终同步中修复并待新复审（VERDICT-80），不冒充通过。
- **稳定版放行：FAIL（未改变）**：人类 ≥2 名互异非作者终审签署空白；外部 G1/G2 `WAITING_EXTERNAL_INPUT, ok:false`；R50/R51/R52 托管 CI/v2-seal 原始件未归档；R52 修复后独立复审 VERDICT-81 内部修复复核 PASS（稳定版仍 FAIL）；既有 P1-E 等残差保留。
- 禁止把本报告、AI 内部审批、测试全绿或封存写成人类终审/稳定版通过/阶段 4 通过。

## 二、VERDICT-78 P1/P2 逐项闭环

### P1-1 claims 台账从 88 扩展到 #1–#200（已关闭）

- `v2/evidence/audit/claims/CLAIMS-MAP.json` 现为 **200 条**（#1–#200）：196 PASS / 0 FAIL / 4 OPEN（仅人类/外部项 #40/#42/#44/#69）；新增 #89–#144（56 条）与 #145–#200（56 条），每条含可执行 command、原始证据路径与 sha256、清单来源；`expected_total=200`。
- `v2/tools/claims_audit.py` 支持 `expected_total`（当前 200），缺条目/越界均结构性拒绝；纯截图通过仍拒绝；`test_r50_audit_fixes.py` 断言同步 200/196 PASS/4 OPEN。

### P1-2 audit README 收录 VERDICT-77/78 并同步当前事实（已关闭）

- `v2/evidence/audit/README.md` 新增 VERDICT-77（R51 修复后内部 PASS/稳定版 FAIL）与 VERDICT-78（R52 修复前 FAIL/REJECTED）凭证行。
- 当前状态更新为当前候选 `stable-candidate-r52`、latest VERDICT-78 修复前 FAIL、clean-clone **706 passed**、claims **200 条 196 PASS/4 OPEN**；移除 695 旧计数作为当前口径；旧锁红灯仅保留历史说明。

### P1-3 doc_drift_audit 动态审计覆盖（已关闭）

- `v2/tools/doc_drift_audit.py` 改为动态扫描 `VERDICT-*` 目录（当前 75/76/77/78 且检查各自 MANIFEST 文件哈希），不再硬编码 75/76。
- `check_readme_text` 校验 README 收录最新 VERDICT、`**当前候选**` 与 `CANDIDATE-POINTER.json` 一致、当前测试计数与 `reproduce-expected.json` 一致，并拒绝 `695 passed` 旧口径与过期当前锁红灯；负向用例覆盖缺 VERDICT/候选过期/旧计数/篡改报告哈希。
- 新增 `v2/tests/test_r52_audit_fixes.py` 5 用例，`v2/tools/test_layers_report.py` L3 归入该测试（当前 L3=18）。

### P1-4 R51/R52 金句清单入仓与证据链（已关闭）

- 4 份清单原件入仓 `v2/evidence/audit/claims/lists/`（原清单 #1–#44、R50 #45–#88、R51 #89–#144、R52 #145–#200），`lists/MANIFEST.json` 记录各文件字节数/sha256/条目数/编号范围，#1–#200 连续且 200 条引文唯一。
- 同步修正证据元数据（不改原文真实性）：R51 因前轮 checklist/README/claims_audit 更新产生的行号偏移（#91–#95、#104–#105）与引文现状（#90、#141）按当前磁盘重新定位；R52 P2 引用校正（见下）。
- `MANIFEST.json`/pointer/claims 建立清单哈希引用（从 stable MANIFEST 移除 CLAIMS-MAP 以避免 pointer↔claims↔manifest 哈希环，清单 MANIFEST 仍在 stable MANIFEST 的 key_evidence 中）。

### P2 建议项处理

- **P2-1**：r52 归档最终改用 `progress_archive.py --round r52 --ref stable-candidate-r52` 生成（`resolved_commit` 可回溯，git archive 排除 `.pytest_cache`）；R51 历史 WORKTREE 归档保留不篡改。
- **P2-2**：R52 #150 改为核对全部已入仓 VERDICT 目录（含 75/76/77/78）；#182 删除当前仓库不存在的 `config/graph.py` 断言并标注历史路径；#189 明确 `SixSlotViewer`/`put/apply_delta/remove/upsert` 当前仓库 grep=0，不作为已实现断言，未实现可视化部分保留开放残差、不冒充通过。
- **P2-3**：清单生成基线/哈希已由 `lists/MANIFEST.json` 与 stable `MANIFEST.json` 固化，避免“清单在仓库外”证据链断裂。

## 三、审批、封存与验证实测

- `DECISION-AQ-r52-audit-fixes`：由 `mentor-agent:o_000bLRTX9Lw` 与 `independent-auditor:o_000bBfP5VeO` 两名互异非作者 AI 按当前磁盘哈希复核 approved（记录明确“非人类、AI 内部测试版审批、非稳定版放行”）；覆盖 11 个文件（claims_audit/doc_drift_audit/test_layers_report + test_r50/test_r52 + CLAIMS-MAP + 4 清单 + lists MANIFEST）。
- 随后为 VERDICT-79 回归防护新增 `DECISION-AS-r52-pointer-doc-guard`（doc_drift 校验 pointer 文本字段与 packet/known 当前口径 44/0，双 AI 审批通过）并再次重封：`v2/locks/seal.lock.json` sha256 = `c39aec8100db2d7e04f5876782b7d8405fc8fc64d84aa34447f220ee77469bd8`。
- `DECISION-AR-r52-evidence-sync`：低风险自动登记（approvers=[]），覆盖 tasks/claims/test-first-manifest 的 R52 证据同步；`independence_check` = **44 decisions / 0 issues**。
- clean-clone（临时目录克隆 tag `stable-candidate-r52` 当时指向 `7f3981d`，执行 hooks/install 后跑 `reproduce.sh`）：
  - `lock_rc=0`；unittest `Ran 11 tests` OK；layers `L1=12/L2=3/L3=18/L4=36/L5=3, unclassified=[]`
  - independence `44 decisions / 0 issues`；external `WAITING_EXTERNAL_INPUT, ok:false`（按预期）；V10 30 rounds `all_under_limit=true`
  - full pytest：**706 passed in 90.12s**，`pytest_rc=0`
  - 归一化基线：`reproduce-baseline-normalized.txt` **1720 字节**，sha256 `df0d1c435033604eade0a032489e75a91c41f6c2139dd234fb6cc5de5f4f7718`；`reproduce-expected.json` 已同步 706 / 44 / L3=18 / 1720 / df0d1c43…
- 定向测试计数口径：`test_r33_delivery_packets + test_r52_audit_fixes + test_r51_audit_fixes + test_r50_audit_fixes + test_layers_report` 五文件 = 24 passed；其中四文件（不含 test_r33）= 20 passed；两者均为实测，无冲突。
- r52 归档谱系：已按 VERDICT-79 要求用 `progress_archive.py --round r52 --ref stable-candidate-r52` 对最终候选 tag 重录归档，`SEAL-MANIFEST.resolved_commit` 机械等于 `git rev-parse stable-candidate-r52^{commit}`（此前 07077e1 旧归档已替换，仅作历史）；tar 不含 `.pytest_cache`、`seal_lock_unchanged=true`、`mutated_approvals_or_seal=false`；重录归档提交为 tag 的仅归档子提交，不移动 tag，tar 与 tag 源提交树逐文件 sha256 0 mismatch；避免归档记录自身提交哈希的 git 自引用。
- 实际过程中发现并修正的集成问题（最终均已实测通过）：packet 当前候选/STAGE-4 四件索引与 pointer `hosted_archive_note` 需同步至 r52；test-first manifest 对变更测试/实现/清单哈希重录（当前 `test_first_gate check` = **89/0**）；doc_drift `--main-dir` = ok；claims_audit = ok/200/196 PASS/0 FAIL/4 OPEN；带可信基线 `lock.py status --json` = `LOCK_OK / exit_code=0 / diff_files=[]`；定向回归 20+ passed。

## 四、仍未关闭（不得 AI 冒充）

1. **P0 人类终审**：`HUMAN-SIGN-OFF-TEMPLATE.md` 签名区空白、`MANIFEST.json` 保持 `DRAFT / signed=false`；等待 ≥2 名互异非作者人类亲签。
2. **P0 外部 G1/G2 / REQ-15**：`external-verification.json` 维持 `WAITING_EXTERNAL_INPUT, ok:false`；无外部真实黄金向量。
3. **P0 托管 CI / v2-seal**：r50/r51/r52 托管运行原始件未归档，需用户/平台侧真实触发后归档。
4. **R52 修复后独立复审**：待独立审核代理按最终候选复核并出具 VERDICT（届时归档）。
5. **既有残差**：P1-E `signal_pool` 子体内联、`dashboard.frames` 旁路观测、`test.requests` 外部注入入口、numeric-behavior-spec 草案、阶段4/REQ-01/11/13/15 稳定治理 fail。

**最终口径（VERDICT-81）：R52 修复复核（仅程序/内部证据）PASS；工作树 clean、r52 归档 resolved_commit==tag 且 tar 对磁盘 0 mismatch、claims 200(196 PASS/4 OPEN)、lock LOCK_OK、test_first 89/0、independence 45/0、全量 pytest 706 passed（主树副作用已恢复）；稳定版放行仍为 FAIL（人类终审/外部 G1/G2/托管 CI 未闭合）。**

- **全量 pytest 副作用与工作树恢复（VERDICT-80 P1/P2）**：全量 pytest 会改写 tracked 证据 `v2/evidence/ui-e2e-r18/ui-e2e-evidence.json`（随机端口/临时目录/时间戳/哈希）；VERDICT-80 复核期间因此出现脏树与归档磁盘 1 mismatch。已执行 `git checkout -- v2/evidence/ui-e2e-r18/ui-e2e-evidence.json` 恢复为候选提交内容，并在后续验证中避免于主工作树跑全量 pytest（如需全量在隔离克隆运行，或跑后恢复并复核 git status clean/归档 0 mismatch）。该副作用作为 P2 残差记录，不伪造测试结果。
