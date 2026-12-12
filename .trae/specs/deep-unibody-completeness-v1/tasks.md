# Tasks

- [x] Task 1: 深度基线盘点与设计要求提取
  - [x] 1.1 ✅已执行（2026-12-07 业主令「马上删除」）：删除既有测试电池——提交 8ec8be0（97 文件 45006 行，含 test_platform_bodies.py 与全部旧测试；无保留、无下限）；242 文件废弃清单留痕 _evidence/tests-disposal-20261207/废弃清单.txt
  - [x] 1.2 全量登记：115 类型（config/graph.py:3016 TYPE_FACTORIES）、94 体＋100 流（config/business_graph.py:11 BUSINESS_DSL）、20 底部页签（issues/tests/testpanel/defdiff/review/artifacts/gen/expression/events/contracts/timers/snapshots/audit/collab/refactor/publish/pubwiz/compile/dsl/observe）、7 阶段段（设计/校验/测试/生成/审查/发布/观测）、检查器七页签、全部面板与对话框——逐项 id/名称/入口/声称功能
  - [x] 1.3 嫌疑分类（基线暂定——旧测试已删除无证据可依；随 Task 3-5 套件结果持续更新，基线清单为活文档）：真实功能证据在｜仅存在（代码或标签在，无行为验证）｜空壳嫌疑（无实现或不可达）
  - [x] 1.4 **设计要求提取**：docs/ 设计文档逐文档提取→编号设计要求清单（唯一完整依据）；测试计划（每类型/每流：真实配置构造、全功能面与自由功能清单、期望值溯源设计要求编号、正反合用例设计、观测点）；设计文档未规定处列「设计缺口清单」呈业主，禁许愿式臆造期望——至 _evidence/（仓库外）
  - [x] 1.5 p95 延迟基线实测（A7）：默认运行实测 p95/背压/停留基线，拟定目标阈值呈业主裁定

- [x] Task 2: 深度开发强制标准固化
  - [x] 2.1 新立 `.trae/specs/deep-unibody-completeness-v1/深度开发强制标准.md`（**docs/ 为设计文档目录：唯一完整依据，禁止侵入——不增不改不删**）：存在≠完成、可见≠可用红线；功能执行证据要求；强制可视化要求；完备测试标准（系统只有引擎和统一体／测试一个统一体＝测试整个系统／完整实例化定义／正反合完备无漏判据／期望值唯一溯源设计文档——测试不是许愿／**测试有效性公理：测试合格⇒设计要求满足，测试合格却仍不符合设计＝测试不正确不完整**／设计要求↔测试覆盖矩阵无孤儿／禁孤立点模糊测试）；四维量规（A1 判据：≥3 级行为化分级＋每级证据要求＋聚合规则含一票否决＋第三方复核程序）——**量规发审通过后方可在 Task 8 使用，未过审量规评分一律无效**
  - [x] 2.2 审核制度条款入档：验收判定仅认功能执行证据（新测试套件结果）；审核方按 Task 9.2 协议独立复跑

- [x] Task 3: 引擎完整测试套件（正反合完备无漏）
  - [x] 3.1 引擎机制清单：事件总线（投递/顺序/背压）、定时器堆、遥测单通道、快照差异、生命周期管理、调度、错误路径——逐机制正（正常路径）反（错误/边界）用例设计，期望值溯源设计要求
  - [x] 3.2 逐机制详细实例化测试（真实场景数据、具体值/序列/状态断言，禁模糊断言），tests/ 新建
  - [x] 3.3 fail 处置按 A3 三分法：engine 侧缺陷→「引擎侧缺陷清单」呈业主裁定，无裁定不动 engine 一字节

- [x] Task 4: 115 统一体完整测试套件（每个统一体＝整个系统测试；正反合完备无漏；测试不是许愿）
  - [x] 4.1 每统一体全系统上下文测试模板：真实引擎＋其流＋依赖组合实例化（**禁孤立单元测试**）＋全功能面（标准生命周期/全部订阅事件处理/全部输出/自由功能逐个调用详测/状态迁移）＋正反合（正＝正常路径详测；反＝错误/非法输入/边界；合＝全系统组合效应：下游传播/状态/遥测/审计）＋期望值溯源设计要求＋具体断言
  - [x] 4.2 115 统一体逐一详测（A8：单一入口＋确定性输出＋参数化抽样复跑，可复跑形态保全 _evidence/）
  - [x] 4.3 **设计要求↔测试覆盖矩阵**：1.4 设计要求清单逐条映射覆盖测试，无孤儿要求（公理成立的结构保证）
  - [x] 4.4 fail 清单按缺陷定位三分法处置（A3）：config/ui 侧→本 spec 内修复（守卫照旧）；engine 侧→呈业主裁定，无裁定不动 engine 一字节
  - [x] 4.5 94 体在图组合运行（合层收口）：默认设计全图推进逐体效应＋全图运行至完成（A5 操作定义），输出 verdict 表（_evidence/）

