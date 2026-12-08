# -*- coding: utf-8 -*-
"""outlier_detector（异常值检测）统一体完整测试——B02 clean 域 5/13。

r_specific：R-F04-123（F-CLEAN-3 异常值检测：滚动 z-score 标记或
    剔除，并产出告警事件——检测到异常不能悄悄改数据）。

§1 真实配置：BUSINESS_DSL 实例节点 clean.outlier_detector（params
    {fields: [close], window: 20, k: 3.0, min_points: 5, action: mark}）；
    订阅 market.bar.aligned、产出 market.bar.scored 与
    clean.outlier.alert（均无下游订阅——E3 悬空流）。
§2 全系统上下文：真实 94 体图全量运行；活行情每标的 3 个样本
    （10 帧）不足 min_points=5，z 检查不触发、透传不打标。
§3 功能面：滚动统计（均值/总体标准差/中位数）、|z|>k 判异常、
    mark/drop 两动作、告警事件（fields/action/zscores/rolling）、
    min_points 门控、非数值跳过、工厂校验反例、状态遥测。
"""
import pytest

from bodies.business import OutlierDetectorBody
from config.business_graph import BUSINESS_DSL
from conftest import ConfigError, dsl_variant, replay_digest

LIVE_PARAMS = {
    "fields": ["close"],
    "window": 20,
    "k": 3.0,
    "min_points": 5,
    "action": "mark",
}


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "clean.outlier_detector":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 clean.outlier_detector 节点")


def _bar(subject, close):
    return {
        "id": subject,
        "open": 10.0,
        "high": 12.0,
        "low": 9.0,
        "close": close,
        "volume": 1000.0,
    }


def _rolling(series):
    """第二源：滚动统计原始值（均值/总体标准差/中位数），与源码同式
    独立复算（不取整——z-score 用原始 std 计算）。"""
    count = len(series)
    mean = sum(series) / count
    var = sum((value - mean) ** 2 for value in series) / count
    std = var ** 0.5
    ordered = sorted(series)
    mid = count // 2
    median = (
        ordered[mid]
        if count % 2
        else round((ordered[mid - 1] + ordered[mid]) / 2.0, 6)
    )
    return mean, std, median


def _rolling_dict(series):
    """第二源：引擎滚动统计字典形态（mean/std 取 6 位）。"""
    mean, std, median = _rolling(series)
    return {"mean": round(mean, 6), "std": round(std, 6), "median": median}


def test_dsl_instance_and_wiring(full_graph):
    """【outlier_detector｜DSL 实例与装配｜合｜R-F04-123/R-F10-010】

    真实配置实例：mark 动作 z=3 阈值；初始状态零计数空历史空滚动；
    两条产出流均无订阅者（E3 悬空）。
    """
    node = _node()
    assert node["type"] == "outlier_detector"
    assert node["params"] == LIVE_PARAMS
    assert node["subscribe"] == ["market.bar.aligned"]
    assert node["produce"] == ["market.bar.scored", "clean.outlier.alert"]
    graph = full_graph
    body = graph.body("clean.outlier_detector")
    assert isinstance(body, OutlierDetectorBody)
    assert body.state == {
        "fields": ["close"],
        "window": 20,
        "k": 3.0,
        "min_points": 5,
        "action": "mark",
        "history": {},
        "rolling": {},
        "passed": 0,
        "flagged": 0,
        "dropped": 0,
        "alerts": 0,
    }
    assert body.stats() == {
        "window": 20, "k": 3.0, "min_points": 5, "action": "mark",
        "passed": 0, "flagged": 0, "dropped": 0, "alerts": 0,
    }
    assert graph.engine.subscription_table["market.bar.scored"] == []  # 悬空
    assert graph.engine.subscription_table["clean.outlier.alert"] == []  # 悬空


