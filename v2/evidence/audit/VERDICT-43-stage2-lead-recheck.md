# VERDICT-43 · 阶段 2 复核裁决（lead 实施侧，2026-12-18，最终轮）

> 替换 `VERDICT-42-stage2-spec-gate.md` 的当前生效结论位；VERDICT-42 及历史件不改。非人类验收。

## 结论
**阶段 2：不通过 / 未验收 / 暂扣。**

依据（实测，详见 `v2/evidence/stage2/lead-20261218/REPORT.md`）：
1. **无人审批，未造锁**：`lock.py status` **exit 1**；差异 7 个（meta/assemble.py、meta/canvas.py、meta/meta_body.py、seal/formation.py、terminal/server.py、terminal/static/index.html、terminal/static/terminal.js）；性质「磁盘已改而锁未重封」（`seal.lock.json` 未变，sha256 `6c42de22…`）。A/C/D/E/F/G 全 pending、`approvers=[]`。
2. **meta.self 产物生成缺口仍在**：`pipeline.py` 仍写死 generator 头；meta.self 运行时不产出 artifact payload。本轮仅证明「产物 vs 再生成」字节一致，不证明「由元统一体生成」。
3. **T2-8 字面口径未定**：只落地「元统一体产物 vs 再生成」14/14 字节一致 + 6/6 分辨力；「手写 vs 生成」与禁止手写条款冲突，未造手写对照体。

## 本轮已关闭/转绿
- **引擎零改动 PASS**：S9 移至 `v2/runtime/backpressure.py` 运行时子类（E5 流替换）；`git diff HEAD -- v2/engine` 为空；engine 332 行（loc OK）；`lock.py status` 差异不再含任何 engine 文件。
- **S9 实现**：13 条测试通过；语义矩阵 S9 强=14。
- **lock.py 修复**：七组外哈希/规范化/多单并集；8 条新测试；治理/锁 82 passed。
- **ST2 六体命名**：`tick_source`/`factor_calc` 落地，六名齐备；cli check exit 0。
- **T2-8 工具**：t28_compare 14/14 字节一致、6/6 变异识别。
- **meta diff=0**：本轮 meta 与上传基线 diff=0；运行链不写 meta。
- **全量 pytest 474 passed**；删除检验 13 passed；故意违规 117 passed。

## 审批与重封建议（人类执行）
- 建议批准：A（core/protocol.py）、C（模块开关等）、D（S9 运行时实现）、E（lock/T2-8/命名）、F（B/C 七组外文件当前哈希）、G（terminal/server.py 单列）。
- B 单因 `engine/timer.py` 已回退锁基线而 stale，**不建议批准**；其余 stale 文件由 C/D/F 当前哈希覆盖。
- 批准后由 lead 执行：
  `python v2/tools/lock.py seal --decision A-form-bit-order --decision C-module-switch-compile-elimination-syncviz --decision D-s9-backpressure --decision E-lock-tooling-t28-naming --decision F-restated-hashes-for-b-c-outside-files --decision G-terminal-server-carveout`
- 重封后必须重跑：`lock.py status`（期望 exit 0）、`lock.py pending`、全量 pytest、故意违规测试。
