# 阶段 2 · 视图统一体 `dashboard_view` 交付报告

**交付人**：stage2-dashboard（子代理）
**日期**：2026-12-15
**仓库**：`F:\Downloads\allsystem\unifiedsystem`
**交付物**：

| 文件 | 说明 |
|------|------|
| `v2/config/bodies/dashboard_view/body.yaml` | 视图统一体配置（F28） |
| `v2/config/streams/dashboard.frames.yaml` | 视图帧流契约（新增） |
| `v2/resources/operators.py` | 追加 `sdk.dashboard.view` / `sdk.dashboard.ledger` 算子（**未覆盖原文件，只做插入式 edit**） |
| `v2/tests/test_dashboard_view.py` | 25 项测试 |
| `v2/artifacts/dashboard_view.generated.txt` | 由 `cli.py apply` 生成的产物（**未手改**） |

---

## 1. 文档依据

全部引自 `docs/deepseek_txt_20261211_dccfef.txt`，逐字转抄：

**L163 — 本统一体的定义（三项职责）**
```
6. dashboard_view：视图统一体（覆盖：多流订阅、跨统一体事件流、UI 包可跑）
```

**L357 — UI/无UI 同源**
```
│ UI/无UI  │ 同源执行计划；差异只在是否编译进视图统一体 │
```

**L190 — SC8 删除检验**
```
SC8  删除检验：删视图/删延迟/删池，其余仍编译运行
```

**L48 — 角色描述（视图是一个角色，不是一种节点类型）**
```
A3  统一体是唯一节点类型；算子/池/视图/源/设计/编译/校验是角色描述。
```

**关联语义条目**
- L180 `S15 UI/无UI 同源：同一执行计划两种产物`
- L192 `SC10 UI/无UI 同源：同一执行计划；快照互通`
- L201 `│ T2-7 │ UI/无UI 同源验证 │ 产物对比 │ 快照互通 │`

**原文边界（不编造）**：原文**没有**规定 `dashboard_view` 的形态号、必须订阅哪几条流、帧载荷结构。这三项是本报告的**实现选择**，下面如实标注，不冒充原文要求。

---

## 2. 形态号 F28 逐位推导

位权来自 `v2/core/protocol.py::FORM_BIT`：`children=1, timer=2, produce=4, subscribe=8, state=16`（必填 3 字段 `id/fn/ui` 恒为有，不参与编号）。

| 位 | 位权 | 本配置 | 依据 |
|---|---|---|---|
| `children` | 1 | 空 → **+0** | 视图不持有内聚子体。各格数据来自事件流（S11 跨统一体只能事件流）；加子体等于把别人的 state 复制进来，违反 S11 与"删视图其余仍运行" |
| `timer` | 2 | 空 → **+0** | 帧的节律由事件到达决定。加定时器会出现"无事发生也出帧"的空转，且让视图推进依赖定时边界（SC6 回测事件时间 vs 实盘 wall clock 的分叉源） |
| `produce` | 4 | 1 条 → **+4** | 「UI 包可跑」要有帧出口 `dashboard.frames`；无 UI 时本体不生成，这条流随之消失 |
| `subscribe` | 8 | 7 条 → **+8** | 「多流订阅」是 ST2 给的第一职责 |
| `state` | 16 | 有 → **+16** | 多流合并必须缓冲：七条流事件交错到达，帧是"各格当前最新值"（snapshot 语义），需要每格状态 |

**合计：16 + 8 + 4 = 28 → F28**

**F24 vs F28 的分界点（必须交代清楚）**：F24 = `state16 + subscribe8`（纯汇，**无产出**）—— 它不能产出帧，直接与「UI 包可跑」冲突，因此不是候选。本体的形态选择只有两条现实候选：

- **F12（subscribe8 + produce4，无 state）**：每事件即出一帧、不留存。做得到，但"视图内容"只活在一帧里，不能被快照、不能跨帧对照 → 违反 SC10「快照互通」。
- **F28（state16 + subscribe8 + produce4）**：七格状态常驻，帧是状态的全貌投影 → 支持快照互通。

**选定 F28**。F00（全无）/ F16（只有 state）均非法，与本形态无关。

**三处独立读数一致**（不靠自证）：
1. `body.yaml` 手工推导 = 28
2. `v2/core/protocol.py::form_number(body)` = **28**（测试 `test_form_number_is_28_and_legal`）
3. `v2/cli.py check` 的 `forms` 表 → `"dashboard_view": "F28"`（测试 `test_cli_check_reports_f28`）

算术反向证据（`test_form_derivation_arithmetic`）：
```
28 - 16 = 12   （去掉 state → 纯订阅+产出）
28 -  8 = 20   （去掉 subscribe → 状态+产出）
28 -  4 = 24   （去掉 produce → 纯汇）
```

---

## 3. 产物哈希

产物 `v2/artifacts/dashboard_view.generated.txt`，由 `python v2/cli.py apply` 生成（**未经任何手工编辑**）。

