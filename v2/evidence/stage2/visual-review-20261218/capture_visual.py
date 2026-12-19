from __future__ import annotations
import asyncio, json, sys, time
from pathlib import Path
from playwright.async_api import async_playwright

OUT = Path(__file__).resolve().parent / "shots"
OUT.mkdir(parents=True, exist_ok=True)

async def main(url: str) -> int:
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path="/usr/local/bin/chromium", args=["--no-sandbox"])
        page = await browser.new_page(viewport={"width": 1840, "height": 1160})
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        def _console(m):
            if m.type == "error" and "favicon" not in m.text:
                errors.append(f"console.{m.type}: {m.text}")
        page.on("console", _console)
        await page.goto(url)
        await page.wait_for_timeout(4500)
        hud1 = await page.inner_text("#hud")
        await page.screenshot(path=str(OUT / "01-live-canvas.png"), full_page=False)
        await page.wait_for_timeout(2600)
        hud2 = await page.inner_text("#hud")
        await page.screenshot(path=str(OUT / "02-live-canvas-later.png"), full_page=False)

        await page.click("#btn-gate")
        await page.wait_for_timeout(900)
        await page.screenshot(path=str(OUT / "03-gate-panel.png"), full_page=False)
        await page.click("#btn-gate")
        await page.wait_for_timeout(400)

        # ---- 协议可视化设计界面（可交互）
        await page.click("#btn-protocol")
        await page.wait_for_timeout(1200)
        overlay_display = await page.eval_on_selector("#design-overlay", "e => getComputedStyle(e).display")
        counts = {
            "nodes": await page.locator(".pdv-node").count(),
            "edges": await page.locator(".pdv-edge").count(),
            "rules": await page.locator(".pdv-rule").count(),
            "forms": await page.locator(".pdv-form").count(),
            "external": await page.locator(".pdv-ext").count(),
        }
        overview_text = await page.inner_text(".pdv-right")
        await page.screenshot(path=str(OUT / "04-protocol-design-overview.png"), full_page=False)

        await page.click('.pdv-rule[data-rule="R9"]')
        await page.wait_for_timeout(400)
        rule_text = await page.inner_text(".pdv-right")
        rule_dim = await page.locator(".pdv-node.dim").count()
        await page.screenshot(path=str(OUT / "05-protocol-rule-r9.png"), full_page=False)

        await page.evaluate("document.querySelector('.pdv-node[data-id=\"delay_feedback\"]').dispatchEvent(new MouseEvent('click',{bubbles:true}))")
        await page.wait_for_timeout(400)
        node_text = await page.inner_text(".pdv-right")
        await page.screenshot(path=str(OUT / "06-protocol-node-delay.png"), full_page=False)

        await page.evaluate("document.querySelector('.pdv-edge[data-id=\"link.delay_feedback->src.signal\"]').dispatchEvent(new MouseEvent('click',{bubbles:true}))")
        await page.wait_for_timeout(400)
        edge_text = await page.inner_text(".pdv-right")
        await page.screenshot(path=str(OUT / "07-protocol-edge-loop.png"), full_page=False)

        await page.evaluate("document.querySelector('.pdv-node[data-id=\"dashboard_view\"]').dispatchEvent(new MouseEvent('click',{bubbles:true}))")
        await page.wait_for_timeout(400)
        dash_text = await page.inner_text(".pdv-right")
        dash_ports = await page.locator(".pdv-right .pdv-portrow").count()
        await page.screenshot(path=str(OUT / "08-protocol-dashboard-ports.png"), full_page=False)

        # zoom in → 边标签全部显现 + 平移
        before_tf = await page.get_attribute(".pdv-viewport", "transform")
        await page.click(".pdv-zoom button[data-act='in']")
        await page.click(".pdv-zoom button[data-act='in']")
        await page.wait_for_timeout(300)
        after_tf = await page.get_attribute(".pdv-viewport", "transform")
        labels_visible = await page.evaluate("getComputedStyle(document.querySelector('.pdv-edge-label')).opacity")
        await page.screenshot(path=str(OUT / "09-protocol-zoom-labels.png"), full_page=False)

        await page.click('.pdv-ext[data-ext="ext.engine.to_bus"]')
        await page.wait_for_timeout(300)
        ext_text = await page.inner_text(".pdv-right")
        ext_dim = await page.locator(".pdv-node.dim").count()

        await page.click('.pdv-form[data-form="F30"]')
        await page.wait_for_timeout(300)
        form_text = await page.inner_text(".pdv-right")

        await page.click(".pdv-close")
        await page.wait_for_timeout(300)
        closed_display = await page.eval_on_selector("#design-overlay", "e => getComputedStyle(e).display")

        # canvas wheel / pan 交互（HUD 相机应变化）
        await page.mouse.move(900, 600)
        await page.mouse.wheel(0, -400)
        await page.wait_for_timeout(300)
        hud_zoom = await page.inner_text("#hud")
        await page.mouse.move(700, 600)
        await page.mouse.down()
        await page.mouse.move(820, 660, steps=5)
        await page.mouse.up()
        await page.wait_for_timeout(300)
        hud_pan = await page.inner_text("#hud")

        info = {
            "url": url, "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "hud_changed": hud1 != hud2, "hud1": hud1[:400], "hud2": hud2[:400],
            "overlay_display": overlay_display, "counts": counts,
            "overview_chars": len(overview_text),
            "rule_r9_highlighted": "R9" in rule_text and rule_dim > 0,
            "rule_r9_dim_nodes": rule_dim, "rule_text": rule_text[:350],
            "node_delay_has_breakpoint": "R9 打断点" in node_text and "flush_delay@1s" in node_text,
            "node_text": node_text[:450],
            "edge_loop_has_r9": "R9 闭环" in edge_text or "R9 闭环打断点" in edge_text,
            "edge_text": edge_text[:350],
            "dashboard_has_7_inputs": "dashboard_view" in dash_text and dash_ports >= 7,
            "dashboard_port_rows": dash_ports, "dashboard_text": dash_text[:300],
            "zoom_changed": before_tf != after_tf, "transform_before": before_tf, "transform_after": after_tf,
            "labels_visible_after_zoom": labels_visible,
            "external_engine_highlighted": "engine.to_bus" in ext_text and all(x in ext_text for x in ("delay_feedback", "delta.gen", "signal_pool", "src.signal", "tick_source")) and ext_dim == 9,
            "external_text": ext_text[:300],
            "form_f30_text": form_text[:200],
            "overlay_closed": closed_display == "none",
            "canvas_wheel_changed_hud": hud_zoom != hud2,
            "canvas_pan_changed_hud": hud_pan != hud_zoom,
            "hud_after_zoom": hud_zoom[:300], "hud_after_pan": hud_pan[:300],
            "errors": errors,
        }
        print(json.dumps(info, ensure_ascii=False, indent=2))
        await browser.close()
    return 0

if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8791/?ws=8792")))
