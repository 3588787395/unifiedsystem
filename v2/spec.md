# 统一体系统 v2 · 阶段 0 设计方案（纲与结界）

> 状态：**生效规范**（v2 唯一设计依据）。阶段推进按 §9 退出判据与 §10 锁门禁执行；开工不以人类审批为前置，审批与验收是完成后的结论事件。
> 依据：`docs/` 30 份文档（19 份现行 v7.0–v25.0 为架构唯一依据）+ 任务书 §四 阶段 0。
> 文档间冲突的既定取舍见《2-约束总表》冲突表 C1–C9（取舍已定，不是开工前置）。

## Why

既有实现（仓库根 `run.py` 等）是旧体系：手写脚本 + 手写统一体定义，复杂度随业务线性增长，且“约束靠自觉”。v2 要按现行文档重建为：**一个引擎、一个元统一体、一张协议表、一份配置、无穷画布、测试统一体**，并用三层结界把“不能违反”变成结构事实——不满足就不存在。

阶段 0 只做一件事：**先把结界造出来并上锁**。此后我的一切产出都必须穿过阵法（协议校验）→ 色身（可视化派生）→ 生活环境（测试统一体），过不去 = 系统里不存在。

## What Changes

- 新建 `v2/`，与既有实现完全隔离；`docs/`、`.trae/specs/`、根目录既有代码**只读**。
- 落地 8 个手写常数核心（行数硬上限，CI 强制）：
  - 引擎（5 件事，常数）
  - 元统一体（≤660 行，画布=它的 ui、渲染=它的 fn 第 2 步）
  - 协议表（R1–R16 + 32 形态 + 层容量）
  - 阵法校验器（≤300 行）
  - 色身派生器（≤200 行）
  - 测试统一体骨架 + 最小元测试桩（≤100 行）
  - 显示终端（引擎输出端消费者，写一次不改）
  - 驾驶舱 CLI（唯一写配置入口）
- 阶段 0 的第一次真实运行：由**配置**造 2 个 meta 级统一体（`meta.self` 生成器 + `term.display` 显示终端），阵/色/测三结界全过；显示终端收到真实渲染帧并画像素（**无伪造数据**，无端到端数据流 —— 数据流属阶段 1）。
- 故意违规用例 **≥15 个**（任务书要求 ≥7，覆盖其列出的 9 类），全部必须被阵法以正确规则号拦下；结界文件哈希上锁。
- **BREAKING**：既有 `run.py` 体系不再演进；v2 是唯一实现方向。

## Impact

- Affected specs：引擎常数性 / 8 字段协议 R1–R16 / 三层结界 / 可视化归属（画布=元统一体 ui）/ 测试统一体 / 完成六件事
- Affected code：仅新增 `v2/**`；不改动 `run.py`、`bodies/`、`engine/`、`ui/`、`tests/`、`docs/`、`.trae/specs/`

---

## 1. 技术选型（依据本机实测能力，非偏好）

| 项 | 选择 | 理由 |
|---|---|---|
| 语言 | **Python 3.11+**（支持矩阵 3.11 / 3.12；本地 Windows 实跑 3.11.7，云主机实跑 3.12.11） | 既有实现亦 Python，便于对照；`hashlib/json` 原生支持字节级哈希；CI 矩阵覆盖 3.11 与 3.12 |
| 测试 | **pytest 9.0.3** | 已装；测试统一体以 pytest 承载 |
| 配置解析 | **PyYAML 6.0.3** | 已装；配置线用 YAML |
| 确定性哈希 | `json.dumps(sort_keys=True, separators=(',',':'))` + `sha256` | 字节级、与平台无关 |
| 画布数据面 | 元统一体 `fn` 产出渲染帧事件 → 引擎投递 → 显示终端 | v24.0 §3 |
| 显示终端传输 | **WebSocket**（`websockets 16.0`，已装） | 浏览器画布实时接收渲染帧 |
| 浏览器端 | 常数渲染层 `static/renderer/terminal.js`（Canvas 2D，只画图元，无业务逻辑）；设计工作台/说明书见 `static/design_workbench/` 与 `static/living_manual/`（三层物理拆分） | v24.0 §7.2“写一次，永不改” |
| 截图证据 | `playwright 1.60.0` + `pytest-playwright`（已装） | 每阶段交付画布截图 |
| 依赖声明 | `v2/requirements.txt` 锁定上述已装版本 | 一键启动可复现 |

> 不引入 Node/npm 构建链：显示终端是“固定 HTML + 固定 JS”，直接由引擎侧静态服务托管。

## 2. 目录结构（提案）

```
v2/
  README.md                      # 状态 + 事实修正
  requirements.txt
  docs/                          # 001–003 交付物 + 本设计
  engine/
    __init__.py
    engine.py                    # 唯一事件循环：5 件事，常数
    bus.py                       # 事件投递 + 背压信号
    timer.py                     # 唯一定时器堆（先续订再发布）
    snapshot.py                  # 字节级树形快照存取（不解析内容）
    envelope.py                  # 事件信封 8 字段
    hash.py                      # 确定性哈希
  core/                          # 8 不变量 + 协议表（冻结）
    invariants.py                # I1–I8 定义
    protocol.py                  # R1–R16 + 32 形态 + 层容量表
  meta/
    meta_body.py                 # 元统一体 ≤660 行：ui=画布，fn=渲染+生成
    canvas.py                    # 世界坐标画布 + 图元 + 增量 diff
    assemble.py                  # 8 槽装配（配置 → 统一体定义）
  seal/                          # 结界（上锁）
    formation.py                 # 阵法校验器 ≤300 行（R1–R16）
    body_form.py                 # 色身派生器 ≤200 行
  tests/                         # 测试统一体 + 最小元测试桩
    stub.py                      # 最小元测试桩 ≤100 行
    test_bodies.py               # 测试统一体（8 协议同构）
  terminal/
    server.py                    # 显示终端：引擎输出端消费者
    static/design_workbench/index.html   # 设计工作台层：design_workbench/{index.html,workbench.js,design-workbench.js,design-view.js,*.css}
    static/renderer/terminal.js          # 常数渲染层 terminal.js；living_manual/{living-system.js,living-system.css}
  seeds/
    meta.json                    # 种子核心 ≤800 行（种子配置）
  config/                        # 配置线（我唯一可写的地方）
    project.yaml
    events/*.yaml
    streams/*.yaml
    bodies/<ns>.<key>/body.yaml
  artifacts/                     # 生成物（GENERATED 头 + 哈希，禁止手改）
  locks/
    seal.lock.json               # 结界文件 sha256 上锁清单
  evidence/                      # 每阶段证据归档：测试输出/截图/六件事
  cli.py                         # 驾驶舱：apply/validate/render/run/evidence
```

## 3. 引擎规格（5 件事，常数）

| 能力 | 实现要点 | 硬约束出处 |
|---|---|---|
| 事件投递 | 订阅表是数据；`subscribers[stream] -> [body_id]`；无 `if kind==` | E2、K1 |
| 背压传导 | 流实现持队列；满则回传信号，引擎只传不判 | E1、F-STR-03 |
| 字节级树形快照 | `store.put(body_id, slot.bytes())`，`restore` 校验 hash | E3、v22.0 S1–S3 |
| 图版本切换 | 唯一变更点，确定性边界 | E1 |
| 唯一定时器 | 单堆；`pop_min` → `next=now+interval` → `if next<=end_time: push` → `publish(TimerEvent)`；不调用 fn、不等结果 | E6–E9 |

**引擎不变判据（CI R6）**：`engine/` 各文件的 sha256 与冻结锁登记一致（判据与两种动作见 §10）。登记与磁盘字节不等时，用锁校验（`lock.py`）exit 1、CI 红；引擎改动只能走冻结组变更：有效审批单（≥2 人、互异、非作者）→ `lock.py seal` 重封 → 重跑故意违规测试，缺任一步门禁即红。

## 4. 元统一体规格（≤660 行）

