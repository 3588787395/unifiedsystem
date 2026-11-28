# -*- coding: utf-8 -*-
"""任务 8（P1-8 检查器+3 页 MF-14）回归测试。

覆盖面（tasks.md 8.1-8.4 / checklist 66-67）：

① root/fixtures.py（fn.ref 演示库）单元契约（__all__/计数器/二元组/事件回声）；
② run.fn_expr_trial（fn.expr 语法即时校验＋试跑）全分支（结构化应答）；
③ 路由层（_StubHandler，同 tests/test_definitions_api.py 口径）：
   GET /api/designer/fixtures、POST /api/designer/fn-expr、
   PATCH /api/definitions/{id} fn 信封（{patch:{fn}, expectedVersion}）与
   POST /api/designer/event kind=patch_definition 传输别名——同版本推进、
   同 kind 审计、同乐观锁（stale expectedVersion → 409 conflict）；
④ config.graph.resolve_body_fn / run_body_fn × fixtures（ref 优先、二元组归一）；
⑤ 静态锚点：index.html 七页签/十区/定义库区、ops.js 绑定链与文案、style.css 样式块；
⑥ 无头验收（真实 run.py 子进程＋Playwright Chromium）：
   - 8.4 验收：全程不打开 DSL 文本框——画布右键「新建统一体」→类型选择器
     demo_mapper→函数页 fn.ref=fixtures:fx1→校验通过→应用挂载跑通（DOM 断言）；
   - 定义记录模式：定义库「新建定义」→身份(id 只读)/函数(fn.ref)/模块(M10)三页
     PATCH 逐 rev 推进→外部并发→UI 旧 rev 提交 409→重同步最新记录→✕ 回画布。

验收基座说明（偏差披露，同 tests/test_task55_headless.py 的服务端播种先例）：
草稿经 POST set_model 预置 demo.in/demo.out/ctl 三流（ctl 为装配体 TimerControlBody
订阅的必需流）——画布空白设计新建的流 schema 为空表无法通过编译（T1），启动图
业务设计含既存环问题（校验不可通过），故验收基座走服务端播种；「新建 fn.ref 体」
本身全程表单操作（右键菜单→类型选择器→检查器三页），不触碰 DSL 文本框。
"""

from __future__ import annotations

import faulthandler
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import fixtures  # noqa: E402  根模块：任务 8 fn.ref 演示库
import run  # noqa: E402
from config.graph import resolve_body_fn, run_body_fn  # noqa: E402
from tests.test_lifecycle import make_definition  # noqa: E402


# ---------------------------------------------------------------------------
# ① fixtures.py 单元契约
# ---------------------------------------------------------------------------

class FixturesModuleTests(unittest.TestCase):
    """root/fixtures.py：fx1 计数器 / fx2 空产出 / fx3 事件回声（确定性、无副作用）。"""

    def test_exports_sorted_callable(self):
        self.assertEqual(["fx1", "fx2", "fx3"], fixtures.__all__)
        for name in fixtures.__all__:
            self.assertTrue(callable(getattr(fixtures, name)), name)

    def test_fx1_counter_accumulates(self):
        self.assertEqual({"count": 3}, fixtures.fx1({"count": 0}, [1, 2, 3]))
        self.assertEqual({"count": 2}, fixtures.fx1({}, [1, 2]))  # 缺省 count=0
        self.assertEqual({"count": 4}, fixtures.fx1({"count": 4}, []))  # 4+0 条事件
        self.assertEqual({"count": 1}, fixtures.fx1(None, [1]))  # 非字典 state 兜底为 0

    def test_fx2_passthrough_returns_empty_out(self):
        state = {"a": 1}
        self.assertEqual((state, []), fixtures.fx2(state, [{"k": 1}]))

    def test_fx3_echoes_events_as_copy(self):
        events = [{"kind": "demo.in"}]
        out_state, out_events = fixtures.fx3({"b": 2}, events)
        self.assertEqual({"b": 2}, out_state)
        self.assertEqual(events, out_events)
        self.assertIsNot(events, out_events, "list(events) 拷贝，不回传同一列表")


# ---------------------------------------------------------------------------
# ② fn_expr_trial（fn.expr 语法即时校验＋试跑）全分支
# ---------------------------------------------------------------------------

