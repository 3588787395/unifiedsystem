"""M4 测试：DSL 类型系统、结构 linter L1–L10 + 端口契约 E-PORT-01..17、模式库、纯组织消除与设计时 API。"""

from __future__ import annotations

import json
import linecache
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.demo_graph import DEMO_DSL
from config.graph import CompiledGraph, compile_graph, eliminate_pure_bodies
from config.linter import lint_graph
from config.patterns import all_patterns, build_category, pattern_summary
from config.typesystem import validate_dsl_types
from engine.body import Body
from engine.bus import EventBus, StreamSpec
from engine.core import Engine
from engine.envelope import new_event
from engine.store import StateStore
from engine.time_source import BacktestClock
from engine.trace import TraceRecorder
from run import System
from sdk.container import ConfigError

# 2026-11-24 更新（任务 6 R1 单一数据通道）：engine/core.py 新增 metrics_stream
# 参数与 _publish_metrics/_flush_metrics 尾排（2 hunk +66 行，spec 6.9④），
# 引擎行数基线 1156 → 1222。
ENGINE_LINE_BASELINE = 1222
# M5 业务链路新基线：run.py --once 默认跑 120 帧业务图（因子横截面 z-score 后更新）
# 2026-11-08 更新：组合权重按阶段变化去重、持仓盯市、绩效按日收盘采样后重算；
# 再次更新：绩效统一体计数改名 valuation_updates（原 fills 语义错误），digest 随状态 schema 变化
# 2026-11-09 更新：四个热主体接线 formulas 公式库（动量 rolling_roc(6)、波动率
# rolling_std(5)、双均线双 rolling_mean + prev 槽位、权重主体状态新增周期
# family_d 优化字段与 risk_weight advisory 载荷），状态 schema 变化 → digest 更新
# 2026-11-15 更新：任务 11 段 3 落地 F-POS/F-PERF 九算子（position.margin/reconciler/
# corporate_action/multi_account＋perf.attribution/tca/monitor/health/exporter），
# 图新增九体九流，状态 schema 变化 → digest 更新
# 2026-12-05 更新（任务 8 P8/H24 三视图体入册）：view.dashboard/log/dynamic_graph
# 三体入 store（指标看板/审计日志/行情动态图状态），状态 schema 变化 → digest 更新
DIGEST_BASELINE = "ccd579a682718f4026ff2982638a9e4deaabe7e54e69dcd1a4765cd5bb097d4f"


def _stream(name, schema, semantics="Snapshot", capacity=64):
    return {
        "name": name,
        "schema": list(schema),
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": semantics,
        "capacity": capacity,
    }


def _dsl(streams, bodies):
    return {"version": "m4-test", "streams": list(streams), "bodies": list(bodies)}


def _sink(body_id, subscribe):
    return {
        "id": body_id,
        "type": "demo_sink",
        "subscribe": list(subscribe),
        "produce": [],
    }


def _pool_dsl(capacity=5, chain_from_delta=False, subscribe=None):
    """池模板：容量/链式参数可调，便于 L5/L9 用例。"""
    subs = list(subscribe or ("pool.command", "timer.ticks"))
    return _dsl(
        [
            _stream("pool.command", ["pool.command"], "Command", 32),
            _stream("pool.snapshot", ["pool.snapshot"], "Snapshot", 32),
            _stream("pool.delta", ["pool.delta"], "Delta"),
            _stream("pool.sorted", ["pool.sorted"], "Snapshot", 32),
            _stream("pool.alert", ["pool.alert"], "Snapshot", 32),
            _stream("timer.ticks", ["timer.tick"]),
        ],
        [
            {
                "id": "pool.only",
                "type": "pool",
                "subscribe": subs,
                "produce": ["pool.snapshot", "pool.delta", "pool.sorted", "pool.alert"],
                "params": {"capacity": capacity, "expire_seconds": 4.0, "chain_from_delta": chain_from_delta},
            }
        ],
    )


