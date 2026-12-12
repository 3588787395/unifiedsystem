# -*- coding: utf-8 -*-
"""CorporateActionProcessorBody（公司行为处理 position.corporate_action）
统一体完备性测试。

R-F04-202 / F-POS-7：「F-POS-7 公司行为处理 CorporateActionProcessor
  输入：公司行为事件 + 持仓
  输出：调整后的持仓（拆股调整数量、分红增加现金）
  本层 state：待处理的公司行为
  用途：拆股后持仓数量要变，分红后现金要增加。处理错了
  持仓就错了。」

§1 真实配置
- DSL 节点（config/business_graph.py）：id=position.corporate_
  action，type=corporate_action_processor，label=公司行为处理，
  role=operator，subscribe=[data.corporate_action,
  position.snapshot]，produce=[position.adjustment]，params={}
  （工厂 L2312-2320 不读任何参数——无配置面，反例只能走运行
  时）。
- 类（bodies/business.py L7119-7219）：state 5 键 {positions,
  processed, dividends, events, passed}；快照只作持仓缓存
  （L7150-7154）；公告按 action 分派：dividend→cash_delta=
  _round(qty×cash)、split→new_qty=int(qty×ratio)/new_cost=
  _round(cost/ratio)、delisting→清零；无持仓（old_qty<=0）/
  未知 action 跳过。
- ratio 解析（任务11 工作4 修复，b10 §1.4 裁定）：ratio 显式
  解析——解析失败（如 "x"）与 ≤0（含 0）均跳过（events 照旧
  +1）；旧版 ratio=0 被 `float(payload.get("ratio", 1.0) or
  1.0)` 的 or 短路回 1.0 → 产 1:1 空转拆股调整、ratio<=0 守卫
  对 0 不可达（旧怪癖探针 b06_probe13 证实，记 verdicts；已
  修复）；调整不回写本体缓存——缓存仅由快照整替（G4 落账
  后经 book 回写闭环更新）；自然公告流
  announced/effective 两种 status 均被处理（不按 status/
  effective_index 去重）。

§2 全系统上下文
- 双输入流：data.corporate_action（流序 17）先于
  position.snapshot——同迭代公告先于快照处理（公告看到的是
  上一批缓存）；自然 26f 10 公告 0 快照全跳过；自然 60f
  28 公告＋21 快照 → 7 件调整（600519.SH 无持仓公告、首快
  照前公告全跳过；拆股/退市经 G4 环落地后按更新持仓计）。
- G4（F-POS-7）落账环：position.adjustment →
  position.corporate_action.delay1（帧批延迟 1）→
  position.adjustment.delay → position.book——调整延迟一帧
  落回持仓簿（拆股改数量成本、退市清零、分红加现金），环内
  信息延迟一帧切断（DS-CYCLE-01 同 T7）；透传沿 ForwardBody
  惯例重建信封（新 id/seq、保 meta.body），透传件 meta 仍指
  向本体——原发件与透传件按流（position.adjustment vs
  position.adjustment.delay）区分。
- 按 kind 分派（非按流）：kind=position.snapshot 的事件无论从
  哪条流到都按快照处理（L7150）。

§3 功能面
- 生命周期：分红（cash_delta 0.2=4×0.05、dividends 累计）/
  拆股（6→12、成本 20→10 对半）/退市（5→0、成本清零）；
- 跳过族：无持仓公告、qty=0 行、未知 action、ratio 负、未知
  符号（缓存缺行）——全部零产出零计数（events 仍 +1）；
- ratio 非法三态跳过（任务11 工作4 修复回归）：ratio=0（不再
  被 or 短路回 1.0 产 1:1 空转）、ratio="x" 非数值、ratio 负
  ——见 test_injected_ratio_invalid_skipped；
- 缓存不刷新：拆股调整后紧接分红仍按旧 qty（cash_delta 4.0
  而非 8.0）；
- int 截断：5×1.5→7；1×0.5→0 → new_cost 0.0；
- 缺 cash 键 → cash_delta 0.0 仍产事件；
- kind 分派合例：公告流上注入快照 kind → 缓存更新。

第二源纪律：自然 60f 以独立重放（_replay 按迭代×流序镜像
_run L7146-7210 全语义）比对 7 件原发调整与末态（G4 落账环
透传件按流区分、另断言，不混入原发比对）；注入场景逐件
verbatim；常量锚点取自 b06_probe13_out.json（真实引擎一次校
准，2026-12-10）＋任务10 G4 后重校（corp_detail 探针）。
"""
import copy

