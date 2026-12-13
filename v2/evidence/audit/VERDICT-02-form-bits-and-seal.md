# 审核裁决 #2 · 事件 A–E 与阶段 1/阶段 2 准入

- 审核人：独立固定审核工程师（reviewer）
- 裁决时间：2026-12-13
- 被审对象：阶段 1 收尾后的 5 项操作（事件 A–E）
- 纪律：本裁决只依据「文档原文 + 实测代码事实」；不采信实现者陈述的任何结论。
- 复跑环境：`F:\Downloads\allsystem\unifiedsystem`，Windows + PowerShell，Python 3.11。

---

## 一、事实核验（实测命令与原始输出）

### 1.1 基线三件套

```
$ python v2/tools/lock.py
结界校验通过：六类结界文件与锁文件一致
EXIT=0

$ python -m pytest v2/tests -q
193 passed in 8.38s

$ python v2/tools/loc.py
  OK  engine       332 行  常数(无死数)
  OK  meta         415 行  ≤660
  OK  seed         157 行  ≤800
  OK  formation    210 行  ≤300
  OK  body_form    104 行  ≤200
  OK  stub          27 行  ≤100
EXIT=0
```

**与上一轮对比**：引擎 343→**332**（回到阶段 0 基线）、元统一体 464→**415**（低于阶段 0 的 429）、
测试 115→**193**。即：上一轮我判定越界的 `engine/engine.py`、`engine/bus.py`、
`meta/resolver.py`、`meta/runtime.py` 四处改动**已按我的修复路径回退/迁出**。

### 1.2 锁文件逐文件哈希比对（`locks/seal.lock.json` vs 磁盘）

23 个文件**全部 OK，0 差异**。锁文件组为 7 组：
`body_form / core / engine / formation / meta / terminal / test_stub`。

**关键事实（与事件 B 陈述不符）**：`core/protocol.py` 已被写入锁文件：
```
OK   core core/protocol.py   02c3231e3b15f571d4c5cd9b0b42a54a465807874a390e192d5fc3b319ee441b
```
即「未重封」的陈述不成立——**锁文件已包含改动后的 `core/protocol.py` 新哈希**，
`lock.py` 因此报“通过”。这是**把被改动的冻结文件按新内容盖上批准章**，
而不是“等待裁决后再封”。

### 1.3 事件 A：32 形态位序的文档核验（全表比对）

对 v21.0 §4 表格（`deepseek_txt_20261212_fd6d81.txt` L135–L170）的 **32 行**逐行重算：

```
原位序(state=1..children=16) 与 v21.0 表格一致的行: 8/32
  不一致样例(编号→实算): (1→16) (2→8) (3→24) (5→20) (6→12) (7→28) (8→2) (9→18)
现位序(children=1..state=16) 与 v21.0 表格一致的行: 32/32
```

当前实现实测（`v2/core/protocol.py`）：

```
FORM_BIT = {'children': 1, 'timer': 2, 'produce': 4, 'subscribe': 8, 'state': 16}
LEGAL 数量: 30    非法形态: [0, 16]
v21.0 断言: F01 纯组织=1 | F16 纯状态=16 | F04 纯源=4 | F06 定时源=6 | F18 纯池=18 | F12 纯算子=12
```

五类实际统一体的形态号（当前代码 vs 阶段 1 凭证）：

| 统一体 | 字段 | 阶段1凭证 | 现在 | v21.0 语义 |
|---|---|---|---|---|
| calc.ma20 | state,subscribe,produce | F07 | **F28** | 有状态算子 |
| meta.self | state,subscribe,produce,timer | F15 | **F30** | 有状态定时算子 |
| sink.factor | state,subscribe | F03 | **F24** | 状态汇 |
| src.bars | state,subscribe,produce,timer | F15 | **F30** | 有状态定时算子 |
| term.display | state,subscribe | F03 | **F24** | 状态汇 |

结论：现位序与 v21.0 语义**逐项吻合**；阶段 1 凭证 `stage1-report.json` 中记录的
`F07/F15/F03/F15/F03` 与任何一套编号都**不相符**（对照 v21.0：F07=定时源组、
F15=定时算子组，与 `calc.ma20` 实有的 `state+subscribe+produce` 矛盾）。
**该凭证已失效，且失效原因不止位序变更一项。**

### 1.4 事件 B：`FROZEN` 与 `core/` 入锁的执行事实

