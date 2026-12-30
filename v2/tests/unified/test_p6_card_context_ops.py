"""P6：卡片右键完整交互（折叠/展开/提升/降合/复制/禁用/查看快照/查看问题/插入子体）。"""
from pathlib import Path
import tempfile
import yaml
from v2.tools.program_workbench_app import WorkbenchSession

ROOT = Path(__file__).resolve().parents[3]
PROGRAMS = ROOT / "v2/resources/programs"


def _write(p: Path, d):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")


def _session():
    cfg = Path(tempfile.mkdtemp()) / "cfg"
    _write(cfg / "streams/in.yaml", {"name": "in", "schema": "In", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(cfg / "streams/out.yaml", {"name": "out", "schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(cfg / "bodies/g/body.yaml", {"id": "g", "fn": "operator.window_guard", "version": "1.0.0", "params": {"limit": 3},
                                        "ui": {"title": "G"}, "subscribe": [{"stream": "in", "backpressure": "block"}],
                                        "produce": [{"stream": "out", "payload": "snapshot"}]})
    return WorkbenchSession(cfg, PROGRAMS)


def test_fold_disable_snapshot_problems_copy():
    s = _session()
    r = s.body_op("toggle_fold", "g"); assert r["detail"]["folded"] is True
    assert s.state()["canvas_bodies"][0]["ui"]["folded"] is True
    r = s.body_op("toggle_disabled", "g"); assert r["detail"]["disabled"] is True
    assert s.state()["canvas_bodies"][0]["ui"]["disabled"] is True
    snap = s.body_op("view_snapshot", "g"); assert snap["detail"]["version"] == "1.0.0"
    probs = s.body_op("view_problems", "g"); assert "problems" in probs["detail"]
    cp = s.body_op("copy", "g"); cid = cp["detail"]["copy_id"]
    assert cid.startswith("g.copy") and any(b["id"] == cid for b in s.state()["bodies"])
    assert s.body_op("copy", "g")["detail"]["copy_id"] != cid  # 不覆盖已有副本


def test_insert_child_promote_demote_and_refactor_log():
    s = _session()
    ins = s.body_op("insert_child", "g", {"reason": "拆分窗口子体"})
    cid = ins["detail"]["child_id"]
    card = s.state()["canvas_bodies"][0]
    assert card["children"][0]["id"] == cid
    assert cid in (s.state()["plan"]["units"][0]["folded_children"] or [])
    # 提升为纯组织复合体：源顶层被父体替代，forward_map 指向子体，语义等价校验通过
    pr = s.body_op("promote", "g", {"reason": "内聚为纯组织复合体"})
    assert pr["ok"] is True, pr.get("issues")
    pid = pr["detail"]["promoted_id"]
    ids = [b["id"] for b in s.state()["bodies"]]
    assert pid in ids and "g" not in ids
    elim = s.state()["plan"]["eliminations"]
    assert any(e.get("id") == pid and e.get("equivalent") is True and "g" in (e.get("children_promoted") or []) for e in elim)
    assert s.state()["validation"]["ok"] is True, s.state()["validation"]["issues"]
    # 降合：子体回到顶层，父体移除
    dm = s.body_op("demote", pid, {"reason": "解耦回顶层统一体"})
    assert dm["ok"] is True, dm.get("issues")
    ids2 = [b["id"] for b in s.state()["bodies"]]
    assert "g" in ids2 and pid not in ids2
    log = s.state()["design"]["refactor_log"]
    ops = [r["op"] for r in log]
    assert "insert_child" in ops and "promote" in ops and "demote" in ops
    assert next(r for r in log if r["op"] == "insert_child")["reason"] == "拆分窗口子体"
    assert next(r for r in log if r["op"] == "promote")["reason"] == "内聚为纯组织复合体"
    assert next(r for r in log if r["op"] == "demote")["reason"] == "解耦回顶层统一体"
