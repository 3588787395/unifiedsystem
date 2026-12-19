# ST2 · 延迟统一体 `delay_feedback` 交付报告

> 生成时间：2026-12-15（Asia/Shanghai）
> 交付人：subagent `stage2-delay`
> 仓库：`F:\Downloads\allsystem\unifiedsystem`

---

## 0. 一句话结论

`delay_feedback` 已落地为 **F30「有状态定时算子」**，与 `src.signal`(F30) / `exec.order`(F28) / `factor.perf`(F28) 一起构成 SC4 反馈环
「信号 → 执行 → 绩效 → **延迟** → 信号」，**出队只发生在引擎唯一定时器的边界上**，
`fn` 从不返回 `next_trigger`，环在结构上被打断，实测无死锁、无残留、无发散。
五项验收命令全部真实通过（原文见 §6）。

**本轮增量**：按 lead 点名，补齐运行时类语义 **S1 / S3 / S4** 与场景 **SC1 / SC2 / SC5 / SC6** 的逐项实测
（连同既有 S2 / S8 / S9 / S11 / S13 / SC4，本负责体语义覆盖 **9/15**、场景覆盖 **5/10**）。
测试文件由 25 条扩到 **34 条全过**；逐项盘点表见 §10。

---

## 1. 约束对照表（逐条引用约束总表条目号）

| 条目 | 内容 | 本交付如何满足 | 证据 |
|---|---|---|---|
| **S2** | 定时源：`TimerEvent` 驱动产出，**不到时无事件** | 出队只在 `state.tick` 到达 `item.due`（= 入队拍 + `delay`）时发生；队列空或未到时的拍，`fn` 返回 `[]` | §6.4 `test_s2_*`（4 条）+ §5 实测表（clock 1–4 `deq=0`，clock 5 才 `deq=1`） |
| **S5** | 反馈环：显式延迟统一体打断 | 绩效**只入队不回吐**；回吐只在下一个定时边界 → 上下游不在同一次事件投递里 | §6.4 `test_s5_*`（6 条）+ §5 投递边表 |
| **S13** | 唯一定时器：**先续订再发布，不返回 next_trigger** | `make_delay` 全源码不含 `next_trigger` / `timer.register` / `timer.step` / `_heap` / `renewals` | §6.4 `test_delay_fn_never_returns_...`；§5 `renewals: 90 fired: 90 heap size: 6` |
| **SC4** | 反馈环：信号→执行→绩效→延迟→信号，**无死锁** | 四段全部真实发生且闭回；每轮 `step()` 后总线零残留；幅度有界 | §5 实测表 + §6.4 `test_sc4_*`、`test_s5_no_residue_after_each_step` |
| **U1/U2** | 统一体 8 字段；`id/fn/ui` 必填 | 配置恰好 8 个协议字段，无缺无多 | §6.4 `test_delay_body_declares_exactly_the_8_protocol_fields` |
| **U4 (R2)** | 效果只含 `StateUpdate` / `EventProduce` | `effects: [StateUpdate, EventProduce]` | §6.4 `test_delay_fn_effects_only_state_and_events` |
| **U6 (R4)** | `timer.interval > 0`，`end_time == inf` 或 `> now` | `interval: 1`，`end_time: inf` | §6.4 `test_timer_is_legal_and_renews_forever` |
| **U11 (R9)** | 双向订阅必须有延迟统一体打断 | 环上唯一的延迟边就是 `delay_feedback`；把延迟边短路成无延迟直连，R9 立刻报 | §6.4 `test_whole_config_passes_formation_including_r9`（正例）+ `test_r9_fires_when_the_delay_edge_is_short_circuited`（反例） |
| **U14 (R12)** | 产物哈希与重生成字节一致 | `verify` → `{"ok": true, "mismatches": []}`；产物内嵌 hash 与重生成字节 sha256 逐字节相符 | §6.3 + §4.2 |
| **E7/E8/T7** | 续订由引擎负责；定时器堆不快照 | 统一体只消费 `TimerEvent`；`delay_queue` 住在 `state` 里，字节级快照带得走在途延迟 | §6.4 `test_sc4_snapshot_carries_inflight_delay` |
| **L3/L4** | 定义层 → 产物层（GENERATED 头 + sha256） | 四份产物均带 `// GENERATED - DO NOT EDIT` 与 `hash: sha256:` 行 | §4.2 |

**引擎 / 元统一体铁律**：`v2/engine/` 未改一行（`loc.py` 常数 **332** 行）；`v2/meta/` 本次零改动（§6.5 说明工作区里那些 diff 的归属）。

---

## 2. 拓扑：SC4 反馈环

```
                    ┌──────────────────────────── 反馈环（S5 / SC4）────────────────────────────┐
                    │                                                                          │
             ┌──────┴───────┐   factor.signal   ┌────────────┐   exec.order   ┌──────────────┐ │
 engine.to_bus│  src.signal  │ ───SignalEvent──▶ │ exec.order │ ──OrderEvent─▶ │ factor.perf  │ │
 (TimerEvent) │     F30      │                   │    F28     │                │     F28      │ │
             └──────▲───────┘                    └────────────┘                └──────┬───────┘ │
                    │                                                                │         │
                    │ feedback.signal                            factor.perf          │         │
                    │  FeedbackEvent                                PerformanceEvent    │         │
             ┌──────┴───────────────────────────────────────────────────────────────────────────▼──┐
             │                              delay_feedback  F30                                     │
             │  入队：PerformanceEvent ─▶ state.delay_queue（就地不回吐）                          │
             │  出队：自己的 TimerEvent(flush_delay, interval=1) ─▶ 放行 due<=tick ─▶ feedback.signal │
             └────────────────────────────────────────────────────────────────────────────────────────┘
```

- **入队与出队物理分离**：绩效到达那一刻只排队（`enqueued++`，零产出）；回吐发生在**下一个定时边界**。
  这就是 S5 要求的"环被打断"——上下游不在同一次事件投递里互相触发。
