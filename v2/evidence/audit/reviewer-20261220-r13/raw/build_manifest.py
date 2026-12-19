# -*- coding: utf-8 -*-
"""生成 R13 交付物清单（路径 + sha256 + 实测摘要）。"""
from __future__ import annotations
import hashlib, json
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
R12 = ROOT / "v2/evidence/audit/reviewer-20261220-r12"
R13 = ROOT / "v2/evidence/audit/reviewer-20261220-r13"

def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

deliverables = [
    "v2/evidence/audit/VERDICT-54-r12-full-audit.md",
    "v2/evidence/audit/reviewer-20261220-r12/verdict.json",
    "v2/evidence/audit/reviewer-20261220-r12/progress.json",
    "v2/evidence/audit/reviewer-20261220-r12/stage-ledger.json",
    "v2/evidence/audit/reviewer-20261220-r12/requirements-ledger.json",
    "v2/evidence/audit/reviewer-20261220-r12/nc-ledger.json",
    "v2/evidence/audit/reviewer-20261220-r12/audit-pack.html",
]
entries = []
for rel in deliverables:
    p = ROOT / rel
    entries.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha(p)})

manifest = {
    "review": "R13 增量复核（VERDICT-54 §6 P2-a/b/d/g）",
    "reviewed_at": "2026-12-20",
    "head": "84d8786d6f71187d2a5e7789d5ea62717f2774e0",
    "closed": ["P2-a", "P2-b", "P2-d", "P2-g"],
    "retained": ["P0-1 人类治理事实", "P2-c 托管 CI 未触发", "P2-e T2-8 独立性保留", "P2-f 四入口同 payload 串行"],
    "measured_r13": {
        "pytest": "555 passed exit 0",
        "layers": "L1 6 / L2 3 / L3 6 / L4 28 / L5 3, unclassified=[]",
        "ci_r1_r7": "R1–R7 全 true",
        "loc": "meta 639≤660 全 OK",
        "stage3": "event_output=85, sink_side_effect=15, live_effect_observed=100, zero_unexpected_output=[], tick_steps=12, done_six=100, all_done=true",
        "stage4": "B3_n=20, engine_participates=false, rollback_ok=true, runtime_load_all_ok=true, all_ok=true",
        "first_gate": "15 对 check exit 0",
        "unittest_bridge": "Ran 5 tests OK",
        "bootstrap_probe": "runtime_load all_ok=true, bodies_checked=14, non_callable=[]",
    },
    "deliverables": entries,
    "r13_raw_dir": "v2/evidence/audit/reviewer-20261220-r13/raw/",
}

(R13 / "MANIFEST-r13.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(manifest, ensure_ascii=False, indent=2))
