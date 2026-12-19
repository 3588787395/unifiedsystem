# VERDICT-45 · 阶段 2（ST2）独立复核裁决（reviewer，非实现侧）

- 裁决人：reviewer（独立审核侧，非 lead/实现侧，非人类验收）
- 审核时间：2026-12-18 23:04（+08:00，Asia/Shanghai）
- 工作树：`/home/user/Doubao/chats/38461119290187010/unifiedsystem`
- HEAD：`84d8786d6f71187d2a5e7789d5ea62717f2774e0`（分支 `main`）；工作树存在未封存改动
- 证据目录（本轮独立只读测量）：`v2/evidence/audit/reviewer-20261218-r2/`
- 审核方式：只读独立复跑。逐条命令记录 cwd、时间戳、exit code、原始输出（见该目录 `*.log`）；不修改任何生产实现、锁、审批 JSON、历史裁决与 revpack；**未执行 `lock.py seal`**；不伪造审批人、不代签。
- 与历史裁决关系：本件为新的独立复核裁决，**不改写** `VERDICT-42-stage2-spec-gate.md`、`VERDICT-43-stage2-lead-recheck.md`、`VERDICT-44-stage2-lead-r2.md`，三者保留历史原样。本件承接 VERDICT-42/43/44 的「阶段 2 结论位」，但其结论仅以下列本轮实测为依据，不照抄 lead 报告。

---

## 〇、总裁决（两层分开，先给结论）

### A. 实现 / 规范符合性（ST2 退出硬门禁）

**本轮独立复跑中，ST2 六项退出硬门禁均有实测证据支持，实现侧验收条件满足；仅 T2-8「手写」半边的口径存在一处需人类裁决的保留项（见 §A.6）。**

| ST2 退出条件（dccfef L205–207） | 本轮实测 | 结论 | 证据日志 |
|---|---|---|---|
| ① 15 语义＋10 场景全过 | 矩阵 371 个测试函数；S1–S15、SC1–SC10 强命中均非空；全量 `pytest` 478 passed | **满足（附口径说明）** | `07-semantic-matrix.log`、`11-pytest-full.log` |
| ② 6 体全部由元统一体生成（含真实生成链） | ConfigChange 事件产出 14 体 artifact 字节，与磁盘逐字节一致 14/14；产物头行来自 MetaBody 实例 `self.id/self.version`；探针改内存实例 version 头行随之变；pipeline 无 generator 字面量 | **满足** | `09-meta-generation.log`、`09b-reviewer-probe-meta.log` |
| ③ 删除检验通过 | `test_stage2_delete.py` 13 passed，覆盖 SC8 点名三类 + R8 三类共 8 个删除维度 | **满足** | `12-delete-pytest.log` |
| ④ 引擎零改动 | `git diff HEAD -- v2/engine` 为空；`git status --short -- v2/engine` 为空；锁登记 vs 磁盘 6/6 一致；差异清单不含 `engine/` | **满足** | `06-engine-zero-change.log` |
| ⑤ 元统一体 diff=0 | 生成 14 体前后 `v2/meta/*.py` 7 文件 sha256 diff=`[]`（lead 脚本 + reviewer 独立重算各一次） | **满足** | `10-meta-diff-zero.log`、`10b-meta-diff-zero-reviewer.log` |
| ⑥ T2-8 手写 vs 生成字节一致 | 冻结产物 vs 再生成 14/14 字节一致；vs 手写参考编码器 14/14 一致；6/6 变异分辨力；hash 行自洽 | **满足（口径保留项见 §A.6）** | `05-t28-compare.log`、`t28-report.json` |

### B. 治理状态（锁与审批，独立成层，不等于实现失败）

**治理门禁未闭合（用锁校验 exit 1，7 处磁盘—锁未同步；无人类审批；未造锁）。** 按 `v2/spec.md` §10 判定规则 1，exit 1 是「当前工作树未通过门禁」的事实，**不证明锁上造假、也不证明锁坏了**；按交接规范，审批是完成后的结论事件，不是实现开工前置。在人类审批 → 合规重封 → 重跑用锁校验/故意违规之前，**阶段 2 维持「未验收 / 暂扣」**。

治理实测细节见 §B。

---

## A. 实现 / 规范符合性逐项复核

### A.1 15 语义 ＋ 10 场景全过

**命令（cwd=仓库根）**：`python3 v2/evidence/audit/s27-semantic-matrix.py`
**exit code：0**（日志 `07-semantic-matrix.log`）

