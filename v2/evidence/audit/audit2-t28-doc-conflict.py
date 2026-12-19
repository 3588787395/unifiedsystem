"""Read-only: T2-8「手写 vs 生成字节一致」与文档「禁止手写统一体」的逐字冲突取证。"""
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def lines(rel):
    return (ROOT / rel).read_text(encoding="utf-8", errors="replace").splitlines()


print(f"# t28-doc-conflict  time={datetime.now().astimezone().isoformat(timespec='seconds')}")

# 1. T2-8 逐字原文（两行）
d = lines("docs/deepseek_txt_20261211_dccfef.txt")
for n in (200, 201, 202, 203):
    print(f"dccfef:{n}: {d[n - 1].strip()}")

# 2. 禁止手写统一体的逐字原文
quotes = [
    ("docs/deepseek_txt_20261211_dccfef.txt", 50, "A5"),
    ("docs/deepseek_txt_20261211_dccfef.txt", 51, "A6"),
    ("docs/deepseek_txt_20261209_3723b4.txt", 104, "P7"),
    ("docs/deepseek_txt_20261209_b4af19.txt", 304, "R2"),
    ("docs/deepseek_txt_20261209_b4af19.txt", 306, "R3"),
    ("docs/deepseek_txt_20261209_b4af19.txt", 308, "R4"),
    ("docs/deepseek_txt_20261209_b4af19.txt", 310, "R5"),
    ("docs/deepseek_txt_20261209_549a15.txt", 790, "E3"),
]
print()
for rel, n, tag in quotes:
    ls = lines(rel)
    print(f"{tag} {rel}:{n}: {ls[n - 1].strip() if n <= len(ls) else '<OOB>'}")

# 3. 是否存在任何「手写对照」实现/比对器（仓库内）
print()
import subprocess

r = subprocess.run(
    ["git", "grep", "-n", "-E", r"手写|hand_?written|handwritten|manual_ref", "--", "v2", ":!v2/evidence", ":!v2/docs"],
    cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
hits = [l for l in (r.stdout or "").splitlines() if l]
print(f"git grep '手写|hand_written|...' in v2 (excl evidence/docs): {len(hits)} hits")
for h in hits[:20]:
    print("   ", h[:200])

# 4. 任务书（task book）是否存在
print()
for cand in ["docs", ".trae/specs", "v2", "v2/docs"]:
    p = ROOT / cand
    if p.exists():
        names = [x.name for x in p.iterdir()]
        print(f"{cand}: {len(names)} entries; 任务书-named: {[n for n in names if '任务' in n or 'task' in n.lower()]}")
