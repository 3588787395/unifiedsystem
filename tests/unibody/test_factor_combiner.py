# -*- coding: utf-8 -*-
"""factor.combiner（因子合成）统一体完整测试——B04 factor 域。

r_specific：R-F04-135（因子合成：按 (标的,因子名) 攒齐权重表内全部
因子后 composite=Σw_f·v_f/Σw_f 权重和归一、权重表外因子不参与、
未攒齐 pending 生命周期、factors/weights/as_of 字段约定）。

§1 真实配置：BUSINESS_DSL 节点 factor.combiner（params
    {weights {momentum 0.5, volatility 0.5}}，subscribe factor.value，
    produce factor.composite；下游消费者 feature.ml_inference 与
    signal.ranking——非悬空流）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）——动量与
    波动率两体同帧各推 4 条 factor.value（一批 8 条，动量在前）：
    动量 4 条先入 pending，波动率 4 条补齐即合成，批末 pending 清空；
    首批投递于 19 帧（ts=15.6 漂移值，as_of=15.6）。
§3 功能面：DSL 实例与初态、静默期、首批第二源复算、首批探针标定
    常数、34 帧中程锚定、单因子权重变体、三因子含缺席因子的 pending
    生命周期变体、权重校验（反）、60 帧长跑全量第二源、确定性复跑
    等价。

第二源纪律：期望值由本文件内联重实现（权重表外因子旁路、pending
(标的,因子) 槽位攒齐判定、权重和归一合成、六位 round、passed 每批
+1）从 factor.value 记录（status=processed，按投递帧分组、seq 排序）
独立复算；绝不 import 引擎或族库求期望。
"""

import pytest

from bodies.business import FactorCombinerBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "factor.combiner"
DEFAULT_WEIGHTS = {"momentum": 0.5, "volatility": 0.5}
CONSUMERS = {"feature.ml_inference", "signal.ranking"}


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _combiner_replay(graph, weights=None):
    """第二源：按投递帧分批独立复算全部 factor.composite 事件与终态。

    权重表外因子旁路；(标的,因子名) 槽位攒齐权重表内全部因子即合成
    （权重和归一）并清槽；批末 passed+1。
    """
    if weights is None:
        weights = dict(DEFAULT_WEIGHTS)
    sources = [
        r for r in graph.trace_events(kind="factor.value") if r["status"] == "processed"
    ]
    groups = {}
    for record in sources:
        groups.setdefault(record["iteration"], []).append(record)
    state = {
        "weights": dict(weights), "pending": {}, "events": 0, "passed": 0,
    }
    expected = []
    for frame in sorted(groups):
        batch = sorted(groups[frame], key=lambda r: r["seq"])
        for record in batch:
            payload = record["envelope"]["payload"]
            symbol = str(payload.get("id") or record["subject"])
            factor = str(payload.get("factor") or "")
            if factor not in weights:
                continue  # 权重表外因子不参与
            slot = state["pending"].setdefault(symbol, {})
            slot[factor] = float(payload.get("value", 0.0) or 0.0)
            if any(name not in slot for name in weights):
                continue  # 未攒齐全部因子
            total = sum(weights.values())
            composite = (
                sum(weights[name] * slot[name] for name in weights) / total
            )
            del state["pending"][symbol]
            state["events"] += 1
            expected.append({
                "payload": {
                    "id": symbol,
                    "factors": dict(slot),
                    "composite": _r(composite),
                    "weights": dict(weights),
                    "as_of": _r(float(record["envelope"]["ts"])),
                },
                "subject": symbol,
                "ts": float(record["envelope"]["ts"]),
            })
        state["passed"] += 1
    return expected, state