def _register_timers(engine):
    for body in engine.body_table.values():
        regs = []
        if hasattr(body, "timer_registrations"):
            regs.extend(list(body.timer_registrations()))
        if not regs:
            for spec in getattr(body, "timer_specs", None) or []:
                regs.append(
                    {
                        "body_id": body.id,
                        "kind": spec.get("kind"),
                        "interval": spec.get("interval", 1.0),
                        "end_time": spec.get("end_time"),
                    }
                )
        for reg in regs:
            engine.timer.register(reg["body_id"], reg["kind"], reg["interval"], reg.get("end_time"))


def _run_dsl(dsl, eliminate=False, frames=2):
    """编译、装配、注入一条来源事件并推进 frames 帧。"""
    compiled = compile_graph(dsl, eliminate_pure=eliminate)
    bus = EventBus()
    for spec in compiled.streams:
        bus.add_stream(spec)
    trace = TraceRecorder()
    engine = Engine(compiled.bodies, bus, StateStore(), trace_sink=trace, clock=BacktestClock(0.0))
    _register_timers(engine)
    producers = {name for body in compiled.bodies for name in body.produce}
    source = next((spec.name for spec in compiled.streams if spec.name not in producers), None)
    if source is not None:
        spec = next(item for item in compiled.streams if item.name == source)
        kind = sorted(spec.schema)[0]
        engine.submit(
            source,
            new_event("Evt", kind, "600000.SH", {"n": 3, "subject": "600000.SH"}, ts=0.0),
        )
    for _ in range(frames):
        engine.clock.advance(1.0)
        engine.iterate()
    return compiled, trace.snapshot()["events"]


def _manual_body(state, out_kinds):
    body = Body(
        id="pure.x",
        subscribe=["p.in"],
        produce=["p.out"],
        state=dict(state),
        fn=lambda current, events: (current, []),
    )
    body.forward_only = True
    body.out_kinds = list(out_kinds)
    return body


def _manual_compiled(bodies):
    return CompiledGraph(
        version="manual",
        streams=[
            StreamSpec("p.in", ["p.in"], capacity=8),
            StreamSpec("p.out", ["p.kind"], capacity=8),
        ],
        bodies=list(bodies),
        issues=[],
        source_subscriptions={},
    )


def _long_fn():
    """构造 >200 行源代码函数，使 inspect.getsource 可读取。"""
    filename = "<m4-long-fn>"
    source = (
        "def long_fn(state, events):\n"
        + "    value = 1\n" * 210
        + "    return state, []\n"
    )
    linecache.cache[filename] = (len(source), None, source.splitlines(True), filename)
    namespace = {}
    exec(compile(source, filename, "exec"), namespace)
    return namespace["long_fn"]


class TypeSystemTests(unittest.TestCase):
    """T1–T5 配置期类型校验。"""

    def test_demo_dsl_has_zero_errors(self):
        issues = validate_dsl_types(DEMO_DSL)
        errors = [item for item in issues if item["level"] == "error"]
        self.assertEqual(errors, [])

    def test_missing_schema_raises(self):
        dsl = _dsl(
            [{"name": "s", "semantics": "Snapshot", "order": "FIFO", "buffer": "Bounded", "capacity": 8}],
            [_sink("s.sink", ["s"])],
        )
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_bad_semantics_raises(self):
        dsl = _dsl([_stream("s", ["s"], semantics="Bogus")], [_sink("s.sink", ["s"])])
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_duplicate_stream_raises(self):
        dsl = _dsl([_stream("s", ["s"]), _stream("s", ["s"])], [_sink("s.sink", ["s"])])
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_unknown_type_raises(self):
        dsl = _dsl([_stream("s", ["s"])], [{"id": "bad", "type": "nope", "subscribe": ["s"], "produce": []}])
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dangling_subscribe_raises(self):
        dsl = _dsl([_stream("s", ["s"])], [_sink("s.sink", ["missing"])])
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_pool_capacity_zero_raises(self):
        with self.assertRaises(ConfigError):
            compile_graph(_pool_dsl(capacity=0))

    def test_materializer_snapshot_input_raises(self):
        dsl = _dsl(
            [
                _stream("in.snap", ["in.snap"], "Snapshot"),
                _stream("out.snap", ["out.snap"], "Snapshot"),
            ],
            [
                {
                    "id": "m.bad",
                    "type": "materializer",
                    "subscribe": ["in.snap"],
                    "produce": ["out.snap"],
                    "params": {
                        "input_stream": "in.snap",
                        "output_stream": "out.snap",
                        "out_kind": "out.snap",
                    },
                }
            ],
        )
        with self.assertRaises(ConfigError):
            compile_graph(dsl)


