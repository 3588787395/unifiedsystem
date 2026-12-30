"""原 trading-life 业务链在新架构中的声明式替代行为测试。

覆盖：行情定时源→滚动均线→信号→风控下单→订单簿成交→持仓账户→绩效→延迟反馈，
六件事、三层结界、工作台加载与风控熔断。
"""
from __future__ import annotations

from pathlib import Path

from v2.engine.engine import dispatch
from v2.meta.boundary import boundary_gate
from v2.meta.completion import six_checks
from v2.meta.program_meta import ProgramMeta
from v2.runtime.program_spawn import spawn_program

ROOT = Path(__file__).resolve().parents[3]
CFG = ROOT / "v2" / "configs" / "trading-life"
PROGRAMS = ROOT / "v2" / "resources" / "programs"


def test_declarative_trading_life_pipeline_compiles_and_runs_cycle():
    rep = ProgramMeta(CFG, programs_dir=PROGRAMS, artifact_dir="/tmp/trade-test-art").validate()
    assert rep["ok"] is True
    now = [1.0]
    rt = spawn_program(clock=lambda: now[0], config_dir=CFG, programs_dir=PROGRAMS)
    eng = rt["engine"]
    for step in range(2):
        now[0] = float(step + 2)
        dispatch(eng, tick=True, max_rounds=64)
    outputs = [o for rec in eng.event_trace for d in (rec.get("deliveries") or []) for o in (d.get("outputs") or [])]
    streams = {o.get("stream") for o in outputs}
    assert {"market.bars", "factor.ma", "trade.signals", "trade.orders", "exec.fills", "trade.account", "trade.performance"} <= streams
    risk = eng.bodies["risk_gate"].state.raw_slot("L")
    assert risk["orders"] == 2 and risk["approved"] == 2
    acct = eng.bodies["position_account"].state.raw_slot("L")
    assert acct["fills"] == 2 and acct["position"] == 0.0
    assert acct["cash"] > 100000.0
    assert eng.timer.size() == 2


def test_declarative_trading_life_completion_boundary_and_workbench_ready():
    comp = six_checks(CFG, programs_dir=PROGRAMS)
    assert comp["ok"] is True
    assert all(c["ok"] for c in comp["checks"])
    bd = boundary_gate(CFG, programs_dir=PROGRAMS)
    assert bd["passed"] is True
    assert [layer["id"] for layer in bd["layers"]] == ["protocol", "colorbody", "life"]
    from v2.tools.program_workbench_app import WorkbenchSession
    sess = WorkbenchSession(CFG, programs_dir=PROGRAMS)
    st = sess.state()
    assert st["validation"]["ok"] is True
    assert len(st["bodies"]) == 8


def test_trading_life_risk_gate_halts_on_drawdown_feedback():
    rt = spawn_program(clock=lambda: 1.0, config_dir=CFG, programs_dir=PROGRAMS)
    eng = rt["engine"]
    env = eng._envelope("Event", "feedback", "test", {"drawdown": 0.06, "equity": 90000.0, "position": 0.0, "win_rate": 0.5}, 1.0)
    eng.publish("feedback.performance", env)
    dispatch(eng, tick=False, max_rounds=16)
    risk = eng.bodies["risk_gate"]
    assert risk.state.raw_slot("L")["halted"] is True
    sig = eng._envelope("Event", "signal", "test", {"side": 1, "price": 100.0, "symbol": "SH000001"}, 1.0)
    eng.publish("trade.signals", sig)
    dispatch(eng, tick=False, max_rounds=16)
    assert risk.state.raw_slot("L")["orders"] == 0


def test_workbench_run_sample_tick_drives_real_timers_and_outputs(tmp_path):
    import shutil
    from v2.tools.program_workbench_app import WorkbenchSession
    cfg = tmp_path / "trading-life"
    shutil.copytree(CFG, cfg)
    sess = WorkbenchSession(cfg, programs_dir=PROGRAMS)
    r = sess.run({"value": 3, "tick": True})
    assert r["ok"] is True
    rt = r["state"]["runtime"]
    assert rt["timer"]["fired"] == 6 and rt["timer"]["renewals"] == 6
    assert len(rt["outputs"]) == 24
    assert rt["states"]["market_feed"]["L"]["n"] == 3
    assert rt["states"]["factor_ma"]["L"]["count"] == 3
    assert any(o.get("stream") == "exec.fills" for o in rt["outputs"])
