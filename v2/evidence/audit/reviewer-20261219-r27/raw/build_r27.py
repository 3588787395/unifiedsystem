"""R27 台账/verdict/progress 生成：以 R26 台账为只读底本，按 R27 独立复跑结果逐条更新；不继承 R26 结论，未关闭项不软化。

R27 增量事实（raw/ 日志可复核）：
  - 本地全量 pytest 597 passed in 190.36s exit 0；治理子集 126 passed in 40.71s；unittest discover 11 OK；
    cli verify mismatches=[]；independent_oracle 15 产物 ok mutation_detected=true；T2-8 13/13；
    loc/layers/first gate/bootstrap/stage3/stage4/v10/ci-r1-r7 全绿；
  - 真实浏览器 E2E（Playwright + Chromium headless，1440×900）本轮重跑：24 步全 true、all_ok=true、
    engine_errors=[]、6 张 1440×900 截图；定向 pytest test_ui_e2e_browser 1 passed 15.23s；
  - 第二语义 oracle 干净环境（env -i, PYTHONHASHSEED=123）复跑：13/13 consistent、semantic_deviating=[]、
    supplementary 2/2；expected.json sha 9abab65d…；sink JSONL sha 1e9302fe…；run1 与 envc traces/sink 字节一致；
  - r26 托管原始件 v2/evidence/r26/hosted/ 独立核验：CI 50491058298 8/8 success、seal 50491058331 16/16 success，
    head 010d0376…，9 文件 sha/bytes 与 meta 一致，无 skipped/绕过/凭据泄露；
  - P2-e 严格复核仍判不通过（保留）：缺口⑤README 口径已修复、缺口⑥跨环境确定性已复现缩小；
    缺口①外部性/②身份冲突/③8 类数值覆盖/④空格 source 核对仍在；P2-c 维持通过/关闭；
    REQ-01/11/13/15、NC-01/02、H/WB 未闭项继续保留。
"""
from __future__ import annotations
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[5]
R26 = ROOT / "v2/evidence/audit/reviewer-20261219-r26"
R27 = ROOT / "v2/evidence/audit/reviewer-20261219-r27"
R27.mkdir(parents=True, exist_ok=True)

def load(n): return json.loads((R26 / f"{n}.json").read_text(encoding="utf-8"))
cl, rl, hw, nc, st = (load(x) for x in
    ["constraints-ledger", "requirements-ledger", "hwb-ledger", "nc-ledger", "stage-ledger"])

R27_HOSTED = (
    "R27 复核 r26 托管原始件（v2/evidence/r26/hosted/）：CI run 50491058298（workflow 459984255，repo 3588787395/unifiedsystem，"
    "head 010d0376e8681f8c07d2d7627d28a92c346d526f，push，completed/success，job verify 8/8 success）；"
    "v2-seal run 50491058331（workflow 459984256，同 repo，同 head，push，completed/success，job seal 16/16 success）。"
    "9 文件 sha256/bytes 与 hosted-evidence-meta.json 全等；step6 结界锁通过；step9 pytest 597 + unittest Ran 11；"
    "step10 layers+first gate；step11 R1–R7 true；step12 stage3 six_6=100 all_done；step13 stage4 B3_n=20 all_ok；"
    "zip 逐步正文与散落日志一致；无 skipped/continue-on-error/|| true；无 ghp_/github_pat_/Authorization 泄露。"
    "局限：仅核验本地原始下载件，未联网回拉服务端；托管 run head 为 010d037，当前 HEAD f876eda 未在托管重跑。"
)

# ---------- 约束：99 条维持二元；G6 补 R27 托管佐证 ----------
for x in cl["constraints"]:
    if x["id"] == "G6":
        ev = x.get("evidence") or {}
        ev["excerpt"] = (ev.get("excerpt") or "") + " " + R27_HOSTED
        ev["evidence_file"] = "raw/hosted-verify.log"
        x["evidence"] = ev

