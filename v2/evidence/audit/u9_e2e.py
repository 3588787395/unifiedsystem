"""U9/U12 端到端：真实引擎 → 元统一体 → 画布图元（红框/黄框/红线/测试点）。

不手工喂 six、不手工塞异常：让引擎真跑，把 _anomaly_of 的**真实返回值**随
BodyObservation 投给元统一体，再从渲染帧里取图元断言颜色与文案。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, ".")

from v2.cli import _anomaly_of  # noqa: E402
from v2.meta.config_loader import load_config  # noqa: E402
from v2.runtime.spawn import spawn  # noqa: E402


def build(clock_value: float):
    rt = spawn(clock=lambda: clock_value)
    meta, engine = rt["meta"], rt["engine"]
    meta.projection = load_config(Path("v2/config"))
    # 配置必须真的投给元统一体（否则详情面板无「配置来源」，也不能假装知道）
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", meta.projection, clock_value))
    engine.deliver()
    return meta, engine


def feed(meta, engine, counters, now, watch):
    for bid, inst in engine.bodies.items():
        engine.counters[bid] = counters.get(bid, {"in": 0, "out": 0})
        anomaly = _anomaly_of(bid, inst, engine, now, watch.setdefault(bid, {}))
        engine.publish(
            "engine.runtime",
            engine._envelope(
                "State",
                "BodyObservation",
                "engine",
                {"body_id": bid, "snapshot": "{}", "events": [], "anomaly": anomaly},
                now,
            ),
        )
    engine.deliver()  # 投递到总线后必须真的送达（publish 只入队）


def prims(meta):
    out = []
    while True:
        state, events = meta.fn(meta, {"kind": "TimerEvent", "payload": {"kind": "autovalidate"}}, None) if False else (None, None)
        break
    return meta._primitives()


def by_id(meta, prefix):
    return [p for p in meta._primitives() if p["id"].startswith(prefix)]


def one(meta, pid):
    found = [p for p in meta._primitives() if p["id"] == pid]
    return found[0] if found else None


fails = []


def check(label, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  [{detail}]" if detail else ""))
    if not ok:
        fails.append(label)


# ---- 场景 A：错误（有输入无输出，持续 > 3s）→ 红框 + 红色异常文字
meta, engine = build(0.0)
watch: dict = {}
feed(meta, engine, {"calc.ma20": {"in": 9, "out": 0}}, 0.0, watch)
feed(meta, engine, {"calc.ma20": {"in": 9, "out": 0}}, 5.0, watch)
box = one(meta, "card.calc.ma20.anomaly.box")
text = one(meta, "card.calc.ma20.anomaly.text")
check("[错误] 出现异常框", box is not None, "card.calc.ma20.anomaly.box")
check("[错误] 框为红 #e74c3c", box and box.get("stroke") == "#e74c3c", str(box and box.get("stroke")))
check("[错误] 文案含严重度与规则", text and "错误" in text.get("text", "") and ("无输出" in text.get("text", "") or "持续" in text.get("text", "")), text and text.get("text"))

# 详情面板五项（v18.0 §6.2）
detail = meta.detail_for("calc.ma20")["lines"]
keys = [row["k"] for row in detail]
check("[详情] 五项齐备", all(k in keys for k in ("异常原因", "持续多久", "最近输入", "最近输出", "建议检查")), str(keys))

# ---- 场景 B：警告（定时空转）→ 黄框
# src.bars 配了 state，必须给它非空 state 才能只测判据 2（否则 4 也命中，错误压过警告）。
meta, engine = build(0.0)
engine.bodies["src.bars"].state = {"bars": []}
watch = {}
feed(meta, engine, {"src.bars": {"in": 0, "out": 0}}, 0.0, watch)
feed(meta, engine, {"src.bars": {"in": 0, "out": 0}}, 6.0, watch)
box = one(meta, "card.src.bars.anomaly.box")
text = one(meta, "card.src.bars.anomaly.text")
check("[警告] 出现异常框", box is not None)
check("[警告] 框为黄 #e0b341", box and box.get("stroke") == "#e0b341", str(box and box.get("stroke")))
check("[警告] 文案 = 警告", text and "警告" in text.get("text", ""), text and text.get("text"))

# ---- 场景 C：断流 → 连线标红
# 真实成因不是「临时退订」（总线没有退订 API，也不该为测试加一个）：
# 而是**配置了就没人订阅**。这里建一个真实的第六个统一体：产出 method.orphan，无人订阅。
meta, engine = build(0.0)
from v2.runtime.spawn import BusinessInstance  # noqa: E402

engine.bus.declare({"name": "method.orphan", "schema": "S", "payloadSemantics": "snapshot", "backpressure": "block"})
orphan_def = {
    "id": "method.orphan",
    "fn": "resource.orphan",
    "ui": {"title": True},
    "state": {"schema": "s", "version": "1.0.0"},
    "produce": {"streams": [{"stream": "method.orphan"}]},
    "subscribe": {"streams": [{"stream": "market.bars"}]},
    "version": "1.0.0",
}
inst = BusinessInstance(orphan_def)
inst.state = {"n": 0}
engine.add_body(inst)
engine.bus.subscribe("method.orphan", "market.bars")
engine.bodies["src.bars"].state = {"bars": []}
cfg = meta.projection
cfg["bodies"].append({"id": "method.orphan", "role": "孤儿产出", "fn": "resource.orphan", "state": {"schema": "s", "version": "1.0.0"},
                      "produce": [{"stream": "method.orphan"}], "subscribe": [{"stream": "market.bars"}], "ui": {"title": True},
                      "pos": {"x": 900, "y": 200, "slot": 2}})
engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", cfg, 0.0))
engine.deliver()
subs = engine.bus.subscribers("method.orphan")
feed(meta, engine, {"method.orphan": {"in": 3, "out": 5}, "src.bars": {"in": 1, "out": 1}}, 1.0, {})
links = [p for p in meta._primitives() if p["id"].startswith(("link.", "broken."))]
red = [p for p in links if p.get("stroke") == "#e74c3c"]
check("[流断开] 孤儿流无订阅者", subs == [], str(subs))
check("[流断开] 存在红色断流标记", bool(red), f"links={len(links)} red={[p['id'] for p in red][:4]}")
broken_text = [p for p in meta._primitives() if p["id"].endswith("broken.method.orphan->method.orphan.text")]
check("[流断开] 标记写出流名", bool(broken_text) and "method.orphan" in broken_text[0].get("text", ""), broken_text[0].get("text") if broken_text else "缺失")

# ---- 场景 D：无异常 → 无异常框（不误报 meta.self）
meta, engine = build(1.0)
feed(meta, engine, {"meta.self": {"in": 50, "out": 50}}, 1.0, {})
anos = [p for p in meta._primitives() if ".anomaly." in p["id"]]
check("[无异常] meta.self 不挂异常框（U11）", not [p for p in anos if "meta.self" in p["id"]], str([p["id"] for p in anos if "meta.self" in p["id"]]))

print()
print(f"结果: {'全部通过' if not fails else '失败 ' + str(len(fails))}")
sys.exit(0 if not fails else 1)
