# 任务清单

- [x] T1 设计并实现 `v2/meta/render_frame.py` 视觉语法与图元生成：`visual_profile`、固定色板、端口族/事件/线型表、卡片固定区、三层结界、图元多边形/环/弧。
- [x] T2 扩展 `build_primitives` 与 `meta_fn`：接受 `ui` 视图载荷；输出增量 `ops` 与 `ui`；维护选中对象、工作流面板、引擎/调试数据；保持无 ui 时确定性。
- [x] T3 扩展 `WorkbenchSession` 渲染同步：把配置、运行态、问题、选中对象、校验/边界/完成/协议/工作流面板打包进 RenderFrame `ui`；提供 `/api/select`；主页面 SSE 只走 `/api/render-events`。
- [x] T4 重建 `v2/ui/program_workbench.html` 固定显示终端：Canvas 绘制全部图元（含 polygon/ring/arc/进度/文字/贝塞尔粒子），世界坐标平移缩放、命中测试、拖拽移动、右键菜单；DOM 检查器与面板仅从帧载荷渲染并发送定义 API 请求。
- [x] T5 检查器表单：身份/参数/状态 schema/订阅产出/模块 11 开关含依赖提示/定时器/children 折叠提升降合/高级 JSON-DSL/复合理由/版本快照；修复固定 id、缺失 `#inp-state`。
- [x] T6 工作流 8 面板 + 定义流水线 + AI + 命令面板 + 图例 + 帮助 + 状态栏 + 模式切换 + 撤销重做/发布/回滚；面板内容全部由帧 `ui` 呈现，操作接口仅作触发与 toast，响应不写入显示。
- [x] T7 调试面板 E/N/O/T/U/P/F 从真实运行数据生成帧 `ui` 内容；无数据明确显示“—”。
- [x] T8 更新 `v2/tests/unified/test_p5_meta_visual_ownership.py`、`test_p6_workbench_ui.py`、`test_p6_sync_and_completion.py`、`test_p6_human_interface.py` 等界面测试并新增视觉分类/结界/单通道断言。
- [x] T9 运行定向测试与全量相关测试，修复回归；记录仍未覆盖的设计条款（例如完整 10000 统一体视口性能、旧 401 文件恢复、复杂函数 DSL 全编辑）不做虚假完成声明。
- [x] T10 连续完善工作台：七态中央视图、命令面板（命令+全局搜索覆盖事件/问题/产物）、审计组合筛选、发布向导与发布说明审计、state JSON 编辑与模块关闭确认、底部面板拖拽改高持久化、Definition API 14 方法控制台，并补充真实浏览器/单元测试。
- [x] T11 继续完善工作台交互：常驻 AI 左栏与画布浮层、三栏审查+审查决定持久化、左右栏折叠布局、问题点击定位与 Ctrl+Enter、测试失败筛选，并补充真实浏览器/后端测试。
- [x] T12 资源库统一搜索/事件流契约编辑（新建+修改）与参数类型/即时校验，并补充真实后端与浏览器测试。
