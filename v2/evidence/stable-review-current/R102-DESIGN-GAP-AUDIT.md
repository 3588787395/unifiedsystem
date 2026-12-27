# R102 设计差距闭环记录（已收尾：3 个真实差距 + 全量真实证据）

- 起始 checkpoint：`b945537`（R101 packet：full pytest 873、engine 6/6、buttons 82/82、protocol 60/60、probes 94/94、video 44/44、DRAFT_UNSIGNED/RC/非稳定版）。
- 唯一事实源：`docs/*.txt` 30 份；不改 docs、不改唯一清单、不重封 locks、不代签、不伪造 seal；仅云主机 VM 仓库。

## R102-GAP-1 · v25.0 V13：人/AI 只填配置，角色由性质自动确定；画布不得把配置 role 当权威

- 设计依据：`docs/deepseek_txt_20261212_25e7c7.txt` §4.3（角色不是“填”的，是“涌现”的；给定配置→推导性质→确定角色）、V13（AI 只填配置，性质自动推导，角色自动确定）。
- R101 现状：`Workbench.state()` 与画布卡片 `dw-sub` / `data-role` 展示配置 body.role（如“算子”），与性质推导出的角色（如“有状态统一体”）割裂；配置未填 role 虽能校验，但画布无权威推导角色标识。
- R102 实现：
  - `v2/workbench.py` `state()` 每个 body 新增 `derived_role`（=properties.role）与 `role_source="derived"`，保留原始 `role` 供审计，不伪造配置字段。
  - `v2/terminal/static/design-workbench.js` 卡片 `roleText = (pr && pr.role) || b.role || '统一体'`；`data-role` 与 `dw-sub` 使用推导角色为准，新增 `data-derived-role`；配置 role 仅作未推导前回退（AI 仅填配置也能正确显示涌现角色）。
- 测试：`v2/tests/test_r102_role_derived.py` 2 条（去掉 factor_calc 的 role 字段后真实 `validate_payload` 仍 ok 且 properties.role=有状态统一体；state 每体 derived_role=properties.role/role_source=derived；画布静态契约使用推导角色与 data-derived-role）；与 R100/R99 回归共 12 passed。
- 元数据：L4 分类新增 `test_r102_role_derived.py`，L4=46；bridged 期望更新；manifest gate 刷新。
- 收尾状态：见第四节全量实测；代码提交 `bc9c5b2`（含 R102-GAP-1/2/3）。

## R102-GAP-2 · v25.0 V11：稳定性=false → 不得存在/生成（真实生成器与元统一体双硬门）

- R102 复核发现：`Workbench._generate()` 直接进入 `pipeline.generate`，未强制检查 `properties.stability`；一个八隅体不饱和（如 timer end_time 非法）配置绕过上层 `validate_payload` 直达生成器时仍会产出 `generated.py`；`MetaBody._apply_config` 仅用阵法 validate + 色身 check，未把性质稳定性作为显式接收条件。
- 实现：
  - `v2/seal/properties.py` 新增纯函数 `unstable_bodies(config)`：递归检查 bodies/children，输出不稳定 id 与八隅体不饱和原因。
  - `v2/workbench.py` `_generate()` 入口先检查 `unstable_bodies(cfg)`，非空直接 `ValueError("V25 稳定性=false 禁止生成（V11 稳定性决定能否存在）: ...")`，不写任何生成产物；所有 apply/publish/candidate 生成路径共用 `_generate` 受保护。
  - `v2/meta/meta_body.py` `_apply_config()` 把 `unstable_bodies(config)` 作为 `V25` 问题并入报告，`valid=false` 并进入被拦配置列表、不更新配置库/性质库（meta 保持 660 行 ≤660）。
- 测试：`v2/tests/test_r102_stability_gate.py` 前 2 条：真实 Workbench `_generate` 对不稳定配置抛错且无 `generated.py`，合法配置正常产出；真实 `MetaBody.fn(ConfigChange)` 拒绝不稳定配置、问题 `rule=V25`、性质库未污染。

## R102-GAP-3 · v25.0 V11/V12：性质推导必须覆盖嵌套 children 全层级

