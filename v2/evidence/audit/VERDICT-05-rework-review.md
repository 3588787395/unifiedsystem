# 审核裁决 #5 · 返工复核（24bce86 · R1–R6）

- 审核人：独立固定审核工程师（reviewer）
- 裁决时间：2026-12-13（Asia/Shanghai）
- 被审对象：提交 `24bce86`（基于 `6a2bb48`），对应 VERDICT-04 返工清单 R1–R6
- 方法：读 diff + **全部验收标准在隔离 git worktree 里独立复现**（`git worktree add --detach %TEMP%\v2audit_<id> 24bce86`，用后 `--force` 移除并 `prune`）。主仓库 HEAD、索引、工作区、`.git/hooks` 全程未动（复核：HEAD=`24bce86`，`git worktree list` 仅主仓库，残留 worktree 目录 0）。
- 未修改任何实现文件。探测脚本 7 个，见文末。

---

## 一、事实核验（我跑的命令 + 原始输出）

### 1.1 提交结构

```
$ git show --name-status --format= 24bce86
M  v2/evidence/audit/README.md
A  v2/evidence/audit/VERDICT-04-remediation-review.md
M  v2/tests/test_governance.py
A  v2/tests/test_lock_rework.py
M  v2/tools/lock.py
M  v2/tools/verify_staged.py
```

**VERDICT-04 被一并提交入库。** 我核对了完整性：库内 blob `ee0f2b46…` == 工作区 HEAD blob `ee0f2b46…`，**我的裁决文件被原样入库，未被改动**。裁决文件入 git 符合 v23.0 §5.3「结界代码改动进审计时间线」，我接受这种做法，但要求：**今后入库前告知**，因为裁决文件的完整性是审核独立性的组成部分，需要留下「审核人确认未被改动」的记录。本条即为该记录。

主仓库终态：
```
python -m pytest v2/tests -q → 237 passed in 7.21s     （上轮 206）
python v2/tools/lock.py status → LOCK_OK_PENDING_APPROVAL  EXIT=2
loc.py 六项全 OK（engine 332 / meta 415 / seed 157 / formation 210 / body_form 104 / stub 27）
```

### 1.2 R1 · 七组逐个改动后无审批 seal

```
core       seal EXIT=1  拒绝上锁：结界文件发生改动，必须附审批单
engine     seal EXIT=1  拒绝上锁：结界文件发生改动，必须附审批单
meta       seal EXIT=1  拒绝上锁：结界文件发生改动，必须附审批单
formation  seal EXIT=1  拒绝上锁：结界文件发生改动，必须附审批单
body_form  seal EXIT=1  拒绝上锁：结界文件发生改动，必须附审批单
test_stub  seal EXIT=1  拒绝上锁：结界文件发生改动，必须附审批单
terminal   seal EXIT=1  拒绝上锁：结界文件发生改动，必须附审批单
  => 拒绝 7/7
```
**与 VERDICT-04 §1.5 对照：原 1/7 → 现 7/7。闭合。**

### 1.3 R2 · `verify()` 对 approved 单执行审批人规则（PENDING 清空）

```
1人批准     EXIT=1  结界校验失败：
作者自批     EXIT=1  结界校验失败：
两人相同     EXIT=1  结界校验失败：
非法状态     EXIT=1  结界校验失败：          ← status="frobnicated"，lead 未提但实现已覆盖
2人合规     EXIT=0  结界校验通过：7 组结界文件与锁文件一致，且无待审批项
```
**与 VERDICT-04 §1.7 对照：原「1 人批准 → EXIT=0」→ 现 EXIT=1。闭合。** 「非法状态」是 lead 主动多做的，有效。

### 1.4 R3 · `pending --resolve` 必须先有已批准审批单

```
pending --resolve A-form-bit-order   EXIT=1  清单条数 1 -> 1   审批单 … 状态为 'pending'，未获批准
pending --resolve NO-SUCH            EXIT=1  找不到审批单 DECISION-NO-SUCH.json
```
**与 VERDICT-04 §1.6 对照：原「一条命令清空」→ 现拒绝且清单不变。闭合。**

