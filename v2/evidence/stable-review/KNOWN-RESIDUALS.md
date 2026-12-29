# 稳定版审阅 · 已知残差与非阻断记录（DRAFT）

1. **P2-e G1 外部性 / G2 身份冲突（阻断稳定版放行）**：second-oracle 与 numeric-golden 均为本仓库/本会话内部来源，非外部第三方；身份分离结构规则已落 `v2/specs/independence-policy.md` + 工具检查，完全独立判定待外部参照方。
2. **量化交易域业务语义（REQ-15）**：内部行为/计数等价已证，缺业务级黄金场景/外部黄金向量。
3. **STAGE-4 外层门禁**：内部 B1–B4/N=20/回滚/引擎不参与已达成；外部独立性与人类终审/阶段四件稳定治理封存未完成，按不通过记录。
4. **signal_pool 子体延迟内核内联（P1-E，待排期）**：`pool.command.feed` / `pool.drain` 逻辑内联在父体生成代码中，未单独注册为引擎统一体（STAGE-2/NC-12 非阻断残差）。R34 前评估发现单轮提升会改 15→17 体契约与 T2-8/second-oracle 13/13 及 numeric-golden 计数，且展开线未证逐事件等价；导师裁决 A 转待命+残差，重排期须先交不含代码的设计说明比较 (a)/(b) 路径再授权 DECISION-M（见 `v2/evidence/r33/STANDBY-RECORD.md`）。
5. **state 字段声明（已于 R38/R40 关闭）**：`src.signal.last_base`、signal_pool `pending/raise_queue/...`、tick_source `skipped`、meta.self `快照/最近事件/异常/被拦配置`、term.display `generated/problems` 已全部补入 `state.fields`；R41 term.display 新增 `tests` 字段并已声明。剩余说明：`dashboard.frames` 仍是旁路观测流（drop）、`test.requests` 仍是外部注入入口（默认配置无生产者），列入下一步计划。
6. **数值规格草案**：`v2/specs/numeric-behavior-spec.md` 由源码语义反推整理，待人类/外部确认，不当作稳定版规范或外部黄金来源。
7. **R34/R35 内部自硬化已完成（已关闭登记）**：R34 `DECISION-M-r34-self-hardening` 双签 approved + seal（引擎/背压/审计链边界输入与损坏快照 fail-closed、非法 UTF-8/坏 JSON 审计链可报告不崩溃，9 用例、617 passed）；R35 `DECISION-N-r34-backpressure-snapshot-keys` 补正 VERDICT-70 D2（`restore_state` 拒绝未声明/非字符串/空 backpressure 键且失败不污染状态，省略键旧快照兼容，10 用例、全量 618 passed），并以双签 approval_records 记录 D1 勘误（DECISION-M 草案指纹 980612ec → 最终已签文件有效指纹 a58ab59f，历史 sealed 文件不改）；此为内部健壮性加固，不改变外部独立性/人类终审开放项。
8. **R36 原子恢复已完成（已关闭登记）**：`DECISION-O-r36-atomic-restore` 双签 approved + seal；`Engine._decode_body_snapshots` 先全量解码、`BackpressureEngine.restore` 先解码全部 body 与总线并经 `restore_state` 全量校验后再提交状态，非法 UTF-8/坏 JSON/缺快照/未知 backpressure 键均不部分覆盖前序 body 或修改总线；新增 2 用例（共 12），全量 620 passed；不改变外部/人类开放项。

9. **R37–R41 内部自硬化已完成（已关闭登记）**：`DECISION-P`（观测有界/meta.problems）、`DECISION-Q`（R38 字段声明）、`DECISION-R/S`（R39 生命周期 API + E5 修正）、`DECISION-T`（R40 字段声明）、`DECISION-U`（R41 test.results 拓扑闭合）均 AI 内部双签 approved + seal；全量 627 passed、independence 21 决策/13 approved/0 issues。内部加固不改变 P2-e G1/G2、REQ-01/11/13/15、NC-01/02、STAGE-4 与人类终审开放项，不宣称稳定版放行。该历史候选 tag 为 `stable-candidate-r41` = `b3f2070`（历史记录，非当前候选）；托管复跑待补。

