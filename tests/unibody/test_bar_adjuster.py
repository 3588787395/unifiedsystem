# -*- coding: utf-8 -*-
"""bar_adjuster（复权处理）统一体完整测试——B02 clean 域 8/13。

r_specific：R-F04-124（F-CLEAN-4 复权处理：前复权/后复权/不复权，
    价格与成交量按因子换算，输出打 adjust_mode/adjust_factor 标注）。

§1 真实配置：BUSINESS_DSL 实例节点 clean.bar_adjuster（params
    {mode: none}）；订阅 market.bar.clean、产出 market.bar.adjusted
    （下游订阅 data.snapshotter——G8 观测回退接线）。
§2 全系统上下文：真实 95 体图全量运行；clean 流 12 订阅者在列，
    复权体帧 7 起收到首批（体产出下一帧投递），10 帧共 8 条。
§3 功能面：none 原样转发仍打标、forward 价格×因子且量÷因子、
    backward 反向、缺省因子 1.0、非数值字段跳过、工厂校验反例、
    状态遥测。
"""
import pytest

from bodies.business import AdjustmentBody
from config.business_graph import BUSINESS_DSL
from conftest import ConfigError, dsl_variant, replay_digest


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "clean.bar_adjuster":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 clean.bar_adjuster 节点")


def _bar(subject, **overrides):
    payload = {
        "id": subject,
        "open": 10.0,
        "high": 12.0,
        "low": 9.0,
        "close": 10.5,
        "volume": 1000.0,
    }
    payload.update(overrides)
    return payload


def test_dsl_instance_and_wiring(full_graph):
    """【bar_adjuster｜DSL 实例与装配｜合｜R-F04-124/R-F10-010】

    真实配置实例：不复权模式；初始状态零计数；产出流下游
    data.snapshotter（G8 观测回退接线）；clean 流订阅者 12 体在列。
    """
    node = _node()
    assert node["type"] == "bar_adjuster"
    assert node["params"] == {"mode": "none"}
    assert node["subscribe"] == ["market.bar.clean"]
    assert node["produce"] == ["market.bar.adjusted"]
    graph = full_graph
    body = graph.body("clean.bar_adjuster")
    assert isinstance(body, AdjustmentBody)
    assert body.state == {"seen": 0, "adjusted": 0, "passed": 0}
    assert body.stats() == {"mode": "none", "seen": 0, "adjusted": 0, "passed": 0}
    assert graph.engine.subscription_table["market.bar.adjusted"] == [
        "data.snapshotter"]
    assert set(graph.engine.subscription_table["market.bar.clean"]) == {
        "clean.bar_adjuster", "clean.hotspot", "factor.momentum",
        "factor.volatility", "factor.ic_tracker", "risk.liquidity",
        "risk.correlation", "exec.vwap", "exec.pov", "portfolio.weights",
        "portfolio.optimizer", "position.book",
    }


def test_quiet_before_first_clean(full_graph):
    """【bar_adjuster｜静默空批｜正｜R-F04-124】

    首帧无 clean 输入：零见零转。
    """
    graph = full_graph
    graph.run(1)
    body = graph.body("clean.bar_adjuster")
    assert body.state["seen"] == 0 and body.state["passed"] == 0
    assert graph.pushed("market.bar.adjusted") == 0


def test_live_none_mode_stamps(full_graph):
    """【bar_adjuster｜不复权原样转发仍打标｜正｜R-F04-124】

    10 帧收 8 条 clean（首批帧 7 投递）：none 模式全原样转发
    （价格量不变）但逐条打 adjust_mode=none/adjust_factor=1.0 标注；
    subject/ts 保持。
    """
    graph = full_graph
    graph.run(10)
    body = graph.body("clean.bar_adjuster")
    clean = graph.events_of_body("clean.bar_validator", "market.bar.clean")
    adjusted = graph.events_of_body("clean.bar_adjuster", "market.bar.adjusted")
    assert len(clean) == 12 and len(adjusted) == 8
    assert body.state["seen"] == 8 and body.state["adjusted"] == 0
    assert body.state["passed"] == 8
    for source, forwarded in zip(clean, adjusted):
        expected = dict(source["envelope"]["payload"])
        expected["adjust_mode"] = "none"
        expected["adjust_factor"] = 1.0
        assert forwarded["envelope"]["payload"] == expected
        assert forwarded["envelope"]["subject"] == source["envelope"]["subject"]
        assert forwarded["envelope"]["ts"] == source["envelope"]["ts"]
    assert graph.pushed("market.bar.adjusted") == 8


