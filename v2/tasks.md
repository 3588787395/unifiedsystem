# 阶段 0 任务清单（tasks）

- [x] T0.0 骨架与行数 CI
  - [x] 目录树、`requirements.txt`、`locks/`、`evidence/` 建立
  - [x] `tools/loc.py`：分别统计“引擎常数 / 元统一体 / 种子 / 阵法 / 色身 / 测试桩”的非空非注释行
  - [x] `tools/lock.py`：六类结界文件的 sha256 上锁与校验（CI R6）
  - [x] `tests/test_loc.py`：断言 6 条行数上限全达标

- [x] T0.1 8 不变量与协议表（冻结）
  - [x] `core/invariants.py`：I1–I8（骨架 / 8 协议 / 装配规则 / 事件信封 / 流契约 / 定时注册 / 快照槽 / 资源协议）
  - [x] `core/protocol.py`：8 字段、R1–R16、32 形态表、层容量 K2/L8/M18/N32、深度 ≤4
  - [x] `tests/test_protocol.py`：32 形态全覆盖；F00/F16 判非法；bit 位 ↔ 形态号双向一致

- [x] T0.2 引擎 5 件事
  - [x] `engine/envelope.py`：事件信封 id/ts/seq/category/kind/subject/payload/meta（8 字段）
  - [x] `engine/bus.py`：订阅表投递 + 背压信号透传（无类型分支）
  - [x] `engine/timer.py`：唯一堆、先续订再发布、不调用 fn、不返回 next_trigger
  - [x] `engine/snapshot.py`：字节级树形存取 + hash 校验恢复
  - [x] `engine/engine.py`：唯一循环（定时 → 投递 → 快照 → 图版本切换）
  - [x] `tests/test_engine.py`：投递顺序、背压、快照字节一致、定时先续订后发布、两次运行定时序列一致

- [x] T0.3 元统一体（≤660 行）
  - [x] `meta/assemble.py`：8 槽装配（配置 → 定义），无类型分支
  - [x] `meta/canvas.py`：世界坐标、图元 8 类、增量帧 diff（add/update/remove/move）
  - [x] `meta/meta_body.py`：`meta.self` 的 state/fn/subscribe/produce/timer/ui
  - [x] `tests/test_meta_body.py`：渲染帧 = 配置纯函数；同一配置两次渲染帧字节一致

- [x] T0.4 阵法校验器（≤300 行）
  - [x] `seal/formation.py`：R1–R16 逐条，失败返回规则号 + 定位
  - [x] `tests/test_formation_pass.py`：合法配置通过
  - [x] `tests/test_formation_block.py`：**故意违规 ≥15 个全部拦下且规则号正确**（无 id、id 重复、缺 fn、ui 缺失、ui 为空、引用未声明流、timer 非法 interval、timer 非法 end_time、children 超 K 层容量、F00、F16、深度 5 层、键合非法、子体重复 id、同层槽冲突）

- [x] T0.5 色身派生器（≤200 行）
  - [x] `seal/body_form.py`：配置字段 → ui 元素；模板继承；缺元素失败；未配字段显示“—”标灰；运行时无数据标红
  - [x] `tests/test_body_form.py`：色身验证 C1–C10 全过

- [x] T0.6 测试统一体与最小元测试桩
  - [x] `tests/stub.py`：≤100 行，已知正确/错误输入 → 正确/错误结果
  - [x] `tests/test_bodies.py`：测试统一体（8 协议同构，跑在同一引擎）
  - [x] `tests/test_env_rules.py`：生活环境 T1–T7 对应 L1–L10 全过

- [x] T0.7 显示终端
  - [x] `terminal/server.py`：订阅 RenderFrameEvent + 运行时事件，WebSocket 推送
  - [x] `terminal/static/design_workbench/index.html` + `terminal/static/renderer/terminal.js`：Canvas 2D 只画图元 + 相机（缩放/平移）；设计工作台/生命说明书分层见归属表
  - [x] 协议汽泡层次可见（最大边框）、汽泡外被拦配置显示红色
  - [x] `tests/test_terminal_contract.py`：终端不读配置、不访问 state（静态扫描 + 接口断言）

- [x] T0.8 配置线首次真实运行（2 个 meta 级统一体）
  - [x] `config/project.yaml`、`events/`、`streams/`、`bodies/meta.self/`、`bodies/term.display/`
  - [x] `seeds/meta.json`（种子核心配置）
  - [x] `cli.py`：`apply / validate / render / run / evidence`
  - [x] `tests/test_pipeline_e2e.py`：配置 → 阵法 → 色身 → 生成（GENERATED 头 + 哈希）→ 测试 → 两卡片出现在渲染帧

