# VERDICT-54 · R12 全量独立复核裁决原件

- **复核轮次**：R12（VERDICT-53 重做后独立复核）
- **复核人**：固定 reviewer（AI，非人类审批人；不担任人类审批人、不代签）
- **复核日期**：2026-12-20
- **HEAD**：`84d8786d6f71187d2a5e7789d5ea62717f2774e0`
- **工作树**：`/home/user/Doubao/chats/38461119290187010/unifiedsystem`
- **独立证据目录**：`v2/evidence/audit/reviewer-20261220-r12/`（`raw/` 为本轮复跑日志/备份/截图）
- **复核口径**：全部结论基于本轮亲自复跑、源码核查、证据 JSON 抽查；不引用 lead 自述作为证据。历史裁决 VERDICT-42–53、r4–r7 与 r8–r11 证据原件只读未改。

---

## 1. 裁决结论（先给答案）

| 问题 | 结论 |
|---|---|
| 阶段 2 是否恢复 | **是，恢复达标**（纯配置链技术绿灯：探针 exit 0、门禁/回归通过、常驻边界收口、定义库 verify 绿） |
| 阶段 3 是否可启动 | **是，已具备启动条件**；实测 100/100 模板在临时活引擎完成六件事（附 e2e 保留项 P2-b） |
| 阶段 4 是否达成 | **证据级达成**：20 独立子进程跨进程确定性 + 真实产物树回滚一致 + 引擎不参与；T2-8 独立性保留意见未消除 |
| 最终验收 | **未达成**：治理审批/锁 seal 未闭环（人类程序事实）；托管 CI 未触发；T2-8 保留未消除 |

**裁决口径**：技术/规范复核 **有条件通过（CONDITIONAL PASS，证据级）**。
- 技术实现与规范完成度：P0–P2 复核项除挂账的 P2 保留项外，本轮实测达标；未见伪造、弱化规则、空壳或计数不实。
- 人类治理程序事实（审批 pending / seal 未封）**单列，不替代技术判定**，也不构成停止其余审核的理由；但在人类书面审批闭环前，不得宣布阶段通过、不得治理封存、不得启用锁。
- §11.6 进度封存备份仅是进度档案，**不写入、不替代 `v2/locks/seal.lock.json`**，不得当作治理审批或锁启用。

**一句话裁决**：技术与规范层面 R12 重做达标（证据级），阶段 2 恢复、阶段 3 可启动、阶段 4 证据收口；最终放行仍阻塞于人类终审审批与锁闭环（P0-1 / NC-08），并挂账 P2 保留项。

---

## 2. 三个阶段问题的独立判定

### 2.1 阶段 2：恢复达标
- R8 探针复跑 exit 0，`pure_config_ready=true`，`blockers=[]`，`source_files_unchanged_during_probe=true`（`raw/probe-rerun.log`）。
- 12/12 业务体运行期由生成模块加载；常驻 2 体 `meta.self`/`term.display` 去除 `operators.factory` 包裹，产物 `RESIDENT_KERNEL = True`，运行时由 `meta.fn`/`terminal.fn` 真实绑定。
- `verify_artifacts --all` exit 0，0 项不一致；定义库 `position.margin.alert` / `position.reconcile.alert` 流契约与 `sys.metrics` 悬空流已补齐（规则未被删除：未声明流仍由 backpressure KeyError 与 formation 测试拦截）。
- 纯配置 G1–G6 已由真实实现消除；阶段 2 技术门禁绿灯。

### 2.2 阶段 3：可启动，实测活部署 100/100
- `stage3_live_deploy.py` exit 0：`templates_total=100`、`live_business_bodies=114`、`templates_live_loaded=100`、`templates_done_six=100`、六件事逐项各 100、`snapshot_bodies=115`、`all_done=true`（`raw/stage3-live.log`）。
- 脚本为真实引擎演练：临时副本配置 100 模板 + 14 活体，spawn 运行引擎，逐模板注入 30 事件 + 6 拍定时器，快照往返，逐体删除/热同步/恢复；非静态计数伪造。
- **保留项（P2-b）**：19/100 模板观察窗口内 `live_outputs=0`，六件事之四 `live_e2e` 靠内部状态计数器（frames/written/closed/enqueued 等）判定；`six_3_test_ok` 为隔离 `exec(compile(rendered.code))` 合成测试，非落盘测试；模板运行于临时引擎而非生产 `v2/config`。计数器/产出流为真实记录，不构成计数伪造，但下游事件产出对这 19 体未被观测到。

### 2.3 阶段 4：证据级达成（T2-8 保留单列）
- `stage4_independent.py` exit 0：B1 种子→L1、B2 再生等价、B3 N=20 独立子进程（`PYTHONHASHSEED=0..19`）L1/行为/schema 哈希全等、逐体行为一致、B4 schema 自描述；`engine_participates=false`；回滚树逐文件哈希与种子一致（48 config + 43 artifact，野文件 `failed.bootstrap.generated.py` 移除）（`raw/stage4-independent.log`）。
- 源码核查：20 轮为独立 `subprocess` 探针进程；回滚经 `rollback_to_seed.py` CLI 在真实临时产物树执行，复核方独立重扫逐文件哈希（不经回滚脚本自报结果）。
- **T2-8 保留意见（P2-e，未消除）**：生成器与比对器由同一编码方实现，编码方已读过 `operators.py` 实现；14/14 一致证明的是测试域内一致性与比对器分辨力，**不证明独立实现，也不证明字节语义正确**。20 子进程证明跨进程确定性与引擎不参与，不等价于规格独立重实现。见 `v2/evidence/audit/T2-8-independence-reservation.md`。

---

## 3. R12 重做项逐条核验（P0 / P1 / P2）

### P0-1 治理锁 / 审批（事实阻塞，人类程序事实）
- `lock.py status`：**exit 1 / LOCK_MISMATCH**，12 项（`raw/lock-status.log`）：
  `meta/meta/assemble.py`、`meta/meta/canvas.py`、`meta/meta/codegen.py (新增)`、`meta/meta/meta_body.py`、`formation/seal/formation.py`、`terminal/terminal/server.py`、`terminal/terminal/static/design-view.css (新增)`、`terminal/terminal/static/design-view.js (新增)`、`terminal/terminal/static/index.html`、`terminal/terminal/static/terminal.js`、`terminal/terminal/static/workbench.css (新增)`、`terminal/terminal/static/workbench.js (新增)`。
