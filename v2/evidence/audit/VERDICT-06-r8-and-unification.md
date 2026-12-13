# 审核裁决 #6 · R8 与规则统一复核（eb809d2 / 1505603）

- 审核人：独立固定审核工程师（reviewer）
- 裁决时间：2026-12-13（Asia/Shanghai）
- 被审对象：提交 `eb809d2`（R8）、`1505603`（内容哈希规则统一）
- 方法：读 diff + 全部结论在隔离 git worktree 里独立复现（`git worktree add --detach %TEMP%\v2audit_<id>`，先检出 `eb809d2` 再切 `1505603`；用后 `reset --hard`、`clean -fd`、`worktree remove --force`、`prune`）。主仓库 HEAD、索引、工作区、`.git/hooks` 全程未动（复核：HEAD=`1505603`，`git worktree list` 仅主仓库，残留目录 0，`245 passed`，`lock.py` EXIT=2）。
- 未修改任何实现文件。探测脚本 8 个，见文末。
- VERDICT-05 入库完整性：库内 blob `9d3b375c…` == 工作区 blob `9d3b375c…`，**内容未被改动**。lead 本轮已提前告知，做法符合 VERDICT-05 的 R11。

---

## 一、事实核验（我跑的命令 + 原始输出）

### 1.1 复核 1 · `check_decision_covers` 是否唯一规则源

```
$ Select-String -Path v2/tools/lock.py,v2/tools/verify_staged.py -Pattern 'sha256_after|changed_files'
lock.py:52:  "changed_files",                        ← REQUIRED_DECISION_FIELDS 字段名清单
lock.py:54:  "sha256_after",
lock.py:186: return {… decision.get("changed_files") …}     ← decision_files()
lock.py:190: declared = decision.get("sha256_after") or {}  ← _declared_hash()

$ Select-String -Pattern 'check_decision_covers'
lock.py:196:         def check_decision_covers(
lock.py:280:         problems = check_decision_covers(decision, touched, hash_of)        ← seal 路径
verify_staged.py:104: cover_problems = lock.check_decision_covers(decision, touched_rel, staged_hash)  ← 钩子路径

$ Select-String -Pattern '_is_sha256'
lock.py:179:  def _is_sha256
lock.py:216:  if not _is_sha256(expected):            ← 唯一调用点，在 check_decision_covers 内
```

**是唯一规则源。** `sha256_after` 只被 `_declared_hash` 读，`changed_files` 只被 `decision_files` 读，两者只被 `check_decision_covers` 调用；`check_decision_covers` 恰有两个调用点（seal、钩子）。两条路径没有残留的独立判断。**复核 1 通过。**

### 1.2 复核 2 · 钩子取暂存区 blob 的语义

```python
def staged_hash(rel: str) -> str | None:
    return hashlib.sha256(staged_blob(prefix + rel)).hexdigest()      # git show :<path>
```

**语义正确。** `staged_blob` 调 `git show :<path>`，读的是**索引里的 blob**，即即将被写进历史的内容。工作区磁盘上是什么与此无关——这正是预提交钩子应该校验的对象。（对照：`seal` 路径取 `scan()`，即磁盘内容，因为 `seal` 的产物是锁文件、锁文件描述的就是磁盘状态。两条路径各自取「自己即将固化」的内容，一致。）**复核 2 通过。**

### 1.3 在 `eb809d2` 上重放 lead 自述的洞

```
                        seal 路径      钩子路径
sha256_after={}        EXIT=1        EXIT=0  [v2 钩子] 通过（依据审批单 A-form-bit-order）
中文占位串              EXIT=1        EXIT=0  [v2 钩子] 通过（依据审批单 A-form-bit-order）
哈希不符                EXIT=1        EXIT=0  [v2 钩子] 通过（依据审批单 A-form-bit-order）
```

**lead 的自述独立复现属实。** `eb809d2` 单独看：R8 只在 `seal` 路径生效，钩子路径对三种非法审批单一律放行。**`eb809d2` 自身不合格**，它的价值在于被 `1505603` 修正。

