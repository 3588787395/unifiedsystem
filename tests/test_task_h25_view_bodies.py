# -*- coding: utf-8 -*-
"""任务 9（P9/H25 doc A §4 树六枚视图类统一体 :172-175）：设计面四视图体。

doc A（docs/deepseek_txt_20261123_361760.txt）§4 树六枚视图类统一体清点：
  :167 renderer 渲染物化统一体（物化角色）；:171 problem_view 问题列表
  视图统一体（任务 5 既有）；:172 定时器堆视图统一体（timer_view——草稿
  定时注册物化）；:173 快照差异视图统一体（snapshot_diff_view——草稿逐版
  体级差异）；:174 重构日志视图统一体（refactor_log_view——草稿待入账
  队列镜像）；:175 表达式控制台视图统一体（console_view——求值历史 ≤12
  条后端化）。:189-190「界面层只是 RenderSnapshotEvent 消费端」。

doc A:236 逐字：「独立视图。它们都是统一体卡片，只是角色描述和 state 摘要
不同」——四体与 problem_view 同范式（单一订阅设计器内部流 sys.designer.bus、
卡片同构、手工装配面体不进平台注册表）；产视图事件 view.timer/view.snapshot/
view.refactor/view.console（DESIGNER_KINDS 9→14 收录，回投总线无人消费、
同轮排空静止——RenderSnapshot 先例，任务 10 落字面）；ui/ops.js 对应页签改消费体输出
（GET /api/designer/view/<id> 只读路由白名单 DESIGNER_VIEW_IDS）。

判据 1-5（.trae/specs/close-audit-warnings-v3-7/tasks.md:118-130）：
  1) 四体存在，与 problem_view、renderer 合计满足 §4 树六枚视图类统一体清点；
  2) 每体 state 摘要与角色描述符合 doc A:236（卡片同构：仅角色描述和
     state 摘要不同）；
  3) 触发对应源事件（定时器注册/快照 diff/重构操作/控制台求值）→ 各体
     产视图事件且页签渲染自体输出（string-level）；
  4) 快照/恢复往返后四体状态一致（同事件序列重放确定性＋snapshot_parts
     部件往返＋_mount prev_states 携带延续三口径——System.restore_snapshots
     headless 排除设计体，见组 4 docstring）；
  5) tests/test_platform_bodies.py 文件级不改一字仍全绿（subprocess 实跑）。
"""

import copy
import json
import os
import re
import subprocess
import sys
import unittest

from bodies.designer import (
    CONSOLE_HISTORY_LIMIT,
    DESIGNER_BUS_STREAM,
    ConsoleViewBody,
    RefactorLogViewBody,
    SnapshotDiffViewBody,
    TimerViewBody,
)
from config.business_graph import BUSINESS_DSL
from config.catalog import CARDS
from config.designer import template_dsl
from config.graph import DESIGNER_KINDS, TYPE_FACTORIES
from engine.envelope import new_event
from engine.store import StateStore
from engine.time_source import BacktestClock
from run import (
    DESIGNER_MAX_ROUNDS,
    DESIGNER_ROLES,
    DESIGNER_VIEW_IDS,
    System,
)

OPS_JS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui", "ops.js")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_VIEW_BODIES = (TimerViewBody, SnapshotDiffViewBody, RefactorLogViewBody, ConsoleViewBody)
_VIEW_BODY_IDS = ("timer_view", "snapshot_diff_view", "refactor_log_view", "console_view")

# 判据 1 清点口径：§4 树六枚视图类统一体＝renderer（:167 物化）＋
# problem_view（:171）＋四视图体（:172-175）。
_SIX_VIEW_KINDS = ("renderer", "problem_view") + _VIEW_BODY_IDS


def _model_event(model, rev=1, reason="test"):
    """DesignerBody._model_event 同形状（bodies/designer.py:564-577）。"""
    return new_event(
        "Evt", "model.changed", "designer",
        {"reason": reason, "rev": rev, "seq": 0, "model": copy.deepcopy(model)},
        {"body": "designer"}, ts=1.0,
    )


