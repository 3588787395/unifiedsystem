# -*- coding: utf-8 -*-
"""任务 5.2 断链/错接/悬空检出与三分法裁决（A3，config 只读）。

【流｜裁决项｜R-FXX-NNN】逐流 R 溯源存于 _expected_streams.EXPECTED_STREAMS
[<stream>]["headline_rs"]（无候选的 5 条以 GR-STREAM＋域池兜底）；裁决证据锚点
（bodies/business.py docstring 行号、R id、机制行号）见任务 5 裁决文档
anomalies-adjudication.md，与本模块同源（同一分类集、同一证据规则）。

三分法裁决总表（原矩阵 100 流：矩阵异常 66 处＋market.bar.clean 宿漏记；
clean 34 流；任务 7 新增 exec 环延迟配套流 position.update.delay——clean 第 35 条，
不在原矩阵内；任务 11 新增池链吸收延迟配套流 pool.delta.delay——clean 第
36 条，不在原矩阵内）：

一、测试错（矩阵注记/清单错误，4 处，本模块逐处活证）：
  1. field.update.delta：矩阵 E1「无端点」注记错误——真实为复合体自环流
     clean.hotspot(scan) 产 → clean.hotspot(score) 收（bodies/business.py:2286-2332/
     2342-2396；活链证据见 test_matrix_error_field_update_delta_self_loop）。
  2. field.update：矩阵 E2「无生产者」注记错误——真实生产者 clean.hotspot、
     宿 view.dynamic_graph（见 test_matrix_error_field_update_wiring）。
  3. timer.ticks：矩阵宿清单漏记 clean.hotspot（score 子体过滤 subject∈
     {market.hotspot_score, clean.hotspot}，bodies/business.py:2353）。
  4. market.bar.clean：矩阵宿清单漏记 clean.hotspot（scan 子体订阅，
     bodies/business.py:2292）。两处见 test_matrix_error_sink_lists_missed_hotspot。

二、设计如此（E3×53，含任务 10 变更后新增 4 条）：
  - timer.ticks（E2）：无统一体生产者，唯一供给是引擎 _tick（engine/core.py:233-258）
    把 TimerHeap 到期项构造为 Tmr/timer.tick 事件注入；实测 29 枚全 processed、
    7 宿全覆盖、过滤宿只收自身 subject（见 test_e2_timer_ticks_by_design_live_supply）。
  - market.tick/order.book（任务 10 G7 由 E1 迁入）：data.market_source 行情通道
    旁路——主产出 market.bar 被 2 宿消费（结构性旁路面），tick/order.book
    分流无下游（见 test_e3_by_design_evidence）。
  - position.margin.alert/position.reconcile.alert（任务 10 G2/G3 新增）：只报
    不砍/只读对账的告警旁路，生产体 docstring 显式告警声明。
  - 其余 E3×49（BY_DESIGN_E3_STREAMS）：每条有正证据——生产体 docstring 显式
    advisory 旁路/估计/审计/观测/遥测声明（如 portfolio.optimizer L8117「产出
    portfolio.optimized（advisory，默认链无消费者）」、risk.gate L8256「超限产出
    审计链四节点事件」、exec.* L6056-6782「advisory 旁路」），或主产出被消费的
    结构性旁路面（pool.alert/pool.sorted：pool.delta/pool.snapshot 被 2+ 宿消费）。
  - 任务 10 迁出（E3 解除，不再悬空）：perf.alert/perf.health_report/
    position.adjustment（G4/G5/G6 延迟体接入）。

三、呈报不改（1 流，处置归业主；config 只读，测试零改动）：
  - E1×1 死声明流（ctl）：默认图无生产体、无订阅体、探针可入永不投递
    （见 test_e1_dead_streams_reported_unchanged）。market.tick/order.book
    原属本类，任务 10 G7 行情通道落地后获生产者迁入「设计如此」。
  - E3 呈报清零（任务 10 七缺口闭合）：原 E3×7 无正证据流
    （REPORT_E3_STREAMS——dedup/filled/normalized/adjusted 四数据面、
    event_driven/mean_reversion 两信号面、feature.prediction）已全部接入
    下游（data.snapshotter 观测兜底 / signal.conflict_resolver / signal.ranking），
    REPORT_E3_STREAMS 置空存档；原断言处置见 git 历史。
"""
from __future__ import annotations