实测矩阵（测试函数总数 371）：

- 语义 S1–S15 强命中（强=出现在函数 docstring）：
  S1=2，S2=5，S3=2，S4=2，S5=1，S6=4，S7=7，S8=5，**S9=14**，S10=3，S11=5，S12=2，S13=7，S14=4，S15=2。无任何一项强=0。
- 场景 SC1–SC10 强命中：SC1=1，SC2=1，SC3=4，SC4=3，SC5=1，SC6=1，SC7=1，SC8=4，SC9=3，SC10=1。无任何一项强=0。

**口径说明（不升格矩阵为验收）**：该矩阵只统计「测试里有没有声称覆盖」，docstring 命中 ≠ 断言成立。逐条断言是否成立，由全量测试套件支撑：`python3 -m pytest v2/tests -q` → **478 passed in 126.65s，exit 0**（日志 `11-pytest-full.log`）。其中 S9 背压独立单跑 `test_backpressure_s9.py` → **13 passed**（`13a-s9-tests.log`）。

**S9 背压实现核查（非 docstring 命中，读实现与断言）**：
- 实现：`v2/runtime/backpressure.py`（215 行），`BackpressureStream.push()` 维护 `pushed/sent/dropped/blocked/promoted/overflow` 账目；`BackpressureBus.snapshot_state()/restore_state()` 把缓冲与 pending_block 入快照树；`BackpressureEngine` 快照/恢复含总线队列（`$bus`），`out` 只记真实进队列的投递，block/drop 另计并在 trace 登记拥塞信号。
- 断言：`test_backpressure_s9.py` 实测恒等式 `sent + pending + dropped == pushed`（block 与 drop 两种策略、drain 前后均钉住）；pending 有界；快照恢复不丢件；下游拥塞信号回传上游（block 计入生产者计数、trace 全为 block 信号）；`out` 等于真实投递数而非尝试数。
- 该模块位于冻结 `engine/` 之外（E5 替换流实现），与 §A.4 引擎零改动不冲突。

**规范对照**：dccfef L165–180（S1–S15）、L182–192（SC1–SC10）；约束总表 E7（背压不可无视）、T4（回放字节一致）、T5（定时序列一致）、T6（删除检验）。

### A.2 6 体全部由元统一体生成（真实生成链核查）

**命令 1**：`python3 v2/evidence/stage2/lead-20261218-r2/check_meta_generation.py` → **exit 0**（`09-meta-generation.log`）
- `pipeline_has_generator_literal = False`；`pipeline_has_HEADER_CONST = False`
- `meta_body_has_render_artifact = True`；`meta_body_generator_from_self = True`
- ConfigChange → BodiesGenerated 事件：14/14 体 artifact 字节与磁盘产物逐字节一致（`meta_generated_artifact_bytes 14/14`，`META_SELF_GENERATES_ARTIFACTS`）。

**命令 2（reviewer 独立探针）**：`python3 v2/evidence/audit/reviewer-20261218-r2/probe_meta_generation.py` → **exit 0**（`09b-reviewer-probe-meta.log`）
- 探针 A：把内存中 MetaBody 实例 `version` 改为 `9.9.9-probe`（不碰磁盘），重渲染产物头行变为 `// generator: meta.self v9.9.9-probe` —— 头行确实来自实例身份，而非 pipeline 写死字符串。
- 探针 B：ConfigChange 事件产出 14 体 artifact 字节 == 磁盘产物字节（14/14）。
- 探针 C：生成前后 `v2/meta/*.py` 磁盘 sha256 无变化（`probeC_meta_disk_files_changed = []`）。

**代码链核查（只读阅读）**：
- `v2/pipeline.py`：`artifact_source()` / `generate()` / `verify_artifacts()` 委托 `MetaBody.render_artifact()/emit_artifacts()`；pipeline 只把元统一体发出的字节落盘，不再构造头行/载荷（pipeline.py L44–79）。
- `v2/meta/meta_body.py`：`id="meta.self"`、`version="1.0.0"`（L40–42）；`render_artifact()` 头行 `f"// generator: {self.id} v{self.version}"`（L209）；`emit_artifacts()` 逐体产出 `content/hash/source`；`_generated()` 在 ConfigChange 时产出每体 `definition/children/source/artifact/hash`。