- **延迟量 = 2 拍**（`params.delay: 2`）：实测入队拍 `n` → 出队拍 `n+2`。
- **节律唯一来源**：`delay_feedback.flush_delay`，由引擎唯一定时器续订与发布。

---

## 3. 形态号推导

位权（由 F01/F02/F04/F08/F16 反解）：`children:1, timer:2, produce:4, subscribe:8, state:16`。

### 3.1 `delay_feedback` → **F30**

| 位 | 有无 | 权重 | 本次取值依据 |
|---|---|---|---|
| `state` | 有 | 16 | 延迟队列 `delay_queue` 必须住在 `state` 里，字节级快照才带得走在途延迟（T7 / E9） |
| `subscribe` | 有 | 8 | `factor.perf`（入队侧）+ `engine.to_bus`（出队侧 TimerEvent） |
| `produce` | 有 | 4 | `feedback.signal`（回吐给信号源） |
| `timer` | 有 | 2 | `flush_delay` interval=1, end_time=inf（出队唯一节拍） |
| `children` | 无 | 0 | 无内聚子体 |

**16 + 8 + 4 + 2 = 30 → F30「有状态定时算子」**（非 F00/F16，有端口有定时，R13 合法）

### 3.2 环上另外三个统一体

| 统一体 | state | subscribe | produce | timer | children | 合计 | 形态 |
|---|---|---|---|---|---|---|---|
| `src.signal` | 16 | 8（`engine.to_bus` + `feedback.signal`） | 4（`factor.signal`） | 2（`emit_signal`） | 0 | 30 | **F30** |
| `exec.order` | 16 | 8（`factor.signal`） | 4（`exec.order`） | 0 | 0 | 28 | **F28** |
| `factor.perf` | 16 | 8（`exec.order`） | 4（`factor.perf`） | 0 | 0 | 28 | **F28** |

`apply`/`check` 实测返回的 `forms` 与此逐一吻合（§6.2）。

---

## 4. 配置全文与产物哈希

### 4.1 配置（4 个统一体 + 4 条流 + 4 个事件契约）

| 文件 | 作用 |
|---|---|
| `v2/config/bodies/delay_feedback/body.yaml` | **本任务主体**（全文见 §4.3） |
| `v2/config/bodies/src.signal/body.yaml` | 环的起点：定时发射信号，接收延迟回吐 |
| `v2/config/bodies/exec.order/body.yaml` | 执行段 |
| `v2/config/bodies/factor.perf/body.yaml` | 绩效段 |
| `v2/config/streams/factor.signal.yaml` | `factor.signal` 流契约 |
| `v2/config/streams/exec.order.yaml` | `exec.order` 流契约 |
| `v2/config/streams/factor.perf.yaml` | `factor.perf` 流契约（`delay_feedback` 的入队源） |
| `v2/config/streams/feedback.signal.yaml` | `feedback.signal` 流契约 |
| `v2/config/events/signal_event.yaml` | `SignalEvent` |
| `v2/config/events/order_event.yaml` | `OrderEvent` |
| `v2/config/events/performance_event.yaml` | `PerformanceEvent` |
| `v2/config/events/feedback_event.yaml` | `FeedbackEvent` |

### 4.2 产物 sha256

两种哈希都要区分清楚（否则会被误读成"不一致"）：

- **内容哈希**：`sha256(产物中 hash 行之前的那段 source 字节)`，由 `v2/pipeline.py:70` 计算并写入产物 `hash:` 行，`verify` 用它校验（R12）。
- **整文件哈希**：额外多含末尾那行 `hash: sha256:...`。

| 产物 | 内容哈希（= 产物内嵌 `hash:` 值，`verify` 校验对象） | 整文件 sha256 | 字节数 |
|---|---|---|---|
| `v2/artifacts/delay_feedback.generated.txt` | `8d5aad17ba6ce99bb6330ce9f754c3e245f2dc2558b3dfc1407d634bfb804d03` | `638d195b74ec0a2e934e31a58df2d2b5bf531a694ddde3bca6e619be153f61ff` | 1099 |
| `v2/artifacts/src.signal.generated.txt` | `824b3e4704924b3f0f2f8d29e1a7dd2bd83f804f83b65ffce0ec5afa3ea70cb0` | `ae855228de8dc297d1653b8a6c0d38850c6e0d5ef1d08c73abfe29b329f96695` | 1094 |
| `v2/artifacts/exec.order.generated.txt` | `40acff560dcd922a2de1b6023933663bad7c1872367e9be7d23b5b720878b1b6` | `c35a95baf0b7f92127a5cccb33c219e57eabfc4c6e81746cc14a69fbf51a556f` | 878 |
| `v2/artifacts/factor.perf.generated.txt` | `ba71eb2615a349791c0edb028defe746ee19122b90b8b106e7df0c4740a793dc` | `e206ba591aa0457cd6f13d4615dee6d9a91dba7712349e4d8488a24bd123318c` | 881 |

`config_digest`：`5264365676952685739ef6142e496c2fbd8cb2fa4bbe6cefbb8898ca1cc141f7`

一致性核验（真实输出）：

```
sha256(head bytes) = 8d5aad17ba6ce99bb6330ce9f754c3e245f2dc2558b3dfc1407d634bfb804d03
embedded           = 8d5aad17ba6ce99bb6330ce9f754c3e245f2dc2558b3dfc1407d634bfb804d03
```

### 4.3 `v2/config/bodies/delay_feedback/body.yaml` 全文

