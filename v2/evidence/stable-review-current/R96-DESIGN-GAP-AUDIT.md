# R96 设计差距闭环记录（ControlEvent 真实运行语义 + 定义级可逆事务 + 30 份文档复核）

- 唯一事实源：`docs/*.txt`（30 份原始设计文档）；本轮 **未修改 docs、未新建第二清单、未重封 locks、未代签人类审批**。
- 起始 checkpoint：`5cad3d8`（R95 审核包）；R96 代码改动：
  - 新增 `v2/runtime/control.py`（ControlPlane）
  - 修改 `v2/workbench.py`（Control 运行期 API + 历史事务快照 config/layout/candidates + `_record_transaction` 接入定义级 API）
  - 修改 `v2/terminal/server.py`（GET/POST `/api/workbench/control`）
  - 修改 `v2/terminal/static/design-workbench.js`、`workbench.css`（禁用/启用真实 ControlEvent API；撤销/重做同步运行态；卡片可见积压/回放运行态徽标）
  - 新增 `v2/tests/test_r96_control_and_history.py`（8 条回归：含 layout/control 并发原子写回归）
- 当前状态：**DRAFT_UNSIGNED / RC / 非稳定版**；不宣称稳定版或设计全部达标。

## 一、R95 未完成边界的真实关闭（本轮代码改动）

| 编号 | 设计依据 | R95 真实边界 | R96 实现 | 可执行验证 |
|---|---|---|---|---|
| R95-OPEN-1 | `deepseek_txt_20261209_b4af19.txt` L79（MetaBody 订阅 ControlEvent 启用/禁用/热更新）；`deepseek_txt_20261123_100f4f.txt` L150 M11（control 模块关闭不接受 Control 事件）；`deepseek_text_20261107_8121c1.txt` L1254-1255（业务统一体禁用/暂停时池事件积压与恢复；v0.5 注：背压/丢弃策略）；`deepseek_text_20261107_afe26b.txt` L83（`cat=Ctrl`） | 禁用仅画布持久化 `layout.resources.disabled`，不改变引擎执行；无 ControlEvent | `ControlPlane`：**不改冻结引擎**（`v2/engine` 与 core 保持 R6 基线），运行时替换 `BodyInstance.fn` 为门闸；禁用时 fn 不执行，事件进入有界 `deque`（容量满按背压/丢弃策略丢最旧并累计 `dropped`），回减 `counters.in` 使 `in` 只计已处理；启用时在 `engine._deliver_lock` 下恢复原 fn、按序回放积压、经 `_state_transition`/`_envelope`/`publish` 发布真实产出并写 `record_op`/`deliveries`/`counters`；每次 disable/enable/hot_update 发布真实 `Control`/`ControlEvent` 到 `engine.to_bus` 并记录历史；M11 关闭时返回 `WB-CTRL-TERM` 拒绝控制；`hot_update` 校验、登记 `control_overrides` 并发布 ControlEvent。Workbench 提供 `control()` + HTTP GET/POST `/api/workbench/control`；`layout.resources.disabled` 与运行态同步；UI 右键禁用/启用调真实 API，卡片显示 `积压 N` / `已恢复 回放N` 运行态徽标；画布撤销/重做串行同步运行态。 | `pytest -q v2/tests/test_r96_control_and_history.py`：8 passed in 13.03s；真实 Chromium probe `r96_08b`（禁用后真实积压≥1、fn 为门闸、undo 触发真实 enable 且回放≥1、redo 再次禁用、页面无错误）；证据见下 |
| R95-OPEN-2 | `docs/deepseek_txt_20261123_2962bd.txt` H21（撤销/重做覆盖所有编辑）；`docs/deepseek_txt_20261122_72340c.txt` L119；`docs/deepseek_txt_20261123_8c4c78.txt` §4.1 Definition API | 画布历史只覆盖本地画布/资源；`connect`、`deleteDefinition`、已发布体批量 patch（`updateDefinition`）未纳入可逆历史 | 服务端历史快照升级为 `{config 文本, layout/audit layout.json, candidates base64}` 的完整事务；新增 `_record_transaction` 并接入 `connect`、`definitions_api` 的 `createDefinition`/`updateDefinition`（批量 patch 的每次调用均记录为可逆事务）/`deleteDefinition`；`undo`/`redo` 恢复 config+layout+candidates，校验失败回滚完整当前状态；发布流程历史也兼容捕获 layout/candidates | `test_connect_is_reversible_transaction_and_undo_redo_restores_edge_layout`、`test_update_definition_batch_patch_entries_are_reversible`、`test_delete_definition_is_reversible_transaction` 通过；真实 HTTP edge 走 `workbench_ops.designer_event_action` → `Workbench.connect` |