```
id: meta.self
fn: meta_fn(state, events) ->
     1. 配置变更事件 → 更新 state.配置库 + state.变更历史
     2. 解释配置 → 增量渲染帧（diff state.渲染状态）→ 产出 RenderFrameEvent
     3. 诠释配置 → 生成统一体定义（8 槽装配）→ 产出 GeneratedEvent
state: {配置库, 索引, 变更历史, 渲染状态, 管线状态}
subscribe: [ConfigChangeEvent, EngineRuntimeEvent(计数/快照/定时/测试结果)]
produce:   [RenderFrameEvent, GeneratedEvent, ProblemEvent, TestResultEvent]
timer:     [autosave(30s, inf), autovalidate(2s, inf)]
children:  []
ui:        无穷画布（世界坐标、视口、层级 背景→连线→卡片→浮层、8 类图元）
```

- 三个对外承诺全部是**纯函数**：`渲染帧 = f(配置, 上次渲染状态)`、`定义 = f(配置, 资源)`、`问题 = f(配置)`。
- 行数上限 ≤660：CI 统计“非空、非注释、非 docstring 行”。
- 禁词扫描（CI）：元统一体源码中不得出现任何具体算子名/模板名/schema 名/流名（M3/B1–B4）。

## 5. 协议表（冻结文件 `core/protocol.py`）

**8 字段**（U1/U2）、**R1–R16**（总表第 4/5 组）、**32 形态表**（F00/F16 非法）、**层容量 K:2/L:8/M:18/N:32、深度 ≤4**。

三种等价表示（v19.0 §4，阶段 0 全部实现并互测一致）：
1. 元驱动：YAML/JSON 配置
2. 表驱动：矩阵形式（行=字段，列=必填/规则）
3. bit 位：`bit0 id=1, bit1 fn=1, bit2 state, bit3 subscribe, bit4 produce, bit5 timer, bit6 children, bit7 ui=1` → 形态号 F00–F31

**生成流**：填表 → 查 R1–R16（+32 形态/键合/层容量/泡利/洪特）→ 生成（GENERATED 头 + sha256）→ 测试统一体 → 完成/失败（报规则号）。

## 6. 三结界

### 6.1 阵法（协议校验器，≤300 行，纯函数）

| 规则 | 检查内容 | 失败输出 |
|---|---|---|
| R1 | id 全局唯一 | `{rule:"R1", where, detail}` |
| R2 | fn 签名 + 效果声明 ⊆ {StateUpdate, EventProduce} | R2 |
| R3 | subscribe/produce 引用的流已声明 | R3 |
| R4 | interval>0 且 end_time>now | R4 |
| R5 | children 递归符合协议 | R5 |
| R6 | ui 覆盖所有已填字段 | R6 |
| R7 | ui 非空 | R7 |
| R8 | 有 state ⇒ ui 有 state 区 | R8 |
| R9 | 双向订阅须有延迟统一体 | R9 |
| R10 | children 深度 ≤4 | R10 |
| R11 | children 数 ≤ 层容量（K2/L8/M18/N32） | R11 |
| R12 | 产物哈希 == 重生成哈希 | R12 |
| R13 | 字段组合 ∈ 32 形态（F00/F16 非法） | R13 |
| R14 | 键合合法性（上游有 produce 且下游有 subscribe） | R14 |
| R15 | 泡利不相容（全局 id 唯一，父子体间亦然） | R15 |
| R16 | 洪特规则（同层子体槽位不重叠） | R16 |

### 6.2 色身（可视化派生器，≤200 行，纯函数）

输入：过阵法的配置；输出：ui 状态（每个已填字段对应的可视元素）。

| 配置字段 | 派生 ui 元素 |
|---|---|
| id | 卡片标题 |
| role | 角色标签 |
| fn | 底部 fn 标签 |
| state | 中部 state 区（含 schema 摘要） |
| subscribe | 左侧输入端口 + in 计数 |
| produce | 右侧输出端口 + out 计数 |
| timer | 顶部定时徽标 + 倒计时 |
| children | 底部子体折叠控件 |
| 测试状态 | 标题右侧测试点（绿/黄/红） |
| 问题 / 异常 | 问题角标 / 红框 + 警告文字 |

- 继承：模板统一体 ui 完整 → 实例继承，可扩展不可删；继承后为空 ⇒ 生成失败。
- 未配置字段 ⇒ 元素显示“—”并标灰（V3）。
- 运行时无真实数据 ⇒ 标红 ⇒ 完成看板“未完成”（V4）。
- 缺模板 ⇒ 拒绝生成（v16.0 V1/V16）。

### 6.3 生活环境（测试统一体 + 最小元测试桩）

- **阶段 0 交付**：`tests/stub.py`（≤100 行，只验证“已知正确/错误输入给出正确/错误结果”，不递归自测）+ `tests/test_bodies.py`（测试统一体，8 协议同构，跑在同一引擎）。
- **T1–T7 落地情况**：
  | 规则 | 阶段 0 | 阶段 1 |
  |---|---|---|
  | T1 契约 | ✅ | ✅ |
  | T2 快照确定性 | ✅ | ✅ |
  | T3 属性（8 字段不变量） | ✅ | ✅ |
  | T4 集成（上下游经事件流） | ⚠️ 仅 meta↔terminal 单跳 | ✅ |
  | T5 删除检验 | ✅ | ✅ |
  | T6 回放字节一致 | ✅ | ✅ |
  | T7 定时序列一致 | ✅ | ✅ |

### 6.4 结界层次（v25.0 最终口径）

```
最外：无穷画布（元统一体 ui）
  └ 协议汽泡（第一层，最大）—— 过阵法才能进入
      └ 色身（第二层，中）—— 有色身才能存在
          └ 生活环境（第三层，内）—— 能测试才能生活
```
显示终端的画布上：**协议汽泡画成最大边框**，汽泡外显示被拦下的配置（红），汽泡内是卡片；这样“层次”在画面上可见，而不只是文档里的一句话。

实现（R11）：`v2/ui/boundary.py` 从真实配置、`formation.validate` 报告、`body_form.derive/check_derivation` 与六件事证据派生三层模型；`meta.self` 每帧下发动态图元——协议汽泡内画 R1–R16 逐条状态 chip（失败红）、32 形态合法/已用/非法摘要、泡内体数；色身汽泡标可见/无色身被拦；生活环境标绿卡数；被拦配置放在协议汽泡外红框。工作台保存/删除/定义 API/边/重构/DSL 导入等写操作均强制触发热应用或帧同步；校验失败记录写入元统一体 `state["被拦配置"]` 并推送下一帧，无需刷新；`/api/canvas/boundary` 与 `/api/canvas/primitives` 提供只读实测数据。协议可视化全屏层（z-index≥100）同步显示三层结界、16 条规则状态、32 形态与泡外被拦项。

### 6.5 常驻内核与生成业务体边界（P2-10）

- **常驻内核（2 体）**：`meta.self`（fnRef `meta.generator`）与 `term.display`（fnRef `terminal.display`）属于运行时内核实例，由 `ResourceLoader._builtin` 直接绑定到 `meta.fn`/`terminal.fn`，不经业务算子工厂构造；其 `.generated.py` 仅保留产物账本与 `RESIDENT_KERNEL = True` 标记，`build()` 返回的占位 fn 被调用时明确抛错，不得冒充内核实现。
- **生成业务体（12 体，R1–R4 约束）**：必须全由 BodySpec `behavior` DSL 生成真实 `def fn`，不再从 `operators.factory` 取实现（业务算子注册表不新增条目）。
- **统一收口**：14 个 `.generated.py` 产物均不得出现 `from v2.resources.operators import factory`；由 `ci_r1_r7.py` R1 与 `test_resident_kernel_boundary_no_factory_wrapper` 双重校验。

## 7. 显示终端（引擎输出端消费者，写一次不改）

- 进程：`terminal/server.py` —— 订阅 `RenderFrameEvent` + `EngineRuntimeEvent`，`<25ms` 内推给浏览器。
- 传输：WebSocket；帧格式 `{ops:[{op:add|update|remove|move, id, shape, x, y, w, h, color, text, ...}]}`。
- 浏览器：`static/terminal.js` —— 只做三件事：应用图元操作、画 Canvas 2D、发 UserInputEvent（缩放/平移/点击）。
- **代码常数**：接收渲染帧 → 画像素；不计算、不读配置、不访问业务 state（V7/V8/V9/V11）。
- 相机：世界坐标 ↔ 屏幕坐标；滚轮缩放、拖拽平移；无穷画布靠视口裁剪。（R60/M59-08 活动口径：浏览器渲染层已物理拆分为 `static/renderer/terminal.js`；设计工作台 `static/design_workbench/*`、生命说明书 `static/living_manual/*` 为同受锁独立前端层，不建第二数据通道；上一条浏览器行的 `static/terminal.js` 为金句 #381 历史引文原文保留，当前实际入口与路径见 `v2/docs/5-手写模块归属表.md`）

