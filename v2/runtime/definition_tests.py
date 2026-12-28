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




def _validate_signature_schema(sig: Any) -> bool:
    """校验 contract.signature：inputs/outputs 必须是声明列表，每项是字符串或 {name/stream, schema?}。"""
    if not isinstance(sig, dict) or set(sig) - {"inputs", "outputs"}:
        return False
    for key in ("inputs", "outputs"):
        arr = sig.get(key)
        if not isinstance(arr, list):
            return False
        for item in arr:
            if isinstance(item, str):
                if not item.strip():
                    return False
                continue
            if not isinstance(item, dict) or not isinstance(item.get("stream", item.get("name")), str) or not str(item.get("stream", item.get("name"))).strip():
                return False
            if "schema" in item and not isinstance(item.get("schema"), (dict, str)):
                return False
    return True


def _property_event_sequence(body: dict[str, Any], body_id: str, version: str, config_dir: Path | str | None = None) -> tuple[bool, str]:
    """确定性随机事件序列属性测试：调用已注册 SDK fn，检查状态可序列化、产出流已声明。"""
    import hashlib, random
    from types import SimpleNamespace
    try:
        from ..resources.operators import factory
        fn_obj = factory(str(body.get("fn") or ""), body.get("params") or {})
    except KeyError:
        fn_obj = None
    except Exception as exc:
        return False, f"属性测试 fn 构造失败: {type(exc).__name__}: {exc}"
    if fn_obj is None and config_dir and str(body.get("fn") or "") not in ("meta.generator", "terminal.display"):
        # 纯配置新增算子：行为 DSL 生成产物按 body.id 加载（不要求手写 operators.factory 注册条目）
        try:
            from types import SimpleNamespace as _SN
            from ..resources.loader import ResourceLoader
            _cfg = Path(config_dir).resolve()
            for _cand in (_cfg.parent / "artifacts", _cfg / "artifacts"):
                if _cand.is_dir() and (_cand / f"{body_id}.generated.py").exists():
                    _loader = ResourceLoader({}, artifacts_dir=_cand)
                    fn_obj = _loader.lookup_body(body)
                    break
            if fn_obj is not None:
                _probe = SimpleNamespace(id=body_id, state={}, params=body.get("params") or {})
                _st, _o = fn_obj(_probe, {"kind": "__DefinitionProbe__", "payload": {}}, None)
                if not isinstance(_st, dict) or not isinstance(_o, list):
                    return False, f"生成产物属性探针返回值非法: {type(_st).__name__}/{type(_o).__name__}"
                json.dumps(_st, ensure_ascii=False, sort_keys=True)
        except Exception as exc:
            return False, f"属性测试生成产物加载失败: {type(exc).__name__}: {exc}"
    if fn_obj is None:
        _fn_name = str(body.get("fn") or "")
        _builtin = {"meta.generator": {"meta.self"}, "terminal.display": {"term.display"}}
        if _fn_name in _builtin and body_id in _builtin[_fn_name]:
            return True, "内置统一体 fn，静态事件序列不变量通过"
        return False, f"fn 未注册或 body 与内置白名单不匹配: fn={_fn_name!r} body={body_id!r}"
    rng = random.Random(int(hashlib.sha256(f"{body_id}:{version}".encode()).hexdigest()[:16], 16))
    decl_streams = [str(p.get("stream")) for p in (body.get("produce") or []) if isinstance(p, dict) and p.get("stream")]
    mapped_streams: set[str] = set()
    if config_dir:
        try:
            for sp in (Path(config_dir) / "streams").glob("*.yaml"):
                doc = yaml.safe_load(sp.read_text(encoding="utf-8")) or {}
                if isinstance(doc, dict) and doc.get("name"):
                    mapped_streams.add(str(doc["name"]))
        except Exception:
            mapped_streams = set()
    try:
        from ..resources.operators import RESOURCE_SCHEMAS
        _schema_outs = set((RESOURCE_SCHEMAS.get(str(body.get("fn") or ""), {}).get("provides") or {}).get("outputs") or [])
    except Exception:
        _schema_outs = set()
    if decl_streams and _schema_outs:
        # 映射/重命名流按 body 命名空间绑定（父前缀或自身前缀 + "."），拒绝把其他已声明流塞进 produce
        _parts = body_id.split(".")
        _ns = tuple(".".join(_parts[:k]) + "." for k in range(2, len(_parts) + 1)) if len(_parts) >= 2 else ()
        _bad_decl = [s for s in decl_streams
                     if s not in _schema_outs and not (s in mapped_streams and s.startswith(_ns))]
        if _bad_decl:
            return False, f"produce 声明含 SDK 未声明输出流: bad={_bad_decl} schema={sorted(_schema_outs)}"
    timer_kinds = []
    for sub in body.get("subscribe") or []:
        if isinstance(sub, dict) and isinstance(sub.get("filter"), dict) and sub["filter"].get("kind"):
            timer_kinds.append(str(sub["filter"]["kind"]))
    inst = SimpleNamespace(id=body_id, state={}, params=body.get("params") or {})
    try:
        for i in range(6):
            kind = rng.choice(timer_kinds) if timer_kinds else rng.choice(["TimerEvent", "Event"])
            ev = {"kind": kind, "stream": "engine.to_bus", "seq": i,
                  "payload": {"body_id": body_id if kind == "TimerEvent" and rng.random() < 0.8 else "other", "seq": i},
                  "ts": 1.0 + i}
            st, outs = fn_obj(inst, ev, None)
            if not isinstance(st, dict) or not isinstance(outs, list):
                return False, f"fn 返回值非法 seq={i}"
            inst.state = st
            json.dumps(st, ensure_ascii=False, sort_keys=True)
            for oe in outs:
                if not isinstance(oe, dict) or not isinstance(oe.get("kind"), str) or not oe.get("kind"):
                    return False, f"产出事件结构非法 seq={i}"
                if not isinstance(oe.get("stream"), str) or not oe.get("stream").strip():
                    return False, f"产出事件缺少 stream seq={i}"
                if decl_streams and oe.get("stream") not in decl_streams and oe.get("stream") not in _schema_outs:
                    return False, f"产出未声明且不在SDK输出schema的流: {oe.get('stream')!r}"
                if not isinstance(oe.get("payload"), dict):
                    return False, f"产出 payload 非对象 seq={i}"
            json.dumps(outs, ensure_ascii=False, sort_keys=True)
    except Exception as exc:
        return False, f"随机事件序列异常: {type(exc).__name__}: {exc}"
    return True, "6 步确定性随机事件序列状态/产出结构不变量通过"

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
            _sig_ok = True
            if "contract" in body:
                _c = body.get("contract")
                _sig_ok = isinstance(_c, dict) and (not _c or _validate_signature_schema({"inputs": _c.get("signature", {}).get("inputs", []) if isinstance(_c.get("signature"), dict) else None,
                                                                                              "outputs": _c.get("signature", {}).get("outputs", []) if isinstance(_c.get("signature"), dict) else None})
                                                     if "signature" in _c else True)
            if "signature" in body:
                _sig_ok = _sig_ok and _validate_signature_schema(body.get("signature"))
            ok = ok and _io_ok and _mods_ok and _sig_ok
            detail = "body id/fn/ui/semver/category + 输入输出声明 + signature schema + modules 契约校验"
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
            _seq_ok, _seq_detail = _property_event_sequence(body, body_id, str(body.get("version", "1.0.0")), base)
            ok = ok and _seq_ok
            detail = "定义基本属性与生命周期 state schema 校验；" + _seq_detail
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
