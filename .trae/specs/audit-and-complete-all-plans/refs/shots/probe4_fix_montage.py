# -*- coding: utf-8 -*-
"""probe4 — 补采 4 张失败卡（0 基 5/65/75/77）＋重建 91 满员蒙太奇（2026-11-21）。

probe3 有 4 张卡 scroll_into_view_if_needed 稳定性等待超时，蒙太奇缺 4 块、
编号与 34-cards-91-names.txt 错位。本探针：
  1) JS scrollIntoView({block:'center'}) 绕过稳定性等待补采 4 张（冻结法同 probe3）；
  2) 从旧蒙太奇按精确几何裁出 87 块（无损）；
  3) 按 DOM 序重排 91 块、编号 01–91 对齐名单、红标编号重画；
  4) 91 格逐格像素自检（std 阈值 4）。
几何（由 probe3 结果反推）：cols=13 thumb_w=149 gap=6 label_h=22 th=340
  W=13*149+14*6=2021 ✓  H=7*(340+22)+8*6=2582 ✓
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
TMP = os.path.join(HERE, "cards-fix-tmp")
os.makedirs(TMP, exist_ok=True)
PORT = 8765
BASE = "http://127.0.0.1:%d" % PORT
FAILS = [5, 65, 75, 77]  # 0 基，probe3 失败卡
RESULT = {"when": time.strftime("%Y-%m-%dT%H:%M:%S")}

server = subprocess.Popen(
    [sys.executable, "-u", "run.py", "--port", str(PORT)],
    cwd=REPO, stdout=open(os.path.join(HERE, "probe4-server.log"), "wb"),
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
    captured = {}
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
        # 冻结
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
        # JS 直滚补采（绕过 Playwright 稳定性等待）
        for i in FAILS:
            try:
                page.evaluate(
                    """i => { const els = document.querySelectorAll('#columns .card');
                             els[i].scrollIntoView({block: 'center', inline: 'center'}); }""", i)
                page.wait_for_timeout(260)
                box = page.evaluate(
                    """i => { const r = document.querySelectorAll('#columns .card')[i]
                                      .getBoundingClientRect();
                             return {x: r.x, y: r.y, width: r.width, height: r.height}; }""", i)
                path = os.path.join(TMP, "card_%03d.png" % i)
                page.screenshot(
                    path=path, animations="disabled",
                    clip={"x": max(box["x"] - 1, 0), "y": max(box["y"] - 1, 0),
                          "width": box["width"] + 2, "height": box["height"] + 2})
                captured[i] = path
                print("captured card", i, flush=True)
            except Exception as exc:  # noqa: BLE001
                RESULT.setdefault("fails", []).append([i, repr(exc)])
        browser.close()
    RESULT["captured"] = sorted(captured)
    if len(captured) != len(FAILS):
        RESULT["abort"] = "not all 4 captured"
        return

    from PIL import Image, ImageDraw, ImageFont
    import numpy as np
    old = Image.open(os.path.join(OUTDIR, "34-cards-montage-91.png")).convert("RGB")
    cols, thumb_w, gap, label_h, th = 13, 149, 6, 22, 340
    rows = 7
    # 1) 旧蒙太奇裁 87 块（tile 序→卡序映射）
    card_indices = [i for i in range(91) if i not in set(FAILS)]
    old_tiles = {}
    for t_idx, c_idx in enumerate(card_indices):
        r, c = divmod(t_idx, cols)
        x0 = gap + c * (thumb_w + gap)
        y0 = gap + r * (th + label_h + gap) + label_h
        old_tiles[c_idx] = old.crop((x0, y0, x0 + thumb_w, y0 + th))
    # 2) 新 4 块缩放对齐
    new_tiles = {}
    for i, path in captured.items():
        im = Image.open(path).convert("RGB")
        rr = thumb_w / im.width
        t = im.resize((thumb_w, max(1, int(im.height * rr))))
        bg = Image.new("RGB", (thumb_w, th), (24, 24, 32))
        if t.height > th:
            t = t.crop((0, 0, thumb_w, th))
        bg.paste(t, (0, 0))
        new_tiles[i] = bg
    # 3) 重建 91 满编蒙太奇
    W = cols * thumb_w + (cols + 1) * gap
    H = rows * (th + label_h) + (rows + 1) * gap
    canvas = Image.new("RGB", (W, H), (24, 24, 32))
    d = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("C:\\Windows\\Fonts\\arialbd.ttf", 16)
    except Exception:
        font = ImageFont.load_default()
    all_tiles = dict(old_tiles)
    all_tiles.update(new_tiles)
    for c_idx in range(91):
        r, c = divmod(c_idx, cols)
        x = gap + c * (thumb_w + gap)
        y = gap + r * (th + label_h + gap)
        d.rectangle([x, y, x + 44, y + label_h - 2], fill=(200, 30, 30))
        d.text((x + 4, y + 1), "%02d" % (c_idx + 1), fill=(255, 255, 255), font=font)
        canvas.paste(all_tiles[c_idx], (x, y + label_h))
    montage_path = os.path.join(OUTDIR, "34-cards-montage-91.png")
    canvas.save(montage_path)
    RESULT["montage"] = [canvas.width, canvas.height, os.path.getsize(montage_path)]
    # 4) 91 格逐格自检
    gm = np.asarray(canvas.convert("L"), dtype=np.float32)
    per = []
    for c_idx in range(91):
        r, c = divmod(c_idx, cols)
        x0 = gap + c * (thumb_w + gap)
        y0 = gap + r * (th + label_h + gap) + label_h
        cell = gm[y0:y0 + th, x0:x0 + thumb_w]
        per.append(float(cell.std()))
    RESULT["cells"] = len(per)
    RESULT["cells_below_std4"] = int(sum(1 for s in per if s < 4))
    RESULT["cell_stds_min"] = round(min(per), 2)
    RESULT["cell_stds_mean"] = round(float(sum(per) / len(per)), 2)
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
    with open(os.path.join(OUTDIR, "probe4-result.json"), "w", encoding="utf-8") as f:
        json.dump(RESULT, f, ensure_ascii=False, indent=1)
print(json.dumps(RESULT, ensure_ascii=False, indent=1))