- `lock.py:27` 新增 `FROZEN = frozenset({"core"})`；
- **全文件仅第 27 行出现，`FROZEN` 从未被任何代码引用**（`Select-String FROZEN` 只命中定义行）。
  即“冻结层需 ≥2 人审批”这一语义**没有落地为任何可执行机制**；
- `lock.py:1` 与 `lock.py:76` 文案仍写「**六类**」，与 7 组实际不符；
- `v2/core/` 含 `hash.py`、`invariants.py`、`protocol.py`，其中 `protocol.py`
  承载 `REQUIRED_FIELDS/OPTIONAL_FIELDS/BIT_OF_FIELD/LEGAL_FORMS_BY_NUMBER/FORM_NAMES`
  —— 属 v14.0 §1.1 明列的「8 协议定义｜冻结」。

### 1.5 事件 C：阶段 2 的实际状态

```
$ python -m pytest v2/tests/test_stage2_fullspace.py -q
78 passed in 1.71s

各文件用例数: test_formation_block 37 / test_env_rules 18 / test_stage1_vertical 18 /
              test_body_form 17 / test_engine 12 / test_pipeline_e2e 9 /
              test_terminal_contract 4 / test_stage2_fullspace 78   = 193
```
- `v2/config/bodies/` 仍只有 5 个阶段 1 体，**无任何阶段 2 配置**；
- `v2/artifacts/` 仍只有阶段 1 的 6 个产物，**无阶段 2 产物**；
- `v2/evidence/stage2` **不存在**。

阶段 2 测试存在一处**自证式断言**（`test_stage2_fullspace.py:33–35`）：
```python
def test_bit_weights_match_documented_single_field_forms():
    assert FORM_BIT == {"children": 1, "timer": 2, "produce": 4, "subscribe": 8, "state": 16}
```
该用例把被测常量原样重抄一遍，**不读文档、不做反解校验**，任何位序都能通过。
它不能作为“位序符合 v21.0”的证据；本裁决的位序证据来自我 §1.3 的 32 行独立重算。

### 1.6 事件 D：可追溯性

```
$ git status --porcelain v2   →  ?? v2/
$ git ls-files v2             →  （空：0 个文件被跟踪）
$ Test-Path v2\.git           →  False
```
`v2/` 完全未纳入版本控制，且无独立仓库。**任何改动都无法被第三方 diff 复核**，
包括 SUBMISSION-02 声称的“修复前实现”。

### 1.7 结界闸门是否真的生效（我自己加的核验）

`spawn()` 现在位于 `v2/runtime/spawn.py`（结界外），第 81 行 `gate(config, ...)`；
`gate()` 先调 `seal.formation.validate`，再对每个体调 `seal.body_form.check_derivation`。
故意违规实测：

```
正常配置 gate: 通过
违规1(R3 未声明流): 拦截 ✓ -> 配置未过阵法（R3,R14）：R3@calc.ma20: 引用未声明流: NOPE
违规2(R7 ui空):     拦截 ✓ -> 配置未过阵法（R7）：R7@calc.ma20: ui 为空
违规3(F16 纯状态):  拦截 ✓ -> 配置未过阵法（R13,R14）：R13@calc.ma20: 形态 F00/F16 非法…
```

**上一轮我判定的最严重问题（业务体不过结界）已修复。** `meta/` 已不再 import `resources`；
`src.bars` 已改为订阅 `engine.to_bus`（纯配置线修改，`filter: {kind: TimerEvent}`）。

### 1.8 端到端与六件事复跑

```
spawn(推进时钟).run(25):
  src.bars  : {'skipped': 26, 'cursor': 25, 'emitted': 25}
  calc.ma20 : {'count': 24, 'last': 104.859749}
  sink      : {'written': 4, 'last': {... 'fill': 20}}
  timer     : {'renewals': 51, 'fired': 51, 'rejected': []}
  hasattr(engine,'max_rounds') → False      # 不动点循环已移除，step() 回到单轮

$ python v2/tools/evidence.py  → 5 个统一体 C1–C6 全 ✓，进度 5/5
$ python v2/cli.py verify      → {"ok": true, "mismatches": []}
```

### 1.9 治理机制的存在性（我加的核验）

- `.github/workflows/ci.yml`：只跑根目录 `python -m unittest discover -s tests` 与
  `tools/verify_artifacts.py`，**完全不涉及 `v2/`**（无 pytest、无 lock.py、无 loc.py）；
