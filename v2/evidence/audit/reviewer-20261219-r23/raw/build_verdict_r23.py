"""R23 verdict.json / progress.json 生成。"""
from __future__ import annotations
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[5]
R23 = ROOT / "v2/evidence/audit/reviewer-20261219-r23"
def load(n): return json.loads((R23 / f"{n}.json").read_text(encoding="utf-8"))
cl=load("constraints-ledger"); rl=load("requirements-ledger"); hw=load("hwb-ledger"); nc=load("nc-ledger"); st=load("stage-ledger")

def pl(lst): return sum(x["verdict"]=="pass" for x in lst), sum(x["verdict"]=="fail" for x in lst)
cp,cf=pl(cl["constraints"]); rp,rf=pl(rl["requirements"]); hp,hf=pl(hw["H"]); wp,wf=pl(hw["WB"])
nc_closed=sum(x["closed"] for x in nc["ncs"]); nc_open=len(nc["ncs"])-nc_closed

counts={"requirements_pass":rp,"requirements_fail":rf,"constraints_pass":cp,"constraints_fail":cf,
 "H_total":len(hw["H"]),"H_pass":hp,"H_fail":hf,"WB_total":len(hw["WB"]),"WB_pass":wp,"WB_fail":wf,
 "nc_total":len(nc["ncs"]),"nc_closed":nc_closed,"nc_open":nc_open}

p_items=[
 {"id":"P0-1 / NC-08（规范 §9 P0-6 结界上锁）","verdict":"fail","closed":False,
  "fact":"R23 复核：lock.py status exit 1 / LOCK_MISMATCH 12；三单 pending（A-form-bit-order / B-ui-forced-visualization / C-module-switch-compile-elimination-syncviz），approvers=[]、无 signer；seal.lock.json sha 6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890、PENDING-APPROVALS.json sha 3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5 未变；未 seal，未伪造审批/签名。",
  "impact":"上锁/治理封存门禁红；不得宣布阶段通过或治理封存。",
  "reopen":"人类书面审批（≥2 人、互异、非作者）闭环后 lock.py seal 重封并重跑故意违规测试。"},
 {"id":"P2-c（托管 v2-seal 门禁）","verdict":"fail","closed":False,
  "fact":"托管最新运行仍针对 48e38b108a666d47136f3cdfc568900ee6233480：CI run 50443001372 completed/success；v2-seal run 50443001375 completed/failure，第 6 步结界锁校验 failure（12 项锁差量），第 7–12 步 loc/pytest/分层先测/R1–R7/stage3/stage4 全部 skipped。HEAD 9c1531c 未重跑托管；无 hosted-r18…r23 目录。",
  "impact":"托管门禁未在当前 HEAD 上取得独立绿证。",
  "reopen":"在 9c1531c（及后续生产提交）触发托管 CI/v2-seal 全步骤通过并留存 run 证据。"},
 {"id":"P2-e（T2-8 独立性保留）","verdict":"fail","closed":False,
  "fact":"T2-8 行为等价 13/13 matched、exact_state 13、all_equivalent=true、discrimination_self_test=true、spec_oracle_ok=true；对照为库内 legacy baseline，非外部第三方；合成事件由同一工具生成。外部独立参照实现/黄金向量仍未取得。",
  "independence":"内部等价与独立规范 oracle 不替代外部独立语义复核。",
  "impact":"四入口/行为语义未经外部独立来源复核。",
  "reopen":"引入外部第三方独立参照实现或黄金向量并完成对照，记录偏差与结论。"},
]

blocking=[
 "P0-1/NC-08：lock exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]、无 signer；seal.lock.json 与 PENDING-APPROVALS.json sha 未变；seal 未执行，未伪造审批/签名。",
 "P2-c：托管最新运行针对 48e38b1：CI 50443001372 success；v2-seal 50443001375 failure step6（12 锁差量），7–12 skipped；9c1531c 未重跑托管。",
 "P2-e：13/13 等价、discrimination 5/5、spec oracle 通过；对照为库内 legacy baseline，外部独立参照/黄金向量仍缺。",
]

r22_to_r23={
 "closed":["L2","L10","M4","M5","M6","M7","T1","C1","T6","C4"],
 "retained_open":["G6","REQ-01","REQ-04","REQ-09","REQ-11","REQ-13","REQ-15","NC-01","NC-02","NC-07","NC-08"],
 "downgraded":[],
 "corrected":"R22 复现 six_6=0/100 为 hot_sync 删除追踪缺陷；R23 修复后 six_6=100/100、all_done=true，stage3 删除检验恢复；R22 已记录的 six_6=0 结论不作沿用。",
}

