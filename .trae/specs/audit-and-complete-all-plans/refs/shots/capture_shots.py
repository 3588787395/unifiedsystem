# -*- coding: utf-8 -*-
"""各功能运行截图采集（强制可视化要求 · 留存验证）。

用法: python capture_shots.py [--base http://127.0.0.1:8765] [--out <目录>]
逐张独立 try/except，失败不中断；stdout 打印逐步结果，末尾写 capture-log.json。
"""
import argparse
import json
import os
import time
from datetime import datetime

from playwright.sync_api import sync_playwright

EDGE_PATH = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


def log(msg):
    print("[%s] %s" % (datetime.now().strftime("%H:%M:%S"), msg), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8765")
    ap.add_argument(
        "--out",
        default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "2026-11-21"),
    )
    args = ap.parse_args()
    outdir = args.out
    os.makedirs(outdir, exist_ok=True)
    results = []

    def record(name, path, ok, note=""):
        results.append({"name": name, "path": path, "ok": ok, "note": note})
        log(("OK   " if ok else "FAIL ") + name + ((" — " + note) if note else ""))

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge", headless=True)
        except Exception as exc:  # channel 失败则直连 Edge 可执行文件
            log("msedge channel 启动失败（%s），改用 executable_path" % exc)
            browser = p.chromium.launch(executable_path=EDGE_PATH, headless=True)
        ctx = browser.new_context(viewport={"width": 1680, "height": 1050})
        page = ctx.new_page()
        page.set_default_timeout(15000)

        def shot(name, target=None, full=False, wait=0):
            path = os.path.join(outdir, name + ".png")
            try:
                if wait:
                    page.wait_for_timeout(wait)
                if full:
                    page.screenshot(path=path, full_page=True)
                elif target is None:
                    page.screenshot(path=path)
                elif isinstance(target, str):
                    page.locator(target).first.screenshot(path=path)
                else:
                    target.screenshot(path=path)
                ok = os.path.exists(path) and os.path.getsize(path) > 2000
                record(name, path, ok, "" if ok else "文件过小/未生成")
            except Exception as exc:
                record(name, path, False, str(exc)[:160])

        log("打开 %s" % args.base)
        page.goto(args.base, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector("#columns .card", timeout=25000)
        page.wait_for_timeout(4000)

        # 调试视图（fntrace 门控）确认开启：btn-debugviews 带 on 类即已联动 POST /api/fntrace
        try:
            cls = page.locator("#btn-debugviews").get_attribute("class") or ""
            if "on" not in cls.split():
                page.click("#btn-debugviews")
                page.wait_for_timeout(2000)
                log("调试视图默认关，已点击开启（fntrace 采样器联动）")
            else:
                log("调试视图默认开（fntrace 采样器已联动开启）")
        except Exception as exc:
            log("btn-debugviews 检查失败: %s" % exc)

        # 展开全部面板
        page.evaluate(
            "document.querySelectorAll('details.panel').forEach(function(d){d.open=true})"
        )
        page.wait_for_timeout(500)

        # 01-04 全景
        shot("01-full-workbench", full=True)
        shot("02-topbar", "#topbar")
        shot("03-ops-grid", ".ops-grid")
        shot("03b-ops-bar", ".ops-bar")
        shot("04-canvas", "#canvas-wrap")

        # 05 卡片四区特写（前 3 张卡）
        for i in range(3):
            shot("05-card-%d" % i, page.locator("#columns .card").nth(i), wait=200)

        # 06-08 点击卡片 → 高亮联动 + BodyInspector/SixSlotViewer
        try:
            page.locator("#columns .card").first.click()
            page.wait_for_timeout(1000)
        except Exception as exc:
            log("点击卡片失败: %s" % exc)
        shot("06-card-selected-canvas", "#canvas-wrap")
        shot("07-body-inspector", "details.panel:has(#panel-inspector)")
        shot("08-six-slots", "details.panel:has(#panel-sixslots)")

        # 09-12 自动填充面板
        shot("09-event-tracer", "details.panel:has(#panel-events)")
        shot("10-engine-loop", "details.panel:has(#panel-frames)")
        shot("11-timer-heap", "details.panel:has(#panel-timers)")
        shot("12-subscription-table", "details.panel:has(#panel-subs)")

        # 13-15 PortInspector 三视图（默认 + 族注册表 + 匹配矩阵）
        shot("13-port-inspector-default", "details.panel:has(#panel-ports)")
        for label, sname in (("族注册表", "14-port-registry"), ("匹配矩阵", "15-port-match")):
            try:
                chip = page.locator("#panel-ports .chip", has_text=label)
                if chip.count() == 0:
                    chip = page.locator("#panel-ports").get_by_text(label, exact=False)
                chip.first.click()
                page.wait_for_timeout(600)
                shot(sname, "details.panel:has(#panel-ports)")
            except Exception as exc:
                record(sname, os.path.join(outdir, sname + ".png"), False,
                       "chip %s: %s" % (label, str(exc)[:120]))

        # 16-21 其余面板（含落盘快照触发 SnapshotViewer 记录）
        shot("16-formula-registry", "details.panel:has(#panel-formulas)")
        shot("17-function-tracer", "details.panel:has(#panel-fntrace)")
        try:
            page.click("#btn-persist")
            page.wait_for_timeout(1200)
        except Exception as exc:
            log("落盘快照失败: %s" % exc)
        shot("18-snapshot-viewer", "details.panel:has(#panel-snapshots)")
        shot("19-fail-isolation", "#panel-health-details")
        shot("20-refactor", "#panel-refactor-details")
        shot("21-linter", "#panel-linter-details")

        # 22-23 图例/帮助浮层
        try:
            page.click("#btn-legend")
            page.wait_for_timeout(600)
            shot("22-legend", "#legend")
            try:
                page.click("#btn-legend")
            except Exception:
                page.locator("#legend button").first.click()
            page.wait_for_timeout(300)
        except Exception as exc:
            record("22-legend", "", False, str(exc)[:160])
        try:
            page.click("#btn-help")
            page.wait_for_timeout(400)
            shot("23-help", "#help")
            try:
                page.click("#btn-help")
            except Exception:
                page.locator("#help button").first.click()
            page.wait_for_timeout(300)
        except Exception as exc:
            record("23-help", "", False, str(exc)[:160])

        # 24 模式状态机六模式（运行为默认已拍，此处拍其余五种后切回）
        for mode in ("design", "debug", "replay", "simulate", "present"):
            try:
                page.locator('#mode-bar [data-mode="%s"]' % mode).click()
                page.wait_for_timeout(900)
                shot("24-mode-%s" % mode, None)
            except Exception as exc:
                record("24-mode-%s" % mode, "", False, str(exc)[:120])
        try:
            page.locator('#mode-bar [data-mode="run"]').click()
            page.wait_for_timeout(900)
        except Exception:
            pass

        # 25 运行回测（业务合成基线）→ 权益曲线 + 摘要 + 任务区
        try:
            page.select_option("#dsl-select", "business")
            page.click("#btn-backtest")
            log("回测已触发，等待 run-summary…")
            deadline = time.time() + 90
            while time.time() < deadline:
                txt = (page.locator("#run-summary").inner_text(timeout=3000) or "").strip()
                if txt and txt != "等待数据…" and txt != "":
                    break
                page.wait_for_timeout(1500)
            page.wait_for_timeout(1500)
            shot("25-backtest-summary", "#ops-deck .ops-side")
            shot("25b-backtest-full", full=True)
        except Exception as exc:
            record("25-backtest-summary", "", False, str(exc)[:160])

        # 26-27 注入超限单 → 绩效列头拦截徽章 + 风控审计抽屉
        try:
            page.click("#btn-inject-risk")
            page.wait_for_timeout(1500)
            shot("26-risk-badge", "#columns")
            page.evaluate(
                "document.getElementById('audit-panel').classList.remove('hidden')"
            )
            page.wait_for_timeout(800)
            shot("27-audit-drawer", "#audit-panel")
        except Exception as exc:
            record("27-audit-drawer", "", False, str(exc)[:160])

        # 28-29 注入故障抽屉（注入一次，看失败隔离面板）
        try:
            page.click("#btn-fault")
            page.wait_for_timeout(500)
            page.evaluate(
                "(function(){var ds=document.querySelectorAll('.ops-drawer');"
                "for(var i=0;i<ds.length;i++){if(ds[i].querySelector('#btn-fault-inject'))"
                "{ds[i].classList.remove('hidden');return;}}})()"
            )
            page.wait_for_timeout(500)
            shot("28-fault-drawer", ".ops-drawer:has(#btn-fault-inject)")
            try:
                page.click("#btn-fault-inject")
                page.wait_for_timeout(1500)
                shot("29-fault-injected", ".ops-drawer:has(#btn-fault-inject)")
                shot("29b-fail-isolation", "#panel-health-details")
            except Exception as exc2:
                record("29-fault-injected", "", False, str(exc2)[:120])
        except Exception as exc:
            record("28-fault-drawer", "", False, str(exc)[:160])

        # 30 双进程分区（最后做，事后关闭恢复单进程）
        try:
            page.click("#btn-xproc")
            page.wait_for_timeout(2500)
            shot("30-xproc-canvas", "#canvas-wrap")
            shot("30b-xproc-topbar", "#topbar")
            page.click("#btn-xproc")
            page.wait_for_timeout(1500)
        except Exception as exc:
            record("30-xproc-canvas", "", False, str(exc)[:160])

        shot("31-final-full", full=True)
        browser.close()

    ok = sum(1 for r in results if r["ok"])
    log("采集完成：%d/%d 张成功" % (ok, len(results)))
    with open(os.path.join(outdir, "capture-log.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    return 0 if ok >= max(1, int(len(results) * 0.7)) else 1


if __name__ == "__main__":
    sys_exit = main()
    raise SystemExit(sys_exit)