def _assert_events_match(graph, expected):
    """实际 factor.composite 事件与第二源期望逐位对账（下游双消费者）。

    trace 迭代号随投递推进（已投递记录记投递帧，如推 19 投 20 记
    iter=20；末帧推送未及投递保持推送帧）：状态即判据——queued ⟺
    未投递（bodies 空）；processed ⟺ 双消费者（ml_inference+ranking）。
    """
    actual = graph.events_of_body(BODY_ID, "factor.composite")
    assert len(actual) == len(expected)
    for record, want in zip(actual, expected):
        assert record["envelope"]["payload"] == want["payload"]
        assert record["subject"] == want["subject"]
        assert record["envelope"]["ts"] == want["ts"]
        assert record["envelope"]["meta"] == {"body": BODY_ID}
        assert record["kind"] == "factor.composite"
        if record["status"] == "queued":
            assert record["bodies"] == []  # 末帧推送未及投递
        else:
            assert record["status"] == "processed"  # 已投递双消费者
            assert set(record["bodies"]) == CONSUMERS
    return actual


def test_dsl_instance_and_wiring(full_graph):
    """【factor.combiner｜DSL 实例与初态｜正｜R-F04-135】

    真实配置实例：params {weights {momentum 0.5, volatility 0.5}}、
    subscribe factor.value、produce factor.composite（非悬空：
    feature.ml_inference 与 signal.ranking 双消费者）；初态四键；
    stats 零；out_kinds=[factor.composite]。
    """
    node = _node()
    assert node["type"] == "factor_combiner"
    assert node["params"] == {"weights": {"momentum": 0.5, "volatility": 0.5}}
    assert node["subscribe"] == ["factor.value"]
    assert node["produce"] == ["factor.composite"]
    graph = full_graph
    body = graph.body(BODY_ID)
    assert isinstance(body, FactorCombinerBody)
    assert body.weights == DEFAULT_WEIGHTS
    assert body.out_kinds == ["factor.composite"]
    assert body.state == {
        "weights": {"momentum": 0.5, "volatility": 0.5},
        "pending": {}, "events": 0, "passed": 0,
    }
    assert body.stats() == {"factors": 2, "pending": 0, "events": 0, "passed": 0}
    assert set(graph.engine.subscription_table["factor.composite"]) == CONSUMERS


def test_quiet_until_first_factor_batch(full_graph):
    """【factor.combiner｜首批前静默期｜正｜R-F04-135】

    17 帧：首批因子值 19 帧才投递 → 合成体零调用，状态/统计零，
    无任何 factor.composite 记录。
    """
    graph = full_graph
    graph.run(17)
    body = graph.body(BODY_ID)
    assert body.state == {
        "weights": {"momentum": 0.5, "volatility": 0.5},
        "pending": {}, "events": 0, "passed": 0,
    }
    assert graph.events_of_body(BODY_ID, "factor.composite") == []


def test_first_batch_second_source(full_graph):
    """【factor.combiner｜首批第二源复算与批末清槽｜正｜R-F04-135】

    19 帧：一批 8 条（动量 4 先入槽、波动率 4 补齐即合成）→ 4 事件
    （19 帧末推送全部悬空、20 帧方投递）；pending 批末清空；
    composite=Σw·v/Σw 六位 round；与第二源镜像逐位对账；
    状态 events=4、passed=1。
    """
    graph = full_graph
    graph.run(19)
    expected, mirror = _combiner_replay(graph)
    assert len(expected) == 4
    events = _assert_events_match(graph, expected)
    assert all(r["status"] == "queued" for r in events)  # 末帧批 4 条悬空
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["pending"] == {}
    assert body.state["events"] == 4
    assert body.state["passed"] == 1
    assert body.stats() == {"factors": 2, "pending": 0, "events": 4, "passed": 1}


def test_first_batch_probe_constants(full_graph):
    """【factor.combiner｜首批探针标定常数锚定｜正｜R-F04-135】

    首批 composite 探针常数（等权合成 000001/000858/600000/600519
    序）：[-0.300114, 0.937182, 0.303037, -0.940106]；factors 槽位
    原值（八位）；weights 回显；as_of=15.6（ts 漂移原值 15.6 前帧）。
    """
    graph = full_graph
    graph.run(19)
    events = graph.events_of_body(BODY_ID, "factor.composite")
    assert [r["subject"] for r in events] == [
        "000001.SZ", "000858.SZ", "600000.SH", "600519.SH",
    ]
    assert [r["envelope"]["payload"]["composite"] for r in events] == [
        -0.300114, 0.937182, 0.303037, -0.940106,
    ]
    first = events[0]["envelope"]["payload"]
    assert first["id"] == "000001.SZ"
    assert first["factors"] == {"momentum": -0.71664257, "volatility": 0.11641442}
    assert first["weights"] == {"momentum": 0.5, "volatility": 0.5}
    assert first["as_of"] == 15.6
    assert events[0]["envelope"]["ts"] == 15.599999999999996
    assert all(
        r["envelope"]["payload"]["factors"]["momentum"] + r["envelope"]["payload"]["factors"]["volatility"]
        == pytest.approx(2.0 * r["envelope"]["payload"]["composite"], abs=1e-6)
        for r in events
    )


