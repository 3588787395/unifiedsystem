"""R113 生命系统韧性：外部环境接入、真实成交账本、单体故障隔离、持久化崩溃恢复、学习回写/死亡退役。"""
from __future__ import annotations
import json, shutil
from pathlib import Path
from v2.runtime.spawn import spawn
from v2.workbench import Workbench
from v2.runtime.resilience import PersistentRecovery, TradeLedger, ExternalEnvironmentBridge, FaultIsolator, LifecycleSupervisor

V2 = Path(__file__).resolve().parent.parent
ROOT = V2.parent


def test_r113_persistent_recovery_crash_restore_real_engine(tmp_path):
    env = spawn(config_dir=V2 / "config", artifacts_dir=V2 / "artifacts"); e = env["engine"]
    body = next(b for b in e.bodies.values() if hasattr(b, "state") and isinstance(b.state, dict) and b.id not in ("meta.self", "term.display"))
    saved = dict(body.state); body.state = {**saved, "r113_marker": "crash-recovered"}
    ledger = tmp_path / "journal" / "snapshots.jsonl"; rec = PersistentRecovery(ledger)
    cp = rec.checkpoint(e, meta={"note": "R113 crash test"}); assert cp["ok"] and cp["bodies"] >= 17
    assert rec.verify_latest()["ok"] is True
    env2 = spawn(config_dir=V2 / "config", artifacts_dir=V2 / "artifacts"); e2 = env2["engine"]
    res = rec.recover_into(e2); assert res["ok"] and res["restored_bodies"] >= 17
    assert e2.bodies[body.id].state.get("r113_marker") == "crash-recovered"
    # 新进程重新打开日志仍可校验
    assert PersistentRecovery(ledger).verify_latest()["ok"] is True
    # 账本位于外部 runtime，冻结引擎源码不得持有共享可变账本（F-ENG-13 / 17.19）
    eng_src = (V2 / "engine" / "engine.py").read_text(encoding="utf-8")
    assert "TradeLedger" not in eng_src and "sqlite3" not in eng_src


def test_r113_trade_ledger_real_fills_persist_and_idempotent(tmp_path):
    p = tmp_path / "trade.db"; L = TradeLedger(p, initial_cash=100000)
    L.record_order("o1", "600000.SH", "BUY", 100, 10.0, ts=1.0)
    L.record_order("o2", "600000.SH", "SELL", 40, 12.0, ts=2.0)
    L.record_fill("o1", "f1", 10.0, 100, fee=1.0, ts=3.0)
    dup = L.record_fill("o1", "f1", 10.0, 100, fee=1.0, ts=3.0); assert dup["duplicate"] is True
    L.record_fill("o2", "f2", 12.0, 40, fee=1.0, ts=4.0)
    acct = L.account(); assert acct["positions"]["600000.SH"] == 60.0
    assert abs(acct["cash"] - (100000 - 1000 - 1 + 480 - 1)) < 1e-6 and acct["fills"] == 2
    L.close(); L2 = TradeLedger(p, initial_cash=1); assert L2.account()["positions"]["600000.SH"] == 60.0; L2.close()


def test_r113_external_environment_bridge_dedup_and_boundary(tmp_path):
    inbox = tmp_path / "env" / "inbox.jsonl"; b = ExternalEnvironmentBridge({"market.bars", "order.status"}, inbox)
    batch = [{"id": "e1", "stream": "market.bars", "payload": {"symbol": "600000.SH", "close": 10.5}, "ts": 1},
             {"id": "e2", "stream": "evil.stream", "payload": {}}, {"id": "e3", "stream": "market.bars", "payload": "bad"}]
    r = b.pull(lambda: batch); assert r["accepted_count"] == 1 and len(r["rejected"]) == 2
    r2 = b.pull(lambda: batch); assert r2["accepted_count"] == 0 and r2["duplicates"] == ["e1"]
    b2 = ExternalEnvironmentBridge({"market.bars", "order.status"}, inbox); r3 = b2.pull(lambda: batch)
    assert r3["accepted_count"] == 0 and r3["duplicates"] == ["e1"]
    # 订单/成交类不可丢端口必须阻塞或告警（F-STR-04 / 17.16）
    order_contract = (V2 / "config" / "streams" / "exec.order.yaml").read_text(encoding="utf-8")
    assert "backpressure: block" in order_contract or "backpressure: alert" in order_contract


