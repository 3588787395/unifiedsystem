# R101 设计差距闭环记录（CHECKPOINT：真实代码已落，收尾全量证据待补齐）

- 起始 checkpoint：`5ef9073`（R100 packet：full pytest 871、engine 6/6、buttons 82/82、protocol 60/60、probes 90/90、video 44/44、DRAFT_UNSIGNED/RC/非稳定版）。
- 唯一事实源：`docs/*.txt` 30 份；不改 docs、不改唯一清单、不重封 locks、不代签人类审批、不伪造 seal；仅在云主机 VM 仓库操作。

## R101-GAP-1 · v25.0 V11 性质推导器可替换、协议语义不变

- 设计依据：`docs/deepseek_txt_20261212_25e7c7.txt` V11（性质推导器本身可替换，替换后协议语义不变；性质只是视图，不是本体）。
- R100 现状：`properties_of` 内置纯函数写死，没有替换入口；若替换会直接改校验/角色本体。
- R101 实现：`v2/seal/properties.py` 新增 `register_property_provider(name, fn)` / `use_property_provider(name)` / `current_property_provider()`；`properties_of(body, provider=None)` 始终先运行内置 `_builtin_properties` 得到协议语义（consistent/stability/形态/方向/记忆/角色本体），可替换 provider 只接收输入深拷贝并覆盖性质视图字段，输出同时保留 `provider`、`builtin_consistent`、`builtin_role`，不得修改调用方配置；`derive_properties` 别名走同一入口，state/validate/画布实时继承。
- 测试：`v2/tests/test_r101_property_provider.py`（自定义 provider 返回自定义角色/化合价，断言 `builtin_consistent=true`、`builtin_role=纯算子`、稳定/形态/方向/记忆仍为内置语义；provider 改入参不影响原配置；显式 `provider="builtin"` 可临时覆盖；恢复 builtin 后视图回落）；与 R100 性质测试共 8 passed。
- L4 分类新增 `test_r101_property_provider.py`，`test_unittest_protocol_bridge.py` 期望 L4=45；manifest gate 223→224 pairs/0 violations。
- Checkpoint 状态：代码 + 定向测试已落并提交；R101 全量串行 pytest、真实引擎/新实例、按钮/协议审计、R93–R101 probe、强制可视化录屏、visual-grammar/interaction-audit 与 R101 packet 尚未执行（不得把本 checkpoint 冒充 R101 闭环）。
