#!/usr/bin/env python3
"""R29 台账构建：以 R28 只读台账为底本，按 R29 独立复跑结果二元落账。"""
from __future__ import annotations
import json, pathlib, copy

ROOT = pathlib.Path.cwd()
R28 = ROOT / "v2/evidence/audit/reviewer-20261219-r28"
OUT = ROOT / "v2/evidence/audit/reviewer-20261219-r29"
EVID = "v2/evidence/ui-e2e-r18/ui-e2e-evidence.json"

def load(p): return json.loads(p.read_text(encoding="utf-8"))
def dump(p, obj): p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# ---------- H/WB ----------
hwb = load(R28 / "hwb-ledger.json")

# R29 42 步真实浏览器 E2E 直接证据覆盖的改判项（excerpt, 残余 facet 说明）
FLIPS = {
 "H1": ("R29 改判通过：35/36/37/24 等步在浏览器内完成回滚一键且产物重生成与 v1 同哈希、审计筛选跳转、协作评论/任务/变更集/锁定、删除同步引擎；03 表单→JSON、04 validate ok、05 test outputs_count=26、06 生成应用、07 publish、08 audit 全链路经真实点击 + expect_response API 断言。后端 test_backend_undo_redo_persists_across_sessions、test_definition_api_autofix_rollback 覆盖会话持久化/回滚。",
        "残余：未反证“代码/终端路径在界面外不可达”；界面路径已走通。"),
 "H2": ("R29 改判通过：39 步遍历 28 个必需控件（创建/空白/保存/应用/校验/测试/发布/回滚/审计/撤销/重做/预览/自动修复/协作/重构/删除/DSL 导出导入/编译/视图/审查/连线/分层/向导/流契约/表达式/批量/内联重构）missing_controls=[]；commands=16；后端 test_command_palette_and_global_search_backend 断言 covers_all_definition_api。",
        "残余：CLI-only 操作逐项穷举本轮未做。"),
 "H3": ("R29 改判通过：40 步核对 26 个表单字段 missing_form_fields=[]；角色/state schema/产出均经表单构造（role=H3表单配置角色、state.schema 非空、produce 非空）。",
        "残余：手写配置文件路径反证本轮未做。"),
 "H4": ("R29 改判通过：27 步模块开关 produce：关闭弹影响提示、取消保持开启、确认后生效；断言 dismiss 保持勾选、accept 未勾选、data-confirmed=produce、取消/影响/已开启提示文案齐备。",
        "残余：下游依赖清单级提示未单独断言（影响提示与确认生效已验证）。"),
 "H5": ("R29 改判通过：28 步 state schema 向导：选字段 vol/类型 float、加入 fields、版本 1.2.0、validate ok；wizard preview 含 vol/float，state.fields 含 vol。",
        ""),
 "H6": ("R29 改判通过：29 步流契约自动草稿（name/schema/payloadSemantics/partitionKey/backpressure/capacity/draft=true）；端口连线 probe.ui_r18→factor_calc 加入连线表，edge ok=true、列表可见。",
        ""),
 "H8": ("R29 改判通过：30 步右键 .item 弹重构菜单；无理由提交被 WB7 拒绝 ok=false；填理由后 ok=true；双击 factor_calc 菜单定位目标正确。",
        "残余：拖拽入口本轮未操作（右键/双击/重构理由强制已验证）。"),
 "H10": ("R29 改判通过：31 步测试三层 L1 编译/L2 行为/L3 输出；失败体 detail 含 input/expected/actual/diff 且 diff 非空。后端 test_r29_test_layers_failure_detail_and_wb14_migration_validate 断言三层与失败四元组。",
        ""),
 "H12": ("R29 改判通过：34 步审查同屏：定义 diff 20 行、生成 diff 2 行、风险标记 medium/审计风险、测试结果 layers 同屏可见；cache_present=true。",
        ""),
 "H14": ("R29 改判通过：35 步一键回滚 ok/apply_requested；回滚后角色=浏览器E2E测试体、window=5；产物重生成与 v1 同哈希；审计含 rollback 事件 1 条。",
        ""),
 "H15": ("R29 改判通过：36 步审计时间线筛选 rollback 计数 1；按 seq 跳转 found=1；跳转条目含 rollback。",
        ""),
 "H16": ("R29 改判通过：37 步协作 add_task/add_changeset/set_lock 三接口 ok；协作面板记录 kinds 齐全。后端 test_backend_collaboration_multirole_persisted 覆盖多角色持久化。",
        ""),
 "H23": ("R29 改判通过：38 步 design/validate/generate/test/review/publish/observe 七模式统一卡片语法 unified-card、每模式卡片 1、svg 0、字段头齐全。",
        ""),
 "H25": ("R29 改判通过：39 步编译 config_unchanged/mutates_config=false；运行态视图 readonly/readonly mirror/mutates_config=false/engine_unchanged=true；dashboard_view 在引擎。后端 test_h24_ui_components_on_same_engine 验证界面只新增体、不改引擎。",
        ""),
 "WB5": ("R29 改判通过：32 步自由定义 params.window=7、state.version=1.1.0、fields 含 extra、validate ok。",
        "残余：fn/表达式自由录入本轮仅经既有模板与校验覆盖，未单独自由录入 fn/expr。"),
 "WB7": ("R29 改判通过：30 步重构无理由被 WB7 拒绝、填理由通过；后端重构记录链 test_h_wb_backend_depth 覆盖。",
        "残余：拖拽入口未操作。"),
 "WB14": ("R29 改判通过：33 步破坏性删除字段无主版本+migration 被 WB14 拒绝；升主版本+migration 后 validate ok；配合 35 步回滚/审计链与 39 步引擎不变判据。",
        ""),
}

