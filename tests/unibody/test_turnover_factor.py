# -*- coding: utf-8 -*-
"""factor.turnover（换手率因子）统一体完整测试——B04 factor 域。

r_specific：turnover_factor 类型无专属需求（0 条），按 B02 先例引用
通用池：GR-DOMAIN-factor（因子域功能完整：成交量/流通股本、窗口
滚动均值、参数化变体）、GR-LIFECYCLE（状态生命周期：预载静默、
成分进出、校验、确定性）、GR-STREAM（流向正确：成分/股本/对齐 bar
三流门控与悬空 factor.turnover 产出）。

§1 真实配置：BUSINESS_DSL 节点 factor.turnover（params {window 5}，
    subscribe [market.bar.aligned, data.fundamental,
    data.index_membership]，produce factor.turnover；无消费者＝悬空流）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）——bar 链对齐
    批（28 批@60f，ts=2.4k 精确）、基本面批（股本恒定 4 标的）、指数
    成分（4 adds@4、600000.SH remove@34）按帧内流注册序分派。
§3 功能面：DSL 实例与初态、股本/成分预载期、首两批第二源+探针常数、
    34 帧中程（移出成分可见性、passed 按帧×流计数）、window=2 变体、
    仅订阅 aligned 的 missing 旁路变体、窗口校验（反）、60 帧长跑
    全量第二源、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（成分 add/remove 门控、
float_shares>0 门控、missing 计数、history 定长截断、窗口均值、
passed 每帧×流 +1）从对齐/基本面/成分记录（status=processed，按
（投递帧,流注册序,seq）分派序）独立复算；绝不 import 引擎或族库求期望。
"""

import pytest

from bodies.business import TurnoverFactorBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "factor.turnover"
WINDOW = 5
SUBSCRIBES = ["market.bar.aligned", "data.fundamental", "data.index_membership"]

FLOAT_SHARES = {  # 基本面批股本恒定（探针标定）
    "000001.SZ": 109120000.0, "000858.SZ": 1056640000.0,
    "600000.SH": 373440000.0, "600519.SH": 907680000.0,
}
SYMBOLS = set(FLOAT_SHARES)

# 流注册序（引擎帧内分派序）：aligned(9) → fundamental(15) → membership(19)
_STREAM_INDEX = {s["name"]: i for i, s in enumerate(BUSINESS_DSL["streams"])}


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _turnover_replay(graph, window=WINDOW):
    """第二源：按引擎分派序独立复算全部 factor.turnover 事件与终态。

    passed 每次 _run 调用（帧×流）+1；成员门控按 seen；股本未到
    missing 跳过；history 定长 window 截断；value=窗口均值。
    """
    records = []
    for kind in SUBSCRIBES:
        records.extend(
            r for r in graph.trace_events(kind=kind) if r["status"] == "processed"
        )
    groups = {}
    for record in records:
        groups.setdefault((record["iteration"], record["kind"]), []).append(record)
    state = {
        "window": window, "seen": False, "members": {}, "float_shares": {},
        "history": {}, "events": 0, "missing": 0, "passed": 0,
    }
    expected = []
    for frame, kind in sorted(groups, key=lambda g: (g[0], _STREAM_INDEX[g[1]])):
        for record in groups[(frame, kind)]:
            payload = record["envelope"]["payload"]
            if kind == "data.index_membership":
                state["seen"] = True
                symbol = str(payload.get("symbol") or record["subject"])
                if str(payload.get("action", "add")) == "add":
                    state["members"][symbol] = True
                else:
                    state["members"].pop(symbol, None)
                continue
            if kind == "data.fundamental":
                symbol = str(payload.get("id") or record["subject"])
                shares = payload.get("float_shares")
                if shares is not None and float(shares) > 0.0:
                    state["float_shares"][symbol] = float(shares)
                continue
            # market.bar.aligned
            symbol = str(payload.get("symbol") or record["subject"])
            if state["seen"] and symbol not in state["members"]:
                continue  # 非成分股不发因子
            shares = float(state["float_shares"].get(symbol, 0.0) or 0.0)
            volume = float(payload.get("volume", 0.0) or 0.0)
            if shares <= 0.0:
                state["missing"] += 1
                continue
            turnover = _r(volume / shares)
            history = state["history"].setdefault(symbol, [])
            history.append(turnover)
            if len(history) > window:
                del history[: len(history) - window]
            value = _r(sum(history) / len(history))
            state["events"] += 1
            expected.append({
                "payload": {
                    "symbol": symbol, "turnover": turnover, "value": value,
                    "window": len(history),
                    "as_of": _r(float(record["envelope"]["ts"])),
                },
                "subject": symbol,
                "ts": float(record["envelope"]["ts"]),
            })
        state["passed"] += 1
    return expected, state


