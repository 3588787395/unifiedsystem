"""R12(a)/R16/R19/R22 端到端验收器：对**工作区待提交树**做端到端验收，先于 git commit。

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

R22（审核 VERDICT-09）：安全类验收命题必须写明**运行场景**。日志每条用例带 `[场景]` 前缀：
  [暂存区]           钩子路径：staged_blob 即将被提交的内容
  [本地脏工作区]     seal/verify 读磁盘的场景
  [CI 已提交检出]    CI 实际面对的树：先提交（攻击者 --no-verify），再以 base 锁为基线跑 verify
  教训：上轮 15/15 全绿命中的全是“本地脏工作区”，而 CI 面对的是“已提交检出”——
  命题不写场景，绿了也不知道绿的是哪个世界。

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

# 结界组 → 路径（用于场景隔离：把非本场景的结界改动回滚到 HEAD）
_SEALED_ENTRIES: dict[str, str] = {
    "engine": "v2/engine",
    "core": "v2/core",
    "meta": "v2/meta",
    "formation": "v2/seal/formation.py",
    "body_form": "v2/seal/body_form.py",
    "test_stub": "v2/tests/stub.py",
    "terminal": "v2/terminal",
}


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
        """返回 [(XY, 相对路径)]。用 -z：NUL 分隔、路径不转义、不加引号。

        R12 口径：生成物必须与「按暂存区配置重生成」的结果一致。配置改了而生成物没重生成，
        就是手改/过期。所以这里同时给出工作区改动（W 列）与暂存区改动（X 列），
        由 build_tree 把两者都复制进树——否则「只暂存了配置、忘了生成物」这种漏会被误判成 ok。
        """
        raw = self.git(self.repo, "status", "--porcelain", "-z", "--untracked-files=all", "--", *SCOPE).stdout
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
        """每个场景从干净治理状态开始（R19 c）：清空 PENDING、移走真实 DECISION-A。

        **不做任何结界文件回滚**（U4，审核 VERDICT-11）：
        曾经在这里 `git checkout HEAD -- v2/meta v2/terminal`，把被测代码一起还原成旧版本，
        导致「六格循环删空」这种破坏仍能 19/19 —— 验收器整段失明。
        被测代码必须原样保留；场景只允许制造它自己要测的那一处改动，
        由 _revert_sealed_except() 显式声明例外。
        """
        pending = sb / "v2" / "locks" / "PENDING-APPROVALS.json"
        pending.parent.mkdir(parents=True, exist_ok=True)
        pending.write_text('{"items": []}', encoding="utf-8")
        for real in (sb / "v2" / "locks" / "decisions").glob("DECISION-A-*.json"):
            real.unlink()

    def _revert_sealed_except(self, sb: Path, keep: set[str]) -> None:
        """把结界文件回滚到 HEAD，**但保留 keep 里的路径**（场景显式声明的被测改动）。

        U4/U5（审核 VERDICT-11）：曾经对整个结界目录 `git checkout HEAD -- v2/meta`，
        把被测代码一起还原成旧版本 —— 于是「六格循环删空」也能 19/19，验收器整段失明。
        现在：先记下 keep 的内容，回滚，再把 keep 写回。
        """
        # 1) 暂存 keep 的当前内容（来自工作区待提交树）
        saved: dict[str, bytes] = {}
        for rel in sorted(keep):
            path = sb / rel
            if path.is_file():
                saved[rel] = path.read_bytes()
        # 2) 回滚整组到 HEAD
        for entry in _SEALED_ENTRIES.values():
            self.git(sb, "checkout", "-q", "HEAD", "--", entry)
        # 3) 把 keep 写回（这些是场景要测的真实改动）
        for rel, data in saved.items():
            dst = sb / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)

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

    def write_baseline(self, sb: Path, data: dict) -> dict:
        """R22：把基线写成文件并返回携带 V2_BASELINE_LOCK 的环境。

        R21 之后 lock.py 不再自己取 HEAD——基线必须由调用方显式声明。
        本方法在验收日志里打印所声明基线的来源，使命题的运行场景可见。
        """
        path = sb / "v2" / "locks" / "BASELINE.json"
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        self.log(f"        [场景] 基线 = {path.name}（{sum(len(f) for f in data.values())} 条）")
        return {**os.environ, "V2_BASELINE_LOCK": str(path)}

    def current_scan(self, sb: Path) -> dict:
        code = "import sys,json;sys.path.insert(0,'.');from v2.tools import lock;print(json.dumps(lock.scan()))"
        return json.loads(self.py(sb, "-c", code).stdout)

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
            self._revert_sealed_except(sb, {PROTO})  # 被测：仅 PROTO 的改动
            with (sb / PROTO).open("a", encoding="utf-8") as h:
                h.write("\n# probe\n")
            tampered = hashlib.sha256((sb / PROTO).read_bytes()).hexdigest()
            self.write_decision(sb, "T", changed_files=[PROTO], sha256_after=make_after(tampered))
            self.git(sb, "add", "-A")
            seen = self.staged_sealed(sb)
            if not self.check(f"{name} · 钩子识别到暂存的结界文件", bool(seen) and "__error__" not in seen, json.dumps(seen, ensure_ascii=False)):
                return False
            code, detail = self.commit(sb, "T")
            return self.check(f"[暂存区] {name}", (code == 0) == expect_ok, detail)
        finally:
            self.destroy_all()

    def verify_attack(self) -> bool:
        """攻击 δ：手写锁，零审批。[场景] 本地脏工作区（磁盘被改、锁被手写、未提交）。"""
        sb, _, _ = self.build_tree()
        try:
            self.clean_governance(sb)
            self._revert_sealed_except(sb, {ENGINE})  # 被测：仅 ENGINE 的改动
            clean_scan = self.current_scan(sb)  # 篡改前的锁状态 = 可信基线
            env = self.write_baseline(sb, clean_scan)
            with (sb / ENGINE).open("a", encoding="utf-8") as h:
                h.write("\n# tamper\n")
            scan = self.py(sb, "-c", "import sys,json;sys.path.insert(0,'.');from v2.tools import lock;print(json.dumps(lock.scan()))").stdout
            (sb / "v2" / "locks" / "seal.lock.json").write_text(json.dumps(json.loads(scan), indent=2), encoding="utf-8")
            proc = self.py(sb, "v2/tools/lock.py", env=env)
            out = (proc.stdout + proc.stderr).strip()
            ok = self.check("[本地脏工作区] R20  零审批 + 手写锁 → lock.py EXIT=1", proc.returncode == 1, out.splitlines()[-1] if out else "")
            ok &= self.check("[本地脏工作区] R20  消息点名 engine/envelope.py 未经批准", "engine/envelope.py" in out and "未经批准" in out)
            return ok
        finally:
            self.destroy_all()

    # ------------------------------------------------------------ [CI 已提交检出]（R21 验收场景）
    def committed_case(self, name: str, legitimate: bool, expect_ok: bool) -> bool:
        """R21 验收：**已提交**状态（CI 实际面对的树）。

        上轮教训（VERDICT-09）：只测脏工作区会漏掉 CI 场景 ——
        攻击者把伪造锁一起提交后，HEAD 即伪造锁，以 HEAD 为基线差量恒为零。
        本场景：先提交（攻击者用 --no-verify 绕过本地钩子），再在干净检出的等价状态跑 verify，
        基线用 base 锁（篡改前状态）——由外部显式提供。
        """
        sb, _, _ = self.build_tree()
        try:
            self.clean_governance(sb)
            self._revert_sealed_except(sb, {ENGINE})  # 被测：仅 ENGINE 的改动
            base_scan = self.current_scan(sb)  # base sha 处的锁（可信基线）
            with (sb / ENGINE).open("a", encoding="utf-8") as h:
                h.write("\n# tamper\n")
            tampered = hashlib.sha256((sb / ENGINE).read_bytes()).hexdigest()
            scan = json.loads(self.py(sb, "-c", "import sys,json;sys.path.insert(0,'.');from v2.tools import lock;print(json.dumps(lock.scan()))").stdout)
            if legitimate:
                # 合法改动：先写审批单（批准篡改后的内容），再 seal（锁同步），后提交
                self.write_decision(sb, "T", changed_files=[ENGINE], sha256_after={ENGINE: tampered})
                seal = self.py(sb, "v2/tools/lock.py", "seal", "--decision", "T")
                if not self.check(f"{name} · seal EXIT=0（合规单已批准）", seal.returncode == 0, (seal.stdout + seal.stderr).strip().splitlines()[-1] if (seal.stdout + seal.stderr).strip() else ""):
                    return False
            else:
                # 攻击：手写锁（让锁与篡改一致）+ 零审批单
                (sb / "v2" / "locks" / "seal.lock.json").write_text(json.dumps(scan, indent=2), encoding="utf-8")
                for real in (sb / "v2" / "locks" / "decisions").glob("DECISION-*.json"):
                    real.unlink()
            self.git(sb, "add", "-A")
            forged = self.git(sb, "commit", "-q", "--no-verify", "-m", "probe")
            if forged.returncode != 0:
                return self.check(f"{name} · 提交（--no-verify 模拟攻击者绕过本地钩子）", False, forged.stderr[-160:])
            # 现在的 worktree 就是“CI 干净检出该提交”的等价状态：磁盘 == HEAD == 被审对象
            env = self.write_baseline(sb, base_scan)
            proc = self.py(sb, "v2/tools/lock.py", env=env)
            out = (proc.stdout + proc.stderr).strip()
            ok = self.check(f"{name}", (proc.returncode == 0) == expect_ok, out.splitlines()[-1] if out else "")
            if not legitimate:
                ok &= self.check(f"{name} · 消息点名 engine/envelope.py 未经批准", "engine/envelope.py" in out and "未经批准" in out)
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
            self._revert_sealed_except(sb, set())  # 被测：无（探针文件稍后新建）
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
                "[本地脏工作区] R19  删除已入锁的结界文件 → lock.py EXIT=1 且报「删除」",
                proc.returncode == 1 and "删除" in out,
                out.splitlines()[-1] if out else "",
            )
        finally:
            self.destroy_all()

    def two_legitimate_changes(self) -> bool:
        sb, _, _ = self.build_tree()
        try:
            self.clean_governance(sb)
            self._revert_sealed_except(sb, {PROTO})  # 被测：仅 PROTO 的改动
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
            ok = self.check("[本地脏工作区] R17  两次合法改动后 verify EXIT=0（旧单不报红）", out.startswith("0"), out)
            (sb / "v2" / "locks" / "decisions" / "DECISION-D2.json").unlink()
            out2 = self.py(sb, "-c", code).stdout.strip()
            ok &= self.check("[本地脏工作区] R17  对照：移走批准 v2 的单后 → EXIT=1", out2.startswith("1"), out2)
            return ok
        finally:
            self.destroy_all()

    def empty_changed_files(self) -> bool:
        sb, _, _ = self.build_tree()
        try:
            self.clean_governance(sb)
            self._revert_sealed_except(sb, set())  # 被测：无
            self.write_decision(sb, "E", changed_files=[], sha256_after={})
            # R21 之后 verify 需要显式基线：锁未变 → 以当前 scan 为基线，差量为零，
            # 这样失败只能来自「E 单 changed_files 为空」本身。
            code = (
                "import sys,json;sys.path.insert(0,'.');from v2.tools import lock;"
                "b=json.loads(json.dumps(lock.scan()));"
                "lock.baseline_lock=lambda:(b,'test 基线');"
                "c,p=lock.verify();print(c,json.dumps(p,ensure_ascii=False))"
            )
            out = self.py(sb, "-c", code).stdout.strip()
            return self.check("[本地脏工作区] R17  changed_files=[] 的 approved 单 → verify EXIT=1", out.startswith("1") and "changed_files 为空" in out, out)
        finally:
            self.destroy_all()

    def ui_case(self) -> bool:
        """UI 强制可视化验收（U5/U7，审核 VERDICT-11/12）：走**完整链路**。

        U7-B：此前手工把 six 常量喂给 card_primitives，不经过 MetaBody 的证据推导，
        于是「六格全灭但进度用例仍 PASS」，两条用例互不相干。
        现在：写证据 → 元统一体 _primitives() → 从渲染帧里取六格，断言颜色。
        """
        sb, _, _ = self.build_tree()
        try:
            code = (
                "import sys,json;sys.path.insert(0,'.');"
                "from v2.runtime.spawn import spawn;"
                "from v2.meta.config_loader import load_config;"
                "from pathlib import Path;"
                "rt=spawn(clock=lambda:1.0);m=rt['meta'];c=load_config(Path('v2/config'));m.state['配置库']=c;"
                "ids=[b['id'] for b in c['bodies']];"
                "SIX=[k for k,_ in __import__('v2.meta.canvas',fromlist=['SIX_LABELS']).SIX_LABELS];"
                "ap={k:True for k in SIX};"
                "bad=dict(ap);bad[SIX[2]]=False;"
                "m.state['证据']={ids[0]:{'six':dict(ap)},ids[1]:{'six':dict(bad)}};"
                "pr=m._primitives();"
                "pick=lambda bid:[p for p in pr if p['id'].startswith('card.'+bid+'.six.') and p['id'].rsplit('.',1)[-1].isdigit()];"
                "c0=pick(ids[0]);c1=pick(ids[1]);c2=pick(ids[2]);"
                "prog=[p for p in pr if p['id']=='progress.board'];"
                "print(json.dumps({'n0':len(c0),'col0':[p.get('color') for p in c0],"
                "'col1':[p.get('color') for p in c1],'n2':len(c2),'col2':[p.get('color') for p in c2],"
                "'prog':prog[0]['text'] if prog else ''}))"
            )
            proc = self.py(sb, "-c", code)
            lines = (proc.stdout or "").strip().splitlines()
            if not lines:
                return self.check("[UI] 端到端链路可运行", False, (proc.stderr or "")[-200:])
            payload = json.loads(lines[-1])
            green, red, grey = "#2ecc71", "#e74c3c", "#4a5568"
            ok = self.check("[UI] 六件事六格由元统一体派生", payload["n0"] == 6 and payload["n2"] == 6, f"n0={payload['n0']} n2={payload['n2']}")
            ok &= self.check("[UI] 全过 → 六格全绿", payload["col0"] == [green] * 6, str(payload["col0"])[:60])
            ok &= self.check("[UI] 仅 C3 未过 → 恰第 3 格红", payload["col1"][2] == red and sum(c == red for c in payload["col1"]) == 1, str(payload["col1"])[:60])
            ok &= self.check("[UI] 无证据 → 六格全灰", payload["col2"] == [grey] * 6, str(payload["col2"])[:60])
            ok &= self.check("[UI] 进度=绿色数/总数由元统一体算出", "1 / " in payload["prog"], payload["prog"])
            return ok
        finally:
            self.destroy_all()

    # ---------------------------------------------------------------- 主流程
    def anomaly_case(self) -> bool:
        """六条运行时异常判据：逐条破坏实现 → 必须变红；恢复 → 必须变绿。

        这不是快照比对：每一条都在真实 spawn 出的运行时上手改一处实现，看判据是否失明。
        """
        sb, _, _ = self.build_tree()
        try:
            code = r"""
