# -*- coding: utf-8 -*-
"""多策略资金分配（StrategyAllocatorBody）统一体完整测试——B06。

r_specific（R-F04-158）：「F-PORT-6 多策略资金分配
    StrategyAllocator 输入：多个子策略信号 输出：各策略资金比例
    本层 state：各策略历史表现（分数） 用途：资金在多策略间分配，
    表现好多分，表现差少分。」

§1 真实配置：BUSINESS_DSL 节点 portfolio.strategy_allocator（type=
    strategy_allocator，label=多策略资金分配，role=operator，
    subscribe=["signal.resolved","signal.decayed"]，produce=
    ["portfolio.strategy_alloc"]，params={"method":"risk_parity",
    "window":12,"warmup":3}，config/business_graph.py L1376-1384）；
    工厂 _factory_strategy_allocator（config/graph.py L1739：method
    非字符串 → ConfigError「分配方法必须是字符串: %s（%r）」，window/
    warmup 非 int（bool 亦拒）→ 「历史窗口必须是整数: %s（%r）」/
    「预热样本数必须是整数: %s（%r）」，构造器 ValueError → 「多策略
    资金分配 %s 配置非法: %s」）构造 StrategyAllocatorBody（bodies/
    business.py L4174：方法 risk_parity/momentum，window>0、warmup>0，
    state 七键，产 portfolio.strategy_alloc——advisory，默认链无下游
    消费者）。

§2 全系统上下文：引擎每流每迭代调体一次，产出下一迭代投递
    （engine/core.py _deliver L265-296）。该体是 signal.resolved
    （流 30）与 signal.decayed（流 31）在默认图中的唯一订阅者
    （注入只到达本体），输入序=按（投递迭代, 流序, seq）回放两流
    交付记录；passed=体被调批次数=（迭代×流）非空批组数，events=
    处理的信号事件数——批量注入时两者分离（探针实证 6 事件 2 批）。
    26 帧自然波 43 件 strategy_alloc（28 resolved＋15 decayed 交付，
    双源 → 末件 {decayed 0.368688, resolved 0.631312}）；
    60 帧 187 件（107 resolved＋80 decayed）→ 末件
    {decayed 0.667849, resolved 0.332151}（G8 步 5/6 落地后
    resolver/decay 全量交付）。

§3 功能面：_score（resolved 取 score；decayed 取强度×方向，buy=+/
    sell=−/exit=0；异常回 0.0）；_allocate（无源空；任一源样本
    <warmup 均分；momentum 按正均值归一、全负均分；risk_parity 按
    总体标准差倒数归一，零方差源支配）；一事件一 alloc（含 samples/
    as_of）；变体（momentum 正/负/全负、warmup 均分、零方差支配）；
    配置反例（非法 method 名/非字符串 method/非整数 window/warmup/
    window≤0/warmup≤0）；缺省合例（params 整体置空 → 工厂默认
    risk_parity/12/3）；复跑等价。

第二源纪律：期望值由独立第二源重算——按引擎真实投递序回放交付本体
    的两流记录，独立重实现 _score/_allocate/_run 语义（纯 Python
    算术，无公式库依赖），逐字段对照真实 portfolio.strategy_alloc
    载荷与 state 终值；自然事件载荷另以探针校准常数
    （task4/b06_probe5_digest.txt、b06_probe9_out.json，seed=7）断言。
"""

import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "portfolio.strategy_allocator"

_STREAM_ORDER = {"signal.resolved": 0, "signal.decayed": 1}

# 26 帧自然波：43 件（首件 as_of 2.4、单源 resolved；末件 as_of 22.8、双源）
_NATURAL26_FIRST = {
    "id": "signal.resolved",
    "allocations": {"signal.resolved": 1.0},
    "method": "risk_parity",
    "samples": {"signal.resolved": 1},
    "as_of": 2.4,
}
_NATURAL26_LAST = {
    "id": "signal.decayed",
    "allocations": {"signal.decayed": 0.368688, "signal.resolved": 0.631312},
    "method": "risk_parity",
    "samples": {"signal.decayed": 12, "signal.resolved": 12},
    "as_of": 22.8,
}
_NATURAL26_HISTORY = {
    "signal.resolved": [0.0, 0.0, 0.0, 0.0, 1.0, 0.0,
                        0.0, 0.0, 1.0, 0.0, 0.0, 0.0],
    "signal.decayed": [0.659754, 0.558644, -0.659754, 0.473029,
                       -0.558644, -1.0, -0.659754, 0.400535,
                       -0.473029, 1.0, -0.558644, -0.400535],
}

