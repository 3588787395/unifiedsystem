from __future__ import annotations

import json
import math
import time
from pathlib import Path

import pytest

from v2.runtime.trading_data import (
    AccountReconciler, BacktestLiveAdapter, BacktestTimerParity, CashManager, ComplianceChecker,
    CorporateActionSource, DataCleaningGroup, DeltaBaselineTracker, FundamentalRecord, FundamentalSource,
    HotFieldModel, IdempotencyTTLCache, LeaveRecorder, LiquidityEstimator, LiquidityRiskGuard,
    LiveExecutionAdapter, MarketDrivenFlow, OrderLifecycle, OutlierDetector, PartitionPoolAligner,
    SimExecutionAdapter, StrategyModeSwitch, SyntheticEventSource, VirtualClock,
    distinguish_field_state,
)
from v2.runtime.debug_panels import (
    REPRESENTATIVE_FUNCTION_FAMILIES, REPRESENTATIVE_PORT_FAMILIES, acceptance_record, assert_panels_complete,
    build_debug_panels, check_fused_layout, check_visual_negative_rules, default_panel_prefs,
    linked_panel_selection, toggle_panel, visual_grammar_coverage,
)
from v2.runtime.refactor_gates import (
    DeleteCycleChecker, PerformanceBaseline, ProtocolChangeGate, RefactorGate, SchemaEvolutionGate,
    SemanticDiffError, apply_port_map, function_family, incremental_batch_cross_validate,
    lint_semantic_diff, research_production_split, semantic_diff_record,
)
from v2.runtime.governance import (
    AIWhitelist, AcceptanceLedger, BootstrapGate, ConstraintDensity, ConstantCoreEscapeValidator,
    EscapeHatchRegistry, FiveLayerInterlock, MetaBoundaryScanner, PolicyViolation, RuntimeBoundarySupervisor,
    SSOTGuard, ScenarioAcceptanceGate, StateAccessGuard, TestRunnerHealing, ThreePrinciples,
    assert_event_return_only, check_terms_consistency, classify_danger_signal,
)
from v2.seal.port_registry import MINIMAL_REQUIRED, PORT_FAMILY_REGISTRY, minimal_family_coverage, validate_family
from v2.seal.port_linter import lint_ports


# ---------- port registry ----------
def test_r114_port_registry_complete_fields_and_minimal_set():
    assert len(PORT_FAMILY_REGISTRY) >= 157
    assert minimal_family_coverage()["ok"] is True
    for name in MINIMAL_REQUIRED:
        assert name in PORT_FAMILY_REGISTRY
    sample = ["Normal", "Filtered", "Keyed", "Ordered", "Causal", "Timer", "TimerTrigger", "PoolWrite",
              "PoolCommand", "PoolSnapshot", "Delta", "Snapshot", "Command", "Metric", "Alert",
              "Field", "StrategyForward", "Audit", "MarketData", "Fundamental", "OrderState",
              "CrossProcess", "ProcessBoundary"]
    for name in sample:
        assert name in PORT_FAMILY_REGISTRY
        assert validate_family(name) == []
    for name, row in PORT_FAMILY_REGISTRY.items():
        for key in ("name", "direction", "sem", "schema_domain", "allowed_roles", "forbidden_roles", "default_match", "linter_rule", "visual_mark"):
            assert key in row and row[key] not in (None, ""), (name, key)
            if key != "forbidden_roles":
                assert row[key] != [], (name, key)
        assert {"S", "K", "M", "V"} <= set(row["default_match"]), name
    assert validate_family("NoSuchFamily") == ["未注册端口族: NoSuchFamily"]


def test_r114_port_linter_dimension_direction_and_valence_checks():
    good = {"streams": [{"name": "s", "schema": "Bar", "schema_version": "1.0.0", "partitionKey": "symbol", "order": "fifo", "payloadSemantics": "delta", "valence": 2}],
            "bodies": [{"id": "a", "produce": [{"stream": "s", "schema": "Bar", "schemaVersion": "1.0.0", "partition_key": "symbol", "order": "fifo", "payloadSemantics": "delta", "port_family": "Delta"}]},
                       {"id": "b1", "subscribe": [{"stream": "s", "schema": "Bar", "schemaVersion": "1.0.0", "partition_key": "symbol", "order": "fifo", "payloadSemantics": "delta", "port_family": "Delta"}]},
                       {"id": "b2", "subscribe": [{"stream": "s", "schema": "Bar", "schemaVersion": "1.0.0", "partition_key": "symbol", "order": "fifo", "payloadSemantics": "delta", "port_family": "Delta"}]}]}
    assert lint_ports(good)["ok"] is True
    bad = {"streams": [{"name": "s", "schema": "A", "schema_version": "1.0.0", "direction": "out", "partitionKey": "k1", "order": "fifo", "payloadSemantics": "delta", "valence": 1}],
           "bodies": [{"id": "a", "produce": [{"stream": "s", "schema": "A", "schemaVersion": "1.0.0", "partition_key": "k1", "order": "fifo", "payloadSemantics": "delta", "port_family": "Delta"}]},
                      {"id": "b1", "subscribe": [{"stream": "s", "schema": "B", "schemaVersion": "2.0.0", "partition_key": "k2", "order": "causal", "payloadSemantics": "snapshot", "port_family": "Snapshot"}]},
                      {"id": "b2", "subscribe": [{"stream": "s", "schema": "A", "partition_key": "k1", "port_family": "Delta"}]}]}
    codes = set(lint_ports(bad)["codes"])
    assert {"E-PORT-02", "E-PORT-04", "E-PORT-05", "E-PORT-06", "E-PORT-09", "E-PORT-10", "E-PORT-13"} <= codes
    # 显式物化适配器放行 sem 不匹配；仅Out族用于subscribe被拒
    adapted = json.loads(json.dumps(bad))
    adapted["bodies"][0]["produce"][0]["materialize_adapter"] = "materializer"
    adapted["bodies"][1]["subscribe"][0]["partition_key"] = "k1"
    adapted["bodies"][1]["subscribe"][0]["order"] = "fifo"
    adapted["bodies"][1]["subscribe"][0]["schema"] = "A"
    adapted["bodies"][1]["subscribe"][0]["schemaVersion"] = "1.0.0"
    assert "E-PORT-09" not in lint_ports(adapted)["codes"]


# ---------- 交易数据/清洗/执行链路 ----------
def test_r114_fundamental_source_pit_and_no_lookahead():
    src = FundamentalSource([FundamentalRecord("AAA", "eps", 1.2, "2026Q1", 10.0, 20.0)])
    assert src.query("AAA", "eps", 15.0) is None
    assert src.query("AAA", "eps", 20.0).value == 1.2
    assert src.events_at(20.0)[0]["kind"] == "FundamentalEvent"
    src.publish(FundamentalRecord("AAA", "eps", 1.5, "2026Q2", 30.0, 40.0))
    with pytest.raises(ValueError):
        src.publish(FundamentalRecord("AAA", "eps", 9.0, "2026Q3", 50.0, 45.0))
    assert src.assert_no_lookahead("AAA", "eps", 39.0, FundamentalRecord("AAA", "eps", 1.5, "2026Q2", 30.0, 40.0)) is False


def test_r114_corporate_actions_dividend_split_merger_delist():
    cal = CorporateActionSource()
    cal.add("AAA", "dividend", 1.0, per_share=0.5)
    cal.add("AAA", "split", 2.0, ratio=2.0)
    cal.add("AAA", "merger", 3.0, acquirer="BBB", exchange_ratio=0.5)
    cal.add("CCC", "delist", 3.0)
    portfolio = {"AAA": {"qty": 100.0, "cash": 0.0}, "CCC": {"qty": 5.0, "cash": 0.0}}
    prices = {"AAA": [100.0, 110.0]}
    r1 = cal.apply(portfolio, prices, 3.0)
    assert len(r1["applied"]) == 4
    assert portfolio["AAA"]["cash"] == pytest.approx(50.0)
    assert portfolio["AAA"]["qty"] == pytest.approx(0.0)
    assert portfolio["BBB"]["qty"] == pytest.approx(100.0)
    assert portfolio["CCC"]["delisted"] is True
    assert prices["AAA"] == pytest.approx([50.0, 55.0])
    # 幂等重放不再重复调整
    assert cal.apply(portfolio, prices, 3.0)["applied"] == []
    with pytest.raises(ValueError):
        cal.add("AAA", "unknown", 4.0)


