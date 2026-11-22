# 验收检查清单

> 每项均为可执行检查。通过后勾选。

## A. 规范与跟踪

- [x] A1 `spec.md` 含术语表、系统契约、引擎契约、事件/流 schema、定时器契约、生命周期状态机、I1–I14、可视化规范、开放问题清单
- [x] A2 `tasks.md` 含 M0–M6 任务、依赖、里程碑上报节点（MS-1..MS-13）
- [x] A3 实现过程中 tasks.md 状态持续更新

## B. 引擎契约（I1–I14）

- [x] B1 全仓只有一个 Engine 类实例化入口（I1）
- [x] B2 所有 body fn 签名为 `(state, [events]) -> (state, [events])`，运行时校验（I2）
- [x] B3 Engine 实例无业务 state 字段；无事件历史缓存；无共享上下文（I3）
- [x] B4 `engine/` 源码中无 `role` 读取、无具体 kind 判断、无 state 内容解析（I4；证据：`tests/test_m0.py::test_core_has_no_role`、`::test_no_business_kinds_in_engine`、`::test_engine_does_not_parse_state`）
- [x] B5 快照按 body_id 独立存取，含递归子体，互不覆盖（I5）
- [x] B6 只有一个定时器堆实例（I6）
- [x] B7 定时器日志中"续订"先于"发布"（I7）
- [x] B8 定时器触发路径不包含 body fn 调用（I8）
- [x] B9 图编译期校验 b₁→b₂ 仅当共享流（I9）
- [x] B10 折叠态同父子体直接访问可运行（I10）
- [x] B11 同一输入下折叠/展开两配置产出事件序列一致（I11）
- [x] B12 纯组织容器消除前后事件序列一致（I12）
- [x] B13 重放与直跑最终状态逐字节一致（I13）
- [x] B14 任意队列长度 ≤ 容量；背压计数可见（I14）
- [x] B15 引擎代码行数基线固定，新增 body/stream/kind 后不变

## C. 定时器

- [x] C1 注册携带 `interval + end_time`
- [x] C2 触发时 `next = now + interval`，`next <= end_time` 则先续订
- [x] C3 `ctrl.timer.cancel/update` 生效
- [x] C4 统一体不返回 next_trigger
- [x] C5 定时器堆不快照；重放 TimerEvent 与重建堆结果一致

## D. 统一体树 / 容器

- [x] D1 子体不独立订阅时父 fn 路由可运行
- [x] D2 删除父统一体后子体订阅不残留
- [x] D3 状态更新仅经 `put/apply_delta/remove/upsert`
- [x] D4 流载荷语义在契约中声明并被执行
- [x] D5 物化统一体为普通叶子统一体（delta→snapshot）
- [x] D6 纯组织容器无本层 state 写入/IO 产出，可被消除
- [x] D7 有功能容器有本层 state 或 fn 逻辑，不被误消除
- [x] D8 提升/降合留下语义差异 JSON 记录

## E. 池角色

- [x] E1 生命周期状态机定义在池 state schema 内
- [x] E2 读 PoolEvent 多对多、写 PoolCommand 单一入口
- [x] E3 业务统一体静默时池阶段仍随定时器推进
- [x] E4 池容量/通过率形成负反馈；拒收产出显式事件
- [x] E5 F 类容器（Pool/PositionBook/OrderBook）可实例化

## F. 设计时工具

- [x] F1 schema 不匹配配置期报错
- [x] F2 纯组织容器含本层 state 被 linter 拦下
- [x] F3 定时注册违规被 linter 拦下
- [x] F4 模式库模板可生成可运行配置
- [x] F5 提升阈值提示（子体数/fn 行数/订阅数）
- [x] F6 消除记录含订阅表重写详情

## G. 业务与回测

- [x] G1 行情源产出确定性 Bar，同种子同序列
- [x] G2 因子→信号→组合→风控→订单→撮合→持仓链路完整运行
- [x] G3 池链路候选→停留→到期淘汰可观察
- [x] G4 回测输出净值/回撤/换手，且可复现
- [x] G5 快照+重放恢复后状态一致
- [x] G6 回测/实盘时间源切换不影响引擎循环逻辑

## H. 可视化（强制双轨）

