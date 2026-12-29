"""同步可视化（同步 = 每个 ConfigChange/EvidenceUpdate 帧都更新）。

闸门结果、协议形态号、模块开关必须实时可见：
  - 元统一体渲染帧每个 ConfigChange 都发闸门/开关覆盖面板图元
  - 闸门过/不过与 formation.validate 逐体结果一致
  - M1–M11 chip 反映配置的 modules 块（缺省全开，防御式读取）
  - 终端侧面板切换的数据通路存在（面板由帧图元下发，终端只控制显隐）
"""
from __future__ import annotations

from pathlib import Path

from v2.core.protocol import form_number
from v2.meta.canvas import MODULE_LABELS
from v2.meta.meta_body import MetaBody, _gate_rows
from v2.seal.formation import validate

STATIC = Path(__file__).resolve().parents[1] / "terminal" / "static"
STREAMS = {"a", "b"}

BODY = {
    "id": "probe.gate",
    "role": "探针",
    "fn": "probe.fn",
    "state": {"schema": "s", "version": "1.0.0"},
    "subscribe": [{"stream": "a"}],
    "produce": [{"stream": "b"}],
    "timer": [{"kind": "pull", "interval": 1, "end_time": "inf"}],
    "children": [],
    "ui": {"title": True, "role": True, "fn": True, "state": {"field": "state"}, "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}, "timer": {"field": "timer"}},
    "modules": {"subscribe": True, "produce": False},
}

CONFIG = {"bodies": [BODY], "external_producers": {"a": "Engine"}, "streams": [{"name": "a"}, {"name": "b"}]}


def _meta(config: dict = CONFIG) -> MetaBody:
    meta = MetaBody(resolver=None, declared_streams=STREAMS)
    meta.projection = config
    return meta


def _frame_of(meta: MetaBody, event: dict) -> dict:
    _, out = meta.fn(None, event, None)
    return next(e for e in out if e["kind"] == "RenderFrame")["payload"]


def test_config_change_frame_emits_gate_switch_panel():
    """每个 ConfigChange 帧都发闸门/开关覆盖面板，且逐体列出形态号与开关 chip。"""
    meta = _meta()
    frame = _frame_of(meta, {"kind": "ConfigChange", "payload": CONFIG})
    gate = [op["primitive"] for op in frame["ops"] if op["primitive"]["id"].startswith("gate.")]
    ids = {p["id"] for p in gate}
    assert "gate.box" in ids and "gate.row.probe.gate" in ids
    row = next(p for p in gate if p["id"] == "gate.row.probe.gate")
    assert f"F{form_number(BODY):02d}" in row["text"] and "闸门过" in row["text"]
    assert all(f"{m}●" in row["text"] or f"{m}○" in row["text"] for m, _ in MODULE_LABELS)


def test_gate_status_matches_formation_validate():
    """闸门逐体结果与 formation.validate 的 problems 一致，总闸门 ok 亦一致。"""
    rows = _gate_rows(CONFIG, STREAMS)
    rep = validate(CONFIG, STREAMS, None, 0.0)
    failed = {p["where"] for p in rep["problems"]}
    assert rep["ok"] is True
    assert [r["pass"] for r in rows] == [b.get("id", "") not in failed for b in CONFIG["bodies"]]
    assert rows[0]["form"] == f"F{form_number(BODY):02d}"
    assert all(r["pass"] for r in rows)


def test_module_chips_reflect_modules_block():
    """模块 chip 反映配置 modules 块（**词键**）；缺块/缺项一律视为开，并兼容 M 码 list 写法。

    回归：M 码 / 词键错配会让 chip 恒为全开。本用例以词键构造，并直接断言渲染出的 ○，
    使错配实现（用 M 码查词键块）必然失败。
    """
    row = _gate_rows(CONFIG, STREAMS)[0]
    assert set(row["modules"]) == {word for _, word in MODULE_LABELS}
    assert row["modules"]["subscribe"] is True and row["modules"]["produce"] is False
    # 渲染层：produce 关 → M2 必须显示 ○，不得显示 ●（错配缺陷的直接回归）
    meta = _meta()
    frame = _frame_of(meta, {"kind": "ConfigChange", "payload": CONFIG})
    text = next(op["primitive"] for op in frame["ops"] if op["primitive"]["id"] == "gate.row.probe.gate")["text"]
    assert "M2○" in text and "M2●" not in text
    no_mods = {k: v for k, v in BODY.items() if k != "modules"}
    assert all(_gate_rows({"bodies": [no_mods], "external_producers": {"a": "Engine"}}, STREAMS)[0]["modules"].values())
    as_list = {**BODY, "modules": ["M2"]}
    listed = _gate_rows({"bodies": [as_list], "external_producers": {"a": "Engine"}}, STREAMS)[0]["modules"]
    assert listed["produce"] is True and listed["subscribe"] is False


def test_gate_panel_updates_on_config_change():
    """配置变更后面板必须同步更新（同步可视化，非静态截图）。"""
    meta = _meta()
    _frame_of(meta, {"kind": "ConfigChange", "payload": CONFIG})
    broken = {**CONFIG, "bodies": [{k: v for k, v in BODY.items() if k != "ui"}]}
    frame = _frame_of(meta, {"kind": "ConfigChange", "payload": broken})
    row = next(op["primitive"] for op in frame["ops"] if op["primitive"]["id"] == "gate.row.probe.gate")
    assert "闸门不过" in row["text"]
    assert validate(broken, STREAMS, None, 0.0)["ok"] is False


def test_terminal_gate_toggle_data_path():
    """终端侧：面板图元随帧到达，index.html 有按钮、terminal.js 按 gate. 前缀控制显隐。"""
    from v2.terminal.server import ExportSink

    meta = _meta()
    frame = _frame_of(meta, {"kind": "ConfigChange", "payload": CONFIG})
    sink = ExportSink()
    sink.on_frame(frame)
    assert [op for op in sink.frames[0]["ops"] if op["primitive"]["id"].startswith("gate.")]
    html = (STATIC / "design_workbench" / "index.html").read_text(encoding="utf-8")
    js = (STATIC / "renderer" / "terminal.js").read_text(encoding="utf-8")
    assert 'id="btn-gate"' in html
    assert "btn-gate" in js and "startsWith('gate.')" in js