import pytest

from config.business_graph import BUSINESS_DSL
from conftest import dsl_variant, replay_digest

BODY_ID = "position.corporate_action"

_NODE = {
    "id": "position.corporate_action",
    "type": "corporate_action_processor",
    "label": "公司行为处理",
    "role": "operator",
    "subscribe": ["data.corporate_action", "position.snapshot"],
    "produce": ["position.adjustment"],
    "params": {},
}

# 自然 60f 锚点（b06_probe13_out.json 校准；任务10 G4 落账后重校）
_NATURAL60_FIRST_ADJ = {
    "action": "split",
    "old_qty": 4,
    "new_qty": 8,
    "old_cost": 88.1494,
    "new_cost": 44.0747,
    "cash_delta": 0.0,
    "as_of": 38.4,
}
_NATURAL60_LAST_ADJ = {
    "action": "delisting",
    "old_qty": 8,
    "new_qty": 0,
    "old_cost": 44.0747,
    "new_cost": 0.0,
    "cash_delta": 0.0,
    "as_of": 57.6,
}
_NATURAL60_STATS = {
    "processed": 7,
    "dividends": 0.0,
    "symbols": 3,
    "events": 49,
    "passed": 7,
}


def _r(value):
    """镜像 bodies/business.py L30 _round（round(float(v), 6)）。"""
    return round(float(value), 6)


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点 %s" % BODY_ID)


def _adjustments(graph):
    """原发调整载荷：position.adjustment 流上 meta 指向本体的记录。

    G4 落账环透传件走 position.adjustment.delay 流（新 id/seq、
    保 meta.body），不混入原发比对——另见 _landed。
    """
    return [
        dict(record["envelope"]["payload"])
        for record in graph.trace_events(
            kind="position.adjustment", stream="position.adjustment")
        if (record["envelope"].get("meta") or {}).get("body") == BODY_ID
    ]


def _landed(graph):
    """G4 落账环透传件载荷（position.adjustment.delay 流，meta 同本体）。"""
    return [
        dict(record["envelope"]["payload"])
        for record in graph.trace_events(
            kind="position.adjustment", stream="position.adjustment.delay")
        if (record["envelope"].get("meta") or {}).get("body") == BODY_ID
    ]


def _delivered(graph):
    """实际送达的公告/快照记录，按 (迭代, 流注册序, seq) 排序。"""
    order = {name: idx for idx, name in enumerate(graph.engine.bus.streams())}
    records = []
    for kind in ("data.corporate_action", "position.snapshot"):
        for record in graph.trace_events(kind=kind, status="processed"):
            if BODY_ID in (record.get("bodies") or []):
                records.append(record)
    records.sort(
        key=lambda r: (
            int(r.get("iteration") or 0),
            order[r["envelope"]["kind"]],
            int(r["envelope"]["seq"]),
        )
    )
    return records


def _inject_snapshot(graph, positions):
    return graph.submit(
        "position.snapshot",
        "Evt",
        "position.snapshot",
        "position.book",
        {"positions": positions, "equity": 0.0},
    )


def _announce(graph, symbol, payload, stream="data.corporate_action", kind="data.corporate_action"):
    return graph.submit(stream, "Evt", kind, symbol, payload)


