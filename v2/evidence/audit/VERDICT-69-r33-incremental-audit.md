# VERDICT-69 · R33 增量独立审核裁决书

## 一、最终验收结论（首屏）

**最终验收结论：不通过 / 不合格。**

- 审核候选：tag `stable-candidate-r33` = `954304846b4107322037f13c7371a5b2441692ed`；复核 HEAD：`4f529d5fe9cfd5a66cbdd1cdbf581f4aba4ec3f1`。
- 审核人：fixed-reviewer-agent（AI，非人类审批人；不代签、不 seal、不伪造外部第三方）。
- 日期：2026-12-20。
- 口径：严格二元（通过/不通过）；禁用“有条件通过 / 证据级达成”；证据不足或未独立复核即判不通过并写明缺口、影响与复验条件。

## 二、增量范围声明

本轮为 R33 增量独立审核，范围仅限：

- **P0-A** 外部参照交接包（`v2/evidence/p2-e/external-ref/`）；
- **P0-B** 独立性策略（`v2/specs/independence-policy.md`、`reference-authors.json`、`v2/tools/independence_check.py`、`v2/evidence/r33/independence-check.json`）；
- **P0-C** 稳定版人类审阅包 7 项治理前置（`v2/evidence/stable-review/`）；
- **P0-D** 托管原始件与治理边界（`v2/evidence/r33/hosted/`）；
- **P1-E** signal_pool 子体内联残差判定。

不做新一轮全量穷举复审；既有 open 项维持，不因本轮交接件/自检而关闭。

## 三、提交链与边界快照

- 提交链：`4f529d5 ← f07afcb ← 9543048 ← 1a71b2b ← 7181c9e ← 2b3bf1e ← f4b587c ← 4945098 ← a38d3ed`。
- 冻结层 diff（`a38d3ed..HEAD`，`v2/engine/ v2/core/ v2/meta/ v2/seal/ v2/terminal/`）= **0 行**。
- `4945098..HEAD` 无 `v2/locks`、无历史 VERDICT、无既有审核包改动；本轮**无新 DECISION**；`seal.lock.json` 保持 DECISION-L 后值 `c0cc178a…ad6542`。
- 取证基准为 committed HEAD `4f529d5`；`git diff f07afcb..4f529d5` 共 7 文件：新增 `v2/evidence/r33/MANIFEST.json`，更新 stable-review 的 CANDIDATE-POINTER/MANIFEST/EVIDENCE-ARCHIVE/RELEASE-AND-ROLLBACK/STABLE-HUMAN-REVIEW-PACKET，以及 `v2/tests/test-first-manifest.json`（测试配对清单证据，6 行随 prose 同步）。diff 中无 `v2/locks`、无 DECISION、无历史 VERDICT、无既有审核包改动；本轮**无新 DECISION**；`seal.lock.json` 保持 DECISION-L 后值 `c0cc178a…ad6542`。本审核产出仅为 `reviewer-20261220-r33/` 与裁决书；旧 VERDICT-55–68 与 `reviewer-20261219-r32/` 只读保留未变。
- 审核期间作者并行提交的治理文档事后已并入 `1a71b2b`/`9543048`/`f07afcb`/`4f529d5`，不构成越界或未提交漂移。

## 四、P0-A/B/C/D 逐项二元

### P0-A 外部参照交接包 —— **通过**

- 交接包含契约 `EXTERNAL-REFERENCE-CONTRACT.md`、`external-vectors.schema.json`、`verify_external_vectors.py`、`FORMULA-SPEC-GAPS.md`、`OUTPUT-SCHEMA.md`、`inputs-and-spec/{README,inputs,specs,derivability}.json`、`external-verification.json`、`manifest.json`。
- manifest 10 条目，无 `__pycache__`/`.pyc`；审核人脚本核验全部 sha256/bytes 与 manifest 全等（mismatch=[]）。
- `external-verification.json`：`status=WAITING_EXTERNAL_INPUT`、`ok=false`、`golden_placeholder_generated=false`、`inputs_id=t28+scenario-b.v1`；未提交 `external-vectors.json`（**无占位外部向量**）。
- `verify_external_vectors.py --no-write` 默认返回 WAITING_EXTERNAL_INPUT（exit 0，脚本设计：WAITING/OK 为 0，REJECTED/MISMATCH 为 1）。
- 测试 `test_external_ref_bundle.py` 覆盖 WAITING / 正确向量 OK(3 passed) / 错误向量 MISMATCH / 内部作者 REJECTED_NOT_EXTERNAL 四态，并断言盲测 `inputs.json` 不含 expected/actual/golden/ma20 期望值。
- `v2/specs/numeric-behavior-spec.md` 为草案（标注待外部/人类确认，未改 `body.yaml`/生成器）。
- **边界**：交接件与自检齐备不等于外部输入已到位；G1 外部性缺口维持 open，不得据此关闭 REQ-01/11/15。

