# -*- coding: utf-8 -*-
"""signal.dual_ma（双均线 DualMaSignalBody）统一体完整测试——B05 signal 域 9/9。

r_specific：R-F04-148（F-SIG-6 趋势跟踪信号（双均线）：快/慢均线
金叉提交候选（score=max(1, round(|spread|*1000))、幂等键
dualma:<sym>:<bars>:up）、死叉整仓离场（op=expire、reason=
death_cross、键 :down）；|spread|<min_spread 门槛静默跳过；
收盘价 round4 喂滚动均值）。

工厂缺省构造：BUSINESS_DSL 无 signal.dual_ma 实例节点——参照
B01 materializer／B02 hotspot 工厂直构做法，模块内追加节点
（_dsl_with_dual_ma）在整图上真实实例化，全图 94 体照跑，
双均线为第 95 个 DSL 体。

§1 真实配置：BUSINESS_DSL 无实例节点；追加节点 type dual_ma
    （subscribe market.bar.clean，produce pool.command）。
§2 全系统上下文：真实 95 体图全量运行；market.bar.clean 与
    校验链共享；pool.command 与 signal.threshold 并联产出
    （threshold 94 命令照常）。
§3 功能面：工厂缺省构造与接线、缺省 fast=5/slow=20 四十帧无
    信号（bars=68 照收）、fast=2/slow=3 金叉死叉全循环第二源
    逐位一致（31 命令）、min_spread=0.05 门槛收窄（24 命令、
    首末命令锚点）、fast=3/slow=8 长窗（12 命令、expire 末锚
    点）、工厂窗口序校验（×5）、数值校验（×5）、extra_streams
    校验（×2）、静默 int 截断（×2）、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（family_b 环形缓冲＋滚
动和内核的逐位镜像 _RollingMean；金叉/死叉/门槛/幂等键逻辑），
从 trace 记录独立复算（四元组 subject/payload/meta/ts）。
投递帧不规则，禁算术推算。
"""
import copy

import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import replay_digest

BODY_ID = "signal.dual_ma"


# ---- 工厂缺省构造（B01 materializer 式：DSL 无实例，追加节点直构）----

def _dsl_with_dual_ma(params):
    """整图＋双均线：深拷贝默认图追加 signal.dual_ma 节点（第 95 个 DSL 体）。"""
    dsl = copy.deepcopy(BUSINESS_DSL)
    dsl["bodies"].append({
        "id": BODY_ID,
        "type": "dual_ma",
        "label": "双均线信号",
        "role": "operator",
        "subscribe": ["market.bar.clean"],
        "produce": ["pool.command"],
        "params": dict(params),
    })
    return dsl


# ---- 模块局部第二源助手 ----

class _RollingMean:
    """family_b.rolling_mean 逐位镜像（环形缓冲＋滚动和，O(1) 步进）。

    与内核操作序完全一致：先推环（未满 append／满了覆槽推进
    head），再滚动和（未满 +x／满窗 +x−挤出值），未满返回 None。
    """

    def __init__(self, window):
        self.window = int(window)
        self.buf = []
        self.head = 0
        self.count = 0
        self.sum = 0.0

    def step(self, x):
        x = float(x)
        if self.count < self.window:
            self.buf.append(x)
            self.count += 1
            evicted = None
        else:
            evicted = self.buf[self.head]
            self.buf[self.head] = x
            self.head = (self.head + 1) % self.window
            self.count += 1
        if evicted is None:
            self.sum += x
        else:
            self.sum += x - evicted
        if self.count < self.window:
            return None
        return self.sum / self.window


def _r6(value):
    """_round 逐位镜像（digits=6）：round(float(x), 6)。"""
    return round(float(value), 6)


def _batches(graph, stream, consumer, kind=None):
    """按投递帧重建 consumer 真实处理的批（trace 记录 bodies 含 consumer）。"""
    groups = {}
    for record in graph.trace_events():
        if record.get("stream") != stream:
            continue
        if kind is not None and record.get("kind") != kind:
            continue
        if consumer not in (record.get("bodies") or []):
            continue
        groups.setdefault(int(record.get("iteration") or 0), []).append(record)
    return [(frame, sorted(groups[frame], key=lambda r: int(r.get("seq") or 0)))
            for frame in sorted(groups)]


