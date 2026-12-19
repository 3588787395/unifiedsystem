"""阶段3 T3-1..15 / 阶段4 T4-1..9 验收。"""
from pathlib import Path
from v2.growth import (DOMAINS, LINTER_RULES, STRATEGIES, WINDOWS, bootstrap_round, compile_plan,
    config_line_templates, container_templates, lint_config, operator_templates, strategy_templates, stream_templates)
from v2.meta.meta_body import MetaBody
from v2.meta.assemble import assemble
from v2.meta.config_loader import declared_streams, load_config
from v2.resources.loader import ResourceLoader

ROOT = Path(__file__).resolve().parents[1]


def test_t3_5_100_operator_templates_cover_11_domains_and_compile():
    rows = operator_templates()
    assert len(rows) == 100
    assert {r["domain"] for r in rows} == set(DOMAINS)
    assert all(sum(1 for r in rows if r["domain"] == d) >= 1 for d in DOMAINS)
    kinds = {r["kind"] for r in rows}
    assert len(kinds) == 12 and "rolling_indicator" in kinds and "signal_pool" in kinds
    hashes = set()
    for r in rows:  # 全部 100 个逐个编译，不是抽样
        meta = MetaBody(resolver=None, declared_streams=set())
        out = meta.render_artifact(r["body"], assemble(r["body"], None))
        compile(out["code"], r["name"], "exec")
        hashes.add(out["hash"])
    assert len(hashes) == 100


def test_t3_6_9_containers_streams_config_strategies():
    assert len(container_templates()) == 9
    assert all(c["kind"] for c in container_templates())
    assert len(stream_templates()) == 6
    assert {t["kind"] for t in config_line_templates()} == {"dashboard", "log", "dynamic_graph"}
    assert {s["name"] for s in strategy_templates()} == set(STRATEGIES)


def test_t3_10_linter_has_30_rules_and_detects_issue():
    assert len(LINTER_RULES) >= 30
    cfg = load_config(ROOT / "config")
    res = lint_config(cfg)
    assert res["rule_count"] >= 30 and isinstance(res["issues"], list)
    bad = {"bodies": [{"id": "b", "timer": [{"interval": 0}], "state": {}}], "streams": []}
    assert lint_config(bad)["ok"] is False


def test_t3_12_compile_plan_contains_flat_artifacts():
    plan = compile_plan(ROOT / "config")
    assert plan["ok"] and plan["flat_bodies"] and plan["subscriptions"]
    assert {"flat_bodies", "subscriptions", "timers", "stream_contracts", "snapshot_slots", "execution_plan"} <= set(plan)


def test_t4_bootstrap_b1_b4_and_rollback():
    r = bootstrap_round()
    assert r["ok"] and r["B1_l1_bodies"] >= 14 and r["B2_hash_mismatch"] == []
    assert r["B3_n"] == 20 and r["B3_all_equal"] is True and r["B3_unique_digests"] == 1 and len(r["B3_config_digests"]) == 20
    assert r["B4_schema"]["validates_self"] is True and r["B4_schema"]["missing_required"] == []
    assert r["engine_participates"] is False
    from v2.evolution import LifecycleStore
    import tempfile
    st = LifecycleStore(Path(tempfile.mkdtemp()) / "audit")
    assert st.transition("l1", "Validated")["ok"] and st.transition("l1", "Draft")["ok"]
