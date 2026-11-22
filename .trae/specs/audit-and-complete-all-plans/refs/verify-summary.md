# 任务 15 全量验证记录（verify-summary）

生成：2026-11-16；任务 15（tasks.md:54）纯验证零改动；本文件＝本次唯一新增文件。全部行号为 1-based 实测（python `io.open` 口径）。

## ① 全测试套件 ≥ 基线（1014 passed＋32 subtests）

- 跑 1（`$env:PYTHONUTF8='1'; python -m pytest -q`，仓根，exit 0）：**1014 passed, 32 subtests passed** in 511.21s (0:08:31)
- 跑 2（同命令，exit 0）：**1014 passed, 32 subtests passed** in 554.56s (0:09:14)
- 双跑逐项一致：passed 1014=1014｜subtests 32=32｜failed 0=0｜skipped 0=0｜warnings 0=0；时长差 43.35s 非判据（O-12-1 计数口径）。两跑均 ≥ 基线 1014（恰等，零 failed/skipped/warnings）。

## ② digest 双证

- 亲读：tests/test_m4.py:42 `DIGEST_BASELINE = "89a410a4c8364f9e46ff3b8ee7ee95b643dbc6e125cf984511ae374c74adc714"`
- 输出证：test_once_digest_matches_baseline（tests/test_m4.py:606，断言行 :620）含于 1014 内两跑全绿＝运行摘要与基线串一致。

## ③ bench 结构对比

- 归档基线（artifacts/bench/bench_baseline.json，任务 12 迁移保全；generated_at 2026-11-11T08:04:36+08:00）完整在档：22 统一体/26 流/**11242 事件（:143）**/22 体延迟表（每体 p50/p95/n）/快照 mean 4.6476、p50 1.3558、p95 26.7752、n=50。
- 现行新鲜双跑（`python tools/bench.py`，与基线同参 warmup=6/iterations=240/snapshot_runs=50/seed=7；输出走 `%TEMP%` 临时文件，未覆基线）：
  - 跑 1：装配 91 统一体/99 流；吞吐 **34413 事件**；延迟表 91 体；快照 n=50（mean 20.4832/p50 13.8651/p95 50.5520）
  - 跑 2：装配 91 统一体/99 流；吞吐 **34413 事件**；延迟表 91 体；快照 n=50（mean 15.1787/p50 12.2360/p95 35.0348）
  - 事件数逐次一致（34413=34413，确定性 ✓）；计时指标自然波动（tests/test_bench.py:5 口径「不钉绝对吞吐与时延」）。
- 现行结构权威钉扎：tests/test_bench.py:85 `config["bodies"]==91`、:86 `config["streams"]==99`、:96 延迟表体数==config.bodies、:117-:121 复跑结构/事件一致断言——含于 1014 双跑全绿。
- 与归档基线的数值差（11242→34413、22→91 体、快照 p50 1.36→13.87ms）＝**图扩容所致非回归**：任务 7-11 交付 65 算子接线 BUSINESS_DSL（config/business_graph.py :1632-:1713 九体在档；tasks.md:43 口径 4+12+11+14+24=65）晚于基线捕获（2026-11-11）；11242 全库唯一出处＝基线 JSON:143（无测试/文档另钉）。归档口径 A6-6（matrix-execution.md:342）＝基线件在盘＋结构记录，非现行数值复现。
- 快照 p50 语义注记：顶层 snapshot 组聚合（engine/core.py:280「按 body_id 逐片快照（含递归子体 part）」，50 次全帧快照整体耗时聚合）非逐体延迟——数值随图扩容自然增长，勿判回归（工作令「递归 23 条 p50」预警即此口径）。

## ④ 五矩阵全绿复核（除显式处置项）

- 统计行 vs 归档终态逐项一致：execution :162「✅79 ⚠️21 ❌0」＋:388「17 有结论/12 部分/6 无结论」｜requirements :515「237/55/19/9＝320」｜math :213「✅×129 ⚠️×1 ❌×0 🔵×2」（＝132）｜implementation :110「54/12/1＝67」｜visualization :215「56/67/32/7＝162」。
- 逐矩阵 ≥10 行抽验全过（显式处置行记号保留合法，E1 口径）：
  - execution :323/:326/:345/:367/:372/:375/:379/:380/:381/:388
  - requirements :73/:284/:318/:338/:379/:429/:500/:515/:539/:543
  - math :183/:184/:186/:191/:200/:201/:202/:205/:206/:213
  - implementation :16/:40/:48/:58/:59/:71/:103/:110/:126/:130
  - visualization :54/:62/:72/:77/:115/:216/:218/:223/:230/:236
