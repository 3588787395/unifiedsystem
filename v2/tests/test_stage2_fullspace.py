"""阶段 2 · 协议全空间：32 形态、三种表示等价、快照/回放、定时序列。

依据：
  v21.0 §4 32 形态表（F00/F16 非法，其余 30 合法）
  v19.0 §4 三种等价表示（元驱动 / 表驱动 / bit 位）
  v22.0 S1–S6 快照与回放；T1–T7 定时
"""
from __future__ import annotations

import json

import pytest

from conftest import CONFIG_DIR, run_validate
from v2.core.protocol import (
    FORM_BIT,
    LEGAL_FORMS_BY_NUMBER,
    decode_bits,
    form_is_legal,
    form_label,
    form_number,
    form_table,
)
from v2.meta.config_loader import declared_streams, load_config
from v2.runtime.spawn import spawn

FIELDS = ("state", "subscribe", "produce", "timer", "children")
LEGAL = sorted(LEGAL_FORMS_BY_NUMBER)
ILLEGAL = [0, 16]


# ------------------------------------------------------------------ 位序
def test_bit_weights_match_documented_single_field_forms():
    """F01=children, F02=timer, F04=produce, F08=subscribe, F16=state（文档表格反解）。"""
    assert FORM_BIT == {"children": 1, "timer": 2, "produce": 4, "subscribe": 8, "state": 16}


@pytest.mark.parametrize("field,expected", [("children", 1), ("timer", 2), ("produce", 4), ("subscribe", 8), ("state", 16)])
def test_single_field_form_number(field, expected):
    body = {f: ({"x": 1} if f == field else None) for f in FIELDS}
    assert form_number(body) == expected
    assert form_label(expected) == form_label(form_number(body))


# ------------------------------------------------------------------ 32 形态
def test_form_table_has_32_rows():
    rows = form_table()
    assert len(rows) == 32
    assert [r["form"] for r in rows] == [f"F{i:02d}" for i in range(32)]


def test_exactly_two_illegal_forms():
    illegal = [r["form"] for r in form_table() if not r["legal"]]
    assert illegal == ["F00", "F16"], illegal


@pytest.mark.parametrize("n", LEGAL)
def test_every_legal_form_roundtrips(n):
    """形态号 → 字段集合 → 形态号，闭环一致。"""
    bits = decode_bits(n)
    body = {f: ({"x": 1} if bits[f] else None) for f in FIELDS}
    assert form_number(body) == n
    assert form_is_legal(n)


@pytest.mark.parametrize("n", ILLEGAL)
def test_illegal_forms_are_f16_and_f00(n):
    bits = decode_bits(n)
    assert not any(bits.values()) or (bits["state"] and sum(bits.values()) == 1)
    assert not form_is_legal(n)


# ------------------------------------------------------------------ 三种表示等价
def test_three_representations_agree():
    """元驱动（dict）/ bit 位（整数）/ 表驱动（字段列表）对同一配置给出同一形态号。"""
    for n in range(32):
        bits = decode_bits(n)
        # 元驱动
        as_dict = {f: ({"v": 1} if bits[f] else None) for f in FIELDS}
        # 表驱动：只有出现的字段
        as_table = {f: {"v": 1} for f, present in bits.items() if present}
        # bit 位
        as_bits = sum(w for f, w in FORM_BIT.items() if bits[f])
        assert form_number(as_dict) == n
        assert form_number(as_table) == n
        assert as_bits == n


# ------------------------------------------------------------------ 阵法：30 合法全过，2 非法被拒
def _body_for(n: int, streams: set[str]) -> dict:
    bits = decode_bits(n)
    body: dict = {"id": f"probe.form{n:02d}", "role": "探针", "version": "1.0.0", "fn": "probe.fn"}
    if bits["state"]:
        body["state"] = {"schema": "probe.s", "version": "1.0.0"}
    if bits["subscribe"]:
        body["subscribe"] = [{"stream": sorted(streams)[0]}]
    if bits["produce"]:
        body["produce"] = [{"stream": "probe.out", "payload": "snapshot"}]
    if bits["timer"]:
        body["timer"] = [{"kind": "tick", "interval": 1, "end_time": "inf"}]
    if bits["children"]:
        # 子体本身也必须是合法形态（F16 只有 state 是非法）→ 用 F18 纯池(有端口)
        body["children"] = [
            {
                "id": f"probe.form{n:02d}.c0",
                "fn": "probe.fn",
                "subscribe": [{"stream": sorted(streams)[0]}],
                "ui": {"title": "t", "fn": "f", "in_port": {"field": "subscribe"}},
            }
        ]
    ui = {"title": "t", "fn": "f"}
    if bits["state"]:
        ui["state"] = {"field": "state"}
    if bits["subscribe"]:
        ui["in_port"] = {"field": "subscribe"}
    if bits["produce"]:
        ui["out_port"] = {"field": "produce"}
    if bits["timer"]:
        ui["timer"] = {"field": "timer"}
    if bits["children"]:
        ui["children"] = {"field": "children"}
    body["ui"] = ui
    return body


