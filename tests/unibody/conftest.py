# -*- coding: utf-8 -*-
"""统一体完整测试 B01 批（data 域 9 类型）——全系统测试 harness。

依据（task1 交付物，只读引用；docs/ 为唯一设计依据，禁侵入）：
- test-plan/per-type-template.md：§1 真实配置构造（先 DSL 实例；无实例的
  类型用工厂缺省构造＋TYPE_META；禁手写夹具）、§2 全系统上下文（禁孤立
  单元测试）、§5 自由功能逐个详测、§7 r_specific 引用或声明通用池覆盖。
- test-plan/domain-batch-plan.md B01：9 类型表（alt_source/bar_router/
  corporate_action_source/fundamental_source/index_constituent_source/
  macro_source/market_source/materializer/snapshotter）。
- test-plan/type-coverage-map.json：各类型 streams_in/out 与 r_specific。

Harness 形态（真实机制、零 mock）：backtest.runner.build_system——真实
Engine（四步循环：定时触发→事件分派→字节级快照→图版本切换）＋95 体
BUSINESS_DSL 默认图全量编译（engine 内 96 体＝95 DSL＋sys.timer.control）
＋101 条真实流＋TraceRecorder＋StateStore＋BacktestClock＋TimerHeap。
每测试聚焦 1 类型但全图真实运行；变体测试同样以整图为底，仅改动被聚焦
类型的 DSL 节点；materializer 无 DSL 实例，按模板 §1 以整图＋新增流与
节点的方式工厂构造（全图照跑）。

观测点（固定清单，全部真实引擎机制）：
① trace.events：每事件完整信封（cat/kind/subject/payload/status/stream/
  iteration；record_event 按事件 id 原地更新 queued→delivered→processed）；
② bus.stream(name).stats()：pushed/backpressure/dropped/depth/watermark；
③ StateStore.digest()：全状态 sha256（同输入复跑等价判定，R-F01-071）；
④ body.state / body.stats()：统一体状态与统计口径；
⑤ engine.iterate() 帧统计：events_in/deliveries/timer_fired/graph_version；
⑥ timer.entries()：定时器注册表（body/kind/next/interval/end_time）。

节拍事实（BacktestClock，step=1.2，日历 interval=2.4）：第 2k 帧后共 k
个 market.session（ts=2.4k，payload index=k）；本帧产出的业务事件下一帧
才被下游消费（engine._deliver 产出事件下个迭代才投递）。
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backtest.runner import build_system  # noqa: E402
from config.business_graph import BUSINESS_DSL  # noqa: E402
from config.graph import ConfigError  # noqa: E402
from engine.envelope import new_event  # noqa: E402

# 引擎帧步长（BacktestClock 每帧推进秒数；与 backtest.runner.DEFAULT_STEP 一致）
STEP = 1.2
# 每 2 帧一个 market.session（日历 interval 2.4 / step 1.2）
FRAMES_PER_SESSION = 2


class Graph:
    """全系统装配的测试视图：真实 BacktestSystem ＋ 观测点只读助手。

    不复制、不包裹业务状态——所有读数直接来自引擎真实机制
    （trace/bus/store/body/timer），测试断言即观测点读数。
    """

    def __init__(self, system):
        self.system = system

    # ---- 基础件 ----
    @property
    def engine(self):
        return self.system.engine

    @property
    def bus(self):
        return self.system.bus

    @property
    def store(self):
        return self.system.store

    @property
    def trace(self):
        return self.system.trace

    @property
    def clock(self):
        return self.system.clock

    @property
    def timer(self):
        return self.system.timer

    def body(self, body_id):
        """按 id 取引擎真实体（engine.body_table）。"""
        body = self.engine.body_table.get(body_id)
        assert body is not None, "统一体不在默认图中: %s" % body_id
        return body

    # ---- 观测点⑤：驱动 ----
    def run(self, frames, step=STEP):
        """推进 frames 帧（每帧先 clock.advance(step) 再 engine.iterate）。"""
        return [self.system.iterate(step) for _ in range(int(frames))]

    def run_until_sessions(self, sessions, step=STEP):
        """推进到恰好 sessions 个 market.session 已被日历产出。"""
        frames = int(sessions) * FRAMES_PER_SESSION
        return self.run(frames, step=step)

    # ---- 观测点①：trace 事件 ----
    def trace_events(self, kind=None, stream=None, status=None):
        """trace.events 只读过滤：按 kind/stream/status 过滤后按 seq 排序。

        每个事件 id 恰好一条记录（queued→delivered→processed 原地更新），
        status 取该事件最近一次状态。
        """
        records = self.trace.snapshot()["events"]
        picked = []
        for record in records:
            if kind is not None and record.get("kind") != kind:
                continue
            if stream is not None and record.get("stream") != stream:
                continue
            if status is not None and record.get("status") != status:
                continue
            picked.append(record)
        picked.sort(key=lambda item: (int(item.get("seq", 0)), str(item.get("id", ""))))
        return picked

    def payloads(self, kind, stream=None):
        """某 kind 全部事件载荷（按引擎全局 seq 排序）。"""
        return [
            dict(record["envelope"]["payload"])
            for record in self.trace_events(kind=kind, stream=stream)
        ]

    def events_of_body(self, body_id, kind):
        """某体产出的某 kind 事件（以 meta.body 归属；按 seq 排序）。"""
        out = []
        for record in self.trace_events(kind=kind):
            meta = record["envelope"].get("meta") or {}
            if meta.get("body") == body_id:
                out.append(record)
        return out

    # ---- 观测点②：流统计 ----
    def stream_stats(self, name):
        return dict(self.bus.stream(name).stats())

    def pushed(self, name):
        return int(self.stream_stats(name)["pushed"])

    # ---- 观测点③：全状态摘要 ----
    def digest(self):
        return self.store.digest()

    # ---- 观测点⑥：定时器注册表 ----
    def timer_entries(self):
        return [dict(entry) for entry in self.timer.entries()]

    # ---- 事件注入（仅作为被测流的上游替身，见模板 §2.1 说明）----
    def submit(self, stream_name, cat, kind, subject, payload, ts=None):
        """向已注册流注入一条事件（engine.submit 真实入队路径）。"""
        if ts is None:
            ts = self.clock.now()
        event = new_event(cat, kind, subject, payload, {"body": "test.inject"}, ts=float(ts))
        accepted = self.engine.submit(stream_name, event)
        assert accepted, "注入被背压拒绝: %s" % stream_name
        return event


# ---- DSL 变体构造（真实配置构造；深拷贝 BUSINESS_DSL，不改共享常量）----

def dsl_variant(node_id, params=None, replace_params=False, **node_fields):
    """深拷贝默认图并改动单个节点（params 默认合并，可整体替换）。"""
    dsl = copy.deepcopy(BUSINESS_DSL)
    for node in dsl.get("bodies") or []:
        if node.get("id") == node_id:
            if params is not None:
                if replace_params:
                    node["params"] = copy.deepcopy(params)
                else:
                    merged = dict(node.get("params") or {})
                    merged.update(copy.deepcopy(params))
                    node["params"] = merged
            for key, value in node_fields.items():
                node[key] = copy.deepcopy(value)
            return dsl
    raise AssertionError("默认图无此节点: %s" % node_id)


def dsl_plus_materializer(node_id="data.materializer",
                          input_stream="demo.delta",
                          output_stream="demo.snapshot",
                          out_kind="demo.snapshot",
                          subject="demo"):
    """整图＋物化器：新增 Delta/Snapshot 两条流与 materializer 节点。

    materializer 在默认图无 DSL 实例（domain-batch-plan B01：工厂缺省
    构造）；按模板 §1 以真实工厂＋TYPE_META 参数在整图上实例化，全图
    95 体照跑，物化器为第 96 个 DSL 体。
    """
    dsl = copy.deepcopy(BUSINESS_DSL)
    dsl["streams"].extend([
        {
            "name": input_stream,
            "schema": [input_stream],
            "key": "subject",
            "order": "FIFO",
            "buffer": "Bounded",
            "semantics": "Delta",
            "capacity": 64,
        },
        {
            "name": output_stream,
            "schema": [out_kind],
            "key": "subject",
            "order": "FIFO",
            "buffer": "Bounded",
            "semantics": "Snapshot",
            "capacity": 64,
        },
    ])
    dsl["bodies"].append({
        "id": node_id,
        "type": "materializer",
        "label": "物化器",
        "role": "operator",
        "subscribe": [input_stream],
        "produce": [output_stream],
        "params": {
            "input_stream": input_stream,
            "output_stream": output_stream,
            "out_kind": out_kind,
            "subject": subject,
        },
    })
    return dsl


# ---- pytest fixtures ----

@pytest.fixture
def make_graph():
    """全系统装配工厂：每测试新建真实 95 体装配（默认 BUSINESS_DSL）。

    csv_path 走 build_system 参数（_clone_dsl 会剥离节点 params 里的
    csv_path，只能经此通道注入真实 CSV 文件）。
    """
    def _make(dsl=None, seed=7, register_timers=True, clock_span=None,
              csv_path=None):
        system = build_system(
            dsl=dsl if dsl is not None else BUSINESS_DSL,
            seed=seed,
            register_timers=register_timers,
            clock_span=clock_span,
            csv_path=csv_path,
        )
        return Graph(system)
    return _make


@pytest.fixture
def full_graph(make_graph):
    """默认 95 体业务图（BUSINESS_DSL，seed=7）——每测试独立装配。"""
    return make_graph()


# ---- 复跑等价助手（观测点③；R-F01-071 快照复放等价）----

def replay_digest(make_graph, dsl, frames, seed=7, step=STEP):
    """从零复跑同一 DSL frames 帧并返回全状态摘要（确定性第二源）。"""
    graph = make_graph(dsl=dsl, seed=seed)
    graph.run(frames, step=step)
    return graph.digest()


__all__ = [
    "STEP",
    "FRAMES_PER_SESSION",
    "Graph",
    "ConfigError",
    "BUSINESS_DSL",
    "dsl_variant",
    "dsl_plus_materializer",
    "replay_digest",
]
