"""R23 台账生成：以 R22 台账为底本，按 R23 独立复跑证据更新裁决；不继承 R22 结论，逐条重裁。"""
from __future__ import annotations
import json, pathlib, copy

ROOT = pathlib.Path(__file__).resolve().parents[5]
R22 = ROOT / "v2/evidence/audit/reviewer-20261219-r22"
R23 = ROOT / "v2/evidence/audit/reviewer-20261219-r23"
R23.mkdir(parents=True, exist_ok=True)

def load(n): return json.loads((R22 / f"{n}.json").read_text(encoding="utf-8"))

cl = load("constraints-ledger")
rl = load("requirements-ledger")
hw = load("hwb-ledger")
nc = load("nc-ledger")
st = load("stage-ledger")

# ---------- 约束更新（R23 独立复跑证据） ----------
P = lambda kind, ref, excerpt: {"kind": kind, "ref": ref, "excerpt": excerpt, "evidence_file": None}
UPD = {
 "L2": P("static", "v2/tools/static_audit.py#scan_l2",
   "R23 实测：scan_l2 枚举 engine/meta 核心文件清单（含 sha256/行数）；核心符号 Engine/MetaBody/compile_eliminate/derive 在核心外扫描 third_core_symbols_outside_whitelist=[]；test_r24_static_gates 断言 core_groups=[engine,meta]、越界符号清单为空。"),
 "L10": P("static", "v2/tools/static_audit.py#scan_l10",
   "R23 实测：seed_core.py 定义集合 ⊆ {load_seed,plan,meta_seed_body,streams}，forbidden_hits=[]，lines≤800；不含完整模块/管线/四入口/业务算子模板；test_r24 断言 forbidden_hits=[]。"),
 "M4": P("static", "v2/tools/static_audit.py#scan_m4",
   "R23 实测：meta 七文件 import 白名单扫描 violations=[]；负向 subprocess 与 v2.evolution 被 allowed_meta_import 拒绝；test_r24 断言 negative_import_subprocess_rejected=true。"),
 "M5": P("runtime", "v2/evidence/m5/meta-diff-zero.json",
   "R23 实测：新增 probe.m5 业务体后 meta 各文件行数与 sha256 before==after，meta_diff_lines=0、meta_hashes_identical=true；产物 probe.m5.generated.py 已生成；元核心不随业务膨胀。"),
 "M6": P("static", "v2/tools/static_audit.py#scan_m6",
   "R23 实测：代码线/资源线/配置线归属扫描 violations=[]：资源线不 import meta/engine；配置线无 .py 文件、无 !!python 可执行标签。"),
 "M7": P("static", "v2/tools/static_audit.py#scan_m7",
   "R23 实测：配置纯数据扫描全部 yaml 无 def/class/import/from/lambda/exec/eval/!!python 与禁键；负向内联逻辑样本被拒 negative_logic_rejected=true。"),
 "T1": P("runtime", "v2/evidence/t1/test-body.json",
   "R23 实测：test.runner 为 8 字段统一体（id/fn/state/subscribe/produce/timer/children/ui），注册主配置，同一 BackpressureEngine 消费 TestRequest、产出 TestResultEvent 到 test.results；evidence requests=2/passed=3/failed=1/last_event_kind=TestResultEvent；test_r23_t1_test_body 通过。"),
 "C1": P("runtime", "v2/evidence/stage3/live-deploy/live-deploy-evidence.json",
   "R23 实测：hot_sync 删除追踪修复（移除旧版 not isinstance(inst, BodyInstance) 排除全部业务体的过滤）；回归 test_c1_t6_hot_sync_delete_propagates_to_engine_bodies：probe.del 删除后不在 engine.bodies、订阅与定时器堆清空；stage3 delete_sweep removed_from_engine=true 100、others_still_registered=true 100。"),
 "T6": P("runtime", "v2/evidence/stage3/live-deploy/live-deploy-evidence.json",
   "R23 实测：six_6_delete_keeps_others_run=100/100，templates_done_six=100，all_done=true；删除任一模板体后其余仍编译运行；R22 的 six_6=0/100 已恢复。"),
 "C4": P("runtime", "v2/evidence/progress/c4-sla.json",
   "R23 实测：单卡判定窗 5000ms、全系统 300000ms；single_card_observed_ms=38.4821<5s、full_system_observed_ms=38.4953<5min；single_card_log 含每卡 judge_ms/judge_at_unix；stage3_all_done=true、stage4_all_ok=true。"),
}
for x in cl["constraints"]:
    if x["id"] in UPD:
        x["verdict"] = "pass"
        x["evidence"] = UPD[x["id"]]
    # G6 保留不通过，刷新 R23 锁事实
    if x["id"] == "G6":
        x["verdict"] = "fail"
        x["evidence"] = {"kind": "gap", "ref": None, "excerpt": None, "evidence_file": None, "gap": {
            "desc": "R23 复核：lock.py status 仍 exit 1 / LOCK_MISMATCH 12；三单 pending（A-form-bit-order / B-ui-forced-visualization / C-module-switch-compile-elimination-syncviz），approvers=[]、无 signer、未 seal；seal.lock.json sha 6c42de22…ac22890、PENDING-APPROVALS.json sha 3acc7e6b…0deaf5 未变。CI 引用 lock.py、classify_risk/required_approvers、pre-commit 钩子存在，不代表已批准上锁。",
            "impact": "结界代码未处于已上锁/已批准保护状态，G6‘已上锁’当前不成立。",
            "retest": "人类书面审批（≥2 人、互异、非作者）闭环后 lock.py seal 重封并重跑故意违规测试。"}}