### P0-B 独立性策略 —— **通过**

- `reference-authors.json`：second-oracle 作者 `mentor-agent:o_000bLRTX9Lw`（internal-second-oracle, external=false）；numeric-golden 作者 `lead`（internal-numeric-golden-vectors, external=false）；外部槽位 `external-referee-1`=WAITING_EXTERNAL_INPUT、`referee-1`=UNASSIGNED；`stable_human_approvers_required=2`。
- `independence_check.py` 规则：approved 单 ≥2 互异审批人；作者不得任审批人；审批范围触达参照产物时审批人不得与参照作者重叠。
- `independence-check.json`：`ok=true`、`decisions_checked=12`、`approved_checked=4`、`issues=[]`；审核人独立复跑 exit 0 同口径。
- 合成重叠用例（审核人自建）：参照范围+审批人含 mentor-agent → 检出 `reference_author_not_approver`；作者自批 → 检出 `author_not_approver`；单审批人 → 检出 `two_distinct_approvers`；干净组合 `issues=[]`。
- 政策 §3 记录导师回避声明（今后涉及其署名参照产物的审批回避）。
- **边界**：机器规则验证角色分离结构，不构成外部第三方独立性；G2 完全独立仍待外部参照方入场与稳定版人类终审。

### P0-C 稳定版人类审阅包（7 项治理前置） —— **通过（closed=false）**

姿态项（DRAFT/未签署/空白签署区/无代签/signed=false/六段齐全/复现基线）在 HEAD `4f529d5` 复核保持：

- `STABLE-HUMAN-REVIEW-PACKET.md` 标题 DRAFT·等待人类签署；六段①需求矩阵②阶段四件③台账④未关闭项⑤封存哈希⑥签署区齐全；签署表两行空白、人类终审结论留空。
- `HUMAN-SIGN-OFF-TEMPLATE.md` 空白（身份独立/利益冲突/放行·附条件·拒绝·保留意见选项、签署后封存步骤），无预填人类姓名/结论。
- `MANIFEST.json`：`status=DRAFT`、`signed=false`。
- `reproduce-expected.json`：`status=captured`；基线 `reproduce-baseline-normalized.txt` 1645B、sha256 `c93510a2…c799` 与 expected 一致。
- `CANDIDATE-POINTER.json` 指向 `stable-candidate-r33`；`manifest_sha256=2a9e92bb…` 与 MANIFEST.json 实测一致，`reproduce_expected_sha256=870e2a17…`，`seal_lock_sha256=c0cc178a…ad6542`。

**R33a 三项缺陷 → R33b 复验结果（已修复转绿）：**

1. （R33a 缺陷 1）stable-review MANIFEST key_evidence 原记 `hosted-evidence-meta.json` 4779B/旧 sha，交叉引用陈旧；**已修复**：key_evidence 改记 `v2/evidence/r33/MANIFEST.json`（列 r33 11 文件，含 hosted meta 实际 5065B/新 sha `5bc369ee…`）。审核人重算 stable-review MANIFEST 全部 files/key_evidence 与 r33 MANIFEST 全部 files，sha256/bytes 与磁盘全等（bad=[]）。`test_r33_delivery_packets.py` 定向 **3 passed**。
2. （R33a 缺陷 2）packet §⑤、EVIDENCE-ARCHIVE.md、RELEASE-AND-ROLLBACK.md prose 原引用首轮修复后 run `50549189626`/`50549189615`（head `2b3bf1e`）；**已修复**：回填最终候选 tag/head `9543048` 与最终 run `50550717740`（CI 8/8）/`50550717722`（seal 16/16）；旧 run 在 prose 中明确标为历史留档，无过期活动引用。
3. （R33a 缺陷 3）packet 引用的 `v2/evidence/r33/MANIFEST.json` 原未并入 `f07afcb`；**已修复**：该文件已并入 HEAD `4f529d5`，key_evidence 指针有效，不再是失效指针。

**边界**：P0-C 通过仅指交接包治理前置姿态与内部一致性在 `4f529d5` 复核转绿；不代表外部输入已到位或人类签署完成。DRAFT/未签署/空白/无代签状态保持，不得据此判稳定版放行或关闭 G1/G2/REQ 项。closed=false：外部参照入场与稳定版人类终审仍开放。
**复验/重签条件**：若后续提交超出候选指针范围、外部结果改变结论，或再次出现清单哈希/prose 引用失配，按 `EXTERNAL-INPUT-SOP.md` 重签规则重新签署并复验。