def _replay(records):
    """独立第二源：镜像 _run（L7092-7156）全语义。"""
    state = {
        "positions": {},
        "processed": 0,
        "dividends": 0.0,
        "events": 0,
        "passed": 0,
    }
    adjustments = []
    for record in records:
        env = record["envelope"]
        if env["kind"] == "position.snapshot":
            payload = env["payload"] or {}
            state["positions"] = copy.deepcopy(payload.get("positions") or {})
            state["events"] += 1
            continue
        if env["kind"] != "data.corporate_action":
            continue
        symbol = str(env["subject"])
        payload = dict(env["payload"] or {})
        action = str(payload.get("action") or "")
        row = dict(state["positions"].get(symbol) or {})
        old_qty = int(row.get("qty", 0) or 0)
        old_cost = float(row.get("avg_cost", 0.0) or 0.0)
        if old_qty <= 0:
            state["events"] += 1
            continue
        cash_delta = 0.0
        new_qty = old_qty
        new_cost = old_cost
        if action == "dividend":
            cash_delta = _r(old_qty * float(payload.get("cash", 0.0) or 0.0))
            state["dividends"] = _r(state["dividends"] + cash_delta)
        elif action == "split":
            # 任务11 工作4 修复镜像（b10 §1.4 裁定）：ratio 显式解析——
            # 旧式 `float(payload.get("ratio", 1.0) or 1.0)` 把 0 短路回
            # 1.0 产 1:1 空转、ratio<=0 守卫对 0 不可达；现解析失败
            # （"x" 等）/≤0（含 0）均跳过（events 照旧 +1）。
            raw_ratio = payload.get("ratio", 1.0)
            try:
                ratio = float(raw_ratio)
            except (TypeError, ValueError):
                state["events"] += 1
                continue
            if ratio <= 0.0:
                state["events"] += 1
                continue
            new_qty = int(old_qty * ratio)
            new_cost = _r(old_cost / ratio) if new_qty > 0 else 0.0
        elif action == "delisting":
            new_qty = 0
            new_cost = 0.0
        else:
            state["events"] += 1
            continue
        state["processed"] += 1
        state["events"] += 1
        adjustments.append(
            {
                "action": action,
                "old_qty": old_qty,
                "new_qty": new_qty,
                "old_cost": _r(old_cost),
                "new_cost": _r(new_cost),
                "cash_delta": cash_delta,
                "as_of": _r(float(env["ts"])),
            }
        )
        state["passed"] += 1
    return {"state": state, "adjustments": adjustments}


def test_wiring(make_graph):
    """【position.corporate_action｜DSL 实例与接线｜合｜R-F04-202】

    节点/类/工厂三层接线：节点 dict 逐字段（params {} 无配置面）、
    state 5 键初值、双流订阅、stats 初值。
    """
    assert _node() == _NODE
    graph = make_graph(dsl=BUSINESS_DSL)
    body = graph.body(BODY_ID)
    assert body.id == BODY_ID
    assert body.label == "公司行为处理"
    assert body.subscribe == ["data.corporate_action", "position.snapshot"]
    assert body.produce == ["position.adjustment"]
    assert body.out_kinds == ["position.adjustment"]
    state = body.state
    assert sorted(state) == ["dividends", "events", "passed", "positions", "processed"]
    assert state["positions"] == {}
    assert state["processed"] == 0
    assert state["dividends"] == 0.0
    assert state["events"] == 0
    assert state["passed"] == 0
    assert body.stats() == {
        "processed": 0,
        "dividends": 0.0,
        "symbols": 0,
        "events": 0,
        "passed": 0,
    }
    assert BODY_ID in graph.engine.subscription_table.get("data.corporate_action", ())
    assert BODY_ID in graph.engine.subscription_table.get("position.snapshot", ())


def test_natural_inert_26f(make_graph):
    """【position.corporate_action｜用例｜正｜R-F04-202】

    自然 26f：10 公告到达但持仓缓存空 → 全跳过零调整；
    stats {events 10, processed 0, dividends 0.0, symbols 0}。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    graph.run(26)
    delivered = _delivered(graph)
    assert len(delivered) == 10
    assert all(r["envelope"]["kind"] == "data.corporate_action" for r in delivered)
    assert _adjustments(graph) == []
    assert graph.body(BODY_ID).stats() == {
        "processed": 0,
        "dividends": 0.0,
        "symbols": 0,
        "events": 10,
        "passed": 0,
    }
    assert graph.body(BODY_ID).state["positions"] == {}


def test_natural_events_second_source_60f(make_graph):
    """【position.corporate_action｜用例｜正｜R-F04-202】

    自然 60f 第二源：28 公告＋21 快照 → 7 件原发调整（600519.SH
    无持仓、首快照前公告全跳过；拆股/退市经 G4 环落地后按更新
    持仓计）；重放逐件比对；首件 split 600000.SH 4→8 成本对半
    verbatim；末件 delisting 8→0 verbatim；G4 落账环透传 6 件
    ＝原发前 6 件（末批仍在延迟缓冲）；stats verbatim（dividends
    0.0、events 49=21+28）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    graph.run(60)
    delivered = _delivered(graph)
    kinds = [r["envelope"]["kind"] for r in delivered]
    assert kinds.count("data.corporate_action") == 28
    assert kinds.count("position.snapshot") == 21
    replay = _replay(delivered)
    adjustments = _adjustments(graph)
    assert len(adjustments) == 7
    assert adjustments == replay["adjustments"]
    assert adjustments[0] == _NATURAL60_FIRST_ADJ
    assert adjustments[-1] == _NATURAL60_LAST_ADJ
    assert _landed(graph) == adjustments[:6]
    body = graph.body(BODY_ID)
    assert body.stats() == _NATURAL60_STATS
    assert body.state["processed"] == replay["state"]["processed"]
    assert body.state["dividends"] == replay["state"]["dividends"]
    assert body.state["events"] == replay["state"]["events"]
    assert body.state["positions"] == replay["state"]["positions"]


