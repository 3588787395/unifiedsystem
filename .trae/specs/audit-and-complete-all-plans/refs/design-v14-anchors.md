# 设计规范 v1.4 审计锚点（权威版）

来源：`docs/deepseek_text_20261109_27e47a.txt`（1630 行，v1.4 权威；v1.3 已取代）。主代理已全文通读；本文件列审计锚点与当前实现基线差距，供审计矩阵与修复任务引用。

## §11 高速计算（11.1-11.17）
形态分层、零分配、向量化/JIT/原生内核路径、增量算法等。审计锚点：§19.42/19.43 的基线记录要求。

## §12 六杠杆 + 12.9 禁止 + 12.10 判定 7 条

## §13 四形态函数与函数族
- §13.1-13.3 形态 A（纯函数无状态）/B（流式增量显式状态）/C（横截面批量）/D（矩阵/优化）定义
- **§13.4 函数族清单（逐函数矩阵基准）**：
  - A：clip、winsorize、tanh、sigmoid、log1p、sign、quantile、mean、variance、std、zscore、rank、scale、demean、ma、ema、dema、tema、rsi、macd、atr、cov、corr、beta、sharpe、sortino、max_drawdown、var_hist、cvar_hist、simple_return、log_return、returns、log_returns、roc_series、**GARCH(1,1) 单步**
  - B：rolling_sum/rolling_mean（环形缓冲）、rolling_var/rolling_std（Welford）、**rolling_cov、rolling_corr**、ema/dema/tema、rsi、atr、**ADX**、rolling_max/rolling_min（单调双端队列）、rolling_zscore、**EWMA_cov、EWMA_corr**、vwap（双累加器）、P² 流式分位数
  - C：cross_rank、cross_zscore、industry_neutralize、size_neutralize、**cross_corr**
  - D：**QP 有效前沿、最小方差、最大夏普**、风险平价、**Ledoit-Wolf/OAS 收缩**、**PCA 增量 SVD**、单纯形投影、箱约束投影
- §13.5 状态归属（形态 B 状态归统一体 state；形态 A/D 无状态）
- §13.6 四层加速
- §13.7 双路径共享契约（批路径与流路径共享同一函数族）

## §14.5 连线判定 10 条

## §15 端口契约
- InPort/OutPort 元组；port_role 六种；15.3 十项连线判定；15.4 端口迁移+PortMap；15.5 E-PORT-01..17（流不一致/kind-schema 不兼容/载荷语义不匹配/版本区间无适配体/分区键未对齐/顺序不满足/不可丢配可丢弃/PoolWrite 非单一入口/折叠参数不匹配/消除后不等价/提升降合缺映射/未注册端口族/方向错用/双向未拆/TimerIn 非唯一定时器/Observation 改背压/跨进程缺进程边界）；15.6 可视化标记；15.7 验收 8+禁止 7

## §16 端口族注册表
- **157 族 9 组**（制表复核计数）：A 基础事件流 17｜B 定时控制 15｜C 池实体 21｜D 快照迁移 12｜E 路由容器 16｜F 缓冲控制流 18｜G 观测审计 20｜H 业务域 27｜I 部署测试 11
- §16.11 最小强制集=14 族（M0-M2）；**其余按功能域逐步注册；未注册族禁入图 DSL**
- §16.12 注册表字段：name/direction/sem/schema_domain/allowed_roles/forbidden_roles/default_match/linter_rule/visual_mark

## §17 禁止项（17.25-50 重点）
17.28 禁函数注册表+动态分派；17.38 未注册端口族禁入 DSL；17.44 生产热点必须向量化/JIT/原生内核；17.45 热点路径禁临时集合分配；17.49 增量算法交叉验证；17.50 引擎不按函数名分支。

## §18 条款映射表

## §19 验收（19.1-48 重点）
19.39 A/B/C/D 覆盖归类；19.40 形态 B 交叉验证+数值稳定性；19.42 生产热点选型+基准记录；19.43 零分配基线+预热首调用延迟基线；19.44 双路径共享契约；19.45 优化器周期调用+超时降级；19.46 无新扩展点/第二调度器；19.48 评审逐条。

## 当前实现基线与初步差距（主代理盘点，待审计矩阵确认）

- **formulas/family_a.py**：形态 A 函数齐全，**未见 GARCH(1,1) 单步**（待按 §13.4 原文复核）
- **formulas/family_b.py**：ring/rolling_sum/mean/var/std/zscore/max/min/roc、ema/dema/tema、rsi、atr、vwap、p2_quantile 已有；**未见 rolling_cov、rolling_corr、EWMA_cov、EWMA_corr、ADX**
- **formulas/family_c.py**：cross_rank/cross_zscore/industry_neutralize/size_neutralize 已有；**未见 cross_corr**
- **formulas/family_d.py**：cov_shrinkage、risk_parity、simplex_project、box_project、min_variance、_solve_linear 已有；**未见 QP 有效前沿、最大夏普、PCA 增量 SVD**；cov_shrinkage 是否为 Ledoit-Wolf/OAS 待审
- **config/ports.py**：端口注册表 **14 族**（§16.11 最小集）——距 §16 全表 157 族差距 ~143
- **config/patterns.py**：A-I 九类容器模式 + 域模式（clock/signal/position + _simple_domain）；54 容器候选集覆盖度待审
- **bodies/**：26 统一体（业务链 20 个，见 bodies/business.py L199-1939 类清单）；100 算子清单覆盖度待审（初步：约 18-20/100）
- **config/linter.py**：结构 linter L1-L10（RULES、lint_graph）；typesystem.py：类型系统校验
- **测试**：tests/ 12 文件（test_m0..m6、test_real_data、test_formulas、test_ports、test_bench）；基线 344 passed + 32 subtests
- **tools/bench.py**（256 行）：吞吐基准；**未见 §19.42 选型基准记录与 §19.43 零分配/首调用延迟基线**（待审）
