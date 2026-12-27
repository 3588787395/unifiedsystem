"""R106 v25 V12/V13：Workbench.state() 暴露全层级 all_properties，嵌套子体与顶层统一体同源推导。"""
from __future__ import annotations

from pathlib import Path

from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parent.parent


def test_r106_state_exposes_all_hierarchy_properties_including_nested_children():
    wb = Workbench(ROOT / "config", ROOT / "artifacts")
    st = wb.state()
    assert len(st["bodies"]) == 17
    ap = st.get("all_properties")
    assert isinstance(ap, dict) and len(ap) == 19
    assert "pool.command.feed" in ap and "pool.drain" in ap
    for bid, pr in ap.items():
        assert pr.get("provider") == "builtin" and "role" in pr and "stability" in pr and "valence" in pr
        if bid in {b["id"] for b in st["bodies"]}:
            top = next(b for b in st["bodies"] if b["id"] == bid)
            assert pr["role"] == top["properties"]["role"] and pr["stability"] == top["properties"]["stability"]
    assert ap["pool.drain"]["role"] == "有状态统一体"