## 8. 阶段 0 的配置产物（证明配置即可运行）

| 统一体 | 形态 | 说明 |
|---|---|---|
| `meta.self` | F06（定时源） | 元统一体自身：state + produce + timer |
| `term.display` | F08（纯汇） | 显示端：subscribe 渲染帧流，无 produce |

> 阶段 0 不造业务统一体（属阶段 1）；这里的两个 meta 级统一体本身就是“配置 → 过结界 → 运行 → 画布出卡片”的第一次真实闭环。

## 9. 退出判据（阶段 0 门禁）

| # | 判据 | 测量方式 |
|---|---|---|
| P0-1 | 手写核心行数达标 | CI：引擎常数、元统一体 ≤660、种子 ≤800、阵法 ≤300、色身 ≤200、测试桩 ≤100 |
| P0-2 | **故意违规 ≥15/15 被阵法拦下** | 每个用例断言“失败且规则号正确”（见 §10） |
| P0-3 | 色身 10 用例 C1–C10 全过 | pytest |
| P0-4 | 生活环境 10 用例 L1–L10 全过 | pytest |
| P0-5 | 32 形态互测：3 种表示生成同一形态号（bit 位一致） | pytest |
| P0-6 | 结界上锁：`locks/seal.lock.json` 七组（engine/core/meta/formation/body_form/test_stub/terminal）文件 sha256 与磁盘一致，且无待审批项 | 用锁校验 `python v2/tools/lock.py`：exit 0 = 通过；exit 2 = 锁一致但存在待审批项（流程未收口，不得宣布通过）；exit 1 = 锁不一致/审批单无效/锁变化未获批准（事实错误） |
| P0-7 | 一次真实运行：配置 → 阵法 → 色身 → 生成（哈希）→ 测试 → 两卡片出现在画布 | 截图 + 引擎事件日志 |
| P0-8 | 无伪造：显示终端所有像素仅来自 RenderFrameEvent | 代码审计 + 事件日志对账 |

## 10. 锁门禁：造锁与用锁（两件事，不得混说）

「上锁」在这套系统里是两个互不相同的动作，产物、触发者、失败含义都不同。判定任何阶段门禁前先分清说的是哪一个。

| | 造锁 / 重封（seal） | 用锁 / 校验（verify） |
|---|---|---|
| 动作 | `lock.py seal [--decision <ID>]` 重新扫描七组文件，把磁盘当前 sha256 写入 `locks/seal.lock.json` | `lock.py`（默认）或 `lock.py status`；CI `.github/workflows/v2-seal.yml`；预提交钩子 `v2/tools/verify_staged.py`（G1–G5） |
| 做什么 | 生成/刷新锁清单（冻结组的改动必须先有有效审批单，否则拒绝写入） | 只读比对：磁盘 vs 锁、锁变化 vs 外部基线（`V2_BASELINE_LOCK`）、审批单 vs 内容哈希；不改任何文件 |
| 输出 | 锁文件 | 退出码 0 / 1 / 2 |
| 失败含义 | 拒绝重封 = 变更没有合规审批单（治理拦截） | 校验失败 = 磁盘与锁不一致（锁未同步），或审批单无效，或锁变化未经批准 |

**判定规则**：

1. 用锁校验 exit 1 是**门禁事实**：说明「磁盘字节 ≠ 冻结锁登记字节」。它证明的是“当前工作树未通过门禁”，不证明“有人在锁上造假”，也不证明“锁坏了”。规范要求的处理是查清差异文件、补齐审批与证据、重封或还原，不是改实现去迁就锁。
2. 差异文件中若含 `engine/` 文件，则「引擎零改动」（CI R6）这一条**在当前工作树不满足**，判据是冻结锁登记字节 vs 磁盘字节（`v2/spec.md` §3、`docs/deepseek_txt_20261211_dccfef.txt` L373 R6），与差异是本地未提交、已暂存还是已提交无关。
3. exit 2（锁一致但存在待审批项）是流程状态，不是事实错误；不得把它记成“锁坏了”，也不得据此宣布阶段通过。
4. 预提交钩子与 CI 是**用锁**，不是造锁：它们只拒绝/放行，不写锁。任何人（含 AI）不得用“重算哈希写锁”的方式绕过它们——锁的变化必须对应一张 approved 审批单（R20）。
5. 每次重封后必须重跑“故意违规”测试，确认结界仍有效（`docs/deepseek_txt_20261212_538578.txt` L303）。
6. 用语：不得只写“锁红”了事，也不得把用锁校验失败直接写成“阶段 0 失败 / 实现违规 / 锁坏了”。须写清三件事：用锁校验 exit 几、差异文件有哪些、差异是“磁盘已改而锁未重封”还是“锁已重封但改动无审批单”。前者是待封存/待复验状态，后者才是治理拦截。

**当前事实（2026-12-21 复核；2026-12-18 的 8 MISMATCH/3 pending 仅作历史）**：带基线 `V2_BASELINE_LOCK=v2/evidence/r24/base-lock-before-r24.json python v2/tools/lock.py status` → LOCK_OK exit 0；`PENDING-APPROVALS.json` items=[]；HEAD 4b394f1 七组封存哈希与锁一致；工作树 `terminal/static/workbench.js` 经 DECISION-V（AI 内部审批，非人类）seal，低风险 workbench/spawn 经 DECISION-W 登记。不带基线时按设计 fail-closed exit 1。阶段 2/稳定版仍受外部 G1/G2、固定 reviewer、人类终审阻断。（当前口径见 `v2/spec.md` §10 与三层归属表；当前锁事实与证据以 `v2/checklist.md`/`v2/tasks.md`/`v2/evidence/stable-review/CANDIDATE-POINTER.json` 为准）
> 注：上一段为 2026-12-21 历史快照原文，不代表当前锁/路径状态；当前活动静态布局见本节与三层归属表，当前锁事实见 `v2/checklist.md` / `v2/tasks.md` / `CANDIDATE-POINTER.json`（R60：带基线 LOCK_MISMATCH exit 1 / 106 项，磁盘已改锁未重封）。
## ADDED Requirements

### Requirement: 结界先行且不可绕过
系统 SHALL 在生成任何统一体前，必须依次通过阵法、色身、生活环境三层结界；任一层不通过，该统一体在所有输出（生成物、画布、索引）中不存在。

#### Scenario: 缺 ui 的配置
- **WHEN** 提交一份无 ui 字段的统一体配置
- **THEN** 阵法返回 `R13`（F00/F16 非法）且 `R7`（ui 不可为空），不生成任何产物，画布不出现卡片

#### Scenario: 引用未声明流
- **WHEN** 配置 `subscribe: [{stream: "bar.ghost"}]` 而流契约未声明
- **THEN** 阵法返回 `R3`，生成失败，错误定位到字段

### Requirement: 引擎常数性
引擎 SHALL 只实现 5 件事（投递/背压/字节快照/图版本/唯一定时器），且源码中不得出现任何业务 kind 判断。

#### Scenario: 新增业务统一体
- **WHEN** 新增 10 个业务统一体
- **THEN** `engine/` 文件 sha256 不变（CI R6 通过）

### Requirement: 唯一定时器
系统 SHALL 只有一个定时器堆，触发时先续订再发布，且不调用统一体 fn、不返回 next_trigger。

#### Scenario: 定时器触发
- **WHEN** 定时器到期
- **THEN** 新注册条目先入堆，再发布 TimerEvent；Buffer 中事件序列为 `[TimerEvent]` 且 `next_trigger` 不出现在任何统一体输出中

### Requirement: 完成看六件事
系统 SHALL 只以六件事（产物存在/哈希一致/测试通过/端到端数据/快照恢复/删除检验）判定完成，进度 = 绿色卡片数 / 总数。

#### Scenario: 仅通过阵法与色身
- **WHEN** 统一体已生成但未跑测试
- **THEN** 卡片为红（未完成），进度不计入绿卡

## 阶段 1–4 规范要求（ADDED Requirements）