# 60 帧自然波：187 件、双源（探针校准）
_NATURAL60_HISTORY = {
    "signal.decayed": [0.514057, -1.0, 1.0, -1.0,
                       -0.716978, 0.716978, 0.846745, -0.846745,
                       0.368567, 0.514057, 0.716978, -0.607097],
    "signal.resolved": [-2.0, 0.0, 2.0, 0.0, -3.0, 0.0,
                        -2.0, 1.0, 0.0, -3.0, 0.0, -2.0],
}
_NATURAL60_ALLOCATIONS = {
    "signal.decayed": 0.667849,
    "signal.resolved": 0.332151,
}


# ---- 助手 ----

def _node(node_id=BODY_ID, dsl=None):
    for item in (dsl or BUSINESS_DSL).get("bodies") or []:
        if item.get("id") == node_id:
            return item
    raise AssertionError("默认图缺少 %s 节点" % node_id)


def _r(value, digits=6):
    return round(float(value), digits)


def _delivered(graph):
    """真实交付给本体的两流记录，按（投递迭代, 流序, seq）。"""
    records = []
    for stream in ("signal.resolved", "signal.decayed"):
        records.extend(
            record for record in graph.trace_events(
                kind=stream, status="processed")
            if BODY_ID in (record.get("bodies") or [])
        )
    records.sort(key=lambda item: (
        int(item.get("iteration") or 0),
        _STREAM_ORDER[item["envelope"]["kind"]],
        int(item.get("seq") or 0),
    ))
    return records


def _score(envelope):
    """第二源信号折算：镜像 _score（bodies/business.py L4219-4240）。"""
    payload = envelope["payload"] or {}
    kind = envelope["kind"]
    if kind == "signal.resolved":
        try:
            return float(payload.get("score", 0.0) or 0.0)
        except (TypeError, ValueError):
            return 0.0
    if kind == "signal.decayed":
        try:
            strength = float(payload.get("strength", 0.0) or 0.0)
        except (TypeError, ValueError):
            strength = 0.0
        side = str(payload.get("side") or "")
        if side == "buy":
            return strength
        if side == "sell":
            return -strength
        return 0.0
    return 0.0


def _allocate(history, method, warmup):
    """第二源分配：镜像 _allocate（bodies/business.py L4242-4271）。"""
    sources = sorted(history)
    if not sources:
        return {}
    equal = {source: _r(1.0 / len(sources)) for source in sources}
    if any(len(history[source]) < warmup for source in sources):
        return equal
    if method == "momentum":
        momenta = {
            source: sum(history[source]) / len(history[source])
            for source in sources
        }
        positive = {s: m for s, m in momenta.items() if m > 0.0}
        if not positive:
            return equal
        total = sum(positive.values())
        return {s: _r(positive.get(s, 0.0) / total) for s in sources}
    inverse = {}
    for source in sources:
        scores = history[source]
        mean = sum(scores) / len(scores)
        variance = sum((value - mean) ** 2 for value in scores) / len(scores)
        inverse[source] = 1.0 / max(variance ** 0.5, 1e-9)
    total = sum(inverse.values())
    return {s: _r(w / total) for s, w in inverse.items()}


def _replay(records, method="risk_parity", window=12, warmup=3):
    """第二源独立重放：按投递序重实现 StrategyAllocatorBody 语义。"""
    history = {}
    events = []
    passed = set()
    for record in records:
        envelope = record["envelope"]
        if envelope["kind"] not in ("signal.resolved", "signal.decayed"):
            continue
        source = envelope["kind"]
        scores = list(history.get(source) or [])
        scores.append(_score(envelope))
        history[source] = scores[-window:]
        allocations = _allocate(history, method, warmup)
        events.append({
            "id": source,
            "allocations": dict(allocations),
            "method": method,
            "samples": {s: len(history[s]) for s in sorted(history)},
            "as_of": _r(float(envelope["ts"])),
        })
        passed.add((int(record.get("iteration") or 0),
                    _STREAM_ORDER[source]))
    return {
        "events": events,
        "history": history,
        "allocations": events[-1]["allocations"] if events else {},
        "events_count": len(events),
        "passed": len(passed),
    }


def _actual_events(graph):
    return [dict(record["envelope"]["payload"])
            for record in graph.events_of_body(
                BODY_ID, "portfolio.strategy_alloc")]


