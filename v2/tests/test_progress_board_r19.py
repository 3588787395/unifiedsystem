"""R19：进度只由系统证据计算（C2/C3/C4），无绿色产物=红；AI 声明文件不影响结果。"""
from __future__ import annotations
import json, shutil, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]


def test_progress_board_system_evidence_only_and_detects_red(tmp_path):
    from v2.tools.progress_board import compute_progress
    res = compute_progress(ROOT)
    assert res["source"] == "system_evidence_only" and res["ai_declarations_ignored"] is True
    assert res["green"] == res["total"] == 15 and res["progress_percent"] == 100.0
    assert res["c4"]["single_card_within_5s"] is True and res["c4"]["single_card_observed_ms"] < 5000
    assert res["c4"]["single_card_window_ms"] == 5000 and res["c4"]["full_system_window_ms"] == 300000
    # 复制仓库关键目录到临时树：删掉一个产物 → 进度必须变红，且伪造的 AI 声明文件不改变结果
    tmp = tmp_path / "repo"
    for rel in ("v2/config", "v2/artifacts", "v2/meta/meta_body.py", "v2/terminal/server.py", "v2/evidence/h-wb/V10-latency.json", "v2/evidence/stage3/live-deploy/live-deploy-evidence.json", "v2/evidence/stage4/independent-bootstrap-rollback.json", "v2/evidence/ui-e2e-r18/ui-e2e-evidence.json", "v2/evidence/six-evidence.json"):
        src, dst = ROOT / rel, tmp / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir(): shutil.copytree(src, dst, dirs_exist_ok=True)
        elif src.exists(): shutil.copy2(src, dst)
    (tmp / "v2/evidence/progress").mkdir(parents=True, exist_ok=True)
    (tmp / "v2/evidence/progress/ai-claim.json").write_text(json.dumps({"progress": 100, "all_green": True}), encoding="utf-8")
    (tmp / "v2/artifacts/tick_source.generated.py").unlink()
    bad = compute_progress(tmp)
    assert bad["green"] == 14 and bad["total"] == 15 and bad["red"] == 1
    assert bad["progress_percent"] == round(100 * 14 / 15, 4)
    red = next(r for r in bad["rows"] if r["id"] == "tick_source")
    assert red["green"] is False and "generated artifact missing" in red["reasons"]
    # C2–C6 证据缺失必须变红：删掉某体的六件事证据后，即便产物存在也不绿
    ev_path = tmp / "v2/evidence/six-evidence.json"
    ev = json.loads(ev_path.read_text(encoding="utf-8"))
    ev["bodies"].pop("factor_calc", None)
    ev_path.write_text(json.dumps(ev, ensure_ascii=False), encoding="utf-8")
    missing_ev = compute_progress(tmp)
    row = next(r for r in missing_ev["rows"] if r["id"] == "factor_calc")
    assert row["green"] is False and "six evidence missing" in row["reasons"]