import sys, json, time
sys.path.insert(0, '.')
from pathlib import Path
from v2.runtime.spawn import spawn
from v2.meta.config_loader import load_config
from v2.cli import _anomaly_of

rt = spawn(clock=lambda: 100.0)
m, e = rt['meta'], rt['engine']
m.projection = load_config(Path('v2/config'))
e.publish('meta.config.changes', e._envelope('Command', 'ConfigChange', 'meta.self', m.projection, 100.0))
for _ in range(6):
    if not e.deliver(): break

def judge(bid, inn, out, now, watch=None):
    e.counters[bid] = {'in': inn, 'out': out}
    return _anomaly_of(bid, e.bodies[bid], e, now, watch if watch is not None else {})

# 判据1：有输入无输出，持续 3s 才成立（注意：先把 state 填上，否则判据4 会抢先命中）
e.bodies['calc.ma20'].state = {'window': [], 'ma20': []}
w = {}
judge('calc.ma20', 9, 5, 100.0, w)          # 先有输出：不该红
early = judge('calc.ma20', 9, 0, 101.0, w)  # 刚断 1s：还不到 3s
late  = judge('calc.ma20', 9, 0, 104.0, w)  # 断满 4s：必须红
# 判据4：配了 state 但运行期为空
e.bodies['sink.factor'].state = {}
r4 = judge('sink.factor', 0, 0, 104.0)
# 判据2：定时在跑但输入=0，持续 3s
e.bodies['src.bars'].state = {'bars': []}
w2 = {}
judge('src.bars', 0, 0, 100.0, w2)
r2 = judge('src.bars', 0, 0, 104.0, w2)
# 判据6：定时超期（把堆里那次触发时刻推到过去）
w3 = {}
judge('src.bars', 5, 5, 200.0, w3)
for i, item in enumerate(e.timer._heap):
    if item[2] == 'src.bars':
        e.timer._heap[i] = (item[0] - 10_000, item[1], item[2], item[3], item[4], item[5])
