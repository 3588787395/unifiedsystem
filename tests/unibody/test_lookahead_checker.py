# -*- coding: utf-8 -*-
"""lookahead_checker（前视偏差检查）统一体完整测试——B02 clean 域 6/13。

r_specific：R-F04-127（F-CLEAN-7 前视偏差检查：事件时间戳不得晚于
    当前处理时间——因子用了未来数据在这里拦住，回测可信度的底线）。

§1 真实配置：BUSINESS_DSL 实例节点 clean.lookahead_checker（params
    {tolerance: 0.0, action: flag}）；订阅 clock.time 与
    market.bar.aligned、产出 market.bar.checked 与
    clean.lookahead.alert（均无下游订阅——E3 悬空流）。
§2 全系统上下文：真实 94 体图全量运行；clock.time 由系统时钟体逐帧
    产出（体产出事件下一帧投递），10 帧后 now=10.8（第 9 帧时钟）；
    活行情 ts 均不超前，零违规。
§3 功能面：两趟处理（先更新 now 再检查，同拍混排不误报）、now 单调
    取最大、tolerance 含等号边界、now 未知不检查（不诬告）、
    flag 转发打标/block 拦截、告警载荷（ts/now/excess/action）、
    工厂校验反例、状态遥测。
"""
import pytest

from bodies.business import LookaheadCheckerBody
from config.business_graph import BUSINESS_DSL
from conftest import ConfigError, dsl_variant, replay_digest


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "clean.lookahead_checker":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 clean.lookahead_checker 节点")


def _bar(subject):
    return {
        "id": subject,
        "open": 10.0,
        "high": 12.0,
        "low": 9.0,
        "close": 10.5,
        "volume": 1000.0,
    }


def test_dsl_instance_and_wiring(full_graph):
    """【lookahead_checker｜DSL 实例与装配｜合｜R-F04-127/R-F10-010】

    真实配置实例：零容差 advisory flag；初始状态 now 未知零计数；
    两条产出流均无订阅者（E3 悬空）；clock.time 唯一订阅者。
    """
    node = _node()
    assert node["type"] == "lookahead_checker"
    assert node["params"] == {"tolerance": 0.0, "action": "flag"}
    assert node["subscribe"] == ["clock.time", "market.bar.aligned"]
    assert node["produce"] == ["market.bar.checked", "clean.lookahead.alert"]
    graph = full_graph
    body = graph.body("clean.lookahead_checker")
    assert isinstance(body, LookaheadCheckerBody)
    assert body.state == {
        "now": None, "tolerance": 0.0, "action": "flag",
        "checked": 0, "violations": 0, "alerts": 0, "blocked": 0,
    }
    assert body.stats() == {
        "tolerance": 0.0, "action": "flag", "now": None,
        "checked": 0, "violations": 0, "alerts": 0, "blocked": 0,
    }
    assert set(graph.engine.subscription_table["clock.time"]) == {
        "clean.lookahead_checker"}
    assert graph.engine.subscription_table["market.bar.checked"] == []  # 悬空
    assert graph.engine.subscription_table["clean.lookahead.alert"] == []  # 悬空


def test_quiet_and_clock_lag(full_graph):
    """【lookahead_checker｜静默与时钟滞后一帧｜正｜R-F04-127】

    首帧无行情输入且时钟体产物未投递（体产出下一帧投递）：now 保持
    None、零检查；第二帧起收到首帧时钟 now=1.2——真实装配的时钟
    集成时序。
    """
    graph = full_graph
    graph.run(1)
    body = graph.body("clean.lookahead_checker")
    assert body.state["now"] is None
    assert body.state["checked"] == 0 and body.state["violations"] == 0
    assert graph.pushed("market.bar.checked") == 0
    graph.run(1)
    assert body.state["now"] == 1.2  # 第 1 帧时钟第 2 帧到达


