# 验收检查清单（完成剩余计划）

> 每项均为可执行检查。通过后勾选。
> 验证由审核工程师子代理执行并附证据（测试名/文件行号/实测数值）；主代理只记录。

## A. 基线修复（Task 1）

- [x] A1 中文 Windows 本机全量测试通过，无 UnicodeDecodeError，无编码导致的 TypeError（`python -m pytest tests/ -q` 实测：187 passed in 31.19s，0 失败 0 跳过）
- [x] A2 5 个原失败用例逐一通过：test_m4.py::ToolTests::test_lint_tool_exit_zero_and_report、test_m4.py::SystemViewTests::test_once_digest_matches_baseline、test_m5.py::CsvReplayTests::test_csv_cli、test_m5.py::CliAndBudgetTests::test_demo_once_cli_still_works、test_m5.py::CliAndBudgetTests::test_restore_check_cli_returns_zero（实测：5 passed in 3.88s，无 UnicodeDecodeError）
- [x] A3 subprocess 调用点全部显式 env（PYTHONUTF8=1）+ 容错解码；CLI 入口控制台行为未改动（grep 证实恰 6 处：test_m3.py:561、test_m4.py:559、test_m4.py:596、test_m5.py:200、test_m5.py:622、test_m5.py:637，均带 encoding/errors/env；PYTHONUTF8 痕迹仅存 tests/ 三文件，run.py/backtest/tools 零痕迹；test_real_data.py 无 subprocess 调用点）
- [x] A4 引擎红线：`engine/` 全部文件未改动，行数基线 1148 不变（实测 9 文件 1148 行、core.py 349 行；断言现位于 test_m3.py:51、test_m4.py:32、test_m5.py:655，全部通过）

## B. 函数公式库（Task 2，v1.4 §13）

- [x] B1 `formulas/` 代码包存在，形态 A/B/C/D 四族模块齐备（family_a/family_b/family_c/family_d）（审核实测：五文件齐全；四模块仅标准库 math，无引擎/第三方依赖——test_no_engine_or_numpy_dependency 子进程验证 test_formulas.py:839-859）
- [x] B2 形态 B 函数清单齐备：rolling_mean/sum（环形缓冲）、rolling_var/std（Welford）、rolling_max/min（单调队列）、rolling_zscore、EMA/DEMA/TEMA、RSI/ATR 递推、VWAP（双累加器）、P² 分位数（审核实测：family_b `__all__` 恰 33 函数——ring L62-101、rolling_sum L107、rolling_mean L126、Welford L148-171、rolling_var L174、rolling_std L183、rolling_zscore L195、单调队列 rolling_max/min L215-258、rolling_roc L264、EMA/DEMA/TEMA L288-330、RSI L345、ATR L390、VWAP L427、P² L449-540）
- [x] B3 交叉验证：每个形态 B 函数"增量 vs 批量"测试通过（容差内，默认相对误差 1e-9）；边界用例（窗口未满/全等值/NaN 策略/单调队列退化/Welford 大常数小扰动）通过（tests/test_formulas.py）（审核实测：78 passed + 32 subtests in 1.09s；容差合规——rolling_* 1e-9、max/min 1e-12、P² 声明容差 0.05/0.15；边界用例齐全含预热 8 函数逐一断言/NaN 永久传播/Welford 大常数/窗口参数校验）
- [x] B4 状态归属：形态 B 状态为显式参数由统一体存 L 槽随快照；函数模块无模块级可变状态、无全局缓存、无注册表运行时分派（审核实测：test_no_mutable_module_globals L824-837 + test_step_functions_mutate_and_return_same_state 16 subTest + JSON 快照往返 16 label L537-610 通过；四热主体状态显式参数化——business.py L615/627/631、L693-694/717-718、L814-831、L1100-1105）
- [x] B5 热点统一体接线：MomentumFactorBody/VolatilityFactorBody/DualMaSignalBody/WeightsBody 使用公式库；`engine/` 零改动（审核实测：engine/ 9 文件 1148 行、core.py 349 行，断言 test_m3.py:51/test_m4.py:32/test_m5.py:655 通过；接线调用点逐一核实——rolling_roc_init(6) L625/rolling_roc L626、rolling_std_init(5) L709/rolling_std L710-712、rolling_mean_init L817-818/rolling_mean L823-824、family_d L1003-1004、family_a.std+family_c.cross_zscore L173-174）
- [x] B6 基线变更显式：once 与真实回测 digest 若变，新值与原因记录于 tasks.md「基线变更记录」；无测试无声失效（审核实测：tasks.md L95-99 新旧值+原因完整；once digest 8861344b… 于 test_m4.py:36-39 且被 :612 实际断言；real digest a8a7d24d… 与六项指标逐一吻合——equity 970436.768041/net_return -0.029563/max_drawdown -0.08169746/turnover 6538781.192985/fills 33/points 178；全量 265 passed + 32 subtests，无静默失效）
- [x] B7 形态 D 按定时周期调用，不在每事件热点路径；超时有降级路径（审核实测：_optimize 调用点唯一 business.py:1050，触发 bars % optimize_period == 0（period=20）仅周期路径；三条降级确定性——历史不足/优化器 ValueError/未收敛均沿用上轮 risk_weights；risk_weight 仅 advisory 载荷 L1090-1092 不改实际目标权重）

