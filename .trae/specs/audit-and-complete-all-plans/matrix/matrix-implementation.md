# 实施计划 v0.2 落地审计矩阵（matrix-implementation.md）

- 审计对象：`docs/deepseek_text_20261107_12da4c.txt`（实施计划 v0.2，767 行）§0 规则、§1 可视化工作台、§2 S0–S24 逐步交付、§3 强制检查清单
- 核对依据：`../refs/implementation-plan-v02-map.md`（S 行计划锚点、D 项→A 项映射、M1–M6 六个里程碑出口）
- 证据协议：本表每条 file:line 引用均为本轮（任务 4）亲自读取核验，未沿用旧表引文；纯文档任务未复跑测试（会话基线 344 通过）
- 状态图例：✅ 满足 ｜ ⚠️ 部分满足（主体在、有缺口）｜ ❌ 未满足（计划交付物缺失）｜ 🔵 按设计处置
- 结构：① §0 规则 4 条 → ② §1 工作台组成 9 条 → ③ S0–S24 逐步 25 条 → ④ V5-1~10 共 10 条 → ⑤ §3 强制检查清单 19 条 → ⑥ 统计 → ⑦ 差距清单

## ① §0 规则落实（4 条）

| # | 规则（计划锚） | 证据（本轮亲测） | 状态 |
|---|---|---|---|
| ①-1 | 0.1 三段交付：功能＋业务可视化＋调试可视化，缺一该步不通过（L17-22） | ③ 表 25 步逐行核对：18 步三段齐；7 步缺口经任务 14 之 17 范围裁定全数定性——S15/S20/①-3 转任务 17（缺口 14/13），S16/S1/S2/S5/S13 按设计处置（实施计划 v0.2 细化验收，已被设计 v1.4/执行计划 v0.5 演进取代，未入 17 权威清单）——余项零，条款处置闭合（详见③行内与⑦差距清单） | ✅ |
| ①-2 | 0.2 E/N/O/T 四类调试可视化（L24-32） | 只读旁路记录器分环承载四类：events/frames/calls/timer_logs（engine/trace.py:1、四环定义 :24-30、容量 :18/:21）；对应面板 EventTracer ui/index.html:215、EngineLoop ui/index.html:219、BodyInspector ui/index.html:241-244、TimerHeap ui/index.html:223 | ✅ |
| ①-3 | 0.3 开发者视图默认开启、可折叠；产品级可关、业务可视化保留（L34-36） | 默认展开：ui/index.html:214-235 六面板 `<details open>`；可折叠：details 原生交互；产品级关闭调试可视化开关已落成（任务 17 缺口 13，2026-11-19）：state.debugViews 默认开 ui/app.js:53、顶栏按钮 btn-debugviews ui/index.html:45、initDebugViews ui/app.js:3648-3676（readStored :3662、body.classList.toggle("no-debug-views") :3664、按钮文案 :3666、点击切换＋writeStored :3668-3673）、样式 ui/style.css:928-929（body.no-debug-views #sidebar）、帮助浮层 ui/index.html:311、测试 tests/test_m17_gap13_debugviews.py 8 项；业务可视化保留＝no-debug-views 仅藏开发者侧栏、主画布（#stage）不受影响 | ✅ |
| ①-4 | 0.4 每步含 A-x 功能验收＋可视化验收（L38-42） | ③ 各行 A-x 均有测试/端点/面板通道；⑤ 19 项强制清单逐条可验（18 ✅＋1 ⚠️） | ✅ |

## ② §1 可视化工作台组成（9 条）

