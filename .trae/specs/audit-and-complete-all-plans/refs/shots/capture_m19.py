# -*- coding: utf-8 -*-
"""任务 19 场动态数值层终采 v3（自包含模型＝capture_m18.py v3 模板）。

修订史（本文件即取证记录）：
- v1：--disable-gpu 软件渲染拖垮帧管线 → rAF 停滞 → Playwright click 稳定性门禁
  超时（#btn-legend 卡 waiting-for-stable）。已废弃。
- v2：浏览器启动对齐 m18（channel="msedge" 零自定义参数）→ raf-health=raf-ok 根因确认；
  交互改 evaluate 调真实应用函数。新失败：#tooltip clip 越界——page.screenshot 的
  clip 是视口坐标系，而 RECT_JS 加了 scrollX/Y；且 clean.hotspot 卡在折叠线下方时
  placeTooltip（app.js:3889 只钳底部≥8）把 tooltip 放到视口外。
- v3：RECT_JS 改纯视口坐标（fixed 元素 #legend/.tooltip 本就视口锚定）；
  每个非 fixed 目标先 scrollIntoView(center) 再测再截；clip 四边钳制视口内。

覆盖 12 行翻转的视觉面：
- m19-00 工作台全景（卡片漂移/热点光晕/引力辉光全量运行态）
- m19-01 顶栏 #field-mode（F-DYN-10 模式切换控件，backtest 默认）
- m19-02 图例场动态段（V-DYN-01/02/06/07/F-DYN-04/08 五色块）
- m19-04 卡片 tooltip tt-field 行（场值/热点/引力/通过率/压力/惯性/折叠）
- m19-03 clean.hotspot 卡片（V-DYN-01 热点暖晕 --fd-hot＋F-DYN-04 引力内晕 --fd-g）
- m19-05/06 漂移双帧（V-OP-07/F-DYN-07：同卡 ~0.7s 间隔，rect 差值记 JSONL）
- m19-07 主画布粒子（V-DYN-02/07：SVG circle.particle 沿真实事件流路径）
- m19-08/09 live 模式（F-DYN-10：applyFieldMode 真实路径切换，--fd-dur 前后值记 JSONL）

诚实披露（记 JSONL）：默认演示 DSL 通过率 1.0 → 折叠压力 0.45<0.55 阈值，
.field-fold 0 张（涌现数据依赖，见矩阵勘误 9）；outflow 1.0 粒子不减速。
"""
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime

from playwright.sync_api import sync_playwright

EDGE_PATH = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
OUTDIR = os.path.join(HERE, "2026-11-21")
LOG_PATH = os.path.join(OUTDIR, "capture-log-m19.jsonl")
PORT = 8766
BASE = "http://127.0.0.1:%d" % PORT

HOTSPOT_SEL = '#columns .card[data-card="clean.hotspot"]'

# 纯视口坐标：page.screenshot(clip=) 与 .tooltip/.overlay(position:fixed) 均视口系
RECT_JS = """() => {
  const el = document.querySelector(%r);
  if (!el) return null;
  const r = el.getBoundingClientRect();
  return {x: r.x, y: r.y, w: r.width, h: r.height};
}"""

SCROLL_INTO_VIEW_JS = """() => {
  const el = document.querySelector(%r);
  if (!el) return "missing";
  el.scrollIntoView({block: "center", inline: "center"});
  return "ok";
}"""

EVIDENCE_JS = """() => {
  const cardEl = document.querySelector(%r);
  const cs = cardEl ? getComputedStyle(cardEl) : null;
  return {
    mode: state.field.mode,
    override: state.field.modeOverride,
    scrollY: window.scrollY,
    glow: state.field.glow,
    glowCard: state.field.glowCard,
    hotspot: state.field.cards["clean.hotspot"] || null,
    candidate: state.field.cards["pool.candidate"] || null,
    resident: state.field.cards["pool.resident"] || null,
    foldCount: document.querySelectorAll("#columns .card.field-fold").length,
    particleCount: document.querySelectorAll("circle.particle").length,
    particleSample: (function () {
      const ps = document.querySelectorAll("circle.particle");
      const out = [];
      for (let i = 0; i < ps.length && i < 3; i += 1) {
        out.push([Math.round(parseFloat(ps[i].getAttribute("cx") || 0) * 10) / 10,
                  Math.round(parseFloat(ps[i].getAttribute("cy") || 0) * 10) / 10]);
      }
      return out;
    })(),
    fieldModeSelect: !!document.querySelector("#field-mode"),
    fdHot: cs ? cs.getPropertyValue("--fd-hot").trim() : null,
    fdG: cs ? cs.getPropertyValue("--fd-g").trim() : null,
    fdAx: cs ? cs.getPropertyValue("--fd-ax").trim() : null,
    fdAy: cs ? cs.getPropertyValue("--fd-ay").trim() : null,
    fdDur: cs ? cs.getPropertyValue("--fd-dur").trim() : null,
  };
}""" % HOTSPOT_SEL