## C. 端口与流匹配契约（Task 3，§15–16）

- [x] C1 每个统一体 subscribe/produce 可枚举为输入/输出端口（config/ports.py）；端口为编译期视图，非运行时对象，不参与快照（已验证 2026-11-10：derive_in/out/ports ports.py:438-529；engine/ 目录 grep "ports" 零匹配；once digest 8861344b… 不变活体断言 test_m4.py:599-613 实测通过）
- [x] C2 端口族注册表存在，§16.12 九字段齐备；最小必备集 14 族（Normal/Filtered/Timer/TimerTrigger/Control/Snapshot/Delta/Command/PoolRead/PoolWrite/PoolCommand/Metric/Alert/CrossProcess）注册齐全（已验证：PortFamily.to_dict 九键 ports.py:133-145；14 族与 §16.11 doc:1390-1393 逐一相符；A 组用例 + summary families=14 断言通过）
- [x] C3 linter 实现 E-PORT-01..E-PORT-17，每个错误码至少一个触发用例通过（tests/test_ports.py）（已验证：17 触发用例逐一实测通过 test_ports.py:373-614，_check 断言六键结构+error 级；test_ports 47 passed in 0.96s）
- [x] C4 未注册端口族被 E-PORT-12 拦下；双向端口被拦；方向错用被拦（已验证：E-PORT-12/13/14 ports.py:846-923 实现直读；每条 issue level=="error" 断言 test_ports.py:369；三个触发用例实测通过）
- [x] C5 提升/降合 PortMap 六字段记录落地；缺记录被 E-PORT-11 拦下（已验证：PORT_MAP_KEYS 六键 ports.py:1106-1113；活样本 artifacts/refactor/refactor-promote-1794277515490.json port_map 恰六键实读核对；tools/refactor.py:88-91 写前 validate_port_map）
- [x] C6 可视化：卡片顶边输入/底边输出端口标记；连线接端口标记；标记颜色=schema 色；TimerIn 环形、PoolWrite 收敛、PoolRead 发散；失败边红虚线+错误码 tooltip；未引入第二套节点类型/图形语法（已验证：test_port_markers_cover_15_6 test_m5_visual.py:216-242 通过；前端 17 标记断言全过；单 RAF；恰 4 文件 7444 行；node --check 双 JS 通过）
- [x] C7 合法图照常通过 linter 并渲染（既有 tests/test_m4 linter 用例不回归）（已验证：全量 313 passed + 32 subtests 91.14s；test_m4 单跑 33 passed 4.80s；lint EXIT=0 二十模式零 E-PORT 误报）

## D. S22 持久化与监控（Task 4，A6-2/A6-5）

- [x] D1 快照落盘：StateStore 快照持久化到盘（路径/大小/耗时记录入遥测）（已验证 2026-11-10：run.py:412-476 四物完整 parts/inflight/meta/records；self.last_persist→telemetry :97/:475/:847 R2 口径；专测 test_persist_writes_parts_and_telemetry_records + test_persist_directory_override 通过）
- [x] D2 A6-2：落盘→恢复→重放，最终状态与不中断直跑逐字节一致（tests/test_m6.py 实测）（已验证：40/20 分割 digest+逐 body 字节级终态一致；20/10 逐泵帧签名全等+seq 过滤事件终态全等；恢复五要素 :486-540；seq≥0 保号=core.py:136-143 既有语义；test_m6 7 passed 1.57s）
- [x] D3 A6-5：监控覆盖 F-OBS——队列水位/定时器堆规模/递归深度/快照树规模四指标入遥测与状态栏（已验证：_monitor_metrics :542-564 R1 结构口径（1+max(children)）；状态栏四芯片 index.html:29-33/app.js:859-864；test_monitor_four_metrics_in_telemetry 交叉核对全过）
- [x] D4 可视化：快照面板显示落盘记录；监控曲线（队列水位/堆规模/递归深度）随运行变化；数据只来自既有遥测通道，`engine/` 零改动（已验证：app.js:1435-1448 SnapshotViewer 落盘块；ops.js:382-386/:1302 监控三曲线第 5 流体格；渲染数据仅 /api/telemetry+/api/graph，新增仅按钮动作 POST /api/persist；engine/ 1148 mtime+行数双零变更；node --check 双 JS exit=0）

