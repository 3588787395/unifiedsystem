# VERDICT-53 · R8/R9/R10/R11 后全量独立复核裁决

- 复核轮次：R7→R11 整改后全量复核（固定 reviewer，AI 非人类审批人）
- 复核日期：2026-12-20
- 工作树：`/home/user/Doubao/chats/38461119290187010/unifiedsystem`（HEAD `84d8786d6f71187d2a5e7789d5ea62717f2774e0`）
- 独立证据目录：`v2/evidence/audit/reviewer-20261220-r11/`
- 历史裁决原件 VERDICT-42–52、r4–r7 包本轮只读，未修改；未执行 `lock.py seal`；未伪造/代签任何人类审批。

---

## 一、裁决结论（明确回答）

| 门禁项 | 结论 | 结论词 |
|---|---|---|
| 阶段 2 能否恢复 | **不能** | 不合格 / 未满足正式恢复条件 |
| 阶段 3 能否启动 | **不能**（禁止作为已完成阶段启动） | 未完成：业务模板仅编译/计划层，未活部署，CI 未跑绿 |
| 阶段 4 是否达成 | **未达成** | 自举为进程内计算，等价口径弱，回滚未真实演练 |
| 最终验收 | **未达成** | 不合格；不得宣布完成、不得封存 |

**本轮 AI 审核结论**：阶段 2 仍不合格、阶段 3 禁止启动、阶段 4 未收口、最终验收未达成。人类终审/审批是程序事实边界，**不构成放过上述未完成项的理由**；下列阻断项未闭环前，任何“可提请恢复阶段 2 / 通过”的表述都不成立。

未生成“合格封存备份”：本轮裁决不合格，未在 `audit-review-*/SEALED-PROGRESS/` 新增封存包；历史既有封存目录保持原样未改。

---

## 二、独立复跑实测记录（命令 / exit / 关键数字 / 日志）

| # | 命令 | 结果 | 日志/证据 |
|---|---|---|---|
| 1 | `python3 -m pytest v2/tests -q` | **528 passed，exit 0** | `raw/pytest-full.log` |
| 2 | `python3 v2/tools/loc.py` | engine 332 / meta 637≤660 / seed 157≤800 / formation 286≤300 / body_form 104≤200 / stub 27≤100，全部 OK | `raw/loc.log` |
| 3 | `python3 v2/tools/test_layers_report.py --write --json` | L1 6 / L2 3 / L3 6 / L4 23 / L5 3，unclassified=[]；test-first 台账 38 条 | `raw/layers.log`、`v2/evidence/test-layers/report.json`、`test-first.json` |
| 4 | `python3 v2/evidence/pure-config-r8-20261220/probe_pure_config_r8.py` | exit 0，`pure_config_ready=true`，`blockers=[]`；复生产物与 lead 原件逐字节一致后已还原 | `raw/probe-rerun.log`、`raw/probe-result-r8.lead.json` |
| 5 | 独立运行期 G4 核查（spawn 运行引擎，逐个 lookup） | 12/12 业务体由 `v2gen_` 生成模块加载；`legacy_runtime=[]`；14 个 `.generated.py` 无 `operators.factory` import | `raw/g4-runtime-check.json` |
| 6 | `python3 v2/cli.py check` | `ok=true`，`rules=[]`，`problems=[]`，operator_layer checked=14 | `raw/cli-check.json` |
| 7 | `python3 v2/cli.py verify` | `mismatches=[]` | `raw/cli-verify.json` |
| 8 | `python3 v2/tools/lock.py status` | **exit 1，LOCK_MISMATCH 12 项** | `raw/lock-status.log` |
| 9 | `python3 v2/tools/lock.py pending` | 三张审批单 pending，`approvers=[]`，无 signer/approved_by | `raw/lock-pending.log` |
| 10 | `git status --short -- v2/engine` / `git diff --stat HEAD -- v2/engine` | 空（引擎零改动） | 本轮复核命令 |
| 11 | `python3 -X utf8 tools/verify_artifacts.py --all` | **exit 1**：定义 `business.default` 校验未过（`position.margin.alert` 事件 kind 不在任何产出流 schema；`sys.metrics` 悬空流）；引擎基线九文件哈希全等 | `raw/verify-artifacts.log` |
| 12 | `PYTHONUTF8=1 python3 -X utf8 -m unittest discover -s v2/tests` | **Ran 0 tests**（测试为 pytest-only，committed CI 用 unittest discover 发现不到用例） | 本轮复核命令 |
| 13 | 真实 Chromium 独立走查（临时副本，独立端口 18977/18978，输出到 reviewer 目录） | H 25/25、WB 14/14、VIZ 4/4，console/page error=[]；产物 `H-WB-walkthrough.json` 与 lead 仅时间戳/审计链/端口/录屏字节差异 | `raw/walkthrough-indep.log`、`raw/H-WB-walkthrough.json`、`raw/VIZ-boundary-protocol.png`、`raw/VIZ-boundary-blocked.png`、`raw/H-WB-walkthrough.png`、`raw/H-WB-walkthrough.webm` |

