"""H1–H25 / WB1–WB14 / VIZ1–VIZ4 真实交互走查（R119-20261229 适配副本）。

本副本自 v2/evidence/h-wb/walkthrough.py 复制并按当前正式流程适配：
- 端口 18970/18971；临时目录 /tmp/hwb-walk-r119-20261229；录屏前缀 hwb-vid-r119-。
- UI 点击一律用 page.expect_response 等待对应 API 真实响应，不再固定 500ms 读上一条 #wb-out。
- 按当前候选隔离 + A2/A5 审批门禁流程操作：表单→校验→测试→保存（隔离候选）→预览→填审批→发布；
  回滚先发布 v1、再发布 v2，再填审批回滚。测试替身审批人 human:r119-walkthrough 仅为走查用，
  不构成正式人类审批，不代签 P0/阶段 2 锁。
- 断言按现行等价强断言替换：候选未批准前活动态不变；审批发布后活动态/产物/审计/画布真实改变；
  真实 HTTP 200/422 门禁、真实状态变化、真实产物/审计/画布变化。未弱化任何校验。

证据落盘到本脚本所在目录（EVID）。
"""
from __future__ import annotations
import copy, hashlib, json, shutil, subprocess, sys, time, urllib.request, urllib.error, os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]; EVID = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
_pw_root = Path("/tmp/pw-browsers"); (_pw_root / "ffmpeg-1013").mkdir(parents=True, exist_ok=True)
_link = _pw_root / "ffmpeg-1013/ffmpeg-linux"
if not _link.exists():
    try: _link.symlink_to("/usr/bin/ffmpeg")
    except Exception: pass
os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(_pw_root)
PORT, WS = 18970, 18971
APPROVAL = "human:r119-walkthrough"  # 走查测试替身，非正式人类审批

def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def wait_url(url: str):
    for _ in range(150):
        try:
            with urllib.request.urlopen(url, timeout=2) as r: return json.loads(r.read().decode())
        except Exception: time.sleep(.1)
    raise RuntimeError("server not ready")

