# 运行截图留存清单（2026-11-21）

**授权**：用户指令（2026-11-21）——「不用争辩，按强制可视化要求，你把各个功能运行截图，留存验证」。
**任务性质**：按《可视化强制要求 v1.0》（docs/deepseek_text_20261111_31e20d.txt）对量化交易系统工作台全功能做**运行时截图留存**，作为可视化要求执行情况的验证证据。

## 采集方式

- 启动：`python run.py --port 8765`（服务端数据源探测：本机通达信数据在位 → tdx/real 变体启动＝同一 91 体业务图＋真实行情源；`--dsl` CLI 默认 business，run.py:1966；引擎后台线程运行），UI <http://127.0.0.1:8765>。
- 浏览器：Microsoft Edge headless（Playwright），视口 1680×1050。
- 采集脚本：`refs/shots/capture_shots.py`（第一轮）、`refs/shots/capture_shots_pass2.py`（第二/三轮）、`refs/shots/capture_final.py`（终采，内嵌服务器子进程）。
- 采集时段：2026-11-21 11:31–12:36（Asia/Shanghai）。

## 校验方式与结论

- 逐张校验：PNG 头尺寸解析＋PIL 灰度标准差（缩略图 480px，空白判定阈值 std<2.0）。
- **结论：42 张全部有效，0 空白，0 异常**（灰度 std 范围 14.3–70.5；详见 `png-verify.json`）。
- 采集日志：`capture-log.json`（第一轮 40 条）、`capture-log-final.jsonl`（终采逐条落盘）。

## 截图 → 功能 → 需求锚点

### A. 工作台总览与顶栏

| 文件 | 功能 | 锚点 |
|---|---|---|
| 01-full-workbench.png | 全工作台运行态总览（十三面板＋卡片连线＋运维层） | 《可视化强制要求 v1.0》工作台主界面（VU-01） |
| 02-topbar.png | 顶栏：模式条（运行/设计/调试/回放/仿真/演示）、状态芯片、控制按钮组 | 同上；模式体系见《需求 v0.7》 |
| 31-final-full.png | 终态全屏（采集收尾时） | 同上 |

### B. 运维层（六画布＋运维条）

| 文件 | 功能 | 锚点 |
|---|---|---|
| 03-ops-grid.png | 六运维画布网格：引擎循环/事件流/定时器/全局状态/健康监控/权益曲线 | 《可视化强制要求 v1.0》运维总览区 |
| 03b-ops-bar.png | 运维条：DSL 切换、导入、回测、测试、持久化、跨进程、故障注入、风险注入、面板收展 | 同上 |

### C. 画布与卡片

| 文件 | 功能 | 锚点 |
|---|---|---|
| 04-canvas.png | 业务图卡片画布（91 卡/11 列/99 流，视口内可见子集；tdx/real 变体） | 《可视化强制要求 v1.0》节点画布；91 体全图＝本规范任务 7–11 补全的算子库运行态 |
| 05-card-0.png / 05-card-1.png / 05-card-2.png | 业务图前 3 张卡特写（DSL 序：心跳时钟（container）/交易日历/时间源；卡头状态、端口区、六槽摘要区、五段区、绩效行＝卡片四区） | 同上；四区/五段/六槽＝任务 17 缺口 4/6/1 |
| 06-card-selected-canvas.png | 选中卡片：画布高亮＋联动检查器 | 同上 |
| 30-xproc-canvas.png / 30b-xproc-topbar.png | 跨进程模式：画布与顶栏联动 | 《需求 v0.7》跨进程协作 |

### D. 侧栏十三面板（可观测性）

| 文件 | 功能 | 锚点 |
|---|---|---|
| 07-body-inspector.png | 实体检查器：当前卡片实体字段与值 | 《可视化强制要求 v1.0》检查器 |
| 08-six-slots.png | 六槽视图 | 六槽族 VU-05/06/07/08（按既有承载） |
| 09-event-tracer.png | 事件追踪器：实时事件流 | 《需求 v0.7》事件追踪（F-EVT 族） |
| 10-engine-loop.png | 引擎循环：心跳与循环计数 | 《需求 v0.7》引擎主循环 |
| 11-timer-heap.png | 定时器堆：到期队列 | 《需求 v0.7》定时器 |
| 12-subscription-table.png | 订阅表：事件订阅关系 | 《需求 v0.7》订阅 |
| 13-port-inspector-default.png | 端口检查器（默认态） | 《需求 v0.7》端口 |
| 14-port-registry.png | 端口注册表 | 同上 |
| 15-port-match.png | 端口匹配 | 同上 |
| 16-formula-registry.png | 公式注册表 | 《需求 v0.7》公式（F-STR 族） |
| 17-function-tracer.png | 函数追踪器：函数调用耗时 | 《需求 v0.7》函数追踪（F-OP 族） |
| 18-snapshot-viewer.png | 快照查看器：系统快照 | 《需求 v0.7》快照 |
| 19-fail-isolation.png | 失败隔离面板（默认态） | 《需求 v0.7》失败隔离 |
| 20-refactor.png | 重构面板 | 《需求 v0.7》重构 |
| 21-linter.png | 检查器面板（静态检查结果） | 《需求 v0.7》静态检查 |

