# -*- coding: utf-8 -*-
"""twap_executor（TWAP 执行）统一体完整测试——B09 exec 域 7/10。

r_specific：R-F04-186（TWAP 拆分：qty÷time_slices 均分，余量前
    置补齐；每片带 ts_offset=i×interval）。基础量 650→[130]×5；余
    量 653→[131,131,131,130,130]；小量 3→[1,1,1,0,0] 只发正片；零/
    负量跳过。价格 _r(,6)。旁路输出 exec.twap_slice。

§1 真实配置：BUSINESS_DSL 节点 exec.twap（type twap_executor，
    params {time_slices 5, interval 1.2}；subscribe [order.intent]，
    produce [exec.twap_slice]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：order.
    intent（15 消费者之一）→ exec.twap → exec.twap_slice（旁路，
    无消费者）。TWAP 决策不驱动撮合链——路由与撮合在 order.
    routed 流上另行闭合；本体系单测拆片面本身。
§3 功能面：DSL 实例与初态；基础拆分＋载荷＋状态（探针 S4 锚定）；
    余量/小量变体；零/负量跳过（13 片终态）；time_slices 3 变体
    （[4,3,3]）；interval 2.5 变体（偏移 [0.0,2.5,5.0]）；sell 侧
    ＋价格精度（12.345679）；ctor 两参反例＋NaN＋工厂四反例；40
    帧自然流 12 片（探针 1 锚定）；确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    TWAPExecutorBody L6190-6252 的均分与偏移逻辑）从注入序列独立
    复算；绝不 import 被测实现求期望；探针输出只做锚定校准。
"""

import pytest

from bodies.business import TWAPExecutorBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "exec.twap"
NODE_TYPE = "twap_executor"

INITIAL_STATE = {"time_slices": 5, "interval": 1.2, "sliced": 0,
                 "children": 0, "events": 0, "passed": 0}

# 自然流：每意图 4 正片（量 4 ÷ 5 片），3 意图共 12 片（探针 1 锚定）
NATURAL_QTYS = [1, 1, 1, 1] * 3
NATURAL_OFFSETS = [0.0, 1.2, 2.4, 3.6] * 3


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _twap_expected(qty, n):
    """第二源：均分镜像（L6197-6203）——余量前置补齐。"""
    base, rem = qty // n, qty % n
    return [base + (1 if i < rem else 0) for i in range(n)]


def _submit_intent(g, symbol, qty, side="buy", price=11.0, ts=0.0):
    g.submit("order.intent", "Evt", "order.intent", symbol,
             {"id": symbol, "side": side, "qty": qty, "price": price}, ts=ts)


