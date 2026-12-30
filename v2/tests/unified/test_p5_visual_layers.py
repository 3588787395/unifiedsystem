"""P5/P6：共性继承 + 个性插槽两层纯函数与 ui 三阶段同源投影。"""
from pathlib import Path
import yaml
from v2.meta import visual as vis
from v2.meta.program_meta import ProgramMeta

ROOT = Path(__file__).resolve().parents[3]
PROGRAMS = ROOT / "v2/resources/programs"


def _write(p: Path, d):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")


def test_common_layer_is_fixed_pure_function_with_15_elements_and_personal_slots():
    templates = vis.load_visual_templates()
    body = {"id": "b.operator", "role": "算子", "fn": "operator.window_guard", "params": {"limit": 4},
            "subscribe": [{"stream": "in"}], "produce": [{"stream": "out"}], "timer": [],
            "state": {"schema": "S", "version": "2.0.0"}, "ui": {"title": "Guard"},
            "children": [], "modules": {"ui": True, "view": True, "observe": False}}
    runtime = {"counters": {"b.operator": {"in": 3, "out": 2}},
               "states": {"b.operator": {"L": {"window": [1, 2], "count": 2}}},
               "outputs": [{"subject": "b.operator", "payload": {"count": 2}}]}
    a = vis.f_common(body, runtime, [], True)
    b = vis.f_common(body, runtime, [], True)
    assert a == b  # 纯函数：同输入同输出
    assert tuple(a) == tuple(f"C{i}" for i in range(1, 16))
    assert a["C1"]["title"] == "Guard" and a["C2"]["role"] == "算子"
    assert a["C3"]["in"] == 3 and a["C4"]["out"] == 2
    assert a["C11"]["dimmed"] == ["observe"] and a["C14"]["snapshot_version"] == "2.0.0"
    p = vis.f_personal(body, templates, runtime)
    assert p["template"] == "visual.operator"
    vals = {s["id"]: s["value"] for s in p["slots"]}
    assert vals["params"] == "limit=4" and vals["window"] == {"length": 2, "limit": 4}
    assert vals["last_output"] == {"count": 2}


def test_missing_or_unknown_visual_template_is_rejected():
    body = {"id": "b.x", "ui": {"title": "X"}, "visual_template": "no_such_template"}
    try:
        vis.f_personal(body)
    except vis.VisualTemplateError as exc:
        assert "VIS-TPL-01" in str(exc)
    else:
        raise AssertionError("缺可视化模板必须拒绝")
    bad = vis.check_visual_contracts({"bodies": [body]})
    assert bad and bad[0]["code"] == "VIS-TPL-01"


def test_three_stages_share_same_ui_source_and_program_meta_enforces_ui_required(tmp_path):
    templates = vis.load_visual_templates()
    body = {"id": "g", "fn": "operator.window_guard", "params": {"limit": 3}, "ui": {"title": "G"},
            "subscribe": [{"stream": "in"}], "produce": [{"stream": "out"}], "state": {"schema": "S", "version": "1.0.0"}}
    rt = {"counters": {"g": {"in": 2, "out": 1}}, "states": {"g": {"L": {"window": [1], "count": 1}}}, "outputs": []}
    view = vis.build_stages(body, templates, rt, [], True)
    assert set(view["stages"]) == {"config", "canvas", "runtime"}
    assert len({v["ui_source"] for v in view["stages"].values()}) == 1
    assert view["ui_source"] == "G"
    assert all(set(v["elements"]) == {f"C{i}" for i in range(1, 16)} for v in view["stages"].values())
    assert view["stages"]["config"]["common"]["C3"]["in"] == 0
    assert view["stages"]["runtime"]["common"]["C3"]["in"] == 2
    assert view["stages"]["runtime"]["personal"] == view["stages"]["config"]["personal"]
    # ui 必填：缺 ui 的配置在 ProgramMeta.validate 报 CFG-UI-01
    cfg = tmp_path / "cfg"
    _write(cfg / "streams/in.yaml", {"name": "in", "schema": "In", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(cfg / "streams/out.yaml", {"name": "out", "schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(cfg / "bodies/g/body.yaml", {"id": "g", "fn": "operator.window_guard", "version": "1.0.0", "params": {"limit": 3},
                                         "subscribe": [{"stream": "in"}], "produce": [{"stream": "out"}]})
    report = ProgramMeta(cfg, programs_dir=PROGRAMS).validate()
    assert report["ok"] is False and any(p["code"] == "CFG-UI-01" for p in report["problems"])


def test_workbench_exposes_same_ui_visual_three_stages_in_http_state():
    import tempfile
    from v2.tools.program_workbench_app import WorkbenchSession
    cfg = Path(tempfile.mkdtemp()) / "cfg"
    _write(cfg / "streams/in.yaml", {"name": "in", "schema": "In", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(cfg / "streams/out.yaml", {"name": "out", "schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(cfg / "bodies/g/body.yaml", {"id": "g", "fn": "operator.window_guard", "version": "1.0.0", "params": {"limit": 3},
                                        "ui": {"title": "G"}, "subscribe": [{"stream": "in"}], "produce": [{"stream": "out"}]})
    sess = WorkbenchSession(cfg, ROOT / "v2/resources/programs")
    st = sess.state()
    card = st["canvas_bodies"][0]
    assert set(card["visual"]["stages"]) == {"config", "canvas", "runtime"}
    assert card["visual"]["stages"]["canvas"]["common"]["C1"]["title"] == "G"
    assert any(sl["id"] == "window" for sl in card["visual"]["stages"]["canvas"]["personal"]["slots"])


def test_visual_template_cache_invalidates_same_size_same_mtime_content_change(tmp_path):
    import os
    d = tmp_path / "tpl"; d.mkdir()
    f = d / "t.yaml"
    f.write_text("slots: [{id: a, label: AAA}]\n", encoding="utf-8")
    a = vis.load_visual_templates(d)
    assert a["t"]["slots"][0]["label"] == "AAA"
    st = f.stat()
    f.write_text("slots: [{id: a, label: BBB}]\n", encoding="utf-8")
    assert f.stat().st_size == st.st_size
    os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))
    b = vis.load_visual_templates(d)
    assert b["t"]["slots"][0]["label"] == "BBB"


def test_visual_template_cache_is_bounded_and_returns_copies(tmp_path):
    old_max, old_cache = vis._TEMPLATE_CACHE_MAX, dict(vis._TEMPLATE_CACHE)
    try:
        with vis._TEMPLATE_LOCK:
            vis._TEMPLATE_CACHE.clear()
        vis._TEMPLATE_CACHE_MAX = 2
        for i in range(5):
            d = tmp_path / f"d{i}"; d.mkdir()
            (d / "t.yaml").write_text(f"slots: [{{id: x, label: L{i}}}]\n", encoding="utf-8")
            r = vis.load_visual_templates(d)
            assert r["t"]["slots"][0]["label"] == f"L{i}"
            r["t"]["slots"][0]["label"] = "MUTATED"
            assert vis.load_visual_templates(d)["t"]["slots"][0]["label"] == f"L{i}"
        with vis._TEMPLATE_LOCK:
            assert len(vis._TEMPLATE_CACHE) <= 2
    finally:
        vis._TEMPLATE_CACHE_MAX = old_max
        with vis._TEMPLATE_LOCK:
            vis._TEMPLATE_CACHE.clear(); vis._TEMPLATE_CACHE.update(old_cache)
