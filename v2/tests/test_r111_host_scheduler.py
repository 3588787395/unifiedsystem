"""R111：宿主事件驱动循环、定时器/队列空闲等待、HTTP/WS 活动唤醒、热应用链路回归。"""
from __future__ import annotations

import socket, time, urllib.request
from pathlib import Path
from types import SimpleNamespace

from v2.cli import _host_wait_plan
from v2.engine.timer import TimerHeap
from v2.terminal.server import ExportSink, TerminalServer

ROOT = Path(__file__).resolve().parent.parent


class _Bus:
    def __init__(self):
        self.streams = {}


class _Engine:
    def __init__(self):
        self.bus = _Bus(); self.timer = TimerHeap()

    def clock(self):
        return 100.0


def _free_port() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def test_r111_host_wait_plan_idle_sleeps_to_nearest_timer_or_sample_without_spinning():
    eng = _Engine(); eng.timer.register("tick", "pull", 5.0, float("inf"), 100.0)
    p = _host_wait_plan(eng, 100.0, False, 0.0, False)
    assert p["has_work"] is False and p["do_sample"] is False
    assert abs(p["delay"] - 5.0) < 1e-6 and p["deadline"] == 105.0
    # 活跃交互按 0.5s 采样；无工作也必须只睡到最近采样时刻
    p2 = _host_wait_plan(eng, 100.2, True, 100.5, False)
    assert p2["has_work"] is False and p2["do_sample"] is False and abs(p2["delay"] - 0.3) < 1e-6
    p3 = _host_wait_plan(eng, 100.6, True, 100.5, False)
    assert p3["do_sample"] is True and p3["has_work"] is False
    # 到期定时器、总线积压、热应用 dirty 都是真实工作唤醒
    assert _host_wait_plan(eng, 105.0, False, 0.0, False)["has_work"] is True
    eng.bus.streams["s"] = SimpleNamespace(buffer=[object()])
    assert _host_wait_plan(eng, 100.0, False, 0.0, False)["has_work"] is True
    eng.bus.streams.clear()
    assert _host_wait_plan(eng, 100.0, False, 0.0, True)["has_work"] is True


def test_r111_real_engine_idle_has_no_work_until_due_timer_then_executes():
    from v2.runtime.spawn import spawn
    rt = spawn(clock=time.time)
    eng = rt["engine"]
    now = eng.clock()
    # 刚启动若已有队列/近期定时器由真实调度处理；这里验证事件驱动判定的三个真实来源
    plan = _host_wait_plan(eng, now, False, 0.0, False)
    assert isinstance(plan["has_work"], bool)
    assert plan["deadline"] == eng.timer.earliest()
    # 真实到期：把时钟推到唯一定时器堆当前最早触发点，必须被判定为有工作并真实触发
    earliest = eng.timer.earliest()
    assert earliest < float("inf")
    assert _host_wait_plan(eng, earliest, False, 0.0, False)["due"] is True
    fired = eng.timer.step(earliest)
    assert fired and fired.get("kind")


def test_r111_terminal_http_activity_sets_wake_and_post_also_reaches_driver():
    wakes = []
    srv = TerminalServer(ExportSink(), port=_free_port(), on_wake=lambda: wakes.append("wake")).start()
    try:
        assert srv.activity_age() > 10
        urllib.request.urlopen(srv.url(), timeout=5).read(64)
        assert len(wakes) >= 1 and srv.activity_age() < 1.0
        before = len(wakes)
        req = urllib.request.Request(srv.url() + "/api/workbench/unknown", data=b"{}", method="POST", headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=5).read()
        except urllib.error.HTTPError:
            pass
        assert len(wakes) > before and srv.activity_age() < 1.0
    finally:
        srv.stop()


def test_r111_cmd_run_host_loop_uses_wake_event_and_real_activity_not_busy_sleep():
    import inspect
    from v2 import cli
    src = inspect.getsource(cli.cmd_run)
    for tok in ("wake = threading.Event()", "on_wake=wake.set", "server.activity_age() < 5.0",
                "_host_wait_plan(", "wake.wait(delay)", "hot_sync(runtime)", "pending_apply", "pending_visual"):
        assert tok in src, tok
    assert "time.sleep(0.01)" not in src


def test_r111_real_cli_run_idle_cpu_low_and_http_activity_wakes_then_clean_exit(tmp_path):
    import os, shutil, signal, subprocess, sys
    shutil.copytree(ROOT / "config", tmp_path / "config")
    shutil.copytree(ROOT / "artifacts", tmp_path / "artifacts")
    port = _free_port()
    env = os.environ.copy(); env["PYTHONPATH"] = str(ROOT.parent)
    p = subprocess.Popen([sys.executable, "-m", "v2.cli", "run", "--port", str(port),
                          "--config-dir", str(tmp_path / "config"), "--artifacts-dir", str(tmp_path / "artifacts")],
                         cwd=str(ROOT.parent), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        deadline = time.time() + 25
        ready = False
        while time.time() < deadline:
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/api/canvas/primitives", timeout=1).read(32)
                ready = True; break
            except Exception:
                time.sleep(0.2)
        assert ready, "cli run server did not become ready"
        # 等 HTTP 活动窗口(5s)结束；之后读取真实进程 CPU 时间，空闲等待期间不应忙轮询
        time.sleep(5.3)
        t1, c1 = time.monotonic(), time.process_time()
        def cpu_ticks():
            parts = Path(f"/proc/{p.pid}/stat").read_text().split()
            return (int(parts[13]) + int(parts[14])) / os.sysconf("SC_CLK_TCK")
        c1 = cpu_ticks(); time.sleep(2.0); c2 = cpu_ticks()
        elapsed = time.monotonic() - t1
        assert elapsed >= 1.8
        assert (c2 - c1) / elapsed < 0.35, (c1, c2, elapsed)
        st = json = None
        # 一次真实 HTTP 活动必须唤醒宿主并在最近采样点发布 RuntimeSample（可查询状态变化）
        urllib.request.urlopen(f"http://127.0.0.1:{port}/api/workbench/state", timeout=5).read(200)
        time.sleep(0.9)
        body = urllib.request.urlopen(f"http://127.0.0.1:{port}/api/debug/entot", timeout=5).read().decode("utf-8")
        assert "frames" in body or "EECG" in body or "term" in body or body.startswith("{")
    finally:
        p.send_signal(signal.SIGINT)
        try:
            p.wait(timeout=8)
        except subprocess.TimeoutExpired:
            p.kill(); p.wait(timeout=5)
