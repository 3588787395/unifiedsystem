"""活的生命系统说明书：自动 AST 扫描、十环归属、零残留删除与 HTTP API 验收。"""
from __future__ import annotations

import json
import socket
import textwrap
import urllib.request
from pathlib import Path

from v2 import living_system as life
from v2.living_system import manual as life_manual
from v2.terminal.server import ExportSink, TerminalServer

ROOT = Path(__file__).resolve().parents[2]


def _mini_repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "v2" / "core").mkdir(parents=True)
    (root / "v2" / "ui").mkdir(parents=True)
    (root / "v2" / "engine").mkdir(parents=True)
    (root / "v2" / "core" / "protocol.py").write_text(textwrap.dedent('''
        """边界协议"""
        class Port:
            def connect(self, other):
                return self._link(other)
            def _link(self, other):
                return other
        def validate(spec):
            """逐条检查边界"""
            def inner(x):
                return x
            return inner(spec)
    '''), encoding="utf-8")
    (root / "v2" / "ui" / "canvas_design.py").write_text(textwrap.dedent('''
        """感知画布"""
        def paint(frame):
            return render(frame)
        def render(frame):
            return frame
    '''), encoding="utf-8")
    (root / "v2" / "engine" / "engine.py").write_text(textwrap.dedent('''
        """引擎主循环"""
        def step():
            return deliver()
        def deliver():
            return 1
    '''), encoding="utf-8")
    return root


def test_scan_root_auto_maps_every_callable_to_ten_rings_without_orphans(tmp_path):
    root = _mini_repo(tmp_path)
    d = life.scan_root(root)
    st = d["stats"]
    assert st["modules"] == 3
    assert st["classes"] == 1
    assert st["functions"] == 8  # 3 top functions + 2 methods + 1 nested + 2 ui + 2 engine? 精确由 AST 决定
    assert st["orphans"] == 0 and st["mapped"] == st["functions"]
    assert d["completeness"]["complete"] is True
    assert len(d["life_rings"]) == 10 and len(d["cycle"]["edges"]) == 10
    by_q = {f["qualname"]: f for f in d["_functions"]}
    assert by_q["validate"]["primary_ls"] == "LS-01"
    assert by_q["validate.<locals>.inner"]["symbol_type"] == "nested_function"
    assert by_q["paint"]["primary_ls"] == "LS-03"
    assert by_q["step"]["primary_ls"] == "LS-02"
    assert by_q["Port.connect"]["symbol_type"] == "method"
    assert all(f["mapping_basis"].startswith("自动规则") for f in d["_functions"])
    # 调用关系来自真实 AST：paint 调用了同文件 render，step 调用 deliver
    assert any(c["name"] == "render" for c in by_q["paint"]["callees"])
    assert any(c["name"] == "deliver" for c in by_q["step"]["callees"])


def test_scan_root_removed_file_leaves_no_stale_functions(tmp_path):
    root = _mini_repo(tmp_path)
    d1 = life.scan_root(root)
    assert "paint" in {f["name"] for f in d1["_functions"]}
    (root / "v2" / "ui" / "canvas_design.py").unlink()
    d2 = life.scan_root(root)
    assert "paint" not in {f["name"] for f in d2["_functions"]}
    assert d2["stats"]["functions"] < d1["stats"]["functions"]
    assert d2["stats"]["orphans"] == 0 and d2["completeness"]["complete"] is True


def test_real_repository_overview_is_complete_and_ten_rings_closed():
    ov = life.overview(force=True)
    st = ov["stats"]
    assert st["modules"] > 500 and st["functions"] > 3000
    assert st["mapped"] == st["functions"]
    assert st["orphans"] == 0 and st["missing"] == 0
    assert len(ov["life_rings"]) == 10
    assert len(ov["constraints"]) == 99
    assert sum(r["function_count"] for r in ov["life_rings"]) == st["functions"]
    for r in ov["life_rings"]:
        assert r["function_count"] > 0, r["code"]
    assert ov["completeness"]["complete"] is True
    assert len(ov["cycle"]["nodes"]) == 10 and len(ov["cycle"]["edges"]) == 10
    assert all(e["source"] in {r["code"] for r in ov["life_rings"]} for e in ov["cycle"]["edges"])
    assert ov["architecture"]["tiers"] and ov["architecture"]["links"]


