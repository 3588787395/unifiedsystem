#!/usr/bin/env python3
"""最终版封存备份（含 reviewer 裁决与方案复审；进度档案，不写 v2/locks）。"""
from __future__ import annotations
import hashlib, json, subprocess, datetime
from pathlib import Path
HERE=Path(__file__).resolve().parent; ROOT=Path(__file__).resolve().parents[3]
SP=HERE/"SEALED-PROGRESS"; LABEL="r4-final-20261219"
ARCHIVE=SP/f"unifiedsystem-progress-{LABEL}.tar.gz"
includes=[
 "v2/__init__.py","v2/spec.md","v2/tasks.md","v2/checklist.md","v2/README.md","v2/docs","v2/seeds","v2/config","v2/config-unfolded","v2/ui","v2/meta","v2/terminal","v2/core","v2/seal","v2/engine","v2/resources","v2/runtime","v2/artifacts","v2/tests","v2/cli.py","v2/pipeline.py","v2/tools",
 "v2/evidence/audit-review-20261219/README.md",
 "v2/evidence/audit-review-20261219/build_audit.py",
 "v2/evidence/audit-review-20261219/check_audit.py",
 "v2/evidence/audit-review-20261219/check_audit.log",
 "v2/evidence/audit-review-20261219/AUDIT-REVIEW-R4.html",
 "v2/evidence/audit-review-20261219/requirements.json",
 "v2/evidence/audit-review-20261219/progress.json",
 "v2/evidence/audit-review-20261219/nonconformance.json",
 "v2/evidence/audit-review-20261219/reviewer-progress.json",
 "v2/evidence/audit-review-20261219/VERDICT-48-requirement-audit.md",
 "v2/evidence/audit-review-20261219/raw",
 "v2/evidence/stage2/lead-20261219-r4",
 "v2/evidence/audit/reviewer-20261219-r4",
]
def sha(p: Path)->str: return hashlib.sha256(p.read_bytes()).hexdigest()
files=[]
for inc in includes:
    p=ROOT/inc
    if p.is_dir(): files += [f for f in p.rglob("*") if f.is_file() and "__pycache__" not in f.parts and f.suffix not in (".pyc",)]
    elif p.exists(): files.append(p)
files=sorted(set(files), key=lambda x:str(x))
rel=[str(f.relative_to(ROOT)).replace("\\","/") for f in files]
subprocess.run(["tar","--sort=name","--mtime=2026-12-18 16:55:00 UTC","--owner=0","--group=0","--numeric-owner","-czf",str(ARCHIVE),"-C",str(ROOT),*rel],check=True)
m={
 "backup_id":f"PROGRESS-BACKUP-{LABEL}",
 "created_at":datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
 "scope":"r4 最终版（含 reviewer VERDICT-48 + reviewer-progress + 方案复审全部通过）进度封存快照",
 "not_a_governance_lock":True,
 "note":"进度档案；不写入 v2/locks/seal.lock.json，不代表人类审批或锁启用；历史备份只增不改。基线快照 b91c8a53…20dec5 保留不动。",
 "archive":str(ARCHIVE.relative_to(ROOT)),
 "archive_bytes":ARCHIVE.stat().st_size,
 "archive_sha256":sha(ARCHIVE),
 "file_count":len(files),
 "files":[{"path":r,"sha256":sha(ROOT/r),"bytes":(ROOT/r).stat().st_size} for r in rel],
}
(SP/"SEAL-MANIFEST-FINAL.json").write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding="utf-8")
(SP/"ARCHIVE-FINAL.sha256").write_text(f"{m['archive_sha256']}  {ARCHIVE.name}\n",encoding="utf-8")
(SP/"RESTORE-FINAL.md").write_text(f"""# 最终版封存备份恢复说明（{m['backup_id']}）

- 归档：`{ARCHIVE.name}`（{m['archive_bytes']} B）
- sha256：`{m['archive_sha256']}`
- 文件数：{len(files)}（清单 `SEAL-MANIFEST-FINAL.json`）
- 内容：实现/规范/审核包终版/VERDICT-48/reviewer-progress/r4 与 reviewer 独立证据日志。
- 校验：`cd /home/user/Doubao/chats/38461119290187010/unifiedsystem && sha256sum -c v2/evidence/audit-review-20261219/SEALED-PROGRESS/ARCHIVE-FINAL.sha256`
- 恢复演练：`mkdir -p /tmp/restore-{LABEL} && tar -xzf .../{ARCHIVE.name} -C /tmp/restore-{LABEL}`，在临时目录运行 `pytest v2/tests/test_protocol_visual.py -q`。
- 性质：进度档案（非治理锁，不写 v2/locks，不伪造人类审批）。基线封存 `unifiedsystem-progress-r4-20261219.tar.gz`（sha256 b91c8a53…20dec5）由 reviewer 校验，保持只增不改。
""",encoding="utf-8")
(SP/"final-backup-status.html").write_text(f"""<div class="okbox" style="border:1px solid #1f6f43;background:#0e2419;padding:10px 12px;border-radius:8px"><b>最终版已封存：</b>{m['backup_id']} · <code>{ARCHIVE.name}</code>（{m['archive_bytes']} B，{len(files)} 文件）· sha256 <code>{m['archive_sha256']}</code><br><span style="font-size:12px;color:#a9c4e8">含 VERDICT-48、reviewer-progress、方案复审全部通过记录与审核包终版；性质为进度封存（非治理锁，未写 v2/locks）。基线快照 b91c8a53…20dec5 保留不动。</span></div>""",encoding="utf-8")
print(json.dumps({"archive":m["archive"],"bytes":m["archive_bytes"],"sha256":m["archive_sha256"],"files":len(files)},ensure_ascii=False))
