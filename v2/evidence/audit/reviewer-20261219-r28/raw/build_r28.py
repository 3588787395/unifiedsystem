#!/usr/bin/env python3
"""R28 台账构建：以 R27 只读台账为底本，按 R28 独立复跑结果二元落账。"""
from __future__ import annotations
import json, pathlib, copy

ROOT = pathlib.Path.cwd()
R27 = ROOT / "v2/evidence/audit/reviewer-20261219-r27"
OUT = ROOT / "v2/evidence/audit/reviewer-20261219-r28"
EVID = "v2/evidence/ui-e2e-r18/ui-e2e-evidence.json"

def load(p): return json.loads(p.read_text(encoding="utf-8"))
def dump(p, obj): p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# ---------- H/WB ----------
hwb = load(R27 / "hwb-ledger.json")
FLIPS = {
 "H7": ("R28 改判通过：28 步真实浏览器 E2E 中，03b_timer_and_children_forms 在表单填 #f-timer \"5,tick\"、#f-children \"child.demo\"，经 UI→JSON 断言 timer[0].kind=tick、children 含 child.demo；26_next_trigger_readonly_display 读取 #next-trigger 只读 JSON（含 next_trigger/readonly）。timer/children 行为体表单与只读展示由真实操作+状态断言覆盖。", "direct"),
 "H21": ("R28 改判通过：09_undo_redo_ui 修改 #f-role→build→读 localStorage('wb-autosave') 命中新角色→undo 恢复原状→redo 恢复改动后状态；断言 undo_restored/redo_restored/autosave 三真。撤销/重做/自动保存持久化由真实浏览器交互直接证明。", "direct"),
 "WB1": ("R28 改判通过：02b_blank_body_named_template 点击 #wb-new-blank 起步空白统一体并任意命名，断言 id=blank.op、role 非空；空白起步与自由拓扑命名直接覆盖。", "direct"),
 "WB2": ("R28 改判通过：16_layout_add_layer 新增 E2E 层后等待 350ms 再点删除层按钮，两次 /api/workbench/layout 响应 ok=true，delete_layer_ok=true；层/泳道作为可选视觉组织可增可删直接覆盖。", "direct"),
 "WB3": ("R28 改判通过：25_invalid_self_loop_edge_rejected 构造 edge from=to=probe.ui_r18 自环，POST /api/workbench/edge 被拒，响应 ok=false、problem rule=WB3（直接自环必须插入延迟统一体）；反馈延迟规则由 API 断言直接覆盖。", "direct"),
 "WB4": ("R28 改判通过：02b 空白体任意 id/role；03b 表单承载 children=child.demo 嵌套；任意命名与嵌套结构经 UI→JSON 断言覆盖。", "direct"),
 "WB6": ("R28 改判通过：03b timer 表单（5,tick）经 JSON 断言 timer[0].kind=tick；26 步 next_trigger 只读展示；定时器结构与只读呈现直接覆盖。", "direct"),
}

for grp in ("H", "WB"):
    for x in hwb[grp]:
        if x["id"] in FLIPS:
            excerpt, kind = FLIPS[x["id"]]
            x["verdict"] = "pass"
            x["note"] = "R28 改判通过：28 步真实浏览器 E2E 直接证据覆盖本条目核心控制；残余 facet 见证据说明。"
            x["evidence"] = {"kind": kind, "ref": EVID, "excerpt": excerpt, "evidence_file": EVID, "gap": None}
        else:
            # 保留 R27 缺口，刷新摘录指向 R28 28 步复跑仍未单独覆盖
            ev = x.get("evidence") or {}
            g = ev.get("gap") or {}
            x["note"] = "R28 复核：28 步真实浏览器 E2E 主流程全 true，但本条目专项交互仍未在证据内单独闭环，按证据不足判不通过。"
            ev["excerpt"] = "R28 28 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目对应专项交互未在本轮证据内单独复核，主流程走通不等同逐项界面闭环。"
            ev["evidence_file"] = EVID
            g["retest"] = "在工作台走查中逐项复现本条目交互并留存真实截图/日志，核对通过后再判通过。"
            ev["gap"] = g
            x["evidence"] = ev

h_pass = [x["id"] for x in hwb["H"] if x["verdict"] == "pass"]
wb_pass = [x["id"] for x in hwb["WB"] if x["verdict"] == "pass"]
hwb["summary"] = {
  "H_pass": len(h_pass), "H_fail": 25 - len(h_pass),
  "WB_pass": len(wb_pass), "WB_fail": 14 - len(wb_pass),
  "H_pass_ids": h_pass, "WB_pass_ids": wb_pass,
  "r28_flips": list(FLIPS.keys()),
  "note": "R28 仅将 28 步真实浏览器 E2E 直接证据覆盖的条目改判通过；未在证据内的 H/WB 继续不通过，逐条缺口见本台账。"
}
dump(OUT / "hwb-ledger.json", hwb)

