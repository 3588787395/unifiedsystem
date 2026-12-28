# R117 活交易链：纯配置统一体的完整交易生命闭环

## 需求与边界
用户要求：真正深刻理解交易系统与生命系统，依据原始设计文档（`docs/*.txt` 30 份）完善整个程序，不堆砌、不违背 99 条约束总表、不违反手写规定（S6 / advanced 默认关闭）。

本轮的解决方式不是往引擎或元统一体里塞交易特例（违反 S1/S5/E2 与 L1/L2 行数常数），而是把交易生命拆成 **可配置的行为算子**，由元统一体生成新的统一体，再用一个独立的纯配置包装配成可运行、可被统一引擎消费的活交易系统：

- 引擎/元统一体手写核心：**未改动**（`v2/engine/**`、`v2/meta/**`、`v2/seeds/**`、`v2/core/**` 均无 diff）。
- 主配置 17 体与已有 14 种行为模板的冻结字节产物：**未改动**。
- 新配置包：`v2/systems/trading-life/config/`（12 体：8 业务 + 4 常驻内核 `meta.self`/`term.display`/`workbench.designer`/`workbench.registry`），产物全部由元统一体生成到 `artifacts/`，配置目录无任何 `.py`、业务体无 `advanced`/`code`。

## 改了什么 → 为什么

| 文件 | 改动 | 为什么 |
|---|---|---|
| `v2/resources/behavior_catalog.json` | 新增 6 个行为 kind → handler（h15–h20）及默认参数：`trading_signal`/`risk_gate`/`order_book`/`position_account`/`performance_metrics`/`event_delay` | 行为 DSL 是配置线描述业务的唯一入口；交易生命需要订单簿、持仓账本、风控、绩效、显式延迟等真实资源算子，而不是玩具公式 |
| `v2/resources/codegen_templates.py` | 新增 h15–h20 生成模板（信号、风控、订单簿、账本、绩效、延迟队列） | 让元统一体按配置生成 L4 产物（GENERATED 头 + sha256 自洽），业务实现不手写 |
| `v2/workbench.py` | `BEHAVIOR_KINDS`/白名单参数/端口类别与 `validate_behavior` 校验扩展（必需字段、订阅匹配、参数范围，空壳配置拒绝） | 纯配置流程（校验→测试→生成→发布→引擎消费）必须识别并约束新行为，防止堆空壳 |
| `v2/runtime/definition_tests.py` | 属性测试在找不到内存工厂时按 `body.id` 回退加载 `artifacts/<id>.generated.py`（跳过 `meta.generator`/`terminal.display` 内核） | 新配置包独立运行时，定义属性测试由真实生成产物提供算子，不依赖主配置注册表 |
| `v2/systems/trading-life/config/**`、`artifacts/**` | 新建纯配置包与 12 份生成产物（24 文件） | 独立、可重新生成、可启动驾驶舱的活交易系统，且不动冻结的主 17 体配置 |
| `v2/tests/test_trading_life_system.py` | 新增 11 个测试：纯配置生成/字节稳定、拓扑无默认回退、工作台拒错、生活环境 T1–T7、90 刻度真实闭环、风控停牌恢复与敞口、订单状态机/滑点/撤单、账本恒等式、延迟队列、回放确定性/删除检验、说明书归环 | 先测后留档，全部断言落具体数值/状态/结构，无 skip/xfail |
| `v2/tests/test_r50_audit_fixes.py`、`v2/tests/test_constraint_static_r18.py` | 行为模板唯一性断言由硬编码 14 改为 `len(set)==len(handlers) 且 >=14` | 新增 6 个 handler 后仍验证“无重复 handler”且不破坏旧契约 |
| `v2/tests/test_unittest_protocol_bridge.py`、`v2/tools/test_layers_report.py` | 新测试登记 L4 白盒层，L4 计数 61→62 | 测试五层分层规则要求每个测试文件归类且无 unclassified |
| `v2/evidence/audit/claims/CLAIMS-MAP.json` | 刷新被改文件（`codegen_templates.py`/`test_r50`/`test_constraint_static_r18.py`）的证据哈希 | claims 台账要求证据哈希与当前文件一致，保持 400 PASS/4 OPEN/0 FAIL |
| `v2/tools/verify_trading_life.py`、`v2/evidence/trading-life/**` | 新验证脚本、verify.json、真实浏览器截图、报告、pytest/claims/CI 证据 | 可复现命令 + 真实运行证据，不以静态检查替代动态验证 |