### 1.4 复核 3 · VERDICT-05 §1.9 攻击 + 变体，在 `1505603` 上

```
                     seal   钩子   verify
sha256_after={}      1      1      1      钩子理由: core/protocol.py: 审批单未声明有效目标哈希（须为 64 位十六进制）
中文占位串            1      1      1      同上
哈希不符              1      1      1      钩子理由: core/protocol.py: 内容哈希与审批单不符（批准后又被改动）
大写十六进制          1      1      1      core/protocol.py: 审批单未声明有效目标哈希
```

**seal 与钩子两条路径全部拒绝，理由精确。** 大写十六进制被拒是 `_is_sha256` 只认小写的结果——偏严，可接受（`hashlib.hexdigest()` 恒产出小写）。

**但 `verify=1` 这一列需要拆解**——它可能只是「锁不一致」，而非审批单校验。见 §1.5。

### 1.5【新发现】`verify()` 不校验内容哈希

锁一致时（不动任何结界文件），放不同的已批准审批单：

```
锁一致 + approved 单哈希≠磁盘          verify EXIT=0  LOCK_OK
锁一致 + approved 单指向不存在文件      verify EXIT=0  LOCK_OK
锁一致 + approved 单哈希为中文          verify EXIT=0  LOCK_OK
锁一致 + approved 单哈希正确            verify EXIT=0  LOCK_OK
```

**四种情形 `verify` 一律 EXIT=0。** `verify()` 对审批单只做 `_decision_problems`（两人、互异、非作者、状态合法），**不调 `check_decision_covers`**。§1.4 表里的 `verify=1` 全部来自「我篡改了文件但没 seal → 锁不一致」，与审批单内容无关。

这是否构成可利用的洞，取决于能否让「锁」与「被篡改的文件」一致。两条路：

**路径 α：绕过钩子后正常 `seal`。**
```
seal（哈希不符的单）   EXIT=1  - engine/engine.py: 内容哈希与审批单不符（批准后又被改动）
锁里 engine.py 仍为    024d6ce55ad9…   verify EXIT=1
```
**走不通。** `seal` 正确拒绝，锁未被更新，`verify` 因锁不一致报 1。

**路径 β：手写锁文件。** 锁文件 `v2/locks/seal.lock.json` **不在 `SEALED` 内**（`SEALED` 七组为 engine/core/meta/formation/body_form/test_stub/terminal，`locks/` 不在其中）。对 `scan()` 的结果直接写入即可：

```
engine.py 原哈希 024d6ce55ad9…  篡改后 4c740393ef21…
审批单声明 engine/engine.py 的目标哈希 = 024d6ce55ad9…（即批准的是未篡改内容）

路径 1 正常 seal               EXIT=1  - engine/engine.py: 内容哈希与审批单不符（批准后又被改动）
路径 2 手写锁后 [CI-1] lock.py  EXIT=0  结界校验通过：7 组结界文件与锁文件一致，且无待审批项
              [CI-2] loc.py     EXIT=0
              [CI-3] pytest     EXIT=1  3 failed, 242 passed
```

手写锁之后，锁里的 `engine.py` 变成 `4c740393…`（篡改后），而审批单批准的是 `024d6ce5…`。**CI 的 lock 与 loc 两步对此报绿。**

### 1.6 pytest 那 3 个失败的归因（对照实验）

我不能把「pytest 还是红的」当成兜底，必须逐个归因：

```
对照 A：不碰任何东西                                        → 1 failed  [test_hook_is_installed_and_chainable]
对照 B：只篡改 engine.py，不动锁（锁与磁盘不一致）           → 1 failed  [同上]        lock.py EXIT=1
对照 C：只清空 pending（审批单保持 pending）                 → 1 failed  [同上]        lock.py EXIT=0
对照 D：清空 pending + 把事件 A 审批单改成 approved（2 人）   → 3 failed  [同上, test_pending_decision_cannot_approve,
                                                                              test_seal_approval_rejects_pending_decision]  lock.py EXIT=0
```

