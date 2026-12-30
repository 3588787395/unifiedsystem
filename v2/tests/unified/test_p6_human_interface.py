"""H1–H25：人工操作界面作为第一入口：生成/审查/测试/审计/协作/AI/搜索/撤销重做/布局真实可用。"""
from pathlib import Path
import yaml

from v2.tools.program_workbench_app import WorkbenchSession, serve

ROOT = Path(__file__).resolve().parents[3]
PROGRAMS = ROOT / "v2/resources/programs"


def _write(p: Path, d):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")


def _cfg(root: Path):
    _write(root / "streams/in.yaml", {"name": "in", "schema": "Sample", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(root / "streams/out.yaml", {"name": "out", "schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0"})
    for bid, out in (("g1", "out"), ("g2", "out")):
        _write(root / f"bodies/{bid}/body.yaml", {
            "id": bid, "version": "1.0.0", "fn": "operator.window_guard", "params": {"limit": 4},
            "subscribe": [{"stream": "in", "backpressure": "block"}],
            "produce": [{"stream": out, "payload": "snapshot"}],
            "ui": {"title": bid.upper()}, "pos": {"x": 100, "y": 100},
        })


def test_workflow_backend_generate_review_test_audit_collab_ai_search_undo_layout(tmp_path):
    cfg = tmp_path / "cfg"; _cfg(cfg)
    s = WorkbenchSession(cfg, programs_dir=PROGRAMS)
    g1 = s.generate_preview()
    assert g1["ok"] and g1["artifact_hash"] and g1["files"] and g1["summary"]["units"] == 2
    assert '"generator":"meta.program"' in g1["files"][0]["preview"]
    upd = s.update_body("g1", {"params": {"limit": 9}})
    assert upd["ok"]
    g2 = s.generate_preview()
    assert g2["ok"] and g2["artifact_hash"] != g1["artifact_hash"] and g2["diff"]
    rev = s.review()
    assert rev["ok"] and any(d["id"] == "g1" and d["change"] == "modified" for d in rev["definition_diff"])
    assert rev["generate_diff"] and rev["generate_diff"][-1]["changed"] is True
    tl = s.test_layers()
    assert tl["ok"] and len(tl["layers"]) >= 4 and all(x["ok"] for x in tl["layers"])
    # 协作：评论/任务/锁/变更集真实落盘
    assert s.collab({"action": "comment", "body_id": "g1", "author": "reviewer", "text": "检查窗口"})["ok"]
    c = s.collab({"action": "task", "title": "补测试", "body_id": "g2"}); assert c["ok"] and c["tasks"]
    c = s.collab({"action": "lock", "holder": "alice"}); assert c["lock"]["holder"] == "alice"
    assert s.collab({"action": "unlock"})["lock"] is None
    assert s.collab({"action": "changeset", "name": "cs-1"})["changesets"]
    # AI 建议：缺 ui 生成建议，采纳写回定义，拒绝保留
    s.update_body("g1", {"params": {"limit": 0}})
    sug = s.ai_suggest()["suggestions"]
    assert any(x["id"] == "ai-limit-g1" for x in sug)
    ap = s.ai_apply("ai-limit-g1"); assert ap["ok"] and any(b.get("id") == "g1" and b.get("params", {}).get("limit") == 8 for b in ap["state"]["bodies"])
    assert s.ai_reject("ai-limit-g1")["ok"] and "ai-limit-g1" in s.ai_suggest()["rejected"]
    rv = s.review_decision_workbench({"action": "approve", "note": "审查通过"})
    assert rv["ok"] and s._collab_load()["review_decisions"][-1]["note"] == "审查通过"
    bad = s.review_decision_workbench({"action": "unknown"})
    assert bad["ok"] is False and "未知审查动作" in bad["issues"][0]
    assert any(r["action"] == "review.approve" for r in s.audit()["rows"])
    # 审计时间线含真实动作并可筛选
    au = s.audit(); acts = {r["action"] for r in au["rows"]}
    assert {"generate", "review", "test", "collab.comment", "ai.apply", "ai.reject"} <= acts
    assert all(r["action"] == "generate" for r in s.audit("generate")["rows"])
    # 全局搜索
    sr = s.search("g1"); assert any(x["type"] == "body" and x["id"] == "g1" for x in sr["results"])
    assert any(x["type"] == "stream" for x in s.search("in")["results"])
    # 事件/流契约编辑：写入候选配置并进入审计
    uc = s.update_contract({"kind": "stream", "name": "in", "patch": {"version": "2.0.0", "capacity": 2048}})
    assert uc["ok"] and any(x.get("name") == "in" and x.get("version") == "2.0.0" and x.get("capacity") == 2048 for x in s._safe_cfg().get("streams", []))
    ue = s.update_contract({"kind": "event", "name": "", "patch": {"name": "risk", "category": "Event", "streams": "in", "payload": {"type": "object"}}})
    assert ue["ok"] and (s.candidate.dir / "events/risk.yaml").is_file()
    badc = s.update_contract({"kind": "stream", "name": "in", "patch": {"capacity": 0}})
    assert badc["ok"] is False and "capacity" in badc["issues"][0]
    assert any(r["action"] == "contract.update" for r in s.audit()["rows"])
    # 撤销/重做真实恢复候选目录
    s.update_body("g2", {"params": {"limit": 12}})
    s.undo(); assert next(b for b in s.state()["bodies"] if b["id"] == "g2")["params"]["limit"] == 4
    s.redo(); assert next(b for b in s.state()["bodies"] if b["id"] == "g2")["params"]["limit"] == 12
    # 布局保存
    assert s.layout({"mode": "review", "activeTab": "audit", "zoom": 1.2})["ok"]
    assert s.layout()["layout"]["mode"] == "review"
    # 运行样本后快照元数据来自真实 engine.snapshot()
    assert s.run({})["ok"] is True
    snap = s._ui_model()["workflow"]["snapshots"]
    assert snap["rows"] and all({"body_id", "version", "hash", "size"} <= set(r) for r in snap["rows"])
    assert snap["tree_digest"] and any(r["body_id"] == "g1" and r["size"] > 0 for r in snap["rows"])
    # 模块开关 / 定时编辑 / DSL 双向编辑（H3/H4/H2）
    mods = {k: True for k in ("subscribe", "produce", "timer", "children", "snapshot", "persist", "observe", "control", "migration", "ui", "view")}
    mods["observe"] = False
    assert s.update_body("g1", {"modules": mods, "timer": [{"kind": "tick", "interval": 2, "end_time": "inf"}]})["ok"]
    b1 = next(b for b in s.state()["bodies"] if b["id"] == "g1")
    assert b1["modules"]["observe"] is False and b1["timer"][0]["kind"] == "tick"
    dsl = yaml.safe_dump(b1, allow_unicode=True)
    assert s.replace_definition("g1", dsl)["ok"]
    assert s.replace_definition("g1", "not: [valid")["ok"] is False
    # 异常六规则：真实 counters/states/tests/timer 数据驱动
    import time
    assert s.update_body("g2", {"timer": [{"kind": "tick", "interval": 1, "end_time": "inf"}]})["ok"]
    s.runtime_view = dict(s.runtime_view); s.runtime_view["counters"] = {"g1": {"in": 2, "out": 0}, "g2": {"in": 0, "out": 0}}
    s.runtime_view["states"] = {"g2": {"timeout": True}}
    s.runtime_view["outputs"] = []
    s._last_test = {"ok": False, "layers": [{"name": "g1", "ok": False, "detail": "g1 failed"}]}
    s._anomaly_since = {"g1": time.time() - 4}
    an = s._ui_model()["anomalies"]
    g1codes = {a["code"] for a in an.get("g1", [])}; g2codes = {a["code"] for a in an.get("g2", [])}
    assert {"no_output_3s", "test_failed"} <= g1codes
    assert {"timer_idle", "timer_overdue"} <= g2codes
    # state 未初始化 + 流断开
    assert s.update_body("g2", {"state": {"schema": "g2.state", "version": "1.0.0", "fields": {"x": "int"}},
                               "subscribe": [{"stream": "out", "backpressure": "block"}]})["ok"]
    s.runtime_view["states"] = {}; s.runtime_view["counters"] = {"g1": {"in": 0, "out": 3}, "g2": {"in": 0, "out": 0}}
    an2 = s._ui_model()["anomalies"]
    assert any(a["code"] == "state_uninitialized" for a in an2.get("g2", []))
    assert any(a["code"] == "stream_disconnect" for a in an2.get("g2", []))


def test_real_browser_workflow_panels_search_ai_collab_and_layout(tmp_path):
    from playwright.sync_api import sync_playwright
    from v2.tests.unified.browser_env import chromium_path
    cfg = tmp_path / "cfg"; _cfg(cfg)
    server, session, _thread = serve(cfg, port=0)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=chromium_path(), args=["--no-sandbox"])
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(url)
            page.wait_for_function("window.__renderPerf && window.__renderPerf.seq>=1")
            page.wait_for_selector('#body-list .body-item[data-id="g1"]')
            # 生成面板：真实产物哈希 + 文件预览
            page.click("#btn-generate")
            page.wait_for_function("document.querySelector('#wf-content').textContent.includes('artifact_hash')")
            txt = page.locator("#wf-content").inner_text()
            assert "artifact_hash" in txt and "sha256=" in txt
            # 审查面板：真实定义 diff / 风险
            session.update_body("g1", {"params": {"limit": 8}})
            page.wait_for_timeout(250)
            page.click("#btn-review")
            page.wait_for_function("document.querySelector('#wf-content').textContent.includes('modified g1')")
            rtxt = page.locator("#wf-content").inner_text()
            assert "modified g1" in rtxt and "生成 diff" in rtxt
            assert page.locator(".review-grid .review-col").count() == 3
            assert "风险" in page.locator(".review-grid").inner_text()
            page.fill("#review-note", "三栏审查通过")
            page.fill("#review-assignee", "reviewer")
            page.click("[data-review-act='approve']")
            page.wait_for_function("document.querySelector('#wf-content').textContent.includes('approve')")
            assert any(d.get("action") == "approve" and d.get("note") == "三栏审查通过"
                       for d in session._collab_load().get("review_decisions", []))
            # 测试分层
            page.click("#btn-test")
            page.wait_for_function("document.querySelector('#wf-content').textContent.includes('单元快照往返')")
            # 检查器：模块开关 + DSL 双向编辑真实写回候选
            page.locator('.body-item[data-id="g1"]').click()
            page.wait_for_function("document.querySelector('#inspector').textContent.includes('g1')")
            # 参数类型/即时校验：number 填非法值被前端拒绝，不改写候选
            page.locator("#params-edit .param-row .ptype").first.select_option("number")
            page.locator("#params-edit .param-row .pval").first.fill("abc")
            page.click("#btn-apply")
            page.wait_for_function("document.querySelector('#toast').textContent.includes('参数校验失败')")
            assert next(b for b in session.state()["bodies"] if b["id"] == "g1")["params"]["limit"] == 8
            page.locator("#params-edit .param-row .pval").first.fill("8")
            page.wait_for_selector("#mods-edit input[data-mod='observe']", state="attached")
            page.locator("#mods-edit").evaluate("e=>{e.closest('details').open=true;}")
            page.uncheck("#mods-edit input[data-mod='observe']")
            page.wait_for_selector("#mod-confirm", state="visible")
            page.click("#btn-apply")
            page.wait_for_timeout(200)
            assert next(b for b in session.state()["bodies"] if b["id"] == "g1").get("modules", {}).get("observe") is not False
            page.check("#mod-confirm")
            page.click("#btn-apply")
            page.wait_for_function("true")
            page.wait_for_timeout(350)
            g1 = next(b for b in session.state()["bodies"] if b["id"] == "g1")
            assert g1["modules"]["observe"] is False
            page.evaluate("()=>{const el=document.querySelector('#inp-dsl'); el.value=el.value.replace(/limit: \\d+/, 'limit: 6');}")
            page.click("#btn-apply-dsl")
            page.wait_for_timeout(500)
            assert next(b for b in session.state()["bodies"] if b["id"] == "g1")["params"]["limit"] == 6
            # 资源库：搜索过滤 + 流契约编辑 + 新建事件字典真实写回
            page.fill("#res-search", "g1")
            assert page.locator("#body-list .body-item").count() == 1
            page.fill("#res-search", "")
            page.wait_for_selector('#res-list [data-contract-kind="stream"][data-contract-name="in"]')
            page.click('#res-list [data-contract-kind="stream"][data-contract-name="in"]')
            page.wait_for_selector("#contract-modal.open")
            page.fill("#ctr-version", "1.5.0")
            page.click("#btn-contract-save")
            page.wait_for_function("!document.querySelector('#contract-modal').classList.contains('open')")
            assert any(x.get("name") == "in" and x.get("version") == "1.5.0" for x in session._safe_cfg().get("streams", []))
            page.click("#btn-new-event")
            page.wait_for_selector("#contract-modal.open")
            page.fill("#ctr-name", "risk")
            page.fill("#ctr-category", "Event")
            page.fill("#ctr-streams", "in")
            page.click("#btn-contract-save")
            page.wait_for_function("!document.querySelector('#contract-modal').classList.contains('open')")
            assert (session.candidate.dir / "events/risk.yaml").is_file()
            # 资源库拖入画布创建：真实 drop 事件按坐标创建新流契约
            n_streams = len(session._safe_cfg().get("streams", []))
            page.locator('[data-drag-kind="stream"]').drag_to(page.locator("#viewport"))
            page.wait_for_timeout(700)
            assert len(session._safe_cfg().get("streams", [])) == n_streams + 1
            new_stream = next(x for x in session._safe_cfg()["streams"] if x.get("name") not in ("in", "out"))
            assert isinstance(new_stream.get("pos", {}), dict) and new_stream["pos"].get("x") is not None
            # 快照面板：运行样本后显示真实 body_id/版本/大小/哈希/树摘要
            page.click("#btn-run")
            page.wait_for_function("document.querySelector('#status-runtime').textContent.includes('运行')")
            page.wait_for_timeout(400)
            page.click('#wf-tabs button[data-wf="snapshots"]')
            page.wait_for_function("document.querySelector('#wf-content').textContent.includes('tree_digest=')")
            stxt = page.locator("#wf-content").inner_text()
            assert "size=" in stxt and "hash=" in stxt and "g1" in stxt and "当前一致" in stxt
            # 异常六规则：问题面板显示异常 + 画布对应卡片叠加红框/⚠ 图元
            import time as _t
            session.runtime_view = dict(session.runtime_view)
            session.runtime_view["counters"] = {"g1": {"in": 2, "out": 0}, "g2": {"in": 0, "out": 0}}
            session.runtime_view["states"] = {"g1": {}}
            session._anomaly_since = {"g1": _t.time() - 4}
            session._last_test = {"ok": False, "layers": [{"name": "g1", "ok": False, "detail": "g1 failed"}]}
            session._sync_render_config()
            page.wait_for_timeout(400)
            page.click('#wf-tabs button[data-wf="issues"]')
            page.wait_for_function("document.querySelector('#wf-content').textContent.includes('有输入无输出持续3s')")
            ptxt = page.locator("#wf-content").inner_text()
            assert "异常红" in ptxt and "测试失败" in ptxt
            prim_ids = page.evaluate("window.__wb.state().prims.map(p=>p.id)")
            assert "card:g1:anomaly" in prim_ids and "card:g1:anomaly_text" in prim_ids
            # 协作：@提及高亮 + 锁定持有人 + 任务完成/重开
            page.click('#wf-tabs button[data-wf="collab"]')
            page.wait_for_selector("#lock-holder")
            page.fill("#lock-holder", "alice")
            page.click("#btn-lock")
            page.wait_for_function("document.querySelector('#wf-content').textContent.includes('alice')")
            assert session.collab()["lock"]["holder"] == "alice"
            page.click("#btn-unlock")
            page.wait_for_timeout(200)
            page.fill("#t-title", "检查任务")
            page.click("#t-add")
            page.wait_for_selector("[data-task-done]")
            page.locator("[data-task-done]").first.click()
            page.wait_for_selector("[data-task-reopen]")
            page.locator("[data-task-reopen]").first.click()
            page.wait_for_selector("[data-task-done]")
            assert any(t.get("title") == "检查任务" and t.get("status") == "open" for t in session.collab()["tasks"])
            # 协作：添加评论真实出现在列表
            page.click('#wf-tabs button[data-wf="collab"]')
            page.wait_for_selector("#c-text")
            page.fill("#c-body", "g1"); page.fill("#c-text", "@alice 浏览器评论")
            page.click("#c-add-comment")
            page.wait_for_function("document.querySelector('#wf-content').textContent.includes('浏览器评论')")
            assert "@alice" in page.locator("#wf-content").inner_text()
            # AI：缺 ui/参数异常生成建议 → 点击拒绝
            session.update_body("g1", {"params": {"limit": 0}})
            page.wait_for_timeout(300)
            page.wait_for_function("document.querySelector('#ai-side-list').textContent.includes('ai-limit-g1')")
            assert "理由/风险" in page.locator("#ai-side-list").inner_text()
            page.wait_for_selector("#ai-float.open")
            assert "ai-limit-g1" in page.locator("#ai-float").inner_text()
            page.click('#wf-tabs button[data-wf="ai"]')
            page.wait_for_selector("[data-ai-reject='ai-limit-g1']", timeout=6000)
            page.click("[data-ai-reject='ai-limit-g1']")
            page.wait_for_function("document.querySelector('#wf-content').textContent.includes('已拒绝：ai-limit-g1')")
            # 审计 + 筛选控件
            page.click('#wf-tabs button[data-wf="audit"]')
            page.wait_for_selector("#audit-filter")
            assert "审计时间线" in page.locator("#wf-content").inner_text()
            # 审计多条件筛选：关键词/操作者输入控件真实过滤
            page.fill("#audit-q", "g1")
            page.locator("#audit-q").dispatch_event("change")
            page.wait_for_function("document.querySelector('#wf-content').textContent.includes('匹配')")
            assert "匹配" in page.locator("#wf-content").inner_text()
            # 中央七态视图：切换到 Validated 显示中央面板，返回设计画布
            page.select_option("#mode", "validated")
            page.wait_for_selector("#mode-panel.open")
            assert "中央视图" in page.locator("#mode-panel").inner_text() and "校验结果" in page.locator("#mode-panel").inner_text()
            page.click("#mode-panel [data-mode-act='design']")
            page.wait_for_function("!document.querySelector('#mode-panel').classList.contains('open')")
            # 命令面板空查询显示命令；命令可执行并打开发布向导（取消）
            page.keyboard.press("Control+k")
            page.wait_for_selector("#search-overlay", state="visible")
            assert "新建统一体" in page.locator("#search-results").inner_text()
            page.fill("#search-input", "发布向导")
            page.wait_for_selector("#search-results .sr.cmd")
            page.locator("#search-results .sr.cmd").first.click()
            page.wait_for_selector("#publish-modal.open")
            page.click("#btn-pub-cancel")
            page.wait_for_function("!document.querySelector('#publish-modal').classList.contains('open')")
            # 命令面板 Ctrl+K 搜索并点击定位 body
            page.keyboard.press("Control+k")
            page.wait_for_selector("#search-overlay", state="visible")
            page.fill("#search-input", "g2")
            page.wait_for_selector("#search-results .sr")
            page.locator("#search-results .sr").first.click()
            page.wait_for_timeout(400)
            assert session.selected_id == "g2"
            # Definition API 全入口控制台：14 方法可见，readDefinition 调用真实返回
            page.click('#wf-tabs button[data-wf="def"]')
            page.wait_for_selector("#def-method")
            assert page.locator("#def-method option").count() == 14
            page.select_option("#def-method", "readDefinition")
            page.fill("#def-payload", '{"id":"g1"}')
            page.click("#btn-def-call")
            page.wait_for_function("document.querySelector('#toast').textContent.includes('readDefinition') || document.querySelector('#toast').textContent.includes('Definition API')")
            # 底部面板拖拽改高写入布局
            h0 = page.evaluate("window.__wb.state().ui && document.getElementById('app').style.gridTemplateRows")
            box = page.locator("#bottom-resize").bounding_box()
            page.mouse.move(box["x"] + box["width"]/2, box["y"] + box["height"]/2)
            page.mouse.down(); page.mouse.move(box["x"] + box["width"]/2, box["y"] - 40, steps=4); page.mouse.up()
            page.wait_for_timeout(250)
            assert page.evaluate("document.getElementById('app').style.gridTemplateRows") != h0
            assert session.layout()["layout"].get("bottom_height", 0) > 172
            # 撤销/重做按钮真实改变候选（上次可撤销编辑为 AI 拒绝前的 limit=0 变更或 DSL）
            page.click("#btn-undo")
            page.wait_for_function("document.querySelector('#toast').textContent.includes('已撤销')")
            page.click("#btn-redo")
            page.wait_for_function("document.querySelector('#toast').textContent.includes('已重做')")
            # 布局写入 localStorage + 服务端
            page.select_option("#mode", "review")
            page.wait_for_function("localStorage.getItem('wb-layout') && localStorage.getItem('wb-layout').includes('review')")
            assert session.layout()["layout"].get("mode") == "review"
            page.click("#btn-toggle-left")
            page.wait_for_function("document.getElementById('leftbar').style.display === 'none'")
            assert session.layout()["layout"].get("left_collapsed") is True
            page.click("#btn-toggle-left")
            page.wait_for_function("document.getElementById('leftbar').style.display !== 'none'")
            page.click("#btn-toggle-right")
            page.wait_for_function("document.getElementById('rightbar').style.display === 'none'")
            page.click("#btn-toggle-right")
            page.wait_for_function("document.getElementById('rightbar').style.display !== 'none'")
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown(); server.server_close()


def test_workbench_search_includes_events_issues_and_products(tmp_path):
    _cfg(tmp_path)
    _write(tmp_path / "events/risk.yaml", {"kind": "risk", "category": "Event", "streams": ["in"]})
    s = WorkbenchSession(tmp_path, programs_dir=PROGRAMS)
    r = s.search_workbench("risk")
    assert r["ok"] and any(x.get("type") == "event" and x.get("id") == "risk" for x in r["results"])
    s.update_body("g1", {"params": {"limit": 0}})
    r2 = s.search_workbench("limit")
    assert any(x.get("type") == "issue" for x in r2["results"])
    s._last_generate = {"ok": True, "artifact_hash": "abc123", "files": [{"name": "manifest.json", "bytes": 42}]}
    r3 = s.search_workbench("manifest")
    assert any(x.get("type") == "product" and x.get("id") == "manifest.json" for x in r3["results"])


def test_workbench_three_way_merge_keeps_local_nonconflict_and_reports_conflicts(tmp_path):
    _cfg(tmp_path)
    s = WorkbenchSession(tmp_path, programs_dir=PROGRAMS)
    base = next(b for b in s._safe_cfg()["bodies"] if b["id"] == "g1")
    base_seq = s.change_seq
    # 另一端先改 params.limit
    assert s.update_body("g1", {"params": {"limit": 9}})["ok"] is True
    # 本地基于旧基线同时改标题与 limit：标题应合并成功，同字段冲突保留服务端并报告
    r = s.update_body("g1", {"name": "本地标题", "params": {"limit": 99}},
                      base_seq=base_seq, base_body=base)
    assert r["ok"] is True and r.get("merged") is True
    body = next(b for b in s._safe_cfg()["bodies"] if b["id"] == "g1")
    assert body["ui"]["title"] == "本地标题" and body["params"]["limit"] == 9
    assert any(c["field"] == "params.limit" and c["resolution"] == "kept_server" and c["local"] == 99
               for c in r["conflicts"])
    # 双方改不同字段：无冲突合并
    base2 = next(b for b in s._safe_cfg()["bodies"] if b["id"] == "g1")
    seq2 = s.change_seq
    assert s.update_body("g1", {"params": {"limit": 12}})["ok"] is True
    r2 = s.update_body("g1", {"name": "标题二"}, base_seq=seq2, base_body=base2)
    assert r2["ok"] is True and r2["merged"] is True and r2["conflicts"] == []
    body2 = next(b for b in s._safe_cfg()["bodies"] if b["id"] == "g1")
    assert body2["ui"]["title"] == "标题二" and body2["params"]["limit"] == 12
    # 过期基线缺 base_body：显式拒绝，不静默覆盖
    r3 = s.update_body("g1", {"name": "x"}, base_seq=base_seq)
    assert r3["ok"] is False and r3.get("conflict") is True
    assert next(b for b in s._safe_cfg()["bodies"] if b["id"] == "g1")["ui"]["title"] == "标题二"
