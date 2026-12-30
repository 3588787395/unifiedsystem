# -*- coding: utf-8 -*-
"""industry_limit（行业敞口限制）统一体完整测试——B07 risk 域。

r_specific：R-F04-163（行业暴露限制：industry_map 聚合标的到行业，
行业敞口＝行业权重和/总权重，最差行业敞口超 limit 即拦截；缺省行业
"其他"；零权重标的仍建立行业键）。

§1 真实配置：BUSINESS_DSL 节点 risk.industry_limit（type industry_limit，
    params {limit 0.60, industry_map 4 标的→2 行业}，subscribe
    portfolio.target，produce risk.industry_check）。
§2 全系统上下文：真实全量图运行（build_system，seed=7），链路
    portfolio.weights → portfolio.target（与 risk.gate 共享流）→
    risk.industry_limit → risk.industry_check（Snapshot 悬垂流）。
§3 功能面：DSL 实例与初态、前 5 帧静默期、单权重注入拦截（二次源）、
    未映射标的缺省行业"其他"、零权重标的建设行业键、40 帧自然流全量
    第二源、直构校验（反）、工厂校验（反）、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（行业聚合/敞口/worst 算术逐位
镜像 bodies.business.IndustryExposureLimitBody L4576-4608、_round 6 位）
从 portfolio.target trace 记录（processed，按 seq 排序）独立复算；绝不
import 被测实现求期望。
"""

import pytest

from bodies.business import IndustryExposureLimitBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "risk.industry_limit"
NODE_TYPE = "industry_limit"

# portfolio.target 共享流全量消费者（探针 3 subscription_table 实测 8 项）
TARGET_CONSUMERS = {
    "portfolio.cash_manager",
    "portfolio.constraint_handler",
    "portfolio.rebalance_scheduler",
    "portfolio.target_position",
    "risk.concentration_limit",
    "risk.gate",
    "risk.industry_limit",
    "risk.stress_test",
}

INDUSTRY_MAP = {
    "600000.SH": "金融",
    "000001.SZ": "金融",
    "600519.SH": "消费",
    "000858.SZ": "消费",
}

INITIAL_STATE = {
    "limit": 0.6,
    "industry_map": dict(INDUSTRY_MAP),
    "weights": {},
    "industries": {},
    "checks": 0,
    "blocks": 0,
    "events": 0,
    "passed": 0,
}


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _pt(sym, weight, ts, price=100.0, phase="Resident"):
    """portfolio.target 自然形状（探针 1 实测样例镜像）。"""
    return {
        "id": sym,
        "weight": weight,
        "price": price,
        "phase": phase,
        "risk_weight": round(abs(weight) * 1.4, 6),
        "ts": ts,
    }


def _stream_decl(name):
    for item in BUSINESS_DSL["streams"]:
        if item.get("name") == name:
            return item
    raise AssertionError("DSL 缺少流声明: %s" % name)


def _industry_second(records, params):
    """第二源：逐位镜像 IndustryExposureLimitBody._run 的行业敞口算术。

    返回 (weights, industries_state, checks, blocks, events, payloads)；
    industries_state＝末次发射事件后的四舍五入 exposures（跳过事件不更新）。
    """
    limit = float(params["limit"])
    industry_map = dict(params["industry_map"])
    weights = {}
    last_exposures = {}
    checks = blocks = events = 0
    payloads = []
    for record in records:
        payload = record["envelope"]["payload"]
        symbol = str(payload.get("id") or record["subject"])
        try:
            weight = max(0.0, float(payload.get("weight", 0.0) or 0.0))
        except (TypeError, ValueError):
            continue
        weights[symbol] = weight
        total = sum(weights.values())
        if total <= 0.0:
            continue  # 全空目标：无可评估敞口
        industries = {}
        for sym, weight_value in weights.items():
            industry = str(industry_map.get(sym, "其他"))
            industries[industry] = industries.get(industry, 0.0) + weight_value
        exposures = {
            industry: value / total for industry, value in industries.items()
        }
        worst_industry = max(exposures, key=exposures.get)
        worst = exposures[worst_industry]
        passed = worst <= limit
        checks += 1
        events += 1
        if not passed:
            blocks += 1
        last_exposures = exposures
        payloads.append(
            {
                "id": symbol,
                "industry": str(industry_map.get(symbol, "其他")),
                "passed": bool(passed),
                "worst_industry": worst_industry,
                "worst_exposure": _r(worst),
                "limit": _r(limit),
                "exposures": {
                    industry: _r(value) for industry, value in exposures.items()
                },
                "as_of": _r(float(record["envelope"]["ts"])),
            }
        )
    industries_state = {
        industry: _r(value) for industry, value in last_exposures.items()
    }
    return weights, industries_state, checks, blocks, events, payloads


