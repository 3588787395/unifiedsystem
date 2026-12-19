"""R18 规范化静态/结构证据：S5 / V6 / V7 / V11（不改生产实现，逐条给可执行核验）。"""
from __future__ import annotations
import copy, re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]


def test_s5_engine_has_no_business_identifiers_new_needs_never_edit_engine():
    """S5：引擎源码不包含任何业务统一体/算子/流名；新增业务只改配置/生成物，不改引擎。"""
    src = "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "v2/engine").glob("*.py")))
    banned = ["tick_source", "factor_calc", "factor.ma20", "signal_pool", "dashboard_view", "materializer", "exec.order", "delay_feedback", "sink.factor", "src.signal", "rsi", "sma"]
    hits = [w for w in banned if re.search(rf"(?<![A-Za-z0-9_]){re.escape(w)}(?![A-Za-z0-9_])", src)]
    assert hits == [], hits
    # 引擎文件清单固定（六文件），业务数量/名称不进入引擎参数
    assert sorted(p.name for p in (ROOT / "v2/engine").glob("*.py")) == ["__init__.py", "bus.py", "engine.py", "envelope.py", "snapshot.py", "timer.py"]


def test_v6_canvas_is_meta_ui_field_with_world_infinite_layers_primitives():
    from v2.meta.config_loader import load_config
    cfg = load_config(ROOT / "v2/config")
    meta = next(b for b in cfg["bodies"] if b["id"] == "meta.self")
    canvas = meta["ui"]["画布"]
    assert canvas["size"] == "infinite" and canvas["coordinate"] == "world"
    assert canvas["layers"] == ["背景", "连线", "卡片", "浮层"]
    assert canvas["primitives"] == ["矩形", "圆角矩形", "圆", "线段", "贝塞尔曲线", "文字", "进度条", "颜色"]
    assert meta["ui"]["连线"]["shape"] == "贝塞尔曲线" and meta["ui"]["连线"]["particles"] is True
    # 画布归属 meta.self 的 ui 字段，不是独立配置/代码
    assert "meta.self" == meta["id"]


def test_v7_render_frame_is_incremental_diff_not_full_replay():
    from v2.runtime.spawn import spawn
    rt = spawn(clock=lambda: 1.0, config_dir=str(ROOT / "v2/config"), artifacts_dir=str(ROOT / "v2/artifacts"))
    e, cfg = rt["engine"], rt["config"]
    def pub(c):
        e.publish("meta.config.changes", e._envelope("Command", "ConfigChange", "meta.self", c, 0.0))
        e.tick(); e.deliver()
        frames = e.render_frames()
        assert len(frames) == 1
        return frames[0]
    f1 = pub(cfg); f2 = pub(copy.deepcopy(cfg))
    assert len(f1["ops"]) > 100 and f2["ops"] == []  # 无变化 → 零增量
    c3 = copy.deepcopy(cfg); c3["bodies"][0]["role"] = "视图E2E更改"; f3 = pub(c3)
    assert len(f3["ops"]) == 1 and f3["ops"][0]["op"] == "update"  # 单点变更 → 单条 update 帧，不是全量 541 图元


def test_v11_terminal_reads_only_frames_and_has_no_second_channel():
    """V11：终端 server 只做传输/转发，不 import 引擎或核心计算；静态 JS 只消费 WS RenderFrame。"""
    srv = (ROOT / "v2/terminal/server.py").read_text(encoding="utf-8")
    for banned in ("from v2.engine", "import v2.engine", "from v2.core", "import v2.core", "from v2.meta", "import v2.meta"):
        assert banned not in srv, banned
    js = (ROOT / "v2/terminal/static/terminal.js").read_text(encoding="utf-8")
    assert "RenderFrame" in js and "WebSocket" in js
    # 终端对帧只登记/搬运：on_frame 只 append + 广播；无引擎计算调用
    on_frame = srv.split("def on_frame", 1)[1].split("async def _broadcast", 1)[0]
    assert "frames.append" in on_frame and "engine" not in on_frame.lower()


def test_m3_meta_codegen_has_no_concrete_behavior_template_names():
    """M3/M5：元统一体 codegen 只是通用壳；具体 behavior/流/schema 模板名全部在资源线。"""
    meta_src = (ROOT / "v2/meta/codegen.py").read_text(encoding="utf-8")
    names = ["rolling_indicator", "tick_source", "factor_sink", "delta_source", "recorder", "signal_source", "delay_feedback", "materializer", "dashboard_view", "signal_pool", "exec_order", "factor_perf", "factor.ma20", "market.bars", "entity.snapshot"]
    hits = [n for n in names if n in meta_src]
    assert hits == [], hits
    assert len(meta_src.splitlines()) <= 25
    assert "from v2.resources.codegen_templates import render_code as _template_render" in meta_src
    tpl = (ROOT / "v2/resources/codegen_templates.py").read_text(encoding="utf-8")
    assert "def render_code(" in tpl and all(n in tpl for n in ("rolling_indicator", "tick_source", "signal_pool"))
