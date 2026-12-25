"""端口协议八类结构 linter（TXT-56 / E-PORT-08/12..17）。"""
from __future__ import annotations
from typing import Any

REGISTERED_FAMILIES = {"normal", "timer", "pool", "control", "observation", "cross_process"}

def lint_ports(config: dict[str, Any]) -> dict[str, Any]:
    problems: list[dict[str, str]] = []
    streams = {str(s.get("name")): s for s in (config.get("streams") or []) if isinstance(s, dict)}
    bodies = [b for b in (config.get("bodies") or []) if isinstance(b, dict)]
    def bad(code: str, where: str, detail: str) -> None:
        problems.append({"code": code, "where": where, "detail": detail})
    # 1 未注册端口族（支持配置真实字段与别名）
    for name, s in streams.items():
        fam = s.get("port_family") or s.get("portFamily") or s.get("family") or s.get("port_type") or s.get("portType")
        if fam is not None and str(fam).lower() not in REGISTERED_FAMILIES:
            bad("E-PORT-12", name, f"未注册端口族: {fam!r}")
    for b in bodies:
        for kind in ("subscribe", "produce"):
            for p in (b.get(kind) or []):
                if isinstance(p, dict):
                    fam = p.get("port_family") or p.get("portFamily") or p.get("family")
                    if fam is not None and str(fam).lower() not in REGISTERED_FAMILIES:
                        bad("E-PORT-12", f"{b.get('id')}:{p.get('stream')}", f"未注册端口族: {fam!r}")
    # 2 方向错用；8 双向端口（流契约 direction 与端点 direction 双向校验）
    for name, s in streams.items():
        sd = str(s.get("direction") or "").lower()
        if sd in ("both", "bidirectional", "inout"):
            bad("E-PORT-14", name, "双向端口必须拆成成对单向流")
    for b in bodies:
        bid = str(b.get("id") or "")
        for kind, expect in (("subscribe", "in"), ("produce", "out")):
            for p in (b.get(kind) or []):
                if not isinstance(p, dict): continue
                st = str(p.get("stream") or "")
                direction = str(p.get("direction") or (streams.get(st) or {}).get("direction") or "").lower()
                if direction in ("both", "bidirectional", "inout"):
                    bad("E-PORT-14", f"{bid}:{st}", "双向端口必须拆成成对单向流")
                elif direction:
                    # 流级 direction 是端口能力；body subscribe=in / produce=out 必须与能力一致
                    if direction in ("in", "out") and direction != expect:
                        bad("E-PORT-13", f"{bid}:{st}", f"{kind} 端口方向应为 {expect}，实际 {direction}")
                    elif p.get("direction") and str(p.get("direction")).lower() != expect:
                        bad("E-PORT-13", f"{bid}:{st}", f"{kind} 端口方向应为 {expect}，实际 {p.get('direction')}")
    # 3 sem 不匹配；6 Observation 改背压（兼容真实配置 payloadSemantics/topologyRole）
    producers: dict[str, set[str]] = {}
    for b in bodies:
        for p in (b.get("produce") or []):
            if isinstance(p, dict) and p.get("stream"):
                producers.setdefault(str(p["stream"]), set()).add(str(p.get("payload") or p.get("sem") or p.get("payloadSemantics") or ""))
    for b in bodies:
        bid = str(b.get("id") or "")
        for p in (b.get("subscribe") or []):
            if not isinstance(p, dict): continue
            st = str(p.get("stream") or "")
            stream_sem = str((streams.get(st) or {}).get("payloadSemantics") or (streams.get(st) or {}).get("payload_semantics") or "")
            want = str(p.get("expect_sem") or p.get("sem") or p.get("payload") or stream_sem or "")
            have = producers.get(st, set())
            if want and want != "event" and have and want not in have:
                bad("E-PORT-03", f"{bid}:{st}", f"载荷语义不匹配: 期望 {want}, 生产侧 {sorted(have)}")
            role = str(p.get("port_role") or p.get("portRole") or (streams.get(st) or {}).get("port_role") or (streams.get(st) or {}).get("portRole") or "").lower()
            topo = str((streams.get(st) or {}).get("topologyRole") or "").lower()
            if (role == "observation" or topo == "bypass_observer") and str(p.get("backpressure") or "") == "block":
                bad("E-PORT-16", f"{bid}:{st}", "Observation 端口不得改变主路径背压为 block")
    # 4 PoolWrite 单一入口；5 TimerIn 唯一定时器
    pool_streams = [name for name, s in streams.items() if str(s.get("port_role") or s.get("portRole") or "").lower() == "poolwrite"
                    or str(s.get("port_family") or s.get("portFamily") or s.get("family") or "").lower() == "pool"
                    or str(s.get("topologyRole") or "").lower() == "pool"]
    for st in pool_streams:
        writers = [f"{b.get('id')}:{p.get('stream')}" for b in bodies for p in (b.get("produce") or []) if isinstance(p, dict) and p.get("stream") == st]
        if len(writers) > 1:
            bad("E-PORT-08", st, f"PoolWrite 存在多个独立写入口: {writers}")
    timer_sources = [str(b.get("id")) for b in bodies if b.get("timer_sources") or [t for t in (b.get("timer") or []) if isinstance(t, dict) and (str(t.get("kind") or "").lower() in ("timer_source", "timersource") or t.get("timerSource"))]
                     or str(b.get("portRole") or b.get("port_role") or b.get("topologyRole") or "").lower() in ("timersource", "timer_source")
                     or bool(b.get("timerSource") or b.get("timer_source"))]
    for b in bodies:
        for p in (b.get("subscribe") or []):
            if isinstance(p, dict) and (str(p.get("port_role") or p.get("portRole") or (streams.get(str(p.get("stream"))) or {}).get("port_role") or (streams.get(str(p.get("stream"))) or {}).get("topologyRole") or "").lower() in ("timerin", "timer_in")):
                if len(timer_sources) != 1:
                    bad("E-PORT-15", f"{b.get('id')}:{p.get('stream')}", f"TimerIn 来源不是唯一定时器: {timer_sources}")
    # 7 CrossProcess 缺进程边界
    for b in bodies:
        for kind in ("subscribe", "produce"):
            for p in (b.get(kind) or []):
                if isinstance(p, dict):
                    st_obj = streams.get(str(p.get("stream"))) or {}
                    is_cross = (str(p.get("transport") or "") == "cross_process" or str(st_obj.get("port_family") or st_obj.get("portFamily") or "") == "cross_process"
                                or bool(p.get("crossProcess") or st_obj.get("crossProcess") or st_obj.get("cross_process")))
                    has_boundary = bool(p.get("process_boundary") or p.get("processBoundary") or b.get("process_boundary") or b.get("processBoundary")
                                        or st_obj.get("process_boundary") or st_obj.get("processBoundary") or config.get("process_boundary") or config.get("processBoundary"))
                    if is_cross and not has_boundary:
                        bad("E-PORT-17", f"{b.get('id')}:{p.get('stream')}", "跨进程端口缺少进程边界容器")
    return {"ok": not problems, "problems": problems, "codes": sorted({p["code"] for p in problems})}
