# 阶段 2 · 删除检验报告（T2-5）

- 交付人：subagent `stage2-delete`
- 交付日期：2026-12-15
- 交付物：`v2/tests/test_stage2_delete.py`（11 个测试函数，其中 D1–D8 为 8 项删除检验）
- 本文所有数字与输出均为本机实跑，命令与原始输出附在第 4 节

---

## 1. 溯源与推导边界（必须先读这一节）

### 1.1 文档只给了数量 8，未定义具体内容

**结论：`docs/` 全库没有任何一处列出「删除检验 8 项」分别是哪 8 项。**

唯一给出数量的是 T2-5 的验收列，逐字抄录（`docs/deepseek_txt_20261211_dccfef.txt` L199）：

```
│ T2-5 │ 删除检验                  │ 删除检验报告         │ 8 项通过      │
```

这一行只有数量 `8 项`，**没有列出这 8 项的内容**。

### 1.2 唯一可枚举的源文本（逐字抄录，非转述）

| 出处 | 行号 | 逐字原文 |
|---|---|---|
| `docs/deepseek_txt_20261211_dccfef.txt` | L77 | `R8  删除检验：删任一顶层统一体/产出者/展开态子体，其他仍运行。` |
| 同上 | L176 | `S11 跨统一体只能事件流：删除检验` |
| 同上 | L190 | `SC8  删除检验：删视图/删延迟/删池，其余仍编译运行` |
| 同上 | L206 | `删除检验通过；引擎零改动；元统一体 diff=0（新增 6 统一体未改它）。` |
| `v2/docs/2-约束总表.md` | L149 | `\| T6 \| 删除检验：删任一顶层统一体/产出者/展开态池统一体，其他仍编译运行 \|` |
| 同上 | L166 | `\| C1 \| **完成 = 六件事**：... ⑥ 删掉它别的还能跑 \|` |

旁证（用于把「视图/延迟/池」映射到本仓库实际统一体），同文件逐字：

| 行号 | 原文 |
|---|---|
| L160 | `3. signal_pool：池角色复合（覆盖：内聚子体、生命周期、PoolCommand/PoolEvent、折叠展开）` |
| L161 | `4. delay_feedback：延迟统一体（覆盖：反馈环打断、定时驱动出队）` |
| L163 | `6. dashboard_view：视图统一体（覆盖：多流订阅、跨统一体事件流、UI 包可跑）` |

### 1.3 已搜过、确认没有 8 项清单的位置

对 `docs/` 全库检索「删除检验」/「8 项」：

| 文件 | 行号 | 内容性质 |
|---|---|---|
| `docs/deepseek_txt_20261211_dccfef.txt` | L77 / L176 / L190 / L199 / L206 / L376 | 即 1.2 节所列，**无 8 项清单** |
| `docs/deepseek_txt_20261212_379502.txt` | L236–250 | 删除空间规则 D1'–D5'（5 条规则，**不是 8 项清单**） |
| `docs/deepseek_text_20261107_8121c1.txt` | L1103 / L1165 / L1385 | N-16，一句话约束 |
| `docs/deepseek_txt_20261109_549a15.txt` | L803 | E16，一句话约束 |
| `docs/deepseek_txt_20261122_72340c.txt` | L207 | 提及，无枚举 |
| `docs/deepseek_txt_20261209_549a15.txt` | L316 | 提及，无枚举 |
| `docs/deepseek_txt_20261123_8c4c78.txt` | L320 | 提及，无枚举 |
| `docs/deepseek_txt_20261211_e6f37a.txt` | L248 / L301 / L398 / L522 | 提及，无枚举 |

⚠ **易混点**：`docs/deepseek_txt_20261211_e6f37a.txt` L359 确实出现过「8 项」，但那是 **I1–I8**，
与删除检验无关，**不可混用**。

### 1.4 本报告的 8 项是怎么来的

> **文档只给了数量 8，未定义具体内容，本报告的 8 项是依据 R8（L77）/ S11（L176）/ SC8（L190）推导而来。**

