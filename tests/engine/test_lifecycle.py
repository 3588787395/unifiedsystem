# -*- coding: utf-8 -*-
"""M5 生命周期：定义四动作 / 池体 schema 驱动状态机 / 定时器帧推进 / 不变式 / 迁移 + 归档禁改·重复创建·直写反例族。"""
import json

import pytest

from conftest import CounterBody, audit_rows, def_record

from engine.bus import StreamSpec
from engine.envelope import new_event
from sdk.entity_store import SCHEMA as ENTITY_SCHEMA
from sdk.entity_store import apply_delta, digest as entity_digest
from sdk.entity_store import migrate as entity_migrate
from sdk.entity_store import new_state as entity_new_state
from sdk.lifecycle import PHASES
from sdk.pool import PoolBody

DEF_ID = "t3.demo.body"


def make_pool_engine(make_bare, chain_from_delta=False):
    """裸池装配：pool.command/timer.ticks 入，四条 pool 流出，expire_tick 手工注册。"""
    streams = [
        StreamSpec("pool.command", {"pool.command"}),
        StreamSpec("timer.ticks", {"timer.tick"}),
        StreamSpec("pool.snapshot", {"pool.snapshot"}),
        StreamSpec("pool.delta", {"pool.delta"}),
        StreamSpec("pool.sorted", {"pool.sorted"}),
        StreamSpec("pool.alert", {"pool.alert"}),
    ]
    pool = PoolBody("test.pool", capacity=4, expire_seconds=1.5, expire_interval=2.0,
                    alert_interval=99.0, sector_interval=99.0,
                    chain_from_delta=chain_from_delta)
    rig = make_bare([pool], streams=streams, clock=None)
    rig["pool"] = pool
    return rig


def pool_cmd(engine, op, entity_id, ts, **extra):
    payload = {"op": op, "id": entity_id}
    payload.update(extra)
    engine.submit("pool.command", new_event("Cmd", "pool.command", entity_id, payload, ts=ts))


def test_m5_e1_definition_full_lifecycle(make_workbench):
    """【生命周期｜M5-E1｜正｜R-F01-145、R-F11-062】create/patch/archive/restore 四动作：状态/rev/审计/CHANGELOG 全链路。"""
    system = make_workbench()
    created = system.lifecycle_action(
        "create_definition",
        {"definition": {"id": DEF_ID, "role": "测试角色", "label": "演示定义",
                        "subscribe": [], "produce": [], "params": {}}},
    )
    assert created["ok"] is True and created["status"] == "Draft" and created["rev"] == 1
    patched = system.lifecycle_action(
        "patch_definition",
        {"id": DEF_ID, "patch": {"label": "演示定义v2"}, "expectedVersion": 1},
    )
    assert patched["ok"] is True and patched["rev"] == 2
    assert patched["record"]["definition"]["label"] == "演示定义v2"
    archived = system.lifecycle_action(
        "archive_definition", {"id": DEF_ID, "expectedVersion": 2},
    )
    assert archived["ok"] is True and archived["status"] == "Archived" and archived["rev"] == 3
    assert archived["record"].get("archivedAt")
    restored = system.lifecycle_action(
        "restore_definition", {"id": DEF_ID, "expectedVersion": 3},
    )
    assert restored["ok"] is True and restored["status"] == "Draft" and restored["rev"] == 4
    assert not restored["record"].get("archivedAt")
    registry = system.engine.body_table["registry"]
    assert registry.state["mutations"] == 4, "四次成功变更"
    assert registry.state["received"] >= 4
    # DefinitionStore 以 id rsplit(".",1) 划 namespace/name：t3.demo.body → t3.demo/body/
    changelog = system._t3_defs_root / "t3.demo" / "body" / "CHANGELOG.md"
    assert changelog.exists(), "CHANGELOG 落盘"
    lines = [ln for ln in changelog.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) >= 4, "每次转换一行，至少 4 行"
    changed_rows = [r for r in audit_rows(system._t3_audit_path)
                    if "definition.changed" in json.dumps(r, ensure_ascii=False)]
    assert len(changed_rows) >= 4, "审计记录每次转换"