def test_dsl_instance_and_wiring(full_graph):
    """【twap_executor｜用例｜合｜R-F04-186】DSL 实例、初态与装配
    （params {time_slices 5, interval 1.2}）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "TWAP 执行",
        "role": "operator",
        "subscribe": ["order.intent"],
        "produce": ["exec.twap_slice"],
        "params": {"time_slices": 5, "interval": 1.2},
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, TWAPExecutorBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.intent"]
    assert body.produce == ["exec.twap_slice"]
    assert body.state == dict(INITIAL_STATE)
    assert body.time_slices == 5
    assert body.interval == 1.2
    assert BODY_ID in full_graph.engine.subscription_table["order.intent"]
    assert full_graph.engine.subscription_table["exec.twap_slice"] == []


def test_basic_split(make_graph):
    """【twap_executor｜用例｜正｜R-F04-186】基础拆分 650→[130]×5，
    偏移 0..4.8，载荷逐字（探针 S4 锚定）。"""
    g = make_graph()
    _submit_intent(g, "TQ", 650, price=11.0)
    g.run(1)
    pieces = _twap_expected(650, 5)
    assert pieces == [130, 130, 130, 130, 130]
    assert g.payloads("exec.twap_slice") == [
        {"id": "TQ", "side": "buy", "qty": int(q), "slice": i + 1,
         "slices": 5, "ts_offset": _r(i * 1.2), "price": 11.0, "as_of": 0.0}
        for i, q in enumerate(pieces)
    ]
    assert g.body(BODY_ID).state == {
        "time_slices": 5, "interval": 1.2, "sliced": 1, "children": 5,
        "events": 1, "passed": 1,
    }
    assert g.pushed("exec.twap_slice") == 5


def test_remainder_and_small_qty(make_graph):
    """【twap_executor｜用例｜合｜R-F04-186】余量 653→[131,131,131,
    130,130]；小量 3→正片 [1,1,1]（片号 1-3）（探针 S4 锚定）。"""
    g = make_graph()
    _submit_intent(g, "TQ", 650, ts=0.0)
    g.run(1)
    _submit_intent(g, "TR", 653, ts=1.2)
    g.run(1)
    assert _twap_expected(653, 5) == [131, 131, 131, 130, 130]
    assert [p["qty"] for p in g.payloads("exec.twap_slice")[-5:]] == [131, 131, 131, 130, 130]
    _submit_intent(g, "TS", 3, ts=2.4)
    g.run(1)
    small = g.payloads("exec.twap_slice")[-3:]
    assert _twap_expected(3, 5) == [1, 1, 1, 0, 0]
    assert [p["qty"] for p in small] == [1, 1, 1]
    assert [p["slice"] for p in small] == [1, 2, 3]
    assert small[0]["slices"] == 5


def test_zero_and_negative_qty_skip(make_graph):
    """【twap_executor｜用例｜反｜R-F04-186】零量/负量意图跳过：终态
    13 片、sliced 3、passed 4（探针 S4 锚定）。"""
    g = make_graph()
    _submit_intent(g, "TQ", 650, ts=0.0)
    g.run(1)
    _submit_intent(g, "TR", 653, ts=1.2)
    g.run(1)
    _submit_intent(g, "TS", 3, ts=2.4)
    g.run(1)
    _submit_intent(g, "TZ", 0, ts=3.6)
    _submit_intent(g, "TN", -2, ts=3.6)
    g.run(1)
    assert len(g.payloads("exec.twap_slice")) == 13
    assert g.body(BODY_ID).state == {
        "time_slices": 5, "interval": 1.2, "sliced": 3, "children": 13,
        "events": 3, "passed": 4,
    }


def test_time_slices_variant(make_graph):
    """【twap_executor｜用例｜正｜R-F04-186】time_slices 3 变体：10→
    [4,3,3]（探针 S4 锚定）。"""
    g = make_graph(dsl_variant(BODY_ID, params={"time_slices": 3}))
    assert g.body(BODY_ID).time_slices == 3
    _submit_intent(g, "TV", 10, price=4.0)
    g.run(1)
    assert _twap_expected(10, 3) == [4, 3, 3]
    assert [p["qty"] for p in g.payloads("exec.twap_slice")] == [4, 3, 3]
    assert g.body(BODY_ID).state == {
        "time_slices": 3, "interval": 1.2, "sliced": 1, "children": 3,
        "events": 1, "passed": 1,
    }


def test_interval_variant(make_graph):
    """【twap_executor｜用例｜正｜R-F04-186】interval 2.5 变体：偏移
    [0.0,2.5,5.0]，状态 interval 2.5（探针 S4 锚定）。"""
    g = make_graph(dsl_variant(BODY_ID, params={"time_slices": 3, "interval": 2.5}))
    _submit_intent(g, "TI", 9, price=4.0)
    g.run(1)
    assert [p["ts_offset"] for p in g.payloads("exec.twap_slice")] == [0.0, 2.5, 5.0]
    assert g.body(BODY_ID).state["interval"] == 2.5


def test_sell_side_and_price_rounding(make_graph):
    """【twap_executor｜用例｜合｜R-F04-186】sell 侧 5 片；价格
    _r(,6)：12.3456789→12.345679（探针 S4 锚定）。"""
    g = make_graph()
    _submit_intent(g, "TL", 5, side="sell", price=12.3456789)
    g.run(1)
    sells = g.payloads("exec.twap_slice")
    assert len(sells) == 5
    assert [p["side"] for p in sells] == ["sell"] * 5
    assert sells[0]["price"] == 12.345679


def test_ctor_validation():
    """【twap_executor｜用例｜反｜R-F04-186】ctor 两参反例＋NaN（探
    针 S11 锚定）。"""
    with pytest.raises(ValueError, match="时间分片数必须 >=2"):
        TWAPExecutorBody(time_slices=1)
    with pytest.raises(ValueError, match="时间间隔必须为正"):
        TWAPExecutorBody(interval=0.0)
    with pytest.raises(ValueError, match="时间间隔必须为正"):
        TWAPExecutorBody(interval=float("nan"))


def test_factory_configerror(make_graph):
    """【twap_executor｜用例｜反｜R-F04-186】工厂 ConfigError 四反例
    （探针 S11 锚定）。"""
    with pytest.raises(ConfigError,
                       match=r"时间分片数必须是整数: exec\.twap（'x'）"):
        make_graph(dsl_variant(BODY_ID, params={"time_slices": "x"}))
    with pytest.raises(ConfigError,
                       match=r"时间间隔必须是数值: exec\.twap（'y'）"):
        make_graph(dsl_variant(BODY_ID, params={"interval": "y"}))
    with pytest.raises(ConfigError,
                       match="TWAP 执行 exec.twap 配置非法: 时间分片数必须 >=2: 1"):
        make_graph(dsl_variant(BODY_ID, params={"time_slices": 1}))
    with pytest.raises(ConfigError,
                       match="TWAP 执行 exec.twap 配置非法: 时间间隔必须为正: 0.0"):
        make_graph(dsl_variant(BODY_ID, params={"interval": 0}))


def test_natural_flow_twap(full_graph):
    """【twap_executor｜用例｜合｜R-F04-186】40 帧自然流：3 意图 12
    正片，量与偏移逐字（探针 1 锚定）。"""
    full_graph.run(40)
    assert full_graph.body(BODY_ID).state == {
        "time_slices": 5, "interval": 1.2, "sliced": 3, "children": 12,
        "events": 3, "passed": 1,
    }
    slices = full_graph.payloads("exec.twap_slice")
    assert len(slices) == 12
    assert [p["qty"] for p in slices] == NATURAL_QTYS
    assert [p["ts_offset"] for p in slices] == NATURAL_OFFSETS
    symbols = ["000001.SZ", "000858.SZ", "600000.SH"]
    for i, symbol in enumerate(symbols):
        group = slices[i * 4:(i + 1) * 4]
        assert [p["id"] for p in group] == [symbol] * 4
        assert [p["slice"] for p in group] == [1, 2, 3, 4]


def test_determinism_replay(full_graph, make_graph):
    """【twap_executor｜用例｜合｜R-F04-186】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("exec.twap_slice") == 12
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
