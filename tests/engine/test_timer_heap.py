# -*- coding: utf-8 -*-
"""M2 定时器堆：到点顺序 / 先续订再发布 / 覆盖注册 / 惰性取消 / ENDLESS 单发 / 触发计数 / 堆不入快照两回放等价 + 反例族。"""
import pytest

from conftest import CounterBody, std_streams

from engine.envelope import new_event
from engine.trace import TraceRecorder
from engine.timer import ENDLESS, TimerHeap


def new_heap():
    recorder = TraceRecorder()
    return TimerHeap(trace_sink=recorder), recorder


def log_actions(log):
    return [(t["action"], t["body_id"], t["kind"], t["next_ts"]) for t in log]


def test_m2_e1_pop_order_by_next_ts_then_seq():
    """【定时器堆｜M2-E1｜正｜R-F01-082、R-F03-033】+1/+2/+3 三项 pop 顺序严格 (1)(2)(3)，同刻以 seq 决胜。

    判定注记：设计输入「注册 +1/+2/+3 三项」若按周期语义，+1 项将于 2.0/3.0 再次到点
    （pop_due(3.0) 得 [A,B,A,C,A]，续订行为由 M2-E2 单独覆盖）。为断言设计预期值
    「pop 顺序严格 [(1),(2),(3)]」，三项以 end_time==首次到点注册为单发视野。
    """
    heap, rec = new_heap()
    heap.register("A", "t", 1.0, end_time=1.0, now=0.0)
    heap.register("B", "t", 2.0, end_time=2.0, now=0.0)
    heap.register("C", "t", 3.0, end_time=3.0, now=0.0)
    due, renewed = heap.pop_due(3.0)
    assert [e.body_id for e in due] == ["A", "B", "C"], "pop 顺序严格 [(1),(2),(3)]"
    assert renewed == 0, "单发视野不续订"
    publishes = [t for t in log_actions(rec.timer_log()) if t[0] == "publish"]
    assert [(p[1], p[3]) for p in publishes] == [("A", 1.0), ("B", 2.0), ("C", 3.0)]
    # 同刻以 seq 决胜
    heap2, _ = new_heap()
    heap2.register("X", "t", 1.0, now=0.0)
    heap2.register("Y", "t", 1.0, now=0.0)
    due2, _ = heap2.pop_due(1.0)
    assert [e.body_id for e in due2] == ["X", "Y"], "同刻以注册 seq 决胜"


def test_m2_e2_renew_before_publish(make_bare):
    """【定时器堆｜M2-E2｜正｜R-F01-082、R-F01-073、R-F03-033、R-F02-087】周期项到点先续订后发布，下一到点严格 +interval。"""
    heap, rec = new_heap()
    heap.register("A", "tick", 1.0, now=0.0)
    due, renewed = heap.pop_due(1.0)
    assert renewed == 1 and len(due) == 1
    actions = log_actions(rec.timer_log())
    renew_idx = actions.index(("renew", "A", "tick", 2.0))
    publish_idx = actions.index(("publish", "A", "tick", 1.0))
    assert renew_idx < publish_idx, "续订记录必须先于发布记录"
    # 下一到点严格 +interval：1.9 不到点，2.0 到点
    due_early, _ = heap.pop_due(1.9)
    assert due_early == []
    due_next, renewed_next = heap.pop_due(2.0)
    assert len(due_next) == 1 and due_next[0].next_ts == 2.0, "下一到点严格 +interval（1.0→2.0）"
    assert renewed_next == 1
    # 引擎侧：到点后发布 timer.ticks 事件（Tmr）
    rig = make_bare([CounterBody(subscribe=("timer.ticks",), produce=("demo.out",))],
                    streams=std_streams(metrics=False, timer=True))
    engine, clock, trace = rig["engine"], rig["clock"], rig["trace"]
    engine.timer.register("demo.echo", "clock", 1.2, now=0.0)
    clock.advance(1.2)
    frame = engine.iterate()
    assert frame["timer_fired"] == 1
    tmr = [e for e in trace.events if e["cat"] == "Tmr"]
    assert tmr and tmr[0]["kind"] == "timer.tick" and tmr[0]["subject"] == "demo.echo"


