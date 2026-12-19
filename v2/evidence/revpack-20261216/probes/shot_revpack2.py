"""revpack shot 2: live terminal, click 闸门/开关 (canvas overlay) and 协议表 (DOM panel).

Outputs to v2/evidence/revpack-20261216/shots/ and stdout.
Usage: python shot_revpack2.py [url]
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
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        await page.goto(url)
        await page.wait_for_timeout(5000)

        hud1 = await page.inner_text("#hud")
        print("HUD1:", hud1)

        await page.click("#btn-gate")
        await page.wait_for_timeout(1800)
        shot_gate = OUT_DIR / "revpack-gate.png"
        await page.screenshot(path=str(shot_gate), full_page=False)
        print("SHOT-GATE:", shot_gate)
        await page.click("#btn-gate")
        await page.wait_for_timeout(600)

        await page.click("#btn-protocol")
        await page.wait_for_timeout(1800)
        shot_proto = OUT_DIR / "revpack-protocol.png"
        await page.screenshot(path=str(shot_proto), full_page=False)
        print("SHOT-PROTOCOL:", shot_proto)
        proto = await page.inner_text("#panel-body")
        print("PROTOCOL PANEL LEN:", len(proto))
        print("PROTOCOL PANEL:")
        print(proto[:3000])
        for key in ("R1", "R16", "F00", "F16", "F31", "32"):
            print(f"  panel 文本含 {key!r}: {key in proto}")

        await page.click("#btn-close")
        await page.wait_for_timeout(1200)
        hud2 = await page.inner_text("#hud")
        print("HUD2:", hud2)
        print("HUD 两次采样相同 =", hud1 == hud2)
        shot3 = OUT_DIR / "revpack-after-panels.png"
        await page.screenshot(path=str(shot3), full_page=False)
        print("SHOT-AFTER:", shot3)

        print("pageerror 数 =", len(errors))
        for e in errors[:10]:
            print("  ", e)
        await browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8791/?ws=8792")))
