# 重建 UI：RenderFrame 驱动、符合设计文档、不同功能不同对象不同可视化

## 背景与判定

上一轮《UI 界面设计约束清单》确认当前主界面 `v2/ui/program_workbench.html` 不是设计文档要求的 RenderFrame 消费端：浏览器直接取 `/api/state`，在客户端用字符串 hash 计算 `schemaColor`/`eventShape`/`portClass`，自行拼 DOM/SVG 和固定时长 `<animateMotion>` 假粒子；所有对象共用同一种卡片与圆点，未实现 v25 三层结界空间、v23 色身派生规则、v17 固定字段区、v24 元统一体 fn 渲染归属、v1.0 ENOT/U/P/F 调试可视化、H1–H25 人工界面。

本变更重建 `v2` 主工作台，使显示终端成为常数消费者：服务端元统一体 fn 产出完整图元增量帧，浏览器只按图元类型画像素、处理命中和发送用户意图。

## 目标（必须可验证）

- R1 单一视觉通道：`program_workbench.html` 不再请求 `/api/state` 或 `/api/events`，画布、检查器、状态栏、工作流面板内容只从 `/api/render-events` 的 RenderFrame 帧及其 `ui` 视图载荷获取；浏览器不含 `schemaColor`/`portClass`/`eventShape`/`derive_properties` 等业务视觉计算。
- R2 渲染归属：`v2/meta/render_frame.py` 的元统一体 fn 是图元唯一生成者；`build_primitives` 纯函数，输入配置、运行态、问题与界面视图，输出图元字典；`diff_primitives` 产出 add/update/remove/move；不依赖 AI/浏览器/网络。
- R3 不同功能不同对象不同可视化：按 `derive_properties(body)` + `fn`/`category`/`modules` 的纯函数 `visual_profile` 区分类别并给出**不同轮廓、色板、边框、徽标、内部区块布局**，不使用字符串 hash：
  - 源（纯源）：右向箭头轮廓、绿色、上箭头徽标；
  - 汇（纯汇）：漏斗轮廓、橙色、下箭头徽标；
  - 池（纯池）：叠层圆柱轮廓、紫色、容量条徽标；
  - 算子（纯算子）：六边切角轮廓、青色、菱形徽标；
  - 定时统一体：圆角时钟轮廓、金色、时钟环；
  - 有状态统一体：双线记忆卡、蓝绿色、记忆条；
  - 复合统一体：双线文件夹容器、蓝色、嵌套子体区；
  - 延迟：沙漏轮廓、琥珀色；
  - 视图/看板：显示器轮廓、粉色、眼睛徽标；
  - 协议侧函数（validator/compiler/renderer/test_runner/log/designer/dashboard/dynamic_graph）：盾牌/齿轮/画笔/烧瓶/卷轴/铅笔/雷达等互不相同的轮廓与色板；
  - 通用：圆角矩形中性色。