### E. 浮层

| 文件 | 功能 | 锚点 |
|---|---|---|
| 22-legend.png | 图例浮层：画布元素图例说明 | 《可视化强制要求 v1.0》图例 |
| 23-help.png | 帮助浮层：操作指南 | 同上 |

### F. 六模式

| 文件 | 功能 | 锚点 |
|---|---|---|
| 24-mode-design.png | 设计模式 | 《需求 v0.7》模式体系 |
| 24-mode-debug.png | 调试模式 | 同上 |
| 24-mode-replay.png | 回放模式 | 同上 |
| 24-mode-simulate.png | 仿真模式 | 同上 |
| 24-mode-present.png | 演示模式 | 同上 |

### G. 回测

| 文件 | 功能 | 锚点 |
|---|---|---|
| 25-backtest-summary.png | 回测摘要（运维条触发） | 《需求 v0.7》回测 |
| 25b-backtest-full.png | 回测全屏视图 | 同上 |

### H. 风险与审计

| 文件 | 功能 | 锚点 |
|---|---|---|
| 26-risk-badge.png | 风险注入后：绩效列头风险徽章 | 《需求 v0.7》风险提示 |
| 27-audit-drawer.png | 审计抽屉：风险注入的审计链记录 | 《需求 v0.7》审计 |

### I. 故障注入与失败隔离（运行时实录）

| 文件 | 功能 | 锚点 |
|---|---|---|
| 28-fault-drawer.png | 故障注入抽屉（默认态） | 《需求 v0.7》故障注入 |
| 29-fault-injected.png | 故障注入结果：抽屉回显「注入异常: 模拟故障」 | 同上 |
| 29b-fail-isolation.png | 隔离面板实录：`clock.heartbeat隔离失败 3 · 0.0ms / 注入异常: 模拟故障 / 连续 3 次失败自动隔离` | 《需求 v0.7》失败隔离（连续失败自动隔离） |
| 29c-isolated-canvas.png | 画布实录：被隔离卡片状态 | 同上 |

**运行时文本证据**（终采日志原样，见 `capture-log-final.jsonl`）：
注入后健康面板：`clock.heartbeat隔离失败 3 · 0.0ms / 注入异常: 模拟故障 / 连续 3 次失败自动隔离 · 在「注入故障」抽屉清除后重新挂载`
——即：故障注入 → 引擎运行态连续 3 次失败 → 自动隔离 → 抽屉清除后重新挂载，全链路运行时验证通过。

## 本规范交付物 → 截图对照（2026-11-21 勘误补注）

**勘误**：本清单初版 C 组把业务图画布误标为「三卡连线（源→加工→汇出）」——错。默认启动经服务端数据源探测（本机通达信数据在位）即以 tdx/real 变体运行同一 91 体业务图（`--dsl` CLI 默认 business，run.py:1966）。实测（`probe-result.json`/`probe2-result.json`，2026-11-21 13:36/13:41）：`/api/graph` cards=91、columns=11、streams=99；DOM `#columns .card`=91、`details.panel`=13；`config/ports.py FAMILIES`=158；首三卡＝心跳时钟/交易日历/时间源。补证截图：`32-business-canvas-wide.png`（1920×1080 宽幅全景）、`34-cards-montage-91.png`（91 卡逐卡截取编号蒙太奇：13×7 满编 01–91，逐格像素自检 91/91 格无空白、std 最低 21.17/均值 26.74，`probe3-result.json`/`probe4-result.json`）、`34-cards-91-names.txt`（91 卡名单，DOM 序＝列序）。`33-business-columns.png` **作废**：2908×5513 超大元素整截时浏览器仅绘制视口内区域、视口外全部未绘制（像素分析：94% 纯黑、8×8 网格第 3–8 行全零）——教训：超大元素整截不可作证据，须逐卡滚动截取。

本规范（audit-and-complete-all-plans，任务 5–17）交付物在截图中的对应：