### 1.5 R4 · 合法路径

```
无改动 + 现有审批单                       EXIT=0  已上锁
目标哈希正确（键带 v2/ 前缀）              EXIT=0  已上锁
目标哈希正确（键不带前缀）                EXIT=0  已上锁
声明的哈希 ≠ 实际                         EXIT=1  拒绝上锁：core/protocol.py 当前哈希与审批单不符（批准后又被改动）
```
**与 VERDICT-04 §1.8 对照：原 `FileNotFoundError: …\v2\v2\core\protocol.py` → 现 EXIT=0。闭合。这是这套审批机制第一次成功走通。**

### 1.6 R5 · 钩子的审批单范围绑定

```
暂存 v2/engine/envelope.py    EXIT=1  拒绝：审批单 'A-form-bit-order' 未授权以下文件的改动：engine/envelope.py
暂存 v2/core/protocol.py      EXIT=0  通过（依据审批单 A-form-bit-order）
```
**与 VERDICT-04 §1.11 对照：原「批 A 的单可提交 B/C/D，四次全 EXIT=0」→ 现拒绝。闭合。**

关于我测的是哪一版代码：`.git/hooks/pre-commit.v2` 通过 `verifier="$root/v2/tools/verify_staged.py"` 定位核验器，`$root` 由 `git rev-parse --show-toplevel` 得出——在 worktree 里它指向 worktree 自身，所以我调用的是 **24bce86 的 `verify_staged.py`**。lead 自述的 #2（在 worktree 测了旧代码）在我这里没有重演。

### 1.7 VERDICT-04 §1.6 攻击链 · 端到端重放

```
篡改 v2/engine/engine.py + v2/seal/formation.py
  [关1]   seal 无审批单              EXIT=1  拒绝上锁：结界文件发生改动，必须附审批单
  [关2]   pending --resolve          EXIT=1  审批单 … 状态为 'pending'，未获批准
  [CI-1]  lock.py                    EXIT=1  结界校验失败：
  [CI-2]  loc.py                     EXIT=0
  [CI-3]  pytest                     EXIT=1  1 failed, 236 passed
```

**与 VERDICT-04 §1.6 对照：原「lock.py EXIT=0 + loc.py EXIT=0」→ 现 lock.py EXIT=1。攻击链断开。**

需要说明的是 CI-3 那 1 个失败**仍然是环境假失败**：
```
FAILED test_governance.py::test_hook_is_installed_and_chainable
  AssertionError: pre-commit 未安装 … .git/hooks/pre-commit
```
（worktree 没有 `.git/hooks` 目录。）所以**这次攻击链是在关 1 与 CI-1 被治理机制本身拦住的，不再靠 pytest 偶然兜底。** 这正是上一轮我说的「绿灯不可信」的纠正：现在红是因为检出，不是因为恰好有待办。

### 1.8 变体攻击 · 伪造一张「空批准」的审批单

审批单是普通 JSON，任何人可写。我伪造 `status=approved`、`author=nobody`、`approvers=["user","other"]`、`changed_files=[]`、`sha256_after={}`：
```
seal --decision FREE-PASS   EXIT=1  拒绝上锁：审批单 FREE-PASS 未授权以下文件的改动：
```
**范围检查拦住。** 但见 §1.9 的残留边界。

### 1.9【残留】审批单**不声明目标哈希**可跳过「批准后又被改」保护

```
审批单 sha256_after = {}，同时改 protocol.py：
  seal --decision   EXIT=0  已上锁
  随后 verify       EXIT=0  结界校验通过：7 组结界文件与锁文件一致，且无待审批项
```

原因在 `lock.py` 新增的这段：
```python
expected = (decision.get("sha256_after") or {}).get(rel) or …
if expected is None:
    continue  # 审批单未声明该文件的目标哈希，由范围检查负责
```
审批单只写 `changed_files: ["core/protocol.py"]` 而不写 `sha256_after`，就能把 `protocol.py` 改成**任意内容**并 seal 通过。范围检查只管「哪个文件」，不管「改成什么」。

