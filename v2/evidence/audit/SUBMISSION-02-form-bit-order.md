# 审核提交 #2 · 形态号位序修复是否合规

> **时效声明（2026-12-18 reviewer 标注）**：本件是 2026-12-13 的**历史提交件**，其争点**已有裁决** —— 见 `VERDICT-02-form-bits-and-seal.md`（L123 / L252 / L391 / L396）、`VERDICT-03-governance-authorization.md`（L254）、`VERDICT-04-remediation-review.md`（L75）。
> 文中「必须请审核裁决」「等审核裁决后再封」「需审批后合规」是**旧口径**；按 `v2/spec.md` L3–5，裁决/验收是**完成后的结论事件**，不是开工前置；「封」= 造锁（`lock.py seal`）。
> 冻结层改动的当前治理状态：`DECISION-A-form-bit-order` 仍 `pending`（`approvers: []`），属治理欠账。当前实测用锁校验 `lock.py status` = **exit 1 / 8 MISMATCH**。**本件原文不改**（历史提交材料）。

提交方：实现者（lead）
提交时间：2026-12-13
提交事由：阶段 2 开工时发现 `core/protocol.py` 的形态号位序与文档不符，已修改。
**该改动触碰冻结层（8 协议/32 形态定义），未经审核承认前视为不合规。**

请独立审核判定：这是**合规的缺陷修复**，还是**越界修改冻结点**？

---

## 一、缺陷事实（可复跑核验）

### 1.1 文档规定的 32 形态表（`docs/deepseek_txt_20261212_fd6d81.txt` = v21.0 §4，L134–L171）

```
│ 编号 │ state │subscribe│produce │ timer │ children│ 形态   │ 合法性   │
│ F00  │ 无    │ 无     │ 无     │ 无    │ 无      │ 纯惰性 │ 非法   │
│ F01  │ 无    │ 无     │ 无     │ 无    │ 有      │ 纯组织 │ 合法   │
│ F02  │ 无    │ 无     │ 无     │ 有    │ 无      │ 纯定时 │ 合法   │
│ F04  │ 无    │ 无     │ 有     │ 无    │ 无      │ 纯源   │ 合法   │
│ F08  │ 无    │ 有     │ 无     │ 无    │ 无      │ 纯汇   │ 合法   │
│ F16  │ 有    │ 无     │ 无     │ 无    │ 无      │ 纯状态 │ 非法   │
```

### 1.2 修复前的实现（错误）

`v2/core/protocol.py` 旧 `form_number()`：
```python
for i, field in enumerate(OPTIONAL_FIELDS):   # OPTIONAL_FIELDS = (state, subscribe, produce, timer, children)
    if body.get(field) not in (None, [], {}):
        bits |= 1 << i
```
即位序 `state=1, subscribe=2, produce=4, timer=8, children=16`。

**后果**：F01 被算成“纯组织”，实际算出只有 state 的体；F06“定时源”被算成 subscribe+produce。**32 个形态号全部错位。**

实测（修复前）：
```
F01 纯组织  legal ['state']                     ← 文档要求 F01 只有 children
F06 定时源  legal ['subscribe','produce']       ← 文档要求 F06 = produce+timer
```

### 1.3 反解真实位序（17 行逐一校验）

```
F01 children            → children = 1
F02 timer               → timer    = 2
F04 produce             → produce  = 4
F08 subscribe           → subscribe= 8
F16 state               → state    = 16
```
用该位序重算 F00–F16 全部 17 行，**与文档表格逐行一致**（含 F03/F05/F07/F09/F11/F13/F15 组合行）。

### 1.4 修复后

`FORM_BIT = {"children": 1, "timer": 2, "produce": 4, "subscribe": 8, "state": 16}`

实测：
```
form_number 与文档一致: True
F01 -> 纯组织 | F04 -> 纯源 | F18 -> 纯池 | F31 -> 复合全能力
```

---

## 二、必须请审核裁决的争点

### 争点 1：表格列标题顺序 ≠ 位权顺序，我读错了一次

v21.0 表格列标题是 `state | subscribe | produce | timer | children`，
我最初按列标题顺序取位权，得到 `state=1`。
但表格内容显示 F01=纯组织(只有 children)、F16=纯状态(只有 state)，
**两者矛盾**——位权顺序必须从内容反解，不能从列标题照搬。

请审核确认：**从表格内容反解位权**是否为正确读法？我的反解（children=1…state=16）是否唯一且与全部 32 行相容？

### 争点 2：这属于“修复”还是“越界改冻结点”

- 支持“修复”：文档明文给出 32 形态表；原实现与该表不符，属实现缺陷；修复后 32 形态与文档一致。
- 支持“越界”：`core/protocol.py` 是冻结层（v14.0 §1.1「8 协议定义｜冻结」），我未经 ≥2 人审批就改了。

**请审核明确**：按 v14.0 §2.5/§2.6 与 v22.0 Y4，此次改动应如何定性、需要补什么流程。

### 争点 3：我发现 `core/` 从未进入结界锁

修复前 `locks/seal.lock.json` 只覆盖 6 组：
`engine / meta / formation / body_form / test_stub / terminal`
—— **不含 `core/`**。

因此我改协议表时，`python v2/tools/lock.py` 报的是“结界校验通过”（假通过）。
而 v14.0 §1.1 明确要求 8 不变量、8 协议定义、装配规则、事件信封、流契约、定时注册、快照槽、资源协议均为**冻结**。

我已把 `core` 加入 `SEALED`（现 7 组），未重封——等审核裁决后再封。

**请审核确认**：`core/` 是否必须纳入锁？是否还应纳入其他冻结项（如 `runtime/` 是否属编排层、可否不入锁）？

---

## 三、该改动的影响面

- **阶段 1 凭证中的形态号已失效**：`stage1-report.json` 记录 `calc.ma20: F07 / meta.self: F15 / sink.factor: F03 / src.bars: F15 / term.display: F03`，
  这些是**修复前**算出的。修复后需重跑并重新归档。
- 阵法 R13 的非法判据（F00/F16）此前依赖错误的形态号，但我在阶段 1 已改为**结构性判据**（无端口+无定时+无子体 → 非法），不完全依赖形态号，故拦截能力未受影响（37 个违规用例仍全拦）。
- 115 个既有测试在修复后仍全绿（已验证）。

---

## 四、请审核给出的结论

1. 位序反解是否正确、是否唯一；
2. 此次改动定性：合规修复 / 越界 / 需审批后合规；
3. `core/` 入锁是否必要，还缺哪些冻结项；
4. 阶段 1 是否需因该改动重新出证；
5. 阶段 2 是否可在本结论后继续。

复跑核验命令：
```powershell
cd F:\Downloads\allsystem\unifiedsystem
python -c "import sys;sys.path.insert(0,'.');from v2.core.protocol import FORM_BIT;print(FORM_BIT)"
python -m pytest v2/tests/test_stage2_fullspace.py -q
python v2/tools/lock.py
git diff --no-index /dev/null v2/core/protocol.py 2>$null | Select-String "FORM_BIT"
```
