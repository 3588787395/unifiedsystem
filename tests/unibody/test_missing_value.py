# -*- coding: utf-8 -*-
"""missing_value（缺失值处理）统一体完整测试——B02 clean 域 4/13。

r_specific：R-F04-122（F-CLEAN-2 缺失值处理：缺失值不能静默忽略，
    要么填充要么显式标记，让下游知道"这个值不可用"）。

§1 真实配置：BUSINESS_DSL 实例节点 clean.missing_value（params
    {strategy: ffill, fields: [open,high,low,close,volume], window: 20,
    max_pending: 8, strict_date: false}）；订阅 market.bar.aligned、
    产出 market.bar.filled（无下游订阅——E3 悬空流）。
§2 全系统上下文：真实 95 体图全量运行；活行情五字段齐全，正常逐条
    透传不填充；历史（有效值）按标的×字段滚动窗口记录。
§3 功能面：四策略（ffill/mean/interp/mark）与降级链（mean 样本不足
    降 ffill、ffill 无历史降标记、interp 超上限降标记）、filled/missing
    显式标注、strict_date、工厂校验六反例、状态遥测。
"""
import pytest

from bodies.business import MissingValueHandlerBody
from config.business_graph import BUSINESS_DSL
from conftest import ConfigError, dsl_variant, replay_digest

LIVE_PARAMS = {
    "strategy": "ffill",
    "fields": ["open", "high", "low", "close", "volume"],
    "window": 20,
    "max_pending": 8,
    "strict_date": False,
}


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "clean.missing_value":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 clean.missing_value 节点")


def _bar(subject, close, volume=100.0):
    """完整 Bar 载荷（close 可为 None 构造缺失）。"""
    return {
        "id": subject,
        "open": 10.0,
        "high": 12.0,
        "low": 9.0,
        "close": close,
        "volume": volume,
    }


def test_dsl_instance_and_wiring(full_graph):
    """【missing_value｜DSL 实例与装配｜合｜R-F04-122/R-F10-010】

    真实配置实例：五参数 ffill 策略；初始状态零计数空历史空缓冲；
    产出流下游 data.snapshotter（G8 观测回退接线）。
    """
    node = _node()
    assert node["type"] == "missing_value"
    assert node["params"] == LIVE_PARAMS
    assert node["subscribe"] == ["market.bar.aligned"]
    assert node["produce"] == ["market.bar.filled"]
    graph = full_graph
    body = graph.body("clean.missing_value")
    assert isinstance(body, MissingValueHandlerBody)
    assert body.state == {
        "strategy": "ffill",
        "fields": ["open", "high", "low", "close", "volume"],
        "window": 20,
        "max_pending": 8,
        "strict_date": False,
        "history": {},
        "pending": {},
        "passed": 0,
        "filled": 0,
        "marked": 0,
    }
    assert body.stats() == {"strategy": "ffill", "passed": 0, "filled": 0,
                            "marked": 0, "pending": 0}
    assert graph.engine.subscription_table["market.bar.filled"] == [
        "data.snapshotter"]


def test_quiet_before_first_aligned(full_graph):
    """【missing_value｜静默空批｜正｜R-F04-122】

    首帧无对齐输入：零通过零填充零标记。
    """
    graph = full_graph
    graph.run(1)
    body = graph.body("clean.missing_value")
    assert body.state["passed"] == 0 and body.state["filled"] == 0
    assert body.state["marked"] == 0
    assert graph.pushed("market.bar.filled") == 0


