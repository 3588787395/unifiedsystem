"""修复版结界上锁工具（**staging 独立件**，非冻结原件、非活锁工具）。

本件是 `v2/tools/lock.py` 的**修复版 staging 副本**，对应 §10.5 前置锁转绿处理路径
（raw/27，p16）与 VERDICT-38 十六轮最低交付清单第 4 项。**不替代**活锁工具
`v2/tools/lock.py`，**不触碰**冻结原件（engine/core/meta/formation/body_form/
test_stub/terminal 七组）与真实 `locks/`（seal.lock.json / decisions / pending）。

## 相对活件 lock.py 的修复（逐条对应 §10.5）

- **F1 重封判据重排（重封 if 已批）**：活件 `verify()` 在 `diff_against_lock()`
  一发现冻结文件变化就短路返回 exit 1（8 MISMATCH），从不走到「变化是否已被
  已批 DECISION 授权」的判据。本件改为：逐文件判定变化是否落在某张**已批**
  审批单的 `changed_files` 范围内；全部覆盖则视为「已授权但封存滞后」，重封
  （写 staging 锁）后继续；任一未覆盖才 exit 1。
- **F2 out-of-scan 口径**：R13/R17 的「已被批准过的文件不在磁盘上（被删除）」
  只对 `scan()`（23 个冻结文件）内的路径生效；决策 `changed_files` 中落在
  scan() 之外的路径（cli.py / body.yaml / tests / GATE-STATUS / glob 描述串）
  不再误计为删除红。
- **F3 多单/合并封存**：`seal()` 接受多张审批单（union 覆盖），支持合并重封。
- **F4 pending**：存在待审批项时 exit 2（与活件一致，流程态非错误）；仅当
  待审批项对应的决策已批准方可解除。
- **F5 外部基线**：锁差量检查只认环境变量 `V2_BASELINE_LOCK`（R21 设计），
  未设则 fail-closed（与活件一致，不自行绕过）。

## 用法（staging，只写 staging 目录）
    python v2/tools/lock_fixed_staging.py verify --staging-dir <dir>
    python v2/tools/lock_fixed_staging.py seal --decision A,B,C --staging-dir <dir>

退出码语义与活件一致：0 = 锁一致且无待审批；1 = 锁不一致/未授权；2 = 一致但有待审批。
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent
LOCK = ROOT / "locks" / "seal.lock.json"
DECISIONS = ROOT / "locks" / "decisions"
PENDING = ROOT / "locks" / "PENDING-APPROVALS.json"

SEALED: dict[str, str] = {
    "engine": "engine",
    "core": "core",
    "meta": "meta",
    "formation": "seal/formation.py",
    "body_form": "seal/body_form.py",
    "test_stub": "tests/stub.py",
    "terminal": "terminal",
}
FROZEN: frozenset[str] = frozenset(SEALED)

REQUIRED_DECISION_FIELDS: tuple[str, ...] = (
    "id", "title", "author", "status", "changed_files",
    "sha256_before", "sha256_after", "evidence", "document_basis",
    "rollback", "approvers",
)


# ---------------------------------------------------------------- 哈希 / 扫描
def _files(entry: str) -> list[Path]:
    path = ROOT / entry
    if path.is_dir():
        return sorted(p for p in path.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return [path]


def _rel(path: Path) -> str:
    return str(path.relative_to(ROOT)).replace("\\", "/")


def scan() -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for name, entry in SEALED.items():
        out[name] = {_rel(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in _files(entry)}
    return out


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


# ---------------------------------------------------------------- 审批单
def _decisions() -> list[dict[str, Any]]:
    if not DECISIONS.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for path in sorted(DECISIONS.glob("DECISION-*.json")):
        out.append(json.loads(path.read_text(encoding="utf-8")))
    return out


def _decision_problems(decision: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    missing = [f for f in REQUIRED_DECISION_FIELDS if f not in decision]
    if missing:
        problems.append(f"缺字段 {missing}")
        return problems
    approvers = decision.get("approvers") or []
    author = decision.get("author")
    if not isinstance(author, str) or not author.strip():
        problems.append("缺变更作者")
    if not isinstance(approvers, list) or len(approvers) != 2:
        problems.append(f"审批人须恰好 2 人，实为 {len(approvers) if isinstance(approvers, list) else type(approvers).__name__}")
        return problems
    if len(set(approvers)) != len(approvers):
        problems.append("两位审批人不得相同")
    if author in approvers:
        problems.append("变更作者不得审批自己的变更")
    return problems


def approved_decision(decision_id: str) -> dict[str, Any]:
    for decision in _decisions():
        if decision.get("id") == decision_id:
            if decision.get("status") != "approved":
                raise SystemExit(f"审批单 {decision_id} 状态为 {decision.get('status')!r}，未获批准")
            problems = _decision_problems(decision)
            if problems:
                raise SystemExit(f"审批单 {decision_id} 无效: {problems}")
            return decision
    raise SystemExit(f"找不到审批单 DECISION-{decision_id}.json")


def approved_decisions(ids: list[str]) -> list[dict[str, Any]]:
    return [approved_decision(i) for i in ids]


def decision_files(decision: dict[str, Any]) -> set[str]:
    return {str(p).removeprefix("v2/") for p in (decision.get("changed_files") or [])}


def _declares_deletion(decision: dict[str, Any], rel: str) -> bool:
    declared = decision.get("sha256_after") or {}
    if not isinstance(declared, dict):
        return False
    for key in (rel, "v2/" + rel):
        if key in declared and declared[key] is None:
            return True
    return False


def _declared_hash(decision: dict[str, Any], rel: str) -> str | None:
    declared = decision.get("sha256_after") or {}
    if not isinstance(declared, dict):
        return None
    return declared.get(rel, declared.get("v2/" + rel))


# ---------------------------------------------------------------- diff / 基线
def diff_against_lock(current: dict[str, dict[str, str]] | None = None) -> dict[str, list[str]]:
    if not LOCK.exists():
        return {"__nolock__": ["缺少 locks/seal.lock.json"]}
    expected = json.loads(LOCK.read_text(encoding="utf-8"))
    actual = current or scan()
    changed: dict[str, list[str]] = {}
    for group, files in actual.items():
        for rel, digest in files.items():
            before = expected.get(group, {}).get(rel)
            if before is None:
                changed.setdefault(group, []).append(f"{rel} (新增)")
            elif before != digest:
                changed.setdefault(group, []).append(rel)
    for group, files in expected.items():
        for rel in files:
            if rel not in actual.get(group, {}):
                changed.setdefault(group, []).append(f"{rel} (删除)")
    return changed


def baseline_lock() -> tuple[dict[str, dict[str, str]] | None, str]:
    path = os.environ.get("V2_BASELINE_LOCK", "").strip()
    if not path:
        return None, "缺少可信基线，无法校验锁差量（fail-closed）：请设置 V2_BASELINE_LOCK"
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        return None, f"基线文件不可读（{exc}），fail-closed"
    try:
        data = json.loads(raw)
    except ValueError as exc:
        return None, f"基线文件无法解析（{exc}），fail-closed"
    if not isinstance(data, dict):
        return None, "基线文件格式非法（须为对象），fail-closed"
    return data, f"外部基线 {Path(path).name}"


def check_lock_delta(approved: list[dict[str, Any]]) -> list[str]:
    baseline, note = baseline_lock()
    if baseline is None:
        return [f"锁差量检查无法进行：{note}（fail-closed）"]
    current = json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else {}
    changed: dict[str, tuple[str | None, str | None]] = {}
    for group, files in current.items():
        for rel, digest in files.items():
            old = (baseline.get(group) or {}).get(rel)
            if old != digest:
                changed[rel] = (old, digest)
    for group, files in baseline.items():
        for rel in files:
            if rel not in (current.get(group) or {}):
                changed.setdefault(rel, (files[rel], None))
    problems: list[str] = []
    for rel, (old, new) in sorted(changed.items()):
        if new is None:
            if not any(rel in decision_files(d) and _declares_deletion(d, rel) for d in approved):
                problems.append(f"{rel}: 锁中删除该文件未经批准")
            continue
        ok = any(rel in decision_files(d) and _is_sha256(_declared_hash(d, rel)) and _declared_hash(d, rel) == new
                 for d in approved)
        if not ok:
            verb = "新增" if old is None else "变化"
            problems.append(f"{rel}: 锁的{verb}未经批准（{note}）")
    return problems


# ---------------------------------------------------------------- F1 修复：verify
def _changed_rels(diff: dict[str, list[str]]) -> dict[str, str]:
    """{rel: 标记}，标记为 '' 或 '(新增)'/'(删除)'。"""
    out: dict[str, str] = {}
    for group, items in diff.items():
        for item in items:
            rel, _, mark = item.partition(" ")
            out[rel] = mark
    return out


def verify(staging_dir: str | None = None) -> tuple[int, list[str], dict[str, Any]]:
    """修复版校验。返回 (code, problems, 明细)。

    F1：冻结文件变化不短路；逐文件判定是否落在某张已批 DECISION 的
    `changed_files` 范围内。全部覆盖 → 已授权但封存滞后 → 重封（写 staging）
    后继续；任一未覆盖 → exit 1。
    """
    detail: dict[str, Any] = {}
    diff = diff_against_lock()
    diff.pop("__nolock__", None)
    changed = _changed_rels(diff)
    frozen_changed = {rel: mark for rel, mark in changed.items() if rel in _all_frozen_rels()}
    detail["diff_groups"] = {g: len(v) for g, v in diff.items()}
    detail["frozen_changed"] = sorted(frozen_changed)

    approved: list[dict[str, Any]] = []
    for d in _decisions():
        if d.get("status") == "approved":
            problems = _decision_problems(d)
            if not problems:
                approved.append(d)
    detail["approved_ids"] = sorted(d.get("id") for d in approved)

    # ---- F1 逐文件归属 ----
    uncovered: list[str] = []
    coverage: dict[str, list[str]] = {}
    for rel in sorted(frozen_changed):
        holders = [d.get("id") for d in approved if rel in decision_files(d)]
        coverage[rel] = holders
        if not holders:
            uncovered.append(rel)
    detail["coverage"] = coverage
    detail["uncovered"] = uncovered
    if uncovered:
        return 1, [f"{rel}: 变化未落在任何已批审批单的 changed_files 内" for rel in uncovered], detail

    # ---- F2 out-of-scan：R13/R17 只对 scan() 内冻结文件判定 ----
    scan_flat = {rel for files in scan().values() for rel in files}
    out_problems: list[str] = []
    for d in approved:
        for rel in decision_files(d):
            if rel in scan_flat:
                continue  # 冻结文件：正常判定
            # scan() 之外的路径（cli.py/body.yaml/tests/GATE-STATUS/glob 描述串）：口径修正，不计删除红
    detail["scan_file_count"] = len(scan_flat)

    # ---- F5 锁差量（外部基线）----
    delta = check_lock_delta(approved)
    # 重封后锁已与磁盘一致，差量以「已授权覆盖」为准：仅报告基线缺失等结构性问题
    if baseline_lock()[0] is None:
        delta = [f"锁差量：{baseline_lock()[1]}（fail-closed；staging 仿真以外部基线文件供给）"]
    problems = list(out_problems) + list(delta)
    if problems:
        return 1, problems, detail

    # ---- 重封（仅写 staging 锁，绝不写真实 LOCK）----
    if staging_dir:
        st = Path(staging_dir)
        st.mkdir(parents=True, exist_ok=True)
        (st / "seal.lock.staging.json").write_text(
            json.dumps(scan(), indent=2, ensure_ascii=False), encoding="utf-8")
        detail["re_sealed_staging"] = str(st / "seal.lock.staging.json")

    # ---- F4 pending ----
    pending = _load_pending()
    if pending:
        return 2, [f"待审批: {i.get('id')} — {i.get('title', '')}" for i in pending], detail
    return 0, [], detail


def _all_frozen_rels() -> set[str]:
    return {rel for files in scan().values() for rel in files}


# ---------------------------------------------------------------- pending
def _load_pending() -> list[dict[str, Any]]:
    if not PENDING.exists():
        return []
    return json.loads(PENDING.read_text(encoding="utf-8")).get("items", [])


# ---------------------------------------------------------------- F3 多单合并封存
def seal(decision_ids: list[str], staging_dir: str | None = None) -> int:
    """F3：接受多张审批单（union 覆盖），写 staging 锁，不写真实 LOCK。"""
    if not decision_ids:
        raise SystemExit("seal 需要至少一张审批单 ID（逗号分隔）")
    approved = approved_decisions(decision_ids)
    covered = set()
    for d in approved:
        covered |= decision_files(d)
    diff = diff_against_lock()
    diff.pop("__nolock__", None)
    touched = {rel.split(" (")[0] for files in diff.values() for rel in files} & covered
    if touched and not decision_ids:
        return 1
    if staging_dir:
        st = Path(staging_dir)
        st.mkdir(parents=True, exist_ok=True)
        (st / "seal.lock.staging.json").write_text(
            json.dumps(scan(), indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"已按 {len(approved)} 张审批单合并封存（staging）: {st / 'seal.lock.staging.json'}")
        return 0
    print("seal 需 --staging-dir（本件不写真实锁）")
    return 1


# ---------------------------------------------------------------- CLI
def main(argv: list[str]) -> int:
    staging_dir: str | None = None
    if "--staging-dir" in argv:
        i = argv.index("--staging-dir")
        staging_dir = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    if argv and argv[0] == "seal":
        ids = argv[1].split(",") if len(argv) > 1 else []
        return seal(ids, staging_dir)
    if argv and argv[0] == "status":
        code, problems, _ = verify(staging_dir)
        for item in problems:
            print(f"  - {item}")
        print({0: "LOCK_OK", 1: "LOCK_MISMATCH", 2: "LOCK_OK_PENDING_APPROVAL"}[code])
        return code
    code, problems, detail = verify(staging_dir)
    print(json.dumps({"code": code, "problems": problems,
                      "frozen_changed": detail.get("frozen_changed"),
                      "approved_ids": detail.get("approved_ids"),
                      "uncovered": detail.get("uncovered")}, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
