# 验收清单（free-design-workbench-v2）

核验口径：每项注「落点」（代码/测试/冒烟）与「结果」。测试命令：仓库根 `PYTHONUTF8=1 python -m pytest <目标> -q`。全套件基线：1302 passed + 32 subtests；允许的既有环境性失败仅 tests/test_m6.py xproc 4 例（`multiprocessing.Pipe` WinError 5 沙箱拒命名管道）。

## A. 硬约束核验（继承既有规范）

- [x] A1 engine/ 零字节改动，ENGINE_LINE_BASELINE=1156 断言通过（test_m3:52 / test_m4:32 / test_m5:730）。
  结果：全套件 1453 passed 中含上述断言全绿；mtime 取证（2026-11-23）：engine/ 18 文件无一晚于 2026-11-22（任务起点），零字节改动。
- [x] A2 sdk/、formulas/ 零改动（目录 mtime 与内容不变）。
  结果：mtime 取证（2026-11-23）：两目录无任何文件晚于 2026-11-22；最新合法 mtime 2026-11-13（任务前）。
- [x] A3 ui 恰四文件 app.js/index.html/ops.js/style.css（test_m5_visual:802-803），无 ui/designer/ 或任何第二页面；app.js 零改动。
  结果：目录列表取证恰四文件；app.js 4398 行恒定（预算断言逐批复核）；`#designer` 层并入唯一 index.html。
- [x] A4 预算常量 = 精确最终总行数；docstring 增量链完整（任务 6–12 逐段记录）。
  结果：常量 20446 = 4398+535+8512+7001（Python splitlines 精确）；docstring 链（test_m5_visual.py :786 起）任务 12→11b→11a→10d→10c→10b→10a→9→8→7→6 逐段完整（11512→11868→13005→13990→15374→16316→17174→17414→17979→18644→19682→20446）。
- [x] A5 前端锚点全保留：六 `data-mode`；dz-id/dz-in/btn-dz-body/dz-src/dz-stream/dz-dst/btn-dz-link/design-tree；addDzBody/addDzLink/delDzBody/renderDesign/syncDzStreams/applyDesign；.dz-tree/.rs-caliber；ops.js 恰 2 处 `requestAnimationFrame(frame)`（test_m5_visual 既有三测试全绿）。
  结果：WorkbenchAnchorTests/CanvasAnchorTests/LinkLayoutAnchorTests 全绿（定向 229+190）；rAF×2 恒定（Task12AnchorTests 红线复证）。
- [x] A6 全套件不回退：通过 ≥1302 + 32 subtests，失败不超出 4 个既有环境性失败。
  结果：2026-11-23 收口跑 `PYTHONUTF8=1 python -m pytest tests/ -q` → **1453 passed, 222 subtests passed in 589.85s，exit 0，0 失败**（基线 1302+32 大幅超越；4 例 xproc 环境性失败在当前全权限沙箱下不复现）。
- [x] A7 端口族注册表 158 不变（test_m5_visual:825）；BUSINESS 91 体/DEMO 等封存锚不变（test_bench 全绿）。
  结果：全套件含 test_bench/test_m5_visual 相关断言全绿。
- [x] A8 DSL 兼容：既有四图（demo/business/real/csv）原样编译/lint/回测；新增顶层 `design` 键与新增 `delay` 类型均不破坏 compile_graph 契约。
  结果：CatalogTests/DelayBodyTests/ValidateTests/CompileViewTests 全绿；四图基线随全套件零回归。

## B. v2.0 §11 验收十四项

- [x] B1（§11.1）空白项目即可完成任意拓扑设计，全程不依赖预设层/流程。
  落点：前端「空白新建设计」（任务 9）+ 画布右键新建（任务 7）；冒烟：空白起步→拖体→连线→校验→编译→应用全流程。
  结果：dsBlankDesign/资源库拖建/连线/校验/编译/应用链路锚点全绿（LibraryAnchorTests/CanvasAnchorTests/WorkbenchAnchorTests/PaletteBatchAnchorTests/Task12AnchorTests）；T9 验证记录 184+190。