def test_live_passthrough_identity(full_graph):
    """【missing_value｜活数据透传与历史记录｜正｜R-F04-122】

    10 帧＝12 条对齐事件（五字段齐全）：逐条原样透传（payload 不加
    filled/missing 键、subject/ts 不变）；有效值滚动入历史——第二源
    按对齐载荷复算每标的每字段序列（3 批×4 标的）。
    """
    graph = full_graph
    graph.run(10)
    body = graph.body("clean.missing_value")
    aligned = graph.events_of_body("clean.time_aligner", "market.bar.aligned")
    filled = graph.events_of_body("clean.missing_value", "market.bar.filled")
    assert len(aligned) == 12 and len(filled) == 12
    assert body.state["passed"] == 12 and body.state["filled"] == 0
    assert body.state["marked"] == 0 and body.state["pending"] == {}
    assert body.stats() == {"strategy": "ffill", "passed": 12, "filled": 0,
                            "marked": 0, "pending": 0}
    for source, forwarded in zip(aligned, filled):
        assert forwarded["envelope"]["payload"] == source["envelope"]["payload"]
        assert forwarded["envelope"]["subject"] == source["envelope"]["subject"]
        assert forwarded["envelope"]["ts"] == source["envelope"]["ts"]
    expected_history = {}
    for record in aligned:
        payload = record["envelope"]["payload"]
        series = expected_history.setdefault(payload["id"], {})
        for field in LIVE_PARAMS["fields"]:
            series.setdefault(field, []).append(round(float(payload[field]), 6))
    assert body.state["history"] == expected_history  # 第二源复算


def test_ffill_fill_from_history(make_graph):
    """【missing_value｜ffill 前值填充｜正｜R-F04-122】

    同标的先有效后缺失：缺失字段回填上一有效值（10.0）；filled 显式
    标注填充字段；不产生 missing 键；计数 filled=1/marked=0；缺失值
    本身不入历史。
    """
    graph = make_graph()
    graph.run(1)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "FF.SYM",
                 _bar("FF.SYM", 10.0), ts=100.0)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "FF.SYM",
                 _bar("FF.SYM", None), ts=101.0)
    graph.run(1)
    body = graph.body("clean.missing_value")
    outputs = graph.events_of_body("clean.missing_value", "market.bar.filled")
    assert len(outputs) == 2
    second = outputs[1]["envelope"]["payload"]
    assert second["close"] == 10.0
    assert second["filled"] == ["close"]
    assert "missing" not in second
    assert body.state["passed"] == 2 and body.state["filled"] == 1
    assert body.state["marked"] == 0
    assert body.state["history"]["FF.SYM"]["close"] == [10.0]  # 缺失不入史


def test_mark_strategy_marks(make_graph):
    """【missing_value｜mark 显式标记｜正｜R-F04-122】

    mark 策略不填充：缺失字段保留原值（None）并写入 missing 显式
    标注；filled 计数不动、marked 计数收口；下游可见"这个值不可用"。
    """
    dsl = dsl_variant("clean.missing_value", {"strategy": "mark"})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "MK.SYM",
                 _bar("MK.SYM", 10.0), ts=100.0)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "MK.SYM",
                 _bar("MK.SYM", None), ts=101.0)
    graph.run(1)
    body = graph.body("clean.missing_value")
    outputs = graph.events_of_body("clean.missing_value", "market.bar.filled")
    assert len(outputs) == 2
    second = outputs[1]["envelope"]["payload"]
    assert second["close"] is None
    assert second["missing"] == ["close"]
    assert "filled" not in second
    assert body.state["passed"] == 2 and body.state["filled"] == 0
    assert body.state["marked"] == 1


def test_mean_strategy_fill(make_graph):
    """【missing_value｜mean 窗口均值填充｜正｜R-F04-122】

    mean 策略：最近 window 个有效值取均值填充（(10+12)/2=11.0）；
    filled 标注；填充值不入历史（统计不被填充污染）。
    """
    dsl = dsl_variant("clean.missing_value", {"strategy": "mean", "window": 3})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "MN.SYM",
                 _bar("MN.SYM", 10.0), ts=100.0)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "MN.SYM",
                 _bar("MN.SYM", 12.0), ts=101.0)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "MN.SYM",
                 _bar("MN.SYM", None), ts=102.0)
    graph.run(1)
    body = graph.body("clean.missing_value")
    outputs = graph.events_of_body("clean.missing_value", "market.bar.filled")
    assert len(outputs) == 3
    third = outputs[2]["envelope"]["payload"]
    assert third["close"] == 11.0  # (10+12)/2
    assert third["filled"] == ["close"]
    assert "missing" not in third
    assert body.state["filled"] == 1 and body.state["marked"] == 0
    assert body.state["history"]["MN.SYM"]["close"] == [10.0, 12.0]


