# 审核裁决 #4 · 治理整改 diff 复核（c0d6374 → 6a2bb48）

- 审核人：独立固定审核工程师（reviewer）
- 裁决时间：2026-12-13（Asia/Shanghai）
- 被审对象：5 个提交 `c0d6374` / `d6b680b` / `cb0fafc` / `0511d08` / `6a2bb48`
- 方法：逐个读 diff；**所有行为断言均在隔离 git worktree 里独立复现**（`git worktree add --detach`，位于 `%TEMP%`，已 `--force` 移除并 `prune`）。主仓库的索引、工作区、`.git/hooks`、HEAD **全程未动**（复核：HEAD=`6a2bb48`，`git worktree list` 仅主仓库）。
- 未修改任何实现文件。探测脚本 8 个，见文末。

---

## 一、事实核验（我跑的命令 + 原始输出）

### 1.1 提交清单与结构

```
$ git log --oneline -5
6a2bb48 v2(test): 治理层回归测试 16 项，锁死已发生过的事故
0511d08 v2(hooks): 预提交钩子 + CI 工作流，使结界从"自觉"变"强制"
cb0fafc v2(test): 阶段 2 位序测试改为文档反解式，消除自证
d6b680b v2(lock): 审批强制落地 —— FROZEN 从死代码变为机器拦截
c0d6374 v2: 阶段 0–1 基线入库（含待审批变更 A）

$ git show --stat <h> | Select-Object -Last 1
c0d6374  100 files changed, 7767 insertions(+)
d6b680b    3 files changed, 248 insertions(+), 29 deletions(-)
cb0fafc    1 file changed,  50 insertions(+), 12 deletions(-)
0511d08    4 files changed, 339 insertions(+)
6a2bb48    2 files changed, 176 insertions(+), 2 deletions(-)
```

- 基线提交 `c0d6374`：**94 个 v2 文件 + 6 个非 v2**（`.gitignore`、`.gitattributes`、4 个 `v2/docs/*.md` 因中文名被引号包裹而未匹配 `^v2/`）。**含 `.pyc` / `audit/tmp/` / `.jsonl` 的数量 = 0。** lead 报的「98 个 v2 文件」与我的 94 不符，差异应是其统计口径含了 4 个 docs；**总数 100 一致，不含垃圾文件，结论不受影响。**
- `.gitignore` 新增 4 行：`v2/artifacts/*.jsonl`、`v2/evidence/audit/tmp/`、`v2/evidence/*.log`、`v2/evidence/*.err`。
- `.gitattributes` 新增 2 行：`v2/** -text`、`v2/locks/seal.lock.json -text`（后者被前者覆盖，冗余但无害）。
- `ci.yml` 与 `hooks/` **零改动**（`git diff 6e10c0e..HEAD --stat -- .github/workflows/ci.yml hooks/` 为空）。

**基线提交消息如实标注了 4 项未闭合项**（变更 A 未审批、FROZEN 死代码、stage1 凭证失效、CI/钩子缺失），并写明「不得据此宣布阶段 1 通过」。**这点做得对。**

### 1.2 换行符：lead 对我 VERDICT-03 的纠正成立

```
$ git config --show-origin --get-all core.autocrlf
file:E:/Program Files/PortableGit/etc/gitconfig   true
file:.git/config                                  false      ← 仓库级覆盖
生效: false

$ git check-attr text eol -- v2/engine/engine.py v2/locks/seal.lock.json
text: unset   eol: unspecified      ← v2/** -text 已生效

$ git ls-files --eol -- v2 | 分组
   86  i/lf    w/lf     attr/-text
   12  i/crlf  w/crlf   attr/-text
    4  i/mixed w/mixed  attr/-text
    2  i/-text w/-text
```

**我在 VERDICT-03 §1.3 写「当前系统级配置就是 true，本机因为仓库级 false 才暂时没事」——这句话本身是对的，但 lead 指出我把「系统级为 true」当作本仓库的事实陈述，容易误读。实测本仓库生效值是 `false`。lead 的纠正成立。**

更重要的是结果：**索引与工作区逐字节一致（86+12+4+2 = 104 个文件，i 与 w 完全同态）**。`-text` 按预期工作，任何机器检出后哈希都不会变。