补充实测：
- 活配置 `v2/config`：14 体 / 18 流；磁盘 `.generated.py` 14 个（阶段3 100 模板**未**落为运行产物）。
- 阶段3 证据内存复算：100/100 模板 `render_artifact + compile` 通过，100 个互不相同代码 sha256，与 `stage3/T3-5-11-templates.json` 逐行哈希一致；9 容器 / 6 流契约 / 3 配置线 / 4 策略 / 30 linter 规则 / 5 注入探针命中。
- 阶段4 证据内存复算：B1 种子→L1 14 体；B3 N=20 配置 digest 唯一=1；`engine_participates=false`。

---

## 三、17 条需求源逐项判定

状态口径：已验证 / 部分 / 不合格（阻断）/ 后续阶段未开始。证据均来自本轮实测，不沿用 R6/R7 自评。

| ID | 需求目标 | 本轮状态 | 独立证据与缺口 |
|---|---|---|---|
| REQ-01 | 活系统最终验收 | **部分**（阻断最终验收） | 证据：528 passed；浏览器走查 25/14/4；14 体真实数据流。缺口：阶段3 模板未活运行、阶段4 自举/回滚未演练、锁治理未闭环。 |
| REQ-02 | 唯一实体架构 | **部分** | 证据：12/12 业务体运行期生成加载；14 产物可编译、哈希自校验；engine diff 空。缺口：`meta.self`/`term.display` 两常驻体 `.generated.py` 仍包裹 `operators.factory`；100 模板未部署。 |
| REQ-03 | 手写核心常数 / 不写产物代码 | **已验证** | 证据：loc 六项全部 ≤ 上限；产物带 GENERATED 头＋sha256；loader 篡改拒绝；未发现手改产物或绕校验。缺口（技术债，非阻断）：`operators.py` 1277 行 / 15 schemas 兼容回落留存。 |
| REQ-04 | 三结界与结界锁定 | **部分**（阻断） | 证据：阵法/色身/环境违规测试通过；cli check problems=[]；协议 R1–R16/32 形态真实绘制。缺口：锁 exit1 / 12 MISMATCH；审批 pending approvers=[]；未重封。 |
| REQ-05 | 8 字段 / R1–R16 / 生成流 | **已验证** | 30 合法形态往返、F00/F16 非法被拒报规则号；重生成哈希一致；verify mismatches=[]。 |
| REQ-06 | 事件/快照/延迟/定时确定性 | **部分** | 证据：S9 13 用例、延迟反馈 34 用例、快照/回放/定时测试通过；LifecycleStore 支持恢复/版本切换。缺口：S9 背压断言偏弱；回放字节一致与定时两次一致的强断言覆盖不足。 |
| REQ-07 | 可视化即开发 | **部分** | 证据：工作台闭环路由齐备并经浏览器走查；terminal 源码无 yaml/load_config/meta 引用，只画下发图元；三层结界与被拦红卡真实派生。缺口：`<25ms` 时延未独立测量；进度口径部分依赖前端。 |
| REQ-08 | 完成六件事判据 | **已验证** | 14 体六件事归档；删除检验通过；rsi14 六件事 15/15。 |
| REQ-09 | 测试统一体 / 先测后开发 | **部分** | 证据：L1–L5 五层报告齐备、unclassified=[]；test-first 38 条留档。缺口：先测 mtime 顺序未由 CI 机器强制；committed CI unittest discover 发现 0 用例。 |
| REQ-10 | 配置事务 / AI 防错 | **部分** | 证据：ConfigChange 下一事务生效；evolution 状态机/变更/回滚/schema 闸门/哈希链实现；AI 建议走校验管线，无第二通道/第 9 字段。缺口：审计历史持久化与并发深度未验证。 |
| REQ-11 | 四入口同配置同哈希 | **部分** | 证据：CLI/API/AI/UI digest 一致（unique=1），UI 经真实 Chromium。缺口：哈希一致基于同一 payload 串行计算，未做跨入口独立重生成比对；未在阶段4 门禁下验收。 |
| REQ-12 | 自举 B1–B4 / 收口回滚 | **部分**（阻断） | 证据：B1–B4 进程内计算；engine_participates=false；B6 仅临时目录状态迁移。缺口：B3 为同配置复读稳定性，非独立再生行为等价；无种子→生成→再生→回种子端到端；回滚未对真实产物树恢复验证。 |
| REQ-13 | 五阶段硬门禁 / 四件汇报 | **不合格（阻断）** | 证据：tasks.md T3/T4 全勾选，但阶段3 为编译/计划层、阶段4 为进程内计算；锁 exit1；verify exit1。缺口：活运行业务 0/100；四件汇报未逐阶段在门禁下齐备归档。 |
| REQ-14 | 铁律 7 条 / 禁造假 | **已验证** | 本轮探针/测试/浏览器/哈希均为真实运行产物；未发现测试桩、硬编码数据、只读面板冒充、假动画、伪造数据；`v2/ui/` 为纯派生几何可视化。 |
| REQ-15 | 量化交易域业务铺开 | **部分**（阻断） | 证据：100 模板编译通过、100 独立哈希；9 容器/6 流/3 线/4 策略/30 规则/5 探针命中。缺口：模板未部署活运行、无端到端业务数据流；CI R1–R7 未托管跑绿；定义库 verify 报红；手写收编缺运行期对照。 |
| REQ-16 | H1–H25 / 工作台 v2.0 14 条 | **部分** | 证据：独立浏览器 25/25、14/14、VIZ 4/4；后端路由覆盖全生命周期。缺口：协作/AI/命令面板/撤销重做的后端持久化/并发深度未单独验证；未与设计文档逐条语义比对。 |
| REQ-17 | 纯配置可延伸门禁 | **部分**（阻断） | 证据：探针绿灯；12/12 业务体运行期生成加载；G1/G2/G3/G5/G6 有真实实现与浏览器证据；rsi14 端到端、engine/meta/core diff=0。缺口：探针 G4 仅源码口径（本轮已补强运行期核查但未固化进探针）；常驻 2 体仍 factory 包裹；定义库 verify 报红；模板未活部署；治理锁未封。 |