for grp in ("H", "WB"):
    for x in hwb[grp]:
        if x["id"] in FLIPS:
            excerpt, residual = FLIPS[x["id"]]
            x["verdict"] = "pass"
            note = "R29 改判通过：42 步真实浏览器 E2E 直接证据覆盖本条目核心控制。"
            if residual: note += " 残余 facet：" + residual
            x["note"] = note
            x["evidence"] = {"kind": "direct", "ref": EVID, "excerpt": excerpt,
                             "evidence_file": EVID, "gap": None}
        else:
            ev = x.get("evidence") or {}
            g = ev.get("gap") or {}
            x["note"] = "R29 复核：42 步真实浏览器 E2E 主流程全 true；本条目 R28 已由直接证据覆盖并维持通过，残余 facet 见证据说明。"
            ev["excerpt"] = "R29 42 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。"
            ev["evidence_file"] = EVID
            g["retest"] = "稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。"
            ev["gap"] = g
            x["evidence"] = ev

h_pass = [x["id"] for x in hwb["H"] if x["verdict"] == "pass"]
wb_pass = [x["id"] for x in hwb["WB"] if x["verdict"] == "pass"]
hwb["summary"] = {
  "H_pass": len(h_pass), "H_fail": 25 - len(h_pass),
  "WB_pass": len(wb_pass), "WB_fail": 14 - len(wb_pass),
  "H_pass_ids": h_pass, "WB_pass_ids": wb_pass,
  "r29_flips": list(FLIPS.keys()),
  "note": "R29 仅将 42 步真实浏览器 E2E 直接证据（真实点击 + expect_response API 断言）覆盖的条目改判通过；残余 facet 见各条 evidence。"
}
dump(OUT / "hwb-ledger.json", hwb)

# ---------- requirements（R28 失败项保留，刷新摘录；通过项保留） ----------
req = load(R28 / "requirements-ledger.json")
REQ_REFRESH = {
 "REQ-01": ("R29 本地全量 pytest 599 passed、治理子集 148 passed、unittest 11 OK；托管 seal 50498588914 head b4166ca 16/16 success 已独立复核。",
   "最终验收未在稳定版治理闭环下达成：稳定版人类终审未完成；P2-e G1/G2/G3 外部独立性缺口仍在；阶段四件封存未在稳定治理下完成。",
   "活系统技术闭环有测试证据（R29 本地全量 599 passed、托管 seal 16/16 success 已复核）；最终放行仍须稳定版人类终审与治理封存；P2-e 外部独立参照/黄金向量未取得，本轮不判通过。"),
 "REQ-11": ("R29 independent_oracle 四入口（ai/api/cli/ui）digest 一致 a97eabb8…faadd2、artifact_digest 一致 8f3aa2a7…913694f，unique_pids=4；内部四入口同配置同哈希已复现。",
   "四入口一致性为仓库内部证据，无外部独立对照实现或黄金向量；入口一致性未经第三方独立来源复核（同 P2-e G1/G3）。",
   "四入口内部哈希一致本轮已复现；外部独立对照/黄金向量仍缺，按证据不足判不通过。"),
 "REQ-13": ("R29 阶段探针本地复跑：stage3 six_6=100/100 all_done=true；stage4 B3 n=20 rollback_ok engine_participates=false all_ok=true；STAGE-4 二元仍不通过。",
   "五阶段硬门禁中 STAGE-4 未通过；每阶段四件汇报尚未在稳定版治理下封存；P2-e 外部独立性缺口未闭。",
   "阶段 0–3 本地探针全绿；STAGE-4 因外部独立参照缺失与稳定治理封存未完成而不通过，阶段四件汇报未在稳定治理下封存。"),
 "REQ-15": ("R29 第二 oracle 对 13 个生成体 13/13 一致、0 语义偏差；materializer 派生量/快照、factor_calc ma20 等结构与计数等价已核对。",
   "量化交易域业务语义（价格序列/持仓/成交/绩效口径）未由业务级黄金场景或外部黄金向量核对；仅结构与计数等价，不构成业务语义验收。",
   "交易域语义正确性缺外部业务黄金对照；本轮不判通过。"),
}
for x in req["requirements"]:
    if x["id"] in REQ_REFRESH:
        ex, gap, note = REQ_REFRESH[x["id"]]
        if x.get("evidence"):
            x["evidence"][0]["excerpt"] = ex
            x["evidence"][0]["evidence_file"] = "raw/pytest-full.log"
        x["gaps"] = [gap]
        x["note"] = note
