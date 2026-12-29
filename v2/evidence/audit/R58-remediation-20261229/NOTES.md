# R58 修复轮证据说明（承接 VERDICT-101-r57-final P2 残留可闭环项）

- 审核原件：`v2/evidence/audit/VERDICT-101-r57-final/` 原样入仓，未改写报告或 MANIFEST；`v2/evidence/audit/README.md` 登记 VERDICT-101 与 MANIFEST 动态核验通过（`doc_drift_audit.py --json` → ok=true / issues=[]）。
- P2-1（`envelope.freeze` 并发崩溃）：
  - 复现：并发写线程持续增删同一 800+ key 字典、读线程循环 `freeze(shared)`，旧实现 5/5 出现 `RuntimeError: dictionary changed size during iteration`。
  - 修复：`v2/engine/envelope.py` 冻结前先以 C 层 `dict.copy` / `list.copy` 取原子浅拷贝快照（配 `RLock`），再递归冻结；不再直接迭代共享可变字典。同步更新 `v2/evidence/ci/engine-baseline.json` 的冻结清单哈希与行数（engine_lines 463→473、core_scope_lines 935→953 (raw frozen lines)）；未改 `seal.lock.json`，未伪造审批，稳定版仍 FAIL。
  - 回归：`v2/tests/test_r34_self_hardening.py::test_r58_envelope_freeze_safe_under_concurrent_dict_mutation`（新增 1 条测试，全量 991）。
- P2-1（WB12 持久化断言窗口）：
  - `v2/evidence/h-wb-r119-20261229/walkthrough.py` 将固定 300ms 等待改为轮询 DOM `#observe-overlay` 为 `block` 且 `/api/workbench/layout` 的 `observe_overlay` 为 `True`（100ms ×150 上限 15s），取消勾选同样轮询回读，实测 `poll_attempts` 写入观测详情。
  - 隔离连续两次运行（无并发 pytest）：`r58-rerun/run1/` 与 `r58-rerun/run2/` 均 `H 25/25、WB 14/14、VIZ 4/4、console_errors=[]、page_errors=[]、ok=true、exit_code=0`；根目录保留第二次最终证据/截图/录屏。
- P2-2（V7–V11 前端物理拆分评估）：
  - 范围评估：9 个静态文件被 26 个 Python 测试/工具/历史证据脚本按旧路径引用（含只读历史审核目录与证据 MANIFEST），直接移动会波及历史哈希链、锁基线与多组静态/E2E 测试；按用户“范围过大不得破坏现有功能”的要求，本轮保留原目录并如实设置 `handwritten_ownership.json::frontend.physical_split=false`。
  - 落盘可执行拆分方案与复验入口：`v2/docs/6-前端物理拆分方案.md`；`test_governance.py` 增补断言检查方案文件与 `physical_split=false` 诚实状态。
- P2-3（第二次 clean-clone 复跑）：在 `/tmp/r58_clone` 对源码提交 `a09b9b1` clean clone 并安装 hooks 后按 `reproduce.sh` 复跑，结果：`lock_rc=1`（如实的 LOCK_MISMATCH，98 项，未重封）、unittest 11 OK `rc=0`、layers L1=12/L2=3/L3=30/L4=62/L5=3 unclassified=[]、independence 49/0、external `WAITING_EXTERNAL_INPUT` `rc=0`、V10 median 15.1847/p95 15.7421/max 16.5709ms all_under_limit=true、全量 **991 passed in 403.31s** `pytest_rc=0`、整体 `rc=0`；真实归一化输出已写入 `v2/evidence/stable-review/reproduce-baseline-normalized.txt`（与 R57 旧基线差异仅 pytest 计数 990→991 及进度点），`reproduce-expected.json` 已同步真实 sha/bytes/candidate_commit。
- 边界：阶段 2 锁未启用、`seal.lock.json` 未重封（LOCK_MISMATCH 如实保留）、人类终审空白、外部 G1/G2 `WAITING_EXTERNAL_INPUT`、R58 托管 CI/v2-seal 未跑；不越权、不代签、不宣称稳定版通过。