- 审批单三单 **pending**，`approvers=[]`，无 `signer`/`approved_by`；`seal.lock.json` 未重封，未执行 seal，未伪造/代签。
- 哈希复核：`seal.lock.json` `6c42de22…ac22890`；`PENDING-APPROVALS.json` `3acc7e6b…0deaf5`（与基线一致，未被改写）。
- **判定**：P0-1 保持阻塞（NC-08 / REQ-04）。技术达标判定不被此 pending 替代；最终放行须人类终审书面审批后重封。

### P0-2 定义库 verify 报红（已修复，复核通过）
- `python3 tools/verify_artifacts.py --all` exit 0，0 项不一致；引擎基线九文件 sha256 全等。
- 已核实 `definition.json` 声明 `sys.metrics` 流（2903 行）、`position.margin.alert`（2464）、`position.reconcile.alert`（2476）；未发现删检查/放宽规则：未声明流仍由 `v2/runtime/backpressure.py` KeyError 与 formation 测试拦截。
- 证据：`raw/verify-artifacts.log`；R12 报告 sha `ef27c6a4…0554b83`（复算一致）。

### P0-3 阶段 3 活部署（复核通过，附 P2-b 保留）
- 见 §2.2。脚本真实性、六件事计数、快照/删除/热同步均经源码与日志双向核对；复跑生成 JSON 与 lead 摘要指标一致（差异仅为哈希/时间戳类非确定值），lead 原件已还原并复算哈希 `1c8c8c27…62bbc`。

### P0-4 阶段 4 独立自举 / 真回滚（复核通过，T2-8 保留）
- 见 §2.3。复跑 JSON 除 `generated_at` 外与 lead 一致；lead 原件已还原并复算哈希 `0024b5ac…ae50af`。

### CI R1–R7（复核通过，附 P2-a/c/d 保留）
- `ci_r1_r7.py` exit 0，R1–R7 全 true；复跑 `r1-r7-result.json` 与 lead 逐字节一致（`0c77bfc2…26877b5`）。R1 覆盖 14 个 `.generated.py` 无 factory 导入；R2 14/14 对等；R3 14 再生编译通过；R4 八字段通过。
- 工作流核查：`.github/workflows/v2-seal.yml` 步骤＝lock → loc → pytest + `unittest discover -s v2/tests` 桥接 → layers + first_gate → ci_r1_r7 → stage3_live_deploy。**未挂 `stage4_independent` 步骤**（P2-a）。
- 旧体系 `.github/workflows/ci.yml` 仍为 `unittest discover -s tests`（不含 v2、不引入 pytest），按口径保持未动。
- 实测 `unittest discover -s v2/tests`：Ran 1 test OK（桥接非 0，但覆盖很弱，P2-d）。
- **托管 CI 限制（P2-c）**：`ci-local-evidence.json` 记录 `github_hosted_triggered=false`；仅本地同源命令证据，GitHub 托管 Actions 未实际触发。

### P1-5 审计链并发 / 持久化（复核通过）
- `test_audit_concurrency_persistence.py`：多角色跨实例回溯、16 线程 120 条无重号/无断链、24 子进程并发、内容篡改/删行/`prev_hash` 篡改均检出。
- 源码：`AuditChain` 进程内 `RLock` + 跨进程 `fcntl.flock`，O_APPEND + fsync，哈希链 `prev_hash` 逐环校验。新增 4 用例随全量通过（`raw/new-tests.log`）。

### P1-6 H/WB 后端深度与映射（复核通过）
- `test_h_wb_backend_depth.py` 12 项：undo/redo 跨会话持久化、多角色协作、AI 拒绝/采纳、命令面板+全局搜索、编译期编译器/运行态只读镜像（readonly=true, mutates_config=false）、审计 diff、H24 同引擎配置新增视图。
- 映射表 `semantics-mapping.json`：H1–H25（23 backend_test + 2 豁免带依据）+ WB1–WB14（14 backend_test）；所有后端测试引用经解析存在；无 partial 挂账。哈希 `fd68c450…ded22d5a`。
- 浏览器独立走查 H 25/25、WB 14/14、VIZ 4/4，console/page error=[]（`raw/H-WB-walkthrough.json`）。

### P1-7 先测后开发门禁（复核通过）
- `test_first_gate.py check` exit 0，11 对 0 violations（`raw/test-first-gate.log`）。
- **拒绝能力实测**：负例 1 测试 mtime > 实现 mtime → exit 1，定位“违反先测顺序”；负例 2 篡改留档 sha256 → exit 1，定位“test sha256 与留档不一致”。gate 真能拒绝违规，非空壳。

### P2-8 规范回写（复核通过）
- `v2/docs/4-审核规范.md` §13.6–13.9 与 `v2/spec.md` §13.9 双侧正文一致；`v2/spec.md` 新增 §6.5 常驻内核/生成业务体边界。spec 哈希 `f6daf1aef…154822`；审核规范 `11f61ed0…30a6f064`（复算一致）。

### P2-9 强断言（复核通过）
- `test_determinism_strong_assertions.py`：S9 背压有界账目精确断言（queued/pending/blocked/overflow/dropped/sent/pushed 守恒）；定时序列两次运行精确期望值；两独立引擎回放 deliveries/states/frames/trace 逐字节一致；快照恢复逐字节相等。非弱断言（非仅 `run()==run()`）。

### P2-10 常驻体收口（复核通过）
- 14/14 `.generated.py` 无 `from v2.resources.operators import factory`；`meta.self`/`term.display` 产物 `RESIDENT_KERNEL = True`，`build()` 占位 fn 调用即抛 `RuntimeError`。
- 运行时绑定：引擎 `meta.self.fn == rt.meta.fn`、`term.display.fn == rt.terminal.fn`；loader 解析一致。`test_resident_kernel_boundary_no_factory_wrapper` 通过。
- loc：meta 639 行 ≤660。

### P2-11 T2-8 保留意见（保留，未关闭）
- 保留文件 `v2/evidence/audit/T2-8-independence-reservation.md`（哈希 `4a4ec72b…4ccfaaf`）在案；不宣称“独立实现等价”。关闭条件：未读过实现的一方另写可比实现，或引入外部字节级黄金向量。

---

## 4. 全量回归与门禁实测（本轮亲自运行）