- R4 视觉语法总表：`schema` → 固定色板（Bar/Factor/Feature/Signal/Order/Fill/Time/未知明确映射，非 hash）；事件 kind → 粒子与徽标形状；端口族 A–I → 锚点形状；`payloadSemantics` → 线型（snapshot 实线/delta 点线/command 虚线/bypass 细点线）；背压 → 端口边框（block 实线/alert 点线/drop 双线）；连线粗细按真实流量；粒子数量/速度来自真实计数与 reactivity，无事件不画粒子，不使用固定时长假动画。
- R5 卡片固定区：每个统一体卡片包含标题/角色/测试点/描述/问题/版本、左侧输入端口与 in 计数、右侧输出端口与 out 计数、state 区（参数摘要、窗口填充度、最近输出、耗时）、fn 标签、定时徽标与倒计时环、children 折叠/嵌套控件、异常红框/警告文字、断点标记；v23 色身 C1–C15 元素按配置存在或显示“—”，不隐藏位置。
- R6 三层结界空间：画布最外；协议汽泡为画布上最大嵌套区域，色身为汽泡内中层，生活环境为色身内层；卡片按校验/色身/运行测试结果放在对应层内，协议不通过的配置以红色被拦卡片留在汽泡外并标注违规规则；三层与卡片的嵌套关系是真实世界坐标图元，不是文字弹层。
- R7 H1–H25 关键交互：画布无穷世界坐标、滚轮缩放/拖拽平移/卡片拖拽移动、点击选中、右键新建（统一体/事件/流/函数/分组/层/便签）、折叠展开、检查器表单（参数、state schema、订阅/产出端口、11 模块开关及依赖/影响提示、timer、children、高级 JSON/DSL 双向编辑、复合理由记录）、底部工作流 8 面板（问题/测试/定义 diff/生成产物/定时器堆/快照差异/审计/协作）、AI 面板、命令面板 Ctrl+K 全局搜索、撤销/重做、发布/回滚、帮助/图例、模式切换、状态栏。
- R8 调试可视化：右侧开发者视图包含 E 事件追踪、N 引擎循环、O 统一体检查、T 定时器堆、U 六槽、P 端口、F 函数调用面板，展示服务端提供的真实运行数据，不以占位文本或假动画冒充。
- R9 与既有能力兼容：保留 `META_UI` 画布/四层/8 图元声明（可新增 polygon/ring/arc 扩展而不删旧项）；`meta_fn` 在无 ui 载荷两次同配置 ConfigChanged 时第二次 ops 为空；`/terminal` 固定显示终端与 `render_terminal.html` 保持兼容；工作流后端 API 与既有 session 方法不破坏。
- R10 自动验证：更新并新增 Playwright/单元测试，断言无 `/api/state` 与 `/api/events` 请求、无浏览器 hash 视觉计算、不同 role/fn 的轮廓类型与颜色不同、三层结界实际嵌套、端口/事件/线型/粒子契约、检查器写回、工作流面板真实数据、旧测试按新架构更新且不通过删除断言伪装通过。

- R11 工作台连续完善：中央视图支持 Draft/Validated/Generated/Tested/InReview/Published/Archived 七态切换（非设计态显示中央视图面板，不丢左右栏与上下文）；Ctrl+K 命令面板列出真实命令并保留全局搜索，搜索覆盖统一体/流/事件/校验问题/生成产物/设计资源/审计；审计时间线支持动作+关键词+操作者/来源组合过滤；发布按钮进入发布向导（门禁逐项、回滚点、发布说明写入审计）；检查器 state 定义 JSON 可编辑且非法 JSON 拒绝、关闭模块需勾选影响确认；底部工作流面板可拖拽改高并写入布局；定义流水线提供 14 个 Definition API 方法统一入口。全部显示数据仍来自 RenderFrame 帧，动作接口只作触发与 toast。
 
- R12 继续完善交互：左侧常驻可折叠 AI 建议面板 + 画布浮层建议卡（理由/风险/影响 patch 全部来自帧载荷，采纳/拒绝/定位走动作接口）；审查面板三栏同屏（定义 diff / 生成 diff / 风险）+ 测试结果 + 批准/拒绝/要求修改/指派决定持久化到协作记录与审计；左右栏可折叠并随布局持久化；问题行点击定位关联统一体、Ctrl+Enter 应用检查器修改；测试分层支持全部/仅失败筛选与失败计数。

- R13 资源配置与参数校验：左侧资源库展示统一体/流契约/事件字典/设计资源并支持统一搜索过滤；流契约与事件字典可在编辑器内真实新建/修改（名称、schema、payloadSemantics、version、backpressure、capacity、category、streams、payload JSON）并写回候选配置与审计；检查器参数行增加类型选择（auto/number/text/boolean/json）与即时错误提示，非法值被前端拒绝且不写回候选。

