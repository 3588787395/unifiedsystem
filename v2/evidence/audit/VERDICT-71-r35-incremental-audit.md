# VERDICT-71 · 统一体系统 v2 R35 微增量严格二元独立审核

| 项 | 值 |
|---|---|
| 审核基准 HEAD | `9654dfd6ce36b964d809018f1fbfaa521f533332`（post-tag docs/evidence 同步提交） |
| 代码候选 tag | `stable-candidate-r35` = `53b3e571d8c8396f902dcbd903d6b858347d5086` |
| 审核人 | fixed-reviewer-agent（AI，**非人类审批人**；不代签、不 seal、不伪造外部第三方） |
| 日期 | 2026-12-20 |
| 审核范围 | DECISION-N 双签 approved：`v2/runtime/backpressure.py` `restore_state` 校验 backpressure 键归属已声明流（D2 补正）；D1 勘误经 approval_records 双签确认；新增 `v2/tests/test_r34_self_hardening.py` 第 10 用例；r35 hosted 证据与 stable-review 包同步；沿用 R32/R33/R34 台账逐条复核 |
| **最终验收结论** | **不通过 / 不合格（严格二元，禁“有条件通过/证据级达成”）** |

> 本审核不采信主代理结论；全部门禁独立复跑，原始日志落盘 `v2/evidence/audit/reviewer-20261220-r35/raw/`。审核期间未修改实现/文档/锁/审批/历史 VERDICT/旧审核包（R34 审核包与 VERDICT-70 只读未改，sha 复核一致），未代签、未 seal。

---

## 一、方法与边界

严格二元（通过/不通过）；不继承 VERDICT-70 结论。独立核实：HEAD/tag 关系与 git status clean；`git diff --name-status 2e1a371..9654dfd` 改动范围；冻结层（`v2/engine v2/core v2/meta v2/seal v2/terminal`）逐文件核对是否被 DECISION-N 覆盖；DECISION-N 状态、双签互异非作者、approval_records basis（含 D1 勘误确认与 D2 验证）、before/after 哈希与磁盘一致性；全量 pytest、定向 test_r34、independence_policy、unittest、layers、first gate、lock 带基线/无基线、independence_check、ci R1–R7、verify_external_vectors、cli verify、bootstrap、independent_oracle、t28、stage3、stage4；干净克隆 `53b3e57` `env -i` 复跑 `reproduce.sh` 并规范化对照基线；实读源码 + 自建探针核验 backpressure 键归属校验的位置（在任何状态写入之前）、原子性、旧快照省略键兼容；逐项核验 r35 hosted 与 stable-review 自洽性。

证据不足/未执行/未独立复核即判不通过并写精确缺口、影响与复验条件。

---

## 二、HEAD / tag / 锁 / 审批核实

1. **HEAD/tag**：`git rev-parse HEAD = 9654dfd6…33332`；tag `stable-candidate-r35` 指向 `53b3e571…5086`；`git status --porcelain` 为空（clean）。
2. **diff 范围**：`git diff --name-status 2e1a371..9654dfd` 共 85 项，其中 R34 审核包随 `99cc6e6` 入历史；R35 增量为 DECISION-N 新单、`runtime/backpressure.py` D2 补正、`test_r34_self_hardening.py` 9→10、`test_independence_policy.py` 期望 14/6、r35 hosted/MANIFEST/README/independence-check、stable-review 同步文档/哈希与证据集合（layers/static/ci/ui-e2e/test-first 等）。无预期外类别。
3. **冻结层零改动**：`git diff 2e1a371..9654dfd -- v2/core v2/meta v2/seal v2/terminal` = 0 行；`v2/engine` 0 改动。R35 唯一实现改动为 `v2/runtime/backpressure.py`，在 DECISION-N `changed_files` 内。
4. **无伪造/夹带**：diff 中无历史 VERDICT 改动、无旧审核包改动、无其他 DECISION 改动；second-oracle 期望、数值黄金、外部参照包字节未变。
5. **审批（DECISION-N）**：`status=approved`；`author=lead`；`approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]`，**两名互异且均非作者**；`approval_records` 两条均 `approved`，basis 含 D2 验证与 D1 勘误确认。
6. **哈希一致性（独立脚本逐文件比对）**：
   - `sha256_before a4ffa2bac2e311f6e50e3168d9c411b5108d023a21c7283f20e702d51c298670` == HEAD `2e1a371` 的 backpressure.py blob；
   - `sha256_after defa9c0d05c658c346830245604995b5d3ff134282959285931f6e4d30b4256e` == 当前磁盘；
   - 决策文件自身 sha256 `4f88b9badb62808b3a046dd734b352e40dc7cf4d9abad2b8cbdf3cdcddf9a6c7`（4660B）；草案 sha `f5c5be7cd9acacc77c6c817d24963b7a6495975119ce54af7567a4f59dc374bb`。