def _console_event(expr, ok=True, value=None, error="", ts=1.0):
    """System.console_eval_record 同形状（run.py console_eval_record）。"""
    return new_event(
        "Evt", "console.eval", "designer",
        {"expr": expr, "sample": "{}", "ok": ok, "value": value,
         "error": error, "ts": ts},
        {"source": "workbench"}, ts=ts,
    )


class FourViewBodiesContractTests(unittest.TestCase):
    """判据 1/2：四体存在、§4 树六枚清点、:236 卡片同构、不进平台注册表。"""

    def test_six_view_bodies_tree_count_doc_a_167_175(self):
        """§4 树六枚视图类统一体：renderer＋problem_view＋四体，角色字面齐。"""
        for kind in _SIX_VIEW_KINDS:
            self.assertIn(kind, DESIGNER_ROLES, kind)
        self.assertEqual("视图角色(物化)", DESIGNER_ROLES["renderer"])  # :167
        self.assertEqual("视图角色", DESIGNER_ROLES["problem_view"])  # :171
        for body_id in _VIEW_BODY_IDS:  # :172-175 与 problem_view 同字面
            self.assertEqual("视图角色", DESIGNER_ROLES[body_id], body_id)
        self.assertEqual(frozenset(_VIEW_BODY_IDS), DESIGNER_VIEW_IDS)
        # 角色表共 10 装配体（六体＋四体），全部在册
        self.assertEqual(10, len(DESIGNER_ROLES))

    def test_card_isomorphism_doc_a_236(self):
        """:236 逐字「独立视图。它们都是统一体卡片，只是角色描述和 state 摘要不同」。

        四体卡片同构断言：同订阅设计器总线、同产线（回投总线）、同角色字面
        「视图角色」、各自 label 与 state 摘要键——仅角色描述和摘要不同。
        """
        for body_cls in _VIEW_BODIES:
            body = body_cls()
            self.assertEqual([DESIGNER_BUS_STREAM], body.subscribe, body.id)
            self.assertEqual([DESIGNER_BUS_STREAM], body.produce, body.id)
            self.assertTrue(body.label, body.id)
            self.assertIsInstance(body.state, dict, body.id)
            self.assertIn("updates", body.state, body.id)  # 摘要计数键同构
            self.assertIn("updated", body.state, body.id)
        self.assertEqual("定时器堆视图体", TimerViewBody().label)
        self.assertEqual("快照差异视图体", SnapshotDiffViewBody().label)
        self.assertEqual("重构日志视图体", RefactorLogViewBody().label)
        self.assertEqual("表达式控制台视图体", ConsoleViewBody().label)

    def test_designer_kinds_fourteen(self):
        """DESIGNER_KINDS 9→14：五新 kind 在册（view.* 四枚＋console.eval 源）。"""
        self.assertEqual(14, len(DESIGNER_KINDS))
        for kind in ("console.eval", "view.timer", "view.snapshot",
                     "view.refactor", "view.console"):
            self.assertIn(kind, DESIGNER_KINDS, kind)

    def test_not_in_platform_registry(self):
        """设计面体不进平台注册表：TYPE_FACTORIES 115、CARDS 94、九体口径不动。"""
        self.assertEqual(115, len(TYPE_FACTORIES))
        self.assertEqual(94, len(CARDS))
        card_ids = {card["id"] for card in CARDS}
        dsl_ids = {str(node.get("id")) for node in BUSINESS_DSL["bodies"]}
        for body_id in _VIEW_BODY_IDS:
            self.assertNotIn(body_id, TYPE_FACTORIES, body_id)
            self.assertNotIn(body_id, card_ids, body_id)
            self.assertNotIn(body_id, dsl_ids, body_id)