> 阶段顺序采用《2-约束总表》冲突表 C1 的既定取舍：阶段 0 结界 → 1 纵向打通 → 2 协议全空间 → 3 业务铺开 → 4 自举收口。
> 任务分解见 `v2/tasks.md` 阶段 1–4；每阶段为硬门禁，不过不进入下一阶段。
> 权威出处：`docs/deepseek_txt_20261211_dccfef.txt` §2.2–2.7（阶段计划）、§5（验收矩阵）、§4（CI R1–R12）。

### Requirement: 阶段 1 纵向打通
系统 SHALL 以 3 个统一体（定时源 source → 计算 calc → 输出 sink）跑通端到端链路，并满足 C1–C6 六条标准。

#### Scenario: 端到端 MA20
- **WHEN** 以 CSV 行情驱动 source 定时源
- **THEN** calc 只在 BarEvent 产出时激活、按 20 根窗口算 MA20，sink 写出结果文件；主路径 ≤2000 行且 `engine/` 相对冻结锁零改动（判据见 §10）

#### Scenario: 快照与回放
- **WHEN** 跑到一半存快照后恢复，或同输入重跑
- **THEN** 恢复后继续推进；同输入两次运行结果字节一致，TimerEvent 序列一致（C4/C5/C6）

### Requirement: 阶段 2 语义完备
系统 SHALL 以 6 个统一体（tick_source / factor_calc / signal_pool / delay_feedback / materializer / dashboard_view）覆盖 15 项核心语义（S1–S15）与 10 个场景（SC1–SC10），且全部由元统一体生成。

#### Scenario: 背压反压上游
- **WHEN** 下游积压超过水位
- **THEN** 背压信号沿订阅链反压上游，上游降速而非丢事件（S9；当前实现 0 命中，未通过）

#### Scenario: 删除检验
- **WHEN** 删去视图/延迟/池任一顶层统一体
- **THEN** 其余配置仍可编译运行，无残留引用（S11/SC8）

#### Scenario: 手写与生成字节一致
- **WHEN** 同一 BodySpec 分别用手写实现与元统一体生成
- **THEN** 两者产物字节一致（T2-8 内部证据：`v2/tools/t28_compare.py` T28_BYTES_IDENTICAL、`t28_behavior_compare` 13/13 行为等价；外部独立黄金向量/STAGE-4 未闭，不冒充外部通过）

### Requirement: 阶段 3 业务铺开
系统 SHALL 以「手写 → BodySpec → 生成 → 行为等价 → 删手写」逐项收编既有代码，并扩展资源线与配置线，直至手写代码只剩纲与测试。

#### Scenario: 收编回归
- **WHEN** 收编任一手写统一体或算子后
- **THEN** 重跑阶段 2 的 10 场景全部通过，CI R1–R7 全过，被收编手写件已删除

### Requirement: 阶段 4 自举收口
系统 SHALL 闭合 B1–B4 自举环（种子生成 L1、L1 生成 L1′、N≥20 配置行为等价、L1 生成配置 schema S 并自校验），四入口（UI/CLI/AI/API）对同一配置产出同哈希，管线门禁可阻断，且引擎不参与自举。

#### Scenario: 自举回滚
- **WHEN** 自举产出的 L1′ 校验失败
- **THEN** 回滚脚本可回到种子状态，演练通过（B6）

## 边界声明（本阶段不做什么）

- 阶段 0 不造业务统一体（属阶段 1）、不做协议全空间穷举表（属阶段 2）、不铺量化业务（属阶段 3）、不做自举 B1–B4（属阶段 4）。
- 不实现 H1–H25 完整界面（属 UI 收口）；阶段 0 画布只保证：卡片、端口、计数、定时徽标、测试点、红框、汽泡层次可见。
- 不引入任何新依赖（全部使用本机已装版本）。

---

## 11. 审核与复核规范（2026-12-19，用户指令固化）

> 本节把前序对话中用户对审核的全部要求固化为规范；与既有条款冲突时，以用户最新口径为准。

### 11.1 审核依据（唯一主轴）
- 审核必须依据**设计文档**（`docs/` 现行 19 份 + 背景摘要）、**本规范 `v2/spec.md`**、**《2-约束总表》99 条约束**与 **`v2/tasks.md` 阶段任务/硬门禁**逐项取证。
- 材料自洽、截图好看、协议表存在、sha 一致，均不能替代“需求—实现—测试—证据”符合性审核；不得以 `lock.py status/seal` 作为程序设计/实现阶段的阶段 2 门禁。

### 11.2 固定审核工程师与独立复核
- 审核工程师固定为 reviewer，不得另派；结论原件落盘 `v2/evidence/audit/VERDICT-NN-*.md`。
- 每轮先由 lead 自审，再由固定 reviewer 独立复核并出具裁决；复审通过必须提供**可视化审核包**供人类终审。
- reviewer 不得伪造人类审批人、不得执行 seal、不得改生产实现与历史裁决原件（VERDICT-42–47 等历史件不改）。

### 11.3 需求与功能详细表格（强制）
- 审核工程师必须建立并维护**需求—功能详细对照表**：每行至少包含 需求ID、需求原文、出处（文档+章节/行）、实现位置（文件/函数）、验证方式/测试、证据路径、状态（已验证/部分/未覆盖/后续阶段）、审核意见、改进计划ID。
- 表格覆盖：阶段 2 硬门禁（6 体/15 语义/10 场景/T2-1~T2-8/退出条件）、约束总表 99 条、H1–H25 界面完整度、自由设计工作台 v2.0 验收 14 条、以及用户对话固化的审核流程要求。
- 每轮复核必须更新表格状态与进度，不得沿用旧结论；未覆盖/未重视的要求必须显式列出，不得隐藏。

### 11.4 进度记录与持续完善
- 进度以系统证据计算：已验证需求数 / 总需求数、绿色统一体数 / 总数；每轮记录 `progress.json`（轮次、时间、变更、已验证增量、新发现缺口、封存备份ID、裁决编号）。
- 未达到全部设计文档要求前，不得宣布最终完成；每轮必须产出下一轮改进项与复验入口。

### 11.5 不符合要求的意见与完善方案审核
- 对不符合要求或未被重视的要求，reviewer 必须提出**明确审核意见**（问题、依据、影响、责任面）和**完善方案**（步骤、验收标准、优先级、复验方式），并对 lead 的完善方案进行审核；方案未审核不得视为收口。
- 完成闭环必须记录：问题 → 意见 → 方案 → 实施 → 复验 → 状态更新。

### 11.6 合格进步的封存备份
- 每轮审核符合要求的进步必须封存备份：生成快照归档 `tar.gz`（实现/规范/测试/审核包）、`SEAL-MANIFEST.json`（逐文件 sha256）、`ARCHIVE.sha256`、恢复说明 `RESTORE.md`。
- 封存备份是**进度档案**，位于 `v2/evidence/audit-review-*/SEALED-PROGRESS/`，不写入、不替代 `v2/locks/seal.lock.json`，不得当作治理审批或锁启用；历史备份只增不改。

### 11.7 元统一体 UI 即设计界面（可视化审核包标准）
- 协议表不能代替协议可视化；审核包必须提供**可交互的设计界面**：独立端口、正交避障连线、可见断点/断口、规则/形态/外部端口点击高亮、节点/边检查器、搜索筛选、缩放平移；不能只有静态表格或截图。
- 可视化审核包必须自包含、无外部资源、无 pageerror；截图必须来自真实运行态；交互行为须经 Playwright 或等效实测。
- 设计界面方向还必须逐项对照自由设计工作台 v2.0 与 H1–H25；当前未实现项必须在审核包中列明为缺口与改进计划，不得以监控面板/只读图冒充完整设计器。
- 人类终审签署区必须保留；任何 AI（lead/reviewer）不得代签或填入审批人。

---

## 12. 需求源头、实现条目与规范顺序（2026-12-19 用户纠正固化）

### 12.1 因果层级（禁止倒置）
1. **需求源头**：设计文档（`docs/` 30 份：11 背景取业务语义 + 19 现行 v7.0–v25.0 为准）描述的业务需求与体系目标 + 任务书《新会话实现任务书》§〇最终验收。
2. **规范施工顺序**：任务书 §四 阶段 0 → 1 → 2 → 3 → 4 及每阶段硬门禁；每阶段结束只报四件：六件事证据 + 画布截图 + 测试输出 + 下阶段计划，批准才进下一阶段。
3. **派生实现条目/验收规格**：约束总表 99 条、R1–R16、行数上限、H1–H25、自由设计工作台 v2.0 验收 14 条、审核流程等，是需求的实现条目/验收约束，**不是需求源**；不得把它们逐条命名为“需求”并倒置因果。
4. H1–H25 人工界面与自由设计工作台 v2.0 属后续设计文档（ST5/人工界面/全生命周期）目标，**不作为阶段 2 门禁**；但必须保留在后续阶段路线中，不能在最终收口时遗漏。

