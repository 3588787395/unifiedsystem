"""R18 规范化静态/结构证据：S5 / V6 / V7 / V11（不改生产实现，逐条给可执行核验）。"""
from __future__ import annotations
import copy, json, re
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
    js = (ROOT / "v2/terminal/static/renderer/terminal.js").read_text(encoding="utf-8")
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
    assert "def render_code(" in tpl
    # R50 P0-1：模板目录外置到资源 JSON，通用壳不含具体业务模板名字面量
    business_names = ["rolling_indicator", "tick_source", "factor_sink", "delta_source", "recorder", "signal_source", "delay_feedback", "materializer", "dashboard_view", "signal_pool", "exec_order", "factor_perf"]
    assert [n for n in business_names if n in tpl] == []
    catalog = json.loads((ROOT / "v2/resources/behavior_catalog.json").read_text(encoding="utf-8"))
    assert set(business_names) <= set(catalog["handlers"]) and {"workbench_designer", "workbench_registry"} <= set(catalog["handlers"])
    assert len(set(catalog["handlers"].values())) == len(catalog["handlers"]) and len(catalog["handlers"]) >= 14
    # R49 P0-2 / R50 P0-1：代码生成器不得内置具体业务默认映射/路径/参数
    import yaml
    for banned in ("factor.ma20", "factor_ma20", "src.signal", "exec.order", "factor_calc", "ma20", "SH000001"):
        assert banned not in tpl, f"codegen_templates 仍内置业务名/默认参数: {banned}"
    meta_srcs = "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "v2/meta").glob("*.py")))
    assert set(re.findall(r"\b[A-Z][A-Za-z0-9_]*Event\b", meta_srcs)) <= {"ControlEvent"}, "元统一体仅允许协议级 ControlEvent，不得含业务事件名"
    dash = yaml.safe_load((ROOT / "v2/config/bodies/dashboard_view/body.yaml").read_text(encoding="utf-8"))
    beh = dash["behavior"]
    assert beh["pad_map"]["FactorEvent"] == "ma20" and beh["stream_sources"]["factor.ma20"] == "factor_calc"
    assert beh["pad_sources"]["pool"] == "signal_pool" and beh["pads_order"]


def test_g2_boundary_layers_outer_to_inner_order_structure():
    """G2/v25：最外 无穷画布 → 协议汽泡 → 色身 → 生活环境，逐层嵌套且标题顺序固定。"""
    from v2.meta.config_loader import load_config
    from v2.seal.formation import validate
    from v2.ui import boundary
    cfg = load_config(ROOT / "v2/config")
    rep = validate(cfg, __import__("v2.meta.config_loader", fromlist=["declared_streams"]).declared_streams(cfg), None, 0.0)
    m = boundary.build_model(cfg, rep, {}, [])
    prims = {p["id"]: p for p in boundary.boundary_primitives({"x": 14, "y": 66, "w": 1700, "h": 650}, m)}
    proto, body, life = prims["bubble.protocol"], prims["bubble.body"], prims["bubble.life"]
    # 最外画布标题在外层；三层由外到内严格包含
    assert prims["canvas.title"]["layer"] == "背景"
    assert proto["x"] < body["x"] < life["x"] and proto["y"] < body["y"] < life["y"]
    assert proto["x"] + proto["w"] > body["x"] + body["w"] > life["x"] + life["w"]
    assert proto["y"] + proto["h"] > body["y"] + body["h"] > life["y"] + life["h"]
    assert prims["bubble.protocol.title"]["text"].startswith("第一层")
    assert prims["bubble.body.title"]["text"].startswith("第二层")
    assert prims["bubble.life.title"]["text"].startswith("第三层")