## R50 独立审核修复与仍未关闭项（2026-12-21）

- **已关闭（有代码/测试/证据）**：P0-1 `v2/meta` `*Event` 字面量正则 `[]`，`codegen_templates.py` 12 个业务模板名与默认参数迁入 `v2/resources/behavior_catalog.json`（缺失/空目录 fail-closed）；P1-4 `operators.py` 1034 行 ≤1277、`RESOURCE_SCHEMAS` 15 项（legacy `sdk.dashboard.ledger` 置 `AUX_SCHEMAS`，loader 双向兼容）；P1-5 `lock.py status/scanner --json` 可解析 `exit_code/diff_files/reason_class/reason_zh/recommended_action`；P1-6 逐轮四件归档（r33/r34/r35/r36/r41/r49/r50）；P1-7 `claims_audit.py` + 88 条 `CLAIMS-MAP.json`（拒绝纯截图通过）；P2-8 `report_consistency.py` 校验阶段/PACKET；P0-2 MANIFEST/pointer 已按磁盘重建，clean-clone r50 reproduce 按 `REPRODUCE.md` 重录（不沿用 r41 旧基线冒充当前输出）。
- **仍开放（不得 AI 冒充）**：#40 外部参照方/至少 2 名互异非作者人类签署（空白）；#42 G2 身份冲突外部参与；#44 固定 reviewer + 人类终审；#69 人类书面批准变更单；P2-e G1/G2 `WAITING_EXTERNAL_INPUT`；R50 候选托管 CI/v2-seal 原始件待用户/平台侧补；R50 修复后独立复核已由 R51 补归档为 `VERDICT-75-r50-post-fix`（内部程序/证据 PASS、稳定版 FAIL）；R51 审核原件见 `VERDICT-76-r51`（修复前 FAIL），R51 修复后复审待独立审核代理出具，不冒充已重审通过。

- **R50 clean-clone 竞态修复**：命令面板/搜索结果固定 200–350ms 等待在临时目录克隆冷启动下出现 14 步 hits=0；`DECISION-AE-r50-e2e-wait`（低风险自动登记）将 `v2/tools/ui_e2e_browser.py` 改为 `wait_for_selector(..., timeout=3000)` 并保留原断言，不跳过/不弱化测试；最终 seal.lock sha256 `90edc26fc994b21a0a0ca936252baf1fc1db414fd1a412c6399f9d9ab6bc6de4`。

- **R50 clean-clone reproduce 已录**：commit c5ef519（代码/配置/锁等同最终候选）在临时目录克隆执行 reproduce.sh：lock_rc=0、unittest Ran 11 OK、layers ok（L1=12/L2=3/L3=16/L4=36/L5=3）、independence 35 decisions/0 issues、external WAITING_EXTERNAL_INPUT、V10 30 rounds all_under_limit、pytest 695 passed in 118.59s（R50 历史实测 L3=16）；normalized 输出 1726 字节 sha256 `17352c2edd7f31acbbe926b0b5c66ca8f321220486fc28b8d648785e0cfb77d6`；不再沿用 r41 旧基线冒充当前输出。


## R51 差异审核修复与仍未关闭项（2026-12-21）