def test_r114_cleaning_group_event_time_missing_outlier_lookahead():
    group = DataCleaningGroup()
    rows = [{"event_time": 1, "x": None, "available_at": 1}, {"event_time": 2, "x": 10.0, "available_at": 2},
            {"event_time": 3, "x": 10.5, "available_at": 4}, {"event_time": 4, "x": 11.0, "available_at": 1},
            {"event_time": 5, "x": 11.5, "available_at": 1}, {"event_time": 6, "x": 300.0, "available_at": 1}]
    res = group.clean(rows, ["x"], max_lag=0)
    assert [r["event_time"] for r in res["rows"]] == [1, 2, 3, 4, 5, 6]
    # 缺失行被显式标记（默认 explicit_mark），不静默忽略
    missing_rows = [r for r in res["rows"] if r.get("_x_missing")]
    assert missing_rows and res["missing_marks"]
    # 异常值原值保留在 _raw 并产出告警
    assert any(a["kind"] == "OutlierAlert" for a in res["outliers"])
    assert any(r["x"] == 300.0 and r.get("_raw") == 300.0 and r.get("x_outlier") for r in res["rows"])
    # available_at > event_time 被 lookahead 检出
    assert res["lookahead"] and res["ok"] is False
    with pytest.raises(ValueError):
        group.time_aligner.align([{"x": 1.0}])
    # 其他缺失策略
    rows2 = [{"event_time": 1, "a": 1.0, "b": 2.0}, {"event_time": 2, "a": None, "b": None}, {"event_time": 3, "a": 3.0, "b": 4.0}]
    g2 = DataCleaningGroup(); g2.missing.policy = {"a": "prev", "b": "interpolate"}
    filled, marks = g2.missing.handle(rows2, ["a", "b"])
    assert filled[1]["a"] == 1.0 and filled[1]["b"] == 3.0 and len(marks) == 2
    g3 = DataCleaningGroup(); g3.missing.policy = {"a": "mean"}
    filled3, _ = g3.missing.handle(rows2, ["a"]); assert filled3[1]["a"] == pytest.approx(2.0)


def test_r114_idempotency_ttl_cache_dedup_and_expiry():
    cache = IdempotencyTTLCache(ttl=10.0)
    events = [{"id": "e1", "payload": {"idempotency_key": "k1"}}, {"id": "e2", "payload": {"idempotency_key": "k1"}},
              {"id": "e3", "payload": {"idempotency_key": "k2"}}]
    out = cache.filter_events(events, lambda e: 0.0)
    assert [e["id"] for e in out] == ["e1", "e3"]
    assert cache.duplicates == 1 and cache.accept("k1", 5.0) is False
    assert cache.accept("k1", 11.0) is True and cache.expired >= 1


def test_r114_liquidity_cash_and_liquidity_risk_guard():
    est = LiquidityEstimator(3).estimate([
        {"close": 100, "volume": 1000, "shares_outstanding": 10000, "bid": 99.5, "ask": 100.5},
        {"close": 102, "volume": 1200, "shares_outstanding": 10000, "bid": 101.5, "ask": 102.5}])
    assert est["amihud"] > 0 and est["turnover"] == pytest.approx(0.11) and est["spread"] == pytest.approx(((100.5 - 99.5) / 100.5 + (102.5 - 101.5) / 102.5) / 2)
    cm = CashManager(0.05, 0.02)
    alloc = cm.allocate(1000.0, redemption=100.0, margin=50.0)
    assert alloc["covers_obligations"] is True and alloc["cash_ratio"] == pytest.approx(0.17)
    guard = LiquidityRiskGuard(0.10)
    assert guard.check_order("AAA", 50.0, 1000.0)["allowed"] is True
    shaved = guard.check_order("AAA", 150.0, 1000.0)
    assert shaved["allowed"] and shaved["qty"] == pytest.approx(100.0) and shaved["shaved"] == pytest.approx(50.0)
    blocked = guard.check_order("AAA", 10.0, 1000.0, held_qty=100.0)
    assert blocked["allowed"] is False and "liquidity_block" in blocked["reason"]


def test_r114_compliance_check_blocks_and_audits():
    cc = ComplianceChecker(restricted=["BAN"], max_position=100.0, disclosure_line=80.0)
    r1 = cc.check("BAN", "buy", 10, 10)
    assert r1["ok"] is False and "restricted_list" in r1["reasons"]
    r2 = cc.check("OK", "buy", 90, 90)
    assert r2["ok"] is True and r2["disclosure_required"] is True
    r3 = cc.check("OK", "buy", 20, 120)
    assert r3["ok"] is False and "max_position" in r3["reasons"]
    assert len(cc.audit) == 3 and all("blocked" in x for x in cc.audit)


def test_r114_order_lifecycle_strict_state_machine_and_reconcile():
    o = OrderLifecycle("ord1", 10)
    assert o.state == "NEW"
    with pytest.raises(ValueError):
        o.apply("FILL", 5)  # NEW 不得跳到 PARTIAL/FILLED
    with pytest.raises(ValueError):
        o.apply("FILL_ALL")
    assert o.apply("ACK") == "ACKED"
    assert o.apply("FILL", 4) == "PARTIAL"
    with pytest.raises(ValueError):
        o.apply("FILL", 7)  # 超量
    assert o.apply("FILL", 6) == "FILLED"
    with pytest.raises(ValueError):
        o.apply("CANCEL")  # 终态不可再迁移
    o2 = OrderLifecycle("ord2", 5); o2.apply("REJECT"); assert o2.state == "REJECTED"
    o3 = OrderLifecycle("ord3", 5); o3.apply("ACK"); o3.apply("CANCEL"); assert o3.state == "CANCELED"
    rec = AccountReconciler(tolerance=1e-6)
    ok = rec.reconcile({"positions": {"A": 10}, "cash": {"USD": 100}}, {"positions": {"A": 10}, "cash": {"USD": 100}})
    assert ok["ok"] is True
    bad = rec.reconcile({"positions": {"A": 10}, "cash": {"USD": 100}}, {"positions": {"A": 9}, "cash": {"USD": 95}})
    assert bad["ok"] is False and len(bad["alerts"]) == 2 and bad["alerts"][0]["kind"] == "ReconAlert"


def test_r114_synthetic_event_isolation_and_backtest_live_adapter_equivalence():
    ev = SyntheticEventSource.make("BarEvent", {"close": 1}, stream="synthetic.bars", seq=1)
    assert ev["synthetic"] is True and SyntheticEventSource.assert_isolated([ev]) is True
    with pytest.raises(ValueError):
        SyntheticEventSource.make("BarEvent", {}, stream="market.bars")
    assert SyntheticEventSource.assert_isolated([{"synthetic": True, "stream": "market.bars"}]) is False
    clock_b = VirtualClock(100.0); clock_l = VirtualClock(100.0)
    orders = [{"kind": "OrderRequest", "payload": {"id": "o1", "qty": 5}}]
    def run(clock, adapter):
        out = []
        for _ in range(3):
            step = BacktestLiveAdapter(clock, adapter).step(orders)
            out.append(step); clock.advance(1.0)
        return out
    a = run(clock_b, SimExecutionAdapter(price=10.0))
    b = run(clock_l, SimExecutionAdapter(price=10.0))
    assert a == b and a[0]["events"][0]["payload"]["status"] == "FILLED"
    live = BacktestLiveAdapter(clock_l, LiveExecutionAdapter(lambda req: {"order_id": req["order"]["id"], "status": "ACKED"}))
    live_out = live.step(orders)
    assert live_out["events"][0]["payload"]["adapter"] == "live"
    assert live_out["events"][0]["payload"]["status"] == "ACKED"


