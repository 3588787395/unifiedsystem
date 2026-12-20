# 未关闭项 / 风险登记册（单一来源 · DRAFT）

> **首屏红线**：AI/测试版代理审批 ≠ 人类稳定版批准；稳定版放行未签；G1/G2 残余仍开放；`signal_pool` 子体残差若未做已列明。CAD 候选指针见 `CANDIDATE-POINTER.json`。

| ID | 项 | 状态 | 定义 | 关闭条件 | 责任角色 | 依赖 |
|---|---|---|---|---|---|---|
| R-01 | P2-e G1 外部独立性 | **waiting-external** | 缺非本仓库/非本会话第三方实现或独立采集黄金向量 | 外部向量入场 → `verify_external_vectors.py` OK → 独立审核复评 P2-e/REQ-11/15 | lead 交接 / 独立审核复核 | 外部第三方资源；当前 `WAITING_EXTERNAL_INPUT` |
| R-02 | P2-e G2 身份分离 | **open（结构已落，最终待外部）** | 参照作者/审批人角色分离已机器规则（`independence_check.py` 0 issues），完全独立判定仍需外部参照方 | 外部参照方/referee 入场并签署独立判定；审批人∩参照作者为空持续成立 | 独立审核 / 导师 / 外部 referee | 外部参照方 |
| R-03 | REQ-01 阶段0 完整闭环 | **open（依赖外部/人类）** | 同 G1 外部独立性与稳定治理封存 | 外部对照到位 + 稳定版人类终审 | 独立审核 | R-01/R-06 |
| R-04 | REQ-11 四入口同配置同哈希 | **open（依赖外部）** | 内部四入口 digest/artifact_digest 一致已复现，缺外部独立对照 | 外部独立比对通过 | 独立审核 | R-01 |
| R-05 | REQ-13 五阶段硬门禁/四件汇报 | **open** | STAGE-0~3 通过；STAGE-4 未达门禁，四件未在稳定治理下封存 | 外部 G1/G2 关闭 + 人类终审 + 阶段四件稳定封存 | lead / 独立审核 / 人类 | R-01/R-02/R-06 |
| R-06 | 稳定版人类终审 | **waiting-human** | 需 ≥2 名互异非作者人类签署；AI/代理不得代签 | 人类填写签署模板并归档签名/哈希 | 人类终审签署人 | 人类决定 |
| R-07 | REQ-15 量化交易域业务语义 | **open（依赖外部）** | 内部数值黄金/第二 oracle 已过，缺业务级外部黄金场景 | 外部业务黄金向量核对通过 | 独立审核 | R-01 |
| R-08 | NC-01 界面完整度收口 | **open** | H1–H25 台账 25/25、H2 CLI-only 关闭，但完整度须稳定版人类终审 | 人类终审确认 H1–H25 完整度 | 人类终审 | R-06 |
| R-09 | NC-02 自由设计工作台 v2.0 | **open** | WB1–14 台账 14/14、45 步 E2E 通过，须稳定版人类终审 | 人类终审确认 WB1–14 验收 | 人类终审 | R-06 |
| R-10 | STAGE-4 稳定治理封存 | **open** | 内部 B1–B4/N=20/回滚/引擎不参与通过，外部独立性与人类终审未达 | 外部参照通过 + 人类签署 + 四件封存 | lead / 独立审核 / 人类 | R-01/R-02/R-06 |
| R-11 | signal_pool 子体 delay/drain 内联 | **open（非阻断残差，待排期）** | 子体逻辑内联父体生成代码，未独立注册进引擎；R34 前评估单轮提升会改 15→17 体契约与 T2-8/second-oracle 计数，导师裁决 A 转待命+残差（见 `v2/evidence/r33/STANDBY-RECORD.md`） | 未来重排期先交不含代码的设计说明比较 (a) 顶层展开 15→17 与 (b) 顶层仍 15 体、独立生成 artifact 经 children 注册表由引擎消费，再授权 DECISION-M；不得改 second-oracle 期望 | lead / 导师 / 独立审核 | 设计说明评审 + 审批；稳定版人类终审 |
| R-13 | R34/R35 内部自硬化（引擎/背压/审计链边界输入、损坏快照与键归属） | **closed（DECISION-M + DECISION-N 双签/seal）** | 非有限定时参数、非法事件/流契约/订阅、热变更订阅表、损坏背压快照（含 D2 backpressure 未声明流键）、非法 UTF-8/坏 JSON 审计链原先可绕过/被容忍/崩溃 | R34：新测 9 passed、全量 617 passed、CI 50560490030 8/8、v2-seal 50560490015 16/16；R35：D2 键归属校验+原子拒绝、新测 10 passed、全量 618 passed、unittest 11 OK、CI 50565299113 8/8、v2-seal 50565299140 16/16；托管原始件 `v2/evidence/r34/hosted/`、`v2/evidence/r35/hosted/` | lead / 独立审核 / 导师 | 已闭环；VERDICT-70 D2 关闭、D1 以 DECISION-N approval_records 勘误；不替代外部/人类开放项 |
| R-14 | DECISION-M approval_note 自述指纹与最终文件不一致（VERDICT-70 D1） | **closed（勘误留档）** | approval_note 记 980612ec 为加入 approval_records 前草案指纹，最终已签文件有效指纹 a58ab59f；不篡改已 seal 历史文件 | 双签 DECISION-N approval_records 明确确认两项指纹含义并以 VERDICT-70 D1 + DECISION-N 为勘误；stable-review MANIFEST 记录 DECISION-M 磁盘哈希 a58ab59f | 导师 / 独立审核 / lead | 已闭环；历史文件只读保留 |
| R-15 | 恢复过程部分覆盖（Engine/BackpressureEngine 损坏或缺失快照） | **closed（DECISION-O 双签/seal）** | 后序 body 快照损坏、缺快照或总线快照损坏时，旧实现可能先写入前序 body.state 造成部分恢复 | 先全量解码与校验再统一提交 body.state；新增 2 用例覆盖损坏/缺失/未知键失败后状态不变及合法恢复；定向 12 passed、全量 620 passed | lead / 导师 / 独立审核 | 已闭环；不替代外部/人类开放项 |
| R-12 | second-oracle/numeric-golden 为内部来源 | **closed（已如实定性）** | 文档明确非外部，不伪称外部独立；外部独立性归 R-01 | 已登记于 KNOWN-RESIDUALS/independence policy | lead | — |