- **已关闭（P1/P2 内部可机械验收项）**：
  - P1-4 `v2/tasks.md` 已同步 R50/R51 阶段状态、`tick_source`/`factor_calc` 已落盘事实与 30 passed 复核证据（`DECISION-AK-r51-tasks-sync` 低风险自动登记）；
  - P1-5 `v2/checklist.md` 当前锁事实改为带基线 `LOCK_OK / exit_code=0 / diff_files=[]` 并写入 R51 seal sha256 `db5b76d57987a436d69f23237463af5329b09650b465ce1de4fa70439e6d18bf`，旧 2026-12-18 `exit 1 / 8 MISMATCH` 明确标为历史；
  - P1-6 主目录《功能函数与问题清单》/JSON 按当前 AST 重建（90 文件、14173 行、41 类、688 函数；`operators.py` 1034 行、`lock.py` 705 行、收录 `claims_audit.py`/`progress_archive.py`/`report_consistency.py`/`doc_drift_audit.py`）；
  - P1-7《完备性验证报告》已加醒目历史快照声明（HEAD `4b394f1`），当前事实指向 R50/R51；
  - P1-8 `r37–r40` 从真实提交 `4979b3d/9aaa2f4/5b0a07e/1ac020c` 补生成只读四件套归档；`r42–r48` 因无独立 git 提交（工作区连续迭代并入 R49 `43c73e1`）由 `v2/evidence/progress-archives/ARCHIVE-EXCEPTION-R51.md` + 治理单记录例外，不伪造快照；
  - P2-9 `VERDICT-75-r50-post-fix` 与 `VERDICT-76-r51` 原件及 MANIFEST 已入仓，audit README 同步；
  - 新增 `v2/tools/doc_drift_audit.py` + 6 项回归测试，`test_first_gate` 86/0，`independence_check` issues=[]（决策数见命令实测），全量 701 passed。
- **仍开放（不得 AI 冒充）**：人类终审签署（#40/#42/#44/#69 空白）；外部 G1/G2 `WAITING_EXTERNAL_INPUT`（#42/#77）；R50/R51 托管 CI 与 v2-seal 原始件；R51 修复后独立复审尚未出具；P1-E `signal_pool` 子体内联残差；`dashboard.frames` 旁路观测与 `test.requests` 外部注入入口；稳定版整体维持 FAIL。
- **R51 验证边界**：本地 `pytest`、`doc_drift_audit`、`claims_audit`、`report_consistency`、`lock.py status` 通过不等于稳定版放行；不得把 R51 修复/测试通过写成阶段4通过或稳定版通过。

## R52 差异审核修复与仍未关闭项（2026-12-21）

- **已修复（VERDICT-78 P1/P2）**：
  - P1-1 `CLAIMS-MAP.json` 扩至 #1–#200 共 200 条（196 PASS / 0 FAIL / 4 OPEN #40/#42/#44/#69），`claims_audit.py` 支持 expected_total 并拒绝缺/越界；
  - P1-2 `v2/evidence/audit/README.md` 收录 VERDICT-77/78，当前候选 stable-candidate-r52、clean-clone 706 passed，拒绝 695 旧口径；
  - P1-3 `doc_drift_audit.py` 动态扫描全部 VERDICT-*（含 MANIFEST 哈希）并校验 README 最新 VERDICT、当前候选 tag 与当前测试计数；
  - P1-4 R51/R52（含原清单/R50 共 4 份）金句清单原件入仓 `v2/evidence/audit/claims/lists/` 并附 MANIFEST 哈希；R51 行号偏移与 R52 #150/#182/#189 P2 引用校正；
  - P2-1 r52 归档最终以 `--ref stable-candidate-r52` 生成（提交来源可回溯，排除未跟踪缓存）；
  - 回归与门禁：定向 20+ passed、claims 256/252/4、test_first 89/0、independence 49/0、doc_drift ok。
- **仍开放（不得 AI 冒充）**：人类终审签署（#40/#42/#44/#69 空白）；外部 G1/G2 `WAITING_EXTERNAL_INPUT`；R50/R51/R52 托管 CI/v2-seal 原始件未归档；R52 修复后独立复审待出具；P1-E `signal_pool` 子体内联残差、`dashboard.frames` 旁路、`test.requests` 外部注入入口；稳定版整体维持 FAIL。
- **R52 验证边界**：外部/人类/托管项不得以 AI 审批或测试全绿替代；本地/clean-clone 通过不等于稳定版放行。

## R52 修复后复核 VERDICT-79 与归档谱系（2026-12-21）

