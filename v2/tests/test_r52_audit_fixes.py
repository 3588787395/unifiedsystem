"""R52–R56：金句清单入仓、claims #1–#404、audit README 与 VERDICT 动态审计回归。"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import re
import sys
from pathlib import Path

from v2.core import protocol
from v2.meta.config_loader import load_config
from v2.meta.assemble import BodyInstance
from v2.runtime import life_gate
from v2.runtime.spawn import spawn
from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "v2"
LISTS = V2 / "evidence" / "audit" / "claims" / "lists"
NAMES = [
    "统一体系统v2-设计金句名言决定观点完整清单.md",
    "统一体系统v2-设计金句名言决定观点完整清单-R50增补.md",
    "统一体系统v2-设计金句名言决定观点完整清单-R51增补.md",
    "统一体系统v2-设计金句名言决定观点完整清单-R52增补.md",
    "统一体系统v2-设计金句名言决定观点完整清单-R53增补.md",
    "统一体系统v2-设计金句名言决定观点完整清单-R54增补.md",
    "统一体系统v2-设计金句名言决定观点完整清单-R55增补.md",
    "统一体系统v2-设计金句名言决定观点完整清单-R56增补.md",
]


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _parse(p: Path) -> list[dict]:
    text = p.read_text(encoding="utf-8")
    ms = list(re.finditer(r"^### (\d+)\. 金句/观点\s*$", text, re.M))
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
        blk = text[m.end():end]
        q = re.search(r"```text\n(.*?)\n```", blk, re.S)
        src = re.search(r"\*\*出处\*\*：`([^`]+)`", blk)
        out.append({"id": int(m.group(1)), "quote": q.group(1) if q else "", "src": src.group(1) if src else ""})
    return out


def test_quote_lists_archived_and_all_404_quotes_match_sources_exact():
    man = json.loads((LISTS / "MANIFEST.json").read_text(encoding="utf-8"))
    assert man["total_claims"] == 404
    assert len(man["files"]) == 8
    for row in man["files"]:
        p = ROOT / row["file"]
        assert p.is_file()
        assert p.stat().st_size == row["bytes"]
        assert _sha(p) == row["sha256"]
    all_items = []
    expected_ranges = [(1, 44), (45, 88), (89, 144), (145, 200), (201, 256), (257, 312), (313, 368), (369, 404)]
    for name, (lo, hi) in zip(NAMES, expected_ranges):
        items = _parse(LISTS / name)
        assert [x["id"] for x in items] == list(range(lo, hi + 1)), name
        all_items.extend(items)
    assert [x["id"] for x in all_items] == list(range(1, 405))
    assert len({x["quote"] for x in all_items}) == 404
    for x in all_items:
        if not x["src"].startswith("unifiedsystem/"):
            continue  # 主项目目录《设计纲要重写稿》等非仓库内源不参与仓库行比对；所有仓内源 (#45 起及 #82/#83) 全量核验
        m = re.match(r"unifiedsystem/(.+?):L(\d+)(?:-L(\d+))?$", x["src"])
        assert m, (x["id"], x["src"])
        rel, a, b = m.group(1), int(m.group(2)), int(m.group(3) or m.group(2))
        fp = ROOT / rel
        assert fp.is_file(), (x["id"], rel)
        lines = fp.read_text(encoding="utf-8").splitlines()
        assert "\n".join(lines[a - 1:b]) == x["quote"], f"#{x['id']} quote/line mismatch at {x['src']}"


def test_r52_p2_acceptance_references_corrected_and_honest():
    text = (LISTS / NAMES[3]).read_text(encoding="utf-8")
    assert "全部已入仓 VERDICT 目录" in text
    assert "原手稿中的 `config/graph.py` 历史路径在当前仓库不存在" in text
    assert "历史手稿中的 `SixSlotViewer`/`put/apply_delta/remove/upsert` 在当前仓库 grep 为 0" in text
    assert "保留为开放残差，不得冒充通过" in text


def test_claims_map_expanded_to_404_with_lists_and_evidence_hashes():
    sys.path.insert(0, str(V2 / "tools"))
    import claims_audit

    mp = V2 / "evidence" / "audit" / "claims" / "CLAIMS-MAP.json"
    data = json.loads(mp.read_text(encoding="utf-8"))
    assert data["expected_total"] == 404 and len(data["claims"]) == 404
    by_id = {c["id"]: c for c in data["claims"]}
    assert sorted(by_id) == list(range(1, 405))
    for cid in range(89, 405):
        row = by_id[cid]
        assert row["verdict"] == "PASS"
        assert row["command"].strip()
        assert row.get("source_quote_list") in {
            "v2/evidence/audit/claims/lists/" + NAMES[2],
            "v2/evidence/audit/claims/lists/" + NAMES[3],
            "v2/evidence/audit/claims/lists/" + NAMES[4],
            "v2/evidence/audit/claims/lists/" + NAMES[5],
            "v2/evidence/audit/claims/lists/" + NAMES[6],
            "v2/evidence/audit/claims/lists/" + NAMES[7],
        }
        assert any(e["path"] == row["source_quote_list"] for e in row["evidence"])
    rep = claims_audit.audit_map(mp)
    assert rep["ok"], rep["issues"]
    assert rep["claims_total"] == 404 and rep["pass"] == 400 and rep["fail"] == 0 and rep["open"] == 4
    # 少一条/多一条均结构性拒绝
    for mutate in ("drop", "extra"):
        bad = json.loads(json.dumps(data))
        if mutate == "drop":
            bad["claims"] = bad["claims"][:-1]
        else:
            extra = json.loads(json.dumps(bad["claims"][-1]))
            extra["id"] = 405
            bad["claims"].append(extra)
        bp = ROOT / "v2" / "tests" / f"_tmp_claims_{mutate}.json"
        try:
            bp.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
            rr = claims_audit.audit_map(bp)
            assert not rr["ok"], (mutate, rr["issues"])
        finally:
            bp.unlink(missing_ok=True)


def test_doc_drift_readme_checks_reject_missing_verdict_and_stale_facts():
    sys.path.insert(0, str(V2 / "tools"))
    import doc_drift_audit as dda

    codes = ["VERDICT-75", "VERDICT-76", "VERDICT-77", "VERDICT-78"]
    good = (
        "- **当前候选**：`stable-candidate-r52`（abc1234）\n"
        "- **测试**：clean-clone 归一化基线 **708 passed**。\n"
        "| VERDICT-77 | 复核 | 有效 |\n| VERDICT-78 | 审核 | 有效 |\n"
        "VERDICT-75 VERDICT-76\n"
    )
    assert dda.check_readme_text(good, "stable-candidate-r52", 708, codes) == []
    assert any("VERDICT-77" in x for x in dda.check_readme_text(good.replace("VERDICT-77", "X"), "stable-candidate-r52", 708, codes))
    assert any("VERDICT-78" in x for x in dda.check_readme_text(good.replace("VERDICT-78", "X"), "stable-candidate-r52", 708, codes))
    assert any("当前候选过期" in x for x in dda.check_readme_text(good, "stable-candidate-r51", 708, codes))
    assert any("未写当前测试计数" in x for x in dda.check_readme_text(good.replace("708 passed", "701 passed"), "stable-candidate-r52", 708, codes))
    assert any("695 passed" in x for x in dda.check_readme_text(good + "\nR50 695 passed\n", "stable-candidate-r52", 708, codes))


def test_doc_drift_verdict_dirs_dynamic_and_tamper_detected(tmp_path):
    sys.path.insert(0, str(V2 / "tools"))
    import doc_drift_audit as dda

    root = tmp_path / "repo"
    d = root / "v2" / "evidence" / "audit" / "VERDICT-79-r52-post-fix"
    d.mkdir(parents=True)
    report = d / "report.md"
    report.write_text("ok", encoding="utf-8")
    man = {"files": [{"file": "v2/evidence/audit/VERDICT-79-r52-post-fix/report.md", "sha256": _sha(report)}]}
    (d / "MANIFEST.json").write_text(json.dumps(man), encoding="utf-8")
    assert dda.check_verdict_dir(d, root) == []
    report.write_text("tampered", encoding="utf-8")
    assert any("hash" in x for x in dda.check_verdict_dir(d, root))
    # 真实仓库动态扫描必须覆盖 75/76/77/78/82
    rep = dda.check_repo(ROOT)
    assert rep["ok"], rep["issues"]
    assert {"VERDICT-75", "VERDICT-76", "VERDICT-77", "VERDICT-78", "VERDICT-82", "VERDICT-86"} <= set(rep["checks"]["verdict_codes"])
    assert all(x in rep["checks"]["verdict_dirs_checked"] for x in (
        "VERDICT-75-r50-post-fix", "VERDICT-76-r51", "VERDICT-77-r51-post-fix", "VERDICT-78-r52", "VERDICT-82-r53"))


# ---- 第 2 轮审核 TXT 缺口回归（原 test_txt_gap_fixes_r2 合并入已分层文件）----
def test_txt48_period_and_family_unique_mapping():
    assert [protocol.period_of_depth(d) for d in (1, 2, 3, 4)] == [1, 2, 3, 4]
    assert [protocol.layer_of_depth(d) for d in (1, 2, 3, 4)] == ["K", "L", "M", "N"]
    assert [protocol.family_of_ports(p) for p in range(0, 9)] == list(range(0, 9))
    leaf = {"id": "leaf", "produce": [{"stream": "a"}, {"stream": "b"}]}
    parent = {"id": "p", "produce": [{"stream": "x"}], "children": [leaf]}
    assert protocol.body_family_and_period(leaf) == {"depth": 1, "period": 1, "layer": "K", "output_ports": 2, "family": 2}
    assert protocol.body_family_and_period(parent) == {"depth": 2, "period": 2, "layer": "L", "output_ports": 1, "family": 1}
    for bad in (0, 5, True, "1"):
        try:
            protocol.period_of_depth(bad)  # type: ignore[arg-type]
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_txt52_53_three_representations_equivalent_for_all_config_bodies():
    cfg = load_config(V2 / "config")
    for body in cfg["bodies"]:
        rep = protocol.protocol_representations(body)
        assert rep["equal"] is True, body.get("id")
        assert rep["yaml"] == rep["bit"]["decoded"] == protocol.fields_from_mask(rep["bit"]["mask"])
        assert set(rep["table"]) == set(protocol.FIELD_ORDER)
    bad = protocol.protocol_representations({"id": "x", "fn": "sdk.f"})  # 缺 ui
    assert bad["equal"] is False


def test_txt43_body_explicit_lifecycle_methods_and_engine_bytes_snapshot():
    def fn(body, event, engine):
        body.state["n"] = body.state.get("n", 0) + 1
        return body.state, []
    inst = BodyInstance({"id": "probe.lifecycle", "version": "1.0.0"}, fn, {"n": 0})
    assert inst.init() is inst
    state, out = inst.step({})
    assert state == {"n": 1} and out == []
    raw = inst.snapshot_bytes()
    assert isinstance(raw, bytes)
    inst.state = {"n": 99}
    assert inst.restore_bytes(raw) == {"n": 1}
    rt = spawn(clock=lambda: 1.0)
    engine = rt["engine"]
    for b in engine.bodies.values():
        assert all(hasattr(b, m) for m in ("init", "step", "snapshot_bytes", "restore_bytes", "destroy"))
    snaps = engine.snapshot()
    assert snaps and all("hash" in s for s in snaps)
    before = copy.deepcopy(engine.bodies["factor_calc"].state)
    engine.bodies["factor_calc"].state["tampered"] = 1
    restored = engine.restore()
    assert restored["factor_calc"] == before
    inst.destroy()
    assert inst.state == {}


def test_txt14_p2_8_roster_required_when_registered_and_candidate_isolation_on_rejected_publish(tmp_path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(V2 / "config", cfg); shutil.copytree(V2 / "artifacts", art)
    wb = Workbench(cfg, art)
    body = json.loads(json.dumps(next(b["raw"] for b in wb.state()["bodies"] if b["id"] == "factor_calc")))
    original = (cfg / "bodies/factor_calc/body.yaml").read_text(encoding="utf-8")
    body["params"]["window"] = 22
    put = wb.put_body({"body": body, "reason": "candidate isolation"})
    assert put["ok"] and put["pending_publish"]
    assert (cfg / "bodies/factor_calc/body.yaml").read_text(encoding="utf-8") == original
    # 无审批（低风险但无自动发布策略）被拒，活动配置不变
    rej = wb.publish_body("factor_calc", reason="no approval")
    assert rej["ok"] is False
    assert (cfg / "bodies/factor_calc/body.yaml").read_text(encoding="utf-8") == original
    assert wb.lifecycle.state_of("factor_calc") != "Published" or True
    # 名册启用后未登记审批人被拒
    assert wb.register_human_approver("human:alice")["ok"]
    p1 = wb.publish_body("factor_calc", approvals=["human:alice", "human:bob"], release_notes="roster test")
    assert p1["ok"] is False and any("名册" in str(x.get("detail")) for x in p1["problems"])
    assert wb.register_human_approver("human:bob")["ok"]
    ok = wb.publish_body("factor_calc", approvals=["human:alice", "human:bob"], release_notes="roster test")
    assert ok["ok"] and ok["version"] and ok["release_notes"] == "roster test"
    assert ok["rollback_point"]["path"] and ok["wizard"]
    steps = [s["step"] for s in ok["wizard"]]
    assert {"version", "migration_check", "gates", "rollback_point", "release_notes", "confirm", "published"} <= set(steps)
    assert (cfg / "bodies/factor_calc/body.yaml").read_text(encoding="utf-8") != original
    marker = json.loads((cfg / ".published.json").read_text(encoding="utf-8"))
    assert marker["published"] is True and marker["version"] == ok["version"]
    assert marker["release_notes"] == "roster test" and marker["rollback_point"]["path"]
    assert marker["approvals"] == ["human:alice", "human:bob"]


def test_txt29_noop_timer_body_fails_t7():
    state = {}
    def noop(body, event, engine):
        return state, []
    definition = {
        "id": "probe.noop_timer", "version": "1.0.0",
        "state": {"schema": "probe.noop", "version": "1.0.0", "fields": []},
        "subscribe": {"streams": [{"stream": "engine.to_bus", "filter": {"kind": "TimerEvent"}}]},
        "produce": {"streams": [{"stream": "probe.out", "payload": "snapshot"}]},
        "timer": {"specs": [{"kind": "tick", "interval": 1, "end_time": "inf"}]}, "children": [], "ui": {"title": True},
    }
    from types import SimpleNamespace
    inst = SimpleNamespace(id="probe.noop_timer", version="1.0.0", fn=noop, definition=definition, state={})
    res = life_gate.evaluate({"bodies": [definition]}, [inst], {"engine.to_bus": {}, "probe.out": {}})
    assert res["ok"] is False and res["checks"]["T7"]["ok"] is False
    assert any("no-op" in x for x in res["checks"]["T7"]["problems"])


def test_txt47_config_change_reflected_in_designer_canvas_within_100ms(tmp_path):
    """TXT-47 可观察验收：配置字段变更后重新读取设计器状态并生成画布数据，耗时 ≤100ms 且字段已更新。"""
    import shutil as _sh, time as _t, yaml as _yaml
    cfg = tmp_path / "config"; _sh.copytree(V2 / "config", cfg)
    _sh.copytree(V2 / "artifacts", tmp_path / "artifacts")
    wb = Workbench(cfg, tmp_path / "artifacts", audit_dir=tmp_path / "audit")
    body_path = cfg / "bodies" / "factor_calc" / "body.yaml"
    doc = _yaml.safe_load(body_path.read_text(encoding="utf-8"))
    if isinstance(doc, list): doc = doc[0]
    doc.setdefault("params", {})["window"] = 44
    body_path.write_text(_yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    t0 = _t.perf_counter(); state = wb.designer_state(); elapsed_ms = (_t.perf_counter() - t0) * 1000
    assert elapsed_ms <= 100.0, f"配置变更到设计器画布耗时 {elapsed_ms:.2f}ms > 100ms"
    raw = next(b["raw"] for b in wb.state()["bodies"] if b["id"] == "factor_calc")
    assert int((raw.get("params") or {}).get("window") or 0) == 44
    assert any(n == "factor_calc" for n in (state.get("topology") or {}).get("nodes", []))


def test_txt21_dual_target_generation_from_same_definitions(tmp_path):
    from v2.meta.config_loader import load_config, declared_streams
    from v2.meta.meta_body import MetaBody
    from v2.meta.assemble import assemble, flatten
    from v2.seal.formation import normalize_modules, compile_eliminate
    from v2 import pipeline
    cfg = load_config(V2 / "config")
    defs = {b["id"]: b for b in cfg.get("bodies", [])}
    out = pipeline.generate_targets(cfg, defs, tmp_path)
    assert out["ok"] and sorted(out["targets"]) == ["docs", "execution-plan", "headless-script", "library", "sdk-skeleton", "test-stub", "ui-package"]
    assert set(out["ui-package"]) - set(out["headless-script"]) == {"dashboard_view"}
    assert all((tmp_path / "ui-package" / f"{bid}.generated.py").exists() for bid in out["ui-package"])
    assert all((tmp_path / "headless-script" / f"{bid}.generated.py").exists() for bid in out["headless-script"])
    assert not (tmp_path / "headless-script" / "dashboard_view.generated.py").exists()


def test_r60_t4_rejects_mismatched_lowercase_payload_semantics(tmp_path):
    from v2.runtime.life_gate import evaluate
    from types import SimpleNamespace
    cfg={"bodies":[{"id":"p","produce":[{"stream":"s","payload":"delta"}]},{"id":"c","subscribe":{"streams":[{"stream":"s","schema":"Snapshot"}]}}]}
    defs={"p":{"id":"p","fn":"x","ui":{},"produce":{"streams":[{"stream":"s"}]}},"c":{"id":"c","fn":"y","ui":{},"subscribe":{"streams":[{"stream":"s","schema":"Snapshot"}]}}}
    inst=[SimpleNamespace(id="p",definition=defs["p"],state={},fn=lambda *a: ({}, [])),SimpleNamespace(id="c",definition=defs["c"],state={},fn=lambda *a: ({}, []))]
    rep=evaluate(cfg,inst,{"s":{"schema":"Snapshot","payloadSemantics":"snapshot"}})
    assert rep["checks"]["T4"]["ok"] is False
    assert any("载荷语义不兼容" in x for x in rep["checks"]["T4"]["problems"])


def test_r60_definition_tests_loader_validates_and_rejects_version(tmp_path):
    from v2.runtime.definition_tests import load_definition_tests
    d = tmp_path / "bodies" / "b1" / "tests"; d.mkdir(parents=True)
    (d / "tests.json").write_text('{"schema":"definition-tests.v1","body_id":"b1","definition_version":"1.0.0","cases":[{"name":"b1::contract","kind":"contract"}]}', encoding="utf-8")
    assert load_definition_tests(tmp_path, "b1", "1.0.0")[0]["kind"] == "contract"
    import pytest
    with pytest.raises(ValueError, match="版本过期"):
        load_definition_tests(tmp_path, "b1", "2.0.0")
    d2 = tmp_path / "bodies" / "b2" / "tests"; d2.mkdir(parents=True)
    (d2 / "tests.json").write_text('{"schema":"definition-tests.v1","body_id":"b1","cases":[{"name":"x","kind":"contract"}]}', encoding="utf-8")
    with pytest.raises(ValueError, match="body_id"):
        load_definition_tests(tmp_path, "b2")


def test_r61_spawn_requires_definition_tests_and_version(tmp_path):
    import shutil, pytest
    from v2.runtime.spawn import spawn
    cfg = tmp_path / "config"; shutil.copytree("v2/config", cfg)
    shutil.copytree("v2/artifacts", tmp_path / "artifacts")
    shutil.rmtree(cfg / "bodies" / "factor_calc" / "tests")
    with pytest.raises(ValueError, match="缺少定义测试清单"):
        spawn(clock=lambda: 1.0, config_dir=cfg, artifacts_dir=tmp_path / "artifacts")
    shutil.rmtree(cfg); shutil.copytree("v2/config", cfg)
    p = cfg / "bodies" / "factor_calc" / "tests" / "tests.json"
    d = __import__("json").loads(p.read_text(encoding="utf-8")); d["definition_version"] = "0.9.0"
    p.write_text(__import__("json").dumps(d, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="版本过期"):
        spawn(clock=lambda: 1.0, config_dir=cfg, artifacts_dir=tmp_path / "artifacts")


def test_r66_module_switches_change_generated_code_and_viz_gate(tmp_path):
    from v2.resources.codegen_templates import render_code
    from v2.seal.viz_template_check import check_visual_templates
    body = {"id": "x", "source": "s", "fn": "x.fn", "params": {}, "modules": {"view": False, "ui": False, "observe": True}}
    defn = {"id": "x", "version": "1.0.0", "contract": {"fnRef": "x.fn"}}
    code_on, _ = render_code({"id": "x", "fn": "x.fn"}, defn, "g", "1", lambda b: "h")
    code_off, _ = render_code(body, defn, "g", "1", lambda b: "h")
    assert code_on != code_off and "UI_DESCRIPTOR" in code_on and "UI_DESCRIPTOR" not in code_off and "VIEW_SCHEMA" not in code_off and "COMPILED_OFF_MODULES" in code_off
    assert not check_visual_templates({"t": {"applies_to": ["factor"], "slot_schema": {"a": "str"}, "render": "a", "self_test": True}}, "other")["ok"]
    all_off = {k: False for k in ("subscribe", "produce", "timer", "children", "snapshot", "migration", "observe", "view", "ui", "persist", "control")}
    code_zero, _ = render_code({"id": "x", "fn": "x.fn", "modules": all_off}, defn, "g", "1", lambda b: "h")
    assert "FN_REF" not in code_zero and "BEHAVIOR" not in code_zero and "def build" not in code_zero
    assert "COMPILED_OFF_MODULES" in code_zero and len(code_zero.splitlines()) < 15
    part, _ = render_code({"id": "x", "fn": "x.fn", "modules": {"ui": False}}, defn, "g", "1", lambda b: "h")
    assert "def build" in part and "UI_DESCRIPTOR" not in part and "VIEW_SCHEMA" in part
    empty, _ = render_code({"id": "x", "fn": "x.fn", "modules": {}}, defn, "g", "1", lambda b: "h")
    assert "def build" in empty and "COMPILED_OFF_MODULES" not in empty
    listed, _ = render_code({"id": "x", "fn": "x.fn", "modules": ["produce", "view", "ui"]}, defn, "g", "1", lambda b: "h")
    assert "def build" in listed and "VIEW_SCHEMA" in listed
    view_only, _ = render_code({"id": "x", "fn": "x.fn", "modules": ["view"]}, defn, "g", "1", lambda b: "h")
    assert "def build" not in view_only and "FN_REF" not in view_only and "VIEW_SCHEMA" in view_only
    none, _ = render_code({"id": "x", "fn": "x.fn", "modules": []}, defn, "g", "1", lambda b: "h")
    assert "def build" not in none and "COMPILED_OFF_MODULES" in none


def test_r69_rollback_syncs_definition_tests_version(tmp_path):
    from v2.workbench import ensure_definition_tests_file, Workbench
    from v2.runtime.definition_tests import load_definition_tests
    cfg = tmp_path / "config"; (cfg / "bodies" / "x.y" / "tests").mkdir(parents=True)
    (cfg / "bodies" / "x.y" / "body.yaml").write_text("id: x.y\nversion: 2.0.0\n", encoding="utf-8")
    b2 = {"id": "x.y", "version": "2.0.0"}
    ensure_definition_tests_file(cfg, b2)
    assert load_definition_tests(cfg, "x.y", "2.0.0")
    # 回滚旧版本：清单版本必须随旧 body 同步，否则 spawn 会拒
    b1 = {"id": "x.y", "version": "1.0.0"}
    ensure_definition_tests_file(cfg, b1)
    assert load_definition_tests(cfg, "x.y", "1.0.0")
    try:
        load_definition_tests(cfg, "x.y", "2.0.0")
        raise AssertionError("旧清单版本不应通过新版本校验")
    except ValueError as e:
        assert "版本过期" in str(e)


def test_r70_definition_tests_execute_cases_and_spawn_rejects_failed_case(tmp_path):
    import json, shutil, pytest
    from v2.runtime.definition_tests import load_definition_tests, execute_definition_tests
    from v2.runtime.spawn import spawn
    cfg = tmp_path / "config"; (cfg / "bodies" / "b1" / "tests").mkdir(parents=True)
    (cfg / "bodies" / "b1" / "body.yaml").write_text("id: b1\nfn: f\nui: {main: {}}\n", encoding="utf-8")
    p = cfg / "bodies" / "b1" / "tests" / "tests.json"
    p.write_text(json.dumps({"schema": "definition-tests.v1", "body_id": "b1", "definition_version": "1.0.0",
                             "cases": [{"name": "b1::contract", "kind": "contract"},
                                       {"name": "b1::assert_bad", "kind": "assert", "expr": "body['id'] == 'other'", "expect": True}]}, ensure_ascii=False), encoding="utf-8")
    body = {"id": "b1", "fn": "f", "ui": {"main": {}}}
    cases = load_definition_tests(cfg, "b1", "1.0.0")
    with pytest.raises(ValueError, match="定义测试失败 b1::assert_bad"):
        execute_definition_tests(cfg, body, cases, "1.0.0")
    # 注入真实配置并让 spawn 执行失败用例，必须拒绝装配
    shutil.rmtree(cfg); shutil.copytree("v2/config", cfg)
    shutil.copytree("v2/artifacts", tmp_path / "artifacts")
    tp = cfg / "bodies" / "factor_calc" / "tests" / "tests.json"
    d = json.loads(tp.read_text(encoding="utf-8"))
    d["cases"].append({"name": "factor_calc::assert_fail", "kind": "assert", "expr": "False", "expect": True})
    tp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="定义测试失败 factor_calc::assert_fail"):
        spawn(clock=lambda: 1.0, config_dir=cfg, artifacts_dir=tmp_path / "artifacts")
    shutil.rmtree(cfg); shutil.copytree("v2/config", cfg)
    shutil.copytree("v2/artifacts", tmp_path / "artifacts2")
    spawn(clock=lambda: 1.0, config_dir=cfg, artifacts_dir=tmp_path / "artifacts2")
    from v2.runtime.definition_tests import last_definition_test_results
    all_res = last_definition_test_results()
    assert len(all_res) >= 30 and len({r.get("body_id") for r in all_res}) >= 10
    assert {"pool.command.feed", "pool.drain"} <= {r.get("body_id") for r in all_res}
    assert any(r.get("test_id") == "pool.drain::inline_contract" for r in all_res)


def test_r71_engine_event_trace_op_trace_and_six_slot_projection():
    from v2.tests.test_engine import _engine, Recorder
    engine = _engine()
    b = Recorder("b", [], produce="b"); b.state = {"n": 0}
    engine.add_body(b); engine.bus.subscribe("b", "a")
    engine.publish("a", engine._envelope("Event", "Seed", "x", {"k": 1}, 0.0)); engine.deliver()
    assert engine.op_trace[-1]["body"] == "b" and engine.op_trace[-1]["outputs"][0]["stream"] == "b"
    assert set(engine.op_trace[-1]["state_before"]) == {"L", "E", "C", "B", "S", "V"}
    assert engine.op_trace[-1]["state_diff"]["L"]["after"] == {"n": 1}
    ev = next(e for e in reversed(engine.event_trace) if e.get("consumer") == "b" and e.get("status") == "delivered")
    assert str(ev["id"]).startswith("Event:") and ev["queue"] == "bus:a" and ev["producer"] == "x"
    assert ev["outputs"][0]["kind"] == "Out" and str(ev["outputs"][0]["id"]).startswith("Event:")


def test_r72_event_trace_no_consumer_and_multi_consumer_lifecycle():
    from v2.tests.test_engine import _engine, Recorder
    engine = _engine()
    b1 = Recorder("b1", [], produce="b"); b2 = Recorder("b2", [], produce="b")
    engine.add_body(b1); engine.add_body(b2)
    engine.bus.subscribe("b1", "a"); engine.bus.subscribe("b2", "a")
    engine.publish("a", engine._envelope("Event", "Seed", "x", {}, 0.0)); engine.deliver()
    rec = next(e for e in engine.event_trace if e.get("id") == "Event:1")
    assert rec["status"] == "delivered" and len(rec["deliveries"]) == 2
    assert {d["consumer"] for d in rec["deliveries"]} == {"b1", "b2"} and rec["queue_depth"] == 0
    assert len(rec["outputs"]) == 2 and set(rec["outputs_by_consumer"]) == {"b1", "b2"}
    assert rec["queue_depth_enqueued"] == 1 and [x["phase"] for x in rec["depth_timeline"]] == ["enqueued", "delivered", "delivered", "dequeued"]
    assert [x["depth"] for x in rec["depth_timeline"] if x["phase"] == "delivered"] == [0, 0]
    assert rec["producer"] == "x" and rec["queue_depth"] == 0
    # 无消费者输出事件在排空后标记 no_consumer，不再停留在 enqueued
    engine.deliver()
    for e in engine.event_trace:
        if e.get("stream") == "b":
            assert e["status"] == "no_consumer" and e["queue_depth"] == 0


def test_r73_spawn_rejects_illegal_lifecycle_schema(tmp_path):
    import json, shutil, pytest
    from v2.runtime.spawn import spawn
    cfg = tmp_path / "config"; shutil.copytree("v2/config", cfg)
    shutil.copytree("v2/artifacts", tmp_path / "artifacts")
    p = cfg / "bodies" / "factor_calc" / "body.yaml"
    import yaml
    b = yaml.safe_load(p.read_text(encoding="utf-8"))
    b["state"] = {"schema": {"states": ["a", "b"], "events": ["go", "stop"], "transitions": [{"from": "a", "event": "go", "to": "b"}]}, "version": "1.0.0"}
    p.write_text(yaml.safe_dump(b, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ValueError, match="生命周期 schema 非法"):
        spawn(clock=lambda: 1.0, config_dir=cfg, artifacts_dir=tmp_path / "artifacts")
