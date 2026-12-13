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
  - [x] `terminal/static/index.html` + `terminal.js`：Canvas 2D 只画图元 + 相机（缩放/平移）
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
  - [x] `tests/test_lock.py`：磁盘与锁文件一致

# Task Dependencies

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

