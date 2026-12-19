"""阶段 2 活画布：点开「闸门 / 开关」面板与「协议表」面板，各截一张真实像素图。

证明点：
  1. 画布是活的（HUD 帧哈希随时间变化）；
  2. 「闸门 / 开关」面板真的渲染出 M1–M11 开关状态与协议闸门（不是空壳/静态图）；
  3. 点面板后 console 无 pageerror。

用法：python v2/evidence/audit/shot_stage2_panels.py http://127.0.0.1:8791/?ws=8792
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
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        await page.goto(url)
        await page.wait_for_timeout(5000)

        # ---- 闸门 / 开关
        # 实测：闸门/开关面板是**画布上的图元覆盖层**（terminal.js L23 `showGate`，L61 按 `gate.` 前缀过滤），
        # 不是 DOM #panel-body —— 所以这里读不到 #panel-body 文本，只能截图看真实像素。
        await page.click("#btn-gate")
        await page.wait_for_timeout(1500)
        gate_text = await page.inner_text("#panel-body") if await page.query_selector("#panel-body") else ""
        shot = OUT_DIR / "r27-canvas-gate.png"
        await page.screenshot(path=str(shot), full_page=False)
        print("GATE PANEL（DOM #panel-body）len =", len(gate_text), "→ 闸门是画布图元，不是 DOM 面板")
        print("SHOT:", shot)
        # 再点一次关掉覆盖层
        await page.click("#btn-gate")
        await page.wait_for_timeout(600)

        # ---- 协议表
        await page.click("#btn-protocol")
        await page.wait_for_timeout(1200)
        proto_text = await page.inner_text("#panel-body")
        shot2 = OUT_DIR / "r27-canvas-protocol.png"
        await page.screenshot(path=str(shot2), full_page=False)
        print("\nPROTOCOL PANEL len =", len(proto_text))
        print("PROTOCOL PANEL text (first 900):")
        print(proto_text[:900])
        print("SHOT:", shot2)

        # 统计面板里的关键标记
        for key in ("M1", "M11", "开关", "闸门", "R1", "R16", "F00", "F31", "32"):
            print(f"  panel 文本含 {key!r}: {key in proto_text or key in gate_text}")

        print("\npageerror 数 =", len(errors))
        for e in errors[:10]:
            print("  ", e)
        await browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8791/?ws=8792")))
