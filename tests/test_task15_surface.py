"""任务 15（P2-16 表面入口兑现，MF-22）机器验收探针（checklist 15.1/15.2）。

15.1 注释谎言取证（永久护栏）：run.py 全文不含 C-17 谎言令牌（双目标 / v4.0 §5 /
v5.0 §6——run.py:2348-2349 旧注释谎言已由 3.8 删除，此处按 tasks.md:55 既成事实
钉住回归）；ui/ 前端四文件禁自算摘要（无 crypto/SubtleCrypto/digest——MF-22
「前端禁止自算」结构面）。
15.2 生成面板哈希只取 /api/designer/generate 响应（含 // hash: 行）＋篡改产物
末字节→比对变红（DOM 断言）：
① 路由级：POST /api/designer/verify-artifact——config.generate.verify_artifact
   同一语义（零重复实现）：真产物 ok；篡改末字节 ok=False、reason「// hash: 与
   头后内容摘要不一致」；缺头行 reason「缺少 // hash: 头行」；
② DOM 级（真实服务子进程 run.py＋Playwright Chromium，口径同
   tests/test_task55_headless.py）：生成→消息行显示 // hash: 行值前 16 位（非
   sha256 全文摘要字段，字符串不再含 "sha256"）＋「比对」一致无红态；page.route
   拦截 generate 响应篡改产物末字节（模拟客户端所持产物被传输/存储层改动——其
   与自身 // hash: 行真实不符）→「比对」走真后端核验→消息行 ds-msg-bad 红态＋
   真实原因文案；撤销拦截重新生成→红态随新产物重置。
浏览器二进制缺失时明确失败（提示 python -m playwright install chromium），
不静默 skip。
"""

from __future__ import annotations

import faulthandler
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.generate import generate_artifact
from run import System, WorkbenchHandler


def _stream(name, schema):
    """完整流六元组（typesystem 校验要求全字段；与 test_task7_status 同形）。"""
    return {
        "name": name,
        "schema": schema,
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }


def _chain_dsl():
    """最小无环图（demo.mapper → demo.sink）：lint 干净，generate 可出真产物。"""
    return {
        "version": "t15-chain",
        "streams": [
            _stream("demo.in", ["demo.in"]),
            _stream("demo.out", ["demo.mapped"]),
        ],
        "bodies": [
            {"id": "demo.mapper", "type": "demo_mapper",
             "subscribe": ["demo.in"], "produce": ["demo.out"]},
            {"id": "demo.sink", "type": "demo_sink",
             "subscribe": ["demo.out"], "produce": []},
        ],
    }


