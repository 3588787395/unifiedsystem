"""rvpk p3: capture current raw outputs (tests / lock / verify / check / loc / git).

Writes only into v2/evidence/revpack-20261216/raw/ (new files).
"""
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]
ROOT = PACK.parents[2]
V2 = ROOT / "v2"
RAW = PACK / "raw"


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def run(label: str, args: list[str], cwd: Path, out_name: str) -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    start = now()
    env = dict(os.environ)
    env["PYTHONPATH"] = str(V2)
    proc = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    end = now()
    header = [
        f"# label     : {label}",
        f"# command   : {' '.join(args)}",
        f"# cwd       : {cwd}",
        f"# env       : PYTHONPATH={V2}",
        f"# start     : {start}",
        f"# end       : {end}",
        f"# exit_code : {proc.returncode}",
        "# ---- stdout ----",
    ]
    body = [proc.stdout.rstrip("\n")]
    if proc.stderr.strip():
        body += ["# ---- stderr ----", proc.stderr.rstrip("\n")]
    (RAW / out_name).write_text("\n".join(header + body) + "\n", encoding="utf-8")
    print(f"[{proc.returncode}] {label} -> {out_name} (end {end})", flush=True)
    return proc.returncode


def main() -> int:
    py = sys.executable
    codes = {}
    codes["lock-status"] = run("seal lock status", [py, "tools/lock.py", "status"], V2, "02-lock-status.txt")
    codes["lock-verify"] = run("seal lock verify (default)", [py, "tools/lock.py"], V2, "03-lock-verify.txt")
    codes["lock-pending"] = run("seal lock pending list", [py, "tools/lock.py", "pending"], V2, "04-lock-pending.txt")
    codes["cli-check"] = run("cli check", [py, "v2/cli.py", "check"], ROOT, "05-cli-check.txt")
    codes["cli-verify"] = run("cli verify", [py, "v2/cli.py", "verify"], ROOT, "06-cli-verify.txt")
    codes["loc"] = run("line budgets", [py, "tools/loc.py"], V2, "07-loc.txt")
    codes["git-status"] = run("git status --porcelain", ["git", "status", "--porcelain"], ROOT, "08-git-status.txt")
    codes["git-head"] = run("git log -3", ["git", "log", "-3", "--oneline"], ROOT, "09-git-log.txt")
    codes["git-diffstat"] = run("git diff HEAD --stat (tracked)", ["git", "diff", "HEAD", "--stat"], ROOT, "10-git-diffstat-stat.txt")
    codes["git-diffstat-v2"] = run("git diff HEAD --stat -- v2", ["git", "diff", "HEAD", "--stat", "--", "v2"], ROOT, "11-git-diffstat.txt")
    codes["pytest-full"] = run("full test suite", [py, "-m", "pytest", "tests", "-q"], V2, "01-pytest-full.txt")
    print("exit codes:", codes, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
