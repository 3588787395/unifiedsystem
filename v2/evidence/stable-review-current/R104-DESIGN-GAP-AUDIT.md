# R104 设计差距闭环记录（已收尾：1 个真实差距 + 全量真实证据）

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
- 收尾状态：见第四节全量实测；代码提交 `75f2d6d`。


## 四、R104 收尾全量实测（串行、不与录屏/审计并发）

- **干净串行全量 pytest：883 passed / 25 分片**（收集 883，25 分片全 exit 0），日志 `v2/evidence/stable-review-current/pytest-r104-full.log`。
- **治理门禁**：L1 12 / L2 3 / L3 30 / L4 49 / L5 3，unclassified []；test-first manifest 238 entries / 0 violations；claims 400 PASS / 4 OPEN / 0 FAIL；CI R1–R7 true；meta LOC 660/660。
- **真实引擎/新实例**：`verify_engine_r98.py` R104 复跑 **6/6 PASS，errors=[]**（`engine-verify-r104.log/json`，含 second_fresh_spawn）。
- **真实 Chromium 交互 probe（R93–R104）**：R93 26 + R94 12 + R95 14 + R96 15 + R97 6 + R98 8 + R99 4 + R100 5 + R101 4 + R102 5 + R104 4 = **103/103，page_errors=[]**；R104 probe 实测实时校验后 `liveChemistry.ok=true, bonds=23, types=五类, violations=[]`、DOM 32 条 data-bond 边、API validate 返回真实 chemistry、清空后仍有效。
- **真实浏览器按钮审计**：**82/82 reactive，dead 0**（`audit-ui-buttons-r104.log`）。
- **协议设计界面审计**：**60/60 reactive，dead 0，PAGE_ERRORS=[]**（`audit-protocol-ui-r104.log`）。
- **强制可视化录屏（R104 代码）**：44/44 PASS，errors=[]，`613.60s`，H.264/yuv420p/1440×900/25fps，35MB；URL `https://aka.doubaocdn.com/s/VoL4zwqgid`。
- **visual-grammar / interaction-audit**：visual-grammar 44/44、37 截图、绑定 `75f2d6d`；interaction-audit 按钮 82/82、协议 60/60、交互 103/103、绑定 `75f2d6d`。
- **R104 审核包**：重建 `HUMAN-REVIEW-PACKET.html` / `SUMMARY.md` / `MANIFEST.json`（DRAFT_UNSIGNED / RC / 非稳定版，工作树 clean，pytest 883），绑定 R104 证据提交后单独提交 packet。
- **客观边界**：P0 人类审批未签署、LOCK_MISMATCH、claims #40/#42/#44/#69 OPEN，未代签/未伪造 seal；未改 docs/唯一清单；未触碰 Windows/本地 8787/本地 Edge；R104 关闭“编辑即校验缺 chemistry / 画布键型不随实时校验更新”真实差距，不宣称 30 份文档全部业务细节达到稳定版，继续进入 R105 逐条复核。
