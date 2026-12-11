# -*- coding: utf-8 -*-
"""signal.ranking（排序信号 RankingSignalBody）统一体完整测试——B05 signal 域 1/9。

r_specific：R-F04-144（F-SIG-2 排序信号：横截面因子 → SignalEvent，
前 N 名买入、后 N 名卖出）、R-F06-286（C cross_rank V 槽：升序 0 基
部分排序/列式标签，平手取均值——排名条）。

§1 真实配置：BUSINESS_DSL 实例节点 signal.ranking（params
    {top_n 1, bottom_n 1}，subscribe factor.composite，
    produce signal.ranking）。
§2 全系统上下文：真实 95 体图全量运行，链路
    factor.combiner → factor.composite（2 消费者）
    → signal.ranking → signal.ranking（3 消费者：smoother/
    conflict_resolver/view.dynamic_graph）。
§3 功能面：DSL 实例与初态、40 帧自然流全量第二源复算（探针标定
    22 事件/11 批）、净空帧注入平手并列（cross_rank 均值）、
    cross_rank 槽函数对照独立预言机、top_n/bottom_n 参数化变体、
    横截面不足整批跳过、工厂 N 校验（0/负/浮点/字符串/bool）、
    显式 None 回退缺省、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（_cross_rank 升序 0 基平手
均值排名；投递批由 trace 记录重建——投递帧不规则，禁算术推算），
从 factor.composite 记录（bodies 含 signal.ranking）独立复算，
绝不调用 formulas.family_c 求期望（仅在槽函数对照测试中直测
family_c.cross_rank 本身）。
"""
import copy

import pytest

import formulas.family_c as family_c
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "signal.ranking"


# ---- 模块局部第二源助手 ----

def _r6(value):
    """_round 逐位镜像（digits=6）：round(float(x), 6)。"""
    return round(float(value), 6)


def _node(node_id=BODY_ID, dsl=None):
    for item in (dsl or BUSINESS_DSL).get("bodies") or []:
        if item.get("id") == node_id:
            return item
    raise AssertionError("默认图缺少 %s 节点" % node_id)


def _batches(graph, stream, consumer, kind=None):
    """按投递帧重建 consumer 真实处理的批（trace 记录 bodies 含 consumer）。

    trace record_event 原地更新：iteration＝最近一次（投递）帧，
    bodies 去重追加全部消费者；同帧批内按 seq 排序即入队顺序。
    """
    groups = {}
    for record in graph.trace_events():
        if record.get("stream") != stream:
            continue
        if kind is not None and record.get("kind") != kind:
            continue
        if consumer not in (record.get("bodies") or []):
            continue
        groups.setdefault(int(record.get("iteration") or 0), []).append(record)
    return [(frame, sorted(groups[frame], key=lambda r: int(r.get("seq") or 0)))
            for frame in sorted(groups)]


def _cross_rank(values):
    """独立第二源：升序 0 基排名，平手取均值（镜像 cross_rank 语义，不 import）。"""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    start = 0
    while start < len(order):
        end = start
        while end + 1 < len(order) and values[order[end + 1]] == values[order[start]]:
            end += 1
        average = (start + end) / 2.0
        for index in range(start, end + 1):
            ranks[order[index]] = average
        start = end + 1
    return ranks


