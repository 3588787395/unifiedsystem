"""NC-07 测试五层分层报告工具：L1 黑盒 / L2 镜像 / L3 注入 / L4 白盒 / L5 时间旅行。

每个测试文件至少归入一层；报告落盘 v2/evidence/test-layers/{report.json,report.md}，
同时生成先测后开发留档（测试文件 sha256 + mtime_ns，供与实现文件时间戳比对）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
OUT = ROOT / "evidence/test-layers"

LAYER_RULES: dict[str, dict[str, Any]] = {
    "L1": {"name": "黑盒", "files": ["test_pipeline_e2e.py", "test_stage1_vertical.py", "test_stage2_delete.py",
                                     "test_pure_config_workbench.py", "test_gate_operator_layer.py", "test_gate_switch_viz.py", "test_ui_e2e_browser.py", "test_h2_cli_exhaustive.py", "test_p2e_numeric_golden.py", "test_external_ref_bundle.py", "test_independence_policy.py", "test_r33_delivery_packets.py"]},
    "L2": {"name": "镜像", "files": ["test_t28_bytes.py", "test_meta_generation.py", "test_compile_elimination.py"]},
    "L3": {"name": "注入", "files": ["test_formation_block.py", "test_env_rules.py", "test_body_form.py",
                                     "test_anomaly_rules.py", "test_backpressure_s9.py", "test_module_switch.py", "test_r34_self_hardening.py", "test_life_gate.py", "test_bodies.py", "test_stress_stability.py", "test_stream_topology.py", "test_behavior_param_closure.py", "test_stream_name_safety.py", "test_workbench_engine_test_body.py", "test_r49_strict_audit_fixes.py", "test_r50_audit_fixes.py", "test_r51_audit_fixes.py", "test_r52_audit_fixes.py", "test_r53_audit_fixes.py", "test_r54_audit_fixes.py", "test_r55_audit_fixes.py", "test_r56_audit_fixes.py", "test_r57_audit_fixes.py", "test_r58_audit_fixes.py", "test_r59_audit_fixes.py", "test_r60_audit_fixes.py", "test_r61_effect_review.py", "test_state_machine.py", "test_port_linter.py", "test_viz_template_check.py"]},
    "L4": {"name": "白盒", "files": ["test_engine.py", "test_stage2_fullspace.py", "test_stage2_delay_feedback.py",
                                     "test_signal_pool.py", "test_materializer.py", "test_dashboard_view.py",
                                     "test_protocol_visual.py", "test_ui_visualization.py", "test_ui_interaction_completeness.py", "test_r94_design_ui_gaps.py", "test_terminal_contract.py",
                                     "test_st2_six_names.py", "test_governance.py", "test_lock_rework.py",
                                     "test_lock_outside_files.py", "test_lock_trust_root.py", "test_resource_protocol.py",
                                     "test_k5_soft_warning.py", "test_constraint_table_count.py", "test_layers_report.py", "test_evolution_lifecycle.py", "test_designer_api.py", "test_stage3_stage4_growth.py", "test_r9_ui_backend.py", "test_boundary_visual_sync.py", "test_unittest_protocol_bridge.py", "test_audit_concurrency_persistence.py", "test_h_wb_backend_depth.py", "test_stage3_live_and_stage4_independent.py", "test_determinism_strong_assertions.py", "test_r16_strict_gaps.py", "test_constraint_static_r18.py", "test_progress_board_r19.py", "test_r20_governance_gates.py", "test_r21_remaining_static.py", "test_r22_role_bodies.py", "test_r23_t1_test_body.py", "test_r24_static_gates.py", "test_r95_design_canvas_gaps.py", "test_r96_control_and_history.py", "test_r97_hot_update_and_timer.py", "test_r98_meta_control_event.py", "test_r99_h9_live_validation.py", "test_r100_protocol_properties.py", "test_r101_property_provider.py", "test_r102_role_derived.py", "test_r102_stability_gate.py", "test_r103_bond_gate.py", "test_r104_validate_chemistry.py", "test_r105_valence_ports.py", "test_r106_nested_state_properties.py", "test_r107_artifact_hash.py", "test_r108_generation_targets.py", "test_r109_target_preview_hash.py", "test_r110_target_hash_compare.py", "test_r111_host_scheduler.py", "test_r112_generation_all_targets.py", "test_r113_life_resilience.py", "test_r114_six_slot_contract.py", "test_r114_features_and_governance.py", "test_living_system.py", "test_trading_life_system.py"]},
    "L5": {"name": "时间旅行", "files": ["test_materializer.py", "test_stage2_delay_feedback.py", "test_pipeline_e2e.py"]},
}


def _file_sig(path: Path) -> dict[str, Any]:
    stat = path.stat()
    return {"file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "mtime_ns": stat.st_mtime_ns, "bytes": stat.st_size,
            "case_count": sum(1 for line in path.read_text(encoding="utf-8", errors="ignore").splitlines()
                              if line.lstrip().startswith("def test_"))}


def build_report(tests_dir: Path = TESTS) -> dict[str, Any]:
    existing = {p.name for p in tests_dir.glob("test_*.py")}
    layers: dict[str, Any] = {}
    assigned: set[str] = set()
    for layer, meta in LAYER_RULES.items():
        rows = [_file_sig(tests_dir / f) for f in meta["files"] if f in existing]
        assigned.update(r["file"] for r in rows)
        layers[layer] = {"name": meta["name"], "files": rows, "cases": sum(r["case_count"] for r in rows)}
    unclassified = sorted(existing - assigned)
    all_rows = [_file_sig(tests_dir / f) for f in sorted(existing)]
    return {
        "ok": all(layers[l]["files"] for l in ("L1", "L2", "L3", "L4", "L5")) and not unclassified,
        "layers": layers,
        "unclassified": unclassified,
        "all_tests": all_rows,
        "test_first": {
            "rule": "先测后开发：每个需求/缺陷先落地测试文件并记录 sha256 + mtime_ns，再修改实现；提交前用本清单复核测试 mtime <= 实现 mtime。",
            "entries": [{"test": r["file"], "sha256": r["sha256"], "mtime_ns": r["mtime_ns"]} for r in all_rows],
        },
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = ["# 测试五层分层报告（NC-07 / 先测后开发留档）", "",
             f"- ok: `{report['ok']}`", f"- unclassified: `{report['unclassified']}`", ""]
    for layer, row in report["layers"].items():
        lines += [f"## {layer} {row['name']}（{len(row['files'])} 文件 / {row['cases']} 用例）", ""]
        lines += [f"- `{r['file']}` — {r['case_count']} 用例，sha256 `{r['sha256'][:16]}…`，mtime_ns `{r['mtime_ns']}`"
                  for r in row["files"]] + [""]
    lines += ["## 先测后开发规则", "", report["test_first"]["rule"], ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="写入 v2/evidence/test-layers/")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    report = build_report()
    if args.write:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (OUT / "report.md").write_text(render_markdown(report), encoding="utf-8")
        (OUT / "test-first.json").write_text(json.dumps(report["test_first"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps({"ok": report["ok"], "layers": {k: len(v["files"]) for k, v in report["layers"].items()},
                          "unclassified": report["unclassified"]}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
