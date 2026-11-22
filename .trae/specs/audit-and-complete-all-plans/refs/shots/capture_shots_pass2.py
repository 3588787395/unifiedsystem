# -*- coding: utf-8 -*-
"""第二轮补采 v2：重拍首轮失败的 19 张。

v1 教训：page.evaluate 的 IIFE 表达式串（(function(){...})()）里 arguments[0]
拿不到 Playwright 传参（仅「function(...){...}」函数形式才注入），导致所有
选择器查询 undefined → 全部「无匹配」。v2 全部改为函数形式。

流程：
  1) 读取失败隔离面板现状——v1 运行中故障注入已生效并触发隔离：
     现场取证 29（故障抽屉）/29b（失败隔离）/29c（画布隔离红卡）→ 清除故障；
  2) 暂停引擎 → 补拍首轮失败的全部元素截图（clip 直捕，不做稳定性等待）；
  3) 若无隔离现场，则末尾补做一轮注入→触发→取证→清除；
  4) 恢复引擎运行；目录内全部 PNG 像素校验。
"""
import json
import os
import struct
from datetime import datetime

from playwright.sync_api import sync_playwright

EDGE_PATH = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
# v3：禁 GPU/扩展等降内存；绝不 full_page=True（整页栅格化曾在第 6 张时
# 触发强制击杀并连带后台服务器同作业组一起被杀）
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

# 函数形式：Playwright 会以 arg 调用（arg = [sel, index]）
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


def clip_shot(page, record, name, sel, index=0, pad=8, wait_before=0):
    path = os.path.join(OUTDIR, name + ".png")
    try:
        if wait_before:
            page.wait_for_timeout(wait_before)
        found = page.evaluate(SCROLL_FN, [sel, index])
        if found is False:
            record(name, path, False, "选择器无匹配: %s" % sel)
            return
        page.wait_for_timeout(220)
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
        # 仅视口表面裁剪（scrollIntoView + scrollTo(0,0) 后视口坐标==文档坐标）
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


def verify_pngs(directory):
    report = []
    try:
        from PIL import Image

        has_pil = True
    except Exception:
        has_pil = False
        log("PIL 不可用，只做 PNG 头部尺寸校验")
    for fn in sorted(os.listdir(directory)):
        if not fn.lower().endswith(".png"):
            continue
        p = os.path.join(directory, fn)
        info = {"file": fn, "bytes": os.path.getsize(p)}
        try:
            with open(p, "rb") as f:
                head = f.read(33)
            if head[:8] != b"\x89PNG\r\n\x1a\n":
                info["valid"] = False
            else:
                w, h = struct.unpack(">II", head[16:24])
                info["dims"] = "%dx%d" % (w, h)
                info["valid"] = True
                if has_pil:
                    im = Image.open(p)
                    im.load()
                    g = im.convert("L")
                    g.thumbnail((480, 480))
                    px = list(g.getdata())
                    mean = sum(px) / float(len(px))
                    var = sum((v - mean) ** 2 for v in px) / float(len(px))
                    info["gray_std"] = round(var ** 0.5, 1)
                    info["blank"] = (var ** 0.5) < 2.0
        except Exception as exc:
            info["error"] = str(exc)[:80]
        report.append(info)
        flag = ""
        if not info.get("valid") or info.get("blank") or info.get("error"):
            flag = "  <-- 需检查"
        log(
            "校验 %s  %dB  %s  std=%s%s"
            % (info["file"], info["bytes"], info.get("dims", "?"),
               info.get("gray_std", "—"), flag)
        )
    return report


