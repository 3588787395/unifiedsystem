"""P5：最小自锁基线（≤200 行五层互锁）正/负行为。"""
from pathlib import Path
import json
import shutil
import subprocess
import sys

from v2.seal import self_lock as sl
from v2.core import invariants

ROOT = Path(__file__).resolve().parents[3]


def test_real_repo_self_lock_passes_auto_layers_and_reports_human_approval_pending():
    report = sl.run_self_lock(ROOT)
    assert report["failures"] == []
    assert report["approval_pending"] is True
    assert "L5 人工审批未完成（不代签）" in report["uncovered_clauses"]
    assert len((ROOT / "v2/seal/self_lock.py").read_text(encoding="utf-8").splitlines()) <= 200
    out = subprocess.run([sys.executable, "v2/tools/arch_gate.py", "self-lock"], cwd=ROOT, capture_output=True, text=True, timeout=60)
    payload = json.loads(out.stdout)
    assert payload["stage"] == "self-lock" and payload["failures"] == []


def test_tampered_baseline_and_forbidden_meta_are_rejected(tmp_path):
    for rel in sl.HASHED_FILES:
        src = ROOT / rel
        if src.exists():
            dst = tmp_path / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    # 先按原样通过基线
    assert sl.check_baseline(tmp_path) == []
    # 局部篡改冻结核心文件（改一个字节）→ L2 哈希拒绝
    p = tmp_path / "v2/core/protocol.py"
    p.write_text(p.read_text(encoding="utf-8") + "\n# tamper\n", encoding="utf-8")
    fails = sl.check_baseline(tmp_path)
    assert any("protocol.py" in f and "哈希被改动" in f for f in fails)
    # B 禁止清单命中真实业务 kind / exec
    assert sl.scan_forbidden('if kind == "trading_signal": exec("x")', "demo.py")
    meta = tmp_path / "v2/meta/meta_body.py"
    meta.write_text("from ..seal import x\n", encoding="utf-8")
    assert any("越界依赖" in f for f in sl.check_imports(tmp_path))


def test_l1_type_lock_and_l4_runtime_assertion_detect_tamper():
    saved = invariants.PROTOCOLS
    try:
        invariants.PROTOCOLS = saved + ("FP9_ninth",)
        assert any("8 协议" in f for f in sl.check_types())
    finally:
        invariants.PROTOCOLS = saved
    assert sl.check_runtime_assertions() == []
    # L2 导入白名单不放过 seal/ui/codegen
    assert sl.check_imports(ROOT) == []