def test_forward_adjustment(make_graph):
    """【bar_adjuster｜前复权价格乘量除｜反｜R-F04-124】

    forward + 因子 2.0：四价格字段 ×2.0、成交量 ÷2.0（第二源复算），
    adjusted 计数、标注齐全。
    """
    dsl = dsl_variant("clean.bar_adjuster",
                      {"mode": "forward", "factors": {"FA.SYM": 2.0}})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("market.bar.clean", "Evt", "market.bar.clean", "FA.SYM",
                 _bar("FA.SYM"), ts=100.0)
    graph.run(1)
    body = graph.body("clean.bar_adjuster")
    adjusted = graph.events_of_body("clean.bar_adjuster", "market.bar.adjusted")
    assert len(adjusted) == 1
    payload = adjusted[0]["envelope"]["payload"]
    factor = 2.0
    assert payload == {
        "id": "FA.SYM",
        "open": 10.0 * factor, "high": 12.0 * factor,
        "low": 9.0 * factor, "close": 10.5 * factor,
        "volume": 1000.0 / factor,
        "adjust_mode": "forward", "adjust_factor": factor,
    }
    assert body.state["seen"] == 1 and body.state["adjusted"] == 1
    assert body.state["passed"] == 0


def test_backward_adjustment(make_graph):
    """【bar_adjuster｜后复权价格除量乘｜反｜R-F04-124】

    backward + 因子 4.0：四价格字段 ÷4.0、成交量 ×4.0（第二源复算）。
    """
    dsl = dsl_variant("clean.bar_adjuster",
                      {"mode": "backward", "factors": {"BA.SYM": 4.0}})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("market.bar.clean", "Evt", "market.bar.clean", "BA.SYM",
                 _bar("BA.SYM"), ts=100.0)
    graph.run(1)
    body = graph.body("clean.bar_adjuster")
    adjusted = graph.events_of_body("clean.bar_adjuster", "market.bar.adjusted")
    assert len(adjusted) == 1
    payload = adjusted[0]["envelope"]["payload"]
    factor = 4.0
    assert payload == {
        "id": "BA.SYM",
        "open": 10.0 / factor, "high": 12.0 / factor,
        "low": 9.0 / factor, "close": 10.5 / factor,
        "volume": 1000.0 * factor,
        "adjust_mode": "backward", "adjust_factor": factor,
    }
    assert body.state["adjusted"] == 1 and body.state["passed"] == 0


def test_none_with_factor_not_applied(make_graph):
    """【bar_adjuster｜none 模式配置因子不生效｜合｜R-F04-124】

    mode=none 短路复权（passed 计数、价格量原样），但标注仍如实
    带出配置因子 2.0——配置可见、不误调数据。
    """
    dsl = dsl_variant("clean.bar_adjuster",
                      {"mode": "none", "factors": {"NF.SYM": 2.0}})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("market.bar.clean", "Evt", "market.bar.clean", "NF.SYM",
                 _bar("NF.SYM"), ts=100.0)
    graph.run(1)
    body = graph.body("clean.bar_adjuster")
    adjusted = graph.events_of_body("clean.bar_adjuster", "market.bar.adjusted")
    assert len(adjusted) == 1
    payload = adjusted[0]["envelope"]["payload"]
    assert payload == {
        "id": "NF.SYM",
        "open": 10.0, "high": 12.0, "low": 9.0, "close": 10.5,
        "volume": 1000.0,
        "adjust_mode": "none", "adjust_factor": 2.0,
    }
    assert body.state["seen"] == 1 and body.state["adjusted"] == 0
    assert body.state["passed"] == 1


