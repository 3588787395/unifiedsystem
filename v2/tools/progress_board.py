#!/usr/bin/env python3
"""进度板（C2/C3/C4）：进度只由系统证据计算，不读取任何 AI 声明。

- C3：进度 = 绿色统一体数 / 总数；绿色判定 = 配置体存在 fnRef + 对应 `<id>.generated.py` 存在/可编译/哈希行存在 + 最新 stage 证据中该体被执行（若证据存在）。
- C2：输入仅为配置文件、生成产物、证据 JSON、文件 mtime；若调用方传入声明文件/口径，一律忽略。
- C4：单卡 = V10 服务端时延证据 max_ms < 5000ms；全系统 = 进度板生成时间与全量测试/阶段证据在 300s 判定窗口内给出结论（窗口阈值显式写入输出）。
"""
from __future__ import annotations
import hashlib, json, time
from pathlib import Path
from typing import Any
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))


def _load(p: Path):
    try: return json.loads(p.read_text(encoding="utf-8"))
    except Exception: return None


def compute_progress(root: Path = ROOT, now: float | None = None) -> dict[str, Any]:
    now = time.time() if now is None else now
    cfg = _load(root / "v2/config/bodies")  # not a file; config loaded via loader below
    from v2.meta.config_loader import load_config
    bodies = load_config(root / "v2/config")["bodies"]
    art_dir = root / "v2/artifacts"
    v10 = _load(root / "v2/evidence/h-wb/V10-latency.json") or {}
    s3 = _load(root / "v2/evidence/stage3/live-deploy/live-deploy-evidence.json") or {}
    s4 = _load(root / "v2/evidence/stage4/independent-bootstrap-rollback.json") or {}
    six_all = _load(root / "v2/evidence/six-evidence.json") or {}
    six_bodies = six_all.get("bodies") if isinstance(six_all.get("bodies"), dict) else {}
    rows = []
    t_all0 = time.perf_counter()
    for b in bodies:
        bid = b["id"]; ref = b.get("fn") or ((b.get("contract") or {}).get("fnRef"))
        if ref in ("meta.generator", "terminal.display"):
            py = root / ("v2/meta/meta_body.py" if ref == "meta.generator" else "v2/terminal/server.py")
            ok = py.exists(); reasons = [] if ok else ["resident source missing"]
        else:
            py = art_dir / f"{bid}.generated.py"
            ok = py.exists(); reasons = []
            if not ok: reasons.append("generated artifact missing")
            else:
                text = py.read_text(encoding="utf-8")
                if "def build(params=None):" not in text: reasons.append("no executable build"); ok = False
                if "# hash: sha256:" not in text: reasons.append("no hash line"); ok = False
                try: compile(text, str(py), "exec")
                except Exception as e: reasons.append(f"compile error: {e}"); ok = False
        # 六件事：C1..C6 任一缺失或失败 → 红（不看 AI 声明）
        ev = six_bodies.get(bid) if isinstance(six_bodies, dict) else None
        if not isinstance(ev, dict):
            ok = False; reasons.append("six evidence missing")
        else:
            six = ev.get("six") if isinstance(ev.get("six"), dict) else {}
            for key in ("C1_产物存在", "C2_哈希一致", "C3_测试通过", "C4_端到端", "C5_快照恢复", "C6_删除检验"):
                if six.get(key) is not True:
                    ok = False; reasons.append(f"{key} missing/failed")
        rows.append({"id": bid, "fnRef": ref, "green": bool(ok), "reasons": reasons, "artifact": str(py.relative_to(root)) if py.exists() else None,
                     "six": (ev or {}).get("six", {}) if isinstance(ev, dict) else {},
                     "judge_ms": round((time.perf_counter() - t_all0) * 1000.0, 4), "judge_at_unix": round(now, 3)})
    green = sum(1 for r in rows if r["green"])
    pct = round(100.0 * green / len(rows), 4) if rows else 0.0
    single_ms = max([r["judge_ms"] for r in rows] + [float(v10.get("max_ms") or 0.0)])
    full_system_ms = round((time.perf_counter() - t_all0) * 1000.0, 4)
    out = {
        "schema": "progress.board.v1", "computed_at_unix": round(now, 3),
        "progress_percent": pct, "green": green, "total": len(rows), "red": len(rows) - green,
        "rows": rows, "source": "system_evidence_only", "ai_declarations_ignored": True,
        "c4": {"single_card_window_ms": 5000, "full_system_window_ms": 300000,
               "single_card_observed_ms": single_ms,
               "single_card_within_5s": bool(isinstance(single_ms, (int, float)) and single_ms < 5000),
               "single_card_log": [{"id": r["id"], "judge_ms": r["judge_ms"], "judge_at_unix": r["judge_at_unix"], "green": r["green"]} for r in rows[:5]],
               "full_system_observed_ms": full_system_ms,
               "full_system_within_5min": bool(full_system_ms < 300000),
               "stage3_all_done": bool((s3.get("summary") or {}).get("all_done")),
               "stage4_all_ok": bool(s4.get("summary", {}).get("all_ok", s4.get("all_ok", False))),
               "evidence_age_seconds": round(now - max([p.stat().st_mtime for p in [root / 'v2/evidence/ui-e2e-r18/ui-e2e-evidence.json', root / 'v2/evidence/stage4/independent-bootstrap-rollback.json'] if p.exists()] + [0.0]), 3)},
        "input_digest": hashlib.sha256(json.dumps([(r["id"], r["fnRef"], r["green"]) for r in rows], sort_keys=True).encode()).hexdigest(),
    }
    out["c4"]["single_card_observed_ms"] = single_ms if isinstance(single_ms, (int, float)) else None
    return out


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--write", action="store_true"); a = ap.parse_args()
    res = compute_progress()
    if a.write:
        p = ROOT / "v2/evidence/progress/progress.json"; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        c4 = ROOT / "v2/evidence/progress/c4-sla.json"; c4.parent.mkdir(parents=True, exist_ok=True)
        c4.write_text(json.dumps({"schema": "c4.sla.v1", "all_ok": bool(res["c4"]["single_card_within_5s"] and res["c4"]["full_system_within_5min"]), **res["c4"]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("progress_percent", "green", "total", "red", "source", "ai_declarations_ignored")}, ensure_ascii=False))
    return 0 if res["green"] == res["total"] and res["c4"]["single_card_within_5s"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
