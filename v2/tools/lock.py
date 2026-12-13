"""结界上锁：七组手写核心文件的 sha256 清单 + 审批强制。

三条机器强制规则（取代“自觉”）：
  R-lock-1  冻结组（core/）的任何改动，seal 必须附带有效审批单，否则拒绝写入。
  R-lock-2  存在待审批项时，校验退出码 2 —— “锁通过”不再等于“已批准”。
  R-lock-3  审批单的两位审批人必须互不相同，且都不得是变更作者。

依据：
  v14.0 §1.1   8 不变量 / 8 协议定义 / 装配规则 / 事件信封 / 流契约 / 定时注册 /
               快照槽 / 资源协议 —— 冻结
  v14.0 §2.6   高风险变更（8 不变量/协议/引擎）需 ≥2 人审批
  v23.0 §5     结界代码进 CI 白名单；预提交钩子拒绝改动；改动需 ≥2 人审批
  v22.0 Y4     演化必须人审

退出码：0 = 锁一致且无待审批；1 = 锁不一致；2 = 锁一致但存在待审批项。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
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

# 冻结组：改动必须附带已批准的决策单（R-lock-1）
FROZEN: frozenset[str] = frozenset({"core"})

REQUIRED_DECISION_FIELDS: tuple[str, ...] = (
    "id",
    "title",
    "author",
    "status",
    "changed_files",
    "sha256_before",
    "sha256_after",
    "evidence",
    "document_basis",
    "rollback",
    "approvers",
)


# ---------------------------------------------------------------- 哈希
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


# ---------------------------------------------------------------- 审批单
def _decisions() -> list[dict[str, Any]]:
    if not DECISIONS.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for path in sorted(DECISIONS.glob("DECISION-*.json")):
        try:
            out.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            raise SystemExit(f"审批单不可读: {path.name}: {exc}") from exc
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
        problems.append("缺变更作者（author 为空，无法判定是否自批）")
    if not isinstance(approvers, list) or len(approvers) != 2:
        problems.append(f"审批人须恰好 2 人，实为 {len(approvers) if isinstance(approvers, list) else type(approvers).__name__}")
        return problems
    if len(set(approvers)) != len(approvers):
        problems.append("两位审批人不得相同")
    if author in approvers:
        problems.append("变更作者不得审批自己的变更")
    return problems


def approved_decision(decision_id: str) -> dict[str, Any] | None:
    for decision in _decisions():
        if decision.get("id") == decision_id:
            if decision.get("status") != "approved":
                raise SystemExit(f"审批单 {decision_id} 状态为 {decision.get('status')!r}，未获批准")
            problems = _decision_problems(decision)
            if problems:
                raise SystemExit(f"审批单 {decision_id} 无效: {problems}")
            return decision
    raise SystemExit(f"找不到审批单 DECISION-{decision_id}.json")


# ---------------------------------------------------------------- 待审批
def _load_pending() -> list[dict[str, Any]]:
    if not PENDING.exists():
        return []
    return json.loads(PENDING.read_text(encoding="utf-8")).get("items", [])


def _save_pending(items: list[dict[str, Any]]) -> None:
    PENDING.parent.mkdir(parents=True, exist_ok=True)
    PENDING.write_text(json.dumps({"items": items}, indent=2, ensure_ascii=False), encoding="utf-8")


def register_pending(item: dict[str, Any]) -> None:
    items = [i for i in _load_pending() if i.get("id") != item.get("id")]
    items.append(item)
    _save_pending(items)


def resolve_pending(decision_id: str) -> int:
    items = _load_pending()
    kept = [i for i in items if i.get("decision") != decision_id]
    _save_pending(kept)
    return len(items) - len(kept)


# ---------------------------------------------------------------- 校验
def diff_against_lock(current: dict[str, dict[str, str]] | None = None) -> dict[str, list[str]]:
    """返回 {组: [变更文件…]}；冻结组与非冻结组分开看。"""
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


def verify() -> tuple[int, list[str]]:
    problems: list[str] = []
    for group, files in diff_against_lock().items():
        for rel in files:
            problems.append(f"{group}/{rel}")
    if problems:
        return 1, problems
    pending = _load_pending()
    if pending:
        return 2, [f"待审批: {i.get('id')} — {i.get('title', '')}" for i in pending]
    return 0, []


# ---------------------------------------------------------------- seal
def seal(decision_id: str | None) -> int:
    changed = diff_against_lock()
    changed.pop("__nolock__", None)
    frozen_touched = {g: f for g, f in changed.items() if g in FROZEN}
    if frozen_touched and not decision_id:
        print("拒绝上锁：冻结组发生改动，必须附审批单")
        for group, files in frozen_touched.items():
            for rel in files:
                print(f"  - {rel}")
        print("用法: python v2/tools/lock.py seal --decision <审批单ID>")
        return 1
    if decision_id:
        decision = approved_decision(decision_id)
        assert decision is not None
        # 审批单声明的目标哈希必须与磁盘一致（防止批准后又被改）
        for rel, expected in (decision.get("sha256_after") or {}).items():
            disk = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
            if disk != expected:
                print(f"拒绝上锁：{rel} 当前哈希与审批单不符（批准后又被改动）")
                return 1
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(json.dumps(scan(), indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"已上锁: {LOCK}" + (f"（依据审批单 {decision_id}）" if decision_id else ""))
    return 0


# ---------------------------------------------------------------- CLI
def main(argv: list[str]) -> int:
    if argv and argv[0] == "seal":
        decision_id = None
        if "--decision" in argv:
            i = argv.index("--decision")
            if i + 1 >= len(argv):
                print("--decision 需要审批单 ID")
                return 1
            decision_id = argv[i + 1]
        return seal(decision_id)
    if argv and argv[0] == "status":
        code, problems = verify()
        for item in problems:
            print(f"  - {item}")
        print({0: "LOCK_OK", 1: "LOCK_MISMATCH", 2: "LOCK_OK_PENDING_APPROVAL"}[code])
        return code
    if argv and argv[0] == "pending":
        decision_id = argv[2] if len(argv) > 2 and argv[1] == "--resolve" else None
        if decision_id:
            print(f"已解除待审批: {resolve_pending(decision_id)} 项")
            return 0
        for item in _load_pending():
            print(f"  - {item.get('id')} [{item.get('status')}] {item.get('title')}")
        return 0
    code, problems = verify()
    if code == 1:
        print("结界校验失败：")
        for item in problems:
            print(f"  - {item}")
        return 1
    if code == 2:
        print("结界校验：锁文件一致，但存在待审批项（不得据此宣布通过）：")
        for item in problems:
            print(f"  - {item}")
        return 2
    print(f"结界校验通过：{len(SEALED)} 组结界文件与锁文件一致，且无待审批项")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
