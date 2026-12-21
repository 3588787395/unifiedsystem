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
- **仍开放（不得 AI 冒充）**：#40 外部参照方/至少 2 名互异非作者人类签署（空白）；#42 G2 身份冲突外部参与；#44 固定 reviewer + 人类终审；#69 人类书面批准变更单；P2-e G1/G2 `WAITING_EXTERNAL_INPUT`；R50 候选托管 CI/v2-seal 原始件待用户/平台侧补；R50 尚无新一轮独立审核 verdict 包（仅本轮独立审核原件与本轮修复报告，不冒充已重审通过）。

- **R50 clean-clone 竞态修复**：命令面板/搜索结果固定 200–350ms 等待在临时目录克隆冷启动下出现 14 步 hits=0；`DECISION-AE-r50-e2e-wait`（低风险自动登记）将 `v2/tools/ui_e2e_browser.py` 改为 `wait_for_selector(..., timeout=3000)` 并保留原断言，不跳过/不弱化测试；最终 seal.lock sha256 `90edc26fc994b21a0a0ca936252baf1fc1db414fd1a412c6399f9d9ab6bc6de4`。

- **R50 clean-clone reproduce 已录**：commit c5ef519（代码/配置/锁等同最终候选）在临时目录克隆执行 reproduce.sh：lock_rc=0、unittest Ran 11 OK、layers ok（L1=12/L2=3/L3=16/L4=36/L5=3）、independence 35 decisions/0 issues、external WAITING_EXTERNAL_INPUT、V10 30 rounds all_under_limit、pytest 695 passed in 118.59s；normalized 输出 1726 字节 sha256 `17352c2edd7f31acbbe926b0b5c66ca8f321220486fc28b8d648785e0cfb77d6`；不再沿用 r41 旧基线冒充当前输出。
