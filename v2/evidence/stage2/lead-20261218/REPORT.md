# 阶段 2 · v2 规范复核证据（lead，2026-12-18 最终轮）

- 工作树：`/home/user/Doubao/chats/38461119290187010/unifiedsystem`；HEAD `84d8786d`；Linux 云主机
- 所有结论附命令/cwd/时间戳/exit/原始输出于本目录 `*.log`
- 本轮按 v2 规范 §10 要求，把 S9 移出冻结 `engine/`，恢复引擎零改动

## 1. 本轮最终改动
1. **lock.py**（`v2/tools/lock.py` + `tests/test_lock_outside_files.py` 8 tests）
   - 七组外文件按磁盘字节校验；`changed_files` 规范化注释/反斜杠/`v2/` 前缀/glob；`seal` 支持多 `--decision` 并集覆盖。
2. **S9 背压（不修改冻结 engine）**
   - 新增 `v2/runtime/backpressure.py`：`BackpressureStream/Bus/Engine`、`ObservableTimerHeap` 子类实现 S9 语义与快照入树。
   - `v2/runtime/spawn.py` 改用上述运行时子类；`engine/bus.py`、`engine/engine.py`、`engine/timer.py` **已回退到冻结锁基线**。
   - 13 条 S9 测试通过；`git diff HEAD -- v2/engine` 为空；`loc` engine 332 行。
3. **ST2 六体命名**：`src.bars→tick_source`、`calc.ma20→factor_calc`，config/config-unfolded/引用/artifacts 同步；六体齐备，`cli.py check` ok=true / operator_layer checked=14。
4. **T2-8**：`v2/tools/t28_compare.py`：元统一体产物 vs 再生成 14/14 逐字节一致、hash 自洽 14/14、6 类变异全识别；3 tests。
5. **meta diff=0**：本轮未改 `v2/meta`（与上传 zip 基线 7 文件逐文件 sha256 diff=0，`15-meta-vs-uploaded-zip.log`）；测试断言运行链不写 meta。
6. **审批单（全部 pending，approvers=[]，未自批）**
   - D-s9-backpressure：4 files（runtime/backpressure.py、runtime/spawn.py、test_backpressure_s9.py、test_dashboard_view.py）4/4 匹配。
   - E-lock-tooling-t28-naming：29 files 29/29 匹配。
   - F-restated-hashes-for-b-c-outside-files：15 files 15/15 匹配（覆盖 B/C 七组外 stale/missing）。
   - G-terminal-server-carveout：1 file（terminal/server.py）1/1 匹配（因 B 已 stale，B 不应批准）。
   - A pending（1/1 匹配）；B pending 但已 8 stale（含已回退的 engine/timer.py），**不建议批准**；C pending（7 match / 18 missing_decl，由 F 覆盖）。

## 2. 用锁校验（三件事）
- `python3 v2/tools/lock.py status` → **exit 1**
- 差异 7 个：`meta/assemble.py`、`meta/canvas.py`、`meta/meta_body.py`、`seal/formation.py`、`terminal/server.py`、`terminal/static/index.html`、`terminal/static/terminal.js`
- 性质：**「磁盘已改而锁未重封」**（`seal.lock.json` 仍 2318 B / sha256 `6c42de22…`，与上传基线一致；seal 被拒 exit 1）
- `lock.py pending` → exit 0（登记表仍是 A/B/C 三项；D/E/F/G 为 pending 决策文件，未写 PENDING-APPROVALS.json）

## 3. 六项硬门禁 + 全量测试
| 项 | 结果 | 证据 |
|---|---|---|
| 全量 pytest | **474 passed**，exit 0 | `10-pytest-full.log` |
| 15 语义覆盖矩阵 | 0 命中语义=(无)；S9 强=14、S11 强=5、S12 强=2、S15 强=2 | `06-semantic-matrix.log` |
| 10 场景覆盖矩阵 | 0 命中场景=(无)；SC1–SC10 均非空 | `06-semantic-matrix.log` |
| 删除检验 | 13 passed，exit 0 | `13-delete-pytest.log` |
| **引擎零改动** | **PASS**：`git diff HEAD -- v2/engine` 空；status 不含 engine 文件 | `17-engine-zero-change.log` |
| meta diff=0 | PASS | `15-meta-vs-uploaded-zip.log` |
| T2-8 | 口径内 PASS：14/14 字节一致 + 6/6 分辨力 | `05-t28-compare.log` |
| 故意违规测试 | 117 passed，exit 0 | `14-violation-pytest.log` |
| loc | 全 OK（engine 332/meta 657/seed 157/formation 286/body_form 104/stub 27） | `03-loc.log` |
| cli check | ok=true，rules=[]，operator_layer ok checked=14 | `04-cli-check.log` |

## 4. 仍未关闭（不得宣布通过）
1. **无人类审批 → 未造锁**：A/C/D/E/F/G 全 pending；用锁 exit 1。不得伪造审批人。
2. **meta.self 产物生成缺口仍在**：`pipeline.py` 头行硬编码 `meta.self v1.0.0`；`meta.self` 运行时输出不含 `children/definition/source`，产物写入仍是 `pipeline.generate`。
3. **T2-8 字面「手写 vs 生成」半边**与 A5/E3/P7/R2/R3 手写禁止冲突，只落地「元统一体产物 vs 再生成」合法口径，需规范层确认。
4. **B 单 stale**（engine/timer.py 已按引擎零改动回退；其余 7 个 stale 已被 C/D/F 当前哈希覆盖）；建议撤回/不批准 B，由 C/D/F/G 组合替代。
5. 平台可移植性：`meta/config_loader.py` 使用 `str(relpath)` 在 Windows 生成反斜杠、Linux 生成正斜杠；本轮 artifacts 在 Linux 生成（source 为 `/`）。若回 Windows 需审批修复 meta 层或按平台重新生成。

## 5. 新裁决
`v2/evidence/audit/VERDICT-43-stage2-lead-recheck.md`（替换 VERDICT-42 结论位）：仍为 **不通过 / 未验收 / 暂扣**；引擎零改动门禁已由 FAIL 转为 PASS。
