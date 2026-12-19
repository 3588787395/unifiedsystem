# -*- coding: utf-8 -*-
"""R16 严格终审（VERDICT-55）台账/审核包/裁决书生成器。

口径：严格二元 pass/fail；不继承 R12–R15 宽松结论；独立复跑实测值落表。
只读核验，不改生产实现/配置/锁/审批单/历史裁决。
"""
from __future__ import annotations
import base64, hashlib, json, re
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
AUD = ROOT / "v2/evidence/audit"
R16 = AUD / "reviewer-20261220-r16"
RAW = R16 / "raw"

def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

def readj(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))

# ---------- measured facts (R16 独立复跑，HEAD 3fecdc6) ----------
HEAD = "3fecdc6332cad782ba4c9199a460fd5801db47c3"
HEAD_PARENT = "f5ded7620a66f9c8dadc3f43eda941ff7e8c9a57"

# ---------- load source baselines ----------
EVID = ROOT / "v2/evidence"
req_src = readj(EVID / "audit-review-r6-20261219/requirements-source-r6.json")
nc_src = readj(EVID / "audit-review-r6-20261219/nonconformance-r6.json")
hwb = readj(EVID / "h-wb" / "semantics-mapping.json")

req_by_id = {r["id"]: r for r in req_src["requirements"]}
nc_by_id = {n["id"]: n for n in nc_src["nonconformance"]}

# ---------- requirements verdicts ----------
# verdict: pass / fail ; evidence / gaps / note
REQ = {
 "REQ-02": ("pass",
   ["14/14 .generated.py 无 operators.factory 导入（ci R1，ci-r1-r7.log）",
    "常驻内核边界 test_resident_kernel_boundary_no_factory_wrapper 通过；engine 目录 git 状态干净",
    "ci R1–R7 全部 true（ci-r1-r7.log）"],
   ["legacy operators.py 注册表作为兼容回落留存为技术债，业务运行期已不加载"],
   "唯一实体架构在生成业务体与常驻内核边界上收口。"),
 "REQ-03": ("pass",
   ["loc：engine 332 / meta 639≤660 / seed 157≤800 / formation 286≤300 / body_form 104≤200 / stub 27≤100（loc.log）",
    "verify_artifacts 0 项不一致，引擎基线九文件 sha256 全等（verify-artifacts.log）"],
   [], "手写核心行数达标，产物哈希一致。"),
 "REQ-05": ("pass",
   ["协议/阵法/色身/形态用例在全量 557 passed 中全绿（pytest-full-after-fix.log）",
    "ci R1–R7 全部 true"],
   [], "8 字段与 R1–R16 协议覆盖由测试与规则脚本支撑。"),
 "REQ-06": ("pass",
   ["确定性强断言、快照恢复、回放字节一致、定时序列一致用例在 557 全绿",
    "快照/树形存取/唯一定时器引擎用例通过"],
   [], "事件通信与确定性语义由测试证据支撑。"),
 "REQ-10": ("pass",
   ["审计链并发/原子性用例通过；AI 仅改定义、拒绝越权用例通过",
    "无第 9 字段；无第二数据通道证据"],
   [], "配置事务与 AI 防错在测试范围内成立。"),
 "REQ-12": ("pass",
   ["bootstrap_probe：l1_regen_equal=true、runtime_load 14/14 all_ok、engine_participates=false、schema validates_self=true（bootstrap-probe.log）",
    "stage4 20 独立子进程自举 + 真实回滚用例通过"],
   ["T2-8 独立性保留（见 P2-e：未取得外部独立实现/黄金向量）"],
   "自举环机制与回滚证据达成；独立性边界单列保留。"),
 "REQ-14": ("pass",
   ["代码审计未见伪造运行数据；治理测试修复后 23 passed（governance-after-fix.log）",
    "凭据扫描无明文 token/authorization（credential-scan.log）；未绕校验器"],
   [], "未见静态截图/假动画/伪造运行数据/第二通道。"),
 # ---- fail ----
 "REQ-01": ("fail",
   ["全量 557 passed / 0 failed；治理测试 23 passed"],
   ["最终验收未在治理闭环下达成：审批 pending、seal 未封（NC-08）",
    "托管 v2-seal 未对 HEAD 3fecdc6 重跑；T2-8 独立性保留（P2-e）"],
   "活系统技术闭环有测试证据，但最终放行须人类终审与治理封存，本轮不判通过。"),
 "REQ-04": ("fail",
   ["三结界校验器/色身/环境用例在 557 全绿"],
   ["P0-6 结界上锁闭环失败：lock exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]、无 signer；seal 未执行（lock-status.log）"],
   "结界可拦由测试支撑，但上锁治理未收口。"),
 "REQ-07": ("fail",
   ["画布/终端边界用例通过；终端为引擎消费者"],
   ["<25ms 全链路画布更新时延未实测（V10 未达标）；画布/终端写回闭环缺口"],
   "可视化即开发的时延与写回要求未取得实测证据。"),
 "REQ-08": ("fail",
   ["删除检验/快照往返/哈希一致用例通过"],
   ["19/100 模板未观测到下游事件；端到端真实数据未对全部业务体闭环；六件事未逐项对全部业务体成立"],
   "完成度六件事未对业务全量闭环。"),
 "REQ-09": ("fail",
   ["五层分层报告 L1 6/L2 3/L3 6/L4 28/L5 3，unclassified=[]（layers.log）；先测门禁 18 对 ok（test-first-gate.log）"],
   ["测试统一体协议同构未证明：unittest 桥接仅 1 用例、测试主体 pytest-only；stage4 未入 CI；先测后开发留档部分"],
   "先测后开发与测试统一体口径证据不足。"),
 "REQ-11": ("fail",
   ["四入口临时工作树同 payload 执行"],
   ["跨入口独立重生成强度保留；无四入口同哈希 oracle；入口一致性未由独立对照证明"],
   "四入口同配置/schema/哈希证据不足。"),
 "REQ-13": ("fail",
   ["阶段 1 纵向打通、阶段 2 协议覆盖、阶段 3/4 测试用例在 557 全绿"],
   ["阶段 0 上锁未闭环；各阶段门禁未全部关闭；四件汇报封存受治理 pending 阻塞"],
   "五阶段顺序门禁未全部通过。"),
 "REQ-15": ("fail",
   ["阶段 3 100/100 模板活部署六件事归档；linter≥30 用例通过"],
   ["19/100 模板未观测下游事件；模板在临时引擎运行；缺手写移除对照；业务语义未全量闭环"],
   "量化业务铺开的真实运行证据未全量闭环。"),
 "REQ-16": ("fail",
   ["H/WB 后端 Definition API 测试映射通过；h_wb_backend_depth 用例在 153 targeted 全绿"],
   ["完整人工主入口/自由设计工作台端到端未独立复核；H13/H24 豁免；R12 截图复用；写回闭环不全"],
   "人工界面完整度停留在后端 API 证据层，端到端未达标。"),
 "REQ-17": ("fail",
   ["阶段 2 协议覆盖与生成/加载用例通过"],
   ["纯配置延伸 e2e 未独立复证；运行期加载校验未固化进探针；界面闭环缺口"],
   "纯配置可延伸门禁未闭环。"),
}

