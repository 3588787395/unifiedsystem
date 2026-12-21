# 统一体系统 v2 · R51 差异审核结论与修复报告

- 日期：2026-12-21（Asia/Shanghai）
- 角色：lead / MainAgent（AI 内部工程修复；非人类审批、非稳定版放行）
- 基线：R50 候选 `stable-candidate-r50` = `4462c1de2a3e704f56cdb88d103425fd4ef98b0e`，seal.lock sha256 `90edc26f…`
- 最终候选：`stable-candidate-r51`（修复提交 `c23e569` 为 clean-clone 实测对象；最终同步提交仅更新归一化基线/MANIFEST/pointer/claims/只读归档，不改变代码/配置/锁/测试）
- 审核原件：`v2/evidence/audit/VERDICT-76-r51/统一体系统v2-R51差异独立审核结论.md`（修复前 **FAIL/REJECTED**，PASS 10 / FAIL 9；其中 3 项 P0 为人类/外部/托管开放项，5 项 P1 文档/归档漂移 + 1 项 P2 VERDICT 归档缺口为本轮修复范围）

## 一、修复结论

- **R51 程序/文档/内部证据修复：PASS（限内部可机械验收项）**。
- **R51 修复后独立复审：PASS（仅限程序/内部证据）**：独立审核代理 `o_000bBfP5VeO` 出具 VERDICT-77（主目录「统一体系统v2-R51修复后独立复核结论.md」；入仓 `v2/evidence/audit/VERDICT-77-r51-post-fix/`，报告 sha256 `448bcdb7e1e0…`），裁决 R51 修复复核 PASS、稳定版放行 FAIL；5 项 P1 + 1 项 P2 全部闭环。
- **稳定版放行：FAIL（未改变）**：≥2 名互异非作者人类终审签署空白；外部 G1/G2 `WAITING_EXTERNAL_INPUT, ok:false`；R50/R51 托管 CI/v2-seal 原始件未归档；R51 修复后独立复审未出具。
- 禁止把本报告、测试全绿或 AI 内部封存写成稳定版通过 / 阶段4通过 / 全部通过。

## 二、必须修复项逐条闭环

### P1-4 `v2/tasks.md` 同步当前 R50/R51 事实（已关闭）

- 阶段 1 T1-1..T1-7 对应当前落盘体 `tick_source` / `factor_calc` / `sink.factor` 标记完成，注明历史名 `src.bars` / `calc.ma20`；给出 C1–C6 复核命令 `pytest -q v2/tests/test_stage1_vertical.py v2/tests/test_pipeline_e2e.py v2/tests/test_st2_six_names.py` → **30 passed in 32.60s**。
- 阶段 2 T2-1/T2-2 更新为 `tick_source`/`factor_calc` 已落盘并生成（`v2/config/bodies/{tick_source,factor_calc}/body.yaml`、`v2/artifacts/{tick_source,factor_calc}.generated.py`），原 2/6 命名缺口已关闭；阶段门仍保持 `[~]`（外部/人类/独立审核未闭环）。
- 复验状态改为当前 `stable-candidate-r51`；`HEAD 4b394f1`/VERDICT-42/2026-12-18 8 MISMATCH 均明确标注历史。
- 治理记录：`DECISION-AK-r51-tasks-sync`（低风险自动登记）。

### P1-5 `v2/checklist.md` 锁事实更新（已关闭）

- 删除把 2026-12-18 `exit 1 / 8 MISMATCH` 作为“当前实测”的表述，明确保留为历史记录。
- 当前锁事实改为带可信基线 `V2_BASELINE_LOCK=v2/evidence/r24/base-lock-before-r24.json python v2/tools/lock.py status --json` → `LOCK_OK / exit_code=0 / reason_class=ok / diff_files=[]`；写入当前 seal.lock sha256 `db5b76d57987a436d69f23237463af5329b09650b465ce1de4fa70439e6d18bf`（DECISION-AM 重封后值），F 节磁盘一致项重新 `[x]`。
- 机械校验：`doc_drift_audit.py` 解析该段并断言哈希与磁盘一致。

### P1-6 主目录功能函数与问题清单重建（已关闭）

- 按当前磁盘 AST 重建 `统一体系统v2-功能函数与问题清单.md` 与 `统一体系统v2-功能函数清单.json`：90 个生产 Python 文件、14173 行、41 类、688 函数/方法；69 个测试文件、809 函数、588 个 `test_*` 用例。
- 修正过期项：`v2/resources/operators.py` 1034 行（原 1311 行/60 函数中的行数已纠）、`v2/tools/lock.py` 705 行；收录新增 `claims_audit.py`、`progress_archive.py`、`report_consistency.py`、`doc_drift_audit.py`。

### P1-7 完备性验证报告标注历史快照（已关闭）

- `统一体系统v2-完备性验证报告.md` 文首加入醒目“历史快照声明（HEAD `4b394f1` / 2026-12-20）已被 R50/R51 取代”；正文 `626 passed / 1 failed`、`violations=1`、`HEAD 4b394f1` 标注历史，不再作为当前事实；当前事实指向 R50 695 passed 基线与 R51 701 passed 实测，稳定版仍未通过。

### P1-8 逐轮进度归档缺口（已关闭，含治理例外）

