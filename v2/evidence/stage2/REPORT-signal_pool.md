# STAGE2 · signal_pool（池角色复合统一体）报告

任务：统一体系统 阶段 2「协议全空间」，实现池角色复合统一体 `signal_pool`。

- 任务书位置：`docs/deepseek_txt_20261211_dccfef.txt` L160
  「3. signal_pool：池角色复合（覆盖：内聚子体、生命周期、PoolCommand/PoolEvent、折叠展开）」
- 语义条目：L171 `S6 内聚子体：复合统一体内部直接访问`、L172 `S7 池角色：生命周期+PoolCommand+PoolEvent+定时`、L175 `S10 折叠/展开/提升/降合：内聚↔解耦语义等价`、L178 `S13 唯一定时器：先续订再发布，不返回 next_trigger`
- 场景条目：L185 `SC3 池生命周期：候选→入池→停留→到期→离开`
- 约束总表（`v2/docs/2-约束总表.md`，共 108 条）对应条目，逐行核对原文后引用：

| 条目 | 行号 | 原文（摘要） | 与 signal_pool 的关系 |
| --- | --- | --- | --- |
| `S2` | L16 | 统一体是唯一节点类型；算子/池/视图…只是角色描述，不是节点类型 | 池不引入新节点类型，就是一个 F31 统一体 |
| `E1` | L43 | 引擎只做 5 件事 | 池的全部语义在 `operators.py`，引擎零改动 |
| `E6` | L48 | 唯一定时器：全局只有一个定时器堆 | 池只有 `expire_scan` 一个定时器 |
| `E7` | L49 | 触发顺序先续订、再发布 TimerEvent | 续订由引擎负责，池不参与 |
| `E8` | L50 | 定时器不调用统一体 fn、不返回 next_trigger | `test_s7_pool_fn_never_returns_next_trigger` |
| `E9` | L51 | 定时器堆不快照 | 池延迟队列在 state 里，进快照；定时器堆不进 |
| `U4` | L61 | R2 fn 签名匹配；不调用其他统一体 | 子体只能由父 fn 直接读写，不经调用图 |
| `U11` | L68 | R9 双向订阅必须有延迟统一体打断 | 命令经延迟子体排队，回环被显式延迟打断 |
| `K2` | L80 | R15 全局 id 唯一，含不同父体的子体之间 | `pool.command.feed` / `pool.drain` 全局唯一 |
| `K4` | L82 | 反馈环必须经显式延迟统一体打断 | 命令在下一拍生效，不在同一拍回吐 |
| `T6` | L149 | 删除检验：删任一统一体其余仍编译运行 | 池的产出流都有消费方，删上游走默认分支 |
| `C4` | L183 | 协议条数与层容量（R10 深度≤4 / R11 容量 K:2 L:8 M:18 N:32） | 池深度 2、2 个子体，均在上限内 |

> 注：`C4` 在总表里出现两行 —— L169 是「5 秒判断单卡状态」（可视性条目），L183 才是「协议条数与层容量」。
> 此处引用的是 **L183**。

> 注：任务书里的 `S6/S7/S10/S13` 是**任务书自己的语义编号**，与约束总表的 `S*` 行不是同一套编号
> （约束总表的 `S6` 是「统一体捕获声明：不得手写具体统一体定义」）。本报告两套编号分别标注来源，
> 不混用。约束总表中共没有「内聚子体」「池」字样的条目，池角色在总表里由 `S2`（角色描述）约束。

---

## 1. 交付物清单

| 文件 | 状态 | 说明 |
| --- | --- | --- |
| `v2/config/bodies/signal_pool/body.yaml` | 新建 | 池角色配置，形态 F31，非空 `children` |
| `v2/config-unfolded/` | 新建 | **S10 解耦拓扑配置线**（三顶层体 F30/F30/F28），与 `v2/config/` 并列 |
| `v2/config/streams/pool.signals.commands.yaml` | 新建 | PoolCommand 通道契约 |
| `v2/config/streams/pool.signals.yaml` | 新建 | PoolEvent 通道契约 |
| `v2/config/streams/pool.signals.drain.yaml` | 新建 | 展开态观测端契约（S10 比对基准） |
| `v2/config/events/pool_command.yaml` | 新建 | `PoolCommand` / category `Command` |
| `v2/config/events/pool_event.yaml` | 新建 | `PoolEvent` / category `Event` |
| `v2/resources/operators.py` | 修改 | `make_pool()` + `make_timed_delay()` + `make_drain()` + 共享 `_DelayKernel`/`_DrainKernel` + 3 条 `factory()` 分支 + 3 条 `RESOURCE_SCHEMAS` |
| `v2/tests/test_signal_pool.py` | 新建 | **29 个测试**（S6/S7/S10/S13 + SC3，含 8 个 S10 折叠↔展开等价测试） |
| `v2/evidence/stage2/s10-proof.txt` | 新建 | S10 比对的原始输出落盘 |
| `v2/artifacts/signal_pool.generated.txt` | 生成 | `apply` 产物，**未手改** |