def test_quiet_before_first_aligned(full_graph):
    """【outlier_detector｜静默空批｜正｜R-F04-123】

    首帧无对齐输入：零通过零标记零告警。
    """
    graph = full_graph
    graph.run(1)
    body = graph.body("clean.outlier_detector")
    assert body.state["passed"] == 0 and body.state["flagged"] == 0
    assert body.state["alerts"] == 0
    assert graph.pushed("market.bar.scored") == 0
    assert graph.pushed("clean.outlier.alert") == 0


def test_live_normal_gate(full_graph):
    """【outlier_detector｜活数据样本门控透传｜正｜R-F04-123】

    10 帧＝12 条对齐事件：每标的仅 3 个样本（< min_points=5），
    z 检查不触发、滚动统计不产出——无异常不告警不误伤；事件原样
    透传（payload/subject/ts 不变、不加 outlier/zscores 键）；
    历史第二源按对齐载荷复算。
    """
    graph = full_graph
    graph.run(10)
    body = graph.body("clean.outlier_detector")
    aligned = graph.events_of_body("clean.time_aligner", "market.bar.aligned")
    scored = graph.events_of_body("clean.outlier_detector", "market.bar.scored")
    assert len(aligned) == 12 and len(scored) == 12
    assert body.state["passed"] == 12 and body.state["flagged"] == 0
    assert body.state["alerts"] == 0 and body.state["dropped"] == 0
    assert body.state["rolling"] == {}  # 样本不足不产出滚动统计
    expected_history = {}
    for record in aligned:
        payload = record["envelope"]["payload"]
        expected_history.setdefault(payload["id"], {}).setdefault(
            "close", []).append(round(float(payload["close"]), 6))
    assert body.state["history"] == expected_history  # 第二源复算
    for source, forwarded in zip(aligned, scored):
        assert forwarded["envelope"]["payload"] == source["envelope"]["payload"]
        assert forwarded["envelope"]["subject"] == source["envelope"]["subject"]
        assert forwarded["envelope"]["ts"] == source["envelope"]["ts"]
    assert graph.pushed("market.bar.scored") == 12


def test_clean_series_rolling_stats(make_graph):
    """【outlier_detector｜滚动统计第二源复算｜合｜R-F04-123】

    干净序列（z=0.354 < 3）不打标不告警；滚动统计（均值/总体标准差/
    中位数）按同式独立复算逐字段一致（含偶数样本中位数取中点）。
    """
    graph = make_graph()
    graph.run(1)
    closes = [10.0, 10.1, 9.9, 10.2, 9.8, 10.05]
    for close in closes:
        graph.submit("market.bar.aligned", "Evt", "market.bar.aligned",
                     "CL.SYM", _bar("CL.SYM", close), ts=100.0)
    graph.run(1)
    body = graph.body("clean.outlier_detector")
    outputs = graph.events_of_body("clean.outlier_detector", "market.bar.scored")
    assert len(outputs) == 6
    assert body.state["flagged"] == 0 and body.state["alerts"] == 0
    assert body.state["passed"] == 6
    assert body.state["rolling"]["CL.SYM"]["close"] == _rolling_dict(closes)
    assert body.state["history"]["CL.SYM"]["close"] == closes


