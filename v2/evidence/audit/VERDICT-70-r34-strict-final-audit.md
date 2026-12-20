# VERDICT-70 · 统一体系统 v2 R34 严格二元独立审核

| 项 | 值 |
|---|---|
| 审核基准 HEAD | `2e1a371da4a6ed2ec35fe725ecae77c3479098ad`（post-tag docs/evidence 同步提交） |
| 代码候选 tag | `stable-candidate-r34` = `ea2645d05697a25c4f49913d95d44f8734e3a117` |
| 审核人 | fixed-reviewer-agent（AI，**非人类审批人**；不代签、不 seal、不伪造外部第三方） |
| 日期 | 2026-12-20 |
| 审核范围 | DECISION-M 7 文件自硬化（`v2/engine/{timer,envelope,bus,engine,snapshot}.py`、`v2/runtime/backpressure.py`、`v2/evolution.py`）+ 新增 `v2/tests/test_r34_self_hardening.py` + r34 hosted 证据与 stable-review 包同步；沿用 R32/R33 台账逐条复核 |
| **最终验收结论** | **不通过 / 不合格（严格二元，禁“有条件通过/证据级达成”）** |

> 本审核不采信主代理结论；全部门禁独立复跑，原始日志落盘 `v2/evidence/audit/reviewer-20261220-r34/raw/`。审核期间未修改实现/文档/锁/审批/历史 VERDICT/旧审核包，未代签、未 seal。

---

## 一、方法与边界

严格二元（通过/不通过）；不继承 R33 结论。独立核实：HEAD/tag 关系与 git status clean；`git diff --name-status f725b78..2e1a371` 改动范围；冻结层（`v2/engine` 之外的 `v2/core v2/meta v2/seal v2/terminal`）逐文件逐行核对是否被 DECISION-M 覆盖；DECISION-M 状态、双签互异非作者、approval_records、seal 字段与 7 文件 `sha256_after == 当前磁盘 == seal 锁`；全量 pytest、unittest、layers、first gate、lock 带基线/无基线、independence_check、ci R1–R7、verify_external_vectors、cli verify、bootstrap_probe、independent_oracle、t28、stage3、stage4；干净克隆 `env -i` 复跑 `reproduce.sh` 并规范化对照基线；实读 diff + 源码做边界 fail-closed/深拷贝/类型/账目守恒/绕过/回归/吞异常审查；逐项核验 hosted 9 文件+meta 与 stable-review 包自洽性。

证据不足/未执行/未独立复核即判不通过并写精确缺口、影响与复验条件。

---

## 二、HEAD / tag / 锁 / 审批核实

1. **HEAD/tag**：`git rev-parse HEAD = 2e1a371da4…79098ad`；tag `stable-candidate-r34` 指向 `ea2645d0569…3a117`；`git status --porcelain` 为空（clean）。
2. **diff 范围**：`git diff --name-status f725b78..2e1a371` 共 52 文件，落在 DECISION-M 7 实现文件 + 新测 + 测试/证据/文档/锁/DECISION-M/stable-review/r34 hosted 同步，无预期外类别。
3. **冻结层零改动**：`git diff f725b78..2e1a371 -- v2/core v2/meta v2/seal v2/terminal` = 0 行；`v2/engine` 仅 timer/envelope/bus/engine/snapshot 5 文件，均在 DECISION-M `changed_files` 内。seal.lock.json 全部 7 组条目与当前磁盘哈希全等（mismatch=[]，missing=[]）。
4. **审批**：DECISION-M `status=approved`；`author=lead`；`approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]`，**两名互异且均非作者**；`approval_records` 两条均 `approved`。
5. **哈希一致性**：
   - 7 文件 `sha256_before` 与 `f725b78` blob 全等；`sha256_after` 与当前磁盘全等；engine 5 文件 after 与 seal.lock.json 全等（独立脚本逐文件比对，OK=7/7）。
   - 基线锁 `v2/evidence/r24/base-lock-before-r24.json` sha256 `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890`；`PENDING-APPROVALS.json` items=[]（sha `3a42d346…8d937`）；seal.lock.json sha256 `c79c4b71bc909b554933667d7f7f6c3d8752f56c6a0a32c8c9c74a12db2958d5`（2793B）。
