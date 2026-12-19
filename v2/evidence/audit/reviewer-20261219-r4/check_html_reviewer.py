"""reviewer 独立复核 r4 审核包 HTML：结构/自包含/需求矩阵/筛选/检查器/缺口/进度/内嵌协议图。"""
import asyncio, json, pathlib
from playwright.async_api import async_playwright

BASE = pathlib.Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem/v2/evidence/audit-review-20261219")
OUT = pathlib.Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem/v2/evidence/audit/reviewer-20261219-r4")
HTML = BASE / "AUDIT-REVIEW-R4.html"

async def main():
    req = json.loads((BASE/"requirements.json").read_text(encoding="utf-8"))
    nc = json.loads((BASE/"nonconformance.json").read_text(encoding="utf-8"))
    prog = json.loads((BASE/"progress.json").read_text(encoding="utf-8"))
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/local/bin/chromium", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1400, "height": 1000})
        pe, ce = [], []
        pg.on("pageerror", lambda e: pe.append(str(e)))
        pg.on("console", lambda m: ce.append(f"{m.type}: {m.text}") if m.type=="error" else None)
        await pg.goto(HTML.resolve().as_uri()); await pg.wait_for_timeout(1000)

        stat = await pg.evaluate("""() => ({
            title: document.title, h1: document.querySelector('h1')?.innerText,
            h2: document.querySelectorAll('h2').length,
            tables: document.querySelectorAll('table').length,
            tabs: document.querySelectorAll('.mode-tabs button').length,
            ext: Array.from(document.querySelectorAll('script[src],link[href],img[src]')).map(e=>e.src||e.href).filter(x=>/^https?:/.test(x)),
            req_rows: REQ.rows.length, nc: NC.length, rounds: PROG.rounds.length,
            kpis: document.getElementById('kpis').innerText.length
        })""")

        # embedded data equality
        embedded = await pg.evaluate("() => ({req: REQ.rows.length, prog: PROG.verified, prog_total: PROG.total, nc: NC.length})")
        data_match = {
            "req_rows_eq": len(req["rows"]) == embedded["req"],
            "prog_verified_eq": prog["verified"] == embedded["prog"],
            "prog_total_eq": prog["total"] == embedded["prog_total"],
            "nc_eq": len(nc) == embedded["nc"],
            "summary": prog["summary"],
        }

        # status filter 未覆盖
        await pg.click('[data-status="未覆盖"]'); await pg.wait_for_timeout(150)
        uncov = await pg.locator("#rows tr").count()
        # search
        await pg.fill("#q", "R9"); await pg.wait_for_timeout(150)
        search_n = await pg.locator("#rows tr").count()
        await pg.fill("#q", ""); await pg.click('[data-status="all"]'); await pg.wait_for_timeout(150)

        # inspector on first row
        await pg.click("#rows tr:first-child"); await pg.wait_for_timeout(150)
        insp = await pg.evaluate("() => document.getElementById('insp-body').innerText")

        # protocol ui tab
        await pg.click('[data-tab="ui"]'); await pg.wait_for_timeout(500)
        proto = await pg.evaluate("""() => ({
            nodes: document.querySelectorAll('.pdv-node').length,
            edges: document.querySelectorAll('.pdv-edge').length,
            rules: document.querySelectorAll('.pdv-rule').length,
            forms: document.querySelectorAll('.pdv-form').length,
            ext: document.querySelectorAll('.pdv-ext').length
        })""")
        r9 = {}
        if proto["rules"]:
            await pg.click('.pdv-rule[data-rule="R9"]'); await pg.wait_for_timeout(200)
            r9 = await pg.evaluate("""() => ({dim: document.querySelectorAll('.pdv-node.dim').length, lit: document.querySelectorAll('.pdv-node:not(.dim)').length,
                text: document.querySelector('.pdv-right')?.innerText.slice(0,200)})""")
        delay = {}
        if proto["nodes"]:
            await pg.evaluate('document.querySelector(\'.pdv-node[data-id="delay_feedback"]\').dispatchEvent(new MouseEvent("click",{bubbles:true}))')
            await pg.wait_for_timeout(200)
            delay = await pg.evaluate("() => ({text: document.querySelector('.pdv-right')?.innerText, has_bp: document.querySelector('.pdv-right')?.innerText.includes('R9 打断点'), has_timer: document.querySelector('.pdv-right')?.innerText.includes('flush_delay@1s')})")

        result = {"stat": stat, "data_match": data_match, "uncov_rows": uncov, "search_R9_rows": search_n,
                  "inspector_head": insp[:300], "proto": proto, "r9": r9, "delay": delay,
                  "pageerrors": pe, "console_errors": ce}
        (OUT/"html-review-r4.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        await b.close()

asyncio.run(main())
