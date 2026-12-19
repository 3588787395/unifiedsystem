# 阶段 2「协议全空间」验收审计报告

- 审计对象：统一体系统 `v2/`（工作区 `F:\Downloads\allsystem\unifiedsystem`，HEAD `84d8786`，branch `main`）
- 审计人：lead（主代理）
- 审计时间：2026-12-16（Asia/Shanghai），证据目录 `v2/evidence/stage2/audit-20261216/`
- 审计性质：**只读复核 + 证据补齐**。本轮未修改任何既有文件、未提交、未合并、未重封锁、未改动任何审批状态。
- **修订记录**：v1（2026-12-16，首版）→ **v2（2026-12-16，按 VERDICT-21 两处事实更正 + 新增 §四.B 第 7 项、§四.C 第 0 步）**。v2 仅改文本事实与新增治理项，不改任何判定结论。
- **结论：未验收 / 暂扣。**

> **时效与口径声明（2026-12-18 reviewer 标注，不改下文实测与结论）**：
> 1. **本文件是 2026-12-16 的时点审计**。当前生效总裁决是 `v2/evidence/audit/VERDICT-42-stage2-spec-gate.md`（阶段 2 不通过 / 未验收 / 暂扣）。
> 2. 文中的「待人类决策」是**旧标签**；按 `v2/spec.md` L3–5 与 §10，改读作「待定口径 / 待完成动作（含治理签批）」。**审批与验收是完成后的结论事件，不是开工前置。**
> 3. 文中的「锁红 / 锁绿 / 重封锁」按 `v2/spec.md` §10 读：**造锁**（`lock.py seal`，写锁）与**用锁**（`lock.py` / `status`，只读校验）是两件事；当前实测 `python v2/tools/lock.py status` = **exit 1 / 8 MISMATCH**（含 `engine/timer.py`），`lock.py pending` = exit 0 / 3 项待签署。
> 4. 下文「先解决第 7 项否则第 3 步不可达」「审批 → 重封锁 → 锁转绿」等是**依赖顺序描述**，不是「必须等人点头才能开工」。
> 5. 文中的全量测试数 443 已被 2026-12-18 复核的 **447 passed** 取代。

> 本报告不做「阶段 2 已验收」表述。理由见 §四 与 §五。

---

## 一、口径声明（先定边界，再看数据）

1. **ST2 的退出条件原文**（`docs/deepseek_txt_20261211_dccfef.txt` L205–206，逐字）：

   > 退出条件：15 语义+10 场景全过；6 统一体全部由元统一体生成；
   > 删除检验通过；引擎零改动；元统一体 diff=0（新增 6 统一体未改它）。

   逐字证据：`doc-quotes.txt`。

2. **本轮审计的判定标签只用四个**：`通过` / `未通过` / `未验证` / `待人类决策`。不带程度副词。
   （**2026-12-18 注**：第四枚标签按 `v2/spec.md` L3–5 改读作「待定口径 / 待完成动作」，见文件头口径声明第 2 条。）

3. **「测试全绿」不等于阶段完成。** 全量 443 passed 只说明既有断言全过；它不覆盖本报告 §2.2/§2.5/§2.6/§2.7 列出的缺口，也不构成任何人类审批的替代。

4. **「归因 diff=0」不等于「全局 diff=0」。** 两者口径不同，本报告分开陈述，不混用。

5. 审计仅依据：磁盘实测、`git` 输出、测试原始输出、`docs/` 原文。不采用任何历史报告的自述结论作为证据。

---

## 二、审计矩阵（逐项判定）

### 2.1 32 形态表 / 30 合法 / 2 非法

| 项 | 判定 | 依据（实测） |
|---|---|---|
| 32 形态表与 v21.0 逐字一致 | **部分通过 / 未验证**（VERDICT-22 §六 下调；原记「通过」，此处按审核裁决改） | **通过的部分**：32 行位模式 + 合法性列 32/32 全对、0 差异；位权复现；旧错误位序精确复现 8/32（元验收成立）；`form_table()` 32 行；30 合法全过阵；F00/F16 被拒。**未验证的部分**：「与 v21.0 逐字一致」「三种表示等价已被覆盖」—— 见 §六.3。**缺陷**：名称列与 `fd6d81.txt` L138/L154 不一致 30/32（文档 F00「纯惰性」、F16「纯状态」；实现 `FORM_NAMES` 两者均为「无能力且无 children」；`V21_FORM_TABLE` 无名称列；`v2/tests` 中「纯惰性」「纯状态」各 0 命中）。历史证据 `pytest-forms.txt` 记「68 passed, 7 deselected in 0.33s」exit=0，**但该文件无命令/时间头，`-k` 表达式未留痕**。本轮已补带完整头的重跑（`rerun-pytest-forms-headed.txt`、`rerun-pytest-forms-pinned.txt`）：全量 `v2/tests -q -k form` = **133 passed, 310 deselected**；`v2/tests/test_stage2_fullspace.py -q -k form` = 66/9；`-k bit` = 2/73 |
| 三种表示等价 | **部分通过 / 未验证**（VERDICT-22 §六 下调；原记「通过」） | **证据卫生（VERDICT-20 §三 指出，本轮采纳）**：历史 `pytest-forms.txt` 的「68/7」**不能唯一确定选中集合**。实测 `v2/tests/test_stage2_fullspace.py` 上两条**不同**表达式都给 **68 passed, 7 deselected**：`-k "form or bit"`（`forms-selection.txt`，deselected 含 `test_three_representations_agree`）与 `-k "not snapshot and not replay and not timer and not document"`（deselected 含 `test_bit_weights_reproduce_all_32_documented_rows`）。两集合**交集 67、各差 1 条**。→ **历史文件里「`test_three_representations_agree` 在 68 passed 之内」既不能证真也不能证伪**。补测后结论为：该用例本身存在、可单独跑（见下），但**不主张它由历史 68/7 覆盖**。历史 `pytest-forms.txt` 的 68/7 **不能替代** `rerun-pytest-forms.txt` 的 133/310 |

证据：`pytest-forms.txt`（**历史、无命令头，仅存疑参考**）、`rerun-pytest-forms.txt`、`rerun-pytest-forms-headed.txt`、`rerun-pytest-forms-pinned.txt`、`forms-selection.txt`、`v2/tests/test_stage2_fullspace.py`。

**该用例本轮已直接复测（独立于任何 `-k`）**：`v2/tests/test_stage2_fullspace.py::test_three_representations_agree` 单跑通过。**更正（VERDICT-22 §三.1）**：此处旧文本称「`rerun-pytest-forms-pinned.txt` 中 `fullspace_form_or_bit` 表达式选中集合含该用例」——**为假**：pinned 文件只有计数、无选中清单；`forms-selection.txt` 明写 `test_three_representations_agree: in A=False in B=True`（即 `-k "form or bit"` 式 A 未选中它），旧句与同文 L40 自相矛盾。故「三种表示等价」只能记为「该用例本身存在且单跑通过」，**其覆盖归属为未验证，不以任何 `-k` 表达式作为覆盖证据**。

### 2.2 15 语义 / 10 场景 / 6 统一体

| 子项 | 判定 | 说明与依据 |
|---|---|---|
| 15 语义覆盖 | **未通过（S9 不成立）** | S1–S8、S10–S15 有对应测试并通过；**S9「背压：下游拥塞反压上游」不成立**，详见 §2.2.1。`s9-and-smap.txt`、`backpressure-grep.txt` |
| 10 场景覆盖 | **通过（带映射口径）** | SC1–SC10 均有测试并通过；`pytest-targeted.txt` 225 passed；SC9/SC10 见 §2.7 |
| 6 统一体 | **未通过（字面）** | 点名的 6 个 id 中只有 4 个同名存在（`signal_pool`/`delay_feedback`/`materializer`/`dashboard_view`）；`tick_source`、`factor_calc` **不存在**（`s9-and-smap.txt`）。`GATE-STATUS.md` §2.1 用 `src.bars`/`src.signal`、`calc.ma20`/`factor.perf` 作「等价物」映射。字面条件不满足，等价映射需人类裁决 → 见 §4 第 3 项 |
| 6 统一体全部由元统一体生成 | **通过（仅限「产物带 generator 头」这一可测事实）；生成链路归属待裁决** | 14/14 产物含 `// generator: meta.self v1.0.0`（`artifacts-generator.txt`）。但该头行是 `v2/pipeline.py` L53 的**字面量**，产物文件由 `pipeline.generate()` 写出——**生产路径**唯一调用点是 `v2/cli.py` L81（另有 3 处调用仅在 `v2/tests/test_pipeline_e2e.py` L48/L49/L62，属测试）。`meta.self` 的 `_generated()`（`v2/meta/meta_body.py` L215–226）只产 `id/version/flat` 清单，**不写产物文件**。`test_artifact_generated_by_meta_self` 断言的也只是头行存在。→ 「头行声明」成立；「产物字节由 meta.self 产出」未验证 |

#### 2.2.1 S9 背压 —— **未通过**（本轮新发现，决定性）

文档要求（逐字，`doc-quotes.txt`）：

- `docs/deepseek_txt_20261212_379502.txt` L138–139：「规则 E7 背压：下游队列满 → 向上游传导背压。背压期间上游可选择阻塞或丢弃（按流契约声明）。**不可无视背压 → 流实现强制。**」
- 同文件 L144–145：「结构性保证：违反 E1–E8 的事件在运行时被流实现拒绝。不是"警告"，是"事件不投递"。」
- 同文件 L39：`subscribe   可空   数组，每项 { stream, filter?, backpressure? }` —— **文档确实把 `backpressure?` 放在订阅条目上**（实现未读取，见下）。
- `docs/deepseek_text_20261107_8121c1.txt` L49：「背压 下游拥塞时向上游传导的**减速信号**」；L792「F-STR-02 流默认有界队列」；L793「F-STR-03 背压反向传导」；L794「F-STR-04 行情可丢弃旧快照，订单/成交必须阻塞或告警」；L796「F-STR-06 队列水位、延迟、丢弃数、背压次数可暴露」；L807「F-OP-06 执行引擎负责拓扑排序、背压、树形快照、回放、唯一定时器」；L925「F-OBS-01 暴露队列水位、事件吞吐、延迟分位、背压次数、丢弃数、拦截率」；L1091「N-04 背压不雪崩」；L210「引擎只做五件事：事件投递、背压传导、字节级树形快照存取（不解析内容）、图版本切换、唯一定时器触发」；L565「背压：下游处理不过来时反压；统一体可选择跳过本次 TimerEvent」；L568「级联安全：事件流是有向 DAG + 显式延迟；背压兜底」。
- `docs/deepseek_text_20261109_27e47a.txt` L402「4.5.4 背压在此传导；下游拥塞时上游减速。」；L621「12.3 杠杆 2：有界队列 + 背压（F-STR-02/03）」；L623「12.3.2 慢算子导致其输入队列满，向上游反压；反压只影响该流上游，不波及其他流。」；L625「12.3.3 背压是流实现的事；引擎只传递信号。」；L1208「Blocking 成对 下游满则阻塞上游」；L1096「背压与容量兼容：输入端口声明的有界队列容量、丢弃策略、阻塞/告警」。
- `docs/deepseek_text_20261107_afe26b.txt` L332「I14 背压有界：∀s ∈ 𝒮 : |Q_s| ≤ cap_s」；`docs/deepseek_text_20261107_12da4c.txt` L128「D0-2 内存流实现（有界队列、背压信号、批量投递）」、L143「功能：A0-2 背压不无界增长」、L145「队列满时，EventTracer 中该事件状态显示"背压中"」。
- `docs/deepseek_txt_20261209_549a15.txt` L208「│ 背压传导 │ 流实现负责；引擎只传信号 │」；L233 `bus.push_all(out)  # 背压在此`；`docs/deepseek_txt_20261209_59ef69.txt` L95 `backpressure: 订阅级背压策略`。