推导规则：R8 给出**3 个删除对象类别**（顶层统一体 / 产出者 / 展开态子体），
SC8 给出**3 个点名对象**（视图 / 延迟 / 池）。两者合并去重，落到本仓库实际配置上，共 8 项。

| 项 | 删除对象 | 类别（R8） | 出处条目 | 推导 / 映射说明 |
|---|---|---|---|---|
| D1 | `term.display` | 顶层统一体 | SC8「删视图」L190 + R8 L77 | **映射**：本仓库无 `dashboard_view`，视图职责由 `term.display`（role=显示角色）承担 |
| D2 | `delay_feedback` | 顶层统一体 | SC8「删延迟」L190 + L161 + R8 L77 | 直接对应 |
| D3 | `signal_pool` | 顶层统一体 | SC8「删池」L190 + L160 + R8 L77 | 直接对应（主配置折叠态 F31） |
| D4 | `src.bars` | 产出者 | R8 L77 | `market.bars` 的唯一产出者 |
| D5 | `meta.self` | 产出者 | R8 L77 | `meta.render.frames` 的唯一产出者（删的是配置线里它的形态，**不是删元统一体本身**，A5 不允许） |
| D6 | `pool.drain` | 展开态子体 | R8 L77 / T6 L149 | **在展开态线 `v2/config-unfolded/` 上删顶层统一体**（见 §1.5-2 与 §3） |
| D7 | `pool.command.feed` | 展开态子体 | R8 L77 / T6 L149 | 同上，两个展开态子体各测一遍 |
| D8 | `delta.gen` + `materializer` + `materializer.record` | 整条链 | C1 ⑥`2-约束总表.md` L166 + R8 L77 | **推导扩展**，ST2 原文无直接对应条目，见 §1.5-3 |

### 1.5 推导边界（必须如实记录，不掩饰）

以下三处是本报告**无法从原文唯一确定**、由我做出判断的地方，逐条列出，并给出**计数表**。

**计数表（原文直接对应 vs 约束总表推导）**：

| 口径 | 数量 | 项 |
|---|---|---|
| **ST2 原文直接对应** | **7 项** | D1–D7（D1 为 SC8→`term.display` 的映射，但条目落在 ST2 SC8 L190 上） |
| **约束总表推导** | **1 项** | D8（条目号只能指到 `2-约束总表.md` L166 C1 ⑥，指不到 ST2 的任何 T2-x 子项） |
| **合计** | **8 项** | D1–D8 |

即：**8 项中，原文直接对应 7 项、约束总表推导 1 项。**

**若审核人要求 8 项全部落在 ST2 原文**，还差 **1 项**，且缺的是 D8 的位置：
ST2 里没有任何 T2-x 子项与「删整条链」对应，要全落原文只能从 ST2 已点名的对象里
再换一个（候选见 §1.6，但本报告不自行替换，等验收方指定）。

三处判断逐条：

1. **D1 的「视图」是映射，不是原文。** SC8 写的是 `dashboard_view`（L163）。
   注：`dashboard_view` 现已落地为 `v2/config/bodies/dashboard_view/body.yaml`（主配置实测 14 体），
   但本报告 D1 落地的是 **`term.display`（role=显示角色）** —— 依据是 SC8「删视图」的语义落点，
   属**映射**而非原文。若验收方认为应改删 `dashboard_view`，D1 需重新指定。

2. **D6/D7 的「展开态子体」——本报告已按字面语义在展开态线上补做。** R8（L77）写「展开态子体」，
   约束总表 T6（L149）写「展开态**池**统一体」。展开态配置 `v2/config-unfolded/`（README.md 第 15–17 行）
   把折叠态 `signal_pool`（F31）的两个内聚子体**提升为顶层统一体**：`pool.drain`(F28)、
   `pool.command.feed`(F30)，三者经事件流连接。**D6/D7 的正式口径就在这一展开态线上做**，
   删的确实是提升后的顶层统一体 —— 这才是 R8「展开态子体」的字面语义。
   同时保留折叠态对照测试（`test_d6f_...`/`test_d7f_...`），测的是「删内聚子体」这一另一条代码路径，
   **不冒充 D6/D7**。两者语义不同，不互相替代（实测见 §3.1）。
   **该边界已补实，不再是缺口。**

