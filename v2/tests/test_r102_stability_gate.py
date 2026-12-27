"""R102 v25 V11：稳定性=false 禁止存在/生成（真实 Workbench 生成器与 MetaBody 配置接收均硬拦截）。"""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from v2.meta.config_loader import load_config
from v2.meta.meta_body import MetaBody
from v2.seal.properties import unstable_bodies
from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]


def _unstable_cfg():
    cfg = copy.deepcopy(load_config(ROOT / "config"))
    b = next(x for x in cfg["bodies"] if x["id"] == "delay_feedback")
    b["timer"][0]["end_time"] = "bad"  # 稳定性=false（八隅体不饱和），但绕过上层校验直接送生成器必须被拦
    return cfg


def test_r102_v25_v11_unstable_body_blocks_generation(tmp_path):
    wb = Workbench(ROOT / "config", ROOT / "artifacts")
    cfg = _unstable_cfg()
    bad = unstable_bodies(cfg)
    assert bad and bad[0]["id"] == "delay_feedback" and any("end_time" in r for r in bad[0]["reasons"])
    out = tmp_path / "gen-bad"
    with pytest.raises(ValueError, match="V25 稳定性=false 禁止生成"):
        wb._generate(cfg, out)
    assert not (out / "delay_feedback.generated.py").exists()
    good = tmp_path / "gen-good"
    arts = wb._generate(load_config(ROOT / "config"), good)
    assert "delay_feedback" in arts and (good / "delay_feedback.generated.py").exists()


def test_r102_v25_v11_meta_body_rejects_unstable_config_via_real_event():
    cfg = load_config(ROOT / "config")
    meta = MetaBody(resolver=None, declared_streams={s["name"] for s in cfg.get("streams", [])})
    state, out = meta.fn(None, {"kind": "ConfigChange", "payload": _unstable_cfg()}, None)
    assert out and out[0].get("kind") == "RenderFrame"
    assert state["管线状态"]["valid"] is False
    assert any(p.get("rule") == "V25" and "稳定性=false" in p.get("detail", "") for p in state["管线状态"]["formation"]["problems"])
    # 被拒配置不得污染已接受配置的性质库
    assert "delay_feedback" not in (state.get("性质") or {})


def test_r102_v25_v11_v12_nested_child_properties_and_stability_gate():
    from v2.seal.properties import all_properties, unstable_bodies
    cfg = load_config(ROOT / "config")
    props = all_properties(cfg)
    assert len(props) == 19 and "pool.command.feed" in props and "pool.drain" in props
    sp = next(x for x in cfg["bodies"] if x["id"] == "signal_pool")
    child = sp["children"][0]
    child.setdefault("ui", {})["bad"] = True
    child["fn"] = ""  # 嵌套子体不稳定：必须被递归稳定性门拦截并进入 MetaBody 拒绝
    bad = unstable_bodies(cfg)
    assert any(x["id"] == child["id"] for x in bad)
    from v2.meta.meta_body import MetaBody
    from v2.meta.config_loader import declared_streams
    meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg))
    state, _ = meta.fn(None, {"kind": "ConfigChange", "payload": cfg}, None)
    assert state["管线状态"]["valid"] is False
    assert any(p.get("rule") == "V25" and p.get("where") == child["id"] for p in state["管线状态"]["formation"]["problems"])
