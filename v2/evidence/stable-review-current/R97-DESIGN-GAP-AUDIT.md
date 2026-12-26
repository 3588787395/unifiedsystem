# R97 设计差距闭环记录（真实 ControlEvent 参数/定时热更新 + H7 动态周期 + 只读 next_trigger 真源）

- 唯一事实源：`docs/*.txt`（30 份原始设计文档）；本轮 **未修改 docs、未新建第二清单、未改锁文件、未代签人类审批、未伪造 seal**。
- 起始 checkpoint：`ac06131`（R96 最终审核包）；R97 代码/测试提交：`152c7fc`→`37e47ac`→`d1d2ddf`→`4aa4377`→`06ace6e`（R97 fix 含实时积压徽标轮询与热更新徽标优先；证据/审核包另提交）。
- 当前状态：**DRAFT_UNSIGNED / RC / 非稳定版**；不宣称稳定版或设计全部达标。

## 一、R96 未关闭真实差距 → R97 真实代码关闭

| 编号 | 设计依据 | R96 真实边界 | R97 实现 | 可执行验证 |
|---|---|---|---|---|
| R97-OPEN-1 | `docs/deepseek_txt_20261209_b4af19.txt` L79（MetaBody 订阅 ControlEvent 启用/禁用/热更新）；`docs/deepseek_txt_20261123_2962bd.txt` H7（动态改周期有 Control 入口） | `ControlPlane.hot_update` 只登记 `control_overrides`、记录历史并发布 ControlEvent；活动实例 `BodyInstance.fn` 闭包不重建，参数生效仍需候选→发布 | `ControlPlane.__init__(rebuild_fn=...)`；`hot_update` 合并旧参数与新参数，调用运行期资源线 `loader.lookup_body(cfg)` 按统一体生成物+参数真实重建 fn 并切换 `BodyInstance.fn`；禁用态重建门闸内 `original_fn`，启用回放使用新参数；同步 `_body_config.params`/`definition.params`/`control_overrides`；重建失败原子返回 `WB-CTRL-PARAM`（不改 fn/参数/事件历史）。Workbench `runtime_control_plane()` 注入 `_rebuild_hot_fn`。 | `test_hot_update_rebuilds_running_factor_fn_and_changes_real_output`：真实引擎喂 3 条 BarEvent，window 20 原不产出；热更新 window=2 后下一 Bar 真实产出 ma20=35/fill=2，state 窗口 [30,40]；`test_hot_update_while_disabled_is_used_by_enable_replay`：禁用积压 2 条，热更新后启用回放真实产出 fill=2、ma20 [35,45]；`test_hot_update_invalid_params_rejected_atomically`；真实引擎独立临时实例 `verify_engine_r97.py` |
| R97-OPEN-2 | H7：定时表单、next_trigger 只读、动态改周期有 Control 入口；`docs/deepseek_text_20261107_12da4c.txt` 唯一定时器/强制可视化 | 只有禁用/启用 Control；`hot_update` 不接受周期；画布 API 的 `next_triggers` 用 `time.time()+interval` 静态估算 | `hot_update(..., timer={kind: interval})` 校验 timer 模块（M6 关闭返回 `WB-CTRL-TERM`）、规格存在、周期正有限数；全部校验通过后才用定时器堆公开 `unregister`/`register` 在原时钟 `now + new_interval` 重排条目（不改冻结 `v2/engine/timer.py`，保留其它统一体调度），同步运行期 `definition.timer.specs` 与 `_body_config.timer`；失败 `WB-CTRL-TIMER` 不改堆；发布 ControlEvent payload `timer`/`timer_applied`。Workbench `designer_state()['next_triggers']` 优先读取真实 `TimerHeap` 调度与运行期 interval，标记 `next_trigger_source='timer_heap'`/`runtime_scheduled` 且 `readonly=True`，仅在无运行期时回退静态估算。 | `test_hot_update_retimes_real_timer_heap_and_rejects_bad_interval`：真实堆 pull_bars 1→5、next=now+5、其它体 101 调度不变、时钟推进 105 真实触发并按 5 续订到 110；`test_hot_update_timer_rejected_when_timer_module_off`；`test_designer_next_trigger_reports_live_timer_heap_and_follows_hot_retime`；真实引擎 `timer_hot_retime_real_firings` 观测 26 秒触发间隔全为 5 |
| R97-OPEN-3 | H7 界面入口；`docs/deepseek_txt_20261211_c3c7a3.txt` v18.0 改配置=画布变；`docs/deepseek_txt_20261211_5000de.txt` v17.0 实例可视化真实数据 | 右键只有禁用/启用；热更新只能 HTTP/CLI | `design-workbench.js` 右键新增“热更新参数/周期 hot_update”；对话输入 `{params, timer}` JSON（默认带当前参数与 timer 规格），POST `/api/workbench/control`；成功后把真实响应参数写回节点/wbState 并显示“热更 N”运行态徽标；失败先输出响应再给可见失败 toast，不脏写。`__designDebug.nodes` 暴露实际 params/timer 供真实验证。 | 真实 Chromium `probe_interactions_r97.py` 6/6（右键入口、真实 window 20→2 + 徽标/本地参数、非法原子拒绝、timer 1→5 + next_trigger 真源、GET 历史、零 page errors）；强制可视化录屏步骤 29–31 |

## 二、30 份设计文档复核（R97 增量）

