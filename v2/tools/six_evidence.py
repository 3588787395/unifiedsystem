#!/usr/bin/env python3
"""生成/校验“六件事”真实系统证据（C1 产物、C2 重生成哈希、C3 测试、C4 端到端、C5 快照、C6 删除检验）。

进度板只读本工具生成并落盘的证据；本工具不看任何 AI 声明。
"""
from __future__ import annotations
import hashlib, json, sys, tempfile, time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _sha(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def collect(root: Path = ROOT) -> dict[str, Any]:
    from v2.meta.config_loader import load_config
    from v2.meta.assemble import assemble
    from v2.meta.meta_body import MetaBody
    from v2 import pipeline
    from v2.runtime.spawn import spawn

    root = Path(root)
    cfg_dir = root / "v2/config"; art_dir = root / "v2/artifacts"
    cfg = load_config(cfg_dir)
    bodies = cfg.get("bodies") or []

    # C2：隔离重生成并逐字节比对外部产物
    c2: dict[str, dict[str, Any]] = {}
    tmp = Path(tempfile.mkdtemp(prefix="six-ev-"))
    try:
        fresh = tmp / "artifacts"
        definitions = {b["id"]: assemble(b, None) for b in bodies}
        pipeline.generate(cfg, definitions, fresh, meta=MetaBody(resolver=None, declared_streams={s.get("name") for s in cfg.get("streams", []) if isinstance(s, dict)}))
        for b in bodies:
            bid = b["id"]
            rows = {}
            for suffix in ("generated.txt", "generated.py"):
                f1, f2 = art_dir / f"{bid}.{suffix}", fresh / f"{bid}.{suffix}"
                h1, h2 = _sha(f1), _sha(f2)
                rows[suffix] = {"exists": f1.exists(), "match": bool(h1 and h2 and h1 == h2), "hash": h1}
            c2[bid] = {"ok": all(v["match"] for v in rows.values()), "files": rows}
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)

    # 真实运行：spawn 过三层结界 + 事件循环 + 快照恢复
    now = [100.0]
    rt = spawn(clock=lambda: now[0], config_dir=cfg_dir, artifacts_dir=art_dir)
    engine = rt["engine"]
    # 工作台统一体（设计器/注册表）由 Workbench 作为定义 API 宿主绑定，并各驱动一次真实命令事件
    try:
        from v2.workbench import Workbench
        _wb = Workbench(cfg_dir, art_dir, meta=rt["meta"], runtime=rt)
        _wb.designer_dispatch("render")
        _wb.registry_dispatch("snapshot")
    except Exception:
        pass
    life = rt.get("life_gate") or {}
    life_bodies = life.get("bodies") or {}
    for _ in range(40):
        now[0] += 1.0
        try:
            engine.step()
        except Exception:
            break
    counters = dict(getattr(engine, "counters", {}) or {})
    snap = engine.snapshot()
    before = {bid: json.dumps(getattr(body, "state", {}), sort_keys=True, ensure_ascii=False) for bid, body in engine.bodies.items()}
    # 破坏状态后恢复，验证快照字节一致
    for body in engine.bodies.values():
        body.state = {"__tampered__": True}
    engine.restore()
    after = {bid: json.dumps(getattr(body, "state", {}), sort_keys=True, ensure_ascii=False) for bid, body in engine.bodies.items()}

    out_rows: dict[str, Any] = {}
    for b in bodies:
        bid = b["id"]
        py = art_dir / f"{bid}.generated.py"
        c1_ok = py.exists() and "# GENERATED - DO NOT EDIT" in py.read_text(encoding="utf-8", errors="ignore") and "# hash: sha256:" in py.read_text(encoding="utf-8", errors="ignore")
        lb = life_bodies.get(bid) or {}
        c3_ok = bool(lb.get("ok")) and bool((rt.get("life_gate") or {}).get("ok"))
        cnt = counters.get(bid) or {}
        st = getattr(engine.bodies.get(bid), "state", None)
        c4_ok = bool(cnt.get("in", 0) > 0 or cnt.get("out", 0) > 0 or (isinstance(st, dict) and bool(st)))
        c5_ok = before.get(bid) == after.get(bid) and any(s.get("body_id") == bid for s in snap)
        c6_ok = bool((lb.get("checks") or {}).get("T5", False))
        six = {"C1_产物存在": bool(c1_ok), "C2_哈希一致": bool(c2.get(bid, {}).get("ok")),
               "C3_测试通过": c3_ok, "C4_端到端": c4_ok, "C5_快照恢复": c5_ok, "C6_删除检验": c6_ok}
        out_rows[bid] = {"six": six, "done": all(six.values()), "detail": {
            "artifact_hash": (c2.get(bid) or {}).get("files", {}).get("generated.txt", {}).get("hash"),
            "counters": cnt, "life_checks": (lb.get("checks") or {}), "snapshot_ok": c5_ok,
            "reasons": [k for k, v in six.items() if not v]}}
    return {"schema": "six.evidence.v1", "generated_at_unix": time.time(), "source": "real_system_checks",
            "life_gate_ok": bool((rt.get("life_gate") or {}).get("ok")), "bodies": out_rows}


def main() -> int:
    res = collect(ROOT)
    p = ROOT / "v2/evidence/six-evidence.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"bodies": len(res["bodies"]), "done": sum(1 for r in res["bodies"].values() if r["done"])}, ensure_ascii=False))
    return 0 if all(r["done"] for r in res["bodies"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
