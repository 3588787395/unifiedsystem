"""活画布截图（U10–U13 视觉证据）：真实服务 + 真实引擎 + 真实时钟，制造真实故障。

不是静态图、不是假数据：注入的故障都来自 `_anomaly_of` 对真实计数器/真实定时器堆/
真实 C3 证据的判定，画布只是照它上色。人一眼要能看见红框、黄框、红虚线断口。
"""
from __future__ import annotations

import asyncio
import json
import sys
import threading
import time
from pathlib import Path

from playwright.async_api import async_playwright

sys.path.insert(0, ".")

from v2.cli import _anomaly_of  # noqa: E402
from v2.meta.config_loader import load_config  # noqa: E402
from v2.runtime.spawn import spawn  # noqa: E402
from v2.terminal.server import ExportSink, TerminalServer  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "evidence" / "stage1" / "canvas-anomaly.png"
HOLD = 4.0  # 判据 1/2/6 都要「持续」才成立，真实时钟至少跑满 4s


def settle(engine, rounds: int = 4) -> None:
    """把排队的帧推到底：deliver() 只消费本批，元统一体新产出的帧在下一批。"""
    for _ in range(rounds):
        if not engine.deliver():
            break


def pump(engine, _meta, counters, seconds=6.0):
    """真实时钟循环：每 0.2s 采一次真实计数器 → 真判据 → 投给元统一体 → 引擎投递 →
    元统一体产出的 RenderFrame 真正送达 term.display（否则终端收不到帧，画布就是空的）。"""
    watch: dict = {}
    deadline = time.time() + seconds
    while time.time() < deadline:
        now = engine.clock()
        engine.counters.update({bid: dict(v) for bid, v in counters.items()})
        for bid, inst in list(engine.bodies.items()):
            engine.counters.setdefault(bid, {"in": 0, "out": 0})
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
        settle(engine)
        engine.step()
        settle(engine)
        time.sleep(0.2)


def run_scenario() -> tuple[TerminalServer, object, object]:
    rt = spawn(clock=time.time)
    meta, engine = rt["meta"], rt["engine"]
    meta.projection = load_config(Path("v2/config"))
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", meta.projection, time.time()))
    engine.deliver()
    settle(engine)

    # 真实故障：一个纯孤儿产出体（有输出、无人订阅）→ 判据 3 断流。
    # 复用已经是真实装配产物的 fn（不手搓一个假实例），只给它一个新的 id 与孤儿产出流。
    from v2.meta.assemble import BodyInstance, assemble  # noqa: E402
    from v2.meta.resolver import Resolver  # noqa: E402
    from v2.resources.loader import ResourceLoader  # noqa: E402

    engine.bus.declare({"name": "method.orphan", "schema": "S", "payloadSemantics": "snapshot", "backpressure": "block"})
    template = next(i for i in rt["instances"] if i.id == "src.bars")
    fn = template.fn
    orphan_def = {
        "id": "method.orphan", "fn": "resource.src_bars", "version": "1.0.0",
        "ui": {"title": True}, "state": {"schema": "s", "version": "1.0.0"},
        "produce": {"streams": [{"stream": "method.orphan"}]},
        "subscribe": {"streams": [{"stream": "market.bars"}]},
    }
    orphan = BodyInstance(definition=orphan_def, fn=fn, state={"bars": []})
    engine.add_body(orphan)
    engine.bus.subscribe("method.orphan", "market.bars")
    cfg = meta.projection
    cfg["bodies"].append({
        "id": "method.orphan", "role": "孤儿产出", "fn": "resource.src_bars",
        "state": {"schema": "s", "version": "1.0.0"},
        "produce": [{"stream": "method.orphan"}], "subscribe": [{"stream": "market.bars"}],
        "ui": {"title": True}, "pos": {"x": 940, "y": 380, "slot": 2},
    })
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", cfg, time.time()))
    engine.deliver()
    settle(engine)

    # 真实计数器：calc.ma20 有进无出（判据 1）；sink.factor 空 state（判据 4）；C3 失败（判据 5）
    engine.bodies["sink.factor"].state = {}
    engine.bodies["src.bars"].state = {"bars": []}
    meta.state["证据"]["calc.ma20"] = {"six": {"C1_产物存在": True, "C2_哈希一致": True, "C3_测试通过": False}}
    counters = {
        "src.bars": {"in": 0, "out": 0},  # 定时在跑（pull_bars）但输入=0 → 判据 2（警告/黄框）
        "calc.ma20": {"in": 26, "out": 0},  # 有进无出 → 判据 1（错误/红框）
        "sink.factor": {"in": 0, "out": 0},
        "meta.self": {"in": 60, "out": 61},
        "term.display": {"in": 100, "out": 0},
        "method.orphan": {"in": 9, "out": 9},  # 有输出、无订阅 → 判据 3（断流）
    }

    sink = rt["sink"]
    sink.bind_source(meta)  # 数据源就是元统一体本身：首屏快照与详情面板都向它真实取数
    server = TerminalServer(sink, host="127.0.0.1", port=8799)
    server.start()
    threading.Thread(target=pump, args=(engine, meta, counters, HOLD + 3), daemon=True).start()
    return server, meta, engine


