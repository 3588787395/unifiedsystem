# -*- coding: utf-8 -*-
"""feature.event（事件特征）统一体完整测试——B04 factor 域。

r_specific：R-F04-140（事件特征：公告/另类/宏观三类统一抽取——
CA 按动作查情绪表 dividend +0.5/split +0.2/delisting -1.0、另类以
score 为情绪、宏观对滚动历史 (value-mean)/std 超预期且 std<=1e-12
或首见记 0、历史窗口定长截断、type/label/surprise/sentiment/as_of
字段约定）。

§1 真实配置：BUSINESS_DSL 节点 feature.event（params
    {history_window 12}，subscribe [data.corporate_action, data.alt,
    data.macro]，produce feature.event；下游消费者
    feature.ml_inference 与 signal.event_driven——非悬空流）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）——三流
    独立分派（每帧×流一次 _run，passed 即分派组数）；宏观 4 指标
    轮转（inflation→pmi→fx→rate），每指标第 3 值起超预期非零；
    CA 事件 announced/effective 成对、动作覆盖
    dividend/split/delisting；首批 5 条投递于 5 帧（as_of 2.4）。
§3 功能面：DSL 实例与初态、首批探针标定常数（另类标签
    neutral/positive/negative）、CA 情绪表全覆盖、宏观超预期激活
    常数、34 帧中程锚定、history_window=2 截断变体、仅订阅
    data.alt 的旁路变体、窗口校验（反）、60 帧长跑全量第二源、
    确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（CA/另类/宏观三分支、
_surprise 先算后入列定长截断、六位 round、passed 每帧×流 +1）从
三流 processed 记录（按（投递帧,流注册序,seq）分派序）独立复算；
绝不 import 引擎或族库求期望。
"""

import pytest

from bodies.business import EventFeatureBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "feature.event"
WINDOW = 12
SUBSCRIBES = ["data.corporate_action", "data.alt", "data.macro"]
CA_SENTIMENT = {"dividend": 0.5, "split": 0.2, "delisting": -1.0}
CONSUMERS = {"feature.ml_inference", "signal.event_driven"}

# 流注册序（引擎帧内分派序）：alt(16) → macro(17) → ca(18)
_STREAM_INDEX = {s["name"]: i for i, s in enumerate(BUSINESS_DSL["streams"])}


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _surprise_second(state, indicator, value, window):
    """第二源镜像：先对既有序列算 (v-mean)/std（std<=1e-12 或空记 0），
    再入列并定长截断。"""
    series = state["history"].setdefault(indicator, [])
    surprise = 0.0
    if series:
        mean = sum(series) / len(series)
        variance = sum((item - mean) ** 2 for item in series) / len(series)
        std = variance ** 0.5
        if std > 1e-12:
            surprise = (value - mean) / std
    series.append(float(value))
    if len(series) > window:
        del series[: len(series) - window]
    return surprise


def _event_feature_replay(graph, window=WINDOW, subscribes=SUBSCRIBES):
    """第二源：按引擎分派序独立复算全部 feature.event 事件与终态。

    passed 每次 _run 调用（帧×流）+1；CA 查情绪表、另类取 score、
    宏观算超预期；payload 六位 round。
    """
    records = []
    for kind in subscribes:
        records.extend(
            r for r in graph.trace_events(kind=kind) if r["status"] == "processed"
        )
    groups = {}
    for record in records:
        groups.setdefault((record["iteration"], record["kind"]), []).append(record)
    state = {
        "history_window": window, "sentiment": dict(CA_SENTIMENT),
        "history": {}, "events": 0, "passed": 0,
    }
    expected = []
    for frame, kind in sorted(groups, key=lambda g: (g[0], _STREAM_INDEX[g[1]])):
        for record in sorted(groups[(frame, kind)], key=lambda r: r["seq"]):
            payload = record["envelope"]["payload"]
            ts = float(record["envelope"]["ts"])
            if kind == "data.corporate_action":
                action = str(payload.get("action") or "")
                label = action
                sentiment = float(state["sentiment"].get(action, 0.0))
                surprise = 0.0
                subject = str(payload.get("id") or record["subject"])
            elif kind == "data.alt":
                label = str(payload.get("label") or "")
                sentiment = float(payload.get("score", 0.0) or 0.0)
                surprise = 0.0
                subject = str(payload.get("id") or record["subject"])
            else:  # data.macro
                indicator = str(payload.get("indicator") or record["subject"])
                value = float(payload.get("value", 0.0) or 0.0)
                label = indicator
                sentiment = 0.0
                surprise = _surprise_second(state, indicator, value, window)
                subject = indicator
            state["events"] += 1
            expected.append({
                "payload": {
                    "id": subject, "type": kind, "label": label,
                    "surprise": _r(surprise), "sentiment": _r(sentiment),
                    "as_of": _r(ts),
                },
                "subject": subject, "ts": ts,
            })
        state["passed"] += 1
    return expected, state


