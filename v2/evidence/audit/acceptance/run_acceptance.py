"""R12(a)/R16 端到端验收器：对**工作区待提交树**做端到端验收，先于 git commit。

规程（审核 VERDICT-07 R16 的四点补充已全部落实）：
  1. 隔离 worktree 检出 HEAD，再把工作区未提交的改动覆盖进去 —— 测的是“即将提交的树”。
  2. 删除也是改动：`git status` 中状态为 D 的条目在验收树里执行 `git rm`。
  3. 列举范围不限于 v2/：同时覆盖 .gitattributes / .gitignore / .github/（去掉 `-- v2` 过滤）。
  4. 覆盖后必须 `git add -A`，并**先断言** `verify_staged.staged_sealed()` 非空，再跑钩子场景
     —— 否则钩子读的是空索引，会报“无结界文件改动”假通过。
  5. 本脚本与原始输出落盘到 v2/evidence/audit/acceptance/ 并入库；文件 mtime 即“先于提交”的证据。

用法：
    python v2/evidence/audit/acceptance/run_acceptance.py <验收ID> <仓库路径>
输出：
    v2/evidence/audit/acceptance/<验收ID>.log   （原始输出，逐行带 PASS/FAIL）
退出码：
    0 = 全部场景符合预期；1 = 有场景不符。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ACCEPTANCE_DIR = Path(__file__).resolve().parent
# R16(3)：验收树必须反映的路径范围。不只 v2/ —— .gitattributes / .gitignore / .github/ 的改动
# 同样会进入提交并影响钩子与 CI 的行为。
SCOPE = ("v2", ".gitattributes", ".gitignore", ".github")

PROTO = "v2/core/protocol.py"
ENGINE = "v2/engine/envelope.py"

Lines = list[str]


class Acceptance:
    def __init__(self, repo: Path, accept_id: str) -> None:
        self.repo = repo
        self.accept_id = accept_id
        self.lines: Lines = []
        self.results: list[bool] = []
        self.worktrees: list[Path] = []

    def log(self, text: str = "") -> None:
        print(text)
        self.lines.append(text)

    def git(self, cwd: Path, *args: str, env: dict | None = None):
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)

    def py(self, cwd: Path, *args: str, env: dict | None = None):
        return subprocess.run([sys.executable, *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)

    # ---------------------------------------------------------------- 构造验收树
    def build_tree(self) -> tuple[Path, int, int]:
        """返回 (worktree 路径, 覆盖的文件数, 删除的文件数)。"""
        sb = Path(tempfile.mkdtemp(prefix="v2-acc-"))
        self.git(self.repo, "worktree", "add", "-q", str(sb), "HEAD")
        self.worktrees.append(sb)
        copied = removed = 0
        # R16(2)(3)：不过滤 v2；解析 porcelain 的 XY 状态位。
        status = self.git(self.repo, "status", "--porcelain", "--", *SCOPE).stdout.splitlines()
        for line in status:
            if len(line) < 4:
                continue
            xy, rel = line[:2], line[3:].strip().strip('"')
            if "D" in xy:  # 已跟踪文件被删除：覆盖无事可做，必须显式 git rm
                if (sb / rel).exists():
                    self.git(sb, "rm", "-q", "--cached", "--", rel)
                    (sb / rel).unlink(missing_ok=True)
                    removed += 1
                continue
            src = self.repo / rel
            if src.is_file():
                (sb / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, sb / rel)
                copied += 1
        return sb, copied, removed

    def destroy_all(self) -> None:
        for sb in self.worktrees:
            self.git(self.repo, "worktree", "remove", "--force", str(sb))
        self.git(self.repo, "worktree", "prune")
        self.worktrees.clear()

    # ---------------------------------------------------------------- 工具
    def write_decision(self, sb: Path, decision_id: str, **fields: object) -> None:
        d = {f: None for f in ("id", "title", "author", "status", "changed_files", "sha256_before", "sha256_after", "evidence", "document_basis", "rollback", "approvers")}
        d.update({"id": decision_id, "title": "t", "author": "lead", "status": "approved", "sha256_before": {}, "evidence": "t", "document_basis": "t", "rollback": "t", "approvers": ["alice", "bob"]})
        d.update(fields)
        path = sb / "v2" / "locks" / "decisions" / f"DECISION-{decision_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

    def staged_sealed(self, sb: Path) -> dict:
        """R16(4)：跑钩子场景前，先确认钩子真的看见了暂存的结界文件。"""
        code = "import sys,json;sys.path.insert(0,'.');from v2.tools import verify_staged as v;print(json.dumps(v.staged_sealed()))"
        out = self.py(sb, "-c", code).stdout.strip()
        try:
            return json.loads(out)
        except ValueError:
            return {"__error__": out[-200:]}

    def commit(self, sb: Path, approval: str) -> tuple[int, str]:
        env = {**os.environ, "V2_SEAL_APPROVAL": approval, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        proc = self.git(sb, "commit", "-q", "-m", "probe", env=env)
        detail = " / ".join(l.strip() for l in proc.stderr.strip().splitlines() if l.strip())
        return proc.returncode, detail

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        self.results.append(ok)
        self.log(f"[{'PASS' if ok else 'FAIL'}] {name}")
        if detail:
            self.log(f"        | {detail[:140]}")
        return ok

    # ---------------------------------------------------------------- 场景
    def hook_case(self, name: str, after: dict, expect_ok: bool) -> bool:
        sb, _, _ = self.build_tree()
        try:
            with (sb / PROTO).open("a", encoding="utf-8") as h:
                h.write("\n# probe\n")
            tampered = hashlib.sha256((sb / PROTO).read_bytes()).hexdigest()
            self.write_decision(sb, "T", changed_files=[PROTO], sha256_after=after)
            self.git(sb, "add", "-A")  # R16(4)：必须暂存，钩子读的是索引
            seen = self.staged_sealed(sb)
            if not self.check(f"{name} · 钩子识别到暂存的结界文件", bool(seen) and "__error__" not in seen, json.dumps(seen, ensure_ascii=False)):
                return False
            code, detail = self.commit(sb, "T")
            _ = tampered
            return self.check(name, (code == 0) == expect_ok, detail)
        finally:
            self.destroy_all()

    def verify_attack(self) -> bool:
        """VERDICT-06 §1.5 路径 β：篡改引擎 + 手写锁 + 清空 pending + 一张批准了另一内容的单。"""
        sb, _, _ = self.build_tree()
        try:
            with (sb / ENGINE).open("a", encoding="utf-8") as h:
                h.write("\n# tamper\n")
            scan = self.py(sb, "-c", "import sys,json;sys.path.insert(0,'.');from v2.tools import lock;print(json.dumps(lock.scan()))").stdout
            (sb / "v2" / "locks" / "seal.lock.json").write_text(json.dumps(json.loads(scan), indent=2), encoding="utf-8")
            (sb / "v2" / "locks" / "PENDING-APPROVALS.json").write_text('{"items": []}', encoding="utf-8")
            self.write_decision(sb, "X", changed_files=[ENGINE], sha256_after={ENGINE: "f" * 64})
            proc = self.py(sb, "v2/tools/lock.py")
            out = proc.stdout + proc.stderr
            ok = self.check("R13/R17  手写锁攻击 → lock.py EXIT=1", proc.returncode == 1, out.strip().splitlines()[-1] if out.strip() else "")
            ok &= self.check("R13/R17  消息点名 engine/envelope.py", "engine/envelope.py" in out and "未被任何一张已批准的审批单批准" in out)
            return ok
        finally:
            self.destroy_all()

    def two_legitimate_changes(self) -> bool:
        """R17 核心验收：同一文件两次合法改动各自获批，第 2 次 verify 不得因第 1 次的旧单报红。

        注意：worktree 带着真实的 PENDING（事件 A）。本场景只测“内容校验”这一步，
        必须先清空 PENDING —— 否则退出码是 2（待审批），与内容校验无关，会掩盖真实结果。
        清空后若内容校验通过才是 0；若旧单报红则是 1。
        """
        sb, _, _ = self.build_tree()
        try:
            v1, v2 = "1" * 64, "2" * 64
            (sb / "v2" / "locks" / "PENDING-APPROVALS.json").write_text('{"items": []}', encoding="utf-8")
            # 真实的 pending 审批单 A 也移走：本场景只留 D1、D2
            real = sb / "v2" / "locks" / "decisions" / "DECISION-A-form-bit-order.json"
            if real.exists():
                real.unlink()
            self.write_decision(sb, "D1", changed_files=[PROTO], sha256_after={PROTO: v1})
            self.write_decision(sb, "D2", changed_files=[PROTO], sha256_after={PROTO: v2})
            code = (
                "import sys,json;sys.path.insert(0,'.');from v2.tools import lock;"
                "d=json.loads(json.dumps(lock.scan()));d['core']['core/protocol.py']='" + v2 + "';"
                "lock.LOCK.write_text(json.dumps(d),encoding='utf-8');"
                "lock.scan=lambda:d;"
                "c,p=lock.verify();print(c,json.dumps(p,ensure_ascii=False))"
            )
            out = self.py(sb, "-c", code).stdout.strip()
            ok = out.startswith("0")
            ok &= self.check("R17  两次合法改动后 verify EXIT=0（旧单不报红）", out.startswith("0"), out)
            # 对照：删掉批准 v2 的单 D2 → 内容 v2 无人批准 → 必须是 1。证明上面的 0 不是假通过。
            (sb / "v2" / "locks" / "decisions" / "DECISION-D2.json").unlink()
            out2 = self.py(sb, "-c", code).stdout.strip()
            ok &= self.check("R17  对照：移走批准 v2 的单后 → verify EXIT=1", out2.startswith("1"), out2)
            return ok
        finally:
            self.destroy_all()

    def empty_changed_files(self) -> bool:
        sb, _, _ = self.build_tree()
        try:
            self.write_decision(sb, "E", changed_files=[], sha256_after={})
            code = "import sys,json;sys.path.insert(0,'.');from v2.tools import lock;c,p=lock.verify();print(c,json.dumps(p,ensure_ascii=False))"
            out = self.py(sb, "-c", code).stdout.strip()
            return self.check("R17  changed_files=[] 的 approved 单 → verify EXIT=1", out.startswith("1") and "changed_files 为空" in out, out)
        finally:
            self.destroy_all()

    # ---------------------------------------------------------------- 主流程
    def run(self) -> int:
        self.log(f"acceptance: {self.accept_id}")
        self.log(f"repo HEAD : {self.git(self.repo, 'rev-parse', '--short', 'HEAD').stdout.strip()}")
        sb, copied, removed = self.build_tree()
        head_status = self.git(self.repo, "status", "--porcelain", "--", *SCOPE).stdout.splitlines()
        self.log(f"待提交改动 : {len(head_status)} 项（覆盖 {copied}，删除 {removed}）")
        for line in head_status[:40]:
            self.log(f"    {line}")
        self.destroy_all()

        try:
            self.hook_case("R8-a  sha256_after={{}} → 拒绝", {}, False)
            self.hook_case("R8-b  中文占位 → 拒绝", {PROTO: "（基线提交之前无版本记录）"}, False)
            self.hook_case("R8-c  声明的是别的内容 → 拒绝", {PROTO: "0" * 64}, False)
            self.hook_case("R8-d  合规单 → 放行", {"__tampered__": True}, True)
            self.verify_attack()
            self.two_legitimate_changes()
            self.empty_changed_files()
        finally:
            self.destroy_all()

        passed = sum(self.results)
        self.log()
        self.log(f"验收: {passed}/{len(self.results)}")
        return 0 if passed == len(self.results) else 1


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    accept_id, repo = sys.argv[1], Path(sys.argv[2]).resolve()
    acc = Acceptance(repo, accept_id)
    # “合规单”场景需要“篡改后的真实哈希”，用哨兵在 hook_case 内替换
    original_hook_case = acc.hook_case

    def hook_case(name, after, expect_ok):
        if after == {"__tampered__": True}:
            sb, _, _ = acc.build_tree()
            try:
                with (sb / PROTO).open("a", encoding="utf-8") as h:
                    h.write("\n# probe\n")
                tampered = hashlib.sha256((sb / PROTO).read_bytes()).hexdigest()
                acc.write_decision(sb, "T", changed_files=[PROTO], sha256_after={PROTO: tampered})
                acc.git(sb, "add", "-A")
                seen = acc.staged_sealed(sb)
                if not acc.check(f"{name} · 钩子识别到暂存的结界文件", bool(seen) and "__error__" not in seen, json.dumps(seen, ensure_ascii=False)):
                    return False
                code, detail = acc.commit(sb, "T")
                return acc.check(name, code == 0, detail)
            finally:
                acc.destroy_all()
        return original_hook_case(name, after, expect_ok)

    acc.hook_case = hook_case  # type: ignore[method-assign]
    try:
        code = acc.run()
    finally:
        acc.destroy_all()
    log_path = ACCEPTANCE_DIR / f"{accept_id}.log"
    log_path.write_text("\n".join(acc.lines) + "\n", encoding="utf-8")
    print(f"LOG: {log_path}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
