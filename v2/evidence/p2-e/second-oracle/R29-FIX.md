# R29 修复记录：dashboard_view 零事件占位格的 source

- 背景：VERDICT-64 保留 P2-e G4 —— `dashboard_view` 在零事件时 `fresh()` 创建的 7 个 pad 占位格 `source=''`，未被独立核对。
- 修复（非冻结层资源，不改 engine/核心）：`v2/resources/codegen_templates.py` 的 `dashboard_view` 模板新增 `pad_sources` 映射，`fresh()` 占位格直接带对应产出者 id；`v2/resources/operators.py` legacy `_fresh()` 同步同语义；重跑 `v2/cli.py apply` 重生成 artifacts。
- 独立核对：`v2/tests/test_dashboard_view.py::test_view_does_not_rewrite_upstream_payload` 显式断言 7 个占位格（无论 seen 是否为 0）的 source 分别为 `factor_calc/signal_pool/materializer/src.signal/factor.perf/delay_feedback/exec.order`；第二语义 oracle 重跑 13/13 一致、0 语义偏差，`dashboard_view` 93/93 hard。
- 跨环境确定性：run1/run2/clean env envc 归一化 trace+sink 哈希均为 `8de13ac4dc24a1b766d45dd9f3b551da067cc421052f929c9b8fdd216cc43e3b`，三者一致；sink sha 仍为 `1e9302fe…f07439f`。
- golden 更新：`golden-vectors.json` 仅更新 `dashboard_view.generated.py`（sha256 a5098782…b9880f，3955 B）；`independent_oracle.py` ok=true、mutation_detected=true；T2-8 13/13 matched、exact_state=13。
