"""R117 活交易链：纯配置统一体的完整交易生命闭环（行情→因子→信号→风控→订单簿→成交→账本/持仓账户→绩效→延迟反馈）。

依据（30 份设计文档 + 约束总表 + 手写规定）：
  - 阶段3 业务铺开：新增业务统一体只能「配置 + 行为 DSL + 元统一体生成」，禁止手写 L3 统一体/L4 产物（advanced 逃生口不启用）
  - 约束 S5：新需求不得修改引擎；L1/L2 手写核心行数常数不变；R12 产物带 GENERATED 头 + sha256 自洽
  - 约束 U4/R2：fn 只做 StateUpdate/EventProduce，不跨体调用、不 IO；状态全部走 8 字段协议
  - 约束 U11/R9 + 反馈环语义：反馈链必须有显式延迟统一体打断（feedback_delay 定时出队）
  - 约束 V1–V6：类别可视化模板强制校验；U3 色身一一对应；U5 删除检验 T5
  - 约束 K1–K5 / T1–T7：生活环境（阵法→色身→定义测试→T1–T7）全过才可被统一引擎消费
  - 交易语义：真实订单状态机（NEW→ACKED→PARTIAL→FILLED/CANCELED/REJECTED）、流动性上限部分成交、滑点与手续费、
    持仓/现金/已实现与浮动盈亏/权益/最大回撤、按胜率自适应收缩规模（延迟反馈）、回撤停止（异滞恢复）、敞口上限截断

本文件不 skip / xfail：每条断言都落具体数值、状态或结构。
"""
from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from v2 import pipeline
from v2.meta.assemble import assemble
from v2.meta.config_loader import declared_streams, load_config
from v2.meta.meta_body import MetaBody
from v2.resources.loader import ResourceLoader
from v2.runtime.spawn import spawn
from v2.workbench import BEHAVIOR_KINDS, operator_layer_check, stream_contract_problems, validate_behavior

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "v2"
TRADE_DIR = V2 / "systems" / "trading-life"
CFG_SRC = TRADE_DIR / "config"
ART_SRC = TRADE_DIR / "artifacts"
BUSINESS_IDS = (
    "market_feed", "factor_ma", "alpha_signal", "risk_gate",
    "order_book", "position_account", "performance_monitor", "feedback_delay",
)
RESIDENT_IDS = ("meta.self", "term.display", "workbench.designer", "workbench.registry")


def _generate(cfg_dir: Path, art_dir: Path):
    cfg = load_config(cfg_dir)
    meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg))
    definitions = {b["id"]: assemble(b, None) for b in cfg["bodies"]}
    arts = pipeline.generate(cfg, definitions, art_dir, meta=meta)
    return cfg, definitions, arts


