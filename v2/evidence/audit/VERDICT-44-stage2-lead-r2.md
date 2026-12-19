# VERDICT-44 · 阶段 2 lead r2 复核裁决（2026-12-18，非人类验收）

> 本文件位于 VERDICT-42 结论位的当前复核裁决；VERDICT-42/43 原件不改，保留历史。

## 结论
**阶段 2：不通过 / 未验收 / 暂扣。**

理由（机器输出为准，证据目录 `v2/evidence/stage2/lead-20261218-r2/`）：
1. **治理门禁未闭合**：`lock.py status` → **exit 1 / 7 MISMATCH**（`meta/assemble.py`、`meta/canvas.py`、`meta/meta_body.py`、`seal/formation.py`、`terminal/server.py`、`terminal/static/index.html`、`terminal/static/terminal.js`）；性质为**磁盘已改而锁未重封**（`seal.lock.json` 仍 2318 B / sha256 `6c42de22…`）。无人类审批（`approvers=[]`），未造锁，`seal.lock.json` 未改。
2. 新增 `DECISION-H-stage2-current-consolidated.json`（pending，60 files，approvers=[]）覆盖当前全部待封存字节；A/H 须人类审批后才可执行 seal。禁止伪造审批人。

## 本轮已关闭的实现缺口（有证据）
- **meta.self 真实生成产物**：`v2/meta/meta_body.py` 的 `render_artifact/emit_artifacts/_generated` 生成 14 体产物字节；`v2/pipeline.py` 已无 `// generator: meta.self` 字面量，只落盘元统一体输出；ConfigChange 事件 14/14 artifact 与磁盘一致（`09-meta-generation.log`）。
- **T2-8「手写 vs 生成」字节一致**：`v2/tools/t28_compare.py` 手写参考编码器（只读 YAML，不 import meta/pipeline/seal）与元统一体生成产物 14/14 逐字节一致，6/6 变异识别（`05-t28-compare.log`，exit 0）。
- **S9 背压**：13 tests，语义矩阵强=14。
- **ST2 六体命名**：六名齐备，`cli.py check` ok=true / operator_layer checked=14。
- **引擎零改动 PASS**：`git diff HEAD -- v2/engine` 为空；status 差异不含 engine。
- **元统一体 diff=0 PASS**：生成 14 体前后 meta 7 文件 sha256 diff=[]（`10-meta-diff-zero.log`）。
- **全量 pytest 478 passed**（`11-pytest-full.log`）；删除检验 13 passed；故意违规 117 passed；loc 全 OK。

## 待人类完成后才可改判的事项
1. 人类审批 A + H（两名互异、非作者审批人），执行 `python3 v2/tools/lock.py seal --decision A-form-bit-order --decision H-stage2-current-consolidated`。
2. 重封后重跑 `lock.py status`（期望 exit 0）、`lock.py pending`、全量 pytest、故意违规测试。
3. 在上述完成前，维持「不通过 / 未验收 / 暂扣」。
