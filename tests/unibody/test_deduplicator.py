# -*- coding: utf-8 -*-
"""deduplicator（事件去重）统一体完整测试——B02 clean 域 3/13。

r_specific：R-F04-126（F-CLEAN-6 去重：幂等键集合带 TTL，重复事件
    丢弃）、R-F02-159（F-EVT-06 支持事件去重（幂等键）与重放）、
    R-F02-373（N-03 幂等：重放/重试不产生副作用）。

§1 真实配置：BUSINESS_DSL 实例节点 clean.deduplicator（params
    {ttl: 300.0, max_keys: 4096}）；订阅 market.bar.routed、产出
    market.bar.dedup（无下游订阅——E3 悬空流，禁止虚构消费者）。
§2 全系统上下文：真实 95 体图全量运行，与 clean.time_aligner 并联
    消费 market.bar.routed；活链路经 time_aligner，去重分支旁路挂
    观测（对齐流语义由 test_time_aligner 覆盖）。
§3 功能面：幂等键（显式 dedup_key 优先，否则 (id,date,close,volume)
    序列化）、TTL 内重复丢弃、TTL 边界（<= 判重）、过期可重过、
    有界键集（max_keys 先清过期再 LRU）、工厂校验四反例、
    状态 seen/passed/dropped。
"""
import json

import pytest

from bodies.business import DeduplicatorBody
from config.business_graph import BUSINESS_DSL
from conftest import ConfigError, dsl_variant, replay_digest


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "clean.deduplicator":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 clean.deduplicator 节点")


def _content_key(payload):
    """第二源：未声明 dedup_key 时的幂等键（bodies/business.py）。"""
    return json.dumps(
        [
            payload.get("id"),
            payload.get("date"),
            payload.get("close"),
            payload.get("volume"),
        ],
        sort_keys=True,
        ensure_ascii=False,
    )


def _dedup_key(payload):
    """第二源：完整幂等键（显式声明优先）。"""
    declared = payload.get("dedup_key")
    if declared is not None and str(declared):
        return str(declared)
    return _content_key(payload)


def test_dsl_instance_and_wiring(full_graph):
    """【deduplicator｜DSL 实例与装配｜合｜R-F04-126/R-F10-010】

    真实配置实例：params {ttl 300, max_keys 4096}、订阅 routed、产出
    market.bar.dedup；初始状态空键集；产出流下游 data.snapshotter
    （G8 观测回退接线）。
    """
    node = _node()
    assert node["type"] == "deduplicator"
    assert node["params"] == {"ttl": 300.0, "max_keys": 4096}
    assert node["subscribe"] == ["market.bar.routed"]
    assert node["produce"] == ["market.bar.dedup"]
    graph = full_graph
    body = graph.body("clean.deduplicator")
    assert isinstance(body, DeduplicatorBody)
    assert body.state == {"ttl": 300.0, "max_keys": 4096, "seen": {},
                          "passed": 0, "dropped": 0}
    assert body.stats() == {"ttl": 300.0, "max_keys": 4096, "keys": 0,
                            "passed": 0, "dropped": 0}
    assert set(graph.engine.subscription_table["market.bar.routed"]) == {
        "clean.deduplicator", "clean.time_aligner"}
    assert graph.engine.subscription_table["market.bar.dedup"] == [
        "data.snapshotter"]


def test_quiet_before_first_routed(full_graph):
    """【deduplicator｜静默空批｜正｜R-F04-126】

    首帧无路由输入：零通过零丢弃、键集空。
    """
    graph = full_graph
    graph.run(1)
    body = graph.body("clean.deduplicator")
    assert body.state["passed"] == 0 and body.state["dropped"] == 0
    assert body.state["seen"] == {}
    assert graph.pushed("market.bar.dedup") == 0


def test_live_unique_passthrough(full_graph):
    """【deduplicator｜活数据唯一键通过｜正｜R-F04-126】

    10 帧＝12 条路由事件：每条 (id,date,close,volume) 幂等键唯一
    （第二源 json.dumps 公式复算），全部通过零丢弃；输出 subject/payload
    与输入逐字段一致；键集与第二源一致。
    """
    graph = full_graph
    graph.run(10)
    body = graph.body("clean.deduplicator")
    routed = graph.events_of_body("data.bar_router", "market.bar.routed")
    passed = graph.events_of_body("clean.deduplicator", "market.bar.dedup")
    assert len(routed) == 16 and len(passed) == 12
    expected_keys = {_content_key(r["envelope"]["payload"]) for r in routed}
    assert len(expected_keys) == 16
    assert body.state["passed"] == 12 and body.state["dropped"] == 0
    assert set(body.state["seen"]) == {
        _content_key(r["envelope"]["payload"]) for r in routed[:12]}
    assert body.stats()["keys"] == 12
    assert graph.pushed("market.bar.dedup") == 12
    for source, forwarded in zip(routed[:12], passed):
        assert forwarded["envelope"]["payload"] == source["envelope"]["payload"]
        assert forwarded["envelope"]["subject"] == source["envelope"]["subject"]
        assert forwarded["envelope"]["ts"] == source["envelope"]["ts"]


