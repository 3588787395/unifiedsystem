"""自由设计工作台（任务 1/2/3/4/5）测试：资源目录视图、模板 DSL、事件字典、延迟统一体、环检测、免挂载校验、表达式求值、YAML 编解码与设计稿版本管理。

任务 1：config/designer.py 的 catalog_view/events_of/timer_kinds/template_dsl 聚合正确性
与确定性；任务 2：bodies/delay.py 的帧批延迟精确性、保序保字段、keep_kinds 过滤、
DSL 接入（compile_graph + 引擎装配）与既有图零改动；任务 3：detect_cycles 的体级
环检测（自实现 Tarjan SCC／自环／delay 豁免／复合体边界——内部子体互连不成顶层
环）、validate_design 免挂载校验管线（编译失败降级不抛异常）与 compile_view 编译
产物视图（七表＋执行计划，expand/eliminate_pure 直通编译）；任务 4：eval_expression
表达式控制台安全求值（算术/嵌套字段访问/白名单函数/危险拒绝清单/友好错误消息/
结果 JSON 可序列化）与 config/yaml_codec.py 最小 YAML 子集编解码（模板图
round-trip 幂等、类型保真、特殊字符、tab/歧义缩进/裸词/未闭合引号严格解析）；
任务 5：publish_design/list_designs/rollback 设计稿版本链（tempdir 隔离、审计字段
齐全、digest 校验、篡改检测、真实 artifacts 零污染）、System.apply_design 挂载
语义（好图整体重建生效、坏图保留运行系统）与 record_refactor/list_refactors
重构日志（design- 前缀、ts 降序、与既有 refactor-expand-* 隔离、kind 文件名净化）。
"""

from __future__ import annotations

import copy
import datetime
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bodies.delay import DelayBody
from config.business_graph import BUSINESS_DSL, build_business_dsl
from config.catalog import CARDS, COLUMNS
from config.demo_graph import DEMO_DSL, build_demo_dsl
from config.designer import (
    COMMON_DOMAIN,
    DEFAULT_DESIGN_DIR,
    DEFAULT_REFACTOR_DIR,
    DOMAIN_TITLES,
    TYPE_META,
    VALID_DOMAINS,
    catalog_view,
    compile_view,
    detect_cycles,
    eval_expression,
    events_of,
    list_designs,
    list_refactors,
    publish_design,
    publish_with_refactors,
    record_refactor,
    rollback,
    template_dsl,
    timer_kinds,
    validate_design,
)
from config.graph import (
    INTERNAL_STREAMS,
    TYPE_FACTORIES,
    ConfigError,
    compile_graph,
)
from config.ports import FAMILIES, FAMILY_GROUPS
from config.yaml_codec import dsl_to_yaml, yaml_to_dsl
from engine.envelope import new_event
from engine.time_source import BacktestClock
from run import System
from sdk.refactor import SEMANTIC_DIFF

META_FIELDS = (
    "label",
    "domain",
    "role",
    "params",
    "subscribe_hint",
    "produce_hint",
    "desc",
)


def _event(kind, subject, n, ts=1.0):
    """构造带可辨识 payload/meta 的测试事件。"""
    return new_event(
        "Evt",
        kind,
        subject,
        {"n": n, "subject": subject},
        {"origin": "test"},
        ts=ts,
    )


def _pump(body, batches):
    """按帧批直接泵体函数：每个事件列表是一次 fn 调用（一帧）。"""
    state = copy.deepcopy(body.state)
    frames = []
    for batch in batches:
        state, out = body.fn(state, batch)
        frames.append(list(out))
    return state, frames


def _stream(name, schema, semantics="Snapshot", capacity=64):
    """完整流六元组（typesystem 校验要求全字段）。"""
    return {
        "name": name,
        "schema": schema,
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": semantics,
        "capacity": capacity,
    }


def _delay_dsl(frames=1, keep_kinds=None, drop_streams=False):
    """最小延迟测试图：demo_mapper → delay → （可裁剪）。"""
    params = {"frames": frames}
    if keep_kinds is not None:
        params["keep_kinds"] = keep_kinds
    node = {
        "id": "demo.late",
        "type": "delay",
        "label": "帧批延迟",
        "role": "operator",
        "subscribe": ["demo.out"],
        "produce": ["demo.delayed"],
        "params": params,
    }
    if drop_streams:
        node.pop("subscribe")
        node.pop("produce")
    return {
        "version": "delay-t1",
        "streams": [
            _stream("demo.in", ["demo.in"]),
            _stream("demo.out", ["demo.mapped"]),
            _stream("demo.delayed", ["demo.mapped"]),
        ],
        "bodies": [
            {
                "id": "demo.mapper",
                "type": "demo_mapper",
                "subscribe": ["demo.in"],
                "produce": ["demo.out"],
            },
            node,
        ],
    }


class CatalogTests(unittest.TestCase):
    """任务 1：资源目录聚合视图（类型元数据/事件字典/模板/确定性）。"""

    def test_type_meta_covers_all_factories(self):
        self.assertEqual(set(TYPE_FACTORIES), set(TYPE_META))
        self.assertGreater(len(TYPE_FACTORIES), 0)
        self.assertIn("delay", TYPE_FACTORIES)
        self.assertIn("delay", TYPE_META)

    def test_type_meta_fields_complete(self):
        for name, meta in TYPE_META.items():
            with self.subTest(type=name):
                self.assertEqual(sorted(META_FIELDS), sorted(meta))
                self.assertIsInstance(meta["label"], str)
                self.assertTrue(meta["label"])
                self.assertIn(meta["domain"], VALID_DOMAINS)
                self.assertIsInstance(meta["role"], str)
                self.assertIsInstance(meta["params"], dict)
                self.assertIsInstance(meta["subscribe_hint"], list)
                self.assertIsInstance(meta["produce_hint"], list)
                for hint in meta["subscribe_hint"] + meta["produce_hint"]:
                    self.assertIsInstance(hint, str)
                self.assertTrue(meta["desc"])

    def test_domains_cover_columns_and_common(self):
        self.assertEqual(
            tuple(column["key"] for column in COLUMNS) + (COMMON_DOMAIN,),
            VALID_DOMAINS,
        )
        for domain in VALID_DOMAINS:
            self.assertIn(domain, DOMAIN_TITLES)
        self.assertEqual("通用", DOMAIN_TITLES[COMMON_DOMAIN])

    def test_events_of_matches_stream_schemas(self):
        for dsl, name in ((DEMO_DSL, "demo"), (BUSINESS_DSL, "business")):
            with self.subTest(dsl=name):
                expected = {}
                for spec in dsl["streams"]:
                    for kind in spec["schema"]:
                        expected.setdefault(kind, set()).add(spec["name"])
                rows = events_of(dsl)
                self.assertEqual(sorted(expected), [row["kind"] for row in rows])
                for row in rows:
                    self.assertEqual(
                        sorted(expected[row["kind"]]), row["streams"], row["kind"]
                    )
                    self.assertTrue(row["category"], row["kind"])

    def test_events_of_handles_missing_dsl(self):
        self.assertEqual([], events_of(None))
        self.assertEqual([], events_of({}))

    def test_timer_kinds(self):
        self.assertEqual(["score.tick"], timer_kinds(DEMO_DSL))
        self.assertEqual(["score.tick"], timer_kinds(BUSINESS_DSL))
        self.assertEqual(["score.tick"], timer_kinds(template_dsl("real")))
        self.assertEqual([], timer_kinds(None))

    def test_catalog_view_shape_and_counts(self):
        view = catalog_view(BUSINESS_DSL)
        self.assertEqual(
            sorted(
                [
                    "types",
                    "type_count",
                    "domains",
                    "columns",
                    "cards",
                    "port_families",
                    "port_family_groups",
                    "formulas",
                    "events",
                    "timer_kinds",
                    "templates",
                ]
            ),
            sorted(view),
        )
        self.assertEqual(len(TYPE_FACTORIES), view["type_count"])
        listed = []
        for domain, entries in view["types"].items():
            self.assertIn(domain, VALID_DOMAINS, domain)
            names = [entry["type"] for entry in entries]
            self.assertEqual(sorted(names), names, domain)
            for entry in entries:
                self.assertEqual(domain, entry["domain"], entry["type"])
            listed.extend(names)
        self.assertEqual(sorted(TYPE_FACTORIES), sorted(listed))
        self.assertEqual(len(listed), len(set(listed)))
        self.assertEqual(len(COLUMNS), len(view["columns"]))
        self.assertEqual(len(CARDS), len(view["cards"]))
        self.assertEqual({card["id"] for card in CARDS}, {card["id"] for card in view["cards"]})
        self.assertEqual(158, len(view["port_families"]))
        self.assertEqual(len(FAMILIES), len(view["port_families"]))
        self.assertEqual(len(FAMILY_GROUPS), len(view["port_family_groups"]))
        self.assertEqual(4, len(view["formulas"]["families"]))
        self.assertEqual(events_of(BUSINESS_DSL), view["events"])
        self.assertEqual(timer_kinds(BUSINESS_DSL), view["timer_kinds"])

    def test_catalog_view_templates(self):
        view = catalog_view(BUSINESS_DSL)
        rows = view["templates"]
        self.assertEqual(["demo", "business", "real", "csv"], [row["name"] for row in rows])
        by_name = {row["name"]: row for row in rows}
        demo = build_demo_dsl()
        business = build_business_dsl()
        self.assertEqual(len(demo["bodies"]), by_name["demo"]["bodies"])
        self.assertEqual(len(demo["streams"]), by_name["demo"]["streams"])
        self.assertEqual(len(business["bodies"]), by_name["business"]["bodies"])
        self.assertEqual(len(business["streams"]), by_name["business"]["streams"])
        self.assertEqual(len(business["bodies"]), by_name["real"]["bodies"])
        self.assertIsNone(by_name["csv"]["bodies"])
        self.assertIsNone(by_name["csv"]["streams"])
        self.assertTrue(by_name["csv"]["requires"])

    def test_catalog_view_deterministic_and_serializable(self):
        first = catalog_view(BUSINESS_DSL)
        second = catalog_view(BUSINESS_DSL)
        self.assertEqual(first, second)
        text = json.dumps(first, ensure_ascii=False, sort_keys=True)
        self.assertGreater(len(text), 0)
        self.assertEqual(first, json.loads(text))

    def test_catalog_view_does_not_mutate_dsl(self):
        dsl = build_business_dsl()
        snapshot = json.dumps(dsl, ensure_ascii=False, sort_keys=True)
        catalog_view(dsl)
        self.assertEqual(snapshot, json.dumps(dsl, ensure_ascii=False, sort_keys=True))

    def test_template_dsl_demo_and_business_are_deep_copies(self):
        demo = template_dsl("demo")
        self.assertEqual(build_demo_dsl(), demo)
        self.assertIsNot(DEMO_DSL, demo)
        self.assertIsNot(DEMO_DSL["bodies"], demo["bodies"])
        demo["bodies"][0]["id"] = "mutated"
        self.assertNotEqual("mutated", DEMO_DSL["bodies"][0]["id"])
        business = template_dsl("business")
        self.assertEqual(build_business_dsl(), business)
        self.assertIsNot(BUSINESS_DSL, business)

    def test_template_dsl_real(self):
        real = template_dsl("real")
        self.assertEqual("real-tdx-1", real["version"])
        self.assertEqual(len(build_business_dsl()["bodies"]), len(real["bodies"]))

    def test_template_dsl_real_params(self):
        real = template_dsl("real", {"fast": 3, "slow": 9})
        node = next(n for n in real["bodies"] if n["id"] == "signal.threshold")
        self.assertEqual("dual_ma", node["type"])
        self.assertEqual(3, node["params"]["fast"])
        self.assertEqual(9, node["params"]["slow"])

    def test_template_dsl_csv(self):
        csv = template_dsl("csv", {"csv_path": "bars.csv"})
        node = next(n for n in csv["bodies"] if n["id"] == "data.market_source")
        self.assertEqual("bars.csv", node["params"]["csv_path"])
        with self.assertRaises(ValueError):
            template_dsl("csv")

    def test_template_dsl_unknown(self):
        with self.assertRaises(ValueError):
            template_dsl("nope")


class DelayBodyTests(unittest.TestCase):
    """任务 2：帧批延迟统一体（L 槽缓冲、透传保字段、纯事件驱动）。"""

    def test_one_frame_delay_exactness(self):
        body = DelayBody("demo.late", "demo.out", "demo.delayed", frames=1)
        a, b, c = (
            _event("demo.mapped", "S1", 1, ts=1.0),
            _event("demo.mapped", "S2", 2, ts=2.0),
            _event("demo.mapped", "S3", 3, ts=3.0),
        )
        state, frames = _pump(body, [[a], [b], [c]])
        self.assertEqual(3, len(frames))
        self.assertEqual([], frames[0])
        self.assertEqual(1, len(frames[1]))
        self.assertEqual(1, len(frames[2]))
        first = frames[1][0]
        self.assertEqual("demo.mapped", first.kind)
        self.assertEqual("S1", first.subject)
        self.assertEqual({"n": 1, "subject": "S1"}, first.payload)
        self.assertEqual({"origin": "test"}, first.meta)
        self.assertEqual(1.0, first.ts)
        self.assertNotEqual(a.id, first.id)
        self.assertEqual("S2", frames[2][0].subject)
        # 一帧延迟：尾帧批次仍留在 L 槽缓冲
        self.assertEqual([["S3"]], [[e["subject"] for e in batch] for batch in state["buf"]])

    def test_three_frame_delay(self):
        body = DelayBody("demo.late", "demo.out", "demo.delayed", frames=3)
        batches = [
            [_event("demo.mapped", "S%d" % index, index, ts=float(index))]
            for index in range(1, 6)
        ]
        state, frames = _pump(body, batches)
        self.assertEqual(
            [[], [], [], ["S1"], ["S2"]],
            [[event.subject for event in out] for out in frames],
        )
        self.assertEqual(
            [["S3"], ["S4"], ["S5"]],
            [[event["subject"] for event in batch] for batch in state["buf"]],
        )

    def test_multi_event_batch_order_preserved(self):
        body = DelayBody("demo.late", "demo.out", "demo.delayed", frames=1)
        batch = [
            _event("demo.mapped", "S1", 1, ts=1.0),
            _event("demo.mapped", "S2", 2, ts=2.0),
            _event("demo.mapped", "S3", 3, ts=3.0),
        ]
        state, frames = _pump(
            body,
            [batch, [_event("demo.mapped", "S4", 4, ts=4.0)]],
        )
        self.assertEqual([], frames[0])
        self.assertEqual(["S1", "S2", "S3"], [event.subject for event in frames[1]])
        for event in frames[1]:
            self.assertEqual("demo.mapped", event.kind)

    def test_keep_kinds_filters_and_empty_batch_occupies_frame(self):
        body = DelayBody(
            "demo.late",
            "demo.out",
            "demo.delayed",
            frames=1,
            keep_kinds=["demo.mapped"],
        )
        batches = [
            [_event("other.kind", "X1", 1, ts=1.0)],
            [_event("demo.mapped", "S1", 2, ts=2.0)],
            [_event("demo.mapped", "S2", 3, ts=3.0)],
            [
                _event("demo.mapped", "S3", 4, ts=4.0),
                _event("noise.kind", "X2", 5, ts=5.0),
            ],
        ]
        state, frames = _pump(body, batches)
        self.assertEqual(
            [[], [], ["S1"], ["S2"]],
            [[event.subject for event in out] for out in frames],
        )

    def test_state_is_json_serializable(self):
        body = DelayBody("demo.late", "demo.out", "demo.delayed", frames=2)
        state, _ = _pump(body, [[_event("demo.mapped", "S1", 1, ts=1.0)]])
        text = json.dumps(state, ensure_ascii=False, sort_keys=True)
        self.assertIn("buf", text)
        parsed = json.loads(text)
        self.assertEqual(1, len(parsed["buf"]))
        self.assertEqual("S1", parsed["buf"][0][0]["subject"])

    def test_construction_contract(self):
        body = DelayBody(
            "demo.late",
            "demo.out",
            "demo.delayed",
            frames=2,
            keep_kinds=["demo.mapped"],
            label="帧批延迟",
        )
        self.assertEqual("demo.late", body.id)
        self.assertEqual(["demo.out"], body.subscribe)
        self.assertEqual(["demo.delayed"], body.produce)
        self.assertEqual({"buf": []}, body.state)
        self.assertEqual(2, body.frames)
        self.assertEqual(frozenset({"demo.mapped"}), body.keep_kinds)
        self.assertEqual([], body.out_kinds)
        self.assertFalse(getattr(body, "forward_only", False))
        self.assertIsNone(getattr(body, "timer_specs", None))
        self.assertEqual("帧批延迟", body.label)

    def test_invalid_construction(self):
        with self.assertRaises(ValueError):
            DelayBody("demo.late", "demo.out", "demo.delayed", frames=0)
        with self.assertRaises(ValueError):
            DelayBody("demo.late", "demo.out", "demo.delayed", frames=-1)
        with self.assertRaises(ValueError):
            DelayBody("demo.late", "demo.out", "demo.delayed", keep_kinds=[])
        with self.assertRaises(ValueError):
            DelayBody("demo.late", "demo.out", "demo.delayed", keep_kinds="demo.mapped")
        with self.assertRaises(ValueError):
            DelayBody("demo.late", "demo.out", "demo.delayed", keep_kinds=[""])

    def test_type_factories_contains_delay(self):
        self.assertIn("delay", TYPE_FACTORIES)

    def test_compile_delay_dsl(self):
        compiled = compile_graph(_delay_dsl(frames=1))
        self.assertEqual([], compiled.issues)
        late = next(body for body in compiled.bodies if body.id == "demo.late")
        self.assertIsInstance(late, DelayBody)
        self.assertEqual(1, late.frames)
        self.assertIsNone(late.keep_kinds)
        self.assertEqual("delay", late.dsl_type)

    def test_compile_delay_dsl_string_frames_and_keep_kinds(self):
        compiled = compile_graph(_delay_dsl(frames="2", keep_kinds=["demo.mapped"]))
        late = next(body for body in compiled.bodies if body.id == "demo.late")
        self.assertEqual(2, late.frames)
        self.assertEqual(frozenset({"demo.mapped"}), late.keep_kinds)

    def test_compile_rejects_bad_frames(self):
        for bad in (0, -1, 1.5, True, "abc", None):
            with self.subTest(frames=bad):
                with self.assertRaises(ConfigError):
                    compile_graph(_delay_dsl(frames=bad))

    def test_compile_rejects_bad_keep_kinds(self):
        for bad in ("demo.mapped", [], [""]):
            with self.subTest(keep_kinds=bad):
                with self.assertRaises(ConfigError):
                    compile_graph(_delay_dsl(keep_kinds=bad))

    def test_compile_rejects_missing_streams(self):
        with self.assertRaises(ConfigError):
            compile_graph(_delay_dsl(drop_streams=True))

    def test_delay_survives_pure_elimination(self):
        compiled = compile_graph(_delay_dsl(frames=1), eliminate_pure=True)
        self.assertIn(
            "demo.late",
            {body.id for body in compiled.bodies},
        )

    def test_engine_frame_delay(self):
        """引擎装配验证：mapper → delay(1 帧) → sink，pump 每帧注入一条 demo.in。"""
        dsl = {
            "version": "delay-t1",
            "streams": [
                _stream("demo.in", ["demo.in"]),
                _stream("demo.out", ["demo.mapped"]),
                _stream("demo.delayed", ["demo.mapped"]),
                _stream("timer.ticks", ["timer.tick"]),
                _stream(
                    "ctl",
                    ["ctrl.timer.register", "ctrl.graph.switch"],
                    semantics="Command",
                    capacity=32,
                ),
            ],
            "bodies": [
                {
                    "id": "demo.mapper",
                    "type": "demo_mapper",
                    "subscribe": ["demo.in"],
                    "produce": ["demo.out"],
                },
                {
                    "id": "demo.late",
                    "type": "delay",
                    "subscribe": ["demo.out"],
                    "produce": ["demo.delayed"],
                    "params": {"frames": 1},
                },
                {
                    "id": "demo.sink",
                    "type": "demo_sink",
                    "subscribe": ["demo.delayed"],
                    "produce": [],
                },
            ],
        }
        system = System(clock=BacktestClock(0.0), advance_step=1.2, dsl=dsl)
        late = system.engine.body_table["demo.late"]
        self.assertIsInstance(late, DelayBody)
        counts = []
        for _ in range(7):
            system.pump()
            counts.append(system.engine.body_table["demo.sink"].state["count"])
        # 注入帧 → 映射帧 → 延迟释放帧 → 汇帧：第 4 帧起每帧透传上一批
        self.assertEqual([0, 0, 0, 1, 2, 3, 4], counts)
        json.dumps(late.state, ensure_ascii=False)

    def test_stock_graphs_unmodified(self):
        self.assertEqual(8, len(DEMO_DSL["bodies"]))
        self.assertEqual(91, len(BUSINESS_DSL["bodies"]))
        for dsl in (DEMO_DSL, BUSINESS_DSL):
            compiled = compile_graph(dsl, eliminate_pure=True)
            self.assertNotIn(
                "delay",
                {getattr(body, "dsl_type", "") for body in compiled.bodies},
            )


# ---------- 任务 3 fixture ----------


def _chain_dsl():
    """最小无环图：demo.mapper → demo.sink（lint 干净，validate_design 应 ok）。"""
    return {
        "version": "chain-t1",
        "streams": [
            _stream("demo.in", ["demo.in"]),
            _stream("demo.out", ["demo.mapped"]),
        ],
        "bodies": [
            {
                "id": "demo.mapper",
                "type": "demo_mapper",
                "subscribe": ["demo.in"],
                "produce": ["demo.out"],
            },
            {
                "id": "demo.sink",
                "type": "demo_sink",
                "subscribe": ["demo.out"],
                "produce": [],
            },
        ],
    }


def _feedback_dsl(delayed=False):
    """反馈环图：demo.alpha ⇄ demo.beta（环序从字典序最小成员起）。

    delayed=True 时环上插入 delay 统一体（demo.alpha → demo.late → demo.beta
    → demo.alpha），环应标记 delayed=True 并豁免 DS-CYCLE-01。
    """
    streams = [
        _stream("demo.out", ["demo.mapped"]),
        _stream("demo.loop", ["demo.mapped"]),
    ]
    bodies = [
        {
            "id": "demo.alpha",
            "type": "demo_mapper",
            "subscribe": ["demo.loop"],
            "produce": ["demo.out"],
        }
    ]
    if delayed:
        streams.append(_stream("demo.mid", ["demo.mapped"]))
        bodies.extend(
            [
                {
                    "id": "demo.late",
                    "type": "delay",
                    "subscribe": ["demo.out"],
                    "produce": ["demo.mid"],
                    "params": {"frames": 1},
                },
                {
                    "id": "demo.beta",
                    "type": "demo_mapper",
                    "subscribe": ["demo.mid"],
                    "produce": ["demo.loop"],
                },
            ]
        )
    else:
        bodies.append(
            {
                "id": "demo.beta",
                "type": "demo_mapper",
                "subscribe": ["demo.out"],
                "produce": ["demo.loop"],
            }
        )
    return {"version": "cycle-t1", "streams": streams, "bodies": bodies}


