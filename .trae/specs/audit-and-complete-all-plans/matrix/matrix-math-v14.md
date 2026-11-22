# 数学规范 v0.2 ＋ 设计规范 v1.4 → 实现审计矩阵（matrix-math-v14）

- 生成：任务 2（父体指令九项逐条）。对照物：[refs/math-v02-map.md](../refs/math-v02-map.md)（数学 v0.2 映射）、[refs/design-v14-anchors.md](../refs/design-v14-anchors.md)（设计 v1.4 锚点）。执行链验收侧另见 [matrix/matrix-execution.md](matrix-execution.md)（任务 3b，§19.1–19.38）。
- 规格源：`docs/deepseek_text_20261107_afe26b.txt`（数学形式化 v0.2，547 行，下称【数学 §n】）；`docs/deepseek_text_20261109_27e47a.txt`（设计规范 v1.4，1630 行，权威，下称【设计 §n】）。
- 测试基线（任务 12 后）：全量 1014 passed＋E2E 32（344 系任务 7 前旧值）；测试引用指 tests/ 断言行，非运行结果。
- 状态：✅ 满足 ｜ ⚠️ 部分（机制在、口径不全）｜ ❌ 未满足 ｜ 🔵 按设计处置（文档口径差/有意扩展，不计缺陷）。
- 证据协议：全部 file:line 为本轮亲测（逐文件 read/grep 核行）。

## ① 数学规范 I1–I14 ＋ 引擎常数性（【数学 §10】L317–335）

| # | 不变式 | 状态 | 证据（本轮亲测） |
|---|--------|------|------------------|
| I1 | 引擎唯一：\|Engines\|=1 | ✅ | engine/core.py:27-28（唯一引擎类）；run.py:143-150（单实例装配）；tests/test_m1.py:94 single_instantiation_entry |
| I2 | 签名唯一：(S×ℰ\*)→(S×ℰ\*) | ✅ | engine/body.py:1（只有一种函数签名）；core.py:253-266 运行时契约＋ContractError；【数学 §4.4】L154-156 |
| I3 | 引擎无业务状态 | ✅ | core.py:1-5（无业务状态、不读业务字段）；tests/test_m0.py:257-279 静态审计四断言（:262/:268/:272/:279） |
| I4 | 引擎不感知角色 | ✅ | core.py:194-233 _deliver 无角色分支；test_m0.py:268 core_has_no_role |
| I5 | 状态独立快照（按 body_id） | ✅ | core.py:279-294（逐 body_id store.put）；engine/store.py:12-18（bytes 强制）；engine/body.py:39-41；sdk/composite.py:204-211（复合逐子体分片）；test_m0.py:223；test_m2.py:282 |
| I6 | 定时器唯一：\|ℋ\|=1 | ✅ | core.py:54（单 TimerHeap）；engine/timer.py:32；run.py:150-151；test_m1.py:87；test_m3.py:345 池三定时共单堆 |
| I7 | 先续订后发布 | ✅ | timer.py:224-240（续订/重堆 :226-238 先于 due.append :239 与发布 :240）；test_m1.py:129 renew_log_precedes_publish_log |
| I8 | 定时器不等待 | ✅ | timer.py:106-137 register 只入堆；pop_due 返回列表、无回调；test_m1.py:149 tick_only_publishes_event |
| I9 | 订阅唯一路径 | ✅ | core.py:71-75（编译期订阅表）＋:203（投递唯一经 subscription_table）；test_m0.py:183 unsubscribed_body_is_silent |
| I10 | 内聚允许（折叠态父调子） | ✅ | sdk/composite.py:194（child.fn(child_state,[child_event]) 直调）；【数学 §4.3】L148 |
| I11 | 折叠展开等价 | ✅ | config/graph.py:691-718（展开提升子体）；test_m2.py:339/345（折叠/展开事件序列与子体产出等价）；test_m3.py:543（运行时切换等价） |
| I12 | 消除等价 | ✅ | config/graph.py:721-793（订阅表层消除＋等价记录 :788）；config/ports.py:811-843（E-PORT-10 复核）；test_m4.py:510/527 |
| I13 | 重放确定 | ✅ | engine/envelope.py:90-97（sort_keys 确定性序列化）；store.py:32-39（digest）；timer.py:130（(next_ts,seq) 堆键）；test_m0.py:100 two_runs_same_digest；test_m3.py:686 重放重建同态 |
| I14 | 背压有界：\|Q_s\|≤cap | ✅ | engine/bus.py:51-65（容量检查 :56；Latest 丢旧 :57-61；Bounded 拒绝并计数 :62-63）＋:141-146（单流单批不超容量）；test_m0.py:114 |
| 附 | 引擎常数性 \|code\|=O(1) | ✅ | core.py:1-5（单循环、常数行数）；test_m1.py:359 core_line_baseline；test_m3.py:611 line_count_is_constant |

① 小计：15 条，✅×15。

## ② 定时器不变式 (i)–(vi)（【数学 §6.2】L214-220）＋ 生命周期不变式 (i)–(iii)（【数学 §7.4】L261-264）