def test_mean_degrades_to_ffill(make_graph):
    """【missing_value｜mean 样本不足降级 ffill｜合｜R-F04-122】

    mean 样本不足两成（仅 1 个有效值）：降级前值填充（10.0），
    不降级为标记——填充优先于标记。
    """
    dsl = dsl_variant("clean.missing_value", {"strategy": "mean"})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "DG.SYM",
                 _bar("DG.SYM", 10.0), ts=100.0)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "DG.SYM",
                 _bar("DG.SYM", None), ts=101.0)
    graph.run(1)
    body = graph.body("clean.missing_value")
    outputs = graph.events_of_body("clean.missing_value", "market.bar.filled")
    second = outputs[1]["envelope"]["payload"]
    assert second["close"] == 10.0  # 单样本降级前值
    assert second["filled"] == ["close"]
    assert "missing" not in second


def test_ffill_no_history_marks(make_graph):
    """【missing_value｜ffill 无历史降级标记｜反｜R-F04-122】

    首事件即缺失且无历史：无法填充则显式标记（missing=[close]），
    原值 None 保留放行——缺失不静默丢弃。
    """
    graph = make_graph()
    graph.run(1)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "NH.SYM",
                 _bar("NH.SYM", None), ts=100.0)
    graph.run(1)
    body = graph.body("clean.missing_value")
    outputs = graph.events_of_body("clean.missing_value", "market.bar.filled")
    assert len(outputs) == 1
    payload = outputs[0]["envelope"]["payload"]
    assert payload["close"] is None
    assert payload["missing"] == ["close"]
    assert "filled" not in payload
    assert body.state["marked"] == 1 and body.state["filled"] == 0


def test_interp_midpoint(make_graph):
    """【missing_value｜interp 前后中点插值｜正｜R-F04-122】

    interp 策略：缺失事件缓冲，等下一有效事件到达后取前后中点
    (10+20)/2=15.0 放行；结算顺序＝缓冲序；填充计数收口。
    """
    dsl = dsl_variant("clean.missing_value", {"strategy": "interp"})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "IP.SYM",
                 _bar("IP.SYM", 10.0), ts=100.0)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "IP.SYM",
                 _bar("IP.SYM", None), ts=101.0)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "IP.SYM",
                 _bar("IP.SYM", 20.0), ts=102.0)
    graph.run(1)
    body = graph.body("clean.missing_value")
    outputs = graph.events_of_body("clean.missing_value", "market.bar.filled")
    assert len(outputs) == 3  # 缓冲件先于触发件放行
    closes = [o["envelope"]["payload"]["close"] for o in outputs]
    assert closes == [10.0, 15.0, 20.0]
    assert outputs[1]["envelope"]["payload"]["filled"] == ["close"]
    assert "missing" not in outputs[1]["envelope"]["payload"]
    assert body.state["passed"] == 3 and body.state["filled"] == 1
    assert body.state["marked"] == 0 and body.state["pending"] == {}
    assert body.state["history"]["IP.SYM"]["close"] == [10.0, 20.0]


def test_interp_overflow_marks(make_graph):
    """【missing_value｜interp 超上限降级标记｜反｜R-F04-122】

    interp 缓冲超过 max_pending（1）：FIFO 最早缓冲件降级标记放行
    （missing=[close]、原值 None）；最新件继续缓冲；pending 遥测
    收口=1。
    """
    dsl = dsl_variant("clean.missing_value", {"strategy": "interp",
                                              "max_pending": 1})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "OF.SYM",
                 _bar("OF.SYM", 10.0), ts=100.0)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "OF.SYM",
                 _bar("OF.SYM", None), ts=101.0)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "OF.SYM",
                 _bar("OF.SYM", None), ts=102.0)
    graph.run(1)
    body = graph.body("clean.missing_value")
    outputs = graph.events_of_body("clean.missing_value", "market.bar.filled")
    assert len(outputs) == 2  # 首件放行＋最早缓冲件降级放行；末件仍缓冲
    flushed = outputs[1]["envelope"]["payload"]
    assert flushed["close"] is None
    assert flushed["missing"] == ["close"]
    assert "filled" not in flushed
    assert body.state["passed"] == 2 and body.state["marked"] == 1
    assert body.state["filled"] == 0
    assert body.stats()["pending"] == 1
    assert set(body.state["pending"]) == {"OF.SYM"}


