"""Read-only: pin down what produces the historical 68 passed / 7 deselected.

The original `pytest-forms.txt` recorded only the summary line with no command.
`test_stage2_fullspace.py` collects 75 tests, so 68 passed + 7 deselected is
arithmetically consistent with a filter scoped to that file. This probe runs the
candidate expressions with full command/timestamp headers and records which
ones reproduce 68/7, to test the reviewer's claim that 68/7 is NOT unique.
"""
import os
import subprocess
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "v2" / "evidence" / "stage2" / "audit-20261216" / "rerun-pytest-forms-pinned.txt"

TARGET = "v2/tests/test_stage2_fullspace.py"

RUNS = [
    ("fullspace_form", [TARGET, "-q", "-k", "form"]),
    ("fullspace_bit", [TARGET, "-q", "-k", "bit"]),
    ("fullspace_form_or_bit", [TARGET, "-q", "-k", "form or bit"]),
    ("fullspace_not_snapshot_replay_timer_document",
     [TARGET, "-q", "-k", "not snapshot and not replay and not timer and not document"]),
    ("alltests_form", ["v2/tests", "-q", "-k", "form"]),
]


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


lines = [
    "# label : pin the command behind the historical '68 passed, 7 deselected'",
    f"# start : {now()}",
    "# cwd   : repo root F:\\Downloads\\allsystem\\unifiedsystem",
    "# env   : PYTHONPATH=.",
]

for label, args in RUNS:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    start = now()
    r = subprocess.run(
        ["python", "-m", "pytest", *args],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
    )
    end = now()
    tail = [l for l in (r.stdout or "").strip().splitlines() if l]
    summary = tail[-1] if tail else "(no output)"
    lines.append("")
    lines.append(f"# ---- {label} : python -m pytest {' '.join(args)} ----")
    lines.append(f"# start : {start}")
    lines.append(f"# end   : {end}")
    lines.append(f"# exit_code : {r.returncode}")
    lines.append("# stdout tail :")
    for l in tail[-5:]:
        lines.append(f"  {l}")
    if r.stderr.strip():
        lines.append("# stderr :")
        for l in r.stderr.strip().splitlines()[-3:]:
            lines.append(f"  {l}")

lines.append(f"# end : {now()}")
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
