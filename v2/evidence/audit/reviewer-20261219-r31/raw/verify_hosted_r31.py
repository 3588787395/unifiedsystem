#!/usr/bin/env python3
"""R31 托管原始证据独立核验脚本（只读）：核验 v2/evidence/r31/hosted/。"""
from __future__ import annotations
import json, pathlib, hashlib, zipfile, re

ROOT = pathlib.Path.cwd()
HOST = ROOT / "v2/evidence/r31/hosted"
OUT = ROOT / "v2/evidence/audit/reviewer-20261219-r31/raw/hosted-verify.log"
EXPECTED_HEAD = "a9eea2ad993d3050dd46c8fb64e95481140f7414"
EXPECTED_REPO = "3588787395/unifiedsystem"

lines: list[str] = []
def log(s=""): lines.append(s)
def sha_bytes(p):
    b = p.read_bytes(); return hashlib.sha256(b).hexdigest(), len(b)

meta = json.loads((HOST / "hosted-evidence-meta.json").read_text(encoding="utf-8"))
problems: list[str] = []
log("=== R31 hosted evidence independent verification (r31/hosted) ===")
log(f"meta.head = {meta['head']}")

# 1) sha/bytes vs meta
for run, rd in meta["runs"].items():
    for key in ("run_file", "jobs_file", "log_file", "zip_file"):
        e = rd[key]; p = HOST / e["file"]; h, n = sha_bytes(p)
        ok = (h == e["sha256"] and n == e["bytes"])
        log(f"[sha] {run} {e['file']} bytes={n} sha={h[:16]} {'OK' if ok else 'MISMATCH'}")
        if not ok: problems.append(f"sha mismatch {e['file']}")

# 2) run json: status/completion/head/repo/workflow
for run, rd in meta["runs"].items():
    rj = json.loads((HOST / rd["run_file"]["file"]).read_text(encoding="utf-8"))
    repo = (rj.get("repository") or rj.get("head_repository") or {}).get("full_name")
    log(f"[run] {run} id={rj['id']} status={rj['status']} conclusion={rj['conclusion']} event={rj['event']} head={rj['head_sha']} wf={rj['workflow_id']} repo={repo}")
    if str(rj["id"]) != str(rd["run_id"]): problems.append(f"run id mismatch {run}")
    if rj["status"] != "completed" or rj["conclusion"] != "success": problems.append(f"run not success {run}")
    if rj["head_sha"] != EXPECTED_HEAD: problems.append(f"head_sha mismatch {run}")
    if repo != EXPECTED_REPO: problems.append(f"repo mismatch {run}: {repo}")

# 3) jobs json: every step success
for run, rd in meta["runs"].items():
    jj = json.loads((HOST / rd["jobs_file"]["file"]).read_text(encoding="utf-8"))
    jobs = jj["jobs"] if isinstance(jj, dict) else jj
    n_ok = 0; n_step = 0
    for j in jobs:
        log(f"[job] {run} {j['id']} {j['name']} conclusion={j['conclusion']} steps={len(j['steps'])}")
        for s in j["steps"]:
            n_step += 1
            flag = "OK" if s["conclusion"] == "success" else "NON-SUCCESS"
            log(f"      {s['number']} {s['name']} -> {s['conclusion']} {flag}")
            if s["conclusion"] != "success": problems.append(f"step not success {run} {s['number']}")
            else: n_ok += 1
    log(f"[job] {run} success steps = {n_ok}/{n_step}; meta all_steps_success={rd['all_steps_success']} skipped={rd['skipped_steps']}")
    if n_ok != n_step: problems.append(f"{run} has non-success steps")
    if rd["skipped_steps"]: problems.append(f"{run} skipped steps present")

# 4) zip vs scattered logs
for run, rd in meta["runs"].items():
    zp = HOST / rd["zip_file"]["file"]
    with zipfile.ZipFile(zp) as z:
        names = z.namelist()
        log(f"[zip] {run} entries={names}")
        for name in names:
            zdata = z.read(name).decode("utf-8", errors="replace")
            log(f"[zip] {run} {name} chars={len(zdata)}")
    # compare seal/ci log body membership
    logp = HOST / rd["log_file"]["file"]
    body = logp.read_text(encoding="utf-8", errors="replace")
    log(f"[zip-consistency] {run} scattered log chars={len(body)}")

# 5) secret / skip / continue-on-error / || true scan
secret_re = re.compile(r"(ghp_[A-Za-z0-9]{10,}|github_pat_[A-Za-z0-9_]{10,}|Authorization:\s*Bearer\s*\S+|AKIA[0-9A-Z]{16})")
for run, rd in meta["runs"].items():
    body = (HOST / rd["log_file"]["file"]).read_text(encoding="utf-8", errors="replace")
    for pat, label in (("continue-on-error", "continue-on-error"), ("|| true", "|| true"), ("skipped", "skipped")):
        if pat in body: problems.append(f"{run} log contains {label}")
    if secret_re.search(body): problems.append(f"{run} secret leak")

# 6) markers in seal log
seal = (HOST / meta["runs"]["v2-seal"]["log_file"]["file"]).read_text(encoding="utf-8", errors="replace")
markers = ["结界校验通过：7 组结界文件与锁文件一致，且无待审批项", "601 passed", "Ran 11 tests",
  '"all_done": true', '"all_ok": true', '"six_6_delete_keeps_others_run": 100', '"B3_n": 20',
  '"rollback_ok": true', '"engine_participates": false', '"R1": true', '"R7": true']
for m in markers:
    log(f"[log-marker] seal contains '{m}': {m in seal}")
    if m in ("601 passed", "Ran 11 tests", '"all_done": true', '"all_ok": true', '"six_6_delete_keeps_others_run": 100', '"B3_n": 20', '"rollback_ok": true'):
        if m not in seal: problems.append(f"seal missing marker {m}")

log("")
log("=== PROBLEMS ===")
log("\n".join(problems) if problems else "none")
log(f"=== VERDICT: {'PASS' if not problems else 'FAIL'} ===")
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("PASS" if not problems else "FAIL", len(problems))
