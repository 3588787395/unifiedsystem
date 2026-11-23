# 任务清单 · 统一体完备性平台 v3.0–v6.0

依赖顺序执行；每项完成即在 checklist.md 勾选并记录证据。

## T1 模块开关编译层（config/graph.py）
- [x] `normalize_dsl_modules(dsl)`：深拷贝、11 键形状校验（bool / {"on":bool,"config":dict}）、未知键 ConfigError；生效键剔除（timers off → pop node["timers"]；children off → 复合体 ConfigError）。（graph.py:164 MODULE_KEYS / :181 normalize_dsl_modules）
- [x] `compile_graph` 入口调用归一化（幂等，调用方 DSL 不被原地改写）。（compile_graph 首行 normalize_dsl_modules）
- [x] `ctx.build` 后处理：subscribe/produce off → 清空对应列表与 `out_kinds`；复合体 subscribe/produce off → ConfigError；全部键写 `body.modules`（bool 归一）。（_apply_module_switches :215，ctx.build 顺序 factory→switches→_validate_streams）
- [x] `_body_dict` 增 `"modules"` 镜像键。（graph.py:2735）

## T2 linter 规则 4.4（config/linter.py）
- [x] RULES 注册 `4.4 模块开关与依赖规则`（negative 规则组，dsl 缺省静默跳过）。（:909 ("4.4", _check_4_4)）
- [x] 形状/未知键 error；依赖表 `view→produce`、`ui→view`、`control→subscribe`、`observe→produce` 违约 error。（_MODULE_DEPENDS；tests/test_modules.py 20 例）

## T3 确定性生成器（config/generate.py，新增）
- [x] `generate_artifact(dsl, target)`：execution-plan / headless-script 两目标；GENERATED 头；sha256 全文哈希；source_digest 复用 designer 摘要算法；未知 target ValueError。（generate.py 全文）
- [x] headless 模板：内嵌 DSL、`_find_root()`、`from run import System`、`--iterations/--interval`、pump 循环、JSON 摘要输出。（_HEADLESS_TEMPLATE）

## T4 路由（run.py）
- [x] `POST /api/designer/generate {dsl, target}` → 200 产物包 / 400 异常惯例；导入挂接。（run.py import :55 + /api/designer/generate 路由）
- [x] `/api/graph` bodies 增 `modules` 镜像（_body_view：probe.mute 十键 false / ui.view observe+view+ui）。

## T5 界面（ui/index.html + ui/ops.js）
- [x] `#ds-gen-dialog` 对话框 + 设计器顶栏「生成」按钮（data-ds-act='generate'）。（index.html 顶栏钮 + 对话框）
- [x] `dsGenOpen/Close/Run/Save`；命令面板第 14 条「生成产物（无 UI 脚本/编译计划）」；Blob 下载。（ops.js DS_GEN 组；DS_PALETTE_CMDS 恰 14）
- [x] 预算测试上调（docstring 增量链「生成面板」）。（test_m5_visual ≤20595）

## T6 测试
- [x] `tests/test_modules.py`：形状/四生效键/复合体约束/声明镜像/lint 4.4。（20 例）
- [x] `tests/test_generate.py`：确定性、头、未知 target、无头脚本子进程实跑、不同 DSL 不同哈希。（12 例）
- [x] 预算断言更新；全套件回归（基线 1471+223 → 1503 全过 exit 0；规则 32→33 锚点测试随 4.4 上调）。

## T7 实证
- [x] v4 设计实例（evidence/designs/4.json：v3 + ui.view 声明模块 + probe.mute 十开关全关）。（编译 8 体 12 流，lint 4.4 零命中）
- [x] 服务起 → 应用 v4 → `/api/graph` 证 modules 镜像与静默节点 → 生成无头脚本独立运行。（8801；exit 0 JSON 摘要；sha 磁盘一致）
- [x] 浏览器实证：设计器生成对话框（哈希可见）、运行甲板截图存 evidence/screenshots/。（33-*.png 两张 + 33-e2e-result.json）