| 命令 | 实测结果 | 证据 |
|---|---|---|
| `python3 -m pytest v2/tests -q` | **551 passed** exit 0（178.96s） | `raw/pytest-full.log` |
| `python3 tools/verify_artifacts.py --all` | exit 0，0 项不一致 | `raw/verify-artifacts.log` |
| `python3 v2/tools/ci_r1_r7.py` | exit 0，R1–R7 全 true | `raw/ci-r1-r7.log` |
| `python3 v2/tools/stage3_live_deploy.py` | exit 0，100/100 六件事，114 活体，115 快照 | `raw/stage3-live.log` |
| `python3 v2/tools/stage4_independent.py` | exit 0，20 子进程哈希一致，回滚树一致 | `raw/stage4-independent.log` |
| `python3 v2/tools/test_first_gate.py check` | exit 0，11 对 0 违规；负例拒绝 exit 1 | `raw/test-first-gate.log` |
| `python3 v2/tools/loc.py` | engine 332 / meta 639≤660 / seed 157 / formation 286 / body_form 104 / stub 27 | `raw/loc.log` |
| `python3 v2/tools/test_layers_report.py --write --json` | L1 6 / L2 3 / L3 6 / L4 28 / L5 3，unclassified=[] | `raw/layers.log` |
| R8 探针 `probe_pure_config_r8.py` | exit 0，pure_config_ready=true，blockers=[] | `raw/probe-rerun.log` |
| `python3 v2/tools/stage34_evidence.py` | exit 0，100 模板/12 kinds/100 distinct，5 类探针拦截，four_entry_ok=true | `raw/stage34-evidence.log` |
| 三份新测试 | 15 passed（audit 4 + h-wb + determinism） | `raw/new-tests.log` |
| `python3 -m unittest discover -s v2/tests` | Ran 1 test OK | `raw/unittest-bridge.log` |
| `python3 v2/tools/lock.py status` | exit 1 / LOCK_MISMATCH 12 | `raw/lock-status.log` |
| `python3 v2/tools/lock.py pending` | 三单 pending，approvers=[] | `raw/lock-pending.log` |
| 引擎 diff | `git status --porcelain v2/engine` / `git diff v2/engine` 为空 | 本轮核查 |

---

## 5. 需求源 / 阶段 / NC / 派生条目最新状态

### 5.1 17 条需求源（明细见 `requirements-ledger.json`）

| ID | 目标 | 状态 | 主要缺口 / 保留 |
|---|---|---|---|
| REQ-01 | 活系统最终验收 | 部分 | 最终验收待治理闭环；托管 CI 未跑；T2-8 保留 |
| REQ-02 | 唯一实体架构 | 已验证 | legacy 注册表回落为技术债 |
| REQ-03 | 手写核心常数 / 不写产物代码 | 已验证 | — |
| REQ-04 | 三结界与结界锁定 | 部分 | 锁治理未闭环（人类程序事实） |
| REQ-05 | 8 字段 / R1–R16 协议与生成流 | 已验证 | — |
| REQ-06 | 事件/状态/快照/延迟/定时确定性 | 已验证 | — |
| REQ-07 | 可视化即开发 | 部分 | <25ms 时延口径未实测固化 |
| REQ-08 | 六件事判据 | 已验证 | 19 体 e2e 计数器判定（P2-b） |
| REQ-09 | 测试统一体与先测后开发 | 部分 | stage4 未入 CI；桥接仅 1 用例 |
| REQ-10 | 配置干预事务 / AI 防错 | 已验证 | — |
| REQ-11 | 四入口同配置同哈希 | 部分 | 同 payload 串行计算，跨入口独立重生成强度有限 |
| REQ-12 | 自举 B1–B4 与收口回滚 | 已验证 | T2-8 独立性保留 |
| REQ-13 | 五阶段硬门禁与四件汇报 | 部分 | 治理门禁未闭环；四件汇报待终审归档 |
| REQ-14 | 铁律 7 条与禁造假 | 已验证 | — |
| REQ-15 | 量化交易域业务铺开 | 部分 | 19 体零下游事件；收编对照证据缺 |
| REQ-16 | H1–H25 / WB v2.0 14 条 | 已验证 | — |
| REQ-17 | 纯配置可延伸门禁 | 已验证 | 运行期加载校验未固化进探针 |

汇总：**已验证 10 / 部分 7 / 不合格 0**。

### 5.2 阶段 0–4（明细见 `stage-ledger.json`）

| 阶段 | 状态 | 缺口 / 保留 |
|---|---|---|
| STAGE-0 | 部分 | 上锁治理未闭环，待人类终审重封 |
| STAGE-1 | 已验证 | — |
| STAGE-2 | 已验证 | 运行期加载校验未固化进探针 |
| STAGE-3 | 已验证 | 19 体下游事件未观测；临时引擎（P2-b） |
| STAGE-4 | 已验证 | 未入 CI（P2-a）；T2-8 保留 |

### 5.3 NC-01–13（明细见 `nc-ledger.json`）

| NC | 标题 | 严重度 | 状态 |
|---|---|---|---|
| NC-01 | H1–H25 人工界面完整规格 | P1 | closed |
| NC-02 | 工作台 v2.0 验收 1–14 | P1 | closed |
| NC-03 | L9 信任根 ≤200 行 | P2 | closed |
| NC-04 | K5/M8 协议测试与软告警 | P2 | closed |
| NC-05 | 演化审计 / 审计链 | P1 | closed |
| NC-06 | 阶段4 B1–B6 自举/回滚 | P1 | closed（证据级，T2-8 保留） |
| NC-07 | L1–L5 报告与先测留档 | P2 | partial（stage4 未入 CI；桥接覆盖弱） |
| NC-08 | G6 人类审批未闭环 | P0 | **open（阻塞，人类程序事实）** |
| NC-09 | 旧包替代与历史包只读 | P2 | closed |
| NC-10 | 约束总表文档差额 | P2 | closed |
| NC-11 | r4 因果倒置 | P2 | closed |
| NC-12 | 纯配置链断裂 | P0 | closed（技术门禁绿灯；遗留 P2 技术债） |
| NC-13 | R5 审核失职流程缺陷 | P2 | closed |

汇总：**closed 11 / partial 1 / open 1**。

### 5.4 派生条目（非需求源）
- **约束总表 99 条**：声明 99 = 分组和 99 = 解析数据行 99，唯一 ID 无冲突（`test_constraint_table_count` 通过）。
- **H1–H25**：25/25 映射；23 后端实测 + 2 豁免（H13 发布向导/说明字段由前端表单承载、后端无独立语义；H24 界面由 terminal + meta.self 图元组成，浏览器层为渲染终端）。
- **WB v2.0 验收 1–14**：14/14 后端实测。

---

## 6. 开放项 / P2 保留意见（未包装通过，附验收标准）

