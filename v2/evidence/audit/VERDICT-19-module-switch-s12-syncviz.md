# 审核裁决 #19 · 模块开关 M1–M11 编译期消除 + S12 + 同步可视化

- 审核人：独立固定审核工程师（reviewer）
- 裁决时间：2026-12-16（Asia/Shanghai）
- 依据：`docs/deepseek_txt_20261123_100f4f.txt`（v4.0 §3.1–§3.3）L134–174、`v2/seal/formation.py`、`v2/meta/assemble.py`、`v2/meta/meta_body.py`、`v2/meta/canvas.py`、`v2/locks/decisions/DECISION-C-module-switch-syncviz.json`、`v2/tests/test_module_switch.py` / `test_compile_elimination.py` / `test_gate_switch_viz.py`、`v2/tools/loc.py`、`v2/tools/lock.py`
- 范围纠正：按设计文档与规范审核，**令牌/凭据/撤销问题不在本次范围**。

---

## 一、核查清单逐项判定（lead 所列 6 点）

### 1. 开关语义真为编译期消除（非运行期 if）→ **坐实**

实测（`v2/seal/formation.py` `compile_eliminate` + `v2/meta/assemble.py` 装配期调用）：

| 关的模块 | 装配后 definition 字段实测 | 判定 |
|---|---|---|
| ui (M9) | `definition["ui"] is None` | 字段被置空，非 if |
| produce (M2) | `definition["produce"] is None` | 同上 |
| subscribe (M1) | `definition["subscribe"] is None` | 同上 |
| timer (M3) | `definition["timer"] is None` | 同上 |
| view (M8) | `definition["markers"]["view"] is False` | marker 置假 |
| snapshot (M5) | `markers["snapshot"] is False` | 同上 |
| persist (M10) | `markers["persist"] is False` | 同上 |
| migration (M6) | `state["migration"] is None` | 同上 |
| observe (M7) | `contract["effects"]` 剔除 Observe（v2 无该 token 时为 no-op，见 §二） | 与披露一致 |
| 全开 | ui/produce 均非 None，字段保持 | 缺省不消除 |

且**装配不污染输入 config**（`assemble(cfg)` 后原 cfg 与快照逐字节相等）。

原文依据 `deepseek_txt_20261123_100f4f.txt` L160–161：「零成本不是『代码里 if 判断』，而是『编译期不生成』」。实现为**装配期对 definition 直接置空/置假/剔除**，符合原文语义，**不是运行期分支**。**坐实。**

### 2. S12 行为等价 → **坐实**

实测（`v2/meta/assemble.py` `_is_pure_container` / `_ports_equivalent` / `_flatten_live`）：

- **纯组织容器识别**：须 `forward_only ∧ 无 state ∧ 无 timer ∧ 无 produce ∧ 有子体`；未标注 `forward_only`、有产出、有 state/定时者**均不消除**（保留容器行）。
- **消除 + 子体提升**：容器行编译期移除，子体提升到扁平表，`_forwarded_from = 容器id`。
- **身份/fn 保留**：提升行 `id`、`fn`、`version`、`contract` 与子体一致。
- **父订阅端口重写并入**：容器订阅流并入提升后子体订阅，`{c,a}` 集合前后一致。
- **E-PORT-10 不等价**：容器订阅流无子体覆盖时**不消除**，容器行保留，记录 `_eliminated: False, equivalent: False, reason 含「E-PORT-10 订阅表不等价」`。

**坐实。**

### 3. R17/R18 → **坐实**

实测（`v2/seal/formation.py` L311–329，仅对**显式声明**的开关键判定）：

- **R17**：非法开关键/形状 → `ValueError`（装配期转 `AssemblyError`）。
- **R18 七条硬依赖各报**：`view→produce`、`ui→view`、`observe→produce`、`control→subscribe`、`snapshot→schema`、`migration→version`、`children→子体声明`，逐条命中。
- **两条允许组合不报**：`produce=off`（纯消费）、`subscribe=off ∧ timer=off`（内聚子体），均无 R18。
- **缺省全开对既有体零误报**：真实 14 份 body.yaml 全开配置 `validate` → R17/R18 问题 **0 条**（总问题 8 条为既有其它项，非 R17/R18）。

