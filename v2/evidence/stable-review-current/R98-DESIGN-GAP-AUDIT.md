# R98 设计差距闭环记录（disabled 展示同步真实竞态 + MetaBody 真实订阅消费 ControlEvent）

- 唯一事实源：`docs/*.txt`（30 份原始设计文档）；本轮 **未修改 docs、未新建第二清单、未改锁文件、未代签人类审批、未伪造 seal**。
- 起始 checkpoint：`a1ebbee`（R98 代码/测试/证据提交链 `9ae2331`→`2b37be6`→`a1ebbee`）；所有云端操作仅在 VM 仓库完成，不触碰 Windows 仓库/8787/本地 Edge。
- 当前状态：**DRAFT_UNSIGNED / RC / 非稳定版**；不宣称稳定版或设计全部达标。

## 一、R97 遗留真实差距 → R98 真实代码关闭

| 编号 | 设计依据 | R97 真实边界 | R98 实现 | 可执行验证 |
|---|---|---|---|---|
| R98-OPEN-1 | `docs/deepseek_txt_20261211_c3c7a3.txt` v18.0（改配置=画布变，UI 状态必须来自真实配置/运行态）；`docs/deepseek_txt_20261211_5000de.txt` v17.0（实例可视化真实数据）；`docs/deepseek_txt_20261223_2962bd.txt` H21（撤销/重做覆盖所有编辑） | 禁用/撤销/重做、Control 请求与 `/api/workbench/layout` 写并发时，旧在途 layout 响应与陈旧 `resources.disabled=[]` 会覆盖刚完成的运行态禁用；旧 JS 还在 `await` 前缓存 `layout.resources.disabled` 数组引用，控制响应后写入脱离的旧数组，导致画布徽标、后端落盘与真实运行态禁用不一致（R97 Windows 本地复验唯一失败项暴露）。 | `v2/terminal/static/design-workbench.js`：新增 `layoutWriteSeq` 代际；`queueLayout` 仅当 `writeSeq === layoutWriteSeq` 才把响应回写本地 `layout`；`restoreCanvasSnapshot` 递增 `layoutWriteSeq` 使旧响应失效；disable/enable 在控制响应后重新读取 `layout.resources`，记录操作前 `beforeSnap`，清防抖定时器并立即 `queueLayout({positions, resources})`；undo/redo 清理防抖定时器。`v2/workbench.py`：`save_layout` 收到 `resources` 时，对已有显式运行态控制记录的活动 body 按 `ControlPlane` 状态收敛 `resources.disabled`，陈旧全量写不能回退 disabled。 | `v2/tests/test_r96_control_and_history.py` 新增后端陈旧写收敛 + JS 契约回归（纳入 861 全量）；真实 Chromium `probe_interactions_r98.py` **8/8 PASS，page_errors=0**：UI 禁用后 view/DOM/徽标/API layout_disabled 同步、禁用后菜单显示“启用 enable”、陈旧 `resources.disabled=[]` 写不得擦除、刷新后仍禁用、真实 UI 启用清除、禁用→撤销→重做后菜单/运行态/落盘一致；R96 probe 15/15、R97 probe 6/6 复跑通过 |
| R98-OPEN-2 | `docs/deepseek_txt_20261209_b4af19.txt` L79（MetaBody `subscribe` 明确要求 `ControlEvent` 启用/禁用/热更新，`produce` 的定义/问题/测试/发布事件属于同一元统一体）；H7 动态改周期 Control 入口 | `meta.self` 未订阅 `engine.to_bus`；ControlPlane 发布 ControlEvent 后 MetaBody 不接收，元统一体没有启用/禁用/热更新消费投影。 | `v2/seeds/meta.json` 与 `v2/config/bodies/meta.self/body.yaml` 为 `meta.self` 增加 `engine.to_bus` 订阅（保留原种子/CRLF 最小 diff），重新生成 `v2/artifacts/meta.self.generated.txt`；`v2/meta/meta_body.py` 新增 `ControlEvent` 分支，通过 `v2/ui/runtime_visual.py` 的 `consume_control_event`/`merge_runtime_sample`/`on_timer_event` 输出 `RenderFrame` 与 `RuntimeSample` 投影（`运行.control` 保留 enabled/last_action/last_reason/params/timer/applied/history 与最近事件），`EVENT_KIND_TIMER` 仅记录 meta 自身 `autovalidate`；元统一体 LOC **659/660**，未超预算。 | `v2/tests/test_r98_meta_control_event.py`（2 条，真实 spawn/engine/ControlPlane：meta 订阅、禁用事件消费、RuntimeSample 保留控制投影、热更新/启用、事件历史、计数、静态契约）；`test_protocol_visual.py` `engine.to_bus` consumers 6→7 且含 `meta.self`；`test_constraint_static_r18.py`/`test_r50_audit_fixes.py` 仅允许 `ControlEvent`、禁业务事件；真实引擎 `verify_engine_r98.py` **6/6 PASS，errors=[]**；R98 probe 8/8 + 强制可视化录屏 R98 段落实测 |

## 二、30 份设计文档复核（R98 增量）

