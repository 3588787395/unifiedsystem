"""R50 P2-8：阶段/稳定审阅包一致性校验（四节非空、阶段四件索引、当前计数、历史段隔离、禁模糊结论）。

用法: python3 v2/tools/report_consistency.py [--packet PATH] [--json]
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PACKET = ROOT / "evidence" / "stable-review" / "STABLE-HUMAN-REVIEW-PACKET.md"
POINTER = ROOT / "evidence" / "stable-review" / "CANDIDATE-POINTER.json"
EXPECTED = ROOT / "evidence" / "stable-review" / "reproduce-expected.json"
REQUIRED_SECTIONS = ("①", "②", "③", "④", "⑤", "⑥")
STAGES = tuple(f"STAGE-{i}" for i in range(5))
FOUR_KINDS = ("六件事证据", "画布截图", "测试输出", "下阶段计划")
AMBIGUOUS = ("全部通过", "稳定版通过", "阶段4通过", "阶段四通过")


def check_packet(packet: Path = DEFAULT_PACKET, pointer: Path = POINTER, expected: Path = EXPECTED) -> dict:
    issues: list[str] = []
    text = packet.read_text(encoding="utf-8") if packet.exists() else ""
    if not text.strip():
        return {"ok": False, "issues": ["PACKET 不存在或为空"], "checks": {}}
    # 1) 六节存在且正文非空
    sections: dict[str, str] = {}
    matches = list(re.finditer(r"(?m)^##\s+([①-⑥])[^\n]*\n", text))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        sections[m.group(1)] = text[m.end():end].strip()
    for sec in REQUIRED_SECTIONS:
        if sec not in sections:
            issues.append(f"缺章节 {sec}")
        elif len(sections[sec]) < 30:
            issues.append(f"章节 {sec} 为空/过短")
    # 2) 五阶段行与每阶段四件索引
    for st in STAGES:
        row = re.search(rf"(?m)^\|\s*{st}\s*\|([^\n]+)$", text)
        if not row:
            issues.append(f"阶段表缺 {st}")
        elif "pass" not in row.group(1).lower() and "fail" not in row.group(1).lower():
            issues.append(f"{st} 缺二元门禁结论")
        idx = re.search(rf"(?m)^-\s*\*\*{st}\*\*[：:]([^\n]+)$", text)
        if not idx:
            issues.append(f"四件索引缺 {st}")
        else:
            miss = [k for k in FOUR_KINDS if k not in idx.group(1)]
            if miss:
                issues.append(f"{st} 四件索引缺: {miss}")
    s4 = re.search(r"(?m)^\|\s*STAGE-4\s*\|([^\n]+)$", text)
    if s4 and "fail" not in s4.group(1).lower():
        issues.append("STAGE-4 必须显式 fail（外部/人类未闭不得改判）")
    if "未达门禁" not in text:
        issues.append("缺 STAGE-4 未达门禁显式标记")
    # 3) 当前候选指针一致
    if pointer.exists() and expected.exists():
        ptr = json.loads(pointer.read_text(encoding="utf-8"))
        exp = json.loads(expected.read_text(encoding="utf-8"))
        tag = str(ptr.get("candidate_tag") or "")
        if tag and f"`{tag}`" not in text:
            issues.append(f"PACKET 未出现当前候选 tag: {tag}")
        passed = exp.get("expected_invariants", {}).get("pytest_passed")
        current_lines = [ln for ln in text.splitlines() if "当前候选" in ln and "passed" in ln]
        if passed is not None and not any(str(passed) in ln for ln in current_lines):
            issues.append(f"当前候选段落未写当前 pytest passed={passed}")
        if tag and exp.get("captured_from_commit") != tag:
            issues.append("reproduce-expected captured_from_commit 与候选 tag 不一致")
    else:
        issues.append("缺 CANDIDATE-POINTER 或 reproduce-expected")
    # 4) 历史候选必须带历史限定
    for ln in text.splitlines():
        for old in ("stable-candidate-r33", "stable-candidate-r34", "stable-candidate-r35", "stable-candidate-r36", "stable-candidate-r41"):
            if old in ln and not any(k in ln for k in ("历史", "旧", "此前", "previous", "R33 历史", "R36 原子恢复托管复跑（历史")):
                issues.append(f"历史候选未标注历史: {ln[:120]}")
    # 5) 禁模糊通过结论（否定语境除外）
    for ln in text.splitlines():
        for phrase in AMBIGUOUS:
            start = 0
            while True:
                pos = ln.find(phrase, start)
                if pos < 0:
                    break
                prefix = ln[max(0, pos - 12):pos]
                if not any(neg in prefix for neg in ("不", "未", "不得", "禁止", "非", "无", "待", "否")):
                    issues.append(f"疑似模糊/越权通过表述: {ln[:120]}")
                    break
                start = pos + len(phrase)
    # 6) 原始计数可被解析
    counts = [int(x) for x in re.findall(r"(\d+)\s+passed", text)]
    if not counts:
        issues.append("PACKET 缺 passed 原始测试计数")
    return {"ok": not issues, "issues": issues, "checks": {"sections": sorted(sections), "passed_counts_found": sorted(set(counts)), "packet_sha256": __import__("hashlib").sha256(text.encode()).hexdigest()}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--packet", default=str(DEFAULT_PACKET))
    ap.add_argument("--json", action="store_true")
    ns = ap.parse_args(argv)
    report = check_packet(Path(ns.packet))
    print(json.dumps(report, ensure_ascii=False, sort_keys=True) if ns.json else f"ok={report['ok']} issues={report['issues']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
