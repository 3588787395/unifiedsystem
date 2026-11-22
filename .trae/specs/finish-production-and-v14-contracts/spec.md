# 完成系统剩余计划：v1.4 契约落地与 M6 生产化 规范

> 前序规范：`.trae/specs/build-unified-body-trading-system/`（已完成，覆盖 M0–M5、真实行情回测、动画可视化、单界面多模式；187 项测试）。
> 本规范完成计划文档中剩余的全部内容，不回滚前序成果。

## Why

前序规范交付后，系统计划仍有四块未完成：
1. **基线破损**：中文 Windows（cp936 locale）上 5 项 CLI 子进程测试因 GBK/UTF-8 编码失败（182 通过 / 5 失败）。
2. **设计规范 v1.4 §13 未落地**：函数公式清单（形态 A/B/C/D）与四层加速体系、增量 vs 批量交叉验证（验收 19.39–19.48）。
3. **设计规范 v1.3 §15–16 未落地**：端口与流匹配契约、端口族注册表、E-PORT-01..17（验收 19.29–19.38）。
4. **执行计划 M6 生产化未实现**：S22 持久化与监控、S23 多进程与流替换与失败隔离、S24 审计与 I 类容器（交付 D6-1..D6-7，验收 A6-1..A6-7）。

## What Changes

- 修复 5 项子进程编码失败测试（测试侧注入 `PYTHONUTF8=1` 环境 + 容错解码），基线在中文 Windows 全绿。
- 新增 `formulas/` 代码包：形态 A（无状态纯函数）/ B（增量滚动，Welford/单调队列/P²/VWAP）/ C（横截面）/ D（优化矩阵）四族函数 + 交叉验证测试；业务统一体接线。
- 新增 `config/ports.py`：InPort/OutPort 编译期视图、端口族注册表（最小必备集 14 族）、linter E-PORT-01..17、提升/降合 PortMap。
- M6 生产化（实施步骤 S22–S24）：StateStore 持久化、监控、流实现可替换、多进程分区、失败隔离、风控审计链、I 类部署容器。
- 工作台可视化增补：端口标记与连线接端口、状态栏运行指标、监控曲线、快照落盘记录、跨进程连线断开"══╳══"、审计链展开与告警徽章。
- **BREAKING**（基线数值）：形态 B 增量算法接入热点统一体后，浮点结果可能与批量子节不同；相关 digest 基线（once1/once2、真实回测）允许**显式、记录式**更新，禁止无声漂移。

## Impact

- Affected specs: `build-unified-body-trading-system`（前序，保持不动）；`docs/deepseek_text_20261107_f3b594.txt`（执行计划 §6.7 M6）、`docs/deepseek_text_20261107_12da4c.txt`（实施计划 S22–S24）、`docs/deepseek_text_20261109_27e47a.txt`（设计规范 v1.4 §13/§15/§16/§17/§19）。
- Affected code:
  - `tests/test_m4.py`、`tests/test_m5.py`（子进程编码修复）；新增 `tests/test_formulas.py`、`tests/test_ports.py`、`tests/test_m6.py`。
  - 新增 `formulas/` 代码包；`bodies/business.py` 接线公式库与审计链。
  - `config/ports.py`（新增）、`config/linter.py`（端口规则接入）。
  - 新增 `runtime/`（多进程分区编排，引擎语义多实例）。
  - `ui/index.html`、`ui/app.js`、`ui/ops.js`、`ui/style.css`（可视化增补，仍为 4 文件）；`run.py`（只读 API 扩展）。
- **红线（不改动）**：`engine/` 全部文件——引擎行数基线 1148（`tests/test_m3.py:50`、`tests/test_m4.py:31`、`tests/test_m5.py:648` 三处断言）不得变化；`engine/core.py` 行数基线不变。端口、公式、生产化全部落在 bodies/SDK/config/tools/runtime/ui 层。
- 前端行数基线 ≤7300（`tests/test_m5_visual.py:208-214`）：可视化增补允许上调该常量，但须为最小增量并在 tasks.md 记录理由。