class LinterBasicsTests(unittest.TestCase):
    """规则表恒为 L1–L10 + E-PORT-01..17 + 设计规范负面规则 17.3/13.5.2/17.6/17.10/17.43（任务 17 缺口 11）+ 模块开关 4.4（v4.0）且摘要计数自洽。"""

    def test_rules_always_in_order(self):
        compiled = compile_graph(DEMO_DSL)
        report = lint_graph(compiled, dsl=DEMO_DSL)
        expected = (
            ["L%d" % i for i in range(1, 11)]
            + ["E-PORT-%02d" % i for i in range(1, 18)]
            + ["17.3", "13.5.2", "17.6", "17.10", "17.43", "4.4"]
        )
        self.assertEqual([rule["id"] for rule in report["rules"]], expected)
        self.assertEqual(report["summary"]["rules"], 33)
        for rule in report["rules"]:
            self.assertIn("title", rule)
            self.assertIn("level", rule)
            self.assertIn("description", rule)
            self.assertIsInstance(rule["hits"], list)

    def test_summary_counts_match_issues(self):
        compiled = compile_graph(DEMO_DSL)
        report = lint_graph(compiled, dsl=DEMO_DSL)
        errors = sum(1 for item in report["issues"] if item["level"] == "error")
        warnings = sum(1 for item in report["issues"] if item["level"] == "warning")
        self.assertEqual(report["summary"]["errors"], errors)
        self.assertEqual(report["summary"]["warnings"], warnings)
        self.assertEqual(report["thresholds"], {"children": 5, "fn_lines": 200, "subscriptions": 8})


class PureNodeRuleTests(unittest.TestCase):
    """L1/L2：纯组织节点不得有本层 state 或产出 kind。"""

    def test_l1_l2_hit_with_fix(self):
        compiled = _manual_compiled([_manual_body({"counter": 1}, ["p.kind"])])
        report = lint_graph(compiled, dsl=None)
        l1 = [item for item in report["issues"] if item["rule"] == "L1"]
        l2 = [item for item in report["issues"] if item["rule"] == "L2"]
        self.assertTrue(l1 and l1[0]["level"] == "error")
        self.assertTrue(l1[0]["fix"])
        self.assertTrue(l2 and l2[0]["level"] == "error")
        self.assertIn("纯组织只转发", l2[0]["fix"])
        self.assertIn("pure.x", report["rules"][0]["hits"])


class TimerRuleTests(unittest.TestCase):
    """L3：同一 (body_id, kind) 重复注册必须命中。"""

    def test_duplicate_timer_registration_hits(self):
        dsl = _dsl(
            [_stream("x.in", ["x.in"]), _stream("timer.ticks", ["timer.tick"])],
            [
                {
                    "id": "x.group",
                    "type": "composite",
                    "folded": True,
                    "subscribe": [],
                    "produce": [],
                    "children": [_sink("x.leaf", ["x.in"])],
                    "dispatch": [{"child": "x.leaf"}],
                    "timers": [
                        {"child": "x.leaf", "kind": "tick", "interval": 1.0},
                        {"child": "x.leaf", "kind": "tick", "interval": 2.0},
                    ],
                }
            ],
        )
        report = lint_graph(compile_graph(dsl), dsl=dsl)
        hits = [item for item in report["issues"] if item["rule"] == "L3"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["level"], "error")
        self.assertIn("tick", hits[0]["message"])


