# 任务清单（free-design-workbench-v2）

执行规则（全程有效）：

- 按序执行；每任务收尾跑焦点测试：`PYTHONUTF8=1 python -m pytest tests/test_designer.py -q`（仓库根，Windows）；全套件只在任务 1 基线与任务 13 收口跑。
- 引擎不变判据：engine/ 零字节改动（1156 行断言，test_m3:52/test_m4:32/test_m5:730）；sdk/、formulas/ 零改动；ui 恰四文件（app.js/index.html/ops.js/style.css），app.js 零改动。
- 基线口径：1302 passed + 32 subtests；另有 4 个既有环境性失败（tests/test_m6.py xproc 4 例，`multiprocessing.Pipe` WinError 5 沙箱拒命名管道，与代码无关）。不回退 = 通过数 ≥1302+32、失败不超出这 4 例。
- 凡改动 ui 行数的任务（6–12），收尾把 `tests/test_m5_visual.py` 预算常量（现 11512，恰零余量）上调至精确现值，并在该测试 docstring 追加本任务增量注记（沿用任务 17–19 惯例）。
- 前端锚点必须全程保留：六 `data-mode`；dz-id/dz-in/btn-dz-body/dz-src/dz-stream/dz-dst/btn-dz-link/design-tree（index.html）；addDzBody/addDzLink/delDzBody/renderDesign/syncDzStreams/applyDesign（ops.js）；.dz-tree/.rs-caliber（style.css）；ops.js 恰 2 处 `requestAnimationFrame(frame)`，画布动画不得新增第三处。

- [ ] 1. 后端设计器基座 + 资源目录 API
  - 新增 `config/designer.py`：TYPE_META 全 100 类型元数据表（label/域/角色建议/示例参数/典型订阅/典型产出/描述）；`catalog_view(dsl=None)` 聚合：类型目录（按 11 域分组）、91 卡片目录（config/catalog.CARDS）、158 端口族（config/ports.port_map）、公式族注册表视图、模板摘要（demo/business/real/csv 四图）、事件字典聚合（`events_of(dsl)`：流 schema 并集 kind → 所属流/类别）、定时 kind 集。
  - `run.py` 增路由 `GET /api/designer/catalog`。
  - 新增 `tests/test_designer.py`::CatalogTests：100 类型全有元数据且域合法；158 族；四模板齐；事件字典与给定 DSL 流 schema 精确一致；输出确定性（两次调用同构）。
  - 验证：焦点 pytest 绿；engine/sdk/formulas/ui 零改动。

- [ ] 2. 延迟统一体（显式延迟反馈的载体）
  - 新增 `bodies/delay.py`：DelayBody——L 槽待发缓冲（按帧批），`params.frames`（默认 1，正整数）、`params.keep_kinds`（可选 kind 过滤）；每帧收到的批次入 L 槽，把「frames 帧前」批次透传 emit 到产出流（保序保字段）；无自建定时、不返回 next_trigger、纯事件驱动。
  - `config/graph.py` 增 `_factory_delay`（frames/keep_kinds 校验）+ `TYPE_FACTORIES["delay"]`；TYPE_META 增 delay 条目（域=通用）。
  - 测试：DelayBodyTests——1 帧/3 帧延迟精确性、多事件批量保序、keep_kinds 过滤、DSL 接入 `compile_graph`、`TYPE_FACTORIES` 含 delay；既有 BUSINESS/DEMO 图零改动（test_bench 91 体/99 流锚自然保持）。
  - 验证：焦点 pytest 绿 + `pytest tests/test_bench.py -q` 绿。

