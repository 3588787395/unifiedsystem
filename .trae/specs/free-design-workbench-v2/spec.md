# 统一体自由设计工作台 v2.0（free-design-workbench-v2）

## 背景（Why）

用户原话（逐字）：「继承原有规范，根据设计界面文档和程序代码，完善统一体设计界面」。设计界面文档 = `docs/deepseek_txt_20261122_72340c.txt`（统一体可视化设计器 · 自由设计工作台完整规格 v2.0）。

现状差距：当前「设计」模式只是一个抽屉（`design-panel`：加体/加线表单 + 点选树 + DSL JSON 文本框），与 v2.0 要求的「设计才是主体」的自由画布工作台（左资源库 + 中央无限画布 + 右检查器 + 底部面板 + 状态栏）差距巨大。后端已有编译管线（`compile_graph`/`lint_graph`/`assert_types`）、158 端口族注册表、公式族、定时器、快照、`/api/design` 应用通道，但缺少：设计期免挂载校验、资源目录聚合、环检测、延迟统一体、表达式求值、DSL↔YAML、设计稿发布/版本/回滚。

用户原话补充（逐字引用，不做转述）：「只准一个页面，禁止另起炉灶」。本规格将此落实为：v2.0 工作台并入现有 `ui/index.html` 唯一页面与既有四文件，不新建独立页面/目录。

## 目标（What Changes）

把 v2.0 自由设计工作台完整落进**现有单页**（`ui/index.html`），后端补齐设计器服务面。进入「设计」模式 = 全屏展开 v2.0 工作台层；运行/调试/回放/仿真/展示五模式与监控视图原样保留。

### 硬约束（继承，全部延续有效）

1. **单页（用户原话，逐字：「只准一个页面，禁止另起炉灶」）**：`ui/` 保持恰 4 文件（app.js/index.html/ops.js/style.css）；不新建 `ui/designer/` 或任何第二页面。
2. **engine/ 零改动**（ENGINE_LINE_BASELINE = 1156，tests/test_m3.py:52、test_m4.py:32、test_m5.py:730 断言）；**sdk/、formulas/ 零字节改动**。
3. **ui 行数预算**：当前四文件合计**恰好 11512 = 现上限，零余量**；本变更将上调 `tests/test_m5_visual.py:806` 常量至最终精确值，并在该测试 docstring 与 tasks.md 记录增量理由（沿用任务 17–19 的既有惯例）。
4. **前端测试锚点必须保留**（tests/test_m5_visual.py）：
   - `test_single_interface_mode_state_machine`：6 个 `data-mode` 按钮（run/design/debug/replay/simulate/present）；ops.js 含 `OPS.setMode/paintMode/captureReplay/applyReplayIndex/rebuildReplayHist/OPS_VIEWS/CARD_VIZ/drawLatencyDistribution/ensureSimulateSource`；ops.js 恰 2 处 `requestAnimationFrame(frame)`（**画布渲染不得新增第三处**）；app.js 不得含 `requestAnimationFrame(frame)`。
   - `test_caliber_labels_and_click_design_editor`：index.html 保留 `dz-id/dz-in/btn-dz-body/dz-src/dz-stream/dz-dst/btn-dz-link/design-tree`；ops.js 保留 `addDzBody/addDzLink/delDzBody/renderDesign/syncDzStreams/applyDesign`；style.css 保留 `.dz-tree/.rs-caliber`。工作台层**吸收**（而非删除）原设计抽屉的这些元素与函数。
   - `test_port_markers_cover_15_6` 等监控面锚点：app.js/style.css 监控视图不动即自然满足。
5. **测试基线不回退**：2026-11-22 亲跑基线 **1302 passed + 32 subtests**；另有 **4 个既有环境性失败**（tests/test_m6.py 双进程/跨进程装配 4 例，`multiprocessing.Pipe` WinError 5「拒绝访问」= DSH 沙箱拒绝命名管道，与代码无关，总数 1306 与历史一致）。验收口径：**通过数 ≥1302+32，失败不超出这 4 个环境性失败**。
6. **DSL 兼容**：`compile_graph/lint_graph/apply_design` 契约不变；既有 BUSINESS/DEMO/real/csv 图照常编译、lint、回测（tests/test_bench.py 钉 config["bodies"]==91 等锚不得破坏）。
7. **端口族注册表 158 不变**：延迟统一体复用已注册端口族（DSL `ports` 声明），不向 §16 注册表新增族。
8. 运行环境：Windows + pwsh，pytest 需 `PYTHONUTF8=1`，仓库根执行；本仓库无 git。

