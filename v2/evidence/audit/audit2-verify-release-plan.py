"""Read-only: verify the factual claims of STAGE2-BLOCKERS-RELEASE-PLAN.md.

Checks, against disk:
  1. lock.py MISMATCH set == 8 files; every one covered by DECISION-B or C changed_files.
  2. DECISION A/B/C all status=pending, approvers=[].
  3. U15 files (pipeline.py, cli.py, test_gate_operator_layer.py): mtimes predate the
     current session (2026-12-16 13:00) / test file absent.
  4. test names cited by the plan exist at the cited lines.
  5. Doc quotes cited by the plan exist at the cited lines.
  6. engine/timer.py diff vs HEAD is 2+/2-.
"""
import json
import subprocess
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # v2/evidence/audit -> repo root


def ok(flag):
    return "OK" if flag else "FAIL"


print(f"# verify-release-plan  time={datetime.now().astimezone().isoformat(timespec='seconds')}")

# 1. lock MISMATCH
r = subprocess.run(["python", "tools/lock.py"], cwd=ROOT / "v2", capture_output=True, text=True, encoding="utf-8", errors="replace")
out = (r.stdout or "") + (r.stderr or "")
mismatch = [ln.strip()[2:].strip() for ln in out.splitlines() if ln.strip().startswith("- ")]
# lock prints "group/group/relpath" e.g. "engine/engine/timer.py" -> group + "/" + relpath
def to_repo(p):
    group, rel = p.split("/", 1)
    return f"v2/{rel}"
mismatch = [to_repo(p) for p in mismatch]
print(f"1. lock exit={r.returncode} mismatch={len(mismatch)}")
for m in mismatch:
    print(f"   - {m}")

# 2. decisions
dec_dir = ROOT / "v2" / "locks" / "decisions"
b = json.loads((dec_dir / "DECISION-B-ui-forced-visualization.json").read_text(encoding="utf-8"))
c = json.loads((dec_dir / "DECISION-C-module-switch-syncviz.json").read_text(encoding="utf-8"))
a = json.loads((dec_dir / "DECISION-A-form-bit-order.json").read_text(encoding="utf-8"))


def expand(files):
    out = set()
    for f in files:
        if "*" in f:
            out.update(str(p.relative_to(ROOT)).replace("\\", "/") for p in ROOT.glob(f))
        else:
            out.add(f)
    return out


cover_b = expand(b.get("changed_files", []))
cover_c = expand(c.get("changed_files", []))
uncovered = [m for m in mismatch if m not in cover_b and m not in cover_c]
print(f"2. DECISION-A pending={a['status']=='pending'} approvers={a['approvers']} | B pending={b['status']=='pending'} approvers={b['approvers']} | C pending={c['status']=='pending'} approvers={c['approvers']}")
print(f"   MISMATCH not covered by B/C: {uncovered}  -> {ok(not uncovered)}")
print(f"   DECISION-B files={len(cover_b)} DECISION-C files={len(cover_c)}")

# 3. U15 files untouched this session
u15 = [ROOT / "v2" / "pipeline.py", ROOT / "v2" / "cli.py", ROOT / "v2" / "tests" / "test_gate_operator_layer.py"]
cut = datetime(2026, 12, 16, 13, 0, 0).astimezone()
for p in u15:
    if p.exists():
        mt = datetime.fromtimestamp(p.stat().st_mtime).astimezone()
        print(f"3. {p.relative_to(ROOT)} mtime={mt.isoformat(timespec='seconds')} predates_session={mt < cut}")
    else:
        print(f"3. {p.relative_to(ROOT)} ABSENT (not implemented)")

# 4. cited test names
td = (ROOT / "v2" / "tests" / "test_dashboard_view.py").read_text(encoding="utf-8").splitlines()
for lineno, name in [(806, "test_subscribe_backpressure_is_not_wired_into_engine"), (798, "test_dashboard_stream_backpressure_is_drop")]:
    line = td[lineno - 1]
    print(f"4. L{lineno} has {name}: {ok(name in line)} | {line.strip()[:80]}")

# 5. doc quotes
checks = [
    ("docs/deepseek_txt_20261212_379502.txt", 139, "不可无视背压 → 流实现强制"),
    ("docs/deepseek_txt_20261212_379502.txt", 138, "上游可选择"),
    ("docs/deepseek_txt_20261211_dccfef.txt", 206, "引擎零改动"),
    ("docs/deepseek_txt_20261211_dccfef.txt", 205, "15 语义+10 场景全过"),
    ("docs/deepseek_txt_20261211_dccfef.txt", 207, "不过此门禁，不进入 ST3"),
    ("v2/spec.md", 276, "协议全空间穷举表（阶段 2）"),
    ("docs/deepseek_txt_20261212_379502.txt", 39, "subscribe"),
    ("docs/deepseek_txt_20261209_59ef69.txt", 95, "订阅级背压策略"),
    ("docs/deepseek_text_20261107_8121c1.txt", 792, "有界队列"),
    ("docs/deepseek_text_20261107_8121c1.txt", 793, "背压"),
]
for f, lineno, sub in checks:
    text = (ROOT / f).read_text(encoding="utf-8", errors="replace").splitlines()
    hit = lineno <= len(text) and sub in text[lineno - 1]
    print(f"5. {f}:{lineno} contains {sub!r}: {ok(hit)}")

# 6. engine diff
r6 = subprocess.run(["git", "diff", "--numstat", "HEAD", "--", "v2/engine/"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
print("6. git diff --numstat HEAD -- v2/engine/ :")
for ln in (r6.stdout or "").strip().splitlines():
    print(f"   {ln}")