**需求计数**：已验证 4（REQ-03/05/08/14）；部分 12；不合格（阻断）1（REQ-13）；后续阶段未开始 0。

---

## 四、阶段 0–4 门禁与四件汇报

| 阶段 | 门禁状态 | 四件汇报 | 证据与缺口 |
|---|---|---|---|
| STAGE-0 | **部分** | 六件事：缺独立归档；画布截图：无；测试输出：528 passed；下阶段计划：锁重封＋审批闭环 | 校验结界成立；锁 exit1/12 MISMATCH、审批 pending，阶段0 上锁未闭环。 |
| STAGE-1 | **部分** | 六件事：14 体归档；截图：VIZ；测试：528 passed；计划：进阶段2 | 等价 3 体与删除检验有测试；独立实现 vs 手写的对照证据不足。 |
| STAGE-2 | **部分（不满足恢复条件）** | 六件事：14/14 绿卡；截图：`VIZ-boundary-*.png`；测试：528 passed＋探针绿灯；计划：阶段3 前置收口 | 纯配置 G1/G2/G3/G5/G6 已闭环、G4 运行期 12/12 生成加载；但治理锁未封、定义库 verify 报红、常驻体 factory 包裹，不能正式恢复。 |
| STAGE-3 | **未完成（仅编译/计划层证据）** | 六件事：模板编译级，无活运行六件事；截图：无模板业务画布；测试：100 模板编译＋growth 5 用例；计划：模板活部署并回归 | 100 模板未部署为运行体；CI 未跑绿；手写收编缺运行期对照；linter 30 规则在模板层命中。 |
| STAGE-4 | **未完成（进程内计算）** | 六件事：进程内自举；截图：无自举环；测试：growth 5 用例；计划：独立自举环＋真实回滚 | B3 等价口径弱；回滚未演练真实产物树；管线门禁未在 CI 阻断；引擎不参与自举已标注。 |

