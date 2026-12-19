"""reviewer 独立采集活服务 8791 对照（只读，截图存 reviewer 目录，不覆盖包内 shots）。"""
import asyncio, json, time
from pathlib import Path
from playwright.async_api import async_playwright

OUT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem/v2/evidence/audit/reviewer-20261219-r3")
URL = "http://127.0.0.1:8791/?ws=8792"

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/local/bin/chromium", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1840, "height": 1160})
        errors = []
        pg.on("pageerror", lambda e: errors.append("pageerror: "+str(e)))
        pg.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type=="error" and "favicon" not in m.text else None)
        await pg.goto(URL); await pg.wait_for_timeout(4500)
        hud1 = await pg.inner_text("#hud")
        await pg.wait_for_timeout(2600)
        hud2 = await pg.inner_text("#hud")
        await pg.screenshot(path=str(OUT/"live-01.png"))

        await pg.click("#btn-protocol"); await pg.wait_for_timeout(1200)
        overlay = await pg.eval_on_selector("#design-overlay", "e=>getComputedStyle(e).display")
        counts = {k: await pg.locator(f".pdv-{k}").count() for k in ("node","edge","rule","form","ext")}
        await pg.screenshot(path=str(OUT/"live-protocol-overview.png"))

        await pg.click('.pdv-rule[data-rule="R9"]'); await pg.wait_for_timeout(300)
        r9_dim = await pg.locator(".pdv-node.dim").count(); r9_lit = await pg.locator(".pdv-node:not(.dim)").count()
        r9_text = await pg.inner_text(".pdv-right")

        await pg.evaluate('document.querySelector(\'.pdv-node[data-id="delay_feedback"]\').dispatchEvent(new MouseEvent("click",{bubbles:true}))')
        await pg.wait_for_timeout(300)
        node_text = await pg.inner_text(".pdv-right")

        await pg.evaluate('document.querySelector(\'.pdv-edge[data-id="link.delay_feedback->src.signal"]\').dispatchEvent(new MouseEvent("click",{bubbles:true}))')
        await pg.wait_for_timeout(300)
        edge_text = await pg.inner_text(".pdv-right")

        await pg.evaluate('document.querySelector(\'.pdv-node[data-id="dashboard_view"]\').dispatchEvent(new MouseEvent("click",{bubbles:true}))')
        await pg.wait_for_timeout(300)
        dash_text = await pg.inner_text(".pdv-right")
        dash_ports = await pg.locator(".pdv-right .pdv-portrow").count()

        t0 = await pg.get_attribute(".pdv-viewport", "transform")
        await pg.click(".pdv-zoom button[data-act='in']"); await pg.wait_for_timeout(200)
        t1 = await pg.get_attribute(".pdv-viewport", "transform")
        await pg.screenshot(path=str(OUT/"live-zoom.png"))

        await pg.click('.pdv-ext[data-ext="ext.engine.to_bus"]'); await pg.wait_for_timeout(300)
        ext_text = await pg.inner_text(".pdv-right"); ext_dim = await pg.locator(".pdv-node.dim").count()

        await pg.click(".pdv-close"); await pg.wait_for_timeout(300)
        closed = await pg.eval_on_selector("#design-overlay", "e=>getComputedStyle(e).display")

        res = {"hud1": hud1[:300], "hud2": hud2[:300], "hud_changed": hud1!=hud2, "overlay": overlay,
               "counts": counts, "r9_dim": r9_dim, "r9_lit": r9_lit,
               "r9_has_4_targets": all(x in r9_text for x in ("delay_feedback","exec.order","factor.perf","src.signal")),
               "node_breakpoint": "R9 打断点" in node_text and "flush_delay@1s" in node_text,
               "edge_r9_loop": "R9 闭环" in edge_text,
               "dash_ports": dash_ports,
               "zoom_changed": t0!=t1, "t0": t0, "t1": t1,
               "ext_consumers": [x for x in ("delay_feedback","delta.gen","signal_pool","src.signal","tick_source") if x in ext_text],
               "ext_dim": ext_dim, "closed": closed, "errors": errors}
        (OUT/"live-probe.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(res, ensure_ascii=False, indent=2))
        await b.close()

asyncio.run(main())
