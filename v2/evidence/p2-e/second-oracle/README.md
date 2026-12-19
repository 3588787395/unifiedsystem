# P2-e · 第二语义 oracle（独立于作者 lead）

- 产出方：**导师子代理 `mentor-agent:o_000bLRTX9Lw`**（非变更作者 `lead`；按 `v2/specs/mentor-led-iteration.md` 的独立审批/复核角色执行）
- 日期：2026-12-19　HEAD：`dfd3a29`（R24）
- 目的：回应 VERDICT-60 对 P2-e 的批评——`independent_oracle.py` 的黄金哈希来自当前实现输出，只证字节稳定、不证语义正确。本目录给出一份**只从设计文档 + `config/bodies/*/body.yaml` 行为规格推导**的第二语义 oracle，并在**独立子进程**里与当前生成体的实际输出逐事件对照。

## 1. 独立性声明（硬约束）

`second_oracle.py`（期望推导）**不 import / 不读取**以下任何来源：

- `v2/resources/operators.py`（legacy 实现）
- `v2/artifacts/*.generated.py`（生成物）
- `v2/meta/codegen.py`、`v2/resources/codegen_templates.py`（生成器）
- `v2/evidence/audit/T2-8-handwritten-vs-generated.json`
- `v2/evidence/p2-e/golden-vectors.json`、`v2/evidence/p2-e/independent-oracle.json`（R24 旧 oracle 产物）

`second_oracle.py` 实际只 import：`json / math / pathlib / yaml` 与同目录 `t28_sequence.py`（输入序列）。
只读来源：`v2/config/bodies/*/body.yaml`（behavior 规格与注释）、`v2/config/streams/*.yaml` 注释、`docs/` 设计文档（经 v12.0 `deepseek_txt_20261211_dccfef.txt` 语义）、`v2/tools/t28_behavior_compare.py::_event` 的**输入**序列。

受试体（system under test）由 `subject_runner.py` 在**独立子进程**（`PYTHONHASHSEED=1` 与 `7` 两次）加载 `v2/artifacts/<id>.generated.py` 执行；它只记录实际 state/outputs，不参与期望推导与判分。

## 2. 文件与复现

| 文件 | 作用 |
|---|---|
| `t28_sequence.py` | 输入序列（纯输入）：复刻 T2-8 的 12 拍定时 + 30 条业务事件；另含补充场景 B（delay_feedback 出队延迟、signal_pool 入池时钟） |
| `second_oracle.py` | **纯 oracle**：读 body.yaml + 文档语义 → `expected.json`（逐体逐拍期望 + 不确定项 + 文档依据 + 文档推导黄金向量） |
| `subject_runner.py` | **受试执行器**：独立子进程加载当前生成体跑同一输入 → `actual_run1.json` / `actual_run2.json` |
| `compare.py` | 比对与裁决：`expected.json` + 两份实测 → `report.json` |
| `sink/sink_run1.jsonl`、`sink/sink_run2.jsonl` | `sink.factor` 写出的 JSONL（确定性字节比对用） |

```bash
cd v2/evidence/p2-e/second-oracle
python3 second_oracle.py
PYTHONHASHSEED=1 python3 subject_runner.py --tag run1 --out actual_run1.json --sink-dir "$PWD/sink"
PYTHONHASHSEED=7 python3 subject_runner.py --tag run2 --out actual_run2.json --sink-dir "$PWD/sink"
python3 compare.py
```

## 3. 判定口径（写在代码里，不按实际输出回填期望）

- **hard 检查**：设计文档/config 规格明确规定的语义 → 不满足记入 `semantic_failures`（语义偏差）。
- **soft 检查**：文档未明写、由字段名/上下文推断的期望 → 不满足只记 `soft_deviations`（观察项，不判错）。
- **文档歧义**：期望按字面/一种读法不匹配，但换成另一种同样符合文档的读法后**逐字段精确吻合** → 记 `ambiguity_findings`，注明两种读法与核对结果，不判语义偏差（也不回写期望值）。
- **结构观察**：`body.yaml state.fields` 声明了某字段但运行时 state 未出现该键（字段按需物化）→ 记 `structural_findings`；额外扩展键记 `state_shape_observation.final_extra`。
- 数值容差 1e-6（信号 value 1e-5，记录 6 位舍入）。