> 逐字引文与行号本轮已复核（`s9-corpus-probe.txt` §1/§4 另测：`config/streams/*.yaml` 共 **18** 份，15 `block` / 3 `drop`；`config/bodies/*/body.yaml` 的 `subscribe` 条目共 **28** 个，**28 个全部**带 `backpressure` 键，取值 `block` 25 / `drop` 3；`s9-subscribe-bp.txt` 为同一事实的独立复测）。

实测（`s9-and-smap.txt` 与 `s9-corpus-probe.txt`，探针 `v2/evidence/audit/audit2-s9-and-smap.py`、`audit2-s9-corpus.py`）：

```
block policy, capacity=2, 5 publishes -> returns: ['ok', 'ok', 'block', 'block', 'block']
stats: {'s': {'sent': 5, 'dropped': 0, 'backpressure': 3, 'queued': 2}}
buffer contents: [{'i': 0}, {'i': 1}]
=> events 2,3,4 are neither queued nor counted as dropped; 'block' does not retain them and nothing slows the producer
drop  policy, capacity=2, 5 publishes -> returns: ['ok', 'ok', 'drop', 'drop', 'drop'] stats: {'s': {'sent': 5, 'dropped': 3, 'backpressure': 3, 'queued': 2}}
```

代码事实（逐条可复现）：

- `v2/engine/bus.py` `push()` L27–37：满时 `block` 返回 `"block"` 且**不 append**，仅 `backpressure_hits += 1`；`drop` 才 `dropped += 1`。即 `block` 下事件既不入队也不计入 `dropped` —— 静默丢失，且不保留。
- `v2/engine/bus.py` `subscribe()` L71–76：签名只有 `(body_id, stream_name)`，**没有 `backpressure` 参数**；全仓（非测试、非 evidence）读取订阅条目 `backpressure` 的地方 **0 处**（`s9-corpus-probe.txt` §3b 唯一命中 `bus.py:61 contract.get("backpressure")`，那是**流契约级**的）。→ 28 个订阅条目上的 `backpressure`（25 `block` / 3 `drop`）是**死字段**（与 VERDICT-16 §3.3 一致）。**接线点同证**：`v2/runtime/spawn.py` L107–110 装配时 `engine.bus.subscribe(instance.id, item["stream"])`，**只传 `stream`，`item.get("backpressure")` 从不传入也从不读取**。
- `v2/engine/engine.py` `publish()` L84–88：`signal` 只写入 `self.trace` 并 `return signal`；`deliver()` L60–81 调用 `self.publish(` 时**不接收返回值**（`s9-corpus-probe.txt` §6：`=` 赋值 0 处）。→ 没有任何产出体能观测到背压信号，也没有任何上游减速。**代码侧自证**：`engine.py` L83 注释原文就是「`# ================================================= 3. 背压传导（无判断，只登记）`」——实现者自己把这一函数定性为「只登记」。
- 全仓（非测试）`publish(` 返回值被接收的调用点 **1 处**，即 `engine.py:85` 的 `signal = self.bus.publish(...)`（在 `Engine.publish` 内部），该返回值随后被 `deliver()` 丢弃。**此前表述「0 处」不精确，此处更正为「1 处，且其返回值不被使用」。**若把 `push()` 返回值也计入，则引擎内部共 **2 处**（`bus.py:83`、`engine.py:85`），**都在引擎内部**，无一处是业务产出体（VERDICT-20 §一.(a) 独立复测，本报告实测一致）。
- **`counters["out"]` 在 `block` 下仍无条件自增 → 计数器谎报「已投递」（VERDICT-20 §二.1 新实测，本轮独立复测确认）**：`engine.py` L74–78 调 `self.publish(...)` 后**无条件** `count["out"] += 1`，不看返回信号。实测（`verify-verdict20.txt`）：产出流 `capacity=1 / block`，喂 5 条入事件 → `counters = {'producer': {'in': 5, 'out': 5}}`，而 `queued=1, dropped=0`，**`out − (queued+dropped) = 4`**。后果：**「事件不投递」与「已投递」在可观测面上无法区分**，`block` 流的「丢弃数」口径失效。这是 S9 缺口的**第二个独立面（账目面）**。
- **`self.trace` 只写不读（VERDICT-20 §一.(a) 实测，本轮独立复测确认）**：全仓（非测试、非 evidence）`self.trace` 命中仅 `engine.py` L43（初始化）、L87、L109（append）三处，**无任何读取方**；`engine.stats()` 不含 `trace`。另 `self._pending`（`engine.py:45`）**死字段**，仅初始化处一次命中，从不读。

结论：当前实现「计数 + 记 trace + 满则静默丢事件 + `out` 计数器无差别自增」，与文档要求的「反压上游、上游减速 / 阻塞或丢弃（按流契约声明）」**不一致**；`block` 语义下事件既不入队也不计入 `dropped`，更接近静默丢失，且账目（`out`）与事实（`queued`/`dropped`）不符。**S9 判定未通过（技术缺口，非审批问题）；状态标签采用「已定未通过（技术缺口）」，不记「未证」**——「未证」指证据不足、方向未定，而 S9 是**代码事实与逐字原文的直接矛盾，方向已定**（VERDICT-20 §一.(c)）。改判路径只有两条：改实现（会再触发冻结锁 + DECISION）或改文档口径，属所有者裁决，**不是补证据**。唯一站得住的部分是 `bus.stats()` 确实暴露 `backpressure` 次数与 `queued` 水位，满足 F-STR-06 / F-OBS-01 的**计数可观测**一半；F-STR-03「背压反向传导」与 E7 的「不可无视」这一半未实现，**不夸大**。

相关不准确表述（须更正，本轮未改文件，仅登记）：

- `v2/evidence/stage2/GATE-STATUS.md` L323：「**S9 背压反压上游 —— 已实现、已验证。** …两层验证俱在，S9 成立。」
- 同表 L28 行「15 语义 S1–S15 逐项 → 15/15 覆盖」。
- `v2/evidence/stage2/REPORT-delay_feedback.md` L537 把 S9 记为「覆盖（本体有界背压）」，所引用例 `test_delay_queue_capacity_is_bounded` 只测 delay 体**自身** `overflow` 计数（`test_stage2_delay_feedback.py` L393），**不涉及跨体背压**。
- **（VERDICT-20 §二.2 新登记）4 处配置/算子注释声称 S9 已完成，与代码事实矛盾**：
  - `v2/resources/operators.py:675`「拥塞时只反压、不丢弃、不等待」
  - `v2/resources/operators.py:692`「由背压信号在流层反压上游（S9）」
  - `v2/resources/operators.py:859`「流契约 capacity 上界 + `backpressure: block`（S9）」
  - `v2/config/bodies/delay_feedback/body.yaml:35`「流层背压 block 反压上游（S9）」
- **（VERDICT-20 §二.2）`v2/config/bodies/dashboard_view/body.yaml:103–104` 自认「block 订阅在本实现里与 drop 等价地不丢件」**：该句前半「订阅级字段无差别」是对的，但后半「不丢件」与事实相反——`block` 下超容量是「既不丢也不留」的第三态（既不 `append` 也不计 `dropped`）。
- `v2/tests` 中引用 `S9` 的测试：**0 处**。

**VERDICT-16 §五 的三项注入补证：属 L357 而非 S9；已由 stage2-dashboard 于 2026-12-15 真做并经 VERDICT-17 §一 接受改判「成立（限定）」；本审核轮未重做（r29b 更正：原写「本轮仍未做」易被读成全仓未做，不实）。**

**归类更正（VERDICT-20 §三 指出，本轮采纳）**：VERDICT-16 §五 的三项注入**针对的是 L357（UI/无UI 同源）**，不是 S9——VERDICT-16 标题即「补证要求」，其 L15/L103 的「未成立（未证）」是对 **L357**；VERDICT-17 已就 L357 的「仅用①作依据」作过处置。实测：`S9` 在 VERDICT-01–19 全部裁决文件里出现 **0 次**，即 **S9 本轮是首次判定**，不存在「把 S9 的未证改判」这回事。因此本报告此前把三项注入写成 S9 的补证要求是**归类错误**，此处更正。

VERDICT-16 §五 三项注入（针对 L357）：

1. 让视图消费/改写一条流事件，使下游 `sink.factor` 少收到一条；
2. 让视图的产出流名与一条业务流同名；
3. 让视图触发上游背压丢弃（接好该字段，或把流契约 capacity 置 0）。

事实状态（r29b 更正：原写「三项均未执行」—— 不实；三项已于 2026-12-15 由 stage2-dashboard 真做，并经 VERDICT-17 §一 接受改判；本审核轮未重做）：

- **① 视图抢事件：已真做，成功**（`REPORT-dashboard_view.md` §5.2.3，2026-12-15 13:27:41；固化测试 `test_dashboard_view.py` L703 `test_injection_steal_events_breaks_upstream_state`）：改 `engine.bus.subscriptions` 把业务流其他订阅者挤掉 → `materializer.record` 投递 8→0，5 条业务流全触发，业务体 state 改变 → 能让 L357 变红。**VERDICT-17 §1.2 限定**：这是测试直接改引擎订阅关系、**不是视图自身行为**（视图 fn 不写 `subscriptions`）；「成立」的准确含义是「该断言有分辨力，且当前实现下无此缺口」，**不是**「该断言能证明视图不会抢事件」。
- **② 产出流同名：已真做，不能让 L357 变红**（§5.2.4；`test_dashboard_view.py` L748 `test_injection_stream_name_collision_is_caught_or_inert`）：目标 `factor.signal`/`exec.order` 被阵法 R9 拦截；`factor.perf`/`pool.signals.drain`/`entity.snapshots` 通过但业务体投递与 state 完全不变（机制未追，不编）。
- **③ 背压丢件（capacity=0/1）：已真做，不可证**（§5.2.2）：单 step 每流 push ≤1，`capacity ≥ 1` 时 push 时刻永不溢出；**`capacity=0` 理论恒真、实测 `dropped` 仍为 0（机理未完全解释，源报告 §5.2.2 注）**；多条流 capacity 0/1 实测 `dropped=0`。
- **阴性对照**（§5.2.1；L688 `test_injection_negative_control_capacity_of_render_stream`）：改 `meta.render.frames` capacity 0/1/64，业务体 state 全同。
- **本轮（审核轮，12-16）只补了读与测**（文档语料、契约全表、读取点、返回值消费点），未重做注入、未新增任何测试、未改任何流契约、未改 `v2/engine/`；复测 `pytest v2/tests/test_dashboard_view.py -k injection -q` → **3 passed, 25 deselected**（exit 0，2026-12-16 20:2x）。
- **裁决**：`VERDICT-17 §一` 接受「仅用 ① 作依据、③② 不作依据」，**L357 由「未成立（未证）」改判为「成立（限定）」**。
- 三项注入与 S9 判定无关：**本报告不据注入来判定 S9**——S9 的缺口是**代码事实**，注入做再多也改变不了 `block` 下事件既不入队也不计 `dropped` 这一事实。故「本轮不具备把 S9 改判为「通过」的合法手段」结论不变，**理由**：S9 是代码—文档直接矛盾，改判只能靠改实现或改文档口径，属所有者裁决，**不是补证据**。
- `test_dashboard_view.py::test_subscribe_backpressure_is_not_wired_into_engine`（L806）是**钉住「死字段」这一事实**的测试（断言订阅条目上的取值不影响投递序列），它**不构成**注入 ①/②/③ 的任一项，也不构成 S9 成立的证据；`test_dashboard_stream_backpressure_is_drop`（L798）只断言 `dashboard.frames` 的**流契约**为 `drop`。