class FnExprTrialTests(unittest.TestCase):
    """run.fn_expr_trial：结构化应答（ok/stage/error 或 value/note），永不抛异常。"""

    def test_non_string_rejected_syntax(self):
        result = run.fn_expr_trial(None, {}, [])
        self.assertEqual(
            {"ok": False, "stage": "syntax", "error": "fn.expr 必须是字符串（got NoneType）"},
            result)

    def test_blank_rejected(self):
        result = run.fn_expr_trial("   ", {}, [])
        self.assertEqual({"ok": False, "stage": "syntax", "error": "fn.expr 不能为空"}, result)

    def test_too_long_rejected(self):
        result = run.fn_expr_trial("x" * (run.FN_EXPR_MAX_CHARS + 1), {}, [])
        self.assertFalse(result["ok"])
        self.assertEqual("syntax", result["stage"])
        self.assertIn("fn.expr 过长", result["error"])
        self.assertIn(str(run.FN_EXPR_MAX_CHARS), result["error"])

    def test_compile_syntax_error(self):
        result = run.fn_expr_trial("state+", {}, [])
        self.assertFalse(result["ok"])
        self.assertEqual("syntax", result["stage"])
        self.assertIn("fn.expr 语法错误", result["error"])

    def test_state_value_ok(self):
        result = run.fn_expr_trial("state", {"a": 1}, [])
        self.assertEqual({"ok": True, "value": {"a": 1}}, result)

    def test_tuple_expands_with_note(self):
        result = run.fn_expr_trial("(state, events)", {"a": 1}, [1, 2])
        self.assertEqual(
            {"ok": True, "value": [{"a": 1}, [1, 2]],
             "note": "二元组结果：(state, out_events)"},
            result)

    def test_e_binds_last_event(self):
        result = run.fn_expr_trial("e", {}, [{"k": 9}, {"k": 8}])
        self.assertEqual({"ok": True, "value": {"k": 8}}, result)

    def test_runtime_error_structured(self):
        result = run.fn_expr_trial("1/0", {}, [])
        self.assertFalse(result["ok"])
        self.assertEqual("runtime", result["stage"])
        self.assertIn("ZeroDivisionError", result["error"])

    def test_non_serializable_falls_back_to_repr(self):
        result = run.fn_expr_trial("state", {"s": {1, 2}}, [])
        self.assertTrue(result["ok"])
        self.assertTrue(isinstance(result["value"], str), "集合不可 JSON 序列化 → repr")
        self.assertIn("repr", result["note"])


# ---------------------------------------------------------------------------
# ③⑤ 路由与解析（_StubHandler 脚手架，同 tests/test_definitions_api.py 口径）
# ---------------------------------------------------------------------------

class _StubHandler(object):
    """最小路由桩：_read_json 回放 payload，_json 收集单次应答。

    _definitions_api 同 tests/test_definitions_api.py 口径绑定为类属性
    （run.WorkbenchHandler._api 对 /api/definitions* 委托该入口）。
    """

    _definitions_api = run.WorkbenchHandler._definitions_api

    def __init__(self, system, payload=None):
        self.system = system
        self.payload = dict(payload or {})
        self.responses = []

    def _read_json(self):
        return dict(self.payload)

    def _json(self, status, data):
        self.responses.append((status, data))


