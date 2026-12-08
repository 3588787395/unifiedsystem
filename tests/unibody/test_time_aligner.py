# -*- coding: utf-8 -*-
"""time_aligner（多源时间对齐）统一体完整测试——B02 clean 域 1/13。

r_specific：R-F04-121（F-CLEAN-1 时间对齐：对齐键 date 优先/ts 兜底、
    键内同名标的最新源胜出、成批零滞后放行、align_key/align_batch/
    align_width 批次标注）；引擎/总线观测（分区吞吐统计、幂等重放
    R-F02-406 引擎侧）由本 harness 观测点承载，判定表 §7 声明去向。

§1 真实配置：BUSINESS_DSL 实例节点 clean.time_aligner（type
    time_aligner、无 params——工厂 _factory_time_aligner 不读参数）；
    订阅 market.bar.routed、产出 market.bar.aligned。
§2 全系统上下文：真实 94 体图全量运行，链路
    market.bar.routed → clean.time_aligner → market.bar.aligned
    → 9 个真实下游（校验/缺失/异常/前视/幸存者＋4 因子信号体）。
§3 功能面：对齐键、键内标的级最新胜出、批末按键升序·键内标的升序
    冲洗（同帧零滞后）、标注三键、状态 buffered/batches/aligned/
    last_key、stats 遥测、工厂零校验（垃圾参数照常装配——符合设计）。
"""
import pytest

from bodies.business import TimeAlignerBody
from config.business_graph import BUSINESS_DSL
from conftest import dsl_variant, replay_digest

ALIGNED_SUBSCRIBERS = {
    "clean.bar_validator",
    "clean.missing_value",
    "clean.outlier_detector",
    "clean.lookahead_checker",
    "clean.survivorship_adjuster",
    "factor.turnover",
    "factor.liquidity",
    "signal.timing",
    "signal.mean_reversion",
}


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "clean.time_aligner":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 clean.time_aligner 节点")


def _ts_key(ts):
    """第二源：无 date 时的对齐键（bodies/business.py _align_key）。"""
    return "ts:%.6f" % float(ts)


def test_dsl_instance_and_wiring(full_graph):
    """【time_aligner｜DSL 实例与装配｜合｜R-F04-121】

    真实配置实例：节点无 params、订阅 market.bar.routed、产出
    market.bar.aligned；引擎装配后初始状态空缓冲零批次；stats 遥测
    与状态一致；9 个真实下游订阅对齐流。
    """
    node = _node()
    assert node["type"] == "time_aligner"
    assert not (node.get("params") or {})  # 工厂不读参数
    assert node["subscribe"] == ["market.bar.routed"]
    assert node["produce"] == ["market.bar.aligned"]
    graph = full_graph
    body = graph.body("clean.time_aligner")
    assert isinstance(body, TimeAlignerBody)
    assert body.state == {"buffered": {}, "batches": 0, "aligned": 0, "last_key": None}
    assert body.stats() == {"buffered": 0, "batches": 0, "aligned": 0, "last_key": None}
    assert set(graph.engine.subscription_table["market.bar.routed"]) == {
        "clean.deduplicator", "clean.time_aligner"
    }
    assert set(graph.engine.subscription_table["market.bar.aligned"]) == ALIGNED_SUBSCRIBERS


def test_quiet_before_first_batch(full_graph):
    """【time_aligner｜静默空批｜正｜R-F04-121】

    首帧无对齐输入：零产出、零批次、缓冲不残留。
    """
    graph = full_graph
    graph.run(1)
    body = graph.body("clean.time_aligner")
    assert body.state == {"buffered": {}, "batches": 0, "aligned": 0, "last_key": None}
    assert graph.pushed("market.bar.aligned") == 0
    assert graph.events_of_body("clean.time_aligner", "market.bar.aligned") == []


