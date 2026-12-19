# -*- coding: utf-8 -*-
"""生成 R14 交付物清单（路径 + sha256 + 实测摘要）。"""
from __future__ import annotations
import hashlib, json
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
R12 = ROOT / "v2/evidence/audit/reviewer-20261220-r12"
R14 = ROOT / "v2/evidence/audit/reviewer-20261220-r14"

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
    "review": "R14 增量复核（VERDICT-54 P2-f）",
    "reviewed_at": "2026-12-20",
    "head": "84d8786d6f71187d2a5e7789d5ea62717f2774e0",
    "closed": ["P2-f"],
    "retained": ["P0-1 人类治理事实", "P2-c 托管 CI 未触发", "P2-e T2-8 独立性保留"],
    "measured_r14": {
        "pytest": "556 passed exit 0",
        "targeted_tests": "13 passed exit 0",
        "layers": "L1 6 / L2 3 / L3 6 / L4 28 / L5 3, unclassified=[]",
        "ci_r1_r7": "R1–R7 全 true",
        "loc": "meta 639≤660 全 OK",
        "stage34": "exit 0, 100 模板/12 kinds/100 distinct, four_entry_ok=true",
        "four_entry": "all_ok=true, unique_pids=4, unique_digests=1, unique_artifact_digests=1, 各入口 isolated_process=true/returncode=0/artifact_exists=true",
        "first_gate": "17 对 check exit 0",
        "unittest_bridge": "Ran 5 tests OK",
    },
    "deliverables": entries,
    "r14_raw_dir": "v2/evidence/audit/reviewer-20261220-r14/raw/",
}

(R14 / "MANIFEST-r14.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(manifest, ensure_ascii=False, indent=2))
