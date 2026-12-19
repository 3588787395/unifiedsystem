"""VERDICT-53 P0-3/P0-4 重做：阶段3活部署/阶段4独立自举与真实回滚/CI R1-R7 的回归护栏。"""
from __future__ import annotations
import json
import os
import shutil
import tempfile
from pathlib import Path

from v2.growth import operator_templates
from v2.tools import stage3_live_deploy as s3
from v2.tools.rollback_to_seed import rollback, snapshot
from v2.tools.test_first_gate import check_manifest

ROOT = Path(__file__).resolve().parents[1]


def test_stage3_templates_validate_shape_and_synthetic_all_kinds():
    kinds = set()
    for t in operator_templates():
        body = s3.normalize_body(t["body"])
        assert "ui" in body and {"in_port", "out_port"} <= set(body["ui"])
        if body["behavior"]["kind"] not in kinds:
            kinds.add(body["behavior"]["kind"])
            res = s3.synthetic_test(body)
            assert res["ok"], (body["id"], body["behavior"]["kind"], res)
    assert len(kinds) == 12


def test_stage3_live_evidence_all_100_templates_six_done():
    ev = ROOT / "evidence/stage3/live-deploy/live-deploy-evidence.json"
    assert ev.exists()
    d = json.loads(ev.read_text(encoding="utf-8"))
    sm = d["summary"]
    assert sm["templates_total"] == 100 and sm["templates_live_loaded"] == 100
    assert sm["templates_loaded_from_generated_module"] == 100
    assert sm["templates_done_six"] == 100 and sm["all_done"] is True
    assert all(sm["six_totals"].values()) and sm["regen_mismatch"] == []
    for bid, row in d["templates"].items():
        assert row["loaded_from_generated"] and row["done"], bid
        assert all(row["six"].values()), bid


def test_stage4_independent_evidence_20_rounds_and_rollback():
    ev = ROOT / "evidence/stage4/independent-bootstrap-rollback.json"
    assert ev.exists()
    d = json.loads(ev.read_text(encoding="utf-8"))
    s = d["summary"]
    assert s["all_ok"] and s["B1_seed_to_L1"] and s["B2_L1_regen_equal"]
    assert s["B3_n"] == 20 and s["B3_all_l1_hashes_equal"] and s["B3_all_behavior_hashes_equal"]
    assert s["B3_behavior_per_body_equal"] and s["B4_schema_self_describe"]
    assert s["engine_participates"] is False
    assert s["rollback_ok"] and s["rollback_tree_identical"]
    assert len(d["rounds"]) == 20 and all(r["engine_participates"] is False for r in d["rounds"])