def _assert_events_match(graph, expected):
    """实际 factor.turnover 事件与第二源期望逐位对账（悬空流）。"""
    actual = graph.events_of_body(BODY_ID, "factor.turnover")
    assert len(actual) == len(expected)
    for record, want in zip(actual, expected):
        assert record["envelope"]["payload"] == want["payload"]
        assert record["subject"] == want["subject"]
        assert record["envelope"]["ts"] == want["ts"]
        assert record["envelope"]["meta"] == {"body": BODY_ID}
        assert record["kind"] == "factor.turnover"
    return actual


def test_dsl_instance_and_wiring(full_graph):
    """【factor.turnover｜DSL 实例与初态｜正｜GR-DOMAIN-factor】

    真实配置实例：params {window 5}、subscribe 三流、produce
    factor.turnover（悬空无订阅者）；初态八键全零/false；stats 全零；
    out_kinds=[factor.turnover]。
    """
    node = _node()
    assert node["type"] == "turnover_factor"
    assert node["params"] == {"window": 5}
    assert node["subscribe"] == SUBSCRIBES
    assert node["produce"] == ["factor.turnover"]
    graph = full_graph
    body = graph.body(BODY_ID)
    assert isinstance(body, TurnoverFactorBody)
    assert body.window == 5
    assert body.out_kinds == ["factor.turnover"]
    assert body.state == {
        "window": 5, "seen": False, "members": {}, "float_shares": {},
        "history": {}, "events": 0, "missing": 0, "passed": 0,
    }
    assert body.stats() == {
        "window": 5, "members": 0, "float_shares": 0,
        "events": 0, "missing": 0, "passed": 0,
    }
    assert not graph.engine.subscription_table.get("factor.turnover")


def test_preload_before_first_bar(full_graph):
    """【factor.turnover｜股本与成分预载期｜正｜GR-DOMAIN-factor】

    5 帧：基本面（4 标的股本）与成分（4 adds）均已于帧 4 投递 →
    seen=True、股本探针恒定值、成员 4；首根对齐 bar 要到帧 6 →
    events=0、无输出；passed=2（帧×流各一次 _run）。
    """
    graph = full_graph
    graph.run(5)
    expected, mirror = _turnover_replay(graph)
    assert expected == []
    _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["seen"] is True
    assert body.state["float_shares"] == FLOAT_SHARES
    assert set(body.state["members"]) == SYMBOLS
    assert all(value is True for value in body.state["members"].values())
    assert body.stats() == {
        "window": 5, "members": 4, "float_shares": 4,
        "events": 0, "missing": 0, "passed": 2,
    }


