# -*- coding: utf-8 -*-
"""R14 增量复核：更新 progress.json（关闭 P2-f，保留 P0-1/P2-c/P2-e）。"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
OUT = ROOT / "v2/evidence/audit/reviewer-20261220-r12"
pg = json.loads((OUT / "progress.json").read_text(encoding="utf-8"))

pg["new_gaps"] = [
    "P0-1（人类治理程序事实 / NC-08）：lock status exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]；seal 未执行；需人类书面审批闭环后重封，AI 不代签、不伪造。",
    "P2-c：托管 GitHub Actions 未触发（本机无 gh 登录/无 GITHUB_TOKEN，github_hosted_triggered=false）；CI 强制力仅为本地门禁链与 workflow 定义，缺托管跑绿证据",
    "P2-e：T2-8 独立性保留：同作者生成器/比对器，14/14 仅证明一致性与比对器分辨力，不证明独立实现或字节语义正确；需独立第三方实现或外部黄金向量",
]

pg["r14"] = {
    "reviewed_at": "2026-12-20",
    "round": "R14 (VERDICT-54 P2-f 增量复核)",
    "evidence_dir": "v2/evidence/audit/reviewer-20261220-r14/raw/",
    "closed": ["P2-f"],
    "retained": ["P0-1 人类治理事实", "P2-c 托管 CI 未触发", "P2-e T2-8 独立性保留"],
    "measured": {
        "pytest": "556 passed exit 0",
        "targeted_tests": "13 passed exit 0（stage3/stage4/growth 相关）",
        "layers": "L1 6 / L2 3 / L3 6 / L4 28 / L5 3, unclassified=[]",
        "ci_r1_r7": "R1–R7 全 true",
        "loc": "meta 639≤660 全 OK",
        "stage34": "exit 0, 100 模板/12 kinds/100 distinct, four_entry_ok=true",
        "four_entry": "all_ok=true, unique_pids=4, unique_digests=1, unique_artifact_digests=1, 各入口 isolated_process=true/returncode=0",
        "first_gate": "17 对 check exit 0",
        "unittest_bridge": "Ran 5 tests OK",
    },
    "final_verdict": "技术/规范复核有条件通过（证据级）；阶段2 恢复达标；阶段3 可启动；阶段4 证据级达成；最终验收未达成（仅剩 P0-1 人类治理事实 + P2-c/P2-e 挂账；T2-8 保留继续挂账）。",
}

pg["round"] = "R12 + R13 + R14 Addendum"
pg["verified_requirements"] = "10/17"
pg["green_bodies"] = "14/14 常驻+生成业务体；100/100 模板活部署"

(OUT / "progress.json").write_text(json.dumps(pg, ensure_ascii=False, indent=2), encoding="utf-8")
print("wrote progress.json")