---

## 2. 配置全文（`v2/config/bodies/signal_pool/body.yaml`）

```yaml
# 统一体系统 · 池角色复合（ST2 2.3 signal_pool）
# 覆盖：内聚子体（S6）、生命周期（S7）、PoolCommand/PoolEvent（S7）、折叠展开（S10）
# 场景：SC3 池生命周期 候选→入池→停留→到期→离开
#
# 形态号 F31（复合全能力）：state16 + subscribe8 + produce4 + timer2 + children1 = 31
id: signal_pool
role: 池
version: 1.0.0
category: pool
fn: sdk.pool.signal
effects: [StateUpdate, EventProduce]
params:
  # SC3 的两个参数：池容量（条）与停留时长（拍）。停留满 capacity 之外的候选留在候选区。
  capacity: 4
  stay: 3

state:
  schema: pool.signals
  version: 1.0.0
  # tick 为整数拍；items 在池条目；candidates 候选区；stage_ct 五阶段计数
  fields: [tick, items, candidates, stage_ct]

subscribe:
  # 候选来源：行情到达只登记候选，入池仍在时钟上（激活 ≠ 计算）
  - stream: market.bars
    filter: null
    backpressure: block
  # 定时边界：引擎只对本统一体投递 TimerEvent；别人的 TimerEvent 只登记 skipped
  - stream: engine.to_bus
    filter: {kind: TimerEvent}
    backpressure: block
  # PoolCommand 入口：命令到达父体，父体把它交给**内聚**延迟内核排队（不立刻改池）。
  # 折叠版里命令不经过引擎二次投递 —— 父体收到即入队，下一个 expire_scan 边界放行。
  # （解开版里这一跳由顶层 pool.command.feed 承担，见 v2/config-unfolded/）
  - stream: pool.signals.commands
    filter: {kind: PoolCommand}
    backpressure: block

produce:
  # 命令入口：命令经内聚延迟子体排队，在下一个定时边界生效（反馈环显式延迟，K4）
  - stream: pool.signals.commands
    payload: command
  # 池事件：候选/入池/停留/到期/离开/抬升
  - stream: pool.signals
    payload: command
  # 展开态观测端：每次池变化后的全池快照（S10 折叠↔展开比对基准）
  - stream: pool.signals.drain
    payload: snapshot

# 唯一节律来源：本统一体只消费 TimerEvent，从不返回 next_trigger（S13 唯一定时器）
# 同一次扫描里先放行到期延迟条目、再推进生命周期（顺序见第 9.4(a) 节）
timer:
  - kind: expire_scan
    interval: 1
    end_time: inf

# 内聚子体（S6）：由本统一体的 fn 直接读写它们的 state —— 不注册进引擎、
# 引擎不给它们投递、不替它们排定时。子体 state schema 必须与父体不同（R8）；
# 深度 2，最多 8 个（R10/R11）；槽位不重叠（R16）。
# 子体的 subscribe/produce 是**端口契约声明**，不是投递点（见第 8 节）。
children:
  # 命令入口：接受 PoolCommand，排进延迟队列，在自己的定时边界上放行
  - id: pool.command.feed
    role: 命令入口
    version: 1.0.0
    category: pool
    fn: sdk.pool.timed_delay
    effects: [StateUpdate, EventProduce]
    params:
      settle: 1
    state:
      schema: pool.command.feed
      version: 1.0.0
      fields: [queued, accepted, released]
    subscribe:
      - stream: pool.signals.commands
        filter: {kind: PoolCommand}
        backpressure: block
      - stream: engine.to_bus
        filter: {kind: TimerEvent}
        backpressure: block
    produce:
      - stream: pool.signals
        payload: command
    timer: []
    children: []
    pos: { x: 0, y: 0, slot: 0 }
    ui:
      title: title
      role: role
      fn: fn
      state: { field: state }
      in_port: { field: subscribe }
      out_port: { field: produce }

  # 汇：池事件的观测端（把池事件收成快照，供展开态与内聚态比对）
  - id: pool.drain
    role: 汇
    version: 1.0.0
    category: pool
    fn: sdk.pool.drain
    effects: [StateUpdate]
    params:
      capacity: 4
    state:
      schema: pool.drain
      version: 1.0.0
      fields: [snapshots]
    subscribe:
      - stream: pool.signals
        filter: {kind: PoolEvent}
        backpressure: block
    produce: []
    timer: []
    children: []
    pos: { x: 0, y: 0, slot: 1 }
    ui:
      title: title
      role: role
      fn: fn
      state: { field: state }
      in_port: { field: subscribe }

pos: { x: 160, y: 380, slot: 3 }

ui:
  title: title
  role: role
  fn: fn
  state: { field: state }
  in_port: { field: subscribe }
  out_port: { field: produce }
  timer: { field: timer }
  children: { field: children }
```