def test_first_batches_second_source(full_graph):
    """【factor.turnover｜首两批第二源与探针常数｜正｜GR-DOMAIN-factor】

    8 帧（2 个对齐批）：首批探针 {000001.SZ 8e-05、000858.SZ 6e-06、
    600000.SH 1.9e-05、600519.SH 9e-06}（window=1、as_of=2.4）；次批
    000001.SZ {turnover 4e-05、value 6e-05（两值均值）、window=2}；
    事件与第二源镜像逐位对账。
    """
    graph = full_graph
    graph.run(8)
    expected, mirror = _turnover_replay(graph)
    assert len(expected) == 8
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    first = {r["subject"]: r["envelope"]["payload"] for r in events
             if r["envelope"]["ts"] == 2.4}
    assert first == {
        "000001.SZ": {"symbol": "000001.SZ", "turnover": 8e-05,
                      "value": 8e-05, "window": 1, "as_of": 2.4},
        "000858.SZ": {"symbol": "000858.SZ", "turnover": 6e-06,
                      "value": 6e-06, "window": 1, "as_of": 2.4},
        "600000.SH": {"symbol": "600000.SH", "turnover": 1.9e-05,
                      "value": 1.9e-05, "window": 1, "as_of": 2.4},
        "600519.SH": {"symbol": "600519.SH", "turnover": 9e-06,
                      "value": 9e-06, "window": 1, "as_of": 2.4},
    }
    second = [r for r in events if r["envelope"]["ts"] == 4.8
              and r["subject"] == "000001.SZ"]
    assert len(second) == 1
    assert second[0]["envelope"]["payload"] == {
        "symbol": "000001.SZ", "turnover": 4e-05, "value": 6e-05,
        "window": 2, "as_of": 4.8,
    }
    assert body.stats()["events"] == 8


def test_mid_run_state_anchor_34f(full_graph):
    """【factor.turnover｜34 帧中程：移出成分与 passed 计数｜正｜GR-LIFECYCLE】

    34 帧：15 个对齐批 → 60 事件；600000.SH 于帧 34 被移出成分（先于
    该帧成分事件投递的对齐批仍产出）→ members=3、每批事件照常 4 条；
    passed=33（15 aligned+16 fundamental+2 membership 帧次）；history
    全部定长 5；股本 4 键恒定；与第二源镜像全等。
    """
    graph = full_graph
    graph.run(34)
    expected, mirror = _turnover_replay(graph)
    assert len(expected) == 60
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["members"] == {
        "000001.SZ": True, "000858.SZ": True, "600519.SH": True,
    }
    assert body.state["float_shares"] == FLOAT_SHARES
    assert set(body.state["history"]) == SYMBOLS
    assert all(len(h) == 5 for h in body.state["history"].values())
    per = {}
    for record in events:
        per.setdefault(record["subject"], []).append(record["envelope"]["payload"])
    assert {k: len(v) for k, v in per.items()} == {
        "000001.SZ": 15, "000858.SZ": 15, "600000.SH": 15, "600519.SH": 15,
    }
    assert per["600000.SH"][-1]["as_of"] == 36.0  # 移出成分前的最后一批
    assert all(p["window"] == 5 for payloads in per.values() for p in payloads[4:])
    assert body.stats() == {
        "window": 5, "members": 3, "float_shares": 4,
        "events": 60, "missing": 0, "passed": 33,
    }


def test_window_variant(make_graph):
    """【factor.turnover｜window=2 参数化变体｜正｜GR-DOMAIN-factor】

    变体 window=2：history 定长 2、payload window≤2、value=近 2 期
    均值；事件与第二源（window=2）逐位对账；状态镜像 window=2。
    """
    dsl = dsl_variant(BODY_ID, params={"window": 2})
    graph = make_graph(dsl=dsl)
    graph.run(12)
    body = graph.body(BODY_ID)
    assert body.window == 2
    expected, mirror = _turnover_replay(graph, window=2)
    assert len(expected) == 16  # 4 对齐批 × 4 标的
    events = _assert_events_match(graph, expected)
    assert body.state == mirror
    assert body.state["window"] == 2
    assert all(len(h) == 2 for h in body.state["history"].values())
    for record in events:
        assert record["envelope"]["payload"]["window"] <= 2