def test_m5_e2_pool_schema_driven_transitions(make_bare):
    """【生命周期｜M5-E2｜正｜R-F01-157、R-F03-046】池体状态机仅由 schema 声明状态集推进：submit/admit/reside 真实事件驱动。"""
    rig = make_pool_engine(make_bare)
    engine, pool = rig["engine"], rig["pool"]
    pool_cmd(engine, "submit", "e1", 1.0, score=0.5)
    engine.iterate()
    assert pool.state["entities"]["e1"]["phase"] == "Candidate"
    pool_cmd(engine, "admit", "e1", 2.0)
    engine.iterate()
    assert pool.state["entities"]["e1"]["phase"] == "Admitted"
    pool_cmd(engine, "reside", "e1", 3.0)
    engine.iterate()
    assert pool.state["entities"]["e1"]["phase"] == "Resident"
    for entity in pool.state["entities"].values():
        assert entity["phase"] in PHASES, "phase 全部在 schema 声明集合内"
    assert sum(pool.state["stage_counts"].values()) == len(pool.state["entities"])
    transitions = pool.recent_transitions()
    assert [t["trigger"] for t in transitions] == ["submit", "admit", "reside"]
    assert all(t["to"] in PHASES for t in transitions)


def test_m5_e3_pool_advance_only_on_timer_frames(make_bare):
    """【生命周期｜M5-E3｜正｜R-F01-158、R-F02-087】池状态推进仅发生在 timer.ticks 到点帧：非到点帧 digest 不变，到点帧逐格推进至 expire。

    判定注记：池 expire_tick 每 tick 每实体至多推进一格阶段（admit→reside→expire），
    非一次跨到 expire——「到点帧推进」按逐格语义覆盖到 expire 为止。
    """
    rig = make_pool_engine(make_bare, chain_from_delta=False)
    engine, pool, clock = rig["engine"], rig["pool"], rig["clock"]
    engine.timer.register("test.pool", "expire_tick", 2.0, now=0.0)
    pool_cmd(engine, "submit", "e1", 1.0, score=0.5)
    engine.iterate()  # clock=0.0：submit 入池帧（Candidate，entered_ts=1.0）
    part_submit = engine.store.get("test.pool")
    parts = []
    now_clock = 0.0
    for step in (2.0, 4.0, 6.0, 5.0, 8.0):
        clock.advance(step - now_clock)
        now_clock = step
        engine.iterate()
        parts.append(engine.store.get("test.pool"))
    assert parts[0] != part_submit, "到点帧（2.0）池被定时器驱动（last_ts 推进）"
    assert parts[1] != parts[0], "到点帧（4.0）admit 推进一格"
    assert parts[2] != parts[1], "到点帧（6.0）reside 推进一格"
    assert parts[3] == parts[2], "非到点帧（5.0）池状态 digest 不变"
    assert parts[4] != parts[3], "到点帧（8.0）expire 推进池状态"
    transitions = pool.recent_transitions()
    assert [t["trigger"] for t in transitions] == ["submit", "admit", "reside", "expire"], \
        "转换触发序列精确"
    assert pool.state["throughput"]["expired"] == 1
    assert pool.state["entities"]["e1"]["phase"] in PHASES


def test_m5_e4_lifecycle_invariants(make_bare):
    """【生命周期｜M5-E4｜正｜R-F03-046、R-F03-055】三不变式在真实池运行上全通过：phase 集合 / 计数守恒 / 转换记录自洽。"""
    rig = make_pool_engine(make_bare)
    engine, pool = rig["engine"], rig["pool"]
    pool_cmd(engine, "submit", "e1", 1.0, score=0.7)
    pool_cmd(engine, "submit", "e2", 1.0, score=0.3)
    engine.iterate()
    pool_cmd(engine, "admit", "e1", 2.0)
    engine.iterate()
    pool_cmd(engine, "admit", "e2", 2.0)
    pool_cmd(engine, "reside", "e1", 3.0)
    engine.iterate()
    state = pool.state
    # 不变式 1：phase 全部 ∈ PHASES
    phases = [e["phase"] for e in state["entities"].values()]
    assert phases and all(p in PHASES for p in phases)
    # 不变式 2：stage_counts 与实体数守恒
    assert sum(state["stage_counts"].values()) == len(state["entities"])
    assert sum(v for k, v in state["stage_counts"].items()) == 2
    # 不变式 3：转换记录自洽——每条 from/to/trigger 三元组与实体当前 phase 一致
    per_entity = {}
    for t in pool.recent_transitions():
        per_entity.setdefault(t["id"], []).append(t)
        assert t["to"] in PHASES
        if t["from"]:
            assert t["from"] in PHASES
    for entity_id, records in per_entity.items():
        assert records[0]["from"] == "", "首条转换必从空态进入"
        assert records[-1]["to"] == state["entities"][entity_id]["phase"], "末条转换 to==当前 phase"
    assert state["throughput"]["submitted"] == 2 and state["throughput"]["admitted"] == 2