6. **无伪造/夹带**：diff 中无历史 VERDICT 改动、无旧审核包改动、无其他 DECISION 改动；second-oracle 期望、数值黄金、外部参照包本轮均未改动。

---

## 三、独立复跑实测结果

| 门禁 | 实测结果 | 原始日志 |
|---|---|---|
| 全量 pytest | **617 passed, 0 failed** in 179.77s（0:02:59），exit 0 | `raw/pytest-full.log` |
| 定向 R34 新测 | **9 passed** in 0.10s，exit 0 | `raw/targeted-r34.log` |
| unittest discover | **Ran 11 tests**, OK in 2.942s，exit 0 | `raw/unittest.log` |
| 五层分层 | L1 12 / L2 3 / L3 7 / L4 36 / L5 3，`unclassified=[]`，exit 0 | `raw/layers.log` |
| 先测后开发门禁 | `ok=true`，**checked=39**，`violations=[]`，exit 0 | `raw/first-gate.log` |
| 锁（带基线） | `LOCK_OK` exit 0；“结界校验通过：7 组结界文件与锁文件一致，且无待审批项” | `raw/lock-status.log` |
| 锁（无基线） | **fail-closed** exit 1（`env -u V2_BASELINE_LOCK`） | `raw/lock-no-baseline.log` |
| 独立性检查 | `ok=true`，decisions_checked=13，`issues=[]`，exit 0 | `raw/independence.log` |
| CI R1–R7 | R1–R7 全部 `true`，`ok=true`，exit 0 | `raw/ci-r1r7.log` |
| 外部参照向量 | `WAITING_EXTERNAL_INPUT`，`ok=false`，无占位外部向量，exit 0 | `raw/ext-vectors.log` |
| cli verify | `ok=true`，`mismatches=[]`，exit 0 | `raw/cli-verify.log` |
| 独立 oracle | `ok=true`，generated_count=15，`mutation_detected=true` | `raw/oracle.log` |
| T2-8 行为等价 | 13/13 matched/exact_state，`all_equivalent=true`；discrimination_self_test=true，spec_oracle_ok=true | `raw/t28.log` |
| Stage3 活部署 | templates_total=100，live_effect_observed=100，done_six=100，`legacy_factory_calls=0`，`all_done=true`，exit 0 | `raw/stage3.log` |
| Stage4 独立自举/回滚 | B3 n=20，L1/behavior 哈希全等，`rollback_ok=true`，`rollback_tree_identical=true`，`engine_participates=false`，`all_ok=true`，exit 0 | `raw/stage4.log` |
| 干净克隆复现 | 克隆 `/tmp/r34_clone_audit`，checkout `ea2645d`；`env -i` 先装钩子再跑 `reproduce.sh`：lock/unittest/layers/independence/ext/v10/pytest 全 rc=0；pytest **617 passed in 88.53s**；V10 30 轮 median 6.6819 / p95 7.1307 / max 7.341 ms，`all_under_limit`（25ms 门限未放宽），attempt 1，无瞬态回收记录 | `raw/reproduce-cleanclone.log`、`raw/reproduce-normalized.txt` |

**规范化复现对照**：干净克隆规范化输出 1645B，sha256 `188c4d1104cee438bff7f40f0953871dc037c4fb6c86f3382f7a689baafdb087`，与 `reproduce-expected.json` / `reproduce-baseline-normalized.txt` **全等**。复现记录未掩盖偶发项；本轮全量与干净克隆均无失败用例。

---

## 四、R34 自硬化实现深度审查（实读 diff + 源码，非只跑测试）

### 4.1 timer（`v2/engine/timer.py`）
- 校验 `body_id/kind` 非空字符串；`interval/end_time/now` 经 `_number` 拒绝布尔、非数值、NaN；`interval` 必须有限；`now` 必须有限。
- `end_time == -∞` 被拒，`+∞` 保留与原语义一致；`step(now)` 非法时钟 raise `ValueError`，不吞异常。
- 未发现绕过、计数被非法输入改动或既有合法语义放宽。

