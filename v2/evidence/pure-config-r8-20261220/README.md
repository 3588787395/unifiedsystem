# R8 整改证据包（2026-12-20）

对应 VERDICT-52 P0/P1 清单：

| 项 | 结果 | 证据 |
|---|---|---|
| G4 生成化覆盖 | 12/12 业务体独立生成、0 legacy 回落 | `probe-result-r8.json` → `g4_runtime`、`v2/artifacts/*.generated.py` |
| 严格探针 §13.2 六条 | `pure_config_ready=true`, `blockers=[]` | `probe_pure_config_r8.py` / `probe-result-r8.json` |
| G5 纯配置新增算子六件事 | 全部 true；真实浏览器 15/15 绿 | `probe-result-r8.json` → `g5_pure_config_e2e`；`v2/evidence/stage2/pure-config-rsi14-20261219/` |
| NC-03 信任根 ≤200 行 | 100 行 + 4 测试 | `v2/tools/lock_trust_root.py`、`v2/tests/test_lock_trust_root.py` |
| NC-04 K5/M8 | 八字段+selfTest/describe；复合度软告警 | `v2/tests/test_resource_protocol.py`、`v2/tests/test_k5_soft_warning.py` |
| NC-07 L1–L5/先测后开发 | 5 层全覆盖、0 未分类、留档 JSON/MD | `v2/tools/test_layers_report.py`、`v2/evidence/test-layers/` |
| NC-10 约束总表计数 | 判定为算术错误；99 条与 12 组逐项一致 | `v2/tests/test_constraint_table_count.py`、`v2/docs/2-约束总表.md` |
| NC-05 A1–A6 | 状态机/变更记录/回滚/migration 拒绝恢复/哈希链审计 | `v2/evolution.py`、`v2/tests/test_evolution_lifecycle.py` |
| P0 设计器骨架 | 8 槽表单/自由拓扑/state 向导/发布/回滚/审计 API+UI 按钮 | `v2/workbench.py`、`v2/terminal/server.py`、`v2/tests/test_designer_api.py` |
| 全量回归 | 见 `pytest-r8.log` | 515 passed（102.76s） |
| 行数预算 | engine 332 / meta 629 ≤660 / seed 157 / formation 286 / body_form 104 / stub 27 | `loc-r8.log` |

**未宣称完成**：完整 H1–H25 25/25、WB v2.0 14/14 走查录屏、阶段 3 T3-1..15、阶段 4 B1–B4/B6 尚未完成；锁 mismatch 11、审批 pending、未 seal 仍为程序事实，未伪造审批。