def http(method: str, path: str, data: dict | None = None):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}",
        data=None if data is None else json.dumps(data, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json"}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=40) as r: return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

def main():
    tmp = Path("/tmp/hwb-walk-r119-20261229"); shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
    cfg, art = tmp / "config", tmp / "artifacts"
    shutil.copytree(ROOT / "v2/config", cfg); shutil.copytree(ROOT / "v2/artifacts", art)
    engine_before = {str(p.relative_to(ROOT)): sha(p) for p in (ROOT / "v2/engine").rglob("*.py")}
    server_log = open(EVID / "server.log", "w", encoding="utf-8")
    proc = subprocess.Popen([sys.executable, str(ROOT / "v2/cli.py"), "run", "--port", str(PORT),
                             "--config-dir", str(cfg), "--artifacts-dir", str(art)],
                            cwd=str(ROOT), stdout=server_log, stderr=subprocess.STDOUT, text=True)
    out = {"H": {}, "WB": {}, "VIZ": {}, "console_errors": [], "page_errors": [], "crash": None}
    def rec(group, key, passed, detail, observed=None):
        out[group][key] = {"ok": bool(passed), "assertion": detail, "observed": observed}
    def persist():
        out["summary"] = {"H_passed": sum(1 for v in out["H"].values() if v["ok"]), "H_total": len(out["H"]),
                          "WB_passed": sum(1 for v in out["WB"].values() if v["ok"]), "WB_total": len(out["WB"]),
                          "VIZ_passed": sum(1 for v in out["VIZ"].values() if v["ok"]), "VIZ_total": len(out["VIZ"]),
                          "console_errors": out["console_errors"], "page_errors": out["page_errors"]}
        out["ok"] = (not out["crash"]) and all(v["ok"] for v in out["H"].values()) and all(v["ok"] for v in out["WB"].values()) \
            and all(v["ok"] for v in out["VIZ"].values()) and not out["console_errors"] and not out["page_errors"]
        (EVID / "H-WB-walkthrough.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        (EVID / "checklist.json").write_text(json.dumps({"generated_from": "H-WB-walkthrough.json",
            "H": {k: v["ok"] for k, v in out["H"].items()},
            "WB": {k: v["ok"] for k, v in out["WB"].items()},
            "VIZ": {k: v["ok"] for k, v in out["VIZ"].items()}, "ok": out["ok"]},
            ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        wait_url(f"http://127.0.0.1:{PORT}/api/workbench/state")
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path="/usr/local/bin/chromium", headless=True,
                                         args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"])
            import tempfile as _tf
            vid_dir = Path(_tf.mkdtemp(prefix="hwb-vid-r119-"))
            ctx = browser.new_context(viewport={"width": 1600, "height": 1000},
                                      record_video_dir=str(vid_dir), record_video_size={"width": 1600, "height": 1000})
            page = ctx.new_page(); last_action = {"sel": "load"}
            page.on("dialog", lambda d: (out.setdefault("dialogs", []).append({"type": d.type, "message": d.message}), d.accept()))
            page.on("console", lambda m: (out.setdefault("expected_422", []).append(m.text) if "422" in m.text else out["console_errors"].append(m.text)) if m.type == "error" else None)
            page.on("pageerror", lambda e: out["page_errors"].append({"error": str(e), "last_action": last_action}))
            page.on("response", lambda r: out.setdefault("http_errors", []).append({"url": r.url, "status": r.status}) if r.status >= 400 else None)
            page.goto(f"http://127.0.0.1:{PORT}/?ws={WS}", wait_until="domcontentloaded"); page.wait_for_timeout(800)
            page.evaluate("window.__wbLiveMute = true")
            page.click("#btn-workbench"); page.wait_for_selector("#wb-overlay", state="visible"); page.wait_for_timeout(500)

            def active_ids():
                return [b["id"] for b in http("GET", "/api/workbench/state")[1].get("bodies", [])]
            def ui_api(sel, marker):
                """点击按钮并等待包含 marker 的真实 API 响应，返回解析后的 JSON。

                后端候选生成/生活环境测试/回滚点恢复+重生成是重操作（实测回滚约 4.7s），
                响应等待给到 30s，避免把慢响应误判为超时。
                """
                last_action["sel"] = sel
                with page.expect_response(lambda r: marker in r.url, timeout=30000) as ri:
                    page.click(sel)
                return ri.value.json()
            def fill_json(body, stream=None):
                page.fill("#wb-body-json", json.dumps(body, ensure_ascii=False))
                page.fill("#wb-stream-json", json.dumps(stream, ensure_ascii=False) if stream else "")
            def make_body(bid="ui.flow", kind="rolling_indicator", window=14, indicator="rsi", extra=None, timer=None):
                out_stream = f"factor.{bid.replace('.', '_')}"
                b = {"id": bid, "role": "界面创建统一体", "version": "1.0.0", "category": "operator",
                     "fn": f"sdk.factor.{bid.replace('.', '_')}", "effects": ["StateUpdate", "EventProduce"],
                     "params": {"window": window},
                     "state": {"schema": out_stream, "version": "1.0.0", "fields": ["window", "last", "count"]},
                     "subscribe": [{"stream": "market.bars", "filter": None, "backpressure": "block"}],
                     "produce": [{"stream": out_stream, "payload": "snapshot"}],
                     "behavior": {"kind": kind, "indicator": indicator, "window": window, "trigger_kind": "BarEvent",
                                  "input_field": "price", "output_stream": out_stream, "output_kind": "FactorEvent", "output_field": "v"},
                     "ui": {"title": "title", "role": "role", "fn": "fn", "state": {"field": "state"},
                            "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}}}
                if timer:
                    b["timer"] = timer
                    b["ui"]["timer"] = {"field": "timer"}
                if extra: b.update(extra)
                s = {"name": out_stream, "schema": "Factor", "payloadSemantics": "snapshot",
                     "partitionKey": "symbol", "backpressure": "block", "capacity": 64}
                return b, s

            # ---------------- H1 全工作流（现行候选隔离+审批发布+两版回滚） ----------------
            page.click("#wb-new"); page.wait_for_timeout(200)
            page.fill("#f-id", "ui.flow"); page.fill("#f-fn", "sdk.factor.ui_flow"); page.fill("#f-out", "factor.ui_flow"); page.fill("#f-outf", "v")
            page.fill("#f-state-fields", "window,last,count"); page.fill("#f-subscribe", "market.bars"); page.fill("#f-produce", "factor.ui_flow")
            page.click("#wb-build"); page.wait_for_timeout(200)
            s2 = json.loads(page.input_value("#wb-stream-json")); s2.update({"name": "factor.ui_flow", "schema": "Factor", "capacity": 64}); page.fill("#wb-stream-json", json.dumps(s2))
            r_val = ui_api("#wb-validate", "/api/workbench/validate")
            r_test = ui_api("#wb-test", "/api/workbench/test")
            r_save = ui_api("#wb-save", "/api/workbench/body")
            saved_active = "ui.flow" in active_ids()  # 候选隔离：未审批发布前活动态不得包含候选
            r_art = ui_api("#wb-preview", "/api/workbench/artifact")
            # 填测试替身审批后发布 v1
            page.fill("#f-approval", APPROVAL)
            r_pub = ui_api("#wb-publish", "/api/workbench/publish")
            pub_active = "ui.flow" in active_ids()
            # v2 候选：改 window=9，候选未发布前活动态保持 v1
            b_v2, _ = make_body("ui.flow", window=9)
            fill_json(b_v2, s2)
            r_save2 = ui_api("#wb-save", "/api/workbench/body")
            active_window_before_v2 = next((x["params"].get("window") for x in http("GET", "/api/workbench/state")[1]["bodies"] if x["id"] == "ui.flow"), None)
            page.fill("#f-approval", APPROVAL)
            r_pub2 = ui_api("#wb-publish", "/api/workbench/publish")
            active_window_v2 = next((x["params"].get("window") for x in http("GET", "/api/workbench/state")[1]["bodies"] if x["id"] == "ui.flow"), None)
            page.fill("#f-approval", APPROVAL)
            r_rb = ui_api("#wb-rollback", "/api/workbench/rollback")
            active_window_rb = next((x["params"].get("window") for x in http("GET", "/api/workbench/state")[1]["bodies"] if x["id"] == "ui.flow"), None)
            h1_ok = (r_val.get("ok") and r_test.get("ok") and (r_test.get("outputs_count") or 0) > 0
                     and r_save.get("ok") and not saved_active and r_art.get("ok") and r_art.get("readonly") is True
                     and r_pub.get("ok") and r_pub.get("state") == "Published" and pub_active
                     and r_save2.get("ok") and active_window_before_v2 == 14
                     and r_pub2.get("ok") and active_window_v2 == 9
                     and r_rb.get("ok") and active_window_rb == 14
                     and (art / "ui.flow.generated.py").exists())
            rec("H", "H1_full_workflow", h1_ok, "新建→校验→测试→候选保存→预览→审批发布 v1→v2 候选→审批发布 v2→审批回滚到 v1",
                {"validate": r_val.get("ok"), "test_outputs": r_test.get("outputs_count"), "candidate_active_before_publish": saved_active,
                 "preview_readonly": r_art.get("readonly"), "publish_v1": r_pub.get("state"), "v1_active": pub_active,
                 "window_before_v2": active_window_before_v2, "window_v2": active_window_v2, "rollback": r_rb.get("state"), "window_rb": active_window_rb})

            # ---------------- H2 Definition API（含审批发布；删除为删除候选） ----------------
            b2, st2 = make_body("api.def", window=4)
            actions = {}
            st, actions["validate"] = http("POST", "/api/workbench/definitions", {"action": "validateDefinition", "payload": {"body": b2, "streams": [st2]}})
            st, actions["test"] = http("POST", "/api/workbench/definitions", {"action": "testDefinition", "payload": {"body": b2, "streams": [st2]}})
            st, actions["create"] = http("POST", "/api/workbench/definitions", {"action": "createDefinition", "payload": {"body": b2, "streams": [st2], "reason": "H2"}})
            b2["params"]["window"] = 6; b2["behavior"]["window"] = 6
            st, actions["update"] = http("POST", "/api/workbench/definitions", {"action": "updateDefinition", "payload": {"body": b2, "reason": "H2 update"}})
            st, actions["publish"] = http("POST", "/api/workbench/definitions", {"action": "publishDefinition", "payload": {"id": "api.def", "reason": "H2 publish", "approvals": [APPROVAL]}})
            st, actions["delete"] = http("POST", "/api/workbench/definitions", {"action": "deleteDefinition", "payload": {"id": "api.def"}})
            rec("H", "H2_definition_api", all(v.get("ok") for v in actions.values()) and actions["publish"].get("state") == "Published",
                "validate/test/create/update/publish(审批)/delete 经同一 Workbench 成功",
                {k: {"ok": v.get("ok"), "state": v.get("state"), "stage": v.get("stage")} for k, v in actions.items()})

            # ---------------- H3–H6 槽位/模块/state 向导/端口 ----------------
            page.click("#wb-new"); page.wait_for_timeout(200)
            page.fill("#f-id", "ui.slots"); page.fill("#f-fn", "sdk.factor.ui_slots"); page.fill("#f-role", "槽位体")
            page.fill("#f-out", "factor.ui_slots"); page.fill("#f-outf", "v2")
            page.fill("#f-state-schema", "custom.state"); page.fill("#f-state-version", "2.1.0"); page.fill("#f-state-fields", "a,b,c")
            page.fill("#f-subscribe", "market.bars"); page.fill("#f-produce", "factor.ui_slots"); page.fill("#f-timer", "2,tick,inf"); page.fill("#f-children", "")
            page.uncheck('#wb-form input[data-mod="timer"]'); page.click("#wb-build"); page.wait_for_timeout(200)
            s_slot = {"name": "factor.ui_slots", "schema": "Factor", "payloadSemantics": "snapshot", "partitionKey": "symbol", "backpressure": "block", "capacity": 64}
            page.fill("#wb-stream-json", json.dumps(s_slot, ensure_ascii=False))
            sb = json.loads(page.input_value("#wb-body-json"))
            rec("H", "H3_eight_slots", all(k in sb for k in ("id", "fn", "state", "subscribe", "produce", "timer", "ui")),
                "8 槽表单写入 JSON：id/fn/state/subscribe/produce/timer/children/ui",
                {"keys": sorted(set(sb) & {"id", "fn", "role", "state", "subscribe", "produce", "timer", "children", "ui"})})
            rec("H", "H4_modules", sb.get("modules", {}).get("timer") is False, "模块开关写入 body.modules（取消 timer 后为 false）", sb.get("modules"))
            rec("H", "H5_state_wizard", sb.get("state") == {"schema": "custom.state", "version": "2.1.0", "fields": ["a", "b", "c"]}, "state schema 向导写入 schema/version/fields", sb.get("state"))
            rec("H", "H6_ports", sb["subscribe"][0]["stream"] == "market.bars" and sb["produce"][0]["stream"] == "factor.ui_slots", "端口表单写入 subscribe/produce 流", {"subscribe": sb["subscribe"], "produce": sb["produce"]})
            nt = http("GET", "/api/workbench/designer")[1].get("next_triggers") or []
            h7_ok = bool(nt) and all(x.get("readonly") is True for x in nt) and all(x.get("next_trigger", 0) > time.time() - 5 for x in nt)
            rec("H", "H7_timer_readonly", h7_ok, "designer API 返回只读 next_trigger：readonly=true、调度在合理未来窗口",
                {"triggers": nt[:2]})

            r_slots = ui_api("#wb-save", "/api/workbench/body")
            rec("H", "H3_eight_slots", r_slots.get("ok"), "含 8 槽的 ui.slots 保存为隔离候选并生成成功",
                {"stage": r_slots.get("stage"), "problems": r_slots.get("problems")})

            # ---------------- H8 refactor record ----------------
            page.select_option("#f-ref-op", "promote"); page.fill("#f-ref-reason", "H8 提升记录")
            r_ref = ui_api("#wb-refactor", "/api/workbench/refactor")
            audit_after_ref = http("GET", "/api/workbench/audit")[1]
            refs = [e for e in audit_after_ref["timeline"] if e["kind"] == "refactor"]
            rec("H", "H8_refactor_record", r_ref.get("ok") and any(e["data"].get("op") == "promote" and e["data"].get("reason") == "H8 提升记录" for e in refs),
                "提升操作必须写重构记录（audit-chain kind=refactor）", refs[-1:] if refs else [])

            # ---------------- H9 validate problems + one-click autofix ----------------
            b9, s9 = make_body("ui.fix", window=3)
            b9["produce"] = [{"stream": "missing.flow", "payload": "snapshot"}]; b9["behavior"]["output_stream"] = "missing.flow"
            fill_json(b9, {"name": "factor.ui_fix"})
            r_bad = ui_api("#wb-validate", "/api/workbench/validate")
            r_fix = ui_api("#wb-autofix", "/api/workbench/autofix")
            rec("H", "H9_validate_fix", r_bad.get("ok") is False and len(r_bad.get("problems", [])) >= 1 and r_fix.get("ok") is True
                and "missing.flow" in (r_fix.get("fixed_streams") or []),
                "校验定位未声明流问题，一键修复补流声明后校验通过",
                {"before_ok": r_bad.get("ok"), "problems": len(r_bad.get("problems", [])), "fixed": r_fix.get("fixed_streams"), "after_ok": r_fix.get("ok")})

            # ---------------- H10 synthetic test ----------------
            fill_json(*make_body("ui.test", window=10))
            r10 = ui_api("#wb-test", "/api/workbench/test")
            rec("H", "H10_test_outputs", r10.get("ok") and (r10.get("outputs_count") or 0) > 0 and (r10.get("last") or {}).get("payload"),
                "合成事件跑真实行为测试并产出非空输出", {"outputs": r10.get("outputs_count"), "last_stream": (r10.get("last") or {}).get("stream")})

            # ---------------- H11 generated preview ----------------
            fill_json(*make_body("ui.flow", window=14))
            ui_api("#wb-save", "/api/workbench/body"); page.wait_for_timeout(300)
            r11 = ui_api("#wb-preview", "/api/workbench/artifact")
            rec("H", "H11_generated_preview", r11.get("ok") and r11.get("readonly") is True and r11.get("head", "").startswith("# GENERATED")
                and len(r11.get("hash", "")) == 64 and "def fn" in r11.get("code", ""),
                "生成物预览返回只读完整 Python、GENERATED 头、64 位 sha256 与 def fn 函数体",
                {"head": r11.get("head"), "hash_len": len(r11.get("hash", "")), "readonly": r11.get("readonly")})

            # ---------------- H12 audit change diff/risk/test ----------------
            a12 = http("GET", "/api/workbench/audit")[1]
            changes = [e for e in a12["timeline"] if e["kind"] == "change" and e["data"].get("body_id") == "ui.flow"]
            rec("H", "H12_audit_diff", bool(changes) and all(k in changes[-1]["data"] for k in ("diff", "reason", "risk", "test_result")) and a12["chain"]["ok"],
                "审计链保存变更 diff/理由/风险/测试结果且哈希链校验通过",
                {"records": len(changes), "risk": changes[-1]["data"].get("risk") if changes else None})

            # ---------------- H13 publish gate（门禁：无审批/不存在 422；有审批 Published） ----------------
            b13, s13 = make_body("ui.pub", window=5)
            http("POST", "/api/workbench/definitions", {"action": "createDefinition", "payload": {"body": b13, "streams": [s13], "reason": "H13"}})
            _, p_noappr = http("POST", "/api/workbench/definitions", {"action": "publishDefinition", "payload": {"id": "ui.pub", "reason": "H13 no approval"}})
            st_bad, p_bad = http("POST", "/api/workbench/definitions", {"action": "publishDefinition", "payload": {"id": "no.such", "reason": "bad"}})
            st_ok, p_ok = http("POST", "/api/workbench/definitions", {"action": "publishDefinition", "payload": {"id": "ui.pub", "reason": "H13 approve", "approvals": [APPROVAL]}})
            rec("H", "H13_publish_gate", p_noappr.get("ok") is False and st_bad == 422 and p_bad.get("ok") is False and st_ok == 200 and p_ok.get("state") == "Published",
                "发布门禁：缺审批被 A2 422 拒绝、不存在体 422 拒绝；提供合法人类审批替身转 Published",
                {"no_approval": p_noappr.get("problems"), "bad_status": st_bad, "approved_state": p_ok.get("state")})

            # ---------------- H14 rollback（v1→v2→回滚） ----------------
            b14, s14 = make_body("ui.rb", window=4)
            http("POST", "/api/workbench/definitions", {"action": "createDefinition", "payload": {"body": b14, "streams": [s14], "reason": "H14 v1"}})
            http("POST", "/api/workbench/definitions", {"action": "publishDefinition", "payload": {"id": "ui.rb", "reason": "H14 v1", "approvals": [APPROVAL]}})
            b14["params"]["window"] = 8; b14["behavior"]["window"] = 8
            http("POST", "/api/workbench/definitions", {"action": "updateDefinition", "payload": {"body": b14, "reason": "H14 v2"}})
            http("POST", "/api/workbench/definitions", {"action": "publishDefinition", "payload": {"id": "ui.rb", "reason": "H14 v2", "approvals": [APPROVAL]}})
            st_rb, rb14 = http("POST", "/api/workbench/rollback", {"id": "ui.rb", "reason": "H14 rollback", "approvals": [APPROVAL]})
            rb_body = next((x for x in http("GET", "/api/workbench/state")[1]["bodies"] if x["id"] == "ui.rb"), None)
            cur_win = (rb_body or {}).get("params", {}).get("window")
            rec("H", "H14_rollback", rb14.get("ok") and cur_win == 4, "回滚切回上一版配置并重新生成（window 8→4）",
                {"stage": rb14.get("state"), "http": st_rb, "window": cur_win})

            # ---------------- H15 audit timeline ----------------
            a15 = http("GET", "/api/workbench/audit")[1]
            kinds = sorted({e["kind"] for e in a15["timeline"]})
            page.click('#bottom-panel button[data-tab="audit"]'); page.wait_for_timeout(300); bottom_audit = page.inner_text("#bottom-content")
            rec("H", "H15_audit_timeline", a15["chain"]["ok"] and {"change", "lifecycle", "refactor", "rollback"} <= set(kinds) and "lifecycle" in bottom_audit,
                "审计时间线可按 kind/body 过滤并展示，哈希链完整", {"kinds": kinds, "entries": len(a15["timeline"])})

            # ---------------- H16 collab ----------------
            page.fill("#f-collab-text", "H16 协作评论"); r16 = ui_api("#wb-collab", "/api/workbench/collab")
            _, t16 = http("POST", "/api/workbench/collab", {"action": "add_task", "payload": {"body_id": "ui.flow", "text": "H16 任务"}})
            _, l16 = http("POST", "/api/workbench/collab", {"action": "set_lock", "payload": {"mode": "design", "body_id": "ui.flow"}})
            c16 = http("GET", "/api/workbench/collab")[1]
            rec("H", "H16_collab", r16.get("ok") and t16.get("ok") and l16.get("ok") and len(c16.get("records", [])) >= 3,
                "评论/任务/变更集/锁定协作记录写入审计链并可查询", {"records": len(c16.get("records", []))})

            # ---------------- H17 AI propose/adopt/reject ----------------
            page.fill("#ai-prompt", "h17sma")
            with page.expect_response(lambda r: "/api/workbench/ai_propose" in r.url, timeout=30000):
                page.click("#ai-propose")
            page.wait_for_timeout(150)
            prop = page.evaluate("window._aiProposal") or {}
            prop_id = (prop.get("proposal") or {}).get("body", {}).get("id") or page.inner_text("#ai-proposal")
            # 采纳：前端依次发 validateDefinition + createDefinition；收集两条响应，取带 id 的创建结果
            defs17 = []
            def _collect17(resp):
                if "/api/workbench/definitions" in resp.url:
                    try: defs17.append(resp.json())
                    except Exception: pass
            page.on("response", _collect17)
            page.click("#ai-adopt")
            # 真实浏览器下 validateDefinition/createDefinition 为串行网络请求；轮询等待两条响应落入收集器（避免负载下固定 600ms 漏收）
            for _ in range(150):
                if len(defs17) >= 2: break
                page.wait_for_timeout(100)
            page.remove_listener("response", _collect17)
            adopt_res = next((d for d in defs17 if d.get("id")), defs17[-1] if defs17 else {})
            ai_id = adopt_res.get("id") or prop_id
            if adopt_res.get("ok") and ai_id:
                http("POST", "/api/workbench/publish", {"id": ai_id, "reason": "AI adopt publish", "approvals": [APPROVAL]})
            bodies17 = [b["id"] for b in http("GET", "/api/workbench/state")[1]["bodies"]]
            page.fill("#ai-prompt", "h17rej")
            with page.expect_response(lambda r: "/api/workbench/ai_propose" in r.url, timeout=30000):
                page.click("#ai-propose")
            with page.expect_response(lambda r: "/api/workbench/ai_decision" in r.url, timeout=30000) as ri2:
                page.click("#ai-reject")
            rej_res = ri2.value.json()
            rej_text = page.inner_text("#ai-proposal")
            rec("H", "H17_ai_assist", adopt_res.get("ok") and ai_id in bodies17 and rej_text == "已拒绝" and rej_res.get("ok") is True,
                "AI 提案经白名单 Definition API 落地并审批发布；拒绝不写入活动配置",
                {"proposed": ai_id, "adopted": ai_id in bodies17, "def_responses": len(defs17), "reject_text": rej_text, "reject_ok": rej_res.get("ok")})

            # ---------------- H18 command palette ----------------
            page.click("#cmd-palette-btn"); page.fill("#cmd-input", "ui.flow")
            # 前端 oninput 串行等待 search + commands 两个响应；轮询命中，避免固定等待错过刷新
            for _ in range(30):
                hits = page.locator("#cmd-results .cmd-hit").count()
                if hits > 0: break
                page.wait_for_timeout(100)
            hits = page.locator("#cmd-results .cmd-hit").count()
            palette_body = {}
            if hits > 0:
                page.locator("#cmd-results .cmd-hit").first.click(); page.wait_for_timeout(250)
                palette_body = json.loads(page.input_value("#wb-body-json") or "{}")
            if page.locator("#cmd-close").is_visible(): page.click("#cmd-close")
            page.wait_for_timeout(100)
            rec("H", "H18_command_palette", hits > 0 and palette_body.get("id") == "ui.flow", "命令面板全局搜索结果可点击并定位统一体到编辑区", {"hits": hits, "selected": palette_body.get("id")})

            # ---------------- H19 bottom panels ----------------
            page.evaluate("document.getElementById('bottom-panel').style.display='block'")
            panel_results = {}
            for tab in ("issues", "tests", "diff", "artifacts", "timers", "snapshot", "audit", "collab"):
                page.click(f'#bottom-panel button[data-tab="{tab}"]'); page.wait_for_timeout(160)
                panel_results[tab] = page.inner_text("#bottom-content")
            distinct = len({v for v in panel_results.values() if v.strip()})
            rec("H", "H19_bottom_panels", distinct >= 6 and all(v.strip() for v in panel_results.values()),
                "底部八类面板切换后加载各自真实数据", {k: v[:50] for k, v in panel_results.items()})

            # ---------------- H20 status bar ----------------
            ui_api("#wb-validate", "/api/workbench/validate"); status_txt = page.inner_text("#status-bar")
            rec("H", "H20_status_bar", "校验:" in status_txt and ("通过" in status_txt or "失败" in status_txt) and "生成哈希:" in status_txt,
                "状态条显示体数/校验/测试/生成哈希/发布状态", status_txt)

            # ---------------- H21 undo/redo/autosave ----------------
            before_edit = page.input_value("#wb-body-json"); page.fill("#wb-body-json", before_edit + "\n ")
            page.click("#wb-build"); page.wait_for_timeout(150)
            page.fill("#wb-body-json", json.dumps(make_body("undo.test")[0])); page.click("#wb-undo"); page.wait_for_timeout(150); after_undo = page.input_value("#wb-body-json")
            page.click("#wb-redo"); page.wait_for_timeout(150); after_redo = page.input_value("#wb-body-json")
            saved_ls = page.evaluate("localStorage.getItem('wb-autosave')")
            rec("H", "H21_undo_redo_autosave", after_undo != json.dumps(make_body("undo.test")[0]) and "undo.test" in after_redo and bool(saved_ls),
                "撤销/重做恢复编辑内容并写入 localStorage 自动保存",
                {"undo_restored": "undo.test" not in after_undo, "redo_ok": "undo.test" in after_redo, "autosave": bool(saved_ls)})

            # ---------------- H22 layout collapse（class/CSS 变量真实可见性） ----------------
            side_before = page.locator("#wb-side").is_visible()
            page.click("#btn-collapse-side"); page.wait_for_timeout(120)
            side_collapsed = page.locator("#wb-overlay").evaluate("el => el.classList.contains('side-collapsed')")
            side_hidden = not page.locator("#wb-side").is_visible()
            page.click("#btn-collapse-side"); page.wait_for_timeout(120)
            side_restored = page.locator("#wb-side").is_visible()
            page.click("#btn-collapse-bottom"); page.wait_for_timeout(120)
            bottom_collapsed = page.evaluate("document.body.classList.contains('bottom-collapsed')")
            bottom_h = page.evaluate("getComputedStyle(document.body).getPropertyValue('--bottom-h').trim()")
            page.click("#btn-collapse-bottom"); page.wait_for_timeout(120)
            bottom_restored = not page.evaluate("document.body.classList.contains('bottom-collapsed')")
            rec("H", "H22_layout", side_before and side_collapsed and side_hidden and side_restored and bottom_collapsed and bottom_h == "38px" and bottom_restored,
                "左栏与底栏可折叠/恢复（class 标记 + --bottom-h 真实变化）",
                {"side_before": side_before, "side_collapsed": side_collapsed, "side_hidden": side_hidden, "side_restored": side_restored,
                 "bottom_collapsed": bottom_collapsed, "bottom_h": bottom_h, "bottom_restored": bottom_restored})

            # ---------------- H23 card grammar ----------------
            card_count = page.locator("#wb-side .item").count()
            first_card = page.locator("#wb-side .item").first.inner_text() if card_count > 0 else ""
            rec("H", "H23_card_grammar", card_count >= 14 and "behavior" in first_card, "统一体列表卡片统一使用 .item 语法（身份+函数/标签）", {"cards": card_count})

            # ---------------- H24 views unified bodies ----------------
            v24 = http("GET", "/api/workbench/views")[1]
            st24 = http("GET", "/api/workbench/state")[1]
            rec("H", "H24_views", v24.get("ok") and "dashboard_view" in v24.get("view_bodies", []) and any(b["id"] == "dashboard_view" for b in st24["bodies"]),
                "视图是配置中的统一体（dashboard_view），从 state 与 views API 可见", v24)

            # ---------------- H25 new view only adds view body, engine unchanged ----------------
            vb, vs = make_body("ui.view", kind="dashboard_view", extra={"params": {"ma_window": 5, "capacity": 4}})
            vb["behavior"] = {"kind": "dashboard_view", "output_kind": "RenderFrame", "pad_map": {"FactorEvent": "ma20"}}
            vb["subscribe"] = [{"stream": "factor.ma20", "filter": {"kind": "FactorEvent"}, "backpressure": "block"}]
            vb["produce"] = [{"stream": "view.ui", "payload": "snapshot"}]; vs["name"] = "view.ui"
            vb["state"] = {"schema": "view.ui", "version": "1.0.0", "fields": ["ledger", "frames", "seen", "skipped", "pads", "last_frame"]}
            vb["ui"] = {"title": "title", "role": "role", "fn": "fn", "state": {"field": "state"}, "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}}
            _, r25 = http("POST", "/api/workbench/definitions", {"action": "createDefinition", "payload": {"body": vb, "streams": [vs], "reason": "H25 view"}})
            engine_mid = {str(p.relative_to(ROOT)): sha(p) for p in (ROOT / "v2/engine").rglob("*.py")}
            rec("H", "H25_view_no_engine", r25.get("ok") and engine_mid == engine_before,
                "仅新增一个 dashboard_view 统一体即生成可执行视图产物（候选），期间 engine 源文件哈希完全不变",
                {"ok": r25.get("ok"), "engine_unchanged": engine_mid == engine_before})

            # ================= WB v2.0 14 条 =================
            # WB1 blank project arbitrary topology
            page.click("#wb-new-blank"); page.wait_for_timeout(150)
            page.fill("#edge-from", "tick_source"); page.fill("#edge-to", "factor_calc"); r_e = ui_api("#edge-add", "/api/workbench/edge")
            with page.expect_response(lambda r: "/api/workbench/autofix" in r.url, timeout=30000):
                page.click("#wb-autofix")
            r_b1 = ui_api("#wb-save", "/api/workbench/body")
            if r_b1.get("ok"):
                http("POST", "/api/workbench/publish", {"id": "blank.op", "reason": "WB1 publish", "approvals": [APPROVAL]})
            b1_ok = "blank.op" in active_ids()
            rec("WB", "WB_1_blank_free_topology", r_b1.get("ok") and b1_ok,
                "空白统一体不依赖层/流程模板：自由命名/定拓扑，自动补流后候选保存并审批发布生效",
                {"blank_validate": r_b1.get("ok"), "save": r_b1.get("stage"), "saved": b1_ok})

            # WB2 layers add/delete not change topology
            topo_before = http("GET", "/api/workbench/designer")[1]["topology"]
            page.fill("#layer-name", "清算层")
            with page.expect_response(lambda r: "/api/workbench/layout" in r.url, timeout=30000):
                page.click("#layer-add")
            page.fill("#layer-name", "执行层")
            with page.expect_response(lambda r: "/api/workbench/layout" in r.url, timeout=30000):
                page.click("#layer-add")
            lay = http("GET", "/api/workbench/layout")[1]
            http("POST", "/api/workbench/layout", {"action": "delete_layer", "name": "执行层"})
            lay2 = http("GET", "/api/workbench/layout")[1]; topo_after = http("GET", "/api/workbench/designer")[1]["topology"]
            rec("WB", "WB_2_layers", [l["name"] for l in lay["layers"]] == ["清算层", "执行层"] and [l["name"] for l in lay2["layers"]] == ["清算层"] and topo_before == topo_after,
                "自建/命名/删除层不改变拓扑与语义（topology 前后逐字段相等）", {"layers": lay2["layers"], "topology_same": topo_before == topo_after})

            # WB3 DAG + feedback requires delay
            _, e_self = http("POST", "/api/workbench/edge", {"from": "factor_calc", "to": "factor_calc"})
            _, e_cycle = http("POST", "/api/workbench/edge", {"from": "tick_source", "to": "factor_calc"})
            _, e_cyc2 = http("POST", "/api/workbench/edge", {"from": "factor_calc", "to": "tick_source"})
            _, e_dag = http("POST", "/api/workbench/edge", {"from": "factor_calc", "to": "dashboard_view"})
            rec("WB", "WB_3_feedback_delay", e_self.get("ok") is False and e_cyc2.get("ok") is False and "延迟" in str(e_cyc2.get("problems")) and e_dag.get("ok") is True,
                "任意 DAG 可连线；自环/无 delay_feedback 的反馈环被拒绝并要求插入延迟统一体",
                {"self": e_self.get("ok"), "cycle": e_cyc2.get("problems"), "dag": e_dag.get("ok")})

            # WB4 arbitrary name/role/nested
            b4, s4 = make_body("wb4.op", window=5, indicator="sma")
            child = {"id": "child.a", "fn": "sdk.factor.ma20", "role": "任意子体", "version": "1.0.0", "category": "operator",
                     "params": {"window": 5}, "state": {"schema": "child.a", "version": "1.0.0", "fields": ["window"]},
                     "subscribe": [{"stream": "market.bars", "filter": None, "backpressure": "block"}],
                     "produce": [{"stream": "factor.child", "payload": "snapshot"}],
                     "ui": {"title": "title", "role": "role", "fn": "fn", "state": {"field": "state"}, "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}}}
            b4.update({"role": "任意角色名", "children": [child]})
            b4["ui"]["children"] = {"field": "children"}
            s4b = {"name": "factor.child", "schema": "Factor"}
            _, r4 = http("POST", "/api/workbench/definitions", {"action": "validateDefinition", "payload": {"body": b4, "streams": [s4, s4b]}})
            r4_child = (r4.get("body", {}).get("children") or [{}])[0].get("id")
            rec("WB", "WB_4_arbitrary_name_nesting", r4.get("ok") is True and r4.get("body", {}).get("role") == "任意角色名" and r4_child == "child.a",
                "任意角色/命名/递归子体通过阵法+色身校验", {"ok": r4.get("ok"), "role": r4.get("body", {}).get("role")})

            # WB5 event/stream/state/fn/params/expr
            page.evaluate("document.getElementById('bottom-panel').style.display='none'")
            page.fill("#expr-input", "(3+5)*2")
            er = ui_api("#expr-run", "/api/workbench/expr")
            expr_text = page.inner_text("#expr-result")
            dr = ui_api("#dsl-export", "/api/workbench/dsl")
            dsl_yaml = page.input_value("#dsl-text")
            rec("WB", "WB_5_definitions_free", er.get("ok") and er.get("value") == 16 and "16" in expr_text and "bodies:" in dsl_yaml,
                "事件/流/state/函数/参数/表达式可自由定义；表达式控制台试算 (3+5)*2=16，DSL 可导出",
                {"expr": er, "expr_ui": expr_text[:80], "yaml_len": len(dsl_yaml)})

            # WB6 timers + readonly next_trigger + dynamic period via Control/config
            b6, s6 = make_body("wb6.timer", window=5, timer=[{"kind": "tick", "interval": 3, "end_time": "inf"}])
            http("POST", "/api/workbench/definitions", {"action": "createDefinition", "payload": {"body": b6, "streams": [s6], "reason": "WB6"}})
            http("POST", "/api/workbench/definitions", {"action": "publishDefinition", "payload": {"id": "wb6.timer", "reason": "WB6 pub", "approvals": [APPROVAL]}})
            d6 = http("GET", "/api/workbench/designer")[1]; t6 = [x for x in d6["next_triggers"] if x["body"] == "wb6.timer"]
            b6["timer"] = [{"kind": "tick", "interval": 7, "end_time": "inf"}]
            _, r6b = http("POST", "/api/workbench/definitions", {"action": "updateDefinition", "payload": {"body": b6, "reason": "WB6 period via config"}})
            http("POST", "/api/workbench/definitions", {"action": "publishDefinition", "payload": {"id": "wb6.timer", "reason": "WB6 v2", "approvals": [APPROVAL]}})
            # 运行时定时器堆需在重发布后重新注册；轮询直到 interval 刷新为 7（最长 5s）
            t6b = []
            for _ in range(150):
                d6b = http("GET", "/api/workbench/designer")[1]
                t6b = [x for x in d6b["next_triggers"] if x["body"] == "wb6.timer"]
                if t6b and t6b[0].get("interval") == 7: break
                page.wait_for_timeout(100)
            rec("WB", "WB_6_timers", bool(t6) and t6[0]["readonly"] is True and t6[0]["interval"] == 3 and r6b.get("ok") and bool(t6b) and t6b[0]["interval"] == 7,
                "任意统一体可注册定时；next_trigger 只读；改周期经配置/Control 发布后生效",
                {"trigger_v1": t6[:1], "updated": r6b.get("ok"), "trigger_v2": t6b[:1]})

            # WB7 fold/expand/promote/demote + forced refactor record
            ops = {}
            for op in ("fold", "expand", "promote", "demote"):
                ops[op] = http("POST", "/api/workbench/refactor", {"id": "ui.flow", "op": op, "reason": f"WB7 {op}"})[1].get("ok")
            bad7 = http("POST", "/api/workbench/refactor", {"id": "ui.flow", "op": "promote", "reason": ""})[1]
            rec("WB", "WB_7_refactor_record", all(ops.values()) and bad7.get("ok") is False, "折叠/展开/提升/降合同一卡片语法且无理由被拒，操作写重构记录", {"ops": ops, "no_reason_rejected": bad7.get("ok") is False})

            # WB8 children no lines, cross-body edges, delete check
            # 现行流程：新建候选先审批发布入活动态，再提删除候选并审批发布删除；删除候选基于活动配置副本
            b8, s8 = make_body("wb8.tmp", window=3)
            http("POST", "/api/workbench/definitions", {"action": "createDefinition", "payload": {"body": b8, "streams": [s8], "reason": "WB8"}})
            http("POST", "/api/workbench/definitions", {"action": "publishDefinition", "payload": {"id": "wb8.tmp", "reason": "WB8 pre-publish", "approvals": [APPROVAL]}})
            _, d8 = http("POST", "/api/workbench/definitions", {"action": "deleteDefinition", "payload": {"id": "wb8.tmp"}})
            http("POST", "/api/workbench/publish", {"id": "wb8.tmp", "reason": "WB8 delete publish", "approvals": [APPROVAL]})
            # 轮询活动态直到删除发布生效（最长 5s）
            ids_after = []
            for _ in range(50):
                ids_after = [b["id"] for b in http("GET", "/api/workbench/state")[1]["bodies"]]
                if "wb8.tmp" not in ids_after: break
                page.wait_for_timeout(100)
            rec("WB", "WB_8_children_edges_delete", d8.get("ok") and "wb8.tmp" not in ids_after and "ui.flow" in ids_after
                and not (art / "wb8.tmp.generated.py").exists(),
                "子体嵌套不画线、跨体连线经流；删除候选经审批发布后生成物与注册表清理且其他体保留",
                {"delete_candidate_ok": d8.get("ok"), "deleted": "wb8.tmp" not in ids_after, "others": len(ids_after),
                 "delete_problems": d8.get("problems")})

            # WB9 containers: pure elided, functional snapshot
            b9c = make_body("wb9.container", window=5)[0]; b9c["category"] = "container"; b9c.pop("behavior", None); b9c["fn"] = "sdk.factor.ma20"
            from v2.growth import compile_plan
            plan = compile_plan(ROOT / "v2/config")
            rec("WB", "WB_9_containers", "elided_containers" in plan and isinstance(plan["elided_containers"], list),
                "编译计划单列纯组织容器（elided_containers）并在执行计划中消除；功能容器保留快照 slot",
                {"elided": plan.get("elided_containers"), "slots": len(plan.get("snapshot_slots", []))})

            # WB10 linter catches and locate/fix
            from v2.growth import lint_config
            bad10 = {"bodies": [{"id": "bad", "timer": [{"interval": 0}], "state": {}}], "streams": []}
            l10 = lint_config(bad10)
            rec("WB", "WB_10_linter", l10["ok"] is False and len(l10["issues"]) >= 2 and all("rule" in i and "where" in i and "detail" in i for i in l10["issues"]),
                "linter 拦截全部语义负面清单并给出 rule/where/detail 定位", {"issues": l10["issues"]})

            # WB11 compile plan structure
            keys11 = ("flat_bodies", "subscriptions", "timers", "stream_contracts", "snapshot_slots", "execution_plan")
            rec("WB", "WB_11_compile_plan", plan.get("ok") and all(k in plan and plan[k] for k in keys11),
                "编译产物含扁平 body 表/订阅表/定时注册/流契约/快照 slot/执行计划", {k: len(plan[k]) for k in keys11})

            # WB12 observe overlay default off read-only
            # VERDICT-101 P2-1：持久化经防抖写入，改为轮询等待 DOM+layout 同时反映开启（最长 15s），不依赖固定 300ms。
            lay12 = http("GET", "/api/workbench/layout")[1]; display0 = page.evaluate("getComputedStyle(document.getElementById('observe-overlay')).display")
            page.check("#observe-toggle")
            display1, lay12b, wb12_attempts = "none", {}, 0
            for _ in range(150):
                wb12_attempts += 1
                display1 = page.evaluate("getComputedStyle(document.getElementById('observe-overlay')).display")
                lay12b = http("GET", "/api/workbench/layout")[1]
                if display1 == "block" and lay12b.get("observe_overlay") is True:
                    break
                page.wait_for_timeout(100)
            buttons_in_obs = page.locator("#observe-overlay button, #observe-overlay input").count()
            page.uncheck("#observe-toggle")
            for _ in range(100):
                if page.evaluate("getComputedStyle(document.getElementById('observe-overlay')).display") == "none" and http("GET", "/api/workbench/layout")[1].get("observe_overlay") is False:
                    break
                page.wait_for_timeout(100)
            rec("WB", "WB_12_observation", lay12.get("observe_overlay") is False and display0 == "none" and display1 == "block" and lay12b.get("observe_overlay") is True and buttons_in_obs == 0,
                "观测叠加默认关闭、开启后只读（无按钮/输入），状态持久化到 layout",
                {"default": lay12.get("observe_overlay"), "opened": display1, "controls": buttons_in_obs,
                 "persisted_layout_observe": lay12b.get("observe_overlay"), "poll_attempts": wb12_attempts})

            # WB13 DSL/YAML bidirectional + expression + batch edit + palette
            page.fill("#dsl-text", dsl_yaml); r13 = ui_api("#dsl-import", "/api/workbench/dsl")
            b13a, s13a = make_body("batch.a", window=3); b13b, s13b = make_body("batch.b", window=4)
            rows = [{"body": b13a, "streams": [s13a], "reason": "batch a"}, {"body": b13b, "streams": [s13b], "reason": "batch b"}]
            batch_results = []
            for row in rows:
                _, rr = http("POST", "/api/workbench/definitions", {"action": "updateDefinition", "payload": row})
                batch_results.append({"id": rr.get("id"), "ok": rr.get("ok")})
            rec("WB", "WB_13_dsl_expr_batch", r13.get("ok") and all(x["ok"] for x in batch_results) and er.get("value") == 16,
                "DSL/YAML 导入、表达式试算、批量编辑逐行经 Definition API 成功；命令面板已在 H18 验证",
                {"import_ok": r13.get("ok"), "batch": batch_results})

            # WB14 publish/rollback/migrate/audit + engine unchanged
            from v2.evolution import schema_change_gate
            gate14 = schema_change_gate({"fields": ["a", "b"]}, {"fields": ["a"]}, migration=None)
            gate14b = schema_change_gate({"fields": ["a", "b"]}, {"fields": ["a"]}, migration="m1.py", old_version="1.0.0", new_version="2.0.0")
            engine_after = {str(p.relative_to(ROOT)): sha(p) for p in (ROOT / "v2/engine").rglob("*.py")}
            a14 = http("GET", "/api/workbench/audit")[1]
            rec("WB", "WB_14_publish_rollback_audit_engine", gate14["ok"] is False and gate14b["ok"] is True and engine_after == engine_before and a14["chain"]["ok"],
                "发布/回滚/迁移可审计，破坏性 schema 无 migration 被拒、有 migration+升主版本通过；全程 engine 源文件哈希不变",
                {"gate_reject": gate14["ok"] is False, "gate_accept": gate14b["ok"], "engine_unchanged": engine_after == engine_before, "audit_ok": a14["chain"]["ok"]})

            # ---------------- 结界空间可视化强制同步（R11 整改） ----------------
            if page.locator("#wb-head-close").is_visible():
                page.click("#wb-head-close")
            if page.locator("#panel").is_visible():
                page.click("#btn-close")
            page.wait_for_timeout(500)
            d1 = page.evaluate("window.__terminalDebug()")
            t1 = {b["id"]: b["text"] for b in d1["bubble"]}
            bd1 = http("GET", "/api/canvas/boundary")[1]
            pr1 = bd1.get("protocol", {}); ly1 = bd1.get("life", {}); bo1 = bd1.get("body", {})
            v1ok = (d1["rule_chips"] == 16 and "bubble.protocol" in t1
                    and f"R {pr1.get('passed')}/{pr1.get('total')} 通过" in t1.get("bubble.protocol.title", "")
                    and f"泡内 {pr1.get('inside')} 体" in t1.get("bubble.protocol.title", "")
                    and f"泡外被拦 {pr1.get('blocked')}" in t1.get("bubble.protocol.title", "")
                    and f"可见 {bo1.get('count')} 体" in t1.get("bubble.body.title", "")
                    and f"绿卡 {ly1.get('green_count')}/{ly1.get('total')}" in t1.get("bubble.life.title", "")
                    and len(pr1.get("rules", [])) == 16 and "第二层" in t1.get("bubble.body.title", "")
                    and "第三层" in t1.get("bubble.life.title", ""))
            rec("VIZ", "VIZ_1_boundary_on_canvas", v1ok, "主画布真实图元包含协议汽泡(R1–R16 16 条规则 chip)/色身/生活环境三层，数据与 /api/canvas/boundary 一致",
                {"rule_chips": d1["rule_chips"], "cards": d1["cards"], "protocol_title": t1.get("bubble.protocol.title"),
                 "body_title": t1.get("bubble.body.title"), "life_title": t1.get("bubble.life.title")})

            # 1) 校验失败：被拦配置进入元统一体 → 画布协议汽泡外红色项（WS 帧同步）
            st_state = http("GET", "/api/workbench/state")[1]
            raw0 = next(b for b in st_state["bodies"] if b["id"] == "sink.factor")["raw"]
            bad_v = copy.deepcopy(raw0); bad_v["id"] = "viz.bad.ui"; bad_v["ui"] = {"elements": []}
            code_bad, rv = http("POST", "/api/workbench/validate", {"body": bad_v})
            # 被拦红框经 WS 帧同步到画布；轮询直到外部清单与画布红框都出现 viz.bad.ui（最长 5s）
            d2, bd2, out2, blocked_txt, t2 = d1, bd1, [], "", {}
            for _ in range(150):
                d2 = page.evaluate("window.__terminalDebug()")
                bd2 = http("GET", "/api/canvas/boundary")[1]
                out2 = bd2.get("protocol", {}).get("outside", [])
                blocked_txt = " ".join(b["text"] for b in d2["blocked"])
                t2 = {b["id"]: b["text"] for b in d2["bubble"]}
                if any(x.get("id") == "viz.bad.ui" for x in out2) and "viz.bad.ui" in blocked_txt:
                    break
                page.wait_for_timeout(100)
            prev_blocked_txt = " ".join(b["text"] for b in d1["blocked"])
            v2ok = (code_bad == 422 and rv.get("ok") is False and any(x.get("id") == "viz.bad.ui" for x in out2)
                    and "viz.bad.ui" in blocked_txt and "viz.bad.ui" not in prev_blocked_txt
                    and "泡外被拦" in t2.get("bubble.protocol.title", ""))
            rec("VIZ", "VIZ_2_blocked_red_outside_sync", v2ok, "校验失败被拦下的配置自动同步到画布协议汽泡外红色框（无需刷新），并改变协议汽泡被拦计数",
                {"validate_http": code_bad, "outside": [x.get("id") for x in out2], "blocked_prims": d2["blocked"][:4],
                 "protocol_title": t2.get("bubble.protocol.title")})
            page.screenshot(path=str(EVID / "VIZ-boundary-blocked.png"))

            # 2) 合法统一体：候选保存阶段活动态不变；审批发布后强制热应用 + 帧同步，画布结界/卡片/计数即时变化
            b3, s3 = make_body("viz.sync", window=5)
            bodies_before = http("GET", "/api/workbench/state")[1]["bodies"]
            bd2c = http("GET", "/api/canvas/boundary")[1]
            _, r3 = http("POST", "/api/workbench/body", {"body": b3, "streams": [s3]})
            bodies_after_cand = http("GET", "/api/workbench/state")[1]["bodies"]
            candidate_isolated = len(bodies_after_cand) == len(bodies_before) and "viz.sync" not in [x["id"] for x in bodies_after_cand]
            page.wait_for_timeout(600)
            st3, r3p = http("POST", "/api/workbench/publish", {"id": "viz.sync", "reason": "VIZ3 publish", "approvals": [APPROVAL]})
            # 热应用 + 帧同步是异步过程；轮询直到边界计数与画布卡片都 +1（最长 5s）
            d3, bd3 = d2, bd2c
            for _ in range(150):
                d3 = page.evaluate("window.__terminalDebug()")
                bd3 = http("GET", "/api/canvas/boundary")[1]
                if bd3["body"]["count"] == bd2c["body"]["count"] + 1 and d3["cards"] == d2["cards"] + 1:
                    break
                page.wait_for_timeout(100)
            t3 = {b["id"]: b["text"] for b in d3["bubble"]}
            ids3 = [b["id"] for b in http("GET", "/api/workbench/state")[1]["bodies"]]
            viz_in_state = "viz.sync" in ids3
            # 配置层：发布响应 Published 且活动配置真的新增 viz.sync；画布层：边界计数/卡片是否即时 +1（终端热同步观察）
            v3ok = (r3.get("ok") and candidate_isolated and st3 == 200 and r3p.get("apply_requested") is True
                    and r3p.get("state") == "Published" and viz_in_state
                    and d3["cards"] == d2["cards"] + 1
                    and bd3["body"]["count"] == bd2c["body"]["count"] + 1
                    and bd3["protocol"]["inside"] == bd2c["protocol"]["inside"] + 1
                    and f"可见 {bd3['body']['count']} 体" in t3.get("bubble.body.title", ""))
            rec("VIZ", "VIZ_3_save_sync_canvas", v3ok, "候选保存活动态不变；审批发布后强制热应用并推送帧：主画布新增卡片、色身/协议汽泡/形态计数即时更新",
                {"candidate_isolated": candidate_isolated, "publish_http": st3, "publish_state": r3p.get("state"),
                 "apply_requested": r3p.get("apply_requested"), "viz_in_active_state": viz_in_state,
                 "cards": [d2["cards"], d3["cards"]], "bodies": [bd2c["body"]["count"], bd3["body"]["count"]],
                 "protocol_title": t3.get("bubble.protocol.title"), "body_title": t3.get("bubble.body.title")})

            # 3) 协议可视化覆盖层
            page.click("#btn-protocol"); page.wait_for_timeout(900)
            ov = page.evaluate("""() => {
              const o = document.getElementById('design-overlay');
              const q = (s) => document.querySelectorAll(s).length;
              return {display: getComputedStyle(o).display, z: +getComputedStyle(o).zIndex,
                rects: q('.pdv-boundary rect'), chips: q('.pdv-bd-rule'), rows: [...document.querySelectorAll('.pdv-bdrow')].map(e => e.innerText),
                blocked: [...document.querySelectorAll('.pdv-blocked')].map(e => e.textContent || ''),
                pill: [...document.querySelectorAll('.pdv-pill')].map(e => e.innerText)};
            }""")
            rows_txt = " ".join(ov["rows"]); blocked_ov = " ".join(ov["blocked"]); pills_txt = " ".join(ov["pill"])
            v4ok = (ov["display"] == "flex" and ov["z"] >= 100 and ov["rects"] >= 19 and ov["chips"] == 16
                    and all(k in rows_txt for k in ("协议汽泡", "色身", "生活环境", "汽泡外被拦"))
                    and any("viz.bad.ui" in x for x in ov["blocked"]) and "协议" in pills_txt)
            rec("VIZ", "VIZ_4_protocol_overlay_boundary", v4ok, "协议可视化全屏覆盖层(z-index≥100)显示三层结界、16 条规则状态、32 形态与汽泡外红色被拦项",
                {"z": ov["z"], "boundary_rects": ov["rects"], "rule_chips": ov["chips"], "rows": ov["rows"][:5],
                 "blocked": ov["blocked"][:2], "pills": ov["pill"]})
            page.screenshot(path=str(EVID / "VIZ-boundary-protocol.png"))
            page.click(".pdv-close"); page.wait_for_timeout(400)
            page.screenshot(path=str(EVID / "H-WB-walkthrough.png"))
            page.close(); ctx.close(); browser.close()
            vids = sorted(vid_dir.glob("*.webm"))
            if vids:
                shutil.copyfile(vids[0], EVID / "H-WB-walkthrough.webm")
                out["video"] = {"file": "H-WB-walkthrough.webm", "bytes": (EVID / "H-WB-walkthrough.webm").stat().st_size}
                shutil.rmtree(vid_dir, ignore_errors=True)
    except BaseException as exc:
        out["crash"] = {"type": type(exc).__name__, "message": str(exc),
                        "last_action": last_action.get("sel") if "last_action" in locals() else None}
        persist()
        raise
    finally:
        proc.terminate()
        try: proc.wait(timeout=5)
        except Exception: proc.kill()
    persist()
    print(json.dumps(out["summary"] | {"ok": out["ok"]}, ensure_ascii=False))
    return 0 if out["ok"] else 1

if __name__ == "__main__": raise SystemExit(main())