### 设计文档格式（设计器元数据挂 DSL）

- DSL 顶层新增 `"design"` 键（画布元数据：`nodes{id:{x,y}}`、`groups`、`zoom`、`pan`、`notes` 等）；体节点级视觉属性一律收进顶层 `design.nodes`（键=体 id），**不在 body 节点上散放未知键**。
- 已验证兼容性：`compile_graph` 只读 `version/streams/bodies`，`assert_types` 同样不枚举顶层键 → 未知顶层键被忽略且 `dsl` 深拷贝随 `CompiledGraph` 存活，设计元数据随编译/快照/发布全程保留。
- 载入无 `design` 键的既有图（demo/business/real）时自动初始化（按列布局铺开）。

### 关键技术决策

| 决策 | 内容 | 理由 |
|---|---|---|
| 单页工作台层 | `#designer` 全屏层（v2.0 §2 布局）替换 design-panel 抽屉，吸收 dz-* 元素与 design-tree；`setMode("design")` 开层 | 「只准一个页面」+ 测试锚点要求保留 dz-*/树 |
| 设计器逻辑落点 | 全部进 `ui/ops.js`（设计模式逻辑既有归属）；`app.js` 监控渲染零改动 | 文件职责既有划分，app.js 不碰最安全 |
| 环检测在设计器层 | `config/designer.py` 纯函数 `detect_cycles`（Tarjan SCC，体级 produce→subscribe 边；环上有 `delay` 类型体则豁免），经 `/api/designer/validate` 返回，**不加进 config/linter.py** | 避免给既有 BUSINESS 图 lint 基线（EXIT=0 断言）引入新报错；v2.0 §4.5 环检测属画布/设计期行为 |
| 延迟统一体 | 新增 `bodies/delay.py`（L 槽环形缓冲，`params.frames` 默认 1，按帧成批释放透传事件）+ `config/graph.py` 工厂 `delay` 入 `TYPE_FACTORIES` | v2.0 §4.5/§11.3「反馈环必须经显式延迟统一体」需要可插入的实体；bodies/ 是既有合法扩展面（M7–M11 同法加算子） |
| 免挂载校验 | `POST /api/designer/validate`：assert_types → compile_graph → lint_graph → detect_cycles，编译失败不触碰运行系统 | v2.0 §9 工作流「校验→编译→应用」；apply 仍走既有 `System.apply_design`（编译失败保留运行系统） |
| 表达式控制台 | `config/designer.py` 受限求值器（白名单算符/函数/字段访问，禁止 eval/exec/属性访问危险面） | v2.0 §6.2/§11.12；安全要求 |
| YAML 双向 | 新增 `config/yaml_codec.py`：DSL 结构的最小 YAML 子集 emit/parse（无第三方依赖，round-trip 幂等）+ `/api/designer/yaml` | v2.0 §11.13；仓库无 yaml 依赖 |
| 发布/版本/回滚 | `artifacts/designs/`：`<version>.json`（含 dsl+design+manifest 字段：version/时间/digest/parent/说明/操作者），`manifest.json` 索引；`POST /api/designer/publish|rollback`、`GET /api/designer/designs` | v2.0 §11.14「发布可回滚、可迁移、可审计」在设计稿层面的落地 |
| 重构日志 | 提升/降合（折叠/展开复合体）为 DSL 级操作（前端改写 composite/folded/children/dispatch），记录写入 `artifacts/refactor/`（沿用 `sdk/refactor.SEMANTIC_DIFF` 语义差异文案），底部面板「重构日志」页签读取 | 复用既有 refactor 记录面；sdk/ 零改动 |
| 观测覆盖层 | 画布叠加运行徽章（体计数/滞后/健康，数据 `/api/telemetry`+`/api/lag`+`/api/graph`），默认关，R 切换，只读 | v2.0 §8；只读旁路是既有观测铁律 |

## 新增 API（run.py 路由，薄封装；逻辑在 config/designer.py）