7. **seal 锁**：seal.lock.json 七组条目与磁盘全等；runtime/backpressure.py 不在 seal 七组内，故 seal.lock 本轮无 diff，sha 仍为 `c79c4b71bc909b554933667d7f7f6c3d8752f56c6a0a32c8c9c74a12db2958d5`（2793B）；`PENDING-APPROVALS.json` items=0（sha `3a42d346…8d937`）。基线锁 `v2/evidence/r24/base-lock-before-r24.json` sha `6c42de22…ac22890`。

---

## 三、独立复跑实测结果

| 门禁 | 实测结果 | 原始日志 |
|---|---|---|
| 全量 pytest | **618 passed, 0 failed** in 202.54s（0:03:22），exit 0 | `raw/pytest-full.log` |
| 定向 R34 新测 | **10 passed** in 0.13s，exit 0 | `raw/targeted-r34.log` |
| 独立性策略测试 | **2 passed**，exit 0 | `raw/independence-policy.log` |
| unittest discover | **Ran 11 tests**, OK in 3.058s，exit 0 | `raw/unittest.log` |
| 五层分层 | L1 12 / L2 3 / L3 7 / L4 36 / L5 3，`unclassified=[]`，exit 0 | `raw/layers.log` |
| 先测后开发门禁 | `ok=true`，**checked=39**，`violations=[]`，exit 0 | `raw/first-gate.log` |
| 锁（带基线） | `LOCK_OK` exit 0；“结界校验通过：7 组结界文件与锁文件一致，且无待审批项” | `raw/lock-status.log` |
| 锁（无基线） | **fail-closed** exit 1（`env -u V2_BASELINE_LOCK`） | `raw/lock-no-baseline.log` |
| 独立性检查 | `ok=true`，decisions_checked=14，`issues=[]`，exit 0（r35 independence-check.json 14/6/0） | `raw/independence.log` |
| CI R1–R7 | R1–R7 全部 `true`，`ok=true`，exit 0 | `raw/ci-r1r7.log` |
| 外部参照向量 | `WAITING_EXTERNAL_INPUT`，`ok=false`，无占位外部向量，exit 0 | `raw/ext-vectors.log` |
| cli verify | `ok=true`，`mismatches=[]`，exit 0 | `raw/cli-verify.log` |
| 独立 oracle | `ok=true`，generated_count=15，`mutation_detected=true` | `raw/oracle.log` |
| T2-8 行为等价 | 13/13 matched/exact_state，`all_equivalent=true`；discrimination_self_test=true，spec_oracle_ok=true | `raw/t28.log` |
| Stage3 活部署 | templates_total=100，live_effect_observed=100，done_six=100，`legacy_factory_calls=0`，`all_done=true`，exit 0 | `raw/stage3.log` |
| Stage4 独立自举/回滚 | B3 n=20，L1/behavior 哈希全等，`rollback_ok=true`，`rollback_tree_identical=true`，`engine_participates=false`，`all_ok=true`，exit 0 | `raw/stage4.log` |
| 干净克隆复现 | 克隆 `/tmp/r35_clone_audit`，checkout `53b3e57`；`env -i` 先装钩子再跑 `reproduce.sh`：lock/unittest/layers/independence/ext/v10/pytest 全 rc=0；pytest **618 passed in 90.07s**；V10 30 轮 median 7.1644 / p95 7.436 / max 7.8708 ms，`all_under_limit`（25ms 门限未放宽），attempt 1，无瞬态回收记录 | `raw/reproduce-cleanclone.log`、`raw/reproduce-normalized.txt` |

**规范化复现对照**：干净克隆规范化输出 1645B，sha256 `3d23513860ae1f28c03ce29b121546672e6b2cd3a3056c27a2a471a84b046b91`，与 `reproduce-expected.json` / `reproduce-baseline-normalized.txt` **逐字节全等**。复现记录未掩盖偶发项；本轮全量与干净克隆均无失败用例、无 flake。

---

## 四、D2 修复深度审查（实读源码 + 独立探针，非只跑测试）

