"""P0 设计器骨架验收：8 槽表单/自由拓扑/state 向导/发布/回滚/审计 API 与静态入口。"""
import json, shutil, socket, threading, urllib.request
from pathlib import Path
from v2.terminal.server import TerminalServer, ExportSink
from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]


def test_designer_state_and_publication_gate(tmp_path):
    cfg, art = tmp_path/"config", tmp_path/"artifacts"
    shutil.copytree(ROOT/"config", cfg); shutil.copytree(ROOT/"artifacts", art)
    wb = Workbench(cfg, art)
    d = wb.designer_state()
    assert d["ok"] and d["slots"] == ["id", "fn", "state", "subscribe", "produce", "timer", "children", "ui"]
    assert d["topology"]["nodes"] and d["topology"]["edges"]
    assert set(d["state_schema_wizard"]["types"]) >= {"float", "int", "string", "bool", "list", "dict"}
    body = json.loads(json.dumps(next(b["raw"] for b in wb.state()["bodies"] if b["id"] == "factor_calc")))
    body.setdefault("params", {})["window"] = 19
    assert wb.put_body({"body": body, "reason": "designer test"})["ok"]
    pub = wb.publish_body("factor_calc", reason="publish test", approvals=["human:reviewer-a"])
    assert pub["ok"] and pub["state"] == "Published"
    assert wb.audit_state()["chain"]["ok"] is True
    rb = wb.rollback_body("factor_calc", reason="rollback test", approvals=["human:reviewer-a"])
    assert rb["ok"] and rb["state"] == "Published" and rb.get("published_marker") and rb.get("rollback_point")


def test_static_ui_has_designer_slots_and_actions():
    html = (ROOT/"terminal/static/index.html").read_text(encoding="utf-8")
    js = (ROOT/"terminal/static/workbench.js").read_text(encoding="utf-8")
    for token in ("f-state-fields", "f-subscribe", "f-produce", "f-timer", "f-children", "wb-publish", "wb-rollback", "wb-audit"):
        assert token in html + js, token
    assert "/api/workbench/publish" in js and "/api/workbench/rollback" in js and "/api/workbench/audit" in js


def test_http_designer_audit_publish_routes(tmp_path):
    cfg, art = tmp_path/"config", tmp_path/"artifacts"
    shutil.copytree(ROOT/"config", cfg); shutil.copytree(ROOT/"artifacts", art)
    wb = Workbench(cfg, art)
    sink = ExportSink()
    def _free_base():
        for base in range(19100, 21000, 2):
            socks = []
            try:
                for off in (0, 1):
                    so = socket.socket(); so.bind(("127.0.0.1", base + off)); socks.append(so)
                return base
            except OSError:
                pass
            finally:
                for so in socks: so.close()
        raise RuntimeError("no free port pair")
    base = _free_base()
    srv = TerminalServer(sink, port=base, workbench=wb).start()
    try:
        def get(path):
            with urllib.request.urlopen(f"http://127.0.0.1:{base}{path}", timeout=5) as r:
                return json.loads(r.read().decode())
        def post(path, data):
            req = urllib.request.Request(f"http://127.0.0.1:{base}{path}", data=json.dumps(data).encode(), headers={"Content-Type": "application/json"}, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=5) as r:
                    return r.status, json.loads(r.read().decode())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read().decode())
        d = get("/api/workbench/designer"); assert d["ok"] and d["slots"]
        a = get("/api/workbench/audit"); assert a["ok"] and a["chain"]["ok"]
        st, pub = post("/api/workbench/publish", {"id": "no.such"}); assert st == 422 and pub["ok"] is False
    finally:
        srv.stop() if hasattr(srv, "stop") else None


def test_designer_and_registry_are_same_engine_unified_bodies(tmp_path):
    cfg, art = tmp_path/"config", tmp_path/"artifacts"
    shutil.copytree(ROOT/"config", cfg); shutil.copytree(ROOT/"artifacts", art)
    wb = Workbench(cfg, art)
    d = wb.designer_state()
    assert d["ok"] and d["engine_unified"] is True
    assert {"workbench.designer", "workbench.registry"} <= set(d["engine_bodies"])
    rt = wb._unified_runtime()
    eng = rt["engine"]
    assert {"factor_calc", "dashboard_view", "meta.self", "term.display", "workbench.designer", "workbench.registry"} <= set(eng.bodies)
    assert "engine.to_bus" in eng.bus.streams
    des = eng.bodies["workbench.designer"]; reg = eng.bodies["workbench.registry"]
    assert des.ui and des.modules and hasattr(des, "snapshot") and hasattr(des, "migrate")
    snap = des.snapshot(); des.restore(snap); assert des.migrate("1.0.0", des.state) == des.state
    assert reg.ui and reg.modules and hasattr(reg, "snapshot") and hasattr(reg, "migrate")
    assert des.state["last_action"] == "state"
    # 用户操作经 DesignerCommand 事件进入同一 Engine
    r = wb.designer_dispatch("put", {"body": next(b["raw"] for b in wb.state()["bodies"] if b["id"] == "factor_calc"), "reason": "unified event"})
    assert "ok" in r
    assert rt["engine"].bodies["workbench.designer"].state["commands"] >= 2
    # 注册表经 RegistryCommand 事件在同一 Engine 查询
    q = wb.registry_dispatch("snapshot")
    assert q["ok"] and q["total"] >= 10
    reg = rt["engine"].bodies["workbench.registry"]
    assert reg.state["queries"] == 1 and reg.state["last_result"]["ok"] is True
    # 同引擎 counters 证明两个统一体都真实收到事件
    stats = rt["engine"].stats()
    assert stats["counters"]["workbench.designer"]["in"] >= 2
    assert stats["counters"]["workbench.registry"]["in"] == 1


def test_designer_render_and_put_event_payload_and_http_write_route(tmp_path):
    import urllib.error
    cfg, art = tmp_path/"config", tmp_path/"artifacts"
    shutil.copytree(ROOT/"config", cfg); shutil.copytree(ROOT/"artifacts", art)
    wb = Workbench(cfg, art)
    r = wb.designer_dispatch("render")
    assert r["ok"] is True and r["slots"]
    body = json.loads(json.dumps(next(b["raw"] for b in wb.state()["bodies"] if b["id"] == "factor_calc")))
    body["params"]["window"] = 21
    put = wb.designer_dispatch("put", {"body": body, "reason": "event put"})
    assert put["ok"] is True, put
    sink = ExportSink()
    base = 21320
    srv = TerminalServer(sink, port=base, workbench=wb).start()
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{base}/api/workbench/publish",
                                     data=json.dumps({"id": "factor_calc", "reason": "http event"}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                out = json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            out = json.loads(e.read().decode())
        assert out.get("ok") is False
        rt = wb._unified_runtime()
        assert rt["engine"].bodies["workbench.designer"].state["commands"] >= 3
    finally:
        srv.stop() if hasattr(srv, "stop") else None
