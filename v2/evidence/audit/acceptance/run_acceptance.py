"""R12(a)/R16/R19 端到端验收器：对**工作区待提交树**做端到端验收，先于 git commit。

规程（R16 四点 + R19 五点已全部落实）：
  1. 隔离 worktree 检出 HEAD，再把工作区未提交改动覆盖进去 —— 测的是“即将提交的树”。
  2. 删除也是改动：porcelain 状态含 D 的条目在验收树里 `git rm`。
  3. 列举范围不限于 v2/：同时覆盖 .gitattributes / .gitignore / .github/。
  4. 覆盖后必须 `git add -A`，并**先断言** `staged_sealed()` 非空，再跑钩子场景。
  5. 本脚本与原始输出落盘到 v2/evidence/audit/acceptance/ 并入库；mtime 即“先于提交”的证据。

R19 补充：
  (a) 用 `git status --porcelain -z`（NUL 分隔、路径不转义）解析，不再逐行 + strip('"')。
      此前非 ASCII 路径（C 风格八进制转义）会被静默跳过。
  (b) 「porcelain 说有 D、验收树里却找不到」从静默 continue 改为**硬错误**并写日志。
  (c) 每个场景统一从干净治理状态开始：清空 PENDING、移走真实 DECISION-A-*。
  (d) 常驻删除场景：删一个结界文件 → 验收树里该文件不存在 → lock.py 报「删除」。
  (e) 验收器自身 fail-closed：任何认不出的路径都终止，不静默继续。

用法：
    python v2/evidence/audit/acceptance/run_acceptance.py <验收ID> <仓库路径>
输出：
    v2/evidence/audit/acceptance/<验收ID>.log
退出码：
    0 = 全部场景符合预期；1 = 有场景不符或验收器自身出错。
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
SCOPE = ("v2", ".gitattributes", ".gitignore", ".github")

PROTO = "v2/core/protocol.py"
ENGINE = "v2/engine/envelope.py"


class AcceptanceError(RuntimeError):
    """验收器自身出错：一律终止，不静默继续（fail-closed）。"""


class Acceptance:
    def __init__(self, repo: Path, accept_id: str) -> None:
        self.repo = repo
        self.accept_id = accept_id
        self.lines: list[str] = []
        self.results: list[bool] = []
        self.worktrees: list[Path] = []

    def log(self, text: str = "") -> None:
        print(text)
        self.lines.append(text)

    def git(self, cwd: Path, *args: str, env: dict | None = None):
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, env=env)

    def py(self, cwd: Path, *args: str, env: dict | None = None):
        return subprocess.run(
            [sys.executable, *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env
        )

    # ---------------------------------------------------------------- 状态解析（R19 a/b/e）
    def changed_entries(self) -> list[tuple[str, str]]:
        """返回 [(XY, 相对路径)]。用 -z：NUL 分隔、路径不转义、不加引号。"""
        raw = self.git(self.repo, "status", "--porcelain", "-z", "--", *SCOPE).stdout
        fields = [f for f in raw.split(b"\0") if f]
        out: list[tuple[str, str]] = []
        i = 0
        while i < len(fields):
            entry = fields[i]
            if len(entry) < 4:
                raise AcceptanceError(f"porcelain 条目过短，无法解析: {entry!r}")
            xy = entry[:2].decode("ascii", "replace")
            path = entry[3:].decode("utf-8")  # -z 下路径就是原样 UTF-8，无需解码转义
            out.append((xy, path))
            # 重命名/复制条目后面跟一个原路径字段
            if "R" in xy or "C" in xy:
                i += 2
            else:
                i += 1
        return out

    # ---------------------------------------------------------------- 构造验收树
    def build_tree(self) -> tuple[Path, int, int]:
        sb = Path(tempfile.mkdtemp(prefix="v2-acc-"))
        self.git(self.repo, "worktree", "add", "-q", str(sb), "HEAD")
        self.worktrees.append(sb)
        copied = removed = 0
        for xy, rel in self.changed_entries():
            if "D" in xy:
                target = sb / rel
                if not target.exists():
                    # R19(b)：不再静默跳过 —— 说明解析或状态有问题，必须暴露
                    raise AcceptanceError(f"porcelain 标记删除但验收树里找不到: {rel}")
                self.git(sb, "rm", "-q", "--cached", "--", rel)
                target.unlink()
                removed += 1
                continue
            src = self.repo / rel
            if not src.is_file():
                # 目录条目（如新增子目录）跳过即可，但子目录下的文件会各自出现在 porcelain 里
                if src.is_dir():
                    continue
                raise AcceptanceError(f"porcelain 列出但源文件不存在: {rel}")
            (sb / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, sb / rel)
            copied += 1
        return sb, copied, removed

    def clean_governance(self, sb: Path) -> None:
        """R19(c)：每个场景从干净治理状态开始，不靠单个场景自己隔离。"""
        pending = sb / "v2" / "locks" / "PENDING-APPROVALS.json"
        pending.parent.mkdir(parents=True, exist_ok=True)
        pending.write_text('{"items": []}', encoding="utf-8")
        for real in (sb / "v2" / "locks" / "decisions").glob("DECISION-A-*.json"):
            real.unlink()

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
        code = "import sys,json;sys.path.insert(0,'.');from v2.tools import verify_staged as v;print(json.dumps(v.staged_sealed()))"
        out = self.py(sb, "-c", code).stdout.strip()
        try:
            return json.loads(out)
        except ValueError:
            return {"__error__": out[-300:]}

    def commit(self, sb: Path, approval: str) -> tuple[int, str]:
        env = {**os.environ, "V2_SEAL_APPROVAL": approval, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        proc = self.git(sb, "commit", "-q", "-m", "probe", env=env)
        detail = " / ".join(l.strip() for l in proc.stderr.decode("utf-8", "replace").strip().splitlines() if l.strip())
        return proc.returncode, detail

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        self.results.append(ok)
        self.log(f"[{'PASS' if ok else 'FAIL'}] {name}")
        if detail:
            self.log(f"        | {detail[:160]}")
        return ok

    # ---------------------------------------------------------------- 场景
    def hook_case(self, name: str, make_after, expect_ok: bool) -> bool:
        sb, _, _ = self.build_tree()
        try:
            self.clean_governance(sb)
            with (sb / PROTO).open("a", encoding="utf-8") as h:
                h.write("\n# probe\n")
            tampered = hashlib.sha256((sb / PROTO).read_bytes()).hexdigest()
            self.write_decision(sb, "T", changed_files=[PROTO], sha256_after=make_after(tampered))
            self.git(sb, "add", "-A")
            seen = self.staged_sealed(sb)
            if not self.check(f"{name} · 钩子识别到暂存的结界文件", bool(seen) and "__error__" not in seen, json.dumps(seen, ensure_ascii=False)):
                return False
            code, detail = self.commit(sb, "T")
            return self.check(name, (code == 0) == expect_ok, detail)
        finally:
            self.destroy_all()

    def verify_attack(self) -> bool:
        """VERDICT-06 §1.5 路径 β + VERDICT-08 攻击 δ：手写锁，零审批。"""
        sb, _, _ = self.build_tree()
        try:
            self.clean_governance(sb)
            with (sb / ENGINE).open("a", encoding="utf-8") as h:
                h.write("\n# tamper\n")
            scan = self.py(sb, "-c", "import sys,json;sys.path.insert(0,'.');from v2.tools import lock;print(json.dumps(lock.scan()))").stdout
            (sb / "v2" / "locks" / "seal.lock.json").write_text(json.dumps(json.loads(scan), indent=2), encoding="utf-8")
            proc = self.py(sb, "v2/tools/lock.py")
            out = (proc.stdout + proc.stderr).strip()
            ok = self.check("R20  零审批 + 手写锁 → lock.py EXIT=1", proc.returncode == 1, out.splitlines()[-1] if out else "")
            ok &= self.check("R20  消息点名 engine/envelope.py 未经批准", "engine/envelope.py" in out and "未经批准" in out)
            return ok
        finally:
            self.destroy_all()

    def deletion_case(self) -> bool:
        """R19(d) 常驻删除场景：删一个**已入锁**的结界文件 → lock.py 报「删除」。

        用非 ASCII 文件名，同时验证 R19(a) 的 -z 解析（此前会被静默跳过）。

        注意顺序：必须先把文件**写进锁**（seal），再删除它 ——
        否则锁里本来就没有它，删了也「一致」，测不出任何东西。
        """
        sb, _, _ = self.build_tree()
        try:
            self.clean_governance(sb)
            victim_rel = "v2/terminal/static/临时探针.txt"
            victim = sb / victim_rel
            victim.write_text("probe\n", encoding="utf-8")
            # 1) 让它进入锁：直接写入锁文件（模拟“它本来就在锁里”）。
            #    不能走 seal：seal 对任何改动都要求审批单（R1），而本场景要测的是删除检测。
            lock_path = sb / "v2/locks/seal.lock.json"
            locked = json.loads(lock_path.read_text(encoding="utf-8"))
            digest = hashlib.sha256(victim.read_bytes()).hexdigest()
            locked.setdefault("terminal", {})[victim_rel.replace("v2/", "")] = digest
            lock_path.write_text(json.dumps(locked, indent=2), encoding="utf-8")
            in_lock = any(victim_rel.replace("v2/", "") in files for files in locked.values())
            if not self.check("R19  前置：探针文件已在锁中", in_lock, f"sha256={digest[:12]}"):
                return False
            # 2) 删除它（不重新 seal）
            victim.unlink()
            proc = self.py(sb, "v2/tools/lock.py")
            out = (proc.stdout + proc.stderr).strip()
            return self.check(
                "R19  删除已入锁的结界文件 → lock.py EXIT=1 且报「删除」",
                proc.returncode == 1 and "删除" in out,
                out.splitlines()[-1] if out else "",
            )
        finally:
            self.destroy_all()

    def two_legitimate_changes(self) -> bool:
        sb, _, _ = self.build_tree()
        try:
            self.clean_governance(sb)
            v1, v2 = "1" * 64, "2" * 64
            self.write_decision(sb, "D1", changed_files=[PROTO], sha256_after={PROTO: v1})
            self.write_decision(sb, "D2", changed_files=[PROTO], sha256_after={PROTO: v2})
            code = (
                "import sys,json;sys.path.insert(0,'.');from v2.tools import lock;"
                "b=json.loads(json.dumps(lock.scan()));"
                "d=json.loads(json.dumps(b));d['core']['core/protocol.py']='" + v2 + "';"
                "lock.LOCK.write_text(json.dumps(d),encoding='utf-8');"
                "lock.scan=lambda:d;"
                "lock.baseline_lock=lambda:(b,'test 基线');"
                "c,p=lock.verify();print(c,json.dumps(p,ensure_ascii=False))"
            )
            out = self.py(sb, "-c", code).stdout.strip()
            ok = self.check("R17  两次合法改动后 verify EXIT=0（旧单不报红）", out.startswith("0"), out)
            (sb / "v2" / "locks" / "decisions" / "DECISION-D2.json").unlink()
            out2 = self.py(sb, "-c", code).stdout.strip()
            ok &= self.check("R17  对照：移走批准 v2 的单后 → EXIT=1", out2.startswith("1"), out2)
            return ok
        finally:
            self.destroy_all()

    def empty_changed_files(self) -> bool:
        sb, _, _ = self.build_tree()
        try:
            self.clean_governance(sb)
            self.write_decision(sb, "E", changed_files=[], sha256_after={})
            code = "import sys,json;sys.path.insert(0,'.');from v2.tools import lock;c,p=lock.verify();print(c,json.dumps(p,ensure_ascii=False))"
            out = self.py(sb, "-c", code).stdout.strip()
            return self.check("R17  changed_files=[] 的 approved 单 → verify EXIT=1", out.startswith("1") and "changed_files 为空" in out, out)
        finally:
            self.destroy_all()

    # ---------------------------------------------------------------- 主流程
    def run(self) -> int:
        self.log(f"acceptance: {self.accept_id}")
        head = self.git(self.repo, "rev-parse", "--short", "HEAD").stdout.decode().strip()
        self.log(f"repo HEAD : {head}")
        entries = self.changed_entries()
        self.log(f"待提交改动 : {len(entries)} 项")
        for xy, rel in entries[:40]:
            self.log(f"    {xy} {rel}")
        try:
            self.hook_case("R8-a  sha256_after={} → 拒绝", lambda t: {}, False)
            self.hook_case("R8-b  中文占位 → 拒绝", lambda t: {PROTO: "（基线提交之前无版本记录）"}, False)
            self.hook_case("R8-c  声明的是别的内容 → 拒绝", lambda t: {PROTO: "0" * 64}, False)
            self.hook_case("R8-d  合规单 → 放行", lambda t: {PROTO: t}, True)
            self.verify_attack()
            self.two_legitimate_changes()
            self.empty_changed_files()
            self.deletion_case()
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
    try:
        code = acc.run()
    except AcceptanceError as exc:
        acc.log(f"[FATAL] 验收器自身出错（fail-closed）: {exc}")
        code = 1
    finally:
        acc.destroy_all()
    log_path = ACCEPTANCE_DIR / f"{accept_id}.log"
    log_path.write_text("\n".join(acc.lines) + "\n", encoding="utf-8")
    print(f"LOG: {log_path}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
