# -*- coding: utf-8 -*-
"""3.7 两目标互操作（doc B §5.4:241-242）：同一快照/事件格式跨目标接续。

① 快照互通（headless-script ↔ run.System）：System.persist_snapshots 的
   目录由生成脚本 --restore 无损接续（digest/迭代号一致）；生成脚本
   --persist 的目录由 System.restore_snapshots 接回（digest 一致 + 体状态
   还原）。两侧同一分片/inflight/meta 三件套，无翻译层。
② 事件互通（headless-script → ui-package 文档的看板体）：headless 侧
   ticker 体产出 view.deck 命令，System 侧看板体（ui-package 契约文档的
   同一流/同一 kind）消费；--events-out 逐事件重放给 System.submit_event，
   断言看板 revisions/ops 与 deck.mode 逐事件对齐。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.generate import generate_artifact
from engine.envelope import new_event


def _stream(name, schema, capacity=8, semantics="Snapshot"):
    return {
        "name": name,
        "schema": schema,
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": semantics,
        "capacity": capacity,
    }


def _interop_dsl():
    """业务图（与 test_generate._dsl 同形状，独立命名避免混淆）。"""
    return {
        "version": "v1",
        "name": "互通测试",
        "streams": [
            _stream("s", ["demo.in"]),
            _stream("t", ["demo.mapped"]),
            _stream("ctl", ["ctrl.timer.register", "ctrl.graph.switch"], 32, "Command"),
            _stream("timer.ticks", ["timer.tick"], 64),
        ],
        "bodies": [
            {"id": "src", "type": "demo_mapper", "subscribe": ["s"], "produce": ["t"]},
            {"id": "sink", "type": "demo_sink", "subscribe": ["t"], "produce": []},
        ],
    }


def _event_dsl():
    """事件互通图：ticker 体产看板命令，board 看板体消费。"""
    return {
        "version": "v1",
        "name": "事件互通",
        "streams": [
            _stream("ui.command", ["view.deck", "view.layout", "view.reset"], 32, "Command"),
            _stream("demo.out", ["view.changed"], 32),
            _stream("ctl", ["ctrl.timer.register", "ctrl.graph.switch"], 32, "Command"),
            _stream("timer.ticks", ["timer.tick"], 64),
        ],
        "bodies": [
            {
                "id": "ticker",
                "type": "demo_sink",
                "label": "行情体",
                "subscribe": ["timer.ticks"],
                "produce": ["ui.command"],
                "fn": {"ref": "tests.test_interop_two_targets:ticker_fn"},
            },
            {
                "id": "board",
                "type": "view",
                "label": "看板体",
                "subscribe": ["ui.command"],
                "produce": ["demo.out"],
            },
        ],
    }


def ticker_fn(state, events):
    """事件互通②的 headless 体函数：定时事件 → 看板命令（fn.ref 引入）。"""
    new_state = dict(state)
    out = []
    for event in events:
        if event.kind != "timer.tick":
            continue
        payload = event.payload or {}
        if str(payload.get("body_id")) != "ticker":
            continue
        new_state["emitted"] = int(new_state.get("emitted", 0)) + 1
        out.append(
            new_event(
                "Cmd",
                "view.deck",
                "board",
                {"mode": "headless", "focus": "ticker", "zoom": 1.5},
                {"tick": event.seq},
                ts=event.ts,
            )
        )
    return new_state, out


def _write_headless(tmp: Path, dsl) -> Path:
    art = generate_artifact(dsl, "headless-script")
    script = tmp / "headless.py"
    script.write_text(art["text"], encoding="utf-8", newline="\n")
    return script


def _run_headless(script: Path, cwd: Path, *args):
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env["PYTHONUTF8"] = "1"
    env.pop("PYTHONIOENCODING", None)
    proc = subprocess.run(
        [sys.executable, str(script)] + [str(a) for a in args],
        capture_output=True,
        text=True,
        cwd=str(cwd),
        env=env,
        timeout=300,
    )
    return proc


class TestSnapshotInterop(unittest.TestCase):
    """① 快照互通：System ↔ headless 双向接续，digest 逐字节一致。"""

    def test_system_snapshot_restored_by_headless_and_back(self):
        from run import System

        dsl = _interop_dsl()
        # 正向：System 快照 → headless --restore 接续（digest/迭代号一致）。
        system = System(interval=0.01, dsl=dsl)
        result = system.submit_event("s", "demo.in", "alpha", {"n": 2})
        self.assertTrue(result["ok"], result)
        system.step()
        system.step()
        self.assertEqual(2, system.engine.iteration)
        with tempfile.TemporaryDirectory(prefix="ds_interop_") as tmp:
            tmp_path = Path(tmp)
            snap = tmp_path / "snap"
            system.persist_snapshots(snap)
            expected_digest = system.store.digest()
            run_dir = tmp_path / "run"
            run_dir.mkdir()
            script = _write_headless(run_dir, dsl)
            proc = _run_headless(
                script, run_dir,
                "--restore", "../snap", "--iterations", "0",
            )
            self.assertEqual(0, proc.returncode, proc.stderr[-800:])
            summary = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertTrue(summary["ok"], summary)
            self.assertTrue(summary["restored"])
            self.assertEqual(2, summary["restored_iteration"])
            self.assertEqual(expected_digest, summary["digest"])

            # 反向：headless --persist → System.restore_snapshots 接回。
            snap2 = tmp_path / "snap2"
            proc2 = _run_headless(
                script, run_dir,
                "--emit", "s|demo.in|alpha|{\"n\": 2}",
                "--iterations", "3", "--interval", "0",
                "--persist", "../snap2",
            )
            self.assertEqual(0, proc2.returncode, proc2.stderr[-800:])
            summary2 = json.loads(proc2.stdout.strip().splitlines()[-1])
            self.assertTrue(summary2["ok"], summary2)
            system2 = System(interval=0.01, dsl=_interop_dsl())
            restored = system2.restore_snapshots(snap2)
            self.assertEqual(summary2["digest"], restored["digest"])
            self.assertEqual(3, restored["iteration"])
            # 体状态还原：src 处理过 1 条，sink 计数/求和对齐。
            src = system2.engine.body_table["src"]
            sink = system2.engine.body_table["sink"]
            self.assertEqual(1, src.state["processed"])
            self.assertEqual({"count": 1, "sum": 3}, sink.state)


class TestEventInterop(unittest.TestCase):
    """② 事件互通：headless 产 view.deck → System 看板体逐事件消费。"""

    def test_headless_events_consumed_by_board_body(self):
        from run import System

        dsl = _event_dsl()
        with tempfile.TemporaryDirectory(prefix="ds_interop_evt_") as tmp:
            tmp_path = Path(tmp)
            script = _write_headless(tmp_path, dsl)
            events_file = tmp_path / "events.jsonl"
            proc = _run_headless(
                script, tmp_path,
                "--emit",
                "ctl|ctrl.timer.register|sys.timer.control|"
                "{\"op\": \"register\", \"body_id\": \"ticker\", \"kind\": \"emit\", \"interval\": 0.01}",
                "--iterations", "4", "--interval", "0.05",
                "--events-out", "events.jsonl",
            )
            self.assertEqual(0, proc.returncode, proc.stderr[-800:])
            summary = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertTrue(summary["ok"], summary)
            self.assertTrue(events_file.exists(), "--events-out 未落盘")

            recorded = [
                json.loads(line)
                for line in events_file.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            deck_events = [
                entry["event"]
                for entry in recorded
                if entry.get("stream") == "ui.command"
                and entry.get("event", {}).get("kind") == "view.deck"
            ]
            self.assertGreaterEqual(len(deck_events), 1, "headless 未产出 view.deck 事件")

            # System 侧重放：同一流/同一 kind/同一 payload，看板体逐事件消费。
            system = System(interval=0.01, dsl=_event_dsl())
            for event in deck_events:
                replay = system.submit_event(
                    "ui.command",
                    event["kind"],
                    event.get("subject", ""),
                    event.get("payload") or {},
                    event.get("meta") or {},
                    cat=event.get("cat", "Cmd"),
                )
                self.assertTrue(replay["ok"], replay)
                system.step()
            board = system.engine.body_table["board"]
            self.assertEqual(len(deck_events), board.state["revisions"])
            self.assertEqual(len(deck_events), board.state["ops"])
            self.assertEqual("headless", board.state["deck"]["mode"])
            self.assertEqual("ticker", board.state["deck"]["focus"])
            # 看板体按契约回告变更流（ui-package 契约文档记录的同一格式）；
            # demo.out 无订阅者：每帧批量被 drain 清空，只留最后一次的变更在队。
            changed = system.bus.stream("demo.out").peek()
            self.assertEqual(1, len(changed))
            self.assertEqual("view.changed", changed[0].kind)
            self.assertEqual({"source": "view"}, changed[0].meta)
            self.assertEqual(len(deck_events), changed[0].payload["revisions"])
            self.assertEqual(len(deck_events), changed[0].payload["ops"])
            self.assertIn("card_count", changed[0].payload)

    def test_ui_package_documents_same_streams_and_kinds(self):
        """ui-package 契约文档与事件互通同一流名/kind（文档即契约）。"""
        dsl = _event_dsl()
        art = generate_artifact(dsl, "ui-package")
        names = [entry["path"] for entry in art["files"]]
        self.assertEqual(["app.js", "index.html"], sorted(names))
        html = art["files"][0]["text"]
        js = art["files"][1]["text"]
        self.assertIn("RenderSnapshotEvent 契约", html)
        self.assertIn("ui.command", html)
        self.assertIn("demo.out", html)
        self.assertIn("view.changed", html)
        self.assertIn("RENDER_SNAPSHOT_EVENT", js)
        self.assertIn("applyEvent", js)
        self.assertIn('"ticker"', js)
        self.assertIn('"board"', js)


if __name__ == "__main__":
    unittest.main()
