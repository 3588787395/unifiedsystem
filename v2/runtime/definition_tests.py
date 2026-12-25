"""定义级测试清单加载与版本校验（TXT-12）。"""
from __future__ import annotations
import ast, json, re, time
import yaml
from pathlib import Path
from typing import Any

SCHEMA = "definition-tests.v1"

def load_definition_tests(config_dir: Path | str, body_id: str, definition_version: str | None = None) -> list[dict[str, Any]]:
    """读取指定统一体的 tests.json；版本或归属不符即拒绝，不静默跳过。"""
    p = Path(config_dir) / "bodies" / body_id / "tests" / "tests.json"
    if not p.exists():
        raise ValueError(f"缺少定义测试清单: {p}")
    d = json.loads(p.read_text(encoding="utf-8"))
    if d.get("schema") != SCHEMA:
        raise ValueError(f"tests.json schema 非法: {d.get('schema')!r}")
    if str(d.get("body_id") or "") != body_id:
        raise ValueError(f"tests.json body_id 与目录不一致: {d.get('body_id')!r} != {body_id!r}")
    if definition_version is not None and str(d.get("definition_version") or "") != definition_version:
        raise ValueError(f"tests.json 定义版本过期: {d.get('definition_version')!r} != {definition_version!r}")
    cases = d.get("cases")
    if not isinstance(cases, list) or not cases or not all(isinstance(c, dict) and c.get("name") and c.get("kind") for c in cases):
        raise ValueError("tests.json cases 为空或字段缺失")
    return cases

def load_all(config_dir: Path | str, body_ids: list[str]) -> dict[str, list[dict[str, Any]]]:
    return {bid: load_definition_tests(config_dir, bid) for bid in body_ids}


_LAST_RESULTS: list[dict[str, Any]] = []


def execute_definition_tests(config_dir: Path | str, body: dict[str, Any], cases: list[dict[str, Any]], definition_version: str | None = None, keep_results: bool = False) -> list[dict[str, Any]]:
    """真实执行 tests.json 的 cases；每类用例做实际断言并产出 8 字段 TestResultEvent，任一失败即抛错。"""
    from ..engine.envelope import EnvelopeFactory
    factory = EnvelopeFactory()
    base = Path(config_dir)
    if not isinstance(body, dict):
        raise ValueError("定义测试 body 必须为对象")
    if not isinstance(cases, list):
        raise ValueError("定义测试 cases 必须为列表")
    if any(not isinstance(c, dict) for c in cases):
        raise ValueError("定义测试 cases 元素必须为对象")
    body_id = str(body.get("id") or "")
    from .test_registry import discard_test_results
    discard_test_results(lambda e: (e.get("payload") or {}).get("body_id") == body_id)
    events: list[dict[str, Any]] = []
    global _LAST_RESULTS
    if not keep_results:
        _LAST_RESULTS = []
    _local: list[dict[str, Any]] = []
    for case in cases:
        kind = str(case.get("kind") or "")
        ok = False
        detail = ""
        if kind == "contract":
            _ver = body.get("version", "1.0.0")
            ok = bool(isinstance(body.get("id"), str) and body.get("id") and body.get("id") == body_id
                      and isinstance(body.get("fn"), str) and body.get("fn").strip()
                      and isinstance(body.get("ui"), dict) and body["ui"]
                      and isinstance(_ver, str) and re.match(r"^\d+\.\d+\.\d+$", _ver)
                      and (not body.get("category") or isinstance(body.get("category"), str)))
            _subs = body.get("subscribe", []); _prods = body.get("produce", [])
            _io_ok = isinstance(_subs, list) and isinstance(_prods, list)
            if _io_ok:
                _io_ok = all(isinstance(x, dict) and isinstance(x.get("stream"), str) and x.get("stream") for x in _subs) \
                    and all(isinstance(x, dict) and isinstance(x.get("stream"), str) and x.get("stream") and isinstance(x.get("payload"), str) and x.get("payload") in ("snapshot", "delta", "command") for x in _prods)
            _mods_ok = True
            if body.get("modules") is not None:
                try:
                    from ..seal.formation import normalize_modules
                    normalize_modules(body["modules"])
                except Exception:
                    _mods_ok = False
            ok = ok and _io_ok and _mods_ok
            detail = "body id/fn/ui/semver/category + 输入输出声明 + modules 契约校验"
        elif kind == "snapshot":
            sp = base / "bodies" / body_id / "body.yaml"
            ok = bool(json.dumps(body, ensure_ascii=False, sort_keys=True) and sp.exists())
            if ok:
                try:
                    doc = yaml.safe_load(sp.read_text(encoding="utf-8"))
                    if isinstance(doc, list): doc = doc[0] if doc else {}
                    ok = isinstance(doc, dict) and doc.get("id") == body.get("id") and doc.get("fn") == body.get("fn")
                except Exception:
                    ok = False
            detail = "定义可规范化快照且与 body.yaml id/fn 一致"
        elif kind == "property":
            from ..core.state_machine import validate_lifecycle_schema
            _state_ok, _ = validate_lifecycle_schema(body.get("state")) if body.get("state") is not None else (True, "")
            ok = all(k in body for k in ("id", "fn", "ui")) and isinstance(body.get("version", "1.0.0"), str) and _state_ok
            detail = "定义基本属性与生命周期 state schema 校验"
        elif kind == "assert":
            expr = str(case.get("expr") or "")
            expect = case.get("expect", True)
            _bad_nodes = (ast.Attribute, ast.Lambda, ast.Call, ast.NamedExpr, ast.Await, ast.Yield, ast.ListComp, ast.DictComp, ast.SetComp, ast.GeneratorExp, ast.Import, ast.ImportFrom)
            try:
                _tree = ast.parse(expr, mode="eval")
                if any(isinstance(n, _bad_nodes) for n in ast.walk(_tree)):
                    ok = False; detail = "assert 表达式包含禁止节点，未执行"
                else:
                    _v = eval(compile(_tree, "<definition_case>", "eval"), {"__builtins__": {}}, {"body": body, "version": definition_version or body.get("version")})
                    ok = bool(_v) is bool(expect)
            except Exception as exc:
                ok = False; detail = f"{type(exc).__name__}: {exc}"
            if not detail: detail = f"assert {expr} == {expect}"
        else:
            detail = f"未知测试类型: {kind}"
        payload = {"test_id": str(case.get("name")), "kind": kind, "all_ok": ok, "body_id": body_id, "detail": detail}
        _ev = factory.make("Event", "TestResultEvent", body_id or "definition.tests", payload, ts=time.time()).as_dict()
        events.append(_ev)
        _local.append(payload)
        _LAST_RESULTS.append(payload)
        from .test_registry import register_test_event
        register_test_event(_ev)
    _failed = [r for r in _local if not r.get("all_ok")]
    if _failed:
        raise ValueError(f"定义测试失败 {_failed[0].get('test_id')}: {_failed[0].get('detail')}")
    return events


def reset_definition_test_results() -> None:
    global _LAST_RESULTS
    _LAST_RESULTS = []


def last_definition_test_results() -> list[dict[str, Any]]:
    return list(_LAST_RESULTS)
