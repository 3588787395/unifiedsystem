# -*- coding: utf-8 -*-
"""survivorship_adjuster（幸存者偏差修正）统一体完整测试——B02 clean 域 7/13。

r_specific：R-F04-128（F-CLEAN-8 幸存者偏差修正：历史视图包含已退市
    股票——退市标的带 delisted 标记照常透传，回测看到完整历史成分
    而非仅存活的股票）。

§1 真实配置：BUSINESS_DSL 实例节点 clean.survivorship_adjuster
    （params {delisted: []}）；订阅 market.bar.aligned、产出
    data.survivorship.view（无下游订阅——E3 悬空流）。
§2 全系统上下文：真实 95 体图全量运行；活行情四标的全部存续，
    逐条进历史视图；universe 逐标的记最后出现时间。
§3 功能面：delisted 标记不拦截、universe 最后出现时间取最大、
    事件全量透传、工厂校验反例、状态遥测。
"""
import pytest

from bodies.business import SurvivorshipAdjusterBody
from config.business_graph import BUSINESS_DSL
from conftest import ConfigError, dsl_variant, replay_digest


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "clean.survivorship_adjuster":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 clean.survivorship_adjuster 节点")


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
    """【survivorship_adjuster｜DSL 实例与装配｜合｜R-F04-128/R-F10-010】

    真实配置实例：空退市列表（活行情全存续）；初始状态空成分零计数；
    产出流无订阅者（E3 悬空）。
    """
    node = _node()
    assert node["type"] == "survivorship_adjuster"
    assert node["params"] == {"delisted": []}
    assert node["subscribe"] == ["market.bar.aligned"]
    assert node["produce"] == ["data.survivorship.view"]
    graph = full_graph
    body = graph.body("clean.survivorship_adjuster")
    assert isinstance(body, SurvivorshipAdjusterBody)
    assert body.state == {
        "delisted": [], "universe": {}, "views": 0, "passed": 0,
    }
    assert body.stats() == {
        "delisted": 0, "universe": 0, "views": 0, "passed": 0,
    }
    assert graph.engine.subscription_table["data.survivorship.view"] == []  # 悬空


def test_quiet_before_first_aligned(full_graph):
    """【survivorship_adjuster｜静默空批｜正｜R-F04-128】

    首帧无对齐输入：零视图零通过空成分。
    """
    graph = full_graph
    graph.run(1)
    body = graph.body("clean.survivorship_adjuster")
    assert body.state["views"] == 0 and body.state["passed"] == 0
    assert body.state["universe"] == {}
    assert graph.pushed("data.survivorship.view") == 0


def test_live_view_passthrough(full_graph):
    """【survivorship_adjuster｜活数据全量入视图｜正｜R-F04-128】

    10 帧＝12 条对齐事件全量进历史视图：payload/subject/ts 原样
    （无 delisted 键——四标的均存续）；universe 每标的最后出现
    时间 7.2（第二源＝该标的最大事件 ts）。
    """
    graph = full_graph
    graph.run(10)
    body = graph.body("clean.survivorship_adjuster")
    aligned = graph.events_of_body("clean.time_aligner", "market.bar.aligned")
    views = graph.events_of_body("clean.survivorship_adjuster", "data.survivorship.view")
    assert len(aligned) == 12 and len(views) == 12
    assert body.state["views"] == 12 and body.state["passed"] == 12
    expected_universe = {}
    for record in aligned:
        payload = record["envelope"]["payload"]
        ts = record["envelope"]["ts"]
        last = expected_universe.get(payload["id"])
        expected_universe[payload["id"]] = max(last, ts) if last else ts
    assert body.state["universe"] == expected_universe  # 第二源复算
    assert body.state["universe"] == {
        "000001.SZ": 7.2, "000858.SZ": 7.2, "600000.SH": 7.2, "600519.SH": 7.2,
    }
    for source, forwarded in zip(aligned, views):
        assert forwarded["envelope"]["payload"] == source["envelope"]["payload"]
        assert forwarded["envelope"]["subject"] == source["envelope"]["subject"]
        assert forwarded["envelope"]["ts"] == source["envelope"]["ts"]
    assert graph.pushed("data.survivorship.view") == 12