def test_injected_lifecycle(make_graph):
    """【position.corporate_action｜用例｜正｜R-F04-202】

    注入生命周期（探针 C 节 verbatim；任务11 工作4 修复后 A2 重锚）：
    分红 DIV 0.2/拆股 SPL 6→12 成本对半/退市 DEL 5→0 三件调整；
    ratio=0 拆股现跳过（旧版被 or 短路回 1.0 产 1:1 空转第四件
    调整 {old_qty 6, new_qty 6, new_cost 20.0, as_of 1.2}——已
    修复移除，b10 §1.4 裁定）；无持仓 ZERO 分红、bogus action、
    ZERO 退市、负 ratio 全跳过；stats {processed 3, dividends
    0.2, events 9=1+8, passed 3}（events 不变——跳过仍 +1）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject_snapshot(
        graph,
        {
            "DIV.SZ": {"qty": 4, "avg_cost": 10.0, "last_price": 10.0, "realized": 0.0},
            "SPL.SZ": {"qty": 6, "avg_cost": 20.0, "last_price": 20.0, "realized": 0.0},
            "DEL.SZ": {"qty": 5, "avg_cost": 30.0, "last_price": 30.0, "realized": 0.0},
            "ZERO.SZ": {"qty": 0, "avg_cost": 0.0, "last_price": 0.0, "realized": 0.0},
        },
    )
    graph.run(1)
    for symbol, payload in (
        ("DIV.SZ", {"action": "dividend", "cash": 0.05}),
        ("SPL.SZ", {"action": "split", "ratio": 2.0}),
        ("DEL.SZ", {"action": "delisting"}),
        ("ZERO.SZ", {"action": "dividend", "cash": 1.0}),
        ("SPL.SZ", {"action": "split", "ratio": 0}),
        ("SPL.SZ", {"action": "split", "ratio": -2.0}),
        ("DIV.SZ", {"action": "bogus"}),
        ("ZERO.SZ", {"action": "delisting"}),
    ):
        _announce(graph, symbol, payload)
    graph.run(1)
    adjustments = _adjustments(graph)
    assert adjustments == [
        {
            "action": "dividend",
            "old_qty": 4,
            "new_qty": 4,
            "old_cost": 10.0,
            "new_cost": 10.0,
            "cash_delta": 0.2,
            "as_of": 1.2,
        },
        {
            "action": "split",
            "old_qty": 6,
            "new_qty": 12,
            "old_cost": 20.0,
            "new_cost": 10.0,
            "cash_delta": 0.0,
            "as_of": 1.2,
        },
        {
            "action": "delisting",
            "old_qty": 5,
            "new_qty": 0,
            "old_cost": 30.0,
            "new_cost": 0.0,
            "cash_delta": 0.0,
            "as_of": 1.2,
        },
    ]
    # A2 重锚（任务11 工作4，b10 §1.4 裁定）：旧断言第四件 ratio=0
    # 1:1 空转拆股调整 {old_qty 6, new_qty 6, old_cost 20.0,
    # new_cost 20.0, cash_delta 0.0, as_of 1.2}——或短路怪癖已修，
    # ratio=0 现走跳过分支，仅前三件。
    assert adjustments == _replay(_delivered(graph))["adjustments"]
    assert graph.body(BODY_ID).stats() == {
        "processed": 3,  # A2 旧值 4（ratio=0 空转曾计入）
        "dividends": 0.2,
        "symbols": 4,
        "events": 9,
        "passed": 3,  # A2 旧值 4（同 processed）
    }


def test_injected_ratio_invalid_skipped(make_graph):
    """【position.corporate_action｜用例｜反｜R-F04-202】ratio 非法
    三态跳过（任务11 工作4 修复回归，b10 §1.4 裁定）：ratio=0 →
    跳过；ratio="x" 非数值 → 跳过；ratio=-2.0 负值 → 跳过（行为
    不变）；正常 ratio=2.0 → 6→12 成本对半（修复不伤正常路径）。

    A2 重锚：本用例原名 test_injected_ratio_zero_fallback，旧期望
    ratio=0 被 `float(... or 1.0)` 短路回 1.0 产 1:1 空转拆股调整
    {old_qty 6, new_qty 6, old_cost 20.0, new_cost 20.0,
    cash_delta 0.0, as_of 1.2}、stats {processed 1, dividends
    0.0, symbols 1, events 3, passed 1}（对照 ratio=-2.0 跳过）
    ——或短路怪癖记 verdicts 后裁定修复，现 0 与非数值均跳过。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject_snapshot(
        graph,
        {"SPL.SZ": {"qty": 6, "avg_cost": 20.0, "last_price": 20.0, "realized": 0.0}},
    )
    graph.run(1)
    _announce(graph, "SPL.SZ", {"action": "split", "ratio": 0})
    graph.run(1)
    # A2 旧断言：此处曾期望 1 件 1:1 空转调整——修复后零产出
    assert _adjustments(graph) == []
    _announce(graph, "SPL.SZ", {"action": "split", "ratio": "x"})
    graph.run(1)
    assert _adjustments(graph) == []
    _announce(graph, "SPL.SZ", {"action": "split", "ratio": -2.0})
    graph.run(1)
    assert _adjustments(graph) == []
    assert _adjustments(graph) == _replay(_delivered(graph))["adjustments"]
    assert graph.body(BODY_ID).stats() == {
        "processed": 0,
        "dividends": 0.0,
        "symbols": 1,
        "events": 4,  # 快照 1＋三跳过各 1（跳过仍计 events）
        "passed": 0,
    }
    # 正常路径回归：ratio=2.0 → 6→12、成本对半
    _announce(graph, "SPL.SZ", {"action": "split", "ratio": 2.0})
    graph.run(1)
    assert _adjustments(graph) == [
        {
            "action": "split",
            "old_qty": 6,
            "new_qty": 12,
            "old_cost": 20.0,
            "new_cost": 10.0,
            "cash_delta": 0.0,
            "as_of": 4.8,
        }
    ]
    assert graph.body(BODY_ID).stats() == {
        "processed": 1,
        "dividends": 0.0,
        "symbols": 1,
        "events": 5,
        "passed": 1,
    }