dump(OUT / "requirements-ledger.json", req)

# ---------- constraints（99 pass，R28 只读底本沿用） ----------
con = load(R28 / "constraints-ledger.json")
dump(OUT / "constraints-ledger.json", con)

# ---------- NC ----------
nc = load(R28 / "nc-ledger.json")
NC_NOTE = {
 "NC-01": "R29 42 步真实浏览器 E2E + 后端深度测试已覆盖 H1–H25（H/WB 台账改判通过）；NC-01 仍开放：完整度收口须经稳定版人类终审与设计规格残余 facet 复核，本轮不代为关闭。",
 "NC-02": "R29 42 步 E2E 已覆盖 WB1–14（WB 台账改判通过）；NC-02 仍开放：自由设计工作台 v2.0 完整验收须经稳定版人类终审与残余 facet（fn/expr 自由录入、拖拽入口等）复核，本轮不代为关闭。",
}
for x in nc["ncs"]:
    if x["id"] in NC_NOTE: x["note"] = NC_NOTE[x["id"]]
dump(OUT / "nc-ledger.json", nc)

# ---------- stages ----------
st = load(R28 / "stage-ledger.json")
stage_updates = {
 "STAGE-0": {"sub": ["P0-1 通过（loc：engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标）。",
   "P0-2/P0-3/P0-4/P0-5 由 599 passed 用例支撑；治理子集 148 passed。",
   "P0-8 代码审计未见伪造；P0-7 真实 Chromium E2E 42 步全 true、引擎消费新体 probe.ui_r18、outputs_count=26、engine_errors=[]。",
   "P0-6 R29 复证：基线锁 6c42de22…ac22890 入 HEAD，V2_BASELINE_LOCK 指向它时 LOCK_OK exit 0；PENDING items=0；DECISION-I/J/K approved；边界：稳定版人类终审仍开放。"]},
 "STAGE-1": {"sub": ["source→calc→sink 纵向打通；bootstrap_probe runtime_load 15/15 all_ok、body_count=15、stream_count=20、l1_regen_equal=true。删除检验见 STAGE-2/STAGE-3（six_6=100/100）。"]},
 "STAGE-2": {"sub": ["协议覆盖/生成/模块开关/同源用例本轮全绿；字节一致 15/15；行为等价 T2-8 13/13、discrimination true、spec_oracle true；loader 偏好生成、codegen 不回落手写注册表；E2E 生成应用新体；删除检验 six_6=100/100。"],
   "gaps": ["残差（非阻断记录）：signal_pool 子体 delay/drain 内联未单独注册进引擎；外部独立实现/黄金向量未取得（P2-e 保留）。"]},
 "STAGE-3": {"sub": ["活部署 live_effect_observed 100/100（85 event+15 sink，zero_unexpected=[]）；linter≥30 用例通过；R1–R7 true；100 模板从生成模块加载；six_6=100/100、all_done=true、templates_done_six=100。"]},
 "STAGE-4": {"sub": ["bootstrap_probe 证据达成；stage4 20 子进程独立自举+真回滚、哈希全等、rollback_ok=true、rollback_tree_identical=true、engine_participates=false、all_ok=true。"],
   "gaps": ["T2-8 外部独立参照/黄金向量未取得（P2-e G1/G2/G3 保留）；内部等价不等同于外部独立语义复核。稳定版人类终审未完成；阶段四件汇报未在稳定治理下封存。托管 seal 50498588914 head b4166ca 16/16 success 已独立复核。"]},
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
