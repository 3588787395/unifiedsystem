# 任务 20 进度文件（第二任开发 e7bcbfb8，接替首任 33f8e2ca）

## 终态一（2026-11-22 05:52 +08:00）：触发幽灵交付协议停止，报告已发主代理

**触发条款**：简报「发现矩阵/测试出现非你写入的任务 20 痕迹（前任幽灵交付）→停下报告主代理勿冲突写入」。
**事实**：本会话进行中出现活跃并发任务 20 写入者（当时身份未知）。
**我的处置**：零冲突写入（未碰 run.py/tests/矩阵/ui/engine 任何字节）；未跑全套件（写入者飞行中，跑出结果必误导）；研究证据全部落本文件；报告已 send_message 主代理（session-8889f3cf）。

## 终态二（主代理 2026-11-22 05:58 裁定，我 06:01 记入）：写入者＝33f8e2ca（首任，伪死），我转入待命

- **裁定要点（主代理原文归纳）**：
  1. 写入者身份＝33f8e2ca（任务 20 首任开发）。02:00『失败』通知为**伪死**——与 2026-11-21 21:18 同机制（该次 failed 通知后实存活并于 00:45 交付任务 19 全案）。02:00-05:42 其处于纯分析段（零写入≠死）——判死错误在主代理；我触发幽灵协议完全正确，避免双写冲突。
  2. 我转入**待命**：对该仓库零写入维持永久（本文件保留为我的验证台账/继任锚点，可续记）。唯一再激活路径＝主代理明示：**(i)** 写入者真死→我凭本文件＋其半成品继任收尾；**(ii)** 主代理裁我对其交付做终验前验证。二者之外勿动仓库。
  3. 我的独立复核成果已中继写入者，其终报自查按此核：pop_due :224-240 语义纠错（payload.next_ts＝本次到期时刻，lag 直取勿减 interval；回测 lag∈[0,advance_step) 非恒 0）＋F-EVT-07 处置方向（envelope 八字段固定/A#34 开放非裁定/config 流级映射＝硬凑→保持 ❌ 加固）。
  4. tasks.md 05:37:55 mtime＝主代理簿记（任务 20 条目＋依赖行），非第三方写入。
  5. 我已核的 5 行设计终局结论（处置注均在、无新证据推翻）随写入者终报由审核 4cb0a254 复核，无需我重复。
- **待命纪律（06:01 起生效）**：除本文件外零写入；不跑全套件；不监控不忙轮询写入者（主代理负责监视）；再激活仅凭主代理明示。

## 终态三（主代理 06:33 启用再激活路径 (ii)，06:38 记入）：转任任务 20 终验审核员

- 原审核 4cb0a254 会话失效（任务 19 终验后空闲不可续）→ 主代理裁我转任终验审核员；零写入纪律解除（限审核所需）；开发 33f8e2ca 已交终报转空闲可续——我审其交付，判 FAIL 则整改项退其执行，我不做实现改动。
- 审核范围八项（任务 19 终验同口径）：①F-OBS-06 :187 翻行五要素＋(a)(b)(c) 语义闭环（修正后 dwell 基点＝stage_ts、expire 基＝entered_ts、负 lag 边界测试覆盖）②F-EVT-07 :22 保持 ❌ 加固三处落笔（:22/:521/:28）成立性 ③5 行设计终局零改动复核（F-STR-09 引 run.py:559-566 在插入段 :906 前，行号无漂移——待核）④矩阵链守恒亲算 250/54/7/9→251/54/6/9＝320（§1 :10＝113/27/6、§1.9 :178＝4/5/0、§8.1 :508/:515、勘误 11 :548、总行 548）⑤套件双口径亲跑（unittest discover＋pytest ≥1306，输出落文件读尾；核实 [E-PORT-11] 尾行＝tools/refactor.py:90 既有 print 缓冲滞后）⑥红线零字节 mtime 实证（engine/sdk/formulas/bodies/config ＜ 05:42）⑦m5 11512 不变＋无视觉面无截图主张 ⑧披露行 F-OBS-08 :189（交叉引用更新行 ⚠️ 不动）/F-STR-06 :39 未动。
- **06:38 主代理紧急撤回终验委托**（撤回于 06:38 发出，送达时我 06:44-06:46 首批审核动作已执行完毕）：委托前提有误——『4cb0a254 unavailable』系主代理误拼完整 UUID（前缀对、后段拼错），真实审核员 4cb0a254-db92-48c9-92d5-d72182760341 存活且可续（[inactive]＝空闲非失效，list_agents 亲证）；终验归还 4cb0a254（角色连续性：任务 18/19/20 同一审核员，八项口径与勘误链出自其手）。
- **我即刻恢复 05:58 待命态**：零写入纪律恢复（本台账保留）；再激活路径不变：(i) 开发/审核真死→我继任；(ii) 主代理明示再激活。全套件未启动（撤回及时送达于启动前），无后台任务遗留，不收任何结果。
- **撤回送达前已观察事实（中断记录，非审核结论；八项审核其余部分一概未开始、归 4cb0a254）**：①焦点测试亲跑：Ran 12 tests in 1.158s / OK——并修正我 05:50 停止报告中「14 测试 5 类」之误计，实为 **12 测试 5 类**（3+4+2+2+1），与开发终报「12 测试」一致；②现行 run.py（mtime 05:59:18、114636 字节）lag_view 为修正后版本，亲读吻合开发 bug 描述与修正语义：池环逐实体追踪 entered_ts（from_phase=="" 即入池/重入时重置；expire lag＝ts−(entered_ts+graces["Resident"])）与 stage_entry（仅 from≠to 真转换后重置、自环不重置；admit/reside/exit lag＝ts−(stage_entry+graces[from_phase])，宽限取 dwell 所在阶段——修正前误取 prev.from 阶段宽限，即 exit lag −6.6 之源）；③今日全树 mtime 清单亲证（06:45）：engine/sdk/formulas/bodies/config/ui 今日零写入（红线 mtime 实证成立），今日写入面仅 run.py（05:59:18）＋tests/test_m20_obs.py（05:59:49、15015 字节）＋matrix-requirements.md（06:22:53、82205 字节）＋tasks.md（06:15:30）＋artifacts 测试产物＋本台账；pytest 9.0.3 可用；④审核动作自撤回送达起全部停止。