def test_membership_gate_missing_path(make_graph):
    """【factor.turnover｜仅订阅 aligned 的 missing 旁路｜正｜GR-STREAM】

    变体 subscribe=[market.bar.aligned]（引擎按 body.subscribe 接线）：
    seen 恒 False（成分门控全放行）、股本永不到 → 每根对齐 bar 计
    missing 跳过、0 事件；passed=4（仅 aligned 帧次）；状态八键直验。
    """
    dsl = dsl_variant(BODY_ID, subscribe=["market.bar.aligned"])
    graph = make_graph(dsl=dsl)
    graph.run(12)
    body = graph.body(BODY_ID)
    assert body.subscribe == ["market.bar.aligned"]
    aligned = [r for r in graph.trace_events(kind="market.bar.aligned")
               if r["status"] == "processed"]
    assert len(aligned) == 16
    assert "factor.turnover" not in graph.engine.subscription_table["data.fundamental"]
    assert "factor.turnover" not in graph.engine.subscription_table["data.index_membership"]
    assert graph.events_of_body(BODY_ID, "factor.turnover") == []
    assert body.state == {
        "window": 5, "seen": False, "members": {}, "float_shares": {},
        "history": {}, "events": 0, "missing": 16, "passed": 4,
    }
    assert body.stats()["missing"] == len(aligned)


def test_validation_errors(make_graph):
    """【factor.turnover｜窗口校验｜反｜GR-LIFECYCLE】

    直接构造：int() 后 <=0 → "窗口必须为正整数: %r"（无前缀）；负小数
    int 截断到 0 同样拒绝；2.9 → 2 放行。DSL 变体：str/float/0/True
    全部走工厂前置校验 "换手率窗口必须是正整数: <id>（got %r）"。
    """
    with pytest.raises(ValueError, match=r"窗口必须为正整数: 0"):
        TurnoverFactorBody(window=0)
    with pytest.raises(ValueError, match=r"窗口必须为正整数: -2"):
        TurnoverFactorBody(window=-2)
    with pytest.raises(ValueError, match=r"窗口必须为正整数: -0.5"):
        TurnoverFactorBody(window=-0.5)
    coerced = TurnoverFactorBody(window=2.9)  # int() 强制转换
    assert coerced.window == 2
    for bad, rendered in (("x", "'x'"), (0, "0"), (2.9, "2.9"), (True, "True")):
        with pytest.raises(
            ConfigError,
            match=r"换手率窗口必须是正整数: factor.turnover（got %s）" % rendered,
        ):
            make_graph(dsl=dsl_variant(BODY_ID, params={"window": bad}))


def test_long_run_second_source_60f(full_graph):
    """【factor.turnover｜60 帧长跑全量第二源｜合｜GR-STREAM】

    60 帧：28 对齐批 → 99 事件（600000.SH 移出成分后止于 15 条，其余
    各 28）；passed=59（28+29+2 帧次）；末事件 as_of=67.2；悬空流
    全量 queued/bodies=[]；状态与第二源镜像全等。
    """
    graph = full_graph
    graph.run(60)
    expected, mirror = _turnover_replay(graph)
    assert len(expected) == 99
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    per = {}
    for record in events:
        per.setdefault(record["subject"], []).append(record)
    assert {k: len(v) for k, v in per.items()} == {
        "000001.SZ": 28, "000858.SZ": 28, "600000.SH": 15, "600519.SH": 28,
    }
    assert per["600000.SH"][-1]["envelope"]["payload"]["as_of"] == 36.0
    assert events[-1]["envelope"]["payload"]["as_of"] == 67.2
    assert body.stats() == {
        "window": 5, "members": 3, "float_shares": 4,
        "events": 99, "missing": 0, "passed": 59,
    }
    assert not graph.engine.subscription_table.get("factor.turnover")
    for record in events:
        assert record["status"] == "queued"
        assert record["bodies"] == []


def test_determinism_replay(full_graph, make_graph):
    """【factor.turnover｜确定性复跑等价｜合｜GR-LIFECYCLE】

    同 DSL 同 seed 复跑 20 帧全状态摘要（StateStore.digest）一致
    （R-F01-071 快照复放等价；GR-LIFECYCLE 状态生命周期确定性）。
    """
    graph = full_graph
    graph.run(20)
    other = make_graph()
    other.run(20)
    assert replay_digest(make_graph, BUSINESS_DSL, 20) == other.digest()
    assert graph.digest() == other.digest()