class FoldRuleTests(unittest.TestCase):
    """L4：折叠 dispatch 缺失与 timers 悬空子体。"""

    def test_missing_dispatch_hits(self):
        dsl = _dsl(
            [_stream("x.in", ["x.in"])],
            [
                {
                    "id": "x.group",
                    "type": "composite",
                    "folded": True,
                    "subscribe": [],
                    "produce": [],
                    "children": [_sink("x.leaf", ["x.in"])],
                    "dispatch": [],
                }
            ],
        )
        report = lint_graph(compile_graph(dsl), dsl=dsl)
        hits = [item for item in report["issues"] if item["rule"] == "L4" and item["body"] == "x.group"]
        self.assertTrue(hits)
        self.assertIn("x.leaf", hits[0]["message"])

    def test_timer_points_to_missing_child(self):
        dsl = _dsl(
            [_stream("x.in", ["x.in"]), _stream("timer.ticks", ["timer.tick"])],
            [
                {
                    "id": "x.group",
                    "type": "composite",
                    "folded": True,
                    "subscribe": [],
                    "produce": [],
                    "children": [_sink("x.leaf", ["x.in"])],
                    "dispatch": [{"child": "x.leaf"}],
                    "timers": [{"child": "ghost", "kind": "tick", "interval": 1.0}],
                }
            ],
        )
        report = lint_graph(compile_graph(dsl), dsl=dsl)
        hits = [item for item in report["issues"] if item["rule"] == "L4" and item["level"] == "error"]
        self.assertTrue(hits)
        self.assertIn("ghost", hits[0]["message"])


class SchemaRuleTests(unittest.TestCase):
    """L5：物化 Delta→Snapshot、池链订阅、阈值信号 Command。"""

    def test_pool_chain_without_delta_subscription_hits(self):
        dsl = _pool_dsl(capacity=5, chain_from_delta=True, subscribe=("pool.command", "timer.ticks"))
        compiled = compile_graph(dsl)
        report = lint_graph(compiled, dsl=dsl)
        hits = [item for item in report["issues"] if item["rule"] == "L5"]
        self.assertTrue(hits)
        self.assertIn("chain_from_delta", hits[0]["message"])

    def test_materializer_snapshot_input_raises(self):
        dsl = _dsl(
            [
                _stream("in.snap", ["in.snap"]),
                _stream("out.snap", ["out.snap"]),
            ],
            [
                {
                    "id": "m.bad",
                    "type": "materializer",
                    "subscribe": ["in.snap"],
                    "produce": ["out.snap"],
                    "params": {
                        "input_stream": "in.snap",
                        "output_stream": "out.snap",
                        "out_kind": "out.snap",
                    },
                }
            ],
        )
        with self.assertRaises(ConfigError):
            compile_graph(dsl)


class PromotionTests(unittest.TestCase):
    """L6：子体数 / fn 行数 / 订阅数阈值提示。"""

    def test_six_children_promotion(self):
        streams = [_stream("m.in", ["m.in"])]
        children = [_sink("m.leaf%d" % i, ["m.in"]) for i in range(6)]
        dsl = _dsl(
            streams,
            [
                {
                    "id": "m.group",
                    "type": "composite",
                    "folded": True,
                    "subscribe": [],
                    "produce": [],
                    "children": children,
                    "dispatch": [{"child": child["id"]} for child in children],
                }
            ],
        )
        report = lint_graph(compile_graph(dsl), dsl=dsl)
        row = [item for item in report["promotions"] if item["body"] == "m.group"]
        self.assertTrue(row)
        self.assertEqual(row[0]["children"], 6)
        self.assertGreater(len(row[0]["reasons"]), 0)

    def test_subscription_threshold_promotion(self):
        names = ["sub%d" % i for i in range(10)]
        dsl = _dsl([_stream(name, [name]) for name in names], [_sink("s.many", names)])
        report = lint_graph(compile_graph(dsl), dsl=dsl)
        row = [item for item in report["promotions"] if item["body"] == "s.many"]
        self.assertTrue(row)
        self.assertEqual(row[0]["subscriptions"], 10)
        self.assertTrue(any("订阅数" in reason for reason in row[0]["reasons"]))

    def test_long_fn_promotion(self):
        fn = _long_fn()
        body = Body(id="long.body", subscribe=[], produce=[], state={}, fn=fn)
        compiled = CompiledGraph(
            version="manual",
            streams=[StreamSpec("p.in", ["p.in"], capacity=8)],
            bodies=[body],
            issues=[],
            source_subscriptions={},
        )
        report = lint_graph(compiled, dsl=None)
        row = [item for item in report["promotions"] if item["body"] == "long.body"]
        self.assertTrue(row)
        self.assertGreater(row[0]["fn_lines"], 200)