- [ ] 3. 环检测 + 免挂载校验/编译 API
  - `config/designer.py` 增 `detect_cycles(dsl)`：体级有向图（产出流 → 订阅该流的体；composite 子体对外经父体边界），Tarjan SCC；环上含 `delay` 类型体则该环豁免并标 `delayed=True`；返回环列表（成员体/环边/是否含延迟）。
  - 增 `validate_design(dsl)`：assert_types → compile_graph → lint_graph → detect_cycles；编译失败降级返回类型/编译错误；**不挂载、不触碰运行系统、不落盘**；返回 `{ok, compile_error, lint, cycles, issues}`。
  - 增 `compile_view(dsl, expand=False, eliminate_pure=False)`：扁平 body 表（id/类型/角色/订阅/产出/参数）、订阅表、定时注册表（复合体 timers + 展开子体拆分预览）、流契约表、纯组织消除清单、快照 slot 视图、执行计划摘要。
  - `run.py` 增 `POST /api/designer/validate`、`POST /api/designer/compile`。
  - 测试：CycleTests（两点环/三点环检出、DAG 零误报、插 delay 豁免、BUSINESS 图环检出集合稳定）；ValidateTests（好图 ok=True、坏图 compile_error 非空且不抛）；CompileViewTests（六表齐、与 compile_graph 结果一致）。
  - 验证：焦点 pytest 绿。

- [ ] 4. 表达式控制台 + DSL↔YAML 双向
  - `config/designer.py` 增 `eval_expression(expr, sample)`：受限求值器——字面量/sample 字段访问（点与下标）、算术/比较/逻辑/三元、白名单函数 abs/min/max/round/floor/ceil/len/sum/any/all/sorted；显式拒绝 eval/exec/import/双下划线/白名单外调用；错误消息带原因。**禁用 Python eval**。
  - 新增 `config/yaml_codec.py`：`dsl_to_yaml(dsl)` / `yaml_to_dsl(text)`——DSL 结构的最小 YAML 子集（映射/列表/标量/引号规则/缩进），round-trip 幂等（`yaml_to_dsl(dsl_to_yaml(d)) == d`），tab 与歧义缩进报 ConfigError。
  - `run.py` 增 `POST /api/designer/expression`、`POST /api/designer/yaml`（direction=to_yaml/from_yaml）。
  - 测试：ExpressionTests（正确求值、字段访问、危险输入拒绝、错误消息）；YamlTests（BUSINESS_DSL round-trip 幂等、标量类型保真、坏缩进报错）。
  - 验证：焦点 pytest 绿。

- [ ] 5. 发布/版本/回滚 + 重构日志 + 应用通道
  - `config/designer.py` 增：`publish_design(dsl, note, operator)`（写 `artifacts/designs/<version>.json`：dsl 全文 + manifest{version, created, digest=sha256(规范化 JSON), parent, note, operator}；版本号自增；`manifest.json` 索引）、`list_designs()`、`rollback(version)`（读回并校验 digest）、`record_refactor(kind, from_dsl, to_dsl, note)`（写 `artifacts/refactor/design-*.json`，语义差异文案引用 `sdk.refactor.SEMANTIC_DIFF` 常量）、`list_refactors()`。
  - `run.py` 增 `GET /api/designer/designs`、`POST /api/designer/publish`、`POST /api/designer/rollback`、`GET /api/designer/refactor`、`POST /api/designer/apply`（薄封装 `system.apply_design`：编译失败保留运行系统）。
  - 测试：PublishTests（发布→列表→回滚 round-trip、digest 一致、审计字段齐、连续发布版本递增）；ApplyTests（好 DSL 挂载成功、坏 DSL 运行系统不变）；RefactorLogTests（记录+列表+语义差异字段）。
  - 验证：焦点 pytest 绿；artifacts 目录产物抽检。

