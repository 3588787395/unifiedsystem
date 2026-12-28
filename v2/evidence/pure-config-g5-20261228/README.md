# 纯配置 G5 现行可复跑证据（2026-12-28，ARCH-07）

- 探针：`probe_pure_config_g5.py`（可独立复跑：`python3 v2/evidence/pure-config-g5-20261228/probe_pure_config_g5.py`）
- 结果：`probe-result-g5.json`（`pure_config_ready: true`, `blockers: []`, 业务体生成化覆盖 15/15, legacy 回落 0）
- 修复点：旧 R8 探针在 `put_body` 后直接 `hot_sync`，当前流程要求候选经发布向导 `publish_body(审批/门禁)` 后才进入活动配置；本探针改为「put→publish→hot_sync」全链路，删除同样走「delete_body→publish_body→hot_sync」。
- 六件事逐项实证：①生成产物存在；②重生成逐字节一致；③定义测试输出 17 条；④20 条真实 bars 产生 `factor.rsi14` 且体状态 count=20；⑤`engine.snapshot()/restore()` 真实往返（推进到 25 条后恢复回 20 条）；⑥删除 `probe.rsi14` 并发布/热同步后其它体继续运行（`factor_calc` count 20→25）。
- 边界：只读生产源码/配置/产物，全部写入在临时副本；临时副本内的 `approvals` 仅为工作台发布向导的测试夹具审批，不代表阶段 2 锁或人类终审。
- 回归测试：`v2/tests/test_pure_config_workbench.py::test_g5_current_publish_gate_snapshot_and_delete_flow` 固化同口径关键断言。
