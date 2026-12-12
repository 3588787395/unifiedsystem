# -*- coding: utf-8 -*-
"""AccountReconcilerBody（账户对账 position.reconciler）统一体完备性测试。

R-F04-201 / F-POS-6：「F-POS-6 账户对账 AccountReconciler
  输入：系统持仓/资金 + 券商对账单
  输出：对账差异报告
  本层 state：上次对账结果
  用途：系统和券商的数据必须一致。对账发现差异要立即告警。」

§1 真实配置
- DSL 节点（config/business_graph.py）：id=position.reconciler，
  type=account_reconciler，label=账户对账，role=operator，
  subscribe=[position.snapshot]，produce=[position.reconcile,
  position.reconcile.alert]，params={broker_book: {}}。
- 工厂（config/graph.py _factory_account_reconciler L2293-2309）：
  broker_book=params.get("broker_book", {})——非 dict →
  ConfigError「broker_book 必须是对象: %s（%r）」；键 str() 强转
  （数值键 123→"123" 静默）；ctor ValueError（数量非非负 int）→
  ConfigError「账户对账 %s 配置非法: %s」。bool 数量通过
  isinstance(int) 检查（True 入册）——静默缺口记 verdicts。
- 类（bodies/business.py L6990-7102）：broker_book 每标的数量必须
  非负 int（L7005-7006）→「券商对账单数量必须为非负整数: %r=%r」；
  state 7 键 {broker_book, matched, mismatched, alerts,
  reconciliations, events, passed}；kind 守卫（L7029）。
- G3 告警扩展（task10）：差异批次即时告警——_run L7074-7090，
  mismatches 非空时同批追加 1 条 position.reconcile.alert 事件
  {rule: reconcile_mismatch, mismatches: 行数, symbols: 差异标的
  列表, as_of}（批级事件，非逐行）；无差异批次零告警；state
  alerts 仍按差异行数累计（7055）。

§2 全系统上下文
- 唯一输入流 position.snapshot：自然 26f 全零；自然 60f 21 件快
  照 → 21 份对账报告（G4 落地前 17 件；G4 闭环后公司行为调整
  落账多驱动 4 次再快照，g4-probe-out.json 校准）。
- 比对语义：symbols=sorted(系统持仓 ∪ broker_book)；逐标的
  diff=mine−theirs ≠ 0 即差异行；matched=symbols−差异。覆盖语义
  要点：broker_book 只覆盖部分标的时，未覆盖的系统持仓同样是差
  异（probe12 D 节：{000858.SZ:2} → 差异 3 行而非 1 行）。
- 覆写 vs 累计：matched/mismatched 每件快照覆写（当前对账结
  果）；alerts 按差异行数累计（告警流水）；reconciliations/
  events/passed 每件快照 +1。
- 自然 60f 演化（g3-probe-out.json）：qty 4 期三标的差异 →
  拆股 8/退市 0 阶段差异行数递减 → 末件（64.8）三标的退市归零
  与空 broker 全匹配 {matched 3, mismatched 0}；累计 alerts
  33（7×3+3×2+6×1），批级告警事件 16 条；broker 变体见
  g3-variants-probe-out.json。
- 注入快照同时到达 margin/corporate_action 等 9 订阅体——数值
  载荷安全；跨类 kind 注入被守卫跳过（probe12 I 节）。

§3 功能面
- 全匹配（broker 三标的=系统 qty 4）：qty 4 期 7 份 matched 3
  零差异；拆股后退市期漂移（末件 (0,4,−4)×3）→ alerts 39；
- 部分覆盖（{000858.SZ: 2}）→ 首件差异 3 行（000001.SZ/
  600000.SH 未覆盖各 diff 4、000858.SZ diff 2）、alerts 47；
  末件 000858.SZ (0,2,−2) 单差异；
- broker 多余标的（EXTRA.SZ）→ 首件第 4 差异行 (0,1,−1)
  sorted 末位、alerts 54；末件仅剩 EXTRA 行；
- 空快照空 broker → 0 符号 matched 0 零差异；
- 覆写 vs 累计（1 差异→2 差异两连注入：alerts 3、末件
  mismatched 2）；
- G3 告警：一标差异注入 → 同批 1 报告 + 1 告警（rule
  reconcile_mismatch、subject=体 id、流 position.reconcile.
  alert）；无差异注入 → 零告警事件；两标差异 → 单告警事件
  mismatches 2 + symbols 两元列表；qty 0 合法；bool/数值键静默
  强转。

第二源纪律：自然 60f 以独立重放（_replay 镜像 _run L7024-7091
全语义含 G3 告警分支）比对 21 份报告与末态；变体同批投递记录
重放；常量锚点取自 b06_probe12_out.json（真实引擎一次校准，
2026-12-10）与 task10 g3-probe/g3-variants-probe（G4 闭环后重
校，2026-12-12）。
"""
import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "position.reconciler"

