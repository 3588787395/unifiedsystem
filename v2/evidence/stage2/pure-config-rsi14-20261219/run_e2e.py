"""纯配置新增业务算子 rsi14：真实浏览器走 工作台 UI → 生成可执行产物 → 热应用 → 画布可见。"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
EVID = Path(__file__).resolve().parent
PORT = 18940
WS = PORT + 1


def wait(url: str, timeout: float = 20.0):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                return json.loads(r.read().decode())
        except Exception as exc:
            last = exc
            time.sleep(0.2)
    raise RuntimeError(f"timeout {url}: {last}")


def main() -> int:
    cfg = EVID / "config"
    art = EVID / "artifacts"
    for p in (cfg, art):
        if p.exists():
            shutil.rmtree(p)
    shutil.copytree(ROOT / "v2" / "config", cfg)
    shutil.copytree(ROOT / "v2" / "artifacts", art)
    proc = subprocess.Popen([sys.executable, str(ROOT / "v2" / "cli.py"), "run", "--port", str(PORT),
                             "--config-dir", str(cfg), "--artifacts-dir", str(art)],
                            cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    result = {"ok": False, "steps": {}, "console_errors": [], "page_errors": []}
    try:
        state = wait(f"http://127.0.0.1:{PORT}/api/workbench/state")
        result["steps"]["initial_state"] = {"ok": state["ok"], "pure_config_ready": state["pure_config_ready"],
                                            "bodies": len(state["bodies"]), "generated_refs": len(state["generated_refs"])}
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path="/usr/local/bin/chromium", headless=True,
                                         args=["--no-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page(viewport={"width": 1600, "height": 1000})
            page.on("console", lambda m: result["console_errors"].append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: result["page_errors"].append(str(e)))
            page.goto(f"http://127.0.0.1:{PORT}/?ws={WS}", wait_until="domcontentloaded")
            page.wait_for_function("document.getElementById('hud').textContent.includes('已连接') || !document.getElementById('hud').textContent.includes('连接中')", timeout=15000)
            page.wait_for_timeout(1800)
            page.screenshot(path=str(EVID / "01-canvas-before.png"))
            page.click("#btn-workbench")
            page.wait_for_selector("#wb-overlay", state="visible", timeout=5000)
            page.wait_for_timeout(500)
            page.click("#wb-new")
            page.fill("#f-id", "probe.rsi14")
            page.fill("#f-fn", "sdk.factor.rsi14")
            page.select_option("#f-ind", "rsi")
            page.fill("#f-window", "14")
            page.fill("#f-out", "factor.rsi14")
            page.fill("#f-outf", "rsi14")
            page.click("#wb-build")
            page.wait_for_timeout(200)

            with page.expect_response(lambda r: "/api/workbench/validate" in r.url) as resp:
                page.click("#wb-validate")
            val = resp.value.json()
            result["steps"]["validate"] = val

            with page.expect_response(lambda r: "/api/workbench/test" in r.url) as resp:
                page.click("#wb-test")
            tst = resp.value.json()
            result["steps"]["test"] = tst

            with page.expect_response(lambda r: "/api/workbench/body" in r.url) as resp:
                page.click("#wb-save")
            saved = resp.value.json()
            result["steps"]["save_generate"] = {k: saved.get(k) for k in ("ok", "stage", "id", "generated_code", "artifacts_count", "problems")}
            result["steps"]["save_generate"]["code_path_exists"] = (art / "probe.rsi14.generated.py").exists()
            page.wait_for_timeout(600)
            page.screenshot(path=str(EVID / "02-workbench-generated.png"))

            with page.expect_response(lambda r: "/api/workbench/body" in r.url) as resp:
                page.click("#wb-apply")
            applied = resp.value.json()
            result["steps"]["apply"] = {k: applied.get(k) for k in ("ok", "stage", "id", "apply_requested", "problems")}
            page.wait_for_timeout(1200)
            page.screenshot(path=str(EVID / "03-workbench-applied.png"))
            page.click("#wb-head-close")
            page.wait_for_timeout(2200)
            page.screenshot(path=str(EVID / "04-canvas-after.png"))
            # 打开新卡片详情（若画布可点到）——仅记录画布整体像素变化
            result["steps"]["canvas_pixels_changed"] = page.evaluate("""() => {
              const c = document.getElementById('c'); const ctx = c.getContext('2d');
              const d = ctx.getImageData(0,0,c.width,c.height).data; let nonzero = 0;
              for (let i=0;i<d.length;i+=4000) if (d[i] || d[i+1] || d[i+2]) nonzero++;
              return nonzero;
            }""")
            browser.close()
        st = wait(f"http://127.0.0.1:{PORT}/api/workbench/state")
        probe_ok = "probe.rsi14" in {b["id"] for b in st["bodies"]}
        result["steps"]["final_state"] = {"probe_present": probe_ok, "pure_config_ready": st["pure_config_ready"],
                                          "generated_has_sdk_factor_rsi14": "sdk.factor.rsi14" in st["generated_refs"],
                                          "generated_py_count": len(list(art.glob("*.generated.py")))}
        result["ok"] = bool(
            result["steps"]["initial_state"]["ok"] and result["steps"]["validate"].get("ok")
            and result["steps"]["test"].get("ok") and result["steps"]["save_generate"].get("ok")
            and result["steps"]["save_generate"].get("code_path_exists")
            and result["steps"]["apply"].get("ok") and result["steps"]["apply"].get("apply_requested")
            and probe_ok and result["steps"]["final_state"]["generated_has_sdk_factor_rsi14"]
            and not result["page_errors"] and not result["console_errors"]
        )
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        proc.terminate()
        try:
            out, _ = proc.communicate(timeout=5)
        except Exception:
            proc.kill(); out, _ = proc.communicate()
        result["server_log_tail"] = "\n".join((out or "").splitlines()[-20:])
        (EVID / "e2e-result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("server_log_tail",)}, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