def test_dsl_instance_and_wiring(full_graph):
    """【industry_limit｜用例｜合｜R-F04-163】DSL 实例、初态与装配。"""
    node = _node()
    assert node["type"] == NODE_TYPE
    assert node["label"] == "行业敞口限制"
    assert node["role"] == "operator"
    assert node["subscribe"] == ["portfolio.target"]
    assert node["produce"] == ["risk.industry_check"]
    assert node["params"] == {"limit": 0.60, "industry_map": dict(INDUSTRY_MAP)}

    body = full_graph.body(BODY_ID)
    assert isinstance(body, IndustryExposureLimitBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["portfolio.target"]
    assert body.produce == ["risk.industry_check"]
    assert body.state == dict(INITIAL_STATE)

    # 装配：共享流订阅者全集与产出悬垂流
    subscribers = set(full_graph.engine.subscription_table["portfolio.target"])
    assert subscribers == TARGET_CONSUMERS
    assert full_graph.engine.subscription_table["risk.industry_check"] == []
    assert _stream_decl("risk.industry_check") == {
        "name": "risk.industry_check",
        "schema": ["risk.industry_check"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_silence_first_frames(full_graph):
    """【industry_limit｜用例｜正｜R-F04-163】前 5 帧静默：初态不动。"""
    full_graph.run(5)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE)
    assert full_graph.pushed("portfolio.target") == 0
    assert full_graph.pushed("risk.industry_check") == 0
    assert full_graph.payloads("risk.industry_check") == []


def test_injection_single_weight_block(full_graph):
    """【industry_limit｜用例｜正｜R-F04-163】单标的 0.5 注入：金融 1.0 拦截。"""
    full_graph.submit(
        "portfolio.target", "Evt", "portfolio.target", "000001.SZ",
        _pt("000001.SZ", 0.5, 1.2), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["weights"] == {"000001.SZ": 0.5}
    assert state["industries"] == {"金融": 1.0}
    assert state["checks"] == 1
    assert state["blocks"] == 1
    assert state["events"] == 1
    assert state["passed"] == 1
    payload = full_graph.payloads("risk.industry_check")[0]
    assert payload == {
        "id": "000001.SZ",
        "industry": "金融",
        "passed": False,
        "worst_industry": "金融",
        "worst_exposure": 1.0,
        "limit": 0.6,
        "exposures": {"金融": 1.0},
        "as_of": 1.2,
    }
    # 第二源：0.5/0.5=1.0 > 0.6
    weights = {"000001.SZ": 0.5}
    total = sum(weights.values())
    exposures = {"金融": total / total}
    assert payload["worst_exposure"] == _r(max(exposures.values()))


def test_injection_unmapped_symbol_defaults_other(full_graph):
    """【industry_limit｜用例｜正｜R-F04-163】未映射标的缺省行业"其他"。"""
    full_graph.submit(
        "portfolio.target", "Evt", "portfolio.target", "999999.SS",
        _pt("999999.SS", 0.5, 1.2), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["weights"] == {"999999.SS": 0.5}
    assert state["industries"] == {"其他": 1.0}
    assert state["blocks"] == 1
    payload = full_graph.payloads("risk.industry_check")[0]
    assert payload["industry"] == "其他"
    assert payload["worst_industry"] == "其他"
    assert payload["exposures"] == {"其他": 1.0}


def test_injection_zero_weight_symbol_keeps_industry_key(full_graph):
    """【industry_limit｜用例｜合｜R-F04-163】零权重标的仍建设行业键：
    600000.SH 0.5 拦，随后 000858.SZ 0.0 补出"消费"键（敞口 0.0）仍拦。"""
    full_graph.submit(
        "portfolio.target", "Evt", "portfolio.target", "600000.SH",
        _pt("600000.SH", 0.5, 1.2), ts=1.2,
    )
    full_graph.run(1)
    full_graph.submit(
        "portfolio.target", "Evt", "portfolio.target", "000858.SZ",
        _pt("000858.SZ", 0.0, 2.4), ts=2.4,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["weights"] == {"600000.SH": 0.5, "000858.SZ": 0.0}
    # 金融 0.5/0.5=1.0、消费 0.0/0.5=0.0
    assert state["industries"] == {"金融": 1.0, "消费": 0.0}
    assert state["checks"] == 2
    assert state["blocks"] == 2
    assert state["events"] == 2
    payloads = full_graph.payloads("risk.industry_check")
    assert len(payloads) == 2
    second = payloads[1]
    assert second["id"] == "000858.SZ"
    assert second["industry"] == "消费"
    assert second["passed"] is False
    assert second["worst_industry"] == "金融"
    assert second["worst_exposure"] == 1.0
    assert second["exposures"] == {"金融": 1.0, "消费": 0.0}
    assert second["as_of"] == 2.4
    # 第二源：两记录逐位复算
    records = [
        record
        for record in full_graph.trace_events(kind="portfolio.target")
        if record["status"] == "processed"
    ]
    weights, industries_state, checks, blocks, events, expected = _industry_second(
        records, _node()["params"]
    )
    assert (weights, industries_state, checks, blocks, events) == (
        {"600000.SH": 0.5, "000858.SZ": 0.0}, {"金融": 1.0, "消费": 0.0}, 2, 2, 2,
    )
    assert payloads == expected


def test_natural_flow_40f_second_source(full_graph):
    """【industry_limit｜用例｜合｜R-F04-163】40 帧自然流全量第二源。

    自然流锚点（探针 1，seed=7）：3 买 0.2（金融 1.0 拦 → 0.5/0.5 过 →
    0.667 拦）＋3 卖 0.0（0.5/0.5 过 → 全空跳过金融 1.0 拦）：checks=5
    blocks=3，终态 industries {金融 1.0, 消费 0.0}。
    """
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert state["weights"] == {"000001.SZ": 0.0, "000858.SZ": 0.0, "600000.SH": 0.0}
    assert state["industries"] == {"金融": 1.0, "消费": 0.0}
    assert state["checks"] == 5
    assert state["blocks"] == 3
    assert state["events"] == 5
    assert state["passed"] == 2
    payloads = full_graph.payloads("risk.industry_check")
    assert len(payloads) == 5
    assert [item["passed"] for item in payloads] == [
        False, True, False, True, False,
    ]
    # 第二源：从 portfolio.target trace 记录逐位复算
    records = [
        record
        for record in full_graph.trace_events(kind="portfolio.target")
        if record["status"] == "processed"
    ]
    assert len(records) == 6
    weights, industries_state, checks, blocks, events, expected = _industry_second(
        records, _node()["params"]
    )
    assert (weights, industries_state) == (state["weights"], state["industries"])
    assert (checks, blocks, events) == (5, 3, 5)
    assert payloads == expected
    assert full_graph.pushed("risk.industry_check") == 5


def test_validation_direct_body():
    """【industry_limit｜用例｜反｜R-F04-163】直构参数校验（ValueError）。"""
    with pytest.raises(ValueError, match="行业敞口上限必须在"):
        IndustryExposureLimitBody(limit=0)
    with pytest.raises(ValueError, match="行业敞口上限必须在"):
        IndustryExposureLimitBody(limit=1.5)
    with pytest.raises(ValueError, match="行业映射必须是字符串到字符串"):
        IndustryExposureLimitBody(industry_map={"600000.SH": 1})
    # 合法界：limit=1.0 恰在闭区间右端；空映射合法（全走"其他"）
    ok = IndustryExposureLimitBody(limit=1.0, industry_map={})
    assert ok.limit == 1.0 and ok.industry_map == {}


def test_validation_factory(make_graph):
    """【industry_limit｜用例｜反｜R-F04-163】DSL 工厂校验（ConfigError，
    消息与探针 2 S12 矩阵逐字一致）。"""
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"limit": "x"}))
    assert str(excinfo.value) == "行业敞口上限必须是数值: risk.industry_limit（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"limit": 0}))
    assert str(excinfo.value) == (
        "行业敞口限制 risk.industry_limit 配置非法: 行业敞口上限必须在 (0,1]: 0.0"
    )
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"industry_map": "x"}))
    assert str(excinfo.value) == "行业映射必须是字典: risk.industry_limit（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(
            BODY_ID, params={"industry_map": {"600000.SH": 1}}
        ))
    assert str(excinfo.value) == (
        "行业敞口限制 risk.industry_limit 配置非法: "
        "行业映射必须是字符串到字符串: {'600000.SH': 1}"
    )


def test_determinism_replay(full_graph, make_graph):
    """【industry_limit｜用例｜合｜R-F04-163】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
