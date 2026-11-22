# 任务分解与里程碑跟踪（完成剩余计划）

> 状态：`[ ]` 未开始 / `[~]` 进行中 / `[x]` 完成
> 每个任务同时交付：功能实现 + 业务可视化 + 调试可视化（E/N/O/T），缺一不算完成（实施计划可视化强制检查清单）。
> 红线：`engine/` 不得改动（行数基线 1156，见 tests/test_m3.py:52、tests/test_m4.py:32、tests/test_m5.py:655；Task 5 R4 清偿唯一授权变更：engine/bus.py +peek +8（1148→1156），其余 engine/ 文件与 core.py 349 零改动）；所有新能力落 formulas/、runtime/、config/、bodies/、tools/、ui/。
> 主代理只写规范与任务；实现由开发工程师子代理执行，验收由审核工程师子代理执行。

## Phase 0 基线修复

- [x] Task 1: 修复中文 Windows 基线失败（5 项子进程编码测试）【验收通过：A1–A4 全 PASS，187/187 全绿】
  - [x] 定位并修复 `tests/test_m4.py`（L558、L593 两处 subprocess.run）、`tests/test_m5.py`（L199、L619、L632 三处）：
        - 子进程 env 注入 `PYTHONUTF8=1`（合并 `os.environ`，不破坏既有环境）
        - `encoding="utf-8"` 保留、追加 `errors="replace"` 兜底
        - 不改动 CLI 入口（run.py/backtest/tools）的控制台行为
  - [x] 同类排查：`tests/test_m3.py`、`tests/test_real_data.py` 等其余 subprocess 调用点补齐 env/容错（防患未然，仅测试侧）（实测：test_m3.py:561 已补齐；test_real_data.py 无 subprocess 调用点，无需改动）
  - [x] 验证：中文 Windows 本机 `python -m pytest tests/ -q --tb=short` 全部通过（≥187 项），无 UnicodeDecodeError（实测 187 passed in 31.19s）
  - [x] 里程碑上报：MS-P1 中文 Windows 基线全绿（达成）

## Phase 1 v1.4 契约落地（两支并行）

- [x] Task 2: 函数公式库（设计规范 v1.4 §13，形态 A/B/C/D）（§13 行界实测：v1.4 文档 docs/deepseek_text_20261109_27e47a.txt 行 686-965——四类形态定义 713-728、函数族清单 729-772（A:731/B:740/C:753/D:761）、状态归属与快照规则 773-785、四层加速 786-831、示例 843-915、融入规则 916-933、禁止项 934-950）【验收通过 2026-11-10：审核工程师实测 B1–B7 全 PASS + family_c 签名裁决 PASS——test_formulas.py 78 passed + 32 subtests in 1.09s；全量 265 passed + 32 subtests in 38.40s；engine/ 9 文件 1148 行零改动；3 项非阻断观察（cross_zscore 未分组口径锁定、cross_corr 声明范围外、family_a 34 导出+1 私有）】
  - [x] 新增 `formulas/` 代码包（与标准库同级，纯函数模块）：
        - `formulas/family_a.py`：无状态纯函数——clip/winsorize/tanh/sigmoid/log1p/sign、zscore/rank/scale/demean、MA/EMA/RSI/MACD/ATR（批量版）、corr/cov/beta、sharpe/sortino/max_drawdown/VaR/CVaR、return/log_return
        - `formulas/family_b.py`：增量滚动 `(window_state, x, params) -> (window_state', y)`——rolling_mean/rolling_sum（环形缓冲+滚动和）、rolling_var/rolling_std（Welford）、rolling_max/rolling_min（单调双端队列）、rolling_zscore、ema/dema/tema 递推、rsi/atr 递推、vwap（双累加器）、p2_quantile（P² 流式分位数，5 标记点）
        - `formulas/family_c.py`：横截面 `(view, params) -> values`——cross_rank、cross_zscore、industry_neutralize（分组 demean）、size_neutralize（单变量回归残差）
        - `formulas/family_d.py`：优化矩阵（按周期调用）——风险平价（循环坐标下降）、协方差收缩（Ledoit-Wolf）、单纯形投影/箱约束投影、最小方差组合（闭式/迭代）
  - [x] 状态归属（§13.5）：形态 B 状态为显式参数（由统一体存 L 槽随快照）；形态 C 视图由统一体存 V 槽；函数模块无模块级可变状态、无全局缓存、无函数注册表运行时分派
  - [x] 交叉验证（§13.9.10、17.49、19.40）：新增 `tests/test_formulas.py`——每个形态 B 函数配"增量逐点 vs 批量重算"对比（容差断言，默认相对误差 1e-9 以内，逐函数声明容差）；边界用例（窗口未满、全等值、NaN 输入策略、单调队列退化）；Welford 数值稳定性用例（大常数+小扰动）
  - [x] 接线热点统一体：`bodies/business.py` 的 MomentumFactorBody、VolatilityFactorBody、DualMaSignalBody、WeightsBody 改用公式库（O(1) 增量优先）；`engine/` 零改动
  - [x] 基线管理：接线后若浮点结果变化，显式更新 once 基线（tests/test_m4.py:36 DIGEST_BASELINE，对应 `run.py --once` 业务图自检）与真实回测 digest（重跑 `python -m backtest.cli --save artifacts/real_backtest.json` 更新产物），新旧值与原因记录于本文件「基线变更记录」；once1.txt/once2.txt 为无引用遗留快照，可一并重生成保持一致；test_real_data.py 仅断言 digest 长度（64）不钉值，无需改断言；禁止其他测试无声失效
  - [x] 形态 D 接线示范：WeightsBody 或回测周期任务按定时周期调用 family_d（不在每事件热点路径），超时降级沿用上次结果
  - [x] 业务可视化：接线后业务卡片数值语义不变（动量/波动率/信号卡片照常更新）；调试可视化：BodyInspector 显示热点统一体调用耗时（复用既有 O 面板）
  - [x] 里程碑上报：MS-P2 公式库落地 + 交叉验证通过