async def shot(server: TerminalServer, meta, engine) -> int:
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 1600, "height": 900})
        # 静态文件由 SimpleHTTPRequestHandler 直接发，带上缓存头；这里强制不吃缓存，
        # 否则改完 terminal.js 看到的还是旧行为（会伪造出「点击面板没接」的假象）。
        await page.route("**/*", lambda route: route.continue_(headers={**route.request.headers, "Cache-Control": "no-cache"}))
        await page.goto(server.url(), wait_until="load")
        await page.wait_for_timeout(int((HOLD + 1.5) * 1000))
        hud = await page.inner_text("#hud")
        OUT.parent.mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=str(OUT))
        # 点开一张异常卡：canvas 不是 DOM，按图元坐标点击，再读真实详情面板
        prims = meta._primitives()
        card = next(p for p in prims if p["id"] == "card.calc.ma20.title")
        x, y = int(card["x"] + 20), int(card["y"] + 6)
        await page.mouse.click(x, y)
        await page.wait_for_timeout(800)
        panel_count = await page.locator("#panel").count()
        visible = await page.evaluate("() => getComputedStyle(document.getElementById('panel')).display")
        panel = await page.inner_text("#panel-body") if panel_count else ""
        await page.screenshot(path=str(OUT.with_name("canvas-anomaly-detail.png")))
        print("HUD:", hud)
        print("PANEL display:", visible)
        print("PANEL:", " | ".join(panel.splitlines()[:16]))

        # 点断流红虚线杆：验证「连线/异常红框」点击面板真能打开（U9 补口）
        # 注意：杆的起点压在 method.orphan 卡框内（卡优先命中），要点卡片外的那一段
        stub = next(p for p in prims if p["id"] == "broken.method.orphan->method.orphan")
        await page.mouse.click(int(stub["x"] + 25), int(stub["y"] + 2))
        await page.wait_for_timeout(600)
        link_panel = await page.inner_text("#panel-body")
        await page.screenshot(path=str(OUT.with_name("canvas-broken-link-detail.png")))
        print("断流面板:", " | ".join(link_panel.splitlines()[:10]))
        has_broken_panel = "broken.method.orphan" in link_panel
        print("断流点击面板可见:", has_broken_panel)

        # 断言：图上必须真的出现「红框 + 黄框 + 断流」三件，否则这张图不算证据
        got = {
            "红框错误": any(p["id"].endswith(".anomaly.box") and p["stroke"] == "#e74c3c" for p in prims),
            "黄框警告": any(p["id"].endswith(".anomaly.box") and p["stroke"] == "#e0b341" for p in prims),
            "断流红": any(p["id"].startswith("broken.") for p in prims),
            "图元数": len(prims),
        }
        print("EVIDENCE:", got)
        boxes = [(p["id"], p.get("stroke")) for p in prims if p["id"].endswith(".anomaly.box")]
        print("异常框:", boxes)
        for p in prims:
            if p["id"].endswith((".anomaly.box", ".anomaly.text")) or p["id"].startswith("broken"):
                print("  图元", json.dumps({k: p.get(k) for k in ("id", "x", "y", "w", "h", "text", "stroke", "color") if k in p}, ensure_ascii=False))
        print("SHOT:", OUT)
        await browser.close()
    return 0 if all((got["红框错误"], got["黄框警告"], got["断流红"], has_broken_panel)) else 1


def main() -> int:
    server, meta, engine = run_scenario()
    try:
        return asyncio.run(shot(server, meta, engine))
    finally:
        server.stop()


if __name__ == "__main__":
    raise SystemExit(main())
