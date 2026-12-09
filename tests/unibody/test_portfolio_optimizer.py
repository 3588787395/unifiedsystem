# -*- coding: utf-8 -*-
"""组合优化（PortfolioOptimizerBody）统一体完整测试——B06 portfolio 域。

r_specific（R-F04-154）：「F-PORT-2 组合优化 PortfolioOptimizer 输入：
    目标权重、协方差 输出：优化后权重 本层 state：优化方法、协方差
    矩阵、优化器参数 用途：对初始权重做二次优化，考虑相关性后更
    稳健。等权是起点，优化是升级。」

§1 真实配置：BUSINESS_DSL 节点 portfolio.optimizer（type=
    portfolio_optimizer，label=组合优化，role=operator，subscribe=
    ["market.bar.clean"]，produce=["portfolio.optimized"]，params=
    {"method":"risk_parity","optimize_period":20,"optimize_window":30}）；
    工厂 _factory_portfolio_optimizer（config/graph.py L2572：int() 强转
    周期/窗口（TypeError/ValueError → ConfigError「组合优化周期必须是
    整数: %s」），period<1 → 「组合优化 optimize_period 必须为正整数:
    %s」，window<2 → 「组合优化 optimize_window 至少为 2: %s」，构造器
    ValueError → 「组合优化 %s 配置非法: %s」）构造
    PortfolioOptimizerBody（bodies/business.py L8114：method 必须
    risk_parity/min_variance/equal_weight，period=max(1,int)、window=
    max(2,int)，state 七键，仅订 market.bar.clean，产
    portfolio.optimized——advisory，默认链无下游消费者）。

§2 全系统上下文：引擎每流每迭代调体一次，产出下一迭代投递
    （engine/core.py _deliver L265-296）；本体的输入序=按（投递迭代,
    seq）回放交付的 market.bar.clean 记录（单流）。26 帧自然波 40 根
    干净 bar 交付（10 批×4 标的），period=20 → bars 20/40 两轮优化，
    各产一件 portfolio.optimized（投递迭代 16/26，数据 ts
    13.199999999999998/25.199999999999992）；60 帧 108 根 → 5 轮
    （bars 20/40/60/80/100）。优化核 formulas.family_d：LW2004 协方差
    收缩（cov_shrinkage）→ risk_parity（Spinu 迭代，status
    converged/max_iter）或 min_variance（w=Σ⁻¹1/(1'Σ⁻¹1)，status
    ok/singular）；equal_weight 走捷径 1/n 不进数值核。

§3 功能面：bar 支路（close<=0/异常跳过、bars 计数、last>0 才计
    returns、窗口 30 截断）；周期触发 bars%period==0（runs 先自增、
    last_status 必写）；<2 标的足够历史 → insufficient_history 不产
    事件保旧权重；equal_weight/risk_parity/min_variance 三方法分派；
    变体（period 5：8 轮 7 事件，每件 symbols [2,4,4,4,4,4,4]）；
    配置反例（非法 method/非整数周期/period<1/window<2）；静默强转
    （"5"→5 行为等价、20.7→20 截断、method 空串回退 risk_parity）；
    复跑等价。

第二源纪律：期望值由独立第二源重算——按引擎真实投递序回放交付本体
    的 market.bar.clean 记录，独立重实现 bar 支路＋三方法优化分派
    （数值核共享 formulas.family_d），逐字段对照真实
    portfolio.optimized 载荷与 state 终值；自然事件载荷另以探针校准
    常数（task4/b06_probe5_digest.txt、b06_probe8_out.json，seed=7）
    断言。
"""

import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest
from formulas import family_d

BODY_ID = "portfolio.optimizer"

# 26 帧自然波两件事件载荷（探针校准，b06_probe5_digest.txt）
_NATURAL26_EVENTS = [
    {
        "method": "risk_parity",
        "status": "converged",
        "symbols": 4,
        "ts": 13.199999999999998,
        "weights": {
            "000001.SZ": 0.283298,
            "000858.SZ": 0.173693,
            "600000.SH": 0.266086,
            "600519.SH": 0.276923,
        },
    },
    {
        "method": "risk_parity",
        "status": "converged",
        "symbols": 4,
        "ts": 25.199999999999992,
        "weights": {
            "000001.SZ": 0.25,
            "000858.SZ": 0.25,
            "600000.SH": 0.25,
            "600519.SH": 0.25,
        },
    },
]

