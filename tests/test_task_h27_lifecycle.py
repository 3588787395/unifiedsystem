# -*- coding: utf-8 -*-
"""任务 11（P11/H27/B-2，doc B:73）：体级 init/destroy 生命周期钩子（方案 b）。

审核锚（audit :49）：§1.1 生命周期 init/step/snapshot/restore/destroy。
方案 b 终局（spec §4-1）：init 于 config/graph.py ensure_skeleton 装配每体
后逐体调用；destroy 于 run.py 关闭路径逐体调用；engine/ 零改动。
doc 锚：B:73 lifecycle: init | step | snapshot | restore | destroy（可选实现）；
B:35 自描述生命周期（由自身声明——钩子＝体属性，同 fn/snapshot_parts 先例）；
B:30 自运行（fn 即可运行——方案 a 引擎调用块已裁定排除）。

判据对照（tasks.md:150-155）：
G1 判据 1：声明 init 的体装配后、首次 fn 前被调用恰一次（时序断言）；
G2 判据 2：关闭路径声明 destroy 的体被调用恰一次，未声明者零调用；
G3 判据 3：声明 init 缺钩子 → ConfigError＋体 id 定位；
G4 判据 4：方案 b 附加 git diff HEAD -- engine/ | grep -c '^@@' → 0
   （git 口径由 lead 复核；组内可执行替代面＝引擎源不含钩子接线字面）；
G5 判据 5：全量测试回归绿（电池跑，注释载；基线 2173 只增不减）。

口径：init/destroy 恰一次按体实例计（重编译/切换产生新实例各自装配）；
restore_snapshots 不重建实例故不重触发 init；run_once（--once）非关闭路径
不接 shutdown（范围裁决，lead 补记）；step/snapshot/restore 三钩子不在本
任务（既有 fn/snapshot_parts/restore_snapshots 已覆盖另一半语义）；
BUSINESS_DSL 94 体零 lifecycle 声明——能力落位非存量迁移。
"""

import copy
import unittest
from pathlib import Path

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError, compile_graph, ensure_skeleton
from engine.envelope import new_event
from engine.time_source import BacktestClock
from run import System

ROOT = Path(__file__).resolve().parent.parent


def _stream(name, schema):
    return {
        "name": name,
        "schema": schema,
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 8,
    }


def _hook_dsl(lifecycle=None):
    """最小双体图：mapper→sink；sink 可选声明 contract.lifecycle（任务 11 载具）。"""
    sink = {
        "id": "sink.hook",
        "type": "demo_sink",
        "subscribe": ["t"],
        "produce": [],
    }
    if lifecycle is not None:
        sink["contract"] = {"lifecycle": dict(lifecycle)}
    return {
        "version": "v1",
        "name": "生命周期钩子测试",
        "streams": [_stream("s", ["demo.in"]), _stream("t", ["demo.mapped"])],
        "bodies": [
            {"id": "src", "type": "demo_mapper", "subscribe": ["s"], "produce": ["t"]},
            sink,
        ],
    }


def _sink_node(body_id, lifecycle=None):
    """demo_sink 节点：订阅 h27.t（自定义流，全新 id 零碰撞），可选声明钩子。"""
    node = {
        "id": body_id,
        "type": "demo_sink",
        "subscribe": ["h27.t"],
        "produce": [],
    }
    if lifecycle is not None:
        node["contract"] = {"lifecycle": dict(lifecycle)}
    return node


def _dsl_with(*sinks):
    """System 装载基底：BUSINESS_DSL 深拷贝＋h27.t 流＋钩子 sink。

    System 构造手装平台体（sys.timer.control 订阅 ctl 等）要求平台流
    全声明——BUSINESS_DSL streams 已含（ctl :24）；追加流/体全新命名
    零碰撞；94 体零 lifecycle 声明（零触发）恰为门控回归面。
    """
    dsl = copy.deepcopy(BUSINESS_DSL)
    dsl["streams"].append(_stream("h27.t", ["h27.tick"]))
    dsl["bodies"].extend(sinks)
    return dsl