**六体配置落地核查**：`v2/config/bodies/` 下 ST2 指定六体全部存在：
`tick_source`、`factor_calc`、`signal_pool`、`delay_feedback`、`materializer`、`dashboard_view`（另 8 体为 `meta.self`、`term.display` 及业务/记录体）。配置引用 SDK 资源 fn（如 `sdk.factor.ma20`、`sdk.source.tick_bars`），未内联实现（M7 R1/R2/R3）。

**规范对照**：dccfef L157–163、L155、L205；约束总表 A5（唯一手写统一体是元统一体，其他由其生成）、M5（新增业务不改元统一体）、M6（三线分离）、U14（产物哈希 == 重生成哈希，不可手改）。

### A.3 删除检验通过

**命令**：`python3 -m pytest v2/tests/test_stage2_delete.py -q` → **13 passed in 9.84s，exit 0**（`12-delete-pytest.log`）。

覆盖维度（见测试文件头注释与 `test_d1…d6f`）：SC8 点名删视图（term.display）、删延迟（delay_feedback）、删池（signal_pool）；R8 删生产者（src.bars）、删 meta.self、删内聚子体（折叠池 drain）等共 8 个删除对象。删除后其余体仍编译运行、产出与基线一致、被删对象不再投递其边。

**口径备注**：测试文件头明确记载，`docs/` 全库未列出「删除检验 8 项」的具体名目；当前 8 维由 SC8 点名三类 + R8 三类补齐。此为文档口径备注，不影响本轮 13 passed 的实测。

### A.4 引擎零改动

**命令（reviewer 只读脚本）**：见 `06-engine-zero-change.log`。

- `git diff --stat HEAD -- v2/engine`：**空**（无任何引擎文件相对 HEAD 的改动）。
- `git status --short -- v2/engine`：**空**。
- 锁登记（`v2/locks/seal.lock.json`）vs 磁盘字节：引擎 6 文件 **6/6 一致**，无 mismatch。
- `lock.py status` 差异清单 7 个文件中**不含任何 `engine/` 文件**（见 §B.1）。
- `v2/engine/timer.py`：锁登记 sha256 = 磁盘 sha256 =
  `8fdc706aec1a0ec552d14a7ac04868006743f766e9a07465c93fabef9e4c686d`。
- 行数：`python3 v2/tools/loc.py` → engine **332 行**（常数口径，loc 不设死数），exit 0（`03-loc.log`）。

**规范对照**：dccfef L206「引擎零改动」；`v2/spec.md` §10 判定规则 2（差异含 `engine/` 则引擎零改动不满足）；约束总表 L3/R6、E1–E10、S5（新需求不改引擎代码）。本轮按冻结锁登记字节 vs 磁盘字节判，**引擎零改动满足**。

### A.5 元统一体 diff=0

**命令 1（lead 脚本）**：`python3 v2/evidence/stage2/lead-20261218-r2/check_meta_diff_zero.py` → **exit 0**（`10-meta-diff-zero.log`）：
`{"meta_files": 7, "generated_bodies": 14, "diff": []}` → `META_DIFF_0`。

**命令 2（reviewer 独立重算）**：`10b-meta-diff-zero-reviewer.log`：`meta_files=7 generated=14 diff=[]` → `META_DIFF_0_REVIEWER`。

两次独立测量一致：生成 14 体全过程未改写 `v2/meta/*.py`。loc 口径 meta **659 行 ≤660**（`03-loc.log`）。

### A.6 T2-8 行为等价比对：手写 vs 生成字节一致

**命令**：`python3 v2/tools/t28_compare.py --json v2/evidence/audit/reviewer-20261218-r2/t28-report.json` → **exit 0**（`05-t28-compare.log`）。

实测（`t28-report.json`）：
- `total=14`；`identical=14/14`（冻结产物 vs 同配置再生成，逐字节，不规范化换行）；`reference_identical=14/14`（vs 手写参考编码器）；`ok=true`；无 BAD 行。
- 6 类变异分辨力自检全部被识别：改一个字节、LF→CRLF、删一个字段、null→None、追加一字节、阴性对照（原样）= 全 True。
- 每行 hash 行自洽（内容不含 hash 行的 sha256 == 内嵌声明 hash）。