- **VERDICT-79（第一次修复后复核）**：R52 修复复核 FAIL/REJECTED（仅程序/内部证据）；VERDICT-78 P1-1..P1-4 与 P2 #150/#182/#189 实测 PASS；新发现 pointer 文本字段滞后、packet/known 残留 independence 43/0、r52 归档 resolved_commit 与推进后 tag 关系未显式记录，已在本最终同步修复（pointer 同步 r52、packet/known 统一 44/0、归档谱系显式记录）并待新复审。
- **r52 归档谱系**：r52 归档已按最终候选 tag 用 `progress_archive.py --round r52 --ref stable-candidate-r52` 重录，`SEAL-MANIFEST.resolved_commit` 机械等于 `git rev-parse stable-candidate-r52^{commit}`（此前 07077e1 时点旧归档已替换，仅作历史）；tar 2225+ 文件、无 `.pytest_cache`、seal 未变、未改审批；归档重录提交是 tag 的仅归档子提交，不移动 tag（避免归档记录自身提交哈希的 git 自引用）；tar 与 tag 源提交树逐文件 sha256 0 mismatch、与 HEAD 除归档目录外 0 mismatch。

- **全量 pytest 副作用（R52 VERDICT-80）**：全量 pytest 会改写 tracked `v2/evidence/ui-e2e-r18/ui-e2e-evidence.json`，导致工作树脏；已恢复该文件，后续主工作树验证使用定向/隔离方式，保持 `git status --porcelain` clean 且归档 tar 对磁盘 0 mismatch。

- **R53 增补同步与修复（VERDICT-82/83）**：R53 #201–#256 金句清单入仓，claims 扩至 256（252 PASS/4 OPEN）；`DECISION-AT-r53-audit-fixes`（8 文件：`claims_audit.py`、`doc_drift_audit.py`、`test_r50_audit_fixes.py`、`test_r52_audit_fixes.py`、lists MANIFEST、R50/R51/R53 清单）经 mentor+independent-auditor 双 AI 审批（非人类）重封 seal `bad4286…`；VERDICT-82 P1 已闭环：R51 #141 验收条件/设计观点同步 256/252/4，R50 #82/#83 行号校正 L60/L72，test_r52 引文核验覆盖全部仓内源（含 #82/#83，仅跳过主目录非仓库源）；R52 修复报告 #201 过时表述已更新；clean-clone 复跑基线重录（independence 49/0、pytest 706 passed，`reproduce-baseline-normalized.txt` 1720 字节 sha256 `e920aa81…`），全量 pytest 只在隔离 clone 运行或跑后恢复 tracked `ui-e2e-evidence.json`；人类终审/外部 G1/G2/托管 CI 开放项不变，稳定版仍 FAIL。
- **R54 增补与复跑待办（VERDICT-87）**：R54 #257–#312（56 条/52 文件）入仓，claims 312（308 PASS/4 OPEN）、`independence_check` 49/0；VERDICT-87 P1（未封存、pointer/README/packet 旧口径、test-first、VERDICT-86 入仓、MANIFEST 哈希）在 AU 双 AI 审批/重封/r54 归档后闭环；全量 pytest 继续只在隔离 clone 或跑后恢复 tracked 证据；人类终审/外部 G1/G2/托管 CI 开放项不变，稳定版仍 FAIL。

- **R55 增补与复跑（VERDICT-90）**：R55 #313–#368（56 条/52 文件）入仓，claims 368（364 PASS/4 OPEN）、`independence_check` 49/0；VERDICT-90 P1 在 AV 双 AI 审批/重封/r55 归档后闭环；全量 pytest 只在隔离 clone 运行；人类终审/外部 G1/G2/R50–R55 托管 CI 开放项不变，稳定版仍 FAIL。

- **R56 增补与修复（VERDICT-93）**：R56 按不凑数原则从设计/规范/契约正文收录 #369–#404（36 条/11 文件），删除配置表/名单/统计/历史流水等凑数项；claims 404（400 PASS/4 OPEN）、`independence_check` 49/0；VERDICT-93 P1 在 AW 双 AI 审批/重封/r56 归档后闭环；全量 pytest 只在隔离 clone 运行；人类终审/外部 G1/G2/R50–R56 托管 CI 开放项不变，稳定版仍 FAIL。