| 本规范交付物 | 截图证据 |
|---|---|
| 65＋10 算子补全（任务 7–11，❌65→0；业务图 91 体/91 卡/99 流全图运行） | 34 蒙太奇（01–91 满编）＋34 名单、04/05/06、25/25b、01/31 |
| 16 公式函数＋函数族注册表浏览（任务 5＋缺口 8b 合并总览） | 16-formula-registry |
| 端口族 14→158（任务 6，config/ports.py FAMILIES） | 14-port-registry；探针实测 158 |
| SixSlotViewer 新建面板（缺口 1） | 08-six-slots |
| PortInspector 新建面板（缺口 2） | 13/14/15 三视图 |
| FunctionTracer 新建面板（缺口 3，sys.setprofile 采样） | 17-function-tracer |
| 卡片四区合并收口（缺口 4） | 05-card-0/1/2、01/31 |
| 五段流程区＋BodyInspector 逐段追踪（缺口 6） | 07-body-inspector、05 系列五段区 |
| 图例端口族标记（缺口 7/10） | 22-legend |
| Linter 五负面规则全拦截（缺口 11） | 21-linter |
| EngineLoop 分配计数（缺口 12） | 10-engine-loop |
| 引擎抽象框/卡顶签名（缺口 15） | 01/31/04 |
| 故障注入→连续 3 次失败自动隔离→重挂载全链路 | 28/29/29b/29c |
| 套件 344 → 1224 passed＋32 subtests | tasks.md 任务 17 归档注（审核亲跑 439.38s 复认） |

## 任务 18 交付物 → 截图对照（2026-11-21 单元 1–6，m18-00..14 共 15 张）

任务 18（可视化收口裁量族落地）新增 15 张截图，前缀 `m18-`，不覆盖既有 42 张；由自包含脚本 `../capture_m18.py`（主采，fetch 冻结法：实时态实录变化帧＋冻结态稳定面板）＋`../capture_m18_flash.py`（槽变更高亮专项）采集，服务器子进程 `--port 8766`，逐条日志 `capture-log-m18.jsonl`，像素校验 `png-verify-m18.json`（15 张全部 PNG 有效、std≥17.5、无空白）。

| 截图 | 任务 18 交付物（单元） | 规范锚点 |
|---|---|---|
| m18-00-workbench.png | 调试视图全开的工作台整页全景（任务 18 后形态） | 总览 |
| m18-01-slotlog-open.png | 单元 1（③U2/U3）：SixSlotViewer 点击 S 槽展开——schema/当前值/最近 10 次变更记录＋来源归因 | 矩阵 S4/S21；测试 test_m18_slotlog.py |
| m18-02-slot-ring.png | 单元 3（①S14）：L 槽环形缓冲格子（键 tail 末值序列，新值在右） | 可视化规范 L260-284 |
| m18-03-slot-nav.png | 单元 2（①S2/②VU-08）：槽间跳转 ◀/▶（S 槽视图切上一/下一槽） | 矩阵 S2 |
| m18-04-b-bindings.png | 单元 2（①S8/②VU-08）：B 槽绑定表展开——绑定 dispatch 规则全量＋固定跳转表 | 矩阵 S8 |
| m18-05-v-grid.png | 单元 3（①S15/③U4）：V 横截面网格（top 按值降序＋排名，数据源 portfolio.weights risk_weights） | 可视化规范 L260-284 |
| m18-06-slot-pie.png | 单元 3（业务 7/①S16）：权重饼图（CSS conic-gradient，六色止点＋占比图例） | 矩阵 S16；测试 test_m18_slotvalues.py |
| m18-07-primcalls.png | 单元 5（①S18/①S5 F 面）：「原语调用」标签页——最近 10 次：原语名/参数摘要/影响槽/耗时 | 可视化规范 L273-278；测试 test_m18_primitives.py |
| m18-08-xvalidate.png | 单元 4（②VU-14/③F4）：交叉验证 12 对全过（max\|Δ\|≤4.3e-14 tol 1e-12＋P² 相对 3.1%≤5%） | 13.5.2；config/xvalidate.py；测试 test_m18_accel.py |
| m18-09-rankchange.png | 单元 4（②VU-16/③F6）：形态 C 排名变化（V 槽变更记录 5 条，iter/键 old→new） | 13.5.x；矩阵 VU-16 |
| m18-10-familyd.png | 单元 4（②VU-17/③F7）：形态 D 定时调用面板（dret.iterations＋收敛/降级状态） | 13.6；矩阵 VU-17 |
| m18-11-accel.png | 单元 4（②VU-15/③F8）：加速面板四层十项（FOUR_LAYERS＋ACCEL_CHECKLIST 全量） | 13.6/13.11；config/accel.py |
| m18-12-accel-badge.png | 单元 4（②VU-15）：右下角 #accel-badge 加速徽标 | 13.11 |
| m18-13-prim-chips.png | 单元 5（①S5 viz）：算段原语图标序列（五类字形 状/计/时/出/子×N，.prim-chip） | 可视化规范 L267-271 |
| m18-14-slot-flash.png | 单元 5（①S5 viz）：槽变更高亮实录（.slot-flash 620ms 闪烁窗内抓拍，字节变化触发） | 可视化规范 L267-271；测试 test_m18_primitives.py |