### 2.1 形态号推导（F31）

形态号来自 `v2/core/protocol.py` 的位权，5 个可变字段 → 32 种编码，F00/F16 非法（无任何能力）：

| 字段 | 位权 | 本配置 | 贡献 |
| --- | --- | --- | --- |
| `children` | 1 | 2 个子体（非空） | 1 |
| `timer` | 2 | `expire_scan` | 2 |
| `produce` | 4 | 3 条产出流 | 4 |
| `subscribe` | 8 | `market.bars` + `engine.to_bus` | 8 |
| `state` | 16 | `pool.signals` | 16 |
| | | **合计** | **31 = F31** |

`cli check` 实测输出与此一致（见第 4 节 `"signal_pool": "F31"`）。子体 `pool.command.feed` = F28（state16+subscribe8+produce4）、`pool.drain` = F24（state16+subscribe8）。

---

## 3. 实现要点（`v2/resources/operators.py`）

### 3.1 生命周期（S7 / SC3）

状态机严格按任务书 L185 的五个词：`候选 → 入池 → 停留 → 到期 → 离开`。
每个阶段转移**恰好产出一条 PoolEvent**，`payload.stage` 是转移**后**的阶段。

- 候选：`BarEvent` 到达只登记候选（激活 ≠ 计算），入池在时钟上发生；
- 入池：受 `params.capacity` 硬约束，池满则候选留在候选区，不丢弃、不超容量；
- 停留：条目在池里活过 1 拍；
- 到期：`tick - born >= params.stay`；
- 离开：在同一次扫描里离开，池里不留已完成物。

### 3.2 PoolCommand（S7）

命令走 `pool.signals.commands` 上的 Command 信封。带 `settle: True` 的命令**不立刻改池**：
它进内聚延迟子体的队列（`due = tick + 1`），在下一条定时边界才放行。`settle` 边界**只放行命令，
不推进 lifecycle** —— 否则命令产生的候选会被同一拍收进池，「候选」这一阶段就不存在了。
阶段推进留给下一次边界。命令与阶段推进共用同一个定时器（S13）。

`evict_item` 命令不直接删条目：它只把条目的 `born` 调到已到期，真正的离开仍走 `lifecycle`
的到期/离开两步 —— 池里只有**一条**离开路径。

### 3.3 内聚子体（S6）

`children` 里的 `pool.command.feed` 与 `pool.drain` 的 state 存在父体 `state["children"]` 下，
由**同一个 fn** 直接读写：

- 不注册进 `engine.bodies`（实测 `children in engine?: []`）；
- 引擎不给它们投递、不替它们排定时；
- 天然进父体快照，因此天然可回放，不需要独立快照（E9 不受影响）。

### 3.4 时间基准（S8 可重放）

`state["tick"]` 是整数拍，只在自己（`payload.body_id == body.id`）的 TimerEvent 上 +1；
别人的 TimerEvent 只登记 `skipped`。延迟队列的 `due` 也用同一个整数拍，避免浮点触发时刻
混进业务状态 —— 实测同输入重放字节一致。

### 3.5 S10 折叠↔展开：逐字节等价已坐实（详见第 9 节）

`S10 折叠/展开/提升/降合：内聚↔解耦语义等价`（任务书 L175）/ `SC7 折叠/展开：池复合统一体两种粒度行为等价`（L189）
已按「两套真实拓扑 + 同一输入 + 逐字节比对」完成，证据与原文输出见**第 9 节**。

比对过程中发现并修正了**一个真实缺陷**（折叠版延迟命令永久不放行）与**一处契约缺失**
（折叠版未订阅自己的命令流），两者都记在第 9.4 节，并各有一条回归测试钉住。

---

## 4. 验收 · 第一套：全量（仓库当前状态）

以下为真实输出原文。

### 4.1 `python v2/cli.py check`

```
{
  "ok": true,
  "rules": [],
  "forms": {
    "calc.ma20": "F28",
    "delay_feedback": "F30",
    "delta.gen": "F30",
    "exec.order": "F28",
    "factor.perf": "F28",
    "materializer": "F28",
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
```

### 4.2 `python v2/cli.py apply`

产物 `signal_pool`：

```
"signal_pool": {
  "id": "signal_pool",
  "path": "F:\\Downloads\\allsystem\\unifiedsystem\\v2\\artifacts\\signal_pool.generated.txt",
  "hash": "3f14aaf8c1df46214f5f703282a46d7b5d5f2a8342ef53996407a6df5ef5fb1d",
  "size": 1313
}
```

`config_digest = 65ee2009c6f1e66e854d200b52474ad45dd8924efd32555b1ad9601ae365950c`

> `config_digest` 与产物 hash 会随**并发 agent 改动他人配置**而变化，属于同一仓库多写者所致。
> 本任务只对 `signal_pool` 的产物负责；`apply` 每次都重新生成全部产物，因此他人的配置改动
> 也会改变全局 digest。

### 4.3 `python v2/cli.py verify`（R12）