### P0-D 托管原始件 —— **通过**

- 最终候选 head `9543048`：CI run `50550717740`（head `95430484…1692ed`，push，completed/success，job verify **8/8 success**）；v2-seal run `50550717722`（同 head，push，completed/success，job seal **16/16 success**）。
- 9 文件 sha256/bytes 与 `hosted-evidence-meta.json` 全等；两个 zip 逐步正文与散落日志一致（CI 13720B=散落 13720B；seal 58102B=散落 58102B）；`skipped=[]`、`all_steps_success=true`。
- seal 日志：step6 结界锁通过无待审批；step9 **608 passed** + unittest **Ran 11 tests** OK；step10 layers L1 12/L2 3/L3 6/L4 36/L5 3 unclassified=[] + checked 32 violations=[]；step11 R1–R7 true；step12 stage3 100/100；step13 stage4 B3_n=20、rollback_ok、engine_participates=false、all_ok。
- 无 `continue-on-error`/`|| true`；无 `ghp_`/`github_pat_`/Authorization/PRIVATE KEY 泄露。
- tag-push run `50550725381` 在 new-tag zero-base 上 fail-closed 属预期，meta/README 已记明，不冒充候选 main run。
- 历史：首跑 `50548932552` 因 external-ref manifest 误含本地 `__pycache__/*.pyc` 在干净检出失败；`2b3bf1e` 已从 manifest 排除 pyc 并保留失败记录（README 记明），未被掩盖。
- **局限**：仅本地下载件核验，未联网回拉服务端；托管 head 为 `9543048`，tag 后文档/证据修复提交 `f07afcb`/`4f529d5` 本身未在托管 CI/v2-seal 重跑；tag 本身不打到托管 CI。

## 五、P1-E signal_pool 子体内联 —— 非阻断残余

- `signal_pool` 子体 `pool.command.feed`/`pool.drain` 逻辑内联在父体生成代码，未单独注册进引擎；state 额外/按需键 `src.signal.last_base`、signal_pool `pending/raise_queue` 不在 `state.fields` 声明。
- 本轮按导师意见列入 `KNOWN-RESIDUALS.md`，**未触碰冻结层**。
- **二元判定**：仅非阻断残余（R31/R32 已记非阻断），不影响任何二元门禁，不构成 P0 阻断。是否实体化须待导师授权 + 零变化回归 + 对应 DECISION/seal，本轮不代为关闭。

## 六、既有台账维持 / 变化

| 台账 | 总计 | 通过 | 不通过/开放 | 口径 |
|---|---:|---:|---:|---|
| 需求 REQ | 17 | 13 | fail 4（REQ-01/11/13/15） | 维持 R32，未关闭 |
| 约束 | 99 | 99 | fail 0 | 维持 |
| H | 25 | 25 | fail 0 | 维持；H2 已关闭 |
| WB | 14 | 14 | fail 0 | 维持 |
| NC | 13 | 11 关闭 | open 2（NC-01/02） | 维持 |

- **P2-c**（托管 v2-seal 门禁）：通过/关闭（R33 复核 r33 本地原始托管件）。
- **P2-e**：**不通过（保留）**。G1 外部性 open、G2 身份冲突 open；G3 数值覆盖 closed、G4 空格 source closed、G5 文档口径 closed、G6 跨环境确定性 closed。
- **已关闭维持**：H2、G3、G4/G5/G6；R33 新增关闭 P0-D 候选托管归档。

## 七、阶段二元（STAGE-0 ~ 4）