def test_r113_fault_isolator_real_engine_single_body_isolated_and_recovered(tmp_path):
    env = spawn(config_dir=V2 / "config", artifacts_dir=V2 / "artifacts"); e = env["engine"]
    victim = e.bodies["factor_calc"]; healthy = victim.fn; calls = {"n": 0}; good_calls = {"n": 0}
    def bad(b, ev, eng):
        calls["n"] += 1; raise RuntimeError("injected single-body fault")
    def good(b, ev, eng):
        good_calls["n"] += 1; return healthy(b, ev, eng)
    victim.fn = bad
    iso = FaultIsolator(max_faults=2); assert iso.install(e)["wrapped"] >= 17
    def pulse(i):
        e.publish("market.bars", e._envelope("Event", "BarEvent", "src.signal", {"symbol": "600000.SH", "close": 10.0 + i, "bars": [{"close": 10.0}]}, float(i)))
        e.deliver()
    for i in range(6): pulse(i)
    st = iso.status(); assert st["faults"]["factor_calc"] >= 2 and "factor_calc" in st["isolated"]
    assert st["history"] and "injected single-body fault" in st["history"][0]["error"]
    # 其他订阅 market.bars 的真实体仍处理：计数增长
    assert any(k != "factor_calc" and v.get("in", 0) > 0 for k, v in e.counters.items())
    before = calls["n"]
    for i in range(6, 10): pulse(i)
    assert calls["n"] == before  # 隔离后不再调用故障体
    rec = iso.recover("factor_calc", good); assert rec["ok"]
    assert "factor_calc" not in iso.status()["isolated"]
    pulse(20); assert calls["n"] == before and good_calls["n"] >= 1 and iso.status()["isolated"] == []


def test_r113_supervisor_retire_reinstate_and_learning_writeback(tmp_path):
    p = tmp_path / "life" / "lifecycle.json"; sup = LifecycleSupervisor(p, stale_after=30, fault_threshold=2)
    sup.heartbeat("factor_calc", 100.0); sup.heartbeat("src.signal", 100.0, fault=True); sup.heartbeat("src.signal", 101.0, fault=True)
    ev = sup.evaluate(140.0); assert "factor_calc" in ev["newly_retired"]
    assert "src.signal" in sup.evaluate(102.0)["retired"]
    assert sup.reinstate("factor_calc", 150.0)["reinstated"] is True
    assert "factor_calc" not in sup.evaluate(151.0)["retired"]
    prop = sup.learning_proposal("factor_calc", "window", 20, 30, {"sharpe": 1.2}, "real outcome suggests longer window")
    assert prop["ok"] and prop["status"] == "PROPOSED"
    cfg = tmp_path / "config"; art = tmp_path / "artifacts"; shutil.copytree(V2 / "config", cfg); shutil.copytree(V2 / "artifacts", art)
    wb = Workbench(cfg, art, audit_dir=tmp_path / "audit")
    res = sup.apply_proposal(prop["id"], wb)
    assert res["ok"] is True and res["status"] == "APPLIED" and sup.data["proposals"][0]["status"] == "APPLIED"
    # 真实回写进入 Workbench 候选区，活动配置不被绕过
    assert (res.get("result") or {}).get("ok") is True and wb.state()["ok"] is True
    # 重开持久化状态保留
    assert LifecycleSupervisor(p, stale_after=30).data["proposals"][0]["id"] == prop["id"]


def test_r113_test_registry_atomic_persist_uses_unique_tmp_and_survives_concurrency(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from v2.runtime import test_registry
    path = tmp_path / "registry.jsonl"
    with ThreadPoolExecutor(max_workers=8) as ex:
        list(ex.map(lambda i: test_registry._persist(path), range(24)))
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert isinstance(rows, list) and all(isinstance(r, dict) for r in rows)
    assert not list(tmp_path.glob("registry.jsonl.*.tmp"))
