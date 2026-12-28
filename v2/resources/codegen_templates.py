"""资源线：代码生成模板库（behavior.template → 可执行 Python 产物模板；SDK 半外置，代码线只按引用调用）。"""
from __future__ import annotations

import json as _json
from pathlib import Path
from typing import Any


def _load_handlers() -> dict[str, str]:
    path = Path(__file__).with_name("behavior_catalog.json")
    try:
        rows = _json.loads(path.read_text(encoding="utf-8")).get("handlers")
    except Exception as exc:
        raise ValueError(f"behavior_catalog.json 不可用: {exc}") from exc
    if not isinstance(rows, dict) or not rows:
        raise ValueError("behavior_catalog.json 缺少 handlers 注册表")
    return {str(k): str(v) for k, v in rows.items()}


_CATALOG_PATH = Path(__file__).with_name("behavior_catalog.json")
_CATALOG = _json.loads(_CATALOG_PATH.read_text(encoding="utf-8"))
_BEHAVIOR_HANDLERS = {str(k): str(v) for k, v in (_CATALOG.get("handlers") or {}).items()}
_BEHAVIOR_DEFAULTS = {str(k): dict(v) for k, v in (_CATALOG.get("defaults") or {}).items()}


def _q(value: Any) -> str:
    return _json.dumps(str(value), ensure_ascii=False)


def _first_sub_kind(body: dict[str, Any]) -> str:
    for it in body.get("subscribe") or []:
        if isinstance(it, dict) and isinstance(it.get("filter"), dict) and it["filter"].get("kind"):
            return str(it["filter"]["kind"])
    return ""


def _need_spec(b: dict[str, Any], *keys: str, body: dict[str, Any], kind: str) -> tuple[str, ...]:
    out = []
    for key in keys:
        val = b.get(key)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"{kind} 缺少 behavior.{key} 配置（禁止代码生成器内置业务默认语义）")
        out.append(val.strip())
    return tuple(out)


