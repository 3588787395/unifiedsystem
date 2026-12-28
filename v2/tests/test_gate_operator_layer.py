from __future__ import annotations

import json
from argparse import Namespace
from pathlib import Path

from v2 import cli
from v2.workbench import operator_layer_check


def test_operator_layer_rejects_syntax_damage(tmp_path: Path) -> None:
    damaged = tmp_path / "operators.py"
    damaged.write_text("def factory(:\n    pass\n", encoding="utf-8")

    result = operator_layer_check({"bodies": []}, damaged)

    assert result["ok"] is False
    assert result["checked"] == 0
    assert "无法读取或解析" in result["errors"][0]


def test_operator_layer_rejects_missing_factory(tmp_path: Path) -> None:
    damaged = tmp_path / "operators.py"
    damaged.write_text("def make_thing():\n    return lambda: None\n", encoding="utf-8")

    result = operator_layer_check({"bodies": []}, damaged)

    assert result["ok"] is False
    assert result["errors"] == ["算子模块缺少 factory 入口"]


def test_operator_layer_rejects_unknown_configured_fn() -> None:
    result = operator_layer_check(
        {"bodies": [{"id": "bad-body", "fn": "sdk.definitely.not.registered"}]}
    )

    assert result["ok"] is False
    assert result["checked"] == 1
    assert "bad-body" in result["errors"][0]
    assert "KeyError" in result["errors"][0]


def test_cli_check_fails_when_operator_module_is_damaged(tmp_path: Path, monkeypatch, capsys) -> None:
    resources = tmp_path / "resources"
    resources.mkdir()
    (resources / "operators.py").write_text("def factory(:\n    pass\n", encoding="utf-8")
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "_load", lambda: {"bodies": []})
    monkeypatch.setattr(cli, "declared_streams", lambda _config: set())
    monkeypatch.setattr(
        cli.pipeline,
        "check",
        lambda *_args, **_kwargs: {
            "ok": True,
            "formation": {"rules": [], "forms": [], "problems": []},
            "body_form_problems": [],
        },
    )

    exit_code = cli.cmd_check(Namespace())
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 1
    assert output["ok"] is False
    assert output["operator_layer"]["ok"] is False