- **R57 VERDICT-100 残留可闭环修复（候选 tag `stable-candidate-r57`）**：R100-12 README 登记 VERDICT-100（MANIFEST/原件不变）；R100-06 clean-clone 复跑基线刷新为 layers L1=12/L2=3/L3=30/L4=62/L5=3、pytest 990、independence 49/0、claims 404（400 PASS/4 OPEN），归一化哈希以 `reproduce-expected.json` 实测为准；锁带基线如实记录为 `LOCK_MISMATCH`（历史改动未重封，P0 人类审批项，不伪造 LOCK_OK）；R100-07 归属表拆端口级 topology.edges（交易 35=22+13；默认 51=33+18）与体级视图连接线（交易 22；默认 33）；R100-09 删除 operators.py 中 `sdk.workbench.designer/sdk.workbench.registry/sdk.test.runner` 同名旧兼容 factory 条目与 schema 登记（G5 legacy_fallback=0 且服务体缺生成物拒绝回落），剩余 14 项为历史业务算子基线元数据；R100-11 前端 9 静态文件分层/API 白名单静态边界测试钉住，诚实登记 V7–V11 物理拆分未实施；R100-05 Chromium H/WB/VIZ 独立回放证据 `v2/evidence/h-wb-r119-20261229/`（H 25/25、WB 14/14、VIZ 4/4、exit 0、console/page error 0；审批为走查测试替身非正式人类审批）；R100-08（formation.py 资源耦合）与 R100-10（engine/core 状态机结构耦合）属冻结核心改动，待人类书面审批，本轮未改；人类终审/外部 G1/G2/R57 托管 CI/v2-seal 仍开放，稳定版仍 FAIL。
- **R58 VERDICT-101 残留可闭环修复（历史候选 tag `stable-candidate-r58`）**：P2-1 `envelope.freeze` 并发快照修复+回归测试，WB12 轮询等待，隔离连续两次走查 H 25/25、WB 14/14、VIZ 4/4、exit 0、console/page error 0；P2-2 前端 V7–V11 物理拆分评估后如实保留 `physical_split=false` 并落盘可执行方案/复验入口 `v2/docs/6-前端物理拆分方案.md`；P2-3 第二次 clean-clone 复跑基线；independence 49/0、claims 404（400 PASS/4 OPEN）；锁 `LOCK_MISMATCH`、人类终审、外部 G1/G2、R58 托管 CI/v2-seal 仍开放，稳定版仍 FAIL。

## R59 VERDICT-102 残留可闭环修复与仍未关闭项（2026-12-29）

- **已修复/已实施（P2-2 物理拆分）**：R59 按 `v2/docs/6-前端物理拆分方案.md` 完成 V7–V11 前端三层物理拆分：9 个静态文件迁入 `v2/terminal/static/renderer/terminal.js`、`v2/terminal/static/design_workbench/{index.html,design-workbench.js,design-view.js,workbench.js,design-view.css,workbench.css}`、`v2/terminal/static/living_manual/{living-system.js,living-system.css}`；`handwritten_ownership.json::physical_split=true`；`server.py` 保留 `/`、`/index.html` 映射到 `/design_workbench/index.html`，首页资源用根绝对路径；活动工具/测试/归属表/test-first 清单同步，历史证据原件与 `seal.lock.json`/审批不动未重封；`test_governance.py` 静态边界与 API 白名单继续钉住。
- **已修复（台账/工作树）**：`VERDICT-102-r58-final` 原件/MANIFEST 已入仓并在 `v2/evidence/audit/README.md` 登记（doc_drift 0 issues）；清理 reviewer 遗留 `v2.cli run --port 27690` 进程持有的未跟踪 FUSE 运行期残留 `v2/runtime/.fuse38482907617735`（不在任何证据 MANIFEST，非有效证据）。
- **仍未关闭（仅人类/外部/冻结核心）**：P0-1 阶段2锁 LOCK_MISMATCH（实测 104 项差异，含本次 9 新增/6 删除静态路径；未重封，不伪造 LOCK_OK）；P0-2 人类终审双签空白；P1-1 外部 G1/G2 `WAITING_EXTERNAL_INPUT`；P1-2 托管 CI/v2-seal 未跑；P1-3 R59 修复后独立复核待固定 reviewer；P1-4 ARCH-02/ARCH-05 冻结核心结构耦合待人类书面审批；P2-3-LIM reviewer 未独立再跑 clean clone（本轮 clean-clone 由主树执行，原件在 stable-review 基线）。
- **验证边界**：全量 pytest **991 passed**、0 failed/0 error，正式门禁全绿（ci R1–R7、loc、doc_drift、report_consistency、independence 49/0、static_audit、claims 404=400 PASS/0 FAIL/4 OPEN、test_first 279/0）；稳定版仍 FAIL，测试全绿不等于人类终审或阶段 4 通过。

