# R102 设计差距闭环记录（CHECKPOINT：真实代码已落，收尾证据待补齐）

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
- Checkpoint 状态：代码+定向测试已落并提交；R102 全量串行 pytest、真实引擎/新实例、按钮/协议审计、R93–R102 probe、强制可视化录屏、visual-grammar/interaction-audit 与 R102 packet 尚未执行，不冒充 R102 闭环。
