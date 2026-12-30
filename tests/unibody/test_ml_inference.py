# -*- coding: utf-8 -*-
"""feature.ml_inference（模型推理）统一体完整测试——B04 factor 域。

r_specific：R-F04-141（线性打分模型 prediction＝Σ w_k×x_k＋bias——
特征按权重表键名从事件 payload 提取：factor.composite 的
composite、feature.event 的 sentiment/surprise，表外键忽略、缺
失特征全空则跳过不出事件；权重表非空映射、负权重放行（与
factor.combiner 的非负约束相反）、偏置可转 float、版本非空；
feature.prediction 由 signal.ranking 消费（G8 步 6 排名接入特征
预测，全程 processed）。

§1 真实配置：BUSINESS_DSL 节点 feature.ml_inference（params
    {weights {composite 0.6, sentiment 0.2, surprise 0.2}, bias 0.0,
    version "linear-v1"}，subscribe [factor.composite,
    feature.event]，produce feature.prediction——下游
    signal.ranking）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）——首批
    5 条预测分派于 5 帧（6 帧投递 signal.ranking；0.2×sentiment：
    -0.0016/0.1068/-0.1406/
    -0.0328/0.0）；首批 composite 预测于 20 帧（0.6×composite：
    -0.180068/0.562309/0.181822/-0.564064，as_of 15.6）；22 帧
    60 条（passed 11）、34 帧 120 条（passed 23）、60 帧 251 条
    （passed 49＝84 composite 源+167 event 源）；composite 分派
    帧于 34 帧后由偶数移至奇数（20..34,35..59 各 4 条）；trace
    记录 iteration＝投递帧（分派帧＋1，run 截止时末帧分派批仍
    queued 停分派帧）。
§3 功能面：DSL 实例与初态（下游断言）、首批探针标定常数、
    composite 特征路径与双流同帧混批、34 帧中程锚定、单
    composite 权重变体（空特征跳过分支）、偏置变体、负权重放行
    （反例对照 combiner 非负拒绝）、参数校验（反）、60 帧长跑全
    量第二源与尾部锚定、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（按（投递帧,流注册序,
seq）分派序、features 逐键 float 强转、空特征跳过不计数、
prediction 六位 round、passed 每帧×流 +1）从 factor.composite 与
feature.event 的 processed 记录独立复算；绝不 import 引擎或族库
求期望。
"""

import math

import pytest

from bodies.business import MLInferenceBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "feature.ml_inference"
DEFAULT_WEIGHTS = {"composite": 0.6, "sentiment": 0.2, "surprise": 0.2}
SUBSCRIBES = ["factor.composite", "feature.event"]

# 流注册序（引擎帧内分派序）：composite(22) → feature.event(24)
_STREAM_INDEX = {s["name"]: i for i, s in enumerate(BUSINESS_DSL["streams"])}

