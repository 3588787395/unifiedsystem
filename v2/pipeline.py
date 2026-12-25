"""生成管线：阵法 → 色身 → 生成（GENERATED 头 + 哈希）→ 测试 → 完成/失败。

任一层不过 = 该统一体在系统中不存在（v23.0 §4）。本模块只做编排，不做判断。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .core.hash import digest, sha256_bytes
from .seal.body_form import check_derivation, derive
from .seal.formation import is_empty, validate
from .meta.meta_body import MetaBody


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


def _meta_generator(meta: Any = None, config: dict[str, Any] | None = None) -> Any:
    return meta if meta is not None else MetaBody(resolver=None, declared_streams={s.get("name") for s in (config or {}).get("streams", []) if s.get("name")})


def artifact_source(body: dict[str, Any], definition: dict[str, Any], meta: Any = None) -> str:
    """产物字节由元统一体 meta.self 渲染；pipeline 不再构造头行/载荷。"""
    return _meta_generator(meta, {"bodies": [body]}).render_artifact(body, definition)["source"]


def generate(config: dict[str, Any], definitions: dict[str, dict[str, Any]], out_dir: Path, meta: Any = None) -> dict[str, dict[str, Any]]:
    # TXT-68：生成前无条件执行 V1–V6 模板强制检查，缺失模板直接拒绝生成
    if isinstance(config, dict):
        from .seal.viz_template_check import run_template_self_tests
        def _collect(bs):
            out = []
            for _b in bs or []:
                if isinstance(_b, dict):
                    out.append(str(_b.get("category") or "default"))
                    out.extend(_collect(_b.get("children")))
            return out
        def _flatten(bs):
            out = []
            for _b in bs or []:
                if isinstance(_b, dict):
                    out.append({"id": str(_b.get("id") or ""), "category": str(_b.get("category") or "default"), "params": _b.get("params")})
                    out.extend(_flatten(_b.get("children")))
            return out
        _cats = _collect(config.get("bodies"))
        _body_checks = _flatten(config.get("bodies"))
        _run = run_template_self_tests(config.get("visual_templates"), _cats, body_checks=_body_checks)
        _evs = _run["events"]
        if len(_run.get("body_results") or []) != len(_body_checks) or any(
                _r.get("run_digest") != _run.get("request_digest") or _r.get("config_digest") != _run.get("config_digest")
                for _r in _run.get("body_results") or []):
            raise ValueError("模板自测 body_results 未与本次运行摘要绑定")
        for _b, _r in zip(_body_checks, _run["body_results"]):
            if not _r.get("ok"):
                raise ValueError(f"可视化模板检查失败 body={_b.get('id')} category={_b.get('category')}: " + ",".join(e["code"] for e in (_r.get("errors") or [])))
        from .runtime.test_registry import registry_events
        _reg = {e["payload"].get("test_id"): e for e in registry_events() if isinstance(e.get("payload"), dict)}
        _required = {"id", "ts", "seq", "category", "kind", "subject", "payload", "meta"}
        if any(set(e) != _required or _reg.get(e["payload"]["test_id"]) != e for e in _evs):
            raise ValueError("模板自测事件未完整登记到统一测试注册表")
        if any(not e["payload"]["all_ok"] for e in _evs):
            raise ValueError("模板自测 TestResultEvent 存在失败项")
        def _all_ids(bs):
            out = set()
            for _b in bs or []:
                if isinstance(_b, dict):
                    if _b.get("id"): out.add(str(_b.get("id")))
                    out |= _all_ids(_b.get("children"))
            return out
        _ids = _all_ids(config.get("bodies"))
        for _e in registry_events():
            _pl = _e.get("payload") if isinstance(_e.get("payload"), dict) else {}
            if _e.get("kind") == "TestResultEvent" and str(_pl.get("body_id") or "") in _ids and not _pl.get("all_ok"):
                raise ValueError(f"定义测试 TestResultEvent 存在失败项: {_pl.get('test_id')}")
    """把 meta.self 发出的产物字节落盘（带 GENERATED 头 + 哈希），返回 {id: artifact 元信息}。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    emitted = _meta_generator(meta, config).emit_artifacts(config, definitions)
    artifacts: dict[str, dict[str, Any]] = {}
    for body in config.get("bodies", []):
        bid = body.get("id", "")
        row = emitted[bid]
        path = out_dir / f"{bid}.generated.txt"
        # newline="" 关掉 write_text 的平台换行转换：产物是「按字节 sha256 校验」的。
        path.write_text(row["content"], encoding="utf-8", newline="")
        code_path = out_dir / f"{bid}.generated.py"
        code_path.write_text(row["code"], encoding="utf-8", newline="")
        artifacts[bid] = {"id": bid, "path": str(path), "hash": row["hash"], "size": path.stat().st_size,
                          "code_path": str(code_path), "code_hash": row["code_hash"], "code_size": code_path.stat().st_size}
    return artifacts


def verify_artifacts(config: dict[str, Any], definitions: dict[str, dict[str, Any]], out_dir: Path, meta: Any = None, include_code: bool = True) -> list[str]:
    """R12：现存产物的全部字节必须等于 meta.self 重生成字节；任何手改都会改变字节。"""
    mismatches: list[str] = []
    generator = _meta_generator(meta, config)
    emitted = generator.emit_artifacts(config, definitions)
    for body in config.get("bodies", []):
        bid = body.get("id", "")
        path = Path(out_dir) / f"{bid}.generated.txt"
        code_path = Path(out_dir) / f"{bid}.generated.py"
        if not path.exists() or (include_code and not code_path.exists()):
            mismatches.append(bid)
            continue
        content = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        code = code_path.read_text(encoding="utf-8").replace("\r\n", "\n") if code_path.exists() else ""
        if content != emitted[bid]["content"] or (include_code and code != emitted[bid]["code"]):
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

def generate_targets(config: dict[str, Any], definitions: dict[str, dict[str, Any]], out_root: Path, meta: Any = None) -> dict[str, Any]:
    """TXT-21 双目标编译：同一配置/定义生成 ui-package 与 headless-script 两套产物；无 UI 只消模块 view/ui。"""
    import copy as _copy
    out_root = Path(out_root)
    ui = generate(_copy.deepcopy(config), _copy.deepcopy(definitions), out_root / "ui-package", meta=meta)
    head_cfg = _copy.deepcopy(config)
    head_cfg["bodies"] = [b for b in head_cfg.get("bodies", []) if str(b.get("category") or "") != "view"]
    head_defs = _copy.deepcopy(definitions)
    view_ids = {str(b.get("id")) for b in config.get("bodies", []) if str(b.get("category") or "") == "view"}
    head_defs = {k: v for k, v in head_defs.items() if k not in view_ids}
    head = generate(head_cfg, head_defs, out_root / "headless-script", meta=meta)
    return {"ok": True, "targets": ["ui-package", "headless-script"], "ui-package": ui, "headless-script": head,
            "same_definition": True, "difference": ["view", "ui"]}