```yaml
# 统一体系统 · 延迟统一体（ST2 2.3 delay_feedback）
# 覆盖：S5 反馈环「双向订阅必须有延迟统一体打断」（R9 / U11）、
#       S2 定时驱动出队「TimerEvent 驱动产出，不到时无事件」、S13 唯一定时器
# 场景：SC4 反馈环「信号→执行→绩效→延迟→信号」，无死锁
#
# ---- 形态号推导（v21.0 §4 / v20.0 §6.2；位权由 F01/F02/F04/F08/F16 反解）----
#   state     有 → 16   （延迟队列必须住在 state 里，快照才带得走）
#   subscribe 有 →  8   （factor.perf 入队 + engine.to_bus 的 TimerEvent 出队）
#   produce   有 →  4   （feedback.signal 回吐给信号源）
#   timer     有 →  2   （flush_delay：出队的唯一节拍；dequeue 由引擎唯一定时器驱动）
#   children  无 →  0
#   ------------------------------------------------------------
#   16 + 8 + 4 + 2 = 30 → F30「有状态定时算子」
#   （不是 F00/F16：本统一体有端口、有定时，具备对外能力，R13 合法）
id: delay_feedback
role: 延迟
version: 1.0.0
category: delay
fn: sdk.delay.feedback
effects: [StateUpdate, EventProduce]
params:
  # 延迟拍数：入队后第 delay 个定时边界才出队（显式延迟，S5 的打断量）
  delay: 2
  # 延迟队列上界：满则不再入队并记 overflow；流层背压 block 反压上游（S9），不丢弃、不死等
  capacity: 8

state:
  # 延迟队列住在 state 里（不是藏在 fn 的闭包里）：字节级快照自带在途延迟，重放不丢
  schema: delay.feedback
  version: 1.0.0
  fields: [tick, delay_queue, enqueued, dequeued, skipped, max_depth, overflow]

subscribe:
  # 入队侧：绩效到达只排队，就地不回吐（这就是「反馈环打断」）
  - stream: factor.perf
    filter: {kind: PerformanceEvent}
    backpressure: block
  # 出队侧：引擎唯一定时器把 TimerEvent 发到总线，订阅者在 fn 内判断是不是自己
  #（别人的 TimerEvent 只登记 skipped —— 激活 ≠ 计算）
  - stream: engine.to_bus
    filter: {kind: TimerEvent}
    backpressure: block

produce:
  # 回吐给信号源，形成闭环「…→延迟→信号」
  - stream: feedback.signal
    payload: snapshot

# 唯一节律来源（S13 / E7 / E8 / U6）：
#   interval>0、end_time=inf 合法（R4）；续订与 TimerEvent 发布**全部由引擎唯一定时器负责**，
#   本统一体的 fn 只消费 TimerEvent，从不返回 next_trigger、不参与续订。
timer:
  - kind: flush_delay
    interval: 1
    end_time: inf

children: []

pos: { x: 560, y: 380, slot: 2 }

ui:
  title: title
  role: role
  fn: fn
  state: { field: state }
  in_port: { field: subscribe }
  out_port: { field: produce }
  timer: { field: timer }
```

### 4.4 算子实现位置

`v2/resources/operators.py`（按现有 `v2/resources/` 的方式注册，不新增文件、不改接口）：

- `make_delay(delay=2, capacity=8)` — 延迟统一体算子，紧邻既有 `make_signal_source` / `make_exec` / `make_perf`
- `factory()` 新增分支 `sdk.delay.feedback`（插在既有 `sdk.pool.*` 分支之后，未触碰其他 agent 的改动）
- `RESOURCE_SCHEMAS["sdk.delay.feedback"]` — `provides.inputs/outputs` + `params` 默认值
- 常量：`FEEDBACK_STREAM`, `PHASE_DELAY`

`make_delay` 语义（S2/S5/S13 的直接体现）：

| 输入 | 行为 | 产出 |
|---|---|---|
| `PerformanceEvent` | 追加 `{perf_id, perf, perf_ratio, due: tick+lag, loop}` 到 `state.delay_queue`；满则 `overflow++` | `[]`（就地不回吐） |
| 别人的 `TimerEvent` | `skipped++` | `[]` |
| 自己的 `TimerEvent` | `tick++`，放行所有 `due <= tick` 的条目 | `FeedbackEvent`（每放行一条一条） |
| 自己的 `TimerEvent` 但队列空/未到时 | `tick++` | `[]`（定时器空转，零事件） |

**任何分支都不返回 `next_trigger`，都不触碰 `engine.timer`。**

---

## 5. SC4 实测：信号→执行→绩效→延迟→信号，无死锁

`spawn()` 装配真实配置 → 下发 `ConfigChange` → 每刻度推进 4 轮 `engine.step()`，共 20 刻度。原始输出：

```
clock  delivered  sig  ord  perf  enq  deq  closed  depth  last_signal
    1         10    0    0     0    0    0       0      0  None
    2         10    0    0     0    0    0       0      0  None
    3         13    1    1     1    1    0       0      1  0.973848
    4         14    2    2     2    2    0       0      2  0.42738
    5         16    3    3     3    3    1       1      2  -0.44252
    6         17    4    4     4    4    2       2      2  -1.0
    7         16    5    5     5    5    3       3      2  -0.822764
    8         17    6    6     6    6    4       4      2  0.066814
    9         16    7    7     7    7    5       5      2  0.743668
   10         17    8    8     8    8    6       6      2  0.91989
   11         16    9    9     9    9    7       7      2  0.462118
   12         17   10   10    10   10    8       8      2  -0.407536
   13         16   11   11    11   11    9       9      2  -0.930936
   14         17   12   12    12   12   10      10      2  -0.711984
   15         16   13   13    13   13   11      11      2  -0.016377
   16         17   14   14    14   14   12      12      2  0.753784
   17         16   15   15    15   15   13      13      2  0.915658
   18         17   16   16    16   16   14      14      2  0.346741
   19         16   17   17    17   17   15      15      2  -0.422422
   20         18   18   18    18   18   16      16      2  -0.934065

counters: {"calc.ma20": {"in": 20, "out": 1}, "delay_feedback": {"in": 108, "out": 16}, "exec.order": {"in": 18, "out": 18}, "factor.perf": {"in": 18, "out": 18}, "meta.self": {"in": 1, "out": 2}, "signal_pool": {"in": 110, "out": 128}, "sink.factor": {"in": 1, "out": 0}, "src.bars": {"in": 90, "out": 20}, "src.signal": {"in": 106, "out": 18}, "term.display": {"in": 2, "out": 0}}
loop_count: 80 bus.delivered: 312
timer fired by body: {'delay_feedback': 20, 'meta.self': 10, 'signal_pool': 20, 'src.bars': 20, 'src.signal': 20}
timer renewals: 90 fired: 90 heap size: 6
residue: {}
max_depth: 2 overflow: None
delivery edges:
   ('calc.ma20', 'factor.ma20', 'FactorEvent')
   ('delay_feedback', 'feedback.signal', 'FeedbackEvent')
   ('exec.order', 'exec.order', 'OrderEvent')
   ('factor.perf', 'factor.perf', 'PerformanceEvent')
   ('meta.self', 'meta.bodies.generated', 'BodiesGenerated')
   ('meta.self', 'meta.render.frames', 'RenderFrame')
   ('signal_pool', 'pool.signals', 'PoolEvent')
   ('signal_pool', 'pool.signals.drain', 'PoolEvent')
   ('src.bars', 'market.bars', 'BarEvent')
   ('src.signal', 'factor.signal', 'SignalEvent')
```