- [x] Task 3: 端口与流匹配契约 + 端口族注册表（设计规范 v1.3 §15–16，v1.4 收录）（行界实测：v1.4 文档 docs/deepseek_text_20261109_27e47a.txt 中 §15 端口与流匹配契约为 1039-1182 行、§16 端口族注册表为 1183-1411 行（§16.12 九字段注册表结构含于其内）、§17 统一体负面清单 1412-1471 行——E-PORT-01..17 错误码语义、PortMap 六字段、可视化标记语义均以 §15/§16 原文为准）【验收 2026-11-10 PASS：C1–C7 全过——审核工程师独立复跑全量 313 passed + 32 subtests（91.14s）、test_ports 47/47、lint EXIT=0 二十模式零 E-PORT 误报、三 digest 逐字节不变、engine/ 1148 与 formulas/ 未动、ui 恰 4 文件 7444 行；证据详见 checklist.md C 组】
  - [x] 新增 `config/ports.py`：
        - InPort/OutPort 编译期视图（流同一性、filter/kind 集合、载荷语义 sem、版本区间、分区键对齐、顺序语义、背压/容量/丢弃策略、pri_class、port_role；port_role 仅文档/linter/可视化用）（声明表面实测：Body(id/subscribe/produce/state/fn/label/filters) + self.out_kinds + timer_registrations()——InPort 由 subscribe 条目+filters 推导，OutPort 由 produce 条目推导，TimerIn 角色由 timer_registrations() 推导）
        - 端口族注册表：§16.12 九字段（name/direction/sem/schema_domain/allowed_roles/forbidden_roles/default_match/linter_rule/visual_mark）；最小必备集 14 族：Normal、Filtered、Timer、TimerTrigger、Control、Snapshot、Delta、Command、PoolRead、PoolWrite、PoolCommand、Metric、Alert、CrossProcess
        - 统一体 subscribe/produce 枚举为端口（从既有 DSL/订阅声明推导，不新增运行时对象）
  - [x] linter 集成（`config/linter.py`）：实现 E-PORT-01..E-PORT-17 全部错误码检查——流不一致、kind 不兼容、载荷语义不匹配（delta 接 snapshot 等）、版本不兼容无适配体、分区键未对齐无 Sharder/Join、顺序不满足、不可丢端口配可丢弃、PoolWrite 非单一入口/PoolRead 被当写接口、折叠态调用参数不匹配、纯组织消除不等价、提升/降合缺 PortMap、未注册端口族、方向错用、双向端口未拆分、TimerIn 非唯一定时器来源、Observation 改主路径背压、跨进程端口缺进程边界容器（集成面实测：E-PORT-XX 可直接作为 `RULES` 新条目——规则 id 为自由字符串，命中经 `_issue()`（字段 rule/level/body/stream/message/fix），检查函数循 `_check_lN` 模式由 `lint_graph()` 调度；tools/lint.py 报告顶层结构不变，既有 test_m4 linter 用例（report.json 4 键 + patterns≥20）不得回归）
  - [x] 提升/降合 PortMap：from/to/filter_merge/version_migration/snapshot_boundary/replay_compatibility 六字段记录；E-PORT-11 检查接入（与既有提升/降合语义差异 JSON 记录并存）
  - [x] 可视化（15.6）：卡片顶边=输入端口小标记、底边=输出端口小标记；连线必须接到端口标记；端口标记颜色=schema 颜色；TimerIn 环形标记、PoolWrite 收敛标记、PoolRead 发散标记；匹配失败边红色虚线+错误码 tooltip；展开面板显示 PortMap；不引入第二套节点类型或图形语法（仍 4 个前端文件，行数基线上调为最小增量并更新 tests/test_m5_visual.py 常量；基线机制实测：test_m5_visual.py:208-214 断言恰 ["app.js","index.html","ops.js","style.css"] 4 文件 + 总行数 ≤7300，上调 214 行常量为最小增量并在本文件记录理由）
  - [x] 测试：新增 `tests/test_ports.py`——每个错误码至少一个触发用例 + 一个合法图通过用例；未注册族被拦；双向端口被拦；注册表 14 族齐全断言
  - [x] 里程碑上报：MS-P3 端口契约 + 注册表 + linter + 可视化标记