def test_zscore_flag_and_alert(make_graph):
    """【outlier_detector｜z 越限标记与告警｜反｜R-F04-123】

    第 6 个值 20.0 偏离滚动均值 10.0 达 z=70.7（>k=3）：事件带
    outlier/zscores 标注转发；同时产出 clean.outlier.alert 告警
    （fields/action/zscores/rolling 齐全，meta kind=alert），告警
    先于打标事件放行；异常值照常入历史。
    """
    graph = make_graph()
    graph.run(1)
    closes = [10.0, 10.1, 9.9, 10.2, 9.8, 20.0]
    for close in closes:
        graph.submit("market.bar.aligned", "Evt", "market.bar.aligned",
                     "ZT.SYM", _bar("ZT.SYM", close), ts=100.0)
    graph.run(1)
    body = graph.body("clean.outlier_detector")
    prior_mean, prior_std, _ = _rolling(closes[:5])  # 原始均值/标准差
    zscore = abs(20.0 - prior_mean) / prior_std
    scored = graph.events_of_body("clean.outlier_detector", "market.bar.scored")
    alerts = graph.events_of_body("clean.outlier_detector", "clean.outlier.alert")
    assert len(scored) == 6 and len(alerts) == 1
    assert body.state["flagged"] == 1 and body.state["alerts"] == 1
    assert body.state["passed"] == 6 and body.state["dropped"] == 0
    flagged_payload = scored[-1]["envelope"]["payload"]
    assert flagged_payload["outlier"] == ["close"]
    assert flagged_payload["zscores"] == {"close": round(zscore, 6)}
    alert = alerts[0]
    assert alert["envelope"]["subject"] == "ZT.SYM"
    assert alert["envelope"]["meta"] == {
        "body": "clean.outlier_detector", "kind": "alert"}
    assert alert["envelope"]["payload"] == {
        "id": "ZT.SYM",
        "fields": ["close"],
        "action": "mark",
        "zscores": {"close": round(zscore, 6)},
        "rolling": {"close": _rolling_dict(closes)},  # 告警含记录后滚动统计
    }
    assert alert["seq"] < scored[-1]["seq"]  # 告警先于打标事件
    assert body.state["history"]["ZT.SYM"]["close"] == closes  # 异常值入史
    assert graph.pushed("clean.outlier.alert") == 1


def test_drop_action(make_graph):
    """【outlier_detector｜drop 剔除动作｜反｜R-F04-123】

    action=drop：越限事件仅告警不转发（dropped 计数、不放 scored）、
    正常事件照常透传；告警与 mark 动作同构。
    """
    dsl = dsl_variant("clean.outlier_detector", {"action": "drop"})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    closes = [10.0, 10.1, 9.9, 10.2, 9.8, 20.0]
    for close in closes:
        graph.submit("market.bar.aligned", "Evt", "market.bar.aligned",
                     "DP.SYM", _bar("DP.SYM", close), ts=100.0)
    graph.run(1)
    body = graph.body("clean.outlier_detector")
    scored = graph.events_of_body("clean.outlier_detector", "market.bar.scored")
    alerts = graph.events_of_body("clean.outlier_detector", "clean.outlier.alert")
    assert len(scored) == 5 and len(alerts) == 1  # 越限件不转发
    assert body.state["passed"] == 5 and body.state["dropped"] == 1
    assert body.state["flagged"] == 1 and body.state["alerts"] == 1
    assert alerts[0]["envelope"]["payload"]["action"] == "drop"
    assert graph.pushed("market.bar.scored") == 5
    assert graph.pushed("clean.outlier.alert") == 1


def test_min_points_gate(make_graph):
    """【outlier_detector｜min_points 门控｜合｜R-F04-123】

    样本未达 min_points（4 < 5）时野值（20.0）不触发 z 检查——
    门控防小样本误报；滚动统计同样不产出（{}）。
    """
    graph = make_graph()
    graph.run(1)
    for close in [10.0, 10.1, 9.9, 20.0]:
        graph.submit("market.bar.aligned", "Evt", "market.bar.aligned",
                     "GT.SYM", _bar("GT.SYM", close), ts=100.0)
    graph.run(1)
    body = graph.body("clean.outlier_detector")
    assert body.state["passed"] == 4 and body.state["flagged"] == 0
    assert body.state["alerts"] == 0 and body.state["rolling"] == {}
    assert body.state["history"]["GT.SYM"]["close"] == [10.0, 10.1, 9.9, 20.0]
    assert graph.pushed("market.bar.scored") == 4