---

## 五、NC-01–13 复核

| NC | 标题 | 严重度 | R6 状态 | 本轮状态 | 证据 / 缺口 / 复核意见 |
|---|---|---|---|---|---|
| NC-01 | H1–H25 人工界面完整规格 | P1 | open | **partial** | 浏览器 25/25 通过、后端路由齐备；协作/AI/面板/撤销重做后端深度与设计文档语义映射待补。不得把前端动作勾选当完成。 |
| NC-02 | 自由设计工作台 v2.0 14 条 | P1 | open | **partial** | WB 14/14 走查通过；配置期编译器与运行态只读镜像的边界测试不足。 |
| NC-03 | L9 信任根 ≤200 行＋测试 | P2 | open | **closed** | `lock_trust_root.py` 100 行；4 用例覆盖篡改/缺失/审批人/只读。保持信任根边界。 |
| NC-04 | K5/M8 协议测试与软告警 | P2 | open | **closed** | K5 3 用例、资源协议 3 用例通过。 |
| NC-05 | A1–A6 演化审计/AI 面板/审计链 | P1 | open | **partial** | 状态机/变更/回滚/schema 闸门/哈希链实现，5 用例；审计历史持久化与并发审计链待补。 |
| NC-06 | 阶段4 B1–B6 自举/回滚 | P1 | open | **partial** | B1–B4 进程内计算；B3 非独立再生等价；无真实产物树回滚演练；自举环未端到端。 |
| NC-07 | L1–L5 报告与先测后开发留档 | P2 | open | **partial** | 五层报告齐备、test-first 38 条；mtime 顺序未 CI 强制；CI 测试协议口径待统一。 |
| NC-08 | G6 人类审批未闭环 | P0 | open | **open** | 程序事实：三单 pending、approvers=[]、无 signer；seal 未执行；AI 不代签。审批闭环前不得宣布阶段通过或封存。 |
| NC-09 | 旧包替代与历史包只读 | P2 | closed | **closed** | r4–r7 包抽检哈希未变；历史裁决复算一致。 |
| NC-10 | 约束总表文档差额 | P2 | open | **closed** | 声明 99 = 分组和 99 = 解析行 99，唯一 ID 无冲突（2 用例通过）。遗留 P2：4-审核规范.md 仅同步至 §13.5，缺 §13.6/13.7/13.8。 |
| NC-11 | r4 因果倒置 | P2 | closed | **closed** | 需求源/派生约束分层保留，规范顺序未再倒置。 |
| NC-12 | 纯配置链断裂 | P0 | blocking | **partial** | G1/G2/G3/G5/G6 已由真实实现消除并复核；G4 12/12 运行期生成加载（独立 g4-runtime-check），R7 旧 1/12 缺口已补齐。仍开放：常驻 2 体 factory 包裹；探针 G4 仅源码口径未固化运行期校验；定义库 verify 报红；模板未活部署；治理锁未封。**NC-12 不得关闭。** |
| NC-13 | R5 审核失职（流程） | P2 | open | **closed** | 本轮独立复核不沿用 lead 自述，探针/测试/浏览器/哈希均复跑。 |