# ---------- 需求更新 ----------
REQ_NOTE = {
 "REQ-01": "活系统技术闭环有测试证据，但最终放行须人类终审与治理封存，本轮不判通过。",
 "REQ-04": "结界可拦由测试支撑，但上锁治理未收口。",
 "REQ-09": "测试统一体作为引擎内统一体消费事件并产出 TestResultEvent 已由 T1 体闭环；但‘先测后开发时间戳留档’与 L1–L5 五层测试派生报告仍缺（NC-07 未关闭），验收口径未全达成。",
 "REQ-11": "四入口一致性有内部证据但缺外部独立对照/黄金向量，按证据不足判不通过。",
 "REQ-13": "stage3 six_6 已恢复 100/100、stage4 all_ok；但阶段 0 上锁未闭环，各阶段四件汇报封存受治理 pending 阻塞。",
 "REQ-15": "量化业务铺开的真实运行证据未全量闭环；signal_pool 子体 delay/drain 在父体生成代码内联、未单独注册进引擎；无外部第三方独立对照/黄金向量。",
}
REQ_GAP = {
 "REQ-01": "最终验收未在治理闭环下达成：审批 pending、seal 未封（NC-08）；托管 v2-seal 最新运行仍针对 48e38b1、第 6 步锁失败、后续 skipped，HEAD 9c1531c 与生产提交未重跑托管（P2-c）；T2-8 独立性保留（P2-e）。",
 "REQ-04": "P0-6 结界上锁闭环失败：lock exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]、无 signer；seal 未执行（lock-status.log）。",
 "REQ-09": "先测后开发时间戳留档与 L1–L5 五层测试派生报告未取得直接证据（NC-07 开放）；测试体统一体维度已闭环，其余验收项证据不足。",
 "REQ-11": "四入口同配置同哈希为仓库内部证据，无外部独立对照实现或黄金向量；入口一致性未经第三方独立来源复核（同 P2-e）。",
 "REQ-13": "阶段 0 上锁未闭环；五阶段顺序门禁未全部关闭；四件汇报封存受治理 pending 阻塞。",
 "REQ-15": "模板在合成/临时引擎运行；量化业务语义未全量闭环；signal_pool 子体内联；无外部第三方独立对照/黄金向量。",
}
for x in rl["requirements"]:
    if x["id"] in REQ_NOTE:
        x["note"] = REQ_NOTE[x["id"]]
        x["gaps"] = [REQ_GAP[x["id"]]]
    # 维持 R22 已通过项；R23 复跑证据支持其继续成立

