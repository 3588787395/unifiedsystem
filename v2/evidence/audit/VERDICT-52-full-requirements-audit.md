# VERDICT-52 · 全需求源/阶段/NC 完整复核（固定 reviewer 独立裁决原件）

- 复核人身份：固定审核工程师（AI，**非人类审批人**；不代签、不填审批人）。
- 复核日期：2026-12-20（Asia/Shanghai）。
- 工作树：`/home/user/Doubao/chats/38461119290187010/unifiedsystem`；HEAD 基线 `84d8786d6f71187d2a5e7789d5ea62717f2774e0`。
- 复核范围：R6 17 条需求源、阶段 0–4 门禁与四件汇报、13 条 NC、R7 整改包与纯配置 demo 证据；以当前工作树重新实测为准，不沿用 R6/R7 自评结论。
- 约束执行：只读生产/配置/锁/审批/历史裁决；未改 VERDICT-42–51、r4/r5/r6/r7 包；未执行 seal、未伪造审批；独立证据与台账写入 `v2/evidence/audit/reviewer-20261220-full/`。

> 程序事实边界：人类终审是后续程序环节，**不是** AI 审核放过未完成项的理由。本裁决给出审核侧明确结论，不以「可提请人类终审」代替判定。

---

## 一、最终裁决（明确回答）

| 问题 | 结论 |
|---|---|
| 阶段 2 能否恢复？ | **不能（阶段 2 仍不合格 / 未满足恢复条件）** |
| 阶段 3 能否启动？ | **不能（禁止启动）** |
| 最终验收是否达成？ | **未达成（不合格）** |

**裁决词**：R6 NC-12 五项阻断中，**G1（CLI 可写）、G2（界面闭环）、G3（可执行产物）、G5（新算子端到端）、G6（重生成一致/下一事务生效）** 已由真实实现消除，并经 reviewer 独立复跑与源码核查确认；**G4（运行期加载生成产物）未完整满足**——12 个业务体仅 `factor_calc`（1/12）由生成代码独立运行，其余 11 个仍回落手写 `operators.factory`。按 §13.2「六项必须同时满足、缺一即阻断」，纯配置门禁 **未通过**，**NC-12 不得关闭**。阶段 3 业务 **0/15**、阶段 4 **未开始**；多项派生约束、测试分层报告、生命周期/审计链缺口未闭合。

---

## 二、reviewer 独立复跑记录（原始日志在 `reviewer-20261220-full/raw/`）

| 项 | 命令 / 来源 | reviewer 实测 | 结论 |
|---|---|---|---|
| 纯配置探针 | `python3 v2/evidence/audit-review-r7-20261219/probe_pure_config_r7.py` | **exit=0**；`pure_config_ready=true`，`blockers=[]`；复生产物与 lead 原件逐字节一致，已还原（`raw/probe-rerun.log`、`raw/probe-result-r7.lead.json`） | 探针跑通，但 blocker 口径见 §四.G4 保留意见 |
| 全量测试 | `python3 -m pytest v2/tests -q` | **493 passed in 101.15s**（`raw/pytest-full.log`） | 与 R7 记录 493 一致，无回退 |
| 行数门禁 | `python3 v2/tools/loc.py` | engine 332 / **meta 607≤660** / seed 157 / formation 286 / body_form 104 / stub 27（`raw/loc.log`） | 手写核心常数达标 |
| CLI check | `python3 v2/cli.py check` | `ok=true, rules=[], problems=[], operator_layer.ok=true, checked=14`（`raw/cli-check.json`） | 阵法/色身/算子线通过 |
| CLI verify | `python3 v2/cli.py verify` | `{"ok": true, "mismatches": []}`（`raw/cli-verify.json`） | 产物无 mismatch |
| 锁状态 | `python3 v2/tools/lock.py status` | **exit=1 / LOCK_MISMATCH，11 项差异**（`raw/lock-status.log`） | 阶段0 锁未闭环（NC-08） |
| 引擎结界 | `git status --short -- v2/engine`、`git diff --stat HEAD -- v2/engine` | **均空**；6 个引擎源文件哈希与 R7 `engine-diff-r7.log` 逐项一致 | engine 零改动 |
| 探针源码核查 | `probe_pure_config_r7.py` 通读 | 真实链路：CLI 子进程、`spawn()` 真实引擎、`ResourceLoader`、`Workbench` 临时副本、`hot_sync`、`pipeline.generate` 两次重生成比对；写入隔离在 `tempfile`；**未见测试桩/硬编码结果/只读面板/未接线函数** | 探针实现真实，判定口径偏弱 |
| R7 HTML 看板 | playwright 独立渲染 | 外链 0、`<link>` 0、http 图 0；`pageerrors=[]`、`console_errors=[]`；看板 `ready/15·15/493` 与 probe/remediation JSON 自洽（`check_html_r7.py`、`html-r7-report.json`、`raw/r7-board-review.png`） | HTML 自包含、无报错 |
| demo 证据 | `evidence.json` / `e2e-result.json` / 4 截图 | evidence `progress.green=15/total=15`、`gate_passed=true`、`verify_mismatches=[]`；e2e `ok=true`、console/page=[]、final `probe_present=true`、`generated_py_count=15`；6 份关键文件 sha256 经 `sha256sum -c sha256-r7.txt` 全部 **OK** | demo 非伪造 |

