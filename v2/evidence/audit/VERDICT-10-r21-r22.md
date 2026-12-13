# 审核裁决 #10 · R21/R22 复核（a39fd0a）

- 审核人：独立固定审核工程师（reviewer）
- 裁决时间：2026-12-13（Asia/Shanghai）
- 被审对象：提交 `a39fd0a`（基于 `c35bfeb`），对应 VERDICT-09 的 R21、R22
- 方法：读 diff + 独立复现（隔离 git worktree 检出 `a39fd0a`）。worktree 已清除（复核：`git worktree list` 仅主仓库，残留 0）。主仓库 HEAD、索引、工作区、`.git/hooks` 全程未动（HEAD=`a39fd0a`，`263 passed`，`lock.py` EXIT=2）。
- 未修改任何实现文件。探测脚本 4 个，见文末。
- VERDICT-09 入库完整性：库内 blob 与工作区一致，内容未被改动。

---

## 一、事实核验

### 1.1 提交

```
$ git log --format='%h %ci %s' -1
a39fd0a  2026-12-13 19:26:43 +0800  v2(lock): R21/R22 —— 基线移出被审对象；验收命题必须声明运行场景

$ git show --name-status --format= a39fd0a
M  .github/workflows/v2-seal.yml
M  v2/evidence/audit/README.md
A  v2/evidence/audit/VERDICT-09-r19-r20.md
A  v2/evidence/audit/acceptance/A-20261213-R21.log
M  v2/evidence/audit/acceptance/run_acceptance.py
M  v2/tests/test_governance.py
M  v2/tests/test_lock_rework.py
M  v2/tools/archive.py
M  v2/tools/lock.py
```

主仓库：
```
python -m pytest v2/tests -q  → 263 passed in 10.49s   （上轮 261）
python v2/tools/lock.py status → LOCK_OK_PENDING_APPROVAL  EXIT=2
```

### 1.2 R21 核心 · 基线确实移出被审对象

`baseline_lock()` 的实际代码体（去掉 docstring）经 `inspect.getsource` 核验：

```
实际代码含 'git' / 'HEAD' 字样? False
```

函数只读 `os.environ["V2_BASELINE_LOCK"]` 指向的基线文件。本地不设该变量 → 返回 `None` → `verify()` 差量检查返回 1（fail-closed）。

**攻击 δ（已提交 + 伪造锁 + 零单），用可信 base 锁作基线：**

```
提交后 HEAD = a9d423c（锁已是伪造版）
无基线（本地默认）    EXIT=1  结界校验失败：
有可信 base 锁        EXIT=1  - engine/engine.py: 锁的变化未经批准（外部基线 base-lock.json）
```

**与 VERDICT-09 §1.5 对照：原「已提交 + 手写锁 → EXIT=0 放行」→ 现 EXIT=1 且点名文件。R21 的命题成立。**

**合法流程（已提交 + 合规单 + 可信 base）：**

```
合法改动 + 合规审批单（已提交）+ 可信 base → verify EXIT=0  结界校验通过
同一场景但单批准的是别的哈希               → verify EXIT=1  「当前内容未被任何一张已批准的审批单批准」
```

### 1.3 fail-closed

```
基线文件不存在      EXIT=1  基线文件不可读 … fail-closed
非法 JSON           EXIT=1  基线文件无法解析 … fail-closed
非对象（[1,2,3]）   EXIT=1  基线文件格式非法（须为对象）… fail-closed
```

**三种无效基线全部 EXIT=1。** 注意：fail-closed 消息在输出里出现两次「fail-closed」（函数返回值与 `check_lock_delta` 拼接），文字冗余但语义正确。

### 1.4 CI 侧（`.github/workflows/v2-seal.yml`）

```
checkout: actions/checkout@v4 with fetch-depth: 0
导出可信基线锁步骤：
  BASE = pull_request.base.sha（PR）/ github.event.before（push）
  BASE 全零或空 → {}（新分支首推）
  BASE 处有锁 → git show "$BASE:v2/locks/seal.lock.json" → /tmp/base-lock.json
  BASE 提交存在但无锁 → {}（早期提交）
  BASE 不可解析 → ::error:: + exit 1（fail-closed）
  echo "V2_BASELINE_LOCK=/tmp/base-lock.json" >> $GITHUB_ENV
```