附（同轮补测，`s9-stream-graph.txt`，探针 `v2/evidence/audit/audit2-stream-graph.py`）：28 个 `subscribe` 条目指向的流**全部**已在 18 份契约中声明（未声明 0），15 个 `produce` 条目**全部**已声明（未声明 0）——说明订阅条目上的 `backpressure` 是**纯粹**的死字段，不是"字段写在了未声明的流上"。唯一同时出现在 `subscribe` 与 `produce` 的流是 `pool.signals.commands`（`signal_pool` 自身），该环由其内聚延迟子体 `pool.command.feed` 承接，`cli.py check` 通过（`rerun-cli-check.txt`），不构成本轮要判定的 S9 证据，仅登记事实。

### 2.3 删除检验 8 项

| 项 | 判定 | 依据 |
|---|---|---|
| 删除检验通过 | **通过（口径标注）** | `test_stage2_delete.py` **13 个测试函数**（D1–D8 + 折叠态 D6f/D7f + 措辞校验 + `test_no_skip_or_xfail_markers_in_this_file` + `test_main_config_untouched_by_this_file`），`pytest --collect-only` 实测 **13 tests collected**，全部在 443 passed 之内。`docs/` 全库**没有任何一处列出「删除检验 8 项」**；D1–D7 对应原文 SC8/R8 条目，**D8 为推导**（C1 ⑥ ∧ R8，整链删除），报告已如实标注「ST2 原文无直接对应条目」。**更正（r28 自查）**：本表旧文本写「11 个测试函数」—— 11 是 `GATE-STATUS.md` L53 所记**最初交付数**，现有 13 个（后补 2 个守卫用例） |

证据：`pytest-full-utf8.txt`、`v2/tests/test_stage2_delete.py`。判定为「通过」但**口径须随报告一并披露**（8 = 7 原文 + 1 推导）。

### 2.4 快照恢复续跑 / 重放字节一致 / 定时序列确定

| 项 | 判定 | 依据 |
|---|---|---|
| 快照→恢复→续跑 = 不中断 | **通过** | `test_snapshot_restore_then_continue_matches_uninterrupted`、`test_restore_rejects_tampered_snapshot`（篡改被拒） |
| 重放字节一致 | **通过** | `test_replay_is_byte_identical`、`test_s8_snapshot_plus_replay_is_byte_identical`、`test_s6_same_input_replays_byte_identically`、`test_sc4_replay_byte_identical`、`test_sc5_snapshot_at_arbitrary_tick_replays_byte_identical` |
| 定时序列确定 | **通过** | `test_timer_sequence_identical_across_two_runs`、`test_timer_end_time_stops_renewal`、`test_timer_sequence_deterministic_across_runs` |

上述用例全部在 `pytest-full-utf8.txt`（443 passed，exit=0）与 `pytest-targeted.txt`（225 passed，exit=0）内。

### 2.5 引擎零改动 / 元统一体 diff 归因

| 项 | 判定 | 依据 |
|---|---|---|
| 引擎零改动（字面退出条件） | **未通过** | `git diff --stat HEAD -- v2/engine/` → `v2/engine/timer.py | 4 ++--`（`engine-timer-diff.txt`）。`git status`：`M  v2/engine/timer.py`。`stats()` 增加 `"running"` 只读清单（DECISION-B 的 4 行改动，已暂存未提交）。`timerhash.txt`：lock 值 `8fdc706a…`（= `c0d6374` 与 `HEAD` 的 blob），磁盘 `86ea90e3…`（= DECISION-B `sha256_after`）。**`loc.py` engine 仍 332 行（常数）——行数常数不能证明零改动。** `GATE-STATUS.md` L26 以行数常数判「成立」不成立 |
| 元统一体 diff 归因 | **归因口径成立；「全局 diff=0」不成立** | 实际 `git diff --numstat HEAD -- v2/meta/`：`assemble.py +61/-6`、`canvas.py +100/-8`、`meta_body.py +183/-4`（合计 **+344/-18**，非 `GATE-STATUS.md` L71 所写 `canvas +94 / meta_body +166 = 248`，该数字**已过期**，且漏计 `assemble.py`、`formation.py`、`engine/timer.py`）。归因：全部 8 个 MISMATCH 文件逐一落在 DECISION-B 或 DECISION-C 的 `changed_files` 内（`lockhash.txt`、`governed-diffstat.txt`） |
| 阶段 1 前置锁 | **待人类决策** | `lock.py` → `LOCK_MISMATCH` exit=1（15 MATCH / 8 MISMATCH）；`python v2/tools/archive.py` → `[PASS] tests / [PASS] loc / [FAIL] lock / [PASS] check / [PASS] verify / [PASS] evidence` → 「阶段 1 证据：存在失败项」exit=1（`archive-py.txt`、`lock-status.txt`） |

### 2.6 T2-8「手写 vs 生成比对，字节一致」

| 项 | 判定 | 依据 |
|---|---|---|
| T2-8 | **未验证** | 仓库内不存在任何手写版与生成版的比对器/测试。`t2-8-grep.txt`：`T2-8` / `handwritten` 命中仅为 `docs/` 原文定义与 `test_lock_rework.py` 的无关用例（手写锁攻击）；`test_stage2_delete.py` L480 的「手写」是注释。`GATE-STATUS.md` L33 自记「未验证」。**无法在本轮以任何合法方式补齐**（补它需要一份手写实现作为对照，属新增交付物） |

### 2.7 算子层门禁（U15）与模块开关 / 同步可视化

| 项 | 判定 | 依据 |
|---|---|---|
| `check` 能否拦住算子层损坏 | **未通过** | `u15-negative.txt`：断言 a（operators 整文件不可导入）**FAIL**、断言 b（`fn` 改未注册名）**FAIL**（`pipeline.check -> ok = True`）、断言 c（factory 未注册名 fail-closed）**PASS**。结构面：`pipeline.py` 中 `operators`/`factory`/`import ast` 命中各 **0**。→ `cli.py check` 返回 `ok:true, rules:[], problems:[]`（`cli-check.txt`，16 forms）**不构成算子层门禁有效的证据**；`cli.py verify` `ok:true, mismatches:[]`（`cli-verify.txt`）同理 |
| 模块开关 M1–M11 编译期消除 | **通过** | `test_module_switch.py` 21 项、`test_compile_elimination.py` 9 项、`test_gate_switch_viz.py` 5 项，全部在 443 passed 内；`seal/formation.py` R17/R18 + `meta/assemble.py` `compile_eliminate`；VERDICT-19 第 1–6 项坐实 |
| 闸门/开关同步可视化 | **通过** | VERDICT-19 终审通过（chip 恒全开缺陷已修，回归断言经注入旧实现实证有分辨力） |

### 2.8 阶段编号映射（ST2 原文 vs 当前阶段 2）

| 项 | 判定 | 依据 |
|---|---|---|
| ST2 退出条件是否即「阶段 2」的验收门禁 | **待人类决策** | 原文事实：`dccfef.txt` L153–207 定义的是 **ST2**（「语义完备试验系统」）的退出条件，并写明「不过此门禁，不进入 ST3」。推论：任务书阶段 2 名为「协议全空间」，`v2/spec.md` L276 写「不做协议全空间穷举表（阶段 2）」——与 ST2 的 6 体/15 语义/10 场景不完全同名。`v2/docs/2-约束总表.md` L180 C1 只裁决**施工顺序**（采用任务书顺序），**未**规定 ST2 退出条件即阶段 2 门禁；`v2/docs/3-速查表核对.md` L86 称「无需回读」。→ 以 ST2 条件作为阶段 2 门禁属**推论**，需所有者裁决 |

---

## 三、本轮复跑证据清单（命令 / 退出码 / 时间）