_NODE = {
    "id": "position.reconciler",
    "type": "account_reconciler",
    "label": "账户对账",
    "role": "operator",
    "subscribe": ["position.snapshot"],
    "produce": ["position.reconcile", "position.reconcile.alert"],
    "params": {"broker_book": {}},
}

# 自然 60f 锚点（task10 g3-probe-out.json，G4 闭环后重校）
_NATURAL60_FIRST = {
    "matched": 0,
    "mismatched": 3,
    "mismatches": [
        {"symbol": "000001.SZ", "system_qty": 4, "broker_qty": 0, "diff": 4},
        {"symbol": "000858.SZ", "system_qty": 4, "broker_qty": 0, "diff": 4},
        {"symbol": "600000.SH", "system_qty": 4, "broker_qty": 0, "diff": 4},
    ],
    "as_of": 26.4,
}
_NATURAL60_LAST = {
    "matched": 3,
    "mismatched": 0,
    "mismatches": [],
    "as_of": 64.8,
}
_NATURAL60_STATS = {
    "broker_symbols": 0,
    "reconciliations": 21,
    "matched": 3,
    "mismatched": 0,
    "alerts": 33,
    "events": 21,
    "passed": 21,
}
# 自然 60f G3 告警锚点（g3-probe-out.json natural60）
_NATURAL60_ALERT_FIRST = {
    "rule": "reconcile_mismatch",
    "mismatches": 3,
    "symbols": ["000001.SZ", "000858.SZ", "600000.SH"],
    "as_of": 26.4,
}
_NATURAL60_ALERT_LAST = {
    "rule": "reconcile_mismatch",
    "mismatches": 1,
    "symbols": ["600000.SH"],
    "as_of": 55.2,
}


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点 %s" % BODY_ID)


def _events(graph):
    return [
        dict(record["envelope"]["payload"])
        for record in graph.events_of_body(BODY_ID, "position.reconcile")
    ]


def _delivered(graph):
    return [
        record
        for record in graph.trace_events(kind="position.snapshot", status="processed")
        if BODY_ID in (record.get("bodies") or [])
    ]


def _inject(graph, payload, kind="position.snapshot"):
    return graph.submit(
        "position.snapshot", "Evt", kind, "position.book", payload
    )


def _replay(records, broker_book):
    """独立第二源：镜像 _run（L7024-7091，含 G3 告警分支）逐件重算。"""
    state = {
        "broker_book": dict(broker_book),
        "matched": 0,
        "mismatched": 0,
        "alerts": 0,
        "reconciliations": 0,
        "events": 0,
        "passed": 0,
    }
    broker = dict(broker_book)
    events = []
    for record in records:
        payload = record["envelope"]["payload"] or {}
        positions = dict(payload.get("positions") or {})
        system_qty = {
            symbol: int(row.get("qty", 0) or 0) for symbol, row in positions.items()
        }
        symbols = sorted(set(system_qty) | set(broker))
        mismatches = []
        for symbol in symbols:
            mine = int(system_qty.get(symbol, 0))
            theirs = int(broker.get(symbol, 0))
            diff = mine - theirs
            if diff != 0:
                mismatches.append(
                    {
                        "symbol": symbol,
                        "system_qty": mine,
                        "broker_qty": theirs,
                        "diff": diff,
                    }
                )
        matched = len(symbols) - len(mismatches)
        state["matched"] = matched
        state["mismatched"] = len(mismatches)
        state["alerts"] += len(mismatches)
        state["reconciliations"] += 1
        state["events"] += 1
        state["passed"] += 1
        events.append(
            {
                "matched": matched,
                "mismatched": len(mismatches),
                "mismatches": mismatches,
                "as_of": round(float(record["envelope"]["ts"]), 6),
            }
        )
    return {"state": state, "events": events}


