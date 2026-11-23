# 统一体完备性平台 v3.0–v6.0（模块开关 · 确定性生成 · 界面生成入口）

## Why

四份新文档构成一条递进链：

- **v3.0 深度开发原则**（`docs/deepseek_txt_20261123_361760.txt`）：系统只有引擎和统一体；设计器、看板、日志、动态图、设计画板全部同构。
- **v4.0 完备性骨架与模块开关**（`docs/deepseek_txt_20261123_100f4f.txt`）：统一体 = 恒定骨架 + 可开关模块（M1–M11）；同一份定义可编译出 UI 包或无 UI 单文件脚本（§5 双目标）。
- **v5.0 全生命周期与 AI 协作**（`docs/deepseek_txt_20261123_8c4c78.txt`）：定义即数据，生成即产物，产物不可手改；同一输入必得同一输出（哈希可复现）；所有入口走同一校验管线。
- **v6.0 人工操作界面完整规格**（`docs/deepseek_txt_20261123_2962bd.txt`）：界面是第一入口；完整度矩阵逐项可验收（生成：生成面板/产物预览/哈希 → H11）。

当前系统（free-design-workbench-v2 已完结，T32 界面统一体已实证）已具备：DSL 即数据、validate/compile/apply/publish/rollback 单一管线、digest=sha256 防篡改、发布/回滚、YAML 双向、命令面板、界面视图统一体（ui.view）。

**本阶段补齐三块缺口**（v4.0 骨架开关、v4.0 §5 + v5.0 §6 确定性生成、v6.0 H11 生成入口），并把「程序代码简洁逻辑清晰使用方便」落实为：一个归一化函数、一个生成器纯函数、一条新路由、一个对话框；engine/sdk/formulas 零改动。

## What Changes

### 1. v4.0 模块开关（config 层，引擎零改动）

- DSL 体节点新增可选 `modules` 字段：11 键
  `subscribe / produce / timers / children / snapshot / migration / observe / view / ui / persist / control`；
  值为 `bool` 或 `{"on": bool, "config": {...}}`。
- **编译生效四键**（关 = 编译期消失，运行系统看不到）：
  - `subscribe: false` → 统一体无订阅（引擎不会因流事件激活它）；
  - `produce: false` → 统一体无产出流，`out_kinds` 清空（若 fn 仍产出事件，按既有契约故障隔离——文档语义：关闭即零成本）；
  - `timers: false` → 节点定时声明被剔除，装配无定时注册；
  - `children: false` → 仅对复合统一体：ConfigError（子体即复合体本身，无意义配置在配置期报错，v4.0 C13）。
- **复合统一体约束**：`subscribe/produce: false` 于复合体 → ConfigError（复合体订阅/产出由子体并集派生，需在子体上关闭）。
- **声明七键**（`snapshot/migration/observe/view/ui/persist/control`）：登记于 `body.modules` 并镜像到 `/api/graph` bodies[]（`_body_dict` 增 `modules` 键），本阶段无运行期分支（快照为引擎字节级普适能力，引擎红线不改）。
- **linter 新规则 4.4**（模块依赖规则 + 非法值）：
  - 值形状非法 / 未知模块名 → error；
  - `view` on 而 `produce` off → error；`ui` on 而 `view` off → error；`control` on 而 `subscribe` off → error；`observe` on 而 `produce` off → error（依赖规则表驱动）。
- 归一化单点：`config/graph.py::normalize_dsl_modules(dsl)`（深拷贝 + 剔除生效键），`compile_graph` 入口与 `designer.compile_view` 复用，保证编译视图（timer_registry 等）与装配一致。

### 2. v5.0/v4.0 §5 确定性生成与双目标

- 新增 `config/generate.py`：纯函数生成器，同一输入必得同一输出（无时间戳、无随机、无环境依赖）。
- `generate_artifact(dsl, target)`：
  - `execution-plan`：编译计划 JSON（body_table / subscription_table / timer_registry / stream_contracts / execution_plan / counts，复用 `designer.compile_view`）＋ `GENERATED` 头＋源定义 sha256；
  - `headless-script`：无 UI 单文件运行脚本——内嵌 DSL（`json.loads(repr(...))` 字面量）、`_find_root()` 定位系统根、`from run import System` 走同一定义管线（compile_graph→引擎装配），`--iterations/--interval` 参数，N 帧 `pump()` 后打印 JSON 摘要（name/iterations/bodies/streams），退出码 0；
  - 未知 target → ValueError。
- 返回 `{"target", "name", "sha256", "bytes", "text", "source_digest"}`；`sha256` = 产物全文 UTF-8 sha256；`source_digest` 复用 `designer._design_digest` 算法。
- 新路由 `POST /api/designer/generate {dsl, target}`（run.py，紧邻 designer 系列路由；异常 400 惯例）。

### 3. v6.0 H11 生成界面入口（ui 四文件内）

