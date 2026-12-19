"""R26 台账生成：以 R25 台账为底本，按 R26 独立复跑/复核结果逐条更新；不继承 R25 结论，未关闭项不软化。

R26 增量事实（raw/ 日志可复核）：
  - 本地全量 pytest 597 passed in 223.41s exit 0；治理子集 126 passed；unittest 11 OK；
  - cli verify / independent_oracle / t28 / loc / ci_r1_r7 / layers / first gate / bootstrap / stage3 / stage4 / v10 全绿；
  - 第二语义 oracle 在独立环境重跑：13/13 consistent、semantic_deviating=[]、supplementary 2/2、determinism_all_equal=true；
    expected.json 与提交件字节一致（sha 9abab65d…），未回填修复后输出；
  - R25 托管原始件 v2/evidence/r25/hosted/ 独立核验：CI 50487544143 8/8 success、seal 50487544188 16/16 success，
    head b4f48997…，8 文件 sha/bytes 与 meta 一致，无凭据泄露，zip 正文一致；
  - P2-e 严格复核仍判不通过（保留）：第二 oracle 为同项目 mentor-agent 内部参照，未达规范“独立第三方实现或外部黄金向量”门槛；
    P2-c 维持通过/关闭；REQ-01/11/13/15、NC-01/02、H/WB 未闭项继续保留。
"""
from __future__ import annotations
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[5]
R25 = ROOT / "v2/evidence/audit/reviewer-20261219-r25"
R26 = ROOT / "v2/evidence/audit/reviewer-20261219-r26"
R26.mkdir(parents=True, exist_ok=True)

def load(n): return json.loads((R25 / f"{n}.json").read_text(encoding="utf-8"))

cl, rl, hw, nc, st = (load(x) for x in
    ["constraints-ledger", "requirements-ledger", "hwb-ledger", "nc-ledger", "stage-ledger"])

R26_HOSTED = (
    "R26 复核 R25 托管原始件（v2/evidence/r25/hosted/）：CI run 50487544143（workflow 459984255，repo 3588787395/unifiedsystem，"
    "head b4f4899713bcbee499bf8914112d67649bb89431，push，completed/success，job verify 8/8 success）；"
    "v2-seal run 50487544188（workflow 459984256，同 repo，同 head，push，completed/success，job seal 16/16 success）。"
    "8 文件 sha256/bytes 与 hosted-evidence-meta.json 全等；step6 结界锁通过（7 组结界文件与锁一致、无待审批）；"
    "step9 pytest 597 passed + unittest Ran 11；step10 layers+先测后开发门禁；step11 R1–R7 true；"
    "step12 stage3 six_6_delete_keeps_others_run=100、all_done=true；step13 stage4 B3_n=20、rollback_ok=true、"
    "engine_participates=false、all_ok=true；zip 逐步正文与散落日志一致；无 skipped/continue-on-error/|| true；无凭据泄露。"
    "局限：仅核验本地原始下载件，未联网回拉服务端；托管 run head 为 b4f4899，当前 HEAD 4a095d8 未在托管重跑。"
)

# ---------- 约束：99 条维持二元；G6 补 R26 托管佐证 ----------
for x in cl["constraints"]:
    if x["id"] == "G6":
        ev = x.get("evidence") or {}
        ev["excerpt"] = (ev.get("excerpt") or "") + " " + R26_HOSTED
        ev["evidence_file"] = "raw/hosted-verify.log"
        x["evidence"] = ev

# ---------- 需求：未闭项保留 fail；note 更新为 R26 复核口径 ----------
REQ_NOTE = {
 "REQ-01": "活系统技术闭环有测试证据（R26 本地全量 597 passed、托管 seal 50487544188 16/16 success 已复核）。最终放行仍须稳定版人类终审与治理封存；P2-e 外部独立参照/黄金向量仍未取得，本轮不判通过。",
 "REQ-11": "四入口同配置同哈希为仓库内部证据，无外部独立对照实现或黄金向量；入口一致性未经第三方独立来源复核（同 P2-e）。",
 "REQ-13": "阶段 3/4 机器门禁绿，托管 v2-seal 原始证据 R26 已复核（seal 50487544188 16/16 success，head b4f4899）；阶段四件汇报尚未在稳定版治理下封存。",
 "REQ-15": "量化业务铺开的真实运行证据未全量闭环；signal_pool 子体 delay/drain 在父体生成代码内联、未单独注册进引擎；无外部第三方独立对照/黄金向量。",
}
REQ_GAP = {
 "REQ-01": "最终验收未在稳定版治理闭环下达成：稳定版人类终审未完成；P2-e 外部独立参照/黄金向量仍缺（托管门禁原始证据 R26 已复核：seal 50487544188 head b4f4899 16/16 success）。",
 "REQ-11": "四入口同哈希为内部证据；缺外部独立参照实现/黄金向量，入口一致性未经第三方独立来源复核。",
 "REQ-13": "阶段四件汇报尚未在稳定版治理下封存；P2-e 外部独立参照/黄金向量未取得。（托管门禁原始证据 R26 已取得并独立核验：seal 50487544188 head b4f4899 16/16 success。）",
 "REQ-15": "模板在合成/临时引擎运行；量化业务语义未全量闭环；signal_pool 子体内联；无外部第三方独立对照/黄金向量。",
}
for x in rl["requirements"]:
    if x["id"] in REQ_NOTE:
        x["note"] = REQ_NOTE[x["id"]]
        x["gaps"] = [REQ_GAP[x["id"]]]

# ---------- NC：R26 无新关闭；NC-01/02 保留 open ----------
for x in nc["ncs"]:
    if x["id"] == "NC-01":
        x["note"] = "R26 未新增 H1–H25 人工界面完整度实现；继续保留（后续设计规格，非阶段 2 门禁）。"
    elif x["id"] == "NC-02":
        x["note"] = "R26 未新增 WB1–14 自由设计工作台 v2.0 完整验收实现；继续保留（后续设计规格）。"

# ---------- 阶段：Stage4 仍 fail（P2-e 外部参照未取得） ----------
for s in st["stages"]:
    if s["stage"] == "STAGE-4":
        s["gaps"] = ["T2-8 外部独立参照/黄金向量未取得（P2-e 保留）；内部等价不等同于外部独立语义复核。托管 seal 原始证据 R26 已复核（seal 50487544188 head b4f4899 16/16 success）。"]

def write(n, obj): (R26 / f"{n}.json").write_text(json.dumps(obj, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
write("constraints-ledger", cl); write("requirements-ledger", rl); write("hwb-ledger", hw)
write("nc-ledger", nc); write("stage-ledger", st)

def cnt(lst): return sum(x["verdict"]=="pass" for x in lst), sum(x["verdict"]=="fail" for x in lst)
cp,cf=cnt(cl["constraints"]); rp,rf=cnt(rl["requirements"]); hp,hf=cnt(hw["H"]); wp,wf=cnt(hw["WB"])
nc_closed=sum(x["closed"] for x in nc["ncs"]); nc_open=len(nc["ncs"])-nc_closed
print(f"CON {cp}/{cf}  REQ {rp}/{rf}  H {hp}/{hf}  WB {wp}/{wf}  NC {nc_closed}/{nc_open}")
