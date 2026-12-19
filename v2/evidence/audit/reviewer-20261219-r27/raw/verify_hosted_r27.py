"""R27 托管原始证据独立核验脚本（只读）：核验 v2/evidence/r26/hosted/（head 010d037，CI 50491058298，seal 50491058331）。"""
from __future__ import annotations
import json, pathlib, hashlib, subprocess, zipfile, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[5]
HOST = ROOT / "v2/evidence/r26/hosted"
OUT = ROOT / "v2/evidence/audit/reviewer-20261219-r27/raw/hosted-verify.log"
EXPECTED_HEAD = "010d0376e8681f8c07d2d7627d28a92c346d526f"
EXPECTED_WF = {"CI": 459984255, "v2-seal": 459984256}

lines: list[str] = []
def log(s=""): lines.append(s)
def sha_bytes(p):
    b=p.read_bytes(); return hashlib.sha256(b).hexdigest(), len(b)

meta = json.loads((HOST/"hosted-evidence-meta.json").read_text(encoding="utf-8"))
problems: list[str] = []
log("=== R27 hosted evidence independent verification (r26/hosted) ===")
log(f"meta.head = {meta['head']}")

for run, rd in meta["runs"].items():
    for key in ("run_file","jobs_file"):
        e=rd[key]; p=HOST/e["file"]; h,n=sha_bytes(p)
        ok=(h==e["sha256"] and n==e["bytes"])
        log(f"[sha] {run} {e['file']} bytes={n} sha={h[:16]} {'OK' if ok else 'MISMATCH'}")
        if not ok: problems.append(f"sha mismatch {e['file']}")
    for e in rd["logs"]:
        p=HOST/e["file"]; h,n=sha_bytes(p)
        ok=(h==e["sha256"] and n==e["bytes"])
        log(f"[sha] {run} {e['file']} bytes={n} sha={h[:16]} {'OK' if ok else 'MISMATCH'}")
        if not ok: problems.append(f"sha mismatch {e['file']}")
    e=rd["run_logs_zip"]; p=HOST/e["file"]; h,n=sha_bytes(p)
    ok=(h==e["sha256"] and n==e["bytes"])
    log(f"[sha] {run} {e['file']} bytes={n} sha={h[:16]} {'OK' if ok else 'MISMATCH'}")
    if not ok: problems.append(f"sha mismatch {e['file']}")

for run, rd in meta["runs"].items():
    rj=json.loads((HOST/rd["run_file"]["file"]).read_text(encoding="utf-8"))
    repo=(rj.get("repository") or rj.get("head_repository") or {}).get("full_name")
    log(f"[run] {run} id={rj['id']} name={rj['name']} status={rj['status']} conclusion={rj['conclusion']} event={rj['event']} head={rj['head_sha']} wf={rj['workflow_id']} repo={repo}")
    if rj["id"]!=rd["run_id"]: problems.append(f"run id mismatch {run}")
    if rj["status"]!="completed" or rj["conclusion"]!="success": problems.append(f"run not success {run}")
    if rj["head_sha"]!=EXPECTED_HEAD: problems.append(f"head_sha mismatch {run}")
    if rj["workflow_id"]!=EXPECTED_WF[run]: problems.append(f"wf mismatch {run}")

for run, rd in meta["runs"].items():
    jj=json.loads((HOST/rd["jobs_file"]["file"]).read_text(encoding="utf-8"))
    jobs=jj["jobs"] if isinstance(jj,dict) else jj
    n_ok=0
    for j in jobs:
        log(f"[job] {run} {j['id']} {j['name']} conclusion={j['conclusion']} steps={len(j['steps'])}")
        for s in j["steps"]:
            flag="OK" if s["conclusion"]=="success" else "NON-SUCCESS"
            log(f"      {s['number']} {s['name']} -> {s['conclusion']} {flag}")
            if s["conclusion"]!="success": problems.append(f"step not success {run} {s['number']}")
            else: n_ok+=1
    log(f"[job] {run} success steps = {n_ok}")

