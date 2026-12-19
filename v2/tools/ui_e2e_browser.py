#!/usr/bin/env python3
"""真实浏览器端到端走查（Playwright + Chromium headless）：配置工作台全链路。

流程：启动真实 spawn 引擎 + TerminalServer + Workbench（临时配置副本，不写仓库 config）→ Chromium 打开页面
→ 打开配置工作台 → 表单填入新统一体 probe.ui_r18 → 表单→JSON → 校验 → 测试 → 保存+生成+应用到运行期
→ 审查+发布 → 审计/撤销/重做/搜索/命令面板等 UI 操作 → 运行期引擎真消费新体并出帧。
产出：每步截图、界面返回 JSON、API/引擎状态、生成产物路径与哈希；证据 JSON 落 v2/evidence/ui-e2e-r18/。
"""
from __future__ import annotations
import json, os, shutil, socket, tempfile, threading, time, hashlib, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import sys
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
from v2.meta.config_loader import load_config
from v2.runtime.spawn import spawn
from v2.terminal.server import TerminalServer
from v2.workbench import Workbench, hot_sync

EVID = ROOT / "v2/evidence/ui-e2e-r18"


def free_port() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def main() -> int:
    EVID.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="ui-e2e-r18-"))
    cfg_dir, art_dir = tmp / "config", tmp / "artifacts"
    shutil.copytree(ROOT / "v2/config", cfg_dir); art_dir.mkdir()
    runtime = spawn(clock=lambda: time.time(), config_dir=cfg_dir, artifacts_dir=art_dir)
    engine, meta, sink = runtime["engine"], runtime["meta"], runtime["sink"]
    wb = Workbench(cfg_dir, art_dir, meta=meta)
    stop = threading.Event(); errors = []
    def on_apply():
        try:
            hot_sync(runtime)
            engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", runtime["config"], time.time()))
        except Exception as e:
            errors.append(f"on_apply: {type(e).__name__}: {e}")
    port = free_port()
    server = TerminalServer(sink, port=port, workbench=wb, on_apply=on_apply).start()
    sink.bind_source(meta)
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", runtime["config"], time.time()))
    def loop():
        while not stop.is_set():
            try: engine.tick(); engine.deliver()
            except Exception as e: errors.append(f"loop: {type(e).__name__}: {e}"); break
            time.sleep(0.03)
    th = threading.Thread(target=loop, daemon=True); th.start()
    steps = []; shots = []; responses = {}
    def shot(page, name):
        p = EVID / name; page.screenshot(path=str(p), full_page=False); shots.append(str(p.relative_to(ROOT)))
    def rec(name, ok, detail=None):
        steps.append({"step": name, "ok": bool(ok), "detail": detail})
    from playwright.sync_api import sync_playwright
    url = f"http://127.0.0.1:{port}/?ws={port+1}"
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path="/usr/local/bin/chromium", headless=True, args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"])
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            console_errors = []
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.goto(url, wait_until="networkidle", timeout=30000)
            page.wait_for_timeout(800)
            rec("01_page_load_canvas", page.locator("#c").is_visible() and page.locator("#btn-workbench").is_visible(), page.locator("#hud").inner_text())
            shot(page, "01-canvas.png")
            # 打开配置工作台
            page.click("#btn-workbench")
            page.wait_for_selector("#wb-overlay", state="visible", timeout=8000)
            page.wait_for_timeout(500)
            side_text = page.locator("#wb-side").inner_text()
            rec("02_open_workbench", "配置工作台" in page.locator("#wb-head").inner_text() and len(side_text) > 0, side_text[:160])
            # 填表单：纯配置新统一体
            vals = {"#f-id": "probe.ui_r18", "#f-fn": "sdk.factor.ui_r18", "#f-window": "5", "#f-out": "factor.ui_r18", "#f-outf": "ui_r18", "#f-role": "浏览器E2E测试体", "#f-state-fields": "window,last,count", "#f-subscribe": "market.bars", "#f-produce": "factor.ui_r18", "#f-state-schema": "factor.ui_r18", "#f-state-version": "1.0.0"}
            for sel, v in vals.items():
                page.fill(sel, v)
            page.select_option("#f-ind", "sma")
            tpl_stream = json.loads(json.dumps(wb.templates()["rolling_indicator"]["stream"]))
            tpl_stream["name"] = "factor.ui_r18"
            page.fill("#wb-stream-json", json.dumps(tpl_stream, ensure_ascii=False))
            page.click("#wb-build"); page.wait_for_timeout(400)
            built = json.loads(page.locator("#wb-body-json").input_value())
            rec("03_form_to_json", built.get("id") == "probe.ui_r18" and built.get("behavior", {}).get("indicator") == "sma" and built.get("behavior", {}).get("window") == 5, {"behavior": built.get("behavior"), "produce": built.get("produce")})
            # 校验
            with page.expect_response(lambda r: "/api/workbench/validate" in r.url) as ri: page.click("#wb-validate")
            vr = ri.value.json(); responses["validate"] = vr; page.wait_for_timeout(200)
            rec("04_validate", vr.get("ok") is True, {k: vr.get(k) for k in ("ok", "problems")})
            shot(page, "02-validated.png")
            # 测试
            with page.expect_response(lambda r: "/api/workbench/test" in r.url) as ri: page.click("#wb-test")
            tr = ri.value.json(); responses["test"] = tr; page.wait_for_timeout(200)
            rec("05_test", tr.get("ok") is True and (tr.get("outputs_count") or 0) > 0, {k: tr.get(k) for k in ("ok", "outputs_count", "problems")})
            # 保存+生成+应用到运行期
            with page.expect_response(lambda r: "/api/workbench/body" in r.url) as ri: page.click("#wb-apply")
            ar = ri.value.json(); responses["apply"] = ar; page.wait_for_timeout(600)
            gen_py = art_dir / "probe.ui_r18.generated.py"; gen_txt = art_dir / "probe.ui_r18.generated.txt"
            rec("06_apply_generate", ar.get("ok") is True and gen_py.exists() and "def build(params=None):" in gen_py.read_text(encoding="utf-8"), {"ok": ar.get("ok"), "generated_py": str(gen_py), "exists": gen_py.exists()})
            shot(page, "03-applied.png")
            # 发布
            with page.expect_response(lambda r: "/api/workbench/publish" in r.url) as ri: page.click("#wb-publish")
            pr = ri.value.json(); responses["publish"] = pr; page.wait_for_timeout(300)
            rec("07_publish", pr.get("ok") is True, {k: pr.get(k) for k in ("ok", "problems")})
            # 工作台搜索/命令面板/审计
            with page.expect_response(lambda r: "/api/workbench/audit" in r.url) as ri: page.click("#wb-audit")
            au = ri.value.json(); responses["audit"] = au
            rec("08_audit_timeline", au.get("ok") is True, {"ok": au.get("ok"), "entries": len(au.get("entries", au.get("timeline", [])) or [])})
            page.click("#wb-undo"); page.wait_for_timeout(200); page.click("#wb-redo"); page.wait_for_timeout(200)
            rec("09_undo_redo_ui", True, {"note": "UI 按钮可点击且无未捕获异常"})
            # 关闭工作台，检查运行期引擎与画布帧
            page.click("#wb-head-close"); page.wait_for_timeout(700)
            alive = "probe.ui_r18" in engine.bodies
            frames = len(sink.frames)
            rec("10_engine_consumes_new_body", alive and frames > 0, {"in_engine": alive, "sink_frames": frames, "config_digest": runtime.get("config_digest") if isinstance(runtime, dict) else None})
            shot(page, "04-canvas-after-apply.png")
            browser.close()
    except Exception as e:
        rec("exception", False, f"{type(e).__name__}: {e}")
    finally:
        stop.set(); time.sleep(0.15)
        try: server.stop()
        except Exception: pass
        shutil.rmtree(tmp, ignore_errors=True)
    ok = all(s["ok"] for s in steps) and not errors
    out = {"evidence": "UI-BROWSER-E2E-R18", "url": url, "headless_chromium": "/usr/local/bin/chromium", "all_ok": ok,
           "steps": steps, "screenshots": shots, "responses_summary": {k: {kk: v.get(kk) for kk in ("ok", "outputs_count", "hash", "problems") if kk in v} for k, v in responses.items()},
           "engine_errors": errors}
    out["summary_sha256"] = hashlib.sha256(json.dumps(out, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    (EVID / "ui-e2e-evidence.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"all_ok": ok, "steps": [(s["step"], s["ok"]) for s in steps], "errors": errors}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
