# -*- coding: utf-8 -*-
"""probe3 — 91 卡逐卡截取＋编号蒙太奇（修复 33 号坏图，2026-11-21）。

33 号坏图根因：#columns（2908×5513）整元素截图时，浏览器只绘制视口内区域，
视口外全部未画（94% 纯黑）。本探针改为：DOM 稳定→杀服务器冻结 DOM→
逐卡 scroll_into_view 强制绘制＋clip 截图→PIL 蒙太奇（13×7，编号 01–91）
→名单 txt→逐格像素自检（每格 std 阈值 4）。
"""
import json
import os
import shutil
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
OUTDIR = os.path.join(HERE, "2026-11-21")
TMP = os.path.join(HERE, "cards-tmp")
os.makedirs(TMP, exist_ok=True)
PORT = 8765
BASE = "http://127.0.0.1:%d" % PORT
RESULT = {"when": time.strftime("%Y-%m-%dT%H:%M:%S")}

server = subprocess.Popen(
    [sys.executable, "-u", "run.py", "--port", str(PORT)],
    cwd=REPO, stdout=open(os.path.join(HERE, "probe3-server.log"), "wb"),
    stderr=subprocess.STDOUT, env={**os.environ, "PYTHONUTF8": "1"})


def wait_port(timeout=45):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if server.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(BASE + "/api/dsl", timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def main():
    if not wait_port():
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
        # 列结构＋名单（冻结前取）
        RESULT["columns_children"] = page.evaluate(
            """() => Array.from(document.querySelectorAll('#columns > *')).map(el => ({
                 tag: el.tagName, cls: String(el.className).slice(0, 30),
                 cards: el.querySelectorAll('.card').length,
                 head: (el.innerText || '').split('\\n')[0].slice(0, 40)}))""")
        names = page.evaluate(
            """() => Array.from(document.querySelectorAll('#columns .card')).map(c =>
                 (c.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 90))""")
        RESULT["card_names_count"] = len(names)
        # 冻结：杀服务器 → DOM/内容定住
        server.terminate()
        try:
            server.wait(timeout=8)
        except Exception:
            try:
                server.kill()
            except Exception:
                pass
        page.wait_for_timeout(2500)
        RESULT["cards_after_freeze"] = page.eval_on_selector_all(
            "#columns .card", "els => els.length")
        # 逐卡滚动＋截取
        locs = page.locator("#columns .card")
        n = locs.count()
        shots = []
        fails = []
        for i in range(n):
            try:
                loc = locs.nth(i)
                loc.scroll_into_view_if_needed(timeout=10000)
                page.wait_for_timeout(90)
                box = loc.bounding_box()
                if not box:
                    raise RuntimeError("no bounding box")
                path = os.path.join(TMP, "card_%03d.png" % i)
                page.screenshot(
                    path=path, animations="disabled",
                    clip={"x": max(box["x"] - 1, 0), "y": max(box["y"] - 1, 0),
                          "width": box["width"] + 2, "height": box["height"] + 2})
                shots.append(path)
            except Exception as exc:  # noqa: BLE001
                fails.append([i, repr(exc)])
        RESULT["card_shots_ok"] = len(shots)
        RESULT["card_shots_fail"] = fails
        browser.close()

    # 名单落盘
    names_path = os.path.join(OUTDIR, "34-cards-91-names.txt")
    with open(names_path, "w", encoding="utf-8") as f:
        f.write("业务图 91 卡名单（DOM 序＝列序；2026-11-21 probe3 冻结采集）\n")
        f.write("=" * 62 + "\n")
        for i, nm in enumerate(names):
            f.write("%02d. %s\n" % (i + 1, nm))
    RESULT["names_file"] = "34-cards-91-names.txt"

    # 蒙太奇
    from PIL import Image, ImageDraw, ImageFont
    import numpy as np
    thumb_w = 149
    stds = []
    tiles = []
    for path in shots:
        im = Image.open(path).convert("RGB")
        g = np.asarray(im.convert("L"), dtype=np.float32)
        stds.append(float(g.std()))
        r = thumb_w / im.width
        tiles.append(im.resize((thumb_w, max(1, int(im.height * r)))))
    RESULT["tile_stds_min"] = round(min(stds), 2) if stds else None
    RESULT["tiles_below_std4"] = int(sum(1 for s in stds if s < 4))
    cols, rows = 13, 7
    gap, label_h = 6, 22
    th = max(t.height for t in tiles)
    W = cols * thumb_w + (cols + 1) * gap
    H = rows * (th + label_h) + (rows + 1) * gap
    canvas = Image.new("RGB", (W, H), (24, 24, 32))
    d = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("C:\\Windows\\Fonts\\arialbd.ttf", 16)
    except Exception:
        font = ImageFont.load_default()
    for idx, t in enumerate(tiles):
        r, c = divmod(idx, cols)
        x = gap + c * (thumb_w + gap)
        y = gap + r * (th + label_h + gap)
        d.rectangle([x, y, x + 44, y + label_h - 2], fill=(200, 30, 30))
        d.text((x + 4, y + 1), "%02d" % (idx + 1), fill=(255, 255, 255), font=font)
        canvas.paste(t, (x, y + label_h))
    montage_path = os.path.join(OUTDIR, "34-cards-montage-91.png")
    canvas.save(montage_path)
    RESULT["montage"] = [canvas.width, canvas.height, os.path.getsize(montage_path)]
    # 蒙太奇逐格自检
    gm = np.asarray(canvas.convert("L"), dtype=np.float32)
    per = []
    for idx in range(len(tiles)):
        r, c = divmod(idx, cols)
        x0 = gap + c * (thumb_w + gap)
        y0 = gap + r * (th + label_h + gap) + label_h
        cell = gm[y0:y0 + th, x0:x0 + thumb_w]
        per.append(float(cell.std()) if cell.size else 0.0)
    RESULT["montage_cells_below_std4"] = int(sum(1 for s in per if s < 4))
    RESULT["montage_cell_stds_min"] = round(min(per), 2) if per else None
    shutil.rmtree(TMP, ignore_errors=True)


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
    with open(os.path.join(OUTDIR, "probe3-result.json"), "w", encoding="utf-8") as f:
        json.dump(RESULT, f, ensure_ascii=False, indent=1)
print(json.dumps(RESULT, ensure_ascii=False, indent=1))