```
{"ok": true, "mismatches": []}
```

### 4.4 `python v2/tools/loc.py`

```
  OK  engine       332 行  常数(无死数)      引擎：行数为常数（不设死数，只要求不随业务增长）
  OK  meta         597 行  ≤660         元统一体 ≤660 行
  OK  seed         157 行  ≤800         种子核心 ≤800 行
  OK  formation    210 行  ≤300         阵法校验器 ≤300 行
  OK  body_form    104 行  ≤200         色身派生器 ≤200 行
  OK  stub          27 行  ≤100         最小元测试桩 ≤100 行
```

### 4.5 `python -m pytest v2/tests -q`

```
347 passed in 103.96s (0:01:43)
347 passed in 72.88s (0:01:12)
```

本任务自己的套件：

```
python -m pytest v2/tests/test_signal_pool.py -q
29 passed in 13.86s
```

### 4.6 全量 pytest 的中间态（必须记录）

在并发条目收尾之前，全量 pytest 曾失败，**失败全部位于 `v2/tests/test_stage2_delay_feedback.py`**，
与本任务无关。三轮失败条目数不同（8 / 4 / 3），说明该套件当时不稳定：

```
8 failed, 330 passed in 64.15s
3 failed, 22 passed in 12.55s      （单独跑 test_stage2_delay_feedback.py）
```

随后单独连跑三轮，该套件自行转为通过（另一 agent 在此期间持续修改它）：

```
delay_feedback run 1: 25 passed in 108.26s
delay_feedback run 2: 25 passed in 70.26s
delay_feedback run 3: 25 passed in 76.45s
```

**本任务自身 29 个测试在任意轮次均未失败**（`pytest v2/tests -q` 输出中 grep `signal_pool` 无结果）。
单独跑同样稳定：

```
signal_pool run: 29 passed in 13.86s
```

---

## 5. 验收 · 第二套：隔离（只含 signal_pool 的树）

按 lead 裁决，用只含 `signal_pool` 与其唯一外部上游 `src.bars`（R14 要求 `market.bars` 有产出者）
的内存副本跑阵法 + 色身，**未改动主仓库配置**：

```python
cfg = load_config("v2/config")
keep = {"signal_pool", "src.bars"}
sub = dict(cfg); sub["bodies"] = [b for b in cfg["bodies"] if b["id"] in keep]
r = validate(sub, declared_streams(sub), None, 0.0)
```

真实输出：

```
=== 隔离验收：只保留 signal_pool + src.bars（不改主配置）===
{
  "ok": true,
  "rules": [],
  "forms": {
    "signal_pool": "F31",
    "pool.command.feed": "F28",
    "pool.drain": "F24",
    "src.bars": "F30"
  },
  "problems": []
}
色身 signal_pool -> []
色身 src.bars -> []
```

隔离结论：阵法零问题；`signal_pool`（F31，含两个内聚子体）与 `src.bars` 的色身派生均零缺元素。
`check_derivation` 只对顶层体执行，子体随父体的 `children` 一并被 `derive()` 递归覆盖。

---

## 6. 边界核对

### 6.1 `v2/meta/` —— 本任务零改动

`git diff --stat HEAD -- v2/meta/`：

```
 v2/meta/canvas.py    |  94 ++++++++++++++++++++++++++---
 v2/meta/meta_body.py | 166 +++++++++++++++++++++++++++++++++++++++++++++++++--
 2 files changed, 248 insertions(+), 12 deletions(-)
```

**该 diff 非空，但不是本任务产生的**：两个文件的改动在本任务开始前就已存在于工作区
（属未提交的既存工作）。本任务对 `v2/meta/` 下任何文件**没有**执行过写操作，
交付物清单（第 1 节）中也没有 `v2/meta/` 条目。

ST2 门禁原文「元统一体 diff=0（新增 6 统一体未改它）」在这里**无法以 `git diff` 为 0 的形式呈现**，
原因是工作区存在既存未提交改动。本任务可提供的证据是：本任务未新增任何 `v2/meta/` 改动。

### 6.2 引擎行数常数 332

`v2/tools/loc.py` 统计口径是 `v2/engine/*.py` 的**非空、非纯注释、非 docstring** 行合计，
实测 332，与基线一致。物理行数为 439（`engine.py` 137 + `bus.py` 119 + `timer.py` 76 +
`envelope.py` 63 + `snapshot.py` 43 + `__init__.py` 1），两个数字口径不同，不矛盾。

`git diff --stat HEAD -- v2/engine/` 显示 `v2/engine/timer.py | 4 +-`，改动内容是在 `stats()`
里加 `"running"` 只读字段并把两个字段并到一行。该文件最后修改时间 `2026/12/15 0:45:28`，
早于本任务开始时间，**不是本任务改的**。

### 6.3 七个结界组

`git diff --stat HEAD` 涉及 `v2/core/`、`v2/seal/`、`v2/resources/operators.py` 的结果：

