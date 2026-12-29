(function () {
  const $ = (id) => document.getElementById(id);
  const overlay = $('wb-overlay'); if (!overlay) return;
  const side = $('wb-side'), bodyEdit = $('wb-body-json'), streamEdit = $('wb-stream-json'), out = $('wb-out');
  let state = null, designer = null; const undoStack = [], redoStack = [];
  let lastTest = null, lastValidate = null, lastArtifact = null, refreshSeq = 0, refreshTimer = null, sideSig = '';
  const toast = (msg, ok) => {
    const el = $('ui-toast'); if (!el) return;
    const text = typeof msg === 'string' ? msg : JSON.stringify(msg);
    el.textContent = text.length > 420 ? text.slice(0, 417) + '…' : text;
    el.dataset.ok = ok === false ? '0' : ok === true ? '1' : '';
    el.classList.toggle('ok', ok === true); el.classList.toggle('bad', ok === false);
    el.classList.add('show'); clearTimeout(window.__uiToastTimer);
    window.__uiToastTimer = setTimeout(() => el.classList.remove('show'), 3600);
  };
  window.__uiToast = toast;
  const brief = (obj, ok) => {
    if (typeof obj === 'string') return obj;
    if (ok === false) {
      const p = (obj && obj.problems && obj.problems[0]) || null;
      return '失败' + (p ? ` · ${p.rule || ''}${p.where ? ' @' + p.where : ''}${p.detail ? ' ' + p.detail : ''}` : '') + ' · ' + JSON.stringify(obj).slice(0, 180);
    }
    return (ok === true ? '成功 · ' : '') + JSON.stringify(obj).slice(0, 180);
  };
  const print = (obj, ok) => {
    const text = typeof obj === 'string' ? obj : JSON.stringify(obj, null, 2);
    out.innerHTML = `<div class="${ok === false ? 'bad' : ok ? 'ok' : ''}">${text.replace(/&/g, '&amp;').replace(/</g, '&lt;')}</div>`;
    toast(brief(obj, ok), ok);
  };
  async function api(path, data) {
    try {
      const res = await fetch(path, data === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
      const txt = await res.text();
      try { return JSON.parse(txt); } catch (e) { console.error('bad json ' + path + ' ' + res.status + ' ' + txt.slice(0, 160)); return { ok: false, detail: 'bad json ' + res.status + ': ' + txt.slice(0, 120) }; }
    } catch (e) { console.error('fetch failed ' + path + ': ' + e); return { ok: false, detail: 'fetch failed: ' + e }; }
  }
  function status(extra) { const s = $('status-bar'); if (s) s.textContent = extra || `体:${state ? state.bodies.length : 0} | 校验:${lastValidate ? (lastValidate.ok ? '通过' : '失败') : '待机'} | 测试:${lastTest ? (lastTest.ok ? '通过' : '失败') : '待机'} | 生成哈希:${lastArtifact && lastArtifact.hash ? lastArtifact.hash.slice(0, 12) : '-'} | 发布:${designer && designer.lifecycle && $('f-id').value ? (designer.lifecycle[$('f-id').value] || 'Draft') : 'Draft'}`; }
  function fillForm(body, stream) {
    window.__wbActiveId = (body && body.id) || null;
    bodyEdit.value = body ? JSON.stringify(body, null, 2) : '';
    streamEdit.value = stream ? JSON.stringify(stream, null, 2) : '';
    const b = body || {}, beh = b.behavior || {};
    $('f-id').value = b.id || ''; $('f-fn').value = b.fn || ''; $('f-role').value = b.role || ''; if ($('f-expr')) $('f-expr').value = (b.params || {}).expression || '';
    $('f-window').value = (b.params && b.params.window) || beh.window || 14;
    $('f-ind').value = beh.indicator || 'rsi';
    $('f-out').value = beh.output_stream || ((b.produce || [])[0] || {}).stream || '';
    $('f-outf').value = beh.output_field || 'value';
    $('f-state-schema').value = (b.state || {}).schema || '';
    $('f-state-version').value = (b.state || {}).version || '1.0.0';
    $('f-state-fields').value = ((b.state || {}).fields || []).join(',');
    $('f-subscribe').value = (b.subscribe || []).map(x => x.stream || x).join(',');
    $('f-produce').value = (b.produce || []).map(x => x.stream || x).join(',');
    $('f-timer').value = (b.timer || []).map(x => `${x.interval || ''},${x.kind || ''},${x.end_time || 'inf'}`).join(';');
    $('f-children').value = (b.children || []).map(x => x.id || x).join(',');
    document.querySelectorAll('#wb-form input[data-mod]').forEach(cb => { cb.checked = !b.modules || b.modules[cb.dataset.mod] !== false; });
    document.querySelectorAll('.wb-live-invalid').forEach((el) => el.classList.remove('wb-live-invalid'));
    const lvReset = $('wb-live-status'); if (lvReset) { lvReset.textContent = '实时校验：编辑字段后自动校验并标红'; lvReset.dataset.ok = ''; lvReset.classList.remove('ok', 'bad'); }
    window.dispatchEvent(new CustomEvent('wb:active', { detail: { id: window.__wbActiveId } }));
  }
  function syncFromFields() {
    let b, s = null;
    try { b = JSON.parse(bodyEdit.value || '{}'); } catch (e) { print('JSON 无法解析: ' + e.message, false); return; }
    try { s = streamEdit.value.trim() ? JSON.parse(streamEdit.value) : null; } catch (e) { print('stream JSON 无法解析: ' + e.message, false); return; }
    const id = $('f-id').value.trim(), fn = $('f-fn').value.trim();
    const win = parseInt($('f-window').value || '14', 10), ind = $('f-ind').value;
    const outStream = $('f-out').value.trim(), outField = $('f-outf').value.trim();
    b.id = id; b.fn = fn; b.params = Object.assign({}, b.params || {}, { window: win }); const exprVal = ($('f-expr') && $('f-expr').value || '').trim(); if (exprVal) b.params.expression = exprVal;
    const sf = $('f-state-fields').value.split(',').map(x => x.trim()).filter(Boolean);
    b.state = Object.assign({}, b.state || {}, { schema: $('f-state-schema').value.trim() || ('factor.' + id.replace(/\./g, '_')), version: $('f-state-version').value.trim() || '1.0.0', fields: sf.length ? sf : ['window', 'last', 'count'] });
    b.modules = {}; document.querySelectorAll('#wb-form input[data-mod]').forEach(cb => { b.modules[cb.dataset.mod] = cb.checked; });
    const sub = $('f-subscribe').value.split(',').map(x => x.trim()).filter(Boolean);
    b.subscribe = sub.map(x => ({ stream: x, filter: null, backpressure: 'block' }));
    const pro = $('f-produce').value.split(',').map(x => x.trim()).filter(Boolean);
    b.produce = pro.map(x => ({ stream: x, payload: 'snapshot' }));
    // 清空字段必须真实清空配置（R100 实测发现旧值残留会让性质/校验仍按旧 timer 计算）
    const tim = $('f-timer').value.trim();
    b.timer = tim ? tim.split(';').map(x => { const a = x.split(','); return { interval: parseFloat(a[0] || '1'), kind: a[1] || 'tick', end_time: a[2] || 'inf' }; }) : [];
    const kids = $('f-children').value.split(',').map(x => x.trim()).filter(Boolean);
    b.children = kids.map(x => ({ id: x }));
    if (outStream) {
      b.behavior = Object.assign({ kind: 'rolling_indicator', trigger_kind: 'BarEvent', input_field: 'price', output_kind: 'FactorEvent' }, b.behavior || {}, { indicator: ind, window: win, output_stream: outStream, output_field: outField });
      if (!(b.produce || []).some(x => x.stream === outStream)) b.produce = (b.produce || []).concat([{ stream: outStream, payload: 'snapshot' }]);
    }
    const role = $('f-role').value.trim(); if (role) b.role = role; else delete b.role;
    // 设计纲要：ui 必填且覆盖所有已填功能字段；表单构建 JSON 时同步生成 ui（不再依赖后端静默补齐）
    const builtUi = { title: 'title', role: 'role', fn: 'fn' };
    if (b.state && Object.keys(b.state).length) builtUi.state = { field: 'state' };
    if ((b.subscribe || []).length) builtUi.in_port = { field: 'subscribe' };
    if ((b.produce || []).length) builtUi.out_port = { field: 'produce' };
    if ((b.timer || []).length) builtUi.timer = { field: 'timer' };
    if ((b.children || []).length) builtUi.children = { field: 'children' };
    // 模块勾选必须真实生效：关闭 UI 时不生成 ui（后端 R7 结构强制将拒绝该配置，不能悄悄补齐）
    const uiBox = document.querySelector('#wb-form input[data-mod="ui"]');
    if (uiBox && !uiBox.checked) delete b.ui; else b.ui = builtUi;
    if (s) s.name = s.name || outStream;
    bodyEdit.value = JSON.stringify(b, null, 2); streamEdit.value = s ? JSON.stringify(s, null, 2) : '';
    return { body: b, streams: s && s.name ? [s] : [] };
  }
  function payload() {
    let b = null, s = null;
    try { b = JSON.parse(bodyEdit.value || '{}'); } catch (e) { print('body JSON 非法: ' + e.message, false); return null; }
    try { s = streamEdit.value.trim() ? JSON.parse(streamEdit.value) : null; } catch (e) { print('stream JSON 非法: ' + e.message, false); return null; }
    return { body: b, streams: s && s.name ? [s] : [] };
  }
  function renderSide() {
    if (!state) return;
    const sig = JSON.stringify([state.bodies.map(b => [b.id, b.fn || '', (b.behavior || {}).indicator || '']), state.pure_config_ready, (state.streams || []).map(s => s.name), Object.keys(state.templates || {})]);
    if (sig === sideSig && $('res-list')) { const cur = $('f-id') ? $('f-id').value : ''; side.querySelectorAll('.item').forEach(el => el.classList.toggle('active', el.dataset.id === cur)); return; }
    sideSig = sig;
    const rows = state.bodies.map(b => `<div class="item" data-id="${b.id}">${b.id}${b.behavior ? '<span class="tag">behavior</span>' : ''}<br><span style="color:#7f8ea8">${b.fn || ''}</span></div>`).join('');
    side.innerHTML = `<div style="color:${state.pure_config_ready ? '#2ecc71' : '#e74c3c'}">${state.pure_config_ready ? '可执行产物齐全' : '缺少可执行产物'} · ${state.bodies.length} 体 · ${state.artifacts.filter(a => a.executable).length} 个 .py</div>
      <div id="dw-res-anchor"></div>
      <h4>我的统一体（点击选中 / 拖入画布复制）</h4>
      <button id="wb-new">+ 新指标统一体（模板）</button><button id="wb-new-blank">+ 空白统一体</button>
      <div id="res-list">${rows}</div>`;
    const bindItems = () => side.querySelectorAll('.item').forEach(el => el.onclick = () => {
      side.querySelectorAll('.item').forEach(x => x.classList.remove('active')); el.classList.add('active');
      const b = state.bodies.find(x => x.id === el.dataset.id); if (!b) return;
      const st = (state.streams || []).find(s => ((b.produce || [])[0] || {}).stream === s.name) || null;
      fillForm(JSON.parse(JSON.stringify(b.raw)), st ? JSON.parse(JSON.stringify(st)) : null); status();
    });
    side.querySelectorAll('.item').forEach(el => {
      el.oncontextmenu = (e) => { e.preventDefault(); openRefactorMenu(el.dataset.id); };
      el.ondblclick = () => openRefactorMenu(el.dataset.id);
      el.draggable = true;
      el.ondragstart = (e) => { window._dragRefactorId = el.dataset.id; try { e.dataTransfer.setData('text/plain', el.dataset.id); } catch (_) {} };
    });
    const dropZone = $('refactor-drop');
    if (dropZone) { dropZone.ondragover = (e) => e.preventDefault(); dropZone.ondrop = (e) => { e.preventDefault(); const id = (e.dataTransfer && e.dataTransfer.getData('text/plain')) || window._dragRefactorId; if (id) openRefactorMenu(id); }; }
    bindItems();
    side.querySelectorAll('#res-tabs button').forEach(btn => btn.onclick = () => {
      const list = $('res-list'); const k = btn.dataset.res;
      if (k === 'streams') list.innerHTML = (state.streams || []).map(s => `<div class="res-row">${s.name}</div>`).join('');
      else if (k === 'templates') list.innerHTML = Object.keys(state.templates || {}).map(n => `<div class="res-row">${n}</div>`).join('');
      else { list.innerHTML = rows; bindItems(); }
    });
    side.querySelector('#wb-new').onclick = () => { const t = state.templates.rolling_indicator; const body = JSON.parse(JSON.stringify(t.body)), stream = JSON.parse(JSON.stringify(t.stream)); fillForm(body, stream); window.dispatchEvent(new CustomEvent('wb:draft', { detail: { body, stream } })); print('已载入纯配置模板', true); };
    side.querySelector('#wb-new-blank').onclick = () => {
      fillForm({
        id: 'blank.op', role: '自定义统一体', fn: 'sdk.user.op', params: { window: 3 },
        state: { schema: 'blank.op', version: '1.0.0', fields: ['window', 'last'] },
        subscribe: [{ stream: 'market.bars', filter: null, backpressure: 'block' }],
        produce: [{ stream: 'factor.blank', payload: 'snapshot' }],
        behavior: { kind: 'rolling_indicator', indicator: 'sma', window: 3, trigger_kind: 'BarEvent', input_field: 'price', output_stream: 'factor.blank', output_kind: 'FactorEvent', output_field: 'v' },
        ui: { title: 'title', role: 'role', fn: 'fn', state: { field: 'state' }, in_port: { field: 'subscribe' }, out_port: { field: 'produce' } }
      }, { name: 'factor.blank' });
      const draftBody = JSON.parse(bodyEdit.value || '{}');
      const draftStream = JSON.parse(streamEdit.value || '{"name":"factor.blank"}');
      window.dispatchEvent(new CustomEvent('wb:draft', { detail: { body: draftBody, stream: draftStream } }));
      print('空白统一体已载入（可任意改拓扑/槽位）', true);
    };
    if (!bodyEdit.value && state.templates && state.templates.rolling_indicator) { const t = state.templates.rolling_indicator; fillForm(JSON.parse(JSON.stringify(t.body)), JSON.parse(JSON.stringify(t.stream))); }
  }
  function refreshSoon(ms) {
    if (refreshTimer) clearTimeout(refreshTimer);
    refreshTimer = setTimeout(() => { refreshTimer = null; refresh().catch(() => {}); }, Math.max(30, ms || 250));
  }
  let lastEntot = null;
  window.__wbRefreshEntot = async function () {
    try {
      const dbg = await api('/api/debug/entot'); if (!dbg || !dbg.ok) return lastEntot;
      lastEntot = dbg;
      const E = dbg.E || {}, N = dbg.N || {}, O = dbg.O || {}, T = dbg.T || {}, U = dbg.U || {}, P = dbg.P || {}, F = dbg.F || {};
      const nEng = Object.keys(N.engine || {}).length;
      const summary = `E 事件=${(E.events||[]).length} frames=${E.frames||0} · N 引擎体=${nEng} · O 算子=${(O.op_trace||O.generated||[]).length} · T 定时器=${T.last_digest||'-'} · U 六槽=${Object.keys(U.slots||{}).length} · P 端口=${(P.ports||[]).length}/${(P.refs||[]).length} · F 函数=${(F.fn_trace||[]).length}`;
      const obsShort = `帧 ${E.frames||0} · 事件 ${(E.events||[]).length} · 引擎体 ${nEng} · 六槽 ${Object.keys(U.slots||{}).length} · 端口 ${(P.ports||[]).length} · 函数追踪 ${(F.fn_trace||[]).length} · 摘要 ${String(E.last_digest||'').slice(0,16)}`;
      const set = (id, txt) => { if ($(id)) $(id).textContent = txt; };
      set('entot-summary', summary); set('observe-data', obsShort);
      set('entot-E', 'E 事件：' + (E.events||[]).map(e => `${e.id||'-'} ${e.kind||'-'} ${e.subject||'-'} -> ${e.stream||'-'}/${e.consumer||'-'}`).join(' | '));
      set('entot-N', 'N 引擎：frames=' + (N.frames||0) + ' graph=' + (N.graph_version||'-') + ' timer=' + JSON.stringify(N.timer||null) + ' counters=' + JSON.stringify(N.engine||{}));
      set('entot-O', 'O 算子：' + (O.op_trace||[]).slice(-4).map(x => `${x.body||'-'}:${x.kind||'-'} ${x.elapsed_ms||0}ms`).join(' | ') + ' generated=' + (O.generated||[]).length);
      set('entot-T', 'T 定时器：heap=' + JSON.stringify(T.timer_samples||null) + ' digest=' + (T.last_digest||'-'));
      set('entot-U', 'U 六槽：' + Object.entries(U.slots||{}).map(([k,v]) => `${k}[${(v.slots||[]).join(',')||'-'}] ${v.snapshot_bytes||0}B vals=${JSON.stringify(v.slot_values||{})}`).join(' | '));
      set('entot-P', 'P 端口：' + (P.ports||[]).slice(0,4).map(x => `${x.name||'-'}:${x.family||'-'}/${x.direction||'-'}/${x.role||'-'}`).join(' | ') + ' errors=' + JSON.stringify((P.errors||[]).slice(-4)));
      set('entot-F', 'F 函数：' + (F.fn_trace||[]).slice(-4).map(x => `${x.body||'-'}<-${x.in_kind||'-'} ${x.elapsed_ms||0}ms out=${(x.out_kinds||[]).join(',')}`).join(' | '));
      try { window.__wbEntotPayload = dbg; } catch (e) {}
      try {
        const pan = await fetch('/api/debug/panels' + (O && O.op_trace && O.op_trace.length ? ('?body=' + encodeURIComponent(O.op_trace[O.op_trace.length - 1].body || '')) : '')).then(r => r.json());
        for (const p of (pan.panels || [])) {
          const el = $('entot-panel-' + p.id);
          if (el) el.textContent = JSON.stringify({title: p.title, collapsed: p.collapsed, fields: p.fields, data: p.data}).slice(0, 3000);
        }
        if ($('entot-details')) $('entot-details').dataset.updated = String(Date.now());
      } catch (e) {}
      if ($('entot-panel')) $('entot-panel').dataset.updated = String(Date.now());
      return dbg;
    } catch (e) { return lastEntot; }
  };
  async function refresh() {
    const my = ++refreshSeq;
    const [stRes, dsRes] = await Promise.all([api('/api/workbench/state'), api('/api/workbench/designer')]);
    if (my !== refreshSeq) return;
    state = stRes; designer = dsRes;
    await window.__wbRefreshEntot();
    if (state && state.ok) { renderSide(); status(); if (designer.ok) renderDesigner(); } else print(state, false);
    window.__wbState = state; window.__wbDesigner = designer;
    window.dispatchEvent(new CustomEvent('wb:state', { detail: { state, designer } }));
    if ($('api-ops') && !$('api-ops').dataset.loaded) { const cmds = await api('/api/workbench/commands'); if (cmds && cmds.ok) { $('api-ops').innerHTML = cmds.commands.map(c => `<span class="api-op" data-api="${c.api}" data-cmd-id="${c.id}" data-action="${c.action || ''}">${c.title} ${c.method} ${c.api}</span>`).join(' | '); $('api-ops').dataset.count = String(cmds.commands.length); $('api-ops').dataset.loaded = '1'; } }
  }
  function applyLayoutResult(r) { if (!designer) designer = {}; const lay = Object.assign({}, (designer && designer.layout) || {}, r || {}); designer.layout = lay; renderDesigner(); window.dispatchEvent(new CustomEvent('wb:layout', { detail: { layout: lay } })); }
  function renderDesigner() {
    $('next-trigger').textContent = JSON.stringify((designer.next_triggers || []).slice(0, 3));
    $('edge-list').textContent = JSON.stringify(((designer.topology.edges || []).concat((designer.layout && designer.layout.edges) || [])));
    const layers = (designer.layout && designer.layout.layers) || [];
    $('layer-list').innerHTML = layers.map(l => `<span class="layer-chip">${l.name}<button data-del-layer="${l.name}">✕</button></span>`).join('');
    $('layer-list').querySelectorAll('button').forEach(b => b.onclick = async () => { const r = await api('/api/workbench/layout', { action: 'delete_layer', name: b.dataset.delLayer }); applyLayoutResult(r); });
  }
  $('wb-refresh').onclick = refresh;
  $('wb-head-close').onclick = () => { overlay.style.display = 'none'; document.body.classList.remove('wb-open'); window.dispatchEvent(new CustomEvent('wb:closed')); toast('已返回协议画布（自由设计工作台已收起）', true); };
  $('wb-build').onclick = () => { undoStack.push(bodyEdit.value); redoStack.length = 0; const r = syncFromFields(); if (r) { localStorage.setItem('wb-autosave', bodyEdit.value); print({ ok: true, synced: r.body.id }, true); } };
  $('wb-undo').onclick = () => { if (!undoStack.length) { print({ ok: false, detail: '没有可撤销的操作：先编辑检查器并点「表单 → JSON」' }, false); return; } redoStack.push(bodyEdit.value); bodyEdit.value = undoStack.pop(); print({ ok: true, detail: '已撤销一步（检查器已回退到上一版 JSON）' }, true); };
  $('wb-redo').onclick = () => { if (!redoStack.length) { print({ ok: false, detail: '没有可重做的操作：先点一次「撤销」' }, false); return; } undoStack.push(bodyEdit.value); bodyEdit.value = redoStack.pop(); print({ ok: true, detail: '已重做一步（检查器已恢复到下一版 JSON）' }, true); };
  $('wb-refactor').onclick = async () => { const p = payload(); const op = $('f-ref-op').value, reason = $('f-ref-reason').value; const r = await api('/api/workbench/refactor', { id: p.body.id, op, reason }); print(r, r.ok); };
  $('wb-collab').onclick = async () => { const p = payload(); if (!p) return; const text = $('f-collab-text').value; const act = ($('collab-kind') && $('collab-kind').value) || 'add_comment'; const actor = ($('collab-actor') && $('collab-actor').value) || 'user'; const extra = act === 'set_lock' ? { locked: true, lock_mode: 'locked' } : {}; const r = await api('/api/workbench/collab', { action: act, payload: { body_id: p.body.id, text, actor, ...extra } }); print(r, r.ok); };
  $('wb-validate').onclick = async () => { const p = payload(); if (!p) return; const r = await api('/api/workbench/validate', p); lastValidate = r; print(r, r.ok); renderLiveValidation(r); status(); };
  // R99 H9：检查器编辑即校验（真实 POST /api/workbench/validate），字段级错误即时标红 + 卡片角标即时显示问题
  let liveValidateSeq = 0;
  let liveValidateTimer = null;
  function liveFieldElements(p) {
    const rule = String(p.rule || ''), where = String(p.where || '').toLowerCase(), detail = String(p.detail || '').toLowerCase();
    const all = where + ' ' + detail;
    const out = [];
    const addLabel = (el) => { const t = el ? (el.closest('label') || el) : null; if (t && !out.includes(t)) out.push(t); };
    if (rule === 'R7' || /(^|[^a-z])ui([^a-z]|$)/.test(all) || where.includes('ui')) {
      const cb = document.querySelector('#f-modules input[data-mod="ui"]');
      if (cb) addLabel(cb.closest('label') || cb); else addLabel($('f-out'));
    }
    if (/window/.test(all)) addLabel($('f-window'));
    if (/state|schema|字段|版本/.test(all)) addLabel($('f-state-schema'));
    if (/(^|[^a-z])fn([^a-z]|$)/.test(all)) addLabel($('f-fn'));
    if (/stream|流|subscribe|订阅|输入/.test(all)) { addLabel($('f-subscribe')); addLabel($('f-produce')); addLabel($('f-out')); addLabel($('stream-json') || $('wb-stream-json')); }
    if (/produce|产出|output/.test(all)) addLabel($('f-produce'));
    if (/timer|定时|周期/.test(all)) addLabel($('f-timer'));
    if (!out.length) addLabel($('f-id'));
    return out;
  }
  function renderLiveValidation(r) {
    document.querySelectorAll('.wb-live-invalid').forEach((el) => el.classList.remove('wb-live-invalid'));
    const probs = (r && r.problems) || [];
    probs.forEach((p) => liveFieldElements(p).forEach((el) => el.classList.add('wb-live-invalid')));
    const el = $('wb-live-status');
    if (el) {
      el.dataset.ok = (r && r.ok) ? '1' : '0';
      el.dataset.problems = String(probs.length);
      el.classList.toggle('ok', !!(r && r.ok));
      el.classList.toggle('bad', !(r && r.ok));
      el.textContent = (r && r.ok) ? '实时校验：通过（0 问题）' : ('实时校验：' + probs.length + ' 项问题 · ' + probs.map((p) => (p.rule || '') + ' ' + (p.where || '') + '：' + (p.detail || '')).join('；').slice(0, 280));
    }
    window.dispatchEvent(new CustomEvent('wb:live-validate', { detail: { id: (r && r.body && r.body.id) || ($('f-id') && $('f-id').value) || '', ok: !!(r && r.ok), problems: probs, properties: (r && r.properties) || null, chemistry: (r && r.chemistry) || null } }));
  }
  async function runLiveValidation() {
    const p = payload(); if (!p) return;
    const my = ++liveValidateSeq;
    const el = $('wb-live-status'); if (el) { el.textContent = '实时校验中…'; el.dataset.ok = ''; el.classList.remove('ok', 'bad'); }
    const r = await api('/api/workbench/validate', p);
    if (my !== liveValidateSeq) return;
    lastValidate = r; renderLiveValidation(r); status();
  }
  const liveForm = $('wb-form');
  if (liveForm) {
    const onLiveEdit = (ev) => {
      if (window.__wbLiveMute) return;
      const t = ev.target;
      if (!t || !t.matches || !t.matches('input, select')) return;
      if (!window.__wbActiveId || !$('f-id') || !$('f-id').value.trim()) return;
      clearTimeout(liveValidateTimer);
      const el = $('wb-live-status'); if (el) { el.textContent = '实时校验中…'; el.dataset.ok = ''; el.classList.remove('ok', 'bad'); }
      liveValidateTimer = setTimeout(() => { const built = syncFromFields(); if (!built) return; runLiveValidation(); }, 260);
    };
    liveForm.addEventListener('input', onLiveEdit);
    liveForm.addEventListener('change', onLiveEdit);
  }
  function problemFieldKey(p) {
    const rule = String((p && p.rule) || ''), all = (String((p && p.where) || '') + ' ' + String((p && p.detail) || '')).toLowerCase();
    if (rule === 'R7' || /(^|[^a-z])ui([^a-z]|$)/.test(all) || all.includes('ui')) return 'ui';
    if (/window/.test(all)) return 'window';
    if (/state|schema|字段|版本/.test(all)) return 'state';
    if (/(^|[^a-z])fn([^a-z]|$)/.test(all)) return 'fn';
    if (/timer|定时|周期/.test(all)) return 'timer';
    if (/stream|流|subscribe|订阅|produce|产出/.test(all)) return 'stream';
    return 'id';
  }
  function suggestionForProblem(p) {
    const rule = String((p && p.rule) || ''), key = problemFieldKey(p), detail = String((p && p.detail) || '');
    if (key === 'ui') return '在「模块」区勾选 UI（无 ui 不生成）；或删除不适用于该行为的 UI 声明后再校验';
    if (key === 'window') return '把「窗口(window)」改为 >=2 的整数（如 20），与 behavior.window/params.window 保持一致';
    if (key === 'stream') return '确认输入/输出流契约已声明；缺失流可点击「一键修复（补流声明）」生成候选并重新校验';
    if (key === 'fn') return '检查函数名 fn 是否与行为/模板匹配（如 sdk.factor.rsi14），修正后重新校验';
    if (key === 'state') return '检查状态 schema/版本/字段声明，确保字段名与行为产出字段一致';
    if (key === 'timer') return '检查定时器周期/订阅（engine.to_bus / TimerEvent），确保定时器有触发条件';
    if (rule === 'WB' || /payload/.test(String((p && p.where) || ''))) return '修正检查器字段后等待实时校验自动通过，或点击「1 校验」复验';
    return '按规则提示修正对应字段后重新校验；不会自动绕过发布门禁';
  }
  function renderIssueRows(el, id, probs) {
    if (!el) return;
    const bid = id || window.__wbActiveId || '';
    el.innerHTML = '<div class="issue-head">问题列表 · 双击问题行定位到对应检查器字段/画布卡片</div>' + (probs || []).map((p, i) => {
      const key = problemFieldKey(p);
      return `<div class="issue-row" data-idx="${i}" data-field-key="${key}" data-rule="${esc(p.rule || '')}" data-where="${esc(p.where || '')}" title="双击定位到对应字段/画布卡片">`
        + `<div class="issue-line"><span class="issue-idx">${i + 1}</span><span class="issue-rule">${esc(p.rule || '?')}</span> <span class="issue-where">${esc(p.where || '')}</span> · ${esc(p.detail || p.message || '')}</div>`
        + `<div class="issue-suggest">建议：${esc(suggestionForProblem(p))}</div></div>`;
    }).join('');
    el.querySelectorAll('.issue-row').forEach((row) => {
      row.ondblclick = (ev) => { ev.preventDefault(); row.classList.add('located'); locateIssue(bid, (probs || [])[Number(row.dataset.idx)] || {}); };
    });
  }
  function locateIssue(id, p) {
    const bid = id || window.__wbActiveId || '';
    window.dispatchEvent(new CustomEvent('wb:locate-issue', { detail: { id: bid, problem: p || {} } }));
  }
  window.__wbProblemFieldKey = problemFieldKey;
  window.__wbSuggestionForProblem = suggestionForProblem;
  window.__wbFocusIssue = (p) => {
    document.querySelectorAll('.wb-loc-focus').forEach((el) => el.classList.remove('wb-loc-focus'));
    const els = liveFieldElements(p || {});
    els.forEach((el) => { el.classList.add('wb-live-invalid', 'wb-loc-focus'); });
    if (els[0]) {
      els[0].scrollIntoView({ block: 'center', behavior: 'smooth' });
      const inp = els[0].querySelector('input,textarea,select');
      if (inp) inp.focus();
    }
    const st = $('wb-live-status');
    if (st) { st.textContent = '已定位问题字段：' + problemFieldKey(p || {}) + '（规则 ' + ((p && p.rule) || '?') + '）'; st.dataset.located = problemFieldKey(p || {}); }
    return els.length;
  };
  $('wb-test').onclick = async () => { const p = payload(); if (!p) return; const r = await api('/api/workbench/test', p); lastTest = r; print(r, r.ok); status(); };
  $('wb-save').onclick = async () => { const p = payload(); if (!p) return; const r = await api('/api/workbench/body', p); print(r, r.ok); if (r.ok) { lastArtifact = await api('/api/workbench/artifact', { id: r.id }); refreshSoon(180); } status(); };
  $('wb-apply').onclick = async () => { const p = payload(); if (!p) return; p.apply = true; const r = await api('/api/workbench/body', p); print(r, r.ok); if (r.ok) { lastArtifact = await api('/api/workbench/artifact', { id: r.id }); refreshSoon(450); } status(); };
  const humanApprovals = () => { const v = (($('f-approval') && $('f-approval').value) || '').trim(); if (!v) return []; return [v.startsWith('human:') ? v : ('human:' + v)]; };
  $('wb-publish').onclick = async () => { const p = payload(); if (!p) return; const r = await api('/api/workbench/publish', { id: p.body.id, reason: 'workbench publish', approvals: humanApprovals() }); print(r, r.ok); if (r.ok) refreshSoon(800); };
  $('wb-rollback').onclick = async () => { const p = payload(); if (!p) return; const r = await api('/api/workbench/rollback', { id: p.body.id, reason: 'workbench rollback', approvals: humanApprovals() }); print(r, r.ok); if (r.ok) refreshSoon(800); };
  $('wb-audit').onclick = async () => { const r = await api('/api/workbench/audit'); renderBottom('audit', r); print(r, r.ok); };
  $('wb-delete').onclick = async () => { const p = payload(); if (!p) return; const r = await api('/api/workbench/definitions', { action: 'deleteDefinition', payload: { id: p.body.id } }); print(r, r.ok); if (r.ok) refreshSoon(450); };
  $('wb-autofix').onclick = async () => {
    const p = payload(); if (!p) return;
    const r = await api('/api/workbench/autofix', p);
    if (r.ok) {
      bodyEdit.value = JSON.stringify(r.body, null, 2);
      const want = ((r.body || {}).produce || [])[0] && r.body.produce[0].stream;
      const st = (r.streams || []).find(x => x.name === want) || (r.streams || [])[0] || {};
      streamEdit.value = JSON.stringify(st, null, 2);
    }
    lastValidate = r; renderLiveValidation(r); status();
    print({ ok: r.ok, fixed_streams: r.fixed_streams, problems: r.problems, remaining_problems: r.remaining_problems || [], streams_count: (r.streams || []).length, candidate_only: true, requires_publish_gate: true }, r.ok);
    toast(r.ok ? ('已生成安全修复候选（补流: ' + ((r.fixed_streams || []).join(', ') || '无') + '）；候选未落盘、未绕过校验/测试/发布门禁') : ('一键修复未完全解决：' + ((r.problems || []).length) + ' 项问题仍待修正'), r.ok);
  };
  $('wb-preview').onclick = async () => { const p = payload(); if (!p) return; const r = await api('/api/workbench/artifact', { id: p.body.id }); lastArtifact = r; print(r, r.ok); renderBottom('artifacts', r); status(); };

  const genTarget = $('gen-target'); if (genTarget) genTarget.onchange = async () => { const r = await api('/api/workbench/targets'); if (r && r.ok) { const t = genTarget.value; const sel = t === 'all' ? r : { ok: true, selected: t, ...(r[t] || {}) }; print({ target_selection: t, multi_targets: r.targets, same_definition: r.same_definition, selected: sel, preview_hash_match: t === 'all' ? Object.fromEntries((r.targets || []).map(k => [k, r[k]?.preview?.hash_match])) : sel.preview?.hash_match, artifacts: t === 'all' ? Object.fromEntries((r.targets || []).map(k => [k, r[k]?.artifacts])) : sel.artifacts, readonly: true }, true); } else print(r, false); };  $('edge-add').onclick = async () => { const r = await api('/api/workbench/edge', { from: $('edge-from').value, to: $('edge-to').value, stream: $('edge-stream').value || undefined }); print(r, r.ok); if (r.ok) refreshSoon(120); };
  $('layer-add').onclick = async () => { const r = await api('/api/workbench/layout', { action: 'add_layer', name: $('layer-name').value || '层' }); print(r, r.ok); if (r.ok) applyLayoutResult(r); };
  $('observe-toggle').onchange = async () => { const on = $('observe-toggle').checked; $('observe-overlay').style.display = on ? 'block' : 'none'; await api('/api/workbench/layout', { observe_overlay: on }); };
  $('expr-run').onclick = async () => { const r = await api('/api/workbench/expr', { expression: $('expr-input').value }); $('expr-result').textContent = JSON.stringify(r); toast(r.ok ? ('表达式试算：' + ($('expr-input').value || '') + ' → ' + JSON.stringify(r.value !== undefined ? r.value : r)) : ('表达式试算失败：' + JSON.stringify(r).slice(0, 160)), r.ok === true); };
  $('dsl-export').onclick = async () => { const r = await api('/api/workbench/dsl'); if (r.ok) { $('dsl-text').value = r.yaml; toast('YAML 已导出到 DSL 文本框（' + String(r.yaml || '').split('\n').length + ' 行）', true); } else toast('YAML 导出失败：' + JSON.stringify(r).slice(0, 180), false); };
  $('dsl-import').onclick = async () => { const r = await api('/api/workbench/dsl', { action: 'import', payload: { yaml: $('dsl-text').value } }); print(r, r.ok); if (r.ok) refreshSoon(120); };
  $('batch-apply').onclick = async () => { let rows; try { rows = JSON.parse($('batch-text').value); } catch (e) { print('批量 JSON 非法', false); return; } const results = []; for (const row of rows) results.push(await api('/api/workbench/definitions', { action: 'updateDefinition', payload: row })); print({ ok: results.every(x => x.ok), results: results.map(x => ({ id: x.id, ok: x.ok })) }, results.every(x => x.ok)); await refresh(); };
  $('ai-propose').onclick = async () => {
    const r = await api('/api/workbench/ai_propose', { prompt: $('ai-prompt').value }); window._aiProposal = r;
    $('ai-proposal').textContent = r.ok ? r.proposal.body.id : JSON.stringify(r);
    const patch = r.ok ? (r.patch_preview || []).slice(0, 4).join(' ; ') : '';
    const tr = r.ok ? JSON.stringify({ ok: (r.test_result || {}).ok, outputs_count: (r.test_result || {}).outputs_count, same_engine: (r.test_result || {}).same_engine }) : '';
    $('ai-meta').textContent = r.ok ? ('理由: ' + (r.rationale ? r.rationale.why : '') + ' | 影响: ' + JSON.stringify(r.impact) + ' | 风险: ' + JSON.stringify(r.risk) + ' | patch: ' + patch + ' | 测试: ' + tr) : JSON.stringify(r);
    const hl = r.ok ? r.canvas_highlight : null; const hEl = $('ai-canvas-highlight');
    if (hl && hEl) { hEl.textContent = '画布高亮: ' + hl.body_id + ' → ' + (hl.streams || []).join(',') + ' (' + hl.action + ')'; hEl.classList.add('active'); hEl.dataset.body = hl.body_id; window.__aiHighlight = hl; if (window.ProtocolDesignView && window.ProtocolDesignView.highlightNode) window.ProtocolDesignView.highlightNode(hl.body_id); } else if (hEl) { hEl.textContent = ''; hEl.classList.remove('active'); window.__aiHighlight = null; }
    toast(r.ok ? ('AI 提案已生成：' + r.proposal.body.id + ' · patch ' + (r.patch_preview || []).length + ' 项 · 测试 ok=' + ((r.test_result || {}).ok === true)) : ('AI 建议失败：' + JSON.stringify(r).slice(0, 180)), r.ok === true);
  };
  if ($('ai-detail')) $('ai-detail').onclick = () => { const r = window._aiProposal; if (!r) { $('ai-meta').textContent = '暂无提案（先在输入框描述算子并点击「建议」）'; toast('暂无 AI 提案：请先点击「建议」生成', false); return; } $('ai-meta').textContent = JSON.stringify({rationale: r.rationale || (r.proposal || {}).rationale, impact: r.impact || (r.proposal || {}).impact, risk: r.risk || (r.proposal || {}).risk, patch_preview: r.patch_preview || (r.proposal || {}).patch_preview, canvas_highlight: r.canvas_highlight || (r.proposal || {}).canvas_highlight, validation: r.validation || (r.proposal || {}).validation, test_result: r.test_result || (r.proposal || {}).test_result, whitelist: r.whitelist || []}, null, 2); toast('AI 提案详情已展开（含 patch/校验/测试/风险）', true); };
  $('ai-adopt').onclick = async () => { const r = window._aiProposal || await api('/api/workbench/ai_propose', { prompt: $('ai-prompt').value || 'sma' }); if (!r.ok) return print(r, false); const res = await api('/api/workbench/definitions', { action: 'validateDefinition', payload: r.proposal }); if (!res.ok) return print(res, false); const saved = await api('/api/workbench/definitions', { action: 'createDefinition', payload: { body: r.proposal.body, streams: [r.proposal.stream] } }); print(saved, saved.ok); if (saved.ok) { toast('AI 提案已采纳并创建定义：' + (r.proposal.body.id || ''), true); refreshSoon(150); } };
  $('ai-reject').onclick = async () => { const r = window._aiProposal; if (!r) { toast('暂无 AI 提案可拒绝', false); return; } window._aiProposal = null; $('ai-proposal').textContent = '已拒绝'; const res = await api('/api/workbench/ai_decision', { decision: 'reject', proposal: r ? r.proposal : null, actor: 'user', reason: '界面拒绝' }); $('ai-meta').textContent = JSON.stringify({rejected: true, audited: res.ok, body_id: res.body_id || null, mutates_config: res.mutates_config}); print(res, res.ok); toast('AI 提案已拒绝' + (res.ok ? '并记入审计' : '（审计记录失败）'), res.ok === true); };

  // --- R29 UI completeness: module impact confirm, state wizard, stream draft, refactor menu, review/compile/views/audit filter ---
  const MODULE_IMPACT = {subscribe:'关闭订阅：不再接收上游事件流，相关校验/测试不可通过',produce:'关闭产出：不生成下游流与发布产物',timer:'关闭定时：next_trigger 定时触发停用',snapshot:'关闭快照：运行期快照/回放不包含本统一体',ui:'关闭 UI：本统一体的视图渲染停用'};
  function moduleDependents(m) {
    let b = {}; try { b = JSON.parse($('wb-body-json').value || '{}'); } catch (e) { return { upstream: [], downstream: [] }; }
    const bodies = (state && state.bodies) || [];
    const outs = (b.produce || []).map(x => x.stream || x).filter(Boolean);
    const subs = (b.subscribe || []).map(x => x.stream || x).filter(Boolean);
    const downstream = bodies.filter(x => x.id !== b.id && (x.subscribe || []).some(sv => outs.includes(sv.stream || sv))).map(x => x.id);
    const upstream = bodies.filter(x => x.id !== b.id && (x.produce || []).some(pv => subs.includes(pv.stream || pv))).map(x => x.id);
    return { upstream, downstream };
  }
  document.querySelectorAll('#wb-form input[data-mod]').forEach(cb => {
    cb.onchange = () => {
      const m = cb.dataset.mod, hint = $('module-hints'), depEl = $('downstream-hints');
      const dep = moduleDependents(m), list = m === 'subscribe' ? dep.upstream : dep.downstream;
      const depText = (m === 'subscribe' ? '上游依赖清单' : '下游依赖清单') + ' [' + list.join(', ') + ']';
      if (depEl) { depEl.textContent = depText; depEl.dataset.deps = list.join(','); }
      if (!cb.checked) {
        const ok = window.confirm('依赖/影响提示：' + MODULE_IMPACT[m] + '；' + depText + '。确认关闭？');
        if (!ok) { cb.checked = true; hint.textContent = '已取消关闭 ' + m + '（保持开启）；' + depText; hint.dataset.confirmed = ''; return; }
        hint.textContent = '影响提示已确认：' + MODULE_IMPACT[m] + '；' + depText; hint.dataset.confirmed = m;
      } else { hint.textContent = '模块 ' + m + ' 已开启（依赖满足）；' + depText; if (hint.dataset.confirmed === m) hint.dataset.confirmed = ''; }
    };
  });
  let stateWizardTypes = {};
  if ($('wz-add')) $('wz-add').onclick = () => {
    const name = ($('wz-field').value || '').trim(), typ = ($('wz-type') && $('wz-type').value) || 'float';
    if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(name)) { $('wz-preview').textContent = '字段名非法'; return; }
    const cur = ($('f-state-fields').value || '').split(',').map(x => x.trim()).filter(Boolean);
    if (!cur.includes(name)) cur.push(name);
    $('f-state-fields').value = cur.join(',');
    stateWizardTypes[name] = typ;
    $('wz-preview').textContent = JSON.stringify({ schema: $('f-state-schema').value, version: $('f-state-version').value, types: stateWizardTypes, fields: cur });
    toast('状态向导已添加字段 ' + name + '（' + typ + '）；当前字段: ' + cur.join(', '), true);
  };
  if ($('wb-stream-draft')) $('wb-stream-draft').onclick = () => {
    let b = {}; try { b = JSON.parse($('wb-body-json').value || '{}'); } catch (e) { print('JSON 无法解析', false); return; }
    const out = (b.produce && b.produce[0] && b.produce[0].stream) || $('f-out').value || ('factor.' + (b.id || 'draft'));
    const draft = { name: out, schema: 'Factor', payloadSemantics: 'snapshot', partitionKey: 'symbol', backpressure: 'block', capacity: 4096, draft: true };
    $('wb-stream-json').value = JSON.stringify(draft, null, 2);
    print({ ok: true, stream_contract_draft: draft }, true);
  };
  window._refactorTarget = null;
  function openRefactorMenu(id) { window._refactorTarget = id; const m = $('refactor-menu'); m.style.display = 'block'; m.dataset.target = id; $('refactor-status').textContent = '目标: ' + id; $('ref-reason-inline').focus(); }
  document.querySelectorAll('#refactor-menu [data-open-refactor]').forEach(btn => btn.onclick = () => { $('f-ref-op').value = btn.dataset.openRefactor; $('ref-reason-inline').focus(); $('refactor-status').textContent = '目标: ' + (window._refactorTarget || '') + ' | op=' + btn.dataset.openRefactor + ' | 请填写理由'; });
  if ($('ref-apply-inline')) $('ref-apply-inline').onclick = async () => {
    const id = window._refactorTarget || ($('f-id').value || ''), op = $('f-ref-op').value, reason = $('ref-reason-inline').value;
    const r = await api('/api/workbench/refactor', { id, op, reason });
    $('refactor-status').textContent = JSON.stringify({ ok: r.ok, rule: (r.problems && r.problems[0] && r.problems[0].rule) || null, op, reason_present: !!reason, problems: r.problems || [] });
    $('refactor-status').dataset.ok = r.ok ? '1' : '0';
    print(r, r.ok);
  };
  if ($('wb-compile')) $('wb-compile').onclick = async () => { const r = await api('/api/workbench/compile'); print(r, r.ok); renderBottom('compile', r); };
  if ($('wb-views')) $('wb-views').onclick = async () => { const r = await api('/api/workbench/views'); print(r, r.ok); renderBottom('views', r); };
  function lineDiff(a, b) {
    const A = String(a || '').split('\n'), B = String(b || '').split('\n'), out = [];
    for (let i = 0; i < Math.max(A.length, B.length); i++) { if (A[i] !== B[i]) out.push('L' + (i + 1) + ' - ' + (A[i] === undefined ? '' : A[i]) + '\n     + ' + (B[i] === undefined ? '' : B[i])); }
    return out.slice(0, 20);
  }
  async function renderReview() {
    const p = payload(); if (!p) return;
    const id = p.body.id, saved = state && (state.bodies || []).find(x => x.id === id);
    const dd = saved ? lineDiff(JSON.stringify(saved.raw, null, 2), JSON.stringify(p.body, null, 2)) : ['无已保存定义（新定义）'];
    const art = await api('/api/workbench/artifact', { id });
    lastArtifact = art;
    const key = 'wb-review-code-' + id; window._reviewCode = window._reviewCode || {};
    const prev = window._reviewCode[id] || localStorage.getItem(key) || '';
    let gd = [], artDetail = '';
    if (!art.ok) artDetail = String(art.detail || JSON.stringify(art));
    if (art.ok) { if (prev) gd = lineDiff(prev, art.code); else { gd = ['首次生成基准已缓存: ' + (art.hash || '').slice(0, 12)]; } window._reviewCode[id] = art.code; try { localStorage.setItem(key, art.code); } catch (e) {} }
    const au = await api('/api/workbench/audit');
    const rows = (au.timeline || []).slice(-10);
    const risks = rows.filter(r => JSON.stringify(r.data || {}).toLowerCase().includes('risk') || (r.data && r.data.risk)).map(r => ({ seq: r.seq, kind: r.kind, risk: (r.data || {}).risk || 'low' }));
    const score = !saved ? 'high(未保存新定义)' : (dd.length ? 'medium(定义有变更未应用)' : (lastValidate && !lastValidate.ok ? 'high(校验失败)' : 'low'));
    const el = $('bottom-content');
    el.innerHTML = `<div id="review-def-diff"><b>定义 diff</b> <span>${dd.length ? dd.length + ' 行差异' : '无差异'}</span><pre style="display:inline;white-space:pre-wrap">${dd.join('\n').replace(/</g,'&lt;')}</pre></div>` +
      `<div id="review-gen-diff"><b>生成 diff</b> <span>${gd.length ? gd.length + ' 行差异' : '无差异'}</span><pre style="display:inline;white-space:pre-wrap">${gd.join('\n').replace(/</g,'&lt;')}</pre></div>` +
      `<div id="review-risk"><b>风险标记</b> <span data-risk="${score}">${score}</span> <span>审计风险: ${JSON.stringify(risks.slice(-3))}</span></div>` +
      `<div id="review-tests"><b>测试结果</b> <span>${JSON.stringify(lastTest ? { ok: lastTest.ok, inputs: lastTest.inputs, outputs_count: lastTest.outputs_count, layers: lastTest.layers, detail: lastTest.detail || null } : { ok: null, detail: '尚未测试' })}</span></div>`;
    el.dataset.review = '1'; el.dataset.artOk = String(!!art.ok); el.dataset.artDetail = artDetail;
  }
  if ($('wb-review')) $('wb-review').onclick = renderReview;
  if ($('wb-review-action')) $('wb-review-action').onclick = async () => {
    const r = await api('/api/workbench/review_action', { id: $('f-id').value.trim(), action: $('review-action').value, actor: $('review-actor').value || 'reviewer', reason: $('review-reason').value, assignee: $('review-assignee').value });
    $('review-status').textContent = JSON.stringify({ ok: r.ok, status: r.status, gate_ready: r.gate_ready, problems: r.problems || [] });
    $('review-status').dataset.ok = r.ok ? '1' : '0'; print(r, r.ok);
  };
  if ($('wb-review-state')) $('wb-review-state').onclick = async () => {
    const r = await api('/api/workbench/review?id=' + encodeURIComponent($('f-id').value.trim()));
    $('review-status').textContent = JSON.stringify({ ok: r.ok, status: r.status, gate_ready: r.gate_ready, latest: r.latest || null });
    $('review-status').dataset.ok = r.ok ? '1' : '0'; print(r, r.ok);
  };
  if ($('audit-filter-btn')) $('audit-filter-btn').onclick = async () => {
    const q = ($('audit-filter-q').value || '').trim().toLowerCase(), r = await api('/api/workbench/audit');
    const rows = (r.timeline || []).filter(x => !q || JSON.stringify(x).toLowerCase().includes(q));
    const el = $('bottom-content'); el.textContent = JSON.stringify(rows); el.dataset.auditFilter = q; el.dataset.auditCount = String(rows.length);
  };
  if ($('audit-jump-btn')) $('audit-jump-btn').onclick = async () => {
    const seq = parseInt($('audit-jump-seq').value || '0', 10), r = await api('/api/workbench/audit');
    const row = (r.timeline || []).find(x => Number(x.seq) === seq);
    const el = $('bottom-content'); el.textContent = JSON.stringify(row || { error: '未找到审计序号 ' + seq }); el.dataset.jumpSeq = String(seq); el.dataset.jumpFound = row ? '1' : '0';
  };
  function renderModeCards(mode) {
    const p = payload(); const b = (p && p.body) || {};
    $('mode-view').innerHTML = `<div class="mode-card" data-syntax="unified-card" data-mode="${mode}"><div class="mc-head">${mode} · ${b.id || ''}</div><div class="mc-slot">fn ${b.fn || ''}</div><div class="mc-slot">state ${((b.state || {}).schema) || ''}</div><div class="mc-slot">streams ${(b.subscribe || []).map(x => x.stream || x).join(',')} → ${(b.produce || []).map(x => x.stream || x).join(',')}</div><div class="mc-slot">behavior ${((b.behavior || {}).kind) || 'config'}</div></div>`;
  }
  window.renderModeCards = renderModeCards;
  const cmdOverlay = $('cmd-overlay'), cmdInput = $('cmd-input'), cmdResults = $('cmd-results');
  $('cmd-palette-btn').onclick = () => { cmdOverlay.style.display = 'block'; cmdInput.focus(); };
  $('cmd-close').onclick = () => { cmdOverlay.style.display = 'none'; };
  let cmdSeq = 0;
  cmdInput.oninput = async () => { const q = cmdInput.value.trim(), my = ++cmdSeq; const sr = q ? await api('/api/workbench/search?q=' + encodeURIComponent(q)) : { results: [] }; const cr = await api('/api/workbench/commands'); if (my !== cmdSeq) return; const hits = ((sr && sr.results) || []).slice(0, 20); const cmds = ((cr && cr.commands) || []).filter(c => !q || JSON.stringify(c).toLowerCase().includes(q.toLowerCase())).slice(0, 16); cmdResults.innerHTML = hits.map(x => `<div class="cmd-hit" data-id="${x.id}" data-kind="${x.kind}">[${x.kind}] ${x.id}</div>`).join('') + cmds.map(c => `<div class="cmd-cmd" data-cmd="${c.id}" data-api="${c.api}">[命令] ${c.title} ${c.api}</div>`).join(''); cmdResults.querySelectorAll('.cmd-hit').forEach(el => el.onclick = () => { cmdOverlay.style.display = 'none'; const body = state && state.bodies.find(b => b.id === el.dataset.id); if (body) { fillForm(JSON.parse(JSON.stringify(body.raw)), null); print('已定位 ' + body.id, true); } else print({ located_kind: el.dataset.kind, id: el.dataset.id }, true); }); cmdResults.querySelectorAll('.cmd-cmd').forEach(el => el.onclick = async () => { cmdOverlay.style.display = 'none'; const map = {create:'#wb-new',validate:'#wb-validate',test:'#wb-test',apply:'#wb-apply',publish:'#wb-publish',rollback:'#wb-rollback',undo:'#wb-undo',redo:'#wb-redo',compile:'#wb-compile',views:'#wb-views',audit:'#wb-audit',collab:'#wb-collab',ai:'#ai-propose',refactor:'#wb-refactor'}; const sel = map[el.dataset.cmd]; if (sel && $(sel.slice(1))) { print({ command: el.dataset.cmd, api: el.dataset.api, dispatched: sel }, true); $(sel.slice(1)).click(); } else if (el.dataset.cmd === 'search') { print({ command: 'search', api: el.dataset.api, dispatched: 'search' }, true); } else { print({ command: el.dataset.cmd, api: el.dataset.api, dispatched: 'layout' }, true); } }); };
  const esc = (x) => String(x == null ? '' : x).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  function setModeBar(md) {
    overlay.dataset.mode = md;
    document.querySelectorAll('#mode-bar button[data-mode]').forEach(b => {
      const on = b.dataset.mode === md;
      b.classList.toggle('active', on); b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    document.body.classList.toggle('mode-observe', md === 'observe');
  }
  function renderStage(md, title, ok, body, meta) {
    const el = $('stage-result'); if (!el) return;
    if (!md || md === 'design') { el.hidden = true; el.innerHTML = ''; el.removeAttribute('data-mode'); el.removeAttribute('data-ok'); window.__wbLastStage = null; return; }
    el.hidden = false; el.dataset.mode = md; el.dataset.ok = ok === true ? '1' : ok === false ? '0' : '';
    const badge = ok === true ? '通过' : ok === false ? '未通过' : '已执行';
    el.innerHTML = `<div class="sr-head"><span>${esc(title)}</span><span class="sr-badge">${badge}</span></div><div class="sr-body">${esc(body || '')}</div>` + (meta ? `<div class="sr-meta">${esc(meta)}</div>` : '');
    window.__wbLastStage = { mode: md, ok: ok === true ? 'pass' : ok === false ? 'fail' : 'info', title, body: body || '', meta: meta || '' };
  }
  async function runStage(md) {
    if (md === 'design') {
      renderStage('design');
      const n = (window.__designDebug && window.__designDebug.nodes || []).length;
      toast('设计阶段 · 自由设计画布已就绪（' + n + ' 个统一体节点，可拖拽/连线/右键/检查器编辑）', true);
      return;
    }
    if (md === 'validate') {
      const p = payload(); if (!p) { renderStage(md, '校验阶段 · 阵法/色身/算子线', false, '当前检查器 JSON 无法解析，无法校验'); return; }
      const r = await api('/api/workbench/validate', p); lastValidate = r; renderBottom('issues');
      print({ ok: r.ok, stage: r.stage, rules: r.rules || [], problems: r.problems || [] }, r.ok);
      const probs = r.problems || [];
      const body = r.ok ? '校验通过：0 个问题' : probs.map(x => `${x.rule || '?'} ${x.where || ''} ${x.detail || x.message || ''}`.trim()).join('\n') || JSON.stringify(r).slice(0, 450);
      renderStage(md, '校验阶段 · 阵法/色身/算子线', r.ok === true, body, '规则命中: ' + ((r.rules || []).join(', ') || '无'));
      return;
    }
    if (md === 'generate') {
      const r = await api('/api/workbench/compile'); renderBottom('compile', r); print(r, r.ok === true);
      const rows = Object.keys(r || {}).filter(k => k !== 'ok').slice(0, 8).map(k => `${k}: ${Array.isArray(r[k]) ? ('[' + r[k].length + ' 项]') : JSON.stringify(r[k]).slice(0, 100)}`).join('\n');
      renderStage(md, '生成阶段 · 配置期编译预览（只读生成物）', r.ok === true, rows || JSON.stringify(r).slice(0, 450), '未修改引擎/业务代码；生成结果来自真实 /api/workbench/compile');
      return;
    }
    if (md === 'test') {
      const p = payload(); if (!p) { renderStage(md, '测试阶段 · 真实生活环境运行', false, '当前检查器 JSON 无法解析，无法测试'); return; }
      const r = await api('/api/workbench/test', p); lastTest = r; renderBottom('tests'); print(r, r.ok === true);
      const lines = [`ok=${r.ok === true}`, `inputs=${r.inputs === undefined ? '-' : r.inputs}`, `outputs_count=${r.outputs_count === undefined ? '-' : r.outputs_count}`];
      if (r.layers) lines.push('layers=' + JSON.stringify(r.layers).slice(0, 360));
      if (r.detail) lines.push('detail=' + String(r.detail).slice(0, 260));
      renderStage(md, '测试阶段 · 真实生活环境运行（合成 BarEvent）', r.ok === true, lines.join('\n'), '测试结果同步写入底栏「测试」页签');
      return;
    }
    if (md === 'review') {
      await renderReview();
      const revId = (payload() && payload().body && payload().body.id) || ($('f-id').value || '').trim();
      const rev = await api('/api/workbench/review?id=' + encodeURIComponent(revId));
      const lines = [`id=${revId || '-'}`, `status=${JSON.stringify(rev.status === undefined ? '-' : rev.status)}`, `gate_ready=${rev.gate_ready === true}`, 'latest=' + JSON.stringify(rev.latest || null).slice(0, 360)];
      renderStage(md, '审查阶段 · 同屏 diff / 风险 / 测试', rev.ok === true, lines.join('\n'), '定义 diff、生成 diff、风险标记与测试结果已写入底栏');
      toast('审查阶段：定义 diff / 风险 / 测试已刷新', rev.ok === true);
      return;
    }
    if (md === 'publish') {
      const revId = (payload() && payload().body && payload().body.id) || ($('f-id').value || '').trim();
      const rev = await api('/api/workbench/review?id=' + encodeURIComponent(revId));
      const ready = rev.gate_ready === true;
      const body = ready
        ? '发布门禁已就绪。填写人类审批人 human:姓名 后，点击右侧「5 审查 + 发布」执行发布；阶段切换本身不会代替人类审批。'
        : '发布门禁尚未就绪（只展示真实门禁，不自动发布）。\nstatus=' + JSON.stringify(rev.status === undefined ? '-' : rev.status) + '\nlatest=' + JSON.stringify(rev.latest || null).slice(0, 360);
      renderStage(md, '发布阶段 · 人类审批门禁', ready, body, '需先完成审查批准并填写人类审批人；禁止 Agent 自签');
      toast('发布阶段：门禁' + (ready ? '已就绪，等待人类审批人' : '尚未就绪'), ready);
      return;
    }
    if (md === 'observe') {
      const dbg = await window.__wbRefreshEntot();
      const obsShort = ($('observe-data') && $('observe-data').textContent) || (window.__wbRefreshObserve ? await window.__wbRefreshObserve() : '') || '观测数据已刷新';
      renderStage(md, '观测阶段 · 只读叠加（同一事件源）', true, obsShort + '\nE/N/O/T/U/P/F 实时只读；不修改设计模型', '数据来自同一引擎事件源；ENOT 面板可单独展开查看七类明细');
      toast('观测阶段：只读 ENOT 叠加已刷新', true);
      return;
    }
  }
  document.querySelectorAll('#mode-bar button[data-mode]').forEach(btn => btn.onclick = async () => {
    const md = btn.dataset.mode;
    const dv = $('design-overlay'); if (dv && getComputedStyle(dv).display !== 'none') dv.style.display = 'none';
    if (!document.body.classList.contains('wb-open') || overlay.style.display === 'none') {
      if (window.openWorkbench) await window.openWorkbench();
    }
    setModeBar(md);
    status('模式:' + btn.textContent + ' | 体:' + (state ? state.bodies.length : 0)); renderModeCards(md);
    window.dispatchEvent(new CustomEvent('wb:mode', { detail: { mode: md } }));
    await runStage(md);
  });
  window.__wbRunStage = runStage;
  window.__wbSetModeBar = setModeBar;

  const collapseSide = $('btn-collapse-side');
  if (collapseSide) collapseSide.onclick = () => {
    const dv = $('design-overlay'); const pvOpen = !!(dv && getComputedStyle(dv).display !== 'none');
    if (pvOpen) {
      const root = document.querySelector('#design-view .pdv-root'); if (!root) return;
      const on = root.classList.toggle('pdv-left-hidden');
      collapseSide.textContent = on ? '展开左栏' : '折叠左栏'; collapseSide.setAttribute('aria-pressed', on ? 'true' : 'false'); collapseSide.classList.toggle('tool-active', on);
      toast('协议设计界面 · 左栏（筛选/结界/规则/形态/外部端口）已' + (on ? '折叠' : '展开'), true);
      return;
    }
    const inWb = document.body.classList.contains('wb-open') && overlay.style.display !== 'none';
    if (inWb) {
      const on = overlay.classList.toggle('side-collapsed');
      collapseSide.textContent = on ? '展开左栏' : '折叠左栏'; collapseSide.setAttribute('aria-pressed', on ? 'true' : 'false'); collapseSide.classList.toggle('tool-active', on);
      toast('自由设计工作台 · 左栏（我的统一体/资源库）已' + (on ? '折叠' : '展开'), true);
    } else {
      const rp = $('resource-panel'); if (!rp) return;
      const on = rp.classList.toggle('collapsed');
      collapseSide.textContent = on ? '展开左栏' : '折叠左栏'; collapseSide.setAttribute('aria-pressed', on ? 'true' : 'false'); collapseSide.classList.toggle('tool-active', on);
      toast('协议画布 · 资源库左栏已' + (on ? '折叠' : '展开'), true);
    }
  };
  const collapseBottom = $('btn-collapse-bottom');
  if (collapseBottom) collapseBottom.onclick = () => {
    const collapsed = document.body.classList.toggle('bottom-collapsed');
    if (collapsed) {
      const cur = getComputedStyle(document.body).getPropertyValue('--bottom-h').trim();
      if (cur && cur !== '38px') document.body.dataset.prevBottom = cur;
      document.body.style.setProperty('--bottom-h', '38px');
    } else {
      document.body.style.setProperty('--bottom-h', document.body.dataset.prevBottom || '112px');
    }
    document.body.classList.remove('bottom-max');
    collapseBottom.textContent = collapsed ? '展开底栏' : '折叠底栏'; collapseBottom.setAttribute('aria-pressed', collapsed ? 'true' : 'false'); collapseBottom.classList.toggle('tool-active', collapsed);
    toast('底部面板已' + (collapsed ? '折叠（标签仍留条可展开）' : '展开'), true);
  };
  function renderBottom(tab, data) {
    const el = $('bottom-content'); if (!el) return; el.dataset.tab = tab || '';
    if (tab === 'issues') {
      const probs = lastValidate ? (lastValidate.problems || []) : null;
      if (!probs) el.textContent = '尚未校验：点击右侧「1 校验」或顶部「校验」阶段。';
      else if (!probs.length) { el.dataset.tab = 'issues'; el.innerHTML = '<div class="issue-head">校验通过：0 问题</div>'; }
      else renderIssueRows(el, window.__wbActiveId || (lastValidate.body && lastValidate.body.id) || '', probs);
    }
    else if (tab === 'tests') el.textContent = lastTest ? JSON.stringify(lastTest, null, 2) : '尚未测试：点击右侧「2 测试」或顶部「测试」阶段。';
    else if (tab === 'artifacts') el.textContent = data ? JSON.stringify({ head: data.head, hash: data.hash, computed_hash: data.computed_hash, hash_match: data.hash_match, readonly: data.readonly }) : JSON.stringify((state ? state.artifacts : []).slice(0, 5));
    else if (tab === 'timers') { const prims = Array.isArray(data) ? data : ((data && data.primitives) || []); const fr = prims.find(p => p && p.id === 'runtime.timer.frame'); if (fr && Array.isArray(fr.details) && fr.details.length) el.textContent = fr.details.join('\n') + '\n\n—— 设计器 next_triggers（配置）——\n' + (designer ? JSON.stringify(designer.next_triggers || [], null, 2) : '设计器尚未加载。'); else el.textContent = designer ? JSON.stringify(designer.next_triggers || [], null, 2) : '设计器尚未加载。'; }
    else if (tab === 'audit') el.textContent = JSON.stringify((data && data.timeline || []).slice(-5), null, 2);
    else el.textContent = '面板:' + tab + ' | ' + JSON.stringify(data || { bodies: state ? state.bodies.length : 0 }, null, 2);
  }
  document.querySelectorAll('#bottom-panel button[data-tab]').forEach(btn => {
    btn.onclick = async () => {
      const tab = btn.dataset.tab; let data = null;
      document.querySelectorAll('#bottom-panel button[data-tab]').forEach(b => b.classList.toggle('active', b === btn));
      if (tab === 'audit') data = await api('/api/workbench/audit');
      else if (tab === 'collab') data = await api('/api/workbench/collab');
      else if (tab === 'diff') { await renderReview(); const el = $('bottom-content'); if (el) el.dataset.tab = 'diff'; toast('底栏 · 定义diff 已刷新（同屏 diff/风险/测试）', true); return; }
      else if (tab === 'snapshot') data = await api('/api/workbench/layout');
      else if (tab === 'timers') data = await api('/api/canvas/primitives');
      else if (tab === 'artifacts' && lastArtifact) data = lastArtifact;
      renderBottom(tab, data);
      toast('底栏 · ' + btn.textContent.trim() + ' 已打开', true);
    };
    btn.ondblclick = () => { const max = document.body.classList.toggle('bottom-max'); toast(max ? '底栏已最大化（48vh）；双击标签恢复' : '底栏已恢复用户高度；拖拽顶边可继续调整', true); };
  });
  const resizeHandle = $('bottom-resize');
  if (resizeHandle) {
    let drag = null;
    const curH = () => parseInt(getComputedStyle(document.body).getPropertyValue('--bottom-h'), 10) || 112;
    resizeHandle.addEventListener('pointerdown', ev => { ev.preventDefault(); drag = { y: ev.clientY, h: curH() }; document.body.classList.remove('bottom-collapsed', 'bottom-max'); });
    window.addEventListener('pointermove', ev => { if (!drag) return; const h = Math.max(56, Math.min(420, drag.h + (drag.y - ev.clientY))); document.body.style.setProperty('--bottom-h', h + 'px'); });
    window.addEventListener('pointerup', () => { if (!drag) return; drag = null; try { localStorage.setItem('wb-bottom-h', curH() + 'px'); } catch (e) {} toast('底部面板高度已调整为 ' + curH() + 'px', true); });
    const savedH = localStorage.getItem('wb-bottom-h'); if (savedH) document.body.style.setProperty('--bottom-h', savedH);
  }

  // 检查器 8 协议页签：不隐藏任何字段（保持全协议可编辑/既有入口可达），点击即定位、聚焦并高亮该协议字段组
  const INSP_TABS = {
    identity: { label: '身份', fields: ['f-id', 'f-fn', 'f-role'], desc: '定位 id / 函数 / 角色' },
    contract: { label: '契约', fields: ['f-expr', 'f-out', 'f-outf', 'edge-from', 'edge-to', 'edge-stream', 'edge-add', 'edge-list'], desc: '函数表达式 / 产出契约 / 拓扑连线' },
    state: { label: '状态', fields: ['f-state-schema', 'f-state-version', 'f-state-fields', 'wz-field', 'wz-type', 'wz-add', 'wz-preview'], desc: 'State Schema / 字段向导 / 版本' },
    subscribe: { label: '订阅', fields: ['f-subscribe'], desc: '订阅流与过滤契约' },
    produce: { label: '产出', fields: ['f-produce', 'f-children'], desc: '产出流 / 嵌套子体' },
    timer: { label: '定时', fields: ['f-timer', 'next-trigger'], desc: '定时契约 / next_trigger' },
    description: { label: '描述', fields: ['layer-name', 'layer-add', 'f-ref-op', 'f-ref-reason', 'collab-kind', 'collab-actor', 'f-collab-text', 'observe-toggle'], desc: '图层 / 重构 / 协作 / 只读观测' },
    selftest: { label: '自测', fields: ['wb-build', 'wb-refresh', 'wb-stream-draft', 'wb-validate', 'wb-test', 'wb-preview'], desc: '构建 JSON / 校验 / 测试 / 预览' },
  };
  function selectInspTab(tabKey, doToast) {
    const cfg = INSP_TABS[tabKey]; if (!cfg) return;
    const bar = $('wb-insp-tabs');
    bar.querySelectorAll('button[data-insp-tab]').forEach(b => { const on = b.dataset.inspTab === tabKey; b.classList.toggle('active', on); b.setAttribute('aria-selected', on ? 'true' : 'false'); });
    bar.dataset.activeTab = tabKey;
    const desc = $('wb-insp-tab-desc'); if (desc) desc.textContent = cfg.label + ' · ' + cfg.desc;
    const targets = cfg.fields.map(id => $(id)).filter(Boolean);
    if (doToast) {
      document.querySelectorAll('.insp-hit').forEach(el => el.classList.remove('insp-hit'));
      targets.forEach(el => (el.closest('label') || el).classList.add('insp-hit'));
      const first = targets[0];
      if (first) {
        first.scrollIntoView({ block: 'center', inline: 'nearest' });
        if (/^(INPUT|SELECT|TEXTAREA)$/.test(first.tagName) && !first.disabled) first.focus();
      }
      clearTimeout(selectInspTab._t); selectInspTab._t = setTimeout(() => document.querySelectorAll('.insp-hit').forEach(el => el.classList.remove('insp-hit')), 2200);
    }
    if (doToast) toast('检查器 · ' + cfg.label + '：' + cfg.desc + '（' + targets.length + ' 个控件已定位）', true);
  }
  const inspBar = $('wb-insp-tabs');
  if (inspBar) inspBar.querySelectorAll('button[data-insp-tab]').forEach(b => b.onclick = () => selectInspTab(b.dataset.inspTab, true));
  window.__wbSelectInspTab = selectInspTab;

  function refreshSideModeInit() {
    setModeBar(overlay.dataset.mode || 'design');
    const cur = (overlay.dataset.mode || 'design');
    if (cur === 'design') renderStage('design');
    if (inspBar) selectInspTab('identity', false);
  }
  const saved = localStorage.getItem('wb-autosave'); if (saved && !bodyEdit.value) bodyEdit.value = saved;
  window.openWorkbench = async function () { overlay.style.display = 'flex'; document.body.classList.add('wb-open'); await refresh(); refreshSideModeInit(); window.dispatchEvent(new CustomEvent('wb:opened')); };
  window.__wbSelect = (id) => { const el = [...side.querySelectorAll('.item')].find(x => x.dataset.id === id); if (el) el.click(); };
  window.__wbLoadBody = (body, stream) => fillForm(body, stream);
  window.__wbGetPayload = payload;
  window.__wbPrint = print;
  window.__wbApi = api;
  window.__wbRefresh = refresh;
})();