RECT_CARD_JS = """() => {
  const el = document.querySelector(%r);
  if (!el) return null;
  const r = el.getBoundingClientRect();
  return {x: r.x, y: r.y, w: r.width, h: r.height};
}""" % HOTSPOT_SEL

RAF_PROBE_JS = """() => Promise.race([
  new Promise((resolve) => requestAnimationFrame(() => resolve("raf-ok"))),
  new Promise((resolve) => setTimeout(() => resolve("raf-stalled-3s"), 3000)),
])"""

SHOW_TOOLTIP_JS = """() => {
  const el = document.querySelector(%r);
  if (!el) return "card-missing";
  const r = el.getBoundingClientRect();
  const card = state.graph ? state.graph.cards.find(function (c) { return c.id === "clean.hotspot"; }) : null;
  if (!card) return "card-data-missing";
  showTooltip({clientX: r.x + Math.min(60, r.width / 2), clientY: r.y + 30}, card);
  return "shown";
}""" % HOTSPOT_SEL

DUR_JS = """() => getComputedStyle(document.querySelector(%r)).getPropertyValue('--fd-dur')""" % HOTSPOT_SEL


def log(msg):
    print("[%s] %s" % (datetime.now().strftime("%H:%M:%S"), msg), flush=True)


def record(results, name, path, ok, note=""):
    item = {"name": name, "path": path, "ok": ok, "note": note,
            "ts": datetime.now().isoformat(timespec="seconds")}
    results.append(item)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    except Exception:
        pass
    log(("OK   " if ok else "FAIL ") + name + ((" — " + str(note)[:200]) if note else ""))


def verify_pngs(outdir):
    from PIL import Image
    import struct
    import statistics
    report = []
    for name in sorted(os.listdir(outdir)):
        if not name.startswith("m19-") or not name.endswith(".png"):
            continue
        path = os.path.join(outdir, name)
        item = {"file": name}
        try:
            with open(path, "rb") as f:
                head = f.read(33)
            item["valid"] = head[:8] == b"\x89PNG\r\n\x1a\n"
            if item["valid"]:
                w, h = struct.unpack(">II", head[16:24])
                item["size"] = "%dx%d" % (w, h)
                img = Image.open(path).convert("L")
                img.thumbnail((480, 480))
                pixels = list(img.getdata())
                item["std"] = round(statistics.pstdev(pixels), 2)
                item["blank"] = item["std"] < 2.0
        except Exception as exc:
            item["valid"] = False
            item["error"] = str(exc)[:120]
        report.append(item)
    return report


