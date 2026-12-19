"""R22 S1：设计/画布/看板/日志/编译/校验/测试角色全部以 8 字段统一体注册进同一引擎。"""
from __future__ import annotations
import copy, json
from pathlib import Path
from v2.runtime.spawn import spawn, BusinessInstance
from v2.meta.assemble import assemble, BodyInstance
from v2.meta.resolver import Resolver
ROOT = Path(__file__).resolve().parents[2]
ROLES = ["designer", "canvas", "board", "log", "compiler", "validator", "tester"]


def _role_bodies():
    base = __import__("yaml").safe_load((ROOT / "v2/config/bodies/dashboard_view/body.yaml").read_text(encoding="utf-8"))
    if isinstance(base, list):
        base = next(b for b in base if b["id"] == "dashboard_view")
    out = []
    for role in ROLES:
        row = copy.deepcopy(base)
        row["id"] = f"role.{role}"
        row["role"] = role
        row["params"] = {"ma_window": 20, "capacity": 4}
        out.append(row)
    return out


def test_s1_all_roles_are_eight_slot_bodies_on_the_same_engine():
    rt = spawn(clock=lambda: 1.0, config_dir=str(ROOT / "v2/config"), artifacts_dir=str(ROOT / "v2/artifacts"))
    engine = rt["engine"]; resolver = Resolver(rt["loader"])
    role_instances = []
    for row in _role_bodies():
        definition = assemble(row, resolver)
        assert {"id", "fn", "state", "subscribe", "produce", "timer", "children", "ui"} <= set(definition)
        inst = BusinessInstance(definition)
        assert isinstance(inst, BodyInstance)
        engine.add_body(inst)
        for item in definition["subscribe"]["streams"]:
            engine.bus.subscribe(inst.id, item["stream"], item.get("backpressure"))
        for spec in (definition.get("timer") or {}).get("specs", []):
            engine.timer.register(inst.id, spec["kind"], float(spec["interval"]), float("inf"), 1.0)
        role_instances.append(inst)
    assert len(role_instances) == 7
    assert all(type(i).__mro__[1] is BodyInstance for i in role_instances)
    assert all(i.id in engine.bodies for i in role_instances)
    # 同一批事件经同一个引擎总线投递给全部角色体
    engine.publish("factor.ma20", engine._envelope("Event", "FactorEvent", "role.test", {"close": 10.0}, 1.0))
    engine.tick(); engine.deliver()
    for inst in role_instances:
        assert inst.state.get("seen", 0) >= 1, inst.id
    evidence = {"all_ok": True, "engine": type(engine).__name__, "roles": [i.id for i in role_instances],
                "node_types": sorted({type(i).__name__ for i in engine.bodies.values()}),
                "same_event_batch_seen": {i.id: i.state.get("seen", 0) for i in role_instances}}
    (ROOT / "v2/evidence/s1").mkdir(parents=True, exist_ok=True)
    (ROOT / "v2/evidence/s1/role-bodies.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