def test_live_batching_latest_wins_and_annotations(full_graph):
    """【time_aligner｜成批对齐与标注｜正｜R-F04-121】

    10 帧＝3 个对齐批（12 条）：批 ts 保序 2.4/4.8/7.2；每批 4 标的
    按符号升序冲洗；同标的跨批后值胜出（batch 2 为最新价）；标注三键
    align_key/align_batch/align_width；payload 除标注外与路由事件逐字
    段一致；last_key＝末批键；缓冲零残留。
    """
    graph = full_graph
    graph.run(10)
    body = graph.body("clean.time_aligner")
    aligned = graph.events_of_body("clean.time_aligner", "market.bar.aligned")
    routed = graph.events_of_body("data.bar_router", "market.bar.routed")
    assert len(aligned) == 12 and len(routed) == 16
    assert body.state["batches"] == 3
    assert body.state["aligned"] == 12
    assert body.state["buffered"] == {}
    assert body.state["last_key"] == _ts_key(7.2)
    assert body.stats() == {"buffered": 0, "batches": 3, "aligned": 12,
                            "last_key": _ts_key(7.2)}
    assert graph.pushed("market.bar.aligned") == 12
    # 第二源：路由载荷按 (id, ts) 索引后逐字段比对（原样保留＋三键标注）
    routed_by_key = {}
    for record in routed:
        envelope = record["envelope"]
        routed_by_key[(envelope["payload"]["id"], envelope["ts"])] = envelope["payload"]
    for index, record in enumerate(aligned):
        envelope = record["envelope"]
        payload = envelope["payload"]
        batch = index // 4
        assert payload["align_batch"] == batch
        assert payload["align_width"] == 4
        assert payload["align_key"] == _ts_key(envelope["ts"])
        assert envelope["ts"] == (2.4, 4.8, 7.2)[batch]
        source = routed_by_key[(payload["id"], envelope["ts"])]
        for field, value in source.items():
            assert payload[field] == value  # 原样保留
    for start in (0, 4, 8):
        batch_subjects = [r["envelope"]["payload"]["id"] for r in aligned[start:start + 4]]
        assert batch_subjects == sorted(batch_subjects)  # 键内标的升序
        assert set(batch_subjects) == {"000001.SZ", "000858.SZ", "600000.SH", "600519.SH"}


def test_flush_is_zero_lag_on_arrival_frame(make_graph):
    """【time_aligner｜零滞后同帧冲洗｜正｜R-F04-121】

    到批帧即冲洗：第 5 帧收到首个路由批后当帧放行 4 条（无跨帧滞留），
    缓冲不残留；后续批次逐帧跟进。
    """
    graph = make_graph()
    graph.run(4)
    body = graph.body("clean.time_aligner")
    assert body.state["aligned"] == 0  # 第 4 帧路由批未及投递
    graph.run(1)
    assert body.state == {"buffered": {}, "batches": 1, "aligned": 4,
                          "last_key": _ts_key(2.4)}
    assert graph.pushed("market.bar.aligned") == 4
    graph.run(2)
    assert body.state == {"buffered": {}, "batches": 2, "aligned": 8,
                          "last_key": _ts_key(4.8)}


