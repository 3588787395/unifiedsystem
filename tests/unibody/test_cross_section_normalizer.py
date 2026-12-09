# -*- coding: utf-8 -*-
"""factor.normalizer（截面归一）统一体完整测试——B04 factor 域。

r_specific：R-F04-132/133/134（截面归一：zscore/rank/minmax 三法口径、
raw=原值八位/value=归一六位字段约定、normalize 方法名标注、
source payload/meta/ts 透传、批计数与 last_batch 生命周期）。

§1 真实配置：BUSINESS_DSL 节点 factor.normalizer（params
    {method zscore}，subscribe factor.value，produce
    factor.normalized；无消费者＝悬空流）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）——动量与
    波动率两体同帧各推 4 条 factor.value，合并 8 条/批（count=8）整批
    混合截面归一（不按因子分组）；首批投递于 19 帧（ts=15.6 漂移值）。
§3 功能面：DSL 实例与初态、静默期、首批第二源复算（8 条混合截面
    z-score，内联重实现，不 import 公式族）、首批探针标定常数、34 帧
    中程锚定、rank/minmax 参数化变体、方法校验（反）、60 帧长跑全量
    第二源、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（cross_zscore/cross_rank/
cross_minmax 逐位语义：总体口径、EPS=1e-12 全 0 旁路、升序 0 基
平均名次、(x-min)/span）从 factor.value 记录（status=processed，按
投递帧分组、seq 排序）独立复算；绝不 import family_c 求期望。
"""

import math

import pytest

from bodies.business import CrossSectionNormalizerBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "factor.normalizer"
EPS = 1e-12


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _zscore_second(values):
    """第二源：总体口径 z-score；std<=EPS 全 0（family_c 逐位语义）。"""
    data = [float(v) for v in values]
    count = len(data)
    if count == 0:
        return []
    mean = sum(data) / count
    variance = sum((item - mean) ** 2 for item in data) / count
    std = math.sqrt(variance)
    if std <= EPS:
        return [0.0 for _ in data]
    return [(item - mean) / std for item in data]


def _rank_second(values):
    """第二源：升序 0 基截面排名，并列取平均名次。"""
    data = [float(v) for v in values]
    order = sorted(data)
    positions = {}
    for idx, value in enumerate(order):
        positions.setdefault(value, []).append(float(idx))
    averages = {v: sum(ps) / len(ps) for v, ps in positions.items()}
    return [averages[v] for v in data]


def _minmax_second(values):
    """第二源：(x-min)/span 极差归一；span<=EPS 全 0。"""
    data = [float(v) for v in values]
    if not data:
        return []
    low = min(data)
    span = max(data) - low
    if span <= EPS:
        return [0.0 for _ in data]
    return [(item - low) / span for item in data]


_METHOD_SECONDS = {"zscore": _zscore_second, "rank": _rank_second, "minmax": _minmax_second}


def _normalizer_replay(graph, method="zscore"):
    """第二源：按投递帧分批（动量 4+波动率 4 混合截面）独立复算全部事件。

    raw=原值八位、value=归一六位、normalize=方法名；payload/meta/ts
    均透传 source；last_batch 仅在非空批后更新。
    """
    sources = [
        r for r in graph.trace_events(kind="factor.value") if r["status"] == "processed"
    ]
    groups = {}
    for record in sources:
        groups.setdefault(record["iteration"], []).append(record)
    state = {"method": method, "values": 0, "last_batch": {}}
    expected = []
    for frame in sorted(groups):
        batch = sorted(groups[frame], key=lambda r: r["seq"])
        raw = [float(r["envelope"]["payload"].get("value", 0.0) or 0.0) for r in batch]
        normalized = _METHOD_SECONDS[method](raw)
        for record, value in zip(batch, normalized):
            payload = dict(record["envelope"]["payload"])
            source_value = float(payload.get("value", 0.0) or 0.0)
            payload["raw"] = _r(source_value, 8)
            payload["value"] = _r(value)
            payload["normalize"] = method
            state["values"] += 1
            expected.append({
                "payload": payload,
                "subject": record["subject"],
                "ts": record["envelope"]["ts"],
                "meta": record["envelope"]["meta"],
            })
        state["last_batch"] = {"method": method, "count": len(batch)}
    return expected, state


def _assert_events_match(graph, expected):
    """实际 factor.normalized 事件与第二源期望逐位对账（悬空流）。

    meta 透传 source 体（factor.momentum/factor.volatility），故不能
    用 events_of_body("factor.normalizer")，按 kind 全量取。
    """
    actual = graph.trace_events(kind="factor.normalized")
    assert len(actual) == len(expected)
    for record, want in zip(actual, expected):
        assert record["envelope"]["payload"] == want["payload"]
        assert record["subject"] == want["subject"]
        assert record["envelope"]["ts"] == want["ts"]
        assert record["envelope"]["meta"] == want["meta"]
        assert record["kind"] == "factor.normalized"
        assert record["status"] == "queued"
        assert record["bodies"] == []
    return actual


