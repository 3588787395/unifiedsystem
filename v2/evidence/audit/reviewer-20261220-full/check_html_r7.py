#!/usr/bin/env python3
"""reviewer 独立复核 R7 HTML：看板渲染/无外链/pageerror=[]/console error=[]/数据与 JSON 自洽。"""
import json, pathlib
from playwright.sync_api import sync_playwright

BASE = pathlib.Path('/home/user/Doubao/chats/38461119290187010/unifiedsystem')
R7 = BASE / 'v2/evidence/audit-review-r7-20261219'
OUT = BASE / 'v2/evidence/audit/reviewer-20261220-full'
HTML = R7 / 'AUDIT-REVIEW-R7.html'

probe = json.load(open(R7 / 'probe-result-r7.json', encoding='utf-8'))
rem = json.load(open(R7 / 'remediation-r7.json', encoding='utf-8'))

with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/local/bin/chromium', args=['--no-sandbox'])
    pg = b.new_page(viewport={'width': 1600, 'height': 1100})
    pe, ce = [], []
    pg.on('pageerror', lambda e: pe.append(str(e)))
    pg.on('console', lambda m: ce.append(f"{m.type}: {m.text}") if m.type == 'error' else None)
    pg.goto(HTML.resolve().as_uri()); pg.wait_for_timeout(600)

    stat = pg.evaluate("""() => ({
        ext: Array.from(document.querySelectorAll('script[src],link[href],img[src]')).map(e=>e.src||e.href).filter(x=>/^https?:/.test(x)),
        links: document.querySelectorAll('link').length,
        http_imgs: document.querySelectorAll('img[src^="http"]').length,
        table_rows: document.querySelectorAll('table tbody tr').length,
        pass_chips: Array.from(document.querySelectorAll('.ok')).map(e=>e.innerText),
        body_text: document.body.innerText
    })""")
    pg.screenshot(path=str(OUT / 'raw' / 'r7-board-review.png'), full_page=True)

text = stat['body_text']
checks = {
    'no_external_http': len(stat['ext']) == 0,
    'no_link_tag': stat['links'] == 0,
    'no_http_img': stat['http_imgs'] == 0,
    'probe_ready_true': probe['pure_config_ready'] is True,
    'probe_blockers_empty': probe['blockers'] == [],
    'rem_ready_true': rem['pure_config_ready'] is True,
    'board_shows_ready': 'pure_config_ready = true' in text,
    'board_shows_15_15': '15/15' in text,
    'board_shows_493': '493' in text,
    'g1_g6_present': all(f'G{i}' in text for i in range(1, 7)),
    'six_green_rem': rem['demo_six'] == {'green': 15, 'total': 15},
}
result = {'stat': {k: v for k, v in stat.items() if k != 'body_text'},
          'checks': checks, 'pageerrors': pe, 'console_errors': ce}
(OUT / 'html-r7-report.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(result, ensure_ascii=False, indent=2))