| 编号 | 保留项 | 验收标准 / 复验入口 |
|---|---|---|
| P2-a | `stage4_independent` 未接入 `v2-seal.yml`，阶段4 门禁仅本地证据 | CI 增加 stage4 步骤且 exit 0；托管跑绿 |
| P2-b | 19/100 模板观察窗口零下游事件；six_4 靠计数器；six_3 隔离 exec 合成测试；临时引擎 | 延长观测窗口并以真实产出事件计数；six_3 落盘测试；生产配置演练 |
| P2-c | 托管 GitHub Actions 未触发，仅本地同源证据 | 推送触发后 `github_hosted_triggered=true` 并归档 CI 日志 |
| P2-d | unittest 桥接仅 1 用例，测试主体 pytest-only | discover 用例覆盖关键门禁，或统一测试协议口径 |
| P2-e | T2-8 独立性保留（同作者生成器/比对器） | 独立第三方实现或外部字节级黄金向量 |
| P2-f | 四入口哈希基于同 payload 串行计算 | 跨入口独立重生成比对 |
| P2-g | 运行期加载校验未固化进探针；收编对照证据缺 | 探针纳入运行期加载校验；补“删手写后业务仍跑”对照 |

无剩余 P0/P1 **技术**阻断；唯一 P0 为人类治理程序事实（NC-08）。

---

## 7. 治理事实与边界（单列）

- **治理事实**：`lock.py status` exit 1 / MISMATCH 12；三单 pending、approvers=[]、无 signer；未执行 seal；未伪造/代签人类审批人。
- **本轮纪律**：未修改 VERDICT-42–53、r4–r7 与 r8–r11 证据原件；未改生产实现/配置；未执行 `lock.py seal`；探针/证据脚本复跑后已还原 lead 原件并复算哈希。
- **边界哈希复核**：
  - `seal.lock.json` `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890`
  - `PENDING-APPROVALS.json` `3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5`
  - VERDICT-52 `7dde7ba806a38e583ab1f9d34e6effbbf4949b41311d1c9e79fabd02197c43fe`
  - VERDICT-53 `788fa82bc10f0f1188ce877b184a60947d022c6eff4deb842a534271efc1aa6a`
- **证据原件哈希**：live-deploy `1c8c8c27…62bbc`；stage4 `0024b5ac…ae50af`；r1-r7 `0c77bfc2…26877b5`；mapping `fd68c450…ded22d5a`；T2-8 `4a4ec72b…4ccfaaf`。
- `v2/engine` git status/diff 为空。

---

## 8. 进度封存备份（§11.6）

- 目录：`v2/evidence/audit-review-r12-20261220/SEALED-PROGRESS/`
- 内容：`tar.gz` 快照 + `SEAL-MANIFEST.json`（逐文件 sha256）+ `ARCHIVE.sha256` + `RESTORE.md`。
- 性质：**进度档案**，只增不改；不写入、不替代 `v2/locks/seal.lock.json`，不得当作治理审批或锁启用。
- 归档哈希与校验结果见 `ARCHIVE.sha256` 与 `verdict.json` / `progress.json`。

---

## 9. 人类终审签署区（未签 · AI 不代签）

| 终审人 | 角色 / 资质 | 日期 | 签名 / 审批哈希 |
|---|---|---|---|
| ＿＿＿＿＿＿＿＿ | ＿＿＿＿＿＿＿＿ | ＿＿＿＿＿＿＿＿ | ＿＿＿＿＿＿＿＿ |

> 任何 AI（lead/reviewer）不得代签或填入审批人。治理封存须在人类书面审批闭环后按规范办理。

---

## Addendum R13（P2-a/b/d/g 增量复核，2026-12-20）

> 本附录仅追加 R13 增量复核结论；正文 §1–§9 的原有判定、口径与事实不改。R13 独立证据目录：`v2/evidence/audit/reviewer-20261220-r13/raw/`。复核方式：独立复跑门禁脚本 + 读源码核实运行链路 + 抽查证据 JSON 实际字段/数值，不采信 lead 自述。

### A. R13 四项逐条复核结论

| 编号 | R13 声明 | 独立复核结论 | 实测证据（R13 复跑） |
|---|---|---|---|
| **P2-a** | `v2-seal.yml` 在 stage3 步骤后加入 `stage4_independent.py` 步骤；旧 `ci.yml` 未动 | **关闭（技术闭环）**。源码核查：`.github/workflows/v2-seal.yml` 第 106–107 行在阶段3 步骤之后接入 `stage4_independent.py`（20 子进程自举 + 真回滚 + 运行期加载校验），与 lock/loc/pytest/layers/first-gate/ci_r1_r7/stage3 同一条 v2 门禁链；旧 `.github/workflows/ci.yml` 仍仅 `unittest discover -s tests`（旧体系），未改动。**保留事实**：GitHub 托管 Actions 未实际触发（见 P2-c），CI 强制力目前仅体现在本地门禁链与 workflow 定义。 | `v2-seal.yml` sha256 `8a6dcb0e28be193385b65121f021f3a6a6758418560e0b8120e3c1a149da477e`；`ci.yml` sha256 `34ddb565bdf457d9c697dbbe02063989b99d61a6634e0162b72a965241b3cce1`；stage4 复跑 exit 0（`raw/stage4-independent.log`）。 |
| **P2-b** | `growth.py` 修 `delay_feedback` 模板订阅补 `engine.to_bus` `TimerEvent`；`stage3_live_deploy.py` 观测窗口 6→12 拍；`six_3` 生成代码落盘 `generated-tests/<id>_test.py` 后从磁盘 import 执行；重跑 85 event / 15 sink / 100 live_effect / zero_unexpected=[] / 100/100 / all_done=true | **关闭（技术闭环）**。源码核查：① `v2/growth.py` 第 94–95 行 `delay_feedback` 订阅 `engine.to_bus`（`TimerEvent`）+ 输入流（`PerformanceEvent`），定时器 interval 1；② `stage3_live_deploy.py` 第 200–207 行定时器 12 拍、每拍 `deliver()`；③ `synthetic_test`（第 82–89 行）将 `rendered["code"]` 写入 `EVID/generated-tests/<id>_test.py`，再用 `importlib.util.spec_from_file_location` 从磁盘 `exec_module` 后调 `build(params)`，**非内存 `exec` 字符串**；④ 判定口径未放宽：事件体以 `out>0 或 produced>0` 判活，终端 sink 以 `in>0 且落盘副作用 written/frames/applied/seen>0` 判活。落盘目录实测 100 个 `*_test.py`（`__pycache__` 除外）。 | 复跑 exit 0：`templates_total=100`、`templates_event_output=85`、`templates_sink_side_effect=15`、`templates_live_effect_observed=100`、`templates_zero_unexpected_output=[]`、`tick_steps=12`、`templates_done_six=100`、`six_totals` 六项各 100、`all_done=true`（`raw/stage3-live.log`；证据 JSON 已还原 lead 原件并复算哈希 `279bf1dd262210acbbcad7a56d0fd8bd7c3472f92ddb396f211af8be270afde4`）。 |
| **P2-d** | `test_unittest_protocol_bridge.py` 增至 5 个 unittest 方法；`unittest discover -s v2/tests` 实测 Ran 5 tests OK | **关闭（技术闭环）**。源码核查：桥接类含 5 个 `test_*` 方法，分别校验 pytest 收集 ≥500、CI R1–R7、first-gate manifest、loc 预算、阶段3/4 证据 JSON（含 `all_done`、`event+sink=100`、`zero_unexpected=[]`、`all_ok`、`runtime_load_all_ok`）。独立复跑 discover 实测 Ran 5 tests OK。 | `python3 -X utf8 -m unittest discover -s v2/tests -q` → exit 0，`Ran 5 tests … OK`（`raw/unittest-discover.log`；lead 日志 `unittest-r13.log` sha256 `e417f60c43fc9ea83038914b7010dcb50c6c7f80aaec12d4901b7f8f8bc68e5a`）。全量 pytest `555 passed` exit 0。 |
| **P2-g** | `bootstrap_probe.py` 增加 `runtime_load_check`（全部 body fnRef 经 `ResourceLoader.lookup` 解析为 callable 并纳入 exit 条件）；`stage4_independent.py` 增加 `runtime_load_all_ok`，重跑 true / B3_n=20 / all_ok=true | **关闭（技术闭环）**。源码核查：① `runtime_load_check`（`bootstrap_probe.py` 第 104–121 行）构建 `ResourceLoader`，遍历配置全部 body，对每个 `fn` 调 `loader.lookup(ref)` 判 `callable`，异常记 `False`；`all_ok = 非空且全部 callable`；② 探针 exit 条件（第 177 行）纳入 `runtime_load["all_ok"]`，加载失败即 exit 1；③ `stage4_independent.py` 汇总 20 轮探针 `runtime_load.all_ok` 为 `runtime_load_all_ok`，并进入 `all_ok` 总条件。独立复跑探针：14 个 body 全部 callable，`non_callable=[]`；stage4 20 轮 `runtime_load_all_ok=true`、`all_ok=true`。 | `raw/bootstrap-probe.log`：`all_ok=true, bodies_checked=14, non_callable=[]`；`raw/stage4-independent.log`：`B3_n=20, engine_participates=false, rollback_ok=true, runtime_load_all_ok=true, all_ok=true`；stage4 证据 JSON 已还原 lead 原件并复算哈希 `7d5055d4ff74f4d4973f20ef96b2038b571de92aba889ded48b39b2856492114`。 |

