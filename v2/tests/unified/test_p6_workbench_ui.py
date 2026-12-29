"""P6：真实浏览器端到端（Chromium/Playwright）：自由设计工作台真实配置→校验→运行→编辑→发布→回滚。"""
from __future__ import annotations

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
    playwright = pytest.importorskip("playwright.sync_api")
    cfg = tmp_path / "cfg"
    _config(cfg)
    server, session, _thread = serve(cfg, port=0)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    try:
        with playwright.sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path="/usr/local/bin/chromium", args=["--no-sandbox"])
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
            assert "window" in page.locator(".state-summary").inner_text()

            # 2) 检查器真实编辑 limit=3 → 校验通过 → plan_hash 改变
            old_hash = session.state()["validation"]["plan_hash"]
            page.click(".card")
            page.fill("#inp-limit", "3")
            page.click("#btn-apply")
            page.wait_for_function(f"document.querySelector('#status').textContent.includes('{session.state()['validation']['plan_hash'][:10]}')")
            assert session.state()["validation"]["ok"] is True
            assert session.state()["validation"]["plan_hash"] != old_hash

            # 3) 非法参数（limit=0）被真实编译拒绝，状态栏显示校验失败
            page.fill("#inp-limit", "0")
            page.click("#btn-apply")
            page.wait_for_function("document.querySelector('#status').textContent.includes('失败')")
            assert session.state()["validation"]["ok"] is False

            # 4) 画布右键新建统一体（真实写入候选并出现在卡片）
            page.mouse.click(500, 300, button="right")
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

            # 6) 发布 + 回滚真实原子换目录
            page.click("#btn-publish")
            page.wait_for_function("document.querySelector('#status').textContent.includes('token:') && !document.querySelector('#status').textContent.includes('token:—')")
            assert session.last_token
            assert session.state()["last_token"]
            page.click("#btn-rollback")
            page.wait_for_function("document.querySelector('#status').textContent.includes('token:—')")
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