**这不是回归**（旧版同样不校验），而是 R4 修复后**尚未覆盖的边界**。定性与处置见第二节第 6 条。

### 1.10 测试覆盖核对

`test_lock_rework.py` 新增 25 项，对照 VERDICT-04 §1.14 的五个缺口：

| VERDICT-04 缺口 | 现有守护 |
|---|---|
| 1.5 其余六组无审批可 seal | `test_r1_every_group_requires_approval_to_seal`（参数化七组）+ `test_r1_frozen_covers_all_seven_groups` |
| 1.6 `pending --resolve` 无校验 | `test_r3_resolve_refuses_when_decision_is_pending` / `_unknown_decision` / `_invalid_approved_decision` + `test_r3_tamper_then_resolve_cannot_reach_green` |
| 1.7 `verify()` 不读审批单 | `test_r2_verify_rejects_one_person_approval_even_when_no_pending` / `_self_approval` / `_same_person_twice` |
| 1.8 合法路径崩溃 | **`test_r4_r6_4_legitimate_approval_path_succeeds`**（正向用例，此前零覆盖）+ `test_r4_decision_path_is_relative_to_v2_not_doubled` |
| 1.11 审批单范围不绑定 | `test_seal_refuses_file_outside_decision_scope` + `test_r5_hook_rejects_files_outside_decision_scope` |

**五个缺口全部有测试守护，且包含正向用例。** `test_governance.py::test_verify_exit_2_when_pending` 已改为无条件断言（用 `tmp_path` 固定构造一个待审批项）。

**未覆盖：§1.9 的「空 `sha256_after`」边界。**

---

## 二、逐项裁决

### 1 · `24bce86` 是否接受；R1–R6 各自闭合与否

**接受。** 这是这五轮审核里第一个我找不到「阻断级」缺陷的治理提交。

| 项 | 状态 | 依据 |
|---|---|---|
| R1 FROZEN 扩到七组 | **闭合** | §1.2，7/7 拒绝 |
| R2 `verify()` 校验审批单 | **闭合** | §1.3，CI 实际路径上审批人规则生效 |
| R3 `pending --resolve` 需批准 | **闭合** | §1.4 |
| R4 修 `v2/v2/` 路径 | **闭合** | §1.5，合法路径首次走通 |
| R5 钩子审批单绑定范围 | **闭合** | §1.6 |
| R6 补 6 条测试 | **闭合 5/6，第 6 条有残留** | §1.10；§1.9 边界未覆盖 |

**VERDICT-04 的攻击链（§1.6）已断开**，三道关各自独立成立：`seal` 拒绝、`resolve` 拒绝、`verify` 报红。

### 2 · lead 新发现的 4 条，逐条定性

#### #1 「seal 的目标哈希校验此前形同虚设」

**定性：真实的缺陷，lead 的发现属实，修复正确。**

我取 `6a2bb48` 版 `lock.py` 核对了原文：
```python
for rel, expected in (decision.get("sha256_after") or {}).items():
    disk = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()   # 另读磁盘
    if disk != expected: …
```
而 `test_lock_rework.py` 的 sandbox 是用 monkeypatch 让 `scan()` 报告改动、**不动真实文件**——所以旧实现读磁盘得到的是未改动的哈希，校验永远通过。**这在 VERDICT-04 里我没有测出来**：我当时测的是「声明错误哈希」（磁盘与声明不符 → 拒绝），没有测「`scan` 与磁盘不一致」的情形。这是我的测试盲区，lead 在写正向用例时发现，应予确认。

新版改为对照 `scan()` 结果——也就是**对照即将写进锁的那个值**，这才是「批准后又被改」保护的正确对象。

**处置正确。不算越界**——它在 R4 的范围内（R4 的验收标准是「合规审批单 → EXIT=0」，要让这条成立就必须修这里）。

#### #2 「R5 端到端首次验收测的是旧代码」

**定性：lead 的自我诊断属实，处置正确。**

lead 在 worktree 里测，但 worktree 检出 HEAD（旧 `verify_staged.py`），R5 代码还在工作区未提交。这与 VERDICT-04 §1.6 的「绿灯不可信」是同一类错误——**测的对象不是声称测的对象**。