- R102 复核发现：`MetaBody.state()["性质"]` 只对顶层 17 个 body 推导，配置中 `signal_pool` 的 2 个嵌套子体（`pool.command.feed`、`pool.drain`）未进入性质集合；稳定性门也只查顶层，嵌套子体不稳定会漏过。
- 实现：
  - `v2/seal/properties.py` 新增纯函数 `all_properties(config)`，递归 bodies/children 产出 19 个统一体的性质（顶层 17 + 嵌套 2），同一抽象“结构→配置→性质→角色”贯通嵌套层级。
  - `MetaBody` 的 `性质` 改为 `all_properties(config)`；稳定性门统一用递归 `unstable_bodies(config)`；嵌套子体不稳定同样以 `V25` 拒绝且 `where=子体 id`。
- 测试：`test_r102_stability_gate.py` 第 3 条（19 个性质、含 `pool.drain`；嵌套子体清空 fn 后递归门捕获并真实 MetaBody 拒绝、问题定位到子体 id）；R101 测试同步期望 19 个性质（17 顶层 + 2 嵌套）。
- 真实 Chromium：`video-work/probe_r102_derived_role.py` **5/5 PASS、page_errors=[]**（报告 `interaction-r102/r102-derived-role-report.json`）：state 17 个 body 全部 `role_source=derived`/`derived_role=properties.role`/画布 data-role/data-derived-role/徽标/dw-sub 一致；仅编辑 timer=2,tick 后画布自动变“纯池”；清空恢复“有状态统一体”；对去 role 的 body 调 `/api/workbench/validate` ok=true 且自动推导角色；原配置 role=算子 与推导角色分离。
- 元数据：L4 新增 `test_r102_stability_gate.py`（L4=47）；manifest 231 entries/0 violations；CI R1–R7 true；meta LOC 660/660。


## 四、R102 收尾全量实测（串行、不与录屏/审计并发）

- **干净串行全量 pytest：878 passed / 25 分片**（收集 878；25 分片全 exit 0），日志 `v2/evidence/stable-review-current/pytest-r102-full.log`（含 `TOTAL: 878 passed / 25 chunks / collected 878`）。
- **治理门禁**：L1 12 / L2 3 / L3 30 / L4 47 / L5 3，unclassified []；test-first manifest 231 entries / 0 violations；claims 400 PASS / 4 OPEN / 0 FAIL；CI R1–R7 全 true；meta LOC 660/660。
- **真实引擎/新实例**：`verify_engine_r98.py` R102 复跑 **6/6 PASS，errors=[]**（`engine-verify-r102.log/json`，含 second_fresh_spawn 新实例）。
- **真实 Chromium 交互 probe（R93–R102）**：R93 26/26、R94 12/12、R95 14/14、R96 15/15、R97 6/6、R98 8/8、R99 4/4、R100 5/5、R101 4/4、R102 5/5 = **99/99，page_errors=[]**。R102 新 probe 实测全 17 body `role_source=derived`/`derived_role=properties.role`、画布 data-role/data-derived-role/徽标/dw-sub 一致、仅改 timer=2,tick 自动变纯池、清空恢复、去 role body 调用 validate 仍 ok 且自动推导角色、原配置 role=算子 与推导角色分离。
- **真实浏览器按钮审计**：**82/82 reactive，dead 0**（`audit-ui-buttons-r102.log`）。
- **协议设计界面审计**：**60/60 reactive，dead 0，PAGE_ERRORS=[]**（`audit-protocol-ui-r102.log`）。
- **强制可视化录屏（R102 代码）**：`record_forced_visuals.py` 44/44 PASS，errors=[]，`575.00s`，H.264/yuv420p/1440×900/25fps；视频 `video-work/强制可视化-统一体配置生成与交易系统实时运行-R102.mp4`（34MB），URL `https://aka.doubaocdn.com/s/8mrqUTTwiQ`。
- **visual-grammar / interaction-audit**：visual-grammar 44/44、37 截图、绑定代码 `bc9c5b2`；interaction-audit 按钮 82/82、协议 60/60、交互 99/99、53 截图、绑定 `bc9c5b2`。
- **R102 审核包**：重建 `HUMAN-REVIEW-PACKET.html` / `SUMMARY.md` / `MANIFEST.json`（DRAFT_UNSIGNED / RC / 非稳定版，工作树 clean，pytest 878），绑定 R102 证据提交后单独提交 packet。
- **客观边界**：P0 人类审批未签署、LOCK_MISMATCH、claims #40/#42/#44/#69 OPEN，未代签/未伪造 seal；未改 docs/唯一清单；未触碰 Windows/本地 8787/本地 Edge；R102 关闭 v25 V11/V12/V13 的 3 个真实差距，不宣称 30 份文档全部业务细节达到稳定版，继续进入 R103 逐条复核。
