"""画布截图（阶段 2 · r27）：Playwright 打开活终端，截真实像素 + 抓 HUD 与关键 DOM 文本。

与 v2/evidence/shot.py 的区别：本脚本不改旧文件，输出到 stage2/r27-canvas*.png，
并额外抓取「闸门面板 / 开关同步可视化」区域的文本，用于证明是活画布而非静态图。

用法：python v2/evidence/audit/shot_stage2.py http://127.0.0.1:8791/?ws=8792
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

OUT_DIR = Path(__file__).resolve().parents[1] / "stage2"


async def main(url: str) -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 1600, "height": 950})
        console: list[str] = []
        page.on("console", lambda m: console.append(f"{m.type}: {m.text}"))
        page.on("pageerror", lambda e: console.append(f"pageerror: {e}"))
        await page.goto(url)
        await page.wait_for_timeout(5000)

        hud = await page.inner_text("#hud") if await page.query_selector("#hud") else "(无 #hud)"
        shot1 = OUT_DIR / "r27-canvas.png"
        await page.screenshot(path=str(shot1), full_page=True)
        print("URL:", url)
        print("HUD:", hud.replace("\n", " | ")[:600])
        print("SHOT1:", shot1)

        # HUD 文本随运行变化 → 证明是活画布（两次采样不同即为活）
        await page.wait_for_timeout(2500)
        hud2 = await page.inner_text("#hud") if await page.query_selector("#hud") else "(无 #hud)"
        shot2 = OUT_DIR / "r27-canvas-later.png"
        await page.screenshot(path=str(shot2), full_page=True)
        print("HUD2:", hud2.replace("\n", " | ")[:600])
        print("HUD 两次采样相同 =", hud == hud2)
        print("SHOT2:", shot2)

        # 关键区域文本（证明闸门/开关面板真的渲染了内容，不是空壳）
        for sel in ("#gate", "#gates", "#switches", "#protocol", "#hud"):
            el = await page.query_selector(sel)
            if el is None:
                print(f"selector {sel}: 不存在")
                continue
            text = (await el.inner_text()).replace("\n", " / ")
            print(f"selector {sel}: len={len(text)} text={text[:400]}")

        if console:
            print(f"\n控制台消息 {len(console)} 条：")
            for line in console[:20]:
                print("  ", line)
        else:
            print("\n控制台消息：0 条（无 pageerror）")
        await browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8791/?ws=8792")))
