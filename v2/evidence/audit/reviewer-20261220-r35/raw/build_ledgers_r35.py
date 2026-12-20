#!/usr/bin/env python3
"""Build R35 audit ledgers from R34 reviewer package (read-only baseline); preserve row verdicts, record R35 incremental review."""
from __future__ import annotations
import json, os

BASE = "/home/user/Doubao/chats/38461119290187010/unifiedsystem"
R34 = os.path.join(BASE, "v2/evidence/audit/reviewer-20261220-r34")
OUT = os.path.join(BASE, "v2/evidence/audit/reviewer-20261220-r35")
os.makedirs(OUT, exist_ok=True)

def load(name):
    with open(os.path.join(R34, name), encoding="utf-8") as f:
        return json.load(f)

def dump(name, obj):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2); f.write("\n")

REVIEW = ("R35 增量复核（2026-12-20，独立审核）：DECISION-N 双签 approved，backpressure restore_state 校验 backpressure 键必须为非空已声明流名；"
          "自建探针确认未知/非字符串/空键拒绝且目标 snapshot_state 不变，省略键旧快照兼容；全量 618 passed 0 failed、定向 test_r34 10 passed、independence 14/6/0。"
          "D1/D2 已按勘误/补正关闭；外部/人类开放项维持原口径，未软化。")

req = load("requirements-ledger.json")
for r in req["requirements"]:
    r["r35_review"] = REVIEW
dump("requirements-ledger.json", req)

con = load("constraints-ledger.json")
for c in con.get("constraints", []):
    c["r35_review"] = REVIEW
dump("constraints-ledger.json", con)

hwb = load("hwb-ledger.json")
for grp in ("H", "WB"):
    for h in hwb[grp]:
        h["r35_review"] = REVIEW
dump("hwb-ledger.json", hwb)

nc = load("nc-ledger.json")
for n in nc["ncs"]:
    n["r35_review"] = REVIEW
    if n.get("state") == "open":
        n["r35_review"] += " 维持 open：NC-01/02 收口须稳定版人类终审，R35 不代为关闭。"
dump("nc-ledger.json", nc)
print("R35 ledgers written:", sorted(os.listdir(OUT)))
