"""被清退旧 v2 401 文件的逐项替代：台账全覆盖 + 旧能力缺口的真实新架构行为测试。

覆盖旧测试中未被统一套件承接的能力族：活生命系统十环映射、约束总表核对 + 元统一体画布/增量渲染帧、
体表单派生、哈希链审计持久化/并发追加/篡改检出、K5 复合过多软告警不阻断。
"""
from __future__ import annotations

import copy
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

from v2.evolution import AuditChain
from v2.living_system import scan_root
from v2.meta.declarative_checks import composite_warnings
from v2.meta.program_meta import ProgramMeta
from v2.seal.body_form import derive
from v2.tools.program_workbench_app import serve
from v2.tools.retired_v2_ledger import ALLOWED_DISPOSITIONS, EXPECTED_TOTAL, LEDGER, build_ledger, validate_ledger

ROOT = Path(__file__).resolve().parents[3]


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_every_retired_v2_file_is_classified_with_existing_replacement():
    ledger = yaml.safe_load(LEDGER.read_text(encoding="utf-8"))
    assert validate_ledger(ROOT, ledger) == []
    assert ledger["total"] == EXPECTED_TOTAL
    assert len(ledger["entries"]) == EXPECTED_TOTAL
    assert sum(ledger["disposition_counts"].values()) == EXPECTED_TOTAL
    assert set(ledger["disposition_counts"]) <= set(ALLOWED_DISPOSITIONS)
    assert build_ledger(ROOT) == ledger
    # 原 17 项旧池角色/实体物化器缺口已由 entity-life、signal-pool-life 声明式切片真实承接，open-gap 清零
    gaps = [e for e in ledger["entries"] if e["disposition"] == "open-gap"]
    assert gaps == [] and ledger["open_gaps"] == []
    covered = [e for e in ledger["entries"] if e["family"] in ("old-body-config", "old-stream-contract", "old-event-contract") and ("signal_pool" in e["path"] or "materializer" in e["path"] or "pool." in e["path"] or "pool_" in e["path"] or "delta.gen" in e["path"])]
    assert len(covered) == 17 and all(e["replaced_by"] and e["requirements"] and e["test_ids"] for e in covered)
    assert all(any(p.startswith(("v2/configs/entity-life/", "v2/configs/signal-pool-life/")) for p in e["replaced_by"]) for e in covered)
    assert {"RQ-ENTITY-LIFE-DECLARATIVE-001", "RQ-SIGNAL-POOL-DECLARATIVE-001"} <= {r for e in covered for r in e["requirements"]}


def test_retired_v2_ledger_validator_rejects_unknown_missing_or_revived_rows():
    ledger = yaml.safe_load(LEDGER.read_text(encoding="utf-8"))
    t1 = copy.deepcopy(ledger)
    t1["entries"] = t1["entries"][:-1]
    t1["total"] = len(t1["entries"])
    assert any("台账 total=400 entries=400" in p for p in validate_ledger(ROOT, t1))

    t2 = copy.deepcopy(ledger)
    t2["entries"][0]["replaced_by"] = ["v2/no_such_replacement.yaml"]
    assert any("替代物不存在 v2/no_such_replacement.yaml" in p for p in validate_ledger(ROOT, t2))

    t3 = copy.deepcopy(ledger)
    t3["entries"][0]["path"] = "v2/config/project.yaml"
    assert any("已复活" in p for p in validate_ledger(ROOT, t3))

    t4 = copy.deepcopy(ledger)
    t4["entries"][0]["test_ids"] = ["v2/tests/unified/test_retired_v2_replacement.py::test_no_such_fn"]
    assert any("测试函数不存在" in p for p in validate_ledger(ROOT, t4))

    t5 = copy.deepcopy(ledger)
    t5["entries"][0]["disposition"] = "unknown-disposition"
    assert any("非法 disposition" in p for p in validate_ledger(ROOT, t5))

    import v2.tools.retired_v2_ledger as ledger_mod
    t6 = copy.deepcopy(ledger)
    row6 = next(e for e in t6["entries"] if e["replaced_by"])
    target6 = row6["replaced_by"][0]
    orig = ledger_mod._git_tracked_paths
    ledger_mod._git_tracked_paths = lambda root: {x for x in orig(root) if x != target6}
    try:
        assert any("替代物未被 git 跟踪" in p for p in validate_ledger(ROOT, t6))
    finally:
        ledger_mod._git_tracked_paths = orig


def test_living_system_scan_auto_maps_callables_to_ten_rings_without_orphans(tmp_path):
    _write(tmp_path / "pkg" / "core.py", "def validate(x):\n    return x\n"
           "def helper():\n    def inner():\n        return 1\n    return inner()\n"
           "class Port:\n    def connect(self):\n        return True\n")
    st = scan_root(tmp_path)
    stats = st["stats"]
    assert stats["functions"] == 4 and stats["orphans"] == 0 and stats["mapped"] == stats["functions"]
    assert st["completeness"]["complete"] is True
    assert all(st["completeness"]["checks"].values())
    codes = [r["code"] for r in st["life_rings"]]
    assert codes == [f"LS-{i:02d}" for i in range(1, 11)]
    assert len(st["cycle"]["edges"]) == 10
    by_q = {f["qualname"]: f for f in st["_functions"]}
    assert by_q["validate"]["primary_ls"] in codes
    assert by_q["helper.<locals>.inner"]["symbol_type"] == "nested_function"
    assert by_q["Port.connect"]["symbol_type"] == "method"
    assert all(f["primary_ls"] in codes and f["life_system"] for f in st["_functions"])