def test_t2_five_layer_test_capability_report_has_real_cases_each_layer():
    import json
    d = json.loads((ROOT / "v2/evidence/test-layers/five-layer-capability.json").read_text(encoding="utf-8"))
    assert d["all_ok"] is True and set(d["levels"]) == {"L1", "L2", "L3", "L4", "L5"}
    for k, v in d["levels"].items():
        assert v["ok"] and v["total_test_functions"] >= 2, (k, v["total_test_functions"])
        assert all(f["exists"] and f["count"] > 0 for f in v["files"]), k
    assert set(d["levels"]["L1"]["name"] for _ in [0]) == {"黑盒"}
    assert d["levels"]["L5"]["name"] == "时间旅行"


def test_a3_ai_can_only_propose_definitions_and_cannot_bypass_validation_or_write_artifacts(tmp_path):
    import shutil
    from v2.workbench import Workbench
    from v2.pipeline import config_digest
    from v2.meta.config_loader import load_config
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "v2/config", cfg); shutil.copytree(ROOT / "v2/artifacts", art)
    before_art = sorted(p.name for p in art.glob("*.generated.py"))
    wb = Workbench(cfg, art)
    before = config_digest(load_config(cfg))
    # 合法提案只作为建议，未采纳不改任何文件
    prop = wb.ai_propose("sma")["proposal"]
    after_prop = config_digest(load_config(cfg))
    assert before == after_prop and sorted(p.name for p in art.glob("*.generated.py")) == before_art
    # 拒绝：不改配置/不写产物
    rj = wb.ai_decide("reject", prop, actor="ai", reason="test")
    assert rj["ok"] and rj["mutates_config"] is False and config_digest(load_config(cfg)) == before
    # 恶意采纳：缺 8 槽/非法形态/AI 试图写产物或越权改核心路径 → 校验拒绝，配置不变、零产物
    evil = {"body": {"id": "evil.ai", "fn": "sdk.evil", "behavior": {"kind": "rolling_indicator"}, "artifact_path": "v2/meta/meta_body.py"}, "streams": []}
    bad = wb.ai_decide("adopt", evil, actor="ai", reason="bypass attempt")
    assert bad.get("ok") is False and config_digest(load_config(cfg)) == before and sorted(p.name for p in art.glob("*.generated.py")) == before_art
    # ai_decide 实现只经 Definition API，不直接写产物/元/引擎
    src = (ROOT / "v2/workbench.py").read_text(encoding="utf-8")
    block = src.split("def ai_decide", 1)[1].split("def runtime_views", 1)[0]
    for forbidden in ("write_text", "open(", "v2/meta", "v2/engine", "artifacts_dir /", "factory("):
        assert forbidden not in block, forbidden


def test_r29_dashboard_zero_event_placeholder_sources_nonempty():
    from pathlib import Path
    art = (Path(__file__).resolve().parents[1] / "artifacts" / "dashboard_view.generated.py").read_text(encoding="utf-8")
    assert "pad_sources" in art
    for producer in ("factor_calc", "signal_pool", "materializer", "src.signal", "factor.perf", "delay_feedback", "exec.order"):
        assert producer in art, producer


def test_state_fields_declare_all_runtime_written_keys():
    from v2.meta.config_loader import load_config
    cfg = load_config(Path(__file__).resolve().parents[1] / "config")
    by_id = {b["id"]: b for b in cfg["bodies"]}
    signal_fields = set(by_id["src.signal"]["state"]["fields"])
    assert {"tick", "emitted", "skipped", "closed", "last_signal", "pending_feedback", "last_base"} <= signal_fields
    pool_fields = set(by_id["signal_pool"]["state"]["fields"])
    assert {"tick", "items", "candidates", "pending", "raise_queue", "stage_ct", "commands", "events",
            "settles", "skipped", "relayed", "children", "fresh_upto"} <= pool_fields
    assert {"cursor", "emitted", "skipped"} <= set(by_id["tick_source"]["state"]["fields"])
    assert {"配置库", "索引", "变更历史", "渲染状态", "管线状态", "证据", "运行",
            "快照", "最近事件", "异常", "被拦配置"} <= set(by_id["meta.self"]["state"]["fields"])
    assert {"frames", "last_digest", "runtime", "generated", "problems", "tests"} <= set(by_id["term.display"]["state"]["fields"])