def test_rollback_to_seed_real_tree_roundtrip(tmp_path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    cfg.mkdir(); art.mkdir()
    (cfg / "a.yaml").write_text("x: 1\n", encoding="utf-8")
    (art / "a.generated.py").write_text("# generated\n", encoding="utf-8")
    (art / "b.generated.py").write_text("# generated b\n", encoding="utf-8")
    snap = tmp_path / "snap"
    manifest = snapshot(cfg, art, snap)
    (cfg / "a.yaml").write_text("x: 999\n", encoding="utf-8")       # 改坏
    (art / "b.generated.py").unlink()                                # 删除
    (art / "stray.generated.py").write_text("# stray\n", encoding="utf-8")  # 多写
    res = rollback(cfg, art, snap)
    assert res["ok"] and res["tree_identical_to_seed"]
    assert (cfg / "a.yaml").read_text(encoding="utf-8") == "x: 1\n"
    assert (art / "b.generated.py").exists() and not (art / "stray.generated.py").exists()
    assert res["manifest_root_digest"] == manifest["root_digest"]


def test_ci_r1_r7_evidence_green():
    ev = ROOT / "evidence/ci/r1-r7-result.json"
    d = json.loads(ev.read_text(encoding="utf-8"))
    assert d["ok"] and all(d["summary"].values()), d["summary"]


def test_test_first_gate_rejects_violation_with_location(tmp_path):
    impl = tmp_path / "impl.py"; test = tmp_path / "test_x.py"
    impl.write_text("x=1\n", encoding="utf-8"); test.write_text("def test_a(): pass\n", encoding="utf-8")
    # 正常：测试 mtime <= 实现 mtime
    os.utime(test, (1000, 1000)); os.utime(impl, (2000, 2000))
    ok_res = check_manifest_pairs([{"test": str(test), "impl": str(impl)}])
    assert ok_res["ok"]
    # 违反先测顺序：测试在实现之后改（test mtime > impl mtime）→ 拒绝并定位
    os.utime(test, (3000, 3000))
    bad = check_manifest_pairs([{"test": str(test), "impl": str(impl)}])
    assert bad["ok"] is False and bad["violations"]
    v = bad["violations"][0]
    assert v["test"].endswith("test_x.py") and v["impl"].endswith("impl.py") and "mtime" in v["reason"]
    # sha256 留档被破坏也会被拒
    os.utime(test, (1000, 1000))
    rec = check_manifest_pairs([{"test": str(test), "impl": str(impl)}])
    test.write_text("def test_a(): assert True\n", encoding="utf-8")
    tamper = check_manifest(record_path=tmp_path / "m.json", entries=[{"test": str(test), "impl": str(impl)}],
                            recorded=rec["entries"])
    assert tamper["ok"] is False and any("sha256" in x["reason"] for x in tamper["violations"])


def check_manifest_pairs(pairs):
    """测试辅助：对临时对记录再校验（复用正式 gate 的 check_manifest）。"""
    from v2.tools.test_first_gate import build_entries
    entries = build_entries(pairs)
    return check_manifest(record_path=None, entries=entries, recorded=entries)


def test_resident_kernel_boundary_no_factory_wrapper():
    """P2-10：常驻内核（meta.self/term.display）与生成业务体边界明确，14/14 产物无 factory 导入。"""
    from v2.runtime.spawn import spawn
    arts = sorted((ROOT / "artifacts").glob("*.generated.py"))
    assert len(arts) == 14
    resident = {"meta.self.generated.py", "term.display.generated.py"}
    for p in arts:
        src = p.read_text(encoding="utf-8")
        assert "from v2.resources.operators import factory" not in src, p.name
        if p.name in resident:
            assert "RESIDENT_KERNEL = True" in src
        else:
            assert "RESIDENT_KERNEL" not in src and "def fn(" in src and "def build(params=None):" in src
    rt = spawn(clock=lambda: 1.0)
    loader, engine = rt["loader"], rt["engine"]
    # 常驻体由运行时真实绑定（不是执行生成 stub）
    assert engine.bodies["meta.self"].fn == rt["meta"].fn
    assert engine.bodies["term.display"].fn == rt["terminal"].fn
    assert loader.lookup("meta.generator") == rt["meta"].fn
    assert loader.lookup("terminal.display") == rt["terminal"].fn
    # 生成 stub 若被独立执行必须明确拒绝，不能冒充常驻实现
    ns = {}
    exec(compile((ROOT / "artifacts/meta.self.generated.py").read_text(encoding="utf-8"), "meta.self.generated.py", "exec"), ns)
    try:
        ns["build"]({})(None, {}, None)
    except RuntimeError as exc:
        assert "常驻内核" in str(exc)
    else:
        raise AssertionError("常驻 stub 必须拒绝执行")


def test_four_entry_isolated_processes_same_digests():
    """P2-f：四入口分别由独立 Python 子进程 + 独立工作树重生成，config 与 artifact 摘要一致且 pid 互异。"""
    import json
    d = json.loads((ROOT / "evidence/stage4/T4-5-8-four-entry.json").read_text(encoding="utf-8"))
    d = d["four_entries"]
    rows = {k: d[k] for k in ("cli", "api", "ai", "ui")}
    assert all(v["ok"] and v["isolated_process"] for v in rows.values()), rows
    assert len({v["pid"] for v in rows.values()}) == 4
    assert len({v["digest"] for v in rows.values()}) == 1
    assert len({v["artifact_digest"] for v in rows.values()}) == 1
    assert d["all_ok"] is True and d["unique_pids"] == 4 and d["unique_artifact_digests"] == 1
