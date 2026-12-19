"""L1 黑盒真实浏览器端到端：Chromium 打开终端，配置工作台编辑→校验→测试→生成应用→发布→引擎消费。"""
from __future__ import annotations
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]


def test_real_chromium_workbench_end_to_end():
    from v2.tools import ui_e2e_browser
    rc = ui_e2e_browser.main()
    assert rc == 0
    ev = json.loads((ROOT / "v2/evidence/ui-e2e-r18/ui-e2e-evidence.json").read_text(encoding="utf-8"))
    assert ev["all_ok"] is True and ev["engine_errors"] == []
    by = {s["step"]: s for s in ev["steps"]}
    for name in ("01_page_load_canvas", "02_open_workbench", "03_form_to_json", "04_validate", "05_test",
                 "06_apply_generate", "07_publish", "08_audit_timeline", "10_engine_consumes_new_body",
                 "11_collab_comment", "12_expr_eval", "13_dsl_export", "14_command_palette_search",
                 "15_command_palette_locate", "16_layout_add_layer", "17_refactor_record", "18_ai_propose_and_reject",
                 "27_h4_module_dependency_impact_confirm", "28_h5_state_schema_wizard", "29_h6_edge_and_stream_contract_draft",
                 "30_h8_context_dblclick_refactor_reason", "31_h10_test_layers_and_failure_details", "32_wb5_free_definition_validate",
                 "33_wb14_migration_version_validate", "34_h12_review_same_screen_diff_risk_tests", "35_h1_h14_rollback_regenerate_audit",
                 "36_h15_audit_filter_jump", "37_h16_collab_task_changeset_lock", "38_h23_same_card_grammar_all_modes",
                 "39_h2_h25_ui_entries_compile_views_engine_unchanged", "40_h3_all_config_via_forms",
                 "41_h18_search_all_object_types_and_commands", "42_h9_failed_sample_autofix",
                 "43_h17_ai_adopt_definition_api_reject_zero_change"):
        assert by[name]["ok"] is True, by[name]
    assert len(ev["steps"]) >= 45
    assert len(ev["screenshots"]) >= 4
    for rel in ev["screenshots"]:
        p = ROOT / rel
        assert p.exists() and p.stat().st_size > 10000, rel