def test_live_clean_passthrough(full_graph):
    """【lookahead_checker｜活数据零违规透传｜正｜R-F04-127】

    10 帧：now=10.8（第 9 帧时钟，滞后一帧投递）；12 条对齐事件
    ts 均不超前零违规零告警；事件原样透传（不加 lookahead 键）。
    """
    graph = full_graph
    graph.run(10)
    body = graph.body("clean.lookahead_checker")
    aligned = graph.events_of_body("clean.time_aligner", "market.bar.aligned")
    checked = graph.events_of_body("clean.lookahead_checker", "market.bar.checked")
    assert len(aligned) == 12 and len(checked) == 12
    assert body.state["now"] == 10.8
    assert body.state["checked"] == 12 and body.state["violations"] == 0
    assert body.state["alerts"] == 0 and body.state["blocked"] == 0
    assert body.stats() == {
        "tolerance": 0.0, "action": "flag", "now": 10.8,
        "checked": 12, "violations": 0, "alerts": 0, "blocked": 0,
    }
    for source, forwarded in zip(aligned, checked):
        assert forwarded["envelope"]["payload"] == source["envelope"]["payload"]
        assert forwarded["envelope"]["subject"] == source["envelope"]["subject"]
        assert forwarded["envelope"]["ts"] == source["envelope"]["ts"]
    assert graph.pushed("market.bar.checked") == 12
    assert graph.pushed("clean.lookahead.alert") == 0


def test_unknown_now_skips_check(make_graph):
    """【lookahead_checker｜now 未知不检查｜合｜R-F04-127】

    时钟尚未投递（now=None）：即使事件 ts 超前也不诬告——检查以
    已知处理时间为基准，未知即放行（checked 计数照常）。
    """
    graph = make_graph()
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "UN.SYM",
                 _bar("UN.SYM"), ts=53.6)
    graph.run(1)  # 首帧投递：仅此事件，时钟产物下帧才到
    body = graph.body("clean.lookahead_checker")
    checked = graph.events_of_body("clean.lookahead_checker", "market.bar.checked")
    assert len(checked) == 1
    assert "lookahead" not in checked[0]["envelope"]["payload"]
    assert body.state["now"] is None
    assert body.state["checked"] == 1 and body.state["violations"] == 0


def test_two_pass_mixed_same_frame(make_graph):
    """【lookahead_checker｜同拍混排两趟处理｜合｜R-F04-127】

    同帧投递时钟与行情混排：第一趟先消费全部时钟（now 单调取最大
    100.0 而非最后值 50.0），第二趟再检查——先更新再检查，不误报。
    """
    graph = make_graph()
    graph.run(1)
    graph.submit("clock.time", "Evt", "clock.time", "clock",
                 {"now": 100.0}, ts=100.0)
    graph.submit("clock.time", "Evt", "clock.time", "clock",
                 {"now": 50.0}, ts=50.0)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "MX.SYM",
                 _bar("MX.SYM"), ts=90.0)
    graph.run(1)
    body = graph.body("clean.lookahead_checker")
    assert body.state["now"] == 100.0  # 单调取最大
    assert body.state["checked"] == 1 and body.state["violations"] == 0
    checked = graph.events_of_body("clean.lookahead_checker", "market.bar.checked")
    assert len(checked) == 1
    assert "lookahead" not in checked[0]["envelope"]["payload"]


def test_violation_flag_and_alert(make_graph):
    """【lookahead_checker｜超前违规标记与告警｜反｜R-F04-127】

    ts=53.6 超 now=3.6 达 50.0：产出告警（ts/now/excess/action 齐全），
    advisory flag 仍转发并带 lookahead=True 标记；计数收口。
    """
    graph = make_graph()
    graph.run(1)
    graph.submit("clock.time", "Evt", "clock.time", "clock",
                 {"now": 3.6}, ts=3.6)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "V.SYM",
                 _bar("V.SYM"), ts=53.6)
    graph.run(1)
    body = graph.body("clean.lookahead_checker")
    checked = graph.events_of_body("clean.lookahead_checker", "market.bar.checked")
    alerts = graph.events_of_body("clean.lookahead_checker", "clean.lookahead.alert")
    assert len(checked) == 1 and len(alerts) == 1
    assert checked[0]["envelope"]["payload"]["lookahead"] is True
    assert alerts[0]["envelope"]["subject"] == "V.SYM"
    assert alerts[0]["envelope"]["meta"] == {"body": "clean.lookahead_checker"}
    assert alerts[0]["envelope"]["payload"] == {
        "id": "V.SYM", "ts": 53.6, "now": 3.6,
        "excess": 50.0, "action": "flag",
    }
    assert body.state["now"] == 3.6
    assert body.state["checked"] == 1 and body.state["violations"] == 1
    assert body.state["alerts"] == 1 and body.state["blocked"] == 0
    assert graph.pushed("market.bar.checked") == 1
    assert graph.pushed("clean.lookahead.alert") == 1


