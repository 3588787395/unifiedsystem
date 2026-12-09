# -*- coding: utf-8 -*-
"""权重计算（WeightsBody）统一体完整测试——B06 portfolio 域。

r_specific（R-F04-153）：「F-PORT-1 权重分配 WeightAllocator
    输入：信号、当前持仓、目标仓位
    输出：目标权重
    本层 state：权重配置（等权、市值权、信号强度权）
    用途：把信号转成具体权重。等权简单，信号强度权更精细。」

§1 真实配置：BUSINESS_DSL 节点 portfolio.weights（type=weights，label=
    权重计算，role=operator，subscribe=["pool.delta","market.bar.clean"]，
    produce=["portfolio.target"]，params={"source":"pool.resident",
    "weight":0.2}）；工厂 _factory_weights（config/graph.py L2555：
    weight=_require_float（L926，数值字符串/bool 静默强转，NaN 比较为
    False 而放行），weight<=0 → ConfigError「权重必须为正: %s」）构造
    WeightsBody（bodies/business.py L7930：source="pool.resident"、
    weight=0.2、optimize_period=20、optimize_window=30，state 九键，
    订阅 pool.delta＋market.bar.clean，产出 portfolio.target）。

§2 全系统上下文：引擎投递序（engine/core.py _deliver L265-296）——统一体
    每流每迭代各调一次，批次内按流注册序处理（market.bar.clean idx73
    先于 pool.delta idx82），产出事件下一迭代才投递；trace 记录 iteration=
    最后处理迭代（engine/trace.py record_event 原地更新）。两池
    （pool.resident 容量 3 / pool.candidate 容量 5，共用 PoolBody 写接口）
    的 pool.delta 都投给本体，meta.body==source 过滤只认停留池。26 帧
    自然波：停留池三标的 submit→admit→reside→Resident（18 条 Resident
    delta 重复投递只触发 3 条目标，阶段真变化才下单）→expire→Leaving
    （9 条 Leaving delta 触发 3 条清零目标）；候选池 12 条 Resident
    delta 同样送达本体却被来源过滤忽略。周期路径每 optimize_period=20
    根收盘 Bar 跑一次 formulas.family_d（LW2004 协方差收缩＋Spinu 风险
    平价：bars 20/40 → runs=2，risk_weights 由 {0.283298, 0.173693,
    0.266086, 0.276923} 更新为 4×0.25），结果只作载荷 advisory 字段
    risk_weight，不改 0.2/0.0 实发权重。

§3 功能面：阶段机（Resident 进入→weight、Resident→Leaving/Terminated→
    0.0、同阶段重复→不重复下单）；价格链 closes→payload.price→
    record.price→10.0 兜底（<=0 再回退 10.0）；bar 过滤（close<=0/
    缺失跳过且 bars 不计数）；returns 窗口 optimize_window=30 截断；
    周期触发 bars%20==0、insufficient_history/非收敛降级保持旧权重；
    source=pool.candidate 与 weight=0.3 变体；注入合例（新标的停留链→
    无 bar 时 10.0 兜底价目标；两根新 bar→closes/returns 就位）；配置
    反例（weight<=0、非数值拒绝）；weight 数值字符串 "0.3"/bool/NaN
    静默强转记录。

第二源纪律：期望值由独立第二源重算——按引擎真实投递序（iteration,
    流注册序, seq）回放交付本体的 market.bar.clean/pool.delta 记录，
    独立重实现阶段机/价格链/returns 窗口/周期优化触发，数值核共享
    formulas.family_d，逐字段对照真实 portfolio.target 载荷与 state
    终值；6 条自然目标载荷与优化权重另以探针校准常数
    （task4/b06_probe3_out.txt / b06_probe7_out.json，seed=7）断言。
"""

import math
import re

import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest
from formulas import family_d

BODY_ID = "portfolio.weights"

# 流注册序（bus 注册表：market.bar.clean idx73 < pool.delta idx82）
_STREAM_ORDER = {"market.bar.clean": 0, "pool.delta": 1}

