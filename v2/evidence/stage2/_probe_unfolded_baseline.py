"""只读探针：展开态（v2/config-unfolded）删除检验的基线与结构。

只读取配置与运行结果，不写任何被保护目录。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from v2.meta.config_loader import load_config, declared_streams  # noqa: E402
from v2.pipeline import check  # noqa: E402

UNFOLDED = ROOT / "v2" / "config-unfolded"


def main() -> int:
    cfg = load_config(UNFOLDED)
    print("config exists:", UNFOLDED.exists())
    print("bodies:", [b["id"] for b in cfg["bodies"]])
    print("forms/fn:", [(b["id"], b.get("fn"), b.get("children")) for b in cfg["bodies"]])
    print("declared streams:", sorted(declared_streams(cfg)))
    print("external_producers:", cfg["external_producers"])
    print("=== pipeline.check ===")
    rep = check(cfg, declared_streams(cfg), use_current_time=True)
    print("ok:", rep["ok"])
    print("rules:", rep["formation"]["rules"])
    print("problems:", json.dumps(rep["formation"]["problems"], ensure_ascii=False))
    print("body_form_problems:", json.dumps(rep["body_form_problems"], ensure_ascii=False))
    print("forms:", rep["formation"]["forms"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