# 逐帧计数（trace 记录 iteration＝事件最近投递帧；G8 步 6 后
# feature.prediction 由 signal.ranking 消费：processed 记录停在交付
# 帧＝分派帧＋1，末帧分派批在 run 截止时仍 queued 停在分派帧——
# 故各 run 上限的表独立全写，不可 spread 复用）
PER_ITER_22 = {6: 5, 8: 6, 10: 6, 12: 6, 15: 6, 17: 6, 19: 5, 21: 11, 22: 9}
PER_ITER_34 = {
    6: 5, 8: 6, 10: 6, 12: 6, 15: 6, 17: 6, 19: 5, 21: 11, 23: 9,
    25: 11, 27: 10, 29: 10, 31: 10, 32: 6, 33: 4, 34: 9,
}
PER_ITER_60 = {
    6: 5, 8: 6, 10: 6, 12: 6, 15: 6, 17: 6, 19: 5, 21: 11, 23: 9,
    25: 11, 27: 10, 29: 10, 31: 10, 32: 6, 33: 4, 34: 5, 35: 4,
    36: 11, 38: 9, 40: 11, 42: 10, 44: 10, 46: 10, 48: 10, 50: 9,
    52: 11, 54: 9, 56: 11, 58: 10, 60: 10,
}
# composite 源预测的投递帧（＝分派帧＋1；60 帧内全部交付）
COMPOSITE_ITERATIONS = [
    21, 23, 25, 27, 29, 31, 33, 35, 36, 38, 40, 42, 44, 46, 48, 50,
    52, 54, 56, 58, 60,
]


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _ml_replay(graph, weights=None, bias=0.0, version="linear-v1"):
    """第二源：按引擎分派序独立复算全部 feature.prediction 与终态。

    features 按权重表键名从 payload 提取（float 强转失败记 0）、
    空特征跳过（不计数不出事件）；prediction＝Σ w·x＋bias 六位
    round；passed 每帧×流 +1。
    """
    if weights is None:
        weights = dict(DEFAULT_WEIGHTS)
    records = []
    for kind in SUBSCRIBES:
        records.extend(
            r for r in graph.trace_events(kind=kind) if r["status"] == "processed"
        )
    groups = {}
    for record in records:
        groups.setdefault((record["iteration"], record["kind"]), []).append(record)
    state = {
        "weights": dict(weights), "bias": float(bias), "version": version,
        "events": 0, "passed": 0,
    }
    expected = []
    for frame, kind in sorted(groups, key=lambda g: (g[0], _STREAM_INDEX[g[1]])):
        for record in sorted(groups[(frame, kind)], key=lambda r: r["seq"]):
            payload = record["envelope"]["payload"]
            ts = float(record["envelope"]["ts"])
            subject = str(payload.get("id") or record["subject"])
            features = {}
            for name in weights:
                if name in payload:
                    try:
                        features[name] = float(payload[name])
                    except (TypeError, ValueError):
                        features[name] = 0.0
            if not features:
                continue  # 事件不含任何模型特征
            prediction = (
                sum(weights[name] * value for name, value in features.items())
                + bias
            )
            state["events"] += 1
            expected.append({
                "payload": {
                    "id": subject, "features": features,
                    "prediction": _r(prediction), "version": version,
                    "as_of": _r(ts),
                },
                "subject": subject, "ts": ts,
            })
        state["passed"] += 1
    return expected, state


def _assert_events_match(graph, expected):
    """实际 feature.prediction 事件与第二源期望逐位对账（下游 signal.ranking）。"""
    actual = graph.events_of_body(BODY_ID, "feature.prediction")
    assert len(actual) == len(expected)
    for record, want in zip(actual, expected):
        assert record["envelope"]["payload"] == want["payload"]
        assert record["subject"] == want["subject"]
        assert record["envelope"]["ts"] == want["ts"]
        assert record["envelope"]["meta"] == {"body": BODY_ID}
        assert record["kind"] == "feature.prediction"
        if record["status"] == "processed":
            assert record["bodies"] == ["signal.ranking"]  # G8 步 6
        else:
            # 末帧分派批：run 截止时仍未跨帧交付
            assert record["status"] == "queued"
            assert record["bodies"] == []
    return actual


def test_dsl_instance_and_wiring(full_graph):
    """【feature.ml_inference｜DSL 实例与初态（下游）｜正｜R-F04-141】

    真实配置实例：params 权重 {composite 0.6, sentiment 0.2,
    surprise 0.2}/bias 0.0/version "linear-v1"、subscribe 双流、
    produce feature.prediction；初态五键；stats 零；
    feature.prediction 订阅者 [signal.ranking]（G8 步 6 排名
    接入特征预测）。
    """
    node = _node()
    assert node["type"] == "ml_inference"
    assert node["params"] == {
        "weights": {"composite": 0.6, "sentiment": 0.2, "surprise": 0.2},
        "bias": 0.0, "version": "linear-v1",
    }
    assert node["subscribe"] == SUBSCRIBES
    assert node["produce"] == ["feature.prediction"]
    graph = full_graph
    body = graph.body(BODY_ID)
    assert isinstance(body, MLInferenceBody)
    assert body.weights == DEFAULT_WEIGHTS
    assert body.bias == 0.0
    assert body.version == "linear-v1"
    assert body.out_kinds == ["feature.prediction"]
    assert body.state == {
        "weights": dict(DEFAULT_WEIGHTS), "bias": 0.0,
        "version": "linear-v1", "events": 0, "passed": 0,
    }
    assert body.stats() == {
        "version": "linear-v1", "features": 3, "events": 0, "passed": 0,
    }
    assert graph.engine.subscription_table["feature.prediction"] == ["signal.ranking"]


