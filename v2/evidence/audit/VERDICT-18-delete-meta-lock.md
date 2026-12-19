# 审核裁决 #18 · 删除检验坐实、meta diff 归因、越过 lock 推进

- 审核人：独立固定审核工程师（reviewer）
- 裁决时间：2026-12-15（Asia/Shanghai）
- 依据：`docs/deepseek_txt_20261211_dccfef.txt` L77/L190/L199/L206、`v2/docs/2-约束总表.md` L166、`v2/tests/test_stage2_delete.py`、`v2/tools/archive.py`、`v2/locks/decisions/DECISION-B-*.json`

---

## 一、删除检验：**坐实（7 原文 + 1 推导）**，但有条件

### 1.1 事实（我逐项核对）

ST2 原文：

```
dccfef.txt L77   R8  删除检验：删任一顶层统一体/产出者/展开态子体，其他仍运行。
dccfef.txt L190  SC8 删除检验：删视图/删延迟/删池，其余仍编译运行
dccfef.txt L199  T2-5 删除检验 | 删除检验报告 | 8 项通过
dccfef.txt L206  退出条件：…删除检验通过；引擎零改动；元统一体 diff=0
```

8 项的原文映射（`test_stage2_delete.py` MAP，L661–670）：

| 项 | 原文依据 | 删除对象 |
|---|---|---|
| D1 | SC8「删视图」L190 | term.display（**映射**，非 ST2 视图统一体，报告 §1.5-1 如实记录） |
| D2 | SC8「删延迟」L161 | delay_feedback |
| D3 | SC8「删池」L160 | signal_pool |
| D4 | R8「产出者」L77 | src.bars |
| D5 | R8「产出者」L77 | meta.self |
| D6 | R8「展开态子体」L77 | pool.drain（**展开态线** `v2/config-unfolded/`） |
| D7 | R8「展开态子体」L77 | pool.command.feed（展开态线） |
| D8 | **C1 ⑥（推导扩展）** 约束总表 L166 | delta.gen+materializer+materializer.record 整链 |

我实测：
- `pytest test_stage2_delete.py` → **13 passed**（含 D1–D8、两个折叠态对照、MAP 钉死、零 skip/xfail 自检）。
- `v2/config-unfolded/bodies/` 实有 4 个顶层统一体：signal_pool / pool.drain / pool.command.feed / src.bars——与 lead 所述一致，D6/D7 确在展开态线上做。
- D8 的依据 C1 ⑥ 真实：`2-约束总表.md L166`「⑥ **删掉它别的还能跑**」（v17.0 §6.3、v18.0 §4.4、v23.0 §4.3）。

### 1.2 判定

**坐实，口径为「8 项 = 7 原文 + 1 推导」。**

理由：
1. **D1–D7 全部有 ST2 原文直接对应**——SC8 的 3 类（删视图/删延迟/删池）= D1–D3，R8 的 3 类（顶层/产出者/展开态子体）= D4–D7，逐一对应，无一项是凑数。
2. **D8 是真实推导，不是编造**——依据 C1 ⑥ 真实存在，扩展口径（整链删除）语义成立，且**明确标注「ST2 原文无直接对应条目」**，没有冒充原文。
3. **MAP 测试把 8 项的依据钉死在测试里**（`test_deletion_report_wording_comes_from_docs_not_invented`），任何一行缺依据或缺目标就失败，杜绝了「把推导项伪装成原文」。

### 1.3 条件与边界（必须写清）

- **坐实的前提是口径如实**：报告必须写明「8 项 = 7 原文 + 1 推导」，**不得把 D8 表述成 ST2 原文条目**。MAP 测试已守住这条，保持即可。
- **边界**：若审核标准是「8 项**全部**落在 ST2 原文」，则**差 1 项（D8）**，不坐实。ST2 只断言「8 项通过」这个**数目**，并未逐项枚举；实现用 7 原文 + 1 真实推导达成该数目，是对该数目的忠实达成。**这个边界由我明确划出，不因 lead 的口径而含糊。**
- **D1 是映射**：SC8「删视图」落在 term.display（显示角色），而非 ST2 新增的视图统一体 dashboard_view。报告已如实记录。语义（删一个视图/显示统一体、其余仍跑）被真实检验，映射透明，**不构成缺陷，但不得表述为「删的就是 ST2 视图统一体」。**

