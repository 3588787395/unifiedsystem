# -*- coding: utf-8 -*-
"""bar_router（行情路由）统一体完整测试——B01 data 域 2/9。

r_specific（16 条）：体上适用者逐用例标注；引擎/总线/观测口径者（分区
吞吐统计 R-F05-249/250/251/252、背压 R-F05-310、容量 R-F05-428、UI 级
分区可观测 R-F02-221/226、启动装载 R-F01-148、执行器消费语义 R-F06-195、
幂等重放 R-F02-406 的引擎侧）由本批 harness 观测点断言承载，判定表
§7 逐条声明去向。

§1 真实配置：BUSINESS_DSL 实例节点 data.bar_router（无 params，工厂
    _factory_bar_router 不读参数）。
§2 全系统上下文：真实 95 体图全量运行，链路
    market.bar → data.bar_router → market.bar.routed → 下游清洗链。
§3 功能面：分区公式 sum(ord)%3、字段原样保留、subject 兜底、
    状态 routed/partitions、流统计 pushed。
"""
import pytest

from bodies.business import BarRouterBody, SYMBOLS
from config.business_graph import BUSINESS_DSL
from conftest import replay_digest

# 第二源：标的 → 分区（sum(ord)%3 复算；探针标定 seed=7 一致）
EXPECTED_PARTITIONS = {
    "600000.SH": 0,
    "000001.SZ": 1,
    "600519.SH": 0,
    "000858.SZ": 0,
}


def _partition_of(entity_id):
    """第二源重算分区（R-F03-016：标的字符和取模）。"""
    return sum(ord(ch) for ch in str(entity_id)) % 3


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "data.bar_router":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 data.bar_router 节点")


def test_dsl_instance_and_wiring(full_graph):
    """【bar_router｜DSL 实例与装配｜正｜R-F03-016】

    真实配置实例：DSL 节点无 params、订阅 market.bar、产出
    market.bar.routed；引擎装配后初始状态零路由、三分区计数为零。
    """
    node = _node()
    assert node["type"] == "bar_router"
    assert not (node.get("params") or {})  # 工厂不读参数
    assert node["subscribe"] == ["market.bar"]
    assert node["produce"] == ["market.bar.routed"]
    graph = full_graph
    body = graph.body("data.bar_router")
    assert isinstance(body, BarRouterBody)
    assert body.state == {"routed": 0, "partitions": {"0": 0, "1": 0, "2": 0}}
    assert body.stats() == {"routed": 0, "partitions": {"0": 0, "1": 0, "2": 0}}
    assert "data.bar_router" in graph.engine.subscription_table["market.bar"]
    assert "data.bar_router" not in graph.engine.subscription_table["market.bar.routed"]


def test_routing_partition_and_payload_preservation(full_graph):
    """【bar_router｜分区路由与载荷保全｜正｜R-F03-016/R-F02-169】

    10 帧＝4 会话：16 条 bar 逐条路由（产出序＝上游序）；分区＝
    sum(ord)%3 第二源重算；探针标定 partitions {0:12, 1:4, 2:0}；
    payload 除新增 partition 外与上游 market.bar 载荷逐字段一致
    （OHLCV/id/ts/index 保全）。
    """
    graph = full_graph
    graph.run(10)
    bars = graph.payloads("market.bar")
    routed = graph.events_of_body("data.bar_router", "market.bar.routed")
    assert len(bars) == 16 and len(routed) == 16
    body = graph.body("data.bar_router")
    assert body.state["routed"] == 16
    assert body.state["partitions"] == {"0": 12, "1": 4, "2": 0}
    assert graph.pushed("market.bar.routed") == 16
    for bar, record in zip(bars, routed):
        payload = record["envelope"]["payload"]
        assert payload["id"] == bar["id"]
        assert payload["partition"] == _partition_of(bar["id"])
        assert record["envelope"]["subject"] == bar["id"]
        for field, value in bar.items():
            assert payload[field] == value  # 原样保留
    for symbol in SYMBOLS:  # 第二源：分区映射
        assert _partition_of(symbol) == EXPECTED_PARTITIONS[symbol]