def _lint_error_dsl():
    """可编译但 lint 报 error 的图：signal_threshold 产出流语义非 Command（L5）。

    事件 kind 仍是 pool.command（编译层 kind ⊆ 产出流 schema 校验通过），
    但 pool.command 流语义声明为 Snapshot → 编译通过、lint L5 error。
    """
    return {
        "version": "lint-t1",
        "streams": [
            _stream("demo.delta", ["demo.delta"], semantics="Delta"),
            _stream("pool.command", ["pool.command"], semantics="Snapshot"),
        ],
        "bodies": [
            {
                "id": "signal.threshold",
                "type": "signal_threshold",
                "subscribe": ["demo.delta"],
                "produce": ["pool.command"],
                "params": {"threshold": 2},
            },
            {
                "id": "demo.sink",
                "type": "demo_sink",
                "subscribe": ["pool.command"],
                "produce": [],
            },
        ],
    }


def _unknown_type_dsl():
    """未知类型体：类型阶段失败（T2），validate_design 降级不抛异常。"""
    return {
        "version": "bad-t1",
        "streams": [
            _stream("demo.in", ["demo.in"]),
            _stream("demo.out", ["demo.mapped"]),
        ],
        "bodies": [
            {
                "id": "demo.weird",
                "type": "no_such_type",
                "subscribe": ["demo.in"],
                "produce": ["demo.out"],
            }
        ],
    }


def _relay_dsl():
    """含纯转发体的三体图：demo.mapper → relay.box（forwarder）→ demo.sink。

    eliminate_pure=True 时 relay.box 应被消除（S=∅ ∧ f=forward）并留
    消除记录；demo.sink 订阅被重接到 demo.out。
    """
    return {
        "version": "relay-t1",
        "streams": [
            _stream("demo.in", ["demo.in"]),
            _stream("demo.out", ["demo.mapped"]),
            _stream("demo.relayed", ["demo.mapped"]),
        ],
        "bodies": [
            {
                "id": "demo.mapper",
                "type": "demo_mapper",
                "subscribe": ["demo.in"],
                "produce": ["demo.out"],
            },
            {
                "id": "relay.box",
                "type": "forwarder",
                "subscribe": ["demo.out"],
                "produce": ["demo.relayed"],
            },
            {
                "id": "demo.sink",
                "type": "demo_sink",
                "subscribe": ["demo.relayed"],
                "produce": [],
            },
        ],
    }


def _composite_cycle_dsl():
    """复合体边界图：demo.box{scan→relay 内部互连} 与 demo.mapper 成真实顶层环。

    内部 demo.delta 交接不得让 demo.box 自环或成环；跨边界的 demo.in/demo.loop
    构成 demo.box ⇄ demo.mapper 二体环。
    """
    return {
        "version": "cycle-composite",
        "streams": [
            _stream("demo.in", ["demo.in"]),
            _stream("demo.delta", ["demo.delta"], semantics="Delta"),
            _stream("demo.loop", ["demo.mapped"]),
        ],
        "bodies": [
            {
                "id": "demo.box",
                "type": "composite",
                "children": [
                    {
                        "id": "box.scan",
                        "type": "hotspot_scan",
                        "subscribe": ["demo.in"],
                        "produce": ["demo.delta"],
                    },
                    {
                        "id": "box.relay",
                        "type": "forwarder",
                        "subscribe": ["demo.delta"],
                        "produce": ["demo.loop"],
                    },
                ],
            },
            {
                "id": "demo.mapper",
                "type": "demo_mapper",
                "subscribe": ["demo.loop"],
                "produce": ["demo.in"],
            },
        ],
    }


class CycleTests(unittest.TestCase):
    """任务 3：detect_cycles——自实现 Tarjan SCC、自环、delay 豁免、复合体边界与真实图钉值。"""

    def test_two_body_cycle(self):
        cycles = detect_cycles(_feedback_dsl())
        self.assertEqual(1, len(cycles))
        self.assertEqual(["demo.alpha", "demo.beta"], cycles[0]["bodies"])
        self.assertFalse(cycles[0]["delayed"])
        self.assertEqual(
            [
                {"from": "demo.alpha", "to": "demo.beta", "stream": "demo.out"},
                {"from": "demo.beta", "to": "demo.alpha", "stream": "demo.loop"},
            ],
            cycles[0]["edges"],
        )

    def test_three_body_cycle(self):
        dsl = {
            "version": "cycle-t3",
            "streams": [
                _stream("flow.a", ["demo.mapped"]),
                _stream("flow.b", ["demo.mapped"]),
                _stream("flow.c", ["demo.mapped"]),
            ],
            "bodies": [
                {
                    "id": "demo.a",
                    "type": "demo_mapper",
                    "subscribe": ["flow.c"],
                    "produce": ["flow.a"],
                },
                {
                    "id": "demo.b",
                    "type": "demo_mapper",
                    "subscribe": ["flow.a"],
                    "produce": ["flow.b"],
                },
                {
                    "id": "demo.c",
                    "type": "demo_mapper",
                    "subscribe": ["flow.b"],
                    "produce": ["flow.c"],
                },
            ],
        }
        cycles = detect_cycles(dsl)
        self.assertEqual(1, len(cycles))
        self.assertEqual(["demo.a", "demo.b", "demo.c"], cycles[0]["bodies"])
        self.assertEqual(3, len(cycles[0]["edges"]))
        self.assertFalse(cycles[0]["delayed"])

    def test_dag_has_no_cycles(self):
        self.assertEqual([], detect_cycles(_chain_dsl()))

    def test_self_loop_detected(self):
        dsl = {
            "version": "cycle-self",
            "streams": [_stream("demo.echo", ["demo.mapped"])],
            "bodies": [
                {
                    "id": "demo.self",
                    "type": "demo_mapper",
                    "subscribe": ["demo.echo"],
                    "produce": ["demo.echo"],
                }
            ],
        }
        cycles = detect_cycles(dsl)
        self.assertEqual(1, len(cycles))
        self.assertEqual(["demo.self"], cycles[0]["bodies"])
        self.assertEqual(
            [{"from": "demo.self", "to": "demo.self", "stream": "demo.echo"}],
            cycles[0]["edges"],
        )
        self.assertFalse(cycles[0]["delayed"])

    def test_delay_on_cycle_marks_delayed(self):
        cycles = detect_cycles(_feedback_dsl(delayed=True))
        self.assertEqual(1, len(cycles))
        self.assertEqual(
            ["demo.alpha", "demo.late", "demo.beta"], cycles[0]["bodies"]
        )
        self.assertTrue(cycles[0]["delayed"])

    def test_composite_internal_wiring_is_not_top_level_cycle(self):
        cycles = detect_cycles(_composite_cycle_dsl())
        self.assertEqual(1, len(cycles))
        # 真实顶层环：demo.box ⇄ demo.mapper（内部 demo.delta 互连不构成顶层环）
        self.assertEqual(["demo.box", "demo.mapper"], cycles[0]["bodies"])
        self.assertEqual(
            {
                ("demo.box", "demo.mapper", "demo.loop"),
                ("demo.mapper", "demo.box", "demo.in"),
            },
            {
                (edge["from"], edge["to"], edge["stream"])
                for edge in cycles[0]["edges"]
            },
        )

    def test_demo_dsl_composite_boundary(self):
        # DEMO：clean.hotspot 内部 scan→score 交接不得报环；唯一真实环是
        # pool.resident 经 pool.delta 的自环（先跑 detect_cycles 取实际输出钉值）
        cycles = detect_cycles(DEMO_DSL)
        self.assertEqual([["pool.resident"]], [cycle["bodies"] for cycle in cycles])
        self.assertEqual(
            [{"from": "pool.resident", "to": "pool.resident", "stream": "pool.delta"}],
            cycles[0]["edges"],
        )
        self.assertFalse(cycles[0]["delayed"])

    def test_business_dsl_cycles_pinned(self):
        cycles = detect_cycles(BUSINESS_DSL)
        top_level_ids = {node["id"] for node in BUSINESS_DSL["bodies"]}
        self.assertGreaterEqual(len(cycles), 1)
        for cycle in cycles:
            for member in cycle["bodies"]:
                self.assertIn(member, top_level_ids)
        # 钉值（先跑 detect_cycles(BUSINESS_DSL) 取实际输出）：
        # 1) 执行链四体环 position.update→order.intent→order.routed→fill.report；
        # 2) pool.resident 经 pool.delta 自环
        self.assertEqual(
            [
                ["exec.fill_handler", "order.intent_gen", "order.router", "exec.matcher"],
                ["pool.resident"],
            ],
            [cycle["bodies"] for cycle in cycles],
        )
        resident = next(
            cycle for cycle in cycles if cycle["bodies"] == ["pool.resident"]
        )
        self.assertEqual(
            [{"from": "pool.resident", "to": "pool.resident", "stream": "pool.delta"}],
            resident["edges"],
        )
        order_cycle = next(
            cycle for cycle in cycles if "order.intent_gen" in cycle["bodies"]
        )
        self.assertFalse(order_cycle["delayed"])
        self.assertEqual(
            {
                ("order.intent_gen", "order.router", "order.intent"),
                ("order.router", "exec.matcher", "order.routed"),
                ("exec.matcher", "exec.fill_handler", "fill.report"),
                ("exec.fill_handler", "order.intent_gen", "position.update"),
            },
            {
                (edge["from"], edge["to"], edge["stream"])
                for edge in order_cycle["edges"]
            },
        )


class ValidateTests(unittest.TestCase):
    """任务 3：validate_design——免挂载校验管线、降级不抛异常、入参不被改动。"""

    def test_valid_design_ok(self):
        result = validate_design(_chain_dsl())
        self.assertTrue(result["ok"])
        self.assertIsNone(result["compile_error"])
        self.assertEqual(0, result["lint"]["summary"]["errors"])
        self.assertEqual([], result["cycles"])
        self.assertEqual([], result["issues"])
        self.assertEqual({"ok", "compile_error", "lint", "cycles", "issues"}, set(result))

    def test_non_delayed_cycle_reports_issue(self):
        result = validate_design(_feedback_dsl())
        self.assertFalse(result["ok"])  # 非延迟环拉低 ok（lint 本身 0 error）
        self.assertIsNone(result["compile_error"])
        self.assertEqual(0, result["lint"]["summary"]["errors"])
        self.assertEqual(
            [["demo.alpha", "demo.beta"]], [cycle["bodies"] for cycle in result["cycles"]]
        )
        self.assertEqual(1, len(result["issues"]))
        issue = result["issues"][0]
        self.assertEqual({"code", "level", "body_ids", "message"}, set(issue))
        self.assertEqual("DS-CYCLE-01", issue["code"])
        self.assertEqual("error", issue["level"])
        self.assertEqual(["demo.alpha", "demo.beta"], issue["body_ids"])
        self.assertIn("反馈环未插入延迟统一体", issue["message"])

    def test_delayed_cycle_is_exempt(self):
        result = validate_design(_feedback_dsl(delayed=True))
        # 延迟环豁免：lint 0 error 且无未延迟环 → ok；issue 为 info 级
        self.assertTrue(result["ok"])
        self.assertEqual(
            [["demo.alpha", "demo.late", "demo.beta"]],
            [cycle["bodies"] for cycle in result["cycles"]],
        )
        self.assertTrue(all(cycle["delayed"] for cycle in result["cycles"]))
        self.assertEqual(1, len(result["issues"]))
        issue = result["issues"][0]
        self.assertEqual("DS-CYCLE-01", issue["code"])
        self.assertEqual("info", issue["level"])
        self.assertEqual(["demo.alpha", "demo.late", "demo.beta"], issue["body_ids"])
        self.assertIn("豁免", issue["message"])

    def test_lint_error_makes_ok_false(self):
        result = validate_design(_lint_error_dsl())
        self.assertFalse(result["ok"])
        self.assertIsNone(result["compile_error"])  # 编译通过，非降级路径
        self.assertGreaterEqual(result["lint"]["summary"]["errors"], 1)
        self.assertTrue(
            any(
                item["rule"] == "L5" and item["level"] == "error"
                for item in result["lint"]["issues"]
            )
        )
        self.assertEqual([], result["cycles"])
        self.assertEqual([], result["issues"])  # 无环无编译失败 → 无设计器 issue

    def test_unknown_type_degrades_without_raising(self):
        result = validate_design(_unknown_type_dsl())
        self.assertFalse(result["ok"])
        self.assertIn("ConfigError", result["compile_error"])
        self.assertIn("no_such_type", result["compile_error"])
        self.assertTrue(
            any(item["rule"] == "T2" for item in result["type_errors"])
        )
        self.assertEqual({}, result["lint"])
        self.assertEqual([], result["cycles"])
        self.assertEqual(1, len(result["issues"]))
        issue = result["issues"][0]
        self.assertEqual("DS-COMPILE-01", issue["code"])
        self.assertEqual("error", issue["level"])
        self.assertEqual([], issue["body_ids"])
        self.assertIn("编译失败", issue["message"])

    def test_input_dsl_not_mutated(self):
        for dsl in (
            _chain_dsl(),
            _feedback_dsl(),
            _feedback_dsl(delayed=True),
            _lint_error_dsl(),
            _unknown_type_dsl(),
            DEMO_DSL,
            BUSINESS_DSL,
        ):
            with self.subTest(version=dsl.get("version")):
                before = copy.deepcopy(dsl)
                validate_design(dsl)
                self.assertEqual(before, dsl)


class CompileViewTests(unittest.TestCase):
    """任务 3：compile_view——七视图键齐全、与 compiled 1:1、expand/eliminate_pure 与编译失败。"""

    def test_view_keys_and_counts(self):
        view = compile_view(DEMO_DSL)
        self.assertTrue(view["ok"])
        self.assertEqual(
            {
                "ok",
                "counts",
                "body_table",
                "subscription_table",
                "timer_registry",
                "stream_contracts",
                "eliminations",
                "snapshot_slots",
                "execution_plan",
            },
            set(view),
        )
        compiled = compile_graph(DEMO_DSL)
        self.assertEqual(len(compiled.bodies), view["counts"]["bodies"])
        # 任务 6（R1）：compile_graph 尾部缺省补注册内部指标流 sys.metrics，
        # 设计器视图与流计数同口径剔除内部流。
        self.assertEqual(
            sum(
                1
                for spec in compiled.streams
                if spec.name not in INTERNAL_STREAMS
            ),
            view["counts"]["streams"],
        )
        self.assertEqual(1, view["counts"]["timers"])  # clean.hotspot score.tick

    def test_body_table_matches_compiled_bodies(self):
        compiled = compile_graph(DEMO_DSL)
        view = compile_view(DEMO_DSL)
        self.assertEqual(
            [body.id for body in compiled.bodies],
            [entry["id"] for entry in view["body_table"]],
        )
        for body, entry in zip(compiled.bodies, view["body_table"]):
            self.assertEqual(
                {"id", "type", "role", "label", "subscribe", "produce", "params"},
                set(entry),
            )
            self.assertEqual(getattr(body, "dsl_type", ""), entry["type"])
            self.assertEqual(getattr(body, "dsl_role", ""), entry["role"])
            self.assertEqual(list(body.subscribe), entry["subscribe"])
            self.assertEqual(list(body.produce), entry["produce"])
            self.assertEqual(body.label, entry["label"])
            self.assertIsInstance(entry["params"], dict)

    def test_subscription_and_contracts_match_compiled_streams(self):
        compiled = compile_graph(DEMO_DSL)
        view = compile_view(DEMO_DSL)
        # 任务 6（R1）：内部指标流（sys.metrics 缺省补注册）不进设计器视图，
        # 对比口径剔除内部流后逐项一致。
        visible = [
            spec
            for spec in compiled.streams
            if spec.name not in INTERNAL_STREAMS
        ]
        self.assertEqual(
            [spec.name for spec in visible],
            [contract["name"] for contract in view["stream_contracts"]],
        )
        self.assertEqual(
            [spec.name for spec in visible],
            [row["stream"] for row in view["subscription_table"]],
        )
        by_name = {row["stream"]: row for row in view["subscription_table"]}
        for spec in visible:
            contract = next(
                item for item in view["stream_contracts"] if item["name"] == spec.name
            )
            self.assertEqual(sorted(spec.schema), contract["schema"])
            self.assertEqual(spec.semantics, contract["semantics"])
            self.assertEqual(spec.capacity, contract["capacity"])
            self.assertEqual(spec.key, contract["key"])
            self.assertEqual(spec.order, contract["order"])
            self.assertEqual(spec.buffer, contract["buffer"])
            row = by_name[spec.name]
            self.assertEqual(sorted(spec.schema), row["kinds"])
            self.assertEqual(
                [body.id for body in compiled.bodies if spec.name in body.subscribe],
                row["subscribers"],
            )
            self.assertEqual(
                [body.id for body in compiled.bodies if spec.name in body.produce],
                row["producers"],
            )

    def test_timer_registry_matches_dsl_declarations(self):
        view = compile_view(DEMO_DSL)
        self.assertEqual(
            [
                {
                    "body": "clean.hotspot",
                    "kind": "score.tick",
                    "interval": 3.6,
                    "end_time": None,
                    "child": "hotspot.score",
                }
            ],
            view["timer_registry"],
        )
        self.assertEqual(1, view["counts"]["timers"])

    def test_eliminate_pure_records_forwarders(self):
        dsl = _relay_dsl()
        plain = compile_view(dsl)
        self.assertEqual([], plain["eliminations"])
        self.assertEqual(0, plain["execution_plan"]["eliminated"])
        trimmed = compile_view(dsl, eliminate_pure=True)
        self.assertEqual(
            ["relay.box"], [record["removed"] for record in trimmed["eliminations"]]
        )
        record = trimmed["eliminations"][0]
        self.assertEqual(
            {
                "removed",
                "in_stream",
                "out_stream",
                "rewired",
                "equivalent",
                "reason",
                "stream_cleared",
            },
            set(record),
        )
        self.assertEqual("demo.out", record["in_stream"])
        self.assertEqual("demo.relayed", record["out_stream"])
        self.assertEqual(
            [{"body": "demo.sink", "from": "demo.relayed", "to": "demo.out"}],
            record["rewired"],
        )
        self.assertNotIn(
            "relay.box", [entry["id"] for entry in trimmed["body_table"]]
        )
        sink = next(
            entry for entry in trimmed["body_table"] if entry["id"] == "demo.sink"
        )
        self.assertEqual(["demo.out"], sink["subscribe"])
        self.assertEqual(1, trimmed["execution_plan"]["eliminated"])

    def test_expand_promotes_composite_children(self):
        view = compile_view(DEMO_DSL, expand=True)
        ids = [entry["id"] for entry in view["body_table"]]
        self.assertIn("hotspot.scan", ids)
        self.assertIn("hotspot.score", ids)
        self.assertNotIn("clean.hotspot", ids)  # 父体已展开消除
        self.assertTrue(view["execution_plan"]["expanded"])
        # 定时注册表：DSL 声明（父体）＋展开拆分预览（子体）
        self.assertEqual(
            [
                {
                    "body": "clean.hotspot",
                    "kind": "score.tick",
                    "interval": 3.6,
                    "end_time": None,
                    "child": "hotspot.score",
                },
                {
                    "body": "hotspot.score",
                    "kind": "score.tick",
                    "interval": 3.6,
                    "end_time": None,
                    "child": "",
                },
            ],
            view["timer_registry"],
        )
        self.assertEqual(1, view["counts"]["timers"])

    def test_snapshot_slots_per_body(self):
        view = compile_view(DEMO_DSL)
        self.assertEqual(
            [entry["id"] for entry in view["body_table"]],
            [entry["id"] for entry in view["snapshot_slots"]],
        )
        for entry in view["snapshot_slots"]:
            self.assertEqual(("L", "E", "C", "B", "S", "V"), tuple(entry["slots"]))
            for slot in entry["slots"].values():
                self.assertEqual({"present", "summary"}, set(slot))
                self.assertIsInstance(slot["present"], bool)
                self.assertTrue(slot["summary"])

    def test_execution_plan_order_matches_bodies(self):
        view = compile_view(DEMO_DSL)
        self.assertEqual(
            [entry["id"] for entry in view["body_table"]],
            view["execution_plan"]["order"],
        )
        self.assertEqual(view["counts"]["bodies"], len(view["execution_plan"]["order"]))
        self.assertEqual(
            view["counts"]["streams"], view["execution_plan"]["streams"]
        )
        self.assertEqual(1, view["execution_plan"]["timers"])
        self.assertFalse(view["execution_plan"]["expanded"])
        self.assertEqual(0, view["execution_plan"]["eliminated"])

    def test_compile_failure_raises_config_error(self):
        with self.assertRaises(ConfigError):
            compile_view(_unknown_type_dsl())

    def test_input_dsl_not_mutated_and_serializable(self):
        for kwargs in ({}, {"expand": True, "eliminate_pure": True}):
            with self.subTest(kwargs=kwargs):
                dsl = DEMO_DSL
                before = copy.deepcopy(dsl)
                view = compile_view(dsl, **kwargs)
                self.assertEqual(before, dsl)
                json.dumps(view, ensure_ascii=False)  # 视图可整体 JSON 序列化


