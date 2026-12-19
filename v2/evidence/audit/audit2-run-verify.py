"""Read-only audit runner: re-execute verification commands and capture
raw stdout/stderr together with command, cwd, start/end timestamp and exit code.

Writes only into v2/evidence/stage2/audit-20261216/ (new files, no repo code touched).
"""
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "v2" / "evidence" / "stage2" / "audit-20261216"
V2 = ROOT / "v2"


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def run(label: str, args: list[str], cwd: Path, out_name: str) -> int:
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
    text = "\n".join(header + body) + "\n"
    (OUT / out_name).write_text(text, encoding="utf-8")
    print(f"[{proc.returncode}] {label} -> {out_name}  (start {start})")
    return proc.returncode


def main() -> int:
    py = sys.executable
    codes = {}
    codes["pytest-full"] = run(
        "full test suite",
        [py, "-m", "pytest", "tests", "-q"],
        V2,
        "rerun-pytest-full.txt",
    )
    codes["pytest-forms"] = run(
        "32-form table tests",
        [py, "-m", "pytest", "tests", "-q", "-k", "form"],
        V2,
        "rerun-pytest-forms.txt",
    )
    codes["loc"] = run("line budgets", [py, "tools/loc.py"], V2, "rerun-loc.txt")
    codes["lock"] = run("seal lock check", [py, "tools/lock.py"], V2, "rerun-lock.txt")
    codes["check"] = run("cli check", [py, "v2/cli.py", "check"], ROOT, "rerun-cli-check.txt")
    codes["verify"] = run("cli verify", [py, "v2/cli.py", "verify"], ROOT, "rerun-cli-verify.txt")
    print("exit codes:", codes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