| # | 组成（计划 L44-94） | 证据（本轮亲测） | 状态 |
|---|---|---|---|
| ②-1 | 主画布：11 列布局、卡片、连线、粒子、池阶段分布（L51-52） | 11 列 COLUMNS config/catalog.py:3-15；91 张卡 CARDS config/catalog.py:17-947；graph 端点回传 columns/cards run.py:1201/:1202；列渲染 ui/app.js:624-627；粒子 ui/app.js:960-999、:1006-1020；池五段 ui/app.js:319；线型图例（实/点/虚）ui/app.js:1153-1158，载荷徽标 ui/style.css:1208 | ✅ |
| ②-2 | EventTracer：最近 100 条 [seq][ts][kind][subject][payload 摘要][状态]，点击展开全链路（L55-60） | 面板 ui/index.html:215；行字段 [seq][ts][cat.kind][subject][状态] ui/app.js:1314-1325；四态文案 ui/app.js:6（排队/已投递/已处理/丢弃）；点击展开完整信封 ui/app.js:1335；环形容量 400≥100（engine/trace.py:18）但面板仅显示 40 条（ui/app.js:1304）；payload 摘要仅展开态可见；「全链路（进过哪些队列/被哪些 body 消费）」无独立视图，以信封 JSON 承载——按设计处置（任务 14：细化验收未入 17 权威清单，既有承载 EventTracer 环形 400 engine/trace.py:18） | ⚠️ |
| ②-3 | EngineLoop：每帧一行 [迭代号][取事件数][投递数][fn 调用耗时][快照大小][背压状态][定时器触发数]＋可暂停可单步（L62-65） | ui/app.js:1352-1370（:1362-1366 迭代/入/投/fn/快照/分配/背压/定时＋图版本＋端口匹配列）；暂停/单步 ui/index.html:46-47、run.py:1539-1556（暂停 :1544-1547、恢复 :1548-1551、单步 :1552-1556） | ✅ |
| ②-4 | TimerHeap：[body_id][kind][下次触发][interval][end_time]，最早高亮＋续订日志（L67-71） | ui/app.js:1391-1446（表体 :1410-1425；最早行高亮 .first :1413；续订→发布日志 :1427-1428） | ✅ |
| ②-5 | SubscriptionTable：stream→[body_id 列表]＋投递计数＋背压次数（L73-76） | ui/app.js:1498-1537（订阅者列表 :1510-1533；payload_semantics 标签 :1519-1524；容量/水位/深度/背压/丢弃 :1527-1533；跨进程行 :1505-1524） | ✅ |
| ②-6 | BodyInspector：fn 签名/订阅/产出、state schema/state 字节、最近 10 次调用（输入/state diff/输出/耗时）、定时注册项（L78-83） | ui/app.js:2102-2272：签名 :2179、订阅/产出 :2180-2183、state 字节 :2184、schema :2158-2162、定时 :2140-2145 与 :2230-2235、分发表 :2185-2201、最近路由 :2210-2219；最近调用（入/出/字节/ms）:2243-2248，容量 10＝engine/trace.py:21；缺「state 前→后 diff」（record_call engine/trace.py:82-110 无 diff 字段）——按设计处置（任务 14：细化验收未入 17 权威清单；最近调用入/出/字节/ms 已承载 :2243-2248） | ⚠️ |
| ②-7 | SnapshotViewer：每次快照 body_id/大小/耗时，点击查看快照字节（L85-87） | ui/app.js:2422-2505：体树缩进行 :2430-2455、bytes/digest/迭代 :2495-2497；点击查看字节 ui/app.js:3439-3443＋hex 视图 ui/app.js:3277-3279；S22 落盘记录 :2469-2483 | ✅ |
| ②-8 | Linter 面板（S14 起）：配置校验结果、规则命中、修复建议（L89-90） | ui/index.html:278-284；ui/app.js:2858-2892：摘要 L1–L10 errors/warnings :2880-2883、规则命中 :2884、提升建议 :2885-2886、消除记录 :2887-2888、模式库 :2889、阈值 :2890-2891；lint 失败降级 :2861-2871 | ✅ |
| ②-9 | 底部日志：最近 50 条系统日志，结构化字段（L92-93） | 实现为单行最新事件条 log-latest（#seq cat.kind subject→状态）ui/app.js:2918-2923＋错误行 :2924；容器 ui/index.html:288-297；无 50 条列表；事件流由 EventTracer 环形 400（engine/trace.py:18）承载——按设计处置（任务 14：细化验收未入 17 权威清单） | ⚠️ |

## ③ S0–S24 逐步核对（25 条；步骤｜功能交付（D/A）｜业务可视化｜调试可视化｜状态）

