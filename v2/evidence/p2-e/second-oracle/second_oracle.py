#!/usr/bin/env python3
"""第二语义 oracle（P2-e）—— 独立于作者 lead / legacy 实现 / 生成器。

作者：mentor-agent:o_000bLRTX9Lw（导师子代理，非变更作者）

独立性声明（硬约束，本文件不违反）：
  * 不 import v2.resources.operators / v2.meta.codegen / v2.meta.meta_body / v2.artifacts.*
  * 不读取 v2/artifacts/*.generated.py、v2/resources/codegen_templates.py
  * 不读取 v2/evidence/audit/T2-8-*.json、v2/evidence/p2-e/golden-vectors.json、
    v2/evidence/p2-e/independent-oracle.json（不抄任何「实际输出」当黄金值）
  * 只读：config/bodies/*/body.yaml（behavior 规格与注释）、config/streams/*.yaml 注释、
    docs/ 设计文档（经 v12.0 文档语义），以及 t28_sequence.py 的输入序列。

推导分层：
  exact            = 期望 state/outputs 可由设计文档 + config 行为规格精确推出
  partial          = 部分字段可精确推出，其余由语义断言/探针校验
  invariant_only   = 文档只规定语义不变量，精确数值/结构不规定 → 只断言不变量并列不确定项
  soft=true 的条目  = 文档未明写、由字段名/上下文推断的期望；不满足只记观察，不判语义不一致
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from t28_sequence import (
    BODY_ORDER_PREF,
    delay_feedback_scenario_b,
    load_body_specs,
    signal_pool_scenario_b,
    t28_events,
)

ROOT = Path(__file__).resolve().parents[4]  # …/unifiedsystem
CONFIG_DIR = ROOT / "v2/config"
OUT_PATH = Path(__file__).resolve().parent / "expected.json"
AUTHOR = "mentor-agent:o_000bLRTX9Lw"


# ---------------- 检查项构造函数 ----------------
def c_state(expected: dict, hard: bool = True) -> dict:
    return {"kind": "state_subset", "hard": hard, "expected": expected}


def c_state_probe(name: str, params: dict, hard: bool = True) -> dict:
    return {"kind": "state_probe", "hard": hard, "name": name, "params": params}


def c_ocount(n: int, hard: bool = True) -> dict:
    return {"kind": "output_count", "hard": hard, "expected": n}


def c_oeach(stream: str, kind: str, hard: bool = True) -> dict:
    return {"kind": "output_each", "hard": hard, "stream": stream, "out_kind": kind}


def c_oallowed(streams: list[str], hard: bool = True) -> dict:
    return {"kind": "output_allowed_streams", "hard": hard, "streams": streams}


def c_opayload(index: int, expected: dict, hard: bool = True) -> dict:
    return {"kind": "output_payload_subset", "hard": hard, "index": index, "expected": expected}


def c_oprobe(name: str, params: dict, hard: bool = True) -> dict:
    return {"kind": "output_probe", "hard": hard, "name": name, "params": params}


def c_olen(field: str, n: int, hard: bool = True) -> dict:
    return {"kind": "state_len", "hard": hard, "field": field, "expected": n}


# ---------------- 各行为体的独立期望 ----------------
def _price(i: int) -> float:
    return 100.0 + (i % 7) * 0.5


def expect_tick_source(body: dict) -> dict:
    events = t28_events(body)
    steps = []
    for t in range(1, 13):
        steps.append({
            "step": t, "event": "TimerEvent",
            "checks": [
                c_ocount(1),
                c_oeach("market.bars", "BarEvent"),
                c_oprobe("payload_has_finite_number", {}, True),
                c_state({"cursor": t, "emitted": t}),
            ],
        })
    return {
        "behavior_kind": "tick_source",
        "derivability": "invariant_only",
        "doc_basis": [
            "v12.0 (docs/deepseek_txt_20261211_dccfef.txt L158) tick_source：定时源（定时驱动产出、state 存最新值、定时器续订）",
            "config/bodies/tick_source/body.yaml：params base/drift/wave/symbol；state fields [cursor, emitted]；timer pull_bars interval=1；produce market.bars",
        ],
        "uncertainties": [
            "价格公式（base/drift/wave 如何组合）设计文档与 config 注释均未规定 → 本 oracle 不断言具体价格值，只断言每拍一条 BarEvent + 数值有限 + cursor/emitted 同步推进 + 两次运行确定一致。",
            "BarEvent 载荷字段名/seq 语义未规定。",
        ],
        "events": events,
        "steps": steps,
        "final_checks": [c_state({"cursor": 12, "emitted": 12})],
    }


def expect_delta_gen(body: dict) -> dict:
    events = t28_events(body)
    steps = []
    for n in range(1, 13):
        ent = ["A", "B", "C"][n % 3]
        op = ["upsert", "touch", "remove"][n % 3]
        delta = {"balance": 7 * n - 3, "qty": 2 * n + 1, "tag": f"t{n % 7}"}
        steps.append({
            "step": n, "event": "TimerEvent",
            "checks": [
                c_ocount(1),
                c_oeach("entity.deltas", "EntityDelta"),
                c_opayload(0, {"entity": ent, "op": op, "delta": delta}, True),
                c_opayload(0, {"seq": n}, False),  # 推断：EntityStore 注释提到 seq；文档未直写 seq 字段
                c_state({"cursor": n, "emitted": n, "skipped": 0}),
            ],
        })
    return {
        "behavior_kind": "delta_source",
        "derivability": "exact",
        "doc_basis": [
            "config/bodies/delta.gen/body.yaml 注释：delta_at(n) = {entity: [A,B,C][n%3], op: [upsert,touch,remove][n%3], delta: {balance: 7n-3, qty: 2n+1, tag: \"t{n%7}\"}}；全整数、无时钟、无随机数",
            "config/bodies/delta.gen/body.yaml：state fields [cursor, emitted, skipped]；timer gen_delta interval=1；produce entity.deltas payload=delta",
        ],
        "uncertainties": [
            "seq 字段是否存在属推断（EntityStore 注释写 'seq + entities'）；op/entity/delta 的值由注释公式精确推出。",
            "skipped 的递增条件（只对他体 TimerEvent / 非 TimerEvent 计）在 T2-8 序列中未触发，不作断言。",
        ],
        "events": events,
        "steps": steps,
        "final_checks": [c_state({"cursor": 12, "emitted": 12, "skipped": 0})],
    }


def expect_factor_calc(body: dict) -> dict:
    events = t28_events(body)
    w = int((body.get("behavior") or {}).get("window") or (body.get("params") or {}).get("window") or 20)
    prices = [_price(i) for i in range(1, 31)]
    steps = []
    golden = {}
    for i in range(1, 31):
        window = prices[max(0, i - w):i]
        last = None if i < w else sum(window) / len(window)
        checks = [
            c_state({"window": window, "count": i, "last": last}),
        ]
        if i < w:
            checks.append(c_ocount(0))
        else:
            checks.append(c_ocount(1))
            checks.append(c_oeach("factor.ma20", "FactorEvent"))
            checks.append(c_opayload(0, {"ma20": last}, True))
            checks.append(c_opayload(0, {"seq": i}, False))
        steps.append({"step": i, "event": "BarEvent", "checks": checks})
        if i in (w, 25, 30):
            golden[str(i)] = {"seq": i, "ma20": last, "window_tail": window[-3:]}
    return {
        "behavior_kind": "rolling_indicator(sma)",
        "derivability": "exact",
        "doc_basis": [
            "v12.0 (docs/deepseek_txt_20261211_dccfef.txt L139/SC2)：维护 20 根窗口，算 MA20，产出 FactorEvent；『MA20 与手算一致』",
            "config/bodies/factor_calc/body.yaml：『窗口 20：不满不产出（激活 ≠ 计算）』；behavior: rolling_indicator sma window=20 input_field=price output_stream=factor.ma20 output_kind=FactorEvent output_field=ma20；state fields [window, last, count]",
        ],
        "uncertainties": [
            "output payload 的 seq 字段属推断（输入带 seq）；ma20 数值按数学定义独立计算（未参考任何实现）。",
        ],
        "golden_vectors": golden,
        "events": events,
        "steps": steps,
        "final_checks": [c_state({"count": 30, "last": sum(prices[10:30]) / 20})],
    }


def expect_src_signal(body: dict) -> dict:
    events = t28_events(body)
    p = body.get("params") or {}
    angle = float(p.get("angle", 0.9))
    arm_at = int(p.get("arm_at", 2))
    steps = []
    for t in range(1, 13):
        if t <= arm_at:
            checks = [c_ocount(0)]
        else:
            checks = [
                c_ocount(1),
                c_oeach("factor.signal", "SignalEvent"),
                c_oprobe("payload_number_close", {"value": math.sin(angle * t), "tol": 1e-5}, True),
            ]
        checks.append(c_state({"tick": t, "emitted": max(0, t - arm_at)}))
        steps.append({"step": t, "event": "TimerEvent", "checks": checks})
    idx = 12
    for i in range(1, 31):
        idx += 1
        steps.append({
            "step": idx, "event": "FeedbackEvent",
            "checks": [
                c_ocount(0),  # 回吐只登记，不立刻发射（发射在自己的定时边界）
                c_state({"tick": 12, "emitted": max(0, 12 - arm_at)}),
            ],
        })
    return {
        "behavior_kind": "signal_source",
        "derivability": "partial",
        "doc_basis": [
            "config/bodies/src.signal/body.yaml 注释：开环信号 sin(angle * tick)；闭环反馈项按 gain 打折且取负；前 arm_at 拍只续订、不发射（S2 不到时无事件）；反馈事件只登记不立刻发射（发射仍在本体定时器边界）",
            "params angle=0.9 gain=0.5 arm_at=2；state fields [tick, emitted, skipped, closed, last_signal, pending_feedback]",
        ],
        "uncertainties": [
            "开环 value 的舍入/截断精度未规定（按 1e-5 容差判等，并记录实际差值）。",
            "SignalEvent 载荷字段名（value/signal/…）未规定 → 用『payload 中存在数值叶≈sin(angle*t) 且容差内』探针，不锁键名。",
            "FeedbackEvent.loop=False 时闭环项是否参与后续发射、以及反馈加权公式的具体数值，在 T2-8 序列中（定时器先于反馈事件）不可观测 → 不作数值断言。",
        ],
        "events": events,
        "steps": steps,
        "final_checks": [c_state({"tick": 12, "emitted": 10}), c_state_probe("state_has_field", {"field": "pending_feedback"}, False)],
    }


def expect_delay_feedback(body: dict) -> dict:
    events = t28_events(body)
    p = body.get("params") or {}
    cap = int(p.get("capacity", 8))
    steps = []
    for t in range(1, 13):
        steps.append({
            "step": t, "event": "TimerEvent",
            "checks": [c_ocount(0), c_state({"tick": t, "enqueued": 0, "dequeued": 0}), c_olen("delay_queue", 0)],
        })
    idx = 12
    for i in range(1, 31):
        idx += 1
        q = min(i, cap)
        checks = [
            c_ocount(0),  # 入队侧只排队，就地不回吐
            c_state({"tick": 12, "enqueued": q, "dequeued": 0, "overflow": max(0, i - cap)}),
            c_olen("delay_queue", q),
        ]
        if i == cap:
            checks.append(c_state({"max_depth": cap}, False))
        steps.append({"step": idx, "event": "PerformanceEvent", "checks": checks})
    return {
        "behavior_kind": "delay_feedback",
        "derivability": "partial",
        "doc_basis": [
            "config/bodies/delay_feedback/body.yaml 注释：延迟拍数 delay=2；队列上界 capacity=8『满则不再入队并记 overflow』；『延迟队列住在 state 里』；『入队侧：绩效到达只排队，就地不回吐（反馈环打断）』；『出队侧：引擎唯一定时器…』；state fields [tick, delay_queue, enqueued, dequeued, skipped, max_depth, overflow]",
            "v12.0 L161：delay_feedback：延迟统一体（反馈环打断、定时驱动出队）；S5 反馈环须延迟统一体打断",
        ],
        "uncertainties": [
            "队列元素内部形状、skipped 语义未规定；『满则不再入队并记 overflow』是否同时计 skipped 未规定。",
            "T2-8 序列（12 拍定时在 30 条绩效之前）观察不到出队 → 出队语义由补充场景 B 断言。",
        ],
        "events": events,
        "steps": steps,
        "final_checks": [c_state({"tick": 12, "enqueued": 8, "dequeued": 0, "overflow": 22}), c_olen("delay_queue", 8)],
    }


def expect_exec_order(body: dict) -> dict:
    events = t28_events(body)
    steps = []
    for i in range(1, 31):
        steps.append({
            "step": i, "event": "SignalEvent",
            "checks": [
                c_ocount(1),
                c_oeach("exec.order", "OrderEvent"),
                c_state({"orders": i, "skipped": 0}),
                c_oprobe("payload_has_finite_number", {}, False),
            ],
        })
    return {
        "behavior_kind": "exec_order",
        "derivability": "invariant_only",
        "doc_basis": [
            "v12.0 L189/SC4：反馈环『信号→执行→绩效→延迟→信号』；exec.order = 执行（反馈环第二段）",
            "config/bodies/exec.order/body.yaml：subscribe factor.signal SignalEvent；produce exec.order；state fields [orders, skipped, position]",
        ],
        "uncertainties": [
            "OrderEvent 载荷字段与数量公式（qty/price/symbol 等）文档未规定 → 只断言每 SignalEvent 恰产 1 条 OrderEvent、orders 计数同步。",
            "position 字段语义未规定；loop 字段语义未规定（T2-8 输入 loop=False）。",
        ],
        "events": events,
        "steps": steps,
        "final_checks": [c_state({"orders": 30, "skipped": 0}), c_state_probe("state_has_field", {"field": "position"}, False)],
    }


def expect_factor_perf(body: dict) -> dict:
    events = t28_events(body)
    steps = []
    for i in range(1, 31):
        steps.append({
            "step": i, "event": "OrderEvent",
            "checks": [
                c_ocount(1),
                c_oeach("factor.perf", "PerformanceEvent"),
                c_state({"perf_id": i, "skipped": 0}),
            ],
        })
    return {
        "behavior_kind": "factor_perf",
        "derivability": "invariant_only",
        "doc_basis": [
            "v12.0 L189/SC4：反馈环第三段『绩效』；config/streams/factor.perf.yaml：绩效是闭环唯一回流源，只有延迟统一体订阅它",
            "config/bodies/factor.perf/body.yaml：subscribe exec.order OrderEvent；produce factor.perf；state fields [perf_id, cum, skipped, last]",
        ],
        "uncertainties": [
            "绩效数值公式（perf / cum / last 如何由 OrderEvent 推出）文档未规定 → 只断言每 OrderEvent 产 1 条 PerformanceEvent 且 perf_id 递增同步。",
        ],
        "events": events,
        "steps": steps,
        "final_checks": [
            c_state({"perf_id": 30, "skipped": 0}),
            c_state_probe("state_has_field", {"field": "cum"}, True),
            c_state_probe("state_has_field", {"field": "last"}, True),
        ],
    }


def expect_materializer(body: dict) -> dict:
    events = t28_events(body)
    steps = []
    for i in range(1, 31):
        steps.append({
            "step": i, "event": "EntityDelta",
            "checks": [
                c_ocount(1),
                c_oeach("entity.snapshots", "EntitySnapshot"),
                c_oprobe("materializer_snapshot", {"seq": i, "entity": "A", "balance": i, "qty": 2 * i, "last_tag": "t"}, True),
                c_state({"applied": i, "emitted": i, "skipped": 0, "last_seq": i}),
                c_state_probe("materializer_store", {"seq": i, "entity": "A", "balance": i, "qty": 2 * i, "last_tag": "t"}, True),
            ],
        })
    return {
        "behavior_kind": "materializer",
        "derivability": "exact",
        "doc_basis": [
            "v12.0 L162：materializer：物化统一体（覆盖：delta→snapshot、快照重放、无 UI 可跑）；stream entity.deltas 注释：载荷语义 delta=只带变化量，订阅方必须自己持有基线（EntityStore）",
            "config/bodies/materializer/body.yaml 注释：每条 delta 都物化一次（snapshot_every=1）；include_meta=false；store 是 EntityStore（原始量：seq + entities）；applied/emitted/skipped 是计数器；派生量不落 state、物化时现算；字段 [store, applied, emitted, skipped, last_seq]",
            "config/streams/entity.deltas.yaml 注释：op 可在信封顶层或 payload 内（实现兼容）；upsert 含义按 delta 字段累加（balance/qty 相加、tag→last_tag）由 SC3/物化语义推出",
        ],
        "uncertainties": [
            "快照载荷中派生量字段集合（注释只写『total_balance 等』）未列全 → 不断言派生字段；只断言原始量 entities/seq。",
            "entities 的容器形态（dict 按 key 索引 或 list[{key,…}]）未规定 → 探针兼容两种。",
            "touch 的『未见即建』与 mean_balance 地板除（entity.deltas 注释）在 T2-8 序列（全 upsert）未触发，未作断言。",
        ],
        "events": events,
        "steps": steps,
        "final_checks": [
            c_state({"applied": 30, "emitted": 30, "skipped": 0, "last_seq": 30}),
            c_state_probe("materializer_store", {"seq": 30, "entity": "A", "balance": 30, "qty": 60, "last_tag": "t"}, True),
        ],
    }


def expect_recorder(body: dict) -> dict:
    events = t28_events(body)
    steps = []
    for i in range(1, 31):
        steps.append({
            "step": i, "event": "EntitySnapshot",
            "checks": [
                c_ocount(0),  # 汇无产出（produce: []）
                c_state({"skipped": 0}),
                c_state({"frames": {"__int_or_len__": i}}, True),
                c_state({"written": {"__int_or_len__": i}}, False),
            ],
        })
    return {
        "behavior_kind": "recorder",
        "derivability": "partial",
        "doc_basis": [
            "config/bodies/materializer.record/body.yaml：F24 状态汇（state16+subscribe8）；『汇没有输出能力，S8 回放比对的落点就是它重新收到的载荷串』；state fields [frames, written, skipped]；params kind=EntitySnapshot",
        ],
        "uncertainties": [
            "frames 是计数整数还是『收到的快照字节串』列表未规定 → 允许 int==i 或 len==i。",
            "written 语义未明写（推断与 frames 同步）→ 标 soft。",
        ],
        "events": events,
        "steps": steps,
        "final_checks": [c_state({"skipped": 0}), c_state({"frames": {"__int_or_len__": 30}}, True)],
    }


def expect_dashboard_view(body: dict) -> dict:
    events = t28_events(body)
    steps = []
    for i in range(1, 31):
        steps.append({
            "step": i, "event": "FactorEvent",
            "checks": [
                c_ocount(1, False),  # 每事件一帧属推断（无定时器、事件驱动）；文档未直写 → soft
                c_oeach("dashboard.frames", "RenderFrame", False),
                c_state({"frames": {"__int_or_len__": i}, "seen": {"__int_or_len__": i}, "skipped": 0}),
                c_state_probe("dashboard_ledger", {"stream": "factor.ma20", "count": i}, True),
                c_oprobe("dashboard_cell", {"value": 100.0 + i, "seq": i, "source": "factor_calc"}, True),
            ],
        })
    return {
        "behavior_kind": "dashboard_view",
        "derivability": "partial",
        "doc_basis": [
            "v12.0 L163：dashboard_view：视图统一体（多流订阅、跨统一体事件流、UI 包可跑）",
            "config/bodies/dashboard_view/body.yaml 注释：ledger 每条见过的流→条数+最后一条载荷规范字节；frames/seen/skipped 计数；pads 七格（ma20/pool/entity/signal/order/perf/feedback）每格带 source（产出者 id）；帧是『当前各格的最新值』（snapshot）",
            "config/streams/factor.ma20.yaml / factor_calc body：factor.ma20 的产出者是 factor_calc",
        ],
        "uncertainties": [
            "『每个事件都出 1 帧』是推断（无定时器 + snapshot 帧）；文档未逐字写 → soft；state 计数与 ledger/pads 内容按文档注释硬断言。",
            "ledger/pads 的内部结构未规定 → 探针按语义搜索，不锁键路径。",
            "七个格中未收到事件的格如何占位（null/缺省）未规定 → 不作断言。",
        ],
        "events": events,
        "steps": steps,
        "final_checks": [
            c_state({"frames": {"__int_or_len__": 30}, "seen": {"__int_or_len__": 30}, "skipped": 0}),
            c_state_probe("dashboard_ledger", {"stream": "factor.ma20", "count": 30}, True),
            c_state_probe("dashboard_cell", {"value": 130.0, "seq": 30, "source": "factor_calc"}, True),
        ],
    }


def expect_sink_factor(body: dict) -> dict:
    events = t28_events(body)
    steps = []
    for i in range(1, 31):
        steps.append({
            "step": i, "event": "FactorEvent",
            "checks": [
                c_ocount(0),
                c_state({"written": {"__int_or_len__": i}}, True),
                c_state({"last": events[i - 1]["payload"]}, False),
            ],
        })
    return {
        "behavior_kind": "factor_sink",
        "derivability": "partial",
        "doc_basis": [
            "config/bodies/sink.factor/body.yaml：『参数组 · 汇（F08 纯汇）。只消费不产出：链路终点，写入确定性 JSONL』；state fields [written, last]；subscribe factor.ma20 filter null",
            "v12.0 §2.2 sink：输出，订阅 FactorEvent，写文件；C5 回放：同输入重跑，结果字节一致",
        ],
        "uncertainties": [
            "JSONL 行的确切字段/嵌套未规定 → 文件检查只断言 30 行、第 i 行含 seq=i 且含数值 100+i、两次运行字节一致。",
            "state.last 的形态（载荷/规范字节串/摘要）未规定 → soft。",
        ],
        "events": events,
        "steps": steps,
        "final_checks": [c_state({"written": {"__int_or_len__": 30}}, True)],
        "trace_checks": ["sink_file_jsonl_30_lines", "sink_file_deterministic_bytes"],
    }


def expect_signal_pool(body: dict) -> dict:
    events = t28_events(body)
    p = body.get("params") or {}
    cap = int(p.get("capacity", 4))
    steps = []
    allowed = ["pool.signals.commands", "pool.signals", "pool.signals.drain"]
    for t in range(1, 13):
        steps.append({
            "step": t, "event": "TimerEvent",
            "checks": [
                c_oallowed(allowed),
                c_state({"tick": t}),
                c_olen("items", 0),
            ],
        })
    idx = 12
    for i in range(1, 31):
        idx += 1
        steps.append({
            "step": idx, "event": "BarEvent",
            "checks": [
                c_oallowed(allowed),
                c_olen("candidates", i),
                c_olen("items", 0),  # 行情到达只登记候选，入池仍在时钟上
                c_state({"tick": 12}),
            ],
        })
    return {
        "behavior_kind": "signal_pool",
        "derivability": "invariant_only",
        "doc_basis": [
            "v12.0 L160/SC3：signal_pool：池角色复合（内聚子体、生命周期、PoolCommand/PoolEvent、折叠展开）；SC3 池生命周期 候选→入池→停留→到期→离开",
            "config/bodies/signal_pool/body.yaml 注释：容量 capacity=4、停留 stay=3；『候选来源：行情到达只登记候选，入池仍在时钟上（激活 ≠ 计算）』；state fields [tick, items, candidates, stage_ct]",
        ],
        "uncertainties": [
            "T2-8 序列（12 拍定时在 30 条 bar 之前）观察不到入池/到期 → 入池语义由补充场景 B 断言（容量内入池为 soft，因『一拍入几条』未逐字规定）。",
            "每次池变化是否都发 drain 快照、stage_ct 的键名与计数口径未规定 → 只断言输出流属于已声明的三条 produce 流。",
        ],
        "events": events,
        "steps": steps,
        "final_checks": [c_state({"tick": 12}), c_olen("items", 0), c_olen("candidates", 30)],
    }


def expect_test_runner(body: dict) -> dict:
    events = t28_events(body)
    steps = []
    tot_p = tot_f = 0
    for i in range(1, 31):
        ok1 = (i % 2 == 0)
        p_i = (1 if ok1 else 0) + 1  # c1 + c2(True)
        f_i = 0 if ok1 else 1
        tot_p += p_i
        tot_f += f_i
        all_ok = (f_i == 0)
        steps.append({
            "step": i, "event": "TestRequest",
            "checks": [
                c_ocount(1),
                c_oeach("test.results", "TestResultEvent"),
                c_oprobe("test_result", {"test_id": f"t-{i}", "passed": p_i, "failed": f_i, "all_ok": all_ok}, True),
                c_state({"requests": i, "passed": tot_p, "failed": tot_f, "last_all_ok": all_ok}),
                c_state({"results": {"__len_or_int__": i}}, False),
            ],
        })
    return {
        "behavior_kind": "test_runner",
        "derivability": "exact",
        "doc_basis": [
            "config/bodies/test.runner/body.yaml：测试统一体（T1）：8 字段同构，与业务统一体同引擎、消费同批事件、产出 TestResultEvent；state fields [requests, passed, failed, last_all_ok, results]；subscribe TestRequest；produce test.results",
            "v13.0（docs/0-摘要_19份现行文档.md T1）：测试统一体 8 协议同构、消费同批事件、产出 TestResultEvent",
        ],
        "uncertainties": [
            "TestResultEvent 载荷字段名未逐字规定 → 探针按别名匹配（test_id/id、passed/n_passed、failed/n_failed、all_ok/ok）并记录实际键名。",
            "results 字段形态（列表/字典/计数）未规定 → soft（允许 len==i 或 int==i）。",
        ],
        "events": events,
        "steps": steps,
        "final_checks": [c_state({"requests": 30, "passed": 45, "failed": 15, "last_all_ok": True})],
        "golden_vectors": {"requests": 30, "passed": 45, "failed": 15, "last_all_ok": True},
    }


EXPECTORS = {
    "tick_source": expect_tick_source,
    "delta.gen": expect_delta_gen,
    "factor_calc": expect_factor_calc,
    "src.signal": expect_src_signal,
    "exec.order": expect_exec_order,
    "factor.perf": expect_factor_perf,
    "delay_feedback": expect_delay_feedback,
    "signal_pool": expect_signal_pool,
    "materializer": expect_materializer,
    "materializer.record": expect_recorder,
    "dashboard_view": expect_dashboard_view,
    "sink.factor": expect_sink_factor,
    "test.runner": expect_test_runner,
}


# ---------------- 补充场景 B 的期望（同样只依据文档/config 注释） ----------------
def expect_supplementary(specs: dict) -> dict:
    out = {}
    # --- delay_feedback：第 delay 个定时边界才出队 ---
    if "delay_feedback" in specs:
        b = specs["delay_feedback"]
        delay = int((b.get("params") or {}).get("delay", 2))
        ev = delay_feedback_scenario_b(b)
        steps = [
            {"step": 1, "event": "PerformanceEvent", "checks": [
                c_ocount(0),
                c_state({"enqueued": 1, "dequeued": 0}),
                c_olen("delay_queue", 1),
            ]},
        ]
        # 第 1..delay-1 个定时边界：不出队；第 delay 个边界：出队 1 条
        for k in range(1, 4):
            idx = 1 + k
            if k < delay:
                checks = [
                    c_ocount(0),
                    c_state({"tick": k, "dequeued": 0}),
                    c_olen("delay_queue", 1),
                ]
            elif k == delay:
                checks = [
                    c_ocount(1),
                    c_oeach("feedback.signal", "FeedbackEvent"),
                    c_oprobe("payload_has_scalar", {"value": 1}, True),  # perf_id=1 随出队回吐
                    c_state({"tick": k, "dequeued": 1}),
                    c_olen("delay_queue", 0),
                ]
            else:
                checks = [
                    c_ocount(0),
                    c_state({"tick": k, "dequeued": 1}),
                    c_olen("delay_queue", 0),
                ]
            steps.append({"step": idx, "event": "TimerEvent", "checks": checks})
        out["delay_feedback.b"] = {
            "body": "delay_feedback",
            "behavior_kind": "delay_feedback",
            "doc_basis": "config/bodies/delay_feedback/body.yaml 注释：『延迟拍数：入队后第 delay 个定时边界才出队（显式延迟，S5 的打断量）』delay=2；『入队侧只排队，就地不回吐』",
            "uncertainties": [
                "FeedbackEvent 载荷字段名未规定 → 用『存在标量叶==1（perf_id）』探针。",
                "FIFO 顺序只入队 1 条，无法验证多元素顺序。",
            ],
            "events": ev,
            "steps": steps,
            "final_checks": [],
        }
    # --- signal_pool：入池在时钟上、容量 4 ---
    if "signal_pool" in specs:
        b = specs["signal_pool"]
        cap = int((b.get("params") or {}).get("capacity", 4))
        ev = signal_pool_scenario_b(b)
        steps = []
        for i in range(1, 6):
            steps.append({"step": i, "event": "BarEvent", "checks": [
                c_olen("candidates", i),
                c_olen("items", 0),
            ]})
        for k in range(1, 6):
            idx = 5 + k
            checks = [
                c_state({"tick": k}),
                c_state_probe("len_at_most", {"field": "items", "max": cap}, True),
            ]
            if k == 1:
                # 时钟边界入池：容量内应入池 4 条（候选区剩 1）——『一拍入几条』未逐字规定 → soft
                checks.append(c_state({"items": {"__int_or_len__": cap}}, False))
                checks.append(c_state({"candidates": {"__int_or_len__": 5 - cap}}, False))
            steps.append({"step": idx, "event": "TimerEvent", "checks": checks})
        out["signal_pool.b"] = {
            "body": "signal_pool",
            "behavior_kind": "signal_pool",
            "doc_basis": "config/bodies/signal_pool/body.yaml 注释：『行情到达只登记候选，入池仍在时钟上（激活 ≠ 计算）』『池容量 4』『SC3 候选→入池→停留→到期→离开』",
            "uncertainties": [
                "『一拍入池几条』（一次填满容量 或 每拍一条）文档未逐字规定 → 首个边界入池数 4 标 soft；硬断言只有：入池前 items=0、入池后任意时刻 items≤capacity、tick 推进。",
                "停留 stay=3 拍的到期/离开时点与被停留对象的选择规则未逐字规定 → 不断言到期时点，仅记录实际序列。",
            ],
            "events": ev,
            "steps": steps,
            "final_checks": [],
        }
    return out


def build_expected() -> dict:
    specs = load_body_specs(CONFIG_DIR)
    bodies = {}
    order = [b for b in BODY_ORDER_PREF if b in specs]
    order += [b for b in sorted(specs) if b not in order and (specs[b].get("behavior") or {}).get("kind")]
    for bid in order:
        body = specs[bid]
        kind = (body.get("behavior") or {}).get("kind")
        if not kind or bid not in EXPECTORS:
            continue
        exp = EXPECTORS[bid](body)
        exp["id"] = bid
        exp["declared_state_fields"] = list(((body.get("state") or {}).get("fields") or []))
        bodies[bid] = exp
    return {
        "schema": "p2e.second-oracle.expected.v1",
        "author_agent": AUTHOR,
        "role": "独立于作者 lead 的第二语义 oracle：只从设计文档 + config 行为规格推导期望，不读生成物/算子/生成器",
        "not_imported_or_read": [
            "v2/resources/operators.py",
            "v2/artifacts/*.generated.py",
            "v2/meta/codegen.py",
            "v2/resources/codegen_templates.py",
            "v2/evidence/audit/T2-8-handwritten-vs-generated.json",
            "v2/evidence/p2-e/golden-vectors.json",
            "v2/evidence/p2-e/independent-oracle.json",
        ],
        "bodies": bodies,
        "supplementary": expect_supplementary(specs),
    }


def main() -> int:
    exp = build_expected()
    OUT_PATH.write_text(json.dumps(exp, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "expected_bodies": len(exp["bodies"]),
        "supplementary": list(exp["supplementary"].keys()),
        "out": str(OUT_PATH),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())