#!/usr/bin/env python3
"""reviewer 独立复核 docs-evidence.json：文件存在性 / 字节 / sha256 / 摘要字段。"""
import json, os, hashlib, pathlib, sys

BASE = pathlib.Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
R5 = BASE / "v2/evidence/audit-review-r5-20261219"
DOCS = BASE / "docs"

d = json.load(open(R5 / "docs-evidence.json", encoding="utf-8"))
docs = d["docs"]
report = {"taskbook_claim": d["taskbook_claim_count"], "actual": d["actual_count"],
          "entries": len(docs), "missing": [], "sha_mismatch": [], "byte_mismatch": [],
          "field_missing": [], "ok": []}

for x in docs:
    fn = x.get("file")
    p = DOCS / fn
    if not p.exists():
        report["missing"].append(fn); continue
    data = p.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    if sha != x.get("sha256"):
        report["sha_mismatch"].append((fn, sha, x.get("sha256")))
    if len(data) != x.get("bytes"):
        report["byte_mismatch"].append((fn, len(data), x.get("bytes")))
    for fld in ("kind", "heading", "version", "failure", "mechanism", "constraint_count", "hash6"):
        if not x.get(fld):
            report["field_missing"].append((fn, fld))
    report["ok"].append(fn)

# cross-check actual_files list equals docs files
listed = set(d["actual_files"])
disk = {p.name for p in DOCS.glob("*.txt")}
report["listed_not_on_disk"] = sorted(listed - disk)
report["on_disk_not_listed"] = sorted(disk - listed)

out = BASE / "v2/evidence/audit/reviewer-20261219-r5" / "docs-evidence-report.json"
out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({k: v for k, v in report.items() if k != "ok"}, ensure_ascii=False, indent=2))
print("OK entries:", len(report["ok"]))
sys.exit(0 if not (report["missing"] or report["sha_mismatch"] or report["byte_mismatch"]
                   or report["field_missing"] or report["listed_not_on_disk"]) else 1)