| 步骤 | 功能交付（D/A） | 业务可视化 | 调试可视化 | 状态 |
|---|---|---|---|---|
| S0 骨架外壳（L107-122） | 可启动骨架：run.py:1460 WorkbenchHandler；ui/index.html:328-329 挂载 | 11 列＋22 卡目录就位 config/catalog.py:3-15、:17-947（现 91 卡） | 六面板折叠标签＋底部日志条就位 ui/index.html:214-284、:288-297 | ✅ |
| S1 事件信封与内存流（L124-146，D0-1/D0-2，A0-2） | 五类事件 engine/envelope.py:10；有界流 engine/bus.py:24（StreamSpec 流六元组） | 顶栏无「事件计数/队列深度」两 chip（ui/index.html:22-28 为迭代/图版本/时间源/定时器/粒度/now/背压）；队列深度在图例 ui/app.js:1145-1146——两 chip 按设计处置（任务 14：细化验收未入 17 权威清单） | EventTracer 上线 ui/app.js:1303-1340；订阅表面板（空态起步）ui/app.js:1498-1537 | ⚠️ |
| S2 StateStore 与主循环（L148-170，D0-3/D0-4，A0-3） | StateStore engine/store.py:8、digest :32；主循环 iterate engine/core.py:146、_tick :167、_deliver :194 | （计划本步无新增） | EngineLoop 面板 ui/app.js:1352-1370；补检计划 L161 面板顶部累计迭代数 ✅（顶栏迭代 chip ui/index.html:22）、累计事件数 ❌（顶栏 ui/index.html:22-35 无该 chip）——按设计处置（任务 14：细化验收未入 17 权威清单，事件计数由 EventTracer 面板 tag 徽标 ui/index.html:215 承载）；暂停/单步 run.py:1539-1556；快照面板 ui/app.js:2422-2505 | ⚠️ |
| S3 第一个叶子统一体与汇（L172-199，D0-5/D0-6/D0-7，A0-1/A0-4） | demo 图编译 config/graph.py:2487；重放重建同态 test_m3.py:686 | 两卡＋连线静态粒子 ui/app.js:624-627、:960-999 | BodyInspector 可用 ui/app.js:2102-2272（最近 10 次调用 :2243-2248） | ✅ |
| S4 唯一定时器（L201-226，D1-1/D1-2，A1-1/A1-2） | 单堆 engine/timer.py:32（ENDLESS :17）；先续订再发布 pop_due engine/timer.py:209；堆不入快照 test_m3.py:671 | 定时器源卡＋环形倒计时 ui/app.js:542-547、:1452-1497；归零闪白 ui/style.css:901-910（ring-flash） | TimerHeap 面板 ui/app.js:1391-1446；续订日志 :1427-1428；EventTracer 出现 Tmr 类事件（CATS engine/envelope.py:10） | ✅ |
| S5 时间源与树形快照（L228-248，D1-3/D1-4，A1-3/A1-4） | BacktestClock/LiveClock engine/time_source.py:11、:32；按 body_id 分片存取 engine/store.py:8 | 顶栏时间源＋now 走字 ui/index.html:24、:27 | SnapshotViewer 体树 ui/app.js:2430-2455、点击字节 :3277-3279、:3439-3443；缺「触发原因（定时/手动）」标注（:2495-2497 无该字段）——按设计处置（任务 14：细化验收未入 17 权威清单） | ⚠️ |
| S6 图版本切换（L250-273，D1-5/D1-6/D1-7，A1-5/A1-6；退出 M1） | stage_graph engine/core.py:297、apply_graph_version :328；新增形态不改引擎：常数性护栏 test_m3.py:611 | 卡片位置由 col/row 决定 config/catalog.py:17-947 | EngineLoop 图版本列 ui/app.js:1362-1366；订阅表切换对比 ui/app.js:1498-1537；M1 引擎冻结由 test_m3.py:611 常数性护栏背书 | ✅ |
| S7 图 DSL 与 dispatch（L275-298，D2-1/D2-2，A2-1/A2-9） | compile_graph config/graph.py:2487；dispatch 规则校验 sdk/composite.py:64-69（子体存在性 :66-69） | 复合卡折叠态「▸ N 子体」：折叠并集 sdk/composite.py:87-93、folded :53；卡片渲染 ui/app.js:624-627 | 检查器分发表＋最近路由 ui/app.js:2185-2201、:2210-2219 | ✅ |
| S8 EntityStore 与流契约（L300-323，D2-4/D2-5，A2-3/A2-4） | EntityStore OPS sdk/entity_store.py:17（put :62、patch :85）；端口契约问题清单 config/ports.py:2512-2532 | 实体数面板 ui/app.js:2221-2228；线型区分（实/点/虚）ui/app.js:1153-1158 | 检查器实体可视化 ui/app.js:2221-2228；订阅表 sem 标签 ui/app.js:1519-1524 | ✅ |
| S9 折叠示例与物化统一体（L325-349，D2-3/D2-6，A2-2/A2-5/A2-6） | 折叠/展开同一语法 sdk/composite.py:53、config/graph.py:2382-2411；物化＝普通叶子 sdk/entity_store.py:62-85 | 物化卡 delta 入/snapshot 出（线型 ui/app.js:1153-1158） | 「已应用 delta 数」ui/app.js:2228；delta/snapshot 流订阅者 ui/app.js:1510-1533；折叠/展开等价 test_m3.py:543 | ✅ |
| S10 容器标注与校验（L351-378，D2-7/D2-8，A2-7/A2-8；退出 M2） | 分类 A–I 校验 sdk/container.py:59-60；纯组织「五不得」sdk/container.py:63-75；违规抛 ConfigError :76-79；违规/合法双例 test_m2.py:417-429 | 纯组织圆角虚线 ui/style.css:219-220、图例 ui/app.js:1164-1165；badge-pure ui/style.css:2199 | 检查器容器标注（纯组织·无本层 state／有功能·local state）ui/app.js:2149-2164 | ✅ |
| S11 生命周期状态机与池角色（L380-409，D3-1/D3-2，A3-1/A3-6） | 状态机 PHASES sdk/lifecycle.py:21；池角色 sdk/pool.py:114；业务静默生命周期仍推进 test_m3.py:305；三注册共享单堆 test_m3.py:345 | 池五段分布 ui/app.js:319、:1958-1967；池外圈环 :542-547；阶段动画 :337-403；告警脉冲 ui/style.css:1805-1830 | 池检查器最近 transition（容量 10）ui/app.js:1974-1990；最近转换/告警有界 test_m3.py:401 | ✅ |
| S12 展开态与提升/降合（L411-438，D3-3/D3-4/D3-5，A3-2/A3-3/A3-5） | 运行时展开 config/graph.py:2382-2411；子体 state/定时迁移 test_m3.py:480、:499；提升记录与语义差异 test_m3.py:517 | 展开面板本层 state/子体列表 ui/app.js:2149-2208；其余卡片调暗 ui/style.css:2140 | 提升/降合记录面板 ui/app.js:2639-2648（refactorHTML :2574）；订阅表前后对比 ui/app.js:1510-1537 | ✅ |
| S13 F 类容器与耦合检验（L440-468，D3-6/D3-7/D3-8，A3-4/A3-7/A3-8；退出 M3） | 耦合检验脚本 test_m3.py:561；持仓簿/订单簿阶段 test_m3.py:453、:463；运行时展开标注 test_m3.py:480 | 池五段 ui/app.js:319；各 F 类卡阶段分布 ui/app.js:1958-1967 | 「耦合检验结果面板」无独立 UI（ui/ 全库无「耦合」，grep 亲测）；检验由 test_m3.py:561＋tools/coupling_check.py 脚本承载——按设计处置（任务 14：细化验收未入 17 权威清单） | ⚠️ |
| S14 类型系统与结构 linter（L470-492，D4-1/D4-2，A4-1/A4-2/A4-3） | 类型工厂 TYPE_FACTORIES config/graph.py:2184（经 config/typesystem.py:47-49）；结构 linter L1–L10 config/linter.py:15-75，lint_graph :795-856；修复建议随规则命中输出 | 配置错误时画布降级＋错误行 ui/app.js:2924、:2861-2871 | Linter 面板三层（规则清单/命中详情/修复建议）ui/app.js:2879-2884、:2885-2886 | ✅ |
| S15 模式库/容器标注/纯组织消除（L493-516，D4-3/D4-6/D4-7，A4-6/A4-7/A4-8） | 模式库 config/patterns.py:1、pattern_summary :513；纯组织判据 config/graph.py:2412-2426；订阅表层消除 config/graph.py:2429-2484（等价记录 :2473-2483，有功能不消除：判据含 forward_only/无 state/恰 1+1 :2412-2426） | 「已消除」徽标 ui/app.js:137、ui/style.css:2211；计划措辞「已消除为直连」（L501）以徽标承载 | 消除记录面板（removed/重连 N 条/等价·非等价/原因）ui/app.js:2798-2813；pollLinter 消除集合 :2900-2904；「显示原始边界」开关已落成（任务 17 缺口 14，2026-11-19）：切换芯片 lint-raw-toggle ui/app.js:2794-2797、ghost 原始虚线框＋原始进出边重现 ui/app.js:834-904、测试 tests/test_m17_gap14_rawboundary.py 12 项 | ✅ |
| S16 linter 完备性（L518-539，D4-4/D4-5/D4-8/D4-9，A4-5/A4-9；退出 M4） | D4-5 阈值 ✅ config/linter.py:13（children 5/fn_lines 200/subscriptions 8）、L6 检查 :425-460、promotions :460/:853；D4-4 演进规则检查（L0–L6 required/forbidden）❌（实施计划 UI 面板形态；演进兼容已由执行计划侧承载——matrix-execution :262 D4-4 ✅ config/linter.py:59-63）；D4-9 完备性三分类表 ❌（按 gap-summary §一.1.3 D4-9 处置）；D4-8 群组容器标注校验由 sdk/container.py:56-80 承担（无「群组」命名规则） | 卡片「建议提升」黄色提示 ❌（仅 Linter 面板提升建议 ui/app.js:2885-2886；卡片无该提示，grep 亲测） | Linter 六节渲染 ui/app.js:2858-2892（摘要/规则/提升建议/消除记录/模式库/阈值）；阈值三行 ui/app.js:2843-2849——按设计处置（任务 14：差距 7 原文已声明「属需求文档级功能缺口，不构成代码修改建议」） | ⚠️ |
| S17 可视化完备：11 列与卡片（L544-563，D5-1，V5-1） | 卡片系统 catalog 91 卡 config/catalog.py:17-947 | 11 列完整布局 ui/style.css:1792、:2123；attention 辉光 ui/style.css:2125-2136（--attn 驱动）；卡片业务 stats ui/app.js:260、:2165-2171 | 点击卡片→检查器定位该 body ui/app.js:2102-2272 | ✅ |
| S18 折叠/展开交互完备（L565-587，D5-2/D5-8，V5-2/V5-3/V5-6/V5-10） | 折叠/展开/提升/降合交互齐（S9/S12 通道） | 纯组织与有功能视觉区分：图例 ui/app.js:1164-1165、badge-pure ui/style.css:2199；外部 I/O 顶入底出：图例 ui/app.js:1177、端口标记 ui/app.js:429-479 | 展开面板子体可点、检查器切换子体调用记录 ui/app.js:2102-2272、:2185-2208 | ✅ |
| S19 流粒子与定时器可视化完备（L589-610，D5-3/D5-5，V5-8） | 流粒子＋定时器环通道齐（S4/S11 通道） | 粒子沿连线流动＋颜色=上游语义 ui/app.js:960-999、:1006-1020；线型区分 ui/app.js:1153-1158；定时器环 ui/app.js:542-547、:1452-1497 | E↔业务联动：点击事件→流/粒子高亮 ui/app.js:3465-3480、:1065-1114；T↔业务联动：点击堆内项→卡片环高亮 ui/app.js:3424-3431、:1110-1114 | ✅ |
| S20 生命周期动画与已消除追溯（L612-632，D5-4/D5-9，V5-7） | 阶段动画＋已消除追溯通道（S11/S15 通道） | 池内标的阶段移动/淡出 ui/app.js:337-403；transition 与面板记录同步 ui/app.js:1974-1990 | 已消除追溯以徽标＋消除记录承载 ui/app.js:2798-2813；「显示原始边界」开关已落成（同 S15：切换芯片 lint-raw-toggle ui/app.js:2794-2797，ghost 原始框重现 :834-904——任务 17 缺口 14 落地，2026-11-19）；V5-7 原始边界可开关重现 | ✅ |
| S21 数据通道与视觉分界（L633-656，D5-6/D5-7，V5-4/V5-5/V5-9；退出 M5） | 前后端共用 /api/telemetry 同批数据 run.py:1234-1300 单次组装 | 空格暂停 ui/app.js:3614-3620；暂停冻结判定 ui/ops.js:2324（paused‖no-motion 停帧）；动效开关 ui/app.js:3639-3643 | 引擎循环暂停/单步与业务画布同步 run.py:1539-1556；单步走一帧 run.py:1552-1556；纯视觉不改引擎状态 ui/app.js:1063 注释 | ✅ |
| S22 生产化：持久化与监控（L658-673，D6-2/D6-5，A6-2/A6-5） | 持久化分片落盘 run.py:716-782（parts/inflight/meta）；恢复重放一致 test_m6.py:154；监控四指标 run.py:846 | 顶栏四监控 chip ui/index.html:30-33（队列/堆/递归/快照） | 快照面板落盘记录 ui/app.js:2469-2483；监控三曲线 ui/ops.js:389-393、:1320-1322；四指标文本 ui/ops.js:766-767 | ✅ |
| S23 生产化：多进程/流替换/失败隔离（L675-695，D6-1/D6-3/D6-6，A6-1/A6-3） | 流实现可替换 runtime/streams.py（传输一致 test_m6.py:294、摘要一致 :344）；双进程 runtime/partition.py（端到端 test_m6.py:414、拆装 :449）；失败隔离 runtime/fault.py＋run.py:45、ledger :294 | 跨进程断口「══╳══」ui/index.html:316；进程 chip ui/index.html:34-35；故障卡片红 ui/style.css:3283-3291 | 跨进程流标签 ui/app.js:1505-1524；跨进程事件标记 ui/app.js:1326-1330；失败隔离面板 ui/app.js:2514+、ui/index.html:268-272 | ✅ |
| S24 生产化：审计与 I 类容器（L697-720，D6-4/D6-7，A6-4/A6-7；退出 M6） | 风控审计链四节点顺序 test_m6.py:555；拦截无闸拒绝 :659；I 类模板声明/运行 test_m6.py:745、:764、:809、:828 | 拦截卡片闪红 ui/style.css:3405-3422；红粒子旁路 ui/app.js:3061-3105；告警徽章 ui/app.js:3007-3012 | 审计链可展开（①订单→②规则命中→③拦截→④告警）ui/app.js:1295-1301、:1314-1325；链节点点击定位卡片 :3444-3464；审计抽屉筛选 ui/index.html:196-199、ui/app.js:3107-3113 | ✅ |

