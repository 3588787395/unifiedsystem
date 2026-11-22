# -*- coding: utf-8 -*-
"""probe_spec_work.py — 本规范交付物运行态核验探针（2026-11-21）。

自包含模型（capture_final.py 先例）：服务器为 python 子进程，Playwright 抓取，
finally 必杀。目的：
  A. 仓库侧计数：端口族 FAMILIES、业务 DSL 体/流计数；
  B. 运行态核验：/api/dsl 名称、/api/graph 计数、DOM 卡片数、面板数、首三卡文本；
  C. 补证截图：32 业务画布宽幅全页、33 #columns 全宽元素截图。
输出：probe-result.json（本目录）。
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

OUT = HERE
RESULT = {"repo": REPO, "port": 8765, "when": time.strftime("%Y-%m-%dT%H:%M:%S")}

# ---------- Part A：仓库侧计数 ----------
os.environ["PYTHONUTF8"] = "1"
sys.path.insert(0, REPO)
try:
    from config.ports import FAMILIES
    RESULT["port_families"] = len(FAMILIES)
except Exception as exc:  # noqa: BLE001
    RESULT["port_families_error"] = repr(exc)

try:
    from config.business_graph import BUSINESS_DSL

    def _walk_count(nodes):
        n = 0
        for b in nodes or []:
            n += 1 + _walk_count(b.get("children"))
        return n

    bodies = BUSINESS_DSL.get("bodies") or []
    RESULT["business_top_bodies"] = len(bodies)
    RESULT["business_total_bodies"] = _walk_count(bodies)
    streams = BUSINESS_DSL.get("streams") or []
    RESULT["business_streams"] = len(streams)
except Exception as exc:  # noqa: BLE001
    RESULT["business_dsl_error"] = repr(exc)

# ---------- Part B：运行态 ----------
PORT = 8765
BASE = "http://127.0.0.1:%d" % PORT
server_log = open(os.path.join(OUT, "probe-server.log"), "wb")
server = subprocess.Popen(
    [sys.executable, "-u", "run.py", "--port", str(PORT)],
    cwd=REPO,
    stdout=server_log,
    stderr=subprocess.STDOUT,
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
    try:
        with open(path, "rb") as f:
            head = f.read(33)
        if head[:8] != b"\x89PNG\r\n\x1a\n":
            return None
        w, h = struct.unpack(">II", head[16:24])
        return [w, h, os.path.getsize(path)]
    except Exception:
        return None


def main():
    ok = wait_port(server)
    RESULT["server_up"] = ok
    if not ok:
        return
    # HTTP 权威
    try:
        with urllib.request.urlopen(BASE + "/api/dsl", timeout=5) as r:
            d = json.loads(r.read().decode("utf-8"))
        RESULT["api_dsl_name"] = d.get("name")
        RESULT["api_dsl_body_count"] = len((d.get("dsl") or {}).get("bodies") or [])
    except Exception as exc:  # noqa: BLE001
        RESULT["api_dsl_error"] = repr(exc)
    try:
        with urllib.request.urlopen(BASE + "/api/graph", timeout=20) as r:
            g = json.loads(r.read().decode("utf-8"))
        RESULT["api_graph_keys"] = sorted(g.keys())
        for k, v in g.items():
            if isinstance(v, list) and ("card" in k or "column" in k or "stream" in k or "bodies" in k):
                RESULT["api_graph_%s_len" % k] = len(v)
    except Exception as exc:  # noqa: BLE001
        RESULT["api_graph_error"] = repr(exc)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto(BASE, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector("#columns .card", timeout=30000)
        # 卡片数稳定判定
        prev = -1
        for _ in range(20):
            cur = page.eval_on_selector_all("#columns .card", "els => els.length")
            if cur == prev and cur > 0:
                break
            prev = cur
            page.wait_for_timeout(700)
        RESULT["dom_cards"] = prev
        RESULT["dom_panels"] = page.eval_on_selector_all(
            "details.panel", "els => els.length")
        RESULT["dom_dsl_select"] = page.evaluate(
            "() => { const s = document.querySelector('#dsl-select'); return s ? s.value : null }")
        heads = page.evaluate(
            """() => Array.from(document.querySelectorAll('#columns .card')).slice(0,3)
                 .map(c => (c.innerText || '').replace(/\\s+/g,' ').trim().slice(0,70))""")
        RESULT["dom_first3_cards"] = heads
        # 截图 1：宽幅全页
        try:
            path1 = os.path.join(OUT, "32-business-canvas-wide.png")
            page.screenshot(path=path1, full_page=True)
            RESULT["shot_32"] = _png_size(path1)
        except Exception as exc:  # noqa: BLE001
            RESULT["shot_32_error"] = repr(exc)
        # 截图 2：#columns 全宽元素
        try:
            path2 = os.path.join(OUT, "33-business-columns.png")
            page.locator("#columns").screenshot(path=path2, timeout=45000)
            RESULT["shot_33"] = _png_size(path2)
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
        server.wait(timeout=8)
    except Exception:
        try:
            server.kill()
        except Exception:
            pass
    server_log.close()
    RESULT["server_exit"] = server.poll()

with open(os.path.join(OUT, "probe-result.json"), "w", encoding="utf-8") as f:
    json.dump(RESULT, f, ensure_ascii=False, indent=1)
print(json.dumps(RESULT, ensure_ascii=False, indent=1))