## R60 VERDICT-103 / 导师 R59 审核可闭环修复与仍未关闭项（2026-12-29）

- **已修复（N1/M59-03）**：`v2/evidence/pure-config-g5-20261228/probe_pure_config_g5.py` 改读三层新路径 `design_workbench/index.html`、`design_workbench/workbench.js`、`renderer/terminal.js` 等，静态 JS 用 `rglob("*.js")` 递归收集（5 个新路径）；工作树复制到隔离副本 `/tmp/r60_g5_iso` 重跑 rc=0、`pure_config_ready=true`、`blockers=[]`，结果刷新 `probe-result-g5.json`；`test_pure_config_workbench.py` 新增防漂移测试钉住探针无旧路径、递归扫描精确 5 JS 且结果与当前树一致。
- **已修复（N2/M59-08）**：`v2/spec.md` 活动 prose（L46/L82-83 等）、`v2/tasks.md:44`、`v2/docs/5-手写模块归属表.md`、`handwritten_ownership.json` 的 `change_process`/`source` 旧扁平静态文件名改为三层路径；`spec.md` 中金句 #381 引用的 L221-L223（含旧 `static/terminal.js` 行）作为历史引文原文保留，并在紧随的 L224 加注当前三层活动路径与说明；2026-12-21 历史快照原文保留并加注不代表当前，历史 sealed 快照/审核原件未改。
- **已修复（M59-04）**：`checklist.md`/`tasks.md` 旧 LOCK_OK exit 0 基线口径改为当前真实 `LOCK_MISMATCH / exit_code=1 / reason_class=disk_changed_lock_not_resealed / diff_files=106 项`（新增 60/修改 40/删除 6；R59 为 104，R60 修改 tracked 工具 `doc_drift_audit.py`/`v10_latency_probe.py` 后为 106，如实登记，不伪通过）；`doc_drift_audit.py` 规则同步防止旧 LOCK_OK 写成当前，测试夹具同步。
- **已修复（M59-05）**：`CANDIDATE-POINTER.json` `p0c_fix_note` 与 `hosted_archive=null` 口径一致（不声称 hosted CI 已跑/无 hosted-head equality）；`invalidated_by` 明确排除 tag 的合法仅归档子提交（如 r59 HEAD `67abc44`）。
- **已修复（M59-09）**：`v2/tools/lock.py` 新增只读 `approval_coverage`，锁红/`verify()` 早退路径也逐差量文件给出 approved 单命中/未命中对照并在 `status --json` 输出；exit 0/1/2 判定语义不变；`test_lock_rework.py` 新增锁红覆盖回归测试。
- **已改进（N3）**：`v10_latency_probe.py` 增加 1 次不计时冷启动预热、每批预热 10 轮、最多 5 批采样，记录 `first_attempt_all_under_limit`、`first_attempt_max_ms`、`first_attempt_spike_recovered`、`transient_spikes_recovered`、`attempt_medians_ms`、`median_of_attempt_medians_ms`；验收仍要求至少一批 30/30 <25ms；测试与基线口径同步。
- **台账**：`v2/evidence/audit/README.md` 登记 VERDICT-103 与 `mentor-r59-audit-20261229/`（含导师 M59-01…M59-12 与架构 ARCH59-01…06），审核原件字节未改；R60 未重封 `seal.lock.json`、未代签人类审批、未伪造外部向量/托管 CI。
- **仍未关闭（仅人类/外部/冻结核心）**：P0-1 阶段2锁 LOCK_MISMATCH 106 项（磁盘已改锁未重封）；P0-2 人类终审双签空白；P1-1 外部 G1/G2 `WAITING_EXTERNAL_INPUT`；P1-2 R60 托管 CI/v2-seal 未跑；P1-3 R60 修复后待固定 reviewer 复核；P1-4 ARCH-02/ARCH-05 冻结核心结构耦合待人类书面审批；P2-LIM clean-clone 全量 pytest/独立 Chromium 回放限制如实保留。
- **验证边界**：全量 pytest **993 passed**、0 failed/0 error，正式门禁全绿（ci R1–R7、loc、doc_drift、report_consistency、independence 49/0、static_audit、claims 404=400 PASS/0 FAIL/4 OPEN、test_first 279/0）；稳定版仍 FAIL，测试全绿不等于人类终审或阶段 4 通过。

