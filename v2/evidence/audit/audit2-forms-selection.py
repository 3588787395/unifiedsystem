"""Read-only: which tests are selected by each 68/7-producing expression?"""
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TARGET = "v2/tests/test_stage2_fullspace.py"


def selected(expr):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    r = subprocess.run(
        ["python", "-m", "pytest", TARGET, "-q", "--collect-only", "-k", expr],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
    )
    names = []
    for l in (r.stdout or "").splitlines():
        s = l.strip()
        if s.startswith("tests/") or s.startswith("v2/tests/") or "::" in s:
            names.append(s.split("::")[-1] if "::" in s else s)
    return sorted(names)


a = selected("form or bit")
b = selected("not snapshot and not replay and not timer and not document")
set_a, set_b = set(a), set(b)

print(f"expr A 'form or bit'          : {len(a)} selected")
print(f"expr B 'not snapshot ...'     : {len(b)} selected")
print(f"common : {len(set_a & set_b)}")
print(f"only A: {sorted(set_a - set_b)}")
print(f"only B: {sorted(set_b - set_a)}")
print()
for probe in ["test_three_representations_agree", "test_bit_weights_reproduce_all_32_documented_rows"]:
    print(f"{probe}: in A={probe in set_a}  in B={probe in set_b}")