def test_constraint_table_99_rows_12_groups_and_canvas_render_frame_incremental():
    text = (ROOT / "v2" / "docs" / "2-约束总表.md").read_text(encoding="utf-8")
    m = re.search(r"总计：(\d+) 条硬约束，分 (\d+) 组", text)
    assert m is not None and (m.group(1), m.group(2)) == ("99", "12")
    ids: list[str] = []
    groups: list[list[int]] = []
    cur: int | None = None
    for line in text.splitlines():
        h = re.match(r"^## 第 (\d+) 组 .*（(\d+) 条）\s*$", line)
        if h:
            cur = int(h.group(1))
            groups.append([cur, int(h.group(2)), 0])
            continue
        if line.startswith("## "):
            cur = None
            continue
        if cur is not None and line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not cells or cells[0] in ("#", "") or set(cells[0]) <= set("-: "):
                continue
            ids.append(cells[0])
            groups[-1][2] += 1
    assert len(ids) == 99 and len(set(ids)) == 99
    assert len(groups) == 12 and all(decl == rows and rows > 0 for _, decl, rows in groups)

    ui = ProgramMeta.meta_ui_template()
    assert ui["canvas"]["size"] == "infinite" and ui["canvas"]["coords"] == "world"
    assert set(ui["canvas"]["layers"]) == {"background", "links", "cards", "overlay"}
    assert set(ui["primitives"]) >= {"rect", "roundrect", "circle", "line", "bezier", "text", "progress", "color"}
    cfg = {"streams": [{"name": "in", "schema": "S"}, {"name": "out", "schema": "O"}], "bodies": [
        {"id": "a", "fn": "operator.window_guard", "subscribe": [{"stream": "in"}], "produce": [{"stream": "out"}],
         "ui": {"title": "A"}, "pos": {"x": 100, "y": 100}}]}
    st0, out0 = ProgramMeta.meta_fn(None, [{"kind": "ConfigChanged", "payload": {"config": cfg, "change_id": "c1"}}])
    assert out0[0]["payload"]["incremental"] is True and len(out0[0]["payload"]["ops"]) > 0
    st1, out1 = ProgramMeta.meta_fn(st0, [{"kind": "ConfigChanged", "payload": {"config": cfg, "change_id": "c2"}}])
    assert out1[0]["payload"]["ops"] == []


def test_body_form_derives_in_out_fn_state_timer_children_from_declarative_fields():
    node = {"id": "probe", "fn": "probe.fn", "state": {"schema": "probe.s", "version": "1"},
            "subscribe": [{"stream": "s.in"}], "produce": [{"stream": "s.out"}],
            "timer": [{"kind": "tick", "interval": 1}], "children": [{"id": "c1"}]}
    d = derive(node)
    el = d["elements"]
    assert el["in_port"]["present"] and el["in_port"]["display"] == "s.in"
    assert el["out_port"]["present"] and el["out_port"]["display"] == "s.out"
    assert el["fn"]["display"] == "probe.fn"
    assert "probe.s" in el["state"]["display"]
    assert "tick" in el["timer"]["display"]
    assert "1" in el["children"]["display"]
    assert d["missing"] == [] and d["red"] == []
    assert "fn" in derive({"id": "probe_only"})["missing"]


def test_audit_chain_persists_and_concurrent_appends_keep_hash_chain(tmp_path):
    audit = tmp_path / "audit"
    c1 = AuditChain(audit)
    for i, role in enumerate(("owner", "reviewer", "editor", "auditor")):
        c1.append("change", {"body_id": f"b{i}", "role": role, "i": i})
    c2 = AuditChain(audit)
    rows = c2.entries("change")
    assert [r["data"]["role"] for r in rows] == ["owner", "reviewer", "editor", "auditor"]
    v = c2.verify()
    assert v["ok"] and v["count"] == 4
    assert [r["seq"] for r in rows] == [1, 2, 3, 4]

    def work(i: int) -> None:
        AuditChain(audit).append("change", {"body_id": f"b{i % 5}", "thread_i": i})

    with ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(work, range(120)))
    chain = AuditChain(audit)
    v2 = chain.verify()
    rows2 = chain.entries()
    assert v2["ok"] and v2["count"] == 124
    assert [r["seq"] for r in rows2] == list(range(1, 125))
    assert len({r["data"].get("thread_i") for r in rows2 if "thread_i" in r["data"]}) == 120
    prev = "0" * 64
    for r in rows2:
        assert r["prev_hash"] == prev
        prev = r["hash"]

    log = audit / "audit-chain.jsonl"
    lines = log.read_text(encoding="utf-8").splitlines()
    tampered = lines[:]
    row0 = json.loads(tampered[0])
    row0["data"]["role"] = "tampered"
    tampered[0] = json.dumps(row0, ensure_ascii=False, sort_keys=True)
    log.write_text("\n".join(tampered) + "\n", encoding="utf-8")
    assert AuditChain(audit).verify()["ok"] is False


def test_k5_soft_warning_only_warns_and_never_fails_validation():
    big = {"bodies": [
        {"id": "root", "children": ["c1", "c2"]},
        {"id": "c1", "children": ["g1", "g2", "g3", "g7"]},
        {"id": "c2", "children": ["g4", "g5", "g6"]},
        {"id": "g1"}, {"id": "g2"}, {"id": "g3"}, {"id": "g4"}, {"id": "g5"}, {"id": "g6"}, {"id": "g7"},
    ]}
    warnings = composite_warnings(big)
    assert any("children 总数" in w or "嵌套深度" in w for w in warnings)
    assert composite_warnings({"bodies": [{"id": "leaf"}]}) == []
    server, session, _thread = serve(ROOT / "v2" / "config", port=0)
    try:
        st = session.state()
    finally:
        server.shutdown()
        server.server_close()
    assert st["validation"]["ok"] is True
    assert isinstance(st["validation"]["warnings"], list)
    assert all("K5" not in str(p) for p in st["validation"]["issues"])