### 4.2 envelope（`v2/engine/envelope.py`）
- `kind/subject` 非空字符串；`ts` 有限数值非布尔；`payload/meta` 非 None 时必须为字典，并 `copy.deepcopy` 深隔离入参与回参。
- 非法类型在构造期拒绝；未共享内部可变引用。

### 4.3 bus（`v2/engine/bus.py`）
- 流 `name` 非空字符串；`capacity` 正整数非布尔；背压策略 ∈ 集合；`declare` 契约必须为字典。
- `push` 在 `self.sent += 1` **之前**拒绝非字典事件（含满队列分支，账目不变）；`subscribe` 校验 body_id 非空字符串且流已声明；`publish` 校验流名已声明后再投递。
- 未注册流/未注册订阅者 fail-closed。

### 4.4 engine（`v2/engine/engine.py`）
- `deliver` 以 `tuple(self.bus.subscribers(...))` 快照订阅表，投递批次不被热订阅表变更影响；未注册订阅者在计数/自增之前抛 `KeyError`。

### 4.5 snapshot（`v2/engine/snapshot.py`）
- `put`：`body_id/version` 非空字符串；`state_bytes` 为 `bytes/bytearray`，`raw=bytes(...)` 隔离 bytearray；`get` 返回 `bytes(data)` 拷贝。类型/bytes 隔离与回参拷贝均到位。

### 4.6 backpressure（`v2/runtime/backpressure.py`）
- `BackpressureStream.push` 入口拒绝非 dict 事件（满队列分支账目不变）；`declare` 校验 `capacity/pendingCapacity` 正整数非布尔、策略集合、契约字典。
- `restore_state` 全量校验：流集合与当前相等；必备字段存在；buffer/pending 为列表且元素为字典；队列长度不超容量/待处理容量；计数非负整数非布尔；**账目守恒 `pushed == sent + len(pending) + dropped`**；subscriptions 流名已声明、成员非空字符串且去重；delivered 计数；backpressure 计数非负整数。空订阅表精确恢复。
- 对照 `push/drain` 实际语义复核守恒恒等式成立（ok 路径 sent+1；满队 drop 路径 dropped+1；block 路径 pending+1；待处理满 dropped+1；drain 提升 pending−1/sent+1，恒等式不变）。

### 4.7 AuditChain.verify（`v2/evolution.py`）
- 二进制安全读取；非法 UTF-8、截断多字节、坏 JSON、非对象记录均记为 `problem` 并继续，返回 `ok=false`，**不崩溃**；哈希链 `prev_hash/hash/seq` 连续校验。空日志维持原行为。

### 4.8 审查结论
未发现：吞异常、静默回退、冻结层夹带、合法语义被放宽、second-oracle/数值黄金/外部参照包夹带改动。发现两项 **P3 非阻断**问题（见第八节 D1/D2），不构成 P0 阻断。

---

## 五、P0 逐项二元裁决

| P0 项 | 裁决 | 事实 |
|---|---|---|
| P0-1 R34 自硬化边界 fail-closed | **通过** | 7 文件实读 + 新测 9 passed + 全量 617 passed 0 failed；边界输入/损坏快照/损坏审计链 fail-closed，深拷贝/类型/账目守恒到位，无绕过/回归/吞异常。 |
| P0-2 锁/审批/seal 一致性 | **通过**（附 D1/D2 非阻断） | DECISION-M approved 双签互异非作者；7 文件 after==磁盘==seal；冻结层 0 改动；PENDING 0。 |
| P0-3 门禁/测试复跑 | **通过** | 全量/unittest/layers/first gate/lock/independence/ci/cli/oracle/t28/stage3/stage4 独立复跑全绿；无失败用例。 |
| P0-4 hosted 与 stable-review 证据自洽 | **通过** | r34 MANIFEST 11 文件、hosted meta 8 文件、stable-review MANIFEST/key_evidence、CANDIDATE-POINTER 哈希与磁盘全等；复现基线全等；zip 与散落日志一致；skipped=[]；无 continue-on-error/`|| true`/凭据泄露；签署区空白、signed=false。 |
| P0-5 外部独立性 / 人类终审 / 阶段四件 | **不通过** | G1/G2 外部独立性与身份冲突未闭环；REQ-01/11/13/15 fail；NC-01/02 open；STAGE-4 fail；稳定版人类终审未完成。内部自硬化不改变上述开放项。 |