| 阶段 | 二元 | 证据/缺口 |
|---|---|---|
| STAGE-0 | pass | P0-1 通过（loc：engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标，raw/loc-r33b.log）。；P0-2/P0-3/P0-4/P0-5 由全量 pytest 支撑；R33b HEAD 4f529d5 全量 608 passed 0 failed（exit 0），定向 test_r33_delivery_packets 3 passed。；P0-8 代码审计未见伪造；本轮未重跑 45 步浏览器 E2E（R32 提交件截图与证据保留只读引用）。；P0-6：基线锁 6c42de22…ac22890，V2_BASELINE_LOCK 指向它时 LOCK_OK exit 0；PENDING items=0；DECISION-I/J/K/L approved；边界：稳定版人类终审仍开放。 |
| STAGE-1 | pass | source→calc→sink 纵向打通；bootstrap_probe runtime_load 15/15 all_ok、body_count=15、stream_count=20、l1_regen_equal=true。删除检验见 STAGE-2/STAGE-3（six_6=100/100）。 |
| STAGE-2 | pass | 协议覆盖/生成/模块开关/同源用例本轮全绿；字节一致 15/15；行为等价 T2-8 13/13、discrimination true、spec_oracle true；loader 偏好生成、codegen 不回落手写注册表；E2E 生成应用新体；删除检验 six_6=100/100。；R31 新增 8 类行为体内部黄金数值向量 31 断言；第二 oracle 干净环境两遍复现 13/13、0 语义偏差。；缺口：残差（非阻断记录）：signal_pool 子体 delay/drain 内联未单独注册进引擎（P1-E，已列 KNOWN-RESIDUALS.md）；外部独立实现/外部黄金向量未取得（P2-e G1/G2 保留）。 |
| STAGE-3 | pass | 活部署 live_effect_observed 100/100（zero_unexpected=[]）；linter≥30 用例通过；R1–R7 true；100 模板从生成模块加载；templates_done_six=100、all_done=true。 |
| STAGE-4 | fail | bootstrap_probe 证据达成；stage4 20 子进程独立自举+真回滚、哈希全等、rollback_ok=true、rollback_tree_identical=true、engine_participates=false、all_ok=true。；缺口：T2-8 外部独立参照/外部黄金向量未取得（P2-e G1/G2 保留；G3 内部数值向量已补）；内部等价不等同于外部独立语义复核。稳定版人类终审未完成；阶段四件汇报未在稳定治理下封存。；R33 托管：main CI 50550717740 8/8、v2-seal 50550717722 16/16 success，head 9543048；tag-push run 50550725381 在 new-tag zero-base fail-closed 属预期，非候选 main run。 |

## 八、本地复跑记录（独立复跑）

### 8.1 全量 pytest（最终 HEAD `4f529d5fe9cfd5a66cbdd1cdbf581f4aba4ec3f1`）

```
  ........................................................................ [ 11%]
  ........................................................................ [ 23%]
  ........................................................................ [ 35%]
  ........................................................................ [ 47%]
  ........................................................................ [ 59%]
  ........................................................................ [ 71%]
  ........................................................................ [ 82%]
  ........................................................................ [ 94%]
```

- R33b 结果：**608 passed, 0 failed**，exit 0，195.60s（0:03:15）。定向 `test_r33_delivery_packets.py` 3 passed；`test_independence_policy.py` + `test_external_ref_bundle.py` 4 passed。对照 R33a（f07afcb）曾为 607 passed/1 failed，唯一失败即 P0-C MANIFEST 交叉引用陈旧，该缺陷已在 4f529d5 修复转绿。
- 托管 seal run `50550717722` 在候选 `9543048` 记录 **608 passed** in 116.70s。

### 8.2 其他门禁

- 治理子集：177 passed in 60.96s，exit 0（R33a 记录，`raw/governance.log`；R33b 未单独复跑子集）。
- unittest discover：11 tests OK in 3.354s，exit 0（`raw/unittest-r33b.log`）。
- lock：带基线 `LOCK_OK` exit 0（`raw/lock-status-r33b.log`）；无基线 `LOCK_MISMATCH` exit 1（fail-closed，`raw/lock-no-baseline-r33b.log`）。基线锁 sha `6c42de22…ac22890`；PENDING items=0；seal.lock sha `c0cc178a…ad6542`。
- `cli.py verify`：`mismatches=[]` exit 0（`raw/cli-verify-r33b.log`）。
- loc：engine 332 / meta 607 / seed 157 / formation 286 / body_form 104 / stub 27 全达标（`raw/loc-r33b.log`）。
- layers：L1 12 / L2 3 / L3 6 / L4 36 / L5 3，unclassified=[]（`raw/layers-r33b.log`）。
- first gate：checked 32，violations=[]（`raw/first-gate-r33b.log`）。
- ci R1–R7：全部 true（`raw/ci-r1r7-r33b.log`）。
- independence check：12 checked，issues=[]（`raw/independence-check-r33b.log`）；external verifier 默认 WAITING_EXTERNAL_INPUT，ok=false，exit 0（`raw/verify-external-vectors-r33b.log`）。
- bootstrap：runtime_load 15/15 all_ok，l1_regen_equal=true，engine_participates=false。
- independent oracle：ok=true，generated_count=15，mutation_detected=true。
- t28：total 13，matched 13，exact_state 13，all_equivalent=true；discrimination/spec_oracle true。
- stage3：templates_total=100，live_effect_observed=100，done_six=100，legacy_factory_calls=0。
- stage4：B3 n=20，rollback_ok=true，engine_participates=false，all_ok=true。
- v10：30 轮 median 6.1932 / p95 6.4561 / max 6.4863 ms，all_under_limit=true（<25ms），attempts_used=1，门限未放宽。

