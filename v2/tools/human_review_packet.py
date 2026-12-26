#!/usr/bin/env python3
"""Build a self-contained, unsigned human review packet for the current v2 candidate.

This tool never signs, never edits locks and never labels the candidate stable.
It collects read-only evidence bound to the current commit and emits:
  - HUMAN-REVIEW-PACKET.html  (visual dashboard, red/green gates, blank sign-off)
  - SUMMARY.md                (plain-text mirror for review/email)
  - CHECKLIST-RECONCILIATION.csv (all TXT rows + stale classification)
  - MANIFEST.json             (hashes + structured facts)
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import html
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "v2/evidence/stable-review-current"
OPINIONS_PATH = DEFAULT_OUT / "OPINIONS.json"
CHECKLIST_DEFAULT = ROOT.parent / "统一体系统v2-设计txt审核清单与金句.md"
CLAIMS_PATH = ROOT / "v2/evidence/audit/claims/CLAIMS-MAP.json"
E2E_PATH = ROOT / "v2/evidence/ui-e2e-r18/ui-e2e-evidence.json"
EFFECT_REL = Path("v2/evidence/stable-review-current/effect-review/effect-review.json")
INTERACTION_REL = Path("v2/evidence/stable-review-current/interaction-audit/interaction-audit.json")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _run_json(args: list[str], root: Path, timeout: int = 120) -> dict[str, Any]:
    proc = subprocess.run(
        [sys.executable, *args], cwd=str(root), capture_output=True, text=True, timeout=timeout
    )
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        data = {"ok": False, "parse_error": (proc.stdout + "\n" + proc.stderr)[-1500:]}
    if isinstance(data, dict):
        data.setdefault("_exit", proc.returncode)
    return data


def _git(root: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=str(root), capture_output=True, text=True)
    return proc.stdout.strip()


def _parse_checklist(path: Path) -> tuple[dict[str, Any], list[dict[str, str]]]:
    rows: list[dict[str, str]] = []
    if not path.exists():
        return {"exists": False, "rows": 0, "stale_pending_round": 0, "non_pass": 0}, rows
    lines = path.read_text(encoding="utf-8").splitlines()
    for line in lines:
        if not line.startswith("| TXT-"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 2:
            continue
        last = cells[-1]
        if "待第" in last:
            cls = "pending_independent_round"
        elif last.startswith("符合"):
            cls = "pass"
        elif last.startswith("基本符合"):
            cls = "basic"
        elif last.startswith("部分"):
            cls = "partial"
        elif last.startswith("不符合"):
            cls = "fail"
        else:
            cls = "malformed_or_other"
        rows.append(
            {
                "txt_id": cells[0],
                "title": cells[1] if len(cells) > 1 else "",
                "last_status": last,
                "classification": cls,
                "columns": str(len(cells)),
            }
        )
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["classification"]] = counts.get(r["classification"], 0) + 1
    facts = {
        "exists": True,
        "path": str(path),
        "sha256": _sha256(path),
        "rows": len(rows),
        "pass": counts.get("pass", 0),
        "basic": counts.get("basic", 0),
        "partial": counts.get("partial", 0),
        "fail": counts.get("fail", 0),
        "stale_pending_round": counts.get("pending_independent_round", 0),
        "malformed": counts.get("malformed_or_other", 0),
        "non_pass": len(rows) - counts.get("pass", 0),
    }
    return facts, rows


def _collect_effect(root: Path) -> dict[str, Any]:
    """Collect the real UI/engine effect-review run (new instance configured, tested and observed live)."""
    path = root / EFFECT_REL
    if not path.exists():
        return {"present": False, "all_ok": False, "source": str(EFFECT_REL), "note": "未找到 effect-review 实际运行证据"}
    raw = json.loads(path.read_text(encoding="utf-8"))
    eng = raw.get("engine") or {}
    before = eng.get("before") or {}
    after = eng.get("after") or {}
    probe = eng.get("entot_probe") or {}
    cfg = raw.get("config") or {}
    responses = cfg.get("responses") or {}
    shots = []
    for sh in raw.get("screenshots", []) or []:
        f = path.parent / str(sh.get("name") or "")
        if f.exists():
            shots.append({"name": sh.get("name"), "caption": sh.get("caption"),
                          "sha256": _sha256(f), "bytes": f.stat().st_size,
                          "file": str(f.relative_to(root))})
    steps = raw.get("steps") or []
    vr = responses.get("validate") or {}
    tr = responses.get("test") or {}
    pr = responses.get("publish") or {}
    return {
        "present": True,
        "all_ok": bool(raw.get("all_ok")),
        "instance_id": raw.get("instance_id"),
        "generated_at": raw.get("generated_at"),
        "commit": raw.get("commit"),
        "source": str(path.relative_to(root)),
        "json_sha256": _sha256(path),
        "html": str((path.parent / "EFFECT-REVIEW.html").relative_to(root)) if (path.parent / "EFFECT-REVIEW.html").exists() else "",
        "steps_total": len(steps),
        "steps_passed": sum(1 for st in steps if st.get("ok")),
        "steps": [{"step": st.get("step"), "ok": bool(st.get("ok"))} for st in steps],
        "screenshots_total": len(shots),
        "screenshots": shots,
        "base_body_count": (raw.get("fresh_runtime") or {}).get("base_body_count"),
        "new_instance_created": bool((raw.get("fresh_runtime") or {}).get("new_instance_created")),
        "config_flow": {
            "validate_ok": bool(vr.get("ok")), "validate_stage": vr.get("stage"), "validate_rules": vr.get("rules"),
            "test_ok": bool(tr.get("ok")), "test_inputs": tr.get("inputs"), "test_outputs": tr.get("outputs_count"),
            "test_layers": [dict(x) for x in (tr.get("layers") or [])],
            "publish_ok": bool(pr.get("ok")), "publish_version": pr.get("version"),
            "publish_state": pr.get("state"), "publish_apply_requested": pr.get("apply_requested"),
        },
        "engine": {
            "in_engine": bool(after.get("in_engine")),
            "body_count_before": before.get("engine_body_count"),
            "body_count_after": after.get("engine_body_count"),
            "graph_version_before": before.get("graph_version"),
            "graph_version_after": after.get("graph_version"),
            "counters_before": before.get("counters") or {},
            "counters_after": after.get("counters") or {},
            "state_before": before.get("state") or {},
            "state_after": after.get("state") or {},
            "op_count": after.get("op_count"),
            "sink_frames_before": before.get("sink_frames"),
            "sink_frames_after": after.get("sink_frames"),
            "frames_before_publish": eng.get("frames_before_publish"),
            "frames_after_publish": eng.get("frames_after_publish"),
            "entot_frames": (probe.get("E") or {}).get("frames"),
            "entot_op_trace": len((probe.get("O") or {}).get("op_trace") or []),
            "entot_counters": (probe.get("N") or {}).get("engine") or {},
            "entot_slots": list(((probe.get("U") or {}).get("slots") or {}).keys()),
            "apply_ok": all(bool(x.get("ok")) for x in (eng.get("apply_results") or [])) if eng.get("apply_results") else False,
            "errors": eng.get("errors") or [],
        },
        "meta_rejected_count": len(raw.get("meta_rejected") or []),
        "meta_rejected": raw.get("meta_rejected") or [],
        "note": raw.get("note", ""),
    }


def _collect_interaction(root: Path) -> dict[str, Any]:
    """Collect R93 real-browser button/interaction audit evidence (no static-only claims)."""
    path = root / INTERACTION_REL
    if not path.exists():
        return {"present": False, "source": str(INTERACTION_REL), "note": "未找到交互审计证据"}
    raw = json.loads(path.read_text(encoding="utf-8"))
    shots = []
    for sh in raw.get("screenshots", []) or []:
        f = path.parent / str(sh.get("name") or "")
        if f.exists():
            shots.append({"name": sh.get("name"), "caption": sh.get("caption"),
                          "sha256": _sha256(f), "bytes": f.stat().st_size,
                          "file": str(f.relative_to(root))})
    buttons = raw.get("buttons") or {}
    protocol = raw.get("protocol") or {}
    interaction = raw.get("interaction") or {}
    return {
        "present": True,
        "generated_at": raw.get("generated_at"),
        "commit": raw.get("commit"),
        "source": str(path.relative_to(root)),
        "json_sha256": _sha256(path),
        "buttons": buttons,
        "protocol": protocol,
        "interaction": interaction,
        "screenshots": shots,
        "notes": raw.get("notes") or [],
        "all_ok": bool(buttons.get("dead") == 0 and protocol.get("dead") == 0
                       and interaction.get("steps_passed") == interaction.get("steps_total")
                       and not (interaction.get("page_errors") or [])),
        "note": raw.get("note", ""),
    }


def collect_facts(
    root: Path = ROOT,
    checklist_path: Path = CHECKLIST_DEFAULT,
    pytest_passed: int | None = None,
    pytest_log: str | None = None,
    pytest_source: str | None = None,
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    commit = _git(root, "rev-parse", "HEAD")
    branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    porcelain = _git(root, "status", "--porcelain", "--untracked-files=no")

    gate = _run_json(["v2/tools/test_first_gate.py", "check"], root)
    claims = _run_json(["v2/tools/claims_audit.py", "--json"], root)
    oracle = _run_json(["v2/tools/independent_oracle.py"], root)
    ci = _run_json(["v2/tools/ci_r1_r7.py"], root)
    lock = _run_json(["v2/tools/lock.py", "status", "--json"], root)

    pytest_result: dict[str, Any] = {"passed": pytest_passed, "source": pytest_source, "log": pytest_log}
    if pytest_result["passed"] is None and pytest_log and Path(pytest_log).exists():
        text = Path(pytest_log).read_text(encoding="utf-8", errors="replace")
        matches = re.findall(r"(\d+)\s+passed", text)
        if matches:
            pytest_result["passed"] = int(matches[-1])
            pytest_result["source"] = pytest_log
        pytest_result["tail"] = text.strip().splitlines()[-1] if text.strip() else ""

    claims_map = json.loads(CLAIMS_PATH.read_text(encoding="utf-8")) if CLAIMS_PATH.exists() else {}
    open_items = [
        {"id": c.get("id"), "title": c.get("title"), "verdict": c.get("verdict"), "note": c.get("note", "")}
        for c in claims_map.get("claims", [])
        if str(c.get("verdict", "")).upper() != "PASS"
    ]

    e2e: dict[str, Any] = {}
    if E2E_PATH.exists():
        raw = json.loads(E2E_PATH.read_text(encoding="utf-8"))
        steps = raw.get("steps", [])
        e2e = {
            "all_ok": bool(raw.get("all_ok")),
            "steps": len(steps),
            "passed": sum(1 for s in steps if s.get("ok")),
            "summary_sha256": raw.get("summary_sha256"),
            "source": str(E2E_PATH.relative_to(root)),
            "highlights": [
                {"step": s.get("step"), "ok": bool(s.get("ok")), "detail": str(s.get("detail", ""))[:240]}
                for s in steps
                if str(s.get("step", "")).startswith(("18_", "34a_", "49_", "50_"))
            ],
        }

    authors = [x for x in _git(root, "log", "-30", "--format=%an <%ae>").splitlines() if x.strip()]
    agent_commits = sum(1 for a in authors if "agent@local" in a.lower() or a.lower().startswith("agent"))
    pending_path = root / "v2/locks/PENDING-APPROVALS.json"
    pending = 0
    if pending_path.exists():
        try:
            pending = len(json.loads(pending_path.read_text(encoding="utf-8")).get("items", []))
        except Exception:
            pending = -1
    decision_files = list((root / "v2/locks/decisions").glob("*.json")) if (root / "v2/locks/decisions").exists() else []
    human_signed = 0
    agent_approved = 0
    for f in decision_files:
        try:
            dec = json.loads(f.read_text(encoding="utf-8"))
            approvers = dec.get("approvers", []) or []
            if dec.get("status") == "approved" and any(
                str(a).lower().startswith(("mentor-agent", "independent-auditor", "agent"))
                for a in approvers
            ):
                agent_approved += 1
            if any(str(a).lower().startswith(("human", "人类")) for a in approvers):
                human_signed += 1
        except Exception:
            pass

    checklist, checklist_rows = _parse_checklist(checklist_path)
    effect = _collect_effect(root)
    interaction = _collect_interaction(root)
    raw_violations = gate.get("violations", 0)
    violation_count = len(raw_violations) if isinstance(raw_violations, list) else int(raw_violations or 0)
    facts: dict[str, Any] = {
        "schema": "v2.human-review-packet.facts.v1",
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "repo": str(root),
        "commit_full": commit,
        "commit_short": commit[:7],
        "branch": branch,
        "worktree_clean": porcelain == "",
        "pytest": pytest_result,
        "gate": {
            "ok": bool(gate.get("ok")),
            "checked": gate.get("checked"),
            "violations": violation_count,
            "exit": gate.get("_exit"),
        },
        "claims": {
            "ok": bool(claims.get("ok")),
            "total": claims.get("claims_total"),
            "pass": claims.get("pass"),
            "open": claims.get("open"),
            "fail": claims.get("fail"),
            "issues": len(claims.get("issues", []) or []),
            "open_items": open_items,
        },
        "oracle": {
            "ok": bool(oracle.get("ok")),
            "generated_count": oracle.get("generated_count"),
            "mutation_detected": bool(oracle.get("mutation_detected")),
        },
        "ci": {"ok": bool(ci.get("ok")), "summary": ci.get("summary", {})},
        "e2e": e2e,
        "effect": effect,
        "interaction": interaction,
        "lock": {
            "status": lock.get("status", "UNKNOWN"),
            "exit_code": lock.get("exit_code", lock.get("_exit")),
            "diff_count": len(lock.get("diff_files", []) or []),
            "diff_preview": (lock.get("diff_files", []) or [])[:12],
            "reason_class": lock.get("reason_class"),
            "reason_zh": lock.get("reason_zh"),
        },
        "human": {
            "recent_commits": len(authors),
            "agent_commits": agent_commits,
            "human_commits": len(authors) - agent_commits,
            "pending_approvals": pending,
            "decisions_total": len(decision_files),
            "agent_approved_decisions": agent_approved,
            "human_signed_decisions": human_signed,
            "formal_human_signoff": False,
        },
        "checklist": checklist,
        "stable_release_blocked": True,
        "release_label": "RC / 非稳定版",
    }
    return facts, checklist_rows


def _badge(ok: bool, text_ok: str = "PASS", text_bad: str = "BLOCKED") -> str:
    cls = "ok" if ok else "bad"
    return f'<span class="badge {cls}">{html.escape(text_ok if ok else text_bad)}</span>'


def _fmt(v: Any) -> str:
    return "—" if v is None else html.escape(str(v))


def build_html(facts: dict[str, Any], opinions: list[dict[str, Any]], root: Path = ROOT) -> str:
    pytest_passed = facts["pytest"].get("passed")
    pytest_ok = pytest_passed is not None and pytest_passed >= 814
    lock_ok = facts["lock"]["status"] == "LOCK_OK"
    human_ok = bool(facts["human"].get("formal_human_signoff"))
    claims = facts["claims"]
    checklist = facts["checklist"]
    gate = facts["gate"]
    oracle = facts["oracle"]
    ci = facts["ci"]
    e2e = facts["e2e"]
    effect = facts.get("effect") or {"present": False}
    interaction = facts.get("interaction") or {}

    def gate_row(name: str, ok: bool, value: str, evidence: str, anchor: str = "") -> str:
        return (
            f'<tr data-testid="gate-{html.escape(anchor or name)}">'
            f'<td>{html.escape(name)}</td><td>{_badge(ok)}</td>'
            f'<td>{html.escape(value)}</td><td class="mono">{html.escape(evidence)}</td></tr>'
        )

    gates_rows = [
        gate_row("全量测试（clean clone / pytest）", pytest_ok, f"{_fmt(pytest_passed)} passed",
                 str(facts["pytest"].get("source") or "未绑定运行日志"), "pytest"),
        gate_row("test-first manifest 门禁", gate["ok"] and gate["violations"] == 0,
                 f"{gate['checked']} pairs / {gate['violations']} violations", "test_first_gate.py check", "manifest"),
        gate_row("claims 审核台账", claims["ok"] and claims["open"] == 0,
                 f"{claims['pass']}/{claims['total']} pass, {claims['open']} open, {claims['fail']} fail",
                 "claims_audit.py --json", "claims"),
        gate_row("独立 oracle / mutation", oracle["ok"] and oracle["mutation_detected"],
                 f"{oracle['generated_count']} 份, mutation={oracle['mutation_detected']}", "independent_oracle.py", "oracle"),
        gate_row("CI R1–R7", ci["ok"] and all(ci["summary"].values()),
                 "R1–R7 全 true" if ci["summary"] else "无数据", "ci_r1_r7.py", "ci"),
        gate_row("浏览器 E2E", e2e.get("all_ok", False),
                 f"{e2e.get('passed', 0)}/{e2e.get('steps', 0)} 步 all_ok={e2e.get('all_ok')}",
                 str(e2e.get("source", "")), "e2e"),
        gate_row("冻结锁 v2/locks", lock_ok,
                 f"{facts['lock']['status']} · {facts['lock']['diff_count']} 文件失配", "lock.py status --json", "lock"),
        gate_row("人类正式审批", human_ok,
                 f"近 {facts['human']['recent_commits']} 提交中 Agent {facts['human']['agent_commits']} · 人类签署 {facts['human']['human_signed_decisions']}",
                 "git log + v2/locks/decisions", "human"),
        gate_row("唯一清单行级对账", checklist.get("stale_pending_round") == 0 and checklist.get("fail") == 0,
                 f"共 {checklist.get('rows')} 行 · 待独立轮 {checklist.get('stale_pending_round')} · 部分 {checklist.get('partial')} · 不符合 {checklist.get('fail')}",
                 "CHECKLIST-RECONCILIATION.csv", "checklist"),
    ]

    opinion_cards = []
    for op in opinions:
        blockers = "".join(f"<li>{html.escape(b)}</li>" for b in op.get("blockers", []))
        reasons = "".join(f"<li>{html.escape(r)}</li>" for r in op.get("reasons", []))
        conditions = "".join(f"<li>{html.escape(c)}</li>" for c in op.get("conditions", []))
        verdict_cls = "warn" if "CONDITIONAL" in op.get("verdict", "") else "bad"
        opinion_cards.append(
            f'<article class="opinion-card" data-testid="opinion-card">'
            f'<div class="opinion-head"><h3>{html.escape(op["role"])}</h3>'
            f'<span class="badge {verdict_cls}">{html.escape(op.get("verdict", ""))}</span></div>'
            f'<p class="verdict-zh">{html.escape(op.get("verdict_zh", ""))}</p>'
            f'<p class="muted">{html.escape(op.get("summary", ""))}</p>'
            f'<h4>核心理由</h4><ul>{reasons}</ul>'
            f'<h4>阻断项</h4><ul class="blockers">{blockers}</ul>'
            f'<h4>放行条件</h4><ul>{conditions}</ul>'
            f'</article>'
        )

    open_rows = "".join(
        f'<tr><td class="mono">#{html.escape(str(it.get("id")))}</td>'
        f'<td>{html.escape(str(it.get("title", "")))}</td>'
        f'<td><span class="badge warn">{html.escape(str(it.get("verdict", "")))}</span></td></tr>'
        for it in claims.get("open_items", [])
    ) or '<tr><td colspan="3">无 open 项</td></tr>'

    kpi = [
        ("候选提交", facts["commit_short"], "neutral", f"branch {facts['branch']} · clean={facts['worktree_clean']}"),
        ("全量测试", f"{_fmt(pytest_passed)} passed", "ok" if pytest_ok else "bad", str(facts["pytest"].get("source") or "未绑定")),
        ("Manifest", f"{gate['checked']} / {gate['violations']}", "ok" if gate["ok"] and gate["violations"] == 0 else "bad", "pairs / violations"),
        ("Claims", f"{claims['pass']} / {claims['total']}", "warn" if claims["open"] else "ok", f"{claims['open']} open · {claims['fail']} fail"),
        ("Oracle", f"{oracle['generated_count']} 份", "ok" if oracle["ok"] and oracle["mutation_detected"] else "bad", f"mutation={oracle['mutation_detected']}"),
        ("CI R1–R7", "7 / 7" if ci["summary"] and all(ci["summary"].values()) else "未通过", "ok" if ci["summary"] and all(ci["summary"].values()) else "bad", "ci_r1_r7.py"),
        ("浏览器 E2E", f"{e2e.get('passed', 0)} / {e2e.get('steps', 0)}", "ok" if e2e.get("all_ok") else "bad", f"all_ok={e2e.get('all_ok')}"),
        ("效果审核（实机）", f"{effect.get('steps_passed', 0)} / {effect.get('steps_total', 0)} 步" if effect.get("present") else "未运行",
         "ok" if effect.get("all_ok") else "bad",
         f"新实例 {effect.get('instance_id', '—')} · 截图 {effect.get('screenshots_total', 0)} · 被拦 {effect.get('meta_rejected_count', 0)}"),
        ("按钮交互审计（实机）", (f"{(interaction.get('buttons') or {}).get('reactive', 0)} / {(interaction.get('buttons') or {}).get('total', 0)} 有反应" if interaction.get("present") else "未运行"),
         "ok" if interaction.get("all_ok") else "bad",
         f"工作台 dead={(interaction.get('buttons') or {}).get('dead')} · 协议 dead={(interaction.get('protocol') or {}).get('dead')} · 交互 {(interaction.get('interaction') or {}).get('steps_passed', 0)}/{(interaction.get('interaction') or {}).get('steps_total', 0)}"),
        ("冻结锁", facts["lock"]["status"], "ok" if lock_ok else "bad", f"{facts['lock']['diff_count']} 文件失配"),
        ("人类审批", "0" if not human_ok else "已签", "bad" if not human_ok else "ok", f"Agent 提交 {facts['human']['agent_commits']}/{facts['human']['recent_commits']}"),
        ("清单待对账", f"{checklist.get('stale_pending_round')} 待轮 · {checklist.get('fail')} 不符合", "bad", f"共 {checklist.get('rows')} 行"),
    ]
    kpi_html = "".join(
        f'<div class="kpi {cls}"><div class="kpi-label">{html.escape(label)}</div>'
        f'<div class="kpi-value">{html.escape(str(val))}</div>'
        f'<div class="kpi-sub">{html.escape(sub)}</div></div>'
        for label, val, cls, sub in kpi
    )

    eff_steps_html = "".join(
        f'<tr><td class="mono">{i+1:02d}</td><td>{html.escape(str(st.get("step")))}</td>'
        f'<td>{_badge(bool(st.get("ok")), "通过", "失败")}</td></tr>'
        for i, st in enumerate(effect.get("steps", []))
    ) or '<tr><td colspan="3">尚未运行效果审核</td></tr>'
    eff_cfg = effect.get("config_flow") or {}
    eff_eng = effect.get("engine") or {}
    eff_layer_rows = "".join(
        f'<tr><td>{html.escape(str(x.get("layer")))}</td><td>{_badge(bool(x.get("ok")), "通过", "失败")}</td>'
        f'<td class="mono">{html.escape(str(x.get("detail")))}</td></tr>'
        for x in (eff_cfg.get("test_layers") or [])
    )
    eff_shots = []
    for sh in effect.get("screenshots", []) or []:
        img_path = ROOT / str(sh.get("file") or "")
        if not img_path.exists():
            img_path = Path(str(sh.get("file") or ""))
        if not img_path.exists():
            continue
        b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
        eff_shots.append(
            f'<figure><img src="data:image/png;base64,{b64}" alt="{html.escape(str(sh.get("name")))}">'
            f'<figcaption><b>{html.escape(str(sh.get("name")))}</b> · {html.escape(str(sh.get("caption") or ""))}'
            f'<br><span class="mono">sha256 {html.escape(str(sh.get("sha256", ""))[:16])}… · {sh.get("bytes", 0)} bytes</span></figcaption></figure>'
        )
    effect_status_badge = _badge(bool(effect.get("all_ok")), f"实机通过 {effect.get('steps_passed', 0)}/{effect.get('steps_total', 0)}", "未通过/未运行")
    effect_section = f"""
  <section id="effect-review" class="panel" data-testid="effect-review">
    <h2>效果审核：真实配置过程 + 真实引擎运作 + 新实例重新测试 {effect_status_badge}</h2>
    <p class="muted">本区来自隔离临时运行时中的真实 Chromium 界面操作与真实 <code>BackpressureEngine</code> 运行，不使用静态截图或伪造数据；新实例
      <code>{html.escape(str(effect.get('instance_id') or '—'))}</code>，基础配置体 {_fmt(effect.get('base_body_count'))} → 运行期
      {_fmt(eff_eng.get('body_count_after'))}，被拦配置 <b>{_fmt(effect.get('meta_rejected_count'))}</b> 条。
      证据源：<code>{html.escape(str(effect.get('source') or ''))}</code>（sha256 <code>{html.escape(str(effect.get('json_sha256') or '—'))[:16]}…</code>）。</p>
    <div class="steps">
      <div class="step"><b>1 · 可视化配置</b>真实工作台空白模板 → 填写 id / fn / window / 订阅 / 产出 / 流契约 → 表单转 JSON；校验
        {_badge(bool(eff_cfg.get('validate_ok')), '通过', '未通过')}，测试 {_badge(bool(eff_cfg.get('test_ok')), '通过', '未通过')}，
        发布 {_badge(bool(eff_cfg.get('publish_ok')), str(eff_cfg.get('publish_version') or '通过'), '未通过')}。</div>
      <div class="step"><b>2 · 生成与发布</b>配置校验后生成候选 <code>.generated.py</code>，经审批发布向导原子切换到活动配置；发布响应状态
        <code>{html.escape(str(eff_cfg.get('publish_state') or '—'))}</code>，apply_requested=<code>{html.escape(str(eff_cfg.get('publish_apply_requested')))}</code>，
        热装配 apply_ok=<code>{html.escape(str(eff_eng.get('apply_ok')))}</code>。</div>
      <div class="step"><b>3 · 真实引擎运作</b>计时器 → <code>tick_source</code> → <code>market.bars</code> → 新实例 → <code>factor.effect_review</code> → sink。
        in/out <code>{html.escape(json.dumps(eff_eng.get('counters_after') or {}, ensure_ascii=False))}</code>，
        op_trace=<code>{_fmt(eff_eng.get('op_count'))}</code>，sink_frames <code>{_fmt(eff_eng.get('sink_frames_before'))} → {_fmt(eff_eng.get('sink_frames_after'))}</code>。</div>
      <div class="step"><b>4 · 新实例测试</b>真实生活环境测试：输入 <code>{_fmt(eff_cfg.get('test_inputs'))}</code> 条合成 BarEvent，输出
        <code>{_fmt(eff_cfg.get('test_outputs'))}</code> 条；三层 L1/L2/L3 全部真实执行（same_engine）。</div>
      <div class="step"><b>5 · 画布与观测</b>新实例进入协议汽泡内（非汽泡外红框）；只读观测叠加读取
        E frames=<code>{_fmt(eff_eng.get('entot_frames'))}</code> / O op_trace=<code>{_fmt(eff_eng.get('entot_op_trace'))}</code> /
        U slots=<code>{html.escape(json.dumps(eff_eng.get('entot_slots') or [], ensure_ascii=False))}</code>。</div>
    </div>
    <h3 style="margin:18px 0 8px;font-size:15px">新实例运行测试（L1/L2/L3）</h3>
    <table><thead><tr><th>层</th><th>状态</th><th>真实结果</th></tr></thead><tbody>{eff_layer_rows or '<tr><td colspan="3">无测试层数据</td></tr>'}</tbody></table>
    <h3 style="margin:18px 0 8px;font-size:15px">实机步骤结果（{len(effect.get('steps') or [])} 步）</h3>
    <table><thead><tr><th>#</th><th>步骤</th><th>结果</th></tr></thead><tbody>{eff_steps_html}</tbody></table>
    <h3 style="margin:18px 0 8px;font-size:15px">真实界面截图（内嵌 base64，可直接离线查看）</h3>
    <div class="shots">{''.join(eff_shots) or '<p class="muted">尚无实机截图：请先运行 v2/tools/effect_review.py。</p>'}</div>
    <p class="muted">说明：{html.escape(str(effect.get('note') or '效果审核在隔离临时运行时执行，不改仓库配置、不签署、不宣告稳定版。'))}</p>
  </section>