# 26 帧自然波 6 条目标载荷（探针校准，b06_probe7_out.json）
_NATURAL_TARGETS = [
    {"id": "000001.SZ", "phase": "Resident", "price": 82.132899,
     "risk_weight": 0.283298, "ts": 26.39999999999999, "weight": 0.2},
    {"id": "000858.SZ", "phase": "Resident", "price": 94.773134,
     "risk_weight": 0.173693, "ts": 26.39999999999999, "weight": 0.2},
    {"id": "600000.SH", "phase": "Resident", "price": 88.105347,
     "risk_weight": 0.266086, "ts": 26.39999999999999, "weight": 0.2},
    {"id": "000001.SZ", "phase": "Leaving", "price": 50.526613,
     "risk_weight": 0.283298, "ts": 28.79999999999999, "weight": 0.0},
    {"id": "000858.SZ", "phase": "Leaving", "price": 122.923368,
     "risk_weight": 0.173693, "ts": 28.79999999999999, "weight": 0.0},
    {"id": "600000.SH", "phase": "Leaving", "price": 75.529628,
     "risk_weight": 0.266086, "ts": 28.79999999999999, "weight": 0.0},
]

# 26 帧 state 锚点（b06_probe3_out.txt f26 weights state）
_NATURAL_CLOSES = {
    "000001.SZ": 57.005029,
    "000858.SZ": 65.283445,
    "600000.SH": 70.362831,
    "600519.SH": 34.400408,
}
_RETURNS_000001 = [
    0.5820499279428878, -0.795781167123569, 0.03955584814578772,
    3.9096107852820126, -0.11679478083047294, 0.1073890565027246,
    -0.26945081264435417, -0.3848188288106085, 0.12821789578494017,
]


# ---- 助手 ----

def _node(node_id=BODY_ID, dsl=None):
    for item in (dsl or BUSINESS_DSL).get("bodies") or []:
        if item.get("id") == node_id:
            return item
    raise AssertionError("默认图缺少 %s 节点" % node_id)


def _r(value, digits=6):
    return round(float(value), digits)


def _cmd(graph, symbol, op, score=None):
    """注入一条池写命令（ts 取当前时钟，处理在下一帧；与 test_pool 同法）。"""
    payload = {"op": op, "id": symbol}
    if score is not None:
        payload["score"] = score
    graph.submit("pool.command", "Cmd", "pool.command", symbol, payload)


def _delivered(graph):
    """真实交付给本体的输入记录，按引擎投递序（迭代, 流注册序, seq）。"""
    records = []
    for kind in ("market.bar.clean", "pool.delta"):
        for record in graph.trace_events(kind=kind, status="processed"):
            if BODY_ID in (record.get("bodies") or []):
                records.append(record)
    records.sort(key=lambda item: (
        int(item.get("iteration") or 0),
        _STREAM_ORDER[item["stream"]],
        int(item.get("seq") or 0),
    ))
    return records


def _replay_optimize(returns, risk_weights, optimize):
    """第二源周期路径：镜像 _optimize（L7970-8002）的降级与保旧逻辑。"""
    symbols = sorted(
        symbol for symbol, series in returns.items() if len(series) >= 2
    )
    optimize = dict(optimize)
    optimize["runs"] = int(optimize.get("runs", 0)) + 1
    if len(symbols) < 2:
        optimize["last_status"] = "insufficient_history"
        return risk_weights, optimize
    width = min(len(returns[symbol]) for symbol in symbols)
    columns = [
        [returns[symbol][len(returns[symbol]) - width + index]
         for index in range(width)]
        for symbol in symbols
    ]
    rows = [list(row) for row in zip(*columns)]
    try:
        lw = family_d.cov_shrinkage(rows)
        rp = family_d.risk_parity(lw["cov"])
    except ValueError:
        optimize["last_status"] = "optimizer_error"
        return risk_weights, optimize
    optimize["last_status"] = str(rp["status"])
    optimize["iterations"] = int(rp["iterations"])
    if rp["converged"]:
        risk_weights = {
            symbol: float(item)
            for symbol, item in zip(symbols, rp["weights"])
        }
    return risk_weights, optimize