## 二、30 份设计文档逐份复核（H1–H25 / 原始条款）

复核口径：每份文档按标题/条款逐份对照现有实现与可执行证据；本轮 R96 直接关闭或新增验证的条款在“R96 复核”中标注，其余条款引用既有自动测试/审计结果（不把测试全绿冒充设计全部达标；治理门禁单列）。

| # | 设计文档（docs/*.txt） | 复核条款/主题 | R96 复核与证据 |
|---|---|---|---|
| 1 | `deepseek_text_20261107_12da4c.txt` | v0.2 强制可视化 + S0–S8 分步实施 | 可视化强制规则/调试开关/验收；全量 pytest 的 visualization 用例 + 强制可视化 32 步（原 30 步 + R96 运行态/定义级历史 2 步）重录覆盖 |
| 2 | `deepseek_text_20261107_8121c1.txt` | v0.7 需求修订稿（含禁用/暂停池积压问题 20 L1254-1255） | R96：ControlPlane 禁用门闸/有界积压/启用回放；单测 + R96 probe 真实运行验证 |
| 3 | `deepseek_text_20261107_afe26b.txt` | v0.5 系统/容器定义（cat=Ctrl 控制事件 L83） | R96：发布真实 category=Control/kind=ControlEvent；测试断言 event category/subject/seq |
| 4 | `deepseek_text_20261107_f3b594.txt` | v0.5 讨论记录/容器分类/功能算子/可观测 | 引擎/统一体/设计时/可视化硬约束；既有协议与全量测试复核 |
| 5 | `deepseek_text_20261109_27e47a.txt` | v1.4 统一体唯一设计规范（八元组、六槽、五段 fn） | 既有五段/八元组测试；R96 不新增节点类型，ControlPlane 仅换 fn 槽门闸 |
| 6 | `deepseek_text_20261111_31e20d.txt` | v1.0 统一体专用可视化分步实施（E/N/O/T/U/P/F） | ENOT 面板与实例可视化监听器；强制可视化 32 步重录复核 |
| 7 | `deepseek_txt_20261122_72340c.txt` | v2.0 自由设计工作台（缩放/小地图/框选/右键/多选/撤销） | R95 已关闭 P1-UI-4/5/6；R96 禁用/启用改真实 ControlEvent API + 运行态徽标 + undo/redo 同步，R96 probe 复验 |
| 8 | `deepseek_txt_20261123_100f4f.txt` | v4.0 完备性/骨架/模块开关（M1–M11，M11 control L150） | R96：M11 关闭拒绝控制事件（WB-CTRL-TERM）；ControlPlane `_modules` 兼容 modules/body_config；自动测试覆盖 |
| 9 | `deepseek_txt_20261123_2962bd.txt` | v6.0 人工界面完整度（H1–H25 L290-314） | R96：H21 定义级 API 可逆事务；H1/H7/H9/H14 等经 R96 probe/定向测试复核；按钮/协议审计见下 |
| 10 | `deepseek_txt_20261123_361760.txt` | v3.0 设计器深度原则（统一体即设计器本体的同构引擎） | 既有 designer 统一体同引擎测试；R96 控制 API 走 workbench/server 配置层，不改引擎 |
| 11 | `deepseek_txt_20261123_8c4c78.txt` | v5.0 生命周期/注册表/Definition API（§4.1） | R96：definitions_api create/update/delete + connect 纳入可逆事务；批量 patch 每次 updateDefinition 可撤销/重做 |
| 12 | `deepseek_txt_20261209_23e3de.txt` | v9.0 元统一体体积控制（代码常数/资源线外置） | 既有行数预算/资源测试与全量 pytest；R96 新增逻辑在 runtime/control 与 workbench，不引入外部层 |
| 13 | `deepseek_txt_20261209_3723b4.txt` | v8.0 元统一体自配置实施计划（自举/管线/四入口） | 既有 meta-body 自配置与四入口测试；R96 新 API 通过 Workbench 入口统一暴露 |
| 14 | `deepseek_txt_20261209_549a15.txt` | v11.0 系统总纲（公理/系统全景/引擎常数） | R6 引擎核心冻结校验仍通过；R94 性能门禁与全量 pytest 复核 |
| 15 | `deepseek_txt_20261209_59ef69.txt` | v10.0 固定协议组合器（8 种协议完备性） | 既有协议 UI 审计（R95 60/60 dead 0）与协议自动测试；R96 未改协议/端口约束 |
| 16 | `deepseek_txt_20261209_b4af19.txt` | v7.0 元统一体生成器唯一实体（ControlEvent 订阅 L79） | R96：Control 类事件发布到 engine.to_bus + 控制面事件历史/HTTP GET 状态；热更新登记 control_overrides 并发 ControlEvent |
| 17 | `deepseek_txt_20261211_339f28.txt` | v15.0 AI 可控开发：配置驱动、原子事务 | 既有 AI 采纳/拒绝只改定义测试（test_h_wb_backend_depth）；R96 定义级事务历史增强回滚能力 |
| 18 | `deepseek_txt_20261211_4126f2.txt` | v16.0 可视化继承（共性层固定 + 个性插槽） | 既有 ui 继承/模板可视化测试与强制可视化录屏复核 |
| 19 | `deepseek_txt_20261211_5000de.txt` | v17.0 配置/功能/实例三层可视化（ui 字段） | R96 卡片新增 ControlEvent 运行态徽标属于实例可视化真实数据；probe 断言积压/回放文本 |
| 20 | `deepseek_txt_20261211_52247c.txt` | v13.0 测试即统一体（五层测试能力） | 既有 test.runner 统一体与测试面板；R96 定向测试 8 条 + 全量 848 passed 复核 |
| 21 | `deepseek_txt_20261211_c3c7a3.txt` | v18.0 开发即可视化：改配置=画布变 | R96 UI 禁用/启用真实响应立即更新卡片状态/徽标；probe 截图与 DOM 断言 |
| 22 | `deepseek_txt_20261211_dccfef.txt` | v12.0 综合实施计划（CI 强制） | R1–R7 CI 复核；test-first manifest 205 entries / 0 violations |
| 23 | `deepseek_txt_20261211_e6f37a.txt` | v14.0 元统一体自锁防篡改 | 未改 docs/locks/审批；P0 LOCK_MISMATCH 与人类审批独立列示，不伪造 seal |
| 24 | `deepseek_txt_20261212_200115.txt` | v20.0 统一体化学语言 | 既有结构/回路约束测试与全量 pytest；R96 不改变骨架与协议 |
| 25 | `deepseek_txt_20261212_25e7c7.txt` | v25.0 结界/电子排布边界 | 既有结界/协议/测试生活环境三分测试与可视化复核 |
| 26 | `deepseek_txt_20261212_379502.txt` | v22.0 协议全空间（静态/动态过程空间） | 既有协议全空间测试与协议 UI 审计；R96 未改协议规则 |
| 27 | `deepseek_txt_20261212_538578.txt` | v23.0 结界空间：协议阵法/UI色身/测试生活环境 | 强制可视化 32 步录屏 + 测试分层/生活环境证据复核 |
| 28 | `deepseek_txt_20261212_b6a88e.txt` | v24.0 可视化进元统一体（ui/fn/渲染同引擎） | 25ms 性能门禁测试与配置变更渲染帧；强制可视化录屏复核 |
| 29 | `deepseek_txt_20261212_e364b5.txt` | v19.0 生成式协议（一份协议替代约束堆） | 既有协议生成/校验测试与全量 pytest 复核 |
| 30 | `deepseek_txt_20261212_fd6d81.txt` | v21.0 协议完备（覆盖全部可能） | 既有协议完备测试/claims 审核；R96 保持协议与端口校验不变 |

