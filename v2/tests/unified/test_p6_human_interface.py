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
    # FunctionTracer / 函数族 A-D / 加速十项（来自声明的 ui.functions 与真实 op_trace）
    funcs = [
        {"name": "rolling_var", "family": "B", "incremental": True, "cross_validated": True,
         "implementation": "warmup+vectorized", "warmup": True, "zero_alloc": True, "paths": "research:factor.py;prod:factor.py", "iterations": 3},
        {"name": "cross_rank", "family": "C", "view_source": "本统一体 V 槽", "incremental": False, "cross_validated": True, "implementation": "prealloc"},
        {"name": "risk_parity", "family": "D", "implementation": "native", "iterations": 7},
    ]
    assert s.update_body("g1", {"params": {"limit": 9}, "modules": {"observe": True}, "ui": {"functions": funcs}})["ok"]
    assert s.select("g1")["ok"]
    assert s.run({"value": 3, "stream": "in", "tick": False})["ok"]
    dbg = s._ui_model()["debug"]["F"]
    tr = dbg["tracer"]
    assert {f["family"] for f in tr["families"]} == {"B", "C", "D"}
    assert len(tr["families"][0]["layers"]) == 4
    assert len(tr["families"][0]["checklist"]) == 10
    assert tr["families"][0]["incremental_hit"] is True and tr["families"][0]["cross_validated"] is True
    assert tr["families"][1]["v_slot_source"] == "本统一体 V 槽"
    assert tr["families"][2]["declared_iterations"] == 7
    assert all(f["layers_source"].startswith("declaration") for f in tr["families"])
    assert tr["rows"] and tr["rows"][-1]["function"] == "rolling_var" and tr["rows"][-1]["family"] == "B"
    rlast = tr["rows"][-1]
    assert "state_before" in rlast and "state_after" in rlast and "elapsed_ms" in rlast
    assert rlast["iterations_source"] == "runtime:interpreter_contextvar"
    assert rlast["profile_source"] == "runtime:interpreter_contextvar+perf_counter"
    assert rlast["runtime_metrics"]["statements"] > 0 and rlast["runtime_metrics"]["execute_calls"] >= 1
    assert isinstance(rlast["iterations"], int) and rlast["timeout_degraded"] is False
    # E06 模板继承只读 + 模板 ui 改动 >=2 名不同审批人
    t0 = s._ui_model()["inspector"]["template_info"]
    assert t0["inherited_readonly"] is True and t0["required_approvals"] == 2
    assert s.template_ui_change({"name": "operator", "actor": "alice", "slot_id": "risk_tag", "slot_label": "风险标签"})["status"] == "pending"
    assert not (s.candidate.dir / "visual_templates/operator.yaml").exists()
    badsame = s.template_ui_change({"name": "operator", "actor": "alice", "slot_id": "risk_tag", "slot_label": "风险标签"})
    assert badsame["ok"] is False and "不同审批人" in badsame["issues"][0]
    badempty = s.template_ui_change({"name": "operator", "actor": "", "slot_id": "risk_tag", "slot_label": "风险标签"})
    assert badempty["ok"] is False
    ok2 = s.template_ui_change({"name": "operator", "actor": "bob", "slot_id": "risk_tag", "slot_label": "风险标签"})
    assert ok2["status"] == "approved" and ok2["votes"] == ["alice", "bob"]
    assert (s.candidate.dir / "visual_templates/operator.yaml").is_file()
    t1 = s._ui_model()["inspector"]["template_info"]
    assert any(sl.get("id") == "risk_tag" for sl in t1["inherited"])
    assert any(r["action"] == "template.ui.approved" for r in s.audit()["rows"])
    tpl_raw = yaml.safe_load((s.candidate.dir / "visual_templates/operator.yaml").read_text(encoding="utf-8"))
    assert tpl_raw["_approval"]["votes"] == ["alice", "bob"] and len(tpl_raw["_approval"]["slots_hash"]) == 64
    bad_ext = s.update_body("g1", {"ui": {"extensions": [{"id": "risk_tag", "label": "覆盖继承"}]}})
    assert bad_ext["ok"] is False and "只读" in bad_ext["issues"][0]
    bad_del = s.update_body("g1", {"ui": {"template_removed": ["risk_tag"]}})
    assert bad_del["ok"] is False and "禁止删除" in bad_del["issues"][0]
    # 覆盖模板 slots_hash 或槽位内容被篡改时加载器拒绝采纳，恢复后重新生效
    tpl_path = s.candidate.dir / "visual_templates/operator.yaml"
    orig_tpl = tpl_path.read_text(encoding="utf-8")
    tampered = yaml.safe_load(orig_tpl)
    tampered["_approval"]["slots_hash"] = "0" * 64
    tpl_path.write_text(yaml.safe_dump(tampered, allow_unicode=True, sort_keys=False), encoding="utf-8")
    assert not any(sl.get("id") == "risk_tag" for sl in (s._load_templates().get("operator", {}).get("slots") or []))
    tampered = yaml.safe_load(orig_tpl)
    for sl in tampered["slots"]:
        if sl.get("id") == "risk_tag":
            sl["label"] = "被篡改标签"
    tpl_path.write_text(yaml.safe_dump(tampered, allow_unicode=True, sort_keys=False), encoding="utf-8")
    assert not any(sl.get("id") == "risk_tag" for sl in (s._load_templates().get("operator", {}).get("slots") or []))
    tpl_path.write_text(orig_tpl, encoding="utf-8")
    assert any(sl.get("id") == "risk_tag" for sl in (s._load_templates().get("operator", {}).get("slots") or []))
    # F04 EntityStore 字段向导 / 状态机 / 迁移回放
    r = s.state_wizard({"action": "field_add", "body_id": "g1", "name": "risk", "type": "int", "default": "0"})
    assert r["ok"] and next(b for b in s._safe_cfg()["bodies"] if b["id"] == "g1")["state"]["fields"]["risk"] == "int"
    r = s.state_wizard({"action": "machine_add", "body_id": "g1", "name": "run_state", "states": "idle,running,done", "initial": "idle"})
    assert r["ok"] and next(b for b in s._safe_cfg()["bodies"] if b["id"] == "g1")["state"]["machines"]["run_state"]["states"] == ["idle", "running", "done"]
    r = s.state_wizard({"action": "migration_add", "body_id": "g1", "from": "1.0.0", "to": "1.0.1",
                        "set": {"L.factor": 2}, "drop": ["L.legacy"], "rename": {"L.count": "L.hits"}})
    assert r["ok"] and any(x.get("to") == "1.0.1" for x in next(b for b in s._safe_cfg()["bodies"] if b["id"] == "g1")["state"]["migration"])
    rep = s.state_wizard({"action": "migration_replay", "body_id": "g1", "from_version": "1.0.0",
                          "sample": {"L": {"count": 1, "legacy": True}}})
    assert rep["ok"] and rep["final_version"] == "1.0.1"
    assert rep["final_state"] == {"L": {"hits": 1, "factor": 2}}
    assert s.state_wizard({"action": "field_add", "body_id": "g1", "name": "bad-name", "type": "int"})["ok"] is False
    assert s.state_wizard({"action": "field_add", "body_id": "g1", "name": "x", "type": "datetime"})["ok"] is False
    assert s.state_wizard({"action": "machine_add", "body_id": "g1", "name": "m", "states": "only"})["ok"] is False
    assert s.state_wizard({"action": "migration_add", "body_id": "g1", "from": "2.0.0", "to": "2.0.0"})["ok"] is False
    assert s.state_wizard({"action": "migration_add", "body_id": "g1", "from": "1.0.0", "to": "1.0.1"})["ok"] is False
    assert s.state_wizard({"action": "unknown", "body_id": "g1"})["ok"] is False
    assert s.state_wizard({"action": "migration_replay", "body_id": "g2"})["ok"] is False
    assert s.run({"value": 4, "stream": "in", "tick": False})["ok"]
    snap_res = s.state_wizard({"action": "snapshot_save", "body_id": "g1"})
    assert snap_res["ok"] and snap_res["snapshot"]["id"] and (s.candidate.dir / "state_snapshots/g1.json").is_file()
    assert isinstance(snap_res["snapshot"].get("engine_snapshot"), dict) and snap_res["snapshot"]["engine_snapshot"].get("body_id") == "g1"
    rep_snap = s.state_wizard({"action": "migration_replay", "body_id": "g1", "use_snapshot": True})
    assert rep_snap["ok"] and rep_snap["snapshot"]["id"] == snap_res["snapshot"]["id"]
    assert rep_snap["final_version"] == "1.0.1" and rep_snap["final_state"]["L"]["factor"] == 2
    bad_snap = s.state_wizard({"action": "migration_replay", "body_id": "g1", "snapshot_id": "not-exist"})
    assert bad_snap["ok"] is False and "不匹配" in bad_snap["issues"][0]
    assert len(rep["applied"]) == 1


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
            # ---- 新批次：FunctionTracer / 模板继承审批 / State 向导 / 画布交互 ----
            funcs = [{"name": "rolling_var", "family": "B", "incremental": True, "cross_validated": True,
                      "implementation": "warmup+vectorized", "warmup": True, "zero_alloc": True,
                      "paths": "research:factor.py;prod:factor.py"},
                     {"name": "cross_rank", "family": "C", "view_source": "本统一体 V 槽", "cross_validated": True},
                     {"name": "risk_parity", "family": "D", "implementation": "native", "iterations": 7}]
            session.update_body("g1", {"params": {"limit": 9}, "modules": {"observe": True}, "ui": {"functions": funcs}})
            session.select("g1")
            page.wait_for_function("window.__wb.state().ui && window.__wb.state().selected==='g1'")
            page.wait_for_function("window.__wb.state().prims.some(p=>p.id==='card:g1:fntag:0')")
            ftag = page.evaluate("window.__wb.state().prims.find(p=>p.id==='card:g1:fntag:0')")
            assert ftag and ftag.get("tag", "").startswith("fnfamily:") and ftag.get("body_id") == "g1"
            page.click("#dev-tabs button[data-dev='F']")
            page.wait_for_function("document.querySelector('#dev-content').textContent.includes('FunctionTracer')")
            ftxt = page.locator("#dev-content").inner_text()
            assert "B 窗口增量" in ftxt and "C 横截面" in ftxt and "D 约束优化" in ftxt and "PASS" in ftxt
            r = session.run({"value": 3, "stream": "in", "tick": False})
            assert r.get("ok") is True
            page.wait_for_function("window.__wb.state().ui.debug.F.tracer.rows.length>0")
            page.click("#dev-tabs button[data-dev='F']")
            page.wait_for_function("document.querySelector('#dev-content').textContent.includes('elapsed=')")
            ftxt2 = page.locator("#dev-content").inner_text()
            assert "增量声明=✓" in ftxt2 and "运行迭代=" in ftxt2 and "runtime:interpreter_contextvar" in ftxt2 and "profile=runtime:interpreter_contextvar+perf_counter" in ftxt2
            # 模板继承只读 + 真实两人审批
            page.locator("#tpl-actor").evaluate("e=>{e.closest('details').open=true;}")
            page.fill("#tpl-actor", "alice")
            page.fill("#tpl-slot-id", "risk_tag")
            page.fill("#tpl-slot-label", "风险标签")
            page.click("#btn-tpl-propose")
            page.wait_for_function("document.querySelector('#inspector').textContent.includes('1/2')")
            page.locator("#tpl-actor").evaluate("e=>{e.closest('details').open=true;}")
            page.fill("#tpl-actor", "bob")
            page.fill("#tpl-slot-id", "risk_tag")
            page.fill("#tpl-slot-label", "风险标签")
            page.click("#btn-tpl-propose")
            page.wait_for_function("document.querySelector('#inspector').textContent.includes('approved')")
            assert any(sl.get("id") == "risk_tag" for sl in session._ui_model()["inspector"]["template_info"]["inherited"])
            # State 向导：字段/状态机/迁移/回放
            page.fill("#sw-field-name", "risk")
            page.select_option("#sw-field-type", "int")
            page.click("#btn-sw-field")
            page.wait_for_function("Object.keys(window.__wb.state().ui.inspector.state_schema.fields||{}).includes('risk')")
            page.fill("#sw-machine-name", "run_state")
            page.fill("#sw-machine-states", "idle,running,done")
            page.click("#btn-sw-machine")
            page.wait_for_function("window.__wb.state().ui.inspector.state_schema.machines && window.__wb.state().ui.inspector.state_schema.machines.run_state")
            page.fill("#sw-mig-from", "1.0.0"); page.fill("#sw-mig-to", "1.0.1")
            page.fill("#sw-mig-set", '{"L.factor":2}')
            page.click("#btn-sw-mig")
            page.wait_for_function("Array.isArray(window.__wb.state().ui.inspector.state_schema.migration) && window.__wb.state().ui.inspector.state_schema.migration.length>0")
            page.fill("#sw-replay-state", '{"L":{"count":1}}')
            page.click("#btn-sw-replay")
            page.wait_for_function("document.querySelector('#sw-result').textContent.includes('1.0.1')")
            assert '"factor": 2' in page.locator("#sw-result").inner_text()
            page.click("#btn-sw-snap")
            page.wait_for_function("document.querySelector('#toast').textContent.includes('运行快照已保存')")
            page.fill("#sw-replay-state", "")
            page.click("#btn-sw-replay")
            page.wait_for_function("document.querySelector('#sw-result').textContent.includes('snapshot') && document.querySelector('#sw-result').textContent.includes('factor')")
            assert '"factor": 2' in page.locator("#sw-result").inner_text()
            # 画布：缩放 5%-400%、小地图、速度/暂停、悬停提示、函数标签高亮、框选多选批量
            page.select_option("#mode", "design")
            page.wait_for_function("!document.querySelector('#mode-panel').classList.contains('open')")
            vbox = page.locator("#viewport").bounding_box()
            page.mouse.move(vbox["x"] + vbox["width"]/2, vbox["y"] + vbox["height"]/2)
            for _ in range(36):
                page.mouse.wheel(0, 4000)
            page.wait_for_timeout(120)
            assert page.evaluate("window.__wb.state().scale") <= 0.050001
            for _ in range(72):
                page.mouse.wheel(0, -4000)
            page.wait_for_timeout(120)
            assert page.evaluate("window.__wb.state().scale") >= 3.999
            page.click("#btn-fit")
            page.wait_for_timeout(150)
            assert page.locator("#minimap").is_visible()
            tx0 = page.evaluate("window.__wb.state().tx")
            mbox = page.locator("#minimap").bounding_box()
            page.mouse.click(mbox["x"] + mbox["width"] * 0.3, mbox["y"] + mbox["height"] * 0.3)
            page.wait_for_timeout(100)
            tx_click = page.evaluate("window.__wb.state().tx")
            assert tx_click != tx0
            page.mouse.move(mbox["x"] + mbox["width"] * 0.2, mbox["y"] + mbox["height"] * 0.2)
            page.mouse.down(); page.mouse.move(mbox["x"] + mbox["width"] * 0.8, mbox["y"] + mbox["height"] * 0.8, steps=4); page.mouse.up()
            page.wait_for_timeout(100)
            assert page.evaluate("window.__wb.state().tx") != tx_click
            # 帮助与图例可真实打开/关闭
            page.click("#btn-help")
            page.wait_for_selector("#help-modal.open")
            page.click("#btn-help-close")
            page.wait_for_function("!document.querySelector('#help-modal').classList.contains('open')")
            page.click("#legend-toggle")
            page.wait_for_selector("#legend-panel.open")
            assert "图例" in page.locator("#legend-panel").inner_text()
            leg = page.evaluate("window.__wb.state().ui.legend||{}")
            exp_rows = sum(len(leg.get(k) or []) for k in ("profiles", "schemas", "events", "ports", "sem"))
            assert exp_rows > 0 and page.locator("#legend-panel .wf-row").count() == exp_rows
            page.click("#legend-toggle")
            page.evaluate("const s=document.getElementById('speed');s.value='2.5';s.dispatchEvent(new Event('input'))")
            assert abs(page.evaluate("window.__wb.state().speed") - 2.5) < 1e-6
            page.click("#speed-inc"); assert abs(page.evaluate("window.__wb.state().speed") - 2.6) < 1e-6
            page.click("#speed-dec"); assert abs(page.evaluate("window.__wb.state().speed") - 2.5) < 1e-6
            page.keyboard.press("+"); assert abs(page.evaluate("window.__wb.state().speed") - 2.6) < 1e-6
            page.keyboard.press("-"); assert abs(page.evaluate("window.__wb.state().speed") - 2.5) < 1e-6
            page.keyboard.press("Space")
            page.wait_for_timeout(80)
            assert page.evaluate("window.__wb.state().paused") is True
            page.keyboard.press("Space")
            page.wait_for_timeout(80)
            assert page.evaluate("window.__wb.state().paused") is False
            # 鼠标悬停显示 tooltip
            gbox = page.locator("#viewport").bounding_box()
            gsel = page.evaluate("window.__wb.state().ui.inspector.body.id")
            card_pt = page.evaluate("""(bid)=>{const st=window.__wb.state();const p=st.prims.find(x=>x.id==='card:'+bid);const b=document.getElementById('viewport').getBoundingClientRect();const [sx,sy]=window.__wb.w2s(p.x+p.w/2,p.y+p.h/2);return [b.left+sx,b.top+sy];}""", gsel)
            page.mouse.move(card_pt[0], card_pt[1])
            page.wait_for_selector("#hover-tip", state="visible")
            assert "body=" in page.locator("#hover-tip").inner_text()
            # 点击函数族标签高亮上下游 3 秒
            tag_pt = page.evaluate("""()=>{const st=window.__wb.state();const p=st.prims.find(x=>x.id==='card:g1:fntag:0');const b=document.getElementById('viewport').getBoundingClientRect();const [sx,sy]=window.__wb.w2s(p.x+8,p.y+7);return [b.left+sx,b.top+sy];}""")
            page.mouse.click(tag_pt[0], tag_pt[1])
            page.wait_for_function("window.__wb.state().highlight.includes('g1')")
            assert "g1" in page.evaluate("window.__wb.state().highlight")
            # 框选两个统一体并批量切换断点
            pts = page.evaluate("""()=>{const st=window.__wb.state();const cs=st.prims.filter(p=>(p.id==='card:g1'||p.id==='card:g2')&&p.layer==='cards'&&p.w!=null);const b=document.getElementById('viewport').getBoundingClientRect();const xs=[],ys=[];cs.forEach(p=>{const [sx,sy]=window.__wb.w2s(p.x,p.y);xs.push(sx);ys.push(sy);const [sx2,sy2]=window.__wb.w2s(p.x+p.w,p.y+p.h);xs.push(sx2);ys.push(sy2);});return [b.left+Math.min(...xs)-8,b.top+Math.min(...ys)-8,b.left+Math.max(...xs)+8,b.top+Math.max(...ys)+8];}""")
            page.mouse.move(pts[0], pts[1])
            page.keyboard.down("Shift"); page.mouse.down(); page.mouse.move(pts[2], pts[3], steps=5); page.mouse.up(); page.keyboard.up("Shift")
            page.wait_for_selector("#batch-bar.open")
            mc = page.locator("#batch-count").inner_text()
            assert int(mc) >= 2
            page.click("#batch-bp")
            page.wait_for_timeout(450)
            bps = [b for b in session._safe_cfg()["bodies"] if (b.get("ui") or {}).get("breakpoint") is True]
            assert len(bps) >= 2
            page.click("#batch-clear")
            page.wait_for_function("window.__wb.state().multi.length===0")
            # Shift+点击逐个多选 → 批量禁用/改参
            centers = page.evaluate("""()=>{const st=window.__wb.state();const b=document.getElementById('viewport').getBoundingClientRect();return ['g1','g2'].map(id=>{const p=st.prims.find(x=>x.id==='card:'+id);const [sx,sy]=window.__wb.w2s(p.x+p.w/2,p.y+p.h/2);return [b.left+sx,b.top+sy];});}""")
            page.keyboard.down("Shift")
            page.mouse.click(centers[0][0], centers[0][1]); page.mouse.click(centers[1][0], centers[1][1])
            page.keyboard.up("Shift")
            page.wait_for_function("window.__wb.state().multi.length>=2")
            page.click("#batch-dis")
            for _ in range(25):
                if all((b.get("ui") or {}).get("disabled") is True for b in session._safe_cfg()["bodies"] if b.get("id") in ("g1", "g2")):
                    break
                page.wait_for_timeout(200)
            assert all((b.get("ui") or {}).get("disabled") is True for b in session._safe_cfg()["bodies"] if b.get("id") in ("g1", "g2"))
            page.fill("#batch-pkey", "limit"); page.fill("#batch-pval", "8"); page.click("#batch-apply")
            for _ in range(25):
                if all((b.get("params") or {}).get("limit") == 8 for b in session._safe_cfg()["bodies"] if b.get("id") in ("g1", "g2")):
                    break
                page.wait_for_timeout(200)
            assert all((b.get("params") or {}).get("limit") == 8 for b in session._safe_cfg()["bodies"] if b.get("id") in ("g1", "g2"))
            page.click("#batch-clear"); page.wait_for_function("window.__wb.state().multi.length===0")
            # 容器内子体展开为画布节点（右键/检查器插入子体后展开）
            session.body_op("insert_child", "g1", {})
            page.wait_for_function("window.__wb.state().prims.some(p=>p.id&&p.id.includes('g1.child.1'))", timeout=6000)
            # 点击容器聚焦调暗非子体卡片，点击空白折叠聚焦
            cpt = page.evaluate("""()=>{const st=window.__wb.state();const p=st.prims.find(x=>x.id==='card:g1');const b=document.getElementById('viewport').getBoundingClientRect();const [sx,sy]=window.__wb.w2s(p.x+18,p.y+18);return [b.left+sx,b.top+sy];}""")
            page.mouse.click(cpt[0], cpt[1])
            page.wait_for_function("window.__wb.state().containerFocus==='g1'")
            bbox = page.locator("#viewport").bounding_box()
            page.mouse.click(bbox["x"] + 12, bbox["y"] + 12)
            page.wait_for_function("window.__wb.state().containerFocus===null")
            # 批量删除：最后清理 g1/g2，验证真实写回
            centers = page.evaluate("""()=>{const st=window.__wb.state();const b=document.getElementById('viewport').getBoundingClientRect();return ['g1','g2'].map(id=>{const p=st.prims.find(x=>x.id==='card:'+id);if(!p)return null;const [sx,sy]=window.__wb.w2s(p.x+p.w/2,p.y+p.h/2);return [b.left+sx,b.top+sy];}).filter(Boolean);}""")
            page.keyboard.down("Shift")
            for c in centers: page.mouse.click(c[0], c[1])
            page.keyboard.up("Shift")
            page.wait_for_function("window.__wb.state().multi.length>=2")
            page.click("#batch-del")
            for _ in range(30):
                if all(b.get("id") not in ("g1", "g2") for b in session._safe_cfg()["bodies"]):
                    break
                page.wait_for_timeout(200)
            assert all(b.get("id") not in ("g1", "g2") for b in session._safe_cfg()["bodies"])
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