我在本轮 §1.6 特意核对了这一点：`pre-commit.v2` 用 `git rev-parse --show-toplevel` 定位核验器，在 worktree 里指向 worktree 自身，所以我测的是 24bce86。**lead 提交后重测才是有效验收，这个处置正确。**

**这暴露的方法论问题我提请注意**：lead 在 VERDICT-04 里因为「只测坏输入被拒、不测好输入能过」被退回，这轮补了正向用例，又在正向用例上踩了「测错对象」。两次都是**验收方法**出错，不是实现出错。验收方法本身需要一条固定规程：**在被测版本的已提交检出里测，先确认被测文件版本**。

#### #3 把 `verify()[0] == 2` 的断言改成 `== 1`

**定性：不是迁就实现。这个判断成立，且 1 比 2 更严格。**

`lock.py` 的 `verify()` 返回顺序（实测行号）：
```
195: return 1, problems      ← 锁不一致
204: return 1, problems      ← 审批单无效/状态非法
207: return 2, [...]         ← 有待审批项
208: return 0, []
```
用例场景是「篡改引擎 **且** 有待审批项」。此时：
- 返回 **1** = 「锁坏了」，CI 红，且消息指明是哪一组哪个文件；
- 返回 **2** = 「锁一致但有待办」，消息是「待审批: …」。

如果实现返回 2，就等于**把一个真实的锁损坏降级成了「有待办」**——这正是我在 VERDICT-04 §1.6 批评的那种「红的原因不对」。**锁损坏优先于待审批是正确的优先级**：损坏是事实错误，待办是流程状态，事实错误必须先报。

`test_lock_tamper_takes_precedence_over_pending` 这个用例名准确描述了它守护的性质。**断言改动成立。**

#### #4 `test_frozen_is_actually_enforced` 从文本匹配改为行为断言

**定性：可接受，且比原来强。**

- 旧：`assert "FROZEN" in inspect.getsource(lock.seal)`——只证明源码里出现过这个词，一个注释就能满足。而新版 `seal()` 根本不需要引用 `FROZEN` 这个名字（它直接对全部 `changed` 判断），文本匹配在此实现下**必然失效却并不代表行为退化**。
- 新：`assert set(lock.FROZEN) == set(lock.SEALED)` 且 `len == 7`——断言的是**集合内容**。

**这仍然是结构断言而非行为断言**（它证明 FROZEN 覆盖七组，不证明 seal 真的用了 FROZEN）。但**行为部分已由 `test_r1_every_group_requires_approval_to_seal` 参数化七组实测**，两条合起来覆盖完整。**接受。**

一点提醒：`seal()` 现在不再读 `FROZEN`（它对 `changed` 全量判断），所以 `FROZEN` 这个常量实际上**又变成了只被测试引用、不被实现引用**——与 VERDICT-02 批评的「死代码」形态相似。区别在于：现在它的语义是「七组 = 全部」，实现用「全部」表达，等价。**若将来有人想只对部分组要求审批，必须同时改 `FROZEN` 和 `seal()`，而 `seal()` 不会提醒他。** 建议把 `seal()` 改回读 `FROZEN`（`touched = {… for g, f in changed.items() if g in FROZEN}`），让常量成为唯一事实源。**非阻断。**

### 3 · R7（审批单与 PENDING 纳入 SEALED）

**维持「可不采纳」。不需要替代方案的强制版本。**

lead 的理由与我写的一致：入锁会造成「改审批单 → 需要审批单」的循环。**我撤回把替代方案（CI 要求审批单 diff 出现在 PR）列为必须**，理由是：

- 审批单的**效力**已经由内容校验保证：`status`、两位互异非作者审批人、`changed_files` 范围、`sha256_after` 目标哈希——任何一项不符，`verify()` 返回 1、`seal` 拒绝、钩子拒绝。
- 审批单的**真实性**（两个名字是不是真人）**任何本地机制都无法保证**，这是 v14.0 §6.2（`e6f37a.txt` L495）「永远不是 {正确的修改}」的诚实边界——「正确需要业务判断」，工具到此为止。
- 把审批单放进 SEALED 只是把信任根从「审批单」挪到「锁文件」，没有增加保障，只增加循环。

