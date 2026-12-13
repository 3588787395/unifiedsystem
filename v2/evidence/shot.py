"""画布截图：用 Playwright 打开显示终端，截取真实像素（不是静态图，是活画布）。"""
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

OUT = Path(__file__).resolve().parent / "stage0" / "canvas.png"


async def main(url: str = "http://127.0.0.1:8787/") -> int:
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 1600, "height": 900})
        await page.goto(url)
        await page.wait_for_timeout(3500)
        hud = await page.inner_text("#hud")
        OUT.parent.mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=str(OUT))
        print("HUD:", hud)
        print("SHOT:", OUT)
        await browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8787/")))