### B. R13 全量回归复核（独立复跑，非采信日志）

| 门禁 / 脚本 | R13 实测 | 结论 |
|---|---|---|
| `python3 -m pytest v2/tests -q` | **555 passed**，exit 0（177.49s） | 达标（R12 为 551，本轮 +4） |
| `test_layers_report.py --write --json` | L1 6 / L2 3 / L3 6 / L4 28 / L5 3，`unclassified=[]` | 达标 |
| `ci_r1_r7.py` | R1–R7 全 `true`；R1 14 业务体无 factory 包裹；R6 `changed_engine_files=[]` | 达标 |
| `loc.py` | 全 OK：meta 639 ≤660、seed 157、formation 286、body_form 104、stub 27 | 达标 |
| `stage34_evidence.py` | exit 0；100 模板 / 12 kinds / 100 distinct；5 类 lint 探针拦截；`four_entry_ok=true` | 达标 |
| R8 纯配置探针 | exit 0；`source_files_unchanged_during_probe=true` | 达标 |
| `test_first_gate.py check` | exit 0；manifest **15 对**（R12 为 11 对）`order_ok_at_record=true` | 达标 |
| `unittest discover -s v2/tests` | Ran **5** tests OK | 达标 |
| `stage3_live_deploy.py` | exit 0；85 / 15 / 100 / `[]` / 100 六件事 / `all_done=true` | 达标（见 P2-b） |
| `stage4_independent.py` | exit 0；B3_n=20、行为哈希全等、`engine_participates=false`、`rollback_ok=true`、`runtime_load_all_ok=true`、`all_ok=true` | 达标（见 P2-g） |
| 文档一致性 | `spec.md` §13.10 与 `4-审核规范.md` §13.10 内容一致（仅标题层级不同）；所列数字（555、15 对、85/15/100、20 子进程）与本轮实测一致 | 一致 |

### C. 更新后的保留项清单（R13 后）

**本轮已从开放项关闭（技术闭环，附证据见 A）**：P2-a、P2-b、P2-d、P2-g。

**继续挂账（未关闭，不得写成通过）**：

| 编号 | 保留事实（R13 复核后状态） |
|---|---|
| **P0-1**（人类治理程序事实 / NC-08） | `lock.py status` **exit 1 / LOCK_MISMATCH**；三单 pending、`approvers=[]`、无 signer；**未执行 seal、未伪造/代签**。治理审批/锁闭环须人类书面批准后按规范办理，AI 不代签、不替代。 |
| **P2-c** | 托管 GitHub Actions **未触发**：本机无 `gh` 登录、无 `GITHUB_TOKEN`；现有 CI 强制力仅为本地门禁链与 workflow 定义，缺托管跑绿证据。 |
| **P2-e** | **T2-8 独立性保留**：同作者生成器/比对器，14/14 仅证明一致性与比对器分辨力，不证明独立实现或字节语义正确；需独立第三方实现或外部黄金向量。 |
| **P2-f** | REQ-11 四入口哈希基于**同 payload 串行**计算；跨入口独立重生成比对强度有限，仍保留。 |

### D. R13 最终裁决口径（与正文一致，未改变）

- **技术/规范复核：有条件通过（证据级 CONDITIONAL PASS）。**
- 阶段 2 恢复达标；阶段 3 可启动（实测活部署 100/100）；阶段 4 证据级达成（20 子进程独立自举 + 真回滚 + 运行期加载校验）。
- **最终验收未达成**：仅剩 **P0-1 人类治理事实** 与 **P2-c / P2-e / P2-f** 挂账；T2-8 保留继续挂账。技术判定不被人类审批 pending 替代；最终放行与治理封存须人类终审。

### E. 边界与只读核对（R13 复跑后）

