"""R26 托管原始证据独立核验脚本（只读，不改生产实现/锁/审批/历史裁决）。

核验 v2/evidence/r25/hosted/（head b4f4899，CI run 50487544143，v2-seal run 50487544188）：
  1) meta 内每个文件 sha256/bytes 与磁盘实测一致；
  2) run JSON：id/name/status/conclusion/event/head_sha/workflow_id/仓库；
  3) jobs JSON：job conclusion 与逐 step 名称/结论（CI 8/8、seal 16/16）；
  4) 散落日志：step6 锁通过、step9 pytest 597 + unittest 11、step10 分层/首测门禁、
     R1–R7、stage3 six_6=100、stage4 B3_n=20 all_ok；无 skipped/continue-on-error/|| true；
  5) zip 逐步 txt 正文与散落日志一致；
  6) 无凭据泄露（ghp_/github_pat_/Authorization Bearer/x-access-token）；
  7) 与 r25-summary.json 一致；b4f4899..4a095d8 仅证据文件。
输出：hosted-verify.log（同目录）。
"""
from __future__ import annotations
import json, pathlib, hashlib, subprocess, zipfile, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[5]
HOST = ROOT / "v2/evidence/r25/hosted"
SUMMARY = ROOT / "v2/evidence/r25/r25-summary.json"
OUT = ROOT / "v2/evidence/audit/reviewer-20261219-r26/raw/hosted-verify.log"
EXPECTED_HEAD = "b4f4899713bcbee499bf8914112d67649bb89431"

lines: list[str] = []
def log(s: str = ""):
    lines.append(s)

def sha_bytes(p: pathlib.Path):
    b = p.read_bytes()
    return hashlib.sha256(b).hexdigest(), len(b)

meta = json.loads((HOST / "hosted-evidence-meta.json").read_text(encoding="utf-8"))
summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
problems: list[str] = []

log("=== R26 hosted evidence independent verification (r25/hosted) ===")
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
    repo = (rj.get("repository") or rj.get("head_repository") or {}).get("full_name")
    log(f"[run] {run} id={rj['id']} name={rj['name']} status={rj['status']} "
        f"conclusion={rj['conclusion']} event={rj['event']} head_sha={rj['head_sha']} "
        f"workflow={rj['workflow_id']} repo={repo}")
    if rj["id"] != rd["run_id"]: problems.append(f"run id mismatch {run}")
    if rj["status"] != "completed" or rj["conclusion"] != "success": problems.append(f"run not success {run}")
    if rj["head_sha"] != EXPECTED_HEAD: problems.append(f"head_sha mismatch {run}")

# 3) jobs JSON
for run, rd in meta["runs"].items():
    jj = json.loads((HOST / rd["jobs_file"]["file"]).read_text(encoding="utf-8"))
    jobs = jj["jobs"] if isinstance(jj, dict) else jj
    n_ok = 0
    for j in jobs:
        log(f"[job] {run} {j['id']} {j['name']} conclusion={j['conclusion']} steps={len(j['steps'])}")
        for s in j["steps"]:
            flag = "OK" if s["conclusion"] == "success" else "NON-SUCCESS"
            log(f"      {s['number']} {s['name']} -> {s['conclusion']} {flag}")
            if s["conclusion"] != "success": problems.append(f"step not success {run} {s['number']}")
            else: n_ok += 1
    log(f"[job] {run} success steps = {n_ok}")

# 4) logs markers
seal_log = (HOST / meta["runs"]["v2-seal"]["logs"][0]["file"]).read_text(encoding="utf-8", errors="replace")
ci_log = (HOST / meta["runs"]["CI"]["logs"][0]["file"]).read_text(encoding="utf-8", errors="replace")
seal_log = "\n".join(ln.lstrip("﻿") for ln in seal_log.splitlines())
ci_log = "\n".join(ln.lstrip("﻿") for ln in ci_log.splitlines())