---

## 三、17 条需求源逐条重判（台账：`requirements-ledger.json`）

汇总计数：**已验证 3 ｜ 部分 8 ｜ 不合格（阻断）3 ｜ 后续阶段 3**（合计 17）。

| ID | 需求（摘） | reviewer 重判 | 阻断 | 关键依据 / 缺口 |
|---|---|---|---|---|
| REQ-01 | 活系统最终验收 | 部分（最终验收未达成） | 是 | 可跑演示+真实数据+快照恢复+493 绿；但阶段3/4 未开始、纯配置门禁部分未过 |
| REQ-02 | 唯一实体架构 / 元生成产物代码 | 部分（阻断） | 是 | 14 `.py` 可编译、内部哈希 14/14；但运行期生成化仅 1/12，11 体回落手写 registry |
| REQ-03 | 手写核心常数 / 不写产物代码 | 部分 | 否 | loc 六项达标；新算子仍依赖手写回落；L9 信任根未落地（NC-03） |
| REQ-04 | 三结界与锁定 | 部分 | 否 | 违规 37/17/18 全拦；lock exit1/MISMATCH 11，未 seal |
| REQ-05 | 8 字段 / R1–R16 / 生成流 | **已验证** | 否 | fullspace 75 passed；30 合法往返 / 2 非法被拒 |
| REQ-06 | 事件/状态/快照/定时确定性 | 部分 | 否 | 快照/回放/定时/背压账目有测试；**S9 链式反压上游 0/0 未命中**，S11/S12/S15 仅弱断言 |
| REQ-07 | 可视化即开发 | 部分 | 否 | R7 最小闭环骨架可用；完整 H1–H25 设计器未实现（见 REQ-16） |
| REQ-08 | 六件事判据 | **已验证** | 否 | 14/14 绿卡；delete 13 passed；demo probe C1–C6 全 true |
| REQ-09 | 测试统一体 / 先测后开发 | 部分 | 否 | pytest 493；L1–L5 分层报告工具/目录缺失，先测后开发留档未落地（NC-07） |
| REQ-10 | 配置事务 / AI 防错 | 部分 | 否 | 下一事务事务应用+回滚；A1–A6 生命周期/审计链未实现（NC-05） |
| REQ-11 | 四入口同配置同哈希 | 后续阶段（未开始） | 否 | T4-7 unchecked；无四入口同哈希证据 |
| REQ-12 | 自举 B1–B4 / 回滚 | 后续阶段（未开始） | 否 | T4-1..4/9 unchecked；无自举环与回滚演练 |
| REQ-13 | 五阶段硬门禁 / 四件汇报 | **不合格（阻断）** | 是 | 阶段3/4 全 unchecked；阶段2 门禁未过；四件汇报未齐备 |
| REQ-14 | 铁律 7 条 / 禁造假 | **已验证** | 否 | 复核所引均为真实引擎事件与 pytest 产物；未见伪造数据/假动画/静态截图交差 |
| REQ-15 | 阶段3 量化业务语义 | 后续阶段（0/15 未完成） | 否 | 仅 14 通用体；无 100 算子/容器 A-I/池/流契约/linter≥30/CI R1–R7 |
| REQ-16 | H1–H25 / 自由工作台 v2.0 完整目标 | **不合格（阻断）** | 是 | 仅固定列表+单模板骨架；无 25/25 走查、无 WB 14/14 录屏；自由拓扑/审查/发布/审计/协作未实现 |
| REQ-17 | 纯配置可延伸门禁 | **不合格（阻断）** | 是 | G1/G2/G3/G5/G6 已关闭；**G4 未完整满足**；探针口径弱于 §13.2；NC-12 不能关闭 |

