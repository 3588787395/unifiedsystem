"""NC-04 K5：复合过多只产生软告警、不改变校验 ok。"""
from pathlib import Path
from v2.workbench import Workbench, composite_warnings

ROOT = Path(__file__).resolve().parents[1]


def test_existing_config_has_warnings_channel_without_failing():
    wb = Workbench(ROOT / "config", ROOT / "artifacts")
    state = wb.state()
    cfg = wb._validate_dir(wb.config_dir)
    assert "warnings" in cfg and isinstance(cfg["warnings"], list)
    res = wb.validate_payload({"body": {"id": "probe.k5", "fn": "sdk.factor.ma20", "subscribe": ["market.bars"],
                                         "produce": ["factor.ma20"], "state": {}, "children": []}})
    assert "warnings" in res


def test_composite_over_limit_warns_but_not_fails():
    cfg = {"bodies": [
        {"id": "root", "children": ["c1", "c2"]},
        {"id": "c1", "children": ["g1", "g2", "g3", "g7"]},
        {"id": "c2", "children": ["g4", "g5", "g6"]},
        {"id": "g1"}, {"id": "g2"}, {"id": "g3"}, {"id": "g4"}, {"id": "g5"}, {"id": "g6"}, {"id": "g7"},
    ]}
    warnings = composite_warnings(cfg)
    assert any("children 总数" in w or "嵌套深度" in w for w in warnings)
    assert composite_warnings({"bodies": [{"id": "leaf"}]}) == []


def test_k5_warning_is_soft_not_in_problems():
    wb = Workbench(ROOT / "config", ROOT / "artifacts")
    checked = wb._validate_dir(wb.config_dir)
    assert checked["ok"] is True
    assert all("K5" not in str(p) for p in checked["problems"])