def _replay(records, source="pool.resident", weight=0.2,
            optimize_period=20, optimize_window=30):
    """第二源独立重放：按投递序重实现 WeightsBody 语义（L8004-8093）。"""
    closes, prev, returns = {}, {}, {}
    phases, risk_weights = {}, {}
    optimize = {"runs": 0, "last_status": "", "iterations": 0}
    targets, last = [], {}
    bars = 0
    for record in records:
        envelope = record["envelope"]
        payload = envelope["payload"] or {}
        if record["kind"] == "market.bar.clean":
            symbol = str(payload.get("id") or envelope.get("subject"))
            try:
                close = float(payload.get("close", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            if close <= 0.0:
                continue
            price = _r(close)
            last_price = float(prev.get(symbol) or 0.0)
            prev[symbol] = price
            closes[symbol] = price
            bars += 1
            if last_price <= 0.0:
                continue
            series = list(returns.get(symbol) or [])
            series.append((price - last_price) / last_price)
            if len(series) > optimize_window:
                series = series[-optimize_window:]
            returns[symbol] = series
            if bars % optimize_period == 0:
                risk_weights, optimize = _replay_optimize(
                    returns, risk_weights, optimize)
            continue
        meta = envelope.get("meta") or {}
        if str(meta.get("body") or "") != source:
            continue
        inner = payload.get("record") or {}
        phase = str(inner.get("phase") or "")
        entity_id = str(payload.get("id") or envelope.get("subject"))
        previous = str(phases.get(entity_id) or "")
        phases[entity_id] = phase
        if phase == "Resident" and previous != "Resident":
            target_weight = weight
        elif phase in ("Leaving", "Terminated") and previous == "Resident":
            target_weight = 0.0
        else:
            continue
        price = (closes.get(entity_id) or payload.get("price")
                 or inner.get("price") or 10.0)
        try:
            price = float(price)
        except (TypeError, ValueError):
            price = 10.0
        if price <= 0.0:
            price = 10.0
        last = {"id": entity_id, "weight": target_weight, "phase": phase}
        targets.append({
            "id": entity_id,
            "weight": target_weight,
            "price": _r(price),
            "phase": phase,
            "risk_weight": _r(risk_weights.get(entity_id) or 0.0),
            "ts": float(envelope["ts"]),
        })
    return {
        "targets": targets,
        "last": last,
        "phases": phases,
        "closes": closes,
        "prev": prev,
        "returns": returns,
        "bars": bars,
        "risk_weights": risk_weights,
        "optimize": optimize,
    }


def _actual_targets(graph):
    return [dict(record["envelope"]["payload"])
            for record in graph.events_of_body(BODY_ID, "portfolio.target")]


# ---- 一、结构与接线 ----

def test_wiring(make_graph):
    """【portfolio.weights｜DSL 实例与接线｜合｜R-F04-153】

    真实 DSL 节点参数、统一体属性、初始 state、订阅表与初始 stats
    必须逐字一致；优化周期 20/窗口 30 为体缺省（工厂不可配）。
    """
    node = _node()
    assert node["type"] == "weights"
    assert node["label"] == "权重计算"
    assert node["role"] == "operator"
    assert node["subscribe"] == ["pool.delta", "market.bar.clean"]
    assert node["produce"] == ["portfolio.target"]
    assert node["params"] == {"source": "pool.resident", "weight": 0.2}

    graph = make_graph()
    body = graph.body(BODY_ID)
    assert body.id == BODY_ID
    assert body.source == "pool.resident"
    assert body.weight == 0.2
    assert body.optimize_period == 20
    assert body.optimize_window == 30
    assert body.subscribe == ["pool.delta", "market.bar.clean"]
    assert body.produce == ["portfolio.target"]
    assert body.out_kinds == ["portfolio.target"]
    assert body.state == {
        "targets": 0,
        "last": {},
        "phases": {},
        "closes": {},
        "prev": {},
        "returns": {},
        "bars": 0,
        "risk_weights": {},
        "optimize": {"runs": 0, "last_status": "", "iterations": 0},
    }

    engine = graph.engine
    assert engine.body_table[BODY_ID] is body
    assert "portfolio.weights" in engine.subscription_table["pool.delta"]
    assert "portfolio.weights" in engine.subscription_table["market.bar.clean"]
    assert "portfolio.weights" not in engine.subscription_table.get(
        "pool.command", [])

    assert body.stats() == {
        "targets": 0,
        "last": {"id": "", "weight": 0.0, "phase": ""},
        "optimize": {"runs": 0, "last_status": "", "iterations": 0,
                     "symbols": 0},
    }


# ---- 二、自然波第二源重放 ----

def test_natural_targets_second_source(make_graph):
    """【portfolio.weights｜用例｜正｜R-F04-153】

    26 帧自然波：独立第二源按真实投递序回放 40 根收盘 Bar＋71 条池
    delta，重算 6 条目标载荷，与真实 portfolio.target 逐字段一致，
    并与探针校准常数（3 条 Resident 0.2＋3 条 Leaving 0.0）吻合；
    目标投递迭代 {24, 26}。
    """
    graph = make_graph()
    graph.run(26)
    records = _delivered(graph)
    assert sum(1 for r in records if r["kind"] == "market.bar.clean") == 40
    assert sum(1 for r in records if r["kind"] == "pool.delta") == 71

    replay = _replay(records)
    actual = _actual_targets(graph)
    assert replay["targets"] == actual == _NATURAL_TARGETS
    assert len(actual) == 6

    iters = {
        int(record["iteration"])
        for record in graph.events_of_body(BODY_ID, "portfolio.target")
    }
    assert iters == {24, 26}


def test_natural_state_second_source(make_graph):
    """【portfolio.weights｜用例｜正｜R-F04-153】

    26 帧自然波 state 终值：closes/prev 逐字段等于第二源回放与探针
    锚点；returns 每标的 9 条且 000001.SZ 序列逐值吻合；周期路径
    runs=2、converged、iterations=2，risk_weights 收敛 4×0.25；
    phases 三标的 Leaving、last={600000.SH, 0.0, Leaving}、bars=40。
    """
    graph = make_graph()
    graph.run(26)
    records = _delivered(graph)
    replay = _replay(records)
    state = graph.body(BODY_ID).state

    assert state["targets"] == 6
    assert state["bars"] == replay["bars"] == 40
    assert state["closes"] == replay["closes"] == _NATURAL_CLOSES
    assert state["prev"] == replay["prev"] == state["closes"]
    assert state["returns"] == replay["returns"]
    assert sorted(state["returns"]) == [
        "000001.SZ", "000858.SZ", "600000.SH", "600519.SH"]
    assert all(len(series) == 9 for series in state["returns"].values())
    assert state["returns"]["000001.SZ"] == _RETURNS_000001
    assert state["risk_weights"] == replay["risk_weights"] == {
        "000001.SZ": 0.25, "000858.SZ": 0.25,
        "600000.SH": 0.25, "600519.SH": 0.25,
    }
    assert state["optimize"] == replay["optimize"] == {
        "runs": 2, "last_status": "converged", "iterations": 2}
    assert state["phases"] == replay["phases"] == {
        "000001.SZ": "Leaving", "000858.SZ": "Leaving",
        "600000.SH": "Leaving"}
    assert state["last"] == replay["last"] == {
        "id": "600000.SH", "weight": 0.0, "phase": "Leaving"}


def test_natural_stats(make_graph):
    """【portfolio.weights｜用例｜正｜R-F04-153】

    26 帧自然波 stats()：{targets 6, last{600000.SH,0.0,Leaving},
    optimize{runs 2, converged, iterations 2, symbols 4}}。
    """
    graph = make_graph()
    graph.run(26)
    assert graph.body(BODY_ID).stats() == {
        "targets": 6,
        "last": {"id": "600000.SH", "weight": 0.0, "phase": "Leaving"},
        "optimize": {"runs": 2, "last_status": "converged",
                     "iterations": 2, "symbols": 4},
    }


# ---- 三、反例（真实流内过滤）----

def test_repeated_phase_deltas_no_duplicates(make_graph):
    """【portfolio.weights｜用例｜反｜R-F04-153】

    同阶段重复 delta 不重复下单：26 帧自然波 18 条停留池 Resident
    delta、9 条 Leaving delta 实际送达本体，但只产出 3 条进入目标＋
    3 条清零目标——阶段真变化才下单，重复投递全部被状态机吞掉。
    """
    graph = make_graph()
    graph.run(26)
    records = _delivered(graph)
    resident = [
        record for record in records
        if record["kind"] == "pool.delta"
        and (record["envelope"].get("meta") or {}).get("body")
        == "pool.resident"
    ]
    phases = [
        (record["envelope"]["payload"].get("record") or {}).get("phase")
        for record in resident
    ]
    assert phases.count("Resident") == 18
    assert phases.count("Leaving") == 9

    actual = _actual_targets(graph)
    assert len(actual) == 6
    assert [item["phase"] for item in actual] == [
        "Resident", "Resident", "Resident",
        "Leaving", "Leaving", "Leaving"]


def test_candidate_source_deltas_filtered(make_graph):
    """【portfolio.weights｜用例｜反｜R-F04-153】

    来源过滤真实生效：26 帧自然波 12 条候选池 Resident delta 实际
    送达本体（trace bodies 含 portfolio.weights），meta.body !=
    pool.resident 全部被忽略——目标仍为 6 条；若来源是候选池则第二源
    重放会得 8 条（含 600519.SH），两集合确证过滤分支可分。
    """
    graph = make_graph()
    graph.run(26)
    records = _delivered(graph)
    candidate_resident = [
        record for record in records
        if record["kind"] == "pool.delta"
        and (record["envelope"].get("meta") or {}).get("body")
        == "pool.candidate"
        and (record["envelope"]["payload"].get("record") or {}).get("phase")
        == "Resident"
    ]
    assert len(candidate_resident) == 12

    resident_replay = _replay(records, source="pool.resident")
    candidate_replay = _replay(records, source="pool.candidate")
    actual = _actual_targets(graph)
    assert actual == resident_replay["targets"]
    assert len(actual) == 6
    assert len(candidate_replay["targets"]) == 8
    assert candidate_replay["targets"] != actual


# ---- 四、参数变体（真实 DSL 改配）----

def test_source_candidate_variant(make_graph):
    """【portfolio.weights｜用例｜正｜R-F04-153】

    source=pool.candidate 变体（params 合并）：候选池四标的（含
    600519.SH）各产出进入 0.2 与清零 0.0 目标，共 8 条，与第二源
    回放逐字段一致；600519.SH 进入价 20.827817、advisory
    risk_weight 0.276923；last={600519.SH, 0.0, Leaving}。
    """
    dsl = dsl_variant(BODY_ID, params={"source": "pool.candidate"})
    graph = make_graph(dsl=dsl)
    graph.run(26)
    records = _delivered(graph)
    replay = _replay(records, source="pool.candidate")
    actual = _actual_targets(graph)

    assert actual == replay["targets"]
    assert len(actual) == 8
    assert [item["phase"] for item in actual] == ["Resident"] * 4 + \
        ["Leaving"] * 4
    assert [item["weight"] for item in actual] == [0.2] * 4 + [0.0] * 4
    assert [item["id"] for item in actual[:4]] == [
        "000001.SZ", "000858.SZ", "600000.SH", "600519.SH"]

    enters_600519 = [item for item in actual[:4] if item["id"] == "600519.SH"]
    assert enters_600519 == [{
        "id": "600519.SH", "weight": 0.2, "price": 20.827817,
        "phase": "Resident", "risk_weight": 0.276923,
        "ts": 26.39999999999999,
    }]

    state = graph.body(BODY_ID).state
    assert state["targets"] == 8
    assert state["phases"] == {
        "000001.SZ": "Leaving", "000858.SZ": "Leaving",
        "600000.SH": "Leaving", "600519.SH": "Leaving"}
    assert state["last"] == {
        "id": "600519.SH", "weight": 0.0, "phase": "Leaving"}


def test_weight_variant_03(make_graph):
    """【portfolio.weights｜用例｜正｜R-F04-153】

    weight=0.3 变体（params 合并）：6 条目标与第二源回放
    （weight=0.3）逐字段一致；价格/risk_weight/ts 与默认 0.2 波完全
    相同，仅权重腿变为 0.3/0.0。
    """
    dsl = dsl_variant(BODY_ID, params={"weight": 0.3})
    graph = make_graph(dsl=dsl)
    graph.run(26)
    records = _delivered(graph)
    replay = _replay(records, weight=0.3)
    actual = _actual_targets(graph)

    assert actual == replay["targets"]
    assert len(actual) == 6
    assert [item["weight"] for item in actual] == [0.3, 0.3, 0.3, 0.0, 0.0, 0.0]
    for got, baseline in zip(actual, _NATURAL_TARGETS):
        assert got["price"] == baseline["price"]
        assert got["risk_weight"] == baseline["risk_weight"]
        assert got["ts"] == baseline["ts"]
        assert got["phase"] == baseline["phase"]
        assert got["id"] == baseline["id"]


# ---- 五、注入合例（被测流上游替身）----

def test_injected_resident_enter_fallback_price(make_graph):
    """【portfolio.weights｜用例｜合｜R-F04-153】

    注入 999999.SZ 停留链（submit→admit→reside，帧 1/2/3 处理）：
    尚无任何收盘 Bar 时价格链落到 10.0 兜底，产出唯一目标
    {weight 0.2, price 10.0, phase Resident, risk_weight 0.0, ts 2.4}，
    第 5 迭代投递下游；state last/phases 就位、bars=0。
    """
    graph = make_graph()
    _cmd(graph, "999999.SZ", "submit", score=5)
    graph.run(1)
    _cmd(graph, "999999.SZ", "admit")
    graph.run(1)
    _cmd(graph, "999999.SZ", "reside")
    graph.run(3)

    actual = _actual_targets(graph)
    expected = [{
        "id": "999999.SZ", "weight": 0.2, "price": 10.0,
        "phase": "Resident", "risk_weight": 0.0, "ts": 2.4,
    }]
    assert actual == expected

    records = _delivered(graph)
    replay = _replay(records)
    assert replay["targets"] == actual

    state = graph.body(BODY_ID).state
    assert state["targets"] == 1
    assert state["last"] == {
        "id": "999999.SZ", "weight": 0.2, "phase": "Resident"}
    assert state["phases"] == {"999999.SZ": "Resident"}
    assert state["bars"] == 0
    assert state["closes"] == {}

    iters = [
        int(record["iteration"])
        for record in graph.events_of_body(BODY_ID, "portfolio.target")
    ]
    assert iters == [5]


def test_injected_bar_new_symbol(make_graph):
    """【portfolio.weights｜用例｜正｜R-F04-153】

    第 7 迭代前市场链尚无自然 clean bar（bar 流水线未到）：注入
    888888.SZ 两根 bar（42.0→21.0），closes/prev 就位 21.0、
    returns=[-0.5]、bars=2，全部与第二源回放一致且无自然 bar 混入。
    """
    graph = make_graph()
    graph.run(3)
    graph.submit("market.bar.clean", "Evt", "market.bar.clean",
                 "888888.SZ", {"id": "888888.SZ", "close": 42.0})
    graph.run(1)
    graph.submit("market.bar.clean", "Evt", "market.bar.clean",
                 "888888.SZ", {"id": "888888.SZ", "close": 21.0})
    graph.run(1)

    records = _delivered(graph)
    bars = [record for record in records
            if record["kind"] == "market.bar.clean"]
    assert len(bars) == 2

    replay = _replay(records)
    state = graph.body(BODY_ID).state
    assert state["closes"] == replay["closes"] == {"888888.SZ": 21.0}
    assert state["prev"] == replay["prev"] == {"888888.SZ": 21.0}
    assert state["returns"] == replay["returns"] == {"888888.SZ": [-0.5]}
    assert state["bars"] == replay["bars"] == 2


def test_injected_invalid_bars_ignored(make_graph):
    """【portfolio.weights｜用例｜反｜R-F04-153】

    非法 bar 全跳过：注入 777777.SZ 三根非法 bar（close=0.0、
    close=-5.0、缺 close），三条记录均真实送达本体（trace bodies
    含 portfolio.weights），但 close<=0/缺失分支全部 continue——
    closes/prev/returns 保持空、bars 不计数。
    """
    graph = make_graph()
    graph.run(2)
    graph.submit("market.bar.clean", "Evt", "market.bar.clean",
                 "777777.SZ", {"id": "777777.SZ", "close": 0.0})
    graph.submit("market.bar.clean", "Evt", "market.bar.clean",
                 "777777.SZ", {"id": "777777.SZ", "close": -5.0})
    graph.submit("market.bar.clean", "Evt", "market.bar.clean",
                 "777777.SZ", {"id": "777777.SZ"})
    graph.run(2)

    delivered = [
        record for record in graph.trace_events(
            kind="market.bar.clean", status="processed")
        if BODY_ID in (record.get("bodies") or [])
        and record["envelope"]["payload"].get("id") == "777777.SZ"
    ]
    assert len(delivered) == 3

    state = graph.body(BODY_ID).state
    assert state["closes"] == {}
    assert state["prev"] == {}
    assert state["returns"] == {}
    assert state["bars"] == 0
    assert _replay(_delivered(graph))["bars"] == 0


# ---- 六、配置反例（真实工厂路径）----

@pytest.mark.parametrize("bad_weight", [0.0, -0.5],
                         ids=["weight=0.0", "weight=-0.5"])
def test_config_weight_not_positive(make_graph, bad_weight):
    """【portfolio.weights｜配置反例｜反｜R-F04-153】

    weight<=0 → ConfigError「权重必须为正: portfolio.weights」
    （config/graph.py L2559-2560）。
    """
    dsl = dsl_variant(BODY_ID, params={"weight": bad_weight})
    with pytest.raises(
        ConfigError,
        match=r"权重必须为正: portfolio\.weights",
    ):
        make_graph(dsl=dsl)


@pytest.mark.parametrize("bad_weight", ["abc", None, [0.2]],
                         ids=["weight=abc", "weight=None", "weight=list"])
def test_config_weight_not_numeric(make_graph, bad_weight):
    """【portfolio.weights｜配置反例｜反｜R-F04-153】

    weight 非数值 → ConfigError「统一体 portfolio.weights 的 weight
    必须是数值: %r」（_require_float，config/graph.py L926-932）。
    """
    dsl = dsl_variant(BODY_ID, params={"weight": bad_weight})
    with pytest.raises(
        ConfigError,
        match=re.escape(
            "统一体 portfolio.weights 的 weight 必须是数值: %r"
            % (bad_weight,)),
    ):
        make_graph(dsl=dsl)


# ---- 七、静默强转记录（合例）----

def test_config_silent_coercions(make_graph):
    """【portfolio.weights｜用例｜合｜R-F04-153】

    静默强转记录：weight="0.3"（数值字符串）经 _require_float 静默
    float() 为 0.3 并真实流入行为（注入停留链目标权重 0.3）；bool
    True → 1.0；NaN 比较为 False 而越过 weight<=0 预检过工厂——
    记录该边界，不误报为反例。
    """
    dsl = dsl_variant(BODY_ID, params={"weight": "0.3"})
    assert _node(dsl=dsl)["params"]["weight"] == "0.3"
    graph = make_graph(dsl=dsl)
    body = graph.body(BODY_ID)
    assert body.weight == 0.3

    _cmd(graph, "999999.SZ", "submit", score=5)
    graph.run(1)
    _cmd(graph, "999999.SZ", "admit")
    graph.run(1)
    _cmd(graph, "999999.SZ", "reside")
    graph.run(3)
    assert _actual_targets(graph) == [{
        "id": "999999.SZ", "weight": 0.3, "price": 10.0,
        "phase": "Resident", "risk_weight": 0.0, "ts": 2.4,
    }]

    dsl_bool = dsl_variant(BODY_ID, params={"weight": True})
    graph_bool = make_graph(dsl=dsl_bool)
    assert graph_bool.body(BODY_ID).weight == 1.0

    dsl_nan = dsl_variant(BODY_ID, params={"weight": float("nan")})
    graph_nan = make_graph(dsl=dsl_nan)
    assert math.isnan(graph_nan.body(BODY_ID).weight)


# ---- 八、复跑等价 ----

def test_determinism_replay(make_graph):
    """【portfolio.weights｜复跑等价｜合｜R-F04-153】

    同一 DSL 从零复跑 26 帧，全状态摘要必须与首跑一致。
    """
    graph = make_graph()
    graph.run(26)
    assert replay_digest(make_graph, BUSINESS_DSL, 26) == graph.digest()
