#!/usr/bin/env python3
"""P5 四入口工作器：薄委托到统一 Definition API 管线（不再走旧 Workbench/业务 Python 生成链）。

兼容两种参数：--config-dir <dir> 或 --workdir <dir>（取 <workdir>/config）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from v2.tools.unified_entry import run  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--entry", required=True, choices=["cli", "api", "ai", "ui"])
    ap.add_argument("--payload-file", required=True)
    ap.add_argument("--config-dir", default=None)
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--port", type=int, default=0)
    a = ap.parse_args()
    cfg = Path(a.config_dir) if a.config_dir else (Path(a.workdir) / "config" if a.workdir else None)
    if cfg is None:
        ap.error("必须指定 --config-dir 或 --workdir")
    payload = json.loads(Path(a.payload_file).read_text(encoding="utf-8"))
    out = run(a.entry, cfg, payload)
    out["pid"] = os.getpid()
    out["python_executable"] = sys.executable
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
