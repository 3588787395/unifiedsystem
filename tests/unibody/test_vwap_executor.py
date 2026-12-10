# -*- coding: utf-8 -*-
"""vwap_executor（VWAP 执行）统一体完整测试——B09 exec 域 8/10。

r_specific：R-F04-185（VWAP 拆分：按 volume_profile 窗口量分布加
    权分片；样本不足均权；末片补差；末片非正且 slices>2 时均分兜
    底）。profile 窗口截断 profile_window；零/负量意图跳过。旁路
    输出 exec.vwap_slice。

§1 真实配置：BUSINESS_DSL 节点 exec.vwap（type vwap_executor，
    params {profile_window 20, slices 6}；subscribe [order.intent,
    market.bar.clean]，produce [exec.vwap_slice]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：order.
    intent / market.bar.clean（15/多 消费者之一）→ exec.vwap →
    exec.vwap_slice（旁路，无消费者）。注入 bar 同时喂 vwap 与
    pov/drawdown 等——对 vwap 断言无影响（探针全绿）。
§3 功能面：DSL 实例与初态；零样本均权（650→[108,108,108,108,
    108,110]，权重 0.166667）；受控 bar 加权（[100..600]→[30,61,
    92,123,154,190]）；微体积兜底（qty7→[1,1,1,1,1,2]）；零/负量
    跳过；slices 3 变体（[5,1,4]）；profile_window 3 截断变体
    （[300.0,200.0,500.0]→[3,2,5]）；ctor 两参反例＋NaN＋工厂四
    反例；run26 后注入真实历史 profile 加权复核；40 帧自然流 5 片
    逐字（探针 1 锚定）；确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    VWAPExecutorBody L5840-5902 的窗口过滤/权重/补差/兜底逻辑）
    从注入序列独立复算；绝不 import 被测实现求期望；探针输出只
    做锚定校准。
"""

import pytest

from bodies.business import VWAPExecutorBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "exec.vwap"
NODE_TYPE = "vwap_executor"

INITIAL_STATE = {"profile_window": 20, "slices": 6, "volume_profile": {},
                 "sliced": 0, "children": 0, "events": 0, "passed": 0}

# 自然流 000001.SZ profile（40 帧，17 个 bar；探针 1 锚定）
NATURAL_PROFILE_000001 = [
    8764, 4356, 5440, 9607, 2589, 4480, 5266, 5752, 6632, 9556,
    7816, 4066, 1727, 7203, 2791, 4635, 8229,
]

