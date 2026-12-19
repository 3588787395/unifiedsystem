"""结界空间 · 协议汽泡/色身/生活环境 的真实派生与画布图元（纯函数）。

v25.0 / spec §6.4：最外无穷画布 → 协议汽泡（R1–R16/32 形态，符合协议才能进入）
→ 色身（ui 派生，无色身被拦）→ 生活环境（T1–T7 六件事证据）。
被阵法/色身拦下的配置放在协议汽泡外以红色显示；所有数字来自真实校验与证据。
"""
from __future__ import annotations
from typing import Any
from ..core.protocol import RULES, form_table, form_number
from ..seal.body_form import check_derivation, derive
from . import canvas_design as design


def build_model(config: dict[str, Any], report: dict[str, Any], evidence: dict[str, Any] | None = None,
                rejected: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """从真实配置/阵法报告/色身派生/测试证据构建结界三层模型。"""
    bodies = list(config.get("bodies") or [])
    evidence = evidence or {}
    failed_rules = set(report.get("rules") or [])
    problems: dict[str, list[dict[str, str]]] = {}
    for p in report.get("problems") or []:
        problems.setdefault(str(p.get("rule")), []).append(p)
    rules = []
    for r in RULES:
        rid = r["id"]
        rules.append({"id": rid, "name": r["name"], "ok": rid not in failed_rules,
                      "violations": len(problems.get(rid, [])), "where": [p.get("where", "") for p in problems.get(rid, [])][:4]})
    used_forms: dict[str, int] = {}
    visible, blocked_body = [], []
    legal_nums = {f["form"] for f in form_table() if f.get("legal")}
    for b in bodies:
        bid = str(b.get("id") or "<anon>")
        derived = derive(b)
        derr = check_derivation(b, derived)
        fno = f"F{form_number(b):02d}"
        used_forms[fno] = used_forms.get(fno, 0) + 1
        if derr or fno not in legal_nums:
            reason = "; ".join(str(x) for x in derr)[:120] or f"非法形态 {fno}（无能力/无色身，协议 R13/R7）"
            blocked_body.append({"id": bid, "gate": "色身", "reason": reason})
        else:
            visible.append(bid)
    legal = [f for f in form_table() if f.get("legal")]
    illegal_used = [f for f in used_forms if f in ("F00", "F16")]
    green = [b for b in bodies if (evidence.get(str(b.get("id"))) or {}).get("six") and all((evidence.get(str(b.get("id"))) or {}).get("six", {}).values())]
    verified = [b for b in bodies if (evidence.get(str(b.get("id"))) or {}).get("six")]
    # 汽泡外被拦项：最新一次校验失败记录优先（红框），随后是当前配置中仍违反协议的统一体
    outside, seen = [], set()
    for item in reversed(list(rejected or [])):
        key = str(item.get("id") or "?")
        if key in seen:
            continue
        seen.add(key); outside.append(item)
        if len(outside) >= 4:
            break
    grouped: dict[str, dict[str, Any]] = {}
    for p in report.get("problems") or []:
        wid = str(p.get("where") or "<global>")
        slot = grouped.setdefault(wid, {"id": wid, "gate": "协议", "rules": [], "reason": ""})
        if p.get("rule") not in slot["rules"]:
            slot["rules"].append(p.get("rule"))
        slot["reason"] = (slot["reason"] + "; " if slot["reason"] else "") + str(p.get("detail") or "")
    for slot in grouped.values():
        if slot["id"] in seen:
            continue
        seen.add(slot["id"])
        outside.append({"id": slot["id"], "gate": "协议", "reason": f"{','.join(slot['rules'])} {slot['reason']}"[:130], "rules": slot["rules"]})
        if len(outside) >= 10:
            break
    outside = outside[:10]
    return {
        "ok": not failed_rules and not blocked_body,
        "canvas": {"label": "无穷画布（元统一体 ui）", "coordinate": "world", "bodies": len(bodies)},
        "protocol": {"label": "协议汽泡（R1–R16 · 32 形态）", "ok": not failed_rules, "failed_rules": sorted(failed_rules, key=lambda x: int(str(x)[1:]) if str(x)[1:].isdigit() else 99),
                     "passed": len(rules) - len(failed_rules), "total": len(rules), "rules": rules,
                     "forms": {"legal_total": len(legal), "used": used_forms, "illegal_used": illegal_used},
                     "inside": len(bodies), "blocked": len(outside), "outside": outside},
        "body": {"label": "色身（ui 派生）", "visible": visible, "blocked": blocked_body, "count": len(visible)},
        "life": {"label": "生活环境（T1–T7 六件事）", "green": [str(b.get("id")) for b in green], "verified": [str(b.get("id")) for b in verified],
                 "green_count": len(green), "total": len(bodies), "complete": bool(bodies) and len(green) == len(bodies)},
    }


def _p(pid: str, layer: str, shape: str, x: float, y: float, **kw: Any) -> dict[str, Any]:
    d = {"id": pid, "layer": layer, "shape": shape, "x": x, "y": y}
    d.update(kw)
    return d


def boundary_primitives(bounds: dict[str, float], model: dict[str, Any]) -> list[dict[str, Any]]:
    """画三层结界 + 协议 R1–R16/32 形态面板 + 汽泡外被拦配置（红）。"""
    bx, by, bw, bh = bounds["x"], bounds["y"], bounds["w"], bounds["h"]
    # 给顶部协议规则条和左侧被拦配置留出真实空间，随配置/拓扑/拒绝项动态变化
    px, py = bx - 54.0, by - 156.0
    pw = max(bw + 150.0, 900.0)
    ph = max(bh + 220.0, 720.0)
    body_x, body_y, body_w, body_h = px + 28.0, py + 166.0, pw - 56.0, ph - 192.0
    life_x, life_y, life_w, life_h = body_x + 24.0, body_y + 26.0, body_w - 48.0, body_h - 52.0
    proto = model["protocol"]; body_l = model["body"]; life = model["life"]
    pc = "#e74c3c" if not proto["ok"] else "#5b8def"
    bc = "#e74c3c" if body_l["blocked"] else "#4cc38a"
    lc = "#2ecc71" if life["complete"] else "#e0b341"
    out: list[dict[str, Any]] = [
        _p("canvas.title", "背景", "文字", px, py - 34, text=f"{model['canvas']['label']} · 世界坐标 · 体 {model['canvas']['bodies']} · 可缩放/平移", size=13, color="#8ea2c0", weight="bold"),
        _p("bubble.protocol", "背景", "圆角矩形", px, py, w=pw, h=ph, color="#07101f", stroke=pc, strokeWidth=3.0, hideLabel=True,
           label=f"{proto['label']} · {'通过' if proto['ok'] else '未通过'} · 规则 {proto['passed']}/{proto['total']} · 在泡内 {proto['inside']} 体 · 泡外被拦 {proto['blocked']}"),
        _p("bubble.protocol.title", "浮层", "文字", px + 14, py + 10,
           text=f"第一层 · {proto['label']} ｜ R {proto['passed']}/{proto['total']} 通过 ｜ 形态 F00–F31（合法 {proto['forms']['legal_total']}/32，使用 {len(proto['forms']['used'])} 种）｜ 泡内 {proto['inside']} 体 ｜ 泡外被拦 {proto['blocked']}",
           size=13, color=pc if proto["ok"] else "#ff7b7b", weight="bold"),
    ]
    # 16 条协议规则逐条画在协议汽泡内顶部，失败变红并带违约数
    chips = proto["rules"]
    chip_w, chip_h, gap = 96.0, 20.0, 6.0
    for i, r in enumerate(chips):
        col, row = i % 8, i // 8
        cx, cy = px + 14 + col * (chip_w + gap), py + 30 + row * (chip_h + 3)
        c = "#1d3b2a" if r["ok"] else "#4a1c1c"
        s = "#2ecc71" if r["ok"] else "#ff6b6b"
        out.append(_p(f"bubble.protocol.rule.{r['id']}", "浮层", "圆角矩形", cx, cy, w=chip_w, h=chip_h, color=c, stroke=s, strokeWidth=1.0))
        txt = f"{r['id']} {'✓' if r['ok'] else '✗' + str(r['violations'])} {r['name'][:5]}"
        out.append(_p(f"bubble.protocol.rule.{r['id']}.text", "浮层", "文字", cx + 4, cy + 4, text=txt, size=9.2, color="#d7ffe7" if r["ok"] else "#ffd0d0"))
    # 32 形态摘要
    used_txt = " ".join(f"{k}×{v}" for k, v in sorted(proto["forms"]["used"].items())[:14])
    out.append(_p("bubble.protocol.forms", "浮层", "文字", px + 14, py + 76,
                  text=f"形态使用: {used_txt} ｜ 非法形态: {','.join(proto['forms']['illegal_used']) or '无'}", size=9, color="#9ec5ff"))
    # 第二层：色身
    out += [
        _p("bubble.body", "背景", "圆角矩形", body_x, body_y, w=body_w, h=body_h, color="#08192a", stroke=bc, strokeWidth=2.2, hideLabel=True,
           label=f"第二层 · 色身（ui 派生）· 可见 {body_l['count']} 体 · 无色身被拦 {len(body_l['blocked'])}"),
        _p("bubble.body.title", "浮层", "文字", body_x + 12, body_y + 8,
           text=f"第二层 · {body_l['label']} ｜ 可见 {body_l['count']} 体 ｜ 无色身被拦 {len(body_l['blocked'])} ｜ 可见: {', '.join(body_l['visible'][:8]) or '—'}",
           size=11.5, color=bc, weight="bold"),
        _p("bubble.life", "背景", "圆角矩形", life_x, life_y, w=life_w, h=life_h, color="#061420", stroke=lc, strokeWidth=1.8, hideLabel=True,
           label=f"第三层 · 生活环境（T1–T7）· 绿卡 {life['green_count']}/{life['total']}"),
        _p("bubble.life.title", "浮层", "文字", life_x + 12, life_y + 8,
           text=f"第三层 · {life['label']} ｜ 绿卡 {life['green_count']}/{life['total']} ｜ 完整 {'是' if life['complete'] else '否'} ｜ 绿: {', '.join(life['green'][:8]) or '—'}",
           size=11.5, color=lc, weight="bold"),
    ]
    # 汽泡外：被协议/色身拦下的配置（红）——位于协议汽泡左侧之外
    outside = proto["outside"]
    ox, oy = px - 318.0, py + 46.0
    if outside:
        out.append(_p("bubble.outside.title", "浮层", "文字", ox, oy - 24, text=f"汽泡外 · 被拦下的配置（{len(outside)}）", size=12, color="#ff7b7b", weight="bold"))
        for i, item in enumerate(outside):
            y = oy + i * 56.0
            out.append(_p(f"blocked.{i}.box", "浮层", "圆角矩形", ox, y, w=300.0, h=48.0, color="#2b0d0d", stroke="#e74c3c", strokeWidth=1.8))
            out.append(_p(f"blocked.{i}.title", "浮层", "文字", ox + 8, y + 5, text=f"✖ {item.get('gate', '协议')}拦下: {item.get('id', '?')}", size=10.5, color="#ff9d9d", weight="bold"))
            out.append(_p(f"blocked.{i}.reason", "浮层", "文字", ox + 8, y + 22, text=str(item.get("reason") or "")[:56], size=9.0, color="#ffd0d0"))
    else:
        out.append(_p("bubble.outside.empty", "浮层", "文字", ox, oy, text="汽泡外 · 无被拦配置 ✓", size=10, color="#4cc38a"))
    # 色身被拦项显示在色身汽泡之外（第二层与协议之间）
    if body_l["blocked"]:
        for i, item in enumerate(body_l["blocked"][:4]):
            out.append(_p(f"blocked.body.{i}", "浮层", "文字", body_x - 220.0, body_y + 44 + i * 20,
                          text=f"✖ 无色身: {item['id']} · {item['reason'][:40]}", size=9, color="#ff9d9d"))
    return out
