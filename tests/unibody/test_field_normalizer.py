# -*- coding: utf-8 -*-
"""field_normalizer（字段标准化）统一体完整测试——B02 clean 域 9/13。

r_specific：R-F04-125（F-CLEAN-5 字段标准化：统一代码格式、货币与
    单位——替换过的原值记入 symbol_raw/currency_raw，下游不关心
    数据源差异）。

§1 真实配置：BUSINESS_DSL 实例节点 clean.field_normalizer（params
    {symbol_rule: suffix, symbol_map: {}, currency_map: {},
    unit_map: {}}）；订阅 market.bar、产出 data.field.normalized
    （无下游订阅——E3 悬空流）。
§2 全系统上下文：真实 95 体图全量运行；活行情代码已带交易所后缀
    （000001.SZ 等），suffix 规则零替换；10 帧共 16 条 bar。
§3 功能面：裸 6 位代码自动补后缀（6→.SH、0/3→.SZ）、显式映射
    优先、none 规则关闭补缀、货币映射、单位换算（volume×scale）、
    原值保留（symbol_raw/currency_raw/unit_raw）、工厂校验反例、
    状态遥测。
"""
import pytest

from bodies.business import FieldNormalizerBody
from config.business_graph import BUSINESS_DSL
from conftest import ConfigError, dsl_variant, replay_digest


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "clean.field_normalizer":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 clean.field_normalizer 节点")


def _bar(symbol, **overrides):
    payload = {
        "id": symbol,
        "open": 10.0,
        "high": 12.0,
        "low": 9.0,
        "close": 10.5,
        "volume": 1000.0,
    }
    payload.update(overrides)
    return payload


def _normalized(graph):
    return graph.events_of_body("clean.field_normalizer",
                                "data.field.normalized")


def test_dsl_instance_and_wiring(full_graph):
    """【field_normalizer｜DSL 实例与装配｜合｜R-F04-125/R-F10-010】

    真实配置实例：suffix 规则空映射表；初始状态零计数；产出流下游
    data.snapshotter（G8 观测回退接线）；market.bar 两订阅者在列。
    """
    node = _node()
    assert node["type"] == "field_normalizer"
    assert node["params"] == {
        "symbol_rule": "suffix", "symbol_map": {},
        "currency_map": {}, "unit_map": {},
    }
    assert node["subscribe"] == ["market.bar"]
    assert node["produce"] == ["data.field.normalized"]
    graph = full_graph
    body = graph.body("clean.field_normalizer")
    assert isinstance(body, FieldNormalizerBody)
    assert body.state == {
        "symbol_map": {}, "symbol_rule": "suffix", "currency_map": {},
        "unit_map": {}, "symbols_mapped": 0, "currency_mapped": 0,
        "units_scaled": 0, "passed": 0,
    }
    assert body.stats() == {
        "symbol_rule": "suffix", "symbol_map": 0, "currency_map": 0,
        "unit_map": 0, "symbols_mapped": 0, "currency_mapped": 0,
        "units_scaled": 0, "passed": 0,
    }
    assert graph.engine.subscription_table["data.field.normalized"] == [
        "data.snapshotter"]
    assert set(graph.engine.subscription_table["market.bar"]) == {
        "data.bar_router", "clean.field_normalizer"}


def test_quiet_before_first_bar(full_graph):
    """【field_normalizer｜静默空批｜正｜R-F04-125】

    首帧无行情输入：零通过零映射。
    """
    graph = full_graph
    graph.run(1)
    body = graph.body("clean.field_normalizer")
    assert body.state["passed"] == 0 and body.state["symbols_mapped"] == 0
    assert graph.pushed("data.field.normalized") == 0