# ---------- 需求：未闭项保留 fail；note 更新为 R27 复核口径 ----------
REQ_NOTE = {
 "REQ-01": "活系统技术闭环有测试证据（R27 本地全量 597 passed、托管 seal 50491058331 16/16 success 已复核）。最终放行仍须稳定版人类终审与治理封存；P2-e 外部独立参照/黄金向量仍未取得，本轮不判通过。",
 "REQ-11": "四入口同配置同哈希为仓库内部证据，无外部独立对照实现或黄金向量；入口一致性未经第三方独立来源复核（同 P2-e）。",
 "REQ-13": "阶段 3/4 机器门禁绿，托管 v2-seal 原始证据 R27 已复核（seal 50491058331 16/16 success，head 010d037）；阶段四件汇报尚未在稳定版治理下封存。",
 "REQ-15": "量化业务铺开的真实运行证据未全量闭环；signal_pool 子体 delay/drain 在父体生成代码内联、未单独注册进引擎；无外部第三方独立对照/黄金向量。",
}
REQ_GAP = {
 "REQ-01": "最终验收未在稳定版治理闭环下达成：稳定版人类终审未完成；P2-e 外部独立参照/黄金向量仍缺（托管门禁原始证据 R27 已复核：seal 50491058331 head 010d037 16/16 success）。",
 "REQ-11": "四入口同哈希为内部证据；缺外部独立参照实现/黄金向量，入口一致性未经第三方独立来源复核。",
 "REQ-13": "阶段四件汇报尚未在稳定版治理下封存；P2-e 外部独立参照/黄金向量未取得。（托管门禁原始证据 R27 已取得并独立核验：seal 50491058331 head 010d037 16/16 success。）",
 "REQ-15": "模板在合成/临时引擎运行；量化业务语义未全量闭环；signal_pool 子体内联；无外部第三方独立对照/黄金向量。",
}
for x in rl["requirements"]:
    if x["id"] in REQ_NOTE:
        x["note"] = REQ_NOTE[x["id"]]
        x["gaps"] = [REQ_GAP[x["id"]]]

# ---------- NC：R27 无新关闭；NC-01/02 保留 open ----------
for x in nc["ncs"]:
    if x["id"] == "NC-01":
        x["note"] = "R27 24 步真实浏览器 E2E 直接覆盖了 H9/H11/H17/H18/H19/H20/H22 的对应控制，但 H1–H8/H10/H12–H16/H21/H23/H25 人工界面完整度仍未逐项闭环；继续保留（后续设计规格，非阶段 2 门禁）。"
    elif x["id"] == "NC-02":
        x["note"] = "R27 24 步真实浏览器 E2E 直接覆盖了 WB8 删除检验；WB1–7/WB14 自由设计工作台 v2.0 完整验收仍未逐项闭环；继续保留（后续设计规格）。"

# ---------- 阶段：Stage4 仍 fail（P2-e 外部参照未取得） ----------
for s in st["stages"]:
    if s["stage"] == "STAGE-4":
        s["gaps"] = ["T2-8 外部独立参照/黄金向量未取得（P2-e 保留）；内部等价不等同于外部独立语义复核。托管 seal 原始证据 R27 已复核（seal 50491058331 head 010d037 16/16 success）。"]

# ---------- H/WB：仅 24 步 E2E 直接证据覆盖项改判 ----------
EVID = "v2/evidence/ui-e2e-r18/ui-e2e-evidence.json"
def pass_entry(entry, step, detail, gap_desc, impact, retest):
    entry["verdict"] = "pass"
    entry["evidence"] = {
        "kind": "direct",
        "ref": f"ui_e2e_browser.py step {step}",
        "excerpt": f"R27 真实浏览器（Playwright+Chromium headless 1440×900）本轮重跑 24 步全 true、all_ok=true、engine_errors=[]；步骤 {step} 观测：{detail}",
        "evidence_file": EVID,
        "gap": {"desc": gap_desc, "impact": impact, "retest": retest},
    }
    entry["note"] = "R27 改判通过：24 步 E2E 直接证据覆盖本条目核心控制；残余 facet 见证据 gap。"