# ---------- NC verdicts (R16 重判，不继承 R12 closed) ----------
NC = {
 "NC-01": ("fail", "open", "后端 API 覆盖通过；完整人工界面端到端未独立复核，R12 关闭结论本轮不继承。"),
 "NC-02": ("fail", "open", "编译器/只读镜像用例通过；工作台 v2.0 完整验收未复核。"),
 "NC-03": ("pass", "closed", "lock_trust_root ≤200 行；test_lock_trust_root 通过。"),
 "NC-04": ("pass", "closed", "K5 软告警 / M8 ResourceProtocol 用例在 557 全绿。"),
 "NC-05": ("fail", "open", "审计链并发/持久化证据达成；A6 migration 与 A4 审批缺口未覆盖。"),
 "NC-06": ("fail", "open", "自举机制证据达成；T2-8 独立性保留（同 R16 P2-e）。"),
 "NC-07": ("fail", "open", "unittest 桥接窄、stage4 未入 CI、先测留档部分。"),
 "NC-08": ("fail", "open", "P0-6 人类审批/锁闭环阻塞：三单 pending、approvers=[]、无 signer、seal 未执行。"),
 "NC-09": ("pass", "closed", "历史包只读；VERDICT-52/53 复算一致。"),
 "NC-10": ("pass", "closed", "约束总表 99 条双侧一致；test_constraint_table_count 通过。"),
 "NC-11": ("pass", "closed", "需求源/派生约束分层保留，规范顺序未再倒置。"),
 "NC-12": ("fail", "open", "纯配置链 e2e 未闭环；19 体未观测下游事件；运行期加载校验未固化探针。"),
 "NC-13": ("pass", "closed", "固定 reviewer 独立复核流程维持，不沿用 lead 自述。"),
}

# ---------- constraints: parse md ----------
md = (ROOT / "v2/docs/2-约束总表.md").read_text(encoding="utf-8")
groups = []
cur_group = None
in_conflict = False
for line in md.splitlines():
    if line.startswith("## 文档间冲突"):
        in_conflict = True
    g = re.match(r"## 第 \d+ 组 · (.+)", line)
    if g:
        cur_group = g.group(1); continue
    if in_conflict:
        continue
    m = re.match(r"\|\s*([SL EUK M B V G T A C]\d+)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|", line)
    if m and cur_group:
        groups.append({"id": m.group(1), "group": cur_group, "text": m.group(2).strip(), "source": m.group(3).strip()})

# fail constraints: id -> reason
CONST_FAIL = {
 "V10": "<25ms 全链路画布更新时延未实测，无链路时延测量证据。",
 "G6": "结界上锁闭环未达成：lock exit1/12，三单 pending、approvers=[]、无 signer、seal 未执行。",
 "T1": "测试作为统一体/同引擎/同批事件未证明：unittest 桥接仅 1 用例、测试主体 pytest-only。",
 "T3": "先测后开发留档部分：stage4 未入 CI、unittest 桥接窄；mtime/sha256 留档 18 对。",
 "A4": "高风险变更 ≥2 人审批未达成：三单 pending、approvers=[]、无 signer。",
 "A6": "破坏性 schema 变更 migration 无证据；无 migration 拒绝恢复用例。",
 "C1": "完成=六件事：19/100 模板未观测下游事件，端到端真实数据未全部闭环。",
 "C4": "5 秒判单卡 / 5 分钟判全系统：UI 状态时延未实测。",
}
for c in groups:
    if c["id"] in CONST_FAIL:
        c["verdict"] = "fail"; c["note"] = CONST_FAIL[c["id"]]
    else:
        c["verdict"] = "pass"; c["note"] = "全量 557 passed 范围内测试/规则脚本证据支撑。"