3. **D8 是推导扩展，ST2 原文没有这一项。** 它来自约束总表 C1 ⑥（L166）「删掉它别的还能跑」
   与 R8 的合取，删除规模是「整条链」而非「一个体」。
   **这一项的条目号只能指到 C1 ⑥，指不到 ST2 的任何 T2-x 子项。**
   下一步：若验收方要求 8 项全部落在 ST2 原文上，D8 需替换（还差 1 项，见计数表）。

**关于凑不满**：R8 的 3 类 + SC8 的 3 个点名对象，去重后确实可以凑出 8 个互不重复的删除对象
（见 1.4 表），所以本报告没有「硬凑」到无关对象上；上列第 1、3 处判断仍需验收方确认，
**其中 D8 严格来说不是 ST2 原文条目**。

### 1.7 D6–D8 重新定界（本次补缺后）

| 项 | 对应 R8 的类别 | 原文直接对应 / 约束总表推导 | 本次定界结论 |
|---|---|---|---|
| **D6** | 展开态子体 | **原文直接对应**（R8 L77「展开态子体」；T6 L149「展开态池统一体」） | 已补实：**正式口径在展开态线 `v2/config-unfolded/` 删顶层统一体 `pool.drain`**（F28 纯汇）。折叠态版本降级为补充对照（`test_d6f_...`），不冒充 |
| **D7** | 展开态子体 | **原文直接对应**（同上） | 已补实：**正式口径在展开态线删顶层统一体 `pool.command.feed`**（F30，含定时器与回吐自环）。折叠态版本降级为补充对照（`test_d7f_...`），不冒充 |
| **D8** | 整条链（非 R8 三类的单个体） | **约束总表推导**（条目号只指到 C1 ⑥ L166，ST2 无对应） | 保留为推导项并明确标注；若要求 8 项全落 ST2 原文，**还差 1 项**（见 §1.5 计数表） |

D6/D7 与 R8「展开态子体」的语义差距**已消除**：展开态线上 `pool.drain` / `pool.command.feed`
是**被提升为顶层的统一体**，删它们就是删展开态子体本身。折叠态对照只用于覆盖「删内聚子体」
这一不同代码路径，不计入 D6/D7 的正式证据。

### 1.6 未采用、也不建议采用的凑数方案（说明为什么不凑）

- **不删引擎**（`v2/engine/`）：违反 A5 / 约束总表 L2，引擎是常数。
- **不删元统一体**：违反 A5，且 T2-5 的退出条件 L206 明确要求「元统一体 diff=0」。
- **不删种子**：违反 L2（手写核心只有引擎 + 元统一体）。
- **不把 `v2/tools/evidence.py` L94–105 已有的逐体删除（5/5 全绿）重复算 8 项**：那是阶段 1 的口径，
  T2-5 是阶段 2 的新增口径，重复计数等于虚报。

---

## 2. 每一项检验什么（判定标准）

判定 = R8「其他仍运行」+ SC8「其余仍编译运行」。每一项必须**同时**满足四条：

| 代号 | 断言 | 实现位置 |
|---|---|---|
| (a) 编译 | 删掉该对象后其余过阵法 + 色身：`pipeline.check(...)["ok"]` 为真，且报告里**不出现 R14**（R14 = 订阅的流既无产出者也非引擎外部生产者，即某体被"卡住"） | `assert_still_compiles_and_runs` |
| (b) 算子可解析 | 其余每个统一体的 `fn` 都在 `operators.RESOURCE_SCHEMAS` 里且能被 `factory(fn, params)` 构造出可调用对象 | 同上 |
| (c) 运行 | 用**剩下的**统一体真的装出引擎并推进 12 拍 × 4 轮 = 48 步：`loop_count == 48`，不抛异常，且**至少一条事件投递成功**（空转不算运行） | 同上 |
| (d) 反向鉴别 | 同一份配置**不删**时也必须 ok，且各体的实际计数作为对照基线；**被删对象的所有出边必须彻底消失** | 同上 |