### 需求侧关键事实复核

- **生产配置**：14 个统一体（`meta.self`、`term.display` + 12 业务），18 条流；`v2/config` 经 grep 复核无 `rsi14` 残留，生产主配置未被 demo 改动。
- **生成产物**：生产 `v2/artifacts` 14 个 `.generated.py` 全部 `compile` 通过；内部 `# hash: sha256:` 代码体哈希复算 **14/14 一致**；14 个 `.generated.txt` 仍为注释头 + JSON 描述符 + 哈希行（14/14 JSON 可解析），承担 ST2 字节兼容。
- **手写注册表**：`operators.py` 仍 **1277 行**；`RESOURCE_SCHEMAS` 仍 **15 项**，未新增手写业务条目。
- **demo 隔离**：`pure-config-rsi14-20261219/config/` = 生产 14 体 + `probe.rsi14`；流 = 生产 + `factor.rsi14`；demo 产物目录 15 个 `.py`。

---

## 四、六项判据逐项严格判定（对照 §13.2 原文）

### G1 配置可写 — **通过**
CLI `config-list/put/delete/test/apply` 真实路由 `v2/workbench.cli_main`；`put_body` 临时副本校验→备份目标→写 YAML→meta 生成→异常回滚；常驻体不可覆盖/删除。reviewer 在 `/tmp` 隔离副本实测 `config-put` 成功并生成 15 个 `.py`，生产配置零改动。判据 1 满足。

### G2 界面可完成纯配置闭环 — **通过**
`server.py` 真实提供 `GET /api/workbench/state` 与 `POST /api/workbench/{validate,body,delete,test,apply}`（失败 422，未知端点 404）；`workbench.js` 按钮全部绑定到对应 `fetch`；`run_e2e.py` 为真实 Chromium 活服务 E2E，console/page error 0。判据 2 满足。

### G3 元统一体生成可执行代码 — **通过（附理由）**
14 个生产 `.generated.py` 含 GENERATED 头、`FN_REF`、`def build(params)` 与内层 `fn(body,event,engine)`，可编译、自校验哈希一致；`.txt` 保留为 ST2 14/14 兼容描述符。**判据 3 满足理由**：§13.2 判据 3 要求「产物必须是可执行统一体代码」；`.py` 承担运行期实现，`.txt` 仅为旧字节比对兼容物，职责分离，未用描述符冒充代码。

### G4 运行期加载生成产物 — **部分（未完整满足，保留意见）**
- **已成立**：`loader.py` 生成产物优先加载、校验代码体哈希（不符抛 `KeyError`）、`importlib` 加载并缓存、`invalidate_generated()` 供热装配；`factor_calc` 由生成的独立 `rolling_indicator` 代码运行，不再 import `operators.factory`。
- **未成立（缺口）**：12 个业务体中 **11 个**（`dashboard_view / delay_feedback / delta.gen / exec.order / factor.perf / materializer / materializer.record / signal_pool / sink.factor / src.signal / tick_source`）运行期仍回落手写 `operators.factory`；生成化覆盖率 **1/12**。
- **判据对照**：§13.2 判据 4 原文「运行期业务实现来自生成产物/受控资源协议，不依赖手写 `operators.factory` 注册表新增条目；12 个现有业务体不得全部依赖手写注册表」。
  - 「不依赖注册表**新增**条目」：成立（15 schemas 未扩、1277 行未增）。
  - 「不得全部依赖手写注册表」：成立（factor_calc 已脱离）。
  - 「**运行期业务实现来自生成产物**」：**未完整满足**——绝大多数业务实现仍来自手写注册表，仅一例证明生成路径。