def test_r114_delta_baseline_resync_on_wrong_generation():
    tr = DeltaBaselineTracker(); tr.set_baseline("ent1", 1)
    ok = tr.apply_delta("ent1", {"base_generation": 1, "changes": {"x": 2}}, {"x": 1})
    assert ok["applied"] is True and ok["state"] == {"x": 2}
    bad = tr.apply_delta("ent1", {"base_generation": 1, "changes": {"x": 9}}, {"x": 2})
    assert bad["applied"] is False and bad["state"] == {"x": 2}
    assert bad["events"][0]["kind"] == "ResyncRequestEvent" and bad["events"][0]["stream"] == "resync.requests"
    missing = tr.apply_delta("ent2", {"base_generation": 1, "changes": {"x": 1}}, {})
    assert missing["applied"] is False and missing["events"][0]["kind"] == "ResyncRequestEvent"


def test_r114_hot_fields_strategy_flow_leave_partition_timer_parity():
    model = HotFieldModel(count=3)
    snap0 = model.snapshot()
    evs = model.step(0.02, 5.0)
    assert 3 <= len(model.fields) <= 5 and len(evs) == 3 and all(e["kind"] == "FieldEvent" for e in evs)
    assert model.snapshot() != snap0
    model2 = HotFieldModel(count=3); model2.step(0.02, 5.0)
    assert model2.snapshot() == model.snapshot(), "热点演化必须确定性行情驱动，非随机"
    with pytest.raises(ValueError):
        HotFieldModel(count=2)
    sw = StrategyModeSwitch("balanced")
    assert sw.params["participation"] == 0.10
    sw.switch("conservative"); assert sw.params["participation"] == 0.05 and len(sw.history) == 2
    with pytest.raises(ValueError):
        sw.switch("invalid")
    fv = MarketDrivenFlow.flow_vector(0.03, 5.0, 0.02)
    assert fv["source"] == "market+field" and fv["dx"] > 0 and fv["speed"] > 0
    assert MarketDrivenFlow.flow_vector(-0.03, 5.0, -0.02)["dx"] < 0
    assert distinguish_field_state(None) == "no_field"
    assert distinguish_field_state([{"id": "hotspot.0", "strength": 0.0}]) == "zero_field"
    assert distinguish_field_state([{"id": "hotspot.0", "strength": 0.4}]) == "active_field"
    lr = LeaveRecorder(fade_ticks=4)
    assert lr.record_leave("AAA", True, 1) is None
    ev = lr.record_leave("AAA", False, 2, x=1.0, y=2.0)
    assert ev["op"] == "leave" and ev["animation"]["kind"] == "leave_fade"
    assert lr.active_animation("AAA", 2)["opacity"] == pytest.approx(1.0)
    assert lr.active_animation("AAA", 6)["opacity"] == pytest.approx(0.0)
    assert lr.active_animation("AAA", 7) is None
    align = PartitionPoolAligner.check({"partitionKey": "symbol"}, {"groupKey": "symbol"})
    assert align["ok"] is True
    assert PartitionPoolAligner.check({"partitionKey": "symbol"}, {"groupKey": "sector"})["ok"] is False
    specs = [{"id": "fast", "interval": 1.0, "end_time": 4.0}, {"id": "slow", "interval": 2.0, "end_time": 4.0}]
    assert BacktestTimerParity.sequence("backtest", specs, 4.0) == BacktestTimerParity.sequence("live", specs, 4.0)
    assert len(BacktestTimerParity.sequence("backtest", specs, 4.0)) == 6


# ---------- 调试面板 / 可视化负向规则 ----------
def test_r114_debug_panels_complete_collapsible_default_on_prod_off_and_linkage():
    rt = {"now": 12.0, "counters": {"in": 2}, "timer": {"fired": 1, "running": [{"body": "a"}]}, "engine": {"digest": "d1"},
          "op_trace": [{"body": "a", "kind": "BarEvent", "elapsed_ms": 0.5, "stream": "in"}],
          "event_trace": [{"id": "Event:1", "kind": "BarEvent", "consumer": "a", "subject": "a"}],
          "fn_trace": [{"body": "a", "fn_calls": 1, "elapsed_ms": 0.5, "in_kind": "BarEvent", "out_kinds": ["Out"]}],
          "states": {"a": {"slots": ["L", "E", "C", "B", "S", "V"], "slot_values": {"L": {"window": [1]}, "E": {}, "C": {}, "B": {}, "S": {"n": 1}, "V": {}}, "snapshot_bytes": 123, "state": {"window": [1], "n": 1}}},
          "ports": [{"name": "market.bars", "family": "Bar", "direction": "in", "role": "source", "backpressure": "block", "partitionKey": "symbol", "ordering": "fifo", "schema": "Bar", "sem": "event", "valence": 2}],
          "port_errors": [], "port_refs": []}
    res = build_debug_panels(rt, selected_body="a")
    assert assert_panels_complete(res) == []
    assert res["panel_ids"] == ["EventTracer", "EngineLoop", "TimerHeap", "BodyInspector", "SixSlotViewer", "PortInspector", "FunctionTracer", "SnapshotViewer"]
    assert res["enabled"] is True and res["production"] is False
    assert all(p["title"] and p["collapsible"] and p["fields"] for p in res["panels"])
    six = next(p for p in res["panels"] if p["id"] == "SixSlotViewer")
    assert six["data"]["slots"]["S"] == {"n": 1} and six["data"]["canonical"] == ["L", "E", "C", "B", "S", "V"]
    port = next(p for p in res["panels"] if p["id"] == "PortInspector")
    assert port["data"]["ports"][0]["partition_key"] == "symbol" and port["data"]["ports"][0]["ordering"] == "fifo" and port["data"]["ports"][0]["backpressure"] == "block"
    fnp = next(p for p in res["panels"] if p["id"] == "FunctionTracer")
    assert fnp["data"]["families"] == ["A", "B", "C", "D"] and fnp["data"]["fns"]
    # 可折叠切换 & 标题保持
    prefs = default_panel_prefs(False)
    toggled = toggle_panel(prefs, "EventTracer")
    assert toggled["collapsed"]["EventTracer"] is True
    assert build_debug_panels(rt, selected_body="a", prefs=toggled)["panels"][0]["collapsed"] is True
    toggled2 = toggle_panel(toggled, "EventTracer")
    assert toggled2["collapsed"]["EventTracer"] is False
    with pytest.raises(KeyError):
        toggle_panel(prefs, "BadPanel")
    prod = build_debug_panels(rt, selected_body="a", prefs=default_panel_prefs(True))
    assert prod["enabled"] is False and prod["production"] is True
    # 七面板联动：所有面板 selection 同步
    linked = linked_panel_selection(res, "card", "b")
    assert all(p["selection"]["body"] == "b" for p in linked["panels"])
    linked2 = linked_panel_selection(res, "timer", "timer.body")
    assert all(p["selection"].get("timer") == "timer.body" for p in linked2["panels"])
    linked3 = linked_panel_selection(res, "event", "Event:1")
    assert linked3["selection"]["event_id"] == "Event:1"
    # 验收记录禁止软标准
    rec = acceptance_record("A1", "SixSlotViewer", "S", "counters.n=1", "pytest::r114")
    assert rec["visual"]["panel"] == "SixSlotViewer" and rec["evidence"] == "pytest::r114"
    for bad_outcome in ("", "理解正确", "应该可以"):
        with pytest.raises(ValueError):
            acceptance_record("A1", "SixSlotViewer", "S", bad_outcome, "x")
    with pytest.raises(ValueError):
        acceptance_record("A1", "", "S", "ok", "x")


