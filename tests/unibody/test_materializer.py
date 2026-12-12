# -*- coding: utf-8 -*-
"""materializer（物化统一体）完整测试——B01 data 域 8/9。

r_specific（16 条）：R-F01-126/128/129/133、R-F02-025/196/322、
R-F03-050/051、R-F08-066、R-F10-020/021/022/023/046/065——物化器为
Delta→Snapshot 语义桥，逐用例标注适用者；引擎/观测口径者由 harness
观测点断言承载，判定表 §7 逐条声明去向。

§1 真实配置：materializer 在默认图无 DSL 实例（batch-plan B01：工厂
    缺省构造）——按模板 §1 以 dsl_plus_materializer 在整图上新增
    demo.delta（Delta）/demo.snapshot（Snapshot）两流与节点实例化，
    全图 98 体照跑，物化器为第 99 个 DSL 体（引擎 100 体含
    sys.timer.control）。
§2 全系统上下文：真实引擎全量运行，注入走 engine.submit 真实入队
    路径；引擎 _deliver 无兜底——物化器抛错即真实穿透（反例证据）。
§3 功能面：put/upsert/patch/remove 四原语、版本递增、空批不产出、
    未知操作/缺实体拒绝、工厂参数与流语义校验、无干扰与确定性。
"""
import pytest

from config.graph import ConfigError, compile_graph
from conftest import dsl_plus_materializer
from sdk.entity_store import SCHEMA, new_state
from sdk.materializer import MaterializerBody


def _mat_node(dsl):
    for node in dsl.get("bodies") or []:
        if node.get("id") == "data.materializer":
            return node
    raise AssertionError("DSL 缺少 data.materializer 节点")


def _inject(graph, payload, subject="E1"):
    graph.submit("demo.delta", "Evt", "demo.delta", subject, payload)


def test_factory_wiring_and_streams(make_graph):
    """【materializer｜整图实例化与流装配｜正｜R-F02-196/R-F03-050】

    dsl_plus_materializer 整图构造：引擎 101 体（100 DSL＋sys.timer.
    control）；demo.delta=Delta 语义、demo.snapshot=Snapshot 语义；
    物化器初始状态空库零应用；订阅表指向唯一订阅方。
    """
    graph = make_graph(dsl=dsl_plus_materializer())
    assert len(graph.engine.body_table) == 101  # 任务 11 重锚（R1）：pool.resident.delay1 环延迟体并入 100→101（旧值 100＝任务 10 时值，G4/G5/G6 三延迟体 95→98 DSL 体；见 task11/pool-and-259.md）
    body = graph.body("data.materializer")
    assert isinstance(body, MaterializerBody)
    assert body.subscribe == ["demo.delta"] and body.produce == ["demo.snapshot"]
    assert body.state == {"store": new_state(), "applied": 0}
    assert body.entity_summary() == {"version": 0, "count": 0, "applied": 0}
    assert graph.bus.stream("demo.delta").spec.semantics == "Delta"
    assert graph.bus.stream("demo.snapshot").spec.semantics == "Snapshot"
    assert graph.engine.subscription_table["demo.delta"] == ["data.materializer"]
    assert graph.engine.subscription_table["demo.snapshot"] == []
    assert graph.body("data.snapshotter") is not None  # 其余 99 体照常在图（任务 11 重锚 R1：98→99）