def wait_port(host, port, timeout=40):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), 1):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def clip_rect_shot(page, out_path, selector, pad=0, fixed=False, full_page=False):
    """viewport 坐标系裁剪：非 fixed 目标先 scrollIntoView(center)＋稳定等待。"""
    if full_page:
        page.screenshot(path=out_path, full_page=True)
        return True, "full_page"
    if not fixed:
        res = page.evaluate(SCROLL_INTO_VIEW_JS % selector)
        if res != "ok":
            return False, "scrollIntoView 失败: %s" % selector
        page.wait_for_timeout(300)
    rect = page.evaluate(RECT_JS % selector)
    if not rect or rect["w"] < 4 or rect["h"] < 4:
        return False, "元素不可见/零尺寸: %s" % selector
    vw = page.evaluate("window.innerWidth")
    vh = page.evaluate("window.innerHeight")
    x = max(0.0, min(rect["x"] - pad, vw - 4.0))
    y = max(0.0, min(rect["y"] - pad, vh - 4.0))
    w = min(rect["w"] + pad * 2, vw - x)
    h = min(rect["h"] + pad * 2, vh - y)
    if w < 4 or h < 4:
        return False, "钳制后区域过小: %s rect=%s vw=%d vh=%d" % (selector, rect, vw, vh)
    page.screenshot(path=out_path, clip={"x": x, "y": y, "width": w, "height": h})
    return True, "%s (%dx%d@%d,%d, pad=%d)" % (selector, rect["w"], rect["h"], rect["x"], rect["y"], pad)


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    existing = [n for n in os.listdir(OUTDIR) if n.startswith("m19-") and n.endswith(".png")]
    if existing:
        log("ABORT：m19-*.png 已存在 %d 个，拒绝覆盖：%s" % (len(existing), existing[:6]))
        return 2
    if os.path.exists(LOG_PATH):
        os.remove(LOG_PATH)
    try:
        with socket.create_connection(("127.0.0.1", PORT), 1):
            log("ABORT：端口 %d 已被占用（疑似陈旧服务器），拒绝启动" % PORT)
            return 2
    except OSError:
        pass
    results = []
    server = None
    server_out = open(os.path.join(OUTDIR, "server-stderr-m19.log"), "w", encoding="utf-8")
    browser = None
    try:
        log("启动服务器子进程 %s --port %d（cwd=%s）" % (sys.executable, PORT, REPO))
        env = dict(os.environ, PYTHONUTF8="1")
        server = subprocess.Popen(
            [sys.executable, "run.py", "--port", str(PORT)],
            cwd=REPO, stdout=subprocess.DEVNULL, stderr=server_out, env=env,
        )
        if not wait_port("127.0.0.1", PORT):
            record(results, "server", "", False, "端口 %d 未就绪" % PORT)
            return 1
        log("服务器就绪，启动浏览器（对齐 m18：channel=msedge 零自定义参数）")
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch(channel="msedge", headless=True)
            except Exception as exc:
                log("msedge channel 启动失败（%s），改用 executable_path" % exc)
                browser = pw.chromium.launch(executable_path=EDGE_PATH, headless=True)
            ctx = browser.new_context(viewport={"width": 1680, "height": 1050})
            page = ctx.new_page()
            page.set_default_timeout(15000)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)[:200]))
            page.goto(BASE, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#columns .card", timeout=20000)
            page.wait_for_selector("#field-mode", timeout=15000)
            page.wait_for_timeout(4500)  # 引擎跑几拍＋数个 2s 轮询周期

            raf = page.evaluate(RAF_PROBE_JS)
            record(results, "raf-health", "", raf == "raf-ok", raf)

            ev1 = page.evaluate(EVIDENCE_JS)
            record(results, "evidence-backtest", "", True, json.dumps(ev1, ensure_ascii=False))
            if errors:
                record(results, "page-errors", "", False, "; ".join(errors[:3]))

            # m19-00 工作台全景
            ok, note = clip_rect_shot(page, os.path.join(OUTDIR, "m19-00-workbench.png"), None, full_page=True)
            record(results, "m19-00-workbench", "m19-00-workbench.png", ok, note)

            # m19-01 顶栏模式切换控件（F-DYN-10，backtest 默认态）
            ok, note = clip_rect_shot(page, os.path.join(OUTDIR, "m19-01-controls-fieldmode.png"), ".controls", pad=8)
            record(results, "m19-01-controls-fieldmode", "m19-01-controls-fieldmode.png", ok, note)

            # m19-02 图例场动态段（真实应用路径：btn-legend.click → toggleOverlay → renderLegend）
            page.evaluate("document.getElementById('btn-legend').click()")
            page.wait_for_selector("#legend:not(.hidden)", timeout=8000)
            page.wait_for_timeout(400)
            ok, note = clip_rect_shot(page, os.path.join(OUTDIR, "m19-02-legend-field.png"), "#legend", pad=10, fixed=True)
            record(results, "m19-02-legend-field", "m19-02-legend-field.png", ok, note)
            page.evaluate("document.getElementById('btn-legend').click()")
            page.wait_for_timeout(250)

            # 热点卡入视（tooltip/漂移/暖晕全部围绕该卡）
            page.evaluate(SCROLL_INTO_VIEW_JS % HOTSPOT_SEL)
            page.wait_for_timeout(350)

            # m19-04 tooltip tt-field 行（真实应用函数 showTooltip＋真实卡数据）
            shown = page.evaluate(SHOW_TOOLTIP_JS)
            page.wait_for_selector("#tooltip:not(.hidden)", timeout=8000)
            page.wait_for_timeout(300)
            ok, note = clip_rect_shot(page, os.path.join(OUTDIR, "m19-04-tooltip-field.png"), "#tooltip", pad=6, fixed=True)
            record(results, "m19-04-tooltip-field", "m19-04-tooltip-field.png", ok and shown == "shown",
                   ("showTooltip: %s；" % shown) + note)
            page.evaluate("hideTooltip()")
            page.wait_for_timeout(200)

            # m19-03 热点卡片（暖晕 --fd-hot＋引力内晕 --fd-g，含画布场光边缘）
            ok, note = clip_rect_shot(page, os.path.join(OUTDIR, "m19-03-hotspot-card.png"), HOTSPOT_SEL, pad=70)
            record(results, "m19-03-hotspot-card", "m19-03-hotspot-card.png", ok, note)

            # m19-05/06 漂移双帧（V-OP-07/F-DYN-07）
            drift_note = ""
            ok = ok2 = False
            for attempt in range(3):
                r1 = page.evaluate(RECT_CARD_JS)
                ok, _ = clip_rect_shot(page, os.path.join(OUTDIR, "m19-05-drift-a.png"), HOTSPOT_SEL, pad=24)
                page.wait_for_timeout(700)
                r2 = page.evaluate(RECT_CARD_JS)
                ok2, _ = clip_rect_shot(page, os.path.join(OUTDIR, "m19-06-drift-b.png"), HOTSPOT_SEL, pad=24)
                dx = abs(r2["x"] - r1["x"])
                dy = abs(r2["y"] - r1["y"])
                drift_note = "rect1=%s rect2=%s dx=%.2f dy=%.2f" % (r1, r2, dx, dy)
                if max(dx, dy) >= 0.5:
                    break
                log("漂移差值过小（%.2f/%.2f），重采样 %d" % (dx, dy, attempt + 1))
            record(results, "m19-05-drift-a", "m19-05-drift-a.png", ok, "frame A @0.00s")
            record(results, "m19-06-drift-b", "m19-06-drift-b.png", ok2, "frame B @+0.70s；" + drift_note)

            # m19-07 主画布粒子
            ok, note = clip_rect_shot(page, os.path.join(OUTDIR, "m19-07-particles.png"), "#canvas-wrap", pad=0)
            record(results, "m19-07-particles", "m19-07-particles.png", ok, note)

            # m19-08/09 live 模式（F-DYN-10：applyFieldMode＝select change 处理器同函数）
            dur_before = page.evaluate(DUR_JS).strip()
            page.evaluate("applyFieldMode('live')")
            page.wait_for_timeout(500)
            dur_after = page.evaluate(DUR_JS).strip()
            record(results, "mode-switch-dur", "", True,
                   "backtest --fd-dur=%s → live --fd-dur=%s（drift_period_ms 4200→5200）" % (dur_before, dur_after))
            ev2 = page.evaluate(EVIDENCE_JS)
            record(results, "evidence-live", "", True, json.dumps(ev2, ensure_ascii=False))
            ok, note = clip_rect_shot(page, os.path.join(OUTDIR, "m19-08-live-mode.png"), ".controls", pad=8)
            record(results, "m19-08-live-mode", "m19-08-live-mode.png", ok,
                   "state.field.mode=live（select 由下轮 pollGraph 同步显示）；" + note)
            ok, note = clip_rect_shot(page, os.path.join(OUTDIR, "m19-09-live-card.png"), HOTSPOT_SEL, pad=70)
            record(results, "m19-09-live-card", "m19-09-live-card.png", ok, note)

            if errors:
                record(results, "page-errors-final", "", False, "; ".join(errors[:3]))
            else:
                record(results, "page-errors-final", "", True, "零 JS 运行时错误")
            browser.close()
            browser = None
    finally:
        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass
        if server is not None:
            try:
                server.terminate()
                server.wait(5)
            except Exception:
                try:
                    server.kill()
                except Exception:
                    pass
        try:
            server_out.close()
        except Exception:
            pass
        log("服务器子进程已关闭")

    ok = sum(1 for r in results if r["ok"])
    log("任务 19 终采 v3：%d/%d" % (ok, len(results)))
    report = verify_pngs(OUTDIR)
    bad = [r for r in report if (not r.get("valid")) or r.get("blank") or r.get("error")]
    log("m19 像素校验：%d 张，异常 %d 张" % (len(report), len(bad)))
    with open(os.path.join(OUTDIR, "png-verify-m19.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    return 0 if bad == [] and ok == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