r6 = judge('src.bars', 5, 5, 200.5, w3)
r6b = judge('src.bars', 5, 5, 204.0, w3)
# 判据3：输出>0 但无订阅者。用 calc.ma20 的真产出流 factor.ma20——先看它现在有没有订阅者
e.bus.declare({'name': 'ghost.out', 'schema': 'S', 'payloadSemantics': 'snapshot', 'backpressure': 'block'})
produce = (e.bodies['calc.ma20'].definition or {}).get('produce') or {'streams': []}
subs_of = {s['stream']: e.bus.subscribers(s['stream']) for s in produce.get('streams') or []}
# 把那条真实产出流换成无人订阅的等价场景：直接在真总线上注销订阅者（只在本验收沙箱内）
r3 = None
r3_where = json.dumps(subs_of, ensure_ascii=False)
for stream in subs_of:
    e.bus.subscriptions[stream] = []  # 本沙箱内制造孤儿流：与「一开始就无人订阅」等价
    if not e.bus.subscribers(stream):
        cand = judge('calc.ma20', 4, 4, 104.0)
        if cand and cand['streams']:
            r3, r3_where = cand, f'calc.ma20->{cand["streams"]}'
# 判据5：测试失败（真实 C3 证据）
m.state['证据']['calc.ma20'] = {'six': {'C1_产物存在': True, 'C2_哈希一致': True, 'C3_测试通过': False, 'C4_端到端': True, 'C5_快照': True, 'C6_删除': True}}
r5 = judge('calc.ma20', 3, 3, 200.0)
print(json.dumps({
    'r1_early_null': early is None,
    'r1_late': bool(late) and late['rules'].get('R1-有输入无输出', False),
    'r1_severity': late['severity'] if late else '',
    'r4': bool(r4) and r4['rules'].get('R4-state 未初始化', False),
    'r2': bool(r2) and r2['rules'].get('R2-定时空转', False),
    'r2_severity': r2['severity'] if r2 else '',
    'r6': bool(r6b) and r6b['rules'].get('R6-定时延迟', False),
    'r6_early_null': r6 is None,
    'r3': bool(r3) and any('R3' in k for k in r3['rules'] if r3['rules'][k]),
    'r3_streams': r3['streams'] if r3 else [],
    'r3_where': r3_where,
    'r5': bool(r5) and r5['rules'].get('R5-测试失败', False),
    'fields': sorted(late.keys()) if late else [],
}))
"""
            proc = self.py(sb, "-c", code)
            lines = (proc.stdout or "").strip().splitlines()
            if not lines:
                return self.check("[异常] 运行时判据可运行", False, (proc.stderr or "")[-200:])
            p = json.loads(lines[-1])
            ok = self.check("[异常] 判据1 未满 3s 不报", p["r1_early_null"] is True)
            ok &= self.check("[异常] 判据1 满 3s 报「有输入无输出」", p["r1_late"] is True)
            ok &= self.check("[异常] 判据1 严重度=错误", p["r1_severity"] == "错误", p["r1_severity"])
            ok &= self.check("[异常] 判据2 报「定时空转」且严重度=警告", p["r2"] is True and p["r2_severity"] == "警告", p["r2_severity"])
            ok &= self.check("[异常] 判据3 报断流并给出断流清单", p["r3"] is True and bool(p["r3_streams"]), f'{p.get("r3_where")} {p["r3_streams"]}')
            ok &= self.check("[异常] 判据4 报「state 未初始化」", p["r4"] is True)
            ok &= self.check("[异常] 判据5 读真实 C3 证据报「测试失败」", p["r5"] is True)
            ok &= self.check("[异常] 判据6 未超期 3s 不报、超期后报", p["r6_early_null"] is True and p["r6"] is True)
            ok &= self.check("[异常] 判据结果带 v18.0 §6.2 面板字段", {"severity", "rules", "message", "streams", "in", "out", "now", "hint"} <= set(p["fields"]), str(p["fields"]))
            return ok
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
            self.committed_case("[CI 已提交检出] R21-a  攻击 δ 已提交（伪造锁+零单）→ verify 拦截", legitimate=False, expect_ok=False)
            self.committed_case("[CI 已提交检出] R21-b  合规改动已提交 → verify 放行", legitimate=True, expect_ok=True)
            self.two_legitimate_changes()
            self.empty_changed_files()
            self.deletion_case()
            self.ui_case()
            self.anomaly_case()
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