class FourViewBodiesBehaviorTests(unittest.TestCase):
    """判据 3（体级）：源事件注入 → 角色摘要物化＋视图事件产出；无关事件不动。"""

    def test_timer_view_scans_nested_timers(self):
        """:172 定时器注册：嵌套 children timers 扫描（path/body 递归口径）。"""
        body = TimerViewBody()
        model = {"bodies": [{
            "id": "n1", "type": "source",
            "timers": [{"kind": "auto", "interval": 3.0, "child": "tick"}],
            "children": [{"id": "c1", "timers": [{"kind": "score.tick", "interval": 2.0}]}],
        }]}
        state, out = body.fn(body.state, [_model_event(model)])
        self.assertEqual(1, state["updates"])
        self.assertEqual(2, len(state["registrations"]))
        self.assertEqual("n1", state["registrations"][0]["body"])
        self.assertEqual("n1/c1", state["registrations"][1]["body"])
        self.assertEqual("score.tick", state["registrations"][1]["kind"])
        self.assertEqual(1, len(out))
        self.assertEqual("view.timer", out[0].kind)
        self.assertEqual(2, out[0].payload["timers"])
        self.assertEqual(1, out[0].payload["updates"])

    def test_snapshot_diff_view_added_removed_changed(self):
        """:173 快照差异：逐版 added/removed/changed；幂等同文本不重算。"""
        body = SnapshotDiffViewBody()
        model_v1 = {"bodies": [{"id": "a", "type": "source"},
                               {"id": "b", "type": "sink"}]}
        state, out = body.fn(body.state, [_model_event(model_v1)])
        self.assertEqual(1, state["updates"])
        self.assertEqual(["a", "b"], state["last_diff"]["added"])
        self.assertEqual("view.snapshot", out[0].kind)
        # v2：删 b、增 c、改 a 的内容（同 id 不同字段）
        model_v2 = {"bodies": [{"id": "a", "type": "source", "label": "x"},
                               {"id": "c", "type": "sink"}]}
        state, out = body.fn(state, [_model_event(model_v2, rev=2)])
        self.assertEqual(2, state["updates"])
        self.assertEqual(["c"], state["last_diff"]["added"])
        self.assertEqual(["b"], state["last_diff"]["removed"])
        self.assertEqual(["a"], state["last_diff"]["changed"])
        self.assertEqual(0, state["last_diff"]["same"])
        # 幂等：同文本重提交不重算、不产事件
        state2, out2 = body.fn(state, [_model_event(model_v2, rev=3)])
        self.assertEqual(2, state2["updates"])
        self.assertEqual([], out2)

    def test_refactor_log_view_pending_mirror(self):
        """:174 重构日志：design.refactors 待入账队列镜像（发布入账清单）。"""
        body = RefactorLogViewBody()
        model = {"bodies": [], "design": {"refactors": [
            {"kind": "add_view", "from_dsl": {}, "to_dsl": {}, "note": "n1"},
            {"kind": "merge", "from_dsl": {}, "to_dsl": {}, "note": "n2"},
        ]}}
        state, out = body.fn(body.state, [_model_event(model)])
        self.assertEqual(1, state["updates"])
        self.assertEqual(2, state["pending_count"])
        self.assertEqual("add_view", state["pending"][0]["kind"])
        self.assertEqual("view.refactor", out[0].kind)
        self.assertEqual(2, out[0].payload["pending_count"])

    def test_console_view_history_cap_and_dedup(self):
        """:175 表达式控制台：≤CONSOLE_HISTORY_LIMIT 条、最新在前、同表达式去重。"""
        self.assertEqual(12, CONSOLE_HISTORY_LIMIT)  # 前端会话 12 条口径后端化
        body = ConsoleViewBody()
        state = body.state
        for i in range(15):
            state, _ = body.fn(state, [
                _console_event("e%d" % i, value=i, ts=1.0 + i)])
        self.assertEqual(15, state["updates"])
        self.assertEqual(12, len(state["history"]))  # 上限截断
        self.assertEqual("e14", state["history"][0]["expr"])  # 最新在前
        self.assertEqual("e3", state["history"][-1]["expr"])
        # 去重：重发同表达式提到最前（条数不超上限）
        state, out = body.fn(state, [_console_event("e3", value=3, ts=2.0)])
        self.assertEqual(16, state["updates"])
        self.assertEqual(12, len(state["history"]))
        self.assertEqual("e3", state["history"][0]["expr"])
        self.assertEqual("view.console", out[0].kind)
        self.assertEqual(12, out[0].payload["count"])
        # 求值失败同入史（ok=False、error 内联）
        state, _ = body.fn(state, [_console_event("bad(", ok=False,
                                                  error="SyntaxError", ts=3.0)])
        self.assertFalse(state["history"][0]["ok"])
        self.assertEqual("SyntaxError", state["history"][0]["error"])

    def test_unrelated_events_leave_states_unchanged(self):
        """无关事件（非本体源 kind）→ 状态不动、零产出（:236 卡片同构纪律）。"""
        others = [
            new_event("Cmd", "user.input", "designer", {"kind": "select"}, {}, ts=1.0),
            new_event("Evt", "selection.changed", "designer", {"ids": []}, {}, ts=1.0),
            new_event("Evt", "problem.report", "designer", {"issues": []}, {}, ts=1.0),
            new_event("Evt", "view.timer", "designer", {"timers": 1}, {}, ts=1.0),
        ]
        for body_cls in _VIEW_BODIES:
            body = body_cls()
            before = copy.deepcopy(body.state)
            state, out = body.fn(body.state, others)
            self.assertEqual(before, state, body.id)
            self.assertEqual([], out, body.id)


