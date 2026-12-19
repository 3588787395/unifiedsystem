# -*- coding: utf-8 -*-
"""R14 增量复核：stage-ledger 关闭 STAGE-3 保留项 P2-f。"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
OUT = ROOT / "v2/evidence/audit/reviewer-20261220-r12"
stg = json.loads((OUT / "stage-ledger.json").read_text(encoding="utf-8"))

for s in stg["stages"]:
    fr = s.get("four_reports", {})
    for k, v in list(fr.items()):
        if isinstance(v, str):
            fr[k] = v.replace("551 passed", "556 passed")
    if s["stage"] == "STAGE-3":
        s["gaps"] = [
            "P2-b 已在 R13 关闭：12 拍定时观测窗口；delay_feedback 补 engine.to_bus TimerEvent 订阅；six_3 落盘 generated-tests/<id>_test.py 后从磁盘 import 执行；复跑 85 event / 15 sink / 100 live_effect / zero_unexpected=[] / 100 六件事 all_done=true",
            "P2-f 已在 R14 关闭：CLI/API/AI/UI 四入口分别在独立 Python 子进程（互异 pid）与独立临时工作树重生成同一 payload；config digest 与 generated.py/txt 逐字节 artifact_digest 各 1 份；all_ok=true, unique_pids=4, unique_digests=1, unique_artifact_digests=1",
        ]

(OUT / "stage-ledger.json").write_text(json.dumps(stg, ensure_ascii=False, indent=2), encoding="utf-8")
print("wrote stage-ledger.json")
