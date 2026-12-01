# -*- coding: utf-8 -*-
"""任务 16（P2-17 快照哈希）机器验收探针（checklist 16.1：篡改快照→报错）。

绑定文本（逐字）：
- spec.md:135：`P2-17（Task 16）快照哈希+篡改负例；`
- tasks.md:141-142：`## Task 16｜P2-17 快照哈希` / `- [ ] 16.1 篡改负例：篡改即报错。`
- checklist.md:95-96：`## Task 16/17/18/19/20/21` / `- [ ] 16.1 篡改快照→报错（测试）。`
- 覆盖矩阵 spec-review-round1.md:344：`| P2-17 快照哈希 | Task 16 | ✅ | 建议补"篡改即报错"的负例（已有
  `checklist.md:60`） |`（「checklist.md:60」系评审时点行号漂移，按内容不按行号）
- 审核项 17（independent-audit.md:260）：meta.json 增加每分片 sha256 与总 digest，
  restore_snapshots 恢复前逐片校验，不一致明确报错（原 :2743-2824 只校验体集合
  与文件存在，分片内容零校验——篡改分片字节会静默恢复）。

验收面：
① persist：meta["parts"] 每分片 64 位小写十六进制 sha256（分片原字节）＋总
   digest（公式独立复算钉死：按 body_id 排序的 "body_id:sha256" 行以 \\n 连接
   后整体 sha256；空分片集即 sha256("")）；
② restore 正例：逐片校验通过、verified_parts==分片数、digest/体状态往返一致；
③ 16.1 负例（篡改即报错）：篡改分片文件字节→ValueError 点名 body_id＋期望/
   实际哈希，且失败后 System 零突变（store digest/iteration/时钟/逐体字节与
   状态全等——两遍原子性）；篡改 meta 总 digest→ValueError；篡改 meta 某分片
   sha256（文件与 meta 不符）→ValueError 点名该分片；
④ 宽松口径（互通保持）：分片缺 "sha256"/meta 缺 "digest"（headless 模板快照
   形态）→跳过该项哈希校验恢复照常成功（verified_parts 如实计 0）；
⑤ 空分片集：digest 公式空集即 sha256("")（单测钉死）；挂载 System 恒含内置
   体分片（真实 persist 落不出空集），恢复侧以手工空集 meta（parts=[]＋
   digest=sha256("")）验证零片零校验通过。
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run
from engine.time_source import BacktestClock

EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()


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


def _dsl():
    """双体数据面（src→sink）＋System 挂载必需系统流；与既有快照测试同形。"""
    return {
        "version": "v1",
        "name": "task16_snapshot_hash",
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


def _read_meta(snap):
    with open(os.path.join(snap, "meta.json"), encoding="utf-8") as fh:
        return json.load(fh)


def _expected_digest(meta):
    """总 digest 公式独立复算（不调用生产 _snapshot_digest——避免循环论证）。"""
    lines = [
        "%s:%s" % (item["body_id"], item["sha256"])
        for item in sorted(meta["parts"], key=lambda p: p["body_id"])
    ]
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def _fingerprint(system):
    """System 全量指纹：零突变断言依据（store/进度/时钟/逐体状态）。"""
    return {
        "store_digest": system.store.digest(),
        "store": {bid: system.store.get(bid) for bid in system.store.ids()},
        "iteration": system.engine.iteration,
        "next_seq": system.engine.next_seq,
        "clock": system.clock.now(),
        "states": {
            bid: copy.deepcopy(body.state)
            for bid, body in system.engine.body_table.items()
        },
    }


class PersistHashFieldsTests(unittest.TestCase):
    """① persist：每分片 sha256＋总 digest（公式独立复算＋确定性）。"""

    def test_persist_writes_per_part_sha256_and_digest(self):
        with tempfile.TemporaryDirectory(prefix="t16_persist_") as tmp:
            snap = os.path.join(tmp, "snap")
            system = make_system(_dsl())
            for _ in range(2):
                system.pump()
            system.persist_snapshots(snap)
            meta = _read_meta(snap)
            self.assertTrue(meta["parts"], "双体快照应有分片")
            for item in meta["parts"]:
                body_id = item["body_id"]
                with open(os.path.join(snap, "parts", "%s.json" % body_id), "rb") as fh:
                    data = fh.read()
                self.assertEqual(
                    hashlib.sha256(data).hexdigest(), item["sha256"],
                    "分片 %s 的 sha256 必须是原字节摘要" % body_id)
                self.assertRegex(item["sha256"], r"^[0-9a-f]{64}$")
                self.assertIn("bytes", item, "既有键保留（只增不删）")
            self.assertEqual(_expected_digest(meta), meta["digest"],
                             "总 digest 符合文档公式")
            # 确定性：同状态再落一盘 → 逐分片 sha256 与总 digest 完全一致
            snap2 = os.path.join(tmp, "snap2")
            system.persist_snapshots(snap2)
            meta2 = _read_meta(snap2)
            self.assertEqual(
                [(p["body_id"], p["sha256"]) for p in meta["parts"]],
                [(p["body_id"], p["sha256"]) for p in meta2["parts"]])
            self.assertEqual(meta["digest"], meta2["digest"])

    def test_persist_empty_parts_digest_is_sha256_of_empty(self):
        """空分片集 digest 公式（docstring 定义）：_snapshot_digest([])=sha256("")。

        挂载 System 恒含内置体分片（设计器六体/平台体等随 parts 透传），真实
        persist 落不出空集——空集形态按可行性以公式单测＋恢复侧手工空集钉死
        （见 test_restore_empty_parts_zero_verified）。
        """
        self.assertEqual(EMPTY_SHA256, run._snapshot_digest([]))
        # 单分片：公式与手写 "body_id:sha256" 文本一致（非空串≠空集 digest）
        one = "src", hashlib.sha256(b"state").hexdigest()
        self.assertEqual(
            hashlib.sha256(b"src:" + one[1].encode()).hexdigest(),
            run._snapshot_digest([one]))


class RestoreVerificationTests(unittest.TestCase):
    """②③⑤ restore：正例往返＋16.1 三类篡改负例（零突变）＋空集。"""

    def _persisted(self, tmp, pumps=2):
        system = make_system(_dsl())
        for _ in range(pumps):
            system.pump()
        snap = os.path.join(tmp, "snap")
        system.persist_snapshots(snap)
        return system, snap

    def test_restore_roundtrip_verified(self):
        with tempfile.TemporaryDirectory(prefix="t16_rt_") as tmp:
            original, snap = self._persisted(tmp)
            meta = _read_meta(snap)
            fresh = make_system(_dsl())
            result = fresh.restore_snapshots(snap)
            self.assertEqual(len(meta["parts"]), result["verified_parts"],
                             "每片都过逐片校验")
            self.assertEqual(result["restored_parts"], result["verified_parts"])
            self.assertEqual(original.store.digest(), result["digest"])
            for body_id in original.store.ids():
                self.assertEqual(original.store.get(body_id),
                                 fresh.store.get(body_id), body_id)

    def test_restore_empty_parts_zero_verified(self):
        """恢复侧空分片集（手工 meta：parts=[]＋digest=sha256("")）→零片零校验通过。"""
        with tempfile.TemporaryDirectory(prefix="t16_rt0_") as tmp:
            snap = os.path.join(tmp, "snap")
            system = make_system(_dsl())
            system.pump()
            system.persist_snapshots(snap)
            meta = _read_meta(snap)
            meta["parts"] = []
            meta["digest"] = EMPTY_SHA256
            with open(os.path.join(snap, "meta.json"), "w", encoding="utf-8") as fh:
                json.dump(meta, fh, ensure_ascii=False, sort_keys=True)
            fresh = make_system(_dsl())
            result = fresh.restore_snapshots(snap)
            self.assertEqual(0, result["restored_parts"])
            self.assertEqual(0, result["verified_parts"])

    def test_tampered_part_file_raises_and_zero_mutation(self):
        """16.1 验收：篡改分片字节→ValueError 点名 body_id，System 零突变。"""
        with tempfile.TemporaryDirectory(prefix="t16_tamper_") as tmp:
            _, snap = self._persisted(tmp)
            part_path = os.path.join(snap, "parts", "sink.json")
            with open(part_path, "rb") as fh:
                original_bytes = fh.read()
            with open(part_path, "wb") as fh:
                fh.write(b'{"tampered": true}')
            fresh = make_system(_dsl())
            before = _fingerprint(fresh)
            with self.assertRaises(ValueError) as ctx:
                fresh.restore_snapshots(snap)
            message = str(ctx.exception)
            self.assertIn("sink", message, "报错必须点名被篡改的 body_id")
            self.assertIn("期望 sha256", message)
            self.assertIn("实际", message)
            self.assertEqual(
                hashlib.sha256(b'{"tampered": true}').hexdigest(),
                message.split("实际")[-1].strip(), "实际哈希即篡改后字节摘要")
            # 原子性：失败后 System 零突变（store/进度/时钟/逐体状态全等）
            self.assertEqual(before, _fingerprint(fresh),
                             "校验失败不得有任何状态突变")
            # 修复回原字节后恢复即成功（校验语义正确而非误报）
            with open(part_path, "wb") as fh:
                fh.write(original_bytes)
            result = fresh.restore_snapshots(snap)
            self.assertEqual(len(_read_meta(snap)["parts"]),
                             result["verified_parts"])

    def test_tampered_meta_digest_raises_and_zero_mutation(self):
        with tempfile.TemporaryDirectory(prefix="t16_digest_") as tmp:
            _, snap = self._persisted(tmp)
            meta = _read_meta(snap)
            meta["digest"] = "0" * 64  # 分片文件与逐片 sha256 均完好，总 digest 篡改
            with open(os.path.join(snap, "meta.json"), "w", encoding="utf-8") as fh:
                json.dump(meta, fh, ensure_ascii=False, sort_keys=True)
            fresh = make_system(_dsl())
            before = _fingerprint(fresh)
            with self.assertRaises(ValueError) as ctx:
                fresh.restore_snapshots(snap)
            self.assertIn("快照总 digest 不符", str(ctx.exception))
            self.assertEqual(before, _fingerprint(fresh))

    def test_tampered_meta_part_sha256_raises_names_part(self):
        """篡改 meta 中某分片 sha256（文件与 meta 不符）→报错点名该分片。"""
        with tempfile.TemporaryDirectory(prefix="t16_meta_") as tmp:
            _, snap = self._persisted(tmp)
            meta = _read_meta(snap)
            for item in meta["parts"]:
                if item["body_id"] == "sink":
                    item["sha256"] = "0" * 64
            with open(os.path.join(snap, "meta.json"), "w", encoding="utf-8") as fh:
                json.dump(meta, fh, ensure_ascii=False, sort_keys=True)
            fresh = make_system(_dsl())
            before = _fingerprint(fresh)
            with self.assertRaises(ValueError) as ctx:
                fresh.restore_snapshots(snap)
            message = str(ctx.exception)
            self.assertIn("快照分片哈希不符", message)
            self.assertIn("sink", message, "报错必须点名 meta 被篡改的分片")
            self.assertEqual(before, _fingerprint(fresh))


class LenientInteropShapeTests(unittest.TestCase):
    """④ 宽松口径：无哈希字段（headless 模板快照形态）→跳过校验恢复照常。"""

    def test_headless_shape_meta_restores_without_hash_fields(self):
        with tempfile.TemporaryDirectory(prefix="t16_lenient_") as tmp:
            original = make_system(_dsl())
            for _ in range(2):
                original.pump()
            snap = os.path.join(tmp, "snap")
            original.persist_snapshots(snap)
            # 手工剥成 headless 模板形态：分片无 "sha256"、meta 无 "digest"
            meta = _read_meta(snap)
            meta["parts"] = [
                {"body_id": item["body_id"], "bytes": item["bytes"]}
                for item in meta["parts"]
            ]
            meta.pop("digest")
            with open(os.path.join(snap, "meta.json"), "w", encoding="utf-8") as fh:
                json.dump(meta, fh, ensure_ascii=False, sort_keys=True)
            fresh = make_system(_dsl())
            result = fresh.restore_snapshots(snap)
            expected_count = len(meta["parts"])
            self.assertEqual(expected_count, result["restored_parts"],
                             "分片照常回填")
            self.assertEqual(0, result["verified_parts"], "无哈希字段如实计 0")
            self.assertEqual(original.store.digest(), result["digest"])
            for body_id in original.store.ids():
                self.assertEqual(original.store.get(body_id),
                                 fresh.store.get(body_id), body_id)


if __name__ == "__main__":
    unittest.main()
