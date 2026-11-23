# -*- coding: utf-8 -*-
"""v3-6 P0-3 任务 2.6/2.8：M11 ControlEvent 契约与 AST 保障（MF-R3-2）。

Control 事件域（v3-6 §1.4）：/api/control 的 enable/disable/hot_update 不再
直改 System 字段，而是 post_control_event → sys.control 流（信封 cat=Ctrl、
kind=sys.control、subject=<target>、payload={target, action, payload,
expectedVersion}、meta={module: control, source: workbench}）；sys.control
未声明时懒注册（Latest 缓冲 + Command 语义 + 容量 64）。旧动作（pause/
resume/step/interval，ui/app.js 既有调用）经 legacy_control 兼容垫片。
AST 断言（MF-R3-2）：/api/control POST 分支不得出现 system.paused/
interval/window 属性访问——分支只发事件 + 委派。
"""

from __future__ import annotations

import ast
import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run
from engine.time_source import BacktestClock

_RUN_SOURCE = Path(run.__file__).read_text(encoding="utf-8")
_RUN_TREE = ast.parse(_RUN_SOURCE)

FORBIDDEN_ATTRS = ("paused", "interval", "window")


def _stream(name, schema, buffer="Bounded", semantics="Snapshot", capacity=8):
    return {
        "name": name,
        "schema": list(schema),
        "key": "subject",
        "order": "FIFO",
        "buffer": buffer,
        "semantics": semantics,
        "capacity": capacity,
    }


def _control_dsl(sink_modules=None, second_sink=False):
    """控制面最小图：sink（可关 control）+ TimerControlBody 必需系统流。"""
    dsl = {
        "version": "v1",
        "name": "control_events",
        "streams": [
            _stream("sys.control", ["sys.control"], buffer="Latest",
                    semantics="Command", capacity=64),
            _stream("timer.ticks", ["timer.tick"], capacity=64),
            _stream("ctl", ["ctrl.timer.register", "ctrl.graph.switch"],
                    semantics="Command", capacity=32),
        ],
        "bodies": [
            {"id": "sink", "type": "demo_sink",
             "subscribe": ["sys.control"], "produce": []},
        ],
    }
    if sink_modules is not None:
        dsl["bodies"][0]["modules"] = dict(sink_modules)
    if second_sink:
        dsl["bodies"].append(
            {"id": "sink_off", "type": "demo_sink",
             "subscribe": ["sys.control"], "produce": [],
             "modules": {"control": False}})
    return dsl


def make_system(dsl):
    return run.System(
        interval=0.02,
        dsl=copy.deepcopy(dsl),
        clock=BacktestClock(0.0),
        advance_step=1.2,
    )


class _StubHandler:
    """只提供 _api 所需面的桩：system + _read_json + _json。"""

    def __init__(self, system, payload):
        self.system = system
        self._payload = payload
        self.responses = []

    def _read_json(self):
        return dict(self._payload)

    def _json(self, status, data):
        self.responses.append((status, data))


def _find_api_control_branch():
    for node in ast.walk(_RUN_TREE):
        if not isinstance(node, ast.If):
            continue
        constants = {
            sub.value for sub in ast.walk(node.test)
            if isinstance(sub, ast.Constant) and isinstance(sub.value, str)
        }
        if "/api/control" in constants and "POST" in constants:
            return node
    raise AssertionError("run.py 未找到 /api/control POST 分支")


def _branch_nodes(branch):
    """分支（条件 + 本体）全部 AST 节点；不含 elif 链的后续分支。"""
    nodes = []
    stack = [branch.test] + list(branch.body)
    while stack:
        node = stack.pop()
        nodes.append(node)
        stack.extend(ast.iter_child_nodes(node))
    return nodes


class PostControlEventContractTests(unittest.TestCase):
    """post_control_event 契约：信封返回值、动作校验、懒注册、计数与遥测。"""

    def test_post_returns_envelope_contract(self):
        system = make_system(_control_dsl())
        result = system.post_control_event("sink", "disable")
        self.assertTrue(result["ok"])
        self.assertEqual("sys.control", result["stream"])
        self.assertEqual("sys.control", result["kind"])
        self.assertEqual("sink", result["target"])
        self.assertEqual("disable", result["action"])
        self.assertEqual(1, result["control_events"])
        self.assertIsInstance(result["event_id"], str)
        self.assertIsInstance(result["seq"], int)

    def test_invalid_action_raises_value_error(self):
        system = make_system(_control_dsl())
        with self.assertRaises(ValueError) as ctx:
            system.post_control_event("sink", "explode")
        message = str(ctx.exception)
        self.assertIn("explode", message)
        self.assertIn("enable", message, "可用动作集列入报错")
        self.assertIn("hot_update", message)

    def test_lazy_registers_sys_control_on_undeclared_dsl(self):
        dsl = _control_dsl()
        dsl["streams"] = [s for s in dsl["streams"] if s["name"] != "sys.control"]
        dsl["bodies"][0]["subscribe"] = []  # 未声明流不得被订阅（T2）
        system = make_system(dsl)
        self.assertNotIn("sys.control", system.bus.streams())
        result = system.post_control_event("sink", "hot_update")
        self.assertTrue(result["ok"], "未声明 sys.control 时懒注册后照常投递")
        self.assertIn("sys.control", system.bus.streams())
        self.assertEqual(1, len(system.bus.peek("sys.control")))

    def test_counter_accumulates_and_telemetry_exposes(self):
        system = make_system(_control_dsl())
        system.post_control_event("sink", "disable")
        system.post_control_event("sink", "enable")
        result = system.post_control_event("sink", "hot_update")
        self.assertEqual(3, result["control_events"])
        self.assertEqual(3, system.telemetry()["control_events"])


