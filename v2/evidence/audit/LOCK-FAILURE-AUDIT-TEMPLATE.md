# 锁校验失败审计记录模板（R50 P1-5 / 金句 #59–#60）

> 用语纪律：不得只写“锁红”，不得直接写成“阶段 0 失败 / 实现违规 / 锁坏了”。必须给出以下三件事。

- 时间 / 操作者：
- 命令：`python3 v2/tools/lock.py status --json`
- `exit_code`：`0 | 1 | 2`
- 差异文件：`diff_files` 原样列表（或 `[]`）
- 原因分类（二选一 + 特殊流程态）：
  - `disk_changed_lock_not_resealed` = 磁盘已改而锁未重封（待封存/待复验）
  - `lock_resealed_without_approval` = 锁已重封但改动无审批单（治理拦截）
  - `pending_approval` = 锁一致但存在待审批项（流程态，不是锁坏）
  - `baseline_missing` = 缺少外部可信基线 fail-closed
  - `ok` = 锁一致且无待审批
- 处置动作（三选一并附证据）：`补审批单 + seal` / `按审批单重封` / `还原未批改动`
- 处置前后 `v2/locks/seal.lock.json` sha256：`before=…` → `after=…`
- 复验：`python3 v2/tools/lock.py status --json` → `exit_code=0, reason_class=ok`
- 原始输出留档路径 / sha256：