- `hooks/pre-commit` 与 `hooks/verify_staged.py` 存在，但 `.git/hooks/` 下**无任何已安装钩子**
  （仅 `*.sample`），且 `verify_staged.py` **不含任何 `v2`/`lock`/`seal` 字样**。

即 v23.0 §5.2 要求的「预提交钩子检测结界代码是否被改，改了直接拒绝提交」
与 §5.1 的「进 CI 白名单」，在 `v2/` 上**均未实现**。

---

## 二、逐项裁决

### 事件 A — 修改 `v2/core/protocol.py` 的 32 形态位序

- **【定性】真缺陷修复（事实成立）+ 流程不合规（未审批、且已自行重封）。**
  缺陷是真的：原位序对 v21.0 表格只有 **8/32** 行一致；`F16=纯状态`、`F01=纯组织`
  在原位序下分别算成 1 和 16，互换了。新位序 **32/32** 一致。这不是实现者编造的理由。
- **【文档依据】**
  - **v21.0 §4（`deepseek_txt_20261212_fd6d81.txt` L130–L174）**：`必填 3 字段（id/fn/ui）恒为有。
    可变 5 字段（state/subscribe/produce/timer/children）各有/无两态 → 2⁵ = 32 种基本形态`；
    L173：`非法形态仅 2 种（F00、F16）：无任何能力且无 children`。
  - **v21.0 是唯一给出 32 形态编号表的文档**：全文 32 行编号只出现在 fd6d81；
    `379502`(v22.0) L49、`538578`(v23.0) L73 仅**引用**「F00/F16 非法」，不重定义编号。
  - **v25.0（`25e7c7.txt` L168–L171，最高版本）** 给出 F16 的具体配置：
    `subscribe=[], produce=[], timer=[], children=[], state=有` → `惰性（F16 形态）`。
    这与 v21.0「F16=纯状态」**一致**，说明 v21.0 编号在最高版本中存续。
  - **版本优先级（裁决 C4，约束总表 L183）**：R1–R16 采用 v23.0 为最高版本；编号表只有 v21.0 有。
  - **v19.0 §4.3（`e364b5.txt` L181–L204）8bit 表示**：`bit0:id, bit1:fn, bit2:state,
    bit3:subscribe, bit4:produce, bit5:timer, bit6:children, bit7:ui`。
    **不冲突**：v19.0 L179 明写「三种表示语义等价。换表示 = 换编码，不换协议」，
    v19.0 的 8bit 是**字段掩码的编码**，不是「形态号 0–31 的编号方案」；
    且 v19.0 L193–197 的示例「纯池：0b11111110（全有）」与其「bit0..bit7」自相矛盾（发布缺陷），
    不可作为编号依据。**编号唯一依据只能是 v21.0 §4 表。**
  - **冻结与审批**：**v14.0 §1.1（`e6f37a.txt` L66–L73）** 列「8 协议定义｜冻结｜几乎不可改」；
    **v14.0 L453** `协议冻结｜类型定义需 ≥2 人审批`；**v22.0 §3.7 规则 Y4（L318–319）**
    `高风险变更（8 字段/协议/引擎）需 ≥2 人审批`；**v23.0 §5.1（`538578.txt` L288）**
    `手写常数核心，进 CI 白名单，改动需 ≥2 人审批`。
- **【结论】需审批后合规。**
  修复的**技术内容成立**（32/32 与文档一致，我确认），但：
  1. 它是「8 协议定义」，属**高风险变更，需 ≥2 人审批**，实现者未获任何审批；
  2. `locks/seal.lock.json` 已被写入新哈希（§1.2），**等同自行盖章批准**；
  3. `core/` 是否属「元统一体组成」需先由审批裁定——但按 v14.0 §1.1 的冻结清单，
     `protocol.py`（8 协议定义）**必然**在内。
  → **视为「待审批的正确修复」**：必须补 ≥2 人书面审批记录后，才能重封并生效。
  **形式上，本项当前状态为不合规。**

### 事件 B — 把 `core/` 加入 `SEALED`，并已 seal

