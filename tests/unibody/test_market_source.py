# -*- coding: utf-8 -*-
"""market_source（行情源）统一体完整测试——B01 data 域 7/9。

r_specific：R-F04-112（行情接入：合成/CSV/TDX 回放）、R-F06-268
（MarketData 插件通道 bar/tick/orderbook）。通用池 GR-DOMAIN-data 由
harness 级断言承载（真实装配/事件溯源/流统计/确定性复跑）。

§1 真实配置：BUSINESS_DSL 实例节点 data.market_source
    （params={"seed": 7, "channels": ["bar", "tick", "orderbook"]}；seed
    由 runner._clone_dsl 注入 build_system 的 seed 参数——工程事实，正例
    经 make_graph(seed=…)，
    反例经 config.graph.compile_graph 直装配）。
§2 全系统上下文：真实 98 体图全量运行，链路
    market.session → data.market_source → {market.bar,
    market.tick, order.book}（G7 三通道，tick/book 得生产者）→
    market.bar 走 {data.bar_router, clean.field_normalizer}。
§3 功能面：确定性合成 Bar（bar_payload 第二源）、tick/orderbook 通道、
    连接状态机 connecting→connected、CSV 回放与耗尽（loop_groups=False）、
    seed/channels 校验、长程确定性。
"""
import pytest

from bodies.business import MarketSourceBody, SYMBOLS, bar_payload, book_payload, tick_payload
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError, compile_graph
from conftest import dsl_variant, replay_digest

# 探针标定锚点（seed=7，会话 1，600000.SH）
ANCHOR_FIRST_BAR = (31.844786, 31.949191, 31.779848, 31.884173, 7108)
# 任务 10 重锚（G8：清洗观测流入快照器后实测；G7 时旧值
# d4532dee…、更旧 45b64105…见 A2 台账）
# 任务 11 重锚（R1）：pool.resident.delay1 环延迟体＋pool.delta.delay
# 流入图后实测；旧值 c368ea077c165f587a31d3f3383c844beefaa2294e3c17e50f9e455b39c6060d
ANCHOR_DIGEST_40F = "572fed4609fba10ea39f459fbd7281d556837991cba2a9676f0ea52001c3704e"


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "data.market_source":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 data.market_source 节点")


def test_dsl_instance_and_wiring(full_graph):
    """【market_source｜DSL 实例与装配｜正｜R-F04-112/R-F06-268】

    真实配置实例（G7 三通道）：params seed=7/channels=
    ["bar","tick","orderbook"]；订阅 market.session、产出 market.bar/
    market.tick/order.book 三流；初始状态 synthetic/connecting/零计数；
    tick/book 流已注册但默认图零消费者（订阅表空——E1 消除、L7 消除）。
    """
    node = _node()
    assert node["params"] == {
        "seed": 7, "channels": ["bar", "tick", "orderbook"],
    }
    assert node["subscribe"] == ["market.session"]
    assert node["produce"] == ["market.bar", "market.tick", "order.book"]
    graph = full_graph
    body = graph.body("data.market_source")
    assert isinstance(body, MarketSourceBody)
    assert body.state == {
        "seed": 7, "source": "synthetic", "index": 0, "bars": 0,
        "exhausted": False, "connection": "connecting", "ticks": 0, "books": 0,
    }
    assert "data.market_source" in graph.engine.subscription_table["market.session"]
    assert graph.engine.subscription_table["market.tick"] == []
    assert graph.engine.subscription_table["order.book"] == []
    stats = body.stats()
    assert stats["source"] == "synthetic"
    assert stats["channels"] == ["bar", "tick", "orderbook"]
    assert stats["label"] == "确定性合成行情（测试基线）"