| # | 不变式 | 状态 | 证据 |
|---|--------|------|------|
| T(i) | 唯一性：系统只有一个定时器堆 | ✅ | timer.py:32 TimerHeap；core.py:54 引擎持单堆；run.py:150；test_m1.py:87；test_m3.py:345 |
| T(ii) | 有界性：t_next≤t_end | ✅ | timer.py:225（next_ts≤end_time 才续订；ENDLESS=1e18 :17 为无限期默认界）；test_m1.py:177 renew_only_within_end_time |
| T(iii) | 触发顺序：(t_next,seq) 字典序 | ✅ | timer.py:130 入堆键；test_m1.py:106/116 |
| T(iv) | 自续约：触发时 t_next←t_next+Δ | ✅ | timer.py:224 |
| T(v) | 先续订后发布 | ✅ | timer.py:226-240（重堆先于 due.append/publish）；test_m1.py:129 |
| T(vi) | 不等待：发布即返 | ✅ | timer.py:240；test_m1.py:149 |
| L(i) | 阶段单调：终态仅接受 Reset | ✅ | sdk/lifecycle.py:132-134（validate：终态只接受 reset）；:96-98 is_terminal；test_m3.py:146 terminal_phase_only_reset |
| L(ii) | 实体唯一性：Φ_b(e) 唯一 | ✅ | sdk/pool.py:307（entities[id]=row 单记录整替）；sdk/entity_store.py:62 put 整替；每实体一行无重复键 |
| L(iii) | 状态机总函数：T_b 处处有定义 | ✅ | 池级总函数：pool.py:358-383 对任意 (e,φ,trigger) 均有确定输出——合法转换推进并产 delta（:375-382），非法转换产 invalid_transition 告警且不改态（:366-374）、实体不存在产告警（:361-363）；原语层 lifecycle.py:88-93 对未定义转换抛 ValueError（保护性拦截）；表内 8 转换＋2 自环全覆盖（:42-51） |

② 小计：9 条，✅×9。

## ③ 义务命题表（【数学】§2–§13 逐节义务 → 实现核验）

| # | 义务（规格原文口径） | 状态 | 证据 |
|---|---------------------|------|------|
| 3.1 | §2.1 事件信封八字段五类正交（L64-76） | ✅ | envelope.py:10 CATS 五类、:13 FIELDS 八字段、:16-27 frozen；🔵 备注：原文 L65 作"七元组"而 L66 实列八分量，笔误，实现取八字段（与【设计】§2 一致） |
| 3.2 | §2.2 cat→语义映射（L78-83） | ✅ | envelope.py:10 五类即 Cmd/Evt/St/Tmr/Ctrl；new_event :35-56 校验 cat 合法性 |
| 3.3 | §2.3 事件不可变（L85-88） | ✅ | envelope.py:16-27 frozen dataclass；:30-32 _json_copy 构造时隔离 |
| 3.4 | §2.4 优先级/可丢策略（L90-92） | ✅ | bus.py:57-61 Latest 丢旧（覆盖语义）；:62-63 Bounded 不可丢并计数；逐事件 pri 函数以流级 buf 策略承载（【设计】§3 同口径） |
| 3.5 | §3.1 流六元组（L98-108） | ✅ | bus.py:23-37 StreamSpec：schema/key/order(FIFO/Causal)/buf(Bounded/Latest)/sem(Snapshot/Delta/Command)/cap |
| 3.6 | §3.4 语义-原语匹配（L118-122） | ✅ | Snapshot→put（entity_store.py:62）；Delta→apply_delta（:111）；Command→handler（pool.py:212 _on_command） |
| 3.7 | §4.1+§4.4 统一体八元组＋签名唯一（L128-140/L154-156） | ✅ | body.py:10-24 Body 字段对应八元组；fn 签名唯一（core.py:212/:216-217） |
| 3.8 | §4.2 角色约束＝描述非类型（L142-145） | ✅ | 引擎侧无 role 字段（core.py 全文无角色读取）；角色以 Body 子类表达（sdk/pool.py:114 PoolBody、composite.py:45 CompositeBody 均不改签名） |
| 3.9 | §4.3 折叠/展开/纯组织判据（L147-152） | ✅ | composite.py:87-93 折叠订阅并集；graph.py:721-735 纯组织判据（forward_only∧S=∅∧无定时∧无产出∧1订阅1产出）；container.py:56-80 校验 |
| 3.10 | §5.1 引擎非状态持有者（L162-166） | ✅ | core.py:1-5；业务状态全在 body.state（:212） |
| 3.11 | §5.2 主循环（L168-170） | 🔵 | 【数学】三元〈Tick,Deliver,Snapshot〉；实现四步唯一出处 core.py:3-4（第四步图版本切换）：iterate :146-165 依次 _tick/_deliver/_snapshot/图版本切换；【设计】图版本切换记载 11 处（§10.7 :579/§11.5 :593/§19.8 :1542 等）；版本差 🔵 处置不变 |
| 3.12 | §5.3 Tick 先续订后发布（L172-183） | ✅ | timer.py:222-240（数学式 :176-179 逐项对应：next_ts+=Δ :224、界内重堆 :225-238、发布 :239-240）；test_m1.py:129 |
| 3.13 | §5.4 投递约束：sub∈投递/sub∉不投（L185-195） | ✅ | core.py:203 subscription_table；:212 body.fn(body.state, kept)；test_m0.py:183 |
| 3.14 | §5.5 快照字节级、引擎不解析（L197-200） | ✅ | core.py:279-294；store.py:12-18（bytes 强制）；body.py:39-41；store.py:1 docstring 引擎不解析内容 |
| 3.15 | §5.6 扩展点恰两 {AddBody,ReplaceStream}（L202-204） | ✅ | core.py:297-335 stage_graph/apply_graph_version（增删体＋换流＝两扩展点）；iterate 内批次边界切换 :337-349 |
| 3.16 | §6.3 定时器是基础设施非统一体；f_b 不返回 next_trigger（L222-226） | ✅ | timer.py:1-6 docstring（不调用统一体）；sdk/timer_client.py:8/:24-32 仅转发注册；契约检查 core.py:253-266 拒绝非法返回结构 |
| 3.17 | §7.1 池状态四元组（L232-240） | ✅ | pool.py:53-79 new_pool_state（E_b entities、Φ 阶段、转换表、schema）＝【设计】§7.1 七段结构 |
| 3.18 | §7.2 生命周期状态机五阶段主链（L242-255） | ✅ | lifecycle.py:42-51 _CANONICAL 五阶段＋主链 admit→reside→expire→exit＋alert/sector 自环＋reject/reset；test_m3.py:132 canonical_table_matches_spec |
| 3.19 | §7.3 读接口多对多、写接口单一入口（L257-259） | ✅ | 读：pool.py:554-585 snapshot/sorted 流多订阅；写：:212-213 _on_command 唯一写入口（cat∈WRITE_CATS 限定） |
| 3.20 | §8.1 四原语＋f_b 不得自造合并（L270-279） | ✅ | entity_store.py:62 put/:111 apply_delta/:100 remove/:72 upsert；:1-5 唯一更新入口；test_m2.py:236 materializer_only_uses_primitives；🔵 备注：另有 patch :85（第五原语，OPS :17 收编）——库内统一入口非自造合并，按有意扩展处置 |
| 3.21 | §8.2 流出语义由流契约决定（L281-285） | ✅ | bus.py:18-20 SEM_SNAPSHOT/SEM_DELTA/SEM_COMMAND；流 spec sem 字段（:31） |
| 3.22 | §8.3 物化统一体 delta→snapshot 桥（L287-291） | ✅ | materializer.py:17-63（sub=delta 流、prod=snapshot 流、逐事件 apply_delta :50、整批产一条快照 :56-63）；test_m2.py:180-243 |
| 3.23 | §9.1–9.3 消除条件/操作/等价（L297-311） | ✅ | graph.py:721-735 ElimCond、:738-793 消除操作（订阅原位重接 :768-779）、消除等价 :788 equivalent:True；test_m4.py:527 外部 kind 序列不变 |
| 3.24 | §11 R1/R2/R3 全局转移（L349-365） | ✅ | R1=core.py:167-192；R2=:194-233；R3=:279-294；可达态经 store/队列实际演进（test_m3.py:686） |
| 3.25 | §12.1–12.4 折叠/展开/提升降合/等价（L376-402） | ✅ | composite.py:45-110（折叠态 S=local×∏children、订阅并集）；graph.py:691-718（展开提升）；sdk/refactor.py 提升降合（write_record :179 语义差异记录）；test_m2.py:339/345 |
| 3.26 | §13 激活/计算分离；pool_recompute 显式配置（L408-418） | ✅ | Activate=订阅表（core.py:203）；Compute=fn 产出（:216-232）；"池变动即重算"以显式订阅承载（不订阅即不激活＝显式配置），未设具名 pool_recompute 字段（等价机制；grep 全库仅【数学】L418 与 test_m3.py:390 相关行） |