## Phase 2 M6 生产化（顺序执行，S22→S23→S24）

- [x] Task 4: S22 持久化与监控（D6-2/D6-5，验收 A6-2/A6-5）【验收 2026-11-10 PASS：D1–D4 全过——审核独立复跑全量 320 passed + 32 subtests（=313+7 精确）、test_m6 7 passed 1.57s、lint EXIT=0 rules=27、node --check 双 JS、三 digest 不变、engine/ 1148 行 mtime+行数双零变更、once1/2 本机重跑字节全等自证；R1/R2/R4 三裁决合规；证据详见 checklist.md D 组】
  - [x] StateStore 持久化：快照按 body_id 落盘（目录 artifacts/snapshots/ 或运行参数指定），落盘记录（路径/大小/耗时）入遥测；恢复入口（从快照重建 StateStore 并继续重放）
  - [x] A6-2 验收测试（`tests/test_m6.py` 新增）：落盘→恢复→重放同一事件序列，最终状态与不中断直跑逐字节一致（复用既有重放一致性断言模式）
  - [x] 监控（A6-5 覆盖 F-OBS）：遥测新增/汇总"队列水位、定时器堆规模、递归深度、快照树规模"四指标（数据来自引擎既有 trace/遥测通道，engine/ 零改动；表面实测：system.telemetry() 于 run.py:657 已聚合 trace.snapshot() 与 timer.snapshot_now()，/api/telemetry 端点 run.py:910-911，trace 事件种类含 snapshot_bytes/backpressure/timer_fired（run.py:434），/api/snapshot 端点 run.py:889——四指标从这些既有通道聚合派生，不新增采集路径）
  - [x] 业务可视化：顶部状态栏显示四指标；调试可视化：快照面板（SnapshotViewer）显示落盘记录列表（路径/大小/耗时），监控曲线面板显示队列水位/堆规模/递归深度三条曲线随运行变化
  - [x] 里程碑上报：MS-P4 S22 完成
