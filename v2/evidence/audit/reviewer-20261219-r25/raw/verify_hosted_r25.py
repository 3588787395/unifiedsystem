"""R25 托管原始证据独立核验脚本（只读，不修改生产实现/锁/审批）。

核验项：
  1) hosted-evidence-meta.json 内每个文件 sha256/bytes 与磁盘实测一致；
  2) run JSON：id/name/status/conclusion/event/run_attempt/head_sha/workflow_id/仓库；
  3) jobs JSON：job conclusion 与逐 step 名称/结论；
  4) 散落日志：step6 锁通过、step9 pytest+unittest、step10/R1-R7/stage3/stage4 真实执行；
     无 skipped / continue-on-error / || true；
  5) zip 内逐步 txt 与散落日志一致；
  6) 无凭据泄露（ghp_/github_pat_/Authorization Bearer/x-access-token）；
  7) head_sha 与 git 7dd77b2 一致；7dd77b2..67414f9 仅证据/审核文件。
输出：hosted-verify.log（同目录）。
"""
from __future__ import annotations
import json, pathlib, hashlib, subprocess, zipfile, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[5]
HOST = ROOT / "v2/evidence/r24/hosted"
OUT = ROOT / "v2/evidence/audit/reviewer-20261219-r25/raw/hosted-verify.log"

lines: list[str] = []
def log(s: str = ""):
    lines.append(s)

def sha_bytes(p: pathlib.Path):
    b = p.read_bytes()
    return hashlib.sha256(b).hexdigest(), len(b)

meta = json.loads((HOST / "hosted-evidence-meta.json").read_text(encoding="utf-8"))
problems: list[str] = []

log("=== R25 hosted evidence independent verification ===")
log(f"meta.head = {meta['head']}")

# 1) sha/bytes
for run, rd in meta["runs"].items():
    for key in ("run_file", "jobs_file"):
        e = rd[key]; p = HOST / e["file"]; h, n = sha_bytes(p)
        ok = (h == e["sha256"] and n == e["bytes"])
        log(f"[sha] {run} {e['file']} bytes={n} sha={h[:16]} {'OK' if ok else 'MISMATCH'}")
        if not ok: problems.append(f"sha mismatch {e['file']}")
    for e in rd["logs"]:
        p = HOST / e["file"]; h, n = sha_bytes(p)
        ok = (h == e["sha256"] and n == e["bytes"])
        log(f"[sha] {run} {e['file']} bytes={n} sha={h[:16]} {'OK' if ok else 'MISMATCH'}")
        if not ok: problems.append(f"sha mismatch {e['file']}")
    e = rd["run_logs_zip"]; p = HOST / e["file"]; h, n = sha_bytes(p)
    ok = (h == e["sha256"] and n == e["bytes"])
    log(f"[sha] {run} {e['file']} bytes={n} sha={h[:16]} {'OK' if ok else 'MISMATCH'}")
    if not ok: problems.append(f"sha mismatch {e['file']}")

# 2) run JSON
for run, rd in meta["runs"].items():
    rj = json.loads((HOST / rd["run_file"]["file"]).read_text(encoding="utf-8"))
    log(f"[run] {run} id={rj['id']} name={rj['name']} status={rj['status']} "
        f"conclusion={rj['conclusion']} event={rj['event']} attempt={rj['run_attempt']} "
        f"head_sha={rj['head_sha']} workflow={rj['workflow_id']} repo={rj['head_repository']['full_name']}")
    if rj["id"] != rd["run_id"]: problems.append(f"run id mismatch {run}")
    if rj["status"] != "completed" or rj["conclusion"] != "success": problems.append(f"run not success {run}")
    if rj["head_sha"] != "7dd77b26ad0b2747c62ae807cecda0cde4839278": problems.append(f"head_sha mismatch {run}")

# 3) jobs JSON
for run, rd in meta["runs"].items():
    jj = json.loads((HOST / rd["jobs_file"]["file"]).read_text(encoding="utf-8"))
    jobs = jj["jobs"] if isinstance(jj, dict) else jj
    for j in jobs:
        log(f"[job] {run} {j['id']} {j['name']} conclusion={j['conclusion']} steps={len(j['steps'])}")
        for s in j["steps"]:
            flag = "OK" if s["conclusion"] == "success" else "NON-SUCCESS"
            log(f"      {s['number']} {s['name']} -> {s['conclusion']} {flag}")
            if s["conclusion"] != "success": problems.append(f"step not success {run} {s['number']}")