## ④ V5-1～V5-10 验收（10 条）

| # | 验收定义（计划锚） | 证据（本轮亲测） | 状态 |
|---|---|---|---|
| V5-1 | 一个视图同时显示功能算子、容器、池内标的、流关系（S17 L561） | 11 列＋22 卡（现 91 卡）＋四形状（operator/container/pool/entity）ui/style.css:202-216；列渲染 ui/app.js:624-627；流连线＋粒子 ui/app.js:960-999、:1006-1020 | ✅ |
| V5-2 | 折叠/展开同一语法（S18 L584） | 折叠态 sdk/composite.py:53-93；展开 config/graph.py:2382-2411；等价 test_m3.py:543 | ✅ |
| V5-3 | 内部协作嵌套表达（S18 L584） | dispatch 规则 sdk/composite.py:64-69；检查器分发表 ui/app.js:2185-2201＋子体列表 :2202-2208＋最近路由 :2210-2219 | ✅ |
| V5-4 | 消费同一批事件与快照（S21 L649） | telemetry 单次组装同批下发 run.py:1234-1300；前端单批渲染 ui/app.js:3180-3204 | ✅ |
| V5-5 | 纯视觉动画不改状态（S21 L649） | ui/app.js:1063 注释「所有状态都来自用户点击，不改变引擎状态」；动效开关 :3639-3643 | ✅ |
| V5-6 | 容器性质可区分（S18 L585） | 图例「纯组织虚线/有功能实线」ui/app.js:1164-1165；badge-pure ui/style.css:2199；shapes ui/style.css:206 | ✅ |
| V5-7 | 已消除容器可追溯原始边界（S20 L629） | 已消除徽标 ✅ ui/app.js:137、ui/style.css:2211；「显示原始边界」开关已落成（任务 17 缺口 14，2026-11-19）：state.rawBoundary 默认消除视图 ui/app.js:54、切换芯片 lint-raw-toggle「原始视图/消除视图」ui/app.js:2794-2797、点击翻转＋safeRender(renderLinter)＋drawLinks ui/app.js:3545-3550、drawLinks ghost 块重现被消除容器原始虚线框＋原始进出边 ui/app.js:834-904、样式 ui/style.css:1660-1690、帮助浮层 ui/index.html:312、测试 tests/test_m17_gap14_rawboundary.py 12 项；计划措辞「已消除为直连」（L501）以徽标＋开关完整承载 | ✅ |
| V5-8 | 定时器可视化对应先续订再发布（S19 L608） | pop_due 续订先发布 engine/timer.py:209；续订日志 ui/app.js:1427-1428；卡片环 ui/app.js:542-547、:1452-1497 | ✅ |
| V5-9 | 暂停时动画冻结、交互可用（S21 L650） | 空格暂停 ui/app.js:3614-3620；冻结判定 ui/ops.js:2324；details 展开与悬停不受暂停影响（原生交互）；单步走帧 run.py:1552-1556 | ✅ |
| V5-10 | 外部 I/O 顶入底出（S18 L585） | 端口标记 ui/app.js:429-479；图例「顶边=输入·底边=输出」ui/app.js:1177 | ✅ |