def test_m2_e3_reregister_overrides():
    """【定时器堆｜M2-E3｜正｜R-F03-039、R-F01-078】同 (body_id,kind) 二次注册：堆中唯一且 next_ts==新值，旧项到点 cancel_drop。"""
    heap, rec = new_heap()
    heap.register("A", "t", 1.0, now=0.0)
    heap.register("A", "t", 5.0, now=0.0)
    assert heap.size == 1, "堆中该项唯一"
    entries = heap.entries()
    assert len(entries) == 1 and entries[0]["next"] == 5.0
    registers = [t for t in log_actions(rec.timer_log()) if t[0] == "register"]
    assert len(registers) == 2, "注册计数不重复：两次注册两次记录，堆中一项"
    due, renewed = heap.pop_due(1.0)
    assert due == [] and renewed == 0, "旧 +1 项已被覆盖，不发布"
    actions = log_actions(rec.timer_log())
    assert ("cancel_drop", "A", "t", 1.0) in actions, "旧 seq 到点以 cancel_drop 落日志"
    assert heap.size == 1, "+5 项不受影响"
    due_late, _ = heap.pop_due(5.0)
    assert [e.body_id for e in due_late] == ["A"]


def test_m2_e4_lazy_cancel_drops_at_pop():
    """【定时器堆｜M2-E4｜正｜R-F03-039、R-F01-074】注册 +1 随即 cancel：到点不发布，cancel_drop 入日志，其余项不受影响。"""
    heap, rec = new_heap()
    heap.register("A", "t", 1.0, now=0.0)
    heap.register("B", "t", 2.0, now=0.0)
    assert heap.cancel("A", "t") is True
    due, renewed = heap.pop_due(2.0)
    assert [e.body_id for e in due] == ["B"], "被取消项不发布"
    assert renewed == 1, "B 正常续订"
    actions = log_actions(rec.timer_log())
    assert ("cancel_drop", "A", "t", 1.0) in actions
    publishes = [a for a in actions if a[0] == "publish"]
    assert publishes and all(p[1] == "B" for p in publishes), "A 无任何 publish"


def test_m2_e5_single_shot_no_renew():
    """【定时器堆｜M2-E5｜正｜R-F01-082、R-F01-083】到点后不再续订：恰发布一次，堆中无该 (body_id,kind) 新项。

    解读：设计文本「interval=ENDLESS 的单发」在实现语义中由「有限 end_time==首次到点」达成
    （续订条件 next_ts+interval<=end_time 不成立）；直读 interval=ENDLESS 则永不到点，两个面都断言。
    """
    heap, rec = new_heap()
    # 面 1：有限视野 → 恰发布一次、不续订、堆空
    heap.register("one", "shot", 1.0, end_time=1.0, now=0.0)
    assert heap.size == 1
    due, renewed = heap.pop_due(1.0)
    assert len(due) == 1 and renewed == 0
    assert heap.size == 0, "到点后堆中无该 (body_id,kind) 新项"
    again, _ = heap.pop_due(5.0)
    assert again == [], "恰发布一次"
    publishes = [t for t in log_actions(rec.timer_log()) if t[0] == "publish"]
    assert len(publishes) == 1
    # 面 2：直读 interval=ENDLESS → next_ts=ENDLESS 永不到点
    heap2, _ = new_heap()
    heap2.register("lazy", "shot", ENDLESS, now=0.0)
    assert heap2.entries()[0]["next"] == ENDLESS
    due_lazy, _ = heap2.pop_due(1e17)
    assert due_lazy == [] and heap2.size == 1


def test_m2_e6_publish_count_reproducible():
    """【定时器堆｜M2-E6｜正｜R-F01-081、R-F02-273】基线装配 N 步定时器触发数>0 且随步数可复现精确值（探测基线 33）。"""
    from backtest.runner import build_system
    from config.demo_graph import DEMO_DSL

    counts = []
    digests = []
    for _ in range(2):
        system = build_system(dsl=DEMO_DSL)
        for _step in range(10):
            system.iterate(1.2)
        log = system.engine.trace_sink.timer_log()
        counts.append(sum(1 for t in log if t["action"] == "publish"))
        digests.append(system.store.digest())
    assert counts[0] == counts[1] == 33, "两次独立运行触发计数必须相等（探测基线 33），实际 %r" % counts
    assert counts[0] > 0
    assert digests[0] == digests[1], "同种子两次独立运行终点 digest 相等"


def test_m2_a1_illegal_interval():
    """【定时器堆｜M2-A1｜反｜R-F03-039、R-F01-073】register interval=0 或负 → ValueError。"""
    heap, _ = new_heap()
    for bad in (0, -1):
        with pytest.raises(ValueError, match="定时器周期必须为正"):
            heap.register("A", "t", bad, now=0.0)