R27_PASS = {
 "H9": ("19_autofix", "autofix ok=true，problems=[]、fixed_streams=[]",
        "问题定位/修复建议未在真实失败样本中逐项展示；一键修复仅在无现存问题场景触发。",
        "问题定位与修复建议链路尚未在失败样本中被逐项证明。",
        "注入一个真实校验/测试失败样本，复现问题定位、修复建议与一键修复安全项并留存截图/日志。"),
 "H11": ("20_artifact_preview_hash", "产物预览返回 hash=750043c9…cc129e4，keys 含 code/hash/head/id/ok/readonly",
        "生成物只读属性在本轮以 readonly 键记录，未通过二次写入尝试反证不可变。",
        "生成物不可变约束未由写入反证。",
        "对预览生成物发起一次拒绝写入尝试，断言被拒且哈希不变。"),
 "H17": ("18_ai_propose_and_reject", "ai_propose ok=true，建议卡片操作后文本『已拒绝』",
        "采纳路径（只走 Definition API）本轮未操作；拒绝只改定义由后端测试覆盖，E2E 未反证拒绝后配置零改动。",
        "AI 采纳路径与拒绝后配置零改动未在浏览器内逐项反证。",
        "在浏览器内走通采纳（只走 Definition API）与拒绝（配置零改动）两条路径并留存证据。"),
 "H18": ("14_command_palette_search", "命令面板打开、全局搜索命中并点击定位；15_command_palette_locate 定位成功",
        "命令面板是否覆盖所有操作、全局搜索是否可定位事件/产物，本轮只验证了统一体/流/问题命中，未穷尽操作与对象类型。",
        "全操作覆盖与全对象类型定位未被穷尽证明。",
        "遍历命令面板操作清单与全局搜索对象类型，逐项断言可定位并留存证据。"),
 "H19": ("22_bottom_tabs_and_status_bar", "底部 8 页签 issues/tests/diff/artifacts/timers/snapshot/audit/collab 内容齐全",
        "各页签内容完整性（失败详情 diff、风险标记等）未在本轮逐项断言。",
        "底部各页签内容深度未逐项证明。",
        "逐页签打开并断言其内容与对应测试/审查结果一致，留存截图。"),
 "H20": ("22_bottom_tabs_and_status_bar", "状态栏『体:16 | 校验:通过 | 测试:通过 | 生成哈希:750043c9530e | 发布:Published』",
        "哈希/发布状态随校验、测试、发布变化的联动未在本轮逐态切换断言。",
        "状态栏字段联动未被逐态证明。",
        "在校验失败/测试失败/未发布/已发布各态切换，断言状态栏字段联动正确。"),
 "H22": ("23_panel_collapse_restore", "侧栏折叠后 #wb-side 不可见、恢复后可见（hidden=true、shown=true）",
        "拖拽/停靠与布局按用户保存本轮未操作；仅折叠/恢复被验证。",
        "面板拖拽/停靠/布局持久化未被证明。",
        "操作拖拽、停靠与布局保存/恢复，断言布局持久化并留存证据。"),
}
R27_PASS_WB = {
 "WB8": ("24_delete_removes_from_engine", "selected=probe.ui_r18、ok=true、gone=true（已从 engine.bodies 移除）、apply_requested=true；阶段3 six_6_delete_keeps_others_run=100",
        "children 子体边界与跨体连线约束在本轮 E2E 只验证删除传播；其余体可编译运行由后端删除测试与 stage3 six_6 覆盖。",
        "children 边界/跨体连线未在浏览器内逐项画图验证。",
        "在画布内画出 children 嵌套与跨体连线，断言边界约束生效；删除任一子体后其余仍可编译运行。"),
}

for entry in hw["H"]:
    if entry["id"] in R27_PASS:
        step, detail, g, imp, ret = R27_PASS[entry["id"]]
        pass_entry(entry, step, detail, g, imp, ret)
for entry in hw["WB"]:
    if entry["id"] in R27_PASS_WB:
        step, detail, g, imp, ret = R27_PASS_WB[entry["id"]]
        pass_entry(entry, step, detail, g, imp, ret)

# ---------- 写台账 ----------
def write(n, obj): (R27 / f"{n}.json").write_text(json.dumps(obj, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
write("constraints-ledger", cl); write("requirements-ledger", rl); write("hwb-ledger", hw)
write("nc-ledger", nc); write("stage-ledger", st)

def cnt(lst): return sum(x["verdict"]=="pass" for x in lst), sum(x["verdict"]=="fail" for x in lst)
cp,cf=cnt(cl["constraints"]); rp,rf=cnt(rl["requirements"]); hp,hf=cnt(hw["H"]); wp,wf=cnt(hw["WB"])
nc_closed=sum(x["closed"] for x in nc["ncs"]); nc_open=len(nc["ncs"])-nc_closed
print(f"CON {cp}/{cf}  REQ {rp}/{rf}  H {hp}/{hf}  WB {wp}/{wf}  NC {nc_closed}/{nc_open}")