- [x] H1 一个视图同时显示统一体、池角色、标的、流关系
- [x] H2 11 列 + 卡片 + 域色 + schema 粒子 + 线型语义
- [x] H3 卡片尺寸/辉光随服务标的数变化（注意力）
- [x] H4 池卡片阶段分布与标的点、填充度、告警
- [x] H5 定时器环倒计时归零重置并闪白
- [x] H6 折叠/展开为同一卡片语法，子体内聚以嵌套表达
- [x] H7 纯组织容器显示"无本层 state/已消除"，有功能显示 local state 名
- [x] H8 E：EventTracer 状态流转（排队/投递/已处理/丢弃）可展开
- [x] H9 N：EngineLoop 每帧记录，暂停/单步有效
- [x] H10 O：BodyInspector 显示最近 10 次调用（输入/state diff/输出/耗时）
- [x] H11 T：TimerHeap 注册项/最早高亮/续订日志
- [x] H12 点击卡片/事件/定时项可互相定位
- [x] H13 空格暂停所有动画且交互可用；调速不影响布局
- [x] H14 关闭调试视图/调速不影响回测状态与事件序列
- [x] H15 可视化无独立数据通道，全部来自引擎 trace 与快照

## I. 文档与运行

- [x] I1 `python run.py` 可在本机启动并打开工作台
- [x] I2 测试命令可执行且全部通过
- [x] I3 已知开放问题在 spec 中有结论或降级方案

## J. 真实行情与真实回测（M6）

- [x] J1 行情源为通达信本地日线（`source=tdx`），非合成：`tests/test_real_data.py::TestTdxLoader::test_meta_and_ranges`
- [x] J2 遥测标注来源/区间/条数/缺失：`source/label/start/end/requested_start/requested_end/days/bars/total_bars/missing`
- [x] J3 6 标的 198 交易日回放完整：`bars=1188=days×6`，`missing=[]`（`tests/test_real_data.py::TestRealBacktest::test_end_to_end_metrics`）
- [x] J4 区间末日计入回测：`data_source.end=2026-10-30`，`iterations=days×20+20=3980`
- [x] J5 成交来自撮合账本：`fills=33`，`positions.count=3`
- [x] J6 指标可核对：净值 970436.768041、收益率 -2.9563%、最大回撤 -8.1697%、换手 6538781.192985
- [x] J7 净值曲线含日期轴：178 点，2026-02-03..2026-10-30，`len(curve)=days-21`
- [x] J8 结果确定性：digest `ce70790ec4ba0b68eee0996d4505485058607018556dc6d5d310952f0b8d363f`（PYTHONHASHSEED 0/1 两次一致）
- [x] J9 CSV 导入分支可用并标注来源：`tests/test_real_data.py::TestRealBacktest::test_csv_pipeline`（`source=csv`、`label=CSV 行情文件`）
- [x] J10 参数可配置：`--fast/--slow/--symbols/--start/--end/--notional/--cash`，`strategy` 字段回显
- [x] J11 结果在工作台可见：`#run-summary` 显示来源/净值/收益/回撤/成交/点数，`#equity-canvas` 画出净值曲线

## K. 动画主体可视化（M6）

- [x] K1 引擎节拍动画持续运动（帧条带/扫描线/快照环/传送带粒子），取事件数/投递目标/耗时/快照字节/背压可读（`ui/ops.js::drawEngine`）
- [x] K2 事件链路动画：流车道粒子按流类型区分，点击事件追踪完整路径（`ui/ops.js::drawFlow`）
- [x] K3 定时器堆动画：二叉最小堆树/到期顺序条/倒计时弧/续订闪光（`ui/ops.js::drawTimers`）
- [x] K4 全局统计动画：吞吐/积压背压/延迟 p50·p95/池五阶段/注意力（`ui/ops.js::drawGlobal`）
- [x] K5 每卡三分布动画：收发（时间与来源去向）、频率（滚动直方图）、耗时（热力直方图+p50/p95 分位线）（`ui/app.js .card-viz`、`ui/ops.js::drawCardViz/drawLatencyDistribution`）
- [x] K6 折叠态保留微型动效与关键数值，不止一行标题（`ui/index.html .mini-spark`、`ui/ops.js::drawMiniSparks`）
- [x] K7 动画数据只来自 `/api/telemetry` 与 `/api/graph`，`engine/` 无改动
- [x] K8 暂停/动效开关/页面隐藏时动画冻结，统计口径不变
- [x] K9 按钮化控制：启动/暂停/单步/调速、切换图、导入行情、运行回测、运行测试、设计视图、演示模式，全部点击可用（`ui/ops.js::bindButtons`）
- [x] K10 回测结果就地展示：`#jobs` 显示"回测完成"与收益，`#run-summary` 与净值曲线同步更新
- [x] K11 测试面板可在界面内运行并展示结果（`#btn-tests` → `POST /api/tests` → `#jobs`）
- [x] K12 设计视图可点击增删统一体/连线（结构树 + 添加表单 + 逐行删除），同时保留 DSL 直改（`GET/POST /api/design`）
- [x] K13 演示模式隐藏文字只留动画（`body.present`，按钮或 P 键）
- [x] K14 全量测试通过：`python -m unittest discover -s tests -p "test_*.py"` → 187 项 OK（252.6s）
- [x] K15 折叠态动画继续更新：`<details>` 折叠后微型图签名持续变化，数值可读；「收起动画」压缩为迷你条而非隐藏