---

## 六、台账汇总（R34 增量复核，沿用 R32/R33 逐条台账）

| 台账 | 总数 | 通过/关闭 | 未通过/开放 |
|---|---:|---:|---:|
| 需求 REQ | 17 | 13 | 4（REQ-01、REQ-11、REQ-13、REQ-15） |
| 约束 | 99 | 99 | 0 |
| 界面 H | 25 | 25 | 0 |
| 工作台 WB | 14 | 14 | 0 |
| 非规则项 NC | 13 | 11 | 2（NC-01、NC-02） |

约束 99、H1–H25、WB1–14 本轮复核维持通过；REQ/NC 开放项维持原口径，未软化。

---

## 七、维持开放项（如实保留，未软化）

1. **P2-e G1 外部性**：oracle 实现、第二 oracle 期望向量与数值黄金字面量均出自同一仓库、同一 AI 开发会话内代理；无外部第三方实现代码、无独立采集黄金数据集/人工参照。黄金向量为内部手算期望，外部独立性缺口不变。
2. **P2-e G2 身份冲突**：参照方/审批方分离已落 `independence_check.py` 机器规则（本轮 13 单 0 issues）与导师回避声明；完全独立判定仍待外部参照方/referee 入场。
3. **REQ-01**：活系统最终验收未在稳定版治理闭环下达成（稳定版人类终审未完成；P2-e G1/G2 缺口仍在；阶段四件封存未在稳定治理下完成）。
4. **REQ-11**：四入口/行为一致性缺外部独立对照。
5. **REQ-13 / STAGE-4**：阶段四件封存未在稳定治理下完成；内部 B1–B4/N=20/回滚/引擎不参与已达成，内部不等同外部独立语义复核。
6. **REQ-15**：交易域业务语义缺外部黄金场景。
7. **NC-01**：界面完整度 H1–H25 收口须经稳定版人类终审与设计规格残余 facet 复核，本轮不代为关闭。
8. **NC-02**：自由设计工作台 v2.0 WB1–14 完整验收须经稳定版人类终审，本轮不代为关闭。
9. **稳定版人类终审**：≥2 名互异、非作者人类签署未完成；AI/代理不得代签。

---

## 八、非阻断缺陷（P3，定位 + 命令证据）

### D1 · DECISION-M 审批自述决策文件指纹与提交文件不符（治理痕迹/文档）
- **位置**：`v2/locks/decisions/DECISION-M-r34-self-hardening.json` 第 46 行 `approval_note`。
- **证据**：note 自述决策文件 sha256 `980612ecff010a0777ae27ac935477c0d01d8ac177bb5959e4227ab76269b06e`；提交内决策文件实际 sha256 `a58ab59f8ad2f597b8841cd2ff0a81c64b5e981a91226b0d2485349ef27e2428`（stable-review MANIFEST key_evidence 记录值与磁盘一致）。`git rev-list --all` 遍历历史 blob，`980612ec…` 未出现；raw / 排序缩进 / 紧凑 / 去字段等序列化变体均不匹配。
- **影响与定性**：**不构成锁绕过或代码缺陷**——`_decision_problems` 校验审批人互异/非作者/status；7 文件 after 哈希与磁盘、seal 全等；双签记录齐备。属审批自述指纹留档不一致，建议补正决策文件自述哈希或按重签规则留档。
- **复验条件**：补正后决策文件 sha256 与 note 自述、MANIFEST key_evidence 三者一致，并重跑 `lock.py verify` LOCK_OK。

### D2 · `restore_state` 未校验 backpressure 字典键归属已声明流（残余加固）
- **位置**：`v2/runtime/backpressure.py` 第 195–198 行（`raw_bp = state.get("backpressure", {})` → `bp = {str(k): self._count(v, ...)}`）。
- **证据**：仅校验 backpressure 字典值为非负整数，未校验键是否属于已声明流；损坏/恶意快照注入未知 backpressure 键会被容忍。
- **影响与定性**：不影响合法账目守恒、快照恢复与既有行为；属可选加固，**非 P0 阻断**。是否实体化须待导师授权 + 零变化回归 + 对应 DECISION/seal，本轮不代为关闭。

