"""T2-8 口径「元统一体产物 vs 再生成」：字节比对器与分辨力自检。"""
from __future__ import annotations

from v2.tools import t28_compare


def test_all_artifacts_byte_identical_to_regeneration():
    report = t28_compare.compare()
    assert report["total"] == 17
    assert report["identical"] == 17, [r for r in report["rows"] if not r["byte_identical"]]
    assert report["reference_identical"] == 17, [r for r in report["rows"] if not r["reference_identical"]]
    assert all(r["hash_self_consistent"] for r in report["rows"])


def test_handwritten_reference_encoder_has_resolution():
    config = t28_compare.load_config(t28_compare.CONFIG_DIR)
    ref = t28_compare.reference_encode(t28_compare.CONFIG_DIR)
    assert len(ref) == 17
    assert all(not ref[b["id"]].startswith(b"// TAMPERED") for b in config["bodies"])
    mutated = bytearray(ref["tick_source"])
    mutated[100] ^= 1
    assert t28_compare.first_diff(bytes(mutated), ref["tick_source"]) is not None


def test_comparator_detects_six_mutation_cases():
    sample = (t28_compare.ART_DIR / "materializer.generated.txt").read_bytes()
    muts = t28_compare.mutation_resolution(sample)
    assert len(muts) == 6
    assert all(muts.values()), muts


def test_first_diff_reports_first_byte_offset():
    assert t28_compare.first_diff(b"abc", b"abc") is None
    d = t28_compare.first_diff(b"abc", b"abX")
    assert d and d["offset"] == 2


def test_handwritten_legacy_vs_generated_behavior_equivalence():
    """T2-8 行为等价：手写基线（operators.py baseline 函数）vs 生成实现，逐事件 state/outputs 比对。"""
    from v2.tools import t28_behavior_compare
    res = t28_behavior_compare.compare()
    # R100-09：test.runner（服务体）同名旧兼容 factory 条目已删除，行为等价对照仅覆盖仍有手写基线的 12 体。
    assert res["total"] == 12
    assert res["matched"] == 12, [r["id"] for r in res["rows"] if not r["matched"]]
    assert res["all_equivalent"] is True
    assert all(r["events_compared"] >= 12 for r in res["rows"])
    # 唯一规范化项有明确记录（生成体多带 schema 声明的 last:null），不是静默忽略
    notes = {r["id"]: r.get("normalized_state_notes") for r in res["rows"] if r.get("normalized_state_notes")}
    assert notes == {"factor_calc": ["generated-only null field: last"]}, notes


def test_t28_behavior_discrimination_and_spec_oracle():
    """R16 补强：行为比对器变异分辨力负向自检 + 独立 SMA 规范 oracle 校验基线/生成体。"""
    from v2.tools import t28_behavior_compare
    st = t28_behavior_compare.discrimination_self_test()
    assert st["all_ok"] is True and st["detected_mutations"] == st["mutation_total"] == 5, st
    res = t28_behavior_compare.compare()
    assert res["discrimination_self_test"]["all_ok"] is True
    assert res["spec_oracle_ok"] is True and res["spec_oracle_rows"] >= 1
    fc = next(r for r in res["rows"] if r["id"] == "factor_calc")
    assert fc["spec_oracle"]["generated_matched"] and fc["spec_oracle"]["legacy_matched"]
    assert abs(fc["spec_oracle"]["oracle_last"]["ma"] - 101.5) < 1e-9