| 文件 | 内容 | 结果 |
|---|---|---|
| `pytest-full-utf8.txt` | `python -m pytest tests -q`（cwd=`v2`，`PYTHONPATH=.`） | **443 passed in 116.35s**，exit=0，START `2026-12-16T08:47:22` |
| `pytest-targeted.txt` | 阶段 2 相关 7 个测试文件 | **225 passed in 101.52s**，exit=0 |
| `pytest-forms.txt` | 32 形态表相关 | **68 passed, 7 deselected in 0.33s**，exit=0（**该文件无命令/时间头，`-k` 表达式未随文件留痕**；`--collect-only` 复核 `tests/test_stage2_fullspace.py` 恰好收集 75 项，故该次运行范围为该文件且筛掉 7 项。见 `rerun-pytest-forms.txt` 的带头补跑） |
| `loc.txt` | `python tools/loc.py` | 6 项全 OK（engine 332 / meta 657 / seed 157 / formation 286 / body_form 104 / stub 27） |
| `cli-check.txt` | `python v2/cli.py check` | `ok:true, rules:[], problems:[]`，16 forms，exit=0（**仅阵法+色身**） |
| `cli-verify.txt` | `python v2/cli.py verify` | `ok:true, mismatches:[]`，exit=0（**仅产物哈希**） |
| `lockhash.txt` | 逐文件比对 seal.lock | 23 条，**15 MATCH / 8 MISMATCH**，exit=1 |
| `lock-status.txt` | `python tools/lock.py` | `LOCK_MISMATCH`，exit=1 |
| `archive-py.txt` | `python tools/archive.py` | 5 PASS / 1 FAIL(lock)，exit=1 |
| `u15-negative.txt` | U15 三条断言负向测试 | a=FAIL，b=FAIL，c=PASS |
| `s9-and-smap.txt` | S9 背压探针 + S1–S15 测试映射 + publish 返回值消费点 | 见 §2.2.1 |
| `s9-corpus-probe.txt` | 18 份流契约的 backpressure/capacity 全表（15 block / 3 drop）、28 个订阅条目全部带 `backpressure`（25 block / 3 drop）、订阅级 backpressure 读取点（0）、`deliver()` 丢弃 `publish()` 返回值 | 见 §2.2.1（本轮补测） |
| `s9-subscribe-bp.txt` | 独立复测订阅条目计数（`yaml.safe_load`） | 28 条目 / 28 带 backpressure / `{'block':25,'drop':3}` |
| `s9-stream-graph.txt` | 订阅/产出条目对 18 份契约的完整性交叉核对（只读） | subscribe 28 条未声明 0；produce 15 条未声明 0 |
| `docquote-verify.txt` | **本轮补跑**：对本报告 §2.2.1/§2.8 逐条引用的文档行号做存在性校验（探针 `audit2-docquote-verify.py`，含跨行引用取区间） | **35/35 OK，0 BAD**：v22.0 L138–139/144–145/L39、v11.0 L49/792/793/794/796/807/925/1091/210/565/568、v12.0 L402/621/623/625/1208/1096、v0.5a L332、v0.5b L128/143/145、v1.6 L208/233、v1.7 L95、ST2 L153/165–180/182–192/205–207/150 全部命中 |
| `semantic-test-map.txt` | 按测试函数头 8 行提取 S 标记 | 35 行 |
| `backpressure-grep.txt` | `v2/tests` 中 backpressure 命中 | 24 行，无 S9 语义测试 |
| `governed-diffstat.txt` | `git diff --stat HEAD` 受控目录 | 5 files，+440/-20 |
| `engine-timer-diff.txt` | `git diff HEAD -- v2/engine/timer.py` | 4 行改动（`"running"` + 合并 renewals/fired 行） |
| `timerhash.txt` | lock / c0d6374 / HEAD / 磁盘 sha256 | 磁盘 ≠ lock，磁盘 = B 的 after |
| `rerun-engine-diffstat.txt` | **本轮补跑** `git diff --stat/--numstat HEAD -- v2/engine/` + 6 个引擎文件的 lock-vs-disk sha256 逐条比对 | `v2/engine/` 内**唯一**差异是 `engine/timer.py`（`2 2`）；`__init__.py`/`bus.py`/`engine.py`/`envelope.py`/`snapshot.py` **5/5 MATCH**，`timer.py` MISMATCH |
| `decision-mapping.txt` | **本轮补跑**：8 个 lock MISMATCH 文件逐一对照 DECISION-A/B/C 的 `changed_files` | MISMATCH **8/8 全部**落在 DECISION-B 或 DECISION-C 的 `changed_files` 内，**0 个未覆盖**；A/B/C 三者 `status=pending`、`approvers=[]`。**本行原先写作「DECISION-A 的 `v2/core/protocol.py` 不在锁内」与「C（4 个）」，两处均误，已按 `r26-bc-reachability.txt` 更正**：① `core/protocol.py` **在**锁内（`SEALED` 七组含 `core`），它只是**不在 8 个 MISMATCH 集合**里——`core/*` 当前 MATCH；② DECISION-C 覆盖的**组内**文件是 **6 个**（`meta/assemble.py`、`meta/meta_body.py`、`meta/canvas.py`、`seal/formation.py`、`terminal/static/index.html`、`terminal/static/terminal.js`），另 6 项落在七组 seal 之外；DECISION-B 覆盖的组内文件是 **6 个**，另 3 项在七组外 |
| `verify-verdict20.txt` | **本轮补跑**：独立复核 VERDICT-20 §二 的两条新事实（探针 `audit2-verify-verdict20.py`） | (1) `block` + 产出流 cap=1 喂 5 条 → 信号 `['ok'×6,'block'×4]`，`counters.out=5` 而 `queued=1,dropped=0`，**差额 4**（`out` 谎报）；(2) `operators.py:675/692/859` 与 `delay_feedback/body.yaml:35` 四处注释、`dashboard_view/body.yaml:104` 自认，**全部命中**；(3) `self.trace` 全仓仅 L43/L87/L109 三处写，**无读取方** |
| `rerun-pytest-forms-headed.txt` | **本轮补跑**：为历史 `pytest-forms.txt` 补带 command/cwd/env/start/end/exit_code 头的重跑（探针 `audit2-pytest-forms-rerun.py`） | 全量 `v2/tests -q -k form` = **133 passed, 310 deselected**（**更正，VERDICT-22 §三.2**：旧文写 307，133+307=440≠443；实测 310）；`-k "form or bit"` = 136/307；`-k "not snapshot and not replay and not timer and not document"` = 388/55。**均非 68/7** |
| `rerun-pytest-forms-pinned.txt` | **本轮补跑**：定位产生历史 68/7 的确切命令（探针 `audit2-pytest-forms-pin.py`） | `v2/tests/test_stage2_fullspace.py -q -k "form or bit"` = **68 passed, 7 deselected**；同文件 `-k "not snapshot and not replay and not timer and not document"` = **同样 68 passed, 7 deselected**（**两条不同表达式都给 68/7**，故历史结果非唯一） |
| `forms-selection.txt` | **本轮补跑**：两条 68/7 表达式各自的选中集合（探针 `audit2-forms-selection.py`） | A `form or bit` 与 B `not snapshot…` **交集 67，各差 1 条**：仅 A 含 `test_bit_weights_reproduce_all_32_documented_rows`；仅 B 含 `test_three_representations_agree`。→ 历史「`test_three_representations_agree` 在 68 之内」**不能证真也不能证伪**；该两用例单跑均通过（`2 passed in 0.35s`，本轮实测） |
| `artifacts-generator.txt` | 14 份产物头行 | 14/14 含 `// generator: meta.self v1.0.0` |
| `t2-8-grep.txt` | T2-8 / 手写 比对检索 | 无任何 T2-8 比对器 |
| `doc-quotes.txt` | ST2 退出条件 + E7 背压原文逐字 | 66 行 |
| `rerun-pytest-full.txt` | **本轮补跑** `python -m pytest tests -q`（cwd=`v2`），带 command/cwd/env/start/end/exit_code 头 | **443 passed in 88.74s**，exit=0，start `2026-12-16T10:33:40+08:00` end `10:35:11` |
| `rerun-pytest-forms.txt` | **本轮补跑** `python -m pytest tests -q -k form` | 133 passed, 310 deselected in 6.28s，exit=0（`-k form` 比 `pytest-forms.txt` 的 `-k` 更宽，故数量不同） |
| `rerun-loc.txt` | **本轮补跑** `python tools/loc.py` | 6 项全 OK（engine 332 / meta 657 / seed 157 / formation 286 / body_form 104 / stub 27），exit=0 |
| `rerun-lock.txt` | **本轮补跑** `python tools/lock.py` | `结界校验失败：` 8 个文件，exit=1 |
| `rerun-cli-check.txt` | **本轮补跑** `python v2/cli.py check` | `ok:true`，16 forms，exit=0 |
| `rerun-cli-verify.txt` | **本轮补跑** `python v2/cli.py verify` | `{"ok": true, "mismatches": []}`，exit=0 |
| `../verify-release-plan.txt` | **13:21 补跑**：对《阶段 2 暂扣解除方案》逐条事实验证（探针 `audit2-verify-release-plan.py`） | lock 8 MISMATCH、B/C 全覆盖 0 未覆盖；A/B/C 均 `pending`/`approvers=[]`；`pipeline.py`/`cli.py` mtime 早于本会话、`test_gate_operator_layer.py` 不存在；引用的测试名与文档原文行全部命中；`git diff --numstat HEAD -- v2/engine/` = `2 2 v2/engine/timer.py` |
| `../r26-lock-diskhash.txt` | **14:44:33–14:44:36 补跑**（探针 `audit2-lock-diskhash.py`）：`lock.py` 对七组外已批准文件的行为 + A/B/C 三单的组内/组外分布 | `scan()` 仅覆盖 **7 组 23 文件**；`disk_hash("cli.py")` = `None`（真实 sha256 `c521657a…`）；构造一张**完全合规**的单（真实哈希 + 2 名互异非作者审批人 + stubbed `check_lock_delta`/`diff_against_lock`）→ `verify()` **exit=1**，理由「cli.py: 已被批准过的文件不在磁盘上（被删除）」；对照组 `core/protocol.py` → **exit=0**。A：组外 0 / 哈希不符 0；B：组外 3 / 哈希不符 4；C：组外 6 / 哈希不符 0 |
| `../r26-bc-reachability.txt` | **14:47:20–14:47:21 补跑**（探针 `audit2-bc-reachability.py`）：用**真实单内容**（仅内存内改 `status=approved` + 两个仅存内存的占位审批人）跑 `verify()` 的 6 种组合 | 不隔离现状：6 种组合**全部 exit=1**（8 条 MISMATCH）。隔离掉现存 8 个 MISMATCH 后：(无)=0、只批 A=0、**只批 B=exit1(7 条)**、**只批 C=exit1(6 条)**、**B+C=exit1(9 条)**、A+B+C=exit1(9 条)。B 的 4 个组内文件声明哈希全为 C 改动前旧值（`B≠C`、`C==disk`）→ **只批 B 无效，B 必须与 C 同批，且仍受七组外缺陷阻挡** |
| `../r26-v2-selfcheck.txt` | **14:52:15 补跑**（探针 `audit2-v2-selfcheck.py`）：本报告 v2 与方案 v2 里**新增/更正后的每一条事实**逐条页签化复核 | 24 项全 OK，含：`27e47a` 自述 **v1.4**、`549a15` L208 才是背压归属原文、`8121c1` L208 是标题且该句命中 **0** 次、`dccfef` 才是 v12.0；`spec.md` L276 是否定句且属阶段 0 边界声明；`next_batch()` 不看订阅、`restore_state()` 为 `return None`、`self.trace` 仅 43/87/109 三处写；U15 单 70 行且**无**「测试计划」「风险」章节；`cli.py` `147 21`、`pipeline.py` `6 2` 已暂存；A/B/C 仍全 `pending`+`approvers=[]`；`lock.py` L83/L273/L300 行号逐条对齐 |
| `../r26-text-only.txt` | **14:53:27–14:53:30 补跑**：证明本轮**只写文本**，未碰任何生产/配置/锁/产物 | v2 下 >=14:40 被写入的文件共 9 个，全在 `v2/evidence/`；`v2/engine|meta|seal|terminal|core|resources|runtime|config|locks|artifacts|tools|pipeline.py|cli.py` 内本轮写入 **0 个**（这些路径最近修改时间为 14:31 / 03:20 / 03:16 等历史时间）；`lock.py` 仍 8 个 FAIL exit=1；`loc.py` 6 项全 OK exit=0 |
| `../r26-pytest-full.txt` | **14:53:38–14:55:25 补跑**：改文本后的全量基线复跑 | `443 passed in 101.88s`，exit=0 |
| `../r27-t28-bytes.txt` | **15:19:38–15:19:39**（探针 `v2/evidence/audit/t28-indep-encoder.py`、`t28-compare.py`、`t28-meta-provenance.py`）：T2-8 字节一致实测 | `generate()` 重跑到 `%TEMP%` 与磁盘产物 **14/14 逐字节一致**、`hash:` 行 14/14 自洽、`verify_artifacts` 不匹配清单 `(空)`；另一编码器重算 14/14；比对器分辨力 **6/6**；14 份全部 CRLF=0/LF=7。**限制：编码器非盲写（作者先读过 `pipeline.py`/`assemble.py`），证据头已声明** |
| `../r27-t28-provenance.txt` | **15:20:29**（探针 `t28-meta-provenance.py`）：产物归属实测 | `_generated()` 键集 `['flat','id','version']`；`artifact_source()` 需要 `['children','definition','source']` → **三键全缺**；`v2/meta/*.py` 中 `write_text`/`artifact_source`/`generated.txt` **0 命中**；第 4 行 generator 是 `pipeline.py` L53 硬编码 |
| `../r27-forms32.txt` | **15:23:12 / 15:23:52**：32 形态表带命令头重跑 | `test_stage2_fullspace.py` **75 passed in 6.70s exit=0**；显式 node id 4 条 + `test_ui_visualization.py` **15 passed in 1.02s exit=0**；含「按列标题顺序取位只复现 8/32」元验收 |
| `../r27-semantic-matrix.txt` | **15:30:56**（探针 `s27-semantic-matrix.py`）：S1–S15 / SC1–SC10 按函数 docstring 归属的覆盖矩阵 | 336 个 `def test_*`；**S9 强=0 弱=0**；S11/S12/S15 强=0（**仅在模块 docstring**，≠ 没测：S11 断言在 `test_stage2_delete.py`，S12 在 `test_compile_elimination.py` L45–128，S15 在 `test_dashboard_view.py` L513/526/539/553 + `test_materializer.py` L271；但也 ≠ 测了 —— 矩阵只能证明「有没有人声称」）；SC1–SC10 全 ≥1 强命中 |
| `../r27-canvas.txt` + `r27-canvas.png` / `-later.png` | **15:26:54–15:27:06**（探针 `shot_stage2.py`）：活画布 | 1600×950，**六件事行 14/14 绿**（**同图另 2 张卡带红框**：`dashboard_view`、`signal_pool`；见 §六.2），图元 308；**HUD 两次采样帧哈希不同**（`09c2ce6a…`→`720362a4…`）；console 0 消息 |
| `../r27-canvas-panels.txt` + `r27-canvas-gate.png` / `r27-canvas-protocol.png` | **15:29:19–15:29:37**（探针 `shot_stage2_panels.py`）：闸门/开关 + 协议表面板 | 闸门/开关是**画布图元覆盖层**（`terminal.js` L23/L61），渲染 14 行 `F28 闸门过 M1✓…M11✓`；协议表 DOM 面板 742 字符含 R1–R16 + F00–F31；**pageerror=0** |
| `../r27b-decision-files.txt` | **15:39:15**（探针 `r27b-decision-files-classify.py`）：A/B/C 的 `changed_files` 逐条分类 | A 1/0/0/0；B 6/3/0/0；C 6/4/**2 非真实路径**/**5 未声明哈希**（七组内/七组外/非路径/未声明哈希） |
| `../r27c-lock-gates.txt` | **15:36:00**（探针 `r27c-lock-gates.py`）：`verify()` 的三道独立闸（+ `pending` 必须为空） | `V2_BASELINE_LOCK=None`；`check_lock_delta([])` 1 条 fail-closed；四场景：a=0、b=1、c=2、d=1 |
| `../r27e-approval-combos.txt` | **15:40:27**（探针 `r27e-approval-combos.py`）：7 种批准组合逐组实测 | 全 pending=2、只批 A=2、只批 B=1(7 条)、只批 C=1(6 条)、B+C=1(9 条)、**A+B+C 全批+pending 清空=1(9 条)**、全批+pending 未清=1(9 条) |
| `../r27f-s9-sandbox-lead.txt` | **15:47–15:58**（lead 亲自跑，探针 `%TEMP%\probe_s9_lead.py` / `probe_s9_lead2.py`）：S9 A2 沙箱补丁修前/修后逐项复测 + 沙箱全量 + loc | 修前 3 条硬缺陷（恒等式 drain 后和=6≠5、pending 无界 9996、restore 后 subscriptions={}）；修后 `sent+pending+dropped==pushed` 前后都=5、pending=4 有界、restore 后 `{'s':['bodyA']}`；沙箱全量 **5 failed, 451 passed in 303.02s exit=1**（4 条沙箱无 .git + 1 条预期转红）；loc engine **332→428**；E6 跨快照 `is=False` |
| `../s9-a2-sandbox-REPORT.md` | **15:58:29**（s9-a2 交付，523 行）：S9 路径 A2 可行性验证报告 | §3 全量 5 failed/451 passed、§4 四个设计点取舍、§4.1 `counters.out` 语义改动逐条影响（含**新发现 L864 第二处失效**）、§5 lead 三条缺陷修前/修后、§6 **五个待裁决 A-1..A-5**、§7 13 条新测试逐条、§8 **背压生产可达性 0**、§9 六条未闭合缺口、§10 工作区无写入证明 |
| `../s9-a2-sandbox.patch` | **15:53:58**（44610 字节，sha256 `66b9415b…`）：待审补丁 | 4 文件（`engine/bus.py` +158、`engine/engine.py` 27 改、`runtime/spawn.py` 3 改、新增 `tests/test_backpressure_s9.py` 518 行）；`git -c core.autocrlf=false apply --check -p1` **exit 0**（lead 在仓库根实测）；**未入工作区** |