def _recompute_dual_ma(graph, fast, slow, min_spread):
    """第二源重算：金叉提交/死叉离场/门槛跳过（family_b 内核镜像）。"""
    state = {"mas": {}, "trend": {}, "active": {}, "bars": 0, "signals": 0,
             "expires": 0, "last": {}}
    outs = []
    for _, records in _batches(graph, "market.bar.clean", BODY_ID,
                               "market.bar.clean"):
        for record in records:
            payload = record["envelope"]["payload"]
            symbol = str(payload.get("id") or record["envelope"]["subject"])
            try:
                close = float(payload.get("close", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            if close <= 0.0:
                continue
            entry = state["mas"].get(symbol)
            if entry is None:
                entry = {"fast": _RollingMean(fast), "slow": _RollingMean(slow),
                         "prev_fast": None, "prev_slow": None}
                state["mas"][symbol] = entry
            price = round(close, 4)
            fast_now = entry["fast"].step(price)
            slow_now = entry["slow"].step(price)
            fast_prev, slow_prev = entry["prev_fast"], entry["prev_slow"]
            entry["prev_fast"] = fast_now
            entry["prev_slow"] = slow_now
            state["bars"] += 1
            if slow_now is None or slow_prev is None:
                continue
            trend = state["trend"]
            now_trend = "up" if fast_now > slow_now else (
                "down" if fast_now < slow_now else str(trend.get(symbol, "flat")))
            if symbol in trend:
                prev_trend = "up" if fast_prev > slow_prev else (
                    "down" if fast_prev < slow_prev else str(trend.get(symbol, "flat")))
            else:
                prev_trend = "flat"
            trend[symbol] = now_trend
            spread = (fast_now / slow_now - 1.0) if slow_now > 0.0 else 0.0
            if abs(spread) < min_spread:
                continue
            date = str(payload.get("date") or "")
            bars = state["bars"]
            if now_trend == "up" and prev_trend != "up" \
                    and not state["active"].get(symbol):
                score = max(1, int(round(abs(spread) * 1000.0)))
                state["signals"] += 1
                state["active"][symbol] = True
                state["last"] = {"id": symbol, "side": "buy", "score": score,
                                 "date": date}
                outs.append((symbol,
                             {"op": "submit", "id": symbol, "score": score,
                              "price": _r6(close),
                              "record": {"strategy": "dual_ma", "fast": fast,
                                         "slow": slow,
                                         "fast_ma": round(float(fast_now), 4),
                                         "slow_ma": round(float(slow_now), 4),
                                         "spread": _r6(spread),
                                         "close": round(close, 4),
                                         "price": _r6(close), "date": date}},
                             {"body": BODY_ID,
                              "idempotency_key": "dualma:%s:%s:up"
                                                 % (symbol, date or bars)},
                             float(record["envelope"]["ts"])))
            elif now_trend == "down" and prev_trend != "down" \
                    and state["active"].get(symbol):
                state["expires"] += 1
                state["active"][symbol] = False
                state["last"] = {"id": symbol, "side": "sell", "score": 0,
                                 "date": date}
                outs.append((symbol,
                             {"op": "expire", "id": symbol,
                              "record": {"strategy": "dual_ma",
                                         "reason": "death_cross",
                                         "close": round(close, 4),
                                         "date": date}},
                             {"body": BODY_ID,
                              "idempotency_key": "dualma:%s:%s:down"
                                                 % (symbol, date or bars)},
                             float(record["envelope"]["ts"])))
    return state, outs


def _commands(graph):
    """实际产出命令四元组（subject/payload/meta/ts，按 trace 序）。"""
    return [(r["envelope"]["subject"], r["envelope"]["payload"],
             r["envelope"]["meta"], r["envelope"]["ts"])
            for r in graph.events_of_body(BODY_ID, "pool.command")]


def _assert_state_and_stats(graph, state, outs, fast, slow):
    """体状态与统计对第二源核对（mas 为内核内部态，比对规模与趋势面）。"""
    body = graph.body(BODY_ID)
    assert body.state["bars"] == state["bars"]
    assert body.state["signals"] == state["signals"]
    assert body.state["expires"] == state["expires"]
    assert body.state["trend"] == state["trend"]
    assert body.state["active"] == state["active"]
    assert body.state["last"] == state["last"]
    assert len(body.state["mas"]) == len(state["mas"])
    assert body.stats() == {
        "bars": state["bars"], "signals": state["signals"],
        "expires": state["expires"], "fast": fast, "slow": slow,
        "active": sum(1 for item in state["active"].values() if item),
        "symbols": len(state["mas"]),
        "last": {"id": str(state["last"].get("id", "")),
                 "side": str(state["last"].get("side", "")),
                 "date": str(state["last"].get("date", ""))}}
    assert _commands(graph) == outs
    return body


# ---- §1/§2 工厂缺省构造与接线 ----

def test_factory_default_construction_and_wiring(make_graph):
    """【signal.dual_ma｜用例｜合｜R-F04-148】工厂缺省构造：DSL 无实例节点，追加直构接线。

    BUSINESS_DSL 无 signal.dual_ma 节点；追加节点后引擎恰多一体；
    订阅 market.bar.clean、产出 pool.command；初态/统计零值、
    缺省 fast=5/slow=20；与 threshold 并联产出池命令。
    """
    for item in BUSINESS_DSL.get("bodies") or []:
        assert item.get("id") != BODY_ID, "默认图不应有 %s 实例节点" % BODY_ID
    default_graph = make_graph()
    assert BODY_ID not in default_graph.engine.body_table
    baseline = len(default_graph.engine.body_table)

    graph = make_graph(dsl=_dsl_with_dual_ma({}))
    body = graph.body(BODY_ID)
    assert len(graph.engine.body_table) == baseline + 1
    assert body.subscribe == ["market.bar.clean"]
    assert body.produce == ["pool.command"]
    assert body.state == {"bars": 0, "signals": 0, "expires": 0, "mas": {},
                          "trend": {}, "active": {}, "last": {}}
    assert body.stats() == {"bars": 0, "signals": 0, "expires": 0, "fast": 5,
                            "slow": 20, "active": 0, "symbols": 0,
                            "last": {"id": "", "side": "", "date": ""}}
    table = graph.engine.subscription_table
    assert BODY_ID in table["market.bar.clean"]
    assert table["pool.command"] == ["pool.candidate", "pool.resident"]


# ---- §3 功能面 ----

def test_default_5_20_40f_no_signal(make_graph):
    """【signal.dual_ma｜用例｜正｜R-F04-148】缺省快慢窗 40 帧无信号（慢线未满）。

    bars=68 照收、symbols=4；无金叉：命令零条、last 保持空；
    池命令仍为 threshold 的 94 条（并联产出不受影响）。
    """
    graph = make_graph(dsl=_dsl_with_dual_ma({}))
    graph.run(40)
    state, outs = _recompute_dual_ma(graph, 5, 20, 0.0)
    assert outs == []
    body = _assert_state_and_stats(graph, state, outs, 5, 20)
    assert body.state["bars"] == 68
    assert body.stats() == {"bars": 68, "signals": 0, "expires": 0, "fast": 5,
                            "slow": 20, "active": 0, "symbols": 4,
                            "last": {"id": "", "side": "", "date": ""}}
    assert graph.events_of_body(BODY_ID, "pool.command") == []
    assert graph.pushed("pool.command") == 94


def test_fast2_slow3_40f_golden_death_cycle(make_graph):
    """【signal.dual_ma｜用例｜正｜R-F04-148】fast=2/slow=3 金叉死叉全循环第二源逐位一致。

    短窗高频切换：31 命令（17 金叉＋14 死叉）、在场 3；四元组
    （subject/payload/meta/ts）与体状态（trend/active/last）逐位
    一致。
    """
    graph = make_graph(dsl=_dsl_with_dual_ma({"fast": 2, "slow": 3}))
    graph.run(40)
    state, outs = _recompute_dual_ma(graph, 2, 3, 0.0)
    assert len(outs) == 31
    body = _assert_state_and_stats(graph, state, outs, 2, 3)
    assert body.stats() == {"bars": 68, "signals": 17, "expires": 14,
                            "fast": 2, "slow": 3, "active": 3, "symbols": 4,
                            "last": {"id": "600519.SH", "side": "buy",
                                     "date": ""}}
    assert graph.pushed("pool.command") == 94 + 31


def test_fast2_slow3_min_spread_005_40f(make_graph):
    """【signal.dual_ma｜用例｜合｜R-F04-148】min_spread=0.05 门槛收窄＋首末命令锚点。

    31→24 命令（门槛滤除 7 条小幅金叉/死叉）；首命令锚点
    （000858.SZ score 408、键 dualma:000858.SZ:14:up、ts 9.6）；
    末命令锚点（600519.SH score 205、键 :68:up、ts 浮点痕迹）。
    """
    graph = make_graph(dsl=_dsl_with_dual_ma(
        {"fast": 2, "slow": 3, "min_spread": 0.05}))
    graph.run(40)
    state, outs = _recompute_dual_ma(graph, 2, 3, 0.05)
    assert len(outs) == 24
    body = _assert_state_and_stats(graph, state, outs, 2, 3)
    assert body.stats() == {"bars": 68, "signals": 13, "expires": 11,
                            "fast": 2, "slow": 3, "active": 2, "symbols": 4,
                            "last": {"id": "600519.SH", "side": "buy",
                                     "date": ""}}
    assert outs[0] == (
        "000858.SZ",
        {"op": "submit", "id": "000858.SZ", "score": 408,
         "price": 108.209594,
         "record": {"strategy": "dual_ma", "fast": 2, "slow": 3,
                    "fast_ma": 118.7757, "slow_ma": 84.3478,
                    "spread": 0.408166, "close": 108.2096,
                    "price": 108.209594, "date": ""}},
        {"body": BODY_ID, "idempotency_key": "dualma:000858.SZ:14:up"},
        9.6)
    assert outs[-1] == (
        "600519.SH",
        {"op": "submit", "id": "600519.SH", "score": 205,
         "price": 137.90274,
         "record": {"strategy": "dual_ma", "fast": 2, "slow": 3,
                    "fast_ma": 84.8446, "slow_ma": 70.3976,
                    "spread": 0.20522, "close": 137.9027,
                    "price": 137.90274, "date": ""}},
        {"body": BODY_ID, "idempotency_key": "dualma:600519.SH:68:up"},
        40.80000000000001)


def test_fast3_slow8_40f_long_window(make_graph):
    """【signal.dual_ma｜用例｜合｜R-F04-148】fast=3/slow=8 长窗＋死叉离场末锚点。

    12 命令（7 金叉＋5 死叉）；首命令锚点（000001.SZ score 58、
    键 dualma:000001.SZ:33:up）；末命令为死叉离场（600000.SH
    reason death_cross、键 :63:down、close round4）。
    """
    graph = make_graph(dsl=_dsl_with_dual_ma({"fast": 3, "slow": 8}))
    graph.run(40)
    state, outs = _recompute_dual_ma(graph, 3, 8, 0.0)
    assert len(outs) == 12
    body = _assert_state_and_stats(graph, state, outs, 3, 8)
    assert body.stats() == {"bars": 68, "signals": 7, "expires": 5,
                            "fast": 3, "slow": 8, "active": 2, "symbols": 4,
                            "last": {"id": "600000.SH", "side": "sell",
                                     "date": ""}}
    assert outs[0] == (
        "000001.SZ",
        {"op": "submit", "id": "000001.SZ", "score": 58,
         "price": 50.526613,
         "record": {"strategy": "dual_ma", "fast": 3, "slow": 8,
                    "fast_ma": 81.6952, "slow_ma": 77.2223,
                    "spread": 0.057922, "close": 50.5266,
                    "price": 50.526613, "date": ""}},
        {"body": BODY_ID, "idempotency_key": "dualma:000001.SZ:33:up"},
        22.799999999999994)
    assert outs[-1] == (
        "600000.SH",
        {"op": "expire", "id": "600000.SH",
         "record": {"strategy": "dual_ma", "reason": "death_cross",
                    "close": 50.3662, "date": ""}},
        {"body": BODY_ID, "idempotency_key": "dualma:600000.SH:63:down"},
        38.400000000000006)
    assert graph.pushed("pool.command") == 94 + 12


# ---- 工厂校验（反/静默） ----

@pytest.mark.parametrize("params", [
    pytest.param({"fast": 20, "slow": 5}, id="fast>slow"),
    pytest.param({"fast": 0, "slow": 20}, id="fast=0"),
    pytest.param({"fast": -3, "slow": 20}, id="fast=-3"),
    pytest.param({"fast": 5, "slow": 5}, id="fast==slow"),
    pytest.param({"fast": 5, "slow": 4}, id="slow<fast"),
])
def test_factory_rejects_bad_window_order(make_graph, params):
    """【signal.dual_ma｜用例｜反｜R-F04-148】工厂拒绝窗口序不满足 1<=fast<slow（×5）。"""
    with pytest.raises(ConfigError, match="双均线需满足 1 <= fast < slow"):
        make_graph(dsl=_dsl_with_dual_ma(params))


@pytest.mark.parametrize("params, fragment", [
    pytest.param({"fast": "abc"}, "统一体 signal.dual_ma 的 fast 必须是数值",
                 id="fast=str"),
    pytest.param({"slow": "x"}, "统一体 signal.dual_ma 的 slow 必须是数值",
                 id="slow=str"),
    pytest.param({"fast": None}, "统一体 signal.dual_ma 的 fast 必须是数值",
                 id="fast=None"),
    pytest.param({"min_spread": "abc"},
                 "统一体 signal.dual_ma 的 min_spread 必须是数值",
                 id="min_spread=str"),
    pytest.param({"min_spread": None},
                 "统一体 signal.dual_ma 的 min_spread 必须是数值",
                 id="min_spread=None"),
])
def test_factory_rejects_non_numeric(make_graph, params, fragment):
    """【signal.dual_ma｜用例｜反｜R-F04-148】工厂拒绝非数值 fast/slow/min_spread（×5）。"""
    with pytest.raises(ConfigError, match=fragment):
        make_graph(dsl=_dsl_with_dual_ma(params))


@pytest.mark.parametrize("extra_streams", [
    pytest.param("x", id="extra=str"),
    pytest.param([1, 2], id="extra=int_list"),
])
def test_factory_rejects_bad_extra_streams(make_graph, extra_streams):
    """【signal.dual_ma｜用例｜反｜R-F04-148】工厂拒绝非法 extra_streams（×2）。"""
    with pytest.raises(ConfigError, match="双均线 extra_streams 必须是字符串列表"):
        make_graph(dsl=_dsl_with_dual_ma({"extra_streams": extra_streams}))


@pytest.mark.parametrize("params, expected_fast", [
    pytest.param({"fast": 1.5}, 1, id="fast=1.5→1"),
    pytest.param({"fast": True}, 1, id="fast=True→1"),
])
def test_silent_int_truncation(make_graph, params, expected_fast):
    """【signal.dual_ma｜用例｜反-静默｜R-F04-148】fast 经 float→int 静默截断（×2）。

    1.5/True 均 float→int 截断为 1（缺省 slow=20 门通过），
    不报错；stats.fast 即截断值。
    """
    graph = make_graph(dsl=_dsl_with_dual_ma(params))
    body = graph.body(BODY_ID)
    assert body.stats() == {"bars": 0, "signals": 0, "expires": 0,
                            "fast": expected_fast, "slow": 20, "active": 0,
                            "symbols": 0,
                            "last": {"id": "", "side": "", "date": ""}}


# ---- 确定性 ----

def test_determinism_replay(make_graph):
    """【signal.dual_ma｜用例｜合｜R-F01-071】同输入复跑全状态摘要一致（快照复放等价）。"""
    dsl = _dsl_with_dual_ma({"fast": 2, "slow": 3})
    graph = make_graph(dsl=dsl)
    graph.run(40)
    assert replay_digest(make_graph, dsl, 40) == graph.digest()