## 术语与依据

- 统一体六槽（L/E/C/B/S/V）、五段 fn（收/路/调/算/发）、唯一引擎、唯一定时器、字节级快照——同前序规范，不变。
- 形态 A/B/C/D：设计规范 v1.4 §13.3——A 无状态纯函数；B `(window_state, x, params) -> (window_state', y)` 增量滚动，状态归 L 槽；C `(view, params) -> values` 横截面，视图归 V 槽；D 优化/矩阵，按周期定时调用，不在每事件热点路径。
- 端口：统一体对外契约的**编译期视图**，不是 state 槽、不参与快照、不是运行时对象；端口匹配只在图编译期与图版本切换点检查，运行时不动态匹配（§15.1.4、§15.5）。
- 端口族：注册表字段 `name/direction/sem/schema_domain/allowed_roles/forbidden_roles/default_match/linter_rule/visual_mark`（§16.12）。
- 多进程 = 物理分区：同一引擎语义的多实例部署——每分区独立订阅表、独立定时器堆、独立快照，分区之间只经流实现通信，无共享调度器；"多进程"不是"多引擎 + 调度器"（§12.6、§14.2.6、§17.21）。
- 生产化可视化的强制要求来自实施计划 S22–S24 与"可视化强制检查清单"（每步业务可视化 + 调试可视化 E/N/O/T，功能不可见即视为未完成）。

## ADDED Requirements

### Requirement: 中文 Windows 测试基线全绿

系统 SHALL 在 cp936 locale 的 Windows 上全量测试通过，子进程输出解码不依赖控制台代码页。

#### Scenario: 全量测试
- **WHEN** 在中文 Windows 本机运行 `python -m pytest tests/ -q`
- **THEN** 全部通过（含新增测试），无 `UnicodeDecodeError`，无因编码导致的 `TypeError: unsupported operand type(s) for +: 'NoneType' and 'str'`。

#### 修复方式（测试侧，非 CLI 侧）
- 5 个失败用例：`tests/test_m4.py::ToolTests::test_lint_tool_exit_zero_and_report`、`tests/test_m4.py::SystemViewTests::test_once_digest_matches_baseline`、`tests/test_m5.py::CsvReplayTests::test_csv_cli`、`tests/test_m5.py::CliAndBudgetTests::test_demo_once_cli_still_works`、`tests/test_m5.py::CliAndBudgetTests::test_restore_check_cli_returns_zero`。
- 根因：子进程在 cp936 locale 向管道写 GBK 字节，父进程按 `encoding="utf-8"` 严格解码，读线程崩溃致 `stdout is None`。
- 修复：为子进程注入 `env={**os.environ, "PYTHONUTF8": "1"}`（必要时加 `PYTHONIOENCODING="utf-8"`），并加 `errors="replace"` 兜底；不改变 CLI 入口的控制台行为（用户直连控制台仍按 locale 输出）。

### Requirement: 函数公式库（设计规范 v1.4 §13）

系统 SHALL 提供按形态 A/B/C/D 组织的公式代码包（`formulas/`），函数只做纯计算，跨事件状态显式传入传出并存于统一体 L/V/S 槽。

#### Scenario: 形态 B 增量与交叉验证
- **WHEN** 对 `rolling_mean/rolling_var(Welford)/rolling_max(单调队列)/EMA/rolling_zscore/VWAP/P² 分位数` 等函数运行"增量 vs 批量"对比测试
- **THEN** 数值在容差内一致（相对误差 ≤1e-9 量级，按函数声明容差），且单步更新为 O(1)/O(log n) 数据结构（环形缓冲、Welford 状态、单调双端队列、双累加器）。

#### Scenario: 状态归属与快照
- **WHEN** 统一体调用形态 B 函数
- **THEN** 窗口/累加器状态是函数的显式参数，由统一体保存于 L 槽并随字节级快照；函数模块无模块级可变状态（无缓存、无单例、无"函数注册表 + 动态分派"运行时机制）。

