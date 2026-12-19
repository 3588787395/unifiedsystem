import asyncio, sys
from pathlib import Path
from playwright.async_api import async_playwright

async def main(path):
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/local/bin/chromium", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1720, "height": 1100})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("console", lambda m: errs.append("console." + m.text) if m.type == "error" else None)
        await pg.goto(Path(path).resolve().as_uri())
        await pg.wait_for_timeout(1800)
        ext = await pg.evaluate("Array.from(document.querySelectorAll('script[src],link[href^=http]')).length")
        print("title:", await pg.title())
        print("h1:", await pg.inner_text("h1"))
        print("h2 count:", await pg.locator("h2").count(), "tables:", await pg.locator("table").count(), "images:", await pg.locator("img").count())
        print("images loaded:", await pg.evaluate("Array.from(document.images).every(i=>i.complete&&i.naturalWidth>0)"))
        print("external assets:", ext)
        print("interactive nodes/edges/rules/forms:", await pg.locator("#pdv-embed .pdv-node").count(), await pg.locator("#pdv-embed .pdv-edge").count(), await pg.locator("#pdv-embed .pdv-rule").count(), await pg.locator("#pdv-embed .pdv-form").count())
        await pg.locator('.pdv-embed .pdv-rule[data-rule="R9"]').click()
        await pg.wait_for_timeout(300)
        dim = await pg.locator(".pdv-embed .pdv-node.dim").count()
        print("r9 dim nodes:", dim, "rule inspector:", (await pg.inner_text(".pdv-embed .pdv-right"))[:80].replace("\n", " | "))
        await pg.evaluate("document.querySelector('#pdv-embed .pdv-node[data-id=\"delay_feedback\"]').dispatchEvent(new MouseEvent('click',{bubbles:true}))")
        await pg.wait_for_timeout(300)
        insp = await pg.inner_text(".pdv-embed .pdv-right")
        print("node inspector has breakpoint:", "R9 打断点" in insp and "flush_delay@1s" in insp)
        before = await pg.get_attribute("#pdv-embed .pdv-viewport", "transform")
        await pg.locator(".pdv-embed .pdv-zoom button[data-act='in']").click()
        await pg.wait_for_timeout(200)
        after = await pg.get_attribute("#pdv-embed .pdv-viewport", "transform")
        print("zoom interactive:", before != after)
        await pg.locator("#pdv-embed").scroll_into_view_if_needed()
        await pg.screenshot(path=str(Path(path).parent/"shots"/"05-audit-package-page.png"), full_page=False)
        print("pageerrors:", errs)
        await b.close()

asyncio.run(main(sys.argv[1]))