def test_injected_cache_stale_after_adjustment(make_graph):
    """【position.corporate_action｜用例｜正｜R-F04-202】

    缓存不刷新怪癖（探针 D 节 verbatim）：拆股 2.0 调整 4→8 后
    缓存仍是旧 qty 4 → 紧接分红按旧 qty 计 cash_delta 4.0（非
    8.0）——调整不回写缓存，记 verdicts。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject_snapshot(
        graph,
        {"SP2.SZ": {"qty": 4, "avg_cost": 20.0, "last_price": 20.0, "realized": 0.0}},
    )
    graph.run(1)
    _announce(graph, "SP2.SZ", {"action": "split", "ratio": 2.0})
    graph.run(1)
    _announce(graph, "SP2.SZ", {"action": "dividend", "cash": 1.0})
    graph.run(1)
    assert _adjustments(graph) == [
        {
            "action": "split",
            "old_qty": 4,
            "new_qty": 8,
            "old_cost": 20.0,
            "new_cost": 10.0,
            "cash_delta": 0.0,
            "as_of": 1.2,
        },
        {
            "action": "dividend",
            "old_qty": 4,
            "new_qty": 4,
            "old_cost": 20.0,
            "new_cost": 20.0,
            "cash_delta": 4.0,
            "as_of": 2.4,
        },
    ]
    assert graph.body(BODY_ID).stats() == {
        "processed": 2,
        "dividends": 4.0,
        "symbols": 1,
        "events": 3,
        "passed": 2,
    }


def test_injected_split_truncation(make_graph):
    """【position.corporate_action｜用例｜正｜R-F04-202】

    int 截断（探针 E 节 verbatim）：5×1.5=7.5 → new_qty 7；
    1×0.5=0.5 → new_qty 0 → new_cost 0.0（新量归零成本清零）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject_snapshot(
        graph,
        {
            "FR.SZ": {"qty": 5, "avg_cost": 15.0, "last_price": 15.0, "realized": 0.0},
            "ZR.SZ": {"qty": 1, "avg_cost": 20.0, "last_price": 20.0, "realized": 0.0},
        },
    )
    graph.run(1)
    _announce(graph, "FR.SZ", {"action": "split", "ratio": 1.5})
    _announce(graph, "ZR.SZ", {"action": "split", "ratio": 0.5})
    graph.run(1)
    assert _adjustments(graph) == [
        {
            "action": "split",
            "old_qty": 5,
            "new_qty": 7,
            "old_cost": 15.0,
            "new_cost": 10.0,
            "cash_delta": 0.0,
            "as_of": 1.2,
        },
        {
            "action": "split",
            "old_qty": 1,
            "new_qty": 0,
            "old_cost": 20.0,
            "new_cost": 0.0,
            "cash_delta": 0.0,
            "as_of": 1.2,
        },
    ]