def test_r114_visual_negative_rules_and_fused_layout_and_grammar_coverage():
    clean = [{"id": "card.a", "shape": "圆角矩形", "label": "统一体卡片 AAA", "insideCard": True},
             {"id": "edge.a", "shape": "贝塞尔曲线", "label": "流关系", "motionSource": "market"}]
    assert check_visual_negative_rules(clean)["ok"] is True
    bads = [{"id": "x1", "nestedRings": True}, {"id": "x2", "twoColumns": True},
            {"id": "x3", "threeSegmentBridge": True}, {"id": "x4", "genericGraphOnly": True},
            {"id": "x5", "label": "环是一个统一体"}, {"id": "x6", "label": "池是独立数据结构"},
            {"id": "x7", "motionSource": "random"}, {"id": "x8", "jitterSource": "random"},
            {"id": "x9", "decorative": True}, {"id": "x10", "timerAsBackground": True},
            {"id": "x11", "separateStateVisualObject": True}, {"id": "x12", "impliesEngineSchedulesTimer": True},
            {"id": "x13", "foldedDedicatedShape": True}, {"id": "x14", "childCollabAsCrossEvent": True},
            {"id": "x15", "timerAsScheduler": True}, {"id": "x16", "shape": "state", "insideCard": False}]
    codes = " ".join(check_visual_negative_rules(bads)["problems"])
    for tag in ("V-NO-01", "V-NO-02", "V-NO-03", "V-NO-04", "V-NO-05", "V-NO-06", "V-NO-07", "V-NO-09",
                "V-NO-DECOR", "V-NO-13", "V-NO-14", "V-NO-15", "V-NO-17", "V-NO-18", "V-NO-19"):
        assert tag in codes, tag
    good_scene = {"cards": [{"id": "a", "viewport": "main", "bounds": [0, 0, 100, 50]}, {"id": "b", "viewport": "main", "bounds": [200, 0, 100, 50]}],
                  "pool_role_inside_card": True, "stock_dots": [{"id": "AAA"}], "edges": [{"from": "a", "to": "b"}]}
    assert check_fused_layout(good_scene)["ok"] is True
    overlap_scene = json.loads(json.dumps(good_scene)); overlap_scene["cards"][1]["bounds"] = [50, 0, 100, 50]
    assert check_fused_layout(overlap_scene)["ok"] is False
    assert check_fused_layout({"cards": [], "pool_role_inside_card": False})["ok"] is False
    # 端口族 A-I 代表 + 函数族 A-D 覆盖
    prims = [{"id": f"port-{fam}", "label": fam} for group in REPRESENTATIVE_PORT_FAMILIES.values() for fam in group]
    prims += [{"id": f"fn-{f}", "label": f"fnFamily.{f}"} for f in REPRESENTATIVE_FUNCTION_FAMILIES]
    assert visual_grammar_coverage(prims)["ok"] is True
    missing = visual_grammar_coverage(prims[:-1])
    assert missing["ok"] is False and missing["missing_fns"]


# ---------- 重构/演化门禁 ----------
def test_r114_port_map_and_semantic_diff_records():
    port = {"name": "in", "stream": "a", "direction": "in"}
    assert apply_port_map(port, {"kind": "identity"}, {"x": 1})["payload"] == {"x": 1}
    assert apply_port_map(port, {"kind": "rename", "to": "b"}, {})["port"]["stream"] == "b"
    assert apply_port_map(port, {"kind": "filter", "condition": {"x": 1}}, {"x": 1})["dropped"] is False
    assert apply_port_map(port, {"kind": "filter", "condition": {"x": 1}}, {"x": 2})["dropped"] is True
    assert apply_port_map(port, {"kind": "project", "keys": ["x"]}, {"x": 1, "y": 2})["payload"] == {"x": 1}
    with pytest.raises(ValueError):
        apply_port_map(port, {"kind": "magic"}, {})
    rec = semantic_diff_record("lift", {"state": []}, {"state": ["x"]}, cohesion="内聚保持", coupling="外部解耦", snapshot_boundary="新增子体快照边界", migration="v1.0->1.1")
    assert lint_semantic_diff(rec) == []
    assert rec["semantic_diff"]["migration"] == "v1.0->1.1"
    assert "提升/降合语义差异缺失" in lint_semantic_diff({"operation": "lift"})[0]
    with pytest.raises(SemanticDiffError):
        semantic_diff_record("lift", {}, {}, cohesion="", coupling="x", snapshot_boundary="y")


def test_r114_refactor_gate_fold_unfold_lift_demote_and_behavior_equivalence():
    status = {"child.a": {"passed": False}}
    gate = RefactorGate(lambda cid: status[cid], lambda cfg: {"ok": cfg.get("bond_ok", False)}, lambda cfg: {"ok": cfg.get("tests_ok", False), "passed": 3})
    before = {"mode": "expanded", "children": [{"id": "child.a"}]}; after = {"mode": "folded", "children": []}
    with pytest.raises(SemanticDiffError):
        gate.fold("child.a", before, after, behavior_before=[1], behavior_after=[1], cohesion="高", coupling="低", snapshot_boundary="合并")
    status["child.a"] = {"passed": True}
    after_ok = dict(after, tests_ok=True)
    res = gate.fold("child.a", before, after_ok, behavior_before=[1], behavior_after=[1], cohesion="高", coupling="低", snapshot_boundary="合并", migration="none")
    assert res["operation"] == "fold" and res["tests"]["ok"] is True
    assert len(gate.records) == 1
    # 行为不等价拒绝
    with pytest.raises(SemanticDiffError):
        gate.fold("child.a", before, after_ok, behavior_before=[1], behavior_after=[2], cohesion="高", coupling="低", snapshot_boundary="合并")
    # 展开后键合不合法拒绝
    with pytest.raises(SemanticDiffError):
        gate.unfold("child.a", after, {"bond_ok": False, "tests_ok": True}, behavior_before=[1], behavior_after=[1], cohesion="高", coupling="低", snapshot_boundary="拆分")
    unfolded = gate.unfold("child.a", after, {"bond_ok": True, "tests_ok": True}, behavior_before=[1], behavior_after=[1], cohesion="高", coupling="低", snapshot_boundary="拆分", migration="v1->v2")
    assert unfolded["operation"] == "unfold" and unfolded["semantic_diff"]["snapshot_boundary"] == "拆分"
    # 重构后测试失败拒绝
    with pytest.raises(SemanticDiffError):
        gate.lift("n", {"a": 1}, {"a": 1, "tests_ok": False}, behavior_before=[1], behavior_after=[1], cohesion="内聚", coupling="解耦", snapshot_boundary="不变")
    lifted = gate.lift("n", {"a": 1}, {"a": 1, "tests_ok": True}, behavior_before=[1], behavior_after=[1], cohesion="内聚", coupling="解耦", snapshot_boundary="不变")
    demoted = gate.demote("n", {"a": 1}, {"a": 1, "tests_ok": True}, behavior_before=[1], behavior_after=[1], cohesion="内聚", coupling="解耦", snapshot_boundary="不变")
    assert lifted["operation"] == "lift" and demoted["operation"] == "demote"


def test_r114_schema_evolution_version_replay_retention_rollback():
    g = SchemaEvolutionGate()
    assert g.check_change({"version": "1.0.0", "fields": ["a"]}, {"version": "1.1.0", "fields": ["a", "b"]})["ok"] is True
    r_bad_ver = g.check_change({"version": "1.0.0", "fields": ["a"]}, {"version": "1.0.1", "fields": ["a", "b"]})
    assert r_bad_ver["ok"] is False and "V3" in r_bad_ver["problems"][0]
    r_destr_bad = g.check_change({"version": "1.0.0", "fields": ["a", "b"]}, {"version": "1.1.0", "fields": ["a"]})
    assert r_destr_bad["destructive"] is True and r_destr_bad["ok"] is False
    assert g.check_change({"version": "1.0.0", "fields": ["a", "b"]}, {"version": "2.0.0", "fields": ["a"]})["ok"] is True
    steps = [lambda s: {"a": s.get("a", 0) + 1, "b": s.get("b", 0)}, lambda s: {"a": s["a"] * 2, "b": s["b"], "_migrated_from": {"a": s["a"] / 2, "b": s["b"]}}]
    rep = g.migration_replay({"a": 1, "b": 2}, steps)
    assert rep["ok"] is True and rep["state"]["a"] == 4 and len(rep["trace"]) == 2
    # 不丢数据保留旧键（值变化需显式 _migrated_from 或允许丢弃+审批）
    ret_ok = g.migration_retention({"a": 1, "b": 2}, {"a": 4, "b": 2, "_migrated_from": {"a": 1, "b": 2}})
    assert ret_ok["ok"] is True and ret_ok["unapproved_drops"] == []
    ret_bad = g.migration_retention({"a": 1, "b": 2}, {"a": 3})
    assert ret_bad["ok"] is False and set(ret_bad["unapproved_drops"]) == {"a", "b"}
    ret_approved = g.migration_retention({"a": 1, "b": 2}, {"a": 3}, allowed_drops=["a", "b"], approvals={"a": {"approved_by": "human:1"}, "b": {"approved_by": "human:2"}})
    assert ret_approved["ok"] is True
    # 回滚跨破坏性变更需反向 migration
    cur = {"version": "2.0.0", "fields": ["a"]}; tgt = {"version": "1.0.0", "fields": ["a", "b"]}
    assert g.rollback_check(cur, tgt)["ok"] is False
    assert g.rollback_check(cur, tgt, reverse_migration=lambda s: s)["ok"] is True
    assert g.rollback_check({"version": "1.1.0", "fields": ["a", "b"]}, {"version": "1.0.0", "fields": ["a"]})["ok"] is True