def _assert_events_match(graph, expected):
    """实际 feature.event 事件与第二源期望逐位对账（双消费者流）。"""
    actual = graph.events_of_body(BODY_ID, "feature.event")
    assert len(actual) == len(expected)
    for record, want in zip(actual, expected):
        assert record["envelope"]["payload"] == want["payload"]
        assert record["subject"] == want["subject"]
        assert record["envelope"]["ts"] == want["ts"]
        assert record["envelope"]["meta"] == {"body": BODY_ID}
        assert record["kind"] == "feature.event"
        if record["status"] == "processed":
            assert set(record["bodies"]) == CONSUMERS
        else:
            assert record["bodies"] == []
    return actual


def test_dsl_instance_and_wiring(full_graph):
    """【feature.event｜DSL 实例与初态｜正｜R-F04-140】

    真实配置实例：params {history_window 12}、subscribe 三流、produce
    feature.event（非悬空：feature.ml_inference 与
    signal.event_driven 双消费者）；初态五键（含 CA 情绪表副本）；
    stats 零；out_kinds=[feature.event]。
    """
    node = _node()
    assert node["type"] == "event_feature"
    assert node["params"] == {"history_window": 12}
    assert node["subscribe"] == SUBSCRIBES
    assert node["produce"] == ["feature.event"]
    graph = full_graph
    body = graph.body(BODY_ID)
    assert isinstance(body, EventFeatureBody)
    assert body.history_window == 12
    assert body.out_kinds == ["feature.event"]
    assert body.state == {
        "history_window": 12, "sentiment": dict(CA_SENTIMENT),
        "history": {}, "events": 0, "passed": 0,
    }
    assert body.state["sentiment"] is not EventFeatureBody.CA_SENTIMENT  # 副本
    assert body.stats() == {
        "history_window": 12, "indicators": 0, "events": 0, "passed": 0,
    }
    assert set(graph.engine.subscription_table["feature.event"]) == CONSUMERS


