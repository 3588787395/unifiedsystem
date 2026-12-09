# -*- coding: utf-8 -*-
"""MultiAccountManagerBody（多账户管理 position.multi_account）统一
体完备性测试。

R-F04-204 / F-POS-9：「F-POS-9 多账户管理 MultiAccountManager
  输入：多个账户的持仓和资金
  输出：汇总视图 + 分账户视图
  本层 state：各账户状态
  用途：管理多个券商账户。汇总看总敞口，分账户看各自约束。」

§1 真实配置
- DSL 节点（config/business_graph.py）：id=position.multi_
  account，type=multi_account_manager，label=多账户管理，
  role=operator，subscribe=[position.snapshot]，
  produce=[position.account_view]，params={account_map: {},
  default_account: "main"}。
- 工厂（config/graph.py _factory_multi_account_manager
  L2323-2343）：account_map 非 dict → ConfigError「account_map
  必须是对象: %s（%r）」；default_account 经 str() 后为空 →
  ConfigError「default_account 不能为空: %s」；键值均 str() 强
  转（数值键/None 目标静默入册——记 verdicts）；映射目标空 →
  ctor ValueError「账户映射目标不能为空: %r=%r」被包装为
  「多账户管理 %s 配置非法: %s」。
- 类（bodies/business.py L7168-7255）：state 7 键 {account_map,
  default_account, per_account, total_exposure, views, events,
  passed}；快照聚合：逐 sorted 标的 account=映射 or 默认，
  exposure=abs(int(qty))×last_price，分账户桶 {symbols,
  gross_exposure}（qty=0 行仍计 symbols 敞口 0——怪癖记
  verdicts）；kind 守卫（L7211）。

§2 全系统上下文
- 唯一输入流 position.snapshot：自然 26f 全零；自然 60f 17 件
  快照 → 17 份账户视图（首视图 main 总敞口 1060.575544、末视
  图 556.628112）。
- 账户视图为咨询流：position.account_view 无任何消费者（探针
  A 节 subscription_table 空）——汇总/分账户视图不回写持仓簿。
- 注入快照同时到达 margin/reconciler 等 9 订阅体——数值载荷
  安全；跨类 kind 注入被守卫跳过（探针 E 节）。

§3 功能面
- 自然聚合：单 main 账户 3 标的；
- account_map 路由：{000001.SZ: acc_a, 000858.SZ: acc_b} →
  3 账户（600000.SH 入默认 main），末视图逐账户 verbatim；
- 注入路由：A.SZ→acc_x qty2×10=20.0；B.SZ qty3×5 默认
  main；C.SZ qty0×7 计 symbols 敞口 0 → {acc_x {1, 20.0},
  main {2, 15.0}} total 35.0；
- 负持仓 abs：qty −2×10 → 敞口 20.0；
- 默认账户变体 "reserve"；
- 配置反例：account_map 非对象/默认账户空/映射目标空；
- 静默强转：default_account None→"None"、123→"123"；
  account_map {123: 456}→{"123": "456"}、{S.SZ: None}→目标
  "None"。

第二源纪律：自然 60f 以独立重放（_replay 镜像 _run L7205-7246
全语义）比对 17 份视图与末态；变体同批投递记录重放；常量锚点
取自 b06_probe14_out.json（真实引擎一次校准，2026-12-10）。
"""
import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "position.multi_account"

_NODE = {
    "id": "position.multi_account",
    "type": "multi_account_manager",
    "label": "多账户管理",
    "role": "operator",
    "subscribe": ["position.snapshot"],
    "produce": ["position.account_view"],
    "params": {"account_map": {}, "default_account": "main"},
}

# 自然 60f 锚点（b06_probe14_out.json，真实引擎校准）
_NATURAL60_FIRST = {
    "per_account": {"main": {"symbols": 3, "gross_exposure": 1060.575544}},
    "accounts": 1,
    "total_exposure": 1060.575544,
    "as_of": 26.4,
}
_NATURAL60_LAST = {
    "per_account": {"main": {"symbols": 3, "gross_exposure": 556.628112}},
    "accounts": 1,
    "total_exposure": 556.628112,
    "as_of": 64.8,
}
_NATURAL60_STATS = {
    "accounts": 1,
    "total_exposure": 556.628112,
    "views": 17,
    "events": 17,
    "passed": 17,
}
_ROUTE60_LAST = {
    "per_account": {
        "acc_a": {"symbols": 1, "gross_exposure": 378.50162},
        "acc_b": {"symbols": 1, "gross_exposure": 76.509824},
        "main": {"symbols": 1, "gross_exposure": 101.616668},
    },
    "accounts": 3,
    "total_exposure": 556.628112,
    "as_of": 64.8,
}


