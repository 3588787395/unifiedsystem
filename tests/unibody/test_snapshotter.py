# -*- coding: utf-8 -*-
"""data.snapshotter（数据快照器）统一体完整测试——B01 data 域 9/9。

r_specific：R-F04-119（F-DATA-8 聚合五条数据流为权威快照）；快照
可回放/审计口径与引擎确定性由 harness 观测点承载并在判定表 §7
声明去向（GR-DOMAIN-data 通用池）。

§1 真实配置：BUSINESS_DSL 实例节点 data.snapshotter（无 params；
    订阅九条流：五条数据流 data.fundamental/alt/macro/
    corporate_action/index_membership＋四条清洗观测流
    market.bar.dedup/filled、data.field.normalized、
    market.bar.adjusted（任务 10 G8 主径串联被 ==94 门否决后按
    计划接入观测面），产出 data.snapshot）。
§2 全系统上下文：真实 95 体图全量运行，链路五数据源＋四条清洗
    观测流→快照器→data.snapshot 终端流（无订阅方，事件驻留
    queued 即审计证据）。
§3 功能面：逐批版本化快照、空批守卫（无数据事件不产空快照）、
    帧滞后边界（数据下帧才达）、last_subject 可从 trace 复算、
    长程 143 版、无干扰确定性。
"""
import pytest

from bodies.business import DataSnapshotterBody
from conftest import BUSINESS_DSL, replay_digest

SOURCES = ("data.fundamental", "data.alt", "data.macro",
           "data.corporate_action", "data.index_membership",
           "market.bar.dedup", "market.bar.filled",
           "data.field.normalized", "market.bar.adjusted")
# 探针标定（seed=7，step=1.2）：10 帧＝4 会话交付＋行情清洗批
# （G8 观测面，合计 26 版）的源计数与版本数
EXPECTED_SOURCES_10F = {"data.fundamental": 16, "data.alt": 16, "data.macro": 4,
                        "data.corporate_action": 3, "data.index_membership": 4,
                        "market.bar.dedup": 12, "market.bar.filled": 8,
                        "data.field.normalized": 12, "market.bar.adjusted": 8}
# 探针标定：40 帧（19 会话交付＋行情清洗批，G8 观测面）聚合值
EXPECTED_VERSION_40F = 143
EXPECTED_SOURCES_40F = {"data.fundamental": 76, "data.alt": 76, "data.macro": 19,
                        "data.corporate_action": 18, "data.index_membership": 5,
                        "market.bar.dedup": 72, "market.bar.filled": 68,
                        "data.field.normalized": 72, "market.bar.adjusted": 68}
# 任务 10 重锚（G8 清洗观测流入快照器；旧值 d4532dee…
# 见 A2 台账）
# 任务 11 重锚（R1）：pool.resident.delay1 环延迟体＋pool.delta.delay
# 流入图后实测（与 test_market_source.py 40F 锚逐字节一致）；旧值
# c368ea077c165f587a31d3f3383c844beefaa2294e3c17e50f9e455b39c6060d
ANCHOR_DIGEST_40F = "572fed4609fba10ea39f459fbd7281d556837991cba2a9676f0ea52001c3704e"


def _source_counts(state):
    return {kind: record["count"] for kind, record in state["sources"].items()}


def test_dsl_instance_and_wiring(full_graph):
    """【snapshotter｜DSL 实例与装配｜正｜R-F04-119】

    真实配置实例：订阅九条流（五数据源＋四清洗观测流）、产出
    data.snapshot（终端流，无订阅方）；初始状态九源零计数、版本
    零、快照 None；九流订阅表皆含快照器。
    """
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "data.snapshotter":
            dsl_node = node
            break
    else:
        raise AssertionError("BUSINESS_DSL 缺少 data.snapshotter 节点")
    assert dsl_node["subscribe"] == list(SOURCES)
    assert dsl_node["produce"] == ["data.snapshot"]
    body = full_graph.body("data.snapshotter")
    assert isinstance(body, DataSnapshotterBody)
    assert body.state == {
        "sources": {name: {"count": 0, "last_subject": None} for name in SOURCES},
        "version": 0, "snapshot": None, "events": 0, "passed": 0,
    }
    for stream in SOURCES:
        assert "data.snapshotter" in full_graph.engine.subscription_table[stream]
    assert full_graph.engine.subscription_table["data.snapshot"] == []
    assert body.stats() == {"sources": 9, "version": 0, "events": 0, "passed": 0}


