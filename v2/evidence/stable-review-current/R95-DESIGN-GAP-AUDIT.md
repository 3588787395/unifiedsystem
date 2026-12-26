# R95 设计差距闭环记录（画布交互专项 + 残留边界）

- 唯一事实源：`docs/*.txt`（30 份原始设计文档）；关键依据 `deepseek_txt_20261122_72340c.txt` L46/L57/L98/L119/L154/L156/L157；`deepseek_txt_20261123_2962bd.txt` H19/H21。
- 起始 HEAD：`6f24775`（R94）。状态：**DRAFT_UNSIGNED / RC / 非稳定版**；未改 docs、未改唯一清单、未重封 locks、未代签人类审批。
- 方法：对 R94 审计留下的 P1-UI-4/5/6 先写回归测试（`v2/tests/test_r95_design_canvas_gaps.py`），再实现，再用真实 Chromium（独立临时 Workbench 实例、真实 HTTP API、真实鼠标/键盘事件）逐项断言，而非只做静态扫描。

## 一、本轮关闭的真实差距（对应 R94 审计的 P1-UI-4/5/6）

| 优先级 | 设计依据 | 修复前真实差距 | R95 实现 | 真实浏览器验证 |
|---|---|---|---|---|
| P1-UI-4a | `72340c` L98 缩放 5%–400% | 画布/视图 clamp 为 22%–260% | `design-workbench.js` `ZOOM_MIN=0.05`、`ZOOM_MAX=4.0`；`zoomAt/fit` 统一；`design-view.js`、`terminal.js` 与 CSS 提示同步 | 真实滚轮最小显示 `5%`（transform 0.05）、最大显示 `400%`（4.0），`__designDebug.view.zoomLimits={min:0.05,max:4.0}`；截图 `01-zoom-min-5pct.png`、`02-zoom-max-400pct.png` |
| P1-UI-4b | 同上 小地图、坐标 | 无小地图 | 右下角真实 canvas 小地图（`#dw-minimap-canvas`）按当前 layout 绘制节点/便签/分组/视口框，点击/拖动重定位视口；resize 与视图变换时重绘 | 截图像素 `colored>0`，点击后视口平移 >20px；截图 `03-minimap-viewport.png` |
| P1-UI-4c | 同上 框选、空格平移、多选 | 空白拖拽即平移，无框选；无空格平移语义 | 空白左键拖拽改为 marquee（`#dw-marquee`，实时相交选中，Shift/Ctrl/Meta 追加）；空格+左键或中键平移（`.space-pan`，松开/blur 清理）；Shift/Ctrl 点选多选保留 | marquee 中途 `display:block` 且 w/h>0，命中 2 个统一体并提示；Shift 追加后 4 个；空格拖后视口精确 +96/+58 且节点坐标不变；`04-marquee-selected.png` |
| P1-UI-4d | `72340c` L156/L157 多选批量 + 框选/Shift 多选连线 | 多选仅能批量折叠/对齐/成组/JSON 补丁，无连线 | 批量工具条新增 `#dw-batch-wire`；`batchWire()` 对选中来源取 produce stream 调真实 `connectPorts`→`POST /api/workbench/edge`；Shift 拖输出端口到目标节点同样批量连接；已配置边返回 `already_configured` 不重复写入 | 真实 API 响应 `ok:true, already_configured:true`，toast “多选连线：1/1 个来源 → dashboard_view”；截图 `04-marquee-selected.png` |
| P1-UI-5a | `72340c` L154 右键卡片：禁用/启用 | 缺少禁用 | 右键“禁用/启用”持久化到 `layout.resources.disabled`，卡片加 `.disabled` 与“已禁用”徽标，参与画布历史撤销/重做 | 禁用后 `disabled=['factor_calc']`、卡片样式切换、撤销清空、重做恢复；截图 `06-node-disabled.png` |
| P1-UI-5b | 同上 查看问题、查看快照 | 缺少查看问题/快照 | 右键“查看问题”调用真实 `/api/workbench/definitions` 的 `validateDefinition`，结果写入底栏 `#bottom-content` 并激活 `issues` 页签；“查看生成物/快照”展示当前真实生成物列表 | 底栏 `active=issues`、展开、真实文本“统一体: factor_calc | 校验结果: 通过 | 问题数: 0”；截图 `07-view-problems.png` |
| P1-UI-5c | 同上 插入子体 | 缺少插入子体 | 右键“插入子体”弹框输入 id，克隆当前 `materializer.record` 真实 raw 作为内聚 child（改唯一 id/role/pos、children=[]），父体设 `body.ui.children={field:'children'}` 后真实调 `updateDefinition` 返回候选 `pending_publish:true`，不自动发布 | 真实 API `ok:true,pending_publish:true`，父体 `children=['child.r95.browser']`；截图 `08-insert-child-candidate.png` |
| P1-UI-6 | `72340c` L119 自动布局可撤销；`2962bd` H21 撤销/重做覆盖所有编辑 | 仅自动布局一个快照 | 新增完整画布编辑栈 `canvasSnapshot/recordHistory/pushHistory/restoreCanvasSnapshot`（layout+positions、drafts、collapsed、activeId、multiSelected），覆盖节点/便签/群组拖拽、自动布局、布局下拉、便签/分组/流/事件/函数/层增删、草稿删除、折叠、禁用、批量折叠/对齐/成组/补丁入栈；`Ctrl+Z / Ctrl+Shift+Z / Ctrl+Y` 与顶栏按钮同步 | 节点从 `(70,338)` 拖到 `(210,422)`，undo 精确回 `(70,338)`、redo 回 `(210,422)`；便签创建撤销/重做 notes `[0,1,0,1]`；布局切 grid→undo→redo；截图 `05-context-menu-r95.png` |