def test_m2_a2_timer_never_calls_fn(make_bare):
    """【定时器堆｜M2-A2｜反｜R-F01-083、R-F02-064】到点仅发 timer.ticks 事件：堆自身不调 fn，调用只来自投递路径。"""
    heap, _ = new_heap()
    body = CounterBody(subscribe=("timer.ticks",), produce=("demo.out",))
    heap.register("demo.echo", "t", 1.0, now=0.0)
    due, _ = heap.pop_due(1.0)
    assert len(due) == 1
    assert body.fn_calls == 0, "TimerHeap 单独 pop 不触发任何 fn"
    # 引擎侧：fn 只能由事件投递路径触发，calls 计数与 publish 计数分离
    rig = make_bare([body], streams=std_streams(metrics=False, timer=True))
    engine, clock, trace = rig["engine"], rig["clock"], rig["trace"]
    engine.iterate()  # 无事件帧：fn 不因定时器注册而被调
    assert body.fn_calls == 0
    engine.timer.register("demo.echo", "t", 1.0, now=0.0)
    clock.advance(1.0)
    frame = engine.iterate()
    assert body.fn_calls == 1, "调用由 Tmr 事件投递触发"
    assert frame["timer_fired"] == 1
    assert len(trace.calls.get("demo.echo") or []) == 1
    publishes = [t for t in trace.timer_log() if t["action"] == "publish"]
    assert len(publishes) == 1, "publish 计数与 calls 计数分离（各为 1，口径不同）"