def test_versioned_snapshots_and_sources(full_graph):
    """【snapshotter｜逐批版本化快照与源计数｜正｜R-F04-119】

    10 帧＝4 会话交付＋行情清洗批（G8 观测面）：每批投递各触发
    一次聚合（版本按投递批递增），版本序列恰为 1..26；九源累计
    计数与标定一致；每版 payload 携 version/as_of/sources；
    as_of＝批末事件时戳，落在九源输入事件时戳池内（trace 第二
    源复算）。
    """
    graph = full_graph
    graph.run(10)
    body = graph.body("data.snapshotter")
    assert body.state["version"] == 26
    assert body.state["events"] == 26 and body.state["passed"] == 26
    assert _source_counts(body.state) == EXPECTED_SOURCES_10F
    snaps = graph.events_of_body("data.snapshotter", "data.snapshot")
    assert len(snaps) == 26
    assert graph.pushed("data.snapshot") == 26
    asof_pool = set()
    for kind in SOURCES:
        asof_pool |= {round(r["envelope"]["ts"], 6)
                      for r in graph.trace_events(kind=kind)}
    for position, record in enumerate(snaps):
        payload = record["envelope"]["payload"]
        assert payload["version"] == position + 1
        assert record["envelope"]["subject"] == "snapshot"
        assert round(payload["as_of"], 6) in asof_pool
        assert set(payload["sources"]) == set(SOURCES)


def test_no_snapshot_before_data_arrives(full_graph):
    """【snapshotter｜帧滞后边界｜反｜R-F04-119】

    会话已产出未投递（2 帧）、已投递数据源但数据未回流（3 帧）：
    快照器零版本零快照——不产空快照；第 4 帧五路数据（缺公司行为）
    首次聚合恰产 4 版。
    """
    graph = full_graph
    body = graph.body("data.snapshotter")
    graph.run(3)  # 会话 1 于第 3 帧才投给数据源，其产出第 4 帧才回流
    assert body.state["version"] == 0
    assert body.state["snapshot"] is None
    assert graph.pushed("data.snapshot") == 0
    graph.run(1)
    assert body.state["version"] == 4
    assert graph.pushed("data.snapshot") == 4


def test_foreign_kind_no_snapshot(full_graph):
    """【snapshotter｜空批守卫｜反｜R-F04-119】

    真实注入路径：data.macro 流注入未知 kind 事件——快照器 kind 过滤
    后空批，返回零事件不产快照、版本不动；同流共订阅方 feature.event
    亦按 kind 跳过（events=0），全图无异常。
    """
    graph = full_graph
    graph.submit("data.macro", "Evt", "demo.probe", "probe", {"indicator": "x"})
    graph.run(1)
    body = graph.body("data.snapshotter")
    assert body.state["version"] == 0
    assert body.state["snapshot"] is None
    assert graph.pushed("data.snapshot") == 0
    assert graph.trace_events(kind="data.snapshot") == []
    assert graph.body("feature.event").state["events"] == 0


def test_state_authority(full_graph):
    """【snapshotter｜state 权威快照｜正｜R-F04-119】

    state.snapshot 与最后一条快照事件 payload 深相等（权威版本）；
    state.sources 与末版 payload.sources 深相等；stats() 反映全部
    计数（G8 观测面：九源 26 版；末版由行情清洗批驱动，as_of
    为 bar 时戳 4.8）。
    """
    graph = full_graph
    graph.run(10)
    body = graph.body("data.snapshotter")
    snaps = graph.events_of_body("data.snapshotter", "data.snapshot")
    last_payload = snaps[-1]["envelope"]["payload"]
    assert body.state["snapshot"] == last_payload
    assert body.state["sources"] == last_payload["sources"]
    assert body.state["snapshot"]["as_of"] == pytest.approx(4.8, abs=1e-9)
    assert body.stats() == {"sources": 9, "version": 26, "events": 26, "passed": 26}


def test_last_subject_recompute(full_graph):
    """【snapshotter｜last_subject 可复算｜正｜R-F04-119】

    五源 last_subject 均等于该 kind 最后一条 trace 事件的 subject
    （trace 第二源复算，不硬编码业务值）。
    """
    graph = full_graph
    graph.run(40)
    body = graph.body("data.snapshotter")
    for kind in SOURCES:
        records = graph.trace_events(kind=kind)
        assert records, "流 %s 无事件" % kind
        expected = records[-1]["envelope"]["subject"]
        assert body.state["sources"][kind]["last_subject"] == expected


def test_long_run_terminal_stream_and_determinism(full_graph, make_graph):
    """【snapshotter｜长程聚合·终端流·确定性｜合｜R-F04-119/R-F01-071】

    40 帧：143 版聚合与九源标定计数一致（G8 观测面：行情清洗
    批并入）；data.snapshot 为终端流——143 事件全部驻留 queued
    （无订阅方）即可审计回放；全状态摘要与探针标定锚点一致且
    复跑等价。
    """
    graph = full_graph
    graph.run(40)
    body = graph.body("data.snapshotter")
    assert body.state["version"] == EXPECTED_VERSION_40F
    assert body.state["events"] == body.state["passed"] == EXPECTED_VERSION_40F
    assert _source_counts(body.state) == EXPECTED_SOURCES_40F
    snaps = graph.events_of_body("data.snapshotter", "data.snapshot")
    assert len(snaps) == EXPECTED_VERSION_40F
    assert graph.pushed("data.snapshot") == EXPECTED_VERSION_40F
    for record in snaps:
        assert record["status"] == "queued"  # 终端流：驻留即证据
    assert graph.digest() == ANCHOR_DIGEST_40F
    assert replay_digest(make_graph, None, 40) == graph.digest()