def test_injected_dividend_missing_cash(make_graph):
    """【position.corporate_action｜用例｜反｜R-F04-202】

    分红缺 cash 键 → cash 0.0 → cash_delta 0.0 仍产事件
    （dividends 累计 0.0）——探针 F 节 verbatim。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject_snapshot(
        graph,
        {"NC.SZ": {"qty": 3, "avg_cost": 5.0, "last_price": 5.0, "realized": 0.0}},
    )
    graph.run(1)
    _announce(graph, "NC.SZ", {"action": "dividend"})
    graph.run(1)
    assert _adjustments(graph) == [
        {
            "action": "dividend",
            "old_qty": 3,
            "new_qty": 3,
            "old_cost": 5.0,
            "new_cost": 5.0,
            "cash_delta": 0.0,
            "as_of": 1.2,
        }
    ]
    assert graph.body(BODY_ID).stats() == {
        "processed": 1,
        "dividends": 0.0,
        "symbols": 1,
        "events": 2,
        "passed": 1,
    }


def test_injected_unknown_symbol_skipped(make_graph):
    """【position.corporate_action｜用例｜反｜R-F04-202】

    未知符号公告（缓存缺行）→ old_qty 0 跳过：零调整零计数
    （events 2=快照+公告）——探针 G 节 verbatim。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject_snapshot(
        graph,
        {"OWN.SZ": {"qty": 2, "avg_cost": 5.0, "last_price": 5.0, "realized": 0.0}},
    )
    graph.run(1)
    _announce(graph, "GHOST.SZ", {"action": "dividend", "cash": 9.0})
    graph.run(1)
    assert _adjustments(graph) == []
    assert graph.body(BODY_ID).stats() == {
        "processed": 0,
        "dividends": 0.0,
        "symbols": 1,
        "events": 2,
        "passed": 0,
    }


def test_injected_dispatch_by_kind(make_graph):
    """【position.corporate_action｜用例｜合｜R-F04-202】

    按 kind 分派（非按流）：data.corporate_action 流上注入
    kind=position.snapshot 事件 → L7096 命中快照分支 → 缓存更
    新（symbols 1、positions verbatim）——探针 H 节 verbatim。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    graph.submit(
        "data.corporate_action",
        "Evt",
        "position.snapshot",
        "position.book",
        {
            "positions": {
                "KS.SZ": {"qty": 2, "avg_cost": 3.0, "last_price": 3.0, "realized": 0.0}
            },
            "equity": 0.0,
        },
    )
    graph.run(1)
    body = graph.body(BODY_ID)
    assert body.stats() == {
        "processed": 0,
        "dividends": 0.0,
        "symbols": 1,
        "events": 1,
        "passed": 0,
    }
    assert body.state["positions"] == {
        "KS.SZ": {"qty": 2, "avg_cost": 3.0, "last_price": 3.0, "realized": 0.0}
    }


def test_adjustment_stream_landing_wiring(make_graph):
    """【position.corporate_action｜用例｜合｜R-F04-202】

    G4（F-POS-7）落账环接线：position.adjustment 流订阅者＝
    [position.corporate_action.delay1]（帧批延迟 1）→
    position.adjustment.delay 流订阅者＝[position.book]——拆股/
    退市调整延迟一帧落回持仓簿，环内信息延迟一帧切断
    （DS-CYCLE-01 同 T7）；透传沿 ForwardBody 惯例重建信封
    （新 id/seq、保业务六字段含 meta.body）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    assert graph.engine.subscription_table.get("position.adjustment") == [
        "position.corporate_action.delay1"
    ]
    assert graph.engine.subscription_table.get("position.adjustment.delay") == [
        "position.book"
    ]
    assert graph.body(BODY_ID).out_kinds == ["position.adjustment"]


def test_determinism_replay(make_graph):
    """【position.corporate_action｜用例｜正｜R-F04-202】

    复跑等价：同 DSL 同种子 60f 两遍 digest 全等。LAST。
    """
    first = replay_digest(make_graph, BUSINESS_DSL, 60, seed=7)
    second = replay_digest(make_graph, BUSINESS_DSL, 60, seed=7)
    assert first == second