"""
    vg_path = root / "v2/evidence/stable-review-current/visual-grammar/visual-grammar.json"
    vg = json.loads(vg_path.read_text(encoding="utf-8")) if vg_path.exists() else None
    visual_section = ""
    if vg:
        vg_badge = _badge(bool(vg.get("all_ok")), f"实机断言 {vg.get('steps_passed', 0)}/{vg.get('steps_total', 0)}", "未通过")
        vg_shots = []
        for sh in vg.get("screenshots") or []:
            img_path = root / "v2/evidence/stable-review-current" / str(sh.get("file"))
            if not img_path.exists():
                continue
            b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
            vg_shots.append(
                f'<figure><img src="data:image/png;base64,{b64}" alt="{html.escape(str(sh.get("name")))}">'
                f'<figcaption><b>{html.escape(str(sh.get("name")))}</b><br><span class="mono">sha256 {html.escape(str(sh.get("sha256", ""))[:16])}… · {sh.get("bytes", 0)} bytes</span></figcaption></figure>'
            )
        grammar_rows = "".join(
            f"<tr><td><b>{html.escape(k)}</b></td><td>{html.escape(str(v))}</td></tr>"
            for k, v in (vg.get("grammar") or {}).items()
        )
        vg_steps = "".join(
            f'<tr><td>{i + 1}</td><td><code>{html.escape(str(st.get("step")))}</code></td>'
            f'<td>{_badge(bool(st.get("ok")), "通过", "未通过")}</td></tr>'
            for i, st in enumerate(vg.get("assertion_steps") or [])
        )
        visual_section = f"""
  <section id="visual-grammar" class="panel" data-testid="visual-grammar">
    <h2>强制可视化语法实证：数据类型 / 端口约束 / 事件种类 三维差异 {vg_badge}</h2>
    <p class="muted">来自真实 Chromium 界面的实机录屏与断言：新统一体配置生成 → 校验 → 测试 → 发布 → 18 卡实时运行 → 新实例消费行情；
      录屏时长 <b>{html.escape(str(vg.get('duration_s')))}s</b>（{html.escape(str(vg.get('codec')))}），
      <a href="{html.escape(str(vg.get('video_url') or ''))}">打开实机可视化视频</a>。
      断言记录：<code>visual-grammar/visual-grammar.json</code> 与 <code>visual-grammar/forced-visuals.json</code>。</p>
    <table><thead><tr><th>强制视觉维度</th><th>落地的可区分编码（同值同形同色，异值必异）</th></tr></thead><tbody>{grammar_rows}</tbody></table>
    <h3 style="margin:18px 0 8px;font-size:15px">实机视觉语法截图（内嵌 base64，可直接离线查看）</h3>
    <div class="shots">{''.join(vg_shots)}</div>
    <h3 style="margin:18px 0 8px;font-size:15px">实机断言步骤（{len(vg.get('assertion_steps') or [])} 步）</h3>
    <table><thead><tr><th>#</th><th>断言</th><th>结果</th></tr></thead><tbody>{vg_steps}</tbody></table>
    <p class="muted">本区仅证明视觉语法与实机效果；不签署、不重封锁、不宣告稳定版，人类审批仍按下方 P0 清单执行。</p>
  </section>