class DesignerChainSettleTests(unittest.TestCase):
    """判据 3（链级＋设计器静止轮实测）：_designer_drain 同轮排空静止。

    实测口径（wrap queue.drain 捕获每轮 (cat, kind)）：demo 模板（编译成功）
    set_model 链批次 [1,1,2,7,1,0]＝5 轮静止——round3 批 7＝六体链 4
    （problem.report/compile.result/execution.plan/RenderSnapshot——任务 10
    落字面）＋四体中三体 view.* 3；renderer 双物化（round3 model.changed＋
    round4 编译终态，version 2）；console.eval 链 [1,1,0]＝2 轮。四体连排
    不加轮数（六体链 5 轮不变），远小于 DESIGNER_MAX_ROUNDS=32 上限。
    """

    def _system(self):
        return System(clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL)

    def _count_batches(self, system, action):
        stream = system.bus.stream(DESIGNER_BUS_STREAM)
        real_drain = stream.drain
        rounds = []

        def counting(*args, **kwargs):
            batch = real_drain(*args, **kwargs)
            rounds.append([(event.cat, event.kind) for event in batch])
            return batch

        stream.drain = counting
        try:
            result = action()
        finally:
            stream.drain = real_drain
        return rounds, result

    def test_set_model_chain_settles_five_rounds(self):
        """set_model 链 5 轮静止（[1,1,2,7,1,0]）；四体物化＋三视图事件入批。"""
        system = self._system()
        text = json.dumps(template_dsl("demo"), ensure_ascii=False)
        rounds, resp = self._count_batches(
            system,
            lambda: system.designer_event(
                "set_model", {"text": text, "reason": "h25"}),
        )
        self.assertTrue(resp["ok"])
        self.assertEqual(11, resp["produced"])  # 六体链 8＋三视图体 3
        self.assertEqual([1, 1, 2, 7, 1, 0], [len(b) for b in rounds])
        self.assertEqual(5, len(rounds) - 1)  # 末批空＝静止退出
        self.assertLessEqual(len(rounds) - 1, DESIGNER_MAX_ROUNDS)
        # round3 批：六体 4 枚＋四体中三体 view.*（console_view 无源事件缺席）
        self.assertEqual(
            {"problem.report", "compile.result", "execution.plan",
             "RenderSnapshot", "view.timer", "view.snapshot", "view.refactor"},
            {kind for _, kind in rounds[3]},
        )
        # renderer 双物化：round3 消费 model.changed、round4 消费编译终态
        self.assertEqual(2, system._designer_body_state("renderer")["version"])
        timer = system._designer_body_state("timer_view")
        self.assertGreater(len(timer["registrations"]), 0)  # demo 模板定时注册
        diff = system._designer_body_state("snapshot_diff_view")
        self.assertEqual(1, diff["updates"])
        self.assertTrue(diff["last_diff"]["added"])
        refactor = system._designer_body_state("refactor_log_view")
        self.assertEqual(0, refactor["pending_count"])  # demo 模板无待入账

    def test_same_text_resubmit_short_circuits_chain(self):
        """同文本重提交：designer 层短路（[1,1,0]）——四体零推进（updates 不变）。"""
        system = self._system()
        text = json.dumps(template_dsl("demo"), ensure_ascii=False)
        system.designer_event("set_model", {"text": text, "reason": "h25"})
        before = {bid: system._designer_body_state(bid)["updates"]
                  for bid in _VIEW_BODY_IDS}
        rounds, resp = self._count_batches(
            system,
            lambda: system.designer_event(
                "set_model", {"text": text, "reason": "h25-again"}),
        )
        self.assertTrue(resp["ok"])
        self.assertEqual(1, resp["produced"])  # 仅 user.input，链上游短路
        self.assertEqual([1, 1, 0], [len(b) for b in rounds])
        for bid in _VIEW_BODY_IDS:
            self.assertEqual(before[bid],
                             system._designer_body_state(bid)["updates"], bid)

    def test_console_eval_chain_settles_two_rounds(self):
        """console_eval_record 链 2 轮静止（[1,1,0]）；view.console 入批入史。"""
        system = self._system()
        rounds, rec = self._count_batches(
            system,
            lambda: system.console_eval_record(
                "1 + 2", "{}", {"ok": True, "value": 3, "error": None}),
        )
        self.assertTrue(rec["ok"])
        self.assertEqual([1, 1, 0], [len(b) for b in rounds])
        self.assertEqual(2, len(rounds) - 1)
        self.assertEqual([("Evt", "view.console")], rounds[1])
        state = system._designer_body_state("console_view")
        self.assertEqual(1, state["updates"])
        self.assertEqual("1 + 2", state["history"][0]["expr"])
        self.assertEqual(3, state["history"][0]["value"])

    def test_pump_frames_leave_designer_bus_empty(self):
        """引擎泵帧不见设计器事件：pump 后设计器总线零残留、四体不推进。"""
        system = self._system()
        text = json.dumps(template_dsl("demo"), ensure_ascii=False)
        system.designer_event("set_model", {"text": text, "reason": "h25"})
        system.console_eval_record("1 + 2", "{}",
                                   {"ok": True, "value": 3, "error": None})
        before = {bid: copy.deepcopy(system._designer_body_state(bid))
                  for bid in _VIEW_BODY_IDS}
        for _ in range(3):
            system.pump()
        self.assertEqual([], list(system.bus.peek(DESIGNER_BUS_STREAM)))
        for bid in _VIEW_BODY_IDS:
            self.assertEqual(before[bid], system._designer_body_state(bid), bid)


