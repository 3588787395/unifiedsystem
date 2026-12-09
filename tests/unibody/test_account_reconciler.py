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
  subscribe=[position.snapshot]，produce=[position.reconcile]，
  params={broker_book: {}}。
- 工厂（config/graph.py _factory_account_reconciler L2293-2309）：
  broker_book=params.get("broker_book", {})——非 dict →
  ConfigError「broker_book 必须是对象: %s（%r）」；键 str() 强转
  （数值键 123→"123" 静默）；ctor ValueError（数量非非负 int）→
  ConfigError「账户对账 %s 配置非法: %s」。bool 数量通过
  isinstance(int) 检查（True 入册）——静默缺口记 verdicts。
- 类（bodies/business.py L6967-7062）：broker_book 每标的数量必须
  非负 int（L6980-6981）→「券商对账单数量必须为非负整数: %r=%r」；
  state 7 键 {broker_book, matched, mismatched, alerts,
  reconciliations, events, passed}；kind 守卫（L7006）。

§2 全系统上下文
- 唯一输入流 position.snapshot：自然 26f 全零；自然 60f 17 件快
  照 → 17 份对账报告（投递迭代 30..60）。
- 比对语义：symbols=sorted(系统持仓 ∪ broker_book)；逐标的
  diff=mine−theirs ≠ 0 即差异行；matched=symbols−差异。覆盖语义
  要点：broker_book 只覆盖部分标的时，未覆盖的系统持仓同样是差
  异（probe12 D 节：{000858.SZ:2} → 差异 3 行而非 1 行）。
- 覆写 vs 累计：matched/mismatched 每件快照覆写（当前对账结
  果）；alerts 按差异行数累计（告警流水）；reconciliations/
  events/passed 每件快照 +1。
- 注入快照同时到达 margin/corporate_action 等 9 订阅体——数值
  载荷安全；跨类 kind 注入被守卫跳过（probe12 I 节）。

§3 功能面
- 全匹配（broker 三标的=系统）→ matched 3 零告警；
- 部分覆盖（{000858.SZ: 2}）→ 差异 3 行（000001.SZ/600000.SH
  未覆盖各 diff 4、000858.SZ diff 2）、alerts 51=17×3；
- broker 多余标的（EXTRA.SZ）→ 第 4 差异行 (0,1,−1) sorted 末
  位、alerts 68=17×4；
- 空快照空 broker → 0 符号 matched 0 零差异；
- 覆写 vs 累计（1 差异→2 差异两连注入：alerts 3、末件
  mismatched 2）；
- qty 0 合法；bool/数值键静默强转。

第二源纪律：自然 60f 以独立重放（_replay 镜像 _run L7001-7051
全语义）比对 17 份报告与末态；变体同批投递记录重放；常量锚点取
自 b06_probe12_out.json（真实引擎一次校准，2026-12-10）。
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
    "produce": ["position.reconcile"],
    "params": {"broker_book": {}},
}

