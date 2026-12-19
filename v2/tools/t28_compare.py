"""T2-8 · 产物字节比对器（「元统一体产物 vs 再生成」口径）。

ST2 T2-8 原文是「行为等价比对｜手写 vs 生成比对｜字节一致」。仓库内不存在手写对照体
（且 A5/E3/P7/R2/R3 禁止手写 L3/L4），故本工具落地可复核的合法口径：

    冻结产物（v2/artifacts/*.generated.txt，即上次由生成管线写出的「元统一体产物」）
        vs
    本次用同一份 v2/config 重新生成到临时目录的产物

逐字节比对（不规范化换行、不忽略任何字节），并做分辨力自检（6 类变异必须全部被判不一致）。

只读：只写临时目录；不改 v2/artifacts、不改配置、不改锁。

用法（cwd = 仓库根）：
    python v2/tools/t28_compare.py [--json out.json]
退出码：0 = 全部产物逐字节一致、hash 行自洽、6 类变异全部被识别；1 = 有不一致或自检失败。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import yaml
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from v2 import pipeline  # noqa: E402
from v2.meta.assemble import assemble  # noqa: E402
from v2.meta.config_loader import load_config  # noqa: E402
from v2.meta.resolver import Resolver  # noqa: E402
from v2.resources.loader import ResourceLoader  # noqa: E402
from v2.runtime.spawn import spawn  # noqa: E402

CONFIG_DIR = REPO / "v2" / "config"
ART_DIR = REPO / "v2" / "artifacts"


def first_diff(a: bytes, b: bytes) -> dict[str, Any] | None:
    """逐字节比较；返回首个差异位置（或 None=完全一致）。"""
    if a == b:
        return None
    n = min(len(a), len(b))
    off = next((i for i in range(n) if a[i] != b[i]), n)
    return {"offset": off, "len_a": len(a), "len_b": len(b), "a": a[off : off + 16].hex(), "b": b[off : off + 16].hex()}


def build_definitions(config: dict[str, Any], runtime: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    runtime = runtime or spawn(clock=lambda: 0.0)
    definitions = {b["id"]: assemble(b, runtime["meta"].resolver) for b in config["bodies"]}
    return definitions



# ---------------------------------------------------------------- 手写参考编码器（T2-8「手写 vs 生成」）
# 本编码器不 import v2.meta / v2.pipeline / v2.seal，只读 YAML 配置，按产物字节规范手写编码。
# 手写的是测试对照编码器（不是手写统一体 L3/L4，后者被 A5/E3/P7/R2/R3 禁止）。
REF_KEYS = ("id", "role", "version", "contract", "state", "subscribe", "produce", "timer", "ui", "selftest")
REF_MODULE_KEYS = ("subscribe", "produce", "timer", "children", "snapshot", "migration", "observe", "view", "ui", "persist", "control")
REF_MODULE_CODES = {"M1": "subscribe", "M2": "produce", "M3": "timer", "M4": "children", "M5": "snapshot", "M6": "migration", "M7": "observe", "M8": "view", "M9": "ui", "M10": "persist", "M11": "control"}
REF_MODULE_EFFECTS = {"observe": "Observe", "control": "Control"}


def _ref_modules(raw: Any) -> dict[str, bool]:
    table = {k: True for k in REF_MODULE_KEYS}
    if raw is None:
        return table
    if isinstance(raw, list):
        on = {REF_MODULE_CODES.get(k, k) for k in raw}
        return {k: (k in on) for k in table}
    for key, val in raw.items():
        word = REF_MODULE_CODES.get(key, "timer" if key == "timers" else key)
        table[word] = (val.get("on") is not False) if isinstance(val, dict) else bool(val)
    return table


def _ref_assemble(body: dict[str, Any]) -> dict[str, Any]:
    state = body.get("state")
    definition: dict[str, Any] = {
        "id": body.get("id"),
        "role": body.get("role"),
        "version": body.get("version") or "1.0.0",
        "contract": {"fnRef": body.get("fn"), "effects": body.get("effects") or ["StateUpdate", "EventProduce"]},
        "state": {"schema": state.get("schema"), "version": state.get("version"), "migration": state.get("migration")} if state else None,
        "subscribe": {"streams": body.get("subscribe")} if body.get("subscribe") else None,
        "produce": {"streams": body.get("produce")} if body.get("produce") else None,
        "timer": {"specs": body.get("timer")} if body.get("timer") else None,
        "ui": {"ui": body.get("ui"), "paramSchema": body.get("params") or {}},
        "selftest": {"suite": body.get("test_suite") or ["contract", "snapshot", "property"]},
        "children": [_ref_assemble(c) for c in body.get("children") or []],
    }
    mods = _ref_modules(body.get("modules"))
    off = {k for k, on in mods.items() if not on}
    for key, blank in (("subscribe", None), ("produce", None), ("timer", None), ("children", []), ("ui", None)):
        if key in off:
            definition[key] = blank
    if "migration" in off and isinstance(definition.get("state"), dict):
        definition["state"]["migration"] = None
    if isinstance(definition["contract"].get("effects"), list):
        drop = {REF_MODULE_EFFECTS[k] for k in off if k in REF_MODULE_EFFECTS}
        definition["contract"]["effects"] = [e for e in definition["contract"]["effects"] if e not in drop]
    return definition


def reference_encode(config_dir: Path = CONFIG_DIR) -> dict[str, bytes]:
    """手写参考编码器：直接从 YAML 重算每份产物的期望字节（含 hash 行）。"""
    out: dict[str, bytes] = {}
    for path in sorted((Path(config_dir) / "bodies").glob("*/body.yaml")):
        body = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        body.setdefault("id", path.parent.name)
        body.setdefault("version", "1.0.0")
        body["source"] = path.relative_to(config_dir).as_posix()
        definition = _ref_assemble(body)
        payload = {"definition": {k: definition.get(k) for k in REF_KEYS}, "children": [c.get("id") for c in definition.get("children") or []], "source": body["source"]}
        text = "\n".join([
            "// GENERATED - DO NOT EDIT",
            f"// body: {definition.get('id')}@{definition.get('version')}",
            f"// source: {body.get('source', '')}",
            "// generator: meta.self v1.0.0",
            "",
            json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
            "",
        ])
        h = hashlib.sha256(text.encode("utf-8")).hexdigest()
        out[definition["id"]] = (text + f"hash: sha256:{h}\n").encode("utf-8")
    return out

def compare(frozen_dir: Path = ART_DIR) -> dict[str, Any]:
    config = load_config(CONFIG_DIR)
    runtime = spawn(clock=lambda: 0.0)
    definitions = build_definitions(config, runtime)
    rows: list[dict[str, Any]] = []
    reference = reference_encode(CONFIG_DIR)
    with tempfile.TemporaryDirectory(prefix="t28-regen-") as tmp:
        generated = pipeline.generate(config, definitions, Path(tmp), meta=runtime["meta"])
        for body in config.get("bodies", []):
            bid = body["id"]
            old_path = Path(frozen_dir) / f"{bid}.generated.txt"
            new_path = Path(generated[bid]["path"])
            old = old_path.read_bytes() if old_path.exists() else None
            new = new_path.read_bytes()
            ref = reference.get(bid)
            diff = None if old is None else first_diff(old, new)
            # hash 行自洽：内容（不含 hash 行）的 sha256 == 内嵌声明的 hash
            text = new.decode("utf-8")
            content, _, tail = text.rpartition("hash: sha256:")
            declared = tail.strip()
            computed = hashlib.sha256(content.encode("utf-8")).hexdigest()
            rows.append(
                {
                    "id": bid,
                    "old_exists": old is not None,
                    "old_bytes": None if old is None else len(old),
                    "new_bytes": len(new),
                    "byte_identical": old is not None and diff is None,
                    "reference_identical": ref is not None and new == ref,
                    "reference_diff": None if ref is None else first_diff(new, ref),
                    "first_diff": diff,
                    "hash_self_consistent": declared == computed,
                    "hash": computed,
                }
            )
    return {"rows": rows, "identical": sum(1 for r in rows if r["byte_identical"]), "reference_identical": sum(1 for r in rows if r["reference_identical"]), "total": len(rows)}


def mutation_resolution(sample: bytes) -> dict[str, bool]:
    """分辨力自检：从**真实产物字节**派生 6 种情形，比对器必须正确判。"""
    cases: dict[str, bytes] = {
        "改一个字节": sample[:200] + bytes([sample[200] ^ 0x01]) + sample[201:],
        "LF→CRLF（第 1 行）": sample.replace(b"\n", b"\r\n", 1),
        "删一个字段": sample.replace(b'"definition":', b'"definitio":', 1),
        "null→None": sample.replace(b":null", b':"None"', 1),
        "追加一字节": sample + b" ",
    }
    results: dict[str, bool] = {}
    for name, mutated in cases.items():
        results[name] = first_diff(sample, mutated) is not None
    results["阴性对照（原样）"] = first_diff(sample, sample) is None
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", default="")
    args = parser.parse_args(argv)
    report = compare()
    all_identical = report["identical"] == report["total"] and report["reference_identical"] == report["total"] and all(r["hash_self_consistent"] for r in report["rows"])
    sample_path = ART_DIR / "materializer.generated.txt"
    if not sample_path.exists():
        print("缺少样本产物 materializer.generated.txt")
        return 1
    muts = mutation_resolution(sample_path.read_bytes())
    mut_ok = all(muts.values())
    out = {"mode": "元统一体产物 vs 再生成 vs 手写参考编码器", **report, "mutations": muts, "ok": bool(all_identical and mut_ok)}
    if args.json:
        Path(args.json).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"T2-8 字节比对（{out['mode']}）：再生成一致 {report['identical']}/{report['total']}，手写参考编码器一致 {report['reference_identical']}/{report['total']}")
    for r in report["rows"]:
        print(f"  {'OK ' if r['byte_identical'] and r['reference_identical'] else 'BAD'} {r['id']}: {r['old_bytes']}B vs {r['new_bytes']}B ref={r['reference_identical']} hash_self={r['hash_self_consistent']}")
    print("分辨力自检:")
    for name, ok in muts.items():
        print(f"  {'OK ' if ok else 'BAD'} {name}")
    print("T28_BYTES_IDENTICAL" if out["ok"] else "T28_BYTES_MISMATCH")
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
