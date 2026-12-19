# P2-e G3 · 8 类行为体固定黄金数值向量（R31）

- 目的：补齐 VERDICT-66 中 P2-e G3「8 类非可推导行为体缺黄金数值向量」的数值覆盖。
- 范围：`tick_source`、`exec.order`、`factor.perf`、`src.signal`、`signal_pool`、`dashboard_view`、`materializer`、`test.runner`。
- 方法：`v2/tools/p2e_numeric_golden.py` 中逐项写出硬编码期望字面量（价格序列、qty/position、perf/cum、闭环加权、池生命周期计数、视图 pads/ledger、物化派生量、TestResult 载荷/累计）；受试体为 `v2/artifacts/<id>.generated.py` 的 `build(params)`，不导入 legacy 算子、不读取实际输出回填期望。
- 结果：`golden-report.json`（8/8 actors、31 项断言全通过）；测试 `v2/tests/test_p2e_numeric_golden.py`；先测后开发门禁已登记。
- 边界：本证据只补齐数值黄金向量覆盖；P2-e G1/G2 的“外部第三方独立性/身份冲突”口径不变，不声称外部独立性。