## 活交易链拓扑（8 业务统一体，全部由配置声明订阅/产出）
`market_feed`（行情 tick_source）→ `market.bars` → `factor_ma`（SMA 5 rolling_indicator）→ `factor.ma` → `alpha_signal`（trading_signal 交叉信号）→ `trade.signals` → `risk_gate`（风控闸门：回撤停牌/异滞恢复、胜率规模、敞口截断）→ `trade.orders` → `order_book`（订单状态机 NEW→ACKED→PARTIAL→FILLED/CANCELED/REJECTED、流动性上限部分成交、滑点、手续费、超时撤单）→ `exec.fills` → `position_account`（现金/持仓/均价/已实现/浮动盈亏/手续费/权益/峰值/最大回撤/胜率）→ `trade.account` → `performance_monitor` → `trade.performance` → `feedback_delay`（event_delay 定时出队，显式延迟 2 刻度）→ `feedback.performance` → `risk_gate`。
反馈环由 `feedback_delay` 显式打断（风控不直接订阅账户），满足 U11/R9 与反馈环延迟约束。

## 真实引擎 90 刻度实测（`python3 v2/tools/verify_trading_life.py --write`）
- 行情 90 根；因子 90；信号 10；风控批准 10、拒绝 0、未停牌；订单簿成交 29（部分成交 19）；账户成交 29。
- 账户：现金 109348.85293，持仓 -67.8571，均价 128.932514，已实现 644.780488，浮动 9.798294，手续费 44.913878，权益 100609.664728，峰值 100692.145752，最大回撤 0.003515，总收益 0.006097，胜 7/负 9，胜率 0.4375，成交额 149712.927962。
- 会计恒等式 `equity == cash + position*last_price` 误差 < 1e-6；`100000 + realized + unrealized - fees - equity` 误差 < 0.01（四舍五入）。
- 延迟队列：入队/出队 119/117，溢出 0，最近反馈 `queued_tick=88, released_tick=90, delay_ticks=2`。
- 生活环境门禁 T1–T7 全 True；`pipeline.check`、`operator_layer_check`、`stream_contract_problems`、`derive_bonds` 全通过。

## 界面与说明书验证
- `python3 v2/cli.py run --config-dir v2/systems/trading-life/config --artifacts-dir v2/systems/trading-life/artifacts --port 27680` 实际启动；
- Playwright 无头 Chromium（1680×980）打开驾驶舱：页面标题 `统一体系统 v2 · 显示终端`，0 pageerror，画布显示 12 体 / 22 流 / 16 事件，8 个业务统一体全部出现；`/api/workbench/state` 返回 `bodies=12`、`config_dir=v2/systems/trading-life/config`；截图 `01-live-canvas.png`。
- 生命说明书全仓重扫：模块 903、函数 7042、已映射 7042、游离 0、冗余候选 0、重复定义 0、42 步主生命链 42/42、完整度 complete=true（新增行为模板、测试与产物均自动归环，无零散项）。

## 验证结果
- 定向回归（r50、r18、纯配置工作台、生活门禁、元生成、生命说明书、属性提供者、韧性、工作台后端深度）：84 用例中仅 claims 哈希过期 1 失败，刷新台账后通过。
- 全量 `python3 -m pytest v2/tests -q`：见 `pytest-full.log`（提交前最终结果：972 passed in 1052.55s (0:17:32)）。
- `python3 v2/tools/claims_audit.py --json`：ok=true，404 条，400 PASS / 4 OPEN（既有 #40/#42/#44/#69 人类/外部项）/ 0 FAIL。
- `python3 v2/tools/ci_r1_r7.py`：见 `ci-r1-r7.json`。
- `python3 v2/tools/test_first_gate.py check`：279 对留档，0 违规。
- `python3 v2/tools/test_layers_report.py --write --json`：ok=true，L1=12/L2=3/L3=30/L4=62/L5=3，unclassified=[]。

## 边界声明
- 本轮未启用阶段2锁、未完成 P0 人类正式审批，也未宣称独立审核通过；仅完成开发、自测、证据与本地动态验证。