工作流注释写明：「fetch-depth 2 对 force-push 不充分；本仓库取 0；抗 force-push 的完整方案是分支保护，工具层不替代它」。

**文档依据**：v12.0（`deepseek_txt_20261211_dccfef.txt` L373–374）`R6 引擎核心 diff 为空｜改引擎→失败`、`R7 元统一体行数不因新增业务增长`；v23.0（`538578.txt` L288）`阵法｜手写常数核心，进 CI 白名单`、L297 `预提交钩子：检测结界代码是否被改，改了直接拒绝提交`。**文档只要求「CI 白名单 / 校验」，未规定 fetch-depth 的具体值。** 此处属文档未规定的实现选择。

### 1.5 `archive.py` 的本地 HEAD 基线

```
archive.py 新增 local_baseline_env()：
  git show HEAD:v2/locks/seal.lock.json → 临时文件
  返回 {"V2_BASELINE_LOCK": <temp>}，只传给本地 lock 校验这一种调用
docstring 明示：「本地归档时显式导出 HEAD 锁作基线——调用方可见的声明，不是工具默默采用；
                CI 的基线来自 base sha」
```

**区分成立**：`lock.py` 本身不再隐式取 HEAD；显式用 HEAD 的是调用方（`archive.py`），且写进了文件 docstring。这与 R21「工具不默默取、调用方显式声明」的要求一致。

文档未规定本地归档应使用何种基线——**文档未规定**。我接受这个区分，依据是 R21 的规格本身（基线必须显式、可见），而非某条文档原文。

### 1.6 R22 · 场景前缀

```
验收日志场景前缀统计：
  暂存区              4 条
  本地脏工作区        6 条
  CI 已提交检出       4 条
  (无场景前缀)        5 条
```

新增的已提交场景族：

```
[PASS] [CI 已提交检出] R21-a  攻击 δ 已提交（伪造锁+零单）→ verify 拦截
[PASS] [CI 已提交检出] R21-a  … 消息点名 engine/envelope.py 未经批准
[PASS] [CI 已提交检出] R21-b  合规改动已提交 → verify 放行 · seal EXIT=0（合规单已批准）
[PASS] [CI 已提交检出] R21-b  合规改动已提交 → verify 放行
```

**R21 的核心场景（已提交 + 伪造锁 / 已提交 + 合规）首次被验收覆盖。** 这弥补了 VERDICT-09 §1.7 我指出的「15/15 全绿但命中的是 CI 不会出现的场景」。

5 条无前缀的用例是上一轮遗留的 R8-a/b/c/d（描述里含「钩子识别到暂存的结界文件」，语义明确属暂存区）和 R19 前置断言。验收器 `check()` 并未强制前缀——R22 要求「每条用例加前缀」，**严格说 4 条 R8 用例未标注**。这是格式一致性问题，不影响验收有效性（R22 的目的是让命题可判场景，这 4 条的描述已自带场景信息）。

### 1.7 时间证据

```
提交 a39fd0a:                              19:26:43
A-20261213-R21.log mtime:                  19:22:49
run_acceptance.py mtime:                   19:01:10
v2/tests/test_lock_rework.py mtime:        19:17:05
v2/tests/test_governance.py mtime:         19:12:54
v2/tools/archive.py mtime:                 19:04:36
v2/tools/lock.py mtime:                    18:08:31
```

被测文件 mtime 全部不晚于日志，日志早于提交 3 分 54 秒。**「验收先于提交」继续可由文件 mtime 独立核对，R12 保持闭合。**

---

## 二、逐项裁决

### 1 · `a39fd0a` 是否接受；R21、R22 是否闭合

| 项 | 裁决 |
|---|---|
| **R21** | **闭合。** 基线移出被审对象（实测代码不再取 git/HEAD）；攻击 δ 已提交场景被拦（EXIT=1）；合法场景放行；三种无效基线 fail-closed；CI 用 base sha 导出、不可解析即失败；本地 HEAD 基线由调用方显式声明 |
| **R22** | **基本闭合。** 三类场景前缀已落地，关键是「CI 已提交检出」场景首次覆盖。4 条遗留 R8 用例未加前缀，属格式瑕疵，非阻断 |