# 60 帧自然波 5 件事件 ts 序列（探针校准，b06_probe8_out.json）
_NATURAL60_TS = [
    13.199999999999998,
    25.199999999999992,
    36.0,
    48.00000000000003,
    60.00000000000006,
]


# ---- 助手 ----

def _node(node_id=BODY_ID, dsl=None):
    for item in (dsl or BUSINESS_DSL).get("bodies") or []:
        if item.get("id") == node_id:
            return item
    raise AssertionError("默认图缺少 %s 节点" % node_id)


def _r(value, digits=6):
    return round(float(value), digits)


def _delivered(graph):
    """真实交付给本体的 market.bar.clean 记录，按（投递迭代, seq）。"""
    records = [
        record for record in graph.trace_events(
            kind="market.bar.clean", status="processed")
        if BODY_ID in (record.get("bodies") or [])
    ]
    records.sort(key=lambda item: (
        int(item.get("iteration") or 0), int(item.get("seq") or 0)))
    return records


def _dispatch(returns, method):
    """第二源优化分派：镜像 _optimize（bodies/business.py L8153-8184）。"""
    symbols = sorted(
        symbol for symbol, series in returns.items() if len(series) >= 2
    )
    if len(symbols) < 2:
        return {}, "insufficient_history"
    if method == "equal_weight":
        return (
            {symbol: _r(1.0 / len(symbols)) for symbol in symbols},
            "equal_weight",
        )
    width = min(len(returns[symbol]) for symbol in symbols)
    columns = [
        [returns[symbol][len(returns[symbol]) - width + index]
         for index in range(width)]
        for symbol in symbols
    ]
    rows = [list(row) for row in zip(*columns)]
    try:
        cov = family_d.cov_shrinkage(rows)["cov"]
        if method == "min_variance":
            result = family_d.min_variance(cov)
        else:
            result = family_d.risk_parity(cov)
    except ValueError:
        return {}, "optimizer_error"
    weights = {
        symbol: _r(float(item))
        for symbol, item in zip(symbols, result["weights"])
    }
    return weights, str(result["status"])


def _replay(records, method="risk_parity", period=20, window=30):
    """第二源独立重放：按投递序重实现 PortfolioOptimizerBody 语义。"""
    prev, returns = {}, {}
    bars = runs = 0
    last_status = ""
    last_weights = {}
    events = []
    for record in records:
        envelope = record["envelope"]
        payload = envelope["payload"] or {}
        symbol = str(payload.get("id") or envelope.get("subject"))
        try:
            close = float(payload.get("close", 0.0) or 0.0)
        except (TypeError, ValueError):
            continue
        if close <= 0.0:
            continue
        price = _r(close)
        last = float(prev.get(symbol) or 0.0)
        prev[symbol] = price
        bars += 1
        if last > 0.0:
            series = list(returns.get(symbol) or [])
            series.append((price - last) / last)
            if len(series) > window:
                series = series[-window:]
            returns[symbol] = series
        if bars % period != 0:
            continue
        runs += 1
        weights, status = _dispatch(returns, method)
        last_status = status
        if not weights:
            continue
        last_weights = weights
        events.append({
            "method": method,
            "weights": weights,
            "status": status,
            "symbols": len(weights),
            "ts": float(envelope["ts"]),
        })
    return {
        "events": events,
        "bars": bars,
        "prev": prev,
        "returns": returns,
        "runs": runs,
        "last_status": last_status,
        "last_weights": last_weights,
    }


def _actual_events(graph):
    return [dict(record["envelope"]["payload"])
            for record in graph.events_of_body(
                BODY_ID, "portfolio.optimized")]


# ---- 一、结构与接线 ----