**NC 计数**：closed 5（03/04/09/10/11/13）；partial 6（01/02/05/06/07/12）；open 1（08）。

---

## 六、关键专项核查

### 6.1 R8 生成化覆盖 12/12 与探针口径
- 独立运行期核查：12 个业务体（`dashboard_view`、`delay_feedback`、`delta.gen`、`exec.order`、`factor.perf`、`factor_calc`、`materializer`、`materializer.record`、`signal_pool`、`sink.factor`、`src.signal`、`tick_source`）解析到 `v2gen_*` 生成模块，无 legacy 运行期回落。
- 探针 `probe_pure_config_r8.py` 的 G4 分类以“源码是否 import `operators.factory`”为据，**不校验运行期实际加载的模块**；`all_business_depend_on_handwritten==false` 的判据弱于 §13.2 判据 4 的完整口径。本轮已用 `g4-runtime-check.json` 补强，但该运行期校验尚未固化进探针与 CI。
- 两个常驻体 `meta.self`、`term.display` 的 `.generated.py` 仍为 `factory(...)` 包裹；其边界（常驻内核 vs 生成业务）需在规范与测试中显式收口。

### 6.2 R9/R10 阶段3/4 证据真实性
- 阶段3：100 模板为内存 `render_artifact + compile` 验证，**未部署到活引擎**；活配置仍为 14 体。模板端到端真实数据流、删除手写后业务仍跑的对照证据缺失。
- `verify_artifacts --all` 在定义库 `business.default` 上报红：`position.margin.alert` 事件 kind 不在任何产出流 schema，`sys.metrics` 悬空流（见 `raw/verify-artifacts.log`）。该定义状态自标 Validated，但 CI 产物哈希门禁口径下判不一致。
- 阶段4：B3 的 20 个 digest 是重复读取同一配置的稳定性结果，**不是**从生成产物独立再生的行为等价；B6 回滚仅在临时目录做生命周期状态迁移，未对真实产物树做恢复演练。

### 6.3 R10 H/WB 真实交互
- 独立 Chromium 临时副本走查：H 25/25、WB 14/14、VIZ 4/4，console/page error=[]；与 lead `H-WB-walkthrough.json` 差异仅时间戳、审计链哈希、端口、录屏字节（运行态正常差异）。
- 后端路由覆盖 validate/body/delete/test/apply/publish/rollback/definitions/edge/refactor/collab/artifact/dsl/expr/autofix/ai_propose；源码无 `NotImplemented/TODO/FIXME` 桩标记。
- 保留意见：协作、AI 辅助、命令面板、撤销/重做为单次会话动作，后端持久化/并发深度未单独验证；需与 H1–H25、WB v2.0 原文逐条语义比对。

### 6.4 R11 结界空间可视化强制同步
- 真实截图核验（`raw/VIZ-boundary-protocol.png`、`raw/VIZ-boundary-blocked.png`）：协议汽泡（红/蓝外框，内含 R1–R16 状态 chip、32 形态摘要、泡内/泡外计数）、色身层（可见/被拦）、生活环境绿卡层，汽泡外红色被拦配置卡片；协议全屏层可展开。
- 校验失败 / 保存 / 删除 / Definition API / edge / refactor / DSL 导入经浏览器走查同步到画布与协议可视化；不是只写测试名或静态图。
- 终端契约：`terminal/server.py` 源码无 `import yaml`、`load_config`、`from ..meta`、`from v2.meta` 引用（test_terminal_contract 4 用例）；ExportSink 只登记帧、不加工。