"""
    inter = facts.get("interaction") or {}
    inter_shots = []
    for sh in inter.get("screenshots", []) or []:
        img_path = root / str(sh.get("file") or "")
        if not img_path.exists():
            continue
        b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
        inter_shots.append(
            f'<figure><img src="data:image/png;base64,{b64}" alt="{html.escape(str(sh.get("name")))}">'
            f'<figcaption><b>{html.escape(str(sh.get("name")))}</b> · {html.escape(str(sh.get("caption") or ""))}'
            f'<br><span class="mono">sha256 {html.escape(str(sh.get("sha256", ""))[:16])}… · {sh.get("bytes", 0)} bytes</span></figcaption></figure>'
        )
    _inter = inter.get("interaction") or {}
    _btn = inter.get("buttons") or {}
    _pdv = inter.get("protocol") or {}
    inter_section = ""
    if inter.get("present"):
        _ib = _badge(bool(inter.get("all_ok")), "实机交互全部有反应", "仍有死控件/失败")
        inter_notes = "".join(f'<li>{html.escape(str(x))}</li>' for x in (inter.get("notes") or []))
        inter_section = f"""
  <section id="interaction-audit" class="panel" data-testid="interaction-audit">
    <h2>界面交互真实性审计：按钮不是摆设，点击必有真实结果 {_ib}</h2>
    <p class="muted">证据来自真实 Chromium 逐控件点击审计（每次重载隔离，监听网络请求、页面错误与 DOM/可见结果变化），不是静态扫描。
      证据源：<code>{html.escape(str(inter.get('source') or ''))}</code>（sha256 <code>{html.escape(str(inter.get('json_sha256') or '—'))[:16]}…</code>），
      绑定提交 <code>{html.escape(str(inter.get('commit') or '—'))}</code>。</p>
    <div class="steps">
      <div class="step"><b>工作台按钮</b>可见控件 <b>{_btn.get('total', 0)}</b> 个 · 有反应 <b>{_btn.get('reactive', 0)}</b> · 死控件 <b>{_btn.get('dead', 0)}</b>
        <code>{html.escape(str(_btn.get('source') or ''))}</code></div>
      <div class="step"><b>协议设计界面</b>控件审计 <b>{_pdv.get('total', 0)}</b> 项 · 无反应 <b>{_pdv.get('dead', 0)}</b> · 页面错误 <code>{html.escape(json.dumps(_pdv.get('page_errors') or [], ensure_ascii=False))}</code>
        <code>{html.escape(str(_pdv.get('source') or ''))}</code></div>
      <div class="step"><b>端到端交互专项</b><b>{_inter.get('steps_passed', 0)} / {_inter.get('steps_total', 0)}</b> 步通过 · 页面错误 <code>{html.escape(json.dumps(_inter.get('page_errors') or [], ensure_ascii=False))}</code>
        <code>{html.escape(str(_inter.get('source') or ''))}</code></div>
    </div>
    <ul class="muted">{inter_notes}</ul>
    <h3 style="margin:18px 0 8px;font-size:15px">交互取证截图（内嵌 base64，可直接离线查看）</h3>
    <div class="shots">{''.join(inter_shots)}</div>
    <p class="muted">本区证明 R93–R95 修复了“按钮无反应 / 被遮挡 / 只写折叠 JSON / 假阶段切换 / 画布交互缺口”：7 个工作阶段调用真实 API，8 检查器协议页签真实聚焦命中，8 个底栏页签与拖拽/最大化/折叠闭环，ENOT 七类实时明细可见；R95 进一步实机验证 5%–400% 缩放、小地图定位、空格平移、框选 marquee（Shift 追加）、多选连线、右键禁用/查看问题/插入子体候选、以及完整画布编辑历史撤销/重做。</p>
  </section>
