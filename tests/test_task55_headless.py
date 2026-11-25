"""任务 5.5 无头浏览器验收（checklist 5.5.3-②/③）＋任务 7（P1-7）DOM 断言。

真实工作台服务（子进程 run.py）＋ Playwright Chromium：
① 桩 /api/designer/event 返 500 → 触发真实 UI 编辑动作（Ctrl+Z 撤销）→
   DOM 断言界面无该改动（#design-json/未归档标记不变）且失败显性可见；
② page.evaluate Object.keys(window.DS) → 无 model/nodes/edges/undo/redo（纯视图态）；
③ 刷新后模型仍在（模型真相驻后端 designer 体，重进设计层即回填）；
④ 任务 7（P1-7 checklist 7.1-②）：顶栏模式条七段（doc D :58 逐字——设计
   校验 测试 生成 审查 发布 观测；顺序不得偏）＋状态栏绑定四项（doc D
   H20:309——校验/测试/生成哈希/发布状态）DOM 存在、初始占位非空、经
   dsStatusRefresh（GET /api/status）回填真实文本。

浏览器二进制缺失时明确失败（提示 python -m playwright install chromium），
不许静默 skip。
"""

from __future__ import annotations

import faulthandler
import json
import os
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


def _http_json(url, payload=None, timeout=10):
    """最小 JSON GET/POST（服务探活与播种；不引入第三方依赖）。"""
    if payload is None:
        req = urllib.request.Request(url, method="GET")
    else:
        req = urllib.request.Request(
            url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST")
        req.add_header("Content-Type", "application/json; charset=utf-8")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class Task55HeadlessTests(unittest.TestCase):
    """5.5.3-② 500 桩 DOM 不变＋window.DS 纯视图；5.5.3-③ 刷新模型仍在。"""

    @classmethod
    def setUpClass(cls):
        # 挂死看门狗：整模块（服务启动＋浏览器三测）超 300s 即转储全线程栈并
        # 退出——雷声大不静默（实测空载 13s/重载 44s，300s 为重载余量）；
        # 挂死现场（含 Playwright 驱动管线）一次取证，不无限悬停吞掉整轮跑。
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
            prefix="t55_headless_", suffix=".log", delete=False)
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
        # Chromium：缺失即明确失败（不静默 skip）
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
        design = _http_json(self.base + "/api/design")
        _http_json(self.base + "/api/designer/event", {
            "kind": "set_model",
            "payload": {
                "text": json.dumps(design["dsl"], ensure_ascii=False),
                "reason": "载入当前图",
            },
        })

    def _enter_design(self, page, expect=None):
        """进入设计层并等 loadDesign 完成（#design-json 回填模型文本）。

        expect：额外等待文本框含该子串（重进设计层时文本框已非空，
        仅等「非空」会立即返回读到旧值——须等本次渲染态回填到位）。
        """
        page.click('#mode-bar [data-mode="design"]')
        if expect:
            page.wait_for_function(
                "(needle) => { const el = document.getElementById('design-json');"
                " return !!el && el.value.includes(needle); }",
                arg=str(expect), timeout=30000)
        else:
            page.wait_for_function(
                "() => { const el = document.getElementById('design-json');"
                " return !!el && el.value.length > 10; }",
                timeout=30000)

    def test_500_stub_leaves_dom_unchanged(self):
        # 5.5.3-②：编辑事件被桩 500 → 界面无该改动（模型/未归档标记原样），
        # 失败显性可见（#design-result 报「撤销失败」）
        self._seed_server_model()
        page = self.browser.new_page()
        try:
            page.route("**/api/designer/event", lambda route: route.fulfill(
                status=500, content_type="application/json",
                body=json.dumps({"error": "stub 500"})))
            page.goto(self.base + "/")
            self._enter_design(page)
            before_json = page.eval_on_selector("#design-json", "el => el.value")
            before_dirty = page.eval_on_selector(
                "#ds-status-dirty", "el => el.textContent")
            # 真实 UI 编辑动作：Ctrl+Z 撤销（POST /api/designer/event {kind:"undo"}）
            page.keyboard.press("Control+z")
            page.wait_for_function(
                "() => document.getElementById('design-result').textContent"
                ".includes('撤销失败')",
                timeout=10000)
            after_json = page.eval_on_selector("#design-json", "el => el.value")
            after_dirty = page.eval_on_selector(
                "#ds-status-dirty", "el => el.textContent")
            self.assertEqual(before_json, after_json, "500 下 #design-json 不得变")
            self.assertEqual(before_dirty, after_dirty, "500 下未归档标记不得变")
            self.assertIn(
                "撤销失败",
                page.eval_on_selector("#design-result", "el => el.textContent"))
        finally:
            page.close()

    def test_window_ds_pure_view_state(self):
        # 5.5.3-②：window.DS 只留纯视图/选区/临时层键——无模型与撤销栈
        self._seed_server_model()
        page = self.browser.new_page()
        try:
            page.goto(self.base + "/")
            self._enter_design(page)
            keys = page.evaluate("Object.keys(window.DS)")
            for banned in ("model", "nodes", "edges", "undo", "redo", "dirty"):
                self.assertNotIn(banned, keys, "window.DS 不得含 %s" % banned)
            for expected in ("view", "sel"):
                self.assertIn(expected, keys)
        finally:
            page.close()

    def test_refresh_keeps_model(self):
        # 5.5.3-③：经 UI 编辑 API 建体 → 重进设计层/整页刷新 → 模型仍在
        page = self.browser.new_page()
        try:
            page.goto(self.base + "/")
            self._enter_design(page)
            _http_json(self.base + "/api/designer/event", {
                "kind": "add_node",
                "payload": {"name": "headless.node", "type": "entity"},
            })
            self._enter_design(page, expect="headless.node")  # 重进＝重拉渲染态
            self.assertIn(
                "headless.node",
                page.eval_on_selector("#design-json", "el => el.value"))
            page.reload()
            self._enter_design(page, expect="headless.node")  # 整页刷新后重进
            self.assertIn(
                "headless.node",
                page.eval_on_selector("#design-json", "el => el.value"))
        finally:
            page.close()

    def test_task7_status_bar_dom(self):
        # 任务 7（P1-7 checklist 7.1-②）：顶栏模式条七段（doc D :58 逐字——设计
        # 校验 测试 生成 审查 发布 观测；顺序不得偏）＋状态栏绑定四项（H20:309）
        # DOM 存在、初始占位非空、经 dsStatusRefresh（GET /api/status）回填真实文本
        self._seed_server_model()
        page = self.browser.new_page()
        try:
            page.goto(self.base + "/")
            # 四项先证存在＋初始占位非空（读点在进设计层前——避回填竞态）
            placeholders = {
                "ds-status-validation": "校验 —",
                "ds-status-tests": "测试 —",
                "ds-status-genhash": "生成 —",
                "ds-status-publish": "发布 —",
            }
            for span_id, placeholder in placeholders.items():
                initial = page.eval_on_selector(
                    "#" + span_id, "el => el.textContent.trim()")
                self.assertEqual(placeholder, initial, "%s 初始占位" % span_id)
            self._enter_design(page)
            labels = page.eval_on_selector_all(
                "#designer [data-ds-phase]",
                "els => els.map(el => el.textContent.trim())")
            self.assertEqual(
                ["设计", "校验", "测试", "生成", "审查", "发布", "观测"],
                labels, "模式条七段须 doc D :58 逐字且顺序不得偏")
            for span_id, placeholder in placeholders.items():
                # 等 dsStatusRefresh（GET /api/status）以真实文本替换占位
                page.wait_for_function(
                    "(arg) => { const el = document.getElementById(arg[0]);"
                    " return !!el && el.textContent.trim() !== arg[1]; }",
                    arg=[span_id, placeholder], timeout=15000)
                text = page.eval_on_selector(
                    "#" + span_id, "el => el.textContent.trim()")
                self.assertTrue(text, "%s 回填文本非空" % span_id)
                self.assertNotEqual(placeholder, text, "%s 已回填" % span_id)
        finally:
            page.close()


if __name__ == "__main__":
    unittest.main()