- R14 拖拽创建、快照元数据与协作交互：资源库提供七类可拖拽创建芯片（统一体/事件/流/函数/分组/层/便签），拖入画布按世界坐标创建并持久化位置；快照面板展示真实 engine.snapshot 元数据（body_id/版本/大小/哈希/父子/树摘要）并与当前版本对比；协作面板支持 @提及高亮、自定义锁定持有人、自定义变更集名称、任务完成/重开。

- R15 异常六规则真实可视化：由真实 counters/states/timer/test 数据推导有输入无输出持续3s、定时空转、流断开、state未初始化、测试失败、定时延迟六条异常；画布卡片按红/黄异常改变外框与测试点颜色、显示 C15 ⚠ 文本和底部异常条，流断开连线变红；问题面板展示异常列表并可点击定位统一体；无真实数据不伪造异常。

- R16 函数族/模板审批/State 向导/画布交互补齐（针对 VERDICT-117 的 D09/G08、E06、F04、C03/C16 PARTIAL）：
  - 函数族 A/B/C/D：声明的 `ui.functions` 在卡片“算”段下方生成按族着色标签图元（`card:<id>:fntag:<i>`，`tag=fnfamily:<族>`，`body_id`），A/B/C/D 使用不同颜色与标签；未声明不生成、不伪造。
  - FunctionTracer：开发者 F 面板展示函数族声明、四层加速（算法/实现/架构/硬件）、十项判定清单（逐项 PASS/FAIL/待声明，不伪造通过）、真实 `op_trace` 调用行（输入/流出/状态前/状态后/状态 diff/输出/耗时/增量命中/交叉验证/V 槽来源/迭代/超时降级）；无声明或调用显示“—”。点击函数族标签高亮该统一体及上下游 3 秒。
  - 模板继承与 ≥2 人审批：检查器只读展示继承的模板公共元素及扩展元素，继承元素不可删除；模板 ui 改动需填写审批人与扩展 slot，同一审批人重复签署被拒绝，1 人保持 pending、2 名不同审批人批准后写入候选 `visual_templates/<name>.yaml` 并写审计；不代签任何人类审批。
  - State 向导：检查器标签页（身份/函数参数/State/模板/端口/模块/定时/折叠/高级），EntityStore 字段向导（字段名/类型/默认值）、状态机（名称/状态集/初始态）、声明式迁移（from/to/rename/drop/set）与真实迁移回放（输出 applied/final_version/final_state，检测环路/重复迁移/非法 JSON）。
  - 画布交互：缩放 5%–400%；小地图点击/拖拽定位视口；Shift+点击多选与 Shift+拖拽框选；批量断点/禁用启用/删除/改参；空格拖拽平移、轻按空格暂停/继续动画并保留当前帧；0.1x–4x 调速（滑杆与 +/-）；悬停 tooltip 显示对象/层/链路/协议/函数族操作提示；插入子体并展开后子体作为画布卡片节点出现。