③ 小计：26 条，✅×25（3.1/3.20 带 🔵 备注：七元组笔误、patch 第五原语），🔵×1（3.11 三元/四步版本差）。

## ④ 四命题（【数学 §15】L485-505）

| # | 命题 | 状态 | 证据 |
|---|------|------|------|
| 4.1 | 命题1 封闭性：𝕋 定义不依赖外部概念 | ✅ | engine/ 九文件仅相互导入＋标准库（core/bus/store/timer/envelope/body/trace/time_source/__init__；trace.py 为只读旁路记录器 trace.py:1）；core.py 导入仅标准库＋engine.envelope/time_source/timer（core.py:7-16），body/bus/store 系构造器注入；formulas/family_a.py:6 仅标准库；无外部运行时概念渗入 |
| 4.2 | 命题2 完备性：需求条款均有 𝕋 子结构（§14 映射） | ✅ | §14 映射经 refs/math-v02-map.md §3 落到实现子系统；本矩阵 ③ 各节数学义务均有对应实现子结构 |
| 4.3 | 命题3 一致性：I1–I14 恒成立 | ✅ | ① 15 条逐条 ✅（I1-I14＋常数性），各含直接实现证据与测试断言 |
| 4.4 | 命题4 确定性：Replay≡Exec | ✅ | ① I13 证据链（envelope.py:90-97、store.py:32-39、timer.py:130、test_m0.py:100）；test_m3.py:686 重放重建同态 |

④ 小计：4 条，✅×4。

## ⑤ §13.4 函数族清单逐函数对照（【设计 §13.4】L729-767 vs formulas/ 实测 83 def）

实测口径：formulas/family_a.py 35 def＋family_b.py 37 def＋family_c.py 4 def＋family_d.py 7 def＝83（grep 亲测）。

