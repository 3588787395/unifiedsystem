# R94 全量设计差距审计与迭代闭环记录

- 唯一事实源：`docs/*.txt`（30 份原始设计文档）+ 既有强制可视化规范（`deepseek_txt_20261122_72340c.txt` §4.3/4.6/5.6/7.1 等）
- 起始 HEAD：`a17c343a343dd1e9112cabcab9a914b5cc2f8b54`
- 状态：**DRAFT / 非稳定版（RC）**；不改 docs、不修改唯一清单、不重封 locks、不代签人类审批
- R94 代码提交：`25c627cd`（全量 `836 passed`，manifest gate `194 entries / 0 violations`，CI `R1–R7` 全 true，claims `400 PASS / 4 OPEN / 0 FAIL`，oracle `17 份 / mutation_self_test.detected=true`）
- 审计方法：逐份核对 30 份设计文档对应的 219 条唯一清单金句与 404 条 claims（400 PASS / 4 OPEN，OPEN 均属人类审批/外部参照类）；对 UI 设计界面按页签/面板/检查器/对话框/按钮/拖拽/布局/关闭重开逐控件真实浏览器审计；对协议/端口/事件/数据类型/背压/语义视觉语法、引擎/TimerHeap、配置→校验→测试→生成→发布→引擎消费全链路做实测。

## 一、本轮修复的真实差距（按优先级）

| 优先级 | 设计依据 | 差距（修复前真实探测） | R94 修复 | 验证证据 |
|---|---|---|---|---|
| P1-UI-1 | `72340c` L119 自动布局只重排坐标、不改拓扑/语义、可撤销；L98 | 含反馈环的图树布局无限松弛，节点 x 被推到 10300+（init 真实 maxX=10610）；`savePositions()` 只提交 positions，服务端旧 `layout='free'` 覆盖布局类型；无可见布局选择器与撤销/重做 | `design-workbench.js` 树布局改 BFS+visited/环节点末层；`LAYOUT_KINDS` 提前声明防 TDZ；`normLayout` 校验；`applyAutoLayout` 保存 `{layout,positions}` 并更新本地 `layout.positions`；新增 `layoutPast/layoutFuture`、撤销/重做按钮与 Ctrl+Z/Ctrl+Shift+Z/Ctrl+Y；顶栏 `#dw-layout-kind` 可见选择器；`workbench.py save_layout` 校验合法 layout 类型 | R94 真实 Chromium：树布局 `minX=70,maxX=1000,maxY=955`；撤销→free、重做→tree；关闭重开后保持 tree；新增回归 `test_r94_design_ui_gaps.py` |
| P1-UI-2 | `72340c` L156 多选批量改参数/订阅/折叠/对齐/分组 | 无多选与批量操作 | 新增 Shift/Ctrl/Meta 点选多选、整组拖拽、批量折叠/展开/对齐/成组、批量 JSON 补丁 `applyBatchPatch()`（真实调用 `/api/workbench/definitions` 返回候选 `pending_publish`，不绕过发布门禁）；顶栏下方批量工具条 `#dw-batch-tools` 与金色高亮 `.multi-selected` | R94 真实 Chromium：Shift 多选 `factor_calc,delta.gen`；批量折叠/展开、同 x 对齐、groups 0→1；整组拖拽位移一致 `(144,87)`；批量补丁 2 次真实 Definition API 响应 `ok:true,pending_publish:true`，toast “2/2 成功（2 项为候选，待审查发布）”；无页面错误 |
| P1-UI-3 | `72340c` §4.3/7.1 对话框可达可取消 | 点遮罩或焦点不在输入框时 ESC 无法关闭对话框 | 对话框遮罩 `pointerdown` 关闭、任意焦点 ESC 关闭、`role="dialog" aria-modal="true"`、不误创建便签 | R94 真实 Chromium：遮罩/未聚焦 ESC 均关闭，notes 0→0 |
| P1-PERF-1 | v24.0 §8 配置变更→渲染帧 <25ms；R6 引擎核心 diff 为空 | 当前机器全量/独立实测中位数约 28–30ms，超过 25ms 预算（初版曾改 `engine.py/envelope.py`，但触发 CI R6=false，已回滚引擎核心改动） | 仅改 `v2/runtime/backpressure.py`（在 R6 作用域之外）：同一次 `deliver()` 内复用同 payload 的截断摘要（结束后清空，不跨投递缓存）、大 state 逐槽截断并在 `state_diff` 复用 before/after 摘要、观测账本引用实际入队 payload 对象；未改 `v2/engine/*` 与冻结 core | 25ms 两项自动测试连续 3 次 2 passed；CI R1–R7 全 true（R6=true）；R94 新增摘要契约单测（大状态 `_truncated`、槽结构保持、小状态原值） |

## 二、仍存在的真实差距（本轮未关闭，不宣称全部符合）

| 优先级 | 设计依据 | 真实剩余差距 | 下一迭代可验证目标 |
|---|---|---|---|
| P1-UI-4 | `72340c` L98 缩放 5%–400%；小地图；框选；空格平移；多选 | 当前缩放 clamp 为 22%–260%，未覆盖 5%–400%；无小地图；无框选 marquee；空格平移无专门修饰键（画布空白拖拽已可平移）；多选目前是 Shift/Ctrl 点选节点，未做“框选+Shift 多选连线” | 缩放范围到 5%–400% 并在真实浏览器断言两端；实现小地图与框选框；Shift 多选后连线创建走真实端口/校验；自动化回归 |
| P1-UI-5 | `72340c` L154 右键卡片 提升/降合/复制/删除/禁用/查看快照/查看问题/插入子体 | 右键菜单仍缺 禁用 / 查看问题 / 插入子体；“查看问题”需接真实问题源，“禁用”需有真实引擎/发布语义，“插入子体”需走结构校验与候选发布 | 逐项真实可用并验证候选/发布门禁；真实浏览器右键菜单逐项断言 |
| P1-UI-6 | `72340c` L119 可撤销 | 布局撤销/重做目前只覆盖自动布局快照，不是所有画布编辑（移动/分组/批量修改）的通用撤销栈 | 明确全画布编辑撤销栈范围并真实浏览器验证 |
| P0-治理-1 | 稳定版治理/审批要求 | `LOCK_MISMATCH`：`v2/locks/seal.lock.json` 未由人类基于最终提交更新重封；全部提交为 Agent `<agent@local>`，无人类正式审批记录 | 冻结最终 commit → 导出 lock diff/理由/影响面 → 人类批准重封锁 → `lock.py status` exit 0；人类签署审批记录（AI 不得代签/伪造） |
| P1-治理-2 | 唯一清单/claims 对账 | 唯一清单 219 行旧行级状态与 HEAD 未完全对账；claims 4 项 OPEN（#40/#42/#44/#69，全部涉及人类签名/外部参照/人类书面批准）；按本轮约束未改清单与 docs | 逐行对账到最终 HEAD 并保持 `.md` 与 `.md.bak` 字节一致；4 OPEN 由人类逐条关闭或书面接受偏差 |

## 三、当前迭代结论

- R94 已修复 3 个真实 UI 设计缺口与 1 个性能门禁缺口，并保持 R1–R7（R6 引擎核心零改动）与不伪造/不代签/不自标稳定版。
- 自动测试全绿只能证明可自动验证部分；按设计文档逐条审计仍存在上述 P1-UI-4/5/6 真实差距，且 P0 治理门禁未闭合，因此**当前不能转为稳定版**，只能作为 RC 候选继续迭代；下一轮从 P1-UI-4/5/6 开始，并保持人类审批门禁独立于 Agent 迭代。
