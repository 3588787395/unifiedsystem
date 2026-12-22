"""H2 CLI-only 逐项穷举门禁：10 个 CLI 命令全部枚举并映射 UI/API 或系统启动入口。"""
from __future__ import annotations

from v2.tools import h2_cli_exhaustive as h2


def test_all_cli_commands_enumerated_and_ui_covered():
    rep = h2.build_report()
    assert rep["ok"] is True, rep
    assert rep["cli_commands"] == sorted(h2.EXPECTED_COMMANDS)
    assert len(rep["cli_commands"]) == 11
    assert rep["missing_mapping"] == []
    assert rep["missing_help"] == []
    assert rep["ui_control_missing"] == []
    assert rep["api_reference_missing"] == []
    assert rep["cli_only_definition_api_ops"] == []
    for name in ("config-list", "config-put", "config-delete", "config-test", "config-apply", "config-publish"):
        row = rep["mapping"][name]
        assert row["definition_api_operation"] is True
        assert row["ui_controls"] and row["api"]
        assert row["covered_by_ui"] is True