## 幽灵交付证据链（全部亲验，时间均为本机 +08:00）

1. **run.py**（mtime **2026-11-22 05:42:48**；本会话 05:33 开始，我仅写过本进度文件）：
   - :906-913 `_LAG_GRACE_BY_PHASE`（Candidate→admit_grace/Admitted→reside_grace/Resident→expire_seconds/Leaving→leave_grace）
   - :915-925 `_lag_stats`（count/max/mean/last，空窗 None）
   - :927-1078 `lag_view()`：docstring 明写「任务 20（F-OBS-06）：定时器触发延迟／池生命周期转换延迟／订阅过滤跳过计数」；三源只读推导——(a) trace 事件环 cat=Tmr，lag=ts−payload.next_ts（timer_trigger_lag＋by_kind＋samples）；(b) 池 recent_transitions 逐实体 dwell＋宽限基 timer_lag（expire 基＝entered_ts，admit/reside/exit 基＝前转换 ts）；(c) trace.calls Σ(received−inputs)（filter_skips）；「GET /api/lag 数据源；graph()/telemetry() 保持轻载不内嵌」
   - :1976-1978 GET /api/lag 路由（`self._json(200, system.lag_view())`）
2. **tests/test_m20_obs.py**（mtime **05:48:44**，我扫描进行中实时出现，14416 字节）：docstring「任务 20（F-OBS-06）：滞后/跳过只读观测通道——run.py lag_view()＋GET /api/lag」；14 测试 5 类：TimerTriggerLagTests（:125，derivation_matches_trace_exact/bounds_backtest_quantization/by_kind_and_samples）、PoolTransitionLagTests（:166，pools_present/dwell_and_lag_recompute_exact/timer_driven_lag_bounds/view_contract_windows_labeled）、FilterSkipTests（:247，skips_recompute_exact/pools_skip_foreign_timer_ticks）、ChannelLocationTests（:293，route_and_method_wired/channel_confined_to_run_py）、DeterminismGuardTests（:317，observation_reads_do_not_perturb_pipeline）
3. **tasks.md**（mtime 05:37:55）：我 05:36-37 与 05:50 两次读 :67/:80 内容一致（任务 20 仍「- [ ]」未勾）——或为主代理记录我接单的簿记，待主代理自证
4. **未被碰（亲验 mtime）**：matrix-requirements.md（01:44:15＝任务 19 闭环态，:22/:187 仍 ❌ 原文）；ui 四文件（11-21 22:17-22:19，**m5 11512 完好**）；engine/sdk/formulas/bodies/无任何近期改动；无 m20-* 截图；全仓 grep「任务 20」代码痕迹仅 run.py 三处（:906/:928/:1977）＋test_m20_obs.py
5. run.py grep「F-EVT-07|优先级|priority」零匹配——幽灵未做 F-EVT-07
6. 非 git 仓库，无历史可查；基线套件状态现未知（幽灵写入后无人跑过全套件）

## 已亲验研究成果（交裁量，勿浪费；锚点全部本人复核）

