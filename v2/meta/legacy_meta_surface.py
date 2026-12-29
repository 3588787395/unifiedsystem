"""旧 MetaBody 兼容表面（遗留）：承接旧 seal/ui 渲染与业务生成兼容行为。

新常数内核元统一体见 program_meta.py；本文件不进入新架构验收。

    画布 = 这个统一体的 ui 字段（v24.0 §1）
    渲染 = 这个统一体 fn 的第 2 步（v24.0 §2）
    fn 三件事：1 处理配置变更 → 2 解释配置产渲染帧 → 3 按配置生成统一体
"""
from __future__ import annotations

from typing import Any
import json

from ..core.hash import canonical, digest, sha256_bytes
from ..core.protocol import EVENT_KIND_PROBLEM, EVENT_KIND_TIMER, form_label, form_number, form_table
from ..seal.body_form import derive
from ..seal.formation import validate; from ..seal.properties import bonds_of, properties_of, all_properties, unstable_bodies
from . import canvas as cv
from .assemble import assemble, flatten
from ..ui import canvas_design as design
from ..ui import meta_overlay as overlay
from ..ui import boundary
from ..ui import runtime_visual as runtime_viz
from ..ui.protocol_visual import build_protocol_visual

CONFIG_EVENT = "ConfigChange"
FRAME_STREAM = "meta.render.frames"
GENERATED_STREAM = "meta.bodies.generated"
PROBLEM_STREAM = "meta.problems"
ARTIFACT_KEYS = ("id", "role", "version", "contract", "state", "subscribe", "produce", "timer", "ui", "selftest")

META_UI: dict[str, Any] = {"画布": cv.CANVAS, "卡片": {"title": True, "role": True, "in_port": True, "out_port": True, "state": True, "fn": True, "timer": True, "test_dot": True}, "连线": {"贝塞尔曲线": True, "粒子": True}}


