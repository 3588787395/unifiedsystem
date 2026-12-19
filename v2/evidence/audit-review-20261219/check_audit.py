import asyncio, sys
from pathlib import Path
from playwright.async_api import async_playwright

async def main(path):
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/local/bin/chromium", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1720, "height": 1100})
        errs=[]
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("console", lambda m: errs.append("console."+m.text) if m.type=="error" else None)
        await pg.goto(Path(path).resolve().as_uri())
        await pg.wait_for_timeout(1500)
        print("title:", await pg.title())
        print("h1:", await pg.locator(".top h1").inner_text())
        print("kpis:", await pg.locator("#kpis .kpi").count())
        print("rows rendered:", await pg.locator("#rows tr").count())
        print("groups:", await pg.locator("#groups .grp").count())
        # filter click 未覆盖
        await pg.locator('[data-status="未覆盖"]').click()
        await pg.wait_for_timeout(200)
        print("uncov rows:", await pg.locator("#rows tr").count())
        await pg.locator('[data-status="all"]').click()
        # click row H1 or CON-U1
        await pg.locator('#rows tr').first.click()
        await pg.wait_for_timeout(200)
        print("inspector has source:", "出处" in await pg.inner_text("#insp-body"))
        # gap tab
        await pg.locator('.mode-tabs button[data-tab="gap"]').click()
        await pg.wait_for_timeout(150)
        print("nc cards:", await pg.locator("#tab-gap #nc > div").count())
        # progress tab
        await pg.locator('.mode-tabs button[data-tab="progress"]').click()
        await pg.wait_for_timeout(150)
        print("progress rounds:", await pg.locator("#progress table tr").count()-1)
        # ui tab
        await pg.locator('.mode-tabs button[data-tab="ui"]').click()
        await pg.wait_for_timeout(600)
        print("protocol nodes:", await pg.locator("#pdv-embed .pdv-node").count(), "edges:", await pg.locator("#pdv-embed .pdv-edge").count())
        # interact R9 + node
        await pg.locator('#pdv-embed .pdv-rule[data-rule="R9"]').click()
        await pg.wait_for_timeout(200)
        print("r9 dim:", await pg.locator("#pdv-embed .pdv-node.dim").count())
        await pg.evaluate("document.querySelector('#pdv-embed .pdv-node[data-id=\"delay_feedback\"]').dispatchEvent(new MouseEvent('click',{bubbles:true}))")
        await pg.wait_for_timeout(200)
        print("delay breakpoint:", "R9 打断点" in await pg.inner_text("#pdv-embed .pdv-right"))
        # scroll screenshot of matrix
        await pg.locator('.mode-tabs button[data-tab="matrix"]').click()
        await pg.wait_for_timeout(200)
        await pg.screenshot(path=str(Path(path).parent/"raw"/"audit-matrix.png"))
        print("pageerrors:", errs)
        await b.close()

asyncio.run(main(sys.argv[1]))
