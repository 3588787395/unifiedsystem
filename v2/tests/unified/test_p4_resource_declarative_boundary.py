"""P4：声明式资源线边界——旧业务 Python 生成器/behavior.kind/operators 回落路径已删除并拒绝残留。"""
from pathlib import Path
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]


def test_legacy_business_generators_deleted_and_gates_pass():
    for rel in ("v2/resources/codegen_templates.py", "v2/resources/behavior_catalog.json",
                "v2/resources/operators.py", "v2/meta/codegen.py", "v2/pipeline.py", "v2/growth.py",
                "v2/runtime/spawn.py", "v2/runtime/life_gate.py",
                "v2/runtime/definition_tests.py", "v2/runtime/control.py",
                "v2/runtime/governance.py", "v2/runtime/refactor_gates.py",
                "v2/runtime/resilience.py", "v2/runtime/trading_data.py",
                "v2/seal/port_linter.py", "v2/seal/port_registry.py", "v2/seal/v14_linter.py",
                "v2/resources/workbench_ops.py", "v2/seeds/seed_core.py", "v2/ui/viewport.py",
                "v2/config-unfolded", "v2/systems/trading-life"):
        assert not (ROOT / rel).exists(), f"旧业务生成路径仍存在: {rel}"
    from v2.resources.program_loader import ProgramLibrary
    lib = ProgramLibrary(ROOT / "v2/resources/programs")
    assert "sdk.trade.account" not in lib.keys() and "sdk.workbench.canvas" not in lib.keys()
    wb_src = (ROOT / "v2/workbench.py").read_text(encoding="utf-8")
    assert len(wb_src.splitlines()) < 200, "v2/workbench.py 必须是薄事务适配器"
    assert "import pipeline" not in wb_src and "class WorkbenchSession(" not in wb_src
    assert "ConfigTransaction" in wb_src and "WorkbenchSession" in wb_src
    for stage in ("core-boundary", "artifact-hash", "delete-check"):
        out = subprocess.run([sys.executable, "v2/tools/arch_gate.py", stage], cwd=ROOT,
                             capture_output=True, text=True, timeout=60)
        report = json.loads(out.stdout)
        assert report["failures"] == [], f"{stage}: {report['failures']}"


def test_workbench_rejects_behavior_kind_and_checks_declarative_resources():
    from v2.workbench import operator_layer_check, validate_behavior
    legacy = {"id": "x.legacy", "fn": "sdk.factor.ma20", "behavior": {"kind": "rolling_indicator"}}
    errs = validate_behavior(legacy)
    assert errs and errs[0].startswith("CFG-BEHAVIOR-REMOVED")
    checked = operator_layer_check({"bodies": [legacy, {"id": "x.ok", "fn": "operator.window_guard"}]})
    assert checked["ok"] is False
    assert any("CFG-BEHAVIOR-REMOVED" in e for e in checked["errors"])
    ok = operator_layer_check({"bodies": [{"id": "x.ok", "fn": "operator.window_guard"}]})
    assert ok == {"ok": True, "errors": [], "checked": 1}


def test_resource_loader_only_serves_declarative_programs_and_rejects_legacy_refs():
    class _T:
        def fn(self, *a, **k):
            return None
    from v2.resources.loader import ResourceLoader
    loader = ResourceLoader({"meta": _T(), "terminal": _T()})
    keys = loader.keys()
    assert "operator.window_guard" in keys
    assert "sdk.factor.ma20" not in keys
    proto = loader.resource_protocol("operator.window_guard")
    assert set(proto) == set(ResourceLoader.PROTOCOL_FIELDS)
    try:
        loader.lookup("sdk.factor.ma20")
    except KeyError as exc:
        assert "声明式资源线" in str(exc)
    else:
        raise AssertionError("旧业务 fn 必须被声明式资源线拒绝")


def test_meta_body_facade_has_no_forbidden_imports():
    src = (ROOT / "v2/meta/meta_body.py").read_text(encoding="utf-8")
    for bad in ("from ..seal", "from ..ui", "meta.codegen"):
        assert bad not in src
    from v2.meta.meta_body import MetaBody
    from v2.meta.program_meta import ProgramMeta
    assert issubclass(MetaBody, ProgramMeta)
    assert not (ROOT / "v2/meta/legacy_meta_surface.py").exists()
    assert len(src.splitlines()) < 60
