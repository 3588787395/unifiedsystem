#!/usr/bin/env python3
"""Build R36 verdict.json / progress.json / stage-ledger.json."""
from __future__ import annotations
import json, os

BASE = "/home/user/Doubao/chats/38461119290187010/unifiedsystem"
OUT = os.path.join(BASE, "v2/evidence/audit/reviewer-20261220-r36")
os.makedirs(OUT, exist_ok=True)

HEAD = "767ad53e029c4b302a95e660d0ac7212db5935e3"
TAG = "4109f731b0d1b845a527807ab3a9b7c8b16680ec"

verdict = {
  "review_round": "R36",
  "reviewed_at": "2026-12-20",
  "reviewer": "fixed-reviewer-agent (AI, 非人类审批人；不代签、不 seal、不伪造外部第三方)",
  "head": HEAD,
  "candidate_tag": "stable-candidate-r36",
  "candidate_tag_commit": TAG,
  "head_chain": "767ad53 ← 4109f73 ← ab9971d ← 2080cec ← 9654dfd",
  "boundary_note": (
    "审核基准 committed HEAD 767ad53；代码候选 tag stable-candidate-r36 = 4109f73。"
    "git diff --name-status 53b3e57..767ad53：R35 审核包随 2080cec 入历史；R36 增量为 DECISION-O 新单、engine/engine.py 与 runtime/backpressure.py 原子恢复补正、"
    "test_r34_self_hardening.py 10→12、test_independence_policy.py 期望 15/7、test_r33_delivery_packets.py 期望 620、test-first-manifest 哈希留档、r36 hosted/MANIFEST/README/independence-check、stable-review 同步文档/哈希与证据集合。"
    "冻结层 v2/core v2/meta v2/seal v2/terminal 0 改动；v2/engine 仅 engine.py，与 backpressure.py 同列 DECISION-O changed_files。"
    "无历史 VERDICT 改动、无旧审核包改动、无其他 DECISION 改动；second-oracle 期望、数值黄金、外部参照包字节未变。"
    "本审核产出仅为 reviewer-20261220-r36/ 与 VERDICT-72 裁决书；未改实现/文档/锁/审批/历史 VERDICT/旧审核包，未代签、未 seal。"
  ),
  "method": (
    "严格二元（通过/不通过）；不采信主代理结论，全部实跑并落原始日志 raw/。独立复核 HEAD/tag、diff 范围、冻结层、DECISION-O 状态/双签互异非作者/records basis、"
    "before/after 与磁盘一致性；独立复跑定向 test_r34、independence_policy、全量 pytest、unittest、layers、first gate、lock 带基线/无基线、independence_check、ci R1–R7、"
    "verify_external_vectors、cli verify、bootstrap、independent_oracle、t28、stage3、stage4；干净克隆 4109f73 env -i 复跑 reproduce.sh 并规范化对照基线；"
    "自建探针核验 Engine 后序损坏/缺快照不部分覆盖前序 body、BackpressureEngine 坏总线/未知键不污染 body/bus、合法恢复正确；逐项核验 r36 hosted 与 stable-review 自洽性。"
  ),
  "final_verdict": "不通过",
  "final_verdict_label": "不通过 / 不合格",
  "audit_scope": "R36 微增量：DECISION-O 双签 approved，引擎与背压引擎快照恢复原子化；沿用 R32/R33/R34/R35 台账逐条复核，open/fail 项维持不软化。",
  "measured": {
    "pytest_full": "HEAD 767ad53 本地全量 v2/tests 独立复跑：620 passed, 0 failed in 191.58s（0:03:11），exit 0（raw/pytest-full.log）。",
    "targeted": "定向 test_r34_self_hardening.py：12 passed in 0.23s，exit 0（raw/targeted-r34.log）；test_independence_policy.py：2 passed in 0.12s（raw/independence-policy.log）。",
    "unittest_discover": "Ran 11 tests in 3.727s，OK，exit 0（raw/unittest.log）。",
    "layers": "L1 12 / L2 3 / L3 7 / L4 36 / L5 3，unclassified=[]，exit 0（raw/layers.log）。",
    "first_gate": "ok=true，checked=39，violations=[]，exit 0（raw/first-gate.log）。",
    "lock": "带基线 LOCK_OK exit 0（raw/lock-status.log）；无基线 env -u V2_BASELINE_LOCK fail-closed exit 1（raw/lock-no-baseline.log）。基线锁 6c42de22…ac22890；PENDING items=0；seal.lock sha 2196be87…1eef903（2793B，28 条目与磁盘全等，engine.py after==seal）。",
    "independence": "ok=true，decisions_checked=15，approved_checked=7，issues=[]，exit 0（raw/independence.log；r36 independence-check.json 15/7/0）。",
    "ci_r1_r7": "R1–R7 全部 true，ok=true，exit 0（raw/ci-r1r7.log）。",
    "external_vectors": "WAITING_EXTERNAL_INPUT，ok=false，无占位外部向量，exit 0（raw/ext-vectors.log）。",
    "cli_verify": "ok=true，mismatches=[]，exit 0（raw/cli-verify.log）。",
    "bootstrap": "runtime_load 15/15 all_ok，body_count=15，stream_count=20，l1_regen_equal=true，engine_participates=false，body_shape_errors=[]（raw/bootstrap.log）。",
    "independent_oracle": "ok=true，generated_count=15，mutation_detected=true（raw/oracle.log）。",
    "t28_behavior": "13/13 matched/exact_state，all_equivalent=true；discrimination_self_test=true，spec_oracle_ok=true（raw/t28.log）。",
    "stage3": "templates_total=100，live_effect_observed=100，legacy_factory_calls=0，all_done=true，exit 0（raw/stage3.log）。",
    "stage4": "B3 n=20，L1/behavior 哈希全等，rollback_ok=true，rollback_tree_identical=true，engine_participates=false，all_ok=true，exit 0（raw/stage4.log）。",
    "clean_clone_reproduce": (
      "克隆 /tmp/r36_clone_audit，checkout 4109f73；env -i 先装钩子再跑 reproduce.sh：lock/unittest/layers/independence/ext/v10/pytest 全 rc=0，620 passed；"
      "V10 30 轮 all_under_limit，attempt 1，25ms 门限未放宽。规范化 1645B，sha256 6b13753f121fdd33f5a8ca9e0405d279eb865f42a36f647200cc737b2b108800，与 reproduce-expected/baseline 全等（raw/reproduce-cleanclone.log、raw/reproduce-normalized.txt）。"
    ),
    "hosted": (
      "r36/MANIFEST 11 文件、hosted meta 条目 sha/bytes 与磁盘全等（mismatch=[]）。CI run 50571429570（head 4109f73，push/main，success，verify 8/8）；"
      "v2-seal run 50571429561（同 head，push/main，success，seal 16/16）；seal 日志 620 passed 76.90s、Ran 11、checked 39 violations=[]、legacy 0、engine_participates=false、all_ok。"
      "tag 推送 CI 50571432395 success、tag v2-seal 50571432379 success（base ab9971d 同 seal 基线，无零基线差量）。"
      "中途提交 ab9971d 的 main v2-seal 50571015184 因 stable-review 清单 seal 哈希未同步失败，已由 4109f73 修复，meta/README 如实留档为历史，未冒充绿证。"
      "两 zip 主条目与散落日志字节全等；无 continue-on-error/|| true/set +e；无 ghp_/github_pat_/PRIVATE KEY/Bearer 泄露。"
    ),
    "hosted_limit": "仅核验本地下载件，未联网回拉服务端 run 结论；post-tag 文档/证据提交 767ad53 本身未在托管 CI/v2-seal 重跑；tag 不打到托管 CI。"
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
    "NC-01/02 维持 open：界面完整度 H1–H25 与自由工作台 v2.0 WB1–14 收口须经稳定版人类终审，R36 不代为关闭。",
    "STAGE-4 维持 fail：内部 B1–B4/N=20/回滚/引擎不参与已达成；外部独立性、人类终审与阶段四件稳定治理封存未完成。"
  ],
  "p_items": [
    {
      "id": "P0-1 DECISION-O 原子恢复补正实现",
      "verdict": "pass",
      "closed": True,
      "fact": (
        "实读 engine.py：_decode_body_snapshots 先遍历全部 body 做 get（缺快照 KeyError）与 UTF-8/JSON 解码（非法转带 body_id 的 ValueError），全部成功后才统一写 body.state；"
        "BackpressureEngine.restore 先解码全部 body 快照，再解码总线快照并调用 bus.restore_state（内部在任何流/订阅/账目写入前完成全量校验，DECISION-N 已加固），全部通过后才提交 body.state。"
        "自建探针 raw/probe_r36.py 独立确认：坏 UTF-8/坏 JSON/缺快照拒绝且前序 body 不变；坏总线快照/未知 backpressure 键拒绝且 body 与总线状态不变；合法 roundtrip 状态正确（PROBE_R36_PASS）。"
        "仅 D2/原子性相关语义改动，无放宽/回归/吞异常。"
      ),
      "tests": "新增 2 用例；定向 12 passed；全量 620 passed 0 failed。"
    },
    {
      "id": "P0-2 锁/审批/seal 一致性",
      "verdict": "pass",
      "closed": True,
      "fact": (
        "DECISION-O status=approved；author=lead；approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]，互异非作者；两条 records 均 approved。"
        "engine.py before e003297a…==53b3e57 blob、after 56eb4672…==磁盘==seal；backpressure.py before defa9c0d…==blob、after 2cf630b3…==磁盘；决策文件 sha 5e83df93…4fea341（4459B）。"
        "seal.lock 28 条目与磁盘全等；core/meta/seal/terminal 0 改动；PENDING 0。"
      )
    },
    {
      "id": "P0-3 门禁/测试复跑",
      "verdict": "pass",
      "closed": True,
      "fact": "全量 620 passed 0 failed；定向 12 passed；independence_policy 2 passed；unittest 11 OK；layers/unclassified=[]；first gate 39/0；lock 带基线 LOCK_OK、无基线 fail-closed；independence 15/7/0；ci R1–R7 true；cli mismatches=[]；oracle 15 mutation；t28 13/13；stage3 100/100 all_done；stage4 all_ok。"
    },
    {
      "id": "P0-4 hosted 与 stable-review 证据自洽",
      "verdict": "pass",
      "closed": True,
      "fact": (
        "r36 MANIFEST 11 文件、hosted meta 条目、SR MANIFEST files/key_evidence、CANDIDATE-POINTER 哈希与磁盘全等；复现基线 1645B sha 6b13753f… 与 reproduce-expected 全等；"
        "zip 与散落日志一致；skipped=[]；无绕过/泄露；50571015184 失败如实留档未冒充；签署区空白、MANIFEST signed=false、无代签/预填。"
      )
    },
    {
      "id": "P0-5 外部独立性 / 人类终审 / 阶段四件",
      "verdict": "fail",
      "closed": False,
      "fact": "G1/G2 外部独立性与身份冲突未闭环；REQ-01/11/13/15 fail；NC-01/02 open；STAGE-4 fail；稳定版人类终审未完成。R36 补正为内部健壮性加固，不改变上述外部/人类开放项。",
      "boundary": "内部测试全绿与原子性关闭不构成外部独立复核或稳定版放行；开放项须外部参照方入场 + ≥2 名互异非作者人类签署 + 阶段四件稳定治理封存后再评。"
    }
  ],
  "defects": [
    {
      "id": "D3",
      "severity": "P3",
      "kind": "文档痕迹（非阻断，非锁绕过/非代码缺陷）",
      "location": "v2/evidence/stable-review/STABLE-HUMAN-REVIEW-PACKET.md 第 5、71 行",
      "fact": "packet  prose 将候选标签提交记为 ab9971d；实测 git rev-parse stable-candidate-r36 = 4109f731b0d1b845a527807ab3a9b7c8b16680ec。r36 MANIFEST/meta/pointer/reproduce-expected 均为 4109f73 且哈希自洽，仅 packet 正文候选提交标签滞后。",
      "impact": "不影响锁/审批/测试结论；人类终审前应将 packet 候选提交标签同步为 4109f73 并复核哈希。",
      "residual": "R36 审核不代为改写该文档；记为待人类终审前补正项。"
    }
  ],
  "retained_open": [
    "P2-e G1 外部性", "P2-e G2 身份冲突",
    "REQ-01", "REQ-11", "REQ-13", "REQ-15",
    "NC-01", "NC-02", "STAGE-4", "稳定版人类终审"
  ],
  "revision_history": [
    {"round": "R36", "head": HEAD, "candidate_tag_commit": TAG, "scope": "DECISION-O 引擎/背压引擎快照恢复原子化增量独立审核", "final": "不通过（内部补正关闭；G1/G2、REQ-01/11/13/15、NC-01/02、STAGE-4、稳定版人类终审开放项维持，未软化）"}
  ]
}

