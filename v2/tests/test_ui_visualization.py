"""UI 强制可视化（铁律 §四 / §六）：人须能在界面上而非命令行判断系统状态。

覆盖：
  - 六件事逐项画在卡片上，且颜色严格映射真值（绿=过/红=未过/灰=未验证）
  - 卡片边框三态与六件事一致
  - 详情查询返回六件事明细与形态号（数据源在元统一体，终端只画）
  - 协议表视图含 R1–R16 与 32 形态
  - 终端不计算：respond() 只转发给数据源
"""
from __future__ import annotations

import pytest

from v2.meta.canvas import SIX_LABELS, card_primitives
from v2.seal.body_form import derive

GREEN, RED, GREY = "#2ecc71", "#e74c3c", "#4a5568"

BODY = {
    "id": "probe.card",
    "role": "探针",
    "fn": "probe.fn",
    "subscribe": [{"stream": "a"}],
    "produce": [{"stream": "b"}],
    "state": {"schema": "s", "version": "1.0.0"},
    "ui": {"title": "t", "fn": "f", "state": {"field": "state"}, "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}},
}

ALL_PASS = {name: True for name, _ in SIX_LABELS}


def _cells(six):
    all_pass = bool(six) and all(six.values())
    status = {"green": all_pass, "verified": bool(six), "six": six, "red": bool(six) and not all_pass, "red_reason": "x"}
    prims = card_primitives(BODY, derive(BODY), (0.0, 0.0), status)
    cells = [p for p in prims if ".six." in p["id"] and not p["id"].endswith(".state")]
    frame = next(p for p in prims if p["id"].endswith(".frame"))
    return cells, frame


def test_six_cells_always_present():
    cells, _ = _cells({})
    assert len(cells) == 6, "每张卡必须恒有六格（缺证据也要画出，不能藏起来）"


def test_all_pass_is_all_green_and_green_border():
    cells, frame = _cells(ALL_PASS)
    assert [c["color"] for c in cells] == [GREEN] * 6
    assert frame["stroke"] == GREEN


def test_single_failure_turns_exactly_that_cell_red():
    """鉴别力：只有第 3 项未过 → 仅第 3 格红，其余绿。"""
    six = dict(ALL_PASS)
    six[SIX_LABELS[2][0]] = False
    cells, frame = _cells(six)
    assert cells[2]["color"] == RED
    assert all(c["color"] == GREEN for i, c in enumerate(cells) if i != 2)
    assert frame["stroke"] == RED


def test_no_evidence_is_all_grey_and_grey_border():
    cells, frame = _cells({})
    assert [c["color"] for c in cells] == [GREY] * 6
    assert frame["stroke"] == "#6b7787"


def test_cell_labels_map_to_six_checks():
    cells, _ = _cells(ALL_PASS)
    labels = [c.get("label", "") for c in cells]
    assert labels[0].startswith("C1产物")
    assert labels[5].startswith("C6删除")
    assert all("✓" in l for l in labels)


def test_spawned_meta_exposes_detail_and_protocol_table():
    from v2.meta.config_loader import load_config
    from v2.runtime.spawn import spawn

    runtime = spawn(clock=lambda: 1.0)
    meta = runtime["meta"]
    config = load_config(__import__("pathlib").Path(__file__).resolve().parents[1] / "config")
    meta.state["配置库"] = config
    meta.state["证据"] = {b["id"]: {"six": dict(ALL_PASS), "detail": {}} for b in config["bodies"]}

    detail = meta.detail_for(config["bodies"][0]["id"])
    assert detail["kind"] == "Detail"
    keys = [line["k"] for line in detail["lines"]]
    assert any("C1" in k for k in keys) and any("C6" in k for k in keys)
    assert any(k == "形态" for k in keys)

    table = meta.protocol_table()
    assert table["kind"] == "ProtocolTable"
    assert len(table["table"]["rules"]) == 16
    assert len(table["table"]["forms"]) == 32
    assert sum(1 for f in table["table"]["forms"] if not f["legal"]) == 2


def test_terminal_forwards_and_does_not_compute():
    """终端只转发：respond() 把请求交给数据源，自己不做判断。"""
    from v2.terminal.server import ExportSink

    calls: list[str] = []

    class Source:
        def detail_for(self, body_id: str):
            calls.append(f"detail:{body_id}")
            return {"kind": "Detail", "id": body_id, "lines": []}

        def protocol_table(self):
            calls.append("table")
            return {"kind": "ProtocolTable", "table": {"rules": [], "forms": []}}

    sink = ExportSink()
    sink.bind_source(Source())
    assert sink.respond({"type": "detail", "id": "x"})["kind"] == "Detail"
    assert sink.respond({"type": "protocol-table"})["kind"] == "ProtocolTable"
    assert sink.respond({"type": "hello"}) is None
    assert calls == ["detail:x", "table"]


def test_terminal_without_source_returns_none():
    from v2.terminal.server import ExportSink

    sink = ExportSink()
    assert sink.respond({"type": "detail", "id": "x"}) is None


@pytest.mark.parametrize("bad", [{"type": "detail"}, {"type": "unknown"}])
def test_terminal_ignores_unknown_requests(bad):
    from v2.terminal.server import ExportSink

    sink = ExportSink()
    assert sink.respond(bad) in (None,)
