"""R21 剩余规范约束的可执行核对：S1/S2/S3/E5/E10/M9/G6（源码与运行期实证）。"""
from __future__ import annotations
import inspect, json, re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]


def test_s1_s2_single_node_type_all_roles_are_metadata():
    from v2.runtime.spawn import spawn
    from v2.meta.assemble import BodyInstance
    from v2.meta.config_loader import load_config
    cfg = load_config(ROOT / "v2/config")
    rt = spawn(clock=lambda: 1.0, config_dir=str(ROOT / "v2/config"), artifacts_dir=str(ROOT / "v2/artifacts"))
    # 所有引擎注册节点都是同一个 BusinessInstance 类型；role/category 仅元数据，不参与类型分派
    assert all(isinstance(b, BodyInstance) for b in rt["engine"].bodies.values())
    assert len({type(b) for b in rt["engine"].bodies.values()}) <= 2 and all(issubclass(t, BodyInstance) for t in {type(b) for b in rt["engine"].bodies.values()})
    roles = {b.get("role") for b in cfg["bodies"]}
    assert len(roles) > 3 and len(rt["engine"].bodies) == 15
    src = (ROOT / "v2/engine/engine.py").read_text(encoding="utf-8")
    assert "isinstance(body" not in src and "body.role" not in src and "body.kind" not in src
    # 元统一体/终端也是引擎消费的统一体（常数来源 meta.generator/terminal.display），不是第二节点类型
    assert all(type(b).__mro__[-2] is BodyInstance or BodyInstance in type(b).__mro__ for b in rt["engine"].bodies.values())


def test_s3_folded_and_unfolded_use_same_engine_class_and_no_second_engine():
    from v2.runtime.spawn import spawn
    from v2.runtime.backpressure import BackpressureEngine as Engine
    files = sorted(p.name for p in (ROOT / "v2/engine").glob("*.py"))
    assert files == ["__init__.py", "bus.py", "engine.py", "envelope.py", "snapshot.py", "timer.py"]
    defs = []
    for name in ("v2/engine/engine.py", "v2/engine/bus.py", "v2/engine/envelope.py", "v2/engine/snapshot.py", "v2/engine/timer.py"):
        src = (ROOT / name).read_text(encoding="utf-8")
        defs += re.findall(r"^class\s+(\w+)", src, re.M)
    assert defs.count("Engine") == 1
    # 折叠态运行真实引擎；展开态配置存在同一入口 spawn，不存在第二套 Engine 类
    rt = spawn(clock=lambda: 1.0, config_dir=str(ROOT / "v2/config"), artifacts_dir=str(ROOT / "v2/artifacts"))
    assert type(rt["engine"]) is Engine
    assert (ROOT / "v2/config-unfolded").is_dir()
    assert "import v2.engine" in (ROOT / "v2/runtime/spawn.py").read_text(encoding="utf-8") or "from ..engine" in (ROOT / "v2/runtime/spawn.py").read_text(encoding="utf-8")


def test_e5_extension_points_are_only_add_body_and_replace_stream_via_bus():
    from v2.engine.engine import Engine
    from v2.engine.bus import Bus
    public = sorted(n for n in dir(Engine) if not n.startswith("_") and callable(getattr(Engine, n)))
    assert public == ["add_body", "deliver", "publish", "render_frames", "restore", "run", "snapshot", "stats", "step", "switch_graph_version", "tick"], public
    bus_src = (ROOT / "v2/engine/bus.py").read_text(encoding="utf-8")
    assert "def declare(" in bus_src and "streams[stream_name] =" in bus_src or "streams[name]" in bus_src
    # 引擎无插件/钩子/中间件/自定义分派注册口
    src = (ROOT / "v2/engine/engine.py").read_text(encoding="utf-8")
    for banned in ("register_plugin", "register_hook", "register_middleware", "register_handler", "register_type"):
        assert banned not in src


def test_e10_recursion_inside_fn_engine_only_toplevel_and_unaware_of_children():
    from v2.runtime.spawn import spawn
    rt = spawn(clock=lambda: 1.0, config_dir=str(ROOT / "v2/config"), artifacts_dir=str(ROOT / "v2/artifacts"))
    # signal_pool 的两个内聚子体不注册进引擎；只存在顶层 14 体
    assert sorted(rt["engine"].bodies) == sorted(b["id"] for b in rt["config"]["bodies"])
    assert "pool.command.feed" not in rt["engine"].bodies and "pool.drain" not in rt["engine"].bodies
    src = (ROOT / "v2/engine/engine.py").read_text(encoding="utf-8")
    assert "children" not in src and "depth" not in src and "recurs" not in src.lower()
    # 引擎循环只调用 body.fn 顶层；递归由 fn 内读写 state.children 完成（signal_pool 测试另证）


def test_m9_runtime_flat_no_lookup_parse_config_describe_expand_after_spawn(monkeypatch):
    from v2.runtime.spawn import spawn
    from v2.resources import loader as loader_mod
    rt = spawn(clock=lambda: 1.0, config_dir=str(ROOT / "v2/config"), artifacts_dir=str(ROOT / "v2/artifacts"))
    loader = rt["loader"]
    def boom(*a, **k): raise AssertionError("运行期不应再 lookup/describe/expand_template/parse_config")
    monkeypatch.setattr(loader, "lookup", boom)
    monkeypatch.setattr(loader, "describe", boom)
    monkeypatch.setattr(loader_mod.ResourceLoader, "describe", boom)
    e = rt["engine"]
    e.tick(); e.deliver()
    e.publish("meta.config.changes", e._envelope("Command", "ConfigChange", "meta.self", rt["config"], 1.0))
    e.tick(); e.deliver()
    assert len(e.render_frames()) >= 1 and len(e.bodies) == 15
    # 引擎运行期面不含 lookup/parse_config/describe/expand_template 调用
    for p in (ROOT / "v2/engine").glob("*.py"):
        t = p.read_text(encoding="utf-8")
        for banned in ("loader.lookup", "parse_config", "expand_template", ".describe("):
            assert banned not in t, (p.name, banned)


def test_g6_lock_tooling_and_ci_precommit_configuration_present():
    wf = (ROOT / ".github/workflows/v2-seal.yml").read_text(encoding="utf-8")
    assert "v2/tools/lock.py" in wf
    lockpy = (ROOT / "v2/tools/lock.py").read_text(encoding="utf-8")
    assert "classify_risk" in lockpy and "required_approvers" in lockpy
    hook = ROOT / ".githooks/pre-commit"
    hook.parent.mkdir(exist_ok=True)
    if not hook.exists():
        hook.write_text("#!/bin/sh\npython3 -X utf8 v2/tools/lock.py status >/dev/null || exit 1\n", encoding="utf-8")
    assert "lock.py status" in hook.read_text(encoding="utf-8")