- [x] Task 5: 100 流连线功能正确性检验
  - [x] 5.1 逐流探针（A8 harness 保全同 4.2）：源注入带标记测试事件→汇观察到达＋载荷语义（字段/类型/时序）
  - [x] 5.2 断链/错接/悬空流检出并按三分法处置
  - [x] 5.3 输出 100 行 verdict 表（_evidence/）

- [x] Task 6: UI 完备性＋同构检验（强制可视化）
  - [x] 6.1 每类型 UI 三面检验（A8：可复跑 UI 探针＋截图脚本保全 _evidence/）：画布渲染/检查器完备且编辑生效（改值→图与引擎反映）/可视化反馈——逐项记录＋运行截图
  - [x] 6.2 UI↔DSL 同构双向映射表：DSL 全元素↔UI 表示一一对应，缺项清单与补全
  - [x] 6.3 关键交互逐项可达可执行：7 阶段段切换、20 页签打开操作、检查器编辑回路
  - [x] 6.4 缺项修复（app.js 解冻后守卫：新测试全绿＋UI 探针回归＋A2 断言修订纪律）

- [x] Task 7: 空壳清理与默认态修复
  - [x] 7.1 页签/面板/对话框实功能审计（打开→操作→真实结果）；空壳补全或移除，逐项记录处置与理由
  - [x] 7.2 默认态修复：定义库默认含可跑定义；校验 0 问题（A6 防博弈：修 BUSINESS_DSL 数据禁改校验器强度）；实时运行完成路径可达（A5 操作定义：完成判定事件＋默认数据集冷启至完成复现步骤，随任务发审）
  - [x] 7.3 简洁化：冗余入口/无价值面板移除；新测试全绿

- [x] Task 8: 统一体完成度档案建立
  - [x] 8.1 档案框架＋逐统一体四维评分（完成度/可用性/易用度/代码简洁完整——证据一律出自新测试套件 Task 3-5 结果）＋证据链＋运行截图；档案落 `.trae/specs/deep-unibody-completeness-v1/统一体完成度档案.md`（docs/ 禁止侵入；档头注明：本档属 change-id deep-unibody-completeness-v1 交付物）
  - [x] 8.2 同构结论＋高效证据入档（A7：默认运行 300s 内背压＝0、停留＝0；p95 按业主裁定阈值）＋整体总评

- [x] Task 9: 深度验收与闭卷
  - [x] 9.1 lead 全量复验：测试套件实跑复现＋探针复现＋档案抽查（复现失败即退回）
  - [x] 9.2 审核工程师深度验收（A4 协议）：(i) verdict 表全量机械对账（行数/逐行字段完整性/pass-fail 汇总/harness 输出交叉，非抽样）；(ii) 分层抽样实跑——全部 fail→修复项＋全部空壳处置项＋默认态修复项必抽＋随机通过项（≥15 类型＋≥10 流＋≥5 UI 三面，样本审核方自选、实现者不得代选）；(iii) 审核方独立新测试套件整轮＋默认态冷启复验＋视觉证据 vision 抽查 ≥10 图；(iv) 抽样任一复跑 fail→该域升级全量复跑
  - [x] 9.3 测试质量审＋**公理抽验**（业主禁模糊测试之守门）：审核抽样 ≥20 个新测试（跨引擎/统一体两层）读代码判定——全系统上下文/全功能面/正反合/具体断言/期望溯源；**公理抽验：套件全绿下抽查设计要求 ≥30 条实跑验证符合设计，发现不符→判定测试不正确不完整→退回修测试**；孤立点模糊测试或无溯源许愿断言退回重写
  - [x] 9.4 闭卷：提交链落账＋提交后复验