- [x] Task 5: S23 流实现可替换 + 多进程 + 失败隔离（D6-1/D6-3/D6-6，验收 A6-1/A6-3）【验收 2026-11-10 PASS：E1–E4 全过——审核独立复跑全量 328 passed + 32 subtests 68.15s、test_m6 14 passed 7.62s（7 存量 + 7 新增）、fault 定向双跑稳定、lint EXIT=0 errors=0、node --check 双 JS、三 digest 不变（once/real/demo 逐字节复验）、engine 1156（仅 bus.py +peek +8，core 349 不变）、ui 7996（2417/280/2326/2973 splitlines）、进程数 0→0→0 无孤儿；R4 清偿完成（run.py 私读→bus.peek 13 处全在 persist/restore，TODO 归零）；裁决 R1–R10 全落地；证据详见 checklist.md E 组】
  - [x] 流实现可替换（A6-1）：新增 `runtime/` 代码包，提供第二种流实现（跨进程传输流，如 multiprocessing 管道/文件队列）；替换内存流时 `engine/` 与 `bodies/` 行为代码零改动（仅装配/配置差异）；测试断言两种流实现下同一事件序列 digest 一致（缝隙实测：引擎核心仅经总线协议消费流——core.py 调 bus.streams()/stream()/push()/next_batch()/backpressure_total() 并读 queue.spec（core.py:78/84/141/150/160/271），无 isinstance 硬检查，duck-typing 可行；EventBus.add_stream 内部硬编码实例化 StreamQueue（engine/bus.py:108），故替换层在总线级——runtime/ 提供协议兼容总线（含跨进程传输流），装配处注入 engine；next_batch 按注册顺序排空（bus.py:133-138，dict 保序），替换实现必须保持同一确定性排空序，否则 digest 一致断言必败）
  - [x] 多进程物理分区（D6-3，Q8 决议执行）：runtime 编排 2 进程分区（如：进程 A 数据+信号，进程 B 组合+订单+撮合），每分区独立引擎实例+订阅表+定时器堆+快照，分区之间只经跨进程流实现通信，无共享调度器；禁止全局定时器协调器
  - [x] 失败隔离（A6-3）：单策略/数据源故障（异常或持续超时）不影响其他策略照常运行；失败隔离面板显示每个策略/数据源健康状态（健康/故障/恢复）；故障卡片变红
  - [x] 业务可视化：跨进程连线在 ProcBound 卡片处断开为"══╳══"；状态栏显示"进程数：2"；订阅表面板出现"跨进程流"标签；EventTracer 跨进程事件标注"跨进程"；失败隔离面板可见
  - [x] 测试（`tests/test_m6.py` 扩展）：流替换 digest 一致；两进程分区端到端运行产出正确事件；故障注入后健康分区不受影响
  - [x] 里程碑上报：MS-P5 S23 完成