| 路由 | 方法 | 作用 |
|---|---|---|
| `/api/designer/catalog` | GET | 资源库聚合：100 类型元数据（TYPE_META：label/域/示例参数/典型订阅产出）、91 卡片目录、158 端口族、公式族、模板（demo/business/real/csv DSL 摘要）、事件字典（当前图流 schema 聚合）、定时 kind 集 |
| `/api/designer/validate` | POST | 免挂载校验：类型+编译+lint+环检测 → `{ok, compile_error, lint, cycles, issues}` |
| `/api/designer/compile` | POST | 编译产物视图：扁平体表/订阅表/定时注册表/流契约/消除清单/快照槽位（`compile_graph(expand, eliminate_pure)` 结构化） |
| `/api/designer/apply` | POST | 挂载：复用 `System.apply_design`（编译失败保留运行系统） |
| `/api/designer/expression` | POST | 表达式控制台安全求值（表达式+样例输入 → 值或错误） |
| `/api/designer/yaml` | POST | DSL↔YAML 双向（direction: to_yaml/from_yaml） |
| `/api/designer/designs` | GET | 设计稿版本列表（artifacts/designs 索引） |
| `/api/designer/publish` | POST | 发布当前设计稿为新版本（manifest 审计字段） |
| `/api/designer/rollback` | POST | 检出历史版本 |
| `/api/designer/refactor` | GET | 重构日志列表（artifacts/refactor/*.json） |

## 前端工作台层（v2.0 §2–§8 映射，全部在现有 4 文件内）

- **顶栏**（`ds-top`）：设计器阶段段（设计/校验/编译/观测，v2.0 §2.1）+ 图名/版本 + 主操作（载入当前图、校验、编译产物、应用挂载、发布、回滚、YAML、撤销/重做、命令面板 Ctrl+K）。页面级 6 模式条（mode-bar）保留在最顶层。
- **左侧资源库**（`ds-lib`，§3）：搜索 + 分组树（我的统一体 100 类型按 11 域分组 / 事件字典 / 流契约 / 函数 / 定时 kind / 模板库），拖入画布建实例，点击查看详情。
- **中央无限画布**（`ds-canvas`，§4）：缩放 5%–400%（滚轮）；空格/中键平移；小地图；框选；网格与吸附可开关；卡片结构（标题条 id+类型徽章+角色、左入右出端口圆点、子体折叠区、状态摘要行）；端口到端口拖拽连线（贝塞尔）；环检测高亮（红虚线 + 「插入延迟统一体」一键修复）；布局算法（自由/层/树/力导向/环形，纯前端计算写回 design.nodes）；坐标/缩放存 `design` 键。
- **右侧检查器**（`ds-inspector`，§5）：多页签（身份/角色、State Schema、订阅/产出、函数/参数/表达式、定时注册、折叠/版本/快照）；选中卡片显示；编辑写回 DSL 文档并进撤销栈。
- **底部面板**（`ds-bottom`，§6）：页签（问题 = lint+designer issues、表达式控制台、事件字典、流契约、定时器堆、快照差异、重构日志、编译产物、观测、DSL 文本=原 design-json）。
- **状态栏**（`ds-status`，§2.6）：缩放百分比/指针坐标/选中体/最近校验结果/未保存标记。
- **观测覆盖层**（§8）：默认关，R 切换，只读徽章叠画。
- **撤销/重做**：内存快照栈（上限 100），Ctrl+Z/Y。
- **吸收原抽屉**：dz-* 快速增删表单与 design-tree 树视图成为工作台内组件（锚点测试要求的 id 与函数名全部保留且仍可用）。

## 验收（v2.0 §11 十四项 → checklist.md 逐项落账）

后端单测（tests/test_designer.py 新文件）+ 前端锚点测试（沿用 test_m5_visual 风格：DOM/函数标记断言 + 预算断言上调）+ 全套件不回退（1302+32，4 环境性失败除外）+ 关键路径手工冒烟（工作台载入→拖建→连线→环提示→插延迟→校验→编译产物→应用→发布→回滚→YAML→观测覆盖）。

## 影响面

| 文件 | 变更 |
|---|---|
| `config/designer.py` | 新增：目录聚合/环检测/校验管线/表达式求值/发布回滚 |
| `config/yaml_codec.py` | 新增：DSL 最小 YAML 编解码 |
| `config/graph.py` | 增 `_factory_delay` + `TYPE_FACTORIES["delay"]`（+~40 行） |
| `bodies/delay.py` | 新增：延迟统一体 |
| `run.py` | 增 10 条 /api/designer/* 路由（薄封装） |
| `ui/index.html` | `#designer` 工作台层 DOM 替换 design-panel（+~130 行） |
| `ui/ops.js` | 设计器全部逻辑（+~1900 行） |
| `ui/style.css` | 工作台样式（+~750 行） |
| `ui/app.js` | **零改动** |
| `tests/test_m5_visual.py` | 预算常量 11512 → 最终精确值（docstring 记录理由） |
| `tests/test_designer.py` | 新增：设计器后端+前端锚点测试 |
| engine/、sdk/、formulas/ | **零改动** |
