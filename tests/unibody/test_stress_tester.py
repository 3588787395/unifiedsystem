# -*- coding: utf-8 -*-
"""stress_tester（压力测试）统一体完整测试——B07 risk 域。

r_specific：R-F04-171（压力测试：scenario 库逐场景评估
loss_ratio=Σw×shock、loss_value=nav×loss_ratio，最差场景 worst 追
踪；portfolio.target 更新权重、position.snapshot 更新 nav）。

§1 真实配置：BUSINESS_DSL 节点 risk.stress_test（type stress_tester，
    params {scenarios [{2008危机 -0.35},{2015股灾 -0.30},{2020疫情
    -0.25}]}，subscribe [portfolio.target, position.snapshot]，produce
    risk.stress_report）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：
    portfolio.target（8 消费者共享流）＋position.snapshot（9 消费者
    共享流）→ risk.stress_test → risk.stress_report（Snapshot 悬垂
    流）。
§3 功能面：DSL 实例与初态、前 5 帧静默期、注入 target（nav=0 不评
    估）→snapshot 1e6（评估；payload 探针 S9 逐字；二次源逐位复
    算）、equity<=0 快照以最近已知 nav 重评估（源码 L5262-5271 无
    跳过分支）、E-1 修复回归（equity 非数值 "x" 防护跳过：引擎调用
    形态 body.fn 直调，不崩、不计数、不产报告；正常路径全图回归；
    见 test_injection_nonnumeric_equity_skipped）、40 帧自然流全量第
    二源（evaluations 7、events 13、nav 999863.037759、清仓后
    reports 全 0）、直构校验（反）、工厂校验（反）、确定性复跑等
    价。

第二源纪律：期望值由本文件内联重实现（权重更新/nav 更新/逐场景
    Σw×shock/_round(·,8)/worst 严格 < 逐位镜像 bodies.business.
    StressTesterBody L5250-5311）从 portfolio.target＋position.snapshot
    trace 记录（processed，按 seq 归并）独立复算；绝不 import 被测
    实现求期望。
"""

import pytest

from bodies.business import StressTesterBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest
from engine.envelope import new_event

BODY_ID = "risk.stress_test"
NODE_TYPE = "stress_tester"

SCENARIOS = [
    {"name": "2008危机", "shock": -0.35},
    {"name": "2015股灾", "shock": -0.30},
    {"name": "2020疫情", "shock": -0.25},
]

# portfolio.target 共享流全量消费者（探针 3 subscription_table 实测 8 项）
PORTFOLIO_TARGET_CONSUMERS = {
    "portfolio.cash_manager",
    "portfolio.constraint_handler",
    "portfolio.rebalance_scheduler",
    "portfolio.target_position",
    "risk.concentration_limit",
    "risk.gate",
    "risk.industry_limit",
    "risk.stress_test",
}

# position.snapshot 共享流全量消费者（探针 3 subscription_table 实测 9 项）
POSITION_SNAPSHOT_CONSUMERS = {
    "metrics.performance",
    "portfolio.target_position",
    "position.attribution",
    "position.corporate_action",
    "position.margin",
    "position.multi_account",
    "position.reconciler",
    "risk.drawdown_ctrl",
    "risk.stress_test",
}

INITIAL_STATE = {
    "scenarios": [dict(item) for item in SCENARIOS],
    "weights": {},
    "nav": 0.0,
    "worst": {},
    "reports": {},
    "evaluations": 0,
    "events": 0,
    "passed": 0,
}


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _pt(sym, weight, ts, price=100.0, phase="Resident"):
    """portfolio.target 自然形状（探针 1 实测样例镜像）。"""
    return {
        "id": sym,
        "weight": weight,
        "price": price,
        "phase": phase,
        "risk_weight": round(abs(weight) * 1.4, 6),
        "ts": ts,
    }


def _ps(equity, ts):
    """position.snapshot 自然形状（探针 2 S9 实测样例镜像）。"""
    return {
        "cash": float(equity),
        "positions": {},
        "equity": float(equity),
        "realized": 0.0,
        "turnover": 0.0,
        "date": "",
    }


