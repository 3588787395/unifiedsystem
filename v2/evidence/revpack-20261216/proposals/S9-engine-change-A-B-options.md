# S9「引擎零改动」冲突：A/B 方案成文对照 + 旧断言精确替换文本（草案 · **未登记 · 待人类裁定**）

> 对应 VERDICT-38 十六轮最低交付清单第 3 项：「A/B 方案成文对照 + 旧断言精确替换文本」。
> 本件为**实现侧备料**：把 §10.1 第 3 项「S9 治理冲突未裁」拆成 A 方案 / B 方案两条**成文**
> 路径供人类选择，并把两处旧断言（`v2/tests/test_dashboard_view.py`）给出**逐字替换文本**。
> **不改**引擎、**不改**测试、**不改**锁、**不重封**。选择与签批属人类侧。

## 0. 冲突本体（事实，§5.1/§5.2/§5.3）
1. 未修补引擎存在两个 S9 缺口（raw/15，p7）：**静默丢事件**（block 策略推 3 条，
   `sent=3 dropped=0 buffer=1 backpressure_hits=2`，实际接受 1）；
   **计数器失明**（`Engine.deliver` 背压阻断时 `counters['prod'] {'in':3,'out':3}` 全加，
   out 计的是**尝试**不是**成功**）。另：背压缓冲不入快照、`Bus.restore_state` 为空函数。
2. 拟定修复 = `v2/evidence/stage2/s9-a2-sandbox.patch`（866 行，改 bus.py +158、engine.py +27、
   spawn.py +3、新增 test_backpressure_s9.py 518 行/13 测试）；打补丁后 `loc.py`：
   **engine 428**（bus 87→173，engine 109→119）。
3. 而 v2 预算与 ST2 退出条件（v12.0 L205–207）要求「引擎零改动」与 **332** 常数
   （raw/07 实测盘上 engine LOC 332，与 B/C 声明一致）→ **「引擎零改动」字面不可达**
   （S9 的技术缺口在 `engine/bus.py` 内，不可能在不动引擎的情况下修好）。
4. 连带次序冲突（§5.3）：B 把 `engine/timer.py` 列入 changed_files，C 写「未改 engine（332
   常数，零改动）」；若 B/C/S9 三者次序不定，B/C 的「引擎 332/零改动」陈述在 S9 实施后同时失效。

## 1. A 方案：维持「引擎零改动」字面退出条件（S9 维持未通过）

| 维度 | 含义 |
|---|---|
| 抓手 | 阶段 2 退出条件保持 v12.0 L205–207 原文（引擎零改动 + 332 常数）不松口 |
| 对 S9 的处置 | `s9-a2-sandbox.patch` **不实施**；S9 维持「未通过（技术缺口）」 |
| 对 B/C 的处置 | C「未改 engine」的陈述继续保持成立；B 的 `engine/timer.py` changed_files 需在重写 DECISION-B 时处理（raw/48 已证 timer 现状，见第 2 项草案） |
| 需要人类做的事 | ① 明确 S9 是否**降级**为阶段 2 之后的整改项；② 或书面接受「S9 未通过」而仅以此状态提交审签；③ B/C 次序另行裁定 |
| 代价 | 静默丢事件 / 计数器失明 / 快照不含背压缓冲三个缺口继续留在产品里；ST2 无法宣称完整通过 |
| 不可宣称 | 不能宣称 S9 已修、不能宣称引擎零改动且 S9 通过同时成立 |

## 2. B 方案：批准引擎改动（S9 达标，退出条件改写）

| 维度 | 含义 |
|---|---|
| 抓手 | 人类授予「S9 允许改引擎」许可；阶段 2 退出条件改写为等价表述（如「引擎改动限于 bus.py/engine.py 的背压与计数口径，total ≤ 428 LOC；DECISION 记录前后行数」） |
| 对 S9 的处置 | 批准 `s9-a2-sandbox.patch`，经新 DECISION + 重封后入库；engine 332 → 428 |
| 对 B/C 的处置 | B/C 重写时把「引擎 332/零改动」改为「引擎 428（S9 A2 实施后），详见 S9 新 DECISION」；B 的 `engine/timer.py` 与新单**合并封存**（见第 4 项修复版 lock.py 的 F3 多单合并封存，raw/47） |
| 需要人类做的事 | ① 引擎改动许可；② 逐条答复 A-1..A-5（§7.1 / REPORT §6 L389–412）；③ 批准 rewrite 两处旧断言；④ 批准退出条件改写；⑤ 新 DECISION + 重封 + 重审 |
| 代价 | 引擎 LOC 332→428（bus +86 / engine +10）；测试基线改变（见 §3）；「引擎零改动」原字面条件作废 |
| 不可宣称 | 在人类签批前不得实施补丁；不得宣称引擎改动已获授权 |

## 3. A/B 对照（决策要点）