### 5.1 逐条读数

| 观测 | 读数 | 结论 |
|---|---|---|
| **S2 不到时无事件** | clock 1–2 全 0；clock 3 首个信号；`enq` 到 clock 4 仍为 2 而 `deq=0`；`deq` 首次变 1 在 **clock 5** | 延迟量恰为 2 拍，之前一拍不出（S2） |
| **S2 定时驱动** | `delay_feedback` 定时器 20 刻度 **fired 20 次**，与 `src.signal` 一致 | 每拍一次，由引擎唯一定时器驱动 |
| **S13 先续订再发布** | `renewals: 90 fired: 90`，`heap size` 恒为 6 | 每次触发都先续订，堆不缩水 |
| **S5 四段闭环** | `sig/ord/perf/enq` 每刻度同步 +1；`deq` 落后 2 拍；`closed` 恒等于 `deq` | 信号→执行→绩效→延迟→信号 全部真实发生且闭回 |
| **SC4 无死锁** | 每刻度 `delivered` 稳定在 10–18（**不随刻度增长**）；`residue: {}` | 无指数回流、无残留堆积 |
| **SC4 不发散** | `last_signal` 始终在 `[-1.0, 1.0]`；`max_depth: 2` 恒定；`overflow: None` | 负反馈收敛，队列不涨 |
| **投递边完整** | `src.signal→factor.signal→SignalEvent`、`exec.order→exec.order→OrderEvent`、`factor.perf→factor.perf→PerformanceEvent`、`delay_feedback→feedback.signal→FeedbackEvent` 四条边全部出现 | 由引擎自己的 `deliveries` 登记，不是测试伪造 |

**关键对比（打断的证据）**：`bus.delivered` 在 20 个刻度里稳定在 10–18/刻度，全程 `loop_count: 80 → delivered 312 ≈ 3.9/轮`。
如果环没有延迟边，绩效会立刻回灌信号源，同一批次内反复触发，`delivered` 会指数增长。

---

## 6. 验收命令与真实输出

全部在 `F:\Downloads\allsystem\unifiedsystem` 下执行，前缀 `$env:PYTHONPATH="."`。

### 6.1 `python v2/cli.py apply` → 退出码 0

```json
{
  "ok": true,
  "config_digest": "5264365676952685739ef6142e496c2fbd8cb2fa4bbe6cefbb8898ca1cc141f7",
  "artifacts": {
    "delay_feedback": { "id": "delay_feedback", "path": "...\\v2\\artifacts\\delay_feedback.generated.txt", "hash": "8d5aad17ba6ce99bb6330ce9f754c3e245f2dc2558b3dfc1407d634bfb804d03", "size": 1099 }
  },
  "forms": {
    "calc.ma20": "F28",
    "delay_feedback": "F30",
    "exec.order": "F28",
    "factor.perf": "F28",
    "meta.self": "F30",
    "signal_pool": "F31",
    "pool.command.feed": "F28",
    "pool.drain": "F24",
    "sink.factor": "F24",
    "src.bars": "F30",
    "src.signal": "F30",
    "term.display": "F24"
  }
}
APPLY_EXIT=0
```

### 6.2 `python v2/cli.py check` → 退出码 0

```json
{
  "ok": true,
  "rules": [],
  "forms": {
    "calc.ma20": "F28",
    "delay_feedback": "F30",
    "exec.order": "F28",
    "factor.perf": "F28",
    "meta.self": "F30",
    "signal_pool": "F31",
    "pool.command.feed": "F28",
    "pool.drain": "F24",
    "sink.factor": "F24",
    "src.bars": "F30",
    "src.signal": "F30",
    "term.display": "F24"
  },
  "problems": []
}
CHECK_EXIT=0
```

> 本轮 `check` 首次运行即 `ok: true`，**无 R14 报错**。lead 提到的
> `R14@delay_feedback: 订阅的流 factor.perf 未声明或缺上游产出者` 已不复现。
> 直接探针核实（`spawn` 前置门禁路径，非缓存）：
> ```
> perf producer bodies: ['factor.perf']
> perf consumers: ['delay_feedback']
> declared has factor.perf: True
> SPAWN OK, bodies: ['calc.ma20', 'delay_feedback', 'exec.order', 'factor.perf', 'meta.self',
>                    'signal_pool', 'sink.factor', 'src.bars', 'src.signal', 'term.display']
> ```
> `factor.perf` 的流契约在 `v2/config/streams/factor.perf.yaml` 声明，唯一产出者是统一体
> `factor.perf` 自己（`produce: [{stream: factor.perf, payload: snapshot}]`），消费者是 `delay_feedback` —— 与设计环一致。

### 6.3 `python v2/cli.py verify` → 退出码 0

```json
{"ok": true, "mismatches": []}
VERIFY_EXIT=0
```

### 6.4 `python -m pytest v2/tests -q` → 退出码 0

```
........................................................................ [ 21%]
........................................................................ [ 42%]
........................................................................ [ 63%]
........................................................................ [ 84%]
...................................................                      [100%]
408 passed in 107.16s (0:01:47)
```