## ⑤ §3 强制检查清单（19 条，计划 L723-757）

| # | 检查项（计划锚） | 证据（本轮亲测） | 状态 |
|---|---|---|---|
| 业务-1 | 新增卡片出现在正确列（L729） | 卡片 col 定位 config/catalog.py:17-947；列渲染 ui/app.js:624-652 | ✅ |
| 业务-2 | 卡片内数据面板显示关键数据（L730） | cardStatsRows ui/app.js:260、业务 stats 渲染 :2165-2171；池五段 :319 | ✅ |
| 业务-3 | 连线/粒子/线型符合流语义（L731） | 线型（实/点/虚）ui/app.js:1153-1158、dash :781-783；粒子 :960-999、:1006-1020 | ✅ |
| 业务-4 | 状态分布/阶段动画符合算子状态（L732） | 池五段 ui/app.js:319、:1958-1967；阶段动画 :337-403；动画可关 :3639-3643 | ✅ |
| E-1 | EventTracer 看到新事件类型（L735） | cat.kind 动态渲染 ui/app.js:1321-1325；tag-events 计数 :1305 | ✅ |
| E-2 | 每条可展开完整信封（L736） | 展开信封 JSON ui/app.js:1335 | ✅ |
| E-3 | 事件状态实时更新（L737） | 四态文案 ui/app.js:6；状态推进 queued→delivered→processed/dropped（engine/core.py:142、:209、:230；同 id 更新 engine/trace.py:35-71） | ✅ |
| E-4 | 点击事件定位 body（L738） | 链节点点击定位 ui/app.js:3444-3464；事件点击→流/粒子高亮 :3465-3480、:1065-1114 | ✅ |
| N-1 | 每帧有记录（L741） | record_frame frames 环 engine/trace.py:74-79（环定义 :19）；EngineLoop 行 ui/app.js:1352-1370 | ✅ |
| N-2 | 能暂停能单步（L742） | run.py:1539-1556；按钮 ui/index.html:46-47；空格 ui/app.js:3614-3620 | ✅ |
| N-3 | 快照/背压/定时触发对应列有数据（L743） | ui/app.js:1362-1366 | ✅ |
| O-1 | 点击任意卡片打开检查器（L746） | 卡片选中→renderInspector ui/app.js:2102-2272 | ✅ |
| O-2 | fn 签名/订阅/产出/state schema 可见（L747） | ui/app.js:2179-2184、:2158-2162 | ✅ |
| O-3 | 最近 10 次 fn 调用有输入/输出/state diff/耗时（L748） | 入/出/字节/ms ✅ ui/app.js:2243-2248（容量 10＝engine/trace.py:21）；「state 前→后 diff」❌（record_call engine/trace.py:82-110 无 diff 字段）——按设计处置（任务 14：同 ②-6，细化验收未入 17 权威清单） | ⚠️ |
| O-4 | 新增算子内部结构（dispatcher/EntityStore/lifecycle/transition）检查器可见（L749-750） | 分发表 ui/app.js:2185-2201；实体 :2221-2228；池/生命周期 :1933-1990；transition :1974-1990 | ✅ |
| T-1 | 堆面板显示所有注册项（L753） | ui/app.js:1391-1446（telemetry timers run.py:1244） | ✅ |
| T-2 | 最早触发高亮（L754） | 最早行 .first ui/app.js:1413 | ✅ |
| T-3 | 续订日志顺序＝先续订再发布（L755） | engine/timer.py:209（pop_due 续订先发布）；续订日志 ui/app.js:1427-1428 | ✅ |
| T-4 | 点击堆内项定位卡片（L756） | ui/app.js:3424-3431（focusBody＋scrollToCard）；行高亮 :1110-1114 | ✅ |