def test_within_ttl_duplicate_dropped(make_graph):
    """【deduplicator｜TTL 内重复丢弃｜反｜R-F04-126/R-F02-159】

    同幂等键 300s 内重放：第二次出现判定重复丢弃（重放不产生副作用），
    键集不增长，仅首次事件产出。
    """
    graph = make_graph()
    graph.run(1)
    payload = {"id": "DUP.SYM", "close": 10.0, "volume": 100.0}
    graph.submit("market.bar.routed", "Evt", "market.bar.routed", "DUP.SYM",
                 dict(payload), ts=100.0)
    graph.submit("market.bar.routed", "Evt", "market.bar.routed", "DUP.SYM",
                 dict(payload), ts=200.0)
    graph.run(1)
    body = graph.body("clean.deduplicator")
    assert body.state["passed"] == 1 and body.state["dropped"] == 1
    assert set(body.state["seen"]) == {_content_key(payload)}
    assert body.state["seen"][_content_key(payload)] == 100.0  # 丢弃不刷新
    assert graph.pushed("market.bar.dedup") == 1


@pytest.mark.parametrize(
    "second_ts,expect_drop",
    [(400.0, True), (400.5, False)],
    ids=["boundary_300_inclusive", "boundary_over_300"],
)
def test_ttl_boundary(make_graph, second_ts, expect_drop):
    """【deduplicator｜TTL 边界含等号｜合｜R-F04-126】

    键时差恰为 TTL（300.0）仍判重（<=）；超出 0.5s 即过期重过，键时间
    刷新为新事件 ts。
    """
    graph = make_graph()
    graph.run(1)
    payload = {"id": "BND.SYM", "close": 10.0, "volume": 100.0}
    graph.submit("market.bar.routed", "Evt", "market.bar.routed", "BND.SYM",
                 dict(payload), ts=100.0)
    graph.submit("market.bar.routed", "Evt", "market.bar.routed", "BND.SYM",
                 dict(payload), ts=second_ts)
    graph.run(1)
    body = graph.body("clean.deduplicator")
    key = _content_key(payload)
    if expect_drop:
        assert body.state["passed"] == 1 and body.state["dropped"] == 1
        assert body.state["seen"][key] == 100.0
    else:
        assert body.state["passed"] == 2 and body.state["dropped"] == 0
        assert body.state["seen"][key] == second_ts  # 过期重过刷新键时间


def test_ttl_expiry_repass(make_graph):
    """【deduplicator｜TTL 过期可重过｜正｜R-F04-126/R-F02-373】

    键过期后同一幂等键重新通过（幂等键集合带 TTL 语义）；丢弃不刷新键
    时间，其后超 TTL 的重放以原键时间为基准放行。
    """
    graph = make_graph()
    graph.run(1)
    payload = {"id": "EXP.SYM", "close": 5.0, "volume": 50.0}
    graph.submit("market.bar.routed", "Evt", "market.bar.routed", "EXP.SYM",
                 dict(payload), ts=10.0)
    graph.submit("market.bar.routed", "Evt", "market.bar.routed", "EXP.SYM",
                 dict(payload), ts=200.0)  # 190 <= 300 丢弃
    graph.submit("market.bar.routed", "Evt", "market.bar.routed", "EXP.SYM",
                 dict(payload), ts=400.0)  # 390 > 300 以键时间 10 判过期
    graph.run(1)
    body = graph.body("clean.deduplicator")
    assert body.state["passed"] == 2 and body.state["dropped"] == 1
    assert body.state["seen"] == {_content_key(payload): 400.0}
    assert graph.pushed("market.bar.dedup") == 2