class StreamRuleTests(unittest.TestCase):
    """L7：悬空引用 error 与无生产者 warning。"""

    def test_undeclared_subscribe_raises(self):
        dsl = _dsl([_stream("s", ["s"])], [_sink("s.sink", ["ghost"])])
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_no_producer_warning_on_demo(self):
        report = lint_graph(compile_graph(DEMO_DSL), dsl=DEMO_DSL)
        hits = [item for item in report["issues"] if item["rule"] == "L7" and "无生产者" in item["message"]]
        self.assertTrue(hits)
        self.assertIn("demo.in", [item["body"] for item in hits])


class PoolCapacityTests(unittest.TestCase):
    """L9：池容量上限。"""

    def test_capacity_over_limit_hits(self):
        dsl = _pool_dsl(capacity=200)
        report = lint_graph(compile_graph(dsl), dsl=dsl)
        hits = [item for item in report["issues"] if item["rule"] == "L9"]
        self.assertTrue(hits)
        self.assertEqual(hits[0]["level"], "error")

    def test_capacity_zero_raises(self):
        with self.assertRaises(ConfigError):
            compile_graph(_pool_dsl(capacity=0))


class PayloadRuleTests(unittest.TestCase):
    """L10：out_kinds 归属与池四读接口。"""

    def test_out_kind_outside_schema_raises(self):
        dsl = _dsl(
            [_stream("s.in", ["s.in"]), _stream("s.out", ["other.kind"])],
            [
                {
                    "id": "s.scan",
                    "type": "hotspot_scan",
                    "subscribe": ["s.in"],
                    "produce": ["s.out"],
                }
            ],
        )
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_pool_four_read_kinds_pass(self):
        dsl = _pool_dsl(capacity=5)
        compiled = compile_graph(dsl)
        report = lint_graph(compiled, dsl=dsl)
        pool = [body for body in compiled.bodies if body.id == "pool.only"][0]
        self.assertEqual(set(pool.out_kinds), {"pool.snapshot", "pool.delta", "pool.sorted", "pool.alert"})
        l10 = [item for item in report["issues"] if item["rule"] == "L10" and "缺少读接口" in item["message"]]
        self.assertEqual(l10, [])


class ForwarderTests(unittest.TestCase):
    """纯组织转发体保留信封字段，编译期可消除且外部行为等价。"""

    def test_forward_preserves_envelope(self):
        _, events = _run_dsl(build_category("A"))
        forwarded = [item for item in events if item.get("stream") == "a.mid"]
        self.assertTrue(forwarded)
        record = forwarded[0]
        self.assertEqual(record["kind"], "a.in")
        self.assertEqual(record["subject"], "600000.SH")
        self.assertEqual(record["cat"], "Evt")
        self.assertEqual(record["envelope"]["payload"], {"n": 3, "subject": "600000.SH"})
        self.assertEqual(record["envelope"]["ts"], 0.0)

    def test_eliminate_pure_bodies_rewires_downstream(self):
        compiled = compile_graph(build_category("A"))
        kept, records = eliminate_pure_bodies(compiled.bodies)
        ids = [body.id for body in kept]
        self.assertNotIn("a.group", ids)
        mapper = [body for body in kept if body.id == "a.map"][0]
        self.assertEqual(mapper.subscribe, ["a.in"])
        self.assertEqual(len(records), 1)
        record = records[0]
        for key in ("removed", "in_stream", "out_stream", "rewired", "equivalent", "reason"):
            self.assertIn(key, record)
        self.assertEqual(record["removed"], "a.group")
        self.assertEqual(record["in_stream"], "a.in")
        self.assertEqual(record["out_stream"], "a.mid")
        self.assertEqual(record["rewired"], [{"body": "a.map", "from": "a.mid", "to": "a.in"}])
        self.assertTrue(record["equivalent"])

    def test_elimination_keeps_external_kind_sequence(self):
        dsl = build_category("A")
        _, before_events = _run_dsl(dsl, eliminate=False)
        compiled, after_events = _run_dsl(dsl, eliminate=True)
        before = [item["kind"] for item in before_events if item.get("stream") == "a.out"]
        after = [item["kind"] for item in after_events if item.get("stream") == "a.out"]
        self.assertEqual(before, after)
        ids = [body.id for body in compiled.bodies]
        self.assertNotIn("a.group", ids)
        self.assertIn("a.map", ids)
        self.assertIn("a.sink", ids)
        self.assertEqual(len(compiled.eliminations), 1)


