# -*- coding: utf-8 -*-
"""R5 终采（自包含）：内嵌服务器子进程 + 23-help + 29 系列取证 + 全量 PNG 校验。

前几轮教训：
- 后台服务器作业会随前台命令结束被一起收割 → 服务器改为脚本子进程，用完即关；
- 结果逐条落盘（JSONL），即使被强杀也不丢已完成的截图；
- 全程零后台作业，单次前台短跑完成全部剩余工作。
"""
import json
import os
import socket
import struct
import subprocess
import sys
import time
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
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
OUTDIR = os.path.join(HERE, "2026-11-21")
LOG_PATH = os.path.join(OUTDIR, "capture-log-final.jsonl")
PORT = 8765
BASE = "http://127.0.0.1:%d" % PORT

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


def clip_shot(page, results, name, sel, index=0, pad=8):
    path = os.path.join(OUTDIR, name + ".png")
    try:
        found = page.evaluate(SCROLL_FN, [sel, index])
        if found is False:
            record(results, name, path, False, "选择器无匹配: %s" % sel)
            return
        page.wait_for_timeout(150)
        rect = page.evaluate(MEASURE_FN, [sel, index])
        if not rect or rect["w"] < 4 or rect["h"] < 4:
            record(results, name, path, False, "元素不可见/零尺寸: %s" % sel)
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
        record(results, name, path, ok, "" if ok else "文件过小/未生成")
    except Exception as exc:
        record(results, name, path, False, str(exc)[:160])


def wait_port(port, server, server_err_path, timeout=120):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if server.poll() is not None:
            log("服务器子进程提前退出（code=%s），stderr 尾部：" % server.returncode)
            try:
                with open(server_err_path, "r", encoding="utf-8", errors="replace") as f:
                    log(f.read()[-600:])
            except Exception:
                log("（无 stderr）")
            return False
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(0.5)
    return False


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
    with open(LOG_PATH, "w", encoding="utf-8") as f:
        f.write(json.dumps({"run": "final", "ts": datetime.now().isoformat(timespec="seconds")},
                           ensure_ascii=False) + "\n")

    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    server_err_path = os.path.join(OUTDIR, "server-stderr-final.log")
    server_out = open(server_err_path, "w", encoding="utf-8", errors="replace")
    server = subprocess.Popen(
        [sys.executable, "-u", os.path.join(REPO, "run.py"), "--port", str(PORT)],
        cwd=REPO, env=env,
        stdout=subprocess.DEVNULL, stderr=server_out,
    )
    log("服务器子进程 pid=%d，等待端口（最长 120s，DSL 构建较慢）…" % server.pid)
    if not wait_port(PORT, server, server_err_path, 120):
        log("端口未就绪，放弃")
        try:
            server.terminate()
            server.wait(5)
        except Exception:
            pass
        server_out.close()
        return 2
    log("端口就绪：%s" % BASE)

    results = []
    try:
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
                clip_shot(page, results, "23-help", "#help")
                try:
                    page.click("#btn-help")
                except Exception:
                    pass
                page.wait_for_timeout(250)
            except Exception as exc:
                record(results, "23-help", "", False, str(exc)[:160])

            # 29 系：运行态注入 → 触发隔离 → 取证 → 清除恢复
            try:
                try:
                    page.click("#btn-fault")
                except Exception:
                    pass
                page.evaluate(
                    "document.getElementById('fault-panel').classList.remove('hidden')"
                )
                page.wait_for_timeout(500)
                for _ in range(8):
                    n = page.evaluate(
                        "function(){return document.querySelectorAll('#fault-body option').length}"
                    )
                    if n:
                        break
                    page.wait_for_timeout(500)
                page.select_option("#fault-body", index=0)
                page.click("#btn-fault-inject")
                page.wait_for_timeout(1500)  # 运行态：连续 3 次失败自动隔离
                clip_shot(page, results, "29-fault-injected", "#fault-panel")
                health = page.evaluate(HEALTH_FN) or ""
                log("失败隔离面板（注入后）: %s" % health.strip()[:150].replace("\n", " / "))
                clip_shot(page, results, "29b-fail-isolation", "#panel-health-details")
                clip_shot(page, results, "29c-isolated-canvas", "#canvas-wrap")
                page.click("#btn-fault-clear")
                page.wait_for_timeout(1000)
                health2 = page.evaluate(HEALTH_FN) or ""
                log("失败隔离面板（清除后）: %s" % health2.strip()[:150].replace("\n", " / "))
            except Exception as exc:
                record(results, "29-fault-injected", "", False, str(exc)[:160])

            browser.close()
    finally:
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
    log("终采完成：%d/%d" % (ok, len(results)))

    log("==== 目录内全部 PNG 像素校验 ====")
    report = verify_pngs(OUTDIR)
    bad = [r for r in report if (not r.get("valid")) or r.get("blank") or r.get("error")]
    log("像素校验：%d 张，异常 %d 张" % (len(report), len(bad)))
    with open(os.path.join(OUTDIR, "png-verify.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    return 0 if ok == len(results) and not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