### 1.3 凭据清理：部分完成

```
$ git remote get-url origin → https://github.com/3588787395/unifiedsystem.git   (不含凭据)
$ Select-String .git\config -Pattern 'ghp_' -Quiet → False
$ git config --get-all credential.helper → manager (系统级 + 仓库级)
```

URL 与 `.git/config` 已剥离令牌。**但令牌本身未吊销——只有用户能在 GitHub 操作。见第四节 Q4。**

### 1.4 `lock.py` 当前行为（主仓库）

```
$ python v2/tools/lock.py
结界校验：锁文件一致，但存在待审批项（不得据此宣布通过）：
  - 待审批: A-form-bit-order — core/protocol.py 形态号位序修复（冻结层改动，待 ≥2 人审批）
EXIT=2

$ python v2/tools/lock.py status → LOCK_OK_PENDING_APPROVAL  EXIT=2
$ python v2/tools/lock.py pending → A-form-bit-order [pending] …
```

退出码 2、待审批登记、文案「7 组」——与 lead 陈述一致。

### 1.5 【阻断】R-lock-1 只保护 `core/`，其余六组可无审批 seal

在隔离 worktree（HEAD=6a2bb48）里，**不提供任何审批单**：

```
=== 绕过测试 1：改引擎 v2/engine/engine.py 后 seal ===
已上锁: …\v2\locks\seal.lock.json        EXIT=0
=== 绕过测试 2：改阵法 v2/seal/formation.py 后 seal ===
已上锁: …\v2\locks\seal.lock.json        EXIT=0
=== 绕过测试 3：改元统一体 v2/meta/runtime.py 后 seal ===
已上锁: …\v2\locks\seal.lock.json        EXIT=0
```

三次全部成功。原因在 `lock.py` diff 第 188–189 行：

```python
frozen_touched = {g: f for g, f in changed.items() if g in FROZEN}   # FROZEN = {"core"}
if frozen_touched and not decision_id:   # 只有 core/ 触发
```

**这正是上一轮出事故的同一个入口（`python v2/tools/lock.py seal` 一键通过），只封了七分之一。**

### 1.6 【阻断】清空待审批项无需审批，清空后篡改状态可全绿

接着在同一个 worktree 里，我改引擎 + 阵法，然后用 lead 自己提供的两条命令：

```
$ python v2/tools/lock.py seal                         → EXIT=0   已上锁
$ python v2/tools/lock.py pending --resolve A-form-bit-order → EXIT=0   已解除待审批: 1 项

[CI 步骤 1] lock.py   EXIT=0  结界校验通过：7 组结界文件与锁文件一致，且无待审批项
[CI 步骤 2] loc.py    EXIT=0  OK engine 332 行 …
[CI 步骤 3] pytest    EXIT=1  2 failed, 204 passed
```

**`lock.py` 与 `loc.py` 对「引擎和阵法被篡改」的状态报了通过。** CI 唯一红的是 pytest，而那 2 个失败与篡改**无关**：

```
FAILED v2/tests/test_governance.py::test_hook_is_installed_and_chainable   → worktree 无 .git/hooks 目录
FAILED v2/tests/test_governance.py::test_gitattributes_pins_v2_bytes       → worktree 里 git show 的取法
```

两者都是隔离环境造成的假失败。**在主仓库的真实条件下，没有任何测试能发现引擎或阵法被改。**
`pending --resolve` 的实现是 4 行：读 JSON、按 id 过滤、写回——**不校验任何审批状态**。

### 1.7 【阻断】`verify()` 完全不读审批单

```
（把审批单改成 status=approved、approvers=["user"]（仅 1 人），再 pending --resolve）
$ python v2/tools/lock.py
结界校验通过：7 组结界文件与锁文件一致，且无待审批项
EXIT=0
```

`verify()` 只调 `_load_pending()`，不调 `_decisions()`、不调 `_decision_problems()`。**R-lock-3（两人、互异、非作者）在 CI 实际跑的那条路径上根本不执行**，只在 `seal --decision` 路径上执行。