```
 v2/engine/timer.py        |   4 +-
 v2/resources/operators.py | 535 ++++++++++++++++++++++++++++++++++++++++++++++
 2 files changed, 537 insertions(+), 2 deletions(-)
```

`v2/core/` 与 `v2/seal/`（formation / body_form）**无改动**。`v2/meta/`、`v2/tests/stub.py`、
`v2/terminal/` 本任务均未触碰。唯一被本任务修改的结界外既有文件是 `v2/resources/operators.py`
（lead 已确认 `v2/resources/` 不属于七个结界组）。

### 6.4 `operators.py` 的 diff 含并发 agent 的代码（重要）

`git diff HEAD -- v2/resources/operators.py` 是 **535 行新增**，但其中只有一部分是本任务的。
另一个 agent 同时在同一个文件里写 `delay_feedback` 的实现。按符号位置切分：

| 行范围 | 归属 |
| --- | --- |
| L41–L42 `POOL_COMMAND_STREAM` / `POOL_STREAM` / `POOL_DRAIN_STREAM` | 本任务 |
| L160–L364 `def make_pool(...)` | 本任务 |
| L366–L604 `make_signal_source` / `make_exec` / `make_perf` / `make_delay` | 并发 agent |
| `factory()` 中 `if kind in POOL_FN_REFS:` 分支 | 本任务 |
| `factory()` 中 4 条 `sdk.factor.signal` / `sdk.exec.order` / `sdk.factor.perf` / `sdk.delay.feedback` 分支 | 并发 agent |
| `RESOURCE_SCHEMAS` 中 `sdk.pool.signal` / `sdk.pool.timed_delay` / `sdk.pool.drain` | 本任务 |
| `RESOURCE_SCHEMAS` 中 4 条 `sdk.factor.signal` / `sdk.exec.order` / `sdk.factor.perf` / `sdk.delay.feedback` | 并发 agent |
| L680 `POOL_FN_REFS` | 本任务 |

本任务的 `v2/tests/test_signal_pool.py` **不引用**并发 agent 的任何符号
（grep `make_delay|make_signal_source|sdk.delay|sdk.factor.signal` 无结果），因此两者互不依赖。

---

## 7. 测试逐项对应（`v2/tests/test_signal_pool.py`，29 个）

### S6 内聚子体（任务书 L171）

| 测试 | 断言内容 |
| --- | --- |
| `test_s6_children_are_directly_accessed_not_event_driven` | 子体 state 由父体 fn 直接读写，`accepted`/`released`/`snapshots` 真实变化 |
| `test_s6_children_never_receive_their_own_dispatch` | 子体只能经 `body.state["children"]` 到达，无子体级投递路径 |
| `test_s6_children_state_is_real_not_decorative` | 初始化前空；三条路径各写一次子体 state |
| `test_s6_cohesive_children_survive_snapshot_roundtrip` | 子体 state 属于父体 state，天然进快照，JSON 往返不丢 |
| `test_s6_same_input_replays_byte_identically` | 同输入重放 → 字节一致（整数拍，无浮点触发时刻） |

### S7 池角色（任务书 L172）+ SC3（L185）

| 测试 | 断言内容 |
| --- | --- |
| `test_s7_lifecycle_five_stages_in_documented_order` | trace 严格等于 `[候选, 入池, 停留, 到期, 离开]`；`stage_ct` 每阶段恰为 1 |
| `test_s7_stage_transitions_emit_pool_events` | 每次转移一条 PoolEvent，`stage` = 转移后阶段，`kind == "PoolEvent"` |
| `test_s7_stay_parameter_controls_dwell_time` | `stay=2` 时 入池@t1 / 停留@t2 / 到期+离开@t3 |
| `test_sc3_capacity_parameter_is_enforced` | `capacity=2` 时第 3 条留在候选区，不丢弃不超容量 |
| `test_s7_pool_command_does_not_change_pool_immediately` | settle 命令收到时零事件零状态；到边界才成候选，入池留到下一边界 |
| `test_s7_pool_command_evict_goes_through_lifecycle` | evict 只发 `evict_request`，条目仍在池；离开由 lifecycle 完成 |
| `test_s7_pool_command_records_every_command` | 命令台账逐条记录，含 `settle` 标志；未知命令无效果不崩 |
| `test_s7_only_own_timer_advances_pool` | 别人的 TimerEvent 只 `skipped += 1`，`tick` 不变 |
| `test_s7_timer_kind_settle_still_needs_a_lifecycle_boundary` | settle 边界不推进 lifecycle，下一边界才入池 |
| `test_s7_pool_fn_never_returns_next_trigger` | fn 返回 `(state, events)` 二元组，不返回 next_trigger（E8/S13） |

### S10 / S13 / 资源线 / 配置面

