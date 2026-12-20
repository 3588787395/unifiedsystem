#!/usr/bin/env python3
"""Build R35 verdict.json / progress.json / stage-ledger.json."""
from __future__ import annotations
import json, os

BASE = "/home/user/Doubao/chats/38461119290187010/unifiedsystem"
OUT = os.path.join(BASE, "v2/evidence/audit/reviewer-20261220-r35")
os.makedirs(OUT, exist_ok=True)

HEAD = "9654dfd6ce36b964d809018f1fbfaa521f533332"
TAG = "53b3e571d8c8396f902dcbd903d6b858347d5086"

verdict = {
  "review_round": "R35",
  "reviewed_at": "2026-12-20",
  "reviewer": "fixed-reviewer-agent (AI, 非人类审批人；不代签、不 seal、不伪造外部第三方)",
  "head": HEAD,
  "candidate_tag": "stable-candidate-r35",
  "candidate_tag_commit": TAG,
  "head_chain": "9654dfd ← 53b3e57 ← 99cc6e6 ← 2e1a371",
  "boundary_note": (
    "审核基准 committed HEAD 9654dfd；代码候选 tag stable-candidate-r35 = 53b3e57。"
    "git diff --name-status 2e1a371..9654dfd 共 85 项：R34 审核包随 99cc6e6 入历史；R35 增量为 DECISION-N 新单、runtime/backpressure.py D2 补正、"
    "test_r34_self_hardening.py 9→10、test_independence_policy.py 期望 14/6、r35 hosted/MANIFEST/README/independence-check、stable-review 同步文档/哈希与证据集合。"
    "冻结层 v2/engine v2/core v2/meta v2/seal v2/terminal 0 改动；唯一实现改动 v2/runtime/backpressure.py 在 DECISION-N changed_files 内。"
    "diff 中无历史 VERDICT 改动、无旧审核包改动、无其他 DECISION 改动；second-oracle/数值黄金/外部参照包字节未变。"
    "本审核产出仅为 reviewer-20261220-r35/ 与 VERDICT-71 裁决书；未改实现/文档/锁/审批/历史 VERDICT/旧审核包，未代签、未 seal。"
  ),
  "method": (
    "严格二元（通过/不通过）；不采信主代理结论，全部实跑并落原始日志 raw/。独立复核 HEAD/tag、diff 范围、冻结层、DECISION-N 状态/双签互异非作者/records basis/D1 勘误确认、"
    "before/after 与磁盘一致性；独立复跑定向 test_r34、independence_policy、全量 pytest、unittest、layers、first gate、lock 带基线/无基线、independence_check、ci R1–R7、"
    "verify_external_vectors、cli verify、bootstrap、independent_oracle、t28、stage3、stage4；干净克隆 53b3e57 env -i 复跑 reproduce.sh 并规范化对照基线；"
    "自建探针核验 backpressure 键归属校验原子性与旧快照兼容；逐项核验 r35 hosted 与 stable-review 自洽性。证据不足/未执行/未独立复核即判不通过并写精确缺口；禁‘有条件通过/证据级达成’。"
  ),
  "final_verdict": "不通过",
  "final_verdict_label": "不通过 / 不合格",
  "audit_scope": "R35 微增量：DECISION-N backpressure 快照键归属补正 + D1 勘误记录；沿用 R32/R33/R34 台账逐条复核，open/fail 项维持不软化。",
  "measured": {
    "pytest_full": "HEAD 9654dfd 本地全量 v2/tests 独立复跑：618 passed, 0 failed in 202.54s（0:03:22），exit 0（raw/pytest-full.log）。",
    "targeted": "定向 test_r34_self_hardening.py：10 passed in 0.13s，exit 0（raw/targeted-r34.log）；test_independence_policy.py：2 passed（raw/independence-policy.log）。",
    "unittest_discover": "Ran 11 tests in 3.058s，OK，exit 0（raw/unittest.log）。",
    "layers": "L1 12 / L2 3 / L3 7 / L4 36 / L5 3，unclassified=[]，exit 0（raw/layers.log）。",
    "first_gate": "ok=true，checked=39，violations=[]，exit 0（raw/first-gate.log）。",
    "lock": "带基线 LOCK_OK exit 0（raw/lock-status.log）；无基线 env -u V2_BASELINE_LOCK fail-closed exit 1（raw/lock-no-baseline.log）。基线锁 6c42de22…ac22890；PENDING items=0；seal.lock sha c79c4b71…2958d5（R35 未改锁，runtime/backpressure.py 不在 seal 七组内，一致性经 DECISION-N before/after 核验）。",
    "independence": "ok=true，decisions_checked=14，approved_checked=6，issues=[]，exit 0（raw/independence.log；r35 independence-check.json 14/6/0）。",
    "ci_r1_r7": "R1–R7 全部 true，ok=true，exit 0（raw/ci-r1r7.log）。",
    "external_vectors": "WAITING_EXTERNAL_INPUT，ok=false，无占位外部向量，exit 0（raw/ext-vectors.log）。",
    "cli_verify": "ok=true，mismatches=[]，exit 0（raw/cli-verify.log）。",
    "bootstrap": "runtime_load 15/15 all_ok，body_count=15，stream_count=20，l1_regen_equal=true，engine_participates=false，body_shape_errors=[]（raw/bootstrap.log）。",
    "independent_oracle": "ok=true，generated_count=15，mutation_detected=true（raw/oracle.log）。",
    "t28_behavior": "13/13 matched/exact_state，all_equivalent=true；discrimination_self_test=true，spec_oracle_ok=true（raw/t28.log）。",
    "stage3": "templates_total=100，live_effect_observed=100，done_six=100，legacy_factory_calls=0，all_done=true，exit 0（raw/stage3.log）。",
    "stage4": "B3 n=20，L1/behavior 哈希全等，rollback_ok=true，rollback_tree_identical=true，engine_participates=false，all_ok=true，exit 0（raw/stage4.log）。",
    "clean_clone_reproduce": (
      "克隆 /tmp/r35_clone_audit，checkout 53b3e57；env -i 先装钩子再跑 reproduce.sh：lock/unittest/layers/independence/ext/v10/pytest 全 rc=0，618 passed in 90.07s；"
      "V10 30 轮 median 7.1644 / p95 7.436 / max 7.8708 ms，all_under_limit，attempt 1，25ms 门限未放宽。规范化 1645B，sha256 3d23513860ae1f28c03ce29b121546672e6b2cd3a3056c27a2a471a84b046b91，与 reproduce-expected/baseline 全等（raw/reproduce-cleanclone.log、raw/reproduce-normalized.txt）。"
    ),
    "hosted": (
      "r35/hosted 9 文件（8 证据 + meta）sha/bytes 与 meta、r35 MANIFEST 全等。CI run 50565299113（head 53b3e57，push/main，completed/success，job verify 8/8 success）；"
      "v2-seal run 50565299140（同 head，push/main，completed/success，job seal 16/16 success）；seal 日志 618 passed 75.31s、Ran 11、layers、checked 39 violations=[]、R1–R7 true、stage3 100/100、stage4 all_ok。"
      "两 zip 主条目与散落日志字节全等（CI 13723B sha 524be0ae…；seal 62935B sha 99e4e283…）。无 continue-on-error/|| true/set +e；无 ghp_/github_pat_/PRIVATE KEY/Bearer 泄露。"
      "tag 推送 CI 50565303337 success；tag 推送 v2-seal 50565303344 在 new-tag zero-base fail-closed 属预期，meta/README 如实记明，未冒充候选 main run。"
    ),
    "hosted_limit": "仅核验本地下载件，未联网回拉服务端 run 结论；post-tag 文档/证据提交 9654dfd 本身未在托管 CI/v2-seal 重跑；tag 不打到托管 CI。"
  },
  "counts": {
    "requirements_pass": 13, "requirements_fail": 4,
    "constraints_pass": 99, "constraints_fail": 0,
    "H_total": 25, "H_pass": 25, "H_fail": 0,
    "WB_total": 14, "WB_pass": 14, "WB_fail": 0,
    "nc_total": 13, "nc_closed": 11, "nc_open": 2
  },
  "blocking_items": [
    "P2-e G1/G2 维持 open：oracle 实现、第二 oracle 期望向量与数值黄金字面量均出自同一仓库/会话内代理；无外部第三方实现或独立采集黄金数据集；参照方与审批方身份分离仅落机器规则，完全独立判定待外部参照方入场。",
    "REQ-01/11/13/15 维持 fail/open：四入口一致性缺外部对照、阶段四件封存未在稳定治理下完成、交易域业务语义缺外部黄金场景、稳定版人类终审未完成。",
    "NC-01/02 维持 open：界面完整度 H1–H25 与自由工作台 v2.0 WB1–14 收口须经稳定版人类终审，R35 不代为关闭。",
    "STAGE-4 维持 fail：内部 B1–B4/N=20/回滚/引擎不参与已达成；外部独立性、人类终审与阶段四件稳定治理封存未完成。"
  ],
  "p_items": [
    {
      "id": "P0-1 DECISION-N D2 补正实现",
      "verdict": "pass",
      "closed": True,
      "fact": (
        "实读 backpressure.py restore_state（155–209 行）：streams 集合、planned 行、subscriptions、delivered、backpressure 全部校验完成后才进入 203 行起的状态写入循环；"
        "backpressure 每键必须为 str 且属于 self.streams，否则在写入任何流/订阅/账目前抛 ValueError；旧快照省略 backpressure 键兼容。"
        "自建探针 raw/probe_d2_r35.py 独立确认：未知键 ghost、非字符串 1/None、空键 '' 均被拒绝，目标总线 snapshot_state 与调用前完全相同；省略键合法快照恢复后与源快照全等（PROBE_D2_PASS）。"
        "仅 D2 相关语义改动，无放宽/回归/吞异常。"
      ),
      "tests": "新测 test_backpressure_restore_rejects_unknown_backpressure_keys_without_mutating；定向 10 passed；全量 618 passed 0 failed。"
    },
    {
      "id": "P0-2 锁/审批/seal 一致性",
      "verdict": "pass",
      "closed": True,
      "fact": (
        "DECISION-N status=approved；author=lead；approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]，互异非作者；approval_records 两条均 approved，basis 含 D2 验证与 D1 勘误确认。"
        "sha256_before a4ffa2ba…2670 == HEAD 2e1a371 backpressure.py blob；sha256_after defa9c0d…256e == 当前磁盘；决策文件 sha 4f88b9ba…9a6c7 == 实测。"
        "seal.lock 七组条目与磁盘全等；engine/core/meta/seal/terminal 0 改动；PENDING=0。"
      )
    },
    {
      "id": "P0-3 门禁/测试复跑",
      "verdict": "pass",
      "closed": True,
      "fact": "全量 618 passed 0 failed；定向 10 passed；independence_policy 2 passed；unittest 11 OK；layers/unclassified=[]；first gate 39/0；lock 带基线 LOCK_OK、无基线 fail-closed；independence 14/6/0；ci R1–R7 true；cli mismatches=[]；oracle 15 mutation；t28 13/13；stage3 100/100 all_done；stage4 all_ok。"
    },
    {
      "id": "P0-4 hosted 与 stable-review 证据自洽",
      "verdict": "pass",
      "closed": True,
      "fact": (
        "r35 MANIFEST 11 文件、hosted meta 8 文件、stable-review MANIFEST files/key_evidence、CANDIDATE-POINTER 哈希与磁盘全等；复现基线 1645B sha 3d235138… 与 reproduce-expected 全等；"
        "zip 与散落日志一致；skipped=[]；无绕过/泄露；tag run fail-closed 记明未冒充；签署区空白、MANIFEST signed=false、无代签/预填。"
      )
    },
    {
      "id": "P0-5 外部独立性 / 人类终审 / 阶段四件",
      "verdict": "fail",
      "closed": False,
      "fact": "G1/G2 外部独立性与身份冲突未闭环；REQ-01/11/13/15 fail；NC-01/02 open；STAGE-4 fail；稳定版人类终审未完成。R35 补正为内部健壮性加固与勘误，不改变上述外部/人类开放项。",
      "boundary": "内部测试全绿与 D2 关闭不构成外部独立复核或稳定版放行；开放项须外部参照方入场 + ≥2 名互异非作者人类签署 + 阶段四件稳定治理封存后再评。"
    }
  ],
  "d1_d2_resolution": {
    "D1": {
      "status": "closed_by_errata",
      "detail": "DECISION-M 历史已 seal 文件不改；其 approval_note 的 980612ec… 为加入 approval_records 前草案指纹，最终已签并受审文件有效指纹 a58ab59f…7e2428（与磁盘及 stable-review MANIFEST 一致）；DECISION-N approval_records 双审批人共同确认该勘误，记于 VERDICT-70 D1 与本记录。D1 自述指纹不一致问题按勘误闭环，无遗留未决项。"
    },
    "D2": {
      "status": "closed",
      "detail": "backpressure restore_state 键归属校验已实现并经自建探针、新测、全量复跑验证；未知/非字符串/空键拒绝且目标状态不变，省略键旧快照兼容。"
    }
  },
  "retained_open": [
    "P2-e G1 外部性", "P2-e G2 身份冲突",
    "REQ-01", "REQ-11", "REQ-13", "REQ-15",
    "NC-01", "NC-02", "STAGE-4", "稳定版人类终审"
  ],
  "r35_defects": [],
  "revision_history": [
    {"round": "R35", "head": HEAD, "candidate_tag_commit": TAG, "scope": "DECISION-N backpressure 快照键归属补正 + D1 勘误记录增量独立审核", "final": "不通过（D1/D2 关闭；G1/G2、REQ-01/11/13/15、NC-01/02、STAGE-4、稳定版人类终审开放项维持，未软化）"}
  ]
}

