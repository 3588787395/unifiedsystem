#!/usr/bin/env python3
"""R33 增量独立审核台账生成：复制 R32 既有台账（裁决不变），写入 R33 实测证据与 P0-A/B/C/D 条目。"""
from __future__ import annotations
import json, pathlib, copy

ROOT = pathlib.Path.cwd()
R32 = ROOT / "v2/evidence/audit/reviewer-20261219-r32"
OUT = ROOT / "v2/evidence/audit/reviewer-20261220-r33"

HEAD = "4f529d5fe9cfd5a66cbdd1cdbf581f4aba4ec3f1"
TAG = "stable-candidate-r33"
TAG_COMMIT = "954304846b4107322037f13c7371a5b2441692ed"
PRODUCTION_HEAD = "a3eaddfd384b266110bede948bb7bfa805982c18"

def load(name):
    return json.loads((R32 / name).read_text(encoding="utf-8"))

def dump(name, obj):
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# --- 既有台账：裁决维持 R32，逐条复制（外部性/身份/人类终审等开放项不代为关闭）---
for src in ("requirements-ledger.json", "constraints-ledger.json", "hwb-ledger.json", "nc-ledger.json"):
    dump(src, load(src))

# --- 阶段台账：维持 R32 二元结论，补 R33 实测摘录 ---
stage = load("stage-ledger.json")
for s in stage["stages"]:
    if s["stage"] == "STAGE-0":
        s["sub"] = [
            "P0-1 通过（loc：engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标，raw/loc-r33b.log）。",
            "P0-2/P0-3/P0-4/P0-5 由全量 pytest 支撑；R33b HEAD 4f529d5 全量 608 passed 0 failed（exit 0），定向 test_r33_delivery_packets 3 passed。",
            "P0-8 代码审计未见伪造；本轮未重跑 45 步浏览器 E2E（R32 提交件截图与证据保留只读引用）。",
            "P0-6：基线锁 6c42de22…ac22890，V2_BASELINE_LOCK 指向它时 LOCK_OK exit 0；PENDING items=0；DECISION-I/J/K/L approved；边界：稳定版人类终审仍开放。",
        ]
    elif s["stage"] == "STAGE-2":
        s["gaps"] = [
            "残差（非阻断记录）：signal_pool 子体 delay/drain 内联未单独注册进引擎（P1-E，已列 KNOWN-RESIDUALS.md）；外部独立实现/外部黄金向量未取得（P2-e G1/G2 保留）。"
        ]
    elif s["stage"] == "STAGE-4":
        s["gaps"] = [
            "T2-8 外部独立参照/外部黄金向量未取得（P2-e G1/G2 保留；G3 内部数值向量已补）；内部等价不等同于外部独立语义复核。稳定版人类终审未完成；阶段四件汇报未在稳定治理下封存。",
            "R33 托管：main CI 50550717740 8/8、v2-seal 50550717722 16/16 success，head 9543048；tag-push run 50550725381 在 new-tag zero-base fail-closed 属预期，非候选 main run。",
        ]
dump("stage-ledger.json", stage)

# --- 进度 ---
progress = {
    "round": "R33 增量独立审核（VERDICT-69）",
    "reviewed_at": "2026-12-20",
    "verdict": "VERDICT-69",
    "head": HEAD,
    "candidate_tag": TAG,
    "candidate_tag_commit": TAG_COMMIT,
    "production_head": PRODUCTION_HEAD,
    "final_acceptance": "不通过",
    "verified_requirements": "13/17",
    "green_bodies": "15 常驻+生成业务体；stage3 活部署 100/100、legacy_factory_calls=0；stage4 B3 n=20 all_ok；8 类行为体内部黄金数值向量 31 断言；V10 探针 30/30 <25ms。",
    "open_items": [
        "P2-e：第二 oracle 与数值黄金均为同仓库/同会话内部来源，外部第三方实现/外部黄金向量仍缺（G1）；参照方与审批方身份分离仅落机器规则，完全独立待外部入场（G2）。",
        "REQ-01/11/13/15 保留缺口；NC-01/02 完整度收口须稳定版人类终审。",
        "稳定版人类终审未完成（≥2 名互异非作者人类，AI/代理不得代签）；托管 run head 为 9543048，tag 后文档/证据修复提交 f07afcb/4f529d5 本身未在托管重跑。",
        "R33b 复核：P0-C 三项一致性缺陷（MANIFEST 交叉引用陈旧、prose 引用首轮 run、失效指针）已在 4f529d5 修复并复验转绿（test_r33_delivery_packets 3 passed，全量 608 passed/0 failed）。",
    ],
    "p2c_verdict": "已关闭（R33b 复核 r33 本地原始托管件：CI 50550717740 8/8、seal 50550717722 16/16，head 9543048；局限：仅本地下载件核验，未联网回拉服务端，tag 后修复提交 f07afcb/4f529d5 未重跑）。",
    "p2e_verdict": "未关闭（保留）：第二 oracle 文档/config 推导、子进程隔离、13/13 复现；G3 内部数值向量维持关闭；G4/G5/G6 已关闭；G1 外部性/G2 身份冲突仍在，未达规范外部第三方或外部黄金向量门槛。",
    "r32_reference": "VERDICT-68 / R32 台账仅作只读引用，本轮独立核验不沿用其结论。"
}
dump("progress.json", progress)

print("ledgers written:", OUT)
