#!/usr/bin/env python3
"""G5 纯配置可延伸门禁探针（2026-12-28 现行流程刷新，对齐 spec §13.2 六条）。

相对 R8 旧探针修复：
  - 发布必须走「候选 put_body → 发布向导 publish_body(审批/门禁) → hot_sync 生效」，
    旧脚本直接 put_body→hot_sync 拿到的是 KeyError（候选未发布不进入活动配置）；
  - 删除同样走 delete_body → publish_body → hot_sync；
  - 「六件事」逐项真实运行：生成产物、重生成逐字节一致、定义测试、真实数据流、
    真实快照/恢复（engine.snapshot/restore）、删除后其余业务体继续运行；
  - 只读生产源码/配置/产物；所有写入仅在临时副本中完成；不改冻结主配置、不新增手写核心。
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from v2 import pipeline
from v2.meta.assemble import assemble
from v2.meta.config_loader import declared_streams, load_config
from v2.meta.meta_body import MetaBody
from v2.resources.loader import ResourceLoader
from v2.runtime.spawn import spawn
from v2.workbench import Workbench, hot_sync

APPROVALS = ["human:reviewer-a", "human:reviewer-b"]  # 仅临时副本内的测试夹具审批，不影响仓库/阶段2锁


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tree_hashes() -> dict[str, str]:
    out = {}
    for sub in ("engine", "meta", "core", "seal"):
        for p in sorted((ROOT / "v2" / sub).glob("*.py")):
            out[p.relative_to(ROOT).as_posix()] = sha(p)
    return out


def collect_g2_ui(root: Path | None = None) -> dict:
    """G2 界面闭环检查：按 R59 三层物理拆分后的活动路径静态核对（不启动服务、不写文件）。"""
    base = Path(root) if root is not None else ROOT
    static_root = base / "v2/terminal/static"
    idx = (static_root / "design_workbench/index.html").read_text(encoding="utf-8")
    js = (static_root / "design_workbench/workbench.js").read_text(encoding="utf-8")
    srv = (base / "v2/terminal/server.py").read_text(encoding="utf-8")
    js_files = sorted(static_root.rglob("*.js"))
    all_static = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in js_files)
    ui_calls = sorted(set(__import__("re").findall(r"/api/workbench/[a-z]+", all_static)))
    server_routes = sorted(set(__import__("re").findall(r"/api/workbench/[a-z]+", srv)))
    return {
        "button": 'id="btn-workbench"' in idx, "overlay": 'id="wb-overlay"' in idx,
        "ui_calls": ui_calls,
        "server_routes": server_routes,
        "js_files_scanned": sorted(p.relative_to(base).as_posix() for p in js_files),
        "entry_html": "v2/terminal/static/design_workbench/index.html",
        "entry_workbench_js": "v2/terminal/static/design_workbench/workbench.js",
        "browser_e2e_covered_in_repo_tests": sorted(p.name for p in (base / "v2/tests").glob("test_*workbench*.py")),
        "frontend_tests_present": any("e2e" in p.name or "workbench" in p.name for p in (base / "v2/tests").glob("test_*.py")),
        "ui_api_route_parity": set(ui_calls) <= set(server_routes),
    }


def main() -> int:
    out: dict = {}
    before = tree_hashes()
    # ---- G1 CLI 可写 ----
    cli_src = (ROOT / "v2/cli.py").read_text(encoding="utf-8")
    cli_list = json.loads(subprocess.check_output([sys.executable, str(ROOT / "v2/cli.py"), "config-list"], cwd=str(ROOT), text=True))
    out["g1_cli"] = {
        "commands": {c: (c in cli_src) for c in ("config-list", "config-put", "config-delete", "config-test", "config-apply")},
        "config_list_ok": bool(cli_list.get("ok", True)), "pure_config_ready": cli_list.get("pure_config_ready"),
    }
    out["g2_ui"] = collect_g2_ui()
    # ---- G3 生成可执行代码 ----
    arts = sorted((ROOT / "v2/artifacts").glob("*.generated.py"))
    compile_ok, header_ok, fn_ok = 0, 0, 0
    rows = {}
    for p in arts:
        s = p.read_text(encoding="utf-8")
        try:
            compile(s, str(p), "exec"); compile_ok += 1
        except SyntaxError:
            pass
        if s.startswith("# GENERATED - DO NOT EDIT") and "# hash: sha256:" in s: header_ok += 1
        if "def build(" in s and "def fn(" in s: fn_ok += 1
        rows[p.name.replace(".generated.py", "")] = {"source": "legacy_factory_wrapper" if "from v2.resources.operators import factory" in s else "generated_standalone"}
    cfg = load_config(ROOT / "v2/config")
    business_ids = [b["id"] for b in cfg["bodies"] if b["id"] not in ("meta.self", "term.display")]
    standalone = [bid for bid in business_ids if rows.get(bid, {}).get("source") == "generated_standalone"]
    legacy = [bid for bid in business_ids if rows.get(bid, {}).get("source") == "legacy_factory_wrapper"]
    out["g3_generated"] = {
        "py_artifacts": len(arts), "compile_ok": compile_ok, "header_hash_ok": header_ok,
        "has_build_and_fn": fn_ok, "standalone_has_fn": sum(1 for bid in standalone if "def fn(" in (ROOT / "v2/artifacts" / f"{bid}.generated.py").read_text(encoding="utf-8")),
        "txt_descriptor_count": len(list((ROOT / "v2/artifacts").glob("*.generated.txt"))),
        "per_body_source": rows,
    }
    # ---- G4 运行期加载生成产物 + 覆盖率 + 实际模块 + 哈希校验 ----
    rt = spawn(clock=lambda: 1.0)
    loader = rt["loader"]
    runtime_rows = {}
    for bid in business_ids:
        body_obj = rt["engine"].bodies.get(bid)
        fn_ref = next((b.get("fn") for b in cfg["bodies"] if b["id"] == bid), None)
        impl = loader.lookup(fn_ref) if fn_ref else None
        runtime_rows[bid] = {
            "fn_ref": fn_ref, "callable": callable(impl),
            "impl_module": getattr(impl, "__module__", ""), "impl_qualname": getattr(impl, "__qualname__", ""),
            "loaded_from_generated_module": "v2gen_" in (getattr(impl, "__module__", "") or ""),
            "engine_body_present": body_obj is not None,
        }
    tamper_rejected = False
    tmp_t = Path(tempfile.mkdtemp(prefix="g5-tamper-"))
    try:
        shutil.copytree(ROOT / "v2/artifacts", tmp_t / "artifacts")
        tp = tmp_t / "artifacts/factor_calc.generated.py"
        txt = tp.read_text(encoding="utf-8")
        marker = "# hash: sha256:"
        head, rec = txt.rsplit(marker, 1)
        tp.write_text(head.replace("window_n = int", "window_n = int ") + marker + rec, encoding="utf-8")
        bad_loader = ResourceLoader({"meta": rt["meta"], "terminal": rt["terminal"]}, artifacts_dir=tmp_t / "artifacts")
        try:
            bad_loader.lookup("sdk.factor.ma20")
        except KeyError:
            tamper_rejected = True
    finally:
        shutil.rmtree(tmp_t, ignore_errors=True)
    # R100-09/ARCH-03：三服务体的同名旧兼容 factory 条目已删除；缺生成物时 loader 必须拒绝而非回落
    from v2.resources import operators as _ops
    service_refs = ("sdk.workbench.designer", "sdk.workbench.registry", "sdk.test.runner")
    service_factory_removed = all(ref not in _ops.RESOURCE_SCHEMAS for ref in service_refs)
    for ref in service_refs:
        try:
            _ops.factory(ref, {})
        except KeyError:
            pass
        else:
            service_factory_removed = False
    loader_fallback_removed = True
    tmp_nf = Path(tempfile.mkdtemp(prefix="g5-nofb-"))
    try:
        empty_loader = ResourceLoader({"meta": rt["meta"], "terminal": rt["terminal"]}, artifacts_dir=tmp_nf)
        by_id = {b["id"]: b for b in cfg["bodies"]}
        for bid in ("workbench.designer", "workbench.registry", "test.runner"):
            body = by_id[bid]
            try:
                empty_loader.lookup_body(body)
            except KeyError:
                pass
            else:
                loader_fallback_removed = False
            try:
                empty_loader.lookup(body["fn"])
            except KeyError:
                pass
            else:
                loader_fallback_removed = False
    finally:
        shutil.rmtree(tmp_nf, ignore_errors=True)
    out["g4_runtime"] = {
        "business_total": len(business_ids), "standalone_count": len(standalone), "standalone": standalone,
        "legacy_fallback_count": len(legacy), "legacy_fallback": legacy,
        "generation_coverage": f"{len(standalone)}/{len(business_ids)}",
        "all_business_depend_on_handwritten": len(standalone) == 0,
        "runtime_actual": runtime_rows,
        "generated_hash_tamper_rejected": tamper_rejected,
        "operators_schemas_count": len(__import__("v2.resources.operators", fromlist=["RESOURCE_SCHEMAS"]).RESOURCE_SCHEMAS),
        "service_factory_fallback_removed": service_factory_removed,
        "loader_factory_fallback_removed_for_services": loader_fallback_removed,
        "operators_lines": len((ROOT / "v2/resources/operators.py").read_text(encoding="utf-8").splitlines()),
    }
    # ---- G5 纯配置新增算子端到端六件事（现行发布流程）----
    tmp = Path(tempfile.mkdtemp(prefix="g5-probe-"))
    try:
        cfg_dir, art_dir = tmp / "config", tmp / "artifacts"
        shutil.copytree(ROOT / "v2/config", cfg_dir); shutil.copytree(ROOT / "v2/artifacts", art_dir)
        wb = Workbench(cfg_dir, art_dir)
        template = wb.templates()["rolling_indicator"]
        body, stream = template["body"], template["stream"]
        val = wb.validate_payload({"body": body, "streams": [stream]})
        test = wb.test_body(body, streams=[stream])
        runtime = spawn(clock=lambda: 1.0, config_dir=cfg_dir, artifacts_dir=art_dir)
        put = wb.put_body({"body": body, "streams": [stream], "test": True})
        # 未发布前候选隔离：活动产物不存在、热同步不会静默应用到活动配置
        staged_absent = not (art_dir / "probe.rsi14.generated.py").exists()
        pre_publish_hot = hot_sync(runtime)
        staged_hidden = "probe.rsi14" not in runtime["engine"].bodies and "probe.rsi14" not in pre_publish_hot.get("changed", [])
        pub = wb.publish_body("probe.rsi14", approvals=APPROVALS, release_notes="g5 probe publish")
        hot = hot_sync(runtime)
        for i in range(20):
            runtime["engine"].publish("market.bars", runtime["engine"]._envelope("Event", "BarEvent", "tick_source", {"symbol": "X", "seq": i, "price": 100 + i}, 1.0))
        runtime["engine"].deliver()
        produced = [d["stream"] for d in runtime["engine"].deliveries if d["from"] == "probe.rsi14"]
        pstate = runtime["engine"].bodies["probe.rsi14"].state
        snapshot = runtime["engine"].snapshot()
        snap_restored = runtime["engine"].restore()
        pstate_restored = json.loads(json.dumps(runtime["engine"].bodies["probe.rsi14"].state))
        # 推进更多真实数据再恢复，验证快照恢复后回到 20 条
        for i in range(20, 25):
            runtime["engine"].publish("market.bars", runtime["engine"]._envelope("Event", "BarEvent", "tick_source", {"symbol": "X", "seq": i, "price": 100 + i}, 1.0))
        runtime["engine"].deliver()
        count_after_more = runtime["engine"].bodies["probe.rsi14"].state.get("count")
        runtime["engine"].restore()
        count_after_restore = runtime["engine"].bodies["probe.rsi14"].state.get("count")
        runtime["engine"].publish("meta.config.changes", runtime["engine"]._envelope("Command", "ConfigChange", "meta.self", runtime["config"], 1.0))
        for _ in range(6):
            runtime["engine"].tick(); runtime["engine"].deliver()
        prims = [(op.get("primitive") or {}).get("id") or op.get("id") for frame in runtime["sink"].frames for op in frame.get("ops", [])]
        generated_py = art_dir / "probe.rsi14.generated.py"
        artifact_existed_before_delete = generated_py.exists()
        probe_in_engine_before_delete = "probe.rsi14" in runtime["engine"].bodies
        state_snapshot = json.loads(json.dumps(pstate))
        # 删除它别的还能跑：delete_body → publish_body → hot_sync，其他体仍能继续消费真实数据
        del_res = wb.delete_body("probe.rsi14")
        del_pub = wb.publish_body("probe.rsi14", approvals=APPROVALS, release_notes="g5 probe delete")
        hot_del = hot_sync(runtime)
        before_other = runtime["engine"].bodies["factor_calc"].state.get("count") if "factor_calc" in runtime["engine"].bodies else None
        for i in range(25, 30):
            runtime["engine"].publish("market.bars", runtime["engine"]._envelope("Event", "BarEvent", "tick_source", {"symbol": "X", "seq": i, "price": 100 + i}, 1.0))
        runtime["engine"].deliver()
        after_other = runtime["engine"].bodies["factor_calc"].state.get("count") if "factor_calc" in runtime["engine"].bodies else None
        others_run = ("probe.rsi14" not in runtime["engine"].bodies and "factor_calc" in runtime["engine"].bodies
                      and after_other is not None and (before_other is None or after_other >= before_other))
        # 重生成逐字节一致
        cfg_obj = load_config(cfg_dir); meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg_obj))
        defs = {b["id"]: assemble(b, None) for b in cfg_obj["bodies"]}
        a1, a2 = tmp / "r1", tmp / "r2"
        pipeline.generate(cfg_obj, defs, a1, meta=meta); pipeline.generate(cfg_obj, defs, a2, meta=meta)
        regen_ok = all(p.read_bytes() == (a2 / p.name).read_bytes() for p in a1.iterdir())
        six_5_ok = (isinstance(snapshot, list) and len(snapshot) > 0 and bool(snap_restored)
                    and pstate_restored == json.loads(json.dumps(pstate)) and count_after_more == 25 and count_after_restore == 20)
        out["g5_pure_config_e2e"] = {
            "validate_ok": val.get("ok"), "validate_rules_empty": val.get("rules") == [],
            "synthetic_test_ok": test.get("ok"), "synthetic_outputs": test.get("outputs_count"),
            "put_ok": put.get("ok"), "staged_isolated_before_publish": staged_absent and staged_hidden,
            "publish_ok": pub.get("ok"), "generated_py_exists": artifact_existed_before_delete,
            "hot_sync_ok": bool(hot.get("ok")) and "probe.rsi14" in hot.get("changed", []),
            "engine_has_probe": probe_in_engine_before_delete,
            "probe_output_stream": produced[-1] if produced else None,
            "canvas_card_visible": "card.probe.rsi14.frame" in prims,
            "state_nonempty": bool(state_snapshot.get("count", 0) > 0),
            "six_1_artifact_exists": artifact_existed_before_delete,
            "six_2_regen_identical": regen_ok, "six_3_test_ok": test.get("ok"),
            "six_4_real_data": bool(produced) and state_snapshot.get("count", 0) == 20,
            "six_5_snapshot_restore": six_5_ok,
            "six_6_delete_others_run": bool(del_res.get("ok")) and bool(del_pub.get("ok")) and bool(hot_del.get("ok")) and others_run,
            "delete_flow": {"delete_ok": del_res.get("ok"), "publish_ok": del_pub.get("ok"), "hot_changed": hot_del.get("changed"), "factor_calc_before": before_other, "factor_calc_after": after_other},
            "source_files_unchanged_during_probe": tree_hashes() == before,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # ---- G6 重生成 + 下一事务 ----
    out["g6_regen_and_next_tx"] = {
        "regenerate_byte_identical": out["g5_pure_config_e2e"]["six_2_regen_identical"],
        "next_tx_hot_sync_changed": bool(out["g5_pure_config_e2e"]["hot_sync_ok"]),
    }
    out["core_diff"] = {
        "sealed_git_status": subprocess.run(["git", "status", "--short", "v2/engine", "v2/core", "v2/meta", "v2/seal/formation.py", "v2/seal/body_form.py"], cwd=str(ROOT), capture_output=True, text=True).stdout.strip(),
        "core_files_unchanged_during_probe": tree_hashes() == before,
    }
    blockers = []
    if not all(out["g1_cli"]["commands"].values()): blockers.append("G1 CLI 写命令缺失")
    if not (out["g2_ui"]["button"] and out["g2_ui"]["overlay"] and out["g2_ui"]["ui_api_route_parity"] and out["g2_ui"]["frontend_tests_present"]): blockers.append("G2 界面闭环失败")
    if out["g3_generated"]["compile_ok"] < 17 or out["g3_generated"]["header_hash_ok"] < 17 or out["g3_generated"]["standalone_has_fn"] < 12: blockers.append("G3 生成可执行产物失败")
    if out["g4_runtime"]["all_business_depend_on_handwritten"] or not out["g4_runtime"]["generated_hash_tamper_rejected"]: blockers.append("G4 运行期生成化/哈希校验失败")
    if out["g4_runtime"]["legacy_fallback_count"] > 0: blockers.append(f"G4 仍有 {out['g4_runtime']['legacy_fallback_count']} 个 legacy 回落: {out['g4_runtime']['legacy_fallback']}")
    if not out["g4_runtime"]["service_factory_fallback_removed"]: blockers.append("G4 三服务体旧兼容 operators.factory 条目未删除")
    if not out["g4_runtime"]["loader_factory_fallback_removed_for_services"]: blockers.append("G4 三服务体缺生成物时 loader 仍回落手写 factory")
    g5 = out["g5_pure_config_e2e"]
    if not all([g5[k] for k in ("validate_ok", "synthetic_test_ok", "put_ok", "staged_isolated_before_publish", "publish_ok",
                                 "hot_sync_ok", "canvas_card_visible", "six_1_artifact_exists", "six_2_regen_identical",
                                 "six_3_test_ok", "six_4_real_data", "six_5_snapshot_restore", "six_6_delete_others_run",
                                 "source_files_unchanged_during_probe")]):
        blockers.append("G5 纯配置新增算子六件事未全过: " + ",".join(k for k in ("validate_ok", "synthetic_test_ok", "put_ok", "staged_isolated_before_publish", "publish_ok", "hot_sync_ok", "canvas_card_visible", "six_1_artifact_exists", "six_2_regen_identical", "six_3_test_ok", "six_4_real_data", "six_5_snapshot_restore", "six_6_delete_others_run", "source_files_unchanged_during_probe") if not g5[k]))
    if out["core_diff"]["sealed_git_status"]: blockers.append("常数核心 git diff 非空")
    out["blockers"] = blockers
    out["pure_config_ready"] = len(blockers) == 0
    dest = Path(__file__).resolve().parent / "probe-result-g5.json"
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"pure_config_ready": out["pure_config_ready"], "blockers": blockers,
                      "coverage": out["g4_runtime"]["generation_coverage"], "legacy": out["g4_runtime"]["legacy_fallback"],
                      "g5": g5}, ensure_ascii=False, indent=2))
    return 0 if out["pure_config_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