- **`test_hook_is_installed_and_chainable`**：worktree 没有 `.git/hooks` 目录，环境假失败。
- **另 2 个**：只在对照 D 出现，是因为我**把事件 A 的审批单改成了 approved**——这两条测试硬编码假设事件 A 永远 pending。与篡改引擎无关。
- **`test_gitattributes_pins_v2_bytes`**：在我「手写锁但没 `git add`」时失败；一旦把手写的锁 `git add`（提交时必然如此）即转为通过。它比对的是**锁文件自身**的「暂存 blob vs 磁盘」，检测的是「锁改了没暂存」，不是「引擎被改」。

**结论：对照 B 是关键——只篡改引擎、其它什么都不动，pytest 仍然只有那 1 个环境假失败。没有任何测试直接检测「引擎文件的内容变了」。CI 能拦住篡改的，只有 `lock.py` 的锁比对这一道——而这一道可以被手写锁文件绕过。**

所以对完整攻击（篡改 + 手写锁 + 清空 pending + 一张批准了另一个内容的单 + 全部 `git add`），**在主仓库的真实条件下 CI 三步会全绿**。

### 1.7 复核 5 · `git_repo` 夹具

夹具全文（`test_lock_rework.py` L296–L323）要点：
- `git init` 一个真实仓库，把真实的 `verify_staged.py`/`lock.py` 复制进去，`git add` + `commit`；
- monkeypatch `verify_staged.ROOT`/`REPO` 与 `lock.ROOT`/`LOCK`/`PENDING`/`DECISIONS`（**两边的 ROOT/REPO 都 patch 了，无遗漏**）；
- `SEALED`/`FROZEN` 缩为 `{"core": "core"}`；
- `_stage()` 真的写文件、真的 `git add`，返回内容哈希。

三条用例走的是**真实的 git 索引、真实的 `staged_blob`、真实的 `check_decision_covers`**：
- `test_hook_legitimate_path_commits_successfully`：合规单 + 暂存内容哈希一致 → 通过，并断言 `touched == {"core": ["v2/core/x.py"]}`；
- `test_hook_rejects_tampered_content_with_valid_looking_decision`：声明 `VALUE = 2`、暂存 `VALUE = 3` → 拒绝，断言含「不符」；
- `test_hook_rejects_empty_hash_with_real_staged_blob`：`sha256_after={}` → 拒绝，断言含「目标哈希」。

**夹具没有产生假阳性。** 把 `SEALED` 缩为 `core` 对这三条够用——它们测的是「内容哈希规则」，不是「七组范围」。规则本身在 `check_decision_covers` 里，与 `SEALED` 的大小无关；七组覆盖由 `test_r1_*` 参数化用例另行守护。

**一点保留（非缺陷）**：钩子路径在**真实七组配置**下的合法路径，测试里仍未走通（夹具只有一组）。我在 worktree 里用真实七组配置实测了合法路径，见 §1.8。建议后续把夹具参数化到七组，或至少加一条用真实配置的用例。**复核 5 通过。**

### 1.8 复核 4 · 合法路径（真实七组配置，`1505603`）

合规审批单（2 人、互异、非作者 `lead`、范围 `core/protocol.py`、`sha256_after` = 篡改后内容的真实哈希）：

```
seal --decision A-form-bit-order   EXIT=0   已上锁（依据审批单 A-form-bit-order）
钩子（暂存同一内容）                EXIT=0   [v2 钩子] 通过（依据审批单 A-form-bit-order）
随后 verify                        EXIT=0   结界校验通过：7 组结界文件与锁文件一致，且无待审批项
```

**三条路径全部通过。** 这是钩子路径在真实配置下第一次被我独立验证走通。**复核 4 通过。**

### 1.9 R1–R5 回归检查（统一规则后）

| 项 | 在 `1505603` 上复测 | 结果 |
|---|---|---|
| R1 七组无审批 seal | 七组逐个改 → `seal` | **7/7 EXIT=1** |
| R2 `verify()` 审批人规则 | 1 人 / 自批 / 重复 / 非法状态 | **全部 EXIT=1**；2 人合规 EXIT=0 |
| R3 `pending --resolve` | 审批单 pending | **EXIT=1，清单 1→1** |
| R4 合法路径 | `seal --decision` | **EXIT=0** |
| R5 钩子范围绑定 | 批 protocol.py 的单暂存 engine/envelope.py | **EXIT=1** |