**参考编码器独立性核查（只读阅读 `v2/tools/t28_compare.py`）**：
- `reference_encode()`（L110–131）只经 `yaml.safe_load` 读 `v2/config/bodies/*/body.yaml`，按产物字节规范手写编码期望字节；该函数体**不调用** `v2.meta` / `v2.pipeline` / `v2.seal`。模块顶层对 pipeline/assemble/config_loader/Resolver/ResourceLoader/spawn 的 import 仅供 `compare()` 的「再生成」一侧使用，与参考编码器侧分离。
- 被比较对象为当前 14 个配置体及其冻结产物（`compare()` 遍历 `config["bodies"]`，14 行），未拿生成产物自当参考。

**口径保留项（需人类裁决，不在此放水）**：ST2 T2-8 字面是「手写 vs 生成」。仓库内不存在手写 L3/L4 统一体——且 A5/E3/P7/R2/R3 禁止手写定义/产物。本轮落地的「手写」半边是一个**独立参考编码器**（从 YAML 重算期望字节），不是手写统一体。因此：
- 「产物字节可被独立参考编码器复算、与再生成逐字节一致」这一**字节等价门禁**，本轮有实测证据支持；
- 「T2-8 字面要求的手写对照体」是否被该编码器满足，属人类裁决项；若规范坚持手写 L3/L4 对照体，则与禁止手写条款冲突，需先由人类/规范层裁决口径。

### A.7 约束抽查（A5 / E7 / M1–M11 / G1–G7 / T1–T6 / C1–C5）

| 约束 | 抽查实测 | 结果 |
|---|---|---|
| A5 唯一手写元统一体，其他生成 | 14 体产物可由 meta.self 再生成且字节一致；配置为 L2 GeneratorConfig，产物由 L1 生成（§A.2/A.6） | 符合 |
| E7 背压不可无视 | S9 13 passed；block/drop 账目守恒、拥塞信号回传上游（§A.1） | 符合 |
| M1 元统一体六件通用事为常数 | `MetaBody.fn` 处理配置变更→渲染帧→生成体；无业务分支 | 符合（阅读核查） |
| M2 只读 8 槽填 8 槽 | `artifact_payload` 仅取 10 键 + children id 列表；`_primitives` 只读配置投影 | 符合（阅读核查） |
| M3 代码线无业务算子/模板/schema/流名 | 对 `v2/meta/*.py` 扫描业务名（ma20/bars/signal/pool/delay/materializer/dashboard/tick/factor 等），除 `runtime.py` 常驻显示端 `term.display`（V8/V9 冻结基础设施体，非 ST2 业务体）外无业务字面量 | 基本符合（备注见下） |
| M5 新增业务不改元统一体 | §A.5 meta diff=0 | 符合 |
| M6 三线分离 | 代码线 `meta/`、资源线 `resources/`、配置线 `config/`；配置只引用资源不内联实现 | 符合 |
| M10 模块开关零成本 | `test_module_switch.py` 通过；开关关闭即编译期消除、产物无该模块代码（`13b-switch-elimination.log`，与编译消除合计 30 passed） | 符合 |
| M11 纯组织容器编译期消除 | `test_compile_elimination.py` 通过；纯容器被消除、子体提升，行为等价 | 符合 |
| G1/G3/G7 三层结界、规则号、故意违规被拦 | 故意违规五文件 **117 passed**（`13-violation-pytest.log`）；`test_gate_operator_layer.py` 拒绝语法损坏/缺 factory/未知 fn；`cli.py check` 规则号输出 `rules=[]`、`problems=[]` | 符合 |
| T1 测试是统一体 | 测试套件跑在同一引擎/同一事件上（现有测试架构，本轮未另改） | 符合（既有架构） |
| T4 回放字节一致 / T5 定时序列一致 | `test_materializer.py`、`test_stage2_delay_feedback.py` 内 S8/SC6 断言在 478 passed 内 | 符合 |
| T6 删除检验 | §A.3 | 符合 |
| C1/C2 完成看六件事、看系统证据 | 产物存在、重生成哈希一致、测试通过、快照恢复、删除可跑均有测试/命令证据；未以 AI 声明为准 | 符合 |

**M3 备注**：`v2/meta/runtime.py` 内置常驻显示端体 `term.display`（V8/V9：显示终端是引擎输出端消费者，写一次不改）。它与 `meta.self` 同属常驻两体的基础设施装配，不是 ST2 六个业务统一体；是否计入「元统一体代码线无业务字面量」的严格口径，建议人类在收口时确认。本轮未发现 meta 代码内联 ST2 业务算子实现。

