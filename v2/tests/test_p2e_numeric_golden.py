"""P2-e G3 数值覆盖：8 类非可推导行为体的固定黄金数值向量（仅断言硬编码期望）。"""
from __future__ import annotations

from v2.tools import p2e_numeric_golden as g


def test_eight_actor_numeric_golden_vectors():
    rep = g.build_report()
    assert rep["ok"] is True, rep
    assert rep["actor_count"] == 8
    assert rep["actors_failed"] == []
    for name in ("tick_source", "exec.order", "factor.perf", "src.signal",
                 "signal_pool", "dashboard_view", "materializer", "test.runner"):
        assert rep["actors"][name]["ok"] is True, (name, rep["actors"][name])
        assert rep["actors"][name]["assertions"] >= 3