- [x] T0.9 上锁与证据归档
  - [x] 生成 `locks/seal.lock.json`（引擎/元统一体/阵法/色身/测试桩/显示终端 六类文件 sha256）
  - [x] `evidence/stage0/`：测试输出、画布截图、六件事清单、行数报告
  - [x] 锁一致性校验：`tests/test_lock_rework.py`（磁盘与锁文件一致）〔原文误写作 test_lock.py，已校正〕

# Task Dependencies（阶段 0）

- T0.1 无依赖，最先
- T0.2 依赖 T0.1（信封/流契约结构）
- T0.3 依赖 T0.2（事件与快照）
- T0.4 依赖 T0.1（协议表）
- T0.5 依赖 T0.4（只处理过阵法的配置）
- T0.6 依赖 T0.2/T0.3（同引擎、同事件）
- T0.7 依赖 T0.3（渲染帧格式）
- T0.8 依赖 T0.4/T0.5/T0.6/T0.7
- T0.9 依赖全部（上锁是最后一步）

并行可能：T0.2 与 T0.4 可并行（互不依赖对方的实现细节，只共享 T0.1 的数据结构）。

---

# 阶段 1–4 任务（任务书顺序，依据 v12.0 权威任务表）

> 顺序采用《2-约束总表》冲突表 C1 的既定取舍：阶段0 结界 → 1 纵向打通 → 2 协议全空间 → 3 业务铺开 → 4 自举收口。
> 每项均列「验收」；阶段门禁表见文末。硬门禁不过，不进下一阶段。
> 状态：[] 未开始 / [~] 进行中 / [x] 完成。
> 锁门禁口径（两件事不得混说）：**造锁/重封** = `lock.py seal [--decision ID]`（冻结组改动须先有有效审批单，否则拒绝写入）；**用锁/校验** = `lock.py`（exit 0/1/2）、CI `v2-seal.yml`、预提交钩子 `verify_staged.py`（只读，不改文件）。凡写「锁未过」，须注明是用锁校验 exit 几、差异文件有哪些。详见 `v2/spec.md` §10。

## 阶段 1 · 纵向打通（最小垂直切片，硬门禁）

> 目标：3 个统一体端到端跑通；6 条标准全过。主路径 ≤2000 行（含测试）；引擎相对冻结锁零改动（判据见 `v2/spec.md` §10）。
> 3 个统一体：source 定时源（读 CSV，TimerEvent 驱动产出 BarEvent）→ calc 计算（订阅 BarEvent，维护 20 根窗口算 MA20，产出 FactorEvent）→ sink 输出（订阅 FactorEvent，写文件）。
> 6 条标准：C1 能启动｜C2 能出结果（CSV 进，MA20 文件出）｜C3 能停（数据读完优雅退出）｜C4 能快照（跑一半存快照恢复继续）｜C5 能回放（同输入重跑，结果字节一致）｜C6 定时序列一致（TimerEvent 序列两次运行一致）。

- [x] T1-1 source 统一体（定时源）　※ 已按 v12 名称落为 `tick_source`（`src.bars` 为历史名，见 `test_st2_six_names.py`）
  - [x] BodySpec 落盘：`v2/config/bodies/tick_source/body.yaml` 与对应生成物/算子
  - [x] 可运行 source；验收 C1/C2/C6（`test_stage1_vertical.py`）
- [x] T1-2 calc 统一体（计算）　※ 已按 v12 名称落为 `factor_calc`（`calc.ma20` 为历史名）
  - [x] 订阅 BarEvent、维护 20 根窗口、算 MA20、产出 FactorEvent
  - [x] 验收 C1/C2（`test_stage1_vertical.py`）
- [x] T1-3 sink 统一体（输出）　※ `sink.factor`
  - [x] 订阅 FactorEvent、写文件
  - [x] 验收 C1/C2（`test_stage1_vertical.py`）
- [x] T1-4 端到端链路（main 可跑）
  - [x] `v2/cli.py run` 打通 CSV→MA20 文件（`test_pipeline_e2e.py`）
  - [x] 验收 C1–C3
- [x] T1-5 快照 + 恢复
  - [x] 跑一半存快照、能恢复继续（`test_snapshot_restore_resumes_chain`）
  - [x] 验收 C4
