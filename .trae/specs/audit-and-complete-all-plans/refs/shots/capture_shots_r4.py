# -*- coding: utf-8 -*-
"""R4 补尾：23-help、29/29b/29c 故障注入系列。极短跑（目标 <60s），避开击杀窗口。

打法：引擎全程运行态——注入故障后 1.5 秒内连续失败自动隔离，直接裁剪取证
（clip 直捕不做稳定性等待，不怕运行态重绘），取证后清除故障、恢复健康。
"""
import json
import os
from datetime import datetime

from playwright.sync_api import sync_playwright

EDGE_PATH = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
EDGE_ARGS = [
    "--disable-gpu",
    "--disable-dev-shm-usage",
    "--renderer-process-limit=2",
    "--disable-extensions",
    "--mute-audio",
]
BASE = "http://127.0.0.1:8765"
HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(HERE, "2026-11-21")

SCROLL_FN = """function(arg){
  var sel = arg[0], idx = arg[1] || 0;
  var els = document.querySelectorAll(sel);
  if (els.length <= idx) return false;
  els[idx].scrollIntoView({block: 'start'});
  window.scrollTo(0, 0);
  return true;
}"""

MEASURE_FN = """function(arg){
  var sel = arg[0], idx = arg[1] || 0;
  var els = document.querySelectorAll(sel);
  var el = els[idx];
  if (!el) return null;
  var r = el.getBoundingClientRect();
  var rect = {x: r.x + window.scrollX, y: r.y + window.scrollY, w: r.width, h: r.height};
  var node = el.parentElement;
  while (node && node !== document.documentElement) {
    var st = getComputedStyle(node);
    if (/(auto|scroll|hidden)/.test(st.overflowY)) {
      var cr = node.getBoundingClientRect();
      var top = Math.max(r.top, cr.top);
      var bottom = Math.min(r.bottom, cr.bottom);
      var left = Math.max(r.left, cr.left);
      var right = Math.min(r.right, cr.right);
      if (bottom <= top + 8 || right <= left + 8) return null;
      rect.y = top + window.scrollY;
      rect.h = bottom - top;
      rect.x = left + window.scrollX;
      rect.w = right - left;
      break;
    }
    node = node.parentElement;
  }
  return rect;
}"""

HEALTH_FN = """function(){
  var el = document.getElementById('panel-health');
  return el ? (el.innerText || '') : '';
}"""


def log(msg):
    print("[%s] %s" % (datetime.now().strftime("%H:%M:%S"), msg), flush=True)


def clip_shot(page, record, name, sel, index=0, pad=8):
    path = os.path.join(OUTDIR, name + ".png")
    try:
        found = page.evaluate(SCROLL_FN, [sel, index])
        if found is False:
            record(name, path, False, "选择器无匹配: %s" % sel)
            return
        page.wait_for_timeout(150)
        rect = page.evaluate(MEASURE_FN, [sel, index])
        if not rect or rect["w"] < 4 or rect["h"] < 4:
            record(name, path, False, "元素不可见/零尺寸: %s" % sel)
            return
        clip = {
            "x": max(0.0, rect["x"] - pad),
            "y": max(0.0, rect["y"] - pad),
            "width": min(rect["w"] + 2 * pad, 1672.0),
            "height": min(rect["h"] + 2 * pad, 1042.0),
        }
        try:
            page.screenshot(path=path, clip=clip)
        except Exception:
            page.locator(sel).nth(index).screenshot(
                path=path, timeout=4000, animations="disabled"
            )
        ok = os.path.exists(path) and os.path.getsize(path) > 2000
        record(name, path, ok, "" if ok else "文件过小/未生成")
    except Exception as exc:
        record(name, path, False, str(exc)[:160])


def main():
    results = []

    def record(name, path, ok, note=""):
        results.append({"name": name, "path": path, "ok": ok, "note": note})
        log(("OK   " if ok else "FAIL ") + name + ((" — " + note) if note else ""))

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge", headless=True, args=EDGE_ARGS)
        except Exception as exc:
            log("msedge channel 启动失败（%s），改用 executable_path" % exc)
            browser = p.chromium.launch(
                executable_path=EDGE_PATH, headless=True, args=EDGE_ARGS
            )
        ctx = browser.new_context(viewport={"width": 1680, "height": 1050})
        page = ctx.new_page()
        page.set_default_timeout(8000)

        log("打开 %s" % BASE)
        page.goto(BASE, wait_until="domcontentloaded", timeout=25000)
        page.wait_for_selector("#columns .card", timeout=20000)
        page.wait_for_timeout(2000)
        page.evaluate(
            "document.querySelectorAll('details.panel').forEach(function(d){d.open=true})"
        )
        page.wait_for_timeout(300)

        # 23-help 帮助浮层
        try:
            page.click("#btn-help")
            page.wait_for_timeout(400)
            clip_shot(page, record, "23-help", "#help")
            try:
                page.click("#btn-help")
            except Exception:
                pass
            page.wait_for_timeout(250)
        except Exception as exc:
            record("23-help", "", False, str(exc)[:160])

        # 29 系：运行态注入 → 触发隔离 → 取证 → 清除恢复
        try:
            page.evaluate(
                "document.getElementById('fault-panel').classList.remove('hidden')"
            )
            page.wait_for_timeout(400)
            page.select_option("#fault-body", index=0)
            page.click("#btn-fault-inject")
            page.wait_for_timeout(1500)  # 运行态：连续 3 次失败自动隔离
            clip_shot(page, record, "29-fault-injected", "#fault-panel")
            health = page.evaluate(HEALTH_FN) or ""
            log("失败隔离面板（注入后）: %s" % health.strip()[:150].replace("\n", " / "))
            clip_shot(page, record, "29b-fail-isolation", "#panel-health-details")
            clip_shot(page, record, "29c-isolated-canvas", "#canvas-wrap")
            page.click("#btn-fault-clear")
            page.wait_for_timeout(1000)
            health2 = page.evaluate(HEALTH_FN) or ""
            log("失败隔离面板（清除后）: %s" % health2.strip()[:150].replace("\n", " / "))
        except Exception as exc:
            record("29-fault-injected", "", False, str(exc)[:160])

        browser.close()

    ok = sum(1 for r in results if r["ok"])
    log("R4 完成：%d/%d" % (ok, len(results)))
    with open(os.path.join(OUTDIR, "capture-log-r4.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
