# 发布 / 回滚说明（DRAFT）

## 1. 变更摘要（R1 → R36 候选）

- R1–R28：规范驱动引擎/生成器/工作台/治理锁/五层测试/阶段0–4 内部证据；VERDICT-57–64 逐步收口到阶段0–3 通过。
- R29–R30：冻结层受控可视化与治理代行审批闭环（DECISION-I/J/K/L approved + seal）、45 步真实浏览器 E2E、H/WB 残余 facet 收口；VERDICT-65/66 仍不通过（H2 CLI-only 残余、P2-e）。
- R31：H2 CLI-only 10 命令穷举映射（H2 closed）、P2-e 内部数值黄金 31 断言（G3 closed）；VERDICT-67 仍不通过（G1/G2 open）。
- R32：V10 时延探针并发抖动修复（GC 隔离 + 透明重试留档，门限 25ms 不放宽）、托管复跑；VERDICT-68：STAGE-0~3 通过、STAGE-4 不通过。
- R33：P0-A 外部参照接口包（WAITING_EXTERNAL_INPUT）、P0-B 身份分离机器规则、P0-C 稳定版终审包 DRAFT 与治理前置、P0-D 候选 tag `stable-candidate-r33` = head `9543048` 托管 CI 50550717740 / v2-seal 50550717722 成功；R33 增量审核及 P0-C 修复复验见 VERDICT-69（r33b）与 `reviewer-20261220-r33/`。
- R34：内部自硬化（DECISION-M 双签 approved + seal）：引擎 timer/envelope/bus/engine/snapshot、runtime/backpressure、evolution 边界输入/损坏快照/损坏审计链 fail-closed，新增 9 用例；全量 617 passed、unittest 11 OK；历史候选 tag `stable-candidate-r34` = head `ea2645d`，托管 CI 50560490030 / v2-seal 50560490015 成功；VERDICT-70 审核 D1/D2 两个 P3（P0-1~4 通过、最终不通过维持外部/人类开放项）。
- R35：按 VERDICT-70 D2 补正（DECISION-N 双签 approved）：`restore_state` 校验 backpressure 键必须属于已声明流且失败不污染状态；D1 以 DECISION-N approval_records 勘误（草案指纹 980612ec / 最终已签有效指纹 a58ab59f，历史文件不改）；新增 1 用例、全量 618 passed、unittest 11 OK；历史候选 tag `stable-candidate-r35` = head `53b3e57`，托管 CI 50565299113 / v2-seal 50565299140 成功。
- R36：原子恢复自硬化（DECISION-O 双签 approved + seal）：`Engine`/`BackpressureEngine` 先全量解码并校验所有快照后统一提交 body.state，损坏/缺失快照/非法总线键不部分覆盖状态；新增 2 用例（共 12），全量 620 passed、unittest 11 OK；历史候选 tag `stable-candidate-r36` = head `4109f73`；无外部/人类开放项关闭；P1-E 仍待排期。
- R37：观测账本有界 + `meta.problems` 真实发布/消费（DECISION-P 双签 approved + seal）：`Engine.OBSERVATION_LIMIT=4096` 有界滑动窗口；`MetaBody` 在 ConfigChange 上真实执行校验/装配并向 `meta.problems` 发布 `ProblemEvent`；`TerminalBody` 登记 `problems`；新增 2 用例（共 16）。
- R38/R40：state.fields 声明补齐（DECISION-Q/T 双签 approved + seal）：`src.signal`/`signal_pool` 补齐 `last_base` 与队列等运行期键；`tick_source` 补 `skipped`、`meta.self` 补 `快照/最近事件/异常/被拦配置`、`term.display` 补 `generated/problems`；生成物字节不变，字段契约测试先失败后通过。
- R39：公开生命周期 API（DECISION-R/S 双签 approved + seal）：`Bus.unsubscribe`/`TimerHeap.unregister`/模块级 `remove_body(engine, body_id)`，`workbench.hot_sync` 不再直改引擎私有结构；E5 `Engine` 公共 callable 契约保持，全量 625 passed。
- R41：`test.results` 拓扑闭合（DECISION-U 双签 approved + seal）：`term.display` 订阅 `test.results`，`TerminalBody` 仅登记最近 32 条 `TestResultEvent`、不产出不计算；全量 **627 passed**、unittest 11 OK、R1–R7 全 true、independence 21 决策/13 approved/0 issues；**当前候选 tag `stable-candidate-r41` = head `b3f2070`**；R41 托管 CI/v2-seal 复跑尚未执行（待补）；外部/人类开放项未关闭，P1-E 仍待排期，不构成稳定版放行。

## 2. 人类拒绝 / 回滚步骤

1. 若人类终审拒绝或需回退：以 `seal.lock.json` 与基线锁（`v2/evidence/r24/base-lock-before-r24.json`）为准，恢复冻结层 before 哈希对应提交或磁盘内容；
2. 执行 `V2_BASELINE_LOCK=v2/evidence/r24/base-lock-before-r24.json python3 -X utf8 v2/tools/lock.py verify` 确认 LOCK_OK / PENDING 0；
3. 重跑全量 pytest / unittest / layers / first gate / V10 probe 与托管 CI + v2-seal；
4. 参考 stage4 回滚证据 `v2/evidence/stage4/independent-bootstrap-rollback.json`（rollback_ok=true、回滚后树一致、engine_participates=false）执行配置级回滚演练；不得手改 `seal.lock.json`。