def test_wiring(make_graph):
    """【position.reconciler｜DSL 实例与接线｜合｜R-F04-201】

    节点/类/工厂三层接线：节点 dict 逐字段（G3 后 produce 双
    kind）、state 7 键初值、broker_book 空、stats 初值。
    """
    assert _node() == _NODE
    graph = make_graph(dsl=BUSINESS_DSL)
    body = graph.body(BODY_ID)
    assert body.id == BODY_ID
    assert body.label == "账户对账"
    assert body.subscribe == ["position.snapshot"]
    assert body.produce == ["position.reconcile", "position.reconcile.alert"]
    assert body.out_kinds == ["position.reconcile", "position.reconcile.alert"]
    assert body.broker_book == {}
    state = body.state
    assert sorted(state) == [
        "alerts",
        "broker_book",
        "events",
        "matched",
        "mismatched",
        "passed",
        "reconciliations",
    ]
    assert state["broker_book"] == {}
    assert state["matched"] == 0
    assert state["mismatched"] == 0
    assert state["alerts"] == 0
    assert state["reconciliations"] == 0
    assert state["events"] == 0
    assert state["passed"] == 0
    assert body.stats() == {
        "broker_symbols": 0,
        "reconciliations": 0,
        "matched": 0,
        "mismatched": 0,
        "alerts": 0,
        "events": 0,
        "passed": 0,
    }
    assert BODY_ID in graph.engine.subscription_table.get("position.snapshot", ())


def test_natural_inert_26f(make_graph):
    """【position.reconciler｜用例｜正｜R-F04-201】

    自然 26f：账本惰性 → 零快照到达 → 全零零报告。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    graph.run(26)
    assert _delivered(graph) == []
    assert _events(graph) == []
    assert graph.body(BODY_ID).stats() == {
        "broker_symbols": 0,
        "reconciliations": 0,
        "matched": 0,
        "mismatched": 0,
        "alerts": 0,
        "events": 0,
        "passed": 0,
    }


def test_natural_events_second_source_60f(make_graph):
    """【position.reconciler｜用例｜正｜R-F04-201】

    自然 60f 第二源：21 份报告独立重放逐件比对；首件 verbatim
    （broker 空 → 三标的全差异，diff=qty）；末件（64.8）三标的
    退市归零与空 broker 全匹配；stats verbatim（alerts 33
    =7×3+3×2+6×1 累计、matched/mismatched 覆写）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    graph.run(60)
    delivered = _delivered(graph)
    assert len(delivered) == 21
    replay = _replay(delivered, broker_book={})
    events = _events(graph)
    assert len(events) == 21
    assert events == replay["events"]
    assert events[0] == _NATURAL60_FIRST
    assert events[-1] == _NATURAL60_LAST
    body = graph.body(BODY_ID)
    assert body.state == replay["state"]
    assert body.stats() == _NATURAL60_STATS


