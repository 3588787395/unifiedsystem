"""端口协议八类结构 linter（TXT-56 / E-PORT-08/12..17）。"""
from __future__ import annotations
from typing import Any

REGISTERED_FAMILIES = {"normal", "timer", "pool", "control", "observation", "cross_process"}

def lint_ports(config: dict[str, Any]) -> dict[str, Any]:
    problems: list[dict[str, str]] = []
    streams = {str(s.get("name")): s for s in (config.get("streams") or []) if isinstance(s, dict)}
    bodies = [b for b in (config.get("bodies") or []) if isinstance(b, dict)]
    def ports(b: dict[str, Any], kind: str) -> list[dict[str, Any]]:
        raw = b.get(kind)
        if isinstance(raw, dict):
            raw = raw.get("streams") or raw.get("ports") or []
        return [p for p in (raw or []) if isinstance(p, dict)]
    def fam_of(obj: dict[str, Any]) -> Any:
        for key in ("port_family", "portFamily", "family", "port_type", "portType", "family_code", "familyCode"):
            if obj.get(key) is not None: return obj.get(key)
        return None
    def dir_of(obj: dict[str, Any]) -> str:
        for key in ("direction", "port_direction", "portDirection", "dir"):
            if obj.get(key): return str(obj.get(key)).lower()
        return ""
    def role_of(obj: dict[str, Any]) -> str:
        for key in ("port_role", "portRole", "role"):
            if obj.get(key): return str(obj.get(key)).lower()
        return ""
    def topo_of(obj: dict[str, Any]) -> str:
        for key in ("topologyRole", "topology_role", "topology"):
            if obj.get(key): return str(obj.get(key)).lower()
        return ""
    def bad(code: str, where: str, detail: str) -> None:
        problems.append({"code": code, "where": where, "detail": detail})
    # 1 未注册端口族（支持配置真实字段与别名）
    for name, s in streams.items():
        fam = fam_of(s)
        if fam is not None and str(fam).lower() not in REGISTERED_FAMILIES:
            bad("E-PORT-12", name, f"未注册端口族: {fam!r}")
    for b in bodies:
        for kind in ("subscribe", "produce"):
            for p in ports(b, kind):
                fam = fam_of(p)
                if fam is None and fam_of(b) is not None:
                    fam = fam_of(b)
                if fam is not None and str(fam).lower() not in REGISTERED_FAMILIES:
                        bad("E-PORT-12", f"{b.get('id')}:{p.get('stream')}", f"未注册端口族: {fam!r}")
    # 2 方向错用；8 双向端口（流契约 direction 与端点 direction 双向校验）
    for name, s in streams.items():
        sd = dir_of(s)
        if sd in ("both", "bidirectional", "inout"):
            bad("E-PORT-14", name, "双向端口必须拆成成对单向流")
    for b in bodies:
        bid = str(b.get("id") or "")
        for kind, expect in (("subscribe", "in"), ("produce", "out")):
            for p in ports(b, kind):
                st = str(p.get("stream") or "")
                direction = dir_of(p) or dir_of(streams.get(st) or {})
                if direction in ("both", "bidirectional", "inout"):
                    bad("E-PORT-14", f"{bid}:{st}", "双向端口必须拆成成对单向流")
                elif direction:
                    # 流级 direction 是端口能力；body subscribe=in / produce=out 必须与能力一致
                    if direction in ("in", "out") and direction != expect:
                        bad("E-PORT-13", f"{bid}:{st}", f"{kind} 端口方向应为 {expect}，实际 {direction}")
                    elif dir_of(p) and dir_of(p) != expect:
                        bad("E-PORT-13", f"{bid}:{st}", f"{kind} 端口方向应为 {expect}，实际 {dir_of(p)}")
    # 3 sem 不匹配；6 Observation 改背压（兼容真实配置 payloadSemantics/topologyRole）
    producers: dict[str, set[str]] = {}
    for b in bodies:
        for p in ports(b, "produce"):
            if p.get("stream"):
                producers.setdefault(str(p["stream"]), set()).add(str(p.get("payload") or p.get("sem") or p.get("payloadSemantics") or p.get("semantic") or ""))
    for b in bodies:
        bid = str(b.get("id") or "")
        for p in ports(b, "subscribe"):
            st = str(p.get("stream") or "")
            stream_sem = str((streams.get(st) or {}).get("payloadSemantics") or (streams.get(st) or {}).get("payload_semantics") or "")
            want = str(p.get("expect_sem") or p.get("sem") or p.get("payload") or stream_sem or "")
            have = producers.get(st, set())
            if want and want != "event" and have and want not in have:
                bad("E-PORT-03", f"{bid}:{st}", f"载荷语义不匹配: 期望 {want}, 生产侧 {sorted(have)}")
            role = role_of(p) or role_of(streams.get(st) or {})
            topo = topo_of(streams.get(st) or {})
            if (role == "observation" or topo == "bypass_observer") and str(p.get("backpressure") or "") == "block":
                bad("E-PORT-16", f"{bid}:{st}", "Observation 端口不得改变主路径背压为 block")
    # 4 PoolWrite 单一入口；5 TimerIn 唯一定时器
    pool_streams = [name for name, s in streams.items() if role_of(s) == "poolwrite"
                    or str(fam_of(s) or "").lower() == "pool"
                    or topo_of(s) == "pool"]
    for st in pool_streams:
        writers = [f"{b.get('id')}:{p.get('stream')}" for b in bodies for p in ports(b, "produce") if p.get("stream") == st]
        if len(writers) > 1:
            bad("E-PORT-08", st, f"PoolWrite 存在多个独立写入口: {writers}")
    timer_sources = [str(b.get("id")) for b in bodies if b.get("timer_sources") or [t for t in (b.get("timer") or []) if isinstance(t, dict) and (str(t.get("kind") or "").lower() in ("timer_source", "timersource") or t.get("timerSource"))]
                     or role_of(b) in ("timersource", "timer_source") or topo_of(b) in ("timersource", "timer_source")
                     or bool(b.get("timerSource") or b.get("timer_source") or b.get("timer_sources"))]
    for b in bodies:
        for p in ports(b, "subscribe"):
            st_obj = streams.get(str(p.get("stream"))) or {}
            if (role_of(p) or role_of(st_obj) or topo_of(p) or topo_of(st_obj)) in ("timerin", "timer_in"):
                if len(timer_sources) != 1:
                    bad("E-PORT-15", f"{b.get('id')}:{p.get('stream')}", f"TimerIn 来源不是唯一定时器: {timer_sources}")
    # 7 CrossProcess 缺进程边界
    for b in bodies:
        for kind in ("subscribe", "produce"):
            for p in ports(b, kind):
                    st_obj = streams.get(str(p.get("stream"))) or {}
                    is_cross = (str(p.get("transport") or b.get("transport") or "") == "cross_process" or str(fam_of(p) or fam_of(st_obj) or fam_of(b) or "") == "cross_process"
                                or bool(p.get("crossProcess") or p.get("cross_process") or st_obj.get("crossProcess") or st_obj.get("cross_process") or b.get("crossProcess") or b.get("cross_process")))
                    has_boundary = bool(p.get("process_boundary") or p.get("processBoundary") or b.get("process_boundary") or b.get("processBoundary")
                                        or st_obj.get("process_boundary") or st_obj.get("processBoundary") or config.get("process_boundary") or config.get("processBoundary"))
                    if is_cross and not has_boundary:
                        bad("E-PORT-17", f"{b.get('id')}:{p.get('stream')}", "跨进程端口缺少进程边界容器")
    return {"ok": not problems, "problems": problems, "codes": sorted({p["code"] for p in problems})}