def test_wiring(make_graph):
    """【portfolio.optimizer｜DSL 实例与接线｜合｜R-F04-154】

    真实 DSL 节点参数、统一体属性、初始 state、订阅表与初始 stats
    必须逐字一致；优化方法三元组在构造器校验。
    """
    node = _node()
    assert node["type"] == "portfolio_optimizer"
    assert node["label"] == "组合优化"
    assert node["role"] == "operator"
    assert node["subscribe"] == ["market.bar.clean"]
    assert node["produce"] == ["portfolio.optimized"]
    assert node["params"] == {
        "method": "risk_parity", "optimize_period": 20,
        "optimize_window": 30,
    }

    graph = make_graph()
    body = graph.body(BODY_ID)
    assert body.id == BODY_ID
    assert body.method == "risk_parity"
    assert body.optimize_period == 20
    assert body.optimize_window == 30
    assert body.subscribe == ["market.bar.clean"]
    assert body.produce == ["portfolio.optimized"]
    assert body.out_kinds == ["portfolio.optimized"]
    assert body.state == {
        "method": "risk_parity",
        "bars": 0,
        "prev": {},
        "returns": {},
        "runs": 0,
        "last_status": "",
        "last_weights": {},
    }

    engine = graph.engine
    assert engine.body_table[BODY_ID] is body
    assert "portfolio.optimizer" in engine.subscription_table[
        "market.bar.clean"]

    assert body.stats() == {
        "method": "risk_parity",
        "bars": 0,
        "runs": 0,
        "last_status": "",
        "symbols": 0,
    }


# ---- 二、自然波第二源重放 ----

def test_natural_events_second_source_26f(make_graph):
    """【portfolio.optimizer｜用例｜正｜R-F04-154】

    26 帧自然波：40 根干净 bar 交付 → period=20 两轮优化。独立第二源
    回放重算两件 portfolio.optimized 载荷，与真实事件逐字段一致，并
    与探针校准常数（LW 收缩＋Spinu 风险平价 bars20：{0.283298,
    0.173693, 0.266086, 0.276923}；bars40：4×0.25）吻合；投递迭代
    {16, 26}；state runs=2、last_status=converged。
    """
    graph = make_graph()
    graph.run(26)
    records = _delivered(graph)
    assert len(records) == 40

    replay = _replay(records)
    actual = _actual_events(graph)
    assert actual == replay["events"] == _NATURAL26_EVENTS
    assert len(actual) == 2

    iters = {
        int(record["iteration"])
        for record in graph.events_of_body(BODY_ID, "portfolio.optimized")
    }
    assert iters == {16, 26}

    state = graph.body(BODY_ID).state
    assert state["bars"] == replay["bars"] == 40
    assert state["runs"] == replay["runs"] == 2
    assert state["last_status"] == replay["last_status"] == "converged"
    assert state["last_weights"] == replay["last_weights"] == {
        "000001.SZ": 0.25, "000858.SZ": 0.25,
        "600000.SH": 0.25, "600519.SH": 0.25,
    }
    assert state["method"] == "risk_parity"
    assert graph.body(BODY_ID).stats() == {
        "method": "risk_parity",
        "bars": 40,
        "runs": 2,
        "last_status": "converged",
        "symbols": 4,
    }


def test_natural_events_60f(make_graph):
    """【portfolio.optimizer｜用例｜正｜R-F04-154】

    60 帧自然波：108 根干净 bar → 5 轮优化 5 件事件（bars 20/40/60/
    80/100），ts 序列与探针校准一致（13.2/25.2/36.0/48.0/60.0 附近
    浮点值），件件与第二源回放逐字段相等；state runs=5。
    """
    graph = make_graph()
    graph.run(60)
    records = _delivered(graph)
    assert len(records) == 108

    replay = _replay(records)
    actual = _actual_events(graph)
    assert actual == replay["events"]
    assert len(actual) == 5
    assert [event["ts"] for event in actual] == _NATURAL60_TS
    assert all(event["status"] == "converged" for event in actual)
    assert all(event["symbols"] == 4 for event in actual)

    state = graph.body(BODY_ID).state
    assert state["runs"] == replay["runs"] == 5
    assert state["bars"] == replay["bars"] == 108
    assert state["last_status"] == "converged"


# ---- 三、方法变体（真实 DSL 改配）----

def test_equal_weight_variant(make_graph):
    """【portfolio.optimizer｜用例｜正｜R-F04-154】

    method=equal_weight 变体：equal_weight 捷径不进数值核，两件事件
    status=equal_weight、权重 4×0.25（1/4）、payload.method=
    equal_weight；与第二源回放逐字段一致。
    """
    dsl = dsl_variant(BODY_ID, params={"method": "equal_weight"})
    graph = make_graph(dsl=dsl)
    graph.run(26)
    records = _delivered(graph)
    replay = _replay(records, method="equal_weight")
    actual = _actual_events(graph)

    assert actual == replay["events"]
    assert len(actual) == 2
    assert all(event["method"] == "equal_weight" for event in actual)
    assert all(event["status"] == "equal_weight" for event in actual)
    assert all(event["symbols"] == 4 for event in actual)
    assert all(set(event["weights"].values()) == {0.25} for event in actual)

    state = graph.body(BODY_ID).state
    assert state["last_status"] == "equal_weight"
    assert state["method"] == "equal_weight"