关于 (b)：这是补 `v2/cli.py check` 的**已知盲区**——
`check` 不导入算子模块，配置引用了不存在的算子也能过 check，直到运行时才炸
（记录在 `v2/evidence/stage2/GATE-STATUS.md`）。本文件显式补上这一层。

### 2.1 主配置未被改动

全部删除操作都在 `copy.deepcopy` 出的**副本**上做（`base_config()`），
`v2/config` 全程只读。有专门测试 `test_main_config_untouched_by_this_file` 守这条：
跑完后主配置仍是 **14 个统一体**（`dashboard_view` 已落地）且 `check` 通过。

### 2.2 装配路径复用而非另写

`assemble_and_run()` 不使用 `spawn()`（spawn 固定读主配置目录，无法表达"删掉某个体之后"），
但它**复用了全部真实组件**：`build_engine` / `gate` / `assemble` / `Resolver` / `ResourceLoader` /
`MetaBody` / `TerminalBody` / `BusinessInstance`，装配顺序与 `spawn.py` L67–124 一致
（先过结界 → 再 assemble → 再实例化），并按其余阶段测试的惯例
（`test_stage1_vertical.py` L39、`test_stage2_delay_feedback.py` L38、`cli.py` L128）
在装配后下发一次 `meta.config.changes` 事件。

**展开态删除（D6/D7 正式口径）走同一套装配**：`unfolded_config()` 用
`load_config(v2/config-unfolded)` 独立加载展开态线（4 体），`unfolded_baseline()` 做基线对照，
删除用同一批 `assemble_and_run` / `assert_still_compiles_and_runs`，
**没有为展开态另写一套运行逻辑**，只有配置来源不同。

### 2.3 交付纪律自检

`test_no_skip_or_xfail_markers_in_this_file` 用 AST 逐函数核对：
本文件不含 `skip` / `xfail` / `pytest.mark.skip`，且每个 `test_*` 函数都有断言（不是空断言）。

---

## 3. 逐项实现与实测数值

基线（不删任何体，12 拍 × 4 轮）实测，来自 `v2/evidence/stage2/_probe_baseline.py`：

```
calc.ma20            {'in': 12, 'out': 0}     ← 20 根窗口 12 拍凑不满，基线本就是 0 out
delay_feedback       {'in': 76, 'out': 8}
delta.gen            {'in': 66, 'out': 12}
exec.order           {'in': 10, 'out': 10}
factor.perf          {'in': 10, 'out': 10}
materializer         {'in': 12, 'out': 12}
materializer.record  {'in': 12, 'out': 0}
meta.self            None                      ← 常驻体由编排层注册
signal_pool          {'in': 78, 'out': 72}
sink.factor          None                      ← 同上
src.bars             {'in': 66, 'out': 12}
src.signal           {'in': 74, 'out': 10}
term.display         None                      ← 同上
deliveries: 146
```

> 凡「某体仍须产出」的断言一律**对照上述基线**，不拿主观期望当标准。
> 这一条是必要的：最初我按直觉写了「删视图后 calc.ma20 仍须产出」，
> 实测基线里 `calc.ma20` 的 out 本来就是 0（窗口未满），该断言会误判实现有错。