- `seal.lock.json` sha256 `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890`（未变）。
- `PENDING-APPROVALS.json` sha256 `3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5`（未变）；三单 pending、`approvers=[]`、无 signer。
- VERDICT-52 `7dde7ba806a38e583ab1f9d34e6effbbf4949b41311d1c9e79fabd02197c43fe`；VERDICT-53 `788fa82bc10f0f1188ce877b184a60947d022c6eff4deb842a534271efc1aa6a`（未变）。
- `v2/engine` git status/diff 为空（R6 `changed_engine_files=[]`）。
- 既有封存归档 `v2/evidence/audit-review-r12-20261220/SEALED-PROGRESS/` 四件 sha256 未变：tar.gz `6dbafc126690b51ae9b00bea87363fa8b98fdba271fcc190651721c232875f4f`、`SEAL-MANIFEST.json` `414e661ed05c36a12755e6939e9d8cece03aaa154f55ec589b8cf746d8c6a0a8`、`ARCHIVE.sha256` `9e343b2239f6ae617db5ee728a8a5f6c40f1c832858a7956748c23a28126d55b`、`RESTORE.md` `1da6cf09b48d94b72ea4a6a8ec24c122447fd9d4c85a0f380e870a57486287a7`。
- R12 重做报告 `R12-REWORK-REPORT.md` sha256 `f7349f69d105b287c9762b93cdf31e6b67952f2882cc303f91343122ba92871c`（与任务给定一致）。
- 本轮未修改生产实现/配置，未执行 `lock.py seal`，未代签；stage3/stage4/CI 证据 JSON 复跑后已还原 lead 原件并复算哈希与报告清单比对一致。

---

## Addendum R14（P2-f 增量复核，2026-12-20）

> 本附录仅追加 R14 增量复核结论；正文 §1–§9 及 R13 附录主体不改。R14 独立证据目录：`v2/evidence/audit/reviewer-20261220-r14/raw/`。复核方式：独立复跑门禁脚本 + 通读源码核实四入口隔离/真实写入重生成 + 抽查证据 JSON 字段/数值，不采信 lead 自述。

### A. P2-f 逐项独立核验结论

| 核验点 | 源码 / 实测结论 | 证据 |
|---|---|---|
| **四入口路径可区分** | `four_entry_worker.py` 按 `--entry` 分流：`cli` = 子进程 `cli.py config-put`（独立 CLI 调用路径）；`api` = `TerminalServer` 起 HTTP 服务并 POST `/api/workbench/definitions` 的 `createDefinition`；`ai` = `Workbench.ai_propose` + `definitions_api("createDefinition", …)`；`ui` = Playwright Chromium 打开工作台、填写 body/stream 表单并点击保存。四条入口调用路径与写入方式互不相同。 | `v2/tools/four_entry_worker.py` 第 61–99 行；sha256 `bbdec8b667b75992d01be5ac31dd4708cc243bf4ddb59c9f6038decfc725d1ed`（5380 B） |
| **独立子进程（非线程/同进程模拟）** | `stage34_evidence.py::four_entries()` 对 `cli/api/ai/ui` 逐入口以 `subprocess.run([python, four_entry_worker.py, --entry, …])` 启动独立 worker 进程；记录 `pid=os.getpid()`，`isolated_process = pid 非空且 pid != 父进程 pid`；`returncode=cp.returncode`。复跑 4 个互异 pid，全部 `isolated_process=true`、`returncode=0`。 | `v2/tools/stage34_evidence.py` 第 82–92 行；sha256 `5fd1d8eff390e73e2973ac31d7c311bcecc4502c146e909c409294942c80b52d`（9204 B）；`raw/stage34.log` |
| **独立临时工作树隔离** | worker 将 `ROOT/v2/config`、`ROOT/v2/artifacts` 经 `shutil.copytree` 复制到各自 `--workdir`（`tmp/<entry>/config`、`tmp/<entry>/artifacts`），四入口使用互异工作树，互不串改；`finally` 整体 `rmtree`。 | `four_entry_worker.py` 第 14–17、59–60 行；`stage34_evidence.py` 第 83、93–94 行 |
| **真实写入 + 产物重生成** | 各入口在自身工作树内写入同一 payload 并重生成 `stage4.entry.generated.py/.generated.txt`；`artifact_digest` 对 `generated.py`+`generated.txt` 逐字节 sha256；`artifact_exists=true`。config 摘要 `digest=pipeline.config_digest(load_config(cfg))`。复跑四入口 `digest` 各 1 份、`artifact_digest` 各 1 份。 | `four_entry_worker.py` 第 20–31、102–107 行；`raw/stage34.log` |
| **证据 JSON 字段核对** | 复跑 `stage34_evidence.py` exit 0、`four_entry_ok=true`；`T4-5-8-four-entry.json`：`all_ok=true`、`unique_pids=4`、`unique_digests=1`、`unique_artifact_digests=1`；cli/api/ai/ui 各 `isolated_process=true`、`returncode=0`、`artifact_exists=true`。复跑 JSON 与 lead 原件逐字段一致（除 `generated_at`），已还原 lead 原件并复算哈希。 | `v2/evidence/stage4/T4-5-8-four-entry.json` sha256 `f87564102dcc941d9eeb3be20e9e3e315094f7f5a4d90340af7825270abad226`（2004 B） |
| **新增测试** | `test_four_entry_isolated_processes_same_digests`：断言 4 互异 pid、1 config digest、1 artifact digest、`all_ok`、`unique_pids=4`、`unique_artifact_digests=1`。定向复跑 stage3/stage4/growth 相关套件 **13 passed** exit 0。 | `v2/tests/test_stage3_live_and_stage4_independent.py` 第 140–150 行；`raw/targeted-tests.log` |

**P2-f 复核结论：关闭（技术闭环）。** 四入口确为独立 Python 子进程 + 独立临时工作树，对同一 payload 真实写入并重生成，config 与产物逐字节双摘要一致、pid 互异；不再是同进程/同工作树串行比对。

### B. R14 全量回归复核（独立复跑，非采信日志）

| 门禁 / 脚本 | R14 实测 | 结论 |
|---|---|---|
| `python3 -m pytest v2/tests -q` | **556 passed**，exit 0（181.30s） | 达标（R13 为 555，本轮 +1 四入口测试） |
| 定向套件 | `test_stage3_live_and_stage4_independent.py` + `test_stage3_stage4_growth.py` **13 passed** exit 0 | 达标 |
| `test_layers_report.py --write --json` | L1 6 / L2 3 / L3 6 / L4 28 / L5 3，`unclassified=[]` | 达标 |
| `ci_r1_r7.py` | R1–R7 全 `true`；R6 `changed_engine_files=[]` | 达标 |
| `loc.py` | 全 OK：meta 639 ≤660、seed 157、formation 286、body_form 104、stub 27 | 达标 |
| `stage34_evidence.py` | exit 0；100 模板 / 12 kinds / 100 distinct；5 类 lint 探针拦截；`four_entry_ok=true` | 达标 |
| R8 纯配置探针 | exit 0；`source_files_unchanged_during_probe=true` | 达标 |
| `test_first_gate.py check` | exit 0；manifest **17 对** `order_ok_at_record=true`（R13 为 15 对） | 达标 |
| `unittest discover -s v2/tests` | Ran **5** tests OK | 达标 |
| 文档一致性 | `spec.md` §13.11 与 `4-审核规范.md` §13.11 内容一致（仅标题层级不同）；所列 `all_ok=true / unique_pids=4 / unique_digests=1 / unique_artifact_digests=1` 与本轮实测一致 | 一致 |