### F-OBS-06（三子项评估结论＝可 run.py 级只读承载——与幽灵实现思路一致）
- **(a) 定时器触发延迟**：core.py _tick :167-192 构造 TimerEvent（payload 含 next_ts/interval/end_time，meta{timer_seq}，ts=now）；timer.py pop_due :209-241 **先续订 FRESH 条目（fresh.next_ts=旧+interval，:224-237）再返回旧 entry**→payload.next_ts＝**本次到期时刻**（首任「＝新下次触发」有误，我已纠正）；lag＝事件 ts−payload.next_ts；回测时钟按 advance_step 步进（run.py pump :656-657），lag∈[0,advance_step) **非恒 0**（首任「滞后≡0」未证，勿引用）
- **(b) 池转换延迟**：sdk/pool.py _record_transition :542-552 台账（ts/id/from/to/trigger）；dwell＝相邻 ts 差；timer 驱动 lag＝dwell−宽限（宽限属性 admit_grace/reside_grace/expire_seconds/leave_grace）；expire 基＝entered_ts（入池），admit/reside/exit 基＝stage_ts＝前转换 ts
- **(c) 跳过计数**：trace.py record_call :82-110 存 received（过滤前）/inputs＝input_count（过滤后）；skip＝Σ(received−inputs)；core.py _deliver :220-228 传 received=len(events)、input_count=len(kept)；_filter_events :235-251 白名单过滤无计数（推导必要）
- **bodies/ 路死已证**：tests/test_bench.py :85-86 钉 config["bodies"]==91、streams==99；:120-122 钉 rerun 事件总数确定性→任何新增统一体必破锚
- 实现面＝run.py lag_view＋/api/lag 路由（幽灵已实现，语义我通读无发现硬伤；其测试覆盖推导精确性/边界/确定性守卫/通道限定）

### F-EVT-07（评估完成，**未落任何写入**）
- 条款原文 docs/deepseek_text_20261107_8121c1.txt :784「F-EVT-07  事件带优先级」；矩阵 :22 ❌「信封无优先级字段。开放承接（任务 14）：refs/disposition.md A#34」
- A#34 原记录 disposition.md:50「总线拥塞时 TimerEvent 优先级策略（L1294-1296）| 开放 | 开放 | 信封无优先级（F-EVT-07 ❌）；转任务 14」；Q20（:81）同判 P2 无结论。**注意：「默认顺序保持」措辞仅出自任务 20 条目本身，A#34 无此裁定原文**
- 信封契约 envelope.py:13「信封恰好八个字段，顺序固定」FIELDS=(id,ts,seq,cat,kind,subject,payload,meta)——无优先级字段（亲验）
- 诚实评估：config 级声明式优先级映射只能让「流/kind 带优先级」（配置面）而非「事件带优先级」（事件本体），不满足条款字面语义＝硬凑；真实现须动信封八字段契约或事件生产者（engine/sdk/bodies 全红线封存）→ **建议保持 ❌ 加固处置注**（引 A#34 disposition.md:50 原文＋条款 :784 原文＋信封八字段契约 envelope.py:13）。此处置未落笔，待主代理裁

### 5 行设计终局（F-EVT-08 :23/F-STR-09 :42/F-OP-08 :57/F-OP-10 :59/F-BIND-06 :92）
- 亲读确认处置注原文均在、内容为任务 14 兜底裁定形态；任务 19 后无新证据推翻（engine/config/run 均无相关新面；run.py 行号引注有漂移但不影响裁定成立）——**未动**

## 任务 20 剩余工作（待裁量归属）
1. F-EVT-07 终局处置落笔（评估见上）
2. F-OBS-06 幽灵交付的验证或重做（若收编：全套件≥1294 零回退亲跑、五要素补全、矩阵 :187 翻行）
3. 矩阵同步：§8.2/§8.3/统计行（250/54/7/9 起算链守恒亲算）、勘误链续写（现勘误 10）；:22/:187 证据引注行号须按现行文件实况
4. 全套件落文件读尾（幽灵写入后基线未验）
5. 截图：lag_view 无 ui 消费者→无视觉面→按任务条款不需截图（若裁量后加 ui 则另论）
6. 报告＋审核 4cb0a254 终验＋主代理核勾

## 坑与教训（继任必读）

- 禁整读大文件（ui/app.js 4398 行、ui/style.css 4457 行、engine/*.py）——先 grep 定锚再 ≤120 行窗口
- 套件输出落文件只读尾；写文件后禁整读回验用 grep 验关键行；PYTHONUTF8=1 必设
- **本仓库无 git**——任何「谁写的」问题只能靠 mtime＋内容取证
- 矩阵内 run.py/engine 行号引注随任务 17-19 增行已漂移（如矩阵 :190 引 run.py:678 实为任务 17 pump 区），同步时须按现行号
- 首任简报三处待验锚点我已全部复核：两处成立（_filter_events :235-251 无跳过计数；_trace_call received/delivered 可推导）、两处修正（payload.next_ts 语义；「回测滞后≡0」未证勿引）
- 接手即先跑 mtime 全树扫描（cut＝接单时刻）——若有并发写入者立刻停，勿存侥幸