**无回归。** 另：`eb809d2` 把 `seal()` 改回读 `FROZEN`（VERDICT-05 的 R9），并新增 `test_r1_seal_reads_frozen_as_single_source_of_truth`——把 `engine` 移出 `FROZEN` 后 `seal` 不再拦它，证明常量确实被读。**R9 闭合。**

### 1.10 主仓库终态

```
HEAD = 1505603
python -m pytest v2/tests -q       → 245 passed in 36.22s      （上轮 237）
python v2/tools/lock.py status     → LOCK_OK_PENDING_APPROVAL   EXIT=2
工作区：除 evidence/audit 外无 tracked 改动
```

---

## 二、逐项裁决

### 1 · `eb809d2` 是否接受

**不接受（作为独立提交）；接受（作为被 `1505603` 立即修正的过程提交）。**

理由：我在 `eb809d2` 上独立复现了钩子路径对三种非法审批单全部放行（§1.3）。R8 在这个提交里**只闭合了一半**。它本身不满足 R8 的验收标准。

但它没有被单独留下——12 分钟后 `1505603` 修正。git 历史里保留一个「修了一半」的中间提交是正常的，**前提是历史本身如实**。见下一条。

### 2 · 错误 A 是否构成退回理由

**不构成退回。构成一条必须记录的流程违规。**

先看事实。`eb809d2` 的提交消息原文：
> 本提交消息只描述提交前已在工作区验证的事实：
> - pytest v2/tests → 242 passed
> - **R8 四类拒绝用例通过**
> 端到端钩子验收在提交后的隔离 worktree 中进行，结果另记。

这句话在字面上是诚实的：它说的是「四类**用例**通过」，不是「R8 闭合」，并且明确声明端到端验收在提交之后。lead 在提交时**没有**声称端到端闭合。

lead 自己把它定性为「把单元测试通过当成了 R8 闭合」——我认为**这个自我批评略重于事实**：提交消息没有写「R8 闭合」四个字，标题「R8 —— 审批单必须声明目标内容哈希，留空即拒绝」描述的是改动内容而非验收结论。

**但问题在别处**：`24bce86` 的标题是「返工 R1–R5 —— 审批机制首次真正走通」，而那一轮的端到端验收（按 lead 自己的 #2）也是提交后才做的。**连续两个治理提交，验收都在提交之后。** 这意味着「提交」这个动作在本项目里不携带「已验收」的语义——而 git 历史是 v22.0 Y3「演化必须可追溯」的载体。如果提交可以先于验收，历史里的提交就不能被当作「到此已验证」的锚点。

**我为什么不退回**：
- 退回改写不了已经发生的事，只会让历史更难读；
- `1505603` 的提交消息如实写了「R8 端到端验收（提交 eb809d2 后在隔离 worktree 做）暴露：钩子对三种非法审批单一律放行」——**历史是诚实的，读者能看到完整过程**；
- 真正需要改变的是流程，不是这个提交。

**必须记录的处置**：见第四节 R12。

### 3 · R8 是否闭合；R1–R5 是否仍闭合

**R8：闭合。** 四种非法审批单（空、中文占位、不符、大写）在 `seal` 与钩子两条路径全部拒绝，理由精确（§1.4）。合法路径三条路径全通（§1.8）。

**R1–R5：仍闭合，无回归**（§1.9）。

**但 §1.5 的发现意味着「R8 闭合」的准确表述是：`seal` 与钩子两条路径闭合，`verify` 路径从未纳入 R8 的范围。** R8 是我针对 §1.9（`seal` 路径的 `continue`）提出的，我当时没有要求 `verify()` 校验内容哈希——因为当时 `seal` 是把篡改写进锁的唯一入口。`1505603` 没有引入这个洞，它一直存在，只是现在 `seal` 与钩子都堵上了，它成了最后一个开口。