> 本任务开始时基线为 339 passed；本任务补完运行时类语义/场景后重跑为 408 passed，其余增量来自并行 agent 的测试，与本任务无关。本任务唯一改动的测试文件是 `test_stage2_delay_feedback.py`（25 → 34 条）。

其中本任务新增 `v2/tests/test_stage2_delay_feedback.py` —— **34 passed**：

```
$env:PYTHONPATH="."; python -m pytest v2/tests/test_stage2_delay_feedback.py -q
..................................                                      [100%]
34 passed in 18.48s (0:00:18)
```

> 上方全量 `339 passed` 是本任务开始时的基线；本任务补完运行时类语义/场景后重跑，`v2/tests` 全量 **408 passed**（其余增量来自并行 agent 的测试，与本任务无关；本任务唯一改动的是 `test_stage2_delay_feedback.py`）。

34 条用例清单（**无 skip / xfail / 空断言**，每条都断言具体数值或结构）：

| # | 用例 | 断言对象 | 对应条目 |
|---|---|---|---|
| 1 | `test_body_file_exists_and_is_loaded` | 配置文件存在且被 `load_config` 载入 | U1 |
| 2 | `test_delay_body_declares_exactly_the_8_protocol_fields` | 协议字段集 == 8 字段；`id/fn/ui` 非空 | U1/U2 |
| 3 | `test_form_number_is_f30_by_derivation` | `form_number == 16+8+4+2 == 30`，`form_label == "有状态定时算子"` | 形态号 |
| 4 | `test_whole_config_passes_formation_including_r9` | 整份配置 `ok` 且 `"R9" not in rules` | U11/R9 |
| 5 | `test_r9_fires_when_the_delay_edge_is_short_circuited` | 反例：短路延迟边后 `"R9" in rules` | U11/R9 鉴别力 |
| 6 | `test_timer_is_legal_and_renews_forever` | `interval > 0` 且 `end_time == "inf"` | U6/R4 |
| 7 | `test_delay_fn_never_returns_next_trigger_and_never_touches_timer_heap` | `make_delay` 可执行代码不含 `next_trigger`/`timer.register`/`timer.step`/`_heap`/`renewals`；返回 2 元组 | S13/E8 |
| 8 | `test_delay_fn_effects_only_state_and_events` | `effects ⊆ {StateUpdate, EventProduce}` | U4/R2 |
| 9 | `test_s2_no_event_before_due` | 首条绩效后 `dequeued==0`、队列长 1、`due == tick+2` | **S2** |
| 10 | `test_s2_dequeue_happens_exactly_on_due_tick` | 每刻度 `dequeued` 序列 `[0,0,0,0,1]` | **S2** |
| 11 | `test_s2_empty_queue_timer_idles_with_zero_output` | `tick >= 6` 且 `out == dequeued`（空转不产事件） | **S2** |
| 12 | `test_s2_timer_fires_every_tick_for_delay_body` | `timer.sequence` 里 delay 的触发时刻 `[1,2,3,4]` | S2/S13 |
| 13 | `test_unit_level_due_boundary` | due-1 拍不吐、due 拍吐且只吐一次；`lag`/`queued_at`/`released_tick` 精确值 | S2 |
| 14 | `test_unit_level_ignores_foreign_timer_events` | 外来 TimerEvent → `skipped==1`、`tick==0`、队列不变 | 激活≠计算 |
| 15 | `test_s5_loop_has_all_four_stages_and_closes` | 四段计数均 >0；`perf_id == enqueued == orders`；`closed == dequeued` | **S5/SC4** |
| 16 | `test_s5_closed_loop_signal_is_driven_by_feedback` | 四条投递边 `⊆ engine.deliveries` | **S5/SC4** |
| 17 | `test_s5_closed_signal_carries_feedback_ids` | 闭环绩效号落在合法区间 | S5 |
| 18 | `test_s5_no_deadlock_bounded_delivery` | `loop_count == 160`；`delivered < 160*20`（线性不指数） | **SC4 无死锁** |
| 19 | `test_s5_no_residue_after_each_step` | 每轮 `step()` 后总线缓冲全空 | **SC4 无死锁** |
| 20 | `test_s5_loop_converges_not_diverges` | `|last_base| <= 1`、`|last_signal| <= 1`、`closed >= 10` | **SC4 不发散** |
| 21 | `test_sc4_replay_byte_identical` | 两次独立运行四个体的 state 字节一致 | SC4 可复跑 |
| 22 | `test_sc4_snapshot_carries_inflight_delay` | 快照/恢复后 state 字节一致，在途延迟 2 条 | T7/E9 |
| 23 | `test_delay_registered_in_engine_with_its_timer_running` | 引擎登记表有该体；堆里有 `flush_delay` | U6 |
| 24 | `test_timer_renew_before_publish_keeps_delay_beat_alive` | 一次 `tick()` 后 `renewals` 增量 == `fired`；堆大小不变 | **S13/E7** |
| 25 | `test_delay_queue_capacity_is_bounded` | 容量 2 时装 5 条 → 队里 2 条、`overflow==3`、`perf_id` 保持 `[0,1]` | S9/容量上界 |
| 26 | `test_s1_envelope_has_exactly_eight_fields_and_matches_event_contract` | `TimerEvent` 信封恰好 8 字段；`category` 在 5 类内；`id=category:seq` | **S1** |
| 27 | `test_s1_subscription_filters_declared_and_enforced_in_the_operator` | 声明 `filter` 真实；引擎对错 kind 照投递（`in+1`），算子按 kind 过滤不入队 | **S1** |
| 28 | `test_s3_delay_queue_is_bounded_fifo_window_in_state` | `delay_queue` 是有界 FIFO 窗口、按 `perf_id` 单调；`state` 视图可达 | **S3** |
| 29 | `test_s3_state_schema_declared_and_carried_by_assemble` | `state` schema 声明存在，`assemble` 后 `version` 与 schema 一致 | **S3** |
| 30 | `test_s4_activation_without_computation_on_foreign_timer` | 外来 TimerEvent → `skipped+1`、`tick` 不变、队列不变（激活≠计算） | **S4** |
| 31 | `test_sc1_five_minute_timer_source_activates_compute_only_when_producing` | 前 4 拍源零产出、计算算子 `in==0`；第 5 拍产出即激活；第 10 拍非零信号产出订单 | **SC1** |
| 32 | `test_sc2_ma20_window_matches_hand_computation` | MA20 与手算逐拍一致；未满窗口不产出；窗口滑动只留最后 20 | **SC2** |
| 33 | `test_sc5_snapshot_at_arbitrary_tick_replays_byte_identical` | 时点 6 快照→回灌逐字节一致；重放至 16 与不中断跑逐字节一致 | **SC5** |
| 34 | `test_sc6_timer_event_time_equals_wall_clock_and_replay_matches` | 每拍 TimerEvent `ts == 该拍 wall clock`；wall clock 100 的序列 == 0 的序列 + 100 | **SC6** |