---

## 九、hosted 与 stable-review 自洽核实

- **r34 hosted**：9 文件（8 证据 + `hosted-evidence-meta.json`）sha256/bytes 与 meta、`v2/evidence/r34/MANIFEST.json` 全等（mismatch=[]）。CI run `50560490030`（head `ea2645d`，push/main，completed/success，job verify 8/8 success）；v2-seal run `50560490015`（同 head，push/main，completed/success，job seal 16/16 success）。
- **seal 日志复核**：617 passed in 79.63s；Ran 11 OK；layers L1 12/…/L5 3 unclassified=[]；checked 39 violations=[]；R1–R7 true；stage3 100/100；stage4 B3_n=20 rollback_ok all_ok。
- **zip 一致性**：CI zip 主条目 `0_verify.txt` 13721B = 散落 `CI-job-156009699864.log` 13721B（sha `1cbead6e…`）；seal zip 主条目 `0_seal.txt` 62747B = 散落 `v2-seal-job-156009699741.log` 62747B（sha `f4882b90…`）。
- **凭据/绕过扫描**：无 `ghp_`/`github_pat_`/`PRIVATE KEY`/`Authorization: Bearer`；无 `continue-on-error`/`|| true`/`set +e`。
- **tag 边界**：tag 推送 v2-seal `50560723738` 在 new-tag zero-base 上 fail-closed 属预期（CI tag push `50560723684` success）；meta/README 如实记明，未冒充候选 main run；tag 不打到托管 CI。
- **签署区**：`MANIFEST.json` status=DRAFT、signed=false；`STABLE-HUMAN-REVIEW-PACKET.md` DRAFT·等待人类签署；`HUMAN-SIGN-OFF-TEMPLATE.md` 空白；无预填姓名/结论，无代签/预签。
- **stable-review 指针**：`CANDIDATE-POINTER.json` 的 `seal_lock_sha256`/`manifest_sha256`/`reproduce_expected_sha256` 与实测一致；`reproduce-expected.json` 基线 1645B / sha `188c4d11…` 与 `reproduce-baseline-normalized.txt` 一致。

---

## 十、局限与未执行项

1. 仅核验本地下载件，未联网回拉服务端 run 结论；post-tag 文档/证据提交 `2e1a371` 本身未在托管 CI/v2-seal 重跑。
2. 本轮未重跑 45 步浏览器 E2E 两遍确定性（沿用 R32 提交件只读证据）。
3. 外部独立参照与人类终审不在本轮可执行范围；相关开放项维持不通过。
4. 托管候选 head 为 `ea2645d`；r34 文档/证据同步提交 `2e1a371` 未在托管复跑（记为局限，不构成当前阻断）。
5. **并发工作树漂移（范围边界）**：审核基准为 committed HEAD `2e1a371` / tag `ea2645d`，`raw/` 门禁日志与代码审查均对该基线。审核会话期间工作树出现 3 个**未提交、未纳入基线**的并发改动（非本审核人产出，未独立复验、未审批、未 seal）：`v2/runtime/backpressure.py`（增加 backpressure 键归属校验，对应 D2）、`v2/tests/test_r34_self_hardening.py`（9→10 用例，未由本审核人复跑）、`v2/locks/decisions/DECISION-N-r34-backpressure-snapshot-keys.json`（`status=pending`、`approvers=[]`，尚未双签）。上述改动**不构成本裁决通过依据**；D1/D2 在 reviewed baseline 上仍记为非阻断残余。DECISION-N 须经独立复核、双签、seal 与全量复跑后，方可将对应残余关闭。

---

## 附：交付物

审核包目录：`v2/evidence/audit/reviewer-20261220-r34/`（`verdict.json`、`progress.json`、`stage-ledger.json`、`requirements-ledger.json`、`constraints-ledger.json`、`hwb-ledger.json`、`nc-ledger.json`、`audit-pack.html`、`MANIFEST-r34.json`、`raw/` 原始日志与脚本）。裁决书：`v2/evidence/audit/VERDICT-70-r34-strict-final-audit.md`。各文件 sha256/bytes 见 `MANIFEST-r34.json`。
