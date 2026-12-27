"""可视化模板 V1–V6 强制检查（TXT-68 / TXT-126）。"""
from __future__ import annotations
import ast, hashlib, json, os, subprocess, sys, tempfile, time
from pathlib import Path
from typing import Any

_PURE_SAFE = {"str", "int", "float", "bool", "len", "min", "max", "sum", "sorted", "round", "abs"}
_EXPECTED_RUNNER_SHA = "0a0cb64665077faa3e1659d2606157fefd583ae4e09462b1a2a16944a360d28c"
_EXPECTED_TEST_RUNNER_ARTIFACT_SHA = "a377ebea12478933487317fac0d847bc4e4eb0adfe8fe8ab299eac1c4e29fce9"

def _pure_render(render: Any) -> bool:
    # 仅接受可静态验证的纯表达式；任意 callable 无法静态证明纯性，按不通过处理
    if not isinstance(render, str) or not render.strip():
        return False
    try:
        tree = ast.parse(render, mode="eval")
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, (ast.NamedExpr, ast.Lambda, ast.Attribute, ast.Await, ast.Yield, ast.ListComp, ast.DictComp, ast.SetComp, ast.GeneratorExp)):
            return False
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in _PURE_SAFE:
                return False
    return True

def _expected_element_ok(text: str, tok: Any) -> bool:
    """expected_elements 精确元素匹配：词按完整词边界（词字符边界）命中，标点按字面命中，空 token 仅匹配空渲染；禁止子串误命中。"""
    import re as _re
    tok = str(tok)
    if tok == "":
        return text == ""
    left = r"(?<!\w)" if _re.match(r"\w", tok) else ""
    right = r"(?!\w)" if _re.search(r"\w$", tok) else ""
    return _re.search(left + _re.escape(tok) + right, text) is not None