def _resolved(graph, score=2.0, side="buy"):
    return graph.submit("signal.resolved", "Evt", "signal.resolved",
                        "resolved", {"id": "resolved", "score": score,
                                     "side": side})


def _decayed(graph, strength=1.0, side="buy"):
    return graph.submit("signal.decayed", "Evt", "signal.decayed",
                        "decayed", {"id": "decayed", "strength": strength,
                                    "side": side})


# ---- 一、结构与接线 ----

def test_wiring(make_graph):
    """【portfolio.strategy_allocator｜DSL 实例与接线｜合｜R-F04-158】

    真实 DSL 节点参数、统一体属性、初始 state、双流订阅表与初始
    stats 必须逐字一致。
    """
    node = _node()
    assert node["type"] == "strategy_allocator"
    assert node["label"] == "多策略资金分配"
    assert node["role"] == "operator"
    assert node["subscribe"] == ["signal.resolved", "signal.decayed"]
    assert node["produce"] == ["portfolio.strategy_alloc"]
    assert node["params"] == {"method": "risk_parity", "window": 12,
                              "warmup": 3}

    graph = make_graph()
    body = graph.body(BODY_ID)
    assert body.id == BODY_ID
    assert body.method == "risk_parity"
    assert body.window == 12
    assert body.warmup == 3
    assert body.subscribe == ["signal.resolved", "signal.decayed"]
    assert body.produce == ["portfolio.strategy_alloc"]
    assert body.out_kinds == ["portfolio.strategy_alloc"]
    assert body.state == {
        "method": "risk_parity",
        "window": 12,
        "warmup": 3,
        "history": {},
        "allocations": {},
        "events": 0,
        "passed": 0,
    }

    engine = graph.engine
    assert engine.body_table[BODY_ID] is body
    assert "portfolio.strategy_allocator" in engine.subscription_table[
        "signal.resolved"]
    assert "portfolio.strategy_allocator" in engine.subscription_table[
        "signal.decayed"]

    assert body.stats() == {
        "method": "risk_parity",
        "window": 12,
        "warmup": 3,
        "sources": 0,
        "allocations": {},
        "events": 0,
        "passed": 0,
    }


# ---- 二、自然波第二源重放 ----

def test_natural_events_second_source_26f(make_graph):
    """【portfolio.strategy_allocator｜用例｜正｜R-F04-158】

    26 帧自然波：43 件信号事件交付（28 件 resolved＋15 件 decayed，
    G8 步 5/6 落地后 resolver/decay 全量投递）→ 43 件 strategy_alloc，
    一事件一 alloc；独立第二源回放重算全部载荷逐字段一致；首件
    （as_of 2.4、resolved 单源 1.0、samples 1）与末件（as_of 22.8、
    双源 {decayed 0.368688, resolved 0.631312}、samples 12/12）与
    探针校准常数吻合；state history 双源各 12 样本窗口截断；
    passed=26（批组数）≠events=43。
    """
    graph = make_graph()
    graph.run(26)
    records = _delivered(graph)
    assert len(records) == 43
    kinds = [r["envelope"]["kind"] for r in records]
    assert kinds.count("signal.resolved") == 28
    assert kinds.count("signal.decayed") == 15

    replay = _replay(records)
    actual = _actual_events(graph)
    assert actual == replay["events"]
    assert len(actual) == 43
    assert actual[0] == _NATURAL26_FIRST
    assert actual[-1] == _NATURAL26_LAST

    state = graph.body(BODY_ID).state
    assert state["history"] == replay["history"] == _NATURAL26_HISTORY
    assert state["allocations"] == replay["allocations"] == {
        "signal.decayed": 0.368688,
        "signal.resolved": 0.631312,
    }
    assert state["events"] == replay["events_count"] == 43
    assert state["passed"] == replay["passed"] == 26
    assert graph.body(BODY_ID).stats() == {
        "method": "risk_parity",
        "window": 12,
        "warmup": 3,
        "sources": 2,
        "allocations": {"signal.decayed": 0.368688,
                        "signal.resolved": 0.631312},
        "events": 43,
        "passed": 26,
    }