| 测试 | 断言内容 |
| --- | --- |
| `test_s10_raise_reenters_items_through_the_same_lifecycle` | raise 清空池 → 下一边界回候选 → 走同一路径回池 → 最终离开 |
| `test_pool_resources_are_registered` | 三个 fnRef 均在 `RESOURCE_SCHEMAS`，`factory` 可调用；未注册抛 `KeyError` |
| `test_body_config_is_f31_with_pool_parameters` | `form_number == 31`、`capacity==4`、`stay==3`、children 非空、定时器为 `expire_scan` |
| `test_body_config_assembles_and_resolves_every_fn` | 父体与两个子体都能装配，fn 都能从资源线解析 |
| `test_child_state_schemas_are_independent` | 子体 schema ≠ 父体 schema 且有 version（R8） |
| `test_labels_come_from_protocol` | `STAGES` 五个名字与顺序，无重复 |

### S10 折叠↔展开（任务书 L175 / SC7 L189）

8 个测试，明细见第 9.6 节：`test_s10_folded_and_unfolded_are_byte_identical`（5 个参数化场景）、
`test_s10_delay_ledger_matches_across_topologies`、`test_s10_folded_command_actually_releases`、
`test_unfolded_config_line_is_a_real_config`。

无 `skip`、无 `xfail`、无空断言。合计 **29 个测试**。

---

## 8. 设计声明：子体端口是契约声明，不是投递点

> 这一条是**设计声明**，不是缺陷、不是遗留问题。写在这里是为了让复审者不再把子体的
> `subscribe` / `produce` 误读成「引擎会向子体投递、子体会向总线产出」。

**声明：** `children` 里两个子体（`pool.command.feed`、`pool.drain`）的 `subscribe` 与 `produce`
是**端口契约声明**，描述「这个角色的输入/输出语义」，**不是运行期投递点**。

**依据：**

1. 任务书 L171：`S6 内聚子体：复合统一体内部直接访问` —— 内聚子体由父体 fn **直接读写 state**，
   不经引擎、不经总线。
2. 约束总表 `U4`（L61）：「R2 fn 签名匹配；**不调用其他统一体**」—— 父体不调用子体 fn，
   是直接读写子体 state；子体因此不可能是独立的事件参与者。
3. 约束总表 `E1`（L43）：引擎只做 5 件事 —— 引擎的投递只针对 `engine.bodies` 里的**顶层体**。

**运行期事实（可复核）：**

- 子体**不在** `engine.bodies` 里（`test_stage1_vertical` 断言 `set(engine.bodies) == from_config`）；
- 引擎不向子体投递任何事件、不替子体排定时；
- 子体的 state 挂在父体 `state["children"][<id>.state]` 下，随父体快照一起进快照；
- 父体 fn 在每次调用里直接调用 `_delay.step/release`、`_drain.snapshot` 读写这些 state。

**为什么仍要保留端口声明：** 子体需要**单独**过阵法与色身（`formation.walk()` 与
`assemble.assemble()` 都会递归进 `children`），而 R14 要求「订阅的流必须有生产者」。
保留端口声明使子体自身就是一份自洽的契约，从而**同一份子体定义可以原样提升为顶层体**
—— 这正是 S10 展开版所做的（第 9 节），两个子体的定义在两条配置线里语义一致，
形态号只因为「是否作为顶层体」而不同（`pool.command.feed` F28 内聚 / F30 提升，
`pool.drain` F24 内聚 / F28 提升）。

**结论：** 不冲突、不需要修改。复审时若看到子体端口却观察不到投递，那是 S6 的预期行为。

---

## 9. S10 折叠↔展开逐字节等价证明

### 9.1 两套真实拓扑（都是磁盘上的配置，不是内存构造）

| | 折叠版（内聚） | 展开版（解耦） |
| --- | --- | --- |
| 配置线 | `v2/config/` | `v2/config-unfolded/` |
| 池体 | `signal_pool` **F31**（含 children） | `signal_pool` **F30**（无 children） |
| 延迟单元 | `children.pool.command.feed` **F28** | 顶层 `pool.command.feed` **F30** |
| 汇 | `children.pool.drain` **F24** | 顶层 `pool.drain` **F28** |
| 连接方式 | 父体 fn 直接读写子体 state（S6） | 事件流（命令流 + 池事件流） |
| 参数 | `capacity: 4, stay: 3` | 完全相同 |

`v2/config-unfolded/` 与 `v2/config/` **并列**而非其子目录：`config_loader` 用
`bodies/*/body.yaml` 扫描，两条配置线必须各自独立，否则 `pool.command.feed` 会同时以
「顶层体」和「内聚子体」两种身份出现在同一份配置里（违反 R15 / 约束总表 `K2` L80 全局 id 唯一）。

`events/` 与 `streams/` 用目录联接复用主配置 —— S10 比对的前提是**只有拓扑不同，契约完全相同**。

两套配置都过了真实结界闸门 `gate()`（阵法 + 色身），实测原文：

