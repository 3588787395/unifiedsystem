"""任务 7（P1-7 顶栏/状态栏）机器验收探针（checklist 7.1）。

GET /api/status（System.status_view）字段清单与真实源绑定（验收 tasks.md
:107-108）：① 顶栏模式条七段（doc D :58 逐字——设计 校验 测试 生成 审查
发布 观测；顺序不得偏）；② 状态栏绑定四项（doc D H20:309——校验状态/测试
状态/生成哈希/发布状态）各读唯一真实源禁硬编码：校验←设计器六体校验链
（validator.last 最近校验摘要＋designer rev/validated_rev/last_error）、
测试←system.last_tests（与 GET /api/tests 同源）、生成哈希←最近一次
/api/designer/generate 摘要（record_generate/last_generate）、发布←设计
版本链最新 manifest（definition_store.list_designs 升序末位）；③ :74 三
不变量段（引擎不变/定时器唯一/无第二通道）架构不变量事实常真；④ 四项随
真实操作变化（非静态串）——好图/坏图切换校验态、last_tests 透传、生成
摘要落定、发布版本递进。

HTTP 路由走线（GET /api/status → 四项 text 回填 DOM）由
tests/test_task55_headless.py 任务 7 DOM 断言经 dsStatusRefresh 实际覆盖；
本文件进程内直测 System.status_view 聚合口径（定义库/审计层注入临时目录
隔离，不落仓库）。
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.demo_graph import build_demo_dsl
from config.generate import generate_artifact
from run import System


def _stream(name, schema):
    """完整流六元组（typesystem 校验要求全字段；与 test_designer._stream 同形）。"""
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
    """最小无环图（demo.mapper → demo.sink）：lint 干净，validate_design 应 ok。"""
    return {
        "version": "t7-chain",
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


class Task7StatusTests(unittest.TestCase):
    """模式条七段逐字＋状态栏四项真实源绑定（System.status_view）。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="task7_status_")
        self.addCleanup(tmp.cleanup)
        self.system = System(
            definitions_root=os.path.join(tmp.name, "definitions"),
            audit_path=os.path.join(tmp.name, "audit.jsonl"),
            artifacts_dir=os.path.join(tmp.name, "artifacts"),
        )

    # ---- ① 顶栏模式条七段（doc D :58 逐字；顺序不得偏）＋③ 三不变量段 ----

    def test_modes_seven_verbatim_and_invariants(self):
        view = self.system.status_view()
        self.assertTrue(view["ok"])
        self.assertEqual(
            ["设计", "校验", "测试", "生成", "审查", "发布", "观测"],
            view["modes"],
            "模式条七段须 doc D :58 逐字且顺序不得偏",
        )
        self.assertEqual(
            {"engine_unchanged": True, "single_timer": True, "no_second_channel": True},
            view["invariants"],
            ":74 三不变量段（引擎不变/定时器唯一/无第二通道）事实常真",
        )

    # ---- ② 四项键在、类型正确、响应可序列化 ----

    def test_four_items_shape_and_serializable(self):
        view = self.system.status_view()
        for key in ("validation", "tests", "genhash", "publish"):
            item = view[key]
            self.assertIsInstance(item, dict, key)
            self.assertIsInstance(item["state"], str, key)
            self.assertIsInstance(item["text"], str, key)
            self.assertTrue(item["text"], "%s 渲染文本非空" % key)
        self.assertIsInstance(view["genhash"]["bytes"], int)
        self.assertIsInstance(view["publish"]["version"], str)
        json.dumps(view, ensure_ascii=False)  # HTTP 下发口径：响应可序列化

    # ---- ④-校验：随真实校验链变化（好图 ok → 环图/坏图 error），非静态串 ----

    def test_validation_follows_real_chain(self):
        system = self.system
        view = system.status_view()
        self.assertEqual("idle", view["validation"]["state"])  # 校验链尚无报告
        self.assertEqual("未校验", view["validation"]["text"])
        seed = _chain_dsl()
        res = system.designer_event(
            "set_model",
            {"text": json.dumps(seed, ensure_ascii=False), "reason": "载入当前图"},
        )
        self.assertTrue(res["ok"], res)
        view = system.status_view()
        self.assertEqual("ok", view["validation"]["state"])
        self.assertEqual("校验通过", view["validation"]["text"])
        self.assertGreater(view["validation"]["rev"], 0)
        self.assertEqual(
            view["validation"]["validated_rev"], view["validation"]["rev"],
            "HTTP 排空路径每次提交即同步走完整校验链",
        )
        # 真实环报告（demo 图自带 pool.resident 自环——任务 8 环横幅同一现场）
        res = system.designer_event(
            "set_model",
            {"text": json.dumps(build_demo_dsl(), ensure_ascii=False), "reason": "环图探针"},
        )
        self.assertTrue(res["ok"], res)  # designer 提交不阻断，校验链只报告
        view = system.status_view()
        self.assertEqual("error", view["validation"]["state"])
        self.assertEqual(1, view["validation"]["issues"], "DS-CYCLE-01 一条")
        self.assertTrue(
            view["validation"]["text"].startswith("校验失败 · "),
            view["validation"]["text"],
        )
        # 编译失败路径（未知统一体类型）：compile_error 入文案、DS-COMPILE-01 入账
        bad = {"bodies": [{"id": "t7.bad", "type": "no_such_kind"}], "streams": []}
        res = system.designer_event(
            "set_model",
            {"text": json.dumps(bad, ensure_ascii=False), "reason": "坏图探针"},
        )
        self.assertTrue(res["ok"], res)
        view = system.status_view()
        self.assertEqual("error", view["validation"]["state"])
        self.assertEqual(1, view["validation"]["issues"], "DS-COMPILE-01 一条")
        self.assertTrue(
            view["validation"]["text"].startswith("校验失败 · "),
            view["validation"]["text"],
        )

    # ---- ④-测试：与 GET /api/tests 同源（system.last_tests 透传，禁硬编码） ----

    def test_tests_item_reads_last_tests(self):
        system = self.system
        view = system.status_view()
        self.assertEqual("idle", view["tests"]["state"])
        self.assertEqual("测试 未运行", view["tests"]["text"])
        system.last_tests = {"status": "running", "started": 1.0, "cmd": "py -m unittest"}
        view = system.status_view()
        self.assertEqual("running", view["tests"]["state"])
        self.assertEqual("测试 运行中", view["tests"]["text"])
        system.last_tests = {
            "status": "failed", "finished": 2.0, "returncode": 1,
            "summary": "FAILED (failures=1)", "tail": "",
        }
        view = system.status_view()
        self.assertEqual("failed", view["tests"]["state"])
        self.assertEqual("测试 失败", view["tests"]["text"])
        self.assertEqual("FAILED (failures=1)", view["tests"]["summary"])
        system.last_tests = {"status": "weird"}  # 未知状态原样透传不粉饰
        self.assertEqual("测试 weird", system.status_view()["tests"]["text"])

    # ---- ④-生成哈希：随真实生成摘要落定（record_generate 唯一写点） ----

    def test_genhash_follows_generate(self):
        system = self.system
        view = system.status_view()
        self.assertEqual("idle", view["genhash"]["state"])
        self.assertEqual("未生成", view["genhash"]["text"])
        artifact = generate_artifact(build_demo_dsl(), target="headless-script")
        system.record_generate(artifact)  # POST /api/designer/generate 路由同口径
        view = system.status_view()
        self.assertEqual("ok", view["genhash"]["state"])
        self.assertEqual("headless-script", view["genhash"]["target"])
        self.assertEqual(artifact["sha256"], view["genhash"]["sha256"])
        self.assertEqual(artifact["bytes"], view["genhash"]["bytes"])
        self.assertIn(artifact["sha256"][:8], view["genhash"]["text"])
        self.assertIn(str(artifact["bytes"]), view["genhash"]["text"])

    # ---- ④-发布：读版本链最新 manifest（升序末位＝最新；版本递进） ----

    def test_publish_item_reads_latest_manifest(self):
        system = self.system
        view = system.status_view()
        self.assertEqual("idle", view["publish"]["state"])
        self.assertEqual("未发布", view["publish"]["text"])
        manifest = system.publish_design_library(build_demo_dsl(), note="任务 7 发布探针")
        self.assertEqual("1", str(manifest["version"]))
        view = system.status_view()
        self.assertEqual("ok", view["publish"]["state"])
        self.assertEqual("1", view["publish"]["version"])
        self.assertIn("发布 v1", view["publish"]["text"])
        self.assertTrue(view["publish"]["created"], "manifest 时间戳须透传")
        manifest = system.publish_design_library(build_demo_dsl(), note="任务 7 第二版")
        self.assertEqual("2", str(manifest["version"]))
        view = system.status_view()
        self.assertEqual("2", view["publish"]["version"], "升序清单末位＝最新版本")
        self.assertIn("发布 v2", view["publish"]["text"])


if __name__ == "__main__":
    unittest.main()
