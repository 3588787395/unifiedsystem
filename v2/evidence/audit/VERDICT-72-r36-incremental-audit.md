# VERDICT-72 · 统一体系统 v2 R36 微增量严格二元独立审核

| 项 | 值 |
|---|---|
| 审核基准 HEAD | `767ad53e029c4b302a95e660d0ac7212db5935e3`（post-tag docs/evidence 同步提交） |
| 代码候选 tag | `stable-candidate-r36` = `4109f731b0d1b845a527807ab3a9b7c8b16680ec` |
| 审核人 | fixed-reviewer-agent（AI，**非人类审批人**；不代签、不 seal、不伪造外部第三方） |
| 日期 | 2026-12-20 |
| 审核范围 | DECISION-O 双签 approved：`v2/engine/engine.py` `_decode_body_snapshots` 全量解码后再提交 body.state；`v2/runtime/backpressure.py` `BackpressureEngine.restore` 先解码全部 body 与总线快照、经 `bus.restore_state` 全量校验后提交 body.state；`test_r34_self_hardening.py` 10→12；r36 hosted 证据与 stable-review 包同步；沿用 R32–R35 台账逐条复核 |
| **最终验收结论** | **不通过 / 不合格（严格二元，禁“有条件通过/证据级达成”）** |

> 本审核不采信主代理结论；全部门禁独立复跑，原始日志落盘 `v2/evidence/audit/reviewer-20261220-r36/raw/`。审核期间未修改实现/文档/锁/审批/历史 VERDICT/旧审核包（R35 审核包与 VERDICT-71 只读未改，sha 复核一致），未代签、未 seal。

---

## 一、方法与边界

严格二元（通过/不通过）；不继承 VERDICT-71 结论。独立核实：HEAD/tag 关系与 git status clean；`git diff --name-status 53b3e57..767ad53` 及分提交 `ab9971d..4109f73..767ad53` 改动范围；冻结层（`v2/core v2/meta v2/seal v2/terminal`）逐文件核对是否被 DECISION-O 覆盖；DECISION-O 状态、双签互异非作者、approval_records basis、before/after 哈希与磁盘一致性；全量 pytest、定向 test_r34、independence_policy、unittest、layers、first gate、lock 带基线/无基线、independence_check、ci R1–R7、verify_external_vectors、cli verify、bootstrap、independent_oracle、t28、stage3、stage4；干净克隆 `4109f73` `env -i` 复跑 `reproduce.sh` 并规范化对照基线；实读源码 + 自建探针核验原子性（Engine 后序损坏/缺快照不部分覆盖前序 body；BackpressureEngine 坏总线/未知键不污染 body/bus；合法恢复正确）；逐项核验 r36 hosted 与 stable-review 自洽性。

证据不足/未执行/未独立复核即判不通过并写精确缺口、影响与复验条件。

---

## 二、HEAD / tag / 锁 / 审批核实

1. **HEAD/tag**：`git rev-parse HEAD = 767ad53e…33332`；tag `stable-candidate-r36` 指向 `4109f731…680ec`；`git status` 除审核产物外 clean。
2. **diff 范围**：`git diff --name-status 53b3e57..767ad53`：R35 审核包随 `2080cec` 入历史；R36 增量为 DECISION-O 新单、`engine/engine.py` 与 `runtime/backpressure.py` 原子恢复补正、`test_r34_self_hardening.py` 10→12、`test_independence_policy.py` 期望 15/7、`test_r33_delivery_packets.py` 期望 620、`test-first-manifest` 哈希留档、r36 hosted/MANIFEST/README/independence-check、stable-review 同步文档/哈希与证据集合。无预期外类别。
3. **冻结层零改动**：`git diff 53b3e57..767ad53 -- v2/core v2/meta v2/seal v2/terminal` = 0 行；`v2/engine` 仅 `engine.py`，与 `backpressure.py` 同列 DECISION-O `changed_files`。seal.lock.json 28 条目与当前磁盘哈希全等（mismatch=[]）。
4. **无伪造/夹带**：diff 中无历史 VERDICT 改动、无旧审核包改动、无其他 DECISION 改动；second-oracle 期望、数值黄金、外部参照包本轮均未改动。
5. **审批（DECISION-O）**：`status=approved`；`author=lead`；`approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]`，**两名互异且均非作者**；`approval_records` 两条均 `approved`，basis 含原子性核验与 D2 未知键覆盖。
6. **哈希一致性（独立脚本逐文件比对）**：
   - engine.py `sha256_before e003297a…63f4c` == HEAD `53b3e57` blob；`sha256_after 56eb4672…7762ea` == 当前磁盘 == seal.lock；
   - backpressure.py `sha256_before defa9c0d…256e` == HEAD blob；`sha256_after 2cf630b3…2bec3` == 当前磁盘；
   - 决策文件自身 sha256 `5e83df93b48aecfb9c4116b27b59bf2825e4bbb6848e16ac7bf452ff44fea341`（4459B）；草案 sha `372c0c2f…96cc`。
