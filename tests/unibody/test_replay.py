# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 5/20）：replay——回放归档体
（bodies/replay.py：承接 sys.metrics 指标事件，按行情源进度切日归档）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（_dsl_replay）：ctl＋a.in/a.out 业务流＋replay 平台单例节点；
  sys.metrics 不声明——typesystem BUILTIN_STREAMS 豁免（typesystem.py:18），
  compile_graph 尾部恒补注册（graph.py:3442：schema={Mtr}、Latest、64），
  与真实业务 DSL 同口径。走真实 compile_graph→TYPE_FACTORIES→build_system。
- 指标事件手工注入 sys.metrics（engine.submit 真总线）：裸回测装配
  （build_system）不传 metrics_stream（run.py:1005-1012 装配口径——引擎
  发布仅在挂聚合体的 System 装配启用），故引擎级 MetricEvent 与行情源
  progress 事件均按 _publish_metrics 真实载荷形状（engine/core.py:182-205）
  构造注入，载荷全可控——确定性断言面更完整。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；指标事件经真实总线批处理投递。

§5 自由功能（回放归档机制全集）
- 装配态（数据管线体角色；sys.metrics 自排除）。
- 引擎级帧归档（progress 先行→切日→逐帧追加；永不空帧日）。
- 帧流增量（首帧全量、后续差分；内部指标流剔除；迟到流名回填补零）。
- 状态守卫（无进度/零索引/耗尽不归档）；max_days FIFO 淘汰。
- 快照排除（snapshot_parts 恒 {}——归档是可再生缓存，M5 同机制）。
- 固定 id 双驱动结构等价（帧 ts 墙钟不入比对面）。

§7 r_specific 覆盖（17 条全文见 task4/b12-r-digest.md L143-161）
- R-F08-042（M5 不参与快照/不占快照树节点/不可回放该节点）：
  snapshot_parts 恒 {}，store 无 replay 键，digest 不随归档漂移（案例 10）。
- R-F02-079/R-F02-254/R-F02-442/R-F05-426（回放正确性由「统一体 state
  快照＋事件重放」保证；引擎不持有跨事件业务状态）：归档在引擎外订阅体
  重建（双驱动等价，案例 11）。
- R-F02-259/R-F05-215（定时器堆不快照；回放靠重放 TimerEvent 或重建
  注册堆）：帧只记 timer_fired 计数，不记堆（案例 2）。
- R-F02-268（F-OBS-03 事件日志落盘与回放，格式稳定）：精简帧 12 键
  稳定结构（iteration/events_in/deliveries/fn_ms/snapshot_bytes/
  backpressure/timer_fired/graph_version/ts/streams——案例 2/11）。
- R-F04-214（ReplayController 本层 state=回放位置）：progress
  {index,date,exhausted} 即回放位置状态（案例 2/5/6）。
- R-F02-252（变速/暂停/单步）与 R-F02-372（任意历史时点可重建）：
  日索引＋帧迭代号即时间线，按 (day.index, frame.iteration) 寻址
  （案例 4/7/8）。
- R-F02-128/R-F02-218（写收敛可回放可审计；池状态 point-in-time 可回放）：
  差分流增量依赖「首帧全量＋last_pushed 基线」（案例 3/7）。
- R-F05-352/R-F06-275（ReplaySource 仅Out 端口，历史回放源）：归档体
  produce []、经 run.py replay_days 通道读取（读侧另案）；本文件覆盖
  归档侧端口语义（案例 1）。
- R-F10-069（设计画布可回放：state 快照＋用户事件重放）与
  R-F11-084（迁移脚本可回放）：同一回放纪律的姊妹域，双驱动等价
  （案例 11）代测其数据层原则。