**`a39fd0a`：接受。** VERDICT-09 §1.5 的核心缺陷已修，且修法符合我 R21 规格中「基线必须来自被审对象之外」的要求。

### 2 · `fetch-depth: 0` 的选择

**可接受。**

- 文档只要求「结界代码进 CI 白名单」（v23.0 §5.1 L288）与 CI 校验（v12.0 L373–374），**未规定 shallow/full clone**。此处属文档未规定的实现选择。
- 我在 VERDICT-09 R21 写的是「`fetch-depth: 2` 对 force-push 不充分；若要求抗 force-push 需 0 或分支保护，任一种都可接受，但必须写明」。lead 选 0 并在工作流注释写明「抗 force-push 的完整方案是分支保护，工具层不替代它」——**符合我的要求**。
- 0 比 2 更强（完整历史，base sha 恒可解析），代价是 clone 体积；本项目体量小，lead 已说明。无异议。

### 3 · 本地 HEAD 基线的区分

**可接受。**

R21 的规格是「工具不默默取基线，调用方显式声明」。`archive.py` 的 `local_baseline_env()` 通过环境变量显式传入，并在 docstring 声明「本地归档信任 HEAD」。这与工具内部隐式取 HEAD 有本质区别：前者可被审计、可被替换、调用方知情；后者不可见。

文档未规定本地归档的基线选择——**文档未规定**，故我以 R21 规格（而非文档原文）判定其合规。

### 4 · 6 步前置现状

| 步骤 | 状态 |
|---|---|
| 1 入 git | 闭合 |
| 2 事件 A 审批 | **阻断**（只能由用户解） |
| 3 FROZEN 可执行 | 闭合 |
| 4 重出阶段 1 凭证 | 等待 2 |
| 5 测试改反解式 | 闭合 |
| 6 CI + 钩子 | **闭合。** VERDICT-08 的保留项（CI 拦不住零审批+手写锁）本轮 R21 已真正堵住 |

**闭合 4、阻断 1、等待 1。** 与 VERDICT-09 相同，但步骤 6 的保留项已从「声称已修但无效」变为「实测有效」。

### 5 · 阶段 1 能否通过

**不能。唯一阻断仍是事件 A。**

R21 是阶段 2 层面的阻断项（VERDICT-09 R21 定义为「阻断阶段 2、不阻断阶段 1」），现已解除。**现在阶段 1 与「通过」之间只剩事件 A 的审批凭证，以及其后必须重出的阶段 1 凭证。**

### 6 · 事件 A：用户必须做的最小动作

**现状未变：`lock.py` EXIT=2。R21 不改变签署流程**（我实测合规单 + 可信 base 的 verify EXIT=0）。

**用户本人就是合规的第一审批人，只差一个。** 推荐路径一：

- 用户 + 一名第二人类审批者，共同签署 `v2/locks/decisions/DECISION-A-form-bit-order.json`
- 第二人需读：审批单（约 1 页）+ VERDICT-02 §1.3（32/32 独立重算，约 1 页）
- 必填：
  - `"status": "approved"`
  - `"approvers": ["<用户姓名>", "<第二审批人姓名>"]`——两人互异且都不是 `lead`
  - `"sha256_after": {"v2/core/protocol.py": "02c3231e3b15f571d4c5cd9b0b42a54a465807874a390e192d5fc3b319ee441b"}`
- 签署后 lead 执行 `python v2/tools/lock.py pending --resolve A-form-bit-order`，再 `python v2/tools/lock.py`（本地须按 R21 显式设置 `V2_BASELINE_LOCK`）应 EXIT=0
- 之后重出阶段 1 全部凭证

路径三（次选）：什么都不做，CI 保持红。路径二（不推荐）：业主治理决议，偏离永久留在审计时间线。

---

## 三、我纠正自己的地方