采集要点（复现即证据）：v1 直拍因 UI 每 2s 重建 innerHTML 导致节点 detach 全灭（仅 accel-badge 存活）——v3 起改「实时态 evaluate 查询＋rect 抓拍、冻结态 window.fetch 永挂起桩停摆轮询后 locator 直拍」两段法；m18-14 为引擎运行中实录（第 4 次检测到字节变化触发闪烁，`capture_m18_flash.py` 150s 窗内滚入＋抓拍成功）。

## 任务 19 交付物 → 截图对照（2026-11-22 场动态数值层 12 行，m19-00..09 共 10 张）

任务 19（需求矩阵场动态数值层落地 12 行：F-DYN-04/06/07/08/09/10、V-OP-07、V-DYN-01/02/06/07、验收 #8）新增 10 张截图，前缀 `m19-`，不覆盖既有 57 张（42＋15）；由自包含脚本 `../capture_m19.py`（v3）采集：服务器子进程 `run.py --port 8766`（端口预检），Edge headless `channel="msedge"` 1680×1050，交互走真实应用函数（`btn-legend.click()`/`showTooltip()`/`applyFieldMode()`），逐条日志 `capture-log-m19.jsonl`（15 条全 OK），像素校验 `png-verify-m19.json`（10 张全部 PNG 有效、std 16.9–36.0、无空白）。

| 截图 | 任务 19 交付物 | 规范锚点 |
|---|---|---|
| m19-00-workbench.png | 工作台整页全景（场动态层全量运行：卡片漂移/热点暖晕/画布场光） | 总览 |
| m19-01-controls-fieldmode.png | 顶栏 `#field-mode` 模式选择器（backtest 默认态；F-DYN-10） | F-DYN-10；config/field.py FIELD_MODES |
| m19-02-legend-field.png | 图例「场动态」段（V-DYN-01/02/06/07＋F-DYN-04/08 色块；btn-legend 真实路径 372×940） | §3.4/§1.6 |
| m19-04-tooltip-field.png | 卡片 tooltip `.tt-field` 场值行（showTooltip 真实函数＋真实卡数据，320×200 实测） | §3.4；app.js tt-field |
| m19-03-hotspot-card.png | clean.hotspot 热点卡（`--fd-hot` 0.300 暖晕＋`--fd-g` 0.250 引力内晕＋field-glow 画布光） | V-DYN-01/F-DYN-04 |
| m19-05-drift-a.png / m19-06-drift-b.png | 漂移双帧 0.70s 间隔（rect 差 dx=11.35/dy=4.22px，field-drift 实动非假动画） | V-OP-07/F-DYN-07 |
| m19-07-particles.png | 主画布粒子沿真实事件流路径（circle.particle 175 个，采样 [245,945]/[265,766]/[277,481]） | V-DYN-02/V-DYN-07 |
| m19-08-live-mode.png | `applyFieldMode('live')` 切换后顶栏（select change 同函数真实路径；`--fd-dur` 3801ms→4706ms） | F-DYN-10；drift_period_ms 4200→5200 |
| m19-09-live-card.png | live 模式热点卡（halo 0.300→0.180、ampX 5.20→4.00px，模式参数真实重算） | F-DYN-06/07/10 |

采集要点（复现即证据）：v1 `--disable-gpu` 软件渲染拖垮帧管线→rAF 停滞→Playwright click 稳定性门禁超时（#btn-legend 卡 waiting-for-stable）；v3 改 `channel="msedge"` 零自定义参数启动（raf-health=raf-ok 根因确认）＋clip 视口坐标系（page.screenshot 的 clip 为视口系；两 overlay `#legend`/`#tooltip` 均 position:fixed）＋scrollIntoView(center) 四边钳制后 15/15 全绿。诚实披露：默认演示 DSL 通过率 1.0→折叠压力 0.45<0.55 阈值，`.field-fold` 0 张、`outflow` 1.0 粒子不减速（涌现数据依赖，验收 #8 演示口径）；`pass` null＝submitted=0 的诚实空值（app.js fieldPassRate）。

## 留存说明

- 本目录全部 PNG 即「留存验证」交付物；`png-verify.json`/`png-verify-m18.json`/`png-verify-m19.json` 为逐张像素校验记录，`capture-log.json`/`capture-log-final.jsonl`/`capture-log-m18.jsonl`/`capture-log-m19.jsonl` 为采集过程日志。
- 截图为运行时实录（引擎后台线程运行中采集），非静态 mock。