> 说明：`pytest-full-utf8.txt` 为去 BOM/UTF-8 版本；原始 `pytest-full.txt` 含 PowerShell 重定向产生的 BOM（内容一致）。两文件均在证据目录内。

---

## 四、允许的下一步（按权限边界分层）

### A. 本轮已闭环（lead 权限内，仅证据）

1. 本审计报告 + **36 份**本目录原始证据文件（`v2/evidence/stage2/audit-20261216/` 共 **37 个文件** = 本报告 1 + 证据 36；其中 §三 表列出本地 **35** 行，未列出的是 `pytest-full.txt`（BOM 原件，见表末说明））；另有 **15 份**上一级目录的证据（§三 中以 `../` 前缀列出的 `verify-release-plan.txt`、`r26-lock-diskhash.txt`、`r26-bc-reachability.txt`、`r26-v2-selfcheck.txt`、`r26-text-only.txt`、`r26-pytest-full.txt`，以及 r27 的 `r27-t28-bytes.txt`、`r27-t28-provenance.txt`、`r27-forms32.txt`、`r27-semantic-matrix.txt`、`r27-canvas.txt`、`r27-canvas-panels.txt`、`r27b-decision-files.txt`、`r27c-lock-gates.txt`、`r27e-approval-combos.txt`）。合计 §三 表 **50 行**（本地 35 + `../` 15）。已用探针逐行核对：50 行引用的文件**全部存在于磁盘**（0 缺失）。
2. 只读探针（`v2/evidence/audit/`）：`audit2-lockhash.py`、`audit2-u15-negative.py`、`audit2-s9-and-smap.py`、`audit2-timerhash.py`、`audit2-s9-corpus.py`、`audit2-subscribe-bp.py`、`audit2-stream-graph.py`、`audit2-docquote-verify.py`、`audit2-decision-mapping.py`、`audit2-verify-verdict20.py`、`audit2-pytest-forms-rerun.py`、`audit2-pytest-forms-pin.py`、`audit2-forms-selection.py`、`audit2-run-verify.py`（主仓库零改动，篡改均在内存 deepcopy 或 `%TEMP%` 隔离副本；本轮所有新增文件仅为证据与探针，未改动任何受控/已锁定/待审批文件）。
3. **本轮补测（10:29–11:21）**：S9 文档语料逐字复核（7 份文档的背压条款行号，**35/35 命中**）、18 份流契约 + 28 个订阅条目全表、订阅级 `backpressure` 读取点 0 处、`deliver()` 丢弃 `publish()` 返回值；并**带 command/cwd/env/start/end/exit_code 头**重跑全部命令（`rerun-*.txt`、`rerun-pytest-forms-headed.txt`、`rerun-pytest-forms-pinned.txt`）：443 passed（exit=0）、`-k form` 133 passed（exit=0）、loc 6 项 OK（exit=0）、lock 8 个文件失败（exit=1）、`check` ok（exit=0）、`verify` ok（exit=0）。**独立复核 VERDICT-20 两条新事实（`verify-verdict20.txt`）成立**。结论不变：**未验收 / 暂扣**。
4. **审核闭环（VERDICT-20）**：独立固定审核员已就本报告 §2.2.1/§四 B2/§五 出具裁决（`v2/evidence/audit/VERDICT-20-s9-stage2-round2.md`，142 行）：S9 维持「未通过（技术缺口）」**成立**；「0 处→1 处」**不削弱**；S9 状态标签应记「**已定未通过（技术缺口）**」而非「未证」；本报告 §2.2.1 事实与数字**复测一致**；L94 的「S9 未证」措辞**归类错误**（三项注入属 L357）**已更正**；另登记 `counters.out` 谎报、4 处注释声称 S9 完成、`dashboard_view` 自认。审核员结论：**维持 VERDICT-18 §三，阶段 2 未验收 / 暂扣**。
5. **审核闭环（VERDICT-21，第二轮）**：审核员就《暂扣解除方案》出具 `v2/evidence/audit/VERDICT-21-stage2-release-plan.md`（303 行）：结论**维持 VERDICT-18 §三 / VERDICT-20 —— 阶段 2 未验收 / 暂扣；阶段 1 前置锁：红**。四项裁决为「1 成立 / 2、3、4 部分成立」，无一项不成立，但明确「**部分成立不是放行**」。本轮据其更正：① 本报告 L193 的两处误述（`core/protocol.py`「不在锁内」、C 覆盖「4 个」）；② 方案的两处文档归属误引（`27e47a` 是 **v1.4** 不是 v12.0；`8121c1` L208 是标题、非背压归属原文，正确出处是 `549a15` L208）；③ 方案对 `v2/spec.md` L276 的**语义反转**（该行是否定句、属阶段 0 边界声明，不能作为 ST2 映射依据）；④ 方案对 `DECISION-U15` §3/§5 的**章节误引**（该单无「测试计划」「风险」章节）；⑤ 新增 §四.B 第 7 项与 §四.C 第 0 步（`lock.py` 判不出七组外已批准文件）。**lead 已独立复现该项**（`r26-lock-diskhash.txt`、`r26-bc-reachability.txt`），不是转述。
6. **r27 轮补测（2026-12-16 15:12–15:36，全部带 command/cwd/start/end/exit_code 头）**：证据在 `v2/evidence/stage2/`，探针在 `v2/evidence/audit/`。七条：
   - **T2-8 实测**（`r27-t28-bytes.txt` 15:19:38–15:19:39 exit=0、`r27-t28-provenance.txt` 15:20:29 exit=0、`T28-BYTES-FINDING.md`）：`generate()` 重跑 14/14 逐字节一致、`hash:` 行 14/14 自洽、`verify_artifacts` 不匹配清单 `(空)` → **R12 第一次被真正执行**；另一份编码器重算 14/14 一致；**比对器分辨力 6/6**（5 类变异 + 1 阴性对照）。**但**：该编码器作者写它前已读过 `v2/pipeline.py`/`v2/meta/assemble.py` → **不是独立/盲写**，证据头已写明。
   - **两条新增否定性实测**：① `MetaBody._generated()` 键集 `['flat','id','version']` vs `pipeline.artifact_source()` 需要的 `['children','definition','source']` → **缺口三键全缺，元统一体输出不能喂给 artifact_source**；`v2/meta/*.py` 里 `write_text`/`artifact_source`/`generated.txt` 命中 **0 次** → **「6 统一体全部由元统一体生成」按字面未通过**。② 产物第 4 行 `// generator: meta.self v1.0.0` 是 `v2/pipeline.py` **L53 硬编码 f-string**（无占位符），`pipeline.py` **不读** `meta.self` 版本号 → **署名不是运行时事实**。
   - **32 形态表带命令头重跑**（`r27-forms32.txt`）：`test_stage2_fullspace.py` **75 passed in 6.70s exit=0**（15:23:12）；显式 node id 聚焦 4 条 + `test_ui_visualization.py` **15 passed in 1.02s exit=0**（15:23:52）。替代两组缺命令头的历史证据。
   - **S1–S15 / SC1–SC10 覆盖矩阵**（`r27-semantic-matrix.txt` 15:30:56 exit=0，探针 `s27-semantic-matrix.py`）：336 个 `def test_*` 按函数 docstring 归属统计 → **S9 强=0 弱=0（15 语义里唯一连「声称」都没有的）**；S11/S12/S15 强=0（只在模块头 —— 断言体分别在 `test_stage2_delete.py`、`test_compile_elimination.py` L45–128、`test_dashboard_view.py` L513/526/539/553；矩阵只能证明「有没有人声称」，不能证明测没测到）；SC1–SC10 全部 ≥1 强命中。
   - **活画布截图**（`r27-canvas.txt`、`r27-canvas-panels.txt`，`r27-canvas.png` / `r27-canvas-gate.png` / `r27-canvas-protocol.png`）：六件事行 14/14 绿（同图 2 张卡带红框，见 §六.2）、图元 308、**HUD 两次采样帧哈希不同（活画布）**；闸门/开关覆盖层渲染 14 行 `F28 闸门过 M1✓…M11✓`；协议表面板 742 字符含 R1–R16 + F00–F31；**pageerror = 0**。**新发现**：闸门/开关是**画布图元覆盖层**（`terminal.js` L23 `showGate`、L61 `gate.` 前缀过滤），不是 DOM `#panel-body`。
   - **`lock.py` 的闸从「两道」更正为「三道独立闸 + `pending` 必须为空」（旧文「四道」已按 VERDICT-22 §三.7 对齐 r27c 结论）**（`r27b-decision-files.txt` 15:39:15 exit=0、`r27c-lock-gates.txt` 15:36:00 exit=0、`r27e-approval-combos.txt` 15:40:27 exit=0）：见 §四.B 第 7 项。**并更正我上一轮的错算**：C 的七组外是 **4 条真实路径 + 2 条描述串**（不是「6 条组外」）；「只批 A 就绿」**不成立**（是 `exit=2`）。
   - **S9 A2 补丁在沙箱成形但未入工作区**（`%TEMP%\s9-a2-sandbox\out\s9-a2.patch`，**最终版 15:53:58 44610 字节**，sha256 `66b9415b…`；副本 `v2/evidence/stage2/s9-a2-sandbox.patch`；报告 `v2/evidence/stage2/s9-a2-sandbox-REPORT.md` 523 行）。**lead 独立核对发现并实测的缺陷共 5 条，均已由 s9-a2 修掉并配回归测试**（证据 `r27f-s9-sandbox-lead.txt`）：
     1. `Engine.snapshot()`/`Engine.restore()` 从不调 `bus.snapshot_state()`/`bus.restore_state()` → 7 号用例只测 Bus 自洽，**不是**「引擎快照→恢复→续跑」。第二版已接：`BUS_SNAPSHOT_ID = "$bus"`，`snapshot()` 多 put 一条、`restore()` 里 `if BUS_SNAPSHOT_ID in self.snapshots.ids()` 调 `bus.restore_state(...)`。
     2. 补丁路径 `a/a/v2/... b/b/v2/...`（多一层）→ 第二版改为 `a/v2/... b/v2/...`；lead 在仓库根实测 `git -c core.autocrlf=false apply --check -p1` → **exit 0**。
     3. **记账恒等式 drain 后破账**（lead 实测 cap=4 推 5 条：push 后 `sent=4 blocked=1` 和=5 ✓，`next_batch()` 后 `sent=5 blocked=1` 和=**6** ≠ 5 ✗）→ 修后恒等式改用瞬时量 `pending`：`sent + pending + dropped == pushed`，drain 前后都 = 5；新增 `pushed`/`promoted`/`overflow`，`blocked` 降为过程计数不参与恒等式。
     4. **`pending_block` 无界 → 违 I14**（lead 实测 cap=4 推 10000 条 → `pending=9996`）→ 修后 `pending_capacity` 缺省 = `capacity`，溢出拒绝并记 `dropped`/`overflow`；实测 `pending=4, overflow=9992, dropped=9992`，恒等式仍 = 10000。
     5. **`restore_state()` 不恢复 `subscriptions`**（lead 实测快照 `{'s':['bodyA']}` → 恢复后 `{}`）→ 修后恢复 `{'s':['bodyA']}`，`subscribers('s')==['bodyA']`，恢复后 publish→next_batch 真能投出。
     6. **跨快照 E6「同一引用」不成立**（lead 实测 `is 原对象 = False`、等值 `True`）→ s9-a2 已如实改写 docstring 并钉死（同轮 fan-out 仍 `is` 同对象，跨快照边界是等值新对象）。
     7. **第二处钉住测试失效（s9-a2 新发现，lead 已独立复测）**：`test_dashboard_view.py:864` 的 `assert b_block.stats()["s"]["dropped"] == 0`；cap=4 推 10 条后 block 实测 `dropped=2 overflow=2 pending=4`（lead 复测：`L864 block.dropped==0 ? False`）→ 该断言被 L825 的提前中止掩盖，L825 放行后必接着红。**未改该测试任何一行。**
   - **沙箱全量实测（lead 亲自跑，`%TEMP%\s9-lead-full2.txt`，15:52:26–15:57:29）**：`5 failed, 451 passed in 303.02s`，exit=1。数字自洽：443 基线 + 13 新测试 = 456 collected；456 − 5 = 451。5 条失败 = 4 条沙箱无 `.git` 的治理测试（基线既有，与补丁无关）+ 1 条**预期转红**的 `test_subscribe_backpressure_is_not_wired_into_engine`（L825 断言 `Bus.subscribe` 签名恰为 `["self","body_id","stream_name"]`，补丁加了第三个可选参数）。**沙箱内新测试单跑 `13 passed in 0.20s exit=0`。**
   - **沙箱 loc（cwd=沙箱/v2）**：engine **332 → 428（+96；`bus.py` 87→173、`engine.py` 109→119）**；meta 657 / seed 157 / formation 286 / body_form 104 / stub 27 不变 → **「引擎零改动」字面差距从 4 行（timer）扩大到 +96 行**。
   - **生产配置下背压可达性 = 0（lead 独立复测，与 s9-a2 §8 一致）**：8 步×4 轮真实 `spawn()` → 18 条流 **0/18 曾触及背压**、`total dropped=0`、结束时 `queued=1`、最大 `sent=45`（`dashboard.frames`，容量 256）；28/28 订阅条目带 `backpressure` 且 28/28 与流契约一致（0 冲突、0 缺失）；**`pendingCapacity` 显式声明 0/18**。→ 机制正确但**在生产里永不被触发**，`block` 与 `drop` 的差异只在单测小容量场景可观测。


