# 外部向量交付格式说明

主格式见 `../external-vectors.schema.json`；验证器 `../verify_external_vectors.py`。

- `path` 为你对 13 体标准输入运行得到的轨迹 JSON（`traces[body]`）的点分隔路径，例如 `steps.19.outputs.0.payload.ma20`、`steps.0.state.cursor`。
- 支持操作：`eq`（精确相等，bool 与 int 不混淆）、`approx`（数值容差，默认 1e-6）、`len_eq`、`contains`、`exists`。
- `bodies` 可按体提交多条 checks；每个 check 必须有唯一 `id`。
- 请勿提交占位值；若某公式/字段规格不明确，请先在外部报告/issue 中列明，而不是猜测回填。
