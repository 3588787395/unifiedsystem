"""R51：文档/归档漂移机械审计。

检查：tasks/checklist/audit README 是否同步当前候选/锁事实/最新 VERDICT 与测试计数；逐轮进度归档是否四件齐备或有治理例外；
全部已入仓 VERDICT-* 目录（含 MANIFEST）原件是否哈希一致；可选检查主项目目录的功能函数清单/完备性历史快照声明。
只读，不修改文件、不 seal、不替代人类/外部审批。
用法: python3 v2/tools/doc_drift_audit.py [--json] [--repo PATH] [--main-dir PATH]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPO = ROOT.parent
ARCHIVE_NAMES = ("SEAL-MANIFEST.json", "ARCHIVE.sha256", "RESTORE.md")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read(path: Path, default: str = "") -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else default


def check_checklist_text(text: str, seal_hash: str) -> list[str]:
    issues: list[str] = []
    m = re.search(r"当前锁事实[^\n]*\n?[^\n]*sha256\s*=\s*`([0-9a-fA-F]{64})`", text)
    if not m:
        issues.append("checklist 缺当前锁事实段或 seal.lock sha256")
    elif m.group(1).lower() != seal_hash.lower():
        issues.append(f"checklist 当前锁事实 sha256 过期: {m.group(1)} != {seal_hash}")
    block = m.group(0) if m else text
    if "LOCK_OK" not in block or "exit_code=0" not in block:
        issues.append("checklist 当前锁事实缺少 LOCK_OK / exit_code=0 实测口径")
    issues = _r60_checklist(text, block, issues)
    # R60 M59-04：当前锁口径由 _r60_checklist 校验（L32-L39 保留历史引文原样、下方引文行号不变）
    return issues



def check_tasks_text(text: str, candidate_tag: str) -> list[str]:
    issues: list[str] = []
    if f"`{candidate_tag}`" not in text:
        issues.append(f"tasks.md 未出现当前候选 tag `{candidate_tag}`")
    if "无 `tick_source`/`factor_calc`" in text or "**2/6 命名未按 v12" in text:
        issues.append("tasks.md 仍保留 tick_source/factor_calc 命名缺口过期表述")
    return _r60_tasks(text, issues)


def check_archive_coverage(archives_root: Path, start_round: int, end_round: int) -> list[str]:
    issues: list[str] = []
    exception_text = ""
    for p in sorted(archives_root.glob("ARCHIVE-EXCEPTION-*.md")):
        exception_text += "\n" + _read(p)
    for rnd in range(start_round, end_round + 1):
        d = archives_root / f"r{rnd}"
        if d.is_dir():
            names = sorted(p.name for p in d.iterdir() if p.is_file())
            if len(names) != 4 or "SEAL-MANIFEST.json" not in names or "ARCHIVE.sha256" not in names or "RESTORE.md" not in names or not any(n.endswith(".tar.gz") for n in names):
                issues.append(f"progress-archive r{rnd} 四件套不齐: {names}")
                continue
            try:
                man = json.loads(_read(d / "SEAL-MANIFEST.json"))
            except Exception as exc:
                issues.append(f"progress-archive r{rnd} manifest 不可解析: {exc}")
                continue
            if man.get("seal_lock_unchanged") is not True or man.get("mutated_approvals_or_seal") is not False:
                issues.append(f"progress-archive r{rnd} 未声明 seal_lock_unchanged=true / mutated_approvals_or_seal=false")
            continue
        if re.search(rf"\br{rnd}\b", exception_text):
            continue
        issues.append(f"progress-archive 缺 r{rnd} 四件归档且无治理例外列出")
    return issues


def check_verdict_dir(d: Path, repo: Path | None = None) -> list[str]:
    if not d.is_dir():
        return [f"VERDICT 目录不存在: {d}"]
    man_path = d / "MANIFEST.json"
    if not man_path.is_file():
        return [f"VERDICT 缺 MANIFEST.json: {d}"]
    try:
        man = json.loads(_read(man_path))
    except Exception as exc:
        return [f"VERDICT manifest 不可解析: {exc}"]
    rows = man.get("files")
    if not isinstance(rows, list) or not rows:
        return [f"VERDICT manifest 无文件记录: {d}"]
    issues: list[str] = []
    for row in rows:
        rel = str(row.get("file") or "")
        candidates = [d / rel] + ([repo / rel] if repo and not Path(rel).is_absolute() else [])
        target = next((p for p in candidates if p.is_file()), None)
        if target is None:
            issues.append(f"VERDICT 文件不存在: {rel}")
            continue
        actual = _sha256(target)
        if actual != row.get("sha256"):
            issues.append(f"VERDICT 文件 hash 不符: {rel}")
    return issues


def verdict_codes(audit_root: Path) -> list[str]:
    codes: set[str] = set()
    if audit_root.is_dir():
        for p in audit_root.iterdir():
            m = re.match(r"(VERDICT-\d+)", p.name)
            if m:
                codes.add(m.group(1))
    return sorted(codes, key=lambda x: int(x.split("-")[1]))


def check_readme_text(text: str, candidate_tag: str, passed: int, codes: list[str]) -> list[str]:
    issues: list[str] = []
    required = [c for c in codes if int(c.split("-")[1]) >= 75]
    for code in ("VERDICT-75", "VERDICT-76", "VERDICT-77"):
        if code not in required:
            required.append(code)
    for code in required:
        if code not in text:
            issues.append(f"audit README 未收录 {code}")
    m = re.search(r"\*\*当前候选\*\*：`([^`]+)`", text)
    if not m:
        issues.append("audit README 缺 **当前候选** 段")
    elif candidate_tag and m.group(1) != candidate_tag:
        issues.append(f"audit README 当前候选过期: {m.group(1)} != {candidate_tag}")
    if passed and f"{passed} passed" not in text:
        issues.append(f"audit README 未写当前测试计数 {passed} passed")
    if "695 passed" in text:
        issues.append("audit README 仍保留 R50 旧测试计数 695 passed")
    if "当前实测 `python v2/tools/lock.py status` = **exit 1" in text:
        issues.append("audit README 仍保留过期当前锁红灯表述")
    return issues


def check_repo(repo: Path = DEFAULT_REPO) -> dict[str, Any]:
    repo = Path(repo)
    v2 = repo / "v2"
    issues: list[str] = []
    checks: dict[str, Any] = {}
    ptr_path = v2 / "evidence/stable-review/CANDIDATE-POINTER.json"
    try:
        ptr = json.loads(_read(ptr_path))
    except Exception as exc:
        return {"ok": False, "issues": [f"CANDIDATE-POINTER 不可读: {exc}"], "checks": {}}
    tag = str(ptr.get("candidate_tag") or "")
    checks["candidate_tag"] = tag
    seal_path = v2 / "locks/seal.lock.json"
    seal_hash = _sha256(seal_path) if seal_path.is_file() else ""
    checks["seal_lock_sha256"] = seal_hash
    if not tag:
        issues.append("CANDIDATE-POINTER 缺 candidate_tag")
    checklist_text = _read(v2 / "checklist.md")
    issues.extend(check_checklist_text(checklist_text, seal_hash))
    issues.extend(check_tasks_text(_read(v2 / "tasks.md"), tag))
    audit_root = v2 / "evidence/audit"
    readme = _read(audit_root / "README.md")
    codes = verdict_codes(audit_root)
    checks["verdict_codes"] = codes
    try:
        expected = json.loads(_read(v2 / "evidence/stable-review/reproduce-expected.json"))
        passed = int((expected.get("expected_invariants") or {}).get("pytest_passed") or 0)
    except Exception:
        passed = 0
    checks["expected_pytest_passed"] = passed
    issues.extend(check_readme_text(readme, tag, passed, codes))
    m = re.search(r"r(\d+)$", tag)
    end_round = int(m.group(1)) if m else 50
    checks["archive_end_round"] = end_round
    issues.extend(check_archive_coverage(v2 / "evidence/progress-archives", 33, end_round))
    checked_dirs = []
    for d in sorted(audit_root.glob("VERDICT-*")):
        if not d.is_dir():
            continue
        vm = re.match(r"VERDICT-(\d+)", d.name)
        if not vm or int(vm.group(1)) < 75:
            continue
        if not (d / "MANIFEST.json").is_file():
            issues.append(f"VERDICT 缺 MANIFEST.json: {d.name}")
            continue
        checked_dirs.append(d.name)
        issues.extend(check_verdict_dir(d, repo))
    checks["verdict_dirs_checked"] = checked_dirs
    issues.extend(check_pointer_text(ptr, tag) + check_review_docs(v2 / "evidence/stable-review", tag)); return {"ok": not issues, "issues": issues, "checks": checks}


def check_main_dir(main_dir: Path, repo: Path = DEFAULT_REPO, candidate_tag: str | None = None) -> list[str]:
    main_dir = Path(main_dir)
    repo = Path(repo)
    issues: list[str] = []
    inv_path = main_dir / "统一体系统v2-功能函数与问题清单.md"
    if not inv_path.is_file():
        issues.append("主目录缺功能函数与问题清单.md")
    else:
        inv = _read(inv_path)
        for rel in ("v2/resources/operators.py", "v2/tools/lock.py"):
            target = repo / rel
            lines = len(_read(target).splitlines()) if target.is_file() else -1
            if f"### `{rel}`（{lines} 行" not in inv:
                issues.append(f"功能函数清单行数过期或缺失: {rel} 应为 {lines} 行")
        for tool in ("claims_audit.py", "progress_archive.py", "report_consistency.py", "doc_drift_audit.py"):
            if tool not in inv:
                issues.append(f"功能函数清单未收录新工具: {tool}")
    rep_path = main_dir / "统一体系统v2-完备性验证报告.md"
    if not rep_path.is_file():
        issues.append("主目录缺完备性验证报告.md")
    else:
        rep = _read(rep_path)
        if "历史快照" not in rep:
            issues.append("完备性验证报告未显式标注历史快照")
        if candidate_tag and candidate_tag not in rep:
            issues.append(f"完备性验证报告未提及当前候选 tag {candidate_tag}")
    return issues


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--repo", default=str(DEFAULT_REPO))
    ap.add_argument("--main-dir", default=None)
    ns = ap.parse_args(argv)
    repo = Path(ns.repo).resolve()
    rep = check_repo(repo)
    if ns.main_dir:
        tag = rep.get("checks", {}).get("candidate_tag")
        for item in check_main_dir(Path(ns.main_dir), repo, candidate_tag=tag):
            rep["issues"].append("main_dir: " + item)
        rep["ok"] = not rep["issues"]
    if ns.json:
        print(json.dumps(rep, ensure_ascii=False, sort_keys=True))
    else:
        print(f"ok={rep['ok']} issues={len(rep['issues'])}")
        for item in rep["issues"]:
            print(f"  - {item}")
    return 0 if rep["ok"] else 1


def check_pointer_text(ptr: dict[str, Any], candidate_tag: str) -> list[str]:
    issues: list[str] = []
    m = re.match(r"stable-candidate-r(\d+)$", candidate_tag)
    if not m:
        return [f"candidate_tag 非预期格式: {candidate_tag!r}"]
    n = int(m.group(1))
    prev = f"stable-candidate-r{n - 1}"
    if str(ptr.get("previous_candidate_tag") or "") != prev:
        issues.append(f"CANDIDATE-POINTER.previous_candidate_tag 应为 {prev}，实为 {ptr.get('previous_candidate_tag')!r}")
    scope = str(ptr.get("scope") or "")
    if f"R{n - 1} strict-audit fixes" in scope or f"clean clone r{n - 1}" in scope:
        issues.append(f"CANDIDATE-POINTER.scope 残留 {prev} 文本")
    d3 = str(ptr.get("d3_fix_note") or "")
    if prev in d3:
        issues.append(f"CANDIDATE-POINTER.d3_fix_note 残留 {prev} 文本")
    wt = str(ptr.get("worktree_seal_sha256_note") or "")
    if f"候选 tag {prev}" in wt:
        issues.append(f"CANDIDATE-POINTER.worktree_seal_sha256_note 残留 {prev} 候选文本")
    note = str(ptr.get(f"r{n}_archive_note") or "")
    if not note or ("resolved_commit" not in note or "0 mismatch" not in note):
        issues.append(f"CANDIDATE-POINTER.r{n}_archive_note 缺 resolved_commit 与 0 mismatch 归档谱系说明")
    return issues


def check_review_docs(pkg: Path, candidate_tag: str = "stable-candidate-r52") -> list[str]:
    issues: list[str] = []
    try:
        exp = json.loads(_read(pkg / "reproduce-expected.json"))
        n = int((exp.get("expected_invariants") or {}).get("independence_decisions_checked") or 0)
    except Exception:
        n = 0
    if n <= 0:
        return ["reproduce-expected 缺 independence_decisions_checked"]
    for name in ("STABLE-HUMAN-REVIEW-PACKET.md", "KNOWN-RESIDUALS.md"):
        text = _read(pkg / name)
        current_lines = []
        for ln in text.splitlines():
            if "残留 independence 43/0" in ln or "VERDICT-79" in ln:
                continue
            if "stable-candidate-r" in ln and candidate_tag not in ln:
                continue
            if "R42–R49" in ln or "R42-R49" in ln:
                continue
            for mm in re.finditer(r"independence(?:_check)?\s*`?\s*(\d+)/0", ln):
                if int(mm.group(1)) != n:
                    issues.append(f"{name} 当前口径 independence {mm.group(1)}/0 != {n}/0: {ln.strip()[:80]}")
            if f"{n}/0" in ln:
                current_lines.append(ln)
        if not current_lines:
            issues.append(f"{name} 缺 independence {n}/0 当前口径")
    return issues



def _r60_checklist(text: str, block: str, issues: list[str]) -> list[str]:
    """R60 M59-04：锁事实当前口径校验（保留旧 LOCK_OK 行仅作历史引文，不再作为当前通过条件）。"""
    old_issue = "checklist 当前锁事实缺少 LOCK_OK / exit_code=0 实测口径"
    out = [x for x in issues if x != old_issue]
    for token in ("LOCK_MISMATCH", "exit_code=1", "reason_class=disk_changed_lock_not_resealed"):
        if token not in block:
            out.append(f"checklist 当前锁事实缺少真实实测口径: {token}")
    if not re.search(r"diff_files=\d+\s*项", block):
        out.append("checklist 当前锁事实缺少真实实测口径: diff_files=<非零数> 项")
    hist_words = ("历史", "曾", "此前", "快照")
    for ln in text.splitlines():
        if ("LOCK_OK" in ln or "exit_code=0" in ln) and not any(k in ln for k in hist_words):
            out.append("checklist 仍把旧 LOCK_OK / exit_code=0 写成当前锁事实（应标注为历史快照或删除）")
        if "当前实测" in ln and "exit 1" in ln and not any(k in ln for k in hist_words):
            out.append("checklist 仍保留把 exit 1 写成当前实测的过期表述")
    return out


def _r60_tasks(text: str, issues: list[str]) -> list[str]:
    """R60 M59-04：tasks.md 当前真实锁口径校验。"""
    out = list(issues)
    if not re.search(r"diff_files=\d+\s*项", text):
        out.append("tasks.md 未登记当前真实锁事实: diff_files=<非零数> 项")
    hist_words = ("历史", "曾", "此前", "快照", "旧时点")
    for ln in text.splitlines():
        if ("LOCK_OK" in ln or ("exit_code=0" in ln and "lock" in ln.lower())) and not any(k in ln for k in hist_words):
            out.append("tasks.md 仍把旧 LOCK_OK / exit_code=0 写成当前锁事实（应标注历史或改为 LOCK_MISMATCH exit 1）")
    return out


if __name__ == "__main__":
    raise SystemExit(main())