"""reviewer 独立复核 r3 审核包 HTML：结构/加载/错误/内嵌交互数据/点击高亮/检查器/缩放/搜索。"""
import asyncio, json
from pathlib import Path
from playwright.async_api import async_playwright

PKG = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem/v2/evidence/stage2/visual-review-20261218")
HTML = PKG / "VISUAL-REVIEW.html"
OUT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem/v2/evidence/audit/reviewer-20261219-r3")

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/local/bin/chromium", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1400, "height": 1000})
        pageerrors, console_errors = [], []
        pg.on("pageerror", lambda e: pageerrors.append(str(e)))
        pg.on("console", lambda m: console_errors.append(f"{m.type}: {m.text}") if m.type == "error" else None)
        await pg.goto(HTML.resolve().as_uri())
        await pg.wait_for_timeout(1200)

        stat = await pg.evaluate("""() => ({
            title: document.title,
            h1: document.querySelector('h1')?.innerText,
            h2: document.querySelectorAll('h2').length,
            tables: document.querySelectorAll('table').length,
            imgs: document.images.length,
            imgs_loaded: Array.from(document.images).every(i=>i.complete&&i.naturalWidth>0),
            ext_http: Array.from(document.querySelectorAll('script[src],link[href],img[src]')).map(e=>e.src||e.href).filter(x=>/^https?:/.test(x)),
            nodes: document.querySelectorAll('.pdv-node').length,
            edges: document.querySelectorAll('.pdv-edge').length,
            rules: document.querySelectorAll('.pdv-rule').length,
            forms: document.querySelectorAll('.pdv-form').length,
            ext: document.querySelectorAll('.pdv-ext').length
        })""")

        # embedded table counts
        pv = await pg.evaluate("() => ({nodes: __PV_TABLE__.visual.nodes.length, edges: __PV_TABLE__.visual.edges.length, external: __PV_TABLE__.visual.external.length, rules: __PV_TABLE__.rules.length, forms: __PV_TABLE__.forms.length, stats: __PV_TABLE__.visual.stats})")

        # R9 rule click -> dim count
        await pg.click('.pdv-rule[data-rule="R9"]')
        await pg.wait_for_timeout(200)
        r9 = await pg.evaluate("""() => ({
            dim_nodes: document.querySelectorAll('.pdv-node.dim').length,
            lit_nodes: document.querySelectorAll('.pdv-node:not(.dim)').length,
            dim_edges: document.querySelectorAll('.pdv-edge.dim').length,
            inspector: document.querySelector('.pdv-right')?.innerText || ''
        })""")
        r9_inspector_head = r9["inspector"][:260]

        # node delay_feedback inspector
        await pg.click('.pdv-node[data-id="delay_feedback"]')
        await pg.wait_for_timeout(200)
        node_insp = await pg.evaluate("() => document.querySelector('.pdv-right')?.innerText || ''")

        # external engine.to_bus click -> highlighted consumers
        await pg.click('.pdv-ext[data-ext="ext.engine.to_bus"]')
        await pg.wait_for_timeout(200)
        ext = await pg.evaluate("""() => ({
            lit_nodes: document.querySelectorAll('.pdv-node:not(.dim)').length,
            inspector: document.querySelector('.pdv-right')?.innerText || ''
        })""")

        # zoom via wheel: transform before/after
        t0 = await pg.evaluate("() => document.querySelector('.pdv-viewport')?.getAttribute('transform')")
        await pg.hover('.pdv-stage')
        await pg.mouse.wheel(0, -300)
        await pg.wait_for_timeout(200)
        t1 = await pg.evaluate("() => document.querySelector('.pdv-viewport')?.getAttribute('transform')")

        # search filter
        await pg.fill('.pdv-search', 'signal')
        await pg.wait_for_timeout(200)
        search = await pg.evaluate("""() => ({
            lit_nodes: document.querySelectorAll('.pdv-node:not(.dim)').length,
            lit_edges: document.querySelectorAll('.pdv-edge:not(.dim)').length
        })""")

        result = {"stat": stat, "pv": pv, "r9": {"dim_nodes": r9["dim_nodes"], "lit_nodes": r9["lit_nodes"], "dim_edges": r9["dim_edges"], "inspector_head": r9_inspector_head},
                  "node_delay_inspector": node_insp[:400],
                  "ext_to_bus": {"lit_nodes": ext["lit_nodes"], "inspector": ext["inspector"][:300]},
                  "zoom": {"before": t0, "after": t1, "changed": t0 != t1},
                  "search_signal": search,
                  "pageerrors": pageerrors, "console_errors": console_errors}
        (OUT / "html-review.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        await b.close()

asyncio.run(main())
