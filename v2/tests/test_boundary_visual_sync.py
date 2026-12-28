"""结界空间可视化同步：协议汽泡/色身/生活环境 + 汽泡外被拦配置（v25.0 / spec §6.4）。"""
from __future__ import annotations
import copy, json
from pathlib import Path
from v2.core.protocol import RULES
from v2.meta.config_loader import load_config, declared_streams
from v2.meta.meta_body import MetaBody
from v2.seal.formation import validate
from v2.ui import boundary
from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[2]


def _cfg():
    return load_config(ROOT / "v2" / "config")


def _evidence():
    p = ROOT / "v2" / "evidence" / "stage1" / "evidence.json"
    return json.loads(p.read_text(encoding="utf-8")).get("bodies", {}) if p.exists() else {}


def _prims(meta: MetaBody, config: dict) -> list[dict]:
    _, out = meta.fn(None, {"kind": "ConfigChange", "payload": config}, None)
    frame = next(e for e in out if e["kind"] == "RenderFrame")["payload"]
    by_id: dict[str, dict] = {}
    for op in frame["ops"]:
        if op["op"] in ("add", "update"):
            by_id[op["primitive"]["id"]] = op["primitive"]
        elif op["op"] == "remove":
            by_id.pop(op["id"], None)
    return list(by_id.values())


def test_boundary_model_from_real_validation_and_evidence():
    cfg = _cfg(); rep = validate(cfg, declared_streams(cfg), None, 0.0)
    m = boundary.build_model(cfg, rep, _evidence(), [])
    assert m["ok"] and m["protocol"]["ok"] and m["protocol"]["passed"] == len(RULES) == 16
    assert len(m["protocol"]["rules"]) == 16 and all(r["ok"] for r in m["protocol"]["rules"])
    assert m["protocol"]["forms"]["legal_total"] == 30 and not m["protocol"]["forms"]["illegal_used"]
    assert m["protocol"]["inside"] == len(cfg["bodies"]) == m["body"]["count"] == m["life"]["total"]
    assert m["body"]["blocked"] == []
    assert m["life"]["green_count"] >= 10 and isinstance(m["life"]["complete"], bool)


def test_boundary_reject_appears_red_outside_protocol_bubble():
    cfg = _cfg(); rep = validate(cfg, declared_streams(cfg), None, 0.0)
    rej = [{"id": "bad.ui", "gate": "协议/色身", "reason": "R7 ui 为空"}, {"id": "bad.form", "gate": "协议", "reason": "F00 非法形态"}]
    m = boundary.build_model(cfg, rep, _evidence(), rej)
    assert m["protocol"]["blocked"] == 2 and len(m["protocol"]["outside"]) == 2
    bounds = {"x": 14.0, "y": 66.0, "w": 1700.0, "h": 650.0}
    prims = {p["id"]: p for p in boundary.boundary_primitives(bounds, m)}
    assert {"bubble.protocol", "bubble.body", "bubble.life", "canvas.title"} <= set(prims)
    proto = prims["bubble.protocol"]
    assert proto["stroke"] == "#5b8def" and proto["strokeWidth"] >= 2.5
    # 协议 R1–R16 逐条画在最大外框（协议汽泡）内；被拦项在协议汽泡左边界之外且为红色
    assert all(f"bubble.protocol.rule.{r['id']}" in prims for r in RULES)
    assert len([k for k in prims if k.startswith("bubble.protocol.rule.") and k.endswith(".text")]) == 16
    bx0 = proto["x"]
    for i in range(2):
        box = prims[f"blocked.{i}.box"]
        assert box["x"] + box["w"] < bx0 and box["stroke"] == "#e74c3c" and box["color"] == "#2b0d0d"
        assert "✖" in prims[f"blocked.{i}.title"]["text"]
    assert "泡外被拦 2" in prims["bubble.protocol.title"]["text"]
    # 三层由外到内嵌套：协议 ⊃ 色身 ⊃ 生活环境
    b, l = prims["bubble.body"], prims["bubble.life"]
    assert proto["x"] < b["x"] < l["x"] and proto["y"] < b["y"] < l["y"]
    assert b["x"] + b["w"] < proto["x"] + proto["w"] and l["x"] + l["w"] < b["x"] + b["w"]


def test_boundary_failed_rule_red_and_illegal_body_blocked():
    cfg = _cfg()
    bad = copy.deepcopy(cfg)
    bad["bodies"][0] = {"id": "bare", "role": "r", "fn": "f", "version": "1.0.0"}
    rep = validate(bad, declared_streams(bad), None, 0.0)
    m = boundary.build_model(bad, rep, {}, [])
    assert not m["protocol"]["ok"] and m["protocol"]["failed_rules"]
    assert m["protocol"]["forms"]["illegal_used"] and "F00" in m["protocol"]["forms"]["illegal_used"]
    assert any(x["id"] == "bare" for x in m["body"]["blocked"])
    prims = {p["id"]: p for p in boundary.boundary_primitives({"x": 14, "y": 66, "w": 1700, "h": 650}, m)}
    assert prims["bubble.protocol"]["stroke"] == "#e74c3c"
    first_bad = next(r["id"] for r in m["protocol"]["rules"] if not r["ok"])
    assert prims[f"bubble.protocol.rule.{first_bad}"]["stroke"] == "#ff6b6b"
    assert "✗" in prims[f"bubble.protocol.rule.{first_bad}.text"]["text"]