### B. 须人类决策 / 人类动作（lead 不可替代）

| # | 事项 | 需要谁做什么 | 影响 |
|---|---|---|---|
| 1 | **DECISION-B / C 审批**（A 另列） | B/C 各需 **≥2 名非作者人类审批人**（`approvers: []`，均 `pending`）。lead 不自批、不伪造审批人 | 不批 → 当前 8 个 MISMATCH 文件持续红（8/8 全部落在 B/C 的 `changed_files` 内，`decision-mapping.txt`）→ 阶段 1 前置锁不绿 → 阶段 2 不能验收。B 还包含 `engine/timer.py` 的 4 行，是「引擎零改动」字面不成立的直接原因 |
| 1a | **DECISION-A 审批 / 回退** | 需 **≥2 名非作者人类审批人**（`approvers: []`，`pending`）。**实测更正**：`core/protocol.py` 磁盘 `sha256=02c3231e…` == 锁条目 == `HEAD`（`c0d6374`），`core/*` 当前 **MATCH**——该位序修复与含新哈希的锁是**同一次基线提交**入库的（DECISION-A `process_violation` 自述「先改后封」）。故 **A 不批不会让锁变红**；它是治理欠账：人类须二选一——追认（批准 A），或按 A 的 `rollback` 回退并连锁按治理流程重封锁 |
| 2 | **S9 背压缺口** | 需所有者裁决方向：(a) 实现真正的上游反压（引擎 `publish` 把信号回传产出体 / 流实现强制阻塞），或 (b) 修改文档口径承认「仅计数+丢弃」 | 属技术实现工作；但改 `v2/engine/` 会再触发冻结锁与 DECISION 流程（引擎零改动条件） |
| 2a | **S9 路径 A2 的 5 个裁决点**（沙箱补丁已成，`s9-a2-sandbox-REPORT.md` §6，lead 未替选） | (A-1) I14 的 `Q_s` 是否包含 `pending_block`（现为 `pending_capacity = capacity`，在途最多 2·cap；`pendingCapacity` 显式声明 **0/18**）；(A-2) 订阅项 `backpressure?` 归属（`379502` L39 与 L139 文档内张力，现取「流契约权威 + 订阅项只能复述，冲突即拒绝」）；(A-3) **block 溢出即拒绝投递是否符合 E7**（「有界优先于不丢件」）；(A-4) 是否接受 engine **332→428**（+96 行，`engine 零改动` 字面更不可能）；(A-5) 是否批准重写 `test_dashboard_view.py` 的 L825 与 L864 两处断言 | 5 条全部未裁 → S9 维持未通过；A-3 是本次补丁的**核心取舍**（block 在 pending 满时也会丢件） |
| 3 | **ST2 退出条件 → 阶段 2 门禁的映射** | 裁决：是否以 ST2 的 6 体/15 语义/10 场景作为阶段 2 验收条件；`tick_source`/`factor_calc` 是否接受等价物映射 | 决定 §2.2 的「未通过（字面）」是否转为通过 |
| 4 | **T2-8** | 决定是否需要手写 vs 生成字节比对；若需要，需授权新增一份手写对照实现 | 不解此条：T2-8 永远「未验证」 |
| 5 | **U15 实现授权** | 批准 `DECISION-U15-gate-operator-layer.md`（提案，未实现） | 不解此条：`check ok` 永久不能证明算子层有效；拟改 `v2/pipeline.py`、`v2/cli.py`、新增 `v2/tests/test_gate_operator_layer.py`；本轮**未触碰**这三处 |
| 6 | **阶段 2 交付物处置** | VERDICT-18 §三 判定暂扣：不得提交/合并 | 需所有者裁决后才可提交 |
| 7 | **治理工具缺陷：`lock.py` 判不出「七组外的已批准文件」** | 需裁决 + 授权其一：(a) 修 `v2/tools/lock.py` 的 `disk_hash()` 使其覆盖 `changed_files` 的七组外文件（改门禁工具本身须另立单）；(b) 把 B/C 的 `changed_files` 裁到七组内、另立单覆盖其余；(c) 明确接受「锁永不为 0，长期停 `exit 2`」。**lead 不改 `lock.py`** | **门禁「锁绿」当前不可达。** 实测（`r26-lock-diskhash.txt`、`r26-bc-reachability.txt`）：`scan()` 只覆盖 7 组 23 文件，`verify()` 的 `disk_hash()` 只从 `scan()` 取值 → 七组外文件 `disk_hash()` 恒 `None` → 命中 L300「已被批准过的文件不在磁盘上（被删除）」。B 的 3 个 + C 的 6 个 `changed_files` 在七组外。**补齐审批人 + 重封锁后 `verify()` 仍 `exit=1`**：只批 B=7 条红、只批 C=6 条、B+C=9 条。<br>**r27 补测（`r27b-decision-files.txt` 15:39:15、`r27c-lock-gates.txt` 15:36:00、`r27e-approval-combos.txt` 15:40:27，均 exit=0）**：① C 的 `changed_files` 有 **2 条不是真实路径**（`'v2/config/bodies/*/body.yaml (14 份，各增 modules 块)'`、`'v2/tests/test_stage2_delay_feedback.py (meta_keys 增 modules)'`），带 glob/中文注释，`decision_files()` 不剥 → 即便获批也必红；② C 的 `sha256_after` 只 7 键 / 12 条 → 5 条未声明哈希，`check_decision_covers` 实算 `check_decision_covers(C)` = 6 条（5 未声明 + 1 `tests/test_gate_switch_viz.py` 哈希不符；VERDICT-22 §三.6）；③ **第三道独立闸**：`check_lock_delta` 需外部基线 `V2_BASELINE_LOCK`，未设即 fail-closed（当前 `None`）→ `verify()` 必 `exit=1`；④ 七组合实测：全批 A+B+C + pending 清空仍 `exit=1` / 9 条「被删除」；**只批 A = `exit=2`（不是绿）**；只批 B = 7 条（3 被删除 + 4 批准后又被改动）；只批 C = 6 条；B+C = 9 条 |

### C. 修复顺序（建议；顺序为工作依赖，审批与验收是完成后的结论事件，非开工前置）

0. **先解决 7（`lock.py` 判不出七组外已批准文件）** —— 否则第 3 步「签署 DECISION-A/B/C → 造锁（`lock.py seal`）→ 用锁校验 exit 0」不可达（这是依赖关系，不是「等人点头才能开工」）。
1. 先修 S9（技术缺口，最硬）→ 重跑全量 + 新增背压语义测试。
2. 再实现 U15（a/b/c 三断言）→ 重跑全量。（**2026-12-18 注**：U15 代码已实现，`cli check` operator_layer ok checked=14、`test_gate_operator_layer.py` 4 passed；审批单仍 pending。）
3. 签署 DECISION-A/B/C（**B 与 C 须同批**）→ 造锁（`lock.py seal`）→ 用锁校验 exit 0（依赖第 0 步）。
4. 补齐 T2-8（若口径需要）。
5. 重跑 `archive.py` 六项 + 生成新证据 → 重新提交审核。