def test_r114_protocol_change_revalidates_all_bodies_and_requires_highest_approval():
    calls = []
    def validate(body, streams, rules, now):
        calls.append((body.get("id"), rules.get("version")))
        return {"ok": body.get("ok", True), "rules": rules.get("rules", [])}
    gate = ProtocolChangeGate(validate)
    bodies = [{"id": "a", "ok": True}, {"id": "b", "ok": True}]
    no = gate.apply({"version": "1", "rules": ["R1"]}, {"version": "2", "rules": ["R1", "R2"]}, bodies)
    assert no["ok"] is False and no["approved"] is False and "P-APPROVAL" in no["problems"][0]
    assert len(no["revalidated"]) == 2 and len(calls) == 2
    approved = gate.apply({"version": "1", "rules": ["R1"]}, {"version": "2", "rules": ["R1", "R2"]}, bodies,
                          human_approval={"approved_by": "human:boss", "level": "highest"})
    assert approved["ok"] is True and approved["approved"] is True
    bad_body = gate.apply({"version": "1"}, {"version": "2"}, [{"id": "c", "ok": False}], human_approval={"approved_by": "human:boss", "level": "highest"})
    assert bad_body["ok"] is False and "P6" in bad_body["problems"][0]
    assert gate.apply({"version": "1"}, {"version": "1"}, [], human_approval=None)["ok"] is False


def test_r114_delete_checker_reports_residual_cycles_and_broken_streams():
    config = {"bodies": [
        {"id": "a", "produce": [{"stream": "s1"}], "subscribe": []},
        {"id": "b", "produce": [{"stream": "s2"}], "subscribe": [{"stream": "s1"}]}]}
    chk = DeleteCycleChecker()
    ok = chk.check_delete(config, "b")
    assert ok["ok"] is True and ok["after_cycles"] == []
    bad = chk.check_delete({"bodies": [
        {"id": "a", "produce": [{"stream": "s1"}], "subscribe": [{"stream": "s0"}]},
        {"id": "b", "produce": [{"stream": "s2"}], "subscribe": [{"stream": "s1"}]}]}, "b")
    assert bad["ok"] is False and bad["broken_edges"] and "D3'" in bad["problems"][0]


def test_r114_function_families_cross_validation_performance_baseline():
    assert function_family("factor_calc")["family"] == "A"
    assert function_family("signal_pool")["family"] == "B"
    assert function_family("dashboard_view")["family"] == "C"
    d = function_family("optimizer.periodic")
    assert d["family"] == "D" and d["hot_path_allowed"] is False
    with pytest.raises(ValueError):
        function_family("mystery.body")
    # 增量-批量交叉验证
    inc = lambda xs: {"sum": sum(xs), "n": len(xs)}
    bat = lambda xs: {"sum": sum(list(xs)), "n": len(list(xs))}
    assert incremental_batch_cross_validate(inc, bat, [1, 2, 3])["ok"] is True
    bad = incremental_batch_cross_validate(lambda xs: {"v": float("nan")}, lambda xs: {"v": 1.0}, [1])
    assert bad["ok"] is False and "非有限值" in bad["problems"][0]
    bad2 = incremental_batch_cross_validate(lambda xs: {"v": 0.1 + 0.2}, lambda xs: {"v": 0.30000001}, [1])
    assert bad2["ok"] is False and "差=" in bad2["problems"][0]
    pb = PerformanceBaseline()
    buf = [0.0] * 8
    m = pb.measure_zero_alloc(lambda: pb.zero_alloc_sum([1, 2, 3, 4], buf, 4), max_peak_bytes=1024)
    assert m["ok"] is True and m["result"] == 10.0 and buf[:4] == [1.0, 2.0, 3.0, 4.0]
    with pytest.raises(ValueError):
        pb.zero_alloc_sum([1], [0.0], 2)
    assert pb.vectorized_mean([1, 2, 3]) == 2.0
    jb = pb.jit_boundary(lambda x: x); assert jb["backend"] in ("python", "numba") and isinstance(jb["fallback"], bool)
    nk = pb.native_kernel_boundary(); assert nk["available"] is False and nk["fallback"] == "python"
    base = pb.baseline("micro", lambda: sum(range(10)), iterations=10)
    assert base["iterations"] == 10 and base["elapsed_ms"] >= 0 and len(pb.runs) >= 2
    split = research_production_split(hot_path_calls=["factor_calc", "optimizer.periodic"], optimizer_runs=["optimizer.periodic"])
    assert split["ok"] is False and split["violations"] == ["optimizer.periodic"]
    assert research_production_split(hot_path_calls=["factor_calc"], optimizer_runs=["optimizer.periodic"])["ok"] is True


# ---------- 治理：AI 白名单 / 逃生口 / 五层互锁 / 运行期免疫 / 验收台账 ----------
def test_r114_ai_whitelist_and_freeform_code_edit_blocked(tmp_path):
    wl = AIWhitelist()
    assert wl.check("workbench.validate", "validate")["ok"] is True
    assert wl.check("test.runner")["ok"] is True
    for tool, action in (("code_edit", "code_edit"), ("write_file", "write_product"), ("sql", "mutate_registry"),
                         ("publish", "bypass_publish"), ("patch", "edit_engine"), ("write", "edit_docs"), ("write", "edit_checklist")):
        r = wl.check(tool, action)
        assert r["ok"] is False and r["code"] == "AI-DENY-ACTION"
    assert wl.check("shell.exec")["ok"] is False
    with pytest.raises(PolicyViolation):
        wl.guard_code_edit("v2/resources/operators.py", "def fn():\n    return 1\n")
    with pytest.raises(PolicyViolation):
        wl.guard_code_edit("v2/artifacts/foo.generated.py", "")
    wl.guard_code_edit("v2/config/bodies/x/body.yaml", {"id": "x"})
    # 白名单工具端到端：真实工作台调用被允许并产生配置变更
    from v2.workbench import Workbench
    wb = Workbench()
    st = wb.state()
    assert wl.check("workbench.state")["ok"] and st["bodies"]


def test_r114_escape_hatch_requires_reason_review_and_expiry():
    reg = EscapeHatchRegistry()
    with pytest.raises(PolicyViolation):
        reg.register("h1", author="ai", approvers=["human:a", "human:b"], why_not_parameterizable="太麻烦", review_due=100.0, created_at=0.0)
    with pytest.raises(PolicyViolation):
        reg.register("h1", author="ai", approvers=["human:a"], why_not_parameterizable="这是性能热点，参数化会破坏零分配与确定性时延", review_due=100.0, created_at=0.0)
    with pytest.raises(PolicyViolation):
        reg.register("h1", author="ai", approvers=["human:a", "human:b"], why_not_parameterizable="这是性能热点，参数化会破坏零分配与确定性时延", review_due=0.0, created_at=0.0)
    rec = reg.register("h1", author="human:dev", approvers=["human:a", "human:b", "human:a"],
                       why_not_parameterizable="这是性能热点，参数化会破坏零分配与确定性时延", review_due=100.0, created_at=0.0, target_path="v2/resources/operators.py")
    assert rec["approvers"] == ["human:a", "human:b"] and rec["status"] == "approved"
    assert reg.due(50.0) == [] and reg.due(100.0) == ["h1"]
    late = reg.review("h1", 100.0)
    assert late["ok"] is False and late["status"] == "expired" and late["code"] == "ESCAPE-EXPIRED"
    rec2 = reg.register("h2", author="human:dev", approvers=["human:a", "human:b"],
                        why_not_parameterizable="历史协议遗留字段暂时无通用参数形式，需保留以兼容旧流契约", review_due=200.0, created_at=0.0)
    back = reg.review("h2", 150.0, parameterizable=True, parameterized_to="configurable.param.x")
    assert back["ok"] is True and back["status"] == "return_to_pipeline" and back["action"] == "remove_escape_and_generate"
    assert ConstantCoreEscapeValidator.check({"params": {}, "window": 20, "key": 1}, parameterizable_keys=["window", "key"])["ok"] is False
    assert ConstantCoreEscapeValidator.check({"params": {"window": 20}, "window": 20}, parameterizable_keys=["window"])["ok"] is True