- **探针弱化问题（如实指出）**：R7 探针 blocker 仅判定 `all_business_depend_on_handwritten == False`，既不校验生成化覆盖率，也不校验运行期是否实际加载生成产物；该判定**弱于 §13.2 判据 4**，不能作为 G4 通过的依据。
- **判定**：G4 = **部分**；按 §13.2「缺一即阻断」，纯配置门禁 **未通过**。

### G5 纯配置新增算子端到端 — **通过**
`probe.rsi14`：validate 通过→合成测试 17 输出→生成可执行 `.py`→`hot_sync` 装入真实引擎→20 根 BarEvent 计算 RSI14 产出 `factor.rsi14`→画布帧出现 `card.probe.rsi14.*`；demo 六件事 15/15、C1–C6 全 true；`factor.rsi14` 流 pushed/sent 47，孤儿 []；engine/meta/core 源码前后哈希不变，`v2/engine` git diff 空。判据 5 满足。

### G6 重生成一致 / 下一事务生效 — **通过**
连续两次 generate 字节一致；`hot_sync` 在下一事务切换图版本（`graph_version`+1），清理已删体订阅/计数/定时堆；CLI 主循环 `pending_apply`→`hot_sync`→`ConfigChange`。判据 6 满足。

### 判据小结

| 判据 | G1 | G2 | G3 | G4 | G5 | G6 | 门禁 |
|---|---|---|---|---|---|---|---|
| 结论 | 通过 | 通过 | 通过 | **部分（未完整满足）** | 通过 | 通过 | **未通过（G4 阻断）** |

---

## 五、阶段 0–4 门禁与四件汇报（台账：`stage-ledger.json`）

| 阶段 | 状态 | 门禁要点 | 四件汇报齐备性 |
|---|---|---|---|
| STAGE-0 纲与结界 | 不合格（前置未闭环） | 三结界可拦成立；**锁 exit1/MISMATCH 11 未闭环**；约束总表 128 vs 108 差额未清（NC-10） | 六件事：部分；画布截图：无阶段0 专属；测试输出：37/17/18/12 套件；下阶段计划：待人类终审重封 |
| STAGE-1 纵向打通 | 仅手写演示，不可延伸 | C1–C6 时点通过；当前锁未过；3 体经手写 registry，仅 factor_calc 本轮迁生成 | C1–C6 18 passed；画布证据散见 stage2；随阶段2 复验 |
| STAGE-2 协议全空间+语义完备 | **暂扣 / 不合格** | 全空间 75、删除 13 通过；**S9 链式反压上游 0/0**；**纯配置门禁 G4 部分未过**；engine/meta diff=0 | 六件事 14/14+demo C1–C6；截图 01–04；测试 493 绿；下阶段：G4 补齐+探针对齐后再提请恢复 |
| STAGE-3 业务铺开 | **禁止启动** | T3-1..15 全部 unchecked；11 业务体仍回落手写 registry；无 100 算子/容器/池/流契约/linter30/CI R1–R7 | 无阶段3 六件事/画布/套件；前置门禁通过后才 T3-1 |
| STAGE-4 自举收口 | **未开始（不可达）** | T4-1..9 全部 unchecked；B1–B4 自举、四入口同源、回滚 B6 均未实施 | 无；阶段3 收口后再启动 |

---

## 六、13 条 NC 状态汇总（台账：`nc-ledger.json`）

计数：**closed 3 ｜ partial 3 ｜ open 7**。