### A.8 门禁命令抽查记录

- `python3 v2/cli.py check` → **exit 0**（`04-cli-check.log`）：`ok=true`，`rules=[]`，`problems=[]`，`operator_layer: {ok: true, errors: [], checked: 14}`。
- `python3 v2/tools/loc.py` → **exit 0**（`03-loc.log`）：engine 332、meta 659（≤660）、seed 157（≤800）、formation 286（≤300）、body_form 104（≤200）、stub 27（≤100），全部 OK。

---

## B. 治理状态（锁与审批，独立成层）

### B.1 用锁校验（verify，只读）

**命令**：`python3 v2/tools/lock.py status` → **exit 1**（`01-lock-status.log`，末行 `LOCK_MISMATCH`）。

差异文件 7 个（均属七组冻结文件，**不含 `engine/`**）：

| 组 | 文件 | 锁登记 sha256（前 16） | 磁盘 sha256（前 16） |
|---|---|---|---|
| meta | `meta/assemble.py` | `5a04f3ce5c72790e` | `6810843a9952dbc1` |
| meta | `meta/canvas.py` | `9b7eca2007dced0a` | `e5cb2da0890670e1` |
| meta | `meta/meta_body.py` | `e65da6e83c133cf6` | `54472ebe83ab12b9` |
| formation | `seal/formation.py` | `19ecfc8b0f25b4a7` | `069722481b6f051e` |
| terminal | `terminal/server.py` | `5fb7d8a738e805fe` | `938b72bb17eef4f8` |
| terminal | `terminal/static/index.html` | `7fa3344e6b39808d` | `9fac866abc492e08` |
| terminal | `terminal/static/terminal.js` | `53942abffe610360` | `111d7f9b1eb569d6` |

**差异性质判定（按 §10 规则 6 写清三件事）**：
- exit 码：**1**；
- 差异文件：上述 7 个；
- 性质：**「磁盘已改而锁未重封」**（待封存 / 待复验状态），**不是**「锁已重封但改动无审批单」的治理拦截。依据：`v2/locks/seal.lock.json` 自身相对 HEAD 未变（`git diff --stat HEAD -- v2/locks/seal.lock.json` 为空），仍为 **2318 B / sha256 `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890`**，与交接基线一致；锁内登记的仍是旧哈希，磁盘已是新哈希。

按 `v2/spec.md` §10 规则 1：exit 1 证明「当前工作树未通过门禁 / 锁未同步」，**不证明有人在锁上造假，也不证明锁坏了**；规范要求的处理是查清差异、补齐审批与证据、重封或还原，而非改实现迁就锁。

### B.2 审批单与 approvers

**命令**：`python3 v2/tools/lock.py pending` → **exit 0**（`02-lock-pending.log`）。

- 待审批登记表（`PENDING-APPROVALS.json`）列出 3 项：`A-form-bit-order`、`B-ui-forced-visualization`、`C-module-switch-compile-elimination-syncviz`，状态均 `pending`。
- `v2/locks/decisions/` 下另有 `D-s9-backpressure`、`E-lock-tooling-t28-naming`、`F-restated-hashes-for-b-c-outside-files`、`G-terminal-server-carveout`、`H-stage2-current-consolidated` 五个审批单（JSON），磁盘上状态均 `pending`；未登记进 pending 注册表。
- **全部 8 个审批单 `approvers=[]`，`author=lead`**；无两名互异非作者人类审批人。本轮 reviewer 未自批、未伪造审批人、未代签。
- `DECISION-H-stage2-current-consolidated.json`：`status=pending`，`changed_files=60`，`sha256_after` 覆盖 60 个当前字节，`sha256_before` 为空；`approval_note` 明确「≥2 名非作者人类审批人；approvers 留空」；并注明 B/C/E/F 因内容演进已 stale、不建议批准。
- 本轮**未执行** `lock.py seal`（无任何写锁动作）。

### B.3 治理结论与后续（不越界宣布通过）

- 用锁校验 exit 1 是门禁事实：当前工作树冻结组 7 个文件磁盘字节 ≠ 锁登记字节，尚未合规封存。
- 治理闭环（人类执行）：由两名互异、非作者的人类审批人审批对应合并单（lead 建议 A + H；B/C/E/F 已 stale 不建议批准），随后执行 `python3 v2/tools/lock.py seal --decision A-form-bit-order --decision H-stage2-current-consolidated`；重封后必须重跑：`lock.py status`（期望 exit 0）、`lock.py pending`、全量 pytest、故意违规测试（§10 规则 5）。
- 在上述治理动作完成前，**阶段 2 维持「未验收 / 暂扣」**。此暂扣源于治理门禁未闭合，**不作为对 §A 已实测满足的实现条件的否定**；同理，也不得把「材料自洽 / 锁待封存」当作 ST2 设计通过。