class ControlEventEnvelopeTests(unittest.TestCase):
    """事件信封字段（v3-6 §1.4）：cat/kind/subject/payload/meta。"""

    def test_event_envelope_fields(self):
        system = make_system(_control_dsl())
        system.post_control_event(
            "sink", "hot_update", {"patch": {"k": 1}}, expected_version=7)
        events = system.bus.peek("sys.control")
        self.assertEqual(1, len(events))
        event = events[0]
        self.assertEqual("Ctrl", event.cat)
        self.assertEqual("sys.control", event.kind)
        self.assertEqual("sink", event.subject)
        self.assertEqual(
            {"target": "sink", "action": "hot_update",
             "payload": {"patch": {"k": 1}}, "expectedVersion": 7},
            event.payload)
        self.assertEqual(
            {"module": "control", "source": "workbench"}, event.meta)


class ControlEventDeliveryTests(unittest.TestCase):
    """行为面：control=off 的体不被接线；control=on 的体收到投递的事件。"""

    def test_control_on_body_receives_posted_event(self):
        system = make_system(_control_dsl())
        self.assertIn("sink", system.engine.subscription_table["sys.control"])
        system.post_control_event("sink", "disable")
        system.step()
        sink = system.engine.body_table["sink"]
        self.assertEqual(1, sink.state["count"], "control=on 体收到 Control 事件")

    def test_control_off_body_not_wired_to_sys_control(self):
        system = make_system(_control_dsl(sink_modules={"control": False}))
        sink = system.engine.body_table["sink"]
        self.assertEqual([], sink.subscribe, "M11=off 不接线 sys.control")
        self.assertNotIn("sink", system.engine.subscription_table["sys.control"])
        system.post_control_event("sink", "disable")
        system.step()
        self.assertEqual(0, sink.state["count"], "control=off 体不收 Control 事件")

    def test_only_wired_bodies_receive_posted_event(self):
        system = make_system(_control_dsl(second_sink=True))
        system.post_control_event("sink", "disable")
        system.step()
        self.assertEqual(
            1, system.engine.body_table["sink"].state["count"], "开态体收到")
        self.assertEqual(
            0, system.engine.body_table["sink_off"].state["count"], "关态体零投递")


class ApiControlHandlerTests(unittest.TestCase):
    """/api/control POST 分支：转投 ControlEvent / 委派旧动作 / 未知动作 400。"""

    def _call_api(self, system, payload):
        stub = _StubHandler(system, payload)
        run.WorkbenchHandler._api(stub, "POST", "/api/control")
        self.assertEqual(1, len(stub.responses), "分支恰好应答一次")
        return stub.responses[0]

    def test_api_control_posts_control_event(self):
        system = make_system(_control_dsl())
        status, data = self._call_api(
            system, {"action": "disable", "target": "sink"})
        self.assertEqual(200, status)
        self.assertTrue(data["ok"])
        self.assertEqual("disable", data["action"])
        self.assertEqual(1, data["control_events"])
        self.assertEqual(1, len(system.bus.peek("sys.control")))
        self.assertEqual(1, system.telemetry()["control_events"])

    def test_api_control_legacy_action_delegates(self):
        system = make_system(_control_dsl())
        status, data = self._call_api(system, {"action": "pause"})
        self.assertEqual(200, status)
        self.assertTrue(data["ok"])
        self.assertTrue(data["paused"], "旧动作经 legacy_control 垫片生效")

    def test_api_control_unknown_action_answers_400(self):
        system = make_system(_control_dsl())
        status, data = self._call_api(system, {"action": "bogus"})
        self.assertEqual(400, status)
        self.assertIn("error", data)


class ApiControlAstGuardTests(unittest.TestCase):
    """MF-R3-2 AST 保障：分支不出现 paused/interval/window 属性访问。"""

    def test_api_control_branch_has_no_direct_system_field_access(self):
        branch = _find_api_control_branch()
        offenders = [
            node.attr for node in _branch_nodes(branch)
            if isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_ATTRS
        ]
        self.assertEqual([], offenders,
                         "/api/control 分支不得直改 paused/interval/window")

    def test_api_control_branch_posts_event_and_delegates_legacy(self):
        branch = _find_api_control_branch()
        called = {
            node.func.attr for node in _branch_nodes(branch)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        }
        self.assertIn("post_control_event", called, "分支转投 ControlEvent")
        self.assertIn("legacy_control", called, "分支委派旧动作垫片")
        self.assertIn("_read_json", called)


if __name__ == "__main__":
    unittest.main()
