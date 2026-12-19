"""NC-10 约束总表计数一致性：声明总数 = 表格实际行数 = 各组标题声明数之和。"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "v2/docs/2-约束总表.md"


def parse_table():
    lines = DOC.read_text(encoding="utf-8").splitlines()
    declared_header = None
    group = None
    groups = {}
    in_conflicts = False
    for line in lines:
        m = re.search(r"总计：\s*(\d+)\s*条硬约束", line)
        if m:
            declared_header = int(m.group(1))
        if line.startswith("## 文档间冲突与裁决"):
            in_conflicts = True
        if in_conflicts:
            continue
        hm = re.match(r"## 第 (\d+) 组.*?（(\d+) 条）", line)
        if hm:
            group = (int(hm.group(1)), int(hm.group(2)))
            groups[group] = []
            continue
        if group and re.match(r"^\| [A-Z]+\d+ \|", line):
            groups[group].append(line.split("|")[1].strip())
    return declared_header, groups


def test_constraint_total_matches_actual_rows_and_group_headings():
    declared, groups = parse_table()
    actual = sum(len(rows) for rows in groups.values())
    assert declared == actual == 99
    assert len(groups) == 12
    for (num, heading_count), rows in groups.items():
        assert heading_count == len(rows), f"第 {num} 组声明 {heading_count} 实际 {len(rows)}"
    ids = [rid for rows in groups.values() for rid in rows]
    assert len(ids) == len(set(ids)), "约束 ID 不应重复"


def test_no_stale_128_claim_in_current_docs():
    for rel in ("v2/docs/2-约束总表.md", "v2/docs/0-摘要_19份现行文档.md", "v2/docs/4-审核规范.md", "v2/spec.md"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "128 条" not in text and "128条" not in text, rel
