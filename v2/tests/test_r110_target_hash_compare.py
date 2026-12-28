"""R110 H11：生成哈希必须与上次生成对比（first_run/unchanged/changed/added/removed）。"""
from __future__ import annotations

import json, shutil
from pathlib import Path

from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parent.parent


def _wb(tmp_path: Path) -> Workbench:
    shutil.copytree(ROOT / "config", tmp_path / "config")
    shutil.copytree(ROOT / "artifacts", tmp_path / "artifacts")
    return Workbench(tmp_path / "config", tmp_path / "artifacts", tmp_path / "audit")


def test_r110_h11_first_generation_then_same_generation_reports_no_changes(tmp_path):
    wb = _wb(tmp_path)
    r1 = wb.compile_targets()
    for t in ("ui-package", "headless-script"):
        c1 = r1[t]["hash_compare"]
        assert c1["first_run"] is True and c1["same_as_last"] is False
        assert c1["total"] == len(r1[t]["files"]) and c1["added"] == r1[t]["files"] and c1["previous_digest"] is None
    r2 = wb.compile_targets()
    for t in ("ui-package", "headless-script"):
        c2 = r2[t]["hash_compare"]
        assert c2["first_run"] is False and c2["same_as_last"] is True
        assert c2["changed"] == [] and c2["added"] == [] and c2["removed"] == []
        assert c2["previous_digest"] == r1[t]["hash_compare"]["current_digest"]
        assert c2["current_digest"] == c2["previous_digest"]


def test_r110_h11_changed_and_removed_artifacts_detected_against_last_generation(tmp_path):
    wb = _wb(tmp_path)
    wb.compile_targets()
    hp = tmp_path / "audit" / "target-history.json"
    hist = json.loads(hp.read_text(encoding="utf-8"))
    keys = sorted(hist["ui-package"]["hashes"])
    hist["ui-package"]["hashes"][keys[0]] = "0" * 64
    hist["ui-package"]["hashes"].pop(keys[-1])
    hp.write_text(json.dumps(hist), encoding="utf-8")
    r = wb.compile_targets()["ui-package"]["hash_compare"]
    assert r["same_as_last"] is False and r["changed"] == [keys[0]]
    assert len(r["added"]) == 1 and r["removed"] == []