def test_function_query_and_detail_filter_by_ring_and_text(monkeypatch, tmp_path):
    root = _mini_repo(tmp_path)
    monkeypatch.setattr(life_manual, "ROOT", root)
    life_manual._CACHE["sig"] = None
    life_manual._CACHE["data"] = None
    res = life.query_functions(ring="LS-03", page=1, page_size=10)
    assert res["total"] >= 1 and all(f["primary_ls"] == "LS-03" for f in res["functions"])
    res2 = life.query_functions(q="paint", page_size=10)
    assert res2["total"] == 1
    fid = res2["functions"][0]["id"]
    detail = life.function_detail(fid)
    assert detail["ok"] is True
    f = detail["function"]
    assert f["qualname"] == "paint" and f["life_system"]
    assert any(c["name"] == "render" for c in f["callees"])
    assert life.function_detail("NO-SUCH-ID")["ok"] is False


def _free_base():
    for base in range(23500, 25000, 2):
        socks = []
        try:
            for off in (0, 1):
                so = socket.socket(); so.bind(("127.0.0.1", base + off)); socks.append(so)
            return base
        except OSError:
            pass
        finally:
            for so in socks:
                so.close()
    raise RuntimeError("no free port pair")


def test_http_living_system_routes_and_static_assets(monkeypatch, tmp_path):
    root = _mini_repo(tmp_path)
    monkeypatch.setattr(life_manual, "ROOT", root)
    life_manual._CACHE["sig"] = None
    life_manual._CACHE["data"] = None
    base = _free_base()
    srv = TerminalServer(ExportSink(), port=base).start()
    try:
        def get(path):
            with urllib.request.urlopen(f"http://127.0.0.1:{base}{path}", timeout=10) as r:
                return r.status, json.loads(r.read().decode())

        code, ov = get("/api/living-system/overview?refresh=1")
        assert code == 200 and ov["ok"] is True and ov["stats"]["orphans"] == 0
        code, funcs = get("/api/living-system/functions?ring=LS-03&page=1&page_size=5")
        assert code == 200 and funcs["ok"] and funcs["total"] >= 1
        fid = funcs["functions"][0]["id"]
        code, detail = get("/api/living-system/function?id=" + fid)
        assert code == 200 and detail["ok"] and detail["function"]["id"] == fid
        code, bad = get("/api/living-system/function?id=NO-SUCH")
        assert code == 200 and bad["ok"] is False
        with urllib.request.urlopen(f"http://127.0.0.1:{base}/index.html", timeout=5) as r:
            html = r.read().decode("utf-8")
        assert "btn-living-manual" in html and "life-overlay" in html and "living-system.js" in html
    finally:
        srv.stop() if hasattr(srv, "stop") else None


def test_frontend_contains_real_interactive_panels():
    js = (ROOT / "v2/terminal/static/living_manual/living-system.js").read_text(encoding="utf-8")
    html = (ROOT / "v2/terminal/static/design_workbench/index.html").read_text(encoding="utf-8")
    for token in ("const API = '/api/living-system'", "'/overview'", "'/functions?'", "'/function?id='",
                  "life-panel-handbook", "life-panel-cycle", "life-panel-arch", "life-panel-funcs",
                  "life-panel-constraints", "life-panel-improve", "startCycle", "showDetail", "life-cycle-toggle"):
        assert token in js + html, token

# ---------------- R116：生命架构原理 / 42 步主链 / 零零散 ----------------

def test_r116_life_architecture_model_from_real_doc_tables():
    ov = life.overview(force=True)
    am = ov["arch_model"]
    assert len(am["realms"]) == 8 and len(am["realms"][0]) >= 5  # 8 个维度 × 三界列
    assert any("欲界" in k for k in am["realms"][0])
    assert len(am["skandhas"]) == 5 and len(am["elements"]) == 4 and len(am["fields8"]) == 8
    assert len(am["yin_yang"]) == 14 and len(am["five_phases"]) == 5
    assert len(am["sheng"]) == 5 and len(am["ke"]) == 5
    assert len(am["lc"]) == 13 and len(am["lf"]) == 15
    assert len(am["ten_rings"]) == 10 and len(am["key_chain_doc"]) == 42
    # 五行每一行都自动绑定到真实函数（不是空表）
    assert all(r["_func_count"] > 0 for r in am["five_phases"]), [(r["五行"], r["_func_count"]) for r in am["five_phases"]]
    assert all(r["_files"] for r in am["five_phases"])
    # LC/LF -> 承载生命环 自动索引
    assert ov["lc_lf_index"]["LC-01"]["rings"] and ov["lc_lf_index"]["LF-01"]["rings"]
    assert all(ov["lc_lf_index"][f"LC-{i:02d}"]["rings"] for i in range(1, 14))
    assert all(ov["lc_lf_index"][f"LF-{i:02d}"]["rings"] for i in range(1, 16))


