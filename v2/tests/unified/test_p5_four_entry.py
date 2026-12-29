"""P5/G6：UI/CLI/AI/API 四入口独立进程经同一 Definition API/事务/生命周期产出同 plan/artifact/config 哈希。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
WORKER = ROOT / "v2/tools/unified_entry.py"


def _write(p: Path, d):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")


def _cfg(root: Path):
    _write(root / "streams/in.yaml", {"name": "in", "schema": "Sample", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(root / "streams/out.yaml", {"name": "out", "schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(root / "bodies/g1/body.yaml", {
        "id": "g1", "role": "算子", "version": "1.0.0", "fn": "operator.window_guard", "params": {"limit": 4},
        "subscribe": [{"stream": "in", "backpressure": "block"}],
        "produce": [{"stream": "out", "payload": "snapshot"}],
        "ui": {"title": "G1"}, "pos": {"x": 100, "y": 100},
    })


def test_four_entries_independent_processes_same_hashes_and_lifecycle_source(tmp_path):
    results = {}
    payload = {"body_id": "g1", "patch": {"params": {"limit": 11}}}
    for entry in ("cli", "api", "ai", "ui"):
        wd = tmp_path / entry; cfg = wd / "cfg"; _cfg(cfg)
        pf = wd / "payload.json"; pf.parent.mkdir(parents=True, exist_ok=True)
        pf.write_text(json.dumps(payload), encoding="utf-8")
        cp = subprocess.run([sys.executable, str(WORKER), "--entry", entry, "--config-dir", str(cfg),
                             "--payload-file", str(pf)], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        assert cp.returncode == 0, (entry, cp.stdout[-500:], cp.stderr[-500:])
        out = json.loads(cp.stdout.strip().splitlines()[-1])
        assert out["ok"] is True, out
        results[entry] = out
    # 四入口同配置 → 同 plan_hash / artifact_hash / 最终配置摘要
    for field in ("plan_hash", "artifact_hash", "config_digest"):
        vals = {e: results[e][field] for e in results}
        assert len(set(vals.values())) == 1, (field, vals)
        assert all(vals.values()), vals
    # 生命周期六态顺序到 Published，入口来源真实记录；未跳级
    src_map = {"cli": "cli", "api": "api", "ai": "agent", "ui": "ui"}
    for entry, out in results.items():
        lc = out["lifecycle"]
        assert lc["state"] == "Published", (entry, lc)
        assert [a["to"] for a in lc["history"]] == ["Draft", "Validated", "Generated", "Tested", "Published"], lc
        assert all(a["source"] == src_map[entry] for a in lc["history"]), lc
        assert out["source"] == src_map[entry]
        assert [s["method"] for s in out["steps"]] == ["updateDefinition", "validateDefinition", "generateArtifacts", "testDefinition", "publishDefinition"]
    # 独立进程 pid 互不相同
    assert len({out["pid"] for out in results.values()}) == 4


def test_definition_api_rejects_skip_ai_forbidden_and_direct_publish(tmp_path):
    from v2.meta.definition_api import DefinitionAPI
    from v2.tools.program_workbench_app import WorkbenchSession
    cfg = tmp_path / "cfg"; _cfg(cfg)
    s = WorkbenchSession(cfg, programs_dir=ROOT / "v2/resources/programs")
    api = DefinitionAPI(s, source="api", actor="api-user")
    # 跳级：未 Validated 直接 Generated / 未 Tested 直接 Published 被拒绝且不推进生命周期
    g = api.generateArtifacts("g1")
    assert g["ok"] is False and g["lifecycle"]["state"] is None
    p = api.publishDefinition("g1")
    assert p["ok"] is False
    assert api.validateDefinition("g1")["ok"] is True
    assert api.getLifecycle("g1")["lifecycle"]["state"] == "Validated"
    # AI 白名单：不能触及 core/engine/artifact/exec 等旁路字段
    ai = DefinitionAPI(s, source="ai", actor="ai-user")
    bad = ai.updateDefinition("g1", {"core": "x"})
    assert bad["ok"] is False and any("白名单" in i or "不在白名单" in i for i in (bad.get("issues") or []))
    # 正常顺序后发布并归档
    assert api.generateArtifacts("g1")["ok"] is True
    assert api.testDefinition("g1")["ok"] is True
    assert api.publishDefinition("g1")["ok"] is True
    assert api.archiveDefinition("g1", "superseded")["ok"] is True
    lc = api.getLifecycle("g1")["lifecycle"]
    assert lc["state"] == "Archived"
    assert [a["to"] for a in lc["history"]] == ["Draft", "Validated", "Generated", "Tested", "Published", "Archived"]