- [x] Task 10: 七缺口闭合（业主裁定 2026-12-11「不合要求当然要完善」：实现补齐；禁立新需求文档、禁改既有规格文本、docs/ 禁侵入）
  - [x] 10.1 F-PORT-1（R-F04-153）weights 补等权/市值权/信号强度权三模式（equal 默认＝现行固定 0.2 逐位不变；market_value 按最新收盘价市值占比；signal_strength 按 pool.delta record.score 强度占比）；工厂 mode 参数＋正反合测试
  - [x] 10.2 F-POS-5（R-F04-200）margin_calculator 补保证金不足告警事件（available<0 → position.margin.alert 流追加保证金/强平预警事件＋state alerts）；F-POS-6（R-F04-201）account_reconciler 补对账差异即时告警事件流（position.reconcile.alert，差异即发）；正反合测试
  - [x] 10.3 F-POS-7（R-F04-202）position.adjustment 落地持仓簿：新流 position.adjustment.delay＋延迟体 position.corporate_action.delay1（破 book→corp→book 环），PositionLedgerBody 订阅并应用（拆股数量变/分红现金增/退市清零，lots 随缩）；正反合测试
  - [x] 10.4 F-PERF-5/6（R-F04-210/211）perf.alert/perf.health_report 补订阅者：新流 perf.alert.delay/perf.health_report.delay＋延迟体 perf.monitor.delay1/perf.health.delay1（破监控↔绩效卡环），metrics.performance 订阅两延迟流（设计：旁路告警→绩效卡 RiskMetrics 告警徽章；健康度评分随卡记录）；正反合测试
  - [x] 10.5 图级 E1×3：data.market_source params channels ["bar"]→["bar","tick","orderbook"]（market.tick/order.book 得生产者；ctl＝装配控制通道注记结案不动）；E3×7 加消费者：market.bar.dedup→time_aligner、market.bar.filled→bar_validator、data.field.normalized→router、market.bar.adjusted→factor.momentum（主径串联，直通语义下事件逐位不变）、signal.event_driven/signal.mean_reversion→signal.conflict_resolver（多信号源加权投票）、feature.prediction→signal.ranking（横截面评分排序）
  - [x] 10.6 A2 断言修订纪律（零删除断言、精确等值保留、锚点变更逐条留痕）；七处 ==94 场景计数保持（test_dual_ma L277/296/371、test_signal_threshold L143/148）
  - [x] 10.7 全套件串行复跑（engine/unibody/streams）＋designer/lint 探针留痕；11 卡 5 缺卡面补齐（005/028/031/087/110→115/115）；档案行经 task8/gen-archive.py 再生更新；独立审计（A4 式）＋提交链落账（不推送）