### 6.5 未发现的问题（本轮排查为阴性）
- 未发现测试桩 / 硬编码业务数据 / 只读面板冒充工作台 / 未接线函数 / 新增手写业务算子冒充纯配置。
- `v2/ui/` 为纯派生几何可视化，不含业务算子规则。

---

## 七、未满足清单与重做建议（P0 / P1 / P2，含验收标准）

### P0（阻断，必须先闭环）
1. **治理锁与审批闭环**（REQ-04 / NC-08）
   - 问题：`lock.py status` exit1 / 12 MISMATCH；三单 pending、approvers=[]；seal 未执行。
   - 重做：人类书面批准后，按变更 diff＋理由＋影响面重封锁；AI 不代签、不伪造审批人。
   - 验收标准：`lock.py status` exit 0、MISMATCH 清单为空；审批单带合法 approver/signer 与目标内容哈希；seal.lock.json 哈希更新并留档。
2. **修复定义库 verify 报红**（REQ-15 / NC-12）
   - 问题：`definitions/business.default` 中 `position.margin.alert` 流契约缺失、`sys.metrics` 悬空；`verify_artifacts --all` exit 1。
   - 重做：补齐/对齐流契约 schema，消除悬空流；重跑校验至定义库 0 不一致。
   - 验收标准：`verify_artifacts.py --all` exit 0；定义 0 受检不一致；发布版本哈希比对通过。
3. **阶段3 模板活部署与 CI 跑绿**（REQ-15 / REQ-13）
   - 问题：100 模板仅编译/计划层，活运行业务 0/100；committed CI unittest discover 发现 0 用例；CI R1–R7 未托管跑绿。
   - 重做：将模板经元统一体生成→装入运行引擎→端到端跑真实数据流；统一 CI 测试协议（或修正 discover 入口）；使 R1–R7 在托管 CI 真实通过并留产物哈希证据。
   - 验收标准：活配置/运行体覆盖业务模板抽样或全量；CI 步真实执行全部用例并绿；模板六件事（产物/哈希/测试/端到端/快照/删除）逐项归档。
4. **独立自举环与真实回滚演练**（REQ-12 / NC-06）
   - 问题：B3 为同配置复读稳定性；回滚未对真实产物树演练；自举环未端到端。
   - 重做：构建种子→生成 L1→L1 再生→行为等价（N≥20 独立再生哈希一致）→schema 自描述；提供自举失败回种子脚本并在临时产物树实际恢复。
   - 验收标准：B1–B4 有独立再生等价证据；回滚后产物树与种子逐文件/哈希一致；引擎不参与自举有测试佐证。

### P1（重要，收口前补齐）
5. **审计链持久化与并发**（REQ-10 / NC-05）：补多角色审计历史持久化、并发写入与哈希链防篡改测试。验收：审计记录可回溯、断链可检出、并发无损坏。
6. **H/WB 后端深度与语义映射**（REQ-16 / NC-01/02）：对协作、AI 辅助、命令面板、撤销/重做、配置期编译器与运行态只读镜像补后端测试；逐条对照 H1–H25、WB v2.0 原文出映射表。验收：每条 H/WB 有后端测试或明确豁免依据。
7. **先测后开发门禁强制**（REQ-09 / NC-07）：把测试 mtime ≤ 实现 mtime 与 sha256 留档纳入 CI/提交门禁；统一测试协议口径。验收：违反先测顺序的提交被门禁拒绝并报定位。

