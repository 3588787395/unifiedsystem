#!/usr/bin/env python3
"""Build R34 verdict.json / progress.json / stage-ledger.json."""
from __future__ import annotations
import json, os, hashlib

BASE = "/home/user/Doubao/chats/38461119290187010/unifiedsystem"
OUT = os.path.join(BASE, "v2/evidence/audit/reviewer-20261220-r34")
os.makedirs(OUT, exist_ok=True)

def sha(p):
    h = hashlib.sha256(); h.update(open(p, "rb").read()); return h.hexdigest()

HEAD = "2e1a371da4a6ed2ec35fe725ecae77c3479098ad"
TAG_COMMIT = "ea2645d05697a25c4f49913d95d44f8734e3a117"

verdict = {
  "review_round": "R34",
  "reviewed_at": "2026-12-20",
  "reviewer": "fixed-reviewer-agent (AI, 非人类审批人；不代签、不 seal、不伪造外部第三方)",
  "head": HEAD,
  "candidate_tag": "stable-candidate-r34",
  "candidate_tag_commit": TAG_COMMIT,
  "head_chain": "2e1a371 ← ea2645d ← b1bcc15 ← f725b78",
  "boundary_note": (
    "审核基准 committed HEAD 2e1a371；代码候选 tag stable-candidate-r34 = ea2645d。"
    "git diff --name-status f725b78..2e1a371 共 52 文件：DECISION-M 7 实现文件（engine/{timer,envelope,bus,engine,snapshot}.py、runtime/backpressure.py、evolution.py）"
    "+ 新增 v2/tests/test_r34_self_hardening.py + 测试/证据/文档/锁/DECISION-M/stable-review/r34 hosted 同步。"
    "冻结层 diff（v2/core v2/meta v2/seal v2/terminal）= 0 行；engine 5 文件均在 DECISION-M changed_files 内。"
    "diff 中无历史 VERDICT、无旧审核包改动、无其他 DECISION；seal.lock.json 更新至 R34 after 哈希且与磁盘全等。"
    "本审核产出仅为 reviewer-20261220-r34/ 目录与 VERDICT-70 裁决书；未改实现/文档/锁/审批/历史 VERDICT/旧审核包，未代签、未 seal。"
  ),
  "method": (
    "严格二元（通过/不通过）；不采信主代理结论，全部实跑并落原始日志到 raw/。独立复核 HEAD/tag 关系、git status clean、diff 范围、冻结层改动、"
    "DECISION-M 状态/双签互异非作者/approval_records/seal 字段与 7 文件 sha256_after==磁盘==seal；独立复跑全量 pytest、unittest、layers、first gate、"
    "lock 带基线/无基线 fail-closed、independence_check、ci R1–R7、verify_external_vectors、cli verify、bootstrap_probe、independent_oracle、t28、stage3、stage4；"
    "干净克隆 env -i 复跑 reproduce.sh 并规范化对照基线；实读 diff+代码做边界 fail-closed/深拷贝/类型/账目守恒/绕过/回归/吞异常审查；"
    "逐项核验 hosted 9 文件+meta 与 stable-review 包自洽性。证据不足/未执行/未独立复核即判不通过并写精确缺口；禁‘有条件通过/证据级达成’。"
  ),
  "final_verdict": "不通过",
  "final_verdict_label": "不通过 / 不合格",
  "audit_scope": (
    "R34 增量：DECISION-M 7 文件自硬化（timer/envelope/bus/engine/snapshot/backpressure/evolution + AuditChain.verify）、"
    "新增 test_r34_self_hardening.py、r34 hosted 证据与 stable-review 包同步；沿用 R32/R33 台账逐条复核，open/fail 项维持不软化。"
  ),
  "measured": {
    "pytest_full": "本地全量 v2/tests 独立复跑：617 passed, 0 failed in 179.77s（0:02:59），exit 0（raw/pytest-full.log）。定向 test_r34_self_hardening.py 9 passed in 0.10s（raw/targeted-r34.log）。",
    "unittest_discover": "discover -s v2/tests：Ran 11 tests in 2.942s，OK，exit 0（raw/unittest.log）。",
    "layers": "L1 12 / L2 3 / L3 7 / L4 36 / L5 3，unclassified=[]，exit 0（raw/layers.log）。",
    "first_gate": "ok=true，checked=39，violations=[]，exit 0（raw/first-gate.log）。",
    "lock": "带基线 V2_BASELINE_LOCK=v2/evidence/r24/base-lock-before-r24.json：LOCK_OK exit 0（raw/lock-status.log）；无基线 env -u V2_BASELINE_LOCK：fail-closed exit 1（raw/lock-no-baseline.log）。基线锁 sha256 6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890；PENDING-APPROVALS items=[]；seal.lock.json sha256 c79c4b71bc909b554933667d7f7f6c3d8752f56c6a0a32c8c9c74a12db2958d5（2793B）。",
    "independence": "independence_check：ok=true，decisions_checked=13，issues=[]，exit 0（raw/independence.log）；r34 independence-check.json approved_checked=5。",
    "ci_r1_r7": "R1–R7 全部 true，ok=true，exit 0（raw/ci-r1r7.log）。",
    "external_vectors": "verify_external_vectors.py --no-write：status=WAITING_EXTERNAL_INPUT，ok=false，checks_total=null，exit 0（raw/ext-vectors.log）。",
    "cli_verify": "cli.py verify：ok=true，mismatches=[]，exit 0（raw/cli-verify.log）。",
    "bootstrap": "runtime_load 15/15 all_ok，body_count=15，stream_count=20，l1_regen_equal=true，engine_participates=false，body_shape_errors=[]（raw/bootstrap.log）。",
    "independent_oracle": "stdlib-only oracle：ok=true，generated_count=15，mutation_detected=true（raw/oracle.log）。",
    "t28_behavior": "total 13，matched 13，exact_state 13，all_equivalent=true；discrimination_self_test=true，spec_oracle_ok=true（raw/t28.log）。",
    "stage3": "templates_total=100，templates_live_effect_observed=100，templates_done_six=100，legacy_factory_calls=0，all_done=true，exit 0（raw/stage3.log）。",
    "stage4": "B3 n=20，L1/behavior 哈希全等，rollback_ok=true，rollback_tree_identical=true，engine_participates=false，all_ok=true，exit 0（raw/stage4.log）。",
    "clean_clone_reproduce": (
      "git clone 至 /tmp/r34_clone_audit，checkout ea2645d；env -i PATH=/opt/python3.12/bin:/usr/local/bin:/usr/bin:/bin HOME=/tmp/r34home "
      "PYTHONUSERBASE=/home/user/.local LANG=C.UTF-8 先装钩子再跑 reproduce.sh：lock_rc=0、unittest_rc=0（Ran 11）、layers_rc=0、independence_rc=0、"
      "external_ref_rc=0（WAITING_EXTERNAL_INPUT）、v10_rc=0（30 轮 median 6.6819 / p95 7.1307 / max 7.341 ms，all_under_limit，attempt 1，25ms 门限未放宽）、"
      "pytest_rc=0（617 passed in 88.53s）。规范化输出 1645B、sha256 188c4d1104cee438bff7f40f0953871dc037c4fb6c86f3382f7a689baafdb087，与 reproduce-expected.json 基线全等（raw/reproduce-cleanclone.log、raw/reproduce-normalized.txt）。"
    ),
    "hosted": (
      "r34/hosted/ 9 文件（8 证据 + hosted-evidence-meta.json）sha256/bytes 与 meta、r34 MANIFEST 全等（mismatch=[]）。CI run 50560490030（head ea2645d，push/main，completed/success，job verify 8/8 success）；"
      "v2-seal run 50560490015（同 head，push/main，completed/success，job seal 16/16 success）。seal 日志 617 passed in 79.63s、Ran 11 OK、layers L1 12/…/L5 3 unclassified=[]、checked 39 violations=[]、R1–R7 true、stage3 100/100、stage4 B3_n=20 rollback_ok all_ok。"
      "两 zip 主条目与散落日志字节全等（CI 13721B=13721B sha 1cbead6e…；seal 62747B=62747B sha f4882b90…）。无 continue-on-error/|| true/set +e；无 ghp_/github_pat_/PRIVATE KEY/Authorization Bearer 泄露。"
      "tag 推送 v2-seal 50560723738 在 new-tag zero-base 上 fail-closed 属预期（CI tag push 50560723684 success），meta/README 如实记明，未冒充候选 main run。"
    ),
    "hosted_limit": "仅核验本地下载件，未联网回拉服务端 run 结论；候选 head 为 ea2645d，post-tag docs/evidence 提交 2e1a371 本身未在托管 CI/v2-seal 重跑；tag 不打到托管 CI。"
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
    "REQ-01/11/13/15 维持 fail/open：阶段0 完整闭环依赖外部对照与稳定治理封存、四入口一致性缺外部对照、阶段四件封存未在稳定治理下完成、交易域业务语义缺外部黄金场景；稳定版人类终审未完成。",
    "NC-01/02 维持 open：界面完整度 H1–H25 与自由设计工作台 v2.0 WB1–14 收口须经稳定版人类终审，R34 不代为关闭。",
    "STAGE-4 维持 fail：内部 B1–B4/N=20/回滚/引擎不参与已达成；外部独立性与人类终审、阶段四件稳定治理封存未完成；内部等价不等同外部独立语义复核。"
  ],
  "p_items": [
    {
      "id": "P0-1 R34 自硬化实现边界 fail-closed",
      "verdict": "pass",
      "closed": True,
      "fact": (
        "实读 f725b78..2e1a371 diff 与 7 文件源码：timer 拒绝非有限/布尔/非数值/NaN 定时参数与非法时钟，step 非法时钟 raise ValueError 不吞异常；"
        "envelope 校验 kind/subject 非空字符串、ts 有限数值非布尔、payload/meta 字典并 deepcopy 深隔离输入；bus/backpressure 校验流 name、capacity/pendingCapacity 正整数非布尔、背压策略集合、空订阅者、非字典事件（BackpressureStream.push 计数前拒非 dict，含满队列分支账目不变）、未注册流 fail-closed；"
        "engine/BackpressureEngine.deliver 以 tuple 快照订阅表，未注册订阅者 KeyError 在计数前抛出；snapshot put 严格 body_id/version 非空字符串、bytes/bytearray 隔离，get 返回 bytes 拷贝；"
        "backpressure restore_state 全量校验流集合/字段/列表/字典元素/队列边界/计数非负整数非布尔/账目守恒 pushed==sent+len(pending)+dropped/订阅者非空字符串去重，空订阅表精确恢复；"
        "AuditChain.verify 二进制安全读取，非法 UTF-8/截断多字节/坏 JSON/非对象记录返回 ok=false+problems 不崩溃。未发现吞异常、既有合法语义放宽或 second-oracle/外部包夹带。"
      ),
      "tests": "新测 9 用例覆盖上述边界；定向 9 passed；全量 617 passed 0 failed。"
    },
    {
      "id": "P0-2 锁/审批/seal 一致性",
      "verdict": "pass",
      "closed": True,
      "fact": (
        "DECISION-M status=approved；author=lead；approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]，互异且非作者；approval_records 两条均 approved。"
        "7 文件 sha256_before 与 f725b78 blob 全等；sha256_after 与当前磁盘全等；engine 5 文件 after 与 seal.lock.json 全等；seal 全部 7 组条目与磁盘全等，core/meta/seal/terminal 冻结层 0 改动。PENDING items=[]。"
      ),
      "non_blocking_defects": [
        {
          "id": "D1", "severity": "P3 治理痕迹/文档",
          "location": "v2/locks/decisions/DECISION-M-r34-self-hardening.json · approval_note",
          "evidence": "approval_note 自述决策文件 sha256 980612ecff010a0777ae27ac935477c0d01d8ac177bb5959e4227ab76269b06e；提交内决策文件实际 sha256 a58ab59f8ad2f597b8841cd2ff0a81c64b5e981a91226b0d2485349ef27e2428（stable-review MANIFEST key_evidence 记录值与磁盘一致）；980612ec 未出现在任何历史 blob，常规序列化变体亦不匹配。",
          "impact": "不构成锁绕过或代码缺陷：_decision_problems 校验审批人互异/非作者/status，after 哈希与磁盘、seal 全等；属审批自述指纹留档不一致，建议补正决策文件自述哈希或重签留档。"
        },
        {
          "id": "D2", "severity": "P3 残余加固",
          "location": "v2/runtime/backpressure.py · BackpressureBus.restore_state（backpressure 字典键归属）",
          "evidence": "restore_state 仅校验 backpressure 字典值为非负整数，未校验键是否属于已声明流；损坏/恶意快照注入未知 backpressure 键会被容忍。",
          "impact": "不影响合法账目守恒、快照恢复与既有行为；属可选加固，非 P0 阻断。"
        }
      ]
    },
    {
      "id": "P0-3 门禁/测试复跑",
      "verdict": "pass",
      "closed": True,
      "fact": "全量 pytest 617 passed 0 failed exit 0；unittest 11 OK；layers/unclassified=[]；first gate checked 39 violations=[]；lock 带基线 LOCK_OK、无基线 fail-closed exit 1；independence 13 issues=[]；ci R1–R7 true；cli verify mismatches=[]；oracle 15 mutation_detected=true；t28 13/13；stage3 100/100 all_done；stage4 B3 n=20 all_ok。"
    },
    {
      "id": "P0-4 hosted 与 stable-review 证据自洽",
      "verdict": "pass",
      "closed": True,
      "fact": (
        "r34 MANIFEST 11 文件 sha/bytes 与磁盘全等；hosted meta 8 文件全等；stable-review MANIFEST files/key_evidence 与磁盘全等；CANDIDATE-POINTER seal_lock/manifest/reproduce_expected 哈希与实测一致；"
        "reproduce-baseline-normalized.txt 1645B sha 188c4d11… 与 reproduce-expected.json 一致；clean-clone 规范化输出与基线全等；候选 ea2645d、CI 50560490030、v2-seal 50560490015、tag run 50560723738 fail-closed、617 passed、seal sha、pointer/manifest/hosted sha/bytes/zip 一致性全部核实；"
        "skipped=[]；无 continue-on-error/|| true/凭据泄露；tag 不打到托管 CI 且文档如实说明；MANIFEST status=DRAFT、signed=false；人类签署区空白，无代签/预填/signed=true。"
      )
    },
    {
      "id": "P0-5 外部独立性 / 人类终审 / 阶段四件",
      "verdict": "fail",
      "closed": False,
      "fact": "G1 外部性 open、G2 身份冲突 open；REQ-01/11/13/15 fail；NC-01/02 open；STAGE-4 fail；稳定版人类终审未完成。R34 自硬化为内部健壮性加固，不改变上述外部/人类开放项。",
      "boundary": "内部测试全绿与自硬化通过不构成外部独立复核或稳定版放行；开放项须外部参照方入场 + ≥2 名互异非作者人类签署 + 阶段四件稳定治理封存后再评。"
    }
  ],
  "retained_open": [
    "P2-e G1 外部性", "P2-e G2 身份冲突",
    "REQ-01", "REQ-11", "REQ-13", "REQ-15",
    "NC-01", "NC-02", "STAGE-4", "稳定版人类终审"
  ],
  "r34_defects": ["D1 P3 审批自述决策文件指纹与提交文件不符", "D2 P3 restore_state backpressure 键归属未校验（残余加固）"],
  "revision_history": [
    {"round": "R34", "head": HEAD, "candidate_tag_commit": TAG_COMMIT, "scope": "DECISION-M 自硬化 7 文件 + 新测 + r34 hosted/stable-review 同步增量独立审核", "final": "不通过（自硬化/锁/门禁/证据自洽 P0 通过；G1/G2、REQ-01/11/13/15、NC-01/02、STAGE-4、稳定版人类终审开放项维持，未软化）"}
  ]
}

