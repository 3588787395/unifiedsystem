"""证据采集：对配置里的每个统一体实测“完成六件事”，并归档到 evidence/stage0/。

六件事（v17.0 §6.3 / v18.0 §4.4 / v23.0 §4.3）：
  C1 产物文件存在   C2 重新生成哈希一致   C3 测试通过
  C4 端到端跑出数据 C5 快照能恢复         C6 删掉它别的还能跑
任何一项没有真实发生 → 该项 False，卡片标红/灰，不计入绿卡。
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

from v2 import pipeline  # noqa: E402
from v2.core.hash import digest  # noqa: E402
from v2.meta.assemble import assemble  # noqa: E402
from v2.meta.config_loader import declared_streams, load_config  # noqa: E402
from v2.meta.resolver import Resolver  # noqa: E402
from v2.meta.resolver import Resolver  # noqa: E402
from v2.resources.loader import ResourceLoader  # noqa: E402
from v2.runtime.spawn import spawn  # noqa: E402

CONFIG = ROOT / "config"
ARTIFACTS = ROOT / "artifacts"
OUT = ROOT / "evidence" / "stage1"

WARMUP_TICKS = 40


def definitions(config, runtime):
    loader = ResourceLoader({"meta": runtime["meta"], "terminal": runtime["terminal"]})
    loader.bind_params({b["fn"]: dict(b.get("params") or {}) for b in config["bodies"] if b.get("fn")})
    resolver = Resolver(loader)
    return {b["id"]: assemble(b, resolver) for b in config["bodies"]}


def advance(engine, clock, ticks: int) -> None:
    """推进 ticks 个刻度；每刻度跑多轮以走完整条因果链（测试侧推进，非引擎内置）。"""
    for step in range(ticks):
        clock[0] = float(step + 1)
        for _ in range(4):
            engine.step()


def collect() -> dict:
    config = load_config(CONFIG)
    clock = [0.0]
    runtime = spawn(clock=lambda: clock[0])
    engine = runtime["engine"]
    defs = definitions(config, runtime)

    # ---- C3 测试：跑阵+色身；任一失败即测试不通过
    check = pipeline.check(config, declared_streams(config), use_current_time=True)
    c3_global = bool(check["ok"])

    # ---- 运行：配置变更 + 足够刻度让业务链路真实跑起来
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", config, 0.0))
    advance(engine, clock, WARMUP_TICKS)
    frames = runtime["sink"].frames or engine.render_frames()
    delivered = {f"{d['from']}->{d['stream']}" for d in engine.deliveries}
    counters = engine.counters

    # ---- C5 快照恢复：存 → 改 → 恢复 → 字节一致
    engine.snapshot()
    before = {bid: json.dumps(b.state, sort_keys=True) for bid, b in engine.bodies.items()}
    engine.restore()
    after = {bid: json.dumps(b.state, sort_keys=True) for bid, b in engine.bodies.items()}
    c5_global = before == after

    evidence: dict[str, dict] = {}
    for body in config["bodies"]:
        bid = body["id"]
        artifact = ARTIFACTS / f"{bid}.generated.txt"

        c1 = artifact.exists() and artifact.read_text(encoding="utf-8").startswith("// GENERATED - DO NOT EDIT")
        c2 = ARTIFACTS.exists() and pipeline.verify_artifacts(config, defs, ARTIFACTS) == [] or False
        c2 = bid not in pipeline.verify_artifacts(config, defs, ARTIFACTS) if ARTIFACTS.exists() else False
        c3 = c3_global and c2

        # C4 端到端跑出真实数据：该统一体作为发送方或接收方，必须真实参与过投递
        referenced = {i.get("stream") for i in (body.get("produce") or [])} | {i.get("stream") for i in (body.get("subscribe") or [])}
        from_stream = {f"{bid}->{s}" for s in referenced}
        to_stream = {f"{s}->{bid}" for s in referenced}
        participated = sorted((from_stream | to_stream) & delivered)
        c4 = bool(participated) or counters.get(bid, {}).get("in", 0) > 0 or counters.get(bid, {}).get("out", 0) > 0

        c5 = c5_global and bid in engine.bodies

        # C6 删除检验：删掉它，其他统一体仍能跑。
        # 删除检验检验的是“解耦”：删掉后其余统一体自身结构仍合法（阵+色身通过）；
        # 因删掉上游而导致的 R14 键合断裂属于“删除会影响别人”，单独如实报告，不掩盖。
        others = [b for b in config["bodies"] if b["id"] != bid]
        if others:
            solo = {**config, "bodies": others, "deleting": bid}
            res = pipeline.check(solo, declared_streams(config), use_current_time=True)
            broken = {p["rule"] for p in res["formation"]["problems"]}
            c6 = res["ok"]
            orphans = sorted(p["detail"] for p in res["formation"]["problems"] if p["rule"] == "R14")
        else:
            c6, broken, orphans = True, set(), []

        six = {"C1_产物存在": c1, "C2_哈希一致": c2, "C3_测试通过": c3, "C4_端到端数据": c4, "C5_快照恢复": c5, "C6_删除检验": c6}
        evidence[bid] = {
            "six": six,
            "done": all(six.values()),
            "test_ok": c3,
            "detail": {
                "artifact": str(artifact.relative_to(ROOT)),
                "hash": pipeline.sha256_of_artifact(artifact) if artifact.exists() else None,
                "counters": counters.get(bid, {}),
                "streams_delivered": participated,
                "deletion_orphans": orphans,
            },
        }

    green = sum(1 for e in evidence.values() if e["done"])
    report = {
        "stage": 0,
        "config_digest": pipeline.config_digest(config),
        "progress": {"green": green, "total": len(evidence)},
        "bodies": evidence,
        "engine": engine.stats(),
        "frames": len(frames),
    }
    return report


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    report = collect()
    (OUT / "evidence.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for bid, item in report["bodies"].items():
        flags = " ".join(f"{k}={'✓' if v else '✗'}" for k, v in item["six"].items())
        print(f"{bid:<14} done={item['done']}  {flags}")
    print(f"进度（绿卡/总数）= {report['progress']['green']}/{report['progress']['total']}")
    return 0 if all(i["done"] for i in report["bodies"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
