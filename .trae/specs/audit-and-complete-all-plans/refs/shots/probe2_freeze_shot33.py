# -*- coding: utf-8 -*-
"""probe2 — 33-business-columns 补采（2026-11-21）：服务器冻结法。

引擎运行中卡片持续刷新导致元素不稳定超时；杀服务器冻结 DOM 后再全宽元素截图。
"""
import json
import os
import struct
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = HERE
for _ in range(6):
    if os.path.isfile(os.path.join(REPO, "run.py")):
        break
    REPO = os.path.dirname(REPO)
PORT = 8765
BASE = "http://127.0.0.1:%d" % PORT
RESULT = {"when": time.strftime("%Y-%m-%dT%H:%M:%S")}

server_log = open(os.path.join(HERE, "probe2-server.log"), "wb")
server = subprocess.Popen(
    [sys.executable, "-u", "run.py", "--port", str(PORT)],
    cwd=REPO, stdout=server_log, stderr=subprocess.STDOUT,
    env={**os.environ, "PYTHONUTF8": "1"},
)


def wait_port(proc, timeout=45):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(BASE + "/api/dsl", timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def _png_size(path):
    with open(path, "rb") as f:
        head = f.read(33)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    w, h = struct.unpack(">II", head[16:24])
    return [w, h, os.path.getsize(path)]


def main():
    if not wait_port(server):
        RESULT["server_up"] = False
        return
    RESULT["server_up"] = True
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto(BASE, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector("#columns .card", timeout=30000)
        prev = -1
        for _ in range(20):
            cur = page.eval_on_selector_all("#columns .card", "els => els.length")
            if cur == prev and cur > 0:
                break
            prev = cur
            page.wait_for_timeout(700)
        RESULT["dom_cards"] = prev
        # 冻结：杀服务器 → DOM 不再更新 → 元素稳定
        server.terminate()
        try:
            server.wait(timeout=8)
        except Exception:
            try:
                server.kill()
            except Exception:
                pass
        RESULT["server_exit"] = server.poll()
        page.wait_for_timeout(2500)
        RESULT["cards_after_freeze"] = page.eval_on_selector_all(
            "#columns .card", "els => els.length")
        try:
            path = os.path.join(HERE, "33-business-columns.png")
            page.locator("#columns").screenshot(
                path=path, timeout=45000, animations="disabled")
            RESULT["shot_33"] = _png_size(path)
        except Exception as exc:  # noqa: BLE001
            RESULT["shot_33_error"] = repr(exc)
        browser.close()


try:
    main()
finally:
    try:
        server.terminate()
    except Exception:
        pass
    try:
        server.wait(timeout=5)
    except Exception:
        try:
            server.kill()
        except Exception:
            pass
    server_log.close()
    with open(os.path.join(HERE, "probe2-result.json"), "w", encoding="utf-8") as f:
        json.dump(RESULT, f, ensure_ascii=False, indent=1)
print(json.dumps(RESULT, ensure_ascii=False, indent=1))