progress = {
  "round": "R34 增量独立审核（VERDICT-70）",
  "reviewed_at": "2026-12-20",
  "verdict": "VERDICT-70",
  "head": HEAD,
  "candidate_tag": "stable-candidate-r34",
  "candidate_tag_commit": TAG_COMMIT,
  "final_acceptance": "不通过",
  "verified_requirements": "13/17",
  "green_bodies": "15 常驻+生成业务体；stage3 活部署 100/100、legacy_factory_calls=0；stage4 B3 n=20 all_ok；8 类行为体内部黄金数值向量；V10 探针 30/30 <25ms；R34 新测 9 passed、全量 617 passed。",
  "open_items": [
    "P2-e G1/G2：第二 oracle 与数值黄金均为同仓库/同会话内部来源，外部第三方实现/外部黄金向量仍缺；参照方与审批方身份分离仅落机器规则，完全独立待外部入场。",
    "REQ-01/11/13/15 保留缺口；NC-01/02 完整度收口须稳定版人类终审。",
    "稳定版人类终审未完成（≥2 名互异非作者人类，AI/代理不得代签）；托管候选 head ea2645d，post-tag 文档/证据提交 2e1a371 未在托管 CI/v2-seal 重跑。",
    "STAGE-4 内部 B1–B4/N=20/回滚/引擎不参与已达成；外部独立性、人类终审与阶段四件稳定封存未完成。"
  ],
  "p0_summary": "P0-1 自硬化边界 fail-closed 通过；P0-2 锁/审批/seal 一致通过（D1/D2 两项 P3 非阻断）；P0-3 门禁复跑通过；P0-4 证据自洽通过；P0-5 外部/人类/阶段开放项 fail 维持。",
  "r33_reference": "VERDICT-69 / R33 台账仅作只读引用，本轮独立核验不沿用其结论。"
}