"""
    blocker_cards = f"""
    <div class="blockers-grid">
      <div class="blocker-card p0" data-testid="blocker-lock">
        <span class="tag">P0-1</span><h3>冻结锁不一致 · {html.escape(facts['lock']['status'])}</h3>
        <p>磁盘受控文件相对 <code>v2/locks/seal.lock.json</code> 有 <b>{facts['lock']['diff_count']}</b> 个文件差异；锁未由人类基于最终候选提交更新重封。</p>
        <p class="muted">处置：冻结最终 commit → 导出 diff / 理由 / 影响面 → 人类批准 → 重封锁 → 独立复核 <code>lock.py status</code> exit 0。</p>
      </div>
      <div class="blocker-card p0" data-testid="blocker-human">
        <span class="tag">P0-2</span><h3>无人类正式审批</h3>
        <p>最近 {facts['human']['recent_commits']} 个提交作者全为 Agent；<b>{facts['human']['human_signed_decisions']}</b> 份人类签署决策；待审批项 {facts['human']['pending_approvals']}。</p>
        <p class="muted">处置：由人类维护者审查最终 diff、测试证据、风险与回滚路径，签署审批记录并绑定 commit 哈希与锁哈希（禁止 AI 代签）。</p>
      </div>
      <div class="blocker-card p1" data-testid="blocker-claims">
        <span class="tag">P1-1</span><h3>Claims 仍有 {claims['open']} 项 OPEN</h3>
        <p>均为人类签名 / 外部参照 / 固定 reviewer 终审 / 书面批准类事项，代理不可自行关闭。</p>
        <p class="muted">处置：逐条关闭，或由人类书面记录可接受偏差、风险边界、责任人与复审期限。</p>
      </div>
      <div class="blocker-card p1" data-testid="blocker-checklist">
        <span class="tag">P1-2</span><h3>唯一清单旧行级状态未对账</h3>
        <p>共 {checklist.get('rows')} 行：待独立轮 {checklist.get('stale_pending_round')}、部分符合 {checklist.get('partial')}、不符合 {checklist.get('fail')}、基本符合 {checklist.get('basic')}、符合 {checklist.get('pass')}。</p>
        <p class="muted">处置：按随附 <code>CHECKLIST-RECONCILIATION.csv</code> 逐行核对并写回最新复审轮次 / HEAD / 证据位置。</p>
      </div>
      <div class="blocker-card p1" data-testid="blocker-evidence">
        <span class="tag">P1-3</span><h3>稳定版证据尚未获人类签署放行</h3>
        <p>本包绑定候选提交 <code>{facts['commit_short']}</code> 与全部证据哈希，处于 <b>DRAFT / UNSIGNED</b>；最终封版需 clean clone 复跑并比对哈希。</p>
      </div>
    </div>
    """

    signoff = f"""
    <section id="signoff" class="panel" data-testid="signoff-form">
      <h2>人类终审签署区（必须由人类填写；当前空置，禁止 AI 代签）</h2>
      <div class="unsigned-warning">本审核包为 <b>DRAFT / 未签署</b>。以下字段全部留空，等待人类审核者填写。</div>
      <div class="form-grid">
        <label>人类审核者姓名<input name="human_reviewer" value="" autocomplete="off" placeholder="请人类填写"></label>
        <label>角色 / 组织<input name="human_role" value="" autocomplete="off" placeholder="请人类填写"></label>
        <label>审核日期<input name="review_date" value="" autocomplete="off" placeholder="YYYY-MM-DD"></label>
        <label>绑定候选提交<input name="bound_commit" value="{html.escape(facts['commit_short'])}" readonly></label>
        <label>审批结论
          <select name="decision"><option value="">— 请人类选择 —</option><option>批准进入稳定版</option><option>批准为 RC 继续整改</option><option>拒绝</option></select>
        </label>
        <label>重封后锁文件 sha256<input name="lock_sha256" value="" autocomplete="off" placeholder="人类重封锁后填写"></label>
      </div>
      <label class="full">签署意见与附加条件<textarea name="comments" rows="4" placeholder="请人类填写签署意见"></textarea></label>
      <label class="check"><input type="checkbox" name="human_confirm" value=""> 本人确认以上审核由人类完成，且已阅读 P0 / P1 阻断项与残余风险。</label>
      <p class="muted">签署前请先完成：P0-1 锁重封、P0-2 人类审批、P1-1 claims 处置、P1-2 清单对账、P1-3 最终 clean clone 复跑。</p>
    </section>
    """

    evidence_notes = [
        ("全量 pytest 日志", str(facts["pytest"].get("source") or "未绑定")),
        ("E2E 证据", str(e2e.get("source", "")) + (f" · summary_sha256={e2e.get('summary_sha256')}" if e2e else "")),
        ("清单文件", str(checklist.get("path", "")) + (f" · sha256={checklist.get('sha256')}" if checklist.get("sha256") else "")),
        ("claims 台账", "v2/evidence/audit/claims/CLAIMS-MAP.json"),
        ("三轮意见源", "OPINIONS.json"),
        ("效果审核证据（实机）", str(effect.get("source", "未运行")) +
         (f" · sha256={effect.get('json_sha256')} · {effect.get('screenshots_total', 0)} 张截图" if effect.get("present") else "")),
    ]
    notes_html = "".join(
        f'<tr><td>{html.escape(k)}</td><td class="mono">{html.escape(v)}</td></tr>' for k, v in evidence_notes
    )

    ts = html.escape(facts["generated_at"])
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>统一体系统 v2 · 人类审核包 · {html.escape(facts['commit_short'])}</title>
<style>
  :root {{ --bg:#0b1220; --panel:#111c2f; --panel2:#16233a; --text:#e6edf7; --muted:#91a4c0;
          --ok:#34d399; --ok-bg:rgba(52,211,153,.12); --bad:#f87171; --bad-bg:rgba(248,113,113,.14);
          --warn:#fbbf24; --warn-bg:rgba(251,191,36,.14); --line:#26364f; --accent:#60a5fa; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--text); font-family:"Segoe UI","Microsoft YaHei","PingFang SC",sans-serif; line-height:1.55; }}
  .wrap {{ max-width:1320px; margin:0 auto; padding:28px 22px 64px; }}
  header.hero {{ background:linear-gradient(135deg,#111c2f,#172642); border:1px solid var(--line); border-radius:16px; padding:24px 28px; }}
  .eyebrow {{ color:var(--accent); font-size:12px; letter-spacing:.14em; text-transform:uppercase; }}
  h1 {{ margin:6px 0 8px; font-size:28px; }}
  .meta {{ color:var(--muted); font-size:13px; }}
  .verdict-banner {{ margin:18px 0 0; border:1px solid rgba(248,113,113,.55); background:var(--bad-bg); border-radius:12px; padding:16px 18px; }}
  .verdict-banner .big {{ font-size:21px; font-weight:700; color:#fecaca; }}
  .verdict-banner .sub {{ color:#fbd5d5; margin-top:5px; font-size:13px; }}
  .nav {{ display:flex; flex-wrap:wrap; gap:8px; margin:18px 0 6px; }}
  .nav a {{ color:var(--text); text-decoration:none; background:var(--panel); border:1px solid var(--line); padding:6px 11px; border-radius:999px; font-size:12px; }}
  .nav a:hover {{ border-color:var(--accent); }}
  .kpis {{ display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:12px; margin:18px 0 0; }}
  .kpi {{ background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:14px; border-top-width:4px; }}
  .kpi.ok {{ border-top-color:var(--ok); }} .kpi.bad {{ border-top-color:var(--bad); }} .kpi.warn {{ border-top-color:var(--warn); }}
  .kpi-label {{ color:var(--muted); font-size:12px; }}
  .kpi-value {{ font-size:19px; font-weight:800; margin:4px 0; word-break:break-word; }}
  .kpi-sub {{ color:var(--muted); font-size:11px; word-break:break-word; }}
  section.panel {{ background:var(--panel); border:1px solid var(--line); border-radius:14px; padding:20px 22px; margin-top:18px; }}
  section.panel h2 {{ margin:0 0 12px; font-size:18px; }}
  .badge {{ display:inline-block; border-radius:999px; padding:2px 10px; font-size:11px; font-weight:700; letter-spacing:.02em; white-space:nowrap; }}
  .badge.ok {{ color:var(--ok); background:var(--ok-bg); border:1px solid rgba(52,211,153,.4); }}
  .badge.bad {{ color:var(--bad); background:var(--bad-bg); border:1px solid rgba(248,113,113,.45); }}
  .badge.warn {{ color:var(--warn); background:var(--warn-bg); border:1px solid rgba(251,191,36,.4); }}
  .badge.neutral {{ color:#cbd5e1; background:rgba(148,163,184,.12); border:1px solid var(--line); }}
  .bar {{ height:8px; border-radius:999px; background:#0a1322; overflow:hidden; margin:8px 0; border:1px solid var(--line); }}
  .bar > i {{ display:block; height:100%; background:linear-gradient(90deg,#34d399,#22d3ee); width:0; }}
  .bar.red > i {{ background:linear-gradient(90deg,#fb7185,#f59e0b); }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ text-align:left; padding:9px 10px; border-bottom:1px solid var(--line); vertical-align:top; }}
  th {{ color:var(--muted); font-size:12px; font-weight:600; }}
  .mono, code {{ font-family:Consolas,"SFMono-Regular",Menlo,monospace; font-size:12px; }}
  .muted {{ color:var(--muted); }}
  .opinions {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:14px; }}
  .opinion-card {{ background:var(--panel2); border:1px solid var(--line); border-radius:12px; padding:16px; }}
  .opinion-head {{ display:flex; justify-content:space-between; gap:8px; align-items:flex-start; }}
  .opinion-head h3 {{ margin:0; font-size:15px; }}
  .verdict-zh {{ font-weight:700; color:#fde68a; margin:8px 0; font-size:13px; }}
  .opinion-card h4 {{ margin:12px 0 4px; font-size:12px; color:var(--accent); }}
  .opinion-card ul {{ margin:0; padding-left:17px; font-size:12.5px; }}
  .opinion-card li {{ margin:4px 0; }}
  .opinion-card ul.blockers li {{ color:#fecaca; }}
  .blockers-grid {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px; }}
  .blocker-card {{ border-radius:12px; padding:14px 16px; border:1px solid var(--line); background:var(--panel2); position:relative; }}
  .blocker-card.p0 {{ border-left:5px solid var(--bad); }}
  .blocker-card.p1 {{ border-left:5px solid var(--warn); }}
  .blocker-card h3 {{ margin:6px 0 6px; font-size:15px; }}
  .blocker-card p {{ margin:5px 0; font-size:13px; }}
  .tag {{ font-size:11px; font-weight:800; color:#fecaca; background:var(--bad-bg); padding:2px 8px; border-radius:6px; }}
  .blocker-card.p1 .tag {{ color:#fde68a; background:var(--warn-bg); }}
  .steps {{ display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:10px; }}
  .step {{ background:var(--panel2); border:1px solid var(--line); border-radius:10px; padding:12px; font-size:12.5px; }}
  .step b {{ display:block; color:var(--accent); margin-bottom:4px; }}
  .unsigned-warning {{ background:var(--warn-bg); border:1px dashed rgba(251,191,36,.55); color:#fde68a; border-radius:10px; padding:11px 13px; margin-bottom:14px; font-size:13px; }}
  .form-grid {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; }}
  label {{ display:block; color:var(--muted); font-size:12px; }}
  input, select, textarea {{ width:100%; margin-top:5px; background:#0b1526; color:var(--text); border:1px solid var(--line); border-radius:8px; padding:9px 10px; font-size:13px; }}
  label.full {{ margin-top:12px; }}
  label.check {{ display:flex; gap:8px; align-items:flex-start; margin-top:12px; color:var(--text); }}
  label.check input {{ width:auto; margin-top:3px; }}
  footer {{ color:var(--muted); font-size:12px; margin-top:22px; text-align:center; }}
  .print-btn {{ float:right; background:#1d4ed8; color:white; border:0; border-radius:8px; padding:8px 13px; cursor:pointer; font-size:12px; }}
  .print-btn:hover {{ background:#2563eb; }}
  .shots {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px; }}
  .shots figure {{ margin:0; background:var(--panel2); border:1px solid var(--line); border-radius:10px; padding:10px; }}
  .shots img {{ width:100%; height:auto; border:1px solid var(--line); border-radius:6px; display:block; }}
  .shots figcaption {{ color:var(--muted); font-size:12px; margin-top:8px; line-height:1.45; }}
  @media(max-width:980px) {{ .kpis {{ grid-template-columns:repeat(2,1fr); }} .opinions,.blockers-grid,.form-grid,.steps,.shots {{ grid-template-columns:1fr; }} }}
  @media print {{ body {{ background:white; color:#111; }} section.panel,.kpi,.opinion-card,.blocker-card,header.hero {{ background:white; border-color:#999; }} .nav,.print-btn {{ display:none; }} }}
</style>
</head>
<body>
<div class="wrap">
  <header class="hero">
    <button class="print-btn" onclick="window.print()">打印 / 保存 PDF</button>
    <div class="eyebrow">Unified System v2 · Human Review Packet</div>
    <h1>人类审核包：稳定版候选（RC）· 当前<b>不放行</b></h1>
    <div class="meta">
      绑定候选提交 <code>{html.escape(facts['commit_full'])}</code>（{html.escape(facts['branch'])}）·
      工作树 clean=<b>{facts['worktree_clean']}</b> · 生成时间 {ts}<br>
      状态：<b>DRAFT / UNSIGNED（未签署）</b> · 发布标签：<b>{html.escape(facts['release_label'])}</b> · 本包不构成人类审批，不代签任何字段。
    </div>
    <div class="verdict-banner" data-testid="verdict-banner">
      <div class="big">稳定版放行结论：阻塞（3 / 3 意见均不同意现在直接标为稳定版）</div>
      <div class="sub">工程侧验证信号较强（全量测试 {_fmt(pytest_passed)} passed、manifest {gate['checked']} 对 0 违规、E2E {e2e.get('passed', 0)}/{e2e.get('steps', 0)}），但 P0 锁失配、无人类审批与 P1 台账未对账未闭环；只能保持 RC，不得标稳定版或创建稳定版 tag。</div>
    </div>
  </header>

  <div class="nav">
    <a href="#kpis">指标总览</a><a href="#effect-review">效果审核（实机）</a><a href="#interaction-audit">按钮交互审计（实机）</a><a href="#visual-grammar">强制视觉语法</a><a href="#gates">门禁看板</a><a href="#opinions">三方意见</a>
    <a href="#blockers">阻断项</a><a href="#evidence">证据与哈希</a><a href="#open-claims">OPEN claims</a>
    <a href="#checklist">清单对账</a><a href="#signoff">人类签署区</a>
  </div>

  <section id="kpis" class="kpis" data-testid="kpi-grid">{kpi_html}</section>

  {effect_section}
  {inter_section}
  {visual_section}

  <section id="gates" class="panel">
    <h2>门禁看板（绑定 {html.escape(facts['commit_short'])}）</h2>
    <div class="bar red"><i style="width:{min(100, round((checklist.get('pass', 0) / max(1, checklist.get('rows', 1))) * 100))}%"></i></div>
    <p class="muted" style="font-size:12px">工程绿灯不代表治理绿灯：红色门禁（锁 / 人类审批 / claims / 清单）必须由人类裁决并签署。</p>
    <table>
      <thead><tr><th>门禁</th><th>状态</th><th>结果</th><th>证据来源</th></tr></thead>
      <tbody>{''.join(gates_rows)}</tbody>
    </table>
  </section>

  <section id="opinions" class="panel">
    <h2>三方稳定版意见（对当前转稳定版的独立判断）</h2>
    <div class="opinions">{''.join(opinion_cards)}</div>
  </section>

  <section id="blockers" class="panel">
    <h2>阻断项（P0 必须先由人类清零；代理只提交材料）</h2>
    {blocker_cards}
  </section>

  <section id="conditions" class="panel">
    <h2>转稳定版的 5 个必要条件（审核单）</h2>
    <div class="steps">
      <div class="step"><b>1 · 锁与基线一致</b>冻结最终 commit；人类批准后重封 <code>v2/locks/seal.lock.json</code>；<code>lock.py status</code> exit 0，记录锁 sha256。</div>
      <div class="step"><b>2 · 人类正式审批</b>指定人类维护者审查最终 diff、测试、CI、风险与回滚路径，签署记录绑定 commit / 锁哈希 / RC 版本号。</div>
      <div class="step"><b>3 · 台账与 claims 清零</b>唯一清单逐行对账到 HEAD；{claims['open']} 个 open 项逐条关闭，或由人类书面记录可接受偏差与期限。</div>
      <div class="step"><b>4 · 封版复现</b>最终干净 clone 复跑全量测试、manifest、claims、oracle/mutation、CI R1–R7，归档产物哈希与回滚点。</div>
      <div class="step"><b>5 · 标签与权限隔离</b>封版前只产出 RC / internal-test；稳定版 tag 仅由人类审批流程创建或批准，Agent 不得自建或覆盖。</div>
    </div>
  </section>

  <section id="evidence" class="panel">
    <h2>证据绑定（关键产物哈希随 MANIFEST.json 提供）</h2>
    <table><tbody>{notes_html}</tbody></table>
    <p class="muted">MANIFEST.json 记录本包所有文件的 sha256 / bytes、结构化 facts，以及绑定候选提交；任何证据变化都会导致哈希不一致。</p>
  </section>

  <section id="open-claims" class="panel" data-testid="open-claims">
    <h2>OPEN claims（{claims['open']} 项，代理不可自行关闭）</h2>
    <table><thead><tr><th>ID</th><th>要求（摘要）</th><th>判定</th></tr></thead><tbody>{open_rows}</tbody></table>
    <p class="muted">来源：<code>v2/evidence/audit/claims/CLAIMS-MAP.json</code>（{claims['pass']} PASS / {claims['open']} OPEN / {claims['fail']} FAIL）。</p>
  </section>

  <section id="checklist" class="panel" data-testid="checklist-recon">
    <h2>唯一清单对账概览（共 {checklist.get('rows')} 行）</h2>
    <table>
      <thead><tr><th>分类</th><th>行数</th><th>说明</th></tr></thead>
      <tbody>
        <tr><td>符合</td><td>{checklist.get('pass')}</td><td>最新行级状态为“符合”</td></tr>
        <tr><td>基本符合</td><td>{checklist.get('basic')}</td><td>需在逐行对账时确认是否可转“符合”</td></tr>
        <tr><td>部分符合</td><td>{checklist.get('partial')}</td><td>历史遗留行级状态，需逐条复核</td></tr>
        <tr><td>不符合</td><td>{checklist.get('fail')}</td><td class="bad-text">含 P0/P1 历史差异，需逐条裁决</td></tr>
        <tr><td>待独立复审轮</td><td>{checklist.get('stale_pending_round')}</td><td class="bad-text">仍为“待第 N 轮独立复审”，独立审核指出的 60 行即此项</td></tr>
        <tr><td>其他 / 异常</td><td>{checklist.get('malformed')}</td><td>需人工查看原文</td></tr>
      </tbody>
    </table>
    <p class="muted">逐行工作表见同目录 <code>CHECKLIST-RECONCILIATION.csv</code>（含 TXT 编号、标题、当前最后状态与分类）。清单 sha256：<code>{html.escape(str(checklist.get('sha256', '—')))}</code>。</p>
  </section>

  {signoff}

  <footer>Unified System v2 · 人类审核包 · 仅作为人类决策材料，不构成审批、不构成稳定版发布。生成工具：v2/tools/human_review_packet.py</footer>
</div>
</body>
</html>
"""