## ⑥ 统计

| 节 | 条数 | ✅ | ⚠️ | ❌ | 🔵 |
|---|---|---|---|---|---|
| ① §0 规则 | 4 | 4 | 0 | 0 | 0 |
| ② 工作台组成 | 9 | 6 | 3 | 0 | 0 |
| ③ S0–S24 逐步 | 25 | 20 | 5 | 0 | 0 |
| ④ V5-1~10 | 10 | 10 | 0 | 0 | 0 |
| ⑤ 强制检查清单 | 19 | 18 | 1 | 0 | 0 |
| **合计** | **67** | **58** | **9** | **0** | **0** |

- ⚠️ 行（9，任务 14 兜底处置后、任务 17 缺口 13/14 落地后）：②-2/②-6/②-9/S1/S2/S5/S13/⑤-O③→按设计处置（细化验收未入 17 权威清单）；S16→按设计处置（D4-4/D4-9 编号口径差＋差距 7 属需求文档级缺口）；①-1 原 ⚠️ 经 7 步缺口全数定性处置闭合翻 ✅；S15/S20 原转 17（缺口 14）经缺口 14 落地翻 ✅（2026-11-19）；①-3 原转 17（缺口 13）经缺口 13 落地翻 ✅（2026-11-19）
- ❌ 行（0）：原 V5-7「已消除容器原始边界不可开关重现」转任务 17（缺口 14）已落地闭合翻 ✅（2026-11-19：切换芯片 lint-raw-toggle ui/app.js:2794-2797、ghost 重现 :834-904、测试 tests/test_m17_gap14_rawboundary.py 12 项）
- 里程碑出口：M1（S6）test_m3.py:611 常数性护栏、M2（S10）test_m2.py:417-429、M3（S13）test_m3.py:561、M4（S16）未达成（差距 7 按设计处置：D4-4 编号口径差、D4-9 按 gap-summary §一.1.3 处置）、M5（S21）达成（原阻点 V5-7 ❌ 经任务 17 缺口 14 落地解除翻 ✅，2026-11-19）、M6（S24）test_m6.py:555/:764

