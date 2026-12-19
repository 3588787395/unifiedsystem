"""只读探针：打印当前配置的拓扑（为 REPORT-delete.md 推导提供事实依据）。

只读 v2/config，不写任何文件。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
print("probe ROOT:", ROOT, "config exists:", (ROOT / "v2" / "config" / "project.yaml").exists())
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from v2.meta.config_loader import declared_streams, load_config  # noqa: E402
from v2.seal.formation import validate  # noqa: E402


def main() -> int:
    config = load_config(ROOT / "v2" / "config")
    print("bodies:", [b["id"] for b in config["bodies"]])
    for body in config["bodies"]:
        kids = [c["id"] for c in (body.get("children") or [])]
        prod = [s["stream"] for s in (body.get("produce") or [])]
        sub = [s["stream"] for s in (body.get("subscribe") or [])]
        role = body.get("role")
        print(f"  {body['id']:<18} role={role!s:<12} produce={prod} subscribe={sub} children={kids}")
    print("declared streams:", sorted(declared_streams(config)))
    print("external_producers:", config["external_producers"])
    forms = validate(config, declared_streams(config), None, 0.0)
    print("forms:", forms["forms"])
    print("ok:", forms["ok"], "rules:", forms["rules"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