def test_mid_run_state_anchor_34f(full_graph):
    """【factor.combiner｜34 帧中程状态锚定｜正｜R-F04-135】

    34 帧：9 个因子批（19,21,…,33,34 帧推出、次日投递）→ 36 事件
    （前 8 批 32 条投递 processed + 34 帧末批 4 条悬空 queued）；批末
    pending 恒空（每批动量+波动率成对补齐）；passed=9；全部与第二源
    镜像逐位对账。
    """
    graph = full_graph
    graph.run(34)
    expected, mirror = _combiner_replay(graph)
    assert len(expected) == 36
    events = _assert_events_match(graph, expected)
    assert sum(1 for r in events if r["status"] == "processed") == 32
    assert sum(1 for r in events if r["status"] == "queued") == 4  # 末帧批悬空
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["pending"] == {}
    assert body.stats() == {"factors": 2, "pending": 0, "events": 36, "passed": 9}


def test_single_factor_weights_variant(make_graph):
    """【factor.combiner｜单因子权重变体｜正｜R-F04-135】

    变体 weights={momentum 1.0}：波动率在权重表外被旁路；动量 4 条
    即刻自成合成（composite=动量值六位 round）；factors 槽位仅含
    momentum；权重和归一分母 1.0。
    """
    dsl = dsl_variant(BODY_ID, params={"weights": {"momentum": 1.0}})
    graph = make_graph(dsl=dsl)
    graph.run(19)
    expected, mirror = _combiner_replay(graph, weights={"momentum": 1.0})
    assert len(expected) == 4
    events = _assert_events_match(graph, expected)
    assert all(r["status"] == "queued" for r in events)  # 末帧批 4 条悬空
    body = graph.body(BODY_ID)
    assert body.weights == {"momentum": 1.0}
    assert body.state == mirror
    by_symbol = {r["subject"]: r["envelope"]["payload"] for r in events}
    assert by_symbol == {
        "000001.SZ": {
            "id": "000001.SZ", "factors": {"momentum": -0.71664257},
            "composite": -0.716643, "weights": {"momentum": 1.0},
            "as_of": 15.6,
        },
        "000858.SZ": {
            "id": "000858.SZ", "factors": {"momentum": 0.28465174},
            "composite": 0.284652, "weights": {"momentum": 1.0},
            "as_of": 15.6,
        },
        "600000.SH": {
            "id": "600000.SH", "factors": {"momentum": 1.5028693},
            "composite": 1.502869, "weights": {"momentum": 1.0},
            "as_of": 15.6,
        },
        "600519.SH": {
            "id": "600519.SH", "factors": {"momentum": -1.07087847},
            "composite": -1.070878, "weights": {"momentum": 1.0},
            "as_of": 15.6,
        },
    }


def test_pending_lifecycle_variant(make_graph):
    """【factor.combiner｜缺席因子的 pending 生命周期｜正｜R-F04-135】

    变体 weights={momentum 0.5, volatility 0.5, nonexistent 0.5}：
    nonexistent 永不到达 → 槽位永不攒齐 → 0 事件；pending 按 4 标的
    累积（槽内 momentum+volatility 最新值覆盖旧值）；factors=3；
    passed 照常每批 +1。
    """
    weights = {"momentum": 0.5, "volatility": 0.5, "nonexistent": 0.5}
    dsl = dsl_variant(BODY_ID, params={"weights": weights})
    graph = make_graph(dsl=dsl)
    graph.run(19)
    expected, mirror = _combiner_replay(graph, weights=weights)
    assert expected == []
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["pending"].keys() == {
        "000001.SZ", "000858.SZ", "600000.SH", "600519.SH",
    }
    assert all(set(slot) == {"momentum", "volatility"}
               for slot in body.state["pending"].values())
    assert body.state["events"] == 0
    assert body.state["passed"] == 1
    assert body.stats() == {"factors": 3, "pending": 4, "events": 0, "passed": 1}
    assert graph.events_of_body(BODY_ID, "factor.composite") == []