def _r(value):
    """镜像 bodies/business.py L30 _round（round(float(v), 6)）。"""
    return round(float(value), 6)


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点 %s" % BODY_ID)


def _views(graph):
    return [
        dict(record["envelope"]["payload"])
        for record in graph.events_of_body(BODY_ID, "position.account_view")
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


def _replay(records, account_map=None, default_account="main"):
    """独立第二源：镜像 _run（L7205-7246）逐件重算。"""
    mapping = dict(account_map or {})
    state = {
        "account_map": dict(mapping),
        "default_account": default_account,
        "per_account": {},
        "total_exposure": 0.0,
        "views": 0,
        "events": 0,
        "passed": 0,
    }
    views = []
    for record in records:
        payload = record["envelope"]["payload"] or {}
        positions = dict(payload.get("positions") or {})
        per_account = {}
        total_exposure = 0.0
        for symbol in sorted(positions):
            row = dict(positions[symbol])
            account = str(mapping.get(symbol) or default_account)
            exposure = abs(int(row.get("qty", 0) or 0)) * float(
                row.get("last_price", 0.0) or 0.0
            )
            bucket = dict(per_account.get(account) or {"symbols": 0, "gross_exposure": 0.0})
            bucket["symbols"] = int(bucket["symbols"]) + 1
            bucket["gross_exposure"] = _r(float(bucket["gross_exposure"]) + exposure)
            per_account[account] = bucket
            total_exposure += exposure
        state["per_account"] = per_account
        state["total_exposure"] = _r(total_exposure)
        state["views"] += 1
        state["events"] += 1
        views.append(
            {
                "per_account": per_account,
                "accounts": len(per_account),
                "total_exposure": _r(total_exposure),
                "as_of": _r(float(record["envelope"]["ts"])),
            }
        )
        state["passed"] += 1
    return {"state": state, "views": views}


def test_wiring(make_graph):
    """【position.multi_account｜DSL 实例与接线｜合｜R-F04-204】

    节点/类/工厂三层接线：节点 dict 逐字段、state 7 键初值、
    account_map/default_account 属性、stats 初值。
    """
    assert _node() == _NODE
    graph = make_graph(dsl=BUSINESS_DSL)
    body = graph.body(BODY_ID)
    assert body.id == BODY_ID
    assert body.label == "多账户管理"
    assert body.subscribe == ["position.snapshot"]
    assert body.produce == ["position.account_view"]
    assert body.out_kinds == ["position.account_view"]
    assert body.account_map == {}
    assert body.default_account == "main"
    state = body.state
    assert sorted(state) == [
        "account_map",
        "default_account",
        "events",
        "passed",
        "per_account",
        "total_exposure",
        "views",
    ]
    assert state["account_map"] == {}
    assert state["default_account"] == "main"
    assert state["per_account"] == {}
    assert state["total_exposure"] == 0.0
    assert state["views"] == 0
    assert state["events"] == 0
    assert state["passed"] == 0
    assert body.stats() == {
        "accounts": 0,
        "total_exposure": 0.0,
        "views": 0,
        "events": 0,
        "passed": 0,
    }
    assert BODY_ID in graph.engine.subscription_table.get("position.snapshot", ())


def test_natural_inert_26f(make_graph):
    """【position.multi_account｜用例｜正｜R-F04-204】

    自然 26f：账本惰性 → 零快照到达 → 零视图全零。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    graph.run(26)
    assert _delivered(graph) == []
    assert _views(graph) == []
    assert graph.body(BODY_ID).stats() == {
        "accounts": 0,
        "total_exposure": 0.0,
        "views": 0,
        "events": 0,
        "passed": 0,
    }


def test_natural_events_second_source_60f(make_graph):
    """【position.multi_account｜用例｜正｜R-F04-204】

    自然 60f 第二源：17 份视图独立重放逐件比对；首视图 verbatim
    （main 单账户 3 标的总敞口 1060.575544）；末视图 verbatim
    （556.628112）；stats verbatim。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    graph.run(60)
    delivered = _delivered(graph)
    assert len(delivered) == 17
    replay = _replay(delivered)
    views = _views(graph)
    assert len(views) == 17
    assert views == replay["views"]
    assert views[0] == _NATURAL60_FIRST
    assert views[-1] == _NATURAL60_LAST
    body = graph.body(BODY_ID)
    assert body.state == replay["state"]
    assert body.stats() == _NATURAL60_STATS


def test_account_map_routing_60f(make_graph):
    """【position.multi_account｜用例｜正｜R-F04-204】

    account_map 路由（探针 B 节）：{000001.SZ: acc_a, 000858.SZ:
    acc_b} → 3 账户，600000.SH 入默认 main；末视图逐账户
    verbatim（acc_a 378.50162 / acc_b 76.509824 / main
    101.616668，合计=总敞口 556.628112）；重放逐件比对。
    """
    account_map = {"000001.SZ": "acc_a", "000858.SZ": "acc_b"}
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"account_map": account_map}))
    graph.run(60)
    delivered = _delivered(graph)
    assert len(delivered) == 17
    replay = _replay(delivered, account_map=account_map)
    views = _views(graph)
    assert len(views) == 17
    assert views == replay["views"]
    assert views[-1] == _ROUTE60_LAST
    assert views[-1]["accounts"] == 3
    assert graph.body(BODY_ID).stats() == {
        "accounts": 3,
        "total_exposure": 556.628112,
        "views": 17,
        "events": 17,
        "passed": 17,
    }