def _recompute_ranking(graph, top_n, bottom_n):
    """第二源重算：横截面 composite → 排名 → 前 N buy/后 N sell（胜者先发）。"""
    state = {"top_n": top_n, "bottom_n": bottom_n, "ranks": {}, "events": 0, "passed": 0}
    outs = []
    for _, records in _batches(graph, "factor.composite", BODY_ID, "factor.composite"):
        cross = {}
        ts = None
        for record in records:
            payload = record["envelope"]["payload"]
            symbol = str(payload.get("id") or record["subject"])
            cross[symbol] = float(payload.get("composite", 0.0) or 0.0)
            ts = float(record["envelope"]["ts"])
        if len(cross) < top_n + bottom_n:
            state["passed"] += 1
            continue
        symbols = sorted(cross)
        rank_map = dict(zip(symbols, _cross_rank([cross[s] for s in symbols])))
        state["ranks"] = dict(rank_map)
        order = sorted(symbols, key=lambda s: (rank_map[s], s))
        for symbol, side in ([(s, "buy") for s in order[-top_n:]]
                             + [(s, "sell") for s in order[:bottom_n]]):
            state["events"] += 1
            outs.append({"id": symbol, "side": side, "rank": _r6(rank_map[symbol]),
                         "score": _r6(cross[symbol]), "top_n": top_n,
                         "bottom_n": bottom_n, "as_of": _r6(ts)})
        state["passed"] += 1
    return state, outs


# ---- §1/§2 DSL 实例与接线 ----

def test_dsl_instance_and_wiring(make_graph):
    """【signal.ranking｜用例｜合｜R-F04-144】DSL 实例＋95 体图接线真实构造。

    节点 params/订阅/产出、体初态/统计、上下游 subscription_table
    逐流核对；96 体（95 DSL＋sys.timer.control）真实装配。
    """
    node = _node()
    assert node["type"] == "ranking_signal"
    assert node["params"] == {"top_n": 1, "bottom_n": 1}
    assert node["subscribe"] == ["factor.composite"]
    assert node["produce"] == ["signal.ranking"]

    graph = make_graph()
    body = graph.body(BODY_ID)
    assert body.subscribe == ["factor.composite"]
    assert body.produce == ["signal.ranking"]
    assert body.state == {"top_n": 1, "bottom_n": 1, "ranks": {}, "events": 0, "passed": 0}
    assert body.stats() == {"top_n": 1, "bottom_n": 1, "ranked": 0, "events": 0, "passed": 0}

    table = graph.engine.subscription_table
    assert table["factor.composite"] == ["feature.ml_inference", BODY_ID]
    assert table["signal.ranking"] == ["signal.smoother", "signal.conflict_resolver",
                                       "view.dynamic_graph"]
    assert len(graph.engine.body_table) == 96  # 任务 7 重锚：§②#1 延迟体 94→95（旧值见 A2 台账）


# ---- §3 功能面 ----

def test_natural_flow_second_source_40f(make_graph):
    """【signal.ranking｜用例｜正｜R-F04-144】40 帧自然流第二源逐位一致＋锚点。

    每投递批横截面独立复算（升序排名/加权和），与引擎实际产出
    payload/state/stats、流计数（bus.pushed）四点核对；首批买卖
    两侧探针锚点（000858.SZ buy / 600519.SH sell，as_of 15.6）。
    """
    graph = make_graph()
    graph.run(40)
    body = graph.body(BODY_ID)
    state, outs = _recompute_ranking(graph, 1, 1)

    actual = [r["envelope"]["payload"] for r in graph.events_of_body(BODY_ID, "signal.ranking")]
    assert outs == actual
    assert len(actual) == 22
    assert body.state["ranks"] == state["ranks"] == {
        "000001.SZ": 2.0, "000858.SZ": 3.0, "600000.SH": 0.0, "600519.SH": 1.0}
    assert body.state["events"] == 22 and body.state["passed"] == 11
    assert body.stats() == {"top_n": 1, "bottom_n": 1, "ranked": 4, "events": 22, "passed": 11}
    assert graph.pushed("signal.ranking") == 22
    assert graph.pushed("factor.composite") == 48

    assert actual[0] == {"id": "000858.SZ", "side": "buy", "rank": 3.0, "score": 0.937182,
                         "top_n": 1, "bottom_n": 1, "as_of": 15.6}
    assert actual[1] == {"id": "600519.SH", "side": "sell", "rank": 0.0, "score": -0.940106,
                         "top_n": 1, "bottom_n": 1, "as_of": 15.6}
    assert [payload["side"] for payload in actual[:2]] == ["buy", "sell"]


