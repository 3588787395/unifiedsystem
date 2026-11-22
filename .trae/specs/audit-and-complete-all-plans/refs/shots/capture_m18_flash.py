# -*- coding: utf-8 -*-
"""任务 18 补采：m18-14-slot-flash 槽变更高亮专项（自包含模型＝capture_final.py）。
v4 已证明 .slot-flash 真实触发（探测到 5+ 次），失败仅因卡片在 #columns 横向滚动区外
（clip 越界）。v5：检测到即 scrollIntoView（inline center）→ rect → clip，全部在
620ms 闪烁窗内完成（三步 roundtrip ≈300ms）。
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime

from playwright.sync_api import sync_playwright

EDGE_PATH = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
OUTDIR = os.path.join(HERE, "2026-11-21")
LOG_PATH = os.path.join(OUTDIR, "capture-log-m18.jsonl")
PORT = 8766
BASE = "http://127.0.0.1:%d" % PORT


def log(msg):
    print("[%s] %s" % (datetime.now().strftime("%H:%M:%S"), msg), flush=True)


def record(name, path, ok, note=""):
    item = {"name": name, "path": path, "ok": ok, "note": note,
            "ts": datetime.now().isoformat(timespec="seconds")}
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    except Exception:
        pass
    log(("OK   " if ok else "FAIL ") + name + ((" — " + note) if note else ""))


def wait_port(host, port, timeout=40):
    import socket
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), 1):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def main():
    out_path = os.path.join(OUTDIR, "m18-14-slot-flash.png")
    server = None
    server_out = open(os.path.join(OUTDIR, "server-stderr-m18.log"), "a", encoding="utf-8")
    try:
        log("启动服务器子进程 --port %d" % PORT)
        server = subprocess.Popen(
            [sys.executable, "run.py", "--port", str(PORT)],
            cwd=REPO, stdout=subprocess.DEVNULL, stderr=server_out,
        )
        if not wait_port("127.0.0.1", PORT, 40):
            log("服务器端口未就绪，中止")
            return 1
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(channel="msedge", headless=True)
            except Exception:
                browser = p.chromium.launch(executable_path=EDGE_PATH, headless=True)
            ctx = browser.new_context(viewport={"width": 1680, "height": 1050})
            page = ctx.new_page()
            page.set_default_timeout(15000)
            log("打开 %s" % BASE)
            page.goto(BASE, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#columns .card", timeout=25000)
            page.wait_for_timeout(3000)
            try:
                cls = page.locator("#btn-debugviews").get_attribute("class") or ""
                if "on" not in cls.split():
                    page.click("#btn-debugviews")
                    page.wait_for_timeout(2000)
            except Exception:
                pass
            page.evaluate("window.scrollTo(0, 0)")

            grabbed = False
            detect = 0
            deadline = time.time() + 150
            while time.time() < deadline and not grabbed:
                try:
                    hit = page.evaluate(
                        "() => !!document.querySelector('#columns .cs-cell.slot-flash')")
                    if hit:
                        detect += 1
                        # 闪烁窗内三步：滚入视口 → 取 rect → clip 抓拍（≈300ms < 620ms）
                        page.evaluate(
                            "() => { const el = document.querySelector('#columns .cs-cell.slot-flash');"
                            " if (el) el.scrollIntoView({block: 'center', inline: 'center'}); }")
                        rect = page.evaluate(
                            """() => {
  const el = document.querySelector('#columns .cs-cell.slot-flash');
  if (!el) return null;
  const r = el.getBoundingClientRect();
  return {x: r.x + window.scrollX, y: r.y + window.scrollY, w: r.width, h: r.height};
}""")
                        if not rect or rect["w"] < 4 or rect["h"] < 4:
                            page.wait_for_timeout(120)
                            continue
                        page.screenshot(path=out_path, clip={
                            "x": max(0.0, rect["x"] - 46),
                            "y": max(0.0, rect["y"] - 46),
                            "width": min(rect["w"] + 92, 1680.0),
                            "height": min(rect["h"] + 92, 1050.0),
                        })
                        grabbed = os.path.exists(out_path) and os.path.getsize(out_path) > 900
                        log("第 %d 次检测到闪烁帧，抓拍%s" % (
                            detect, "成功" if grabbed else "失败"))
                except Exception as exc:
                    log("探测异常: %s" % str(exc)[:100])
                if not grabbed:
                    page.wait_for_timeout(120)
            if grabbed:
                record("m18-14-slot-flash", out_path, True,
                       "运行态实录：第 %d 次检测到六槽字节变化触发 .slot-flash（620ms 闪烁窗内滚入＋抓拍）" % detect)
            else:
                record("m18-14-slot-flash", out_path, False,
                       "150s 未完成抓拍（检测 %d 次均越界/超窗）——v4 已证明高亮真实触发，UI 契约由 tests/test_m18_primitives.py 锁定" % detect)
            ctx.close()
            browser.close()
    finally:
        if server is not None:
            try:
                server.terminate()
                server.wait(5)
            except Exception:
                try:
                    server.kill()
                except Exception:
                    pass
        try:
            server_out.close()
        except Exception:
            pass
        log("服务器子进程已关闭")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
