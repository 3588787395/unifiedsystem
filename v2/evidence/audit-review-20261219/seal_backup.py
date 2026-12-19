#!/usr/bin/env python3
"""封存审核符合要求的进步（进度档案，不写 v2/locks，不构成治理审批）。"""
from __future__ import annotations
import hashlib, json, subprocess, datetime
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[3]
SP = HERE/"SEALED-PROGRESS"
SP.mkdir(exist_ok=True)
LABEL = "r4-20261219"
ARCHIVE = SP/f"unifiedsystem-progress-{LABEL}.tar.gz"
includes = [
  "v2/spec.md","v2/docs","v2/ui","v2/meta","v2/terminal","v2/core","v2/seal","v2/engine",
  "v2/resources","v2/runtime","v2/config","v2/artifacts","v2/tests","v2/cli.py","v2/pipeline.py","v2/tools/loc.py",
  "v2/evidence/audit-review-20261219/build_audit.py",
  "v2/evidence/audit-review-20261219/requirements.json",
  "v2/evidence/audit-review-20261219/progress.json",
  "v2/evidence/audit-review-20261219/nonconformance.json",
  "v2/evidence/audit-review-20261219/AUDIT-REVIEW-R4.html",
  "v2/evidence/audit-review-20261219/check_audit.py",
  "v2/evidence/audit-review-20261219/check_audit.log",
  "v2/evidence/audit-review-20261219/raw/sources.json",
  "v2/evidence/audit-review-20261219/raw/audit-matrix.png",
  "v2/evidence/stage2/lead-20261219-r4",
]
def sha(p: Path)->str: return hashlib.sha256(p.read_bytes()).hexdigest()
files=[]
for inc in includes:
    p=ROOT/inc
    if p.is_dir():
        files += [f for f in sorted(p.rglob("*")) if f.is_file() and "__pycache__" not in f.parts and f.suffix not in (".pyc",)]
    elif p.exists(): files.append(p)
files=sorted(set(files))
rel=[str(f.relative_to(ROOT)).replace("\\","/") for f in files]
# tar relative paths from repo root
subprocess.run(["tar","--sort=name","--mtime=2026-12-19 00:00:00 UTC","--owner=0","--group=0","--numeric-owner","-czf",str(ARCHIVE),"-C",str(ROOT),*rel],check=True)
manifest = {
  "backup_id": f"PROGRESS-BACKUP-{LABEL}",
  "created_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
  "scope": "审核符合要求的阶段2实现/规范/测试/审核包/证据日志快照（进度档案）",
  "not_a_governance_lock": True,
  "note": "本封存为进度备份，不写入 v2/locks/seal.lock.json，不代表人类审批或锁启用；历史备份只增不改。",
  "archive": str(ARCHIVE.relative_to(ROOT)),
  "archive_bytes": ARCHIVE.stat().st_size,
  "archive_sha256": sha(ARCHIVE),
  "file_count": len(files),
  "files": [{"path": r, "sha256": sha(ROOT/r), "bytes": (ROOT/r).stat().st_size} for r in rel],
}
(SP/"SEAL-MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
(SP/"ARCHIVE.sha256").write_text(f"{manifest['archive_sha256']}  {ARCHIVE.name}\n", encoding="utf-8")
(SP/"RESTORE.md").write_text(f"""# 封存备份恢复说明（{manifest['backup_id']}）

- 归档：`{ARCHIVE.name}`（{manifest['archive_bytes']} B）
- sha256：`{manifest['archive_sha256']}`
- 覆盖：实现/规范/测试/审核包草稿/证据日志共 {len(files)} 文件（见 `SEAL-MANIFEST.json`）。

## 校验

```bash
cd /home/user/Doubao/chats/38461119290187010/unifiedsystem
sha256sum -c v2/evidence/audit-review-20261219/SEALED-PROGRESS/ARCHIVE.sha256
```

## 恢复（在临时目录演练，不覆盖当前工作树）

```bash
mkdir -p /tmp/restore-{LABEL} && tar -xzf v2/evidence/audit-review-20261219/SEALED-PROGRESS/{ARCHIVE.name} -C /tmp/restore-{LABEL}
cd /tmp/restore-{LABEL} && python3 -m pytest v2/tests/test_protocol_visual.py -q
```

- 本备份是**进度档案**：不修改 `v2/locks/seal.lock.json`、不写入 `PENDING-APPROVALS.json`、不代表人类审批或锁启用。
""", encoding="utf-8")
html = f"""<div class="okbox" style="border:1px solid #1f6f43;background:#0e2419;padding:10px 12px;border-radius:8px">
<b>已封存：</b>{manifest['backup_id']} · 归档 <code>{ARCHIVE.name}</code>（{manifest['archive_bytes']} B）· 文件数 {len(files)} · sha256 <code>{manifest['archive_sha256']}</code><br>
清单：<code>SEALED-PROGRESS/SEAL-MANIFEST.json</code> · 校验：<code>SEALED-PROGRESS/ARCHIVE.sha256</code> · 恢复：<code>SEALED-PROGRESS/RESTORE.md</code><br>
<span style="color:#a9c4e8;font-size:12px">性质：符合要求进步的进度封存备份（非治理锁；未写 v2/locks，未伪造审批、未执行 seal；待 reviewer 复核）。</span></div>"""
(SP/"backup-status.html").write_text(html, encoding="utf-8")
print(json.dumps({"archive":manifest["archive"],"bytes":manifest["archive_bytes"],"sha256":manifest["archive_sha256"],"files":len(files)},ensure_ascii=False))
