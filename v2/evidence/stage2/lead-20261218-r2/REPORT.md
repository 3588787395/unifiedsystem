# 阶段 2 · v2 规范实施复核报告（lead，2026-12-18 r2）

- 工作树：`/home/user/Doubao/chats/38461119290187010/unifiedsystem`（Linux 云端）
- HEAD：`84d8786d6f71187d2a5e7789d5ea62717f2774e0`；分支 `main`
- 证据目录：`v2/evidence/stage2/lead-20261218-r2/`（每条命令含 cwd/时间戳/exit code/原始输出）
- 性质：实现侧实施与复核；不修改 VERDICT-42/43、revpack-20261216、seal.lock.json；不伪造审批人

## 1. 本轮新实施（关闭实现缺口）
### 1.1 meta.self 真实生成产物（ST2 退出条件「6 统一体全部由元统一体生成」）
- `v2/meta/meta_body.py`：新增 `artifact_payload()` / `render_artifact()` / `emit_artifacts()`；产物头行 `// generator: {self.id} v{self.version}` 由 MetaBody 实例给出；`_generated()` 在 ConfigChange 时产出每体 `definition/children/source/artifact/hash` 字节。
- `v2/pipeline.py`：移除 `HEADER` 常量与 `// generator: meta.self v1.0.0` 字面量；`artifact_source()/generate()/verify_artifacts()` 委托 `MetaBody.render_artifact()/emit_artifacts()`，pipeline 只把元统一体发出的字节落盘。
- `v2/cli.py`、`v2/tools/t28_compare.py`：把运行时 `runtime["meta"]` 传入生成/校验。
- 证据 `09-meta-generation.log`：`pipeline_has_generator_literal=False`；`meta_body_generator_from_self=True`；ConfigChange 事件产出 14/14 体 artifact 字节与磁盘产物逐字节一致；`META_SELF_GENERATES_ARTIFACTS`，exit 0。
- 新增 `v2/tests/test_meta_generation.py`（3 tests）：pipeline 无头行字面量；改 meta 实例 version 产物 generator 行随之变化；ConfigChange 产出 14 体字节 == 磁盘。

### 1.2 T2-8「手写 vs 生成」字节一致
- `v2/tools/t28_compare.py` 增 `reference_encode()` 手写参考编码器（只读 YAML，不 import v2.meta/v2.pipeline/v2.seal；手写的是测试对照编码器，不是被 A5/E3/P7/R2/R3 禁止的手写 L3/L4 统一体）。
- 比对三列：冻结产物 vs meta.self 再生成 vs 手写参考编码器；6 类字节变异分辨力自检。
- 证据 `05-t28-compare.log` / `t28-report.json`：再生成一致 14/14，手写参考编码器一致 14/14，6/6 变异识别，`T28_BYTES_IDENTICAL`，exit 0。

### 1.3 前序已落地（本轮保持）
- 引擎零改动：`git diff HEAD -- v2/engine` 为空；`lock.py status` 差异无 engine；`06-engine-zero-change.log` exit 0；`03-loc.log` engine 332 / meta 659（≤660）等全 OK。
- S9 背压：`v2/runtime/backpressure.py` 运行时子类 + `test_backpressure_s9.py` 13 tests；`07-semantic-matrix.log` S9 强=14。
- 六体命名：`tick_source`、`factor_calc`、`signal_pool`、`delay_feedback`、`materializer`、`dashboard_view` 全部在配置；`04-cli-check.log` ok=true / rules=[] / operator_layer checked=14，exit 0。
- 元统一体 diff=0：`10-meta-diff-zero.log` 生成 14 体前后 `v2/meta/*.py` 7 文件 sha256 diff=[]，`META_DIFF_0`，exit 0。

## 2. 六项硬门禁 + 测试实测
| 项 | 结果 | 证据 |
|---|---|---|
| 15 语义覆盖 | 0 命中语义=(无)；S1–S15 均非空，S9 强=14 | `07-semantic-matrix.log` |
| 10 场景覆盖 | 0 命中场景=(无)；SC1–SC10 均非空 | `07-semantic-matrix.log` |
| 删除检验 | 13 passed，exit 0 | `12-delete-pytest.log` |
| 引擎零改动 | PASS（git diff 空，无 engine 差异） | `06-engine-zero-change.log` |
| 元统一体 diff=0 | PASS（diff=[]） | `10-meta-diff-zero.log` |
| T2-8 | PASS（14/14 手写参考编码器一致，6/6 分辨力） | `05-t28-compare.log` |
| 故意违规测试 | 117 passed，exit 0 | `13-violation-pytest.log` |
| 全量 pytest | **478 passed**，exit 0 | `11-pytest-full.log` |
| loc | 全 OK（engine 332 / meta 659 / seed 157 / formation 286 / body_form 104 / stub 27） | `03-loc.log` |
| cli check | ok=true，operator_layer ok checked=14 | `04-cli-check.log` |

> 语义/场景矩阵只统计测试 docstring 声称覆盖；逐条断言成立由全量 478 passed 中对应测试支撑，矩阵本身不替代验收。

## 3. 用锁校验（三件事，必须分开写）
- 命令：`python3 v2/tools/lock.py status` → **exit 1**（`01-lock-status.log`，末行 `LOCK_MISMATCH`）
- 差异文件 7 个（均属七组冻结文件）：
  `meta/assemble.py`、`meta/canvas.py`、`meta/meta_body.py`、`seal/formation.py`、`terminal/server.py`、`terminal/static/index.html`、`terminal/static/terminal.js`
- 差异性质：**磁盘已改而锁未重封**。`seal.lock.json` 仍 2318 B / sha256 `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890`，本轮未造锁。
- `python3 v2/tools/lock.py seal` 无审批单 → exit 1（`08-seal-rejected.log`）；`pending` → exit 0，登记表仍列 A/B/C（`02-lock-pending.log`）。
- 新增 `v2/locks/decisions/DECISION-H-stage2-current-consolidated.json`（pending、approvers=[]）：覆盖当前工作树 60 个待封存文件及当前哈希；未自批、未伪造审批人。历史 A/B/C/E/F 内容已随实现演进 stale，不建议批准；D/G 与 H 无冲突。

## 4. 裁定边界（不得越界宣布通过）
- **阶段 2 仍为 不通过 / 未验收 / 暂扣**：无人类审批 → 无合规造锁，用锁校验 exit 1。
- 实现缺口（meta.self 生成、T2-8、S9、命名、引擎零改动、meta diff=0）已在本轮有证据关闭；治理门禁（≥2 非作者人类审批 + `lock.py seal` + 重跑用锁校验/故意违规）未闭合。
- 批准后重封命令示例：
  `python3 v2/tools/lock.py seal --decision A-form-bit-order --decision H-stage2-current-consolidated`（须先由人类将 A/H 的 approvers 填为两名互异非作者审批人并将 status 置 approved；本单不代填）。