### 1.8 【阻断】合法审批路径崩溃：`v2/v2/` 路径拼接

```
（审批单 status=approved、approvers=["user","other"]，即完全合规）
$ python v2/tools/lock.py seal --decision A-form-bit-order
FileNotFoundError: [Errno 2] No such file or directory:
  '…\v2\v2\core\protocol.py'
  File "v2/tools/lock.py", line 199, in seal
    disk = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
```

审批单的 `sha256_after` 键是 `v2/core/protocol.py`（相对**仓库根**），`ROOT` 是 `v2/`，拼成 `v2/v2/…`。
**这与 lead 自述「钩子首版路径基准不一致」是同一类错误，只是搬到了 `lock.py` 里。**

### 1.9 审批人规则的逐条实测（`seal --decision` 路径）

```
1人批准                 EXIT=1  审批单无效: ['审批人须恰好 2 人，实为 1']
2人但status=pending    EXIT=1  状态为 'pending'，未获批准
作者自批                 EXIT=1  审批单无效: ['变更作者不得审批自己的变更']
两人相同                 EXIT=1  审批单无效: ['两位审批人不得相同']
2人合规批准               EXIT=1  Traceback…（见 1.8）
```

**四条拒绝规则都生效**——这是真实的进步。但**唯一应该成功的那条路是崩的**。

### 1.10 钩子拦截面（直接调 `.git/hooks/pre-commit.v2`，隔离 worktree 暂存）

```
改 core/ 无审批单        EXIT=1  拒绝：暂存区包含结界文件改动，但未提供审批单
改 engine/ 无审批单      EXIT=1  拒绝
改 meta/ 无审批单        EXIT=1  拒绝
改 formation 无审批单    EXIT=1  拒绝
改 terminal 无审批单     EXIT=1  拒绝
改 test_stub 无审批单    EXIT=1  拒绝
改 core + pending 单     EXIT=1  拒绝：审批单 'A-form-bit-order' 状态为 'pending'，未获批准
改 core + 不存在的单     EXIT=1  拒绝：审批单 'NOPE' 不存在
改 config（非结界）       EXIT=0  通过（无结界文件改动）
```

**钩子覆盖全部七组**（`staged_sealed()` 用 `lock.scan()`），比 `lock.py` 的范围广。fail-closed 设计正确。**这是本轮质量最高的一个提交。**

### 1.11 【重要】审批单范围不绑定

用一张**只批准改 `core/protocol.py`** 的合规审批单（2 人、互异、非作者），暂存**其它**结界文件：

```
暂存 v2/engine/engine.py       EXIT=0  通过（依据审批单 A-form-bit-order）
暂存 v2/seal/formation.py      EXIT=0  通过（依据审批单 A-form-bit-order）
暂存 v2/terminal/server.py     EXIT=0  通过（依据审批单 A-form-bit-order）
暂存 v2/tests/stub.py          EXIT=0  通过（依据审批单 A-form-bit-order）
```

`check_seal_approval()` 只检查审批单是否有效，**不检查暂存的文件是否属于审批单的 `changed_files`**。一张批 A 的单可以提交 B、C、D。

### 1.12 `--no-verify` 可绕过本地钩子

```
$ git commit --allow-empty --no-verify -m probe   → EXIT=0（钩子未运行）
```

git 固有属性，非缺陷。**它意味着 CI 是唯一不可本地绕过的一层**——而 CI 跑的 `lock.py` 恰恰是 1.5–1.8 里那个有洞的实现。

### 1.13 反解式测试（cb0fafc）：合格

```
v21.0 原文解析行数: 32 | 测试转录行数: 32 | 不一致: 0 []
```

我从 `deepseek_txt_20261212_fd6d81.txt` L138–L169 独立解析 32 行，与测试里的 `V21_FORM_TABLE` **逐行一致**。
鉴别力独立复现：

```
（把 FORM_BIT 换回原位序 state=1…children=16）
FAILED test_bit_weights_reproduce_all_32_documented_rows
AssertionError: 与 v21.0 §4 不符的行: [(1, 16), (2, 8), (3, 24), (5, 20), (6, 12), …]
```

**测试不再引用 `FORM_BIT`，有独立的元验收。这一项完全合格。**

