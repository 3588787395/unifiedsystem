# 核验清单 · 统一体完备性平台 v3.0–v6.0

## A. 硬约束（每项必查）
- [x] engine/ 零改动，ENGINE_LINE_BASELINE=1156 不变；sdk/、formulas/、app.js（4398）零改动。（改动面：config/graph.py、config/linter.py、config/generate.py 新增、run.py 路由+镜像、ui/index.html、ui/ops.js、ui/style.css、tests/*；全量 1503 exit 0 含 engine 基线测试）
- [x] 单页面不变；91 业务体不重开；端口注册表 158 不变。（单页恒四文件；test_m5_visual 预算 ≤20595 通过）
- [x] 产物证据只落 `.trae/specs/unified-body-platform-v3-6/evidence/`，不污染 artifacts/。（designs/4.json + 两产物 + 运行输出 + screenshots/）
- [x] ui 恒四文件预算测试更新且通过。（app.js 4398 / index.html 554 / ops.js 8622 / style.css 7021 = 20595 ≤ 20595）

## B. 功能核验
- [x] B1 modules.subscribe=false → 编译后 subscribe=[]，挂载后该体不被流激活。（test_modules + probe.mute 实测 sub=[]）
- [x] B2 modules.produce=false → produce=[]、out_kinds=[]；fn 仍产出按契约故障隔离（不崩系统）。（test_modules._apply_module_switches 断言）
- [x] B3 modules.timers=false → 节点定时剔除，timer_registry 无该体条目。（timers off → timer_specs=[] + timer_registrations 空）
- [x] B4 复合体 subscribe/produce=false、任意体 children=false → 配置期 ConfigError。（精确文案见 test_modules）
- [x] B5 声明七键登记 body.modules 并镜像 /api/graph bodies[].modules。（run.py _body_view 增 modules；实测 probe.mute 十键 false、ui.view observe/view/ui true）
- [x] B6 lint 4.4：依赖违约（view→produce 等 4 条）、未知键、坏形状均 error；干净 DSL 零新增 issue。（v4 实例 hits=0 errors=0；demo 图 4.4 零命中）
- [x] B7 同一 DSL+target 两次生成 sha256 相等（逐字节一致）。（UI 实发请求体 API 重发：61d6ee691b398fc9 两次一致；4.json 连发 6f3d2b35a27ce120 一致）
- [x] B8 产物含 GENERATED 头与 source_digest；未知 target ValueError/400。（HTTP 400「未知生成目标 'nope'」）
- [x] B9 无头脚本独立运行：exit 0，stdout JSON（name/iterations/bodies/streams）。（{"bodies": 9, "iterations": 3, "name": "统一体脉冲链 v4", "ok": true, "streams": 12}）
- [x] B10 界面：顶栏「生成」+ 面板命令打开对话框；生成显示哈希与字节；预览只读；下载成功。（msg「已生成 · sha256 61d6ee691b398fc9 · 8435 字节」；saveBtn enabled；#ds-gen-pre 预览）
- [x] B11 v4 实例挂载：probe.mute 静默卡片存在、无订阅产出定时；ui.view 声明模块零 lint error。（/api/graph bodies=9 streams=12；lint 0 error）

## C. 回归
- [x] C1 test_modules.py、test_generate.py 新增通过。（32/32）
- [x] C2 全套件 ≥ 1471 passed + 223 subtests，exit 0。（Ran 1503 tests — 639.9s — OK，exit 0）
- [x] C3 既有 designer/lint/graph 测试无回归（_body_dict 新键不破坏既有断言）。（13 处规则 32→33 / data-ds-act 10→11 / 面板命令 13→14 / Esc 三对话框链锚点随设计上调后 390 例先绿，再全量 1503 绿）

## D. 实证留痕
- [x] D1 evidence/designs/4.json 存在且可挂载。（apply ok name=custom bodies=9；编译 8 体 12 流）
- [x] D2 evidence/ 下生成产物样例（headless 脚本 + 运行输出 JSON）。（artifacts-v4-headless.py 8349B sha 6f3d2b35a27ce120 磁盘逐字节一致；artifacts-v4-plan.json.txt 15846B sha d83ef01c682ff332；headless-run-output.json）
- [x] D3 截图：设计器生成对话框（哈希可见）、运行甲板（probe.mute 卡片），存 evidence/screenshots/。（33-designer-generate-dialog.png + 33-run-deck-probe-mute.png + 33-e2e-result.json）