## L. 单界面多模式（强制架构约束）

- [x] L1 同一页面存在 `#mode-bar` 六模式按钮，状态仅存于 `OPS.mode`（`ui/index.html`、`ui/ops.js::MODES/paintMode`）
- [x] L2 设计模式暂停并打开设计抽屉；调试模式暂停并展开侧栏面板；展示模式隐藏文字保留画布（`OPS.setMode`）
- [x] L3 回放模式显示 `#replay-bar`，时间轴 `#replay-range` 可拖动并按帧切片（`OPS.captureReplay/applyReplayIndex`）
- [x] L4 拖动回放后 `#stat-iteration`、事件数、卡片三分布与顶部动画随帧变化，非停留在最新帧
- [x] L5 回放默认“按日全览”覆盖 198 日（2026-01-05 .. 2026-10-30），拖动到中途显示“日 99/198 · 2026-06-04 · iter 1981–2000”；点 `#btn-replay-grain` 切到当日 20 帧（`日内帧 20/20`）
- [x] L6 回放 digest 可见并只读（`run.py::telemetry` `digest`；`#replay-digest`，含“覆盖 198 日”）
- [x] L7 仿真模式切到 `real/csv` 历史行情同引擎路径；`#opt-mult` ×1/×2/×4/×8 实测 interval 150→38ms（`ensureSimulateSource`）
- [x] L8 全站仅一处持续 RAF：`ui/ops.js::frame`；`app.js` 粒子/连线改为 `drawParticles/drainGraphDirty` 被该循环调用
- [x] L9 回放/仿真复用 `applyTelemetry` 与 `OPS_VIEWS/CARD_VIZ`，未新增前端文件；`/api/replay` 为同源只读投影
- [x] L10 前端固定 4 文件、总行数 7300 ≤ 7300（`tests/test_m5_visual.py` 基线断言）
- [x] L11 `engine/` 无改动，动画仅消费只读遥测与快照
- [x] L12 单一化后全量测试通过（见 tasks.md Task 16 证据）
- [x] L13 回测口径显式标注：实时显示“未完成/(至今)/进度”，完整显示“已完成/交易日/帧每日/digest”；实时成交取 `fill.report` 计数
- [x] L14 实时策略参数来自只读 `strategy`（dual_ma 5/20、6 标的、名义 100 万），未硬编码
- [x] L15 回放全程实测：198 日 / 3,960 帧时间轴载荷 ≈78KB、单日细帧 ≈23KB（对比线性扩容 3.8MB），结论见 spec「回放窗口与扩容代价」
- [x] L16 成交语义防回归：`PerformanceBody.stats()` 无 `fills`、有 `valuation_updates`；`MatcherBody.fills` 与 `fill.report` 计数一致；`ui/ops.js` 无 `m.fills`（`tests/test_m5_visual.py::test_fill_semantics_guard`）
- [x] L17 行情源越界防回归：非循环源到末端后 `index == days` 且 `exhausted=True`，不再随 `market.session` 增长（实测 2026-10-20..2026-10-30 九日：index 9 / days 9；`tests/test_m5.py::CsvReplayTests.test_exhausted_index_stays_within_days`）
