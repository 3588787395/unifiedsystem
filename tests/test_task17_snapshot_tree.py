# -*- coding: utf-8 -*-
"""任务 17（P2-18 快照树）机器验收探针（checklist 17.1）。

绑定文本（逐字）：
- spec.md:135：`P2-18（Task 17）快照树按父子路径建树（`sdk/composite.py:204-211`）+子树对比；`
- tasks.md:144-145：`## Task 17｜P2-18 快照树` / `- [ ] 17.1 按父子路径建树（`sdk/composite.py:204-211` 现拍平）；快照差异页按子树对比。`
- checklist.md:95-96：`## Task 16/17/18/19/20/21` / `- [ ] 16.1 篡改快照→报错（测试）。17.1 快照树按父子路径；子树对比 DOM 断言。18.1 压测目标标注“自定性能目标，不作文档达标判据”。19.1 布局 DOM 断言。20.1 删定义→其余仍生成/运行（测试）。21.1 全量回归全绿。`
- 覆盖矩阵 spec-review-round1.md:345：`| P2-18 快照树 | Task 17 | ⚠️ | 只要求 `snapshot_tree()` 输出；未要求“按父子路径建树”（`sdk/composite.py:204-211` 现为拍平）+ 快照差异页按子树对比 |`（⚠️＝评审强制并入两要求）
- 审核项 18（independent-audit.md:261）：`18. **快照树形化**：`engine/store.py` 从平铺 `body_id→bytes` 改为按父子路径建树节点（`sdk/composite.py:204-211` 已按 `child.id` 拍平），提供 `snapshot_tree()` 返回节点树，供“快照差异”页按子树对比。`

验收面（两交付物）：
① 后端 System.snapshot_tree()（run.py——原审核项 18 的 engine/store.py 放置
   系建议：StateStore 仅平铺 body_id→bytes 无体图，树所需父子结构在装配体表
   _assembly_bodies——任务 6 口径与引擎运行体表等价、读取不经引擎内部）：
   按父子路径建树——顶层 path==id；复合体递归 body.children（与
   sdk/composite.py:204-211 snapshot_parts 拍平的是同一子图）；内置体
   （生命周期/设计器/平台装配——13 体）如实入树（快照全景）；节点
   {id, path, part_sha256, bytes, children}；part_sha256 与任务 16 persist
   哈希同源（store 分片原字节 sha256 十六进制小写；M5 snapshot=off 体不进
   store → null/0）；返回 {"roots": [节点], "total": 节点数}；
   平铺存储零改动（任务 16 闭合面：StateStore/composite.snapshot_parts/
   persist_snapshots/restore_snapshots 不动——树是视图非存储改写）；
② GET /api/snapshot/tree 路由（{"roots", "total"}——真 HTTP 往返）；
③ 快照差异页（11b）子树对比：体路径表 dsBottomBodyPathMap（"/" 连接父子
   路径，顶层即 id）→ 差异行带 data-ds-path 承载全路径、子行嵌套父行
   .ds-diff-kids 容器（DOM 结构非扁平）；新增/移除/变更三段与 ds-diff-*
   三色语义保留；「运行快照树」区块消费 GET /api/snapshot/tree——节点行
   .ds-tree-row 带父子路径 data-ds-path、子节点嵌套 .ds-tree-kids 容器、
   分片 sha256 显前 8 位（后端值——MF-22 前端零自算）；
④ DOM 断言（checklist 17.1「子树对比 DOM 断言」）：真服务子进程
   （run.py --port --dsl demo --data demo——恒挂 DEMO_DSL、无通达信探测依赖）
   ＋Playwright Chromium（口径同 tests/test_task15_surface.py）：
   服务端播种含重命名复合体副本（-t17 后缀）的草稿 → 进设计层（loadDesign
   回填 #design-json）→ 点「快照差异」页签 → 新增段根行与子行均带
   data-ds-path 全路径且子行嵌套父行内（非扁平）；「运行快照树」区块：
   clean.hotspot 行＋嵌套 hotspot.scan/hotspot.score 子行、data-ds-path 值
   与后端 /api/snapshot/tree 路径一致、行文本含该节点分片 sha256 前 8 位
   （后端值）；无子体顶层体行 path==id 退化；浏览器二进制缺失明确失败
   （提示 python -m playwright install chromium），不静默 skip。
"""

from __future__ import annotations

import copy
import faulthandler
import hashlib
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

import run
from run import System, WorkbenchHandler
from engine.time_source import BacktestClock

NODE_KEYS = {"id", "path", "part_sha256", "bytes", "children"}
COMPOSITE = "clean.hotspot"  # DEMO_DSL 复合体（config/demo_graph.py:139-171）
COMPOSITE_CHILDREN = ("hotspot.scan", "hotspot.score")


