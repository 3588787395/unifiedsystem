"""NC-05 / REQ-10：审计链持久化、多角色可回溯、并发追加无损坏、断链/篡改可检出。"""
from __future__ import annotations
import json
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from v2.evolution import AuditChain

ROOT = Path(__file__).resolve().parents[2]


def test_multirole_history_persists_across_instances(tmp_path):
    audit = tmp_path / "audit"
    c1 = AuditChain(audit)
    for i, role in enumerate(("owner", "reviewer", "editor", "auditor")):
        c1.append("change", {"body_id": f"b{i}", "actor": role, "role": role, "i": i})
    # 新实例只从磁盘回溯
    c2 = AuditChain(audit)
    rows = c2.entries("change")
    assert [r["data"]["role"] for r in rows] == ["owner", "reviewer", "editor", "auditor"]
    assert c2.verify()["ok"] and c2.verify()["count"] == 4
    assert [r["seq"] for r in rows] == [1, 2, 3, 4]


def test_concurrent_thread_append_no_corruption(tmp_path):
    audit = tmp_path / "audit"
    def work(i: int):
        AuditChain(audit).append("change", {"body_id": f"b{i % 5}", "actor": f"r{i % 4}", "thread_i": i})
    with ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(work, range(120)))
    chain = AuditChain(audit)
    v = chain.verify()
    rows = chain.entries()
    assert v["ok"] and v["count"] == 120
    assert [r["seq"] for r in rows] == list(range(1, 121))
    assert len({r["data"]["thread_i"] for r in rows}) == 120
    # 每行的 prev_hash 必须等于上一行 hash
    prev = "0" * 64
    for r in rows:
        assert r["prev_hash"] == prev
        prev = r["hash"]


def test_concurrent_multiprocess_append_no_corruption(tmp_path):
    audit = tmp_path / "audit"
    code = ("import sys; sys.path.insert(0, sys.argv[1]); from v2.evolution import AuditChain; "
            "AuditChain(sys.argv[2]).append('change', {'body_id': 'mp', 'actor': 'proc', 'i': int(sys.argv[3])})")
    procs = [subprocess.Popen([sys.executable, "-c", code, str(ROOT), str(audit), str(i)]) for i in range(24)]
    assert all(p.wait(timeout=60) == 0 for p in procs)
    chain = AuditChain(audit)
    v = chain.verify(); rows = chain.entries()
    assert v["ok"] and v["count"] == 24
    assert sorted(r["data"]["i"] for r in rows) == list(range(24))
    assert [r["seq"] for r in rows] == list(range(1, 25))


def test_tamper_and_broken_chain_detected(tmp_path):
    audit = tmp_path / "audit"
    c = AuditChain(audit)
    for i in range(4):
        c.append("change", {"i": i})
    p = c.log_path
    original = p.read_text(encoding="utf-8").splitlines()
    # 1) 篡改中间记录内容
    rows = [json.loads(x) for x in original]
    rows[2]["data"]["i"] = 999
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    v = c.verify()
    assert v["ok"] is False and any("seq 3" in x or "hash" in x for x in v["problems"])
    # 2) 删除中间行（断链/序号被改）
    p.write_text("\n".join(original[:2] + original[3:]) + "\n", encoding="utf-8")
    v2 = c.verify()
    assert v2["ok"] is False and v2["count"] == 3
    # 3) prev_hash 被改
    rows = [json.loads(x) for x in original]
    rows[1]["prev_hash"] = "f" * 64
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    assert c.verify()["ok"] is False