def test_delisted_marked_not_dropped(make_graph):
    """【survivorship_adjuster｜退市标记不拦截｜反｜R-F04-128】

    退市标的带 delisted=True 照常进历史视图（不丢弃——保证回测
    看到完整历史成分）；存续标的不打标；两者都计入成分与视图。
    """
    dsl = dsl_variant("clean.survivorship_adjuster",
                      {"delisted": ["DL.SYM"]})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "DL.SYM",
                 _bar("DL.SYM"), ts=100.0)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "LV.SYM",
                 _bar("LV.SYM"), ts=100.0)
    graph.run(1)
    body = graph.body("clean.survivorship_adjuster")
    views = graph.events_of_body("clean.survivorship_adjuster", "data.survivorship.view")
    assert len(views) == 2
    by_subject = {v["envelope"]["subject"]: v["envelope"]["payload"] for v in views}
    assert by_subject["DL.SYM"]["delisted"] is True  # 标记不拦截
    assert "delisted" not in by_subject["LV.SYM"]
    assert body.state["delisted"] == ["DL.SYM"]
    assert body.state["universe"] == {"DL.SYM": 100.0, "LV.SYM": 100.0}
    assert body.state["views"] == 2 and body.state["passed"] == 2
    assert body.stats() == {"delisted": 1, "universe": 2, "views": 2, "passed": 2}


def test_universe_last_seen_max(make_graph):
    """【survivorship_adjuster｜最后出现时间取最大｜合｜R-F04-128】

    同标的乱序到达（50.0 后 10.0）：universe 取最大出现时间 50.0
    （单调不回退）；两条都进视图。
    """
    graph = make_graph()
    graph.run(1)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "MX.SYM",
                 _bar("MX.SYM"), ts=50.0)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "MX.SYM",
                 _bar("MX.SYM"), ts=10.0)
    graph.run(1)
    body = graph.body("clean.survivorship_adjuster")
    views = graph.events_of_body("clean.survivorship_adjuster", "data.survivorship.view")
    assert len(views) == 2
    assert body.state["universe"] == {"MX.SYM": 50.0}  # 取最大不回退


def test_factory_config_errors(make_graph):
    """【survivorship_adjuster｜工厂配置反例｜反｜R-F04-128】

    工厂 _factory_survivorship_adjuster 预校验反例：退市列表非数组、
    列表项非字符串/空串；错误信息与源码逐字一致。
    """
    cases = [
        ({"delisted": "x"}, "退市股票列表必须是数组"),
        ({"delisted": 123}, "退市股票列表必须是数组"),
        ({"delisted": [""]}, "退市股票列表每项必须是非空字符串"),
        ({"delisted": [123]}, "退市股票列表每项必须是非空字符串"),
    ]
    for params, fragment in cases:
        dsl = dsl_variant("clean.survivorship_adjuster", params)
        with pytest.raises(ConfigError, match=fragment):
            make_graph(dsl=dsl)


def test_long_run_40_frames(full_graph):
    """【survivorship_adjuster｜长跑稳定性｜正｜R-F04-128】

    40 帧＝72 条对齐事件全量入视图；成分四标的最后出现时间 43.2
    （第 36 个交易时段）；视图计数与通过计数一致。
    """
    graph = full_graph
    graph.run(40)
    body = graph.body("clean.survivorship_adjuster")
    assert body.state["views"] == 72 and body.state["passed"] == 72
    assert body.state["universe"] == {
        "000001.SZ": 43.2, "000858.SZ": 43.2,
        "600000.SH": 43.2, "600519.SH": 43.2,
    }
    assert body.stats() == {"delisted": 0, "universe": 4, "views": 72,
                            "passed": 72}
    assert graph.pushed("data.survivorship.view") == 72


def test_determinism_replay(make_graph, full_graph):
    """【survivorship_adjuster｜确定性重放｜正｜R-F02-406】

    同 seed 重放 10 帧 digest 逐字节一致。
    """
    graph = full_graph
    graph.run(10)
    assert replay_digest(make_graph, BUSINESS_DSL, 10) == graph.digest()