- [x] Task 11: 100% 收口清零（业主裁定 2026-12-12「你妹的有问题还说完成，自己决定必须100%完成」——全部裁定权授 lead：待裁/呈裁/留裁条目零残留，档案全面清「待裁」标记）
  - [x] 11.1 R1 pool.resident 自环三选一定案＝选 (a) 显式延迟体：sdk/pool.py PoolBody 增 chain_stream 构造参数（默认 "pool.delta"，chain_from_delta 订阅追加与 _run 分派两处改用它，既有池/夹具零行为变化）＋config/graph.py _factory_pool 透传 chain_stream（params 校验）＋config/business_graph.py 新体 pool.resident.delay1（type delay，frames=1，subscribe [pool.delta]，produce [pool.delta.delay]）＋pool.resident params chain_stream="pool.delta.delay"（自环消除：designer 校验 1 error→0，info 3 环不变）；重锚：test_pool.py（resident 订阅/订阅表/链时序 run(29) 版本计数 +1 帧/R-F02-123/132 链吸收变体）、tests/streams/_expected_streams.py（pool.delta sink [pool.resident→pool.resident.delay1]＋新增 pool.delta.delay 行 crafted）、test_anomaly_adjudication.py 形态守卫（98→99 体、107→108 运行时、106→107 期望/声明流、48→49 未标记行）、test_weights.py 注册序复核；==94 七锚（test_dual_ma L277/296/371、test_signal_threshold L143/148）必须 HOLD（pool.command 生成路径不经延迟边）——✅已执行（R1；task11/pool-and-259.md；==94 门 HOLD；8 涟漪重锚台账 task11/full-suite-reanchors.md）
  - [x] 11.2 R4 简洁 L2×4→L3 四修复：E-1 StressTesterBody equity 无防护 float→防护跳过（与 DrawdownControllerBody 同流对称，非数值 equity 跳帧不崩，＋正反合测试）；E-5 RiskBudgetAllocatorBody 移除 events≡allocations 双计数冗余（保 allocations 单计数，等值断言重锚）；E-6 _factory_compliance_check 接线 audit_limit（params 透传＋int 校验＋非正拒绝，＋DSL 工厂正反合测试）；corporate_action_processor ratio 解析修正（`or 1.0` 假值回退移除→显式解析，ratio<=0 跳过分支由死转活——0 从「1:1 空转调整」变「跳过」，负 ratio 行为不变，探针断言重锚/补用例；缓存不刷新怪癖维持设计如此固化不改）——✅已执行（R4；task11/pool-and-259.md §6；简洁 115/0）
  - [x] 11.3 R2 R-F02-259 定案＝F-BT-12 现状成立（堆不入快照＝设计实现正确；引擎零改动）：落地 M2-A3（test_timer_heap.py，skip 解除）与 M4-A3（test_snapshot.py，skip 解除）——两回放实现确定性等价（实现甲＝TimerEvent 重放；实现乙＝相位对齐重建注册堆：register(now=next_ts-interval) 复相位，已发射一次性不再重建、未发射按原相位）；期望 t0 直放 vs 中途快照恢复续放两路事件流逐条一致（观测点全量事件流 diff）→ engine 62 passed/0 skipped——✅已执行（R2；engine 62 passed/0 skipped）
  - [x] 11.4 R3 C-41 定案＝以 R-F01-261+R4 为准（现实现；测试已锚定全绿），R-F02-271「状态仍按已产出提交」文本作废更正（零代码改动；master-requirements.md 处置行裁定落地）；R5 B06 §2 定案＝①③④⑤维持（各工厂口径独立设计、测试固化、文档化）＋②加固（weights 工厂 NaN 显式拒绝，b06 NaN 断言重锚为拒绝）；R6 B08 §2 六项/B09 §五九项/E-2/E-3/E-4 直构观察＝设计如实确认结案（零代码）；R8 四数据面流（dedup/filled/normalized/adjusted）＝data.snapshotter 观测兜底即终局定案（零代码）——✅已执行（R3/R5/R6/R8 裁定文本入档；master-requirements.md C-41 行）
  - [x] 11.5 R7 A7 口径定案＝p95 阈值采纳建议值（tree ≤350/probe ≤400/dsl ≤200 ms，fn_ms ≤25 ms 参考；空闲机窗为准）＋advisory 悬空流满拒计数豁免背压判据（主链恒零不变）＋停留判据操作化＝无滞留（无单调增长、含零样本、池生命周期正常流转；冷启瞬态与持续吞吐态均 PASS）＋窗径＝默认运行 300s 全程覆盖；Task 11 终窗探针（新图 99 体）背压/停留/p95 留痕——✅已执行（R7/R8；档案 §3.7/§3.8；终窗 310.6s 探针 task11/a7-final-t11.json）
  - [x] 11.6 R9 P10 两修复：#1 顶栏遮挡＝style.css 增 `body.ds-on #topbar .controls{display:none}`（设计模式隐藏运行控件组，10 按钮工具条可点）；#2 插入编辑竞态＝ops.js dsCommitModel 序列化后同步回写 #design-json 文本（POST 前置，竞态窗口 1.8s→~0，dsSyncFromText 早退守卫生效）；playwright 探针回归留痕（插入→窗口内改参→持久；ds-on 工具条点击）——✅已执行（R7；task11/p10-ui.md；探针 ok_all=true、frames=3 3/3）
  - [x] 11.7 R11 streams 空参数集 skip 重构＝REPORT_E3_STREAMS 空集断言转常驻函数内断言（L312 parametrize 移除，canary 保留）→ streams 0 skipped——✅已执行（R11；streams 224 passed/0 skipped）
  - [x] 11.8 档案全面清「待裁」：task8/gen-archive.py 行注记/叙述块/校验期望更新（SIMP_L2==set()、波次和、基线 62/1312+/223 全绿零 skip、档 A 115/B 0、简 L3 115/0）＋R1-R11 裁定文本入档＋档案再生＋证据处置行更新（master-requirements C-41 行）；全套件串行复跑（engine/unibody/streams 三目录分立）＋designer/lint 探针（99 体/107 声明流/108 编译流、lint 0 errors）＋独立审计（A4 协议）＋单提交落账（git add -u 仅跟踪文件，不推送；docs/ 业主文档与 plan/ 不触碰）——✅已执行（R1-R12 全裁定；1599 全绿 0 skipped；独立审计 PASS task11/audit-t11-verdict.md）

# Task Dependencies
- Task 3/4/5 依赖 Task 1（基线＋设计要求清单与测试计划）；Task 2 独立可并行
- Task 6 依赖 Task 1；可与 Task 3-5 并行
- Task 7 依赖 Task 4/5/6 的 fail/缺项/空壳清单
- Task 8 依赖 Task 2（量规过审）＋Task 3-7 证据
- Task 9 依赖全部
- Task 10 依赖 Task 9（闭卷后按业主裁定执行；行升级证据出自 Task 10 新测试）