### P2（技术债与规范回写）
8. **规范双侧同步**（NC-10 遗留）：4-审核规范.md 回写 §13.6/13.7/13.8（R8/R9-R10/R11 实测），保持与 spec.md 一致。
9. **确定性强断言补强**（REQ-06）：S9 背压、回放字节一致、定时序列两次一致补强断言。
10. **常驻体生成边界收口**（REQ-02/NC-12）：在规范与测试中界定常驻内核（meta.self/term.display）与生成业务体边界，逐步消除 factory 包裹依赖。
11. **T2-8 独立性记录**：保留“编码器已读过实现、14/14 仅证明一致性与比对器分辨力、不证明独立实现或字节正确”的保留意见，不据此宣称独立实现等价。

---

## 八、边界与治理事实

- 历史裁决原件 VERDICT-42–52 本轮只读，复算一致；r4–r7 证据包未修改。
- `seal.lock.json` sha256 `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890`；`PENDING-APPROVALS.json` sha256 `3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5`；三张审批单 pending、`approvers=[]`、无 signer/approved_by。
- 本轮**未执行 seal、未伪造审批、未代签**；未生成合格封存备份。
- `v2/engine` git status/diff 为空；引擎基线九文件哈希与 `tools/engine_baseline.json` 全等。
- LIMIT-01：任务书全文不在工作树；本轮判定以工作树 `v2/spec.md`、`v2/docs/4-审核规范.md`、`v2/docs/2-约束总表.md` 与历史裁决口径为准，未以此免除审核。

## 九、保留意见

1. 阶段3 模板编译通过率与哈希独立性已复核，但“模板是否具备真实业务正确性”未在活运行中验证；编译通过不等价于业务达标。
2. 阶段4 四入口同哈希、B1–B4 结果来自进程内计算脚本，未经过独立第二实现交叉验证。
3. H/WB 走查为 reviewer 独立临时副本单次会话；协作/持久化类能力需后续在真实并发与持久化场景复测。
4. 定义库 `business.default` 与 `v2/config` 为两套配置域；本轮 verify 报红以 CI 产物哈希门禁口径为准，建议 lead 明确两套域的边界与验收归属。

---

## 十、台账与证据文件

| 文件 | 说明 |
|---|---|
| `reviewer-20261220-r11/requirements-ledger.json` | 17 条需求源逐条判定 + 状态计数 |
| `reviewer-20261220-r11/stage-ledger.json` | 阶段 0–4 门禁与四件汇报 |
| `reviewer-20261220-r11/nc-ledger.json` | NC-01–13 逐条状态/证据/缺口/复核意见 |
| `reviewer-20261220-r11/verdict.json` | 裁决结论、阻断项、开放项、实测数字、边界哈希 |
| `reviewer-20261220-r11/progress.json` | R7→R11 迭代进度与本轮复核记录 |
| `reviewer-20261220-r11/raw/` | 探针/pytest/loc/layers/cli/锁/verify 原始日志、独立走查 JSON 与截图/录屏、G4 运行期核查 |
| `reviewer-20261220-r11/build_ledgers.py` | 台账生成脚本（可复算） |

### 台账与审核包 sha256（2026-12-20 复核）

| 文件 | sha256 |
|---|---|
| `requirements-ledger.json` | `df028fc7a65f9a195d35a6027922f311998e1451564755ca1a6e352d7c84d18c` |
| `stage-ledger.json` | `bf0f8bfc6c0c2d5c81a5b7055a9ba2bc5d932e4f7d356eda40bc379b1ff076e9` |
| `nc-ledger.json` | `d5ffa41171f9dd3cefc39f722fc031cf2b40e1c6206e8c82c35ce2ab3e36ccb7` |
| `verdict.json` | `38cfffa37115baf9cf63f305c7eb66c8caf35da8cbb50e6469bad1d6cfa64b07` |
| `progress.json` | `52215b0abdcab8a1d8e1619413a314b9258bd9a140ec51b4cab6634f8ebedc4c` |
| `audit-pack.html` | `a023281d3b08286d806b607c6f6f3cef2f6c1bfb3dcf4cadf4716868fa84d05a` |
