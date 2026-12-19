# 盲测输入与规格摘录（发给外部参照方的最小集合）

- `inputs.json`：13 体 T2-8 输入事件 + 补充场景 B（delay_feedback.b / signal_pool.b）输入事件；只含事件，不含期望/实际输出。
- `specs.json`：`v2/config/bodies/*/body.yaml` 的行为规格声明摘录（params/state/subscribe/produce/timer/children/behavior），不含算子/生成代码。
- `derivability.json`：每体可推导级别（exact / partial / invariant_only）。
- 配合 `v2/specs/numeric-behavior-spec.md` 与 `v2/evidence/p2-e/external-ref/FORMULA-SPEC-GAPS.md` 使用。
- 禁止附带：`v2/resources/operators.py`、`v2/resources/codegen_templates.py`、`v2/meta/codegen.py`、`v2/artifacts/*.generated.py`、`v2/evidence/p2-e/second-oracle/`、任何 expected/actual/golden 文件。