progress = {
  "round": "R35 增量独立审核（VERDICT-71）",
  "reviewed_at": "2026-12-20",
  "verdict": "VERDICT-71",
  "head": HEAD,
  "candidate_tag": "stable-candidate-r35",
  "candidate_tag_commit": TAG,
  "final_acceptance": "不通过",
  "verified_requirements": "13/17",
  "green_bodies": "15 常驻+生成业务体；stage3 活部署 100/100、legacy_factory_calls=0；stage4 B3 n=20 all_ok；8 类行为体内部黄金数值向量；V10 探针 30/30 <25ms；R35 定向 10 passed、全量 618 passed。",
  "open_items": [
    "P2-e G1/G2：第二 oracle 与数值黄金均为同仓库/同会话内部来源，外部第三方实现/外部黄金向量仍缺；参照方与审批方身份分离仅落机器规则，完全独立待外部入场。",
    "REQ-01/11/13/15 保留缺口；NC-01/02 完整度收口须稳定版人类终审。",
    "稳定版人类终审未完成（≥2 名互异非作者人类，AI/代理不得代签）；托管候选 head 53b3e57，post-tag 提交 9654dfd 未在托管重跑。",
    "STAGE-4 内部 B1–B4/N=20/回滚/引擎不参与已达成；外部独立性、人类终审与阶段四件稳定封存未完成。"
  ],
  "p0_summary": "P0-1 D2 补正实现通过；P0-2 锁/审批/seal 一致通过；P0-3 门禁复跑通过；P0-4 证据自洽通过；P0-5 外部/人类/阶段开放项 fail 维持。D1 勘误闭环、D2 关闭。",
  "r34_reference": "VERDICT-70 / R34 审核包仅作只读引用，本轮独立核验不沿用其结论。"
}

