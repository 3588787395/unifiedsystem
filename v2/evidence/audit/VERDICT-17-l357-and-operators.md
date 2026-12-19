# 审核裁决 #17 · L357 改判与 operators.py 三处修复

- 审核人：独立固定审核工程师（reviewer）
- 裁决时间：2026-12-15（Asia/Shanghai）
- 依据：`v2/tests/test_dashboard_view.py` L688–784、`v2/resources/operators.py`、`v2/config/streams/entity.deltas.yaml`、`docs/deepseek_txt_20261211_dccfef.txt` L162

---

## 一、L357：**接受改判「成立」**，但限定其含义

### 1.1 接受，依据仅 ①

我复测了你的全部注入：

```
pytest -k injection → 3 passed（阴性对照 / 抢事件 / 流同名）
pytest v2/tests -q  → 397 passed in 126.62s
```

**接受「仅用 ① 作依据、③② 不作依据」这个取舍。** 理由是论证结构完整：

- **① 证明断言有分辨力**——构造一个真缺口，断言会变红（`assert _business_state(stolen) != baseline_state`，断言自身会因不敏感而失败）。
- **基线绿证明当前实现没有这个缺口**——`cap=0/1/64` 阴性对照不变红，排除了 config digest 混淆。

两者合起来 = 「断言有意义，且当前通过是实的」。**仅一条注入不足以成立**，但**两条合起来足以**。所以接受。

### 1.2 但「成立」的含义必须限定

**① 是人为构造引擎内部状态，不是视图自身行为。** 我读了 `make_dashboard_view`（`operators.py` L969–1029）：

- 视图 fn 只**消费**事件、**产出** `RenderFrame`（L1029）。
- 它**不写** `engine.bus.subscriptions`，**不具备挤掉其他订阅者的能力**。

`steal()` 是直接改 `engine.bus.subscriptions` 把 `materializer.record` 挤掉——这是**测试自己动手篡改引擎状态**，不是视图配置或行为能触发的路径。

**所以「成立」的准确含义是**：
> **该断言有分辨力，且当前实现下无此缺口。**

**不是**：
> ~~该断言能证明视图不会抢事件。~~

这两件事不能混。当前没有证据表明视图**会**抢事件（它的代码没有这个能力）；① 证明的是断言**能发现**「上游被抢」这类扰动。若日后视图 fn 真的开始写订阅关系，① 的构造就是一个会立即变红的哨兵。**这个限定必须写进记录，否则「成立」会被误读成更强的结论。**

### 1.3 ③② 不可证的处理：正确

③（capacity）不可证，因为你的计数事实「单 step 每流最大 push ≤1」本身是对的——我核对 `entity.deltas.yaml` 等契约，capacity 确实不构成触发路径。②（流同名）要么被 R9 挡在阵法层、要么惰性无害，也不构成。**两者不纳入依据，正确。** ③里 `capacity=0` 仍 `dropped=0` 的机理你没追到，如实不编造，**这个处理是对的，保持。**

---

## 二、operators.py 三处：**不越界，不夹带**

我逐处核对，三处**全部发生在阶段 2 新建的代码内部**，HEAD 里不存在这些代码。

### 2.1 事实

```
v2/resources/operators.py    HEAD 存在 = True   状态 = M
  HEAD 行数 = 145，工作区 = 1266
  HEAD 含 make_materializer = False
  HEAD 含 last_seq          = False
  HEAD 含 _store_apply       = False
  diff：删除 0 行 / 新增 1121 行（纯新增，未动任何既有行）

v2/tests/test_materializer.py      HEAD 存在 = False（新增，??）
v2/tests/test_dashboard_view.py    HEAD 存在 = False（新增，??）
```

### 2.2 逐处判定

| 修复 | 内容 | 判定 |
|---|---|---|
| **① 语法分行** | 修复阶段 2 子代理中断时把 docstring 粘在 `def` 同一行的坏行 | **合理修复**。纯格式修复，无逻辑改动，属修自己一方新代码的中断残留 |
| **② last_seq 口径** | 读时 `event["op"] or payload["op"]` 两处都认，写时只认顶层 → 复用已解析的 `op` | **合理修复**。修内部读写口径不一致。注释已留痕（L900–901） |
| **③ 测试期望值** | `mean_balance` 断言 `-3 → -2`，`snaps[2]` 加入 B | **合理修正**。见 2.3 |

**三处均不越界、不夹带**：没有修改阶段 1 既有代码（diff 删除 0 行），没有夹带额外业务逻辑（语法分行是格式、last_seq 是修 bug、测试期望是修断言）。

### 2.3 ③ 的语义核查（重点）

我核查了 `touch` 的实现口径是否与文档冲突：

- **文档**（`dccfef.txt` L162）只规定 materializer 覆盖「**delta→snapshot、快照重放、无 UI 可跑**」，**未规定** `touch` 的「未见即建」语义。
- **契约**（`entity.deltas.yaml`）只声明 `schema: EntityDelta`，**未规定** `op` 字段位置。
- **测试手算表**（`test_materializer.py` L83–91）对 `upsert/touch/remove` 三种 op 的自算结果自洽。

**结论**：`-3//2 = -2` 是 Python 地板除的正确结果，`touch B` 使 B「未见即建」入表，是实现自定口径、文档未禁止，**测试期望值从错误的 `-3` 修正为 `-2` 是修正错误断言，不是对齐实现掩盖缺陷**。方向正确。

### 2.4 治理细节：operators.py 不受 seal 保护

```
seal 组 = engine / core / meta / formation / body_form / test_stub / terminal
operators.py 不属其中任何一组，且无任何 DECISION 覆盖
```

所以这次修改**不触发 seal 审批**。它属阶段 2 任务范围（算子层是阶段 2 的载体），由你按阶段 2 整体一起提交，处理方式可行。

### 2.5 留痕要求（不阻断）

三处修复对应的实现自定口径，**建议写入契约或文档留痕**，避免日后被误认为文档要求：

1. `op` 来源口径「信封顶层或 payload 内均可」——契约未规定，是兼容实现。
2. `touch` 的「未见即建」（balance=0/qty=0）——文档未规定，是实现选择。
3. `mean_balance` 用地板除（负数向负无穷）——实现选择。

这些已在代码注释里部分留痕，**补齐到契约/文档即可，不阻断第 2 条通过。**

---

## 三、两项最终判定

| 项 | 判定 |
|---|---|
| **L357 改判「成立」** | **接受。** 依据仅 ①，③② 不作依据。但「成立」含义限定为「断言有分辨力且当前无缺口」，**不是**「断言证明视图不会抢事件」 |
| **operators.py 三处** | **通过。** 不越界、不夹带。均为阶段 2 新建代码内部修复，HEAD 不存在这些代码；operators.py 不受 seal 保护，不触发审批。留痕要求见 §2.5（不阻断） |

---

## 四、未完

- **第 3 条**（`v2/meta/` diff 归因口径）：仍挂着
- **第 4 条**（越过阶段 1 lock 推进阶段 2 是否追认）：仍挂着

---

## 五、现场

- 全部实测在主仓库完成（读取、注入测试、全量回归），主仓库代码**未被我修改**
- 探针脚本 4 个（`tmp_r18_op3.py` / `tmp_r18_t2.py` / `tmp_r18_fin.py` / `tmp_r18_kill*.py` 等），用后删除
- 复测数字：`pytest -k injection` 3 passed；全量 **397 passed in 126.62s**

**签署：独立固定审核工程师（reviewer）**