def test_date_key_coalesce_latest_wins(make_graph):
    """【time_aligner｜date 键合并与 ts 兜底｜合｜R-F04-121】

    同批 4 条路由事件：AAA 两条同 date（后到更新源覆盖前值）、BBB
    同 date 共键、CCC 无 date 走 ts:%.6f 兜底键；批末按键升序成批冲洗
    （date 批宽 2 先于 ts 批宽 1）；AAA 取后值 3.0；last_key＝末条输入
    事件键；状态/统计一致。
    """
    graph = make_graph()
    graph.run(1)
    base = {"open": 1.0, "high": 2.0, "low": 0.5, "volume": 100.0}
    graph.submit("market.bar.routed", "Evt", "market.bar.routed", "AAA.SYM",
                 dict(base, id="AAA.SYM", close=1.0, date="2024-01-05"), ts=90.0)
    graph.submit("market.bar.routed", "Evt", "market.bar.routed", "AAA.SYM",
                 dict(base, id="AAA.SYM", close=3.0, date="2024-01-05"), ts=91.0)
    graph.submit("market.bar.routed", "Evt", "market.bar.routed", "BBB.SYM",
                 dict(base, id="BBB.SYM", close=2.0, date="2024-01-05"), ts=92.0)
    graph.submit("market.bar.routed", "Evt", "market.bar.routed", "CCC.SYM",
                 dict(base, id="CCC.SYM", close=9.0), ts=99.0)
    graph.run(1)
    body = graph.body("clean.time_aligner")
    aligned = graph.events_of_body("clean.time_aligner", "market.bar.aligned")
    assert len(aligned) == 3
    assert [r["envelope"]["payload"]["id"] for r in aligned] == [
        "AAA.SYM", "BBB.SYM", "CCC.SYM"]
    payloads = [r["envelope"]["payload"] for r in aligned]
    assert payloads[0]["close"] == 3.0  # 同键同名标的后值胜出
    assert payloads[0]["align_key"] == "date:2024-01-05"
    assert payloads[0]["align_batch"] == 0 and payloads[0]["align_width"] == 2
    assert payloads[1]["align_key"] == "date:2024-01-05"
    assert payloads[1]["align_batch"] == 0 and payloads[1]["align_width"] == 2
    assert payloads[2]["align_key"] == _ts_key(99.0)
    assert payloads[2]["align_batch"] == 1 and payloads[2]["align_width"] == 1
    assert aligned[0]["envelope"]["ts"] == 91.0  # 输出 ts＝胜出事件 ts
    assert aligned[2]["envelope"]["ts"] == 99.0
    assert body.state == {"buffered": {}, "batches": 2, "aligned": 3,
                          "last_key": _ts_key(99.0)}
    assert body.stats() == {"buffered": 0, "batches": 2, "aligned": 3,
                            "last_key": _ts_key(99.0)}


def test_aligned_delivery_bodies(full_graph):
    """【time_aligner｜下游投递覆盖｜合｜GR-STREAM】

    对齐事件按流投递给全部 9 个真实订阅体（processed 记录 bodies 全集）；
    引擎不虚构消费者、不丢订阅。
    """
    graph = full_graph
    graph.run(10)
    records = graph.trace_events(kind="market.bar.aligned")
    assert len(records) == 12
    for record in records:
        assert record["status"] == "processed"
        assert set(record["bodies"]) == ALIGNED_SUBSCRIBERS


def test_no_factory_validation_junk_params(make_graph):
    """【time_aligner｜工厂零校验装配｜反｜R-F04-121】

    工厂 _factory_time_aligner 不读节点参数（设计如此）：垃圾参数原样
    通过装配，初始状态与缺省装配一致，运行静默不受影响。
    """
    dsl = dsl_variant("clean.time_aligner", {"junk": "x", "window": -5})
    graph = make_graph(dsl=dsl)
    body = graph.body("clean.time_aligner")
    assert isinstance(body, TimeAlignerBody)
    assert body.state == {"buffered": {}, "batches": 0, "aligned": 0, "last_key": None}
    graph.run(1)
    assert body.state["aligned"] == 0


def test_long_run_40_frames(full_graph):
    """【time_aligner｜长跑稳定性｜正｜R-F04-121】

    40 帧＝18 个对齐批（72 条）：批次/对齐计数与投递量第二源一致，
    缓冲零残留，last_key＝末批键 ts:43.200000。
    """
    graph = full_graph
    graph.run(40)
    body = graph.body("clean.time_aligner")
    assert body.state["batches"] == 18
    assert body.state["aligned"] == 72
    assert body.state["buffered"] == {}
    assert body.state["last_key"] == "ts:43.200000"
    assert body.stats() == {"buffered": 0, "batches": 18, "aligned": 72,
                            "last_key": "ts:43.200000"}
    assert graph.pushed("market.bar.aligned") == 72


def test_determinism_replay(make_graph, full_graph):
    """【time_aligner｜确定性重放｜正｜R-F02-406】

    同 seed 重放 10 帧 digest 逐字节一致（状态存储窗口无关口径）。
    """
    graph = full_graph
    graph.run(10)
    assert replay_digest(make_graph, BUSINESS_DSL, 10) == graph.digest()