- [x] T1-6 回放一致性
  - [x] 同输入重跑、结果字节一致（`test_replay_byte_identical`）
  - [x] 验收 C5
- [x] T1-7 定时序列测试
  - [x] TimerEvent 序列两次运行一致（`test_timer_sequence_deterministic`）
  - [x] 验收 C6

**阶段 1 退出**：C1–C6 全过；主路径 ≤2000 行；引擎相对冻结锁零改动（判据见 `v2/spec.md` §10）。阶段 1 程序门禁在 R50/R51 候选上由 `pytest -q v2/tests/test_stage1_vertical.py v2/tests/test_pipeline_e2e.py v2/tests/test_st2_six_names.py` 实测 30 passed 复核；独立审核/稳定治理门禁仍按下方口径保持开放，不因测试全绿冒充稳定版通过。
> **历史复验快照（2026-12-21 R52 实测；仅历史记录，不代表当前 R61 锁事实）**：当时候选基线为 `stable-candidate-r52`（R52 VERDICT-78 修复：claims #1–#200、清单入仓、audit README 与动态 VERDICT 审计同步；上一候选 `stable-candidate-r51`=`1ff82cb`，历史 `stable-candidate-r50`=`4462c1d`），当时 `seal.lock.json` 与磁盘七组一致，带基线 `V2_BASELINE_LOCK=v2/evidence/r24/base-lock-before-r24.json python v2/tools/lock.py status` 为历史一致（exit 0），不带基线 fail-closed `baseline_missing` exit 1。**当前（2026-12-29 R61）带基线= LOCK_MISMATCH exit 1 / 106 项差异 / reason_class=disk_changed_lock_not_resealed；不带基线= LOCK_MISMATCH exit 1 / reason_class=baseline_missing（缺可信基线无法比对，同时列出磁盘差量 106 项并保留 disk_change_reason_class=disk_changed_lock_not_resealed）（磁盘已改而锁未重封，待人类审批与重封，不得把历史一致当当前通过）**；`HEAD 4b394f1` / VERDICT-42 的复验是 2026-12-20 历史快照，2026-12-18 的 8 MISMATCH 仅作历史时点。阶段/稳定版仍不得宣称完成：固定 reviewer、外部 G1/G2、人类终审未闭环。

## 阶段 2 · 协议全空间（语义完备试验系统，硬门禁）

> 目标：6 个统一体覆盖 15 项核心语义；10 个场景全过；全部由元统一体生成。
> 6 个统一体：tick_source / factor_calc / signal_pool / delay_feedback / materializer / dashboard_view。
> 验收依据：15 语义（S1–S15，其中模块开关即 S14/S15）+ 10 场景（SC1–SC10，其中 UI/无 UI 同源即 SC9/SC10）+ 删除检验。当前状态（2026-12-21 R50/R51 复核；VERDICT-42 为 2026-12-18 历史）：S9 背压已实现并有 `test_backpressure_s9.py` 回归；6 个语义统一体均已按 v12 落名（`tick_source`/`factor_calc`/`src.signal`/`factor.perf`/`signal_pool`/`delay_feedback`/`materializer`/`dashboard_view`，13 behavior 模板/默认配置核对）；T2-8 内部 `t28_compare` 字节一致、`t28_behavior_compare` 13/13 行为等价；但外部独立参照 G1/G2 未取得、固定 reviewer/人类终审未完成 → 阶段 2 仍为**部分满足/不得宣称验收通过**。

- [x] T2-1 6 个统一体的 BodySpec 配置 schema 校验
  - [x] 现状：`tick_source`/`factor_calc` 已落盘并可生成（`v2/config/bodies/{tick_source,factor_calc}/body.yaml`、`v2/artifacts/{tick_source,factor_calc}.generated.py`）；原 VERDICT-42 ② 的 2/6 命名缺口已关闭，其余 4 体沿用既有执行名但均由同一元统一体生成；`test_st2_six_names.py` 覆盖历史名迁移断言
- [~] T2-2 元统一体生成 6 个统一体，可运行
  - [x] 现状：`tick_source`/`factor_calc`/`signal_pool`/`delay_feedback`/`materializer`/`dashboard_view` 均已生成可运行；原命名缺口关闭；阶段门仍因外部/人类项保持 `[~]`
- [~] T2-3 15 项语义逐项验证（S9 背压已有实现与回归；外部/人类终审未闭，见 `results.json`/验证报告；历史 r27 矩阵为 2026-12-18 时点）
- [~] T2-4 10 个场景逐项验证
- [~] T2-5 删除检验（REPORT-delete.md 存在，待复核达标）
- [~] T2-6 模块开关验证（零成本）
- [~] T2-7 UI/无 UI 同源验证（快照互通）
- [x] T2-8 行为等价比对（手写 vs 生成字节一致）—— R8 生成物哈希/语义复核完成