def test_broker_book_full_match(make_graph):
    """【position.reconciler｜用例｜正｜R-F04-201】

    broker_book 全匹配三标的（qty 4）：G4 闭环后三段演化——
    qty 4 期（7 份）matched 3 零差异零告警 → 拆股/退市漂移
    （14 条批级告警）→ 末件三标的 (0,4,−4)×3；累计 alerts 39。
    校准 g3-variants-probe-out.json full_match。
    """
    broker_book = {"000001.SZ": 4, "000858.SZ": 4, "600000.SH": 4}
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"broker_book": broker_book}))
    graph.run(60)
    delivered = _delivered(graph)
    assert len(delivered) == 21
    replay = _replay(delivered, broker_book=broker_book)
    events = _events(graph)
    assert len(events) == 21
    assert events == replay["events"]
    assert events[0] == {
        "matched": 3,
        "mismatched": 0,
        "mismatches": [],
        "as_of": 26.4,
    }
    assert events[-1] == {
        "matched": 0,
        "mismatched": 3,
        "mismatches": [
            {"symbol": "000001.SZ", "system_qty": 0, "broker_qty": 4, "diff": -4},
            {"symbol": "000858.SZ", "system_qty": 0, "broker_qty": 4, "diff": -4},
            {"symbol": "600000.SH", "system_qty": 0, "broker_qty": 4, "diff": -4},
        ],
        "as_of": 64.8,
    }
    assert graph.body(BODY_ID).stats() == {
        "broker_symbols": 3,
        "reconciliations": 21,
        "matched": 0,
        "mismatched": 3,
        "alerts": 39,
        "events": 21,
        "passed": 21,
    }
    alert_events = _alert_events(graph)
    assert len(alert_events) == 14
    assert alert_events[0] == {
        "rule": "reconcile_mismatch",
        "mismatches": 2,
        "symbols": ["000858.SZ", "600000.SH"],
        "as_of": 38.4,
    }


def test_broker_book_partial_coverage(make_graph):
    """【position.reconciler｜用例｜正｜R-F04-201】

    broker_book 部分覆盖 {000858.SZ: 2}：未覆盖的 000001.SZ/
    600000.SH 同为差异（probe12 D 节纠正：差异 3 行非 1 行）→
    首件 000858.SZ diff 2；末件（64.8）退市后仅剩 000858.SZ
    (0,2,−2) 单差异；累计 alerts 47。校准
    g3-variants-probe-out.json partial_coverage。
    """
    broker_book = {"000858.SZ": 2}
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"broker_book": broker_book}))
    graph.run(60)
    delivered = _delivered(graph)
    assert len(delivered) == 21
    replay = _replay(delivered, broker_book=broker_book)
    events = _events(graph)
    assert events == replay["events"]
    assert events[-1] == {
        "matched": 2,
        "mismatched": 1,
        "mismatches": [
            {"symbol": "000858.SZ", "system_qty": 0, "broker_qty": 2, "diff": -2}
        ],
        "as_of": 64.8,
    }
    assert graph.body(BODY_ID).stats() == {
        "broker_symbols": 1,
        "reconciliations": 21,
        "matched": 2,
        "mismatched": 1,
        "alerts": 47,
        "events": 21,
        "passed": 21,
    }


def test_broker_book_extra_symbol(make_graph):
    """【position.reconciler｜用例｜正｜R-F04-201】

    broker 多余标的 {EXTRA.SZ: 1}：首件 union 4 符号全差异
    （EXTRA 行 mine 0/theirs 1/diff −1 sorted 末位）；末件
    （64.8）三标的归零后仅剩 EXTRA 单差异；累计 alerts 54。
    校准 g3-variants-probe-out.json extra_symbol。
    """
    broker_book = {"EXTRA.SZ": 1}
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"broker_book": broker_book}))
    graph.run(60)
    delivered = _delivered(graph)
    assert len(delivered) == 21
    replay = _replay(delivered, broker_book=broker_book)
    events = _events(graph)
    assert events == replay["events"]
    assert events[-1] == {
        "matched": 3,
        "mismatched": 1,
        "mismatches": [
            {"symbol": "EXTRA.SZ", "system_qty": 0, "broker_qty": 1, "diff": -1}
        ],
        "as_of": 64.8,
    }
    assert graph.body(BODY_ID).stats() == {
        "broker_symbols": 1,
        "reconciliations": 21,
        "matched": 3,
        "mismatched": 1,
        "alerts": 54,
        "events": 21,
        "passed": 21,
    }