def test_first_batch_probe(full_graph):
    """【feature.event｜首批探针标定常数｜正｜R-F04-140】

    6 帧：首批 5 条（另类 4+宏观 1）投递于 5 帧（as_of/ts 2.4）——
    另类标签 neutral/positive/negative/negative、情绪
    -0.008/0.534/-0.703/-0.164；宏观 inflation 首见 surprise 0；
    次批 6 条（另类 4+pmi+首条 CA dividend 000001.SZ 情绪 0.5）；
    状态与第二源镜像全等（history {inflation: [0.02643],
    pmi: [50.608]}、events 11、passed 5）。
    """
    graph = full_graph
    graph.run(6)
    expected, mirror = _event_feature_replay(graph)
    assert len(expected) == 11
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["history"] == {"inflation": [0.02643], "pmi": [50.608]}
    assert body.state["events"] == 11
    assert body.state["passed"] == 5
    first = events[:5]
    assert [r["subject"] for r in first] == [
        "600000.SH", "000001.SZ", "600519.SH", "000858.SZ", "inflation",
    ]
    assert first[0]["envelope"]["payload"] == {
        "id": "600000.SH", "type": "data.alt", "label": "neutral",
        "surprise": 0.0, "sentiment": -0.008, "as_of": 2.4,
    }
    assert first[1]["envelope"]["payload"] == {
        "id": "000001.SZ", "type": "data.alt", "label": "positive",
        "surprise": 0.0, "sentiment": 0.534, "as_of": 2.4,
    }
    assert first[2]["envelope"]["payload"] == {
        "id": "600519.SH", "type": "data.alt", "label": "negative",
        "surprise": 0.0, "sentiment": -0.703, "as_of": 2.4,
    }
    assert first[3]["envelope"]["payload"] == {
        "id": "000858.SZ", "type": "data.alt", "label": "negative",
        "surprise": 0.0, "sentiment": -0.164, "as_of": 2.4,
    }
    assert first[4]["envelope"]["payload"] == {
        "id": "inflation", "type": "data.macro", "label": "inflation",
        "surprise": 0.0, "sentiment": 0.0, "as_of": 2.4,
    }
    assert all(r["envelope"]["ts"] == 2.4 for r in first)
    second = events[5:]
    assert [r["envelope"]["payload"]["type"] for r in second] == [
        "data.alt", "data.alt", "data.alt", "data.alt",
        "data.macro", "data.corporate_action",
    ]
    assert second[-1]["envelope"]["payload"] == {
        "id": "000001.SZ", "type": "data.corporate_action",
        "label": "dividend", "surprise": 0.0, "sentiment": 0.5,
        "as_of": 4.8,
    }


def test_ca_sentiment_coverage(full_graph):
    """【feature.event｜CA 情绪表全覆盖｜正｜R-F04-140】

    60 帧：28 条 CA 特征覆盖三动作 {dividend 12, split 8,
    delisting 8}——首条 dividend（000001.SZ，情绪 0.5，as_of 4.8）、
    首条 split（000858.SZ，0.2，as_of 20.4）、首条 delisting
    （000858.SZ，-1.0，as_of 38.4）；CA 特征 surprise 恒 0。
    """
    graph = full_graph
    graph.run(60)
    expected, mirror = _event_feature_replay(graph)
    _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    ca_feats = [
        r for r in expected
        if r["payload"]["type"] == "data.corporate_action"
    ]
    assert len(ca_feats) == 28
    actions = {}
    for row in ca_feats:
        actions.setdefault(row["payload"]["label"], []).append(row)
    assert {k: len(v) for k, v in actions.items()} == {
        "dividend": 12, "split": 8, "delisting": 8,
    }
    assert actions["dividend"][0]["payload"] == {
        "id": "000001.SZ", "type": "data.corporate_action",
        "label": "dividend", "surprise": 0.0, "sentiment": 0.5,
        "as_of": 4.8,
    }
    assert actions["split"][0]["payload"] == {
        "id": "000858.SZ", "type": "data.corporate_action",
        "label": "split", "surprise": 0.0, "sentiment": 0.2,
        "as_of": 20.4,
    }
    assert actions["delisting"][0]["payload"] == {
        "id": "000858.SZ", "type": "data.corporate_action",
        "label": "delisting", "surprise": 0.0, "sentiment": -1.0,
        "as_of": 38.4,
    }
    assert all(row["payload"]["surprise"] == 0.0 for row in ca_feats)


