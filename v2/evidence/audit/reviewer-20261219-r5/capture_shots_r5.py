#!/usr/bin/env python3
"""reviewer 独立采集 r5 HTML 三个页签截图（原始证据，非静态伪造核验）。"""
import asyncio, pathlib
from playwright.async_api import async_playwright

BASE = pathlib.Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
HTML = BASE / "v2/evidence/audit-review-r5-20261219/AUDIT-REVIEW-R5.html"
RAW = BASE / "v2/evidence/audit/reviewer-20261219-r5/raw"
RAW.mkdir(parents=True, exist_ok=True)

SHOTS = [("tab-order", "01-order.png"), ("tab-req", "02-requirements.png"),
         ("tab-nc", "03-gaps.png")]

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/local/bin/chromium", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1720, "height": 1100})
        pe = []
        pg.on("pageerror", lambda e: pe.append(str(e)))
        await pg.goto(HTML.resolve().as_uri()); await pg.wait_for_timeout(800)
        for tab, fname in SHOTS:
            await pg.click(f'[data-id="{tab}"]'); await pg.wait_for_timeout(200)
            await pg.screenshot(path=str(RAW / fname), full_page=False)
        (RAW / "pageerror.txt").write_text("\n".join(pe) or "[]", encoding="utf-8")
        print("captured:", [f for _, f in SHOTS], "pageerror:", pe)
        await b.close()

asyncio.run(main())
