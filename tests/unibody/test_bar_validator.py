# -*- coding: utf-8 -*-
"""bar_validator（Bar 校验）统一体完整测试——B02 clean 域 2/13。

r_specific：无专属条款——r_general 池（GR-UNIBODY/GR-ENGINE/GR-STREAM/
    GR-LIFECYCLE/GR-VALIDATE/GR-TELEMETRY/GR-PERF/GR-STRUCT/
    GR-DOMAIN-clean）承载；用例标注取 GR-DOMAIN-clean 池
    （R-F04-120 校验、R-F10-010 统一体）＋GR-STREAM。

§1 真实配置：BUSINESS_DSL 实例节点 clean.bar_validator（type
    bar_validator、无 params——工厂 _factory_bar_validator 不读参数）；
    订阅 market.bar.aligned（DSL 覆盖类缺省 market.bar.routed）、
    产出 market.bar.clean。
§2 全系统上下文：真实 95 体图全量运行，链路
    market.bar.aligned → clean.bar_validator → market.bar.clean
    → 12 个真实下游（复权/热点复合体＋因子/风险/组合/执行/持仓）。
§3 功能面：非法 Bar 丢弃并计数（high<low、非正 high/low/close/volume、
    None/缺字段强转失败）、合法 Bar 原样转发（payload 不加键）、
    subject 兜底、状态 checked/valid/dropped、工厂零校验。
"""
import pytest

from bodies.business import BarValidatorBody
from config.business_graph import BUSINESS_DSL
from conftest import dsl_variant, replay_digest

CLEAN_SUBSCRIBERS = {
    "clean.bar_adjuster",
    "clean.hotspot",
    "factor.momentum",
    "factor.volatility",
    "factor.ic_tracker",
    "risk.liquidity",
    "risk.correlation",
    "exec.vwap",
    "exec.pov",
    "portfolio.weights",
    "portfolio.optimizer",
    "position.book",
}

CONTROL = {
    "id": "CTRL.SYM",
    "open": 100.0,
    "high": 101.0,
    "low": 99.0,
    "close": 100.5,
    "volume": 1000.0,
}

# 反例：单字段破坏（其余字段继承 CTRL）；全部为可安全注入对齐流的载荷
EVIL_CASES = [
    pytest.param({"high": 98.0}, id="high_below_low"),
    pytest.param({"high": 0.0}, id="zero_high"),
    pytest.param({"low": 0.0}, id="zero_low"),
    pytest.param({"close": -1.0}, id="negative_close"),
    pytest.param({"volume": 0.0}, id="zero_volume"),
    pytest.param({"close": None}, id="none_close"),
    pytest.param({"volume": None}, id="none_volume"),
    pytest.param({"high": None}, id="none_high"),
]


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "clean.bar_validator":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 clean.bar_validator 节点")


def test_dsl_instance_and_wiring(full_graph):
    """【bar_validator｜DSL 实例与装配｜合｜GR-DOMAIN-clean/R-F10-010】

    真实配置实例：节点无 params；DSL 订阅覆盖类缺省（market.bar.
    aligned 而非类缺省 market.bar.routed）；初始状态三计数为零；
    12 个真实下游订阅清洗流。
    """
    node = _node()
    assert node["type"] == "bar_validator"
    assert not (node.get("params") or {})
    assert node["subscribe"] == ["market.bar.aligned"]
    assert node["produce"] == ["market.bar.clean"]
    graph = full_graph
    body = graph.body("clean.bar_validator")
    assert isinstance(body, BarValidatorBody)
    assert body.state == {"checked": 0, "valid": 0, "dropped": 0}
    assert body.stats() == {"checked": 0, "valid": 0, "dropped": 0}
    assert "clean.bar_validator" in graph.engine.subscription_table["market.bar.aligned"]
    assert set(graph.engine.subscription_table["market.bar.clean"]) == CLEAN_SUBSCRIBERS


def test_quiet_before_first_aligned(full_graph):
    """【bar_validator｜静默空批｜正｜GR-DOMAIN-clean/R-F04-120】

    首帧无对齐输入：零检查、零产出。
    """
    graph = full_graph
    graph.run(1)
    body = graph.body("clean.bar_validator")
    assert body.state == {"checked": 0, "valid": 0, "dropped": 0}
    assert graph.pushed("market.bar.clean") == 0


def test_live_valid_passthrough(full_graph):
    """【bar_validator｜合法放行与载荷保全｜正｜GR-DOMAIN-clean/R-F04-120】

    10 帧＝3 个对齐批（12 条）：真实行情全部合法，逐条原样转发；
    清洗事件与对齐事件一一对应：subject/payload/ts 全等、payload 不
    加键不删键（逐字段一致）；计数 checked=valid=12、dropped=0。
    """
    graph = full_graph
    graph.run(10)
    body = graph.body("clean.bar_validator")
    aligned = graph.events_of_body("clean.time_aligner", "market.bar.aligned")
    clean = graph.events_of_body("clean.bar_validator", "market.bar.clean")
    assert len(aligned) == 12 and len(clean) == 12
    assert body.state == {"checked": 12, "valid": 12, "dropped": 0}
    assert body.stats() == {"checked": 12, "valid": 12, "dropped": 0}
    assert graph.pushed("market.bar.clean") == 12
    for source, forwarded in zip(aligned, clean):
        left = source["envelope"]
        right = forwarded["envelope"]
        assert right["subject"] == left["subject"]
        assert right["ts"] == left["ts"]
        assert right["payload"] == left["payload"]  # 不加键（标注键原样透传）


