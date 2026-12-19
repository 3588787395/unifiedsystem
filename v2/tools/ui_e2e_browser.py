#!/usr/bin/env python3
"""真实浏览器端到端走查（Playwright + Chromium headless）：配置工作台全链路。

流程：启动真实 spawn 引擎 + TerminalServer + Workbench（临时配置副本，不写仓库 config）→ Chromium 打开页面
→ 打开配置工作台 → 表单填入新统一体 probe.ui_r18 → 表单→JSON → 校验 → 测试 → 保存+生成+应用到运行期
→ 审查+发布 → 审计/撤销/重做/搜索/命令面板等 UI 操作 → 运行期引擎真消费新体并出帧。
产出：每步截图、界面返回 JSON、API/引擎状态、生成产物路径与哈希；证据 JSON 落 v2/evidence/ui-e2e-r18/。
"""
from __future__ import annotations
import json, os, shutil, socket, tempfile, threading, time, hashlib, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import sys
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
from v2.meta.config_loader import load_config
from v2.runtime.spawn import spawn
from v2.terminal.server import TerminalServer
from v2.workbench import Workbench, hot_sync

EVID = ROOT / "v2/evidence/ui-e2e-r18"


def free_port() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def main() -> int:
    EVID.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="ui-e2e-r18-"))
    cfg_dir, art_dir = tmp / "config", tmp / "artifacts"
    shutil.copytree(ROOT / "v2/config", cfg_dir); art_dir.mkdir()
    runtime = spawn(clock=lambda: time.time(), config_dir=cfg_dir, artifacts_dir=art_dir)
    engine, meta, sink = runtime["engine"], runtime["meta"], runtime["sink"]
    wb = Workbench(cfg_dir, art_dir, meta=meta)
    stop = threading.Event(); errors = []
    def on_apply():
        try:
            hot_sync(runtime)
            engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", runtime["config"], time.time()))
        except Exception as e:
            errors.append(f"on_apply: {type(e).__name__}: {e}")
    port = free_port()
    server = TerminalServer(sink, port=port, workbench=wb, on_apply=on_apply).start()
    sink.bind_source(meta)
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", runtime["config"], time.time()))
    def loop():
        while not stop.is_set():
            try: engine.tick(); engine.deliver()
            except Exception as e: errors.append(f"loop: {type(e).__name__}: {e}"); break
            time.sleep(0.03)
    th = threading.Thread(target=loop, daemon=True); th.start()
    steps = []; shots = []; responses = {}
    def shot(page, name):
        p = EVID / name; page.screenshot(path=str(p), full_page=False); shots.append(str(p.relative_to(ROOT)))
    def rec(name, ok, detail=None):
        steps.append({"step": name, "ok": bool(ok), "detail": detail})
    from playwright.sync_api import sync_playwright
    url = f"http://127.0.0.1:{port}/?ws={port+1}"
    try:
        with sync_playwright() as pw:
            exe = next((x for x in [os.environ.get("CHROMIUM_PATH", ""), "/usr/local/bin/chromium", shutil.which("chromium") or "", shutil.which("chromium-browser") or "", shutil.which("google-chrome") or ""] if x and Path(x).exists()), None)
            browser = pw.chromium.launch(executable_path=exe, headless=True, args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"])
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            console_errors = []
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.goto(url, wait_until="networkidle", timeout=30000)
            page.wait_for_timeout(800)
            rec("01_page_load_canvas", page.locator("#c").is_visible() and page.locator("#btn-workbench").is_visible(), page.locator("#hud").inner_text())
            shot(page, "01-canvas.png")
            # 打开配置工作台
            page.click("#btn-workbench")
            page.wait_for_selector("#wb-overlay", state="visible", timeout=8000)
            page.wait_for_timeout(500)
            side_text = page.locator("#wb-side").inner_text()
            rec("02_open_workbench", "配置工作台" in page.locator("#wb-head").inner_text() and len(side_text) > 0, side_text[:160])
            # 空白统一体起步 + 任意命名（WB1/WB4）
            page.click("#wb-new-blank"); page.wait_for_timeout(200)
            blank_id = page.locator("#f-id").input_value(); blank_json = json.loads(page.locator("#wb-body-json").input_value())
            rec("02b_blank_body_named_template", blank_id == "blank.op" and blank_json.get("id") == "blank.op" and blank_json.get("role") != "", {"id": blank_id, "role": blank_json.get("role")})
            # 填表单：纯配置新统一体
            vals = {"#f-id": "probe.ui_r18", "#f-fn": "sdk.factor.ui_r18", "#f-window": "5", "#f-out": "factor.ui_r18", "#f-outf": "ui_r18", "#f-role": "浏览器E2E测试体", "#f-state-fields": "window,last,count", "#f-subscribe": "market.bars", "#f-produce": "factor.ui_r18", "#f-state-schema": "factor.ui_r18", "#f-state-version": "1.0.0"}
            for sel, v in vals.items():
                page.fill(sel, v)
            page.select_option("#f-ind", "sma")
            tpl_stream = json.loads(json.dumps(wb.templates()["rolling_indicator"]["stream"]))
            tpl_stream["name"] = "factor.ui_r18"
            page.fill("#wb-stream-json", json.dumps(tpl_stream, ensure_ascii=False))
            page.click("#wb-build"); page.wait_for_timeout(400)
            built = json.loads(page.locator("#wb-body-json").input_value())
            built_clean = json.loads(json.dumps(built))
            rec("03_form_to_json", built.get("id") == "probe.ui_r18" and built.get("behavior", {}).get("indicator") == "sma" and built.get("behavior", {}).get("window") == 5 and built.get("state", {}).get("schema") == "factor.ui_r18" and "window" in (built.get("state", {}).get("fields") or []), {"behavior": built.get("behavior"), "produce": built.get("produce"), "state": built.get("state")})
            # 表单承载 timer / children（H7/WB4/WB6；不持久化到最终 probe，仅验证 UI→JSON）
            page.fill("#f-timer", "5,tick"); page.click("#wb-build"); page.wait_for_timeout(120)
            built_timer = json.loads(page.locator("#wb-body-json").input_value())
            page.fill("#f-children", "child.demo"); page.click("#wb-build"); page.wait_for_timeout(120)
            built_child = json.loads(page.locator("#wb-body-json").input_value())
            rec("03b_timer_and_children_forms", bool(built_timer.get("timer")) and built_timer["timer"][0].get("kind") == "tick" and any((c or {}).get("id") == "child.demo" or c == "child.demo" for c in (built_child.get("children") or [])), {"timer": built_timer.get("timer"), "children": built_child.get("children")})
            # 恢复不带 timer/children 的最终 probe 定义，供后续生成/发布
            page.fill("#f-timer", ""); page.fill("#f-children", "")
            page.fill("#wb-body-json", json.dumps(built_clean, ensure_ascii=False, indent=2)); page.wait_for_timeout(120)
            built = built_clean
            # 校验
            with page.expect_response(lambda r: "/api/workbench/validate" in r.url) as ri: page.click("#wb-validate")
            vr = ri.value.json(); responses["validate"] = vr; page.wait_for_timeout(200)
            rec("04_validate", vr.get("ok") is True, {k: vr.get(k) for k in ("ok", "problems")})
            shot(page, "02-validated.png")
            # 测试
            with page.expect_response(lambda r: "/api/workbench/test" in r.url) as ri: page.click("#wb-test")
            tr = ri.value.json(); responses["test"] = tr; page.wait_for_timeout(200)
            rec("05_test", tr.get("ok") is True and (tr.get("outputs_count") or 0) > 0, {k: tr.get(k) for k in ("ok", "outputs_count", "problems")})
            # 保存+生成+应用到运行期
            with page.expect_response(lambda r: "/api/workbench/body" in r.url) as ri: page.click("#wb-apply")
            ar = ri.value.json(); responses["apply"] = ar; page.wait_for_timeout(600)
            gen_py = art_dir / "probe.ui_r18.generated.py"; gen_txt = art_dir / "probe.ui_r18.generated.txt"
            rec("06_apply_generate", ar.get("ok") is True and gen_py.exists() and "def build(params=None):" in gen_py.read_text(encoding="utf-8"), {"ok": ar.get("ok"), "generated_py": str(gen_py), "exists": gen_py.exists()})
            shot(page, "03-applied.png")
            # 发布
            with page.expect_response(lambda r: "/api/workbench/publish" in r.url) as ri: page.click("#wb-publish")
            pr = ri.value.json(); responses["publish"] = pr; page.wait_for_timeout(300)
            rec("07_publish", pr.get("ok") is True, {k: pr.get(k) for k in ("ok", "problems")})
            # 工作台搜索/命令面板/审计
            with page.expect_response(lambda r: "/api/workbench/audit" in r.url) as ri: page.click("#wb-audit")
            au = ri.value.json(); responses["audit"] = au
            rec("08_audit_timeline", au.get("ok") is True, {"ok": au.get("ok"), "entries": len(au.get("entries", au.get("timeline", [])) or [])})
            before_undo = page.locator("#wb-body-json").input_value()
            page.fill("#f-role", "撤销测试临时角色"); page.click("#wb-build"); page.wait_for_timeout(150)
            changed_json = page.locator("#wb-body-json").input_value()
            autosaved = page.evaluate("localStorage.getItem('wb-autosave')") or ""
            page.click("#wb-undo"); page.wait_for_timeout(200); after_undo = page.locator("#wb-body-json").input_value()
            page.click("#wb-redo"); page.wait_for_timeout(200); after_redo = page.locator("#wb-body-json").input_value()
            page.fill("#f-role", "浏览器E2E测试体"); page.click("#wb-build"); page.wait_for_timeout(120)
            rec("09_undo_redo_ui", after_undo == before_undo and after_redo == changed_json and "撤销测试临时角色" in autosaved, {"undo_restored": after_undo == before_undo, "redo_restored": after_redo == changed_json, "autosave": "撤销测试临时角色" in autosaved})
            # 隐藏底部面板（审计打开后会遮挡下方控件）继续专项交互
            page.evaluate("document.getElementById('bottom-panel').style.display='none'")
            # 协作评论
            page.fill("#f-collab-text", "R19 browser E2E comment")
            with page.expect_response(lambda r: "/api/workbench/collab" in r.url) as ri: page.click("#wb-collab")
            cr = ri.value.json(); responses["collab"] = cr; page.wait_for_timeout(150)
            rec("11_collab_comment", cr.get("ok") is True, {k: cr.get(k) for k in ("ok", "problems")})
            # 表达式试算
            page.fill("#expr-input", "(3+5)*2")
            with page.expect_response(lambda r: "/api/workbench/expr" in r.url) as ri: page.click("#expr-run")
            er = ri.value.json(); responses["expr"] = er; page.wait_for_timeout(150)
            expr_text = page.locator("#expr-result").inner_text()
            rec("12_expr_eval", er.get("ok") is True and "16" in expr_text, {"ok": er.get("ok"), "result": er.get("result"), "ui": expr_text[:80]})
            # DSL 导出
            with page.expect_response(lambda r: "/api/workbench/dsl" in r.url) as ri: page.click("#dsl-export")
            dr = ri.value.json(); responses["dsl"] = dr; page.wait_for_timeout(150)
            dsl_text = page.locator("#dsl-text").input_value()
            rec("13_dsl_export", dr.get("ok") is True and "probe.ui_r18" in dsl_text, {"ok": dr.get("ok"), "chars": len(dsl_text)})
            # 命令面板全局搜索并定位刚建的体
            page.click("#cmd-palette-btn"); page.wait_for_selector("#cmd-overlay", state="visible", timeout=3000)
            page.fill("#cmd-input", "probe.ui_r18"); page.wait_for_timeout(200)
            hits = page.locator(".cmd-hit")
            rec("14_command_palette_search", hits.count() >= 1, {"hits": hits.count()})
            if hits.count() >= 1:
                hits.first.click(); page.wait_for_timeout(250)
            rec("15_command_palette_locate", "已定位 probe.ui_r18" in page.locator("#wb-out").inner_text(), page.locator("#wb-out").inner_text()[:100])
            # 层/布局
            page.fill("#layer-name", "E2E层")
            with page.expect_response(lambda r: "/api/workbench/layout" in r.url) as ri: page.click("#layer-add")
            lr = ri.value.json(); responses["layout"] = lr; page.wait_for_timeout(350)
            # 加层后可删除层（WB2：层/泳道为可选视觉组织）
            del_btn = page.locator("#layer-list button[data-del-layer='E2E层']")
            del_ok = False
            if del_btn.count():
                with page.expect_response(lambda r: "/api/workbench/layout" in r.url) as ri: del_btn.first.click()
                del_ok = ri.value.json().get("ok") is True
            rec("16_layout_add_layer", lr.get("ok") is True and del_ok, {**{k: lr.get(k) for k in ("ok", "problems")}, "delete_layer_ok": del_ok})
            # 重构记录
            page.fill("#f-ref-reason", "R19 E2E refactor record")
            with page.expect_response(lambda r: "/api/workbench/refactor" in r.url) as ri: page.click("#wb-refactor")
            rr = ri.value.json(); responses["refactor"] = rr; page.wait_for_timeout(150)
            rec("17_refactor_record", rr.get("ok") is True, {k: rr.get(k) for k in ("ok", "problems")})
            # AI 提案后拒绝：AI 只能提案，不能绕过校验直接写产物
            page.fill("#ai-prompt", "sma")
            with page.expect_response(lambda r: "/api/workbench/ai_propose" in r.url) as ri: page.click("#ai-propose")
            ai = ri.value.json(); responses["ai_propose"] = ai; page.wait_for_timeout(150)
            page.click("#ai-reject"); page.wait_for_timeout(150)
            rec("18_ai_propose_and_reject", ai.get("ok") is True and "已拒绝" in page.locator("#ai-proposal").inner_text(), {"ok": ai.get("ok"), "text": page.locator("#ai-proposal").inner_text()[:80]})
            # 19 一键修复/校验建议（H9）
            with page.expect_response(lambda r: "/api/workbench/autofix" in r.url) as ri: page.click("#wb-autofix")
            af = ri.value.json(); responses["autofix"] = af; page.wait_for_timeout(120)
            rec("19_autofix", af.get("ok") is True, {k: af.get(k) for k in ("ok", "fixed_streams", "problems")})
            # 20 生成物预览/哈希/只读标记（H11）
            with page.expect_response(lambda r: "/api/workbench/artifact" in r.url) as ri: page.click("#wb-preview")
            pv = ri.value.json(); responses["artifact_preview"] = pv; page.wait_for_timeout(120)
            rec("20_artifact_preview_hash", pv.get("ok") is True and bool(pv.get("hash") or pv.get("code_hash") or pv.get("artifact")), {"ok": pv.get("ok"), "hash": pv.get("hash"), "keys": sorted(pv.keys())[:12]})
            # 21 只读观测叠加默认关闭并可切换（WB12）
            obs_before = page.locator("#observe-overlay").is_visible()
            page.check("#observe-toggle"); page.wait_for_timeout(150)
            obs_after = page.locator("#observe-overlay").is_visible()
            page.uncheck("#observe-toggle"); page.wait_for_timeout(100)
            rec("21_observe_overlay_readonly_toggle", (not obs_before) and obs_after, {"before": obs_before, "after": obs_after})
            # 22 底部面板八个页签与状态栏（H19/H20）
            page.evaluate("document.getElementById('bottom-panel').style.display='block'")
            tab_texts = {}
            for tab in ("issues", "tests", "diff", "artifacts", "timers", "snapshot", "audit", "collab"):
                page.click(f"#bottom-panel button[data-tab='{tab}']"); page.wait_for_timeout(120)
                tab_texts[tab] = page.locator("#bottom-content").inner_text()[:120]
            sb = page.locator("#status-bar").inner_text()
            rec("22_bottom_tabs_and_status_bar", all(bool(v) for v in tab_texts.values()) and ("校验:" in sb and "测试:" in sb and "生成哈希:" in sb), {"tabs": list(tab_texts), "status": sb[:160]})
            # 23 侧栏/底栏面板折叠与恢复（H22）
            page.click("#btn-collapse-side"); page.wait_for_timeout(100); hidden_side = not page.locator("#wb-side").is_visible()
            page.click("#btn-collapse-side"); page.wait_for_timeout(100); shown_side = page.locator("#wb-side").is_visible()
            rec("23_panel_collapse_restore", hidden_side and shown_side, {"hidden": hidden_side, "shown": shown_side})
            # 25 非法自环连线必须被拒绝并定位（WB3）
            page.fill("#edge-from", "probe.ui_r18"); page.fill("#edge-to", "probe.ui_r18"); page.fill("#edge-stream", "edge.self")
            with page.expect_response(lambda r: "/api/workbench/edge" in r.url) as ri: page.click("#edge-add")
            edge_r = ri.value.json(); responses["edge_self_loop"] = edge_r; page.wait_for_timeout(120)
            rec("25_invalid_self_loop_edge_rejected", edge_r.get("ok") is False and any(p.get("rule") == "WB3" for p in (edge_r.get("problems") or [])), {k: edge_r.get(k) for k in ("ok", "problems")})
            # 26 next_trigger 只读展示存在（H7/WB6 界面侧）
            ntg = page.locator("#next-trigger").inner_text()
            rec("26_next_trigger_readonly_display", ntg is not None and len(ntg) >= 2, {"next_trigger_text": ntg[:120]})
            shot(page, "05-extended-controls.png")
            # 关闭工作台，检查运行期引擎与画布帧
            page.click("#wb-head-close"); page.wait_for_timeout(700)
            alive = "probe.ui_r18" in engine.bodies
            frames = len(sink.frames)
            rec("10_engine_consumes_new_body", alive and frames > 0, {"in_engine": alive, "sink_frames": frames, "config_digest": runtime.get("config_digest") if isinstance(runtime, dict) else None})
            shot(page, "04-canvas-after-apply.png")
            # 24 删除统一体：真实 UI 按钮 → 引擎热同步移除 → 画布/卡片消失
            page.click("#btn-workbench"); page.wait_for_selector("#wb-overlay", state="visible", timeout=8000); page.wait_for_timeout(400)
            sel_id = page.locator("#f-id").input_value()
            with page.expect_response(lambda r: "/api/workbench/definitions" in r.url) as ri: page.click("#wb-delete")
            dl = ri.value.json(); responses["delete"] = dl; page.wait_for_timeout(900)
            gone = "probe.ui_r18" not in engine.bodies
            rec("24_delete_removes_from_engine", sel_id == "probe.ui_r18" and dl.get("ok") is True and gone, {"selected": sel_id, "ok": dl.get("ok"), "gone": gone, "apply_requested": dl.get("apply_requested")})
            page.click("#wb-head-close"); page.wait_for_timeout(600)
            shot(page, "06-canvas-after-delete.png")
            browser.close()
    except Exception as e:
        rec("exception", False, f"{type(e).__name__}: {e}")
    finally:
        stop.set(); time.sleep(0.15)
        try: server.stop()
        except Exception: pass
        shutil.rmtree(tmp, ignore_errors=True)
    ok = all(s["ok"] for s in steps) and not errors
    out = {"evidence": "UI-BROWSER-E2E-R18", "url": url, "headless_chromium": "/usr/local/bin/chromium", "all_ok": ok,
           "steps": steps, "screenshots": shots, "responses_summary": {k: {kk: v.get(kk) for kk in ("ok", "outputs_count", "hash", "problems") if kk in v} for k, v in responses.items()},
           "engine_errors": errors}
    out["summary_sha256"] = hashlib.sha256(json.dumps(out, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    (EVID / "ui-e2e-evidence.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"all_ok": ok, "steps": [(s["step"], s["ok"]) for s in steps], "errors": errors}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