### C. 更新后的保留项清单（R14 后）

**本轮已从开放项关闭（技术闭环，附证据见 A）**：P2-f。

**继续挂账（未关闭，不得写成通过）**：

| 编号 | 保留事实（R14 复核后状态） |
|---|---|
| **P0-1**（人类治理程序事实 / NC-08） | `lock.py status` **exit 1 / LOCK_MISMATCH 12**；三单 pending、`approvers=[]`、无 signer；**未执行 seal、未伪造/代签**。`HUMAN-APPROVAL-REQUEST-R14.md` 仅为待人类办理清单，未签、无审批人，不构成审批或代签。 |
| **P2-c** | 托管 GitHub Actions **未触发**：本机无 `gh` 登录、无 `GITHUB_TOKEN`；现有 CI 强制力仅为本地门禁链与 workflow 定义，缺托管跑绿证据。 |
| **P2-e** | **T2-8 独立性保留**：同作者生成器/比对器，14/14 仅证明一致性与比对器分辨力，不证明独立实现或字节语义正确；需独立第三方实现或外部黄金向量。 |

> 已关闭技术项（R13 + R14）：P2-a、P2-b、P2-d、P2-g、P2-f。

### D. R14 最终裁决口径（与正文一致，未改变）

- **技术/规范复核：有条件通过（证据级 CONDITIONAL PASS）。**
- 阶段 2 恢复达标；阶段 3 可启动（实测活部署 100/100）；阶段 4 证据级达成（20 子进程独立自举 + 真回滚 + 运行期加载校验）。
- **最终验收未达成**：仅剩 **P0-1 人类治理事实** 与 **P2-c / P2-e** 挂账；T2-8 保留继续挂账。技术判定不被人类审批 pending 替代；最终放行与治理封存须人类终审。

### E. 边界与只读核对（R14 复跑后）

- `seal.lock.json` sha256 `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890`（未变）。
- `PENDING-APPROVALS.json` sha256 `3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5`（未变）；三单 pending、`approvers=[]`、无 signer。
- VERDICT-52 `7dde7ba806a38e583ab1f9d34e6effbbf4949b41311d1c9e79fabd02197c43fe`；VERDICT-53 `788fa82bc10f0f1188ce877b184a60947d022c6eff4deb842a534271efc1aa6a`（未变）。
- `v2/engine` git status/diff 为空（R6 `changed_engine_files=[]`）。
- 既有封存归档 `SEALED-PROGRESS/` 四件 sha256 未变：tar.gz `6dbafc126690b51ae9b00bea87363fa8b98fdba271fcc190651721c232875f4f`、`SEAL-MANIFEST.json` `414e661ed05c36a12755e6939e9d8cece03aaa154f55ec589b8cf746d8c6a0a8`、`ARCHIVE.sha256` `9e343b2239f6ae617db5ee728a8a5f6c40f1c832858a7956748c23a28126d55b`、`RESTORE.md` `1da6cf09b48d94b72ea4a6a8ec24c122447fd9d4c85a0f380e870a57486287a7`。
- R12 重做报告 `R12-REWORK-REPORT.md` sha256 `d05097d79c6ed3b0e19979a73682ffaafa769a918b8ca6318b93a4fb8cab8957`（与任务给定一致）。
- `HUMAN-APPROVAL-REQUEST-R14.md` sha256 `b053316b53dd1d548f62ebc5218234e11e314e74eb63ff8274270abb7091bd47`；内容为待人类办理清单，未签、无 approver/signer，不冒充审批。
- 本轮未修改生产实现/配置，未执行 `lock.py seal`，未代签；stage34/四入口证据 JSON 复跑后已还原 lead 原件并复算哈希与报告清单比对一致。

---

## Addendum R15（P2-c 与托管 CI 实跑增量复核，2026-12-20）

> 本轮为固定 reviewer（AI，非人类审批人）对 VERDICT-54 的 R15 增量复核；原文 / R13 / R14 主体不改写。R15 证据目录 `v2/evidence/audit/reviewer-20261220-r15/raw/`，托管原始证据 `v2/evidence/ci/hosted-r14/`。

### A. 本轮复核范围与 HEAD

- 工作树 HEAD 实测 `git rev-parse HEAD` = `f5ded7620a66f9c8dadc3f43eda941ff7e8c9a57`（与任务给定一致）。
- 只读生产/锁/审批/历史裁决；未执行 `lock.py seal`，未代签/伪造审批；既有 `SEALED-PROGRESS` 归档只增不改；凭据未写入任何文件。
- 本轮未重跑全量 pytest；沿用 R13/R14 实测基线（556 passed exit 0），仅对托管证据、锁状态与边界哈希做独立复核。

### B. 托管原始证据核查（本地 JSON + 日志 zip）

**`v2/evidence/ci/hosted-r14/github-hosted-runs.json`**（sha256 `03b4ab752554342074c930751ca226b8dc2d229138683c78dc335b0a23318032`）：

- `github_hosted_triggered=true`；repo `3588787395/unifiedsystem`；两条 run 的 `head_sha` 均为 `f5ded7620a66f9c8dadc3f43eda941ff7e8c9a57`，与本地 HEAD 一致。
- **CI** run `50435184243` / job `verify`：`status=completed`，`conclusion=success`；步骤 1–3（检出/Python）、4 unittest discover、5 产物哈希校验、post 步骤均 success。
- **v2-seal** run `50435184261` / job `seal`：`status=completed`，`conclusion=failure`；步骤 1–5 success，**第 6 步「结界锁校验（含待审批检查 + 锁差量须被批准）」failure（exit 1）**；第 7 行 loc、8 pytest、9 分层+先测门禁、10 CI R1–R7、11 stage3、12 stage4 均 **skipped**；post 步骤 24/25 success。