- R17 针对 VERDICT-118 的 P1/P2 收敛：
  - FunctionTracer 运行态度量：`v2/core/interpreter.py` 增加可选 `EXEC_METRICS` ContextVar，在真实 handler/语句/for_each 循环执行时累加 `execute_calls/statements/loop_iterations`（不设置时零行为变化）；工作台 `run()` 会话内包装 `body.fn` 采集 `profile_elapsed_ms/out_count`，按 body 调用顺序绑定到真实 `op_trace` 的 `runtime_metrics`；`timeout_degraded` 仅在真实耗时超过配置 `timeout_ms` 时为真，缺省不伪造降级；调用行不再回退声明迭代值，UI 明确区分 `声明迭代` 与 `运行迭代/语句/execute_calls/profile_source`，四层加速与十项清单标注 `declaration` 来源，不宣称独立 profiling。
  - 模板审批绑定：批准后的候选模板写入 `_approval`（审批 id、≥2 名不同投票人、批准扩展 slots、`slots_hash`）；`_load_templates` 仅加载具有 ≥2 名不同投票人且批准 slots 均存在于模板的覆盖文件；`upsert_body/update_body` 后端拒绝删除/覆盖继承模板元素的 `template_removed`/`removed_template_slots`/`delete_template_elements`/`template_remove` 键以及复用继承 slot id 的 `ui.extensions`，不再只依赖 UI 只读。
  - State 向导快照与负向：新增 `snapshot_save` 把真实运行态写入候选 `state_snapshots/<body>.json` 并写审计；`migration_replay` 支持 `use_snapshot`/`snapshot_id`，校验快照存在、id 匹配和内容类型；字段名/类型、状态机状态数、迁移 from/to、重复迁移、未知动作、无迁移回放、快照 id 不匹配均有负向断言；浏览器覆盖保存运行快照→留空输入回放持久化快照。
  - 画布/帮助/图例证据：浏览器断言小地图点击与拖拽定位、帮助弹窗打开/关闭、图例打开/文本、Shift+点击逐个多选、批量禁用/批量改参/批量删除真实写回候选配置。

- R18 针对 VERDICT-119 P2/PARTIAL 收敛：
  - E06 模板覆盖加载重算校验：`_load_templates` 对 `_approval` 中批准的 slots 取模板当前实际 slot 规范化后重新计算 `slots_hash`，与 `_approval.slots_hash` 和 `_approval.slots` 双向比对；未获批准的继承槽位必须与全局只读模板逐项一致；哈希被篡改、slot 内容被篡改、基底槽位被篡改均拒绝加载，恢复原样后重新生效。
  - F04 快照绑定引擎元数据：`snapshot_save` 在候选快照文件中附带真实 `engine_snapshot`（body_id/version/hash/size/parent/children，来自运行时 `eng.snapshot()` 行）；`migration_replay` 返回快照元数据中的 `engine_snapshot`，仍不把候选快照声称为可恢复引擎持久化库。
  - C16 容器聚焦/调暗/折叠与图例逐条：点击含子体的容器卡片进入 `containerFocus`，画布对该容器及子体外的卡片调暗；点击空白清除聚焦；新增可见 `−/+` 速度按钮与键盘 +/- 一致；图例面板按服务端 `ui.legend` 的 profiles/schemas/events/ports/sem 逐条渲染，浏览器断言 DOM 行数与服务端图例条数一致。
  - R1 手动刷新旁路收敛：工作台按钮不再 GET `/api/completion`、`/api/generate`、`/api/review`、`/api/test-layers`，统一 POST `/api/action` 仅返回 `{ok,action,issues}` 动作摘要，面板显示数据仍只来自 RenderFrame；后端保留旧 GET 供既有测试/外部兼容，但页面不再请求。

## 非目标

- 不修改 30 份 `docs/*.txt` 原始设计文档。
- 不代签 L5 人类审批，不伪造 seal/审批/审核结论。
- 不把旧 `design_workbench` 的轮询/旁路页面作为基线。
- 不清理既有未跟踪审核目录或用户文件。

## 验收

1. 单元：`visual_profile` 对所有类别输出不同 silhouette/palette；`build_primitives` 覆盖三层区域、多端口、多事件、定时环、异常帧；diff 增量正确。
2. 浏览器：打开主页面只出现 `/api/render-events` SSE 与定义/意图 API；画布出现至少两类不同轮廓卡片；点击不同对象看到对应数据；修改 limit 后卡片内容更新且帧到达 <100ms；三层结界可见且被拦卡在汽泡外；拖拽/缩放/右键新建/检查器/工作流面板/搜索/撤销重做真实生效。
3. 回归：定向测试通过，既有后端能力测试（human interface 后端、boundary layers、sync、meta visual ownership 更新后）通过；不宣称架构整体完成或设计全条款全部达成，逐条列出仍存差距。