def test_strict_date_marks(make_graph):
    """【missing_value｜strict_date 日期标记｜合｜R-F04-122】

    strict_date=true：date 缺失同样显式标记（missing=[date]）；数值
    字段齐全不填充（close 原样保留）；默认（false）不检查 date——由
    TimeAligner 对齐键按事件时间兜底。
    """
    dsl = dsl_variant("clean.missing_value", {"strict_date": True})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "SD.SYM",
                 _bar("SD.SYM", 7.5), ts=100.0)  # 无 date 字段
    graph.run(1)
    body = graph.body("clean.missing_value")
    outputs = graph.events_of_body("clean.missing_value", "market.bar.filled")
    assert len(outputs) == 1
    payload = outputs[0]["envelope"]["payload"]
    assert payload["missing"] == ["date"]
    assert payload["close"] == 7.5  # 数值字段不受影响
    assert "filled" not in payload
    assert body.state["marked"] == 1


def test_factory_config_errors(make_graph):
    """【missing_value｜工厂配置反例｜反｜R-F04-122】

    工厂 _factory_missing_value 预校验反例：fields 非数组/空数组、
    window 非整数/小于 2、max_pending 非整数/小于 1、strategy 非法
    （构造器 ValueError 被工厂包装）；错误信息与源码逐字一致。
    """
    cases = [
        ({"fields": "x"}, "缺失值字段列表 fields 必须是非空数组"),
        ({"fields": []}, "缺失值字段列表 fields 必须是非空数组"),
        ({"window": "x"}, "缺失值均值窗口必须是整数"),
        ({"window": 1}, "缺失值均值窗口至少为 2"),
        ({"max_pending": "x"}, "interp 缓冲上限必须是整数"),
        ({"max_pending": 0}, "interp 缓冲上限必须为正整数"),
        ({"strategy": "bogus"}, "填充策略必须是 ffill/mean/interp/mark"),
    ]
    for params, fragment in cases:
        dsl = dsl_variant("clean.missing_value", params)
        with pytest.raises(ConfigError, match=fragment):
            make_graph(dsl=dsl)


def test_long_run_40_frames(full_graph):
    """【missing_value｜长跑稳定性｜正｜R-F04-122】

    40 帧＝18 个对齐批（72 条）：全部透传零填充零标记；历史滚动窗口
    每标的每字段 18 个有效值（未及 window=20 上限）；缓冲恒空。
    """
    graph = full_graph
    graph.run(40)
    body = graph.body("clean.missing_value")
    assert body.state["passed"] == 72 and body.state["filled"] == 0
    assert body.state["marked"] == 0 and body.state["pending"] == {}
    assert body.stats() == {"strategy": "ffill", "passed": 72, "filled": 0,
                            "marked": 0, "pending": 0}
    assert graph.pushed("market.bar.filled") == 72
    history = body.state["history"]
    assert set(history) == {"000001.SZ", "000858.SZ", "600000.SH", "600519.SH"}
    for series in history.values():
        assert set(series) == set(LIVE_PARAMS["fields"])
        for values in series.values():
            assert len(values) == 18


def test_determinism_replay(make_graph, full_graph):
    """【missing_value｜确定性重放｜正｜R-F02-406】

    同 seed 重放 10 帧 digest 逐字节一致。
    """
    graph = full_graph
    graph.run(10)
    assert replay_digest(make_graph, BUSINESS_DSL, 10) == graph.digest()