7. **seal 锁**：seal.lock.json sha256 `2196be879e700fa48fd0e78e4ee0fc7f30e7758112a726483fa45a44b1eef903`（2793B）；`PENDING-APPROVALS.json` items=0（sha `3a42d346…8d937`）；基线锁 `v2/evidence/r24/base-lock-before-r24.json` sha `6c42de22…ac22890`。

---

## 三、独立复跑实测结果

| 门禁 | 实测结果 | 原始日志 |
|---|---|---|
| 全量 pytest | **620 passed, 0 failed** in 191.58s（0:03:11），exit 0 | `raw/pytest-full.log` |
| 定向 R36 新测 | **12 passed** in 0.23s，exit 0 | `raw/targeted-r34.log` |
| 独立性策略测试 | **2 passed** in 0.12s，exit 0 | `raw/independence-policy.log` |
| unittest discover | **Ran 11 tests**, OK in 3.727s，exit 0 | `raw/unittest.log` |
| 五层分层 | L1 12 / L2 3 / L3 7 / L4 36 / L5 3，`unclassified=[]`，exit 0 | `raw/layers.log` |
| 先测后开发门禁 | `ok=true`，**checked=39**，`violations=[]`，exit 0 | `raw/first-gate.log` |
| 锁（带基线） | `LOCK_OK` exit 0；“结界校验通过：7 组结界文件与锁文件一致，且无待审批项” | `raw/lock-status.log` |
| 锁（无基线） | **fail-closed** exit 1（`env -u V2_BASELINE_LOCK`） | `raw/lock-no-baseline.log` |
| 独立性检查 | `ok=true`，decisions_checked=15，approved_checked=7，`issues=[]`，exit 0 | `raw/independence.log` |
| CI R1–R7 | R1–R7 全部 `true`，`ok=true`，exit 0 | `raw/ci-r1r7.log` |
| 外部参照向量 | `WAITING_EXTERNAL_INPUT`，`ok=false`，无占位外部向量，exit 0 | `raw/ext-vectors.log` |
| cli verify | `ok=true`，`mismatches=[]`，exit 0 | `raw/cli-verify.log` |
| 独立 oracle | `ok=true`，generated_count=15，`mutation_detected=true` | `raw/oracle.log` |
| T2-8 行为等价 | 13/13 matched/exact_state，`all_equivalent=true`；discrimination_self_test=true，spec_oracle_ok=true | `raw/t28.log` |
| Stage3 活部署 | templates_total=100，live_effect_observed=100，`legacy_factory_calls=0`，`all_done=true`，exit 0 | `raw/stage3.log` |
| Stage4 独立自举/回滚 | B3 n=20，L1/behavior 哈希全等，`rollback_ok=true`，`rollback_tree_identical=true`，`engine_participates=false`，`all_ok=true`，exit 0 | `raw/stage4.log` |
| 干净克隆复现 | 克隆 `/tmp/r36_clone_audit`，checkout `4109f73`；`env -i` 先装钩子再跑 `reproduce.sh`：lock/unittest/layers/independence/ext/v10/pytest 全 rc=0；pytest **620 passed in 88.61s**；V10 30 轮 median 7.147 / p95 8.0319 / max 8.942 ms，`all_under_limit`（25ms 门限未放宽），attempt 1，无瞬态回收记录 | `raw/reproduce-cleanclone.log`、`raw/reproduce-normalized.txt` |

**规范化复现对照**：干净克隆规范化输出 1645B，sha256 `6b13753f121fdd33f5a8ca9e0405d279eb865f42a36f647200cc737b2b108800`，与 `reproduce-expected.json` / `reproduce-baseline-normalized.txt` **逐字节全等**。复现记录未掩盖偶发项；本轮全量与干净克隆均无失败用例、无 flake。

---

## 四、R36 原子恢复实现深度审查（实读 diff + 独立探针，非只跑测试）

### 4.1 Engine（`v2/engine/engine.py`）
- 新增 `_decode_body_snapshots`：遍历 `self.bodies` 逐一 `self.snapshots.get(body_id)`（缺快照抛 `KeyError`），`raw.decode("utf-8")` 后 `json.loads`；`UnicodeDecodeError`/`json.JSONDecodeError` 统一转带 `body_id` 的 `ValueError`（`raise ... from exc`，不吞异常）。
- `restore` 改为：先 `planned = self._decode_body_snapshots()` 完成**全部**解码，成功后才在第二循环写 `body.state`；任一 body 解码失败，前序 body 状态不被覆盖。
- 快照存取沿用 R34 加固：hash 校验失败抛 `ValueError`；回参 `bytes(data)` 拷贝隔离。