# 4) logs: real execution markers, no skip/true
seal_log = (HOST / meta["runs"]["v2-seal"]["logs"][0]["file"]).read_text(encoding="utf-8", errors="replace").lstrip("﻿")
ci_log = (HOST / meta["runs"]["CI"]["logs"][0]["file"]).read_text(encoding="utf-8", errors="replace").lstrip("﻿")
seal_log = "\n".join(ln.lstrip("﻿") for ln in seal_log.splitlines())
ci_log = "\n".join(ln.lstrip("﻿") for ln in ci_log.splitlines())
combined = seal_log + "\n" + ci_log

for needle in ["结界校验通过：7 组结界文件与锁文件一致，且无待审批项",
               "597 passed", "Ran 11 tests", "all_done", "all_ok", "R1", "R7"]:
    log(f"[log-marker] seal contains '{needle}': {needle in seal_log}")

bad_pat = re.compile(r"skipped|continue-on-error|\|\| true", re.I)
for name, txt in [("CI", ci_log), ("seal", seal_log)]:
    hits = bad_pat.findall(txt)
    log(f"[log-skip] {name} skipped/continue-on-error/||true hits={len(hits)}")
    if hits: problems.append(f"skip/true in {name}")

# stage3/4 markers in seal log
for needle in ['"six_6_delete_keeps_others_run": 100', '"legacy_factory_calls": 0',
               '"B3_n": 20', '"rollback_ok": true', '"engine_participates": false']:
    log(f"[stage] seal contains '{needle}': {needle in seal_log}")

# 6) secrets
sec_pat = re.compile(r"ghp_[A-Za-z0-9]{10}|github_pat_[A-Za-z0-9]{10}|Authorization: Bearer|x-access-token|token: [A-Za-z0-9]{20}")
for name, txt in [("CI-log", ci_log), ("seal-log", seal_log),
                  ("CI-run", (HOST / meta['runs']['CI']['run_file']['file']).read_text(encoding='utf-8')),
                  ("seal-run", (HOST / meta['runs']['v2-seal']['run_file']['file']).read_text(encoding='utf-8'))]:
    hits = sec_pat.findall(txt)
    log(f"[secret] {name} hits={len(hits)}")
    if hits: problems.append(f"secret in {name}")

# 5) zip consistency: 归一化时间戳后，zip 逐步正文行应出现在散落日志中
import re as _re
TS = _re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+Z\s*")
def body(txt: str) -> list[str]:
    out = []
    for ln in txt.splitlines():
        ln = TS.sub("", ln).strip()
        if ln:
            out.append(ln)
    return out

for run, rd in meta["runs"].items():
    zpath = HOST / rd["run_logs_zip"]["file"]
    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
        log(f"[zip] {run} entries={len(names)}")
        scattered = set(body(seal_log if run == "v2-seal" else ci_log))
        for zn in names:
            if zn.endswith("/") or zn.endswith("system.txt") or zn.startswith("0_"):
                continue
            data = z.read(zn).decode("utf-8", errors="replace").lstrip("﻿")
            keys = body(data)
            missing = [k for k in keys if k not in scattered]
            if missing:
                problems.append(f"zip step mismatch {run} {zn}")
                log(f"[zip] {run} {zn} MISMATCH lines={len(missing)} e.g. {missing[:1]}")
            else:
                log(f"[zip] {run} {zn} OK")

# 7) git consistency
def git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=str(ROOT), capture_output=True, text=True).stdout.strip()

head = git("rev-parse", "HEAD")
log(f"[git] HEAD = {head}")
log(f"[git] git rev-parse 7dd77b2 = {git('rev-parse', '7dd77b2')}")
changed = git("diff", "7dd77b2..HEAD", "--name-only").splitlines()
non_ev = [p for p in changed if not re.search(r"evidence/audit|evidence/r24/hosted|evidence/h-wb|evidence/stage3|evidence/stage4|evidence/ui-e2e", p)]
log(f"[git] changed files={len(changed)} non-evidence={non_ev}")
if non_ev: problems.append(f"non-evidence change: {non_ev}")

log("=== RESULT ===")
log("problems: " + ("none" if not problems else "; ".join(problems)))
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
sys.exit(1 if problems else 0)