class _ApiCase(unittest.TestCase):
    """临时目录 System（不触碰仓库 artifacts/definitions）＋ _api 路由脚手架。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="task8_api_")
        self.addCleanup(tmp.cleanup)
        self.system = run.System(
            interval=0.05,
            definitions_root=os.path.join(tmp.name, "definitions"),
            audit_path=os.path.join(tmp.name, "audit.jsonl"),
            artifacts_dir=os.path.join(tmp.name, "artifacts"),
        )

    def api(self, method, path, payload=None):
        handler = _StubHandler(self.system, payload)
        run.WorkbenchHandler._api(handler, method, path)
        self.assertEqual(1, len(handler.responses), "单次 _api 调用单次应答")
        return handler.responses[0]

    def audit_kinds(self):
        path = Path(self.system.audit_path)
        if not path.exists():
            return []
        return [json.loads(line)["event"]["kind"]
                for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


class FixturesAndFnExprRoutesTests(_ApiCase):
    """/api/designer/fixtures（fn.ref 下拉数据源）与 /api/designer/fn-expr（试跑）。"""

    def test_designer_fixtures_method_lists_refs(self):
        data = self.system.designer_fixtures()
        self.assertEqual("fixtures", data["module"])
        self.assertEqual(
            ["fixtures:fx1", "fixtures:fx2", "fixtures:fx3"],
            [item["ref"] for item in data["refs"]], "按名称排序、ref=module:attr")
        for item in data["refs"]:
            self.assertTrue(item["name"])
            self.assertTrue(item["doc"])

    def test_fixtures_route_200_sorted_refs(self):
        status, body = self.api("GET", "/api/designer/fixtures")
        self.assertEqual(200, status, body)
        self.assertEqual("fixtures", body["module"])
        refs = body["refs"]
        self.assertEqual(
            ["fixtures:fx1", "fixtures:fx2", "fixtures:fx3"],
            [item["ref"] for item in refs])
        self.assertIn("计数器", refs[0]["doc"])

    def test_fn_expr_route_trial_ok(self):
        status, body = self.api(
            "POST", "/api/designer/fn-expr",
            {"expr": "(state, events)", "state": {"a": 1}, "events": []})
        self.assertEqual(200, status, body)
        self.assertEqual(
            {"ok": True, "value": [{"a": 1}, []],
             "note": "二元组结果：(state, out_events)"},
            body)

    def test_fn_expr_route_error_still_structured_200(self):
        status, body = self.api(
            "POST", "/api/designer/fn-expr",
            {"expr": "state+", "state": {}, "events": []})
        self.assertEqual(200, status, "fn-expr 结构化应答永不抛异常")
        self.assertFalse(body["ok"])
        self.assertEqual("syntax", body["stage"])
        self.assertIn("fn.expr 语法错误", body["error"])


class PatchEnvelopeEquivalenceTests(_ApiCase):
    """checklist 8.4：PATCH fn 信封 ≡ designer 事件 kind=patch_definition（同版本/同审计/同乐观锁）。"""

    def _create_alpha(self):
        status, body = self.api(
            "POST", "/api/definitions",
            {"definition": make_definition(), "operator": "alice"})
        self.assertEqual(200, status, body)
        self.assertEqual(1, body["rev"])
        return body

    def test_patch_fn_envelope_same_via_route_and_event(self):
        self._create_alpha()
        # PATCH 路由：checklist 信封 {patch:{fn:{ref}}, expectedVersion}
        status, body = self.api(
            "PATCH", "/api/definitions/strategies.alpha",
            {"patch": {"fn": {"ref": "fixtures:fx1"}},
             "expectedVersion": 1, "operator": "inspector"})
        self.assertEqual(200, status, body)
        self.assertTrue(body["ok"], body)
        self.assertEqual(2, body["rev"])
        self.assertEqual("Draft", body["status"])
        record = self.system.definition_get("strategies.alpha")
        self.assertEqual({"ref": "fixtures:fx1"}, record["definition"]["fn"])

        # 传输别名：同内容同信封走 designer 事件 kind=patch_definition
        status, body = self.api(
            "POST", "/api/designer/event",
            {"kind": "patch_definition",
             "payload": {"id": "strategies.alpha",
                         "patch": {"fn": {"ref": "fixtures:fx2"}},
                         "expectedVersion": 2, "operator": "inspector"}})
        self.assertEqual(200, status, body)
        self.assertEqual(3, body["rev"])
        record = self.system.definition_get("strategies.alpha")
        self.assertEqual({"ref": "fixtures:fx2"}, record["definition"]["fn"])

        # 两条入口同一 kind 审计留痕：每变更 Cmd+definition.changed 各一条
        # （任务 11 P1-11 定义浏览器体上线后，每次 ok 变更加一条视图角色
        # index.updated 镜像事件且同样进审计——总数 6→9，等价性结论不变）
        kinds = self.audit_kinds()
        self.assertEqual(9, len(kinds), kinds)
        self.assertEqual(1, kinds.count("create_definition"))
        self.assertEqual(2, kinds.count("patch_definition"), "两种入口同 kind 审计")
        self.assertEqual(3, kinds.count("definition.changed"), "注册表结果事件各一条")
        self.assertEqual(3, kinds.count("index.updated"), "定义浏览器镜像事件各一条（任务 11）")

    def test_patch_fn_envelope_stale_expected_version_409(self):
        self._create_alpha()
        status, body = self.api(
            "PATCH", "/api/definitions/strategies.alpha",
            {"patch": {"fn": {"ref": "fixtures:fx1"}},
             "expectedVersion": 1, "operator": "inspector"})
        self.assertEqual(200, status, body)
        self.assertEqual(2, body["rev"])
        # 旧 expectedVersion 再提交 → 409 conflict，记录不被覆盖
        status, body = self.api(
            "PATCH", "/api/definitions/strategies.alpha",
            {"patch": {"fn": {"ref": "fixtures:fx2"}},
             "expectedVersion": 1, "operator": "inspector"})
        self.assertEqual(409, status, body)
        self.assertEqual("conflict", body["error_kind"], body)
        record = self.system.definition_get("strategies.alpha")
        self.assertEqual({"ref": "fixtures:fx1"}, record["definition"]["fn"])
        self.assertEqual(2, record["rev"])


class ResolveFixturesTests(unittest.TestCase):
    """config.graph × fixtures：ref 优先；run_body_fn 二元组归一。"""

    def test_ref_wins_over_expr(self):
        fn = resolve_body_fn({"ref": "fixtures:fx1", "expr": "1"}, "body.probe")
        self.assertIs(fixtures.fx1, fn, "两者都给时 ref 优先")

    def test_run_body_fn_fx2_tuple(self):
        state = {"a": 1}
        out_state, out_events = run_body_fn({"ref": "fixtures:fx2"}, state, [])
        self.assertEqual({"a": 1}, out_state)
        self.assertEqual([], out_events)

    def test_run_body_fn_fx3_echo(self):
        events = [{"kind": "demo.in"}]
        out_state, out_events = run_body_fn({"ref": "fixtures:fx3"}, {"b": 2}, events)
        self.assertEqual({"b": 2}, out_state)
        self.assertEqual(events, out_events)

    def test_empty_decl_returns_none_state(self):
        self.assertEqual((None, []), run_body_fn({}, {"x": 1}, []))


# ---------------------------------------------------------------------------
# ④ 静态锚点（index.html / ops.js / style.css）
# ---------------------------------------------------------------------------

class InspectorDomTests(unittest.TestCase):
    """8.1-8.3 三页与 8.4 记录模式的结构锚点（渲染标记＋绑定链＋样式块）。"""

    @classmethod
    def setUpClass(cls):
        cls.index = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        cls.ops = (ROOT / "ui" / "ops.js").read_text(encoding="utf-8")
        cls.css = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")

    def test_index_seven_tabs_and_ten_lib_sections(self):
        self.assertEqual(7, self.index.count('data-ds-insp="'), "检查器七页签")
        self.assertEqual(10, self.index.count('data-lib-sec="'), "定义库侧栏十区")
        self.assertEqual(
            1, self.index.count('<button type="button" data-ds-insp="modules">模块开关</button>'))
        self.assertEqual(
            1, self.index.count('<button type="button" data-ds-insp="fn">函数/参数/表达式</button>'))

    def test_index_defs_section_entry(self):
        self.assertEqual(
            1, self.index.count('<section class="ds-lib-sec" data-lib-sec="defs">'))
        self.assertEqual(1, self.index.count('<div id="ds-lib-defs">'))
        self.assertEqual(
            1, self.index.count('<button type="button" id="ds-lib-def-new" class="ds-lib-def-new"'))
        self.assertIn("新建定义", self.index)

    def test_ops_fn_page_anchors(self):
        self.assertEqual(1, self.ops.count('"/api/designer/fixtures"'), "fn.ref 下拉数据源")
        self.assertEqual(1, self.ops.count('"/api/designer/fn-expr"'), "语法即时校验＋试跑")
        self.assertEqual(7, self.ops.count("data-ds-insp-fn="),
                         "ref/expr/sample 三字段渲染×2＋防抖/试跑查询×2＋注释")
        self.assertEqual(1, self.ops.count('data-ds-insp-fn="ref"'))
        self.assertEqual(1, self.ops.count("—（不声明 fn.ref）"), "清空选项（不声明）")
        self.assertEqual(1, self.ops.count("fn(state,events)->(state,events)"), "签名行")
        self.assertEqual(4, self.ops.count("data-ds-fn-check"), "校验徽标三态")
        self.assertEqual(3, self.ops.count("data-ds-fn-out"), "试跑结果行")
        self.assertEqual(3, self.ops.count("fn-try"), "试跑按钮（标记＋分发）")
        self.assertEqual(1, self.ops.count("试跑中…"))
        self.assertEqual(2, self.ops.count("校验中…"), "dsValidate 与 fn 徽标各一处")
        self.assertEqual(1, self.ops.count("语法 OK · 试跑 "))

    def test_ops_modules_anchors(self):
        self.assertEqual(4, self.ops.count("DS_MODULE_KEYS"), "M1-M11 键表")
        self.assertEqual(
            1, self.ops.count("模块开关 M1-M11（编译生效：订阅/产出/定时/快照/视图；余为声明面）"))
        self.assertEqual(1, self.ops.count("M11 控制"))
        self.assertEqual(4, self.ops.count("data-ds-insp-mod"), "勾选网格＋委托 change 链")
        self.assertEqual(1, self.ops.count('data-ds-insp-mod="'))

    def test_ops_record_patch_anchors(self):
        # 任务 12（P1-12 AI 面板）增第三处：采纳提案 PATCH /api/definitions/{id}
        # （adopt.body；operator=ai_gateway 审计留痕）——与记录提交/迁移推进同
        # PATCH 通道（定义写路径唯一）；锚点计数 1（任务 8）→2（任务 9）→3（任务 12）。
        self.assertEqual(3, self.ops.count('method: "PATCH"'),
                         "记录模式统一提交＋任务 9 迁移推进＋任务 12 AI 面板采纳（同 PATCH 通道）")
        self.assertEqual(4, self.ops.count('operator: "inspector"'), "新建定义＋记录提交＋任务 9 迁移提交/推进")
        self.assertEqual(3, self.ops.count("kind=patch_definition"), "传输别名注释×2＋横幅提示")
        self.assertEqual(1, self.ops.count("（记录 id 只读：定义库强约束不可改）"), "8.1 身份页 id 只读")
        self.assertEqual(2, self.ops.count("版本冲突（他端已并发修改）"), "409 冲突文案（记录提交＋任务 9 迁移推进重同步）")
        self.assertEqual(6, self.ops.count("data-ds-insp-rec="), "身份页六字段绑定链")
        self.assertEqual(2, self.ops.count("rec-close"), "横幅 ✕ 关闭（标记＋分发）")
        self.assertEqual(1, self.ops.count("已新建定义："))
        self.assertEqual(1, self.ops.count("已提交 "))

    def test_css_record_and_modules_styles(self):
        for selector in (".ds-insp-recbar", ".ds-insp-recbar-x", ".ds-insp-err",
                         ".ds-insp-mods", ".ds-insp-mod", ".ds-lib-def", ".ds-lib-def-new",
                         "select.ds-insp-fnref", ".ds-insp-fn-check"):
            self.assertIn(selector + " {", self.css, "样式块缺失：%s" % selector)


# ---------------------------------------------------------------------------
# ⑥ 无头验收（真实 run.py 子进程＋Playwright Chromium）
# ---------------------------------------------------------------------------

def _http_json(url, payload=None, timeout=15, method=None):
    """轻量 JSON 请求：无 payload 且无 method 为 GET，否则按 method（缺省 POST）。"""
    if payload is None and method is None:
        request = urllib.request.Request(url, method="GET")
    else:
        request = urllib.request.Request(
            url,
            data=json.dumps(payload or {}, ensure_ascii=False).encode("utf-8"),
            method=(method or ("POST" if payload is not None else "GET")))
        request.add_header("Content-Type", "application/json; charset=utf-8")
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class Task8HeadlessTests(unittest.TestCase):
    """8.4 验收（画布表单新建 fn.ref 体＋跑通）与定义记录模式（PATCH/409/重同步）。

    全程不向 #design-json 输入任何内容（文本框仅由渲染管线回填）。
    """

    SEED_TEXT = json.dumps({
        "version": "v1",
        "name": "任务8验收设计",
        "streams": [
            {"name": "demo.in", "schema": ["demo.in"], "key": "subject", "order": "FIFO",
             "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
            {"name": "demo.out", "schema": ["demo.mapped"], "key": "subject", "order": "FIFO",
             "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
            {"name": "ctl", "schema": ["ctrl.timer.register", "ctrl.graph.switch"],
             "key": "subject", "order": "FIFO", "buffer": "Bounded",
             "semantics": "Command", "capacity": 32},
        ],
        "bodies": [],
    }, ensure_ascii=False)

    @classmethod
    def setUpClass(cls):
        faulthandler.dump_traceback_later(600, exit=True)
        cls._log = tempfile.NamedTemporaryFile(
            prefix="task8_server_", suffix=".log", delete=False)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            cls.port = probe.getsockname()[1]
        cls.base = "http://127.0.0.1:%d" % cls.port
        cls.server = subprocess.Popen(
            [sys.executable, "run.py", "--port", str(cls.port)],
            cwd=str(ROOT), stdout=cls._log, stderr=subprocess.STDOUT,
            env=dict(os.environ, PYTHONUTF8="1"))
        deadline = time.time() + 90
        while True:
            if cls.server.poll() is not None:
                raise AssertionError("服务进程提前退出：%s" % cls._read_log())
            try:
                _http_json(cls.base + "/api/graph", timeout=2)
                break
            except Exception:  # noqa: BLE001 —— 未就绪继续等
                if time.time() > deadline:
                    raise AssertionError("服务 90s 未就绪：%s" % cls._read_log())
                time.sleep(0.5)
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            cls._stop_server()
            raise AssertionError("playwright 缺失（pip install playwright）：%s" % exc)
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch()
        except Exception as exc:  # noqa: BLE001 —— 浏览器缺失给出安装指引
            cls._stop_server()
            raise AssertionError("chromium 缺失（python -m playwright install chromium）：%s" % exc)

    @classmethod
    def tearDownClass(cls):
        faulthandler.cancel_dump_traceback_later()
        if getattr(cls, "browser", None):
            cls.browser.close()
        if getattr(cls, "pw", None):
            cls.pw.stop()
        cls._stop_server()
        if getattr(cls, "_log", None):
            cls._log.close()
            try:
                os.unlink(cls._log.name)
            except OSError:
                pass

    @classmethod
    def _stop_server(cls):
        server = getattr(cls, "server", None)
        if server is not None and server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=10)

    @classmethod
    def _read_log(cls):
        try:
            with open(cls._log.name, "rb") as handle:
                handle.seek(0, os.SEEK_END)
                size = handle.tell()
                handle.seek(max(0, size - 4000))
                return handle.read().decode("utf-8", "replace")
        except OSError:
            return ""

    # -- 等待助手 -----------------------------------------------------------

    def _enter_design(self, page, expect=None):
        page.click('#mode-bar [data-mode="design"]')
        page.wait_for_function(
            """(expectText) => {
                const el = document.getElementById("design-json");
                if (!el) return false;
                const value = el.value || "";
                if (expectText) return value.indexOf(expectText) >= 0;
                return value.length > 10;
            }""", arg=expect, timeout=30000)

    def _poll_definition(self, def_id, want_rev, timeout=20.0):
        deadline = time.time() + timeout
        last = {}
        while time.time() < deadline:
            last = _http_json(self.base + "/api/definitions/" + def_id)
            if last.get("rev") == want_rev:
                return last
            time.sleep(0.25)
        self.fail("定义 %s 未推进到 rev %s（末次：%s）" % (def_id, want_rev, last))

    def _poll_render_body(self, body_id, expected_fn=None, timeout=20.0):
        """强轮询（同 _poll_definition 范式）：目标体存在且 fn 达期望形状才返回该体。

        体在 fn 提交前已由创建步骤存在——若仅按「id 出现」轮询，会采信 fn 提交前
        的陈旧快照（审核阻塞的竞态实证），故轮询条件必须携带期望 fn 形状。
        """
        deadline = time.time() + timeout
        snap = {}
        body = None
        while time.time() < deadline:
            snap = _http_json(self.base + "/api/designer/render")
            body = self._render_body_of(snap, body_id)
            if body is not None and (expected_fn is None or body.get("fn") == expected_fn):
                return body
            time.sleep(0.25)
        if body is None:
            self.fail("渲染快照未见统一体 %s（model.bodies：%s）" % (
                body_id,
                json.dumps(((snap.get("model") or {}).get("bodies")) or [],
                           ensure_ascii=False)[:200]))
        self.fail("渲染快照统一体 %s 未达期望形状 fn=%s（末次体：%s）" % (
            body_id, json.dumps(expected_fn, ensure_ascii=False),
            json.dumps(body, ensure_ascii=False)[:300]))

    @staticmethod
    def _render_body_of(snap, body_id):
        for body in ((snap.get("model") or {}).get("bodies") or []):
            if body.get("id") == body_id:
                return body
        return None

    # -- 8.4 验收：画布表单新建 fn.ref 体并跑通 ------------------------------

    def test_canvas_fn_ref_acceptance(self):
        # 服务端播种验收基座（三流含装配必需的 ctl；画布侧零播种、全程表单）
        seed = _http_json(self.base + "/api/designer/event", {
            "kind": "set_model",
            "payload": {"text": self.SEED_TEXT, "reason": "验收播种（任务 8）"}})
        self.assertTrue(seed.get("ok"), seed)

        page = self.browser.new_page()
        try:
            page.goto(self.base + "/")
            self._enter_design(page, expect="demo.in")

            # 资源目录就绪门：类型选择弹层在目录未载入时静默不开（dsOpenTypePicker
            # 的 catalog 守卫），启动期目录拉取在负载下可拖慢——先等目录渲染出目标
            # 类型再右键，选型器才可预期出现
            page.wait_for_function(
                """() => !!document.querySelector(
                    '#ds-lib-types .ds-lib-item[data-type="demo_mapper"]')""",
                timeout=30000)

            # 画布右键 → 新建统一体 → 类型选择器 demo_mapper（不打开 DSL 文本框）
            canvas = page.locator("#designer .ds-canvas")
            # 右键落点＝小地图左上方空白区（按其实时矩形取点，不绑死布局）：
            # 任务 12 四栏主区（AI 236px＋资源库 280px＋画布＋检查器 320px）后
            # 1280 视口画布仅 ~444px 宽，旧常量 (350,240) 已落入右下角小地图
            # （右 10/底 10/160×110）——空白菜单按设计排除 #ds-minimap（右键守卫），
            # 不再弹出；改为避开小地图与左上工具组（.ds-tools ~170×34）取点。
            point = page.evaluate(
                """() => {
                    const cv = document.querySelector('#designer .ds-canvas');
                    const mini = document.getElementById('ds-minimap');
                    const cr = cv.getBoundingClientRect();
                    if (!mini) return {x: 60, y: Math.round(cr.height / 2)};
                    const mr = mini.getBoundingClientRect();
                    return {
                        x: Math.max(60, Math.round(mr.left - cr.left) - 30),
                        y: Math.max(60, Math.round(mr.top - cr.top) - 30),
                    };
                }""")
            canvas.click(button="right", position=point)
            page.click('#ds-menu [data-ds-new="body"]')
            page.wait_for_selector('#ds-lib-menu [data-lib-menu-type="demo_mapper"]',
                                   timeout=15000)
            page.click('#ds-lib-menu [data-lib-menu-type="demo_mapper"]')
            page.wait_for_selector('.ds-card[data-id="demo_mapper.1"]', timeout=15000)
            # 创建提交落定：卡片可早于创建提交的 dsPullRender 归位出现（dsValidate 的
            # dsRenderCards 从内存态渲染，文本框仍为旧设计）。fn 提交首步
            # dsSyncFromText 会把与内存不一致的文本框当手改覆盖内存模型——若此刻文本
            # 框仍缺该体，体会被从内存抹掉、dsInspFindBody 未命中而静默丢弃提交。
            # 先等文本框出现该体（此后 box===designDsl，dsSyncFromText 必为 no-op）
            page.wait_for_function(
                """() => {
                    const el = document.getElementById("design-json");
                    return !!el && el.value.indexOf('"demo_mapper.1"') >= 0;
                }""", timeout=20000)

            # 选中体 → 函数页（8.2）：fn.ref=fixtures:fx1。选卡点取卡片左上角
            # （＝右键建体落点＋(8,8)，该点已按小地图实时矩形避开遮挡）：任务 12
            # 四栏后卡片自落点向右下延展，卡身中段可没入右下角小地图（z-index 20
            # 居上截获指针），默认中心点点击会被拦，故显式指定角点
            page.click('.ds-card[data-id="demo_mapper.1"]', position={"x": 8, "y": 8})
            page.click('[data-ds-insp="fn"]')
            page.wait_for_selector('select[data-ds-insp-fn="ref"]', timeout=15000)
            page.wait_for_function(
                """() => {
                    const sel = document.querySelector("select[data-ds-insp-fn='ref']");
                    return !!sel && Array.from(sel.options).some(
                        o => o.value === 'fixtures:fx1');
                }""", timeout=20000)
            page.select_option('select[data-ds-insp-fn="ref"]', "fixtures:fx1")

            # 提交落库：强轮询至 fn 达期望形状——体创建后即已存在，仅按 id 轮询会
            # 采信 fn 提交前的陈旧快照（审核阻塞竞态），故带期望形状强轮询
            body = self._poll_render_body(
                "demo_mapper.1", expected_fn={"ref": "fixtures:fx1"}, timeout=20.0)
            self.assertEqual({"ref": "fixtures:fx1"}, body.get("fn"))
            self.assertEqual(["demo.in"], body.get("subscribe"))
            self.assertEqual(["demo.out"], body.get("produce"))

            # fn 提交落定（客户端侧）：校验/应用均解析 #design-json 当前文本——服务
            # 端已含 fn 后仍需等 dsPullRender 把 fn 回填文本框，两个入口才作用于含
            # fn 的设计；否则 apply 会挂载无 fn 的旧文本快照
            page.wait_for_function(
                """() => {
                    const el = document.getElementById("design-json");
                    return !!el && el.value.indexOf("fixtures:fx1") >= 0;
                }""", timeout=20000)

            # 校验（显式按钮 → #ds-status-check）
            page.click('[data-ds-act="validate"]')
            page.wait_for_function(
                """() => {
                    const el = document.getElementById("ds-status-check");
                    return !!el && el.textContent.indexOf("校验通过 · 问题 0") >= 0;
                }""", timeout=30000)

            # 应用（confirm 对话框 → 挂载运行）
            page.once("dialog", lambda dialog: dialog.accept())
            page.click('[data-ds-act="apply"]')
            page.wait_for_function(
                """() => {
                    const el = document.getElementById("ds-status-check");
                    return !!el && el.textContent.indexOf("已应用：custom · 体 1") >= 0;
                }""", timeout=30000)

            # 跑通证明：运行系统即为该设计，fn 声明随体挂载
            design = _http_json(self.base + "/api/design")
            mounted = [b for b in (design.get("dsl") or {}).get("bodies") or []
                       if b.get("id") == "demo_mapper.1"]
            self.assertEqual(1, len(mounted), design.get("dsl"))
            self.assertEqual({"ref": "fixtures:fx1"}, mounted[0].get("fn"))

            # 阳性证据：DSL 文本框值由渲染管线回填（全程未手动输入），含 fn.ref
            box = page.eval_on_selector("#design-json", "el => el.value")
            self.assertIn("fixtures:fx1", box)
        finally:
            page.close()

    # -- 定义记录模式：身份/函数/模块三页 PATCH ＋ 409 重同步 ------------------

    def test_record_mode_definition_patch(self):
        page = self.browser.new_page()
        try:
            page.goto(self.base + "/")
            self._enter_design(page)
            page.wait_for_function(
                """() => {
                    const el = document.querySelector("[data-lib-count='defs']");
                    return !!el && el.textContent.trim() !== "—";
                }""", timeout=30000)
            before = int(page.eval_on_selector(
                "[data-lib-count='defs']", "el => el.textContent.trim()"))

            # 定义库「新建定义」→ 检查器切定义记录模式（横幅＋身份页）
            page.click("#ds-lib-def-new")
            page.wait_for_selector(".ds-insp-recbar", timeout=20000)
            recbar = page.eval_on_selector(".ds-insp-recbar", "el => el.textContent")
            self.assertIn("定义记录", recbar)
            match = re.search(r"def\.\d+", recbar)
            self.assertTrue(match, "记录横幅含 def.N id：%s" % recbar)
            def_id = match.group(0)
            self.assertIn("Draft", recbar)
            page.wait_for_selector("[data-ds-insp-rec='role']", timeout=15000)
            ro = page.eval_on_selector(".ds-insp-ro", "el => el.textContent")
            self.assertIn(def_id, ro)
            self.assertIn("记录 id 只读", ro)  # 8.1：id 只读
            self.assertEqual("source", page.eval_on_selector(
                "[data-ds-insp-rec='role']", "el => el.value"))
            record = self._poll_definition(def_id, 1)
            self.assertEqual("Draft", record.get("status"))

            # 8.2 函数页：fn.ref=fixtures:fx2 → PATCH rev 2
            page.click('[data-ds-insp="fn"]')
            page.wait_for_function(
                """(ref) => {
                    const sel = document.querySelector("select[data-ds-insp-fn='ref']");
                    return !!sel && Array.from(sel.options).some(o => o.value === ref);
                }""", arg="fixtures:fx2", timeout=20000)
            page.select_option("select[data-ds-insp-fn='ref']", "fixtures:fx2")
            record = self._poll_definition(def_id, 2)
            self.assertEqual({"ref": "fixtures:fx2"},
                             (record.get("definition") or {}).get("fn"))

            # 8.3 模块页：关 M10 persist → PATCH 全量 11 键快照 rev 3
            page.click('[data-ds-insp="modules"]')
            page.wait_for_selector("[data-ds-insp-mod='persist']", timeout=15000)
            page.uncheck("[data-ds-insp-mod='persist']")
            record = self._poll_definition(def_id, 3)
            modules = (record.get("definition") or {}).get("modules") or {}
            self.assertEqual(
                {"subscribe", "produce", "timers", "children", "snapshot",
                 "migration", "observe", "view", "ui", "persist", "control"},
                set(modules), "记录模式提交全量 11 键快照")
            self.assertFalse(modules.get("persist"))
            self.assertTrue(all(modules.get(key, True)
                                for key in modules if key != "persist"))

            # 8.1 身份页＋乐观锁：外部先推进 rev（4），UI 持旧 rev 提交 → 409 重同步
            external = _http_json(
                self.base + "/api/definitions/" + def_id,
                {"patch": {"version": "2.0.0"}, "expectedVersion": 3,
                 "operator": "external"}, method="PATCH")
            self.assertTrue(external.get("ok"), external)
            page.click('[data-ds-insp="identity"]')
            page.wait_for_selector("[data-ds-insp-rec='version']", timeout=15000)
            page.fill("[data-ds-insp-rec='version']", "9.9.9")
            page.evaluate(
                "() => { const el = document.activeElement; if (el && el.blur) el.blur(); }")
            page.wait_for_selector(".ds-insp-err", timeout=20000)
            err = page.eval_on_selector(".ds-insp-err", "el => el.textContent")
            self.assertIn("版本冲突（他端已并发修改）", err)
            page.wait_for_function(
                """() => {
                    const bar = document.querySelector(".ds-insp-recbar");
                    return !!bar && bar.textContent.indexOf("rev 4") >= 0;
                }""", timeout=20000)
            # 重同步后身份页回显外部提交的语义版本（2.0.0），非本端 9.9.9
            self.assertEqual("2.0.0", page.eval_on_selector(
                "[data-ds-insp-rec='version']", "el => el.value"))

            # ✕ 关闭记录模式 → 回画布检查；定义库索引 +1 且含新记录行
            page.click('[data-ds-insp-btn="rec-close"]')
            page.wait_for_function(
                "() => !document.querySelector('.ds-insp-recbar')", timeout=15000)
            page.wait_for_function(
                """(n) => {
                    const el = document.querySelector("[data-lib-count='defs']");
                    return !!el && el.textContent.trim() === String(n);
                }""", arg=before + 1, timeout=20000)
            self.assertEqual(1, page.locator(
                '.ds-lib-def[data-def-id="%s"]' % def_id).count())
        finally:
            page.close()


if __name__ == "__main__":
    unittest.main()
