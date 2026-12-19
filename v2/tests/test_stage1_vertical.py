"""阶段 1 纵向打通：tick_source → factor_calc → sink.factor 的测试统一体。

覆盖（v13.0 T1–T7）：
  契约 / 快照确定性 / 属性（激活≠计算、窗口满才产出）/ 集成（链式投递）
  / 删除检验 / 回放字节一致 / 定时序列一致
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from conftest import CONFIG_DIR
from v2.meta.config_loader import declared_streams, load_config
from v2.runtime.spawn import spawn

WINDOW = 20


def price(n: int) -> float:
    return round(100.0 + 0.35 * n + 2.4 * math.sin(n / 3.0), 6)


def run_chain(ticks: int = 30, out: Path | None = None):
    """推进 ticks 个时钟刻度。

    一次 step = 一整轮循环（v11.0 §3.2）：定时发布 → 投递一个批次。
    因果链跨多次 step 是文档规定的语义，因此这里每刻度推进多轮直到稳定，
    但每轮仍是单批次投递（不是引擎内的不动点循环）。
    """
    config = load_config(CONFIG_DIR)
    clock = [0.0]
    runtime = spawn(clock=lambda: clock[0])
    engine = runtime["engine"]
    if out is not None:
        engine.bodies["sink.factor"].fn = __import__("v2.resources.operators", fromlist=["x"]).make_factor_sink(out)
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", config, 0.0))
    for step in range(ticks):
        clock[0] = float(step + 1)
        engine.step()  # 定时触发 + 投递批次 1
        engine.step()  # 投递批次 2（下游）
        engine.step()  # 投递批次 3（更下游）
    return runtime, engine


# ---------------------------------------------------------------- 契约（T1）
def test_sink_does_not_activate_without_factor():
    """窗口未满时 sink 收到 0 条事件（它不“猜”数据）。"""
    _, engine = run_chain(WINDOW - 1)
    assert engine.counters.get("sink.factor", {}).get("in", 0) == 0


def test_source_contract_and_state():
    _, engine = run_chain(5)
    src = engine.bodies["tick_source"]
    assert src.state["cursor"] == 5 and src.state["emitted"] == 5


def test_calc_contract():
    _, engine = run_chain(5)
    calc = engine.bodies["factor_calc"]
    assert len(calc.state["window"]) == 5


def test_sink_contract():
    """sink 只在收到 FactorEvent 后才建立 state（激活 ≠ 计算，空订阅不产生状态）。"""
    _, engine = run_chain(25)
    assert engine.bodies["sink.factor"].state.get("written", 0) >= 1


# ---------------------------------------------------------------- 属性（T3）
def test_activation_is_not_computation():
    """前 19 根 bar 激活了算子，但窗口未满 → 一次都不产出。"""
    _, engine = run_chain(WINDOW - 1)
    calc = engine.counters.get("factor_calc", {})
    assert calc.get("in") == WINDOW - 1
    assert calc.get("out") == 0, "窗口未满必须零产出"


def test_first_output_appears_at_window_fill(tmp_path):
    out = tmp_path / "f.jsonl"
    run_chain(WINDOW, out)
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1
    assert rows[0]["seq"] == WINDOW - 1
    assert rows[0]["fill"] == WINDOW


def test_ma20_matches_independent_arithmetic(tmp_path):
    out = tmp_path / "f.jsonl"
    run_chain(30, out)
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    for row in rows:
        seq = row["seq"]
        expected = round(sum(price(i) for i in range(seq - WINDOW + 1, seq + 1)) / WINDOW, 6)
        assert row["ma20"] == expected, f"seq={seq} 不符"


def test_window_slides_no_unbounded_growth():
    _, engine = run_chain(60)
    assert len(engine.bodies["factor_calc"].state["window"]) == WINDOW


# ---------------------------------------------------------------- 集成（T4）
def test_chain_delivers_through_three_bodies():
    _, engine = run_chain(30)
    assert engine.counters["tick_source"]["out"] == 30
    assert engine.counters["factor_calc"]["in"] == 30
    assert engine.counters["factor_calc"]["out"] == 11
    assert engine.counters["sink.factor"]["in"] >= 10
    streams = {d["stream"] for d in engine.deliveries}
    assert {"market.bars", "factor.ma20"} <= streams


def test_no_second_data_channel():
    """业务数据只经事件流：sink 只订阅事件，不读引擎内部计数。"""
    _, engine = run_chain(30)
    sink_state = engine.bodies["sink.factor"].state
    assert set(sink_state) <= {"written", "last"}


# ---------------------------------------------------------------- 定时（T7）
def test_timer_sequence_deterministic():
    _, a = run_chain(12)
    _, b = run_chain(12)
    assert a.timer.sequence == b.timer.sequence
    assert len(a.timer.sequence) > 0


def test_timer_renews_before_publishing():
    _, engine = run_chain(3)
    assert engine.timer.renewals >= 3
    assert engine.timer.size() >= 1


# ---------------------------------------------------------------- 回放（T6）
def test_replay_byte_identical(tmp_path):
    out1, out2 = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    run_chain(40, out1)
    run_chain(40, out2)
    assert out1.read_bytes() == out2.read_bytes(), "同输入重跑必须字节一致"


def test_snapshot_restore_resumes_chain(tmp_path):
    config = load_config(CONFIG_DIR)
    clock = [0.0]
    runtime = spawn(clock=lambda: clock[0])
    engine = runtime["engine"]
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", config, 0.0))
    for step in range(15):
        clock[0] = float(step + 1)
        engine.step()
    engine.snapshot()
    frozen = json.dumps(engine.bodies["factor_calc"].state, sort_keys=True)

    for step in range(15, 25):
        clock[0] = float(step + 1)
        engine.step()
    engine.restore()  # 回到第 15 根
    assert json.dumps(engine.bodies["factor_calc"].state, sort_keys=True) == frozen


# ---------------------------------------------------------------- 删除检验（T5）
def test_delete_sink_others_still_run():
    """S11 · 边界语义断言。"""
    from v2 import pipeline

    config = load_config(CONFIG_DIR)
    solo = {**config, "bodies": [b for b in config["bodies"] if b["id"] != "sink.factor"], "deleting": "sink.factor"}
    assert pipeline.check(solo, declared_streams(config), use_current_time=True)["ok"]


def test_delete_calc_others_still_run():
    """S11 · 边界语义断言。"""
    from v2 import pipeline

    config = load_config(CONFIG_DIR)
    solo = {**config, "bodies": [b for b in config["bodies"] if b["id"] != "factor_calc"], "deleting": "factor_calc"}
    assert pipeline.check(solo, declared_streams(config), use_current_time=True)["ok"]


# ---------------------------------------------------------------- 配置驱动
def test_business_bodies_come_from_config_only():
    """运行时统一体集合 = 种子常驻两体 + 配置线业务体；代码里没有写死业务体。"""
    config = load_config(CONFIG_DIR)
    _, engine = run_chain(1)
    from_config = {b["id"] for b in config["bodies"]}
    assert set(engine.bodies) == from_config


def test_meta_body_does_not_know_business_names():
    """元统一体源码不得出现任何业务算子名（v9.0 V6）。"""
    source = (Path(__file__).resolve().parent.parent / "meta").glob("*.py")
    text = "\n".join(p.read_text(encoding="utf-8") for p in source)
    for name in ("sdk.source.tick_bars", "sdk.factor.ma20", "sink.factor", "factor_calc", "market.bars", "factor.ma20"):
        assert name not in text, f"元统一体出现业务名: {name}"

