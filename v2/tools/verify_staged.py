"""v2 预提交核验器：结界文件被改时，必须附有效审批单。

fail-closed：任何无法判断的情形都拒绝提交。

拦截规则（v23.0 §5.2「检测结界代码是否被改，改了直接拒绝提交」）：
  G1  暂存区含结界文件（SEALED 七组）的改动，且未提供 V2_SEAL_APPROVAL → 拒绝
  G2  提供的 V2_SEAL_APPROVAL 必须对应一张 status=approved 的审批单 → 否则拒绝
  G3  审批单必须通过 lock._decision_problems（2 人、互异、非作者）→ 否则拒绝
  G4  暂存的 v2 生成物（artifacts/*.generated.txt）必须与重生成字节一致（R12）→ 否则拒绝
  G5  暂存的 locks/seal.lock.json 必须等于对暂存内容重新 scan() 的结果 → 否则拒绝

为什么需要 v2 专用钩子：旧 hooks/verify_staged.py 要求哈希行带 ``//`` 前缀，
v2 产物的哈希行无前缀，用旧核验器会把 v2 全部产物判为不合法（审核 VERDICT-03 实测）。

用法：
    python v2/tools/verify_staged.py            # 由 pre-commit 调用
    V2_SEAL_APPROVAL=<id> python v2/tools/verify_staged.py
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent
sys.path.insert(0, str(REPO))

from v2.tools import lock  # noqa: E402

EXIT_OK = 0
EXIT_REJECT = 1


class Reject(Exception):
    pass


def staged_files() -> list[str]:
    out = subprocess.run(["git", "diff", "--cached", "--name-only", "-z"], cwd=REPO, capture_output=True, check=True).stdout
    return [p.decode("utf-8") for p in out.split(b"\0") if p]


def staged_blob(rel: str) -> bytes:
    proc = subprocess.run(["git", "show", f":{rel}"], cwd=REPO, capture_output=True)
    if proc.returncode != 0:
        raise Reject(f"无法读取暂存内容: {rel}")
    return proc.stdout


def staged_sealed() -> dict[str, list[str]]:
    """暂存区里、属于结界范围的文件，按组归类。

    注意路径基准不同：lock.scan() 的路径相对 v2/（如 core/invariants.py），
    git 暂存文件名相对仓库根（如 v2/core/invariants.py）。必须统一到仓库根基准再比对，
    否则永远匹配不上、钩子形同虚设（此缺陷已被验收测试抓到，见 test_hook.py）。
    """
    prefix = ROOT.name + "/"
    sealed_paths = {prefix + rel: group for group, files in lock.scan().items() for rel in files}
    touched: dict[str, list[str]] = {}
    for rel in staged_files():
        if rel in sealed_paths:
            touched.setdefault(sealed_paths[rel], []).append(rel)
    return touched


def check_seal_approval(touched: dict[str, list[str]], approval: str | None) -> str:
    if not touched:
        return "（无结界文件改动）"
    names = [f"{g}/{r}" for g, files in touched.items() for r in files]
    if not approval:
        raise Reject(
            "暂存区包含结界文件改动，但未提供审批单：\n  " + "\n  ".join(names)
            + "\n依据 v23.0 §5.2：结界代码被改即拒绝提交。"
            + "\n如已获批，请设置环境变量 V2_SEAL_APPROVAL=<审批单ID> 后重试。"
        )
    decision = None
    for item in lock._decisions():
        if item.get("id") == approval:
            decision = item
            break
    if decision is None:
        raise Reject(f"审批单 {approval!r} 不存在（locks/decisions/DECISION-{approval}.json）")
    if decision.get("status") != "approved":
        raise Reject(f"审批单 {approval!r} 状态为 {decision.get('status')!r}，未获批准")
    problems = lock._decision_problems(decision)
    if problems:
        raise Reject(f"审批单 {approval!r} 无效: {problems}")
    # 范围 + 内容哈希：与 lock.seal() 共用同一条规则（lock.check_decision_covers）。
    # 此前这里另写了一份、只查范围不查内容哈希：审批单批“改这个文件”后可提交任意内容。
    # 哈希取**暂存区**的 blob —— 这才是即将被固化进历史的内容，不是工作区磁盘。
    prefix = ROOT.name + "/"
    touched_rel = {r.removeprefix(prefix) for files in touched.values() for r in files}

    def staged_hash(rel: str) -> str | None:
        try:
            return hashlib.sha256(staged_blob(prefix + rel)).hexdigest()
        except Reject:
            return None

    cover_problems = lock.check_decision_covers(decision, touched_rel, staged_hash)
    if cover_problems:
        raise Reject(f"审批单 {approval!r} 不满足：\n  " + "\n  ".join(cover_problems))
    return f"（依据审批单 {approval}）"


def check_artifacts() -> list[str]:
    """G4：暂存的 v2 生成物必须与重生成字节一致。"""
    from v2 import pipeline
    from v2.meta.config_loader import load_config
    from v2.resources.loader import ResourceLoader
    from v2.runtime.spawn import spawn

    checked: list[str] = []
    staged_artifacts = [p for p in staged_files() if p.startswith("v2/artifacts/") and p.endswith(".generated.txt")]
    if not staged_artifacts:
        return checked
    runtime = spawn(clock=lambda: 0.0)
    loader = ResourceLoader({"meta": runtime["meta"], "terminal": runtime["terminal"]})
    config = load_config(ROOT / "config")
    loader.bind_params({b["fn"]: dict(b.get("params") or {}) for b in config["bodies"] if b.get("fn")})
    from v2.meta.resolver import Resolver
    from v2.meta.assemble import assemble

    resolver = Resolver(loader)
    definitions = {b["id"]: assemble(b, resolver) for b in config["bodies"]}
    for rel in staged_artifacts:
        body_id = Path(rel).name[: -len(".generated.txt")]
        if body_id not in definitions:
            raise Reject(f"生成物 {rel} 没有对应的统一体配置")
        expected = pipeline.artifact_source(next(b for b in config["bodies"] if b["id"] == body_id), definitions[body_id])
        # 与 pipeline.verify_artifacts 同一口径：先规范化换行再比字节内容，
        # 否则 Windows 上默认 CRLF 写盘的产物会被误判成手改（R12）。
        staged = staged_blob(rel).decode("utf-8").replace("\r\n", "\n")
        if not staged.startswith(expected):
            raise Reject(f"生成物 {rel} 与重生成结果不一致（疑似手改，违 R12）")
        checked.append(rel)
    return checked


def check_lockfile() -> None:
    """G5：暂存的锁文件必须等于对**暂存内容**重新扫描的结果。

    锁文件内的路径相对 v2/，git 暂存名相对仓库根，比对时统一加前缀。
    """
    staged = staged_files()
    if "v2/locks/seal.lock.json" not in staged:
        return
    staged_lock = json.loads(staged_blob("v2/locks/seal.lock.json").decode("utf-8"))
    prefix = ROOT.name + "/"
    rebuilt: dict[str, dict[str, str]] = {}
    for group, files in lock.SEALED.items():
        entries: dict[str, str] = {}
        for path in lock._files(files):
            rel = lock._rel(path)
            entries[rel] = hashlib.sha256(staged_blob(prefix + rel)).hexdigest()
        rebuilt[group] = entries
    if rebuilt != staged_lock:
        raise Reject("暂存的 locks/seal.lock.json 与暂存的结界文件不一致（锁未同步，或绕过 seal 手写）")


def main(argv: list[str]) -> int:
    approval = os.environ.get("V2_SEAL_APPROVAL") or None
    try:
        touched = staged_sealed()
        note = check_seal_approval(touched, approval)
        check_lockfile()
        checked = check_artifacts()
    except Reject as exc:
        print(f"[v2 钩子] 拒绝提交：{exc}", file=sys.stderr)
        return EXIT_REJECT
    except Exception as exc:  # fail-closed：任何异常都拒绝
        print(f"[v2 钩子] 核验过程出错，拒绝提交（fail-closed）：{type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_REJECT
    print(f"[v2 钩子] 通过 {note}" + (f"；生成物核对 {len(checked)} 个" if checked else ""))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