| 项 | 删除对象 | 关键实测断言 |
|---|---|---|
| **D1** | `term.display` | 视图是纯汇，删掉后业务边**逐条等于基线**（`business == baseline_business`）；引擎 48 步全跑，146 条业务投递不受影响 |
| **D2** | `delay_feedback` | `('delay_feedback','feedback.signal')` 边彻底消失（基线 8 条）；环上其余三段 `src.signal`/`exec.order`/`factor.perf` 的 **out 与基线完全一致**；`src.signal` 的 in 显著少于基线（不再收到回吐）——反馈环被正确打断且无死锁 |
| **D3** | `signal_pool` | 两子体 `pool.command.feed`/`pool.drain` 随父体一起消失（已断言不在剩余集合内）；`src.bars` 的 out 与基线一致；`calc.ma20` 的 in 与基线一致（仍按同样条数消费 `market.bars`）；`signal_pool` 的投递全部消失（基线 `pool.signals` 49 条 + `pool.signals.drain` 23 条） |
| **D4** | `src.bars` | `market.bars` 的**所有订阅者**（由引擎订阅表实测为 `['calc.ma20','signal_pool']`）中，只订阅 `market.bars` 的 `calc.ma20` 的 in 归零；`market.bars` 整条流零投递；引擎 48 步不卡死；不依赖行情源的 `delta.gen`/`materializer`/`src.signal`/`exec.order` 的 out 与基线一致 |
| **D5** | `meta.self` | 基线里 `meta.self` 出边实测存在（`meta.render.frames` 1 条、`meta.bodies.generated` 1 条），删后彻底消失；`term.display` **仍在引擎里**但 `state["frames"]==0`、`state["generated"]==[]`（渲染帧与装配结果双双断供，视图走默认分支存活）；8 个业务体的 **out 与基线逐条一致** |
| **D6** | `pool.drain` | **展开态线正式口径**：删顶层统一体 `pool.drain`；实测删后 `check ok=true`、`rules=[]`、48 步、`('pool.drain','pool.signals.drain')` 出边彻底消失，其余三体 out 与基线逐条一致（见 §3.1）。折叠态对照见 §3.2 |
| **D7** | `pool.command.feed` | **展开态线正式口径**：删顶层统一体 `pool.command.feed`；实测删后 `check ok=true`、`rules=[]`、48 步、其余四边原样在、其余三体 out 与基线逐条一致（见 §3.1）。折叠态对照见 §3.2 |
| **D8** | `delta.gen`+`materializer`+`materializer.record` | 三个体全部不在引擎里；它们的投递全部消失；主链 6 个体的 **out 与基线逐条一致**；`('src.signal','factor.signal')` 反馈环仍在 |

### 3.1 D6/D7 展开态删除的实测（正式口径）

展开态基线（不删，12 拍 × 4 轮），来自 `v2/evidence/stage2/_probe_unfolded_run.py`：

```
check ok: True rules: []
loop_count = 48
  pool.command.feed      counters={'in': 36, 'out': 0}
  pool.drain             counters={'in': 49, 'out': 49}
  signal_pool            counters={'in': 48, 'out': 72}
  src.bars               counters={'in': 36, 'out': 12}
  edges = {('src.bars','market.bars'): 12, ('signal_pool','pool.signals'): 49,
           ('signal_pool','pool.signals.drain'): 23, ('pool.drain','pool.signals.drain'): 49}
```

**删 `pool.drain`**（`_probe_unfolded_delete.py` 实测）：

```
=== delete pool.drain ===
  remaining bodies: ['pool.command.feed', 'signal_pool', 'src.bars']
  check ok: True
  rules: []
  formation problems: []
  body_form_problems: []
  loop_count: 48 deliveries: 84
  pool.command.feed      counters={'in': 36, 'out': 0}
  signal_pool            counters={'in': 48, 'out': 72}
  src.bars               counters={'in': 36, 'out': 12}
  edges = {('src.bars','market.bars'): 12, ('signal_pool','pool.signals'): 49,
           ('signal_pool','pool.signals.drain'): 23}
```

解读：删后**其余体仍编译运行**（check ok、rules 空、48 步不卡死、84 条投递）；
`('pool.drain','pool.signals.drain')` 出边彻底消失；`signal_pool`/`src.bars`/`pool.command.feed`
的 **out 与基线逐条一致**（72 / 12 / 0）。`in` 未逐条比，因为删一个定时器会改变
`engine.to_bus` 的投递量（见 §3.3）。

**删 `pool.command.feed`**（实测）：