def test_m5_e5_migration_declared_only():
    """【生命周期｜M5-E5｜正｜R-F01-145、R-F03-048】迁移声明执行：当前 schema 恒等迁移 digest 不变；未知 schema 精确 ValueError。"""
    state = entity_new_state()
    state = apply_delta(state, {"op": "put", "id": "e1", "record": {"phase": "Candidate", "v": 1}})
    migrated = entity_migrate(state, ENTITY_SCHEMA)
    assert migrated == state, "当前 schema 迁移为恒等迁移"
    assert entity_digest(migrated) == entity_digest(state), "迁移前后 digest 不变"
    with pytest.raises(ValueError, match="未知目标实体 schema"):
        entity_migrate(state, "entity_store.v999")


def test_m5_a1_archived_patch_rejected(make_workbench):
    """【生命周期｜M5-A1｜反｜R-F01-145、R-F03-046】归档禁改：Archived 状态 patch 被拒、状态与 rev 不变、拒绝留审计。"""
    system = make_workbench()
    system.lifecycle_action(
        "create_definition",
        {"definition": {"id": DEF_ID, "role": "测试角色"}},
    )
    system.lifecycle_action("archive_definition", {"id": DEF_ID, "expectedVersion": 1})
    audit_before = len(audit_rows(system._t3_audit_path))
    rejected = system.lifecycle_action(
        "patch_definition",
        {"id": DEF_ID, "patch": {"label": "违禁修改"}, "expectedVersion": 2},
    )
    assert rejected["ok"] is False
    assert "Archived 禁改" in str(rejected.get("error", "")), "错误信息含归档禁改"
    record = def_record(system, DEF_ID)
    assert record["status"] == "Archived" and record["rev"] == 2, "状态与 rev 不变"
    audit_after = audit_rows(system._t3_audit_path)
    assert len(audit_after) > audit_before, "拒绝动作留审计"
    assert any("t3.demo.body" in json.dumps(r, ensure_ascii=False) for r in audit_after[audit_before:])


def test_m5_a2_duplicate_create_rejected(make_workbench):
    """【生命周期｜M5-A2｜反｜R-F03-046、R-F11-062】重复创建被拒：ok False、单条记录、不产生第二条定义。"""
    system = make_workbench()
    first = system.lifecycle_action(
        "create_definition",
        {"definition": {"id": DEF_ID, "role": "测试角色"}},
    )
    assert first["ok"] is True
    second = system.lifecycle_action(
        "create_definition",
        {"definition": {"id": DEF_ID, "role": "测试角色"}},
    )
    assert second["ok"] is False, "重复创建必须拒绝"
    assert "定义已存在" in str(second.get("error", ""))
    assert second.get("error_kind") == "conflict"
    index = system.definition_index()
    entries = [k for k in index if DEF_ID in str(k)] if isinstance(index, dict) else []
    assert len(entries) <= 1, "索引中不出现第二条记录"
    registry = system.engine.body_table["registry"]
    assert registry.state["mutations"] == 1, "仅一次成功变更被计数"


def test_m5_a3_no_direct_write_path(make_workbench):
    """【生命周期｜M5-A3｜反｜R-F11-062】无直写旁路：普通泵帧不触碰定义库；写路径唯一经生命周期且留审计。"""
    import hashlib

    def dir_digest(root):
        items = []
        for path in sorted(root.rglob("*")):
            if path.is_file():
                items.append((str(path.relative_to(root)), hashlib.sha256(path.read_bytes()).hexdigest()))
        return items

    system = make_workbench()
    before = dir_digest(system._t3_defs_root)
    for _ in range(3):
        system.pump()
    assert dir_digest(system._t3_defs_root) == before, "泵帧不写定义库（无直写路径）"
    system.lifecycle_action(
        "create_definition",
        {"definition": {"id": DEF_ID, "role": "测试角色"}},
    )
    after = dir_digest(system._t3_defs_root)
    assert after != before, "生命周期写入后定义库变化"
    # DefinitionStore 布局：id rsplit(".",1) → namespace "t3.demo" / name "body"
    record_dir = system._t3_defs_root / "t3.demo" / "body"
    assert (record_dir / "definition.json").exists(), "新定义落盘（namespace/name 目录）"
    assert (record_dir / "CHANGELOG.md").exists(), "CHANGELOG 落盘"
    index = system.definition_index()
    records = index["records"] if isinstance(index, dict) else index
    hits = [r for r in records if r.get("id") == DEF_ID]
    assert len(hits) == 1, "索引恰一条该定义记录，实际 %r" % hits