原文依据 `deepseek_txt_20261123_100f4f.txt` L163–174（§3.3）七条依赖与两条允许组合，逐条对应。**坐实。**

### 4. 同步可视化 → **部分不成立（存在缺陷，须修）**

- **闸门过/不过同步：坐实**。每帧 `_primitives()` 调用 `_gate_rows(config, declared)` → `formation.validate`，闸门结果逐帧重算、随配置变更同步更新（实测：配置变更后 calc.ma20 行由「过」变「不过」）。面板图元每帧存在，非一次性静态截图。
- **M1–M11 开关 chip：不成立（缺陷）**。`meta_body._modules_on` 实现为：

```python
return {m: (mods.get(m, True) if isinstance(mods, dict) else m in mods) for m, _ in cv.MODULE_LABELS}
```

`MODULE_LABELS` 元素为 `(M码, 词键)`，`for m, _ in ...` 取到的是 **M 码**（`M1…M11`），而配置块 `modules` 的键是**词键**（`subscribe/produce/…/control`）。`mods.get("M9")` 查不到词键 → 取缺省 `True`。**结果：无论真实开关如何，所有 chip 恒为 ●（全开）。**

实测佐证：
- 14 份 `body.yaml` 的 `modules` 键**全部是词键**（`subscribe,produce,timer,…`），无一用 M 码。
- 将 `calc.ma20` 的 `ui` 置 `False` 后，闸门行文本仍为 `… M9● …`（应为 `M9○`）。
- 设计文档原文一律用词键：`modules: {subscribe: on, produce: on}`（`deepseek_txt_20261123_100f4f.txt` L263/L267/L271）。

**缺陷定位**：`_modules_on` 应取词键查询（`for _, word in MODULE_LABELS: mods.get(word, True)`），或经 M 码→词键映射后再查。当前实现键错配，**开关状态可视化不反映真实开关**，违背「开关必须实现、闸门与协议状态必须同步可见」的要求。

**测试遮蔽**：`test_gate_switch_viz.py::test_module_chips_reflect_modules_block` 用 `{"M1": True, "M2": False}`（**M 码键**）构造配置，恰好匹配该错配实现，故测试通过、缺陷未暴露。**测试与实现共用同一错误键约定，掩盖了与真实配置的错配**——须一并修正。

### 5. 未越界 → **坐实**

- **engine 零改动**：`v2/tools/loc.py` engine **332 行（常数）**；DECISION-C `changed_files` **不含 engine**。`v2/engine/timer.py` 的 `M` 改动（增 runtime 快照 `running` 字段）属 **DECISION-B**，非本论 C，不构成 C 的越界。
- **core/protocol.py 未动**：`git status --porcelain -- v2/core/protocol.py` 为空。
- **8 字段未增第 9 字段**：`REQUIRED_FIELDS + OPTIONAL_FIELDS = 8`；`modules` / `container` 属 `_META_KEYS`（配置面元数据），非运行时第 9 字段。
- **ui 结构性强制仍在**：`REQUIRED_FIELDS` 含 `ui`。

**坐实。**

### 6. DECISION-C sha256_before/after 与实际改动文件相符 → **坐实**

对 6 个冻结组文件实测当前 sha256，与 DECISION-C `sha256_after` **全部匹配**：

| 文件 | 匹配 |
|---|---|
| v2/meta/assemble.py | MATCH |
| v2/meta/meta_body.py | MATCH |
| v2/meta/canvas.py | MATCH |
| v2/seal/formation.py | MATCH |
| v2/terminal/static/index.html | MATCH |
| v2/terminal/static/terminal.js | MATCH |

**坐实。**

---

## 二、披露的偏离（逐条核对）