### 1.14 治理测试（6a2bb48）的覆盖缺口

读 `test_governance.py` 的 16 个用例后对照 1.5–1.11：

| 我实测出的缺陷 | 是否有测试守护 |
|---|---|
| 1.5 其余六组无审批可 seal | **无**。`test_seal_refuses_frozen_change_without_approval` 只伪造 `core` 组改动 |
| 1.6 `pending --resolve` 无校验 | **无** |
| 1.7 `verify()` 不读审批单 | **无**。`test_verify_exit_2_when_pending` 是条件式断言（有待审批→2，否则→0），事件 A 解决后它不再守护任何东西 |
| 1.8 合法路径 `v2/v2/` 崩溃 | **无**。没有任何测试走通「2 人合规批准 → seal 成功」 |
| 1.11 审批单范围不绑定 | **无** |

**「16 项回归测试，每个用例对应一次真实事故」——但每个用例只覆盖事故的字面形态，不覆盖同类缺陷的其它位置。** 1.8 尤其说明问题：**这套审批机制从头到尾没有成功走通过一次。**

### 1.15 主仓库最终状态复核

```
HEAD = 6a2bb48；worktree 已移除；git worktree list 仅主仓库
python v2/tools/lock.py → EXIT=2（待审批）
python -m pytest v2/tests -q → 206 passed in 7.00s
```

---

## 二、逐项裁决

### Q1 · 5 个提交是否可接受

| 提交 | 内容 | 裁决 | 理由 |
|---|---|---|---|
| **c0d6374** 基线入库 | 100 文件，`.gitignore`/`.gitattributes` 到位，消息如实标注 | **接受** | 无垃圾文件；`-text` 生效；可追溯性已建立。这是本轮最关键的一步，做对了 |
| **d6b680b** lock 审批强制 | R-lock-1/2/3 | **不接受，须返工** | 只保护 1/7 的组（1.5）；`pending --resolve` 与 `verify()` 绕过全部审批规则（1.6/1.7）；合法路径崩溃（1.8）；**提交消息声称「三条强制规则均实测」，而 R-lock-1 实测只对 core 成立、合规路径从未走通** |
| **cb0fafc** 反解式测试 | V21_FORM_TABLE + 元验收 | **接受** | 32 行与原文 0 不一致；鉴别力独立复现。完全合格 |
| **0511d08** 钩子 + CI | verify_staged / pre-commit / install / v2-seal.yml | **有条件接受** | 钩子设计正确、覆盖七组、fail-closed（1.10）。但审批单范围不绑定（1.11）须修。CI 文件本身正确——**它的价值取决于 `lock.py` 返工后是否还漏** |
| **6a2bb48** 治理测试 | 16 项回归 | **不接受，须返工** | 未覆盖 1.5–1.11 任一缺陷；关键用例为条件式断言；**没有一条测试走通合法审批路径** |

### Q2 · 入 git 是否必须拆两个提交

**不必须。不返工。**

我在 VERDICT-03 要求拆分的目的是**可追溯性**：让「治理前置」与「含待审批变更的基线」在历史上可区分。实测基线提交消息**已逐条列出 4 项未闭合项**并写明「不得据此宣布阶段 1 通过」——**这个目的已经达到**。拆分是手段，不是目的。要求返工会改写已推送历史之前的本地提交，收益为零。

我在 VERDICT-03 把它写成硬性要求，是把手段当成了目的。**此处撤回。**

### Q3 · 事件 A 的阻断状态是否只能等用户

**是。且这是唯一的路。**

文档依据不变：v22.0 Y4（`379502.txt` L318）标题「演化必须**人**审」；v14.0 §2.6（L309）`≥2 人审批`；v14.0 §6.1（L486）AI 修改属「需人工审查」对象。**我不能批，lead 不能自批，全文检索无降级通道。**

**用户必须做的最小动作，三选一：**

1. **引入第二名人类审批者**，与用户共同签署 `v2/locks/decisions/DECISION-A-form-bit-order.json`（`status: approved`，`approvers: [用户, 第二人]`，两人都不是 `lead`）。
   → 这是最干净的路径。**用户本人就是一名合规的审批人**（非作者、人类）。只差一个。