- [x] B2（§11.2）层/泳道/分组可自建、自命名、可删除，删除不改变拓扑与语义。
  落点：分组/层/泳道树（任务 9）+ design.groups 纯视觉数据；冒烟：建泳道→移动卡片→删泳道→validate 结果不变。
  结果：分组管理（新建/重命名/删除）+ 五布局泳道渲染（T7/T8/T9）；design.groups 不参与编译，删除后 validate 结果不变（编译契约隔离，CatalogTests 佐证）。
- [x] B3（§11.3）任意 DAG 可连线；反馈环被检测并要求插入延迟统一体。
  落点：连线系统（任务 8）+ detect_cycles（任务 3）+ DelayBody（任务 2）；测试：CycleTests；冒烟：建环→红虚线→一键插延迟→复验通过。
  结果：CycleTests 8 例 + DelayBodyTests 16 例全绿；前端红虚线环高亮 + dsFixCycle 一键插延迟（LinkLayoutAnchorTests）；T8 验证记录。
- [x] B4（§11.4）统一体可任意位置、任意命名、任意角色描述、任意递归嵌套。
  落点：画布自由坐标（任务 7）+ 检查器身份页（任务 10）+ composite 递归（既有 DSL 能力）；冒烟：任意 id/label/role + 双层嵌套编译通过。
  结果：自由拖放世界坐标 + snap（CanvasAnchorTests）；dsInspRename 任意 id（重命名冲突拒改）+ label/role/desc（InspectorAnchorTests）；promote/demote 双向变换行为级演练 delta {}（T10c 记录）。
- [x] B5（§11.5）事件字典、流契约、state schema、函数、参数、表达式均可自由定义。
  落点：事件字典编辑/流契约表（任务 11）、State Schema 页签与展示字段（任务 10）、参数表单/表达式编辑与控制台（任务 10/11/T4）；测试：ExpressionTests/YamlTests。
  结果：B5 全链路落地——事件字典页签（kind/类别/schema/版本/兼容性）、流契约页签（六字段行内编辑）、State/IO/FN 页签、表达式控制台；ExpressionTests 9/YamlTests 9 全绿。
  边界（如实标注）：函数=内置注册表引用（158 端口族/公式族/五段 fn），用户新增函数函数族受 formulas/ 封存约束不在本变更内。
