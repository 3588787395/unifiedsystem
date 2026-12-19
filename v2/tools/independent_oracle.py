#!/usr/bin/env python3
"""P2-e 独立黄金向量校验器（stdlib-only，不导入生成器/legacy/loader）。

用途：由独立进程直接以 hashlib 对当前 15 份生成产物和四入口摘要做黄金向量比对，
       并做变异自检（篡改一个字节必须被发现），结果写入 evidence/p2-e/independent-oracle.json。
"""
from __future__ import annotations
import hashlib, json, sys, tempfile, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "v2/evidence/p2-e/golden-vectors.json"
ARTIFACTS = ROOT / "v2/artifacts"
FOUR = ROOT / "v2/evidence/stage4/T4-5-8-four-entry.json"
OUT = ROOT / "v2/evidence/p2-e/independent-oracle.json"


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def verify(golden_path: Path = GOLDEN, artifacts_dir: Path = ARTIFACTS, four_path: Path = FOUR) -> dict:
    g = json.loads(golden_path.read_text(encoding="utf-8"))
    problems = []
    rows = []
    for name, spec in sorted(g["generated_artifacts"].items()):
        p = artifacts_dir / name
        if not p.is_file():
            problems.append(f"missing generated artifact: {name}")
            rows.append({"name": name, "ok": False, "reason": "missing"})
            continue
        got = _sha(p)
        ok = got == spec["sha256"] and p.stat().st_size == spec["bytes"]
        if not ok:
            problems.append(f"hash/bytes mismatch: {name}")
        rows.append({"name": name, "ok": ok, "sha256": got})
    four = json.loads(four_path.read_text(encoding="utf-8")).get("four_entries", {})
    frows = []
    for entry, spec in sorted(g["four_entries"].items()):
        got = four.get(entry, {})
        ok = got.get("digest") == spec["digest"] and got.get("artifact_digest") == spec["artifact_digest"]
        if not ok:
            problems.append(f"four-entry digest mismatch: {entry}")
        frows.append({"entry": entry, "ok": ok, "digest": got.get("digest"), "artifact_digest": got.get("artifact_digest")})
    pids = {d.get("pid") for d in four.values() if isinstance(d, dict) and d.get("pid")}
    if len(pids) != len(g["four_entries"]):
        problems.append("four-entry pids are not unique")
    return {"ok": not problems, "schema": g.get("schema"), "generated_count": len(rows),
            "artifact_rows": rows, "four_entries": frows, "unique_pids": len(pids), "problems": problems,
            "oracle_imports_v2": False, "implementation": "stdlib hashlib golden comparison"}


def mutation_self_test() -> dict:
    """拷贝黄金表与一个真实产物到临时目录，翻转一个字节，验证 oracle 必须报错。"""
    g = json.loads(GOLDEN.read_text(encoding="utf-8"))
    name = next(iter(g["generated_artifacts"]))
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        tmp_art = td / "artifacts"; tmp_art.mkdir()
        src = ARTIFACTS / name
        dst = tmp_art / name
        data = bytearray(src.read_bytes()); data[0] ^= 0x01; dst.write_bytes(bytes(data))
        r = verify(GOLDEN, tmp_art, FOUR)
    return {"detected": (not r["ok"]) and any("mismatch" in x for x in r["problems"]), "mutated": name}


def main() -> int:
    r = verify()
    m = mutation_self_test()
    r["mutation_self_test"] = m
    r["ok"] = r["ok"] and m["detected"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(r, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": r["ok"], "generated_count": r["generated_count"], "mutation_detected": m["detected"]}, ensure_ascii=False))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())