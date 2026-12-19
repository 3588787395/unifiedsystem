#!/usr/bin/env python3
"""先测后开发门禁（REQ-09 / NC-07）：测试 mtime ≤ 实现 mtime + sha256 留档。

用法：
  record --pair test:impl [--pair ...] [--output FILE]  记录一对测试/实现文件的 sha256/mtime
  check [--manifest FILE]                               校验（CI/提交门禁）；违反则 exit 1 并定位
  check --pair test:impl                                 临时对校验（用于演练拒绝）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST = ROOT / "v2/tests/test-first-manifest.json"


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build_entries(pairs: list[dict[str, str]]) -> list[dict[str, Any]]:
    out = []
    for pair in pairs:
        test, impl = Path(pair["test"]), Path(pair["impl"])
        ts, ims = test.stat(), impl.stat()
        def _rel(path: Path) -> str:
            try:
                return path.resolve().relative_to(ROOT).as_posix()
            except Exception:
                return str(path)
        out.append({
            "test": _rel(test), "impl": _rel(impl),
            "test_sha256": _sha(Path(str(test)) if Path(str(test)).is_absolute() else ROOT / str(test)),
            "impl_sha256": _sha(Path(str(impl)) if Path(str(impl)).is_absolute() else ROOT / str(impl)),
            "test_mtime_ns": ts.st_mtime_ns, "impl_mtime_ns": ims.st_mtime_ns,
            "order_ok_at_record": ts.st_mtime_ns <= ims.st_mtime_ns,
        })
    return out


def check_manifest(record_path: Path | str | None = DEFAULT_MANIFEST,
                   entries: list[dict[str, Any]] | None = None,
                   recorded: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    if entries is None:
        p = Path(record_path) if record_path is not None else DEFAULT_MANIFEST
        if not p.exists():
            return {"ok": False, "violations": [{"test": str(p), "impl": "", "reason": "manifest 缺失"}], "checked": 0}
        entries = json.loads(p.read_text(encoding="utf-8")).get("entries") or []
    if recorded is not None:
        by_test = {e["test"]: e for e in recorded}
        entries = [{"test": e["test"], "impl": e["impl"], "test_sha256": e.get("test_sha256"), "impl_sha256": e.get("impl_sha256")} for e in entries]
        entries = [by_test[e["test"]] for e in entries]
    violations = []
    checked = 0
    for e in entries:
        test, impl = Path(e["test"]), Path(e["impl"])
        if not test.is_absolute():
            test = ROOT / test
        if not impl.is_absolute():
            impl = ROOT / impl
        if not test.exists() or not impl.exists():
            violations.append({"test": e["test"], "impl": e["impl"], "reason": "文件缺失"})
            continue
        actual_test_sha, actual_impl_sha = _sha(test), _sha(impl)
        test_mtime, impl_mtime = test.stat().st_mtime_ns, impl.stat().st_mtime_ns
        checked += 1
        if e.get("test_sha256") and actual_test_sha != e["test_sha256"]:
            violations.append({"test": e["test"], "impl": e["impl"],
                               "reason": f"test sha256 与留档不一致（测试已变更，须重新按先测后开发流程 record）: {actual_test_sha[:12]} != {e['test_sha256'][:12]}"})
        if e.get("impl_sha256") and actual_impl_sha != e["impl_sha256"]:
            violations.append({"test": e["test"], "impl": e["impl"],
                               "reason": f"impl sha256 与留档不一致（实现已变更，须先改测试并重新 record）: {actual_impl_sha[:12]} != {e['impl_sha256'][:12]}"})
        # 只有文件自留档后发生变化时，当前 mtime 才可信且必须满足先测顺序；
        # git checkout 会重写 mtime 且顺序不稳定，因此哈希与留档一致时以 order_ok_at_record 为准。
        unchanged = (not e.get("test_sha256") or actual_test_sha == e["test_sha256"]) and \
                    (not e.get("impl_sha256") or actual_impl_sha == e["impl_sha256"])
        if unchanged:
            if e.get("order_ok_at_record") is False:
                violations.append({"test": e["test"], "impl": e["impl"],
                                   "reason": "违反先测顺序 mtime（留档时 order_ok_at_record=false）"})
        elif test_mtime > impl_mtime:
            violations.append({"test": e["test"], "impl": e["impl"],
                               "reason": f"违反先测顺序 mtime: test({test_mtime}) > impl({impl_mtime})"})
    return {"ok": not violations, "checked": checked, "violations": violations, "entries": entries}


def record(pairs: list[dict[str, str]], output: Path) -> dict[str, Any]:
    entries = build_entries(pairs)
    out = {"generated_at": time.time(), "rule": "test mtime_ns <= impl mtime_ns 且双方 sha256 留档；违反由 check 拒绝并定位",
           "entries": entries, "ok_at_record": all(e["order_ok_at_record"] for e in entries)}
    output.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def _parse_pairs(items: list[str]) -> list[dict[str, str]]:
    out = []
    for item in items:
        if ":" not in item:
            raise SystemExit(f"pair 必须是 test:impl: {item}")
        test, impl = item.split(":", 1)
        out.append({"test": str((ROOT / test).resolve()) if not Path(test).is_absolute() else test,
                    "impl": str((ROOT / impl).resolve()) if not Path(impl).is_absolute() else impl})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("record"); pr.add_argument("--pair", action="append", required=True); pr.add_argument("--output", default=str(DEFAULT_MANIFEST))
    pc = sub.add_parser("check"); pc.add_argument("--manifest", default=str(DEFAULT_MANIFEST)); pc.add_argument("--pair", action="append", default=[])
    a = ap.parse_args(argv)
    if a.cmd == "record":
        res = record(_parse_pairs(a.pair), Path(a.output))
        print(json.dumps({"ok": res["ok_at_record"], "entries": len(res["entries"]), "output": a.output}, ensure_ascii=False))
        return 0 if res["ok_at_record"] else 1
    if a.pair:
        res = check_manifest(entries=build_entries(_parse_pairs(a.pair)))
    else:
        res = check_manifest(a.manifest)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