def test_dsl_instance_and_wiring(full_graph):
    """【factor.normalizer｜DSL 实例与初态｜正｜R-F04-132/133/134】

    真实配置实例：params {method zscore}、subscribe factor.value、
    produce factor.normalized（悬空无订阅者）；初态三键；stats 零；
    out_kinds=[factor.normalized]；meta 透传意味着
    events_of_body("factor.normalizer") 恒空（透传校验）。
    """
    node = _node()
    assert node["type"] == "cross_section_normalizer"
    assert node["params"] == {"method": "zscore"}
    assert node["subscribe"] == ["factor.value"]
    assert node["produce"] == ["factor.normalized"]
    graph = full_graph
    body = graph.body(BODY_ID)
    assert isinstance(body, CrossSectionNormalizerBody)
    assert body.method == "zscore"
    assert body.out_kinds == ["factor.normalized"]
    assert body.state == {"method": "zscore", "values": 0, "last_batch": {}}
    assert body.stats() == {
        "method": "zscore", "values": 0,
        "last_batch": {"method": "zscore", "count": 0},
    }
    assert not graph.engine.subscription_table.get("factor.normalized")


def test_quiet_until_first_factor_batch(full_graph):
    """【factor.normalizer｜首批前静默期｜正｜R-F04-132/133/134】

    17 帧：动量/波动率首批因子值要到 19 帧才投递 → 归一体零调用，
    状态/统计全零，无任何 factor.normalized 记录。
    """
    graph = full_graph
    graph.run(17)
    body = graph.body(BODY_ID)
    assert body.state == {"method": "zscore", "values": 0, "last_batch": {}}
    assert body.stats()["values"] == 0
    assert graph.trace_events(kind="factor.normalized") == []


def test_first_batch_second_source(full_graph):
    """【factor.normalizer｜首批 8 条混合截面第二源复算｜正｜R-F04-132】

    19 帧：首批投递（动量 4+波动率 4 合并一批，count=8）——整批混合
    截面 z-score（不按因子分组）；payload=source 透传+raw(8 位)/
    value(6 位)/normalize 三键改写；subject/ts/meta 全透传；状态
    values=8、last_batch={method zscore, count 8}。
    """
    graph = full_graph
    graph.run(19)
    expected, mirror = _normalizer_replay(graph, method="zscore")
    assert len(expected) == 8
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state == {
        "method": "zscore", "values": 8,
        "last_batch": {"method": "zscore", "count": 8},
    }
    assert body.stats() == {
        "method": "zscore", "values": 8,
        "last_batch": {"method": "zscore", "count": 8},
    }
    factors = [r["envelope"]["payload"]["factor"] for r in events]
    assert factors == ["momentum"] * 4 + ["volatility"] * 4  # 推送序
    assert all(r["envelope"]["meta"] in ({"body": "factor.momentum"},
                                         {"body": "factor.volatility"})
               for r in events)


def test_first_batch_probe_constants(full_graph):
    """【factor.normalizer｜首批探针标定常数锚定｜正｜R-F04-132】

    首批 z-score 探针常数（8 值混合截面）：动量
    [-0.716643, 0.284652, 1.502869, -1.070878]、波动率
    [0.116414, 1.589713, -0.896795, -0.809333]（000001/000858/
    600000/600519 序）；raw=原值八位探针；normalize=zscore。
    """
    graph = full_graph
    graph.run(19)
    events = graph.trace_events(kind="factor.normalized")
    probe = {
        ("momentum", "000001.SZ"): (-0.71664257, -0.716643),
        ("momentum", "000858.SZ"): (0.28465174, 0.284652),
        ("momentum", "600000.SH"): (1.5028693, 1.502869),
        ("momentum", "600519.SH"): (-1.07087847, -1.070878),
        ("volatility", "000001.SZ"): (0.11641442, 0.116414),
        ("volatility", "000858.SZ"): (1.58971301, 1.589713),
        ("volatility", "600000.SH"): (-0.89679481, -0.896795),
        ("volatility", "600519.SH"): (-0.80933262, -0.809333),
    }
    actual = {}
    for record in events:
        payload = record["envelope"]["payload"]
        assert payload["normalize"] == "zscore"
        actual[(payload["factor"], payload["id"])] = (payload["raw"], payload["value"])
    assert actual == probe


def test_mid_run_state_anchor_34f(full_graph):
    """【factor.normalizer｜34 帧中程状态锚定｜正｜R-F04-132/133/134】

    34 帧：9 个因子批（动量/波动率 18,20,…,32,33 帧推出、次日投递）
    → 72 条归一值；last_batch={method zscore, count 8}；全部与第二源
    镜像逐位对账；meta 透传断言（归一体自身 id 不出现在 meta）。
    """
    graph = full_graph
    graph.run(34)
    expected, mirror = _normalizer_replay(graph, method="zscore")
    assert len(expected) == 72
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["values"] == 72
    assert body.state["last_batch"] == {"method": "zscore", "count": 8}
    assert all(record["envelope"]["meta"].get("body") != BODY_ID for record in events)
    assert body.stats() == {
        "method": "zscore", "values": 72,
        "last_batch": {"method": "zscore", "count": 8},
    }