def test_natural_events_60f(make_graph):
    """【portfolio.strategy_allocator｜用例｜正｜R-F04-158】

    60 帧自然波：187 件信号事件交付（107 件 resolved＋80 件 decayed）
    → 187 件 strategy_alloc，双源窗口 12 截断；末件
    {decayed 0.667849, resolved 0.332151} 与探针校准常数吻合；
    独立第二源回放全部载荷逐字段一致；passed=94（批组数）≠events=187。
    """
    graph = make_graph()
    graph.run(60)
    records = _delivered(graph)
    assert len(records) == 187

    replay = _replay(records)
    actual = _actual_events(graph)
    assert actual == replay["events"]
    assert len(actual) == 187

    state = graph.body(BODY_ID).state
    assert state["history"] == replay["history"] == _NATURAL60_HISTORY
    assert state["allocations"] == replay["allocations"]
    assert replay["allocations"] == _NATURAL60_ALLOCATIONS
    assert state["events"] == replay["events_count"] == 187
    assert state["passed"] == replay["passed"] == 94
    assert graph.body(BODY_ID).stats() == {
        "method": "risk_parity",
        "window": 12,
        "warmup": 3,
        "sources": 2,
        "allocations": _NATURAL60_ALLOCATIONS,
        "events": 187,
        "passed": 94,
    }


# ---- 三、注入场景（该体是两流唯一订阅者，注入只达本体）----

def test_warmup_equal_split_injected(make_graph):
    """【portfolio.strategy_allocator｜用例｜反｜R-F04-158】

    预热不足均分：注入 1 件 resolved＋1 件 decayed（两批各一）。
    首件时仅 resolved 一源 → {resolved: 1.0}；第二件双源但样本
    1<warmup=3 → 均分 {0.5, 0.5}；第二源回放逐字段一致；
    passed=2（两批）≠events=2 巧合相等但批组独立验证。
    """
    graph = make_graph()
    _resolved(graph, 2.0)
    _decayed(graph, 1.0)
    graph.run(1)

    actual = _actual_events(graph)
    assert len(actual) == 2
    assert actual[0]["allocations"] == {"signal.resolved": 1.0}
    assert actual[1]["allocations"] == {"signal.decayed": 0.5,
                                        "signal.resolved": 0.5}

    replay = _replay(_delivered(graph))
    assert actual == replay["events"]
    assert replay["passed"] == 2

    state = graph.body(BODY_ID).state
    assert state["history"] == {"signal.resolved": [2.0],
                                "signal.decayed": [1.0]}
    assert state["passed"] == 2
    assert state["events"] == 2


def test_risk_parity_zero_variance_dominance(make_graph):
    """【portfolio.strategy_allocator｜用例｜正｜R-F04-158】

    risk_parity 零方差支配：resolved 分数 [2,0,1]（方差 2/3）vs
    decayed [1,1,1]（方差 0 → 标准差 0 → 1/max(0,1e-9)=1e9 支配）→
    终分配 {decayed: 1.0, resolved: 0.0}（1.22/1e9 六位舍入为 0.0）；
    6 件事件、passed=2（两批）；第二源回放一致。
    """
    graph = make_graph()
    for score in (2.0, 0.0, 1.0):
        _resolved(graph, score)
    for _ in range(3):
        _decayed(graph, 1.0)
    graph.run(1)

    actual = _actual_events(graph)
    assert len(actual) == 6

    replay = _replay(_delivered(graph))
    assert actual == replay["events"]
    assert replay["allocations"] == {"signal.decayed": 1.0,
                                     "signal.resolved": 0.0}
    assert replay["passed"] == 2

    state = graph.body(BODY_ID).state
    assert state["allocations"] == {"signal.decayed": 1.0,
                                    "signal.resolved": 0.0}
    assert state["passed"] == 2
    assert state["events"] == 6


