"""reviewer 独立 HTML 渲染复核：打开 VISUAL-REVIEW.html，统计结构、图片加载、pageerror/console error。"""
import asyncio, json, sys
from pathlib import Path
from playwright.async_api import async_playwright

PKG = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem/v2/evidence/stage2/visual-review-20261218")
HTML = PKG / "VISUAL-REVIEW.html"
OUT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem/v2/evidence/audit/reviewer-20261218-visual")

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/local/bin/chromium", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1300, "height": 1000})
        pageerrors, console_errors, console_all = [], [], []
        pg.on("pageerror", lambda e: pageerrors.append(str(e)))
        pg.on("console", lambda m: (console_all.append(f"{m.type}: {m.text}"),
                                    console_errors.append(f"{m.type}: {m.text}") if m.type == "error" else None))
        await pg.goto(HTML.resolve().as_uri())
        await pg.wait_for_timeout(1200)
        info = await pg.evaluate("""() => ({
            title: document.title,
            h1: Array.from(document.querySelectorAll('h1')).map(e=>e.innerText),
            h2: Array.from(document.querySelectorAll('h2')).map(e=>e.innerText),
            h2_count: document.querySelectorAll('h2').length,
            tables: document.querySelectorAll('table').length,
            imgs: document.images.length,
            imgs_loaded: Array.from(document.images).every(i=>i.complete && i.naturalWidth>0),
            img_natural: Array.from(document.images).map(i=>({w:i.naturalWidth,h:i.naturalHeight,complete:i.complete})),
            body_text: document.body.innerText
        })""")
        info["pageerrors"] = pageerrors
        info["console_errors"] = console_errors
        info["console_all"] = console_all
        (OUT / "html-render.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        print("title:", info["title"])
        print("h1:", info["h1"])
        print("h2 count:", info["h2_count"], "tables:", info["tables"], "imgs:", info["imgs"], "loaded:", info["imgs_loaded"])
        print("img natural:", info["img_natural"])
        print("pageerrors:", pageerrors)
        print("console_errors:", console_errors)
        await b.close()

asyncio.run(main())
