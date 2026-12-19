"""T2-8 口径「元统一体产物 vs 再生成」：字节比对器与分辨力自检。"""
from __future__ import annotations

from v2.tools import t28_compare


def test_all_artifacts_byte_identical_to_regeneration():
    report = t28_compare.compare()
    assert report["total"] == 14
    assert report["identical"] == 14, [r for r in report["rows"] if not r["byte_identical"]]
    assert report["reference_identical"] == 14, [r for r in report["rows"] if not r["reference_identical"]]
    assert all(r["hash_self_consistent"] for r in report["rows"])


def test_handwritten_reference_encoder_has_resolution():
    config = t28_compare.load_config(t28_compare.CONFIG_DIR)
    ref = t28_compare.reference_encode(t28_compare.CONFIG_DIR)
    assert len(ref) == 14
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