## 4. 逐体结果（T2-8 覆盖 13 体，同输入序列）

| 体 | 推导层 | 裁决 | hard 通过 | soft 观察 | 说明 |
|---|---|---|---|---|---|
| tick_source | invariant_only | **一致** | 49/49 | 0 | 12 拍各 1 条 BarEvent、cursor/emitted 同步、数值有限；**价格公式文档未规定，不作断言** |
| delta.gen | exact | **一致（文档歧义）** | 24/49* | 12 | `delta_at(n)` 公式按 n=0..11 逐字段精确吻合；`n` 起点文档未规定（实现 0-based，seq=0..11，cursor=1..12），oracle 首版按 1-based 差 1 → 歧义；`skipped` 声明未物化 |
| factor_calc | exact | **一致** | 83/83 | 0 | 30 条 BarEvent：前 19 条无输出；第 20 条起每条 `factor.ma20/FactorEvent`，`ma20` 与手算 SMA20 全等（20→101.575、25→101.45、30→101.5）；window/count/last 逐拍一致 |
| src.signal | partial | **一致（文档歧义）** | 93/105* | 0 | 第 1–2 拍无输出、第 3–12 拍各 1 条 SignalEvent（字面「前 arm_at 拍只续订不发射」成立；emitted=10）；但发射载荷 `tick=t-1`、`value=sin(0.9*(t-1))`（6 位舍入）→ tick 基准文档未规定（歧义）。30 条 FeedbackEvent 到达时**零即时输出**、只登记 `pending_feedback`（反馈环打断语义成立） |
| exec.order | invariant_only | **一致（结构观察）** | 60/91* | 0 | 30 条 SignalEvent → 30 条 OrderEvent（stream/kind 正确），`orders` 计数 1..30；仅 `skipped` 声明字段未物化。载荷 qty/side/position 公式文档未规定 → 只记录观察值 |
| factor.perf | invariant_only | **一致（结构观察）** | 62/93* | 0 | 30 条 OrderEvent → 30 条 PerformanceEvent，`perf_id` 1..30、`cum`/`last` 字段存在；仅 `skipped` 未物化。perf 数值公式文档未规定 → 不断言 |
| delay_feedback | partial | **一致（结构观察）** | 73/128* | 0 | 12 拍定时零输出；30 条 PerformanceEvent 全部只入队零即时输出；终态 `enqueued=8、overflow=22、delay_queue=8、dequeued=0、max_depth=8` 与 capacity=8 规格精确一致；`skipped/dequeued/enqueued/overflow/delay_queue` 按需物化（结构观察）。**补充场景 B**：入队→第 1 边界不出队→第 2 边界（delay=2）出队 1 条 FeedbackEvent（perf_id=1、lag=2）→ 队列空，与「入队后第 delay 个定时边界才出队」精确一致 |
| signal_pool | invariant_only | **一致** | 159/159 | 0 | 12 拍空池零入池；30 条 BarEvent 只登记候选（items 恒空、candidates 1..30、tick=12）；输出只在三条声明流上。**补充场景 B**：5 bar → 第 1 拍入池 4（容量 4，候选余 1）→ 停留（stay=3）→ 到期离开 → 最后 1 条候补入池；全程 items≤4，与 SC3 生命周期一致 |
| materializer | exact | **一致** | 152/152 | 0 | 30 条 upsert EntityDelta：每拍 1 条 EntitySnapshot；`store.seq/applied/emitted/skipped/last_seq` 与实体 A 的 `balance=i、qty=2i、last_tag="t"` 逐拍精确一致（快照载荷与 state 双通道核对） |
| materializer.record | partial | **一致（结构观察）** | 61/92* | 0 | 30 条 EntitySnapshot：零产出（汇）；`frames` 为长度 30 的规范 JSON 字节串列表、`written=30`，与「落点就是重新收到的载荷串」一致；仅 `skipped` 未物化 |
| dashboard_view | partial | **偏差（语义）** | 62/93 | 0 | 30 条 FactorEvent → 30 帧 RenderFrame；`frames/seen/skipped=30/30/0`、`ledger["factor.ma20"].count=30`、`pads.ma20.payload`（seq=30,value=130）与 `last_frame` 均一致；**唯一偏差：`pads.*.source` 运行时为空串 `""`，而 body.yaml 注释明确写「每格带 source（产出者 id）」（应为 `factor_calc`）** |
| sink.factor | partial | **一致** | 61/61 | 0 | 零产出；`written=30`；JSONL 文件 30 行、第 i 行含 seq=i 与 value=100+i；两次独立进程字节一致（sha256 `1e9302fe…`） |
| test.runner | exact | **一致** | 121/121 | 29 | 30 条 TestRequest → 30 条 TestResultEvent；逐拍 passed/failed 与累计（requests=30、passed=45、failed=15、last_all_ok=true）与独立手算一致；`results` 存「最近一次请求的检查明细」（非累计），文档未规定 → soft 观察 |

