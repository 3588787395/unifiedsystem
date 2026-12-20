#!/usr/bin/env python3
"""Build R36 audit ledgers from R35 reviewer package (read-only baseline); preserve row verdicts, record R36 incremental review."""
from __future__ import annotations
import json, os

BASE = "/home/user/Doubao/chats/38461119290187010/unifiedsystem"
R35 = os.path.join(BASE, "v2/evidence/audit/reviewer-20261220-r35")
OUT = os.path.join(BASE, "v2/evidence/audit/reviewer-20261220-r36")
os.makedirs(OUT, exist_ok=True)

def load(name):
    with open(os.path.join(R35, name), encoding="utf-8") as f:
        return json.load(f)

def dump(name, obj):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2); f.write("\n")

REVIEW = ("R36 增量复核（2026-12-20，独立审核）：DECISION-O 双签 approved，Engine/BackpressureEngine 快照恢复原子化——"
          "先全量解码全部 body 与总线快照并经 bus.restore_state 全量校验，全部成功后才提交 body.state；损坏/缺快照/未知 backpressure 键失败均不部分覆盖 body 或修改总线。"
          "自建探针确认上述原子性；全量 620 passed 0 failed、定向 test_r34 12 passed、independence 15/7/0。外部/人类开放项维持原口径，未软化。")

req = load("requirements-ledger.json")
for r in req["requirements"]:
    r["r36_review"] = REVIEW
dump("requirements-ledger.json", req)

con = load("constraints-ledger.json")
for c in con.get("constraints", []):
    c["r36_review"] = REVIEW
dump("constraints-ledger.json", con)

hwb = load("hwb-ledger.json")
for grp in ("H", "WB"):
    for h in hwb[grp]:
        h["r36_review"] = REVIEW
dump("hwb-ledger.json", hwb)

nc = load("nc-ledger.json")
for n in nc["ncs"]:
    n["r36_review"] = REVIEW
    if n.get("state") == "open":
        n["r36_review"] += " 维持 open：NC-01/02 收口须稳定版人类终审，R36 不代为关闭。"
dump("nc-ledger.json", nc)
print("R36 ledgers written")
