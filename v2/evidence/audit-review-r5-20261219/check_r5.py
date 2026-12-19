import asyncio, sys, json, hashlib, re
from pathlib import Path
from playwright.async_api import async_playwright
OUT = Path(__file__).resolve().parent

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/local/bin/chromium", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1720, "height": 1100})
        errs=[]
        pg.on("pageerror", lambda e: errs.append("pageerror:"+str(e)))
        pg.on("console", lambda m: errs.append("console:"+m.text) if m.type=="error" else None)
        await pg.goto((OUT/"AUDIT-REVIEW-R5.html").resolve().as_uri())
        await pg.wait_for_timeout(1200)
        print("title:", await pg.title())
        print("cards:", await pg.locator("#reqCards .card").count())
        print("stages:", await pg.locator("#stageList .stage").count())
        await pg.screenshot(path=str(OUT/"raw"/"r5-order.png"), full_page=False)
        # stage 2 expand
        await pg.locator(".stage[data-id='STAGE-2'] .stage-head").click()
        await pg.wait_for_timeout(150)
        imgs = await pg.locator("#stageList img.shot").count()
        widths = await pg.eval_on_selector_all("#stageList img.shot", "els=>els.map(e=>e.naturalWidth)")
        print("stage shots:", imgs, widths)
        # req tab
        await pg.locator(".tab[data-id='tab-req']").click(); await pg.wait_for_timeout(150)
        print("req rows:", await pg.locator("#reqTable tr").count())
        await pg.fill("#reqFilter", "REQ-16"); await pg.wait_for_timeout(150)
        print("req filtered:", await pg.locator("#reqTable tr").count(), "detail:", "后续设计目标" in await pg.inner_text("#reqDetail"))
        await pg.fill("#reqFilter", "")
        await pg.locator("#reqTable tr").first.click(); await pg.wait_for_timeout(100)
        print("req inspector:", "需求原文" in await pg.inner_text("#reqDetail"))
        await pg.screenshot(path=str(OUT/"raw"/"r5-requirements.png"), full_page=False)
        # derived tab
        await pg.locator(".tab[data-id='tab-der']").click(); await pg.wait_for_timeout(150)
        print("derived rows:", await pg.locator("#derTable tr").count())
        await pg.select_option("#derLayer", label="后续设计规格（ST5，非阶段2门禁）"); await pg.wait_for_timeout(150)
        n_hwb = await pg.locator("#derTable tr").count()
        print("derived H/WB rows:", n_hwb)
        await pg.select_option("#derLayer", value=""); await pg.wait_for_timeout(150)
        # nc tab
        await pg.locator(".tab[data-id='tab-nc']").click(); await pg.wait_for_timeout(150)
        print("nc rows:", await pg.locator("#ncTable tr").count(), "nc11 detail:", "因果倒置" in await pg.inner_text("#ncDetail"))
        await pg.screenshot(path=str(OUT/"raw"/"r5-gaps.png"), full_page=False)
        # docs tab
        await pg.locator(".tab[data-id='tab-doc']").click(); await pg.wait_for_timeout(250)
        print("doc rows:", await pg.locator("#docTable tr").count())
        missing = await pg.locator("#docTable tr td:nth-child(4)").all_inner_texts()
        print("doc unmatched:", sum('未匹配' in x for x in missing), "doc hashes:", sum('sha ' in x for x in missing))
        # external resource scan
        html = (OUT/"AUDIT-REVIEW-R5.html").read_text(encoding='utf-8')
        print("link tag:", '<link' in html, "http img:", bool(re.search(r'<img[^>]+src="http', html)), "ext href http:", bool(re.search(r'href="http', html)))
        print("pageerrors:", errs)
        ok = (await pg.locator("#stageList .stage").count()==5 and await pg.locator("#reqTable tr").count()==16 and await pg.locator("#ncTable tr").count()==11 and await pg.locator("#docTable tr").count()==30 and errs==[])
        await b.close()
        print("CHECK:", "PASS" if ok else "FAIL")
        sys.exit(0 if ok else 1)
asyncio.run(main())
