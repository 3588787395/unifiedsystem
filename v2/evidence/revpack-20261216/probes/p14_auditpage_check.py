"""p14: read-only render check of AUDIT-PAGE.html (file URL): title, headings, tables, errors, screenshot.

Usage: python -X utf8 p14_auditpage_check.py
"""
from __future__ import annotations

import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

DIR = Path(__file__).resolve().parents[1]
PAGE = DIR / "AUDIT-PAGE.html"
SHOT = DIR / "shots" / "audit-page.png"
URL = "file:///" + str(PAGE).replace("\\", "/")


async def main() -> int:
    print("p14 PAGES:", PAGE, "exists =", PAGE.exists())
    print("URL:", URL)
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 1500, "height": 1000})
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        await page.goto(URL)
        await page.wait_for_timeout(1200)
        title = await page.title()
        text = await page.inner_text("body")
        print("TITLE:", title)
        print("BODY LEN:", len(text))
        tables = await page.query_selector_all("table")
        print("TABLE COUNT:", len(tables))
        heads = await page.query_selector_all("h2")
        print("H2 COUNT:", len(heads))
        for h in heads:
            print("  H2:", (await h.inner_text()).replace("\n", " ")[:90])
        for key in ("未具备清单总表", "绝对句", "待裁逐条", "回退建议文本", "实测 before/after", "raw/24", "NOT-IN-HISTORY", "process_violation", "A-1", "9 份 NO_HEAD", "4 项与磁盘一致", "44"):
            print(f"  text key {key!r}: {key in text}")
        await page.screenshot(path=str(SHOT), full_page=True)
        print("SHOT:", SHOT)
        print("pageerror 数 =", len(errors))
        for e in errors[:10]:
            print("  ", e)
        await browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