class PatternTests(unittest.TestCase):
    """模式库 9 类 + 11 域全部可编译、可跑 2 帧。"""

    def test_all_patterns_compile_lint_and_run(self):
        patterns = all_patterns()
        self.assertEqual(len(patterns), 20)
        for key, dsl in patterns.items():
            compiled = compile_graph(dsl)
            report = lint_graph(compiled, dsl=dsl)
            self.assertEqual(report["summary"]["errors"], 0, msg="模板 %s 存在 linter error: %s" % (
                key, report["issues"]))
            _run_dsl(dsl)
        summary = pattern_summary()
        self.assertEqual(len(summary["categories"]), 9)
        self.assertEqual(len(summary["domains"]), 11)
        self.assertEqual([item["category"] for item in summary["categories"]], list("ABCDEFGHI"))


class ToolTests(unittest.TestCase):
    """tools/lint.py 子进程巡检与报告落盘。"""

    def test_lint_tool_exit_zero_and_report(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "lint.py")],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "PYTHONUTF8": "1"},
            timeout=120,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
        report_path = ROOT / "artifacts" / "linter" / "report.json"
        self.assertTrue(report_path.exists())
        payload = json.loads(report_path.read_text(encoding="utf-8"))
        for key in ("demo", "patterns", "eliminations", "summary"):
            self.assertIn(key, payload)
        self.assertGreaterEqual(len(payload["patterns"]), 20)


class SystemViewTests(unittest.TestCase):
    """System.lint() 与 /api/graph linter 摘要。"""

    def test_lint_view_exposes_all_sections(self):
        system = System(clock=BacktestClock(0.0), advance_step=1.2)
        lint = system.lint()
        for key in ("rules", "issues", "summary", "promotions", "eliminations", "patterns", "thresholds"):
            self.assertIn(key, lint)
        self.assertEqual(len(lint["rules"]), 33)  # v4.0 模块开关规则 4.4 追加（32→33）
        self.assertEqual(lint["summary"]["errors"], 0)
        self.assertEqual(len(lint["patterns"]["categories"]), 9)
        self.assertEqual(len(lint["patterns"]["domains"]), 11)
        graph = system.graph()
        self.assertIn("linter", graph)
        self.assertIn("errors", graph["linter"])
        self.assertIn("warnings", graph["linter"])

    def test_once_digest_matches_baseline(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "run.py"), "--once"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "PYTHONUTF8": "1"},
            timeout=120,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
        lines = [line.strip() for line in proc.stdout.splitlines() if line.startswith("digest=")]
        self.assertTrue(lines)
        self.assertEqual(lines[-1].split("=", 1)[1], DIGEST_BASELINE)

    def test_engine_line_budget_unchanged(self):
        total = sum(
            len(path.read_text(encoding="utf-8").splitlines())
            for path in sorted((ROOT / "engine").glob("*.py"))
        )
        self.assertEqual(total, ENGINE_LINE_BASELINE)


if __name__ == "__main__":
    unittest.main()
