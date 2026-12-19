#!/usr/bin/env python3
"""阶段 4 独立自举与真实回滚证据：20 个独立子进程再生交叉验证 + 真实产物树回滚。

验收（VERDICT-53 P0-4）：
  B1 种子渲染 L1；B2 L1 再生；B3 N=20 独立子进程再生行为等价（哈希/行为输出逐字节一致）；
  B4 schema S 自描述并拒绝非法配置；引擎不参与（子进程阻断 v2.engine 导入）；
  自举失败回种子：在临时真实产物树篡改/删除/新增文件后 rollback，逐文件哈希与种子一致。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from v2.tools.rollback_to_seed import rollback, snapshot as snap_tree

EVID = ROOT / "v2/evidence/stage4"
N = 20


def main() -> int:
    EVID.mkdir(parents=True, exist_ok=True)
    probe = ROOT / "v2/tools/bootstrap_probe.py"
    rounds = []
    canon = []
    for i in range(N):
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = str(i)  # 每轮不同哈希种子，验证确定性产物不依赖进程哈希
        cp = subprocess.run([sys.executable, "-X", "utf8", str(probe)], cwd=str(ROOT), capture_output=True, text=True, env=env, timeout=180)
        try:
            row = json.loads(cp.stdout.strip().splitlines()[-1]) if cp.stdout.strip() else {}
        except Exception:
            row = {}
        canon.append({"round": i, "exit": cp.returncode, "hash_seed": i,
                      "l1_all_sha256": row.get("L1_all_artifacts_sha256"),
                      "behaviors_sha256": row.get("behaviors_sha256"),
                      "schema_sha256": (row.get("schema_S") or {}).get("schema_sha256"),
                      "engine_participates": row.get("engine_participates"),
                      "engine_import_attempts": row.get("engine_import_attempts")})
        rounds.append(row)
    l1_hashes = [r["l1_all_sha256"] for r in canon]
    beh_hashes = [r["behaviors_sha256"] for r in canon]
    schema_hashes = [r["schema_sha256"] for r in canon]
    exits_ok = all(c["exit"] == 0 for c in canon)
    n20_equal = exits_ok and len(set(l1_hashes)) == 1 and len(set(beh_hashes)) == 1 and len(set(schema_hashes)) == 1 and len(canon) == N
    engine_absent = all(c["engine_participates"] is False for c in canon)
    # 行为逐 kind 一致（跨 20 轮）
    per_body_equal = True
    if rounds and rounds[0].get("behavior"):
        for bid in rounds[0]["behavior"]:
            vals = {json.dumps((rounds[i].get("behavior") or {}).get(bid), sort_keys=True, separators=(",", ":")) for i in range(len(rounds))}
            if len(vals) != 1:
                per_body_equal = False
    # 真实产物树回滚：种子态快照 → 模拟自举失败（篡改/删除/多写/配置体被改）→ rollback_to_seed → 逐文件哈希一致
    tmp = Path(tempfile.mkdtemp(prefix="stage4-rollback-"))
    try:
        cfg, art, snap = tmp / "config", tmp / "artifacts", tmp / "seed-snapshot"
        shutil.copytree(ROOT / "v2/config", cfg)
        shutil.copytree(ROOT / "v2/artifacts", art)
        manifest = snap_tree(cfg, art, snap)
        # 模拟自举失败产物树
        first_py = sorted(art.glob("*.generated.py"))[0]
        first_py.write_text(first_py.read_text(encoding="utf-8") + "\n# corrupted by failed bootstrap\n", encoding="utf-8")
        removed_file = sorted(art.glob("*.generated.txt"))[0]
        removed_rel = removed_file.relative_to(art).as_posix(); removed_file.unlink()
        stray = art / "failed.bootstrap.generated.py"; stray.write_text("# stray\n", encoding="utf-8")
        body_file = sorted(cfg.glob("bodies/*/body.yaml"))[0]
        body_file.write_text(body_file.read_text(encoding="utf-8") + "\n# broken\n", encoding="utf-8")
        # 调 CLI 实际回滚（不是进程内模拟）
        verify_json = tmp / "rollback-verify.json"
        cp = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "v2/tools/rollback_to_seed.py"), "rollback", str(cfg), str(art), str(snap), "--verify-json", str(verify_json)],
                            cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        rb = json.loads(verify_json.read_text(encoding="utf-8")) if verify_json.exists() else {"ok": False, "stdout": cp.stdout, "stderr": cp.stderr}
        # 独立复核（不经 rollback 脚本的 tree_files 结果）：重新扫描逐文件哈希
        now_cfg = {p.relative_to(cfg).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(cfg.rglob("*")) if p.is_file()}
        now_art = {p.relative_to(art).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(art.rglob("*")) if p.is_file()}
        independent_equal = now_cfg == manifest["config"] and now_art == manifest["artifacts"]
        rollback_ok = bool(cp.returncode == 0 and rb.get("ok") and rb.get("tree_identical_to_seed") and independent_equal
                           and removed_rel in now_art and "failed.bootstrap.generated.py" not in now_art)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    summary = {
        "B1_seed_to_L1": bool(rounds and rounds[0].get("seed_l1") and len(rounds[0].get("l1") or {}) >= 14),
        "B2_L1_regen_equal": all(r.get("l1_regen_equal") for r in rounds),
        "B3_n": N, "B3_independent_subprocesses": len(canon),
        "B3_all_l1_hashes_equal": len(set(l1_hashes)) == 1,
        "B3_all_behavior_hashes_equal": len(set(beh_hashes)) == 1,
        "B3_all_schema_hashes_equal": len(set(schema_hashes)) == 1,
        "B3_behavior_per_body_equal": per_body_equal,
        "B4_schema_self_describe": bool(rounds and all((r.get("schema_S") or {}).get("validates_self") and (r.get("schema_S") or {}).get("rejects_invalid") for r in rounds)),
        "runtime_load_all_ok": bool(rounds and all((r.get("runtime_load") or {}).get("all_ok") for r in rounds)),
        "engine_participates": not engine_absent, "engine_blocked_imports": sum(len(c.get("engine_import_attempts") or []) for c in canon),
        "rollback_ok": rollback_ok, "rollback_tree_identical": independent_equal,
        "rollback_evidence": {k: v for k, v in rb.items() if k not in ("stdout", "stderr")},
        "L1_all_artifacts_sha256": l1_hashes[0] if l1_hashes else None,
        "behaviors_sha256": beh_hashes[0] if beh_hashes else None,
        "schema_sha256": schema_hashes[0] if schema_hashes else None,
        "per_body_behavior": (rounds[0].get("behavior") if rounds else {}),
        "canonical_rounds": canon,
    }
    summary["all_ok"] = bool(summary["B1_seed_to_L1"] and summary["B2_L1_regen_equal"] and n20_equal and per_body_equal
                             and summary["B4_schema_self_describe"] and summary.get("runtime_load_all_ok") and engine_absent and rollback_ok)
    out = {"generated_at": time.time(), "summary": summary, "rounds": [{"round": i, "l1_bodies": len(r.get("l1") or {}),
            "schema_ok": (r.get("schema_S") or {}).get("validates_self"), "engine_participates": r.get("engine_participates")} for i, r in enumerate(rounds)]}
    (EVID / "independent-bootstrap-rollback.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("B1_seed_to_L1", "B2_L1_regen_equal", "B3_n", "B3_all_l1_hashes_equal",
          "B3_all_behavior_hashes_equal", "B3_behavior_per_body_equal", "B4_schema_self_describe", "runtime_load_all_ok", "engine_participates",
          "rollback_ok", "rollback_tree_identical", "L1_all_artifacts_sha256", "behaviors_sha256", "all_ok")}, ensure_ascii=False, indent=2))
    return 0 if summary["all_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