def test_live_passthrough_identity(full_graph):
    """【field_normalizer｜活数据零替换透传｜正｜R-F04-125】

    10 帧＝16 条 bar：活代码已带后缀，suffix 规则零替换
    （symbols_mapped=0、无 symbol_raw 键）；payload/subject/ts 原样。
    """
    graph = full_graph
    graph.run(10)
    body = graph.body("clean.field_normalizer")
    bars = graph.events_of_body("data.market_source", "market.bar")
    normalized = _normalized(graph)
    assert len(bars) == 16 and len(normalized) == 16
    assert body.state["passed"] == 16 and body.state["symbols_mapped"] == 0
    assert body.state["currency_mapped"] == 0 and body.state["units_scaled"] == 0
    for source, forwarded in zip(bars, normalized):
        assert forwarded["envelope"]["payload"] == source["envelope"]["payload"]
        assert forwarded["envelope"]["subject"] == source["envelope"]["subject"]
        assert forwarded["envelope"]["ts"] == source["envelope"]["ts"]
    assert graph.pushed("data.field.normalized") == 16


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("600000", "600000.SH"),
        ("000001", "000001.SZ"),
        ("300001", "300001.SZ"),
        ("688001", "688001.SH"),
        ("123456", "123456"),
        ("600000.SH", "600000.SH"),
        ("0000015", "0000015"),
    ],
    ids=["sh", "sz", "sz_chinext", "sh_star", "other_prefix", "already_suffixed",
         "seven_digits"],
)
def test_suffix_rule(make_graph, raw, expected):
    """【field_normalizer｜裸 6 位代码自动补后缀｜正｜R-F04-125】

    suffix 规则：6 开头补 .SH、0/3 开头补 .SZ、其余原样（1 开头/
    已带后缀/非 6 位）；替换记 symbol_raw 原值。
    """
    graph = make_graph()
    graph.run(1)
    graph.submit("market.bar", "Evt", "market.bar", raw, _bar(raw), ts=100.0)
    graph.run(1)
    body = graph.body("clean.field_normalizer")
    normalized = _normalized(graph)
    assert len(normalized) == 1
    payload = normalized[0]["envelope"]["payload"]
    assert payload["id"] == expected
    assert normalized[0]["envelope"]["subject"] == expected
    if expected != raw:
        assert payload["symbol_raw"] == raw
        assert body.state["symbols_mapped"] == 1
    else:
        assert "symbol_raw" not in payload
        assert body.state["symbols_mapped"] == 0
    assert body.state["passed"] == 1


def test_symbol_map_priority_over_suffix(make_graph):
    """【field_normalizer｜显式映射优先｜反｜R-F04-125】

    symbol_map 命中优先于 suffix 规则（600000.SH→AAPL 直映射）；
    未命中映射的裸代码仍走 suffix（600000→600000.SH）。
    """
    dsl = dsl_variant("clean.field_normalizer",
                      {"symbol_map": {"600000.SH": "AAPL"}})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("market.bar", "Evt", "market.bar", "600000.SH",
                 _bar("600000.SH"), ts=100.0)
    graph.submit("market.bar", "Evt", "market.bar", "600000",
                 _bar("600000"), ts=100.0)
    graph.run(1)
    body = graph.body("clean.field_normalizer")
    normalized = _normalized(graph)
    assert len(normalized) == 2
    by_id = {e["envelope"]["payload"]["id"]: e["envelope"]["payload"]
             for e in normalized}
    assert "AAPL" in by_id and "600000.SH" in by_id
    assert by_id["AAPL"]["symbol_raw"] == "600000.SH"  # 映射优先
    assert by_id["600000.SH"]["symbol_raw"] == "600000"  # suffix 兜底
    assert body.state["symbols_mapped"] == 2


def test_symbol_rule_none_disables_suffix(make_graph):
    """【field_normalizer｜none 规则关闭补缀｜合｜R-F04-125】

    symbol_rule=none：裸代码原样保留（不做后缀补全），显式映射
    照常生效。
    """
    dsl = dsl_variant("clean.field_normalizer",
                      {"symbol_rule": "none", "symbol_map": {"600000": "AAPL"}})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("market.bar", "Evt", "market.bar", "600000",
                 _bar("600000"), ts=100.0)
    graph.submit("market.bar", "Evt", "market.bar", "000001",
                 _bar("000001"), ts=100.0)
    graph.run(1)
    body = graph.body("clean.field_normalizer")
    normalized = _normalized(graph)
    assert len(normalized) == 2
    by_id = {e["envelope"]["payload"]["id"] for e in normalized}
    assert by_id == {"AAPL", "000001"}  # 裸码不补缀，映射生效
    assert body.state["symbols_mapped"] == 1
    assert body.stats()["symbol_rule"] == "none"