import pytest

from _expected_streams import EXPECTED_STREAMS
from _probe_events import PROBE_EVENTS

# ---- 矩阵分类（type-coverage-map.json 冻结事实；矩阵只读） ----
_MATRIX_E1 = frozenset(
    stream_id for stream_id, value in EXPECTED_STREAMS.items()
    if value["anomaly_class"] == "E1"
)
_MATRIX_E2 = frozenset(
    stream_id for stream_id, value in EXPECTED_STREAMS.items()
    if value["anomaly_class"] == "E2"
)
_MATRIX_E3 = frozenset(
    stream_id for stream_id, value in EXPECTED_STREAMS.items()
    if value["anomaly_class"] == "E3"
)
_MATRIX_CORRECTIONS = frozenset(
    stream_id for stream_id, value in EXPECTED_STREAMS.items()
    if value["matrix_correction"]
)

# ---- 三分法裁决集（本模块为权威实现；anomalies-adjudication.md 同源） ----

#: 呈报不改（一）：E1 死声明流——接线或移除归业主决策，测试与文档零改动。
#: 任务 10 G7 行情通道落地后 market.tick/order.book 获得生产者 data.market_source
#: 迁入 E3「设计如此」（结构性旁路：主产出 market.bar 被消费），本集只剩 ctl。
E1_DEAD_STREAMS = frozenset({"ctl"})

#: 呈报不改（二）：E3 无正证据流——任务 10 七缺口闭合后全部接入下游
#: （数据面 4 条→data.snapshotter 观测兜底；信号面 2 条→signal.conflict_resolver；
#: feature.prediction→signal.ranking），本集清空存档（原 7 条见模块 docstring
#: 三、呈报不改；原断言处置见 git 历史）。
REPORT_E3_STREAMS = frozenset()

#: 设计如此（E3×53）＝E3 − 呈报：docstring 正证据或结构性旁路面。
BY_DESIGN_E3_STREAMS = _MATRIX_E3 - REPORT_E3_STREAMS

#: 设计如此（E2×1）：timer.ticks 活定时供给（引擎 _tick，core.py:233-258）。
BY_DESIGN_E2_STREAMS = frozenset({"timer.ticks"})

#: 「设计如此」docstring 正证据标记（advisory 旁路/估计/审计/观测/遥测族）。
ADVISORY_MARKERS = (
    "旁路", "advisory", "估计", "审计", "观测", "遥测", "跟踪", "分析",
    "导出", "告警", "报告", "监控", "视图", "快照", "通知", "渲染", "预警",
)


def _has_advisory_evidence(harness, stream_id: str) -> bool:
    """「设计如此」正证据：生产体 docstring 含 advisory/观测类标记，
    或生产体另有被消费的主产出（结构性旁路面，如 pool.alert 之于 pool.delta）。"""
    for body_id in EXPECTED_STREAMS[stream_id]["source"]:
        body = harness.engine.body_table[body_id]
        docstring = body.__class__.__doc__ or ""
        if any(marker in docstring for marker in ADVISORY_MARKERS):
            return True
        for other in body.produce:
            if other != stream_id and harness.subscribers_of(other):
                return True
    return False


# ======================= 三分法分类守卫 =======================

