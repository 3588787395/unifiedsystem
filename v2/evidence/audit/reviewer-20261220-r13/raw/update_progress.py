# -*- coding: utf-8 -*-
"""R13 增量复核：更新 progress.json（R12 基线上同步 R13 关闭项与保留项）。"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
OUT = ROOT / "v2/evidence/audit/reviewer-20261220-r12"
pg = json.loads((OUT / "progress.json").read_text(encoding="utf-8"))

# R13 后仍开放的缺口（P0-1 阻断 + P2-c/e/f）
pg["new_gaps"] = [
    "P0-1（人类治理程序事实 / NC-08）：lock status exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]；seal 未执行；需人类书面审批闭环后重封，AI 不代签、不伪造。",
    "P2-c：托管 GitHub Actions 未触发（本机无 gh 登录/无 GITHUB_TOKEN，github_hosted_triggered=false）；CI 强制力仅为本地门禁链与 workflow 定义，缺托管跑绿证据",
    "P2-e：T2-8 独立性保留：同作者生成器/比对器，14/14 仅证明一致性与比对器分辨力，不证明独立实现或字节语义正确；需独立第三方实现或外部黄金向量",
    "P2-f：REQ-11 四入口哈希基于同 payload 串行计算，跨入口独立重生成比对强度有限，仍保留",
]

pg["r13"] = {
    "reviewed_at": "2026-12-20",
    "round": "R13 (VERDICT-54 §6 P2-a/b/d/g 增量复核)",
    "evidence_dir": "v2/evidence/audit/reviewer-20261220-r13/raw/",
    "closed": ["P2-a", "P2-b", "P2-d", "P2-g"],
    "retained": ["P0-1 人类治理事实", "P2-c 托管 CI 未触发", "P2-e T2-8 独立性保留", "P2-f 四入口同 payload 串行"],
    "measured": {
        "pytest": "555 passed exit 0",
        "layers": "L1 6 / L2 3 / L3 6 / L4 28 / L5 3, unclassified=[]",
        "ci_r1_r7": "R1–R7 全 true",
        "loc": "meta 639≤660 全 OK",
        "stage3": "85 event / 15 sink / 100 live_effect / zero_unexpected=[] / 100 六件事 / all_done=true",
        "stage4": "B3_n=20, engine_participates=false, rollback_ok=true, runtime_load_all_ok=true, all_ok=true",
        "first_gate": "15 对 check exit 0",
        "unittest_bridge": "Ran 5 tests OK",
        "bootstrap_probe": "runtime_load all_ok=true, 14 body 全 callable",
    },
    "final_verdict": "技术/规范复核有条件通过（证据级）；阶段2 恢复达标；阶段3 可启动；阶段4 证据级达成；最终验收未达成（仅剩 P0-1 人类治理事实 + P2-c/e/f 挂账；T2-8 保留继续挂账）。",
}

pg["round"] = "R12 + R13 Addendum"
pg["verified_requirements"] = "10/17"
pg["green_bodies"] = "14/14 常驻+生成业务体；100/100 模板活部署"

(OUT / "progress.json").write_text(json.dumps(pg, ensure_ascii=False, indent=2), encoding="utf-8")
print("wrote progress.json")
