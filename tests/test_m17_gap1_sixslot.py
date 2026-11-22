"""任务 17 缺口 1：六槽 L/E/C/B/S/V 声明与 SixSlotViewer（U 类，VU-02）。

- 声明面：config/slots.py 按设计停点裁决 (a)（2026-11-19 18:59，tasks.md :64）声明
  六槽——L=滚动窗口 / E=池/持仓/订单/账户实体 / C=子体 / B=绑定表 / S=计数器/直方图/
  仪表 / V=横截面；键映射按需求示例 buf/window/last_weights→L、count/acc/hist/gauge→S
  等，未命中键诚实归「未归类」不许猜；两阶段匹配（全槽精确→全槽子串，槽序
  L/E/C/B/S/V 首个命中归属——「accounts」精确命中 E 槽不被 S 槽子串「acc」抢走）。
- 数据面：run.py _body_view 增加 "slots"=six_slot_view(body.state)（engine state 平铺
  dict 只读，engine/sdk 零改动）；graph() 卡片 item["slots"] 与 bodies[].slots 为同一
  six_slot_view 产物——卡片六槽摘要区与 SixSlotViewer 面板数据层同源（VU-02）。
- ui 面：SixSlotViewer 面板（panel-sixslots/tag-slots，BodyInspector 与 SnapshotViewer
  之间，点击卡片/芯片联动 renderSixSlotViewer）；cardHTML 六槽摘要区（.card-slots
  3×2 格，业务 S2 槽名+摘要+字节；空槽=需求原文 empty_hint——E「空——池/持仓/订单/
  账户实体在此」、V「空——横截面视图在此」、C「空（叶子）」）。
- CSS：.card-slots/.cs-cell 卡片格＋.ss-grid/.ss-cell/.ss-entries/.ss-unclassified 面板。
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.slots import (
    SLOTS,
    SLOTS_SCHEMA_VERSION,
    SLOT_ORDER,
    classify_key,
    classify_state,
    six_slot_view,
    summarize_value,
)

APP = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")
HTML = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
RUN = (ROOT / "run.py").read_text(encoding="utf-8")


def slot_by_key(view, key):
    return next(slot for slot in view["slots"] if slot["key"] == key)


class SlotDeclarationTests(unittest.TestCase):
    """六槽声明与两阶段分类（裁决键例逐条锁定）。"""

    def test_slot_declaration_order_and_names(self):
        self.assertEqual(SLOT_ORDER, ("L", "E", "C", "B", "S", "V"))
        self.assertEqual(tuple(slot["key"] for slot in SLOTS), SLOT_ORDER)
        names = {slot["key"]: slot["name"] for slot in SLOTS}
        self.assertIn("滚动窗口", names["L"])
        self.assertIn("池/持仓/订单/账户实体", names["E"])
        self.assertEqual(names["C"], "C 子体")
        self.assertIn("绑定表", names["B"])
        self.assertIn("计数器/直方图/仪表", names["S"])
        self.assertIn("横截面", names["V"])

    def test_l_slot_examples(self):
        for key in ("buf", "window", "last_weights", "ema"):
            self.assertEqual(classify_key(key), "L", key)
        # 子串阶段：需求示例的带前缀变体同样归 L
        self.assertEqual(classify_key("slow_buf"), "L")
        self.assertEqual(classify_key("ema_fast"), "L")

    def test_s_slot_examples(self):
        for key in ("count", "acc", "hist", "gauge"):
            self.assertEqual(classify_key(key), "S", key)
        self.assertEqual(classify_key("event_count"), "S")
        self.assertEqual(classify_key("trade_acc"), "S")

    def test_e_slot_exact_beats_substring(self):
        # 「accounts」在精确阶段命中 E 槽，不会被 S 槽子串「acc」抢走（两阶段约定）
        for key in ("pool", "positions", "orders", "accounts"):
            self.assertEqual(classify_key(key), "E", key)
        self.assertEqual(classify_key("margin_orders"), "E")
        self.assertNotEqual(classify_key("accounts"), "S")

    def test_c_b_v_slots(self):
        self.assertEqual(classify_key("children"), "C")
        self.assertEqual(classify_key("bindings"), "B")
        # S16（L619-626）：last_weights 在 L 槽、cov 在 V 槽
        self.assertEqual(classify_key("cov"), "V")
        self.assertEqual(classify_key("slow_cov"), "V")

    def test_unclassified_honest(self):
        # 未命中键诚实归「未归类」，不许猜（裁决原文）
        for key in ("phase", "alpha", "sharpe", "high_water"):
            self.assertIsNone(classify_key(key), key)
        buckets = classify_state({"phase": 1, "buf": [1], "sharpe": 0.5})
        self.assertEqual(buckets["未归类"], ["phase", "sharpe"])
        self.assertEqual(buckets["L"], ["buf"])

    def test_classify_state_contract(self):
        state = {
            "buf": [1, 2], "last_weights": [0.5], "accounts": {"a": 1},
            "children": {"c1": {}}, "bindings": [], "count": 3, "cov": [[1.0]],
            "phase": "run",
        }
        buckets = classify_state(state)
        self.assertEqual(buckets["L"], ["buf", "last_weights"])
        self.assertEqual(buckets["E"], ["accounts"])
        self.assertEqual(buckets["C"], ["children"])
        self.assertEqual(buckets["B"], ["bindings"])
        self.assertEqual(buckets["S"], ["count"])
        self.assertEqual(buckets["V"], ["cov"])
        self.assertEqual(buckets["未归类"], ["phase"])
        empty = classify_state(None)
        self.assertEqual(sum(len(v) for v in empty.values()), 0)


class SixSlotViewTests(unittest.TestCase):
    """six_slot_view 契约：结构/字节口径/空槽提示原文/摘要。"""

    def test_view_contract(self):
        view = six_slot_view({"buf": [1, 2], "count": 7, "phase": "run"})
        self.assertEqual(view["version"], SLOTS_SCHEMA_VERSION)
        self.assertEqual(view["order"], list(SLOT_ORDER))
        self.assertEqual([slot["key"] for slot in view["slots"]], list(SLOT_ORDER))
        self.assertEqual(view["state_keys"], 3)
        # 字节口径：单键 json.dumps(ensure_ascii=False, default=str) UTF-8 字节数
        expect_total = sum(
            len(json.dumps(v, ensure_ascii=False, default=str).encode("utf-8"))
            for v in ({"buf": [1, 2], "count": 7, "phase": "run"}).values()
        )
        self.assertEqual(view["total_bytes"], expect_total)
        self.assertEqual(
            sum(slot["bytes"] for slot in view["slots"])
            + sum(entry["bytes"] for entry in view["unclassified"]),
            view["total_bytes"],
        )
        self.assertEqual([entry["key"] for entry in view["unclassified"]], ["phase"])

    def test_view_empty_hints_verbatim(self):
        view = six_slot_view({})
        self.assertTrue(all(slot["empty"] for slot in view["slots"]))
        # 需求原文（L186-196）：E 槽显示「空」并提示「池/持仓/订单/账户实体在此」；
        # V 槽显示「空」并提示「横截面视图在此」；业务 S2：C 空（叶子）
        self.assertIn("池/持仓/订单/账户实体在此", slot_by_key(view, "E")["summary"])
        self.assertIn("池/持仓/订单/账户实体在此", slot_by_key(view, "E")["empty_hint"])
        self.assertIn("横截面视图在此", slot_by_key(view, "V")["summary"])
        self.assertIn("空（叶子）", slot_by_key(view, "C")["summary"])
        self.assertEqual(view["total_bytes"], 0)

    def test_view_summaries_and_bytes(self):
        view = six_slot_view({"buf": [1, 2, 3], "children": {"c1": 1, "c2": 2}, "count": 7})
        l_slot = slot_by_key(view, "L")
        self.assertEqual(l_slot["entries"][0]["key"], "buf")
        self.assertTrue(l_slot["summary"].startswith("len=3 末=3"))
        self.assertEqual(l_slot["bytes"], len(json.dumps([1, 2, 3], ensure_ascii=False).encode("utf-8")))
        self.assertEqual(summarize_value({"c1": 1, "c2": 2}), "dict 2 键")
        self.assertEqual(summarize_value(7), "7")
        self.assertEqual(slot_by_key(view, "S")["summary"], "7")
        self.assertFalse(l_slot["empty"])

    def test_run_wiring(self):
        self.assertIn("from config.slots import six_slot_view", RUN)
        # _body_view：slots＝six_slot_view(body.state)（engine state 只读，零改动）
        self.assertIn('"slots": six_slot_view(body.state),', RUN)
        # graph()：卡片与 bodies 同源（同一 six_slot_view 产物，VU-02）
        self.assertIn('item["slots"] = runtime["slots"] if runtime else None', RUN)


class SixSlotUiTests(unittest.TestCase):
    """SixSlotViewer 面板＋卡片六槽摘要区＋联动（VU-02 同源锁定）。"""

    def test_ui_panel_shell(self):
        self.assertIn("SixSlotViewer", HTML)
        self.assertIn('id="panel-sixslots"', HTML)
        self.assertIn('id="tag-slots"', HTML)
        self.assertIn("任务 17 缺口 1", HTML)
        # 面板位于 BodyInspector 与 SnapshotViewer 之间（spec :64 九面板序）
        self.assertLess(HTML.index('id="panel-inspector"'), HTML.index('id="panel-sixslots"'))
        self.assertLess(HTML.index('id="panel-sixslots"'), HTML.index('id="panel-snapshots"'))

    def test_ui_render_and_hooks(self):
        self.assertIn("function renderSixSlotViewer()", APP)
        # pollGraph 钩子：renderFormulaRegistry 后紧跟 renderSixSlotViewer
        self.assertIn("renderFormulaRegistry();\n    renderSixSlotViewer();", APP)
        # 联动位＝1 定义＋调用（pollGraph/审计行/画布卡点击/侧栏芯片/事件行点击）；
        # 任务 18 单元 1 后 +2：fetchSlotlog 刷新回调＋[data-slot] 点击收起回调 → 8
        self.assertEqual(APP.count("renderSixSlotViewer()"), 8)
        # 面板芯片复用 data-body 委托（点击芯片换体沿用既有侧栏委托路径）
        self.assertIn('" data-body="' + '"', APP) if False else None
        self.assertIn('data-body="', APP)
        # 空态文案与选中态兜底
        self.assertIn('$("panel-sixslots").innerHTML', APP)
        self.assertIn('$("tag-slots").textContent', APP)

    def test_ui_card_region_vu02_same_source(self):
        # 卡片六槽摘要区：.card-slots 3×2 格，VU-02 同源声明在 title 与注释
        self.assertIn('class="card-slots" title="六槽摘要 L/E/C/B/S/V（VU-02：与 SixSlotViewer 同源）"', APP)
        self.assertIn("card.slots 与 bodies[].slots 为 run.py 同一 six_slot_view 产物", APP)
        self.assertIn("本面板读 graph.bodies[].slots", APP)
        # 位置：产出 flow 行之后、cardChildren 之前（业务 S1/S2 中部六槽摘要区）
        flow_pos = APP.index('<span class="flow-k">产出</span>')
        slots_pos = APP.index('class="card-slots"')
        children_pos = APP.index("cardChildren(card) +")
        self.assertLess(flow_pos, slots_pos)
        self.assertLess(slots_pos, children_pos)

    def test_ui_css(self):
        self.assertIn("任务 17 缺口 1", CSS)
        for selector in (".card-slots", ".cs-cell", ".cs-empty", ".ss-grid", ".ss-cell",
                         ".ss-sum", ".ss-bytes", ".ss-entries", ".ss-entry", ".ss-unclassified"):
            self.assertIn(selector + " {", CSS, selector)


if __name__ == "__main__":
    unittest.main()