def test_first_batch_probe(full_graph):
    """【feature.ml_inference｜首批探针标定常数｜正｜R-F04-141】

    6 帧：首批 5 条预测（分派 5 帧、投递 6 帧 iteration 6，全部
    processed 由 signal.ranking 消费）——
    0.2×sentiment：600000.SH -0.0016、000001.SZ 0.1068、600519.SH
    -0.1406、000858.SZ -0.0328、inflation 0.0；features 仅
    {sentiment, surprise}；version "linear-v1"；as_of/ts 2.4；
    events 5、passed 1。
    """
    graph = full_graph
    graph.run(6)
    expected, mirror = _ml_replay(graph)
    assert len(expected) == 5
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["events"] == 5
    assert body.state["passed"] == 1
    assert body.stats() == {
        "version": "linear-v1", "features": 3, "events": 5, "passed": 1,
    }
    assert [r["subject"] for r in events] == [
        "600000.SH", "000001.SZ", "600519.SH", "000858.SZ", "inflation",
    ]
    assert all(r["iteration"] == 6 for r in events)  # 第 5 帧分派批＋1 帧交付
    assert events[0]["envelope"]["payload"] == {
        "id": "600000.SH", "features": {"sentiment": -0.008, "surprise": 0.0},
        "prediction": -0.0016, "version": "linear-v1", "as_of": 2.4,
    }
    assert events[1]["envelope"]["payload"] == {
        "id": "000001.SZ", "features": {"sentiment": 0.534, "surprise": 0.0},
        "prediction": 0.1068, "version": "linear-v1", "as_of": 2.4,
    }
    assert events[2]["envelope"]["payload"] == {
        "id": "600519.SH", "features": {"sentiment": -0.703, "surprise": 0.0},
        "prediction": -0.1406, "version": "linear-v1", "as_of": 2.4,
    }
    assert events[3]["envelope"]["payload"] == {
        "id": "000858.SZ", "features": {"sentiment": -0.164, "surprise": 0.0},
        "prediction": -0.0328, "version": "linear-v1", "as_of": 2.4,
    }
    assert events[4]["envelope"]["payload"] == {
        "id": "inflation", "features": {"sentiment": 0.0, "surprise": 0.0},
        "prediction": 0.0, "version": "linear-v1", "as_of": 2.4,
    }
    assert all(r["envelope"]["ts"] == 2.4 for r in events)