def build_markdown(facts: dict[str, Any], opinions: list[dict[str, Any]]) -> str:
    lines = [
        f"# 统一体系统 v2 · 人类审核包（DRAFT / UNSIGNED）",
        "",
        f"- 绑定候选提交：`{facts['commit_full']}`（`{facts['branch']}`）",
        f"- 工作树 clean：`{facts['worktree_clean']}`",
        f"- 生成时间：{facts['generated_at']}",
        f"- 状态：**DRAFT / 未签署** · 发布标签：**{facts['release_label']}**",
        f"- 稳定版放行结论：**阻塞（3 / 3 意见不同意现在直接标为稳定版）**",
        "",
        "## 门禁事实",
        "",
        f"- 全量 pytest：`{_fmt(facts['pytest'].get('passed'))} passed`（来源：{_fmt(facts['pytest'].get('source'))}）",
        f"- manifest gate：`{facts['gate']['checked']} pairs / {facts['gate']['violations']} violations`",
        f"- claims：`{facts['claims']['pass']}/{facts['claims']['total']} pass, {facts['claims']['open']} open, {facts['claims']['fail']} fail`",
        f"- oracle：`{facts['oracle']['generated_count']} 份, mutation={facts['oracle']['mutation_detected']}`",
        f"- CI：`{facts['ci']['summary']}`",
        f"- E2E：`{facts['e2e'].get('passed')}/{facts['e2e'].get('steps')} all_ok={facts['e2e'].get('all_ok')}`",
        f"- 冻结锁：`{facts['lock']['status']}`，失配文件 `{facts['lock']['diff_count']}`",
        f"- 人类审批：最近 {facts['human']['recent_commits']} 提交中 Agent {facts['human']['agent_commits']}，人类签署决策 {facts['human']['human_signed_decisions']}",
        f"- 唯一清单：共 {facts['checklist'].get('rows')} 行；待独立轮 {facts['checklist'].get('stale_pending_round')}、部分 {facts['checklist'].get('partial')}、不符合 {facts['checklist'].get('fail')}",
        f"- 效果审核（实机）：`{(facts.get('effect') or {}).get('steps_passed', 0)}/{(facts.get('effect') or {}).get('steps_total', 0)} 步通过`，"
        f"`all_ok={(facts.get('effect') or {}).get('all_ok')}`，新实例 `{(facts.get('effect') or {}).get('instance_id')}`，"
        f"截图 {(facts.get('effect') or {}).get('screenshots_total', 0)} 张，被拦 {(facts.get('effect') or {}).get('meta_rejected_count', 0)} 条",
        f"- 按钮交互审计（实机）：工作台 `{(facts.get('interaction') or {}).get('buttons', {}).get('reactive', 0)}/{(facts.get('interaction') or {}).get('buttons', {}).get('total', 0)}` 有反应、dead `{(facts.get('interaction') or {}).get('buttons', {}).get('dead', '—')}`；协议 `{(facts.get('interaction') or {}).get('protocol', {}).get('total', 0)}` 项 dead `{(facts.get('interaction') or {}).get('protocol', {}).get('dead', '—')}`；交互专项 `{(facts.get('interaction') or {}).get('interaction', {}).get('steps_passed', 0)}/{(facts.get('interaction') or {}).get('interaction', {}).get('steps_total', 0)}` 通过",
        "",
        "## 效果审核（真实配置过程 / 真实引擎运作 / 新实例重新测试）",
        "",
        f"- 证据来源：`{(facts.get('effect') or {}).get('source', '未运行')}` "
        f"(sha256 `{(facts.get('effect') or {}).get('json_sha256', '—')}`)",
        f"- 新实例：`{(facts.get('effect') or {}).get('instance_id', '—')}`；配置体 {(facts.get('effect') or {}).get('base_body_count', '—')} → "
        f"{((facts.get('effect') or {}).get('engine') or {}).get('body_count_after', '—')}；in/out "
        f"`{((facts.get('effect') or {}).get('engine') or {}).get('counters_after', {})}`；op_trace "
        f"`{((facts.get('effect') or {}).get('engine') or {}).get('op_count', '—')}`；sink_frames "
        f"`{((facts.get('effect') or {}).get('engine') or {}).get('sink_frames_before', '—')} → {((facts.get('effect') or {}).get('engine') or {}).get('sink_frames_after', '—')}`",
        f"- 截图：{', '.join('`' + str(x.get('name')) + '`' for x in ((facts.get('effect') or {}).get('screenshots') or [])) or '无'}",
        f"- 说明：{(facts.get('effect') or {}).get('note', '')}",
        "",
        "## 三方意见",
        "",
    ]
    for op in opinions:
        lines += [f"### {op['role']} — {op['verdict_zh']}", "", op.get("summary", ""), ""]
        lines += ["**阻断项：**", *[f"- {b}" for b in op.get("blockers", [])], ""]
        lines += ["**放行条件：**", *[f"- {c}" for c in op.get("conditions", [])], ""]
    lines += [
        "## 人类签署区",
        "",
        "人类审核者：____________________  日期：__________  结论：____________________",
        "",
        "锁文件 sha256：____________________________________________________",
        "",
        "签署意见：",
        "",
        "____________________________________________________________________",
        "",
        "> 本文件为 DRAFT / 未签署，禁止 AI 代签；人类签署前必须完成 P0-1、P0-2、P1-1、P1-2、P1-3。",
        "",
    ]
    return "\n".join(lines)