- [ ] 6. 前端骨架：单页工作台层（预算首次上调）
  - `ui/index.html`：删 `#design-panel` 抽屉，新增 `#designer` 全屏层——`ds-top`（阶段段 设计/校验/编译/观测 + 图名/版本 + 主操作：载入当前图/校验/编译产物/应用/发布/回滚/YAML/撤销/重做/命令面板）、`ds-main`（`ds-lib` 资源库栏 / `ds-canvas`（svg.ds-links + div.ds-nodes）/ `ds-inspector` 检查器栏）、`ds-bottom` 页签条、`ds-status` 状态栏；**层内吸收** dz-* 两行表单、`design-tree`、`design-json`（锚点 id 全保留）。
  - `ui/ops.js`：`setMode("design")` → `body` 加 `ds-on` 类开层（隐藏 ops-deck/stage/sidebar/footer），退出恢复；`loadDesign` 合并 `GET /api/design` 的 DSL 与 `design` 键（缺省初始化：列式铺开坐标）；renderDesign/addDzBody/addDzLink/delDzBody/syncDzStreams 保留可用。
  - `ui/style.css`：#designer 网格布局（顶栏/主区三栏/底部/状态栏）。
  - `tests/test_m5_visual.py`：预算常量上调至精确现值 + docstring 增量注记「v2.0 自由设计工作台骨架」。
  - `tests/test_designer.py` 增 WorkbenchAnchorTests：#designer/ds-top/ds-lib/ds-canvas/ds-inspector/ds-bottom/ds-status 标记存在；dz-* 与 design-tree 位于 #designer 层内；六 data-mode 不受影响；ops.js 恰 2 处 `requestAnimationFrame(frame)`。
  - 验证：`pytest tests/test_m5_visual.py tests/test_designer.py -q` 绿；冒烟：六模式往返正常、设计模式出全屏工作台、监控面零变化。

- [ ] 7. 无限画布引擎
  - `ui/ops.js`：视口状态与坐标换算；滚轮缩放 5%–400%（指针为中心）；空格/中键平移；小地图（视口框、点击/拖拽移动视口）；框选（Shift 加选）与多选；网格与对齐吸附开关（吸附 8px，纯辅助）；节点渲染——卡片结构（标题条：id + 类型徽章 + 角色标签 + 问题角标；左入右出端口圆点行；子体区折叠摘要/展开嵌套；State 摘要行；定时徽标 T）；拖动结束坐标写回 `design.nodes`；画布空白右键菜单（新建统一体/事件/流/函数/分组/层/便签）；双击卡片折叠/展开。
  - 验证：锚点测试（新增 CanvasAnchorTests）+ 预算上调；冒烟：缩放/平移/框选/小地图联动、坐标持久化重载不丢。

- [ ] 8. 连线系统 + 环高亮 + 布局算法
  - `ui/ops.js`：输出端口拖到输入端口建流（自动流契约草稿：schema 并集/FIFO/Bounded/Snapshot/64，可后改）；连线渲染（贝塞尔、基础交叉避让）；连线点击选中、右键删除；连线标签/颜色（默认按 schema，可覆盖）；环高亮——validate 结果驱动环上连线红虚线+成员卡片描边+「插入延迟统一体」一键修复（环上断点自动插 `delay` 体并重接连线）；布局算法 1–5（自由/层按泳道/树按父子递归/力导向按连线密度/环形按分组），只重排坐标写回 design.nodes、可撤销；快捷键 1–5 与 R（观测）注册。
  - 验证：锚点测试 + 预算上调；冒烟：拖线建流、环变红、一键插延迟后复验变绿、五布局重排、Ctrl+Z 撤销布局。

- [ ] 9. 左侧资源库 + 拖拽建实例 + 模板
  - `ui/ops.js`：catalog 载入与缓存；分组树渲染——我的统一体（100 类型按 11 域）、事件字典（kind/category/schema/版本）、流契约列表、函数（公式族注册表浏览，标注 formulas/ 封存约束：可引用不可新增）、定时 kind、模板库（demo/business/real/csv 起点可拆改）、分组/层/泳道（自建自命名可删）、最近/收藏（localStorage）；搜索过滤；拖到画布创建实例（默认参数/订阅/产出建议，id 自动去重）；双击插入当前选中容器内（composite 子体）；空白新建设计。
  - 验证：锚点测试 + 预算上调；冒烟：拖入 deduplicator 建体、business 模板载入铺开、搜索命中、收藏显示。