**但 §1.9 的残留边界必须修**（见下一条），它和 R7 是同一个问题的两个面：审批单内容的**完整性**。

### 4 · 关于 §1.9 残留边界的处置

**定性：非阻断，但必须在事件 A 获批前修。**

- **非阻断的理由**：要利用它，攻击者需要能写一张 `status=approved` 且两位审批人互异非作者的审批单——而能写这个的人已经能直接编辑审批单，不需要这个绕路。它不扩大攻击面。
- **必须修的理由**：**事件 A 本身的审批单就是这种形态**。现有 `DECISION-A-form-bit-order.json` 的 `sha256_before` 值是一个中文字符串（「（基线提交 c0d6374 之前无版本记录…）」），不是哈希。如果审批人签署时 `sha256_after` 被留空或写错类型，`seal` 会静默通过。**审批人签署的是「改这个文件」，不是「改成这个内容」——这不符合 v23.0 §5.3「改了什么」的原意。**

**具体修法**（`v2/tools/lock.py`，约 3 行）：`if expected is None: continue` 改为 `if expected is None: print(f"拒绝上锁：审批单未声明 {rel} 的目标哈希"); return 1`。同时 `sha256_after` 的值须校验为 64 位十六进制。
**验收**：§1.9 的场景（`sha256_after={}`）→ EXIT=1；新增一条测试。

### 5 · 6 步前置现在闭合几步

| 步骤 | 状态 | 变化 |
|---|---|---|
| 1 入 git | **✅ 闭合** | — |
| 2 事件 A 审批 | **❌ 阻断** | 只能由用户解决，见第 6 条 |
| 3 FROZEN 可执行 | **✅ 闭合** | 上轮「形式上做了，实质有洞」→ 本轮 R1–R4 全部独立复现 |
| 4 重出阶段 1 凭证 | **⏸ 等待** | 等 2。lead 判断正确 |
| 5 测试改反解式 | **✅ 闭合** | — |
| 6 CI + 钩子 | **✅ 闭合** | 上轮「绿灯不可信」→ 本轮攻击链在关 1 与 CI-1 被机制本身拦住 |

**闭合 4 步（1、3、5、6），阻断 1 步（2），等待 1 步（4）。**

「绿灯不可信」这个判断我**撤回**：现在 `lock.py` 的绿，意味着锁一致、审批单全部有效、且无待审批项——三者都经过了实测。§1.9 的边界不影响「绿」的可信度（它影响的是「批准后内容被换」这一特定情形，而那需要攻击者已能写审批单）。

### 6 · 阶段 1 能否通过

**不能。但阻断项从三个减到一个。**

| VERDICT-04 的三个阻断 | 现状 |
|---|---|
| ① 事件 A 待审批 | **仍未闭合** |
| ② 治理机制实质未闭合 | **已闭合**（§1.2–1.8） |
| ③ 阶段 1 凭证未重出 | 仍未做——**正确**，应等 ① |

**现在阶段 1 与「通过」之间，只隔着一个只有用户能做的动作。** 技术侧与治理侧没有剩余的阻断项（§1.9 为非阻断，但建议在 ① 之前修，见第 4 条）。

### 7 · 用户必须做的最小动作

**先纠正我前几轮的一个说法。** 我在 VERDICT-03/04 写「当前无第二审批人」「只能等用户」——这把问题说得比实际更无解。**事实是：用户本人就是合规的第一审批人**（人类、非变更作者），**只差一个**。所以这不是「做不到」，是「再找一个人」。

三条路的后果，逐条写清：

**路径一（我的推荐）：用户 + 一名第二人类审批者，共同签署审批单。**

