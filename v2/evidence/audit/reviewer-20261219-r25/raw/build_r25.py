"""R25 台账生成：以 R24 台账为底本，按 R25 托管证据独立核验结果逐条更新；不继承 R24 结论，未关闭项不软化。

R25 增量事实（raw/hosted-verify.log 可复核）：
  托管原始证据在 v2/evidence/r24/hosted/：
    CI run 50483580649（head 7dd77b2，completed/success，8/8 步 success）；
    v2-seal run 50483580629（head 7dd77b2，completed/success，16/16 步 success）；
  8 个文件 sha256/bytes 与 hosted-evidence-meta.json 一致；
  step6 结界锁通过（7 组结界文件与锁一致、无待审批）；step9 pytest 597 + unittest 11；
  step10 layers+first gate；R1–R7 true；stage3 six_6=100 all_done；stage4 B3 n=20 all_ok；
  zip 逐步正文与散落日志一致；无 skipped/continue-on-error/|| true；无凭据泄露；
  7dd77b2..67414f9 仅证据/审核文件，无生产代码改动。
  P2-c 据此改判通过/关闭；P2-e、REQ-01/11/13/15、NC-01/02、H/WB 未闭项继续保留。
"""
from __future__ import annotations
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[5]
R24 = ROOT / "v2/evidence/audit/reviewer-20261219-r24"
R25 = ROOT / "v2/evidence/audit/reviewer-20261219-r25"
R25.mkdir(parents=True, exist_ok=True)

def load(n): return json.loads((R24 / f"{n}.json").read_text(encoding="utf-8"))

cl, rl, hw, nc, st = (load(x) for x in
    ["constraints-ledger", "requirements-ledger", "hwb-ledger", "nc-ledger", "stage-ledger"])

R25_HOSTED = (
    "R25 本地原始托管证据核验：seal run 50483580629（head 7dd77b2）16/16 success，"
    "step6 结界锁通过（7 组结界文件与锁一致、无待审批）、step9 pytest 597 + unittest 11、"
    "step10 layers+先测后开发门禁、R1–R7 true、stage3 six_6=100 all_done、stage4 B3 n=20 all_ok；"
    "CI run 50483580649 8/8 success；zip 逐步正文与散落日志一致；无 skipped/continue-on-error/|| true；无凭据泄露。"
)

# ---------- 约束：99 条维持二元；G6 补 R25 托管佐证 ----------
for x in cl["constraints"]:
    if x["id"] == "G6":
        ev = x.get("evidence") or {}
        ev["excerpt"] = (ev.get("excerpt") or "") + " " + R25_HOSTED
        ev["evidence_file"] = "raw/hosted-verify.log"
        x["evidence"] = ev

# ---------- 需求：P2-c 证据已补齐；REQ 未闭项保留 fail ----------
REQ_NOTE = {
 "REQ-01": "活系统技术闭环有测试证据；托管门禁原始证据 R25 已独立核验。最终放行仍须稳定版人类终审与治理封存；P2-e 外部参照仍缺，本轮不判通过。",
 "REQ-11": "四入口同配置同哈希为仓库内部证据，无外部独立对照实现或黄金向量；入口一致性未经第三方独立来源复核（同 P2-e）。",
 "REQ-13": "阶段 3/4 机器门禁绿，托管 v2-seal 原始证据 R25 已核验（seal 50483580629 16/16 success）；阶段四件汇报尚未在稳定版治理下封存。",
 "REQ-15": "量化业务铺开的真实运行证据未全量闭环；signal_pool 子体 delay/drain 在父体生成代码内联、未单独注册进引擎；无外部第三方独立对照/黄金向量。",
}
REQ_GAP = {
 "REQ-01": "最终验收未在稳定版治理闭环下达成：稳定版人类终审未完成；P2-e 外部独立参照/黄金向量仍缺（托管门禁原始证据 R25 已补齐并核验）。",
 "REQ-11": "四入口同哈希为内部证据；缺外部独立参照实现/黄金向量，入口一致性未经第三方独立来源复核。",
 "REQ-13": "阶段四件汇报尚未在稳定版治理下封存；P2-e 外部独立参照/黄金向量未取得。（托管门禁原始证据 R25 已取得并独立核验：seal 50483580629 head 7dd77b2 16/16 success。）",
 "REQ-15": "模板在合成/临时引擎运行；量化业务语义未全量闭环；signal_pool 子体内联；无外部第三方独立对照/黄金向量。",
}
for x in rl["requirements"]:
    if x["id"] in REQ_NOTE:
        x["note"] = REQ_NOTE[x["id"]]
        x["gaps"] = [REQ_GAP[x["id"]]]

# ---------- NC：R25 无新关闭；NC-01/02 保留 open ----------
for x in nc["ncs"]:
    if x["id"] == "NC-01":
        x["note"] = "R25 未新增 H1–H25 人工界面完整度实现；继续保留（后续设计规格，非阶段 2 门禁）。"
    elif x["id"] == "NC-02":
        x["note"] = "R25 未新增 WB1–14 自由设计工作台 v2.0 完整验收实现；继续保留（后续设计规格）。"

# ---------- 阶段：Stage4 仍 fail（P2-e 外部参照未取得） ----------
for s in st["stages"]:
    if s["stage"] == "STAGE-4":
        s["gaps"] = ["T2-8 外部独立参照/黄金向量未取得（P2-e 保留）；内部等价不等同于外部独立语义复核。托管 seal 原始证据 R25 已核验。"]

def write(n, obj): (R25 / f"{n}.json").write_text(json.dumps(obj, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
write("constraints-ledger", cl); write("requirements-ledger", rl); write("hwb-ledger", hw)
write("nc-ledger", nc); write("stage-ledger", st)

def cnt(lst): return sum(x["verdict"]=="pass" for x in lst), sum(x["verdict"]=="fail" for x in lst)
cp,cf=cnt(cl["constraints"]); rp,rf=cnt(rl["requirements"]); hp,hf=cnt(hw["H"]); wp,wf=cnt(hw["WB"])
nc_closed=sum(x["closed"] for x in nc["ncs"]); nc_open=len(nc["ncs"])-nc_closed
print(f"CON {cp}/{cf}  REQ {rp}/{rf}  H {hp}/{hf}  WB {wp}/{wf}  NC {nc_closed}/{nc_open}")