def test_synthetic_bars_recompute(full_graph):
    """【market_source｜合成 Bar 确定性复算｜正｜R-F04-112】

    10 帧＝4 会话交付：每会话每标的一根（16 根）；逐根与 bar_payload
    第二源重算一致（OHLCV/index/id），ts＝会话拍；探针锚点核对首根；
    状态 bars=16/index=4/connected。
    """
    graph = full_graph
    graph.run(10)
    bars = graph.payloads("market.bar")
    assert len(bars) == 16
    assert graph.pushed("market.bar") == 16
    for position, bar in enumerate(bars):
        session_index = position // 4 + 1
        symbol = SYMBOLS[position % 4]
        expected = bar_payload(7, session_index, symbol)
        assert bar["id"] == symbol
        assert bar["open"] == expected["open"]
        assert bar["high"] == expected["high"]
        assert bar["low"] == expected["low"]
        assert bar["close"] == expected["close"]
        assert bar["volume"] == expected["volume"]
        assert bar["index"] == session_index
        assert bar["ts"] == pytest.approx(2.4 * session_index, abs=1e-9)
    anchor = bars[0]
    assert (anchor["open"], anchor["high"], anchor["low"], anchor["close"],
            anchor["volume"]) == ANCHOR_FIRST_BAR
    body = graph.body("data.market_source")
    assert body.state["bars"] == 16 and body.state["index"] == 4
    assert body.state["connection"] == "connected"
    assert body.state["source"] == "synthetic"


