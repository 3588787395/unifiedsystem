#!/usr/bin/env python3
"""P2-f：四入口独立子进程工作器（每个入口独立 Python 进程 + 独立临时工作树）。"""
from __future__ import annotations
import argparse, json, shutil, sys, time, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from v2 import pipeline
from v2.meta.config_loader import load_config
from v2.terminal.server import TerminalServer, ExportSink
from v2.workbench import Workbench


def copy_workspace(dst: Path):
    shutil.copytree(ROOT / "v2/config", dst / "config")
    shutil.copytree(ROOT / "v2/artifacts", dst / "artifacts")
    return dst / "config", dst / "artifacts"


def digest_dir(cfg: Path):
    return pipeline.config_digest(load_config(cfg))


def candidate_art_dir(res: dict, fallback: Path) -> Path:
    """候选态（待人类发布）下生成产物位于候选目录 artifacts/，与正式产物同源同哈希。"""
    c = res.get("candidate_dir") if isinstance(res, dict) else None
    return (Path(c) / "artifacts") if c else fallback


def copy_artifact_digest(art: Path, bid: str = "stage4.entry") -> str:
    """产物内容摘要：独立进程重生成后的 generated.py/txt 逐字节哈希。"""
    import hashlib
    h = hashlib.sha256()
    for ext in ("generated.py", "generated.txt"):
        p = art / f"{bid}.{ext}"
        h.update(p.read_bytes() if p.exists() else b"<missing>")
    return h.hexdigest()


def wait_http(url: str):
    for _ in range(160):
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                return r.status
        except Exception:
            time.sleep(.1)
    raise RuntimeError("server not ready")


def post(url: str, data: dict):
    req = urllib.request.Request(url, data=json.dumps(data).encode(), headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, json.loads(r.read().decode())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--entry", required=True, choices=["cli", "api", "ai", "ui"])
    ap.add_argument("--payload-file", required=True)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--port", type=int, default=0)
    a = ap.parse_args()
    payload = json.loads(Path(a.payload_file).read_text(encoding="utf-8"))
    body, stream = payload["body"], payload["streams"][0]
    d = Path(a.workdir); d.mkdir(parents=True, exist_ok=True)
    cfg, art = copy_workspace(d)
    if a.entry == "cli":
        import subprocess
        cp = subprocess.run([sys.executable, str(ROOT / "v2/cli.py"), "config-put", "--config-dir", str(cfg),
                             "--artifacts-dir", str(art), "--file", a.payload_file],
                            cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        res = json.loads(cp.stdout[cp.stdout.index("{"):]) if "{" in cp.stdout else {"ok": False, "raw": cp.stdout + cp.stderr}
        ok = res.get("ok") is True
        art = candidate_art_dir(res, art)
        out = {"entry": "cli", "ok": ok, "candidate_dir": res.get("candidate_dir")}
    elif a.entry == "api":
        port = a.port or 18971
        srv = TerminalServer(ExportSink(), port=port, workbench=Workbench(cfg, art, audit_dir=d / "audit")).start()
        try:
            wait_http(f"http://127.0.0.1:{port}/api/workbench/state")
            st, res = post(f"http://127.0.0.1:{port}/api/workbench/definitions", {"action": "createDefinition", "payload": payload})
            art = candidate_art_dir(res, art)
            out = {"entry": "api", "ok": st == 200 and res.get("ok") is True, "candidate_dir": res.get("candidate_dir")}
        finally:
            srv.stop()
    elif a.entry == "ai":
        wb = Workbench(cfg, art, audit_dir=d / "audit")
        wb.ai_propose("stage4 entry")
        ai_body = json.loads(json.dumps(body)); ai_body["id"] = "stage4.entry"
        res = wb.definitions_api("createDefinition", {"body": ai_body, "streams": [dict(stream)], "reason": "AI whitelisted adopt"})
        art = candidate_art_dir(res, art)
        out = {"entry": "ai", "ok": res.get("ok") is True, "candidate_dir": res.get("candidate_dir")}
    else:
        port = a.port or 18973
        srv = TerminalServer(ExportSink(), port=port, workbench=Workbench(cfg, art, audit_dir=d / "audit")).start()
        try:
            wait_http(f"http://127.0.0.1:{port}/api/workbench/state")
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path="/usr/local/bin/chromium", headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
                ctx = browser.new_context(viewport={"width": 1600, "height": 1000}); page = ctx.new_page()
                page.goto(f"http://127.0.0.1:{port}/?ws={port+1}", wait_until="domcontentloaded"); page.wait_for_timeout(800)
                page.click("#btn-workbench"); page.wait_for_selector("#wb-overlay", state="visible")
                page.fill("#wb-body-json", json.dumps(body, ensure_ascii=False)); page.fill("#wb-stream-json", json.dumps(stream, ensure_ascii=False))
                page.click("#wb-save"); page.wait_for_timeout(2000)
                txt = page.inner_text("#wb-out")
                ctx.close(); browser.close()
            try:
                ui_res = json.loads(txt)
            except Exception:
                ui_res = {}
            art = candidate_art_dir(ui_res, art)
            out = {"entry": "ui", "ok": ui_res.get("ok") is True and (art / "stage4.entry.generated.py").exists(),
                   "candidate_dir": ui_res.get("candidate_dir"), "out": txt[:160]}
        finally:
            srv.stop()
    out.update({
        "pid": __import__("os").getpid(),
        "digest": digest_dir(cfg),
        "artifact_exists": (art / "stage4.entry.generated.py").exists(),
        "artifact_digest": copy_artifact_digest(art),
        "python_executable": sys.executable,
    })
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