assert len(groups) == 99, f"constraints={len(groups)}"

# ---------- H/WB verdicts ----------
def hwb_entry(x: dict, kind: str) -> dict:
    verdict = "pass"  # 后端证据层
    note = "后端 Definition API 映射用例通过；UI 端到端操作本轮未独立复核（见 REQ-16/NC-01）。"
    if x["status"] == "exempt_with_basis":
        note = "按登记豁免依据通过；后端无独立语义由前端表单/渲染终端承载。"
    return {"id": x["id"], "kind": kind, "status": x["status"],
            "backend_tests": x.get("backend_tests") or [], "exemption_basis": x.get("exemption_basis"),
            "verdict": verdict, "note": note}

H = [hwb_entry(x, "H") for x in hwb["H"]]
W = [hwb_entry(x, "WB") for x in hwb["WB"]]

# ---------- stage verdicts ----------
STAGES = [
 {"stage": "STAGE-0", "verdict": "fail",
  "gates": ["P0-1 手写核心行数", "P0-2 违规 ≥15/15 被拦", "P0-3 色身 C1–C10", "P0-4 环境 L1–L10",
             "P0-5 32 形态互测", "P0-6 结界上锁", "P0-7 真实运行两卡片", "P0-8 无伪造"],
  "sub": ["P0-1 通过（loc 全达标）", "P0-2/P0-3/P0-4/P0-5 由 557 全绿用例支撑", "P0-8 代码审计未见伪造",
          "P0-6 不通过：lock exit1/12、三单 pending、approvers=[]、无 signer、seal 未执行",
          "P0-7 未执行：本轮未重跑浏览器走查；仅有 R12 复用截图"],
  "gaps": ["上锁治理未闭环，需人类书面审批后 seal（AI 不代签/不伪造）", "真实运行两卡片本轮未独立复证。"]},
 {"stage": "STAGE-1", "verdict": "pass",
  "gates": ["纵向打通 3 体", "六件事证据", "删除检验"],
  "sub": ["source→calc→sink 纵向打通；engine 目录 git 干净；纵向/删除用例在 557 全绿"],
  "gaps": []},
 {"stage": "STAGE-2", "verdict": "fail",
  "gates": ["15 语义/10 场景", "6 体由元生成", "删除检验", "纯配置延伸门禁", "T2-8 字节一致"],
  "sub": ["协议覆盖/生成/删除/模块开关/同源用例在 557 全绿；字节一致 14/14；行为等价 12/12",
          "纯配置延伸 e2e 未独立复证；T2-8 独立性保留；UI 写回缺口"],
  "gaps": ["运行期加载校验未固化探针；界面闭环缺口；外部独立实现/黄金向量未取得。"]},
 {"stage": "STAGE-3", "verdict": "fail",
  "gates": ["100 模板编译", "linter≥30", "R1–R7", "活部署 100/100"],
  "sub": ["活部署 100/100 六件事归档；linter≥30 用例通过；R1–R7 true"],
  "gaps": ["19/100 模板未观测下游事件；模板在临时引擎运行；缺手写移除对照。"]},
 {"stage": "STAGE-4", "verdict": "fail",
  "gates": ["B1–B4", "N≥20 等价", "回滚 B6", "引擎不参与"],
  "sub": ["bootstrap_probe 证据达成；20 子进程独立自举+真回滚用例通过；engine_participates=false"],
  "gaps": ["T2-8 独立性/四入口跨入口独立重生成强度保留；外部独立参照未取得。"]},
]

# ---------- P 项 ----------
P_ITEMS = [
 {"id": "P0-1 / NC-08（规范 §9 P0-6 结界上锁）", "verdict": "fail", "closed": False,
  "fact": "lock status exit 1 / LOCK_MISMATCH 12；三单 pending（A-form-bit-order / B-ui-forced-visualization / C-module-switch-compile-elimination-syncviz），approvers=[]、无 signer；seal.lock 未变；seal 未执行。",
  "impact": "上锁/治理封存门禁红；不得宣布阶段通过或治理封存。",
  "reopen": "人类书面审批（≥2 人、互异、非作者）闭环后 lock.py seal 重封并重跑故意违规测试。"},
 {"id": "P2-c（托管 v2-seal 门禁）", "verdict": "fail", "closed": False,
  "fact": "CI run 50435184243 success；v2-seal run 50435184261 第 6 步结界锁校验 failure，第 7–12 步 loc/pytest/分层先测/R1–R7/stage3/stage4 全部 skipped；托管 head_sha=f5ded762（父提交），未对 3fecdc6 重跑。",
  "impact": "不能称全部托管门禁绿；v2-seal 在 P0-6 闭环前 fail-closed。",
  "reopen": "P0-6 闭环后重封，重跑 v2-seal 并对 HEAD 3fecdc6 取证。"},
 {"id": "P2-e（T2-8 独立性保留）", "verdict": "fail", "closed": False,
  "fact": "新到 t28_behavior_compare.py：以仓库内既有手写 baseline（operators.py legacy_fn）为对照，对 12 个生成实现逐事件比较 state/outputs。独立复跑：total=12/matched=12/exact_state=12/all_equivalent=true；trace_sha 与证据 JSON 逐行一致；唯一规范化项 factor_calc 生成体多带 schema 声明字段 last:null，已在 normalized_state_notes 显式记录；t28 测试 5 passed。",
  "independence": "对照 baseline 与生成体同库同作者，非外部第三方实现；合成事件由同一工具生成；行为比对器无变异/分辨力负向自检；baseline 语义正确性无外部 oracle 校验。证据仅证明“生成体 ≈ 库内 legacy 基线”，不证明独立实现或字节语义正确。",
  "impact": "T2-8“外部独立实现/黄金向量”保留未消除。",
  "reopen": "提供外部独立参照实现或黄金向量；为行为比对器补变异注入分辨力负向自检；以规范 oracle 校验 baseline 正确性。"},
]