### 4.1 校验位置与原子性（`v2/runtime/backpressure.py` `restore_state`，155–209 行）
- 校验顺序：state dict → streams 集合与当前相等 → planned 行（字段/列表/元素字典/队列越界/计数非负/账目守恒 `pushed == sent + len(pending) + dropped`）→ subscriptions → delivered → **backpressure 键校验（198–202 行：键必须为 `str` 且属于 `self.streams`，否则抛 `ValueError`）**。
- 全部校验在 **203 行起的状态写入循环之前**；拒绝路径不写入任何流/订阅/账目，目标 `snapshot_state` 不被污染。旧快照省略 backpressure 键时兼容（`state.get("backpressure", {})`）。

### 4.2 独立探针（`raw/probe_d2_r35.py`，独立于仓库提交测试）
- 四类非法键均被拒绝：未知 `ghost`、非字符串 `1`、`None`、空键 `''`；拒绝后目标总线快照与调用前**完全相同**（unchanged）。
- 省略 backpressure 键的合法快照恢复后与源快照**全等**（`legal_omitted_key_restore_equal: True`）。
- 探针输出 `PROBE_D2_PASS`，`probe_rc=0`（`raw/probe-d2.log`）。

### 4.3 审查结论
仅 D2 相关语义改动；未发现放宽既有合法语义、回归、吞异常、静默回退、绕过或冻结层夹带。second-oracle/数值黄金/外部参照包无夹带改动。

---

## 五、P0 逐项二元裁决

| P0 项 | 裁决 | 事实 |
|---|---|---|
| P0-1 DECISION-N D2 补正实现 | **通过**（已关闭） | backpressure 键归属校验在任何状态写入之前；自建探针确认四类非法键拒绝且目标状态不变，省略键旧快照兼容；新测第 10 用例 + 定向 10 passed + 全量 618 passed 0 failed；无放宽/回归/吞异常。 |
| P0-2 锁/审批/seal 一致性 | **通过**（已关闭） | DECISION-N approved 双签互异非作者；before==R34 blob、after==磁盘；seal.lock 七组条目与磁盘全等；冻结层 0 改动；PENDING 0。 |
| P0-3 门禁/测试复跑 | **通过** | 全量/定向/independence_policy/unittest/layers/first gate/lock/independence/ci/cli/oracle/t28/stage3/stage4 独立复跑全绿；干净克隆复现与基线全等；无失败用例。 |
| P0-4 hosted 与 stable-review 证据自洽 | **通过**（已关闭） | r35 MANIFEST 11 文件、hosted meta 8 文件、stable-review MANIFEST files/key_evidence、CANDIDATE-POINTER 哈希与磁盘全等；复现基线全等；zip 与散落日志一致；skipped=[]；无 continue-on-error/`|| true`/凭据泄露；签署区空白、signed=false、无代签/预填。 |
| P0-5 外部独立性 / 人类终审 / 阶段四件 | **不通过**（开放） | G1/G2 外部独立性与身份冲突未闭环；REQ-01/11/13/15 fail；NC-01/02 open；STAGE-4 fail；稳定版人类终审未完成。R35 补正为内部健壮性加固与勘误，不改变上述外部/人类开放项。 |

---

## 六、台账汇总（R35 增量复核，沿用 R32/R33/R34 逐条台账）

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
2. **P2-e G2 身份冲突**：参照方/审批方分离已落 `independence_check.py` 机器规则（本轮 14 单 0 issues）与导师回避声明；完全独立判定仍待外部参照方/referee 入场。
3. **REQ-01**：活系统最终验收未在稳定版治理闭环下达成（稳定版人类终审未完成；P2-e G1/G2 缺口仍在；阶段四件封存未在稳定治理下完成）。
4. **REQ-11**：四入口/行为一致性缺外部独立对照。
5. **REQ-13 / STAGE-4**：阶段四件封存未在稳定治理下完成；内部 B1–B4/N=20/回滚/引擎不参与已达成，内部不等同外部独立语义复核。
6. **REQ-15**：交易域业务语义缺外部黄金场景。
7. **NC-01**：界面完整度 H1–H25 收口须经稳定版人类终审与设计规格残余 facet 复核，本轮不代为关闭。
8. **NC-02**：自由设计工作台 v2.0 WB1–14 完整验收须经稳定版人类终审，本轮不代为关闭。
9. **稳定版人类终审**：≥2 名互异、非作者人类签署未完成；AI/代理不得代签。

---

## 八、D1 / D2 关闭判定