def check_visual_templates(templates: Any, category: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """对某类别执行 V1–V6；任一失败返回 code 与定位，调用方必须拒绝生成。"""
    errors: list[dict[str, str]] = []
    rows = []
    if isinstance(templates, dict):
        rows = [dict(v, name=k) if isinstance(v, dict) else {} for k, v in templates.items()]
    elif isinstance(templates, list):
        rows = [dict(v) for v in templates if isinstance(v, dict)]
    if not rows:
        return {"ok": False, "errors": [{"code": "V1", "detail": f"类别 {category} 无可视化模板"}], "template": None}
    candidates = [t for t in rows if isinstance(t.get("applies_to"), list) and category in t.get("applies_to")]
    if not candidates:
        return {"ok": False, "errors": [{"code": "V2", "detail": f"模板 applies_to 未包含类别 {category}"}], "template": None}
    tpl = candidates[0]
    slot = tpl.get("slot_schema")
    valid_types = {"str", "int", "float", "bool", "list", "dict"}
    if not isinstance(slot, dict) or not slot or any(not isinstance(k, str) or str(v) not in valid_types for k, v in slot.items()):
        errors.append({"code": "V3", "detail": "slot_schema 缺失或槽位类型非法"})
        slot = slot if isinstance(slot, dict) else {}
    if not _pure_render(tpl.get("render")):
        errors.append({"code": "V4", "detail": "render 非纯函数或包含禁止副作用/无法静态证明"})
    _raw_defaults = tpl.get("defaults")
    if _raw_defaults is None:
        _defaults = {}
    elif not isinstance(_raw_defaults, dict):
        errors.append({"code": "V6", "detail": "defaults 必须为对象"})
        _defaults = {}
    else:
        _defaults = dict(_raw_defaults)
    p = dict(_defaults)
    if params is not None and not isinstance(params, dict):
        errors.append({"code": "V6", "detail": "params 必须为对象"})
    elif params:
        p.update(params)
    _safe = {"str": str, "int": int, "float": float, "bool": bool, "len": len, "min": min, "max": max, "sum": sum, "sorted": sorted, "round": round, "abs": abs}
    _render_ast = None
    if isinstance(tpl.get("render"), str) and not any(e["code"] == "V4" for e in errors):
        try: _render_ast = ast.parse(tpl["render"], mode="eval")
        except SyntaxError: _render_ast = None
    def _mk_render(base):
        def _render(*args, **kw):
            if _render_ast is None: raise ValueError("render 无效")
            vals = {**_safe, **base, **kw}
            for key, val in zip(list(slot), args): vals[key] = val
            return eval(compile(_render_ast, "<render>", "eval"), {"__builtins__": {}}, vals)
        return _render
    _render = _mk_render(p)
    _render_default = _mk_render(_defaults)
    st = tpl.get("self_test")
    ok_test = False
    st_error = ""
    if callable(st):
        st_error = "self_test 禁止可调用对象（无法静态验证/变异鉴别）"
    elif isinstance(st, str):
        try:
            tree = ast.parse(st, mode="eval")
            calls_render = any(isinstance(n, ast.Call) and isinstance(getattr(n, "func", None), ast.Name) and n.func.id == "render"
                               for n in ast.walk(tree))
            has_runtime_ref = any(isinstance(n, (ast.Call, ast.Name, ast.Attribute)) and (not isinstance(n, ast.Name) or n.id not in {"True", "False", "None"}) for n in ast.walk(tree))
            if any(isinstance(n, (ast.Attribute, ast.Lambda)) for n in ast.walk(tree)):
                st_error = "self_test 禁止属性访问或 lambda"
            elif not has_runtime_ref or not calls_render:
                st_error = "self_test 未实际调用 render（无法验证渲染表达式）"
            else:
                _code = compile(tree, "<self_test>", "eval")
                def _eval_st(_d, _mut=False):
                    try:
                        return eval(_code, {"__builtins__": {}}, {**_safe, **_d, "render": _mk_render(_d)}) is True
                    except Exception:
                        return False  # 自测/变异求值抛错均不通过；变异时即视为被杀死
                ok_test = _eval_st(_defaults) is True
                if ok_test:
                    mutated = []
                    for _k, _v in _defaults.items():
                        if isinstance(_v, str): _mv = "__mutated__"
                        elif isinstance(_v, bool): _mv = not _v
                        elif isinstance(_v, int): _mv = _v + 1
                        elif isinstance(_v, float): _mv = _v + 1.5
                        elif isinstance(_v, list): _mv = []
                        elif isinstance(_v, dict): _mv = {}
                        else: _mv = "x"
                        mutated.append(_eval_st({**_defaults, _k: _mv}, True))
                    ok_test = bool(mutated) and all(m is False for m in mutated)
        except Exception:
            ok_test = False
    if not ok_test:
        errors.append({"code": "V5", "detail": st_error or "self_test 未实际运行或未返回 True"})
    for key, typ in slot.items():
        if key not in p:
            errors.append({"code": "V6", "detail": f"缺少参数 {key}"}); continue
        expected = {"str": str, "int": int, "float": (int, float), "bool": bool, "list": list, "dict": dict}.get(str(typ), None)
        if expected and not isinstance(p[key], expected):
            errors.append({"code": "V6", "detail": f"参数 {key} 类型应为 {typ}"})
    # 元测试：默认/边界/变异状态集 → render 求值（默认与边界异常必须暴露）、分支覆盖、anomaly_rules 触发
    _meta_states: list[dict[str, Any]] = [dict(_defaults)]
    _boundary_by_type = {"str": ["", "__boundary__"], "int": [0, -1], "float": [0.0, -1.5], "bool": [False, True],
                         "list": [[], [0]], "dict": [{}, {"k": "v"}]}
    for _k, _typ in slot.items():
        for _bv in _boundary_by_type.get(str(_typ), []):
            _meta_states.append({**_defaults, _k: _bv})
    _n_boundary_end = len(_meta_states)  # 索引 0=默认，1.._n_boundary_end-1=边界，其后=变异
    for _k, _v in _defaults.items():
        if isinstance(_v, str): _mv = "__mutated__"
        elif isinstance(_v, bool): _mv = not _v
        elif isinstance(_v, int): _mv = _v + 1
        elif isinstance(_v, float): _mv = _v + 1.5
        elif isinstance(_v, list): _mv = []
        elif isinstance(_v, dict): _mv = {}
        else: _mv = "x"
        _meta_states.append({**_defaults, _k: _mv})
    _render_ast_base = None
    if not any(e["code"] == "V4" for e in errors) and isinstance(tpl.get("render"), str):
        try:
            _render_ast_base = ast.parse(tpl["render"], mode="eval")
        except SyntaxError:
            _render_ast_base = None
    if _render_ast_base is not None:
        for _idx, _ms in enumerate(_meta_states):
            try:
                _val = _mk_render(_ms)()
                if not isinstance(_val, (str, int, float, bool, list, dict)):
                    errors.append({"code": "V4", "detail": f"render 边界/变异状态 {_idx} 结果类型非法"})
            except Exception as _exc:
                if _idx < _n_boundary_end:
                    _kind = "默认" if _idx == 0 else "边界"
                    errors.append({"code": "V4", "detail": f"render {_kind}状态 {_idx} 求值异常（不得吞掉）: {type(_exc).__name__}: {_exc}"})
                # 变异状态求值异常 = 变异被杀死，合法
        _if_tests = [n.test for n in ast.walk(_render_ast_base) if isinstance(n, ast.IfExp)]
        for _bi, _bt in enumerate(_if_tests):
            _outs = set()
            try:
                _bcode = compile(ast.Expression(_bt), "<render_branch>", "eval")
                for _ms in _meta_states:
                    try:
                        _outs.add(bool(eval(_bcode, {"__builtins__": {}}, {**_safe, **_ms})))
                    except Exception:
                        pass
            except Exception:
                pass
            if _outs != {True, False}:
                errors.append({"code": "V5", "detail": f"render 分支 {_bi} 覆盖率不足（边界/变异状态未同时覆盖真假分支）"})
    _rules = tpl.get("anomaly_rules") or []
    if not isinstance(_rules, list):
        errors.append({"code": "V5", "detail": "anomaly_rules 必须为列表"})
        _rules = []
    for i, rule in enumerate(_rules):
        if callable(rule):
            errors.append({"code": "V5", "detail": f"anomaly_rules[{i}] 禁止可调用规则"})
            continue
        if not isinstance(rule, str):
            errors.append({"code": "V5", "detail": f"anomaly_rules[{i}] 必须为表达式字符串"})
            continue
        _ok_eval = True; _triggered = False
        try:
            _tree = ast.parse(rule, mode="eval")
            if any(isinstance(n, (ast.Call, ast.Attribute, ast.Lambda)) for n in ast.walk(_tree)):
                _ok_eval = False
            else:
                _rc = compile(_tree, "<anomaly_rule>", "eval")
                for _ms in _meta_states:
                    try:
                        _rv = eval(_rc, {"__builtins__": {}}, {**_safe, **_ms})
                    except ZeroDivisionError:
                        continue  # 边界值（如 capacity=0）除零不代表规则不合法
                    except Exception:
                        _ok_eval = False; break
                    if not isinstance(_rv, bool):
                        _ok_eval = False; break
                    _triggered = _triggered or _rv
        except Exception:
            _ok_eval = False
        if not _ok_eval or not _triggered:
            errors.append({"code": "V5", "detail": f"anomaly_rules[{i}] 元测试未通过（需纯表达式且边界/变异状态可触发）"})
    # 元测试（显式给定状态）：given_state → render / expected_elements；expected_anomalies → 规则触发集合
    _given = tpl.get("given_state")
    _exp_elem = tpl.get("expected_elements")
    _exp_anom = tpl.get("expected_anomalies")
    if _given is not None or _exp_elem is not None or _exp_anom is not None:
        if not isinstance(_given, list) or not _given or any(not isinstance(g, dict) for g in _given):
            errors.append({"code": "V5", "detail": "given_state 必须为非空状态对象列表"})
            _given = None
        if _given is not None:
            if not isinstance(_exp_elem, list) or len(_exp_elem) != len(_given):
                errors.append({"code": "V5", "detail": "expected_elements 必须与 given_state 等长"})
                _exp_elem = None
            if _exp_anom is not None and (not isinstance(_exp_anom, list) or len(_exp_anom) != len(_given)):
                errors.append({"code": "V5", "detail": "expected_anomalies 必须与 given_state 等长"})
                _exp_anom = None
        if _given is not None:
            for _gi, _gs in enumerate(_given):
                _state = {**_defaults, **_gs}
                if _exp_elem is not None:
                    try:
                        _rv = _mk_render(_state)()
                    except Exception as _exc:
                        errors.append({"code": "V4", "detail": f"given_state[{_gi}] render 求值异常: {type(_exc).__name__}: {_exc}"})
                    else:
                        _want = _exp_elem[_gi]
                        if isinstance(_want, list):
                            _text = str(_rv)
                            if any(not _expected_element_ok(_text, tok) for tok in _want):
                                errors.append({"code": "V5", "detail": f"expected_elements[{_gi}] 未在给定状态渲染结果中精确出现: {_rv!r}"})
                        elif _rv != _want:
                            errors.append({"code": "V5", "detail": f"expected_elements[{_gi}] 期望 {_want!r} 实际 {_rv!r}"})
                if _exp_anom is not None:
                    _want_set = _exp_anom[_gi]
                    if not isinstance(_want_set, list) or any(not isinstance(x, int) or isinstance(x, bool) or x < 0 or x >= len(_rules) for x in _want_set):
                        errors.append({"code": "V5", "detail": f"expected_anomalies[{_gi}] 必须为合法规则下标列表"})
                        continue
                    _got: set[int] = set(); _bad_rule = False
                    for _ri, _rule in enumerate(_rules):
                        if not isinstance(_rule, str):
                            continue
                        try:
                            _rc2 = compile(ast.parse(_rule, mode="eval"), "<anomaly_rule>", "eval")
                            if eval(_rc2, {"__builtins__": {}}, {**_safe, **_state}) is True:
                                _got.add(_ri)
                        except ZeroDivisionError:
                            continue
                        except Exception:
                            _bad_rule = True; break
                    if _bad_rule or _got != set(_want_set):
                        errors.append({"code": "V5", "detail": f"expected_anomalies[{_gi}] 期望触发 {sorted(_want_set)} 实际 {sorted(_got)}"})
    return {"ok": not errors, "errors": errors, "template": tpl.get("name")}


_LAST_TEMPLATE_TEST_RESULTS: list[dict[str, Any]] = []
_LAST_TEMPLATE_BODY_RESULTS: list[dict[str, Any]] = []
_LAST_RUNNER_INFO: dict[str, Any] = {}


def last_runner_info() -> dict[str, Any]:
    return dict(_LAST_RUNNER_INFO)


def _execute_template_self_tests(templates: Any, categories: list[str], body_checks: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """执行独立 runner 并返回本次运行自包含结果（events/body_results 带 run_digest，不依赖模块全局）。"""
    runner_info: dict[str, Any] = {}
    cats = sorted(set(str(c) for c in categories))
    _raw_obj = {"templates": templates, "categories": cats}
    if body_checks is not None:
        _raw_obj["body_checks"] = body_checks
    try:
        raw = json.dumps(_raw_obj, ensure_ascii=False, sort_keys=True)
    except TypeError as exc:
        raise ValueError(f"可视化模板不是纯 JSON 配置，拒绝独立 runner: {exc}") from exc
    config_digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    runner_path = Path(__file__).resolve().parents[1] / "runtime" / "viz_test_runner.py"
    runner_sha = hashlib.sha256(runner_path.read_bytes()).hexdigest()
    if runner_sha != _EXPECTED_RUNNER_SHA:
        raise RuntimeError("模板独立 runner 文件哈希与冻结期望不一致")
    repo_root = Path(__file__).resolve().parents[2]
    artifact_path = repo_root / "v2" / "artifacts" / "test.runner.generated.py"
    artifact_sha = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
    if artifact_sha != _EXPECTED_TEST_RUNNER_ARTIFACT_SHA:
        raise RuntimeError("主 test.runner 生成产物哈希与冻结期望不一致")
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(repo_root) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    nonce = os.urandom(16).hex()
    request_digest = hashlib.sha256(f"{nonce}:{config_digest}:{artifact_sha}".encode("utf-8")).hexdigest()
    _req_obj = {"templates": templates, "categories": cats, "config_digest": config_digest, "nonce": nonce, "artifact_sha": artifact_sha}
    if body_checks is not None:
        _req_obj["body_checks"] = body_checks
    req = json.dumps(_req_obj, ensure_ascii=False)
    # -I 隔离用户 site/PYTHONPATH，bootstrap 强制把真实 repo root 放到 sys.path 首位，防止 cwd 伪造 v2 包影子
    _boot = "import sys,runpy; sys.path.insert(0,sys.argv[1]); runpy.run_module('v2.runtime.viz_test_runner', run_name='__main__')"
    _cmd = [sys.executable, "-I", "-X", "utf8", "-c", _boot, str(repo_root)]
    if hasattr(os, "posix_spawn"):
        with tempfile.TemporaryDirectory(prefix="viz-runner-") as td:
            ip = Path(td) / "in.json"; op = Path(td) / "out.json"; ep = Path(td) / "err.txt"
            ip.write_text(req, encoding="utf-8")
            with ip.open("r") as fi, op.open("w") as fo, ep.open("w") as fe:
                actions = [(os.POSIX_SPAWN_DUP2, fi.fileno(), 0), (os.POSIX_SPAWN_DUP2, fo.fileno(), 1), (os.POSIX_SPAWN_DUP2, fe.fileno(), 2)]
                pid = os.posix_spawn(sys.executable, _cmd, env, file_actions=actions)
            deadline = time.time() + 60.0; status = None
            while time.time() < deadline:
                wpid, st = os.waitpid(pid, os.WNOHANG)
                if wpid == pid:
                    status = st; break
                time.sleep(0.01)
            if status is None:
                try: os.kill(pid, 9); os.waitpid(pid, 0)
                except Exception: pass
                raise RuntimeError("模板独立 runner 超时")
            rc = os.waitstatus_to_exitcode(status)
            stdout = op.read_text(encoding="utf-8", errors="replace"); stderr = ep.read_text(encoding="utf-8", errors="replace")
    else:
        proc = subprocess.Popen(_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                cwd=str(repo_root), env=env)
        try:
            stdout, stderr = proc.communicate(req, timeout=60)
        except subprocess.TimeoutExpired:
            proc.kill(); proc.communicate(); raise RuntimeError("模板独立 runner 超时")
        rc = proc.returncode
    if rc != 0:
        raise RuntimeError(f"模板独立 runner 失败 rc={rc}: {(stderr or '').strip()[:300]}")
    try:
        out = json.loads(stdout)
    except Exception as exc:
        raise RuntimeError(f"模板独立 runner 输出非 JSON: {exc}") from exc
    checked = validate_runner_output(out, cats=cats, config_digest=config_digest, nonce=nonce,
                                     request_digest=request_digest, runner_sha=runner_sha, artifact_sha=artifact_sha,
                                     body_checks=body_checks)
    runner_info = dict(checked["runner_body"])
    events = checked["events"]
    _brs = [dict(r, run_digest=request_digest, config_digest=config_digest) for r in checked["body_results"]]
    _bevs = checked["body_events"]
    from ..runtime.test_registry import discard_test_results, register_test_event
    discard_test_results(lambda e: str((e.get("payload") or {}).get("test_id", "")).startswith(("viz_template::", "viz_body::")))
    for ev in list(events) + list(_bevs):
        register_test_event(ev)
    return {"events": events, "body_results": _brs, "body_events": _bevs, "runner_info": runner_info,
            "config_digest": config_digest, "request_digest": request_digest}


def run_template_self_tests(templates: Any, categories: list[str], body_checks: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """本次模板自测的完整自包含结果（供 pipeline 直接消费，不经模块全局传递）。"""
    return _execute_template_self_tests(templates, categories, body_checks=body_checks)


def template_self_test_events(templates: Any, categories: list[str], body_checks: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """通过独立进程 runner 执行模板自测与可选 body V1–V6 检查，产出并登记正式 8 字段 TestResultEvent。"""
    global _LAST_TEMPLATE_TEST_RESULTS, _LAST_TEMPLATE_BODY_RESULTS, _LAST_RUNNER_INFO
    run = _execute_template_self_tests(templates, categories, body_checks=body_checks)
    _LAST_RUNNER_INFO = dict(run["runner_info"])
    _LAST_TEMPLATE_BODY_RESULTS = [dict(r) for r in run["body_results"]]
    _LAST_TEMPLATE_TEST_RESULTS = [dict(ev["payload"]) for ev in run["events"]]
    return run["events"]


def last_template_test_results() -> list[dict[str, Any]]:
    return list(_LAST_TEMPLATE_TEST_RESULTS)


def last_template_body_results() -> list[dict[str, Any]]:
    return list(_LAST_TEMPLATE_BODY_RESULTS)


_ENVELOPE_KEYS = {"id", "ts", "seq", "category", "kind", "subject", "payload", "meta"}
_RUNNER_DEF_KEYS = {"id", "role", "version", "contract", "state", "subscribe", "produce", "timer", "ui", "selftest", "fn"}


def validate_runner_output(out: Any, *, cats: list[str], config_digest: str, nonce: str,
                           request_digest: str, runner_sha: str, artifact_sha: str,
                           body_checks: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """校验独立 runner 输出（身份/摘要/完整 8 协议 test.runner/事件信封/body 事件与结果绑定）。

    任一字段被篡改（含 body_events 的 all_ok/test_id/meta/多余键）均抛 RuntimeError，不接受静默通过。
    """
    if not isinstance(out, dict):
        raise RuntimeError("模板独立 runner 输出必须为对象")
    if not str(out.get("runner_id") or "").startswith("viz-test-runner:") or out.get("config_digest") != config_digest \
       or out.get("nonce") != nonce or out.get("request_digest") != request_digest or out.get("runner_sha") != runner_sha \
       or out.get("artifact_sha") != artifact_sha:
        raise RuntimeError("模板独立 runner 身份、nonce 或摘要校验失败")
    rb = out.get("runner_body")
    if not isinstance(rb, dict) or rb.get("id") != "test.runner" or rb.get("is_body_instance") is not True \
       or rb.get("has_snapshot_bytes") is not True or rb.get("has_restore_bytes") is not True \
       or not _RUNNER_DEF_KEYS <= set(rb.get("definition_keys") or []):
        raise RuntimeError("模板独立 runner 未使用完整 8 协议 test.runner 统一体")
    events = out.get("events") or []
    if not isinstance(events, list) or len(events) != len(cats):
        raise RuntimeError("模板独立 runner 事件数量与类别不一致")
    for ev in events:
        meta = ev.get("meta") if isinstance(ev, dict) else None
        if not isinstance(ev, dict) or set(ev) != _ENVELOPE_KEYS or ev.get("kind") != "TestResultEvent" or not isinstance(meta, dict) \
           or meta.get("runner_id") != out.get("runner_id") or meta.get("config_digest") != config_digest \
           or meta.get("runner_sha") != runner_sha or meta.get("request_digest") != request_digest \
           or meta.get("artifact_sha") != artifact_sha or not ev.get("ts"):
            raise RuntimeError("模板独立 runner 事件信封非法")
    brs = out.get("body_results") or []
    bevs = out.get("body_events") or []
    if body_checks is not None:
        if not isinstance(brs, list) or len(brs) != len(body_checks) or any(not isinstance(r, dict) for r in brs) \
           or [r.get("index") for r in brs] != list(range(len(body_checks))):
            raise RuntimeError("模板独立 runner body 检查数量或索引不一致")
        for req, r in zip(body_checks, brs):
            if str(req.get("id") or "") != r.get("id") or str(req.get("category") or "default") != r.get("category"):
                raise RuntimeError("模板独立 runner body 结果身份与请求不一致")
        if not isinstance(bevs, list) or len(bevs) != len(body_checks):
            raise RuntimeError("模板独立 runner body 事件数量不一致")
        for bev, r in zip(bevs, brs):
            bm = bev.get("meta") if isinstance(bev, dict) else None
            bp = bev.get("payload") if isinstance(bev, dict) else None
            if not isinstance(bev, dict) or set(bev) != _ENVELOPE_KEYS or bev.get("kind") != "TestResultEvent" or not isinstance(bm, dict) \
               or bm.get("runner_id") != out.get("runner_id") or bm.get("config_digest") != config_digest \
               or bm.get("runner_sha") != runner_sha or bm.get("request_digest") != request_digest or bm.get("artifact_sha") != artifact_sha \
               or not bev.get("ts") or not isinstance(bp, dict) or bool(bp.get("all_ok")) != bool(r.get("ok")) \
               or str(bp.get("test_id") or "") != f"viz_body::{r.get('id')}::{r.get('category')}":
                raise RuntimeError("模板独立 runner body 事件信封非法")
    return {"runner_body": dict(rb), "events": events, "body_results": brs, "body_events": bevs}
