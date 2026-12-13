# 统一体系统 v2 · 阶段 0 设计方案（纲与结界）

> 状态：**待审批**。批准前 `v2/` 下不出现任何实现代码。
> 依据：`docs/` 30 份文档（19 份现行 v7.0–v25.0 为架构唯一依据）+ 任务书 §四 阶段 0。
> 裁决结果见《2-约束总表》冲突表 C1–C9。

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
| 语言 | **Python 3.11.7**（`D:\Python\python.exe`） | 本机已装；既有实现亦 Python，便于对照；`hashlib/json` 原生支持字节级哈希 |
| 测试 | **pytest 9.0.3** | 已装；测试统一体以 pytest 承载 |
| 配置解析 | **PyYAML 6.0.3** | 已装；配置线用 YAML |
| 确定性哈希 | `json.dumps(sort_keys=True, separators=(',',':'))` + `sha256` | 字节级、与平台无关 |
| 画布数据面 | 元统一体 `fn` 产出渲染帧事件 → 引擎投递 → 显示终端 | v24.0 §3 |
| 显示终端传输 | **WebSocket**（`websockets 16.0`，已装） | 浏览器画布实时接收渲染帧 |
| 浏览器端 | 单个 `static/terminal.js`（Canvas 2D，只画图元，无业务逻辑） | v24.0 §7.2“写一次，永不改” |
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
    static/index.html
    static/terminal.js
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

**引擎不变判据（CI R6）**：`engine/` 的 sha256 进 `locks/seal.lock.json`，任何改动 CI 失败（改需书面批准）。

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

## 7. 显示终端（引擎输出端消费者，写一次不改）

- 进程：`terminal/server.py` —— 订阅 `RenderFrameEvent` + `EngineRuntimeEvent`，`<25ms` 内推给浏览器。
- 传输：WebSocket；帧格式 `{ops:[{op:add|update|remove|move, id, shape, x, y, w, h, color, text, ...}]}`。
- 浏览器：`static/terminal.js` —— 只做三件事：应用图元操作、画 Canvas 2D、发 UserInputEvent（缩放/平移/点击）。
- **代码常数**：接收渲染帧 → 画像素；不计算、不读配置、不访问业务 state（V7/V8/V9/V11）。
- 相机：世界坐标 ↔ 屏幕坐标；滚轮缩放、拖拽平移；无穷画布靠视口裁剪。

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
| P0-6 | 结界上锁：`locks/seal.lock.json` 六类文件 sha256 与磁盘一致 | CI |
| P0-7 | 一次真实运行：配置 → 阵法 → 色身 → 生成（哈希）→ 测试 → 两卡片出现在画布 | 截图 + 引擎事件日志 |
| P0-8 | 无伪造：显示终端所有像素仅来自 RenderFrameEvent | 代码审计 + 事件日志对账 |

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

## 边界声明（本阶段不做什么）

- 不造业务统一体（阶段 1）、不做协议全空间穷举表（阶段 2）、不铺量化业务（阶段 3）、不做自举 B1–B4（阶段 4）。
- 不实现 H1–H25 完整界面（属 UI 收口）；阶段 0 画布只保证：卡片、端口、计数、定时徽标、测试点、红框、汽泡层次可见。
- 不引入任何新依赖（全部使用本机已装版本）。