def test_injected_empty_snapshot(make_graph):
    """【position.reconciler｜用例｜正｜R-F04-201】

    注入空持仓快照（broker 空）：0 符号 → matched 0 零差异零告
    警，报告 {matched 0, mismatched 0, mismatches [], as_of 0.0}。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject(graph, {"positions": {}, "equity": 0.0})
    graph.run(1)
    events = _events(graph)
    assert events == [
        {"matched": 0, "mismatched": 0, "mismatches": [], "as_of": 0.0}
    ]
    assert events == _replay(_delivered(graph), broker_book={})["events"]
    state = graph.body(BODY_ID).state
    assert state["alerts"] == 0
    assert state["reconciliations"] == 1
    assert state["matched"] == 0
    assert state["mismatched"] == 0


def test_injected_vs_variant_broker(make_graph):
    """【position.reconciler｜用例｜正｜R-F04-201】

    注入系统持仓 {SYMA 3, SYMC 2} vs broker {SYMA 3, SYMB 5}：
    union 3 符号 → SYMA 匹配、SYMB (0,5,−5)、SYMC (2,0,+2)
    sorted 顺序，matched 1/mismatched 2。
    """
    broker_book = {"SYMA.SZ": 3, "SYMB.SZ": 5}
    graph = make_graph(
        dsl=dsl_variant(BODY_ID, params={"broker_book": broker_book})
    )
    _inject(
        graph,
        {
            "positions": {
                "SYMA.SZ": {"qty": 3, "avg_cost": 1.0, "last_price": 1.0, "realized": 0.0},
                "SYMC.SZ": {"qty": 2, "avg_cost": 1.0, "last_price": 1.0, "realized": 0.0},
            },
            "equity": 0.0,
        },
    )
    graph.run(1)
    events = _events(graph)
    assert events == [
        {
            "matched": 1,
            "mismatched": 2,
            "mismatches": [
                {"symbol": "SYMB.SZ", "system_qty": 0, "broker_qty": 5, "diff": -5},
                {"symbol": "SYMC.SZ", "system_qty": 2, "broker_qty": 0, "diff": 2},
            ],
            "as_of": 0.0,
        }
    ]
    assert events == _replay(_delivered(graph), broker_book=broker_book)["events"]
    assert graph.body(BODY_ID).stats() == {
        "broker_symbols": 2,
        "reconciliations": 1,
        "matched": 1,
        "mismatched": 2,
        "alerts": 2,
        "events": 1,
        "passed": 1,
    }


def test_alerts_accumulate_matched_overwrite(make_graph):
    """【position.reconciler｜用例｜正｜R-F04-201】

    覆写 vs 累计：两连注入（1 差异 → 2 差异）→ alerts 3（行数累
    计）、matched/mismatched 为末件覆写、reconciliations 2；第二
    件 as_of 1.2（时钟步进 STEP=1.2）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject(graph, {"positions": {"S1.SZ": {"qty": 1, "last_price": 1.0}}, "equity": 0.0})
    graph.run(1)
    _inject(
        graph,
        {
            "positions": {
                "S1.SZ": {"qty": 1, "last_price": 1.0},
                "S2.SZ": {"qty": 2, "last_price": 1.0},
            },
            "equity": 0.0,
        },
    )
    graph.run(1)
    events = _events(graph)
    assert events == [
        {
            "matched": 0,
            "mismatched": 1,
            "mismatches": [
                {"symbol": "S1.SZ", "system_qty": 1, "broker_qty": 0, "diff": 1}
            ],
            "as_of": 0.0,
        },
        {
            "matched": 0,
            "mismatched": 2,
            "mismatches": [
                {"symbol": "S1.SZ", "system_qty": 1, "broker_qty": 0, "diff": 1},
                {"symbol": "S2.SZ", "system_qty": 2, "broker_qty": 0, "diff": 2},
            ],
            "as_of": 1.2,
        },
    ]
    state = graph.body(BODY_ID).state
    assert state["alerts"] == 3
    assert state["mismatched"] == 2
    assert state["reconciliations"] == 2
    assert state["matched"] == 0