def test_partition_by_symbol_stability(full_graph):
    """【bar_router｜分区键稳定性｜正｜R-F05-138】

    同标的跨会话分区恒定（4 会话每标的 4 次路由均同分区），路由语义
    确定性可复算。
    """
    graph = full_graph
    graph.run(10)
    routed = graph.events_of_body("data.bar_router", "market.bar.routed")
    per_symbol = {}
    for record in routed:
        payload = record["envelope"]["payload"]
        per_symbol.setdefault(payload["id"], set()).add(payload["partition"])
    assert set(per_symbol) == set(EXPECTED_PARTITIONS)
    for symbol, parts in per_symbol.items():
        assert parts == {EXPECTED_PARTITIONS[symbol]}  # 每标的单一分区
        assert len([r for r in routed if r["envelope"]["payload"]["id"] == symbol]) == 4


def test_subject_fallback_and_empty_id(full_graph):
    """【bar_router｜id 缺失/空串兜底｜反｜R-F03-016】

    载荷无 id（或 id 为空串）时路由键回退事件 subject；分区按 subject
    计算；不抛错、不丢事件（边界输入仍确定路由）。
    """
    graph = full_graph
    graph.run(1)  # 先走一帧使装配进入稳态
    graph.submit("market.bar", "Evt", "market.bar", "FALLBACK.X",
                 {"open": 1.0, "close": 1.5, "volume": 10})
    graph.submit("market.bar", "Evt", "market.bar", "FALLBACK.Y",
                 {"id": "", "close": 2.5, "volume": 5})
    graph.run(1)
    routed = graph.events_of_body("data.bar_router", "market.bar.routed")
    fallback = [r for r in routed if r["envelope"]["subject"].startswith("FALLBACK.")]
    assert len(fallback) == 2
    for record in fallback:
        subject = record["envelope"]["subject"]
        assert record["envelope"]["payload"]["partition"] == _partition_of(subject)
    assert graph.body("data.bar_router").state["routed"] == 2


def test_quiet_before_first_session(full_graph):
    """【bar_router｜首会话前静默｜反｜R-F03-016】

    1 帧（无 bar）：零路由、流零推送、分区计数为零（空批不产出）。
    """
    graph = full_graph
    graph.run(1)
    body = graph.body("data.bar_router")
    assert body.state["routed"] == 0
    assert body.state["partitions"] == {"0": 0, "1": 0, "2": 0}
    assert graph.pushed("market.bar.routed") == 0


def test_long_run_partition_aggregate(make_graph):
    """【bar_router｜长程分区聚合复算｜正｜R-F05-032/R-F05-249】

    40 帧＝19 会话交付：routed=76；分区计数由 标的×会话 精确复算
    （p0=3×19、p1=1×19、p2=0），路由器状态口径与流推送一致。
    """
    graph = make_graph()
    graph.run(40)
    body = graph.body("data.bar_router")
    assert body.state["routed"] == 76
    assert body.state["partitions"] == {"0": 57, "1": 19, "2": 0}
    assert graph.pushed("market.bar.routed") == 76
    routed = graph.events_of_body("data.bar_router", "market.bar.routed")
    assert len(routed) == 76
    recomputed = {"0": 0, "1": 0, "2": 0}
    for record in routed:
        payload = record["envelope"]["payload"]
        key = payload.get("id") or record["envelope"]["subject"]
        recomputed[str(_partition_of(key))] += 1
    assert recomputed == {"0": 57, "1": 19, "2": 0}


def test_downstream_propagation_and_determinism(full_graph, make_graph):
    """【bar_router｜下游传播与确定性复跑｜合｜R-F02-169/R-F03-016】

    market.bar.routed 事件真实投递 {clean.deduplicator, clean.time_aligner}
    （trace bodies＝引擎订阅表）；对齐器状态推进（aligned>0）；复跑等价
    （R-F01-071 全状态摘要）。
    """
    graph = full_graph
    graph.run(10)
    routed = graph.events_of_body("data.bar_router", "market.bar.routed")
    subscribers = set(graph.engine.subscription_table["market.bar.routed"])
    assert subscribers == {"clean.deduplicator", "clean.time_aligner"}
    processed = [r for r in routed if r["status"] == "processed"]
    assert processed  # 已投递批次真实到达两个下游
    for record in processed:
        assert set(record["bodies"]) == subscribers
    # 末端边界：第 10 帧产出的末批尚未投递（下一帧才 drain）——queued 且
    # bodies 空、路由器状态仍计 16（状态不依赖投递）。
    for record in routed:
        if record["status"] != "processed":
            assert record["status"] == "queued" and record["bodies"] == []
    aligner = graph.body("clean.time_aligner")
    assert aligner.state["aligned"] > 0
    assert aligner.state["batches"] > 0
    assert graph.body("data.bar_router").state["routed"] == 16
    assert replay_digest(make_graph, BUSINESS_DSL, 10) == graph.digest()