def _stream_decl(name):
    for item in BUSINESS_DSL["streams"]:
        if item.get("name") == name:
            return item
    raise AssertionError("DSL 缺少流声明: %s" % name)


def _merged_records(graph):
    """portfolio.target＋position.snapshot 处理记录按 seq 归并。"""
    records = []
    for kind in ("portfolio.target", "position.snapshot"):
        records.extend(
            record
            for record in graph.trace_events(kind=kind)
            if record["status"] == "processed"
        )
    records.sort(key=lambda record: record["seq"])
    return records


def _stress_second(records, params):
    """第二源：逐位镜像 StressTesterBody._run 的权重/nav/场景评估算术。

    返回 (state, payloads)——state 为终态镜像字典。
    """
    scenarios = [dict(item) for item in params["scenarios"]]
    state = {
        "scenarios": [dict(item) for item in scenarios],
        "weights": {},
        "nav": 0.0,
        "worst": {},
        "reports": {},
        "evaluations": 0,
        "events": 0,
        "passed": 0,
    }
    weights = {}
    payloads = []
    for record in records:
        payload = record["envelope"]["payload"]
        if record["kind"] == "portfolio.target":
            symbol = str(payload.get("id") or record["subject"])
            weight = float(payload.get("weight", 0.0) or 0.0)
            weights[symbol] = weight
            state["weights"] = dict(weights)
        elif record["kind"] == "position.snapshot":
            nav = float(payload.get("equity", 0.0) or 0.0)
            if nav > 0.0:
                state["nav"] = _r(nav)
        else:
            continue
        state["events"] += 1
        nav = float(state["nav"] or 0.0)
        if nav <= 0.0 or not weights:
            continue
        reports = {}
        worst = {}
        for scenario in scenarios:
            name = str(scenario["name"])
            shock = float(scenario["shock"])
            loss_ratio = _r(sum(weights.get(s, 0.0) * shock for s in weights), 8)
            reports[name] = {
                "loss_ratio": loss_ratio,
                "loss_value": _r(nav * loss_ratio),
            }
            if not worst or loss_ratio < worst["loss_ratio"]:
                worst = {
                    "name": name,
                    "loss_ratio": loss_ratio,
                    "loss_value": _r(nav * loss_ratio),
                }
        state["reports"] = reports
        state["worst"] = dict(worst)
        state["evaluations"] += 1
        subject = str(record["subject"] or "portfolio")
        payloads.append(
            {
                "id": subject,
                "nav": _r(nav),
                "symbols": len(weights),
                "scenarios": reports,
                "worst": dict(worst),
                "as_of": _r(record["envelope"]["ts"]),
            }
        )
    # passed＝批计数：引擎 _deliver 按（帧×流）逐体调用 _run，每调用
    # 一次 passed+1（business.py L5310 批后单增）；由记录
    # (iteration, stream) 对去重推导。
    state["passed"] = len(
        {(record["iteration"], record["stream"]) for record in records}
    )
    return state, payloads