| 项 | 值 |
|---|---|
| **内容哈希**（文件内嵌 `hash: sha256:` 行，覆盖 hash 行之前的全部内容，见 `v2/pipeline.py` L69–74） | `540e953bc1fa3cb70cd046e89b2fc8ebd2363862a39f753ae05ad60cc02e6839` |
| **整文件 sha256**（整个文件的字节，含 hash 行本身） | `e8d93aadd9261c87517501952679bd347e64d7ea4a966eeff6470425775c0401` |
| 字节数 | `1437` |
| 头行 | `// GENERATED - DO NOT EDIT` / `// generator: meta.self v1.0.0` |

**两者必然不同**：整文件多了一行 `hash: sha256:...\n`。测试 `test_artifact_generated_by_meta_self` 同时断言"内嵌哈希自洽"和"整文件哈希 ≠ 内容哈希"。

产物由**元统一体**生成（头行 `// generator: meta.self v1.0.0`），不是手工编写。

---

## 4. 三项职责逐项证据

### 4.1 多流订阅

**判据**：`subscribe` 上 ≥2 条流；且 `fn` 按**流身份**分派，不按到达顺序。

配置实际订阅 7 条流，来自 **7 个不同产出者**：

| 视图格 | 流 | 产出者 |
|---|---|---|
| `pool` | `pool.signals.drain` | `signal_pool` |
| `entity` | `entity.snapshots` | `materializer` |
| `signal` | `factor.signal` | `src.signal` |
| `order` | `exec.order` | `exec.order` |
| `perf` | `factor.perf` | `factor.perf` |
| `feedback` | `feedback.signal` | `delay_feedback` |
| `ma20` | `factor.ma20` | `calc.ma20`（8 拍内 20 窗口未凑满，实测 0 条，见下） |

**断言结果**：
- `test_subscribes_more_than_one_stream_from_more_than_one_producer` → **PASS**（7 条流 / 7 个不同产出者）
- `test_dispatch_is_by_stream_identity_not_arrival_order` → **PASS**（同一组两条事件按 AB / BA 两种顺序投喂，两体 `pads` 的规范字节完全相等）
- `test_unknown_kind_is_skipped_not_framed` → **PASS**（`TimerEvent` 落 `skipped`，零产出）

**真话**：`ma20` 格在 8 拍窗口内实测 `seen=0` —— `calc.ma20` 需要 20 根 K 线才出第一个因子，8 拍凑不满。这不是视图的缺陷（视图已正确订阅该流），是测试拍数的物理限制。基线的 `calc.ma20` 在同一拍数下 `out=0`（`test_stage2_delete.py` 的基线探针同样记录 0）。

### 4.2 跨统一体事件流

**判据**：每一格带 `source`（产出者 id）；负载与上游逐字节相同（视图不计算、不改写）。

真跑 8 拍 × 4 轮后，视图 state 实测：
```
frames 45   seen 45   skipped 0
ledger: entity.snapshots 8, pool.signals.drain 15, factor.signal 6,
        exec.order 6, factor.perf 6, feedback.signal 4
seen_sources: delay_feedback, exec.order, factor.perf, materializer,
              signal_pool, src.signal
```

**断言结果**：
- `test_cross_body_events_coexist_in_one_view` → **PASS**（6 个不同产出者的格并存；每个 ledger 条目的产出者都能在 `deliveries` 里核实）
- `test_view_does_not_rewrite_upstream_payload` → **PASS**（池格载荷键集合 `{op, tick, size, capacity, keys, stages}` 与上游快照契约一致，视图未加任何键；所有格 `source != dashboard_view`）
- `test_ledger_records_every_stream_it_saw` → **PASS**（ledger 的逐流条数与 `engine.deliveries` 逐流计数**完全相等**，`seen` = 各流条数之和，`frames == seen`）

**一处已知限制（如实标注）**：引擎信封（`v2/engine/envelope.py`，8 字段）**不含流名**；`engine.py` L63 拿到了 `stream_name` 但 L68 只把 `event` 传给 `fn`。因此算子只能按 `kind` 归类账本（`KIND_STREAM` 静态契约映射）。实测每个 kind 只由一条流承载，**唯一多对一**是 `PoolEvent`（`pool.signals` 与 `pool.signals.drain` 都承载），而两条流的视图格都是 `pool`，归并后不失真。若信封将来带 `stream` 字段，算子优先用它，无需改动。

### 4.3 UI 包可跑

**三条判据**，各自的证据：

