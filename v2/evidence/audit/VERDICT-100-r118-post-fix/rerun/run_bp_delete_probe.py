#!/usr/bin/env python3
"""VERDICT-100: 独立调用 backpressure_probe / deletion_probe，隔离临时目录，结果落盘。"""
import importlib.util, json, shutil, sys, tempfile
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

spec = importlib.util.spec_from_file_location("verify_trading_life", ROOT / "v2/tools/verify_trading_life.py")
vt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vt)

res = {}
bp = vt.backpressure_probe()
res["backpressure"] = bp

tmp = Path(tempfile.mkdtemp(prefix="v2-del-probe-"))
try:
    cfg = tmp / "config"; art = tmp / "artifacts"
    shutil.copytree(ROOT / "v2/systems/trading-life/config", cfg)
    shutil.copytree(ROOT / "v2/systems/trading-life/artifacts", art)
    dp = vt.deletion_probe(cfg, art)
    res["deletion"] = dp
finally:
    shutil.rmtree(tmp, ignore_errors=True)

out = ROOT / "v2/evidence/audit/VERDICT-100-r118-post-fix/rerun/bp-delete-probe.json"
out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"bp_ok": bp["ok"], "bp_policies": {k: v["ok"] for k, v in bp["policies"].items()},
                  "del_ok": dp["ok"], "del_keys": list(dp.keys())}, ensure_ascii=False, indent=2))