def test_delta_cycle_versions(make_graph):
    """【materializer｜四原语周期与版本递增｜正｜R-F01-126/R-F01-128】

    真实注入路径逐拍驱动：put→v1 整条写入、upsert→v2 合并、patch→v3
    局部更新、remove→v4 删除；每非空批恰产一条快照事件（版本随批递增，
    payload 携 entities/version/schema，subject=声明参数）。
    """
    graph = make_graph(dsl=dsl_plus_materializer())
    body = graph.body("data.materializer")
    _inject(graph, {"op": "put", "id": "E1", "record": {"name": "甲", "qty": 10}})
    graph.run(1)
    _inject(graph, {"op": "upsert", "id": "E1", "record": {"qty": 20, "tag": "x"}})
    graph.run(1)
    _inject(graph, {"op": "patch", "id": "E1", "fields": {"qty": 30}})
    graph.run(1)
    _inject(graph, {"op": "remove", "id": "E1"})
    graph.run(1)
    assert body.state["applied"] == 4
    assert body.state["store"]["version"] == 4
    assert body.state["store"]["entities"] == {}
    assert body.entity_summary() == {"version": 4, "count": 0, "applied": 4}
    snaps = graph.trace_events(kind="demo.snapshot")
    assert len(snaps) == 4
    assert graph.pushed("demo.snapshot") == 4
    expected_entities = [
        {"E1": {"name": "甲", "qty": 10}},
        {"E1": {"name": "甲", "qty": 20, "tag": "x"}},
        {"E1": {"name": "甲", "qty": 30, "tag": "x"}},
        {},
    ]
    for position, record in enumerate(snaps):
        payload = record["envelope"]["payload"]
        assert payload["version"] == position + 1
        assert payload["entities"] == expected_entities[position]
        assert payload["schema"] == SCHEMA
        assert record["envelope"]["subject"] == "demo"  # 工厂 subject 参数
        assert record["status"] == "queued"  # 产出流无订阅方，驻留即证据


def test_upsert_patch_merge_semantics(make_graph):
    """【materializer｜upsert/patch 合并语义｜正｜R-F01-129】

    put 建实体后 upsert 同名字段覆盖、异名字段保留；patch 仅改给定
    字段、其余不动；两操作版本各加一（每次成功写一次）。
    """
    graph = make_graph(dsl=dsl_plus_materializer())
    body = graph.body("data.materializer")
    _inject(graph, {"op": "put", "id": "S1", "record": {"a": 1, "b": 2}})
    graph.run(1)
    _inject(graph, {"op": "upsert", "id": "S1", "record": {"b": 20, "c": 3}})
    graph.run(1)
    _inject(graph, {"op": "patch", "id": "S1", "fields": {"c": 30}})
    graph.run(1)
    store = body.state["store"]
    assert store["entities"]["S1"] == {"a": 1, "b": 20, "c": 30}
    assert store["version"] == 3
    assert body.entity_summary() == {"version": 3, "count": 1, "applied": 3}


def test_empty_batch_no_snapshot(make_graph):
    """【materializer｜空批不产出｜反｜R-F02-025】

    无注入运行 3 帧（含一次会话拍）：applied=0、快照流零推送——空批
    返回零事件，不产空快照。
    """
    graph = make_graph(dsl=dsl_plus_materializer())
    graph.run(3)
    body = graph.body("data.materializer")
    assert body.state["applied"] == 0
    assert body.state["store"]["version"] == 0
    assert graph.pushed("demo.snapshot") == 0
    assert graph.trace_events(kind="demo.snapshot") == []
    assert graph.pushed("demo.delta") == 0


def test_patch_missing_entity_rejected(make_graph):
    """【materializer｜patch 缺实体拒绝｜反｜R-F01-133】

    全系统真实路径：patch 不存在实体→entity_store 抛 ValueError 经
    引擎 _deliver（无兜底）真实穿透；trace 留下 delivered 未 processed
    的中断证据；体状态不被污染。
    """
    graph = make_graph(dsl=dsl_plus_materializer())
    _inject(graph, {"op": "patch", "id": "E9", "fields": {"x": 1}}, subject="E9")
    with pytest.raises(ValueError, match="实体不存在，无法 patch: E9"):
        graph.run(1)
    body = graph.body("data.materializer")
    assert body.state["applied"] == 0
    delivered = graph.trace_events(kind="demo.delta", status="delivered")
    assert len(delivered) == 1  # 送达但未处理（中断证据）
    processed = graph.trace_events(kind="demo.delta", status="processed")
    assert processed == []