- **observe/persist/control 在 v2 为 no-op**：v2 的 `FN_EFFECTS` 仅 `StateUpdate / EventProduce`，无 `Observe / Persist / Control` token；关闭这三者对既有统一体**不改变 `contract.effects`**，仅在契约显式写出对应 token 时才剔除。实测 `calc.ma20` 关 observe → `effects` 仍为 `['StateUpdate','EventProduce']`，与披露一致。**属解释性实现，非文档逐字行为，已留痕，接受。**
- **R17/R18 未写入 core/protocol.py**：core 属封存锁组，改动须另立 DECISION；校验置于 `seal/formation.py`，规则号沿用 R17/R18 连续。**与 §5 core 未动一致，接受。**
- **`timers` 别名**：v2 规范键为 `timer`，根 graph.py 用 `timers`，为兼容而加。**接受。**

---

## 三、附带实测

- **全量测试**：`PYTHONPATH=. python -m pytest v2/tests -q` → **443 passed，85.74s，exit 0**（与 lead 报数一致；耗时随负载浮动，不采信绝对秒数）。
- **锁状态**：`python v2/tools/lock.py status` → **LOCK_MISMATCH，exit 1**，列出冻结组文件（assemble/canvas/meta_body/formation/terminal 两文件等）。与 DECISION-C `lock_state` 一致，**预期转红**。
- **loc**：engine 332（常数）、meta 655/660、seed 157/800、formation 286/300、body_form 104/200、stub 27/100，全部在预算内，与 DECISION-C 一致。

---

## 四、最终判定

| 核查项 | 判定 |
|---|---|
| 1 编译期消除（非 if） | **坐实** |
| 2 S12 行为等价 + E-PORT-10 | **坐实** |
| 3 R17/R18 七依赖 + 两允许组合 + 零误报 | **坐实** |
| 4 同步可视化 | **部分不成立**：闸门过/不过同步坐实；**M1–M11 开关 chip 键错配，恒为全开，不反映真实开关，缺陷须修** |
| 5 未越界 | **坐实** |
| 6 DECISION-C sha256 | **坐实** |

**总判定**：**机制（1–3、5、6）坐实，可视化第 4 项存在须修缺陷。** 本论技术内容（编译期消除、S12、R17/R18、越界、sha256）成立；**「开关状态同步可见」未达成**，须修复 `_modules_on` 键错配（并修正遮蔽该缺陷的测试）后方可认定第 4 项通过。

> **注（复验后更新）**：§五 已对第 4 项修复做复验，**第 4 项由「部分不成立」改判为「通过（修复后坐实）」**，本表历史结论保留为修复前定性。

**修复要求（须修，不因实现者理由放行）**：
1. `meta_body._modules_on` 改为按**词键**查询（M 码→词键映射，或直接遍历词键），使 chip 真实反映开关状态。
2. `test_gate_switch_viz.py::test_module_chips_reflect_modules_block` 的配置改用**词键**（如 `{"ui": False}`），使测试能捕获该错配；可另保留 M 码兼容用例，但主用例须覆盖真实配置键形式。

**治理提醒（沿用 VERDICT-18 §三，不因本论改变）**：DECISION-C `status=pending`、`approvers=[]`，冻结组锁仍红；阶段 2 交付物仍暂扣，不得提交/合并，须待阶段 1 lock 转绿（唯一真实阻塞为 DECISION-B 的 ≥2 名非作者人类审批，超出 lead 与我的权限）。

---

## 五、复验（第 4 项修复后，2026-12-16）

修复（lead 提交，三处，未改其他机制）：

1. `v2/meta/meta_body.py::_modules_on`：改为经 `normalize_modules` 归一化为**词键**返回（缺项视为开，`ValueError` 防御式回退全开）。已核对 `meta_body.py L14` 导入 `normalize_modules`、`L316–325` 实现。
2. `v2/meta/canvas.py::gate_panel_primitives`：chip 取值由 `row['modules'].get(m)`（M 码）改为 `row['modules'].get(word)`（词键）。已核对 `canvas.py L70`。
3. `v2/tests/test_gate_switch_viz.py::test_module_chips_reflect_modules_block`：主用例 `modules` 改词键 `{"subscribe":True,"produce":False}`，并新增渲染层回归断言 `"M2○" in text and "M2●" not in text`。