| NC | 标题 | 当前状态 | 复核结论 |
|---|---|---|---|
| NC-01 | H1–H25 人工界面完整度 | **partial（开放）** | 仅固定列表+单模板骨架；25 条 Playwright 走查与截图未做 |
| NC-02 | 自由设计工作台 v2.0 验收 1–14 | **partial（开放）** | 无自由拓扑拖拽连线/编辑模型；WB 14 条录屏未做 |
| NC-03 | L9 ≤200 行信任根缺失 | **open** | `lock.py` 仍 557 行；`test_lock_trust_root.py` 不存在；信任根模块与测试未落地 |
| NC-04 | K5 软约束 / M8 ResourceProtocol | **open** | loader 仍 key→fn；`test_k5_soft_warning.py`/`test_resource_protocol.py` 不存在；八字段+selfTest/describe 未验证 |
| NC-05 | A1–A6 演化/版本/审计 | **open** | 生命周期状态机/变更记录/回滚演练/migration 拒绝恢复/全链路审计未实现 |
| NC-06 | B1–B6 自举与阶段4 | **open** | 阶段4 未开始；自举环与回滚演练未实施 |
| NC-07 | T2/T3 测试五层能力 / 先测后开发 | **open** | `v2/evidence/test-layers/` 与 `test_layers_report.py` 均不存在；分层报告与先测后开发时间戳留档未落地 |
| NC-08 | G6 锁治理待人类终审 | **open（边界）** | exit1/MISMATCH 11；审批 pending、approvers/signer 空；未 seal；AI 不代签 |
| NC-09 | 旧审核包结构缺失 | **closed** | R4 起审核包已含需求/进度/NC/封存；旧包仅历史留存 |
| NC-10 | 约束总表 128 vs 实表 108 差额 | **open** | 差额未判定漏排还是算术错误；无「解析行数=声明值」计数测试 |
| NC-11 | r4 因果倒置 | **closed** | R5 重构需求源/阶段门禁/派生台账；spec §12 固化层级与顺序 |
| NC-12 | 纯配置链断裂 | **partial（P0 阻断）** | G1/G2/G3/G5/G6 已关闭；**G4 未完整满足**；探针口径弱于规范；**门禁未通过，NC-12 不得关闭** |
| NC-13 | R5 审核错判阶段2 通过 | **closed（流程发现）** | 教训已固化入 spec §12/§13；门禁开放由 NC-12 承接 |

---

## 七、治理事实与边界核对（只读复核，未改动）

| 项 | reviewer 复算 / 实测 | 基线 | 结论 |
|---|---|---|---|
| `v2/locks/seal.lock.json` | sha256 `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890` | 同值 | **未变** |
| `v2/locks/PENDING-APPROVALS.json` | sha256 `3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5` | 同值 | **未变** |
| 审批单 A/B/C | 均 `status=pending`；**无 approvers/signer/approved_by** | 同 | 仍待人类审批，reviewer 未代签 |
| seal 执行 | 本轮未调用 `lock.py seal`、未重封 | — | 治理事实保留 |
| VERDICT-42/43/44/45/46/47/49/50/51 | 复算 sha 与基线逐一一致（42 `45805ed0…`、43 `4f8ffee2…`、44 `66a0c6f8…`、45 `f0a93623…`、46 `c763bc29…`、47 `113b6d3f…`、49 `97942e04…`、50 `19029a44…`、51 `d999e242…`） | 同 | **未改** |
| r5/r6/r7 包 | 抽检 requirements-source r5 `441932c5…`、r6 `eef6b7b9…`、r7 remediation `a627d77b…` | 同 | **未改** |
| 规范同步 | `v2/spec.md` §13.5 与 `v2/docs/4-审核规范.md` §13.5 **均已同步**（R7 复核曾记为缺失，本轮更正：两侧一致） | — | 已同步 |

### 沿用开放项（计入未满足清单，不得以「开放项」放过）

- **OPEN-01**：NC-03/04/07 验收测试与工具（信任根、K5/M8、L1–L5 报告）未落地。
- **OPEN-02**：阶段3 0/15、阶段4 未开始。
- **LIMIT-01**：任务书全文不在工作树；本轮判定以工作树 `spec.md`、`4-审核规范.md` 与历史裁决口径为准。

---

## 八、发现的虚报 / 弱化判定 / 保留意见

1. **探针判定弱于规范（非造假，但不足以关闭 NC-12）**：R7 探针 blocker 只看「是否全部依赖手写注册表」，未覆盖 G4 完整口径；`pure_config_ready=true` 不能证明运行期业务实现已主要来自生成产物。
2. **G4 生成化覆盖仅 1/12**：11 业务体仍回落手写 `operators.factory`；R7 自报「11 legacy 兼容回落」属实，但不得记「通过/最低满足」。
3. **阶段2 历史残留语义缺口**：S9 链式反压上游语义 0/0 命中；S11/S12/S15 仅弱断言；T2-8「手写与生成字节一致」证据存在独立性缺陷（编码器作者已读过实现，14/14 只证明一致与比对器分辨力，不证明独立实现或字节正确）。
4. **文档差额未清**：约束总表 128 vs 表内 108，差额性质与计数测试未落地（NC-10）。
5. **未发现**：测试桩、硬编码结果、只读面板冒充闭环、未接线函数、新增手写业务算子冒充纯配置；`v2/ui/` 为纯派生几何/可视化，不含业务算子规则。