def test_injected_cross_kind_skipped(make_graph):
    """【position.reconciler｜用例｜反｜R-F04-201】

    跨类事件（流上 kind=position.reconcile）被 L7006 kind 守卫跳
    过：零报告零计数（probe12 I 节证实无兄弟扰）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject(graph, {"positions": {}, "equity": 0.0}, kind="position.reconcile")
    graph.run(1)
    assert _events(graph) == []
    assert graph.body(BODY_ID).stats() == {
        "broker_symbols": 0,
        "reconciliations": 0,
        "matched": 0,
        "mismatched": 0,
        "alerts": 0,
        "events": 0,
        "passed": 0,
    }


@pytest.mark.parametrize(
    ("case_id", "book"),
    [("book_string", "abc"), ("book_none", None)],
    ids=["book=string", "book=None"],
)
def test_config_broker_book_not_object(make_graph, case_id, book):
    """【position.reconciler｜配置反例｜反｜R-F04-201】

    broker_book 非 dict → ConfigError「broker_book 必须是对象:
    position.reconciler（%r）」。
    """
    with pytest.raises(
        ConfigError,
        match="broker_book 必须是对象: position\\.reconciler（%s）" % repr(book).replace("\\", "\\\\"),
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"broker_book": book}))


@pytest.mark.parametrize(
    ("case_id", "qty"),
    [("qty_float", 2.5), ("qty_negative", -1), ("qty_string", "3")],
    ids=["qty=2.5", "qty=-1", "qty='3'"],
)
def test_config_broker_qty_not_nonneg_int(make_graph, case_id, qty):
    """【position.reconciler｜配置反例｜反｜R-F04-201】

    券商数量非非负 int（float/负/字符串）→ ctor ValueError 被工
    厂包装：「账户对账 position.reconciler 配置非法: 券商对账单
    数量必须为非负整数: '000001.SZ'=%r」。
    """
    with pytest.raises(
        ConfigError,
        match="账户对账 position\\.reconciler 配置非法: 券商对账单数量必须为非负整数: '000001\\.SZ'=%s" % repr(qty).replace("\\", "\\\\"),
    ):
        make_graph(
            dsl=dsl_variant(BODY_ID, params={"broker_book": {"000001.SZ": qty}})
        )


def test_config_qty_zero_and_silent_coercions(make_graph):
    """【position.reconciler｜用例｜合｜R-F04-201】

    静默缺口（记 verdicts）：数量 0 合法（broker_symbols 1）；bool
    True 通过 isinstance(int) 检查入册；数值键 123 经工厂 str()
    强转为 "123"。
    """
    graph = make_graph(
        dsl=dsl_variant(BODY_ID, params={"broker_book": {"000001.SZ": 0}})
    )
    assert graph.body(BODY_ID).stats()["broker_symbols"] == 1
    graph = make_graph(
        dsl=dsl_variant(BODY_ID, params={"broker_book": {"000001.SZ": True}})
    )
    assert graph.body(BODY_ID).state["broker_book"] == {"000001.SZ": True}
    graph = make_graph(
        dsl=dsl_variant(BODY_ID, params={"broker_book": {123: 5}})
    )
    assert graph.body(BODY_ID).state["broker_book"] == {"123": 5}


# ---- G3（task10）：对账差异即时告警 position.reconcile.alert ----


def _alert_events(graph):
    return [
        dict(record["envelope"]["payload"])
        for record in graph.events_of_body(BODY_ID, "position.reconcile.alert")
    ]


def test_g3_alert_natural_60f(make_graph):
    """【position.reconciler｜用例｜正｜R-F04-201】

    自然 60f G3 告警：16 条批级告警事件（差异批次各 1 条，5 份
    全匹配报告零告警）；首条三标的 verbatim、末条 600000.SH 单
    差异；stats alerts 33 与告警事件行数和一致（7×3+3×2+6×1）。
    校准 g3-probe-out.json natural60。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    graph.run(60)
    alerts = _alert_events(graph)
    assert len(alerts) == 16
    assert alerts[0] == _NATURAL60_ALERT_FIRST
    assert alerts[-1] == _NATURAL60_ALERT_LAST
    assert sum(item["mismatches"] for item in alerts) == 33
    assert graph.body(BODY_ID).stats()["alerts"] == 33
    assert len(_events(graph)) == 21