def render_code(body: dict[str, Any], definition: dict[str, Any], gen_id: str, gen_ver: str, sha_fn) -> tuple[str, str]:
    fn_ref = str((definition.get("contract") or {}).get("fnRef") or body.get("fn") or "")
    q = _q
    lines = ["# GENERATED - DO NOT EDIT", f"# body: {definition.get('id')}@{definition.get('version')}", f"# source: {body.get('source', '')}", f"# generator: {gen_id} v{gen_ver}", f"# fnRef: {fn_ref}"]
    from ..seal.formation_modules import normalize_modules
    _mods = normalize_modules(body.get("modules"), str(body.get("id") or "<render>"))
    _enabled = sorted(k for k, v in _mods.items() if v is not False)
    _off = sorted(k for k, v in _mods.items() if v is False)
    lines.append(f"COMPILED_MODULES = {q(_enabled)}")
    if _off:
        lines.append(f"COMPILED_OFF_MODULES = {q(_off)}")
    if _mods.get("ui") is not False:
        lines.append(f"UI_DESCRIPTOR = {q(_json.dumps(body.get('ui') or {}, ensure_ascii=False, sort_keys=True))}")
    if _mods.get("view") is not False:
        lines.append(f"VIEW_SCHEMA = {q(_json.dumps(body.get('ui') or {}, ensure_ascii=False, sort_keys=True))}")
    if _mods.get("observe") is not False and isinstance(body.get("observe"), dict):
        lines.append(f"OBSERVE_SPEC = {q(_json.dumps(body.get('observe'), ensure_ascii=False, sort_keys=True))}")
    if _mods.get("persist") is not False and isinstance(body.get("persist"), dict):
        lines.append(f"PERSIST_SPEC = {q(_json.dumps(body.get('persist'), ensure_ascii=False, sort_keys=True))}")
    if not (_mods.get("produce") or _mods.get("subscribe")):
        code_body = "\n".join(lines + ["# core disabled by module switches"]) + "\n"
        h = sha_fn(code_body.encode("utf-8"))
        return code_body + f"# hash: sha256:{h}\n", h
    b = body.get("behavior") if isinstance(body.get("behavior"), dict) else None
    kind = b.get("kind") if b else None
    handler = _BEHAVIOR_HANDLERS.get(str(kind or ""), "")
    defaults = _BEHAVIOR_DEFAULTS.get(str(kind or ""), {})
    params = body.get("params") or {}
    def _out(i=0):
        ps = body.get("produce") or []
        return str((ps[i] or {}).get("stream", "")) if i < len(ps) else ""
    if kind:
        lines += [f"FN_REF = {q(fn_ref)}", f"BEHAVIOR = {q(kind)}", ""]
    if kind == "test_runner":
        _tr_in = str(b.get("input_kind") or _first_sub_kind(body) or "").strip()
        (_tr_out,) = _need_spec(b, "output_kind", body=body, kind=kind)
        if not _tr_in:
            raise ValueError("test_runner 缺少 input_kind/subscribe.filter.kind 配置")
        lines += ["def build(params=None):", "    _p = dict(params or {})", "    def fresh(): return {'requests': 0, 'passed': 0, 'failed': 0, 'last_all_ok': None, 'results': []}", "    def eval_check(c, payload):", "        if c.get('template_check'):", "            try:", "                from v2.seal.viz_template_check import check_visual_templates", "                r = check_visual_templates(payload.get('templates'), str(c.get('category') or 'default'), c.get('params'))", "                return {'name': str(c.get('name', '')), 'ok': bool(r['ok']), 'errors': r.get('errors') or [], 'template': r.get('template')}", "            except Exception as exc:", "                return {'name': str(c.get('name', '')), 'ok': False, 'errors': [{'code': 'EXC', 'detail': str(exc)}]}", "        return {'name': str(c.get('name', '')), 'ok': bool(c.get('ok'))}", "    def fn(body, event, engine):", "        state = getattr(body, 'state', None)", "        if not isinstance(state, dict) or 'requests' not in state: state = fresh()", f"        if event.get('kind') != {q(_tr_in)}: state['results'] = list(state.get('results', [])); return state, []", "        payload = event.get('payload') or {}; checks = list(payload.get('checks') or [])", "        results = [eval_check(c, payload) for c in checks]", "        passed = sum(1 for r in results if r['ok']); failed = len(results) - passed; all_ok = failed == 0 and len(results) > 0", "        state['requests'] = int(state.get('requests', 0)) + 1; state['passed'] = int(state.get('passed', 0)) + passed; state['failed'] = int(state.get('failed', 0)) + failed; state['last_all_ok'] = all_ok; state['results'] = results[-32:]", f"        return state, [{{'stream': __OUT__, 'kind': {q(_tr_out)}, 'payload': {{'test_id': str(payload.get('test_id', 'test')), 'all_ok': all_ok, 'total': len(results), 'passed': passed, 'failed': failed, 'results': results, 'body_id': getattr(body, 'id', '')}}}}]", "    return fn"]
    elif handler == "h01":
        ind = str(b.get("indicator") or params.get("indicator") or defaults.get("indicator") or "").strip().lower(); win = b.get("window", params.get("window", defaults.get("window")))
        if not ind or not isinstance(win, int) or win < 2:
            raise ValueError(f"{kind} 缺少 indicator/window 配置（禁止代码生成器内置业务默认语义）")
        trig = str(b.get("trigger_kind") or _first_sub_kind(body) or "").strip()
        (out_kind,) = _need_spec(b, "output_kind", body=body, kind=kind)
        if not trig:
            raise ValueError(f"{kind} 缺少 trigger_kind/subscribe.filter.kind 配置")
        field = str(b.get("input_field") or params.get("input_field") or defaults.get("input_field") or "").strip()
        if not field:
            raise ValueError(f"{kind} 缺少 input_field 配置")
        out_stream = str(b.get("output_stream") or _out() or "").strip()
        if not out_stream:
            raise ValueError(f"{kind} 缺少 output_stream/produce 流配置")
        out_field = str(b.get("output_field") or params.get("output_field") or defaults.get("output_field") or "").strip()
        if not out_field:
            raise ValueError(f"{kind} 缺少 output_field 配置")
        lines += ["def build(params=None):", "    _p = dict(params or {})", f"    window_n = int(_p.get('window', {win}))", "    def fn(body, event, engine):", "        state = getattr(body, 'state', None)", "        if not isinstance(state, dict) or 'window' not in state: state = {'window': [], 'last': None, 'count': 0}", f"        if event.get('kind') != {q(trig)}: return state, []", "        payload = event.get('payload', {}) or {}", f"        try: value = float(payload.get({q(field)}, 0.0))", "        except Exception: value = 0.0", "        queue = list(state.get('window', [])) + [value]", "        if len(queue) > window_n: queue = queue[-window_n:]", "        state['window'] = queue; state['count'] = int(state.get('count', 0)) + 1", "        if len(queue) < max(2, window_n): return state, []", f"        indicator = {q(ind)}", "        if indicator == 'rsi':", "            gains = 0.0; losses = 0.0", "            for i in range(1, len(queue)):", "                d = queue[i] - queue[i - 1]", "                if d > 0: gains += d", "                else: losses -= d", "            ag = gains / (len(queue) - 1); al = losses / (len(queue) - 1)", "            result = 100.0 if al == 0 else round(100.0 - 100.0 / (1.0 + ag / al), 6)", "        elif indicator == 'ema':", "            k = 2.0 / (window_n + 1.0); ema = queue[0]", "            for v in queue[1:]: ema = v * k + ema * (1.0 - k)", "            result = round(ema, 6)", "        else: result = round(sum(queue) / len(queue), 6)", "        state['last'] = result", "        return state, [{'stream': " + q(out_stream) + ", 'kind': " + q(out_kind) + ", 'payload': {'symbol': payload.get('symbol'), 'seq': payload.get('seq'), " + q(out_field) + ": result, 'fill': len(queue)}}]", "    return fn"]
    elif handler == "h02":
        _in = str(b.get("input_kind") or _first_sub_kind(body) or "").strip()
        (_outk,) = _need_spec(b, "output_kind", body=body, kind=kind)
        if not _in: raise ValueError(f"{kind} 缺少 input_kind/subscribe.filter.kind 配置")
        _base = params.get("base", defaults.get("base")); _drift = params.get("drift", defaults.get("drift")); _wave = params.get("wave", defaults.get("wave")); _sym = params.get("symbol", defaults.get("symbol"))
        if _sym in (None, ""):
            raise ValueError(f"{kind} 缺少 symbol 配置（catalog defaults 也没有）")
        lines += ["def build(params=None):", "    _p = dict(params or {})", "    import math", f"    base = float(_p.get('base', {_base!r})); drift = float(_p.get('drift', {_drift!r})); wave = float(_p.get('wave', {_wave!r})); symbol = str(_p.get('symbol', {q(_sym)}))", "    def price(n): return round(base + drift * n + wave * math.sin(n / 3.0), 6)", "    def fn(body, event, engine):", "        state = getattr(body, 'state', None)", "        if not isinstance(state, dict): state = {'cursor': 0, 'emitted': 0, 'skipped': 0}", f"        if event.get('kind') == {q(_in)}:", "            if (event.get('payload') or {}).get('body_id') != body.id: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []", "            n = int(state.get('cursor', 0)); state['cursor'] = n + 1; state['emitted'] = int(state.get('emitted', 0)) + 1", f"            return state, [{{'stream': __OUT__, 'kind': {q(_outk)}, 'payload': {{'symbol': symbol, 'seq': n, 'price': price(n), 'ts': n * 1000}}}}]", "        return state, []", "    return fn"]
    elif handler == "h03":
        _sink_path = str(params.get("path") or b.get("path") or "").strip()
        if not _sink_path:
            raise ValueError(f"{kind} 缺少 params.path 配置（禁止代码生成器内置业务默认产物路径）")
        _sink_kind = next((str((it.get("filter") or {}).get("kind")) for it in (body.get("subscribe") or [])
                           if isinstance(it, dict) and isinstance(it.get("filter"), dict) and (it.get("filter") or {}).get("kind")), "")
        if not _sink_kind:
            raise ValueError(f"{kind} 缺少 subscribe.filter.kind 配置（禁止代码生成器内置业务默认事件类型）")
        lines += ["def build(params=None):", "    _p = dict(params or {})", "    from pathlib import Path", "    import json as _json", f"    raw = Path(str(_p.get('path', {q(_sink_path)})))", "    if not raw.is_absolute():", "        root = next((p for p in Path(__file__).resolve().parents if (p / 'v2/config').is_dir()), Path.cwd()); raw = root / raw", "    raw.parent.mkdir(parents=True, exist_ok=True); raw.write_text('', encoding='utf-8')", "    def fn(body, event, engine):", "        state = getattr(body, 'state', None)", "        if not isinstance(state, dict): state = {'written': 0, 'last': None}", f"        if event.get('kind') != {q(_sink_kind)}: return state, []", "        payload = event.get('payload', {}) or {}; raw.open('a', encoding='utf-8').write(_json.dumps(payload, sort_keys=True, separators=(',', ':')) + '\\n')", "        state['written'] = int(state.get('written', 0)) + 1; state['last'] = payload; return state, []", "    return fn"]
    elif handler == "h04":
        _in = str(b.get("input_kind") or _first_sub_kind(body) or "").strip()
        (_outk,) = _need_spec(b, "output_kind", body=body, kind=kind)
        if not _in: raise ValueError(f"{kind} 缺少 input_kind/subscribe.filter.kind 配置")
        _sym = params.get("symbol", defaults.get("symbol"))
        if _sym in (None, ""):
            raise ValueError(f"{kind} 缺少 symbol 配置（catalog defaults 也没有）")
        lines += ["def build(params=None):", "    _p = dict(params or {})", f"    symbol = str(_p.get('symbol', {q(_sym)}))", "    def delta_at(n):", "        key = ('A', 'B', 'C')[n % 3]; op = ('upsert', 'touch', 'remove')[n % 3]", "        return {'entity': key, 'op': op, 'delta': {'balance': 7 * n - 3, 'qty': 2 * n + 1, 'tag': 't' + str(n % 7)}}", "    def fn(body, event, engine):", "        state = getattr(body, 'state', None)", "        if not isinstance(state, dict): state = {'cursor': 0, 'emitted': 0, 'skipped': 0}", f"        if event.get('kind') != {q(_in)}: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []", "        if (event.get('payload') or {}).get('body_id') != body.id: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []", "        n = int(state.get('cursor', 0)); state['cursor'] = n + 1; state['emitted'] = int(state.get('emitted', 0)) + 1", f"        return state, [{{'stream': __OUT__, 'kind': {q(_outk)}, 'payload': {{'seq': n, 'symbol': symbol, **delta_at(n)}}}}]", "    return fn"]
    elif handler == "h05":
        wanted_kind = str(params.get("kind") or b.get("kind") or "").strip()
        if not wanted_kind:
            raise ValueError(f"{kind} 缺少 params.kind 配置（禁止代码生成器内置业务默认事件类型）")
        lines += ["def build(params=None):", "    _p = dict(params or {})", "    import json as _json", f"    wanted = _p.get('kind', {q(wanted_kind)})", "    def fn(body, event, engine):", "        state = getattr(body, 'state', None)", "        if not isinstance(state, dict): state = {'schema': 'entity.snapshot', 'version': '1.0.0', 'frames': [], 'written': 0, 'skipped': 0}", "        if wanted is not None and event.get('kind') != wanted: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []", "        frames = list(state.get('frames', [])); frames.append(_json.dumps(event.get('payload') or {}, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8').decode('utf-8'))", "        state['frames'] = frames; state['written'] = int(state.get('written', 0)) + 1; return state, []", "    return fn"]
    elif handler == "h06":
        (in_k, timer_k, out_k) = _need_spec(b, "input_kind", "timer_kind", "output_kind", body=body, kind=kind)
        lines += ["def build(params=None):", "    _p = dict(params or {})", "    import math", f"    ang = float(_p.get('angle', {params.get('angle', defaults.get('angle'))!r})); loop_gain = float(_p.get('gain', {params.get('gain', defaults.get('gain'))!r})); arm = max(0, int(_p.get('arm_at', {params.get('arm_at', defaults.get('arm_at'))!r})))", "    def fn(body, event, engine):", "        state = getattr(body, 'state', None)", "        if not isinstance(state, dict): state = {'tick': 0, 'emitted': 0, 'skipped': 0, 'closed': 0, 'last_signal': 0.0, 'pending_feedback': []}", "        kind = event.get('kind'); payload = event.get('payload') or {}", f"        if kind == {q(in_k)}: state['pending_feedback'] = list(state.get('pending_feedback', [])) + [dict(payload)]; state['closed'] = int(state.get('closed', 0)) + 1; return state, []", f"        if kind != {q(timer_k)}: return state, []", "        if payload.get('body_id') != body.id: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []", "        n = int(state.get('tick', 0)); state['tick'] = n + 1", "        if n < arm: return state, []", "        feedback = state.get('pending_feedback') or []; state['pending_feedback'] = []; closed_from = [int(f.get('perf_id', -1)) for f in feedback]", "        base = math.sin(ang * n); state['last_base'] = round(base, 6); value = base", "        if feedback: perf_ratio = math.fsum(float(f.get('perf_ratio', 0.0)) for f in feedback); value = base * (1.0 - loop_gain) + loop_gain * (base - perf_ratio)", "        value = round(max(-1.0, min(1.0, value)), 6)", "        symbol = str((getattr(body, 'definition', {}) or {}).get('contract', {}).get('fnRef', ''))", "        seq = int(state.get('emitted', 0)); state['emitted'] = seq + 1; state['last_signal'] = value", f"        return state, [{{'stream': __OUT__, 'kind': {q(out_k)}, 'payload': {{'signal_id': 'sig-' + str(n), 'tick': n, 'phase': '信号', 'value': value, 'base': round(base, 6), 'closed_from': closed_from, 'loop': bool(closed_from), 'symbol': symbol}}}}]", "    return fn"]
    elif handler == "h07":
        (in_k, timer_k, out_k) = _need_spec(b, "input_kind", "timer_kind", "output_kind", body=body, kind=kind)
        lines += ["def build(params=None):", "    _p = dict(params or {})", f"    lag = max(1, int(_p.get('delay', {params.get('delay', defaults.get('delay'))!r}))); cap = max(1, int(_p.get('capacity', {params.get('capacity', defaults.get('capacity'))!r})))", "    def fn(body, event, engine):", "        state = getattr(body, 'state', None)", "        if not isinstance(state, dict): state = {'tick': 0, 'delay_queue': [], 'enqueued': 0, 'dequeued': 0, 'skipped': 0, 'max_depth': 0, 'overflow': 0}", "        kind = event.get('kind'); payload = event.get('payload') or {}", f"        if kind == {q(in_k)}:", "            queue = list(state.get('delay_queue', []))", "            if len(queue) >= cap: state['overflow'] = int(state.get('overflow', 0)) + 1; return state, []", "            tick = int(state.get('tick', 0)); queue.append({'perf_id': payload.get('perf_id'), 'perf': float(payload.get('perf', 0.0)), 'perf_ratio': float(payload.get('perf_ratio', 0.0)), 'due': tick + lag, 'loop': bool(payload.get('loop'))})", "            state['delay_queue'] = queue; state['enqueued'] = int(state.get('enqueued', 0)) + 1; state['max_depth'] = max(int(state.get('max_depth', 0)), len(queue)); return state, []", f"        if kind != {q(timer_k)}: return state, []", "        if payload.get('body_id') != body.id: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []", "        tick = int(state.get('tick', 0)) + 1; state['tick'] = tick; queue = list(state.get('delay_queue', [])); due = [item for item in queue if int(item.get('due', 0)) <= tick]", "        if not due: return state, []", "        state['delay_queue'] = [item for item in queue if int(item.get('due', 0)) > tick]; state['dequeued'] = int(state.get('dequeued', 0)) + len(due)", f"        return state, [{{'stream': __OUT__, 'kind': {q(out_k)}, 'payload': {{'perf_id': item.get('perf_id'), 'perf': item.get('perf'), 'perf_ratio': item.get('perf_ratio'), 'phase': '延迟', 'released_tick': tick, 'queued_at': int(item.get('due', 0)) - lag, 'lag': lag}}}} for item in due]", "    return fn"]
    elif handler == "h08":
        (_mat_snap, _mat_delta, _mat_out) = _need_spec(b, 'snapshot_kind', 'delta_kind', 'output_kind', body=body, kind=kind)
        lines += ['def build(params=None):', '    _p = dict(params or {})', f"    every = max(1, int(_p.get('snapshot_every', {params.get('snapshot_every', defaults.get('snapshot_every'))!r}))); with_meta = bool(_p.get('include_meta', {params.get('include_meta', defaults.get('include_meta'))!r}))", "    def fresh(): return {'store': {'seq': 0, 'entities': []}, 'applied': 0, 'emitted': 0, 'skipped': 0, 'last_seq': -1}", '    def read(body):', "        state = getattr(body, 'state', None)", "        return state if isinstance(state, dict) and set(state) == {'store', 'applied', 'emitted', 'skipped', 'last_seq'} else fresh()", '    def apply_store(store, payload, op):', "        seq = int(store.get('seq', 0)) + 1; entities = [dict(e) for e in store.get('entities', [])]; key = str(payload.get('entity', '')); delta = payload.get('delta') or {}", "        if op == 'remove': entities = [e for e in entities if e.get('key') != key]", '        else:', "            idx = next((i for i, e in enumerate(entities) if e.get('key') == key), None)", "            if idx is None: entities.append({'key': key, 'balance': 0, 'qty': 0, 'last_tag': ''}); idx = len(entities) - 1", '            entity = entities[idx]', "            if op == 'upsert': entity['balance'] = int(entity['balance']) + int(delta.get('balance', 0)); entity['qty'] = int(entity['qty']) + int(delta.get('qty', 0)); entity['last_tag'] = str(delta.get('tag', entity['last_tag']))", "            elif op == 'touch': entity['last_tag'] = str(delta.get('tag', entity['last_tag']))", "        entities.sort(key=lambda e: str(e.get('key', '')))", "        return {'seq': seq, 'entities': entities}", '    def materialize(store):', "        entities = [dict(e) for e in store.get('entities', [])]; balances = [int(e['balance']) for e in entities]; qtys = [int(e['qty']) for e in entities]; tb = sum(balances); tq = sum(qtys)", "        return {'schema': 'entity.snapshot', 'version': '1.0.0', 'seq': int(store.get('seq', 0)), 'count': len(entities), 'total_balance': tb, 'total_qty': tq, 'mean_balance': tb // len(entities) if entities else 0, 'handover': sum(b * q for b, q in zip(balances, qtys)), 'entities': entities}", '    def fn(body, event, engine):', "        state = read(body); kind = event.get('kind')", "        if kind == __MAT_SNAP__:", "            snapshot = event.get('payload') or {}; state['store'] = {'seq': int(snapshot.get('seq', 0)), 'entities': [dict(e) for e in snapshot.get('entities') or []]}; state['applied'] = int(snapshot.get('seq', 0)); return state, []", "        if kind != __MAT_DELTA__: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []", "        payload = event.get('payload') or {}; op = event.get('op') or payload.get('op'); store = apply_store(state.get('store') or {'seq': 0, 'entities': []}, payload, None if op is None else str(op))", "        state['store'] = store; state['applied'] = int(store['seq'])", "        if op is not None: state['last_seq'] = int(payload.get('seq', store['seq'] - 1))", "        if int(store['seq']) % every != 0: return state, []", "        snapshot = materialize(store); n = int(state.get('emitted', 0)); state['emitted'] = n + 1; out_payload = dict(snapshot)", "        if with_meta: out_payload = {**snapshot, 'meta': {'body': str(getattr(body, 'id', '')), 'version': str(getattr(body, 'version', '1.0.0')), 'mode': 'delta→snapshot'}}", "        return state, [{'stream': __OUT__, 'kind': __MAT_OUT__, 'payload': out_payload}]", '    return fn']
        lines = [ln.replace('__MAT_SNAP__', q(_mat_snap)).replace('__MAT_DELTA__', q(_mat_delta)).replace('__MAT_OUT__', q(_mat_out)) for ln in lines]
    elif handler == "h09":
        _pad_map = b.get("pad_map")
        if not isinstance(_pad_map, dict) or not _pad_map:
            raise ValueError(f"{kind} 缺少 behavior.pad_map 配置（禁止代码生成器内置业务默认映射）")
        _pads_order = tuple(b.get("pads_order") or list(dict.fromkeys(str(v) for v in _pad_map.values())))
        if not _pads_order or any(not str(n).strip() for n in _pads_order):
            raise ValueError(f"{kind} 的 pads_order 必须为非空视图格列表")
        _pad_sources = b.get("pad_sources") if isinstance(b.get("pad_sources"), dict) else {}
        _stream_sources = b.get("stream_sources") if isinstance(b.get("stream_sources"), dict) else {}
        _pool_pad = str(b.get("pool_pad") or "").strip()
        _pool_pad_expr = repr(_pool_pad)
        (_dash_out,) = _need_spec(b, 'output_kind', body=body, kind=kind)
        lines += ['def build(params=None):', '    _p = dict(params or {})', f"    window = max(1, int(_p.get('ma_window', {params.get('ma_window', defaults.get('ma_window'))!r}))); cap = max(1, int(_p.get('capacity', {params.get('capacity', defaults.get('capacity'))!r})))", f"    pads_order = {_pads_order!r}", f"    pad_map = {_pad_map!r}", '    import json as _json', f"    pad_sources = {_pad_sources!r}", f"    pool_pad = {_pool_pad_expr}", "    def fresh(): return {'ledger': {}, 'frames': 0, 'seen': 0, 'skipped': 0, 'pads': {n: {'seen': 0, 'source': pad_sources.get(n, ''), 'payload': None} for n in pads_order}, 'last_frame': None}", '    def read(body):', "        state = getattr(body, 'state', None)", '        if not isinstance(state, dict): return fresh()', '        f = fresh()', '        for k, v in f.items(): state.setdefault(k, v)', "        pads = state.get('pads')", "        if not isinstance(pads, dict): state['pads'] = f['pads']", '        else:', "            for name, cell in f['pads'].items(): pads.setdefault(name, dict(cell))", "        if not isinstance(state.get('ledger'), dict): state['ledger'] = {}", '        return state', '    def fn(body, event, engine):', "        state = read(body); kind = event.get('kind'); stream_name = str(event.get('stream') or ''); payload = event.get('payload') or {}", "        source = str(event.get('subject') or event.get('producer') or event.get('from') or '')", "        if not source and isinstance(payload, dict): source = str(payload.get('body_id') or payload.get('body') or '')", f"        stream_sources = {_stream_sources!r}", "        if not source: source = stream_sources.get(stream_name, '')", '        allowed = {}', "        for item in ((getattr(body, 'definition', {}) or {}).get('subscribe', {}) or {}).get('streams') or []:", "            fk = (item.get('filter') or {}).get('kind')", "            if fk: allowed[str(fk)] = str(item.get('stream') or '')", '        pad = pad_map.get(kind)', '        if pad is not None and stream_name and stream_name != allowed.get(kind): pad = None', "        if pad is None: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []", "        state['seen'] = int(state.get('seen', 0)) + 1; cell = {'seen': int(state['pads'][pad]['seen']) + 1, 'source': source, 'payload': payload}; state['pads'][pad] = cell", "        ledger = dict(state['ledger']); key = stream_name or allowed.get(kind) or ('<unknown:' + str(kind) + '>'); entry = dict(ledger.get(key) or {'count': 0, 'last': ''}); entry['count'] = int(entry['count']) + 1; entry['last'] = _json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False); ledger[key] = entry; state['ledger'] = ledger", "        if pool_pad and pad == pool_pad and isinstance(payload.get('items'), list):", "            items = list(payload['items']); panel = {'size': len(items), 'capacity': cap, 'keys': [i['key'] for i in items], 'stages': [i['stage'] for i in items]}; cell['payload'] = {**payload, 'panel': panel}; state['pads'][pad] = cell", "        state['frames'] = int(state.get('frames', 0)) + 1; frame_payload = {'op': 'dashboard', 'frame': int(state['frames']), 'pads': {k: dict(v) for k, v in state['pads'].items()}}; state['last_frame'] = frame_payload", "        return state, [{'stream': __OUT__, 'kind': __DASH_OUT__, 'payload': frame_payload}]", '    return fn']
        lines = [ln.replace('__DASH_OUT__', q(_dash_out)) for ln in lines]
    elif handler == "h10":
        _subs = {str(it.get("stream")) for it in (body.get("subscribe") or []) if isinstance(it, dict) and it.get("stream")}
        _produce = [it for it in (body.get("produce") or []) if isinstance(it, dict)]
        _ps = str(b.get("pool_stream") or next((it.get("stream") for it in _produce if it.get("payload") == "command" and it.get("stream") not in _subs), "") or "")
        _pd = str(b.get("drain_stream") or next((it.get("stream") for it in _produce if it.get("payload") == "snapshot"), "") or "")
        _children = [c for c in (body.get("children") or []) if isinstance(c, dict)]
        _delay_id = next((c.get("id") for c in _children if _ps in [str(x.get("stream")) for x in (c.get("produce") or []) if isinstance(x, dict)]), None)
        _drain_id = next((c.get("id") for c in _children if _ps in [str(x.get("stream")) for x in (c.get("subscribe") or []) if isinstance(x, dict)] and not (c.get("produce") or [])), None)
        _delay_key = f"{_delay_id}.state" if _delay_id else str(b.get("delay_key") or "")
        _drain_key = f"{_drain_id}.state" if _drain_id else str(b.get("drain_key") or "")
        if not (_ps and _pd and _delay_key and _drain_key):
            # 无业务拓扑的模板（如 growth tpl.*）回落到由 body id 派生的独立命名，不硬编码任何既有业务流/子体名
            _tid = str(body.get("id") or "pool")
            _ps = _ps or (_tid + ".events")
            _pd = _pd or (_tid + ".drain")
            _delay_key = _delay_key or (_tid + ".feed.state")
            _drain_key = _drain_key or (_tid + ".drain.state")
        (_sp_cmd, _sp_evt, _sp_timer, _sp_bar) = _need_spec(b, 'command_kind', 'event_kind', 'timer_kind', 'bar_kind', body=body, kind=kind)
        lines += ['def build(params=None):', '    _p = dict(params or {})', f"    cap = max(1, int(_p.get('capacity', {params.get('capacity', defaults.get('capacity'))!r}))); life = max(1, int(_p.get('stay', {params.get('stay', defaults.get('stay'))!r}))); delay_key = {_delay_key!r}; drain_key = {_drain_key!r}", f"    ST = ('候选', '入池', '停留', '到期', '离开'); CAND, POOLED, STAY, EXP, LEFT = ST; EX = 'expired'; PS = {_ps!r}; PD = {_pd!r}", "    def dblank(): return {'queued': [], 'accepted': 0, 'released': 0}", '    def dstep(delay, cmd, tick):', "        queued = delay.setdefault('queued', [])", "        if len(queued) >= cap: delay['overflow'] = int(delay.get('overflow', 0)) + 1; return", "        queued.append({'op': str(cmd.get('op', '')), 'key': str(cmd.get('key', '')), 'score': int(cmd.get('score', 0)), 'due': int(tick) + 1, 'by': str(cmd.get('by', 'command'))}); delay['accepted'] = int(delay.get('accepted', 0)) + 1", '    def drelease(delay, tick):', "        queued = delay.setdefault('queued', []); due = [d for d in queued if int(d['due']) <= tick]; delay['queued'] = [d for d in queued if int(d['due']) > tick]; delay['released'] = int(delay.get('released', 0)) + len(due); return due", '    def blank():', "        return {'tick': 0, 'items': [], 'candidates': [], 'pending': [], 'raise_queue': [], 'stage_ct': {s: 0 for s in ST}, 'commands': [], 'events': [], 'settles': 0, 'skipped': 0, 'relayed': 0, 'children': {delay_key: dblank(), drain_key: {'snapshots': 0}}}", "    def ev(**payload): return {'stream': PS, 'kind': __SP_EVT__, 'payload': payload}", '    def snap(pool, t):', "        drain = pool['children'][drain_key]; drain['snapshots'] = int(drain.get('snapshots', 0)) + 1; items = pool['items']", "        return [{'stream': PD, 'kind': __SP_EVT__, 'payload': {'op': 'snapshot', 'tick': t, 'size': len(items), 'capacity': cap, 'keys': [i['key'] for i in items], 'stages': [i['stage'] for i in items]}}]", '    def lifecycle(pool):', "        out = []; t = int(pool['tick']); candidates = pool['candidates']; items = pool['items']; fresh_upto = int(pool.pop('fresh_upto', len(candidates)))", '        while fresh_upto > 0 and len(items) < cap:', "            fresh_upto -= 1; raw = candidates.pop(0); born = t + int(raw.get('aging', 0)); item = {'key': str(raw.get('key', '')), 'score': int(raw.get('score', 0)), 'stage': POOLED, 'born': born}; items.append(item); pool['stage_ct'][POOLED] += 1; out.append(ev(op='enter', key=item['key'], score=item['score'], stage=item['stage'], tick=t))", '        for item in items:', "            if item['stage'] == POOLED and t - int(item['born']) >= 1: item['stage'] = STAY; pool['stage_ct'][STAY] += 1; out.append(ev(op='stay', key=item['key'], score=item['score'], stage=item['stage'], tick=t, born=int(item['born'])))", '        leaving = []', '        for item in items:', "            if item['stage'] != STAY: continue", "            if t - int(item['born']) >= life: item['stage'] = EXP; pool['stage_ct'][EXP] += 1; item['leave_reason'] = EX; out.append(ev(op='expire', key=item['key'], score=item['score'], stage=item['stage'], tick=t, born=int(item['born']))); leaving.append(item)", "        for item in leaving: item['stage'] = LEFT; pool['stage_ct'][LEFT] += 1; out.append(ev(op='leave', key=item['key'], score=item['score'], stage=item['stage'], tick=t, born=int(item['born']), reason=str(item.get('leave_reason', EX))))", "        pool['items'] = [i for i in items if i['stage'] != LEFT]; return out", '    def apply_commands(pool, t):', "        out = []; pending, pool['pending'] = pool['pending'], []", '        for cmd in pending:', "            op = str(cmd.get('op', '')); key = str(cmd.get('key', ''))", "            if op == 'insert_item': pool['candidates'].append({'key': key, 'score': int(cmd.get('score', 0)), 'lift': bool(cmd.get('lift'))}); pool['stage_ct'][CAND] += 1; out.append(ev(op='candidate', key=key, stage=CAND, tick=t, lifted=bool(cmd.get('lift'))))", "            elif op == 'reenter_item': pool['candidates'].append({'key': key, 'score': int(cmd.get('score', 0)), 'lift': True, 'aging': int(cmd.get('aging', 0))}); pool['stage_ct'][CAND] += 1; out.append(ev(op='candidate', key=key, stage=CAND, tick=t, lifted=True))", "            elif op == 'evict_item':", "                item = next((i for i in pool['items'] if i['key'] == key), None)", '                if item is None: continue', "                item['born'] = min(int(item['born']), t - life); out.append(ev(op='evict_request', key=key, stage=str(item['stage']), tick=t, requested_by=str(cmd.get('by', 'command'))))", "            elif op == 'raise_pool':", "                raised = [dict(i) for i in pool['items']]; pool['items'] = []; pool['raise_queue'].extend({'key': i['key'], 'score': int(i['score'])} for i in raised); out.append(ev(op='raise', tick=t, raised=len(raised)))", '        return out', '    def settle(pool, t):', "        delay = pool['children'][delay_key]; before = len(pool['candidates']); due = drelease(delay, t); pool['pending'].extend({'op': d['op'], 'key': d.get('key', ''), 'score': d.get('score', 0), 'by': d.get('by', '')} for d in due)", "        while pool['raise_queue']:", "            head = pool['raise_queue'].pop(0); pool['pending'].append({'op': 'reenter_item', 'key': head['key'], 'score': head['score'], 'lift': True, 'aging': 0}); delay['accepted'] = int(delay.get('accepted', 0)) + 1; pool['relayed'] = int(pool.get('relayed', 0)) + 1", "        out = apply_commands(pool, t); pool['fresh_upto'] = before; return out", '    def fn(body, event, engine):', "        state = getattr(body, 'state', None)", "        if not isinstance(state, dict) or 'stage_ct' not in state: state = blank()", "        kind = event.get('kind'); payload = event.get('payload') or {}; tick = int(state['tick']); out = []", "        if kind == __SP_CMD__:", "            state['commands'].append({'op': str(payload.get('op', '')), 'key': str(payload.get('key', '')), 'settle': bool(payload.get('settle'))})", "            if payload.get('settle'): dstep(state['children'][delay_key], {'op': str(payload.get('op', '')), 'key': str(payload.get('key', '')), 'score': int(payload.get('score', 0)), 'by': 'command'}, tick)", "            else: state['pending'].append(dict(payload)); out.extend(apply_commands(state, tick))", "        elif kind == __SP_TIMER__:", "            if payload.get('body_id') != body.id: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []", "            state['tick'] = tick = tick + 1", "            if payload.get('kind') == 'settle': state['settles'] = int(state.get('settles', 0)) + 1; out.extend(settle(state, tick))", '            else: out.extend(settle(state, tick)); out.extend(lifecycle(state))', "        elif kind == __SP_BAR__:", "            key = str(payload.get('symbol', '?')); state['candidates'].append({'key': key, 'score': int(float(payload.get('price', 0.0)) * 100)}); state['stage_ct'][CAND] += 1; out.append(ev(op='candidate', key=key, stage=CAND, tick=tick, lifted=False))", '        else: return state, []', "        if out: out.extend(snap(state, tick)); state['events'].extend({'op': e['payload'].get('op'), 'key': e['payload'].get('key')} for e in out if e['kind'] == __SP_EVT__)", '        return state, out', '    return fn']
        lines = [ln.replace('__SP_CMD__', q(_sp_cmd)).replace('__SP_EVT__', q(_sp_evt)).replace('__SP_TIMER__', q(_sp_timer)).replace('__SP_BAR__', q(_sp_bar)) for ln in lines]
    elif handler == "h11":
        (_ex_in, _ex_out) = _need_spec(b, 'input_kind', 'output_kind', body=body, kind=kind)
        lines += ["def build(params=None):", "    _p = dict(params or {})", "    def fn(body, event, engine):", "        state = getattr(body, 'state', None)", "        if not isinstance(state, dict): state = {'orders': 0, 'skipped': 0, 'position': 0.0}", "        if event.get('kind') != __EX_IN__: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []", "        payload = event.get('payload') or {}; value = float(payload.get('value', 0.0)); side = -1 if bool(payload.get('loop')) else 1; qty = round(value * side * 10.0, 6)", "        if qty == 0.0: return state, []", "        seq = int(state.get('orders', 0)); state['orders'] = seq + 1; state['position'] = round(float(state.get('position', 0.0)) + qty, 6)", "        return state, [{'stream': __OUT__, 'kind': __EX_OUT__, 'payload': {'order_id': 'ord-' + str(seq), 'signal_id': payload.get('signal_id'), 'phase': '执行', 'side': 'buy' if qty > 0 else 'sell', 'qty': qty, 'position': state['position'], 'loop': bool(payload.get('loop'))}}]", "    return fn"]
        lines = [ln.replace('__EX_IN__', q(_ex_in)).replace('__EX_OUT__', q(_ex_out)) for ln in lines]
    elif handler == "h12":
        (_fp_in, _fp_ignore, _fp_out) = _need_spec(b, 'input_kind', 'ignore_kind', 'output_kind', body=body, kind=kind)
        lines += ["def build(params=None):", "    _p = dict(params or {})", "    def fn(body, event, engine):", "        state = getattr(body, 'state', None)", "        if not isinstance(state, dict): state = {'perf_id': 0, 'cum': 0.0, 'skipped': 0, 'last': None}", "        if event.get('kind') not in (__FP_IN__, __FP_IGNORE__): state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []", "        if event.get('kind') == __FP_IGNORE__: return state, []", "        payload = event.get('payload') or {}; qty = float(payload.get('qty', 0.0)); perf = round(qty * 0.35, 6)", "        perf_ratio = round(perf / (abs(qty) * 3.5) if qty else 0.0, 6); seq = int(state.get('perf_id', 0)); state['perf_id'] = seq + 1; state['cum'] = round(float(state.get('cum', 0.0)) + perf, 6); state['last'] = perf", "        return state, [{'stream': __OUT__, 'kind': __FP_OUT__, 'payload': {'perf_id': seq, 'order_id': payload.get('order_id'), 'phase': '绩效', 'perf': perf, 'perf_ratio': perf_ratio, 'cum': state['cum'], 'loop': bool(payload.get('loop'))}}]", "    return fn"]
        lines = [ln.replace('__FP_IN__', q(_fp_in)).replace('__FP_IGNORE__', q(_fp_ignore)).replace('__FP_OUT__', q(_fp_out)) for ln in lines]
    elif handler == "h13":
        _wd_in = str(b.get("input_kind") or _first_sub_kind(body) or "").strip()
        (_wd_out,) = _need_spec(b, "output_kind", body=body, kind=kind)
        if not _wd_in:
            raise ValueError(f"{kind} 缺少 input_kind/subscribe.filter.kind 配置")
        lines += ["def build(params=None):", "    _p = dict(params or {})", "    def fresh(): return {'commands': 0, 'last_action': '', 'last_render': {}}", "    def fn(body, event, engine):", "        state = getattr(body, 'state', None)", "        if not isinstance(state, dict) or 'commands' not in state: state = fresh()", f"        if event.get('kind') != {q(_wd_in)}: return state, []", "        wb = getattr(body, 'workbench', None)", "        if wb is None: return state, []", "        p = event.get('payload') or {}; action = str(p.get('action') or ''); data = p.get('payload') if isinstance(p.get('payload'), dict) else {}", "        from v2.resources.workbench_ops import designer_event_action", "        result = designer_event_action(wb, action, data)", "        state = {'commands': int(state.get('commands', 0)) + 1, 'last_action': action, 'last_render': result}", f"        return state, [{{'stream': __OUT__, 'kind': {q(_wd_out)}, 'payload': result}}]", "    return fn"]
    elif handler == "h14":
        _wr_in = str(b.get("input_kind") or _first_sub_kind(body) or "").strip()
        (_wr_out,) = _need_spec(b, "output_kind", body=body, kind=kind)
        if not _wr_in:
            raise ValueError(f"{kind} 缺少 input_kind/subscribe.filter.kind 配置")
        lines += ["def build(params=None):", "    _p = dict(params or {})", "    def fresh(): return {'queries': 0, 'last_result': {}}", "    def fn(body, event, engine):", "        state = getattr(body, 'state', None)", "        if not isinstance(state, dict) or 'queries' not in state: state = fresh()", f"        if event.get('kind') != {q(_wr_in)}: return state, []", "        wb = getattr(body, 'workbench', None)", "        if wb is None: return state, []", "        query = str((event.get('payload') or {}).get('query') or 'snapshot')", "        from v2.resources.workbench_ops import registry_event_query", "        result = registry_event_query(wb, query)", "        state = {'queries': int(state.get('queries', 0)) + 1, 'last_result': result}", f"        return state, [{{'stream': __OUT__, 'kind': {q(_wr_out)}, 'payload': result}}]", "    return fn"]
    elif handler == "h15":
        (_ts_in, _ts_fac, _ts_fld, _ts_outk) = _need_spec(b, "input_kind", "factor_kind", "factor_field", "output_kind", body=body, kind=kind)
        _tpl = r"""def build(params=None):
    _p = dict(params or {})
    def fresh():
        return {"last_price": None, "last_ma": None, "symbol": "", "seq": -1, "side": 0, "last_side": 0, "emitted": 0, "crossings": 0, "last_signal": 0.0}
    def fn(body, event, engine):
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "emitted" not in state:
            state = fresh()
        kind = event.get("kind")
        payload = event.get("payload") or {}
        if kind == __TS_IN__:
            try:
                price = float(payload.get("price", 0.0))
            except Exception:
                return state, []
            state["last_price"] = price
            if payload.get("symbol") is not None:
                state["symbol"] = str(payload.get("symbol"))
            try:
                state["seq"] = int(payload.get("seq", state.get("seq", -1)))
            except Exception:
                state["seq"] = int(state.get("seq", -1) or -1)
            ma = state.get("last_ma")
            if ma is None or price <= 0 or float(ma) <= 0:
                return state, []
            ma = float(ma)
            side = 1 if price > ma else (-1 if price < ma else 0)
            if side == 0:
                return state, []
            if side == int(state.get("last_side") or 0):
                return state, []
            emitted = int(state.get("emitted") or 0)
            strength = round((price - ma) / ma, 6)
            state["side"] = side
            state["last_side"] = side
            state["emitted"] = emitted + 1
            state["crossings"] = int(state.get("crossings") or 0) + 1
            state["last_signal"] = strength
            return state, [{"stream": __OUT__, "kind": __TS_OUTK__, "payload": {
                "signal_id": "sig-" + str(emitted), "symbol": state.get("symbol") or "",
                "seq": int(state.get("seq") or 0), "side": "buy" if side > 0 else "sell",
                "target": side, "price": price, "ma": ma, "strength": strength, "ts": payload.get("ts", 0.0)}}]
        if kind == __TS_FAC__:
            try:
                state["last_ma"] = float(payload.get(__TS_FIELD__, 0.0))
            except Exception:
                return state, []
            if payload.get("symbol") is not None and not state.get("symbol"):
                state["symbol"] = str(payload.get("symbol"))
            return state, []
        return state, []
    return fn
"""
        lines += _tpl.splitlines()
        lines = [ln.replace("__TS_IN__", q(_ts_in)).replace("__TS_FAC__", q(_ts_fac)).replace("__TS_FIELD__", q(_ts_fld)).replace("__TS_OUTK__", q(_ts_outk)) for ln in lines]
    elif handler == "h16":
        (_rg_in, _rg_fb, _rg_outk) = _need_spec(b, "input_kind", "feedback_kind", "output_kind", body=body, kind=kind)
        _rg_vals = {
            "MAXPOS": params.get("max_position", defaults.get("max_position")),
            "EXPO": params.get("max_exposure_ratio", defaults.get("max_exposure_ratio")),
            "DD": params.get("max_drawdown_stop", defaults.get("max_drawdown_stop")),
            "SCALE": params.get("min_size_scale", defaults.get("min_size_scale")),
        }
        if any(v is None for v in _rg_vals.values()):
            raise ValueError(f"{kind} 缺少风控参数 max_position/max_exposure_ratio/max_drawdown_stop/min_size_scale")
        _tpl = r"""def build(params=None):
    _p = dict(params or {})
    max_position = max(1.0, float(_p.get("max_position", __RG_MAXPOS__)))
    max_exposure = max(0.0, float(_p.get("max_exposure_ratio", __RG_EXPO__)))
    max_dd = max(0.0, float(_p.get("max_drawdown_stop", __RG_DD__)))
    min_scale = max(0.0, min(1.0, float(_p.get("min_size_scale", __RG_SCALE__))))
    def fresh():
        return {"equity": 0.0, "position": 0.0, "pending": 0.0, "drawdown": 0.0, "total_return": 0.0, "win_rate": 0.0, "trades": 0, "fills": 0, "size_scale": 1.0, "halted": False, "orders": 0, "approved": 0, "rejected": 0, "last_order": "", "last_reason": ""}
    def fn(body, event, engine):
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "orders" not in state:
            state = fresh()
        kind = event.get("kind")
        payload = event.get("payload") or {}
        if kind == __RG_FB__:
            for key in ("equity", "position", "total_return", "win_rate"):
                if key in payload and payload.get(key) is not None:
                    try:
                        state[key] = float(payload.get(key))
                    except Exception:
                        pass
            dd_raw = payload.get("drawdown", payload.get("max_drawdown"))
            if dd_raw is not None:
                try:
                    state["drawdown"] = float(dd_raw)
                except Exception:
                    pass
            for key in ("trades", "fills"):
                if key in payload and payload.get(key) is not None:
                    try:
                        state[key] = int(payload.get(key))
                    except Exception:
                        pass
            state["pending"] = 0.0
            if int(state.get("trades") or 0) > 0:
                state["size_scale"] = round(max(min_scale, min(1.0, 0.5 + 0.5 * float(state.get("win_rate") or 0.0))), 6)
            dd = float(state.get("drawdown") or 0.0)
            if max_dd > 0 and dd >= max_dd:
                state["halted"] = True
            elif dd <= max_dd * 0.4:
                state["halted"] = False
            return state, []
        if kind != __RG_IN__:
            return state, []
        ord_seq = int(state.get("orders") or 0)
        try:
            price = float(payload.get("price", 0.0))
        except Exception:
            price = 0.0
        try:
            target_sign = int(payload.get("target", 1 if payload.get("side") == "buy" else -1))
        except Exception:
            target_sign = 0
        if target_sign not in (1, -1):
            target_sign = 0
        equity = float(state.get("equity") or 0.0)
        eff_pos = float(state.get("position") or 0.0) + float(state.get("pending") or 0.0)
        scale = float(state.get("size_scale") or 1.0)
        reason = ""
        delta = 0.0
        target_pos = 0.0
        if state.get("halted"):
            reason = "drawdown_stop"
        elif price <= 0:
            reason = "invalid_price"
        elif target_sign == 0:
            reason = "invalid_signal"
        else:
            target_pos = round(target_sign * max_position * scale, 6)
            delta = round(target_pos - eff_pos, 6)
            if abs(delta) < 1e-9:
                reason = "no_delta"
            elif abs(delta) > 2.0 * max_position:
                delta = (1.0 if delta > 0 else -1.0) * 2.0 * max_position
            if not reason and equity > 0 and max_exposure > 0:
                allowed = int((max_exposure * equity) // price) if price > 0 else 0
                if abs(delta) > allowed:
                    if allowed <= 0:
                        reason = "exposure_limit"
                    else:
                        delta = (1.0 if delta > 0 else -1.0) * float(allowed)
            if not reason and abs(delta) < 1e-9:
                reason = "no_delta"
        side = "buy" if delta >= 0 else "sell"
        order_id = "ord-" + str(ord_seq)
        state["orders"] = ord_seq + 1
        state["last_order"] = order_id
        if reason:
            state["rejected"] = int(state.get("rejected") or 0) + 1
            state["last_reason"] = reason
            status = "REJECTED"
            qty = 0.0
            signed = 0.0
        else:
            state["approved"] = int(state.get("approved") or 0) + 1
            state["last_reason"] = ""
            state["pending"] = round(float(state.get("pending") or 0.0) + delta, 6)
            status = "NEW"
            qty = round(abs(delta), 6)
            signed = delta
        return state, [{"stream": __OUT__, "kind": __RG_OUTK__, "payload": {
            "order_id": order_id, "signal_id": payload.get("signal_id"), "symbol": payload.get("symbol") or "",
            "side": side, "qty": qty, "signed_qty": signed, "price": price, "status": status, "reason": reason,
            "target_position": target_pos, "signal_seq": payload.get("seq"), "risk_seq": ord_seq}}]
    return fn
"""
        lines += _tpl.splitlines()
        lines = [ln.replace("__RG_IN__", q(_rg_in)).replace("__RG_FB__", q(_rg_fb)).replace("__RG_OUTK__", q(_rg_outk))
                  .replace("__RG_MAXPOS__", repr(_rg_vals["MAXPOS"])).replace("__RG_EXPO__", repr(_rg_vals["EXPO"]))
                  .replace("__RG_DD__", repr(_rg_vals["DD"])).replace("__RG_SCALE__", repr(_rg_vals["SCALE"])) for ln in lines]
    elif handler == "h17":
        (_ob_in, _ob_bar, _ob_outk) = _need_spec(b, "input_kind", "bar_kind", "output_kind", body=body, kind=kind)
        _ob_vals = {
            "CAP": params.get("liquidity_cap", defaults.get("liquidity_cap")),
            "SLIP": params.get("slippage_bps", defaults.get("slippage_bps")),
            "FEE": params.get("fee_rate", defaults.get("fee_rate")),
            "CANCEL": params.get("cancel_after", defaults.get("cancel_after")),
        }
        if any(v is None for v in _ob_vals.values()):
            raise ValueError(f"{kind} 缺少撮合参数 liquidity_cap/slippage_bps/fee_rate/cancel_after")
        _tpl = r"""def build(params=None):
    _p = dict(params or {})
    liq_cap = max(1.0, float(_p.get("liquidity_cap", __OB_CAP__)))
    slip_bps = max(0.0, float(_p.get("slippage_bps", __OB_SLIP__)))
    fee_rate = max(0.0, float(_p.get("fee_rate", __OB_FEE__)))
    cancel_after = max(1, int(_p.get("cancel_after", __OB_CANCEL__)))
    def fresh():
        return {"orders": {}, "active": [], "last_price": 0.0, "symbol": "", "next_fill": 0, "fills": 0, "partial_fills": 0, "canceled": 0, "rejected": 0, "filled_qty": 0.0, "canceled_qty": 0.0, "last_fill": None, "skipped": 0}
    def fn(body, event, engine):
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "active" not in state:
            state = fresh()
        kind = event.get("kind")
        payload = event.get("payload") or {}
        if kind == __OB_IN__:
            status = str(payload.get("status") or "NEW").upper()
            oid = str(payload.get("order_id") or ("ord-" + str(len(state.get("orders") or {}))))
            try:
                qty = abs(float(payload.get("qty", 0.0)))
                signed = float(payload.get("signed_qty", qty if payload.get("side") == "buy" else -qty))
            except Exception:
                state["skipped"] = int(state.get("skipped") or 0) + 1
                return state, []
            rec = {"order_id": oid, "signal_id": payload.get("signal_id"),
                   "symbol": str(payload.get("symbol") or state.get("symbol") or ""),
                   "side": str(payload.get("side") or ("buy" if signed >= 0 else "sell")),
                   "qty": round(qty, 6), "signed_qty": signed, "remaining": round(qty, 6), "filled": 0.0,
                   "avg_price": 0.0, "status": status, "reason": str(payload.get("reason") or ""),
                   "created_tick": 0, "age": 0, "fills": 0}
            orders = dict(state.get("orders") or {})
            active = list(state.get("active") or [])
            if status == "NEW":
                if qty <= 0:
                    rec["status"] = "REJECTED"
                    rec["reason"] = "zero_qty"
                    state["rejected"] = int(state.get("rejected") or 0) + 1
                else:
                    rec["status"] = "ACKED"
                    active.append(oid)
            elif status == "REJECTED":
                rec["status"] = "REJECTED"
                state["rejected"] = int(state.get("rejected") or 0) + 1
            else:
                state["skipped"] = int(state.get("skipped") or 0) + 1
            orders[oid] = rec
            state["orders"] = orders
            state["active"] = active
            return state, []
        if kind != __OB_BAR__:
            return state, []
        try:
            price = float(payload.get("price", state.get("last_price") or 0.0))
        except Exception:
            price = float(state.get("last_price") or 0.0)
        if price <= 0:
            return state, []
        state["last_price"] = price
        if payload.get("symbol") is not None:
            state["symbol"] = str(payload.get("symbol"))
        orders = dict(state.get("orders") or {})
        active = list(state.get("active") or [])
        remain_active = []
        outs = []
        slip = slip_bps / 10000.0
        for oid in active:
            rec = dict(orders.get(oid) or {})
            if not rec or rec.get("status") not in ("ACKED", "PARTIAL"):
                continue
            remaining = float(rec.get("remaining") or 0.0)
            fill_qty = min(remaining, liq_cap)
            if fill_qty <= 0:
                continue
            side = rec.get("side")
            exec_price = price * (1.0 + slip) if side == "buy" else price * (1.0 - slip)
            fill_value = round(fill_qty * exec_price, 6)
            fee = round(fill_value * fee_rate, 6)
            nfill = int(state.get("next_fill") or 0)
            new_remaining = round(remaining - fill_qty, 6)
            prev_filled = float(rec.get("filled") or 0.0)
            filled = round(prev_filled + fill_qty, 6)
            rec["avg_price"] = round((float(rec.get("avg_price") or 0.0) * prev_filled + exec_price * fill_qty) / filled, 6)
            rec["filled"] = filled
            rec["remaining"] = new_remaining
            rec["fills"] = int(rec.get("fills") or 0) + 1
            status = "FILLED" if new_remaining <= 1e-9 else "PARTIAL"
            rec["status"] = status
            signed_qty = fill_qty if side == "buy" else -fill_qty
            state["next_fill"] = nfill + 1
            state["fills"] = int(state.get("fills") or 0) + 1
            state["filled_qty"] = round(float(state.get("filled_qty") or 0.0) + fill_qty, 6)
            if status == "PARTIAL":
                state["partial_fills"] = int(state.get("partial_fills") or 0) + 1
                rec["age"] = int(rec.get("age") or 0) + 1
                if int(rec.get("age") or 0) >= cancel_after:
                    rec["status"] = "CANCELED"
                    rec["reason"] = "cancel_after_ticks"
                    state["canceled"] = int(state.get("canceled") or 0) + 1
                    state["canceled_qty"] = round(float(state.get("canceled_qty") or 0.0) + new_remaining, 6)
                    rec["remaining"] = 0.0
                else:
                    remain_active.append(oid)
            fill = {"fill_id": "fill-" + str(nfill), "order_id": oid, "signal_id": rec.get("signal_id"),
                    "symbol": rec.get("symbol") or state.get("symbol") or "", "side": side,
                    "qty": round(fill_qty, 6), "signed_qty": round(signed_qty, 6),
                    "price": round(exec_price, 6), "fee": fee, "value": fill_value,
                    "seq": payload.get("seq", 0), "ts": payload.get("ts", 0.0), "status": status}
            state["last_fill"] = fill
            orders[oid] = rec
            outs.append({"stream": __OUT__, "kind": __OB_OUTK__, "payload": fill})
        state["orders"] = orders
        state["active"] = remain_active
        return state, outs
    return fn
"""
        lines += _tpl.splitlines()
        lines = [ln.replace("__OB_IN__", q(_ob_in)).replace("__OB_BAR__", q(_ob_bar)).replace("__OB_OUTK__", q(_ob_outk))
                  .replace("__OB_CAP__", repr(_ob_vals["CAP"])).replace("__OB_SLIP__", repr(_ob_vals["SLIP"]))
                  .replace("__OB_FEE__", repr(_ob_vals["FEE"])).replace("__OB_CANCEL__", repr(_ob_vals["CANCEL"])) for ln in lines]
    elif handler == "h18":
        (_pa_in, _pa_bar, _pa_outk) = _need_spec(b, "input_kind", "bar_kind", "output_kind", body=body, kind=kind)
        _pa_cash = params.get("initial_cash", defaults.get("initial_cash"))
        if _pa_cash is None:
            raise ValueError(f"{kind} 缺少初始资金参数 initial_cash")
        _tpl = r"""def build(params=None):
    _p = dict(params or {})
    initial_cash = float(_p.get("initial_cash", __PA_CASH__))
    def fresh():
        return {"cash": initial_cash, "position": 0.0, "avg_cost": 0.0, "realized_pnl": 0.0, "fees": 0.0, "fills": 0, "turnover": 0.0, "last_price": 0.0, "equity": initial_cash, "peak_equity": initial_cash, "max_drawdown": 0.0, "unrealized_pnl": 0.0, "wins": 0, "losses": 0, "win_rate": 0.0, "total_return": 0.0}
    def mark(state):
        price = float(state.get("last_price") or 0.0)
        pos = float(state.get("position") or 0.0)
        avg = float(state.get("avg_cost") or 0.0)
        cash = float(state.get("cash") or 0.0)
        eq = round(cash + pos * price, 6)
        peak = max(float(state.get("peak_equity") or initial_cash), eq)
        dd = round((peak - eq) / peak, 6) if peak > 0 else 0.0
        state["equity"] = eq
        state["peak_equity"] = round(peak, 6)
        state["max_drawdown"] = round(max(float(state.get("max_drawdown") or 0.0), dd), 6)
        state["unrealized_pnl"] = round((price - avg) * pos, 6) if abs(pos) > 1e-9 else 0.0
        state["total_return"] = round(eq / initial_cash - 1.0, 6) if initial_cash > 0 else 0.0
        wins = int(state.get("wins") or 0)
        losses = int(state.get("losses") or 0)
        state["win_rate"] = round(wins / (wins + losses), 6) if (wins + losses) > 0 else 0.0
    def emit(state, payload):
        return [{"stream": __OUT__, "kind": __PA_OUTK__, "payload": {
            "cash": state["cash"], "position": state["position"], "avg_cost": state["avg_cost"],
            "realized_pnl": state["realized_pnl"], "unrealized_pnl": state["unrealized_pnl"],
            "fees": state["fees"], "fills": state["fills"], "turnover": state["turnover"],
            "last_price": state["last_price"], "equity": state["equity"], "peak_equity": state["peak_equity"],
            "max_drawdown": state["max_drawdown"], "total_return": state["total_return"],
            "wins": state["wins"], "losses": state["losses"], "win_rate": state["win_rate"],
            "seq": payload.get("seq", 0), "ts": payload.get("ts", 0.0)}}]
    def fn(body, event, engine):
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "equity" not in state:
            state = fresh()
        kind = event.get("kind")
        payload = event.get("payload") or {}
        if kind == __PA_IN__:
            try:
                signed_qty = float(payload.get("signed_qty", 0.0))
                price = float(payload.get("price", 0.0))
                fee = float(payload.get("fee", 0.0) or 0.0)
            except Exception:
                return state, []
            if abs(signed_qty) < 1e-12 or price <= 0:
                return state, []
            prev_pos = float(state.get("position") or 0.0)
            avg = float(state.get("avg_cost") or 0.0)
            realized = 0.0
            if abs(prev_pos) < 1e-12 or (prev_pos > 0) == (signed_qty > 0):
                new_pos = prev_pos + signed_qty
                avg = (abs(prev_pos) * avg + abs(signed_qty) * price) / abs(new_pos) if abs(new_pos) > 1e-12 else 0.0
            else:
                close_qty = min(abs(signed_qty), abs(prev_pos))
                direction = 1.0 if prev_pos > 0 else -1.0
                realized = (price - avg) * close_qty * direction
                state["realized_pnl"] = round(float(state.get("realized_pnl") or 0.0) + realized, 6)
                if realized > 1e-12:
                    state["wins"] = int(state.get("wins") or 0) + 1
                elif realized < -1e-12:
                    state["losses"] = int(state.get("losses") or 0) + 1
                new_pos = prev_pos + signed_qty
                if abs(new_pos) < 1e-12:
                    new_pos = 0.0
                    avg = 0.0
                elif (new_pos > 0) != (prev_pos > 0):
                    avg = price
            state["position"] = round(new_pos, 6)
            state["avg_cost"] = round(avg, 6)
            state["cash"] = round(float(state.get("cash") or 0.0) - signed_qty * price - fee, 6)
            state["fees"] = round(float(state.get("fees") or 0.0) + fee, 6)
            state["fills"] = int(state.get("fills") or 0) + 1
            state["turnover"] = round(float(state.get("turnover") or 0.0) + abs(signed_qty) * price, 6)
            if float(state.get("last_price") or 0.0) <= 0:
                state["last_price"] = price
            mark(state)
            return state, emit(state, payload)
        if kind == __PA_BAR__:
            try:
                price = float(payload.get("price", 0.0))
            except Exception:
                return state, []
            if price > 0:
                state["last_price"] = price
            mark(state)
            return state, emit(state, payload)
        return state, []
    return fn
"""
        lines += _tpl.splitlines()
        lines = [ln.replace("__PA_IN__", q(_pa_in)).replace("__PA_BAR__", q(_pa_bar)).replace("__PA_OUTK__", q(_pa_outk))
                  .replace("__PA_CASH__", repr(_pa_cash)) for ln in lines]
    elif handler == "h19":
        (_pm_in, _pm_outk) = _need_spec(b, "input_kind", "output_kind", body=body, kind=kind)
        _tpl = r"""def build(params=None):
    _p = dict(params or {})
    def fresh():
        return {"perf_id": 0, "snapshots": 0, "equity": 0.0, "position": 0.0, "max_drawdown": 0.0, "total_return": 0.0, "win_rate": 0.0, "trades": 0, "wins": 0, "losses": 0, "realized_pnl": 0.0, "fees": 0.0, "fills": 0, "turnover": 0.0, "last_perf": {}}
    def fn(body, event, engine):
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "perf_id" not in state:
            state = fresh()
        if event.get("kind") != __PM_IN__:
            return state, []
        payload = event.get("payload") or {}
        def _f(key, default=0.0):
            try:
                return float(payload.get(key) if payload.get(key) is not None else default)
            except Exception:
                return float(default)
        def _i(key, default=0):
            try:
                return int(payload.get(key) if payload.get(key) is not None else default)
            except Exception:
                return int(default)
        pid = int(state.get("perf_id") or 0)
        wins = _i("wins", 0)
        losses = _i("losses", 0)
        state["perf_id"] = pid + 1
        state["snapshots"] = int(state.get("snapshots") or 0) + 1
        state["equity"] = round(_f("equity", 0.0), 6)
        state["position"] = round(_f("position", 0.0), 6)
        state["max_drawdown"] = round(_f("max_drawdown", 0.0), 6)
        state["total_return"] = round(_f("total_return", 0.0), 6)
        state["win_rate"] = round(_f("win_rate", 0.0), 6)
        state["wins"] = wins
        state["losses"] = losses
        state["trades"] = wins + losses
        state["realized_pnl"] = round(_f("realized_pnl", 0.0), 6)
        state["fees"] = round(_f("fees", 0.0), 6)
        state["fills"] = _i("fills", 0)
        state["turnover"] = round(_f("turnover", 0.0), 6)
        perf = {"perf_id": pid, "equity": state["equity"], "position": state["position"],
                "max_drawdown": state["max_drawdown"], "total_return": state["total_return"],
                "win_rate": state["win_rate"], "trades": state["trades"], "wins": wins, "losses": losses,
                "realized_pnl": state["realized_pnl"], "fees": state["fees"], "fills": state["fills"],
                "turnover": state["turnover"], "seq": payload.get("seq", 0), "ts": payload.get("ts", 0.0)}
        state["last_perf"] = perf
        return state, [{"stream": __OUT__, "kind": __PM_OUTK__, "payload": perf}]
    return fn
"""
        lines += _tpl.splitlines()
        lines = [ln.replace("__PM_IN__", q(_pm_in)).replace("__PM_OUTK__", q(_pm_outk)) for ln in lines]
    elif handler == "h20":
        (_ed_in, _ed_timer, _ed_outk) = _need_spec(b, "input_kind", "timer_kind", "output_kind", body=body, kind=kind)
        _ed_delay = params.get("delay", defaults.get("delay"))
        _ed_cap = params.get("capacity", defaults.get("capacity"))
        if _ed_delay is None or _ed_cap is None:
            raise ValueError(f"{kind} 缺少延迟参数 delay/capacity")
        _tpl = r"""def build(params=None):
    _p = dict(params or {})
    lag = max(1, int(_p.get("delay", __ED_DELAY__)))
    cap = max(1, int(_p.get("capacity", __ED_CAP__)))
    def fresh():
        return {"tick": 0, "queue": [], "enqueued": 0, "dequeued": 0, "overflow": 0, "skipped": 0, "released": 0, "last_feedback": {}}
    def fn(body, event, engine):
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "queue" not in state:
            state = fresh()
        kind = event.get("kind")
        payload = event.get("payload") or {}
        if kind == __ED_IN__:
            q = list(state.get("queue") or [])
            if len(q) >= cap:
                state["overflow"] = int(state.get("overflow") or 0) + 1
                return state, []
            tick = int(state.get("tick") or 0)
            q.append({"due": tick + lag, "queued_tick": tick, "payload": dict(payload)})
            state["queue"] = q
            state["enqueued"] = int(state.get("enqueued") or 0) + 1
            return state, []
        if kind != __ED_TIMER__:
            return state, []
        if str(payload.get("body_id") or "") != str(getattr(body, "id", "")):
            state["skipped"] = int(state.get("skipped") or 0) + 1
            return state, []
        tick = int(state.get("tick") or 0) + 1
        state["tick"] = tick
        q = list(state.get("queue") or [])
        due = [it for it in q if int((it or {}).get("due", 0)) <= tick]
        if not due:
            return state, []
        state["queue"] = [it for it in q if int((it or {}).get("due", 0)) > tick]
        outs = []
        for it in due:
            p = dict((it or {}).get("payload") or {})
            p["released_tick"] = tick
            p["queued_tick"] = int((it or {}).get("queued_tick") or 0)
            p["delay_ticks"] = lag
            state["dequeued"] = int(state.get("dequeued") or 0) + 1
            state["released"] = int(state.get("released") or 0) + 1
            state["last_feedback"] = p
            outs.append({"stream": __OUT__, "kind": __ED_OUTK__, "payload": p})
        return state, outs
    return fn
"""
        lines += _tpl.splitlines()
        lines = [ln.replace("__ED_IN__", q(_ed_in)).replace("__ED_TIMER__", q(_ed_timer)).replace("__ED_OUTK__", q(_ed_outk))
                  .replace("__ED_DELAY__", repr(_ed_delay)).replace("__ED_CAP__", repr(_ed_cap)) for ln in lines]
    elif fn_ref in ("meta.generator", "terminal.display"):
        lines += [f"FN_REF = {q(fn_ref)}", "RESIDENT_KERNEL = True", "", "def build(params=None):", "    def fn(body, event, engine):", "        raise RuntimeError('常驻内核由运行期绑定，不经生成业务算子执行')", "    return fn"]
    else:
        # 无 behavior 声明的测试探针/非业务体：生成不可执行占位，绝不回落手写业务注册表
        lines += [f"FN_REF = {q(fn_ref)}", "", "def build(params=None):", "    def fn(body, event, engine):", f"        raise RuntimeError('未声明 behavior，禁止回落手写业务注册表: ' + {q(fn_ref)})", "    return fn"]
    out_lit = q(_out())
    lines = [line.replace("__OUT__", out_lit) for line in lines]
    code_body = "\n".join(lines) + "\n"
    h = sha_fn(code_body.encode("utf-8"))
    return code_body + f"# hash: sha256:{h}\n", h
