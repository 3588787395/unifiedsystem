"""NC-07：L1–L5 测试分层报告工具与落盘留档验收。"""
from pathlib import Path
from v2.tools.test_layers_report import build_report, render_markdown, main, OUT

ROOT = Path(__file__).resolve().parents[2]


def test_all_five_layers_populated_and_no_unclassified_tests():
    report = build_report(ROOT / "v2/tests")
    assert report["ok"] is True
    for layer in ("L1", "L2", "L3", "L4", "L5"):
        assert report["layers"][layer]["files"], layer
        assert report["layers"][layer]["cases"] >= 1
    assert report["unclassified"] == []
    assert "test_ui_interaction_completeness.py" in [f["file"] for f in report["layers"]["L4"]["files"]]
    assert "sha256" in report["test_first"]["entries"][0]
    assert "mtime_ns" in report["test_first"]["entries"][0]


def test_report_renders_and_writes_evidence_files():
    main(["--write"])
    assert (OUT / "report.json").exists() and (OUT / "report.md").exists() and (OUT / "test-first.json").exists()
    md = render_markdown(build_report(ROOT / "v2/tests"))
    for layer in ("L1", "L2", "L3", "L4", "L5"):
        assert layer in md
