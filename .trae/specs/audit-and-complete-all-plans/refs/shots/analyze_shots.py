# -*- coding: utf-8 -*-
"""对截图做纯像素分析（无图像输入能力时的替代核验）。"""
import os
from PIL import Image
import numpy as np

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "2026-11-21")

TARGETS = ["33-business-columns.png", "32-business-canvas-wide.png",
           "04-canvas.png", "05-card-0.png", "31-final-full.png"]

for name in TARGETS:
    p = os.path.join(BASE, name)
    if not os.path.isfile(p):
        print(name, "MISSING")
        continue
    im = Image.open(p)
    mode = im.mode
    rgb = im.convert("RGB")
    g = np.asarray(rgb.convert("L"), dtype=np.float32)
    h, w = g.shape
    print("=" * 70)
    print(name, "size", (w, h), "mode", mode, "bytes", os.path.getsize(p))
    print("  mean %.1f  std %.1f  dark<25 %.3f  bright>200 %.3f" %
          (g.mean(), g.std(), (g < 25).mean(), (g > 200).mean()))
    # 8x8 分块内容密度（std=0 表示纯色空白）
    rows = []
    for r in range(8):
        row = []
        for c in range(8):
            cell = g[r*h//8:(r+1)*h//8, c*w//8:(c+1)*w//8]
            row.append(int(cell.std()))
        rows.append(row)
    print("  8x8 std grid:")
    for row in rows:
        print("   ", row)
    # 主要颜色（量化到 32 级）
    q = (np.asarray(rgb) // 32 * 32).reshape(-1, 3)
    colors, counts = np.unique(q, axis=0, return_counts=True)
    order = np.argsort(-counts)[:6]
    print("  top colors:", [(tuple(colors[i]), int(counts[i])) for i in order])