## E. S23 流替换/多进程/失败隔离（Task 5，A6-1/A6-3）

- [x] E1 A6-1：第二种流实现替换内存流，`engine/` 与 `bodies/` 行为代码零改动；两种流实现下同一事件序列 digest 一致（tests/test_m6.py 实测）（已验收 2026-11-10：runtime/streams.py 214 行 XProcBus(loopback=True)+TransportStream 委托 Link；test_transport_stream_parity + test_xproc_bus_digest_identical 实测 store digest/事件签名/帧签名/monitor 全等；engine/ 仅 bus.py +peek +8（148→154，engine_total 1156），bodies/business.py mtime 零变更；审核独立复跑全量 328 passed + 32 subtests 68.15s）
- [x] E2 多进程=物理分区：2 进程分区各自独立引擎实例+订阅表+定时器堆+快照，仅经跨进程流实现通信，无共享调度器，无全局定时器协调器（Q8 决议执行）（已验收：runtime/partition.py 385 行 PARTITION_TABLE 22 体（proc_a 9/proc_b 13）+ 恰 2 条跨进程流（market.bar.clean tee cap64、pool.command cap32），与装配前预检逐体一致；每分区独立引擎/订阅表/定时器堆/快照，锁步 step A→B；B 侧到达判 B 容量、Latest 跨流装配拒绝（R2）；telemetry digest==digest_b、跨进程事件 meta.via="xproc"（R6 原 seq 不重编）、两轮运行 (A,B) digest 对全等；test_dual_process_end_to_end + teardown 实测进程数 0→0→0 无孤儿）
- [x] E3 A6-3：故障注入后健康策略/数据源照常运行；失败隔离面板显示健康状态；故障卡片变红（已验收：runtime/fault.py 139 行 HealthLedger 阈值 3 粘性 + GuardedBody 仅包叶子（普通类+`__getattr__` 委托）；隔离返回 (state, []) 输出丢弃、状态不动；test_fault_isolation_raise（momentum 隔离 failures==3 粘性、volatility 健康照常）+ test_fault_timeout_quarantine（volatility sleep 0.05s/deadline_ms=10，审核双跑稳定无 flake）+ test_graph_partition_health_and_fault_api（注入→隔离→清除→重挂恢复全链）全过；重挂即状态重置（R8））
- [x] E4 可视化：跨进程连线"══╳══"断开；状态栏"进程数：2"；订阅表"跨进程流"标签；EventTracer 跨进程标注（已验收：app.js:656-677 分区异属双段+中点 ══╳══ 文本（#d29922 与 style.css:2855 同值）；index.html:34-35 进程数芯片←telemetry.processes；app.js:1162-1179 订阅表跨进程流标签；app.js:991-993 EventTracer 跨进程投递徽标（envelope.meta.via）；失败隔离面板 index.html:221-225 + app.js:1560-1611 + card-failed 红框脉冲（style.css:2897-2912）；xproc 下 /api/persist+/api/restore+/api/fault 显式 400 + 按钮禁用（R5/R8）；渲染数据仅 /api/telemetry + /api/graph，动作端点沿 /api/persist 先例；ui 基线 7996 = test_m5_visual 实测同步（R9））

## F. S24 审计与 I 类容器（Task 6，A6-4/A6-7）