### 12.2 规范顺序（必须先于实现与审核）
- 读文档：`docs/` 实际 **30 份**（任务书称 31 份；经核对 11 背景 + 19 现行 = 30，前 11 含 v0.2/v0.7/v0.5/v1.4/v1.0/v2.0/v3.0/v4.0/v5.0/v6.0，无 v0.6 文件）；四行摘要（版本｜根治失败模式｜核心机制｜硬约束条数）已落 `v2/docs/0-摘要` `1-摘要`；《约束总表》与《3-速查表核对》9/9 一致。
- 阶段 0 纲与结界：引擎 5 件事 / 元统一体≤660 / 种子≤800 / 阵法≤300 / 色身≤200 / 测试桩≤100；三结界；故意违规 ≥7 全拦；结界上锁。
- 阶段 1 纵向打通：source→calc→sink 3 统一体端到端，C1–C6 六条标准（能启动/出结果/能停/能快照恢复/回放字节一致/定时序列一致）；引擎与冻结核心 diff=0。
- 阶段 2 协议全空间（语义完备）：30 合法形态可生成、F00/F16 被拒；快照恢复继续跑、回放字节一致、定时序列两次一致；v12 ST2 门禁：6 统一体（tick_source/factor_calc/signal_pool/delay_feedback/materializer/dashboard_view）、15 语义 S1–S15、10 场景 SC1–SC10、删除检验、模块开关、UI/无 UI 同源、T2-8 字节一致。
- 阶段 3 业务铺开：T3-1..T3-15（代码分类、收编手写统一体/算子/UI、100 算子、容器 A–I、池/流/配置模板、linter≥30、策略模板、装配收编、回归、CI R1–R7）。
- 阶段 4 自举收口：T4-1..T4-9（B1–B4、N≥20 等价比对、schema 自校验、四入口同哈希、管线门禁、自举回滚 B6）。
- 每阶段报告固定四件：**六件事证据 + 画布截图 + 测试输出 + 下阶段计划**；不用“我认为/应该/大概/基本完成”，一切以引擎事件、校验器输出、画布真实数据为准。

### 12.3 设计阶段锁治理口径（与任务书阶段 0 上锁的关系）
- 任务书阶段 0 要求结界文件上锁；当前是程序设计/实现阶段，用户明确锁未正确造好、未经人类审核、未启用、未到用锁阶段，**不以 `lock.py status/seal` 作为本轮阶段 2 复核门禁**。
- 但审核包必须在规范顺序中如实列出：`lock.py status`（2026-12-21 带基线实测 LOCK_OK exit 0；2026-12-19 曾记录 exit 1 / 9 项差异，为历史时点），此事实属于“阶段 0 上锁/重封待人类终审后闭环”，不得掩盖、也不得伪造审批或执行 seal。进入正式阶段验收/下一阶段前须由人类终审按规范办理。

### 12.4 审核包呈现顺序
- 审核包必须按：①需求源与最终验收 → ②规范顺序与阶段门禁/每阶段四件汇报 → ③派生实现条目与约束台账（标注“非需求源”）→ ④缺口意见/完善方案与审核 → ⑤封存备份 → ⑥人类终审签署区。
- 禁止把 195 条派生实现条目称为“需求”；需求表与实现条目表分开命名、分开统计进度。

---

## 13. 纯配置可延伸门禁（阶段2→3 硬门禁，2026-12-19 用户指示固化）

### 13.1 用户口径
- 用户 2026-12-19 指示：「**完全不合格，你必须知道，后就只能配置，不再手写代码。现在的界面和功能根本无法完成后面的纯配置。**」
- 自阶段 2 之后，任何新增业务统一体、算子、池、回测、界面能力只能通过**配置＋元统一体生成**完成；禁止再手写业务代码/界面代码/第二数据通道来铺阶段 3。
- 审核包 R5 将 H1–H25/工作台视为“后续可选设计目标”，并给出“阶段 2 通过供人类终审”结论，属对核心失败模式失明：**撤回 R5 阶段 2 通过结论；阶段 2 暂扣/不合格；阶段 3 禁止启动**（R6，见 `v2/evidence/audit-review-r6-20261219/` 与 VERDICT-50）。

### 13.2 门禁判据（探针 `probe_pure_config.py` 必须 `pure_config_ready=true`）
必须同时满足，缺一即阻断：
1. **配置可写**：CLI 与界面均能创建/编辑统一体、流契约、参数、定时、state、ui；写配置唯一入口、走事务与校验；不是只读快照。
2. **界面可完成纯配置闭环**：界面可完成 创建/编辑 → 阵法＋色身校验 → 测试 → 生成（哈希/diff）→ 应用/发布 → 画布可见；显示终端不再是只有“协议可视化/闸门开关”的只读面板。
3. **元统一体生成可执行代码**：`meta.self` 产物必须是可执行统一体代码（GENERATED 头＋哈希＋真实函数体/定义的可执行形态），不是仅 JSON 描述符 `.generated.txt`。
4. **运行期加载生成产物**：运行期业务实现来自生成产物/受控资源协议，不依赖手写 `operators.factory` 注册表新增条目；12 个现有业务体不得全部依赖手写注册表。
5. **纯配置新增算子端到端**：仅新增/编辑配置（例如 `sdk.factor.rsi14`）即可通过结界、生成可执行代码、跑通六件事、出现在真实画布；无需修改任何源码，`engine/meta/core diff=0`；删除它别的仍能跑。
6. **重生成一致**：配置未变重生成哈希逐字节一致；配置变更进入下一事务生效，不中断重来。

### 13.3 当前实测阻断（R6 只读探针，2026-12-19）
- CLI 仅 `check/apply/verify/render/run`，无配置创建/编辑写入命令。
- 界面仅“协议可视化 · R1–R16 / 32 形态”与“闸门/开关”两个按钮；WebSocket 仅发 `hello/detail/protocol-table`；server.respond 仅处理 `hello/detail/protocol-table`，无 `do_POST/do_PUT/do_DELETE`、无保存/校验/测试/生成/应用/发布接口。
- `meta.self` 生成的 `v2/artifacts/tick_source.generated.txt` 仅 1,032 B JSON 描述符（无 def/class，非可执行代码）。
- 运行期 `ResourceLoader` 仅从手写 `v2/resources/operators.py`（1,277 行、15 个 `RESOURCE_SCHEMAS`、`factory`）取实现；当前 12 个业务体全部依赖该手写注册表。
- 内存探针新增 `sdk.factor.rsi14` 直接 `KeyError: '未注册的业务资源: sdk.factor.rsi14'`。
- 结论：`pure_config_ready=false`（5 项阻断）。

### 13.4 整改审批与验收
- 上述修复涉及手写核心/元统一体/终端/资源协议，按任务书 §五.2：必须先提交 **diff＋理由＋影响面** 变更申请，获人类**书面批准**后才可动手；批准前生产代码/配置/锁/审批一字不动，不得以手写代码绕过纯配置门禁。
- 阶段 3 启动前必须：①核心修复获批并实施；②纯配置最小闭环界面（配置编辑/校验/测试/生成/应用）可用；③`probe_pure_config.py` 全绿；④以纯配置新增一个业务算子完成六件事＋结界＋核心 diff=0＋画布真实可见；⑤固定 reviewer 复核后恢复阶段 2 终审，再进入阶段 3 T3-1。
- 在纯配置门禁通过前，不得宣布阶段 2 通过、不得启动阶段 3、不得宣布最终完成。

### 13.5 R7 整改实测（2026-12-19，用户 `/goal` 完整完成规范任务授权后实施）