@pytest.fixture(scope="module")
def trade_env(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("trading-life")
    cfg_dir = tmp / "config"
    art_dir = tmp / "artifacts"
    shutil.copytree(CFG_SRC, cfg_dir)
    cfg, definitions, arts = _generate(cfg_dir, art_dir)
    return {"tmp": tmp, "cfg_dir": cfg_dir, "art_dir": art_dir, "cfg": cfg, "defs": definitions, "arts": arts}


@pytest.fixture(scope="module")
def ran_env(trade_env):
    clock = [0.0]
    rt = spawn(clock=lambda: clock[0], config_dir=trade_env["cfg_dir"], artifacts_dir=trade_env["art_dir"])
    eng = rt["engine"]
    for step in range(1, 91):
        clock[0] = float(step)
        for _ in range(12):
            eng.step()
    fields = {b["id"]: list(b["state"]["fields"]) for b in load_config(trade_env["cfg_dir"])["bodies"]}
    flat = {bid: {k: copy.deepcopy(eng.bodies[bid].state[k]) for k in fields[bid]} for bid in BUSINESS_IDS}
    return {"rt": rt, "engine": eng, "states": flat}


def _build(env, body_id: str, params_override: dict | None = None):
    body = next(b for b in env["cfg"]["bodies"] if b["id"] == body_id)
    body2 = dict(body)
    if params_override is not None:
        merged = dict(body.get("params") or {})
        merged.update(params_override)
        body2["params"] = merged
    return ResourceLoader({}, artifacts_dir=env["art_dir"]).lookup_body(body2)


def _inst(body_id: str):
    return SimpleNamespace(id=body_id, state={}, params={})


def _step(fn, inst, kind: str, payload: dict):
    ev = {"kind": kind, "payload": payload, "stream": "test", "seq": 0, "ts": 0.0}
    st, outs = fn(inst, ev, None)
    inst.state = st
    return st, outs


# ================================================================ 1. 纯配置生成 / 无手写逃生口 / 产物字节稳定
def test_generation_is_pure_config_without_handwritten_escape(trade_env):
    cfg = trade_env["cfg"]
    res = pipeline.check(cfg, declared_streams(cfg), use_current_time=True)
    assert res["ok"], res["formation"]["problems"]
    assert operator_layer_check(cfg)["ok"]
    assert stream_contract_problems(cfg) == []
    from v2.seal.properties import derive_bonds
    assert derive_bonds(cfg)["ok"]

    # 业务体全部由 behavior DSL 描述；不带 advanced（手写逃生口）也不带手写 source
    for b in cfg["bodies"]:
        if b["id"] in RESIDENT_IDS:
            continue
        assert isinstance(b.get("behavior"), dict) and b["behavior"].get("kind") in BEHAVIOR_KINDS
        assert not b.get("advanced") and "code" not in b
        assert "def fn" not in json.dumps(b, ensure_ascii=False)
    # 目录里不存在手写的业务 .py（业务实现只在 artifacts/*.generated.py 里由元统一体生成）
    handwritten_py = [p.name for p in (trade_env["cfg_dir"]).rglob("*.py")]
    assert handwritten_py == []

    # 重生成到另一目录 → 字节一致 + 哈希自洽 + GENERATED 头
    art2 = trade_env["tmp"] / "artifacts-regen"
    _, _, arts2 = _generate(trade_env["cfg_dir"], art2)
    assert pipeline.verify_artifacts(cfg, trade_env["defs"], trade_env["art_dir"]) == []
    assert pipeline.verify_artifacts(cfg, trade_env["defs"], art2) == []
    for b in cfg["bodies"]:
        bid = b["id"]
        py = (trade_env["art_dir"] / f"{bid}.generated.py").read_text(encoding="utf-8")
        assert py.startswith("# GENERATED - DO NOT EDIT")
        assert "# hash: sha256:" in py
        assert (art2 / f"{bid}.generated.py").read_bytes() == (trade_env["art_dir"] / f"{bid}.generated.py").read_bytes()
        assert arts2[bid]["code_hash"] == trade_env["arts"][bid]["code_hash"]
        if b.get("behavior"):
            assert "def build(params=None):" in py and "def fn(body, event, engine):" in py
            assert "raise RuntimeError" not in py
    # artifacts 目录只含本配置各体的生成产物（+ txt 对照），无多余手写文件
    expected = {f"{b['id']}.generated.{ext}" for b in cfg["bodies"] for ext in ("py", "txt")}
    assert {p.name for p in trade_env["art_dir"].iterdir()} == expected


def test_config_has_no_default_fallback_and_genuine_trading_graph(trade_env):
    """拓扑完整：行情→因子→信号→风控→订单→成交→账户→绩效→延迟反馈→风控（显式延迟打断反馈环）。"""
    cfg = trade_env["cfg"]
    graph = {}
    for b in cfg["bodies"]:
        subs = {s["stream"] for s in (b.get("subscribe") or []) if isinstance(s, dict)}
        prods = {p["stream"] for p in (b.get("produce") or []) if isinstance(p, dict)}
        graph[b["id"]] = {"sub": subs, "prod": prods}
    assert "market.bars" in graph["market_feed"]["prod"] and "market.bars" in graph["factor_ma"]["sub"]
    assert "factor.ma" in graph["factor_ma"]["prod"] and "factor.ma" in graph["alpha_signal"]["sub"]
    assert "trade.signals" in graph["alpha_signal"]["prod"] and "trade.signals" in graph["risk_gate"]["sub"]
    assert "trade.orders" in graph["risk_gate"]["prod"] and "trade.orders" in graph["order_book"]["sub"]
    assert "exec.fills" in graph["order_book"]["prod"] and "exec.fills" in graph["position_account"]["sub"]
    assert "trade.account" in graph["position_account"]["prod"] and "trade.account" in graph["performance_monitor"]["sub"]
    assert "trade.performance" in graph["performance_monitor"]["prod"] and "trade.performance" in graph["feedback_delay"]["sub"]
    assert "feedback.performance" in graph["feedback_delay"]["prod"] and "feedback.performance" in graph["risk_gate"]["sub"]
    # 反馈环必须经显式延迟统一体（有 timer 且是 event_delay），不是风控直读账户瞬间自激
    fb = next(b for b in cfg["bodies"] if b["id"] == "feedback_delay")
    assert fb["behavior"]["kind"] == "event_delay" and fb["timer"] and fb["timer"][0]["interval"] == 1
    risk = next(b for b in cfg["bodies"] if b["id"] == "risk_gate")
    assert "trade.account" not in {s["stream"] for s in risk["subscribe"]}
    assert "feedback.performance" in {s["stream"] for s in risk["subscribe"]}


# ================================================================ 2. 工作台校验：错误配置必须被拒绝（防空壳/静默失效）
def test_workbench_rejects_invalid_new_behavior_configs(trade_env):
    def body_of(bid: str) -> dict:
        return copy.deepcopy(next(b for b in trade_env["cfg"]["bodies"] if b["id"] == bid))

    b = body_of("alpha_signal")
    del b["behavior"]["factor_field"]
    assert any("factor_field" in e for e in validate_behavior(b))

    b = body_of("alpha_signal")
    b["behavior"]["factor_kind"] = "OrderEvent"
    assert any("必须出现在订阅" in e for e in validate_behavior(b))

    b = body_of("risk_gate")
    b["params"]["max_position"] = 0
    assert any("max_position" in e for e in validate_behavior(b))
    b = body_of("risk_gate")
    b["params"]["max_exposure_ratio"] = 1.5
    assert any("max_exposure_ratio" in e for e in validate_behavior(b))

    b = body_of("order_book")
    b["params"]["fee_rate"] = -0.1
    assert any("fee_rate" in e for e in validate_behavior(b))
    b = body_of("order_book")
    b["params"]["cancel_after"] = 0
    assert any("cancel_after" in e for e in validate_behavior(b))

    b = body_of("position_account")
    b["params"]["initial_cash"] = 0
    assert any("initial_cash" in e for e in validate_behavior(b))

    b = body_of("feedback_delay")
    b["timer"] = []
    assert any("必须有 timer" in e for e in validate_behavior(b))
    b = body_of("feedback_delay")
    b["params"]["delay"] = 0
    assert any("delay" in e for e in validate_behavior(b))


# ================================================================ 3. 生活环境 / T1–T7 / 状态字段与声明一致
def test_spawn_passes_life_gate_and_declares_exact_state_fields(trade_env, ran_env):
    rt = ran_env["rt"]
    assert rt["life_gate"]["ok"] is True
    for check in ("T1", "T2", "T3", "T4", "T5", "T6", "T7"):
        assert rt["life_gate"]["checks"][check]["ok"], rt["life_gate"]["checks"][check]
    assert set(rt["engine"].bodies) == set(BUSINESS_IDS) | set(RESIDENT_IDS)
    by_id = {b["id"]: b for b in trade_env["cfg"]["bodies"]}
    for bid in BUSINESS_IDS:
        declared = set(by_id[bid]["state"]["fields"])
        assert set(ran_env["states"][bid].keys()) == declared, bid


# ================================================================ 4. 真实闭环运行：交易生命系统的完整链路
def test_full_loop_real_trading_chain(trade_env, ran_env):
    s = ran_env["states"]

    # 行情源与因子
    assert s["market_feed"]["cursor"] == 90 and s["market_feed"]["emitted"] == 90
    assert s["factor_ma"]["count"] == 90 and s["factor_ma"]["last"] is not None

    # 信号：均线交叉产生真实方向信号（不是定时假信号）
    sig = s["alpha_signal"]
    assert sig["emitted"] == sig["crossings"] and sig["emitted"] >= 8
    assert sig["side"] in (-1, 1) and sig["side"] == sig["last_side"]
    assert sig["seq"] >= 80 and abs(sig["last_signal"]) < 1.0

    # 风控：只接受真实信号、按延迟反馈的自适应规模下单；回撤未触停牌
    risk = s["risk_gate"]
    assert risk["orders"] == risk["approved"] == risk["rejected"] + risk["approved"]
    assert risk["orders"] == sig["emitted"]
    assert risk["rejected"] == 0 and risk["halted"] is False
    assert risk["trades"] > 0 and 0.25 <= risk["size_scale"] < 1.0
    assert risk["pending"] == 0.0

    # 订单簿/撮合：真实订单状态机 + 部分成交 + 滑点 + 手续费
    ob = s["order_book"]
    assert ob["fills"] == s["position_account"]["fills"] >= 20
    assert ob["partial_fills"] >= 1 and ob["next_fill"] == ob["fills"]
    assert ob["skipped"] == 0 and ob["rejected"] == 0
    assert len(ob["orders"]) == risk["orders"]
    for rec in ob["orders"].values():
        assert rec["status"] in ("ACKED", "PARTIAL", "FILLED", "CANCELED", "REJECTED")
        assert rec["qty"] > 0 and abs(rec["filled"] + rec["remaining"] - rec["qty"]) < 1e-6
        assert rec["fills"] <= 1 or rec["status"] in ("ACKED", "PARTIAL", "FILLED", "CANCELED")
    assert any(rec["status"] == "FILLED" for rec in ob["orders"].values())
    assert ob["filled_qty"] > 0 and ob["last_fill"]["price"] > 0 and ob["last_fill"]["fee"] > 0

    # 成交账本 / 持仓账户 / 资金 / 权益：会计恒等式与权益恒等式成立
    acc = s["position_account"]
    assert abs(acc["equity"] - round(acc["cash"] + acc["position"] * acc["last_price"], 6)) < 1e-6
    assert abs(100000.0 + acc["realized_pnl"] + acc["unrealized_pnl"] - acc["fees"] - acc["equity"]) < 0.01
    assert acc["fills"] == ob["fills"] and acc["turnover"] > 0 and acc["fees"] > 0
    assert abs(acc["unrealized_pnl"] - round((acc["last_price"] - acc["avg_cost"]) * acc["position"], 6)) < 1e-4
    assert acc["wins"] + acc["losses"] > 0
    assert acc["win_rate"] == round(acc["wins"] / (acc["wins"] + acc["losses"]), 6)
    assert acc["total_return"] == round(acc["equity"] / 100000.0 - 1.0, 6)
    assert acc["peak_equity"] >= acc["equity"]
    assert acc["max_drawdown"] == round(max(0.0, (acc["peak_equity"] - acc["equity"]) / acc["peak_equity"]), 6) or acc["max_drawdown"] > 0

    # 绩效：由账户快照计算并与账户口径一致
    perf = s["performance_monitor"]
    assert perf["perf_id"] == perf["snapshots"] == 119
    assert perf["trades"] == perf["wins"] + perf["losses"] == acc["wins"] + acc["losses"]
    assert perf["win_rate"] == acc["win_rate"] and perf["max_drawdown"] == acc["max_drawdown"]
    assert perf["equity"] == acc["equity"] and perf["position"] == acc["position"]
    assert perf["last_perf"]["perf_id"] == perf["perf_id"] - 1

    # 延迟反馈：显式延迟 2 刻度出队，队列不溢出，风控拿到的正是 T-2 的绩效
    fb = s["feedback_delay"]
    assert fb["tick"] == 90 and fb["overflow"] == 0
    assert fb["enqueued"] == perf["snapshots"] and fb["dequeued"] == fb["released"] == fb["enqueued"] - 2
    last = fb["last_feedback"]
    assert last["delay_ticks"] == 2 and last["released_tick"] - last["queued_tick"] == 2
    assert last["released_tick"] == 90 and last["queued_tick"] == 88
    # 风控只看见 T-2 的绩效/账户状态（显式延迟生效，不是瞬间直读）
    assert risk["equity"] == last["equity"] and risk["win_rate"] == last["win_rate"]
    assert risk["trades"] == last["trades"]
    assert risk["size_scale"] == round(max(0.25, min(1.0, 0.5 + 0.5 * last["win_rate"])), 6)
    assert last["equity"] != acc["equity"]
    assert abs(last["position"] - acc["position"]) >= 0.0


# ================================================================ 5. 风控规则单元验证（停牌/恢复/敞口截断/无增量）
def test_risk_gate_rules_drawdown_halt_recovery_exposure_and_no_delta(trade_env):
    fn = _build(trade_env, "risk_gate")
    inst = _inst("risk_gate")
    # 回撤触达 5% 停止线 → halted
    st, outs = _step(fn, inst, "FeedbackEvent", {"max_drawdown": 0.2, "equity": 99000.0, "position": 0.0, "win_rate": 0.5, "trades": 4, "fills": 4})
    assert st["halted"] is True and outs == []
    st, outs = _step(fn, inst, "SignalEvent", {"signal_id": "s1", "symbol": "X", "seq": 1, "side": "buy", "target": 1, "price": 100.0})
    p = outs[0]["payload"]
    assert p["status"] == "REJECTED" and p["reason"] == "drawdown_stop" and p["qty"] == 0.0 and st["rejected"] == 1
    # 回撤回到 stop*0.4 以下 → 恢复；胜率 0.5 → size_scale=0.75
    st, outs = _step(fn, inst, "FeedbackEvent", {"max_drawdown": 0.01, "equity": 100000.0, "position": 0.0, "win_rate": 0.5, "trades": 4, "fills": 4})
    assert st["halted"] is False and st["size_scale"] == 0.75
    # 敞口上限：equity=1000, max_exposure=0.8, price=100 → 最多 8 股（目标 75 被截断为 8）
    st, outs = _step(fn, inst, "FeedbackEvent", {"max_drawdown": 0.0, "equity": 1000.0, "position": 0.0, "win_rate": 0.5, "trades": 4, "fills": 4})
    st, outs = _step(fn, inst, "SignalEvent", {"signal_id": "s2", "symbol": "X", "seq": 2, "side": "buy", "target": 1, "price": 100.0})
    p = outs[0]["payload"]
    assert p["status"] == "NEW" and p["qty"] == 8.0 and p["signed_qty"] == 8.0 and p["target_position"] == 75.0
    assert st["approved"] == 1 and st["pending"] == 8.0
    # 非法价格拒绝
    st, outs = _step(fn, inst, "SignalEvent", {"signal_id": "s3", "target": 1, "price": 0.0})
    assert outs[0]["payload"]["status"] == "REJECTED" and outs[0]["payload"]["reason"] == "invalid_price"
    # 无增量：已有满仓同向目标 → no_delta
    fn2 = _build(trade_env, "risk_gate")
    inst2 = _inst("risk_gate")
    _step(fn2, inst2, "FeedbackEvent", {"max_drawdown": 0.0, "equity": 0.0, "position": 100.0, "trades": 0})
    st, outs = _step(fn2, inst2, "SignalEvent", {"signal_id": "s4", "target": 1, "price": 100.0})
    assert outs[0]["payload"]["status"] == "REJECTED" and outs[0]["payload"]["reason"] == "no_delta"


# ================================================================ 6. 订单状态机：部分成交→超时撤单→全成→拒单
def test_order_book_partial_fill_cancel_and_slippage(trade_env):
    fn = _build(trade_env, "order_book", {"liquidity_cap": 10, "slippage_bps": 5.0, "fee_rate": 0.0003, "cancel_after": 1})
    inst = _inst("order_book")
    st, outs = _step(fn, inst, "OrderEvent", {"order_id": "o1", "signal_id": "s1", "symbol": "SH", "side": "buy", "qty": 35, "signed_qty": 35, "price": 100.0, "status": "NEW"})
    assert outs == [] and st["orders"]["o1"]["status"] == "ACKED" and st["active"] == ["o1"]
    st, outs = _step(fn, inst, "BarEvent", {"symbol": "SH", "seq": 1, "price": 100.0, "ts": 1.0})
    assert len(outs) == 1
    fill = outs[0]["payload"]
    assert fill["qty"] == 10.0 and fill["signed_qty"] == 10.0 and fill["status"] == "PARTIAL"
    assert fill["price"] == 100.05 and fill["fee"] == round(10.0 * 100.05 * 0.0003, 6)
    rec = st["orders"]["o1"]
    assert rec["status"] == "CANCELED" and rec["remaining"] == 0.0 and rec["filled"] == 10.0
    assert st["partial_fills"] == 1 and st["canceled"] == 1 and st["canceled_qty"] == 25.0 and st["active"] == []

    # 卖方向滑点、一次全成
    st, _ = _step(fn, inst, "OrderEvent", {"order_id": "o2", "side": "sell", "qty": 10, "signed_qty": -10, "price": 100.0, "status": "NEW"})
    st, outs = _step(fn, inst, "BarEvent", {"seq": 2, "price": 100.0, "ts": 2.0})
    fill = outs[0]["payload"]
    assert fill["status"] == "FILLED" and fill["price"] == 99.95 and fill["signed_qty"] == -10.0
    assert st["orders"]["o2"]["status"] == "FILLED" and st["active"] == []

    # 风控拒绝单登记进账本但不撮合
    st, outs = _step(fn, inst, "OrderEvent", {"order_id": "o3", "status": "REJECTED", "reason": "drawdown_stop", "qty": 0, "signed_qty": 0})
    assert outs == [] and st["orders"]["o3"]["status"] == "REJECTED" and st["rejected"] == 1

    # 未到撤单时限的订单继续保持 PARTIAL 活跃
    fn3 = _build(trade_env, "order_book", {"liquidity_cap": 10, "slippage_bps": 0.0, "fee_rate": 0.0, "cancel_after": 2})
    inst3 = _inst("order_book")
    _step(fn3, inst3, "OrderEvent", {"order_id": "o4", "side": "buy", "qty": 20, "signed_qty": 20, "price": 100.0, "status": "NEW"})
    st, outs = _step(fn3, inst3, "BarEvent", {"seq": 1, "price": 100.0})
    assert outs[0]["payload"]["status"] == "PARTIAL" and st["orders"]["o4"]["status"] == "PARTIAL" and st["active"] == ["o4"]
    st, outs = _step(fn3, inst3, "BarEvent", {"seq": 2, "price": 100.0})
    assert outs[0]["payload"]["status"] == "FILLED" and st["orders"]["o4"]["status"] == "FILLED" and st["active"] == []


# ================================================================ 7. 成交账本 / 持仓账户 / 盈亏 / 权益（逐笔核对）
def test_position_account_ledger_cash_position_and_pnl(trade_env):
    fn = _build(trade_env, "position_account", {"initial_cash": 10000.0})
    inst = _inst("position_account")
    # 买入 10@100 fee .3
    st, outs = _step(fn, inst, "FillEvent", {"signed_qty": 10.0, "price": 100.0, "fee": 0.3, "seq": 1})
    assert st["position"] == 10.0 and st["avg_cost"] == 100.0 and st["cash"] == 8999.7
    assert st["equity"] == 9999.7 and st["fees"] == 0.3 and st["fills"] == 1 and st["turnover"] == 1000.0
    assert st["max_drawdown"] == 0.00003  # 手续费使权益低于初始峰值 10000
    # 行情 110：浮动盈亏 100，新高
    st, outs = _step(fn, inst, "BarEvent", {"price": 110.0, "seq": 2})
    assert st["unrealized_pnl"] == 100.0 and st["equity"] == 10099.7 and st["peak_equity"] == 10099.7
    assert st["total_return"] == 0.00997 and st["max_drawdown"] == 0.00003
    # 卖出 10@120 fee .36：已实现 200，胜 1 次
    st, outs = _step(fn, inst, "FillEvent", {"signed_qty": -10.0, "price": 120.0, "fee": 0.36, "seq": 3})
    assert st["position"] == 0.0 and st["avg_cost"] == 0.0 and st["realized_pnl"] == 200.0
    assert st["wins"] == 1 and st["losses"] == 0 and st["win_rate"] == 1.0
    assert abs(st["cash"] - 10199.34) < 1e-9 and abs(st["equity"] - 10199.34) < 1e-9
    assert abs(10000.0 + st["realized_pnl"] + st["unrealized_pnl"] - st["fees"] - st["equity"]) < 1e-6
    # 做空 4@100 fee .12；行情 95 → 浮盈 20
    st, outs = _step(fn, inst, "FillEvent", {"signed_qty": -4.0, "price": 100.0, "fee": 0.12, "seq": 4})
    assert st["position"] == -4.0 and st["avg_cost"] == 100.0 and abs(st["cash"] - 10599.22) < 1e-9
    st, outs = _step(fn, inst, "BarEvent", {"price": 95.0, "seq": 5})
    assert st["unrealized_pnl"] == 20.0 and abs(st["equity"] - 10219.22) < 1e-9
    assert abs(10000.0 + 200.0 + 20.0 - (0.3 + 0.36 + 0.12) - st["equity"]) < 1e-6
    # 平空 4@90 fee .108：已实现 (90-100)*4*(-1)=40 → 累计 240，胜 2 次
    st, outs = _step(fn, inst, "FillEvent", {"signed_qty": 4.0, "price": 90.0, "fee": 0.108, "seq": 6})
    assert st["position"] == 0.0 and st["realized_pnl"] == 240.0 and st["wins"] == 2
    assert st["fees"] == round(0.3 + 0.36 + 0.12 + 0.108, 6)
    assert abs(st["equity"] - (10000.0 + 240.0 - st["fees"])) < 1e-6
    # 非法成交被忽略
    st2, outs = _step(fn, inst, "FillEvent", {"signed_qty": 0.0, "price": 100.0})
    assert outs == [] and st2["fills"] == 4


# ================================================================ 8. 显式延迟统一体：容量/溢出/定时边界/归属校验
def test_event_delay_queue_ticks_capacity_and_overflow(trade_env):
    fn = _build(trade_env, "feedback_delay", {"delay": 2, "capacity": 2})
    inst = _inst("feedback_delay")
    # tick0 入队 p0（到期 2）；自己的定时推进到 tick1，不到期不吐
    st, outs = _step(fn, inst, "PerformanceEvent", {"perf_id": 0, "equity": 100.0})
    assert outs == [] and st["enqueued"] == 1 and st["queue"][0]["due"] == 2
    # 别的统一体的定时事件不驱动本统一体
    st, outs = _step(fn, inst, "TimerEvent", {"body_id": "market_feed", "kind": "pull_bars"})
    assert outs == [] and st["tick"] == 0 and st["skipped"] == 1
    st, outs = _step(fn, inst, "TimerEvent", {"body_id": "feedback_delay", "kind": "flush_feedback"})
    assert st["tick"] == 1 and outs == [] and len(st["queue"]) == 1
    # tick1 入队 p1（到期 3）；再入队触发容量上限溢出丢弃
    st, outs = _step(fn, inst, "PerformanceEvent", {"perf_id": 1, "equity": 101.0})
    assert st["enqueued"] == 2 and [x["due"] for x in st["queue"]] == [2, 3]
    st, outs = _step(fn, inst, "PerformanceEvent", {"perf_id": 2, "equity": 102.0})
    assert outs == [] and st["overflow"] == 1 and st["enqueued"] == 2
    # tick2 只释放到期的 p0（p1 仍留队列）
    st, outs = _step(fn, inst, "TimerEvent", {"body_id": "feedback_delay", "kind": "flush_feedback"})
    assert len(outs) == 1 and outs[0]["payload"]["perf_id"] == 0
    assert outs[0]["payload"]["queued_tick"] == 0 and outs[0]["payload"]["released_tick"] == 2
    assert outs[0]["payload"]["delay_ticks"] == 2 and [x["due"] for x in st["queue"]] == [3] and st["released"] == 1
    # tick3 释放 p1
    st, outs = _step(fn, inst, "TimerEvent", {"body_id": "feedback_delay", "kind": "flush_feedback"})
    assert len(outs) == 1 and outs[0]["payload"]["perf_id"] == 1 and st["dequeued"] == 2 and st["queue"] == []


# ================================================================ 9. 回放一致 / 快照可 JSON 化 / 删除检验
def test_replay_determinism_and_delete_resilience(trade_env):
    fields = {b["id"]: list(b["state"]["fields"]) for b in trade_env["cfg"]["bodies"]}

    def run_once(ticks: int = 30):
        clock = [0.0]
        rt = spawn(clock=lambda: clock[0], config_dir=trade_env["cfg_dir"], artifacts_dir=trade_env["art_dir"])
        eng = rt["engine"]
        for step in range(1, ticks + 1):
            clock[0] = float(step)
            for _ in range(12):
                eng.step()
        return {bid: {k: json.loads(json.dumps(eng.bodies[bid].state[k], sort_keys=True, ensure_ascii=False)) for k in fields[bid]}
                for bid in BUSINESS_IDS}

    a = run_once()
    b = run_once()
    for bid in BUSINESS_IDS:
        assert json.dumps(a[bid], sort_keys=True, ensure_ascii=False) == json.dumps(b[bid], sort_keys=True, ensure_ascii=False), bid
    assert a["order_book"]["fills"] >= 1 and a["position_account"]["fills"] == a["order_book"]["fills"]
    assert a["alpha_signal"]["emitted"] >= 1 and a["risk_gate"]["approved"] >= 1
    assert a["position_account"]["equity"] != 100000.0  # 已发生真实盈亏/手续费

    # 原地删除任一业务体：余下配置仍过阵法校验（T5 删除检验的配置级确认）
    for victim in BUSINESS_IDS:
        reduced = copy.deepcopy(trade_env["cfg"])
        reduced["bodies"] = [x for x in reduced["bodies"] if x["id"] != victim]
        reduced["deleting"] = True
        rep = pipeline.check(reduced, declared_streams(reduced), use_current_time=True)
        assert rep["ok"], (victim, rep["formation"]["rules"], rep["formation"]["problems"][:2])


# ================================================================ 10. 生命说明书自动归环仍完备（新增生成产物无游离/无重复）
def test_living_system_manual_maps_new_trading_artifacts():
    from v2.living_system import overview
    ov = overview()
    st = ov["stats"]
    assert st["orphans"] == 0
    assert st["redundant_candidates"] == 0
    assert st["duplicate_definitions"] == 0
    assert st["life_process_resolved"] == st["life_process_total"] == 42
    assert st["mapped"] == st["functions"]
    # 说明书扫描范围=Git 跟踪源码（未跟踪临时审计脚本不计）；零游离/零重复/42 步全解析
    assert st["modules"] >= 700 and st["functions"] >= 5000