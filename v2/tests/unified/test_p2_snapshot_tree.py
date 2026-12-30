"""P2：S5 树形快照、S3 哈希校验、S4 落盘/跨进程重建与缺失子体拒绝。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from v2.core.compiler import compile_plan
from v2.core.program_runtime import install_plan
from v2.engine.bus import Bus
from v2.engine.engine import Engine, dispatch
from v2.engine.snapshot import SnapshotStore
from v2.engine.timer import TimerHeap
from v2.resources.program_loader import ProgramLibrary

PROGRAM_DIR = Path(__file__).resolve().parents[2] / "resources" / "programs"
STREAMS = {
    "in": {"schema": "Sample", "payloadSemantics": "snapshot"},
    "out": {"schema": "SampleOut", "payloadSemantics": "snapshot"},
}


def _write(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def _engine():
    clock = [0.0]
    return Engine(Bus(), TimerHeap(), SnapshotStore(), lambda: clock[0]), clock


def test_parent_child_snapshot_tree_manifest_and_restore_on_new_engine(tmp_path):
    lib = ProgramLibrary(PROGRAM_DIR)
    root = {"id": "root", "fn": "operator.window_guard", "version": "1.0.0",
            "params": {"limit": 10}, "subscribe": [{"stream": "in"}],
            "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": True},
            "children": [{"id": "child.exp", "fn": "operator.window_guard", "version": "1.0.0",
                          "params": {"limit": 10}, "subscribe": [{"stream": "in"}],
                          "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": True}}]}
    plan = compile_plan(root, streams=STREAMS)
    assert [h["parent"] for h in plan.hierarchy if h["id"] == "child.exp"] == ["root"]
    eng, clock = _engine()
    install_plan(eng, plan, lib, streams=STREAMS)
    eng.publish("in", eng._envelope("Event", "sample", "tester", {"value": 3}, clock[0]))
    eng.deliver()
    snap = eng.snapshot()
    tree = eng.snapshots.tree()
    assert tree[0]["body_id"] == "root" and tree[0]["children"] == ["child.exp"]
    assert tree[1]["parent"] == "root" and tree[1]["depth"] == 1
    assert eng.snapshots.meta("child.exp")["parent"] == "root"
    # 落盘 + 新引擎全新对象恢复：字节/哈希/状态一致
    out = eng.snapshots.dump(tmp_path / "snaps")
    assert out["bodies"] == 2 and (tmp_path / "snaps" / "manifest.json").exists()
    store2 = SnapshotStore.load(tmp_path / "snaps")
    eng2, _ = _engine()
    install_plan(eng2, plan, lib, streams=STREAMS)
    eng2.snapshots = store2
    restored = eng2.restore()
    assert restored["root"]["L"]["window"] == [3]
    assert eng2.snapshots.tree_digest() == eng.snapshots.tree_digest()


def test_missing_child_snapshot_and_tampered_manifest_rejected(tmp_path):
    store = SnapshotStore()
    store.put("root", b'{"x":1}', "1.0.0", children=["child"])
    with pytest.raises(ValueError, match="子体缺失"):
        store.validate_tree(["root"])
    with pytest.raises(ValueError, match="子体缺失"):
        store.tree()
    store.put("child", b'{"x":2}', "1.0.0", parent="root")
    store.dump(tmp_path / "ok")
    # 篡改持久化字节 → 加载哈希拒绝
    (tmp_path / "ok" / "child.bin").write_bytes(b'{"x":9}')
    with pytest.raises(ValueError, match="哈希不符"):
        SnapshotStore.load(tmp_path / "ok")


def test_restore_all_is_byte_bound_not_json_decoded():
    class B:
        id = "b"
        def __init__(self): self.raw = None
        def restore_bytes(self, raw): self.raw = raw; return {"ok": len(raw)}
    store = SnapshotStore(); store.put("b", b"\xffnot-json", "1.0.0")
    b = B()
    got = store.restore_all([b])
    assert got == {"b": {"ok": 9}} and b.raw == b"\xffnot-json"


def test_dispatch_cascades_real_events_until_quiescent():
    # 用内联简单体避免额外测试辅助文件
    class Producer:
        id = "p"; version = "1.0.0"; state = {"n": 0}
        def fn(self, state, events):
            event = events[-1]
            state["n"] += 1
            return state, [{"stream": "b", "kind": "hop", "payload": {"n": state["n"]}}]
    class Consumer:
        id = "c"; version = "1.0.0"; state = {"seen": []}
        def fn(self, state, events):
            event = events[-1]
            state["seen"].append(event["payload"]["n"])
            if len(state["seen"]) >= 3:
                return state, []
            return state, [{"stream": "b", "kind": "hop", "payload": {"n": len(state["seen"])}}]
    clock = [0.0]
    eng = Engine(Bus(), TimerHeap(), SnapshotStore(), lambda: clock[0])
    eng.bus.declare({"name": "a", "schema": "X", "payloadSemantics": "snapshot"})
    eng.bus.declare({"name": "b", "schema": "X", "payloadSemantics": "snapshot"})
    p, c = Producer(), Consumer()
    eng.add_body(p); eng.add_body(c)
    eng.bus.subscribe("p", "a"); eng.bus.subscribe("c", "b")
    eng.publish("a", eng._envelope("Event", "seed", "tester", {}, 0.0))
    rounds = dispatch(eng, max_rounds=10)
    assert rounds >= 2 and p.state["n"] == 1 and c.state["seen"] == [1, 1, 2]
    assert not eng.bus.has_pending()


def test_cross_process_snapshot_restore_and_two_round_replay_deterministic(tmp_path):
    """P2-5：落盘快照由独立 Python 子进程恢复，两轮同事件重放字节/输出一致。"""
    import subprocess, sys
    lib = ProgramLibrary(PROGRAM_DIR)
    defn = {"id": "guard", "fn": "operator.window_guard", "version": "1.0.0",
            "params": {"limit": 10}, "subscribe": [{"stream": "in"}],
            "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": True}}
    plan = compile_plan(defn, streams=STREAMS)
    eng, clock = _engine()
    install_plan(eng, plan, lib, streams=STREAMS)
    eng.publish("in", eng._envelope("Event", "sample", "tester", {"value": 3}, clock[0]))
    eng.deliver()
    eng.snapshot()
    snap_dir = tmp_path / "snaps"
    eng.snapshots.dump(snap_dir)
    script = r'''
import json, sys
from pathlib import Path
from v2.core.compiler import compile_plan
from v2.core.program_runtime import install_plan
from v2.engine.bus import Bus
from v2.engine.engine import Engine
from v2.engine.snapshot import SnapshotStore
from v2.engine.timer import TimerHeap
from v2.resources.program_loader import ProgramLibrary
lib = ProgramLibrary(Path("v2/resources/programs"))
streams = {"in": {"schema": "Sample", "payloadSemantics": "snapshot"},
           "out": {"schema": "SampleOut", "payloadSemantics": "snapshot"}}
defn = {"id": "guard", "fn": "operator.window_guard", "version": "1.0.0",
        "params": {"limit": 10}, "subscribe": [{"stream": "in"}],
        "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": True}}
eng = Engine(Bus(), TimerHeap(), SnapshotStore(), lambda: 0.0)
install_plan(eng, compile_plan(defn, streams=streams), lib, streams=streams)
eng.snapshots = SnapshotStore.load(Path(sys.argv[1]))
eng.restore()
rounds = []
for _ in range(2):
    before = eng.bodies["guard"].snapshot_bytes()
    eng.publish("in", eng._envelope("Event", "sample", "tester", {"value": 4}, 0.0))
    eng.deliver()
    out = eng.bus.streams["out"].drain()
    rounds.append({"state": eng.bodies["guard"].snapshot_bytes().decode(),
                   "out": [{"kind": e.get("kind"), "payload": e.get("payload")} for e in out],
                   "state_changed": before != eng.bodies["guard"].snapshot_bytes()})
print(json.dumps({"rounds": rounds, "tree_digest": eng.snapshots.tree_digest()}, sort_keys=True))
'''
    runs = []
    for _ in range(2):
        cp = subprocess.run([sys.executable, "-c", script, str(snap_dir)], capture_output=True, text=True,
                            cwd=str(Path(__file__).resolve().parents[3]), timeout=60)
        assert cp.returncode == 0, cp.stderr
        runs.append(json.loads(cp.stdout.strip().splitlines()[-1]))
    assert runs[0] == runs[1]
    rounds = runs[0]["rounds"]
    assert len(rounds) == 2 and all(r["state_changed"] for r in rounds)
    assert runs[0]["tree_digest"] == eng.snapshots.tree_digest()