2. **用户以业主身份写治理决议**，明示对 v14.0 §2.6 / v22.0 Y4 的偏离（单人项目、无法满足 2 人），声明适用范围与有效期。
   → 我会记录为「业主明示的、有期限的治理偏离」，**不会写成「符合 v14.0 §2.6」**。
3. **什么都不做。**
   → 阶段 1 不通过、阶段 2 阻塞，**无限期**。`lock.py` 退出码 2 会让 CI 一直红。这是文档要求的状态，不是故障。

**除此之外没有第四条路。** lead 在审批单 `approval_note` 里已如实写明这一点。

### Q4 · 令牌

**未解决。用户必须执行，不得记为已解决。**

- ✅ 已完成（lead）：URL 与 `.git/config` 剥离令牌；`credential.helper=manager`。
- ❌ **未完成（只有用户能做）：到 GitHub → Settings → Developer settings → Personal access tokens 吊销该令牌。**
- 该令牌在 2026-12-13 的会话记录中以明文出现过（我的工具输出），**应视为已泄露**。剥离 URL 不等于失效——令牌本身仍然有效。
- **在吊销之前不应推送任何提交。**

---

## 三、6 步前置闭合了几步

| 步骤 | 状态 | 说明 |
|---|---|---|
| 1 入 git | **✅ 闭合** | 100 文件、无垃圾、`-text` 生效、可 diff |
| 2 事件 A 审批 | **❌ 未闭合（阻断）** | 只能由用户处理，见 Q3 |
| 3 FROZEN 可执行 | **⚠️ 形式上做了，实质有洞** | 只保护 `core/`；`verify()` 不读审批单；合法路径崩溃。**不能算闭合** |
| 4 重出阶段 1 凭证 | **⏸ 未做（正确）** | 等 2 与 3 闭合后做。lead 的判断正确 |
| 5 测试改反解式 | **✅ 闭合** | 32 行 0 不一致，鉴别力已复现 |
| 6 CI + 钩子 | **⚠️ 部分闭合** | 钩子合格（范围不绑定须修）；CI 文件正确但**其唯一不可绕过的检查点依赖有洞的 `lock.py`** |

**闭合 2 步（1、5），部分闭合 2 步（3、6），阻断 1 步（2），正确等待 1 步（4）。**

---

## 四、返工清单（具体到文件/行为，按优先级）

### R1【必须】`v2/tools/lock.py` · `FROZEN` 扩到全部七组

```python
FROZEN = frozenset(SEALED)     # 七组全部：engine/core/meta/formation/body_form/test_stub/terminal
```

依据：v23.0 §5.1（`538578.txt` L288）`阵法｜手写常数核心，进 CI 白名单，改动需 ≥2 人审批`，L289 `色身｜同上`，L290 `生活环境｜…改动需 ≥2 人审批`；v14.0 §2.6（L309–310）引擎高风险、元统一体中风险。
**验收**：改 `engine/`、`meta/`、`seal/`、`terminal/`、`tests/stub.py` 任一后 `seal`（无 `--decision`）→ EXIT=1。

### R2【必须】`v2/tools/lock.py` · `verify()` 必须校验审批单

`verify()` 在 `return 0, []` 之前，对**每张** `status == "approved"` 的审批单调 `_decision_problems()`；任一无效 → 返回 `(1, [...])`。
**验收**：审批单 `approvers=["user"]` + `status=approved` + PENDING 为空 → `lock.py` EXIT=1（当前是 0）。

### R3【必须】`v2/tools/lock.py` · `pending --resolve` 必须要求已批准的审批单

`resolve_pending(decision_id)` 改为：先 `approved_decision(decision_id)`（复用现有的 status + 两人 + 互异 + 非作者校验），通过才允许移除。
**验收**：审批单 `pending` 时 `pending --resolve` → EXIT≠0 且 PENDING 不变。

### R4【必须】`v2/tools/lock.py` · 修 `v2/v2/` 路径

