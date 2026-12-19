# DECISION-C 重写版草案（可签字件 · **未登记 · 未签批 · 待人类裁定**）

> 对应 VERDICT-38 十六轮最低交付清单第 2 项：「可签字的重写版 DECISION 草案」。
> 本件为**实现侧备料**：按 §10.2 / raw/48 的实测值重写 DECISION-C 的 before/after/回退。
> **不登记**入 `locks/decisions/`、**不改** `locks/seal.lock.json`、**不改** DECISION JSON 原件、**不重封**。

## 0. 前提与口径
- 原 DECISION-C（`v2/locks/decisions/DECISION-C-module-switch-syncviz.json`）的
  **4 个 before 值为 stale**：`meta_body.py` / `canvas.py` / `index.html` / `terminal.js`，
  与 B 的 4 个 stale after **同值**（同批不可达 blobs）；不在盘、非当前、不在可达历史，
  但可 `git cat-file <oid>` 取回，取回复算 sha256 与声明逐位一致（raw/48，p18：4/4）。
- C 的 **6 个 after 值全部与盘一致**（§10.2）：assemble/meta_body/canvas/formation/index/terminal.js。
- 回退：原 `rollback.method` 写「`git revert <本变更提交>`」，但仓库无对应单独提交
  （A/B/C 文件在同一工作树改动中，raw/10/11）→ **`git revert` 不可照字执行**。
  本草案改为以实测 before 值为回退目标、由新 DECISION 执行。

## 1. 变更作者 / 审批（待人类填）
- 作者（author）：**（待人类填；不得为审批人之一）**
- 审批人（approvers，须恰好 2 人、互不相同、均非作者）：**（待人类填）**
- status：**pending → 待人类签批后置 approved**

## 2. sha256_before（实测，更正 4 个 stale before）—— in-seal 6 文件
| 文件 | 实测 before（锁/HEAD，12-hex） | 原 DECISION-C 原文 before | 判定 |
|---|---|---|---|
| `v2/meta/assemble.py` | `5a04f3ce5c72` | `5a04f3ce5c72` | 一致 |
| `v2/meta/meta_body.py` | `e65da6e83c13` | `72c7cb3e4e28` | **原文 stale**（不可达 blob oid `a05b65a6fb05…`，raw/48 可复取） |
| `v2/meta/canvas.py` | `9b7eca2007dc` | `66ac06592063` | **原文 stale**（不可达 blob oid `2300255a32c6…`，raw/48 可复取） |
| `v2/seal/formation.py` | `19ecfc8b0f25` | `19ecfc8b0f25` | 一致 |
| `v2/terminal/static/index.html` | `7fa3344e6b39` | `3199146d7e01` | **原文 stale**（不可达 blob oid `44ef40f3bee2…`，raw/48 可复取） |
| `v2/terminal/static/terminal.js` | `53942abffe61` | `5cfd5af1a948` | **原文 stale**（不可达 blob oid `f53ceaf8f814…`，raw/48 可复取） |

> 不可达 blob oid 与内容 sha256 全文见 §10.2 / raw/48；取回方法 `git cat-file <oid>`。

## 3. sha256_after（实测；盘值，§10.2）—— in-seal 6 文件全部一致
| 文件 | 实测 after（盘，12-hex） | 原文 after | 判定 |
|---|---|---|---|
| `v2/meta/assemble.py` | `6810843a9952` | `6810843a9952` | 一致 |
| `v2/meta/meta_body.py` | `5c3a876c239d` | `5c3a876c239d` | 一致 |
| `v2/meta/canvas.py` | `e5cb2da08906` | `e5cb2da08906` | 一致 |
| `v2/seal/formation.py` | `069722481b6f` | `069722481b6f` | 一致 |
| `v2/terminal/static/index.html` | `9fac866abc49` | `9fac866abc49` | 一致 |
| `v2/terminal/static/terminal.js` | `111d7f9b1eb5` | `111d7f9b1eb5` | 一致 |

## 4. out-of-seal 部分（14 body.yaml + 3 测试 + 1 描述项 + GATE-STATUS.md）—— 无 DECISION 版本记录
- **14 份 `v2/config/bodies/*/body.yaml`（各增 modules）**：原文无 before/after 键；
  实测盘值见 §10.2（raw/13 L60–73）。5 份有旧 HEAD（calc.ma20 `464ec440d17c`、meta.self `80637527ab26`、
  sink.factor `6d3fdb3501b7`、src.bars `1fbc511f56c1`、term.display `468f33c737de`），9 份 NO_HEAD。
  **需人类裁定**：以实测盘值为 after 记入；before 需人工裁定（无旧版本者只能按当前盘值登记）。
- **3 份新测试**（`test_module_switch.py` / `test_compile_elimination.py` / `test_gate_switch_viz.py`）：
  NO_HEAD，属新增文件，无 before 值；按新增登记。
- **1 描述项**（`tests/test_stage2_delay_feedback.py` DESC：meta_keys 增 modules）：描述项，无哈希。
- **`evidence/stage2/GATE-STATUS.md`**：NO_HEAD，seal=OUT，无 before/after；按 out-of-seal 处理。

## 5. 回退（rollback）
- **方法**：由新 DECISION + 重封执行；**不**照字 `git revert`（无单独提交）。
- **回退目标（实测 before 值，见 §2）**：6 in-seal 文件按 §2 before 还原；
  14 份 body.yaml 去掉 modules 块（before 由人类裁定，无旧版本者按实测盘值/重写为准）；
  移除 3 份新测试；GATE-STATUS.md 按 out-of-seal 回退。
- **不可达 blobs 回退选项**：4 个 stale before 同 B 的不可达 blobs（见 B 草案 §5，raw/48），
  **是否以之为回退目标，由人类裁定**。
- **回退后果**：模块开关编译期消除 / 纯容器 S12 消除 / 闸门开关同步可视化回退至变更前。

## 6. 验收标准（签批后）
1. 本草案经人类签批（2 审批人、非作者）后，替换原 DECISION-C 的 before/after/回退；
2. 登记入 `locks/decisions/` 并按 §10.5 处理路径重封（配合修复版 lock.py，见第 4 项 raw/47）；
3. 重封后 `v2/tools/lock.py status` 与 `verify` 对 C 授权文件逐条匹配；
4. 重写后的哈希可被 `check_decision_covers` 复核，无 stale 残留。

## 7. 不能宣称
- 签批本草案**不等于**关闭 §10.1 第 2 项全部（B 侧 stale after、14 份 body.yaml 的
  无版本记录、3 项测试 / 描述项 / GATE-STATUS 仍各自需处理）；
- 签批本草案**不等于**关闭第 7 项文档偏离裁定、第 3 项引擎许可、第 4 项其余治理工具缺陷；
- 本草案**未登记、未重封**前，不得宣称锁已转绿（当前仍 exit 1 / 8 MISMATCH）。

---
*本草案为十六轮实现侧备料；登记、签批、重封均待人类指令。*