def test_injection_tie_ranks_averaged(make_graph):
    """【signal.ranking｜用例｜正｜R-F04-144+R-F06-286】平手并列排名取均值，胜者先行。

    净空帧 14 注入 P1/P2 平手 1.0、P3 0.5：排名 [1.5,1.5,0.0]；
    top_n=1/bottom_n=1 → P2(buy, rank 1.5) 先于 P3(sell, rank 0.0)，
    批内胜者先于败者；ranks 状态整体替换为横截面并列结果。
    """
    graph = make_graph()
    graph.run(13)
    for subject, composite in (("P1", 1.0), ("P2", 1.0), ("P3", 0.5)):
        graph.submit("factor.composite", "Evt", "factor.composite", subject,
                     {"id": subject, "composite": composite}, ts=15.6)
    graph.run(1)
    body = graph.body(BODY_ID)
    outs = [r["envelope"]["payload"] for r in graph.events_of_body(BODY_ID, "signal.ranking")
            if str(r["envelope"]["payload"].get("id")).startswith("P")]
    assert outs == [
        {"id": "P2", "side": "buy", "rank": 1.5, "score": 1.0, "top_n": 1, "bottom_n": 1,
         "as_of": 15.6},
        {"id": "P3", "side": "sell", "rank": 0.0, "score": 0.5, "top_n": 1, "bottom_n": 1,
         "as_of": 15.6},
    ]
    assert body.state["ranks"] == {"P1": 1.5, "P2": 1.5, "P3": 0.0}
    assert body.stats() == {"top_n": 1, "bottom_n": 1, "ranked": 3, "events": 2, "passed": 1}
    # 第二源独立复核（不 import 公式族）
    assert _cross_rank([1.0, 1.0, 0.5]) == [1.5, 1.5, 0.0]


def test_cross_rank_slot_against_oracle():
    """【signal.ranking｜用例｜合｜R-F06-286】cross_rank 槽函数对照独立预言机。

    C 槽（部分排序/列式标签）：升序 0 基、平手取均值；全平、
    逆序、重复值向量与独立内联实现逐位一致。
    """
    vectors = [
        [1.0, 1.0, 0.5],
        [3.0, 1.0, 2.0],
        [5.0, 5.0, 5.0],
        [-1.0, 2.0, -1.0, 0.0, 2.0],
        [0.937182, -0.940106, 0.303037, -0.300114],
    ]
    for values in vectors:
        assert family_c.cross_rank(values) == _cross_rank(values), values
    assert family_c.cross_rank([1.0, 1.0, 0.5]) == [1.5, 1.5, 0.0]
    assert family_c.cross_rank([5.0, 5.0, 5.0]) == [1.0, 1.0, 1.0]


def test_variant_top2_bottom1_40f(make_graph):
    """【signal.ranking｜用例｜合｜R-F04-144】变体 top_n=2/bottom_n=1 全图重算一致。

    变体仅改本节点 DSL；33 事件第二源逐位一致；首末事件探针锚点
    （首 600000.SH buy rank 2.0；末 600000.SH sell rank 0.0）。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, {"top_n": 2, "bottom_n": 1}))
    graph.run(40)
    body = graph.body(BODY_ID)
    state, outs = _recompute_ranking(graph, 2, 1)
    actual = [r["envelope"]["payload"] for r in graph.events_of_body(BODY_ID, "signal.ranking")]
    assert outs == actual
    assert len(actual) == 33
    assert body.state["ranks"] == state["ranks"]
    assert body.stats() == {"top_n": 2, "bottom_n": 1, "ranked": 4, "events": 33, "passed": 11}
    assert actual[0] == {"id": "600000.SH", "side": "buy", "rank": 2.0, "score": 0.303037,
                         "top_n": 2, "bottom_n": 1, "as_of": 15.6}
    assert actual[-1] == {"id": "600000.SH", "side": "sell", "rank": 0.0, "score": -1.255857,
                          "top_n": 2, "bottom_n": 1, "as_of": 38.4}


def test_variant_cross_too_small_skips(make_graph):
    """【signal.ranking｜用例｜正｜R-F04-144】横截面数量 < top_n+bottom_n 整批跳过。

    40 帧内每批仅 4 只标的 < 3+3：11 批全部 passed 计数、零产出，
    ranks 状态保持空（不写半截面排名）。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, {"top_n": 3, "bottom_n": 3}))
    graph.run(40)
    body = graph.body(BODY_ID)
    assert body.stats() == {"top_n": 3, "bottom_n": 3, "ranked": 0, "events": 0, "passed": 11}
    assert body.state["ranks"] == {}
    assert graph.events_of_body(BODY_ID, "signal.ranking") == []


