"""统一体系统 v2 · 唯一 CLI 入口（所有定义操作经 Definition API / 统一管线）。

    python v2/cli.py definition --config-dir <cfg> --payload-file <json>
    python v2/cli.py check [--config-dir <cfg>]
    python v2/cli.py apply [--config-dir <cfg>]
    python v2/cli.py verify [--config-dir <cfg>]
    python v2/cli.py run [--config-dir <cfg>] [--port 8787]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

from v2.meta.declarative_checks import operator_layer_check  # noqa: E402
from v2.meta.definition_api import DefinitionAPI  # noqa: E402
from v2.tools.program_workbench_app import DEFAULT_PROGRAMS, WorkbenchSession, serve  # noqa: E402

CONFIG_DIR = ROOT / "config"
ARTIFACT_DIR = ROOT / "artifacts"


def _cfg(args: argparse.Namespace) -> Path:
    return Path(args.config_dir) if getattr(args, "config_dir", None) else CONFIG_DIR


def _session(args: argparse.Namespace) -> WorkbenchSession:
    return WorkbenchSession(_cfg(args), programs_dir=DEFAULT_PROGRAMS)


def cmd_check(args: argparse.Namespace) -> int:
    session = _session(args)
    st = session.state()
    cfg = session._safe_cfg()
    op = operator_layer_check(cfg)
    ok = bool(st["validation"]["ok"] and op["ok"])
    print(json.dumps({"ok": ok, "validation": st["validation"], "operator_layer": op}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


def cmd_apply(args: argparse.Namespace) -> int:
    session = _session(args)
    st = session.state()
    if not st["validation"]["ok"]:
        print(json.dumps({"ok": False, "issues": st["validation"]["issues"]}, ensure_ascii=False))
        return 1
    preview = session.generate_preview()
    print(json.dumps({"ok": bool(preview.get("artifact_hash")), **preview}, ensure_ascii=False))
    return 0 if preview.get("artifact_hash") else 1


def cmd_verify(args: argparse.Namespace) -> int:
    session = _session(args)
    st = session.state()
    preview = session.generate_preview()
    ok = bool(st["validation"]["ok"] and preview.get("artifact_hash"))
    print(json.dumps({"ok": ok, "plan_hash": preview.get("plan_hash"), "artifact_hash": preview.get("artifact_hash"),
                      "validation": st["validation"]["ok"]}, ensure_ascii=False))
    return 0 if ok else 1


def cmd_render(args: argparse.Namespace) -> int:
    session = _session(args)
    st = session.state()
    print(json.dumps({"ok": st["validation"]["ok"], "plan_hash": st["validation"].get("plan_hash"),
                      "ui": "v2/ui/program_workbench.html", "frames": "由 /api/render-events 实时提供"},
                     ensure_ascii=False))
    return 0 if st["validation"]["ok"] else 1


def cmd_run(args: argparse.Namespace) -> int:
    srv, _session_obj, _thread = serve(_cfg(args), port=int(args.port), programs_dir=DEFAULT_PROGRAMS)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(json.dumps({"ok": True, "url": url}, ensure_ascii=False), flush=True)
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    return 0


def cmd_definition(args: argparse.Namespace) -> int:
    payload = {}
    if getattr(args, "payload_file", None):
        payload = json.loads(Path(args.payload_file).read_text(encoding="utf-8"))
    if getattr(args, "body_id", None):
        payload["body_id"] = args.body_id
    method = str(payload.pop("method", None) or getattr(args, "method", None) or "runPipeline")
    session = _session(args)
    api = DefinitionAPI(session, source="cli", actor="cli")
    res = api.call(method, payload)
    res.setdefault("source", "cli")
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="v2", description="统一体系统 v2 统一 CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name, fn in (("check", cmd_check), ("apply", cmd_apply), ("verify", cmd_verify),
                     ("render", cmd_render), ("run", cmd_run), ("definition", cmd_definition)):
        p = sub.add_parser(name)
        p.add_argument("--config-dir", default=None)
        if name in ("definition",):
            p.add_argument("--payload-file", default=None)
            p.add_argument("--method", default="runPipeline")
            p.add_argument("--body-id", default=None)
        if name == "run":
            p.add_argument("--port", type=int, default=8787)
        p.set_defaults(fn=fn)
    args = parser.parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