#### Scenario: 业务接线
- **WHEN** `MomentumFactorBody`、`VolatilityFactorBody`、`DualMaSignalBody`、`WeightsBody` 等热点统一体改用公式库
- **THEN** 引擎零改动；若浮点结果与原实现有差异，once 基线 digest 与真实回测 digest 允许显式更新，且新旧值、原因、交叉验证结论记录于 tasks.md；禁止其他测试无声失效。

#### Scenario: 形态 D 周期调用
- **WHEN** 优化/矩阵函数（QP、风险平价、协方差收缩、单纯形投影）被调用
- **THEN** 由定时事件按周期触发，不在每事件热点路径；超时有降级路径（沿用上一次结果或产出 Control 事件）。

### Requirement: 端口与流匹配契约（设计规范 v1.3 §15，v1.4 收录）

系统 SHALL 把每个统一体的 subscribe/produce 枚举为输入/输出端口，在图编译期完成匹配检查，linter 以 E-PORT-01..17 报错；端口不是运行时对象。

#### Scenario: 编译期匹配
- **WHEN** 图 DSL 声明的连线存在流不一致、kind 不兼容、载荷语义不匹配、schema 版本不兼容、分区键未对齐、顺序不满足、不可丢端口配了可丢弃策略、PoolWrite 非单一入口、双向端口未拆分、未注册端口族等情况
- **THEN** linter 在配置期报出对应 E-PORT-01..17 错误码与可读信息；图不渲染或顶部红条显示错误摘要（沿用 M4 模式）。

#### Scenario: 端口族注册表
- **WHEN** 查询注册表
- **THEN** 每族含 §16.12 九字段；最小必备集 14 族（Normal、Filtered、Timer、TimerTrigger、Control、Snapshot、Delta、Command、PoolRead、PoolWrite、PoolCommand、Metric、Alert、CrossProcess）已注册；未注册族出现在 DSL 中被 E-PORT-12 拦下。

#### Scenario: 端口可视化
- **WHEN** 工作台渲染统一体卡片与连线
- **THEN** 输入端口为卡片顶边小标记、输出端口为底边小标记；连线必须接到端口标记；标记颜色 = schema 颜色；TimerIn 环形标记、PoolWrite 收敛标记、PoolRead 发散标记；匹配失败边显示红色虚线 + 错误码 tooltip；不引入第二套节点类型或图形语法。

#### Scenario: 提升/降合端口迁移记录
- **WHEN** 执行提升/降合
- **THEN** 产出 PortMap（from/to/filter_merge/version_migration/snapshot_boundary/replay_compatibility），缺记录被 E-PORT-11 拦下。

### Requirement: S22 持久化与监控（D6-2/D6-5，A6-2/A6-5）

系统 SHALL 提供 StateStore 快照落盘与恢复、运行监控；监控覆盖观测需求（F-OBS）。

#### Scenario: 快照持久化与恢复（A6-2）
- **WHEN** 运行中落盘快照并从快照恢复后重放同一事件序列
- **THEN** 最终状态与不中断直跑逐字节一致；落盘记录（文件路径、大小、耗时）可在快照面板看到。

#### Scenario: 监控（A6-5）
- **WHEN** 系统运行
- **THEN** 顶部状态栏显示"队列水位、定时器堆规模、递归深度、快照树规模"；监控面板提供队列水位曲线、定时器堆规模曲线、递归深度曲线，随运行变化；数据只来自引擎既有 trace/遥测通道，`engine/` 零改动。

### Requirement: S23 流实现可替换与多进程与失败隔离（D6-1/D6-3/D6-6，A6-1/A6-3）

系统 SHALL 支持流实现替换（引擎与统一体代码零改动）、物理分区多进程（引擎语义多实例）、单策略故障隔离。

#### Scenario: 流实现可替换（A6-1）
- **WHEN** 以第二种流实现（跨进程传输流）替换内存流
- **THEN** 引擎与统一体代码零改动（`engine/`、`bodies/` 的行为代码不变，仅配置/装配差异）。