def test_g3_alert_one_mismatch_injected(make_graph):
    """【position.reconciler｜用例｜正｜R-F04-201】

    G3 注入一标差异：同批恰 1 份报告 + 1 条告警（rule
    reconcile_mismatch、mismatches 1、symbols [SYMA.SZ]、as_of
    0.0）；state alerts 1、stats alerts 1。校准 g3-probe-out.json
    one_mismatch。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject(graph, {"positions": {"SYMA.SZ": {"qty": 3, "last_price": 1.0}},
                    "equity": 0.0})
    graph.run(1)
    assert _events(graph) == [
        {
            "matched": 0,
            "mismatched": 1,
            "mismatches": [
                {"symbol": "SYMA.SZ", "system_qty": 3, "broker_qty": 0, "diff": 3}
            ],
            "as_of": 0.0,
        }
    ]
    assert _alert_events(graph) == [
        {
            "rule": "reconcile_mismatch",
            "mismatches": 1,
            "symbols": ["SYMA.SZ"],
            "as_of": 0.0,
        }
    ]
    body = graph.body(BODY_ID)
    assert body.state["alerts"] == 1
    assert body.stats()["alerts"] == 1


def test_g3_alert_no_mismatch_silent(make_graph):
    """【position.reconciler｜用例｜反｜R-F04-201】

    G3 注入空持仓快照（broker 空）：报告 matched 0 零差异 → 零
    告警事件（只告警不误报）。校准 g3-probe-out.json
    no_mismatch。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject(graph, {"positions": {}, "equity": 0.0})
    graph.run(1)
    assert _alert_events(graph) == []
    assert graph.body(BODY_ID).stats()["alerts"] == 0


def test_g3_alert_two_symbols_single_event(make_graph):
    """【position.reconciler｜用例｜合｜R-F04-201】

    G3 注入两标差异：恰 1 条批级告警事件（mismatches 2、
    symbols [SYMA.SZ, SYMB.SZ] 两元列表）；subject=体 id、流
    position.reconcile.alert。校准 g3-probe-out.json two_symbols。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject(
        graph,
        {
            "positions": {
                "SYMA.SZ": {"qty": 1, "last_price": 1.0},
                "SYMB.SZ": {"qty": 2, "last_price": 1.0},
            },
            "equity": 0.0,
        },
    )
    graph.run(1)
    assert _alert_events(graph) == [
        {
            "rule": "reconcile_mismatch",
            "mismatches": 2,
            "symbols": ["SYMA.SZ", "SYMB.SZ"],
            "as_of": 0.0,
        }
    ]
    subjects = [
        record["envelope"].get("subject")
        for record in graph.events_of_body(BODY_ID, "position.reconcile.alert")
    ]
    assert subjects == [BODY_ID]
    streams = sorted(
        {
            record["stream"]
            for record in graph.trace_events(kind="position.reconcile.alert")
        }
    )
    assert streams == ["position.reconcile.alert"]


def test_determinism_replay(make_graph):
    """【position.reconciler｜用例｜正｜R-F04-201】

    复跑等价：同 DSL 同种子 60f 两遍 digest 全等。LAST。
    """
    first = replay_digest(make_graph, BUSINESS_DSL, 60, seed=7)
    second = replay_digest(make_graph, BUSINESS_DSL, 60, seed=7)
    assert first == second