def test_declared_dedup_key_priority(make_graph):
    """【deduplicator｜显式 dedup_key 优先级｜合｜R-F04-126/R-F02-159】

    A（声明 SHARED）通过；B（声明 SHARED、内容不同）按声明键判重丢弃
    ——声明优先于内容；C（声明空串、内容与 A 相同）回退内容键通过
    ——A 占用的是声明键、内容键未被占用；D（声明空串、内容与 C 相同）
    按内容键判重丢弃；E（声明 UNIQ）通过。通过 3 丢弃 2，键集 3 个。
    """
    graph = make_graph()
    graph.run(1)
    a = {"id": "A.SYM", "close": 1.0, "volume": 10.0, "dedup_key": "SHARED"}
    b = {"id": "B.SYM", "close": 2.0, "volume": 20.0, "dedup_key": "SHARED"}
    c = {"id": "A.SYM", "close": 1.0, "volume": 10.0, "dedup_key": ""}
    d = {"id": "A.SYM", "close": 1.0, "volume": 10.0, "dedup_key": ""}
    e = {"id": "E.SYM", "close": 5.0, "volume": 50.0, "dedup_key": "UNIQ"}
    for payload, subject in ((a, "A.SYM"), (b, "B.SYM"), (c, "C.SYM"),
                             (d, "D.SYM"), (e, "E.SYM")):
        graph.submit("market.bar.routed", "Evt", "market.bar.routed",
                     subject, dict(payload), ts=100.0)
    graph.run(1)
    body = graph.body("clean.deduplicator")
    assert body.state["passed"] == 3 and body.state["dropped"] == 2
    assert set(body.state["seen"]) == {"SHARED", "UNIQ", _content_key(c)}
    assert body.stats()["keys"] == 3


def test_max_keys_lru_eviction(make_graph):
    """【deduplicator｜有界键集 LRU 淘汰｜合｜R-F04-126】

    max_keys=2：新键进入前先清过期、仍满则淘汰最旧时间戳键；被判重的
    键不刷新时间（K1@12 丢弃且键时间保持 10）；被淘汰键的重现按新键
    通过。终态键集 {K3:13, K1:14}，通过 4 丢弃 1。
    """
    dsl = dsl_variant("clean.deduplicator", {"max_keys": 2})
    graph = make_graph(dsl=dsl)
    graph.run(1)
    keys = ["K1", "K2", "K1", "K3", "K1"]
    stamps = [10.0, 11.0, 12.0, 13.0, 14.0]
    for key, ts in zip(keys, stamps):
        graph.submit("market.bar.routed", "Evt", "market.bar.routed", key,
                     {"id": key, "close": 1.0, "volume": 10.0}, ts=ts)
    graph.run(1)
    body = graph.body("clean.deduplicator")
    assert body.state["max_keys"] == 2
    assert body.state["passed"] == 4 and body.state["dropped"] == 1
    assert body.state["seen"] == {
        _content_key({"id": "K3", "close": 1.0, "volume": 10.0}): 13.0,
        _content_key({"id": "K1", "close": 1.0, "volume": 10.0}): 14.0,
    }
    assert body.stats()["keys"] == 2


def test_factory_config_errors(make_graph):
    """【deduplicator｜工厂配置反例｜反｜R-F04-126】

    工厂 _factory_deduplicator 预校验四反例：TTL 非数值/TTL 非正/
    键集上限非整数/键集上限 <1；错误信息与源码逐字一致（配置错误
    在装配期拦截，不留运行期隐患）。
    """
    cases = [
        ({"ttl": "x"}, "去重 TTL 必须是数值"),
        ({"ttl": -1.0}, "去重 TTL 必须为正数"),
        ({"max_keys": "x"}, "去重键集合上限必须是整数"),
        ({"max_keys": 0}, "去重键集合上限必须为正整数"),
    ]
    for params, fragment in cases:
        dsl = dsl_variant("clean.deduplicator", params)
        with pytest.raises(ConfigError, match=fragment):
            make_graph(dsl=dsl)


def test_long_run_40_frames(full_graph):
    """【deduplicator｜长跑稳定性与幂等｜正｜R-F04-126/R-F02-373】

    40 帧＝72 条路由事件：幂等键全唯一，通过 72 零丢弃；键集有界不
    失控（72 << 4096）；重放侧键集与统计一致。
    """
    graph = full_graph
    graph.run(40)
    body = graph.body("clean.deduplicator")
    assert body.state["passed"] == 72 and body.state["dropped"] == 0
    assert body.stats() == {"ttl": 300.0, "max_keys": 4096, "keys": 72,
                            "passed": 72, "dropped": 0}
    assert graph.pushed("market.bar.dedup") == 72


def test_determinism_replay(make_graph, full_graph):
    """【deduplicator｜确定性重放｜正｜R-F02-406】

    同 seed 重放 10 帧 digest 逐字节一致。
    """
    graph = full_graph
    graph.run(10)
    assert replay_digest(make_graph, BUSINESS_DSL, 10) == graph.digest()