```
### 两条配置线的形态号（真实配置，非内存构造）
折叠版 v2/config: formation ok=True problems=[]
   forms = {"signal_pool": "F31", "src.bars": "F30"}
   colorbody = {'signal_pool': [], 'src.bars': []}
展开版 v2/config-unfolded: formation ok=True problems=[]
   forms = {"pool.command.feed": "F30", "pool.drain": "F28", "signal_pool": "F30", "src.bars": "F30"}
   colorbody = {'pool.command.feed': [], 'pool.drain': [], 'signal_pool': [], 'src.bars': []}
```

### 9.2 同一输入序列

两套拓扑收**完全相同**的输入（`_input_sequence`）：

```
BarEvent  AAA price=1.0
PoolCommand  {op: insert_item, key: ZZZ, score: 9, settle: true}
BarEvent  BBB price=2.0
然后 7 拍 × (TimerEvent signal_pool.expire_scan, TimerEvent pool.command.feed.settle)
```

### 9.3 逐字节比对结果

素材文件：[`s10-proof.txt`](s10-proof.txt)（本文件即该输出的原始落盘）。

```
### 同一输入序列下的产出（逐字节序列化，payload 按键排序）
pool.signals   折叠 15 条 / 展开 15 条  identical=True
pool.signals.drain 折叠 7 条 / 展开 7 条  identical=True

-- 折叠版 pool.signals 全部字节 --
   {"key": "AAA", "lifted": false, "op": "candidate", "stage": "候选", "tick": 0}
   {"key": "BBB", "lifted": false, "op": "candidate", "stage": "候选", "tick": 0}
   {"key": "ZZZ", "lifted": false, "op": "candidate", "stage": "候选", "tick": 1}
   {"key": "AAA", "op": "enter", "score": 100, "stage": "入池", "tick": 1}
   {"key": "BBB", "op": "enter", "score": 200, "stage": "入池", "tick": 1}
   {"key": "ZZZ", "op": "enter", "score": 9, "stage": "入池", "tick": 2}
   {"born": 1, "key": "AAA", "op": "stay", "score": 100, "stage": "停留", "tick": 2}
   {"born": 1, "key": "BBB", "op": "stay", "score": 200, "stage": "停留", "tick": 2}
   {"born": 2, "key": "ZZZ", "op": "stay", "score": 9, "stage": "停留", "tick": 3}
   {"born": 1, "key": "AAA", "op": "expire", "score": 100, "stage": "到期", "tick": 4}
   {"born": 1, "key": "BBB", "op": "expire", "score": 200, "stage": "到期", "tick": 4}
   {"born": 1, "key": "AAA", "op": "leave", "reason": "expired", "score": 100, "stage": "离开", "tick": 4}
   {"born": 1, "key": "BBB", "op": "leave", "reason": "expired", "score": 200, "stage": "离开", "tick": 4}
   {"born": 2, "key": "ZZZ", "op": "expire", "score": 9, "stage": "到期", "tick": 5}
   {"born": 2, "key": "ZZZ", "op": "leave", "reason": "expired", "score": 9, "stage": "离开", "tick": 5}

-- 展开版 pool.signals 全部字节 --
（与上面 15 条逐字节相同，identical=True）

-- drain 快照（两版相同，7 条）--
   {"capacity": 4, "keys": [], "op": "snapshot", "size": 0, "stages": [], "tick": 0}
   ...
   {"capacity": 4, "keys": [], "op": "snapshot", "size": 0, "stages": [], "tick": 5}

### 最终状态快照
折叠 signal_pool.state: {"candidates": [], "children": {"pool.command.feed.state": {"accepted": 1, "queued": [], "released": 1}, "pool.drain.state": {"snapshots": 7}}, ... "stage_ct": {"候选": 3, "停留": 3, "入池": 3, "到期": 3, "离开": 3}, "tick": 7}
展开 signal_pool.state: （与折叠版逐字节相同）
两版 signal_pool.state 逐字节相同: True

延迟台账 折叠: {"accepted": 1, "queued": [], "released": 1}
延迟台账 展开: {"accepted": 1, "queued": [], "released": 1}

结论: pool.signals 等价=True, drain 等价=True, 最终 state 等价=True
```

**判据（lead 指定）达成：** 延迟条目的 `accepted` / `released` / `queued` 计数与放行时刻
两版逐 tick 相同 —— `ZZZ` 在**两版里都**于 tick 1 成为候选、tick 2 入池、tick 3 停留、
tick 5 到期并离开。等价性不是「都没产出」式的假等价：15 条事件里包含全部五个阶段
（`stage_ct` 各 3 次）。

补充：两版**最终 `signal_pool.state` 也逐字节相同** —— 说明折叠态的内聚子体 state
（挂 `children[...]` 下）与展开态顶层体 state 在语义上一一对齐，降合无损。

### 9.4 比对中发现并修正的两个真实问题

比对**不是一次就绿**。第一次运行结果不等价，定位到两个问题：

**(a) 折叠版延迟命令永久不放行 —— 真实缺陷**