def test_r114_five_layer_interlock_l1_l2_l3_l4_l5_and_constraint_density():
    fl = FiveLayerInterlock()
    assert fl.check_l1({"tag": "ok"}, {"one_of": ["ok", "err"], "required": True})["ok"] is True
    assert fl.check_l1(None, {"type": "str", "required": True})["ok"] is False
    assert fl.check_l1({"tag": "bad"}, {"one_of": ["ok"]})["ok"] is False
    assert fl.check_l1(5.0, {"type": "float", "min": 1, "max": 10})["ok"] is True
    assert fl.check_l1(50.0, {"type": "float", "min": 1, "max": 10})["ok"] is False
    assert fl.check_l1("abc", {"type": "str", "pattern": r"^[a-z]+$"})["ok"] is True
    assert fl.check_l1("ABC", {"type": "str", "pattern": r"^[a-z]+$"})["ok"] is False
    dup = {"id": "x"}
    assert fl.check_l1([dup, dup], {"type": "list", "linear": True})["ok"] is False
    assert fl.allow_dependencies(["math", "json"], ["math", "json", "typing"])["ok"] is True
    assert fl.allow_dependencies(["requests"], ["math"])["ok"] is False
    fl.register_symbol("run", "v2.meta.meta_body", "(body,event,engine)->tuple")
    assert fl.verify_symbol("run", "v2.meta.meta_body", "(body,event,engine)->tuple")["ok"] is True
    assert fl.verify_symbol("run", "v2.meta.meta_body", "(evil)->tuple")["ok"] is False
    assert fl.verify_symbol("missing", "m", "s")["ok"] is False
    assert fl.record_l3(True, 120, 120)["ok"] is True
    assert fl.record_l3(True, 119, 120)["ok"] is False
    assert fl.record_l4(True, "ownership_guard_ok")["ok"] is True
    ci = {f"R{i}": True for i in range(1, 13)}
    assert fl.record_l5(ci, True, True)["ok"] is True
    assert fl.record_l5({k: v for k, v in ci.items() if k != "R12"}, True, True)["ok"] is False
    assert fl.record_l5(dict(ci, R8=False), True, True)["ok"] is False
    assert fl.record_l5(ci, False, True)["ok"] is False
    assert fl.summary()["ok"] is False  # L3 被上面失败记录覆盖
    fl.record_l3(True, 120, 120)
    fl.record_l5(ci, True, True)
    fl.results["L1"] = fl.check_l1({"tag": "ok"}, {"one_of": ["ok"], "required": True})
    fl.results["L2"] = fl.allow_dependencies(["math"], ["math"])
    assert fl.summary()["ok"] is True and fl.summary()["missing"] == []
    # 约束密度
    src = "\n".join(["def f(x):", "    if x < 0:", "        raise ValueError()", "    assert x >= 0", "    return x"])
    d = ConstraintDensity.measure(src, min_density=0.5)
    assert d["ok"] is True and d["constraints"] >= 3 and d["density"] >= 0.5
    assert ConstraintDensity.measure("x = 1\ny = 2\n", min_density=1.0)["ok"] is False


def test_r114_meta_boundary_scanner_B1_B12_and_boundary_rules():
    scanner = MetaBoundaryScanner()
    clean = '''def render(meta, event):
    data = event.get("payload") or {}
    if not isinstance(data, dict):
        raise ValueError("payload")
    return {"id": meta.get("id"), "schema": "meta.self"}
'''
    assert scanner.scan(clean)["ok"] is True
    bad = '''GLOBAL_STATE = {}
def factor_calc(body):
    schema = "factor.window"
    stream = "market.bars"
    rule = "if price > ma"
    data = json.loads("{}")
    engine.bodies["factor_calc"].state
    engine._deliver(event)
    path = "/home/user/secret"
    val = loader.generated["x"]
    if type(body) == "market":
        pass
    return data
'''
    codes = set(scanner.scan(bad, operator_names=["factor_calc"], template_names=["factor_calc"], schema_names=["factor.window"], business_rules=["price > ma"])["codes"])
    for i in range(1, 13):
        assert f"B{i}" in codes, (f"B{i}", sorted(codes))


def test_r114_three_principles_golden_ratio_and_three_space_nesting():
    assert ThreePrinciples.golden_area_ratio(618, 1000)["ok"] is True
    assert ThreePrinciples.golden_area_ratio(500, 1000)["ok"] is False
    assert ThreePrinciples.golden_area_ratio(1, 0)["ok"] is False
    assert ThreePrinciples.three_space_nested({"rules": ["R1"]}, {"fields": ["state"]}, {"checks": ["T1"]})["ok"] is True
    assert ThreePrinciples.three_space_nested({}, {"fields": ["state"]}, {"checks": ["T1"]})["ok"] is False


def test_r114_runtime_state_guard_access_and_event_return_only_and_immunity():
    from v2.core.six_slot import SixSlotState
    s = SixSlotState(owner="body.a")
    guard = StateAccessGuard(s, body_id="body.a")
    assert guard.read_for("body.a") == {}
    with pytest.raises(Exception):
        guard.read_for("body.b")
    with pytest.raises(Exception):
        guard.external_write("body.a", "L", "x", 1)  # 外部/体侧不可直接写
    guard.external_write("engine:body.a", "L", "x", 1)
    assert s["x"] == 1
    with pytest.raises(PolicyViolation):
        guard.snapshot_by_body("body.a")

    def good_fn(body, event, engine):
        return body.state, []
    def bad_fn(body, event, engine):
        engine.publish("x", {})
        return body.state, []
    def bad_sig(body, event, bus):
        return body.state, []
    assert assert_event_return_only(good_fn)["ok"] is True
    assert assert_event_return_only(bad_fn)["ok"] is False
    assert assert_event_return_only(bad_sig)["ok"] is False
    assert classify_danger_signal({"kind": "SeedEvent", "payload": {}})["action"] == "pass"
    assert classify_danger_signal({"kind": "FaultInjected", "payload": {"error_count": 5, "threshold": 3}})["action"] == "isolate"
    assert classify_danger_signal({"kind": "FaultInjected", "payload": {}})["action"] == "degrade"
    sup = RuntimeBoundarySupervisor(error_threshold=2)
    tok = sup.issue_token("body.a", 1)
    assert sup.verify_token("body.a", tok) is True and sup.verify_token("body.a", "bad") is False
    r = sup.observe("body.a", {"kind": "FaultInjected", "payload": {"error_count": 2, "threshold": 2}}, token=tok)
    assert r["level"] == "critical" and r["action"] == "isolate" and "body.a" in sup.isolated
    assert sup.observe("body.a", {"kind": "SeedEvent", "payload": {}}, token="bad")["action"] == "isolate"
    assert sup.recover("body.a")["action"] == "recovered" and "body.a" not in sup.isolated
    assert len(sup.audit) >= 3