## R61 VERDICT-104 可闭环修复与仍未关闭项（2026-12-29）

- **已修复（P2-NOTE-1）**：`v2/spec.md:268` 2026-12-21 历史快照末尾补“当前口径见 §10 与三层归属表；当前锁事实与证据以 checklist/tasks/CANDIDATE-POINTER 为准”跨层注记，不改写历史事实/历史引文、不改变行数；404 条金句逐字与行号校验通过。
- **已修复（P2-NOTE-2）**：`v2/tools/lock.py status_report()` 在无 `V2_BASELINE_LOCK` 时优先 `reason_class=baseline_missing`（`reason_zh` 明确“缺少可信基线，无法比对锁差量（fail-closed）”，exit=1）；若磁盘同时存在差量，继续列出 `diff_files` 并在 `reason_detail.disk_change_reason_class` 保留 `disk_changed_lock_not_resealed`（不矛盾、不得误称锁通过）；`checklist.md`/`tasks.md` 口径同步；`test_r50_audit_fixes.py` 补无基线优先级与真实 CLI 回归测试。
- **已补证据（P2-LIM-2，lead 侧）**：本机 Chromium 146.0.7680.31 独立重跑完整走查 `v2/evidence/h-wb-r61-20261229/`：**H 25/25、WB 14/14、VIZ 4/4、console/page error 0、exit 0**（`walkthrough.py`、`H-WB-walkthrough.json`、`checklist.json`、截图、`run.log`/`server.log`、`rerun/`、`NOTES.md`）。明确为 **lead 侧最新证据，不冒充固定 reviewer 独立回放**；审批仅走查测试替身 `human:r61-walkthrough`，非正式人类审批，未 seal。
- **台账**：`v2/evidence/audit/README.md` 登记 `VERDICT-104-r60-final/`（结论原件、`MANIFEST.json` 31/31 逐文件 bytes+sha256 校验、`rerun/` 独立复跑证据），原件不改字节；r61 归档/基线/哈希链以磁盘实测为准。
- **仍未关闭（仅人类/外部/冻结核心）**：P0-1 阶段2锁 `LOCK_MISMATCH` 106 项（磁盘已改锁未重封）；P0-2 人类终审双签空白；P1-1 外部 G1/G2 `WAITING_EXTERNAL_INPUT`；P1-2 R57–R61 托管 CI/v2-seal 未跑；P1-3 R61 修复后待固定 reviewer 复核；P1-4 ARCH-02/ARCH-05 冻结核心结构耦合待人类书面审批；P1-2 8 项 pending 决策 approvers=[]；reviewer 自身的 Chromium 独立回放未被 lead 侧证据替代。
- **验证边界**：主树串行全量 pytest **994 passed**、0 failed/0 error（1005.03s）；clean-clone（提交 7911a8c）全量 **994 passed / 0 failed**（420.39s）、unittest 11 OK、layers 12/3/30/62/3、independence 49/0、external WAITING_EXTERNAL_INPUT、V10 首跑即 all_under（attempts_used=1，max 20.8716ms/median 16.914ms）、lock 106 项；正式门禁全绿（ci R1–R7、loc 8 组、doc_drift、report_consistency、static_audit、claims 404=400 PASS/0 FAIL/4 OPEN、test_first 279/0、trading all_ok）；稳定版仍 FAIL，测试全绿不等于人类终审或阶段 4 通过。