def test_injected_route_and_zero_qty(make_graph):
    """【position.multi_account｜用例｜正｜R-F04-204】

    注入路由（探针 C 节 verbatim）：A.SZ→acc_x qty2×10=20.0；
    B.SZ qty3×5 入默认 main 15.0；C.SZ qty0×7 仍计 main
    symbols（敞口 0——qty=0 行怪癖记 verdicts）→ {acc_x {1,
    20.0}, main {2, 15.0}} accounts 2 total 35.0。
    """
    graph = make_graph(
        dsl=dsl_variant(BODY_ID, params={"account_map": {"A.SZ": "acc_x"}})
    )
    _inject(
        graph,
        {
            "positions": {
                "A.SZ": {"qty": 2, "avg_cost": 10.0, "last_price": 10.0, "realized": 0.0},
                "B.SZ": {"qty": 3, "avg_cost": 5.0, "last_price": 5.0, "realized": 0.0},
                "C.SZ": {"qty": 0, "avg_cost": 7.0, "last_price": 7.0, "realized": 0.0},
            },
            "equity": 0.0,
        },
    )
    graph.run(1)
    views = _views(graph)
    assert views == [
        {
            "per_account": {
                "acc_x": {"symbols": 1, "gross_exposure": 20.0},
                "main": {"symbols": 2, "gross_exposure": 15.0},
            },
            "accounts": 2,
            "total_exposure": 35.0,
            "as_of": 0.0,
        }
    ]
    assert views == _replay(
        _delivered(graph), account_map={"A.SZ": "acc_x"}
    )["views"]
    assert graph.body(BODY_ID).stats() == {
        "accounts": 2,
        "total_exposure": 35.0,
        "views": 1,
        "events": 1,
        "passed": 1,
    }