seal=(HOST/meta["runs"]["v2-seal"]["logs"][0]["file"]).read_text(encoding="utf-8",errors="replace")
ci=(HOST/meta["runs"]["CI"]["logs"][0]["file"]).read_text(encoding="utf-8",errors="replace")
seal="\n".join(ln.lstrip("﻿") for ln in seal.splitlines()); ci="\n".join(ln.lstrip("﻿") for ln in ci.splitlines())
markers=["结界校验通过：7 组结界文件与锁文件一致，且无待审批项","597 passed","Ran 11 tests",
  '"all_done": true','"all_ok": true','"six_6_delete_keeps_others_run": 100','"B3_n": 20',
  '"rollback_ok": true','"engine_participates": false','"R1": true','"R7": true']
for m in markers:
    log(f"[log-marker] seal contains '{m}': {m in seal}")
    if m in ("597 passed","Ran 11 tests",'"all_done": true','"all_ok": true','"six_6_delete_keeps_others_run": 100','"B3_n": 20','"rollback_ok": true'):
        if m not in seal: problems.append(f"seal missing marker {m}")

bad=re.compile(r"skipped|continue-on-error|\|\| true",re.I)
for name,txt in [("CI",ci),("seal",seal)]:
    hits=bad.findall(txt); log(f"[log-skip] {name} hits={len(hits)}")
    if hits: problems.append(f"skip/true in {name}")

sec=re.compile(r"ghp_[A-Za-z0-9]{10}|github_pat_[A-Za-z0-9]{10}|Authorization: Bearer|x-access-token|token: [A-Za-z0-9]{20}")
for name,txt in [("CI-log",ci),("seal-log",seal),("CI-run",(HOST/meta['runs']['CI']['run_file']['file']).read_text(encoding='utf-8')),("seal-run",(HOST/meta['runs']['v2-seal']['run_file']['file']).read_text(encoding='utf-8'))]:
    hits=sec.findall(txt); log(f"[secret] {name} hits={len(hits)}")
    if hits: problems.append(f"secret in {name}")

TS=re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+Z\s*")
def body(txt):
    out=[]
    for ln in txt.splitlines():
        ln=ln.lstrip("﻿"); ln=TS.sub("",ln).strip()
        if ln: out.append(ln)
    return out
for run, rd in meta["runs"].items():
    zpath=HOST/rd["run_logs_zip"]["file"]
    with zipfile.ZipFile(zpath) as z:
        names=z.namelist(); log(f"[zip] {run} entries={len(names)}")
        scattered=set(body(seal if run=="v2-seal" else ci))
        for zn in names:
            if zn.endswith("/") or zn.endswith("system.txt") or zn.startswith("0_"): continue
            keys=body(z.read(zn).decode("utf-8",errors="replace"))
            missing=[k for k in keys if k not in scattered]
            if missing:
                problems.append(f"zip step mismatch {run} {zn}")
                log(f"[zip] {run} {zn} MISMATCH lines={len(missing)} e.g. {missing[:1]}")
            else: log(f"[zip] {run} {zn} OK")

def git(*a): return subprocess.run(["git",*a],cwd=str(ROOT),capture_output=True,text=True).stdout.strip()
log(f"[git] HEAD = {git('rev-parse','HEAD')}")
log(f"[git] rev-parse 010d037 = {git('rev-parse','010d037')}")
changed=git("diff","010d037..HEAD","--name-only").splitlines()
non_ev=[p for p in changed if not re.search(r"evidence/r26/",p)]
log(f"[git] 010d037..HEAD changed={len(changed)} non-evidence={non_ev}")
if non_ev: problems.append(f"non-evidence change: {non_ev}")

log("=== RESULT ===")
log("problems: "+("none" if not problems else "; ".join(problems)))
OUT.write_text("\n".join(lines)+"\n",encoding="utf-8")
print("\n".join(lines))
sys.exit(1 if problems else 0)