class ExpressionTests(unittest.TestCase):
    """任务 4：表达式控制台安全求值（AST 白名单遍历；永不抛异常，结构化返回）。"""

    _SAMPLE = {
        "a": 2,
        "b": 3,
        "list": [10, 20],
        "nested": {"deep": {"x": [5, 6]}},
        "price": 3.5,
        "name": "demo",
        "flag": True,
    }

    def _eval(self, expr, expected):
        """断言 ok 求值且值等于 expected。"""
        result = eval_expression(expr, self._SAMPLE)
        self.assertTrue(result["ok"], (expr, result))
        self.assertEqual(expected, result["value"], (expr, result))

    def _reject(self, expr, fragment):
        """断言被拒且 error 含 fragment（不抛异常）。"""
        result = eval_expression(expr, self._SAMPLE)
        self.assertFalse(result["ok"], (expr, result))
        self.assertIn(fragment, result["error"], (expr, result))

    def test_arithmetic_operators(self):
        self._eval("1 + 2 * 3", 7)
        self._eval("10 / 4", 2.5)
        self._eval("7 % 3", 1)
        self._eval("2 ** 10", 1024)
        self._eval("7 // 2", 3)
        self._eval("-sample.a + +sample.b", 1)
        self._eval("not sample.flag", False)

    def test_nested_sample_access(self):
        self._eval("sample.a + sample['b'] + sample.list[0]", 15)
        self._eval("sample.nested.deep.x[1]", 6)
        self._eval("sample.list[-1]", 20)
        self._eval("sample['nested']['deep']['x'][0]", 5)
        self._eval("sample.nested.deep['x'][0]", 5)

    def test_whitelist_functions(self):
        self._eval("abs(0 - sample.b)", 3)
        self._eval("min(sample.list)", 10)
        self._eval("max(sample.list)", 20)
        self._eval("round(2.567, 2)", 2.57)
        self._eval("floor(sample.price)", 3)
        self._eval("ceil(sample.price)", 4)
        self._eval("len(sample.list)", 2)
        self._eval("sum(sample.list)", 30)
        self._eval("len(sample.list) + sum(sample.list)", 32)
        self._eval("any([0, 1])", True)
        self._eval("all([1, 1])", True)
        self._eval("sorted([3, 1, 2])", [1, 2, 3])

    def test_logic_chains_and_ternary(self):
        self._eval("'big' if sample.a > 1 else 'small'", "big")
        self._eval("1 < sample.a < 10", True)
        self._eval("2 <= sample.a <= 2", True)
        self._eval("sample.a == 2 and sample.b == 3", True)
        self._eval("sample.a > 5 or sample.b > 5", False)
        self._eval("sample.name in ['demo', 'other']", True)
        self._eval("sample.name not in ['x']", True)
        self._eval("sample.a is not None", True)

    def test_container_literals(self):
        self._eval("[1, 2] + [3]", [1, 2, 3])
        self._eval("(1, 2)", [1, 2])  # tuple 字面量按 JSON 语义求值为 list
        self._eval("{'k': sample.a, 'j': [1]}", {"k": 2, "j": [1]})
        self._eval("[]", [])
        self._eval("{}", {})

    def test_reject_dangerous_inputs(self):
        """白名单外/危险表达式清单：一律 {ok: False}，绝不抛异常。"""
        cases = [
            ("eval('1+1')", "不允许调用"),
            ("exec('pass')", "不允许调用"),
            ("open('/etc/passwd')", "不允许调用"),
            ("__import__('os')", "不允许调用"),
            ("sample.__class__", "双下划线"),
            ("sample.run()", "方法调用"),
            ("'x'.upper()", "方法调用"),
            ("lambda x: x", "Lambda"),
            ("[x for x in sample]", "ListComp"),
            ("{k: 1 for k in sample}", "DictComp"),
            ("(x for x in sample)", "GeneratorExp"),
            ("[*sample]", "Starred"),
            ("{**sample}", "** 展开"),
            ("foo", "未知名字"),
            ("import os", "语法错误"),
            ("x = 1", "语法错误"),
            ("sample[0:1]", "切片"),
            ("sorted(sample, key=len)", "关键字参数"),
        ]
        for expr, fragment in cases:
            with self.subTest(expr=expr):
                self._reject(expr, fragment)

    def test_runtime_errors_friendly(self):
        """运行期异常 → 友好中文消息（不向上抛）。"""
        cases = [
            ("1 / 0", "除零"),
            ("sample['missing']", "缺少键"),
            ("sample.a.b", "属性不存在"),
            ("sample.list[99]", "索引越界"),
            ("1 + 'a'", "类型错误"),
            ("{}['k']", "缺少键"),
        ]
        for expr, fragment in cases:
            with self.subTest(expr=expr):
                self._reject(expr, fragment)

    def test_input_limits(self):
        self._reject("1" + " + 1" * 1200, "过长")  # > 2000 字符
        self._reject("(((", "语法错误")
        self._reject("[" * 80 + "]" * 80, "嵌套过深")  # > 64 层嵌套
        # 非字符串表达式
        for bad in (123, None, ["1"]):
            with self.subTest(bad=bad):
                result = eval_expression(bad, self._SAMPLE)
                self.assertFalse(result["ok"])
                self.assertIn("字符串", result["error"])

    def test_result_json_serializable(self):
        for expr in ("sample", "sample.list", "{'k': [1, {'j': None}]}", "'中文'"):
            with self.subTest(expr=expr):
                result = eval_expression(expr, self._SAMPLE)
                self.assertTrue(result["ok"], (expr, result))
                json.dumps(result, ensure_ascii=False)  # 结果整体可 JSON 序列化
        # 不可 JSON 序列化的值（NaN）→ ok 且转 repr 字符串并注明
        result = eval_expression("sample.x", {"x": float("nan")})
        self.assertTrue(result["ok"], result)
        self.assertEqual("nan", result["value"])
        self.assertIn("repr", result["note"])


class YamlTests(unittest.TestCase):
    """任务 4：DSL↔YAML 最小子集编解码（round-trip 幂等、类型保真、严格解析）。"""

    def test_template_graphs_round_trip_idempotent(self):
        for dsl, name in ((DEMO_DSL, "demo"), (BUSINESS_DSL, "business")):
            with self.subTest(dsl=name):
                text = dsl_to_yaml(dsl)
                self.assertTrue(text.endswith("\n"))
                self.assertEqual(dsl, yaml_to_dsl(text))
                # 幂等：再编码产生相同文本
                self.assertEqual(text, dsl_to_yaml(yaml_to_dsl(text)))

    def test_type_fidelity(self):
        payload = {
            "big_int": 9007199254740993,
            "float": 1.0,
            "float_exp": 1.5e-8,
            "bool": True,
            "false": False,
            "none": None,
            "text": "中文",
            "empty_str": "",
            "empty_dict": {},
            "empty_list": [],
            "nested": {"a": [1, {"b": None}]},
            "list_of_lists": [[], [1], [[2]]],
        }
        parsed = yaml_to_dsl(dsl_to_yaml(payload))
        self.assertEqual(payload, parsed)
        self.assertIsInstance(parsed["big_int"], int)
        self.assertNotIsInstance(parsed["big_int"], bool)
        self.assertIsInstance(parsed["float"], float)
        self.assertEqual(1.0, parsed["float"])  # 1.0 不退化为 1
        self.assertIsInstance(parsed["bool"], bool)
        self.assertIsNone(parsed["none"])
        self.assertIsInstance(parsed["empty_dict"], dict)
        self.assertIsInstance(parsed["empty_list"], list)
        # 顶层标量/列表同样可往返
        self.assertEqual([1, 2], yaml_to_dsl(dsl_to_yaml([1, 2])))
        self.assertEqual("txt", yaml_to_dsl(dsl_to_yaml("txt")))
        self.assertEqual(5, yaml_to_dsl(dsl_to_yaml(5)))

    def test_special_character_strings(self):
        values = [
            "冒号: v",
            "井#号",
            '引"号',
            "换\n行",
            "  空格  ",
            "- 前缀",
            "#comment",
            "true",
            "1.5",
            "null",
            "tab\tchar",
            "back\\slash",
        ]
        for value in values:
            with self.subTest(value=value):
                payload = {"k": value, "list": [value]}
                self.assertEqual(payload, yaml_to_dsl(dsl_to_yaml(payload)))

    def test_emit_rejects_non_json_shapes(self):
        with self.assertRaises(ConfigError):
            dsl_to_yaml({1: "a"})  # 非字符串键
        with self.assertRaises(ConfigError):
            dsl_to_yaml({"s": {1, 2}})  # set 非标量
        with self.assertRaises(ConfigError):
            dsl_to_yaml({"s": float("inf")})  # 非有限浮点

    def test_parse_rejects_tab_indentation(self):
        with self.assertRaises(ConfigError) as ctx:
            yaml_to_dsl('"a":\n\t"b": 1\n')
        self.assertIn("第 2 行", str(ctx.exception))
        self.assertIn("tab", str(ctx.exception))

    def test_parse_rejects_ambiguous_indentation(self):
        cases = [
            ('"a":\n"b": 1\n', "缺少值"),  # 子层缩进未大于父层
            ('"a": 1\n  "b": 2\n', "无法归属"),  # 同文档不定缩进
            ('"a": 1\n"b": 2\n  "c": 3\n', "无法归属"),
            ('  "a": 1\n', "顶层缩进必须为 0"),
        ]
        for text, fragment in cases:
            with self.subTest(text=text):
                with self.assertRaises(ConfigError) as ctx:
                    yaml_to_dsl(text)
                self.assertIn(fragment, str(ctx.exception))

    def test_parse_rejects_bare_words(self):
        for text in (
            "a: 1\n",
            '"a": bare\n',
            '"a": True\n',
            '"a": [x]\n',
        ):
            with self.subTest(text=text):
                with self.assertRaises(ConfigError) as ctx:
                    yaml_to_dsl(text)
                self.assertIn("裸词", str(ctx.exception))

    def test_parse_rejects_unclosed_quote(self):
        for text in ('"a: 1\n', '"a": "b\n', '"a": "b\nc": 1\n'):
            with self.subTest(text=text):
                with self.assertRaises(ConfigError) as ctx:
                    yaml_to_dsl(text)
                self.assertIn("未闭合的引号", str(ctx.exception))

    def test_parse_rejects_other_violations(self):
        cases = [
            ("", "YAML 文档为空"),
            ("   \n", "YAML 文档为空"),
            ('"a": 1\n"a": 2\n', "重复键"),
            ('"a" "b": 1\n', "多余内容"),
            ('"a": 1\n- 2\n', "同层混用"),
            ('"a": 1\n"b" 2\n', "后必须是"),
        ]
        for text, fragment in cases:
            with self.subTest(text=text):
                with self.assertRaises(ConfigError) as ctx:
                    yaml_to_dsl(text)
                self.assertIn(fragment, str(ctx.exception))
        # 非字符串输入
        with self.assertRaises(ConfigError):
            yaml_to_dsl(None)
        with self.assertRaises(ConfigError):
            yaml_to_dsl({"a": 1})