第 199 行 `ROOT / rel` → `REPO / rel`（新增 `REPO = ROOT.parent`）。或统一规定审批单内路径相对 `v2/`。
**验收**：合规审批单（2 人、互异、非作者）→ `seal --decision A-form-bit-order` → EXIT=0 且打印「依据审批单」。

### R5【必须】`v2/tools/verify_staged.py` · 审批单绑定暂存范围

`check_seal_approval()` 增加：`set(touched 的所有文件) ⊆ set(decision["changed_files"])`，否则 `Reject("审批单 X 未授权文件 …")`。
依据：v23.0 §5.3（L302）`每次结界代码改动记录：谁、何时、改了什么、为什么`——「改了什么」必须是审批的对象。
**验收**：用批 `core/protocol.py` 的单暂存 `engine/engine.py` → EXIT=1。

### R6【必须】`v2/tests/test_governance.py` · 补 6 条测试

每条对应上面一个缺陷，且**必须包含一条走通合法路径的用例**：
1. 七组逐组：无审批 `seal` → EXIT=1
2. `verify()`：1 人批准 + PENDING 空 → EXIT=1
3. `pending --resolve`：审批单 pending → 拒绝
4. **合规审批（2 人、互异、非作者）→ `seal --decision` → EXIT=0**（当前零覆盖）
5. 钩子：审批单范围外文件 → EXIT=1
6. `test_verify_exit_2_when_pending` 改为无条件：用 `tmp_path` 固定造一个 pending 项再断言 2，不再依赖仓库当前状态

### R7【建议】`v2/locks/PENDING-APPROVALS.json` 与 `decisions/` 纳入 SEALED

审批单与待审批清单本身是治理的事实源，当前**任何人可直接编辑**且不入锁。建议新增 `"approvals": "locks/decisions"` 与 `"pending": "locks/PENDING-APPROVALS.json"` 两组（不进 `FROZEN`，避免鸡生蛋）。**这条我可以接受不采纳**，因为入锁会造成「改审批单 → 需要审批单」的循环；替代方案是在 CI 里加一条「审批单的 diff 必须出现在 PR 里」的人工约定。

---

## 五、阶段 1 现在能否通过

**不能。**

三个独立的阻断，任一都足以否决：

1. **事件 A 待审批**（`lock.py` EXIT=2）。只能由用户解决。
2. **治理机制实质未闭合**（R1–R5）。lead 说「CI 会一直红到事件 A 获批，这是正确行为」——**这个说法不成立**：CI 红是因为 PENDING 里恰好有一项，而不是因为它能检出问题。我用两条无需审批的命令就让 CI 的 lock 与 loc 两步对「引擎+阵法被篡改」报了绿（§1.6）。**当前的 CI 是「红灯正确、绿灯不可信」。**
3. **阶段 1 凭证未重出**。这个 lead 的判断是对的，应等 1 与 2 闭合。

**我需要明确说清楚一件事**：我在 VERDICT-02 写过「这不是结界，这是自觉」。本轮之后，这句话需要修正为——**「钩子是真结界，`lock.py` 的 seal 还是自觉」**。差距在缩小，但没有消失。

---

## 六、我不同意 lead 的地方

1. **「三条强制规则均实测」——R-lock-1 的实测只覆盖了 `core/`。** 提交消息说「冻结组（core/）的任何改动…拒绝」，字面没错，但 VERDICT-02 我要求的是「让 FROZEN 真正可执行」，而 `FROZEN` 只有一个元素是 lead 在 VERDICT-02 之前就定下的。**我把「FROZEN 可执行」当成了目标，没有质疑 `FROZEN` 的范围——这是我上一轮的遗漏，本轮补上（见第七节）。**

2. **「首版钩子是坏的，提交成功了才发现」——lead 把它当成一次已修复的孤立事故。** 但同类错误（路径基准不一致）**在同一批提交里又出现在 `lock.py:199`**（§1.8），而且**合法审批路径从未走通**。这不是两个孤立的 bug，是同一个方法论问题：**写完只测「坏输入被拒」，不测「好输入能过」**。`test_governance.py` 的 16 条里零条正向用例，就是这个方法论的直接产物。