def test_min_variance_variant(make_graph):
    """【portfolio.optimizer｜用例｜正｜R-F04-154】

    method=min_variance 变体：w=Σ⁻¹1/(1'Σ⁻¹1)（family_d.min_variance
    高斯-约当），两件事件 status=ok；bars20 权重为探针校准值
    {0.279708, 0.110997, 0.289108, 0.320186}，bars40 为 4×0.25；
    与第二源回放逐字段一致。
    """
    dsl = dsl_variant(BODY_ID, params={"method": "min_variance"})
    graph = make_graph(dsl=dsl)
    graph.run(26)
    records = _delivered(graph)
    replay = _replay(records, method="min_variance")
    actual = _actual_events(graph)

    assert actual == replay["events"]
    assert len(actual) == 2
    assert all(event["method"] == "min_variance" for event in actual)
    assert all(event["status"] == "ok" for event in actual)
    assert actual[0]["weights"] == {
        "000001.SZ": 0.279708,
        "000858.SZ": 0.110997,
        "600000.SH": 0.289108,
        "600519.SH": 0.320186,
    }
    assert actual[1]["weights"] == {
        "000001.SZ": 0.25, "000858.SZ": 0.25,
        "600000.SH": 0.25, "600519.SH": 0.25,
    }
    assert graph.body(BODY_ID).state["last_status"] == "ok"


def test_optimize_period_variant(make_graph):
    """【portfolio.optimizer｜用例｜正｜R-F04-154】

    optimize_period=5 变体：bars 5/10/…/40 共 8 轮；bars 5 时仅 1 标的
    有足够历史 → insufficient_history 不产事件，余 7 件事件每件
    symbols [2,4,4,4,4,4,4]，全部与第二源回放一致；state runs=8。
    """
    dsl = dsl_variant(BODY_ID, params={"optimize_period": 5})
    graph = make_graph(dsl=dsl)
    graph.run(26)
    records = _delivered(graph)
    replay = _replay(records, period=5)
    actual = _actual_events(graph)

    assert actual == replay["events"]
    assert len(actual) == 7
    assert [event["symbols"] for event in actual] == [2, 4, 4, 4, 4, 4, 4]

    state = graph.body(BODY_ID).state
    assert state["runs"] == replay["runs"] == 8
    assert state["bars"] == 40
    assert state["last_status"] == "converged"


# ---- 四、注入反例 ----

def test_insufficient_history_no_event(make_graph):
    """【portfolio.optimizer｜用例｜反｜R-F04-154】

    历史不足降级：period=5 变体注入 666666.SZ 五根 bar（10→14），
    bars=5 触发第 1 轮，但仅 1 标的有 4 条 returns → <2 标的 →
    insufficient_history：runs=1、last_status 写入、last_weights
    保持空、零事件产出；第二源回放一致。
    """
    dsl = dsl_variant(BODY_ID, params={"optimize_period": 5})
    graph = make_graph(dsl=dsl)
    for close in (10.0, 11.0, 12.0, 13.0, 14.0):
        graph.submit("market.bar.clean", "Evt", "market.bar.clean",
                     "666666.SZ", {"id": "666666.SZ", "close": close})
    graph.run(2)

    assert _actual_events(graph) == []

    records = _delivered(graph)
    replay = _replay(records, period=5)
    assert replay["events"] == []
    assert replay["runs"] == 1
    assert replay["last_status"] == "insufficient_history"

    state = graph.body(BODY_ID).state
    assert state["bars"] == replay["bars"] == 5
    assert state["runs"] == 1
    assert state["last_status"] == "insufficient_history"
    assert state["last_weights"] == {}
    assert graph.body(BODY_ID).stats() == {
        "method": "risk_parity",
        "bars": 5,
        "runs": 1,
        "last_status": "insufficient_history",
        "symbols": 0,
    }


# ---- 五、配置反例（真实工厂路径）----