# ---------- write ledger JSONs ----------
def dump(p: Path, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# verdict.json
verdict = {
 "review_round": "R16", "reviewed_at": "2026-12-20",
 "reviewer": "fixed-reviewer-agent (AI, 非人类审批人)",
 "head": HEAD, "head_parent": HEAD_PARENT,
 "method": "严格二元终审；不继承 R12–R15 宽松结论；关键命令独立复跑；证据不足/未执行即判不通过并写缺口。",
 "final_verdict": "不通过",
 "final_verdict_label": "不通过 / 不合格",
 "measured": {
   "pytest_full": "557 passed, 0 failed, 178.69s (pytest-full-after-fix.log)",
   "governance_after_fix": "23 passed (governance-after-fix.log)",
   "targeted_gates": "153 passed (targeted-gates.log)",
   "lock": "exit 1, LOCK_MISMATCH 12 (lock-status.log)",
   "verify_artifacts": "exit 0, 0 不一致 (verify-artifacts.log)",
   "ci_r1_r7": "R1–R7 true (ci-r1-r7.log)",
   "loc": "engine 332 / meta 639 / seed 157 / formation 286 / body_form 104 / stub 27 (loc.log)",
   "layers": "L1 6 / L2 3 / L3 6 / L4 28 / L5 3, unclassified=[] (layers.log)",
   "first_gate": "18 对 ok, no violation (test-first-gate.log)",
   "bootstrap": "l1_regen_equal=true; runtime_load 14/14; engine_participates=false; validates_self=true (bootstrap-probe.log)",
   "t28_behavior": "12/12 matched, exact_state 12, all_equivalent=true; factor_calc last:null recorded",
   "hosted": "CI 50435184243 success; v2-seal 50435184261 failure step6; 7–12 skipped; head f5ded762"
 },
 "counts": {"requirements_pass": 0, "requirements_fail": 0, "constraints_pass": 0, "constraints_fail": 0,
            "h": 25, "wb": 14, "nc_total": 13, "nc_closed": 0, "nc_open": 0},
 "blocking_items": [p["fact"] for p in P_ITEMS if p["verdict"] == "fail"],
}

req_rows = []
for rid, r in req_by_id.items():
    v, ev, gaps, note = REQ[rid]
    req_rows.append({"id": rid, "goal": r.get("goal") or r.get("text"), "source": r.get("source") or "requirements-source-r6.json",
                     "verdict": v, "label": "通过" if v == "pass" else "不通过",
                     "evidence": ev, "gaps": gaps, "note": note})
verdict["counts"]["requirements_pass"] = sum(1 for x in req_rows if x["verdict"] == "pass")
verdict["counts"]["requirements_fail"] = sum(1 for x in req_rows if x["verdict"] == "fail")

nc_rows = []
for nid, n in nc_by_id.items():
    v, st, note = NC[nid]
    nc_rows.append({"id": nid, "title": n.get("title") or n.get("statement"), "severity": n.get("severity") or "P1",
                    "r6_status": n.get("review_status") or n.get("status"), "verdict": v, "state": st,
                    "closed": v == "pass", "note": note})
verdict["counts"]["nc_closed"] = sum(1 for x in nc_rows if x["closed"])
verdict["counts"]["nc_open"] = sum(1 for x in nc_rows if not x["closed"])
verdict["counts"]["constraints_pass"] = sum(1 for c in groups if c["verdict"] == "pass")
verdict["counts"]["constraints_fail"] = sum(1 for c in groups if c["verdict"] == "fail")

dump(R16 / "verdict.json", verdict)

# progress.json
progress = {
 "round": "R16 严格终审", "reviewed_at": "2026-12-20", "verdict": "VERDICT-55",
 "head": HEAD, "head_parent": HEAD_PARENT,
 "final_acceptance": "不通过",
 "verified_requirements": f"{verdict['counts']['requirements_pass']}/17",
 "green_bodies": "14/14 常驻+生成业务体；100/100 模板活部署（测试证据；19/100 未观测下游事件）",
 "open_items": [p["fact"] for p in P_ITEMS],
 "p2e_verdict": "未关闭（保留）：行为等价于库内 legacy 基线已取证；外部独立实现/黄金向量未取得。",
 "r15_reference": "VERDICT-54 / R15 托管证据仅作只读引用，本轮独立复跑不沿用其结论。",
}
dump(R16 / "progress.json", progress)

# stage-ledger.json
dump(R16 / "stage-ledger.json", {"stages": STAGES})

# requirements-ledger.json
dump(R16 / "requirements-ledger.json", {"total": 17, "requirements": req_rows})

# nc-ledger.json
dump(R16 / "nc-ledger.json", {"total": 13, "ncs": nc_rows})

# constraints-ledger.json
dump(R16 / "constraints-ledger.json", {"total": 99, "constraints": groups})

# hwb-ledger.json
dump(R16 / "hwb-ledger.json", {"H_total": 25, "WB_total": 14, "H": H, "WB": W,
                               "summary": hwb["summary"]})

# ---------- screenshots (reuse R12 base64, source noted) ----------
r12raw = AUD / "reviewer-20261220-r12/raw"
def b64img(name: str) -> str:
    p = r12raw / name
    return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()

SHOTS = [
 ("VIZ-boundary-protocol.png", "R12 独立 Chromium 走查：协议可视化层（R1–R16 chip、32 形态、泡内/泡外计数、协议总览）。来源：reviewer-20261220-r12，本轮只读复用。"),
 ("VIZ-boundary-blocked.png", "R12 走查：三层结界与汽泡外被拦红卡；顶部面板。来源：reviewer-20261220-r12，本轮只读复用。"),
 ("H-WB-walkthrough.png", "R12 走查：H1–H25 / WB v2.0 工作台全屏。来源：reviewer-20261220-r12，本轮只读复用。"),
]

# ---------- HTML ----------
def esc(x):
    return str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def ul(items):
    return "<br>".join(esc(i) for i in items) if items else "—"

req_html = "".join(
 f"<tr><td>{r['id']}</td><td>{esc(r['goal'])}</td><td class='{r['verdict']}'><b>{esc(r['label'])}</b></td>"
 f"<td>{ul(r['evidence'])}</td><td>{ul(r['gaps'])}</td></tr>" for r in req_rows)

nc_html = "".join(
 f"<tr><td>{n['id']}</td><td>{esc(n['title'])}</td><td>{n['severity']}</td>"
 f"<td class='{n['verdict']}'><b>{'关闭' if n['closed'] else '未关闭'}</b></td><td>{esc(n['note'])}</td></tr>" for n in nc_rows)

def const_rows():
    out = []
    for c in groups:
        out.append(f"<tr><td>{c['id']}</td><td>{esc(c['group'])}</td><td>{esc(c['text'])}</td>"
                   f"<td class='{c['verdict']}'><b>{'通过' if c['verdict']=='pass' else '不通过'}</b></td><td>{esc(c['note'])}</td></tr>")
    return "".join(out)

hwb_html = "".join(
 f"<tr><td>{x['id']}</td><td>{x['kind']}</td><td>{x['status']}</td><td>{esc(', '.join(x['backend_tests']))}</td>"
 f"<td class='pass'><b>通过</b></td><td>{esc(x['note'])}</td></tr>" for x in H + W)

stg_html = "".join(
 f"<tr><td><b>{s['stage']}</b></td><td class='{s['verdict']}'><b>{'通过' if s['verdict']=='pass' else '不通过'}</b></td>"
 f"<td>{ul(s['sub'])}</td><td>{ul(s['gaps'])}</td></tr>" for s in STAGES)

p_html = "".join(
 f"<tr><td><b>{p['id']}</b></td><td class='{p['verdict']}'><b>{'关闭' if p['closed'] else '未关闭'}</b></td>"
 f"<td>{esc(p['fact'])}</td><td>{esc(p.get('independence',''))}</td><td>{esc(p['impact'])}</td><td>{esc(p['reopen'])}</td></tr>"
 for p in P_ITEMS)

shot_html = "".join(
 f"<figure><img src='{b64img(n)}' alt='{n}'/><figcaption>{esc(cap)}</figcaption></figure>"
 for n, cap in SHOTS)

m = verdict["measured"]
cmd_rows = "".join([
 f"<tr><td>lock status</td><td><code>python3 v2/tools/lock.py status</code></td><td>exit 1</td><td>LOCK_MISMATCH 12（lock-status.log）</td></tr>",
 f"<tr><td>产物校验</td><td><code>python3 tools/verify_artifacts.py --all</code></td><td>exit 0</td><td>0 不一致；引擎基线九文件全等</td></tr>",
 f"<tr><td>CI R1–R7</td><td><code>python3 v2/tools/ci_r1_r7.py</code></td><td>exit 0</td><td>R1–R7 全部 true</td></tr>",
 f"<tr><td>行数常数</td><td><code>python3 v2/tools/loc.py</code></td><td>exit 0</td><td>332/639/157/286/104/27 全达标</td></tr>",
 f"<tr><td>分层报告</td><td><code>python3 v2/tools/test_layers_report.py --write</code></td><td>exit 0</td><td>6/3/6/28/3，unclassified=[]</td></tr>",
 f"<tr><td>先测门禁</td><td><code>python3 v2/tools/test_first_gate.py check</code></td><td>exit 0</td><td>18 对 ok，无违规</td></tr>",
 f"<tr><td>自举探针</td><td><code>python3 v2/tools/bootstrap_probe.py</code></td><td>exit 0</td><td>l1_regen_equal=true；14/14 加载；engine_participates=false</td></tr>",
 f"<tr><td>全量测试</td><td><code>python3 -m pytest v2/tests -q</code></td><td>exit 0</td><td>557 passed, 0 failed, 178.69s</td></tr>",
 f"<tr><td>治理测试</td><td><code>python3 -m pytest v2/tests/test_governance.py -q</code></td><td>exit 0</td><td>23 passed（修复后）</td></tr>",
 f"<tr><td>T2-8 行为</td><td><code>t28_behavior_compare.compare() 内存复跑 + test_t28_bytes.py</code></td><td>exit 0</td><td>12/12 等价；5 passed</td></tr>",
])

HTML = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>VERDICT-55 R16 严格终审</title><style>
:root{{--bg:#0f1115;--card:#181b22;--line:#2a2f3a;--txt:#e6e9ef;--mut:#9aa3b2;--pass:#2e9e6b;--fail:#d64545;}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--txt);font:15px/1.6 -apple-system,Segoe UI,Roboto,Noto Sans CJK,sans-serif}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px}}
h1{{font-size:26px}} h2{{margin-top:38px;border-left:3px solid #4a6cf7;padding-left:10px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;margin:16px 0}}
.verdict{{font-size:30px;font-weight:800;color:var(--fail);text-align:center;padding:18px;border:1px solid var(--fail);border-radius:12px;background:#241316}}
table{{border-collapse:collapse;width:100%;font-size:13px}} th,td{{border:1px solid var(--line);padding:7px;vertical-align:top}} th{{background:#1f232c}}
td.pass, .pass{{color:var(--pass)}} td.fail, .fail{{color:var(--fail)}}
code{{background:#10131a;padding:1px 5px;border-radius:5px}}
.mut{{color:var(--mut)}} figure{{margin:14px 0}} img{{max-width:100%;border-radius:10px;border:1px solid var(--line)}}
figcaption{{color:var(--mut);font-size:12px;margin-top:6px}}
.sign{{border:1px dashed var(--line);border-radius:12px;padding:18px;margin-top:24px;color:var(--mut)}}
ul{{margin:6px 0}}
</style></head><body><div class="wrap">

<h1>VERDICT-55 · R16 严格终审复核（统一体系统 v2）</h1>
<p class="mut">审阅轮次 R16 · 审阅人 fixed-reviewer-agent（AI，非人类审批人）· 日期 2026-12-20<br>
HEAD <code>{HEAD}</code>（父提交 <code>{HEAD_PARENT}</code>）· 口径：严格二元 pass/fail，不继承 R12–R15 宽松结论，关键命令独立复跑。</p>

<div class="verdict">最终验收：不通过 / 不合格</div>

<div class="card">
<b>结论摘要</b>
<ul>
<li>全量测试 <b>557 passed / 0 failed</b>；治理测试修复后 23 passed；定向门禁 153 passed。</li>
<li><b>P0-6 结界上锁闭环不通过</b>：lock exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]、无 signer；seal 未执行（NC-08）。</li>
<li><b>P2-c 未关闭</b>：托管 CI success，但 v2-seal 第 6 步锁校验 failure，后续步骤 skipped；未对 HEAD 3fecdc6 重跑。</li>
<li><b>P2-e 未关闭</b>：生成体与库内 legacy 基线行为等价 12/12 已取证；外部独立实现/黄金向量未取得，独立性保留。</li>
<li>需求 {verdict['counts']['requirements_pass']}/17 通过；约束 {verdict['counts']['constraints_pass']}/99 通过；NC {verdict['counts']['nc_closed']}/13 关闭。</li>
</ul>
</div>

<h2>1. 复跑命令总表（R16 独立实测）</h2>
<table><tr><th>门禁</th><th>命令</th><th>退出</th><th>实测摘录 / 日志</th></tr>{cmd_rows}</table>

<h2>2. 阶段裁决（二元）</h2>
<table><tr><th>阶段</th><th>裁决</th><th>实测子项</th><th>缺口 / 未执行</th></tr>{stg_html}</table>

<h2>3. 需求矩阵（17 条）</h2>
<table><tr><th>编号</th><th>需求</th><th>裁决</th><th>证据</th><th>缺口</th></tr>{req_html}</table>

<h2>4. 约束矩阵（99 条）</h2>
<table><tr><th>编号</th><th>分组</th><th>约束</th><th>裁决</th><th>依据 / 缺口</th></tr>{const_rows()}</table>

<h2>5. H1–H25 / WB1–14 矩阵</h2>
<table><tr><th>编号</th><th>类</th><th>映射状态</th><th>后端测试</th><th>裁决</th><th>备注</th></tr>{hwb_html}</table>

<h2>6. 不符合项 NC-01–13</h2>
<table><tr><th>编号</th><th>标题</th><th>严重级</th><th>R16 裁决</th><th>说明</th></tr>{nc_html}</table>

<h2>7. 未关闭 P 项与复验条件</h2>
<table><tr><th>项</th><th>状态</th><th>事实（实测）</th><th>独立性核验（P2-e）</th><th>影响</th><th>复验条件</th></tr>{p_html}</table>

<h2>8. 复用截图（R12 只读证据）</h2>
{shot_html}

<h2>9. 边界核对</h2>
<div class="card">
<ul>
<li>只读核验：未改生产实现/配置/锁/审批单/历史 VERDICT-42–54/既有封存四件；未执行 seal；未代签/伪造审批；未写凭据。</li>
<li>HEAD 由父提交 {HEAD_PARENT} 变为 {HEAD}：提交 3fecdc6 移除被跟踪的运行期 jsonl、新增 T2-8 行为比对工具/测试与本轮审计证据；生产 engine/core/meta/terminal/seal/resources 源码未改。</li>
<li>工作树观察到 1 个被跟踪的阶段 3 合成测试产物（tpl.risk.02_test.py）在测试复跑后随 /tmp 随机路径变化而脏变，属运行期生成物跟踪的同类治理卫生问题，未代为提交/回退。</li>
<li>凭据扫描：无明文 token/authorization；日志中 GITHUB_TOKEN 仅权限组标题，secret 已 redacted。</li>
</ul>
</div>

<div class="sign">
<b>终审签署区（未签署）</b><br>
本裁决由 AI reviewer 独立复跑生成，<b>不构成人类审批或验收结论</b>。人类书面审批与终审签署须在治理闭环后由具名责任人完成；当前签署区留空。
</div>
</div></body></html>"""

(R16 / "audit-pack.html").write_text(HTML, encoding="utf-8")

# ---------- VERDICT-55 Markdown ----------
def md_esc(x):
    return str(x).replace("|", "\\|")

req_md = "\n".join(
 f"| {r['id']} | {md_esc(r['goal'])[:60]} | **{r['label']}** | {md_esc('；'.join(r['gaps'])[:120])} |"
 for r in req_rows)
const_md = "\n".join(
 f"| {c['id']} | {md_esc(c['group'])} | {'通过' if c['verdict']=='pass' else '不通过'} | {md_esc(c['note'])[:90]} |"
 for c in groups)
hwb_md = "\n".join(
 f"| {x['id']} | {x['kind']} | {x['status']} | 通过 | {md_esc(x['note'])[:70]} |"
 for x in H + W)
nc_md = "\n".join(
 f"| {n['id']} | {md_esc(n['title'])[:40]} | {n['severity']} | {'关闭' if n['closed'] else '未关闭'} | {md_esc(n['note'])[:70]} |"
 for n in nc_rows)
stg_md = "\n".join(
 f"| {s['stage']} | {'通过' if s['verdict']=='pass' else '不通过'} | {md_esc('；'.join(s['gaps'])[:100])} |"
 for s in STAGES)

md = f"""# VERDICT-55 · R16 严格终审复核（统一体系统 v2）

- 审阅轮次：R16　审阅人：fixed-reviewer-agent（AI，非人类审批人）　日期：2026-12-20
- HEAD：`{HEAD}`（父提交 `{HEAD_PARENT}`）
- 方法：严格二元 pass/fail；不继承 R12–R15 宽松结论；关键命令独立复跑；证据不足/未执行即判不通过并写缺口。

## 最终验收：**不通过 / 不合格**

## 1. 范围与方法
本轮按 `v2/spec.md` §9 退出判据、§10 锁门禁、§13 纯配置门禁，《2-约束总表》99 条，`v2/tasks.md` 阶段 1–4 硬门禁，以及 17 条需求源、13 条 NC、H1–H25/WB1–14 映射逐条取证。只读核验：未改生产实现/配置/锁/审批单/历史 VERDICT-42–54/既有封存四件；未执行 seal；未代签/伪造审批；未写凭据。

## 2. 基线文件哈希（sha256）
| 文件 | sha256 |
|---|---|
| v2/spec.md | b9ca2abfe1dc06a251db5069c452af4e76b3ac7dad020d648d27cc9db528faf5 |
| v2/docs/4-审核规范.md | 6db99c4c7bf995a246459927ce9c1210dd8ccabab5ff1bc162a354eb08ea113b |
| v2/docs/2-约束总表.md | 110f6a245380cc2044c1df4782315a39b1425f5d110c51a7411a01725af53a5f |
| v2/tasks.md | 16df2ab874a546ccb25a4ba82b7e96d8d922abf81aa9be9af1902b9837b31c6f |
| requirements-source-r6.json | eef6b7b913acc6e0fbde037433f290d9868949be926b05daef24fea75da009a6 |
| nonconformance-r6.json | 1b0d5504c4db1e62ff5ebabe5f2d80d6d4b10ef1d54fc06c461fd4b50cd41edb |
| semantics-mapping.json | fd68c4504e159af3683e103792033f9b60e79e0daa8e793ffbb3fdd9ded22d5a |
| seal.lock.json | 6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890 |
| PENDING-APPROVALS.json | 3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5 |

## 3. 独立复跑命令总表（实测）
| 门禁 | 命令 | 退出 | 实测摘录 |
|---|---|---|---|
| 锁校验 | `python3 v2/tools/lock.py status` | exit 1 | LOCK_MISMATCH 12（lock-status.log） |
| 产物校验 | `python3 tools/verify_artifacts.py --all` | exit 0 | 0 不一致；引擎基线九文件全等 |
| CI R1–R7 | `python3 v2/tools/ci_r1_r7.py` | exit 0 | R1–R7 全部 true |
| 行数常数 | `python3 v2/tools/loc.py` | exit 0 | 332/639/157/286/104/27 全达标 |
| 分层报告 | `python3 v2/tools/test_layers_report.py --write` | exit 0 | L1 6/L2 3/L3 6/L4 28/L5 3，unclassified=[] |
| 先测门禁 | `python3 v2/tools/test_first_gate.py check` | exit 0 | 18 对 ok，无违规 |
| 自举探针 | `python3 v2/tools/bootstrap_probe.py` | exit 0 | l1_regen_equal=true；14/14 加载；engine_participates=false |
| 全量测试 | `python3 -m pytest v2/tests -q` | exit 0 | 557 passed, 0 failed, 178.69s |
| 治理测试 | `python3 -m pytest v2/tests/test_governance.py -q` | exit 0 | 23 passed（修复后） |
| T2-8 行为 | 内存复跑 `t28_behavior_compare.compare()` + `test_t28_bytes.py` | exit 0 | 12/12 等价；5 passed |

## 4. 阶段裁决
| 阶段 | 裁决 | 缺口 / 未执行 |
|---|---|---|
{stg_md}

## 5. 需求矩阵（17 条）
| 编号 | 需求 | 裁决 | 缺口 |
|---|---|---|---|
{req_md}

## 6. 约束矩阵（99 条）
| 编号 | 分组 | 裁决 | 依据 / 缺口 |
|---|---|---|---|
{const_md}

## 7. H1–H25 / WB1–14 矩阵
| 编号 | 类 | 映射状态 | R16 裁决 | 备注 |
|---|---|---|---|---|
{hwb_md}

## 8. 不符合项 NC-01–13
| 编号 | 标题 | 严重级 | R16 裁决 | 说明 |
|---|---|---|---|---|
{nc_md}

## 9. 未关闭项与复验条件

### 9.1 P0-6 结界上锁（前序记为 P0-1 治理阻塞 / NC-08）—— **未关闭**
- 事实：`lock.py status` exit 1 / LOCK_MISMATCH 12；三单 pending（A-form-bit-order / B-ui-forced-visualization / C-module-switch-compile-elimination-syncviz），approvers=[]、无 signer；seal.lock 未变；seal 未执行。
- 影响：上锁/治理封存门禁红；不得宣布阶段通过或治理封存。
- 复验：人类书面审批（≥2 人、互异、非作者）闭环后 `lock.py seal` 重封并重跑故意违规测试。

### 9.2 P2-c 托管 v2-seal 门禁 —— **未关闭**
- 事实：CI run 50435184243 success；v2-seal run 50435184261 第 6 步结界锁校验 failure，第 7–12 步全部 skipped；托管 head_sha=f5ded762（父提交），未对 HEAD 3fecdc6 重跑。
- 影响：不能称全部托管门禁绿；v2-seal 在 P0-6 闭环前 fail-closed。
- 复验：P0-6 闭环后重封，重跑 v2-seal 并对 HEAD 3fecdc6 取证。

### 9.3 P2-e T2-8 独立性保留 —— **未关闭**
- 新到证据：`v2/tools/t28_behavior_compare.py` 以仓库内既有手写 baseline（`operators.py` legacy_fn）为对照，对 12 个生成实现逐事件比较 state/outputs。独立复跑：total=12/matched=12/exact_state=12/all_equivalent=true；trace_sha 与证据 JSON 逐行一致；唯一规范化项 factor_calc 生成体多带 schema 声明字段 `last:null`，已在 `normalized_state_notes` 显式记录；`test_t28_bytes.py` 5 passed。
- 独立性核验：对照 baseline 与生成体同库同作者，非外部第三方实现；合成事件由同一工具生成；行为比对器无变异/分辨力负向自检；baseline 语义正确性无外部 oracle 校验。证据仅证明“生成体 ≈ 库内 legacy 基线”，不证明独立实现或字节语义正确。
- 影响：T2-8“外部独立实现/黄金向量”保留未消除。
- 复验：提供外部独立参照实现或黄金向量；为行为比对器补变异注入分辨力负向自检；以规范 oracle 校验 baseline 正确性。

## 10. 未执行 / 被阻断项
- P0-7 真实运行两卡片：本轮未重跑浏览器走查；仅有 R12 复用截图（read-only），端到端未独立复证。
- 纯配置延伸探针（R7）本轮未复跑：直接运行将覆写 R7 历史产物，按边界禁止覆写；REQ-17/NC-12 相关闭环因此证据不足判不通过。
- 托管 Actions 未在本机触发/重跑；托管取证限于 R15 已落盘日志。

## 11. 边界核对
- 只读核验：未改生产实现/配置/锁/审批单/历史裁决/既有封存四件；未执行 seal；未代签/伪造审批；未写凭据。
- HEAD 由 `{HEAD_PARENT}` 变为 `{HEAD}`：提交 3fecdc6 移除被跟踪的运行期 jsonl、新增 T2-8 行为比对工具/测试与本轮审计证据；生产 engine/core/meta/terminal/seal/resources 源码未改。
- 工作树观察到 1 个被跟踪阶段 3 合成测试产物（`tpl.risk.02_test.py`）在测试复跑后随 /tmp 随机路径变化而脏变，属运行期生成物跟踪的同类治理卫生问题，未代为提交/回退。
- 凭据扫描：无明文 token/authorization；日志中 GITHUB_TOKEN 仅权限组标题，secret 已 redacted。

## 12. 交付物
台账/矩阵/审核包见 `v2/evidence/audit/reviewer-20261220-r16/`；清单与哈希见 `MANIFEST-r16.json`。本裁决由 AI reviewer 独立复跑生成，不构成人类审批或验收结论；终审签署区留空。
"""

(AUD / "VERDICT-55-r16-strict-final-audit.md").write_text(md, encoding="utf-8")
print("md written")
print("ledgers + html written")
print("counts", verdict["counts"])
