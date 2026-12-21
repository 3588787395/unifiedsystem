"""R50 P1-6：逐轮四件归档（tar.gz + SEAL-MANIFEST.json + ARCHIVE.sha256 + RESTORE.md）。

只读快照，不审批、不上锁、不改 seal.lock；归档前后计算 seal.lock sha256 必须一致。
用法: python3 v2/tools/progress_archive.py --round r50 --ref stable-candidate-r50
      python3 v2/tools/progress_archive.py --round r50 --worktree
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import subprocess
import tarfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent
OUT_ROOT = ROOT / "evidence" / "progress-archives"
EXCLUDE_PREFIXES = ("v2/evidence/progress-archives/",)
SKIP_SUFFIXES = (".tar.gz", ".tgz", ".zip", ".webm", ".mp4", ".png", ".jpg", ".jpeg", ".pyc")
MAX_FILE_BYTES = 256 * 1024


def _git(args: list[str]) -> bytes:
    return subprocess.run(["git", *args], cwd=str(REPO), check=True, capture_output=True).stdout


def _worktree_files() -> list[str]:
    out = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = "v2/" + p.relative_to(ROOT).as_posix()
        if "__pycache__" in p.parts or any(rel.startswith(x) for x in EXCLUDE_PREFIXES):
            continue
        out.append(rel)
    return out


def _snapshot(ref: str | None) -> tuple[list[tuple[str, bytes]], str]:
    if ref is None:
        files = []
        for rel in _worktree_files():
            data = (REPO / rel).read_bytes()
            files.append((rel, data))
        return files, "WORKTREE"
    commit = _git(["rev-parse", ref]).decode().strip()
    # 单次 git archive 取快照，避免逐文件 git show 造成 O(N) 子进程开销
    raw = _git(["archive", "--format=tar", commit, "--", "v2"])
    files: list[tuple[str, bytes]] = []
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as tf:
        for member in tf.getmembers():
            rel = member.name
            if not member.isfile() or any(rel.startswith(x) for x in EXCLUDE_PREFIXES):
                continue
            fh = tf.extractfile(member)
            if fh is not None:
                files.append((rel, fh.read()))
    files.sort(key=lambda x: x[0])
    return files, commit


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", required=True)
    ap.add_argument("--ref", default=None)
    ap.add_argument("--worktree", action="store_true")
    ap.add_argument("--out-root", default=str(OUT_ROOT))
    ns = ap.parse_args(argv)
    if not ns.worktree and not ns.ref:
        ap.error("必须指定 --ref 或 --worktree")
    out_dir = Path(ns.out_root) / ns.round
    out_dir.mkdir(parents=True, exist_ok=True)
    files, source = _snapshot(None if ns.worktree else ns.ref)
    selected: list[tuple[str, bytes]] = []
    skipped_large: list[str] = []
    for rel, data in files:
        if rel.endswith(SKIP_SUFFIXES) or len(data) > MAX_FILE_BYTES:
            skipped_large.append(rel)
            continue
        selected.append((rel, data))
    seal_before = hashlib.sha256((ROOT / "locks" / "seal.lock.json").read_bytes()).hexdigest() if (ROOT / "locks" / "seal.lock.json").exists() else None
    tar_name = f"unifiedsystem-{ns.round}-progress.tar.gz"
    tar_path = out_dir / tar_name
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz", compresslevel=9) as tf:
        for rel, data in selected:
            ti = tarfile.TarInfo(f"unifiedsystem/{rel}")
            ti.size = len(data)
            ti.mtime = 0
            ti.mode = 0o644
            ti.uid = ti.gid = 0
            ti.uname = ti.gname = "root"
            tf.addfile(ti, io.BytesIO(data))
    tar_bytes = buf.getvalue()
    tar_path.write_bytes(tar_bytes)
    seal_after = hashlib.sha256((ROOT / "locks" / "seal.lock.json").read_bytes()).hexdigest() if (ROOT / "locks" / "seal.lock.json").exists() else None
    if seal_before != seal_after:
        raise SystemExit("归档改变了 seal.lock，拒绝完成")
    tar_sha = hashlib.sha256(tar_bytes).hexdigest()
    manifest_sha = hashlib.sha256()
    for rel, data in selected:
        manifest_sha.update(rel.encode() + b"\0" + hashlib.sha256(data).hexdigest().encode() + b"\n")
    tz = timezone(timedelta(hours=8))
    manifest = {
        "schema": "v2.progress-archive.v1",
        "round": ns.round,
        "source_ref": ns.ref if ns.ref else "WORKTREE",
        "resolved_commit": source,
        "created_at": datetime.now(tz).isoformat(timespec="seconds"),
        "archive": tar_name,
        "archive_bytes": len(tar_bytes),
        "archive_sha256": tar_sha,
        "files": len(selected),
        "source_files_total": len(files),
        "skipped_binary_or_large": len(skipped_large),
        "files_manifest_sha256": manifest_sha.hexdigest(),
        "seal_lock_path": "v2/locks/seal.lock.json",
        "seal_lock_sha256_before": seal_before,
        "seal_lock_sha256_after": seal_after,
        "seal_lock_unchanged": seal_before == seal_after,
        "mutated_approvals_or_seal": False,
        "scope_note": "只读进度归档：不写入/不替代 seal.lock，不构成审批或稳定版放行；二进制/超大证据仅登记不打包。",
    }
    (out_dir / "SEAL-MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "ARCHIVE.sha256").write_text(f"{tar_sha}  {tar_name}\n{hashlib.sha256((out_dir / 'SEAL-MANIFEST.json').read_bytes()).hexdigest()}  SEAL-MANIFEST.json\n", encoding="utf-8")
    (out_dir / "RESTORE.md").write_text(
        f"# {ns.round} 只读进度归档恢复说明\n\n"
        f"- 归档：`{tar_name}`（{len(tar_bytes)} 字节，{len(selected)} 个文本/源码文件）\n"
        f"- 来源：`{manifest['source_ref']}` → `{source}`\n"
        f"- 锁哈希：归档前后 `{seal_before}` 一致（未审批、未上锁）\n\n"
        "## 恢复\n\n"
        "```bash\n"
        f"sha256sum -c ARCHIVE.sha256\nmkdir -p /tmp/{ns.round}-restore && tar xzf {tar_name} -C /tmp/{ns.round}-restore\n```\n\n"
        "归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。\n",
        encoding="utf-8",
    )
    for name in (tar_name, "SEAL-MANIFEST.json", "ARCHIVE.sha256", "RESTORE.md"):
        os.chmod(out_dir / name, 0o444)
    print(json.dumps({"ok": True, "round": ns.round, "dir": str(out_dir), "files": len(selected), "bytes": len(tar_bytes), "sha256": tar_sha}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