# 自然流 5 片（3 意图，正片；探针 1 锚定）
NATURAL_SLICES = [
    {"id": "000001.SZ", "side": "buy", "qty": 1, "slice": 4, "slices": 6,
     "weight": 0.272647, "price": 82.132899, "as_of": 26.4},
    {"id": "000001.SZ", "side": "buy", "qty": 3, "slice": 6, "slices": 6,
     "weight": 0.127143, "price": 82.132899, "as_of": 26.4},
    {"id": "000858.SZ", "side": "buy", "qty": 1, "slice": 5, "slices": 6,
     "weight": 0.265232, "price": 94.773134, "as_of": 26.4},
    {"id": "000858.SZ", "side": "buy", "qty": 3, "slice": 6, "slices": 6,
     "weight": 0.080664, "price": 94.773134, "as_of": 26.4},
    {"id": "600000.SH", "side": "buy", "qty": 4, "slice": 6, "slices": 6,
     "weight": 0.053534, "price": 88.105347, "as_of": 26.4},
]


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _vwap_expected(volumes, qty, slices):
    """第二源：VWAP 拆分镜像（窗口过滤/权重/补差/兜底）。"""
    window = [float(v) for v in volumes if float(v) > 0.0]
    if len(window) >= slices:
        total_vol = sum(window[:slices])
        weights = [_r(v / total_vol) for v in window[:slices]]
    else:
        weights = [_r(1.0 / slices) for _ in range(slices)]
    weight_sum = sum(weights)
    if weight_sum <= 0.0:
        weights = [_r(1.0 / slices) for _ in range(slices)]
        weight_sum = 1.0
    pieces = [int(qty * w / weight_sum) for w in weights]
    pieces[-1] = qty - sum(pieces[:-1])
    if pieces[-1] <= 0 and slices > 2:
        pieces = [qty // slices] * slices
        pieces[-1] = qty - sum(pieces[:-1])
    out_weights = [_r(w / weight_sum) for w in weights]
    return out_weights, pieces


def _bar_payload(symbol, volume, price=10.0, index=0):
    return {"id": symbol, "open": price, "high": price, "low": price,
            "close": price, "volume": volume, "ts": 0.0, "index": index}


def _submit_intent(g, symbol, qty, price, ts=0.0):
    g.submit("order.intent", "Evt", "order.intent", symbol,
             {"id": symbol, "side": "buy", "qty": qty, "price": price,
              "close_all": False}, ts=ts)


def _submit_bar(g, symbol, volume, price=10.0, index=0, ts=0.0):
    g.submit("market.bar.clean", "Evt", "market.bar.clean", symbol,
             _bar_payload(symbol, volume, price=price, index=index), ts=ts)


def test_dsl_instance_and_wiring(full_graph):
    """【vwap_executor｜用例｜合｜R-F04-185】DSL 实例、初态与装配
    （params {profile_window 20, slices 6}；双订阅）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "VWAP 执行",
        "role": "operator",
        "subscribe": ["order.intent", "market.bar.clean"],
        "produce": ["exec.vwap_slice"],
        "params": {"profile_window": 20, "slices": 6},
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, VWAPExecutorBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.intent", "market.bar.clean"]
    assert body.produce == ["exec.vwap_slice"]
    assert body.state == dict(INITIAL_STATE)
    assert body.profile_window == 20
    assert body.slices == 6
    assert BODY_ID in full_graph.engine.subscription_table["order.intent"]
    assert BODY_ID in full_graph.engine.subscription_table["market.bar.clean"]
    assert full_graph.engine.subscription_table["exec.vwap_slice"] == []


def test_equal_weights_zero_sample(make_graph):
    """【vwap_executor｜用例｜正｜R-F04-185】零样本均权：650→[108,
    108,108,108,108,110]，权重 0.166667，载荷逐字（探针 S3 锚定）。"""
    g = make_graph()
    _submit_intent(g, "VW1", 650, 50.25)
    g.run(1)
    weights, pieces = _vwap_expected([], 650, 6)
    assert pieces == [108, 108, 108, 108, 108, 110]
    assert weights == [0.166667] * 6
    assert g.payloads("exec.vwap_slice") == [
        {"id": "VW1", "side": "buy", "qty": int(q), "slice": i + 1,
         "slices": 6, "weight": 0.166667, "price": 50.25, "as_of": 0.0}
        for i, q in enumerate(pieces)
    ]
    assert g.body(BODY_ID).state == {
        "profile_window": 20, "slices": 6, "volume_profile": {},
        "sliced": 1, "children": 6, "events": 1, "passed": 1,
    }
    assert g.pushed("exec.vwap_slice") == 6


def test_weighted_by_volume(make_graph):
    """【vwap_executor｜用例｜正｜R-F04-185】受控 bar 加权：量分布
    [100..600]→片 [30,61,92,123,154,190]（探针 S3 锚定）。"""
    g = make_graph()
    volumes = [100, 200, 300, 400, 500, 600]
    for i, v in enumerate(volumes):
        _submit_bar(g, "VW8", v, price=10.0 + i, index=i)
    g.run(1)
    assert g.body(BODY_ID).state["volume_profile"]["VW8"] == [100.0, 200.0, 300.0, 400.0, 500.0, 600.0]
    _submit_intent(g, "VW8", 650, 12.5, ts=1.2)
    g.run(1)
    profile = g.body(BODY_ID).state["volume_profile"]["VW8"]
    weights, pieces = _vwap_expected(profile, 650, 6)
    assert pieces == [30, 61, 92, 123, 154, 190]
    assert weights == [0.047619, 0.095238, 0.142857, 0.190476, 0.238095, 0.285714]
    assert g.payloads("exec.vwap_slice") == [
        {"id": "VW8", "side": "buy", "qty": int(q), "slice": i + 1,
         "slices": 6, "weight": weights[i], "price": 12.5, "as_of": 1.2}
        for i, q in enumerate(pieces)
    ]
    assert g.body(BODY_ID).state["passed"] == 2
    assert g.body(BODY_ID).state["children"] == 6


def test_fallback_tiny_volumes(make_graph):
    """【vwap_executor｜用例｜合｜R-F04-185】微体积兜底分支：qty7→
    [1,1,1,1,1,2]，权重 [1.0,0.0×5]（探针 S3 锚定）。"""
    g = make_graph()
    tiny = [100.0, 1e-06, 1e-06, 1e-06, 1e-06, 1e-06]
    for i, v in enumerate(tiny):
        _submit_bar(g, "VW9", v, price=5.0, index=i)
    g.run(1)
    _submit_intent(g, "VW9", 7, 3.0, ts=1.2)
    g.run(1)
    profile = g.body(BODY_ID).state["volume_profile"]["VW9"]
    weights, pieces = _vwap_expected(profile, 7, 6)
    assert pieces == [1, 1, 1, 1, 1, 2]
    assert weights == [1.0, 0.0, 0.0, 0.0, 0.0, 0.0]


def test_zero_and_negative_qty_skip(make_graph):
    """【vwap_executor｜用例｜反｜R-F04-185】零量/负量意图跳过：无
    片、无计数（探针 S3 锚定）。"""
    g = make_graph()
    _submit_intent(g, "VZ", 0, 5.0)
    _submit_intent(g, "VN", -5, 5.0)
    g.run(1)
    assert g.payloads("exec.vwap_slice") == []
    assert g.body(BODY_ID).state == {
        "profile_window": 20, "slices": 6, "volume_profile": {},
        "sliced": 0, "children": 0, "events": 0, "passed": 1,
    }


def test_slices_variant(make_graph):
    """【vwap_executor｜用例｜正｜R-F04-185】slices 3 变体：量分布
    [400,100,300,200]→[5,1,4]，权重 [0.5,0.125,0.375]（探针 S3 锚
    定）。"""
    g = make_graph(dsl_variant(BODY_ID, params={"slices": 3}))
    assert g.body(BODY_ID).slices == 3
    for i, v in enumerate([400, 100, 300, 200]):
        _submit_bar(g, "VS", v, price=8.0, index=i)
    g.run(1)
    _submit_intent(g, "VS", 10, 8.0, ts=1.2)
    g.run(1)
    profile = g.body(BODY_ID).state["volume_profile"]["VS"]
    weights, pieces = _vwap_expected(profile, 10, 3)
    assert pieces == [5, 1, 4]
    assert weights == [0.5, 0.125, 0.375]
    assert g.body(BODY_ID).state["slices"] == 3


def test_profile_window_cap_variant(make_graph):
    """【vwap_executor｜用例｜正｜R-F04-185】profile_window 3 截断变
    体：5 bar 留 [300.0,200.0,500.0]，片 [3,2,5]（探针 S3 锚定）。"""
    g = make_graph(dsl_variant(BODY_ID, params={"profile_window": 3, "slices": 3}))
    assert g.body(BODY_ID).profile_window == 3
    for i, v in enumerate([400, 100, 300, 200, 500]):
        _submit_bar(g, "VP", v, price=6.0, index=i)
    g.run(1)
    assert g.body(BODY_ID).state["volume_profile"]["VP"] == [300.0, 200.0, 500.0]
    _submit_intent(g, "VP", 10, 6.0, ts=1.2)
    g.run(1)
    weights, pieces = _vwap_expected([300.0, 200.0, 500.0], 10, 3)
    assert pieces == [3, 2, 5]
    assert weights == [0.3, 0.2, 0.5]


def test_ctor_validation():
    """【vwap_executor｜用例｜反｜R-F04-185】ctor 两参反例＋NaN（探
    针 S11 锚定）。"""
    with pytest.raises(ValueError, match="量分布窗口必须 >=1"):
        VWAPExecutorBody(profile_window=0)
    with pytest.raises(ValueError, match="分片数必须 >=2"):
        VWAPExecutorBody(slices=1)
    with pytest.raises(ValueError, match="cannot convert float NaN to integer"):
        VWAPExecutorBody(profile_window=float("nan"))


def test_factory_configerror(make_graph):
    """【vwap_executor｜用例｜反｜R-F04-185】工厂 ConfigError 四反例
    （探针 S11 锚定）。"""
    with pytest.raises(ConfigError,
                       match=r"分片数必须是整数: exec\.vwap（'six'）"):
        make_graph(dsl_variant(BODY_ID, params={"slices": "six"}))
    with pytest.raises(ConfigError,
                       match=r"量分布窗口必须是整数: exec\.vwap（2\.5）"):
        make_graph(dsl_variant(BODY_ID, params={"profile_window": 2.5}))
    with pytest.raises(ConfigError,
                       match="VWAP 执行 exec.vwap 配置非法: 分片数必须 >=2: 1"):
        make_graph(dsl_variant(BODY_ID, params={"slices": 1}))
    with pytest.raises(ConfigError,
                       match="VWAP 执行 exec.vwap 配置非法: 量分布窗口必须 >=1: 0"):
        make_graph(dsl_variant(BODY_ID, params={"profile_window": 0}))


def test_natural_profile_weighted(make_graph):
    """【vwap_executor｜用例｜合｜R-F04-185】run26 后注入：真实历史
    profile 加权拆分复核（第二源镜像计算，探针 S3 锚定）。"""
    g = make_graph()
    g.run(26)
    before = g.body(BODY_ID).state["sliced"]
    g.submit("order.intent", "Evt", "order.intent", "000001.SZ",
             {"id": "000001.SZ", "side": "buy", "qty": 650, "price": 82.0,
              "close_all": False}, ts=31.2)
    g.run(1)
    profile = g.body(BODY_ID).state["volume_profile"]["000001.SZ"]
    weights, pieces = _vwap_expected(profile, 650, 6)
    mine = [p for p in g.payloads("exec.vwap_slice")
            if p["id"] == "000001.SZ" and p.get("as_of") == 31.2]
    assert mine == [
        {"id": "000001.SZ", "side": "buy", "qty": int(q), "slice": i + 1,
         "slices": 6, "weight": weights[i], "price": 82.0, "as_of": 31.2}
        for i, q in enumerate(pieces)
    ]
    assert [m["qty"] for m in mine] == pieces
    assert g.body(BODY_ID).state["sliced"] == before + 1


def test_natural_flow_vwap(full_graph):
    """【vwap_executor｜用例｜合｜R-F04-185】40 帧自然流：profile 17
    bar、5 正片载荷逐字、计数 (3,5,3,18)（探针 1 锚定）。"""
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert (state["profile_window"], state["slices"]) == (20, 6)
    assert (state["sliced"], state["children"], state["events"],
            state["passed"]) == (3, 5, 3, 18)
    assert state["volume_profile"]["000001.SZ"] == NATURAL_PROFILE_000001
    slices = full_graph.payloads("exec.vwap_slice")
    assert len(slices) == 5
    for expected, payload in zip(NATURAL_SLICES, slices):
        assert payload == expected


def test_determinism_replay(full_graph, make_graph):
    """【vwap_executor｜用例｜合｜R-F04-185】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("exec.vwap_slice") == 5
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
