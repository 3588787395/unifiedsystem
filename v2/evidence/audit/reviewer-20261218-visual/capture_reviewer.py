"""reviewer 独立活画布采集：两次 HUD 采样 + 截图，输出到 reviewer 目录；不覆盖包内 shots。"""
import asyncio, json, sys, time
from pathlib import Path
from playwright.async_api import async_playwright

OUT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem/v2/evidence/audit/reviewer-20261218-visual")

async def main(url: str):
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/local/bin/chromium", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1600, "height": 950})
        errors = []
        pg.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        pg.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
        await pg.goto(url)
        await pg.wait_for_timeout(4000)
        hud1 = await pg.inner_text("#hud") if await pg.query_selector("#hud") else ""
        await pg.screenshot(path=str(OUT / "rv-01-live-canvas.png"), full_page=True)
        await pg.wait_for_timeout(2600)
        hud2 = await pg.inner_text("#hud") if await pg.query_selector("#hud") else ""
        await pg.screenshot(path=str(OUT / "rv-02-live-canvas-later.png"), full_page=True)
        # count green cards / six-event tags from DOM text
        body = await pg.inner_text("body")
        info = {"url": url, "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "hud1": hud1, "hud2": hud2, "hud_changed": hud1 != hud2,
                "done_tags": body.count("已完成（六件事全过）"),
                "errors": errors}
        (OUT / "rv-live-canvas.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(info, ensure_ascii=False, indent=2))
        await b.close()

asyncio.run(main(sys.argv[1]))
