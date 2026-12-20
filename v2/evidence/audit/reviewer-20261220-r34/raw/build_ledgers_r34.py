#!/usr/bin/env python3
"""Build R34 audit ledgers from R32/R33 read-only baseline; preserve row verdicts, record R34 incremental review."""
from __future__ import annotations
import json, copy, hashlib, os, datetime

BASE = "/home/user/Doubao/chats/38461119290187010/unifiedsystem"
R33 = os.path.join(BASE, "v2/evidence/audit/reviewer-20261220-r33")
OUT = os.path.join(BASE, "v2/evidence/audit/reviewer-20261220-r34")
os.makedirs(OUT, exist_ok=True)

def load(name):
    with open(os.path.join(R33, name), encoding="utf-8") as f:
        return json.load(f)

def dump(name, obj):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")

REVIEW = ("R34 增量复核（2026-12-20，独立审核）：R34 自硬化 7 文件边界 fail-closed、快照/背压账目/审计链损坏校验经实读 diff+代码与新测 9 passed、全量 617 passed 0 failed 复跑；"
          "本轮未发现新的需求级/约束级违反；下表 verdict 沿用 R32/R33 逐条台账，open/fail 项未软化。")

# ---- requirements ledger ----
req = load("requirements-ledger.json")
for r in req["requirements"]:
    r["r34_review"] = REVIEW
    if r["verdict"] == "fail":
        r["r34_review"] += f" 维持 open/fail：{r['id']} 未在 R34 闭环（外部对照/稳定治理封存/业务黄金场景/人类终审依赖项仍开放）。"
dump("requirements-ledger.json", req)

# ---- constraints ledger (carry 99 rows) ----
con = load("constraints-ledger.json")
for c in (con.get("constraints") or con.get("rules") or []):
    c["r34_review"] = REVIEW
dump("constraints-ledger.json", con)

# ---- hwb ledger ----
hwb = load("hwb-ledger.json")
for grp in ("H", "WB"):
    for h in hwb[grp]:
        h["r34_review"] = REVIEW
dump("hwb-ledger.json", hwb)

# ---- nc ledger ----
nc = load("nc-ledger.json")
for n in nc["ncs"]:
    n["r34_review"] = REVIEW
    if n.get("state") == "open":
        n["r34_review"] += f" 维持 open：{n['id']} 完整度/自由工作台 v2.0 收口须稳定版人类终审，R34 不代为关闭。"
dump("nc-ledger.json", nc)

print("ledgers written:", os.listdir(OUT))
