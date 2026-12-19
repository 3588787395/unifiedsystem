#!/usr/bin/env python3
"""封存 r5 审核包增量备份（仅增不改 r4 历史备份）。"""
import tarfile, hashlib, json, os
from pathlib import Path
ROOT = Path('/home/user/Doubao/chats/38461119290187010/unifiedsystem')
OUT = Path(__file__).resolve().parent
BK = OUT/'SEALED-PROGRESS'; BK.mkdir(exist_ok=True)
def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for c in iter(lambda:f.read(1<<20), b''): h.update(c)
    return h.hexdigest()
items = []
for p in sorted(OUT.rglob('*')):
    if p.is_file() and 'SEALED-PROGRESS' not in p.parts:
        items.append((p, f'v2/evidence/audit-review-r5-20261219/{p.relative_to(OUT)}'))
for rel in ['v2/spec.md','v2/evidence/audit/VERDICT-49-order-audit.md']:
    p=ROOT/rel
    if p.exists(): items.append((p,rel))
for p in sorted((ROOT/'v2/docs').glob('*.md')):
    items.append((p, str(p.relative_to(ROOT))))
for p in sorted((ROOT/'v2/evidence/audit/reviewer-20261219-r5').rglob('*')):
    if p.is_file(): items.append((p, str(p.relative_to(ROOT))))
arc = BK/'unifiedsystem-r5-audit-20261219.tar.gz'
with tarfile.open(arc,'w:gz') as t:
    for src, name in items:
        t.add(src, arcname=f'unifiedsystem/{name}')
manifest = {'archive':str(arc.relative_to(ROOT)),'bytes':arc.stat().st_size,'sha256':sha(arc),'files':len(items),
 'contents':[{'path':n,'bytes':s.stat().st_size,'sha256':sha(s)} for s,n in items]}
(BK/'ARCHIVE-R5.sha256').write_text(f"{manifest['sha256']}  {arc.name}\n")
(BK/'MANIFEST-R5.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
print(json.dumps({k:manifest[k] for k in ('archive','bytes','sha256','files')},ensure_ascii=False,indent=2))