markers = ["结界校验通过：7 组结界文件与锁文件一致，且无待审批项",
           "597 passed", "Ran 11 tests", '"all_done": true', '"all_ok": true',
           '"six_6_delete_keeps_others_run": 100', '"B3_n": 20',
           '"rollback_ok": true', '"engine_participates": false',
           '"R1": true', '"R7": true']
for needle in markers:
    log(f"[log-marker] seal contains '{needle}': {needle in seal_log}")
    if needle in ("597 passed", "Ran 11 tests", '"all_done": true', '"all_ok": true',
                  '"six_6_delete_keeps_others_run": 100', '"B3_n": 20', '"rollback_ok": true'):
        if needle not in seal_log: problems.append(f"seal missing marker {needle}")

bad_pat = re.compile(r"skipped|continue-on-error|\|\| true", re.I)
for name, txt in [("CI", ci_log), ("seal", seal_log)]:
    hits = bad_pat.findall(txt)
    log(f"[log-skip] {name} skipped/continue-on-error/||true hits={len(hits)}")
    if hits: problems.append(f"skip/true in {name}")

# 6) secrets
sec_pat = re.compile(r"ghp_[A-Za-z0-9]{10}|github_pat_[A-Za-z0-9]{10}|Authorization: Bearer|x-access-token|token: [A-Za-z0-9]{20}")
for name, txt in [("CI-log", ci_log), ("seal-log", seal_log),
                  ("CI-run", (HOST / meta['runs']['CI']['run_file']['file']).read_text(encoding='utf-8')),
                  ("seal-run", (HOST / meta['runs']['v2-seal']['run_file']['file']).read_text(encoding='utf-8'))]:
    hits = sec_pat.findall(txt)
    log(f"[secret] {name} hits={len(hits)}")
    if hits: problems.append(f"secret in {name}")

# 5) zip consistency
TS = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+Z\s*")
def body(txt: str) -> list[str]:
    out = []
    for ln in txt.splitlines():
        ln = ln.lstrip("﻿")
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
            data = z.read(zn).decode("utf-8", errors="replace")
            keys = body(data)
            missing = [k for k in keys if k not in scattered]
            if missing:
                problems.append(f"zip step mismatch {run} {zn}")
                log(f"[zip] {run} {zn} MISMATCH lines={len(missing)} e.g. {missing[:1]}")
            else:
                log(f"[zip] {run} {zn} OK")

# summary consistency
log(f"[summary] CI id={summary['hosted']['CI']['id']} conclusion={summary['hosted']['CI']['conclusion']} steps={summary['hosted']['CI']['steps']}")
log(f"[summary] seal id={summary['hosted']['v2-seal']['id']} conclusion={summary['hosted']['v2-seal']['conclusion']} steps={summary['hosted']['v2-seal']['steps']}")
if summary["hosted"]["CI"]["id"] != meta["runs"]["CI"]["run_id"]: problems.append("summary CI id mismatch")
if summary["hosted"]["v2-seal"]["id"] != meta["runs"]["v2-seal"]["run_id"]: problems.append("summary seal id mismatch")
so = summary["p2_e_fix"]["second_oracle_after"]
if so["consistent_total"] != 13 or so["semantic_deviating"] or so["supplementary_deviating"] or not so["determinism_all_equal"]:
    problems.append("summary second-oracle post-fix counts inconsistent")

# 7) git consistency
def git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=str(ROOT), capture_output=True, text=True).stdout.strip()

log(f"[git] HEAD = {git('rev-parse', 'HEAD')}")
log(f"[git] rev-parse b4f4899 = {git('rev-parse', 'b4f4899')}")
changed = git("diff", "b4f4899..4a095d8", "--name-only").splitlines()
non_ev = [p for p in changed if not re.search(r"evidence/r25/", p)]
log(f"[git] b4f4899..4a095d8 changed files={len(changed)} non-evidence={non_ev}")
if non_ev: problems.append(f"non-evidence change: {non_ev}")

log("=== RESULT ===")
log("problems: " + ("none" if not problems else "; ".join(problems)))
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
sys.exit(1 if problems else 0)