def _http_json(url, payload=None, timeout=10):
    """最小 JSON GET/POST（真服务播种/取数；不引入第三方依赖）。"""
    if payload is None:
        req = urllib.request.Request(url, method="GET")
    else:
        req = urllib.request.Request(
            url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST")
        req.add_header("Content-Type", "application/json; charset=utf-8")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


class Task15ForensicsTests(unittest.TestCase):
    """15.1 谎言令牌回归护栏＋ui/ 前端禁自算结构面（纯文本取证，零 IO 副作用）。"""

    def test_run_py_lie_tokens_absent(self):
        # C-17（independent-audit.md:101）谎言注释的三类令牌在 run.py 全文绝迹
        # （3.8 已删 run.py:2348-2349 注释谎言；本测为任务 15.1 永久护栏）
        run_text = (ROOT / "run.py").read_text(encoding="utf-8")
        for token in ("双目标", "v4.0 §5", "v5.0 §6"):
            self.assertNotIn(token, run_text, "run.py 不得再出现谎言令牌 %r" % token)

    def test_ui_frontend_never_computes_digest(self):
        # MF-22「前端禁止自算」结构面：ui 四文件无任何摘要计算 API 引用
        # （面板哈希只能取 /api/designer/generate 响应文本中的 // hash: 行值）
        for name in ("app.js", "index.html", "ops.js", "style.css"):
            text = (ROOT / "ui" / name).read_text(encoding="utf-8")
            for token in ("SubtleCrypto", "crypto.subtle", "digest(", "createHash"):
                self.assertNotIn(token, text, "ui/%s 不得出现自算摘要 API %r" % (name, token))


class Task15VerifyRouteTests(unittest.TestCase):
    """① 路由级：POST /api/designer/verify-artifact（verify_artifact 同一语义）。"""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix="task15_route_")
        cls.addClassCleanup(tmp.cleanup)
        cls.system = System(
            definitions_root=os.path.join(tmp.name, "definitions"),
            audit_path=os.path.join(tmp.name, "audit.jsonl"),
            artifacts_dir=os.path.join(tmp.name, "artifacts"),
        )
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), WorkbenchHandler)
        cls.server.system = cls.system
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def _post(self, path, payload):
        status, body = _http_json(
            "http://127.0.0.1:%d%s" % (self.port, path), payload)
        return status, body

    def test_verify_route_green_tampered_garbage(self):
        dsl = _chain_dsl()
        artifact = generate_artifact(dsl, "headless-script")
        text = artifact["text"]
        self.assertIn("// hash: ", text)  # 前置：真产物确实含 // hash: 行
        # 真产物：头四行齐整＋// hash: 行与头后内容摘要一致 → ok
        status, body = self._post("/api/designer/verify-artifact", {"text": text})
        self.assertEqual(200, status)
        self.assertTrue(body["ok"], body)
        self.assertEqual(artifact["hash"], body["hash"])
        self.assertEqual(artifact["hash"], body["computed"])
        # 篡改末字节（checklist 15.2 验收动作）：头后内容摘要随之改变 → 红因
        tail = "Y" if text.endswith("X") else "X"
        status, tampered = self._post(
            "/api/designer/verify-artifact", {"text": text[:-1] + tail})
        self.assertEqual(200, status)
        self.assertFalse(tampered["ok"], tampered)
        self.assertEqual("// hash: 与头后内容摘要不一致", tampered["reason"])
        # 缺 // hash: 头行（乱码文本）：如实报缺因
        status, garbage = self._post(
            "/api/designer/verify-artifact", {"text": "garbage"})
        self.assertEqual(200, status)
        self.assertFalse(garbage["ok"], garbage)
        self.assertEqual("缺少 // hash: 头行", garbage["reason"])