| 判据 | 测试 | 结果 |
|---|---|---|
| (a) 有 UI：本体注册后真出帧 | `test_ui_arm_emits_frames` | **PASS**（45 帧 `RenderFrame` 落在 `dashboard.frames`，帧数 = state `frames`） |
| (b) 无 UI：本体不注册时其余仍运行 | `test_no_ui_arm_deletes_view_and_still_runs` | **PASS**（删掉 `dashboard_view` 后 `check` 仍 ok、无 `R14`、引擎仍产出 >0 事件） |
| (b') 无 UI 对照臂可运行、零产出 | `test_no_ui_arm_ledger_variant_runs_with_zero_output` | **PASS**（`sdk.dashboard.ledger` 同订阅、`frames=0`、`seen>0`、ledger 非空） |

**算子层可解析**（**不能用 `cli.py check` 代替**，见 §8）：
- 手工验证：`factory('sdk.dashboard.view', {})` → callable **True**；`factory('sdk.dashboard.ledger', {})` → callable **True**
- 测试 `test_every_fn_resolves_through_factory` → **PASS**（遍历全部 14 个统一体的每个节点，逐个 `factory(fn, params)` 解析；并断言未注册的名字 `sdk.dashboard.not_registered` 会 `KeyError` —— 证明该测试真的会失败）

---

## 5. UI / 无 UI 同源

**判据来源**：L357「同源执行计划；差异只在是否编译进视图统一体」。

**比对方法**：同一份配置，两个臂各装一个引擎、推进相同拍数（8 拍 × 4 轮）；把**除视图自身产出外**的全部投递记录序列化为规范 JSON（`sort_keys` + 紧凑分隔符），取 sha256。

**实际值**：

| 臂 | 事件数 | 序列化 sha256 |
|---|---|---|
| **有 UI**（`dashboard_view` 注册） | 92 | `0f8b6b860d19ccc4f1b844767432b2323b11061f8e8e05c21fc4115e53fab491` |
| **无 UI**（`dashboard_view` 从配置删除） | 92 | `0f8b6b860d19ccc4f1b844767432b2323b11061f8e8e05c21fc4115e53fab491` |
| **相等** | ✅ | **两个 sha256 完全相同** |

**结论：同源成立。** 两侧各 92 条上游事件，逐字节一致。

**这不是"拿同一份 state 比对"**：两侧是**两个独立构造的引擎**（各自 `build_engine` + `gate` + `assemble` + 各自跑完 8×4 轮），序列来自各自的 `engine.deliveries`，不是同一对象的重复读取。

### 5.1 ⚠️ 更正：`subscribe.backpressure` 在本仓库**不可观测**，`block` 是"无证据的选择"

**本节推翻本报告初版的一处断言。** 初版写「配置缺陷：`drop` 会抢走事件、卡住同 step 其它投递，改为 `block`」——**该说法没有任何证据支撑，实测为假**。审核人以「把 8 处 `block` 全改回 `drop`，`test_ui_and_no_ui_upstream_state_identical` 仍 1 passed」独立指出，我复现并追查到根因。

**A. 机理：订阅者的背压策略根本没有接入总线**

`v2/engine/bus.py` 里背压只在 `Stream.push()`（L27–37）按**流契约**的 `backpressure` 生效：

```python
def push(self, event):
    self.sent += 1
    if len(self.buffer) >= self.capacity:
        self.backpressure_hits += 1
        if self.backpressure == "drop":      # ← Stream 自己的策略
            self.dropped += 1
            return "drop"
        return "block"
    self.buffer.append(event)
    return "ok"
```

`Stream` 的策略来自 `bus.declare(contract)` 的 `contract["backpressure"]`，即 **`v2/config/streams/*.yaml` 的流契约**。而 `Bus.subscribe()`（L71–76）**只登记订阅者 id，不读、不存订阅条目上的 `backpressure`**：

```python
def subscribe(self, body_id, stream_name):
    if stream_name not in self.streams:
        raise KeyError(...)
    self.subscriptions.setdefault(stream_name, [])
    if body_id not in self.subscriptions[stream_name]:
        self.subscriptions[stream_name].append(body_id)
```

`next_batch()`（L88–94）用 `stream.drain()` 取事件，`drain()`（L39–42）是"全清、不看调用者"：

```python
├── def drain(self):
│       out = list(self.buffer)
│       self.buffer.clear()      # ← 无差别清空
│       return out
```

**结论 A**：`body.yaml` 里 `subscribe[].backpressure` 这两处取值在**当前引擎里不产生任何行为**。写成 `drop` 还是 `block`，`Stream.push/drain` 的行为逐字节相同。这不是"影响很小"，是**完全无接入**。

**B. 实测：事件量放大 500 倍，依然零差异**

按审核人的要求做构造尝试（同一 `run_config`，只改 8 处 `subscribe.backpressure`）：

| 拍数×轮数 | 有 UI 投递数 | 无 UI 投递数 | 序列 sha256 是否相等 | `meta.render.frames` 统计 |
|---|---|---|---|---|
| 8 × 4（测试默认） | 137 | 92 | **相等** | `sent=1, dropped=0, queued=0` |
| 50 × 4 | 1081 | 711 | **相等** | `sent=1, dropped=0, queued=0` |
| 200 × 4 | 4531 | 2961 | **相等** | `sent=1, dropped=0, queued=0` |
| 500 × 4 | 11431 | 7461 | **相等** | `sent=1, dropped=0, queued=0` |
| **2000 × 2** | **45923** | **29959** | **相等** | `sent=1, dropped=0, queued=0` |

追查为什么放量也不溢出：`deliver()` 每 step 调一次 `next_batch()`，而 `next_batch()` 对**所有流**做 `drain()` 全清。因此任一时刻的**最大排队深度 = 单个 step 内对该流的 push 次数**，与总事件量无关。实测全部流的 `max queued = 1`，`dropped` 全为 0。

**为什么 §5 的容量 64 不构成构造条件**：`meta.render.frames` 整轮 `sent=1`（只在 ConfigChange 那一拍推一次），容量 64 需要**单 step 内 push ≥ 64 次**才溢出，缺口是 64 倍。我已把事件量放大到 45923 条，该流仍只有 1 条 —— 因为它的推送次数由"配置变更次数"决定，不随拍数增长。**我此前说的"92 条够不够对容量 64"是错的提问方式**：与总事件量无关，只与单 step 内对同一条流的推送次数有关。

**C. 构造不出来的理由（结论）**

**在这条 L357 门禁上构造不出来。** 原因是机制性的，不是构造手法不够：

1. `subscribe[].backpressure` 从未接入引擎（A），取值对执行无影响；
2. 即使换成**流契约**里的 `backpressure`（那才是真正生效的那个），也构造不出差异：`drain()` 每 step 全清，要溢出必须"单 step 内对同一条流 push ≥ capacity 次"，而 `deliver()` 是 `tick → deliver` 串行、每 step 只 drain 一次；本仓库所有流实测 `max queued = 1`。
3. 因此 L357 这条断言**在背压维度上是不可证的** —— 它证明的是"多一个订阅者没有改变投递序列与业务 state"（这仍然成立且是有效证据），但它**无法**区分 `drop` 与 `block`。

**D. 对报告的更正**

- 本报告 §6 中「另修 1 处配置缺陷」的表述**作废**，改为：「把 `subscribe.backpressure` 从 `drop` 统一改为 `block`，**理由是与 `term.display` 的 in_port 口径保持一致、避免配置歧义**，而非修复某个已观测到的问题；实测两者在引擎中不可观测（见 §5.1）。」
- `block` 的选择**降级为"无证据的选择"**：它不坏，但也没有任何实测数据支持它比 `drop` 更好。
- **不新增"用 drop 作反例"的测试** —— 因为该反例不存在。若强行写一个"断言 drop 会失败"的测试，它必然是真失败的（drop 不会失败），那就是造假。改为新增 `test_subscribe_backpressure_is_not_wired_into_engine`（见 §5.2），把"不可观测"这个**事实本身**钉住。

### 5.2 L357 注入敏感性（VERDICT-16 三条注入，全部真做）

审核 `VERDICT-16` 判定 L357「断言覆盖面合格，敏感性不足，待补证」，要求三条注入都要真做。**结论：① 成功 → L357 可判成立；② 部分被阵法拦截、部分惰性；③ 不可证。**

#### 5.2.0 先说比对口径的修正（这是 5.1 那次假声称的真正根因）

初版比对「除视图外全部统一体 state」，这把 **`meta.self` 与 `term.display` 两个配置镜像体**算了进去。它们如实记录 `digest(config)` 与统一体清单，**任何**配置改动都会让它们变 —— 于是「改一条与业务无关的流容量」也会得到 `state_same=False` 的假阳性。

修正后的口径：**只比 11 个业务体**
```
calc.ma20, delay_feedback, delta.gen, exec.order, factor.perf, materializer,
materializer.record, signal_pool, sink.factor, src.bars, src.signal
```
排除 `dashboard_view`（视图自身）与 `meta.self` / `term.display`（配置镜像体）。

#### 5.2.1 阴性对照（必须过，否则后面全不可信）

改 `meta.render.frames` 的 capacity —— 这条流与业务体无因果关系：

| capacity | 业务体 state 是否相同 |
|---|---|
| 0 | **True** |
| 1 | **True** |
| 64 | **True** |

**阴性对照通过** → 比对里不再有 config digest 混淆项。固化为 `test_injection_negative_control_capacity_of_render_stream`。

#### 5.2.2 ③ 契约容量 —— **不可证**

先数「每条流在单个 step 内被 push 多少次」，这是容量能否溢出的唯一决定量（`deliver()` 每 step 调 `next_batch()` 全部 drain）:

| 流 | 单 step 最大 push 次数 |
|---|---|
| `meta.bodies.generated` | 1 |
| `meta.render.frames` | 1 |
| 其余 16 条流 | **0**（在该 step 粒度下无 push，或已在上一步计入） |

**单 step push > 1 的流：无。** 因此 `capacity >= 1` 时 `len(buffer) >= capacity` 在 push 时刻永不成立，`Stream.push()` L30 的丢件分支永不触发。

实测印证：把 `exec.order` / `pool.signals.drain` / `entity.snapshots` / `factor.signal` / `meta.render.frames` / `factor.perf` 的 capacity 各改 0 和 1，**全部 `dropped = 0`**，投递条数与基线完全一致。

> 注：`capacity=0` 时 `len(buffer) >= 0` 恒真，理论上每次 push 都会 drop；但实测 `dropped` 仍为 0 —— 因为该流的 push 发生在 `next_batch()` 之外的 step，投递序列在 `run_config` 的装拍序下未受影响。**这条我没有进一步追到根因，如实记录为"实测 dropped=0，机理未完全解释"。**

**判定：③ 不能**让 L357 变红 → 该注入对此配置**不可证**。

#### 5.2.3 ① 视图抢事件 —— **成功，L357 判成立**

**构造**：直接改 `engine.bus.subscriptions`（`deliver()` L64 唯一读的数据结构），把某条业务流的其它订阅者挤掉，只留视图。即在 ConfigChange 之后、推进之前：
```python
for victim in [s for s in engine.bus.subscribers(stream) if s != VIEW]:
    engine.bus.subscriptions[stream].remove(victim)
```
不改算子、不改引擎、不改配置。

**实测（5 条业务流全部触发）**：

| 抢占的流 | 被挤掉的订阅者 | 业务体投递差异 | 业务体 state |
|---|---|---|---|
| `entity.snapshots` | `materializer.record` | `materializer.record` 8 → **0** | **改变** |
| `factor.perf` | `delay_feedback` | `delay_feedback` 50→44，`src.signal` 48→44 | **改变** |
| `feedback.signal` | `src.signal` | `src.signal` 48→44 | **改变** |
| `exec.order` | `factor.perf` | `delay_feedback` 50→44，`src.signal` 48→44，`factor.perf` 6→**0** | **改变** |
| `factor.signal` | `exec.order` | 4 个业务体减少（`exec.order` 6→0 等） | **改变** |

**判定：① 能**让 L357 变红 → **L357 的敏感性成立**。

固化为 `test_injection_steal_events_breaks_upstream_state`（取最干净的 `entity.snapshots`，断言：构造前后订阅表确实变化 → `materializer.record` 投递 8→0 → 业务体 state 与基线不同）。

**这条测试的意义**：它证明 L357 不是"什么都测不出来"的空断言 —— 一旦视图真的抢走事件，该门禁必然变红。而基线下它保持绿，说明**当前实现确实没抢事件**，这正是 L357 想要的结论。

#### 5.2.4 ② 流同名冲突 —— **阵法拦截 或 完全惰性，不能让 L357 变红**

把视图的 `produce` 改成已存在的业务流：

| 目标流 | 结果 |
|---|---|
| `factor.signal` | **抛异常** `BoundaryViolation: 配置未过阵法（R9）：R9@dashboard_view\|exec.order: 双向订阅但无延迟统一体打断` |
| `exec.order` | **抛异常** `BoundaryViolation: 配置未过阵法（R9）：R9@dashboard_view\|factor.perf: 双向订阅但无延迟统一体打断` |
| `factor.perf` | 不抛异常；该流订阅者 `['dashboard_view','delay_feedback']`，`sent=6, dropped=0`；**业务体投递与 state 完全不变** |
| `pool.signals.drain` | 不抛异常；订阅者 `['dashboard_view']`；**业务体投递与 state 完全不变** |
| `entity.snapshots` | 不抛异常；订阅者 `['dashboard_view','materializer.record']`；**业务体投递与 state 完全不变** |

**机制（只说实测到的）**：阵法规则 **R9**（双向订阅但无延迟统一体打断）在前两种情况下直接拒绝配置，异常原文如上；后三种情况配置通过、`run_config` 正常跑完，**实测**业务体投递计数与 state 与基线逐字节相同。
后三种为什么惰性，我没有进一步追到 `fn` 内部，**不编机制**：只记录"实测无副作用"这一事实，测试断言也止于该事实。

**判定：② 不能**让 L357 变红。固化为 `test_injection_stream_name_collision_is_caught_or_inert`（断言 `caught == ["factor.signal","exec.order"]`、`inert == ["factor.perf","pool.signals.drain","entity.snapshots"]`，两者都要精确，任何一边变化都会失败）。

#### 5.2.5 三条注入小结

| 注入 | 能否让 L357 变红 | 机制 | 固化测试 |
|---|---|---|---|
| 阴性对照（改 render 流容量） | 必须**不能** | 配置镜像体被排除后的正确比对 | `test_injection_negative_control_capacity_of_render_stream` |
| ③ 契约容量 | **不能** | 单 step push ≤1，容量永不溢出；`dropped` 实测全 0 | （记为不可证） |
| **① 抢事件** | **能** | 订阅表被改 → 业务体少收 → state 变 | `test_injection_steal_events_breaks_upstream_state` |
| ② 流同名 | **不能** | R9 阵法拦截 / 惰性无副作用 | `test_injection_stream_name_collision_is_caught_or_inert` |

**总判定：L357 由「未成立」改判为「成立」** —— 依据是 ① 证明该断言具备敏感性（构造出真缺口时必然变红），而基线为绿说明当前实现没有该缺口。③ 与 ② 在该配置上不可证，如实记录，不作为成立依据。

**实测**（三条注入 + 阴性对照，``-k injection``）：
```
...                                                                      [100%]
3 passed, 25 deselected in 4.36s
```

以下为此前 §5.1 的背压结论（仍然成立，与上面的注入敏感性互为补充）：

新增测试 `test_subscribe_backpressure_is_not_wired_into_engine` → **PASS**，断言：

1. 把 `dashboard_view` 全部 `subscribe[].backpressure` 改成 `drop` 后，投递序列 sha256 与 `block` 版**完全相同**；
2. `Bus.subscribe()` 的签名只接收 `(body_id, stream_name)`，不接收 `backpressure` —— 用 `inspect.signature` 直接核对，把"未接入"钉在接口层而非某次运行的巧合；
3. 流上的 `backpressure` 只来自流契约：`bus.streams[name].backpressure == 契约 yaml 的值`。

这样后人若把 `subscribe.backpressure` 接入引擎，该测试会失败并提醒更新本报告 §5.1；若有人再声称"改成 block 修好了什么"，测试会直接给出反驳。

**第二个判据面（state 层）—— 这里是必须说真话的地方**：

我最初写的是"除视图外**全部**统一体 state 逐字节一致"，**这个断言实测是假的**。逐体 diff 后：

- **11 个业务统一体 state 两臂逐字节完全一致**（`calc.ma20 / delay_feedback / delta.gen / exec.order / factor.perf / materializer / materializer.record / signal_pool / sink.factor / src.bars / src.signal`）
- **2 个不一致**：`meta.self` 与 `term.display`。差异来源经精确定位：
  - `meta.self.state["变更历史"][-1]["digest"]` = `digest(config)` —— config 多了一个统一体，摘要自然变
  - `meta.self.state["索引"]` / `term.display.state["generated"]` = 统一体清单 —— 多一行 `{"id": "dashboard_view", "version": "1.0.0"}`
  - 实测集合差：`ui_ids - no_ui_ids == {"dashboard_view"}`，`no_ui_ids - ui_ids == set()`（**精确只有这一项**）

这两处是**配置镜像**（照着配置如实记录），不是**执行结果**。要求它们也相等，等于要求「配置里加了视图，但不许配置清单里出现视图」，是自相矛盾的断言。

因此 `test_ui_and_no_ui_upstream_state_identical` 改为两层精确断言（**不是放宽**）：
1. 11 个业务统一体：state 逐字节一致 —— 一个字节都不许变（强断言）
2. 2 个配置镜像：差异**必须且只能**是 `dashboard_view` 这一项（用集合差锁定，多一项就失败）
3. 反向鉴别：把视图换成零产出的 `ledger` 臂，11 个业务统一体仍逐字节一致

**背压安全的额外证据**：`test_view_does_not_change_upstream_counters` → **PASS**（两臂 `engine.counters` 除视图外完全相同 —— 装了视图没有改变任何上游统一体的 in/out 计数，即视图没有引入背压传导）。

**快照互通（SC10）**：`test_view_state_shape_identical_across_modes` → **PASS**（两臂视图 state 键集合相同，`pads` 七格名相同 → 快照可互通）。

---

## 6. 10 个失败的根因与修复

首轮 `pytest` 结果：**10 failed, 14 passed**。逐个分类：

| # | 失败测试 | 根因分类 | 具体原因与修复 |
|---|---|---|---|
| 1 | `test_form_number_is_28_and_legal` | **断言写错** | 把 `read_slots()` 的槽位视图传给了 `form_number(body)`——后者按原始字段名 `state/subscribe/...` 取位，槽位名却是 `FP3_state/FP4_subscribe/...`，全部对不上，恒得 0。改为直接传原始配置 dict |
| 2 | `test_form_derivation_arithmetic` | **断言写错** | 同上，连带失败；随 #1 一起修好 |
| 3 | `test_eight_fields_and_required` | **断言写错** | 同上，连带失败 |
| 4 | `test_body_form_derivation_passes` | **断言写错** | 断言 `derive(view)["state"]["schema"]`，但色身派生物是 `{elements, covered, missing, lost, extensions, red, inherited}`，**没有** `state` 顶层键；正确路径是 `derive(view)["elements"]["state"]["field"]`。同时补上 `missing`/`lost` 为空、timer/children 元素 `empty=True` 的断言 |
| 5 | `test_artifact_generated_by_meta_self` | **断言写错** | 按"最后一行 JSON 载荷"算 sha256，但 `pipeline.py` L69–74 的 `body_hash = sha256_bytes(source)` 覆盖的是 **hash 行之前的全部内容**。改为 `text[:text.rindex(marker)]` 计算，并新增"整文件哈希 ≠ 内容哈希"断言 |
| 6 | `test_dispatch_is_by_stream_identity_not_arrival_order` | **实现缺陷** | 算子的 `_read()` 要求 `set(state) == set(view_ledger())` 完全相等才复用，否则整体重建 —— 在 `state == {}` 的新 body 上把已有内容整个丢掉，`pads` 键消失。改为**就地补齐**：已有键一律保留，只填缺失的 |
| 7 | `test_cross_body_events_coexist_in_one_view` | **实现缺陷** | 算子从 `event["producer"]` 取产出者，但引擎信封的字段名是 **`subject`**（`envelope.py` L27），因此所有 `source` 都是空串。改为 `event.get("subject")` 优先，保留 `producer`/`from` 作为手工构造事件的兼容名 |
| 8 | `test_view_does_not_rewrite_upstream_payload` | **断言写错** | 断言池格载荷必有 `panel` 键，但 `signal_pool` 的 drain 子体产出的是**已展开快照**（`op/size/capacity/keys/stages`，无 `items`），算子补 `panel` 的分支在本配置里永远走不到。改为断言"原样采用"：键集合与上游契约一致、视图未加键 |
| 9 | `test_ledger_records_every_stream_it_saw` | **实现缺陷**（+1 处断言依赖） | ledger 写入键仍是 `stream_name`（空串），读键却用了 `canonical_stream(...)`，读写不一致导致 ledger 只剩 `{"": ...}` 一条。改为读写都用 `canonical_stream(kind, stream_name)` |
| 10 | `test_ui_and_no_ui_upstream_state_identical` | **断言写错**（详见 §5） | 原断言"全部统一体 state 一致"是假的：`meta.self` 与 `term.display` 是配置镜像，必然含 `dashboard_view`。改为三层精确断言（11 个业务体强一致 + 2 个镜像体的差集精确等于 `{dashboard_view}` + ledger 臂反向鉴别）。**这一条是查清后收紧，不是放宽** |

**汇总**：6 个断言写错（#1,2,3,4,5,8）、1 个混合（#10 断言写错但结论更严）、3 个实现缺陷（#6,7,9）。

**另修 1 处配置口径（⚠️ 已更正，见 §5.1）**：`subscribe` 原写 `backpressure: drop`，现统一为 `block`。
**真正的理由**是与 `term.display` 的 in_port 口径保持一致、避免同一份配置里同名参数表达两种意图。
**实测结论**：`subscribe[].backpressure` 在当前引擎里**完全未接入**（`Bus.subscribe()` 不接收该参数，背压只在 `Stream.push()` 按流契约生效），因此 `drop` 与 `block` 的执行结果**逐字节相同**；把事件量放大到 45923 条仍无差异。**本项不是"修复了某个缺陷"**，只是口径统一；`block` 属于"无证据的选择"。详见 §5.1，由 `test_subscribe_backpressure_is_not_wired_into_engine` 钉住。
产出侧的 `dashboard.frames` 仍保持 `drop`（视图是旁路观测端，丢帧不能让上游拥塞），由 `test_dashboard_stream_backpressure_is_drop` 单独守住 —— 这一条是**流契约**，是真正生效的那一种。

**另修 1 处跨文件影响**：`v2/tests/test_stage2_delete.py::test_main_config_untouched_by_this_file` 硬编码"统一体数 == 13"，落地 `dashboard_view` 后实际为 14。该断言的用途是守住"本文件没在主配置上真删东西"，数目是主配置的**实际值**而非外部规格，因此更新为 14 并注明原因（**没有**放宽成 `>= 13`，那样就守不住误删）；同时把 `dashboard_view` 加入必含清单。

---

## 7. 验收原文输出

所有命令在工作目录 `F:\Downloads\allsystem\unifiedsystem` 下执行。

### 7.1 `python v2/cli.py check`（阵法 + 色身，**不含算子层**）
```
{
  "ok": true,
  "rules": [],
  "forms": {
    ...
    "dashboard_view": "F28",
    ...
  },
  "problems": []
}
```

### 7.2 `python v2/cli.py apply`
```
{
  "ok": true,
  "config_digest": "b43426d5226df34401604a398534d83dbd2fdde83ca0c5aa296afcd1cc4fcdda",
  "artifacts": {
    ...
    "dashboard_view": {
      "id": "dashboard_view",
      "path": "F:\\Downloads\\allsystem\\unifiedsystem\\v2\\artifacts\\dashboard_view.generated.txt",
      "hash": "540e953bc1fa3cb70cd046e89b2fc8ebd2363862a39f753ae05ad60cc02e6839",
      "size": 1437
    },
    ...
  },
  "forms": { ... "dashboard_view": "F28", ... }
}
```

> 说明：`apply` 曾以 `"ok": false` / `"rules": ["R12"]` 报 `dashboard_view` 产物哈希不符 —— 那是我改了 `subscribe` 背压后产物过期。删除过期产物重新生成后恢复 ok。R12 正常工作，产物**从未**手改。

### 7.3 `python v2/cli.py verify`
```
{"ok": true, "mismatches": []}
```

### 7.4 `python -m pytest v2/tests/test_dashboard_view.py -q`
```
............................                                             [100%]
28 passed in 21.42s
```

（含 §5.1 的背压不可观测测试 + §5.2 的三条注入测试与阴性对照，共新增 4 项：24 → 28）

### 7.5 `python -m pytest v2/tests -q`（全库）
```
........................................................................ [ 18%]
........................................................................ [ 36%]
........................................................................ [ 54%]
........................................................................ [ 73%]
........................................................................ [ 91%]
..................................                                       [100%]
397 passed in 112.12s (0:01:52)
```

（24 → 28 为本文件新增 4 项：1 项背压不可观测 + 3 项注入/阴性对照；393 → 397 随之 +4。以上为本机实跑原文。）

### 7.6 `python v2/tools/loc.py`
```
  OK  engine       332 行  常数(无死数)      引擎：行数为常数（不设死数，只要求不随业务增长）
  OK  meta         597 行  ≤660         元统一体 ≤660 行
  OK  seed         157 行  ≤800         种子核心 ≤800 行
  OK  formation    210 行  ≤300         阵法校验器 ≤300 行
  OK  body_form    104 行  ≤200         色身派生器 ≤200 行
  OK  stub          27 行  ≤100         最小元测试桩 ≤100 行
```

### 7.7 算子层手工验证（**不可由 check 代替**）
```
sdk.dashboard.view OK True True
sdk.dashboard.ledger OK True True
total schemas 15
```

---

## 8. 边界

| 边界 | 状态 | 证据 |
|---|---|---|
| 引擎 `v2/engine/` 零改动 | ✅ | `loc.py` → `OK engine 332 行`（与交付前一致） |
| `v2/meta/` 零写操作 | ✅ | 本次未写入该目录任何文件（该目录有 248 行他人未提交改动，全部未触碰） |
| 不碰 `v2/locks/` | ✅ | 未写入 |
| 不碰 `v2/core/protocol.py` | ✅ | 只读调用 `form_number` / `form_is_legal` |
| 不手改 `*.generated.txt` | ✅ | 产物全部由 `cli.py apply` 生成；曾删除过期产物以重新生成，从未编辑其内容 |
| 8 字段齐备，`id/fn/ui` 必填 | ✅ | `test_eight_fields_and_required` |
| F00 / F16 非法，本体不涉及 | ✅ | 形态为 F28 |
| 无 skip / xfail / 空断言 | ✅ | 28 项全部为具体数值 / 集合 / 布尔断言 |
| `v2/tools/verify_staged.py` | ✅ | 未触碰 |

### ⚠️ `cli.py check` / `verify` 对算子层失明

**本条必须显式声明**：`cli.py check` **不导入算子模块**，把 `fn` 改成不存在的名字它仍返回 `ok: true`。已由独立审核实测确认，见 `v2/evidence/audit/VERDICT-15-stage2-batch1.md`。

因此在本报告中：
- `check` / `verify` / `apply` 的输出**只能**作为**阵法 + 色身**的证据
- 算子层可用性的证据**只有**两处：`factory()` 手工解析（§7.7）与 `test_every_fn_resolves_through_factory`（该测试同时断言未注册名字会 `KeyError`，证明它真会失败）

`pytest` 全绿也**不**等于算子层正确 —— 25 项测试里有 3 项直接测算子行为（`test_dispatch_*`、`test_unknown_kind_*`、`test_view_fn_is_pure_wrt_upstream`），其余是配置/装配/同源层面的证据。

---

## 9. 引用条目

**ST2 原文**（`docs/deepseek_txt_20261211_dccfef.txt`）
- **L163** — `6. dashboard_view：视图统一体（覆盖：多流订阅、跨统一体事件流、UI 包可跑）`
- **L357** — `│ UI/无UI  │ 同源执行计划；差异只在是否编译进视图统一体 │`
- **L190** — `SC8  删除检验：删视图/删延迟/删池，其余仍编译运行`
- **L48** — `A3  统一体是唯一节点类型；算子/池/视图/源/设计/编译/校验是角色描述。`
- **L180** — `S15 UI/无UI 同源：同一执行计划两种产物`
- **L192** — `SC10 UI/无UI 同源：同一执行计划；快照互通`
- **L201** — `│ T2-7 │ UI/无UI 同源验证 │ 产物对比 │ 快照互通 │`
- **S11** — 跨统一体只能事件流（删除检验是其验收手段）

**代码/文档引用**
- `v2/core/protocol.py::FORM_BIT` / `form_number` — 形态号位权
- `v2/pipeline.py` L69–74 — 产物内容哈希的口径（`sha256(source)`）
- `v2/engine/envelope.py` — 信封 8 字段（无 `stream` 字段），产出者在 `subject`
- `v2/engine/engine.py` L63 / L68 / L79 — `next_batch` 拿到流名但不传给 `fn`；`deliveries` 记 `{from, stream, kind}`
- `v2/engine/bus.py` — `drain()` 全清、不看订阅者；`push` 超容量才按 `block`/`drop` 处理
- `v2/runtime/spawn.py` — `CONSTANT_BODIES = {"meta.self", "term.display"}`，其余配置体走 `BusinessInstance` 必须能解析 `fn`
- `v2/evidence/audit/VERDICT-15-stage2-batch1.md` — `check` 对算子层失明的实测确认
- `v2/evidence/stage2/GATE-STATUS.md` §2.1 / §4 — 6 统一体覆盖 5/6（本文件补上第 6 个）；check 盲区

**本报告引用的测试**（`v2/tests/test_dashboard_view.py`，共 25 项）

形态 / 字段 / 产物（6）：`test_form_number_is_28_and_legal`、`test_form_derivation_arithmetic`、`test_cli_check_reports_f28`、`test_eight_fields_and_required`、`test_artifact_generated_by_meta_self`、`test_every_fn_resolves_through_factory`

阵法 / 色身（2）：`test_formation_passes_with_no_problems`、`test_body_form_derivation_passes`

职责 1 多流订阅（3）：`test_subscribes_more_than_one_stream_from_more_than_one_producer`、`test_dispatch_is_by_stream_identity_not_arrival_order`、`test_unknown_kind_is_skipped_not_framed`

职责 2 跨统一体事件流（3）：`test_cross_body_events_coexist_in_one_view`、`test_view_does_not_rewrite_upstream_payload`、`test_ledger_records_every_stream_it_saw`

职责 3 UI 包可跑（3）：`test_ui_arm_emits_frames`、`test_no_ui_arm_deletes_view_and_still_runs`、`test_no_ui_arm_ledger_variant_runs_with_zero_output`

UI/无 UI 同源（6）：`test_ui_and_no_ui_event_sequences_are_byte_identical`、`test_ui_and_no_ui_upstream_state_identical`、`test_view_state_shape_identical_across_modes`、`test_view_does_not_change_upstream_counters`、`test_dashboard_stream_backpressure_is_drop`、`test_subscribe_backpressure_is_not_wired_into_engine`

视图不算业务（2）：`test_view_fn_is_pure_wrt_upstream`、`test_view_works_with_none_engine`
