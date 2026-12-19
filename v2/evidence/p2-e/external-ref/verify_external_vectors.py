#!/usr/bin/env python3
"""P2-e 外部独立参照验证器。

- 默认未提供 external-vectors.json 时如实输出 WAITING_EXTERNAL_INPUT，不生成占位黄金值；
- 提供外部向量时校验 schema/外部性声明，隔离临时目录子进程跑 13 生成体轨迹并逐条比对；
- 仅写 external-verification.json 报告，不修改实现/锁/审核结论。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
DEFAULT_VECTORS = HERE / "external-vectors.json"
OUT = HERE / "external-verification.json"
SUBJECT_RUNNER = ROOT / "v2/evidence/p2-e/second-oracle/subject_runner.py"
BODIES = ("tick_source", "delta.gen", "factor_calc", "src.signal", "exec.order",
          "factor.perf", "delay_feedback", "signal_pool", "materializer",
          "materializer.record", "dashboard_view", "sink.factor", "test.runner")
OPS = {"eq", "approx", "len_eq", "contains", "exists"}
ALLOWED_KINDS = {"external-third-party-implementation", "external-golden-dataset"}


def _sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def validate_vectors(doc: dict) -> tuple[list[str], str]:
    """返回 (errors, reject_status)。schema 不合法 -> REJECTED_INVALID_VECTORS；非外部声明 -> REJECTED_NOT_EXTERNAL。"""
    errs: list[str] = []
    if not isinstance(doc, dict):
        return ["vectors 根必须为 object"], "REJECTED_INVALID_VECTORS"
    if doc.get("schema_version") != "p2e.external-vectors.v1":
        errs.append("schema_version 必须为 p2e.external-vectors.v1")
    prov = doc.get("provider")
    if not isinstance(prov, dict):
        errs.append("缺少 provider 对象")
        prov = {}
    for k in ("name", "kind", "external_to_repo", "derived_from_repo", "provenance", "authors", "date"):
        if k not in prov:
            errs.append(f"provider 缺少 {k}")
    if prov.get("kind") not in ALLOWED_KINDS:
        errs.append(f"provider.kind 非法: {prov.get('kind')!r}")
    if prov.get("external_to_repo") is not True:
        errs.append("provider.external_to_repo 必须为 true")
    if prov.get("derived_from_repo") is not False:
        errs.append("provider.derived_from_repo 必须为 false")
    if not isinstance(prov.get("name"), str) or not prov.get("name"):
        errs.append("provider.name 必须非空")
    if not isinstance(prov.get("provenance"), str) or len(prov.get("provenance", "")) < 8:
        errs.append("provider.provenance 必须可核验且非空(>=8 字符)")
    authors = prov.get("authors")
    if not isinstance(authors, list) or not authors or not all(isinstance(a, str) and a.strip() for a in authors):
        errs.append("provider.authors 必须为非空字符串数组")
    else:
        joined = " ".join(authors).lower()
        if any(tag in joined for tag in ("mentor-agent", "independent-auditor", "lead")):
            return errs + ["provider.authors 含本项目内部角色标识，不是外部第三方"], "REJECTED_NOT_EXTERNAL"
    if not isinstance(prov.get("date"), str) or len(prov.get("date", "")) < 8:
        errs.append("provider.date 必须为可核验日期")
    if doc.get("inputs_id") != "t28+scenario-b.v1":
        errs.append("inputs_id 必须为 t28+scenario-b.v1")
    bodies = doc.get("bodies")
    if not isinstance(bodies, dict) or not bodies:
        errs.append("bodies 必须为非空对象")
        bodies = {}
    for body, spec in bodies.items():
        if body not in BODIES:
            errs.append(f"未知 body: {body}")
            continue
        if not isinstance(spec, dict) or not isinstance(spec.get("checks"), list) or not spec["checks"]:
            errs.append(f"{body}.checks 必须为非空数组")
            continue
        seen = set()
        for i, chk in enumerate(spec["checks"]):
            if not isinstance(chk, dict):
                errs.append(f"{body}.checks[{i}] 必须为 object"); continue
            for k in ("id", "path", "op", "expected"):
                if k not in chk:
                    errs.append(f"{body}.checks[{i}] 缺 {k}")
            cid = chk.get("id")
            if not isinstance(cid, str) or not cid:
                errs.append(f"{body}.checks[{i}].id 必须非空")
            elif cid in seen:
                errs.append(f"{body} check id 重复: {cid}")
            else:
                seen.add(cid)
            if not isinstance(chk.get("path"), str) or not chk.get("path"):
                errs.append(f"{body}.checks[{i}].path 必须非空")
            if chk.get("op") not in OPS:
                errs.append(f"{body}.checks[{i}].op 非法: {chk.get('op')!r}")
            if "tolerance" in chk and (not isinstance(chk["tolerance"], (int, float)) or isinstance(chk["tolerance"], bool) or chk["tolerance"] <= 0):
                errs.append(f"{body}.checks[{i}].tolerance 必须为正数")
    return errs, ("REJECTED_INVALID_VECTORS" if errs else "")


def _resolve(obj, path: str):
    cur = obj
    for part in path.split("."):
        if isinstance(cur, list):
            idx = int(part)
            if idx < 0 or idx >= len(cur):
                raise IndexError(f"index {idx} out of range")
            cur = cur[idx]
        elif isinstance(cur, dict):
            if part not in cur:
                raise KeyError(f"key {part} missing")
            cur = cur[part]
        else:
            raise TypeError(f"cannot traverse {part!r} on {type(cur).__name__}")
    return cur


def _same(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    return a == b


def _check_one(actual_body, chk: dict) -> tuple[bool, dict]:
    try:
        actual = _resolve(actual_body, chk["path"])
        err = ""
    except Exception as exc:
        actual = None
        err = f"{type(exc).__name__}: {exc}"
    op = chk["op"]
    exp = chk["expected"]
    if err:
        ok = False
    elif op == "eq":
        ok = _same(actual, exp)
    elif op == "approx":
        tol = float(chk.get("tolerance", 1e-6))
        ok = isinstance(actual, (int, float)) and not isinstance(actual, bool) and abs(float(actual) - float(exp)) <= tol
    elif op == "len_eq":
        try:
            ok = len(actual) == exp
        except Exception:
            ok = False
    elif op == "contains":
        try:
            ok = exp in actual
        except Exception:
            ok = False
    elif op == "exists":
        ok = (actual is not None) == bool(exp)
    else:
        ok = False
    return ok, {"body": chk.get("_body"), "id": chk["id"], "path": chk["path"], "op": op,
                "expected": exp, "actual": actual, "ok": ok, "error": err}


def evaluate(vectors: dict, actual_doc: dict) -> dict:
    traces = actual_doc.get("traces") or {}
    mismatches = []
    checks_total = passed = 0
    bodies_checked = []
    for body, spec in vectors["bodies"].items():
        bodies_checked.append(body)
        actual_body = traces.get(body)
        for chk in spec["checks"]:
            c = dict(chk); c["_body"] = body
            checks_total += 1
            if actual_body is None:
                ok, row = False, {"body": body, "id": chk["id"], "path": chk["path"], "op": chk["op"],
                                  "expected": chk.get("expected"), "actual": None, "ok": False,
                                  "error": f"actual trace missing body {body}"}
            else:
                ok, row = _check_one(actual_body, c)
            if ok:
                passed += 1
            else:
                mismatches.append(row)
    return {"status": "OK" if not mismatches else "MISMATCH",
            "bodies_checked": sorted(bodies_checked), "bodies_checked_count": len(bodies_checked),
            "checks_total": checks_total, "passed": passed, "failed": len(mismatches),
            "mismatches": mismatches}


def run_external_subject(tag: str = "external_ref") -> tuple[dict, str]:
    td = tempfile.mkdtemp(prefix="p2e_external_ref_")
    out = Path(td) / "actual_external.json"; sink = Path(td) / "sink"
    cp = subprocess.run([sys.executable, "-X", "utf8", str(SUBJECT_RUNNER), "--tag", tag,
                         "--out", str(out), "--sink-dir", str(sink)],
                        cwd=str(SUBJECT_RUNNER.parent), capture_output=True, text=True,
                        encoding="utf-8", timeout=180, env={"PATH": "/opt/python3.12/bin:/usr/bin:/bin", "HOME": "/tmp",
                                                             "LANG": "C", "PYTHONHASHSEED": "123"})
    if cp.returncode != 0:
        raise RuntimeError(f"subject_runner failed rc={cp.returncode}: {cp.stderr[-500:]}")
    return json.loads(out.read_text(encoding="utf-8")), td


def build_report(vectors_path: Path | None = None, actual_path: Path | None = None) -> dict:
    vp = Path(vectors_path) if vectors_path else DEFAULT_VECTORS
    if not vp.exists():
        return {"status": "WAITING_EXTERNAL_INPUT", "ok": False, "vectors_path": str(vp),
                "message": "未提供外部独立参照向量；不生成占位黄金值，P2-e G1/G2 维持 open",
                "golden_placeholder_generated": False, "inputs_id": "t28+scenario-b.v1"}
    try:
        doc = json.loads(vp.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"status": "REJECTED_INVALID_VECTORS", "ok": False, "vectors_path": str(vp),
                "errors": [f"JSON 解析失败: {exc}"], "golden_placeholder_generated": False}
    errs, reject_status = validate_vectors(doc)
    if errs:
        return {"status": reject_status or "REJECTED_INVALID_VECTORS", "ok": False,
                "vectors_path": str(vp), "vectors_sha256": _sha_file(vp), "errors": errs,
                "golden_placeholder_generated": False}
    if actual_path:
        actual_doc = json.loads(Path(actual_path).read_text(encoding="utf-8"))
        actual_source = f"injected actual fixture: {actual_path}"
    else:
        actual_doc, _td = run_external_subject()
        actual_source = "isolated subprocess: subject_runner.py (PYTHONHASHSEED=123, clean env)"
    res = evaluate(doc, actual_doc)
    res.update({
        "ok": res["status"] == "OK",
        "vectors_path": str(vp),
        "vectors_sha256": _sha_file(vp),
        "provider": doc["provider"],
        "inputs_id": doc["inputs_id"],
        "actual_source": actual_source,
        "golden_placeholder_generated": False,
    })
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vectors", default=None)
    ap.add_argument("--actual", default=None, help="仅自检/判别测试用：注入实际轨迹 JSON")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args(argv)
    rep = build_report(Path(a.vectors) if a.vectors else None, Path(a.actual) if a.actual else None)
    if not a.no_write:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: rep.get(k) for k in ("status", "ok", "checks_total", "passed", "failed")}, ensure_ascii=False))
    # WAITING 是如实待外部输入，不算验证器失败；OK 成功；REJECTED/MISMATCH 非零
    return 0 if rep["status"] in ("OK", "WAITING_EXTERNAL_INPUT") else 1


if __name__ == "__main__":
    raise SystemExit(main())
