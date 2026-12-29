"""v8.0 B1–B4：种子核心 → L1 → L1' → S → 重配置 L1 自举闭环。"""
from v2.meta.seed import (behavior_matrix, behavior_signature, bootstrap_report, derive_config_schema,
                          generate_artifact, generate_l1, generate_l1_prime, load_seed,
                          reconfigure_with_schema, seed_line_count, validate_with_schema)


def test_seed_core_under_800_lines_generates_l1_and_l1_prime():
    seed = load_seed()
    assert seed["version"] == "L0"
    assert seed_line_count() <= 800
    l1 = generate_l1()
    assert l1["id"] == "meta" and l1["role"] == "生成角色"
    for field in ("id", "role", "version", "state", "fn", "subscribe", "produce", "timer", "children", "ui", "modules"):
        assert field in l1
    assert l1["generator_version"] == "1.0.0"
    l1p = generate_l1_prime(l1)
    assert l1p["generator_version"] != l1["generator_version"]
    assert l1p["id"] == l1["id"] and len(l1p["modules"]) == 11
    assert behavior_signature(l1) == behavior_signature(l1p)


def test_b3_l1_vs_l1_prime_behavior_equal_on_20_configs():
    l1 = generate_l1(); l1p = generate_l1_prime(l1)
    matrix = behavior_matrix(l1, l1p, count=20)
    assert matrix["count"] >= 20 and matrix["all_equal"] is True
    assert len({r["l1"] for r in matrix["rows"]}) >= 10  # 不同配置确实不同产物
    # 确定性
    assert generate_artifact(l1, {"bodies": []})["hash"] == generate_artifact(l1, {"bodies": []})["hash"]


def test_b4_schema_self_describes_l1_validates_reconfig_and_reports_layers():
    l1 = generate_l1()
    schema = derive_config_schema(l1)
    assert schema["source"] == "L1" and schema["module_keys"] and len(schema["module_keys"]) == 11
    assert validate_with_schema(schema, l1) == []
    bad = dict(l1); bad.pop("ui")
    assert any("ui" in e for e in validate_with_schema(schema, bad))
    bad2 = dict(l1); bad2["modules"] = dict(l1["modules"]); bad2["modules"].pop("ui")
    assert any("modules" in e for e in validate_with_schema(schema, bad2))
    re_def = reconfigure_with_schema(schema, l1)
    assert behavior_matrix(l1, re_def, count=20)["all_equal"] is True
    with_ui_policy = reconfigure_with_schema(schema, l1, {"fn_policy": "pure"})
    assert with_ui_policy["fn_policy"] == "pure"
    rep = bootstrap_report()
    assert rep["ok"] is True, rep
    assert rep["seed_within_800"] is True
    assert all(rep["B1"]["ok"] and rep["B2"]["ok"] and rep["B3"]["ok"] and rep["B4"]["ok"]
               for _ in [0])
    assert all(rep["layers"][k] for k in ("C1", "C2", "C3", "C4"))