def test_momentum_variant(make_graph):
    """【portfolio.strategy_allocator｜用例｜正｜R-F04-158】

    method=momentum 变体：resolved [2]×3＋decayed buy [1]×3 →
    六件事件分配序列 [{resolved 1.0}×3（单源期）, {0.5,0.5}×2
    （decayed 预热期）, 末件 {resolved 0.666667, decayed 0.333333}]
    （正动量 2:1 归一）；第二源回放逐字段一致。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"method": "momentum"}))
    for _ in range(3):
        _resolved(graph, 2.0)
    for _ in range(3):
        _decayed(graph, 1.0, "buy")
    graph.run(1)

    actual = _actual_events(graph)
    assert len(actual) == 6
    assert [event["allocations"] for event in actual] == [
        {"signal.resolved": 1.0},
        {"signal.resolved": 1.0},
        {"signal.resolved": 1.0},
        {"signal.decayed": 0.5, "signal.resolved": 0.5},
        {"signal.decayed": 0.5, "signal.resolved": 0.5},
        {"signal.decayed": 0.333333, "signal.resolved": 0.666667},
    ]

    replay = _replay(_delivered(graph), method="momentum")
    assert actual == replay["events"]
    assert graph.body(BODY_ID).state["allocations"] == {
        "signal.decayed": 0.333333, "signal.resolved": 0.666667,
    }


def test_momentum_positive_only(make_graph):
    """【portfolio.strategy_allocator｜用例｜正｜R-F04-158】

    momentum 仅正动量参与：resolved 均值 +2（正）vs decayed sell
    均值 −1（负、被剔除）→ 终分配 {resolved: 1.0, decayed: 0.0}。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"method": "momentum"}))
    for _ in range(3):
        _resolved(graph, 2.0)
    for _ in range(3):
        _decayed(graph, 1.0, "sell")
    graph.run(1)

    replay = _replay(_delivered(graph), method="momentum")
    assert _actual_events(graph) == replay["events"]
    assert graph.body(BODY_ID).state["allocations"] == {
        "signal.decayed": 0.0, "signal.resolved": 1.0,
    }