def test_r116_key_chain_42_steps_all_bind_to_live_functions():
    ov = life.overview(force=True)
    lp = ov["life_process"]
    assert lp["total"] == 42 and lp["resolved"] == 42 and lp["all_resolved"] is True
    ring_codes = {r["code"] for r in ov["life_rings"]}
    for st in lp["steps"]:
        assert st["exists"] is True, st
        assert st["primary_ls"] in ring_codes
        assert (ROOT / st["file"]).exists(), st["file"]
        assert st["qualname"] and isinstance(st["line"], int) and st["line"] > 0


def test_r116_no_scattered_left_redundant_zero_and_no_default_bucket():
    ov = life.overview(force=True)
    assert ov["stats"]["redundant_candidates"] == 0
    assert ov["redundant"] == []
    assert ov["stats"]["duplicate_definitions"] == 0 and ov["duplicate_definitions"] == []
    assert all(not k.endswith("运行体默认边界") for k in ov["stats"]["mapping_basis"])
    assert ov["completeness"]["checks"]["no_redundant_candidates"] is True
    assert ov["completeness"]["checks"]["no_duplicate_definitions"] is True
    cli_src = (ROOT / "v2/cli.py").read_text(encoding="utf-8")
    assert "def _operator_layer_check" not in cli_src
    assert any(c.get("qualname") == "_operator_layer_check" for c in ov["redundant_cleaned"])


def test_r116_query_by_files_and_frontend_tokens(monkeypatch, tmp_path):
    ov = life.overview(force=True)
    phase = next(r for r in ov["arch_model"]["five_phases"] if r["_func_count"] > 0)
    files = ",".join(phase["_files"][:3])
    res = life.query_functions(files=files, page=1, page_size=5)
    assert res["total"] >= 1 and all(f["file"] in set(files.split(",")) for f in res["functions"])
    js = (ROOT / "v2/terminal/static/living_manual/living-system.js").read_text(encoding="utf-8")
    for token in ("life-arch-principle", "data-arch-tab", "data-arch-files", "life-wuxing-svg",
                  "life-process-toggle", "life-step", "life-files-clear", "data-open-arch",
                  "renderArchPrinciple", "renderProcess", "updateProcessFrame"):
        assert token in js, token
    css = (ROOT / "v2/terminal/static/living_manual/living-system.css").read_text(encoding="utf-8")
    for token in (".life-subtab", ".life-step", ".life-wx-grid", ".life-mini-btn"):
        assert token in css, token

def test_overview_repeated_calls_use_cache_and_do_not_rescan(monkeypatch):
    """M-04：overview 二次调用命中缓存（不重扫 AST），避免 /api/living-system/overview 冷启动超时。"""
    import time as _t
    ov1 = life.overview(force=True)
    called = []

    def boom(*_a, **_k):
        called.append(1)
        raise AssertionError("非 refresh 请求不应触发全量 AST 重扫")

    monkeypatch.setattr(life_manual, "scan_root", boom)
    t0 = _t.perf_counter()
    ov2 = life.overview()
    elapsed = _t.perf_counter() - t0
    assert ov2["ok"] and ov2["stats"]["modules"] == ov1["stats"]["modules"]
    assert called == [] and elapsed < 2.0


def test_overview_cold_start_after_disk_cache_miss_stays_within_5s(monkeypatch, tmp_path):
    """M-04：即使进程内缓存为空，磁盘缓存/快速 git 清单路径也能在 5s 冒烟窗口内返回。"""
    import time as _t
    life_manual._CACHE["sig"] = None
    life_manual._CACHE["data"] = None
    t0 = _t.perf_counter()
    ov = life.overview()
    elapsed = _t.perf_counter() - t0
    assert ov["ok"] and ov["stats"]["modules"] > 500
    assert elapsed < 5.0, f"overview 冷启动耗时 {elapsed:.2f}s 超过 5s 冒烟窗口"

