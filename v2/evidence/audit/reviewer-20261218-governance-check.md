# 收口判断 · 审批单哈希/覆盖性核对 与 审批人资格复核（reviewer 独立只读）

- 复核人：reviewer（独立审核侧，AI，非人类）
- 时间：2026-12-18 23:15（+08:00）
- 工作树：`/home/user/Doubao/chats/38461119290187010/unifiedsystem`；HEAD `84d8786d6f71187d2a5e7789d5ea62717f2774e0`
- 方式：只读复核。**未执行 `lock.py seal`**，未写任何锁；未修改任何审批 JSON、`seal.lock.json`、生产实现、VERDICT-42/43/44/45。
- 配套测量日志：`v2/evidence/audit/reviewer-20261218-r2/14-decision-hash-coverage.log`；脚本 `v2/evidence/audit/reviewer-20261218-r2/verify_decisions.py`。

---

## 一、审批单哈希与覆盖性核对（只读实测）

### 1.1 DECISION-H-stage2-current-consolidated.json（60 文件）

- `changed_files`：**60**；`sha256_after`：**60**。
- 一一对应：changed_files 缺 after 哈希 = **[]**；after 哈希键不在 changed_files = **[]**（路径基准差异已按 `lock.py:_normalise_path` 归一化：去 `v2/` 前缀）。
- 磁盘哈希核对：**60/60 一致**；磁盘缺失 = **[]**；哈希不一致 = **[]**。

| 项 | 数量 | 结果 |
|---|---|---|
| changed_files ↔ sha256_after 对应 | 60 ↔ 60 | 一一对应，无多余/缺失 |
| 磁盘 sha256 == 声明 after 哈希 | 60 | 全部一致 |
| 磁盘缺失文件 | 0 | — |
| 哈希不一致 | 0 | 无 |

### 1.2 DECISION-A-form-bit-order.json（1 文件）

- `changed_files`：**1**（`v2/core/protocol.py`）；`sha256_after`：**1**。
- 磁盘 sha256 = `02c3231e3b15f571d4c5cd9b0b42a54a465807874a390e192d5fc3b319ee441b`；A 声明值同上；**一致**。

### 1.3 A+H 并集覆盖性（对照 `lock.py:_covers_multi` / `check_decision_covers` 逻辑）

当前用锁校验 `lock.py status` 的冻结组差异（touched，相对 `v2/`）共 7 项：

| 冻结组差异文件 | 被 H 覆盖 | H 声明哈希 == 磁盘 |
|---|---|---|
| `meta/assemble.py` | 是 | 是 |
| `meta/canvas.py` | 是 | 是 |
| `meta/meta_body.py` | 是 | 是 |
| `seal/formation.py` | 是 | 是 |
| `terminal/server.py` | 是 | 是 |
| `terminal/static/index.html` | 是 | 是 |
| `terminal/static/terminal.js` | 是 | 是 |

- **覆盖性结论**：当前 7 项冻结组变更全部被 **H 单**覆盖；A 单仅覆盖历史 `core/protocol.py`（该文件当前磁盘 == 锁登记，不在本次 touched 集）。A+H 并集覆盖当前 touched 集，且 7 项声明哈希与磁盘一致；**机器覆盖与哈希校验在「若单子已 approved」的前提下可通过**。
- 非冻结组变更（209 项，含证据/历史/配置/产物/测试/工具等）不在 `lock.py` seal 强制范围（seal 只校验 FROZEN 七组）；其中 `v2/evidence/**`、`v2/locks/decisions/**` 等为历史/治理记录，不参与引擎/冻结层门禁判定。
- 备注：H 单 `sha256_before` 为空（60 键全在 after），属记录口径，不影响 seal 的 after 哈希比对。

---

## 二、审批人资格：审核工程师（AI）能否作为两名互异非作者审批人之一

### 2.1 规范原文核对

| 出处 | 原文要点 | 含义 |
|---|---|---|
| `docs/deepseek_txt_20261212_379502.txt` L318（Y4） | 「演化**必须人审**：高风险变更（8 字段/协议/引擎）需 **≥2 人**审批；中风险（元统一体）需 ≥1 人；低风险（配置）自动。」 | 要求「人审」「≥2 人」；「人」指人类 |
| `v2/docs/2-约束总表.md` A4 | 「高风险变更（8 不变量/协议/引擎/CI 规则）**≥2 人**审批；中风险（元统一体实现）≥1 人；低风险（资源/配置）自动」（v14.0 §2.6、v22.0 Y4） | 同上，按风险分级人数 |
| `v2/docs/2-约束总表.md` G6 | 「结界代码上锁：进 CI 白名单、预提交钩子拒绝改动、改动需 ≥2 人审批；**AI 只有配置写权限**」（v23.0 §5、v14.0） | AI 权限被限定在配置写，不具冻结/结界层审批权 |
| `v2/docs/2-约束总表.md` A3 | 「AI 只能操作定义（BodySpec/资源/模板），不能改产物、不能改元统一体/引擎/8 不变量、不能绕过校验发布」 | AI 不得绕过校验发布 |
| `v2/spec.md` L108（CI R6） | 「有效审批单（**≥2 人**、互异、非作者）→ `lock.py seal` 重封 → 重跑故意违规测试」 | 审批单有效要件：≥2 人、互异、非作者 |
| `v2/spec.md` §10 规则 4 | 「任何人（含 AI）不得用『重算哈希写锁』绕过；锁的变化必须对应一张 approved 审批单（R20）」 | AI 不得绕过门禁 |
| DECISION-A `approval_note` | 「文档要求 ≥2 人审批且必须人审（v14.0 §2.6、v22.0 Y4）。实现者不得自批。当前可计数的非作者人类审批人不足 2 人，无法闭合。」 | 单子自身认定必须人审 |
| DECISION-H `approval_note` | 「**≥2 名非作者人类审批人**；approvers 留空。」 | 单子自身认定必须人类审批人 |