---

## C. 本轮测量清单与路径

| 编号 | 命令 | exit | 日志（绝对路径前缀 `…/unifiedsystem/`） |
|---|---|---|---|
| 01 | `python3 v2/tools/lock.py status` | 1 | `v2/evidence/audit/reviewer-20261218-r2/01-lock-status.log` |
| 02 | `python3 v2/tools/lock.py pending` | 0 | `v2/evidence/audit/reviewer-20261218-r2/02-lock-pending.log` |
| 03 | `python3 v2/tools/loc.py` | 0 | `v2/evidence/audit/reviewer-20261218-r2/03-loc.log` |
| 04 | `python3 v2/cli.py check` | 0 | `v2/evidence/audit/reviewer-20261218-r2/04-cli-check.log` |
| 05 | `python3 v2/tools/t28_compare.py --json …/t28-report.json` | 0 | `v2/evidence/audit/reviewer-20261218-r2/05-t28-compare.log`、`t28-report.json` |
| 06 | 引擎零改动只读脚本（git diff/status + 锁登记 vs 磁盘） | 0 | `v2/evidence/audit/reviewer-20261218-r2/06-engine-zero-change.log` |
| 07 | `python3 v2/evidence/audit/s27-semantic-matrix.py` | 0 | `v2/evidence/audit/reviewer-20261218-r2/07-semantic-matrix.log` |
| 09 | lead `check_meta_generation.py` 复跑 | 0 | `v2/evidence/audit/reviewer-20261218-r2/09-meta-generation.log` |
| 09b | reviewer 探针 `probe_meta_generation.py` | 0 | `v2/evidence/audit/reviewer-20261218-r2/09b-reviewer-probe-meta.log` |
| 10 | lead `check_meta_diff_zero.py` 复跑 | 0 | `v2/evidence/audit/reviewer-20261218-r2/10-meta-diff-zero.log` |
| 10b | reviewer 独立 meta diff=0 重算 | 0 | `v2/evidence/audit/reviewer-20261218-r2/10b-meta-diff-zero-reviewer.log` |
| 11 | `python3 -m pytest v2/tests -q` | 0 | `v2/evidence/audit/reviewer-20261218-r2/11-pytest-full.log`（478 passed / 126.65s） |
| 12 | `pytest v2/tests/test_stage2_delete.py -q` | 0 | `v2/evidence/audit/reviewer-20261218-r2/12-delete-pytest.log`（13 passed） |
| 13a | `pytest v2/tests/test_backpressure_s9.py -q` | 0 | `v2/evidence/audit/reviewer-20261218-r2/13a-s9-tests.log`（13 passed） |
| 13b | `pytest test_module_switch.py test_compile_elimination.py -q` | 0 | `v2/evidence/audit/reviewer-20261218-r2/13b-switch-elimination.log`（30 passed） |
| 13 | 故意违规五文件套件 | 0 | `v2/evidence/audit/reviewer-20261218-r2/13-violation-pytest.log`（117 passed） |

## D. 未决 / 需人类裁决事项

1. T2-8「手写」半边口径：独立参考编码器复算字节是否等同规范要求的手写对照体；若坚持手写 L3/L4 对照体，与 A5/E3/P7/R2/R3 的禁止手写条款冲突，需规范层先裁决（§A.6）。
2. M3 口径：常驻显示端 `term.display` 计入基础设施装配还是业务字面量，收口时确认（§A.7 备注）。
3. 治理闭环：人类审批对应合并单 → 合规重封 → 重跑用锁校验与故意违规；在此之前阶段 2 维持未验收/暂扣（§B.3）。

## E. 审核披露

本轮仅新增本裁决文件与 `v2/evidence/audit/reviewer-20261218-r2/` 下的只读测量日志、探针脚本与 t28-report.json；未修改任何生产实现、`v2/locks/seal.lock.json`、审批 JSON、VERDICT-42/43/44、revpack-20261216 及历史证据；未执行 `lock.py seal`；未自批、未伪造审批人。