def test_dsl_instance_and_wiring(full_graph):
    """【stress_tester｜用例｜合｜R-F04-171】DSL 实例、初态与装配。"""
    node = _node()
    assert node["type"] == NODE_TYPE
    assert node["label"] == "压力测试"
    assert node["role"] == "operator"
    assert node["subscribe"] == ["portfolio.target", "position.snapshot"]
    assert node["produce"] == ["risk.stress_report"]
    assert node["params"] == {"scenarios": [dict(item) for item in SCENARIOS]}

    body = full_graph.body(BODY_ID)
    assert isinstance(body, StressTesterBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["portfolio.target", "position.snapshot"]
    assert body.produce == ["risk.stress_report"]
    assert body.state == dict(INITIAL_STATE)

    # 装配：目标流 8 消费者、快照流 9 消费者全集；报告流悬垂
    assert set(full_graph.engine.subscription_table["portfolio.target"]) == (
        PORTFOLIO_TARGET_CONSUMERS
    )
    assert set(full_graph.engine.subscription_table["position.snapshot"]) == (
        POSITION_SNAPSHOT_CONSUMERS
    )
    assert full_graph.engine.subscription_table["risk.stress_report"] == []
    assert _stream_decl("risk.stress_report") == {
        "name": "risk.stress_report",
        "schema": ["risk.stress_report"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_silence_first_frames(full_graph):
    """【stress_tester｜用例｜正｜R-F04-171】前 5 帧静默：初态不动。"""
    full_graph.run(5)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE)
    assert full_graph.payloads("risk.stress_report") == []
    assert full_graph.pushed("risk.stress_report") == 0


def test_injection_target_then_snapshot(full_graph):
    """【stress_tester｜用例｜合｜R-F04-171】target 0.3（nav=0 只记权重
    不评估）→ snapshot 1e6 评估（payload 探针 S9 逐字；二次源逐位复
    算）。"""
    full_graph.submit(
        "portfolio.target", "Evt", "portfolio.target", "000001.SZ",
        _pt("000001.SZ", 0.3, 1.2), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["weights"] == {"000001.SZ": 0.3}
    assert state["nav"] == 0.0
    assert state["evaluations"] == 0
    assert state["events"] == 1
    assert state["passed"] == 1
    assert full_graph.payloads("risk.stress_report") == []
    full_graph.submit(
        "position.snapshot", "Evt", "position.snapshot", "position.book",
        _ps(1000000, 2.4), ts=2.4,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["nav"] == 1000000.0
    assert state["evaluations"] == 1
    assert state["events"] == 2
    assert state["passed"] == 2
    assert state["worst"] == {
        "name": "2008危机",
        "loss_ratio": -0.105,
        "loss_value": -105000.0,
    }
    assert state["reports"] == {
        "2008危机": {"loss_ratio": -0.105, "loss_value": -105000.0},
        "2015股灾": {"loss_ratio": -0.09, "loss_value": -90000.0},
        "2020疫情": {"loss_ratio": -0.075, "loss_value": -75000.0},
    }
    payloads = full_graph.payloads("risk.stress_report")
    assert payloads == [
        {
            "id": "position.book",
            "nav": 1000000.0,
            "symbols": 1,
            "scenarios": {
                "2008危机": {"loss_ratio": -0.105, "loss_value": -105000.0},
                "2015股灾": {"loss_ratio": -0.09, "loss_value": -90000.0},
                "2020疫情": {"loss_ratio": -0.075, "loss_value": -75000.0},
            },
            "worst": {
                "name": "2008危机",
                "loss_ratio": -0.105,
                "loss_value": -105000.0,
            },
            "as_of": 2.4,
        }
    ]
    # 第二源：权重→nav→逐场景 Σw×shock 逐位复算
    records = _merged_records(full_graph)
    assert len(records) == 2
    state2, expected = _stress_second(records, _node()["params"])
    assert state2 == state
    assert expected == payloads


def test_injection_nonpositive_equity_reevaluates(full_graph):
    """【stress_tester｜用例｜反｜R-F04-171】equity<=0 快照：nav 状态不
    更新（源码 L5264-5265 仅 nav>0 落账）但照常计事件并以最近已知
    nav 重评估（L5266 无跳过分支）；三次投递批 passed 3（批计数非
    评估数）。"""
    full_graph.submit(
        "portfolio.target", "Evt", "portfolio.target", "000001.SZ",
        _pt("000001.SZ", 0.3, 1.2), ts=1.2,
    )
    full_graph.submit(
        "position.snapshot", "Evt", "position.snapshot", "position.book",
        _ps(1000000, 2.4), ts=2.4,
    )
    full_graph.run(1)
    assert full_graph.body(BODY_ID).state["evaluations"] == 1
    full_graph.submit(
        "position.snapshot", "Evt", "position.snapshot", "position.book",
        _ps(0, 3.6), ts=3.6,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["nav"] == 1000000.0
    assert state["events"] == 3
    assert state["evaluations"] == 2
    assert state["passed"] == 3
    payloads = full_graph.payloads("risk.stress_report")
    assert len(payloads) == 2
    assert payloads[1]["nav"] == 1000000.0
    assert payloads[1]["as_of"] == 3.6
    assert payloads[1]["scenarios"] == payloads[0]["scenarios"]
    # 第二源：equity<=0 快照的重评估分支镜像
    records = _merged_records(full_graph)
    assert len(records) == 3
    state2, expected = _stress_second(records, _node()["params"])
    assert state2 == state
    assert expected == payloads


def test_injection_nonnumeric_equity_skipped(full_graph):
    """【stress_tester｜用例｜反｜R-F04-171】E-1 修复回归：equity 非数值
    （"x"）快照不再令 float() 抛 ValueError 崩帧。

    实证（任务11 e1_equity_probe）：全图注入 equity="x" 时本体的无防护
    float 修复前先抛 ValueError 崩整帧；修复后 stress_test 防护跳过，但
    同流后序消费者 position.margin（L6954）仍以无防护 float 解析 equity
    崩帧（其防护不属本文件范围）。故坏值用例按引擎真实调用形态
    body.fn(body.state, kept)（engine/core.py L278）直调真体验证守护分
    支：不抛异常、跳过不计数（events 不增）、不落 nav、不产压力报告；
    直调返回值不回写 body.state（引擎外观测，deepcopy 语义保证真图状态
    不动），正常 equity 路径经真实全图回归逐位不变（含第二源）。
    """
    full_graph.submit(
        "portfolio.target", "Evt", "portfolio.target", "000001.SZ",
        _pt("000001.SZ", 0.3, 1.2), ts=1.2,
    )
    full_graph.run(1)
    body = full_graph.body(BODY_ID)
    assert body.state["events"] == 1
    assert body.state["weights"] == {"000001.SZ": 0.3}
    # E-1：非数值 equity——引擎同款调用；修复前此处 ValueError 崩帧
    bad = new_event(
        "Evt", "position.snapshot", "position.book",
        {
            "cash": 1000000.0,
            "positions": {},
            "equity": "x",
            "realized": 0.0,
            "turnover": 0.0,
            "date": "",
        },
        {"body": "test.inject"},
        ts=2.4,
    )
    result = body.fn(body.state, [bad])
    assert isinstance(result, tuple) and len(result) == 2
    new_state, out_events = result
    assert new_state["events"] == 1  # 跳过：不计数（对照正常快照 events+1）
    assert new_state["nav"] == 0.0
    assert new_state["evaluations"] == 0
    assert new_state["passed"] == 2  # 批后单增（每调用+1），证明调用完整返回
    assert out_events == []  # 不产压力报告
    # 直调不回写真图状态（deepcopy）：真图仍停在 target 后
    assert body.state["events"] == 1
    assert body.state["passed"] == 1
    # 正常路径回归：真实全图注入 1e6 快照，防护不改变正常语义（逐位）
    full_graph.submit(
        "position.snapshot", "Evt", "position.snapshot", "position.book",
        _ps(1000000, 3.6), ts=3.6,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["nav"] == 1000000.0
    assert state["evaluations"] == 1
    assert state["events"] == 2
    assert state["passed"] == 2
    assert state["worst"] == {
        "name": "2008危机",
        "loss_ratio": -0.105,
        "loss_value": -105000.0,
    }
    payloads = full_graph.payloads("risk.stress_report")
    assert payloads == [
        {
            "id": "position.book",
            "nav": 1000000.0,
            "symbols": 1,
            "scenarios": {
                "2008危机": {"loss_ratio": -0.105, "loss_value": -105000.0},
                "2015股灾": {"loss_ratio": -0.09, "loss_value": -90000.0},
                "2020疫情": {"loss_ratio": -0.075, "loss_value": -75000.0},
            },
            "worst": {
                "name": "2008危机",
                "loss_ratio": -0.105,
                "loss_value": -105000.0,
            },
            "as_of": 3.6,
        }
    ]
    # 第二源：target＋1e6 快照两记录逐位复算（直调不入 trace，故精确）
    records = _merged_records(full_graph)
    assert len(records) == 2
    state2, expected = _stress_second(records, _node()["params"])
    assert state2 == state
    assert expected == payloads


def test_natural_flow_40f_second_source(full_graph):
    """【stress_tester｜用例｜合｜R-F04-171】40 帧自然流全量第二源。

    自然流锚点（探针 1/3，seed=7）：6 个目标事件（3 买 ts 26.4 + 3 卖
    ts 33.6，均在首个快照前 nav=0 不评估）＋7 个快照事件（各评估一
    次）→ events 13、evaluations 7、passed 9；末次评估时三卖已清仓
    → reports 全 0、worst loss_ratio 0.0；nav 999863.037759。
    """
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert state["evaluations"] == 7
    assert state["events"] == 13
    assert state["passed"] == 9
    assert state["nav"] == 999863.037759
    assert state["worst"] == {
        "name": "2008危机",
        "loss_ratio": 0.0,
        "loss_value": 0.0,
    }
    assert state["reports"] == {
        "2008危机": {"loss_ratio": 0.0, "loss_value": 0.0},
        "2015股灾": {"loss_ratio": 0.0, "loss_value": 0.0},
        "2020疫情": {"loss_ratio": 0.0, "loss_value": 0.0},
    }
    payloads = full_graph.payloads("risk.stress_report")
    assert len(payloads) == 7
    assert full_graph.pushed("risk.stress_report") == 7
    # 第二源：13 例自然记录（6 target＋7 snapshot）全量复算
    records = _merged_records(full_graph)
    assert len(records) == 13
    state2, expected = _stress_second(records, _node()["params"])
    assert state2 == state
    assert expected == payloads


def test_validation_direct_body():
    """【stress_tester｜用例｜反｜R-F04-171】直构场景校验（ValueError）。"""
    with pytest.raises(ValueError, match="场景必须是含 name/shock 的映射: 'x'"):
        StressTesterBody(scenarios=["x"])
    with pytest.raises(ValueError) as excinfo:
        StressTesterBody(scenarios=[{"name": "x"}])
    assert str(excinfo.value) == "场景必须是含 name/shock 的映射: {'name': 'x'}"
    with pytest.raises(ValueError) as excinfo:
        StressTesterBody(scenarios=[{"name": "x", "shock": float("nan")}])
    assert str(excinfo.value) == (
        "场景冲击必须为数值: {'name': 'x', 'shock': nan}"
    )
    with pytest.raises(ValueError, match="场景库不能为空"):
        StressTesterBody(scenarios=())
    # 合法界：shock 0.0 场景有效
    ok = StressTesterBody(scenarios=[{"name": "平", "shock": 0.0}])
    assert ok.state["scenarios"] == [{"name": "平", "shock": 0.0}]


def test_validation_factory(make_graph):
    """【stress_tester｜用例｜反｜R-F04-171】DSL 工厂校验（ConfigError，
    消息与探针 2 S12 矩阵逐字一致）。"""
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"scenarios": "x"}))
    assert str(excinfo.value) == "场景库必须是非空列表: risk.stress_test（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"scenarios": []}))
    assert str(excinfo.value) == "场景库必须是非空列表: risk.stress_test（[]）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"scenarios": ["x"]}))
    assert str(excinfo.value) == "场景必须是含 name/shock 的映射: risk.stress_test（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"scenarios": [{"name": "x"}]}))
    assert str(excinfo.value) == (
        "场景必须是含 name/shock 的映射: risk.stress_test（{'name': 'x'}）"
    )
    with pytest.raises(ConfigError) as excinfo:
        make_graph(
            dsl=dsl_variant(
                BODY_ID,
                params={"scenarios": [{"name": "x", "shock": float("nan")}]},
            )
        )
    assert str(excinfo.value) == (
        "压力测试 risk.stress_test 配置非法: "
        "场景冲击必须为数值: {'name': 'x', 'shock': nan}"
    )


def test_determinism_replay(full_graph, make_graph):
    """【stress_tester｜用例｜合｜R-F04-171】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