def test_three_way_classification_sets():
    """【流｜三分法守卫】分类集完整、互斥、与矩阵一致（107 流 / 58 处异常）。"""
    assert len(EXPECTED_STREAMS) == 107  # 任务 11 重锚：＋1 新流 pool.delta.delay（旧值 106，见 A2 台账）
    assert _MATRIX_E1 == E1_DEAD_STREAMS | {"field.update.delta"}, (
        "矩阵 E1 集不符：field.update.delta 的 E1 注记为测试错（自环流），"
        "真实死声明流仅 ctl（market.tick/order.book 任务 10 G7 迁入 E3）"
    )
    assert _MATRIX_E2 == {"field.update", "timer.ticks"}, (
        "矩阵 E2 集不符：field.update 的 E2 注记为测试错（真实生产者 clean.hotspot）"
    )
    assert _MATRIX_CORRECTIONS == {
        "field.update", "field.update.delta", "market.bar.clean", "timer.ticks",
    }, "矩阵更正集不符"
    assert len(REPORT_E3_STREAMS) == 0  # 任务 10 重锚：七缺口闭合清空（旧值 7，见 A2 台账）
    assert len(BY_DESIGN_E3_STREAMS) == 53  # 任务 10 重锚：49 旧＋G7×2＋G2/G3×2（旧值 52）
    assert REPORT_E3_STREAMS | BY_DESIGN_E3_STREAMS == _MATRIX_E3
    assert not (REPORT_E3_STREAMS & BY_DESIGN_E3_STREAMS)
    assert not (REPORT_E3_STREAMS & E1_DEAD_STREAMS)
    flagged = {
        stream_id
        for stream_id, value in EXPECTED_STREAMS.items()
        if value["anomaly_class"] or value["matrix_correction"]
    }
    assert len(flagged) == 58, (
        "异常行数应为 58（E1×2/E2×2/E3×53＋market.bar.clean 宿漏记；"
        "任务 10 重锚：10 流 E3 解除、4 流迁入/新增）"
    )
    # 任务 11 重锚：＋1 新流 pool.delta.delay（clean，不入 flagged；旧值 48）
    assert len(EXPECTED_STREAMS) - len(flagged) == 49


# ======================= 图形态与断链/错接扫描 =======================

def test_graph_shape_guards(harness):
    """【流｜图形态守卫】99 体/108 流/零 issue；运行时流集＝期望 107＋自动 sys.metrics。"""
    from config.business_graph import build_business_dsl

    assert len(harness.compiled.bodies) == 99  # 任务 11 重锚：＋1 链吸收延迟体 pool.resident.delay1（旧值 98，见 A2 台账）
    assert not harness.compiled.issues
    runtime = set(harness.stream_names())
    assert len(runtime) == 108  # 任务 11 重锚：＋1 新流 pool.delta.delay（旧值 107）
    assert runtime - set(EXPECTED_STREAMS) == {"sys.metrics"}
    assert set(EXPECTED_STREAMS) <= runtime
    declared = {node["name"] for node in build_business_dsl()["streams"]}
    assert "sys.metrics" not in declared, "sys.metrics 应由编译器自动补，而非 DSL 声明"
    assert harness.subscribers_of("sys.metrics"), "自动指标流应有真实订阅者"


def test_no_broken_or_miswired_pairs(harness):
    """【流｜断链/错接扫描｜GR-STREAM】全部生产对可路由：out_kinds∩schema 非空。

    引擎 _route_output（engine/core.py:334-343）按产出流 schema 匹配事件 kind，
    不匹配则抛 ContractError——静态扫描补齐行为级覆盖：每个有 out_kinds 声明的
    生产体，其对每个产出流的 kind 集与流 schema 必须有交集（无则断链/错接）。
    """
    violations = []
    for body in harness.compiled.bodies:
        kinds = set(getattr(body, "out_kinds", ()) or ())
        for stream_id in body.produce:
            schema = set(harness.spec(stream_id).schema)
            if kinds and not (kinds & schema):
                violations.append((body.id, stream_id, sorted(kinds)))
    assert violations == [], "断链/错接违规对：%r" % (violations,)


# ======================= 一、测试错（矩阵更正，活证） =======================

def test_matrix_error_field_update_delta_self_loop(harness):
    """【流｜矩阵更正（测试错）｜GR-STREAM】field.update.delta 真实为复合体自环流。

    矩阵 E1「无端点」注记错误：clean.hotspot(scan) 消费 market.bar.clean 产出
    field.update.delta，clean.hotspot(score) 消费之（bodies/business.py:2286-2396）。
    活链证据：注入真实 bar → 帧① scan 产 delta → 帧② 自环回流 processed →
    帧③ score 产 field.update → view.dynamic_graph processed。
    """
    exp = EXPECTED_STREAMS["field.update.delta"]
    assert exp["source"] == ["clean.hotspot"] and exp["sink"] == ["clean.hotspot"]
    assert harness.producers_of("field.update.delta") == ["clean.hotspot"]
    assert harness.subscribers_of("field.update.delta") == ["clean.hotspot"]
    # 活证据链（真实跨流因果，零 mock）
    bar_recipe = PROBE_EVENTS["market.bar.clean"]
    bar, accepted = harness.submit_probe("market.bar.clean", bar_recipe, "chain")
    assert accepted
    harness.iterate()  # 帧①：scan 消费 bar → 产出 field.update.delta
    deltas = harness.records_where(
        lambda r: r.get("stream") == "field.update.delta"
    )
    assert deltas, "clean.hotspot 未产出 field.update.delta——矩阵 E1 注记的活证伪"
    harness.iterate()  # 帧②：delta 自环回流 clean.hotspot（score）
    record = harness.event_record(deltas[0]["id"])
    assert record["status"] == "processed"
    assert record["bodies"] == ["clean.hotspot"], "自环流宿＝生产体自身"
    harness.iterate()  # 帧③：score 产 field.update → view.dynamic_graph
    updates = harness.records_where(lambda r: r.get("stream") == "field.update")
    assert updates, "clean.hotspot(score) 未产出 field.update"
    update = harness.event_record(updates[-1]["id"])
    assert update["status"] == "processed"
    assert update["bodies"] == ["view.dynamic_graph"]