- [x] F1 A6-4：审计链 [订单事件]→[风控规则命中]→[拦截事件]→[告警事件] 四节点齐全、顺序正确、各带时间戳与 body_id（tests/test_m6.py 实测）（已验证 2026-11-10：拦截链 ①portfolio.target→②risk.rule_hit→③risk.block→④risk.alert 同 chain/ts/entity_id、逐节点 node/action/kind/rule/body_id/event_id/detail/ts（bodies/business.py:1146-1278 RiskGateBody，rule=max_weight）；放行链 ②′ order.risk_ok（action=pass）；回撤链 ①position.update→②risk.rule_hit→④risk.alert 边缘触发无③、复测不重复（business.py:1281-1379 RiskDrawdownBody，rule=exposure_limit）；审计环实例级 deque(maxlen=200) 不入 state，三 digest 逐字节稳定实证；AuditChainTests 7 项全过（test_m6.py:539-737），审核独立复跑 28 passed）
- [x] F2 审计可视化：拦截闪红+红粒子旁路；告警徽章计数与拦截数一致；审计日志按订单/规则/时间筛选；节点点击定位对应卡片（已验证 2026-11-10：「注入超限单」按钮 index.html:115→POST /api/inject_order app.js:2229-2242（xproc 态前端禁用 app.js:964-966+服务端 400 run.py:1405-1406）；徽章 col-audit-badge=blocked、title 含拦截/告警数（app.js:2098-2103）；红闪 card-audit-flash+audit-particle 贝塞尔旁路粒子（app.js:2154-2196、style.css:3020-3035，唯一 RAF 推进）；审计抽屉 audit-panel 实体/规则/时间即时筛选+记录 N/200（app.js:2127-2147）；行点击↔卡片 scrollToCard+EventTracer 双向定位（app.js:2211-2226）；60 注入→环 200 封顶+徽章=60 实测）
- [x] F3 A6-7：I 类部署容器模板可实例化；实例化配置过 linter 且可运行；联动 E-PORT-17 与"══╳══"可视化（已验证 2026-11-10：[模板：I] patterns.py:309-343 双进程 proc_a/proc_b、i.deploy→i.cross（CrossProcess 族 ══╳══）→i.map→i.out、流 i.in/i.cross/i.out；build_category("I") 结构全断言+lint errors=0 warnings=1；EventBus 治具实测 trace kinds=["i.in","i.in","demo.mapped"] 跨进程传播（模式 DSL 不能经 System 挂载，治具通道测试内注明）；去 processes→E-PORT-17×2（stream=i.cross）；分区契约负例「跨分区流未声明」+「统一体未分配分区」双触发）

## G. 收尾验收（Task 7，A6-6 + 退出条件）

- [x] G1 A6-6：压测脚本可复跑；吞吐/延迟 p50/p95/快照耗时基线记录入 artifacts/bench/ 与 tasks.md（含环境说明）（已验证 2026-11-11：tools/bench.py 256 行（装配=run.py:478 字面，22 统一体/26 流，seed=7 确定性，CLI 五旗标，--output 防覆盖 bench.py:206-233）；审核独立复跑 ×2（临时目录）——事件数 11242 三方全等、22 体采样数逐体吻合、top6 键/config/环境四字段三方全等（ALL-DETERMINISM-OK）；吞吐 2963.248/3632.983 ev/s 与基线 2012.555 同数量级（负载敏感已在 L106 注明）；快照 mean 2.01/2.38ms 同数量级；artifacts/bench/bench_baseline.json 2833B 六键与 tasks.md L106 逐字段一致（Intel64 Family 6 Model 58 / Python 3.11.7 / Windows-10-10.0.22000 / iterations=240）；tests/test_bench.py 2 用例 ×2 复跑 2 passed（1.45s/1.42s，预算 10s 裕度 ≥10×））
- [x] G2 前端行数基线：tests/test_m5_visual.py 常量为最小增量值并附说明；仍 4 文件、单一 RAF、单一数据源（已验证 2026-11-11：ui 8432=app.js 2675+index.html 296+ops.js 2326+style.css 3135（splitlines），与 test_m5_visual.py:208-214 上限相等即最小增量值（docstring「S24 风控审计+I 类联动上调 +436」）；RAF：app.js 0 调用点（L762 注释）、ops.js 恰 2 处（L1666/L2320，L1611 注释）；渲染数据仅 /api/telemetry+/api/graph（ops.js L5），Task 7 零新增端点（ui 零触碰 mtime 证据）；test_m5_visual.py 12 passed 6.17s）
- [x] G3 引擎行数基线 1156（Task 5 R4 清偿授权：仅 bus.py +peek +8，1148→1156，三处断言 test_m3:52/test_m4:32/test_m5:655 同步）与 core.py 基线 349 不变（复核）（已验证 2026-11-11：engine/ 1156（9 文件，core.py 349）行数复点不变，Task 7 开发窗口 mtime 零写入；formulas/ 1384（5 文件）锁定零变更；runtime/partition.py 385（T6-R15 态）不变）
- [x] G4 全量测试通过（中文 Windows 本机实测，含新增 test_formulas/test_ports/test_m6）（已验证 2026-11-11：全量 ×2（PYTHONUTF8=1）344 passed + 32 subtests（45.44s/42.36s）=342+32 基线+2（test_bench）精确增量，EXIT 0 ×2；compileall exit 0；node --check ui/app.js ui/ops.js exit 0 ×2；三 digest（once 8861344b…/demo ef341317…/real a8a7d24…）字节稳定随全绿套件复证）
- [x] G5 tasks.md 状态与本清单勾选同步；里程碑 MS-P1..MS-P7 全部上报（已验证 2026-11-11：tasks.md Task 1-7 全勾、MS-P1..P7 全上报（L10/17、21/33、34/43、47/52、53/59、60/65、69-74 逐一核对）；checklist.md A-G 组全勾随本条目闭环；状态同步）
