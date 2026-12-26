# R99 设计差距闭环记录（进行中：H9 编辑即校验真实代码 + 测试 + 真机 probe）

- 唯一事实源：`docs/*.txt` 30 份；未改 docs、未新建第二清单、未改锁、未代签、未伪造 seal；所有操作仅在云主机 VM 仓库。
- 起始 checkpoint：R98 packet 提交 `96899ef`（证据 `d3f6bcd`，代码 `a1ebbee`）；状态 **DRAFT_UNSIGNED / RC / 非稳定版**。
- 本文件为 R99 **进行中**记录，不冒充 R99 全量完成，不冒充全量 pytest 通过。

## 一、R99 已关闭的真实差距：H9 编辑即校验（检查器字段 → 即时校验 → 字段标红 → 卡片角标）

设计依据：`docs/deepseek_txt_20261123_2962bd.txt` H9（“改配置=校验、画布变”；“编辑字段 → 即时校验 → 右栏/卡片角标即时显示问题”；字段级错误即时标红，定位到具体字段）。

实现（真实代码）：
- `v2/terminal/static/index.html`：检查器表单新增 `#wb-live-status[data-testid="live-validate"]` 实时校验状态区（`aria-live=polite`）。
- `v2/terminal/static/workbench.js`：`#wb-form` 监听 `input`/`change`（260ms 防抖）；字段编辑后 `syncFromFields()` 构建候选配置并真实 `POST /api/workbench/validate`；`renderLiveValidation` 渲染问题规则/位置/详情并派发 `wb:live-validate`；`liveFieldElements` 按 R7/UI、window、state/schema、fn、stream/订阅/产出、timer 等映射到具体字段 `<label>`，添加 `.wb-live-invalid` 即时标红；旧并发校验响应以 `liveValidateSeq` 丢弃；选择新统一体时 `fillForm` 清空旧标红与状态。
- `v2/terminal/static/design-workbench.js`：监听 `wb:live-validate` 更新 `liveValidation[id]` 并 `renderAll()`；节点卡片即时加 `has-live-issue` 与 `dw-live-badge`（“实时问题 N”，title 显示规则/详情）；`__designDebug.liveValidation` 暴露可审计状态。
- `v2/terminal/static/workbench.css`：`#wb-live-status[data-ok]`、`.wb-live-invalid`、`.dw-node.has-live-issue`、`.dw-live-badge` 真实可见样式。

测试与真机证据：
- `v2/tests/test_r99_h9_live_validation.py`（2 条）：静态真实契约（`wb-live-status`、`input/change` 监听、真实 `/api/workbench/validate`、字段标红、卡片角标、CSS 类）+ 真实后端 `Workbench.validate_payload`（factor_calc 移除 ui → `ok=False` 且 R7/ui 问题；原配置 `ok=True`）。
- 真实 Chromium `video-work/probe_r99_live_validation.py`：**4/4 PASS，page_errors=[]**（`r99-h9/r99-live-report.json` + 截图 `01-r99-live-error-field-card.png` / `02-r99-live-ok-clears-field-card.png` / `03-r99-issue-panel-suggestion-locate.png`）：
  - 真实检查器把 `factor_calc.window` 从 20 改为 1（`page.fill` 触发真实 input 事件）→ 真实发出 2 次 `/api/workbench/validate` 请求；`#wb-live-status[data-ok="0"]` 显示 `1 项问题 · WB payload：behavior.window 必须 >= 2; params.window 必须是 >=2 的整数（当前 1）`；`#f-window` 所属 label 即时获得 `.wb-live-invalid`；画布 `factor_calc` 卡片即时出现 `has-live-issue` 与 `dw-live-badge`“实时问题 1”，`__designDebug.liveValidation.factor_calc.ok=False`。
  - 问题面板：点顶部“校验”真实调用 validate 后底部生成结构化 `.issue-row`，显示规则/位置/详情与“建议：把「窗口(window)」改为 >=2 的整数…”；双击问题行后 `.issue-row.located` 生效、画布自动切回设计并激活 `factor_calc`、`#f-window` 所属 label 获得 `wb-loc-focus`/`wb-live-invalid` 且输入框实际获得焦点、状态区显示“已定位问题字段：window”。
  - 改回 20 → `[data-ok="1"]`“实时校验：通过（0 问题）”；字段标红清除、卡片 `has-live-issue` 与实时问题徽标清除，`liveValidation.factor_calc.ok=True`。
- 一键安全修复：`wb-autofix` 真实调用 `/api/workbench/autofix`，只返回校验后的候选 body/streams 并刷新实时校验/状态，明确 `candidate_only: true` / `requires_publish_gate: true`，不落盘、不绕过校验/测试/发布门禁；自动测试 `test_r99_h9_safe_autofix_returns_candidate_only_without_mutating_files` 对临时 config/artifacts 全文件 sha256 前后比对确认零写入，缺失流候选含 `r99.missing.out`。
- 定向回归：`pytest test_r99_h9_live_validation.py test_r96_control_and_history.py test_r98_meta_control_event.py test_r58_audit_fixes.py test_r59_audit_fixes.py test_r9_ui_backend.py` → **25 passed**（`r99-h9/r99-h9b-targeted.log`）。
- `test_first_gate.py check` → **216 entries / 0 violations**；`claims_audit.py` → 404 条 / 400 PASS / 4 OPEN / 0 fail；`ci_r1_r7.py` → R1–R7 全 true。
- 未重跑 861 全量（R99 增量只跑定向）；R99 最终收尾时须串行全量并归档，不把 861 R98 日志冒充 R99 全量。

## 二、R99 仍待关闭（继续真实代码，不停留清单）

1. H9 已关闭：编辑即校验、字段标红、卡片问题角标、问题面板结构化+修复建议、双击定位字段/画布卡片、安全一键修复（候选校验并保持发布门禁）；R99 收尾仍需全量 pytest/浏览器审计/真实引擎/录屏/审核包。
2. 30 份 docs 继续逐条复核：系统/统一体/UI/强制可视化/协议端口事件数据类型背压/引擎定时器/全链路中仍未满足项，后续按真实代码 + 测试 + 真实浏览器/引擎验证逐项关闭。
3. 治理门禁保持原状：P0 人类审批未签署、LOCK_MISMATCH、claims #40/#42/#44/#69 OPEN；不伪造、不代签。
