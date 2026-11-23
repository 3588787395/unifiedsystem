"""界面统一体（view）：动态图/画板视图状态即引擎状态（深度开发原则专项测试）。

三层：体单元（ViewBody 三类命令入账/changed 产出/种子隔离）→ 工厂注册
（TYPE_FACTORIES/TYPE_META 一致性、编译产物订阅产出与种子）→ 系统闭环
（submit_event 入总线 → 引擎投递 → graph 镜像派生卡）。未知 kind 忽略、
未声明流拒绝、无产出流只记账不发，均在各自层级断言。
"""

import unittest

from bodies.view import ViewBody
from config.designer import TYPE_META
from config.graph import TYPE_FACTORIES, compile_graph
from config.slots import classify_key, six_slot_view
from engine.envelope import new_event
from run import System


def _stream(name, kinds, semantics="Snapshot", capacity=64):
    """完整流七字段（typesystem 校验要求全字段）。"""
    return {
        "name": name,
        "schema": kinds,
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": semantics,
        "capacity": capacity,
    }


def _event(kind, subject="", payload=None, ts=1.0):
    """测试命令事件。"""
    return new_event("Evt", kind, subject, payload or {}, {"origin": "test"}, ts=ts)


def _view_dsl(layout=None):
    """最小界面统一体图：系统流（timer.ticks/ctl）＋ ui.command/ui.changed ＋ ui.view。"""
    return {
        "version": "view-t1",
        "streams": [
            _stream("timer.ticks", ["timer.tick", "clock_tick"]),
            _stream("ctl", ["ctrl.timer.register", "ctrl.graph.switch"],
                    semantics="Command", capacity=32),
            _stream("ui.command", ["view.layout", "view.deck", "view.reset"],
                    semantics="Command"),
            _stream("ui.changed", ["view.changed"], semantics="Delta"),
        ],
        "bodies": [
            {
                "id": "ui.view",
                "type": "view",
                "label": "界面视图",
                "role": "operator",
                "subscribe": ["ui.command"],
                "produce": ["ui.changed"],
                "params": {"layout": layout if layout is not None else {}},
            },
        ],
    }


class ViewBodyTests(unittest.TestCase):
    """体单元：命令入账、changed 产出、种子隔离、非法配置拒绝。"""

    def _body(self, **kw):
        return ViewBody(
            "ui.view",
            command_stream="ui.command",
            change_stream="ui.changed",
            **kw,
        )

    def test_layout_patch_subject_and_changed_event(self):
        body = self._body()
        body.state, out = body.fn(body.state, [
            _event("view.layout", "clock.source", {"x": 10, "y": 20}),
        ])
        self.assertEqual(body.state["revisions"], 1)
        self.assertEqual(body.state["ops"], 1)
        self.assertEqual(body.state["cards"], {"clock.source": {"x": 10, "y": 20}})
        self.assertEqual(len(out), 1)
        changed = out[0]
        self.assertEqual(changed.kind, "view.changed")
        self.assertEqual(changed.payload, {"revisions": 1, "ops": 1, "card_count": 1})
        self.assertEqual(changed.subject, "ui.view")
        # 第二批：payload.cards 批量合并，revisions/ops 累进
        body.state, out = body.fn(body.state, [
            _event("view.layout", "", {"cards": {"pulse.count": {"x": 1, "y": 2}}}),
        ])
        self.assertEqual(body.state["revisions"], 2)
        self.assertEqual(body.state["ops"], 2)
        self.assertEqual(body.state["cards"], {
            "clock.source": {"x": 10, "y": 20},
            "pulse.count": {"x": 1, "y": 2},
        })
        self.assertEqual(out[0].payload["revisions"], 2)

    def test_deck_merge_limited_fields(self):
        body = self._body()
        body.state, out = body.fn(body.state, [
            _event("view.deck", "", {"zoom": 1.5, "focus": "pulse.chain", "junk": "丢弃"}),
        ])
        self.assertEqual(body.state["deck"], {
            "mode": "columns", "focus": "pulse.chain", "zoom": 1.5,
        })
        self.assertEqual(body.state["revisions"], 1)
        self.assertEqual(out[0].payload, {"revisions": 1, "ops": 1, "card_count": 0})

    def test_reset_returns_to_seed_and_default_deck(self):
        body = self._body(layout={"a": {"x": 1, "y": 2}})
        body.state, _ = body.fn(body.state, [_event("view.layout", "a", {"x": 99, "y": 99})])
        body.state, out = body.fn(body.state, [_event("view.reset")])
        self.assertEqual(body.state["cards"], {"a": {"x": 1, "y": 2}})
        self.assertEqual(body.state["deck"], {"mode": "columns", "focus": "", "zoom": 1.0})
        self.assertEqual(body.state["revisions"], 2)
        self.assertEqual(body.state["ops"], 2)

    def test_seed_isolation(self):
        layout = {"b": {"x": 5}}
        body = self._body(layout=layout)
        layout["b"]["x"] = 999  # 构造后外部改 layout 不影响体
        body.state["cards"]["b"]["x"] = 777  # 运行态污染不了种子
        body.state, _ = body.fn(body.state, [_event("view.reset")])
        self.assertEqual(body.state["cards"], {"b": {"x": 5}})

    def test_fold_and_col_layout_fields(self):
        body = self._body()
        body.state, _ = body.fn(body.state, [
            _event("view.layout", "a", {"x": 1, "y": 2, "folded": True, "col": "pulse"}),
        ])
        self.assertEqual(body.state["cards"],
                         {"a": {"x": 1, "y": 2, "folded": True, "col": "pulse"}})

    def test_unknown_kind_ignored(self):
        body = self._body()
        state, out = body.fn(body.state, [_event("demo.delta", "x", {"x": 1})])
        self.assertIs(state, body.state)  # 状态原对象返回：不动、不复制、不计修订
        self.assertEqual(out, [])

    def test_no_change_stream_ledger_only(self):
        body = ViewBody("ui.view", command_stream="ui.command", change_stream="")
        body.state, out = body.fn(body.state, [_event("view.layout", "a", {"x": 1})])
        self.assertEqual(body.state["revisions"], 1)
        self.assertEqual(body.state["cards"], {"a": {"x": 1}})
        self.assertEqual(out, [])

    def test_invalid_layout_rejected(self):
        with self.assertRaises(ValueError):
            ViewBody("ui.view", command_stream="ui.command", layout={"a": "bogus"})
        with self.assertRaises(ValueError):
            ViewBody("ui.view", command_stream="ui.command", layout=["not", "dict"])

    def test_six_slot_view_classifies_view_state(self):
        """看板同构：视图状态进六槽（S 计数器＋V 横截面），无未归类。"""
        body = self._body()
        body.state, _ = body.fn(body.state, [_event("view.layout", "a", {"x": 1, "y": 2})])
        view = six_slot_view(body.state)
        by_key = {slot["key"]: slot for slot in view["slots"]}
        self.assertEqual(
            sorted(e["key"] for e in by_key["S"]["entries"]), ["ops", "revisions"])
        self.assertEqual(
            sorted(e["key"] for e in by_key["V"]["entries"]), ["cards", "deck"])
        self.assertFalse(by_key["S"]["empty"])
        self.assertFalse(by_key["V"]["empty"])
        self.assertEqual(view["unclassified"], [])

    def test_slot_patterns_do_not_reclassify_prev_keys(self):
        """守卫：prev/prev_close 业务键保持未归类（revisions 模式子串不得误伤）。"""
        self.assertIsNone(classify_key("prev"))
        self.assertIsNone(classify_key("prev_close"))
        self.assertEqual(classify_key("prev_weights"), "V")  # 既有 weights 规则不动
        self.assertEqual(classify_key("revisions"), "S")
        self.assertEqual(classify_key("ops"), "S")
        self.assertEqual(classify_key("cards"), "V")
        self.assertEqual(classify_key("deck"), "V")


