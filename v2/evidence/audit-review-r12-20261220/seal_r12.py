#!/usr/bin/env python3
"""§11.6 进度封存备份（R12）：只增不改；进度档案，非治理审批/不替代 seal.lock.json。"""
from __future__ import annotations
import tarfile, hashlib, json, time
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
OUT = ROOT / "v2/evidence/audit-review-r12-20261220"
BK = OUT / "SEALED-PROGRESS"
BK.mkdir(parents=True, exist_ok=True)
REV = ROOT / "v2/evidence/audit/reviewer-20261220-r12"

def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()

items: list[tuple[Path, str]] = []

def add(p: Path, rel: str | None = None):
    if p.exists() and p.is_file():
        items.append((p, rel or str(p.relative_to(ROOT))))

# 1) 复核方目录（台账/HTML/raw 日志/脚本），排除封存目录自身
for p in sorted(REV.rglob("*")):
    if p.is_file() and "SEALED-PROGRESS" not in p.parts:
        add(p, str(p.relative_to(ROOT)))

# 2) 裁决原件
add(ROOT / "v2/evidence/audit/VERDICT-54-r12-full-audit.md")

# 3) 规范 / 文档
add(ROOT / "v2/spec.md")
for p in sorted((ROOT / "v2/docs").glob("*.md")):
    add(p)

# 4) R12 关键证据原件（只读快照）
for rel in [
    "v2/evidence/r12/R12-REWORK-REPORT.md",
    "v2/evidence/stage3/live-deploy/live-deploy-evidence.json",
    "v2/evidence/stage4/independent-bootstrap-rollback.json",
    "v2/evidence/ci/r1-r7-result.json",
    "v2/evidence/h-wb/semantics-mapping.json",
    "v2/evidence/audit/T2-8-independence-reservation.md",
    "v2/tests/test-first-manifest.json",
]:
    add(ROOT / rel)

arc = BK / "unifiedsystem-r12-progress-20261220.tar.gz"
with tarfile.open(arc, "w:gz") as t:
    for src, rel in items:
        t.add(src, arcname=f"unifiedsystem/{rel}")

manifest = {
    "archive": str(arc.relative_to(ROOT)),
    "bytes": arc.stat().st_size,
    "sha256": sha(arc),
    "files": len(items),
    "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    "note": "进度封存备份（§11.6）：进度档案，不写入/不替代 v2/locks/seal.lock.json，不得当作治理审批或锁启用；历史备份只增不改。",
    "contents": [{"path": rel, "bytes": src.stat().st_size, "sha256": sha(src)} for src, rel in items],
}
(BK / "SEAL-MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
(BK / "ARCHIVE.sha256").write_text(f"{manifest['sha256']}  {arc.name}\n", encoding="utf-8")

restore = """# 恢复说明（R12 进度封存备份）

本目录是 **§11.6 进度档案备份**，不是治理审批，也不替代 `v2/locks/seal.lock.json`。

## 文件
- `unifiedsystem-r12-progress-20261220.tar.gz`：实现/规范/测试证据/审核包快照
- `SEAL-MANIFEST.json`：逐文件 sha256 清单
- `ARCHIVE.sha256`：归档包自身 sha256
- `RESTORE.md`：本文件

## 校验归档完整性
```sh
cd v2/evidence/audit-review-r12-20261220/SEALED-PROGRESS
sha256sum -c ARCHIVE.sha256
```
应输出 `unifiedsystem-r12-progress-20261220.tar.gz: OK`。

## 恢复
```sh
mkdir -p /tmp/r12-restore && tar -xzf unifiedsystem-r12-progress-20261220.tar.gz -C /tmp/r12-restore
# 逐文件核对：比对 SEAL-MANIFEST.json 中每条 path 的 sha256
```
恢复后文件相对路径以 `unifiedsystem/<v2/...>` 为前缀。

## 边界
- 本备份不写入、不替代 `v2/locks/seal.lock.json`；治理封存须人类书面审批闭环后按规范办理。
- 历史备份只增不改；本包不修改任何生产实现/配置/锁/审批单。
"""
(BK / "RESTORE.md").write_text(restore, encoding="utf-8")

print(json.dumps({k: manifest[k] for k in ("archive", "bytes", "sha256", "files")}, ensure_ascii=False, indent=2))
