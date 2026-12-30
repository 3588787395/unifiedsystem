"""P6：真实浏览器端到端（Chromium/Playwright）：RenderFrame 单通道 + 自由设计工作台。

新界面固定 Canvas 显示终端消费 /api/render-events；DOM 仅做导航/检查器/工作流面板。
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import yaml

from v2.tools.program_workbench_app import serve

ROOT = Path(__file__).resolve().parents[3]
PROGRAMS = ROOT / "v2/resources/programs"


def _write(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def _config(root: Path):
    _write(root / "streams" / "in.yaml", {"name": "in", "schema": "Sample", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(root / "streams" / "out.yaml", {"name": "out", "schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(root / "events" / "risk.yaml", {"kind": "risk", "category": "Event", "streams": ["in"]})
    _write(root / "bodies" / "guard" / "body.yaml", {
        "id": "guard", "version": "1.0.0", "fn": "operator.window_guard", "params": {"limit": 5},
        "subscribe": [{"stream": "in", "backpressure": "block"}],
        "produce": [{"stream": "out", "payload": "snapshot"}],
        "ui": {"title": "Guard"}, "pos": {"x": 100, "y": 100},
    })


def _wait_body(page, bid, pred="true"):
    page.wait_for_function(
        "(args)=>{const w=window.__wb; if(!w) return false; const st=w.state(); const p=st.prims.find(x=>x.id==='card:'+args.bid); return !!p && (" + pred + ");}",
        arg={"bid": bid}, timeout=10000)


def _card_pt(page, bid):
    pt = page.evaluate(
        """(bid)=>{const st=window.__wb.state(); const p=st.prims.find(x=>x.id==='card:'+bid)||st.prims.find(x=>x.body_id===bid&&x.layer==='cards');
        if(!p) return null; let wx,wy; const pts=p.points||[];
        if(pts.length){const xs=pts.map(q=>q[0]), ys=pts.map(q=>q[1]); wx=(Math.min(...xs)+Math.max(...xs))/2; wy=(Math.min(...ys)+Math.max(...ys))/2;}
        else {wx=p.x+(p.w||0)/2; wy=p.y+(p.h||0)/2;}
        const b=document.getElementById('viewport').getBoundingClientRect(); const [sx,sy]=window.__wb.w2s(wx,wy); return [b.left+sx,b.top+sy];}""", bid)
    assert pt, f"card {bid} not in render frame"
    return pt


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
            page = browser.new_page(viewport={"width": 1440, "height": 940})
            errors, reqs, consoles = [], [], []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on("console", lambda m: consoles.append(m.text) if m.type == "error" else None)
            page.on("request", lambda r: reqs.append(r.url))
            page.goto(url)
            page.wait_for_function("window.__renderPerf && window.__renderPerf.seq>=1")
            page.wait_for_function("document.querySelector('#inspector').textContent.includes('guard')")
            page.wait_for_function("document.querySelector('#status-val').textContent.includes('校验 通过')")
            _wait_body(page, "guard", "p.type==='polygon'&&p.visual_class==='operator'")
            # 单一视觉通道：浏览器不直接取 /api/state 或 /api/events，也不在浏览器里计算视觉语法。
            html = page.content()
            for forbidden in ("/api/state", "/api/events", "animateMotion", "schemaColor(", "portClass(", "eventShape("):
                assert forbidden not in html, forbidden
            page.wait_for_timeout(300)
            api_paths = {r.replace(url, "/").split("?")[0] for r in reqs if "/api/" in r}
            assert "/api/render-events" in api_paths
            assert "/api/state" not in api_paths and "/api/events" not in api_paths
            panel_api = {"/api/completion", "/api/test-layers", "/api/review", "/api/generate",
                         "/api/audit", "/api/collab", "/api/ai/suggest", "/api/definition"}
            assert not (api_paths & panel_api), api_paths & panel_api
            # 完成六件事面板自动取真实结果（单统一体无删除对照 => C6 红）
            page.wait_for_function("document.querySelector('#completion-panel').textContent.includes('C1 ✅')")
            st = page.evaluate("window.__wb.state()")
            prims = {x["id"]: x for x in st["prims"]}
            assert prims["card:guard"]["type"] == "polygon" and prims["card:guard"]["shape"] == "operator_hex"
            assert prims["card:guard"]["stroke"] == "#ffffff"  # 选中高亮
            # 三层结界 + 8 协议统一体徽标 + 端口/连线/粒子全部来自服务端 RenderFrame
            for pid in ("boundary:bubble", "boundary:colorbody", "boundary:life"):
                assert pid in prims
            for name in ("designer", "validator", "compiler", "renderer", "dashboard", "log", "dynamic_graph", "test_runner"):
                assert f"protocol:{name}" in prims
            link_ids = [pid for pid in prims if pid.startswith("link:")]
            assert link_ids == []  # 单 guard 无上游生产者，不伪造连线
            # 检查器/对象导航是服务端 ui 载荷的 DOM 投影
            assert "guard" in page.locator("#body-list").inner_text().lower()
            assert "operator_hex" in page.locator("#inspector").inner_text()

            # 1) 检查器真实编辑 limit=3 → 校验通过 → plan_hash 改变 → SSE 帧更新
            old_hash = session.state()["validation"]["plan_hash"]
            page.fill("#inp-title", "Guard-X")
            page.fill(".param-row .pval", "3")
            page.click("#btn-apply")
            deadline = time.time() + 10.0
            while time.time() < deadline and session.state()["validation"]["plan_hash"] == old_hash:
                page.wait_for_timeout(50)
            assert session.state()["validation"]["ok"] is True
            assert session.state()["validation"]["plan_hash"] != old_hash
            page.wait_for_function(f"document.querySelector('#status-plan').textContent.includes('{session.state()['validation']['plan_hash'][:10]}')")
            _wait_body(page, "guard", "p.content==='Guard-X'")
            # 旧结果失效：变更后未重新生成/测试/审查，不能显示旧通过
            assert session._last_generate is None and session._last_test is None and session._last_review is None
            n_req = len(reqs)
            page.click('#wf-tabs button[data-wf="test"]')
            page.wait_for_function("document.querySelector('#wf-content').textContent.includes('测试分层')")
            page.wait_for_timeout(150)
            tab_paths = {r.replace(url, "/").split("?")[0] for r in reqs[n_req:] if "/api/" in r}
            assert not (tab_paths & panel_api), tab_paths & panel_api
            _wait_body(page, "guard", "p.visual_class==='operator'")

            # 2) 真实运行样本：点击运行按钮 → backend 真引擎 → 引擎/状态/事件调试数据显示
            page.click("#btn-run")
            page.wait_for_function("document.querySelector('#status-runtime').textContent.includes('loop')")
            assert session.runtime_view and session.runtime_view.get("loop_count", 0) >= 0
            debug = page.evaluate("window.__wb.state().ui.debug")
            assert debug["E"] and isinstance(debug["E"]["rows"], list)
            assert "loop_count" in json.dumps(debug["N"])
            page.click('#dev-tabs button[data-dev="N"]')
            assert "loop_count" in page.locator("#dev-content").inner_text()
            for tab, needles in (("O", ("统一体检查", "window_guard")), ("T", ("定时器堆", "stats")),
                                 ("U", ("六槽", "state_bytes")), ("P", ("端口", "族A", "标记=circle", "schema=Sample")),
                                 ("F", ("函数调用", "window_guard"))):
                page.click(f'#dev-tabs button[data-dev="{tab}"]')
                txt = page.locator("#dev-content").inner_text()
                assert all(n in txt for n in needles), (tab, txt[:200])

            # 3) 非法参数（limit=0）被真实编译拒绝，画布卡片红框 + 状态栏失败
            page.fill(".param-row .pval", "0")
            page.click("#btn-apply")
            page.wait_for_function("document.querySelector('#status-val').textContent.includes('失败')")
            assert session.state()["validation"]["ok"] is False
            _wait_body(page, "guard", "p.blocked===true && p.stroke==='#ef4444'")
            blocked = page.evaluate("window.__wb.state().prims.filter(x=>x.id&&x.id.startsWith('card:guard')).map(x=>x.id)")
            assert "card:guard:problem" in blocked or "card:guard" in blocked
            # 4) 画布空白右键新建统一体（真实写入候选并出现新卡片）
            box = page.locator("#viewport").bounding_box()
            blank_x, blank_y = box["x"] + 20, box["y"] + box["height"] - 20
            page.mouse.click(blank_x, blank_y, button="right")
            page.wait_for_selector("#ctx-menu", state="visible")
            assert "新建统一体" in page.locator("#ctx-menu").inner_text()
            page.locator("#ctx-menu .mi", has_text="新建统一体").click()
            page.wait_for_function("document.querySelectorAll('#body-list .body-item').length>=2 && window.__wb.state().ui.bodies.length>=2")
            assert len(session._safe_cfg()["bodies"]) == 2
            page.wait_for_timeout(200)
            # 4b) 画布空白右键新建事件/流/函数/分组/层/便签：写入候选文件并真实反映到渲染帧
            plural = {"event": "events", "stream": "streams", "function": "functions",
                      "group": "groups", "layer": "layers", "note": "notes"}
            for label, kind in (("新建事件", "event"), ("新建流", "stream"), ("新建函数", "function"),
                                ("新建分组", "group"), ("新建层", "layer"), ("新建便签", "note")):
                before = {(it["kind"], it["name"]) for it in session._design_artifacts()["items"]}
                pt = page.evaluate("""()=>{
                  const b=document.getElementById('viewport').getBoundingClientRect();
                  const cards=window.__wb.state().prims.filter(p=>p.layer==='cards'&&p.body_id);
                  const hit=(wx,wy)=>cards.some(p=>{const pts=p.points||[];
                    if(pts.length){const xs=pts.map(q=>q[0]),ys=pts.map(q=>q[1]);return wx>=Math.min(...xs)-4&&wx<=Math.max(...xs)+4&&wy>=Math.min(...ys)-4&&wy<=Math.max(...ys)+4;}
                    return p.w!=null&&wx>=p.x-4&&wx<=p.x+p.w+4&&wy>=p.y-4&&wy<=p.y+p.h+4;});
                  const w=window.__wb.state();
                  for(let sy=24;sy<b.height-20;sy+=34)for(let sx=20;sx<b.width-20;sx+=46){
                    const wx=(sx-w.tx)/w.scale, wy=(sy-w.ty)/w.scale;
                    if(!hit(wx,wy))return [b.left+sx,b.top+sy];
                  }return null;}""")
                assert pt, "no blank canvas point"
                page.mouse.click(pt[0], pt[1], button="right")
                page.wait_for_selector("#ctx-menu", state="visible")
                assert label in page.locator("#ctx-menu").inner_text()
                page.locator("#ctx-menu .mi", has_text=label).click()
                deadline = time.time() + 10.0
                new_item = None
                while time.time() < deadline:
                    items = session._design_artifacts()["items"]
                    new_item = next((it for it in items if it["kind"] == kind and (it["kind"], it["name"]) not in before), None)
                    if new_item:
                        break
                    page.wait_for_timeout(50)
                assert new_item, f"{kind} artifact not created"
                pid = f"design:{kind}:{new_item['name']}"
                page.wait_for_function("(pid)=>window.__wb.state().prims.some(p=>p.id===pid)", arg=pid, timeout=10000)
                assert (session.candidate.dir / plural[kind] / f"{new_item['name']}.yaml").is_file()
            # 5) 滚轮缩放改变缩放比例与视图
            z0 = page.locator("#hud-zoom").inner_text()
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            page.mouse.wheel(0, -240)
            page.wait_for_function(f"document.querySelector('#hud-zoom').textContent !== {z0!r}")

            # 5.5) 恢复合法 limit=3 → 校验通过 → 红框消失（新 body 默认配置也合法）
            page.locator('#body-list .body-item[data-id="guard"]').click()
            page.wait_for_function("document.querySelector('.body-item[data-id=\"guard\"]').classList.contains('sel') && document.querySelector('#inspector').textContent.includes('guard')")
            page.fill(".param-row .pval", "3")
            page.click("#btn-apply")
            page.wait_for_function("document.querySelector('#status-val').textContent.includes('校验 通过')")
            assert session.state()["validation"]["ok"] is True
            _wait_body(page, "guard", "p.blocked===false")

            # 6) 卡片右键：查看快照 / 插入子体 / 折叠展开（真实写回候选）
            gx, gy = _card_pt(page, "guard")
            page.mouse.click(gx, gy, button="right")
            page.wait_for_selector("#ctx-menu", state="visible")
            page.locator("#ctx-menu .mi", has_text="查看快照").click()
            page.wait_for_function("document.querySelector('#toast').textContent.includes('快照版本')")
            gx, gy = _card_pt(page, "guard")
            page.mouse.click(gx, gy, button="right")
            page.wait_for_selector("#ctx-menu", state="visible")
            page.locator("#ctx-menu .mi", has_text="插入子体").click()
            page.wait_for_function("(()=>{const st=window.__wb.state(); return st.prims.some(p=>p.id&&p.id.includes('guard.child.1'));})()")
            assert next(b for b in session._safe_cfg()["bodies"] if b["id"] == "guard")["children"][0]["id"] == "guard.child.1"
            gx, gy = _card_pt(page, "guard")
            page.mouse.click(gx, gy, button="right")
            page.wait_for_selector("#ctx-menu", state="visible")
            page.locator("#ctx-menu .mi", has_text="折叠/展开").click()
            page.wait_for_function("window.__wb.state().prims.some(p=>p.id==='card:guard:fold'&&p.text.includes('▸ 子体 1'))")
            gx, gy = _card_pt(page, "guard")
            page.mouse.dblclick(gx, gy)
            page.wait_for_function("window.__wb.state().prims.some(p=>p.id==='card:guard.child.1') && !window.__wb.state().prims.some(p=>p.id==='card:guard:fold'&&p.text.includes('▸ 子体 1'))")

            # 7) 拖拽卡片：写回候选 pos 并触发新帧（等双击判定窗口结束）
            page.wait_for_timeout(450)
            old_pos = dict(next(b for b in session._safe_cfg()["bodies"] if b["id"] == "guard")["pos"])
            gx, gy = _card_pt(page, "guard")
            page.mouse.move(gx, gy)
            page.mouse.down()
            page.mouse.move(gx + 46, gy + 26, steps=6)
            page.mouse.up()
            deadline = time.time() + 8.0
            while time.time() < deadline and next(b for b in session._safe_cfg()["bodies"] if b["id"] == "guard")["pos"] == old_pos:
                page.wait_for_timeout(100)
            assert next(b for b in session._safe_cfg()["bodies"] if b["id"] == "guard")["pos"] != old_pos

            # 8) 发布向导（门禁/回滚点/发布说明）→ 发布 → 回滚（原子换目录 + RenderFrame 徽标随帧更新）
            page.click("#btn-publish")
            page.wait_for_selector("#publish-modal.open")
            gates_txt = page.locator("#publish-gates").inner_text()
            assert "协议校验" in gates_txt and "回滚点" in gates_txt and "三层结界" in gates_txt
            page.fill("#publish-note", "浏览器发布向导验证")
            page.click("#btn-pub-confirm")
            page.wait_for_function("document.querySelector('#status-publish').textContent.includes('已发布')")
            assert session.last_token and session.state()["last_token"]
            assert any(r.get("action") == "publish_note" and "浏览器发布向导验证" in json.dumps(r.get("detail", {}), ensure_ascii=False)
                       for r in session.audit().get("rows", []))
            page.click("#btn-rollback")
            page.wait_for_function("document.querySelector('#status-publish').textContent.includes('未发布')")
            assert not errors, errors
            assert not consoles, consoles
            browser.close()
    finally:
        server.shutdown()
        server.server_close()