## 三、H1–H25 界面完整度矩阵逐条复核

依据 `docs/deepseek_txt_20261123_2962bd.txt` L290-314；复核方式：现有真实浏览器/按钮/协议/API 证据 + 本轮 R96 probe（15 步）与自动测试。R96 不改变 H24/H25 约束（未改引擎、未改骨架/契约，新增能力落在 runtime/control 与 workbench/server/UI 配置层）。

| 条目 | 要求摘要 | 复核结果与证据 |
|---|---|---|
| H1 | 不写代码/不读 YAML/不开终端完成创建→发布→回滚→审计→协作 | 既有按钮审计 82/82、协议 UI 审计 60/60、R96 probe 真实 UI 操作与后端响应 |
| H2 | 所有 Definition API 有界面入口，无 CLI-only | 既有 test_h2_cli_exhaustive + R96 定义级 API 事务（connect/update/delete）有 UI/HTTP 入口 |
| H3 | 配置只在检查器/表单完成 | 既有检查器 8 页签/表单测试与真实 probe 复核 |
| H4 | 模块开关依赖提示/影响提示/确认生效 | 既有 M1–M11 模块开关测试与 M11 Control 拒绝对照（R96） |
| H5 | state schema 表单/向导，无需手写 | 既有 state schema 编辑器/向导测试（全量 pytest） |
| H6 | 订阅/产出端口连线或表单，流契约自动草稿 | R95 批量连线/R96 probe 真实 `/api/workbench/edge` 响应 ok/already_configured |
| H7 | 定时表单；next_trigger 只读；动态改周期有 Control 入口 | 既有定时面板/定时器堆测试；R96 hot_update ControlEvent 可登记并发布（参数生效仍需候选→发布） |
| H8 | 折叠/展开/提升/降合入口；提升/降合重构记录 | 既有右键/双击/菜单测试；R96 probe 回归右键菜单完整项 |
| H9 | 校验实时+全量；定位/建议/安全一键修复 | R95/R96 probe 查看问题真实 validateDefinition 底栏 issues 输出 |
| H10 | 测试分层显示；一键跑；失败含输入/期望/实际/diff | 既有 test_layers/失败详情测试与顶部测试阶段真实调用 |
| H11 | 生成目标/产物预览/哈希比对；生成物只读 | R96 probe 生成物/快照右键入口；既有生成只读测试 |
| H12 | 审查同屏定义 diff/生成 diff/风险/测试 | 既有 review/diff 后端测试（test_h_wb_backend_depth）与审查阶段 |
| H13 | 发布向导/门禁/回滚点/发布说明；门禁阻断定位 | 既有发布门禁与发布流程测试；R96 未绕过 gate |
| H14 | 回滚一键、自动重生成、审计记录 | R96 服务端 undo/redo 对 connect/definitions 恢复 config+layout+candidates；既有版本回滚 |
| H15 | 审计时间线可筛选/跳转 | 既有 audit/diff 后端与审计时间线；R96 事务记录进入历史 |
| H16 | 协作评论/任务/变更集/锁定 | 既有 collaboration multirole 持久测试（test_h_wb_backend_depth） |
| H17 | AI 面板常驻/卡片浮层/一键采纳拒绝只改定义 | 既有 AI adopt/reject 测试与 AI 面板；R96 事务历史可撤销采纳 |
| H18 | 命令面板覆盖所有操作；全局搜索定位 | 既有 command palette/global search 后端测试与按钮审计 |
| H19 | 底部问题/测试/diff/产物/定时/快照/审计/协作齐全 | R95 按钮审计、R96 probe 查看问题/定时器堆页签回归 |
| H20 | 状态栏显示校验/测试/生成哈希/发布状态 | 既有状态栏渲染测试与真实页面审计 |
| H21 | 撤销/重做覆盖所有编辑；自动保存；崩溃恢复 | R95 完整画布编辑栈；R96 服务端可逆事务覆盖 connect/create/update/delete（含批量 patch）；R96 单测 3 条 + probe undo/redo 运行态同步 |
| H22 | 面板折叠/拖拽/停靠；布局按用户保存 | 既有底部面板拖拽/最大化/折叠测试 + layout 持久化 |
| H23 | 同一卡片语法贯穿所有模式，无专用图形语法 | 既有共享卡片语法/协议设计视图测试与截图复核 |
| H24 | 界面本身是统一体（设计/渲染/输入/校验/测试/生成/审查/发布/审计同引擎） | test_h24_ui_components_on_same_engine + R96 控制 API 不改引擎/骨架/契约 |
| H25 | 新增界面功能只新增统一体或视图统一体，不改引擎/骨架/契约 | R96 未改 v2/engine 核心与 v2/core 冻结；ControlPlane 在 runtime 层，UI 走 workbench/server 配置层；CI R6 复核 |

