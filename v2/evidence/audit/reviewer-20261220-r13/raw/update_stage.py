# -*- coding: utf-8 -*-
"""R13 增量复核：刷新 stage-ledger.json 缺口（关闭 a/b/g，保留 e/f）与 551→555 实测口径。"""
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
            fr[k] = v.replace("551 passed", "555 passed")
    if s["stage"] == "STAGE-2":
        s["gaps"] = ["P2-g 已在 R13 关闭：运行期加载校验固化入探针（runtime_load_check，全部 body fnRef 经 ResourceLoader.lookup 判 callable）并纳入阶段4 summary（runtime_load_all_ok=true）"]
    elif s["stage"] == "STAGE-3":
        s["gaps"] = [
            "P2-b 已在 R13 关闭：12 拍定时观测窗口；delay_feedback 补 engine.to_bus TimerEvent 订阅；six_3 落盘 generated-tests/<id>_test.py 后从磁盘 import 执行；复跑 85 event / 15 sink / 100 live_effect / zero_unexpected=[] / 100 六件事 all_done=true",
            "保留：P2-f 四入口同 payload 串行计算，跨入口独立重生成比对强度有限",
        ]
    elif s["stage"] == "STAGE-4":
        s["gaps"] = [
            "P2-a 已在 R13 关闭：stage4_independent.py 接入 v2-seal.yml 步骤（stage3 之后），stage4 门禁进入 v2 同一条 CI 链",
            "保留：P2-e T2-8 独立性保留（同作者生成器/比对器，14/14 仅证明一致性与分辨力，不证明独立实现或字节语义正确）",
        ]

(OUT / "stage-ledger.json").write_text(json.dumps(stg, ensure_ascii=False, indent=2), encoding="utf-8")
print("wrote stage-ledger.json")