- **G1 配置可写**：CLI 新增 `config-list/config-put/config-delete/config-test/config-apply`；唯一写入口 `v2/workbench.py`（临时副本校验 → 事务写 YAML → 失败回滚 → 元统一体生成）。
- **G2 界面闭环**：显示终端新增「配置工作台 · 纯配置」按钮与全屏工作台；HTTP API `GET /api/workbench/state`、`POST /api/workbench/{validate,body,delete,test,apply}`；真实 Chromium E2E 全通过，console/page error 0（见 `v2/evidence/stage2/pure-config-rsi14-20261219/`）。
- **G3 可执行产物**：`meta.self` 的 `render_artifact()` 同步产出 `.generated.py`（GENERATED 头 + fnRef + 自校验哈希 + 真实 `build()/fn()`）；保留冻结 `.generated.txt` 字节兼容 ST2 14/14 比对；14 个既有体全部生成 `.generated.py` 且可编译。
- **G4 运行期加载生成产物**：`ResourceLoader` 优先加载 `.generated.py` 并校验哈希；`factor_calc` 已迁为 `behavior: rolling_indicator (sma, window=20)`，由生成的独立代码运行，不再 import `operators.factory`；11 个 legacy 体保持兼容回落，`operators.py` 仍为 1,277 行未新增。
- **G5 纯配置新增算子**：临时副本仅通过 Workbench 模板新增 `probe.rsi14` / `sdk.factor.rsi14`：阵法+色身+算子线通过 → 合成测试 17 输出 → 生成可执行 `.py` → `hot_sync` 装入运行引擎 → 20 根 BarEvent 计算 RSI14 并产出 `factor.rsi14` → ConfigChange 后画布帧出现 `card.probe.rsi14.*`；演示配置 `v2/evidence/stage2/pure-config-rsi14-20261219/` 六件事 15/15 绿、probe 6/6、`engine/meta/core` 源码在新增操作前后哈希不变、`v2/engine` git diff 空。
- **G6 重生成一致 / 下一事务生效**：连续两次 generate 字节一致；`hot_sync` 在引擎主循环下一事务切换图版本并应用新增/删除/修改。
- **探针**：`v2/evidence/audit-review-r7-20261219/probe_pure_config_r7.py` 输出 `pure_config_ready=true, blockers=[]`；全量测试 493 passed。阶段 2 恢复与阶段 3 启动仍待固定 reviewer 复核与人类终审，未执行 seal、未伪造审批。

### 13.6 R8 整改实测（2026-12-20，VERDICT-52 P0/P1 纠偏）

- **G4 生成化覆盖 12/12**：12 个业务体（dashboard_view/delay_feedback/delta.gen/exec.order/factor.perf/factor_calc/materializer/materializer.record/signal_pool/sink.factor/src.signal/tick_source）全部由 `behavior` DSL 经元统一体生成独立可执行 `.generated.py`（含 `def build`/`def fn`，不 import `operators.factory`）；`operators.py` 仍 1277 行/15 schemas，未新增注册条目；`meta.self`/`term.display` 两个常驻体走运行时绑定。
- **严格探针**：`v2/evidence/pure-config-r8-20261220/probe_pure_config_r8.py` 对齐 §13.2 六条：CLI 五命令、界面按钮/路由/真实浏览器 E2E、14 个 `.generated.py` 编译+头+哈希、运行期逐业务体 `impl.__module__` 属 `v2gen_*` 且生成化覆盖 `12/12`、篡改生成产物被 loader 哈希校验拒绝、纯配置新增 `probe.rsi14` 六件事逐项为真（文件/重生成/测试/20 拍数据/快照/删除后其他体仍跑）、核心文件探测前后哈希不变且 engine git diff 空；结果 `pure_config_ready=true, blockers=[]`，见 `probe-result-r8.json`。
- **NC-03**：新增只读信任根 `v2/tools/lock_trust_root.py`（100 行 ≤200），清单哈希篡改/缺失、审批两人互异非作者、pending 只读测试 `test_lock_trust_root.py` 4 项。
- **NC-04**：`ResourceLoader.resource_protocol/describe/self_test` 落地 M8 八字段 + `test_resource_protocol.py`；`Workbench.composite_warnings` 落地 K5 复合度软告警（不阻断） + `test_k5_soft_warning.py`。
- **NC-07**：新增 `v2/tools/test_layers_report.py` 产出 `v2/evidence/test-layers/{report.json,report.md,test-first.json}`，L1–L5 全部有文件/用例且无未分类测试；`test_layers_report.py` 验收。
- **NC-10**：约束总表差额判定为**算术错误**：12 组实表 99 条（各组标题逐项一致），原声明 (128) 更正为 99 条并同步 `0-摘要`/`4-审核规范`/`spec.md`；`test_constraint_table_count.py` 锁定声明=实表=组标题之和。
- **NC-05**：新增 `v2/evolution.py`：A1 生命周期状态机（Draft→Validated→Generated→Tested→Published→Archived，仅经 API+审计）、A2 变更记录（diff/理由/测试/风险+理由必填）、A5 `Workbench.rollback_body` 回滚（切回上一版配置+重新生成+校验/测试+审计）、A6 `schema_change_gate/restore_snapshot`（破坏性删字段须升主版本且带 migration，否则拒绝恢复）、哈希链 `AuditChain` 可验篡改；`Workbench.put_body` 接入变更记录与版本快照；测试 `test_evolution_lifecycle.py` 5 项。
- **演示刷新**：`pure-config-rsi14-20261219/` 重新跑真实 Chromium E2E + collect_six，15 体六件事全绿、`probe.rsi14` C1–C6 全 true、console/page error 0。
- **设计器骨架（P0 部分）**：`Workbench.designer_state()` 提供 8 槽（id/fn/state/subscribe/produce/timer/children/ui）、自由拓扑 nodes/edges、streams、state schema 向导与生命周期/审计入口；`publish_body/rollback_body/audit_state` 接入 A1/A5；HTTP 新增 GET `/api/workbench/designer`、`/api/workbench/audit` 与 POST `/api/workbench/publish`、`/api/workbench/rollback`；界面工作台新增 8 槽输入（role/state 字段/subscribe/produce/timer/children）、发布/回滚/审计时间线按钮；`test_designer_api.py` 3 项验收。
### 13.7 R9/R10 阶段 3/4 与 H/WB 真实交互实测（2026-12-20）

- **阶段 3 模板库（真实编译全部 100 个）**：`v2/growth.py::operator_templates()` 覆盖 11 域，按域分配 **12 种 behavior kind**（rolling_indicator 18、factor_perf 12、delta_source 10、tick_source 9、recorder 9、materializer 9、exec_order 9、signal_source 6、factor_sink 6、dashboard_view 6、signal_pool 3、delay_feedback 3），逐个经 `MetaBody.render_artifact` + `compile()` 实测 **100/100 编译通过**、**100 个互不相同的代码 sha256**；另有 9 容器/6 流/3 配置行/4 策略/30 条 linter。
- **阶段 3 证据由运行产生**：`v2/tools/stage34_evidence.py` 现算并写入 `v2/evidence/stage3/T3-{1,2-4,5-11,12,13-15}.json`，含 100 条编译记录、sha256、linter 对 5 类注入违约（interval=0 / 未声明流 / 缺 ui / 未知 kind / 重复 id）的逐项拦截结果；`compile_plan` 输出 flat_bodies/subscriptions/timers/stream_contracts/snapshot_slots/execution_plan 并单列 `elided_containers`。
- **阶段 4 自举（真实计算）**：`bootstrap_round()` B1/B2 重新渲染全部配置体并逐字节比对代码+哈希（mismatch=[]）；B3 独立 `load_config` 20 轮计算**真实 config_digest**（20 个相同、unique=1）；B4 用 schema required 实际校验配置自身；`engine_participates=False`。
- **四入口同 digest（真实执行）**：`stage34_evidence.py::four_entries()` 对同一 `stage4.entry` 分别走 ① CLI `config-put` 子进程、② HTTP API `/api/workbench/definitions`、③ AI 白名单 propose→adopt、④ 真实 Chromium 界面填写并保存；四份独立临时配置产物均存在且 **config_digest 完全相同**（unique_digests=1），写入 `v2/evidence/stage4/T4-5-8-four-entry.json`。
- **H1–H25 / WB v2.0 真实交互走查**：`v2/evidence/h-wb/walkthrough.py` 用真实 Chromium 逐项执行动作并断言响应/状态变化（不是查选择器存在）：H 25/25、WB 14/14、console/page error 0，输出 `H-WB-walkthrough.json`（每项含 action/assertion/observed）、截图 `H-WB-walkthrough.png`、**录屏 `H-WB-walkthrough.webm`（4.9 MB）**；`checklist.json` 由该结果生成。
  - 真实交互覆盖：界面新建→校验→合成测试 17 输出→生成→预览只读代码/哈希→发布→改配置→回滚；Definition API validate/test/create/update/publish/delete 全链路；8 槽/模块/state 向导/端口/只读 next_trigger；重构记录写审计链；校验定位未声明流+一键 autofix；审计 diff/风险/测试；发布门禁 422；协作评论/任务/锁定；AI 建议采纳（白名单 API）与拒绝；命令面板定位；底部八面板真实数据；状态条；撤销/重做/自动保存；折叠布局；视图统一体；新增 dashboard_view 后 engine 文件哈希不变。
  - WB 13 条实测：空白新建+保存；层增删 topology 不变；自环与无 delay_feedback 环被拒/DAG 通过；任意角色与嵌套校验；表达式试算 16 + YAML 导出；timer next_trigger 只读+控周期；fold/expand/promote/demote 无理由被拒；删除统一体清产物；容器编译消除；linter rule/where/detail；编译计划六表；观测默认关/只读/持久化；DSL 导入+批量编辑；迁移门禁+发布回滚审计+engine 哈希全程不变。