VERDICT-09 R21 我给出的规格（CI base sha + 外部基线 + fail-closed）本轮被正确实现并验证有效。**这次我没有规格错误需要纠正。** 但需记录：R22 我要求「每条用例加前缀」，而验收器未强制、日志仍有 4 条 R8 遗留用例未标注——我在 VERDICT-09 提出 R22 时没有 specify 是否对历史用例追溯适用。本轮我按「基本闭合、格式瑕疵、非阻断」判定，是我对这条要求的范围做了收敛解释，记录在此。

---

## 四、我不同意 lead 的地方

本轮没有需要退回的分歧。一点提醒：

**R21 使若干既有测试失效，lead 的修法是「sandbox 夹具默认注入夹具建立时的磁盘状态为基线」。** 我在 §1.2 验证了攻击 δ 与合法流程都用 worktree 外置的 base 文件，这些关键场景没有被夹具基线掩盖。但**「夹具自动注入基线」本身是一个值得警惕的模式**——它让测试里的 `verify()` 永远有基线，从而可能掩盖「生产环境缺基线时 fail-closed」的情形。lead 单独加了 `test_r21_verify_fails_closed_without_baseline` 并修了两次才通过，说明他意识到了这一点。我接受这个处置，但提醒：**任何「默认注入」都应伴随一条「不注入时」的对照用例**，否则 fail-closed 会在测试里被系统性掩盖。

---

## 五、返工清单（更新）

| 项 | 状态 |
|---|---|
| R1–R22 | **全部闭合**（R22 有 4 条遗留用例未加场景前缀，格式瑕疵，非阻断） |
| R23（新，建议，非阻断） | 验收器 `check()` 强制每条用例带 `[场景]` 前缀；补标 4 条遗留 R8 用例。目的：让 R22 从「基本闭合」变为「完全闭合」 |
| R24（新，建议，非阻断） | 对「夹具默认注入基线」的模式加一条固定对照：每个用 `verify()` 的测试族都有一条「显式清空基线 → EXIT=1」用例，防止 fail-closed 在测试里被掩盖 |

**当前已无阻断阶段 1 的技术项。唯一阻断是事件 A 审批（用户行为）与其后的凭证重出。**

---

## 六、探测脚本与清理

`v2/evidence/audit/tmp/`（已在 `.gitignore`）：

```
p10_r21.py    §1.2  攻击 δ 已提交场景 + 基线来源核验
p10_r21b.py   §1.2  合法流程对照 + fail-closed（首次探针受 git clean 影响，结果不用）
p10_r21c.py   §1.2  合法改动 + 合规单已提交场景（重测有效版本）
_workdir.txt  隔离 worktree 路径
```

隔离 worktree `d:\Temp\v2audit_*` 已 `reset --hard`、`clean -fd`、`worktree remove --force`、`prune`；残留 0。主仓库终态：HEAD=`a39fd0a`，`263 passed`，`lock.py` EXIT=2。

清理：
```powershell
Remove-Item -Recurse -Force F:\Downloads\allsystem\unifiedsystem\v2\evidence\audit\tmp
```

---

**签署：独立固定审核工程师（reviewer）**

**`a39fd0a`：接受。R21 闭合，R22 基本闭合（4 条遗留用例未加场景前缀，格式瑕疵，非阻断）。**
**fetch-depth: 0：可接受**（文档未规定具体值；符合 VERDICT-09 R21「任选但须写明」的要求）。
**本地 HEAD 基线由 archive.py 显式声明：可接受**（符合「工具不默默取、调用方显式声明」）。
**6 步前置：闭合 4、阻断 1、等待 1；步骤 6 的保留项已实测堵住。**
**阶段 1：不能通过。唯一阻断是事件 A 审批与其后的凭证重出。**
**事件 A**：用户 + 一名第二人类审批者共同签署；`status: approved`；`approvers` 两人互异且非 `lead`；`sha256_after` 填 `02c3231e3b15f571d4c5cd9b0b42a54a465807874a390e192d5fc3b319ee441b`；签署后 `pending --resolve` → `lock.py`（本地须显式设 `V2_BASELINE_LOCK`）EXIT=0 → 重出阶段 1 凭证。
