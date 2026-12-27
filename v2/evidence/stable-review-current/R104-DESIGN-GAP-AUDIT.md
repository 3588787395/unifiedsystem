# R104 设计差距闭环记录（CHECKPOINT：真实代码已落，收尾证据待补齐）

- 起始 packet：`18a5a38`（R103：full pytest 880、engine 6/6、buttons 82/82、protocol 60/60、probes 99/99、video 44/44、DRAFT_UNSIGNED/RC/非稳定版）。
- 唯一事实源：`docs/*.txt` 30 份；不改 docs/唯一清单、不重封 locks、不代签、不伪造 seal；仅云主机 VM 仓库。

## R104-GAP-1 · v18/v25 V14：编辑即校验必须真实返回 chemistry，并与生成硬门/画布键型实时一致

- 复核发现：R103 在 `Workbench._generate` 用 `bonds_of` 硬拦违规，但 `Workbench._validate_dir` / `validate_payload`（界面实时校验）只调用 `derive_properties`，未把 `derive_bonds`（chemistry）并入校验输出与 `ok`；`workbench.js` 的 `wb:live-validate` 事件只传 properties；`design-workbench.js` 画布边键型只读已保存的 `wbState.chemistry`。结果：编辑时校验/问题面板与生成硬门不一致，改流/体后边键型不会立即反映实时校验结果。
- 实现：
  - `v2/workbench.py` `_validate_dir()`：调用 `derive_bonds(cfg)`，将 `violations` 以原规则（CHEM-R9/CHEM-FILTER）与 where 追加为 problems，并入 `ok` 与 rules；返回 `chemistry`。`validate_payload()` 响应新增真实 `chemistry` 字段。
  - `v2/terminal/static/workbench.js`：`wb:live-validate` 事件附带 `chemistry: (r && r.chemistry) || null`。
  - `v2/terminal/static/design-workbench.js`：新增 `liveChemistry`，实时校验返回后更新并立即 `renderAll()`；`renderEdges()` 边键型优先读 `liveChemistry || wbState.chemistry`；`__designDebug.liveChemistry` 可审计。
- 测试：`v2/tests/test_r104_validate_chemistry.py` 3 条：真实 `validate_payload` 返回 chemistry.ok=true 且五类键型齐全；临时配置注入稳定但无延迟共价双流后真实 `_validate_dir` ok=false、chemistry.ok=false、problems 含 CHEM-R9 且带“键合违规”；静态契约验证 live-validate 透传 chemistry、画布 liveChemistry 优先参与边键型渲染与调试暴露。与 R103/R100 定向 12 passed。
- 真实 Chromium：`video-work/probe_r104_live_chemistry.py` **4/4 PASS、page_errors=[]**（`interaction-r104/r104-live-chemistry-report.json`）：仅编辑 timer=2,tick 实时校验后 `__designDebug.liveChemistry.ok=true, bonds=23, types=五类, violations=[]`，DOM 32 条带 data-bond 边；`/api/workbench/validate` 返回真实 chemistry 契约；清空后 liveChemistry 仍有效且角色恢复；无 pageerror。
- 元数据：L4 新增 `test_r104_validate_chemistry.py`（L4=49）；bridge 期望更新；manifest 刷新；meta LOC 660/660；CI R1–R7 true。
- Checkpoint 状态：代码+定向测试+probe 已落并提交；R104 全量串行 pytest、真实引擎/新实例、按钮/协议审计、R93–R104 probe、强制可视化录屏、visual-grammar/interaction-audit 与 R104 packet 尚未执行，不冒充 R104 闭环。