def test_momentum_all_negative_equal(make_graph):
    """【portfolio.strategy_allocator｜用例｜反｜R-F04-158】

    momentum 全负动量降级均分：resolved [−1]×3 与 decayed sell
    [−1]×3 均非正 → 均分 {0.5, 0.5}（bodies/business.py L4256-4258）。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"method": "momentum"}))
    for _ in range(3):
        _resolved(graph, -1.0)
    for _ in range(3):
        _decayed(graph, 1.0, "sell")
    graph.run(1)

    replay = _replay(_delivered(graph), method="momentum")
    assert _actual_events(graph) == replay["events"]
    assert graph.body(BODY_ID).state["allocations"] == {
        "signal.decayed": 0.5, "signal.resolved": 0.5,
    }


def test_score_edge_cases(make_graph):
    """【portfolio.strategy_allocator｜用例｜反｜R-F04-158】

    _score 边界（体内在 try/except 内回 0.0，与 bar 兄弟体不同，
    可安全注入异常值）：resolved 无 score 键 → 0.0；score="abc" →
    0.0；decayed side=exit 强度 5.0 → 0.0；decayed side=sell 强度
    0.5 → −0.5；history/allocations 与第二源回放一致。
    """
    graph = make_graph()
    graph.submit("signal.resolved", "Evt", "signal.resolved",
                 "resolved", {"id": "resolved"})
    graph.submit("signal.resolved", "Evt", "signal.resolved",
                 "resolved", {"id": "resolved", "score": "abc"})
    graph.submit("signal.decayed", "Evt", "signal.decayed",
                 "decayed", {"id": "decayed", "strength": 5.0,
                             "side": "exit"})
    graph.submit("signal.decayed", "Evt", "signal.decayed",
                 "decayed", {"id": "decayed", "strength": 0.5,
                             "side": "sell"})
    graph.run(1)

    actual = _actual_events(graph)
    assert len(actual) == 4

    replay = _replay(_delivered(graph))
    assert actual == replay["events"]
    assert replay["history"] == {
        "signal.resolved": [0.0, 0.0],
        "signal.decayed": [0.0, -0.5],
    }
    state = graph.body(BODY_ID).state
    assert state["history"] == {
        "signal.resolved": [0.0, 0.0],
        "signal.decayed": [0.0, -0.5],
    }
    assert state["allocations"] == {"signal.decayed": 0.5,
                                    "signal.resolved": 0.5}


# ---- 四、配置反例（真实工厂路径）----

def test_config_bad_method(make_graph):
    """【portfolio.strategy_allocator｜配置反例｜反｜R-F04-158】

    非法方法名 → 构造器 ValueError 被工厂包装为 ConfigError
    「多策略资金分配 portfolio.strategy_allocator 配置非法:
    分配方法必须是 risk_parity/momentum: 'bogus'」
    （config/graph.py L1759-1760）。
    """
    dsl = dsl_variant(BODY_ID, params={"method": "bogus"})
    with pytest.raises(
        ConfigError,
        match="多策略资金分配 portfolio.strategy_allocator 配置非法: "
              "分配方法必须是 risk_parity/momentum: 'bogus'",
    ):
        make_graph(dsl=dsl)


def test_config_method_not_string(make_graph):
    """【portfolio.strategy_allocator｜配置反例｜反｜R-F04-158】

    method 非字符串（123）→ ConfigError「分配方法必须是字符串:
    portfolio.strategy_allocator（123）」（config/graph.py L1745-1746）。
    """
    dsl = dsl_variant(BODY_ID, params={"method": 123})
    with pytest.raises(
        ConfigError,
        match="分配方法必须是字符串: portfolio.strategy_allocator"
              "（123）",
    ):
        make_graph(dsl=dsl)


@pytest.mark.parametrize("bad_window", ["12", 12.0, True],
                         ids=["window=str", "window=float", "window=bool"])
def test_config_window_not_integer(make_graph, bad_window):
    """【portfolio.strategy_allocator｜配置反例｜反｜R-F04-158】

    window 非整数（字符串/浮点/bool）→ ConfigError「历史窗口必须是
    整数: portfolio.strategy_allocator（%r）」——严格 isinstance 校验，
    无 int() 静默强转（与组合优化工厂的宽松 int() 对比；config/
    graph.py L1747-1748）。
    """
    dsl = dsl_variant(BODY_ID, params={"window": bad_window})
    with pytest.raises(
        ConfigError,
        match="历史窗口必须是整数: portfolio.strategy_allocator"
              "（%r）" % (bad_window,),
    ):
        make_graph(dsl=dsl)


@pytest.mark.parametrize("bad_warmup", ["3", 3.0, True],
                         ids=["warmup=str", "warmup=float", "warmup=bool"])
def test_config_warmup_not_integer(make_graph, bad_warmup):
    """【portfolio.strategy_allocator｜配置反例｜反｜R-F04-158】

    warmup 非整数（字符串/浮点/bool）→ ConfigError「预热样本数必须
    是整数: portfolio.strategy_allocator（%r）」（config/graph.py
    L1749-1750）。
    """
    dsl = dsl_variant(BODY_ID, params={"warmup": bad_warmup})
    with pytest.raises(
        ConfigError,
        match="预热样本数必须是整数: portfolio.strategy_allocator"
              "（%r）" % (bad_warmup,),
    ):
        make_graph(dsl=dsl)


def test_config_window_not_positive(make_graph):
    """【portfolio.strategy_allocator｜配置反例｜反｜R-F04-158】

    window=0 → 构造器 ValueError 被包装为 ConfigError「多策略资金
    分配 portfolio.strategy_allocator 配置非法: 历史窗口必须为正
    整数: 0」（config/graph.py L1759-1760，business.py L4197-4198）。
    """
    dsl = dsl_variant(BODY_ID, params={"window": 0})
    with pytest.raises(
        ConfigError,
        match="多策略资金分配 portfolio.strategy_allocator 配置非法: "
              "历史窗口必须为正整数: 0",
    ):
        make_graph(dsl=dsl)


def test_config_warmup_not_positive(make_graph):
    """【portfolio.strategy_allocator｜配置反例｜反｜R-F04-158】

    warmup=0 → ConfigError「多策略资金分配
    portfolio.strategy_allocator 配置非法: 预热样本数必须为正整数: 0」
    （business.py L4199-4200）。
    """
    dsl = dsl_variant(BODY_ID, params={"warmup": 0})
    with pytest.raises(
        ConfigError,
        match="多策略资金分配 portfolio.strategy_allocator 配置非法: "
              "预热样本数必须为正整数: 0",
    ):
        make_graph(dsl=dsl)


# ---- 五、缺省合例 ----

def test_config_omitted_defaults(make_graph):
    """【portfolio.strategy_allocator｜用例｜合｜R-F04-158】

    params 整体置空（replace_params）→ 工厂全部走缺省：
    method=None → "risk_parity"、window=None → 12、warmup=None → 3
    （config/graph.py L1755-1757）。
    """
    dsl = dsl_variant(BODY_ID, params={}, replace_params=True)
    assert _node(dsl=dsl)["params"] == {}
    graph = make_graph(dsl=dsl)
    body = graph.body(BODY_ID)
    assert body.method == "risk_parity"
    assert body.window == 12
    assert body.warmup == 3
    assert body.state["method"] == "risk_parity"
    assert body.state["window"] == 12
    assert body.state["warmup"] == 3


# ---- 六、复跑等价 ----

def test_determinism_replay(make_graph):
    """【portfolio.strategy_allocator｜复跑等价｜合｜R-F04-158】

    同一 DSL 从零复跑 26 帧，全状态摘要必须与首跑一致。
    """
    graph = make_graph()
    graph.run(26)
    assert replay_digest(make_graph, BUSINESS_DSL, 26) == graph.digest()