def test_currency_map(make_graph):
    """【field_normalizer｜货币映射原值保留｜正｜R-F04-125】

    currency USD→CNY：新值替换、原值记 currency_raw；无 currency
    字段的载荷不触碰。
    """
    dsl = dsl_variant("clean.field_normalizer",
                      {"currency_map": {"USD": "CNY"}})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("market.bar", "Evt", "market.bar", "CC.SYM",
                 _bar("CC.SYM", currency="USD"), ts=100.0)
    graph.submit("market.bar", "Evt", "market.bar", "NC.SYM",
                 _bar("NC.SYM"), ts=100.0)
    graph.run(1)
    body = graph.body("clean.field_normalizer")
    normalized = _normalized(graph)
    assert len(normalized) == 2
    by_id = {e["envelope"]["payload"]["id"]: e["envelope"]["payload"]
             for e in normalized}
    assert by_id["CC.SYM"]["currency"] == "CNY"
    assert by_id["CC.SYM"]["currency_raw"] == "USD"
    assert "currency" not in by_id["NC.SYM"]
    assert body.state["currency_mapped"] == 1


def test_unit_scale(make_graph):
    """【field_normalizer｜单位换算量按倍数缩放｜正｜R-F04-125】

    unit_map 手→股（scale 100）：volume×100 换算到目标单位、原值
    记 unit_raw；volume 缺失（None）时跳过换算。
    """
    dsl = dsl_variant("clean.field_normalizer",
                      {"unit_map": {"手": {"scale": 100.0, "target": "股"}}})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("market.bar", "Evt", "market.bar", "UU.SYM",
                 _bar("UU.SYM", unit="手", volume=300.0), ts=100.0)
    graph.submit("market.bar", "Evt", "market.bar", "NV.SYM",
                 _bar("NV.SYM", unit="手", volume=None), ts=100.0)
    graph.run(1)
    body = graph.body("clean.field_normalizer")
    normalized = _normalized(graph)
    assert len(normalized) == 2
    by_id = {e["envelope"]["payload"]["id"]: e["envelope"]["payload"]
             for e in normalized}
    assert by_id["UU.SYM"]["volume"] == 30000.0  # 300×100 第二源复算
    assert by_id["UU.SYM"]["unit"] == "股"
    assert by_id["UU.SYM"]["unit_raw"] == "手"
    assert by_id["NV.SYM"]["volume"] is None  # 无量不换算
    assert by_id["NV.SYM"]["unit"] == "手"
    assert "unit_raw" not in by_id["NV.SYM"]
    assert body.state["units_scaled"] == 1


def test_factory_config_errors(make_graph):
    """【field_normalizer｜工厂配置反例｜反｜R-F04-125】

    工厂 _factory_field_normalizer 预校验反例：三映射表非对象、
    代码规则非法；错误信息与源码逐字一致。
    """
    cases = [
        ({"symbol_map": "x"}, "代码映射表 symbol_map 必须是对象"),
        ({"currency_map": "x"}, "货币映射表 currency_map 必须是对象"),
        ({"unit_map": "x"}, "单位映射表 unit_map 必须是对象"),
        ({"symbol_rule": "bogus"}, "代码规则 symbol_rule 必须是 suffix/none"),
    ]
    for params, fragment in cases:
        dsl = dsl_variant("clean.field_normalizer", params)
        with pytest.raises(ConfigError, match=fragment):
            make_graph(dsl=dsl)


def test_long_run_40_frames(full_graph):
    """【field_normalizer｜长跑稳定性｜正｜R-F04-125】

    40 帧＝76 条 bar 全量标准化（活代码零替换）；计数收口。
    """
    graph = full_graph
    graph.run(40)
    body = graph.body("clean.field_normalizer")
    assert body.state["passed"] == 76 and body.state["symbols_mapped"] == 0
    assert body.state["currency_mapped"] == 0 and body.state["units_scaled"] == 0
    assert body.stats() == {
        "symbol_rule": "suffix", "symbol_map": 0, "currency_map": 0,
        "unit_map": 0, "symbols_mapped": 0, "currency_mapped": 0,
        "units_scaled": 0, "passed": 76,
    }
    assert graph.pushed("data.field.normalized") == 76


def test_determinism_replay(make_graph, full_graph):
    """【field_normalizer｜确定性重放｜正｜R-F02-406】

    同 seed 重放 10 帧 digest 逐字节一致。
    """
    graph = full_graph
    graph.run(10)
    assert replay_digest(make_graph, BUSINESS_DSL, 10) == graph.digest()