---

## 九、需 lead 修正清单（按优先级；不得将未完成项判为通过）

**P0 — 解除阶段3 阻断的前置**
1. **补齐 G4 生成化覆盖**：将更多业务体由生成产物在运行期加载、不回落手写 `operators.factory`；明确生成化覆盖率与运行期实际加载证据。
2. **探针判据对齐 §13.2 全部六条**：补生成化覆盖率、运行期加载生成产物、哈希校验、新算子六件事、核心 diff=0、重生成一致的断言；不得以 `all_depend_on_handwritten==false` 代替。
3. **完整配置设计器骨架（REQ-16/NC-01/02）**：自由拓扑编辑、8 槽表单、state schema 向导、校验/测试/生成/审查/发布/回滚/审计入口；补 H1–H25 25/25 与 WB v2.0 14/14 走查录屏。

**P1 — 派生约束与测试过程闭环**
4. NC-03：抽离 ≤200 行只读信任根，补行数预算/篡改/缺失审批测试。
5. NC-04：落地 K5 复合度告警路径与 M8 ResourceProtocol 八字段 + selfTest/describe 测试。
6. NC-07：建 L1–L5 分层报告工具与目录，补先测后开发文件头/时间戳留档。
7. NC-05：补 A1–A6 生命周期状态机、变更记录、回滚演练、migration 拒绝恢复与审计链。
8. NC-10：判定 29（口径）差额为漏排还是算术错误，补表格行/出处或修计数，并加「解析行数=声明值」测试。

**P2 — 后续阶段（未到期，保留路线，不冒充已实现）**
9. NC-06：阶段4 按 B1→B2→B3(N≥20)→B4→B6 实施并出独立裁决。
10. 阶段3：T3-1..15 收编 100 算子/容器/池/流契约/linter≥30/策略模板/装配收编/全量回归/CI R1–R7。

**边界程序**
11. NC-08：锁治理待两名互异非作者人类书面签署→重封→重跑门禁；AI 不代签、不执行 seal。阶段2 恢复与阶段3 启动须经人类终审，本轮审核结论为「阶段2 不合格、阶段3 禁止启动、最终验收未达成」。

---

### 附：reviewer 独立证据目录

`v2/evidence/audit/reviewer-20261220-full/`

- `build_ledgers.py`：台账生成脚本。
- `requirements-ledger.json`：17 条需求源逐条 `{id, requirement, source, status, blocking, evidence[], gaps[], rationale}` 与统计。
- `stage-ledger.json`：阶段 0–4 门禁与四件汇报。
- `nc-ledger.json`：NC-01–13 逐条 `{id, title, severity, r6_status, current_status, evidence[], gaps[], plan_review}`。
- `verdict.json`：`stage2_recovery / stage3_start / final_acceptance`、裁决词、阻断项、开放项、关键 sha256 与复跑记录。
- `check_html_r7.py`、`html-r7-report.json`：R7 HTML 独立复核。
- `raw/`：探针复跑、全量 pytest、loc、cli check/verify、锁状态原始日志与 lead 探针备份、独立截图。

### 台账文件 sha256（2026-12-20 复核）

| 文件 | sha256 |
|---|---|
| `requirements-ledger.json` | `7d4860975cdc7e1a1b4f1e28781126cf1255463f8e18ab204b53608ed6673984` |
| `stage-ledger.json` | `396c706194f299c6201bf6b0419acca4537746c25f028ac541d0cfc2376fecb2` |
| `nc-ledger.json` | `87aab1bb29ec2930cc84cee62bde62e1a198381fd3ecfa5a438a350166e9a116` |
| `verdict.json` | `78bbba6c056256a52a67edf8aa3e68ab217c621349d8ed504702b68faa71cb7a` |