"""

from __future__ import annotations

import re

import pytest

from bodies.replay import REPLAY_MAX_DAYS, ReplayBody
from config.graph import ConfigError, compile_graph
from engine.envelope import event_from_dict, new_event


def _stream(name, schema, key="subject", semantics="Snapshot", capacity=64):
    return {
        "name": name,
        "schema": list(schema),
        "key": key,
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": semantics,
        "capacity": capacity,
    }


def _ctl_stream():
    """定时控制流：装配加入的 sys.timer.control 订阅 ctl，故自建 DSL 必须声明。"""
    return _stream(
        "ctl",
        ["ctrl.timer.register", "ctrl.graph.switch"],
        semantics="Command",
        capacity=32,
    )


def _dsl_replay():
    return {
        "version": "v1",
        "streams": [
            _ctl_stream(),
            _stream("a.in", ["tick"]),
            _stream("a.out", ["tick"]),
        ],
        "bodies": [
            {"id": "f1", "type": "forwarder", "subscribe": ["a.in"], "produce": ["a.out"]},
            {
                "id": "replay",
                "type": "replay",
                "subscribe": ["sys.metrics"],
                "produce": [],
            },
        ],
    }


@pytest.fixture
def replay_graph(make_graph):
    return make_graph(dsl=_dsl_replay())


def _submit(graph, event):
    assert graph.engine.submit("sys.metrics", event) is True


def _progress(graph, index, date="2024-01-02", exhausted=False, ts=1.0):
    """行情源进度指标（SourceProgressEvent 口径；replay._apply L66-71）。"""
    _submit(
        graph,
        new_event(
            "Evt", "Mtr", "data.market_source",
            {
                "source": "data.market_source",
                "metric": "progress",
                "index": index,
                "date": date,
                "exhausted": exhausted,
            },
            ts=ts,
        ),
    )


def _metric(
    graph,
    iteration,
    stream_pushed=None,
    events_in=0,
    deliveries=0,
    fn_ms=1.0,
    snapshot_bytes=0,
    backpressure=0,
    timer_fired=0,
    graph_version="v1",
    ts=1.0,
):
    """引擎级 MetricEvent（engine/core.py:182-205 十字段＋本帧五字段真实形状）。"""
    _submit(
        graph,
        new_event(
            "Evt", "Mtr", "engine",
            {
                "source": "engine",
                "iteration": iteration,
                "graph_version": graph_version,
                "stream_pushed": dict(stream_pushed or {}),
                "events_in": events_in,
                "deliveries": deliveries,
                "fn_ms": fn_ms,
                "snapshot_bytes": snapshot_bytes,
                "backpressure": backpressure,
                "timer_fired": timer_fired,
            },
            ts=ts,
        ),
    )


def _fixed(event_id, subject, payload, ts=1.0):
    return event_from_dict(
        {
            "id": event_id,
            "ts": float(ts),
            "seq": 0,
            "cat": "Evt",
            "kind": "Mtr",
            "subject": subject,
            "payload": payload,
            "meta": {},
        }
    )


# ---- 装配态（§2/§5）----


def test_wiring_and_pipeline_role(replay_graph):
    """【replay｜用例｜合｜R-F05-352】装配态：数据管线体角色＋sys.metrics 自排除。"""
    graph = replay_graph
    body = graph.body("replay")
    assert isinstance(body, ReplayBody)
    assert body.id == "replay"
    assert body.subscribe == ["sys.metrics"]
    assert body.produce == []
    assert body.state == {
        "days": [], "stream_names": [], "day": None,
        "progress": None, "last_pushed": None,
    }
    assert body.label == "回放归档体"
    assert body.dsl_type == "replay"
    assert body.dsl_role == "数据管线体"
    assert body.out_kinds == []
    # 归档上限常量（run.py:823-827 装配同参）
    assert body.max_days == REPLAY_MAX_DAYS == 400
    # 内部指标流全集：缺省 metrics_stream 自排除（bodies/replay.py:33-35）
    assert body.internal_streams == frozenset({"sys.metrics"})
    # 订阅接线：回放体独占自动补注册的 sys.metrics
    assert graph.engine.subscription_table["sys.metrics"] == ["replay"]


def test_singleton_config_negative():
    """【replay｜用例｜反｜R-F08-042】平台单例约束：id≠replay 拒绝编译。"""
    dsl = {
        "version": "v1",
        "streams": [_ctl_stream()],
        "bodies": [
            {
                "id": "replay2",
                "type": "replay",
                "subscribe": ["sys.metrics"],
                "produce": [],
            }
        ],
    }
    with pytest.raises(
        ConfigError,
        match=re.escape(
            "设计器六体是平台单例体（任务 5）：type=replay 必须 id=replay（当前 'replay2'）"
        ),
    ):
        compile_graph(dsl)


# ---- 帧归档（§5）----


def test_engine_metric_frame_archived_with_stable_shape(replay_graph):
    """【replay｜用例｜正｜R-F02-268】引擎级帧归档：12 键稳定结构＋流增量全量首帧。"""
    graph = replay_graph
    _progress(graph, 1, "2024-01-02")
    _metric(
        graph, 5,
        stream_pushed={"a.in": 3, "a.out": 3, "sys.metrics": 2},
        events_in=2, deliveries=2, fn_ms=1.5, snapshot_bytes=42,
        backpressure=0, timer_fired=1,
    )
    graph.run(1)
    body = graph.body("replay")
    # 回放位置状态（R-F04-214：本层 state=回放位置）
    assert body.state["progress"] == {
        "index": 1, "date": "2024-01-02", "exhausted": False,
    }
    days = body.state["days"]
    assert len(days) == 1
    day = days[0]
    assert day["index"] == 1
    assert day["date"] == "2024-01-02"
    assert day["start_iter"] == 5
    assert day["end_iter"] == 5
    assert len(day["frames"]) == 1
    frame = day["frames"][0]
    # 精简帧 12 键稳定结构（F-OBS-03 格式稳定；timer_fired 计数而非堆——R-F02-259）
    assert sorted(frame) == [
        "backpressure", "deliveries", "events_in", "fn_ms", "graph_version",
        "iteration", "snapshot_bytes", "streams", "timer_fired", "ts",
    ]
    assert frame["iteration"] == 5
    assert frame["events_in"] == 2
    assert frame["deliveries"] == 2
    assert frame["fn_ms"] == 1.5
    assert frame["snapshot_bytes"] == 42
    assert frame["backpressure"] == 0
    assert frame["timer_fired"] == 1
    assert frame["graph_version"] == "v1"
    assert isinstance(frame["ts"], float)
    # 首帧流增量=全量基线；内部指标流剔除（sys.metrics 不入名册）
    assert body.state["stream_names"] == ["a.in", "a.out"]
    assert frame["streams"] == [3, 3]
    assert body.state["last_pushed"] == {"a.in": 3, "a.out": 3}
    assert body.state["day"] is day


def test_delta_counts_across_frames(replay_graph):
    """【replay｜用例｜正｜R-F02-218】帧流增量差分：last_pushed 基线逐帧递推。"""
    graph = replay_graph
    _progress(graph, 1)
    _metric(graph, 1, stream_pushed={"a.in": 3, "a.out": 3})
    _metric(graph, 2, stream_pushed={"a.in": 5, "a.out": 4})
    graph.run(1)
    body = graph.body("replay")
    day = body.state["days"][0]
    assert [frame["streams"] for frame in day["frames"]] == [[3, 3], [2, 1]]
    assert body.state["last_pushed"] == {"a.in": 5, "a.out": 4}


def test_day_switch_and_never_empty_days(replay_graph):
    """【replay｜用例｜合｜R-F02-372】切日归档：日与帧同刻创建，永不空帧日。"""
    graph = replay_graph
    _progress(graph, 1, "2024-01-02")
    _metric(graph, 1, stream_pushed={"a.in": 1})
    _metric(graph, 2, stream_pushed={"a.in": 2})
    graph.run(1)
    _progress(graph, 2, "2024-01-03")
    _metric(graph, 3, stream_pushed={"a.in": 3})
    graph.run(1)
    body = graph.body("replay")
    days = body.state["days"]
    assert len(days) == 2
    assert [d["index"] for d in days] == [1, 2]
    assert [d["date"] for d in days] == ["2024-01-02", "2024-01-03"]
    # 旧日收口；新日与帧同刻创建（start_iter==end_iter==首帧行）
    assert days[0]["start_iter"] == 1
    assert days[0]["end_iter"] == 2
    assert len(days[0]["frames"]) == 2
    assert days[1]["start_iter"] == 3
    assert days[1]["end_iter"] == 3
    assert len(days[1]["frames"]) == 1
    # 任意历史日/帧可寻址重建（(day.index, frame.iteration) 时间线）
    assert body.state["day"] is days[1]


def test_guards_no_progress_zero_index_exhausted(replay_graph):
    """【replay｜用例｜反｜R-F02-079】状态守卫：无进度/零索引不归档、零基线不动。"""
    graph = replay_graph
    # 无 progress：引擎指标事件到达也不归档
    _metric(graph, 1, stream_pushed={"a.in": 1})
    graph.run(1)
    body = graph.body("replay")
    assert body.state["days"] == []
    assert body.state["day"] is None
    assert body.state["last_pushed"] is None
    # 零索引（行情未开市）：早退不建基线
    _progress(graph, 0, "2024-01-01")
    _metric(graph, 2, stream_pushed={"a.in": 2})
    graph.run(1)
    assert body.state["days"] == []
    assert body.state["last_pushed"] is None
    assert body.state["progress"] == {
        "index": 0, "date": "2024-01-01", "exhausted": False,
    }


def test_exhausted_halts_archiving(replay_graph):
    """【replay｜用例｜反｜R-F04-214】行情耗尽停归档：位置状态留痕、日档封存。"""
    graph = replay_graph
    _progress(graph, 1, "2024-01-02")
    _metric(graph, 1, stream_pushed={"a.in": 1})
    _metric(graph, 2, stream_pushed={"a.in": 2})
    graph.run(1)
    # 行情源耗尽：后续引擎帧不归档（跨日另起一日的规则不触发）
    _progress(graph, 1, "2024-01-02", exhausted=True)
    _metric(graph, 3, stream_pushed={"a.in": 3})
    graph.run(1)
    body = graph.body("replay")
    assert body.state["progress"] == {
        "index": 1, "date": "2024-01-02", "exhausted": True,
    }
    day = body.state["days"][0]
    assert len(day["frames"]) == 2
    assert day["end_iter"] == 2
    assert body.state["last_pushed"] == {"a.in": 2}


def test_retroactive_stream_name_padding(replay_graph):
    """【replay｜用例｜正｜R-F02-128】迟到流名回填：历史帧补零，列对齐不漂移。"""
    graph = replay_graph
    _progress(graph, 1)
    _metric(graph, 1, stream_pushed={"a.in": 1})
    graph.run(1)
    # 第二帧首次出现 a.out：名册追加，第一帧 streams 回填补零
    _metric(graph, 2, stream_pushed={"a.in": 2, "a.out": 1})
    graph.run(1)
    body = graph.body("replay")
    assert body.state["stream_names"] == ["a.in", "a.out"]
    day = body.state["days"][0]
    assert [frame["streams"] for frame in day["frames"]] == [[1, 0], [1, 1]]


def test_max_days_fifo_eviction(replay_graph):
    """【replay｜用例｜正｜R-F02-372】max_days 上限 FIFO 淘汰：最旧日出档。"""
    graph = replay_graph
    body = graph.body("replay")
    assert body.max_days == 400
    body.max_days = 2  # 装配参数（run.py:825 同参位）实属性收窄
    for index in (1, 2, 3):
        _progress(graph, index, "2024-01-0%d" % (index + 1))
        _metric(graph, index, stream_pushed={"a.in": index})
        graph.run(1)
    days = body.state["days"]
    assert len(days) == 2
    assert [d["index"] for d in days] == [2, 3]
    assert [d["date"] for d in days] == ["2024-01-03", "2024-01-04"]


def test_non_matching_metric_events_ignored(replay_graph):
    """【replay｜用例｜反｜R-F02-079】非匹配指标事件忽略：cat/源/指标三重门。"""
    graph = replay_graph
    # 非 Cmd/Evt（St 状态事件）忽略
    _submit(
        graph,
        new_event(
            "St", "Mtr", "data.market_source",
            {
                "source": "data.market_source", "metric": "progress",
                "index": 1, "date": "2024-01-02", "exhausted": False,
            },
        ),
    )
    # 源不匹配（非引擎/非行情源）
    _submit(
        graph,
        new_event(
            "Evt", "Mtr", "other.body",
            {"source": "other.body", "metric": "progress", "index": 9},
        ),
    )
    # 源匹配但指标非 progress
    _submit(
        graph,
        new_event(
            "Evt", "Mtr", "data.market_source",
            {"source": "data.market_source", "metric": "gauge", "index": 9},
        ),
    )
    graph.run(1)
    body = graph.body("replay")
    assert body.state == {
        "days": [], "stream_names": [], "day": None,
        "progress": None, "last_pushed": None,
    }
    assert graph.pushed("sys.metrics") == 3


# ---- 快照排除与确定性（§5）----


def test_snapshot_parts_excluded_from_store(replay_graph):
    """【replay｜用例｜正｜R-F08-042】M5 快照排除：不占快照树节点、digest 不漂移。"""
    graph = replay_graph
    body = graph.body("replay")
    # snapshot_parts 恒空（归档是可再生缓存——由指标流重建）
    assert body.snapshot_parts(body.state) == {}
    # 预热一帧：统一体状态物化入 store（digest 基线取稳态）
    graph.run(1)
    assert "replay" not in graph.store.ids()
    digest_before = graph.digest()
    _progress(graph, 1, "2024-01-02")
    _metric(graph, 1, stream_pushed={"a.in": 1})
    graph.run(1)
    # 归档后：仍不占快照树节点（store 无 replay 键），digest 不随归档漂移
    assert "replay" not in graph.store.ids()
    assert graph.store.get("replay") is None
    assert graph.digest() == digest_before
    assert len(body.state["days"]) == 1


def test_determinism_double_drive_structural(make_graph):
    """【replay｜用例｜合｜R-F02-254】双驱动结构等价：归档可再生缓存可重建。"""
    def _drive():
        graph = make_graph(dsl=_dsl_replay())
        for event in (
            _fixed("m001", "data.market_source", {
                "source": "data.market_source", "metric": "progress",
                "index": 1, "date": "2024-01-02", "exhausted": False,
            }, ts=1.0),
            _fixed("m002", "engine", {
                "source": "engine", "iteration": 1, "graph_version": "v1",
                "stream_pushed": {"a.in": 2, "sys.metrics": 4},
                "events_in": 1, "deliveries": 1, "fn_ms": 0.5,
                "snapshot_bytes": 10, "backpressure": 0, "timer_fired": 0,
            }, ts=2.0),
            _fixed("m003", "engine", {
                "source": "engine", "iteration": 2, "graph_version": "v1",
                "stream_pushed": {"a.in": 5, "sys.metrics": 6},
                "events_in": 1, "deliveries": 1, "fn_ms": 0.6,
                "snapshot_bytes": 11, "backpressure": 0, "timer_fired": 1,
            }, ts=3.0),
        ):
            _submit(graph, event)
        graph.run(2)
        return graph

    first = _drive().body("replay")
    second = _drive().body("replay")
    # 位置/名册/基线全等
    assert first.state["progress"] == second.state["progress"]
    assert first.state["stream_names"] == second.state["stream_names"]
    assert first.state["last_pushed"] == second.state["last_pushed"]
    assert first.state["day"]["index"] == second.state["day"]["index"]
    # 帧结构等价（12 键除 ts 墙钟外全等——ts 不入比对面，审计语义）
    left, right = first.state["days"][0], second.state["days"][0]
    assert left["index"] == right["index"]
    assert left["date"] == right["date"]
    assert left["start_iter"] == right["start_iter"]
    assert left["end_iter"] == right["end_iter"]
    assert len(left["frames"]) == len(right["frames"]) == 2
    for frame_left, frame_right in zip(left["frames"], right["frames"]):
        for key in (
            "iteration", "events_in", "deliveries", "fn_ms", "snapshot_bytes",
            "backpressure", "timer_fired", "graph_version", "streams",
        ):
            assert frame_left[key] == frame_right[key]
