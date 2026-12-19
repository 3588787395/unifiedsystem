# DECISION-B 重写版草案（可签字件 · **未登记 · 未签批 · 待人类裁定**）

> 对应 VERDICT-38 十六轮最低交付清单第 2 项：「可签字的重写版 DECISION 草案」。
> 本件为**实现侧备料**：按 §10.2 / raw/48 的实测值重写 DECISION-B 的 before/after/回退，
> 使「A/B/C 的 before/after/回退不可复核」向可复核靠拢。**不登记**入 `locks/decisions/`、
> **不改** `locks/seal.lock.json`、**不改** DECISION JSON 原件、**不重封**。登记与签批属人类侧。

## 0. 前提与口径
- 原 DECISION-B（`v2/locks/decisions/DECISION-B-ui-forced-visualization.json`）的
  **5 个 after 值为 stale**：不在盘、非 HEAD、不在可达历史；但**仍存于 git 对象库的不可达
  （dangling）blobs**，可 `git cat-file <oid>` 取回，取回复算 sha256 与声明逐位一致（raw/48，p18：5/5）。
- 口径：**NOT-IN-REACHABLE（不在任何可达提交/可达对象）≠ 不存在**。stale 值是可恢复的历史版本，
  不是凭空捏造。本草案按实测值重写，消除 stale。
- 回退：原 `rollback.method` 写「`git revert <本变更提交>`」，但仓库无对应单独提交
  （A/B/C 文件在同一工作树改动中，raw/10/11：46 files changed 未提交）→ **`git revert` 不可照字执行**。
  本草案改为以实测 before 值为回退目标、由新 DECISION 执行。

## 1. 变更作者 / 审批（待人类填）
- 作者（author）：**（待人类填；不得为审批人之一）**
- 审批人（approvers，须恰好 2 人、互不相同、均非作者）：**（待人类填）**
- status：**pending → 待人类签批后置 approved**

## 2. changed_files（B 授权改动，9 文件；in-seal 6 + out-of-seal 3）
1. `v2/engine/timer.py`
2. `v2/meta/canvas.py`
3. `v2/meta/meta_body.py`
4. `v2/terminal/server.py`
5. `v2/terminal/static/index.html`
6. `v2/terminal/static/terminal.js`
7. `v2/cli.py`（out-of-seal）
8. `v2/runtime/spawn.py`（out-of-seal）
9. `v2/config/bodies/term.display/body.yaml`（out-of-seal）

## 3. sha256_before（实测；锁/HEAD 值，raw/13、§10.2）
| 文件 | 实测 before（锁/HEAD，12-hex） |
|---|---|
| `v2/engine/timer.py` | `8fdc706aec1a` |
| `v2/meta/canvas.py` | `9b7eca2007dc` |
| `v2/meta/meta_body.py` | `e65da6e83c13` |
| `v2/terminal/server.py` | `5fb7d8a738e8` |
| `v2/terminal/static/index.html` | `7fa3344e6b39` |
| `v2/terminal/static/terminal.js` | `53942abffe61` |
| `v2/cli.py`（out-of-seal） | HEAD `2c74a8aba51d` |
| `v2/runtime/spawn.py`（out-of-seal） | HEAD `6b7de7a1abb3` |
| `v2/config/bodies/term.display/body.yaml`（out-of-seal） | HEAD `468f33c737de` |

> 注：原 DECISION-B 的 `engine/timer.py` before 写 `7a597ec8b6c1`，**与锁/HEAD 不符**，
> 且在全对象库 3550 blobs（含不可达）中 0 命中（raw/26）——属 before 异常，本草案按实测 `8fdc706aec1a` 更正。