def test_r114_self_healing_test_runner_verification_closes_loop():
    calls = []
    def runner(bid):
        calls.append(bid)
        return {"ok": True, "cases": [{"name": "contract", "ok": True}, {"name": "property", "ok": True}]}
    tr = TestRunnerHealing(runner)
    out = tr.verify_after_heal("body.a")
    assert out["healed"] is True and out["event"]["kind"] == "TestResultEvent" and out["event"]["post_heal"] is True
    assert out["event"]["source"] == "test.runner" and len(out["event"]["cases"]) == 2
    assert calls == ["body.a"] and tr.events[0]["ok"] is True
    def failed_runner(bid):
        return {"ok": True, "cases": [{"name": "contract", "ok": True}, {"name": "property", "ok": False}]}
    out2 = TestRunnerHealing(failed_runner).verify_after_heal("body.b")
    assert out2["healed"] is False and out2["event"]["ok"] is False
    out3 = TestRunnerHealing(lambda bid: {"ok": False, "cases": []}).verify_after_heal("body.c")
    assert out3["healed"] is False


def test_r114_acceptance_ledger_tasks_milestones_artifacts_package_heatmap_questions_terms_ssot_gates(tmp_path):
    led = AcceptanceLedger()
    t = led.add_task("T1", "六槽契约", "docs/27e47a.txt", "SixSlotState+primitives", "pytest::test_r114_six_slot", feature_ref="A1", visual_panel="SixSlotViewer", visual_field="L/E/C/B/S/V", step=1)
    assert t["step"] == 1 and t["visual"]["panel"] == "SixSlotViewer"
    for bad in (("", "x", "y", "z", "m"), ("a", "", "y", "z", "m"), ("a", "x", "", "z", "m"), ("a", "x", "y", "", "m")):
        with pytest.raises(ValueError):
            led.add_task(*bad)
    led.add_milestone("M1", enter="R114开始", deliverable="实现+测试", acceptance="pytest+probe", exit="独立PASS")
    assert led.pass_milestone("M1", {"pytest": True, "probe": True})["ok"] is True
    assert led.pass_milestone("M1", {"pytest": True, "probe": False})["ok"] is False
    with pytest.raises(ValueError):
        led.add_milestone("M2", enter="", deliverable="d", acceptance="a", exit="e")
    with pytest.raises(ValueError):
        led.register_artifact("a1", "图", "visual", "R114", "", path=str(tmp_path / "missing"))
    p = tmp_path / "artifact.txt"; p.write_bytes(b"r114 evidence")
    a1 = led.register_artifact("a1", "证据图", "visual", "R114", "必须有字段断言", path=str(p), version="1.0.0")
    a2 = led.register_artifact("a2", "表", "table", "R114", "列齐全", content=b"x")
    assert len(a1["sha256"]) == 64 and a1["in_packet"] is True and a1["bytes"] == 13
    pkg = led.verify_artifact_package([a1, a2], expected_ids=["a1", "a2", "a3"])
    assert pkg["ok"] is False and "a3" in pkg["problems"][0]
    assert led.verify_artifact_package([a1, a2], expected_ids=["a1"])["ok"] is True
    assert led.verify_artifact_package([{"id": "x", "version": "", "sha256": ""}])["ok"] is False
    heat = led.template_coverage_heatmap(["trade", "risk"], ["bar", "order"], [("trade", "bar"), ("trade", "order"), ("risk", "bar")])
    assert heat["ok"] is False and heat["coverage"] == pytest.approx(0.75)
    heat2 = led.template_coverage_heatmap(["a"], ["b"], [("a", "b")])
    assert heat2["ok"] is True and heat2["coverage"] == 1.0
    led.add_open_question("Q1", "纯组织容器消除边界？", status="resolved", resolution="仅 S=∅ 且 forward 可消除")
    led.add_open_question("Q2", "遗留问题？", status="open", fallback="保持旧配置兼容并标边界")
    led.add_open_question("Q3", "未收敛？", status="open")
    assert led.converged_before_gate(["Q1", "Q2"])["ok"] is True
    assert led.converged_before_gate(["Q1", "Q3"])["unconverged"] == ["Q3"]
    assert check_terms_consistency("统一体卡片内显示池角色，事件流连接统一体")["ok"] is True
    assert check_terms_consistency("环是一个统一体")["ok"] is False
    assert check_terms_consistency("池是独立数据结构")["ok"] is False
    assert SSOTGuard.audit_sources({"v2/meta/meta_body.py": "x = 1"}, config_values=["factor.window"], env={"X": "1"}, db_tables={})["ok"] is True
    assert SSOTGuard.audit_sources({"v2/meta/meta_body.py": "cfg = load_config()"})["ok"] is False
    assert SSOTGuard.audit_sources({}, config_values=["marker"], env={"CONF": "marker"})["ok"] is False
    assert SSOTGuard.audit_sources({}, config_values=["marker"], db_tables={"t": {"v": "marker"}})["ok"] is False
    assert BootstrapGate.check({"config_to_generate": True, "generate_to_tests": True, "tests_to_publish": True, "publish_to_engine": True})["ok"] is True
    assert BootstrapGate.check({"config_to_generate": True, "generate_to_tests": False, "tests_to_publish": True, "publish_to_engine": True})["ok"] is False
    assert BootstrapGate.check({})["ok"] is False
    sc = ScenarioAcceptanceGate.check({f"SC{i}": True for i in range(1, 11)}, [f"SC{i}" for i in range(1, 11)])
    assert sc["ok"] is True and sc["passed"] == 10 and sc["total"] == 10
    sc_bad = ScenarioAcceptanceGate.check({**{f"H{i}": True for i in range(1, 25)}, "H25": False}, [f"H{i}" for i in range(1, 26)])
    assert sc_bad["ok"] is False and sc_bad["failed"] == ["H25"] and sc_bad["passed"] == 24


def test_r114_l5_pure_organizer_with_local_state_is_rejected_with_fixed_log_and_red_card(tmp_path):
    import shutil, yaml
    from v2.workbench import Workbench
    cfg_dir = tmp_path / "config"
    shutil.copytree("v2/config", cfg_dir)
    # 复用真实 factor_calc 定义，仅加纯组织标注：含本层 state → L5 必须拦截并记入被拦配置
    p = cfg_dir / "bodies" / "factor_calc" / "body.yaml"
    body = yaml.safe_load(p.read_text(encoding="utf-8"))
    body["container"] = {"pure": True}
    p.write_text(yaml.safe_dump(body, allow_unicode=True, sort_keys=False), encoding="utf-8")
    wb = Workbench(config_dir=cfg_dir, artifacts_dir=tmp_path / "artifacts")
    from types import SimpleNamespace
    wb.meta = SimpleNamespace(state={})
    res = wb._validate_dir(cfg_dir)
    l5 = [p for p in res["problems"] if p.get("rule") == "L5"]
    assert l5 and l5[0]["detail"] == "L5: 纯组织容器不得有本层 state 写入", res["problems"]
    assert res["ok"] is False and "L5" in res["rules"]
    # 被拦记录写入元统一体（画布协议汽泡红框的真实数据来源），reason 带固定 L5 日志
    wb._record_reject({"body": body}, "协议/色身", res)
    blocked = wb.meta.state.get("被拦配置") or []
    assert blocked and blocked[-1]["id"] == "factor_calc" and "L5: 纯组织容器不得有本层 state 写入" in blocked[-1]["reason"]


def test_r114_r5_child_protocol_violation_fails_parent_generation(cfg_factory):
    from conftest import run_validate
    cfg = cfg_factory()
    parent = cfg["bodies"][0]
    parent["children"] = [{"id": "probe.child.bad", "fn": "probe.x",
                            "subscribe": [{"stream": parent["subscribe"][0]["stream"]}],
                            "produce": [{"stream": parent["produce"][0]["stream"]}]}]
    rep = run_validate(cfg)
    assert rep["ok"] is False and "R5" in rep["rules"], rep
    assert any(p.get("rule") == "R5" and "子体不符合协议" in str(p.get("detail") or "") for p in rep["problems"]), rep