### 2.2 机器门禁与规范要求的差别（必须区分）

`v2/tools/lock.py:_decision_problems`（L103–120）只做机器校验：`approvers` 恰好 2 个、互不相同、`author` 不在其中；**它不校验审批人是否为人类**。即：填入两个互异字符串（即使其中一个是 AI 身份）可通过该函数的字符串检查，但这不等于满足规范 Y4/A4/G6 的「人审 / ≥2 人」要求。机器门禁是必要不充分条件。

### 2.3 结论

**不同意以「审核工程师」（AI，非人类）作为两名互异非作者审批人之一。**

依据：
1. Y4/A4/G6 明文要求「人审 / ≥2 人审批」，G6 进一步限定「AI 只有配置写权限」；AI 不具备冻结层/结界层的审批资格。
2. A3 禁止 AI 绕过校验发布；以 AI 身份填入 approvers 并置 approved，等于把非人类计入「人审」，属冒充人类审批、伪造审批记录，违反规范与交接禁令（不伪造审批人、不代签）。
3. 两张单子的 `approval_note` 均明确要求「人类审批人 / 必须人审」。
4. `lock.py` 字符串级校验通过 ≠ 规范人审满足；不能用机器检查的弱口径覆盖规范口径。

**本次复核未做任何审批写入**：未修改 A–H 任一 JSON 的 `approvers`/`status`，未把任何单子置 approved，未执行 seal。

---

## 三、实现侧与治理侧状态（承接 VERDICT-45，不重复实测）

- 实现/规范符合性：见 `VERDICT-45-stage2-independent-review.md`，ST2 六项退出硬门禁本轮独立复跑均有证据支持（T2-8 字面口径保留项除外）。
- 治理状态：仍未闭合。`lock.py status` exit 1 / 7 处磁盘—锁未同步（性质：磁盘已改而锁未重封，非造假/锁坏）；`seal.lock.json` 未变（2318 B / sha256 `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890`）；8 张审批单全部 `status=pending`、`approvers=[]`、`author=lead`。

---

## 四、需用户（人类）完成的最小动作清单

> 前提：以下动作只能由**两名互异、非作者**的人类审批人完成；AI/reviewer 不得代填、不得代签。作者为 `lead`，审批人不得为 `lead`。

### 4.1 填审批单（人类执行）

1. 明确两张待批单：
   - `DECISION-H-stage2-current-consolidated.json`（覆盖当前工作树冻结组 7 项 + 其余 53 项非冻结记录）；
   - `DECISION-A-form-bit-order.json`（历史 `core/protocol.py` 位序修复）。
2. 每张单的 `approvers` 数组填入**两名互异、非作者人类**的真实身份（两名姓名/标识不得相同，均不得为 `lead`）；不得留空、不得填 AI 身份。
3. 两人均认可后，将该单 `status` 由 `pending` 置为 `approved`。
   - 高风险（协议 `core/protocol.py`、阵法 `seal/formation.py` 等）按 Y4/A4 需 ≥2 名人类审批；中风险（元统一体 `meta/*.py`）≥1 名。为一致与可追溯，建议两张单均由同两名人类审批人签署。
   - B/C/E/F 按 H 单备注已 stale，不建议批准；D/G 与 H 无冲突，是否并入由人类裁定。

### 4.2 执行重封（人类审批闭合后，可由实现侧按单执行）

精确命令（cwd=仓库根）：

```bash
python3 v2/tools/lock.py seal --decision A-form-bit-order --decision H-stage2-current-consolidated
```

- 若机器覆盖/哈希校验通过，seal 会把当前磁盘 sha256 写入 `seal.lock.json` 并打印「已上锁（依据审批单 …）」。
- 若提示「审批单未授权文件 / 内容哈希与审批单不符」，先补齐单子或核对字节，不得改实现迁就锁。

### 4.3 重封后必须重跑（§10 规则 5）

```bash
python3 v2/tools/lock.py status          # 期望 exit 0 / LOCK_OK（无待审批项）
python3 v2/tools/lock.py pending          # 核对待审批清单；必要时对已批单 resolve
python3 -m pytest v2/tests -q             # 全量回归（当前基线 478 passed）
python3 -m pytest v2/tests/test_formation_block.py v2/tests/test_body_form.py \
  v2/tests/test_gate_operator_layer.py v2/tests/test_lock_rework.py \
  v2/tests/test_lock_outside_files.py -q  # 故意违规/结界有效性（当前基线 117 passed）
```

- 若 `status` 仍报 pending 项，按 `lock.py pending --resolve <decision-id>` 解除已批单；exit 2 为流程状态，不得据此宣布通过。
- 治理闭环完成前，阶段 2 维持「未验收 / 暂扣」。

---

## 五、复核披露

- 本轮仅新增本说明文件与 `v2/evidence/audit/reviewer-20261218-r2/` 下的只读脚本、测量日志；未改生产实现、`seal.lock.json`、审批 JSON、VERDICT-42/43/44/45、revpack-20261216 与历史证据；未执行 seal；未自批、未伪造审批人。