def _body(compiled, body_id):
    return next(body for body in compiled.bodies if body.id == body_id)


class InitHookTimingTests(unittest.TestCase):
    """G1 判据 1：声明 init 的体装配后、首次 fn 前恰一次（时序断言）。"""

    def test_init_called_during_compile_before_first_fn(self):
        system = System(
            clock=BacktestClock(0.0), advance_step=1.2,
            dsl=_dsl_with(_sink_node("h27.sink", {"init": True})),
        )
        sink = system.engine.body_table["h27.sink"]
        self.assertEqual(1, sink.init_calls)  # 装配期恰一次（任何 pump 前）
        self.assertEqual(["init"], sink.lifecycle_order)
        order = sink.lifecycle_order
        real_fn = sink.fn

        def wrapped(state, events):
            order.append("fn")
            return real_fn(state, events)

        sink.fn = wrapped
        system.bus.push(
            "h27.t",
            new_event("Evt", "h27.tick", "h27.src", {"n": 1, "subject": "h27.src"}),
        )
        system.pump()
        # 记录序：init 居首（装配先于一切派发），首次 fn 已发生且在其后。
        self.assertEqual("init", order[0])
        self.assertIn("fn", order)
        self.assertLess(order.index("init"), order.index("fn"))
        self.assertEqual(1, sink.init_calls)  # fn 之后 init 不重触发

    def test_init_once_per_instance_on_recompile(self):
        first = compile_graph(_hook_dsl({"init": True}))
        second = compile_graph(_hook_dsl({"init": True}))
        body_first = _body(first, "sink.hook")
        body_second = _body(second, "sink.hook")
        self.assertIsNot(body_first, body_second)  # 重编译产生新实例
        self.assertEqual(1, body_first.init_calls)
        self.assertEqual(1, body_second.init_calls)  # 各自装配各自恰一次

    def test_init_sentinel_idempotent_repeat_ensure_skeleton(self):
        compiled = compile_graph(_hook_dsl({"init": True}))
        sink = _body(compiled, "sink.hook")
        node = {
            "id": "sink.hook",
            "type": "demo_sink",
            "subscribe": ["t"],
            "produce": [],
            "contract": {"lifecycle": {"init": True}},
        }
        ensure_skeleton(sink, node)
        ensure_skeleton(sink, node)  # 重复装配：实例哨兵防双触发
        self.assertEqual(1, sink.init_calls)

    def test_lifecycle_other_keys_inert(self):
        compiled = compile_graph(
            _hook_dsl({"draft": True, "init": False, "destroy": False})
        )
        sink = _body(compiled, "sink.hook")
        self.assertEqual(
            {"draft": True, "init": False, "destroy": False},
            sink.contract["lifecycle"],  # 惰性透传原样（D1）
        )
        self.assertFalse(hasattr(sink, "init_calls"))  # 假值/无关键零触发
        self.assertFalse(hasattr(sink, "destroy_calls"))


