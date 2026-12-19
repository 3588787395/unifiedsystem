# S9 路径 A2 · 背压信号透传 —— 可行性验证报告

> 状态：**可行性验证 + 待审补丁**。不是交付，不是「阶段 2 已验收」。
> 全部写入只在沙箱 `D:\Temp\s9-a2-sandbox\`；工作区只读。
> 生成时间：2026-12-16。
>
> **口径声明（2026-12-18 reviewer 标注，不改下文实测）**：本报告写于 2026-12-16，其中「请裁决 / 需人裁决 / 必须由人裁决」的措辞是**旧口径**；
> 按 `v2/spec.md` L3–5 与 §10，这些是**待定口径 / 待完成动作**（取舍在规范层定一种并留下结果证据），**不是开工前置**。
> 「锁」的表述按 `v2/spec.md` §10 改写：造锁（`lock.py seal`）与用锁（`lock.py` / `status` / 钩子 / CI）是两件事；当前实测 `lock.py status` = **exit 1 / 8 MISMATCH**。
> 本报告不构成任何阶段通过结论；当前生效总裁决为 VERDICT-42（阶段 2 不通过 / 未验收 / 暂扣）。

---

## 0. 一句话结论

**S9（路径 A2）未通过。** 缺口 = **「`pendingCapacity` 未进契约」+「I14 的 `Q_s` 口径未裁决」
+「block 溢出即丢件是否合 E7 未裁决」+「seal 锁未重封」+「背压在生产的可达性为 0」**。

机制层面已在沙箱跑通：13 条新测试全绿、全量 **451 passed / 5 failed**、3 条字节回归全绿、
`loc.py` 六项全 OK（engine 332 → 428）。lead 三条硬缺陷已修并各配回归测试；
另发现第二处隐性失效（钉住测试 L864 `block.dropped==0` 现在 =2）。

四个设计点与全部实测数字见下。**按 lead 要求：修完仍不宣称通过。**

---

## 1. 沙箱与产物

| 项 | 路径 |
|---|---|
| 沙箱根 | `D:\Temp\s9-a2-sandbox\` |
| 补丁 | `D:\Temp\s9-a2-sandbox\out\s9-a2.patch`（44610 字节） |
| 本报告 | `D:\Temp\s9-a2-sandbox\out\REPORT.md` |
| 改后 `bus.py` | `D:\Temp\s9-a2-sandbox\v2\engine\bus.py` |
| 改后 `engine.py` | `D:\Temp\s9-a2-sandbox\v2\engine\engine.py` |
| 改后 `spawn.py` | `D:\Temp\s9-a2-sandbox\v2\runtime\spawn.py` |
| 新增测试 | `D:\Temp\s9-a2-sandbox\v2\tests\test_backpressure_s9.py`（13 条） |
| 工作区只读快照（BEFORE） | `out\git-status-BEFORE.txt` / `out\git-head-BEFORE.txt` / `out\git-worktree-diff-BEFORE.patch` |

### 补丁应用方式（已实测）

补丁是标准 `a/v2/... b/v2/...` 形态，**`git apply -p1`**，在仓库根执行：

```
git -c core.autocrlf=false apply -p1 out/s9-a2.patch
```

- `--check` 通过；实际 apply 后 4 个文件与沙箱**逐字节一致**（sha256 比对，`ALL BYTE-IDENTICAL = True`）。
- **必须 `core.autocrlf=false`**：仓库用 `.gitattributes` 把 `v2/**` 钉成 `-text`；
  默认 autocrlf 会把 LF 写成 CRLF，导致字节不一致（实测：默认 apply 后 sha 全不等，
  autocrlf=false 后全等）。这属于仓库既有约定，不是本补丁引入。

### 补丁改动面

```
v2/engine/bus.py                       | 158 +++++++-
v2/engine/engine.py                    |  27 +-
v2/runtime/spawn.py                    |   3 +-
v2/tests/test_backpressure_s9.py       | 518 ++++++++++++++++++++++++
4 files changed, 693 insertions(+), 13 deletions(-)
```

---

## 2. 基线（未打补丁）

| 指标 | 值 |
|---|---|
| 沙箱基线 pytest | **4 failed, 439 passed**（137.9s） |
| 基线失败 4 条 | 全是 git 依赖的治理测试（沙箱无 `.git`/`.gitattributes`）：`test_ci_workflow_exists_and_runs_lock`、`test_hook_is_installed_and_chainable`、`test_v2_is_tracked_by_git`、`test_gitattributes_pins_v2_bytes` |
| 工作区同名测试 | `v2/tests/test_governance.py` → 23 passed（工作区有 `.git`，故绿） |
| engine 行数 | **332**（`bus.py` 87 + `engine.py` 109 + `envelope.py` 51 + `snapshot.py` 30 + `timer.py` 55 + `__init__.py` 0） |

> 说明：任务书里提到的「443 通过」与沙箱实测的 439 不一致，差异即上述 4 条 git 依赖测试。
> 这不是补丁造成的。

---

## 3. 补丁后结果

### 3.1 全量 pytest（cwd = 沙箱根，`PYTHONPATH=.`）

```
5 failed, 451 passed in 166.08s (0:02:46)
exit code = 1
```

| | 基线 | 补丁后 |
|---|---|---|
| passed | 439 | **451**（439 + 13 条新测试 − 1 条因接口改动变红的旧断言） |
| failed | 4 | **5**（+1：预期失效的 `test_subscribe_backpressure_is_not_wired_into_engine`） |
| 耗时 | 137.9s | 166.1s |

5 条失败逐条：

| # | 测试 | 性质 |
|---|---|---|
| 1 | `test_dashboard_view.py::test_subscribe_backpressure_is_not_wired_into_engine` | **预期失效**，见 §4.1 |
| 2 | `test_governance.py::test_ci_workflow_exists_and_runs_lock` | 基线既有（沙箱无 `.git`） |
| 3 | `test_governance.py::test_hook_is_installed_and_chainable` | 基线既有 |
| 4 | `test_governance.py::test_v2_is_tracked_by_git` | 基线既有 |
| 5 | `test_governance.py::test_gitattributes_pins_v2_bytes` | 基线既有 |

### 3.2 `python tools/loc.py`（cwd = 沙箱 `v2`，exit 0）

| 组 | 行数 | 约束 |
|---|---|---|
| **engine** | **428** | 常数（无死数） |
| meta | 657 | ≤660 |
| seed | 157 | ≤800 |
| formation | 286 | ≤300 |
| body_form | 104 | ≤200 |
| stub | 27 | ≤100 |

**engine：332 → 428（+96）**。`engine` 组没有硬上限（只要求「行数为常数」），
但 +96 行是实打实的膨胀，且补丁让 ST2「引擎零改动」的说法**字面上不再成立**。
逐文件（`tools/loc.py` 的 `count()`，工作区 → 沙箱）：

| 文件 | 基线 | 补丁后 |
|---|---|---|
| `engine/bus.py` | 87 | **173**（+86） |
| `engine/engine.py` | 109 | **119**（+10） |
| `engine/envelope.py` | 51 | 51 |
| `engine/snapshot.py` | 30 | 30 |
| `engine/timer.py` | 55 | 55 |
| `engine/__init__.py` | 0 | 0 |
| 合计 | **332** | **428** |

### 3.3 三条字节级回归（补丁后全绿）

```
v2/tests/test_stage2_fullspace.py::test_replay_is_byte_identical            PASSED
v2/tests/test_materializer.py::test_s8_snapshot_plus_replay_is_byte_identical PASSED
v2/tests/test_dashboard_view.py::test_ui_and_no_ui_event_sequences_are_byte_identical PASSED
3 passed in 19.67s
```

另跑过的快照相关套件（`test_engine` / `test_env_rules` / `test_materializer` /
`test_stage1_vertical` / `test_stage2_delay_feedback` / `test_stage2_fullspace`）：
**168 passed**（在加入 pending 上限之前的版本；最终全量已含在内）。

---

## 4. 四个设计点的取舍

### DP1 —— `block` 不再静默丢件（真队列 + 真实计数）

原实现：`push()` 在容量检查**之前**就 `self.sent += 1`，且 block/drop 两条路径都**静默丢弃**。

补丁后：
- `buffer` 满 + 契约 `block` → 事件进 `pending_block`（FIFO），`blocked += 1`，`sent` **不自增**；
- `buffer` 满 + 契约 `drop` → `dropped += 1`，`sent` 不自增；
- `drain()` 把 `pending_block` 按 FIFO 提升回 `buffer`（`sent += 1`，`promoted += 1`）。

**记账口径（修订后，见 §5 缺陷 1）**：

```
sent + pending + dropped == pushed        （任意时刻成立，含 drain 前后）
```

- `pushed`：push 总次数（每事件恰好记一次）
- `sent`：**进入过** `buffer` 的事件数（含从 pending 提升上来的），单调流计数
- `pending`：当前仍在 `pending_block` 里的事件数
- `dropped`：被拒绝投递的事件数（drop 策略 + block 溢出）
- `blocked` / `promoted` / `overflow` 是**过程计数**，不参与恒等式

实测（`test_accounting_identity_holds_across_drain`，cap=4 推 5 条）：
```
push 后   sent=4 pending=1 dropped=0 → 和=5 == pushed=5
drain 后  sent=5 pending=0 dropped=0 → 和=5 == pushed=5
promoted=1, blocked=1（过程计数不参与）
旧口径 sent+blocked+dropped 在 drain 后 = 6 ≠ 5  ← 已废
```

### DP2 —— 策略归属：**流契约层**（选 (i)）

依据（一手文本）：
- E7 原文 `docs/deepseek_txt_20261212_379502.txt` L139：**「按流契约声明」**；
- L208 / L625：**「背压是流实现的事；引擎只传信号」**。

实现：`Bus.subscribe(body_id, stream_name, backpressure=None)` 新增可选第三参；
订阅项上的 `backpressure` **只能复述**流契约，冲突即 `ValueError`（fail-closed）：

```
ValueError: 订阅背压与流契约冲突: b2 声明 'drop'，流 s 契约为 'block'
```

`spawn.py` 与 `test_dashboard_view.py::run_config` 之外的接线：`spawn.py` 现在把
`item.get("backpressure")` 传给 `subscribe()`（作为契约复述校验，不作为权威来源）。

**配置实测**：18 条流（15 block / 3 drop）；14 个本体、28 条 subscribe 条目，
**28/28 都声明了 `backpressure`，且 28/28 与流契约一致，0 冲突、0 缺失**。
→ 补丁的 fail-closed 校验对现有配置**零触发**（不会拒绝任何现有订阅）。

**残留冲突（待定口径，见 §6 A-2）**：`379502` L39 把 `backpressure?` 也写在
`subscribe` 的条目结构里，与 L139「按流契约声明」构成文档内张力。
本补丁取「流契约权威 + 订阅项只能复述」的折中，**未修改任何 DECISION JSON**。

### DP3 —— `pending_block` 入快照 + 真恢复（**引擎级已接**）

lead 首轮指出的缺口已修：`Engine.snapshot()` 现在多 put 一条
`BUS_SNAPSHOT_ID = "$bus"`，`Engine.restore()` 里恢复它。

```
Engine.snapshot()  → body 各一条 + $bus 一条
Engine.restore()   → body 各一条 + if "$bus" in snapshots.ids(): bus.restore_state(...)
```

- 只改 `engine.py`，**没碰** sealed 的 `v2/engine/snapshot.py`；
- 保留了 `BUS_SNAPSHOT_ID` 用 `$` 前缀，避免与真实 body_id 冲突；
- **快照格式变了**：`Engine.snapshot()` 返回值多一条记录，`SnapshotStore.ids()` 多一个 `"$bus"`。
  既有测试实测**未受影响**（见 §4.1 表），因为：
  - 只有 `test_stage2_delay_feedback.py:624` 断言 `any(rec["body_id"] == DELAY_ID ...)`（存在性，不是条数）；
  - `test_stage2_delay_feedback.py:629` 用 `set(restored) >= set(LOOP_IDS)`（超集，不是相等）；
  - 没有任何测试断言 `len(snapshot)` 或 `snapshot[0]`。

`restore_state()` 现在还恢复 `subscriptions`（见 §5 缺陷 3）。

**旧快照（不含 `$bus` 键）行为**：`restore()` **静默跳过** `bus.restore_state()`，不报错。
→ **向后兼容，但旧快照仍丢 `pending_block`**。已用
`test_legacy_snapshot_without_bus_key_is_skipped_silently` 钉死反例。

### DP4 —— `counters["out"]` 只在真的入队时自增 + `trace` 被读

- `deliver()` 现在检查 `publish()` 的返回值：`signal == "ok"` 才 `count["out"] += 1`；
  非 ok 记 `count[signal]`（`block` / `drop` 计数）并且 **不** append 到 `deliveries`。
- `trace` 保留（`test_engine.py:134` 断言 `engine.trace[-1]["kind"] == "graph_version"`），
  但改为**可读**：`stats()` 现在暴露 `trace` 与 `backpressure_signals`。

实测（`test_out_equals_real_deliveries_not_attempts`，产 5 条 / cap 4）：
```
counters = {'in': 1, 'out': 4, 'block': 1}   ← out=4 不是 5
deliveries = 4；stats['sent'] = 4；三者一致
对照 cap=8：out=5
```

---

## 4.1 `counters["out"]` 语义改动对既有断言的影响（逐条）

跑过的相关套件：`test_engine.py`、`test_env_rules.py`、`test_materializer.py`、
`test_stage1_vertical.py`、`test_stage2_delay_feedback.py`、`test_stage2_fullspace.py`、
`test_dashboard_view.py`、以及全量。

**变红的既有断言只有 1 条**：

`v2/tests/test_dashboard_view.py::test_subscribe_backpressure_is_not_wired_into_engine`

该测试有三层，**两层失效、一层仍成立**：

| 层 | 断言内容 | 补丁后 |
|---|---|---|
| (1) 接口层 | `inspect.signature(Bus.subscribe).parameters == ["self","body_id","stream_name"]` | **FAIL**：变成 `['self','body_id','stream_name','backpressure']`（L825） |
| (2) 执行层 | drop 臂与 block 臂投递序列 sha256 相同、deliveries 条数相同、dropped 字典相同 | **仍成立**（实测：`drop_sha == block_sha == 0f8b6b86…`，137 vs 137，dropped 全等） |
| (3) 归属层 | 每条流的 `stream.backpressure == 契约[name]["backpressure"]` | **仍成立**（违例列表为空） |
| 反向鉴别 | cap=4 推 10 条：drop.dropped==6、**block.dropped==0**、queued 均为 4 | **L864 也 FAIL**：block.dropped 现在 = 2（见下） |

**第二处失效（L864，被 L825 的提前中止掩盖了）**：反向鉴别层断言
`b_block.stats()["s"]["dropped"] == 0`。补丁 2 给 `pending_block` 加上限后，
cap=4 推 10 条 block 的实测是：

```
block: pushed=10 sent=4 dropped=2 blocked=6 overflow=2 queued=4 pending=4
drop : pushed=10 sent=4 dropped=6 blocked=0 overflow=0 queued=4 pending=0
```

→ `drop.dropped==6` 仍成立、`queued==4/4` 仍成立，**但 `block.dropped` 从 0 变成 2**
（4 条进 buffer + 4 条进 pending_block，第 9、10 条溢出被拒绝）。
这是「有界优先于不丢件」（§5 缺陷 2）的直接后果，与 §6 A-3 是同一个裁决点。
由于 L825 先失败，这一层目前**看不到**；L825 一旦放行，它会接着红。
**必须与 A-5 一并裁决**。

**为什么第 (1) 层必然失效**：这条断言钉住的事实是「`Bus.subscribe` 不接收背压策略」，
即「订阅项上的 `backpressure` 对执行没有任何影响」。S9-A2 的 DP2 **正是**要改这件事
（把订阅项接成「契约复述 + 冲突拒绝」）。**原断言钉住的事实已被本次改动改变**，
因此该断言不应再成立。

**处理方式（留痕）**：**未修改该测试的任何一行**（`v2/tests/test_dashboard_view.py`
不在补丁改动面内）。它作为**预期失效**保留，供审阅者确认「机制确实变了」。
若本补丁获批落地，该测试需要两处重写：

```python
# (1) 接口层
params = list(inspect.signature(Bus.subscribe).parameters)
assert params == ["self", "body_id", "stream_name", "backpressure"]
with pytest.raises(ValueError):
    bus.subscribe("b", "s", "drop")     # 流契约为 block → 拒绝

# 反向鉴别层（L864）
assert b_block.stats()["s"]["dropped"] == 2      # 不再 == 0：pending 溢出被拒
assert b_block.stats()["s"]["pending"] == 4
assert b_block.stats()["s"]["overflow"] == 2
```

**这一步需要人批准**，本报告不擅自改。

### 4.2 其它需要记的失效面

- `v2/evidence/audit/audit2-v2-selfcheck.py:66` 用字符串 grep 断言
  `'流的业务缓冲不属于快照' in rs[snap + 1]`（旧 `snapshot_state` docstring 的那句话）。
  补丁把该 docstring 改写成「队列**入**快照…」→ **该自检脚本的 C6 项会判失败**。
  它是 evidence 脚本，不在 pytest 收集范围内，未被本轮测试覆盖，需知悉。
- `Bus.snapshot_state()` 的顶层 `streams` 形状从 `[名字列表]` 变成 `{名字: {...}}`。
  全仓检索：除本补丁自身与 `Engine.snapshot/restore` 外，**没有任何代码消费旧形状**。

---

## 5. lead 三条硬缺陷 —— 修前 / 修后实测

### 缺陷 1 · 记账恒等式在 `drain()` 之后破了

**修前**：`drain()` 里提升时 `self.sent += 1`，而恒等式写的是
`sent + blocked + dropped == 总 push`。实测 cap=4 推 5 条：
```
push 后   sent=4 blocked=1 dropped=0 → 和=5  ✓
drain 后  sent=5 blocked=1 dropped=0 → 和=6 ≠ 5  ✗  破账
```

**修后**：恒等式改用 `pending`（瞬时量）而非 `blocked`（过程量），并新增
`pushed` / `promoted` / `overflow`：

```
push 后   sent=4 pending=1 dropped=0 → 和=5 == pushed=5  ✓
drain 后  sent=5 pending=0 dropped=0 → 和=5 == pushed=5  ✓
promoted=1  blocked=1（过程计数，不参与）
```

**测试**：`test_accounting_identity_holds_across_drain` 断言 push 后**和 drain 后**的等式，
并含反例断言「旧口径 `sent+blocked+dropped` 在 drain 后必然 ≠ pushed」。
另在 `test_block_never_silently_drops` 里也补了 drain 后的等式断言。

### 缺陷 2 · `pending_block` 无界 → 违反 I14

**原文**（`docs/deepseek_text_20261107_afe26b.txt` L332）：`I14 背压有界：∀s ∈ 𝒮 : |Q_s| ≤ cap_s`，
同文件 L33：`𝒬 事件队列（总线缓冲）`、L526：`𝒬 = 事件队列，∀s : |Q_s| ≤ capₛ`。

**修前**（cap=4，连推 10000 条 block）：
```
buffer=4, pending_block=9996, blocked=9996   ← pending_block 无界增长
```

**修后**（选 (a)：给 `pending_block` 加上限，**上限优先于不丢件**）：
- `Stream.pending_capacity`（缺省 = `capacity`，可由流契约的 `pendingCapacity` 显式声明）；
- 溢出时：`dropped += 1`、`overflow += 1`，仍返回 `"block"` 信号（`blocked` 照记，与 trace 一致）；
- 单条流在途事件 ≤ `capacity + pending_capacity` = 2·capacity（缺省），**O(capacity) 有界**。

实测 cap=4 推 10000 条：
```
block: pushed=10000 sent=4 pending=4 dropped=9992 overflow=9992 blocked=9996
       在途总量 = 8 ≤ 2*capacity = 8   ✓
       sent+pending+dropped = 10000 == pushed  ✓
drop : pushed=10000 sent=4 pending=0 dropped=9996 overflow=0   （有界，无 overflow 概念）
```

**代价（如实写）**：`block` 语义从「绝不丢件」变成「**最多暂存 capacity 条，超出即拒绝**」。
这是 I14（有界）与「不丢件」的直接冲突，我选择了**有界优先**，因为
「无界内存增长」比「丢件」更违背 I14 的字面要求，且无界队列在生产上是资源泄漏。
**这个取舍需在规范层定口径**（见 §6 A-1）。

### 缺陷 3 · `restore_state()` 不恢复 `subscriptions`

**修前**：`snapshot_state()` 顶层键 `['backpressure','delivered','streams','subscriptions']`，
但 `restore_state()` 只恢复 `streams`/`delivered`/`backpressure` →
恢复到新 Bus 后 `subscriptions == {}`（快照里是 `{'s': ['bodyA']}`）→ **恢复出来的总线谁都收不到事件**。

**修后**：`restore_state()` 一并恢复 `subscriptions`（仅在快照确实带非空订阅表时覆盖，
避免抹掉 spawn 已重建的订阅关系）：

```
恢复前 subscriptions = {}
恢复后 subscriptions = {'s': ['bodyA']}      ✓
恢复后 next_batch() = [('s', {...})]          ✓ 事件能投出去
反例（不恢复）：subscribers('s') == []  ← 旧行为的空洞
```

**测试**：`test_subscriptions_survive_snapshot_restore`（正向 + 反例）。

### lead 第 4 点 · E6「同引用」跨快照边界

**实测**（`test_e6_reference_identity_does_not_survive_snapshot_boundary`）：
```
快照前 buffer[0] id=2182522969024
恢复后 buffer[0] id=2182522769856
is = False    == = True
```
**结论（不含糊）**：**E6 的「同引用」在同一轮 fan-out 内成立**（`c1.seen[0] is c2.seen[0]` → True），
但**跨「快照→恢复」边界不成立** —— 恢复出来的是等值的新 dict（`json.dumps/loads` 必然复制）。
`bus.snapshot_state()` 的 docstring 已按此改写，不再声称「按引用入快照，E6 成立」。

---

## 6. 待定口径事项（旧标题「需要人裁决的事项」；按 `v2/spec.md` L3–5 / §10 为待定口径与待完成动作，非开工前置）

### A-1 · I14 的 `Q_s` 是否包含 `pending_block`（口径问题）
I14 原文是 `|Q_s| ≤ cap_s`，而 `𝒬` 被定义为「事件队列（总线缓冲）」，字面指 `buffer`。
本补丁让 `pending_block` 另有一个独立上限（`pending_capacity`，缺省 = capacity）。
**两种读法都自洽**：(i) `Q_s` 只算 buffer → 现状已满足 I14；
(ii) `Q_s` 算 buffer+pending → 现状是 `2·cap`，**不满足** I14 字面。
待定口径：取哪种读法，以及是否需要在流契约里显式写 `pendingCapacity`。

### A-2 · 订阅项 `backpressure?` 的归属（文档内张力）
`379502` L39 把 `backpressure?` 放在 `subscribe` 条目结构里；L139 又说「按流契约声明」。
本补丁取「流契约权威 + 订阅项只能复述，冲突即拒绝」。待定口径：确认取此读法，
并决定是否把 `subscribe[].backpressure` 从配置里**删掉**（当前保留为描述性字段，28/28 一致）。

### A-3 · 「block 溢出即拒绝」是否符合 E7
E7 说「背压期间上游可选择阻塞或丢弃（按流契约声明）」。本补丁在 `pending_block` 满时
**丢弃**（记 `overflow`/`dropped`），即 block 策略下也会丢件。待定口径：这属于 E7 允许的
「丢弃」范畴，还是需要另外的机制（例如真正阻塞上游 —— 但 A2 限定在流实现层，无法阻塞）。

### A-4 · 是否接受 engine 行数 332 → 428
`loc.py` 的 engine 组没有硬上限（只要求「行数为常数」），但 +96 行让 ST2
「引擎零改动」的说法字面上不再成立。待定口径：是否接受，或要求把改动挪到引擎之外。

### A-5 · 是否重写 `test_subscribe_backpressure_is_not_wired_into_engine` 第 (1) 层
该断言钉住的事实（订阅接口不接收背压）已被 DP2 改变。本报告**未改该测试**，
补丁落地时它必然红。待定口径：改写（草案见 §4.1）或保留为 red 标记。

---

## 7. 新增测试：13 条，逐条实测输出

文件：`v2/tests/test_backpressure_s9.py`（518 行）。每条都有**正向 + 反例**，
拥塞靠 `capacity=1/2/4` 制造（生产配置里造不出来，见 §8）。

| # | 测试 | 正向断言 | 反例断言 |
|---|---|---|---|
| 1 | `test_block_never_silently_drops` | cap=1：`sent=1 blocked=1 pending=1`，恒等式成立；drain 后 `sent=2 promoted=1`、`sent+pending+dropped==pushed` | drop 同场景：`dropped=1 pending=0 sent=1`，事件不再出现 |
| 2 | `test_congestion_signal_reaches_upstream` | cap=1 产 3：`counters={'in':1,'out':1,'block':2}`，`pending=2`，trace 2 条 block；3 轮后 cons 收到 `[0,1,2]` 一条不少 | drop 同场景：cons 只收到 1 条，`dropped=2`，`out=1` |
| 3 | `test_drop_counts_exactly_and_out_does_not_grow` | cap=2 产 5：`out=2 drop=3`，`dropped=3`，`sent+pending+dropped==pushed==5`，`deliveries=2` | block 同场景：`dropped=0 blocked=3`，计数落在 block 上 |
| 4 | `test_out_equals_real_deliveries_not_attempts` | cap=4 产 5：`out=4`（不是 5），`out==len(deliveries)==sent` | cap=8 同 5 条：`out=5`，证明 out 随真实投递变化 |
| 5 | `test_block_and_drop_are_distinguishable` | 同场景两策略观测不同，差异维度 3 个 | 断言 `block != drop` 且 `len(diff)>=2` |
| 6 | `test_subscription_backpressure_must_match_stream_contract` | 一致 / 不写 → 接受 | 冲突 → `ValueError`，且**不登记**该订阅 |
| 7 | `test_pending_block_survives_engine_snapshot_and_restore` | 引擎级：`snapshot()` 含 `$bus`、新引擎 `restore()` 后 `pending=2`、`tree_digest` 一致、续跑 cons 收到 `[0,1,2]` | 只恢复 body.state（旧行为）→ `pending=0`，在途事件丢失 |
| 8 | `test_legacy_snapshot_without_bus_key_is_skipped_silently` | 旧快照 `restore()` 不报错、返回 keys 不含 `$bus` | 旧快照恢复后 `pending=0`（旧行为）；新格式 `pending=2`；两者可区分 |
| 9 | `test_e6_reference_identity_does_not_survive_snapshot_boundary` | 同轮 fan-out `c1.seen[0] is c2.seen[0]` → True | 跨快照 `is=False`、`==True`（如实钉死） |
| 10 | `test_fanout_shares_the_same_event_object` | 两订阅者同一对象 | 不是「等值拷贝」 |
| 11 | `test_accounting_identity_holds_across_drain` | push 后 / drain 后恒等式都成立 | 旧口径 `sent+blocked+dropped` 在 drain 后 = 6 ≠ 5 |
| 12 | `test_pending_block_is_bounded` | cap=4 推 10000：`pending=4`、在途 8 ≤ 2·cap、`overflow=9992`、恒等式成立 | drop 同场景：`pending=0 queued=4 dropped=9996 overflow=0` |
| 13 | `test_subscriptions_survive_snapshot_restore` | `restore_state()` 后 `subscribers('s')==['bodyA']`，事件能投出 | 不恢复订阅表 → `subscribers('s')==[]`（旧行为的空洞） |

运行：`pytest v2/tests/test_backpressure_s9.py -q` → **13 passed in 0.48s**（exit 0）。

---

## 8. 关键实测：生产配置下背压**不可达**

用真实 `spawn()` 跑 8 步 × 4 轮（`probe_capacity.py`）：

```
streams declared: 18
streams that ever hit backpressure: 0/18
total dropped: 0
total queued at end: 1
```

各流 `sent` 最大值：`dashboard.frames 45`、`engine.to_bus 44`、`pool.signals 29`，
而最小相关容量是 16 / 64 / 256。→ **没有任何一条流接近容量**。

**配置实测（`spawn()` 返回的 `config` + `engine.bus`）**：

```
streams 18        block 15 / drop 3        最小 capacity 16
bodies 14         subscribe 条目 28
28/28 条目都写了 backpressure，且 28/28 与流契约一致 → 冲突 0、缺失 0
pendingCapacity 显式声明：0/18（全部走缺省 = capacity）
```

→ 补丁的 fail-closed 校验对现有配置**零触发**（不会拒绝任何现有订阅）；
同时 `pendingCapacity` 这个新字段**没有任何流声明过**，有界性只靠代码缺省值。

**结论（必须如实写）**：在当前生产配置下，背压机制**永远不会被触发**，
`block` 与 `drop` 的差异**只在单元测试的小容量场景下才可观测**。
本补丁让机制**正确**（不再静默丢件、计数真实、有界、可快照），
但**没有**让它在生产里**被触发**。若要真正验证端到端背压，需要一条容量足够小的流
（或压力注入），这属于配置/场景设计，不在本补丁范围。

---

## 9. 未闭合缺口（不计入 S9 通过）

1. **`pendingCapacity` 未进入任何流契约**：18 条流全部走缺省（= capacity），显式声明 0/18。
   有界性靠代码缺省值成立，**配置层口径未定**（对应 §6 A-1）。
2. **`test_subscribe_backpressure_is_not_wired_into_engine` 有两层失效**，未改：
   L825（接口层）与 L864（`block.dropped==0`，现为 2）——后者被前者掩盖（对应 §6 A-5）。
3. **`audit2-v2-selfcheck.py` C6 项**因 docstring 改写而失效，未修（evidence 脚本，非 pytest）。
4. **`seal.lock.json` 未更新**：补丁改了 `engine/bus.py` 与 `engine/engine.py`，
   其 sha256 与锁里记录的 `ae21f1bc…` / `024d6ce5…` 不再匹配。
   按约束我**未**重封（造锁）、未改任何锁文件。**是否重封属待完成动作（造锁），不写作「需人裁决」**。
   另注：工作区当前 `engine/timer.py` 的 sha256（`86ea90e3…`）与锁里的
   `8fdc706a…` **本来就不一致**（会话开始前已漂移，非本轮造成）。
5. **背压在生产的可达性为 0**（§8）——机制正确但未被触发。
6. **block 溢出即丢件**：`pending_block` 满时拒绝投递并记 `dropped`/`overflow`。
   这是「有界优先于不丢件」的取舍，与 E7 的关系待定口径（§6 A-3）。

---

## 10. 工作区无写入的证明

- 任务开始（15:18:06）抓了 BEFORE 快照：`out\git-status-BEFORE.txt`、`out\git-head-BEFORE.txt`。
- 结束时重抓：`git status --porcelain` 与 BEFORE **不同**，差异是 9 个新增的
  `v2/evidence/audit/{t28-*,shot_stage2*,s27-*,r27*}.py` 文件 —— 它们是**另一个并行代理**
  的审计产物（mtime 15:19–15:40，与我的会话重叠），**不是我写的**。
  我这一轮从未对工作区执行过任何写操作（只用了 `Get-Content`/`read`/`glob`/`grep`/`git status`/`pytest` 只读运行）。
- 更强证据：补丁 `a` 侧记录的 blob hash 与**工作区当前文件**逐一比对，全部一致，
  且工作区文件 mtime 全部早于 15:18:06：

```
v2/engine/bus.py      工作区 blob=a7a1dc3  补丁a侧=a7a1dc3  一致=True  mtime=2026-12-13 12:25:59
v2/engine/engine.py   工作区 blob=e5cf83a  补丁a侧=e5cf83a  一致=True  mtime=2026-12-13 14:46:49
v2/runtime/spawn.py   工作区 blob=2799aac  补丁a侧=2799aac  一致=True  mtime=2026-12-14 09:04:05
v2/tests/test_backpressure_s9.py  工作区不存在（新文件，符合预期）
```

- HEAD 未变：`84d8786d6f71187d2a5e7789d5ea62717f2774e0`（BEFORE == AFTER）。
- 所有产物都在 `D:\Temp\s9-a2-sandbox\`（含 `out\`）。

---

## 11. 一句话回给 lead

**S9 路径 A2：机制在沙箱里跑通（13 条新测试全绿、全量 451 passed / 5 failed、3 条字节回归全绿、
engine 332→428、loc 六项全 OK），三条硬缺陷已修（恒等式改 `pending` 口径并跨 drain 断言、
`pending_block` 加上限 `pendingCapacity` 缺省=capacity、`restore_state` 恢复订阅表）——
但按你的要求仍不宣称通过：缺口是「`pendingCapacity` 未进契约（显式声明 0/18）」
+「I14 的 Q_s 口径未裁决」+「block 溢出即丢件是否合 E7 未裁决」+「seal 锁未重封（按约束未动）」，
且**背压在生产配置下可达性为 0**（0/18 条流触及）。另发现钉住测试第二处失效
（L864 `block.dropped==0` 现为 2），需与 A-5 一并裁决。**
