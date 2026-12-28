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
    js = (ROOT / "v2/terminal/static/living-system.js").read_text(encoding="utf-8")
    html = (ROOT / "v2/terminal/static/index.html").read_text(encoding="utf-8")
    for token in ("const API = '/api/living-system'", "'/overview'", "'/functions?'", "'/function?id='",
                  "life-panel-handbook", "life-panel-cycle", "life-panel-arch", "life-panel-funcs",
                  "life-panel-constraints", "life-panel-improve", "startCycle", "showDetail", "life-cycle-toggle"):
        assert token in js + html, token