progress = {
  "round": "R36 增量独立审核（VERDICT-72）",
  "reviewed_at": "2026-12-20",
  "verdict": "VERDICT-72",
  "head": HEAD,
  "candidate_tag": "stable-candidate-r36",
  "candidate_tag_commit": TAG,
  "final_acceptance": "不通过",
  "verified_requirements": "13/17",
  "green_bodies": "15 常驻+生成业务体；stage3 活部署 100/100、legacy_factory_calls=0；stage4 B3 n=20 all_ok；8 类行为体内部黄金数值向量；V10 探针 30/30 <25ms；R36 定向 12 passed、全量 620 passed。",
  "open_items": [
    "P2-e G1/G2：第二 oracle 与数值黄金均为同仓库/同会话内部来源，外部第三方实现/外部黄金向量仍缺；参照方与审批方身份分离仅落机器规则，完全独立待外部入场。",
    "REQ-01/11/13/15 保留缺口；NC-01/02 完整度收口须稳定版人类终审。",
    "稳定版人类终审未完成（≥2 名互异非作者人类，AI/代理不得代签）；托管候选 head 4109f73，post-tag 提交 767ad53 未在托管重跑。",
    "STAGE-4 内部 B1–B4/N=20/回滚/引擎不参与已达成；外部独立性、人类终审与阶段四件稳定封存未完成。"
  ],
  "p0_summary": "P0-1 原子恢复实现通过；P0-2 锁/审批/seal 一致通过；P0-3 门禁复跑通过；P0-4 证据自洽通过；P0-5 外部/人类/阶段开放项 fail 维持。",
  "r35_reference": "VERDICT-71 / R35 审核包仅作只读引用，本轮独立核验不沿用其结论。"
}