## 四、R96 实测证据（待填）

- 全量 pytest：**848 passed**（`pytest --collect-only` 收集 848；按收集顺序 20 个独立 pytest 批次串行执行、单一进程、无录屏/审计并发，20 批全部 exit 0；合并日志 `v2/evidence/stable-review-current/pytest-r96-full.log`，末尾 TOTAL: 848 passed）
- R96 定向自动测试：**8 passed in 13.03s**（`v2/tests/test_r96_control_and_history.py`，含真实 ControlPlane 积压/回放/ControlEvent/M11/workbench API/connect/updateDefinition 批量 patch/deleteDefinition/UI 静态契约/control+layout 并发原子写）
- 真实浏览器交互审计：**67/67 步全部通过，page_errors=[]**：R93 26/26、R94 12/12、R95 14/14、R96 15/15；R96 probe 实测禁用 backlog_depth=1→undo enable 回放、fn 门闸恢复、controls HTTP 200/ok、卡片徽标“积压 1”→“已恢复 回放2”、定义级批量 updateDefinition 候选与查看问题真实 validateDefinition
- 按钮审计 / 协议 UI 审计：**按钮 82/82 有反应，dead 0；协议 60/60 有反应，dead 0，page_errors=[]**（`ui-audit/button-audit.json` / `protocol-audit.json`，已汇总进 `interaction-audit/interaction-summary.json`）
- 真实引擎/新实例运行验证：**6/6 PASS**（`verify_engine_r96.py`，证据 `v2/evidence/stable-review-current/engine-verify-r96.json`）：独立临时实例真实 `engine.step()` 禁用后积压 8、in 不增长；启用回放 8/产出 8；二次独立 spawn 17 体正常消费；新统一体候选创建+生成候选产物；`deleteDefinition` 撤销/重做真实恢复配置
- 强制可视化录屏：**32/32 步通过，errors=[]**；H.264 / yuv420p / 1440x900 / 25fps，500.28s；URL `https://aka.doubaocdn.com/s/EqGtwvbmhq`；`visual-grammar/visual-grammar.json` 绑定代码提交 `d45ab97`；新增实机步骤包含运行期禁用/积压/ControlEvent、撤销启用回放、卡片徽标、Definition API 批量候选 + 两次后端 undo + 两次 redo
- 审核包：`HUMAN-REVIEW-PACKET.html` / `SUMMARY.md` / `MANIFEST.json` 重建（仍为 DRAFT_UNSIGNED / RC / 非稳定版）
- Windows 同步与本地 Edge 复验：**10/10 PASS，page_errors=[]**（`verify_local_r96.py` 真实 msedge headless 访问 `http://127.0.0.1:8787/`；覆盖 5%–400% 缩放、小地图绘制/点击平移、空格仅平移视图、框选、多选连线真实 `/api/workbench/edge`、右键完整菜单、运行期禁用积压→撤销回放→redo 禁用、查看问题真实 API、拖动完整画布 undo/redo、页面无错误；证据在 `C:\Users\admin\DoubaoWork\chats\2026-12-25\new-chat\local-evidence\R96-windows`）
- Windows 复验发现并修复真实竞态（R96 fix 提交）：撤销/重做中 `restoreCanvasSnapshot` 的运行期 control 同步未等待即 `persistCanvasState`，慢响应下旧布局响应会覆盖 redo 后的 `disabled` 状态；修复为收集 `ctrlPromises` 并在 undo/redo 中 `await restoreCanvasSnapshot` 后再持久化，补静态契约断言后 R96 定向 **8 passed in 22.43s**、manifest 205/0 违规、Windows Edge 10/10。
- 治理门禁：P0 人类审批仍待人类签署；LOCK_MISMATCH、claims 4 OPEN（#40/#42/#44/#69）客观存在，未代签/未伪造 seal；不以此停止 R96 代码迭代。

## 五、结论

R96 在 checkpoint `5cad3d8` 上落下真实代码：ControlEvent 进入引擎/运行期真实语义（禁用门闸、积压丢弃策略、启用回放、真实产出与控制事件、M11 拒绝、运行态可见徽标与 HTTP GET/POST），并把 `connect` / `deleteDefinition` / `createDefinition` / `updateDefinition`（含批量 patch 单次调用）纳入可逆事务历史；同时逐份复核 30 份 `docs/*.txt` 与 H1–H25，并继续以真实浏览器/真实引擎/录屏/审核包/Windows 本地复验闭环。状态仍为 **DRAFT_UNSIGNED / RC / 非稳定版**，不代签审批、不伪造 seal、不改 docs。