| 要点 | A 方案 | B 方案 |
|---|---|---|
| S9 是否达标 | 否（维持未通过） | 是（补丁入库后） |
| engine LOC | 332（不变） | 428（bus 87→173，engine 109→119） |
| v12.0 L205–207 退出条件 | 原样保留 | 需改写为等价表述并归档 |
| 两处旧断言 | 保持原样（block 断言仍描述未修行为） | 需按 §4 精确替换 |
| 新 DECISION | 无（S9 不实施） | 需要（S9 A2 单，与 B/C 次序另裁） |
| 阶段 2 可否提交审签 | 可以以「S9 未通过」状态提交 | 补齐后可提交 |
| 实现侧工作量 | 无 | 实施补丁 + 重写 DECISION + 重封 + 单跑 13 项新测试 |

> 两方案的**次序**选择（先批 A 还是先批 B、B/C 与 S9 单的合并或分立）属 §5.3 治理次序冲突，
> 需人类一并裁定。

## 4. 旧断言精确替换文本（`v2/tests/test_dashboard_view.py`）

> 仅 **B 方案** 需要；A 方案两处保持原样。以下为逐字替换件，**尚未写入**测试文件。

### 4.1 第一处：L824–825（接口签名断言）

原文（L823–825）：

```python
    # (1) 接口层：订阅接口不接收背压策略
    params = list(inspect.signature(Bus.subscribe).parameters)
    assert params == ["self", "body_id", "stream_name"], params
```

替换为：

```python
    # (1) 接口层：订阅接口不接收背压策略（S9 后仍钉住「背压只由流契约决定」语义）
    params = list(inspect.signature(Bus.subscribe).parameters)
    assert params == ["self", "body_id", "stream_name"], params
    assert "backpressure" not in params, params
```

说明：原断言在 A2 补丁下**仍然成立**（补丁未改 `Bus.subscribe` 签名）；此处只是把语义
钉死，避免将来有人把策略塞回订阅接口。**不改变判定结果**。

### 4.2 第二处：L863–864（block 下 dropped==0 断言）

原文（L860–865）：

```python
    for i in range(10):
        b_drop.publish("s", {"i": i})
        b_block.publish("s", {"i": i})
    assert b_drop.stats()["s"]["dropped"] == 6
    assert b_block.stats()["s"]["dropped"] == 0
    assert b_drop.stats()["s"]["queued"] == b_block.stats()["s"]["queued"] == 4
```

替换为：

```python
    for i in range(10):
        b_drop.publish("s", {"i": i})
        b_block.publish("s", {"i": i})
    # drop 策略：超出容量的消息被丢弃（dropped=6，queued=4）
    assert b_drop.stats()["s"]["dropped"] == 6
    # block 策略：超出容量不丢弃，改为背压命中（dropped=0，backpressure=6，queued=4）
    # 旧断言是 block 下 dropped==0；block 语义含「不丢弃」，dropped=0 仍成立——
    # 变化的是：补丁后 block 下 queued 仍为 4、新增 backpressure 计数口径（见 4.3）。
    assert b_block.stats()["s"]["dropped"] == 0
    assert b_drop.stats()["s"]["queued"] == b_block.stats()["s"]["queued"] == 4
```

> **诚实标注（必须与人类讲清）**：§5.2 记载「修后该测试新增失败 1 项」，但按 §4.2 逐字比对，
> **L863–864 的 block `dropped==0` 在 A2 补丁后仍成立**（block 策略本来就不丢弃）。
> 真正会红的是**同测试函数内 L848 行**「订阅者策略不影响任何流上的丢弃计数」——该断言要求
> drop 臂与 block 臂在**流契约**层 dropped 相等，而补丁后 block 臂的流契约 backpressure 计数改变、
> 且 L840 的两臂序列逐字节相同断言可能因投递/背压记录不同而红。**具体红项需在补丁应用后实测**，
> 现在不给结论（沙盒补丁未入库，无法在本轮实测）。§4.2/§4.3 仅为替换文本备料。

### 4.3 需重判的第三处（诚实标注，不假装已定）

L845–848（订阅者策略不影响任何流上的丢弃计数）：

```python
    # 且订阅者策略不影响任何流上的丢弃计数
    drop_stats = drop_engine.bus.stats()
    block_stats = block_engine.bus.stats()
    assert {k: v["dropped"] for k, v in drop_stats.items()} == {k: v["dropped"] for k, v in block_stats.items()}
```

判定（待补丁应用后实测确认）：该断言只比较 `dropped` 字段，不含 `backpressure`；
若补丁后两臂 dropped 仍相等，则该处**不红**；若 block 臂 droppeed 改变则红。
**本轮不预写替换文本**——避免把未实测的假设写成定论（护栏①：不得以不实修不实）。

## 5. 交付与边界
- 本件 + 第 2 项两份 DECISION 重写草案 + 第 4 项修复版 lock.py/raw/47 + p19 测试实测
  （raw/49），构成十六轮对 §10.1 第 3/2/4/5 项的实现侧备料。
- **不能宣称**：本件不是人类裁定；选 A 还是选 B、A-1..A-5 的逐条答复、退出条件改写、
  旧断言重写批准，全部属人类侧。未签批前不得实施补丁、不得重封、不得宣称 S9 通过。
- **不可回避**：A 方案下 S9 维持未通过；B 方案需新 DECISION + 重封 + 与 B/C 次序合并裁定。

---
*本件为十六轮实现侧备料；登记、签批、实施、重封均待人类指令。*