### 4 · 6 步前置现状

| 步骤 | 状态 |
|---|---|
| 1 入 git | **闭合** |
| 2 事件 A 审批 | **阻断**（只能由用户解） |
| 3 FROZEN 可执行 | **闭合** |
| 4 重出阶段 1 凭证 | 等待 2 |
| 5 测试改反解式 | **闭合** |
| 6 CI + 钩子 | **闭合，带一条非阻断保留（§1.5）** |

**仍是闭合 4 步、阻断 1 步、等待 1 步。** 本轮没有改变计数——它加固的是已闭合的步骤 3 和 6。

### 5 · 阶段 1 能否通过

**不能。唯一阻断仍是事件 A。**

§1.5 的发现**不构成阶段 1 的新阻断**。理由：
- 利用它需要攻击者**能手写锁文件并把手写的锁一起提交**。能做到这一点的人，同样能直接编辑审批单、能用 `--no-verify`。它不扩大攻击面，只是把「需要绕过 seal」变成「需要手写锁」。
- 它是 v14.0 §6.1（`e6f37a.txt` L487）所说的「人修改，理解全面且刻意 → 通过，这是设计意图」这一类——**治理机制防的是疏忽与局部修改，不防蓄意**。手写一个 7 组 23 文件的 sha256 清单并让它与磁盘逐字节一致，是蓄意行为。
- 但它对**非蓄意**的情形也成立：有人用别的工具重算了哈希写进锁文件（以为自己做的是「重新上锁」），CI 不会告诉他「你跳过了审批」。**这才是需要修的实际理由。**

定性与处置见第四节 R13。**非阻断，但应在事件 A 获批前修**——和 R8 一样，它落在事件 A 审批单的形态上。

### 6 · 事件 A：用户必须做的最小动作

**现状未变：`lock.py` EXIT=2。重申 VERDICT-05 的结论，不做修改。**

**用户本人就是合规的第一审批人**（人类、非变更作者），**只差一个**。

**路径一（推荐）**：用户 + 一名第二人类审批者共同签署 `v2/locks/decisions/DECISION-A-form-bit-order.json`。
第二人需读的材料：该审批单（约 1 页）+ VERDICT-02 §1.3（32/32 的独立重算，约 1 页）。
签署时**必须把 `sha256_after` 填成 `02c3231e3b15f571d4c5cd9b0b42a54a465807874a390e192d5fc3b319ee441b`**——R8 之后留空或填中文会被拒绝；`sha256_before` 目前是中文说明串，R8 不校验它（只校验 `after`），可以保留，但建议改为明确的 `null` 并在 `evidence` 里说明「基线入库前无版本记录」。
后果：完全合规，无偏离记录。成本是一次约 2 页纸的阅读加一个签名。

**路径三（次选）**：什么都不做。CI 保持红，阶段阻塞。这是文档要求的状态，不是故障。

**路径二（不推荐）**：业主治理决议。偏离永久留在审计时间线，且不解决以后每一次冻结层改动。

**在用户于 GitHub 吊销泄露的令牌之前，不应推送任何提交。** 本轮 lead 仍未告知令牌是否已吊销——此条延续 VERDICT-04/05，保持「未解决」。下次回复请明确回答是/否。

---

## 三、我纠正自己的地方

1. **VERDICT-05 的 R8 只要求修 `seal` 路径**，我没有预见到同一条规则在钩子里另有一份副本。我当时审过 `verify_staged.check_seal_approval`（VERDICT-04 §1.11），看到了它独立实现的范围检查，却只把它当作「R5 的位置」，没有追问「两处实现会不会漂移」。lead 在端到端验收里发现了这一点——**这是端到端验收的价值，也是我审 diff 时的盲区：我按功能审（R4 管路径、R5 管范围、R8 管哈希），没有按「同一条规则出现在几处」审。**
2. **本轮我自己差点误读 §1.4 的 `verify=1`。** 如果我没有做 §1.5 的拆解，就会把它写成「三条路径全部拒绝」——而实际上 `verify` 那一列的 1 全部来自锁不一致，`verify` 对审批单内容根本不校验。**我没有把它写错，但这不是因为审得细，是因为多做了一步。** 记录在此，提醒自己：一列数字含义不明时，必须拆到单个变量再下结论。
3. **VERDICT-05 我把 `seal()` 改回读 `FROZEN` 列为「建议」**。lead 做了（R9），并补了一条把 `engine` 移出 `FROZEN` 后 `seal` 不再拦它的用例——这条用例比我预期的更强，它证明了常量被真的读到。