### 8.3 clean-clone reproduce.sh（env -i）

```
  == git HEAD ==
  9543048 R33: capture clean-room reproduce baseline and finalize stable-review candidate pointer
  == lock verify ==
  结界校验通过：7 组结界文件与锁文件一致，且无待审批项
  lock_rc=0
  == unittest ==
  ----------------------------------------------------------------------
  Ran 11 tests in 2.546s
  
  OK
  unittest_rc=0
  == layers ==
```

- 本地 git clone（HEAD `9543048`），`env -i PATH=/opt/python3.12/bin:/usr/local/bin:/usr/bin:/bin HOME=/tmp/r33home PYTHONUSERBASE=/home/user/.local LANG=C.UTF-8` 先装钩子再跑 `reproduce.sh`：lock_rc=0、unittest_rc=0（Ran 11）、layers_rc=0、independence_rc=0、external_ref_rc=0（WAITING_EXTERNAL_INPUT）、v10_rc=0（30 轮在限内）、pytest_rc=0（608 passed in 80.03s）。
- 规范化输出 sha256 `c93510a262b32d52735bd688a4fda82fc0c43e13ca190adda9d23ced4de5c799`，与 `reproduce-expected.json` 基线一致。
- expected notes 如实记录：干净环境首跑仅 `test_ui_e2e_browser` palette 时序 flake，隔离复跑通过、全量复跑 608 passed；未掩盖。

## 九、未执行项与证据局限

1. 仅核验本地下载托管件，未联网回拉服务端 run 结论；托管 head 为 `9543048`，tag 后文档/证据修复提交 `f07afcb`/`4f529d5` 本身未在托管 CI/v2-seal 重跑；tag 本身不打到托管 CI。
2. 未取得外部第三方参照实现或独立采集黄金数据集；外部独立性缺口维持 G1。
3. 第二 oracle 两遍干净环境确定性（trace/sink 字节一致、cross_env 哈希）本轮未重跑；R32 证据保留只读引用。
4. 45 步真实浏览器 E2E 本轮未重跑；R18 提交件 6 张 1440×900 截图作为仓库只读引用，本审核包内嵌截图 0 张。
5. clean-clone 基线 captured_from_commit `1a71b2b`；规范化口径：去掉 git HEAD 提交行、耗时 token→`<time>`、V10 median/p95/max→`<measured>`。
6. 本轮未修改生产代码/锁/审批/历史裁决；未代签、未 seal、未伪造人类终审或外部第三方。

## 十、修订记录（R33a → R33b）

| 轮次 | 基准 HEAD | P0-C 判定 | 结论 |
|---|---|---|---|
| R33a | `f07afcba064cabe2e18797e1e285e3604035b9cc` | fail | 不通过（外部独立性/需求/阶段/人类终审开放项维持 + 上述一致性缺陷） |
| R33b | `4f529d5fe9cfd5a66cbdd1cdbf581f4aba4ec3f1` | pass（closed=false） | 不通过（P0-C 一致性缺陷转绿不消除 G1/G2、REQ-01/11/13/15、NC-01/02、STAGE-4 与稳定版人类终审开放项） |

- **R33a（基准 `f07afcb`）**：P0-C 判不通过，记录三项一致性缺陷：MANIFEST r33 hosted meta 交叉引用陈旧（自检 1 failed）；prose 引用首轮修复后 run `50549189626`/`50549189615`；失效指针 `v2/evidence/r33/MANIFEST.json` 未并入提交。
- **R33b（基准 `4f529d5`）**：P0-C 三项缺陷已修复并复验转绿——MANIFEST/POINTER/r33 MANIFEST/hosted 9 文件 sha/bytes 全等；prose 回填最终 run/head、历史 run 明确标注；`test_r33_delivery_packets.py` 3 passed，全量 608 passed/0 failed exit 0。P0-C 改判 **pass（closed=false）**。
- **最终验收**：仍为 **不通过**。P0-C 一致性缺陷转绿不消除 G1/G2 外部独立性与身份冲突、REQ-01/11/13/15、NC-01/02、STAGE-4 与稳定版人类终审开放项。

## 十一、文件 sha256

（见同目录 `MANIFEST-r33.json`；本文件与全部交付物 sha256/bytes 由清单自检，missing=0。）
