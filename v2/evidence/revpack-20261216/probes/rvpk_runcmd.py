"""rvpk p2: run one command, capture stdout+stderr into an evidence file with header.

Usage: python rvpk_runcmd.py <out_file> <cwd> <command ...>
Header: command / cwd / start / end / exit_code; then '# ---- stdout ----' and output.
Read-only to the repository (the caller chooses the command).
"""
import os
import subprocess
import sys
from datetime import datetime


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def main(argv: list[str]) -> int:
    out_file = argv[1]
    cwd = argv[2]
    cmd = argv[3:]
    env = dict(os.environ)
    env["PYTHONPATH"] = "."
    start = now()
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    end = now()
    header = [
        f"# command   : {' '.join(cmd)}",
        f"# cwd       : {cwd}",
        f"# start     : {start}",
        f"# end       : {end}",
        f"# exit_code : {proc.returncode}",
        "# ---- stdout ----",
    ]
    body = [proc.stdout.rstrip("\n")]
    if proc.stderr.strip():
        body += ["# ---- stderr ----", proc.stderr.rstrip("\n")]
    with open(out_file, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(header + body) + "\n")
    print(f"wrote {out_file} exit_code={proc.returncode} out_bytes={len(proc.stdout)} err_bytes={len(proc.stderr)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