# ---- 工厂校验（反/静默） ----

@pytest.mark.parametrize("params", [
    pytest.param({"top_n": 0}, id="top_n=0"),
    pytest.param({"top_n": -1}, id="top_n=-1"),
    pytest.param({"top_n": 1.5}, id="top_n=1.5"),
    pytest.param({"top_n": 2.0}, id="top_n=2.0"),
    pytest.param({"top_n": "2"}, id="top_n=str"),
    pytest.param({"top_n": True}, id="top_n=True"),
    pytest.param({"bottom_n": 0}, id="bottom_n=0"),
    pytest.param({"bottom_n": -1}, id="bottom_n=-1"),
    pytest.param({"bottom_n": 1.5}, id="bottom_n=1.5"),
    pytest.param({"bottom_n": "2"}, id="bottom_n=str"),
    pytest.param({"bottom_n": True}, id="bottom_n=True"),
])
def test_factory_rejects_non_positive_int(make_graph, params):
    """【signal.ranking｜用例｜反｜R-F04-144】工厂拒绝非正整数 N（×11）。

    0/负整数/浮点（含 2.0）/字符串/bool 均被真实装配前置校验拦截
    （ConfigError「前/后 N 必须是正整数」，报文含体 id 与实际值）。
    """
    with pytest.raises(ConfigError, match="前/后 N 必须是正整数"):
        make_graph(dsl=dsl_variant(BODY_ID, params))


@pytest.mark.parametrize("params, expected", [
    pytest.param({"top_n": None}, {"top_n": 1, "bottom_n": 1}, id="top_n=None→1"),
    pytest.param({"bottom_n": None}, {"top_n": 1, "bottom_n": 1}, id="bottom_n=None→1"),
])
def test_factory_none_falls_back(make_graph, params, expected):
    """【signal.ranking｜用例｜反-静默｜R-F04-144】params 显式 None 回退缺省 N=1（×2）。"""
    graph = make_graph(dsl=dsl_variant(BODY_ID, params))
    body = graph.body(BODY_ID)
    assert body.state == dict(expected, ranks={}, events=0, passed=0)
    assert body.stats() == dict(expected, ranked=0, events=0, passed=0)


# ---- 确定性 ----

def test_determinism_replay(make_graph):
    """【signal.ranking｜用例｜合｜R-F01-071】同输入复跑全状态摘要一致（快照复放等价）。"""
    graph = make_graph()
    graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == graph.digest()


# ---- 共享 DSL 隔离 ----

def test_dsl_variant_isolation(make_graph):
    """【signal.ranking｜用例｜合｜R-F02-012】dsl_variant 深拷贝不污染共享 BUSINESS_DSL。"""
    original = copy.deepcopy(BUSINESS_DSL)
    dsl_variant(BODY_ID, {"top_n": 9, "bottom_n": 9})
    assert BUSINESS_DSL == original
    assert _node()["params"] == {"top_n": 1, "bottom_n": 1}