def test_matrix_error_field_update_wiring(harness):
    """【流｜矩阵更正（测试错）｜GR-STREAM】field.update 真实接线：
    clean.hotspot（生产）→ view.dynamic_graph（消费）。"""
    exp = EXPECTED_STREAMS["field.update"]
    assert exp["source"] == ["clean.hotspot"] and exp["sink"] == ["view.dynamic_graph"]
    assert harness.producers_of("field.update") == ["clean.hotspot"]
    assert harness.subscribers_of("field.update") == ["view.dynamic_graph"]
    event, accepted = harness.submit_probe(
        "field.update", PROBE_EVENTS["field.update"], "corr"
    )
    assert accepted
    harness.iterate()
    record = harness.event_record(event.id)
    assert record["status"] == "processed"
    assert record["bodies"] == ["view.dynamic_graph"]


def test_matrix_error_sink_lists_missed_hotspot(harness):
    """【流｜矩阵更正（测试错）】timer.ticks 与 market.bar.clean 宿清单漏记
    clean.hotspot（score 子体过滤订阅 bodies/business.py:2353；scan 子体订阅
    bodies/business.py:2292）。"""
    assert "clean.hotspot" in harness.subscribers_of("timer.ticks")
    assert "clean.hotspot" in harness.subscribers_of("market.bar.clean")
    assert harness.subscribers_of("timer.ticks") == EXPECTED_STREAMS["timer.ticks"]["sink"]
    assert (
        harness.subscribers_of("market.bar.clean")
        == EXPECTED_STREAMS["market.bar.clean"]["sink"]
    )


# ======================= 二、设计如此 =======================

def test_e2_timer_ticks_by_design_live_supply(harness):
    """【流｜timer.ticks｜E2 设计如此】活定时真实供给（engine/core.py:233-258）。

    E2 事实：无统一体生产 timer.ticks——唯一供给是引擎 _tick 把 TimerHeap 到期项
    构造为 Tmr/timer.tick 事件（payload 五字段＋meta.timer_seq）注入本流；
    注册体系与 run.py/backtest 同源（register_system_timers）。
    """
    assert harness.producers_of("timer.ticks") == [], "E2：无统一体生产者（供给在引擎）"
    registered = harness.register_real_timers()
    assert registered >= 1, "register_system_timers 未注册任何定时"
    harness.advance_and_iterate(1.2, frames=6)  # 全部 interval ≤5.0s，7.2s 全覆盖
    tmr = harness.records_where(
        lambda r: r.get("stream") == "timer.ticks" and r["cat"] == "Tmr"
    )
    assert tmr, "活定时未供给任何 timer.tick 事件"
    for record in tmr:
        # _tick 构造形状（core.py:243-256）
        payload = record["envelope"]["payload"]
        assert set(payload) == {
            "body_id", "kind", "next_ts", "interval", "end_time",
        }
        assert record["subject"] == payload["body_id"]
        assert record["envelope"]["meta"].get("timer_seq") is not None
        assert record["status"] == "processed"
    # 全宿覆盖：7 宿（含矩阵漏记后补的 clean.hotspot）
    covered = set()
    for record in tmr:
        covered.update(record["bodies"])
    assert covered == set(EXPECTED_STREAMS["timer.ticks"]["sink"])