class LegacyMetaSurface:
    """meta.self：生成器 + 画布。

    身份   : meta.self
    契约   : fn(state, events) -> (state, events)
    状态   : 配置库 / 索引 / 变更历史 / 渲染状态 / 管线状态 / 证据
    订阅   : 配置变更事件、运行时采样事件
    产出   : 渲染帧事件、生成完成事件、问题事件、测试结果事件（事件字面量由协议表提供）
    定时   : autovalidate 2s / autosave 30s
    子体   : []
    ui     : 无穷画布
    """

    id = "meta.self"
    role = "生成角色"
    version = "1.0.0"

    def __init__(self, resolver: Any, declared_streams: set[str]) -> None:
        self.resolver = resolver
        self.declared_streams = declared_streams
        self.canvas = cv.Canvas()
        # 静态配置投影（只读）：来自 spawn() 装配时的同一份配置。
        # 与 state["配置库"] 分开——后者是**运行期事件**驱动的，没收到配置变更事件就必须是空的，
        # 否则「画布画出了从来没被配置过的东西」，证据链断在元统一体自己的 state 里。
        self.projection: dict[str, Any] = {}
        self._runtime_ts: float = 0.0
        self.state: dict[str, Any] = {"配置库": {}, "索引": {}, "变更历史": [], "渲染状态": {}, "管线状态": {}, "证据": {}, "运行": {}, "快照": {}, "最近事件": {}, "异常": {}, "被拦配置": [], "性质": {}, "键合": {}}

    # ============================================================ fn（三件事）
    def fn(self, body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        out: list[dict[str, Any]] = []
        kind = event.get("kind")
        if kind == CONFIG_EVENT:
            config = event.get("payload", {})
            report = self._apply_config(config, event)
            generated = {"generated": [], "problems": []}
            if report.get("ok"):
                generated = self._generated()
            from ..engine.envelope import FrozenDict
            out.append({"stream": FRAME_STREAM, "kind": "RenderFrame", "payload": FrozenDict(self._frame())})
            if report.get("ok"):
                out.append({"stream": GENERATED_STREAM, "kind": "BodiesGenerated", "payload": FrozenDict(generated)})
            problems = list(report.get("problems") or [])
            for item in generated.get("problems") or []:
                problems.append({"rule": "ASSEMBLE", "where": str(item.get("id") or ""), "detail": str(item.get("detail") or "")})
            if problems:
                rules = list(report.get("rules") or [])
                for p in problems:
                    if p.get("rule") and p["rule"] not in rules:
                        rules.append(p["rule"])
                out.append({"stream": PROBLEM_STREAM, "kind": EVENT_KIND_PROBLEM, "payload": {"ok": False, "rules": rules, "problems": problems, "config_digest": digest(config)}})
        elif kind == "ControlEvent":
            from ..engine.envelope import FrozenDict
            runtime_viz.consume_control_event(self.state, event); out.append({"stream": FRAME_STREAM, "kind": "RenderFrame", "payload": FrozenDict(self._frame())})
        elif kind == "RuntimeSample":
            # v18.0 V3/V4/V11/V14/V19：真实运行期样本到达时，in/out 计数、state 填充、定时倒计时与异常必须同步重绘
            self.state["运行"] = runtime_viz.merge_runtime_sample(self.state, event.get("payload", {}))
            try:
                self._runtime_ts = float(event.get("ts") or 0.0)
            except Exception:
                self._runtime_ts = 0.0
            frame = self._frame()
            if frame.get("ops"):
                from ..engine.envelope import FrozenDict
                out.append({"stream": FRAME_STREAM, "kind": "RenderFrame", "payload": FrozenDict(frame)})
        elif kind == "EvidenceUpdate":
            self.state["证据"].update(event.get("payload", {}).get("bodies", {}))
            from ..engine.envelope import FrozenDict
            out.append({"stream": FRAME_STREAM, "kind": "RenderFrame", "payload": FrozenDict(self._frame())})
        elif kind == "BodyObservation":
            # 统一体观测样本（快照摘要 / 最近事件 / 异常），供 V10 详情面板
            payload = event.get("payload", {})
            bid = payload.get("body_id", "")
            if payload.get("snapshot") is not None:
                self.state["快照"][bid] = payload["snapshot"]
            if payload.get("events"):
                ring = self.state["最近事件"].setdefault(bid, [])
                ring.extend(payload["events"])
                del ring[:-8]
            if payload.get("anomaly"):
                self.state["异常"][bid] = payload["anomaly"]
            elif bid in self.state["异常"]:
                self.state["异常"].pop(bid, None)
        elif kind == EVENT_KIND_TIMER:
            runtime_viz.on_timer_event(self.state, event)
        return self.state, out
    # ---------------------------------------------- 1. 处理配置变更
    def _apply_config(self, config: dict[str, Any], event: dict[str, Any]) -> dict[str, Any]:
        from ..seal.body_form import check_derivation
        report = validate(config, declared := set(self.declared_streams) | {x.get("name") for x in (config.get("streams") or []) if x.get("name")}, None, 0.0)
        bonds_obj = bonds_of(config)
        problems = list(report.get("problems") or []); problems += [{"rule": "V25", "where": x["id"], "detail": "稳定性=false 禁止存在: " + ";".join(x["reasons"])} for x in unstable_bodies(config)]; problems += [{"rule": str(x.get("rule") or "V20"), "where": str(x.get("where") or "键合"), "detail": "键合违规禁止存在: " + str(x.get("detail") or "")} for x in (bonds_obj.get("violations") or [])]
        derive_cache: dict[int, Any] = {}
        for body in config.get("bodies", []) or []:
            if not isinstance(body, dict):
                continue
            bid = str(body.get("id") or "<anon>")
            try:
                derived = derive(body); derive_cache[id(body)] = derived
                errs = check_derivation(body, derived)
            except Exception as exc:
                errs = [f"色身派生异常: {exc}"]
            for err in errs:
                problems.append({"rule": "R7", "where": bid, "detail": str(err)})
        if problems:
            rules = sorted({p.get("rule", "R7") for p in problems}, key=lambda r: int(str(r)[1:]) if str(r)[1:].isdigit() else 99)
            report = {"ok": False, "rules": rules, "problems": problems, "forms": report.get("forms") or {}}
        self.state["变更历史"].append({"seq": event.get("seq"), "ts": event.get("ts"), "digest": digest(config), "accepted": bool(report.get("ok"))})
        self.state["管线状态"]["formation"] = report
        self.state["管线状态"]["valid"] = bool(report.get("ok"))
        # 闸门面板反映最近一次被评估的配置（含被拒候选），可运行配置库仍只在通过时更新
        self.state["管线状态"]["checked_config"] = config
        if not report.get("ok"):
            where = str((problems[0] if problems else {}).get("where") or "")
            bid = where if where and where not in ("<global>", "bodies") else str(((config.get("bodies") or [{}])[0]).get("id") or "未命名")
            rec = {"id": bid, "gate": "协议/色身", "reason": "; ".join(f"{p.get('rule')} {p.get('detail')}" for p in problems)[:200], "ts": event.get("ts"), "digest": digest(config)}
            self.state.setdefault("被拦配置", []).append(rec)
            return report
        self.state["配置库"], self.declared_streams = config, declared
        self._derived_config = config
        self._derived_cache = derive_cache
        self.state["索引"] = {u.get("id"): {"form": f"F{form_number(u):02d}", "category": u.get("category")} for u in config.get("bodies", [])}
        # v25.0 §4.2：性质推导器是元统一体 fn 的一部分，配置可用后由 fn 真实产出性质集合与键合
        self.state["性质"] = all_properties(config); self.state["键合"] = bonds_obj
        return report

    # ---------------------------------------------- 2. 解释配置 → 渲染帧
    def _frame(self) -> dict[str, Any]:
        return self.canvas.frame(self._primitives())

    def _primitives(self) -> list[dict[str, Any]]:
        # 配置来源：运行期收到配置变更事件就用事件里的那份，否则用装配时下发的静态投影。
        # 两者都是「外面给的配置」，不是元统一体自己编的。
        config = self.state["配置库"] or self.projection or {}
        bodies = config.get("bodies") or []
        tests = self.state.get("证据", {})
        runtime_full = self.state.get("运行", {}) if isinstance(self.state.get("运行"), dict) else {}
        runtime = runtime_full.get("counters", {})
        runtime_states = runtime_full.get("states") or {}
        timer_running = ((runtime_full.get("timer") or {}).get("running") or []) if isinstance(runtime_full.get("timer"), dict) else []
        positions: dict[str, tuple[float, float]] = design.layout_positions(bodies)
        report = self.state.get("管线状态", {}).get("formation") or validate(config, self.declared_streams, None, 0.0)
        cycle_nodes, _back = design.graph_cycles(bodies)
        break_nodes = design.breakpoint_nodes(bodies, cycle_nodes)
        streams_by_name = {str(s.get("name")): s for s in (config.get("streams") or []) if isinstance(s, dict) and s.get("name")}
        prims: list[dict[str, Any]] = []
        for index, body in enumerate(bodies):
            bid = body.get("id", f"<{index}>")
            if getattr(self, "_derived_config", None) is config and id(body) in getattr(self, "_derived_cache", {}):
                ui_state = self._derived_cache[id(body)]
            else:
                ui_state = derive(body)
            evidence = tests.get(bid, {})
            counters = runtime.get(bid, {})
            six = evidence.get("six") or {}
            green = bool(six) and all(six.values())
            verified = bool(six)
            anomaly = (self.state.get("异常") or {}).get(bid)
            red_reason = ""
            if not verified:
                red_reason = "未验证（尚无六件事证据）"
            elif not green:
                failed = [k for k, ok in six.items() if not ok]
                red_reason = "六件事未过: " + ",".join(sorted(failed))
            # 实时 state 摘要 + 定时倒计时由 UI 派生（v18.0 V4/V11）
            status_rt = overlay.runtime_status(body, bid, runtime_states, timer_running, self._runtime_ts)
            status = {
                "green": green,
                "verified": verified,
                # U4（v17.0 U4 / v18.0 V7）：运行时无数据 → **标红**，不是灰。
                # 灰只保留给「ui 元素有但功能字段没配」（v17.0 §6.2 U3），那是另一场景。
                # 旧写法 `bool(red_reason) and verified` 让无证据时红色分支永远进不去。
                "red": bool(red_reason),
                # U12：警告（黄框）只在没有错误时显示；错误压过警告（v17.0 §4.3 两个严重度）
                "warn": bool(anomaly) and anomaly.get("severity") != "错误" and not red_reason,
                "red_reason": red_reason or "六件事未全过",
                "test_ok": bool(evidence.get("test_ok")),
                "in": counters.get("in", 0),
                "out": counters.get("out", 0),
                # 六件事逐项结果（UI 强制可视化：每卡六格，人不必读命令行）
                "six": dict(six),
                # v17.0 §4.3 异常（带严重度），由运行时判据算出，画布只画
                "anomaly": anomaly,
                "breakpoint": bid in break_nodes,
                **status_rt,
            }
            prims.extend(cv.card_primitives(body, ui_state, positions[bid], status, stream_meta=streams_by_name))
        # 引擎主循环 / TimerHeap / 卡片定时器环（真实 RuntimeSample 字段；缺样本时显示等待态）
        prims.extend(runtime_viz.panels(runtime_full, bodies, positions, self._runtime_ts))

        # 进度 = 绿色统一体数 / 总数（U3，v18.0 §7.3 / V19「系统计算」）
        # 人看这一行就知道整体完成度；数字由元统一体从证据算出，不是终端猜的。
        total = len(bodies)
        done = sum(1 for b in bodies if overlay.is_green(tests.get(b.get("id", ""), {})))
        prims.append(
            cv.primitive(
                "progress.board",
                "浮层",
                "文字",
                30.0,
                20.0,
                text=f"进度  {done} / {total} 绿卡   （绿=六件事全过，红=未过或无数据）",
                size=14,
                color="#2ecc71" if total and done == total else "#e0b341",
                weight="bold",
            )
        )
        prims.append(cv.primitive("progress.bar", "浮层", "进度条", 30.0, 46.0, w=280.0, h=7.0, value=(done / total) if total else 0.0, color="#2ecc71"))
        produced_by: dict[str, str] = {}
        for body in bodies:
            for item in body.get("produce") or []:
                produced_by.setdefault(item.get("stream", ""), body.get("id", ""))
        # 判据 3「流断开」的流：上游有输出、下游却没收到的那些（连线标红，v17.0 §4.3）
        broken = {
            stream
            for anomaly in (self.state.get("异常") or {}).values()
            if anomaly.get("rules", {}).get("R3-流断开")
            for stream in anomaly.get("streams") or []
        }
        edges: list[dict[str, Any]] = []
        bodies_by_id = {str(b.get("id", "")): b for b in bodies}
        for body in bodies:
            dst = str(body.get("id", ""))
            for item in body.get("subscribe") or []:
                stream = item.get("stream", "")
                src = produced_by.get(stream)
                if src and dst in positions and src in positions:
                    contract = streams_by_name.get(str(stream)) or {}
                    particles = self.state["运行"].get("counters", {}).get(src, {}).get("out", 0)
                    edges.append(overlay.edge_row(src, dst, stream, item, contract, bodies_by_id.get(dst), particles))
        subscribed = {it.get("stream", "") for b in bodies for it in (b.get("subscribe") or [])}
        orphans = [s for s in sorted(broken) if s not in subscribed and produced_by.get(s)]
        links = design.route_edges(edges, bodies, positions, orphans, show_labels=False, stream_meta=streams_by_name)
        bounds = runtime_viz.bounds(positions, prims, cv.CARD_W, cv.CARD_H)
        gate_cfg = self.state.get("管线状态", {}).get("checked_config") or config
        prims.extend(cv.gate_panel_primitives(_gate_rows(gate_cfg, self.declared_streams, report if gate_cfg is config else None)))
        derived_cache = self._derived_cache if getattr(self, "_derived_config", None) is config else None
        model = boundary.build_model(config, report, tests, list(self.state.get("被拦配置") or []), derived_cache=derived_cache)
        return boundary.boundary_primitives(bounds, model) + links + prims

    # ---------------------------------------------- 3. 生成统一体
    def artifact_payload(self, body: dict[str, Any], definition: dict[str, Any]) -> dict[str, Any]:
        return {"definition": {k: definition.get(k) for k in ARTIFACT_KEYS}, "children": [c.get("id") for c in definition.get("children") or []], "source": body.get("source", "")}

    def _code_source(self, body: dict[str, Any], definition: dict[str, Any]) -> tuple[str, str]:
        # 旧业务 Python 生成器已删除；兼容门面只返回声明式 JSON 描述，不生成可执行 Python。
        text = canonical(self.artifact_payload(body, definition)).decode("utf-8")
        return text, sha256_bytes(text.encode("utf-8"))

    def _artifact_source(self, body: dict[str, Any], definition: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
        payload = self.artifact_payload(body, definition)
        source = "\n".join([
            "// GENERATED - DO NOT EDIT",
            f"// body: {definition.get('id')}@{definition.get('version')}",
            f"// source: {body.get('source', '')}",
            f"// generator: {self.id} v{self.version}",
            "",
            canonical(payload).decode("utf-8"),
            "",
        ])
        return source, sha256_bytes(source.encode("utf-8")), payload

    def render_artifact(self, body: dict[str, Any], definition: dict[str, Any]) -> dict[str, str]:
        source, body_hash, payload = self._artifact_source(body, definition)
        code, code_hash = self._code_source(body, definition)
        return {"source": source, "hash": body_hash, "content": source + f"hash: sha256:{body_hash}\n", "code": code, "code_hash": code_hash}

    def emit_artifacts(self, config: dict[str, Any], definitions: dict[str, dict[str, Any]] | None = None) -> dict[str, dict[str, str]]:
        out: dict[str, dict[str, str]] = {}
        for body in config.get("bodies", []):
            bid = body.get("id", "")
            definition = (definitions or {}).get(bid) or assemble(body, self.resolver)
            out[bid] = {"id": bid, "version": definition.get("version", "1.0.0"), **self.render_artifact(body, definition)}
        return out

    def _generated(self) -> dict[str, Any]:
        definitions = []; problems = []; artifacts: dict[str, Any] = {}
        config = self.state["配置库"] or self.projection or {}
        for body in config.get("bodies", []):
            try:
                definition = assemble(body, self.resolver)
                source, body_hash, payload = self._artifact_source(body, definition)
                artifacts[definition["id"]] = {"id": definition["id"], "version": definition["version"], "hash": body_hash, "artifact": source}
                definitions.append({"id": definition["id"], "version": definition["version"], "flat": len(flatten(definition)), **payload, "hash": body_hash, "artifact": source})
            except Exception as exc:  # 装配失败即问题事件，不静默
                problems.append({"id": body.get("id"), "detail": str(exc)})
        self.state["管线状态"].update({"generated": definitions, "problems": problems, "artifacts": artifacts})
        return {"generated": definitions, "problems": problems, "artifacts": artifacts}

    def push_frame(self) -> dict[str, Any]:
        """把一次渲染帧推入总线（配置变更后由调用方触发，同一事件驱动两条路）。"""
        return self._frame()

    # ---------------------------------------------------------------- 界面查询（只读派生）
    def detail_for(self, body_id: str) -> dict[str, Any]:
        """卡片详情：六件事逐项 + 形态号 + 产物哈希 + 未过原因。

        纯派生（读 state 里的配置/证据/运行），不做新计算——终端只画。
        """
        cfg_t = self.state["配置库"] or self.projection or {}
        rt_detail = overlay.runtime_detail(body_id, self.state.get("运行") or {}, cfg_t.get("bodies") or [], self._runtime_ts)
        if rt_detail is not None:
            return rt_detail
        body = next((b for b in (self.state["配置库"] or {}).get("bodies", []) if b.get("id") == body_id), None)
        evidence = (self.state.get("证据") or {}).get(body_id) or {}
        counters = (self.state.get("运行") or {}).get("counters", {}).get(body_id, {})
        lines: list[dict[str, str]] = []
        if body is None:
            return {"kind": "Detail", "id": body_id, "lines": [{"k": "错误", "v": "配置中无此统一体", "cls": "bad"}]}
        lines.append({"k": "形态", "v": f"F{form_number(body):02d} {form_label(form_number(body))}"}); lines.append({"k": "角色", "v": str(body.get("role") or "—")})
        lines.append({"k": "fn", "v": str(body.get("fn") or "—")}); lines.append({"k": "in / out", "v": f"{counters.get('in', 0)} / {counters.get('out', 0)}"})
        cfg_now = self.state["配置库"] or self.projection or {}
        contracts_now = {str(c.get("name")): c for c in (cfg_now.get("streams") or []) if isinstance(c, dict)}
        lines.extend(overlay.port_detail_lines(body, contracts_now))
        six = evidence.get("six") or {}
        for name, label in cv.SIX_LABELS:
            passed = six.get(name)
            lines.append({"k": label, "v": "✓ 通过" if passed is True else ("✗ 未过" if passed is False else "未验证"), "cls": "ok" if passed is True else ("bad" if passed is False else "")})
        detail = evidence.get("detail") or {}
        for key, label in (("artifact", "产物"), ("hash", "产物哈希"), ("streams_delivered", "已投递流"), ("deletion_orphans", "删除影响")):
            if detail.get(key):
                val = str(detail[key])[:24] + "…" if key == "hash" else (", ".join(detail[key]) if key == "streams_delivered" else ("; ".join(detail[key]) if key == "deletion_orphans" else str(detail[key])))
                lines.append({"k": label, "v": val, **({"cls": "bad"} if key == "deletion_orphans" else {})})

        # U2（v18.0 §6.2 V10「点开卡片」六项）：补齐 state / 事件 / 异常 / 测试 / 配置来源
        lines.append({"k": "— 配置来源 —", "v": str(body.get("source") or "—")}); state_obj = body.get("state")
        if state_obj: lines.append({"k": "state schema", "v": f"{state_obj.get('schema')} v{state_obj.get('version')}"})
        lines.extend(overlay.live_state_line(self.state.get("运行") or {}, body_id))
        ports_n = len(body.get("subscribe") or []) + len(body.get("produce") or [])
        green_n = bool(six) and all(six.values())
        lines.append({"k": "性质", "v": f"化合价(端口)={ports_n} · 稳定性={'绿(全过)' if green_n else '需关注'} · 反应性={counters.get('out', 0)} 次产出"})
        live = (self.state.get("快照") or {}).get(body_id)
        lines.append({"k": "state 快照", "v": (live if live else "未初始化（无快照）"), "cls": "" if live else "bad"})
        recent = (self.state.get("最近事件") or {}).get(body_id) or []
        lines.append({"k": "最近事件", "v": f"{len(recent)} 条" + (f"：{' | '.join(recent[-3:])}" if recent else "")})
        lines.extend(overlay.anomaly_detail_lines((self.state.get("异常") or {}).get(body_id)))
        test_detail = evidence.get("detail", {}).get("tests")
        lines.append({"k": "测试详情", "v": str(test_detail) if test_detail else ("通过" if evidence.get("test_ok") else "未记录"), "cls": "ok" if evidence.get("test_ok") else "bad"})
        lines.append({"k": "— 连线 —", "v": ", ".join(overlay.refs(body.get("subscribe"))) or "—（无输入）"})
        lines.append({"k": "— 异常红框 —", "v": str(evidence.get("detail", {}).get("red_reason") or "无" ), "cls": "bad" if evidence.get("detail", {}).get("red_reason") else ""})
        return {"kind": "Detail", "id": body_id, "lines": lines}

    def boundary_state(self) -> dict[str, Any]:
        """结界空间状态（协议汽泡/色身/生活环境 + 被拦配置），供界面与验收直接读取。"""
        config = self.state["配置库"] or self.projection or {}
        report = validate(config, self.declared_streams, None, 0.0)
        return boundary.build_model(config, report, self.state.get("证据") or {}, list(self.state.get("被拦配置") or []))

    def protocol_table(self) -> dict[str, Any]:
        """协议可视化数据：R1–R16、32 形态、清晰端口、正交连线与断点映射。"""
        from ..core.protocol import RULES

        rules = [{"id": r["id"], "name": r["name"]} for r in RULES]
        forms = [{"form": row["form"], "name": row["name"], "legal": row["legal"]} for row in form_table()]
        config = self.state["配置库"] or self.projection or {}
        broken = {s for a in (self.state.get("异常") or {}).values() if a.get("rules", {}).get("R3-流断开") for s in (a.get("streams") or [])}
        visual = build_protocol_visual(config, rules, forms, self.state.get("证据") or {}, (self.state.get("运行") or {}).get("counters", {}), broken)
        visual["boundary"] = self.boundary_state()
        return {"kind": "ProtocolTable", "table": {"rules": rules, "forms": forms, "visual": visual}}


def _gate_rows(config: dict[str, Any], declared: set[str], report: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """同步闸门/协议行：对配置跑 formation.validate（可复用当前配置已算报告），逐体取形态号与过/不过。"""
    report = report if report is not None else validate(config, declared, None, 0.0)
    failed = {p.get("where") for p in report["problems"]}
    return [{"id": b.get("id", ""), "form": f"F{form_number(b):02d}", "pass": b.get("id", "") not in failed, "modules": overlay.modules_on(b)} for b in config.get("bodies") or []]
