# R25 修复记录：dashboard_view pads.source 回填

- 偏差来源：第二语义 oracle（`report.json` R24 版本）指出 13 体中唯一语义偏差：`dashboard_view` 的 `pads.<格>.source` 恒为空串，违反 `config/bodies/dashboard_view/body.yaml`「每格带 source（产出者 id）」。
- 修复（非冻结层资源，不改 engine/核心）：`v2/resources/codegen_templates.py` 的 `dashboard_view` 模板在事件信封/载荷未带 subject/body 时，按订阅流回填产出者 id（`factor.ma20→factor_calc`、`pool.signals.drain→signal_pool`、`entity.snapshots→materializer`、`factor.signal→src.signal`、`exec.order→exec.order`、`factor.perf→factor.perf`、`feedback.signal→delay_feedback`）；`v2/resources/operators.py` 的 legacy 基线同步同语义以保持 T2-8 等价；重跑 `v2/cli.py apply` 重生成 artifacts。
- 回归：`t28_behavior_compare.py` 13/13 matched、exact_state=13、discrimination_self_test=true、spec_oracle_ok=true；第二语义 oracle 重跑后 `summary`: `consistent_total=13`、`semantic_deviating=[]`、`supplementary_deviating=[]`、`determinism_all_equal=true`。
- 独立语义边界不变：第二 oracle 仍未读取 legacy/生成器/`golden-vectors.json`；本次仅修复受试实现并重跑对照，不回填 oracle 期望。文档歧义与结构观察仍记录于 `report.json` 与 README §6/§7。