### 6.5 `python v2/tools/loc.py` → 退出码 0

```
  OK  engine       332 行  常数(无死数)      引擎：行数为常数（不设死数，只要求不随业务增长）
  OK  meta         597 行  ≤660         元统一体 ≤660 行
  OK  seed         157 行  ≤800         种子核心 ≤800 行
  OK  formation    210 行  ≤300         阵法校验器 ≤300 行
  OK  body_form    104 行  ≤200         色身派生器 ≤200 行
  OK  stub          27 行  ≤100         最小元测试桩 ≤100 行
```

**引擎 332 行 == 常数，未改。**

### 6.6 元统一体门禁（ST2 硬门禁：元统一体 diff = 0）

本次任务**没有修改 `v2/meta/` 下任何文件**。但工作区在该目录下存在**其他并发 agent 的未提交改动**，因此：

```
$ git status --porcelain -- v2/meta/
M  v2/meta/canvas.py
M  v2/meta/meta_body.py
$ git diff --stat HEAD -- v2/meta/
 v2/meta/canvas.py    |  94 ++++++++++++++++++++++++++---
 v2/meta/meta_body.py | 166 +++++++++++++++++++++++++++++++++++++++++++++++++--
 2 files changed, 248 insertions(+), 12 deletions(-)
```

**这不是本任务的 diff。** 归属依据：

1. 本任务全部写入动作只落在 `v2/config/`、`v2/resources/operators.py`、`v2/tests/`、`v2/evidence/stage2/` 四处；
2. 这两处改动在本次会话**最初一次 `git status` 时就已存在**（基线快照，早于任何一次本任务写入）；
3. 本任务从头到尾**没有对 `v2/meta/` 执行过任何写操作**（无 write/edit 调用，无脚本写文件）。

因此本任务对 `v2/meta/` 的贡献是 **0 行**，门禁在"本任务归因"意义上成立；
但若门禁的口径是"仓库工作区 `v2/meta/` 必须干净"，则需要先由 lead 安排合并/暂存其他 agent 的改动 —— 这一项**超出本 subagent 的权限范围**（不能提交、不能回退他人工作）。

---

## 7. 变更清单（本任务真实落盘的文件）

```
新增  v2/config/bodies/delay_feedback/body.yaml
新增  v2/config/bodies/src.signal/body.yaml
新增  v2/config/bodies/exec.order/body.yaml
新增  v2/config/bodies/factor.perf/body.yaml
新增  v2/config/streams/factor.signal.yaml
新增  v2/config/streams/exec.order.yaml
新增  v2/config/streams/factor.perf.yaml
新增  v2/config/streams/feedback.signal.yaml
新增  v2/config/events/signal_event.yaml
新增  v2/config/events/order_event.yaml
新增  v2/config/events/performance_event.yaml
新增  v2/config/events/feedback_event.yaml
新增  v2/tests/test_stage2_delay_feedback.py
新增  v2/evidence/stage2/REPORT-delay_feedback.md（本文件）
修改  v2/resources/operators.py   （make_delay/make_signal_source/make_exec/make_perf + 4 个 factory 分支 + 4 个 RESOURCE_SCHEMAS）
自动  v2/artifacts/{delay_feedback,src.signal,exec.order,factor.perf}.generated.txt（由 apply 生成，未手改）
```

**未触碰**：`v2/engine/`（332 行常数）、`v2/meta/`、`v2/core/protocol.py`、`v2/tools/verify_staged.py`、`v2/locks/`、任何 `*.generated.txt` 的手写内容。

---

## 8. 过程中真实遇到并修正的问题（可复核）

| 问题 | 真实报错 | 处理 |
|---|---|---|
| lead 报告的 R14 | `R14@delay_feedback: 订阅的流 factor.perf 未声明或缺上游产出者` | 按 lead 指示第 1 步先跑 `check`，**已不复现**（§6.2）：`factor.perf` 流契约与 `factor.perf` 统一体产出者均已在位；探针直连 `spawn` 门禁核实 |
| 测试里 `body` 传 dict | `AttributeError: 'dict' object has no attribute 'id'` | 算子按属性访问 `body.id`/`body.state`（与引擎内 `BusinessInstance` 一致），测试改用 `BusinessInstance(assemble(...))` |
| R9 反例构造不成立 | `assert "R9" in ['R6','R8','R14']` | 原构造没形成真正的双向订阅；改为 `src.signal ⇄ probe.direct` 互投两条新流，R9 正确报出 |
| 源码扫描误伤 docstring | `延迟统一体源码出现 next_trigger` | 扫描前剥掉 docstring（文档里解释"不返回 next_trigger"是合规的），只扫可执行代码 |
| 定时器在 `now` 当拍不触发 | `(0, 6)` —— `tick()` 返回 0 次 | 首次注册是 `now + interval`，测试改为先推进时钟一拍 |
| **环发散**（真实设计缺陷） | `last_signal: -555.858511`，`assert 555.85 <= 161.000001` | 原实现把绩效**绝对值**相加，而绩效与仓位成正比 → 双负号抵消成正反馈。改为用**归一化比例** `perf_ratio` 作阻尼并夹在 `[-1,1]`，实测收敛到 `[-1.0, 0.92]`（§5） |