class RestoreRoundTripTests(unittest.TestCase):
    """判据 4：快照/恢复往返后四体状态一致（三口径）。

    System.persist_snapshots/restore_snapshots 为 headless 快照通道
    （设计器面体不入 store 快照集——Web 面板重开走 _designer_bodies
    prev_states 携带），故判据 4 以三口径实证：(a) 同事件序列两系统重放
    状态语义字段一致；(b) 体 snapshot_parts 部件入 store 读回字节相等＋
    JSON 可序列化；(c) _mount prev_states 携带后事件应用其上延续递增。
    """

    def _system(self):
        return System(clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL)

    def _drive(self, system):
        text = json.dumps(template_dsl("demo"), ensure_ascii=False)
        system.designer_event("set_model", {"text": text, "reason": "h25"})
        system.console_eval_record("1 + 1", "{}",
                                   {"ok": True, "value": 2, "error": None})
        system.console_eval_record("bad(", "{}",
                                   {"ok": False, "value": None,
                                    "error": "SyntaxError"})
        text2 = json.dumps(template_dsl("business"), ensure_ascii=False)
        system.designer_event("set_model", {"text": text2, "reason": "h25-2"})

    @staticmethod
    def _semantic(state):
        """剥物化时间戳（updated/history[].ts——时钟非确定性字段）。"""
        trimmed = copy.deepcopy(state)
        trimmed.pop("updated", None)
        for item in trimmed.get("history") or []:
            if isinstance(item, dict):
                item.pop("ts", None)
        return trimmed

    def test_same_event_replay_states_identical(self):
        """(a) 同事件序列重放：两系统四体状态语义字段逐体相等。"""
        first = self._system()
        second = self._system()
        self._drive(first)
        self._drive(second)
        for bid in _VIEW_BODY_IDS:
            self.assertEqual(
                self._semantic(first._designer_body_state(bid)),
                self._semantic(second._designer_body_state(bid)),
                bid,
            )

    def test_snapshot_parts_roundtrip(self):
        """(b) snapshot_parts 部件入 store 读回 serialize 字节相等＋JSON 往返。"""
        system = self._system()
        self._drive(system)
        store = StateStore()
        for body_cls in _VIEW_BODIES:
            body = next(b for b in system._designer_bodies
                        if b.id == body_cls().id)
            parts = body.snapshot_parts(body.state)
            self.assertTrue(parts, body.id)
            for part_id, data in parts.items():
                store.put(part_id, data)
        for body_cls in _VIEW_BODIES:
            body = next(b for b in system._designer_bodies
                        if b.id == body_cls().id)
            self.assertEqual(
                body.serialize(body.state), store.get(body.id), body.id)
            json.loads(body.serialize(body.state))  # JSON 可序列化（落盘通道）

    def test_mount_prev_states_carry_over(self):
        """(c) prev_states 携带延续：重挂载后事件应用其上（updates 递增非重置）。"""
        first = self._system()
        self._drive(first)
        second = self._system()
        # 模拟 run.py _mount：_designer_bodies 重建时 prev_states deepcopy 携带
        for body in second._designer_bodies:
            prev = next((b for b in first._designer_bodies
                         if b.id == body.id), None)
            if prev is not None:
                body.state = copy.deepcopy(prev.state)
        before = second._designer_body_state("console_view")["updates"]
        second.console_eval_record("2 + 2", "{}",
                                   {"ok": True, "value": 4, "error": None})
        state = second._designer_body_state("console_view")
        self.assertEqual(before + 1, state["updates"])  # 延续非重置
        self.assertEqual("2 + 2", state["history"][0]["expr"])
        self.assertEqual("bad(", state["history"][1]["expr"])  # 携带历史延续
        timer = second._designer_body_state("timer_view")
        self.assertEqual(
            first._designer_body_state("timer_view")["registrations"],
            timer["registrations"],
        )