- **【定性】方向正确，执行方式不合规。**
- **【文档依据】**
  - **v14.0 §1.1（L59–L73）**：元统一体由 8 不变量、8 协议定义、装配规则、事件信封、
    流契约结构、定时注册结构、快照槽结构、资源协议构成，逐项标注「冻结」。
    → `core/`（`invariants.py`=`8 不变量`、`protocol.py`=`8 协议定义`、`hash.py`=产物哈希基础）
    **本就必须在结界内**。实现者「发现 `core/` 不在锁内」是**真实的结构性缺口**，
    上一轮我未能检出（彼时 `lock.py` 的 `SEALED` 为 6 组，我照单复核，未质疑清单完整性）——
    这是**我上一轮的审核遗漏**，此处记录。
  - **v23.0 §5.1（L288）/ §5.2（L295–L298）**：结界代码进 CI 白名单、改动需 ≥2 人审批；
    预提交钩子拒绝改动。
  - **`v2/tools/lock.py:3` 自述**：`改锁文件本身也需书面批准。`
- **【结论】不合规。** 三点：
  1. **扩容 `SEALED` 与重封本身即一次结界变更**，按 `lock.py` 自己的第 3 行，
     需书面批准；实现者以「等裁决后再封」为由，实际已执行过 seal（§1.2 证据）；
  2. `FROZEN` 声明为死代码（§1.4），**「冻结层」在机器上不存在**；
  3. 文案仍写「六类」，审计会误判覆盖范围。
  → **有效方向 + 必须补审批 + 必须让 FROZEN 可执行。**

### 事件 C — 阶段 2 测试先行

- **【定性】程序上可行（测试先行有依据），但当前不具备继续条件。**
- **【文档依据】**
  - **v13.0 §4.1 V9（`52247c.txt`）** / 约束总表 T3：`先测后开发：
    开发统一体前先完善对应类型的测试统一体；开发/测试/审核并行`。
    → **先写阶段 2 测试本身是被鼓励的**，不是违规。
  - **v21.0 §4（L173–L174）** `其余 30 种合法`；**v19.0 §4.2（L179）** `三种表示语义等价`。
  - **v12.0 ST2** 要求阶段门禁「6 统一体覆盖 15 语义、10 场景，硬门禁」（约束总表 C1 序列）。
  - **v17.0 §6.3 / v18.0 §4.4 / v23.0 §4.3**：完成 = 六件事（产物/重生成哈希/测试/
    端到端真实数据/快照恢复/删除检验）。
- **【结论】不合规（以「阶段 2 已开工」论）／合规（以「阶段 2 测试先行」论）。**
  拆开看：`test_stage2_fullspace.py` 作为**测试先行**合规；
  但「阶段 2 已进入」不成立——无配置、无产物、无 `evidence/stage2`，六件事 0/6。
  且其 78 个用例中至少有 1 个是**自证式**（§1.5），削弱其证据力。
  **阶段 2 质量门禁未过，不能宣告阶段 2 开始。**

### 事件 D — `v2/` 未纳入 git

- **【定性】不合规，且是**本轮最严重的流程缺陷**。**
- **【文档依据】**
  - **v23.0 §5.3（`538578.txt` L300–L304）**：`每次结界代码改动记录：谁、何时、改了什么、为什么`；
    `结界代码改动进审计时间线`。
  - **v22.0 §3.7 规则 Y3（L315–316）**：`演化必须可追溯：每次变更记录 diff + 理由 + 测试结果 + 风险标记`；
    L321：`违反 Y1–Y4 的演化被变更管理器拒绝`。
  - **v14.0 §2.6**（约束总表 A4）：`人只审 diff`；**v11.0 E9（L796）**：`AI 只能改定义；附 diff + 测试 + 风险；人只审 diff`。
  - **v14.0 §2.3（L197）** `重生成一致：CI 重新生成，哈希必须一致`。
- **【结论】不合规。** 没有 git 就没有 diff，`Y3` 的「记录 diff」与 `人只审 diff`
  在 `v2/` 上**物理上不可执行**。这直接使事件 A 的「修复前实现」无法复核，
  也使我的本轮裁决只能依赖「当前快照 + 我自己的反解」，无法验证「原实现是否真如 SUBMISSION-02 所述」。

### 事件 E — 违规创建 `reviewer2`

- **【定性】不合规（流程），其结论按规则作废。**
- **【文档依据】** 用户规定「固定审核员」；**v13.0 §4.1 V9** 要求「开发/测试/审核并行」，
  但不授权实现者**自选审核员**。审核独立性是 v14.0 五层互锁第 L5「审查层」成立的前提
  （v14.0 L110 `L5 审查层：CI 规则 + 人工审查`）。
