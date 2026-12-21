"""R42 流拓扑闭合审计：声明流 → 配置内生产者/消费者 / 显式例外（旁路观测或外部入口）。

静态工具，只读配置；不改运行期行为。退出码 0 表示无未分类悬空流。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
VALID_ROLES = frozenset({"bypass_observer", "external_entry"})
VALID_STATUSES = frozenset({"internal", "external_input", "bypass_observer", "external_entry"})


def _refs(items: Any) -> list[str]:
    out: list[str] = []
    if not isinstance(items, list):
        return out
    for item in items:
        if isinstance(item, dict) and isinstance(item.get("stream"), str) and item["stream"]:
            out.append(item["stream"])
    return out


def topology_edges(config: dict[str, Any]) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """递归统计 body（含 children）的 produce / subscribe 端点。"""
    producers: dict[str, list[str]] = {}
    consumers: dict[str, list[str]] = {}

    def add(bucket: dict[str, list[str]], stream: str, owner: str) -> None:
        ids = bucket.setdefault(stream, [])
        if owner not in ids:
            ids.append(owner)

    stack = [b for b in config.get("bodies") or [] if isinstance(b, dict)]
    while stack:
        node = stack.pop()
        owner = str(node.get("id") or "?")
        for stream in _refs(node.get("produce")):
            add(producers, stream, owner)
        for stream in _refs(node.get("subscribe")):
            add(consumers, stream, owner)
        stack.extend(c for c in node.get("children") or [] if isinstance(c, dict))
    return producers, consumers


def analyze(config: dict[str, Any]) -> dict[str, Any]:
    producers, consumers = topology_edges(config)
    external = config.get("external_producers") or {}
    if not isinstance(external, dict):
        external = {}
    rows: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    for stream in config.get("streams") or []:
        if not isinstance(stream, dict):
            continue
        name = str(stream.get("name") or "")
        prods = sorted(producers.get(name, []))
        cons = sorted(consumers.get(name, []))
        ext = external.get(name)
        role = stream.get("topologyRole")
        raw_reason = stream.get("topologyReason")
        reason = raw_reason.strip() if isinstance(raw_reason, str) else ""
        problems: list[str] = []
        status: str

        if role is not None and role not in VALID_ROLES:
            problems.append("unknown_topology_role")
            status = "dangling"
        elif role == "bypass_observer":
            status = "bypass_observer"
            if not reason:
                problems.append("missing_reason")
            if not prods:
                problems.append("missing_producer")
            if cons:
                problems.append("unexpected_consumer_for_bypass")
        elif role == "external_entry":
            status = "external_entry"
            if not reason:
                problems.append("missing_reason")
            if prods:
                problems.append("unexpected_producer_for_external_entry")
        elif ext and cons:
            status = "external_input"
        elif ext and not cons:
            status = "external_input"
            problems.append("missing_consumer")
        elif prods and cons:
            status = "internal"
        else:
            status = "dangling"
            if not prods and not ext:
                problems.append("missing_producer")
            if not cons:
                problems.append("missing_consumer")

        if problems and status != "dangling":
            # 例外声明不完整或内部流缺端点，统一归入 dangling，便于 fail-closed 统计
            status = "dangling"
        row = {
            "stream": name,
            "status": status,
            "producers": prods,
            "consumers": cons,
            "external_producer": ext,
            "topologyRole": role,
            "reason": reason,
            "problems": problems,
        }
        rows.append(row)
        counts[status] = counts.get(status, 0) + 1

    dangling = [r for r in rows if r["status"] == "dangling"]
    return {
        "ok": not dangling and all(r["status"] in VALID_STATUSES for r in rows),
        "total": len(rows),
        "dangling": dangling,
        "counts": counts,
        "streams": rows,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "config"))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--write", action="store_true", help="写入 v2/evidence/topology/stream-topology.json")
    args = ap.parse_args(argv)
    from ..meta.config_loader import load_config
    report = analyze(load_config(Path(args.config)))
    if args.write:
        out = ROOT / "evidence/topology/stream-topology.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps({"ok": report["ok"], "total": report["total"], "counts": report["counts"],
                          "dangling": [r["stream"] for r in report["dangling"]]}, ensure_ascii=False))
    else:
        print(f"ok={report['ok']} total={report['total']} counts={report['counts']} dangling={[r['stream'] for r in report['dangling']]}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