- 交叉核对：req :318 V-LAY-12＝disposition:108 勘正后锚（O-14-2）✓；gap-summary:15 任务 7×4 口径（O-14-1）✓。

## ⑤ 19.x 式逐条评审记录（§19 验收锚点；出处 matrix-math-v14.md ⑨ :193-:206；§19.1-19.38 执行链侧见 matrix-execution.md）

| # | 状态 | 证据锚 |
|---|------|--------|
| 19.39 | ✅ | 四族实现＋文件头归属声明（formulas/family_a.py:4-7、family_b.py:4-11、family_c.py:1-15、family_d.py:4-17）；热点逐个归族（⑤ 对照表） |
| 19.40 | ✅ | 增量 vs 批量 16 项交叉验证（tests/test_formulas.py:249-317）＋P² 恒等式测试（tests/test_formulas.py:547-581：first_five_hand :547/median :558/p90 :567/ramp :576）；数值稳定性 NaN 传播（:409-419） |
| 19.41 | ✅ | B 窗口状态 L 槽随快照（family_b.py:4-11）；test_formulas.py:583/:597 往返与长流恢复一致 |
| 19.42 | ✅ 在档 | 任务 12 闭合：selection_baseline.json（artifacts/baselines/，213 行，compile-time-specialization） |
| 19.43 | ✅ 在档 | 任务 12 闭合：alloc_baseline.json 稳态净块率 0.025/调用<0.5（tracemalloc）＋first_call_baseline.json |
| 19.44 | ⚠️ 按设计 G4 在档 | 单实现路径无「直部署」违规；共享契约＝formulas 纯函数契约；研究路径＝开发移批记录（任务 12 段报在档）；G4＝math:223 |
| 19.45 | ✅ | family_d.py:4-5（仅周期调用）＋:7-10（固定迭代预算、确定性降级） |
| 19.46 | ✅ | 引擎未感知函数（engine/core.py:1-5）；trace.py 只读旁路记录器 |
| 19.47 | ✅ 在档 | §13.11 十项 10/10（L951-964；alloc/first_call/selection 三基线承载项 7/8） |
| 19.48 | ✅ 在档 | math ⑤⑧⑨ 即逐条检查记录；四层（§13.6 L786-825）：算法层 ✅/实现层 ❌（未选型）/架构层 ✅/硬件层 未涉及 |

- G 组处置状态（math :220-:225）：G1 已闭合（任务 12）/G2 ⑤ 对照表/G3 已闭合（任务 6，config/ports.py:148-1896 全量注册）/G4 按设计处置（19.44 注记保留）/G5 🔵 文档口径差不计缺陷/G6 任务 3c 已核。

## ⑥ VU-01..24 通过记录（出处 matrix-visualization.md ② :54-:77）