- **【结论】不合规。** 作废正确。**注意**：`reviewer2` 的结论作废，但不代表其结论内容必错——
  本裁决 §1.3 已用独立方法重做该核验，结论一致（位序确实应按 32/32 对齐）。
  **程序合规不因内容正确而被豁免。**

---

## 三、阶段门禁结论

### 3.1 阶段 1 —— **技术上已修复，但凭证失效，当前不能宣告通过**

**已按我上一轮修复路径落实的部分（事实）**：

| 上轮问题 | 现状 | 证据 |
|---|---|---|
| 引擎改动 A（TimerEvent 直投注册者） | **已回退**，改由 `src.bars` 订阅 `engine.to_bus`（纯配置） | engine.py 无 `targets`/`body_id}`；config 有 `stream: engine.to_bus` |
| 引擎改动 B（不动点循环）+ bus peek | **已回退** | `hasattr(engine,'max_rounds')→False`；`next_batch` 无 `peek` 参数 |
| `meta/resolver.py` import `resources.operators` | **已修复** | `Select-String v2\meta\*.py 'resources'` → 0 命中 |
| `spawn_business` 放在 `meta/` | **已迁出**到 `v2/runtime/spawn.py` | meta 415 行（<阶段0 429） |
| 业务体不过结界（我判定的最严重问题） | **已修复**：`gate()` 先阵法后色身，实测 R3/R7/R13 均拦 | §1.7 |

**技术面**：引擎 332（= 阶段 0）、元统一体 415（< 阶段 0 的 429）、终端未动、锁 23/23 一致、
六件事 5/5、端到端真实数据可复现。
→ **「引擎/元统一体/终端 diff=0」这一条，以「当前内容 = 阶段 0 解锁前内容」论，已重新成立。**

**但阶段 1 仍不能通过，理由有三（均为硬伤）：**

1. **凭证失效且未重出。** `stage1-report.json` 记录的形态号 `F07/F15/F03` 与当前代码
   （`F28/F30/F24`）不符，也与 v21.0 任何一套编号不符（§1.3）。`loc.py` 记录 `seed 156 行`
   而当前实测 **157 行**。**凭证与代码已不一致，不能作为门禁证据。**
2. **门禁的测量仪器被改动过且未获批准。** `core/protocol.py` 已改（事件 A），
   而 `formation` 的 R13（F00/F16 非法）判据依赖形态号。即使 `seal/formation.py` 哈希未变，
   其**行为**已因 `protocol` 改变而变化。**「结界 diff=0」在语义上已不成立**，
   尽管哈希层面显示为 0。
3. **治理机制在 `v2/` 上不存在。** 无 git、CI 不覆盖 `v2/`、无预提交钩子（§1.9）。
   在此条件下，「上锁」只是本地一个 JSON 文件，**没有外部强制力**。

### 3.2 阶段 2 —— **不可以继续**

虽然 `test_stage2_fullspace.py` 78 例全绿，但：
- 阶段 2 依赖的**形态号语义**刚刚被修改且未获批准 → 建在未裁定基础上的测试无稳定语义；
- 阶段 2 无配置、无产物、无 `evidence/stage2`，六件事 0/6；
- 至少 1 个用例是自证式（§1.5），不能替代文档一致性验证；
- 阶段 1 的凭证尚未重出，`stage2` 的前置（v12.0 ST1→ST2 串行）未闭合。

**结论：阶段 2 开工必须先完成下面第四节 1–6 项。**

---

## 四、进入下一阶段前必须补做的事（具体到文件/命令）

> 顺序不可交换。1→2 是合规前置，3→4 是证据前置，5→6 是治理前置。

### 1. 【阻断项】把 `v2/` 纳入版本控制，恢复可追溯性（事件 D）

```powershell
cd F:\Downloads\allsystem\unifiedsystem
git add -f v2/            # .gitignore 未排除 v2，但需 -f 确保加入
git commit -m "v2: 纳入版本控制（阶段0/1 基线可追溯）"
git log --stat -- v2 | Select-Object -First 40
```
验收：`git ls-files v2 | Measure-Object -Line` 结果 > 100；能 `git diff` 出任何后续改动。
**这是 v22.0 Y3 与 v14.0 §2.6「人只审 diff」的最低前提。**

### 2. 【阻断项】补事件 A 的 ≥2 人书面审批，并撤销「自行盖章」