def main():
    os.makedirs(OUTDIR, exist_ok=True)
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
        page.set_default_timeout(12000)

        log("打开 %s" % BASE)
        page.goto(BASE, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector("#columns .card", timeout=25000)
        page.wait_for_timeout(3000)

        # 状态侦察：失败隔离面板（v1 运行中故障注入可能已触发隔离）
        page.evaluate(
            "document.querySelectorAll('details.panel').forEach(function(d){d.open=true})"
        )
        page.wait_for_timeout(600)
        health_txt = page.evaluate(HEALTH_FN) or ""
        log("失败隔离面板现状: %s" % health_txt.strip()[:150].replace("\n", " / "))
        isolated_now = ("隔离" in health_txt) or ("失败" in health_txt)

        if isolated_now:
            log("检测到隔离现场，先取证再清除")
            page.evaluate(
                "document.getElementById('fault-panel').classList.remove('hidden')"
            )
            page.wait_for_timeout(600)
            clip_shot(page, record, "29-fault-injected", "#fault-panel")
            clip_shot(page, record, "29b-fail-isolation", "#panel-health-details")
            clip_shot(page, record, "29c-isolated-canvas", "#canvas-wrap")
            try:
                page.click("#btn-fault-clear")
                page.wait_for_timeout(1500)
                log("故障已清除（统一体重新挂载）")
            except Exception as exc:
                log("清除故障失败: %s" % exc)
            page.evaluate(
                "document.getElementById('fault-panel').classList.add('hidden')"
            )
            page.wait_for_timeout(400)
        else:
            log("无隔离现场（v1 故障未生效），末尾补做注入流程")

        # 注入超限单（引擎运行态，产出风控审计链 + 绩效列头徽章；
        # 服务器重启后系统为全新状态，必须重新注入）
        try:
            page.click("#btn-inject-risk")
            page.wait_for_timeout(1500)
            log("超限单已注入（审计链已产出）")
        except Exception as exc:
            log("注入超限单失败: %s" % exc)

        # 暂停引擎
        try:
            page.click("#btn-pause")
            page.wait_for_timeout(1000)
            log("已点击暂停（引擎冻结）")
        except Exception as exc:
            log("暂停点击失败: %s" % exc)

        # 选中第一张卡（BodyInspector/SixSlotViewer 需选中态）
        try:
            page.locator("#columns .card").first.click()
        except Exception as exc:
            log("点击卡片失败: %s" % exc)
        page.wait_for_timeout(600)

        # 补拍首轮失败项
        clip_shot(page, record, "03-ops-grid", ".ops-grid")
        clip_shot(page, record, "03b-ops-bar", ".ops-bar")
        clip_shot(page, record, "04-canvas", "#canvas-wrap")
        for i in range(3):
            clip_shot(page, record, "05-card-%d" % i, "#columns .card", index=i,
                      wait_before=150)
        clip_shot(page, record, "07-body-inspector",
                  "details.panel:has(#panel-inspector)")
        clip_shot(page, record, "08-six-slots",
                  "details.panel:has(#panel-sixslots)")
        clip_shot(page, record, "09-event-tracer",
                  "details.panel:has(#panel-events)")
        clip_shot(page, record, "10-engine-loop",
                  "details.panel:has(#panel-frames)")
        clip_shot(page, record, "11-timer-heap",
                  "details.panel:has(#panel-timers)")
        clip_shot(page, record, "12-subscription-table",
                  "details.panel:has(#panel-subs)")
        clip_shot(page, record, "17-function-tracer",
                  "details.panel:has(#panel-fntrace)")
        clip_shot(page, record, "21-linter", "#panel-linter-details")
        clip_shot(page, record, "26-risk-badge", "#columns")

        # 27 风控审计抽屉（本会话注入的超限单拦截记录）
        try:
            page.evaluate(
                "document.getElementById('audit-panel').classList.remove('hidden')"
            )
            page.wait_for_timeout(800)
            clip_shot(page, record, "27-audit-drawer", "#audit-panel")
            page.evaluate(
                "document.getElementById('audit-panel').classList.add('hidden')"
            )
        except Exception as exc:
            record("27-audit-drawer", "", False, str(exc)[:160])

        # 22-23 图例/帮助浮层
        try:
            page.click("#btn-legend")
            page.wait_for_timeout(600)
            clip_shot(page, record, "22-legend", "#legend")
            try:
                page.click("#btn-legend")
            except Exception:
                pass
            page.wait_for_timeout(300)
        except Exception as exc:
            record("22-legend", "", False, str(exc)[:160])
        try:
            page.click("#btn-help")
            page.wait_for_timeout(400)
            clip_shot(page, record, "23-help", "#help")
            try:
                page.click("#btn-help")
            except Exception:
                pass
            page.wait_for_timeout(300)
        except Exception as exc:
            record("23-help", "", False, str(exc)[:160])

        # 无隔离现场时补做：注入→触发→取证→清除
        if not isolated_now:
            try:
                page.evaluate(
                    "document.getElementById('fault-panel').classList.remove('hidden')"
                )
                page.wait_for_timeout(600)
                page.select_option("#fault-body", index=0)
                page.click("#btn-fault-inject")
                page.wait_for_timeout(1200)
                clip_shot(page, record, "29-fault-injected", "#fault-panel")
                page.click("#btn-pause")  # 恢复运行，让故障触发
                page.wait_for_timeout(4000)
                page.click("#btn-pause")  # 再暂停
                page.wait_for_timeout(800)
                clip_shot(page, record, "29b-fail-isolation", "#panel-health-details")
                page.click("#btn-fault-clear")
                page.wait_for_timeout(1500)
                log("补做注入流程完成并已清除")
            except Exception as exc:
                record("29-fault-injected", "", False, str(exc)[:160])

        # 恢复引擎运行（回到来时状态：运行、健康）
        try:
            txt = page.locator("#btn-pause").inner_text(timeout=3000) or ""
            if "继续" in txt:
                page.click("#btn-pause")
                page.wait_for_timeout(600)
                log("引擎已恢复运行")
        except Exception as exc:
            log("恢复运行检查失败: %s" % exc)

        browser.close()

    ok = sum(1 for r in results if r["ok"])
    log("补采完成：%d/%d 张" % (ok, len(results)))
    with open(os.path.join(OUTDIR, "capture-log-pass2.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)

    log("==== 目录内全部 PNG 像素校验 ====")
    report = verify_pngs(OUTDIR)
    bad = [r for r in report if (not r.get("valid")) or r.get("blank") or r.get("error")]
    log("像素校验：%d 张，异常 %d 张" % (len(report), len(bad)))
    with open(os.path.join(OUTDIR, "png-verify.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    return 0 if ok >= len(results) and not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