def test_non_numeric_field_skipped(make_graph):
    """【outlier_detector｜非数值字段跳过｜合｜R-F04-123】

    close=None：字段解析失败即跳过（不入历史、不参与 z 检查），
    事件本身照常透传（透传不等于检测通过）；滚动统计保持不变。
    """
    graph = make_graph()
    graph.run(1)
    closes = [10.0, 10.1, 9.9, 10.2, 9.8]
    for close in closes:
        graph.submit("market.bar.aligned", "Evt", "market.bar.aligned",
                     "NN.SYM", _bar("NN.SYM", close), ts=100.0)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned",
                 "NN.SYM", _bar("NN.SYM", None), ts=101.0)
    graph.run(1)
    body = graph.body("clean.outlier_detector")
    scored = graph.events_of_body("clean.outlier_detector", "market.bar.scored")
    assert len(scored) == 6
    assert scored[-1]["envelope"]["payload"]["close"] is None  # 原样透传
    assert body.state["history"]["NN.SYM"]["close"] == closes  # None 不入史
    assert body.state["rolling"]["NN.SYM"]["close"] == _rolling_dict(closes)
    assert body.state["flagged"] == 0 and body.state["alerts"] == 0
    assert body.state["passed"] == 6


def test_factory_config_errors(make_graph):
    """【outlier_detector｜工厂配置反例｜反｜R-F04-123】

    工厂 _factory_outlier_detector 预校验十反例：fields 非数组/空、
    window 非整数/小于 2、k 非数值/非正、min_points 非整数/小于 2/
    超过窗口、action 非法；错误信息与源码逐字一致。
    """
    cases = [
        ({"fields": "x"}, "异常检测字段列表 fields 必须是非空数组"),
        ({"fields": []}, "异常检测字段列表 fields 必须是非空数组"),
        ({"window": "x"}, "异常检测滚动窗口必须是整数"),
        ({"window": 1}, "异常检测滚动窗口至少为 2"),
        ({"k": "x"}, "z-score 阈值 k 必须是数值"),
        ({"k": 0.0}, "z-score 阈值 k 必须为正数"),
        ({"min_points": "x"}, "异常检测最少样本数必须是整数"),
        ({"min_points": 1}, "异常检测最少样本数至少为 2"),
        ({"min_points": 21}, "异常检测最少样本数不能超过窗口"),
        ({"action": "bogus"}, "异常动作 action 必须是 mark/drop"),
    ]
    for params, fragment in cases:
        dsl = dsl_variant("clean.outlier_detector", params)
        with pytest.raises(ConfigError, match=fragment):
            make_graph(dsl=dsl)


def test_long_run_40_frames(full_graph):
    """【outlier_detector｜长跑稳定性｜正｜R-F04-123】

    40 帧＝72 条对齐事件：活行情波动正常（|z|<=3）零标记零告警；
    历史滚动窗口每标的 18 个有效值（未及 window=20 上限）；滚动
    统计与历史同式复算一致（状态自洽）。
    """
    graph = full_graph
    graph.run(40)
    body = graph.body("clean.outlier_detector")
    assert body.state["passed"] == 72 and body.state["flagged"] == 0
    assert body.state["alerts"] == 0 and body.state["dropped"] == 0
    assert graph.pushed("market.bar.scored") == 72
    assert graph.pushed("clean.outlier.alert") == 0
    history = body.state["history"]
    rolling = body.state["rolling"]
    assert set(history) == {"000001.SZ", "000858.SZ", "600000.SH", "600519.SH"}
    assert set(rolling) == set(history)
    for symbol, series in history.items():
        assert len(series["close"]) == 18
        assert rolling[symbol]["close"] == _rolling_dict(series["close"])


def test_determinism_replay(make_graph, full_graph):
    """【outlier_detector｜确定性重放｜正｜R-F02-406】

    同 seed 重放 10 帧 digest 逐字节一致。
    """
    graph = full_graph
    graph.run(10)
    assert replay_digest(make_graph, BUSINESS_DSL, 10) == graph.digest()