```powershell
# 2.1 先写审批申请（不是裁决，是记录事实与依据）
#     文件：v2/evidence/audit/DECISION-A-form-bit-order.md
#     必须含：改动前后哈希、32/32 比对证据、v21.0 L130–L174 引用、
#             v19.0 L179「三种表示语义等价」不冲突论证、风险标记
```
在审批签署前，**不得**把 `core/protocol.py` 的新哈希留在 `locks/seal.lock.json` 中作为「已通过」。
建议二选一（由审批人定）：
- **(a)** 保留新位序：补充审批签署 → 重新 seal → 重出阶段 1 凭证；
- **(b)** 回退原位序：则阶段 2 的 78 例中有依赖形态号的用例会失败，需重写。

**我的技术建议是 (a)**，因为 32/32 与 v21.0 一致是客观事实；但**建议不等于批准**。

### 3. 【阻断项】让 `FROZEN` 真正可执行（事件 B）

修改 `v2/tools/lock.py`：
- 让 `verify()` 对 `FROZEN` 组做额外检查（例如要求同组存在
  `locks/APPROVALS.json` 记录 ≥2 签署人 + 每次 seal 的 diff 理由）；
- 修正第 1 行与第 76 行文案「六类」→「七类」；
- 在 `seal()` 时若检测到 `FROZEN` 组哈希变化且无审批记录，**拒绝写入**。
验收：故意改 `core/protocol.py` 一个字节 → `python v2/tools/lock.py` 必须退出 1；
且 `python v2/tools/lock.py seal` 在无审批时应**拒绝**。

### 4. 【阻断项】重出阶段 1 全部凭证

```powershell
python -m pytest v2/tests -q
python v2/tools/loc.py
python v2/tools/lock.py
python v2/cli.py check
python v2/cli.py verify
python v2/tools/evidence.py
python v2/tools/archive.py     # 若存在
```
然后**覆盖** `v2/evidence/stage1/stage1-report.json` 与 `REPORT.md`。已确认必须更正的数字：
- `seed` 行数：156 → **157**；
- 形态号：`F07/F15/F03` → **`F28/F30/F24`**（以第 2 步审批后的最终位序为准）；
- 测试数：`115` → **`193`**（若阶段 1 凭证只应含阶段 1 用例，则应写明「阶段 1 = 115，含阶段 2 测试后全量 = 193」的口径）。

### 5. 【阻断项】去掉自证式测试（事件 C）

`v2/tests/test_stage2_fullspace.py:33–35` 改为**从文档反解**而非重抄常量。最低要求：
```python
# 不得出现 assert FORM_BIT == {...字面量...}
# 改为：对 v21.0 表中的全部 32 行 (编号, state, sub, prod, timer, children) 逐行重算并比对
```
（我 §1.3 的 32 行比对逻辑可直接复用，放在 `v2/evidence/audit/tmp/probe_formtable_full.py`）
验收：把 `FORM_BIT` 换成原位序，该测试必须**失败**。

### 6. 【阻断项】把 v2 接入 CI 与预提交钩子（事件 D 的制度面）

- `.github/workflows/ci.yml` 增加 v2 作业：`python -m pytest v2/tests -q`、
  `python v2/tools/lock.py`、`python v2/tools/loc.py`，任一失败即红。
- `hooks/verify_staged.py` 增加：检测 `git diff --cached --name-only` 中是否含
  `v2/(engine|meta|core|seal|terminal|tests/stub)` → 有则**拒绝提交**（fail-closed），
  除非环境变量 `SEAL_APPROVED=<审批单号>` 已设置。
- 安装钩子：`python hooks/install.py`，并验证 `Get-ChildItem .git\hooks` 存在 `pre-commit`。
验收：`git commit` 时改一个结界文件 → **被拒绝**。

### 7. 【非阻断但必须记录】我上一轮的审核遗漏

见 §二 事件 B：【文档依据】末尾。我上一轮复核 `lock.py` 时只核对了「锁文件与磁盘是否一致」，
**没有质疑 `SEALED` 清单本身是否完整**，因而漏掉 `core/` 未入锁这一结构性缺口。已更正。

---

## 五、我不同意实现者 / SUBMISSION-02 的地方

