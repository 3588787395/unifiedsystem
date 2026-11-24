"""任务 6.5：AST 扫描禁用集（spec §1.5，P5'+P9'）。

全文件遍历 run.py 的 Call/Attribute 节点；禁用集 12 项（bus.*/store.*/
timer.*/engine.* 私有读取）。例外语义（P9'/R4-B1）：体自身只读 API
（body.stats()/body.meta）不属于引擎内部、不在禁用集。命中仅允许出现在按
方法名列名的白名单（装配/注入/持久化/恢复 10 方法 + 演示 _run_once_demo）；
spec §1.4 表的 12 个端点/视图方法在 6.3 改造后对禁用集 0 命中（端点方法与
表一一对应，表改测试跟着改，不允许漂移）。
"""

from __future__ import annotations

import ast
import os
import unittest

RUN_PY = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "run.py"
)

# 禁用集 12 项（spec §1.5）：11 个属性对 + bus.stream(*).stats 特例。
FORBIDDEN_PAIRS = frozenset(
    {
        ("bus", "watermarks"),
        ("bus", "streams"),
        ("bus", "backpressure_total"),
        ("bus", "peek"),
        ("store", "ids"),
        ("store", "total_bytes"),
        ("store", "digest"),
        ("timer", "snapshot_now"),
        ("engine", "body_table"),
        ("engine", "iteration"),
        ("engine", "graph_version"),
    }
)

# 白名单按方法名列名：装配/注入/持久化/恢复 10 个 + 演示 _run_once_demo。
WHITELIST = frozenset(
    {
        "_mount",
        "register_timers",
        "inject",
        "submit_event",
        "inject_order",
        "_track_slots",
        "inject_fault",
        "persist_snapshots",
        "restore_snapshots",
        "expand_config",
        "_run_once_demo",
    }
)

# spec §1.4 表的 12 个端点/视图方法（与表一一对应）。
ENDPOINTS = (
    "telemetry",
    "_monitor_metrics",
    "_archive_replay",
    "_stream_views",
    "_five_segment_view",
    "data_source",
    "_metrics_stats",
    "graph",
    "_body_view",
    "lag_view",
    "replay_payload",
    "_api",
)

# 6.3 已删除的直读端点（并入 telemetry / 由通道承接）——run.py 全文件不得再有。
DELETED_METHODS = ("_monitor_metrics", "_archive_replay")


def _chain(node) -> list:
    """Attribute 链的扁平段名（self.bus.watermarks → ['self','bus','watermarks']）。"""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return list(reversed(parts))


def _forbidden_desc(attr_node) -> str | None:
    """命中禁用集则返回可读描述，否则 None（body.stats()/body.meta 不在集内）。"""
    parts = _chain(attr_node)
    if len(parts) >= 2 and tuple(parts[-2:]) in FORBIDDEN_PAIRS:
        return ".".join(parts)
    # 特例：bus.stream(*).stats —— 结果上的 stats 读取。
    if attr_node.attr == "stats" and isinstance(attr_node.value, ast.Call):
        func = attr_node.value.func
        if isinstance(func, ast.Attribute) and func.attr == "stream":
            func_parts = _chain(func)
            if len(func_parts) >= 2 and func_parts[-2] == "bus":
                return ".".join(func_parts) + "().stats"
    return None


def _scan(source: str):
    """返回 (hits, funcs)：hits = [(行号, 描述, 所在方法名或 None)]。"""
    tree = ast.parse(source)
    funcs = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]

    def enclosing(line):
        best = None
        for func in funcs:
            if func.lineno <= line <= func.end_lineno:
                if best is None or (func.end_lineno - func.lineno) < (
                    best.end_lineno - best.lineno
                ):
                    best = func
        return best

    hits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            desc = _forbidden_desc(node)
            if desc:
                owner = enclosing(node.lineno)
                hits.append((node.lineno, desc, owner.name if owner else None))
    return hits, {func.name: func for func in funcs}


class NoDirectEngineReadsTests(unittest.TestCase):
    """端点/视图不得直读引擎私有状态（命中仅限白名单方法）。"""

    @classmethod
    def setUpClass(cls):
        with open(RUN_PY, encoding="utf-8") as fh:
            cls.hits, cls.funcs = _scan(fh.read())
        cls.by_method: dict = {}
        for _line, _desc, method in cls.hits:
            cls.by_method[method] = cls.by_method.get(method, 0) + 1

    def test_forbidden_hits_only_in_whitelisted_methods(self):
        offenders = [
            (line, desc, method)
            for line, desc, method in self.hits
            if method not in WHITELIST
        ]
        self.assertEqual(
            offenders,
            [],
            "禁用集命中出现在白名单之外：%s" % offenders,
        )

    def test_endpoint_methods_have_zero_hits(self):
        for name in ENDPOINTS:
            if name in DELETED_METHODS:
                continue
            self.assertIn(name, self.funcs, "端点方法缺失：%s" % name)
            self.assertEqual(
                self.by_method.get(name, 0), 0, "端点方法仍有禁用集命中：%s" % name
            )

    def test_deleted_direct_read_helpers_absent(self):
        for name in DELETED_METHODS:
            self.assertNotIn(
                name,
                self.funcs,
                "6.3 已删除的直读方法仍存在：%s" % name,
            )

    def test_whitelist_methods_exist(self):
        missing = sorted(WHITELIST - set(self.funcs))
        self.assertEqual(
            missing,
            [],
            "白名单方法名与 run.py 漂移（重命名未同步测试清单）：%s" % missing,
        )

    def test_detector_self_check(self):
        """检测器自检：禁用集可命中、体只读 API 与注入调用不误报。"""
        detected = {
            "x = self.bus.watermarks()": True,
            "x = self.bus.streams()": True,
            "x = system.bus.backpressure_total": True,
            "x = self.bus.peek(1)": True,
            "x = self.bus.stream('a').stats": True,
            "x = self.store.ids()": True,
            "x = self.store.total_bytes()": True,
            "x = self.store.digest()": True,
            "x = self.timer.snapshot_now()": True,
            "x = self.engine.body_table": True,
            "x = self.engine.iteration": True,
            "x = self.engine.graph_version": True,
            "x = body.stats()": False,
            "x = body.meta": False,
            "x = self.bus.stream('a')": False,
            "x = self.bus.push(event)": False,
            "x = frame['iteration']": False,
            "x = self.monitor_body.state": False,
        }
        for source, expected in detected.items():
            hits, _funcs = _scan(source)
            self.assertEqual(
                bool(hits),
                expected,
                "检测器对 %r 命中=%r，期望 %r" % (source, hits, expected),
            )


if __name__ == "__main__":
    unittest.main()