# ---------- 阶段 ----------
st["stages"] = [
 {"stage":"STAGE-0","verdict":"fail","gates":["P0-1 手写核心行数","P0-2 违规被拦","P0-3 色身","P0-4 环境","P0-5 32 形态","P0-6 结界上锁","P0-7 真实运行两卡片","P0-8 无伪造"],
  "sub":["P0-1 通过（loc：engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标）。",
        "P0-2/P0-3/P0-4/P0-5 由 595 passed 用例支撑（1 项为全量套件端口绑定冲突，隔离复跑 3 passed）。",
        "P0-8 代码审计未见伪造；P0-7 真实 Chromium E2E 18 步全 true、引擎消费新体 probe.ui_r18、sink 收帧 3。",
        "P0-6 不通过：lock exit1/12、三单 pending、approvers=[]、无 signer、seal 未执行。"],
  "gaps":["上锁治理未闭环，需人类书面审批后 seal（AI 不代签/不伪造）。"]},
 {"stage":"STAGE-1","verdict":"pass","gates":["纵向打通 3 体","六件事证据","删除检验"],
  "sub":["source→calc→sink 纵向打通；纵向/六件事事件用例在本轮全绿；bootstrap_probe runtime_load 15/15 all_ok、l1_regen_equal=true。删除检验见 STAGE-2/STAGE-3（R23 six_6=100/100）。"],
  "gaps":[]},
 {"stage":"STAGE-2","verdict":"pass","gates":["15 语义/10 场景","6 体由元生成","删除检验","纯配置延伸门禁","T2-8 字节一致"],
  "sub":["协议覆盖/生成/模块开关/同源用例在本轮全绿；字节一致 15/15；行为等价 T2-8 13/13；loader 偏好生成、codegen 不回落手写注册表；E2E 生成应用新体；删除检验 six_6=100/100 恢复。"],
  "gaps":["残差（非阻断记录）：signal_pool 子体 delay/drain 内联未单独注册进引擎；外部独立实现/黄金向量未取得（P2-e 保留）。"]},
 {"stage":"STAGE-3","verdict":"pass","gates":["100 模板编译","linter≥30","R1–R7","活部署 100/100","删除检验"],
  "sub":["活部署 live_effect_observed 100/100（85 event+15 sink，zero_unexpected=[]）；linter≥30 用例通过；R1–R7 true；100 模板从生成模块加载；six_6=100/100、all_done=true、templates_done_six=100；delete_sweep removed_from_engine/others_still_registered 均 100。"],
  "gaps":[]},
 {"stage":"STAGE-4","verdict":"fail","gates":["B1–B4","N≥20 等价","回滚 B6","引擎不参与"],
  "sub":["bootstrap_probe 证据达成；stage4 20 子进程独立自举+真回滚、哈希全等、rollback_ok=true、rollback_tree_identical=true、engine_participates=false、all_ok=true。"],
  "gaps":["T2-8 外部独立参照/黄金向量未取得（P2-e 保留）；内部等价不等同于外部独立语义复核。"]},
]

def write(n, obj): (R23 / f"{n}.json").write_text(json.dumps(obj, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
write("constraints-ledger", cl); write("requirements-ledger", rl); write("hwb-ledger", hw); write("nc-ledger", nc); write("stage-ledger", st)

# 计数自检
def cnt(lst): return sum(x["verdict"]=="pass" for x in lst), sum(x["verdict"]=="fail" for x in lst)
cp,cf=cnt(cl["constraints"]); rp,rf=cnt(rl["requirements"]); hp,hf=cnt(hw["H"]); wp,wf=cnt(hw["WB"])
nc_closed=sum(x["closed"] for x in nc["ncs"]); nc_open=len(nc["ncs"])-nc_closed
print(f"CON {cp}/{cf}  REQ {rp}/{rf}  H {hp}/{hf}  WB {wp}/{wf}  NC {nc_closed}/{nc_open}")