@pytest.mark.parametrize("stream_id", sorted(BY_DESIGN_E3_STREAMS))
def test_e3_by_design_evidence(stream_id, harness):
    """【流｜E3 设计如此｜headline_rs】每条必有正证据：
    docstring advisory/观测标记或主产出被消费（证据规则唯一，与呈报互补）。"""
    assert _has_advisory_evidence(harness, stream_id), (
        "【%s｜E3 设计如此】缺正证据（docstring 标记/主产出被消费）" % stream_id
    )
    assert harness.producers_of(stream_id) == EXPECTED_STREAMS[stream_id]["source"]
    assert harness.subscribers_of(stream_id) == []


# ======================= 三、呈报不改 =======================

@pytest.mark.parametrize("stream_id", sorted(E1_DEAD_STREAMS))
def test_e1_dead_streams_reported_unchanged(stream_id, harness):
    """【流｜E1 呈报不改｜GR-STREAM】死声明流：无生产体、无订阅体、
    探针可入永不投递（处置归业主：接线或移除；config 只读零改动）。"""
    exp = EXPECTED_STREAMS[stream_id]
    assert exp["source"] == [] and exp["sink"] == []
    assert harness.producers_of(stream_id) == []
    assert harness.subscribers_of(stream_id) == []
    event, accepted = harness.submit_probe(
        stream_id, PROBE_EVENTS[stream_id], "e1"
    )
    assert accepted
    harness.iterate()
    record = harness.event_record(event.id)
    assert record is not None and record["status"] == "queued"
    assert record["bodies"] == []
    assert harness.queue(stream_id).stats()["depth"] == 0


def test_e3_reported_no_positive_evidence():
    """【流｜E3 呈报不改｜R11】呈报集永久为空的冻结守卫（R11 空参数化测试永久化）。

    机制：任务 10 七缺口闭合后 REPORT_E3_STREAMS 置空存档——空集经
    @pytest.mark.parametrize("stream_id", sorted(REPORT_E3_STREAMS)) 生成零
    参数化实例，pytest 记 1 skipped（旧 tests\\streams 基线 222 passed＋
    1 skipped 的唯一 skip 来源）。R11 裁决：去除空参数化、测试永久化，
    直接断言呈报集为空集（呈报集非空即违背任务 10 闭合存档事实）。
    L131 金丝雀 assert len(REPORT_E3_STREAMS) == 0 原样保留；原逐流呈报
    断言（无正证据/接线复核）处置见 git 历史；本守卫不需 harness。
    """
    assert REPORT_E3_STREAMS == frozenset(), (
        "呈报集应永久为空（任务 10 七缺口闭合存档；R11 永久化裁决）"
    )


# ======================= 悬空检出（E1＋E3 全量复核） =======================

@pytest.mark.parametrize(
    "stream_id",
    sorted(E1_DEAD_STREAMS | _MATRIX_E3),
)
def test_dangling_detection_all_streams(stream_id, harness):
    """【流｜悬空检出｜headline_rs】断链/悬空全量复核：每条无宿流——探针接受、
    批次排空、状态恒 queued、bodies 恒空（E1 无源；E3 有源无宿）。"""
    event, accepted = harness.submit_probe(
        stream_id, PROBE_EVENTS[stream_id], "dangling"
    )
    assert accepted, "【%s｜悬空】探针被背压拒绝" % stream_id
    harness.iterate()
    record = harness.event_record(event.id)
    assert record is not None, "【%s｜悬空】探针未被追踪" % stream_id
    assert record["status"] == "queued", (
        "【%s｜悬空】无宿流出现投递（status=%r）" % (stream_id, record["status"])
    )
    assert record["bodies"] == [], (
        "【%s｜悬空】无宿流竟有宿收到（%r）" % (stream_id, record["bodies"])
    )
    assert harness.queue(stream_id).stats()["depth"] == 0, (
        "【%s｜悬空】批次未排空" % stream_id
    )
    if EXPECTED_STREAMS[stream_id]["anomaly_class"] == "E3":
        assert harness.producers_of(stream_id), "【%s｜悬空】E3 流必须有真实生产体" % stream_id
    else:
        assert harness.producers_of(stream_id) == [], (
            "【%s｜悬空】E1 流不应有生产体" % stream_id
        )
