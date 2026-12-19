# 发布 / 回滚说明（DRAFT）

## 1. 变更摘要（R1 → R33 候选）

- R1–R28：规范驱动引擎/生成器/工作台/治理锁/五层测试/阶段0–4 内部证据；VERDICT-57–64 逐步收口到阶段0–3 通过。
- R29–R30：冻结层受控可视化与治理代行审批闭环（DECISION-I/J/K/L approved + seal）、45 步真实浏览器 E2E、H/WB 残余 facet 收口；VERDICT-65/66 仍不通过（H2 CLI-only 残余、P2-e）。
- R31：H2 CLI-only 10 命令穷举映射（H2 closed）、P2-e 内部数值黄金 31 断言（G3 closed）；VERDICT-67 仍不通过（G1/G2 open）。
- R32：V10 时延探针并发抖动修复（GC 隔离 + 透明重试留档，门限 25ms 不放宽）、托管复跑；VERDICT-68：STAGE-0~3 通过、STAGE-4 不通过。
- R33：P0-A 外部参照接口包（WAITING_EXTERNAL_INPUT）、P0-B 身份分离机器规则、P0-C 稳定版终审包 DRAFT 与治理前置、P0-D 候选 tag `stable-candidate-r33` = head `9543048` 托管 CI 50550717740 / v2-seal 50550717722 成功；无冻结层改动、无新 seal。R33 增量审核及 P0-C 修复复验见 `v2/evidence/audit/` 最新 VERDICT 与 `reviewer-20261220-r33/`。

## 2. 人类拒绝 / 回滚步骤

1. 若人类终审拒绝或需回退：以 `seal.lock.json` 与基线锁（`v2/evidence/r24/base-lock-before-r24.json`）为准，恢复冻结层 before 哈希对应提交或磁盘内容；
2. 执行 `V2_BASELINE_LOCK=v2/evidence/r24/base-lock-before-r24.json python3 -X utf8 v2/tools/lock.py verify` 确认 LOCK_OK / PENDING 0；
3. 重跑全量 pytest / unittest / layers / first gate / V10 probe 与托管 CI + v2-seal；
4. 参考 stage4 回滚证据 `v2/evidence/stage4/independent-bootstrap-rollback.json`（rollback_ok=true、回滚后树一致、engine_participates=false）执行配置级回滚演练；不得手改 `seal.lock.json`。