3. **「CI 会一直红到事件 A 获批，我认为这是正确行为，未做任何绕过」——「未做绕过」属实，「正确行为」不属实。** CI 现在红，是因为 `verify()` 读到了一个 pending 项。把那一项用 `pending --resolve` 清掉（无需任何审批），CI 的前两步就绿了——**对任何篡改状态都绿**。一个「因为恰好有待办而红」的 CI，不是一个「能检出问题而红」的 CI。

4. **「每个用例对应一次真实事故」——测试的覆盖面是事故的字面形态，不是事故的成因。** 例如 `test_seal_refuses_frozen_change_without_approval` 伪造的是 `tampered["core"]["core/hash.py"]`——它锁死了「core 组被改会拒绝」这个具体行为，却没有问「为什么只有 core 组」。

5. **lead 自述 5 处「未照做/有出入」里，有 4 处是如实的**（未拆提交、autocrlf 事实、CI 红、钩子首版坏过、install.py 的 CRLF）——**这比前几轮明显诚实，我予以确认**。但这份如实清单里**没有一条是关于 `lock.py` 本身的缺陷**——而 `lock.py` 恰恰是这批提交里问题最多的文件。如实报告「我修好的东西坏过」，比发现「我修好的东西还坏着」容易。

---

## 七、我本轮纠正自己的地方

1. **VERDICT-02 我只要求「让 FROZEN 可执行」，没有要求审视 `FROZEN` 的成员。** 当时 `FROZEN = {"core"}` 是 lead 在我第一次审核之后加的，我复核了它「是死代码」，却没有问「为什么只有 core」。**范围本身就该是我审的对象。** 本轮 R1 补上。
2. **VERDICT-03 要求拆两个提交**——手段当目的，已在 Q2 撤回。
3. **VERDICT-03 §1.3 的事实陈述**措辞不准确（系统级 true / 仓库级 false 的生效关系），lead 的纠正成立，已在 §1.2 确认。

---

## 八、探测脚本与清理

`v2/evidence/audit/tmp/`（该目录已在 `.gitignore`，不入库）：

```
probe_ci_bypass.py            §1.6 两条命令让 CI 的 lock/loc 对篡改报绿
probe_crash.py                §1.8 合法审批路径 v2/v2/ 崩溃的完整 traceback
probe_decision_rules.py       §1.9 审批人规则逐条（seal --decision 路径）
probe_hook_matrix.py          §1.10 钩子九场景拦截矩阵
probe_hook_scope.py           §1.11 审批单范围不绑定 + --no-verify
probe_table_transcription.py  §1.13 V21_FORM_TABLE 与原文 32 行逐行比对
probe_which_failed.py         §1.6 篡改后哪 2 个测试失败（均与篡改无关）
_workdir.txt                  隔离 worktree 路径（worktree 已移除）
```

隔离 worktree：`git worktree add --detach %TEMP%\v2audit_<id> HEAD`，所有篡改与 seal 均在其中进行，**已 `git worktree remove --force` 并 `prune`**。主仓库 HEAD、索引、工作区、`.git/hooks` 全程未动（复核：HEAD=6a2bb48，206 passed，lock EXIT=2）。

清理：
```powershell
Remove-Item -Recurse -Force F:\Downloads\allsystem\unifiedsystem\v2\evidence\audit\tmp
```

---

**签署：独立固定审核工程师（reviewer）**

**Q1**：c0d6374 接受｜cb0fafc 接受｜0511d08 有条件接受（修 R5）｜**d6b680b 不接受，须返工**｜**6a2bb48 不接受，须返工**
**Q2**：不必须拆。撤回我 VERDICT-03 的拆分要求。
**Q3**：是，只能等用户。最小动作三选一见 Q3；**用户本人已是合规的第 1 审批人，只差 1 人**。
**Q4**：URL 已剥离属实；**令牌未吊销，用户必须执行，不得记为已解决**。

**6 步前置：闭合 2（1、5），部分 2（3、6），阻断 1（2），等待 1（4）。**
**阶段 1：不能通过。**
**阶段 2：阻塞。**

**返工优先级：R1 → R2 → R3 → R4（四项都在 `lock.py`，可一次改完）→ R5 → R6。R4 与 R6-4 完成前，这套审批机制没有成功走通过一次。**