class ViewFactoryTests(unittest.TestCase):
    """工厂注册：TYPE_FACTORIES/TYPE_META 一致性与编译产物。"""

    def test_registry_and_meta_consistency(self):
        self.assertIn("view", TYPE_FACTORIES)
        self.assertEqual(set(TYPE_FACTORIES), set(TYPE_META))
        meta = TYPE_META["view"]
        for field in ("label", "domain", "role", "params",
                      "subscribe_hint", "produce_hint", "desc"):
            self.assertIn(field, meta)
        self.assertEqual(meta["domain"], "common")

    def test_compile_view_body(self):
        compiled = compile_graph(_view_dsl(layout={"a": {"x": 3}}))
        body = next(b for b in compiled.bodies if b.id == "ui.view")
        self.assertEqual(body.subscribe, ["ui.command"])
        self.assertEqual(body.produce, ["ui.changed"])
        self.assertEqual(body.state["cards"], {"a": {"x": 3}})
        self.assertEqual(body.state["revisions"], 0)
        self.assertEqual(body.out_kinds, ["view.changed"])

    def test_factory_requires_command_stream(self):
        dsl = _view_dsl()
        node = dsl["bodies"][0]
        node.pop("subscribe")
        node["params"].pop("layout")
        with self.assertRaises(Exception):
            compile_graph(dsl)


class ViewSystemTests(unittest.TestCase):
    """系统闭环：submit_event 入总线 → 引擎投递 → graph 镜像派生卡。"""

    def _system(self, layout=None):
        return System(interval=0.05, dsl=_view_dsl(layout=layout))

    def test_submit_event_flows_to_view_body(self):
        system = self._system()
        result = system.submit_event(
            "ui.command", "view.layout", subject="clock.source",
            payload={"x": 12, "y": 34},
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["kind"], "view.layout")
        system.engine.iterate()
        body = system.engine.body_table["ui.view"]
        self.assertEqual(body.state["revisions"], 1)
        self.assertEqual(body.state["ops"], 1)
        self.assertEqual(body.state["cards"], {"clock.source": {"x": 12, "y": 34}})
        # changed 事件已按产出流 schema 路由入 ui.changed，可被任意统一体订阅
        changed = system.bus.peek("ui.changed")
        self.assertEqual(len(changed), 1)
        self.assertEqual(changed[0].kind, "view.changed")
        self.assertEqual(changed[0].payload["revisions"], 1)

    def test_submit_event_unknown_stream_rejected(self):
        system = self._system()
        with self.assertRaises(KeyError):
            system.submit_event("no.such.stream", "view.layout")

    def test_graph_mirrors_view_body_derived_card(self):
        system = self._system(layout={"a": {"x": 1}})
        graph = system.graph()
        card = next(c for c in graph["cards"] if c["id"] == "ui.view")
        self.assertTrue(card["active"])
        self.assertEqual(card["name"], "界面视图")
        self.assertEqual(card["column"], "ui")  # 域 common 不落 11 列 → id 前缀开列
        self.assertIn("ui", {col["key"] for col in graph["columns"]})
        body_view = next(b for b in graph["bodies"] if b["id"] == "ui.view")
        self.assertEqual(body_view["type"], "view")


if __name__ == "__main__":
    unittest.main()