def test_missing_factor_defaults_one(make_graph):
    """【bar_adjuster｜缺省因子 1.0｜合｜R-F04-124】

    标的不在因子表：因子取 1.0（等价不复权）——forward 模式也走
    passed 分支，标注 factor 1.0。
    """
    dsl = dsl_variant("clean.bar_adjuster",
                      {"mode": "forward", "factors": {"OTHER.SYM": 3.0}})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("market.bar.clean", "Evt", "market.bar.clean", "DF.SYM",
                 _bar("DF.SYM"), ts=100.0)
    graph.run(1)
    body = graph.body("clean.bar_adjuster")
    adjusted = graph.events_of_body("clean.bar_adjuster", "market.bar.adjusted")
    assert len(adjusted) == 1
    payload = adjusted[0]["envelope"]["payload"]
    assert payload["close"] == 10.5  # 因子 1.0 不调
    assert payload["adjust_mode"] == "forward"
    assert payload["adjust_factor"] == 1.0
    assert body.state["adjusted"] == 0 and body.state["passed"] == 1


def test_non_numeric_fields_skipped(make_graph):
    """【bar_adjuster｜非数值字段跳过｜合｜R-F04-124】

    open/close/volume 为 None：字段跳过不调（None 原样保留），
    high/low 照常复权——异常字段不炸体、有效字段照调。
    """
    dsl = dsl_variant("clean.bar_adjuster",
                      {"mode": "forward", "factors": {"NN.SYM": 2.0}})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("market.bar.clean", "Evt", "market.bar.clean", "NN.SYM",
                 _bar("NN.SYM", open=None, close=None, volume=None), ts=100.0)
    graph.run(1)
    body = graph.body("clean.bar_adjuster")
    adjusted = graph.events_of_body("clean.bar_adjuster", "market.bar.adjusted")
    assert len(adjusted) == 1
    payload = adjusted[0]["envelope"]["payload"]
    assert payload == {
        "id": "NN.SYM",
        "open": None, "high": 24.0, "low": 18.0, "close": None,
        "volume": None,
        "adjust_mode": "forward", "adjust_factor": 2.0,
    }
    assert body.state["adjusted"] == 1


def test_factory_config_errors(make_graph):
    """【bar_adjuster｜工厂配置反例｜反｜R-F04-124】

    工厂 _factory_bar_adjuster 预校验反例：模式非法、因子表非对象；
    错误信息与源码逐字一致。
    """
    cases = [
        ({"mode": "bogus"}, "复权模式必须是 none/forward/backward"),
        ({"factors": "x"}, "复权因子表必须是对象"),
        ({"factors": 123}, "复权因子表必须是对象"),
    ]
    for params, fragment in cases:
        dsl = dsl_variant("clean.bar_adjuster", params)
        with pytest.raises(ConfigError, match=fragment):
            make_graph(dsl=dsl)


def test_long_run_40_frames(full_graph):
    """【bar_adjuster｜长跑稳定性｜正｜R-F04-124】

    40 帧：clean 末批帧 41 才投递，见 68 条（72-4）；none 模式
    全 passed；标注齐全（抽首条验证）。
    """
    graph = full_graph
    graph.run(40)
    body = graph.body("clean.bar_adjuster")
    assert body.state["seen"] == 68 and body.state["adjusted"] == 0
    assert body.state["passed"] == 68
    assert body.stats() == {"mode": "none", "seen": 68, "adjusted": 0,
                            "passed": 68}
    adjusted = graph.events_of_body("clean.bar_adjuster", "market.bar.adjusted")
    assert len(adjusted) == 68
    assert adjusted[0]["envelope"]["payload"]["adjust_mode"] == "none"
    assert adjusted[0]["envelope"]["payload"]["adjust_factor"] == 1.0
    assert graph.pushed("market.bar.adjusted") == 68


def test_determinism_replay(make_graph, full_graph):
    """【bar_adjuster｜确定性重放｜正｜R-F02-406】

    同 seed 重放 10 帧 digest 逐字节一致。
    """
    graph = full_graph
    graph.run(10)
    assert replay_digest(make_graph, BUSINESS_DSL, 10) == graph.digest()
