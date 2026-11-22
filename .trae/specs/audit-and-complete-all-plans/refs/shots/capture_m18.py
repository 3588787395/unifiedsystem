# -*- coding: utf-8 -*-
"""任务 18 交付物终采 v3（自包含模型＝capture_final.py）：
内嵌服务器子进程（--port 8766）＋ m18-00..14 新文件名截图（不覆盖既有 42 张）＋
逐条 JSONL 落盘＋PNG 像素校验。

v3 修正（v2 10/18）：
- RECT_JS 双重引号 bug（%r 再包一层）→ clip_rect_shot 传裸选择器；
- m18-00 工作台全景改 full_page（#app 无此 id）；
- V 网格/排名变化数据源改为实测探测：遍历体的 /api/slotlog 取 V 记录最多者
  （v2 用 portfolio.weights——其 state 无 weights 键（权重在 emit 载荷），V 空）；
- 权重饼图：portfolio.weights 的 V top（risk_weights 键）有界等待（真实运行态产出）。
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime

from playwright.sync_api import sync_playwright

EDGE_PATH = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
OUTDIR = os.path.join(HERE, "2026-11-21")
LOG_PATH = os.path.join(OUTDIR, "capture-log-m18.jsonl")
PORT = 8766
BASE = "http://127.0.0.1:%d" % PORT

RECT_JS = """() => {
  const el = document.querySelector(%r);
  if (!el) return null;
  const r = el.getBoundingClientRect();
  return {x: r.x + window.scrollX, y: r.y + window.scrollY, w: r.width, h: r.height};
}"""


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
    log(("OK   " if ok else "FAIL ") + name + ((" — " + note) if note else ""))


def verify_pngs(outdir):
    from PIL import Image
    import struct
    import statistics
    report = []
    for name in sorted(os.listdir(outdir)):
        if not name.startswith("m18-") or not name.endswith(".png"):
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
    import socket
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), 1):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    if os.path.exists(LOG_PATH):
        os.remove(LOG_PATH)
    results = []
    server = None
    server_out = open(os.path.join(OUTDIR, "server-stderr-m18.log"), "w", encoding="utf-8")
    try:
        log("启动服务器子进程 %s --port %d（cwd=%s）" % (sys.executable, PORT, REPO))
        server = subprocess.Popen(
            [sys.executable, "run.py", "--port", str(PORT)],
            cwd=REPO, stdout=subprocess.DEVNULL, stderr=server_out,
        )
        if not wait_port("127.0.0.1", PORT, 40):
            log("服务器端口未就绪，中止")
            return 1
        log("端口就绪，启动浏览器")

        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(channel="msedge", headless=True)
            except Exception as exc:
                log("msedge channel 启动失败（%s），改用 executable_path" % exc)
                browser = p.chromium.launch(executable_path=EDGE_PATH, headless=True)
            ctx = browser.new_context(viewport={"width": 1680, "height": 1050})
            page = ctx.new_page()
            page.set_default_timeout(15000)

            def shot_locator(name, selector, pad=0):
                path = os.path.join(OUTDIR, name + ".png")
                try:
                    loc = page.locator(selector).first
                    if pad:
                        box = loc.bounding_box()
                        page.screenshot(path=path, clip={
                            "x": max(0.0, box["x"] - pad),
                            "y": max(0.0, box["y"] - pad),
                            "width": min(box["width"] + 2 * pad, 1680.0),
                            "height": min(box["height"] + 2 * pad, 1050.0),
                        })
                    else:
                        loc.screenshot(path=path)
                    ok = os.path.exists(path) and os.path.getsize(path) > 900
                    record(results, name, path, ok, "" if ok else "文件过小/未生成")
                except Exception as exc:
                    record(results, name, path, False, str(exc)[:160])

            def clip_rect_shot(name, selector, pad, min_bytes=900):
                path = os.path.join(OUTDIR, name + ".png")
                try:
                    rect = page.evaluate(RECT_JS % selector)
                    if not rect or rect["w"] < 4 or rect["h"] < 4:
                        record(results, name, path, False, "元素不可见/零尺寸: %s" % selector)
                        return False
                    page.screenshot(path=path, clip={
                        "x": max(0.0, rect["x"] - pad),
                        "y": max(0.0, rect["y"] - pad),
                        "width": min(rect["w"] + 2 * pad, 1680.0),
                        "height": min(rect["h"] + 2 * pad, 1050.0),
                    })
                    ok = os.path.exists(path) and os.path.getsize(path) > min_bytes
                    record(results, name, path, ok, "" if ok else "文件过小/未生成")
                    return ok
                except Exception as exc:
                    record(results, name, path, False, str(exc)[:160])
                    return False

            log("打开 %s" % BASE)
            page.goto(BASE, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#columns .card", timeout=25000)
            page.wait_for_timeout(4000)

            # 调试视图（slotlog/fntrace/primcalls 门控）确认开启
            try:
                cls = page.locator("#btn-debugviews").get_attribute("class") or ""
                if "on" not in cls.split():
                    page.click("#btn-debugviews")
                    page.wait_for_timeout(2500)
                    log("调试视图默认关，已点击开启")
                else:
                    log("调试视图默认开")
            except Exception as exc:
                log("btn-debugviews 检查失败: %s" % exc)

            page.evaluate(
                "document.querySelectorAll('details.panel').forEach(function(d){d.open=true})"
            )
            page.wait_for_timeout(600)

            # m18-00 工作台全景（整页）
            try:
                page.screenshot(path=os.path.join(OUTDIR, "m18-00-workbench.png"), full_page=True)
                ok = os.path.getsize(os.path.join(OUTDIR, "m18-00-workbench.png")) > 20000
                record(results, "m18-00-workbench",
                       os.path.join(OUTDIR, "m18-00-workbench.png"), ok,
                       "" if ok else "整页截图过小")
            except Exception as exc:
                record(results, "m18-00-workbench",
                       os.path.join(OUTDIR, "m18-00-workbench.png"), False, str(exc)[:160])
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(300)

            # —— 实时态（引擎运行中）实录两帧 ——
            # m18-14 槽变更高亮：.slot-flash 620ms 窗内抓拍（evaluate 查询零 detach）。
            # 高亮触发条件＝槽字节长度变化（计数器位数增长/池增长），稳态罕见 →
            # 窗口 90s＋150ms 高频轮询，且放在引擎启动初期（池增长阶段字节最易变化）。
            flashed = False
            deadline = time.time() + 90
            while time.time() < deadline and not flashed:
                try:
                    if page.evaluate(
                        "() => !!document.querySelector('#columns .cs-cell.slot-flash')"
                    ):
                        flashed = clip_rect_shot(
                            "m18-14-slot-flash", "#columns .cs-cell.slot-flash", 46)
                except Exception as exc:
                    log("slot-flash 探测异常: %s" % str(exc)[:100])
                if not flashed:
                    page.wait_for_timeout(150)
            if not flashed:
                record(results, "m18-14-slot-flash",
                       os.path.join(OUTDIR, "m18-14-slot-flash.png"), False,
                       "90s 高频轮询未捕获闪烁帧（高亮＝槽字节长度变化：计数器位数/池容量增长才触发，稳态罕见）——UI 契约由 tests/test_m18_primitives.py 锁定，如实记录")

            # m18-13 算段原语图标序列：等待任一卡 .prims 出现 → 滚入视口 → 抓拍
            try:
                page.wait_for_selector("#columns .prims", timeout=10000)
                page.evaluate(
                    "() => { const el = document.querySelector('#columns .prims');"
                    " if (el) el.scrollIntoView({block: 'center', inline: 'center'}); }")
                page.wait_for_timeout(250)
                clip_rect_shot("m18-13-prim-chips", "#columns .prims", 26)
            except Exception:
                record(results, "m18-13-prim-chips",
                       os.path.join(OUTDIR, "m18-13-prim-chips.png"), False,
                       "10s 内无卡片出现算段原语图标（业务图该时段无原语增量帧）")

            # —— 预冻结数据抓取（真实 API）——
            try:
                page.locator("#columns .card").first.click()
                page.wait_for_timeout(1200)
            except Exception as exc:
                log("点击首卡失败: %s" % exc)
            log("首卡 body=%s" % page.evaluate("() => state.selectedBody"))

            # 权重饼图数据源等待：portfolio.weights 的 V top（risk_weights 键）——真实运行态产出。
            # 先等饼图数据（周期路径 optimize_period=20），其产出后 V 记录也已落 slotlog。
            pie_ready = False
            for attempt in range(12):
                try:
                    g = page.evaluate("() => fetch('/api/graph').then(r => r.json())")
                    wb = next((b for b in g["bodies"] if b["id"] == "portfolio.weights"), None)
                    vslot = None
                    if wb:
                        vslot = next((s for s in wb["slots"]["slots"] if s["key"] == "V"), None)
                    if vslot and any(e.get("top") for e in vslot.get("entries", [])):
                        pie_ready = True
                        log("portfolio.weights V top 已产出（第 %d 次探测）" % (attempt + 1))
                        break
                except Exception as exc:
                    log("graph 探测异常: %s" % str(exc)[:100])
                if attempt < 11:
                    time.sleep(8)
            if not pie_ready:
                log("portfolio.weights V top 未产出（风险权重周期路径未到）——饼图将如实记录")

            # V 记录最多体探测（V 网格/排名变化真实数据源）——遍历全部体（33 体，
            # v3 教训：[:24] 截断漏掉列表尾部的 portfolio.weights）
            best_body, best_v, best_slotlog = None, 0, None
            try:
                bodies = page.evaluate("() => state.graph.bodies.map(b => b.id)")
                for bid in bodies:
                    try:
                        slog = page.evaluate(
                            "(u) => fetch(u).then(r => r.json())",
                            "/api/slotlog?body=" + bid)
                        v = len((slog or {}).get("slots", {}).get("V", []))
                        if v > best_v:
                            best_body, best_v, best_slotlog = bid, v, slog
                    except Exception:
                        continue
                log("V 记录最多体=%s（%d 条）" % (best_body, best_v))
            except Exception as exc:
                log("V 记录体探测失败: %s" % str(exc)[:120])

            # —— 冻结：fetch 永挂起 → 轮询停摆 → DOM 稳定 ——
            page.evaluate("() => { window.fetch = function(){ return new Promise(function(){}); }; }")
            page.wait_for_timeout(2200)
            log("fetch 已冻结（pollGraph/pollTelemetry 停摆，DOM 稳定）")

            # —— 冻结态：六槽交互（全同步重渲染）——
            page.evaluate("() => { state.slotOpen = 'S'; renderSixSlotViewer(); }")
            page.wait_for_timeout(300)
            shot_locator("m18-01-slotlog-open", "details.panel:has(#panel-sixslots)")

            page.evaluate("() => { state.slotOpen = 'L'; renderSixSlotViewer(); }")
            page.wait_for_timeout(300)
            shot_locator("m18-02-slot-ring", "#panel-sixslots .ss-cell.ss-L")

            try:
                page.locator("#panel-sixslots [data-slot-nav='1']").first.click()
                page.wait_for_timeout(300)
                shot_locator("m18-03-slot-nav", "#panel-sixslots .ss-nav")
            except Exception as exc:
                record(results, "m18-03-slot-nav",
                       os.path.join(OUTDIR, "m18-03-slot-nav.png"), False,
                       "槽间跳转按钮点击失败: %s" % str(exc)[:100])

            page.evaluate("() => { state.slotOpen = 'B'; renderSixSlotViewer(); }")
            page.wait_for_timeout(300)
            shot_locator("m18-04-b-bindings", "#panel-sixslots .ss-expand")

            # V 横截面网格：V 记录最多体（ranks/weights/cov 真实横截面）
            if best_body:
                page.evaluate(
                    "(b) => { state.selectedBody = b; state.slotOpen = 'V'; renderSixSlotViewer(); }",
                    best_body)
                page.wait_for_timeout(400)
                shot_locator("m18-05-v-grid", "#panel-sixslots .ss-cell.ss-V")
            else:
                record(results, "m18-05-v-grid",
                       os.path.join(OUTDIR, "m18-05-v-grid.png"), False,
                       "无任何体的 V 槽在本窗口产生变更记录（横截面网格数据源未流动）——如实记录")

            # 权重饼图（/weight/i 门控：portfolio.weights）
            if pie_ready:
                page.evaluate(
                    "() => { state.selectedBody = 'portfolio.weights'; state.slotOpen = 'V'; renderSixSlotViewer(); }")
                page.wait_for_timeout(400)
                shot_locator("m18-06-slot-pie", "#panel-sixslots .ss-pie-wrap")
            else:
                record(results, "m18-06-slot-pie",
                       os.path.join(OUTDIR, "m18-06-slot-pie.png"), False,
                       "portfolio.weights 的 risk_weights 周期路径在采集窗口内未产出（optimize_period=20 未到）——饼图实现由 tests/test_m18_slotvalues.py 锁定，如实记录")

            # —— 冻结态：FunctionTracer 面板块（注入 V 记录最多体的 slotlog 真实数据 → 排名变化块）——
            if best_slotlog:
                page.evaluate("(data) => { state.slotlog = data; renderFunctionTracer(); }",
                              best_slotlog)
                page.wait_for_timeout(400)
            for name, sel in (
                ("m18-07-primcalls", "#panel-fntrace .ft-block:has(.pc-row)"),
                ("m18-08-xvalidate", "#panel-fntrace .ft-block:has(.xv-row)"),
                ("m18-09-rankchange", "#panel-fntrace .ft-block:has(.rk-row)"),
                ("m18-10-familyd", "#panel-fntrace .ft-block:has(.fd-row)"),
                ("m18-11-accel", "#panel-fntrace .ft-block:has(.al-layer)"),
            ):
                if page.locator(sel).count():
                    shot_locator(name, sel)
                else:
                    record(results, name, os.path.join(OUTDIR, name + ".png"), False,
                           "选择器无匹配: %s" % sel)
            shot_locator("m18-12-accel-badge", "#accel-badge")

            ctx.close()
            browser.close()
    finally:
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
    log("任务 18 终采 v3：%d/%d" % (ok, len(results)))
    report = verify_pngs(OUTDIR)
    bad = [r for r in report if (not r.get("valid")) or r.get("blank") or r.get("error")]
    log("m18 像素校验：%d 张，异常 %d 张" % (len(report), len(bad)))
    with open(os.path.join(OUTDIR, "png-verify-m18.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