**阶段 2 退出**：15 语义+10 场景全过；6 统一体全部由元统一体生成；删除检验通过；引擎零改动（**相对冻结锁**，带基线 `V2_BASELINE_LOCK=v2/evidence/r24/base-lock-before-r24.json python v2/tools/lock.py status` 于 2026-12-21 历史时点为锁一致，不代表当前；**当前 R61 为 LOCK_MISMATCH exit 1 / 106 项，磁盘已改锁未重封，待人类审批与重封**）；元统一体 diff=0（同上判据）。硬门禁仍不得宣称通过：固定 reviewer/人类终审、外部 G1/G2、P1-E `signal_pool` 子体独立化待裁决。

## 阶段 3 · 业务铺开（收编与横向扩展，硬门禁）

> 目标：收编手写代码（手写→BodySpec→生成→行为等价→删手写）；资源线/配置线扩展。
> 收编顺序：一次一个，每收编一个重跑阶段 2 的 10 场景。

- [x] T3-1 代码分类审计（分类清单，100% 分类）
- [x] T3-2 逐个收编手写统一体（行为等价→删手写）
- [x] T3-3 逐个收编手写算子（包装 OperatorResource→资源线）
- [x] T3-4 收编手写 UI（视图配置 + FP7 → 生成视图统一体）
- [x] T3-5 100 算子模板（F-DATA/CLEAN/FEAT/SIG/PORT/RISK/ORD/EXEC/POS/PERF/CLK 每域全覆盖）
- [x] T3-6 容器 A-I 模板（每类 ≥1）
- [x] T3-7 池生命周期模板（PoolCommand/Event）
- [x] T3-8 流契约模板（资源线扩展：新增事件/流契约即新增一类统一体，L257）
- [x] T3-9 配置线模板（看板 / 日志 / 动态图配置，L262）
- [x] T3-10 linter 规则库（≥30 条）
- [x] T3-11 策略模板（多因子/事件驱动/CTA/做市 4 类）
- [x] T3-12 收编装配代码（手写装配 → BodySpec → 编译器生成执行计划，L250 第 4 步）
- [x] T3-13 收编后全量回归（10 场景+删除检验）
- [x] T3-14 剩余手写代码归属到「纲+测试」，无法归类删除
- [x] T3-15 CI R1-R7 全过

**阶段 3 退出**：手写代码只剩纲+测试；所有统一体由元统一体生成；装配代码已收编；CI R1-R7 全过；10 场景+删除检验回归通过。硬门禁不过不进入阶段 4。

## 阶段 4 · 自举收口（B1–B4，硬门禁）

> 目标：B1–B4 自举环闭合；四入口同源；管线门禁通过；引擎不参与自举。
> 《2-约束总表》冲突表 C1 的既定取舍将自举置于阶段 4 收口：自举（B1–B4）在 v23/v25 中属于「协议自约束 + 元统一体可替换」，作为阶段 4 收口成立（见《2-约束总表》L180）。

- [x] T4-1 种子生成 L1（完整元统一体，验收 B1）
- [x] T4-2 L1 生成 L1'（验收 B2）
- [x] T4-3 行为等价测试（N≥20 配置哈希一致，验收 B3）
- [x] T4-4 配置 schema S 自描述（S 校验 L1 自身，重配置行为不变，验收 B4）
- [x] T4-5 CLI 入口（覆盖 API）
- [x] T4-6 UI 最小入口（配置表单+生成，无 CLI 可生成）
- [x] T4-7 四入口一致性（UI/CLI/AI/API 同哈希）
- [x] T4-8 校验/测试/生成/发布管线（门禁阻断）
- [x] T4-9 自举回滚脚本（失败可回种子，B6 见《2-约束总表》L110，非裁决）

**阶段 4 退出**：B1–B4 全过；四入口同哈希；管线门禁可阻断；自举回滚演练通过；引擎不参与自举。

---

## 阶段门禁 / 验收矩阵（依据 v12.0 §5 验收矩阵 + C1 顺序）

