#!/usr/bin/env python3
"""R7 纯配置可延伸门禁探针（只读生产；所有写入仅在临时副本/演示配置目录）。"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from v2.resources import operators
from v2.resources.loader import ResourceLoader
from v2.runtime.spawn import spawn
from v2.workbench import Workbench, hot_sync

DEMO = ROOT / "v2" / "evidence" / "stage2" / "pure-config-rsi14-20261219"


def sha(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def core_hashes() -> dict[str, str]:
    out = {}
    for sub in ("engine", "meta", "core"):
        for p in sorted((ROOT / "v2" / sub).glob("*.py")):
            out[p.relative_to(ROOT).as_posix()] = sha(p)
    return out


def main() -> int:
    out: dict = {}
    cli = (ROOT / "v2/cli.py").read_text(encoding="utf-8")
    main_py = (ROOT / "v2/terminal/server.py").read_text(encoding="utf-8")
    idx = (ROOT / "v2/terminal/static/index.html").read_text(encoding="utf-8")
    wb_js = (ROOT / "v2/terminal/static/workbench.js").read_text(encoding="utf-8")
    cli_state = json.loads(subprocess.check_output([sys.executable, str(ROOT / "v2/cli.py"), "config-list"], cwd=str(ROOT), text=True))
    out["cli"] = {
        "write_commands": cli_state.get("cli_write_commands"),
        "has_config_put_delete_list_test_apply": all(x in cli for x in ("config-put", "config-delete", "config-list", "config-test", "config-apply")),
        "config_list_pure_config_ready": cli_state.get("pure_config_ready"),
    }
    out["ui"] = {
        "toolbar_buttons": re.findall(r'<button[^>]*id="([^"]+)"[^>]*>([^<]+)</button>', idx),
        "has_workbench_button": 'id="btn-workbench"' in idx,
        "has_workbench_overlay": 'id="wb-overlay"' in idx,
        "workbench_js_exists": (ROOT / "v2/terminal/static/workbench.js").exists(),
        "api_paths_called_by_ui": sorted(set(re.findall(r"/api/workbench/[a-z]+", wb_js))),
        "server_do_POST": "def do_POST" in main_py,
        "server_do_GET_workbench": "/api/workbench/state" in main_py,
        "server_api_routes": sorted(set(re.findall(r"/api/workbench/[a-z]+", main_py))),
    }
    # 3 可执行生成产物
    py_artifacts = sorted((ROOT / "v2/artifacts").glob("*.generated.py"))
    compile_ok = 0
    standalone = []
    for p in py_artifacts:
        src = p.read_text(encoding="utf-8")
        try:
            compile(src, str(p), "exec")
            compile_ok += 1
        except SyntaxError:
            pass
        if "from v2.resources.operators import factory" not in src:
            standalone.append(p.stem.replace(".generated", ""))
    out["generated_artifacts"] = {
        "executable_py_count": len(py_artifacts), "compile_ok": compile_ok,
        "standalone_bodies": standalone,
        "legacy_descriptor_txt_kept_for_st2": len(list((ROOT / "v2/artifacts").glob("*.generated.txt"))),
        "factor_calc_standalone": "BEHAVIOR = \"rolling_indicator\"" in (ROOT / "v2/artifacts/factor_calc.generated.py").read_text(encoding="utf-8"),
        "factor_calc_not_in_operators_factory": "from v2.resources.operators import factory" not in (ROOT / "v2/artifacts/factor_calc.generated.py").read_text(encoding="utf-8"),
    }
    # 4 运行期来源：不再全部依赖手写注册表（生成产物优先加载）
    rt = spawn(clock=lambda: 1.0)
    loader = ResourceLoader({"meta": rt["meta"], "terminal": rt["terminal"]})
    ma20_impl = loader.lookup("sdk.factor.ma20")
    body = rt["engine"].bodies["factor_calc"]
    probe_body = {"id": "x"}
    probe_body_obj = type("B", (), {"state": {}})()
    st, outs = ma20_impl(probe_body_obj, {"kind": "BarEvent", "payload": {"symbol": "S", "seq": 1, "price": 10.0}}, rt["engine"])
    out["runtime_resolution"] = {
        "loader_uses_generated_first": len(loader._generated_refs()) >= 14,
        "configured_body_factor_calc_impl_module": getattr(ma20_impl, "__module__", "") or getattr(ma20_impl, "__qualname__", ""),
        "factor_calc_generated_impl_callable": callable(ma20_impl),
        "factor_calc_impl_standalone": "v2gen_factor_calc_generated" in (getattr(ma20_impl, "__module__", "") or ""),
        "spawn_business_depends_on_handwritten_registry": {
            b["id"]: (ROOT / "v2/artifacts" / f"{b['id']}.generated.py").exists() and "from v2.resources.operators import factory" in (ROOT / "v2/artifacts" / f"{b['id']}.generated.py").read_text(encoding="utf-8")
            for b in rt["config"]["bodies"] if b["id"] not in ("meta.self", "term.display")
        },
        "operators_lines_unchanged_from_R6": len((ROOT / "v2/resources/operators.py").read_text(encoding="utf-8").splitlines()),
    }
    out["runtime_resolution"]["all_business_depend_on_handwritten"] = all(out["runtime_resolution"]["spawn_business_depends_on_handwritten_registry"].values())
    # 5 纯配置端到端（临时副本，证明不改源码）
    before = core_hashes()
    tmp = Path(tempfile.mkdtemp(prefix="r7-probe-"))
    try:
        cfg = tmp / "config"
        art = tmp / "artifacts"
        shutil.copytree(ROOT / "v2/config", cfg)
        shutil.copytree(ROOT / "v2/artifacts", art)
        wb = Workbench(cfg, art)
        template = wb.templates()["rolling_indicator"]
        val = wb.validate_payload({"body": template["body"], "streams": [template["stream"]]})
        test = wb.test_body(template["body"])
        runtime = spawn(clock=lambda: 1.0, config_dir=cfg, artifacts_dir=art)
        put = wb.put_body({"body": template["body"], "streams": [template["stream"]]})
        hot = hot_sync(runtime)
        for i in range(20):
            runtime["engine"].publish("market.bars", runtime["engine"]._envelope("Event", "BarEvent", "tick_source", {"symbol": "X", "seq": i, "price": 100 + i}, 1.0))
        runtime["engine"].deliver()
        pstate = runtime["engine"].bodies["probe.rsi14"].state
        produced = [d["stream"] for d in runtime["engine"].deliveries if d["from"] == "probe.rsi14"]
        runtime["engine"].publish("meta.config.changes", runtime["engine"]._envelope("Command", "ConfigChange", "meta.self", runtime["config"], 1.0))
        for _ in range(6):
            runtime["engine"].tick(); runtime["engine"].deliver()
        prims = []
        for frame in runtime["sink"].frames:
            for op in frame.get("ops", []):
                prims.append((op.get("primitive") or {}).get("id") or op.get("id"))
        generated_py = art / "probe.rsi14.generated.py"
        regen1 = (ROOT / "v2" / "artifacts").exists()
        # 重生成一致：对临时配置连续 generate 两次比对字节
        from v2.meta.assemble import assemble
        from v2.meta.config_loader import declared_streams, load_config
        from v2.meta.meta_body import MetaBody
        from v2 import pipeline
        cfg_obj = load_config(cfg)
        meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg_obj))
        defs = {b["id"]: assemble(b, None) for b in cfg_obj["bodies"]}
        a1 = tmp / "regen1"; a2 = tmp / "regen2"
        pipeline.generate(cfg_obj, defs, a1, meta=meta); pipeline.generate(cfg_obj, defs, a2, meta=meta)
        regen_ok = all(p.read_bytes() == (a2 / p.name).read_bytes() for p in a1.iterdir())
        out["pure_config_e2e"] = {
            "validate_ok": val.get("ok"), "validate_rules_empty": val.get("rules") == [],
            "synthetic_test_ok": test.get("ok"), "synthetic_outputs": test.get("outputs_count"),
            "put_ok": put.get("ok"), "put_stage": put.get("stage"),
            "generated_py_exists": generated_py.exists(),
            "generated_py_compile_ok": bool(generated_py.exists() and (compile(generated_py.read_text(encoding="utf-8"), str(generated_py), "exec") or True)),
            "hot_sync_ok": hot.get("ok") and "probe.rsi14" in hot.get("changed", []),
            "engine_has_probe": "probe.rsi14" in runtime["engine"].bodies,
            "probe_state_count": pstate.get("count"), "probe_window_len": len(pstate.get("window", [])),
            "probe_output_stream": produced[-1] if produced else None,
            "canvas_card_visible": "card.probe.rsi14.frame" in prims,
            "regenerate_byte_identical": regen_ok,
            "source_files_unchanged": core_hashes() == before,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # 6 演示配置证据（真实浏览器 + 六件事）
    demo_ev = json.loads((DEMO / "evidence.json").read_text(encoding="utf-8")) if (DEMO / "evidence.json").exists() else {}
    demo_e2e = json.loads((DEMO / "e2e-result.json").read_text(encoding="utf-8")) if (DEMO / "e2e-result.json").exists() else {}
    out["demo"] = {
        "config_has_probe": (DEMO / "config/bodies/probe.rsi14/body.yaml").exists(),
        "artifacts_py_count": len(list((DEMO / "artifacts").glob("*.generated.py"))),
        "six_green": demo_ev.get("progress"), "probe_six": (demo_ev.get("bodies") or {}).get("probe.rsi14", {}).get("six"),
        "probe_done": (demo_ev.get("bodies") or {}).get("probe.rsi14", {}).get("done"),
        "browser_e2e_ok": demo_e2e.get("ok"),
        "browser_console_errors": demo_e2e.get("console_errors"), "browser_page_errors": demo_e2e.get("page_errors"),
        "canvas_screenshot": "v2/evidence/stage2/pure-config-rsi14-20261219/04-canvas-after.png",
    }
    out["core_diff_engine"] = subprocess.run(["git", "status", "--short", "v2/engine"], cwd=str(ROOT), capture_output=True, text=True).stdout.strip()
    blockers = []
    if not out["cli"]["has_config_put_delete_list_test_apply"]: blockers.append("CLI 缺配置写命令")
    if not (out["ui"]["has_workbench_button"] and out["ui"]["server_do_POST"] and out["ui"]["api_paths_called_by_ui"]): blockers.append("界面/服务端缺配置写闭环")
    if out["generated_artifacts"]["executable_py_count"] < 14 or out["generated_artifacts"]["compile_ok"] < 14: blockers.append("生成可执行代码产物缺失/编译失败")
    if out["runtime_resolution"]["all_business_depend_on_handwritten"]: blockers.append("12 个业务体仍全部依赖手写注册表")
    pe = out["pure_config_e2e"]
    if not all([pe["validate_ok"], pe["synthetic_test_ok"], pe["put_ok"], pe["generated_py_exists"], pe["hot_sync_ok"], pe["probe_output_stream"] == "factor.rsi14", pe["canvas_card_visible"], pe["regenerate_byte_identical"], pe["source_files_unchanged"]]):
        blockers.append("纯配置新增算子端到端未全过")
    if not (out["demo"]["probe_done"] and out["demo"]["browser_e2e_ok"]): blockers.append("演示配置六件事或真实浏览器闭环失败")
    out["blockers"] = blockers
    out["pure_config_ready"] = len(blockers) == 0
    dest = Path(__file__).resolve().parent / "probe-result-r7.json"
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"pure_config_ready": out["pure_config_ready"], "blockers": blockers,
                      "generated": out["generated_artifacts"], "runtime": out["runtime_resolution"],
                      "e2e": out["pure_config_e2e"], "demo": out["demo"], "core_diff_engine": out["core_diff_engine"]}, ensure_ascii=False, indent=2))
    return 0 if out["pure_config_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