# ---------- requirements ----------
req = load(R27 / "requirements-ledger.json")
for x in req["requirements"]:
    if x["verdict"] == "fail":
        for e in x.get("evidence", []):
            e["excerpt"] = "R28 本地全量 pytest 597 passed、托管 seal 50495008798 head a3eaddf 16/16 success 已独立复核；" + e.get("excerpt", "")
dump(OUT / "requirements-ledger.json", req)

# ---------- constraints (99 pass, 复核保留) ----------
con = load(R27 / "constraints-ledger.json")
dump(OUT / "constraints-ledger.json", con)

# ---------- NC ----------
nc = load(R27 / "nc-ledger.json")
NC_NOTE = {
 "NC-01": "R28 28 步真实浏览器 E2E 新覆盖 H7/H21，但 H1–6/H8/H10/H12/H14–16/H23/H25 人工界面完整度仍未逐项闭环；继续保留（后续设计规格，非阶段 2 门禁）。",
 "NC-02": "R28 28 步真实浏览器 E2E 新覆盖 WB1/2/3/4/6；WB5/WB7/WB14 自由设计工作台 v2.0 完整验收仍未逐项闭环；继续保留（后续设计规格）。",
}
for x in nc["ncs"]:
    if x["id"] in NC_NOTE: x["note"] = NC_NOTE[x["id"]]
dump(OUT / "nc-ledger.json", nc)

# ---------- stages ----------
st = load(R27 / "stage-ledger.json")
stage_updates = {
 "STAGE-0": {"sub": ["P0-1 通过（loc：engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标）。",
   "P0-2/P0-3/P0-4/P0-5 由 597 passed 用例支撑；治理子集 147 passed。",
   "P0-8 代码审计未见伪造；P0-7 真实 Chromium E2E 28 步全 true、引擎消费新体 probe.ui_r18、outputs_count=26、engine_errors=[]。",
   "P0-6 R28 复证：基线锁 6c42de22…ac22890 入 HEAD，V2_BASELINE_LOCK 指向它时 LOCK_OK exit 0；PENDING items=0；DECISION-I/J approved；边界：稳定版人类终审仍开放。"]},
 "STAGE-1": {"sub": ["source→calc→sink 纵向打通；bootstrap_probe runtime_load 15/15 all_ok、body_count=15、stream_count=20、l1_regen_equal=true。删除检验见 STAGE-2/STAGE-3（six_6=100/100）。"]},
 "STAGE-2": {"sub": ["协议覆盖/生成/模块开关/同源用例本轮全绿；字节一致 15/15；行为等价 T2-8 13/13、discrimination true、spec_oracle true；loader 偏好生成、codegen 不回落手写注册表；E2E 生成应用新体；删除检验 six_6=100/100。"],
   "gaps": ["残差（非阻断记录）：signal_pool 子体 delay/drain 内联未单独注册进引擎；外部独立实现/黄金向量未取得（P2-e 保留）。"]},
 "STAGE-3": {"sub": ["活部署 live_effect_observed 100/100（85 event+15 sink，zero_unexpected=[]）；linter≥30 用例通过；R1–R7 true；100 模板从生成模块加载；six_6=100/100、all_done=true、templates_done_six=100。"]},
 "STAGE-4": {"sub": ["bootstrap_probe 证据达成；stage4 20 子进程独立自举+真回滚、哈希全等、rollback_ok=true、rollback_tree_identical=true、engine_participates=false、all_ok=true。"],
   "gaps": ["T2-8 外部独立参照/黄金向量未取得（P2-e 保留）；内部等价不等同于外部独立语义复核。托管 seal 50495008798 head a3eaddf 16/16 success 已独立复核。"]},
}
for x in st["stages"]:
    if x["stage"] in stage_updates:
        x.update(stage_updates[x["stage"]])
dump(OUT / "stage-ledger.json", st)

print("H pass", len(h_pass), h_pass)
print("WB pass", len(wb_pass), wb_pass)
print("REQ", sum(x['verdict']=='pass' for x in req['requirements']), "/", req['total'])
print("CON", sum(x['verdict']=='pass' for x in con['constraints']), "/", con['total'])
print("NC open", [x['id'] for x in nc['ncs'] if x['verdict']=='fail'])
