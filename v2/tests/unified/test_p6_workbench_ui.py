"""P6：真实浏览器端到端（Chromium/Playwright）：自由设计工作台真实配置→校验→运行→编辑→发布→回滚。"""
from __future__ import annotations

import time
from pathlib import Path

import pytest
import yaml

from v2.tools.program_workbench_app import serve


def _write(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def _config(root: Path):
    _write(root / "streams" / "in.yaml", {"name": "in", "schema": "Sample", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(root / "streams" / "out.yaml", {"name": "out", "schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(root / "bodies" / "guard" / "body.yaml", {
        "id": "guard", "version": "1.0.0", "fn": "operator.window_guard", "params": {"limit": 5},
        "subscribe": [{"stream": "in", "backpressure": "block"}],
        "produce": [{"stream": "out", "payload": "snapshot"}],
        "ui": {"title": "Guard"}, "pos": {"x": 100, "y": 100},
    })


def test_real_chromium_workbench_run_edit_publish_rollback_and_canvas(tmp_path):
    from playwright.sync_api import sync_playwright
    from v2.tests.unified.browser_env import chromium_path
    cfg = tmp_path / "cfg"
    _config(cfg)
    server, session, _thread = serve(cfg, port=0)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=chromium_path(), args=["--no-sandbox"])
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(url)
            page.wait_for_selector(".card")
            assert page.locator(".card").count() == 1
            assert "guard" in page.locator(".card h3").inner_text().lower()

            # 1) 真实运行样本：点击运行按钮 → backend 真引擎 → 状态/输出显示
            page.fill("#sample-value", "4")
            page.click("#btn-run")
            page.wait_for_function("document.querySelector('#eng-out').textContent.includes('count')")
            assert "count" in page.locator("#eng-out").inner_text()
            assert "guard→sample" in page.locator("#eng-out").inner_text()
            assert "window" in page.locator(".state-summary").inner_text()
            # 强制视觉语法：schema 颜色、背压端口形状、事件标记、引擎/定时器/输出面板都来自真实数据
            assert page.locator(".state-summary").evaluate("e=>getComputedStyle(e.closest('.card')).borderColor") != ""
            # 共性层 15 元素可见 + 个性插槽（同源 ui 三阶段投影）
            assert page.locator(".role-tag").count() == 1 and page.locator(".timer-badge").count() == 1
            assert page.locator(".test-dot").count() == 1 and page.locator(".snapshot-ver").count() == 1
            assert page.locator(".module-strip .mod").count() == 11
            assert page.locator(".fold-btn").count() == 1 and page.locator(".personal").inner_text().strip()
            assert page.locator(".port.block").count() >= 1
            assert page.locator(".port.block").first.evaluate("e=>getComputedStyle(e).borderStyle") == "solid"
            in_txt = page.locator(".ports").inner_text()
            assert any(mark in in_txt for mark in ("●", "▲", "◆"))
            assert "loop=" in page.locator("#eng-loop").inner_text()
            assert "guard: L=" in page.locator("#eng-loop").inner_text()
            assert "定时器堆" in page.locator("#eng-timer").inner_text() and "fired=" in page.locator("#eng-timer").inner_text()
            # 协议统一体 + 三层结界必须真实可见（弹层来自同一引擎 API，不是隐藏 DOM）
            page.click("#wf-boundary")
            page.wait_for_selector("#proto-modal", state="visible")
            modal_txt = page.locator("#proto-content").inner_text()
            assert "协议统一体" in modal_txt and "协议汽泡" in modal_txt and "色身" in modal_txt and "生活环境" in modal_txt
            assert page.locator("#proto-content .proto-chip").count() == 8
            assert page.locator("#proto-content .boundary-layer").count() >= 4
            # 协议统一体可交互：点击后展示该统一体在协议引擎里的真实 state
            page.click('.proto-chip[data-unit="validator"]')
            assert '"checks"' in page.locator("#proto-unit-detail").inner_text()
            # 生活环境内统一体可交互：点击后回到画布并真实选中该统一体
            page.click('.bd-body[data-body="guard"]')
            page.wait_for_function("getComputedStyle(document.querySelector('#proto-modal')).display==='none'")
            assert page.locator("#inp-id").input_value() == "guard"
            # 背压约束不同 → 端口标记形状/线型立即改变（非静态）
            page.click(".card")
            page.select_option("#inp-bp", "alert")
            page.click("#btn-apply")
            page.wait_for_selector(".port.alert")
            assert page.locator(".port.alert").first.evaluate("e=>getComputedStyle(e).borderStyle") == "dotted"
            page.click(".card")
            page.select_option("#inp-bp", "block")
            page.click("#btn-apply")
            page.wait_for_selector(".port.block")

            # 2) 检查器真实编辑 limit=3 → 校验通过 → plan_hash 改变
            old_hash = session.state()["validation"]["plan_hash"]
            page.click(".card")
            page.fill("#inp-limit", "3")
            page.click("#btn-apply")
            deadline = time.time() + 10.0
            while time.time() < deadline and session.state()["validation"]["plan_hash"] == old_hash:
                page.wait_for_timeout(50)
            assert session.state()["validation"]["ok"] is True
            assert session.state()["validation"]["plan_hash"] != old_hash
            page.wait_for_function(f"document.querySelector('#status').textContent.includes('{session.state()['validation']['plan_hash'][:10]}')")

            # 3) 非法参数（limit=0）被真实编译拒绝，状态栏显示校验失败
            page.fill("#inp-limit", "0")
            page.click("#btn-apply")
            page.wait_for_function("document.querySelector('#status').textContent.includes('失败')")
            assert session.state()["validation"]["ok"] is False
            # 被拦配置必须出现真实红框（不是状态栏文字而已）
            page.wait_for_selector('.card[data-id="guard"].blocked')
            assert page.locator('.card[data-id="guard"].blocked').count() == 1
            assert page.locator('.card[data-id="guard"].blocked').evaluate("e=>getComputedStyle(e).outlineColor") != ""

            # 4) 画布右键新建统一体（真实写入候选并出现在卡片）
            page.evaluate("(()=>{const ev=new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:500,clientY:300,button:2});document.querySelector('#canvas-wrap').dispatchEvent(ev)})()")
            page.wait_for_selector("#ctxmenu", state="visible")
            page.click("#ctx-new")
            page.wait_for_function("document.querySelectorAll('.card').length === 2")
            assert page.locator(".card").count() == 2

            # 5) 滚轮缩放改变画布 transform（非静态）
            before_tf = page.eval_on_selector("#canvas", "e=>e.style.transform")
            page.mouse.move(400, 250)
            page.mouse.wheel(0, -240)
            page.wait_for_function(f"document.querySelector('#canvas').style.transform !== {before_tf!r}")
            assert page.eval_on_selector("#canvas", "e=>e.style.transform") != before_tf

            # 恢复合法 limit=3 后再发布（非法候选发布必须被拒绝）
            page.locator('.card[data-id="guard"]').click()
            page.fill("#inp-limit", "3")
            page.click("#btn-apply")
            page.wait_for_function("document.querySelector('#status').textContent.includes('校验:通过')")
            page.wait_for_function("!document.querySelector('.card[data-id=\"guard\"]').classList.contains('blocked')")
            assert page.locator('.card[data-id="guard"].blocked').count() == 0

            # 5.5) 右键空白完整菜单：事件/流/函数/分组/层/便签都创建真实候选文件并进设计元素面板
            for cid, kind in (("ctx-event", "event"), ("ctx-stream", "stream"), ("ctx-function", "function"),
                              ("ctx-group", "group"), ("ctx-layer", "layer"), ("ctx-note", "note")):
                page.evaluate("(()=>{const ev=new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:500,clientY:300,button:2});document.querySelector('#canvas-wrap').dispatchEvent(ev)})()")
                page.wait_for_selector("#ctxmenu", state="visible")
                page.click("#" + cid)
                page.wait_for_timeout(250)
                page.wait_for_timeout(200)
                st = page.evaluate("fetch('/api/state').then(r=>r.json())")
                if kind == "event":
                    assert st["design"]["events"]
                elif kind == "stream":
                    assert any(s["name"].startswith("stream.") for s in st["streams"])
            st = page.evaluate("fetch('/api/state').then(r=>r.json())")
            assert st["design"]["events"] and st["design"]["functions"] and st["design"]["groups"]
            assert st["design"]["layers"] and st["design"]["notes"]
            assert any(s["name"].startswith("stream.") for s in st["streams"])
            assert "events:" in page.locator("#structures").inner_text()

            # 卡片右键完整操作：查看快照/问题、插入子体、折叠/展开（双击与菜单同一卡片语法）
            guard = page.locator('.card[data-id="guard"]').first
            guard.click(button="right")
            page.wait_for_selector("#ctx-card", state="visible")
            assert page.locator("#ctx-card-snapshot").is_visible()
            page.click("#ctx-card-snapshot")
            page.wait_for_function("document.querySelector('#op-result').textContent.includes('snapshot_version')")
            guard.click(button="right")
            page.wait_for_selector("#ctx-card", state="visible")
            page.click("#ctx-card-problems")
            page.wait_for_function("document.querySelector('#op-result').textContent.includes('problems')")
            guard.click(button="right")
            page.wait_for_selector("#ctx-card", state="visible")
            page.click("#ctx-card-child")
            page.wait_for_function("document.querySelector('.card[data-id=\"guard\"] .child-area').textContent.includes('guard.child.1')")
            guard.click(button="right")
            page.wait_for_selector("#ctx-card", state="visible")
            page.click("#ctx-card-fold")
            page.wait_for_function("document.querySelector('.card[data-id=\"guard\"]').classList.contains('folded')")
            assert page.locator('.card[data-id="guard"] .fold-summary').is_visible()
            assert "含 1 子体摘要" in page.locator('.card[data-id="guard"] .fold-summary').inner_text()
            page.dblclick('.card[data-id="guard"] h3')
            page.wait_for_function("!document.querySelector('.card[data-id=\"guard\"]').classList.contains('folded')")

            # 恢复合法 limit=3 后再发布（非法候选发布必须被拒绝）
            page.click("#btn-publish")
            page.wait_for_function("document.querySelector('#status').textContent.includes('token:') && !document.querySelector('#status').textContent.includes('token:—')")
            assert session.last_token
            assert session.state()["last_token"]
            # 发布向导同样必须显示真实 token，不能出现 token=undefined
            page.click("#wf-publish")
            page.wait_for_selector("#wf-do-publish")
            page.click("#wf-do-publish")
            page.wait_for_function("document.querySelector('#status').textContent.includes('token:') && !document.querySelector('#status').textContent.includes('undefined')")
            assert "token:" in page.locator("#status").inner_text() and "undefined" not in page.locator("#status").inner_text()
            page.click("#btn-rollback")
            page.wait_for_function("document.querySelector('#status').textContent.includes('token:—')")
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