- [x] Task 6: S24 风控审计 + I 类部署容器（D6-4/D6-7，验收 A6-4/A6-7）【验收通过 2026-11-10：F1/F2/F3 全 PASS + E2 装配路径复验 PASS + T6-R15 热修复核 PASS——审核独立复跑全量 342 passed + 32 subtests（43.05s/44.13s）、test_m6 28 passed 7.88s、三 digest 逐字节稳定（once 8861344b…/demo ef341317…/real a8a7d24…）、lint/compileall/node --check 全绿、engine/ 1156 零触碰、开发窗口变更集恰 12 文件、无 _tmp*/无孤儿进程】
  - [x] 审计链（A6-4）：风控拦截产出完整事件链 [订单事件]→[风控规则命中]→[拦截事件]→[告警事件]，每节点带时间戳与 body_id，事件级可审计；审计数据可按订单/规则/时间筛选查询（实施前现状实测：RiskGateBody 于 bodies/business.py:1022-1090 订阅 portfolio.target，拦截规则 weight>max_weight(0.3) 或 <0，被拦截路径仅产出单条 risk.alert {id,weight,limit,reason}——需拆分拦截节点并补规则命中节点，放行路径产出 order.risk_ok {id,weight,side,price,ts}；关联键用 entity_id（payload.id 或 event.subject），事件已带 ts 与 meta {"body": body_id}；DrawdownMonitorBody business.py:1094 亦产出 risk.alert（敞口上限 200000）；注意新增审计事件种类/流将改变业务图事件流与结构 → run.py --once digest 与 artifacts/real_backtest.json 需按基线变更记录规范重新实测并显式更新，tests/test_m4.py:36 同步。实施后：RiskGateBody 迁至 bodies/business.py:1146-1278——拦截链四节点 ①portfolio.target→②risk.rule_hit→③risk.block→④risk.alert（同 chain/ts/entity_id，rule=max_weight，逐节点 node/action/kind/rule/body_id/event_id/detail/ts），放行链保留 ②′ order.risk_ok（action=pass）；RiskDrawdownBody 迁至 business.py:1281-1379——回撤链 ①position.update→②risk.rule_hit→④risk.alert（边缘触发，rule=exposure_limit，复测不重复触发）；新增 risk.rule_hit/risk.block 流（BUSINESS_DSL 事件流 23→25，tests/test_m5.py:319-347 精确集断言同步）；审计环实例级 deque(maxlen=200) 不入 state → 本条尾部预警的 digest 更新以实例级审计环规避：once/demo/real 三通道 digest 逐字节不变（2026-11-10 审核独立复测，tests/test_m4.py:36 原断言通过，无需基线变更条目））
  - [x] 审计可视化：拦截时风控卡片闪红、红粒子沿旁路飞向绩效层；绩效层告警计数徽章；点击徽章底部展开审计日志；审计链节点点击定位到对应卡片（EventTracer 审计链展开视图）
  - [x] I 类部署容器（A6-7）：模式库新增 I 类部署容器模板（进程边界容器，声明跨进程流与进程边界）；模板可实例化生成可运行配置；联动 E-PORT-17 检查与"══╳══"可视化
  - [x] 测试（`tests/test_m6.py` 扩展）：注入超限订单→审计链四节点齐全且顺序正确；告警徽章计数与拦截数一致；I 类容器模板实例化通过 linter 且可运行（实测 2026-11-10：test_m6.py 986 行 28 测试全过=14 原有+7 审计链+4 I 类模板+3 装配回归 XProcAssemblyRegressionTests；T6-R15 热修：runtime/partition.py L105+L116 两处修复 S23 遗留装配缺陷（POST /api/xproc 启动恒 400——L105 以进程名对 body-id 列表成员判断恒 False；L116 B1 豁免无 DSL 生产者流 timer.ticks），声明路由检查 L117-135 与 L99-111 零弱化，385 行不变）
  - [x] 里程碑上报：MS-P6 S24 完成（达成）

## Phase 3 收尾验收

- [x] Task 7: 生产压测基线 + 端到端验收（A6-6 + 全计划退出条件）【验收通过 2026-11-11：G1/G2/G3/G4 全 PASS——事件数 11242 三方全等+22 体采样数逐体吻合（ALL-DETERMINISM-OK）、全量 344+32 ×2（45.44s/42.36s）、compileall/node --check 全绿、三 digest 复证、变更集恰 4 项、红线零触碰、无 _tmp*无孤儿；R16 偏差①②③（tools/ 无 __init__.py 循 lint 先例/BUSINESS_DSL 无 dual_ma（业务图以 signal.threshold 覆盖信号主体）/warmup=6 证据驱动）核验接受；非阻断观察 3 条（吞吐负载敏感已在 L106 注明、裕度口径差异均远超 5×、全量耗时负载差异）】
  - [x] 压测脚本 `tools/bench.py`（或等价入口）：业务图全链路压测，记录吞吐（事件/秒）、关键统一体延迟 p50/p95、快照耗时；结果写入 `artifacts/bench/`（JSON）并在本文件记录基线数值与测试环境（CPU/Python 版本/迭代数）；可复跑且结果可复现
  - [x] 前端行数基线复核：`tests/test_m5_visual.py` 常量为实际最小增量值；单一 RAF、单一数据源不变；引擎行数基线 1156（Task 5 R4 清偿授权 engine/bus.py +peek +8 后现值，见「基线变更记录」）与 core.py 基线 349 不变复核
  - [x] 全量测试通过（中文 Windows 本机实测，含 tests/test_formulas.py、tests/test_ports.py、tests/test_m6.py 新增）
  - [x] checklist.md 逐项由审核工程师勾选；tasks.md 状态同步；里程碑报告：生产可用，退出 M6，全部系统计划完成（按协议执行口径：审核工程师逐项验证并附证据、主代理记录勾选；A-G 七组全勾、Task 1-7 全勾、MS-P1..P7 全上报——2026-11-11 归档闭环）
  - [x] 里程碑上报：MS-P7 端到端验收通过（达成）

## 任务依赖

