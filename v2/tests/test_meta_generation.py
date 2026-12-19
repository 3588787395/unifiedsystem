"""ST2「6 统一体全部由元统一体生成」：产物字节必须由 meta.self 运行时渲染，
pipeline 只负责落盘，不得再持有 generator 头字面量或产物编码规则。"""
from __future__ import annotations

from conftest import CONFIG_DIR
from v2 import pipeline
from v2.meta.assemble import assemble
from v2.meta.config_loader import load_config
from v2.meta.meta_body import MetaBody
from v2.runtime.spawn import spawn


def test_pipeline_no_longer_formats_artifact_header():
    source = (CONFIG_DIR.parent / "pipeline.py").read_text(encoding="utf-8")
    assert "generator: meta.self" not in source
    assert 'HEADER = "GENERATED - DO NOT EDIT"' not in source
    assert "artifact_payload" not in source


def test_generator_identity_comes_from_meta_self_instance(tmp_path):
    config = load_config(CONFIG_DIR)
    runtime = spawn(clock=lambda: 0.0)
    definitions = {b["id"]: assemble(b, runtime["meta"].resolver) for b in config["bodies"]}
    meta = MetaBody(resolver=runtime["meta"].resolver, declared_streams=runtime["meta"].declared_streams)
    meta.version = "9.9.9"
    emitted = pipeline.generate(config, definitions, tmp_path, meta=meta)["tick_source"]
    text = (tmp_path / "tick_source.generated.txt").read_text(encoding="utf-8")
    assert "// generator: meta.self v9.9.9" in text
    assert emitted["hash"] in text


def test_meta_self_config_change_emits_all_artifact_bytes():
    config = load_config(CONFIG_DIR)
    runtime = spawn(clock=lambda: 0.0)
    meta = runtime["meta"]
    definitions = {b["id"]: assemble(b, meta.resolver) for b in config["bodies"]}
    state, out = meta.fn(None, {"kind": "ConfigChange", "payload": config, "seq": 1, "ts": 0.0}, runtime["engine"])
    assert state["管线状态"]["artifacts"]
    event = next(item for item in out if item.get("kind") == "BodiesGenerated")
    rows = event["payload"]["generated"]
    assert len(rows) == 15
    for row in rows:
        bid = row["id"]
        rendered = meta.render_artifact(next(b for b in config["bodies"] if b["id"] == bid), definitions[bid])
        assert row["artifact"] == rendered["source"]
        assert row["hash"] == rendered["hash"]
        assert {"definition", "children", "source"} <= set(row)
        on_disk = (CONFIG_DIR.parent / "artifacts" / f"{bid}.generated.txt").read_text(encoding="utf-8")
        assert on_disk == rendered["content"]
