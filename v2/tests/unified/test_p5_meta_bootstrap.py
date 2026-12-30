"""v8.0 B1–B4：种子核心 → L1 → L1' → S → 重配置 L1 自举闭环。"""
import copy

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
    assert l1p["derived_from"] == "L1" and l1p["state"] == l1["state"] and l1p["fn"] == l1["fn"]
    assert l1p["generator"]["revision"] > l1["generator"]["revision"]
    assert behavior_signature(l1) == behavior_signature(l1p)
    # N8：后继必须由 L1 当前活定义字段推导，种子 selfTemplate 不得携带静态 shell 副本
    self_tpl = l1["generator"]["selfTemplate"]
    assert "shell" not in self_tpl and self_tpl["source_fields"]
    deriv = l1p["derivation"]
    assert deriv["live_definition"] is True and deriv["parent_id"] == l1["id"]
    assert set(deriv["source_fields"]) >= {"contract", "state", "fn", "subscribe", "produce", "timer", "children", "ui", "modules"}
    from v2.meta.seed import _canonical_hash
    assert deriv["field_hashes"] == {f: _canonical_hash(l1[f]) for f in deriv["source_fields"]}
    assert deriv["derived_shell_hash"] == _canonical_hash({f: l1[f] for f in deriv["source_fields"]})
    # 修改 L1 当前活字段必须改变 L1' 对应字段与字段来源哈希（证明非静态模板复制）
    mut = copy.deepcopy(l1)
    mut["state"]["fields"]["live_probe"] = "string"
    mut["produce"] = list(mut["produce"]) + ["ProbeEvent"]
    mutp = generate_l1_prime(mut)
    assert mutp["state"] == mut["state"] and "ProbeEvent" in mutp["produce"]
    assert mutp["derivation"]["field_hashes"]["state"] != deriv["field_hashes"]["state"]
    assert mutp["derivation"]["derived_shell_hash"] != deriv["derived_shell_hash"]
    # 旧静态 shell 若被塞回 L1 必须拒绝，不能绕过活定义推导
    bad = copy.deepcopy(l1); bad["generator"]["selfTemplate"]["shell"] = {"fn": "meta.fn"}
    try:
        generate_l1_prime(bad)
        raise AssertionError("静态 shell 应被拒绝")
    except ValueError as exc:
        assert "静态 shell" in str(exc)
    # 自举链可继续从 L1' 活定义生成 L1''，版本与来源逐段递增
    l1pp = generate_l1_prime(l1p)
    assert l1pp["derivation"]["parent_generator_version"] == l1p["generator_version"]
    assert l1pp["generator"]["revision"] > l1p["generator"]["revision"]
    assert l1pp["derivation"]["field_hashes"] == {f: _canonical_hash(l1p[f]) for f in l1pp["derivation"]["source_fields"]}


def test_b3_l1_vs_l1_prime_behavior_equal_on_20_configs():
    l1 = generate_l1(); l1p = generate_l1_prime(l1)
    matrix = behavior_matrix(l1, l1p, count=20)
    assert matrix["count"] >= 20 and matrix["all_equal"] is True
    assert len({r["l1"] for r in matrix["rows"]}) >= 10  # 不同配置确实不同产物
    # 确定性
    assert generate_artifact(l1, {"bodies": []})["hash"] == generate_artifact(l1, {"bodies": []})["hash"]
    # B3 非恒真：产物哈希携带真实引擎执行摘要，并且依赖 L1 行为模板而非仅版本无关空壳
    cfg = {"streams": [{"name": "in", "schema": "Sample", "payloadSemantics": "snapshot"},
                       {"name": "out", "schema": "Out", "payloadSemantics": "snapshot"}],
           "bodies": [{"id": "v0", "fn": "operator.window_guard", "version": "1.0.0", "params": {"limit": 3},
                       "subscribe": [{"stream": "in", "backpressure": "block"}],
                       "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": "V0"}}]}
    base_art = generate_artifact(l1, cfg)
    assert base_art["execution"]["ok"] is True and base_art["execution"]["units"] == ["v0"]
    assert base_art["execution"]["runtime_state_hash"]["v0"]
    mutated = copy.deepcopy(l1); mutated["generator"]["bodyTemplate"]["version"] = "9.9.9"
    mut_art = generate_artifact(mutated, cfg)
    assert mut_art["execution"]["ok"] is True and mut_art["hash"] != base_art["hash"]
    # N8：事件投影绑定 meta_def，修改 fn/subscribe/produce 必须改变投影与产物哈希
    proj = base_art["artifact"]["projection"]
    assert proj["execution_engine"] == "v2.core.interpreter.execute" and proj["program_hash"]
    assert proj["state_after"] == {"frame_no": 1, "index_count": 1, "accepted": 1}
    assert proj["meta_id"] == l1["id"] and proj["meta_fn"] == l1["fn"]
    assert proj["behavior_signature"] == behavior_signature(l1)
    assert proj["accepted_kinds"] == ["ConfigChanged"]
    assert proj["emitted_kinds"] == ["RenderFrameEvent", "BodyGenerationEvent"]
    assert all(e["payload"]["meta_projection"]["behavior_signature"] == behavior_signature(l1)
               for e in base_art["artifact"]["events"])
    mut_fn = copy.deepcopy(l1); mut_fn["fn"] = "meta.fn.alt"
    fn_art = generate_artifact(mut_fn, cfg)
    assert fn_art["artifact"]["projection"]["meta_fn"] == "meta.fn.alt"
    assert fn_art["hash"] != base_art["hash"]
    mut_prod = copy.deepcopy(l1); mut_prod["produce"] = ["RenderFrameEvent"]
    prod_art = generate_artifact(mut_prod, cfg)
    assert prod_art["artifact"]["projection"]["emitted_kinds"] == ["RenderFrameEvent"]
    assert prod_art["hash"] != base_art["hash"]
    # L1 当前 state 字段改动必须同时影响 L1 与 L1' 的真实投影程序参数/产物哈希
    mut_state = copy.deepcopy(l1); mut_state["state"]["fields"]["live_probe"] = "string"
    mut_state_p = generate_l1_prime(mut_state)
    assert generate_artifact(mut_state, cfg)["hash"] == generate_artifact(mut_state_p, cfg)["hash"]
    assert generate_artifact(mut_state, cfg)["hash"] != base_art["hash"]
    assert generate_artifact(mut_state, cfg)["artifact"]["projection"]["params_hash"] != proj["params_hash"]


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
