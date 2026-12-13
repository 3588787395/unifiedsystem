"""生成管线：阵法 → 色身 → 生成（GENERATED 头 + 哈希）→ 测试 → 完成/失败。

任一层不过 = 该统一体在系统中不存在（v23.0 §4）。本模块只做编排，不做判断。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .core.hash import canonical, digest, sha256_bytes
from .seal.body_form import check_derivation, derive
from .seal.formation import is_empty, validate

HEADER = "GENERATED - DO NOT EDIT"


def check(
    config: dict[str, Any],
    streams: set[str],
    artifact_hashes: dict[str, str] | None = None,
    now: float = 0.0,
    hashes_only: list[str] | None = None,
    use_current_time: bool = False,
) -> dict[str, Any]:
    """阵法 + 色身：返回 {ok, formation, bodies:{id: 色身}}。"""
    import time as _time

    clock_now = _time.time() if use_current_time else now
    formation = validate(config, streams, list(hashes_only or []), clock_now)
    bodies: dict[str, Any] = {}
    problems: list[dict[str, Any]] = []
    for body in config.get("bodies", []):
        derived = derive(body)
        bodies[body.get("id")] = derived
        for detail in check_derivation(body, derived):
            problems.append({"rule": "U3", "where": body.get("id"), "detail": detail})
    ok = formation["ok"] and not problems
    return {"ok": ok, "formation": formation, "bodies": bodies, "body_form_problems": problems}


def artifact_source(body: dict[str, Any], definition: dict[str, Any]) -> str:
    """产物的确定性字节（不含哈希本身）。"""
    payload = {
        "definition": {k: definition.get(k) for k in ("id", "role", "version", "contract", "state", "subscribe", "produce", "timer", "ui", "selftest")},
        "children": [c.get("id") for c in definition.get("children") or []],
        "source": body.get("source", ""),
    }
    return "\n".join(
        [
            f"// {HEADER}",
            f"// body: {definition.get('id')}@{definition.get('version')}",
            f"// source: {body.get('source', '')}",
            f"// generator: meta.self v1.0.0",
            "",
            canonical(payload).decode("utf-8"),
            "",
        ]
    )


def generate(config: dict[str, Any], definitions: dict[str, dict[str, Any]], out_dir: Path) -> dict[str, dict[str, Any]]:
    """把装配结果写成产物文件（带 GENERATED 头 + 哈希），返回 {id: artifact 元信息}。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    artifacts: dict[str, dict[str, Any]] = {}
    for body in config.get("bodies", []):
        bid = body.get("id", "")
        definition = definitions[bid]
        source = artifact_source(body, definition)
        body_hash = sha256_bytes(source.encode("utf-8"))
        path = out_dir / f"{bid}.generated.txt"
        path.write_text(f"{source}hash: sha256:{body_hash}\n", encoding="utf-8")
        artifacts[bid] = {"id": bid, "path": str(path), "hash": body_hash, "size": path.stat().st_size}
    return artifacts


def verify_artifacts(config: dict[str, Any], definitions: dict[str, dict[str, Any]], out_dir: Path) -> list[str]:
    """R12：现存产物的**全部字节**必须等于重生成字节（不含 hash 行）。任何手改——哪怕只改注释——
    都会改变字节，从而与重生成不一致。"""
    mismatches: list[str] = []
    for body in config.get("bodies", []):
        bid = body.get("id", "")
        path = Path(out_dir) / f"{bid}.generated.txt"
        if not path.exists():
            mismatches.append(bid)
            continue
        content = path.read_text(encoding="utf-8")
        expected = artifact_source(body, definitions[bid])
        if not content.startswith(expected):
            mismatches.append(bid)
            continue
        expected_hash = sha256_bytes(expected.encode("utf-8"))
        if f"hash: sha256:{expected_hash}" not in content:
            mismatches.append(bid)
    return mismatches


def config_digest(config: dict[str, Any]) -> str:
    clean = {
        "project": config.get("project"),
        "streams": config.get("streams"),
        "events": config.get("events"),
        "bodies": config.get("bodies"),
    }
    return digest(clean)


def completion(six: dict[str, bool]) -> dict[str, Any]:
    """完成 = 六件事全过（不看 AI 声明）。"""
    return {"six": six, "done": bool(six) and all(six.values()), "missing": sorted(k for k, v in six.items() if not v)}


def sha256_of_artifact(path: Path) -> str | None:
    """产物文件自身字节的 sha256（用于证据归档）。"""
    return sha256_bytes(Path(path).read_bytes()) if Path(path).exists() else None


def ui_state_has_no_data(body: dict[str, Any], derived: dict[str, Any]) -> bool:
    """U4：配了字段但运行时无真实数据。"""
    needs = [e["field"] for e in derived["elements"].values() if e["needs_data"] and e["present"]]
    if not needs:
        return False
    return is_empty(body.get("state")) and not body.get("timer")