```
=== delete pool.command.feed ===
  remaining bodies: ['pool.drain', 'signal_pool', 'src.bars']
  check ok: True
  rules: []
  formation problems: []
  body_form_problems: []
  loop_count: 48 deliveries: 133
  pool.drain             counters={'in': 49, 'out': 49}
  signal_pool            counters={'in': 36, 'out': 72}
  src.bars               counters={'in': 24, 'out': 12}
  edges = {('src.bars','market.bars'): 12, ('signal_pool','pool.signals'): 49,
           ('signal_pool','pool.signals.drain'): 23, ('pool.drain','pool.signals.drain'): 49}
```

解读：删后**其余体仍编译运行**；`pool.command.feed` 在基线里 `out=0`（其回吐自环命令在基线
从未被消费触发），所以这项的关键证据是**其余四边一条不少 + 其余三体 out 与基线逐条一致**
（72 / 49 / 12），而不是"出边消失"。`signal_pool`/`src.bars` 的 `in` 下降（48→36、36→24）
是删定时器导致的 `engine.to_bus` 投递量变化，不是产出受影响。

### 3.2 D6/D7 折叠态对照（补充，不冒充正式口径）

折叠态（主配置 `signal_pool` F31，子体为内聚子体、不单独注册进引擎）的删除实测：
删 `pool.drain` 后父体 `children` 只剩 `['pool.command.feed']`，父体 `in`/`out` **与基线完全一致**
（78 / 72）；删 `pool.command.feed` 后父体 `children` 只剩 `['pool.drain']`，父体 `out` 与基线一致。
这是「删内聚子体」的另一条代码路径，与展开态的「删顶层统一体」语义不同，
**两者不互相替代**，本报告如实标注为补充对照。

### 3.3 一项刻意区分的细节（防止误判）

`engine.counters` 在 `v2/engine/engine.py` L66 是 `setdefault` **懒建键**的——
一个从未收到过事件的体在 `counters` 里**根本不存在**。
所以「上游被删光后查不到该体的计数」是正确表现，不是缺陷。
测试里用 `counters_of()` 把「不存在」规范成 `{'in':0,'out':0}`，
`D4` 的 `calc.ma20` 与 `D5` 的 `term.display` 都依赖这一点。

此外 `in` 计数在对某些项**不该等于基线**（被删对象不再回吐 `engine.to_bus` 等），
所以 D5 与 D8 的对照只比 `out`（产出），「出边消失」另由 `deleted_edges` 断言覆盖。这两点都在测试注释里写明了理由。

---

## 4. 验收命令与原始输出（逐字粘贴）

### 4.1 `python v2/cli.py check`

```
{
  "ok": true,
  "rules": [],
  "forms": {
    "calc.ma20": "F28",
    "dashboard_view": "F28",
    "delay_feedback": "F30",
    "delta.gen": "F30",
    "exec.order": "F28",
    "factor.perf": "F28",
    "materializer": "F28",
    "materializer.record": "F24",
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
exit=0
```

### 4.2 `python v2/cli.py verify`

```
{"ok": true, "mismatches": []}
exit=0
```

### 4.3 `python -m pytest v2/tests/test_stage2_delete.py -q`

```
.............                                                            [100%]
13 passed in 15.22s
```

（13 = D1–D8 正式 8 项 + 2 项折叠态补充对照 D6f/D7f + 3 项纪律自检）

### 4.4 `python -m pytest v2/tests -q`

```
........................................................................ [ 72%]
........................................................................ [ 90%]
.......................................                                  [100%]
399 passed in 106.67s (0:01:46)
```

（399 含本文件的 13 项；其余为各阶段既有测试。）

### 4.5 `python v2/tools/loc.py`

```
  OK  engine       332 行  常数(无死数)      引擎：行数为常数（不设死数，只要求不随业务增长）
  OK  meta         597 行  ≤660         元统一体 ≤660 行
  OK  seed         157 行  ≤800         种子核心 ≤800 行
  OK  formation    210 行  ≤300         阵法校验器 ≤300 行
  OK  body_form    104 行  ≤200         色身派生器 ≤200 行
  OK  stub          27 行  ≤100         最小元测试桩 ≤100 行
exit=0
```