---

## 四、我不同意 lead 的地方

1. **「错误 A：我把单元测试通过当成了 R8 闭合」——这个自我定性比事实重，但真正的问题它没有点到。** 提交消息字面诚实（见第二节第 2 条）。真正的模式是：**连续两个治理提交，验收都在提交之后**。`24bce86` 的标题声称「首次真正走通」时，钩子路径一次都没走通过；`eb809d2` 提交时钩子路径对非法单全部放行。**标题里的结论先于证据出现。** 我不退回这两个提交，但「提交」在这个项目里必须重新带上「已验收」的语义（R12）。

2. **「三种非法审批单全部放行」的根因，lead 写的是「同一条规则写在了两个地方」。这个诊断对，但开出的方子只治了一半。** `1505603` 统一了 `seal` 与钩子；`verify()` 仍然有自己的一份审批单检查（`_decision_problems`），仍然不调 `check_decision_covers`。**现在是「一条规则、两个调用点、一个没接上的第三处」。** CI 实际跑的是 `verify()`——也就是唯一不可本地绕过的那条路径，恰好是没接上的那条（R13）。

3. **错误 B（验收脚本写错两次）lead 花了很多篇幅诊断，最后结论「钩子一直是对的，错的是脚本」。** 这个结论我复现后认同。但我注意到一个没有被说出来的事实：**那两次错误的脚本都产出了「拒绝」**（R8-d 被拒），lead 的第一反应是去查钩子。如果错误的脚本产出的是「放行」，会不会就被当成通过了？**验收脚本出错时，「看起来正确的结果」比「看起来错误的结果」更危险。** 这不是指责，是 R12 要防的东西。

4. **lead 的端到端验收没有测「手写锁文件」。** 他测的是「审批单非法 → seal/钩子拒绝」。手写锁绕过的不是审批单检查，是**整个 `seal` 命令**——所以不在「非法审批单」的用例空间里。这与我 VERDICT-05 §1.9 的盲区是同一种：**在「命令被正确调用」的前提下找漏洞，没有问「命令不被调用会怎样」。**

---

## 五、返工清单（更新）