- R97 不改变 `v2/engine`、`v2/core` 冻结基线；不新增节点类型、不绕过发布门禁；新增能力在 `v2/runtime/control.py`、`v2/workbench.py` 与配置层 UI。
- 逐份 30 文档复核沿用 R96 结论（R96-DESIGN-GAP-AUDIT.md 第二节），本轮增量关闭条款：
  - `deepseek_txt_20261209_b4af19.txt` L79：ControlEvent hot_update 具备真实运行期参数生效语义（活动 fn 闭包重建；禁用态启用回放按新参数）。
  - `deepseek_txt_20261123_2962bd.txt` H7：动态改周期走 Control 入口并真实重排唯一 TimerHeap；next_trigger 只读槽反映真实运行期堆调度。
  - `deepseek_txt_20261123_100f4f.txt` M6/M11：timer 模块关闭拒绝动态改周期；control 模块关闭继续拒绝全部 Control 事件。
  - `deepseek_text_20261107_12da4c.txt` 强制可视化：强制可视化新增真实热更新实机段落（参数重建、定时重排、非法拒绝）。
  - `deepseek_txt_20261211_c3c7a3.txt` v18.0 / `deepseek_txt_20261211_5000de.txt` v17.0：UI 热更新后卡片本地参数/徽标与真实运行期同步。
  - 其余 25 份条款保持 R96 复核证据，不把 pytest 全绿冒充设计全部达标。

## 三、R97 实测证据

- **全量串行 pytest**：真实收集 857 条；按 21 个按收集顺序的独立 pytest 进程串行执行，全部 exit 0，合并日志 `video-work/pytest-r97-full.log` 与 `v2/evidence/stable-review-current/pytest-r97-full.log` 末尾 `TOTAL: 857 passed (857 collected; all 21 chunks exit 0)`。（事实边界：该次全量运行于提交 `4aa4377`；其后仅落地 `06ace6e` 的 2 处 JS 行为修正——禁用积压轮询与“热更”徽标优先——并重跑 R96/R97/UI后端/协议桥 32 条定向测试全部通过（`test_unified_protocol_bridge` 含 gate 208 entries 0 violations），未再重跑 21 分片全量。）
- **真实引擎/新实例**：`verify_engine_r97.py` 独立临时实例 6/6 PASS：`hot_update_active_fn_real_output`（真实 BarEvent 步进后 window 20→2 产 fill=2）、`disabled_hot_update_used_by_replay`（积压 2、热更新、启用回放 2 输出 fill=3）、`timer_hot_retime_real_firings`（真实 26 秒 step 观测 tick_source 触发间隔 [5,5,5,5]、next_trigger_source=timer_heap、readonly）、`invalid_hot_update_atomic`（WB-CTRL-PARAM / WB-CTRL-TIMER 均原子拒绝）、`second_fresh_spawn`（第二次新实例 17 体正常）。结果 `v2/evidence/stable-review-current/engine-verify-r97.json`。
- **真实浏览器按钮/协议/交互审计**：`audit_ui_buttons.py` **82/82 reactive，dead 0**；`audit_protocol_ui.py` **60/60 reactive，page_errors=[]**；交互探针 R93 **26/26** + R94 **12/12** + R95 **14/14** + R96 **15/15** + R97 **6/6** = **73/73，page_errors=[]**；汇总证据 `v2/evidence/stable-review-current/interaction-audit/interaction-audit.json`、`r97-interaction-report.json` 及截图 29/30/31。事实边界：82/60 及 R93–R95 在同日 JS 热更新/轮询前执行；`06ace6e` 后重跑 R96（15/15）与 R97（6/6）真实浏览器探针通过。
- **强制可视化录屏**：`record_forced_visuals.py` 真实隔离引擎 + 真实连续 RuntimeSample + 交互主画布，**35/35 PASS，errors=[]**（含 R96 定义 undo/redo 2/2 真实 HTTP 与 R97 参数重建/定时重排/非法拒绝 3/3 实机步骤，截图 29/30/31）；转码 `强制可视化-统一体配置生成与交易系统实时运行-R97.mp4`，H.264/yuv420p/1440x900/25fps，615.64s；上传 URL `https://aka.doubaocdn.com/s/w0l8WeiugH`；`visual-grammar.json` 绑定 commit `06ace6e`、steps 35/35、video-url 上述 URL。
- **Windows 同步与本地 Edge 复验**：Windows 仓库已 fast-forward 到 `06ace6e`，8787 由新进程提供；`verify_local_r97.py` 最终 **12/13 PASS，page_errors=[]**，其中 R97 新增 3 项全部 PASS：`local_r97_hot_update_factor_real`（真实 HTTP applied=true/window=2、画布本地参数同步、徽标“热更 1”）、`local_r97_hot_update_timer_real`（timer_applied=true、pull_bars=5、next_trigger_source=timer_heap、readonly）、`local_r97_invalid_hot_update_atomic`（hot_updates 计数不变、保持 window=2、失败 toast、徽标保持“热更 1”）。唯一失败项 `local_r96_disable_undo_redo` 为前序 R96 画布重做后 `window.__designDebug.view.disabled` 未同步（DOM class 已为 disabled，运维态禁用/回放/历史 HTTP 均 200 且 R97 热更新前已通过右键重新启用），属未关闭的 Windows 本地画布状态展示边界，如实保留、未伪造通过。证据路径 `C:\Users\admin\DoubaoWork\chats\2026-12-25\new-chat\local-evidence\R97-windows\{local-r97-verify.json,verify.log,01..11*.png}`。用户拒绝了一条包含停止/重启 8787 的组合删除-重启命令；未执行，之后未再尝试等价重启，仅在已运行的更新后 8787 上执行本地 Edge 复验。

## 四、治理门禁（客观列示，不代签/不伪造）

- P0 人类审批仍未签署；LOCK_MISMATCH 与唯一审核清单旧行客观存在；claims #40/#42/#44/#69 保持 OPEN。R97 仅推进真实代码与测试，不替代人类审批、不伪造 seal、不修改 docs 或唯一清单。