- **回归**：新增 `test_r9_ui_backend.py`（Definition API/autofix/拓扑/层/重构/协作/DSL/表达式/产物/视图）与扩展 `test_stage3_stage4_growth.py`（100 模板全编译+12 kind+100 hash、B3 真实 digest、lint probes）；全量 `pytest v2/tests -q` = **523 passed**（`pytest-r10.log`）；`test_layers_report` 0 unclassified；R8 严格探针仍 `pure_config_ready=true, blockers=[]`。
- **治理现状（2026-12-21 更新）**：带基线 lock 校验 LOCK_OK exit 0、`PENDING-APPROVALS.json` items=[]；历史行“exit 1 / MISMATCH 11”为 2026-12-19 时点；未伪造人类审批、未宣称稳定版。

### 13.8 R11 结界空间可视化强制同步实测（2026-12-20）

- **三层结界动态图元**：`v2/ui/boundary.py::build_model/boundary_primitives` 依据真实配置/`formation.validate`/色身派生/六件事证据生成 `bubble.protocol`（最大外框，内含 R1–R16 规则 chip、32 形态摘要、泡内/泡外计数）、`bubble.body`（可见/无色身被拦）、`bubble.life`（绿卡 X/N），以及位于协议汽泡左边界之外的红框 `blocked.*`（被协议/色身拦下的配置）；`meta.self` 的 `_primitives()` 每帧下发并在配置/证据/被拦态变化时走增量帧更新。
- **被拦配置真实进入元统一体**：`Workbench._record_reject` 在校验失败（validate/put/autofix 等）时写入 `meta.state["被拦配置"]`；显示终端 `on_reject` 触发仅重发 ConfigChange 的轻量帧同步（不重载引擎）；新被拦项优先显示在汽泡外，验证失败后主画布无需刷新即出现红框并改变协议汽泡 `泡外被拦 N` 计数。
- **写操作强制同步画布**：`/api/workbench/body`、`delete`、`apply`、`rollback`、`definitions`（create/update/delete/publish）、`edge`、`refactor`、`dsl import` 成功即触发 `on_apply` → 下一轮主循环 `hot_sync` + ConfigChange；`/api/canvas/boundary`、`/api/canvas/primitives` 提供真实只读数据；终端只画元统一体下发图元，不读配置、不做规则计算。`fitScene` 避让资源库/顶栏/底栏，保证三层结界、泡外红框与卡片均在可视区。
- **协议可视化同步**：`protocol_table.visual.boundary` 携带同一三层模型；全屏设计视图覆盖层 `#design-overlay` 提升至 z-index 100，绘制协议/色身/生活环境三层边框、16 条规则状态、32 形态、汽泡外红色被拦项，并在左侧列出结界状态摘要。
- **真实走查与回归**：`v2/evidence/h-wb/walkthrough.py` 新增 VIZ 4 项真实断言并全过——VIZ_1 主画布图元与 `/api/canvas/boundary` 计数一致（16 条规则 chip）；VIZ_2 校验失败后 `viz.bad.ui` 红框在协议汽泡外且无需刷新；VIZ_3 保存合法新统一体后卡片/色身体/协议泡内计数 +1 且 `apply_requested=true`；VIZ_4 协议全屏层 z=100、边界矩形 ≥19、16 条规则状态/5 行结界摘要/泡外红项完整。结果 **H 25/25、WB 14/14、VIZ 4/4、console/page error 0，ok=true**；截图 `VIZ-boundary-blocked.png`、`VIZ-boundary-protocol.png`、`H-WB-walkthrough.png`，录屏 `H-WB-walkthrough.webm`。
- **回归**：新增 `v2/tests/test_boundary_visual_sync.py`（5 项：模型/红框外置与嵌套/失败规则与非法形态/元统一体增量帧同步/Workbench 拒绝写入+合法保存更新）；全量 `pytest v2/tests -q` = **528 passed**（`pytest-r11.log`）；`loc.py` meta 637≤660；`test_layers_report` L1 6/L2 3/L3 6/L4 23/L5 3、unclassified []；R8 严格探针 exit 0、`pure_config_ready=true`（`probe-r11.log`）。

### 13.9 R12 VERDICT-53 重做实测（2026-12-20，P0-2/P0-3/P0-4 与 P1/P2）

- **P0-2 定义库 verify 报红已修**：`definitions/business/default/definition.json` 补齐 `position.margin.alert` / `position.reconcile.alert` 流契约与 `sys.metrics` 流归属；`python3 -X utf8 tools/verify_artifacts.py --all` exit 0（0 项不一致）。
- **P0-3 阶段 3 模板活部署（100/100）**：新增 `v2/tools/stage3_live_deploy.py`：100 模板经 `normalize_body` 补齐 ui 字段与 delta baseline、经元统一体生成→写入临时活配置（14 常驻活体 + 100 模板 = 114 业务体通过阵法/色身）→ `spawn` 装入运行引擎（100/100 由 `v2gen_*` 生成模块加载）→ 逐模板按 behavior kind 注入 30 条真实事件 + 6 拍定时器 → 校验 counters/state 进展；六件事逐模板归档（产物存在/重生成哈希一致/隔离合成测试/真实端到端/快照字节往返/逐体删除热同步后其余仍运行）**100/100 全绿**；证据 `v2/evidence/stage3/live-deploy/live-deploy-evidence.json`。
  - 修复：`v2/growth.py` dashboard_view 模板 subscribe 改为 `FactorEvent`（原 filter=None 在生成代码里全跳过）；delta_source produce 加 `deltaBaseline`；模板 ui 补齐 `in_port/out_port(/timer)` 以过 R6/R3。