**引擎 332 行，与交付前一致（零改动）。**

---

## 5. 约束遵守情况

| 约束 | 状态 | 证据 |
|---|---|---|
| 引擎 `v2/engine/` 零改动 | ✅ | `git diff -- v2/engine` 空；`loc.py` engine 332 行不变 |
| 元统一体 `v2/meta/` 零写操作 | ✅ | `git diff -- v2/meta` 空。`git diff --cached` 显示 canvas.py + meta_body.py 共 248 行改动，**为先前既有、非本次产生**，与 GATE-STATUS 记录一致 |
| 未动 `v2/locks/`、`v2/core/protocol.py`、`v2/tools/verify_staged.py` | ✅ | 本次新增文件仅 `v2/tests/test_stage2_delete.py` 与 `v2/evidence/stage2/` 下的探针/本报告 |
| 未手改任何 `*.generated.txt` | ✅ | 该目录文件由 `pipeline.py` L71–74 的 `generate()` 在跑 `check`/`verify` 时自动重写，非人工编辑 |
| 未改 `v2/resources/operators.py` | ✅ | `git diff -- v2/resources/operators.py` 的 888 行新增全部是先前既有的阶段 2 算子（池/延迟环/物化器），本次只读取、未写入 |
| 不动主配置 | ✅ | 全程 `copy.deepcopy` 副本操作，由 `test_main_config_untouched_by_this_file` 守护 |
| 无 skip / xfail / 空断言 | ✅ | 由 `test_no_skip_or_xfail_markers_in_this_file` 用 AST 核对 |

### 5.1 本次新增/修改的文件

- `v2/tests/test_stage2_delete.py`（新增，交付物；本次补缺：D6/D7 改为展开态正式口径，新增 `test_d6f_...`/`test_d7f_...` 折叠态补充对照）
- `v2/evidence/stage2/REPORT-delete.md`（新增，本文件；本次补缺：§1.5 加计数表、§1.7 加重新定界、§3.1 加展开态实测）
- `v2/evidence/stage2/_probe_topology.py`（新增，只读探针：配置拓扑）
- `v2/evidence/stage2/_probe_baseline.py`（新增，只读探针：主配置基线计数）
- `v2/evidence/stage2/_probe_frames.py`（新增，只读探针：渲染帧链路）
- `v2/evidence/stage2/_probe_unfolded_baseline.py`（新增，只读探针：展开态配置结构与编译）
- `v2/evidence/stage2/_probe_unfolded_run.py`（新增，只读探针：展开态基线运行）
- `v2/evidence/stage2/_probe_unfolded_delete.py`（新增，只读探针：展开态删子体实测）

四个 `_probe_*.py`（展开态三个）只读取配置与运行结果，不写任何被保护目录，供复核第 3 节数字用。

---

## 6. 遗留与待确认（交由 lead 处置）

1. **8 项的定义权不在文档。** 如 §1.5 所述，**D1 是映射**（SC8 的 `dashboard_view` 落到
   `term.display`，虽 `dashboard_view` 现已落地但 D1 仍按显示角色语义选了 `term.display`）、
   **D8 是约束总表推导**（条目号只指到 C1 ⑥，指不到 ST2 任何 T2-x 子项）。
   这两处需要验收方确认或改判，我不能自行宣称「与文档逐字一致」。
2. **展开态删除检验已补实，不再是缺口。** D6/D7 的正式口径已在 `v2/config-unfolded/`
   上完成（删顶层统一体 `pool.drain` / `pool.command.feed`），折叠态版本降为补充对照，
   见 §1.7 与 §3.1 实测。此项**已覆盖，不虚报**。
3. **若审核人要求 8 项全部落在 ST2 原文**：还差 1 项（D8 的位置），见 §1.5 计数表。
   本报告不自行替换 D8，等验收方指定候选。
4. **`v2/tools/evidence.py` L94–105 的 5 项逐体删除是阶段 1 口径**，
   本报告 §1.6 已说明为何不将其重复计入 T2-5 的 8 项。