def test_r114_debug_panels_ui_details_and_endpoint_source_wired():
    html = Path("v2/terminal/static/index.html").read_text(encoding="utf-8")
    for pid in ("EventTracer", "EngineLoop", "TimerHeap", "BodyInspector", "SixSlotViewer", "PortInspector", "FunctionTracer", "SnapshotViewer"):
        assert f'data-debug-panel="{pid}"' in html and f"<summary>{pid} " in html
        assert f'id="entot-panel-{pid}"' in html
    js = Path("v2/terminal/static/workbench.js").read_text(encoding="utf-8")
    assert "/api/debug/panels" in js and "entot-panel-" in js and "entot-details" in js
    server = Path("v2/terminal/server.py").read_text(encoding="utf-8")
    assert 'path == "/api/debug/panels"' in server and "build_debug_panels" in server
    css = Path("v2/terminal/static/workbench.css").read_text(encoding="utf-8")
    assert "#entot-panel details, #entot-panel summary, #entot-panel pre { pointer-events: auto !important; }" in css
    assert "body.wb-open.entot-visible #entot-panel { right: 690px; font-size: 10.5px; max-height: min(46vh, 430px); overflow: auto; }" in css
    # 面板字段完整性
    res = build_debug_panels({}, selected_body=None)
    assert assert_panels_complete(res) == []


def test_r114_v14_linter_wired_into_pipeline_check_generate_and_spawn(tmp_path):
    from v2 import pipeline
    from v2.runtime.spawn import gate as spawn_gate
    cfg = {"bodies": [{"id": "bad.v14", "advanced": {"contract": "v1.4", "source": "import threading\ndef f(body, event, engine):\n    threading.Timer(1, lambda: None)\n"}}]}
    res = pipeline.check(cfg, set(), use_current_time=True)
    assert res["ok"] is False and "V14-NO-SECOND-SCHEDULER" in res["formation"]["rules"]
    with pytest.raises(ValueError, match="V14-NO-SECOND-SCHEDULER"):
        pipeline.generate(cfg, {}, tmp_path)
    # 通过阵法/色身但 v1.4 源码违规的配置：spawn 门禁必须再拦
    from conftest import run_validate
    full = {"project": "t", "streams": [{"name": "a", "payload": "event", "schema": {"domain": "common"}, "schemaVersion": "1.0.0"}],
            "bodies": [{"id": "p", "fn": "probe.x", "subscribe": [{"stream": "a"}], "produce": [{"stream": "a"}],
                        "ui": {"title": {"field": "id"}, "fn": {"field": "fn"}, "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}},
                        "advanced": {"contract": "v1.4", "source": "import threading\ndef f(body, event, engine):\n    threading.Timer(1, lambda: None)\n"}}]}
    with pytest.raises(Exception, match="V14-NO-SECOND-SCHEDULER"):
        spawn_gate(full, 0.0)
    # 无 v1.4 标注的旧体跳过：门禁不误伤
    legacy = {"bodies": [{"id": "old", "advanced": {}, "advanced_source": "import threading"}]}
    from v2.seal.v14_linter import lint_v14_config
    assert lint_v14_config(legacy)["ok"] is True and lint_v14_config(legacy)["checked"] == 0


def test_r114_viewport_culls_10000_bodies_and_incremental_redraw_only_changed():
    from v2.ui.viewport import cull_primitives, virtual_rows, IncrementalCanvas, render_primitives_terminal, terminal_adapters, verify_no_build_required, measure_latency_ms
    prims = [{"id": f"body.{r}.{c}", "x": c * 200, "y": r * 120, "w": 180, "h": 100, "text": f"B{r}_{c}"} for r in range(100) for c in range(100)]
    assert len(prims) == 10000
    vis = cull_primitives(prims, (0, 1200, 1600, 1950), margin=0)
    assert len(vis) <= 100 and all(1200 <= p["y"] <= 1950 for p in vis)
    win = virtual_rows(10000, 56000, 28, 840)
    assert win["count"] <= 40 and win["first"] > 1900 and win["total"] == 10000
    canvas = IncrementalCanvas()
    first = canvas.apply(prims[:120])
    assert len(first["drawn_ids"]) == 120 and first["removed_ids"] == []
    import copy
    changed = [copy.deepcopy(p) for p in prims[:120]]
    changed[3]["x"] += 5
    changed.append({"id": "body.new", "x": 0, "y": 0, "w": 10, "h": 10})
    second = canvas.apply(changed[:100] + [changed[-1]])
    assert second["drawn_ids"] == [changed[3]["id"], "body.new"] or set(second["drawn_ids"]) == {changed[3]["id"], "body.new"}
    assert second["unchanged"] == 99
    # 可替换终端渲染同一图元
    terms = terminal_adapters()
    txt = terms["terminal"](prims[:5], width=60, height=4)
    assert "B0" in txt and terms["browser"]([{"id": "x"}]) == '[{"id": "x"}]'
    nb = verify_no_build_required(".")
    assert nb["ok"] is True, nb
    lat = measure_latency_ms(lambda: cull_primitives(prims, (0, 0, 1440, 900)))
    assert lat["median_ms"] < 30.0, lat


def test_r114_multi_to_multi_topology_routes_all_cross_edges_and_rejects_runtime_hot_topology():
    from v2.ui.canvas_design import route_edges
    bodies = []
    edges = []
    positions = {}
    for i in range(3):
        bodies.append({"id": f"src{i}", "produce": [{"stream": f"s{i}.out"}], "subscribe": []})
        positions[f"src{i}"] = (0.0, i * 240.0)
    for j in range(3):
        bodies.append({"id": f"dst{j}", "produce": [], "subscribe": [{"stream": f"s{i}.out"} for i in range(3)]})
        positions[f"dst{j}"] = (420.0, j * 240.0)
    for i in range(3):
        for j in range(3):
            edges.append({"src": f"src{i}", "dst": f"dst{j}", "stream": f"s{i}.out"})
    prims = route_edges(edges, bodies, positions, [], show_labels=False)
    import re
    edge_ids = {p["id"] for p in prims if re.match(r"^link\.(src\d+)->(dst\d+)$", str(p.get("id", "")))}
    assert len(edge_ids) == 9, edge_ids
    assert all(("->" in pid and pid.split("->")[0] != pid.split("->")[1]) for pid in edge_ids)
    # 8121c1 L380：运行时禁止任意拓扑热改，拓扑变化只能经图版本/发布路径（无 public mutate_topology API）
    import v2.workbench as wb
    assert not any(name in ("mutate_topology", "hot_rewire_topology", "apply_topology_live") for name in dir(wb.Workbench))


def test_r114_r2_effect_isolation_blocks_io_global_and_cross_body_calls():
    from v2.seal.v14_linter import lint_v14_source
    cases = {
        "open('x')": "V14-NO-IO",
        "import os\nx = os.getenv('A')": "V14-NO-IO",
        "eval('1+1')": "V14-NO-IO",
        "state['x'] = other.state.get('k')": "V14-NO-CROSS-BODY",
        "global counter\ncounter += 1": "V14-NO-GLOBAL",
        "other.fn(body, event, engine)": "V14-CALL-CHILD-DIRECT",
    }
    import textwrap
    for src, code in cases.items():
        res = lint_v14_source("def f(body, event, engine):\n    " + src.replace("\n", "\n    ") + "\n")
        assert res["ok"] is False and code in res["codes"], (src, res)
    clean = lint_v14_source("def f(body, event, engine):\n    put(body.state, 'x', 1)\n    emit('out', {})\n", declared_outputs=["out"])
    assert clean["ok"] is True, clean


def test_r114_ai_whitelist_blocks_test_assertion_edit_and_workbench_is_unified_engine_body(tmp_path):
    from v2.runtime.governance import AIWhitelist, PolicyViolation
    from v2.workbench import Workbench
    wl = AIWhitelist()
    assert wl.check("workbench.validate", "edit_tests")["ok"] is False
    assert wl.check("freeform.patch", "code_edit")["ok"] is False
    with pytest.raises(PolicyViolation, match="测试断言"):
        AIWhitelist.guard_code_edit("v2/resources/definition_tests/tests.json", "{}")
    wb = Workbench(config_dir=tmp_path / "unused", artifacts_dir=tmp_path / "artifacts") if False else Workbench(artifacts_dir=tmp_path / "artifacts")
    rt = wb._unified_runtime()
    engine = rt["engine"]
    designer = rt["designer"]; registry = rt["registry"]
    assert engine.bodies["workbench.designer"] is designer and engine.bodies["workbench.registry"] is registry
    assert designer.workbench is wb and registry.workbench is wb
    assert designer.__class__.__name__ == registry.__class__.__name__