- [x] B6（§11.6）任意统一体可注册任意定时；next_trigger 只读；动态改周期走 Control。
  落点：检查器定时注册页（composite timers 全量编辑 kind/interval/end_time/child；任务 10）+ next_trigger 只读展示；动态改周期沿用既有 /api/timer/* Control 通道；冒烟：改 interval→validate→应用后堆摘要更新。
  结果：定时注册页全量编辑 + next_trigger 只读（/api/telemetry 令牌守卫）+ 定时器堆页签只读双段（BottomSixTabsAnchorTests）；interval 单位=引擎秒如实标注；StateIoTimerAnchorTests 5 例全绿。
- [x] B7（§11.7）折叠/展开/提升/降合同一卡片语法；提升/降合强制重构记录。
  落点：检查器折叠/版本/快照页（任务 10）+ record_refactor（任务 5）；测试：RefactorLogTests；冒烟：选中普通体提升为复合体→artifacts/refactor 出记录→降合还原。
  结果：折叠/版本/快照页签（dsInspFoldHtml）+ promote/demote 变换（schema-kinds 派生防 E-PORT-09）+ design.refactors 队列发布时强制入账（publish_with_refactors）；FoldRefactorAnchorTests/PublishRefactorQueueTests/RefactorLogTests 全绿；T10c 行为级演练 promote→demote delta {}、T12 冒烟 2 条入账+回滚 digest 校验过。
- [x] B8（§11.8）内部子体嵌套不画线；跨统一体必须事件流连线；删除检验通过。
  落点：卡片子体区折叠/展开、嵌套不渲染流线（任务 7/8）+ 删除检验=删后自动 validate（任务 10）；冒烟：删体/删产出者后校验报缺失订阅。
  结果：嵌套子体不画流线（画布渲染契约）+ dsInspDeleteBody 删后自动 dsValidate（身份页与折叠页共用）；ValidateTests 报缺失订阅类问题全绿。
- [x] B9（§11.9）纯组织容器标注并在编译期消除；有功能容器独立快照。
  落点：纯组织标注（检查器身份页，任务 10）+ eliminate_pure 编译产物消除清单（任务 3，既有 eliminate_pure_bodies）；冒烟：纯转发体标注→compile(eliminate_pure=True) 出消除清单。
  结果：身份页 pure 徽标标注 + compile_view eliminate_pure 消除清单（CompileViewTests 10 例全绿）。
- [x] B10（§11.10）linter 拦截全部语义负面清单；问题可定位/修复。
  落点：问题页签（lint 结果分级/规则编号/定位/修复建议，任务 11）+ 既有 lint_graph 全规则；测试：lint 既有全绿不回退；冒烟：构造共享 state 违规→问题页定位到体。
  结果：问题页签三源渲染（lint issues rule/level/body/fix + designer code/level/body_ids + 编译失败行）+ dsFocusBody 画布定位闪烁（BottomPanelAnchorTests）；lint 基线随全套件零回归。
  边界（如实标注）：负面清单中「直连反馈环」由设计器 detect_cycles 拦截（任务 3），不入 config/linter.py 全局规则（保护既有 BUSINESS 图 lint 基线）。
- [x] B11（§11.11）编译产物含扁平 body 表/订阅表/定时注册/流契约/快照 slot/执行计划。
  落点：compile_view（任务 3）+ 底部编译产物页签（任务 11）；测试：CompileViewTests；冒烟：产物六表展开。
  结果：compile_view 六段（body_table/subscription_table/timer_registry/stream_contracts/snapshot_slots/execution_plan）+ 底部编译产物页签六折叠表（首次两表展开、令牌守卫）（CompileViewTests/BottomPanelAnchorTests 全绿）。
- [x] B12（§11.12）观测叠加默认关闭、只读、只消费引擎事件与快照；不是监控台。
  落点：观测覆盖层（任务 12：默认关、R 切换、只读徽章、开时启轮询关时停、数据 /api/telemetry+/api/lag+/api/graph）；冒烟：默认无叠加、R 开后徽章只读、再关。
  结果：DS.observe 默认关；R/命令面板/观测页签三入口同源 dsObserveToggle；setInterval 1.5s 单点轮询（唯一轮询点，rAF 恒 2）、关停 clearInterval+清叠加、离层停表；徽章只读（观测块 postJSON 零、getJSON 有，test_observe_readonly_no_writes 反证）；Task12AnchorTests 9 例全绿。
- [x] B13（§11.13）DSL/YAML 双向；表达式控制台可试算；批量编辑；命令面板。
  落点：yaml_codec（任务 4）+ YAML 入口（任务 12）+ 表达式控制台（任务 11）+ 批量编辑（任务 10）+ Ctrl+K（任务 10）；测试：YamlTests/ExpressionTests；冒烟：YAML 导出再导入图不变、多选批量改参、Ctrl+K 执行校验。
  结果：YAML 双向对话框（to_yaml/from_yaml）+ 表达式控制台（12 条历史）+ 多选批量（参数交集/订阅产出/折叠/对齐六钮+分布两钮）+ Ctrl+K 命令面板 13 命令；T12 冒烟 yaml 往返 29 行 from_yaml==原 DSL 严格相等；YamlTests 9/ExpressionTests 9/PaletteBatchAnchorTests 7 全绿。
- [x] B14（§11.14）发布可回滚、可迁移、可审计；引擎不变判据持续成立。
  落点：publish/rollback（任务 5）+ 前端发布/回滚操作（任务 12）；测试：PublishTests/ApplyTests；冒烟：发布→列表→回滚 digest 一致；A1/A2 复核。
  结果：发布 sha256 审计（version/created/digest/parent/note/operator）+ 回滚 digest 校验 + 前端发布/回滚对话框（版本列表审计字段、发布 note/operator、回滚 confirm 载草稿不自动挂载）；T12 冒烟 v1→列表→回滚 digest 一致→清队二次发布 v2 parent 链正确、不重复入账；PublishTests 8/ApplyTests 2/PublishRefactorQueueTests 3 全绿；A1/A2 已复核 ✓。

## C. 交付核验

- [x] C1 tests/test_designer.py 全绿（CatalogTests/DelayBodyTests/CycleTests/ValidateTests/CompileViewTests/ExpressionTests/YamlTests/PublishTests/ApplyTests/RefactorLogTests/WorkbenchAnchorTests/CanvasAnchorTests）。
  结果：22 测试类 147 用例全绿（含上列全部 + LinkLayoutAnchorTests/LibraryAnchorTests/InspectorAnchorTests/StateIoTimerAnchorTests/FoldRefactorAnchorTests/PublishRefactorQueueTests/PaletteBatchAnchorTests/BottomPanelAnchorTests/BottomSixTabsAnchorTests/Task12AnchorTests）。
- [x] C2 tests/test_m5_visual.py 全绿（含上调后的预算常量）。
  结果：82 用例全绿，预算常量 20446 精确命中。
- [x] C3 关键路径冒烟记录（B1/B3/B7/B12/B13/B14 各留一条）。
  结果：B1=空白新建→拖建→连线→校验链（T9 记录 184+190）；B3=建环→红虚线→一键插延迟→复验（T8 记录）；B7=promote→refactor 入账→demote 还原 delta {}（T10c 演练）+tmp 目录发布 2 条入账（T12）；B12=默认关→R 开徽章只读轮询→关停清叠加（T12 记录）；B13=YAML 导出再导入严格相等 29 行（T12 冒烟）；B14=发布 v1→列表→回滚 digest 一致→v2 parent 链（T12 冒烟 SMOKE OK）。
- [x] C4 终报：交付内容、测试结果、十四项落账、遗留边界（函数新增封存约束、套件 4 个环境性失败口径）。
  结果：终报已随收口交付（2026-11-23）；遗留边界：①用户新增函数族受 formulas/ 封存约束不在本变更内（函数=内置注册表引用）；②直连反馈环由设计器 detect_cycles 拦截不入全局 linter（保护 BUSINESS lint 基线）；③test_m6 xproc 4 例为沙箱命名管道环境性失败（当前全权限沙箱下不复现，收口跑 0 失败）；④流过滤/delta 基线在 DSL 无契约字段，由路由体/materializer 在图内实现（前端如实注记）；⑤叶子体定时不注册运行时（编译口径），运行时定时需保持复合体（前端警示）。
- [x] C5 完整运作实例＋截图证明（收口追加，零 ui 改动）：实例「时钟自驱脉冲链」六体一线贯通——E2E 通道全绿、工作台 9 截图、DOM 断言 32/32。
  落点：驱动脚本 `C:\Users\Public\dshtmp\e2e_instance.py`（后端通道全打）＋ `shot_instance.js`/`verify_shots.js`（CDP 截图与 DOM 断言；均放仓库外临时目录，不新增前端文件）；截图 `.trae/specs/free-design-workbench-v2/screenshots/01…09.png`（全 1656×858 有效 PNG）。
  实例结构：clock.source(1.5s 自驱)→pulse.chain(复合体：pulse.mapper+pulse.scan，含子体定时 5s)→pulse.count/pulse.signal.grp→pool.candidate(容量 5/过期 4s)→pool.sink；泳道+便签+嵌套深度 2；含 ctl 控制流满足引擎隐式挂载契约。
  E2E 结果（2026-11-23 11:12）：环反例 validate 拦截 ✓；v1 编译体表 7 行 ✓；表达式试算=42 ✓；YAML 往返 5396 字符严格相等 ✓；apply v2 挂载 6 体 ✓；14s 遥测真实推送 clock.time/pulse.mapped/pulse.delta/pool.command/pool.snapshot=9/9/11/9/7 ✓；定时触发滞后 count 24 样本 ✓；发布 v2 digest 61ae0652…（parent→v1 63c70e11… 审计链）✓；promote 重构记录入账（等价性/语义差异自动生成）✓；回滚 digest 一致 ✓；顶层连线推导 5 条（画布数据源）✓。
  DOM 断言（32/32，观测 seq=4 errs=0）：设计层六卡+顶栏 10 钮+连线 10 元素（5 边）+状态栏「节点 6 · 边 5」+深度 2；复合体检查器（id/容器徽标/折叠态）+卡面「2 子体」折叠行；编译六表；重构 promote+等价性；Ctrl+K 13 命令；观测徽章 3 枚（诚实原则：仅目录命中体收发+池滞后）+连线流速 5 条 0.7/s 级；发布对话框 v2 审计字段；YAML 导出 7031 字符。
  截图证据：screenshots/01-ops-deck.png（运行态甲板六模式）｜02-designer-canvas.png（设计层：六卡/五边/泳道/便签/状态栏计数）｜03-inspector-composite.png（pulse.chain 复合体检查器身份页）｜04-compile-tab.png（编译产物六表）｜05-refactor-tab.png（重构日志 promote 记录+等价性语义）｜06-palette.png（Ctrl+K 命令面板）｜07-observe-overlay.png（R 观测叠加：徽章+流速标注）｜08-publish-dialog.png（版本列表 v1/v2 审计+回滚）｜09-yaml-dialog.png（YAML 导出对话框）。
  连线口径如实标注：画布连线=顶层 produce×subscribe 显式声明推导（与 demo 图同惯例）；叶子体声明经 _apply_common 与工厂默认同值（无语义变化），复合体顶层声明编译不消费（`_factory_composite` 不读 subscribe/produce，端口由子体派生）——声明仅画布推导消费，引擎行为与不加声明时逐字节等价（E2E 遥测断言复证）。

## D. 运行态镜像缺陷（T31「设计完成的东西不用运行吗」发现）与修复

- [x] D1 缺陷：`System.graph()` 的 cards 按**静态 CARDS 目录**构建——应用自定义设计后，运行甲板仍显示 91 张业务目录卡，设计实例在运行态不可见（观测徽章仅目录命中体点亮）。
  病根：run.py graph() 原以 `for card in CARDS` 产卡，与 `engine.body_table` 挂载态脱钩。
  修复（run.py:1630-1714；engine/sdk/formulas/ui 四边界零改动，app.js 4398 行恒定）：cards=**挂载图镜像**——目录卡按 CARDS 顺序保留（业务甲板逐字节不变，离线探针 91 卡同序复核）；目录外体经 TYPE_META 派生（名=label‖体默认名；列=domain∈11 列则用、否则 id 前缀开派生列 key==title；role/shape/desc 同源派生，composite/pool/entity 保有形状）；`sys.timer.control` 不展卡；columns=用到的列＋派生列（v2 实例：时钟·信号·pulse·pool）。
  测试：`tests/test_designer.py::GraphMirrorTests` 2 例锁死行为——设计镜像（apply 后 cards==设计体、派生卡 26 字段完整、列派生正确）＋业务不变性（91 卡 CARDS 同序、columns==COLUMNS）。
  全套件：2026-11-23 修复后收口跑 `PYTHONUTF8=1 python -m pytest tests/ -q` → **1455 passed, 222 subtests passed in 999.12s，exit 0，0 失败**（基线 1453+2）。
  在线实证（8801 新代码重启＋应用 v2 实例）：`/api/graph` bodies 7 / cards 6 / 4 列（时钟·信号·pulse·pool）全 active；运行甲板 4 列 6 卡实时计数（state B·调用 N），设计画布 R 观测六设计体徽章全亮（收/发计数＋pool.candidate 真实池滞后 0.048s×4）。
  截图：screenshots/10-run-deck-designed.png（运行甲板=设计实例）｜screenshots/11-designer-observe-designed.png（设计画布观测叠加全亮）。
  会话工件保全：artifacts/designs/{1,2,manifest}.json 与 artifacts/refactor/design-*-promote.json 移存本目录 evidence/（真实 artifacts 目录清空；PublishTests/RefactorLogTests `not_polluted` 守卫随全套件全绿复证）。

## E. 界面统一体（T32「深度开发原则：动态图/设计画板本身也是统一体」）

- [x] E1 病根与本体：引擎+统一体之外，界面曾是裸 DOM——运行甲板（动态图）与设计画板的视图状态游离在引擎之外，与「一切皆统一体」的深度开发原则相悖。
  方案：新增体类型 `view`（界面视图）——**视图状态即引擎状态**：`{"revisions":N,"ops":N,"cards":{id:{x,y,folded,col}},"deck":{mode,focus,zoom}}`；命令走订阅流（kind 白名单：`view.layout` 批量/单卡坐标、`view.deck` 面板态、`view.reset` 回种子；未知 kind 忽略不动账）；变更计数 revisions/ops；有应用即产出 `view.changed {revisions,ops,card_count}`；`params.layout` 为种子（DSL=种子，运行演化在引擎，无双源）。
  落点：bodies/view.py（ViewBody，五段 fn 契约）；config/graph.py `_factory_view`+注册（缺 command_stream 报 ConfigError）；config/designer.py TYPE_META["view"]（label 界面视图/domain common/订阅产出提示）；config/slots.py S 槽 +("ops","revisions")、V 槽 +("cards","deck")——**"rev" 子串模式被否**（business prev*/rev* 8+ 键会被误归，改全词 revisions）。