class PublishTests(unittest.TestCase):
    """任务 5：设计稿发布/版本链/回滚/篡改检测（tempdir 隔离；真实 artifacts 零污染）。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="designer_publish_")
        self.addCleanup(self._tmp.cleanup)
        self.directory = self._tmp.name
        # 真实目录常量：路由与 CLI 均落此目录（测试只用显式 tempdir）
        self.assertEqual("artifacts/designs", DEFAULT_DESIGN_DIR)

    def test_publish_list_rollback_round_trip(self):
        manifest = publish_design(
            DEMO_DSL, note="首版", operator="tester", directory=self.directory
        )
        self.assertEqual("1", manifest["version"])
        self.assertEqual("", manifest["parent"])
        self.assertEqual([manifest], list_designs(self.directory))
        rolled = rollback("1", directory=self.directory)
        self.assertEqual(DEMO_DSL, rolled["dsl"])
        self.assertEqual(manifest, rolled["manifest"])

    def test_publish_does_not_mutate_input_dsl(self):
        dsl = _chain_dsl()
        before = copy.deepcopy(dsl)
        publish_design(dsl, directory=self.directory)
        self.assertEqual(before, dsl)
        # 回滚得到的 dsl 与发布时一致（深拷贝，不与输入共享引用）
        rolled = rollback("1", directory=self.directory)
        self.assertEqual(before, rolled["dsl"])
        self.assertIsNot(rolled["dsl"], dsl)

    def test_manifest_audit_fields_complete(self):
        manifest = publish_design(
            BUSINESS_DSL, note="n1", operator="op1", directory=self.directory
        )
        self.assertEqual(
            {"version", "created", "digest", "parent", "note", "operator"},
            set(manifest),
        )
        created = datetime.datetime.fromisoformat(manifest["created"])
        delta = abs((datetime.datetime.now() - created).total_seconds())
        self.assertLess(delta, 300)  # created 可解析且为当下本地时间
        expected = hashlib.sha256(
            json.dumps(
                BUSINESS_DSL,
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        self.assertEqual(expected, manifest["digest"])
        self.assertEqual("n1", manifest["note"])
        self.assertEqual("op1", manifest["operator"])
        # <version>.json 全文结构与 manifest.json 索引
        with open(os.path.join(self.directory, "1.json"), encoding="utf-8") as handle:
            payload = json.load(handle)
        self.assertEqual({"dsl", "manifest"}, set(payload))
        self.assertEqual(BUSINESS_DSL, payload["dsl"])
        with open(
            os.path.join(self.directory, "manifest.json"), encoding="utf-8"
        ) as handle:
            index = json.load(handle)
        self.assertEqual({"versions": [manifest]}, index)

    def test_consecutive_publishes_version_chain(self):
        first = publish_design(DEMO_DSL, note="一", operator="a", directory=self.directory)
        second = publish_design(BUSINESS_DSL, note="二", operator="b", directory=self.directory)
        third = publish_design(DEMO_DSL, note="三", operator="c", directory=self.directory)
        self.assertEqual(["1", "2", "3"], [m["version"] for m in (first, second, third)])
        self.assertEqual("", first["parent"])
        self.assertEqual(first["digest"], second["parent"])
        self.assertEqual(second["digest"], third["parent"])
        self.assertEqual([first, second, third], list_designs(self.directory))
        self.assertEqual(BUSINESS_DSL, rollback("2", directory=self.directory)["dsl"])

    def test_tampered_version_rejected(self):
        publish_design(DEMO_DSL, directory=self.directory)
        path = os.path.join(self.directory, "1.json")
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)
        payload["dsl"]["version"] = "篡改"  # 篡改全文
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False)
        with self.assertRaises(ValueError) as ctx:
            rollback("1", directory=self.directory)
        self.assertIn("校验失败", str(ctx.exception))

    def test_rollback_missing_or_invalid_version(self):
        publish_design(DEMO_DSL, directory=self.directory)
        for version in ("99", "../evil", "1.json", None):
            with self.subTest(version=version):
                with self.assertRaises(ValueError):
                    rollback(version, directory=self.directory)

    def test_missing_directory_returns_empty_list(self):
        self.assertEqual([], list_designs(os.path.join(self.directory, "nope")))
        os.makedirs(os.path.join(self.directory, "empty"))
        self.assertEqual([], list_designs(os.path.join(self.directory, "empty")))

    def test_real_artifacts_not_polluted(self):
        designs_dir = ROOT / "artifacts" / "designs"
        if designs_dir.exists():
            self.assertEqual([], sorted(os.listdir(designs_dir)))


class ApplyTests(unittest.TestCase):
    """任务 5：System.apply_design 挂载语义（好图整体重建生效；坏图保留运行系统）。"""

    @staticmethod
    def _with_ctl_stream(dsl):
        """补挂载所需 ctl 流：System 装配会加 sys.timer.control（订阅 ctl），
        fixture 仅面向免挂载编译测试故缺该流（与 test_engine_frame_delay 同款声明）。"""
        mounted = copy.deepcopy(dsl)
        mounted["streams"] = list(mounted.get("streams") or []) + [
            _stream(
                "ctl",
                ["ctrl.timer.register", "ctrl.graph.switch"],
                semantics="Command",
                capacity=32,
            )
        ]
        return mounted

    @classmethod
    def setUpClass(cls):
        # 共享一个运行系统（构造不绑端口；apply_design 成功后切 LiveClock）
        cls.system = System(dsl=cls._with_ctl_stream(_chain_dsl()))

    def test_apply_good_design_rebuilds_system(self):
        good = self._with_ctl_stream(_delay_dsl())
        result = self.system.apply_design(good)
        self.assertEqual({"ok": True, "name": "custom", "bodies": 2}, result)
        self.assertEqual(good, self.system.dsl)
        self.assertEqual("custom", self.system.dsl_name)
        self.assertIsInstance(self.system.engine.body_table["demo.late"], DelayBody)

    def test_apply_bad_design_preserves_running_system(self):
        # 起点：挂载非默认图，避免依赖测试顺序
        good = self._with_ctl_stream(_delay_dsl())
        self.system.apply_design(good)
        dsl_before = copy.deepcopy(self.system.dsl)
        bodies_before = [body.id for body in self.system.compiled.bodies]
        # 编译失败的坏图：不改变运行系统
        with self.assertRaises(ValueError) as ctx:
            self.system.apply_design(_unknown_type_dsl())
        self.assertIn("图编译失败", str(ctx.exception))
        self.assertEqual(dsl_before, self.system.dsl)
        self.assertEqual(bodies_before, [body.id for body in self.system.compiled.bodies])
        # 非法载荷（非 dict / 缺 bodies）：同样保留
        for bad in ({}, None, [1], "x"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.system.apply_design(bad)
        self.assertEqual(dsl_before, self.system.dsl)
        self.assertEqual(bodies_before, [body.id for body in self.system.compiled.bodies])


class GraphMirrorTests(unittest.TestCase):
    """v2.0 §8/§11.6 应用闭环补遗：System.graph() 卡片镜像当前挂载图。

    缺陷修复：graph()["cards"] 原先永远迭代静态 CARDS 目录——设计器应用自定义图
    后引擎已挂载运行，运行甲板却仍显示 91 张目录卡（设计体不可见，设计→运行闭环
    在表现层断裂）。现卡片＝挂载图镜像：目录内体沿用目录元数据（业务甲板序/内容
    字节级不变）；目录外体按 TYPE_META 域·角色派生（域不落 11 列时按 id 前缀开列）；
    sys 定时控制体不展卡；未挂载目录卡不再以未激活占位出现。
    """

    @staticmethod
    def _with_ctl_stream(dsl):
        return ApplyTests._with_ctl_stream(dsl)

    def test_cards_mirror_custom_design_after_apply(self):
        system = System(dsl=self._with_ctl_stream(_chain_dsl()))
        good = self._with_ctl_stream(_delay_dsl())
        self.assertEqual({"ok": True, "name": "custom", "bodies": 2}, system.apply_design(good))
        graph = system.graph()
        cards = graph["cards"]
        # 卡片＝挂载图镜像：恰好 demo.mapper/demo.late（sys 定时控制体不展卡）
        self.assertEqual(["demo.mapper", "demo.late"], [card["id"] for card in cards])
        self.assertTrue(all(card["active"] for card in cards))
        # 目录外体派生：DSL label 优先为名；TYPE_META 角色定形状；id 前缀开派生列
        late = cards[1]
        self.assertEqual("帧批延迟", late["name"])
        self.assertEqual("operator", late["shape"])
        self.assertEqual("demo", late["column"])
        self.assertEqual(["demo.out"], late["subs"])
        self.assertEqual(["demo.delayed"], late["prods"])
        self.assertEqual(TYPE_META["delay"]["desc"], late["desc"])
        early = cards[0]
        # 无 DSL label 的体：名＝体的运行时 label（sdk 体默认名），镜像 bodies[].label
        early_label = next(b["label"] for b in graph["bodies"] if b["id"] == "demo.mapper")
        self.assertEqual(early_label, early["name"])
        self.assertNotEqual(early["id"], early["name"])
        self.assertEqual("demo", early["column"])
        # 派生列随图下发：恰好镜像所挂体的列集合，不重复
        keys = [col["key"] for col in graph["columns"]]
        self.assertEqual(["demo"], keys)
        self.assertEqual(["demo"], [col["title"] for col in graph["columns"]])
        # 派生卡运行字段完备（甲板渲染所需六槽/五段/函数族/健康同目录卡）
        for card in cards:
            for field in ("active", "state_bytes", "calls", "timer", "children",
                          "slots", "five", "families", "kind", "partition", "health"):
                self.assertIn(field, card)

    def test_business_deck_unchanged_by_mirror_fix(self):
        system = System(clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL)
        for _ in range(40):
            system.pump()
        graph = system.graph()
        # 业务甲板回归锚：目录序/成员全激活/11 列与目录完全一致
        self.assertEqual([card["id"] for card in CARDS], [card["id"] for card in graph["cards"]])
        self.assertTrue(all(card["active"] for card in graph["cards"]))
        self.assertEqual(COLUMNS, graph["columns"])


class RefactorLogTests(unittest.TestCase):
    """任务 5：DSL 级重构日志（record/list；design- 前缀与既有 refactor-expand-* 隔离）。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="designer_refactor_")
        self.addCleanup(self._tmp.cleanup)
        self.directory = self._tmp.name
        self.assertEqual("artifacts/refactor", DEFAULT_REFACTOR_DIR)

    @staticmethod
    def _digest(dsl):
        return hashlib.sha256(
            json.dumps(
                dsl, sort_keys=True, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
        ).hexdigest()

    def test_record_and_list_round_trip(self):
        record = record_refactor(
            "promote", DEMO_DSL, BUSINESS_DSL, note="演练", directory=self.directory
        )
        self.assertEqual(
            {
                "kind",
                "note",
                "ts",
                "from_digest",
                "to_digest",
                "semantic_diff",
                "equivalence",
                "summary",
            },
            set(record),
        )
        self.assertEqual("promote", record["kind"])
        self.assertEqual("演练", record["note"])
        self.assertIsInstance(record["ts"], float)
        self.assertEqual(self._digest(DEMO_DSL), record["from_digest"])
        self.assertEqual(self._digest(BUSINESS_DSL), record["to_digest"])
        self.assertEqual(list(SEMANTIC_DIFF), record["semantic_diff"])
        self.assertEqual(3, len(record["semantic_diff"]))
        self.assertEqual("折叠/展开外部事件序列等价（I11）", record["equivalence"])
        listed = list_refactors(self.directory)
        self.assertEqual([record], listed)
        # 文件名 design-<UTC毫秒>-<kind>.json，内容与记录一致
        files = [name for name in os.listdir(self.directory) if name.endswith(".json")]
        self.assertEqual(1, len(files), files)
        self.assertRegex(files[0], r"^design-\d{13}-promote\.json$")
        with open(os.path.join(self.directory, files[0]), encoding="utf-8") as handle:
            self.assertEqual(record, json.load(handle))

    def test_summary_diff_of_bodies_and_streams(self):
        from_dsl = {
            "version": "a",
            "bodies": [{"id": "demo.a"}, {"id": "demo.b"}],
            "streams": [{"name": "s1"}, {"name": "s2"}],
        }
        to_dsl = {
            "version": "b",
            "bodies": [{"id": "demo.b"}, {"id": "demo.c"}],
            "streams": [{"name": "s2"}, {"name": "s3"}],
        }
        record = record_refactor("fold", from_dsl, to_dsl, directory=self.directory)
        self.assertEqual(
            {"added": ["demo.c"], "removed": ["demo.a"]}, record["summary"]["bodies"]
        )
        self.assertEqual(
            {"added": ["s3"], "removed": ["s1"]}, record["summary"]["streams"]
        )

    def test_ignores_existing_expand_records_and_non_json(self):
        record_refactor("promote", DEMO_DSL, BUSINESS_DSL, directory=self.directory)
        with open(
            os.path.join(self.directory, "refactor-expand-x.json"),
            "w",
            encoding="utf-8",
        ) as handle:
            handle.write('{"action": "expand", "ts": 1.0}')
        with open(
            os.path.join(self.directory, "notes.txt"), "w", encoding="utf-8"
        ) as handle:
            handle.write("x")
        listed = list_refactors(self.directory)
        self.assertEqual(1, len(listed))
        self.assertEqual("promote", listed[0]["kind"])

    def test_list_orders_by_ts_descending(self):
        record_refactor("fold", DEMO_DSL, DEMO_DSL, directory=self.directory)
        record_refactor("expand", DEMO_DSL, DEMO_DSL, directory=self.directory)
        listed = list_refactors(self.directory)
        self.assertEqual({"fold", "expand"}, {item["kind"] for item in listed})
        self.assertGreaterEqual(listed[0]["ts"], listed[1]["ts"])
        self.assertEqual([], list_refactors(os.path.join(self.directory, "nope")))

    def test_kind_sanitized_in_filename_only(self):
        record = record_refactor(
            "promote/x", DEMO_DSL, DEMO_DSL, directory=self.directory
        )
        self.assertEqual("promote/x", record["kind"])  # 记录内保留原样
        files = [name for name in os.listdir(self.directory) if name.startswith("design-")]
        self.assertEqual(1, len(files), files)
        self.assertTrue(files[0].endswith("-promote_x.json"), files[0])

    def test_real_artifacts_not_polluted(self):
        refactor_dir = ROOT / "artifacts" / "refactor"
        if refactor_dir.exists():
            self.assertEqual(
                [],
                [name for name in os.listdir(refactor_dir) if name.startswith("design-")],
            )


class WorkbenchAnchorTests(unittest.TestCase):
    """任务 6：#designer 单页全屏工作台层锚点——层结构标记、被吸收 dz-*/design-tree/
    design-json 位于层内、design-panel 移除、六模式条/动画帧数/app.js 4398 行零改动
    不变量、ops 的 ds-on 开层与 design 键合并（ensureDesignMeta 列式缺省）标记、
    style.css 的 body.ds-on 网格布局与 .dz-tree/.rs-caliber 存续。"""

    @staticmethod
    def _ui(name):
        return (ROOT / "ui" / name).read_text(encoding="utf-8")

    def test_designer_layer_structure_markers(self):
        page = self._ui("index.html")
        for marker in (
            'id="designer"',
            'class="ds-top"',
            'class="ds-main"',
            'class="ds-lib"',
            'class="ds-canvas"',
            'class="ds-inspector"',
            'class="ds-bottom"',
            'class="ds-status"',
            '<svg class="ds-links"',
            'class="ds-nodes"',
            'id="ds-graph-name"',
            'id="ds-graph-version"',
            'id="ds-bottom-body"',
            'id="ds-status-zoom"',
            'id="ds-status-pos"',
            'id="ds-status-sel"',
            'id="ds-status-check"',
            'id="ds-status-count"',
        ):
            self.assertIn(marker, page, marker)
        self.assertEqual(10, page.count("data-ds-tab="))
        self.assertEqual(4, page.count("data-ds-phase="))
        self.assertEqual(11, page.count("data-ds-act="))
        for phase in ("design", "validate", "compile", "observe"):
            self.assertIn('data-ds-phase="%s"' % phase, page)
        for act in (
            "load", "validate", "compile", "apply", "publish",
            "rollback", "yaml", "generate", "undo", "redo", "palette",
        ):
            self.assertIn('data-ds-act="%s"' % act, page)

    def test_absorbed_dz_elements_inside_designer_layer(self):
        page = self._ui("index.html")
        layer = page.index('id="designer"')
        for marker in (
            "dz-id", "dz-in", "btn-dz-body", "dz-src", "dz-stream",
            "dz-dst", "btn-dz-link", "design-tree", "design-json",
        ):
            self.assertGreater(page.index(marker), layer, marker)
        self.assertNotIn("design-panel", page)

    def test_six_mode_bar_and_frontend_invariants(self):
        page = self._ui("index.html")
        for mode in ("run", "design", "debug", "replay", "simulate", "present"):
            self.assertIn('data-mode="%s"' % mode, page, mode)
        ops = self._ui("ops.js")
        app = self._ui("app.js")
        self.assertEqual(2, ops.count("requestAnimationFrame(frame)"))
        self.assertNotIn("requestAnimationFrame(frame)", app)
        self.assertEqual(4398, len(app.splitlines()))  # app.js 零改动证明

    def test_ops_designer_wiring_and_css_layout(self):
        ops = self._ui("ops.js")
        css = self._ui("style.css")
        self.assertIn("ds-on", ops)
        self.assertIn("ensureDesignMeta", ops)  # design 键合并（列式缺省布局）标记
        self.assertIn("/api/designer/validate", ops)
        for fn in (
            "addDzBody", "addDzLink", "delDzBody", "renderDesign",
            "syncDzStreams", "applyDesign", "loadDesign",
        ):
            self.assertIn(fn, ops, fn)
        self.assertNotIn("design-panel", ops)
        self.assertIn("body.ds-on", css)
        for marker in (
            ".ds-top", ".ds-main", ".ds-lib", ".ds-canvas",
            ".ds-inspector", ".ds-bottom", ".ds-status",
        ):
            self.assertIn(marker, css, marker)
        self.assertIn(".dz-tree", css)
        self.assertIn(".rs-caliber", css)


class CanvasAnchorTests(unittest.TestCase):
    """v2.0 任务 7：无限画布引擎锚点（视口/网格/框选/卡片/小地图/右键菜单/状态栏实时）。"""

    @staticmethod
    def _ui(name):
        return (ROOT / "ui" / name).read_text(encoding="utf-8")

    def test_canvas_elements_inside_designer_layer(self):
        page = self._ui("index.html")
        layer = page.index('id="designer"')
        for marker in (
            'class="ds-tools"',
            'id="ds-grid-t"',
            'id="ds-snap-t"',
            'id="ds-minimap"',
            'class="ds-minimap"',
            'id="ds-menu"',
            'class="ds-menu hidden"',
        ):
            self.assertGreater(page.index(marker), layer, marker)
        self.assertEqual(7, page.count("data-ds-new="))
        for kind in ("body", "event", "stream", "fn", "group", "lane", "note"):
            self.assertIn('data-ds-new="%s"' % kind, page)

    def test_ops_canvas_engine_markers(self):
        ops = self._ui("ops.js")
        self.assertEqual(2, ops.count("requestAnimationFrame(frame)"))  # 画布引擎不引入第三个动画循环
        self.assertEqual(4398, len(self._ui("app.js").splitlines()))  # app.js 零改动证明
        for marker in (
            "dsBindCanvas",  # 集中幂等绑定（DS.bound 防重复）
            "dsRenderCards",  # 卡片全量重建（事件驱动，无动画循环）
            "dsToWorld",  # 屏幕坐标 → 世界坐标
            "dsRestoreView",  # design.view 视口恢复（loadDesign）
            "dsDrawMinimap",  # 小地图重绘（点位＋视口矩形）
            "dsMiniJump",  # 小地图点击/拖拽视口居中跳转
            "dsSnapValue",  # 8px 吸附（design.view.snap）
            "dsCardFold",  # 子体区折叠态（design.nodes[id].fold 优先）
            "dsDragMove",  # 统一拖动分发（pan/box/card/note/mini）
            "dsCountIssues",  # 问题角标计数（lint.body ＋ designer.body_ids）
            "dsSelectAt",  # 点选/Shift 加选
            "dsCommitText",  # 结构变化双向刷新 #design-json
            "design.view",  # 视口持久化键
            "design.nodes",  # 拖卡落点坐标写回
            "design.groups",  # 分组/层容器
            "design.notes",  # 便签
            "0.05, 4",  # 滚轮缩放钳制 5%–400%
            "contextmenu",  # 空白右键菜单
            "stopPropagation",  # 标题条拖动截断冒泡
            "stopImmediatePropagation",  # 设计层空格拦截（不触发 app.js 暂停切换）
            "ds-space",  # 空格平移光标类
            "ds-box",  # 框选矩形
            "ds-grid-off",  # 网格关闭类
            '"ds-status-zoom"',  # 状态栏实时：缩放
            '"ds-status-pos"',  # 指针世界坐标
            '"ds-status-sel"',  # 选中集
            '"ds-status-check"',  # 校验/提示（菜单未接线项）
            '"ds-status-count"',  # 体/连线计数
        ):
            self.assertIn(marker, ops, marker)
        for marker in ("ds-grid-t", "ds-snap-t", "ds-minimap", "ds-menu"):
            self.assertIn(marker, ops, marker)

    def test_css_canvas_rules(self):
        css = self._ui("style.css")
        for marker in (
            ".ds-card", ".ds-sel", ".ds-port-in", ".ds-port-out",
            ".ds-minimap", ".ds-mini-dot", ".ds-mini-view",
            ".ds-menu", ".ds-group", ".ds-lane", ".ds-note",
            ".ds-box", ".ds-tools",
        ):
            self.assertIn(marker, css, marker)


class LinkLayoutAnchorTests(unittest.TestCase):
    """v2.0 任务 8：连线系统＋环高亮＋布局锚点（派生连线渲染/拖线建流/删连线/一键插延迟/布局 1–5/快捷键）。"""

    @staticmethod
    def _ui(name):
        return (ROOT / "ui" / name).read_text(encoding="utf-8")

    def test_link_elements_inside_designer_layer(self):
        page = self._ui("index.html")
        layer = page.index('id="designer"')
        for marker in (
            'id="ds-fix-cycle"',  # 反馈环横幅（validate 检出非延迟环显示）
            'id="ds-cycle-n"',
            'id="ds-fix-cycle-btn"',  # 一键插入延迟统一体
            'id="ds-edge-menu"',  # 连线右键菜单
            'data-ds-edge-del="1"',  # 删除连线动作（区别于 data-ds-new）
            "检测到反馈环（0）",
            "一键插入延迟统一体",
            "节点 0 · 边 0",  # 状态栏初始计数（节点/边）
        ):
            self.assertGreater(page.index(marker), layer, marker)
        self.assertEqual(7, page.count("data-ds-new="))  # 空白右键菜单 7 项不变

    def test_ops_link_system_markers(self):
        ops = self._ui("ops.js")
        # 红线不变量复证：动画循环仍恰 2 处、app.js 零改动
        self.assertEqual(2, ops.count("requestAnimationFrame(frame)"))
        self.assertEqual(4398, len(self._ui("app.js").splitlines()))
        for marker in (
            "dsDerivedLinks",  # 派生连线模型：produce×subscribe 逐对成边（自环允许、无 producer 订阅不成边）
            "dsDrawLinks",  # 连线全量重绘（命中层/可见路径/流名标签三层）
            "dsStreamTitle",  # 端口契约 tooltip（order/buffer/semantics/capacity/schema）
            "dsLinkColor",  # 色板确定性分配＋design.links 颜色覆盖键位
            "dsPortWorld",  # 端口圆点世界坐标（卡片右/左缘＋端口行 offsetTop）
            "dsLinkPath",  # 三次贝塞尔（水平控制点外伸、同对多边垂直错开、自环右凸回环）
            "dsApplyCycleState",  # validate 结果 → 环分类（非延迟红虚线/延迟琥珀/lint-error/成员卡描边）
            "dsStartLink",  # 端口拖线启动（.ds-link-preview 虚线预览）
            "dsConnectLink",  # 拖线落点建流（out 复用既有流 / ＋新流端口草稿流＋自动 dsValidate）
            "dsStreamTaken",  # 流名占用去重
            "dsDeleteLink",  # 右键删除连线（subscribe 移除引用；无订阅草稿连带清契约/产出）
            "dsFixCycle",  # 一键插入延迟统一体（首个非延迟环首边断点）
            "dsLayoutBackup",  # 布局前手动排布快照（键 1/Ctrl+Z 恢复基准）
            "dsLayoutFree",  # 布局 1：自由（恢复手动排布快照）
            "dsLayoutLayer",  # 布局 2：层（按泳道分带）
            "dsLayoutTree",  # 布局 3：树（包含树递归）
            "dsLayoutForce",  # 布局 4：力导向（连线密度）
            "dsLayoutRing",  # 布局 5：环形（分组簇）
            "dsUndoLast",  # Ctrl+Z 单级撤销布局
            "dsDispatchLayout",  # 键 1–5 分派入口
            "dsLaneOf",  # lane 归属（显式 members 优先，坐标矩形回落）
            "DS_LINK_PALETTE",  # 连线固定 10 色板
            "DS_LAYOUTS",  # 快捷键 1–5 布局分派表
            'createElementNS(DS_SVG, "path")',  # SVG path 创建（连线命中/可见层）
            'createElementNS(DS_SVG, "text")',  # SVG 流名标签
            '" C "',  # 三次贝塞尔曲线段（水平控制点）
            "ds-link-cycle",  # 非延迟环成员边红虚线
            "ds-link-delayed",  # 延迟环成员边琥珀虚线
            "ds-link-bad",  # 涉流 lint error 边红实线
            "ds-link-sel",  # 选中连线描边加粗
            "ds-card-cycle",  # 环成员卡描边
            "ds.draft.",  # 草稿流名前缀（删除连带清理仅限此前缀）
            '"FIFO"',  # 草稿流契约缺省：顺序
            '"Bounded"',  # 缓冲
            '"Snapshot"',  # 语义
            "capacity: 64",  # 容量（字段名照 graph.py 流契约）
            'type: "delay"',  # 延迟统一体类型
            "params: { frames: 1 }",  # 延迟帧数
            "环延迟",  # 延迟体 label
            "检测到反馈环（",  # 横幅文案（validate 驱动）
            '"1": dsLayoutFree',  # 快捷键 1–5 → 布局分派表
            '"2": dsLayoutLayer',
            '"3": dsLayoutTree',
            '"4": dsLayoutForce',
            '"5": dsLayoutRing',
            'key === "z" || key === "Z"',  # Ctrl/Cmd+Z 撤销布局
            "环内订阅",  # 环内订阅者 s→s2 重接（非环订阅者保持 s）
            "? s2 : name",  # 订阅重接替换表达式
            "design.links",  # 连线颜色覆盖键位（预留）
            "只重排坐标",  # 布局只写坐标回 design.nodes、不改结构
            "ITER = 60",  # 力导向固定 60 轮（确定性、无随机）
            "depth * 280",  # 树布局子体向右缩进 280
            "K * 160",  # 环形簇心环半径
            '"节点 "',  # 状态栏节点计数
            '" · 边 "',  # 状态栏边计数
            "#ds-fix-cycle",  # 横幅接线（ops 侧）
            "#ds-edge-menu",  # 边菜单接线（ops 侧）
        ):
            self.assertIn(marker, ops, marker)

    def test_css_link_rules(self):
        css = self._ui("style.css")
        for marker in (
            ".ds-link",  # 可见路径基类
            ".ds-link-hit",  # 透明宽描边命中层（pointer-events:stroke）
            ".ds-link-label",  # 流名标签（paint-order 描边防糊底）
            ".ds-link-preview",  # 拖线预览虚线
            ".ds-link-cycle",  # 非延迟环红虚线
            ".ds-link-delayed",  # 延迟环琥珀虚线
            ".ds-link-bad",  # lint error 红实线加粗
            ".ds-link-sel",  # 选中加粗（置于着色规则之后）
            ".ds-card-cycle",  # 环成员卡描边
            ".ds-fix-cycle",  # 反馈环横幅
            ".ds-edge-menu",  # 连线右键小菜单
            "pointer-events: none",  # .ds-nodes 事件穿透（下层连线命中层可点）
            "pointer-events: auto",  # 卡片/便签恢复交互
        ):
            self.assertIn(marker, css, marker)


class LibraryAnchorTests(unittest.TestCase):
    """v2.0 任务 9：左侧资源库锚点（九区结构/搜索/最近收藏★/拖拽建体 ghost/双击插入复合子体/
    类型弹层/模板与空白设计换装/右键菜单全接线/分组行管理/目录缓存与失败重试）。"""

    @staticmethod
    def _ui(name):
        return (ROOT / "ui" / name).read_text(encoding="utf-8")

    def test_library_elements_inside_designer_layer(self):
        page = self._ui("index.html")
        layer = page.index('id="designer"')
        for marker in (
            'id="ds-lib-search"',  # 资源库搜索（类型/标签/描述/角色）
            'id="ds-lib-err"',  # 目录加载失败横幅
            'id="ds-lib-retry"',  # 重试按钮
            'id="ds-lib-body"',  # 九区容器
            'id="ds-lib-recent"',  # 最近/收藏
            'id="ds-lib-types"',  # 我的统一体（12 域分组）
            'id="ds-lib-events"',  # 事件字典（只读）
            'id="ds-lib-streams"',  # 流契约（只读）
            'id="ds-lib-formulas"',  # 函数（只读）
            'id="ds-lib-timers"',  # 定时 kind（只读）
            'id="ds-lib-tpl-list"',  # 模板库
            'id="ds-lib-blank"',  # 新建空白设计
            'id="ds-lib-groups"',  # 分组/层/泳道
            'id="ds-lib-grp-kind"',  # 新建分组 kind 下拉
            'id="ds-lib-grp-new"',  # 新建分组按钮
            'id="ds-lib-menu"',  # 右键类型选择弹层
            'id="ds-lib-menu-search"',  # 弹层搜索
            'id="ds-lib-menu-list"',  # 弹层类型列表
            'id="design-tree"',  # 设计树存续（九区之一）
            "新建空白设计",
        ):
            self.assertGreater(page.index(marker), layer, marker)
        for key in ("tree", "recent", "types", "events", "streams",
                    "formulas", "timers", "templates", "groups"):
            self.assertIn('data-lib-sec="%s"' % key, page, key)
        self.assertEqual(9, page.count("data-lib-sec="))  # 九区固定顺序
        self.assertEqual(7, page.count("data-ds-new="))  # 右键菜单 7 项不变
        self.assertNotIn("由资源库任务接线", page)  # 占位注释已随接线移除

    def test_ops_library_markers(self):
        ops = self._ui("ops.js")
        # 红线不变量复证：动画循环仍恰 2 处、app.js 零改动
        self.assertEqual(2, ops.count("requestAnimationFrame(frame)"))
        self.assertEqual(4398, len(self._ui("app.js").splitlines()))
        for marker in (
            "DS_LIB",  # 资源库状态（目录缓存/搜索/折叠/拖拽单例）
            "dsBindLib",  # 幂等绑定（DS_LIB.bound 防重复）
            "dsFetchCatalog",  # /api/designer/catalog 拉取（loadDesign 后重拉）
            "dsRenderLib",  # 全量渲染（dsRefreshAll 事件驱动重建，无动画循环）
            "dsLibStore",  # localStorage 读取（损坏回落空）
            "dsLibPushRecent",  # 最近 ≤8（ds.recent 去重置顶）
            "dsLibToggleFav",  # 收藏 ★ ≤20（ds.fav）
            "dsLibTypeMatch",  # 搜索匹配（类型/标签/描述/角色）
            "dsRenderLibRecent",
            "dsRenderLibTypes",  # 12 域分组（域头计数/默认收起/搜索命中强制展开）
            "dsRenderLibEvents",
            "dsRenderLibStreams",
            "dsRenderLibFormulas",
            "dsRenderLibTimers",
            "dsRenderLibTemplates",
            "dsRenderLibGroups",
            "dsLibRenameGroup",  # 分组改名（prompt）
            "dsLibDeleteGroup",  # 分组删除（confirm，仅删分组框）
            "dsLibNewGroup",  # 分组新建（kind 下拉＋prompt；grp.N/lane.N 去重）
            "dsAllBodyIds",  # 全体 id 集（含复合子体递归）
            "dsLibPrefill",  # 订阅/产出预填＝提示 ∩ 当前流
            "dsCreateBody",  # 建体核心（<type>.<n> 去重、8px 吸附、params 深拷贝）
            "dsInsertType",  # 双击插入（选中复合体＝子体 父id.类型.n；否则视口中心）
            "dsLibDragMove",  # 拖拽 ghost（5px 阈值启动）
            "dsLibDragEnd",  # 画布内松手建体/画布外取消
            "dsOpenTypePicker",  # 右键类型弹层（落点=DS.menuAt）
            "dsRenderTypePicker",
            "dsAddEventKind",  # design.events[kind] 登记
            "dsAddStreamContract",  # 流草稿契约（subject/FIFO/Bounded/Snapshot/64）
            "dsExpandFormulas",  # 函数只读展开＋提示
            "dsAdoptDesign",  # 换装链（模板/空白共用：深拷贝→ensure→刷新→校验）
            "dsLoadTemplate",  # 模板载入（确认→拉取→换装）
            "dsBlankDesign",  # 新建空白设计（confirm→最小 DSL）
            "/api/designer/catalog",
            "/api/designer/template",
            '"ds.recent"',  # 最近键（≤8）
            '"ds.fav"',  # 收藏键（≤20）
            "design.events",  # 事件登记容器
            "未命名设计",  # 空白设计名
            "松开创建",  # ghost 进入画布态文案
            "ds-lib-ghost",  # 拖拽 ghost 类
            "ds-lib-dragging",  # 拖拽中禁文本选择类
            "csv 模板需要 csv_path",  # csv 模板缺参提示
            "formulas/ 封存，仅可引用",  # 函数只读提示
            "while (taken.has(",  # id 去重循环
            "names.has(",  # 预填交集判定
            "JSON.parse(JSON.stringify(",  # 深拷贝（params/换装/快照）
            "window.confirm(",  # 模板/空白/删分组确认
            "window.prompt(",  # 事件/流/分组/csv_path 输入
            "data-lib-menu-type",  # 类型弹层条目数据键
            "ds-lib-star",  # ★ 按钮类
            "data-star",  # ★ 数据键
            '"#ds-lib-menu"',  # 画布点按/右键/外点收起排除
        ):
            self.assertIn(marker, ops, marker)
        # 挂钩：进入设计模式绑定、loadDesign 重拉目录、结构刷新联动渲染、ensure 补 events 容器
        self.assertIn("dsBindLib(); // 任务 9", ops)
        self.assertIn("dsFetchCatalog(); // 任务 9", ops)
        self.assertIn("dsRenderLib(); // 任务 9", ops)
        self.assertIn("dsl.design.events = {}", ops)
        # 右键菜单占位文案移除（四项已全接线）
        self.assertNotIn("由资源库任务接线", ops)

    def test_css_library_rules(self):
        css = self._ui("style.css")
        for marker in (
            ".ds-lib-search",  # 搜索框
            ".ds-lib-err",  # 失败横幅（.hidden 收起）
            ".ds-lib-body",  # 九区滚动容器
            ".ds-lib-sec",  # 区块折叠
            ".ds-lib-head",  # 区块头（计数＋箭头）
            ".ds-lib-n",  # 计数徽标
            ".ds-lib-fold",  # 折叠内容
            ".ds-lib-sub",  # 收藏/最近子标签
            ".ds-lib-hint",  # 空提示
            ".ds-lib-dom",  # 域分组
            ".ds-lib-dom-head",  # 域头
            ".ds-lib-item",  # 类型条目
            ".ds-lib-star",  # ★
            ".ds-lib-row",  # 只读行（事件/流/函数/定时）
            ".ds-lib-tpl",  # 模板行
            ".ds-lib-blank",  # 新建空白设计
            ".ds-lib-grp",  # 分组行
            ".ds-lib-grp-ops",  # 改名/删除
            ".ds-lib-grp-new",  # 新建分组行
            ".ds-lib-ghost",  # 拖拽 ghost
            "ds-lib-dragging",  # 拖拽禁选择
            ".ds-lib-menu",  # 类型弹层
            ".ds-lib-menu-item",  # 弹层条目
            "280px minmax(0, 1fr) 320px",  # 左栏 260→280
            ".ds-lib .dz-tree",  # 设计树高度钳制（九区之一）
        ):
            self.assertIn(marker, css, marker)


class InspectorAnchorTests(unittest.TestCase):
    """v2.0 任务 10a：检查器锚点（六页签条/项目级设置/身份/角色页含 id 重命名全图引用同步/
    函数/参数/表达式页含试算与固定签名行/通用撤销/重做快照栈 28 处接线/Ctrl+Z·Y·Shift+Z
    与顶栏按钮/state·io·timer·fold 页占位）。"""

    @staticmethod
    def _ui(name):
        return (ROOT / "ui" / name).read_text(encoding="utf-8")

    def test_inspector_tabs_inside_designer_layer(self):
        page = self._ui("index.html")
        layer = page.index('id="designer"')
        # 六页签条（identity/state/io/fn/timer/fold）与内容容器落在检查器栏（#designer 层内）
        for marker in (
            'class="ds-insp-tabs"',
            'data-ds-insp="identity"',
            'data-ds-insp="state"',
            'data-ds-insp="io"',
            'data-ds-insp="fn"',
            'data-ds-insp="timer"',
            'data-ds-insp="fold"',
            'id="ds-insp-body"',
            "身份/角色",
            "State Schema",
            "订阅/产出",
            "函数/参数/表达式",
            "定时注册",
            "折叠/版本/快照",
        ):
            self.assertGreater(page.index(marker), layer, marker)
        self.assertEqual(6, page.count("data-ds-insp="))  # 六页签固定
        # dz 表单与 DSL 文本框仍在检查器栏（页签条之下、层内）
        self.assertGreater(page.index('id="dz-id"'), page.index('id="ds-insp-body"'))
        self.assertGreater(page.index('id="design-json"'), page.index('id="ds-insp-body"'))
        self.assertEqual(11, page.count("data-ds-act="))  # 主操作计数（v6.0 生成产物钮入列）
        self.assertNotIn('data-ds-act="undo" disabled', page)  # 撤销按钮已启用
        self.assertNotIn('data-ds-act="redo" disabled', page)  # 重做按钮已启用

    def test_ops_undo_redo_stack(self):
        ops = self._ui("ops.js")
        # 快照栈核心：DS.undo/DS.redo 双栈、快照拍摄（dsl/sel/view 深拷贝）、上限 100、重做清空
        for marker in (
            "undo: [],",
            "redo: [],",
            "function dsSnapshot()",
            "dsl: JSON.parse(JSON.stringify(dsl))",
            "sel: Array.from(DS.sel)",
            "view: JSON.parse(JSON.stringify(DS.view))",
            "function dsPushUndo(label)",
            "DS.redo.length = 0",
            "if (DS.undo.length > 100) DS.undo.shift();",
            "function dsApplySnapshot(snap)",
            "function dsUndoLast()",
            "function dsRedo()",
        ):
            self.assertIn(marker, ops, marker)
        # 快照应用恢复三件套：DSL／选择集／视图（网格/吸附开关组按钮态同步）
        for marker in (
            "OPS.designDsl = data.dsl;",
            "DS.sel = new Set((data.sel || []).map(String));",
            '"ds-grid-t"',
            '"ds-snap-t"',
            "dsApplyView();",
        ):
            self.assertIn(marker, ops, marker)
        self.assertGreaterEqual(ops.count("dsPushUndo("), 29)  # 定义 1 ＋ 接线 28 处
        # 快捷键：Ctrl/Cmd+Z 撤销、Shift+Z 与 Ctrl/Cmd+Y 重做（z 分支锚点措辞保持原样）
        self.assertIn('key === "z" || key === "Z"', ops)
        self.assertIn('key === "y" || key === "Y"', ops)
        self.assertIn("if (event.shiftKey) dsRedo();", ops)
        # 顶栏撤销/重做按钮接线
        self.assertIn("[data-ds-act='undo']", ops)
        self.assertIn("[data-ds-act='redo']", ops)

    def test_ops_inspector_framework(self):
        ops = self._ui("ops.js")
        # 检查器状态、渲染入口与幂等绑定
        for marker in (
            "const DS_INSP = {",
            "function dsRenderInspector()",
            "function dsBindInspector()",
            "function dsInspTabsSync()",
            "function dsInspFindBody(dsl, id)",
            "function dsInspTimerCount(dsl)",
            "function dsInspError(message)",
            "function dsInspHex(value)",
            "function dsInspExprKey(key)",
        ):
            self.assertIn(marker, ops, marker)
        # 渲染挂钩：结构刷新（dsRefreshAll）与选择变化（dsPaintSel）联动
        self.assertGreaterEqual(ops.count("dsRenderInspector(); // 任务 10a"), 2)
        # 绑定挂钩：进入设计模式与 loadDesign 双入口（幂等）
        self.assertGreaterEqual(ops.count("dsBindInspector(); // 任务 10a"), 2)
        # 渲染四态：项目级设置/六页签单选/多选批量面板/连线选中提示
        for marker in (
            "function dsInspProjectHtml(dsl)",
            "function dsInspIdentityHtml(dsl, hit)",
            "function dsInspFnHtml(dsl, hit)",
            "function dsInspBatchHtml(dsl)",
            "已选中连线",
        ):
            self.assertIn(marker, ops, marker)
        # 身份页：id 重命名全图引用同步（children/dispatch[].child/design 四键元数据/DS.sel）
        for marker in (
            "function dsInspRename(dsl, hit, input)",
            "rule.child = toId;",
            '"nodes", "colors", "remarks", "display_fields"',
            'ds-insp-badge">容器</em>',
            'ds-insp-badge pure">纯组织</em>',
            "父统一体",
            'data-ds-insp-btn="fold"',
            "function dsInspFoldToggle(dsl, hit)",
            'data-ds-insp-field="color"',
            "dsl.design.colors[id] = dsInspHex(input.value) || input.value;",
            'data-ds-insp-field="remarks"',
            'dsl.design.remarks[id] = String(input.value || "");',
            'data-ds-insp-btn="delete"',
            "function dsInspDeleteBody(dsl, hit)",
        ):
            self.assertIn(marker, ops, marker)
        # 项目级字段与视图镜像：图名/版本（顶栏显示同步）/网格/吸附开关
        for marker in (
            'data-ds-insp-field="graph-name"',
            'data-ds-insp-field="graph-version"',
            'data-ds-insp-btn="grid"',
            'data-ds-insp-btn="snap"',
            '"ds-graph-name"',
            '"ds-graph-version"',
        ):
            self.assertIn(marker, ops, marker)
        # fn 页：TYPE_META params 形状逐键表单、表达式试算、固定签名行、公式只读引用
        for marker in (
            "function dsInspParamCommit(input, body)",
            'data-ds-insp-param="',
            "function dsInspEvalExpr(btn)",
            'postJSON("/api/designer/expression"',
            "sample: {}",
            "试算",
            "fn(state,events)->(state,events)",
            "function dsInspFormulasHtml()",
            "公式引用",
        ):
            self.assertIn(marker, ops, marker)
        # 占位收口：任务 11a 两处「由后续任务接线」改写为「完整控制台见底部·表达式页签」，全文清零
        # （任务 10b 填充 state/io/timer 三页签；任务 10c 填充 fold 页签；任务 10d 多选批量面板：占位删除）
        self.assertEqual(2, ops.count("完整控制台见底部·表达式页签"))
        self.assertEqual(0, ops.count("由后续任务接线"))
        # 红线不变量复证：动画循环仍恰 2 处、app.js 零改动 4398 行
        self.assertEqual(2, ops.count("requestAnimationFrame(frame)"))
        self.assertEqual(4398, len(self._ui("app.js").splitlines()))

    def test_css_inspector_rules(self):
        css = self._ui("style.css")
        for marker in (
            ".ds-insp-tabs",
            ".ds-insp-tabs button.on",
            ".ds-insp-body",
            ".ds-insp-field",
            ".ds-insp-stack",
            ".ds-insp-ro",
            ".ds-insp-badge",
            ".ds-insp-badge.pure",
            ".ds-insp-ops",
            ".ds-insp-danger",
            ".ds-insp-stats",
            ".ds-insp-hint",
            ".ds-insp-sub",
            ".ds-insp-sig",
            ".ds-insp-fam",
            ".ds-insp-err",
            ".ds-insp-eval-btn",
            ".ds-insp-eval-out.bad",
        ):
            self.assertIn(marker, css, marker)


class StateIoTimerAnchorTests(unittest.TestCase):
    """v2.0 任务 10b：检查器三页签锚点——State Schema（六槽摘要键归类镜像 slots.py
    两阶段/local_state 键值编辑 JSON 失败回落字符串/展示字段 design.display_fields
    复选＋卡片 State 行 dsStateSummary 优先读取/快照 slot 只读编译产物注）、订阅/
    产出（流引用两列行删加/datalist、订阅过滤只读注、背压 buffer/capacity 写
    dsl.streams、缺契约一键草稿 subject/FIFO/Bounded/Snapshot/64）、定时注册
    （timers kind/interval/end_time/child 编辑、kind 下拉源＝目录 timer_kinds、
    子体拆分预览折叠代理/展开拆分、next_trigger 只读拉取回落任务 11）、每条编辑链
    dsPushUndo→写回→dsRefreshAll→dsValidate、渲染聚焦跳过与动画循环不变量。"""

    @staticmethod
    def _ui(name):
        return (ROOT / "ui" / name).read_text(encoding="utf-8")

    def test_state_tab_anchors(self):
        ops = self._ui("ops.js")
        for marker in (
            "function dsInspStateHtml(dsl, hit)",
            "const DS_SLOTS = [",  # 六槽键归类表（镜像 config/slots.py SLOTS patterns）
            "function dsSlotOf(key)",  # 两阶段归类：精确→子串，未命中＝未归类
            '"L", ["buf", "window", "last_weights", "ema", "closes", "history", "returns"]',
            '"E", ["pool", "positions", "orders", "accounts"]',
            '"C", ["children"]',
            '"B", ["bindings"]',
            '"S", ["count", "acc", "hist", "gauge"]',
            '"V", ["cov", "ranks", "weights"]',
            "function dsInspValueText(value)",
            "状态由类型定义，应用后六槽（L/E/C/B/S/V）可见。",  # 简单体六槽提示
            'data-ds-insp-field="display"',  # 展示字段复选（走 dsInspFieldCommit display 分支）
            'dsl.design.display_fields[id] = next;',
            "OPS.designDsl.design.display_fields ? OPS.designDsl.design.display_fields[id] : null",  # dsStateSummary 优先读取
            'data-ds-insp-btn="ls-del"',
            'data-ds-insp-btn="ls-add"',
            'data-ds-insp-ls="@@new-key"',  # 新增行输入不随 change 提交（@@ 前缀守卫）
            "function dsInspLsCommit(input, dsl)",
            "function dsInspLsAdd(dsl, hit)",
            "function dsInspLsDel(dsl, hit, btn)",
            "值按 JSON 解析、失败回落字符串并提示",  # JSON 解析失败回落字符串
            "已按字符串写入",  # 失败回落在提示区标注
            "—（DSL 体节点无快照槽键；六槽为编译产物，视图见底部面板）",  # 快照 slot 只读
        ):
            self.assertIn(marker, ops, marker)
        # display_fields 缺省初始化（ensureDesignMeta）与空列表回落（勾选全清删键）
        self.assertIn("dsl.design.display_fields = {};", ops)
        self.assertIn("else delete dsl.design.display_fields[id];", ops)

    def test_io_tab_anchors(self):
        ops = self._ui("ops.js")
        for marker in (
            "function dsInspIoHtml(dsl, hit)",
            'data-ds-insp-btn="ref-del"',
            'data-ds-insp-btn="ref-add"',
            'data-ds-insp-ref="',  # 加行输入（datalist＝既有流名，允许新名）
            'list="ds-insp-streams"',
            "订阅过滤由路由体（composite dispatch kinds/subjects）在图内实现",  # 过滤只读注
            "复合统一体编译端口由子体并集派生",  # 复合体端口并集派生注
            'data-ds-insp-contract="buffer"',
            'data-ds-insp-contract="capacity"',
            "契约影响全部引用方",  # 背压契约共享提示
            'data-ds-insp-btn="stream-draft"',  # 缺契约一键草稿
            "function dsInspContractCommit(input, dsl)",
            "function dsInspStreamDraft(dsl, btn)",
            "function dsInspRefAdd(dsl, hit, btn)",
            "function dsInspRefDel(dsl, hit, btn)",
            "subject/FIFO/Bounded/Snapshot/64",  # 草稿回显文案
        ):
            self.assertIn(marker, ops, marker)
        # 草稿契约字段与任务 8 拖线/右键新建流同源
        for marker in ('key: "subject"', 'order: "FIFO"', 'buffer: "Bounded"',
                       'semantics: "Snapshot"', "capacity: 64,"):
            self.assertIn(marker, ops, marker)
        # 背压 buffer 选项全集（DSL 契约既有口径）
        self.assertIn('["Bounded", "Latest"].map(function (opt)', ops)

    def test_timer_tab_anchors(self):
        ops = self._ui("ops.js")
        for marker in (
            "function dsInspTimerHtml(dsl, hit)",
            'data-ds-insp-timer="kind"',
            'data-ds-insp-timer="interval"',
            'data-ds-insp-timer="end_time"',
            'data-ds-insp-timer="child"',
            'data-ds-insp-timer="new-kind"',
            'data-ds-insp-btn="timer-del"',
            'data-ds-insp-btn="timer-add"',
            'list="ds-insp-kinds"',  # kind 下拉 datalist
            "DS_LIB.catalog.timer_kinds",  # 下拉源＝设计器目录 timer_kinds
            "function dsInspTimerCommit(input, dsl)",
            "function dsInspTimerAdd(dsl, hit)",
            "function dsInspTimerDel(dsl, hit, btn)",
            "子体拆分预览（只读）",
            "折叠态＝父体名下代理 kind",  # 折叠态代理注册预览
            "展开态＝拆至子体 timer_specs",  # 展开态拆分预览
            "展开态＝不注册（目标不在 child_table）",  # 坏目标展开态预览
            "不在 children：折叠态到时路由失败",  # 坏目标警示
            "function dsInspNextTrigger()",
            'getJSON("/api/telemetry")',
            "应用后于底部定时器堆页签查看，任务 11",  # next_trigger 回落提示（任务 11）
            "—（运行态无该体（含子体）定时注册；应用后于底部定时器堆页签查看，任务 11）",
            "非复合体的 DSL timers 仅计入注册表视图（designer._timer_registry），不产生运行时注册",
            "trigSeq",  # 过期令牌字段（DS_INSP）
        ):
            self.assertIn(marker, ops, marker)
        # interval 单位＝引擎时间秒（DSL 实际口径；任务文「毫秒」按 DSL 现实修正）
        self.assertIn("引擎时间单位（秒）", ops)
        # 新增条目缺省口径＝graph.py（interval 1.0）
        self.assertIn("interval: 1.0", ops)

    def test_commit_chain_and_delegation(self):
        ops = self._ui("ops.js")
        # 三页签每条编辑链：dsPushUndo → 写回 → dsRefreshAll → dsValidate
        for fn in ("dsInspLsCommit", "dsInspLsAdd", "dsInspLsDel", "dsInspRefAdd",
                   "dsInspRefDel", "dsInspContractCommit", "dsInspStreamDraft",
                   "dsInspTimerCommit", "dsInspTimerAdd", "dsInspTimerDel"):
            start = ops.index("function " + fn + "(")
            end = ops.index("\n  }", start)
            body = ops[start:end]
            self.assertIn("dsPushUndo(", body, fn)
            self.assertIn("dsRefreshAll()", body, fn)
            self.assertIn("dsValidate()", body, fn)
        # 展示字段复选提交同样走撤销栈（dsInspFieldCommit display 分支）
        start = ops.index('if (field === "display")')
        end = ops.index("\n    }", start)
        self.assertIn("dsPushUndo(", ops[start:end])
        self.assertIn("dsRefreshAll()", ops[start:end])
        # 绑定委托扩展：change 选择器含三页签控件、click 分发行钮七动作
        self.assertIn(
            "[data-ds-insp-field], [data-ds-insp-param], [data-ds-insp-ls], "
            "[data-ds-insp-contract], [data-ds-insp-timer]", ops)
        for act in ("ref-del", "ref-add", "ls-del", "ls-add", "stream-draft", "timer-del", "timer-add"):
            self.assertIn('act === "' + act + '"', ops, act)
        # 渲染入口三页签接线＋渲染后 timer 页 next_trigger 拉取钩
        self.assertIn("html = dsInspStateHtml(dsl, hit);", ops)
        self.assertIn("html = dsInspIoHtml(dsl, hit);", ops)
        self.assertIn("html = dsInspTimerHtml(dsl, hit);", ops)
        self.assertIn("if (DS_INSP.tab === \"timer\" && !DS.linkSel && DS.sel.size === 1)", ops)
        # 红线不变量复证：动画循环仍恰 2 处、app.js 零改动 4398 行、占位收口清零
        # （任务 10d 已接多选批量面板——多选占位删除；任务 11a 表达式控制台占位改写清零）
        self.assertEqual(2, ops.count("requestAnimationFrame(frame)"))
        self.assertEqual(4398, len(self._ui("app.js").splitlines()))
        self.assertEqual(0, ops.count("由后续任务接线"))

    def test_css_state_io_timer_rules(self):
        css = self._ui("style.css")
        for marker in (
            ".ds-insp-row",
            ".ds-insp-x",
            ".ds-insp-cols",
            ".ds-insp-col",
            ".ds-insp-check",
            ".ds-insp-slot",
            ".ds-insp-contract",
            ".ds-insp-timer-row",
            ".ds-insp-timer-row.ds-insp-bad",
            ".ds-insp-bad-txt",
            ".ds-insp-mini",
        ):
            self.assertIn(marker, css, marker)


class FoldRefactorAnchorTests(unittest.TestCase):
    """v2.0 任务 10c：折叠/版本/快照页锚点——fold 页签单选填充（折叠展开与画布双击/
    身份页同键 design.nodes[id].fold、同链 dsInspFoldToggle）；提升复合体＝顶层简单体
    包一层 composite（<体id>.grp 命名 dsAllBodyIds 去重、label 继承原体、role=container、
    folded=true（与 clean.hotspot 典范同构的折叠容器编译口径；画布展开走视图折叠键）、
    children=[原体原样 id 不变]、dispatch 由子体订阅流 schema kinds 自动派生
    [{child,kinds}]（未声明流回落流名）、timers 迁为 [{child,kind,interval,end_time?}]
    迁毕清叶键、local_state={}、design.nodes 新复合体=原坐标偏移 -20/-40）；降合＝子体逐个升顶层
    （id/订阅/产出/params 原样、timers 迁回子体 timers +=＋坏目标跳过＋叶体仅注册表
    视图警示、dispatch/local_state 随复合体移除、design.nodes 子体=复合体坐标＋级联
    偏移、复合体四键元数据清理、嵌套降合外层悬空 dispatch/timers 引用清理、DS.sel
    切首个升顶层子体）；双向强制重构记录
    design.refactors.push({kind,from_dsl,to_dsl,note})（前后 JSON 深拷贝快照；发布
    入账走 publish_with_refactors）；ensureDesignMeta 增 refactors 缺省；版本只读行
    （发布/回滚走顶栏与命令面板打开的发布对话框，任务 12）；快照视图只读（composite=local_state 键值
    清单、简单体提示）；删除检验（身份页/折叠页共用 dsInspDeleteBody、删后自动
    dsValidate 一行摘要）；提交链 confirm→ensureDesignMeta→深拷贝→dsPushUndo→变换→
    refactors.push→dsRefreshAll→dsValidate；点击分发 promote/demote 接线；fold 占位
    删除（剩余 3＝多选批量占位＋fn 页表达式控制台提示＋试算注释）。"""

    @staticmethod
    def _ui(name):
        return (ROOT / "ui" / name).read_text(encoding="utf-8")

    def test_fold_tab_render_and_placeholder_removed(self):
        ops = self._ui("ops.js")
        # 渲染接线：fold 页签单选走 dsInspFoldHtml（fold 占位文案删除）
        self.assertIn("function dsInspFoldHtml(dsl, hit)", ops)
        self.assertIn("html = dsInspFoldHtml(dsl, hit);", ops)
        self.assertNotIn("折叠/版本/快照页（版本 diff、快照管理）由后续任务接线", ops)
        fold = ops[ops.index("function dsInspFoldHtml(dsl, hit)"):
                   ops.index("function dsInspPromote(dsl, hit)")]
        # 页结构：折叠展开（同键同链 fold）＋提升/降合按钮＋版本只读＋快照视图＋删除检验
        for marker in (
            'data-ds-insp-btn="fold"',
            'data-ds-insp-btn="promote"',
            "提升为复合体",
            'data-ds-insp-btn="demote"',
            "降合：子体展开升顶层",
            "叶体 timers 仅计入注册表视图、编译不注册运行时，如需运行时定时请保持复合体",
            "（只读；发布/回滚走顶栏与命令面板的发布对话框）",
            "编译产物快照视图见底部面板",
            "键值只读（编辑走 State Schema 页）",
            "简单体无 local_state 快照段",
            'data-ds-insp-btn="delete"',
            "删除检验（删后自动校验）",
        ):
            self.assertIn(marker, fold, marker)

    def test_promote_transform(self):
        ops = self._ui("ops.js")
        promote = ops[ops.index("function dsInspPromote(dsl, hit)"):
                      ops.index("function dsInspDemote(dsl, hit)")]
        # 新 composite 字段全集：id=<体id>.grp（dsAllBodyIds 去重）、label 继承、role=
        # container、folded=false、children=[原体原样]、dispatch 自动派生、local_state={}
        for marker in (
            'let newId = id + ".grp";',
            'while (taken.has(newId)) newId += ".grp";',
            "dsAllBodyIds(dsl)",
            "label: String(body.label || id),",
            'role: "container",',
            "folded: true,",
            "children: [body],",
            "dispatch: [{ child: id, kinds: kinds }],",
            "local_state: {},",
        ):
            self.assertIn(marker, promote, marker)
        # dispatch 自动派生：kinds＝子体订阅流的 schema kinds（dsl.streams 查表、未声明流
        # 回落流名、去重——folded 路由按 kind 命中，E-PORT-09 可达）
        for marker in (
            "const schemaKinds = {};",
            "schemaKinds[String(stream.name)] = ((Array.isArray(stream.schema) && stream.schema.length)",
            "const kinds = [];",
            "(schemaKinds[String(name)] || [String(name)]).forEach(function (kind) {",
            "if (kinds.indexOf(kind) < 0) kinds.push(kind);",
        ):
            self.assertIn(marker, promote, marker)
        # timers 迁移：[{child,kind,interval,end_time?}]，迁毕清叶键（叶 timers 仅注册表视图）
        for marker in (
            "composite.timers = body.timers.map(",
            "{ child: id, kind: String(spec && spec.kind), interval: num(spec && spec.interval, 1.0) }",
            "timer.end_time = spec.end_time;",
            "delete body.timers;",
        ):
            self.assertIn(marker, promote, marker)
        # design.nodes：新复合体=原坐标偏移（-20/-40）、原体节点保坐标
        self.assertIn(
            "dsl.design.nodes[newId] = { x: num(node.x, 0) - 20, y: num(node.y, 0) - 40 };",
            promote,
        )
        # 强制重构记录四字段：kind/from_dsl/to_dsl/note（前后 JSON 深拷贝快照）
        for marker in (
            "const fromDsl = JSON.parse(JSON.stringify(dsl));",
            'kind: "promote",',
            "from_dsl: fromDsl,",
            "to_dsl: JSON.parse(JSON.stringify(dsl)),",
            'note: "提升 " + id + " 为复合体",',
        ):
            self.assertIn(marker, promote, marker)
        # 提交链：确认框→ensureDesignMeta→深拷贝→dsPushUndo→变换→refactors.push→刷新→自动校验
        self.assertIn("window.confirm(", promote)
        self.assertIn("ensureDesignMeta(dsl);", promote)
        self.assertIn('dsPushUndo("提升 " + id + " 为复合体");', promote)
        self.assertIn("dsl.design.refactors.push(", promote)
        self.assertIn("dsRefreshAll();", promote)
        self.assertIn("dsValidate();", promote)
        self.assertIn("DS.sel.add(newId);", promote)  # 选择切至新复合体

    def test_demote_transform(self):
        ops = self._ui("ops.js")
        start = ops.index("function dsInspDemote(dsl, hit)")
        demote = ops[start:ops.index("\n  }\n", start)]
        # 子体原样升顶层：切片替换保序（顶层 bodies／嵌套复合体 children 同路径）
        for marker in (
            "const promoted = kids.slice();",
            "container.splice.apply(container, [at, 1].concat(promoted));",
        ):
            self.assertIn(marker, demote, marker)
        # timers 迁回子体 timers +=：{kind,interval,end_time?}（坏目标跳过、仅存在时保留 end_time）
        for marker in (
            "{ kind: String(spec.kind), interval: num(spec.interval, 1.0) }",
            "timer.end_time = spec.end_time;",
            "kid.timers = list;",
        ):
            self.assertIn(marker, demote, marker)
        # 嵌套降合：外层 dispatch/timers 悬空引用清理；design.nodes 子体=复合体坐标＋级联偏移
        for marker in (
            "hit.parent.dispatch = hit.parent.dispatch.filter(",
            "hit.parent.timers = hit.parent.timers.filter(",
            "x: baseX + Math.floor(i / 4) * 260,",
            "y: baseY + (i % 4) * 120,",
        ):
            self.assertIn(marker, demote, marker)
        # 复合体四键元数据清理＋DS.sel 切首个升顶层子体
        self.assertIn(
            '["nodes", "colors", "remarks", "display_fields"].forEach(function (key)', demote
        )
        self.assertIn("DS.sel.add(String(promoted[0].id));", demote)
        # 强制重构记录四字段（前后 JSON 深拷贝快照）
        for marker in (
            "const fromDsl = JSON.parse(JSON.stringify(dsl));",
            'kind: "demote",',
            "from_dsl: fromDsl,",
            "to_dsl: JSON.parse(JSON.stringify(dsl)),",
            'note: "降合 " + id + "，展开 " + promoted.length + " 子体",',
        ):
            self.assertIn(marker, demote, marker)
        # 提交链：确认框→ensureDesignMeta→深拷贝→dsPushUndo→变换→refactors.push→刷新→自动校验
        self.assertIn("window.confirm(", demote)
        self.assertIn("ensureDesignMeta(dsl);", demote)
        self.assertIn('dsPushUndo("降合 " + id + "，展开 " + kids.length + " 子体");', demote)
        self.assertIn("dsl.design.refactors.push(", demote)
        self.assertIn("dsRefreshAll();", demote)
        self.assertIn("dsValidate();", demote)

    def test_refactors_default_bindings_and_delete_check(self):
        ops = self._ui("ops.js")
        # ensureDesignMeta 增 design.refactors 缺省（提升/降合强制重构队列；发布时入账）
        start = ops.index("function ensureDesignMeta(dsl)")
        end = ops.index("\n  }\n", start)
        self.assertIn("dsl.design.refactors = [];", ops[start:end])
        # 点击分发：promote/demote 两动作接线（单选守卫之后、fold/delete 之前）
        self.assertIn('if (act === "promote") return dsInspPromote(dsl, hit);', ops)
        self.assertIn('if (act === "demote") return dsInspDemote(dsl, hit);', ops)
        # 删除检验：身份页/折叠页共用 dsInspDeleteBody（confirm→删→自动 dsValidate 一行摘要）
        start = ops.index("function dsInspDeleteBody(dsl, hit)")
        end = ops.index("\n  }\n", start)
        for marker in ("window.confirm(", "dsPushUndo(", "dsRefreshAll();", "dsValidate();"):
            self.assertIn(marker, ops[start:end], marker)


class PublishRefactorQueueTests(unittest.TestCase):
    """v2.0 任务 10c：发布重构入账——publish_with_refactors 逐条 record_refactor 入账
    design.refactors 队列（记录字段 kind/note/ts/from_digest/to_digest/semantic_diff/
    equivalence/summary——record_refactor 实际字段，from_dsl/to_dsl 入摘要摘要列）；
    队列非空时深拷贝 DSL 置 design.refactors=[] 再发布（发布版本不携带已入账队列、
    调用方 DSL 不被就地清队）；空队列/无 design 键直接发布不产生新记录；缺 kind 键/
    非 dict 条目按 item["kind"] 实际行为抛 KeyError/TypeError（发布路由包 400、
    入账失败即中止不产出版本）；异常 kind 标量按 record_refactor 实际容忍度 str 化
    入账（记录保留原样、文件名净化回落安全）。"""

    def setUp(self):
        self._design_tmp = tempfile.TemporaryDirectory(prefix="designer_pubq_d_")
        self._refactor_tmp = tempfile.TemporaryDirectory(prefix="designer_pubq_r_")
        self.addCleanup(self._design_tmp.cleanup)
        self.addCleanup(self._refactor_tmp.cleanup)
        self.design_dir = self._design_tmp.name
        self.refactor_dir = self._refactor_tmp.name
        self.assertEqual("artifacts/designs", DEFAULT_DESIGN_DIR)
        self.assertEqual("artifacts/refactor", DEFAULT_REFACTOR_DIR)

    @staticmethod
    def _digest(dsl):
        return hashlib.sha256(
            json.dumps(
                dsl, sort_keys=True, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _dsl():
        return {
            "version": "v10c",
            "name": "demo",
            "bodies": [{"id": "demo.a"}],
            "streams": [{"name": "market.tick"}],
            "design": {"refactors": []},
        }

    def test_queue_records_and_published_version_cleared(self):
        dsl = self._dsl()
        dsl["design"]["refactors"] = [
            {"kind": "promote", "from_dsl": {"version": "a"},
             "to_dsl": {"version": "b"}, "note": "提升 demo.a"},
            {"kind": "demote", "from_dsl": {"version": "b"},
             "to_dsl": {"version": "c"}, "note": "降合 demo.a.grp"},
        ]
        manifest = publish_with_refactors(
            dsl, note="入账发布", operator="t10c",
            design_directory=self.design_dir, refactor_directory=self.refactor_dir,
        )
        self.assertEqual("1", manifest["version"])
        self.assertEqual("入账发布", manifest["note"])
        self.assertEqual("t10c", manifest["operator"])
        # 逐条入账：2 条记录（不同 kind 避免 design-<毫秒>-<kind> 同名覆写）
        records = list_refactors(directory=self.refactor_dir)
        self.assertEqual(2, len(records), records)
        self.assertEqual({"promote", "demote"}, {record["kind"] for record in records})
        by_kind = {record["kind"]: record for record in records}
        for record in records:
            self.assertEqual(
                {"kind", "note", "ts", "from_digest", "to_digest",
                 "semantic_diff", "equivalence", "summary"},
                set(record),
            )
        # from_dsl/to_dsl 经 _design_digest 入 from_digest/to_digest（摘要列可复证前后快照）
        self.assertEqual(self._digest({"version": "a"}), by_kind["promote"]["from_digest"])
        self.assertEqual(self._digest({"version": "b"}), by_kind["promote"]["to_digest"])
        self.assertEqual(self._digest({"version": "c"}), by_kind["demote"]["to_digest"])
        self.assertEqual("提升 demo.a", by_kind["promote"]["note"])
        # 发布版本不携带已入账队列（design.refactors==[]）；调用方 DSL 不被就地清队
        with open(os.path.join(self.design_dir, "1.json"), encoding="utf-8") as handle:
            published = json.load(handle)
        self.assertEqual([], published["dsl"]["design"]["refactors"])
        self.assertEqual(2, len(dsl["design"]["refactors"]))
        self.assertEqual(["1"], [entry["version"] for entry in list_designs(directory=self.design_dir)])

    def test_empty_queue_publishes_without_new_records(self):
        dsl = self._dsl()  # design.refactors == []
        before = json.dumps(dsl, sort_keys=True)
        manifest = publish_with_refactors(
            dsl, design_directory=self.design_dir, refactor_directory=self.refactor_dir,
        )
        self.assertEqual("1", manifest["version"])
        self.assertEqual([], list_refactors(directory=self.refactor_dir))
        with open(os.path.join(self.design_dir, "1.json"), encoding="utf-8") as handle:
            published = json.load(handle)
        self.assertEqual([], published["dsl"]["design"]["refactors"])
        self.assertEqual(before, json.dumps(dsl, sort_keys=True))  # 调用方 DSL 原样透传
        # 无 design 键的 DSL 也直接发布（队列视为空，不产生重构记录）
        manifest2 = publish_with_refactors(
            {"version": "x", "bodies": [], "streams": []},
            design_directory=self.design_dir, refactor_directory=self.refactor_dir,
        )
        self.assertEqual("2", manifest2["version"])
        self.assertEqual([], list_refactors(directory=self.refactor_dir))

    def test_abnormal_entries_follow_record_refactor_tolerance(self):
        # 缺 kind 键：item["kind"] 抛 KeyError（发布路由包 400；不入账不发布）
        dsl = self._dsl()
        dsl["design"]["refactors"] = [{"from_dsl": {}, "to_dsl": {}, "note": "无 kind"}]
        with self.assertRaises(KeyError):
            publish_with_refactors(
                dsl, design_directory=self.design_dir, refactor_directory=self.refactor_dir,
            )
        self.assertEqual([], list_refactors(directory=self.refactor_dir))
        self.assertEqual([], list_designs(directory=self.design_dir))  # 入账失败即中止，未产出版本
        # 非 dict 条目：item["kind"] 抛 TypeError（同路由 400 语义；str 下标取值即炸）
        dsl = self._dsl()
        dsl["design"]["refactors"] = ["oops"]
        with self.assertRaises(TypeError):
            publish_with_refactors(
                dsl, design_directory=self.design_dir, refactor_directory=self.refactor_dir,
            )
        self.assertEqual([], list_refactors(directory=self.refactor_dir))
        # 异常 kind 标量按 record_refactor 实际容忍度：str(kind) 化入账、记录保留原样、
        # 文件名 design-<毫秒>-<净化 kind>.json；from_dsl/to_dsl/note 缺省 {}/{}/""
        dsl = self._dsl()
        dsl["design"]["refactors"] = [
            {"kind": 123, "from_dsl": {"version": "a"}},
            {"kind": "promote/x"},
        ]
        publish_with_refactors(
            dsl, design_directory=self.design_dir, refactor_directory=self.refactor_dir,
        )
        records = list_refactors(directory=self.refactor_dir)
        self.assertEqual(2, len(records), records)
        by_kind = {record["kind"]: record for record in records}
        self.assertEqual("123", by_kind["123"]["kind"])  # int kind str 化入账
        self.assertEqual("", by_kind["123"]["note"])  # note 缺省空串
        self.assertEqual("promote/x", by_kind["promote/x"]["kind"])  # 记录保留原样
        self.assertEqual(self._digest({}), by_kind["promote/x"]["from_digest"])  # from/to 缺省 {} 入摘要
        self.assertEqual(self._digest({}), by_kind["promote/x"]["to_digest"])
        files = sorted(name for name in os.listdir(self.refactor_dir)
                       if name.startswith("design-"))
        self.assertEqual(
            ["design-%d-123.json" % (by_kind["123"]["ts"] * 1000),
             "design-%d-promote_x.json" % (by_kind["promote/x"]["ts"] * 1000)],
            files,
        )  # 文件名：design-<UTC 毫秒>-<净化 kind>.json——数字 kind 直用、不安全字符净化为下划线


class PaletteBatchAnchorTests(unittest.TestCase):
    """任务 10d：命令面板（Ctrl/Cmd+K——#ds-palette 搜索过滤命令名/分组不分大小写、
    ↑↓ 移动高亮、Enter/点击执行后自动关闭、Esc 优先关面板不清选择、顶栏按钮同源开关）
    ＋多选批量面板（dsInspBatchHtml——仅顶层作用、批量参数键交集/订阅产出四钮/折叠两钮/
    对齐六钮/分布两钮；每动作恰一次 dsPushUndo→dsRefreshAll→dsValidate）锚点，
    含编译/应用 /api/designer/* 请求键、发布/回滚/YAML 对话框接线与红线不变量复证。"""

    @staticmethod
    def _ui(name):
        return (ROOT / "ui" / name).read_text(encoding="utf-8")

    def test_palette_dom_and_toggle(self):
        page = self._ui("index.html")
        # 面板 DOM 在 #designer 层内（状态栏之后、层收尾之前）、初始收起 hidden
        for marker in (
            '<div id="ds-palette" class="ds-palette hidden" role="dialog" aria-label="命令面板">',
            'id="ds-palette-q"',
            'id="ds-palette-list"',
        ):
            self.assertIn(marker, page, marker)
        start = page.index('<div id="ds-palette"')
        self.assertLess(page.index('id="designer"'), start)
        self.assertLess(page.index('class="ds-status"'), start)
        self.assertLess(start, page.index("</section>", start))
        # 顶栏「命令面板」按钮启用：disabled 移除、data-ds-act 计数 11（v6.0 生成产物钮）、撤销/重做仍启用
        self.assertNotIn('data-ds-act="palette" disabled', page)
        self.assertIn('data-ds-act="palette" title=', page)
        self.assertEqual(11, page.count("data-ds-act="))
        self.assertNotIn('data-ds-act="undo" disabled', page)
        self.assertNotIn('data-ds-act="redo" disabled', page)
        ops = self._ui("ops.js")
        # 顶栏按钮接线（与 Ctrl/Cmd+K 同源 dsPaletteToggle）＋面板事件幂等绑定
        self.assertIn(
            "const dsPaletteBtn = document.querySelector(\"#designer [data-ds-act='palette']\");", ops)
        self.assertIn(
            "if (dsPaletteBtn) dsPaletteBtn.addEventListener(\"click\", dsPaletteToggle);", ops)
        self.assertIn("dsBindPalette();", ops)
        self.assertIn("if (DS_PALETTE.bound) return;", ops)
        self.assertIn("DS_PALETTE.bound = true;", ops)

    def test_palette_shortcuts_and_filters(self):
        ops = self._ui("ops.js")
        # 模块 keydown：Ctrl/Cmd+K 开关分支（画布焦点路径；输入框聚焦路径在面板容器键处理）
        self.assertIn(
            "if ((event.ctrlKey || event.metaKey) && !event.shiftKey && !event.altKey &&\n"
            "        (key === \"k\" || key === \"K\"))",
            ops,
        )
        self.assertIn("dsPaletteToggle();", ops)
        # 面板打开时 Esc 优先关面板（不清选择）：链序先于既有 Esc 清选/收菜单链
        self.assertIn('if (DS_PALETTE.open && key === "Escape")', ops)
        self.assertIn("dsPaletteClose();", ops)
        self.assertLess(
            ops.index('if (DS_PALETTE.open && key === "Escape")'),
            ops.index('if (key === "Escape") { // Esc'),
        )
        # 面板容器键处理（输入框聚焦路径）：Ctrl/Cmd+K/Esc 拦截、↑↓ 移动高亮、Enter 执行
        self.assertIn('box.addEventListener("keydown", function (event) {', ops)
        self.assertIn('key === "ArrowDown" || key === "ArrowUp"', ops)
        self.assertIn("dsPaletteRun(DS_PALETTE.hi);", ops)
        self.assertIn('q.addEventListener("input", dsPaletteRender);', ops)
        self.assertIn('event.target.closest("[data-ds-cmd]")', ops)
        self.assertIn("dsPaletteClose(); // 执行后自动关闭", ops)
        # 搜索过滤命令名/分组（不分大小写 toLowerCase）
        self.assertIn(".toLowerCase().indexOf(word) >= 0", ops)
        self.assertIn("String(cmd.group).toLowerCase().indexOf(word) >= 0", ops)

    def test_palette_commands_registry(self):
        ops = self._ui("ops.js")
        # 命令注册表：恰 14 条（清单外无命令）——校验/编译/应用/发布/回滚/生成/YAML/布局×5/观测开关/保存
        self.assertIn("const DS_PALETTE_CMDS = [", ops)
        palette = ops[ops.index("const DS_PALETTE_CMDS = ["):ops.index("function dsPaletteOpen()")]
        for cmd_id in (
            "validate", "compile", "apply", "publish", "rollback", "generate", "yaml",
            "layout-free", "layout-layer", "layout-tree", "layout-force", "layout-ring",
            "observe", "save",
        ):
            self.assertIn('id: "' + cmd_id + '"', palette, cmd_id)
        self.assertEqual(14, palette.count('id: "'), palette.count('id: "'))
        # 发布/回滚/YAML/生成 已接线（任务 12＋v6.0：命令面板与顶栏按钮同源打开发布/YAML/生成对话框）
        self.assertEqual(0, ops.count("完整操作由任务 12 接线"))
        self.assertIn('run: function () { dsPubOpen(); } },', palette)
        self.assertIn('run: function () { dsYamlOpen(); } },', palette)
        self.assertIn('run: function () { dsGenOpen(); } },', palette)
        self.assertIn("function dsPubOpen()", ops)
        self.assertIn("function dsYamlOpen()", ops)
        self.assertIn("function dsGenOpen()", ops)
        # 布局×5 复用键 1–5 同源布局函数；观测开关与 R 键同源（任务 12：同 dsObserveToggle）
        for key in ("1", "2", "3", "4", "5"):
            self.assertIn('dsDispatchLayout("' + key + '")', palette)
        self.assertIn("dsObserveToggle();", palette)
        self.assertIn("function dsObserveToggle()", ops)

    def test_palette_http_and_save(self):
        ops = self._ui("ops.js")
        # 编译：POST /api/designer/compile（请求键 dsl）→ 成功轻摘要（counts.bodies/counts.streams）
        self.assertIn('postJSON("/api/designer/compile", { dsl: dsl })', ops)
        self.assertIn('"编译通过 · 体 "', ops)
        # 应用：confirm「将挂载运行当前设计」→ POST /api/designer/apply（请求键 dsl）
        self.assertIn("将挂载运行当前设计", ops)
        self.assertIn('postJSON("/api/designer/apply", { dsl: dsl })', ops)
        self.assertIn('"已应用："', ops)
        # 保存：#design-json 权威文本刷新＋自动校验＋状态栏确认
        self.assertIn("dsCommitText(); // #design-json 权威文本刷新", ops)
        self.assertIn("await dsValidate(); // 保存即自动校验", ops)
        self.assertIn("已同步保存工作台", ops)

    def test_batch_panel_actions(self):
        ops = self._ui("ops.js")
        # 多选批量面板入口（dsRenderInspector else 分支：DS.sel ≥2）＋顶层作用域
        self.assertIn("function dsInspBatchHtml(dsl)", ops)
        self.assertIn("function dsBatchTops(dsl)", ops)
        self.assertIn("html = dsInspBatchHtml(dsl); // 任务 10d", ops)
        self.assertIn("批量编辑 · 已选 ", ops)
        self.assertIn('" 子体"', ops)
        self.assertIn("仅顶层：批量操作作用于顶层选中体", ops)
        # 批量参数：键下拉＝各体（目录默认键 ∪ 体已有键）交集＋值输入（JSON 解析失败回落字符串）
        self.assertIn("目录默认键 ∪ 体已有键", ops)
        self.assertIn('id="ds-batch-param-key"', ops)
        self.assertIn('id="ds-batch-param-value"', ops)
        self.assertIn("Object.prototype.hasOwnProperty.call(params, key)", ops)
        # 批量订阅/产出：流名输入（datalist＝既有流）＋四钮（加跳过已含/移除跳过未含）
        self.assertIn('id="ds-batch-stream-name"', ops)
        self.assertIn('id="ds-batch-streams"', ops)
        for act in ("batch-sub-add", "batch-sub-del", "batch-prod-add", "batch-prod-del"):
            self.assertEqual(1, ops.count('data-ds-insp-btn="' + act + '"'), act)
        # 批量折叠两钮（design.nodes[id].fold）＋对齐六钮（坐标极值）＋分布两钮（等距线性插值）
        self.assertEqual(2, ops.count('data-ds-insp-btn="batch-fold"'))
        self.assertEqual(6, ops.count('data-ds-insp-btn="batch-align"'))
        for mode in ("left", "right", "top", "bottom", "hcenter", "vcenter"):
            self.assertIn('data-mode="' + mode + '"', ops, mode)
        self.assertEqual(2, ops.count('data-ds-insp-btn="batch-distribute"'))
        self.assertIn('data-axis="x"', ops)
        self.assertIn('data-axis="y"', ops)
        self.assertIn("等距线性插值", ops)
        # 点击委托批量分发：先于单选守卫（DS.sel > 1 分支）
        self.assertIn('if (DS.sel.size > 1 && dsl && typeof dsl === "object")', ops)
        for call in (
            "return dsInspBatchParamApply(dsl);",
            'dsInspBatchStreamAdd(dsl, act === "batch-sub-add" ? "subscribe" : "produce")',
            'dsInspBatchStreamDel(dsl, act === "batch-sub-del" ? "subscribe" : "produce")',
            'return dsInspBatchFold(dsl, btn.dataset.fold !== "0");',
            'return dsInspBatchAlign(dsl, String(btn.dataset.mode || "left"));',
            'return dsInspBatchDistribute(dsl, String(btn.dataset.axis || "x"));',
        ):
            self.assertIn(call, ops, call)

    def test_batch_undo_chain_single_snapshot(self):
        ops = self._ui("ops.js")
        # 每个批量动作函数体内恰一次 dsPushUndo（整组一次快照）＋恰一次 dsRefreshAll＋恰一次 dsValidate
        for name in (
            "dsInspBatchParamApply",
            "dsInspBatchStreamAdd",
            "dsInspBatchStreamDel",
            "dsInspBatchFold",
            "dsInspBatchAlign",
            "dsInspBatchDistribute",
        ):
            start = ops.index("function " + name + "(")
            end = ops.index("\n  }", start)
            self.assertLess(start, end, name)
            body = ops[start:end]
            self.assertEqual(1, body.count("dsPushUndo("), name)
            self.assertEqual(1, body.count("dsRefreshAll();"), name)
            self.assertEqual(1, body.count("dsValidate();"), name)
        # 红线不变量复证：动画循环仍恰 2 处、app.js 零改动 4398 行、占位收口清零（任务 11a）
        self.assertEqual(2, ops.count("requestAnimationFrame(frame)"))
        self.assertEqual(4398, len(self._ui("app.js").splitlines()))
        self.assertEqual(0, ops.count("由后续任务接线"))

    def test_css_palette_rules(self):
        css = self._ui("style.css")
        for marker in (
            ".ds-palette {",
            ".ds-palette.hidden {",
            "#ds-palette-q {",
            ".ds-palette-list {",
            ".ds-palette-item {",
            ".ds-palette-item.on,",
        ):
            self.assertIn(marker, css, marker)


class BottomPanelAnchorTests(unittest.TestCase):
    """v2.0 任务 11a：底部面板基座＋四页签接线锚点——#ds-dsl-pane 常驻容器（#design-json
    自检查器迁入：仅 DSL 文本页签展开可见、收起隐藏不销毁）与 #ds-bottom-body 渲染容器
    互斥、同页签再点收起、on 类以 DS_BOTTOM.tab 为准；问题页签读 DS.validate 原始缓存
    分级渲染（lint rule/level/body/stream/message/fix＋designer code/level/body_ids/
    message＋编译失败行），行点击 dsFocusBody 画布定位（单选＋连线重绘＋视口居中＋
    .ds-flash 一次性闪烁）；表达式控制台独立试算（样例 JSON 解析失败拒发请求、历史 ≤12
    条点击回填、不进运行态）；编译产物页签 counts 行＋六表折叠（首次前两表默认展开、
    compileSeq 过期令牌、失败红色横幅＋重新编译）；顶栏「编译产物」按钮启用即开页签；
    「载入运行系统」confirm 后仅回填文本不自动应用；事件字典等六页签接线（任务 11b
    落地，详注见 BottomSixTabsAnchorTests）。"""

    @staticmethod
    def _ui(name):
        return (ROOT / "ui" / name).read_text(encoding="utf-8")

    def test_bottom_dom_structure(self):
        page = self._ui("index.html")
        # #ds-dsl-pane 常驻容器：nav.ds-bottom 内（.ds-tabs 之后、#ds-bottom-body 之前），初始收起
        for marker in (
            '<div id="ds-dsl-pane" class="hidden">',
            '<textarea id="design-json" spellcheck="false"></textarea>',
            'id="btn-design-apply"',
            'id="btn-design-load"',
            ">载入运行系统</button>",
            'id="design-result"',
            '<div id="ds-bottom-body"></div>',
        ):
            self.assertIn(marker, page, marker)
        self.assertLess(page.index('class="ds-tabs"'), page.index('id="ds-dsl-pane"'))
        self.assertLess(page.index('id="ds-dsl-pane"'), page.index('id="ds-bottom-body"'))
        # #design-json 恰 1 处且已迁出检查器：位于层内、仍在 #ds-insp-body 之后（既有顺序断言兼容）
        self.assertEqual(1, page.count('id="design-json"'))
        self.assertGreater(page.index('id="design-json"'), page.index('id="ds-insp-body"'))
        self.assertGreater(page.index('id="dz-id"'), page.index('id="ds-insp-body"'))
        # 十页签基座与既有计数不变量
        self.assertEqual(10, page.count("data-ds-tab="))
        self.assertEqual(11, page.count("data-ds-act="))
        self.assertEqual(6, page.count("data-ds-insp="))
        self.assertEqual(4, page.count("data-ds-phase="))
        for tab in (
            "issues", "expression", "events", "contracts", "timers",
            "snapshots", "refactor", "compile", "dsl", "observe",
        ):
            self.assertIn('data-ds-tab="%s"' % tab, page, tab)
        # 顶栏按钮全启用（任务 12：apply 同源应用、publish/rollback 开发布对话框、yaml 开 YAML 对话框）
        self.assertNotIn('data-ds-act="compile" disabled', page)
        self.assertIn('data-ds-act="compile" title="打开底部·编译产物页签', page)
        self.assertEqual(0, page.count('title="后续任务启用"'))

    def test_bottom_tabs_wiring(self):
        ops = self._ui("ops.js")
        # 同页签再点＝收起；#ds-dsl-pane/#ds-bottom-body 互斥展开；on 类以 DS_BOTTOM.tab 为准
        self.assertIn("const DS_BOTTOM = { // 底部面板会话状态（tab＝当前展开页签；null＝全收起）", ops)
        self.assertIn("function dsBottomSetTab(name) {", ops)
        self.assertIn("DS_BOTTOM.tab = DS_BOTTOM.tab === name ? null : name; // 同页签再点＝收起", ops)
        self.assertIn('if (pane) pane.classList.toggle("hidden", DS_BOTTOM.tab !== "dsl");', ops)
        self.assertIn(
            'if (body) body.classList.toggle("hidden", !DS_BOTTOM.tab || DS_BOTTOM.tab === "dsl");', ops)
        self.assertIn("function dsBottomTabsSync() {", ops)
        self.assertIn('btn.classList.toggle("on", String(btn.dataset.dsTab) === DS_BOTTOM.tab);', ops)
        self.assertIn("function dsBottomRender() {", ops)
        # 渲染分发：问题/表达式两页签实现＋任务 11b 六页签接线（events/contracts/
        # timers/snapshots/refactor/observe 各自独立渲染函数）
        self.assertIn("body.innerHTML = dsBottomIssuesHtml();", ops)
        self.assertIn("body.innerHTML = dsBottomExprHtml();", ops)
        self.assertIn("body.innerHTML = dsBottomEventsHtml();", ops)
        self.assertIn("body.innerHTML = dsBottomContractsHtml();", ops)
        self.assertIn("body.innerHTML = dsBottomTimersHtml();", ops)
        self.assertIn("body.innerHTML = dsBottomSnapshotsHtml();", ops)
        self.assertIn("body.innerHTML = dsBottomRefactorHtml();", ops)
        self.assertIn("body.innerHTML = dsBottomObserveHtml();", ops)
        # 顶栏「编译产物」按钮与页签条编译产物同源开关（页签激活触发一次编译请求）
        self.assertIn(
            "const dsCompileBtn = document.querySelector(\"#designer [data-ds-act='compile']\");", ops)
        self.assertIn(
            "if (dsCompileBtn) dsCompileBtn.addEventListener(\"click\", function () {\n"
            "      dsBottomSetTab(\"compile\");\n"
            "    });",
            ops,
        )

    def test_bottom_issues_tab(self):
        ops = self._ui("ops.js")
        # 问题页签读 DS.validate 原始缓存：lint（rule/level/body/stream/message/fix）
        # ＋designer issues（code/level/body_ids/message）＋编译失败行（compile_error/type_errors）
        self.assertIn("function dsBottomIssuesHtml() {", ops)
        self.assertIn("const res = DS.validate;", ops)
        self.assertIn("const lintIssues = Array.isArray(lint.issues) ? lint.issues : [];", ops)
        self.assertIn("const designer = Array.isArray(res.issues) ? res.issues : [];", ops)
        self.assertIn(
            "dsBottomIssueRowHtml(item && item.level, item && item.rule, (item && item.body) || \"\",", ops)
        self.assertIn("(Array.isArray(item && item.body_ids) ? item.body_ids : []).join(\",\")", ops)
        self.assertIn('data-ds-bottom-btn="revalidate">重新校验</button>', ops)
        self.assertIn("function dsBottomLevelKey(level) {", ops)
        # 尚未校验分支：免挂载校验提示＋重新校验入口
        self.assertIn("尚无校验结果（免挂载 POST /api/designer/validate）。点「重新校验」或顶栏「校验」。", ops)
        # 分级徽章三色类＋行点击定位（首个 body id）
        self.assertIn("function dsBottomIssueRowHtml(level, code, body, stream, message, fix) {", ops)
        self.assertIn('data-ds-issue-body="', ops)
        self.assertIn('<div class="ds-issue-row ds-lv-', ops)
        # dsValidate 钩子：问题页签展开时随校验联动刷新
        self.assertIn(
            'if (DS_BOTTOM.tab === "issues") dsBottomRender(); // 任务 11a：问题页签展开时随校验联动刷新', ops)
        # 行点击定位：单选（两类选中互斥）＋连线重绘＋视口居中＋视口写回防抖＋一次性闪烁
        self.assertIn("function dsFocusBody(id) {", ops)
        self.assertIn("DS.linkSel = null; // 两类选中互斥（与点选卡片同规则）", ops)
        self.assertIn("DS.sel = new Set([id]);", ops)
        self.assertIn("dsApplyView();", ops)
        self.assertIn("dsViewCommitSoon(); // 视口写回 design.view（350ms 防抖，与拖动平移同链）", ops)
        self.assertIn("card.classList.add(\"ds-flash\");", ops)
        self.assertIn("void card.offsetWidth; // 重排触发：重复定位同一卡时重启闪烁动画", ops)

    def test_bottom_expression_tab(self):
        ops = self._ui("ops.js")
        # 表达式控制台：双栏（表达式＋样例 JSON）＋试算＋输出＋历史；纯安全求值不进运行态
        self.assertIn("function dsBottomExprHtml() {", ops)
        self.assertIn('<b>表达式控制台</b><span>纯安全求值（AST 白名单），不进运行态</span>', ops)
        for marker in ('id="ds-expr-expr"', 'id="ds-expr-sample"', 'id="ds-expr-out"'):
            self.assertIn(marker, ops, marker)
        self.assertIn('data-ds-bottom-btn="expr-run">试算</button>', ops)
        self.assertIn("async function dsBottomExprRun() {", ops)
        # 空表达式即拒；样例 JSON 解析失败即拒发请求
        self.assertIn('out.textContent = "先填写表达式再试算";', ops)
        self.assertIn("} catch (err) { // 样例 JSON 解析失败：不发请求", ops)
        self.assertIn('out.textContent = "样例 JSON 无效：" + err.message;', ops)
        # 请求键与检查器试算同源；结果/错误内联回显
        self.assertIn('postJSON("/api/designer/expression", { expr: expr, sample: sample })', ops)
        self.assertIn('out.textContent = "= " + JSON.stringify(res.value);', ops)
        # 历史：会话内 ≤12 条（新→旧）；只刷新历史区不清输入；点击回填不自动试算
        self.assertIn("function dsBottomExprHistHtml() {", ops)
        self.assertIn("DS_BOTTOM.exprHistory.unshift(entry);", ops)
        self.assertIn(
            "if (DS_BOTTOM.exprHistory.length > 12) DS_BOTTOM.exprHistory.length = 12; // 会话上限 12 条", ops)
        self.assertIn(
            "if (hist) hist.innerHTML = dsBottomExprHistHtml(); // 只刷新历史区：不清空已输入表达式/样例", ops)
        self.assertIn('const hist = event.target.closest("[data-ds-expr-hi]");', ops)
        self.assertIn('data-ds-expr-hi="', ops)

    def test_bottom_dsl_pane_and_compile_tab(self):
        ops = self._ui("ops.js")
        # 「载入运行系统」：confirm 后 GET /api/design 仅回填文本（不自动应用、不触碰画布/运行系统）
        self.assertIn("async function dsBottomLoadRunDsl() {", ops)
        self.assertIn(
            'if (!window.confirm("用运行系统当前 DSL 覆盖文本框？（不自动应用；应用走「编译并应用」）")) return;',
            ops,
        )
        self.assertIn('const data = await getJSON("/api/design");', ops)
        self.assertIn('designMsg("已载入运行系统 DSL，点击应用更新工作台");', ops)
        self.assertIn('designMsg("载入失败：" + err.message);', ops)
        # 预留 id 绑定改线：loadDesign → confirm＋仅回填（未应用文本不被画布级重载覆盖）
        self.assertIn("if (loadBtn) loadBtn.addEventListener(\"click\", dsBottomLoadRunDsl);", ops)
        self.assertNotIn("loadBtn.addEventListener(\"click\", loadDesign);", ops)
        # 编译产物页签：请求键与命令面板同源；过期令牌；首次前两表默认展开；失败红色横幅＋重新编译
        self.assertIn("async function dsBottomCompileRun() {", ops)
        self.assertIn("const token = DS_BOTTOM.compileSeq = DS_BOTTOM.compileSeq + 1; // 过期令牌", ops)
        self.assertIn("if (token !== DS_BOTTOM.compileSeq || !box.isConnected) return; // 过期响应丢弃", ops)
        self.assertIn(
            "DS_BOTTOM.compileOpen = { body_table: true, subscription_table: true }; // 首次编译前两表默认展开",
            ops,
        )
        self.assertIn('data-ds-bottom-btn="compile-run">重新编译</button></div>', ops)
        self.assertIn("function dsBottomCompileHtml(res) {", ops)
        self.assertIn("function dsBottomCompileTableHtml(sec, rows) {", ops)
        self.assertIn("function dsBottomCellText(value) {", ops)
        # 六表折叠：体表/订阅表/定时注册表/流契约表/六槽快照/执行计划（compile_view 实际返回键）
        self.assertIn("const DS_COMPILE_SECTIONS = [", ops)
        sections = ops[ops.index("const DS_COMPILE_SECTIONS = ["):ops.index("async function dsBottomCompileRun()")]
        for key in (
            "body_table", "subscription_table", "timer_registry",
            "stream_contracts", "snapshot_slots", "execution_plan",
        ):
            self.assertIn('"' + key + '"', sections, key)
        # 头行点击折叠类切换（表 DOM 常驻，不重渲染）
        self.assertIn('const head = event.target.closest("[data-ds-compile-head]");', ops)
        self.assertIn("DS_BOTTOM.compileOpen[key] = !DS_BOTTOM.compileOpen[key];", ops)
        self.assertIn('if (sec) sec.classList.toggle("open", !!DS_BOTTOM.compileOpen[key]);', ops)

    def test_bottom_binding_and_css(self):
        ops = self._ui("ops.js")
        css = self._ui("style.css")
        # 事件委托绑定（幂等）：问题定位/试算/重新校验/六表折叠/历史回填；静态容器重渲染无需重绑
        self.assertIn("function dsBindBottom() {", ops)
        self.assertIn("if (DS_BOTTOM.bound) return;", ops)
        self.assertIn("DS_BOTTOM.bound = true;", ops)
        self.assertIn('body.addEventListener("click", function (event) {', ops)
        self.assertIn(
            "dsBindBottom(); // 任务 11a：底部面板事件委托绑定（幂等：问题定位/试算/重新编译/六表折叠/历史回填）",
            ops,
        )
        # 样式：常驻面板与底容器互斥 hidden、面板组件样式族（行/徽章/网格/表/闪烁动画）
        for marker in (
            "#ds-dsl-pane {",
            "#ds-dsl-pane.hidden {",
            "#ds-dsl-pane #design-json {",
            "#ds-bottom-body.hidden {",
            ".ds-bottom-head {",
            ".ds-bottom-btn {",
            ".ds-bottom-note {",
            ".ds-bottom-err {",
            ".ds-issue-row {",
            ".ds-issue-row[data-ds-issue-body] {",
            ".ds-issue-badge {",
            ".ds-lv-error .ds-issue-badge {",
            ".ds-lv-warning .ds-issue-badge {",
            ".ds-lv-info .ds-issue-badge {",
            ".ds-expr-grid {",
            "#ds-expr-expr,",
            "#ds-expr-sample {",
            "#ds-expr-out.ok {",
            "#ds-expr-out.bad {",
            ".ds-expr-hi {",
            ".ds-compile-sec {",
            ".ds-compile-head {",
            ".ds-compile-body {",
            ".ds-compile-sec.open .ds-compile-body {",
            ".ds-compile-table {",
            ".ds-card.ds-flash {",
            "@keyframes ds-flash {",
        ):
            self.assertIn(marker, css, marker)
        # 旧检查器内文本框尺寸规则已随迁移移除
        self.assertNotIn(".ds-inspector #design-json {", css)
        # 红线不变量复证：动画循环恰 2、app.js 零改动 4398 行、占位收口清零、任务 12 已接线
        self.assertEqual(2, ops.count("requestAnimationFrame(frame)"))
        self.assertEqual(4398, len(self._ui("app.js").splitlines()))
        self.assertEqual(0, ops.count("由后续任务接线"))
        self.assertEqual(0, ops.count("任务 12 接线"))
        self.assertEqual(0, ops.count("任务 12 前端接线"))


class BottomSixTabsAnchorTests(unittest.TestCase):
    """v2.0 任务 11b：底部面板后六页签接线锚点——事件字典（design.events 行内表格：
    kind/类别/schema 字段/版本/兼容性徽标；新增查重、升版 v＋1 转「需兼容性检查」、
    行内 change 提交、删除 confirm；编辑链 dsPushUndo→写回→dsRefreshAll→dsValidate→
    designMsg）；流契约（dsl.streams 每流折叠卡片：schema/key/order/buffer/semantics/
    capacity 行内编辑；capacity 正整数校验；新建草稿查重默认 subject/FIFO/Bounded/
    Snapshot/64；删除 confirm 带引用计数；DSL 无过滤/delta 基线字段如实注记；
    contractOpen 展开会话记忆）；定时器堆（「只读：不可编辑堆」：POST
    /api/designer/compile timer_registry＋GET /api/telemetry timers now/entries/log
    双段；timerSeq 过期令牌；零编辑控件）；快照差异（草稿 designDsl↔运行 GET
    /api/design 体级 diff 新增/移除/变更；六槽 snapshot_slots 两次编译逐槽比对，
    编译失败红字注记不阻断体级对比；snapSeq 过期令牌；「刷新对比」钮）；重构日志
    （GET /api/designer/refactor ts 降序：kind/UTC 时间/说明/语义差异/from→to 摘要
    前 8 位/回放兼容标记 equivalence 存在才渲染；refactorSeq 过期令牌）；观测
    （DS.observe 关＝「按 R 开启观测后显示」占位、开＝遥测/滞后/图三接口单次并发
    拉取四格汇总；observeSeq 过期令牌；R 键与命令面板同源开关联动
    dsBottomObserveRefresh）。"""

    @staticmethod
    def _ui(name):
        return (ROOT / "ui" / name).read_text(encoding="utf-8")

    def test_events_tab(self):
        ops = self._ui("ops.js")
        # 行内表格列与操作：kind/类别/schema 字段/版本/兼容性/操作；新增/升版/删除三按钮
        self.assertIn("function dsBottomEventsHtml() {", ops)
        self.assertIn('data-ds-bottom-btn="event-add">新增 kind</button>', ops)
        self.assertIn("<th>schema 字段</th><th>版本</th><th>兼容性</th><th>操作</th>", ops)
        self.assertIn('data-ds-event="category"', ops)
        self.assertIn('data-ds-event="schema"', ops)
        self.assertIn('data-ds-bottom-btn="event-bump"', ops)
        self.assertIn('data-ds-bottom-btn="event-del"', ops)
        self.assertIn('<i class="ds-badge ds-badge-warn">需兼容性检查</i>', ops)
        self.assertIn('<i class="ds-badge ds-badge-init">初始</i>', ops)
        # 编辑链四处理器：新增（查重登记骨架）/行内提交/升版/删除，均压撤销栈后统一校验
        self.assertIn("function dsBottomEventAdd(dsl) {", ops)
        self.assertIn('dsl.design.events[key] = { category: "", schema: [], version: 1 };', ops)
        self.assertIn('dsPushUndo("事件字典新增 " + key); // 任务 11b：登记前压撤销栈', ops)
        self.assertIn("function dsBottomEventCommit(input, dsl) {", ops)
        self.assertIn("function dsBottomEventBump(dsl, btn) {", ops)
        self.assertIn("function dsBottomEventDel(dsl, btn) {", ops)
        self.assertIn("rec.version = to;", ops)

    def test_contracts_tab(self):
        ops = self._ui("ops.js")
        # 每流折叠卡片：六字段行内编辑（DSL 实有字段）＋引用方行＋删除按钮
        self.assertIn("function dsBottomContractsHtml() {", ops)
        self.assertIn("function dsBottomContractCardHtml(spec, refs) {", ops)
        self.assertIn('data-ds-ctr="schema"', ops)
        self.assertIn('data-ds-ctr="key"', ops)
        self.assertIn('data-ds-ctr="order"', ops)
        self.assertIn('data-ds-ctr="buffer"', ops)
        self.assertIn('data-ds-ctr="semantics"', ops)
        self.assertIn('data-ds-ctr="capacity"', ops)
        self.assertIn("function dsBottomContractCommit(input, dsl) {", ops)
        # capacity 正整数校验；新建草稿查重与缺省；删除 confirm 带引用计数；折叠展开态记忆
        self.assertIn("capacity 必须为正整数（当前 \" + String(input.value) + \"，未写回）", ops)
        self.assertIn("function dsBottomStreamAdd(dsl) {", ops)
        self.assertIn("function dsBottomStreamDel(dsl, btn) {", ops)
        self.assertIn('if (dsStreamTaken(dsl, name)) return designMsg("流名已占用：" + name);', ops)
        self.assertIn("DS_BOTTOM.contractOpen[name] = true; // 新建即展开", ops)
        self.assertIn('const ctrHead = event.target.closest("[data-ds-ctr-head]");', ops)
        self.assertIn("DS_BOTTOM.contractOpen[name] = !DS_BOTTOM.contractOpen[name];", ops)
        # DSL 无过滤/delta 基线契约字段——如实标注不臆造
        self.assertIn("DSL 无「过滤」「delta 基线」契约字段", ops)

    def test_timers_tab(self):
        ops = self._ui("ops.js")
        # 「只读：不可编辑堆」双段：DSL 注册对照（timer_registry）＋运行堆摘要（timers）
        self.assertIn("function dsBottomTimersHtml() {", ops)
        self.assertIn("<span>只读：不可编辑堆</span>", ops)
        self.assertIn("async function dsBottomTimersRun() {", ops)
        self.assertIn("const token = DS_BOTTOM.timerSeq = DS_BOTTOM.timerSeq + 1; // 过期令牌", ops)
        self.assertIn('const res = await postJSON("/api/designer/compile", { dsl: dsl });', ops)
        self.assertIn("function dsBottomTimerRegistryHtml(res) {", ops)
        self.assertIn("function dsBottomTimerRunHtml(tel) {", ops)
        self.assertIn('const tel = await getJSON("/api/telemetry");', ops)
        # 定时器堆零编辑控件：页签渲染区间不含任何行内编辑属性与操作按钮
        timers_html = ops[ops.index("function dsBottomTimersHtml() {"):]
        timers_html = timers_html[: timers_html.index("function dsBottomTimerRegistryHtml(res) {")]
        self.assertNotIn("data-ds-ctr=", timers_html)
        self.assertNotIn("data-ds-event=", timers_html)
        self.assertNotIn("data-ds-bottom-btn", timers_html)

    def test_snapshots_tab(self):
        ops = self._ui("ops.js")
        # 草稿↔运行体级 diff＋六槽两次编译比对；一致态注记；「刷新对比」钮
        self.assertIn("async function dsBottomSnapshotsRun() {", ops)
        self.assertIn("const token = DS_BOTTOM.snapSeq = DS_BOTTOM.snapSeq + 1; // 过期令牌", ops)
        self.assertIn("const draft = designDsl(); // 草稿＝#design-json 当前文本（解析失败已提示）", ops)
        self.assertIn("const diff = dsBottomBodyDiff(draft, run);", ops)
        self.assertIn("function dsBottomSnapBodyHtml(diff) {", ops)
        self.assertIn("草稿与运行系统一致（体级对比无差异）。", ops)
        self.assertIn("function dsBottomSnapSlotsHtml(draftRes, runRes) {", ops)
        self.assertIn("async function dsBottomSnapCompile(dsl) {", ops)
        self.assertIn('return { ok: true, res: await postJSON("/api/designer/compile", { dsl: dsl }) };', ops)
        self.assertIn("编译失败红字注记；体级对比不受影响", ops)
        self.assertIn('data-ds-bottom-btn="snap-run">刷新对比</button></div>', ops)
        self.assertIn("function dsBottomBodyFieldDiff(draftNode, runNode) {", ops)
        self.assertIn("function dsBottomSlotDiff(draftRes, runRes) {", ops)

    def test_refactor_tab(self):
        ops = self._ui("ops.js")
        # GET /api/designer/refactor ts 降序只读列表；空态注记；回放兼容标记存在才渲染
        self.assertIn("async function dsBottomRefactorRun() {", ops)
        self.assertIn("const token = DS_BOTTOM.refactorSeq = DS_BOTTOM.refactorSeq + 1; // 过期令牌", ops)
        self.assertIn('const records = await getJSON("/api/designer/refactor");', ops)
        self.assertIn("function dsBottomRefactorListHtml(records) {", ops)
        self.assertIn("暂无重构记录（提升/降合/DSL 级重构入账后显示）。", ops)
        self.assertIn("语义差异：", ops)
        self.assertIn("摘要 ", ops)
        self.assertIn("回放兼容：", ops)
        self.assertIn("function dsBottomDigest(value) {", ops)
        self.assertIn("function dsBottomTsText(ts) {", ops)

    def test_observe_tab(self):
        ops = self._ui("ops.js")
        # 关＝「按 R 开启观测后显示」占位（含当前开关态）；开＝三接口单次并发拉取四格汇总
        self.assertIn("function dsBottomObserveHtml() {", ops)
        self.assertIn("按 R 开启观测后显示（当前：观测叠加关）。开启后画布叠加 1.5s 轮询徽章/流速；本页签为三接口单次拉取只读汇总。", ops)
        self.assertIn("async function dsBottomObserveRun() {", ops)
        self.assertIn("const token = DS_BOTTOM.observeSeq = DS_BOTTOM.observeSeq + 1; // 过期令牌", ops)
        self.assertIn('await Promise.all([getJSON("/api/telemetry"), getJSON("/api/lag"), getJSON("/api/graph")])', ops)
        self.assertIn("function dsBottomObserveSummaryHtml(tel, lag, graph) {", ops)
        self.assertIn("画布徽章/连线流速由观测叠加轮询刷新（R 开关，1.5s）；本页单次拉取，重进页签或按 R 关再开重新汇总。", ops)
        # R 键与命令面板同源开关联动：观测页签展开时重渲染（开→拉取，关→占位）；
        # 任务 12 起 R 键改走 dsObserveToggle（开关生命周期归一，页签联动收在开关内部）
        self.assertIn("function dsBottomObserveRefresh() {", ops)
        self.assertIn("dsBottomObserveRefresh(); // 任务 11b：观测页签展开时随开关联动重渲染（开→拉取，关→占位）", ops)
        self.assertIn('if (plain && (key === "r" || key === "R")) { // R：观测叠加开关（与命令面板同源 dsObserveToggle）', ops)

    def test_six_tabs_css_and_binding(self):
        ops = self._ui("ops.js")
        css = self._ui("style.css")
        page = self._ui("index.html")
        # 六页签渲染分发注释（dsBottomRender 六分支）与 dsValidate 校验后重建钩
        self.assertIn("// 任务 11b：事件字典", ops)
        self.assertIn("// 任务 11b：流契约", ops)
        self.assertIn("// 任务 11b：定时器堆（只读）", ops)
        self.assertIn("// 任务 11b：快照差异", ops)
        self.assertIn("// 任务 11b：重构日志", ops)
        self.assertIn("// 任务 11b：观测", ops)
        self.assertIn(
            'if (DS_BOTTOM.tab === "events" || DS_BOTTOM.tab === "contracts") dsBottomRender(); // 任务 11b：编辑链校验完成后重建行内表格',
            ops,
        )
        # change 事件委托：行内编辑提交（事件字典/流契约；dsSyncFromText 文本框手改优先）
        self.assertIn(
            'body.addEventListener("change", function (event) { // 任务 11b：事件字典/流契约行内编辑提交（change＝失焦/回车）',
            ops,
        )
        self.assertIn("if (input.dataset.dsEvent !== undefined) dsBottomEventCommit(input, dsl);", ops)
        self.assertIn("else if (input.dataset.dsCtr !== undefined) dsBottomContractCommit(input, dsl);", ops)
        # 底部容器注释：九页签均由 ops.js 渲染（DSL 文本走 #ds-dsl-pane）
        self.assertIn("九页签内容容器", page)
        # 样式族：行内输入/徽章/流契约栅格与日志行/快照差异三色行/重构记录卡/观测四格
        for marker in (
            ".ds-dic-table th:nth-child(1),",
            ".ds-dic-input {",
            ".ds-dic-btn {",
            ".ds-badge {",
            ".ds-badge-warn {",
            ".ds-badge-init {",
            ".ds-ctr-grid {",
            ".ds-ctr-select {",
            ".ds-ctr-refs {",
            ".ds-ctr-block {",
            ".ds-ctr-logline {",
            ".ds-diff-sec {",
            ".ds-diff-add {",
            ".ds-diff-del {",
            ".ds-diff-chg {",
            ".ds-diff-same {",
            ".ds-rf-row {",
            ".ds-rf-kind {",
            ".ds-rf-equiv {",
            ".ds-obs-grid {",
            ".ds-obs-cell {",
        ):
            self.assertIn(marker, css, marker)


class Task12AnchorTests(unittest.TestCase):
    """v2.0 任务 12：观测覆盖层＋状态栏新增段＋YAML/发布/回滚对话框锚点——
    观测叠加（R 键/命令面板/观测页签三入口同源 dsObserveToggle；开=立即首轮＋
    setInterval 1.5s 单点轮询 /api/telemetry＋/api/lag＋/api/graph 并发（过期令牌
    ＋防重入），关=clearInterval＋清画布叠加；离开设计层停表清叠加、回层开关
    仍开续表；卡片/连线重建后按缓存重绘）；徽章/流速数据映射诚实（calls 收/发
    求和、_lag_stats count>0、health 非 healthy 才渲染、无数据不渲染；连线流速=
    telemetry.backtest.events 每流推送计数差分÷真实间隔，观测块只读零写）；
    状态栏新增 #ds-status-dirty（dsPushUndo 置位；保存/应用/发布成功清零）与
    #ds-status-depth（复合体最大嵌套深度：顶层 1、子体父+1、空 0）；YAML 对话框
    （to_yaml 导出回填/from_yaml confirm 覆盖草稿可撤销）；发布/回滚对话框
    （版本列表 digest 前 8 位、发布 note/operator＋重构队列入账清空、回滚 confirm
    载草稿不自动挂载）；对话框 Esc 链序先于命令面板 Esc；顶栏四钮接线。"""

    @staticmethod
    def _ui(name):
        return (ROOT / "ui" / name).read_text(encoding="utf-8")

    def test_observe_overlay_lifecycle(self):
        ops = self._ui("ops.js")
        # 三入口同源开关：开=启动轮询（立即首轮）、关=停表清叠加＋状态栏文案切换＋观测页签联动
        self.assertIn("function dsObserveToggle()", ops)
        self.assertIn("if (DS.observe) dsObserveStart();", ops)
        self.assertIn("else dsObserveStop();", ops)
        self.assertIn('dsStatusText("ds-status-check", DS.observe ? "观测叠加开 · 1.5s 轮询" : "观测叠加关");', ops)
        # 启动：幂等＋差分基线重置＋立即首轮＋唯一轮询点 setInterval（禁 rAF）
        self.assertIn("function dsObserveStart() {", ops)
        self.assertIn("if (DS.obsTimer) return;", ops)
        self.assertIn("DS.obsPrev = null; // telemetry.backtest.events 每流推送计数差分基线重置", ops)
        self.assertIn("dsObserveTick(); // 立即首轮（不等首个 1.5s 周期）", ops)
        self.assertIn("DS.obsTimer = setInterval(dsObserveTick, 1500);", ops)
        # 停止：作废在途回包＋clearInterval＋清画布叠加（幂等）
        self.assertIn("function dsObserveStop() {", ops)
        self.assertIn("DS.obsSeq += 1; // 作废在途回包（停表后旧响应不再入画）", ops)
        self.assertIn("clearInterval(DS.obsTimer);", ops)
        self.assertIn("DS.obsTimer = 0;", ops)
        self.assertIn("function dsObserveClear() {", ops)
        # 单轮：防重入＋三接口并发＋过期令牌丢弃＋缓存（卡片/连线重建后重绘数据源）
        self.assertIn("async function dsObserveTick() {", ops)
        self.assertIn("if (!DS.observe || DS.obsBusy) return;", ops)
        self.assertIn("const token = ++DS.obsSeq; // 过期令牌（停表/竞态丢弃旧响应）", ops)
        self.assertIn('getJSON("/api/telemetry"),', ops)
        self.assertIn('getJSON("/api/lag"),', ops)
        self.assertIn('getJSON("/api/graph"),', ops)
        self.assertIn("if (token !== DS.obsSeq || !DS.observe) return; // 过期响应丢弃", ops)
        self.assertIn("DS.obsData = { tel: tel, lag: lag, graph: graph };", ops)
        self.assertIn("DS.obsRates = rates; // 缓存（dsDrawLinks 重绘后补画）", ops)
        self.assertIn("DS.obsErrs += 1; // 只读轮询失败：静默计数下轮重试", ops)
        self.assertIn("DS.obsBusy = false;", ops)
        # 观测页签联动：tick 复用本轮数据刷新（零重拉）
        self.assertIn(
            'if (DS_BOTTOM.tab === "observe" && DS.observe) { // 观测页签展开：复用本轮数据刷新（零重拉）',
            ops,
        )
        # 离开/回设计层生命周期：setMode 钩子（停表清叠加、回层开关仍开续表）
        self.assertIn("if (DS.observe) dsObserveStart(); // 任务 12：回设计层且观测开关仍开则续表", ops)
        self.assertIn("dsObserveStop(); // 任务 12：离开设计层停表并清画布叠加", ops)
        # 卡片/连线重建后按缓存重绘（renderDesign/dsRefreshAll 全路径触发）
        self.assertIn(
            "if (DS.observe && DS.obsData) { // 任务 12：观测开着时卡片重建后按缓存重绘徽章（下一轮 tick 刷新数值）",
            ops,
        )
        self.assertIn(
            "if (DS.observe && DS.obsRates) { // 任务 12：观测开着时连线重绘后按缓存流速补画 .ds-link-rate 标签",
            ops,
        )

    def test_observe_badge_field_mapping(self):
        ops = self._ui("ops.js")
        # 体匹配：runtime 图卡按体 id 匹配设计卡（data-id）；lag 池按 pool=体 id、定时按 kind
        self.assertIn('cardsById.set(String(card.id), card);', ops)
        self.assertIn('poolsByBody.set(String(row.pool), row);', ops)
        self.assertIn("timerByKind[rt.timer.kind]", ops)
        # 事件计数徽章：graph cards[].calls 逐条 received/outputs 求和（trace record）
        self.assertIn("received += Number(row && row.received) || 0; // 收段计数（trace record_call）", ops)
        self.assertIn("outputs += Number(row && row.outputs) || 0; // 发段计数（trace record_call）", ops)
        self.assertIn('items.push({ cls: "ds-cbadge-evt", text: "收 " + received + " · 发 " + outputs });', ops)
        # 滞后徽章：池 timer_lag 优先、定时 by_kind 兜底；count>0 才渲染
        self.assertIn("const lagStat = (poolLag && Number(poolLag.count) > 0) ? poolLag :", ops)
        self.assertIn("((kindStat && Number(kindStat.count) > 0) ? kindStat : null);", ops)
        self.assertIn('items.push({ cls: "ds-cbadge-lag", text: "滞后 " + num(lagStat.last, 0).toFixed(3) + "s ×" + num(lagStat.count, 0) });', ops)
        # 健康隔离徽章：cards[].health 仅非 healthy 渲染（failed/quarantined ×failures）
        self.assertIn('if (health && String(health.status || "healthy") !== "healthy") { // healthy=无徽章（无事可警）', ops)
        self.assertIn(
            'items.push({ cls: "ds-cbadge-hp", text: "健康：" + String(health.status) + " ×" + (Number(health.failures) || 0) });',
            ops,
        )
        # 诚实原则：无真实数据不渲染徽章；文本未变不触碰 DOM（每轮零扰动）
        self.assertIn("if (!items.length) { // 该体无真实数据：不渲染徽章（诚实原则）", ops)
        self.assertIn('strip.className = "ds-badges";', ops)
        self.assertIn('if (strip.dataset.sig !== sig) { // 文本未变不触碰 DOM（每 1.5s 一轮零扰动）', ops)
        # 连线流速：graph 无每流计数 → telemetry.backtest.events 差分÷真实间隔（如实替代）
        self.assertIn("const events = (tel && tel.backtest && tel.backtest.events) || {}; // 每流累计推送数", ops)
        self.assertIn("const dtMs = DS.obsPrevAt ? at - DS.obsPrevAt : 0; // 与上轮的真实间隔", ops)
        self.assertIn("rates[name] = (cur - prev) * 1000 / dtMs; // 条/秒", ops)
        self.assertIn('label.setAttribute("class", "ds-link-rate");', ops)
        self.assertIn('label.textContent = rate >= 10 ? Math.round(rate) + "/s" : rate.toFixed(1) + "/s";', ops)
        self.assertIn('label.setAttribute("y", Math.round(mid.y) + 14); // 流名标签下方错开', ops)
        # 无差分数据（首轮/停表后首轮）或该流无推送计数 → 不渲染该边流速
        self.assertIn("if (rate === undefined) return; // 该流无每流推送计数：不渲染流速", ops)

    def test_observe_readonly_no_writes(self):
        ops = self._ui("ops.js")
        # 观测覆盖层只读：块内零写操作（无 postJSON；轮询三接口全 GET）
        start = ops.index("v2.0 任务 12：观测覆盖层")
        end = ops.index("v2.0 任务 12：YAML 双向对话框")
        block = ops[start:end]
        self.assertNotIn("postJSON(", block)
        self.assertIn("getJSON(", block)
        self.assertEqual(1, block.count("setInterval(dsObserveTick, 1500)"))
        self.assertEqual(1, block.count("clearInterval(DS.obsTimer)"))

    def test_status_dirty_and_depth(self):
        ops = self._ui("ops.js")
        page = self._ui("index.html")
        # 状态栏新增两段：dirty（● 未保存/已保存）与深度；五段既有 id 原样保留
        for span_id in (
            "ds-status-zoom", "ds-status-pos", "ds-status-sel",
            "ds-status-check", "ds-status-count",
            "ds-status-dirty", "ds-status-depth",
        ):
            self.assertIn('id="%s"' % span_id, page, span_id)
        self.assertIn('<span id="ds-status-dirty">已保存</span>', page)
        self.assertIn('<span id="ds-status-depth">深度 0</span>', page)
        # dirty：每次 dsPushUndo 置位；保存/应用/发布成功清零；文本/类名同步
        self.assertIn('DS.dirty = true; // 任务 12：进入变更即未保存（每次 dsPushUndo 置位；保存/应用/发布成功清零）', ops)
        self.assertIn('el.textContent = DS.dirty ? "● 未保存" : "已保存";', ops)
        self.assertIn('el.classList.toggle("ds-dirty", !!DS.dirty);', ops)
        self.assertIn("function dsDirtySync() {", ops)
        self.assertIn('DS.dirty = false; // 任务 12：已挂载运行=草稿与运行系统一致（#ds-status-dirty → 已保存）', ops)
        self.assertIn('DS.dirty = false; // 任务 12：保存=草稿已同步（#ds-status-dirty → 已保存）', ops)
        self.assertIn('DS.dirty = false; // 发布成功=草稿已归档成版本（#ds-status-dirty → 已保存）', ops)
        # 深度：顶层体=1、子体=父+1、空=0；renderDesign/dsRefreshAll 全路径刷新
        self.assertIn("function dsDesignDepth(dsl) {", ops)
        self.assertIn("if (kid && typeof kid === \"object\") walk(kid, depth + 1); // 子体=父+1", ops)
        self.assertIn("if (body && typeof body === \"object\") walk(body, 1); // 顶层体=1", ops)
        self.assertIn("return max; // 空 DSL=0", ops)
        self.assertIn('dsStatusText("ds-status-depth", "深度 " + dsDesignDepth(OPS.designDsl));', ops)
        self.assertIn("function dsStatusDepth() {", ops)
        self.assertIn("dsStatusDepth(); // 任务 12：#ds-status-depth 复合体最大嵌套深度随结构变化刷新", ops)
        self.assertIn("dsStatusDepth(); // 任务 12：#ds-status-depth 随每次渲染刷新（loadDesign/dsRefreshAll/dsAdoptDesign 全路径）", ops)

    def test_yaml_dialog_roundtrip(self):
        ops = self._ui("ops.js")
        page = self._ui("index.html")
        # DOM：#designer 层内、初始 hidden；文本域＋导出/导入/关闭＋结果行
        for marker in (
            'id="ds-yaml-dialog"',
            'id="ds-yaml-text"',
            'data-ds-yaml-close="1"',
            'data-ds-yaml-act="to"',
            'data-ds-yaml-act="from"',
            'id="ds-yaml-msg"',
        ):
            self.assertIn(marker, page, marker)
        self.assertIn('class="ds-dialog hidden"', page)
        start = page.index('id="ds-yaml-dialog"')
        self.assertLess(page.index('id="designer"'), start)
        self.assertLess(start, page.index("</section>", start))
        # 开关＋结果行
        self.assertIn("const DS_YAML = { open: false, busy: false };", ops)
        self.assertIn("function dsYamlOpen() {", ops)
        self.assertIn("function dsYamlClose() {", ops)
        # 导出：POST /api/designer/yaml {direction:"to_yaml", dsl} → res.yaml 回填文本域
        self.assertIn("async function dsYamlExport() {", ops)
        self.assertIn('await postJSON("/api/designer/yaml", { direction: "to_yaml", dsl: dsl });', ops)
        self.assertIn('if (text) text.value = yaml;', ops)
        # 导入：confirm → POST {direction:"from_yaml", yaml} → dsAdoptDesign（可撤销）→ 自动校验
        self.assertIn("async function dsYamlImport() {", ops)
        self.assertIn('if (!window.confirm("将用 YAML 解析出的 DSL 覆盖当前草稿？（可撤销）")) return;', ops)
        self.assertIn('await postJSON("/api/designer/yaml", { direction: "from_yaml", yaml: yaml });', ops)
        self.assertIn('dsAdoptDesign(dsl, "已从 YAML 导入");', ops)

    def test_publish_rollback_dialog(self):
        ops = self._ui("ops.js")
        page = self._ui("index.html")
        # DOM：发布区（note/operator/发布钮）＋版本列表＋刷新＋结果行
        for marker in (
            'id="ds-pub-dialog"',
            'id="ds-pub-note"',
            'id="ds-pub-operator"',
            'data-ds-pub-close="1"',
            'data-ds-pub-act="publish"',
            'data-ds-pub-act="refresh"',
            'id="ds-pub-msg"',
            'id="ds-pub-list"',
        ):
            self.assertIn(marker, page, marker)
        # 打开即刷新版本列表；列表新→旧、digest 前 8 位、每行「回滚」按钮带版本号
        self.assertIn("const DS_PUB = { open: false, busy: false };", ops)
        self.assertIn("function dsPubOpen() {", ops)
        self.assertIn("function dsPubClose() {", ops)
        self.assertIn("async function dsPubRefreshList() {", ops)
        self.assertIn('const versions = await getJSON("/api/designer/designs");', ops)
        self.assertIn("const rows = (Array.isArray(versions) ? versions : []).slice().reverse(); // 升序存储 → 新→旧展示", ops)
        self.assertIn('esc(digest.slice(0, 8) || "—")', ops)
        self.assertIn('<button type="button" data-ds-pub-ver="', ops)
        self.assertIn("暂无已发布版本", ops)
        # 发布：POST {dsl, note, operator} → 重构队列入账后清空（不入撤销栈）→ dirty 清零 → 刷新列表
        self.assertIn("async function dsPubPublish() {", ops)
        self.assertIn("const res = await postJSON(\"/api/designer/publish\", {", ops)
        self.assertIn("dsl: dsl,", ops)
        self.assertIn("note: String((noteEl && noteEl.value) || \"\").trim(),", ops)
        self.assertIn("operator: String((opEl && opEl.value) || \"\").trim(),", ops)
        self.assertIn("if (dsl.design) dsl.design.refactors = []; // 已入账队列清空（不入撤销栈：账目清理非设计变更）", ops)
        self.assertIn('designMsg("已发布 v" + version + " · 重构队列 " + queue + " 条已入账");', ops)
        # 回滚：confirm → POST {version} → 响应 dsl 载草稿（可撤销；不自动挂载运行）
        self.assertIn("async function dsPubRollback(version) {", ops)
        self.assertIn('if (!window.confirm("将回滚到版本 v" + ver + " 并把该版本 DSL 载入为草稿（不自动挂载运行）？")) return;', ops)
        self.assertIn('const res = await postJSON("/api/designer/rollback", { version: ver });', ops)
        self.assertIn('dsAdoptDesign(dsl, "已回滚到版本 v" + ver);', ops)

    def test_dialog_esc_and_bindings(self):
        ops = self._ui("ops.js")
        # 对话框 Esc 链序：先于命令面板 Esc（两者都开时对话框优先；随后才轮到面板/清选链）
        # （v6.0 H11：三对话框合一链——YAML/发布/生成一并收敛关闭）
        self.assertIn(
            'if ((DS_YAML.open || DS_PUB.open || DS_GEN.open) && key === "Escape")',
            ops,
        )
        self.assertLess(
            ops.index('if ((DS_YAML.open || DS_PUB.open || DS_GEN.open) && key === "Escape")'),
            ops.index('if (DS_PALETTE.open && key === "Escape")'),
        )
        # 对话框容器键处理（输入框聚焦路径）：容器 Esc 关闭＋事件委托（点击关闭/导出/导入/发布/回滚/刷新/生成/下载）
        self.assertIn("const DS_DIALOGS = { bound: false };", ops)
        self.assertIn("function dsBindDialogs() {", ops)
        self.assertIn("if (DS_DIALOGS.bound) return;", ops)
        self.assertIn('yamlBox.addEventListener("click", function (event) {', ops)
        self.assertIn('pubBox.addEventListener("click", function (event) {', ops)
        self.assertIn('genBox.addEventListener("click", function (event) {', ops)
        self.assertIn('dsPubRollback(String(verBtn.dataset.dsPubVer || ""));', ops)
        # 顶栏四钮接线：apply 同源应用；publish/rollback 开发布对话框；yaml 开 YAML 对话框
        self.assertIn("if (dsApplyBtn) dsApplyBtn.addEventListener(\"click\", dsPaletteApply);", ops)
        self.assertIn("if (dsPublishBtn) dsPublishBtn.addEventListener(\"click\", dsPubOpen);", ops)
        self.assertIn("if (dsRollbackBtn) dsRollbackBtn.addEventListener(\"click\", dsPubOpen);", ops)
        self.assertIn("if (dsYamlBtn) dsYamlBtn.addEventListener(\"click\", dsYamlOpen);", ops)
        self.assertIn(
            "dsBindDialogs(); // 任务 12：YAML/发布两对话框事件绑定（幂等：关闭/导出/导入/发布/回滚/刷新＋容器 Esc）",
            ops,
        )
        # 命令面板命令接线同源：publish/rollback/yaml 开对话框；observe 走 dsObserveToggle
        palette = ops[ops.index("const DS_PALETTE_CMDS = ["):ops.index("function dsPaletteOpen()")]
        self.assertIn('run: function () { dsPubOpen(); } },', palette)
        self.assertIn('run: function () { dsYamlOpen(); } },', palette)

    def test_task12_css(self):
        css = self._ui("style.css")
        # 状态栏新增段＋徽章条/三型徽章＋流速标签＋对话框族＋发布版本行
        for marker in (
            "#ds-status-dirty {",
            "#ds-status-dirty.ds-dirty {",
            "#ds-status-depth {",
            ".ds-badges {",
            ".ds-cbadge {",
            ".ds-cbadge-evt {",
            ".ds-cbadge-lag {",
            ".ds-cbadge-hp {",
            ".ds-link-rate {",
            ".ds-dialog {",
            ".ds-dialog.hidden {",
            ".ds-dialog-head {",
            ".ds-dialog-row {",
            ".ds-dialog-msg {",
            ".ds-pub-list {",
            ".ds-pub-row {",
            ".ds-pub-row > .ds-pub-meta {",
            ".ds-pub-row > button {",
        ):
            self.assertIn(marker, css, marker)

    def test_task12_red_lines(self):
        ops = self._ui("ops.js")
        page = self._ui("index.html")
        css = self._ui("style.css")
        # 红线：动画循环恰 2（轮询走 setInterval 不加帧）；占位措辞全量清零（三文件）
        self.assertEqual(2, ops.count("requestAnimationFrame(frame)"))
        self.assertEqual(0, ops.count("由后续任务接线"))
        self.assertEqual(0, ops.count("任务 12 接线"))
        self.assertEqual(0, ops.count("任务 12 前端接线"))
        self.assertEqual(0, page.count("由后续任务接线"))
        self.assertEqual(0, css.count("由后续任务接线"))
        self.assertEqual(0, page.count('title="后续任务启用"'))
        # 不变量保持：data-ds-act 11（v6.0 生成产物钮）、页签 10、检查器 6、阶段 4、面板命令 14
        self.assertEqual(11, page.count("data-ds-act="))
        self.assertEqual(10, page.count("data-ds-tab="))
        self.assertEqual(6, page.count("data-ds-insp="))
        self.assertEqual(4, page.count("data-ds-phase="))
        palette = ops[ops.index("const DS_PALETTE_CMDS = ["):ops.index("function dsPaletteOpen()")]
        self.assertEqual(14, palette.count('id: "'), palette.count('id: "'))
        # apply/save 既有请求键与文案原样（任务 12 只加 dirty 清零，不改请求）
        self.assertIn('postJSON("/api/designer/apply", { dsl: dsl })', ops)
        self.assertIn('"已应用："', ops)
        self.assertIn("已同步保存工作台", ops)


if __name__ == "__main__":
    unittest.main()