def _stream(name, schema, semantics="Snapshot", capacity=8):
    return {
        "name": name,
        "schema": list(schema),
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": semantics,
        "capacity": capacity,
    }


def _task17_dsl():
    """双体数据面（src→sink，无复合体）＋System 挂载必需系统流（与任务 16 同形）。"""
    return {
        "version": "v1",
        "name": "task17_snapshot_tree",
        "streams": [
            _stream("demo.in", ["demo.in"]),
            _stream("demo.out", ["demo.mapped"]),
            _stream("timer.ticks", ["timer.tick"], capacity=64),
            _stream("ctl", ["ctrl.timer.register", "ctrl.graph.switch"],
                    semantics="Command", capacity=32),
        ],
        "bodies": [
            {"id": "src", "type": "demo_mapper",
             "subscribe": ["demo.in"], "produce": ["demo.out"]},
            {"id": "sink", "type": "demo_sink",
             "subscribe": ["demo.out"], "produce": []},
        ],
    }


def make_system(dsl):
    return run.System(
        interval=0.02,
        dsl=copy.deepcopy(dsl),
        clock=BacktestClock(0.0),
        advance_step=1.2,
    )


def _walk(node):
    yield node
    for child in node["children"]:
        yield from _walk(child)


def _walk_all(tree):
    for root in tree["roots"]:
        yield from _walk(root)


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


class SnapshotTreeBackendTests(unittest.TestCase):
    """① 后端 snapshot_tree()：父子路径树＋节点形状＋同源哈希＋退化负例。"""

    def test_demo_tree_paths_nesting_and_builtin_panorama(self):
        system = make_system(run.DEMO_DSL)
        for _ in range(2):
            system.pump()
        tree = system.snapshot_tree()
        # 复合体子树：顶层 path==id；子体路径 “父/子”（composite.py:204-211 同一子图）
        comp = next((n for n in tree["roots"] if n["id"] == COMPOSITE), None)
        self.assertIsNotNone(comp, "DEMO_DSL 复合体 clean.hotspot 应入树")
        self.assertEqual(COMPOSITE, comp["path"], "顶层节点 path==id")
        self.assertEqual(
            ["%s/%s" % (COMPOSITE, child) for child in COMPOSITE_CHILDREN],
            [child["path"] for child in comp["children"]],
            "复合体子体按父子路径建树")
        # 节点形状（键集精确——只增不删不改名）
        for node in _walk_all(tree):
            self.assertEqual(NODE_KEYS, set(node.keys()), node.get("path"))
        # 内置体全景：13 体随装配体表如实入树（任务 16 挂载口径）
        root_ids = {root["id"] for root in tree["roots"]}
        for builtin in ("audit", "designer", "sys.timer.control", "validator"):
            self.assertIn(builtin, root_ids, "内置体应入树（快照全景）")
        self.assertGreaterEqual(len(root_ids), 13, "内置体至少 13 体全景")
        # total＝全部节点数（根＋子体；不计路径，计节点）
        walked = list(_walk_all(tree))
        self.assertEqual(len(walked), tree["total"], "total＝节点总数")
        self.assertGreater(tree["total"], len(tree["roots"]), "复合体子体计入 total")

    def test_part_sha256_same_source_as_persist_hash(self):
        """part_sha256 与任务 16 persist 哈希同源：store 原字节 sha256，双向对账。"""
        with tempfile.TemporaryDirectory(prefix="t17_src_") as tmp:
            system = make_system(run.DEMO_DSL)
            for _ in range(2):
                system.pump()
            tree = system.snapshot_tree()
            nodes_by_id = {node["id"]: node for node in _walk_all(tree)}
            # 在 store 的节点：part_sha256/bytes 与 store 原字节严格一致（独立复算）
            for body_id in system.store.ids():
                part = system.store.get(body_id)
                node = nodes_by_id[body_id]
                self.assertEqual(
                    hashlib.sha256(part).hexdigest(), node["part_sha256"],
                    body_id)
                self.assertEqual(len(part), node["bytes"], body_id)
            # 任务 16 persist 同源对账：meta 每分片 (body_id, sha256) 与树节点一致
            snap = os.path.join(tmp, "snap")
            system.persist_snapshots(snap)
            with open(os.path.join(snap, "meta.json"), encoding="utf-8") as fh:
                meta = json.load(fh)
            tree_pairs = {
                (node["id"], node["part_sha256"])
                for node in _walk_all(tree)
                if node["part_sha256"] is not None
            }
            meta_pairs = {(p["body_id"], p["sha256"]) for p in meta["parts"]}
            self.assertEqual(
                meta_pairs, tree_pairs,
                "树节点哈希与任务 16 persist 分片哈希同源（同一拍平面）")

    def test_snapshot_off_body_null_sha_zero_bytes(self):
        """M5 snapshot=off 体不进 store → part_sha256=null、bytes=0（如实入树）。"""
        dsl = _task17_dsl()
        dsl["bodies"][1]["modules"] = {"snapshot": False}
        system = make_system(dsl)
        for _ in range(2):
            system.pump()
        self.assertNotIn("sink", system.store.ids(), "前置：M5=off 不进状态存储")
        tree = system.snapshot_tree()
        nodes_by_id = {node["id"]: node for node in _walk_all(tree)}
        self.assertIn("sink", nodes_by_id, "snapshot=off 体仍入树（全景）")
        self.assertIsNone(nodes_by_id["sink"]["part_sha256"])
        self.assertEqual(0, nodes_by_id["sink"]["bytes"])
        self.assertIn("src", system.store.ids())
        self.assertIsNotNone(nodes_by_id["src"]["part_sha256"])

    def test_no_composite_paths_degrade_to_top_level_ids(self):
        """退化负例：无复合体 → 全部 root path==id、无 “/” 路径、children 空。"""
        system = make_system(_task17_dsl())
        system.pump()
        tree = system.snapshot_tree()
        self.assertIn("src", {root["id"] for root in tree["roots"]})
        for node in _walk_all(tree):
            self.assertEqual(node["id"], node["path"],
                             "无复合体：path 退化为顶层 id")
            self.assertNotIn("/", node["path"])
            self.assertEqual([], node["children"])
        self.assertEqual(len(tree["roots"]), tree["total"],
                         "无子体：total＝根节点数")