---

## 9. 已知边界 / 待办

1. **元统一体门禁口径**：见 §6.6。本任务贡献 0 行，但工作区 `v2/meta/` 因并发 agent 有他人未提交改动，需 lead 处理。
2. **并发写入**：`v2/resources/operators.py` 已被另一 agent 的 `signal_pool` 改动占据；本任务在其之后追加，未回退其任何改动。后续若继续并行，请再比对一次 `git status` 归属。
3. **延迟量固定为 2 拍**（`params.delay: 2`）。若要可变延迟，改 `body.yaml` 的 `params` 即可，算子已参数化。

---

## 10. ST2 退出条件逐项盘点（15 语义 + 10 场景）

> 依据 `docs/deepseek_txt_20261211_dccfef.txt` L165–192。
> 口径：**本负责体 `delay_feedback`（F30 延迟统一体）** 对每项是「覆盖 / 未覆盖」。
> 覆盖项一律给出**实测证据（用例 + 原始输出文件）**；未覆盖项给出归属或不适用原因。
> 原始输出统一存放 `v2/evidence/stage2/raw-*.txt`。

### 10.1 15 项语义逐项表

| # | 语义（文档原文） | 本负责体 | 实测证据 / 位置 |
|---|---|---|---|
| **S1** | 事件信封 + schema + 订阅过滤 | **覆盖** | 用例 26 `test_s1_envelope_has_exactly_eight_fields_and_matches_event_contract`（信封恰 8 字段、`category` 合法、`id=category:seq`）；用例 27 `test_s1_subscription_filters_declared_and_enforced_in_the_operator`。**诚实结论**：引擎 `deliver()` 只按订阅表路由、**不读 `filter`**；声明的 `filter` 是契约声明，真实过滤由算子内部 `event.get("kind")` 落实（`make_delay` / `make_recorder(kind_filter=...)`）。原始输出 `raw-test_stage2_delay_feedback_v.txt`（26、27 PASSED）。 |
| **S2** | 定时源：TimerEvent 驱动产出，不到时无事件 | **覆盖** | 用例 9–14（`test_s2_no_event_before_due`、`test_s2_dequeue_happens_exactly_on_due_tick`、`test_s2_empty_queue_timer_idles_with_zero_output`、`test_s2_timer_fires_every_tick_for_delay_body`、`test_unit_level_due_boundary`、`test_unit_level_ignores_foreign_timer_events`）+ 用例 31 SC1 的未产出拍零事件断言。原始输出 `raw-test_stage2_delay_feedback_v.txt`。 |
| **S3** | state 视图：订阅 delta，维护窗口/EntityStore | **覆盖（窗口部分）** | 用例 28 `test_s3_delay_queue_is_bounded_fifo_window_in_state`（`state.delay_queue` 是有界 FIFO 窗口、`perf_id` 单调、视图可达）；用例 29 `test_s3_state_schema_declared_and_carried_by_assemble`（`state` schema 声明存在、`assemble` 携带一致）。「订阅 delta / EntityStore」是池/物化体职责，不属本负责体。原始输出 `raw-test_stage2_delay_feedback_v.txt`（28、29 PASSED）。 |
| **S4** | 激活与计算分离 | **覆盖** | 用例 14 `test_unit_level_ignores_foreign_timer_events`（外来 TimerEvent → `skipped==1`、`tick==0`）；用例 30 `test_s4_activation_without_computation_on_foreign_timer`（引擎照投递、`in+1`，但队列/`tick` 不变）。原始输出 `raw-test_stage2_delay_feedback_v.txt`（30 PASSED）。 |
| **S5** | 反馈环：显式延迟统一体打断 | **覆盖** | 用例 15–20（`test_s5_*` 六条：四段闭合、闭环由反馈驱动、闭环号、无死锁有界投递、零残留、收敛不发散）。原始输出 `raw-test_stage2_delay_feedback_v.txt`。 |
| **S6** | 内聚子体：复合统一体内部直接访问 | **未覆盖** | 本负责体是单表算子体，非复合统一体；该语义归属 `signal_pool`（`signal_pool` 负责体）。本任务不越界代证。 |
| **S7** | 池角色：生命周期 + PoolCommand/PoolEvent + 定时 | **未覆盖** | 归属 `signal_pool`（池角色复合统一体）。 |
| **S8** | 快照 + 事件重放 = 字节一致 | **覆盖** | 用例 33 `test_sc5_snapshot_at_arbitrary_tick_replays_byte_identical`（时点 6 快照→回灌逐字节一致；重放至 16 与不中断跑逐字节一致）；用例 22 `test_sc4_snapshot_carries_inflight_delay`（在途延迟随 `state` 走、恢复后字节一致）。原始输出 `raw-test_stage2_delay_feedback_v.txt`（33、22 PASSED）。 |
| **S9** | 背压：下游拥塞反压上游 | **覆盖（本体有界背压）** | 用例 25 `test_delay_queue_capacity_is_bounded`：容量 2 时装 5 条 → 队里仅 2 条、`overflow==3`、`perf_id` 保持 `[0,1]`，即上游绩效到达受下游出队速率约束。全链路背压（跨体流）归属 `signal_pool`/`materializer`。原始输出 `raw-test_stage2_delay_feedback_v.txt`（25 PASSED）。 |
| **S10** | 折叠/展开/提升/降合：内聚↔解耦语义等价 | **未覆盖** | 归属 `signal_pool`（折叠/展开语义）。 |
| **S11** | 跨统一体只能事件流：删除检验 | **覆盖（本体侧）** | 用例 16 `test_s5_closed_loop_signal_is_driven_by_feedback`：环上四段交互全部经 `engine.deliveries` 事件边，本体无跨体直接访问。跨体「删除后仍编译」的检验属 SC8，见下。 |
| **S12** | 纯组织容器编译期消除，行为等价 | **未覆盖** | 本负责体无纯组织容器结构；该语义归属 `materializer`/组织层。 |
| **S13** | 唯一定时器：先续订再发布，不返回 next_trigger | **覆盖** | 用例 7 `test_delay_fn_never_returns_next_trigger_and_never_touches_timer_heap`（可执行代码不含 `next_trigger`/`timer.register`/`timer.step`/`_heap`/`renewals`）；用例 23、24（引擎登记 `flush_delay`、`renewals` 增量 == `fired`、堆大小不变）；用例 12。原始输出 `raw-test_stage2_delay_feedback_v.txt`。 |
| **S14** | 模块开关零成本：关闭即不生成 | **未覆盖** | 归属模块开关相关体（`materializer`/视图开关），本负责体无开关结构。 |
| **S15** | UI/无UI 同源：同一执行计划两种产物 | **未覆盖** | 归属 `dashboard_view`（视图统一体）与 `materializer`（无 UI 可跑）。 |