### 4.2 BackpressureEngine（`v2/runtime/backpressure.py`）
- `restore`：先 `planned = self._decode_body_snapshots()`（全部 body 解码）；若总线快照存在，解码总线快照（异常转 `ValueError("总线快照解码失败")`），再 `self.bus.restore_state(bus_state)`——其内部在任何流/订阅/账目写入前完成全量校验（R35 DECISION-N 已加固 backpressure 键归属）；全部通过后才循环提交 `body.state`。
- 损坏总线快照、坏 JSON、合法 JSON 但含未知 backpressure 键，均失败且不部分覆盖 body、不修改总线。

### 4.3 独立探针（`raw/probe_r36.py`，独立于仓库提交测试）
- 坏 UTF-8（`b"\xff\xfe"`）、坏 JSON（`b"{not-json"`）：Engine 抛 `ValueError`，前序 body 不变；缺快照抛 `KeyError`，前序 body 不变。
- 坏总线快照 / 未知 backpressure 键：BackpressureEngine 抛 `ValueError`/`KeyError`，body 状态与总线 `snapshot_state` 均不变。
- 合法 roundtrip：恢复状态与源快照全等。探针输出 `PROBE_R36_PASS`，`probe_rc=0`（`raw/probe-d2.log`）。

### 4.4 审查结论
仅原子恢复相关语义改动；未发现放宽既有合法语义、回归、吞异常、静默回退、绕过或冻结层夹带。second-oracle/数值黄金/外部参照包无夹带改动。

---

## 五、P0 逐项二元裁决

| P0 项 | 裁决 | 事实 |
|---|---|---|
| P0-1 DECISION-O 原子恢复补正实现 | **通过**（已关闭） | 全量解码/校验在任何 body.state 提交之前；探针确认后序损坏/缺快照/坏总线/未知键失败均不部分覆盖；省略键旧快照兼容；新测 12 passed + 全量 620 passed 0 failed；无放宽/回归/吞异常。 |
| P0-2 锁/审批/seal 一致性 | **通过**（已关闭） | DECISION-O approved 双签互异非作者；两文件 before==blob、after==磁盘==seal；冻结层 0 改动；PENDING 0。 |
| P0-3 门禁/测试复跑 | **通过** | 全量/unittest/layers/first gate/lock/independence/ci/cli/oracle/t28/stage3/stage4 独立复跑全绿；干净克隆复现与基线全等；无失败用例。 |
| P0-4 hosted 与 stable-review 证据自洽 | **通过**（已关闭） | r36 MANIFEST 11 文件、hosted meta 条目、SR MANIFEST files/key_evidence、CANDIDATE-POINTER 哈希与磁盘全等；复现基线全等；zip 与散落日志一致；skipped=[]；无 continue-on-error/`|| true`/凭据泄露；50571015184 失败如实留档；签署区空白、signed=false。 |
| P0-5 外部独立性 / 人类终审 / 阶段四件 | **不通过**（开放） | G1/G2 外部独立性与身份冲突未闭环；REQ-01/11/13/15 fail；NC-01/02 open；STAGE-4 fail；稳定版人类终审未完成。R36 补正为内部健壮性加固，不改变上述外部/人类开放项。 |

---

## 六、台账汇总（R36 增量复核，沿用 R32–R35 逐条台账）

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
2. **P2-e G2 身份冲突**：参照方/审批方分离已落 `independence_check.py` 机器规则（本轮 15 单 0 issues）与导师回避声明；完全独立判定仍待外部参照方/referee 入场。
3. **REQ-01**：活系统最终验收未在稳定版治理闭环下达成（稳定版人类终审未完成；P2-e G1/G2 缺口仍在；阶段四件封存未在稳定治理下完成）。
4. **REQ-11**：四入口/行为一致性缺外部独立对照。
5. **REQ-13 / STAGE-4**：阶段四件封存未在稳定治理下完成；内部 B1–B4/N=20/回滚/引擎不参与已达成，内部不等同外部独立语义复核。
6. **REQ-15**：交易域业务语义缺外部黄金场景。
7. **NC-01**：界面完整度 H1–H25 收口须经稳定版人类终审与设计规格残余 facet 复核，本轮不代为关闭。
8. **NC-02**：自由设计工作台 v2.0 WB1–14 完整验收须经稳定版人类终审，本轮不代为关闭。
9. **稳定版人类终审**：≥2 名互异、非作者人类签署未完成；AI/代理不得代签。

---

## 八、非阻断缺陷（P3，定位 + 命令证据）