class SnapshotTreeRouteTests(unittest.TestCase):
    """② 路由级：GET /api/snapshot/tree → {"roots", "total"}（真 HTTP 往返）。"""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix="task17_route_")
        cls.addClassCleanup(tmp.cleanup)
        cls.system = System(
            definitions_root=os.path.join(tmp.name, "definitions"),
            audit_path=os.path.join(tmp.name, "audit.jsonl"),
            artifacts_dir=os.path.join(tmp.name, "artifacts"),
        )
        cls.system.pump()
        cls.system.pump()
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

    def test_get_snapshot_tree_route(self):
        status, tree = _http_json(
            "http://127.0.0.1:%d/api/snapshot/tree" % self.port)
        self.assertEqual(200, status)
        self.assertIsInstance(tree["roots"], list)
        self.assertIsInstance(tree["total"], int)
        nodes_by_path = {node["path"]: node for node in _walk_all(tree)}
        self.assertIn(COMPOSITE, nodes_by_path, "复合体顶层节点")
        self.assertIn("%s/%s" % (COMPOSITE, COMPOSITE_CHILDREN[0]),
                      nodes_by_path, "复合体子体父子路径")
        comp = nodes_by_path[COMPOSITE]
        self.assertEqual(
            ["%s/%s" % (COMPOSITE, child) for child in COMPOSITE_CHILDREN],
            [child["path"] for child in comp["children"]])
        # 同源校验（路由往返后哈希仍与 store 原字节一致）
        part = self.system.store.get(COMPOSITE)
        if part is not None:
            self.assertEqual(hashlib.sha256(part).hexdigest(),
                             comp["part_sha256"])
            self.assertEqual(len(part), comp["bytes"])