| 阶段 | 验证内容 | 通过标准 | 门禁 |
|---|---|---|---|
| 阶段 0 | 引擎/种子/协议/schema 单测 | 全绿 | 时点通过；当前 R61 带基线锁校验为 LOCK_MISMATCH exit 1 / 106 项（磁盘已改锁未重封，待人类审批与重封）；2026-12-21 的锁一致记录与历史 VERDICT-42 为旧时点 |
| 阶段 1 | C1–C6 六条标准 | 6/6 | 硬门禁（时点通过；当前用锁校验未过，须复验） |
| 阶段 2 | 15 语义 + 10 场景 + 删除检验 | 全过 | 硬门禁（内部测试/探针部分满足；外部/人类终审未闭，不得宣称验收通过） |
| 阶段 3 | 收编完成 + CI R1-R7 + 回归 | 全过 | 硬门禁 |
| 阶段 4 | B1–B4 自举 + 四入口 + 管线 | 全过 | 硬门禁 |

> 本清单只覆盖阶段 0–4（任务书顺序，C1）。v12 阶段的 ST5（H1–H25 + 流替换 + 审计）与 ST6（性能基线 + 自举回归）未列入本清单，属 v12 定义、不由任务书阶段顺序承接。
> 
> 当前基准（2026-12-29 R61）：带基线 `V2_BASELINE_LOCK=v2/evidence/r24/base-lock-before-r24.json python v2/tools/lock.py status` = **LOCK_MISMATCH exit 1 / diff_files=106 项**（新增 60 / 修改 40 / 删除 6；磁盘已改而锁未重封，待人类审批与重封，不得记为锁通过）；S9/T2-8 内部证据通过；阶段 2/稳定版因锁未重封、外部 G1/G2、固定 reviewer 与人类终审未闭，不能宣称验收通过。不带基线的 `lock.py status` 按设计 fail-closed exit 1 / `reason_class=baseline_missing`（缺可信基线无法比对；若磁盘已改则同时列出 diff_files 并保留 `disk_change_reason_class=disk_changed_lock_not_resealed`）；2026-12-21 的锁一致记录仅为历史快照。


- R53：修复 VERDICT-82；R53 #201–#256 清单入仓、claims #1–#256（252 PASS/4 OPEN）、`stable-candidate-r53` 候选同步；稳定版仍 FAIL。

- R54：增补金句 #257–#312（56 条/52 文件），claims #1–#312（308 PASS/4 OPEN），修复 VERDICT-87 差异；候选 `stable-candidate-r54` 同步；稳定版仍 FAIL。

- R55：增补金句 #313–#368（56 条/52 文件），claims #1–#368（364 PASS/4 OPEN），修复 VERDICT-90 差异；候选 `stable-candidate-r55` 同步；稳定版仍 FAIL。

- R56：按不凑数原则增补核心设计金句 #369–#404（36 条/11 文件），claims #1–#404（400 PASS/4 OPEN），修复 VERDICT-93 差异；候选 `stable-candidate-r56` 同步；稳定版仍 FAIL。