def test_block_action_intercepts(make_graph):
    """【lookahead_checker｜block 拦截不转发｜反｜R-F04-127】

    action=block：违规事件拦截不放行（blocked 计数、checked 流为空），
    正常事件照常透传；告警照常产出——回测可信度底线的强动作。
    """
    dsl = dsl_variant("clean.lookahead_checker", {"action": "block"})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("clock.time", "Evt", "clock.time", "clock",
                 {"now": 3.6}, ts=3.6)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "OK.SYM",
                 _bar("OK.SYM"), ts=3.0)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "BLK.SYM",
                 _bar("BLK.SYM"), ts=53.6)
    graph.run(1)
    body = graph.body("clean.lookahead_checker")
    checked = graph.events_of_body("clean.lookahead_checker", "market.bar.checked")
    alerts = graph.events_of_body("clean.lookahead_checker", "clean.lookahead.alert")
    assert len(checked) == 1 and len(alerts) == 1
    assert checked[0]["envelope"]["subject"] == "OK.SYM"
    assert "lookahead" not in checked[0]["envelope"]["payload"]
    assert alerts[0]["envelope"]["payload"]["action"] == "block"
    assert body.state["checked"] == 2 and body.state["violations"] == 1
    assert body.state["blocked"] == 1 and body.state["alerts"] == 1
    assert graph.pushed("market.bar.checked") == 1
    assert graph.pushed("clean.lookahead.alert") == 1


@pytest.mark.parametrize(
    "ts,violates",
    [(63.6, False), (64.0, True)],
    ids=["boundary_inclusive", "over_tolerance"],
)
def test_tolerance_boundary(make_graph, ts, violates):
    """【lookahead_checker｜容差含等号边界｜合｜R-F04-127】

    tolerance=60：ts-now 恰为 60 不算违规（> 判定），超 0.4 即违规。
    """
    dsl = dsl_variant("clean.lookahead_checker", {"tolerance": 60.0})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("clock.time", "Evt", "clock.time", "clock",
                 {"now": 3.6}, ts=3.6)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "TB.SYM",
                 _bar("TB.SYM"), ts=ts)
    graph.run(1)
    body = graph.body("clean.lookahead_checker")
    checked = graph.events_of_body("clean.lookahead_checker", "market.bar.checked")
    alerts = graph.events_of_body("clean.lookahead_checker", "clean.lookahead.alert")
    if violates:
        assert body.state["violations"] == 1 and len(alerts) == 1
        assert alerts[0]["envelope"]["payload"]["excess"] == round(ts - 3.6, 6)
    else:
        assert body.state["violations"] == 0 and len(alerts) == 0
        assert "lookahead" not in checked[0]["envelope"]["payload"]


def test_factory_config_errors(make_graph):
    """【lookahead_checker｜工厂配置反例｜反｜R-F04-127】

    工厂 _factory_lookahead_checker 预校验三反例：容差非数值/负数、
    动作非法；错误信息与源码逐字一致。
    """
    cases = [
        ({"tolerance": "x"}, "前视检查容差必须是数值"),
        ({"tolerance": -1.0}, "前视检查容差必须非负"),
        ({"action": "bogus"}, "前视检查动作必须是 flag/block"),
    ]
    for params, fragment in cases:
        dsl = dsl_variant("clean.lookahead_checker", params)
        with pytest.raises(ConfigError, match=fragment):
            make_graph(dsl=dsl)


def test_long_run_40_frames(full_graph):
    """【lookahead_checker｜长跑稳定性｜正｜R-F04-127】

    40 帧＝72 条对齐事件零违规；now 随时钟推进至 46.8（第 39 帧时钟）；
    block 计数恒零（flag 动作不拦截）。
    """
    graph = full_graph
    graph.run(40)
    body = graph.body("clean.lookahead_checker")
    assert body.state["now"] == 46.8
    assert body.state["checked"] == 72 and body.state["violations"] == 0
    assert body.state["alerts"] == 0 and body.state["blocked"] == 0
    assert graph.pushed("market.bar.checked") == 72
    assert graph.pushed("clean.lookahead.alert") == 0


def test_determinism_replay(make_graph, full_graph):
    """【lookahead_checker｜确定性重放｜正｜R-F02-406】

    同 seed 重放 10 帧 digest 逐字节一致。
    """
    graph = full_graph
    graph.run(10)
    assert replay_digest(make_graph, BUSINESS_DSL, 10) == graph.digest()