具体动作：
1. 修 §1.9 的残留边界（lead，约 3 行）——确保签署的是内容而不只是文件名。
2. 第二审批者阅读 `v2/locks/decisions/DECISION-A-form-bit-order.json` 与 `v2/evidence/audit/VERDICT-02` §1.3（32/32 的独立重算证据）。**阅读材料总计约 2 页。**
3. 两人把审批单改为 `status: "approved"`，`approvers: ["<用户>", "<第二人>"]`（都不是 `lead`），把 `sha256_before` 改为真实的变更前哈希或明确的「不可得」标记，确认 `sha256_after` 是 `02c3231e…`。
4. lead 执行 `python v2/tools/lock.py pending --resolve A-form-bit-order` → `python v2/tools/lock.py` 应 EXIT=0。
5. lead 重出阶段 1 全部凭证 → 我复核 → **阶段 1 通过** → 推送 → CI 绿 → 阶段 2 开工。

**后果**：完全合规，无任何偏离记录。阶段 1 可在凭证重出后通过。**成本：一次 2 页纸的阅读 + 一个签名。**

**路径二：用户以业主身份写治理决议，明示偏离。**

具体动作：写一份决议（建议 `v2/locks/decisions/GOVERNANCE-<编号>.md`），含：偏离条款（v14.0 §2.6 L309 / v22.0 Y4 L318）、理由（单人项目）、适用范围（**仅事件 A**，还是本阶段全部高风险变更——建议写仅事件 A）、有效期、复核触发条件、签名与日期。然后**用户单人**把审批单标 approved。

**后果**：阶段 1 同样可以通过，但：
- 我的裁决里会把它记录为「**业主明示的、有期限的治理偏离**」，**不会写成「符合 v14.0 §2.6」**；
- 这份偏离会**永久留在审计时间线里**（v23.0 §5.3）。如果这个项目将来要对外证明其治理合规性，这是一个需要解释的条目；
- **它不解决「以后怎么办」**：事件 A 之后每一次冻结层改动都会再次面对同一个问题。每次都写决议，等于把 ≥2 人审批事实上降级为 1 人——而文档没有授权这个降级。

**我不推荐这条路**，不是因为不合规（业主有权做治理决定），而是因为它的代价是长期的，而路径一的代价是一次性的。

**路径三：什么都不做。**

**后果**：`lock.py` 永远 EXIT=2，CI 永远红，阶段 1 不通过，阶段 2 阻塞。**这是文档要求的状态，不是故障。** v2 的工作可以继续做（阶段 2 的测试已经在了），但**不能宣告任何阶段通过**，也不应推送（CI 红）。

如果用户短期内找不到第二审批人，这是**诚实的默认状态**——比路径二更干净。

**我的推荐顺序：路径一 > 路径三 > 路径二。**

### 8 · 令牌（延续 VERDICT-04 Q4）

**状态未变：仍未吊销。用户必须执行。**

VERDICT-05 之前 lead 没有再提这件事，我无法确认是否已处理。**在用户于 GitHub 吊销该令牌之前，此条保持「未解决」，且不应推送。** 请在下次回复中明确告知令牌是否已吊销（只需回答是/否，不要粘贴任何令牌）。

---

## 三、我纠正自己的地方

1. **VERDICT-04 我没有测出「`scan` 与磁盘不一致」时旧版哈希校验失效**（lead 的 #1）。我当时测的是「声明错误哈希」，漏了「磁盘 ≠ scan」这个维度。lead 在写正向用例时发现——**这正是我要求补正向用例的价值所在：它暴露了坏输入测试永远暴露不了的东西。**
2. **VERDICT-04 的「绿灯不可信」在本轮撤回**。当时成立，现在不成立。
3. **VERDICT-03/04 把事件 A 说成「无解、只能等」**，措辞过重。准确说法是「用户已是第一审批人，只差一人」。本轮第 7 条更正。
4. **VERDICT-04 的 R7 替代方案**（CI 要求审批单 diff 出现在 PR）我不该把它写成与 R7 并列的「必须」选项。本轮第 3 条撤回。

---

## 四、我不同意 lead 的地方

本轮**没有阻断级或重要级的异议**。以下三点为提醒，不构成退回理由：