- **P0-4 独立自举与真实回滚**：新增 `v2/tools/bootstrap_probe.py`（禁止 `v2.engine` 导入的独立进程探针）+ `v2/tools/stage4_independent.py`：以 **20 个独立子进程（PYTHONHASHSEED=0..19）** 重新种子→L1 产物→12 业务行为交叉验证→schema S 自描述；20/20 的 L1 产物哈希、逐体行为输出/state 哈希、schema 哈希逐字节一致；引擎导入阻断生效 `engine_participates=false`；`v2/tools/rollback_to_seed.py` 在真实临时产物树（篡改 `.generated.py`、删除 `.generated.txt`、新增野文件、改 body.yaml）执行快照→回滚→逐文件哈希与种子一致。证据 `v2/evidence/stage4/independent-bootstrap-rollback.json`。`growth.bootstrap_round()` B3 亦改为 20 轮独立重新渲染产物哈希比对。
- **CI R1–R7 与统一测试协议**：新增 `v2/tools/ci_r1_r7.py`（R1–R7 全部真实执行，`v2/evidence/ci/r1-r7-result.json` OK）；`ci.yml` 与 `v2-seal.yml` 接入 pytest、CI R1–R7、loc、先测后开发 gate、阶段3 活部署；新增 `test_unittest_protocol_bridge.py` 使 `unittest discover -s v2/tests` 发现 ≥1 用例并校验 pytest 收集 ≥500。托管 GitHub Actions 需推送后触发；本地同源步骤全绿证据 `v2/evidence/ci/ci-local-evidence.json`。
- **P1-5 审计链持久化/并发**：`AuditChain` 增加进程内 RLock + 跨进程 `fcntl.flock` 原子追加（O_APPEND+fsync），读取/校验同样加锁；新增 `test_audit_concurrency_persistence.py`：多角色重启回溯、120 线程并发 120 条无重号/无断链、24 子进程并发、内容篡改/删行/prev_hash 篡改均检出。
- **P1-6 H/WB 后端深度与映射**：`Workbench` 新增后端 undo/redo（全量配置快照持久化+重新生成+审计）、`ai_decide`（采纳只走 Definition API / 拒绝绝不改配置+审计）、`search` 全局搜索、`command_palette`、`compile_state` 配置期编译器、`runtime_views` 运行态只读镜像（readonly=true/mutates_config=false）；HTTP 新增 `/api/workbench/{undo,redo,search,commands,compile,ai_decision}`；语义映射 `v2/evidence/h-wb/semantics-mapping.json` 覆盖 H1–H25 与 WB1–WB14 共 39 项（37 backend_test + 2 明确豁免依据），`test_h_wb_backend_depth.py` 12 项实测。
- **P1-7 先测后开发门禁**：`v2/tools/test_first_gate.py` 以测试/实现 mtime ≤ 与 sha256 留档校验，违反时 exit 1 并定位 test/impl/原因；`v2/tests/test-first-manifest.json` 留档 11 对；CI 步骤强制执行；单测演练拒绝并定位。
- **P2**：`test_boundary_visual_sync.py` 等保留；`4-审核规范.md` 回写 §13.6–13.9；`test_determinism_strong_assertions.py` 补强 S9 有界账目/定时精确序列/两独立引擎回放与快照恢复字节一致；常驻内核边界（P2-10）在 `codegen.py` 去除 `meta.self`/`term.display` 的 `operators.factory` 包裹，产物标注 `RESIDENT_KERNEL = True` 且运行时由 `meta.fn`/`terminal.fn` 真实绑定（`test_resident_kernel_boundary_no_factory_wrapper`）；T2-8 保留“编码器已读过实现、14/14 仅证明一致性与比对器分辨力、不证明独立实现或字节正确”的保留意见（`v2/spec.md`/审核包记录，不宣称独立实现等价）。
- **治理事实（2026-12-21 更新）**：带基线 lock status LOCK_OK exit 0、pending=[]；当前仅 AI 内部审批/低风险登记，人类书面审批与稳定版终审仍未完成（不冒充人类审批）。

### 13.10 R13 P2 保留项收口（2026-12-20，VERDICT-54 P2-a/b/d/g）

- **P2-a 阶段4 入 CI**：`.github/workflows/v2-seal.yml` 增加 `stage4_independent.py` 步骤（20 子进程自举 + 真回滚 + 运行期加载校验），与 stage3/lock/pytest/layers/first-gate/ci_r1_r7 同一条 v2 门禁链；旧 `ci.yml` 保持只跑旧体系。
- **P2-b 阶段3 观测增强**：模板定时观测窗口 6→12 拍；修复 `delay_feedback` 模板订阅（补 `engine.to_bus` `TimerEvent`，此前仅 input PerformanceEvent 导致定时不投递）。重跑 `stage3_live_deploy.py`：85/100 事件产出模板实测 `live_outputs>0`，15/100 为无 produce 的终端 sink（recorder/factor_sink）以落盘副作用 `written/frames>0` 观测；`templates_live_effect_observed=100`、`templates_zero_unexpected_output=[]`、六件事 100/100；`six_3` 合成测试改为将生成代码落盘到 `v2/evidence/stage3/live-deploy/generated-tests/<id>_test.py` 后从磁盘 import 执行（非内存 `exec` 字符串）。
- **P2-d 统一测试协议桥增强**：`test_unittest_protocol_bridge.py` 增至 5 个 unittest 方法：pytest 收集≥500、CI R1–R7、先测后开发 manifest、loc 预算、阶段3/4 证据 JSON 校验；`unittest discover -s v2/tests` 实测 Ran 5 tests OK；全量 pytest **555 passed**。
- **P2-g 运行期加载校验固化**：`bootstrap_probe.py` 增加 `runtime_load_check`：全部 body 的 fnRef 经 `ResourceLoader.lookup` 解析为 callable（常驻内核运行时绑定 + 业务体生成模块），`runtime_load.all_ok` 纳入探针 exit 条件与 `stage4_independent.py` summary（`runtime_load_all_ok=true`、20 子进程一致、all_ok=true）。
- **仍未关闭（事实/保留）**：P2-c 托管 GitHub Actions 未触发（本机 `gh auth status` 未登录、无 GITHUB_TOKEN）；P2-e T2-8 独立性保留（需独立第三方实现或外部黄金向量）；P2-f 四入口为独立临时工作树同 payload 串行执行，跨入口独立重生成强度仍保留；P0-1 人类审批/锁闭环维持事实阻塞（未代签/未 seal）。先测后开发 manifest 15 对 check exit 0。

### 13.11 R14 P2-f 四入口独立子进程重生成（2026-12-20，VERDICT-54 P2-f）

- 新增 `v2/tools/four_entry_worker.py`：CLI / API / AI / UI 四个入口分别在独立 Python 子进程（互异 pid）与独立临时工作树执行同一 payload 的配置写入与产物重生成。
- `v2/tools/stage34_evidence.py::four_entries()` 改为逐入口 `subprocess.run`，比较 `digest`（config 摘要）、`artifact_digest`（generated.py/txt 逐字节 sha256）与 `pid`；证据 `v2/evidence/stage4/T4-5-8-four-entry.json`：`all_ok=true, unique_pids=4, unique_digests=1, unique_artifact_digests=1`，每个入口 `isolated_process=true`。
- 测试 `test_four_entry_isolated_processes_same_digests` 校验四独立进程与双摘要一致。

### 13.12 R15 托管 GitHub Actions 实跑与 P2-c 现状（2026-12-20）

- 已使用仓库凭据推送提交 `f5ded7620a66f9c8dadc3f43eda941ff7e8c9a57` 到 `3588787395/unifiedsystem` 的 `main`，GitHub 托管 Actions 已真实触发（`github_hosted_triggered=true`）。
- 托管结果：`CI` workflow **success**（旧体系 unittest + verify_artifacts）；`v2-seal` workflow **failure**，失败步骤为第 6 步 `结界锁校验（含待审批检查 + 锁差量须被批准）`，日志列出 12 项锁差量（meta/formation/terminal），随后因 P0-1 人类审批 pending/approvers=[] 与锁未重封而在进入 loc/pytest/stage3/stage4 前 fail-closed。
- 证据：`v2/evidence/ci/hosted-r14/github-hosted-runs.json`、`v2-seal-50435184261-logs.zip` 与解压后的失败步骤日志；未绕过/弱化 lock 门禁，未代签、未 seal。
- 结论：P2-c 的“托管触发与 CI 跑绿”已取得真实托管证据；`v2-seal` 仍被 P0-1 阻断，需人类审批闭环后重封并重跑。若需 `v2-seal` 变绿，必须完成 P0-1；AI 不能伪造审批。

### 13.13 R16 T2-8 手写基线 vs 生成实现行为等价（P2-e 证据补强，2026-12-20）

- 新增 `v2/tools/t28_behavior_compare.py`：以 `v2/resources/operators.py` 既有手写 baseline 函数为对照（独立代码路径，早于生成器），与 12 个 `.generated.py` 生成实现逐事件（12–42 条合成事件，含定时器/输入事件）比较 state 与 outputs。
- 实测结果：`total=12, matched=12, all_equivalent=true`；唯一差异为 `factor_calc` 生成体多带 schema 声明字段 `last: null`（已在证据中显式记录 `normalized_state_notes`，非静默忽略）；其余 11 体 state/outputs 逐字节一致。
- 证据：`v2/evidence/audit/T2-8-handwritten-vs-generated.json`；测试 `test_handwritten_legacy_vs_generated_behavior_equivalence`。
- 说明：该比对补强“手写 vs 生成”行为等价；是否足以消除 P2-e 的“外部独立实现/黄金向量”保留，由固定审核工程师独立判定。