### D. U15 的具体变更计划（仅提案；等待明确决定，本轮未动任何一行）

依据 `v2/locks/decisions/DECISION-U15-gate-operator-layer.md`（status: pending）。

**文件清单（3 个）**

| 文件 | 变更 | 行数估计 |
|---|---|---|
| `v2/pipeline.py` | 新增算子层校验函数（导入 `v2.resources.operators`，对配置里每个 `body.fn` 调 `factory(fn, params)`），结果并入 `check()` 的 `ok` | +~25 |
| `v2/cli.py` | `check` 子命令输出增加 `operator_layer` 字段（a/b/c 结果 + 首个失败详情），`ok` 计算纳入该结果 | +~12 |
| `v2/tests/test_gate_operator_layer.py`（新增） | a/b/c 三条各自的正向 + 注入式反例 | ~90 |

**三条断言（不可裁剪）**

- **a**：`import v2.resources.operators` 必须成功（挡住整文件语法损坏 / 不可导入）。
- **b**：配置里每个 `body.fn` 都必须能被 `factory(fn, params)` 解析成功（挡住未注册名 / 算子被删）。
- **c**：`factory` 对**未注册名字**必须抛异常（fail-closed 自检；挡住有人把 factory 改成返回兜底对象使 b 永久变绿）。

**测试计划**

1. 基线：14 体全部 `fn` 可解析 → `check` 仍 `ok:true`（不得把现有绿变红）。
2. 负向 b：临时副本把 `calc.ma20.fn` 改为 `sdk.definitely.not.registered` → `check` 必须 `ok:false` 且 exit=1。
3. 负向 a：临时副本给 `operators.py` 追加缩进错误（整文件不可导入）→ `check` 必须 `ok:false`。
4. 负向 c：monkeypatch `factory` 返回兜底对象 → 自检必须失败（断言 c 有分辨力）。
5. 回归：`python -m pytest v2/tests -q`（cwd=仓库根）+ `python tools/loc.py`（cwd=`v2/`；注意 `pipeline.py`/`cli.py` 不在 `loc.py` 六个预算内，需确认不会引入新预算超限）+ `python tools/archive.py`（cwd=`v2/`）。

> **cwd 约定（本轮补注）**：`tools/loc.py`、`tools/lock.py`、`tools/archive.py` 的路径解析假定 **cwd=`v2`**；`pytest` 与 `git diff` 假定 **cwd=仓库根**。两个 cwd 不能写在同一句里，照抄会得到 `FileNotFoundError`。每条命令须单列 `cwd=` 并写入证据头。

> **行数叠加（本轮补注）**：`v2/pipeline.py` 与 `v2/cli.py` 在 `git` 里已是**已暂存改动**（`git diff --numstat HEAD` = `6 2 v2/pipeline.py`、`147 21 v2/cli.py`）。U15 的 `+~25`/`+~12` 是**叠加**在这两笔之上的增量，不是全量。

**风险**

- `pipeline.py` / `cli.py` 不在结界锁清单内（U14），改它们不会让锁转红，但**会扩大「门禁本身无锁」的暴露面** —— 需同步登记治理单（U15 已单独立单，理由：便于 `git log` 追溯）。
- 导入 `operators` 到 `check` 会引入依赖：`operators.py` 一旦被改动（哪怕只是运行期参数），`check` 的行为可能变化；须确保 `factory(fn, params)` 对 14 体的当前参数全部成功（已在基线中验证过）。
- 断言 b 若只按 `fn` 名查表而不真正实例化，仍可能漏掉算子内部错误（VERDICT-15 §1.3 已指出「单个算子内部写错同样绕过 check」）；建议 b 至少走一次 `factory` 调用，必要时补一条轻量自检。
- 本轮**未实现、未改动** `v2/pipeline.py`、`v2/cli.py`、`v2/tests/test_gate_operator_layer.py`（U15 未获批，遵守「不得修改其列出的文件」）。

---

## 五、结论

**阶段 2：未验收 / 暂扣。**

> **审核闭环**：本报告 §二/§四 B2/§五 已由独立固定审核员复核，裁决见 `v2/evidence/audit/VERDICT-20-s9-stage2-round2.md`（142 行，2026-12-16）。审核员结论：**维持 VERDICT-18 §三，阶段 2 未验收 / 暂扣**；S9 维持「未通过（技术缺口）」成立，状态标签应记「**已定未通过（技术缺口）**」而非「未证」。本报告已按其裁决更正 L94 归类（三项注入属 L357）、补登 `counters.out` 谎报与 4 处注释声称 S9 完成、并补齐 `pytest-forms` 的命令头与选中集合证据。

| 类别 | 项 |
|---|---|
| **通过** | 32 形态表的位模式 + 合法性列（32/32、0 差异）+ 位权复现 + 8/32 元验收（**整表判定已按 VERDICT-22 §六 下调为「部分通过 / 未验证」，见 §六.3**；r27 带命令头重跑：`r27-forms32.txt` 15:23:12 全量 75 passed in 6.70s exit=0；15:23:52 显式 node id 4 条 + `test_ui_visualization.py` 15 passed exit=0；含「按列标题顺序取位只复现 8/32」的元验收，证明有鉴别力）；SC1–SC10（带映射，`r27-semantic-matrix.txt` 全部 ≥1 强命中）；删除检验（7 原文 + 1 推导，口径披露）；快照恢复续跑；重放字节一致；定时序列确定；模块开关 M1–M11 编译期消除；闸门/开关同步可视化（**r27 活画布截图**：`r27-canvas.png` 中 14 张卡的「六件事」行全绿（14/14）；**但同图另有 2 个红框** —— `dashboard_view` 与 `signal_pool`（`#e74c3c`、红字「已输出 N 条，但无订阅者」；见 §六.2）；`r27-canvas-gate.png` 14 行 `F28 闸门过 M1✓…M11✓`、`r27-canvas-protocol.png` 面板 742 字符含 R1–R16 + F00–F31、HUD 两次采样帧哈希不同、pageerror=0）；14/14 产物带 generator 头；**T2-8 的「字节一致」**（`r27-t28-bytes.txt` 15:19:38 exit=0：`generate()` 重跑 14/14 逐字节一致、`hash:` 行 14/14 自洽、`verify_artifacts` 空清单 → **R12 第一次真被执行**；另一编码器重算 14/14；比对器分辨力 **6/6**。**但见下一行**） |
| **未通过** | S9 背压（未反压上游，仅计数+trace+静默丢弃，**且 `counters.out` 谎报投递、账目差额 4**；4 处注释与 1 处配置注释声称 S9 完成，与事实矛盾；**`r27-semantic-matrix.txt`：336 个 `def test_*` 里 S9 强=0 弱=0 —— 15 语义里唯一连「声称」都没有的**）；引擎零改动（`engine/timer.py` 4 行改动，DECISION-B pending）；6 统一体字面（`tick_source`/`factor_calc` 不存在，仅等价映射）；U15 算子层门禁（断言 a/b FAIL）；元统一体 diff=0 全局口径（仅归因口径成立，且 `GATE-STATUS.md` §3 数字过期）；**「6 统一体全部由元统一体生成」按字面不可满足**（`r27-t28-provenance.txt` 15:20:29 exit=0：`MetaBody._generated()` 键集 `['flat','id','version']` vs `artifact_source()` 需要 `['children','definition','source']` → 三键全缺；`v2/meta/*.py` 里 `write_text`/`artifact_source`/`generated.txt` 命中 0 次；产物第 4 行是 `v2/pipeline.py` **L53 硬编码 f-string**，不读 `meta.self` 版本号） |
| **未验证** | T2-8「**手写** vs 生成字节一致」的**「手写」二字** —— 字节一致已实测（见上），但仓库**无手写对照体**且补一份与 A5/E3/P7/R2/R3 四条逐字冲突，故 ST2 T2-8 字面三词里「手写」不成立 → **整条仍记未验证 / 待人类决策**（`T28-BYTES-FINDING.md` §3） |
| **待人类决策**（2026-12-18 读作「待定口径 / 待完成动作」） | DECISION-A/B/C 审批（各需 ≥2 非作者人类）；S9 修复方向（改实现或改文档口径，**非补证**）；ST2→阶段 2 映射裁决；T2-8 是否必需；U15 授权；暂扣交付物处置；`lock.py` 七组外缺陷处置；`V2_BASELINE_LOCK` 基线供给；S9 A2 的有界 vs 不丢件取舍（A-1…A-5）；**VERDICT-22 §十 新增 3 项**：`seal` 是否支持多审批单（或合并 B/C 的 `changed_files`）、C 的 2 条描述串如何处置、画布红框与「14/14 绿卡」的语义统一 |

**阶段 1 前置锁：红**（`LOCK_MISMATCH` exit=1；`archive.py` 5/6 FAIL lock）。

> **锁「绿」当前不可达（本轮新增，已实测）**：即使人类补齐 B/C 的审批人并重封锁，`verify()` 仍返回 `exit=1` —— 因为 B/C 共有 **9 条 `changed_files` 落在 `lock.py` 的 `SEALED` 七组之外**（B 3 条：`cli.py`、`runtime/spawn.py`、`config/bodies/term.display/body.yaml`；C 6 条 = 4 条真实路径 `tests/test_module_switch.py`、`tests/test_compile_elimination.py`、`tests/test_gate_switch_viz.py`、`evidence/stage2/GATE-STATUS.md` + **2 条根本不是路径的描述串** `'v2/config/bodies/*/body.yaml (14 份，各增 modules 块)'`、`'v2/tests/test_stage2_delay_feedback.py (meta_keys 增 modules)'`），而 `verify()` 的 `disk_hash()` 只从 `scan()`（7 组 23 文件）取哈希，七组外一律被判「已被批准过的文件不在磁盘上（被删除）」。**r27 追加实测**（`r27b`/`r27c`/`r27e`）：第三道闸 `check_lock_delta` 需外部基线 `V2_BASELINE_LOCK`，未设即 fail-closed（当前 `None`）；七组合逐一实跑，**A+B+C 全批 + pending 清空仍是 `exit=1`/9 条**，**只批 A 是 `exit=2`（不是绿）**。故「阶段 2 锁状态绿」这一门禁在修好 `lock.py`、或裁剪 `changed_files`、或裁掉那 2 条描述串之前**不可达**；当前存在的是三态而非两态：`exit 1`（不一致）/ `exit 2`（一致但有待审批）/ `exit 0`（绿）——但三态只在设了 `V2_BASELINE_LOCK` 且锁差量清白时可达，真实仓库当前唯一可达的是 `exit 1`（fail-closed）。**闸数口径更正（VERDICT-22 §三.7）**：`r27c-lock-gates.txt` 结论为「实际有**三道**独立闸」（8 MISMATCH；七组外/描述串；`V2_BASELINE_LOCK` fail-closed），旧文本的「四道」说法以「三道独立闸 + pending 必须为空」为准。**第 4 条硬阻断（VERDICT-22 §四 新增，lead 已独立复现，`r29-verdict22-facts.txt` 18:25:58）**：`seal --decision` 只接受**一张**审批单（`lock.py` `seal(decision_id: str | None)` L395、`main` L439–445 只解一个 `--decision`；`verify_staged.py` 的 `V2_SEAL_APPROVAL` 同样单值），而 8 个 MISMATCH 被 B 覆盖 6、C 覆盖 6、A 覆盖 0（B 缺 `meta/assemble.py`、`seal/formation.py`；C 缺 `engine/timer.py`、`terminal/server.py`）→ 即使人类补齐审批人并批准 B/C，也**无法用一张单完成重封锁**。证据：`v2/evidence/stage2/r26-lock-diskhash.txt`、`r26-bc-reachability.txt`、`r27b-decision-files.txt`、`r27c-lock-gates.txt`、`r27e-approval-combos.txt`、`r29-verdict22-facts.txt`。