def test_m2_a3_heap_not_in_snapshot_replay_equivalence(make_bare):
    """【定时器堆｜M2-A3｜正｜R-F02-259、F-BT-12】堆不入快照的两回放等价（周期+单发）。

    裁定后实现：快照产物不含定时器堆（R-F02-259 前提，F-BT-12 采纳）。恢复点取帧边界
    （该拍到点已发布，堆上余项 next_ts 均大于当前时刻），两种恢复实现都不丢拍不加拍：
    - 实现甲（录制重发）：直放录制的到点 TimerEvent 按原 ts 重发 timer.ticks，堆不参与续放；
    - 实现乙（注册堆重建）：按注册表 register(now=next_ts−interval) 重建堆，首次到点回落
      原 next_ts；已消费的单发（end_time==首次到点，M2-E5 语义）不重注册。
    对比口径 (kind, subject, payload, ts)——meta.timer_seq 为堆生命周期内部序号（乙重建后
    重新计数），不属回放等价口径。负例断言单发重注册将二次发布、破坏等价。
    """
    def fresh(n, iteration, next_seq, now):
        """恢复点重建：分片（state）+ 引擎计数（iteration/next_seq）+ 时钟——快照可复原的全部输入，无堆。"""
        rig = make_bare([CounterBody(subscribe=("timer.ticks",), produce=("demo.out",))],
                        streams=std_streams(metrics=False, timer=True))
        engine, clock = rig["engine"], rig["clock"]
        engine.body_table["demo.echo"].state = {"n": n}
        engine.iteration = iteration
        engine.next_seq = next_seq
        clock.set_time(now)
        return rig

    def tmr_fires(trace):
        """Tmr 到点流四字段签名 (kind, subject, payload, ts)。"""
        return [(r["kind"], r["subject"], r["envelope"]["payload"], r["ts"])
                for r in trace.events if r["cat"] == "Tmr"]

    # 直放（参照）：周期 tick（ENDLESS）+ 单发 shot（end_time==首次到点），6 帧每帧 +1.0
    direct = make_bare([CounterBody(subscribe=("timer.ticks",), produce=("demo.out",))],
                       streams=std_streams(metrics=False, timer=True))
    engine, clock, trace = direct["engine"], direct["clock"], direct["trace"]
    engine.timer.register("demo.echo", "tick", 1.0, now=0.0)
    engine.timer.register("demo.echo", "shot", 2.0, end_time=2.0, now=0.0)
    cut = {}
    for i in range(1, 7):
        clock.advance(1.0)
        engine.iterate()
        if i == 3:  # 恢复点：第 3 帧后帧边界 T=3.0
            cut = {
                "n": engine.body_table["demo.echo"].state["n"],
                "iteration": engine.iteration,
                "next_seq": engine.next_seq,
                "now": clock.now(),
                "heap_next": engine.timer.entries()[0]["next"],
                "heap_size": len(engine.timer.entries()),
            }
    fires = tmr_fires(trace)
    assert sorted(f[3] for f in fires if f[2]["kind"] == "tick") == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0], "周期 6 拍"
    assert [f[3] for f in fires if f[2]["kind"] == "shot"] == [2.0], "单发恰 2.0 一拍"
    assert cut["heap_size"] == 1 and cut["heap_next"] == 4.0, "恢复点堆上仅余周期项 next=4.0（单发已消费）"
    tail = [f for f in fires if f[3] > cut["now"]]
    assert [(f[2]["kind"], f[3]) for f in tail] == [("tick", 4.0), ("tick", 5.0), ("tick", 6.0)]

    # 实现甲（录制重发）：按直放录制的 TimerEvent 原时间戳重发，堆不参与续放
    rig_a = fresh(cut["n"], cut["iteration"], cut["next_seq"], cut["now"])
    engine_a, clock_a, trace_a = rig_a["engine"], rig_a["clock"], rig_a["trace"]
    recorded = [r for r in trace.events if r["cat"] == "Tmr" and r["ts"] > cut["now"]]
    for _ in range(3):
        clock_a.advance(1.0)
        for rec in recorded:
            if rec["ts"] == clock_a.now():
                engine_a.submit("timer.ticks", new_event(
                    "Tmr", rec["kind"], rec["subject"], rec["envelope"]["payload"],
                    rec["envelope"]["meta"], ts=rec["ts"]))
        engine_a.iterate()
    assert tmr_fires(trace_a) == tail, "实现甲（录制重发）续放 Tmr 流与直放尾段全等"

    # 实现乙（注册堆重建）：register(now=next_ts−interval) 令首次到点回落原 next_ts；
    # 已消费单发不重注册（重注册即二次发布——下方负例钉死该边界）
    rig_b = fresh(cut["n"], cut["iteration"], cut["next_seq"], cut["now"])
    engine_b, clock_b, trace_b = rig_b["engine"], rig_b["clock"], rig_b["trace"]
    engine_b.timer.register("demo.echo", "tick", 1.0, now=cut["heap_next"] - 1.0)
    assert engine_b.timer.entries()[0]["next"] == 4.0, "注册堆重建：首次到点回落在原 next_ts"
    for _ in range(3):
        clock_b.advance(1.0)
        engine_b.iterate()
    assert tmr_fires(trace_b) == tail, "实现乙（注册堆重建）续放 Tmr 流与直放尾段全等"
    assert tmr_fires(trace_b) == tmr_fires(trace_a), "两实现互相全等"

    # 终态等价：状态分片与 store digest
    n_direct = engine.body_table["demo.echo"].state["n"]
    assert n_direct == 7, "直放 7 拍全数投递"
    assert engine_a.body_table["demo.echo"].state["n"] == n_direct
    assert engine_b.body_table["demo.echo"].state["n"] == n_direct
    assert engine_a.store.digest() == engine.store.digest(), "实现甲续放终态分片 digest 与直放全等"
    assert engine_b.store.digest() == engine.store.digest(), "实现乙续放终态分片 digest 与直放全等"

    # 负例：已消费单发在恢复点重注册 → 5.0 二次发布，偏离直放
    rig_c = fresh(cut["n"], cut["iteration"], cut["next_seq"], cut["now"])
    engine_c, clock_c, trace_c = rig_c["engine"], rig_c["clock"], rig_c["trace"]
    engine_c.timer.register("demo.echo", "tick", 1.0, now=3.0)
    engine_c.timer.register("demo.echo", "shot", 2.0, end_time=2.0, now=3.0)
    for _ in range(3):
        clock_c.advance(1.0)
        engine_c.iterate()
    fires_c = tmr_fires(trace_c)
    assert [f[3] for f in fires_c if f[2]["kind"] == "shot"] == [5.0], "重注册单发二次发布（5.0）"
    assert fires_c != tail, "二次发布破坏与直放的等价"


def test_m2_a4_cancel_after_pop_benign():
    """【定时器堆｜M2-A4｜反｜R-F03-039】cancel 已出队项 → 良性 no-op，计数不越界。"""
    heap, rec = new_heap()
    heap.register("one", "shot", 1.0, end_time=1.0, now=0.0)
    due, _ = heap.pop_due(1.0)
    assert len(due) == 1
    assert heap.cancel("one", "shot") is False, "已出队后取消为良性 no-op"
    assert heap.size == 0
    heap.register("two", "periodic", 1.0, now=0.0)
    assert heap.cancel("two", "periodic") is True
    assert heap.cancel("two", "periodic") is False, "二次取消仍为 False，不产生重复 cancel 记录"
    drops = [t for t in log_actions(rec.timer_log()) if t[0] == "cancel_drop"]
    assert len(drops) == 0, "取消动作本身不产生 cancel_drop"
    assert heap.size == 0
