# -*- coding: utf-8 -*-
"""alt_source（另类数据源）统一体完整测试——B01 data 域 1/9。

r_specific：R-F04-114（另类数据接入：score/label/version/confidence）。
通用池 GR-DOMAIN-data（R-F02-012/013/077/139/168/232/305/424、R-F05-239、
R-F10-009）由本文件 harness 级断言承载（真实引擎装配/事件溯源/流统计/
状态摘要/确定性复跑，见 test_full_graph_normal_path 与
test_downstream_propagation_and_determinism）。

§1 真实配置：BUSINESS_DSL 实例节点 data.alt_source
    （params={"version": "alt-v1", "confidence": 0.8}）。
§2 全系统上下文：真实 95 体图全量运行，链路
    market.session → data.alt_source → data.alt → 下游订阅者。
§3 功能面：params(symbols/version/confidence)、输入 market.session、
    输出 data.alt、自由功能 _score/_label_of、状态 events/passed。
"""
import hashlib

import pytest

from bodies.business import AltDataSourceBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

SYMBOLS = ("600000.SH", "000001.SZ", "600519.SH", "000858.SZ")

# 探针标定（seed=7，step=1.2，10 帧＝4 会话，batch=0）：sha256 第二源核对值
EXPECTED_SCORES_BATCH0 = {
    "600000.SH": -0.008,
    "000001.SZ": 0.534,
    "600519.SH": -0.703,
    "000858.SZ": -0.164,
}


def _score_of(symbol, batch):
    """第二源独立重算（R-F04-114 确定性合成契约，非导入被测私有方法）。"""
    digest = int(
        hashlib.sha256(("%s/%d" % (symbol, batch)).encode("utf-8")).hexdigest()[:8],
        16,
    )
    return round(digest % 2000 / 1000.0 - 1.0, 6)


def _label_of(score):
    if score > 0.15:
        return "positive"
    if score < -0.15:
        return "negative"
    return "neutral"


def _node(dsl=BUSINESS_DSL):
    for node in dsl.get("bodies") or []:
        if node.get("id") == "data.alt_source":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 data.alt_source 节点")


def test_dsl_instance_and_wiring(full_graph):
    """【alt_source｜DSL 实例与装配｜正｜R-F04-114】

    真实配置实例：DSL 节点 params 与文档口径一致（version=alt-v1、
    confidence=0.8）；编译后引擎 95 体真实装配，订阅/产出流接线正确，
    初始状态零事件。
    """
    node = _node()
    assert node["params"] == {"version": "alt-v1", "confidence": 0.8}
    assert node["subscribe"] == ["market.session"]
    assert node["produce"] == ["data.alt"]
    graph = full_graph
    body = graph.body("data.alt_source")
    assert isinstance(body, AltDataSourceBody)
    assert body.subscribe == ["market.session"]
    assert body.produce == ["data.alt"]
    assert "data.alt_source" in graph.engine.subscription_table["market.session"]
    assert set(body.state["symbols"]) == set(SYMBOLS)
    assert body.state["version"] == "alt-v1"
    assert body.state["confidence"] == 0.8
    assert body.state["events"] == 0 and body.state["passed"] == 0
    stats = body.stats()
    assert stats == {
        "symbols": 4, "version": "alt-v1", "confidence": 0.8,
        "events": 0, "passed": 0,
    }


def test_full_graph_normal_path(full_graph):
    """【alt_source｜全图常态链路｜正｜R-F04-114】

    10 帧＝4 会话：每会话每标的一条 data.alt（16 条）；score/label 与
    sha256 第二源重算一致并命中探针标定值；as_of=会话 ts（防前视）；
    version/confidence 逐事件携带；状态计数 16。
    """
    graph = full_graph
    frames = graph.run(10)
    assert len(frames) == 10 and all(f["graph_version"] == "v1" for f in frames)
    events = graph.events_of_body("data.alt_source", "data.alt")
    assert len(events) == 16
    payloads = graph.payloads("data.alt")
    assert len(payloads) == 16
    for record in events:
        payload = record["envelope"]["payload"]
        symbol = payload["id"]
        score = _score_of(symbol, 0)  # batch = index//24 = 0（index 1-4）
        assert payload["score"] == score
        assert payload["label"] == _label_of(score)
        assert payload["version"] == "alt-v1"
        assert payload["confidence"] == 0.8
        assert record["envelope"]["meta"]["body"] == "data.alt_source"
        assert record["status"] == "processed"
    # 探针标定锚点（batch=0 四标的分数与标签）
    for symbol, expected in EXPECTED_SCORES_BATCH0.items():
        assert _score_of(symbol, 0) == expected
        first = next(p for p in payloads if p["id"] == symbol)
        assert first["score"] == expected
        assert first["label"] == _label_of(expected)
    body = graph.body("data.alt_source")
    assert body.state["events"] == 16 and body.state["passed"] == 16
    assert graph.pushed("data.alt") == 16
    assert graph.stream_stats("data.alt")["depth"] == 0  # 下游已消费


def test_score_and_label_free_functions():
    """【alt_source｜自由功能 _score/_label_of｜正｜R-F04-114】

    score 确定性（同输入同值）且落 [-1,1)；label 三档边界：>0.15 正、
    <-0.15 负、区间内中性（含恰 0.15/-0.15）。
    """
    assert AltDataSourceBody._score("600000.SH", 0) == AltDataSourceBody._score("600000.SH", 0)
    assert AltDataSourceBody._score("600000.SH", 0) != AltDataSourceBody._score("600000.SH", 1)
    for batch in range(5):
        for symbol in SYMBOLS:
            assert -1.0 <= AltDataSourceBody._score(symbol, batch) < 1.0
    assert AltDataSourceBody._label_of(0.151) == "positive"
    assert AltDataSourceBody._label_of(0.15) == "neutral"
    assert AltDataSourceBody._label_of(0.0) == "neutral"
    assert AltDataSourceBody._label_of(-0.15) == "neutral"
    assert AltDataSourceBody._label_of(-0.151) == "negative"


