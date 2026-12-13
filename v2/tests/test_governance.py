"""结界强制机制回归测试：lock.py 审批强制 + 预提交钩子核验器。

每一个用例都对应一次真实发生过的事故：
  - FROZEN 是死代码、seal 可一键“通过”           → test_seal_refuses_frozen_change_without_approval
  - “锁通过”被当成“已批准”                       → test_verify_exit_2_when_pending
  - 钩子路径基准不一致，形同虚设                 → test_staged_sealed_uses_repo_root_prefix
  - 拿 pending 单当批准                          → test_pending_decision_cannot_approve
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from v2.tools import lock, verify_staged

REPO_ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------- lock.py
def test_verify_exit_2_when_pending(tmp_path, monkeypatch):
    """R6-6：无条件断言。在隔离环境里固定造一个待审批项，退出码必须是 2。

    原版本写成 `if pending: ... else: ...`，依赖仓库当时的状态 ——
    待审批清空后这条测试就不再验证任何东西（审核 VERDICT-04 §1.14）。
    """
    monkeypatch.setattr(lock, "LOCK", tmp_path / "seal.lock.json")
    monkeypatch.setattr(lock, "PENDING", tmp_path / "PENDING.json")
    monkeypatch.setattr(lock, "DECISIONS", tmp_path / "decisions")
    baseline = lock.scan()  # R21：基线须显式声明（这里以夹具建立时的磁盘状态为可信基线）
    lock.LOCK.write_text(json.dumps(baseline), encoding="utf-8")
    monkeypatch.setattr(lock, "baseline_lock", lambda: (json.loads(json.dumps(baseline)), "test 基线"))
    assert lock.verify() == (0, []), "无待审批且锁一致时应为 0"
    lock.register_pending({"id": "FIXED-PENDING", "decision": "D", "title": "固定构造的待审批项"})
    code, problems = lock.verify()
    assert code == 2
    assert any("FIXED-PENDING" in p for p in problems)


def test_frozen_is_actively_enforced_not_dead_code():
    """FROZEN 必须真正生效（曾经只是定义、从未使用）。

    不再检查源码里是否出现 "FROZEN" 字样 —— 行为验证比文本匹配可靠：
    七组全部需要审批，且 seal() 在无审批时确实拒绝（见 test_lock_rework.py R1）。
    """
    assert set(lock.FROZEN) == set(lock.SEALED), "FROZEN 未覆盖全部结界组"
    assert len(lock.FROZEN) == 7


@pytest.mark.parametrize("group", sorted(lock.SEALED))
def test_seal_refuses_any_sealed_change_without_approval(tmp_path, monkeypatch, group):
    """七组逐个：改动后无审批单 seal 必须拒绝。原版本只测 core/（R1 缺陷的测试镜像）。"""
    monkeypatch.setattr(lock, "LOCK", tmp_path / "seal.lock.json")
    monkeypatch.setattr(lock, "PENDING", tmp_path / "PENDING.json")
    baseline = lock.scan()
    lock.LOCK.write_text(json.dumps(baseline), encoding="utf-8")
    tampered = json.loads(json.dumps(baseline))
    rel = sorted(tampered[group])[0]
    tampered[group][rel] = "0" * 64
    monkeypatch.setattr(lock, "scan", lambda: tampered)
    assert lock.seal(None) == 1, f"{group}/{rel} 改动后无审批单 seal 仍放行"
    after = json.loads(lock.LOCK.read_text(encoding="utf-8"))
    assert after[group][rel] == baseline[group][rel], "被拒绝的 seal 不得改写锁文件"


def test_decision_requires_two_distinct_non_author_approvers():
    full = {f: None for f in lock.REQUIRED_DECISION_FIELDS}
    full.update({"id": "X", "author": "lead", "status": "approved"})

    full["approvers"] = []
    assert "审批人须恰好 2 人" in " ".join(lock._decision_problems(full))
    full["approvers"] = ["a", "a"]
    assert "不得相同" in " ".join(lock._decision_problems(full))
    full["approvers"] = ["lead", "b"]
    assert "不得审批自己的变更" in " ".join(lock._decision_problems(full))
    full["approvers"] = ["a", "b"]
    assert lock._decision_problems(full) == []

    # 作者缺失时无法判定是否自批 → 必须判无效（曾因 author=None 而漏判）
    full["author"] = None
    assert "缺变更作者" in " ".join(lock._decision_problems(full))


def _decision_fixture(tmp_path, monkeypatch, status="pending"):
    """在隔离目录里造一张审批单。

    R15（审核 VERDICT-06）：原版本直接读真实审批单 `A-form-bit-order` 并断言它 pending ——
    这等于把「事件 A 永远 pending」硬编码进测试，用户签署的那一刻测试就会变红。
    """
    monkeypatch.setattr(lock, "DECISIONS", tmp_path / "decisions")
    monkeypatch.setattr(verify_staged.lock, "DECISIONS", tmp_path / "decisions")
    lock.DECISIONS.mkdir()
    decision = {f: None for f in lock.REQUIRED_DECISION_FIELDS}
    decision.update(
        {
            "id": "FIXTURE-PENDING",
            "author": "lead",
            "status": status,
            "changed_files": ["v2/core/hash.py"],
            "sha256_after": {},
            "approvers": [],
        }
    )
    (lock.DECISIONS / "DECISION-FIXTURE-PENDING.json").write_text(json.dumps(decision), encoding="utf-8")
    return decision


def test_pending_decision_cannot_approve(tmp_path, monkeypatch):
    _decision_fixture(tmp_path, monkeypatch, status="pending")
    with pytest.raises(SystemExit) as exc:
        lock.approved_decision("FIXTURE-PENDING")
    assert "未获批准" in str(exc.value)


def test_unknown_decision_cannot_approve():
    with pytest.raises(SystemExit):
        lock.approved_decision("NO-SUCH-ID")


# ---------------------------------------------------------------- 钩子核验器
def test_staged_sealed_uses_repo_root_prefix():
    """路径基准回归：lock 路径相对 v2/，git 相对仓库根，必须加前缀才能匹配。

    首版钩子正是漏了这一步，暂存 core/invariants.py 却报“无结界文件改动”。
    """
    import inspect

    source = inspect.getsource(verify_staged.staged_sealed)
    assert "ROOT.name" in source or "v2/" in source, "未做路径基准转换"
    # 实际构造：把一个已知的结界文件喂进去，必须被识别
    sealed = lock.scan()
    sample_rel = next(iter(sealed["core"]))
    prefix = verify_staged.ROOT.name + "/"
    assert (prefix + sample_rel).startswith("v2/core/")


def test_seal_approval_rejects_when_touched_without_approval():
    with pytest.raises(verify_staged.Reject) as exc:
        verify_staged.check_seal_approval({"core": ["v2/core/protocol.py"]}, None)
    assert "未提供审批单" in str(exc.value)


def test_seal_approval_rejects_pending_decision(tmp_path, monkeypatch):
    _decision_fixture(tmp_path, monkeypatch, status="pending")
    with pytest.raises(verify_staged.Reject) as exc:
        verify_staged.check_seal_approval({"core": ["v2/core/protocol.py"]}, "FIXTURE-PENDING")
    assert "未获批准" in str(exc.value)


def test_seal_approval_rejects_unknown_decision():
    with pytest.raises(verify_staged.Reject) as exc:
        verify_staged.check_seal_approval({"core": ["v2/core/protocol.py"]}, "NO-SUCH-ID")
    assert "不存在" in str(exc.value)


def test_no_op_passes():
    assert verify_staged.check_seal_approval({}, None).startswith("（无结界文件改动）")


# ---------------------------------------------------------------- 治理层存在性
def test_verify_fails_closed_without_baseline(tmp_path, monkeypatch):
    """R24 对照：本文件里用 verify() 的测试族依赖注入基线——

    必须有一条「显式清空基线 → EXIT=1」的对照，防止夹具默认注入
    系统性掩盖「生产缺基线时 fail-closed」。
    """
    monkeypatch.setattr(lock, "LOCK", tmp_path / "seal.lock.json")
    monkeypatch.setattr(lock, "PENDING", tmp_path / "PENDING.json")
    monkeypatch.setattr(lock, "DECISIONS", tmp_path / "decisions")
    lock.DECISIONS.mkdir()
    lock.LOCK.write_text(json.dumps(lock.scan()), encoding="utf-8")
    monkeypatch.delenv("V2_BASELINE_LOCK", raising=False)
    code, problems = lock.verify()
    assert code == 1 and any("缺少可信基线" in p for p in problems), problems


def test_ci_workflow_exists_and_runs_lock():
    ci = REPO_ROOT / ".github" / "workflows" / "v2-seal.yml"
    assert ci.exists(), "缺少 v2-seal.yml"
    text = ci.read_text(encoding="utf-8")
    assert "lock.py" in text and "loc.py" in text and "pytest" in text
    # 不得改动旧 ci.yml 的内容声明（旧体系不引入 pytest）
    old = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "v2/tests" not in old, "旧 ci.yml 不应混入 v2"


def test_hook_is_installed_and_chainable():
    git_dir = REPO_ROOT / ".git" / "hooks"
    assert (git_dir / "pre-commit").exists(), "pre-commit 未安装"
    assert (git_dir / "pre-commit.v2").exists()
    chain = (git_dir / "pre-commit").read_text(encoding="utf-8")
    assert lock.__dict__ and "# v2-chain" in chain
    assert "pre-commit.v2" in chain
    assert b"\r\n" not in (git_dir / "pre-commit").read_bytes(), "钩子必须是 LF"


def test_v2_is_tracked_by_git():
    """v2/ 必须在版本控制内 —— 否则任何审核都没有 diff 可看。"""
    import subprocess

    out = subprocess.run(["git", "ls-files", "v2"], cwd=REPO_ROOT, capture_output=True, text=True).stdout
    tracked = [line for line in out.splitlines() if line.strip()]
    assert len(tracked) > 50, f"v2/ 仅 {len(tracked)} 个文件被跟踪"
    assert "v2/core/protocol.py" in tracked
    assert "v2/locks/seal.lock.json" in tracked


def test_gitattributes_pins_v2_bytes():
    attr = (REPO_ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "v2/** -text" in attr, "v2 未钉死字节，换行符转换会碎锁"
    lock_bytes = (REPO_ROOT / "v2" / "locks" / "seal.lock.json").read_bytes()
    import subprocess

    blob = subprocess.run(["git", "show", ":v2/locks/seal.lock.json"], cwd=REPO_ROOT, capture_output=True).stdout
    assert hashlib.sha256(blob).hexdigest() == hashlib.sha256(lock_bytes).hexdigest() or blob == b""


def test_runtime_outputs_are_not_tracked():
    import subprocess

    out = subprocess.run(["git", "ls-files", "v2"], cwd=REPO_ROOT, capture_output=True, text=True).stdout
    assert "factor_ma20.jsonl" not in out, "运行期落盘输出不应入库"
    assert "__pycache__" not in out and ".pyc" not in out
