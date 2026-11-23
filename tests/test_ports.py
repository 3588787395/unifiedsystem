"""M5+ 端口契约测试：端口族注册表、端口推导与匹配、E-PORT-01..17、PortMap 与图端口视图。

分组：
  A 注册表与常量（14 族 / 6 角色 / 推断链）
  B 端口推导（derive_in/out、match 四维、derive_ports）
  C 合法图零误报（DEMO 折叠/展开、BUSINESS、20 模板）
  D E-PORT-01..17 逐条触发与负例（11 在记录侧校验）
  E PortMap 六字段（port_map / validate_port_map / migrate_switch / tools.refactor）
  F 图端口视图（graph_port_view / System.graph()["ports"] / lint 集成）
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.business_graph import build_business_dsl
from config.demo_graph import build_demo_dsl
from config.graph import compile_graph
from config.linter import RULES, lint_graph
from config.patterns import all_patterns
from config.ports import (
    ALERT_STREAMS,
    CONTROL_STREAM,
    DIRECTION_IN,
    DIRECTION_OUT,
    DIRECTION_PAIRED,
    FAMILIES,
    METRIC_PREFIX,
    POOL_DELTA_STREAMS,
    POOL_READ_STREAMS,
    POOL_WRITE_STREAM,
    PORT_MAP_KEYS,
    ROLES,
    ROLE_OBSERVATION,
    ROLE_POOL_READ,
    ROLE_TIMER_IN,
    SEM_INHERIT,
    TIMER_STREAM,
    derive_in_ports,
    derive_out_ports,
    derive_ports,
    graph_port_view,
    infer_family,
    match_ports,
    port_issues,
    port_map,
    validate_port_map,
)
from config.ports import InPort, OutPort
from engine.body import Body
from engine.bus import (
    BUFFER_BOUNDED,
    BUFFER_LATEST,
    ORDER_CAUSAL,
    ORDER_FIFO,
    SEM_COMMAND,
    SEM_DELTA,
    SEM_SNAPSHOT,
    StreamSpec,
)
from engine.time_source import BacktestClock
from run import System
from sdk.composite import CompositeBody
from sdk.refactor import migrate_switch, write_record


# ---- 造物工具 ----
def _spec(name, schema, semantics=SEM_SNAPSHOT, key="subject", order=ORDER_FIFO,
          buffer=BUFFER_BOUNDED):
    return StreamSpec(
        name=name,
        schema=frozenset(schema),
        key=key,
        order=order,
        buffer=buffer,
        semantics=semantics,
    )


def _body(body_id, subscribe=(), produce=(), filters=None, **attrs):
    body = Body(
        id=body_id,
        subscribe=list(subscribe),
        produce=list(produce),
        state={},
        fn=lambda state, event: None,
        filters=dict(filters or {}),
    )
    for name, value in attrs.items():
        setattr(body, name, value)
    return body


def _compiled(streams, bodies, dsl=None, eliminations=None):
    """最小编译图替身：port_issues 只读 streams/bodies/eliminations/dsl/port_decls。"""
    return SimpleNamespace(
        streams=list(streams),
        bodies=list(bodies),
        eliminations=list(eliminations or []),
        dsl=dsl or {"version": "port-test", "streams": [], "bodies": []},
        port_decls=None,
    )


def _node(body_id, ports):
    return {"id": body_id, "type": "demo_sink", "subscribe": [], "produce": [],
            "ports": ports}


def _dsl(nodes):
    return {"version": "port-test", "streams": [], "bodies": list(nodes)}


def _rules(issues):
    return [item["rule"] for item in issues]


class ARegistryTests(unittest.TestCase):
    """A 端口族注册表：14 存族在册、6 角色、方向矩阵与推断链。"""

    def test_fourteen_families_registered(self):
        self.assertTrue({
            "Normal", "Filtered", "Timer", "TimerTrigger", "Control", "Snapshot",
            "Delta", "Command", "PoolRead", "PoolWrite", "PoolCommand", "Metric",
            "Alert", "CrossProcess",
        } <= set(FAMILIES))
        self.assertEqual(len(FAMILIES), 158)

    def test_spec16_family_completeness(self):
        # 末批收口：§16 表 157 名全在册（清单按底稿表序硬编码）＋表外 Control 存族＋len 终态
        names = (
            "Normal", "Filtered", "Keyed", "Ordered", "Causal", "Reliable",
            "BestEffort", "Discardable", "Blocking", "Priority", "Idempotent",
            "Dedup", "RateLimited", "Sampled", "Broadcast", "Anycast", "Barrier",
            "Timer", "TimerTrigger", "TimerUpdate", "TimerCancel", "ClockTick",
            "TimeSource", "GraphVersion", "Config", "ControlAck", "Ack", "Nack",
            "ResyncRequest", "ResyncResponse", "ReplayControl", "BarrierControl",
            "PoolRead", "PoolWrite", "PoolCommand", "PoolSnapshot", "PoolDelta",
            "PoolSorted", "PoolAlert", "PoolCapacity", "PoolPassRate", "PoolResync",
            "LifecycleTransition", "LifecycleCommand", "CandidateAdmit",
            "ResidentExpire", "SectorChange", "Watchlist", "EntityDelta",
            "EntitySnapshot", "EntityRemove", "EntityUpsert", "EntityResync",
            "Snapshot", "Delta", "Command", "MaterializedSnapshot", "DeltaApply",
            "SnapshotRestore", "SnapshotRequest", "SnapshotResponse", "StateDiff",
            "Checkpoint", "VersionMigration", "SchemaMigrate",
            "Shard", "Join", "Fanout", "Fanin", "Router", "Splitter", "Merger",
            "Balancer", "Switch", "Conditional", "GroupForward", "LayerForward",
            "StrategyForward", "StageForward", "PipelineForward",
            "PureOrganizerEliminated",
            "Buffer", "QueueWatermark", "Backpressure", "Batch", "Window", "Delay",
            "Throttle", "Sampler", "Cache", "Retry", "CircuitBreaker", "Timeout",
            "Sequencer", "Parallel", "ConditionalExec", "History", "SnapshotHolder",
            "Counter",
            "Metric", "Attention", "Field", "Health", "Alert", "Audit", "Trace",
            "Log", "Probe", "TCA", "PnL", "RiskMetrics", "Drawdown", "VolTarget",
            "Liquidity", "Correlation", "Exposure", "Compliance", "StressReport",
            "RiskBudget",
            "MarketData", "Fundamental", "AltData", "Macro", "CorporateAction",
            "Calendar", "IndexMembership", "Bar", "Tick", "OrderBookSnapshot",
            "Feature", "Factor", "Signal", "TargetWeight", "Constraint",
            "RiskDecision", "OrderRequest", "OrderState", "ExecutionReport",
            "Fill", "Position", "Cash", "Margin", "AccountRecon", "Performance",
            "Return", "Attribution",
            "CrossProcess", "ProcessBoundary", "Replica", "Migration", "Synthetic",
            "ReplaySource", "SimFill", "StressScenario", "FaultInjection",
            "HealthProbe", "MetricsExport",
        )
        self.assertEqual(len(names), 157)
        self.assertEqual(len(set(names)), 157)
        self.assertTrue(set(names) <= set(FAMILIES))
        self.assertIn("Control", FAMILIES)
        self.assertEqual(len(FAMILIES), 158)

    def test_roles_are_six(self):
        self.assertEqual(ROLES, (
            "Normal", "TimerIn", "PoolRead", "PoolWrite", "Control", "Observation",
        ))

    def test_stream_constants(self):
        self.assertEqual(TIMER_STREAM, "timer.ticks")
        self.assertEqual(CONTROL_STREAM, "ctl")
        self.assertEqual(POOL_WRITE_STREAM, "pool.command")
        self.assertEqual(POOL_READ_STREAMS, ("pool.snapshot", "pool.sorted", "pool.alert"))
        self.assertEqual(POOL_DELTA_STREAMS, ("pool.delta",))
        self.assertEqual(METRIC_PREFIX, "metrics.")
        self.assertEqual(ALERT_STREAMS, ("risk.alert",))

    def test_family_to_dict_complete(self):
        keys = {"name", "direction", "sem", "schema_domain", "allowed_roles",
                "forbidden_roles", "default_match", "linter_rule", "visual_mark"}
        for name, family in FAMILIES.items():
            view = family.to_dict()
            self.assertEqual(set(view), keys, msg=name)
            self.assertEqual(view["name"], name)
            self.assertIn(view["direction"], (DIRECTION_PAIRED, DIRECTION_IN, DIRECTION_OUT))
            self.assertTrue(view["visual_mark"], msg=name)
            self.assertTrue(view["linter_rule"], msg=name)
            for role in view["allowed_roles"] + view["forbidden_roles"]:
                self.assertIn(role, ROLES, msg="%s:%s" % (name, role))

    def test_family_direction_matrix(self):
        self.assertEqual(FAMILIES["Timer"].direction, DIRECTION_IN)
        self.assertEqual(FAMILIES["TimerTrigger"].direction, DIRECTION_OUT)
        for name in ("Normal", "Control", "Delta", "PoolRead", "PoolWrite",
                     "PoolCommand", "Snapshot", "Metric", "Alert", "CrossProcess"):
            self.assertEqual(FAMILIES[name].direction, DIRECTION_PAIRED, msg=name)

    def test_crossprocess_inherits_semantics(self):
        family = FAMILIES["CrossProcess"]
        self.assertEqual(family.sem, SEM_INHERIT)
        self.assertIn("X", family.default_match)

    def test_family_rules_anchored_in_linter(self):
        linter_ids = {rule["id"] for rule in RULES}
        for name, family in FAMILIES.items():
            for rule_id in family.linter_rule:
                self.assertIn(rule_id, linter_ids, msg="%s:%s" % (name, rule_id))
        for index in range(1, 18):
            self.assertIn("E-PORT-%02d" % index, linter_ids)

    def test_infer_family_anchor_chain(self):
        cases = [
            ((TIMER_STREAM, SEM_SNAPSHOT, "in"), "Timer"),
            ((TIMER_STREAM, SEM_SNAPSHOT, "out"), "TimerTrigger"),
            ((CONTROL_STREAM, SEM_COMMAND, "in"), "Control"),
            ((CONTROL_STREAM, SEM_COMMAND, "out"), "Control"),
            ((POOL_WRITE_STREAM, SEM_COMMAND, "in"), "PoolWrite"),
            ((POOL_WRITE_STREAM, SEM_COMMAND, "out"), "PoolCommand"),
            (("pool.snapshot", SEM_SNAPSHOT, "in"), "PoolRead"),
            (("pool.sorted", SEM_SNAPSHOT, "in"), "PoolRead"),
            (("pool.alert", SEM_SNAPSHOT, "in"), "PoolRead"),
            (("pool.delta", SEM_DELTA, "in"), "Delta"),
            (("metrics.pnl", SEM_SNAPSHOT, "in"), "Metric"),
            (("risk.alert", SEM_SNAPSHOT, "in"), "Alert"),
            (("demo.snapshot", SEM_SNAPSHOT, "in"), "Snapshot"),
            (("demo.delta", SEM_DELTA, "in"), "Delta"),
            (("x.y", SEM_DELTA, "in"), "Delta"),
            (("risk.command", SEM_COMMAND, "in"), "Command"),
            (("x.y", SEM_SNAPSHOT, "in"), "Normal"),
        ]
        for (stream, sem, direction), expected in cases:
            self.assertEqual(infer_family(stream, sem, direction), expected,
                             msg="%s/%s/%s" % (stream, sem, direction))


class BDerivationTests(unittest.TestCase):
    """B 端口推导：In/Out 端口切面、四维匹配与端口级边。"""

    def test_derive_in_ports_defaults(self):
        streams = [
            _spec("demo.in", ["a.kind", "b.kind"], order=ORDER_CAUSAL),
            _spec("timer.ticks", ["timer.tick"]),
        ]
        body = _body(
            "demo.x",
            subscribe=["demo.in", "timer.ticks"],
            filters={"demo.in": {"kind": ["a.kind"], "subject": ["src"]}},
        )
        ports = {p.stream: p for p in derive_in_ports(body, {s.name: s for s in streams})}
        demo_port = ports["demo.in"]
        self.assertEqual(demo_port.kinds, frozenset({"a.kind"}))
        self.assertEqual(demo_port.subjects, ("src",))
        self.assertEqual(demo_port.expect_sem, SEM_SNAPSHOT)
        self.assertEqual(demo_port.version_range, ("1",))
        self.assertEqual(demo_port.order_req, "Causal")
        self.assertTrue(demo_port.droppable)
        self.assertEqual(demo_port.family, "Normal")
        self.assertEqual(demo_port.role, "Normal")
        timer_port = ports["timer.ticks"]
        self.assertEqual(timer_port.family, "Timer")
        self.assertEqual(timer_port.role, ROLE_TIMER_IN)

    def test_derive_in_ports_decl_overrides(self):
        streams = [_spec("demo.in", ["a.kind", "b.kind"])]
        body = _body(
            "demo.x",
            subscribe=["demo.in"],
            filters={"demo.in": {"kind": ["a.kind"], "subject": ["src"]}},
        )
        decl = {"in": {"demo.in": {
            "kinds": ["b.kind"],
            "subjects": ["other"],
            "expect_sem": SEM_SNAPSHOT,
            "version_range": ["1", "2"],
            "family": "Delta",
            "role": ROLE_OBSERVATION,
            "droppable": False,
        }}}
        port = derive_in_ports(body, {s.name: s for s in streams}, decl)[0]
        self.assertEqual(port.kinds, frozenset({"b.kind"}))
        self.assertEqual(port.subjects, ("other",))
        self.assertEqual(port.version_range, ("1", "2"))
        self.assertFalse(port.droppable)
        self.assertEqual(port.family, "Delta")
        self.assertEqual(port.role, ROLE_OBSERVATION)

    def test_derive_in_ports_unknown_stream_safe(self):
        port = derive_in_ports(_body("x", subscribe=["ghost.stream"]), {})[0]
        self.assertEqual(port.kinds, frozenset())
        self.assertEqual(port.expect_sem, SEM_SNAPSHOT)
        self.assertEqual(port.key, "subject")
        self.assertEqual(port.family, "Normal")

    def test_derive_out_ports_defaults_and_pool_role(self):
        streams = [_spec("demo.out", ["x.kind"]), _spec("pool.snapshot", ["pool.snapshot"])]
        body = _body("pool.x", produce=["demo.out", "pool.snapshot"], dsl_type="pool")
        ports = {p.stream: p for p in derive_out_ports(body, {s.name: s for s in streams})}
        out_port = ports["demo.out"]
        self.assertEqual(out_port.schema, frozenset({"x.kind"}))
        self.assertEqual(out_port.sem, SEM_SNAPSHOT)
        self.assertEqual(out_port.version, "1")
        self.assertEqual(out_port.pri_class, "")
        self.assertEqual(out_port.family, "Normal")
        pool_port = ports["pool.snapshot"]
        self.assertEqual(pool_port.family, "PoolRead")
        self.assertEqual(pool_port.role, ROLE_POOL_READ)

    def test_match_ports_four_dimensions(self):
        out = OutPort(stream="s.bus", schema=frozenset({"a.kind"}), sem=SEM_SNAPSHOT,
                      version="1")
        base = dict(stream="s.bus", kinds=frozenset({"a.kind"}), subjects=(),
                    expect_sem=SEM_SNAPSHOT, version_range=("1",))
        self.assertEqual(match_ports(out, InPort(**base)), (True, ""))
        self.assertEqual(
            match_ports(out, InPort(**{**base, "stream": "other"})), (False, "S"))
        self.assertEqual(
            match_ports(out, InPort(**{**base, "kinds": frozenset({"zzz"})})), (False, "K"))
        self.assertEqual(
            match_ports(out, InPort(**{**base, "expect_sem": SEM_DELTA})), (False, "M"))
        self.assertEqual(
            match_ports(out, InPort(**{**base, "version_range": ("2",)})), (False, "V"))

    def test_match_ports_inherit_exempts_sem_and_version(self):
        out = OutPort(stream="s.bus", schema=frozenset({"a.kind"}), sem=SEM_SNAPSHOT,
                      version="1")
        inherited = InPort(stream="s.bus", kinds=frozenset({"a.kind"}), subjects=(),
                           expect_sem=SEM_INHERIT, version_range=("9",))
        self.assertEqual(match_ports(out, inherited), (True, ""))

    def test_match_ports_skips_k_when_both_empty(self):
        out = OutPort(stream="s.bus", schema=frozenset(), sem=SEM_SNAPSHOT, version="1")
        empty = InPort(stream="s.bus", kinds=frozenset(), subjects=(),
                       expect_sem=SEM_SNAPSHOT, version_range=("1",))
        self.assertEqual(match_ports(out, empty), (True, ""))

    def test_derive_ports_edges(self):
        streams = [_spec("s.mid", ["m.kind"])]
        compiled = _compiled(
            streams,
            [
                _body("s.prod", produce=["s.mid"]),
                _body("s.cons", subscribe=["s.mid"]),
            ],
        )
        view = derive_ports(compiled)
        self.assertEqual(set(view["bodies"]), {"s.prod", "s.cons"})
        self.assertEqual(len(view["edges"]), 1)
        edge = view["edges"][0]
        self.assertEqual(
            set(edge), {"stream", "from", "to", "family", "valid", "dim"})
        self.assertEqual((edge["stream"], edge["from"], edge["to"], edge["valid"]),
                         ("s.mid", "s.prod", "s.cons", True))


class CLegalGraphTests(unittest.TestCase):
    """C 合法图零误报：真实 DEMO/BUSINESS/20 模板不产 E-PORT 命中。"""

    def test_demo_folded_no_eport(self):
        compiled = compile_graph(build_demo_dsl(), expand=False)
        self.assertEqual(port_issues(compiled), [])

    def test_demo_expanded_no_eport(self):
        compiled = compile_graph(build_demo_dsl(), expand=True)
        self.assertEqual(port_issues(compiled), [])

    def test_business_no_eport(self):
        compiled = compile_graph(build_business_dsl())
        self.assertEqual(port_issues(compiled), [])

    def test_all_patterns_no_eport(self):
        for key, dsl in all_patterns().items():
            compiled = compile_graph(dsl)
            issues = port_issues(compiled)
            self.assertEqual(issues, [], msg="模板 %s 误报: %s" % (key, issues))

    def test_lint_demo_has_no_eport_hits(self):
        dsl = build_demo_dsl()
        report = lint_graph(compile_graph(dsl), dsl=dsl)
        eport = [item for item in report["issues"] if item["rule"].startswith("E-PORT")]
        self.assertEqual(eport, [])


class DEPortRuleTests(unittest.TestCase):
    """D E-PORT-01..17 逐条触发；11 在记录侧（见 E 组）。"""

    def _check(self, compiled, dsl):
        issues = port_issues(compiled, dsl)
        for item in issues:
            self.assertEqual(set(item),
                             {"rule", "level", "body", "stream", "message", "fix"})
            self.assertEqual(item["level"], "error")
            self.assertTrue(item["fix"])
        return issues

    def test_eport01_unknown_or_foreign_stream(self):
        streams = [_spec("s.in", ["a.kind"])]
        bodies = [_body("s.cons", subscribe=["s.in"])]
        dsl = _dsl([_node("s.cons", {"in": {"s.unknown": {"subjects": ["x"]}}})])
        issues = self._check(_compiled(streams, bodies), dsl)
        self.assertEqual(_rules(issues), ["E-PORT-01"])
        self.assertEqual((issues[0]["body"], issues[0]["stream"]), ("s.cons", "s.unknown"))
        # 负例：声明的流已注册且在订阅面内
        ok = _dsl([_node("s.cons", {"in": {"s.in": {"subjects": ["x"]}}})])
        self.assertEqual(self._check(_compiled(streams, bodies), ok), [])

    def test_eport02_kinds_outside_schema(self):
        streams = [_spec("s.in", ["a.kind"])]
        bodies = [_body("s.cons", subscribe=["s.in"])]
        dsl = _dsl([_node("s.cons", {"in": {"s.in": {"kinds": ["bad.kind"]}}})])
        issues = self._check(_compiled(streams, bodies), dsl)
        self.assertEqual(_rules(issues), ["E-PORT-02"])
        ok = _dsl([_node("s.cons", {"in": {"s.in": {"kinds": ["a.kind"]}}})])
        self.assertEqual(self._check(_compiled(streams, bodies), ok), [])
        # filter 结构面：filter.kind 越界同样命中
        bodies_bad = [_body("s.cons", subscribe=["s.in"],
                            filters={"s.in": {"kind": ["bad.kind"]}})]
        issues = self._check(_compiled(streams, bodies_bad), _dsl([]))
        self.assertEqual(_rules(issues), ["E-PORT-02"])

    def test_eport03_expect_sem_mismatch(self):
        streams = [_spec("s.in", ["a.kind"], semantics=SEM_SNAPSHOT)]
        bodies = [_body("s.cons", subscribe=["s.in"])]
        dsl = _dsl([_node("s.cons", {"in": {"s.in": {"expect_sem": SEM_DELTA}}})])
        issues = self._check(_compiled(streams, bodies), dsl)
        self.assertEqual(_rules(issues), ["E-PORT-03"])
        inherit = _dsl([_node("s.cons", {"in": {"s.in": {"expect_sem": SEM_INHERIT}}})])
        self.assertEqual(self._check(_compiled(streams, bodies), inherit), [])

    def test_eport04_version_without_adapter(self):
        streams = [_spec("s.bus", ["a.kind"])]
        bodies = [_body("s.prod", produce=["s.bus"]), _body("s.cons", subscribe=["s.bus"])]
        dsl = _dsl([
            _node("s.prod", {"out": {"s.bus": {"version": "2"}}}),
            _node("s.cons", {"in": {"s.bus": {"version_range": ["1"]}}}),
        ])
        issues = self._check(_compiled(streams, bodies), dsl)
        self.assertEqual(_rules(issues), ["E-PORT-04"])
        self.assertEqual(issues[0]["body"], "s.cons")
        adapted = _dsl([
            _node("s.prod", {"out": {"s.bus": {"version": "2"}}}),
            _node("s.cons", {"in": {"s.bus": {"version_range": ["1"], "adapter": True}}}),
        ])
        self.assertEqual(self._check(_compiled(streams, bodies), adapted), [])

    def test_eport05_partition_key_mismatch(self):
        streams = [_spec("s.in", ["a.kind"], key="subject")]
        bodies = [_body("s.cons", subscribe=["s.in"])]
        dsl = _dsl([_node("s.cons", {"in": {"s.in": {"key": "tenant"}}})])
        issues = self._check(_compiled(streams, bodies), dsl)
        self.assertEqual(_rules(issues), ["E-PORT-05"])
        sharder = _dsl([_node("s.cons", {"in": {"s.in": {"key": "tenant", "sharder": True}}})])
        self.assertEqual(self._check(_compiled(streams, bodies), sharder), [])

    def test_eport06_fifo_on_causal_stream(self):
        streams = [_spec("s.in", ["a.kind"], order=ORDER_CAUSAL)]
        bodies = [_body("s.cons", subscribe=["s.in"])]
        dsl = _dsl([_node("s.cons", {"in": {"s.in": {"order_req": "FIFO"}}})])
        issues = self._check(_compiled(streams, bodies), dsl)
        self.assertEqual(_rules(issues), ["E-PORT-06"])
        ok = _dsl([_node("s.cons", {"in": {"s.in": {"order_req": "Causal"}}})])
        self.assertEqual(self._check(_compiled(streams, bodies), ok), [])

    def test_eport07_droppable_on_latest_stream(self):
        streams = [_spec("s.in", ["a.kind"], buffer=BUFFER_LATEST)]
        bodies = [_body("s.cons", subscribe=["s.in"])]
        dsl = _dsl([_node("s.cons", {"in": {"s.in": {"droppable": False}}})])
        issues = self._check(_compiled(streams, bodies), dsl)
        self.assertEqual(_rules(issues), ["E-PORT-07"])
        ok = _dsl([_node("s.cons", {"in": {"s.in": {"droppable": True}}})])
        self.assertEqual(self._check(_compiled(streams, bodies), ok), [])

    def test_eport08_pool_interface_misuse(self):
        # a) 非池体订阅 pool.command
        streams = [_spec("pool.command", ["pool.command"], semantics=SEM_COMMAND)]
        bodies = [_body("s.user", subscribe=["pool.command"])]
        issues = self._check(_compiled(streams, bodies), _dsl([]))
        self.assertEqual(_rules(issues), ["E-PORT-08"])
        self.assertEqual((issues[0]["body"], issues[0]["stream"]),
                         ("s.user", "pool.command"))
        # 池体合法订阅
        legal = [_body("s.pool", subscribe=["pool.command"], dsl_type="pool")]
        self.assertEqual(self._check(_compiled(streams, legal), _dsl([])), [])
        # b) 池体产出 pool.command
        bad_pool = [_body("s.pool", subscribe=["pool.command"], produce=["pool.command"],
                          dsl_type="pool")]
        issues = self._check(_compiled(streams, bad_pool), _dsl([]))
        self.assertEqual(_rules(issues), ["E-PORT-08"])
        # c) 非池体产出池读流
        read_streams = [_spec("pool.snapshot", ["pool.snapshot"])]
        fake = [_body("s.fake", produce=["pool.snapshot"])]
        issues = self._check(_compiled(read_streams, fake), _dsl([]))
        self.assertEqual(_rules(issues), ["E-PORT-08"])

    def test_eport09_folded_dispatch_mismatch(self):
        streams = [_spec("s.in", ["a.kind"])]
        leaf = SimpleNamespace(id="s.leaf", subscribe=["s.in"])

        def _folded(dispatch, children):
            return _body(
                "s.fold", subscribe=["s.in"], produce=[],
                folded=True, dispatch=dispatch, timer_proxy={}, children=children,
            )

        # a) dispatch kind 不可达
        bodies = [_folded([{"child": "s.leaf", "kinds": ["nope.kind"]}], [leaf])]
        issues = self._check(_compiled(streams, bodies), _dsl([]))
        self.assertEqual(_rules(issues), ["E-PORT-09"])
        self.assertEqual(issues[0]["body"], "s.fold")
        # b) 有订阅子体无路由覆盖
        other = SimpleNamespace(id="s.other", subscribe=[])
        bodies = [_folded([{"child": "s.other", "kinds": ["a.kind"]}], [leaf, other])]
        issues = self._check(_compiled(streams, bodies), _dsl([]))
        self.assertEqual(_rules(issues), ["E-PORT-09"])
        self.assertEqual((issues[0]["body"], issues[0]["stream"]), ("s.fold", "s.leaf"))
        # 负例：全部可路由
        bodies = [_folded([{"child": "s.leaf", "kinds": ["a.kind"]}], [leaf])]
        self.assertEqual(self._check(_compiled(streams, bodies), _dsl([])), [])

    def test_eport10_elimination_inequivalence(self):
        streams = [_spec("s.in", ["a.kind"]), _spec("s.out", ["b.kind"])]
        # a) 等价标记缺失
        record = {"removed": "s.mid", "in_stream": "s.in", "out_stream": "s.out",
                  "rewired": [], "equivalent": False}
        issues = self._check(_compiled(streams, [], eliminations=[record]), _dsl([]))
        self.assertEqual(_rules(issues), ["E-PORT-10"])
        self.assertEqual((issues[0]["body"], issues[0]["stream"]), ("s.mid", "s.in"))
        # b) 重接消费者未订阅
        consumer = _body("s.cons", subscribe=["s.other"])
        record = {"removed": "s.mid", "in_stream": "s.in", "out_stream": "s.out",
                  "rewired": [{"body": "s.cons", "from": "s.out", "to": "s.in"}],
                  "equivalent": True}
        issues = self._check(_compiled(streams, [consumer], eliminations=[record]), _dsl([]))
        self.assertEqual(_rules(issues), ["E-PORT-10"])
        self.assertEqual(issues[0]["body"], "s.cons")
        wired = _body("s.cons", subscribe=["s.in"])
        self.assertEqual(
            self._check(_compiled(streams, [wired], eliminations=[record]), _dsl([])), [])
        # c) 清空流仍有产出
        producer = _body("s.prod", produce=["s.out"])
        record = {"removed": "s.mid", "in_stream": "s.in", "out_stream": "s.out",
                  "rewired": [], "equivalent": True, "stream_cleared": True}
        issues = self._check(_compiled(streams, [producer], eliminations=[record]), _dsl([]))
        self.assertEqual(_rules(issues), ["E-PORT-10"])
        self.assertEqual((issues[0]["body"], issues[0]["stream"]), ("s.prod", "s.out"))

    def test_eport11_is_record_side_only(self):
        # port_issues 永不产出 E-PORT-11；字段完整性由 validate_port_map 判定
        full = {key: {} for key in PORT_MAP_KEYS}
        self.assertEqual(validate_port_map(full), (True, ""))
        self.assertFalse(validate_port_map(None)[0])
        self.assertFalse(validate_port_map("nope")[0])
        self.assertFalse(validate_port_map({})[0])
        missing = {key: {} for key in PORT_MAP_KEYS if key != "version_migration"}
        ok, reason = validate_port_map(missing)
        self.assertFalse(ok)
        self.assertIn("version_migration", reason)
        compiled = compile_graph(build_demo_dsl())
        self.assertNotIn("E-PORT-11", _rules(port_issues(compiled)))

    def test_eport12_unregistered_family(self):
        streams = [_spec("s.in", ["a.kind"])]
        bodies = [_body("s.cons", subscribe=["s.in"])]
        dsl = _dsl([_node("s.cons", {"in": {"s.in": {"family": "Bogus"}}})])
        issues = self._check(_compiled(streams, bodies), dsl)
        self.assertEqual(_rules(issues), ["E-PORT-12"])
        ok = _dsl([_node("s.cons", {"in": {"s.in": {"family": "Delta"}}})])
        self.assertEqual(self._check(_compiled(streams, bodies), ok), [])
        # 批1-批3 新注册名可入 DSL（§16.2-16.10 非 out-only 者作 In 声明，零问题）
        for name in (
            "Keyed", "Ordered", "Causal", "Reliable", "BestEffort", "Discardable",
            "Blocking", "Priority", "Idempotent", "Dedup", "RateLimited", "Sampled",
            "Barrier",
            "TimerUpdate", "TimerCancel", "ClockTick", "GraphVersion", "Config",
            "ControlAck", "Ack", "Nack", "ResyncRequest", "ResyncResponse",
            "ReplayControl", "BarrierControl",
            "PoolSnapshot", "PoolDelta", "PoolSorted", "PoolAlert", "PoolCapacity",
            "PoolPassRate", "PoolResync", "LifecycleTransition", "LifecycleCommand",
            "CandidateAdmit", "ResidentExpire", "SectorChange", "Watchlist",
            "EntityDelta", "EntitySnapshot", "EntityRemove", "EntityUpsert",
            "EntityResync",
            "DeltaApply", "SnapshotRestore", "SnapshotRequest", "SnapshotResponse",
            "StateDiff", "Checkpoint", "VersionMigration", "SchemaMigrate",
            "Shard", "Join", "Fanin", "Merger", "Router", "Switch", "Conditional",
            "GroupForward", "LayerForward", "StrategyForward", "StageForward",
            "PipelineForward", "PureOrganizerEliminated",
            "Buffer", "Backpressure", "Batch", "Window", "Delay", "Throttle",
            "Sampler", "Cache", "Retry", "CircuitBreaker", "Timeout", "Sequencer",
            "Parallel", "ConditionalExec", "History", "SnapshotHolder",
            "Attention", "Field", "Health", "Audit", "Trace", "TCA", "PnL",
            "RiskMetrics", "Drawdown", "VolTarget", "Liquidity", "Correlation",
            "Exposure", "Compliance", "StressReport", "RiskBudget",
            "MarketData", "Fundamental", "AltData", "Macro", "CorporateAction",
            "Calendar", "IndexMembership", "Bar", "Tick", "OrderBookSnapshot",
            "Feature", "Factor", "Signal", "TargetWeight", "Constraint",
            "RiskDecision", "OrderRequest", "OrderState", "ExecutionReport",
            "Fill", "Position", "Cash", "Margin", "AccountRecon", "Performance",
            "Return", "Attribution",
            "ProcessBoundary", "Replica", "Migration", "SimFill", "StressScenario",
            "FaultInjection", "HealthProbe",
        ):
            ok = _dsl([_node("s.cons", {"in": {"s.in": {"family": name}}})])
            self.assertEqual(self._check(_compiled(streams, bodies), ok), [], msg=name)

    def test_eport13_direction_misuse(self):
        # a) 统一体产出 timer.ticks
        streams = [_spec("timer.ticks", ["timer.tick"])]
        bodies = [_body("s.x", produce=["timer.ticks"])]
        issues = self._check(_compiled(streams, bodies), _dsl([]))
        self.assertEqual(_rules(issues), ["E-PORT-13"])
        self.assertEqual(issues[0]["stream"], TIMER_STREAM)
        # b) in-only 族（Timer）声明为 Out 端口
        streams = [_spec("s.out", ["b.kind"])]
        bodies = [_body("s.prod", produce=["s.out"])]
        dsl = _dsl([_node("s.prod", {"out": {"s.out": {"family": "Timer"}}})])
        issues = self._check(_compiled(streams, bodies), dsl)
        self.assertEqual(_rules(issues), ["E-PORT-13"])
        # c) out-only 族（TimerTrigger）声明为 In 端口
        streams = [_spec("s.in", ["a.kind"])]
        bodies = [_body("s.cons", subscribe=["s.in"])]
        dsl = _dsl([_node("s.cons", {"in": {"s.in": {"family": "TimerTrigger"}}})])
        issues = self._check(_compiled(streams, bodies), dsl)
        self.assertEqual(_rules(issues), ["E-PORT-13"])
        # 负例：paired 族双向皆可
        ok = _dsl([_node("s.cons", {"in": {"s.in": {"family": "Delta"}}})])
        self.assertEqual(self._check(_compiled(streams, bodies), ok), [])

    def test_eport14_bidirectional_port(self):
        streams = [_spec("s.in", ["a.kind"])]
        bodies = [_body("s.cons", subscribe=["s.in"])]
        for direction in ("inout", "both"):
            dsl = _dsl([_node("s.cons", {"in": {"s.in": {"direction": direction}}})])
            issues = self._check(_compiled(streams, bodies), dsl)
            self.assertEqual(_rules(issues), ["E-PORT-14"], msg=direction)

    def test_eport15_timerin_without_registration(self):
        streams = [_spec("timer.ticks", ["timer.tick"])]
        # 触发：全量订阅、无注册、无消费面声明
        bodies = [_body("s.x", subscribe=["timer.ticks"])]
        issues = self._check(_compiled(streams, bodies), _dsl([]))
        self.assertEqual(_rules(issues), ["E-PORT-15"])
        self.assertEqual(issues[0]["stream"], TIMER_STREAM)
        # 合法 1：filter 声明 subject 消费面
        bodies = [_body("s.x", subscribe=["timer.ticks"],
                        filters={"timer.ticks": {"subject": ["s.x"]}})]
        self.assertEqual(self._check(_compiled(streams, bodies), _dsl([])), [])
        # 合法 2：展开态子体自带 timer_specs
        bodies = [_body("s.x", subscribe=["timer.ticks"],
                        timer_specs=[{"kind": "x.tick", "interval": 1.0}])]
        self.assertEqual(self._check(_compiled(streams, bodies), _dsl([])), [])
        # 合法 3：端口声明 subjects 消费面
        dsl = _dsl([_node("s.x", {"in": {"timer.ticks": {"subjects": ["s.x"]}}})])
        bodies = [_body("s.x", subscribe=["timer.ticks"])]
        self.assertEqual(self._check(_compiled(streams, bodies), dsl), [])
        # 合法 4：自带 timer_registrations（池体）
        bodies = [_body("s.x", subscribe=["timer.ticks"], dsl_type="pool",
                        timer_registrations=lambda: [
                            {"body_id": "s.x", "kind": "x.tick", "interval": 1.0}])]
        self.assertEqual(self._check(_compiled(streams, bodies), _dsl([])), [])

    def test_eport16_observation_on_bounded(self):
        streams = [_spec("s.in", ["a.kind"], buffer=BUFFER_BOUNDED)]
        bodies = [_body("s.cons", subscribe=["s.in"])]
        # 仅显式声明触发
        self.assertEqual(self._check(_compiled(streams, bodies), _dsl([])), [])
        dsl = _dsl([_node("s.cons", {"in": {"s.in": {"role": "Observation"}}})])
        issues = self._check(_compiled(streams, bodies), dsl)
        self.assertEqual(_rules(issues), ["E-PORT-16"])
        ok = _dsl([_node("s.cons", {"in": {"s.in": {"role": "Normal"}}})])
        self.assertEqual(self._check(_compiled(streams, bodies), ok), [])

    def test_eport17_crossprocess_without_boundary(self):
        streams = [_spec("s.in", ["a.kind"])]
        bodies = [_body("s.cons", subscribe=["s.in"])]
        decl = _node("s.cons", {"in": {"s.in": {"family": "CrossProcess"}}})
        issues = self._check(_compiled(streams, bodies), _dsl([decl]))
        self.assertEqual(_rules(issues), ["E-PORT-17"])
        bounded = _dsl([decl])
        bounded["processes"] = [{"id": "p1"}]
        self.assertEqual(self._check(_compiled(streams, bodies), bounded), [])


class EPortMapTests(unittest.TestCase):
    """E PortMap 六字段与 E-PORT-11 记录侧校验。"""

    def test_port_map_six_keys_and_surfaces(self):
        source = [
            _body("a", subscribe=["s.in"], produce=["s.out"]),
            _body("b", subscribe=["s.out"]),
        ]
        target = [
            _body("a", subscribe=["s.in", "s.extra"], produce=["s.out"]),
            _body("c", subscribe=["s.out"]),
        ]
        entry = port_map(source, target, "promote")
        self.assertEqual(set(entry), set(PORT_MAP_KEYS))
        self.assertEqual(entry["from"]["a"], {"in": ["s.in"], "out": ["s.out"]})
        self.assertEqual(entry["from"]["b"], {"in": ["s.out"], "out": []})
        self.assertEqual(entry["to"]["c"], {"in": ["s.out"], "out": []})
        self.assertIn("s.extra", entry["to"]["a"]["in"])
        self.assertEqual(entry["filter_merge"], {})
        moved = entry["version_migration"]
        self.assertEqual(set(moved), {"s.extra", "s.out"})
        self.assertEqual(moved["s.out"]["in"], {"from": ["b"], "to": ["c"]})
        self.assertEqual(moved["s.out"]["out"], {"from": ["a"], "to": ["a"]})
        self.assertEqual(moved["s.extra"]["default_version"], "1")
        replay = entry["replay_compatibility"]
        self.assertEqual(replay["stable_producers"], ["s.extra", "s.in", "s.out"])
        self.assertEqual(replay["producer_changed"], [])
        self.assertIn("policy", replay)

    def test_port_map_filter_merge_only_differs(self):
        source = [_body("a", subscribe=["s.in"],
                        filters={"s.in": {"kind": ["x"], "subject": ["a"]}})]
        target = [_body("a", subscribe=["s.in"], filters={"s.in": {"kind": ["y"]}})]
        entry = port_map(source, target)
        merge = entry["filter_merge"]
        self.assertEqual(set(merge), {"s.in"})
        self.assertEqual(merge["s.in"]["source"], {"a": ["kind", "subject"]})
        self.assertEqual(merge["s.in"]["target"], {"a": ["kind"]})

    def test_port_map_snapshot_boundary_composite(self):
        leaf = _body("leaf.x", subscribe=["s.in"])
        composite = CompositeBody("comp.x", [leaf], [{"child": "leaf.x"}], folded=True)
        entry = port_map([composite], [leaf], "demote")
        boundary = entry["snapshot_boundary"]
        self.assertEqual(boundary["source"]["composite_parts"], ["comp.x"])
        self.assertEqual(boundary["source"]["leaf_parts"], [])
        self.assertEqual(boundary["target"]["composite_parts"], [])
        self.assertEqual(boundary["target"]["leaf_parts"], ["leaf.x"])
        self.assertTrue(boundary["note"])

    def test_migrate_switch_record_contains_port_map(self):
        folded = compile_graph(build_demo_dsl(), expand=False)
        expanded = compile_graph(build_demo_dsl(), expand=True)
        plan = migrate_switch(
            {body.id: body for body in folded.bodies}, expanded.bodies, [], "promote",
        )
        record = plan["record"]
        entry = record["port_map"]
        for key in PORT_MAP_KEYS:
            self.assertIn(key, entry)
        ok, reason = validate_port_map(entry)
        self.assertTrue(ok, msg=reason)
        with tempfile.TemporaryDirectory() as tmp:
            path = write_record(record, directory=tmp)
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
            ok, reason = validate_port_map(payload["port_map"])
            self.assertTrue(ok, msg=reason)

    def test_refactor_tool_writes_port_map_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "refactor.py"),
                 "promote", "hotspot.score"],
                cwd=tmp,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env={**os.environ, "PYTHONUTF8": "1"},
                timeout=180,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
            self.assertIn("port_map", proc.stdout)
            files = sorted((Path(tmp) / "artifacts" / "refactor")
                           .glob("refactor-promote-*.json"))
            self.assertTrue(files, msg=proc.stdout)
            payload = json.loads(files[-1].read_text(encoding="utf-8"))
            ok, reason = validate_port_map(payload["port_map"])
            self.assertTrue(ok, msg=reason)

    def test_refactor_tool_eport11_guard(self):
        spec = importlib.util.spec_from_file_location(
            "refactor_tool_under_test", str(ROOT / "tools" / "refactor.py"))
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        with mock.patch("sdk.refactor.port_map", lambda *args, **kwargs: {}):
            code = tool.main(["promote", "hotspot.score"])
        self.assertEqual(code, 1)


class FGraphViewTests(unittest.TestCase):
    """F 图端口视图：graph_port_view / System.graph() / lint 集成。"""

    def test_graph_port_view_demo_shape(self):
        compiled = compile_graph(build_demo_dsl(), expand=False)
        view = graph_port_view(compiled)
        # 任务 17 缺口 10：新增 "groups"（A-I 分组，VU-10）——与 System.graph() 同口径
        self.assertEqual(set(view), {"bodies", "edges", "families", "groups", "issues", "summary"})
        self.assertEqual(set(view["families"]), set(FAMILIES))
        self.assertEqual(view["summary"], {
            "families": 158,
            "edges": len(view["edges"]),
            "issues": 0,
        })
        self.assertEqual(view["issues"], [])
        self.assertTrue(view["edges"])
        for edge in view["edges"]:
            self.assertEqual(set(edge), {"stream", "from", "to", "family", "valid", "dim"})
            self.assertIn(edge["family"], FAMILIES)

    def test_system_graph_exposes_ports(self):
        system = System(clock=BacktestClock(0.0), advance_step=1.2)
        graph = system.graph()
        self.assertIn("ports", graph)
        ports = graph["ports"]
        self.assertEqual(set(ports), {"bodies", "edges", "families", "groups", "issues", "summary"})
        self.assertEqual(ports["summary"]["families"], 158)
        self.assertEqual(ports["summary"]["issues"], 0)
        self.assertEqual(len(ports["families"]), 158)

    def test_lint_rules_include_eport(self):
        dsl = build_demo_dsl()
        report = lint_graph(compile_graph(dsl), dsl=dsl)
        ids = [rule["id"] for rule in report["rules"]]
        self.assertEqual(len(ids), 33)
        self.assertEqual(ids[:10], ["L%d" % index for index in range(1, 11)])
        self.assertEqual(ids[10:27], ["E-PORT-%02d" % index for index in range(1, 18)])
        self.assertEqual(ids[27:], ["17.3", "13.5.2", "17.6", "17.10", "17.43", "4.4"])
        self.assertEqual(report["summary"]["errors"], 0)


if __name__ == "__main__":
    unittest.main()