def test_injected_negative_qty_abs(make_graph):
    """【position.multi_account｜用例｜正｜R-F04-204】

    负持仓 abs（探针 D 节 verbatim）：qty −2×10 → 敞口 20.0
    （空头按绝对量计入总敞口）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject(
        graph,
        {
            "positions": {
                "NEG.SZ": {"qty": -2, "avg_cost": 10.0, "last_price": 10.0, "realized": 0.0}
            },
            "equity": 0.0,
        },
    )
    graph.run(1)
    assert _views(graph) == [
        {
            "per_account": {"main": {"symbols": 1, "gross_exposure": 20.0}},
            "accounts": 1,
            "total_exposure": 20.0,
            "as_of": 0.0,
        }
    ]


def test_injected_default_reserve(make_graph):
    """【position.multi_account｜用例｜正｜R-F04-204】

    默认账户变体（探针 H 节 verbatim）：default_account "reserve"
    → 未映射标的入 reserve。
    """
    graph = make_graph(
        dsl=dsl_variant(BODY_ID, params={"default_account": "reserve"})
    )
    _inject(
        graph,
        {
            "positions": {
                "D.SZ": {"qty": 1, "avg_cost": 4.0, "last_price": 4.0, "realized": 0.0}
            },
            "equity": 0.0,
        },
    )
    graph.run(1)
    assert _views(graph) == [
        {
            "per_account": {"reserve": {"symbols": 1, "gross_exposure": 4.0}},
            "accounts": 1,
            "total_exposure": 4.0,
            "as_of": 0.0,
        }
    ]


def test_injected_cross_kind_skipped(make_graph):
    """【position.multi_account｜用例｜反｜R-F04-204】

    跨类事件（流上 kind=position.account_view）被 L7211 kind 守卫
    跳过：零视图零计数（探针 E 节）。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    _inject(graph, {"positions": {}, "equity": 0.0}, kind="position.account_view")
    graph.run(1)
    assert _views(graph) == []
    assert graph.body(BODY_ID).stats() == {
        "accounts": 0,
        "total_exposure": 0.0,
        "views": 0,
        "events": 0,
        "passed": 0,
    }


def test_account_view_stream_no_consumers(make_graph):
    """【position.multi_account｜用例｜合｜R-F04-204】

    position.account_view 流已注册但订阅者为空列表（探针 A 节）：
    汇总/分账户视图为咨询流，不回写持仓簿。
    """
    graph = make_graph(dsl=BUSINESS_DSL)
    assert graph.engine.subscription_table.get("position.account_view") == []
    assert graph.body(BODY_ID).out_kinds == ["position.account_view"]


@pytest.mark.parametrize(
    ("case_id", "account_map"),
    [("map_string", "abc"), ("map_none", None)],
    ids=["map=string", "map=None"],
)
def test_config_account_map_not_object(make_graph, case_id, account_map):
    """【position.multi_account｜配置反例｜反｜R-F04-204】

    account_map 非 dict → ConfigError「account_map 必须是对象:
    position.multi_account（%r）」。
    """
    with pytest.raises(
        ConfigError,
        match="account_map 必须是对象: position\\.multi_account（%s）" % repr(account_map).replace("\\", "\\\\"),
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"account_map": account_map}))


def test_config_default_account_empty(make_graph):
    """【position.multi_account｜配置反例｜反｜R-F04-204】

    default_account 空串 → ConfigError「default_account 不能为空:
    position.multi_account」。
    """
    with pytest.raises(
        ConfigError,
        match="default_account 不能为空: position\\.multi_account",
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"default_account": ""}))


def test_config_mapping_target_empty(make_graph):
    """【position.multi_account｜配置反例｜反｜R-F04-204】

    映射目标空串（工厂 str 化后 ctor 拒绝）→ 「多账户管理
    position.multi_account 配置非法: 账户映射目标不能为空:
    'S.SZ'=''」。
    """
    with pytest.raises(
        ConfigError,
        match="多账户管理 position\\.multi_account 配置非法: 账户映射目标不能为空: 'S\\.SZ'=''",
    ):
        make_graph(
            dsl=dsl_variant(BODY_ID, params={"account_map": {"S.SZ": ""}})
        )


def test_config_silent_coercions(make_graph):
    """【position.multi_account｜用例｜合｜R-F04-204】

    静默强转（探针 G 节，记 verdicts）：default_account None →
    "None"（str(None) 非空即合法）、123 → "123"；account_map
    {123: 456} → {"123": "456"}、{"S.SZ": None} → 目标 "None"。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"default_account": None}))
    body = graph.body(BODY_ID)
    assert body.default_account == "None"
    assert body.state["default_account"] == "None"
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"default_account": 123}))
    assert graph.body(BODY_ID).default_account == "123"
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"account_map": {123: 456}}))
    assert graph.body(BODY_ID).account_map == {"123": "456"}
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"account_map": {"S.SZ": None}}))
    assert graph.body(BODY_ID).account_map == {"S.SZ": "None"}


def test_determinism_replay(make_graph):
    """【position.multi_account｜用例｜正｜R-F04-204】

    复跑等价：同 DSL 同种子 60f 两遍 digest 全等。LAST。
    """
    first = replay_digest(make_graph, BUSINESS_DSL, 60, seed=7)
    second = replay_digest(make_graph, BUSINESS_DSL, 60, seed=7)
    assert first == second