---

## 二、第 3 条（meta diff 归因）：**接受归因口径，但有严格条件**

### 2.1 事实

- `git diff --stat HEAD -- v2/meta/` = `canvas.py +94` / `meta_body.py +166`，共 248 行（实测）。
- 抽查新增行内容：`SIX_LABELS`（C1–C6 标签）、配置投影、`BodyObservation`、V10 详情面板——**确属 UI 强制可视化**，与新增算子/模板/schema 无关。
- DECISION-B `changed_files` 共 9 项，**覆盖 canvas.py 与 meta_body.py**；`status=pending`、`approvers=[]`。
- 文档原文（`deepseek_txt_20261209_23e3de.txt` L102–110）：

```
L102  完整元统一体代码线 ≤900 行。**新增任何算子、模板、schema，行数不变。**
L107  V2  新增 10 个算子 → 行数 diff = 0。
L108  V3  新增 5 个模板 → 行数 diff = 0。
L109  V4  新增 1 类 state schema → 行数 diff = 0。
L110  V5  新增 1 种统一体形态 → 行数 diff = 0（只新增配置组合）。
```

### 2.2 判定

**接受归因口径，用于阶段 2 退出条件；但 DECISION-B 的审批不因归因而豁免。**

理由：
1. **该要求是语义性的，不是字面的「工作区无未提交改动」**。原文是「新增算子/模板/schema → 行数不变」——约束的是**新增内容不得使元统一体增长**。V2–V5 的「行数 diff=0」指的是**由新增内容引起的行数变化**，不是绝对工作区状态。
2. **248 行来自范畴不同的改动**——UI 强制可视化，由 DECISION-B 覆盖、经 VERDICT-14 技术审核，**不是阶段 2 新增内容所致**。阶段 2 的 6 个统一体对 `v2/meta/` 写操作为 0 行，归因属实。
3. 因此**实质要求成立**：新增内容未使元统一体增长。归因口径是对原文语义的正确还原，不是放宽。

### 2.3 条件（三条，缺一不可）

1. **归因必须证据支撑，不是口头断言**——我核对了 diff 内容确为 UI、DECISION-B 覆盖这两个文件。报告须保留该证据链。
2. **全局 diff=0 必须如实记为「不成立，由归因口径替代」**，**不得静默写成 diff=0**。GATE-STATUS §3 已按此记，保持。
3. **248 行的自身治理独立追踪**——DECISION-B 的 ≥2 人审批是**独立问题**，不因归因口径而免除（见 §三）。归因口径只解决「阶段 2 退出条件」，不解决「DECISION-B 未审批」。

---

## 三、第 4 条（越过阶段 1 lock 推进阶段 2）：**不追认**

### 3.1 事实

- `python v2/tools/archive.py` → **[FAIL] lock**，列出 6 个 seal 组文件：

```
engine/engine/timer.py
meta/meta/canvas.py
meta/meta/meta_body.py
terminal/terminal/server.py
terminal/terminal/static/index.html
terminal/terminal/static/terminal.js
```

- 这 6 个文件**全部落在 DECISION-B 的 changed_files 内**，且 DECISION-B `status=pending`、`approvers=[]`。**lock FAIL 的根因就是 DECISION-B 未获 ≥2 名非作者人类审批**，lock 按设计 fail-closed。
- 最新提交仍是 `84d8786 v2(cli): U6…`，**阶段 2 无任何提交**（全在工作区）。

### 3.2 判定

**不追认。** 阶段 2 在一个红着的阶段 1 硬门禁上推进，这是**推进次序违规**，不能事后追认。