@pytest.mark.parametrize("override", EVIL_CASES)
def test_invalid_bars_dropped(make_graph, override):
    """【bar_validator｜非法 Bar 丢弃计数｜反｜GR-DOMAIN-clean/R-F04-120】

    同帧注入 1 条合法对照＋1 条非法 Bar：非法者丢弃（dropped+1）不产
    出、合法者照常放行；计数 checked=2/valid=1/dropped=1；存活事件
    subject/payload 为对照组。覆盖：high<low、非正 high/low/close/
    volume、None 强转失败四类边界。
    """
    graph = make_graph()
    graph.run(1)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "CTRL.SYM",
                 dict(CONTROL), ts=50.0)
    evil = dict(CONTROL, id="EVIL.SYM")
    evil.update(override)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "EVIL.SYM",
                 evil, ts=50.1)
    graph.run(1)
    body = graph.body("clean.bar_validator")
    assert body.state == {"checked": 2, "valid": 1, "dropped": 1}
    assert body.stats() == {"checked": 2, "valid": 1, "dropped": 1}
    assert graph.pushed("market.bar.clean") == 1
    clean = graph.events_of_body("clean.bar_validator", "market.bar.clean")
    assert len(clean) == 1
    assert clean[0]["envelope"]["subject"] == "CTRL.SYM"
    assert clean[0]["envelope"]["payload"]["close"] == 100.5
    assert clean[0]["envelope"]["payload"]["id"] == "CTRL.SYM"


def test_missing_fields_dropped(make_graph):
    """【bar_validator｜缺字段默认零值丢弃｜反｜GR-DOMAIN-clean/R-F04-120】

    载荷缺失 high/low/close/volume 时按缺省 0.0 参与校验 → 非法丢弃；
    不抛错、不产出；计数收口 checked=1/valid=0/dropped=1。
    """
    graph = make_graph()
    graph.run(1)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "EMPTY.SYM",
                 {"id": "EMPTY.SYM", "open": 100.0}, ts=51.0)
    graph.run(1)
    body = graph.body("clean.bar_validator")
    assert body.state == {"checked": 1, "valid": 0, "dropped": 1}
    assert graph.pushed("market.bar.clean") == 0


def test_valid_minimal_bar_subject_fallback(make_graph):
    """【bar_validator｜合法极简 Bar 与 subject 兜底｜正｜GR-DOMAIN-clean/R-F10-010】

    载荷无 id：输出 subject 回退事件 subject；四校验字段齐全且合法即
    放行（open 不参与校验）；payload 原样透传。
    """
    graph = make_graph()
    graph.run(1)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "MIN.SYM",
                 {"high": 1.0, "low": 0.5, "close": 0.8, "volume": 10.0}, ts=52.0)
    graph.run(1)
    body = graph.body("clean.bar_validator")
    assert body.state == {"checked": 1, "valid": 1, "dropped": 0}
    clean = graph.events_of_body("clean.bar_validator", "market.bar.clean")
    assert len(clean) == 1
    assert clean[0]["envelope"]["subject"] == "MIN.SYM"
    assert clean[0]["envelope"]["payload"]["close"] == 0.8


def test_clean_stream_delivery(full_graph):
    """【bar_validator｜下游投递覆盖与排队｜合｜GR-STREAM】

    10 帧：12 条清洗事件——8 条已投递（前两批，processed 记录 bodies
    为 12 订阅体全集）、4 条仍排队（bodies 空）；引擎不虚构消费者。
    """
    graph = full_graph
    graph.run(10)
    records = graph.trace_events(kind="market.bar.clean")
    assert len(records) == 12
    delivered = [r for r in records if r["status"] == "processed"]
    queued = [r for r in records if r["status"] == "queued"]
    assert len(delivered) == 8 and len(queued) == 4
    for record in delivered:
        assert set(record["bodies"]) == CLEAN_SUBSCRIBERS
    for record in queued:
        assert record["bodies"] == []


def test_no_factory_validation_junk_params(make_graph):
    """【bar_validator｜工厂零校验装配｜反｜GR-DOMAIN-clean/R-F10-010】

    工厂 _factory_bar_validator 不读节点参数（设计如此）：垃圾参数原样
    通过装配，初始状态与缺省装配一致。
    """
    dsl = dsl_variant("clean.bar_validator", {"junk": "x", "k": -1})
    graph = make_graph(dsl=dsl)
    body = graph.body("clean.bar_validator")
    assert isinstance(body, BarValidatorBody)
    assert body.state == {"checked": 0, "valid": 0, "dropped": 0}


def test_long_run_40_frames(full_graph):
    """【bar_validator｜长跑稳定性｜正｜GR-DOMAIN-clean/R-F04-120】

    40 帧＝18 个对齐批（72 条）：全部合法放行，无丢弃、无残留。
    """
    graph = full_graph
    graph.run(40)
    body = graph.body("clean.bar_validator")
    assert body.state == {"checked": 72, "valid": 72, "dropped": 0}
    assert body.stats() == {"checked": 72, "valid": 72, "dropped": 0}
    assert graph.pushed("market.bar.clean") == 72


def test_determinism_replay(make_graph, full_graph):
    """【bar_validator｜确定性重放｜正｜R-F02-406】

    同 seed 重放 10 帧 digest 逐字节一致。
    """
    graph = full_graph
    graph.run(10)
    assert replay_digest(make_graph, BUSINESS_DSL, 10) == graph.digest()