- index.html：`#ds-gen-dialog` 生成对话框（目标选择 execution-plan / headless-script、生成、sha256+bytes 信息行、只读预览、下载、关闭）；设计器顶栏新增「生成」按钮（data-ds-act='generate'）。
- ops.js：`dsGenOpen/dsGenClose/dsGenRun/dsGenSave`；命令面板新增命令「生成产物（执行计划/无 UI 脚本）」（13 条 → 14 条，注释同步）；下载经 Blob（产物文件名 `<name>-<target>.<json|py>`）。
- 预算上调：恒四文件总数上限 20455 → 实测值（预算测试 docstring 记录增量链「生成面板」）。

### 4. 测试与实证

- `tests/test_modules.py`：归一化形状、四生效键、复合体约束、声明键镜像、lint 4.4 依赖规则。
- `tests/test_generate.py`：确定性（两次生成同 sha256）、GENERATED 头、未知 target、无头脚本子进程实跑（exit 0 + JSON 摘要）、不同 DSL 不同哈希。
- 预算测试更新；全套件回归（基线 1471 passed + 223 subtests）。
- 在线实证：v4 设计实例（v3 + ui.view 声明模块 + probe.mute 三开关节点）挂载运行；生成无头脚本独立运行；设计器生成对话框、运行甲板截图。

## Impact

| 文件 | 变更 |
| --- | --- |
| config/graph.py | `normalize_dsl_modules` + `compile_graph` 入口归一 + `ctx.build` 后处理（生效键）+ `_body_dict` 镜像 |
| config/linter.py | 规则 4.4（依赖规则表 + 形状校验） |
| config/generate.py | 新增：确定性生成器（两目标） |
| run.py | `POST /api/designer/generate` 路由 |
| ui/index.html + ui/ops.js | 生成对话框、顶栏按钮、面板命令 |
| tests/test_modules.py、test_generate.py、test_ui_budget.py | 新增/更新 |

不改动：engine/（行数基线 1156 冻结）、sdk/、formulas/、app.js（4398 冻结）、91 业务体、既有 spec 冻结面。

## ADDED Requirements

**REQ-1 模块开关编译语义**：`modules.subscribe=false` 的统一体编译后 `subscribe=[]`；`produce=false` 后 `produce=[]` 且 `out_kinds=[]`；`timers=false` 后装配无该体定时注册；复合体上 `subscribe/produce/children=false` 抛 ConfigError。
**场景**：设计 JSON 声明 `probe.mute`（clock_heartbeat，`{"subscribe": false, "produce": false, "timers": false}`）→ 应用挂载 → `/api/graph` 该体订阅/产出为空、无定时注册、卡片静默不崩。

**REQ-2 声明键镜像与依赖规则**：11 键均可声明；`/api/graph` bodies[] 携带 `modules`；lint 对 `view→produce`、`ui→view`、`control→subscribe`、`observe→produce` 依赖违约、未知键、坏形状报 error。
**场景**：ui.view 声明 `{"view": true, "ui": true, "observe": true}` → lint 0 error → 挂载后 bodies[] 可见。

**REQ-3 确定性生成**：同一 DSL + target 两次生成，产物文本逐字节相同（sha256 相等）；产物含 `GENERATED` 头与源定义 sha256。
**场景**：测试断言两次 sha256 相等；无头脚本落盘后 `python <script> --iterations 3 --interval 0` exit 0，stdout 为 JSON。

**REQ-4 界面生成入口**：命令面板与顶栏可打开生成对话框；选择目标→生成→显示哈希与字节数→只读预览→下载；全程单页内完成。
**场景**：设计器内对当前设计生成无头脚本，对话框显示 sha256，下载得到单文件 .py。

## v3.0–v6.0 映射（诚实盘点）

| 文档条款 | 状态 |
| --- | --- |
| v3.0 界面视图统一体 / 画布拖拽命令 / view.changed | ✅ T32 已实证（ui.view） |
| v3.0 定义管线（validate/compile/apply/publish/rollback） | ✅ 既有 |
| v3.0 设计器模型统一体（draft model 为引擎 state）/ 渲染物化体 / 输入源体 | ⏳ 后续阶段（先落 v4.0 骨架与生成，再迁移草稿态） |
| v4.0 模块开关 M1–M11 | 🔶 本阶段：四键编译生效 + 七键声明镜像 |
| v4.0 §5 双目标编译 | ✅ 本阶段：execution-plan + headless-script 同源生成 |
| v5.0 定义即数据 / digest 防篡改 / 回滚 | ✅ 既有（publish/rollback） |
| v5.0 生成即产物 + 哈希锁定 | ✅ 本阶段（GENERATED 头 + sha256） |
| v5.0 注册表/测试器/门禁统一体化、AI 白名单 | ⏳ 后续阶段 |
| v6.0 生成面板 H11 | ✅ 本阶段 |
| v6.0 审查 diff 面板 / 审计时间线 / 协作 / AI 面板 | ⏳ 后续阶段 |