def test_config_bad_method(make_graph):
    """【portfolio.optimizer｜配置反例｜反｜R-F04-154】

    非法 method → 构造器 ValueError 被工厂包装为 ConfigError
    「组合优化 portfolio.optimizer 配置非法: 优化方法必须是
    risk_parity/min_variance/equal_weight: 'bogus'」
    （config/graph.py L2592-2593）。
    """
    dsl = dsl_variant(BODY_ID, params={"method": "bogus"})
    with pytest.raises(
        ConfigError,
        match="组合优化 portfolio.optimizer 配置非法: "
              "优化方法必须是 risk_parity/min_variance/equal_weight: "
              "'bogus'",
    ):
        make_graph(dsl=dsl)


@pytest.mark.parametrize("bad_period", ["x", None, [20]],
                         ids=["period=str", "period=None", "period=list"])
def test_config_period_not_integer(make_graph, bad_period):
    """【portfolio.optimizer｜配置反例｜反｜R-F04-154】

    optimize_period 非整数（字符串/None/list）→ int() 失败 →
    ConfigError「组合优化周期必须是整数: portfolio.optimizer」
    （config/graph.py L2576-2579）。
    """
    dsl = dsl_variant(BODY_ID, params={"optimize_period": bad_period})
    with pytest.raises(
        ConfigError,
        match="组合优化周期必须是整数: portfolio.optimizer",
    ):
        make_graph(dsl=dsl)


@pytest.mark.parametrize("bad_period", [0, -3],
                         ids=["period=0", "period=-3"])
def test_config_period_not_positive(make_graph, bad_period):
    """【portfolio.optimizer｜配置反例｜反｜R-F04-154】

    optimize_period<1 → ConfigError「组合优化 optimize_period 必须
    为正整数: portfolio.optimizer」（config/graph.py L2580-2581）。
    """
    dsl = dsl_variant(BODY_ID, params={"optimize_period": bad_period})
    with pytest.raises(
        ConfigError,
        match="组合优化 optimize_period 必须为正整数: "
              "portfolio.optimizer",
    ):
        make_graph(dsl=dsl)


@pytest.mark.parametrize("bad_window", [1, 0],
                         ids=["window=1", "window=0"])
def test_config_window_too_small(make_graph, bad_window):
    """【portfolio.optimizer｜配置反例｜反｜R-F04-154】

    optimize_window<2 → ConfigError「组合优化 optimize_window 至少
    为 2: portfolio.optimizer」（config/graph.py L2582-2583）。
    """
    dsl = dsl_variant(BODY_ID, params={"optimize_window": bad_window})
    with pytest.raises(
        ConfigError,
        match="组合优化 optimize_window 至少为 2: portfolio.optimizer",
    ):
        make_graph(dsl=dsl)


# ---- 六、静默强转记录（合例）----

def test_config_silent_coercions(make_graph):
    """【portfolio.optimizer｜用例｜合｜R-F04-154】

    静默强转记录：optimize_period="5"（数值字符串）经工厂 int()
    静默转 5 且行为与整型 5 完全等价（26 帧 8 轮 7 事件，第二源
    回放一致）；20.7 截断为 20；window 20.9 截断为 20；method
    空串经 `str(params.get("method") or "risk_parity")` 回退
    risk_parity。记录这些边界，不误报为反例。
    """
    dsl = dsl_variant(BODY_ID, params={"optimize_period": "5"})
    assert _node(dsl=dsl)["params"]["optimize_period"] == "5"
    graph = make_graph(dsl=dsl)
    body = graph.body(BODY_ID)
    assert body.optimize_period == 5

    graph.run(26)
    records = _delivered(graph)
    replay = _replay(records, period=5)
    actual = _actual_events(graph)
    assert actual == replay["events"]
    assert len(actual) == 7
    assert body.state["runs"] == 8

    frac = make_graph(dsl=dsl_variant(
        BODY_ID, params={"optimize_period": 20.7}))
    assert frac.body(BODY_ID).optimize_period == 20

    frac_window = make_graph(dsl=dsl_variant(
        BODY_ID, params={"optimize_window": 20.9}))
    assert frac_window.body(BODY_ID).optimize_window == 20

    empty = make_graph(dsl=dsl_variant(BODY_ID, params={"method": ""}))
    assert empty.body(BODY_ID).method == "risk_parity"


# ---- 七、复跑等价 ----

def test_determinism_replay(make_graph):
    """【portfolio.optimizer｜复跑等价｜合｜R-F04-154】

    同一 DSL 从零复跑 26 帧，全状态摘要必须与首跑一致。
    """
    graph = make_graph()
    graph.run(26)
    assert replay_digest(make_graph, BUSINESS_DSL, 26) == graph.digest()
