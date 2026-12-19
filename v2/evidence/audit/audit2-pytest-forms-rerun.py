"""Read-only: re-run the forms-filtered pytest with a fully documented command/header.

Verdict-20 noted `pytest-forms.txt` had no command/timestamp header and its `-k`
expression was never recorded. This probe runs TWO documented expressions so the
68/7 result is not treated as uniquely reproducible.
"""
import os
import subprocess
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "v2" / "evidence" / "stage2" / "audit-20261216" / "rerun-pytest-forms-headed.txt"

RUNS = [
    ("expr1", "-k", "form or bit"),
    ("expr2", "-k", "not snapshot and not replay and not timer and not document"),
]

lines = []


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


lines.append("# label : pytest forms-filtered re-run, documented command/timestamp")
lines.append(f"# start : {now()}")
lines.append("# cwd   : repo root F:\\Downloads\\allsystem\\unifiedsystem")
lines.append("# env   : PYTHONPATH=. ; python -m pytest v2/tests -q <expr>")

for label, flag, expr in RUNS:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    start = now()
    r = subprocess.run(
        ["python", "-m", "pytest", "v2/tests", "-q", flag, expr],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
    )
    end = now()
    tail = (r.stdout or "").strip().splitlines()
    summary = tail[-1] if tail else "(no output)"
    lines.append("")
    lines.append(f"# ---- {label} : python -m pytest v2/tests -q {flag} {expr} ----")
    lines.append(f"# start : {start}")
    lines.append(f"# end   : {end}")
    lines.append(f"# exit_code : {r.returncode}")
    lines.append("# stdout tail :")
    for l in tail[-6:]:
        lines.append(f"  {l}")
    if r.stderr.strip():
        lines.append("# stderr :")
        for l in r.stderr.strip().splitlines()[-4:]:
            lines.append(f"  {l}")

lines.append(f"# end : {now()}")
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
