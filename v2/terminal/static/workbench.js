(function () {
  const $ = (id) => document.getElementById(id);
  const overlay = $('wb-overlay'); if (!overlay) return;
  const side = $('wb-side'), bodyEdit = $('wb-body-json'), streamEdit = $('wb-stream-json'), out = $('wb-out');
  let state = null, designer = null; const undoStack = [], redoStack = [];
  let lastTest = null, lastValidate = null, lastArtifact = null, refreshSeq = 0, refreshTimer = null, sideSig = '';
  const print = (obj, ok) => { const text = typeof obj === 'string' ? obj : JSON.stringify(obj, null, 2); out.innerHTML = `<div class="${ok === false ? 'bad' : ok ? 'ok' : ''}">${text.replace(/&/g, '&amp;').replace(/</g, '&lt;')}</div>`; };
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
    if (sub.length) b.subscribe = sub.map(x => ({ stream: x, filter: null, backpressure: 'block' }));
    const pro = $('f-produce').value.split(',').map(x => x.trim()).filter(Boolean);
    if (pro.length) b.produce = pro.map(x => ({ stream: x, payload: 'snapshot' }));
    const tim = $('f-timer').value.trim();
    if (tim) b.timer = tim.split(';').map(x => { const a = x.split(','); return { interval: parseFloat(a[0] || '1'), kind: a[1] || 'tick', end_time: a[2] || 'inf' }; });
    const kids = $('f-children').value.split(',').map(x => x.trim()).filter(Boolean);
    if (kids.length) b.children = kids.map(x => ({ id: x }));
    if (outStream) {
      b.behavior = Object.assign({ kind: 'rolling_indicator', trigger_kind: 'BarEvent', input_field: 'price', output_kind: 'FactorEvent' }, b.behavior || {}, { indicator: ind, window: win, output_stream: outStream, output_field: outField });
      if (!(b.produce || []).some(x => x.stream === outStream)) b.produce = (b.produce || []).concat([{ stream: outStream, payload: 'snapshot' }]);
    }
    const role = $('f-role').value.trim(); if (role) b.role = role;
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
  async function refresh() {
    const my = ++refreshSeq;
    const [stRes, dsRes] = await Promise.all([api('/api/workbench/state'), api('/api/workbench/designer')]);
    if (my !== refreshSeq) return;
    state = stRes; designer = dsRes;
    try { const dbg = await api('/api/debug/entot'); if (dbg && dbg.ok) {
    const E = dbg.E || {}, N = dbg.N || {}, O = dbg.O || {}, T = dbg.T || {}, U = dbg.U || {}, P = dbg.P || {}, F = dbg.F || {};
    const summary = `E=${(E.events||[]).length}/frames=${E.frames||0} N=${JSON.stringify(N.engine||{})} O=${(O.op_trace||O.generated||[]).length} T=${T.last_digest||'-'} U=${Object.keys(U.slots||{}).length} P=${(P.ports||[]).length}/${(P.refs||[]).length} F=${(F.fn_trace||[]).length}`;
    const set = (id, txt) => { if ($(id)) $(id).textContent = txt; };
    set('entot-summary', summary); set('observe-data', summary);
    set('entot-E', 'E 事件：' + (E.events||[]).map(e => `${e.id||'-'} ${e.kind||'-'} ${e.subject||'-'} -> ${e.stream||'-'}/${e.consumer||'-'}`).join(' | '));
    set('entot-N', 'N 引擎：frames=' + (N.frames||0) + ' graph=' + (N.graph_version||'-') + ' timer=' + JSON.stringify(N.timer||null) + ' counters=' + JSON.stringify(N.engine||{}));
    set('entot-O', 'O 算子：' + (O.op_trace||[]).slice(-4).map(x => `${x.body||'-'}:${x.kind||'-'} ${x.elapsed_ms||0}ms`).join(' | ') + ' generated=' + (O.generated||[]).length);
    set('entot-T', 'T 定时器：heap=' + JSON.stringify(T.timer_samples||null) + ' digest=' + (T.last_digest||'-'));
    set('entot-U', 'U 六槽：' + Object.entries(U.slots||{}).map(([k,v]) => `${k}[${(v.slots||[]).join(',')||'-'}] ${v.snapshot_bytes||0}B vals=${JSON.stringify(v.slot_values||{})}`).join(' | '));
    set('entot-P', 'P 端口：' + (P.ports||[]).slice(0,4).map(x => `${x.name||'-'}:${x.family||'-'}/${x.direction||'-'}/${x.role||'-'}`).join(' | ') + ' errors=' + JSON.stringify((P.errors||[]).slice(-4)));
    set('entot-F', 'F 函数：' + (F.fn_trace||[]).slice(-4).map(x => `${x.body||'-'}<-${x.in_kind||'-'} ${x.elapsed_ms||0}ms out=${(x.out_kinds||[]).join(',')}`).join(' | '));
    if ($('observe-overlay') && $('observe-overlay').style.display !== 'none') $('observe-overlay').dataset.updated = String(Date.now());
  } } catch (e) {}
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
  $('wb-head-close').onclick = () => { overlay.style.display = 'none'; document.body.classList.remove('wb-open'); window.dispatchEvent(new CustomEvent('wb:closed')); };
  $('wb-build').onclick = () => { undoStack.push(bodyEdit.value); redoStack.length = 0; const r = syncFromFields(); if (r) { localStorage.setItem('wb-autosave', bodyEdit.value); print({ ok: true, synced: r.body.id }, true); } };
  $('wb-undo').onclick = () => { if (!undoStack.length) return; redoStack.push(bodyEdit.value); bodyEdit.value = undoStack.pop(); print('已撤销', true); };
  $('wb-redo').onclick = () => { if (!redoStack.length) return; undoStack.push(bodyEdit.value); bodyEdit.value = redoStack.pop(); print('已重做', true); };
  $('wb-refactor').onclick = async () => { const p = payload(); const op = $('f-ref-op').value, reason = $('f-ref-reason').value; const r = await api('/api/workbench/refactor', { id: p.body.id, op, reason }); print(r, r.ok); };
  $('wb-collab').onclick = async () => { const p = payload(); if (!p) return; const text = $('f-collab-text').value; const act = ($('collab-kind') && $('collab-kind').value) || 'add_comment'; const actor = ($('collab-actor') && $('collab-actor').value) || 'user'; const extra = act === 'set_lock' ? { locked: true, lock_mode: 'locked' } : {}; const r = await api('/api/workbench/collab', { action: act, payload: { body_id: p.body.id, text, actor, ...extra } }); print(r, r.ok); };
  $('wb-validate').onclick = async () => { const p = payload(); if (!p) return; const r = await api('/api/workbench/validate', p); lastValidate = r; print(r, r.ok); status(); };
  $('wb-test').onclick = async () => { const p = payload(); if (!p) return; const r = await api('/api/workbench/test', p); lastTest = r; print(r, r.ok); status(); };
  $('wb-save').onclick = async () => { const p = payload(); if (!p) return; const r = await api('/api/workbench/body', p); print(r, r.ok); if (r.ok) { lastArtifact = await api('/api/workbench/artifact', { id: r.id }); refreshSoon(180); } status(); };
  $('wb-apply').onclick = async () => { const p = payload(); if (!p) return; p.apply = true; const r = await api('/api/workbench/body', p); print(r, r.ok); if (r.ok) { lastArtifact = await api('/api/workbench/artifact', { id: r.id }); refreshSoon(450); } status(); };
  const humanApprovals = () => { const v = (($('f-approval') && $('f-approval').value) || '').trim(); if (!v) return []; return [v.startsWith('human:') ? v : ('human:' + v)]; };
  $('wb-publish').onclick = async () => { const p = payload(); if (!p) return; const r = await api('/api/workbench/publish', { id: p.body.id, reason: 'workbench publish', approvals: humanApprovals() }); print(r, r.ok); if (r.ok) refreshSoon(800); };
  $('wb-rollback').onclick = async () => { const p = payload(); if (!p) return; const r = await api('/api/workbench/rollback', { id: p.body.id, reason: 'workbench rollback', approvals: humanApprovals() }); print(r, r.ok); if (r.ok) refreshSoon(800); };
  $('wb-audit').onclick = async () => { const r = await api('/api/workbench/audit'); renderBottom('audit', r); print(r, r.ok); };
  $('wb-delete').onclick = async () => { const p = payload(); if (!p) return; const r = await api('/api/workbench/definitions', { action: 'deleteDefinition', payload: { id: p.body.id } }); print(r, r.ok); if (r.ok) refreshSoon(450); };
  $('wb-autofix').onclick = async () => { const p = payload(); if (!p) return; const r = await api('/api/workbench/autofix', p); if (r.ok) { bodyEdit.value = JSON.stringify(r.body, null, 2); const want = ((r.body || {}).produce || [])[0] && r.body.produce[0].stream; const st = (r.streams || []).find(x => x.name === want) || (r.streams || [])[0] || {}; streamEdit.value = JSON.stringify(st, null, 2); } lastValidate = r; print({ ok: r.ok, fixed_streams: r.fixed_streams, problems: r.problems, streams_count: (r.streams || []).length }, r.ok); };
  $('wb-preview').onclick = async () => { const p = payload(); if (!p) return; const r = await api('/api/workbench/artifact', { id: p.body.id }); lastArtifact = r; print(r, r.ok); renderBottom('artifacts', r); status(); };
  $('edge-add').onclick = async () => { const r = await api('/api/workbench/edge', { from: $('edge-from').value, to: $('edge-to').value, stream: $('edge-stream').value || undefined }); print(r, r.ok); if (r.ok) refreshSoon(120); };
  $('layer-add').onclick = async () => { const r = await api('/api/workbench/layout', { action: 'add_layer', name: $('layer-name').value || '层' }); print(r, r.ok); if (r.ok) applyLayoutResult(r); };
  $('observe-toggle').onchange = async () => { const on = $('observe-toggle').checked; $('observe-overlay').style.display = on ? 'block' : 'none'; await api('/api/workbench/layout', { observe_overlay: on }); };
  $('expr-run').onclick = async () => { const r = await api('/api/workbench/expr', { expression: $('expr-input').value }); $('expr-result').textContent = JSON.stringify(r); };
  $('dsl-export').onclick = async () => { const r = await api('/api/workbench/dsl'); if (r.ok) $('dsl-text').value = r.yaml; };
  $('dsl-import').onclick = async () => { const r = await api('/api/workbench/dsl', { action: 'import', payload: { yaml: $('dsl-text').value } }); print(r, r.ok); if (r.ok) refreshSoon(120); };
  $('batch-apply').onclick = async () => { let rows; try { rows = JSON.parse($('batch-text').value); } catch (e) { print('批量 JSON 非法', false); return; } const results = []; for (const row of rows) results.push(await api('/api/workbench/definitions', { action: 'updateDefinition', payload: row })); print({ ok: results.every(x => x.ok), results: results.map(x => ({ id: x.id, ok: x.ok })) }, results.every(x => x.ok)); await refresh(); };
  $('ai-propose').onclick = async () => { const r = await api('/api/workbench/ai_propose', { prompt: $('ai-prompt').value }); window._aiProposal = r; $('ai-proposal').textContent = r.ok ? r.proposal.body.id : JSON.stringify(r); const patch = r.ok ? (r.patch_preview || []).slice(0, 4).join(' ; ') : ''; const tr = r.ok ? JSON.stringify({ ok: (r.test_result || {}).ok, outputs_count: (r.test_result || {}).outputs_count, same_engine: (r.test_result || {}).same_engine }) : ''; $('ai-meta').textContent = r.ok ? ('理由: ' + (r.rationale ? r.rationale.why : '') + ' | 影响: ' + JSON.stringify(r.impact) + ' | 风险: ' + JSON.stringify(r.risk) + ' | patch: ' + patch + ' | 测试: ' + tr) : ''; const hl = r.ok ? r.canvas_highlight : null; const hEl = $('ai-canvas-highlight'); if (hl && hEl) { hEl.textContent = '画布高亮: ' + hl.body_id + ' → ' + (hl.streams || []).join(',') + ' (' + hl.action + ')'; hEl.classList.add('active'); hEl.dataset.body = hl.body_id; window.__aiHighlight = hl; if (window.ProtocolDesignView && window.ProtocolDesignView.highlightNode) window.ProtocolDesignView.highlightNode(hl.body_id); } else if (hEl) { hEl.textContent = ''; hEl.classList.remove('active'); window.__aiHighlight = null; } };
  if ($('ai-detail')) $('ai-detail').onclick = () => { const r = window._aiProposal; $('ai-meta').textContent = r ? JSON.stringify({rationale: r.rationale || (r.proposal || {}).rationale, impact: r.impact || (r.proposal || {}).impact, risk: r.risk || (r.proposal || {}).risk, patch_preview: r.patch_preview || (r.proposal || {}).patch_preview, canvas_highlight: r.canvas_highlight || (r.proposal || {}).canvas_highlight, validation: r.validation || (r.proposal || {}).validation, test_result: r.test_result || (r.proposal || {}).test_result, whitelist: r.whitelist || []}, null, 2) : '暂无提案'; };
  $('ai-adopt').onclick = async () => { const r = window._aiProposal || await api('/api/workbench/ai_propose', { prompt: $('ai-prompt').value || 'sma' }); if (!r.ok) return print(r, false); const res = await api('/api/workbench/definitions', { action: 'validateDefinition', payload: r.proposal }); if (!res.ok) return print(res, false); const saved = await api('/api/workbench/definitions', { action: 'createDefinition', payload: { body: r.proposal.body, streams: [r.proposal.stream] } }); print(saved, saved.ok); if (saved.ok) refreshSoon(150); };
  $('ai-reject').onclick = async () => { const r = window._aiProposal; window._aiProposal = null; $('ai-proposal').textContent = '已拒绝'; const res = await api('/api/workbench/ai_decision', { decision: 'reject', proposal: r ? r.proposal : null, actor: 'user', reason: '界面拒绝' }); $('ai-meta').textContent = JSON.stringify({rejected: true, audited: res.ok, body_id: res.body_id || null, mutates_config: res.mutates_config}); print(res, res.ok); };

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
  document.querySelectorAll('#mode-bar button[data-mode]').forEach(btn => btn.onclick = () => {
    const md = btn.dataset.mode;
    overlay.dataset.mode = md;
    document.querySelectorAll('#mode-bar button[data-mode]').forEach(b => b.classList.toggle('active', b === btn));
    document.body.classList.toggle('mode-observe', md === 'observe');
    status('模式:' + btn.textContent + ' | 体:' + (state ? state.bodies.length : 0)); renderModeCards(md);
    window.dispatchEvent(new CustomEvent('wb:mode', { detail: { mode: md } }));
  });
  $('btn-collapse-side').onclick = () => { side.style.display = side.style.display === 'none' ? 'block' : 'none'; };
  $('btn-collapse-bottom').onclick = () => { $('bottom-panel').style.display = $('bottom-panel').style.display === 'none' ? 'block' : 'none'; };
  function renderBottom(tab, data) {
    const el = $('bottom-content');
    if (tab === 'issues') el.textContent = JSON.stringify(lastValidate ? lastValidate.problems : []);
    else if (tab === 'tests') el.textContent = JSON.stringify(lastTest || {});
    else if (tab === 'artifacts') el.textContent = data ? JSON.stringify({ head: data.head, hash: data.hash, readonly: data.readonly }) : JSON.stringify((state ? state.artifacts : []).slice(0, 5));
    else if (tab === 'timers') el.textContent = JSON.stringify(designer ? designer.next_triggers : []);
    else if (tab === 'audit') el.textContent = JSON.stringify((data && data.timeline || []).slice(-5));
    else el.textContent = '面板:' + tab + ' | ' + JSON.stringify(data || { bodies: state ? state.bodies.length : 0 });
  }
  document.querySelectorAll('#bottom-panel button[data-tab]').forEach(btn => btn.onclick = async () => {
    const tab = btn.dataset.tab; let data = null;
    if (tab === 'audit') data = await api('/api/workbench/audit');
    else if (tab === 'collab') data = await api('/api/workbench/collab');
    else if (tab === 'diff') { await renderReview(); return; }
    else if (tab === 'snapshot') data = await api('/api/workbench/layout');
    else if (tab === 'artifacts' && lastArtifact) data = lastArtifact;
    renderBottom(tab, data);
  });
  const saved = localStorage.getItem('wb-autosave'); if (saved && !bodyEdit.value) bodyEdit.value = saved;
  window.openWorkbench = async function () { overlay.style.display = 'flex'; document.body.classList.add('wb-open'); await refresh(); window.dispatchEvent(new CustomEvent('wb:opened')); };
  window.__wbSelect = (id) => { const el = [...side.querySelectorAll('.item')].find(x => x.dataset.id === id); if (el) el.click(); };
  window.__wbLoadBody = (body, stream) => fillForm(body, stream);
  window.__wbGetPayload = payload;
  window.__wbPrint = print;
  window.__wbApi = api;
  window.__wbRefresh = refresh;
})();