## ⑦ 差距清单（按优先级，键回①~⑤）

1. [②-9/S1] 底部日志「最近 50 条结构化」→ 实现为单行最新事件条＋错误行（ui/app.js:2918-2924；ui/index.html:288-297）；顶栏无「事件计数/队列深度」chip（ui/index.html:22-28），队列深度移至图例 ui/app.js:1145-1146
2. [②-2] EventTracer 面板仅显示 40 条（ui/app.js:1304），环形容量 400 达标；payload 摘要仅展开态可见；「全链路（进过哪些队列/被哪些 body 消费）」无独立视图
3. [②-6/⑤-O③] BodyInspector 最近 10 次调用缺「state 前→后 diff」字段（engine/trace.py:82-110 record_call 无 diff；ui/app.js:2243-2248）
4. [S5] SnapshotViewer 缺「触发原因（定时/手动）」标注（ui/app.js:2495-2497）
5. [S13] 耦合检验结果无独立 UI 面板（ui/ 全库无「耦合」），检验由 test_m3.py:561 脚本承载
6. [S15/S20/V5-7] 「显示原始边界」开关——已落成闭合（2026-11-19，任务 17 缺口 14：切换芯片 lint-raw-toggle ui/app.js:2794-2797、ghost 原始虚线框＋原始进出边重现 ui/app.js:834-904、测试 tests/test_m17_gap14_rawboundary.py 12 项；已消除标记 ui/app.js:137、ui/style.css:2211）
7. [S16] D4-4 演进规则检查（L0–L6 required/forbidden 子面板）未实现；D4-9 完备性三分类表未实现；卡片「建议提升」黄色提示未实现（仅 Linter 面板 ui/app.js:2885-2886）；D4-8 群组容器标注校验由 sdk/container.py:56-80＋L1/L2 承担（无「群组」命名规则）——源自实施计划引用的需求文档（演进规则/完备性/群组），仓库内仅部分落地
8. [①-3] 「产品级关闭调试可视化、保留业务可视化」——已落成闭合（2026-11-19，任务 17 缺口 13：顶栏按钮 btn-debugviews ui/index.html:45、state.debugViews 默认开 ui/app.js:53、initDebugViews ui/app.js:3648-3676、样式 body.no-debug-views #sidebar ui/style.css:928-929、帮助浮层 ui/index.html:311、测试 tests/test_m17_gap13_debugviews.py 8 项；业务可视化保留＝仅藏开发者侧栏、主画布不受影响）
9. [S2] 计划 L161「面板顶部显示累计迭代数、累计事件数」之累计事件数 chip 缺失（顶栏 ui/index.html:22-35 无事件计数；累计迭代数 ✅ 顶栏迭代 chip ui/index.html:22）；与差距 1 之 S1「顶栏无事件计数 chip」同源，补检后 S2 ✅→⚠️

## 审计边界声明

- 本表为任务 4 唯一产出文件；engine/、sdk/、config/、formulas/、runtime/ 零改动；未复跑测试（会话基线 344 通过）；未勾选 tasks.md（审核方职权）
- S16 差距（差距 7）属需求文档级功能缺口（D4-4/D4-9），本表仅记录差距供决策，不构成代码修改建议