| # | 状态 | 证据锚/处置 |
|---|------|-------------|
| VU-01 | ✅ | 四区全落＋合并收口（任务 17 缺口 4，2026-11-20）：顶部 ✅（.card-top 名/角色＋区注解＋.card-sig 唯一签名——缺口 15）；六槽区 ✅（任务 17 缺口 1：卡片六槽摘要区 .card-slots）；五段区 ✅（任务 17 缺口 6：卡片五段流程区 .card-five；算段函数标签——缺口 5）；端口区 ✅（.card-ports 顶入/底出＋区注解，VU-09）；收口＝cardHTML 四区序锁＋图例「卡片四区」分区说明＋帮助行（tests/test_m17_gap4_cardregions.py 12 项，matrix-visualization.md ②VU-01/①S1/③业务1） |
| VU-02 | ✅ | 六槽声明 config/slots.py（SLOT_ORDER/SLOTS 六槽 L/E/C/B/S/V＋两阶段分类精确→子串＋未归类诚实不许猜，缺口 1，2026-11-19）；SixSlotViewer 面板（panel-sixslots，BodyInspector 与 SnapshotViewer 之间）＋卡片六槽摘要区 .card-slots ui/app.js；同源＝run.py _body_view "slots"＝six_slot_view(body.state) → graph() cards[].slots 与 bodies[].slots 同一产物（VU-02 同源一致性测试锁 tests/test_m17_gap1_sixslot.py 15 项） |
| VU-03 | ✅ | 五段流程区＋逐段追踪 ✅（任务 17 缺口 6，2026-11-19，按设计停点裁决改道可推导数据渲染）：卡片 .card-five 五小格箭头横排（收/路/调/算/发 fiveCellsHTML，当前段＝最近调用迭代 % 5 cf-on 高亮＋cf-flow 粒子流＋迭代推进 flash 620ms 复用缺口 15 模式）＋BodyInspector 五段逐段追踪 fiveTrackHTML（收段 kind/subject 分类、路段本层 vs 子体、调段子体列表/叶子「无子体」、算段函数＋Σ最近 10 次耗时＋E 槽 transition/S 槽累加、发段产出/背压；最近 10 次逐段展开）；仅算段耗时可测（fn 调用计时 core.py:211-213），其余「—」注「段边界无引擎通道」（core.py:146 单 fn 调用）；数据 run.py _five_segment_view/_receive_classify → cards[].five＝bodies[].five 同源；tests/test_m17_gap6_fiveseg.py 15 项 |
| VU-04 | ✅ | 签名 ✅ ui/app.js:2179；iterate ✅ engine/core.py:146；引擎抽象框 ✅（任务 17 缺口 15：框＋激活卡箭头 ui/app.js:905-938、迭代闪烁 :1224-1238、卡片顶部签名 .card-sig :577-578；tests/test_m17_gap15_enginebox.py 8 项） |
| VU-05 | ⚠️ 按既有承载 | 原语在（engine/timer.py:106/:186/:209、engine/store.py:8/:32）；调用可视化 ❌ |
| VU-06 | ⚠️ 按既有承载 | 折叠/展开 ✅ sdk/composite.py:118/:128/:177＋ui/app.js:98/:3564-3590；端口视图 /api/graph（run.py:1207） |
| VU-07 | ⚠️ 按既有承载 | 迁移记录 ✅ ui/app.js:2600-2621；动画未验 |
| VU-08 | ⚠️ | 分发表 ✅ ui/app.js:2185-2201；B 槽 ✅（任务 17 缺口 1：config/slots.py B 绑定表槽＋SixSlotViewer B 格＋卡片六槽摘要区）；预展开跳转留收口 |
| VU-09 | ✅ | portMark/portStrip ui/app.js:429-479（:572/:617）＋连线接端口 :764-775/:767-775 |
| VU-10 | ✅ | 158 族 ✅ config/ports.py:148-1896（任务 6）；全量可浏览 ✅（任务 17 缺口 8：PortInspector「族注册表」）；图例族标记 ✅（缺口 7 五类＋缺口 10 细分：ui/app.js:1178-1203＋BADGE_FAMILIES :428→portMark :429/portFamilyMark :1542、ui/style.css:338-395）；A-I 分组 ✅（任务 17 缺口 10：FAMILY_GROUPS config/ports.py:1902 → graph_port_view "groups" :2801 → run.py:1207 透传 → ui/app.js:1632/:1662 分组渲染、CSS ui/style.css:504；tests/test_m17_gap10_marks.py 10 项） |
| VU-11 | ✅ | match_ports ✅ config/ports.py:2140（真位勘正 O-15-2）；Linter 面板 ✅ renderLinter ui/app.js:2858；端口边 ✓/✗ 匹配状态 ✅ ui/app.js:1797-1808（缺口 2 落）；矩阵 UI ✅（任务 17 缺口 9：匹配矩阵视图 ui/app.js:1690-1719，S/K/M/V 四维重评＋判定列 valid/dim→E-PORT-01..04；S11 N-类 EngineLoop 端口匹配列 :1346-1350） |
| VU-12 | ✅ | port_map config/ports.py:2751＋validate_port_map :2782（真位勘正 O-15-2；viz :65 遗留锚已随任务 17 缺口 2 修正）；摘要 UI ui/app.js:2600-2621 |
| VU-13 | ✅ | [A] 标签 ✅（任务 17 缺口 5：算段函数标签 [A]-[D] 按本卡调用集族形态着色接缺口 3 通道——fnTagsHTML/.cf-tag.fam-A..D/ft-bodies，run.py bind_bodies/_attribute_body 调用栈归因零改动三方源，matrix-visualization.md ②VU-13/⑤）；调用记录面板 ✅（任务 17 缺口 3：FunctionTracer——fn 调用窗口 formulas.* 全字段，族别/函数名筛选，matrix-visualization.md:222） |
| VU-14 | ⚠️ | 增量命中采样 ✅（任务 17 缺口 3：family_b rolling_* 实调采入 FunctionTracer——window_state f_locals 快照/计数/返回值/耗时）；交叉验证运行时面留收口（linter 半 13.5.2 已缺口 11，config/linter.py:185＋_check_13_5_2 :708，⑥ S14 ✅） |
| VU-15 | ⚠️ | V 槽 ✅（任务 17 缺口 1：config/slots.py V 横截面槽，cov→V）；函数级调用记录 ✅（任务 17 缺口 3：family_c 采入 FunctionTracer）；排名变化留收口 |
| VU-16 | ⚠️ | fn 级数据通道 ✅半（任务 17 缺口 3：family_d 周期调用采入 FunctionTracer——计数＝迭代次数口径/耗时/f_locals 快照）；超时降级留收口 |
| VU-17 | ⚠️ | 四层/十项 ❌→转 17（缺口 3/6 连带）；热点路径分配计数列 ✅（任务 17 缺口 12：run.py:624-636 计量＋hot_allocs _mount :274＋telemetry 叠加 :1238-1243＋EngineLoop 列 ui/app.js:1364；tests/test_m17_gap12_alloccount.py 8 项） |
| VU-18 | ✅ | 池五段阶段分布 ui/app.js:319；池检查器 :1949-1990；定时驱动 engine/timer.py:209→engine/core.py:146 |
| VU-19 | ✅ | 标记 ✅ badge-elim ui/app.js:137；等价 ✅ config/graph.py:2474-2483＋E-PORT-10 config/ports.py:2477-2511；原始边界开关 ✅（任务 17 缺口 14：lint-raw-toggle ui/app.js:2794-2797＋ghost 块 ui/app.js:834-904） |
| VU-20 | ✅ | engine/timer.py:1/:210；续订/发布日志 ui/app.js:1427-1428（TIMER_ACTION :1374） |
| VU-21 | ✅ | 统计流 ✅（config/ports.py:270/:281）；S 槽 ✅（任务 17 缺口 1：config/slots.py S 计数器/直方图/仪表槽 count/acc/hist/gauge＋SixSlotViewer S 格展开键明细）；E-PORT-16 ✅ config/ports.py:2620-2640 |
| VU-22 | ✅ | 端口族浏览 ✅（任务 17 缺口 8：ui/app.js:1728-1818＋:1605-1630）；函数族浏览 ✅（任务 17 缺口 8b：FormulaRegistry ui/app.js:1872-1930，公式锚行号反射免漂移）；合并总览 ✅（任务 17 收口，2026-11-20：FormulaRegistry 顶部「全集总览（VU-22）」＋端口族 chip 行＋图例「函数族 [A]-[D]」四行列全四族 17 代表——S22 L805-812，tests/test_m17_vu22_mergedoverview.py 10 项） |
| VU-23 | ✅ | 六面板＋Linter 联动 ✅ ui/app.js:1314-1325/:1314-1325/:3115-3137/:3312-3316/:3424-3431/:3444-3463；P ✅（任务 17 缺口 2：PortInspector ui/index.html:232-235＋联动 ui/app.js:2952/:3341-3348/:3384-3396）；U ✅（任务 17 缺口 1：SixSlotViewer 联动 renderSixSlotViewer 五选体改写位）；F ✅（任务 17 缺口 3：FunctionTracer 面板＋pollGraph 钩子 renderFunctionTracer，全局函数级随轮询联动） |
| VU-24 | ✅ | CrossProcess 族 config/ports.py:292-302＋E-PORT-17 :2641-2664；落盘 ui/app.js:2469-2483；双进程 run.py:655/:1681-1693 |

- 合计：✅×16（VU-01/02/03/04/09/10/11/12/13/18/19/20/21/22/23/24）＋⚠️×8（VU-05/06/07/08/14/15/16/17）＋❌×0＝24 ✓（分布与 viz ② 分节「✅16/⚠️8/❌0」一致；任务 17 缺口 1 后 VU-02 ❌→✅、VU-21 ⚠️→✅；任务 17 缺口 3 后 VU-23 ⚠️→✅、VU-13/14/15/16 ❌→⚠️；任务 17 缺口 6 后 VU-03 ❌→✅（五段可推导数据渲染，卡片四区之五段区落成）；任务 17 缺口 5 后 VU-13 ⚠️→✅（算段函数标签 [A]-[D] 按本卡调用集族形态着色接缺口 3 通道）；任务 17 缺口 4 后 VU-01 ❌→✅（卡片四区合并收口——cardHTML 四区序锁＋图例「卡片四区」区＋帮助行）；任务 17 合并总览收口后 VU-22 ⚠️→✅（FormulaRegistry「全集总览」＋端口族 chip 行＋图例函数族四行），verify-summary.md VU 表与 matrix-visualization.md ② 对账一致，② ❌ 清零）。