**我独立复验（不采信 lead 复测结论，全部实测）：**

**A. 第 4 项：chip 是否如实反映词键开关 → 坐实（通过）**

| 项 | 实测 | 结果 |
|---|---|---|
| A1 | `_modules_on` 返回键集 = 词键、无任何 M 码键 | PASS |
| A2 | 全开配置 → 全 ●、无 ○ | PASS |
| A3 | 关 ui（词键）→ `M9○` 且无 `M9●` | PASS |
| A4 | 关 produce（词键）→ `M2○` 且无 `M2●` | PASS |
| A5 | 关 view+ui+produce → `M2○ M8○ M9○`，其余 ● | PASS |
| A6 | list 形式 `["produce"]` → 仅 produce 开、subscribe 关 | PASS |
| A7 | M 码输入 `{"M9":False}` 归一化为词键 `ui=False`（兼容） | PASS |
| A8 | 渲染层回归：`M2○ in text` 且 `M2● not in text` | PASS |
| A9 | 真实 14 体全开 → 逐体渲染全 ●，无 ○ | PASS |
| A10 | 真实体关 ui → 该体 `M9○`、无 `M9●` | PASS |
| A11 | 破损体闸门不过（闸门同步仍成立） | PASS |

**回归断言有分辨力（实证）**：将旧式错配实现（`mods.get(M码)`）注入后跑同一回归用例 → **FAIL**（成功捕获错配）；换回修复实现 → **PASS**。证明新增渲染层断言不再是「与错配实现同键约定、互相遮蔽」。

**B. 1–3、5、6 项回归 → 仍坐实**

| 项 | 实测 | 结果 |
|---|---|---|
| B1 | 关 ui → `definition["ui"] is None`；关 view → `markers["view"] is False`；未关 produce 保留 | PASS |
| B2 | S12：纯组织容器消除、子体提升、`_eliminated:True` | PASS |
| B3 | `view 开 / produce 关`（经 modules 声明）→ 报 R18 | PASS |
| B4 | 运行时字段 = 8；`modules`/`container` 属 `_META_KEYS` | PASS |

**附带实测（修复后）**：
- 受影响 3 文件 `pytest test_gate_switch_viz.py test_module_switch.py test_compile_elimination.py -q` → **35 passed**。
- 全量 `pytest v2/tests -q` → **443 passed，94.90s，exit 0**（无回归）。
- sha256：7 项（6 冻结组 + 测试文件）与 DECISION-C `sha256_after` **全部 MATCH**（含修复后的 `meta_body.py` / `canvas.py` / `test_gate_switch_viz.py`）。
- loc：engine 332 常数、meta **657/660**、seed 157、formation 286、body_form 104、stub 27，全在预算内。
- `v2/core/protocol.py` 未动；`lock.py status` → **LOCK_MISMATCH exit 1**（冻结组改动，预期转红，未提交/未重封）。
- 防御式回退实测：`{"bogus":True}` / `{"subscribe":"yes"}` / 字符串形状 → 均不抛异常，回退全开（词键）。

### 复验判定

**第 4 项：通过（修复后坐实）。** 缺陷根因（`_modules_on` 以 M 码查词键块）已消除，chip 如实反映词键开关，闸门过/不过同步仍成立；回归断言经注入旧实现验证有分辨力。**第 1–3、5、6 项：仍坐实，无回归。** 总判定更新为：**第 1–6 项全部坐实**。

---

## 六、现场

- 全部实测在主仓库完成，主仓库代码**未被我修改**。
- 初核探针（用后删除）：`tmp_r21_probe.py`（40 项核查）、`tmp_r21_chip.py`（键错配定位）、`tmp_r21_sha.py`（sha256 校验）。
- 复验探针（用后删除）：`tmp_r22_reverify.py`（第 4 项 12 项 + 1–3/5/6 回归）、`tmp_r22_sha.py`（修复后 sha256 + 防御式回退）、`tmp_r22_regress_power.py`（回归断言分辨力注入验证）。
- 未运行任何针对主仓库的对抗性破坏性脚本。

**签署：独立固定审核工程师（reviewer）**
