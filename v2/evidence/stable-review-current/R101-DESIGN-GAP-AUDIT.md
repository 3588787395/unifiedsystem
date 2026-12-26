# R101 设计差距闭环记录

- 起始 checkpoint：`5ef9073`（R100 packet：full pytest 871、engine 6/6、buttons 82/82、protocol 60/60、probes 90/90、video 44/44、DRAFT_UNSIGNED/RC/非稳定版）。
- 唯一事实源：`docs/*.txt` 30 份；不改 docs、不新建清单、不重封 locks、不代签人类审批、不伪造 seal；仅云主机 VM 仓库。
- 本轮继续对 30 份文档逐份复核，并重点复查 `deepseek_txt_20261212_25e7c7.txt`（v25.0）与 v20/v21/v22/v23 的交叉验收项。

## 一、30 份文档复核重点（本轮新增验证）

- v25.0 §4.2 明确：性质推导器是**元统一体 fn 的一部分**；输入 8 字段配置，输出性质集合 + 自洽性检查；性质推导是纯函数；稳定性=false → 生成失败。R100 只把推导放在 `seal/properties.py` 并由 workbench/画布调用，元统一体 fn 本身未产出 `性质/键合` —— R101 真实缺口。
- v25.0 §4.2 同时要求性质推导可验证纯函数；为使推导器可测试替换、且替换不改变协议校验语义，R101 补了 provider 注入入口（扩展健壮性，不冒充原文档 V11）。
- v25.0 V11 原文是“性质与键合对应：化合价决定能连几个、方向性决定键型、稳定性决定能否存在”，已由 R100 `properties_of`（valence/ports/direction/stability/consistent）+ `bonds_of`（五键型/延迟 CHEM-R9/过滤 CHEM-FILTER）与 v21 阵法 R1–R18 校验配合覆盖。
- 其余 29 份文档的验收项沿用 R100 全量逐份台账复核结论（R100 台账 30 行，本 R101 未改 docs/清单），本轮真实新增改动只落在 `v2/seal/properties.py` / `v2/meta/meta_body.py` 与测试，不触碰冻结引擎与协议骨架。

## 二、R101 已关闭的真实差距

### R101-GAP-1 · 性质推导器可替换注入（v25 §4.2 纯函数可验证扩展）

- R100 现状：`properties_of` 内置纯函数写死，无替换入口，无法在不改协议语义的前提下替换性质视图推导器。
- 实现：`v2/seal/properties.py` 新增 `register_property_provider(name, fn)` / `use_property_provider(name)` / `current_property_provider()`；`properties_of(body, provider=None)` 始终先运行内置 `_builtin_properties` 得到协议语义（consistent/stability/形态/方向/记忆/角色本体），可替换 provider 只接收输入深拷贝并覆盖性质视图字段，输出同时保留 `provider`、`builtin_consistent`、`builtin_role`，不得修改调用方配置；`derive_properties` 别名走同一入口，state/validate/画布实时继承。
- 测试：`v2/tests/test_r101_property_provider.py`（自定义 provider 返回自定义角色/化合价，断言 `builtin_consistent=true`、`builtin_role=纯算子`、稳定/形态/方向/记忆仍为内置语义；provider 改入参不影响原配置；显式 `provider="builtin"` 临时覆盖；恢复 builtin 后视图回落）。

### R101-GAP-2 · 元统一体 fn 真正产出性质集合与键合（v25 §4.2 / V9）

- R101 复核发现：R100 的性质推导仅由 workbench/canvas_design 调用，`MetaBody.fn` 接收 `ConfigChange` 后没有产出 `性质/键合`，不满足 v25 §4.2“性质推导器是元统一体 fn 的一部分”。
- 实现：`v2/meta/meta_body.py` 导入 `properties_of` / `bonds_of`；`state` 新增 `性质`、`键合`；`_apply_config` 在配置合法落库后，由元统一体 fn 对每个统一体真实推导 `性质`（角色/化合价/方向/稳定性/自洽等）并对整套配置推导 `键合`（五键型/计数/违规）；被拒配置不污染已接受配置的性质/键合。
- 测试：`test_r101_v25_4_2_meta_body_fn_derives_properties_and_bonds_from_accepted_config`——真实 `load_config` 通过 `MetaBody.fn(ConfigChange)` 后断言 `state["管线状态"]["valid"]=true`、输出 RenderFrame、`状态 性质` 数量与配置体一致且 `factor_calc`=有状态统一体/价2/consistent、`键合.ok=true` 五类类型齐全且配位键≥1。
- 测试合计：R101 + R100 性质测试 **9 passed**；R101 L4 分类 1 个测试文件（L4 总计 45），manifest 已刷新。

## 三、R101 收尾证据（执行后更新，不预填）

- 待执行：干净串行全量 pytest（当前应为 873 条）、真实引擎/新实例、按钮 82/82、协议 60/60、R93–R101 交互 probe、强制可视化录屏、visual-grammar/interaction-audit 重建、审核包与 packet。
