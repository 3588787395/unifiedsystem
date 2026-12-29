"""R59 导师审核 · 只读 HTTP 静态资源/端点冒烟（在沙箱 /tmp/r59_audit_tutor 运行）。"""
import json, os, socket, sys, time, urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("R59_ROOT", "/tmp/r59_audit_tutor"))
sys.path.insert(0, str(ROOT))
from v2.runtime.spawn import spawn  # noqa: E402
from v2.workbench import Workbench  # noqa: E402
from v2.terminal.server import TerminalServer  # noqa: E402

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

out_dir = Path(os.environ["R59_AUDIT_RAW"])
runtime = spawn(clock=time.time)
wb = Workbench(meta=runtime["meta"], runtime=runtime, audit_dir=out_dir / "smoke-audit")
port = free_port()
server = TerminalServer(runtime["sink"], port=port, workbench=wb, terminal=runtime.get("terminal")).start()
try:
    for _ in range(5):
        runtime["engine"].step()
    assets = [
        "/design_workbench/design-view.css", "/design_workbench/workbench.css",
        "/living_manual/living-system.css",
        "/design_workbench/design-view.js", "/design_workbench/workbench.js",
        "/design_workbench/design-workbench.js", "/renderer/terminal.js",
        "/living_manual/living-system.js",
    ]
    pages = ["/", "/index.html", "/design_workbench/index.html", "/index.html?x=1"]
    res = {"port": port, "bodies": sorted(runtime["engine"].bodies), "pages": {}, "assets": {}}
    for p in pages:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{p}", timeout=5) as r:
                b = r.read(400000)
                res["pages"][p] = {"status": r.status, "bytes": len(b),
                    "is_design_index": b"design_workbench" in b and b"wb-overlay" in b}
        except Exception as e:
            res["pages"][p] = {"error": f"{type(e).__name__}: {e}"}
    for a in assets:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{a}", timeout=5) as r:
                b = r.read(200000)
                res["assets"][a] = {"status": r.status, "bytes": len(b)}
        except Exception as e:
            res["assets"][a] = {"error": f"{type(e).__name__}: {e}"}
    for ep in ["/api/workbench/state", "/api/canvas/primitives", "/api/living-system/overview"]:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{ep}", timeout=15) as r:
                b = r.read(400000); parsed = json.loads(b)
                res.setdefault("endpoints", {})[ep] = {"status": r.status, "bytes": len(b),
                    "ok": parsed.get("ok") if isinstance(parsed, dict) else None}
        except Exception as e:
            res.setdefault("endpoints", {})[ep] = {"error": f"{type(e).__name__}: {e}"}
    (out_dir / "smoke_http_r59.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))
finally:
    server.stop()