def test_meta_frame_syncs_boundary_and_rejected_diff():
    cfg = _cfg(); ev = _evidence()
    names = {c["name"] for c in cfg.get("streams") or []} | set(cfg.get("external_producers") or {})
    meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg))
    meta.state["证据"] = ev
    meta.state["被拦配置"] = []
    prims = {p["id"]: p for p in _prims(meta, cfg)}
    assert "R 16/16 通过" in prims["bubble.protocol.title"]["text"]
    assert "可见 17 体" in prims["bubble.body.title"]["text"]
    assert "泡外被拦 0" in prims["bubble.protocol.title"]["text"]
    assert "bubble.outside.empty" in prims
    # 被拦配置进入元统一体 state 后，下一帧增量更新红色外置项并改变协议汽泡计数
    meta.state["被拦配置"].append({"id": "bad.diff", "gate": "协议/色身", "reason": "R7 ui 为空"})
    prims2 = {p["id"]: p for p in _prims(meta, cfg)}
    assert "blocked.0.box" in prims2 and prims2["blocked.0.box"]["stroke"] == "#e74c3c"
    assert "bad.diff" in prims2["blocked.0.title"]["text"]
    assert "泡外被拦 1" in prims2["bubble.protocol.title"]["text"]
    assert "bubble.outside.empty" not in prims2
    bs = meta.boundary_state()
    assert bs["protocol"]["blocked"] == 1 and bs["protocol"]["outside"][0]["id"] == "bad.diff"
    table = meta.protocol_table()
    assert table["table"]["visual"]["boundary"]["protocol"]["blocked"] == 1


def test_workbench_reject_written_to_meta_and_valid_put_changes_model(tmp_path):
    import shutil
    shutil.copytree(ROOT / "v2" / "config", tmp_path / "config")
    shutil.copytree(ROOT / "v2" / "artifacts", tmp_path / "artifacts")
    meta = MetaBody(resolver=None, declared_streams=declared_streams(_cfg()))
    meta.projection = _cfg(); meta.state["配置库"] = _cfg()
    wb = Workbench(tmp_path / "config", tmp_path / "artifacts", meta=meta)
    bad = copy.deepcopy(meta.projection["bodies"][0])
    bad["ui"] = {"elements": []}
    res = wb.validate_payload({"body": bad})
    assert not res["ok"] and meta.state["被拦配置"] and meta.state["被拦配置"][-1]["id"] == bad["id"]
    m = meta.boundary_state()
    assert m["protocol"]["blocked"] >= 1 and any(x["id"] == bad["id"] for x in m["protocol"]["outside"])
    # 保存合法新体（复制 sink.factor 改 id）后，模型与图元即时增加该统一体与卡
    src = next(b for b in meta.projection["bodies"] if b["id"] == "sink.factor")
    body = {k: v for k, v in src.items() if k not in ("source", "_declared_fields")}
    body["id"] = "viz.sync.test"
    out = wb.put_body({"body": body})
    assert out["ok"] and out.get("pending_publish"), out
    pub = wb.publish_body("viz.sync.test", approvals=["human:reviewer-a", "human:reviewer-b"], release_notes="viz sync")
    assert pub["ok"], pub
    new_cfg = load_config(tmp_path / "config")
    rep = validate(new_cfg, declared_streams(new_cfg), None, 0.0)
    m2 = boundary.build_model(new_cfg, rep, _evidence(), [])
    assert m2["protocol"]["inside"] == len(new_cfg["bodies"]) == m["protocol"]["inside"] + 1
    prims = {p["id"]: p for p in boundary.boundary_primitives({"x": 14, "y": 66, "w": 1700, "h": 650}, m2)}
    assert f"可见 {m2['body']['count']} 体" in prims["bubble.body.title"]["text"]

def test_cold_start_bind_source_and_config_change_first_frame_and_boundary_ok():
    """M-05：冷启动真实装配链路——bind_source(meta) + 首条 ConfigChange 后产出首帧且边界态 ok。"""
    from v2.runtime.spawn import spawn

    rt = spawn(clock=lambda: 1.0)
    eng, sink, meta, cfg = rt["engine"], rt["sink"], rt["meta"], rt["config"]
    assert len(sink.frames) == 0 and len(sink.primitives) == 0
    assert meta.boundary_state().get("ok") is True
    sink.bind_source(meta)
    eng.publish("meta.config.changes", eng._envelope("Command", "ConfigChange", "meta.self", cfg, 1.0))
    for _ in range(5):
        eng.step()
    assert len(sink.frames) >= 1 and len(sink.primitives) > 0, "首条 ConfigChange 后必须渲染首帧/图元"
    st = meta.boundary_state()
    assert st.get("ok") is True and st.get("canvas") and st.get("body") and st.get("life")