**日志 zip** `v2-seal-50435184261-logs.zip`（sha256 `84961a02f181c9e7224e2970bc72eac7a8f92bf566b9a03d845c8287a4c1326b`，与 JSON `logs.v2_seal_zip_sha256` 一致）：解压目录 10 个文件与 zip 清单一致；失败步骤日志 run id `50435184261`、step 6 与 JSON 记录一致。失败步骤日志列出的 12 项锁差量，与本地 `python3 v2/tools/lock.py status` 实测（exit 1、`LOCK_MISMATCH 12`）逐项一致：

1. `meta/meta/assemble.py`
2. `meta/meta/canvas.py`
3. `meta/meta/codegen.py`（新增）
4. `meta/meta/meta_body.py`
5. `formation/seal/formation.py`
6. `terminal/terminal/server.py`
7. `terminal/terminal/static/design-view.css`（新增）
8. `terminal/terminal/static/design-view.js`（新增）
9. `terminal/terminal/static/index.html`
10. `terminal/terminal/static/terminal.js`
11. `terminal/terminal/static/workbench.css`（新增）
12. `terminal/terminal/static/workbench.js`（新增）

**门禁未绕过/弱化**：workflow 与日志中无 `|| true`、`continue-on-error`、`exit 0` 放宽、skip 绕过；lock 步骤直接 `python v2/tools/lock.py`；失败后后续步骤 fail-closed skipped。`.github/workflows/v2-seal.yml` sha256 `8a6dcb0e28be193385b65121f021f3a6a6758418560e0b8120e3c1a149da477e`；`.github/workflows/ci.yml` sha256 `34ddb565bdf457d9c697dbbe02063989b99d61a6634e0162b72a965241b3cce1`（与 R14 一致，未改）。

**凭据扫描**：本地证据中 token / authorization / secret 引用均为 GitHub 红acted `***`（`GITHUB_TOKEN Permissions`、`token: ***`、`AUTHORIZATION: basic ***`）；未发现 `ghp_` / `github_pat_` / `Bearer` 明文；未在任何文件写入凭据。

**核查限制（如实记录）**：本轮仅核查本地原始 JSON/日志与当前仓库状态一致性；未联网复核 GitHub 服务端 run 记录；`CI success` 结论依据本地 JSON 记录，未能在服务端二次核验。

### C. P2-c 最新裁定

**P2-c：部分关闭。**

- **已证实**：托管 Actions 真实触发（`github_hosted_triggered=true`）；`.github/workflows/ci.yml` 的 CI 跑绿已有真实托管证据（run `50435184243` conclusion=success）。
- **未关闭**：`v2-seal` 仍被 **P0-1 人类审批阻断**——第 6 步 lock 校验失败（12 项 MISMATCH + 3 单 pending），后续 loc/pytest/stage3/stage4 托管步骤 skipped。**不能称全部托管门禁绿**；`v2-seal` 须在 P0-1 人类审批闭环、重封后重跑。

### D. 更新后的保留项清单（R15 后）

**本轮无技术闭环关闭项；P2-c 记为部分关闭。**

| 编号 | 保留事实（R15 复核后状态） |
|---|---|
| **P0-1**（人类治理程序事实 / NC-08，blocking） | `lock.py status` **exit 1 / LOCK_MISMATCH 12**；三单 pending、`approvers=[]`、无 signer；**未执行 seal、未伪造/代签**。`HUMAN-APPROVAL-REQUEST-R14.md` 仅为待人类办理清单，未签、无 approver/signer，不构成审批或代签。继续挂账，不得写成关闭。 |
| **P2-c**（部分关闭） | 托管触发 + CI 跑绿已取得真实托管证据；`v2-seal` run `50435184261` 第 6 步 lock 校验失败（12 MISMATCH + 3 pending，P0-1），后续托管步骤 skipped；待 P0-1 闭环后重封重跑。 |
| **P2-e** | **T2-8 独立性保留**：同作者生成器/比对器，14/14 仅证明一致性与比对器分辨力，不证明独立实现或字节语义正确；需独立第三方实现或外部黄金向量。继续挂账。 |

### E. 边界与只读核对（R15 复跑后，均未变）

- `seal.lock.json` sha256 `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890`（未变）。
- `PENDING-APPROVALS.json` sha256 `3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5`（未变）；三单 pending、`approvers=[]`、`signer=None`。
- VERDICT-52 `7dde7ba806a38e583ab1f9d34e6effbbf4949b41311d1c9e79fabd02197c43fe`；VERDICT-53 `788fa82bc10f0f1188ce877b184a60947d022c6eff4deb842a534271efc1aa6a`（未变）。
- 封存归档 `SEALED-PROGRESS/` 四件 sha256 未变：tar.gz `6dbafc126690b51ae9b00bea87363fa8b98fdba271fcc190651721c232875f4f`、`SEAL-MANIFEST.json` `414e661ed05c36a12755e6939e9d8cece03aaa154f55ec589b8cf746d8c6a0a8`、`ARCHIVE.sha256` `9e343b2239f6ae617db5ee728a8a5f6c40f1c832858a7956748c23a28126d55b`、`RESTORE.md` `1da6cf09b48d94b72ea4a6a8ec24c122447fd9d4c85a0f380e870a57486287a7`。
- `v2/engine` git status/diff 为空（R6 `changed_engine_files=[]`）。
- `HUMAN-APPROVAL-REQUEST-R14.md` sha256 `b053316b53dd1d548f62ebc5218234e11e314e74eb63ff8274270abb7091bd47`；待人类办理清单，未签。
- R12 重做报告 `R12-REWORK-REPORT.md` sha256 `855d1a787bdda241d9db4f0a93a9fa03252518943c53801beb2acf633beefddd`；`spec.md` sha256 `0a4248edbb537519cafb87dcaef85177d413b8ad3add770dbd216227e1442a06`；`4-审核规范.md` sha256 `0c06066edf5057a1e70b654ca38f0a9bad6bf9d8b125aa2f65fecfd6a24e90d9`；两者 §13.12 文本一致，数字（head_sha、12 项差量、CI success / v2-seal failure step 6）与实测一致。

### F. R15 最终裁决口径（与正文一致，未改变）

- **技术/规范复核：有条件通过（证据级 CONDITIONAL PASS）。**
- 阶段 2 恢复达标；阶段 3 可启动（实测活部署 100/100）；阶段 4 证据级达成（20 子进程独立自举 + 真回滚 + 运行期加载校验）。
- **最终验收未达成**：保留 **P0-1 人类治理事实**、**P2-c 部分关闭**、**P2-e** 挂账；T2-8 保留继续挂账。技术判定不被人类审批 pending 替代；最终放行与治理封存须人类终审。