def test_unknown_delta_op_rejected(make_graph):
    """【materializer｜未知 delta 操作拒绝｜反｜R-F01-133】

    全系统真实路径：op∉{put,upsert,patch,remove}→apply_delta 抛
    ValueError「未知 delta 操作」穿透引擎迭代。
    """
    graph = make_graph(dsl=dsl_plus_materializer())
    _inject(graph, {"op": "delete", "id": "E1"})
    with pytest.raises(ValueError, match="未知 delta 操作: 'delete'"):
        graph.run(1)
    assert graph.body("data.materializer").state["applied"] == 0


@pytest.mark.parametrize("mutate,pattern", [
    ("drop_out_kind", r"物化统一体 data.materializer 必须声明 "
                      r"input_stream/output_stream/out_kind"),
    ("input_snapshot_stream", r"输入流 market.bar 必须是 Delta 语义"),
    ("output_delta_stream", r"输出流 demo.delta 必须是 Snapshot 语义"),
])
def test_factory_semantics_validation_rejected(mutate, pattern):
    """【materializer｜工厂参数/流语义校验｜反｜R-F02-322/R-F03-051】

    缺 out_kind、订阅非 Delta 流（market.bar 为 Snapshot 语义）、产出
    非 Snapshot 流（demo.delta 为 Delta 语义）——直装配即拒。类型系统
    T3 规则前置拦截（ConfigError，先于工厂同名校验——两层层叠同语义，
    工厂为第二道防线）。
    """
    dsl = dsl_plus_materializer()
    node = _mat_node(dsl)
    if mutate == "drop_out_kind":
        node["params"].pop("out_kind")
    elif mutate == "input_snapshot_stream":
        node["params"]["input_stream"] = "market.bar"
    else:
        node["params"]["output_stream"] = "demo.delta"
    with pytest.raises(ConfigError, match=pattern):
        compile_graph(dsl)


def test_full_graph_no_interference(make_graph):
    """【materializer｜整图无干扰｜合｜R-F10-020/R-F10-021】

    物化器入图后其余 98 体行为与默认图标定一致：10 帧＝4 会话交付——
    快照器 version=26（G8 观测面吸收四清洗流）、基本面流累计 16、
    行情源 bars=16；物化器自身零应用零产出（未注入 delta）。
    """
    graph = make_graph(dsl=dsl_plus_materializer())
    graph.run(10)
    snapshotter = graph.body("data.snapshotter")
    assert snapshotter.state["version"] == 26
    assert snapshotter.state["sources"]["data.fundamental"]["count"] == 16
    assert graph.pushed("data.snapshot") == 26
    market = graph.body("data.market_source")
    assert market.state["bars"] == 16
    body = graph.body("data.materializer")
    assert body.state["applied"] == 0
    assert graph.pushed("demo.snapshot") == 0


def test_determinism_replay(make_graph):
    """【materializer｜确定性复跑｜合｜R-F10-022/R-F01-071】

    同一注入序列两次独立全系统装配：快照载荷序列、流推送、全状态摘要
    逐一相等（R-F01-071 复放等价）。
    """
    def _drive():
        graph = make_graph(dsl=dsl_plus_materializer())
        for payload in (
            {"op": "put", "id": "E1", "record": {"name": "甲", "qty": 10}},
            {"op": "upsert", "id": "E1", "record": {"qty": 20}},
            {"op": "patch", "id": "E1", "fields": {"qty": 30}},
            {"op": "put", "id": "E2", "record": {"name": "乙"}},
            {"op": "remove", "id": "E1"},
        ):
            _inject(graph, payload)
            graph.run(1)
        return graph

    first = _drive()
    second = _drive()
    snaps_first = [r["envelope"]["payload"] for r in first.trace_events(kind="demo.snapshot")]
    snaps_second = [r["envelope"]["payload"] for r in second.trace_events(kind="demo.snapshot")]
    assert snaps_first == snaps_second
    assert len(snaps_first) == 5
    assert snaps_first[-1]["entities"] == {"E2": {"name": "乙"}}
    assert snaps_first[-1]["version"] == 5
    assert first.pushed("demo.snapshot") == second.pushed("demo.snapshot") == 5
    assert first.digest() == second.digest()
