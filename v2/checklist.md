# 阶段 0 验收清单（checklist）

> 每条都必须由**系统证据**证明（pytest 输出 / 引擎事件日志 / CI 行数报告 / 画布截图），不接受“已完成”的口头声明。

> **时效声明（2026-12-29，R61 复核）**：本清单勾选是**阶段 0 通过时点**的记录，锁状态以本段当前事实为准。
> 当前锁事实（由 `doc_drift_audit.py` 校验）：带可信基线 `V2_BASELINE_LOCK=v2/evidence/r24/base-lock-before-r24.json python v2/tools/lock.py status --json`
> 实测 `LOCK_MISMATCH / exit_code=1 / reason_class=disk_changed_lock_not_resealed / diff_files=106 项`（新增 60 / 修改 40 / 删除 6；磁盘已改而锁未重封，待人类审批与重封，不得记为锁通过）；当前 `v2/locks/seal.lock.json` sha256 = `a7aeaaf93d61d0d411753c5c8b2afb41ea06b1861ecd574389a0270831574e48`（R56 以 DECISION-AW 双 AI 审批重封后值，R57–R60 未重封）。
> 不带基线时按设计 fail-closed exit 1：`reason_class=baseline_missing`（缺少可信基线，无法比对锁差量；若磁盘同时存在已改而锁未重封差量，报告继续列出 `diff_files` 并在 `reason_detail.disk_change_reason_class` 保留 `disk_changed_lock_not_resealed`，二者并列不矛盾、均不得误称锁通过）。历史快照：2026-12-18 曾实测 `exit 1 / 8 MISMATCH`（含 `engine/timer.py`）；2026-12-21 R51/R52 的锁一致记录仅为历史时点，不代表当前状态（当前为上述 LOCK_MISMATCH 106 项）。
> 造锁与用锁是两件事，见 `v2/spec.md` §10；AI 内部封存不替代人类终审与稳定版放行。

## A. 行数常数（spec §9 P0-1）

- [x] 引擎源码行数为常数（记录基线行数，并证明新增统一体后 diff=0；「零改动」判据见 `spec.md` §10）
- [x] 元统一体 ≤ 660 行（不含注释/测试）
- [x] 种子核心 ≤ 800 行
- [x] 阵法校验器 ≤ 300 行
- [x] 色身派生器 ≤ 200 行
- [x] 最小元测试桩 ≤ 100 行

## B. 阵法（spec §6.1、§9 P0-2）

- [x] 合法配置通过（0 问题）
- [x] 无 id → 失败，报 R13
- [x] id 重复 → 失败，报 R1/R15
- [x] 缺 fn → 失败，报 R2
- [x] ui 缺失 → 失败，报 R7/R13
- [x] ui 为空 → 失败，报 R7
- [x] 引用未声明流 → 失败，报 R3
- [x] timer interval ≤ 0 → 失败，报 R4
- [x] timer end_time ≤ now → 失败，报 R4
- [x] children 超 K 层容量（>2）→ 失败，报 R11
- [x] F00 形态 → 失败，报 R13
- [x] F16 形态 → 失败，报 R13
- [x] children 深度 5 层 → 失败，报 R10
- [x] 键合非法（下游无 subscribe）→ 失败，报 R14
- [x] 子体重复 id → 失败，报 R15
- [x] 同层子体槽位冲突 → 失败，报 R16
- [x] 违规用例总数 ≥ 15 且 15/15 拦下

## C. 色身（spec §6.2、P0-3）

- [x] C1 有 subscribe → 有输入端口
- [x] C2 有 produce → 有输出端口
- [x] C3 有 fn → 有 fn 标签
- [x] C4 有 state → 有 state 区
- [x] C5 有 timer → 有定时徽标
- [x] C6 有 children → 有子体控件
- [x] C7 未配字段 → 显示“—”并标灰
- [x] C8 继承模板 → 含模板全部元素 + 扩展
- [x] C9 未填 ui → 派生器自动生成且不报错
- [x] C10 派生后覆盖检查 → 缺元素则生成失败

## D. 生活环境（spec §6.3、P0-4）

- [x] L1 正确产物 → 全部测试通过
- [x] L2 fn 抛异常 → 契约测试失败
- [x] L3 state 不匹配 schema → 快照测试失败
- [x] L4 有输入无输出 → 属性测试失败
- [x] L5 上游断开 → 集成测试失败
- [x] L6 被其他统一体依赖 → 删除检验失败
- [x] L7 重放结果不一致 → 回放测试失败
- [x] L8 定时序列不一致 → 定时测试失败
- [x] L9 AI 声称完成但测试失败 → 标记“未完成”
- [x] L10 测试统一体自身测试 → 元测试通过

## E. 协议表示与引擎（P0-5）

- [x] 32 形态表全列出，F00/F16 非法
- [x] bit 位表示 ↔ 元驱动表示 ↔ 表驱动表示，三者对同一配置给出同一形态号
- [x] 唯一定时器：先续订再发布（Buffer 顺序断言）
- [x] 定时器不调用 fn、不返回 next_trigger
- [x] 定时器堆不快照
- [x] 快照字节级、不解析内容、恢复校验 hash
- [x] 引擎源码无 `kind ==` 类业务分支（静态扫描）
- [x] 两次运行定时序列一致

## F. 上锁与无伪造（P0-6、P0-8）

- [x] `locks/seal.lock.json` 覆盖引擎/元统一体/阵法/色身/测试桩/显示终端（现行七组：另含 `core/`）文件
- [x] 磁盘 sha256 与锁文件一致（用锁校验 `python v2/tools/lock.py status --json`；口径见 `spec.md` §10）——**当前（2026-12-29 R61）带基线实测 LOCK_MISMATCH / exit_code=1 / reason_class=disk_changed_lock_not_resealed / diff_files=106 项（磁盘已改锁未重封，待人类审批与重封，不计为通过）；2026-12-21 R51 的锁一致记录仅为历史快照；2026-12-18 的 exit 1 / 8 MISMATCH 为历史时点**
- [x] 显示终端源码内无配置读取、无 state 访问、无业务计算
- [x] 显示终端像素全部来自 RenderFrameEvent（事件日志与帧操作逐条对账）
- [x] 画布上的汽泡层次（协议汽泡最大、色身中、生活环境内）可见

## G. 首次真实运行（P0-7）

- [x] `python v2/cli.py apply` 一条命令完成：加载配置 → 阵法 → 色身 → 生成 → 测试
- [x] 生成物带 `GENERATED` 头 + sha256 哈希
- [x] 同一配置二次生成哈希一致
- [x] `python v2/cli.py run` 启动后画布出现 2 张卡片（`meta.self`、`term.display`）
- [x] 卡片状态：绿 = 六件事中可验证项通过；红 = 未完成；画布上看不到 = 不存在
- [x] 截图归档到 `evidence/stage0/canvas.png`

## H. 隔离与只读（任务书约束）

- [x] `docs/`、`.trae/specs/`、根目录既有文件未被修改（git status 对比）
- [x] `v2/` 内不存在任何手写的 L3 统一体定义或 L4 产物（除 `artifacts/` 下带哈希的生成物）