def test_rank_variant(make_graph):
    """【factor.normalizer｜rank 参数化变体｜正｜R-F04-133】

    变体 method=rank：升序 0 基截面排名——首批探针：动量
    [3, 5, 6, 0]、波动率 [4, 7, 1, 2]（000001/000858/600000/600519
    序）；payload normalize=rank；状态/last_batch 方法名同步。
    """
    dsl = dsl_variant(BODY_ID, params={"method": "rank"})
    graph = make_graph(dsl=dsl)
    graph.run(19)
    expected, mirror = _normalizer_replay(graph, method="rank")
    assert len(expected) == 8
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.method == "rank"
    assert body.state == mirror
    assert body.state == {
        "method": "rank", "values": 8,
        "last_batch": {"method": "rank", "count": 8},
    }
    actual = {}
    for record in events:
        payload = record["envelope"]["payload"]
        assert payload["normalize"] == "rank"
        actual[(payload["factor"], payload["id"])] = payload["value"]
    assert actual == {
        ("momentum", "000001.SZ"): 3.0, ("momentum", "000858.SZ"): 5.0,
        ("momentum", "600000.SH"): 6.0, ("momentum", "600519.SH"): 0.0,
        ("volatility", "000001.SZ"): 4.0, ("volatility", "000858.SZ"): 7.0,
        ("volatility", "600000.SH"): 1.0, ("volatility", "600519.SH"): 2.0,
    }


def test_minmax_variant(make_graph):
    """【factor.normalizer｜minmax 参数化变体｜正｜R-F04-134】

    变体 method=minmax：(x-min)/span 极差归一——首批 min=动量
    600519.SH 原值 -1.07087847 → 0.0、max=波动率 000858.SZ 原值
    1.58971301 → 1.0、span=2.66059148；全体值落于 [0,1]；
    payload normalize=minmax。
    """
    dsl = dsl_variant(BODY_ID, params={"method": "minmax"})
    graph = make_graph(dsl=dsl)
    graph.run(19)
    expected, mirror = _normalizer_replay(graph, method="minmax")
    assert len(expected) == 8
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.method == "minmax"
    assert body.state == mirror
    by_key = {}
    for record in events:
        payload = record["envelope"]["payload"]
        assert payload["normalize"] == "minmax"
        assert 0.0 <= payload["value"] <= 1.0
        by_key[(payload["factor"], payload["id"])] = (payload["raw"], payload["value"])
    assert by_key[("momentum", "600519.SH")] == (-1.07087847, 0.0)  # min
    assert by_key[("volatility", "000858.SZ")] == (1.58971301, 1.0)  # max
    assert _r(by_key[("volatility", "000858.SZ")][0] - by_key[("momentum", "600519.SH")][0], 8) == 2.66059148


def test_validation_errors(make_graph):
    """【factor.normalizer｜方法校验｜反｜R-F04-132/133/134】

    直接构造：非三法之一（含大小写敏感）→ ValueError "归一方法必须
    是 zscore/rank/minmax: %r"。DSL 变体：坏方法走构造器包装
    ConfigError "截面归一 factor.normalizer 配置非法: …"；空串回退
    缺省 zscore（falsy or，无错误）。
    """
    with pytest.raises(ValueError, match=r"归一方法必须是 zscore/rank/minmax: 'bogus'"):
        CrossSectionNormalizerBody(method="bogus")
    with pytest.raises(ValueError, match=r"归一方法必须是 zscore/rank/minmax: 'ZSCORE'"):
        CrossSectionNormalizerBody(method="ZSCORE")  # 大小写敏感
    with pytest.raises(
        ConfigError,
        match=r"截面归一 factor.normalizer 配置非法: 归一方法必须是 zscore/rank/minmax: 'bogus'",
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"method": "bogus"}))
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"method": ""}))
    body = graph.body(BODY_ID)
    assert body.method == "zscore"  # 空串回退缺省，无错误


def test_long_run_second_source_60f(full_graph):
    """【factor.normalizer｜60 帧长跑全量第二源｜合｜R-F04-132/133/134】

    60 帧：22 个因子批 → 176 条归一值；全部与第二源镜像逐位对账；
    last_batch={method zscore, count 8}；悬空流全量 queued/bodies=[]
    ；stats 终值。
    """
    graph = full_graph
    graph.run(60)
    expected, mirror = _normalizer_replay(graph, method="zscore")
    assert len(expected) == 176
    _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["values"] == 176
    assert body.state["last_batch"] == {"method": "zscore", "count": 8}
    assert body.stats() == {
        "method": "zscore", "values": 176,
        "last_batch": {"method": "zscore", "count": 8},
    }


def test_determinism_replay(full_graph, make_graph):
    """【factor.normalizer｜确定性复跑等价｜合｜R-F04-132/133/134】

    同 DSL 同 seed 复跑 20 帧全状态摘要（StateStore.digest）一致
    （R-F01-071 快照复放等价；GR-LIFECYCLE 状态生命周期确定性）。
    """
    graph = full_graph
    graph.run(20)
    other = make_graph()
    other.run(20)
    assert replay_digest(make_graph, BUSINESS_DSL, 20) == other.digest()
    assert graph.digest() == other.digest()