class SnapshotTreeDomTests(unittest.TestCase):
    """④ DOM 级：快照差异页签子树对比（data-ds-path 非扁平嵌套）＋运行快照树区块。"""

    @classmethod
    def setUpClass(cls):
        # 挂死看门狗：服务启动＋DOM 断言超 300s 即转储全线程栈退出（口径同 task15）
        faulthandler.dump_traceback_later(300, exit=True)
        try:
            cls._boot()
        except BaseException:
            faulthandler.cancel_dump_traceback_later()
            raise

    @classmethod
    def _boot(cls):
        # 真实工作台服务：子进程 run.py（--dsl demo --data demo——恒挂 DEMO_DSL，
        # 无通达信目录探测依赖；空闲端口；日志落临时文件防管道阻塞）
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        cls.port = sock.getsockname()[1]
        sock.close()
        cls.base = "http://127.0.0.1:%d" % cls.port
        env = {key: value for key, value in os.environ.items()
               if key != "PYTHONIOENCODING"}
        env["PYTHONUTF8"] = "1"
        cls._log = tempfile.NamedTemporaryFile(
            prefix="t17_tree_", suffix=".log", delete=False)
        cls.server = subprocess.Popen(
            [sys.executable, "run.py", "--port", str(cls.port),
             "--dsl", "demo", "--data", "demo"],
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

    def _seed_probe_draft(self):
        """服务端播种探针草稿：运行图＋clean.hotspot 重命名副本（-t17）。"""
        _status, design = _http_json(self.base + "/api/design")
        dsl = copy.deepcopy(design["dsl"])
        self.assertIn(COMPOSITE, {b.get("id") for b in dsl["bodies"]},
                      "DEMO_DSL 运行图应含复合体")
        probe = copy.deepcopy(
            next(b for b in dsl["bodies"] if b.get("id") == COMPOSITE))

        def _rename(node):
            if isinstance(node, dict):
                for key in ("id", "child"):
                    if isinstance(node.get(key), str):
                        node[key] += "-t17"
                for value in list(node.values()):
                    _rename(value)
            elif isinstance(node, list):
                for item in node:
                    _rename(item)

        _rename(probe)
        draft = copy.deepcopy(dsl)
        draft["bodies"].append(probe)
        _http_json(self.base + "/api/designer/event", {
            "kind": "set_model",
            "payload": {
                "text": json.dumps(draft, ensure_ascii=False),
                "reason": "任务 17 探针：复合体重命名副本（子树对比）",
            },
        })
        return probe

    def _enter_design(self, page):
        page.click('#mode-bar [data-mode="design"]')
        page.wait_for_function(
            "() => { const el = document.getElementById('design-json');"
            " return !!el && el.value.length > 10; }",
            timeout=30000)

    def test_snapshots_tab_subtree_diff_and_running_tree(self):
        probe = self._seed_probe_draft()
        page = self.browser.new_page()
        try:
            page.goto(self.base + "/")
            self._enter_design(page)
            page.click('button[data-ds-tab="snapshots"]')
            # 子树对比：新增段根行（data-ds-path＝顶层路径）出现
            probe_root = probe["id"]
            page.wait_for_selector(
                '.ds-diff-sec .ds-diff-add[data-ds-path="%s"]' % probe_root,
                timeout=30000)
            # 子行嵌套父行内（.ds-diff-kids 容器——DOM 结构非扁平）且携带全路径
            first_child = "%s/%s" % (probe_root, probe["children"][0]["id"])
            nested = page.query_selector(
                '.ds-diff-sec .ds-diff-add[data-ds-path="%s"]'
                ' [data-ds-path="%s"]' % (probe_root, first_child))
            self.assertIsNotNone(
                nested, "子体差异行应嵌套在父行内（非扁平：data-ds-path 分组）")
            self.assertIn(first_child, nested.text_content(),
                          "子行携带父子全路径")
            # 运行快照树区块：后端真值对账（/api/snapshot/tree）
            _status, tree = _http_json(self.base + "/api/snapshot/tree")
            paths = {node["path"]: node for node in _walk_all(tree)}
            self.assertIn(COMPOSITE, paths)
            comp = paths[COMPOSITE]
            self.assertEqual(
                ["%s/%s" % (COMPOSITE, child) for child in COMPOSITE_CHILDREN],
                [child["path"] for child in comp["children"]])
            tree_root = page.wait_for_selector(
                '[data-ds-snap-tree] .ds-tree-row[data-ds-path="%s"]'
                % COMPOSITE, timeout=30000)
            # 树子节点嵌套父行内（.ds-tree-kids 容器）＋路径 attr 与后端一致
            tree_child = page.query_selector(
                '[data-ds-snap-tree] [data-ds-path="%s"]'
                ' [data-ds-path="%s"]' % (COMPOSITE, comp["children"][0]["path"]))
            self.assertIsNotNone(
                tree_child, "运行快照树子节点应嵌套父行内（父子路径层级）")
            # MF-22：分片 sha256 前 8 位取后端值展示（前端零自算）
            self.assertIsNotNone(comp["part_sha256"], "复合体分片应在 store")
            self.assertIn(comp["part_sha256"][:8], tree_root.text_content(),
                          "节点行显示后端分片 sha256 前 8 位")
            # 退化负例：无子体顶层体（demo.mapper）行 path==id（无斜杠）
            self.assertIn("demo.mapper", paths)
            self.assertEqual("demo.mapper", paths["demo.mapper"]["path"])
            leaf = page.wait_for_selector(
                '[data-ds-snap-tree] .ds-tree-row[data-ds-path="demo.mapper"]',
                timeout=30000)
            self.assertIsNone(leaf.query_selector(".ds-tree-kids"),
                              "无复合体子体：树行退化为顶层 id（无嵌套容器）")
        finally:
            page.close()


if __name__ == "__main__":
    unittest.main()