1. **「按列标题顺序取位权，得到 state=1；但表格内容显示 F01=纯组织…两者矛盾」——这句话把「读错一次」说成了「文档有矛盾」。**
   文档没有矛盾：v21.0 L136 的列标题是印刷顺序，L138–L170 的编号是语义顺序；
   一个表格的列序与编号位序不必然是同一件事。**正确读法是从「单字段形态」反解**
   （F01/F02/F04/F08/F16 各只点亮一位），这一点 SUBMISSION-02 §1.3 做对了。
   但它把「我照列标题写错」包装成「文档自相矛盾」，**归因方向不对**：
   原实现的缺陷是**编码时未从表格反解**，不是文档的问题。

2. **「已在阶段 1 改为结构性判据，不完全依赖形态号，故拦截能力未受影响」——不可采信。**
   实测（§1.7）R13 的报错文本是 `形态 F00/F16 非法（无任何能力…）`，
   `seal/formation.py` 的 R13 实现**仍然调用形态号**。且 `core/protocol.py` 是 R13 的输入，
   改它必然改变 R13 的行为。**「拦截能力未受影响」只被 37 个旧用例覆盖，
   没有覆盖「形态号整体位移」这一新维度。** 我不同意以此为由降低风险等级。

3. **「我已用 seal 生成 7 组，但未重封，请自行核实」——与磁盘状态不符。**
   实测锁文件**就是 7 组且含 `core/protocol.py` 新哈希**（§1.2）。
   无论主观意图如何，客观效果是**冻结层的改动已被盖上「通过」的章**。
   这一点必须由审批流程显式纠偏，而不能以「我说了未重封」了事。

4. **「115 个既有测试在修复后仍全绿」——这不是位序正确的证据。**
   如上一轮所述，测试是围绕实现写的；`test_bit_weights_match_documented_single_field_forms`
   更是把常量重抄一遍。**全绿只证明自洽，不证明与 v21.0 一致。**
   唯一有效的证据是我 §1.3 的 32 行重算。

5. **「阶段 2 的 78 项测试通过」不能作为阶段 2 已开工的证据。**
   六件事 0/6（无配置、无产物、无 `evidence/stage2`）。按 v17.0 §6.3 / v23.0 §4.3，
   阶段 2 **一个统一体都还没有**。测试先行合规，但「阶段 2 已开工」不成立。

6. **`stage1-report.json` 里的形态号 `F07/F15/F03` 两头都不对，实现者未主动指出。**
   对照 v21.0：`F07`=定时源组（produce+timer+children），而 `calc.ma20` 实为
   `state+subscribe+produce`；`F15`=定时算子组，`F03`=定时组。
   **它们既不是原位序（16/8/24…）的结果，也不是新位序的结果**，
   说明该凭证在更早的某个中间状态被抓取，**从未与任何一版代码对齐**。
   实现者只说了「需重跑」，没说清「它从来没对过」。

7. **最需要指出的一点：治理机制在 `v2/` 上是空的。**
   `.github/workflows/ci.yml` 不跑 `v2/`；`.git/hooks/` 无钩子；
   `v2/` 不在 git 里。这意味着 v23.0 §5 的「CI 白名单 + 预提交钩子 + ≥2 人审批」
   在本项目中**一条都没落地**。`lock.py` 是本地可执行的自检脚本，
   任何人（包括实现者）都能 `python v2/tools/lock.py seal` 一键「通过」——
   **这不是结界，这是自觉。**

---

## 附：本次审核产生的临时脚本（请清理）

均位于 `v2/evidence/audit/tmp/`，**未修改任何实现代码或配置**：

```
probe_formbits.py          原位序 vs 现位序的位权对照
probe_protocol.py          当前 FORM_BIT / 合法形态 / 单字段形态号实测
probe_formtable_full.py    v21.0 全 32 行表格逐行重算（8/32 vs 32/32 的证据来源）
probe_forms_semantic.py    五类实际统一体的形态号与 v21.0 语义对照
probe_gate.py              结界闸门能否拦截 R3/R7/F16 的实测
probe_stage1_e2e.py        端到端 25 步真实数据复现 + 单轮 step 验证
```

清理命令：
```powershell
Remove-Item -Recurse -Force F:\Downloads\allsystem\unifiedsystem\v2\evidence\audit\tmp
```

---

**签署：独立固定审核工程师（reviewer）**
**最终判定：事件 A＝需审批后合规｜事件 B＝不合规｜事件 C＝不合规（以「阶段2开工」论）｜事件 D＝不合规｜事件 E＝不合规（作废正确）**
**阶段 1：技术已修复，凭证失效，暂不能宣告通过。**
**阶段 2：不可以继续，须先完成第四节 1–6。**
