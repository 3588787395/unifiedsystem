"""结界上锁：六类手写核心文件的 sha256 清单，CI 校验（v14.0 §2.3 / v23.0 §5）。

改动任一条目 → 锁文件与磁盘不一致 → CI 失败。改锁文件本身也需书面批准。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / "locks" / "seal.lock.json"

SEALED: dict[str, str] = {
    "engine": "engine",
    "core": "core",
    "meta": "meta",
    "formation": "seal/formation.py",
    "body_form": "seal/body_form.py",
    "test_stub": "tests/stub.py",
    "terminal": "terminal",
}

# 冻结层：文档明文要求“冻结”的部分（v14.0 §1.1：8 不变量/8 协议定义/装配规则/
# 事件信封/流契约/定时注册/快照槽/资源协议）。改动这些需要 ≥2 人审批。
FROZEN = frozenset({"core"})


def _files(entry: str) -> list[Path]:
    path = ROOT / entry
    if path.is_dir():
        return sorted(p for p in path.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return [path]


def seal() -> dict:
    locked: dict[str, dict[str, str]] = {}
    for name, entry in SEALED.items():
        locked[name] = {str(p.relative_to(ROOT)).replace("\\", "/"): hashlib.sha256(p.read_bytes()).hexdigest() for p in _files(entry)}
    return locked


def verify() -> list[str]:
    if not LOCK.exists():
        return ["缺少 locks/seal.lock.json（先运行 python v2/tools/lock.py seal）"]
    expected = json.loads(LOCK.read_text(encoding="utf-8"))
    actual = seal()
    problems: list[str] = []
    for group, files in expected.items():
        for rel, digest in files.items():
            now = actual.get(group, {}).get(rel)
            if now is None:
                problems.append(f"删除: {rel}")
            elif now != digest:
                problems.append(f"改动: {rel}")
    for group, files in actual.items():
        for rel in files:
            if rel not in expected.get(group, {}):
                problems.append(f"新增(未上锁): {rel}")
    return problems


def main(argv: list[str]) -> int:
    if argv and argv[0] == "seal":
        LOCK.parent.mkdir(parents=True, exist_ok=True)
        LOCK.write_text(json.dumps(seal(), indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"已上锁: {LOCK}")
        return 0
    problems = verify()
    if problems:
        print("结界校验失败：")
        for item in problems:
            print(f"  - {item}")
        return 1
    print("结界校验通过：六类结界文件与锁文件一致")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