### D1 · DECISION-M 审批自述决策文件指纹 —— **闭环（勘误记录），无遗留未决项**
- **事实**：历史已 seal 的 DECISION-M 文件**不改**；其 `approval_note` 自述 `980612ec…` 为加入 approval_records 前的**草案指纹**；最终已签并受审文件有效指纹为 `a58ab59f8ad2f597b8841cd2ff0a81c64b5e981a91226b0d2485349ef27e2428`（4804B），与磁盘及 stable-review MANIFEST key_evidence 一致。
- **依据**：DECISION-N `approval_records` 双审批人共同确认该勘误；VERDICT-70 D1 已记录该不一致。R35 不篡改历史 sealed 决策，以勘误记录闭环。
- **残余**：无。

### D2 · `restore_state` 未校验 backpressure 字典键归属 —— **关闭**
- **事实**：键归属校验已实现（198–202 行），位于任何状态写入之前；自建探针确认未知/非字符串/空键拒绝且目标状态不变，省略键旧快照兼容；新测第 10 用例、定向 10 passed、全量 618 passed 0 failed；DECISION-N 双签 approved，before/after 与磁盘全等。
- **残余**：无。

---

## 九、hosted 与 stable-review 自洽核实

- **r35 hosted**：9 文件（8 证据 + `hosted-evidence-meta.json`）sha256/bytes 与 meta、`v2/evidence/r35/MANIFEST.json` 全等（mismatch=[]）。CI run `50565299113`（head `53b3e57`，push/main，completed/success，job verify 8/8 success）；v2-seal run `50565299140`（同 head，push/main，completed/success，job seal 16/16 success）。
- **seal 日志复核**：618 passed in 75.31s；Ran 11 OK；layers L1 12/…/L5 3 unclassified=[]；checked 39 violations=[]；R1–R7 true；stage3 100/100；stage4 B3_n=20 rollback_ok/all_ok/engine_participates=false。
- **zip 一致性**：CI zip 主条目 `0_verify.txt` 13723B（sha `524be0aed278…`）= 散落 CI 日志；seal zip 主条目 `0_seal.txt` 62935B（sha `99e4e2836b37…`）= 散落 seal 日志；两压缩包 10885B / 34614B。
- **凭据/绕过扫描**：无 `ghp_`/`github_pat_`/`PRIVATE KEY`/`Authorization: Bearer`；无 `continue-on-error`/`|| true`/`set +e`。
- **tag 边界**：tag 推送 CI `50565303337` success；tag 推送 v2-seal `50565303344` 在 new-tag zero-base 上 fail-closed 属预期，meta/README 如实记明，未冒充候选 main run；tag 不打到托管 CI。
- **签署区**：`MANIFEST.json` status=DRAFT、signed=false；`STABLE-HUMAN-REVIEW-PACKET.md` DRAFT·未签署；`HUMAN-SIGN-OFF-TEMPLATE.md` 空白；签署表两行空白、无预填姓名/结论，无代签/预签。
- **stable-review 指针**：`CANDIDATE-POINTER.json` 的 `seal_lock_sha256`/`manifest_sha256`/`reproduce_expected_sha256` 与实测一致；`reproduce-expected.json` 基线 1645B / sha `3d235138…46b91` 与 `reproduce-baseline-normalized.txt` 一致；notes 记录干净克隆通过 618、attempt 1，无掩盖 flake。packet prose 回填候选 `53b3e57`/CI `50565299113`/seal `50565299140`/618；R34/R33 历史候选明确标注历史。

---

## 十、局限与未执行项

1. 仅核验本地下载件，未联网回拉服务端 run 结论；post-tag 文档/证据提交 `9654dfd` 本身未在托管 CI/v2-seal 重跑。
2. 本轮未重跑 45 步浏览器 E2E 两遍确定性（沿用 R32 提交件只读证据）。
3. 外部独立参照与人类终审不在本轮可执行范围；相关开放项维持不通过。
4. 托管候选 head 为 `53b3e57`；r35 文档/证据同步提交 `9654dfd` 未在托管复跑（记为局限，不构成当前阻断）。
5. 门禁运行对工作树证据可能产生回写（如 independence-check.json、stage3/stage4/ui-e2e 证据目录）；本轮只读取证，未改实现/锁/审批；旧 R34 审核包与 VERDICT-70 经 `git diff 9654dfd --` 复核为空，只读未改。

---

## 附：交付物

审核包目录：`v2/evidence/audit/reviewer-20261220-r35/`（`verdict.json`、`progress.json`、`stage-ledger.json`、`requirements-ledger.json`、`constraints-ledger.json`、`hwb-ledger.json`、`nc-ledger.json`、`audit-pack.html`、`MANIFEST-r35.json`、`raw/` 原始日志与脚本）。裁决书：`v2/evidence/audit/VERDICT-71-r35-incremental-audit.md`。各文件 sha256/bytes 见 `MANIFEST-r35.json`。
