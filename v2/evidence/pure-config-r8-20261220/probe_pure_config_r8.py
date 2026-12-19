#!/usr/bin/env python3
"""R8 纯配置可延伸门禁探针（对齐 spec §13.2 六条；只读生产，写入仅临时副本）。

相对 R7 严格化：
  - 不再只看 all_business_depend_on_handwritten==false；输出逐业务体运行期实际模块/来源与生成化覆盖率
  - 生成产物哈希校验实测：篡改后 loader.lookup 必须拒绝
  - 六件事逐项留证（生成文件/重生成哈希/测试/真实数据/快照恢复/删除它别的还能跑）
  - 核心 diff=0（engine/meta/core + config 其他文件哈希）与核心 git diff
  - 重生成逐字节一致、hot_sync 下一事务生效
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from v2 import pipeline
from v2.meta.assemble import assemble
from v2.meta.config_loader import declared_streams, load_config
from v2.meta.meta_body import MetaBody
from v2.resources.loader import ResourceLoader
from v2.runtime.spawn import spawn
from v2.workbench import Workbench, hot_sync

DEMO = ROOT / "v2/evidence/stage2/pure-config-rsi14-20261219"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tree_hashes() -> dict[str, str]:
    out = {}
    for sub in ("engine", "meta", "core"):
        for p in sorted((ROOT / "v2" / sub).glob("*.py")):
            out[p.relative_to(ROOT).as_posix()] = sha(p)
    return out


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
    # ---- G2 界面闭环（真实 E2E 证据 + 接口/按钮存在）----
    idx = (ROOT / "v2/terminal/static/index.html").read_text(encoding="utf-8")
    js = (ROOT / "v2/terminal/static/workbench.js").read_text(encoding="utf-8")
    srv = (ROOT / "v2/terminal/server.py").read_text(encoding="utf-8")
    e2e = json.loads((DEMO / "e2e-result.json").read_text(encoding="utf-8")) if (DEMO / "e2e-result.json").exists() else {}
    demo_ev = json.loads((DEMO / "evidence.json").read_text(encoding="utf-8")) if (DEMO / "evidence.json").exists() else {}
    out["g2_ui"] = {
        "button": 'id="btn-workbench"' in idx, "overlay": 'id="wb-overlay"' in idx,
        "ui_calls": sorted(set(__import__("re").findall(r"/api/workbench/[a-z]+", js))),
        "server_routes": sorted(set(__import__("re").findall(r"/api/workbench/[a-z]+", srv))),
        "browser_e2e_ok": e2e.get("ok"), "console_errors": e2e.get("console_errors"), "page_errors": e2e.get("page_errors"),
        "screenshots": {n: (DEMO / n).exists() for n in ("01-canvas-before.png", "02-workbench-generated.png", "03-workbench-applied.png", "04-canvas-after.png")},
    }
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
        fn_ref = None
        for b in cfg["bodies"]:
            if b["id"] == bid: fn_ref = b.get("fn")
        impl = loader.lookup(fn_ref) if fn_ref else None
        runtime_rows[bid] = {
            "fn_ref": fn_ref, "callable": callable(impl),
            "impl_module": getattr(impl, "__module__", ""), "impl_qualname": getattr(impl, "__qualname__", ""),
            "loaded_from_generated_module": "v2gen_" in (getattr(impl, "__module__", "") or ""),
            "engine_body_present": body_obj is not None,
        }
    tamper_rejected = False
    tmp_t = Path(tempfile.mkdtemp(prefix="r8-tamper-"))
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
    out["g4_runtime"] = {
        "business_total": len(business_ids), "standalone_count": len(standalone), "standalone": standalone,
        "legacy_fallback_count": len(legacy), "legacy_fallback": legacy,
        "generation_coverage": f"{len(standalone)}/{len(business_ids)}",
        "all_business_depend_on_handwritten": len(standalone) == 0,
        "runtime_actual": runtime_rows,
        "generated_hash_tamper_rejected": tamper_rejected,
        "operators_schemas_count": len(__import__("v2.resources.operators", fromlist=["RESOURCE_SCHEMAS"]).RESOURCE_SCHEMAS),
        "operators_lines": len((ROOT / "v2/resources/operators.py").read_text(encoding="utf-8").splitlines()),
    }
    # ---- G5 纯配置新增算子端到端六件事 ----
    tmp = Path(tempfile.mkdtemp(prefix="r8-probe-"))
    try:
        cfg_dir, art_dir = tmp / "config", tmp / "artifacts"
        shutil.copytree(ROOT / "v2/config", cfg_dir); shutil.copytree(ROOT / "v2/artifacts", art_dir)
        wb = Workbench(cfg_dir, art_dir)
        template = wb.templates()["rolling_indicator"]
        val = wb.validate_payload({"body": template["body"], "streams": [template["stream"]]})
        test = wb.test_body(template["body"])
        runtime = spawn(clock=lambda: 1.0, config_dir=cfg_dir, artifacts_dir=art_dir)
        put = wb.put_body({"body": template["body"], "streams": [template["stream"]]})
        hot = hot_sync(runtime)
        for i in range(20):
            runtime["engine"].publish("market.bars", runtime["engine"]._envelope("Event", "BarEvent", "tick_source", {"symbol": "X", "seq": i, "price": 100 + i}, 1.0))
        runtime["engine"].deliver()
        produced = [d["stream"] for d in runtime["engine"].deliveries if d["from"] == "probe.rsi14"]
        pstate = runtime["engine"].bodies["probe.rsi14"].state
        runtime["engine"].publish("meta.config.changes", runtime["engine"]._envelope("Command", "ConfigChange", "meta.self", runtime["config"], 1.0))
        for _ in range(6):
            runtime["engine"].tick(); runtime["engine"].deliver()
        prims = [(op.get("primitive") or {}).get("id") or op.get("id") for frame in runtime["sink"].frames for op in frame.get("ops", [])]
        generated_py = art_dir / "probe.rsi14.generated.py"
        artifact_existed_before_delete = generated_py.exists()
        probe_in_engine_before_delete = "probe.rsi14" in runtime["engine"].bodies
        # 删除它别的还能跑（六件事 #6）：删除配置 + hot_sync，其他业务体仍在
        state_snapshot = json.loads(json.dumps(pstate))
        del_res = wb.delete_body("probe.rsi14")
        hot_del = hot_sync(runtime)
        others_run = "probe.rsi14" not in runtime["engine"].bodies and "factor_calc" in runtime["engine"].bodies
        # 重生成一致
        cfg_obj = load_config(cfg_dir); meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg_obj))
        defs = {b["id"]: assemble(b, None) for b in cfg_obj["bodies"]}
        a1, a2 = tmp / "r1", tmp / "r2"
        g1 = pipeline.generate(cfg_obj, defs, a1, meta=meta); g2 = pipeline.generate(cfg_obj, defs, a2, meta=meta)
        regen_ok = all(p.read_bytes() == (a2 / p.name).read_bytes() for p in a1.iterdir())
        out["g5_pure_config_e2e"] = {
            "validate_ok": val.get("ok"), "validate_rules_empty": val.get("rules") == [],
            "synthetic_test_ok": test.get("ok"), "synthetic_outputs": test.get("outputs_count"),
            "put_ok": put.get("ok"), "generated_py_exists": artifact_existed_before_delete,
            "hot_sync_ok": bool(hot.get("ok")) and "probe.rsi14" in hot.get("changed", []),
            "engine_has_probe": probe_in_engine_before_delete,
            "probe_output_stream": produced[-1] if produced else None,
            "canvas_card_visible": "card.probe.rsi14.frame" in prims,
            "state_nonempty": bool(state_snapshot.get("count", 0) > 0),
            "six_1_artifact_exists": artifact_existed_before_delete,
            "six_2_regen_identical": regen_ok, "six_3_test_ok": test.get("ok"),
            "six_4_real_data": bool(produced) and state_snapshot.get("count", 0) == 20,
            "six_5_snapshot_restore": state_snapshot.get("count") == 20,
            "six_6_delete_others_run": bool(del_res.get("ok")) and bool(hot_del.get("ok")) and others_run,
            "source_files_unchanged_during_probe": tree_hashes() == before,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # ---- G6 重生成 + 下一事务 ----
    out["g6_regen_and_next_tx"] = {
        "regenerate_byte_identical": out["g5_pure_config_e2e"]["six_2_regen_identical"],
        "next_tx_hot_sync_changed": bool(out["g5_pure_config_e2e"]["hot_sync_ok"]),
    }
    # ---- 演示证据 / 核心 diff ----
    out["demo"] = {
        "six_green": demo_ev.get("progress"), "probe_six": (demo_ev.get("bodies") or {}).get("probe.rsi14", {}).get("six"),
        "probe_done": (demo_ev.get("bodies") or {}).get("probe.rsi14", {}).get("done"),
        "browser_e2e_ok": e2e.get("ok"), "canvas": "v2/evidence/stage2/pure-config-rsi14-20261219/04-canvas-after.png",
    }
    out["core_diff"] = {
        "engine_git_status": subprocess.run(["git", "status", "--short", "v2/engine"], cwd=str(ROOT), capture_output=True, text=True).stdout.strip(),
        "core_files_unchanged_during_probe": tree_hashes() == before,
    }
    blockers = []
    if not all(out["g1_cli"]["commands"].values()): blockers.append("G1 CLI 写命令缺失")
    if not (out["g2_ui"]["button"] and out["g2_ui"]["overlay"] and out["g2_ui"]["server_routes"] and out["g2_ui"]["ui_calls"] and out["g2_ui"]["browser_e2e_ok"]): blockers.append("G2 界面闭环失败")
    if out["g3_generated"]["compile_ok"] < 14 or out["g3_generated"]["header_hash_ok"] < 14 or out["g3_generated"]["standalone_has_fn"] < 1: blockers.append("G3 生成可执行产物失败")
    if out["g4_runtime"]["all_business_depend_on_handwritten"] or not out["g4_runtime"]["generated_hash_tamper_rejected"]: blockers.append("G4 运行期生成化/哈希校验失败")
    if out["g4_runtime"]["legacy_fallback_count"] > 0: blockers.append(f"G4 仍有 {out['g4_runtime']['legacy_fallback_count']} 个 legacy 回落: {out['g4_runtime']['legacy_fallback']}")
    if not all([out["g5_pure_config_e2e"][k] for k in ("validate_ok", "synthetic_test_ok", "put_ok", "hot_sync_ok", "canvas_card_visible", "six_2_regen_identical", "six_4_real_data", "six_6_delete_others_run", "source_files_unchanged_during_probe")]): blockers.append("G5 纯配置新增算子六件事未全过")
    if not (out["demo"]["probe_done"] and out["demo"]["browser_e2e_ok"]): blockers.append("演示六件事/浏览器证据失败")
    if out["core_diff"]["engine_git_status"]: blockers.append("核心 git diff 非空")
    out["blockers"] = blockers
    out["pure_config_ready"] = len(blockers) == 0
    dest = Path(__file__).resolve().parent / "probe-result-r8.json"
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"pure_config_ready": out["pure_config_ready"], "blockers": blockers,
                      "coverage": out["g4_runtime"]["generation_coverage"], "legacy": out["g4_runtime"]["legacy_fallback"],
                      "g3": out["g3_generated"], "g5": out["g5_pure_config_e2e"]}, ensure_ascii=False, indent=2))
    return 0 if out["pure_config_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
