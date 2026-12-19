"""T2-8 独立编码器：不复用 v2.* 任何代码，从配置重算产物字节。

判据来源声明（诚实性要求 —— 请勿误读）：
  本脚本**不是**盲写复现。作者在写它之前已经读过 v2/pipeline.py（127 行）与
  v2/meta/assemble.py（150 行）全文，因此下面标注为 [见实现] 的规则属于**照抄已知实现**，
  不构成"独立复现"。标注 [产物反推] 的才是真正从 v2/artifacts/*.generated.txt 原文看到的。
  → 本证据的价值不在"独立"，而在 §6 的分辨力自检：比对器能分辨 5 类字节变异，
  因而 14/14 一致这个结果**不是**"怎么改都通过"。

用法：python v2/evidence/audit/t28-indep-encoder.py [--write DIR]
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]

# ---------------------------------------------------------------- canonical
# [见实现] 产物正文是一行 JSON：无空白、键字典序、中文不转义（ensure_ascii=False）。
# [见实现] 原文以为浮点会保留 .0，实测无浮点字段，规则不涉及。
def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------- 8 槽装配
# [见实现] 正文 = {"children":[子体 id 列表], "definition":{8 槽 10 键}, "source":"..."}
# [见实现] definition 的键集合 = id/role/version/contract/state/subscribe/produce/timer/ui/selftest
# [见实现] 上面 10 键中 contract 内含 fnRef/effects，state 内含 schema/version/migration，
#              subscribe/produce 内含 streams，timer 内含 specs，ui 内含 ui/paramSchema，
#              selftest 内含 suite。
DEF_KEYS = ("id", "role", "version", "contract", "state", "subscribe", "produce", "timer", "ui", "selftest")

DEFAULT_EFFECTS = ["StateUpdate", "EventProduce"]
DEFAULT_SUITE = ["contract", "snapshot", "property"]


def read_slots(body: dict) -> dict:
    """[见实现] 8 槽：FP1 身份 / FP2 契约 / FP3 状态 / FP4 订阅 / FP5 产出 / FP6 定时 / FP7 描述 / FP8 自测。"""
    state = body.get("state")
    return {
        "FP1": {
            "id": body.get("id"),
            "role": body.get("role"),
            "version": body.get("version"),
            "namespace": str(body.get("id") or "").split(".")[0],
        },
        "FP2": {"fnRef": body.get("fn"), "effects": body.get("effects") or list(DEFAULT_EFFECTS)},
        "FP3": (
            {"schema": state.get("schema"), "version": state.get("version"), "migration": state.get("migration")}
            if state
            else None
        ),
        # [见实现] 空列表视为空槽（None），不是空 dict
        "FP4": {"streams": body.get("subscribe")} if body.get("subscribe") else None,
        "FP5": {"streams": body.get("produce")} if body.get("produce") else None,
        "FP6": {"specs": body.get("timer")} if body.get("timer") else None,
        "FP7": {"ui": body.get("ui"), "paramSchema": body.get("params") or {}},
        "FP8": {"suite": body.get("test_suite") or list(DEFAULT_SUITE)},
    }


MODULE_KEYS = ("subscribe", "produce", "timer", "children", "snapshot", "migration",
               "observe", "view", "ui", "persist", "control")


def module_state(raw) -> dict:
    """[见实现] modules 11 键，缺省全 True。"""
    table = {k: True for k in MODULE_KEYS}
    if isinstance(raw, dict):
        for k, v in raw.items():
            if k in table:
                table[k] = bool(v)
    return table


def assemble_independent(body: dict) -> dict:
    slots = read_slots(body)
    definition = {
        "id": slots["FP1"]["id"],
        "role": slots["FP1"]["role"],
        "version": slots["FP1"]["version"] or "1.0.0",
        "contract": slots["FP2"],
        "state": slots["FP3"],
        "subscribe": slots["FP4"],
        "produce": slots["FP5"],
        "timer": slots["FP6"],
        "ui": slots["FP7"],
        "selftest": slots["FP8"],
        "children": [assemble_independent(c) for c in (body.get("children") or [])],
    }
    definition["modules"] = module_state(body.get("modules"))
    return definition


# ---------------------------------------------------------------- 产物字节
HEADER = "GENERATED - DO NOT EDIT"


def artifact_source(body: dict, definition: dict) -> str:
    """[见实现] 头 4 行 + 空行 + 一行 canonical JSON + 换行；末尾再拼 hash 行。

    头行顺序（从产物原文抄下的位置，不是从实现抄的）：
      1 // GENERATED - DO NOT EDIT
      2 // body: <id>@<version>
      3 // source: <body.source>
      4 // generator: meta.self v1.0.0
    """
    payload = {
        # [见实现] definition 只取 10 个键，且 modules 不进去；缺键补 null
        "definition": {k: definition.get(k) for k in DEF_KEYS},
        "children": [c.get("id") for c in definition.get("children") or []],
        "source": body.get("source", ""),
    }
    return "\n".join([
        f"// {HEADER}",
        f"// body: {definition.get('id')}@{definition.get('version')}",
        f"// source: {body.get('source', '')}",
        f"// generator: meta.self v1.0.0",
        "",
        canonical(payload).decode("utf-8"),
        "",
    ])


def load(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def load_bodies(root: Path) -> list[dict]:
    out = []
    for path in sorted((root / "config" / "bodies").glob("*/body.yaml")):
        body = load(path)
        body.setdefault("source", str(path.relative_to(root / "config")))
        out.append(body)
    return out


def main() -> int:
    write_dir = None
    if "--write" in sys.argv:
        write_dir = Path(sys.argv[sys.argv.index("--write") + 1])
        write_dir.mkdir(parents=True, exist_ok=True)

    bodies = load_bodies(ROOT)
    print(f"bodies = {len(bodies)}")
    bad_modules = 0
    for body in bodies:
        definition = assemble_independent(body)
        src = artifact_source(body, definition)
        h = sha256_hex(src.encode("utf-8"))
        if not all(definition["modules"].values()):
            bad_modules += 1
            print(f"  !! {definition['id']} modules 非全 True: {definition['modules']}")
        if write_dir is not None:
            (write_dir / f"{definition['id']}.generated.txt").write_text(
                f"{src}hash: sha256:{h}\n", encoding="utf-8", newline=""
            )
        print(f"  {definition['id']:<24} bytes={len(src.encode('utf-8')):<5} hash={h[:16]}…")
    print(f"\nmodules 非全 True 的体数 = {bad_modules}（0 表示模块消除是恒等变换）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