def test_version_confidence_params_variant(make_graph):
    """【alt_source｜参数面 version/confidence｜正｜R-F04-114】

    DSL 变体仅改被聚焦节点（整图照跑）：version=alt-v2、confidence=0.55
    逐事件透传并进入状态与统计。
    """
    dsl = dsl_variant("data.alt_source", params={"version": "alt-v2", "confidence": 0.55})
    graph = make_graph(dsl=dsl)
    graph.run(8)  # 3 会话已交付
    events = graph.events_of_body("data.alt_source", "data.alt")
    assert len(events) == 12
    for record in events:
        payload = record["envelope"]["payload"]
        assert payload["version"] == "alt-v2"
        assert payload["confidence"] == 0.55
    body = graph.body("data.alt_source")
    assert body.state["version"] == "alt-v2"
    assert body.state["confidence"] == 0.55
    assert body.stats()["version"] == "alt-v2"


@pytest.mark.parametrize("bad_confidence", [1.5, -0.1])
def test_confidence_out_of_range_rejected(make_graph, bad_confidence):
    """【alt_source｜confidence 越界｜反｜R-F04-114】

    confidence 超出 [0,1] 整图编译即拒（ConfigError，配置期失败，
    不进入运行期）。
    """
    dsl = dsl_variant("data.alt_source", params={"confidence": bad_confidence})
    with pytest.raises(ConfigError, match="置信度必须在"):
        make_graph(dsl=dsl)


def test_confidence_none_falls_back_to_default(make_graph):
    """【alt_source｜confidence 未设回退缺省｜正｜R-F04-114】

    params.confidence=None＝未配置（工厂 `params.get("confidence") is not None`
    判定）→ 缺省 0.8 逐事件携带（设计如此，非非法值）。
    """
    dsl = dsl_variant("data.alt_source", params={"confidence": None})
    graph = make_graph(dsl=dsl)
    graph.run(8)  # 3 会话已交付
    events = graph.events_of_body("data.alt_source", "data.alt")
    assert len(events) == 12
    for record in events:
        assert record["envelope"]["payload"]["confidence"] == 0.8
    assert graph.body("data.alt_source").state["confidence"] == 0.8


@pytest.mark.parametrize("bad_confidence", ["high"])
def test_confidence_non_numeric_rejected(make_graph, bad_confidence):
    """【alt_source｜confidence 非数值｜反｜R-F04-114】

    confidence 非数值整图编译即拒（ConfigError）。
    """
    dsl = dsl_variant("data.alt_source", params={"confidence": bad_confidence})
    with pytest.raises(ConfigError, match="置信度必须是数值"):
        make_graph(dsl=dsl)


@pytest.mark.parametrize("bad_symbols", [[], [" "]])
def test_symbols_validation_rejected(make_graph, bad_symbols):
    """【alt_source｜symbols 空表/空白项｜反｜R-F04-114】

    标的列表空或含空白项整图编译即拒（ConfigError）。
    """
    dsl = dsl_variant("data.alt_source", params={"symbols": bad_symbols})
    with pytest.raises(ConfigError, match="另类数据标的列表"):
        make_graph(dsl=dsl)


def test_quiet_before_first_session(full_graph):
    """【alt_source｜首会话前静默｜反｜R-F04-114】

    1 帧（无会话，日历第 2 帧才发 market.session）：零输出、零状态，
    空批不产空事件。
    """
    graph = full_graph
    graph.run(1)
    assert graph.events_of_body("data.alt_source", "data.alt") == []
    assert graph.pushed("data.alt") == 0
    body = graph.body("data.alt_source")
    assert body.state["events"] == 0 and body.state["passed"] == 0


def test_downstream_propagation_and_determinism(full_graph, make_graph):
    """【alt_source｜下游传播与确定性复跑｜合｜R-F04-114】

    data.alt 事件真实投递订阅者 {data.snapshotter, feature.event}（trace
    bodies＝引擎订阅表）；快照器版本随另类流推进；复跑等价（R-F01-071
    全状态摘要）＋ B01 批基线摘要锚点。
    """
    graph = full_graph
    graph.run(10)
    events = graph.events_of_body("data.alt_source", "data.alt")
    subscribers = set(graph.engine.subscription_table["data.alt"])
    assert subscribers == {"data.snapshotter", "feature.event"}
    for record in events:
        assert set(record["bodies"]) == subscribers
        assert record["status"] == "processed"
    # 下游状态推进：快照器累计另类流计数 16；版本 26（G8 清洗
    # 观测批并入快照器，任务 10 重锚）
    snapshotter = graph.body("data.snapshotter")
    assert snapshotter.state["sources"]["data.alt"]["count"] == 16
    assert snapshotter.state["version"] == 26
    # 确定性复跑等价（观测点③）＋探针标定基线（B01 批锚点；任务 10
    # 重锚——G8 清洗观测流入快照器后实测；任务 11 重锚 R1——
    # pool.resident.delay1 环延迟体＋pool.delta.delay 流入图后实测；
    # 旧值 4ebbcbc390481e5add5f84d0cb667d0fed0d12516ae52057a9dd7a0fd09bda88）
    baseline = "1adc0e54ecdd7b8e1f70fd3fded7fe6e8c410828a929779372d13d717d9cae7b"
    assert replay_digest(make_graph, BUSINESS_DSL, 10) == graph.digest()
    assert graph.digest() == baseline