def test_composite_feature_path(full_graph):
    """【feature.ml_inference｜composite 特征路径与双流混批｜正｜R-F04-141】

    22 帧：60 条预测，逐帧计数 {6:5,8:6,10:6,12:6,15:6,17:6,19:5,
    21:11,22:9}（iteration＝投递帧：分派批＋1；末帧 22 分派批 9
    条 run 截止仍 queued 停 22）；21 帧混批（20 帧分派）＝4
    composite 源+7 event 源——composite
    行 features 仅 {composite}，prediction＝0.6×composite：
    000001.SZ -0.180068、000858.SZ 0.562309、600000.SH 0.181822、
    600519.SH -0.564064（as_of 15.6，ts 15.599999999999996）；
    passed 11。
    """
    graph = full_graph
    graph.run(22)
    expected, mirror = _ml_replay(graph)
    assert len(expected) == 60
    events = _assert_events_match(graph, expected)
    assert sum(1 for r in events if r["status"] == "processed") == 51
    assert sum(1 for r in events if r["status"] == "queued") == 9
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["events"] == 60
    assert body.state["passed"] == 11
    per_iter = {}
    for record in events:
        per_iter[record["iteration"]] = per_iter.get(record["iteration"], 0) + 1
    assert per_iter == PER_ITER_22
    first_composite = [
        r for r in events if "composite" in r["envelope"]["payload"]["features"]
    ]
    assert len(first_composite) == 8  # 分派 20/22 帧各 4 条（投递 21/22）
    assert first_composite[0]["envelope"]["payload"] == {
        "id": "000001.SZ", "features": {"composite": -0.300114},
        "prediction": -0.180068, "version": "linear-v1", "as_of": 15.6,
    }
    assert first_composite[0]["envelope"]["ts"] == 15.599999999999996
    assert first_composite[1]["envelope"]["payload"] == {
        "id": "000858.SZ", "features": {"composite": 0.937182},
        "prediction": 0.562309, "version": "linear-v1", "as_of": 15.6,
    }
    assert first_composite[2]["envelope"]["payload"] == {
        "id": "600000.SH", "features": {"composite": 0.303037},
        "prediction": 0.181822, "version": "linear-v1", "as_of": 15.6,
    }
    assert first_composite[3]["envelope"]["payload"] == {
        "id": "600519.SH", "features": {"composite": -0.940106},
        "prediction": -0.564064, "version": "linear-v1", "as_of": 15.6,
    }
    # 21 帧混批（20 帧分派批投递）：composite（流注册序 22）先于
    # feature.event（24）
    mixed = [r for r in events if r["iteration"] == 21]
    assert len(mixed) == 11
    assert all("composite" in r["envelope"]["payload"]["features"] for r in mixed[:4])
    assert all("sentiment" in r["envelope"]["payload"]["features"] for r in mixed[4:])


def test_mid_run_anchor_34f(full_graph):
    """【feature.ml_inference｜34 帧中程锚定｜正｜R-F04-141】

    34 帧：120 条预测、events 120、passed 23；逐帧计数全表
    {6:5..34:9}（iteration＝投递帧；composite 分派 20..34 偶数
    帧各 4 条）；116 条 processed（signal.ranking 消费）＋末帧
    分派批 4 条 queued；与第二源镜像逐位对账。
    """
    graph = full_graph
    graph.run(34)
    expected, mirror = _ml_replay(graph)
    assert len(expected) == 120
    events = _assert_events_match(graph, expected)
    assert sum(1 for r in events if r["status"] == "processed") == 116
    assert sum(1 for r in events if r["status"] == "queued") == 4
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["events"] == 120
    assert body.state["passed"] == 23
    assert body.stats() == {
        "version": "linear-v1", "features": 3, "events": 120, "passed": 23,
    }
    per_iter = {}
    for record in events:
        per_iter[record["iteration"]] = per_iter.get(record["iteration"], 0) + 1
    assert per_iter == PER_ITER_34


def test_single_composite_weight_variant(make_graph):
    """【feature.ml_inference｜单 composite 权重变体（空特征跳过）｜正｜R-F04-141】

    变体 weights {composite: 1.0}：feature.event 载荷不含
    composite → features 全空 → 跳过不出事件（events 只计
    composite 行）；22 帧仅 8 条预测（分派 20/22 帧各 4 条
    composite 源；投递 21 帧 4 条 processed、22 帧分派批 4 条
    queued 停 22），20 帧批预测＝composite
    原值 -0.300114/0.937182/
    0.303037/-0.940106；passed 仍 11（分派组不变）；stats
    features 1。
    """
    dsl = dsl_variant(BODY_ID, params={"weights": {"composite": 1.0}})
    graph = make_graph(dsl=dsl)
    graph.run(22)
    expected, mirror = _ml_replay(graph, weights={"composite": 1.0})
    assert len(expected) == 8
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.weights == {"composite": 1.0}
    assert body.state == mirror
    assert body.state["events"] == 8
    assert body.state["passed"] == 11
    assert body.stats() == {
        "version": "linear-v1", "features": 1, "events": 8, "passed": 11,
    }
    assert [r["envelope"]["payload"]["prediction"] for r in events[:4]] == [
        -0.300114, 0.937182, 0.303037, -0.940106,
    ]
    assert all(
        set(r["envelope"]["payload"]["features"]) == {"composite"}
        for r in events
    )
    assert all(r["iteration"] == 21 for r in events[:4])  # 投递帧
    assert all(r["iteration"] == 22 for r in events[4:])  # 末帧分派批 queued