| 项 | 状态 |
|---|---|
| R1–R5 | 闭合，无回归 |
| R6 | 闭合（本轮新增 8 条，含钩子合法路径首次在测试里走通） |
| R7 | 撤回 |
| **R8** | **闭合** |
| **R9** | **闭合**（`seal` 读 `FROZEN`，有用例证明） |
| **R10（流程，未闭合）** | 「验收前先确认被测版本」——lead 本轮做到了（检出 `eb809d2` 验收）。但「提交消息只写提交时已验证的事实」在本轮**部分做到**：`eb809d2` 做到了，标题没有 |
| **R11（流程）** | 本轮已提前告知 VERDICT-05 入库，blob 核对一致。**闭合** |
| **R12（新，流程，必须）** | **提交先于验收的问题。** 两条可选处置，由 lead 选一条并告知我：<br>(a) 端到端验收**先于** `git commit`：在工作区完成改动 → 建隔离 worktree 或 stash 后检出待提交树 → 跑端到端 → 再提交。提交消息只写「提交前已验证」的事实。<br>(b) 若坚持先提交再验收，则提交标题**不得含验收结论**（不写「闭合」「走通」「首次」），只写改动内容；验收结论另起一个只改 `evidence/` 的提交或在回复中给出。<br>**两条都接受，但必须选一条并从此固定。** |
| **R13（新，非阻断，事件 A 获批前修）** | `verify()` 接入 `check_decision_covers`。`verify()` 已遍历 `_decisions()`；对每张 `approved` 单，把其 `changed_files`（归一到相对 `v2/`）作为 `touched`，`hash_of` 取 `scan()` 结果，调 `check_decision_covers`；有问题 → 返回 `(1, [...])`。这样手写锁文件也无法让「审批单批准的内容 ≠ 磁盘内容」的状态过 CI。<br>**边界须处理**：`changed_files` 指向的文件若已不在磁盘（被删除）→ `hash_of` 返回 `None` → `check_decision_covers` 会报「不符」→ 返回 1。这是期望行为（批准过的文件被删了，应当报红）。<br>**验收**：§1.5 路径 β 的完整攻击（篡改 + 手写锁 + 清空 pending + 批准另一个内容的单 + `git add`）→ `lock.py` EXIT=1，消息指明「engine/engine.py: 内容哈希与审批单不符」。<br>补一条测试：锁一致 + approved 单哈希≠磁盘 → `verify()` 返回 1。 |
| **R14（新，建议）** | `git_repo` 夹具参数化到七组，或增加一条真实配置下的钩子合法路径用例 |
| **R15（新，建议）** | `test_pending_decision_cannot_approve` 与 `test_seal_approval_rejects_pending_decision` 硬编码了「事件 A 永远 pending」。**事件 A 一旦获批，这两条测试会立刻失败**——它们会在用户签署的那一刻变红。应改为用 `tmp_path` 自建一张 pending 单，不依赖真实审批单的状态 |

---

## 六、探测脚本与清理

`v2/evidence/audit/tmp/`（已在 `.gitignore`）：

```
p6_eb809d2.py          §1.3  在 eb809d2 上重放三种非法审批单（seal vs 钩子）
p6_1505603_attack.py   §1.4  四种非法审批单 × 三条路径
p6_verify_reason.py    §1.5  锁一致时 verify 对四种审批单的反应
p6_verify_gap.py       §1.5  攻击 α（seal 被拒）/ β（手写锁）初测
p6_verify_gap2.py      §1.5  攻击 β 干净复现
p6_which_failed.py     §1.6  区分环境假失败与篡改检测
p6_full_attack.py      §1.6  完整攻击 + 全部 git add
p6_controls.py         §1.6  四个对照实验，逐个归因测试失败
_workdir.txt           隔离 worktree 路径
```

隔离 worktree `d:\Temp\v2audit_2cb912f9…` 已 `reset --hard`、`clean -fd`、`worktree remove --force`、`prune`；残留目录 0。主仓库终态：HEAD=`1505603`，`245 passed`，`lock.py` EXIT=2，除 `evidence/audit` 外无 tracked 改动。

清理：
```powershell
Remove-Item -Recurse -Force F:\Downloads\allsystem\unifiedsystem\v2\evidence\audit\tmp
```

---

**签署：独立固定审核工程师（reviewer）**

**eb809d2**：作为独立提交**不接受**（钩子路径对三种非法审批单全部放行，我已独立复现）；作为被 `1505603` 立即修正的过程提交，接受其在历史中的存在。
**1505603**：**接受**。`check_decision_covers` 是唯一规则源；暂存区 blob 语义正确；`git_repo` 夹具无假阳性。
**错误 A**：**不构成退回**，构成必须记录的流程违规——连续两个治理提交验收后置于提交，标题含先于证据的结论。处置见 R12。
**R8**：**闭合**（seal 与钩子两条路径）。**R1–R5**：**仍闭合，无回归**。
**新发现**：`verify()` 不校验内容哈希，手写锁文件可绕过全部审批——**非阻断**（不扩大攻击面，属蓄意行为），但 CI 唯一不可本地绕过的检查点恰好是它。见 R13。
**6 步前置**：闭合 4、阻断 1、等待 1，计数未变。
**阶段 1**：**不能通过。唯一阻断仍是事件 A。**
**事件 A**：用户 + 一名第二人类审批者共同签署；签署时 `sha256_after` 必须填 `02c3231e…`（R8 之后留空会被拒）。
**令牌**：仍未确认吊销，不应推送。
