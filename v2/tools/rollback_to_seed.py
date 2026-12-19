#!/usr/bin/env python3
"""阶段 4 自举失败回种子脚本：真实产物树快照 + 逐文件回滚 + 哈希验收。

用法：
  snapshot <config_dir> <artifacts_dir> <snapshot_dir>
  rollback <config_dir> <artifacts_dir> <snapshot_dir> [--verify-json FILE]

种子态 = snapshot 目录里保存的 config + artifacts 及 manifest.json（逐文件 sha256/size）。
rollback 删除产物树中多余文件、恢复缺失/被改文件，最后逐文件比对哈希；不一致则退出 1。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tree_files(root: Path) -> dict[str, str]:
    if not root.exists():
        return {}
    return {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob("*")) if p.is_file()}


def snapshot(config_dir: Path, artifacts_dir: Path, snapshot_dir: Path) -> dict[str, Any]:
    if snapshot_dir.exists():
        shutil.rmtree(snapshot_dir)
    snapshot_dir.mkdir(parents=True)
    shutil.copytree(config_dir, snapshot_dir / "config")
    shutil.copytree(artifacts_dir, snapshot_dir / "artifacts")
    manifest = {"config": tree_files(snapshot_dir / "config"), "artifacts": tree_files(snapshot_dir / "artifacts")}
    manifest["root_digest"] = hashlib.sha256(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    (snapshot_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def _restore_tree(src: Path, dst: Path) -> dict[str, Any]:
    removed = []
    if dst.exists():
        src_rel = {p.relative_to(src).as_posix() for p in src.rglob("*") if p.is_file()}
        for p in sorted(dst.rglob("*")):
            if p.is_file() and p.relative_to(dst).as_posix() not in src_rel:
                removed.append(p.relative_to(dst).as_posix()); p.unlink()
        for p in sorted(dst.rglob("*"), reverse=True):
            if p.is_dir() and not any(p.iterdir()):
                p.rmdir()
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dst, dirs_exist_ok=True)
    return {"removed_extra": removed}


def rollback(config_dir: Path, artifacts_dir: Path, snapshot_dir: Path) -> dict[str, Any]:
    manifest = json.loads((snapshot_dir / "manifest.json").read_text(encoding="utf-8"))
    r1 = _restore_tree(snapshot_dir / "config", config_dir)
    r2 = _restore_tree(snapshot_dir / "artifacts", artifacts_dir)
    actual = {"config": tree_files(config_dir), "artifacts": tree_files(artifacts_dir)}
    mismatches = []
    for part in ("config", "artifacts"):
        expected = manifest[part]
        for rel in sorted(set(expected) | set(actual[part])):
            if expected.get(rel) != actual[part].get(rel):
                mismatches.append({"part": part, "file": rel, "expected": expected.get(rel), "actual": actual[part].get(rel)})
    root_manifest = {"config": actual["config"], "artifacts": actual["artifacts"]}
    root_digest = hashlib.sha256(json.dumps(root_manifest, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"ok": not mismatches and root_digest == manifest["root_digest"], "mismatches": mismatches,
            "restored_config_files": len(actual["config"]), "restored_artifact_files": len(actual["artifacts"]),
            "removed": {**r1, **r2} if False else {"config": r1["removed_extra"], "artifacts": r2["removed_extra"]},
            "manifest_root_digest": manifest["root_digest"], "actual_root_digest": root_digest,
            "tree_identical_to_seed": actual["config"] == manifest["config"] and actual["artifacts"] == manifest["artifacts"]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("snapshot", "rollback"):
        p = sub.add_parser(name)
        p.add_argument("config_dir"); p.add_argument("artifacts_dir"); p.add_argument("snapshot_dir")
        p.add_argument("--verify-json")
    a = ap.parse_args(argv)
    cfg, art, snap = Path(a.config_dir), Path(a.artifacts_dir), Path(a.snapshot_dir)
    res = snapshot(cfg, art, snap) if a.cmd == "snapshot" else rollback(cfg, art, snap)
    if a.cmd == "rollback":
        res["ok"] = bool(res["ok"])
        if a.verify_json:
            Path(a.verify_json).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if (a.cmd == "snapshot" or res.get("ok")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