def test_bias_variant(make_graph):
    """【feature.ml_inference｜偏置变体｜正｜R-F04-141】

    变体 bias 0.5：prediction＝0.2×sentiment+0.2×surprise+0.5——
    首批 0.4984/0.6068/0.3594/0.4672/0.5；state.bias 0.5；与第二
    源（bias=0.5）镜像全等。
    """
    dsl = dsl_variant(BODY_ID, params={"bias": 0.5})
    graph = make_graph(dsl=dsl)
    graph.run(6)
    expected, mirror = _ml_replay(graph, bias=0.5)
    assert len(expected) == 5
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.bias == 0.5
    assert body.state == mirror
    assert body.state["bias"] == 0.5
    assert [r["envelope"]["payload"]["prediction"] for r in events] == [
        0.4984, 0.6068, 0.3594, 0.4672, 0.5,
    ]


def test_negative_weights_allowed(make_graph):
    """【feature.ml_inference｜负权重放行（对照 combiner 拒绝）｜正｜R-F04-141】

    权重约束仅：键名非空/可转 float/非 NaN 非 inf——负权重放行
    （与 factor.combiner 的 value<0 拒绝相反，R-F04-135 对照）；
    变体 weights {sentiment: -1.0}：首批预测＝-sentiment
    0.008/-0.534/0.703/0.164/0.0；features 仅 {sentiment}。
    """
    negative = MLInferenceBody(weights={"composite": -0.5})
    assert negative.weights == {"composite": -0.5}
    assert negative.state["weights"] == {"composite": -0.5}
    dsl = dsl_variant(BODY_ID, params={"weights": {"sentiment": -1.0}})
    graph = make_graph(dsl=dsl)
    graph.run(6)
    expected, mirror = _ml_replay(graph, weights={"sentiment": -1.0})
    assert len(expected) == 5
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert [r["envelope"]["payload"]["prediction"] for r in events] == [
        0.008, -0.534, 0.703, 0.164, 0.0,
    ]
    assert all(
        set(r["envelope"]["payload"]["features"]) == {"sentiment"}
        for r in events
    )


def test_validation_errors(make_graph):
    """【feature.ml_inference｜参数校验｜反｜R-F04-141】

    直接构造：权重表非映射/空映射、权重不可转 float、空键名/
    NaN/inf、偏置不可转 float/NaN、版本空串各自拒绝；负权重放
    行。DSL 变体：工厂包装 "模型推理 feature.ml_inference 配置
    非法: %s"。
    """
    with pytest.raises(ValueError, match=r"模型权重表必须是非空映射: \[\]"):
        MLInferenceBody(weights=[])
    with pytest.raises(ValueError, match=r"模型权重表必须是非空映射: \{\}"):
        MLInferenceBody(weights={})
    with pytest.raises(ValueError, match=r"模型权重必须可转 float: 'x'"):
        MLInferenceBody(weights={"composite": "x"})
    with pytest.raises(ValueError, match=r"模型权重配置非法: \('', 0.5\)"):
        MLInferenceBody(weights={"": 0.5})
    with pytest.raises(ValueError, match=r"模型权重配置非法: \('composite', nan\)"):
        MLInferenceBody(weights={"composite": math.nan})
    with pytest.raises(ValueError, match=r"模型权重配置非法: \('composite', inf\)"):
        MLInferenceBody(weights={"composite": math.inf})
    with pytest.raises(ValueError, match=r"偏置必须可转 float: 'x'"):
        MLInferenceBody(bias="x")
    with pytest.raises(ValueError, match=r"偏置配置非法: nan"):
        MLInferenceBody(bias=math.nan)
    with pytest.raises(ValueError, match=r"模型版本不能为空"):
        MLInferenceBody(version="")
    with pytest.raises(
        ConfigError,
        match=r"模型推理 feature.ml_inference 配置非法: 模型权重表必须是非空映射: 'x'",
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"weights": "x"}))
    with pytest.raises(
        ConfigError,
        match=r"模型推理 feature.ml_inference 配置非法: 偏置必须可转 float: 'x'",
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"bias": "x"}))
    with pytest.raises(
        ConfigError,
        match=r"模型推理 feature.ml_inference 配置非法: 模型版本不能为空",
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"version": ""}))