- 本轮不修改冻结的 `v2/engine`、`v2/core` 基线；不新增节点类型、不绕过发布门禁；新增能力在配置层/运行时投影与 UI 状态层。
- 逐份 30 文档复核沿用 R96/R97 结论（`R96-DESIGN-GAP-AUDIT.md`、`R97-DESIGN-GAP-AUDIT.md`），本轮增量关闭条款：
  - `deepseek_txt_20261209_b4af19.txt` L79：MetaBody 真实订阅 `engine.to_bus` 并消费 `ControlEvent`（启用/禁用/热更新），投影到 `运行.control` 且在 `RuntimeSample` 后保留。
  - `deepseek_txt_20261211_c3c7a3.txt` v18.0 / `deepseek_txt_20261211_5000de.txt` v17.0：画布禁用展示、后端运行态、落盘 layout 与元统一体运行投影同源一致；并发/陈旧 layout 写不可回退运行态。
  - `deepseek_txt_20261123_2962bd.txt` H21：禁用/撤销/重做后画布历史、菜单动作与真实 ControlPlane 一致。
  - 其余条款保持 R96/R97 复核证据，不把 pytest 全绿冒充设计全部达标。

## 三、R98 实测证据

- **全量串行 pytest**：`video-work/pytest-r98-collected.txt` 收集 **861** 条；按收集顺序拆成 24 个独立 pytest 进程（b00–b22 各 36 条，b23 33 条）串行执行，24 个分片全部 exit 0、日志均 `passed`，合计 **861 passed**（标题如无 failed/error；各分片日志 `pytest-r98-b00.log`…`pytest-r98-b23.log`，合并日志 `v2/evidence/stable-review-current/pytest-r98-full.log`，末尾 `TOTAL: 861 passed (861 collected; 24 serial chunks b00..b23 all exit 0)`）。事实边界：分片 00–12 运行于最后一笔静态断言/claims 哈希更新之前，分片 13–23 在更新后执行；用户明确指示不重复耗时重跑，已逐分片核对 24/24 exit 0 与 861 数量一致。
- **真实引擎/新实例**：`verify_engine_r98.py` 独立临时实例 **6/6 PASS，errors=[]**（`v2/evidence/stable-review-current/engine-verify-r98.json` / `.log`）：meta 在 `engine.to_bus` 订阅者中且 17 体 boot；禁用后真实 `engine.step()` 让 meta 消费 ControlEvent（`运行.control.factor_calc.enabled=False/last_action=disable/last_reason`，meta counters in 增长）；禁用状态下陈旧 `save_layout(resources.disabled=[])` 被收敛且 layout_disabled 含 factor_calc；禁用积压 4、热更新 window=3、启用回放 5 条且 `fills=[3]`，meta 投影最终 enabled/params.window=3；RuntimeSample 后 control 投影保留；第二独立 spawn 17 体正常 boot、tick_source/factor_calc counters 正常。
- **真实浏览器按钮/协议/交互审计**：
  - 按钮审计 `audit_ui_buttons.py` **82/82 reactive，dead 0**（`audit-ui-buttons-r98.log`；此前 79/82 为审计脚本重载后未等待工作台 `refresh()` 渲染侧栏的等待缺陷，修复为等待 `#res-list`/`#wb-new-blank` 后真实 82/82）。
  - 协议设计界面 `audit_protocol_ui.py` **60/60，dead 0，PAGE_ERRORS=[]**（`audit-protocol-ui-r98.log`）。
  - 交互专项 R93–R98 全部复跑：R93 **26/26** + R94 **12/12**（放宽超时后完整跑完）+ R95 **14/14**（完整跑完）+ R96 **15/15** + R97 **6/6** + R98 **8/8** = **81/81，page_errors=[]**；汇总证据 `v2/evidence/stable-review-current/interaction-audit/interaction-audit.json`。
- **强制可视化录屏**：`record_forced_visuals.py` 真实隔离引擎 + 真实连续 RuntimeSample + 交互主画布，**38/38 PASS，errors=[]**（含 R98 新增 3 步：disabled UI/运行态/layout/MetaBody 同步；陈旧 layout 写不可擦除；真实 UI 启用同步 + MetaBody 消费 enable；R98 步骤详情已在二次重录中修正等待与基线快照）；H.264 / yuv420p / 1440x900 / 25fps，635.08s；视频 URL `https://aka.doubaocdn.com/s/12YT3oa2bU`；`visual-grammar/visual-grammar.json` 绑定代码提交 `a1ebbee`、steps 38/38、31 张真实截图（含 32/33/34 R98 段）。
- **审核包**：`HUMAN-REVIEW-PACKET.html` / `SUMMARY.md` / `MANIFEST.json` 重建，`DRAFT_UNSIGNED / RC / 非稳定版` 不变。

## 四、仍未满足项与 R99 接续（真实差距，不掩饰）

1. **H9 即时校验/字段级错误/问题面板双击定位/安全修复建议**：`docs/deepseek_txt_20261123_2962bd.txt` L104/L117/L133/L153/L242-243 要求编辑即校验、字段级错误即时标红、问题双击定位画布、修复建议与一键安全修复。现状有校验 API、`autofix`（缺失流声明）与“查看问题”面板，但检查器表单输入没有 `input` 级实时校验/字段标红，问题行未完整支持双击定位画布/字段级建议。列 R99 首要真实代码目标。
2. **强制可视化 R98 步骤（已关闭）**：首轮录屏在长录屏高负载采样下 MetaBody ControlEvent 消费等待窗口过短导致 R98 新步骤断言失败；已改为点击前采基线、等待最多 60 秒并快照详情后完整重录，最终 38/38 PASS（见上），未使用失败视频。
3. **治理门禁（非代码）**：P0 人类审批仍未签署；LOCK_MISMATCH 与唯一审核清单旧行客观存在；claims #40/#42/#44/#69 保持 OPEN。R98 继续真实代码与测试，不替代人类审批、不伪造 seal、不修改 docs 或唯一清单。
4. **继续按 30 份 docs 关闭系统/统一体/UI/强可视化/协议端口事件数据类型背压/引擎定时器/全链路差距**：R99 不止写审计，直接从 H9 真实代码+测试开始逐个关闭。