\* hard 数字含「结构观察」的原始失败数（声明字段未物化），已从语义失败中剥离，见 `report.json` 的 `structural_findings`。

**汇总（`report.json.summary`）**：语义一致 12/13（6 个零偏差、6 个一致但带文档歧义/结构观察），语义偏差 1/13（`dashboard_view`）；补充场景 2/2 一致；两次独立进程（`PYTHONHASHSEED=1` vs `7`）13 体 trace 与 sink 文件字节**确定性一致**。

## 5. 偏差（真实偏差，1 项）

- **`dashboard_view` pads.source 未填**：`pads.<格>.source` 恒为 `""`。config 注释要求「每格带 source（产出者 id）」。实际值/seq/ledger/计数都正确，仅来源标识缺失 → 建议在生成体里按订阅流回填 producer id（`factor.ma20 → factor_calc` 等，可在 config 资源里声明映射，不改冻结层）。不影响五个计数与帧内容正确性，但违反已写明的行为规格。

## 6. 文档歧义（不回填期望，不改写实现，交由规范补齐）

1. **delta.gen `n` 起点**：`delta_at(n)` 未规定 n 从 0 还是 1 起算。实现 0-based（seq=0..11，cursor 1..12），oracle 首版 1-based → 公式本身 12/12 精确吻合。
2. **src.signal `tick` 基准**：第 t 拍（t≥3）发射 `payload.tick=t-1`、`value=sin(angle*(t-1))`；oracle 首版按拍号 t。两读法都满足 `value=sin(angle*tick)`，建议 config 注释写明 tick 基准。
3. **exec.order / factor.perf 的 id 基准**：输出载荷 `order_id/ord-0..29`、`perf_id/0..29` 为 0-based，而 state 计数为 1..30；文档未规定 → 观察项。
4. **闭环反馈加权公式**：`gain` 与 `perf / perf_ratio` 的组合方式无数值规定；T2-8 序列中反馈事件在定时之后无后续定时拍 → 闭环数值未断言（仅确认「只登记不即时发射」）。

## 7. 结构观察（非语义偏差，但值得在规范里定口径）

- **声明字段按需物化**：`body.yaml state.fields` 声明 ≠ 运行时 state 恒有该键。未物化字段：`skipped`（delta.gen / exec.order / factor.perf / materializer.record / src.signal / delay_feedback）、`enqueued/dequeued/overflow/delay_queue`（delay_feedback 在未触发前）、`emitted`（src.signal 前 2 拍）。与 dashboard_view 注释「形状是常量」的期待不一致 → 建议统一：要么 state 从初始就带全部声明字段（默认 0/[]/null），要么把 fields 定义为“允许键集合”。
- 额外键：`src.signal.last_base`、`signal_pool` 的 `pending/raise_queue/commands/events/settles/skipped/relayed/children` 不在声明 fields 内。

## 8. 无法仅凭设计文档精确推导的行为体（不确定项，明确标注）

