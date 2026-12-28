#!/usr/bin/env python3
"""真实浏览器验证：活的生命系统说明书（全部函数与十环自动对应 / 架构图 / 生命循环）。"""
from __future__ import annotations

import json
import os
import shutil
import socket
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
EVID = ROOT / "v2/evidence/living-system"
from v2 import living_system as life  # noqa: E402
from v2.terminal.server import ExportSink, TerminalServer  # noqa: E402
from v2.workbench import Workbench  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402


def free_base() -> int:
    for base in range(25200, 27000, 2):
        socks = []
        try:
            for off in (0, 1):
                so = socket.socket(); so.bind(("127.0.0.1", base + off)); socks.append(so)
            return base
        except OSError:
            pass
        finally:
            for so in socks:
                so.close()
    raise RuntimeError("no free port pair")


def main() -> int:
    EVID.mkdir(parents=True, exist_ok=True)
    print("[1/8] 预生成真实仓库说明书…", flush=True)
    t0 = time.time()
    ov = life.overview(force=True)
    print(f"    modules={ov['stats']['modules']} functions={ov['stats']['functions']} rings={len(ov['life_rings'])} complete={ov['completeness']['complete']} ({time.time()-t0:.2f}s)", flush=True)
    base = free_base()
    tmp = Path(tempfile.mkdtemp(prefix="living-verify-"))
    cfg_dir, art_dir = tmp / "config", tmp / "artifacts"
    shutil.copytree(ROOT / "v2/config", cfg_dir); shutil.copytree(ROOT / "v2/artifacts", art_dir)
    wb = Workbench(cfg_dir, art_dir)
    srv = TerminalServer(ExportSink(), port=base, workbench=wb).start()
    checks: dict[str, bool] = {}
    details: dict[str, object] = {}
    errors: list[str] = []
    console_errors: list[str] = []
    shots: list[str] = []
    url = f"http://127.0.0.1:{base}/index.html?ws={base + 1}"
    try:
        with sync_playwright() as pw:
            exe = next((x for x in [os.environ.get("CHROMIUM_PATH", ""), "/usr/local/bin/chromium", shutil.which("chromium") or "", shutil.which("chromium-browser") or "", shutil.which("google-chrome") or ""] if x and Path(x).exists()), None)
            browser = pw.chromium.launch(executable_path=exe, headless=True, args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"])
            page = browser.new_page(viewport={"width": 1680, "height": 980}, device_scale_factor=1)
            page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))
            page.on("console", lambda m: console_errors.append(f"console:{m.type}: {m.text}") if m.type == "error" else None)
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#btn-living-manual", timeout=15000)

            print("[2/8] 打开生命说明书…", flush=True)
            page.click("#btn-living-manual")
            page.wait_for_selector("#life-summary .life-metric", timeout=45000)
            page.wait_for_function("document.querySelector('#life-subtitle').textContent.includes('真实源码自动扫描')", timeout=45000)
            summary = page.inner_text("#life-summary")
            checks["summary_pass"] = "PASS" in summary and "游离函数\n0" in summary.replace("游离函数 0", "游离函数\n0")
            ring_cards = page.locator("#life-panel-handbook .life-ring-card")
            checks["ten_ring_cards"] = ring_cards.count() == 10
            checks["sidebar_has_all_rings"] = page.locator("#life-rings .life-ring-btn").count() == 11
            checks["handbook_contains_manual_statement"] = "这是系统自己的说明书" in page.inner_text("#life-panel-handbook")
            shot = EVID / "01-handbook.png"; page.screenshot(path=str(shot)); shots.append(str(shot.relative_to(ROOT)))
            checks["summary_zero_scatter_metrics"] = "冗余候选" in summary and "42步主链可解析" in summary and "6/6" not in summary
            details["summary"] = summary.replace("\n", " ")[:400]

            print("[3/8] 生命环 → 函数 → 调用详情…", flush=True)
            page.click("#life-panel-handbook .life-ring-card[data-ring-pick='LS-03']")
            page.wait_for_selector("#life-ring-funcs .life-fn-link", timeout=15000)
            ring_detail = page.inner_text("#life-ring-detail")
            checks["ring_detail_ls03"] = "LS-03" in ring_detail and "约束成就" in ring_detail
            page.locator("#life-ring-funcs .life-fn-link").first.click()
            page.wait_for_selector("#life-detail .life-fn-detail", timeout=10000)
            detail_text = page.inner_text("#life-detail")
            checks["function_detail_has_calls"] = "调用方 CALLERS" in detail_text and "被调用方 CALLEES" in detail_text and "LS-03" in detail_text
            shot = EVID / "02-ring-and-function.png"; page.screenshot(path=str(shot)); shots.append(str(shot.relative_to(ROOT)))

            print("[4/8] 生命循环系统播放…", flush=True)
            page.click(".life-tab[data-life-tab='cycle']")
            page.wait_for_selector("#life-panel-cycle svg .life-node", timeout=10000)
            checks["cycle_has_10_nodes"] = page.locator("#life-panel-cycle svg [data-cycle-node]").count() == 10
            checks["cycle_has_10_edges"] = page.locator("#life-panel-cycle svg path[data-edge]").count() == 10
            before = page.inner_text("#life-cycle-status")
            page.click("#life-cycle-toggle")
            page.wait_for_timeout(1900)
            after = page.inner_text("#life-cycle-status")
            checks["cycle_play_advances"] = before != after
            checks["cycle_toggle_text"] = "暂停" in page.inner_text("#life-cycle-toggle")
            shot = EVID / "03-life-cycle.png"; page.screenshot(path=str(shot)); shots.append(str(shot.relative_to(ROOT)))
            page.click("#life-cycle-toggle")
            checks["cycle_pause_works"] = "播放" in page.inner_text("#life-cycle-toggle")
            details["cycle_status"] = [before, after]
            # R116：42 步真实生命主链
            page.wait_for_selector("#life-process-list .life-step", timeout=10000)
            checks["process_42_steps"] = page.locator("#life-process-list .life-step").count() == 42
            proc_before = page.inner_text("#life-process-status")
            page.locator("[data-process-delta='1']").first.click()
            page.wait_for_timeout(120)
            proc_after = page.inner_text("#life-process-status")
            checks["process_step_advances"] = proc_before != proc_after and "第 2/42 步" in proc_after
            page.click("#life-process-toggle")
            page.wait_for_timeout(900)
            proc_playing = page.inner_text("#life-process-status")
            checks["process_play_advances"] = proc_playing != proc_after
            page.click("#life-process-toggle")
            checks["process_pause_works"] = "播放" in page.inner_text("#life-process-toggle")
            page.locator("#life-process-box").scroll_into_view_if_needed()
            shot = EVID / "08-life-process.png"; page.screenshot(path=str(shot)); shots.append(str(shot.relative_to(ROOT)))
            details["process_status"] = [proc_before, proc_after, proc_playing]

            print("[5/8] 系统架构图 → 生命原理 → 层级筛选…", flush=True)
            page.click(".life-tab[data-life-tab='arch']")
            page.wait_for_selector("#life-panel-arch svg [data-tier-pick]", timeout=10000)
            checks["arch_has_tiers"] = page.locator("#life-panel-arch svg g[data-tier-pick]").count() == 4
            checks["arch_has_rings"] = page.locator("#life-panel-arch svg g[data-ring-pick]").count() == 10
            link_count = page.locator("#life-panel-arch svg path").count()
            checks["arch_has_links"] = link_count == len(ov["architecture"]["links"]) and link_count >= 10
            shot = EVID / "04-architecture.png"; page.screenshot(path=str(shot)); shots.append(str(shot.relative_to(ROOT)))
            # R116：生命原理（三界五蕴四大 · 五行生克制化 · 阴阳十四对 · LC/LF）
            page.wait_for_selector("#life-arch-principle [data-arch-tab]", timeout=10000)
            checks["arch_principle_6_subtabs"] = page.locator("#life-arch-subtabs [data-arch-tab]").count() == 6
            page.click("[data-arch-tab='skandhas']"); page.wait_for_timeout(150)
            checks["principle_skandhas_5"] = page.locator("#life-arch-detail .life-principle-card").count() == 5
            page.click("[data-arch-tab='elements']"); page.wait_for_timeout(150)
            checks["principle_elements_4"] = page.locator("#life-arch-detail .life-principle-card").count() == 4
            page.click("[data-arch-tab='realms']"); page.wait_for_timeout(150)
            checks["principle_realms_8rows"] = page.locator("#life-arch-detail table tbody tr").count() == 8
            page.click("[data-arch-tab='yinyang']"); page.wait_for_timeout(150)
            checks["principle_yinyang_14rows"] = page.locator("#life-arch-detail table tbody tr").count() == 14
            page.click("[data-arch-tab='lclf']"); page.wait_for_timeout(150)
            checks["principle_lclf_28rows"] = page.locator("#life-arch-detail .life-principle-row").count() == 28
            page.click("[data-arch-tab='phases']"); page.wait_for_selector("#life-wuxing-svg", timeout=10000)
            checks["wuxing_5_nodes"] = page.locator("#life-wuxing-svg [data-arch-phase]").count() == 5
            checks["wuxing_sheng_5"] = page.locator("#life-wuxing-svg .life-sheng-edge").count() == 5
            checks["wuxing_ke_5"] = page.locator("#life-wuxing-svg .life-ke-edge").count() == 5
            page.click("#life-wuxing-svg [data-arch-phase='火']"); page.wait_for_timeout(200)
            checks["wuxing_click_swap_detail"] = "火（炎上·动力）" in page.inner_text("#life-arch-detail .life-principle-card")
            page.locator("#life-arch-principle").scroll_into_view_if_needed()
            shot = EVID / "09-life-principles.png"; page.screenshot(path=str(shot)); shots.append(str(shot.relative_to(ROOT)))
            # 从五行行下钻真实函数（files 筛选）
            page.locator("#life-arch-detail .life-principle-card [data-arch-files]").first.click()
            page.wait_for_selector("#life-panel-funcs.active #life-func-table tr[data-fn-id]", timeout=15000)
            files_txt = page.inner_text("#life-func-count")
            checks["principle_drilldown_files"] = "仅显示来源文件筛选" in page.inner_text("#life-panel-funcs") and not files_txt.startswith(f"共 {ov['stats']['functions']} 个函数")
            page.click("#life-files-clear")
            page.wait_for_function(f"document.querySelector('#life-func-count').textContent.includes('共 {ov['stats']['functions']} 个函数')", timeout=15000)
            checks["files_clear_restores_all"] = True
            page.click(".life-tab[data-life-tab='arch']")
            page.wait_for_selector("#life-panel-arch.active svg g[data-tier-pick]", timeout=10000)
            page.click("#life-panel-arch svg g[data-tier-pick='runtime']")
            page.wait_for_selector("#life-panel-funcs.active #life-func-table tr[data-fn-id]", timeout=15000)
            count_txt = page.inner_text("#life-func-count")
            details["runtime_filter_count"] = count_txt
            checks["arch_click_filters_runtime"] = f"共 {ov['stats']['by_tier']['runtime']} 个函数" in count_txt

            print("[6/8] 全部函数搜索与详情…", flush=True)
            page.click("#life-func-reset")
            page.wait_for_function(f"document.querySelector('#life-func-count').textContent.includes('共 {ov['stats']['functions']} 个函数')", timeout=15000)
            checks["funcs_reset_all"] = True
            page.fill("#life-func-q", "Engine.step")
            page.press("#life-func-q", "Enter")
            page.wait_for_function("document.querySelector('#life-func-count').textContent.includes('共 1 个函数')", timeout=15000)
            checks["funcs_search_single"] = page.locator("#life-func-table tr[data-fn-id]").count() == 1
            page.locator("#life-func-table tr[data-fn-id]").first.click()
            page.wait_for_selector("#life-detail .life-fn-detail", timeout=10000)
            dtext = page.inner_text("#life-detail")
            checks["engine_step_detail"] = "Engine.step" in dtext and "LS-02" in dtext and "CALLERS" in dtext
            shot = EVID / "05-functions-detail.png"; page.screenshot(path=str(shot)); shots.append(str(shot.relative_to(ROOT)))

            print("[7/8] 约束成就与可完善筛选…", flush=True)
            page.click(".life-tab[data-life-tab='constraints']")
            page.wait_for_selector("#life-panel-constraints .life-constraint-row", timeout=10000)
            total_rows = page.locator("#life-panel-constraints .life-constraint-row").count()
            checks["constraints_99_rows"] = total_rows == len(ov["constraints"]) == 99
            first_group = page.locator("#life-panel-constraints .life-constraint-group b").first.inner_text()
            checks["constraint_group_uses_real_name"] = bool(first_group) and not first_group.strip().isdigit() and len(first_group) >= 2
            page.locator("#life-panel-constraints .life-constraint-group").first.click()
            page.wait_for_timeout(200)
            filtered_rows = page.locator("#life-panel-constraints .life-constraint-row").count()
            checks["constraint_group_filters"] = 0 < filtered_rows < total_rows
            shot = EVID / "06-constraints.png"; page.screenshot(path=str(shot)); shots.append(str(shot.relative_to(ROOT)))
            page.click(".life-tab[data-life-tab='improve']")
            page.wait_for_selector("#life-panel-improve .life-imp-card", timeout=10000)
            checks["improve_cards_present"] = page.locator("#life-panel-improve .life-imp-card").count() >= 1
            shot = EVID / "07-improvements.png"; page.screenshot(path=str(shot)); shots.append(str(shot.relative_to(ROOT)))
            page.locator("#life-panel-improve [data-func-q]").first.click()
            page.wait_for_selector("#life-panel-funcs.active #life-func-table tr[data-fn-id]", timeout=15000)
            checks["improve_click_filters_funcs"] = "共" in page.inner_text("#life-func-count") and page.locator("#life-func-table tr[data-fn-id]").count() > 0
            details["improve_filter_count"] = page.inner_text("#life-func-count")

            print("[8/8] 重新扫描…", flush=True)
            page.click("#life-refresh")
            page.wait_for_function("document.querySelector('#life-refresh').textContent === '重新扫描' && document.querySelector('#life-summary .life-metric')", timeout=60000)
            checks["refresh_reloads_real_scan"] = "PASS" in page.inner_text("#life-summary") and "真实源码自动扫描" in page.inner_text("#life-subtitle")
            browser.close()
    except Exception as exc:
        errors.append(f"{type(exc).__name__}: {exc}")
    finally:
        srv.stop() if hasattr(srv, "stop") else None

    # ?ws=port+1 已按服务器约定连接；任何 console error / pageerror 都应视为缺陷（不再豁免）
    relevant_errors = [e for e in console_errors if ("life" in e.lower() or e.startswith("pageerror") or "websocket" in e.lower())]
    ok = bool(checks) and all(checks.values()) and not errors and not relevant_errors
    out = {
        "evidence": "LIVING-SYSTEM-UI-VERIFY", "url": url, "ok": ok, "checks": checks,
        "details": details, "errors": errors, "console_errors_relevant": relevant_errors,
        "console_errors_all": console_errors[:20], "screenshots": shots,
        "overview": {"stats": ov["stats"], "completeness": ov["completeness"]},
        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    (EVID / "verify.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": ok, "checks": checks, "errors": errors, "relevant_errors": relevant_errors, "screenshots": len(shots)}, ensure_ascii=False), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())