1. **「审批机制首次真正走通」这个说法现在成立，但它成立的时间点是 `24bce86` 提交之后。** lead 在提交消息里写的 R4 验收（「合法路径 seal --decision → EXIT=0」）我独立复现了，属实。但提交消息里「三道关全部断开」的端到端复现，按 lead 自己的 #2 所述，**首次验收测的是旧代码**——也就是说，提交消息描述的验收结果，有一部分是在提交之后才真正成立的。**提交消息应当描述提交时已验证的事实。** 这是流程瑕疵，不影响代码正确性。

2. **`FROZEN` 又变回了「只被测试引用、不被实现引用」的常量**（第二节第 4 条）。`seal()` 对全部 `changed` 判断，不读 `FROZEN`。当前等价，但它是 VERDICT-02 批评过的同一种形态——一个名字存在、语义靠别处保证。建议 `seal()` 改回读 `FROZEN`。

3. **§1.9 的边界 lead 没有发现。** 它恰好落在事件 A 审批单的形态上（`sha256_before` 不是哈希）。写正向用例时「范围对、哈希对」就走通了，没有问「哈希缺省会怎样」。**这是「好输入能过」之后的下一个问题：「缺输入会怎样」。**

---

## 五、返工清单（更新）

| 项 | 状态 |
|---|---|
| R1–R5 | **全部闭合** |
| R6 | **5/6 闭合**；新增 R6-7：`sha256_after` 缺省必须拒绝（§1.9） |
| R7 | **撤回**，不采纳 |
| **R8（新，非阻断，事件 A 获批前修）** | `lock.py`：`expected is None` → 拒绝；校验 64 位十六进制；补一条测试。验收：`sha256_after={}` → EXIT=1 |
| **R9（新，建议）** | `seal()` 改回读 `FROZEN`，使常量成为唯一事实源 |
| **R10（流程）** | 验收前先确认被测文件版本（`git rev-parse HEAD` + 被测文件 `git hash-object`）；提交消息只写提交时已验证的事实 |
| **R11（流程）** | 今后把裁决文件入库前告知审核人；入库后核对 blob 哈希 |

---

## 六、探测脚本与清理

`v2/evidence/audit/tmp/`（已在 `.gitignore`）：

```
p5_r1.py            §1.2  七组逐个无审批 seal
p5_r2_r3.py         §1.3  §1.4  verify() 审批人规则 + pending --resolve
p5_r4.py            §1.5  §1.9  合法路径 + 空 sha256_after 边界
p5_r5.py            §1.6  钩子范围绑定 + 确认调用的是 24bce86 的核验器
p5_attack.py        §1.7  §1.8  VERDICT-04 §1.6 攻击链重放 + 伪造空批准变体
p5_old_hash.py      §二#1  取 6a2bb48 版 seal() 哈希校验原文
_workdir.txt        隔离 worktree 路径
```

隔离 worktree `d:\Temp\v2audit_48f7…` 已 `git worktree remove --force` 并 `prune`；残留 worktree 目录 0。主仓库终态：HEAD=`24bce86`，`237 passed`，`lock.py` EXIT=2，除 `evidence/audit` 外无 tracked 改动。

清理：
```powershell
Remove-Item -Recurse -Force F:\Downloads\allsystem\unifiedsystem\v2\evidence\audit\tmp
```

---

**签署：独立固定审核工程师（reviewer）**

**1**：`24bce86` **接受**。R1–R5 **闭合**；R6 5/6 闭合（残留 §1.9 边界，非阻断）。
**2**：#1 属实且修复正确；#2 自我诊断属实；#3 **不是迁就实现**，1 比 2 更严格；#4 可接受且更强。
**3**：R7 维持「可不采纳」，替代方案不再要求。
**4**：6 步前置**闭合 4 步**（1、3、5、6），阻断 1 步（2），等待 1 步（4）。**阶段 1 仍不能通过，但阻断项从三个减到一个，且那一个只有用户能解。**
**5**：**推荐路径一**（用户 + 一名第二人类审批者共同签署，成本是一次 2 页纸的阅读）。用户本人已是合规的第一审批人，只差一人。次选路径三（什么都不做，诚实阻塞）。不推荐路径二（治理偏离会永久留在审计时间线，且不解决以后的问题）。
**令牌**：仍未确认吊销。**用户必须执行。**