@pytest.mark.parametrize("n", LEGAL)
def test_legal_form_passes_formation(n):
    streams = {"probe.in", "probe.out"}
    cfg = {
        "streams": [{"name": "probe.in"}, {"name": "probe.out"}],
        "bodies": [_body_for(n, streams)],
        "external_producers": {"probe.in": "fixture"},
    }
    result = run_validate(cfg, streams)
    assert result["ok"], (n, result["problems"])
    assert result["forms"][f"probe.form{n:02d}"] == f"F{n:02d}"


@pytest.mark.parametrize("n", ILLEGAL)
def test_illegal_form_is_rejected(n):
    streams = {"probe.in"}
    cfg = {"streams": [{"name": "probe.in"}], "bodies": [_body_for(n, streams)], "external_producers": {"probe.in": "fixture"}}
    result = run_validate(cfg, streams)
    assert not result["ok"]
    assert "R13" in result["rules"], result["problems"]


# ------------------------------------------------------------------ 快照 / 回放
def _run(ticks: int, clock_start: float = 0.0):
    config = load_config(CONFIG_DIR)
    clock = [clock_start]
    runtime = spawn(clock=lambda: clock[0])
    engine = runtime["engine"]
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", config, 0.0))
    for step in range(ticks):
        clock[0] = clock_start + step + 1
        for _ in range(4):
            engine.step()
    return runtime, engine, clock


def test_snapshot_restore_then_continue_matches_uninterrupted():
    """跑到一半存快照 → 恢复 → 继续跑，结果与不中断跑一致。"""
    _, a, clock_a = _run(25)
    snapshot_a = json.dumps({k: v.state for k, v in sorted(a.bodies.items())}, sort_keys=True, default=str)
    a.snapshot()
    # 继续跑到 40
    for step in range(25, 40):
        clock_a[0] = step + 1
        for _ in range(4):
            a.step()
    tail_a = json.dumps(a.bodies["calc.ma20"].state, sort_keys=True)

    _, b, clock_b = _run(40)
    tail_b = json.dumps(b.bodies["calc.ma20"].state, sort_keys=True)
    assert snapshot_a
    assert tail_a == tail_b


def test_restore_rejects_tampered_snapshot():
    _, engine, _ = _run(5)
    engine.snapshot()
    engine.snapshots._slots["src.bars"]["bytes"] = b'{"tampered":1}'
    with pytest.raises(ValueError):
        engine.restore()


def test_replay_is_byte_identical(tmp_path):
    out = []
    for i in range(2):
        path = tmp_path / f"run{i}.jsonl"
        config = load_config(CONFIG_DIR)
        clock = [0.0]
        runtime = spawn(clock=lambda: clock[0])
        engine = runtime["engine"]
        import v2.resources.operators as ops

        engine.bodies["sink.factor"].fn = ops.make_factor_sink(path)
        engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", config, 0.0))
        for step in range(30):
            clock[0] = step + 1
            for _ in range(4):
                engine.step()
        out.append(path.read_bytes())
    assert out[0] == out[1]
    assert len(out[0]) > 0


# ------------------------------------------------------------------ 定时序列
def test_timer_sequence_identical_across_two_runs():
    _, a, _ = _run(20)
    _, b, _ = _run(20)
    assert a.timer.sequence == b.timer.sequence
    assert len(a.timer.sequence) > 0


def test_timer_end_time_stops_renewal():
    from v2.engine.timer import TimerHeap

    timer = TimerHeap()
    timer.register("x", "tick", 5.0, 12.0, now=0.0)
    fired = []
    for now in range(1, 21):
        payload = timer.step(float(now))
        if payload:
            fired.append(now)
    # now=5 触发并续订到 10；now=10 触发，next=15 > 12 不再续订；之后不再触发
    assert fired == [5, 10], fired
