"""R1–R6 返工验收。对应审核 VERDICT-04 §四返工清单，每条一组用例。

与 test_governance.py 的区别：那边是原则性回归，这边是对 VERDICT-04 逐条缺陷的
**可复现验收**，并且**必须包含走通合法审批路径的用例**（R6-4）——
审核指出此前 16 条治理测试里零条正向用例，整套审批机制从未成功走通过一次。

全部在 tmp_path 隔离环境里运行，不读写仓库真实的锁与审批单。
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from v2.tools import lock, verify_staged

V2 = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- 隔离夹具
@pytest.fixture()
def sandbox(tmp_path, monkeypatch, lock_tree):
    """一套与仓库隔离的锁/审批单/待审批清单，结界文件仍指向真实 v2/（只读哈希）。

    R21 之后 verify 需要显式基线：夹具默认把「夹具建立时的磁盘状态」作为基线注入，
    使得后续测试对 scan 的改动（_tamper / sync_lock）自然表现为「锁差量」。
    """
    monkeypatch.setattr(lock, "LOCK", tmp_path / "seal.lock.json")
    monkeypatch.setattr(lock, "PENDING", tmp_path / "PENDING-APPROVALS.json")
    monkeypatch.setattr(lock, "DECISIONS", tmp_path / "decisions")
    lock.DECISIONS.mkdir()
    baseline = lock.scan()
    lock.LOCK.write_text(json.dumps(baseline, indent=2), encoding="utf-8")
    monkeypatch.setattr(lock, "baseline_lock", lambda: (json.loads(json.dumps(baseline)), "sandbox 基线"))
    return tmp_path


def _real_scan() -> dict:
    return json.loads(lock.LOCK.read_text(encoding="utf-8"))  # 夹具里等于 scan()


def _write_decision(decision_id: str, **overrides) -> dict:
    decision = {f: None for f in lock.REQUIRED_DECISION_FIELDS}
    decision.update(
        {
            "id": decision_id,
            "title": "测试用审批单",
            "author": "lead",
            "status": "approved",
            "changed_files": ["v2/core/hash.py"],
            "sha256_before": {},
            "sha256_after": {"v2/core/hash.py": hashlib.sha256((V2 / "core" / "hash.py").read_bytes()).hexdigest()},
            "evidence": "test",
            "document_basis": "test",
            "rollback": "test",
            "approvers": ["alice", "bob"],
        }
    )
    decision.update(overrides)
    (lock.DECISIONS / f"DECISION-{decision_id}.json").write_text(json.dumps(decision, ensure_ascii=False, indent=2), encoding="utf-8")
    return decision


def _tamper(group: str, rel: str, monkeypatch) -> None:
    """让 scan() 报告某个文件被改（不动真实文件）。可叠加多次。"""
    if not hasattr(monkeypatch, "_tampered"):
        base = json.loads(json.dumps(_real_scan()))
    else:
        base = getattr(monkeypatch, "_tampered")
    base[group][rel] = "0" * 64
    setattr(monkeypatch, "_tampered", base)
    monkeypatch.setattr(lock, "scan", lambda: base)


def _tampers(monkeypatch) -> dict:
    """七组各改一个文件后的 scan() 结果。"""
    data = json.loads(json.dumps(_real_scan()))
    for group, files in data.items():
        first = sorted(files)[0]
        files[first] = "0" * 64
    return data


# ================================================================ R1
@pytest.mark.parametrize("group", sorted(lock.SEALED))
def test_r1_every_group_requires_approval_to_seal(group, sandbox, monkeypatch):
    """R1 验收：改 engine/core/meta/seal/terminal/stub 任一后，无 --decision 的 seal → 返回 1。"""
    rel = sorted(_real_scan()[group])[0]
    _tamper(group, rel, monkeypatch)
    assert lock.seal(None) == 1, f"{group} 改动后无审批单仍可 seal"
    # 锁文件不得被改写
    assert json.loads(lock.LOCK.read_text(encoding="utf-8")) == _real_scan()


def test_r1_frozen_covers_all_seven_groups():
    assert set(lock.FROZEN) == set(lock.SEALED) and len(lock.FROZEN) == 7


def test_r1_seal_reads_frozen_as_single_source_of_truth(sandbox, monkeypatch):
    """FROZEN 是唯一事实源：把 engine 移出 FROZEN，engine 的改动就不再被拦。"""
    monkeypatch.setattr(lock, "FROZEN", frozenset(set(lock.SEALED) - {"engine"}))
    data = json.loads(json.dumps(_real_scan()))
    data["engine"]["engine/engine.py"] = "0" * 64
    monkeypatch.setattr(lock, "scan", lambda: data)
    assert lock.seal(None) == 0, "seal 未读 FROZEN —— 常量成了摆设"


# ================================================================ R8（VERDICT-05 §1.9）
def _tamper_core_hash_to(monkeypatch, value: str) -> None:
    data = json.loads(json.dumps(_real_scan()))
    data["core"]["core/hash.py"] = value
    monkeypatch.setattr(lock, "scan", lambda: data)


def test_r8_empty_sha256_after_is_rejected(sandbox, monkeypatch):
    """R8 验收：审批单 sha256_after={} 且 protocol.py 被改成任意内容 → seal 拒绝。

    此前 `if expected is None: continue` 让留空等于跳过保护：
    范围检查只管“哪个文件”，不管“改成什么”。
    """
    _write_decision("X", sha256_after={})
    _tamper_core_hash_to(monkeypatch, "f" * 64)
    assert lock.seal("X") == 1


def test_r8_malformed_hash_is_rejected(sandbox, monkeypatch):
    for bad in ("0" * 63, "z" * 64, "ABCDEF" + "0" * 58, 12345, None, ""):
        _write_decision("X", sha256_after={"v2/core/hash.py": bad})
        _tamper_core_hash_to(monkeypatch, "f" * 64)
        assert lock.seal("X") == 1, f"非法哈希 {bad!r} 未被拒绝"


def test_r8_chinese_placeholder_is_rejected(sandbox, monkeypatch):
    """事件 A 审批单的真实形态：sha256_before 是中文说明串而非哈希。"""
    _write_decision("X", sha256_after={"v2/core/hash.py": "（基线提交之前无版本记录）"})
    _tamper_core_hash_to(monkeypatch, "f" * 64)
    assert lock.seal("X") == 1


def test_r8_missing_entry_for_one_of_several_files_is_rejected(sandbox, monkeypatch):
    """改两个文件，审批单只声明其中一个的目标哈希 → 拒绝。"""
    real = hashlib.sha256((V2 / "core" / "hash.py").read_bytes()).hexdigest()
    _write_decision("X", changed_files=["v2/core/hash.py", "v2/engine/engine.py"], sha256_after={"v2/core/hash.py": real})
    data = json.loads(json.dumps(_real_scan()))
    data["engine"]["engine/engine.py"] = "f" * 64
    monkeypatch.setattr(lock, "scan", lambda: data)
    assert lock.seal("X") == 1


# ================================================================ R2
def test_r2_verify_rejects_one_person_approval_even_when_no_pending(sandbox):
    """R2 验收：approvers 只有 1 人 + status=approved + PENDING 为空 → verify 返回 1。"""
    _write_decision("X", approvers=["user"])
    assert lock._load_pending() == []
    code, problems = lock.verify()
    assert code == 1, problems
    assert any("审批人须恰好 2 人" in p for p in problems)


def test_r2_verify_rejects_self_approval(sandbox):
    _write_decision("X", approvers=["lead", "bob"])
    code, problems = lock.verify()
    assert code == 1 and any("不得审批自己的变更" in p for p in problems)


def test_r2_verify_rejects_same_person_twice(sandbox):
    _write_decision("X", approvers=["alice", "alice"])
    assert lock.verify()[0] == 1


def test_r2_verify_accepts_valid_approval(sandbox):
    _write_decision("X")
    assert lock.verify() == (0, [])


def test_r2_verify_ignores_pending_decision_rules(sandbox):
    """pending 单不受“2 人”约束（尚未批准，不该因此判锁坏），但会让退出码为 2。"""
    _write_decision("X", status="pending", approvers=[])
    code, _ = lock.verify()
    assert code == 0  # 无待审批登记 → 0；规则只对 approved 生效


# ================================================================ R3
def test_r3_resolve_refuses_when_decision_is_pending(sandbox):
    """R3 验收：审批单 pending 时 pending --resolve → 拒绝，且清单不变。"""
    lock.register_pending({"id": "X", "decision": "X", "title": "t"})
    _write_decision("X", status="pending", approvers=[])
    with pytest.raises(SystemExit):
        lock.resolve_pending("X")
    assert [i["id"] for i in lock._load_pending()] == ["X"]


def test_r3_resolve_refuses_unknown_decision(sandbox):
    lock.register_pending({"id": "X", "decision": "X", "title": "t"})
    with pytest.raises(SystemExit):
        lock.resolve_pending("X")
    assert len(lock._load_pending()) == 1


def test_r3_resolve_refuses_invalid_approved_decision(sandbox):
    """即使 status=approved，人数不足也不允许解除。"""
    lock.register_pending({"id": "X", "decision": "X", "title": "t"})
    _write_decision("X", approvers=["only-one"])
    with pytest.raises(SystemExit):
        lock.resolve_pending("X")
    assert len(lock._load_pending()) == 1


def test_r3_tamper_then_resolve_cannot_reach_green(sandbox, monkeypatch):
    """审核 §1.6 的攻击：篡改引擎+阵法 → seal → resolve 清空 → 期望全绿。必须失败在 resolve。"""
    _tamper("engine", "engine/engine.py", monkeypatch)
    _tamper("formation", "seal/formation.py", monkeypatch)
    lock.register_pending({"id": "A", "decision": "A", "title": "t"})
    # 无审批单 seal 被拒
    assert lock.seal(None) == 1
    # 伪造一张 pending 审批单也解除不了
    _write_decision("A", status="pending", approvers=[])
    with pytest.raises(SystemExit):
        lock.resolve_pending("A")
    # 篡改仍然在：锁不一致优先于待审批 → 1（比 2 更严格）。攻击者拿不到 0。
    assert lock.verify()[0] == 1
    # 即使把待审批清掉（直接写文件绕过 CLI），锁不一致仍是 1 —— CI 不会报绿
    lock._save_pending([])
    assert lock.verify()[0] == 1


# ================================================================ R4 + R6-4（正向）
def test_r4_r6_4_legitimate_approval_path_succeeds(sandbox, monkeypatch):
    """**合法路径必须走通**：2 人、互异、非作者、范围与哈希都对 → seal --decision → 0。

    此前该路径在 lock.py 里因 v2/v2/ 路径拼接而 FileNotFoundError（R4）。
    """
    real_hash = hashlib.sha256((V2 / "core" / "hash.py").read_bytes()).hexdigest()
    _write_decision("OK", changed_files=["v2/core/hash.py"], sha256_after={"v2/core/hash.py": real_hash})
    # 构造“core/hash.py 被改、其新哈希恰好等于审批单声明值”的 scan 结果
    data = json.loads(json.dumps(_real_scan()))
    lock.LOCK.write_text(json.dumps(data, indent=2), encoding="utf-8")  # 先建立旧锁
    old = dict(data["core"])
    data["core"]["core/hash.py"] = real_hash + "0"  # 与旧锁不同 → 算“被改”
    monkeypatch.setattr(lock, "scan", lambda: data)
    assert lock.seal("OK") == 1, "哈希与审批单不符时必须拒绝（防批准后又被改）"
    # 让磁盘“内容”的哈希等于审批单声明值：scan 返回 real_hash，旧锁里是别的值
    data["core"]["core/hash.py"] = real_hash
    baseline = json.loads(json.dumps(_real_scan()))
    baseline["core"]["core/hash.py"] = "1" * 64
    lock.LOCK.write_text(json.dumps(baseline, indent=2), encoding="utf-8")
    assert lock.seal("OK") == 0, "合法审批路径必须成功"
    assert json.loads(lock.LOCK.read_text(encoding="utf-8"))["core"]["core/hash.py"] == real_hash


def test_r4_decision_path_is_relative_to_v2_not_doubled(sandbox):
    """审批单写 v2/core/hash.py 或 core/hash.py 都能定位到同一个真实文件。"""
    d = _write_decision("X")
    assert lock.decision_files(d) == {"core/hash.py"}
    d2 = _write_decision("Y", changed_files=["core/hash.py"])
    assert lock.decision_files(d2) == {"core/hash.py"}


def test_seal_refuses_file_outside_decision_scope(sandbox, monkeypatch):
    """R5 同源：审批单只批 core/hash.py，却要 seal 一个 engine 也被改的状态 → 拒绝。"""
    _write_decision("X")
    data = json.loads(json.dumps(_real_scan()))
    data["engine"]["engine/engine.py"] = "0" * 64
    data["core"]["core/hash.py"] = hashlib.sha256((V2 / "core" / "hash.py").read_bytes()).hexdigest()
    monkeypatch.setattr(lock, "scan", lambda: data)
    assert lock.seal("X") == 1


# ================================================================ R5（钩子）
def test_r5_hook_rejects_files_outside_decision_scope(sandbox):
    """R5 验收：用只批 protocol.py 的单，暂存 engine/engine.py → 拒绝（范围不符先于哈希）。"""
    _write_decision("X", changed_files=["v2/core/protocol.py"])
    with pytest.raises(verify_staged.Reject) as exc:
        verify_staged.check_seal_approval({"engine": ["v2/engine/engine.py"]}, "X")
    assert "未授权" in str(exc.value)


def test_r5_hook_rejects_missing_hash_even_in_scope(sandbox):
    """范围内但未声明内容哈希 → 拒绝。旧用例期望放行，那正是被堵上的洞。"""
    _write_decision("X", changed_files=["v2/engine/engine.py"], sha256_after={})
    with pytest.raises(verify_staged.Reject) as exc:
        verify_staged.check_seal_approval({"engine": ["v2/engine/engine.py"]}, "X")
    assert "目标哈希" in str(exc.value)


def test_r5_hook_rejects_hash_mismatch(sandbox):
    """范围内、声明了哈希，但暂存内容与声明不符 → 拒绝（批准后又被改）。"""
    _write_decision(
        "X",
        changed_files=["v2/engine/engine.py"],
        sha256_after={"v2/engine/engine.py": "0" * 64},
    )
    with pytest.raises(verify_staged.Reject) as exc:
        verify_staged.check_seal_approval({"engine": ["v2/engine/engine.py"]}, "X")
    assert "不符" in str(exc.value) or "目标哈希" in str(exc.value)


# ---------------------------------------------------------------- 钩子正向路径（真实 git）
@pytest.fixture()
def git_repo(tmp_path, monkeypatch):
    """一个最小 git 仓库：含 v2/tools 与一个受锁保护的假结界文件，索引里真的有 blob。"""
    import subprocess

    repo = tmp_path / "repo"
    (repo / "v2" / "tools").mkdir(parents=True)
    (repo / "v2" / "core").mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=repo, check=True)
    # 把真实的 verify_staged.py / lock.py 复制进去，让钩子在仓库内可定位
    for name in ("verify_staged.py", "lock.py"):
        shutil.copy(V2 / "tools" / name, repo / "v2" / "tools" / name)
    (repo / "v2" / "core" / "x.py").write_text("VALUE = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)

    monkeypatch.setattr(verify_staged, "ROOT", repo / "v2")
    monkeypatch.setattr(verify_staged, "REPO", repo)
    monkeypatch.setattr(lock, "ROOT", repo / "v2")
    monkeypatch.setattr(lock, "LOCK", repo / "v2" / "locks" / "seal.lock.json")
    monkeypatch.setattr(lock, "PENDING", repo / "v2" / "locks" / "P.json")
    monkeypatch.setattr(lock, "DECISIONS", repo / "v2" / "locks" / "decisions")
    monkeypatch.setattr(lock, "SEALED", {"core": "core"})
    monkeypatch.setattr(lock, "FROZEN", frozenset({"core"}))
    (repo / "v2" / "locks" / "decisions").mkdir(parents=True)
    yield repo


def _stage(repo, rel, content):
    import subprocess

    (repo / rel).write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", rel], cwd=repo, check=True)
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def test_hook_legitimate_path_commits_successfully(git_repo):
    """**钩子的合法路径必须真的走通**：合规单 + 暂存内容与声明哈希一致 → 通过。

    此前整套审批机制在钩子路径上从未成功走通过一次，也从未被拒绝过错误内容 ——
    两条路都没被测过。
    """
    new_content = "VALUE = 2\n"
    target = hashlib.sha256(new_content.encode("utf-8")).hexdigest()
    _write_decision("OK", changed_files=["v2/core/x.py"], sha256_after={"v2/core/x.py": target})
    staged_hash = _stage(git_repo, "v2/core/x.py", new_content)
    assert staged_hash == target
    touched = verify_staged.staged_sealed()
    assert touched == {"core": ["v2/core/x.py"]}, touched
    assert "依据审批单 OK" in verify_staged.check_seal_approval(touched, "OK")


def test_hook_rejects_tampered_content_with_valid_looking_decision(git_repo):
    """审批单声明的是 VALUE = 2，实际暂存的是 VALUE = 3 → 拒绝。"""
    approved = "VALUE = 2\n"
    _write_decision(
        "OK",
        changed_files=["v2/core/x.py"],
        sha256_after={"v2/core/x.py": hashlib.sha256(approved.encode("utf-8")).hexdigest()},
    )
    _stage(git_repo, "v2/core/x.py", "VALUE = 3\n")
    with pytest.raises(verify_staged.Reject) as exc:
        verify_staged.check_seal_approval(verify_staged.staged_sealed(), "OK")
    assert "不符" in str(exc.value)


def test_hook_rejects_empty_hash_with_real_staged_blob(git_repo):
    """VERDICT-05 §1.9 端到端等价：sha256_after={} + 文件被改成任意内容 → 拒绝。"""
    _write_decision("OK", changed_files=["v2/core/x.py"], sha256_after={})
    _stage(git_repo, "v2/core/x.py", "VALUE = 999\n")
    with pytest.raises(verify_staged.Reject) as exc:
        verify_staged.check_seal_approval(verify_staged.staged_sealed(), "OK")
    assert "目标哈希" in str(exc.value)


# ================================================================ R13 / R17（VERDICT-06 §1.5、VERDICT-07 R17）
# R17 修正了 R13 的规格：校验「每个文件的当前内容被**某一张** approved 单批准过」，
# 而不是「每张 approved 单都匹配当前内容」。后者会让已履行的历史审批单永远报红，
# 唯一的出路是删除或篡改旧单 —— 等于逼人伪造审批历史。
HASH_REL = "core/hash.py"


def _disk_hash() -> str:
    return hashlib.sha256((V2 / "core" / "hash.py").read_bytes()).hexdigest()


def test_r13_verify_rejects_content_no_decision_approved(sandbox):
    """锁一致，但文件当前内容没有任何一张单批准过 → verify 返回 1。"""
    _write_decision("X", sha256_after={f"v2/{HASH_REL}": "0" * 64})
    code, problems = lock.verify()
    assert code == 1
    assert any(HASH_REL in p and "未被任何一张已批准的审批单批准" in p for p in problems), problems


def test_r13_verify_accepts_content_approved_by_matching_decision(sandbox):
    _write_decision("X", sha256_after={f"v2/{HASH_REL}": _disk_hash()})
    assert lock.verify() == (0, [])


def test_r13_verify_rejects_when_approved_file_was_deleted(sandbox):
    """边界 (a)：被批准过的文件已不在磁盘 → 没有任何单能匹配 → 报红。"""
    _write_decision("X", changed_files=["v2/core/gone.py"], sha256_after={"v2/core/gone.py": "a" * 64})
    code, problems = lock.verify()
    assert code == 1 and any("gone.py" in p and "被删除" in p for p in problems), problems


def test_r13_verify_rejects_empty_hash_when_it_is_the_only_decision(sandbox):
    _write_decision("X", sha256_after={})
    code, problems = lock.verify()
    assert code == 1 and any(HASH_REL in p for p in problems), problems


def test_r17_second_legitimate_change_does_not_red_on_old_decision(sandbox, monkeypatch):
    """**R17 核心验收**：同一文件两次合法改动，各自合规获批。

    R13 原实现下第 2 次 verify 会拿第 1 次的旧单报「与磁盘不符」。
    R17 下：只要有一张单批准了当前内容，旧单就不再报红。两次 verify 都必须是 0。
    """
    v1, v2 = "1" * 64, "2" * 64
    data = json.loads(json.dumps(_real_scan()))

    def sync_lock() -> None:
        """合法改动会先 seal：锁与磁盘同步。verify 要走到内容校验那一步。"""
        lock.LOCK.write_text(json.dumps(data, indent=2), encoding="utf-8")

    monkeypatch.setattr(lock, "scan", lambda: data)
    data["core"][HASH_REL] = v1
    sync_lock()
    _write_decision("D1", sha256_after={f"v2/{HASH_REL}": v1})
    assert lock.verify() == (0, []), "第 1 次：内容被 D1 批准，应通过"
    data["core"][HASH_REL] = v2
    sync_lock()
    _write_decision("D2", sha256_after={f"v2/{HASH_REL}": v2})
    assert [d["id"] for d in lock._decisions() if d["status"] == "approved"] == ["D1", "D2"]
    assert lock.verify() == (0, []), "第 2 次：内容被 D2 批准，旧单 D1 不应报红"
    # 对照：把 D2 拿掉（内容 v2 只被 D2 批准过）→ 必须报红。证明上面的 0 不是夹具造成的假通过。
    data["core"][HASH_REL] = v2
    sync_lock()
    (lock.DECISIONS / "DECISION-D2.json").unlink()
    assert lock.verify()[0] == 1, "没有单批准 v2 时必须报红"


def test_r17_reverting_to_old_content_is_still_approved(sandbox, monkeypatch):
    """回滚到 v1：内容又与旧单 D1 一致 → 仍有一张单批准它 → 通过。"""
    v1, v2 = "1" * 64, "2" * 64
    data = json.loads(json.dumps(_real_scan()))
    data["core"][HASH_REL] = v1
    monkeypatch.setattr(lock, "scan", lambda: data)
    lock.LOCK.write_text(json.dumps(data, indent=2), encoding="utf-8")
    _write_decision("D1", sha256_after={f"v2/{HASH_REL}": v1})
    _write_decision("D2", sha256_after={f"v2/{HASH_REL}": v2})
    assert lock.verify() == (0, [])


def test_r17_handwritten_lock_attack_is_caught(sandbox, monkeypatch):
    """VERDICT-06 §1.5 路径 β：篡改引擎 + 手写锁（锁与篡改一致）+ 清空 pending
    + 一张批准了**另一个内容**的单。期望 verify 返回 1，消息点名 engine/engine.py。"""
    data = json.loads(json.dumps(_real_scan()))
    data["engine"]["engine/engine.py"] = "e" * 64
    _write_decision("X", changed_files=["v2/engine/engine.py"], sha256_after={"v2/engine/engine.py": "f" * 64})
    lock.LOCK.write_text(json.dumps(data, indent=2), encoding="utf-8")
    monkeypatch.setattr(lock, "scan", lambda: data)
    lock._save_pending([])
    assert not any(v for v in lock.diff_against_lock().values()), "前置：锁与磁盘一致（手写成功）"
    code, problems = lock.verify()
    assert code == 1
    assert any("engine/engine.py" in p and "未被任何一张已批准的审批单批准" in p for p in problems), problems


def test_r17_approved_decision_with_empty_changed_files_is_invalid(sandbox):
    """一张什么都没批准的「已批准」单无效（VERDICT-07 §1.3 场景 5：此前 EXIT=0）。"""
    _write_decision("X", changed_files=[], sha256_after={})
    code, problems = lock.verify()
    assert code == 1 and any("changed_files 为空" in p for p in problems), problems


def test_r17_unchanged_files_are_not_subject_to_hash_check(sandbox):
    """只校验出现在 approved 单里的文件；没被任何单提及的文件不参与（否则仓库无法启动）。"""
    _write_decision("X", sha256_after={f"v2/{HASH_REL}": _disk_hash()})
    code, problems = lock.verify()
    assert code == 0, problems


# ================================================================ R20（VERDICT-08：锁的变化必须被批准）
def _baseline(monkeypatch, data: dict) -> None:
    """注入基线锁，使差量检查不依赖真实 git 历史。"""
    monkeypatch.setattr(lock, "baseline_lock", lambda: (json.loads(json.dumps(data)), "test 基线"))


# ================================================================ R21（VERDICT-09：基线必须来自被审对象之外）
def test_r21_verify_fails_closed_without_baseline(tmp_path, monkeypatch, lock_tree):
    """R21 验收：无 V2_BASELINE_LOCK → verify 返回 1 并明示缺少可信基线（不再默默取 HEAD）。

    不用 sandbox 夹具（它会注入基线）——本条测的正是「没有基线」这一状态。
    """
    monkeypatch.setattr(lock, "LOCK", tmp_path / "seal.lock.json")
    monkeypatch.setattr(lock, "PENDING", tmp_path / "PENDING.json")
    monkeypatch.setattr(lock, "DECISIONS", tmp_path / "decisions")
    lock.DECISIONS.mkdir()
    # 锁文件须存在且与磁盘一致——否则 verify 在一致性检查就返回，走不到基线检查
    lock.LOCK.write_text(json.dumps(lock.scan(), indent=2), encoding="utf-8")
    monkeypatch.delenv("V2_BASELINE_LOCK", raising=False)
    code, problems = lock.verify()
    assert code == 1
    assert any("缺少可信基线" in p for p in problems), problems


def test_r21_baseline_from_env_file_enables_delta_check(sandbox, tmp_path, monkeypatch):
    """R21 验收：外部基线文件（base 锁）→ 差量检查生效，手写锁被拦。"""
    real = hashlib.sha256((V2 / "core" / "hash.py").read_bytes()).hexdigest()
    base = json.loads(lock.LOCK.read_text(encoding="utf-8"))
    base_file = tmp_path / "base-lock.json"
    base_file.write_text(json.dumps(base), encoding="utf-8")
    monkeypatch.setenv("V2_BASELINE_LOCK", str(base_file))
    # 篡改 + 手写锁（锁与篡改一致）+ 零审批单
    data = json.loads(json.dumps(base))
    data["core"][HASH_REL] = "e" * 64
    lock.LOCK.write_text(json.dumps(data, indent=2), encoding="utf-8")
    monkeypatch.setattr(lock, "scan", lambda: data)
    lock._save_pending([])
    code, problems = lock.verify()
    assert code == 1
    assert any(HASH_REL in p and "未经批准" in p for p in problems), problems


def test_r20_zero_approval_plus_handwritten_lock_is_caught(sandbox, monkeypatch):
    """**攻击 δ**（VERDICT-08 §1.4）：篡改引擎 + 手写锁（锁与篡改一致）+ **零审批单** + 已 add。

    R17 的聚合校验以「单」为主语，零单时无文件进入校验范围 → 此前 CI 全绿。
    R20 以「锁的变化」为主语：锁里 engine/envelope.py 变了却没有任何单批准 → 报红。
    """
    baseline = json.loads(json.dumps(_real_scan()))
    data = json.loads(json.dumps(baseline))
    data["engine"]["engine/envelope.py"] = "e" * 64  # 篡改 + 手写锁
    _baseline(monkeypatch, baseline)
    lock.LOCK.write_text(json.dumps(data, indent=2), encoding="utf-8")
    monkeypatch.setattr(lock, "scan", lambda: data)
    lock._save_pending([])  # 零审批
    assert not any(v for v in lock.diff_against_lock().values()), "前置：锁与磁盘一致"
    assert lock._decisions() == [] or all(d["status"] != "approved" for d in lock._decisions())
    code, problems = lock.verify()
    assert code == 1
    assert any("engine/envelope.py" in p and "未经批准" in p for p in problems), problems


def test_r20_approved_lock_change_passes(sandbox, monkeypatch):
    """锁的变化被一张 approved 单批准 → 通过（事件 A 签署后的正常路径）。"""
    baseline = json.loads(json.dumps(_real_scan()))
    data = json.loads(json.dumps(baseline))
    data["core"][HASH_REL] = "a" * 64
    _baseline(monkeypatch, baseline)
    lock.LOCK.write_text(json.dumps(data, indent=2), encoding="utf-8")
    monkeypatch.setattr(lock, "scan", lambda: data)
    _write_decision("A", changed_files=[f"v2/{HASH_REL}"], sha256_after={f"v2/{HASH_REL}": "a" * 64})
    assert lock.verify() == (0, [])


def test_r20_lock_addition_without_approval_is_caught(sandbox, monkeypatch):
    baseline = json.loads(json.dumps(_real_scan()))
    data = json.loads(json.dumps(baseline))
    data["core"]["core/new_file.py"] = "b" * 64
    _baseline(monkeypatch, baseline)
    lock.LOCK.write_text(json.dumps(data, indent=2), encoding="utf-8")
    monkeypatch.setattr(lock, "scan", lambda: data)
    code, problems = lock.verify()
    assert code == 1 and any("new_file.py" in p and "新增" in p for p in problems), problems


def test_r20_lock_deletion_without_approval_is_caught(sandbox, monkeypatch):
    baseline = json.loads(json.dumps(_real_scan()))
    data = json.loads(json.dumps(baseline))
    del data["core"][HASH_REL]
    _baseline(monkeypatch, baseline)
    lock.LOCK.write_text(json.dumps(data, indent=2), encoding="utf-8")
    monkeypatch.setattr(lock, "scan", lambda: data)
    code, problems = lock.verify()
    assert code == 1 and any(HASH_REL in p and "删除" in p for p in problems), problems


def test_r20_declared_deletion_is_allowed(sandbox, monkeypatch):
    """单里对某文件声明 sha256_after=null，表示批准删除。"""
    baseline = json.loads(json.dumps(_real_scan()))
    data = json.loads(json.dumps(baseline))
    del data["core"][HASH_REL]
    _baseline(monkeypatch, baseline)
    lock.LOCK.write_text(json.dumps(data, indent=2), encoding="utf-8")
    monkeypatch.setattr(lock, "scan", lambda: data)
    _write_decision("D", changed_files=[f"v2/{HASH_REL}"], sha256_after={f"v2/{HASH_REL}": None})
    assert lock.verify() == (0, [])


def test_r20_missing_git_is_fail_closed(sandbox, monkeypatch):
    """无 git / 基线不可读 → 返回 1（fail-closed），不静默放行。"""
    monkeypatch.setattr(lock, "baseline_lock", lambda: (None, "git 不可用"))
    code, problems = lock.verify()
    assert code == 1 and any("fail-closed" in p for p in problems), problems


def test_r20_first_commit_treats_all_as_new(sandbox, monkeypatch):
    """首次提交（HEAD 无锁）→ 空基线，全部视为新增；无单则报红。"""
    _baseline(monkeypatch, {})
    code, problems = lock.verify()
    assert code == 1 and any("新增" in p for p in problems), problems


# ================================================================ R6-6
def test_r6_6_verify_exit_2_whenever_pending_exists(sandbox, monkeypatch):
    """无条件：只要有待审批项，退出码就是 2（不再依赖仓库当前状态）。"""
    monkeypatch.setattr(lock, "scan", lambda: _real_scan())  # 锁一致
    assert lock.verify() == (0, [])
    lock.register_pending({"id": "P", "decision": "D", "title": "任意待审批"})
    code, problems = lock.verify()
    assert code == 2 and any("待审批" in p for p in problems)


def test_lock_tamper_takes_precedence_over_pending(sandbox, monkeypatch):
    _tamper("engine", "engine/engine.py", monkeypatch)
    lock.register_pending({"id": "P", "decision": "D", "title": "t"})
    assert lock.verify()[0] == 1


# ================================================================ M59-09
def test_m59_09_verify_and_status_emit_approval_coverage_when_lock_red(sandbox, monkeypatch):
    """M59-09：锁红时 R13/R17 审批覆盖对照不得被提前 return 1 短路；exit 语义不变。"""
    target = "0" * 64
    _write_decision("M59COV", changed_files=["v2/core/hash.py"], sha256_after={"v2/core/hash.py": target})
    _tamper("core", "core/hash.py", monkeypatch)
    code, problems = lock.verify()
    assert code == 1 and any("core/hash.py" in p for p in problems), problems
    # verify() 红态也已只读产出覆盖对照
    cov = {row["file"]: row for row in lock.LAST_APPROVAL_COVERAGE}
    assert cov["core/hash.py"]["covered"] is True
    assert cov["core/hash.py"]["hash_matched_decision_ids"] == ["M59COV"]
    # status --json 报告同样携带每差量文件的对照，且红态判定不变
    rep = lock.status_report()
    assert rep["exit_code"] == 1 and rep["status"] == "LOCK_MISMATCH"
    assert rep["reason_class"] == "disk_changed_lock_not_resealed"
    cov2 = {row["file"]: row for row in rep["approval_coverage"]}
    assert cov2["core/hash.py"]["covered"] is True
    assert cov2["core/hash.py"]["reason"] == "covered_by_approved_decision"
    # 另一处无任何 approved 单的差量必须如实标未命中
    _tamper("engine", "engine/engine.py", monkeypatch)
    rep2 = lock.status_report()
    assert rep2["exit_code"] == 1 and rep2["status"] == "LOCK_MISMATCH"
    cov3 = {row["file"]: row for row in rep2["approval_coverage"]}
    assert cov3["engine/engine.py"]["covered"] is False
    assert cov3["engine/engine.py"]["reason"] == "no_approved_decision"
    assert cov3["engine/engine.py"]["approved_decision_ids"] == []
