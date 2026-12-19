#!/usr/bin/env python3
"""reviewer 独立复核 R6 HTML：计数/展开/内嵌一致/无外链/pageerror。"""
import asyncio, json, pathlib
from playwright.async_api import async_playwright

BASE = pathlib.Path('/home/user/Doubao/chats/38461119290187010/unifiedsystem')
R6 = BASE / 'v2/evidence/audit-review-r6-20261219'
OUT = BASE / 'v2/evidence/audit/reviewer-20261219-r6'
HTML = R6 / 'AUDIT-REVIEW-R6.html'

def load(n): return json.load(open(R6 / n, encoding='utf-8'))

async def main():
    req = load('requirements-source-r6.json')['requirements']
    stages = load('stage-gates-r6.json')['stages']
    ncs = load('nonconformance-r6.json')['nonconformance']

    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path='/usr/local/bin/chromium', args=['--no-sandbox'])
        pg = await b.new_page(viewport={'width': 1720, 'height': 1100})
        pe, ce = [], []
        pg.on('pageerror', lambda e: pe.append(str(e)))
        pg.on('console', lambda m: ce.append(f"{m.type}: {m.text}") if m.type == 'error' else None)
        await pg.goto(HTML.resolve().as_uri()); await pg.wait_for_timeout(600)

        stat = await pg.evaluate("""() => ({
            tabs: document.querySelectorAll('.tab').length,
            ext: Array.from(document.querySelectorAll('script[src],link[href],img[src]')).map(e=>e.src||e.href).filter(x=>/^https?:/.test(x)),
            links: Array.from(document.querySelectorAll('link')).length,
            http_imgs: Array.from(document.querySelectorAll('img[src^="http"]')).length,
            req_rows: document.querySelectorAll('#t2 tbody tr').length,
            nc_details: document.querySelectorAll('#t4 details').length,
            stage_rows: document.querySelectorAll('#t3 tbody tr, #t3 .stage, #t3 [data-stage]').length
        })""")
        # stage rows fallback: count text occurrences of STAGE-
        stage_text = await pg.locator('#t3').inner_text()
        stat['stage_count_in_text'] = sum(1 for s in ('STAGE-0','STAGE-1','STAGE-2','STAGE-3','STAGE-4') if s in stage_text)

        # NC-12/13 present
        nc_ids = await pg.evaluate("() => Array.from(document.querySelectorAll('#t4 details summary')).map(e=>e.innerText)")
        stat['nc12_present'] = any('NC-12' in x for x in nc_ids)
        stat['nc13_present'] = any('NC-13' in x for x in nc_ids)

        # expand handled by <details open>; switch to t4 for visibility
        await pg.click('[data-id="t4"]'); await pg.wait_for_timeout(100)

        # screenshots per tab
        for tid, f in [('t1','01-verdict.png'), ('t2','02-requirements.png'), ('t3','03-stages.png'), ('t4','04-gaps.png')]:
            await pg.click(f'[data-id="{tid}"]'); await pg.wait_for_timeout(150)
            await pg.screenshot(path=str(OUT / 'raw' / f), full_page=False)

        match = {
            'req_eq': stat['req_rows'] == len(req),
            'nc_eq': stat['nc_details'] == len(ncs),
            'stage_eq': stat['stage_rows'] == len(stages),
            'req_json_total': len(req), 'nc_json_total': len(ncs), 'stage_json_total': len(stages),
        }
        result = {'stat': stat, 'json_match': match, 'nc_summaries': nc_ids,
                  'pageerrors': pe, 'console_errors': ce}
        (OUT / 'html-r6-report.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(result, ensure_ascii=False, indent=2))
        await b.close()

asyncio.run(main())