stage = {
  "stages": [
    {"stage": "STAGE-0", "verdict": "pass", "gaps": [], "sub": ["P0-1 行数达标；全量 pytest 620 passed 0 failed；lock 带基线 LOCK_OK、PENDING 0；DECISION-O 双签；冻结层 0 改动。边界：稳定版人类终审仍开放。"]},
    {"stage": "STAGE-1", "verdict": "pass", "gaps": [], "sub": ["source→calc→sink 纵向打通；bootstrap 15/15 all_ok、body 15 / stream 20、l1_regen_equal。删除检验见 STAGE-2/3（six 100/100）。"]},
    {"stage": "STAGE-2", "verdict": "pass", "gaps": ["残差（非阻断）：signal_pool 子体 delay/drain 内联未单独注册进引擎（P1-E，已列 KNOWN-RESIDUALS）；外部独立实现/外部黄金向量未取得（P2-e G1/G2 保留）。"], "sub": ["协议覆盖/生成/模块开关/同源用例全绿；T2-8 13/13、discrimination true、spec_oracle true；loader 偏好生成、codegen 不回落手写注册表；six 100/100；8 类行为体内部黄金数值向量。"]},
    {"stage": "STAGE-3", "verdict": "pass", "gaps": [], "sub": ["活部署 live_effect_observed 100/100；R1–R7 true；100 模板从生成模块加载；done_six=100、all_done=true。"]},
    {"stage": "STAGE-4", "verdict": "fail", "gaps": [
      "T2-8 外部独立参照/外部黄金向量未取得（P2-e G1/G2 保留；G3 内部数值向量已补）；内部等价不等同外部独立语义复核。稳定版人类终审未完成；阶段四件汇报未在稳定治理下封存。",
      "R36 托管：main CI 50571429570 8/8、v2-seal 50571429561 16/16 success，head 4109f73；tag CI 50571432395 / tag v2-seal 50571432379 success；中途 ab9971d v2-seal 50571015184 因清单 seal 哈希未同步失败，已由 4109f73 修复并留档。"], "sub": ["bootstrap 证据达成；stage4 20 子进程独立自举+真回滚、哈希全等、rollback_ok=true、rollback_tree_identical=true、engine_participates=false、all_ok=true。"]}
  ]
}

for name, obj in [("verdict.json", verdict), ("progress.json", progress), ("stage-ledger.json", stage)]:
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2); f.write("\n")
print("verdict/progress/stage written")