# 自然 60f 锚点（b06_probe12_out.json，真实引擎校准）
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
_NATURAL60_STATS = {
    "broker_symbols": 0,
    "reconciliations": 17,
    "matched": 0,
    "mismatched": 3,
    "alerts": 51,
    "events": 17,
    "passed": 17,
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
    """独立第二源：镜像 _run（L7001-7051）逐件重算。"""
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

    节点/类/工厂三层接线：节点 dict 逐字段、state 7 键初值、
    broker_book 空、stats 初值。
    """
    assert _node() == _NODE
    graph = make_graph(dsl=BUSINESS_DSL)
    body = graph.body(BODY_ID)
    assert body.id == BODY_ID
    assert body.label == "账户对账"
    assert body.subscribe == ["position.snapshot"]
    assert body.produce == ["position.reconcile"]
    assert body.out_kinds == ["position.reconcile"]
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

    自然 60f 第二源：17 份报告独立重放逐件比对；首件 verbatim
    （broker 空 → 三标的全差异，diff=qty）；末件 as_of 64.8；
    stats verbatim（alerts 51=17×3 累计、matched/mismatched 覆写）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    graph.run(60)
    delivered = _delivered(graph)
    assert len(delivered) == 17
    replay = _replay(delivered, broker_book={})
    events = _events(graph)
    assert len(events) == 17
    assert events == replay["events"]
    assert events[0] == _NATURAL60_FIRST
    assert events[-1]["as_of"] == 64.8
    body = graph.body(BODY_ID)
    assert body.state == replay["state"]
    assert body.stats() == _NATURAL60_STATS


def test_broker_book_full_match(make_graph):
    """【position.reconciler｜用例｜正｜R-F04-201】

    broker_book 全匹配三标的（qty 4）：17 份报告全 matched 3 零
    差异零告警。
    """
    broker_book = {"000001.SZ": 4, "000858.SZ": 4, "600000.SH": 4}
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"broker_book": broker_book}))
    graph.run(60)
    delivered = _delivered(graph)
    assert len(delivered) == 17
    replay = _replay(delivered, broker_book=broker_book)
    events = _events(graph)
    assert len(events) == 17
    assert events == replay["events"]
    assert events[-1] == {
        "matched": 3,
        "mismatched": 0,
        "mismatches": [],
        "as_of": 64.8,
    }
    assert graph.body(BODY_ID).stats() == {
        "broker_symbols": 3,
        "reconciliations": 17,
        "matched": 3,
        "mismatched": 0,
        "alerts": 0,
        "events": 17,
        "passed": 17,
    }


def test_broker_book_partial_coverage(make_graph):
    """【position.reconciler｜用例｜正｜R-F04-201】

    broker_book 部分覆盖 {000858.SZ: 2}：未覆盖的 000001.SZ/
    600000.SH 同为差异（probe12 D 节纠正：差异 3 行非 1 行）→
    alerts 51=17×3；000858.SZ diff 2。
    """
    broker_book = {"000858.SZ": 2}
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"broker_book": broker_book}))
    graph.run(60)
    delivered = _delivered(graph)
    assert len(delivered) == 17
    replay = _replay(delivered, broker_book=broker_book)
    events = _events(graph)
    assert events == replay["events"]
    assert events[-1] == {
        "matched": 0,
        "mismatched": 3,
        "mismatches": [
            {"symbol": "000001.SZ", "system_qty": 4, "broker_qty": 0, "diff": 4},
            {"symbol": "000858.SZ", "system_qty": 4, "broker_qty": 2, "diff": 2},
            {"symbol": "600000.SH", "system_qty": 4, "broker_qty": 0, "diff": 4},
        ],
        "as_of": 64.8,
    }
    assert graph.body(BODY_ID).stats() == {
        "broker_symbols": 1,
        "reconciliations": 17,
        "matched": 0,
        "mismatched": 3,
        "alerts": 51,
        "events": 17,
        "passed": 17,
    }


def test_broker_book_extra_symbol(make_graph):
    """【position.reconciler｜用例｜正｜R-F04-201】

    broker 多余标的 {EXTRA.SZ: 1}：union 4 符号全差异（EXTRA 行
    mine 0/theirs 1/diff −1 sorted 末位）→ alerts 68=17×4。
    """
    broker_book = {"EXTRA.SZ": 1}
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"broker_book": broker_book}))
    graph.run(60)
    delivered = _delivered(graph)
    assert len(delivered) == 17
    replay = _replay(delivered, broker_book=broker_book)
    events = _events(graph)
    assert events == replay["events"]
    assert events[-1] == {
        "matched": 0,
        "mismatched": 4,
        "mismatches": [
            {"symbol": "000001.SZ", "system_qty": 4, "broker_qty": 0, "diff": 4},
            {"symbol": "000858.SZ", "system_qty": 4, "broker_qty": 0, "diff": 4},
            {"symbol": "600000.SH", "system_qty": 4, "broker_qty": 0, "diff": 4},
            {"symbol": "EXTRA.SZ", "system_qty": 0, "broker_qty": 1, "diff": -1},
        ],
        "as_of": 64.8,
    }
    assert graph.body(BODY_ID).stats() == {
        "broker_symbols": 1,
        "reconciliations": 17,
        "matched": 0,
        "mismatched": 4,
        "alerts": 68,
        "events": 17,
        "passed": 17,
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


def test_determinism_replay(make_graph):
    """【position.reconciler｜用例｜正｜R-F04-201】

    复跑等价：同 DSL 同种子 60f 两遍 digest 全等。LAST。
    """
    first = replay_digest(make_graph, BUSINESS_DSL, 60, seed=7)
    second = replay_digest(make_graph, BUSINESS_DSL, 60, seed=7)
    assert first == second
