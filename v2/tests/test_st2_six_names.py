"""ST2 指定六体命名落地 + 元统一体 diff=0（新增配置不触及 meta/）。

ST2 原文（docs/deepseek_txt_20261211_dccfef.txt L157–163）：指定 6 个统一体
`tick_source`、`factor_calc`、`signal_pool`、`delay_feedback`、`materializer`、`dashboard_view`。
本轮将 `src.bars` 重命名为 `tick_source`、`calc.ma20` 重命名为 `factor_calc`（配置、装配、
测试、产物同步），其余 4 体原本精确同名。

「元统一体 diff=0」的可复核判据：加载配置、装配、生成产物、跑引擎这一整条链
**不写 v2/meta/ 下任何文件**（前后逐文件 sha256 相同）。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from conftest import CONFIG_DIR
from v2 import pipeline
from v2.meta.assemble import assemble
from v2.meta.config_loader import declared_streams, load_config
from v2.meta.resolver import Resolver
from v2.resources.loader import ResourceLoader
from v2.runtime.spawn import spawn

ST2_SIX = ("tick_source", "factor_calc", "signal_pool", "delay_feedback", "materializer", "dashboard_view")
META_DIR = Path(__file__).resolve().parents[1] / "meta"


def _meta_hashes() -> dict[str, str]:
    return {
        p.relative_to(META_DIR).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(META_DIR.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def test_st2_six_names_all_present_in_config():
    ids = {b["id"] for b in load_config(CONFIG_DIR)["bodies"]}
    missing = [name for name in ST2_SIX if name not in ids]
    assert missing == [], missing
    assert len(ids) == 14


def test_st2_six_pass_formation_and_body_form():
    config = load_config(CONFIG_DIR)
    result = pipeline.check(config, declared_streams(config), use_current_time=True)
    assert result["ok"], result["formation"]["problems"] + result["body_form_problems"]
    forms = result["formation"]["forms"]
    for name in ST2_SIX:
        assert name in forms and forms[name].startswith("F"), (name, forms.get(name))


def test_meta_diff_zero_when_loading_assembling_generating_all_bodies(tmp_path):
    before = _meta_hashes()
    assert before, "meta 目录为空，判据落空"
    config = load_config(CONFIG_DIR)
    runtime = spawn(clock=lambda: 0.0)
    loader = ResourceLoader({"meta": runtime["meta"], "terminal": runtime["terminal"]})
    loader.bind_params({b["fn"]: dict(b.get("params") or {}) for b in config["bodies"] if b.get("fn")})
    resolver = Resolver(loader)
    definitions = {b["id"]: assemble(b, resolver) for b in config["bodies"]}
    generated = pipeline.generate(config, definitions, tmp_path)
    assert len(generated) == 14
    after = _meta_hashes()
    assert after == before, [k for k in sorted(set(before) | set(after)) if before.get(k) != after.get(k)]
    # 证据留档：写入测试临时目录（不污染仓库）
    (tmp_path / "meta_diff_zero.json").write_text(
        json.dumps({"before": before, "after": after, "diff": 0}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
