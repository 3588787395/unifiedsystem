"""revpack shot: Playwright opens the live terminal (port 8791), takes screenshots + HUD text.

Output goes to v2/evidence/revpack-20261216/shots/ (new files; does not touch old stage2 shots).
Usage: python shot_revpack.py [url]
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

OUT_DIR = Path(__file__).resolve().parents[1] / "shots"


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
        shot1 = OUT_DIR / "revpack-canvas-1.png"
        await page.screenshot(path=str(shot1), full_page=True)
        print("URL:", url)
        print("HUD1:", hud.replace("\n", " | ")[:2000])
        print("SHOT1:", shot1)

        await page.wait_for_timeout(3000)
        hud2 = await page.inner_text("#hud") if await page.query_selector("#hud") else "(无 #hud)"
        shot2 = OUT_DIR / "revpack-canvas-2.png"
        await page.screenshot(path=str(shot2), full_page=True)
        print("HUD2:", hud2.replace("\n", " | ")[:2000])
        print("HUD 两次采样相同 =", hud == hud2)
        print("SHOT2:", shot2)

        for sel in ("#gate", "#gates", "#switches", "#protocol", "#hud", "#anomalies", "#anomaly", "#approval"):
            el = await page.query_selector(sel)
            if el is None:
                print(f"selector {sel}: 不存在")
                continue
            text = (await el.inner_text()).replace("\n", " / ")
            print(f"selector {sel}: len={len(text)} text={text[:1200]}")

        body_text = await page.inner_text("body")
        print("BODY_LEN:", len(body_text))
        print("BODY:", body_text.replace("\n", " | ")[:4000])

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
