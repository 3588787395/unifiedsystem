#!/usr/bin/env python3
"""Effect-based review: create a brand-new unified body in an isolated fresh runtime,
drive the real UI from blank form -> validate -> test -> generate -> publish, then
observe the real engine deliver bars to it and change its state. Captures screenshots
plus a self-contained visual EFFECT-REVIEW.html.

This tool never edits the repository config, never signs, and never releases stable.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DEFAULT_OUT = ROOT / "v2/evidence/effect-review"


def _free_port() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(out_dir: Path = DEFAULT_OUT, instance_id: str = "effect.review_v1") -> dict[str, Any]:
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="effect-review-"))
    cfg_dir, art_dir = tmp / "config", tmp / "artifacts"
    shutil.copytree(ROOT / "v2/config", cfg_dir)
    art_dir.mkdir()

    from v2.runtime.spawn import spawn
    from v2.terminal.server import TerminalServer
    from v2.workbench import Workbench, hot_sync

    runtime = spawn(clock=lambda: time.time(), config_dir=cfg_dir, artifacts_dir=art_dir)
    engine, meta, sink = runtime["engine"], runtime["meta"], runtime["sink"]
    wb = Workbench(cfg_dir, art_dir, meta=meta, runtime=runtime)
    stop = threading.Event()
    errors: list[str] = []
    apply_results: list[dict[str, Any]] = []
    last_change = {"ms": 0.0}

    def on_apply() -> None:
        try:
            res = hot_sync(runtime)
            apply_results.append({"ok": res.get("ok"), "stage": res.get("stage"), "changed": res.get("changed"),
                                  "bodies": res.get("bodies"), "problems": (res.get("problems") or [])[:1]})
            if not res.get("ok"):
                errors.append("hot_sync: " + json.dumps(res, ensure_ascii=False)[:300])
            engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", runtime["config"], time.time()))
            last_change["ms"] = time.time() * 1000.0
        except Exception as exc:
            errors.append(f"on_apply: {type(exc).__name__}: {exc}")

    port = _free_port()
    server = TerminalServer(sink, port=port, workbench=wb, on_apply=on_apply, terminal=runtime.get("terminal")).start()
    sink.bind_source(meta)
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", runtime["config"], time.time()))

    def publish_runtime_sample() -> None:
        """Publish a real RuntimeSample (trimmed) so the UI read-only overlay shows live engine facts."""
        try:
            now = engine.clock()
            cfg_now = runtime.get("config") or {}
            from v2.seal.port_linter import lint_ports
            from v2.runtime.observation_window import observation_window, engine_overview, timer_stats
            ports = [{"name": st.get("name"), "family": st.get("portFamily") or st.get("port_family"),
                      "direction": st.get("direction"), "role": st.get("topologyRole"),
                      "backpressure": st.get("backpressure")}
                     for st in (cfg_now.get("streams") or []) if isinstance(st, dict)]
            refs = [{"body": b.get("id"), "kind": kind, "stream": ref.get("stream")}
                    for b in (cfg_now.get("bodies") or []) if isinstance(b, dict)
                    for kind in ("subscribe", "produce") for ref in (b.get(kind) or []) if isinstance(ref, dict)]
            lint = lint_ports(cfg_now)
            trace_keys = ("body", "kind", "stream", "seq", "input_kind", "elapsed_ms", "state_diff", "outputs")
            op_trim = [{k: x.get(k) for k in trace_keys if k in x} for x in list(engine.op_trace)[-20:]]
            ev_trim = [{k: x.get(k) for k in ("id", "seq", "kind", "stream", "subject", "consumer") if k in x}
                       for x in list(engine.event_trace)[-40:]]
            inst = engine.bodies.get(instance_id)
            states = {}
            if inst is not None:
                states[instance_id] = {
                    "slots": ["L", "E", "C", "B", "S", "V"],
                    "slot_values": {k: (getattr(inst, "state", {}) or {}).get(k, {}) for k in ("L", "E", "C", "B", "S", "V")},
                    "snapshot_bytes": len(inst.snapshot_bytes()) if hasattr(inst, "snapshot_bytes") else 0,
                    "state": (getattr(inst, "state", None).legacy_view() if hasattr(getattr(inst, "state", None), "legacy_view") else getattr(inst, "state", None)),
                }
            sample = {"now": now, "observation": observation_window(engine), "counters": engine.counters,
                      "timer": timer_stats(engine), "graph_version": engine.graph_version, "engine": engine_overview(engine),
                      "op_trace": op_trim, "event_trace": ev_trim,
                      "port_errors": lint.get("problems") or [], "ports": ports, "port_refs": refs,
                      "fn_trace": [{"body": x.get("body"), "fn_calls": 1, "elapsed_ms": x.get("elapsed_ms"),
                                    "in_kind": x.get("kind"), "out_kinds": [o.get("kind") for o in x.get("outputs") or []]}
                                   for x in op_trim[-12:]],
                      "states": states}
            engine.publish("engine.runtime", engine._envelope("State", "RuntimeSample", "engine", sample, now))
        except Exception as exc:
            errors.append(f"runtime_sample: {type(exc).__name__}: {exc}")

    def loop() -> None:
        ticks = 0
        while not stop.is_set():
            try:
                engine.step()
                ticks += 1
                if ticks % 200 == 1:
                    publish_runtime_sample()
            except Exception as exc:
                errors.append(f"loop: {type(exc).__name__}: {exc}"); break
            time.sleep(0.005)

    th = threading.Thread(target=loop, daemon=True); th.start()

    steps: list[dict[str, Any]] = []
    shots: list[dict[str, Any]] = []
    responses: dict[str, Any] = {}
    url = f"http://127.0.0.1:{port}/?ws={port + 1}"

    def shot(page: Any, name: str, caption: str) -> None:
        path = out_dir / name
        page.screenshot(path=str(path), full_page=False)
        shots.append({"name": name, "caption": caption, "path": str(path), "bytes": path.stat().st_size, "sha256": _sha(path)})

    reject_snapshots: dict[str, Any] = {}

    def snap_rejected(tag: str) -> None:
        reject_snapshots[tag] = list((getattr(meta, "state", {}) or {}).get("被拦配置", []))

    def rec(name: str, ok: bool, detail: Any = None) -> None:
        steps.append({"step": name, "ok": bool(ok), "detail": detail})

    def scroll_to(page: Any, selector: str, block: str = "start") -> None:
        try:
            page.eval_on_selector(selector, "(el, block) => el.scrollIntoView({block: block, inline: 'nearest'})", block)
            if block == "end":
                page.eval_on_selector(selector, "el => { el.scrollTop = el.scrollHeight; }")
            page.wait_for_timeout(180)
        except Exception:
            pass

    def engine_probe() -> dict[str, Any]:
        body = engine.bodies.get(instance_id)
        ops = [o for o in engine.op_trace if o.get("body") == instance_id]
        return {
            "in_engine": body is not None,
            "engine_body_count": len(engine.bodies),
            "graph_version": engine.graph_version,
            "state": dict(getattr(body, "state", {}) or {}) if body is not None else {},
            "counters": dict(engine.counters.get(instance_id, {})),
            "sink_frames": len(sink.frames),
            "op_count": len(ops),
            "last_op": ops[-1] if ops else None,
        }

    before_state = engine_probe()
    bodies_before = [b["id"] for b in wb.state()["bodies"]]

    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            exe = next((x for x in [os.environ.get("CHROMIUM_PATH", ""), "/usr/local/bin/chromium", shutil.which("chromium") or "",
                                    shutil.which("chromium-browser") or "", shutil.which("google-chrome") or ""] if x and Path(x).exists()), None)
            browser = pw.chromium.launch(executable_path=exe, headless=True, args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"])
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.add_init_script("""(() => { const Native = window.WebSocket; window.__wsFrames = []; window.WebSocket = function(...a) { const ws = new Native(...a); ws.addEventListener('message', (ev) => { try { const d = JSON.parse(ev.data); if (d.kind === 'RenderFrame') window.__wsFrames.push({t: Date.now(), digest: d.digest || ''}); } catch (e) {} }); return ws; }; window.WebSocket.prototype = Native.prototype; })();""")
            console_errors: list[str] = []
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.goto(url, wait_until="networkidle", timeout=30000)
            page.wait_for_timeout(600)
            rec("01_fresh_runtime_ready", page.locator("#c").is_visible() and page.locator("#btn-workbench").is_visible() and len(bodies_before) > 0,
                {"base_body_count": len(bodies_before), "hud": page.locator("#hud").inner_text()})
            shot(page, "01-fresh-canvas.png", "全新隔离运行时的初始协议画布（创建新实例前）")

            # ===== 自由设计工作台（自动打开）：真实画布交互，不是静态展示 =====
            page.wait_for_selector("#wb-overlay", state="visible", timeout=15000)
            page.wait_for_selector("#design-center", state="visible", timeout=8000)
            page.wait_for_function("() => window.__designDebug && window.__designDebug.nodes.length >= 15", timeout=25000)
            page.wait_for_timeout(500)
            d0 = page.evaluate("""() => ({
                nodes: window.__designDebug.nodes.length,
                edges: window.__designDebug.edges.length,
                cards: document.querySelectorAll('.dw-node').length,
                green: document.querySelectorAll('.dw-node.dw-green').length,
                red: document.querySelectorAll('.dw-node.dw-red').length,
                zoom: window.__designDebug.view.zoom,
                toolbar: !!document.getElementById('design-topbar'),
                inspector: !!document.getElementById('wb-main'),
                resourceLib: (document.getElementById('dw-res-list') || {}).textContent || '',
                title: (document.getElementById('wb-head') || {}).innerText || '',
            })""")
            rec("01a_design_workbench_auto_opened",
                page.locator("#design-center").is_visible() and d0["nodes"] >= 15 and d0["cards"] == d0["nodes"]
                and (d0["green"] + d0["red"]) == d0["nodes"]
                and d0["toolbar"] and d0["inspector"] and "自由设计工作台" in d0["title"],
                {"nodes": d0["nodes"], "edges": d0["edges"], "cards": d0["cards"], "green": d0["green"], "red": d0["red"],
                 "zoom": round(d0["zoom"], 3), "resource_lib_has_templates": "模板" in d0["resourceLib"] or len(d0["resourceLib"]) > 0,
                 "title": d0["title"].split("\n")[0]})
            shot(page, "01a-design-workbench.png", "自由设计工作台首屏：无限画布卡片/端口/连线 + 左侧设计资源库 + 右侧检查器（真实引擎加载）")

            # 点选画布卡片 → 右侧检查器真实载入该统一体
            page.locator(".dw-node[data-node-id='factor_calc'] .dw-head").click()
            page.wait_for_timeout(250)
            sel = page.evaluate("() => ({id: document.getElementById('f-id').value, label: document.getElementById('wb-active-label').innerText, active: window.__designDebug.view.activeId})")
            rec("01b_design_select_card_loads_inspector", sel.get("id") == "factor_calc" and sel.get("active") == "factor_calc" and "factor_calc" in sel.get("label", ""), sel)

            # 拖拽卡片 → 位置变化并 debounce 写回 /api/workbench/layout
            box = page.locator(".dw-node[data-node-id='factor_calc'] .dw-head").bounding_box()
            before_pos = page.evaluate("() => window.__designDebug.nodes.find(n => n.id === 'factor_calc')")
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + 14)
            page.mouse.down()
            page.mouse.move(box["x"] + box["width"] / 2 + 96, box["y"] + 76, steps=8)
            page.mouse.up()
            page.wait_for_timeout(1100)
            after_pos = page.evaluate("() => window.__designDebug.nodes.find(n => n.id === 'factor_calc')")
            saved_layout = page.evaluate("async () => await (await fetch('/api/workbench/layout')).json()")
            saved_pos = (saved_layout.get("positions") or {}).get("factor_calc")
            moved = bool(after_pos and (abs(after_pos["x"] - before_pos["x"]) > 20 or abs(after_pos["y"] - before_pos["y"]) > 20))
            persisted = bool(saved_pos and abs(float(saved_pos.get("x", 0)) - float(after_pos["x"])) <= 2 and abs(float(saved_pos.get("y", 0)) - float(after_pos["y"])) <= 2)
            rec("01c_design_drag_node_persists_layout", moved and persisted,
                {"before": before_pos, "after": after_pos, "saved_pos": saved_pos, "moved": moved, "persisted": persisted})
            shot(page, "01b-design-dragged.png", "自由画布实测：拖拽 factor_calc 节点，坐标变化且 /api/workbench/layout 已持久化")

            # 缩放按钮真实改变视图
            z0 = page.evaluate("() => window.__designDebug.view.zoom")
            page.click("#dw-zoom-in")
            page.wait_for_timeout(200)
            z1 = page.evaluate("() => window.__designDebug.view.zoom")
            page.click("#dw-fit")
            page.wait_for_timeout(250)
            rec("01d_design_zoom_and_fit", z1 > z0 + 0.02, {"zoom_before": round(z0, 3), "zoom_after": round(z1, 3)})

            # 右键空白 → 菜单 → 新建便签（真实输入并出现在画布）
            notes_before = page.locator(".dw-note").count()
            pt = page.evaluate("""() => { const st = document.getElementById('design-stage'); const r = st.getBoundingClientRect();
                for (let y = r.bottom - 70; y > r.top + 45; y -= 60) for (let x = r.right - 70; x > r.left + 35; x -= 70) {
                    const el = document.elementFromPoint(x, y); if (el === st || el.id === 'design-world') return {x, y}; }
                return {x: r.right - 24, y: r.bottom - 24}; }""")
            page.mouse.click(pt["x"], pt["y"], button="right")
            page.wait_for_timeout(200)
            menu_items = page.locator("#design-context .dw-mi:visible").count()
            note_btn = page.locator("#design-context .dw-mi[data-dw-act='new-note']")
            if note_btn.count():
                note_btn.click()
            else:
                page.keyboard.press("Escape")
                page.click("#dw-add-note")
            page.wait_for_selector("#dw-dialog.open", timeout=3000)
            page.fill("#dw-dlg-input", "效果审核便签：右键/工具栏新建，拖拽可移动")
            page.click("#dw-dlg-ok")
            page.wait_for_timeout(300)
            notes_after = page.locator(".dw-note").count()
            rec("01e_design_right_click_create_note", menu_items >= 5 and notes_after == notes_before + 1,
                {"context_menu_items": menu_items, "notes_before": notes_before, "notes_after": notes_after, "click_point": pt})
            shot(page, "01c-design-context-note.png", "自由画布实测：右键空白出现新建菜单，新建便签真实落入画布")

            # 端口点击自环 → 必须被真实拒绝并给出原因（无后端改动）
            pair = page.evaluate("""() => { for (const n of document.querySelectorAll('.dw-node')) {
                if (n.querySelector('.dw-socket.in') && n.querySelector('.dw-socket.out')) return n.dataset.nodeId; } return null; }""")
            loop_ok = False
            if pair:
                page.locator(f".dw-node[data-node-id=\"{pair}\"] .dw-socket.out").first.click()
                page.wait_for_timeout(150)
                page.locator(f".dw-node[data-node-id=\"{pair}\"] .dw-socket.in").first.click()
                page.wait_for_timeout(200)
                loop_tip = page.locator("#design-tip").inner_text()
                loop_ok = "直接自环必须插入显式延迟统一体" in loop_tip
            rec("01f_design_self_loop_rejected_with_reason", loop_ok, {"node": pair, "tip": page.locator("#design-tip").inner_text()})

            page.click("#wb-new-blank")
            page.wait_for_timeout(250)
            draft0 = page.evaluate("() => ({drafts: window.__designDebug.view.drafts.slice(), cards: document.querySelectorAll('.dw-node.draft').length, id: document.getElementById('f-id').value})")
            rec("02a_design_blank_creates_red_draft_on_canvas", len(draft0["drafts"]) >= 1 and draft0["cards"] >= 1 and draft0["id"] == "blank.op",
                {"drafts": draft0["drafts"], "draft_cards": draft0["cards"], "inspector_id": draft0["id"]})
            vals = {
                "#f-id": instance_id, "#f-fn": "sdk.factor.effect_review", "#f-window": "4",
                "#f-out": "factor.effect_review", "#f-outf": "effect_review", "#f-role": "效果审核新实例",
                "#f-state-fields": "window,last,count", "#f-subscribe": "market.bars", "#f-produce": "factor.effect_review",
                "#f-state-schema": "factor.effect_review", "#f-state-version": "1.0.0", "#f-approval": "human:effect-reviewer",
            }
            for sel, val in vals.items():
                page.fill(sel, val)
            page.select_option("#f-ind", "sma")
            tpl = json.loads(json.dumps(wb.templates()["rolling_indicator"]["stream"]))
            tpl["name"] = "factor.effect_review"
            page.fill("#wb-stream-json", json.dumps(tpl, ensure_ascii=False))
            page.click("#wb-build")
            page.wait_for_timeout(400)
            built = json.loads(page.locator("#wb-body-json").input_value())
            draft_node = page.evaluate("(id) => { const el = document.querySelector('.dw-node[data-node-id=\"' + id + '\"]'); return el ? {id: el.dataset.nodeId, draft: el.dataset.draft, badge: el.querySelector('.dw-badge').innerText, cls: el.className} : null; }", instance_id)
            rec("02b_design_draft_renamed_in_place_red", bool(draft_node) and draft_node.get("draft") == "1" and "草稿" in draft_node.get("badge", ""),
                {"node": draft_node, "drafts": page.evaluate("() => window.__designDebug.view.drafts.slice()")})
            scroll_to(page, "#f-id")
            shot(page, "02-config-form.png", "配置工作台：纯配置表单填写新统一体 effect.review_v1（id/fn/参数/订阅/产出）")
            scroll_to(page, "#wb-body-json")
            shot(page, "02b-config-json.png", "表单 → JSON：新统一体定义与流契约全部来自配置，无手写代码")
            rec("02_new_instance_form_to_json", built.get("id") == instance_id and (built.get("behavior") or {}).get("behavior", (built.get("behavior") or {})).get("indicator") == "sma",
                {"body_id": built.get("id"), "fn": built.get("fn"), "params": built.get("params"), "behavior": built.get("behavior"), "state": built.get("state"), "produce": built.get("produce")})

            with page.expect_response(lambda r: "/api/workbench/validate" in r.url) as ri:
                page.click("#wb-validate")
            vr = ri.value.json(); responses["validate"] = vr; page.wait_for_timeout(250)
            snap_rejected("after_validate")
            scroll_to(page, "#wb-out", "end"); shot(page, "03-config-validated.png", "配置过程 1：阵法 + 色身 + 算子线校验通过（真实界面返回）")
            rec("03_config_validate", vr.get("ok") is True, {k: vr.get(k) for k in ("ok", "stage", "rules", "problems")})

            with page.expect_response(lambda r: "/api/workbench/test" in r.url) as ri:
                page.click("#wb-test")
            tr = ri.value.json(); responses["test"] = tr; page.wait_for_timeout(250)
            snap_rejected("after_test")
            scroll_to(page, "#wb-out", "end"); shot(page, "04-config-tested.png", "配置过程 2：在真实生活环境运行测试（合成 BarEvent，输出计数）")
            rec("04_config_test", tr.get("ok") is True and (tr.get("outputs_count") or 0) > 0,
                {k: tr.get(k) for k in ("ok", "inputs", "outputs_count", "layers", "problems")})

            with page.expect_response(lambda r: "/api/workbench/body" in r.url) as ri:
                page.click("#wb-apply")
            ar = ri.value.json(); responses["apply"] = ar; page.wait_for_timeout(500)
            snap_rejected("after_apply")
            gen_py = art_dir / f"{instance_id}.generated.py"
            cand_py = Path(ar.get("candidate_dir") or "") / "artifacts" / f"{instance_id}.generated.py"
            scroll_to(page, "#wb-out", "end"); shot(page, "05-config-generated.png", "配置过程 3：保存 + 生成候选产物（尚未发布，不进入运行期）")
            rec("05_config_generate_candidate", ar.get("ok") is True and ar.get("pending_publish") is True and not gen_py.exists() and cand_py.exists(),
                {"ok": ar.get("ok"), "pending_publish": ar.get("pending_publish"), "candidate_exists": cand_py.exists(),
                 "active_exists_before_publish": gen_py.exists(), "candidate_py": str(cand_py)})

            frames_before_publish = len(sink.frames)
            page.evaluate("window.__publishClickTs = Date.now()")
            with page.expect_response(lambda r: "/api/workbench/publish" in r.url) as ri:
                page.click("#wb-publish")
            pr = ri.value.json(); responses["publish"] = pr
            snap_rejected("after_publish")
            publish_click_ms = page.evaluate("Date.now() - window.__publishClickTs")
            page.wait_for_timeout(700)
            try:
                page.wait_for_function("(id) => { const el = document.querySelector('.dw-node[data-node-id=\"' + id + '\"]'); return !!el && el.dataset.draft === '0' && !!el.querySelector('.dw-badge.ok'); }", arg=instance_id, timeout=6000)
            except Exception:
                pass
            pub_node = page.evaluate("(id) => { const el = document.querySelector('.dw-node[data-node-id=\"' + id + '\"]'); return el ? {id: el.dataset.nodeId, draft: el.dataset.draft, badge: el.querySelector('.dw-badge').innerText, cls: el.className} : null; }", instance_id)
            rec("06b_design_published_turns_green", bool(pub_node) and pub_node.get("draft") == "0" and "已发布" in pub_node.get("badge", "") and "dw-green" in pub_node.get("cls", ""),
                {"node": pub_node, "drafts": page.evaluate("() => window.__designDebug.view.drafts.slice()")})
            scroll_to(page, "#wb-out", "end"); shot(page, "06-config-published.png", "配置过程 4：审查 + 发布，产物原子切换到运行期并触发热装配（画布草稿转绿=已发布）")
            try:
                page.locator("#design-stage").scroll_into_view_if_needed(); shot(page, "06b-design-published-green.png", "发布后自由画布：新统一体节点已由红色草稿变为绿色已发布")
            except Exception:
                pass
            rec("06_config_publish", pr.get("ok") is True and gen_py.exists() and pr.get("apply_requested") is True,
                {k: pr.get(k) for k in ("ok", "version", "apply_requested", "problems", "rollback_point")})

            # close workbench, enable real observe overlay and highlight the new body on the canvas
            try:
                if page.locator("#observe-toggle").is_visible():
                    page.check("#observe-toggle")
            except Exception:
                pass
            page.click("#wb-head-close")
            page.wait_for_timeout(400)
            try:
                page.evaluate("(id) => { if (window.ProtocolDesignView && window.ProtocolDesignView.highlightNode) return window.ProtocolDesignView.highlightNode(id); return false; }", instance_id)
            except Exception:
                pass
            page.wait_for_timeout(400)

            # real engine operation: timer -> tick_source -> market.bars -> new instance -> factor.effect_review -> sink
            deadline = time.time() + 12.0
            live = engine_probe()
            while time.time() < deadline and (live["counters"].get("in", 0) < 2 or live["counters"].get("out", 0) < 2 or live["state"].get("count", 0) < 2):
                time.sleep(0.2)
                live = engine_probe()
            frames_after = len(sink.frames)
            publish_runtime_sample()
            page.wait_for_timeout(450)
            entot_probe = page.evaluate("() => window.__debugENTOT ? window.__debugENTOT() : null")
            # real workbench refresh pulls /api/debug/entot (N/O/T/U/P/F) produced by the RuntimeSample above
            page.click("#btn-workbench")
            page.wait_for_selector("#wb-overlay", state="visible", timeout=8000)
            page.wait_for_timeout(450)
            try:
                if page.locator("#observe-toggle").is_checked():
                    page.uncheck("#observe-toggle")
                    page.wait_for_timeout(250)
            except Exception:
                pass
            page.locator("#wb-overlay").evaluate("el => el.scrollTop = 0")
            shot(page, "08-engine-workbench-instance.png", "发布后配置工作台：新实例位于资源列表，生成产物显示为可执行 .py")
            side_text = page.locator("#wb-side").inner_text()
            try:
                if not page.locator("#observe-toggle").is_checked():
                    page.check("#observe-toggle")
                    page.wait_for_timeout(300)
            except Exception:
                pass
            page.click("#wb-head-close")
            page.wait_for_timeout(450)
            shot(page, "07-engine-running.png", "系统引擎运作：新实例已被真实引擎装配并消费行情（画布选中 + 只读观测叠加 + 运行帧）")

            rec("07_engine_new_instance_consumes_bars",
                live["in_engine"] and live["counters"].get("in", 0) >= 2 and live["counters"].get("out", 0) >= 2 and live["state"].get("count", 0) >= 2,
                {"before": before_state, "after": live})
            rec("08_engine_frames_advance", frames_after > frames_before_publish,
                {"frames_before_publish": frames_before_publish, "frames_after": frames_after,
                 "delta": frames_after - frames_before_publish,
                 "ws_frames": page.evaluate("(window.__wsFrames || []).length") if page else 0})
            rec("09_ui_instance_visible", instance_id in side_text and "可执行产物齐全" in side_text and "18 个 .py" in side_text,
                {"side_text_has_instance": instance_id in side_text, "has_artifact_count": "可执行产物齐全" in side_text and "18 个 .py" in side_text,
                 "side_text_head": side_text[:180]})
            rec("10_no_engine_errors", errors == [] and apply_results and bool(apply_results[-1].get("ok")), {"errors": errors, "apply_results": apply_results})
            browser.close()
    except Exception as exc:
        errors.append(f"effect_review: {type(exc).__name__}: {exc}")
        rec("99_runner_exception", False, {"error": str(exc)})
    finally:
        stop.set()
        try:
            server.stop()
        except Exception:
            pass
        try:
            shutil.rmtree(tmp, ignore_errors=True)
        except Exception:
            pass

    all_ok = bool(steps) and all(s["ok"] for s in steps) and errors == []
    result: dict[str, Any] = {
        "schema": "v2.effect-review.v1",
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "commit": _git_commit(),
        "instance_id": instance_id,
        "fresh_runtime": {"base_body_count": len(bodies_before), "new_instance_created": instance_id not in bodies_before},
        "config": {"built": built if "built" in locals() else None, "responses": responses},
        "engine": {"before": before_state, "after": live if "live" in locals() else engine_probe(),
                   "frames_before_publish": frames_before_publish if "frames_before_publish" in locals() else None,
                   "frames_after_publish": len(sink.frames),
                   "entot_probe": entot_probe if "entot_probe" in locals() else None,
                   "apply_results": apply_results, "errors": errors},
        "steps": steps,
        "screenshots": shots,
        "meta_rejected": list((getattr(meta, "state", {}) or {}).get("被拦配置", [])),
        "reject_snapshots": reject_snapshots,
        "all_ok": all_ok,
        "note": "效果审核在隔离临时配置/产物目录执行；未修改仓库配置、未签署、未重封锁、未宣告稳定版。临时运行时发布向导中的 human:effect-reviewer 仅为隔离环境测试输入，不写入仓库，也不构成人类稳定版审批。",
    }
    (out_dir / "effect-review.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "EFFECT-REVIEW.html").write_text(build_report_html(result), encoding="utf-8")
    return result


def _git_commit() -> str:
    try:
        import subprocess
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(ROOT), capture_output=True, text=True).stdout.strip()
    except Exception:
        return ""


def build_report_html(result: dict[str, Any]) -> str:
    steps = result.get("steps", [])
    shots = result.get("screenshots", [])
    before = result["engine"]["before"]
    after = result["engine"]["after"]
    cfg = result["config"]
    built = cfg.get("built") or {}
    vr = (cfg.get("responses") or {}).get("validate") or {}
    tr = (cfg.get("responses") or {}).get("test") or {}
    pr = (cfg.get("responses") or {}).get("publish") or {}
    steps_html = "".join(
        f'<div class="step {"ok" if s["ok"] else "bad"}"><span class="num">{i+1:02d}</span>'
        f'<div><b>{html.escape(s["step"])}</b><pre>{html.escape(json.dumps(s.get("detail"), ensure_ascii=False, indent=2)[:900])}</pre></div></div>'
        for i, s in enumerate(steps)
    )
    gallery = []
    for sh in shots:
        p = Path(sh["path"])
        b64 = base64.b64encode(p.read_bytes()).decode("ascii") if p.exists() else ""
        gallery.append(
            f'<figure><img src="data:image/png;base64,{b64}" alt="{html.escape(sh["name"])}">'
            f'<figcaption><b>{html.escape(sh["name"])}</b> · {html.escape(sh["caption"])}</figcaption></figure>'
        )
    flow_arrows = [
        ("Timer 节拍", "1s"),
        ("tick_source", "market.bars"),
        (result["instance_id"], "sdk.factor.effect_review · window=4"),
        ("factor.effect_review", "输出流"),
        ("sink / term.display", f"frames +{max(0, (result['engine'].get('frames_after_publish') or 0) - (result['engine'].get('frames_before_publish') or 0))}"),
    ]
    flow = "".join(
        f'<div class="flow-node"><small>{html.escape(a)}</small><b>{html.escape(b)}</b></div>' + ('<div class="arrow">→</div>' if i < len(flow_arrows) - 1 else '')
        for i, (a, b) in enumerate(flow_arrows)
    )
    state_before = json.dumps(before.get("state", {}), ensure_ascii=False)
    state_after = json.dumps(after.get("state", {}), ensure_ascii=False)
    c_before = json.dumps(before.get("counters", {}), ensure_ascii=False)
    c_after = json.dumps(after.get("counters", {}), ensure_ascii=False)
    last_op = after.get("last_op") or {}
    verdict = "效果审核通过（隔离新实例）" if result.get("all_ok") else "效果审核未通过"
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>统一体系统 v2 · 实机效果审核 · {html.escape(result.get('instance_id',''))}</title>
<style>
:root{{--bg:#08111f;--panel:#111c2f;--panel2:#17253c;--line:#2a3b55;--text:#e8eef8;--muted:#93a6c2;--ok:#34d399;--bad:#f87171;--warn:#fbbf24;--accent:#60a5fa;}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--text);font-family:"Segoe UI","Microsoft YaHei","PingFang SC",sans-serif;line-height:1.55}}
.wrap{{max-width:1280px;margin:0 auto;padding:26px 20px 60px}} header{{background:linear-gradient(135deg,#101d32,#19304f);border:1px solid var(--line);border-radius:16px;padding:22px 26px}}
h1{{margin:4px 0 8px;font-size:27px}} h2{{font-size:18px;margin:0 0 12px}} .muted{{color:var(--muted);font-size:13px}}
.banner{{margin-top:14px;border-radius:12px;padding:13px 16px;border:1px solid {'rgba(52,211,153,.5)' if result.get('all_ok') else 'rgba(248,113,113,.6)'};background:{'rgba(52,211,153,.12)' if result.get('all_ok') else 'rgba(248,113,113,.14)'};font-weight:700;font-size:19px;color:{'#a7f3d0' if result.get('all_ok') else '#fecaca'}}}
.panel{{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-top:16px}}
.kpis{{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;margin-top:14px}} .kpi{{background:var(--panel2);border:1px solid var(--line);border-top:4px solid var(--accent);border-radius:12px;padding:12px}}
.kpi.ok{{border-top-color:var(--ok)}} .kpi.bad{{border-top-color:var(--bad)}} .kpi small{{display:block;color:var(--muted);font-size:11px}} .kpi b{{font-size:18px;word-break:break-word}}
.flow{{display:flex;align-items:stretch;gap:6px;flex-wrap:wrap}} .flow-node{{flex:1 1 160px;background:var(--panel2);border:1px solid var(--line);border-radius:10px;padding:10px 12px}} .flow-node small{{display:block;color:var(--accent);font-size:11px}} .flow-node b{{font-size:13px}} .arrow{{align-self:center;color:var(--warn);font-size:22px}}
.cmp{{display:grid;grid-template-columns:1fr 1fr;gap:12px}} .box{{background:var(--panel2);border:1px solid var(--line);border-radius:10px;padding:12px}} .box h4{{margin:0 0 6px;font-size:12px;color:var(--accent)}} pre{{margin:0;white-space:pre-wrap;font-size:12px;color:#cfe0f7}}
.steps{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}} .step{{display:flex;gap:10px;background:var(--panel2);border-left:4px solid var(--ok);border-radius:10px;padding:10px}} .step.bad{{border-left-color:var(--bad)}}
.num{{font-weight:800;color:var(--muted)}} .step b{{font-size:12.5px}} .step pre{{max-height:150px;overflow:hidden;margin-top:4px;color:var(--muted)}}
.gallery{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}} figure{{margin:0;background:var(--panel2);border:1px solid var(--line);border-radius:12px;overflow:hidden}} figure img{{display:block;width:100%;height:auto;border-bottom:1px solid var(--line)}} figcaption{{padding:9px 12px;font-size:12px;color:var(--muted)}} figcaption b{{color:var(--text)}}
@media(max-width:900px){{.kpis{{grid-template-columns:repeat(2,1fr)}}.steps,.gallery,.cmp{{grid-template-columns:1fr}}}}
</style></head><body><div class="wrap">
<header><div class="muted">UNIFIED SYSTEM V2 · EFFECT-BASED REVIEW · 隔离新实例真实 UI/引擎</div>
<h1>实机效果审核：可视化统一体配置过程 + 可视化引擎运作过程</h1>
<div class="muted">实例 <code>{html.escape(result.get('instance_id',''))}</code> · 候选提交 <code>{html.escape(result.get('commit','')[:7])}</code> · 生成 {html.escape(result.get('generated_at',''))}<br>{html.escape(result.get('note',''))}</div>
<div class="banner">{html.escape(verdict)} · {sum(1 for s in steps if s['ok'])}/{len(steps)} 项真实步骤通过 · 截图 {len(shots)} 张</div></header>
<section class="panel"><h2>一、统一体配置过程（真实 UI 操作链）</h2>
<div class="kpis">
<div class="kpi ok"><small>新实例 ID</small><b>{html.escape(result.get('instance_id',''))}</b></div>
<div class="kpi ok"><small>表单→JSON</small><b>{html.escape(str(built.get('fn','')))}</b></div>
<div class="kpi ok"><small>校验</small><b>ok={html.escape(str(vr.get('ok')))}</b></div>
<div class="kpi ok"><small>生活环境测试</small><b>ok={html.escape(str(tr.get('ok')))} · 输出 {html.escape(str(tr.get('outputs_count')))}</b></div>
<div class="kpi ok"><small>发布版本</small><b>{html.escape(str(pr.get('version') or '—'))}</b></div>
</div>
<p class="muted" style="margin-top:10px">流程严格按真实界面：空白统一体 → 纯配置表单 → 表单转 JSON → 校验 → 生活环境测试 → 生成候选产物 → 审查发布 → 热装配进入引擎。全程不改仓库配置/产物。</p>
</section>
<section class="panel"><h2>二、系统引擎运作过程（真实事件链 + 状态变化）</h2>
<div class="flow">{flow}</div>
<div class="cmp" style="margin-top:14px">
<div class="box"><h4>发布前（新实例尚未进入引擎）</h4><pre>in_engine = {html.escape(str(before.get('in_engine')))}
engine_body_count = {html.escape(str(before.get('engine_body_count')))}
state = {html.escape(state_before)}
counters = {html.escape(c_before)}</pre></div>
<div class="box"><h4>发布后（真实定时源持续驱动）</h4><pre>in_engine = {html.escape(str(after.get('in_engine')))}
engine_body_count = {html.escape(str(after.get('engine_body_count')))}
state = {html.escape(state_after)}
counters = {html.escape(c_after)}
sink_frames: {html.escape(str(result['engine'].get('frames_before_publish')))} → {html.escape(str(result['engine'].get('frames_after_publish')))}</pre></div>
</div>
<div class="box" style="margin-top:12px"><h4>最近一次真实算子调用（engine.op_trace，由主循环产生）</h4><pre>{html.escape(json.dumps({k: last_op.get(k) for k in ('seq','kind','subject','body','stream','state_before','state_after','state_diff','outputs','elapsed_ms')}, ensure_ascii=False, indent=2)[:3000])}</pre></div>
</section>
<section class="panel"><h2>三、逐项真实步骤结果（均来自运行中的 UI / API / 引擎）</h2><div class="steps">{steps_html}</div></section>
<section class="panel"><h2>四、实机截图证据（Chromium 1440×900，按发生顺序）</h2><div class="gallery">{''.join(gallery)}</div></section>
<footer class="muted" style="margin-top:20px;text-align:center">本页为效果证据，不替代人类稳定版审批；审核包仍为 DRAFT / UNSIGNED。</footer>
</div></body></html>"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Effect-based review with fresh unified-body instance")
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT))
    ap.add_argument("--instance-id", default="effect.review_v1")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    result = run(Path(args.out_dir), args.instance_id)
    if args.json:
        print(json.dumps({"all_ok": result["all_ok"], "instance_id": result["instance_id"], "steps": len(result["steps"]),
                          "passed": sum(1 for s in result["steps"] if s["ok"]), "screenshots": len(result["screenshots"]),
                          "engine_before": result["engine"]["before"], "engine_after": result["engine"]["after"]}, ensure_ascii=False, indent=2))
    else:
        print(f"effect review written to {args.out_dir} all_ok={result['all_ok']}")
    return 0 if result["all_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())