现象：延迟队列条目 `due=1`，但 `released` 恒为 0。

根因（`operators.py` `fn()` 的 TimerEvent 分支）：`expire_scan` 只走 `lifecycle()`，
只有 `settle` 分支才调用 `settle()`（内含 `_delay.release`）。而折叠版的定时器**只有**
`expire_scan`，因此 `settle()` 分支在折叠版里永远不执行，延迟队列永不释放。

**这是缺陷，不是设计。** 依据：
- 约束总表 `K4`（L82）「反馈环必须经显式延迟统一体打断」—— 打断要求「延迟后放行」，
  永不释放等于永久阻塞，池的命令通道事实上是死的；
- 约束总表 `E6`（L48）唯一定时器 —— 折叠版只有一个定时器，它必须同时承担
  「放行到期命令」与「推进生命周期」，不能靠一个折叠版根本没有的 `settle` 定时器；
- 解耦版正是靠它自己那个 `settle` 定时器放行的，两版行为必须一致（S10）。

修正：`expire_scan` 分支在同一次扫描里**先** `settle()` 放行到期条目、**再** `lifecycle()`。
顺序不可反：本拍放行的命令产生的候选留到**下一次**边界才入池（由 `fresh_upto` 划定），
保证「候选」阶段始终可被观测（SC3）。`fresh_upto` 是内部记账，在 lifecycle 中 `pop` 掉，
不泄漏进 state 快照（有测试断言 `"fresh_upto" not in body.state`）。

**(b) 折叠版未订阅自己的命令流 —— 契约缺失**

现象：修正 (a) 后 `ZZZ` 仍不出现。查订阅：折叠版 `signal_pool` 只订阅
`market.bars` + `engine.to_bus`，**没有**订阅 `pool.signals.commands`（它自己 `produce` 这条流，
却不 `subscribe`）。`PoolCommand` 根本到不了池，命令通道是单向的。

修正：`body.yaml` 增加 `pool.signals.commands` 订阅（`filter: {kind: PoolCommand}`）。
折叠版里命令到达父体即入内聚延迟内核排队，不经引擎二次投递。

两处修正后重新 `apply` 生成产物（**未手改** `*.generated.txt`，R12），`verify` 通过。

### 9.5 多场景复验（等价性不是单个输入偶然成立）

| 场景 | pool.signals | drain | 延迟台账（折叠 vs 展开） |
| --- | --- | --- | --- |
| cap2/stay2, 4 bars | 20 / 20 同 | 10 / 10 同 | (0,0,0) vs (0,0,0) |
| cap4/stay3, 2 bars + insert/insert/evict | 20 / 20 同 | 7 / 7 同 | (3,3,0) vs (3,3,0) |
| cap1/stay4, 3 bars（溢出） | 13 / 13 同 | 11 / 11 同 | (0,0,0) vs (0,0,0) |
| raise_pool | 11 / 11 同 | 5 / 5 同 | (1,1,0) vs (1,1,0) |
| 默认 cap4/stay3, 6 bars | 30 / 30 同 | 12 / 12 同 | (0,0,0) vs (0,0,0) |

五个场景（含容量溢出、三命令混合、抬升降合）全部逐字节相同。

### 9.6 钉住 S10 的测试（8 个，均无 skip/xfail/空断言）

| 测试 | 断言内容 |
| --- | --- |
| `test_s10_folded_and_unfolded_are_byte_identical`（5 个参数化场景） | 两套配置线跑同一输入，`pool.signals` 与 `pool.signals.drain` 序列化后**完全相等**；且断言产出非空 |
| `test_s10_delay_ledger_matches_across_topologies` | 延迟台账 `(accepted, released, queued)` 两版相同；`accepted==3`、`released==3`（命令真被放行）、结束时队列为空 |
| `test_s10_folded_command_actually_releases` | 回归钉住缺陷 (a)：`released==1`；五阶段齐全且「候选」与「入池」不在同一拍；`fresh_upto` 不泄漏 |
| `test_unfolded_config_line_is_a_real_config` | 展开版是真实配置：三体形态号 F30/F30/F28、过色身、参数与折叠版相同、折叠版有 children 而展开版没有 |

---

## 10. 剩余说明

1. 池的两个子体端口是**契约声明而非投递点** —— 这是 S6 的预期设计，见第 8 节（含依据条目号）。
2. 展开版 `v2/config-unfolded/` 是**并列配置线**，不被 `cli.py` 加载（`CONFIG_DIR` 固定为
   `v2/config`），只用于 S10 等价性证明与其测试。主配置因此仍是单一线，id 不重复。
3. `plan/` 与 `docs/deepseek_txt_*.txt` 等工作区内既存未跟踪文件不在本任务范围内。
4. `v2/meta/` 与 `v2/engine/` 的 `git diff` 非空，但均早于本任务（见 6.1 / 6.2）；
   本任务对这两个目录零写操作。`v2/resources/operators.py` diff 混有并发 agent 的代码（见 6.4）。