> **本轮另两条否定性实测（r27，均带命令头 exit=0）**：① `r27-t28-provenance.txt` 15:20:29 —— `MetaBody._generated()` 每项键集 `['flat','id','version']` vs `pipeline.artifact_source()` 需要 `['children','definition','source']`，**三键全缺**；`v2/meta/*.py` 中 `write_text`/`artifact_source`/`generated.txt` **命中 0 次**；产物第 4 行 `// generator: meta.self v1.0.0` 是 `v2/pipeline.py` **L53 硬编码 f-string**（无占位符），`pipeline.py` **不读** `meta.self` 的版本号 → 「6 统一体全部由元统一体生成」按字面**未通过**，能记「通过」的只有「头行声明存在」。② `r27-t28-bytes.txt` 虽把「字节一致」测到 14/14 + 分辨力 6/6，但编码器作者**写它前已读过 `pipeline.py`/`assemble.py`** → 证据文件头自述**不是独立/盲写**（`T28-BYTES-FINDING.md` §0）；其价值在分辨力自检，不在独立性。

> 依据审核方常设规则（VERDICT-14 §六、VERDICT-15 §3）：门禁本身不可信时，它报的「绿」不构成任何通过依据。因此 `check ok` / `verify ok` / 443 passed 均未被用作阶段验收依据。**S9 的判定依据是代码事实与逐字原文的直接矛盾，不是任何测试绿的推断。**

---

## 六、r29 更正账（VERDICT-22 落盘后，2026-12-16 18:1x–18:29）

- **VERDICT-22 落盘**：`v2/evidence/audit/VERDICT-22-stage2-final-supplement.md`。审核方运行时自 16:51 起失去 `F:` 读写（`outside worktree root`），全文由 lead 逐字转抄（文件开头有转交说明）；审核方裁决原文未改一字。
- **本报告被指出的 7 处缺陷，已逐条就地改正**：
  1. §2.1 旧句「pinned 选中集合含 `test_three_representations_agree`」为假 → 已改写（`forms-selection.txt` 实记 `in A=False in B=True`；pinned 文件只有计数无选中清单）。
  2. 原 L196 的 `133 passed, 307 deselected` → **133 passed, 310 deselected**（133+307=440≠443）。
  3. §2.1「32 形态表与 v21.0 逐字一致 = 通过」→ **部分通过 / 未验证**。
  4. §2.1「三种表示等价 = 通过」→ **部分通过 / 未验证**。
  5. 闸数「四道」→ 按 `r27c-lock-gates.txt` 结论记为**三道独立闸**（另 `pending` 必须为空）。
  6. §五 通过 list 的「14/14 绿卡」→ 补「同图另有 2 个红框」。
  7. §五 待人类决策 → 补 9 项 + VERDICT-22 §十 新增 3 项。

### 六.1 审核方 5 项新发现（lead 独立复现，`r29-verdict22-facts.txt` 18:25:58 exit=0）

| # | 发现 | lead 复核 |
|---|---|---|
| 1 | **`seal --decision` 只接受一张审批单**（`lock.py` L395 `seal(decision_id: str | None)`、`main` L439–445 只解一个 `--decision`；`verify_staged.py` 的 `V2_SEAL_APPROVAL` 单值） | **成立（读码确认）**；8 个 MISMATCH 被 B 覆盖 6 / C 覆盖 6 / A 覆盖 0（B 缺 `meta/assemble.py`、`seal/formation.py`；C 缺 `engine/timer.py`、`terminal/server.py`）→ 「重封锁」在流程上无单张可行路径 |
| 2 | **画布上有 2 个红框**（`dashboard_view`、`signal_pool`）却记「14/14 绿卡」 | **成立（配置实测）**：`subscribe` 28 条 / `produce` 15 条；产出流里 0 订阅者**恰为 `dashboard.frames`、`pool.signals`**，另 13 条 ≥1 订阅者。链：`cli.py` L208–214 规则 3 → `meta_body.py` L132/L164 只按六件事计绿 → `canvas.py` L154–160 仍按 `severity=="错误"` 画红框（`#e74c3c`）；`cli.py` L42 规则 3 属 `ERROR_RULES`，所以框是红的 |
| 3 | **「每张卡渲染形态号」不实** | **成立**：`canvas.py` 与 `terminal.js` 中 `form_number`/`form_label`/`form_name` 命中各 0（`canvas.py` 只在 L71 闸门浮层渲染形态号）→ 方案 §10 卡片字段清单须删「形态号」 |
| 4 | **`check_decision_covers(C)` = 6 条问题**（不是 3 条） | **成立（lock 模块实算）**：`changed_files` 12 条、`sha256_after` 7 键 → 5 条「未声明有效目标哈希」+ 1 条 `tests/test_gate_switch_viz.py: 内容哈希与审批单不符（批准后又被改动）`（根因：该文件不在 `scan()`，`hash_of()` 得 None） |
| 5 | **`artifacts/factor_ma20.jsonl` 15:28:35 被改写** | **成立**：见 §六.5 |

### 六.2 「14/14 绿卡」的正确写法

`r27-canvas.png`（1600×950）的 14 张卡「六件事」行 14/14 为绿（`#2ecc71`），**同图另有 2 张卡带红框**：`dashboard_view` 与 `signal_pool`（`#e74c3c` 框 + 红字）。`r27-canvas.txt` / `r27-canvas-panels.txt` / 方案文本中「红框」「断流」「流断开」命中 0 → 本报告此前的「14/14 绿卡」措辞漏了这两个红框，现按事实补全：**六件事判定 14/14 绿，异常标牌 2 红框**。

### 六.3 32 形态表（部分通过 / 未验证）

- **通过**：5 个位模式列 + 合法性列 32/32、0 差异；位权复现；旧错误位序精确复现 **8/32**（元验收）；`form_table()` 32 行、30 合法全过阵、F00/F16 被拒。
- **未验证**：`-k form` 选中的 133 条**不含** `test_bit_weights_reproduce_all_32_documented_rows`、`test_original_wrong_bit_order_would_fail`、`test_documented_single_field_anchors`、`test_three_representations_agree`（恰是「位权正确 + 有鉴别力 + 锚点 + 三种表示等价」的全部支点）→ 「与 v21.0 逐字一致」「三种表示等价已被覆盖」不成立。
- **缺陷**：名称列 F00/F16 与 `fd6d81.txt` L138/L154 不一致 30/32（文档「纯惰性」「纯状态」；实现 `FORM_NAMES` 两者均为「无能力且无 children」；`V21_FORM_TABLE` 无名称列）。

### 六.4 审核方被中断的三项读数（lead 代测）

1. `lock.py` `verify()` 判定顺序（L271–320）：审批单状态非法 → exit 1；逐文件 disk hash（七组外 None 即「已被删除」）→ exit 1；`check_lock_delta()`（`V2_BASELINE_LOCK` 未设即 fail-closed）→ exit 1；`pending` 非空 → exit 2；否则 0。
2. `s9-a2-sandbox-REPORT.md` = **523 行 / 27985 B**；`s9-a2-sandbox.patch` = **866 行 / 44610 B**。
3. **逐流容量表（18 流，实读 `v2/config/streams/*.yaml`）**：4096×8、256×3、2048×2、1024×2、8192×1（`engine.to_bus`）、64×1（`meta.render.frames`）、16×1（`engine.runtime`）；背压分布 block 15 / drop 3（`dashboard.frames`、`engine.runtime`、`meta.render.frames`）。完整逐名表见 `r29-verdict22-facts.txt` §三。

### 六.5 `artifacts/factor_ma20.jsonl`

`v2/artifacts/factor_ma20.jsonl`：0 字节（git-ignored 运行期落盘物），mtime **2026-12-16 15:28:35**（15:28 是截图轮，测试/探针写入）。它不是交付物（非 `*.generated.txt`），但本轮「未改任何产物」的措辞须限定为「未改任何 `artifacts/*.generated.txt`」。

### 六.6 未改事项（权限边界）

本轮只改两份文本 + 新增 `VERDICT-22` 落盘 + 新增 `r29-verdict22-facts.txt` 证据；**未改**任何实现、配置、锁、审批 JSON、`*.generated.txt`；未提交、未合并、未重封锁。VERDICT-22 结论维持：**阶段 2 未验收 / 暂扣；阶段 1 前置锁：红；S9 未通过（技术缺口）。**

### 六.7 审核方复核（VERDICT-22 附1）

`v2/evidence/audit/VERDICT-22-附1-r29复核.md`（5731 B，19:52:26，sha256 `1edde9b479c01527…`，`??`）由审核方自行落盘。裁决：**已核 —— VERDICT-22 转抄保真（26/26 关键句）、7/7 处文本缺陷已消解、5/5 项新发现入账、r29 代测三项读数可替代被中断读数、`r27c` 文末更正条已核**；仍存 2 处非实质缺陷：把 `canvas.py` 拼错（旧文写 can-`vms`）与 `r27c` 标题 L2 仍写「四道」—— 本轮均已改（拼写 3+5 处改正；标题加注，原读数不动）。审核方结论维持：**阶段 2 未验收 / 暂扣；阶段 1 前置锁：红；S9 未通过（技术缺口）；32 形态表部分通过 / 未验证。**

### 六.8 r29b 更正：L357 三项注入并非「未执行」

- 2026-12-15 stage2-dashboard 已按 VERDICT-16 §五 真做三条注入，并固化 2 个注入测试（① L703 / ② L748）+ 1 个阴性对照（L688）；③ 无测试（记为不可证）（`v2/evidence/stage2/REPORT-dashboard_view.md` §5.2，13:27:41；`test_dashboard_view.py` 文件 mtime 12-15 13:18:26）。
- `VERDICT-17` §一（12-15 14:34:35）复测 3 passed / 397 passed，**接受改判：L357「成立（限定）」** —— 含义为「该断言有分辨力，且当前实现下无此缺口」；① 是测试直接改 `engine.bus.subscriptions` 构造，不是视图自身行为；③② 不作依据。
- 本报告原 L103/L115 写「本轮仍未做」「三项均未执行」—— **不实**（把「审核轮未重做」写成了全仓未做）。已在 §2.2.1 改正并补本轮复测：`pytest v2/tests/test_dashboard_view.py -k injection -q` → 3 passed / 25 deselected（2026-12-16 20:2x，exit 0）。
- 不改变任何裁决：S9 维持「已定未通过（技术缺口）」；阶段 2 未验收 / 暂扣；阶段 1 前置用锁校验 exit 1 / 8 MISMATCH（原文写「前置锁红」，按 `v2/spec.md` §10 改写）。

### 六.9 审核方复核（VERDICT-22 附2，r29b）

`v2/evidence/audit/VERDICT-22-附2-r29b复核.md`（5412 B，20:35:53，sha256 `7042720029fe0d13…`）由审核方自行落盘。裁决：**a) 事实链成立**（审核方独立复跑 `-k injection` → 3 passed / 25 deselected）；**b) 更正文本未夸大**；**c) 他处无同类不实语句**；**d) 裁决不改变**。指出 2 处措辞不精（本轮已改）：① L117「容量永不溢出」未带 `capacity=0` 实测 `dropped=0`、机理未解释的注；② §六.8「3 个测试 + 阴性对照」应为 2 个注入测试 + 1 个阴性对照、③ 无测试。另见既有遗留：`v2/evidence/stage2/GATE-STATUS.md` L323「S9 成立」仍与 VERDICT-20/22 冲突（本报告 §2.2.1 已登记该句为不准确表述，未改原文件）。