- Task 1 → Task 2、Task 3（基线先绿，再并行两支）
- Task 2 ∥ Task 3（互不依赖，可并行）
- Task 2、Task 3 → Task 4 → Task 5 → Task 6（生产化顺序；Task 3 的 CrossProcess 端口族与 E-PORT-17 是 Task 5/6 前置）
- Task 6 → Task 7（最后验收）

## 里程碑上报节点

| 节点 | 上报内容 |
|---|---|
| MS-P1 | 中文 Windows 基线全绿 |
| MS-P2 | 函数公式库落地 + 交叉验证通过 |
| MS-P3 | 端口契约 + 注册表 + linter + 可视化标记 |
| MS-P4 | S22 持久化/监控完成（A6-2/A6-5） |
| MS-P5 | S23 多进程/流替换/失败隔离完成（A6-1/A6-3） |
| MS-P6 | S24 审计/I 类容器完成（A6-4/A6-7） |
| MS-P7 | 压测基线 + 端到端验收（退出 M6，全部计划完成） |

## 基线变更记录（接线公式库后填写）

- once 基线 digest：旧 `0406ae12d4fe303ed1ac18b5283f0d3ae973d8071b56625e39debe8451faa8b5`（tests/test_m4.py:36 DIGEST_BASELINE，`run.py --once` 业务图自检，Task 1 验收实测通过）→ 新 `8861344b3e683fe0bb462e1bd86e9d4eb83ba02466474b9988cb0001ce389959`；原因：四个热主体接线 formulas 公式库——动量因子改用 family_b.rolling_roc(6)（状态键 history→roc，滚动基数为 `_round` 后收盘价）、波动率因子改用 family_b.rolling_std(5)（Welford 滑窗，状态键 history→prev/std）、双均线信号改用双 family_b.rolling_mean + prev_fast/prev_slow 槽位（状态键 closes→mas）、权重主体新增 prev/returns/bars/risk_weights/optimize 状态与 `risk_weight` advisory 载荷字段（周期路径 family_d LW 收缩 + 风险平价），统一体状态 schema 变化 → digest 更新（2026-11-09 实测，`run.py --once` 与 test_m4 实测一致）
- 真实回测 digest：旧 `f5d8431bd4092d8def84e961f5865a8ce9020213be294becbef675dc5d665bac`（artifacts/real_backtest.json:26，当前代码产物，2026/11/8 生成）→ 新 `a8a7d24de622bd25b674c5878031857d605a75d20e296cf02a08eba56767c022`；原因：同一接线影响传导至真实数据回测链（通达信本地日线 6 标的、198 交易日、1188 Bar）：双均线 rolling_mean 增量累加与原 fresh sum 存在 ~1e-13 数值差、动量滚动基数取整口径统一、状态 schema 变化，digest 相应变化；指标实测 equity=970436.768041 net_return=-0.029563 max_drawdown=-0.08169746 turnover=6538781.192985 fills=33 points=178（2026-11-09 `python -m backtest.cli --save artifacts/real_backtest.json` 实测）
- 更正记录：初稿预填的旧值（once `6c4f42...`、real `ce7079...`）来自早期会话的过期快照，Task 1 验收时经审核工程师与仓库实测核实更正为现值（once 以 test_m4.py:36 实测通过值为准，real 以 artifacts/real_backtest.json 现值为准）；once1.txt/once2.txt 为同期无引用遗留产物，接线后可重生成保持一致（已于 2026-11-09 重生成：`run.py --once --iterations 5 --dsl demo` 两次运行逐字节一致，demo 快照 digest `6c4f4233...` → `ef341317f347f12654656a23e9eca82d5cb7c2b328dfd5dc97e7b36bd229a098`）。
- linter 规则数基线（Task 3 端口契约并入）：旧 10（tests/test_m4.py 规则表断言恒为 L1–L10、摘要与报告 rules 计数 10）→ 新 27（规则表恒为 L1–L10 + E-PORT-01..17 且按序，tests/test_m4.py test_rules_always_in_order 与报告断言同步 27）；原因：config/ports.py port_issues 的 17 条端口契约规则（E-PORT-01..10、12..17）并入 config/linter.py lint_graph，RULES 表由 10 扩至 27；tools/lint.py 报告键集不变（rules/issues/summary/promotions/eliminations/patterns/thresholds），仅 rules 计数随规则表自然增长；20 个合法模式实测零 E-PORT 误报（2026-11-09 实测，tests/test_m4.py 33 passed）
- 前端行数基线（Task 3 §15.6 端口标记）：旧 7300（tests/test_m5_visual.py test_frontend_file_and_line_baseline ≤7300；app.js 2179 / index.html 232 / ops.js 2160 / style.css 2729）→ 新 7444（app.js 2253 / index.html 233 / ops.js 2160 / style.css 2798，+144）；原因：§15.6 端口可视化最小增量——卡片顶边=输入端口、底边=输出端口小标记（.pmark，色=schema 色），TimerIn 环形 / PoolWrite 收敛 / PoolRead 发散 / CrossProcess 跨界形状，连线锚到端口标记（无标记退回卡片边缘），匹配失败边红色虚线 + S/K/M/V → E-PORT-01..04 错误码 tooltip，图例新增端口标记区，重构记录面板（展开面板）显示 PortMap 摘要行，帮助区新增一行；仍固定 4 前端文件、单一 RAF 循环、数据仅来自 /api/telemetry + /api/graph（2026-11-09 实测 splitlines，tests/test_m5_visual.py 12 passed）
- 前端行数基线（Task 4 S22 持久化与监控）：旧 7444（tests/test_m5_visual.py test_frontend_file_and_line_baseline ≤7444）→ 新 7601（app.js 2275 / index.html 246 / ops.js 2229 / style.css 2851，+157）；原因：S22 可视化最小增量——顶栏四监控芯片（队列/堆/递归/快照，数据 telemetry.monitor 四指标），SnapshotViewer 新增落盘记录列表（目录/逐片路径/大小/耗时/合计，telemetry.persist 最近一次口径），监控曲线第 6 动画单元（queue_level/timer_heap/recursion_depth 三曲线，OPS_VIEWS 配置表 +1 行，单一 RAF 循环不变），操作台新增「落盘快照」按钮（POST /api/persist），帮助区新增两行，ops-grid 扩为 5 流体列 + 侧栏；仍固定 4 前端文件、单一 RAF 循环、数据仅来自 /api/telemetry + /api/graph（2026-11-10 实测 splitlines，tests/test_m5_visual.py 12 passed）
- 引擎行数基线（Task 5 S23 E1 流实现可替换）：旧 1148（tests/test_m3.py:52、tests/test_m4.py:32、tests/test_m5.py:655 三处 ENGINE_LINE_BASELINE）→ 新 1156（+8）；原因：engine/bus.py 流观测契约收紧——EventBus.peek(name) 复用 stream() 查找，未注册流名显式抛 KeyError（流观测/自检场景错误显式化，非静默返回），engine/bodies/ 与其余 engine/ 文件零改动；三处断言已同步 1156（tests/test_m3.py:52 / test_m4.py:32 / test_m5.py:655，其中 test_m5.py:655 为第三处同步点，评审补充发现）；once/真实回测/demo 三 digest 复测不变（2026-11-10 实测，tests/test_m3.py 41 passed、test_m4.py 33 passed、test_m5.py 35 passed）
- 前端行数基线（Task 5 S23 双进程分区与失败隔离）：旧 7601（tests/test_m5_visual.py test_frontend_file_and_line_baseline ≤7601）→ 新 7996（app.js 2417 / index.html 280 / ops.js 2326 / style.css 2973，+395，splitlines 口径）；原因：S23 可视化最小增量——顶栏进程数芯片（telemetry.processes）+ 双进程互斥态（运行中禁用落盘/注入故障，R5/R8），跨进程连线中点断开并标 ══╳══（琥珀点线，De Casteljau 取段，两段共享 data-*），订阅表跨进程流徽标、事件行跨进程投递徽标（envelope.meta.via）、卡片分区徽标（graph.cards[].partition），失败隔离面板（telemetry.health 摘要：状态/失败计数/最近错误，红色脉冲卡 card-failed），操作台「双进程」「注入故障」按钮（POST /api/xproc、POST /api/fault，动作端点遵循 /api/persist 先例，不新增渲染数据通道），故障注入抽屉（统一体候选/类型/消息/超时参数），帮助区新增两行，失败隔离迷你火花（OPS.series.health + drawMiniSparks 配置 +1 行）；仍固定 4 前端文件、单一 RAF 循环、数据仅来自 /api/telemetry + /api/graph（2026-11-10 实测 splitlines，tests/test_m5_visual.py 12 passed）
- 前端行数基线（Task 6 S24 风控审计与 I 类容器）：旧 7996（tests/test_m5_visual.py test_frontend_file_and_line_baseline ≤7996）→ 新 8432（app.js 2675 / index.html 296 / ops.js 2326 / style.css 3135，+436，splitlines 口径）；原因：S24 审计可视化最小增量——操作台「注入超限单」按钮（POST /api/inject_order，xproc 态前端禁用+服务端 400），绩效列告警徽章 col-audit-badge（计数=telemetry.audit.blocked，title 含拦截/告警数，0 时隐藏），审计日志抽屉 audit-panel（实体/规则/时间三维即时筛选，倒序最新在前，记录 N/200 摘要，行点击 scrollToCard+applyVisualFocus 与 EventTracer 展开双向定位），拦截红闪 card-audit-flash（重排重启+1700ms 移除），audit-particle 红粒子 SVG 贝塞尔旁路 3 粒子（唯一 RAF drawParticles 推进，完成即清理，新拦截以 event_id 集合去重防误触发），帮助区新增条目；仍固定 4 前端文件（ops.js 2326 零 audit 子串）、单一 RAF 循环、数据仅来自 /api/telemetry + /api/graph（2026-11-10 实测 splitlines，tests/test_m5_visual.py 12 passed；三 digest 逐字节不变——Task 6 预警的 digest 更新以实例级审计环 deque(maxlen=200) 不入 state 规避，once 8861344b… / demo ef341317… / real a8a7d24… 审核独立复测一致，无需 digest 基线条目）
- 压测基线（Task 7 生产压测）：新增 tools/bench.py（业务图全链路压测，装配与 run.py:478 一致 compile_graph(BUSINESS_DSL, expand=False, eliminate_pure=True)=22 统一体/26 流，BacktestClock+seed=7 确定性合成数据，默认 warmup=6/iterations=240/snapshot_runs=50，入口沿用 tools/lint.py 先例）+ tests/test_bench.py（2 用例：小迭代冒烟键集/环境字段/p50≤p95/吞吐>0/快照字段/六关键统一体覆盖断言 + 复跑结构稳定，不钉绝对值，计时预算 10s≈5× 实测裕度）+ artifacts/bench/bench_baseline.json（稳定文件名，结构 environment/config/throughput/latency/snapshot/generated_at）；三组指标实测（Intel64 Family 6 Model 58、Python 3.11.7、Windows-10-10.0.22000）：吞吐 11242 事件/5.586s=2012.6 事件/秒（deliveries 口径=投递到统一体的事件数，预热 6 帧不计入，46.84 事件/帧），关键统一体延迟 p50/p95 ms：factor.momentum 0.3767/0.9452（n=119）、factor.volatility 0.4087/1.2764（n=119）、signal.threshold 0.5140/5.7347（n=115）、portfolio.weights 0.1810/1.1312（n=236）、risk.gate 0.2441/0.3017（n=2）、risk.drawdown 0.0532/0.0532（n=1），快照 mean/p50/p95=4.6476/1.3558/26.7752 ms（n=50，终态重复 50 次引擎每帧字节级快照路径含逐片 sha256）；复跑差异：两次复跑顶层键集/latency 键集（22 统一体全覆盖）/config 逐次一致、事件数逐次一致（11242），吞吐 2012.6 vs 1679.1 事件/秒（~20% 波动，GC/调度噪声），高样本主体 p50 差异 ≤13%，p95 波动较大（GC 尖峰支配）；口径说明：seed=7 确定性轨迹下订单执行链仅在最初约 30 帧爆发窗口活跃（risk.gate n=2/risk.drawdown n=1 及订单/成交链样本源于该窗口，其后为上游恒稳段），故预热取 6 帧以使两类工作负载均落入计量段（400 帧逐桶诊断确认）；DualMaSignalBody 注册类型 dual_ma 仅存在于真实图（config/real_graph.py:67），业务图无此主体，延迟覆盖以 signal.threshold（SignalThresholdBody）为业务图信号主体（2026-11-11 实测，tools/bench.py 默认参数两次复跑，tests/test_bench.py 2 passed）