| 行为体 | 不可推导项 | 本 oracle 的处理 |
|---|---|---|
| tick_source | price 公式（base/drift/wave 组合） | 只断言每拍 1 BarEvent + 数值有限 + cursor/emitted；观测首 6 拍 price `[100.0, 101.135267, 102.184088, 103.06953, 103.732651, 104.138979]`（**不是黄金值**，仅记录） |
| exec.order | OrderEvent 载荷与 qty/position 公式 | 只断言 1 SignalEvent→1 OrderEvent 与 orders 计数；观测 qty=5.0、position 每单 +5.0 |
| factor.perf | perf / cum / perf_ratio 公式 | 只断言 1 OrderEvent→1 PerformanceEvent 与 perf_id 计数；观测 perf=3.5/单、cum 末值 105.0 |
| src.signal | 闭环反馈项加权；value 舍入位数 | 不断言闭环数值；value 用 1e-5 容差并记录差值 |
| signal_pool | 一拍入池几条、stay 到期选择规则、`stage_ct` 键名与口径 | 硬断言：入池前 items=0、入池后 items≤capacity、tick 推进；入池数=4 标 soft（实测通过）；补充场景 B 记录了完整生命周期序列 |
| dashboard_view | ledger/pads 内部结构、未收到事件的格如何占位 | 探针按语义搜索（不锁键路径）；占位实测为 `{seen:0, source:"", payload:null}` |
| materializer | 派生量字段集合（注释「total_balance 等」未列全） | 不断言派生量；原始量 store/entities/seq 逐拍精确核对 |
| materializer.record | written 语义、frames 计数 vs 列表 | frames 允许 int==i 或 len==i（实测为长度 i 的规范字节串列表）；written 标 soft |
| test.runner | TestResultEvent 载荷字段名、results 形态 | 别名字段匹配（通过）；results 存最近一次检查明细 → soft 观察 |

## 9. 文档推导黄金向量（不来自任何实现输出）

- `factor_calc` SMA20（price_i=100+(i%7)*0.5）：seq=20 → **101.575**；seq=25 → **101.45**；seq=30 → **101.5**；窗口末 3 值 [102.0,102.5,103.0] / [101.0,101.5,102.0] / [100.0,100.5,101.0]。
- `delta.gen`：`delta_at(0) = (A, upsert, {balance:-3, qty:1, tag:"t0"})`，`delta_at(1) = (B, touch, {4,3,"t1"})`，`delta_at(2) = (C, remove, {11,5,"t2"})` … 周期 3/3/7。
- `test.runner`：30 条 TestRequest → requests=30，passed=45，failed=15，last_all_ok=true（i 为奇数 passed1/failed1，i 为偶数 passed2/failed0）。
- `delay_feedback`：capacity=8 时 30 条绩效入队 → enqueued=8、overflow=22、队列长 8；delay=2 时入队后第 2 个定时边界出队。
- `materializer`：30 次 upsert(+1,+2,"t") → A.balance=30、A.qty=60、A.last_tag="t"。

## 10. 结论

- **独立第二 oracle 对 13 个生成体的语义核对：12/13 一致、1 项真实偏差（dashboard_view pads.source 为空串）、若干文档歧义与 state 形状结构观察；补充场景 2/2 一致；两次独立进程字节确定性一致。**
- 本次核对**证实**：factor_calc（MA20 手算全等）、materializer（delta→snapshot 逐拍精确）、test.runner（TestRequest→TestResultEvent 计数）、sink.factor（JSONL 30 行确定性）、signal_pool（候选→入池→停留→到期→离开）、delay_feedback（第 delay 个边界出队）、delta.gen（delta_at 公式）的语义不像旧 oracle 那样只由实现输出自证，而是与文档推导值吻合。
- 留下的问题分两类：**实现偏差** 1 项（dashboard_view source）→ 需整改；**文档欠规定**（tick_source 价格、exec.order/factor.perf 公式、tick/n 基准、闭环反馈权重、state 形状）→ 需在 config 注释或设计文档中补齐，而不是继续靠比对实现输出自证。

> 本目录只写证据与独立 oracle 代码，未修改任何冻结层代码 / 审批单 / 锁；未伪造审批、签名或运行数据。