stage = {
  "stages": [
    {"stage": "STAGE-0", "verdict": "pass", "gaps": [],
     "sub": ["P0-1 手写核心行数达标；全量 pytest 617 passed 0 failed；lock 带基线 LOCK_OK、PENDING 0；DECISION-M approved 双签；冻结层 0 改动。边界：稳定版人类终审仍开放。"]},
    {"stage": "STAGE-1", "verdict": "pass", "gaps": [],
     "sub": ["source→calc→sink 纵向打通；bootstrap_probe runtime_load 15/15 all_ok、body_count=15、stream_count=20、l1_regen_equal=true。删除检验见 STAGE-2/3（six_6=100/100）。"]},
    {"stage": "STAGE-2", "verdict": "pass", "gaps": ["残差（非阻断）：signal_pool 子体 delay/drain 内联未单独注册进引擎（P1-E，已列 KNOWN-RESIDUALS）；外部独立实现/外部黄金向量未取得（P2-e G1/G2 保留）。"],
     "sub": ["协议覆盖/生成/模块开关/同源用例本轮全绿；T2-8 13/13、discrimination true、spec_oracle true；loader 偏好生成、codegen 不回落手写注册表；删除检验 six_6=100/100；8 类行为体内部黄金数值向量。"]},
    {"stage": "STAGE-3", "verdict": "pass", "gaps": [],
     "sub": ["活部署 live_effect_observed 100/100；R1–R7 true；100 模板从生成模块加载；templates_done_six=100、all_done=true。"]},
    {"stage": "STAGE-4", "verdict": "fail", "gaps": [
      "T2-8 外部独立参照/外部黄金向量未取得（P2-e G1/G2 保留；G3 内部数值向量已补）；内部等价不等同外部独立语义复核。稳定版人类终审未完成；阶段四件汇报未在稳定治理下封存。",
      "R34 托管：main CI 50560490030 8/8、v2-seal 50560490015 16/16 success，head ea2645d；tag-push v2-seal 50560723738 在 new-tag zero-base fail-closed 属预期，非候选 main run。"],
     "sub": ["bootstrap_probe 证据达成；stage4 20 子进程独立自举+真回滚、哈希全等、rollback_ok=true、rollback_tree_identical=true、engine_participates=false、all_ok=true。"]}
  ]
}

for name, obj in [("verdict.json", verdict), ("progress.json", progress), ("stage-ledger.json", stage)]:
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2); f.write("\n")
print("verdict/progress/stage written")