def test_channels_tick_orderbook(make_graph):
    """【market_source｜tick/orderbook 通道｜正｜R-F06-268/R-F04-112】

    DSL 变体仅改被聚焦节点（整图照跑）：channels 三通道且 node.produce
    同步声明三产出流（_apply_common 以节点 produce 覆盖统一体缺省）——
    bar 16 根、tick 32 笔（每 bar 两笔）、book 16 本（每 bar 一本五档）；
    逐笔/逐本与 tick_payload/book_payload 第二源一致；产出流 market.tick/
    order.book 已在 DSL 流表注册（引擎流校验通过即证）。
    """
    dsl = dsl_variant("data.market_source",
                      params={"channels": ["bar", "tick", "orderbook"]},
                      produce=["market.bar", "market.tick", "order.book"])
    graph = make_graph(dsl=dsl)
    graph.run(10)
    body = graph.body("data.market_source")
    assert body.state["bars"] == 16 and body.state["ticks"] == 32 and body.state["books"] == 16
    assert graph.pushed("market.bar") == 16
    assert graph.pushed("market.tick") == 32
    assert graph.pushed("order.book") == 16
    ticks = graph.payloads("market.tick")
    books = graph.payloads("order.book")
    assert len(ticks) == 32 and len(books) == 16
    for position, tick in enumerate(ticks):  # 每 bar 两笔（seq 0,1）
        session_index = position // 8 + 1
        symbol = SYMBOLS[(position // 2) % 4]
        seq = position % 2
        close = bar_payload(7, session_index, symbol)["close"]
        expected = tick_payload(7, session_index, symbol, seq, close)
        assert tick["id"] == symbol and tick["seq"] == seq
        assert tick["price"] == expected["price"]
        assert tick["volume"] == expected["volume"]
        assert tick["close"] == expected["close"]
        assert tick["index"] == session_index
        assert tick["ts"] == pytest.approx(2.4 * session_index, abs=1e-9)
    for position, book in enumerate(books):  # 每 bar 一本五档
        session_index = position // 4 + 1
        symbol = SYMBOLS[position % 4]
        close = bar_payload(7, session_index, symbol)["close"]
        expected = book_payload(7, session_index, symbol, close)
        assert book["id"] == symbol
        assert book["bids"] == expected["bids"]
        assert book["asks"] == expected["asks"]
        assert len(book["bids"]) == len(book["asks"]) == 5
    stats = body.stats()
    assert stats["channels"] == ["bar", "tick", "orderbook"]
    assert stats["ticks"] == 32 and stats["books"] == 16


def test_connection_lifecycle(full_graph):
    """【market_source｜连接状态机｜正｜R-F04-112】

    0 帧 connecting；1-2 帧（会话已产未投）仍 connecting——事件下帧投递
    的帧滞后边界；3 帧（会话 1 已投递）connected 且 bars=4。
    """
    graph = full_graph
    body = graph.body("data.market_source")
    assert body.state["connection"] == "connecting"
    graph.run(2)  # 会话 1 已产出，但下帧才投递给行情源
    assert body.state["connection"] == "connecting"
    assert body.state["bars"] == 0
    graph.run(1)
    assert body.state["connection"] == "connected"
    assert body.state["bars"] == 4


def test_seed_validation_rejected():
    """【market_source｜seed 非法｜反｜R-F04-112】

    工厂层：seed 非整数（"x"）直装配即拒（ConfigError，compile_graph
    路径——runner 注入层 _clone_dsl 会先行 int()，故反例走直装配）；
    注入层：build_system(seed="x") 亦在 _clone_dsl 处 ValueError 即拒。
    """
    dsl = dsl_variant("data.market_source", params={"seed": "x"})
    with pytest.raises(ConfigError, match="行情源 seed 必须是整数"):
        compile_graph(dsl)


def test_seed_injection_rejected(make_graph):
    """【market_source｜seed 注入非法｜反｜R-F04-112】

    runner 注入层：build_system(seed="x") 在 _clone_dsl int() 处即拒
    （ValueError），两层校验皆真实。
    """
    with pytest.raises(ValueError, match="invalid literal for int"):
        make_graph(seed="x")


@pytest.mark.parametrize("bad_channels,pattern", [
    ("bar", "行情源 channels 必须是非空字符串列表"),
    (["bar", "quux"], "行情通道必须是 bar/tick/orderbook 的非空子集"),
])
def test_channels_validation_rejected(make_graph, bad_channels, pattern):
    """【market_source｜channels 非法｜反｜R-F06-268】

    channels 非列表/未知名整图编译即拒（ConfigError，工厂 ValueError 转
    配置错）。空表不属非法：见 test_channels_empty_falls_back_to_default。
    """
    dsl = dsl_variant("data.market_source", params={"channels": bad_channels})
    with pytest.raises(ConfigError, match=pattern):
        make_graph(dsl=dsl)


def test_channels_empty_falls_back_to_default(make_graph):
    """【market_source｜channels 空表回退缺省｜正｜R-F06-268】

    工厂 `params.get("channels") or ["bar"]`：空表 falsy → 缺省 bar
    单通道（设计如此——空配置等价未配置，仅 bar 产出，tick 零事件）。
    """
    dsl = dsl_variant("data.market_source", params={"channels": []})
    graph = make_graph(dsl=dsl)
    graph.run(6)  # 2 会话已投递
    body = graph.body("data.market_source")
    assert body.stats()["channels"] == ["bar"]
    assert body.state["bars"] == 8
    assert graph.pushed("market.bar") == 8 and graph.pushed("market.tick") == 0


def test_csv_replay_and_exhaustion(make_graph, tmp_path):
    """【market_source｜CSV 回放与耗尽｜反（边界）｜R-F04-112】

    真实 CSV 文件回放（build_system csv_path 通道）：两日×两标的，
    loop_groups=False——会话 1/2 逐组回放（bar["index"] 被会话拍覆写，
    原 CSV index 列 10/20 只作分组），会话 3 起 index>组数：耗尽、
    连接 disconnected、索引钉在 2、不再产出；bars=4。
    """
    csv_file = tmp_path / "bars.csv"
    rows = [
        "index,symbol,open,high,low,close,volume,date",
        "10,600000.SH,10.0,11.0,9.5,10.5,1000,2024-01-02",
        "10,000001.SZ,20.0,21.0,19.5,20.5,2000,2024-01-02",
        "20,600000.SH,10.2,11.2,9.7,10.7,1100,2024-01-03",
        "20,000001.SZ,20.2,21.2,19.7,20.7,2100,2024-01-03",
    ]
    csv_file.write_text("\n".join(rows) + "\n", encoding="utf-8")
    dsl = dsl_variant("data.market_source", params={"loop_groups": False})
    graph = make_graph(dsl=dsl, csv_path=str(csv_file))
    graph.run(10)  # 会话 1-4 已投递
    body = graph.body("data.market_source")
    assert body.state["source"] == "csv"
    assert body.state["bars"] == 4 and body.state["index"] == 2
    assert body.state["exhausted"] is True
    assert body.state["connection"] == "disconnected"
    bars = graph.payloads("market.bar")
    assert len(bars) == 4
    assert graph.pushed("market.bar") == 4
    expected_groups = [
        [("600000.SH", 10.0, 11.0, 9.5, 10.5, 1000),
         ("000001.SZ", 20.0, 21.0, 19.5, 20.5, 2000)],
        [("600000.SH", 10.2, 11.2, 9.7, 10.7, 1100),
         ("000001.SZ", 20.2, 21.2, 19.7, 20.7, 2100)],
    ]
    for position, bar in enumerate(bars):
        session_index = position // 2 + 1
        symbol, open_, high, low, close, volume = expected_groups[session_index - 1][position % 2]
        assert bar["id"] == symbol
        assert bar["open"] == open_ and bar["high"] == high
        assert bar["low"] == low and bar["close"] == close
        assert bar["volume"] == volume
        assert bar["index"] == session_index  # 会话拍覆写 CSV index 列
        assert bar["ts"] == pytest.approx(2.4 * session_index, abs=1e-9)
    stats = body.stats()
    assert stats["source"] == "csv" and stats["days"] == 2
    assert stats["total_bars"] == 4 and stats["exhausted"] is True
    assert stats["connection"] == "disconnected"
    router = graph.body("data.bar_router")
    assert router.state["routed"] == 4


def test_seed_variant(make_graph):
    """【market_source｜seed 变体｜正｜R-F04-112】

    seed=8（make_graph 注入通道）：合成 Bar 与 seed=7 不同且逐根等于
    bar_payload(8,…) 第二源；确定性保持。
    """
    graph = make_graph(seed=8)
    graph.run(10)
    bars = graph.payloads("market.bar")
    assert len(bars) == 16
    for position, bar in enumerate(bars):
        session_index = position // 4 + 1
        symbol = SYMBOLS[position % 4]
        expected = bar_payload(8, session_index, symbol)
        assert bar["close"] == expected["close"]
        assert bar["volume"] == expected["volume"]
    assert bars[0]["close"] != bar_payload(7, 1, "600000.SH")["close"]


def test_downstream_propagation_and_determinism(full_graph, make_graph):
    """【market_source｜下游传播与长程确定性｜合｜R-F04-112】

    market.bar 事件真实投递 {data.bar_router, clean.field_normalizer}
    （trace bodies＝引擎订阅表）；路由器随流推进 routed=76；40 帧全状态
    摘要与探针标定锚点一致且复跑等价（R-F01-071）。
    """
    graph = make_graph()
    graph.run(40)
    bars = graph.trace_events(kind="market.bar")
    subscribers = set(graph.engine.subscription_table["market.bar"])
    assert subscribers == {"data.bar_router", "clean.field_normalizer"}
    for record in bars:
        assert set(record["bodies"]) == subscribers
        assert record["status"] == "processed"
    body = graph.body("data.market_source")
    assert body.state["bars"] == 76 and body.state["index"] == 19
    assert body.state["exhausted"] is False
    assert body.state["connection"] == "connected"
    router = graph.body("data.bar_router")
    assert router.state["routed"] == 76
    assert graph.digest() == ANCHOR_DIGEST_40F
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == graph.digest()