### D3 · 稳定评审包正文候选提交标签滞后（治理痕迹/文档，非阻断）
- **位置**：`v2/evidence/stable-review/STABLE-HUMAN-REVIEW-PACKET.md` 第 5、71 行。
- **证据**：packet 正文将候选标签提交记为 `ab9971d`；实测 `git rev-parse stable-candidate-r36` = `4109f731b0d1b845a527807ab3a9b7c8b16680ec`。r36 `MANIFEST.json`/`hosted-evidence-meta.json`/`CANDIDATE-POINTER.json`/`reproduce-expected.json` 均为 `4109f73` 且哈希自洽，仅 packet 正文候选提交标签滞后。
- **影响与定性**：**不构成锁绕过或代码缺陷**——审批人互异/非作者/status、两文件 after 哈希与磁盘/seal 全等、双签记录齐备；属文档正文候选提交留档不一致。
- **复验条件**：人类终审前将 packet 候选提交标签同步为 `4109f73`，复核 packet 与 MANIFEST key_evidence 哈希一致，并由人类独立复跑 `reproduce.sh`。

---

## 九、hosted 与 stable-review 自洽核实

- **r36 hosted**：11 文件 sha256/bytes 与 meta、`v2/evidence/r36/MANIFEST.json` 全等（mismatch=[]）。CI run `50571429570`（head `4109f73`，push/main，completed/success，job verify 8/8 success）；v2-seal run `50571429561`（同 head，push/main，completed/success，job seal 16/16 success）。
- **seal 日志复核**：620 passed in 76.90s；Ran 11 OK；layers L1 12/…/L5 3 unclassified=[]；checked 39 violations=[]；R1–R7 true；stage3 100/100 legacy 0；stage4 B3_n=20 rollback_ok/all_ok/engine_participates=false。
- **zip 一致性**：CI zip 主条目 `0_verify.txt` 13728B = 散落 CI 日志（sha `ea189de9…`）；seal zip 主条目 `0_seal.txt` 63037B = 散落 seal 日志（zip 字节 10982 / 34614 量级）。
- **中途失败留档**：`ab9971d` 的 main v2-seal `50571015184` 因 stable-review MANIFEST seal 哈希尚未同步失败；已由同步提交 `4109f73` 修复并成为最终候选；meta/README/earlier_failed_runs 如实记明，未冒充绿证。tag 推送 CI `50571432395` success、tag v2-seal `50571432379` success（base ab9971d 同 seal 基线，无零基线差量）。
- **凭据/绕过扫描**：无 `ghp_`/`github_pat_`/`PRIVATE KEY`/`Authorization: Bearer`；无 `continue-on-error`/`|| true`/`set +e`。
- **签署区**：`MANIFEST.json` status=DRAFT、signed=false；`STABLE-HUMAN-REVIEW-PACKET.md` DRAFT·未签署；`HUMAN-SIGN-OFF-TEMPLATE.md` 空白；签署表两行空白、无预填姓名/结论，无代签/预签。
- **stable-review 指针**：`CANDIDATE-POINTER.json` 的 `seal_lock_sha256`/`manifest_sha256`/`reproduce_expected_sha256` 与实测一致；`reproduce-expected.json` 基线 1645B / sha `6b13753f…0800` 与 `reproduce-baseline-normalized.txt` 一致；invariants 620 passed/11 unittest/layers/independence 15/V10 30 轮 attempt 1 在 25ms 限内。

---

## 十、局限与未执行项

1. 仅核验本地下载件，未联网回拉服务端 run 结论；post-tag 文档/证据提交 `767ad53` 本身未在托管 CI/v2-seal 重跑。
2. 本轮未重跑 45 步浏览器 E2E 两遍确定性（沿用 R32 提交件只读证据）。
3. 外部独立参照与人类终审不在本轮可执行范围；相关开放项维持不通过。
4. 托管候选 head 为 `4109f73`；r36 文档/证据同步提交 `767ad53` 未在托管复跑（记为局限，不构成当前阻断）。
5. 门禁运行对工作树证据可能产生回写（independence-check、stage3/stage4/ui-e2e 证据目录）；本轮只读取证，未改实现/锁/审批；旧 R35 审核包与 VERDICT-71 经 `git diff 767ad53 --` 复核为空，只读未改。

---

## 附：交付物

审核包目录：`v2/evidence/audit/reviewer-20261220-r36/`（`verdict.json`、`progress.json`、`stage-ledger.json`、`requirements-ledger.json`、`constraints-ledger.json`、`hwb-ledger.json`、`nc-ledger.json`、`audit-pack.html`、`MANIFEST-r36.json`、`raw/` 原始日志与脚本）。裁决书：`v2/evidence/audit/VERDICT-72-r36-incremental-audit.md`。各文件 sha256/bytes 见 `MANIFEST-r36.json`。