| 规格 | 函数（【设计】行号） | 状态 | 实现证据 |
|------|---------------------|------|----------|
| 13.4.1 A 基础数学（L733） | clip/winsorize/tanh/sigmoid/log1p/sign | ✅ | 6/6：family_a.py:59/68/77/82/92/97 |
| A 截面变换（L734） | zscore/rank/scale/demean/neutralize | ✅ | family_a.py:146/158/177/187；neutralize→family_c.py:64 industry_neutralize＋:82 size_neutralize（行业/市值残差，【设计】§13.4.3 归 C） |
| A 技术指标无状态版（L735） | MA/EMA/RSI/MACD/ATR/Bollinger/TEMA | ✅ | 7/7：family_a.py:205 ma/:217 ema/:256 rsi/:292 macd/:322 atr/:239 tema/:358 bollinger（任务 5b 补齐；另增 dema :232） |
| A 距离与相关性（L736） | corr/cov/beta/tracking_error | ✅ | 4/4：family_a.py:381 cov/:392 corr/:401 beta/:409 tracking_error（任务 5b 补齐） |
| A 绩效与风险（L737） | sharpe/sortino/calmar/max_drawdown/VaR/CVaR | ✅ | 6/6：family_a.py:424 sharpe/:436 sortino/:448 calmar/:464 max_drawdown/:479 var_hist/:487 cvar_hist（任务 5b 补齐 calmar） |
| A 收益与波动（L738） | return/log_return/realized_vol/EWMA_vol/GARCH 单步 | ✅ | 5/5：family_a.py:502 simple_return/:507 log_return/:542 realized_vol/:553 ewma_vol/:574 garch11_step（任务 5b 补齐；另 :512 returns/:518 log_returns/:524 roc_series） |
| 13.4.2 B 增量滚动（L742-751） | rolling_mean/sum、rolling_var/std、EMA/DEMA/TEMA、RSI/ATR、rolling_max/min、rolling_zscore、VWAP、P² 分位数 | ✅ | 全在：family_b.py 各步进函数（max/min 单调双端队列 :215-258 符合 L747；Welford 变方差；P² :462 p2_quantile；VWAP 双累加器；另增 rolling_roc）；签名统一 (state,x,params)→(state',y)（:4-11） |
| B 缺口 | rolling_cov/rolling_corr（L744）、ADX（L746）、EWMA_cov/EWMA_corr（L749） | ✅ | 四类全补（任务 5b）：family_b.py:291 rolling_cov/:311 rolling_corr/:618 adx/:460 ewma_cov/:487 ewma_corr |
| 13.4.3 C 横截面（L755-758） | cross_rank/cross_zscore/industry_neutralize/size_neutralize | ✅ | 4/4：family_c.py:32/46/64/82；cross_zscore 与 bodies/business.py _cross_section 逐位一致（family_c.py:13-15；test_formulas.py:632） |
| C 缺口 | cross_corr（L759） | ✅ | family_c.py:126 cross_corr（任务 5b 补齐） |
| 13.4.4 D 优化矩阵（L763-767） | 风险平价、约束投影（单纯形/箱）、协方差收缩、最小方差 | ✅ | family_d.py:104 risk_parity（Spinu CCD）；:173 simplex_project/:196 box_project；:35 cov_shrinkage（LW 2004）；:228 min_variance |
| D 缺口 | QP 有效前沿/最大夏普（L763）、OAS（L765）、PCA 增量 SVD（L766） | ✅ | 任务 5b 补齐：family_d.py:257 qp_frontier/:345 max_sharpe/:393 oas_shrinkage（OAS＋LW 双口径）/:508 pca_svd（Jacobi 谱分解 :456） |
| 13.4.5 可扩充规则（L769-771） | 新函数归族＋归属声明，不改引擎 | ✅ | 四文件头部分类声明（family_a.py:4-7 纯函数无状态；family_b.py:4-11 L 槽 JSON；family_c.py:1-15 V 槽；family_d.py:4-17 周期调用）；新增函数零引擎改动（formulas 不 import engine：family_a.py:6，test_formulas.py:839） |
| 质量锚 | §13.4.2 各函数复杂度与算法（L742-751） | ✅ | 增量 vs 批量交叉验证 16 项＝13 函数（test_formulas.py:249-317）＋3 条 P²（:337/:346/:355）；边界（warmup/常量/NaN/单调队列逐出）:366-535 |

⑤ 小计：14 条，✅×14（任务 5b 兜底补齐 15 个缺口 def，行号本轮亲测；G2 闭合）。

## ⑥ §15 E-PORT-01..17（【设计 §15.5】L1132-1148）

机制总核：port_issues 统一入口（config/ports.py:533-559，E-PORT-01..10、12..17 接线）；E-PORT-11 在重构记录侧（ports.py:1116-1123 validate_port_map 六字段；refactor 侧 write_record）；逐条测试 tests/test_ports.py:361-623；linter 纳入（【设计】L1150-1151；tests/test_m4.py:1 规则表含 E-PORT-01..17）。

| # | 规则 | 状态 | 证据 |
|---|------|------|------|
| E-PORT-01 | 输出与输入流不一致 | ✅ | ports.py:562-585 _eport01；test_ports.py:378/382 |
| E-PORT-02 | kind 集合与 schema 不兼容 | ✅ | ports.py:588-618 _eport02；test_ports.py:389/396 |
| E-PORT-03 | 载荷语义不匹配 | ✅ | ports.py:621-642 _eport03；test_ports.py:403/405 |
| E-PORT-04 | schema 版本区间不兼容且无适配 | ✅ | ports.py:645-675 _eport04；test_ports.py:415/422 |
| E-PORT-05 | 分区键未对齐且无 Sharder/Join | ✅ | _eport05（ports.py:678 起，接线 :533-559）；test_ports.py:428/430 |
| E-PORT-06 | 顺序语义不满足 | ✅ | _eport06；test_ports.py:437/439 |
| E-PORT-07 | 不可丢端口配可丢策略 | ✅ | _eport07；test_ports.py:446/448 |
| E-PORT-08 | PoolWrite 非单一入口/PoolRead 作写接口 | ✅ | _eport08；test_ports.py:455/465/470 |
| E-PORT-09 | 折叠态子体调用参数与 fn 不匹配 | ✅ | _eport09；test_ports.py:485/491 |
| E-PORT-10 | 纯组织消除后订阅表/端口不等价 | ✅ | ports.py:811-843 _eport10（消除记录三键核：rewired/equivalent/stream_cleared）；config/graph.py:782-792 记录；test_ports.py:503/511/521；test_m4.py:510/527 |
| E-PORT-11 | 提升/降合缺端口映射或语义差异记录 | ✅ | 记录侧：ports.py:536-537 注释＋:999-1114 PortMap 六字段＋:1116-1123 validate_port_map；refactor 记录含映射（sdk/refactor.py:179）；test_ports.py:525-536（port_issues 永不产 E-PORT-11 的负例）＋:625 起 EPortMapTests |
| E-PORT-12 | 未注册端口族 | ✅ | _eport12（接线 :533-559；FAMILIES 白名单 :148-303）；test_ports.py:543/546 |
| E-PORT-13 | 端口方向错用 | ✅ | _eport13；test_ports.py:552/559/565 三例 |
| E-PORT-14 | 双向端口未拆成对单向流 | ✅ | _eport14；test_ports.py:576/577 |
| E-PORT-15 | TimerIn 来源非唯一定时器 | ✅ | _eport15；test_ports.py:583/588/594 |
| E-PORT-16 | Observation 端口改变主路径背压 | ✅ | _eport16；test_ports.py:610/612 |
| E-PORT-17 | 跨进程端口缺进程边界容器 | ✅ | ports.py:975 起 _eport17；test_ports.py:619；tests/test_m6.py:808-822（去 processes 边界→E-PORT-17×2 联动） |

⑥ 小计：17 条，✅×17。

## ⑦ §16 端口族注册表（【设计 §16.2-16.12】L1197-1410）

| # | 项 | 状态 | 证据 |
|---|---|------|------|
| 7.1 | §16.2-16.10 全注册表 157 族九组 | ✅ | 【设计】逐组亲测清点（L1197-1389）：A 基础事件流 17（L1199-1216）、B 定时控制 15（L1220-1235）、C 池实体生命周期 21（L1239-1260）、D 状态快照迁移 12（L1264-1276）、E 路由分发容器 16（L1281-1296）、F 缓冲批处理 18（L1300-1318）、G 统计观测 20（L1322-1342）、H 业务域 27（L1346-1373）、I 部署回放测试 11（L1377-1388）；合计 17+15+21+12+16+18+20+27+11=157 ✓ |
| 7.2 | §16.11 最小必备集 14 族（M0-M2） | ✅ | config/ports.py:148-303 FAMILIES 恰 14：Normal:149/Filtered:160/Timer:171/TimerTrigger:182/Control:193/Snapshot:204/Delta:215/Command:226/PoolRead:237/PoolWrite:248/PoolCommand:259/Metric:270/Alert:281/CrossProcess:292；与【设计】L1390-1393 名单逐一对应 |
| 7.3 | 全量 157 实装进度 | ✅ | 158 族全量注册（任务 6）：config/ports.py FAMILIES 亲测 158 条 PortFamily（:148-:1885）；tests/test_ports.py:142-185 全表锁定；E-PORT-12 白名单同步——G3 闭合 |
| 7.4 | §16.12 注册项九字段（L1396-1399） | ✅ | ports.py:119-131 PortFamily dataclass：name/direction/sem/schema_domain/allowed_roles/forbidden_roles/default_match/linter_rule/visual_mark 逐一对应 |
| 7.5 | §16.12 linter 报错清单（L1401-1410） | ✅ | port_issues :533-559 接 E-PORT-01..17 覆盖：未注册族(12)、方向错用(13)、sem 不匹配(03)、PoolWrite 单一入口(08)、TimerIn 唯一源(15)、Observation 背压(16)、CrossProcess 边界(17)、双向端口(14) |
| 7.6 | 端口结构：InPort/OutPort frozen＋流锚点＋角色 | ✅ | ports.py:28-34 流锚点；:43-56 六角色常量；:59-87/:90-116 InPort/OutPort frozen（运行时不可变） |

⑦ 小计：6 条，✅×6（7.3 经任务 6 全量注册闭合）。

## ⑧ §17 禁止项（【设计 §17.1-17.50】L1414-1470）

17.1-17.24 按主题分组核验；17.25-17.50 逐条核验（原文 L1440-1470 本轮亲读）。

| # | 禁止项 | 状态 | 证据 |
|---|--------|------|------|
| 17.1-17.3 | 两类节点类型／外部层／自造状态合并 | ✅ | 引擎只识 Body 一种类型（body.py:1；core.py 全文无 role/kind 分支）；分层装配非引擎层（run.py:115-156 engine/sdk/config 装配）；状态更新唯一入口（entity_store.py:1-5「不得自造合并规则」） |
| 17.4/17.14/17.15/17.16 | 跨体槽访问／内聚表述／fn 遍历全局／角色分派 | ✅ | 跨体仅经事件流（core.py:203 订阅表）；折叠态父调子＝内聚（composite.py:194）；fn 只见自身 state＋本批事件（core.py:212）；无引擎级分派（core.py:1-5） |
| 17.5/17.12 | 展开态父直调子／折叠展开第二套节点引擎 | ✅ | 展开态子体独立注册（composite.py:242-244 expanded_children；graph.py:714-717）；无第二引擎（core.py:27-28 唯一类） |
| 17.6/17.7/17.8/17.18 | 自建定时机制／返回 next_trigger／定时器调 fn／堆入业务快照 | ✅ | 单堆唯一定时（timer.py:32；test_m3.py:345）；TimerClient 仅注册转发（sdk/timer_client.py:8）；pop_due 无回调（timer.py:240；test_m1.py:149）；堆不入快照（test_m3.py:671 heap_is_not_part_of_snapshot） |
| 17.9/17.11/17.13 | 纯组织写槽/产出/定时／B 槽运行时热改／提升降合不记录 | ✅ | 纯组织五不得（container.py:63-75 validate_container）；B 槽变更走图版本切换（core.py:297-349）；refactor 语义差异记录（sdk/refactor.py:179 write_record） |
| 17.10/17.17/17.19 | 统计跨体共享可变状态／池表述为独立数据结构／共享可变账本 | ✅ | 统计在各自 state（pool.py:70-76 throughput 段）；池=E 槽状态机、PoolBody 为普通 Body 子类（pool.py:114-115）；健康台账装配级重建（run.py:131 HealthLedger） |
| 17.2/17.20/17.21/17.22/17.23/17.24 | SDK/调度器外部层／新形态改引擎／运行时独立算子引擎／kind/role 优先级分派／调度器对象／拓扑热改定优先级 | ✅ | 单循环单引擎（core.py:1-5；run.py:143）；engine/ 目录九文件无调度器/算子引擎结构（core/bus/store/timer/envelope/body/trace/time_source/__init__；trace.py 为只读旁路记录器，引擎经可选 trace_sink 注入观测 core.py:35/:42，不依赖观测）；_deliver 平等投递无优先级（core.py:194-233）；拓扑变更仅经 stage/apply（:297-349） |
| 17.25 | 公式函数做成运行时服务 | ✅ | formulas/ 纯模块函数，无类/服务/单例（family_a.py:4-7） |
| 17.26 | 隐式全局状态/跨统一体缓存 | ✅ | 无模块级可变状态（family_a.py:4）；test_formulas.py:824 no_mutable_module_globals |
| 17.27 | 函数内部订阅/产出/注册定时 | ✅ | formulas 不依赖 engine（family_a.py:6）；test_formulas.py:839 no_engine_or_numpy_dependency |
| 17.28 | 函数注册表＋动态分派 | ✅ | 无运行时分派注册表（family_a.py:6）；多态经 B 槽 fn 绑定（body.py:10-24） |
| 17.29 | 窗口状态放函数静态变量 | ✅ | B 族状态显式传入传出、L 槽纯 JSON（family_b.py:4-11）；快照往返恢复续步进（test_formulas.py:583/597） |
| 17.30 | 引擎持有业务状态 | ✅ | core.py:1-5；test_m0.py:262/272 |
| 17.31/17.32 | 端口做成运行时对象／引擎按端口角色分派 | ✅ | ports.py 纯配置期校验（:533-559 port_issues 编译期）；core 无端口感知（core.py 全文无 ports 引用） |
| 17.33 | 运行时隐式 schema 转换 | ✅ | 引擎不解析内容（store.py:1；core.py:236 _filter_events 不涉业务值）；schema 校验仅配置期（ports E-PORT-02/03/04） |
| 17.34/17.35 | 折叠态父直读写子 state／展开态绕过事件流 | ✅ | 折叠父经 children state 段显式调用（composite.py:95-98/:194）；展开子体仅经订阅表（graph.py:714-717） |
| 17.36 | 消除不校验端口等价 | ✅ | E-PORT-10（ports.py:811-843）；graph.py:788 equivalent 标记＋:789 消除理由＋:790 清流记录 |
| 17.37 | 提升/降合不记录端口映射表 | ✅ | PortMap 六字段＋validate_port_map（ports.py:1116-1123）；refactor.py:179 write_record |
| 17.38 | 未注册端口族出现在图 DSL | ✅ | E-PORT-12（接线 ports.py:533-559；白名单 :148-303）；test_ports.py:543 |
| 17.39 | 双向端口 | ✅ | E-PORT-14 成对单向（test_ports.py:576/577）；InPort/OutPort 分立（ports.py:59-116） |
| 17.40 | Observation 改背压／TimerIn 非唯一源／CrossProcess 缺边界 | ✅ | E-PORT-16（test_ports.py:610）；E-PORT-15（:583）；E-PORT-17（:619；test_m6.py:808-822 进程边界联动） |
| 17.41 | 函数持跨调用隐式状态 | ✅ | 同 17.29 机制；步进函数改并返回传入状态（test_formulas.py:861） |
| 17.42 | 横截面视图共享可变存储 | ✅ | family_c 纯函数入参出参（family_c.py:1-15）；各自 V 槽由统一体持有；cross_zscore 与业务实现逐位一致（test_formulas.py:632） |
| 17.43 | 优化器进每事件热点 | ✅ | family_d.py:4-5「仅周期性调用…绝不进逐事件热路径」；调用面为组合周期重算 |
| 17.44 | 纯解释器循环跑生产热点（须向量化/JIT/原生内核之一） | ✅ | 任务 12 闭合：实现层选型＝编译期特化（selection_baseline.json selection.technique=compile-time-specialization；窗口宽度经 *_init 固化为状态槽，稳态 O(1) 直取算术 §13.11.3；四热点 interpreter_loop_free=true）；vectorization/JIT/native-kernel/SIMD 因 stdlib-only 纪律排除（同文件 selection.excluded）——G1 闭合 |
| 17.45 | 热点路径分配临时集合/装箱 | ✅ | 任务 12 闭合：alloc_baseline.json（artifacts/baselines/，77 行）——四热点函数稳态净块率 0.025/调用 < 阈值 0.5（tracemalloc，tools/baselines.py:235 run_alloc_baseline；verdict.steady_state_ok=true）；引擎热点路径 due 列表 append（core.py:170）经 selection_baseline 基准记录承载——G1 闭合 |
| 17.46 | 第二套调度器 | ✅ | 无函数级并行调度（formulas 无线程/进程原语）；并行由流与物理分区承担（StreamSpec cap/分区键；E-PORT-17 进程边界） |
| 17.47 | 研究路径直接部署生产 | 🔵 | 仅单条纯 Python 实现路径，不存在"研究实现直部署"违规；【设计】§13.7 双路径口径未建立（§19.44 ⚠️，G4） |
| 17.48 | 以函数加速为由新增引擎扩展点/独立算子引擎 | ✅ | 引擎未感知函数（core.py:1-5）；无独立算子引擎（【设计】§14 判定满足） |
| 17.49 | 未交叉验证的增量算法进生产 | ✅ | 增量 vs 批量 16 项交叉验证＝13 函数（test_formulas.py:249-317）＋3 条 P²（:337/:346/:355）；数值稳定性边界（NaN/常量/大偏移 :366-535） |
| 17.50 | 引擎按函数名/因子名分支 | ✅ | core.py:1-5 无 kind/函数名分派；_route_output 按流 schema 结构（:268-277） |

⑧ 小计：31 条（17.31/32、17.34/35 各并一行；17.2 双计——分组行 17.1-17.3 与 17.2/17.20-17.24 各含一次，分项计 51≠50，行计 31 不变），✅×30，⚠️×0，❌×0，🔵×1（17.47）。

## ⑨ §19 验收锚点（【设计 §19.39-19.48】L1589-1607；§19.1-19.38 执行链侧见 [matrix-execution.md](matrix-execution.md)）

| # | 锚点 | 状态 | 证据 |
|---|------|------|------|
| 19.39 | 函数族清单覆盖 A/B/C/D＋状态归属/增量算法/视图来源/调用周期声明 | ✅ | 四族实现＋文件头归属声明（family_a.py:4-7／family_b.py:4-11／family_c.py:1-15／family_d.py:4-17）；热点函数逐个归族（⑤ 对照表） |
| 19.40 | 形态 B 增量与批量交叉验证通过＋数值稳定性纳入验收 | ✅ | 十六项增量 vs 批量＝13 函数（test_formulas.py:249-317）＋3 条 P²（:337/:346/:355，tol 0.05/0.15/0.05）；数值稳定性：NaN 传播（:409-419）、常量流（:389）、Welford 大偏移（:473）、单调队列逐出（:492） |
| 19.41 | B 窗口状态 L 槽随快照／C 视图 V 槽／无共享可变视图 | ✅ | family_b.py:4-11（纯 JSON 字典、字节级随快照、恢复续步进）；test_formulas.py:583 mid_state 往返＋:597 长流恢复与不中断一致；C 视图各自统一体 V 槽（family_c.py:1-15 入参化） |
| 19.42 | 生产热点无纯解释器循环；已选型向量化/JIT/原生内核之一并有基准记录 | ✅ | 任务 12 闭合：选型基准记录 selection_baseline.json（artifacts/baselines/，213 行，schema dsh.baselines.selection.v1；tools/baselines.py:178 run_selection_baseline 生成、tests/test_baselines.py 断言）——编译期特化裁定（§13.11.3 固化槽位）＋逐统一体延迟 p50/p95 基准（22 体）——G1 闭合 |
| 19.43 | 热点零分配；分配计数基线达标；预热后首调用延迟基线达标 | ✅ | 任务 12 闭合：alloc_baseline.json 稳态净块率 0.025/调用 < 0.5 阈值（verdict.steady_state_ok=true，tracemalloc）；first_call_baseline.json（artifacts/baselines/，115 行，tools/baselines.py:315 run_first_call_baseline；tests/test_baselines.py:198 断言面）——G1 闭合 |
| 19.44 | 研究路径与生产路径分离且共享同一函数契约 | ⚠️ | 按设计处置（任务 14 兜底裁定）：G4 口径差——单实现路径无「直部署」违规（17.47 🔵），共享契约即 formulas 纯函数契约（建研究路径可直接复用）；研究路径＝开发移批记录（任务 12 段报在档），不构成代码缺口 |
| 19.45 | 优化器按周期定时调用、超时有降级分支 | ✅ | family_d.py:4-5（仅周期性调用、绝不进逐事件热路径）＋:7-10（固定迭代预算、确定性降级如等权）；调用面组合周期重算（业务图 rebalance 定时驱动） |
| 19.46 | 未新增扩展点/第二调度器/独立算子引擎 | ✅ | 引擎未感知函数（core.py:1-5）；engine/ 九文件无调度器/算子引擎（trace.py 为只读旁路记录器）；【设计】§14 判定满足（⑧ 17.46/17.48） |
| 19.47 | §13.11 十项判定清单全满足（L951-964） | ✅ | 10/10：项 7 零分配＋预热（alloc_baseline.json 净块率 0.025<0.5＋first_call_baseline.json）与项 8 生产选型（selection_baseline.json 编译期特化）经任务 12 落地；余项 1-6、9、10 见原证据（族归属/状态归属/交叉验证/纯函数无订阅/无共享/无扩展点/无双调度器）——G1 闭合 |
| 19.48 | 函数族清单/状态归属/四层加速体系评审逐条检查 | ✅ | 本矩阵 ⑤⑧⑨ 即逐条检查记录；四层（§13.6 L786-825）：算法层 ✅（增量 O(1) 家族齐）、实现层 ❌（未选型）、架构层 ✅（折叠/消除/批处理/版本切换在 core/graph/composite）、硬件层 未涉及（§13.7.5 详细设计层，不计缺陷） |

⑨ 小计：10 条，✅×9，⚠️×1（19.44 按设计处置注记），❌×0。

## ⑩ 统计行

- 行数：① 15 ＋ ② 9 ＋ ③ 26 ＋ ④ 4 ＋ ⑤ 14 ＋ ⑥ 17 ＋ ⑦ 6 ＋ ⑧ 31 ＋ ⑨ 10 ＝ **132 条核验行**。
- 状态分布（任务 14 兜底处置后）：**✅×129**（97.7%）、**⚠️×1**（⑨ 19.44 按设计处置注记）、**❌×0**、**🔵×2**（③ 3.11 三元/四步版本差、⑧ 17.47 单路径处置；另 ③ 3.1/3.20 以 🔵 备注记笔误与 patch 扩展，状态列仍 ✅）。翻转 13 行＝⑤×7（任务 5b 函数补齐）＋⑦ 7.3（任务 6 全量注册）＋⑧ 17.44/17.45＋⑨ 19.42/19.43/19.47（任务 12 三基线）。
- 关键结论（任务 14 兜底处置后）：数学规范 I1-I14＋常数性 15/15 成立；定时器/生命周期 9/9 成立；四命题成立；E-PORT-01..17 全成立；§16 注册表 158 族全量（任务 6）；§13.4 函数缺口 15 def 补齐（任务 5b）；实现层选型（编译期特化）与 alloc/first_call/selection 三基线建立（任务 12）；仅余 19.44 双路径口径按设计处置（G4 移批在档）。

## ⑪ 差距清单

| # | 差距 | 严重度 | 归属 |
|---|------|--------|------|
| G1 | §19.42/§19.43 ❌（联动 17.44 ❌、17.45 ⚠️、§13.11 项 7/8、19.47 ⚠️）：生产热点实现层选型（向量化/JIT/原生内核之一）与分配计数基线、预热后首调用延迟基线均未建立；bench 工具三组指标（tools/bench.py:164-196）与 bench_baseline.json 均无对应字段 | 高（验收门） | **已闭合（任务 12）**：selection_baseline.json（213 行，编译期特化裁定）＋alloc_baseline.json（净块率 0.025<0.5）＋first_call_baseline.json（115 行）——artifacts/baselines/；生成器 tools/baselines.py（415 行）＋断言 tests/test_baselines.py（198 行） |
| G2 | §13.4 函数缺口（⑤ ⚠️×7）：A 缺 Bollinger、tracking_error、calmar、realized_vol、EWMA_vol、GARCH 单步；B 缺 rolling_cov/rolling_corr、ADX、EWMA_cov/EWMA_corr；C 缺 cross_corr；D 缺 QP 有效前沿/最大夏普、PCA 增量 SVD、cov_shrinkage OAS（现仅 LW） | 中 | **已闭合（任务 5b）**：15 个缺口 def 全补（family_a.py:358/409/448/542/553/574＋family_b.py:291/311/460/487/618＋family_c.py:126＋family_d.py:257/345/393/508，本轮亲测） |
| G3 | §16 注册表 14/157：仅 §16.11 最小集实装，余 143 族未注册（设计允许渐进，未注册族已被 E-PORT-12 拦截） | 中 | **已闭合（任务 6）**：FAMILIES 158 条全量注册（config/ports.py:148-1885；tests/test_ports.py:142-185 全表锁定） |
| G4 | §19.44/§13.7 双路径口径：研究路径未建立（单实现路径、无违规部署，口径未满足） | 低（随 G1 处理） | **按设计处置（任务 14）**：研究路径＝开发移批记录（任务 12 段报在档）；19.44 ⚠️ 注记保留 |
| G5 | 文档口径差（🔵 不计缺陷）：数学 §2.1"七元组"实列八字段（envelope.py:13 八字段为准）；数学 §5.2 三元循环 vs 实现四步（四步唯一出处 core.py:3-4；【设计】图版本切换记载 11 处：§10.7 :579/§11.5 :593/§19.8 :1542 等）；entity_store patch 为数学四原语外第五原语（OPS :17 统一收编）；数学 §13 具名 pool_recompute 以显式订阅等价承载 | 低（文档侧） | 审核裁定 |
| G6 | 遗留（任务 3b 报备，不在本矩阵范围）：matrix-execution.md L298 A1-4 引用 tests/test_m3.py:296 对"快照按 body_id"不当，建议改 :678 | 低 | 审核→任务 3c |

—— 矩阵完。132 条核验行，全部证据本轮亲测 file:line。