## 二、自动/真实证据

- R95 定向回归：`v2/tests/test_r95_design_canvas_gaps.py`（4 条，静态契约 + 真实临时 Workbench API：插入子体候选、validateDefinition）。
- R95 真实浏览器 probe：`video-work/probe_interactions_r95.py`，**14/14 PASS，page_errors=[]**，输出 `video-work/interaction-r95/interaction-report.json` + 8 张截图（见上）；回归 `probe_interactions_r94.py` 12/12、`probe_interactions_r93.py` 26/26。
- 设计门禁：test-first manifest 200 entries / gate `ok=true, violations=0`；CI `R1–R7` 全 true（本轮未改 `v2/engine` 核心，R6 保持 true）。
- 全量 pytest、按钮审计 82 项、协议 UI 审计 60 项、强制可视化 30 步录屏、审核包与 Windows 本地复验见本轮提交后的 `pytest-r95-full.log`、`interaction-audit/`、`SUMMARY.md` 与本文件末尾补充。

## 三、仍存在的真实边界（不得宣称全部设计闭环）

| 编号 | 边界 | 事实 | 后续方向 |
|---|---|---|---|
| R95-OPEN-1 | “禁用/启用”语义 | 当前仅持久化画布侧 `layout.resources.disabled` 并反映在卡片视觉/历史；设计文档提到 ControlEvent（启用/禁用/热更新）与禁用时池积压/恢复，代码库 `v2/engine` 尚无 ControlEvent/运行时停用实现，禁用不改变引擎执行 | 在后续迭代补 ControlEvent 真实运行语义与池积压测试，或由人类确认 UI 态与运行态边界 |
| R95-OPEN-2 | 定义级变更的反向操作 | 画布历史覆盖本地画布/资源编辑；后端 `connect`、`deleteDefinition`、已发布体批量 patch 等即时生效的定义级 API 未纳入可逆历史 | 引入服务端可逆事务/撤销钩子后纳入统一栈 |
| R95-OPEN-3 | 30 份设计文档逐条复核 | 本轮关闭 R94 已识别 P1-UI-4/5/6，未逐条复核 H1–H25 其它系统完整性/统一体完备性所有条目 | 下一轮按 30 份文档逐条扫描并继续 Red→Green |
| P0-治理 | 稳定版审批门禁 | `LOCK_MISMATCH`、无人类正式审批、唯一清单仍有待独立轮/部分/不符合项、claims 4 OPEN（#40/#42/#44/#69）客观存在 | 提交材料供人类终审，不代签不伪造；继续 RC 迭代 |

## 四、结论

R95 关闭了上一轮明确列出的 P1-UI-4/5/6 画布交互差距，并给出真实浏览器/API/门禁证据；但仍保留 R95-OPEN-1/2/3 与治理门禁，因此交付仍为 **DRAFT_UNSIGNED / RC / 非稳定版**，不得以测试全绿冒充设计全部达标。

## 五、R95 收尾验证记录（实测）

- 定向回归：`pytest -q`（`test_r95_design_canvas_gaps.py`、`test_r94_design_ui_gaps.py`、`test_ui_interaction_completeness.py`、`test_protocol_visual.py`、`test_ui_visualization.py`、`test_r60_audit_fixes.py`）= **39 passed**，日志 `pytest-r95-targeted.log`。全量 `pytest` 本轮曾与录屏并行启动，因共享 `.test-registry.jsonl` / 端口竞争出现失败与中断，未作为证据使用；下一轮必须单独重跑全量，不宣称全量全绿。
- 交互证据：R95 probe 14/14、R94 12/12、R93 26/26（合计 52/52，page_errors=[]）；按钮审计 82/82（dead 0）；协议 UI 审计 60/60（dead 0）；`interaction-audit.json` 绑定 `4bd7525`，截图 26 张。
- 强制可视化：30/30 步通过、0 失败、0 errors；成片 `强制可视化-统一体配置生成与交易系统实时运行-R95.mp4`（380.24s, H.264, 20MB）上传 URL `https://aka.doubaocdn.com/s/x7C5Vnd4h1`；`visual-grammar/visual-grammar.json` 绑定 `4bd7525`。
- Windows 同步：`4bd7525` 通过增量 bundle 快进到 `C:\Users\admin\DoubaoWork\chats\2026-12-25\new-chat\unifiedsystem`，本地 8787 重载（PID 7416，HTTP 200）。真实 Edge 首轮验证 8/10（多选连线与查看问题为脚本等待/断言时序问题）；针对两项以真实响应等待复跑 `local-r95-tail-verify.json` **2/2 PASS**（真实 `/api/workbench/edge` 返回 `ok:true, already_configured:true`；真实 `/api/workbench/definitions` 返回 `ok:true`，底栏 issues 显示“统一体: factor_calc | 校验结果: 通过 | 问题数: 0”），合并 10 项检查全部通过，page_errors=[]；截图 8 张与 JSON 存 `C:\Users\admin\DoubaoWork\chats\2026-12-25\new-chat\local-evidence\R95-windows`。