- `r37`/`r38`/`r39`/`r40`：由真实提交 `4979b3d` / `9aaa2f4` / `5b0a07e` / `1ac020c` 通过 `progress_archive.py --ref` 生成只读四件套归档（tar.gz + SEAL-MANIFEST.json + ARCHIVE.sha256 + RESTORE.md），权限 0444，`seal_lock_unchanged=true`、`mutated_approvals_or_seal=false`。
- `r42–r48`：核查 `git log` 在 R41 文档提交 `4b394f1` 与 R49 提交 `43c73e1` 之间无独立提交/tag，这 7 轮为未提交工作区连续迭代并最终合入 R49，无可如实复原的逐轮快照；按审核允许的治理例外口径写入 `v2/evidence/progress-archives/ARCHIVE-EXCEPTION-R51.md`，不伪造快照、不复制 r49 归档冒充逐轮产物。
- 全量覆盖：r33–r41、r49、r50、r51 均有真实四件套归档；r42–r48 由例外文档覆盖。

### P2-9 VERDICT 归档入仓（已关闭）

- `v2/evidence/audit/VERDICT-75-r50-post-fix/`：收入 R50 修复后独立复核报告原件 + MANIFEST（sha256 `06900b654d81…`），结论为内部程序/证据 PASS、稳定版 FAIL。
- `v2/evidence/audit/VERDICT-76-r51/`：收入 R51 差异独立审核原件 + MANIFEST（sha256 `e76ef58b1094…`），修复前整体 FAIL/REJECTED。
- `v2/evidence/audit/README.md` 当前状态与凭证清单已同步，清除过期“当前实测 exit 1 / 8 MISMATCH / 447 passed”表述（保留历史行并标明历史）。

### 额外程序完善：文档/归档漂移机械审计

- 新增只读工具 `v2/tools/doc_drift_audit.py`：检查 checklist seal 哈希与当前锁事实、tasks 当前候选 tag 与命名事实、audit README 凭证、progress-archives 逐轮四件或治理例外、VERDICT-75/76 原件哈希；可选 `--main-dir` 检查主目录函数清单行数/新工具收录与完备性报告历史快照声明。
- 新增回归 `v2/tests/test_r51_audit_fixes.py`（6 用例），已归入测试五层 L3（`test_layers_report.py` 更新，`DECISION-AM-r51-layer-test` 低风险自动登记并重封）。
- 治理记录：`DECISION-AJ-r51-audit-fixes`（工具/测试/test-first 同步，低风险自动登记后 seal）、`AK`（tasks）、`AL/AN/AO/AP`（test-first 留档同步）、`AM`（测试分层 + 重封）。全部为 AI 内部自动登记，无人类签名。

## 三、最终验证实测

- clean-clone（tag `stable-candidate-r51` 指向实测提交 `c23e569`，临时目录全新克隆，执行 `v2/hooks/install.py` 后运行 `v2/evidence/stable-review/reproduce.sh`）：
  - `lock_rc=0`（七组结界一致、无待审批）
  - `unittest`：`Ran 11 tests` OK
  - `layers`：`ok=true`，L1=12 / L2=3 / L3=17 / L4=36 / L5=3，`unclassified=[]`
  - `independence_check`：`ok=true`，`decisions_checked=42`，`issues=[]`
  - `external_ref`：`WAITING_EXTERNAL_INPUT, ok=false`（按预期，不伪造外部通过）
  - `V10 probe`：30 rounds，`all_under_limit=true`
  - 全量 pytest：**701 passed in 91.37s**，`pytest_rc=0`
  - 归一化基线：`reproduce-baseline-normalized.txt` **1720 字节**，sha256 `5362f718651dd5486768463eccaa1bcb0f8df0cc6be1404cfc4f83c9835a1fc0`
- 本地定向：`test_r51_audit_fixes.py + test_r50_audit_fixes.py + test_r33_delivery_packets.py + test_layers_report.py` → 19 passed；`test_first_gate check` → ok=true / checked=86 / violations=[]；`claims_audit` → 88 条 / 84 PASS / 0 FAIL / 4 OPEN (#40/#42/#44/#69) / issues=[]；`report_consistency` → ok=true；`doc_drift_audit --main-dir` → ok=true / issues=[]；带基线 `lock.py status --json` → LOCK_OK / exit_code=0 / diff_files=[]。
- 当前 seal.lock.json sha256：`db5b76d57987a436d69f23237463af5329b09650b465ce1de4fa70439e6d18bf`。

## 四、仍未关闭（不得 AI 冒充）

1. **P0 人类终审**：`v2/evidence/stable-review/HUMAN-SIGN-OFF-TEMPLATE.md` 保持空白，等待 ≥2 名互异非作者人类亲签；AI 不代签。
2. **P0 外部 G1/G2**：`v2/evidence/p2-e/external-ref/external-verification.json` 维持 `WAITING_EXTERNAL_INPUT, ok:false`；REQ-15 业务黄金未闭。
3. **P0 托管 CI / v2-seal**：R50/R51 托管原始运行件未归档，需用户/平台侧授权后真实触发并归档。
4. **R51 修复后独立复审**：已由 VERDICT-77 出具（修复复核 PASS、稳定版 FAIL）并归档；其开放项仍为上述人类/外部/托管事项。
5. **既有残差**：P1-E `signal_pool` 子体内联、`dashboard.frames` 旁路观测、`test.requests` 外部注入入口、numeric-behavior-spec 草案、阶段4/REQ-01/11/13/15 稳定治理 fail。

**最终口径：R51 内部修复项闭环并已 clean-clone 实测 701 passed；稳定版放行仍为 FAIL。**