#### Scenario: 多进程物理分区（D6-3，Q8 决议）
- **WHEN** 按策略/算子组把系统部署为 2 个进程分区
- **THEN** 每个分区是同一引擎语义的物理副本：独立订阅表、独立定时器堆、独立快照；分区之间只经流实现通信，无共享调度器；任一进程内仍只有一个事件循环、一个唯一定时器堆。
- **Q8 决议（本规范采纳）**：分布式下"唯一定时器"= 每个物理分区一个独立定时器堆（同一引擎语义的多实例，§12.6）；无跨进程全局定时器；跨分区时间相关事件由流契约的顺序语义承载；禁止任何"全局定时器协调器"。

#### Scenario: 失败隔离（A6-3）
- **WHEN** 一个策略（或一个数据源）持续故障
- **THEN** 其他策略/数据源照常运行；失败隔离面板显示每个策略/数据源健康状态；故障策略卡片变红。

#### Scenario: 跨进程可视化
- **WHEN** 工作台渲染跨进程连线
- **THEN** 连线在 ProcBound 卡片处断开为"══╳══"；状态栏显示"进程数：2"；订阅表面板出现"跨进程流"标签；EventTracer 中跨进程事件标注"跨进程"。

### Requirement: S24 风控审计与 I 类部署容器（D6-4/D6-7，A6-4/A6-7）

系统 SHALL 提供事件级风控审计链与可实例化的 I 类部署容器模板。

#### Scenario: 审计链（A6-4）
- **WHEN** 风控拦截一笔订单
- **THEN** 可在 EventTracer 展开完整审计链 [订单事件]→[风控规则命中]→[拦截事件]→[告警事件]，每个节点有时间戳与 body_id，节点可点击定位到对应卡片；审计日志面板支持按订单/规则/时间筛选。

#### Scenario: 审计业务可视化
- **WHEN** 拦截发生
- **THEN** 风控卡片闪红、红粒子沿旁路飞向绩效层；绩效层显示告警计数徽章；点击徽章底部展开审计日志。

#### Scenario: I 类容器（A6-7）
- **WHEN** 从模式库实例化 I 类部署容器（进程边界容器）模板
- **THEN** 生成可运行配置，跨进程流带进程边界（联动 E-PORT-17 检查与"══╳══"可视化）。

### Requirement: 生产压测基线（A6-6）

系统 SHALL 提供可复跑的压测脚本与基线记录。

#### Scenario: 压测
- **WHEN** 运行压测脚本（业务图全链路）
- **THEN** 记录吞吐（事件/秒）、延迟 p50/p95、快照耗时，结果确定性可复跑；基线数值记录于 artifacts 与 tasks.md，并说明测试环境（CPU/Python 版本）。

## MODIFIED Requirements

### Requirement: 前端行数基线
前序约束"4 文件、总行数 ≤7300"调整为：仍固定 4 文件，总行数上限上调为实际交付的最小增量值（`tests/test_m5_visual.py` 常量同步上调），单一 RAF 循环、单一数据源（`/api/telemetry`、`/api/graph`）不变。

## REMOVED Requirements

无。

## 开放问题清单（实现期给出结论）

1. 前端行数基线上调幅度：以实际可视化增量为准，验收时记录新旧值。
2. 压测基线目标值：无外部指标可比，以"当前机器可复跑 + 记录环境"为准，不设硬阈值。
3. 形态 B 接线范围：以热点统一体（动量/波动率/双均线/权重）为限，不强求全部业务统一体替换；其余保持原实现，避免无谓的基线漂移。

## 一句话验收

引擎零改动（行数基线 1148 不变）的前提下：测试全绿、公式库四族落地且交叉验证通过、端口契约与注册表在编译期生效且可视化接端口、S22–S24 生产化按 A6-1..A6-7 验收通过、压测基线入档——至此完成全部系统计划。