- [x] E2 入口与闭环：run.py 新增 `System.submit_event()`＋`POST /api/event`（未知流 400；与命令面板同锁同总线）；ops.js `dsDragEnd` 卡片落点收集 `uiLedger` 后 fire-and-forget `postJSON("/api/event",{stream:"ui.command",kind:"view.layout",payload:{cards}})`（无该流/无界面体 400 静默；**单一源点**：dsl.design.nodes 写回=持久层，ui.command=运行账本，一次落点双写）。
  预算：ui 四文件恒定 4 文件；总量 20446→**20455**（+9 ops.js；docstring 增量链新头「界面统一体上调 +9」；test_m5_visual 预算断言 20455 复核）。
- [x] E3 测试：tests/test_view.py 17 例全绿——ViewBodyTests（布局补丁/deck 合并白名单/reset 回种子/种子隔离/未知 kind 忽略/无 change_stream 只记账/非法 layout ValueError×2/六槽归类/S 槽模式不误归 prev*）＋ViewFactoryTests（注册表==TYPE_META 全字段一致/domain common/编译挂载）＋ViewSystemTests（submit_event 流转/未知流 KeyError/graph 镜像派生列 ui）。targeted：view/slot/designer/visual 289 passed + 191 subtests 全绿。
- [x] E4 全套件：2026-11-23 收口跑 `PYTHONUTF8=1 python -m pytest tests/ -q` → **1471 passed, 223 subtests passed in 324.58s，exit 0，0 失败**（较 D1 基线 1455+222 净增 16 例）。
- [x] E5 实例与在线实证：evidence/designs/3.json（v3=v2＋ui.command/ui.changed 流＋ui.view 体，7 体 12 流，种子 6 卡同 v2 画布坐标）；8801 应用 v3 后 `view.layout`/`view.deck` 直发——S 槽 revisions/ops 记账、V 槽 cards(6 键)/deck(3 键) 可见、ui.view 卡列 ui 派生列、双命令同批→单 view.changed（批内合并语义正确）。
- [x] E6 E2E 浏览器实证（headless Edge＋CDP；页面内真实 PointerEvent 序列驱动既有处理器链）：拖拽 pulse.count 卡头→落点 (464,416)——design.nodes 写回 ✓；`view.layout` 入总线（ui.command pushed 4→5，设计层 MODES.pause 暂停泵命令排队 ✓）；回运行层泵投递→ui.view 记账（**S 槽 revisions 3→4、ops 4→5**）、调用窗 iteration 6931→7616、`view.changed` 产出（ui.changed 3→4）✓。
  截图：screenshots/32-run-deck-ui-view.png（运行甲板 ui 派生列·界面视图卡）｜screenshots/32-designer-canvas-drag.png（画板拖拽后落点）｜screenshots/32-run-deck-ui-view-after.png（回运行层·记账后的界面视图卡）｜数据 screenshots/32-e2e-result.json。
  语义收获：设计层暂停泵时命令在总线排队、回运行层即投递——界面事件与业务事件走**同一条**引擎管线，六槽看板对界面体的记账与对业务体的记账同构。