def test_validation_errors(make_graph):
    """【factor.combiner｜权重校验｜反｜R-F04-135】

    直接构造：非映射/空映射 → "权重表必须是非空映射: %r"；不可转
    float → "权重值必须可转 float: %r"；负权/NaN/空名 → "权重配置
    非法: %r"；权重和<=0 → "权重和必须为正: %r"。DSL 变体：构造器
    ValueError 一律包装 "因子合成 factor.combiner 配置非法: %s"。
    """
    with pytest.raises(ValueError, match=r"权重表必须是非空映射: \[\]"):
        FactorCombinerBody(weights=[])
    with pytest.raises(ValueError, match=r"权重表必须是非空映射: \{\}"):
        FactorCombinerBody(weights={})
    with pytest.raises(ValueError, match=r"权重值必须可转 float: 'x'"):
        FactorCombinerBody(weights={"momentum": "x"})
    with pytest.raises(ValueError, match=r"权重配置非法: \('momentum', -0.5\)"):
        FactorCombinerBody(weights={"momentum": -0.5, "volatility": 1.0})
    with pytest.raises(ValueError, match=r"权重配置非法: \('momentum', nan\)"):
        FactorCombinerBody(weights={"momentum": float("nan")})
    with pytest.raises(ValueError, match=r"权重和必须为正: \{'momentum': 0.0\}"):
        FactorCombinerBody(weights={"momentum": 0.0})
    with pytest.raises(
        ConfigError,
        match=r"因子合成 factor.combiner 配置非法: 权重表必须是非空映射: 'x'",
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"weights": "x"}))
    with pytest.raises(
        ConfigError,
        match=r"因子合成 factor.combiner 配置非法: 权重配置非法: \('momentum', -0.5\)",
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"weights": {"momentum": -0.5}}))
    with pytest.raises(
        ConfigError,
        match=r"因子合成 factor.combiner 配置非法: 权重和必须为正: \{'momentum': 0.0\}",
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"weights": {"momentum": 0.0}}))


def test_long_run_second_source_60f(full_graph):
    """【factor.combiner｜60 帧长跑全量第二源｜合｜R-F04-135】

    60 帧：22 个因子批 → 88 事件（前 21 批 84 条投递 processed + 60
    帧末批 4 条悬空 queued，ml_inference 探针 composite processed=84
    @60f 互证）；批末 pending 恒空；passed=22；末事件 as_of=64.8
    （末 fv 批 60 帧投递即合成、帧末悬空）；全部与第二源镜像逐位
    对账；双消费者 processed。
    """
    graph = full_graph
    graph.run(60)
    expected, mirror = _combiner_replay(graph)
    assert len(expected) == 88
    events = _assert_events_match(graph, expected)
    assert sum(1 for r in events if r["status"] == "processed") == 84
    assert sum(1 for r in events if r["status"] == "queued") == 4  # 末帧批悬空
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["pending"] == {}
    assert events[-1]["envelope"]["payload"]["as_of"] == 64.8
    assert body.stats() == {"factors": 2, "pending": 0, "events": 88, "passed": 22}


def test_determinism_replay(full_graph, make_graph):
    """【factor.combiner｜确定性复跑等价｜合｜R-F04-135】

    同 DSL 同 seed 复跑 20 帧全状态摘要（StateStore.digest）一致
    （R-F01-071 快照复放等价；GR-LIFECYCLE 状态生命周期确定性）。
    """
    graph = full_graph
    graph.run(20)
    other = make_graph()
    other.run(20)
    assert replay_digest(make_graph, BUSINESS_DSL, 20) == other.digest()
    assert graph.digest() == other.digest()
