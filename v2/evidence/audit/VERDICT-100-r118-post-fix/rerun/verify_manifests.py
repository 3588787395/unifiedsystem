#!/usr/bin/env python3
"""VERDICT-100: 独立核验 97/98/99 历史裁决 MANIFEST 自洽 + HEAD-vs-工作树未被篡改。"""
import hashlib, json, subprocess, sys
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
VERD = ROOT / "v2/evidence/audit"
DIRS = ["VERDICT-97-r117", "VERDICT-98-design-sublimation", "VERDICT-99-program-audit"]

# 上一轮 VERDICT-99 交付物基准哈希（来自前序记录，防篡改核对）
PRIOR_BASELINE_99 = {
    "统一体系统v2-整体程序严格独立审核结论.md": "ca9d5067e0efc4552bbcb8a6689e995192f699eaaa7d4d9c00a792527d4fb5e8",
    "rerun/recommendations.json": "8e15e8e1429b520a8e6f5c7014519ff97cd4459bcfd6b2d30f1f8dd7ddf6a9d7",
    "MANIFEST.json": "db87a191d222c33dc905a2d5e7da5c60a7c763b021668ab7f0ce324ac651735f",
}

def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

def git_head_bytes(rel: str) -> bytes | None:
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "show", f"HEAD:{rel}"],
                             capture_output=True, check=True)
        return out.stdout
    except subprocess.CalledProcessError:
        return None

report = {}
for d in DIRS:
    mpath = VERD / d / "MANIFEST.json"
    man = json.loads(mpath.read_text(encoding="utf-8"))
    files = man.get("files", man) if isinstance(man, dict) else man
    rows = []
    issues = []
    for entry in files:
        if isinstance(entry, str):
            entry = {"file": entry}
        rel = entry["file"]
        # manifest 里路径可能带 v2/ 前缀或相对 verdict 目录
        cands = [VERD / d / rel, VERD / d / Path(rel).name]
        if rel.startswith("v2/"):
            cands = [ROOT / rel]
        fpath = next((p for p in cands if p.exists()), None)
        if fpath is None:
            issues.append(f"缺失文件: {rel}")
            continue
        data = fpath.read_bytes()
        h = sha(data)
        b = len(data)
        m_b = entry.get("bytes"); m_h = entry.get("sha256")
        match = (m_b is None or m_b == b) and (m_h is None or m_h == h)
        head = git_head_bytes(fpath.relative_to(ROOT).as_posix())
        tampered = head is not None and sha(head) != h
        if not match:
            issues.append(f"MANIFEST 不符: {rel} manifest={m_b}/{m_h} actual={b}/{h}")
        if tampered:
            issues.append(f"工作树与 HEAD 不一致(疑篡改): {rel} head={sha(head)} worktree={h}")
        rows.append({"file": rel, "bytes": b, "sha256": h, "manifest_match": match,
                     "head_match": head is None or sha(head) == h})
    # 工作树多出的未登记文件
    manifest_rel = {e["file"] for e in files}
    for f in (VERD / d).rglob("*"):
        if f.is_file() and f.name != "MANIFEST.json":
            rp = f.relative_to(VERD / d).as_posix()
            if rp not in manifest_rel and f"v2/evidence/audit/{d}/{rp}" not in manifest_rel:
                issues.append(f"未登记进 MANIFEST: {rp}")
    report[d] = {"issues": issues, "n_files": len(rows)}

# 99 基准哈希核对
d99 = VERD / "VERDICT-99-program-audit"
for rel, prior in PRIOR_BASELINE_99.items():
    fp = d99 / rel
    h = sha(fp.read_bytes())
    report.setdefault("99_prior_baseline", {})[rel] = {
        "worktree_sha256": h, "prior_recorded": prior, "match": h == prior}

print(json.dumps(report, ensure_ascii=False, indent=2))
out = ROOT / "v2/evidence/audit/VERDICT-100-r118-post-fix/rerun/manifest-verify.json"
out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
sys.exit(1 if any(v.get("issues") for k, v in report.items() if isinstance(v, dict)) else 0)