def test_macro_surprise_activation(full_graph):
    """【feature.event｜宏观超预期激活常数｜正｜R-F04-140】

    60 帧：29 条宏观特征（4 指标轮转 inflation 8、pmi/fx/rate 各 7）
    ——每指标前 2 值 surprise 0（首见、单值 std=0），第 3 值起非零共
    21 条；首批激活常数：inflation 1.35426（as_of 22.8）、pmi
    -0.375（25.2）、fx -0.596396（27.6）、rate -0.613139（30.0）；
    宏观特征 sentiment 恒 0。
    """
    graph = full_graph
    graph.run(60)
    expected, mirror = _event_feature_replay(graph)
    _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert {k: len(v) for k, v in body.state["history"].items()} == {
        "inflation": 8, "pmi": 7, "fx": 7, "rate": 7,
    }
    macro_feats = [
        r for r in expected if r["payload"]["type"] == "data.macro"
    ]
    assert len(macro_feats) == 29
    nonzero = [r for r in macro_feats if r["payload"]["surprise"] != 0.0]
    assert len(nonzero) == 21
    first_nonzero = {}
    for row in nonzero:
        first_nonzero.setdefault(row["payload"]["label"], row["payload"])
    assert first_nonzero["inflation"] == {
        "id": "inflation", "type": "data.macro", "label": "inflation",
        "surprise": 1.35426, "sentiment": 0.0, "as_of": 22.8,
    }
    assert first_nonzero["pmi"]["surprise"] == -0.375
    assert first_nonzero["pmi"]["as_of"] == 25.2
    assert first_nonzero["fx"]["surprise"] == -0.596396
    assert first_nonzero["fx"]["as_of"] == 27.6
    assert first_nonzero["rate"]["surprise"] == -0.613139
    assert first_nonzero["rate"]["as_of"] == 30.0
    assert all(r["payload"]["sentiment"] == 0.0 for r in macro_feats)


def test_mid_run_state_anchor_34f(full_graph):
    """【feature.event｜34 帧中程状态锚定｜正｜R-F04-140】

    34 帧：events 95、passed 44（16 另类帧+16 宏观帧+12 公告帧组）；
    history 四指标各 4 值（inflation 0.02643 起、pmi 50.608 起、fx
    6.2184 起、rate 0.04112 起）；与第二源镜像逐位对账。
    """
    graph = full_graph
    graph.run(34)
    expected, mirror = _event_feature_replay(graph)
    assert len(expected) == 95
    _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["history"] == {
        "inflation": [0.02643, 0.01305, 0.0288, 0.00357],
        "pmi": [50.608, 51.44, 50.868, 49.58],
        "fx": [6.2184, 6.9399, 6.364, 7.209],
        "rate": [0.04112, 0.04934, 0.04271, 0.03716],
    }
    assert body.state["events"] == 95
    assert body.state["passed"] == 44
    assert body.stats() == {
        "history_window": 12, "indicators": 4, "events": 95, "passed": 44,
    }


def test_window_variant(make_graph):
    """【feature.event｜history_window=2 截断变体｜正｜R-F04-140】

    变体 history_window=2：序列定长 2——inflation 第 3 值 0.0288 入列
    后截断为 [0.01305, 0.0288]；超预期仍按入列前序列计算（第 3 值
    surprise=1.35426 与基线一致）；状态与第二源（window=2）全等。
    """
    dsl = dsl_variant(BODY_ID, params={"history_window": 2})
    graph = make_graph(dsl=dsl)
    graph.run(26)
    expected, mirror = _event_feature_replay(graph, window=2)
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.history_window == 2
    assert body.state == mirror
    assert body.state["history_window"] == 2
    assert all(len(v) <= 2 for v in body.state["history"].values())
    assert body.state["history"]["inflation"] == [0.01305, 0.0288]
    infl = [r for r in events if r["envelope"]["payload"]["label"] == "inflation"]
    assert [r["envelope"]["payload"]["surprise"] for r in infl] == [
        0.0, 0.0, 1.35426,
    ]