stage = {
  "stages": [
    {"stage": "STAGE-0", "verdict": "pass", "gaps": [], "sub": ["P0-1 行数达标；全量 pytest 618 passed 0 failed；lock 带基线 LOCK_OK、PENDING 0；DECISION-N 双签；冻结层 0 改动。边界：稳定版人类终审仍开放。"]},
    {"stage": "STAGE-1", "verdict": "pass", "gaps": [], "sub": ["source→calc→sink 纵向打通；bootstrap 15/15 all_ok、body 15 / stream 20、l1_regen_equal。删除检验见 STAGE-2/3（six 100/100）。"]},
    {"stage": "STAGE-2", "verdict": "pass", "gaps": ["残差（非阻断）：signal_pool 子体 delay/drain 内联未单独注册进引擎（P1-E，已列 KNOWN-RESIDUALS）；外部独立实现/外部黄金向量未取得（P2-e G1/G2 保留）。"], "sub": ["协议覆盖/生成/模块开关/同源用例全绿；T2-8 13/13、discrimination true、spec_oracle true；loader 偏好生成、codegen 不回落手写注册表；six 100/100；8 类行为体内部黄金数值向量。"]},
    {"stage": "STAGE-3", "verdict": "pass", "gaps": [], "sub": ["活部署 live_effect_observed 100/100；R1–R7 true；100 模板从生成模块加载；done_six=100、all_done=true。"]},
    {"stage": "STAGE-4", "verdict": "fail", "gaps": [
      "T2-8 外部独立参照/外部黄金向量未取得（P2-e G1/G2 保留；G3 内部数值向量已补）；内部等价不等同外部独立语义复核。稳定版人类终审未完成；阶段四件汇报未在稳定治理下封存。",
      "R35 托管：main CI 50565299113 8/8、v2-seal 50565299140 16/16 success，head 53b3e57；tag-push v2-seal 50565303344 在 new-tag zero-base fail-closed 属预期，非候选 main run。"], "sub": ["bootstrap 证据达成；stage4 20 子进程独立自举+真回滚、哈希全等、rollback_ok=true、rollback_tree_identical=true、engine_participates=false、all_ok=true。"]}
  ]
}

for name, obj in [("verdict.json", verdict), ("progress.json", progress), ("stage-ledger.json", stage)]:
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2); f.write("\n")
print("verdict/progress/stage written")