verdict={
 "review_round":"R23","reviewed_at":"2026-12-19","reviewer":"fixed-reviewer-agent (AI, 非人类审批人)",
 "head":"9c1531c119b09edae87c6ff34a721fcbdf5ad7f1","head_parent":"82642c20f4891f639468f1245f757d4f71d978ae",
 "production_head":"9c1531c119b09edae87c6ff34a721fcbdf5ad7f1","production_head_parent":"82642c20f4891f639468f1245f757d4f71d978ae",
 "head_grandparent":"38009eddb67b73eda0845d12b53e3273460e7a08",
 "boundary_note":"工作树除本 reviewer 目录外，仅有探针重生成证据文件（未提交）；v2/engine 对 82642c2 diff 0 行；旧 VERDICT-55/56/57/58 只读保留，未改写。",
 "method":"严格二元（通过/不通过）；不继承 R22 结论；关键命令独立复跑；证据不足/未执行/未独立复核即判不通过并写精确缺口+影响+复验条件。不代签、不 seal、不改生产实现/锁/审批/历史裁决。",
 "final_verdict":"不通过","final_verdict_label":"不通过 / 不合格",
 "measured":{
   "pytest_full":"595 passed / 1 failed（exit 1）；唯一失败 test_designer_api.py::test_http_designer_audit_publish_routes 为端口绑定冲突（18970 被占用），隔离复跑 3 passed；R22 的 4 项 stage3 all_done 失败均已不在 FAILED 列表。",
   "governance":"126 passed（exit 0）：governance/lock_outside_files/lock_rework/lock_trust_root/r20_governance_gates/formation_block。",
   "unittest_discover":"11 tests OK（exit 0）。",
   "lock":"exit 1，LOCK_MISMATCH 12；三单 pending、approvers=[]、无 signer；未 seal。",
   "verify_artifacts":"exit 0，0 不一致；引擎基线九文件 sha256 全等；cli.py verify mismatches=[]。",
   "ci_r1_r7":"R1–R7 全部 true。",
   "loc":"engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标。",
   "layers":"L1 7/L2 3/L3 6/L4 36/L5 3，unclassified=[]。",
   "first_gate":"checked 27，violations=[]（0 违规）。",
   "bootstrap":"runtime_load 15/15 all_ok，body_count=15，stream_count=20，l1_regen_equal=true，engine_participates=false，validates_self=true，body_shape_errors=[]，rejects_invalid=true。",
   "stage3":"templates_total=100，live_effect_observed=100（85 event+15 sink），legacy_factory_calls=0，loaded_from_generated_module=100，six_6_delete_keeps_others_run=100，templates_done_six=100，all_done=true；delete_sweep removed_from_engine/others_still_registered 均 100。",
   "stage4":"B3 n=20，L1/behavior 哈希全等，rollback_ok=true，rollback_tree_identical=true，engine_participates=false，all_ok=true。",
   "t28_behavior":"total 13，matched 13，exact_state 13，all_equivalent=true；discrimination_self_test=true，spec_oracle_ok=true。",
   "ui_e2e":"真实 Chromium headless，18 步全 true，engine_errors=[]，outputs_count=26，sink_frames=3，4 张 1440×900 PNG。",
   "v10":"30 轮 median 4.9458 / p95 5.3383 / max 5.434 ms，all_under_limit=true（<25ms）。",
   "hosted":"最新托管仍针对 48e38b1；CI 50443001372 success，v2-seal 50443001375 failure step6，7–12 skipped；9c1531c 未重跑托管。",
 },
 "counts":counts,"blocking_items":blocking,"p_items":p_items,"r22_to_r23":r22_to_r23,
}
(R23/"verdict.json").write_text(json.dumps(verdict,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

progress={
 "round":"R23 严格复审","reviewed_at":"2026-12-19","verdict":"VERDICT-59",
 "head":"9c1531c119b09edae87c6ff34a721fcbdf5ad7f1","production_head":"9c1531c119b09edae87c6ff34a721fcbdf5ad7f1",
 "final_acceptance":"不通过","verified_requirements":f"{rp}/17",
 "green_bodies":"15 常驻+生成业务体；stage3 活部署 live_effect 100/100、six_6=100/100、all_done=true；浏览器 E2E 新体 probe.ui_r18 进引擎、sink 收帧 3",
 "open_items":[
   "lock exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]、无 signer；seal.lock/PENDING-APPROVALS sha 未变；seal 未执行。",
   "托管最新运行针对 48e38b1：CI 50443001372 success；v2-seal 50443001375 failure step6（12 锁差量），7–12 skipped；9c1531c 未重跑托管。",
   "13/13 matched、exact_state 13、all_equivalent=true；discrimination_self_test=true；spec_oracle_ok=true。对照为库内 legacy baseline，非外部第三方；外部独立参照/黄金向量仍缺。"],
 "p2e_verdict":"未关闭（保留）：行为等价于库内 legacy 基线，已补变异分辨力负向自检+独立规范 oracle；外部独立实现/黄金向量仍未取得。",
 "r22_reference":"VERDICT-58 / R22 台账仅作只读引用，本轮独立复跑不沿用其结论。",
}
(R23/"progress.json").write_text(json.dumps(progress,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("counts",counts)