## 4. sha256_after（实测；盘值，raw/13、§10.2）—— 取代原 5 个 stale after
| 文件 | 实测 after（盘，12-hex） | 原 DECISION-B 原文 after | 判定 |
|---|---|---|---|
| `v2/engine/timer.py` | `86ea90e31522` | `86ea90e31522` | 一致 |
| `v2/meta/canvas.py` | `e5cb2da08906` | `66ac06592063` | **原文 stale**（不可达 blob oid `2300255a32c6…`，raw/48 可复取） |
| `v2/meta/meta_body.py` | `5c3a876c239d` | `72c7cb3e4e28` | **原文 stale**（不可达 blob oid `a05b65a6fb05…`，raw/48 可复取） |
| `v2/terminal/server.py` | `938b72bb17ee` | `938b72bb17ee` | 一致 |
| `v2/terminal/static/index.html` | `9fac866abc49` | `3199146d7e01` | **原文 stale**（不可达 blob oid `44ef40f3bee2…`，raw/48 可复取） |
| `v2/terminal/static/terminal.js` | `111d7f9b1eb5` | `5cfd5af1a948` | **原文 stale**（不可达 blob oid `f53ceaf8f814…`，raw/48 可复取） |
| `v2/cli.py`（out-of-seal） | `c521657a96a3` | `c521657a96a3` | 一致 |
| `v2/runtime/spawn.py`（out-of-seal） | `cca57182e03a` | `cca57182e03a` | 一致 |
| `v2/config/bodies/term.display/body.yaml`（out-of-seal） | `8da88a02da44` | `2c4419b14296` | **原文 stale**（不可达 blob oid `b6a692710bf6…`，raw/48 可复取） |

> 本草案把 5 个 stale after 按**当前盘值**重写（盘值即变更后的最终内容）。
> 若人类裁定以「不可达 blobs 为回退目标」，则回退时以 §5 的 blob oid 取回原 stale 版本。

## 5. 回退（rollback）
- **方法**：由新 DECISION + 重封执行；**不**照字 `git revert`（无单独提交）。
- **回退目标（实测 before 值，见 §3）**：把上表 9 文件按 §3 的 before 值还原。
- **不可达 blobs 回退选项（供人类裁定）**：5 个 stale after 对应 5 个不可达 blob，可
  `git cat-file <oid>` 取回（raw/48，p18，5/5 命中、逐位一致）：
  - canvas.py → oid `2300255a32c6d60d9daa855ce4cd3af2878ca410`（10627 B，内容 sha256 `66ac06592063…`）
  - meta_body.py → oid `a05b65a6fb0583fc2ccad42ff304cf329c529f08`（17610 B，内容 sha256 `72c7cb3e4e28…`）
  - index.html → oid `44ef40f3bee271673ad5a1ea1c070d7922d0d004`（2466 B，内容 sha256 `3199146d7e01…`）
  - terminal.js → oid `f53ceaf8f814c10443fe48f943f74ad0067e42fa`（13543 B，内容 sha256 `5cfd5af1a948…`）
  - term.display body.yaml → oid `b6a692710bf60388a60345ff4f25e68988af968f`（1305 B，内容 sha256 `2c4419b14296…`）
  **是否以这些 blobs 为回退目标，由人类裁定。**
- **回退后果**：UI 强制可视化 / 六条运行时异常可视化回退至变更前；冻结层 6 文件回到 before 值；
  out-of-seal 3 文件回到 HEAD 值。重封后 `lock.py status` / `verify` 需重验。

## 6. 验收标准（签批后）
1. 本草案经人类签批（2 审批人、非作者）后，替换原 DECISION-B 的 before/after/回退；
2. 登记入 `locks/decisions/` 并按 §10.5 处理路径重封（配合修复版 lock.py，见第 4 项 raw/47）；
3. 重封后 `v2/tools/lock.py status` 与 `verify` 对 B 授权文件逐条匹配；
4. 重写后的哈希可被 `check_decision_covers` 复核，无 stale 残留。

## 7. 不能宣称（签批后仍不能）
- 签批本草案**不等于**关闭 §10.1 第 2 项全部（C 的 4 个 stale before、14 份 body.yaml、
  3 份测试、GATE-STATUS 仍需各自处理）；
- 签批本草案**不等于**关闭第 7 项文档偏离裁定、第 3 项引擎许可、第 4 项其余治理工具缺陷；
- 本草案**未登记、未重封**前，不得宣称锁已转绿（当前仍 exit 1 / 8 MISMATCH）。

---
*本草案为十六轮实现侧备料；登记、签批、重封均待人类指令。*