def test_alt_only_variant(make_graph):
    """【feature.event｜仅订阅 data.alt 的旁路变体｜正｜R-F04-140】

    变体 subscribe=[data.alt]：宏观/公告旁路——history 恒空、零宏观
    超预期、零 CA 情绪特征；仅另类特征流出；passed=另类分派组数；
    与第二源（单流）镜像全等。
    """
    dsl = dsl_variant(BODY_ID, subscribe=["data.alt"])
    graph = make_graph(dsl=dsl)
    graph.run(13)
    body = graph.body(BODY_ID)
    assert body.subscribe == ["data.alt"]
    expected, mirror = _event_feature_replay(
        graph, subscribes=["data.alt"]
    )
    assert len(expected) == 20  # 5 个另类批 × 4
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["history"] == {}
    assert all(r["envelope"]["payload"]["type"] == "data.alt" for r in events)
    assert body.state["passed"] == 5


def test_validation_errors(make_graph):
    """【feature.event｜窗口校验｜反｜R-F04-140】

    直接构造：int() 后 <=0 → "历史窗口必须为正整数: %r"（无前缀）；
    负小数 int 截断到 0 同样拒绝；2.9 → 2 放行。DSL 变体：str/0/
    2.9/True 全部走工厂前置校验 "历史窗口必须是正整数:
    feature.event（got %r）"。
    """
    with pytest.raises(ValueError, match=r"历史窗口必须为正整数: 0"):
        EventFeatureBody(history_window=0)
    with pytest.raises(ValueError, match=r"历史窗口必须为正整数: -2"):
        EventFeatureBody(history_window=-2)
    with pytest.raises(ValueError, match=r"历史窗口必须为正整数: -0.5"):
        EventFeatureBody(history_window=-0.5)
    coerced = EventFeatureBody(history_window=2.9)  # int() 强制转换
    assert coerced.history_window == 2
    for bad, rendered in (("x", "'x'"), (0, "0"), (2.9, "2.9"), (True, "True")):
        with pytest.raises(
            ConfigError,
            match=r"历史窗口必须是正整数: feature.event（got %s）" % rendered,
        ):
            make_graph(dsl=dsl_variant(BODY_ID, params={"history_window": bad}))


def test_long_run_second_source_60f(full_graph):
    """【feature.event｜60 帧长跑全量第二源｜合｜R-F04-140】

    60 帧：173 条特征（167 processed+6 queued）；events 173、
    passed 80（29 另类+29 宏观+22 公告分派组）；history 定长 12 内
    （inflation 8、pmi/fx/rate 7）；末条 CA dividend as_of 69.6；
    与第二源镜像逐位对账；processed 记录双消费者。
    """
    graph = full_graph
    graph.run(60)
    expected, mirror = _event_feature_replay(graph)
    assert len(expected) == 173
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["history"] == {
        "inflation": [0.02643, 0.01305, 0.0288, 0.00357, 0.0132,
                      0.00132, 0.00618, 0.00891],
        "pmi": [50.608, 51.44, 50.868, 49.58, 50.884, 51.112, 48.232],
        "fx": [6.2184, 6.9399, 6.364, 7.209, 6.0728, 6.8099, 6.1222],
        "rate": [0.04112, 0.04934, 0.04271, 0.03716, 0.03023, 0.03017,
                 0.03887],
    }
    assert body.state["events"] == 173
    assert body.state["passed"] == 80
    assert body.stats() == {
        "history_window": 12, "indicators": 4, "events": 173, "passed": 80,
    }
    processed = [r for r in events if r["status"] == "processed"]
    queued = [r for r in events if r["status"] == "queued"]
    assert len(processed) == 167
    assert len(queued) == 6
    assert queued[-1]["envelope"]["payload"]["as_of"] == 69.6
    assert queued[-1]["envelope"]["payload"]["label"] == "dividend"


def test_determinism_replay(full_graph, make_graph):
    """【feature.event｜确定性复跑等价｜合｜R-F04-140】

    同 DSL 同 seed 复跑 20 帧全状态摘要（StateStore.digest）一致
    （R-F01-071 快照复放等价；GR-LIFECYCLE 状态生命周期确定性）。
    """
    graph = full_graph
    graph.run(20)
    other = make_graph()
    other.run(20)
    assert replay_digest(make_graph, BUSINESS_DSL, 20) == other.digest()
    assert graph.digest() == other.digest()