理由：
1. **lock 是硬门禁**，`dccfef.txt L207`「不过此门禁，不进入 ST3」；阶段 1 的 lock 未绿，阶段 2 就推进，违背门禁语义。
2. **我无法追认，也不能替 lead 追认**：审批要求 **≥2 名非作者人类**（约束总表 A4 / v14.0 §2.6 / v22.0 Y4）。lead 不能自批；我是审核 agent，不是人类审批人。**这个门禁只有人类审批人能清，任何一方都无权自行追认。**
3. **但不需要回退阶段 2**——这是关键区分。**lock FAIL 的根因是 DECISION-B（阶段 1 同期的 UI 改动）触碰 seal 组文件未审批，与阶段 2 无关**。回退阶段 2 **清不掉** lock FAIL，回退解决不了问题。

### 3.3 处置

- **阶段 2 的推进不予追认**；阶段 2 交付物**暂扣**，**不得提交/合并**，直至阶段 1 lock 转绿。
- 阶段 2 工作可留在工作区作为在制品，但**不得表述为「阶段 2 已验收」**。
- 真正要清的阻塞项是 **DECISION-B 的 ≥2 人审批**——超出 lead 与我的权限，须由人类审批人完成。
- **lead 原计划「审核通过后一起提交阶段 2」在 lock 红时不可执行**：那等于把阶段 2 夹带在未审批的 DECISION-B 之上过门，必须等 lock 绿。

---

## 四、附带发现：阶段 1 `tests` 门禁**不确定**（时序测试负载敏感）

在核查第 4 条时，`archive.py` 的 `tests` 项结果**不稳定**：

| 运行 | tests 结果 |
|---|---|
| archive.py 第 1 次 | [PASS] tests |
| archive.py 第 2 次 | **[FAIL] tests** |
| archive.py 第 3 次 | [PASS] tests |
| 我的复跑（`pytest v2/tests -q`） | **[FAIL] tests** |

失败项：`test_pipeline_e2e.py::test_config_change_updates_canvas_within_budget`——**25ms 时序预算**，本次实测 **31.51ms** 超限（`assert elapsed_ms < 25.0`）。

我量化：**该单测独立连跑 6 次全 PASS**。失败**只出现在全量套件负载下**。

**判定**：这是**测试鲁棒性缺陷，不是逻辑回归**——把墙钟 25ms 硬预算写进测试，天然负载敏感，门禁结果依赖机器负载、不可复现。**不阻断第 4 条的 lock 判定**（lock FAIL 是治理问题，独立于此），但**必须作为独立缺陷记录并修**：要么放宽预算到有裕度的值、要么改为多次采样取统计、要么标注为负载敏感。**门禁不确定，本身就是门禁的缺陷。**

---

## 五、三项最终判定

| 项 | 判定 |
|---|---|
| **删除检验退出条件** | **坐实**，口径「8 项 = 7 原文 + 1 推导」。条件：D8 不得表述为原文；若要求 8 项全原文则差 1 项（D8） |
| **第 3 条 meta diff 归因** | **接受归因口径**，用于阶段 2 退出条件。条件：归因须证据支撑、全局 diff 如实记「不成立由归因替代」、DECISION-B 审批独立追踪不豁免 |
| **第 4 条 越过 lock 推进** | **不追认**。阶段 2 交付暂扣、不得提交；不要求回退阶段 2（回退清不掉 lock FAIL）；须清 DECISION-B 的 ≥2 人审批，超出 lead 与我的权限 |
| **附带：tests 门禁不确定** | **缺陷，须修**。25ms 时序预算负载敏感，全量下偶发超限；非逻辑回归 |

---

## 六、现场

- 全部实测在主仓库完成，主仓库代码**未被我修改**。
- 探针脚本：`tmp_r19_item34.py` / `tmp_r19_delcheck.py` / `tmp_r19_flaky.py`，及输出 `tmp_r19_arch.txt` / `tmp_r19_pytest1.txt` / `tmp_r19_del.txt`，用后删除。
- 复测：`test_stage2_delete.py` **13 passed**；全量套件 `398 passed / 1 failed`（失败项为上述时序测试，负载相关）。

**签署：独立固定审核工程师（reviewer）**
