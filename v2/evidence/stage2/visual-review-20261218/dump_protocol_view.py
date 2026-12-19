"""导出当前真实运行态的协议可视化表（嵌入审核包，供人类直接交互终审）。"""
from __future__ import annotations
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from v2.cli import _load
from v2.runtime.spawn import spawn

def main() -> int:
    config = _load(); runtime = spawn(clock=time.time); meta = runtime["meta"]
    report = json.loads((ROOT / "v2/evidence/stage1/evidence.json").read_text(encoding="utf-8"))
    ev = dict(report.get("bodies", {}))
    if "tick_source" not in ev and "src.bars" in ev: ev["tick_source"] = ev["src.bars"]
    if "factor_calc" not in ev and "calc.ma20" in ev: ev["factor_calc"] = ev["calc.ma20"]
    meta.state["配置库"] = config
    meta.state["证据"] = ev
    table = meta.protocol_table()["table"]
    out = Path(__file__).resolve().parent / "raw" / "protocol-visual.json"
    out.write_text(json.dumps(table, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"wrote": str(out), "stats": table["visual"]["stats"], "nodes": len(table["visual"]["nodes"]), "edges": len(table["visual"]["edges"])}, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
