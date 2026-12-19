#!/usr/bin/env python3
"""reviewer 独立复核 AUDIT-REVIEW-R5.html：计数/筛选/检查器/内嵌一致/无外链/pageerror。"""
import asyncio, json, pathlib
from playwright.async_api import async_playwright

BASE = pathlib.Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
R5 = BASE / "v2/evidence/audit-review-r5-20261219"
OUT = BASE / "v2/evidence/audit/reviewer-20261219-r5"
HTML = R5 / "AUDIT-REVIEW-R5.html"

def load(name):
    return json.load(open(R5 / name, encoding="utf-8"))

async def main():
    req = load("requirements-source.json")["requirements"]
    ders = load("implementation-items.json")["rows"]
    ncs = load("nonconformance.json")
    docs = load("docs-evidence.json")["docs"]
    stages = load("stage-gates.json")["stages"]
    prog = load("progress.json")

    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/local/bin/chromium", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1500, "height": 1000})
        pe, ce = [], []
        pg.on("pageerror", lambda e: pe.append(str(e)))
        pg.on("console", lambda m: ce.append(f"{m.type}: {m.text}") if m.type == "error" else None)
        await pg.goto(HTML.resolve().as_uri()); await pg.wait_for_timeout(800)

        stat = await pg.evaluate("""() => ({
            title: document.title,
            tabs: document.querySelectorAll('[data-tab]').length,
            ext: Array.from(document.querySelectorAll('script[src],link[href],img[src]')).map(e=>e.src||e.href).filter(x=>/^https?:/.test(x)),
            data: {
                reqs: DATA.reqs.length, derived: DATA.derived.length, ncs: DATA.ncs.length,
                docs: DATA.docs.length, stages: DATA.stages.length
            }
        })""")

        data_match = {
            "req_eq": len(req) == stat["data"]["reqs"],
            "der_eq": len(ders) == stat["data"]["derived"],
            "nc_eq": len(ncs) == stat["data"]["ncs"],
            "doc_eq": len(docs) == stat["data"]["docs"],
            "stage_eq": len(stages) == stat["data"]["stages"],
            "prog_req": prog["requirement_source"]["total"],
            "prog_der": prog["derived_items"]["total"],
            "prog_nc": prog["nonconformance"]["total"],
            "prog_doc": len(docs),
        }

        # rendered rows
        await pg.click('[data-id="tab-req"]'); await pg.wait_for_timeout(150)
        req_rows = await pg.locator("#reqTable tr").count()
        await pg.click('[data-id="tab-der"]'); await pg.wait_for_timeout(150)
        der_rows = await pg.locator("#derTable tr").count()
        await pg.click('[data-id="tab-nc"]'); await pg.wait_for_timeout(150)
        nc_rows = await pg.locator("#ncTable tr").count()
        await pg.click('[data-id="tab-doc"]'); await pg.wait_for_timeout(150)
        doc_rows = await pg.locator("#docTable tr").count()

        # status filters
        await pg.click('[data-id="tab-req"]'); await pg.wait_for_timeout(100)
        for st in ["已验证", "部分", "后续阶段"]:
            try:
                await pg.select_option("#reqStatus", st)
                await pg.wait_for_timeout(100)
                n = await pg.locator("#reqTable tr").count()
                data_match[f"req_{st}"] = n
            except Exception as e:
                data_match[f"req_{st}"] = f"ERR {e}"
        await pg.select_option("#reqStatus", "")

        await pg.click('[data-id="tab-der"]'); await pg.wait_for_timeout(100)
        for st in ["已验证", "未覆盖"]:
            try:
                await pg.select_option("#derStatus", st); await pg.wait_for_timeout(100)
                data_match[f"der_{st}"] = await pg.locator("#derTable tr").count()
            except Exception as e:
                data_match[f"der_{st}"] = f"ERR {e}"

        # inspector: first req
        await pg.click('[data-id="tab-req"]'); await pg.wait_for_timeout(100)
        await pg.evaluate("() => showReq('REQ-01')"); await pg.wait_for_timeout(150)
        req_detail = await pg.evaluate("() => document.getElementById('reqDetail').innerText")
        # NC-11 detail
        nc_ids = await pg.evaluate("() => DATA.ncs.map(x=>x.id)")
        nc11 = next((x for x in ncs if x["id"] == "NC-11"), None)
        await pg.click('[data-id="tab-nc"]'); await pg.wait_for_timeout(100)
        nc_rows_dom = await pg.locator("#ncTable tr").all_text_contents()
        await pg.evaluate("() => showNc('NC-11')"); await pg.wait_for_timeout(150)
        nc_detail = await pg.evaluate("() => document.getElementById('ncDetail').innerText")

        # stage four reports
        stages_view = await pg.evaluate("""() => Array.from(document.querySelectorAll('#stageList > *')).map(e=>e.innerText.slice(0,120))""")

        result = {"stat": stat, "data_match": data_match,
                  "rendered": {"req": req_rows, "der": der_rows, "nc": nc_rows, "doc": doc_rows},
                  "req_detail_head": req_detail[:300], "nc11_in_data": "NC-11" in nc_ids,
                  "nc11_detail_head": nc_detail[:300], "stages_view": stages_view,
                  "pageerrors": pe, "console_errors": ce}
        (OUT / "html-r5-report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        await b.close()

asyncio.run(main())