class UiTabsConsumeBodyOutputTests(unittest.TestCase):
    """判据 3（页签 string-level）：四页签改消费体输出（GET /api/designer/view/<id>）。"""

    @staticmethod
    def _text():
        with open(OPS_JS, encoding="utf-8") as handle:
            return handle.read()

    @classmethod
    def _fn_body(cls, text, header):
        start = text.index(header)
        match = re.search(r"\n  (?:/\*|//|async function |function )",
                          text[start + 10:])
        end = start + 10 + match.start() if match else len(text)
        return text[start:end]

    def test_timers_tab_reads_timer_view_output(self):
        """定时器堆：段 1 改读 timer_view 体输出；运行堆段 /api/telemetry 保留。"""
        text = self._text()
        run = self._fn_body(text, "async function dsBottomTimersRun() {")
        registry = self._fn_body(text, "function dsBottomTimerRegistryHtml(res) {")
        self.assertIn('getJSON("/api/designer/view/timer_view")', run)
        self.assertNotIn('postJSON("/api/designer/compile"', run)  # 即时编译对照退役
        self.assertIn('getJSON("/api/telemetry")', run)  # 运行堆摘要保留
        self.assertIn("res.registrations", registry)  # 体输出 registrations 键
        # 页签骨架保留零编辑控件边界（test_timers_tab 同口径区间断言）
        timers_html = text[text.index("function dsBottomTimersHtml() {"):]
        timers_html = timers_html[: timers_html.index(
            "function dsBottomTimerRegistryHtml(res) {")]
        for banned in ("data-ds-ctr=", "data-ds-event=", "data-ds-bottom-btn"):
            self.assertNotIn(banned, timers_html, banned)

    def test_snapshots_tab_draft_diff_block(self):
        """快照差异：新增草稿快照差异区块读 snapshot_diff_view；既有三段保留。"""
        text = self._text()
        run = self._fn_body(text, "async function dsBottomSnapshotsRun() {")
        self.assertIn("data-ds-snap-diff", run)
        self.assertIn('getJSON("/api/designer/view/snapshot_diff_view")', text)
        self.assertIn("function dsBottomSnapDiffSectionHtml(state) {", text)
        # 既有对比段全保留（草稿↔运行/快照树/六槽两次编译）
        self.assertIn('const data = await getJSON("/api/design");', run)
        self.assertIn("dsBottomSnapTreeLoad(treeEl, token);", run)
        self.assertIn("dsBottomSnapSlotsHtml(pair[0], pair[1]);", run)

    def test_refactor_tab_pending_block(self):
        """重构日志：新增草稿待入账区块读 refactor_log_view；已入账列表保留。"""
        text = self._text()
        run = self._fn_body(text, "async function dsBottomRefactorRun() {")
        self.assertIn("data-ds-rf-pending", run)
        self.assertIn('getJSON("/api/designer/view/refactor_log_view")', run)
        self.assertIn('const records = await getJSON("/api/designer/refactor");', run)
        self.assertIn("function dsBottomRefactorPendingHtml(state) {", text)

    def test_console_tab_reads_body_output(self):
        """表达式控制台：历史区改读 console_view 体输出；前端会话历史退役。"""
        text = self._text()
        self.assertIn("async function dsBottomExprViewRun() {", text)
        run = self._fn_body(text, "async function dsBottomExprViewRun() {")
        self.assertIn('getJSON("/api/designer/view/console_view")', run)
        self.assertIn("DS_BOTTOM.exprView = res && res.state ? res.state : { history: [] };", run)
        # 前端会话级历史退役（unshift/12 截断/exprHistory 字段全撤）
        self.assertNotIn("DS_BOTTOM.exprHistory", text)
        self.assertNotIn("exprHistory.unshift", text)
        # 激活即拉体输出（页签打开路径）
        set_tab = self._fn_body(text, "function dsBottomSetTab(name) {")
        self.assertIn("dsBottomExprViewRun();", set_tab)


class PlatformZeroChangeGuardTests(unittest.TestCase):
    """判据 5：tests/test_platform_bodies.py 文件级不改一字仍全绿（subprocess 实跑）。"""

    def test_platform_bodies_suite_green(self):
        """subprocess 实跑 tests.test_platform_bodies：全绿（rc 0、OK）。"""
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "tests.test_platform_bodies"],
            cwd=REPO_ROOT, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=300,
        )
        tail = (result.stderr or "") + (result.stdout or "")
        self.assertEqual(0, result.returncode, tail[-2000:])
        self.assertIn("OK", tail)

    def test_platform_registry_untouched(self):
        """平台注册表零改动回归：TYPE_FACTORIES 115、CARDS 94（判据 5 边界）。"""
        self.assertEqual(115, len(TYPE_FACTORIES))
        self.assertEqual(94, len(CARDS))


if __name__ == "__main__":
    unittest.main()