def test_long_run_second_source_60f(full_graph):
    """【feature.ml_inference｜60 帧长跑全量第二源｜合｜R-F04-141】

    60 帧：251 条预测（composite 源 84+event 源 167）全部
    processed（signal.ranking 消费）；events 251、passed 49；
    composite 源分派 21 个帧各 4
    条（20..34 偶数、35..59 奇数——34 帧后移位）；逐帧计数全表
    30 键；末条 seq 6038＝000001.SZ dividend 情绪 0.5→prediction
    0.1、as_of 67.2；与第二源镜像逐位对账。
    """
    graph = full_graph
    graph.run(60)
    expected, mirror = _ml_replay(graph)
    assert len(expected) == 251
    events = _assert_events_match(graph, expected)
    assert all(r["status"] == "processed" for r in events)  # 60 帧内全部跨帧交付
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["events"] == 251
    assert body.state["passed"] == 49
    assert body.stats() == {
        "version": "linear-v1", "features": 3, "events": 251, "passed": 49,
    }
    composite_sourced = [
        r for r in events
        if "composite" in r["envelope"]["payload"]["features"]
    ]
    sentiment_sourced = [
        r for r in events
        if "sentiment" in r["envelope"]["payload"]["features"]
    ]
    assert len(composite_sourced) == 84
    assert len(sentiment_sourced) == 167
    comp_per_iter = {}
    for record in composite_sourced:
        comp_per_iter[record["iteration"]] = comp_per_iter.get(record["iteration"], 0) + 1
    assert comp_per_iter == {it: 4 for it in COMPOSITE_ITERATIONS}
    per_iter = {}
    for record in events:
        per_iter[record["iteration"]] = per_iter.get(record["iteration"], 0) + 1
    assert per_iter == PER_ITER_60
    last = events[-1]
    assert last["seq"] == 6333  # 任务 11 重锚（R1）：pool.delta 经 delay1 转发产 pool.delta.delay 新事件，60 帧内全局 store seq 位移 +295（旧值 6038＝任务 10 时值；6038+295=6333；见 task11/pool-and-259.md）
    assert last["envelope"]["payload"] == {
        "id": "000001.SZ", "features": {"sentiment": 0.5, "surprise": 0.0},
        "prediction": 0.1, "version": "linear-v1", "as_of": 67.2,
    }


def test_determinism_replay(full_graph, make_graph):
    """【feature.ml_inference｜确定性复跑等价｜合｜R-F04-141】

    同 DSL 同 seed 复跑 20 帧全状态摘要（StateStore.digest）一致
    （R-F01-071 快照复放等价；GR-LIFECYCLE 状态生命周期确定
    性）。
    """
    graph = full_graph
    graph.run(20)
    other = make_graph()
    other.run(20)
    assert replay_digest(make_graph, BUSINESS_DSL, 20) == other.digest()
    assert graph.digest() == other.digest()