def generate(
    out_dir: Path = DEFAULT_OUT,
    root: Path = ROOT,
    checklist_path: Path = CHECKLIST_DEFAULT,
    pytest_passed: int | None = None,
    pytest_log: str | None = None,
    pytest_source: str | None = None,
) -> dict[str, Any]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    facts, checklist_rows = collect_facts(
        root=root,
        checklist_path=Path(checklist_path),
        pytest_passed=pytest_passed,
        pytest_log=pytest_log,
        pytest_source=pytest_source,
    )
    op_path = out_dir / "OPINIONS.json" if (out_dir / "OPINIONS.json").exists() else OPINIONS_PATH
    opinions_doc = json.loads(op_path.read_text(encoding="utf-8"))
    opinions = opinions_doc.get("opinions", [])
    dst_op = out_dir / "OPINIONS.json"
    if dst_op.resolve() != op_path.resolve():
        dst_op.write_text(json.dumps(opinions_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    html_text = build_html(facts, opinions, root=root)
    md_text = build_markdown(facts, opinions)

    csv_path = out_dir / "CHECKLIST-RECONCILIATION.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["txt_id", "title", "last_status", "classification", "columns"])
        w.writeheader()
        w.writerows(checklist_rows)

    html_path = out_dir / "HUMAN-REVIEW-PACKET.html"
    html_path.write_text(html_text, encoding="utf-8")
    md_path = out_dir / "SUMMARY.md"
    md_path.write_text(md_text, encoding="utf-8")

    files = {}
    for name in ("HUMAN-REVIEW-PACKET.html", "SUMMARY.md", "CHECKLIST-RECONCILIATION.csv", "OPINIONS.json"):
        p = out_dir / name
        if p.exists():
            files[name] = {"sha256": _sha256(p), "bytes": p.stat().st_size}
    effect_facts = facts.get("effect") or {}
    if effect_facts.get("present"):
        for rel in [effect_facts.get("source"), effect_facts.get("html")] + [sh.get("file") for sh in (effect_facts.get("screenshots") or [])]:
            if not rel:
                continue
            p = root / str(rel)
            if not p.exists() and (out_dir / Path(str(rel)).name).exists():
                p = out_dir / Path(str(rel)).name
            if p.exists():
                try:
                    key = p.relative_to(out_dir).as_posix()
                except Exception:
                    key = f"effect-review/{p.name}"
                files[key] = {"sha256": _sha256(p), "bytes": p.stat().st_size}
    inter_facts = facts.get("interaction") or {}
    if inter_facts.get("present"):
        ip = root / str(inter_facts.get("source") or "")
        if ip.exists():
            files["interaction-audit/" + ip.name] = {"sha256": _sha256(ip), "bytes": ip.stat().st_size}
        for sh in inter_facts.get("screenshots") or []:
            p = root / str(sh.get("file") or "")
            if p.exists():
                files["interaction-audit/" + p.name] = {"sha256": _sha256(p), "bytes": p.stat().st_size}
    vg_path = root / "v2/evidence/stable-review-current/visual-grammar/visual-grammar.json"
    vg = json.loads(vg_path.read_text(encoding="utf-8")) if vg_path.exists() else None
    if vg:
        for sh in vg.get("screenshots") or []:
            p = root / "v2/evidence/stable-review-current" / str(sh.get("file") or "")
            if p.exists():
                files["visual-grammar/" + p.name] = {"sha256": _sha256(p), "bytes": p.stat().st_size}
        for extra in (vg_path, vg_path.parent / "forced-visuals.json"):
            if extra.exists():
                files["visual-grammar/" + extra.name] = {"sha256": _sha256(extra), "bytes": extra.stat().st_size}
    manifest = {
        "schema": "v2.human-review-packet.v1",
        "generated_at": facts["generated_at"],
        "generated_for_commit": facts["commit_full"],
        "status": "DRAFT_UNSIGNED",
        "stable_release_blocked": True,
        "release_label": facts["release_label"],
        "opinion_count": len(opinions),
        "facts": facts,
        "files": files,
        "note": "本包不签署、不重封锁、不创建稳定版 tag；人类签署前必须完成 P0-1、P0-2 与 P1 对账。",
    }
    manifest_path = out_dir / "MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Generate unsigned visual human review packet")
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT))
    ap.add_argument("--checklist", default=str(CHECKLIST_DEFAULT))
    ap.add_argument("--pytest-passed", type=int, default=None)
    ap.add_argument("--pytest-log", default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    manifest = generate(
        out_dir=Path(args.out_dir),
        checklist_path=Path(args.checklist),
        pytest_passed=args.pytest_passed,
        pytest_log=args.pytest_log,
    )
    if args.json:
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
    else:
        print(f"human review packet written to {args.out_dir}")
        print(f"commit={manifest['generated_for_commit']} status={manifest['status']} blocked={manifest['stable_release_blocked']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())