**语义小结**：覆盖 **9/15**（S1、S2、S3、S4、S5、S8、S9、S11、S13）；未覆盖 **6/15**（S6、S7、S10、S12、S14、S15，均为其他负责体职责或结构不适用）。本任务把 lead 点名的缺口 **S1、S3、S4** 全部补齐为实测覆盖。

### 10.2 10 个场景逐项表

| # | 场景（文档原文） | 本负责体 | 实测证据 / 位置 |
|---|---|---|---|
| **SC1** | 定时源 5 分钟产出，计算算子只在产出时激活 | **覆盖** | 用例 31 `test_sc1_five_minute_timer_source_activates_compute_only_when_producing`：定时源 `interval=5`，前 4 拍源 `emitted==0`、计算算子 `in==0`；第 5 拍源产出即 `exec.order.in==1`；第 10 拍非零信号 → `orders==1` 且 `out==1`。原始输出 `raw-test_stage2_delay_feedback_v.txt`（31 PASSED）。 |
| **SC2** | 因子窗口正确性（MA20 与手算一致） | **覆盖** | 用例 32 `test_sc2_ma20_window_matches_hand_computation`：`sdk.factor.ma20` → `make_ma20()` 逐拍输出与 `round(mean(last 20),6)` 手算完全一致；未满窗口不产出；窗口只留最后 20。原始输出 `raw-test_stage2_delay_feedback_v.txt`（32 PASSED）。 |
| **SC3** | 池生命周期：候选→入池→停留→到期→离开 | **未覆盖** | 归属 `signal_pool`（池角色复合统一体）。 |
| **SC4** | 反馈环：信号→执行→绩效→延迟→信号，无死锁 | **覆盖** | 用例 15–20 + 用例 21 `test_sc4_replay_byte_identical`（两次独立运行字节一致）、用例 22（快照带在途延迟）。原始输出 `raw-test_stage2_delay_feedback_v.txt`。 |
| **SC5** | 快照 + 重放：任意时点快照，重放字节一致 | **覆盖** | 用例 33（时点 6 快照→回灌逐字节一致；重放至 16 与不中断跑逐字节一致）；用例 22（在途延迟随快照）。**注意**：定时器堆不入快照（T7），快照须在到达时点后立即做，再从该时点重放。原始输出 `raw-test_stage2_delay_feedback_v.txt`（33 PASSED）。 |
| **SC6** | 定时序列：回测事件时间 vs 实盘 wall clock 一致 | **覆盖** | 用例 34 `test_sc6_timer_event_time_equals_wall_clock_and_replay_matches`：每拍 `TimerEvent.ts` 恰等于该拍 wall clock；从 wall clock 0 与从 100 的触发序列结构一致且整体平移 `+100.0`。原始输出 `raw-test_stage2_delay_feedback_v.txt`（34 PASSED）。 |
| **SC7** | 折叠/展开：池复合统一体两种粒度行为等价 | **未覆盖** | 归属 `signal_pool`。 |
| **SC8** | 删除检验：删视图/删延迟/删池，其余仍编译运行 | **未覆盖（联合任务）** | 删除检验是跨体联合任务，需在完整 6 体图上做。本负责体已提供 R9 鉴别力证据：用例 5 `test_r9_fires_when_the_delay_edge_is_short_circuited`（把延迟边短路为直连，R9 立刻报出），证明延迟边是环的必要打断点。全量删除检验需 lead 汇总各负责体。 |
| **SC9** | 模块开关：关 observe/view，产物无该模块代码 | **未覆盖** | 归属模块开关相关体。 |
| **SC10** | UI/无UI 同源：同一执行计划；快照互通 | **未覆盖** | 归属 `dashboard_view` 与 `materializer`。 |

**场景小结**：覆盖 **5/10**（SC1、SC2、SC4、SC5、SC6）；未覆盖 **5/10**（SC3、SC7、SC8、SC9、SC10，均为其他负责体或跨体联合任务）。本任务把 lead 点名的缺口 **SC1、SC2、SC5、SC6** 全部补齐为实测覆盖。

### 10.3 验收命令原始输出索引

| 命令 | 结果 | 原始输出文件 |
|---|---|---|
| `python -m pytest v2/tests/test_stage2_delay_feedback.py -v` | **34 passed** | `v2/evidence/stage2/raw-test_stage2_delay_feedback_v.txt` |
| `python -m pytest v2/tests -q` | **408 passed** | `v2/evidence/stage2/raw-pytest_v2_tests_q.txt` |
| `python v2/cli.py check` | `{"ok": true, ...}` 规则空、`delay_feedback: F30` | `v2/evidence/stage2/raw-cli_check.txt` |
| `python v2/cli.py verify` | `{"ok": true, "mismatches": []}` | `v2/evidence/stage2/raw-cli_verify.txt` |
| `python v2/cli.py apply` | `ok: true`，14 份产物哈希稳定 | `v2/evidence/stage2/raw-cli_apply.txt` |
| 产物字节稳定性 | 14 份 `*.generated.txt` apply 前后 SHA256 逐字节相同 | `v2/evidence/stage2/raw-generated_before.txt` / `raw-generated_after.txt` |
| `python v2/tools/loc.py` | `engine 332 行 常数`，退出码 0 | `v2/evidence/stage2/raw-loc_engine.txt` |