- R57：承接 VERDICT-100 可闭环项：audit README 登记 VERDICT-100；R100-06 clean-clone 复跑基线刷新（L1=12/L2=3/L3=30/L4=62/L5=3、pytest 990、normalized 实测）；R100-07 连线口径拆分为端口级 topology.edges 与体级视图连接线；R100-09 删除 operators 三服务同名旧兼容 factory 条目并保持 G5 legacy=0；R100-11 前端 9 静态文件分层/边界静态检查（物理拆分未实施如实登记）；R100-05 Chromium H/WB/VIZ 真实回放证据入 `v2/evidence/h-wb-r119-20261229/`（H 25/25、WB 14/14、VIZ 4/4、exit 0、console/page error 0）；R100-08/10 冻结核心改动待人类书面审批；候选 `stable-candidate-r57` 同步；稳定版仍 FAIL。
- R58：承接 VERDICT-101-r57-final 残留可闭环项：audit README 登记 VERDICT-101 原件/MANIFEST；P2-1 修复 `v2/engine/envelope.py::freeze` 并发快照复制+锁并新增回归测试，WB12 改轮询，隔离连续两次走查 H 25/25、WB 14/14、VIZ 4/4、exit 0、console/page error 0（证据 `v2/evidence/h-wb-r119-20261229/` 与 `r58-rerun/`）；P2-2 前端物理拆分评估范围过大如实保留并落盘可执行方案 `v2/docs/6-前端物理拆分方案.md`（`physical_split=false`）；P2-3 第二次 clean-clone 复跑与 expected 基线比对刷新；候选 `stable-candidate-r58` 同步；冻结核心其它改动/人类审批/外部向量/托管 CI 仍不越权不代签，稳定版仍 FAIL。
- R59：承接 VERDICT-102-r58-final 复核结论收尾：audit README 登记 VERDICT-102 原件/MANIFEST（原件未改）；清理 reviewer 遗留服务进程持有的 FUSE 运行期残留 `v2/runtime/.fuse38482907617735`（非证据）；按 `v2/docs/6-前端物理拆分方案.md` 完成 P2-2 V7–V11 前端三层物理拆分（9 文件迁入 `terminal/static/renderer`、`design_workbench`、`living_manual`，`physical_split=true`，`server.py` 保留 `/`、`/index.html` 兼容映射，活动引用/归属表/测试/test-first 清单同步，历史原件与 `seal.lock.json`/审批不改）；刷新 claims/test-first/test-layers/reproduce 证据哈希链；全量 pytest 991 passed、0 failed/0 error，正式门禁全绿；候选 `stable-candidate-r59` 同步；稳定版仍 FAIL（人类终审/外部 G1G2/R59 托管 CI/冻结核心人类书面审批开放）。
- R60：承接 VERDICT-103-r59-program-audit 与 mentor-r59-audit-20261229 中可工程闭环项：①N1/M59-03 修复 G5 纯配置探针旧扁平路径与 glob 非递归（改读 `design_workbench/index.html`、`design_workbench/workbench.js`、`renderer/terminal.js` 等三层新路径并递归扫描静态 JS），隔离副本重跑刷新 `probe-result-g5.json` 并新增防漂移 pytest；②N2/M59-08 活动文档 prose 旧扁平静态文件名改为三层路径（历史原文/历史 sealed 快照保留）；③M59-04 checklist/tasks 旧 LOCK_OK 基线口径改为当前真实 `LOCK_MISMATCH exit 1 / diff_files=106 项`（磁盘已改锁未重封，不伪通过；R60 因修改 tracked 工具 doc_drift_audit.py/v10_latency_probe.py 由 104 增至 106）；④M59-05 修正 `CANDIDATE-POINTER.json` 三处口径冲突（`hosted_archive=null` 与 p0c 文案一致、`invalidated_by` 不排除 tag 的合法仅归档子提交 HEAD）；⑤M59-09 修复 `lock.py verify()` 锁红提前 return 短路审批覆盖对照，`status --json` 输出逐差量文件 `approval_coverage` 并补回归测试；⑥N3 V10 探针新增冷启动预热、每批预热 10 轮、最多 5 批采样并如实记录首跑尖峰/恢复与各批中位数；⑦audit README 登记 VERDICT-103 与 mentor-r59-audit 原件（审核原件不改字节）；刷新 claims/test_first/test-layers/reproduce 基线与哈希链/MANIFEST/pointer；候选 `stable-candidate-r60` 同步；全量 pytest 993 passed、0 failed/0 error，正式门禁全绿；clean-clone 基线与 r60 归档按实测；冻结核心/人类审批/外部向量/托管 CI 不越权不代签，稳定版仍 FAIL。
- R61：承接 VERDICT-104-r60-final 可工程闭环项：①P2-NOTE-1 `v2/spec.md:268` 2026-12-21 历史快照末尾补“当前口径见 §10 与三层归属表”跨层注记（不改写历史事实/引文，保持行号与 404 条金句校验通过）；②P2-NOTE-2 `v2/tools/lock.py status_report()` 无基线优先 `reason_class=baseline_missing`（缺可信基线无法比对，fail-closed exit=1），若磁盘同时有差量则报告继续列出 diff_files 并在 `reason_detail` 保留 `disk_change_reason_class=disk_changed_lock_not_resealed`，`checklist.md`/`tasks.md` 表述统一并补回归/CLI 测试；③P2-LIM-2 补本机 Chromium 完整走查 H25/WB14/VIZ4 证据 `v2/evidence/h-wb-r61-20261229/`（H 25/25、WB 14/14、VIZ 4/4、console/page error 0、exit 0，标明 lead 侧最新证据、不冒充 reviewer 独立回放）；④audit README 登记 VERDICT-104 原件/MANIFEST/rerun 入仓（原件不改字节）；刷新 claims/test_first/test-layers/reproduce 基线与哈希链/MANIFEST/pointer；全量 pytest **994 passed**、0 failed/0 error，正式门禁全绿；候选 `stable-candidate-r61` 同步；clean-clone 基线与 r61 归档按实测；冻结核心/人类审批/外部向量/托管 CI 不越权不代签，稳定版仍 FAIL。