class Task15PanelDomTests(unittest.TestCase):
    """② DOM 级：生成面板哈希取 // hash: 行值＋篡改末字节→比对变红（真服务＋Chromium）。"""

    @classmethod
    def setUpClass(cls):
        # 挂死看门狗：服务启动＋浏览器两测超 300s 即转储全线程栈退出（口径同 task55）
        faulthandler.dump_traceback_later(300, exit=True)
        try:
            cls._boot()
        except BaseException:
            faulthandler.cancel_dump_traceback_later()
            raise

    @classmethod
    def _boot(cls):
        # 真实工作台服务：子进程 run.py（空闲端口；日志落临时文件防管道阻塞）
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        cls.port = sock.getsockname()[1]
        sock.close()
        cls.base = "http://127.0.0.1:%d" % cls.port
        env = {key: value for key, value in os.environ.items()
               if key != "PYTHONIOENCODING"}
        env["PYTHONUTF8"] = "1"
        cls._log = tempfile.NamedTemporaryFile(
            prefix="t15_panel_", suffix=".log", delete=False)
        cls.server = subprocess.Popen(
            [sys.executable, "run.py", "--port", str(cls.port)],
            cwd=str(ROOT), stdout=cls._log, stderr=subprocess.STDOUT, env=env)
        deadline = time.time() + 90.0
        while True:
            if cls.server.poll() is not None:
                raise AssertionError(
                    "run.py 服务提前退出（exit %s）：%s"
                    % (cls.server.returncode, cls._read_log()))
            try:
                _http_json(cls.base + "/api/graph", timeout=2)
                break
            except Exception:
                if time.time() > deadline:
                    cls._stop_server()
                    raise AssertionError(
                        "run.py 服务 90s 内未就绪：%s" % cls._read_log())
                time.sleep(0.5)
        try:
            from playwright.sync_api import sync_playwright
        except Exception as exc:  # pragma: no cover - 环境护栏
            cls._stop_server()
            raise AssertionError(
                "playwright 不可用（python -m pip install playwright）: %s" % exc)
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch()
        except Exception as exc:  # pragma: no cover - 环境护栏
            cls._stop_server()
            raise AssertionError(
                "chromium 缺失（python -m playwright install chromium）: %s" % exc)

    @classmethod
    def _read_log(cls):
        try:
            cls._log.flush()
            with open(cls._log.name, "rb") as handle:
                return handle.read()[-4000:].decode("utf-8", "replace")
        except OSError:
            return "<日志不可读>"

    @classmethod
    def _stop_server(cls):
        if cls.server.poll() is None:
            cls.server.terminate()
            try:
                cls.server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                cls.server.kill()
                cls.server.wait(timeout=10)

    @classmethod
    def tearDownClass(cls):
        cls._stop_server()
        try:
            cls.browser.close()
        except Exception:
            pass
        cls.pw.stop()
        faulthandler.cancel_dump_traceback_later()
        try:
            cls._log.close()
            os.unlink(cls._log.name)
        except OSError:
            pass

    def _seed_server_model(self):
        """服务端播种草稿（与 loadDesign 同口径：/api/design → set_model）。"""
        _status, design = _http_json(self.base + "/api/design")
        _http_json(self.base + "/api/designer/event", {
            "kind": "set_model",
            "payload": {
                "text": json.dumps(design["dsl"], ensure_ascii=False),
                "reason": "载入当前图",
            },
        })

    def _enter_design(self, page):
        """进入设计层并等 loadDesign 完成（#design-json 回填模型文本）。"""
        page.click('#mode-bar [data-mode="design"]')
        page.wait_for_function(
            "() => { const el = document.getElementById('design-json');"
            " return !!el && el.value.length > 10; }",
            timeout=30000)

    def _open_gen_panel(self, page):
        """开生成产物对话框（顶栏「生成产物」钮 → dsGenOpen）。"""
        page.click("#designer [data-ds-act='generate']")
        page.wait_for_selector("#ds-gen-dialog:not(.hidden)")

    def _gen_msg(self, page):
        return page.eval_on_selector("#ds-gen-msg", "el => el.textContent")

    def test_panel_hash_shows_hash_line_value_and_compare_green(self):
        # 15.2 正路径：生成→消息行显示 // hash: 行值前 16 位（非 sha256 全文摘要
        # 字段）；「比对」一致、无红态
        self._seed_server_model()
        page = self.browser.new_page()
        try:
            page.goto(self.base + "/")
            self._enter_design(page)
            self._open_gen_panel(page)
            page.click("#ds-gen-dialog [data-ds-gen-act='run']")
            page.wait_for_function(
                "() => document.getElementById('ds-gen-msg').textContent"
                ".includes('已生成')",
                timeout=30000)
            msg = self._gen_msg(page)
            # 哈希口径：消息行是「已生成 · hash <行值前 16 位> · N 字节…」——
            # 取响应文本 // hash: 行值，不再显示 sha256 全文摘要字段
            self.assertIn("已生成 · hash ", msg)
            self.assertIn(" 字节（同一定义同哈希）", msg)
            self.assertNotIn("sha256", msg, "MF-22：哈希只取响应 // hash: 行值")
            expected = page.evaluate(
                "() => { const pre = document.getElementById('ds-gen-pre');"
                " const lines = String(pre.textContent).split('\\n');"
                " for (const line of lines) {"
                "   if (line.indexOf('// hash: ') === 0)"
                "     return line.slice(9).trim().slice(0, 16); }"
                " return ''; }")
            self.assertEqual(16, len(expected), "预览可解析出 // hash: 行值")
            self.assertIn(expected, msg, "消息行显示的正是 // hash: 行值前 16 位")
            # 「比对」「下载」随产物落定启用
            self.assertFalse(page.eval_on_selector(
                "#ds-gen-dialog [data-ds-gen-act='verify']",
                "el => el.disabled"))
            self.assertFalse(page.eval_on_selector(
                "#ds-gen-dialog [data-ds-gen-act='save']",
                "el => el.disabled"))
            # 比对一致：真后端核验（verify-artifact 未被拦截）→ 无红态
            page.click("#ds-gen-dialog [data-ds-gen-act='verify']")
            page.wait_for_function(
                "() => document.getElementById('ds-gen-msg').textContent"
                ".includes('比对一致')",
                timeout=30000)
            self.assertIn("比对一致", self._gen_msg(page))
            self.assertFalse(page.eval_on_selector(
                "#ds-gen-msg", "el => el.classList.contains('ds-msg-bad')"),
                "比对一致不得标红")
        finally:
            page.close()

    def test_tampered_last_byte_turns_compare_red(self):
        # 15.2 验收路径：篡改产物末字节（page.route 拦截 generate 响应重写末字节
        # ——客户端所持产物与其 // hash: 行真实不符）→「比对」走真后端核验 →
        # 消息行 ds-msg-bad 红态＋真实原因；撤销拦截重新生成 → 红态重置
        self._seed_server_model()
        page = self.browser.new_page()

        def _tamper_last_byte(route):
            response = route.fetch()  # 真请求真响应（record_generate 等副作用照常）
            data = response.json()
            text = data.get("text") or ""
            if text:
                data["text"] = text[:-1] + ("Y" if text.endswith("X") else "X")
            route.fulfill(status=response.status,
                          content_type="application/json",
                          body=json.dumps(data, ensure_ascii=False))

        try:
            page.route("**/api/designer/generate", _tamper_last_byte)
            page.goto(self.base + "/")
            self._enter_design(page)
            self._open_gen_panel(page)
            with page.expect_response("**/api/designer/generate") as resp_info:
                page.click("#ds-gen-dialog [data-ds-gen-act='run']")
            data = resp_info.value.json()
            self.assertTrue(
                str(data.get("text") or "").endswith(("X", "Y")),
                "拦截重写生效：客户端收到末字节被篡改的产物")
            page.wait_for_function(
                "() => document.getElementById('ds-gen-msg').textContent"
                ".includes('已生成')",
                timeout=30000)
            # 篡改末字节 → 比对变红（DOM 断言：ds-msg-bad 类＋真实原因文案）
            page.click("#ds-gen-dialog [data-ds-gen-act='verify']")
            page.wait_for_function(
                "() => { const el = document.getElementById('ds-gen-msg');"
                " return el.classList.contains('ds-msg-bad') &&"
                " el.textContent.includes('与头后内容摘要不一致'); }",
                timeout=30000)
            msg = self._gen_msg(page)
            self.assertIn("比对不一致：", msg)
            self.assertIn("// hash: 与头后内容摘要不一致", msg)
            self.assertTrue(page.eval_on_selector(
                "#ds-gen-msg", "el => el.classList.contains('ds-msg-bad')"),
                "篡改末字节后比对必须标红（ds-msg-bad）")
            # 撤销拦截 → 重新生成真产物 → 红态随新产物重置
            page.unroute("**/api/designer/generate")
            page.click("#ds-gen-dialog [data-ds-gen-act='run']")
            page.wait_for_function(
                "() => { const el = document.getElementById('ds-gen-msg');"
                " return !el.classList.contains('ds-msg-bad') &&"
                " el.textContent.includes('已生成'); }",
                timeout=30000)
            self.assertFalse(page.eval_on_selector(
                "#ds-gen-msg", "el => el.classList.contains('ds-msg-bad')"),
                "重新生成后红态重置")
        finally:
            page.close()


if __name__ == "__main__":
    unittest.main()