class DestroyHookShutdownTests(unittest.TestCase):
    """G2 判据 2：关闭路径声明 destroy 恰一次，未声明者零调用。"""

    def test_destroy_called_once_via_shutdown(self):
        system = System(
            clock=BacktestClock(0.0), advance_step=1.2,
            dsl=_dsl_with(
                _sink_node("h27.sink.a", {"destroy": True}),
                _sink_node("h27.sink.b"),
            ),
        )
        self.assertEqual([], system.shutdown())  # 正常关停零错误
        body_a = system.engine.body_table["h27.sink.a"]
        body_b = system.engine.body_table["h27.sink.b"]
        self.assertEqual(1, body_a.destroy_calls)  # 声明体恰一次
        # B 有 destroy 体方法而无声明——属性存在不触发（最强门控形式）。
        self.assertFalse(hasattr(body_b, "destroy_calls"))

    def test_shutdown_idempotent_double_call(self):
        system = System(
            clock=BacktestClock(0.0), advance_step=1.2,
            dsl=_dsl_with(
                _sink_node("h27.sink.a", {"destroy": True}),
                _sink_node("h27.sink.b"),
            ),
        )
        system.shutdown()
        system.shutdown()  # 双调：实例哨兵防重
        self.assertEqual(1, system.engine.body_table["h27.sink.a"].destroy_calls)

    def test_destroy_error_does_not_block_others(self):
        system = System(
            clock=BacktestClock(0.0), advance_step=1.2,
            dsl=_dsl_with(
                _sink_node("h27.sink.a", {"destroy": True}),
                _sink_node("h27.sink.b", {"destroy": True}),
                _sink_node("h27.sink.c"),
            ),
        )
        body_a = system.engine.body_table["h27.sink.a"]

        def boom():
            raise RuntimeError("boom-destroy")

        body_a.destroy = boom  # 单体抛错
        errors = system.shutdown()
        self.assertEqual(1, len(errors))  # 收集 A 的错误
        self.assertEqual("h27.sink.a", errors[0][0])
        self.assertIn("boom-destroy", errors[0][1])
        # A 抛错不阻断遍历：B（同声明的正常体）照常恰一次。
        self.assertEqual(1, system.engine.body_table["h27.sink.b"].destroy_calls)
        # C 有方法无声明：门控零调用。
        self.assertFalse(
            hasattr(system.engine.body_table["h27.sink.c"], "destroy_calls")
        )
        # 失败体哨兵未置位：再次 shutdown 可重试（B 成功哨兵已置不重调）。
        errors_again = system.shutdown()
        self.assertEqual(1, len(errors_again))
        self.assertEqual(1, system.engine.body_table["h27.sink.b"].destroy_calls)


class InitConfigErrorTests(unittest.TestCase):
    """G3 判据 3：声明 init 而体缺钩子 → ConfigError＋体 id 定位。"""

    def test_declared_init_missing_hook_config_error(self):
        dsl = _hook_dsl({"init": True})
        # 载具换成 DemoMapper（无 init 体方法）：src 节点声明 init。
        dsl["bodies"][0]["contract"] = {"lifecycle": {"init": True}}
        with self.assertRaises(ConfigError) as ctx:
            compile_graph(dsl)
        message = str(ctx.exception)
        self.assertIn("src", message)  # 体 id 定位
        self.assertIn("lifecycle.init", message)  # 声明面措辞
        self.assertIn("init", message)


class DestroyAssemblyCheckTests(unittest.TestCase):
    """D4（超卡面强化，供审计裁）：声明 destroy 而体缺钩子 → 装配期 ConfigError。

    关闭时才炸是最坏时机；装配期对称检查与 init 同风格（错误文案镜像
    fn 错误族）。
    """

    def test_declared_destroy_missing_hook_config_error(self):
        dsl = _hook_dsl({"destroy": True})
        dsl["bodies"][0]["contract"] = {"lifecycle": {"destroy": True}}
        with self.assertRaises(ConfigError) as ctx:
            compile_graph(dsl)
        message = str(ctx.exception)
        self.assertIn("src", message)
        self.assertIn("lifecycle.destroy", message)


class PlanBEngineZeroDiffTests(unittest.TestCase):
    """G4 判据 4：方案 b 引擎零改动。

    git 口径：git diff HEAD -- engine/ | grep -c '^@@' → 0（lead 复核）。
    可执行替代面：钩子接线与装配漏斗字面不进 engine/ 源（B:30 自运行——
    引擎只调 fn，调用点在装配/关闭层）。
    """

    def test_engine_sources_free_of_hook_wiring(self):
        for path in sorted((ROOT / "engine").glob("*.py")):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn(
                "_run_lifecycle_init", text, "%s 引用了装配 init 钩子" % path.name
            )
            self.assertNotIn(
                "_check_lifecycle_destroy", text, "%s 引用了 destroy 检查" % path.name
            )
            self.assertNotIn(
                "ensure_skeleton", text, "%s 引用了装配漏斗" % path.name
            )


if __name__ == "__main__":
    unittest.main()