- [ ] 10. 右侧检查器 + 撤销/重做 + 命令面板 + 批量编辑
  - `ui/ops.js`：检查器多页签（未选中显示项目级设置）——身份/角色（id/label/角色描述/父统一体/容器类标签/纯组织标注/折叠状态/标签颜色备注）；State Schema（六槽摘要+展示字段自定义+composite local_state+快照 slot 只读）；订阅/产出（流引用/过滤表达式/背压参数；一键从端口生成流契约草稿）；函数/参数/表达式（TYPE_META 参数表单+表达式编辑+公式引用 fn(state,events)->(state,events) 展示）；定时注册（composite timers 编辑 kind/interval/end_time/child、子体拆分预览、next_trigger 只读）；折叠/版本/快照（折叠展开、提升/降合=DSL 级 composite 化/子体展开+**强制重构记录**走 record_refactor、快照查看、删除检验=删后自动 validate）。编辑写回 DSL 并入撤销栈；撤销/重做（Ctrl+Z/Y，快照栈上限 100）；命令面板 Ctrl+K（校验/编译/应用/发布/回滚/YAML/布局/观测开关/保存）；多选批量编辑（参数/订阅/折叠/对齐）。
  - 验证：锚点测试 + 预算上调；冒烟：选中改参数→撤销→重做；提升复合体出重构记录；Ctrl+K 执行校验；多选批量折叠。

- [ ] 11. 底部面板页签
  - `ui/ops.js`：问题（lint+designer issues 分级着色/规则编号/点击定位画布节点/修复建议）；表达式控制台（表达式+样例 JSON → /api/designer/expression，历史记录，不进运行态）；事件字典编辑（design.events：kind/category/schema/版本/兼容性）；流契约表编辑（schema/载荷语义/过滤/分区键/缓冲/背压/delta 基线/capacity）；定时器堆（只读：DSL 注册对照+/api/telemetry 定时摘要，不可编辑堆）；快照差异（体级快照对比/版本差异）；重构日志（列表+语义差异+回放兼容标记）；编译产物（六表折叠展开+SDK 骨架视图）；DSL 文本（design-json 同步编辑+载入+应用）；观测页签（仅观测阶段显示运行指标）。
  - 验证：锚点测试 + 预算上调；冒烟：问题点击定位、表达式试算、编译产物展开、快照差异对比。

- [ ] 12. 观测覆盖层 + 状态栏 + YAML/发布前端操作
  - `ui/ops.js`：观测叠加（默认关、R 切换、只读）——体徽章（事件计数/滞后 lag/健康隔离）、连线流速，数据 /api/telemetry + /api/lag + /api/graph，开时启轮询、关时停；状态栏实时（缩放%/指针坐标/选中体/最近校验结果/未保存标记/节点数/边数/递归深度）；YAML 双向入口（导出到文本/从文本导入，走 /api/designer/yaml）；发布/回滚操作（版本列表+说明+发布/回滚+审计字段展示）。
  - 验证：锚点测试 + 预算上调；冒烟：R 开关联动徽章与轮询、发布→版本列表→回滚、YAML 导出再导入图不变。

- [ ] 13. 收口
  - 全套件 `PYTHONUTF8=1 python -m pytest tests/ -q`：通过 ≥1302 + 32 subtests，失败不超出 4 个既有环境性失败（test_m6 xproc）。
  - 预算常量 = 精确最终值，docstring 增量链完整（任务 6–12 各段）。
  - checklist.md 逐项勾选并注证据（测试名/冒烟记录）；spec 核对：engine/sdk/formulas 零字节改动、ui 恰四文件、app.js 零改动、改动清单与 spec.md 影响面一致。
  - 终报：交付内容、测试结果、验收十四项落账、遗留边界（函数新增受 formulas/ 封存约束等）。
