/** design-workbench.js — 统一体系统 v2 自由设计工作台（纯配置界面，不手写代码）。
 *
 *  - 无限自由画布：滚轮缩放、拖拽平移、适应、自由/网格/树/环/力导向布局
 *  - 统一体卡片：角色 / 端口 / state 摘要 / 状态色（绿=完成 红=未完成）/ 草稿
 *  - 端口拖线：输出端口 → 输入端口，调用 /api/workbench/edge（反馈环必须显式延迟体）
 *  - 右键空白：新建统一体 / 事件 / 流 / 函数 / 分组 / 层 / 便签
 *  - 右键卡片：折叠 / 展开 / 提升 / 降合 / 复制 / 删除
 *  - 左侧资源库拖入画布创建统一体草稿；检查器复用 workbench.js 的纯配置表单
 *  - 命令面板 Ctrl+K、布局快捷键 1–5、R 切换只读观测叠加
 *  - 所有节点位置 / 连线 / 设计资源写回 /api/workbench/layout（由设计器统一体处理）
 */
(function () {
  const $ = (id) => document.getElementById(id);
  const stage = $('design-stage'), world = $('design-world'), svg = $('design-edges');
  const nodesEl = $('design-nodes'), groupsEl = $('design-groups'), notesEl = $('design-notes');
  const menuEl = $('design-context'), tipEl = $('design-tip'), statusEl = $('design-status');
  const modeBanner = $('dw-mode-banner'), emptyHint = $('design-empty-hint');
  if (!stage || !world || !svg) return;

  const esc = (s) => String(s === undefined || s === null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const clone = (x) => JSON.parse(JSON.stringify(x === undefined ? null : x));
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const sanitize = (s) => String(s || '').replace(/[^A-Za-z0-9_]/g, '_').replace(/^_+|_+$/g, '') || 'op';
  const NODE_W = 236, PORT_Y0 = 81, PORT_STEP = 20, NODE_HEAD = 42;
  const ZOOM_MIN = 0.05, ZOOM_MAX = 4.0;

  let wbState = null, wbDesigner = null, liveChemistry = null;
  const LAYOUT_KINDS = ['free', 'grid', 'tree', 'ring', 'force'];
  let layout = normLayout({});
  let nodes = [], edges = [];
  const drafts = new Map();
  const posCache = {};
  const collapsed = new Set();
  let multiSelected = new Set();
  let activeId = null;
  let zoom = 1, panX = 40, panY = 30;
  let panning = null, dragging = null, wiring = null, armedOut = null, noteDrag = null;
  let spaceHeld = false, marquee = null, miniDrag = false;
  let pendingCreatePos = null, didFit = false, movedDuringDown = false;
  let saveChain = Promise.resolve(), posTimer = null, resTimer = null, observeTimer = null;
  let layoutWriteSeq = 0;
  let mode = 'design', uidSeq = 1;
  let dlgResolve = null;
  // 完整画布编辑历史：位置/布局/资源/草稿/折叠/多选，统一由 pushHistory 入栈
  const layoutPast = [], layoutFuture = [];
  const runtimeControl = {}; // R96 运行期 ControlEvent 可见证据：id -> {enabled,backlog_depth,dropped,replayed,capacity}
  const liveValidation = {}; // R99 H9 编辑即校验：id -> {ok, problems}（卡片角标即时显示问题）
  const runtimeTimers = {};

  function normRes(r) {
    r = r && typeof r === 'object' ? r : {};
    ['events', 'streams', 'functions', 'groups', 'notes', 'disabled'].forEach((k) => { if (!Array.isArray(r[k])) r[k] = []; });
    return r;
  }
  function normLayout(d) {
    d = d && typeof d === 'object' ? d : {};
    return {
      layers: Array.isArray(d.layers) ? d.layers : [],
      layout: LAYOUT_KINDS.includes(d.layout) ? d.layout : 'free',
      observe_overlay: !!d.observe_overlay,
      positions: d.positions && typeof d.positions === 'object' ? d.positions : {},
      edges: Array.isArray(d.edges) ? d.edges : [],
      resources: normRes(d.resources),
    };
  }

  async function postJson(path, data) {
    const opts = data === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) };
    const r = await fetch(path, opts);
    try { return await r.json(); } catch (e) { return { ok: false, detail: 'bad json' }; }
  }

  function tip(text, cls) {
    if (window.__uiToast) window.__uiToast(text, cls === 'ok');
    if (!tipEl) return;
    tipEl.textContent = text;
    tipEl.className = 'show ' + (cls || '');
    clearTimeout(tipEl._t);
    tipEl._t = setTimeout(() => { tipEl.className = ''; }, 3200);
  }
  function outPrint(obj, ok) {
    if (window.__wbPrint) window.__wbPrint(obj, ok);
    else if (obj && obj.problems && obj.problems.length) tip(obj.problems[0].detail || '操作失败', 'bad');
  }
  function streamsOf(body, kind) {
    const arr = (body && body[kind]) || [];
    return arr.map((x) => (typeof x === 'string' ? x : (x && x.stream))).filter(Boolean);
  }
  function activeIds() { return new Set(((wbState && wbState.bodies) || []).map((b) => b.id)); }
  function uniqueDraftId(base) {
    let id = base || 'blank.op', n = 2;
    while (activeIds().has(id) || drafts.has(id)) { id = (base || 'blank.op') + '.' + n++; }
    return id;
  }

  // ------------------------------------------------------------ 视图坐标
  function applyTransform() {
    world.style.transform = `translate(${panX.toFixed(1)}px, ${panY.toFixed(1)}px) scale(${zoom.toFixed(4)})`;
    world.classList.toggle('low-zoom', zoom < 0.85);
    const z = $('dw-zoom'); if (z) z.textContent = Math.round(zoom * 100) + '%';
    renderMinimap();
  }
  function toWorld(clientX, clientY) {
    const r = stage.getBoundingClientRect();
    return { x: (clientX - r.left - panX) / zoom, y: (clientY - r.top - panY) / zoom };
  }
  function visibleCenterWorld() {
    const r = stage.getBoundingClientRect();
    return toWorld(r.left + r.width / 2, r.top + r.height / 2);
  }
  function zoomAt(factor, cx, cy) {
    const r = stage.getBoundingClientRect();
    const px = cx === undefined ? r.width / 2 : cx, py = cy === undefined ? r.height / 2 : cy;
    const wx = (px - panX) / zoom, wy = (py - panY) / zoom;
    zoom = clamp(zoom * factor, ZOOM_MIN, ZOOM_MAX);
    panX = px - wx * zoom; panY = py - wy * zoom;
    applyTransform();
  }
  function fit() {
    if (!nodes.length) { zoom = 1; panX = 40; panY = 30; applyTransform(); return; }
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    nodes.forEach((n) => { x0 = Math.min(x0, n.x); y0 = Math.min(y0, n.y); x1 = Math.max(x1, n.x + NODE_W); y1 = Math.max(y1, n.y + nodeHeight(n)); });
    layout.resources.groups.forEach((g) => { x0 = Math.min(x0, g.x || 0); y0 = Math.min(y0, g.y || 0); x1 = Math.max(x1, (g.x || 0) + (g.w || 300)); y1 = Math.max(y1, (g.y || 0) + (g.h || 200)); });
    layout.resources.notes.forEach((nt) => { x0 = Math.min(x0, nt.x || 0); y0 = Math.min(y0, nt.y || 0); x1 = Math.max(x1, (nt.x || 0) + 190); y1 = Math.max(y1, (nt.y || 0) + 90); });
    const r = stage.getBoundingClientRect();
    const w = Math.max(60, x1 - x0 + 80), h = Math.max(60, y1 - y0 + 80);
    zoom = clamp(Math.min((r.width - 30) / w, (r.height - 30) / h), ZOOM_MIN, 1.35);
    panX = (r.width - (x1 - x0) * zoom) / 2 - x0 * zoom;
    panY = (r.height - (y1 - y0) * zoom) / 2 - y0 * zoom;
    didFit = true;
    applyTransform();
  }
  function fitInitial() {
    fit();
    if (!nodes.length || zoom >= 0.52) return;
    zoom = 0.52;
    const x0 = Math.min(...nodes.map((n) => n.x));
    const y0 = Math.min(...nodes.map((n) => n.y));
    panX = 14 - x0 * zoom;
    panY = 14 - y0 * zoom;
    applyTransform();
  }

  // ------------------------------------------------------------ 小地图 / 视口定位
  function renderMinimap() {
    const cv = $('dw-minimap-canvas');
    if (!cv) return;
    const ctx = cv.getContext('2d'); if (!ctx) return;
    const W = cv.width, H = cv.height;
    ctx.clearRect(0, 0, W, H);
    ctx.fillStyle = '#08111d'; ctx.fillRect(0, 0, W, H);
    const r = stage.getBoundingClientRect();
    const vx0 = -panX / zoom, vy0 = -panY / zoom, vw = (r.width || 1) / zoom, vh = (r.height || 1) / zoom;
    let x0 = vx0, y0 = vy0, x1 = vx0 + vw, y1 = vy0 + vh;
    nodes.forEach((n) => { x0 = Math.min(x0, n.x); y0 = Math.min(y0, n.y); x1 = Math.max(x1, n.x + NODE_W); y1 = Math.max(y1, n.y + nodeHeight(n)); });
    (layout.resources.groups || []).forEach((g) => { x0 = Math.min(x0, g.x || 0); y0 = Math.min(y0, g.y || 0); x1 = Math.max(x1, (g.x || 0) + (g.w || 300)); y1 = Math.max(y1, (g.y || 0) + (g.h || 200)); });
    (layout.resources.notes || []).forEach((nt) => { x0 = Math.min(x0, nt.x || 0); y0 = Math.min(y0, nt.y || 0); x1 = Math.max(x1, (nt.x || 0) + 190); y1 = Math.max(y1, (nt.y || 0) + 90); });
    const pad = 80;
    x0 -= pad; y0 -= pad; x1 += pad; y1 += pad;
    const spanX = Math.max(120, x1 - x0), spanY = Math.max(80, y1 - y0);
    const scale = Math.min((W - 12) / spanX, (H - 12) / spanY);
    const ox = (W - spanX * scale) / 2, oy = (H - spanY * scale) / 2;
    const tx = (v) => ox + (v - x0) * scale, ty = (v) => oy + (v - y0) * scale;
    cv._mm = { x0, y0, x1, y1, scale, ox, oy, W, H };
    (layout.resources.groups || []).forEach((g) => {
      ctx.fillStyle = 'rgba(91,111,143,.16)'; ctx.strokeStyle = '#5b6f8f'; ctx.lineWidth = 1;
      const gx = tx(g.x || 0), gy = ty(g.y || 0), gw = Math.max(1, (g.w || 300) * scale), gh = Math.max(1, (g.h || 200) * scale);
      ctx.fillRect(gx, gy, gw, gh); ctx.strokeRect(gx, gy, gw, gh);
    });
    nodes.forEach((n) => {
      const dis = (layout.resources.disabled || []).includes(n.id);
      ctx.fillStyle = n.draft ? '#e0b341' : (dis ? '#7a6420' : (multiSelected.has(n.id) ? '#f0b429' : (n.id === activeId ? '#8fb7ff' : '#3d7bd9')));
      ctx.fillRect(tx(n.x), ty(n.y), Math.max(2, NODE_W * scale), Math.max(2, nodeHeight(n) * scale));
    });
    (layout.resources.notes || []).forEach((nt) => {
      ctx.fillStyle = '#b08a2e'; ctx.fillRect(tx(nt.x || 0), ty(nt.y || 0), Math.max(2, 190 * scale), Math.max(2, 90 * scale));
    });
    ctx.strokeStyle = '#7ff0aa'; ctx.lineWidth = 1.5;
    ctx.strokeRect(tx(vx0), ty(vy0), Math.max(2, vw * scale), Math.max(2, vh * scale));
  }
  function centerViewOn(wx, wy) {
    const r = stage.getBoundingClientRect();
    panX = r.width / 2 - wx * zoom; panY = r.height / 2 - wy * zoom;
    applyTransform();
  }
  function initMinimap() {
    const el = $('dw-minimap'), cv = $('dw-minimap-canvas');
    if (!el || !cv) return;
    const moveTo = (ev) => {
      const t = cv._mm; if (!t) return;
      const r = cv.getBoundingClientRect();
      const mx = (ev.clientX - r.left) * (cv.width / Math.max(1, r.width));
      const my = (ev.clientY - r.top) * (cv.height / Math.max(1, r.height));
      const wx = clamp((mx - t.ox) / t.scale + t.x0, t.x0, t.x1);
      const wy = clamp((my - t.oy) / t.scale + t.y0, t.y0, t.y1);
      centerViewOn(wx, wy);
    };
    el.addEventListener('pointerdown', (ev) => {
      if (ev.button !== 0) return;
      ev.preventDefault(); ev.stopPropagation(); miniDrag = true;
      try { cv.setPointerCapture(ev.pointerId); } catch (e) {}
      moveTo(ev);
    });
    el.addEventListener('pointermove', (ev) => { if (!miniDrag) return; ev.preventDefault(); ev.stopPropagation(); moveTo(ev); });
    el.addEventListener('pointerup', (ev) => { if (!miniDrag) return; miniDrag = false; ev.preventDefault(); ev.stopPropagation(); });
    el.addEventListener('pointercancel', () => { miniDrag = false; });
    el.addEventListener('wheel', (ev) => { ev.preventDefault(); }, { passive: false });
  }

  // ------------------------------------------------------------ 节点与边
  function nodeHeight(n) {
    if (collapsed.has(n.id)) return 52;
    const inp = streamsOf(n.body, 'subscribe').length, outp = streamsOf(n.body, 'produce').length;
    return Math.max(132, 78 + Math.max(inp, outp, 2) * PORT_STEP + 24);
  }
  function gridPos(idx) {
    const cols = 6;
    return { x: 80 + (idx % cols) * 300, y: 90 + Math.floor(idx / cols) * 190 };
  }
  const PACK_COLS = 3, PACK_GAP_X = 292, PACK_GAP_Y = 26, PACK_X0 = 70, PACK_Y0 = 70;
  function packUnpositioned(items, fixed) {
    const colY = Array.from({ length: PACK_COLS }, () => PACK_Y0);
    const colX = (c) => PACK_X0 + c * PACK_GAP_X;
    fixed.forEach((u) => { for (let c = 0; c < PACK_COLS; c++) { if (u.x < colX(c) + NODE_W + 20 && u.x + u.w + 20 > colX(c)) colY[c] = Math.max(colY[c], u.y + u.h + PACK_GAP_Y); } });
    const placed = [];
    items.forEach((it) => {
      let best = 0;
      for (let c = 1; c < PACK_COLS; c++) if (colY[c] < colY[best]) best = c;
      const x = colX(best), y = colY[best];
      placed.push({ x, y });
      colY[best] = y + nodeHeight(it) + PACK_GAP_Y;
    });
    return placed;
  }
  function composeNodes() {
    nodes = [];
    const act = activeIds();
    drafts.forEach((d, key) => { if (act.has(key)) { drafts.delete(key); return; } nodes.push({ id: key, body: d.body || {}, draft: true, x: d.x, y: d.y }); });
    const fixed = nodes.map((n) => ({ x: n.x, y: n.y, w: NODE_W, h: nodeHeight(n) }));
    const positioned = [], unpositioned = [];
    ((wbState && wbState.bodies) || []).forEach((b) => {
      const raw = b.raw ? clone(b.raw) : { id: b.id, role: b.role, fn: b.fn, subscribe: b.subscribe, produce: b.produce, state: { schema: '' }, behavior: b.behavior, params: b.params };
      const lp = layout.positions[b.id] || posCache[b.id];
      const x = lp ? Number(lp.x) : NaN, y = lp ? Number(lp.y) : NaN;
      const item = { id: b.id, body: raw, properties: b.properties || (raw && raw.properties) || null, draft: false, x, y };
      if (Number.isFinite(x) && Number.isFinite(y)) { positioned.push(item); fixed.push({ x, y, w: NODE_W, h: nodeHeight(item) }); }
      else unpositioned.push(item);
    });
    const coords = packUnpositioned(unpositioned, fixed);
    unpositioned.forEach((n, i) => { n.x = Math.round(coords[i].x); n.y = Math.round(coords[i].y); posCache[n.id] = { x: n.x, y: n.y }; });
    positioned.forEach((n) => { n.x = Math.round(n.x); n.y = Math.round(n.y); posCache[n.id] = { x: n.x, y: n.y }; });
    nodes = nodes.concat(unpositioned, positioned);
  }
  function bodyStatus(n) {
    if (n.draft) return { cls: 'draft', dot: 'dw-red', label: '草稿·未完成' };
    const art = ((wbState && wbState.artifacts) || []).some((a) => a.name === n.id + '.generated.py' && a.executable);
    const lc = wbDesigner && wbDesigner.lifecycle ? wbDesigner.lifecycle[n.id] : '';
    if (lc === 'Published') return { cls: 'ok', dot: 'dw-green', label: '已发布' };
    if (lc === 'Tested') return { cls: 'ok', dot: 'dw-green', label: '已测试' };
    if (art) return { cls: 'ok', dot: 'dw-green', label: '已生成' };
    return { cls: 'bad', dot: 'dw-red', label: '未完成' };
  }
  function nodeHtml(n) {
    const b = n.body || {}, inp = streamsOf(b, 'subscribe'), outp = streamsOf(b, 'produce');
    const co = collapsed.has(n.id), h = nodeHeight(n), st = bodyStatus(n);
    const lv = liveValidation[n.id];
    const liveBadge = (lv && !lv.ok) ? `<span class="dw-live-badge" title="编辑即校验：${esc((lv.problems || []).map((p) => (p.rule || '') + ' ' + (p.detail || '')).join('；').slice(0, 180))}">实时问题 ${(lv.problems || []).length}</span>` : '';
    const pr = (lv && lv.properties) || n.properties || null;
    const propBadge = pr ? `<span class="dw-props-badge ${pr.stability ? 'props-stable' : 'props-unstable'}" data-role="${esc(pr.role || '')}" data-valence="${esc(String(pr.valence ?? 0))}" data-stability="${pr.stability ? '1' : '0'}" data-reactivity="${esc((pr.reactivity || {}).level || '')}" title="协议性质推导（v25）：角色=${esc(pr.role)} 化合价=${esc(String(pr.valence))} 方向=${esc(pr.direction_label)} 记忆=${pr.memory ? '有' : '无'} 主动=${pr.initiative ? '有' : '无'} 复杂度=${esc(String(pr.complexity))} 内聚=${esc(String(pr.cohesion))} 稳定=${pr.stability ? '是' : '否'} 反应性=${esc((pr.reactivity || {}).level || '?')}(${esc(String((pr.reactivity || {}).score ?? 0))}) 键型=${esc(pr.bond_type)} 周期=${esc(pr.period)} 族=${esc(String(pr.family))}">${esc(pr.role)} · 价${esc(String(pr.valence))} · ${pr.stability ? '稳定' : '不稳定'}</span>` : '';
    const dis = (layout.resources.disabled || []).includes(n.id);
    const badge = dis ? { cls: 'disabled', label: '已禁用' } : st;
    const rc = runtimeControl[n.id];
    let rcBadge = '';
    if (rc) {
      const hotN = Number((rc.hot_updates && rc.hot_updates.length) || rc.hot_count || 0);
      const rcLabel = dis ? ((rc.backlog_depth || 0) > 0 ? `积压 ${rc.backlog_depth}` : '运行态禁用') : (hotN > 0 ? `热更 ${hotN}` : ((rc.replayed || 0) > 0 ? `已恢复 回放${rc.replayed}` : ''));
      const rcDetail = `ControlEvent 运行态：enabled=${rc.enabled} backlog=${rc.backlog_depth || 0} dropped=${rc.dropped || 0} replayed=${rc.replayed || 0} hot_updates=${hotN}`;
      if (rcLabel) rcBadge = `<span class="dw-ctrl-badge" title="${esc(rcDetail)}">${esc(rcLabel)}</span>`;
    }
    // v25.0 V13：AI/人只填配置，角色由性质自动确定；画布以推导角色为准，配置 role 仅作未推导前回退
    const roleText = (pr && pr.role) || b.role || '统一体';
    const portCount = inp.length + outp.length, valenceOk = !pr || Number(pr.valence) === portCount;
    let htm = `<div class="dw-node ${st.dot} ${n.draft ? 'draft' : ''} ${dis ? 'disabled' : ''} ${(lv && !lv.ok) ? 'has-live-issue' : ''} ${pr ? (pr.stability ? 'props-stable' : 'props-unstable') : ''} ${valenceOk ? '' : 'valence-mismatch'} ${activeId === n.id ? 'active' : ''} ${multiSelected.has(n.id) ? 'multi-selected' : ''} ${co ? 'collapsed' : ''}" data-node-id="${esc(n.id)}" data-draft="${n.draft ? 1 : 0}" data-fn="${esc(b.fn || '')}" data-role="${esc(roleText)}" data-derived-role="${esc((pr && pr.role) || '')}" data-valence="${pr ? esc(String(pr.valence)) : ''}" data-port-count="${portCount}" data-valence-ok="${pr ? (valenceOk ? '1' : '0') : ''}" style="left:${n.x}px;top:${n.y}px;width:${NODE_W}px;height:${h}px">`;
    htm += `<div class="dw-head" title="拖拽移动 · 单击选中 · 双击折叠 · 右键更多"><div><div class="dw-title">${esc(n.id)}</div><div class="dw-sub">${esc(roleText)} · ${esc(b.fn || '—')}</div></div><span class="dw-badge ${badge.cls}">${badge.label}</span>${liveBadge}${rcBadge}</div>`;
    if (propBadge) htm += `<div class="dw-props-row">${propBadge}</div>`;
    if (!inp.length) htm += `<div class="dw-prow in" style="top:${PORT_Y0 - 9}px;color:#52647e">○ 无输入</div>`;
    inp.forEach((s, i) => {
      htm += `<div class="dw-prow in" style="top:${PORT_Y0 - 9 + i * PORT_STEP}px" title="输入端口 ${esc(s)}"><span class="dw-socket in" data-node="${esc(n.id)}" data-kind="in" data-stream="${esc(s)}"></span><span class="dw-plabel">${esc(s)}</span></div>`;
    });
    if (!outp.length) htm += `<div class="dw-prow out" style="top:${PORT_Y0 - 9}px;color:#52647e">无输出 ●</div>`;
    outp.forEach((s, i) => {
      htm += `<div class="dw-prow out" style="top:${PORT_Y0 - 9 + i * PORT_STEP}px" title="输出端口 ${esc(s)}（按住拖动到目标输入端口）"><span class="dw-plabel">${esc(s)}</span><span class="dw-socket out" data-node="${esc(n.id)}" data-kind="out" data-stream="${esc(s)}"></span></div>`;
    });
    const stSchema = (b.state && b.state.schema) || ((b.state && b.state.fields) ? (b.state.fields || []).join(',') : '—');
    const ver = (b.state && b.state.version) || '';
    const kids = (b.children || []).length;
    htm += `<div class="dw-state" title="state ${esc(stSchema)}">state ${esc(stSchema)}${ver ? ' v' + esc(ver) : ''} · in ${inp.length}/out ${outp.length}${kids ? ' · 子体 ' + kids : ''}</div></div>`;
    return htm;
  }
  function renderNodes() {
    nodesEl.innerHTML = nodes.map(nodeHtml).join('');
    updateArmClass();
  }
  function portPoint(node, kind, stream) {
    if (collapsed.has(node.id)) return { x: kind === 'out' ? node.x + NODE_W : node.x, y: node.y + 26 };
    const arr = streamsOf(node.body, kind === 'in' ? 'subscribe' : 'produce');
    let idx = arr.indexOf(stream);
    if (idx < 0) idx = 0;
    return { x: kind === 'out' ? node.x + NODE_W : node.x, y: node.y + PORT_Y0 + idx * PORT_STEP };
  }
  function pathD(a, b) {
    const dx = Math.max(42, Math.abs(b.x - a.x) * 0.45);
    return `M ${a.x.toFixed(1)} ${a.y.toFixed(1)} C ${(a.x + dx).toFixed(1)} ${a.y.toFixed(1)}, ${(b.x - dx).toFixed(1)} ${b.y.toFixed(1)}, ${b.x.toFixed(1)} ${b.y.toFixed(1)}`;
  }
  function renderEdges() {
    const byId = new Map(nodes.map((n) => [n.id, n]));
    const producer = new Map();
    nodes.forEach((n) => streamsOf(n.body, 'produce').forEach((s) => { if (!producer.has(s)) producer.set(s, []); producer.get(s).push(n); }));
    const list = [], seen = new Set();
    nodes.forEach((n) => {
      streamsOf(n.body, 'subscribe').forEach((s) => {
        const ps = producer.get(s) || [];
        if (!ps.length) {
          const k = 'ext|' + s + '|' + n.id;
          if (!seen.has(k)) { seen.add(k); list.push({ from: null, to: n.id, stream: s, external: true, broken: !(((wbState && wbState.streams) || []).some((x) => x.name === s)) }); }
        } else {
          ps.forEach((p) => {
            if (p.id === n.id) return;
            const k = p.id + '|' + n.id + '|' + s;
            if (!seen.has(k)) { seen.add(k); list.push({ from: p.id, to: n.id, stream: s }); }
          });
        }
      });
    });
    (layout.edges || []).forEach((e) => {
      if (!e || !e.from || !e.to || !byId.has(e.from) || !byId.has(e.to)) return;
      const k = e.from + '|' + e.to + '|' + (e.stream || '');
      if (!seen.has(k)) { seen.add(k); list.push({ from: e.from, to: e.to, stream: e.stream || '' }); }
    });
    edges = list;
    const bondMap = {};
    (((liveChemistry || (wbState && wbState.chemistry)) || {}).bonds || []).forEach((bd) => { bondMap[bd.from + '|' + bd.to + '|' + bd.stream] = bd; });
    let htm = '<defs><marker id="dw-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 1L9 5L0 9z" fill="#5b8def"/></marker><marker id="dw-arrow-red" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 1L9 5L0 9z" fill="#e74c3c"/></marker><marker id="dw-arrow-green" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 1L9 5L0 9z" fill="#4cc38a"/></marker></defs>';
    list.forEach((e, i) => {
      const toN = byId.get(e.to); if (!toN) return;
      const b = portPoint(toN, 'in', e.stream);
      let a, marker = 'dw-arrow', cls = '';
      if (e.from && byId.has(e.from)) { a = portPoint(byId.get(e.from), 'out', e.stream); }
      else { a = { x: toN.x - 58, y: b.y }; cls = e.broken ? 'broken' : 'external'; marker = e.broken ? 'dw-arrow-red' : 'dw-arrow-green'; }
      const bd = e.from ? bondMap[e.from + '|' + e.to + '|' + e.stream] : null;
      const btype = bd ? bd.type : '';
      if (btype) cls += ' bond-' + ({ '共价键': 'covalent', '离子键': 'ionic', '金属键': 'metallic', '氢键': 'hydrogen', '配位键': 'coordinate' }[btype] || 'ionic');
      const d = pathD(a, b);
      htm += `<path class="dw-edge-line ${cls}" data-edge="${i}" data-from="${esc(e.from || 'external')}" data-to="${esc(e.to)}" data-stream="${esc(e.stream)}" data-bond="${esc(btype)}" d="${d}" marker-end="url(#${marker})"><title>${esc((e.from || '外部') + ' → ' + e.to + ' · ' + e.stream + (btype ? ' · ' + btype + '（v20 化学键）' : ''))}</title></path>`;
      const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2 - 4;
      htm += `<text class="dw-edge-label" x="${mx.toFixed(1)}" y="${my.toFixed(1)}" text-anchor="middle">${esc(String(e.stream).slice(0, 28))}</text>`;
    });
    if (wiring) htm += `<path class="dw-edge-temp" d="${pathD(wiring.start, wiring.cur)}" />`;
    svg.innerHTML = htm;
  }
  function renderGroups() {
    groupsEl.innerHTML = (layout.resources.groups || []).map((g) =>
      `<div class="dw-group" data-group="${esc(g.name)}" style="left:${g.x || 60}px;top:${g.y || 60}px;width:${g.w || 300}px;height:${g.h || 200}px"><span>${esc(g.name || '分组')}</span></div>`).join('');
  }
  function renderNotes() {
    notesEl.innerHTML = (layout.resources.notes || []).map((nt, i) =>
      `<div class="dw-note" data-note-index="${i}" style="left:${nt.x || 120}px;top:${nt.y || 120}px"><b>便签 · 双击编辑</b>${esc(nt.text || '')}</div>`).join('');
  }
  function updateArmClass() {
    document.querySelectorAll('.dw-socket.armed').forEach((el) => el.classList.remove('armed'));
    if (armedOut) {
      const el = document.querySelector(`.dw-socket.out[data-node="${cssEsc(armedOut.from)}"][data-stream="${cssEsc(armedOut.stream)}"]`);
      if (el) el.classList.add('armed');
    }
  }
  function cssEsc(s) { return (window.CSS && CSS.escape) ? CSS.escape(String(s)) : String(s).replace(/["\\]/g, '\\$&'); }

  // ------------------------------------------------------------ 状态 / 资源库
  function renderResources() {
    const anchor = $('dw-res-anchor'); if (!anchor) return;
    const r = layout.resources;
    let htm = '<h4>设计资源（拖入画布）</h4><div id="dw-res-list">';
    htm += '<div class="dw-res-section">模板</div><div class="dw-res" draggable="true" data-res-kind="template" data-res-name="rolling_indicator">滚动指标统一体（SMA/RSI/EMA）</div>';
    htm += '<div class="dw-res-section">事件字典 ' + r.events.length + '</div>';
    r.events.forEach((e) => { htm += `<div class="dw-res" draggable="true" data-res-kind="event" data-res-name="${esc(e.name)}" data-res-json="${esc(encodeURIComponent(JSON.stringify(e)))}">事件 · ${esc(e.name)}${e.payload ? ' · ' + esc(String(e.payload).slice(0, 18)) : ''}</div>`; });
    htm += '<div class="dw-res-section">流契约 ' + r.streams.length + '</div>';
    r.streams.forEach((s) => { htm += `<div class="dw-res" draggable="true" data-res-kind="stream" data-res-name="${esc(s.name)}" data-res-json="${esc(encodeURIComponent(JSON.stringify(s)))}">流 · ${esc(s.name)}</div>`; });
    htm += '<div class="dw-res-section">函数 / 表达式 ' + r.functions.length + '</div>';
    r.functions.forEach((f) => { htm += `<div class="dw-res" draggable="true" data-res-kind="function" data-res-name="${esc(f.name)}" data-res-json="${esc(encodeURIComponent(JSON.stringify(f)))}">fn · ${esc(f.name)} = ${esc(f.expression || '')}</div>`; });
    htm += '<div class="dw-res-section">分组 / 便签</div>';
    r.groups.forEach((g) => { htm += `<div class="dw-res" draggable="true" data-res-kind="group" data-res-name="${esc(g.name)}" data-res-json="${esc(encodeURIComponent(JSON.stringify(g)))}">分组 · ${esc(g.name)}</div>`; });
    r.notes.forEach((nt, i) => { htm += `<div class="dw-res" draggable="true" data-res-kind="note" data-res-name="note${i}" data-res-json="${esc(encodeURIComponent(JSON.stringify(nt)))}">便签 · ${esc(String(nt.text || '').slice(0, 20))}</div>`; });
    htm += '<div class="dw-res-section">层 / 泳道 ' + layout.layers.length + '</div>';
    layout.layers.forEach((l) => {
      const name = typeof l === 'string' ? l : l.name;
      htm += `<div class="dw-res" data-res-kind="layer" data-res-name="${esc(name)}" style="cursor:default">层 · ${esc(name)} <span class="dw-del-layer" data-layer="${esc(name)}" title="删除层（不改语义）" style="float:right;color:#e74c3c;cursor:pointer">×</span></div>`;
    });
    htm += '</div>';
    anchor.innerHTML = htm;
  }
  function renderStatus() {
    if (!statusEl) return;
    const st = wbState || {}, ds = wbDesigner || {};
    const ok = wbState && wbState.pure_config_ready;
    const modeLabel = { design: '设计', validate: '校验', generate: '生成', test: '测试', review: '审查', publish: '发布', observe: '观测（只读）' }[mode] || mode;
    const counts = `体 ${nodes.length}（草稿 ${drafts.size}）· 连线 ${edges.length} · 层 ${layout.layers.length} · 模式 ${modeLabel}`;
    statusEl.innerHTML = `<span class="${ok ? 'st-ok' : 'st-bad'}">${ok ? '● 可执行产物齐全' : '● 缺少可执行产物'}</span><span>${esc(counts)}</span><span>${activeId ? '选中: ' + esc(activeId) : '未选中'}</span><span>${esc((st.streams || []).length + ' 流契约 · ' + ((st.events || []).length) + ' 事件')}</span><span>${layout.layout || 'free'} 布局</span>`;
    const mini = $('dw-mini-status'); if (mini) mini.textContent = `${nodes.length} 体 · ${edges.length} 边 · ${layout.layers.length} 层`;
    const lbl = $('wb-active-label'); if (lbl) lbl.textContent = activeId ? activeId + (drafts.has(activeId) ? '（草稿）' : '') : '未选择统一体';
    if (emptyHint) emptyHint.classList.toggle('show', nodes.length === 0);
  }
  function renderAll() {
    if (!wbState) return;
    layout = normLayout(layout);
    composeNodes();
    renderNodes(); renderGroups(); renderNotes(); renderEdges(); renderResources(); renderStatus(); updateBatchTools(); syncLayoutControls(); applyTransform();
  }
  function syncLayoutControls() {
    const sel = $('dw-layout-kind');
    if (sel) sel.value = LAYOUT_KINDS.includes(layout.layout) ? layout.layout : 'free';
    const undo = $('dw-layout-undo'), redo = $('dw-layout-redo');
    if (undo) undo.disabled = layoutPast.length === 0;
    if (redo) redo.disabled = layoutFuture.length === 0;
  }
  function updateBatchTools() {
    const valid = new Set(nodes.map((n) => n.id));
    [...multiSelected].forEach((id) => { if (!valid.has(id)) multiSelected.delete(id); });
    const box = $('dw-batch-tools');
    if (box) box.hidden = multiSelected.size < 2;
    const cnt = $('dw-batch-count');
    if (cnt) cnt.textContent = '已选 ' + multiSelected.size;
  }
  function renderSelection() {
    document.querySelectorAll('.dw-node').forEach((el) => {
      const id = el.dataset.nodeId;
      el.classList.toggle('active', id === activeId);
      el.classList.toggle('multi-selected', multiSelected.has(id));
    });
    updateBatchTools();
    renderStatus();
  }

  // ------------------------------------------------------------ 持久化
  function positionsSnapshot() {
    const p = {};
    nodes.forEach((n) => { p[n.id] = { x: Math.round(n.x), y: Math.round(n.y) }; });
    drafts.forEach((d, k) => { p[k] = { x: Math.round(d.x), y: Math.round(d.y) }; });
    Object.keys(posCache).forEach((k) => { if (!p[k]) p[k] = { x: Math.round(posCache[k].x), y: Math.round(posCache[k].y) }; });
    return p;
  }
  function queueLayout(patch) {
    const writeSeq = ++layoutWriteSeq;
    saveChain = saveChain.then(async () => {
      const r = await postJson('/api/workbench/layout', patch);
      // R98 根因：旧响应晚到不得回写覆盖较新的本地 layout（例如 disable/undo 后的状态）
      if (r && r.ok && writeSeq === layoutWriteSeq) { layout = normLayout(r); syncLayoutControls(); }
      return r;
    }).catch((e) => ({ ok: false, detail: String(e) }));
    return saveChain;
  }
  function savePositions() {
    clearTimeout(posTimer);
    posTimer = setTimeout(() => { queueLayout({ positions: positionsSnapshot() }); }, 120);
  }
  function saveResources() {
    clearTimeout(resTimer);
    resTimer = setTimeout(() => { queueLayout({ resources: clone(layout.resources) }); }, 80);
  }
  function applyLocalPositions() {
    const p = positionsSnapshot();
    Object.assign(layout.positions, p);
  }

  // ------------------------------------------------------------ 节点操作
  function toggleMultiSelect(id) {
    if (!id) return;
    if (multiSelected.has(id)) multiSelected.delete(id); else multiSelected.add(id);
    if (multiSelected.size) activeId = id;
    renderSelection();
    if (window.__wbSelect && id && multiSelected.has(id)) window.__wbSelect(id);
  }
  function selectNode(id, loadForm, additive) {
    if (additive && id) { toggleMultiSelect(id); return; }
    if (id && multiSelected.has(id) && multiSelected.size > 1) {
      // 点已多选成员不塌缩，保持可整体拖动/批量操作
      activeId = id; renderSelection();
      if (loadForm && window.__wbSelect) window.__wbSelect(id);
      return;
    }
    multiSelected = new Set(id ? [id] : []);
    activeId = id || null;
    renderSelection();
    if (id && loadForm && window.__wbSelect) window.__wbSelect(id);
  }
  function createDraft(body, stream, pos) {
    pushHistory();
    body = clone(body || { id: 'blank.op' });
    const act = activeIds();
    let id = String(body.id || 'blank.op');
    if (body.id === 'blank.op' || act.has(id) || drafts.has(id)) {
      if (body.id === 'blank.op') id = uniqueDraftId('blank.op');
      else if (act.has(id) || drafts.has(id)) id = uniqueDraftId(id + '.copy');
    }
    body.id = id;
    if (!body.role) body.role = '自定义统一体';
    const c = pos ? { x: pos.x, y: pos.y } : (() => { const w = visibleCenterWorld(); return { x: Math.round(w.x - NODE_W / 2), y: Math.round(w.y - 60) }; })();
    // 避免与已有卡片重叠：围绕落点搜索空位
    const hNew = nodeHeight({ id, body });
    const occ = nodes.map((n) => ({ x: n.x, y: n.y, h: nodeHeight(n) })).concat([...drafts.values()].map((d) => ({ x: d.x, y: d.y, h: nodeHeight({ id, body: d.body }) })));
    const clash = (x, y) => occ.some((o) => x < o.x + NODE_W + 26 && x + NODE_W + 26 > o.x && y < o.y + o.h + 22 && y + hNew + 22 > o.y);
    let x = Math.round(c.x), y = Math.round(c.y), found = !clash(x, y);
    for (let ring = 1; ring < 14 && !found; ring++) {
      const cand = [[292 * ring, 0], [-292 * ring, 0], [0, 210 * ring], [0, -210 * ring], [292 * ring, 210 * ring], [-292 * ring, 210 * ring], [292 * ring, -210 * ring], [-292 * ring, -210 * ring]];
      for (const [dx, dy] of cand) { const nx = Math.round(c.x + dx), ny = Math.round(c.y + dy); if (!clash(nx, ny)) { x = nx; y = ny; found = true; break; } }
    }
    drafts.set(id, { body, stream: stream || null, x, y });
    posCache[id] = { x, y };
    activeId = id;
    if (window.__wbLoadBody) window.__wbLoadBody(body, stream || null);
    renderAll();
    savePositions();
    tip('已创建统一体草稿 ' + id + '：在右侧检查器填写配置，然后校验 → 测试 → 保存/发布', 'ok');
    return id;
  }
  function uniqueTemplateBody(tag) {
    let n = ++uidSeq, id = tag === 'op' ? 'user.op.' + n : 'user.op.' + tag + n;
    while (activeIds().has(id) || drafts.has(id)) { n = ++uidSeq; id = tag === 'op' ? 'user.op.' + n : 'user.op.' + tag + n; }
    const san = sanitize(id), tpl = (wbState && wbState.templates && wbState.templates.rolling_indicator) || {};
    const b = clone(tpl.body || {});
    b.id = id; b.role = '自定义统一体'; b.fn = 'sdk.factor.' + san;
    b.params = { window: 4 };
    b.state = { schema: 'factor.' + san, version: '1.0.0', fields: ['window', 'last', 'count'] };
    b.subscribe = [{ stream: 'market.bars', filter: null, backpressure: 'block' }];
    b.produce = [{ stream: 'factor.' + san, payload: 'snapshot' }];
    b.behavior = { kind: 'rolling_indicator', indicator: 'sma', window: 4, trigger_kind: 'BarEvent', input_field: 'price', output_stream: 'factor.' + san, output_kind: 'FactorEvent', output_field: 'value' };
    b.ui = { title: 'title', role: 'role', fn: 'fn', state: { field: 'state' }, in_port: { field: 'subscribe' }, out_port: { field: 'produce' } };
    b.pos = { x: 0, y: 0, slot: 1 };
    const stream = { name: 'factor.' + san, schema: 'Factor', payloadSemantics: 'snapshot', partitionKey: 'symbol', backpressure: 'block', capacity: 4096 };
    return { body: b, stream };
  }
  async function connectPorts(from, to, stream) {
    if (!from || !to) return false;
    if (from === to) { tip('直接自环必须插入显式延迟统一体（sdk.delay.feedback）', 'bad'); return false; }
    const r = await postJson('/api/workbench/edge', { from, to, stream: stream || undefined });
    if (r && r.ok) {
      tip(`连线成功 ${from} → ${to} · ${(r.edge && r.edge.stream) || stream}` + (r.pending_publish ? '（候选待发布）' : ''), 'ok');
      outPrint(r, true);
      if (window.__wbRefresh) await window.__wbRefresh();
      else { layout.edges = r.edges || layout.edges; renderAll(); }
      return true;
    } else {
      const msg = ((r && r.problems && r.problems[0] && r.problems[0].detail) || (r && r.detail) || '连线被拒绝');
      tip('连线被拒绝: ' + msg, 'bad');
      outPrint(r, false);
      return false;
    }
  }

  // ------------------------------------------------------------ 菜单 / 对话框
  function showMenu(items, clientX, clientY, target, worldPos) {
    const r = stage.getBoundingClientRect();
    menuEl.innerHTML = items.map((it) => it.sep ? '<div class="dw-mi-sep"></div>' : `<div class="dw-mi ${it.danger ? 'danger' : ''}" data-dw-act="${esc(it.act)}">${esc(it.label)}</div>`).join('');
    menuEl.style.display = 'block';
    menuEl._target = target || null; menuEl._world = worldPos || null;
    const mw = 210, mh = Math.min(420, items.length * 28 + 12);
    menuEl.style.left = clamp(clientX - r.left, 4, Math.max(4, r.width - mw - 4)) + 'px';
    menuEl.style.top = clamp(clientY - r.top, 4, Math.max(4, r.height - mh - 4)) + 'px';
  }
  function hideMenu() { menuEl.style.display = 'none'; menuEl._target = null; }
  function askDialog(title, value, placeholder) {
    const dlg = $('dw-dialog'), inp = $('dw-dlg-input');
    return new Promise((resolve) => {
      dlgResolve = resolve;
      $('dw-dlg-title').textContent = title;
      inp.value = value || ''; inp.placeholder = placeholder || '';
      dlg.classList.add('open'); dlg.setAttribute('aria-hidden', 'false');
      setTimeout(() => { inp.focus(); inp.select(); }, 20);
    });
  }
  function closeDialog(val) {
    const dlg = $('dw-dialog'); dlg.classList.remove('open'); dlg.setAttribute('aria-hidden', 'true');
    if (dlgResolve) { const r = dlgResolve; dlgResolve = null; r(val); }
  }
  async function promptText(title, value, placeholder) {
    const r = await askDialog(title, value, placeholder);
    return r === null || r === undefined ? null : String(r).trim();
  }

  function nodeMenu(id, clientX, clientY) {
    const isDraft = drafts.has(id);
    const dis = (layout.resources.disabled || []).includes(id);
    const items = [
      { act: 'fold', label: '折叠 fold' }, { act: 'expand', label: '展开 expand' },
      { act: 'promote', label: '提升 promote' }, { act: 'demote', label: '降合 demote' },
      { act: 'insert-child', label: '插入子体' },
      { sep: true },
      { act: 'disable', label: dis ? '启用 enable' : '禁用 disable' },
      { act: 'hot-update', label: '热更新参数/周期 hot_update' },
      { act: 'copy', label: '复制为草稿' },
      { act: 'snapshot', label: '查看生成物/快照' },
      { act: 'problems', label: '查看问题' },
      { sep: true }, { act: 'delete', label: '删除该统一体', danger: true },
    ];
    showMenu(items, clientX, clientY, { kind: 'node', id, isDraft });
  }
  function blankMenu(clientX, clientY, worldPos) {
    showMenu([
      { act: 'new-body', label: '＋ 新建统一体（草稿卡片）' },
      { act: 'new-stream', label: '＋ 新建流契约' },
      { act: 'new-event', label: '＋ 新建事件' },
      { act: 'new-function', label: '＋ 新建函数 / 表达式' },
      { sep: true },
      { act: 'new-group', label: '＋ 新建分组' },
      { act: 'new-layer', label: '＋ 新建层 / 泳道' },
      { act: 'new-note', label: '＋ 新建便签' },
      { sep: true },
      { act: 'fit', label: '适应全部内容' },
      { act: 'layout-grid', label: '自动网格布局' },
    ], clientX, clientY, { kind: 'blank' }, worldPos);
  }
  function showProblemsPanel(id, r) {
    const probs = (r && r.problems) || [];
    const ok = !!(r && r.ok);
    const bc = $('bottom-content');
    if (bc) {
      bc.dataset.tab = 'issues';
      const head = `<div class="issue-head">统一体: ${esc(id)} · 校验结果: ${ok ? '通过' : '未通过'} · 问题数: ${probs.length} · 双击问题行定位到对应检查器字段/画布卡片</div>`;
      const rows = probs.slice(0, 20).map((p, i) => {
        const key = (window.__wbProblemFieldKey && window.__wbProblemFieldKey(p)) || 'id';
        const sug = (window.__wbSuggestionForProblem && window.__wbSuggestionForProblem(p)) || '按规则提示修正对应字段后重新校验';
        return `<div class="issue-row" data-idx="${i}" data-field-key="${esc(key)}" data-rule="${esc(p.rule || '')}" title="双击定位到对应字段/画布卡片"><div class="issue-line"><span class="issue-idx">${i + 1}</span><span class="issue-rule">${esc(p.rule || '?')}</span> ${esc(p.where || '')} · ${esc(p.detail || '')}</div><div class="issue-suggest">建议：${esc(sug)}</div></div>`;
      }).join('');
      const warn = ((r && r.warnings) || []).slice(0, 8).map((w, i) => `<div class="issue-warn">warning ${i + 1}: ${esc(w)}</div>`).join('');
      bc.innerHTML = head + (rows || '<div class="issue-ok">校验通过：0 问题</div>') + warn;
      bc.querySelectorAll('.issue-row').forEach((row) => {
        row.ondblclick = (ev) => {
          ev.preventDefault(); row.classList.add('located');
          window.dispatchEvent(new CustomEvent('wb:locate-issue', { detail: { id, problem: probs[Number(row.dataset.idx)] || {} } }));
        };
      });
    }
    document.body.classList.remove('bottom-collapsed');
    document.querySelectorAll('#bottom-panel button[data-tab]').forEach((b) => b.classList.toggle('active', b.dataset.tab === 'issues'));
    return { ok, problems: probs };
  }
  async function insertChildTo(id) {
    const n = nodes.find((x) => x.id === id); if (!n) return;
    const childId = (await promptText('插入子体到 ' + id + '（内聚，不画流线）', 'child.' + sanitize(id), '子体 id（唯一）')) || '';
    if (!childId) return;
    if (!/^[A-Za-z0-9_.-]+$/.test(childId) || activeIds().has(childId) || drafts.has(childId)) { tip('子体 id 非法或已存在: ' + childId, 'bad'); return; }
    const before = canvasSnapshot();
    const leaf = (((wbState && wbState.bodies) || []).find((b) => b.id === 'materializer.record') || ((wbState && wbState.bodies) || []).find((b) => b.raw && !((b.raw.children || []).length)));
    const tpl = (wbState && wbState.templates && wbState.templates.rolling_indicator && wbState.templates.rolling_indicator.body) || {};
    const base = clone((leaf && leaf.raw) || tpl || {});
    base.id = childId; base.role = '内聚子体 · ' + id; base.version = base.version || '1.0.0';
    base.pos = { x: 0, y: 0, slot: 1 }; base.children = [];
    const addTo = (body) => { body.children = Array.isArray(body.children) ? body.children : []; body.children.push(clone(base)); body.ui = (body.ui && typeof body.ui === 'object') ? body.ui : {}; body.ui.children = { field: 'children' }; };
    if (n.draft) {
      const d = drafts.get(id); if (!d) return;
      recordHistory(before);
      const body = clone(d.body || {}); addTo(body); d.body = body; n.body = body;
      renderAll(); savePositions();
      tip('已插入子体 ' + childId + ' → ' + id + '（草稿内聚）', 'ok');
      return;
    }
    const entry = ((wbState && wbState.bodies) || []).find((b) => b.id === id);
    if (!entry || !entry.raw) { tip('缺少 ' + id + ' 的原始配置，无法插入子体', 'bad'); return; }
    const body = clone(entry.raw); addTo(body);
    const r = await postJson('/api/workbench/definitions', { action: 'updateDefinition', payload: { body, reason: '画布右键插入子体 ' + childId } });
    if (r && r.ok) {
      recordHistory(before);
      outPrint(r, true);
      tip('已插入子体 ' + childId + ' → ' + id + '（候选待审查发布）', 'ok');
      if (window.__wbRefresh) await window.__wbRefresh();
      renderAll();
    } else {
      outPrint(r, false);
      tip('插入子体被拒绝: ' + (((r && r.problems && r.problems[0] && r.problems[0].detail) || '')), 'bad');
    }
  }
  async function handleMenuAction(act, target, worldPos) {
    if (act === 'new-body') {
      pendingCreatePos = worldPos || null;
      const btn = $('wb-new-blank'); if (btn) btn.click();
      return;
    }
    if (act === 'new-stream') {
      const name = await promptText('新建流契约', 'stream.user_' + (++uidSeq), '流名称（如 factor.my_signal）');
      if (!name) return;
      if (layout.resources.streams.some((s) => s.name === name) || ((wbState && wbState.streams) || []).some((s) => s.name === name)) { tip('流已存在: ' + name, 'bad'); return; }
      pushHistory();
      layout.resources.streams.push({ name, schema: 'Factor', payloadSemantics: 'snapshot', partitionKey: 'symbol', backpressure: 'block', capacity: 4096, draft: true });
      saveResources(); renderAll(); tip('已创建流契约 ' + name + '（可拖入画布创建统一体）', 'ok'); return;
    }
    if (act === 'new-event') {
      const name = await promptText('新建事件', 'event.user_' + (++uidSeq), '事件名称（如 BarEvent）');
      if (!name) return;
      pushHistory();
      layout.resources.events.push({ name, payload: '{}', draft: true });
      saveResources(); renderAll(); tip('已创建事件 ' + name, 'ok'); return;
    }
    if (act === 'new-function') {
      const name = await promptText('新建函数', 'fn.user_' + (++uidSeq), '函数名（如 fma）');
      if (!name) return;
      const expr = await promptText('函数表达式', 'round(window * 1.5, 2)', '如 round(window*1.5,2)');
      if (expr === null) return;
      pushHistory();
      layout.resources.functions.push({ name, expression: expr || '', draft: true });
      saveResources(); renderAll(); tip('已创建函数 ' + name + ' = ' + (expr || ''), 'ok'); return;
    }
    if (act === 'new-group') {
      const name = await promptText('新建分组', '分组 ' + (++uidSeq), '分组名称');
      if (!name) return;
      const p = worldPos || visibleCenterWorld();
      pushHistory();
      layout.resources.groups.push({ name, x: Math.round((p.x || 60) - 40), y: Math.round((p.y || 60) - 30), w: 340, h: 240 });
      saveResources(); renderAll(); tip('已创建分组 ' + name, 'ok'); return;
    }
    if (act === 'new-layer') {
      const name = await promptText('新建层 / 泳道', '层 ' + (++uidSeq), '层/泳道名称（删除不改语义）');
      if (!name) return;
      const beforeLayer = canvasSnapshot();
      const r = await postJson('/api/workbench/layout', { action: 'add_layer', name });
      if (r && r.ok) { recordHistory(beforeLayer); layout = normLayout(r); renderAll(); if (window.__wbRefresh) window.__wbRefresh(); tip('已创建层 ' + name, 'ok'); }
      else { tip('创建层失败', 'bad'); }
      return;
    }
    if (act === 'new-note') {
      const text = await promptText('新建便签', '', '便签内容');
      if (!text) return;
      const p = worldPos || visibleCenterWorld();
      pushHistory();
      layout.resources.notes.push({ text, x: Math.round(p.x || 120), y: Math.round(p.y || 120) });
      saveResources(); renderAll(); tip('已创建便签', 'ok'); return;
    }
    if (act === 'fit') { fit(); return; }
    if (act === 'layout-grid') { applyAutoLayout('grid'); return; }
    if (!target || target.kind !== 'node') return;
    const id = target.id;
    if (act === 'fold' || act === 'expand' || act === 'promote' || act === 'demote') {
      if (act === 'fold' || act === 'expand') { pushHistory(); if (act === 'fold') collapsed.add(id); else collapsed.delete(id); renderAll(); }
      const reason = await promptText('重构操作 ' + act, '画布重构: ' + act, '重构理由（必填）');
      if (!reason) { tip('已取消（未提交重构记录）', ''); return; }
      const r = await postJson('/api/workbench/refactor', { id, op: act, reason });
      if (r && r.ok) { tip('重构记录已提交: ' + act + ' ' + id, 'ok'); outPrint(r, true); if (window.__wbRefresh) window.__wbRefresh(); }
      else { tip('重构被拒绝: ' + (((r && r.problems && r.problems[0] && r.problems[0].detail) || '')), 'bad'); outPrint(r, false); }
      return;
    }
    if (act === 'disable') {
      const willDisable = (layout.resources.disabled || []).indexOf(id) < 0;
      const beforeSnap = canvasSnapshot();
      const r = await postJson('/api/workbench/control', { action: willDisable ? 'disable' : 'enable', id, reason: '画布右键运行期控制' });
      if (!r || r.ok === false) {
        const why = ((r && r.problems && r.problems[0] && r.problems[0].detail) || (r && r.detail) || '运行期控制被拒绝');
        tip('运行期控制失败: ' + why, 'bad'); outPrint(r, false); return;
      }
      // 控制响应返回后重新读取 layout.resources，禁止复用 await 前的旧数组引用（R98 根因）
      const curRes = layout.resources || (layout.resources = {});
      const curArr = Array.isArray(curRes.disabled) ? curRes.disabled : (curRes.disabled = []);
      if (willDisable) { if (curArr.indexOf(id) < 0) curArr.push(id); }
      else { const ix = curArr.indexOf(id); if (ix >= 0) curArr.splice(ix, 1); }
      recordHistory(beforeSnap);
      rememberRuntimeControl(id, r);
      clearTimeout(posTimer); clearTimeout(resTimer);
      queueLayout({ positions: positionsSnapshot(), resources: clone(layout.resources) });
      renderAll();
      if (willDisable && r.runtime !== false) scheduleRuntimeRefresh(id, 900);
      const extra = r.runtime === false ? '（未发布候选，仅画布）' : (willDisable ? ' · 积压 ' + (r.backlog_depth || 0) : ' · 回放 ' + (r.replayed || 0) + ' 条积压');
      outPrint(r, true);
      tip((willDisable ? '已禁用（运行态+画布） ' : '已启用（运行态+画布） ') + id + extra, 'ok');
      return;
    }
    if (act === 'hot-update') {
      const n = nodes.find((x) => x.id === id);
      const rawBody = (n && (n.body || {})) || {};
      const timerNow = {};
      ((rawBody.timer && rawBody.timer.specs) || rawBody.timer || []).forEach((t) => { if (t && t.kind) timerNow[t.kind] = t.interval; });
      const suggested = JSON.stringify({ params: clone(rawBody.params || {}), timer: timerNow });
      const raw = await promptText('热更新参数/定时周期 JSON（params 对象 / timer {kind: interval}）', suggested, '{"params":{"window":10},"timer":{"pull_bars":2}}');
      if (!raw) { tip('已取消热更新', ''); return; }
      let obj;
      try { obj = JSON.parse(raw); } catch (e) { tip('热更新 JSON 解析失败: ' + e.message, 'bad'); return; }
      if (!obj || typeof obj !== 'object' || Array.isArray(obj)) { tip('热更新内容必须是 JSON 对象', 'bad'); return; }
      const hasEnvelope = Object.prototype.hasOwnProperty.call(obj, 'params') || Object.prototype.hasOwnProperty.call(obj, 'timer');
      const payload = { action: 'hot_update', id, params: hasEnvelope ? (obj.params || {}) : obj, reason: '画布右键热更新' };
      if (hasEnvelope && obj.timer && typeof obj.timer === 'object') payload.timer = obj.timer;
      const r = await postJson('/api/workbench/control', payload);
      if (!r || r.ok === false) {
        const why = ((r && r.problems && r.problems[0] && r.problems[0].detail) || (r && r.detail) || '热更新被拒绝');
        outPrint(r, false); tip('热更新失败: ' + why, 'bad'); return;
      }
      // 开发即可视化：运行期热更新成功后，本地画布卡片立即反映真实生效参数/周期（renderAll 从 wbState 重建节点）
      const hn = nodes.find((x) => x.id === id);
      const he = ((wbState && wbState.bodies) || []).find((b) => b.id === id);
      [hn && hn.body, he && (he.raw || he)].filter(Boolean).forEach((hb) => {
        if (r.applied === true) hb.params = Object.assign({}, hb.params || {}, r.params || payload.params || {});
        if (r.timer_applied === true && payload.timer) {
          const specs = (hb.timer && hb.timer.specs) || hb.timer || [];
          specs.forEach((t) => { if (t && Object.prototype.hasOwnProperty.call(payload.timer, t.kind)) t.interval = payload.timer[t.kind]; });
        }
      });
      if (he && r.applied === true) he.params = Object.assign({}, he.params || {}, r.params || payload.params || {});
      rememberRuntimeControl(id, r);
      renderAll(); outPrint(r, true);
      tip(`已热更新 ${id} · 参数生效=${r.applied === true} 周期生效=${r.timer_applied === true}`, 'ok');
      return;
    }
    if (act === 'problems') {
      const n = nodes.find((x) => x.id === id); if (!n) return;
      const entry = ((wbState && wbState.bodies) || []).find((b) => b.id === id);
      const raw = clone(n.draft ? (n.body || {}) : ((entry && entry.raw) || n.body || {}));
      const r = await postJson('/api/workbench/definitions', { action: 'validateDefinition', payload: { body: raw, streams: (wbState && wbState.streams) || [] } });
      const res = showProblemsPanel(id, r);
      outPrint(r, res.ok);
      tip((res.ok ? '校验通过: ' : '发现问题: ') + id + ' · ' + res.problems.length + ' 项', res.ok ? 'ok' : 'bad');
      return;
    }
    if (act === 'insert-child') { await insertChildTo(id); return; }
    if (act === 'copy') {
      const n = nodes.find((x) => x.id === id); if (!n) return;
      const { body, stream } = uniqueTemplateBody('copy');
      body.role = n.body.role || body.role; body.fn = n.body.fn || body.fn;
      // 保留原参数/订阅/产出但改成唯一 id/流/schema，避免与原体冲突
      body.params = clone(n.body.params || body.params); body.behavior = clone(n.body.behavior || body.behavior);
      if (body.behavior) body.behavior.output_stream = stream.name;
      body.subscribe = clone(n.body.subscribe || body.subscribe);
      body.produce = [{ stream: stream.name, payload: 'snapshot' }];
      createDraft(body, stream, { x: n.x + 36, y: n.y + 34 });
      return;
    }
    if (act === 'snapshot') {
      const r = await postJson('/api/workbench/artifact', { id });
      if (r && r.ok) { outPrint({ ok: true, id, hash: r.hash, readonly: r.readonly, head: String(r.code || '').slice(0, 240) }, true); tip('已读取生成物快照 ' + id + ' · hash ' + String(r.hash || '').slice(0, 12), 'ok'); }
      else { outPrint(r, false); tip('该统一体尚无生成物快照（未完成）', 'bad'); }
      return;
    }
    if (act === 'delete') {
      const n = nodes.find((x) => x.id === id);
      if (target.isDraft) {
        pushHistory();
        drafts.delete(id); delete posCache[id]; collapsed.delete(id);
        multiSelected.delete(id);
        if (activeId === id) activeId = null;
        savePositions(); renderAll(); tip('已删除草稿 ' + id, 'ok'); return;
      }
      const ok = await askDialog('确认删除统一体 ' + id + '？（高风险，会进入定义 API / 审计）', '确认删除 ' + id, '输入「确认删除 ' + id + '」');
      if (ok !== '确认删除 ' + id) { tip('已取消删除', ''); return; }
      const r = await postJson('/api/workbench/definitions', { action: 'deleteDefinition', payload: { id } });
      if (r && r.ok) { tip('删除已提交: ' + id, 'ok'); outPrint(r, true); if (window.__wbRefresh) window.__wbRefresh(); }
      else { tip('删除被拒绝', 'bad'); outPrint(r, false); }
      return;
    }
  }

  // ------------------------------------------------------------ 自动布局 / 布局撤销
  function syncPosCacheFrom(pos) {
    Object.keys(pos || {}).forEach((k) => { if (pos[k] && Number.isFinite(Number(pos[k].x)) && Number.isFinite(Number(pos[k].y))) posCache[k] = { x: Math.round(Number(pos[k].x)), y: Math.round(Number(pos[k].y)) }; });
    drafts.forEach((d, k) => { if (pos && pos[k]) { d.x = Math.round(Number(pos[k].x)); d.y = Math.round(Number(pos[k].y)); } });
  }
  function applyLayoutSnapshot(kind, pos) {
    layout.layout = LAYOUT_KINDS.includes(kind) ? kind : 'free';
    layout.positions = clone(pos || {});
    if (drafts.size && layout.positions) drafts.forEach((d, k) => { if (layout.positions[k]) { d.x = layout.positions[k].x; d.y = layout.positions[k].y; } });
    syncPosCacheFrom(layout.positions);
    renderAll();
    fit();
    syncLayoutControls();
  }
  async function persistLayoutKind(kind, pos) {
    clearTimeout(posTimer);
    const r = await queueLayout({ layout: kind, positions: pos });
    return r;
  }
  // ------------------------------------------------------------ 完整画布编辑历史
  function canvasSnapshot() {
    const snapLayout = clone(layout);
    snapLayout.positions = positionsSnapshot();
    return {
      layout: snapLayout,
      drafts: [...drafts.entries()].map(([id, d]) => ({ id, body: clone(d.body || {}), stream: clone(d.stream || null), x: Math.round(d.x), y: Math.round(d.y) })),
      collapsed: [...collapsed],
      activeId,
      multiSelected: [...multiSelected],
    };
  }
  function recordHistory(snap) {
    layoutPast.push(snap || canvasSnapshot());
    if (layoutPast.length > 50) layoutPast.shift();
    layoutFuture.length = 0;
    syncLayoutControls();
  }
  function pushHistory() { recordHistory(canvasSnapshot()); }
  function rememberRuntimeControl(id, r) {
    if (!r || r.ok !== true) return;
    clearTimeout(runtimeTimers[id]);
    const prev = runtimeControl[id] || {};
    runtimeControl[id] = Object.assign({}, prev, { enabled: r.enabled !== false, backlog_depth: Number(r.backlog_depth !== undefined ? r.backlog_depth : (prev.backlog_depth || 0)), dropped: Number(r.dropped !== undefined ? r.dropped : (prev.dropped || 0)), replayed: Number(r.replayed !== undefined ? r.replayed : (prev.replayed || 0)), capacity: r.capacity || prev.capacity || null, hot_updates: Array.isArray(r.hot_updates) ? r.hot_updates : (prev.hot_updates || []) });
  }
  function scheduleRuntimeRefresh(id, ms = 900) {
    clearTimeout(runtimeTimers[id]);
    runtimeTimers[id] = setTimeout(() => { refreshRuntimeControl(id); }, ms);
  }
  async function refreshRuntimeControl(id) {
    try {
      const res = await fetch('/api/workbench/control?id=' + encodeURIComponent(id));
      const j = await res.json();
      if (j && j.ok) {
        rememberRuntimeControl(id, j); renderAll();
        // R97 实机发现：禁用期间真实积压会持续增长，徽标必须周期读取真实运行期而非只在禁用瞬间读一次
        if (j.enabled === false) scheduleRuntimeRefresh(id, 900);
      }
      return j;
    } catch (e) { return null; }
  }
  function queueRuntimeControl(action, id) {
    window.__ctrlChain = (window.__ctrlChain || Promise.resolve()).then(() => postJson('/api/workbench/control', { action, id, reason: '画布历史撤销/重做' })).then((r) => { rememberRuntimeControl(id, r); if (r && r.enabled === false) scheduleRuntimeRefresh(id, 900); renderAll(); return r; }).catch(() => null);
    return window.__ctrlChain;
  }
  function restoreCanvasSnapshot(snap) {
    const ctrlPromises = [];
    layoutWriteSeq += 1; // 使在途旧 /layout 响应失效，避免覆盖本次恢复的本地快照
    const prevDisabled = new Set((layout.resources && layout.resources.disabled) || []);
    layout = normLayout(clone((snap && snap.layout) || {}));
    const nextDisabled = new Set((layout.resources && layout.resources.disabled) || []);
    for (const id of prevDisabled) if (!nextDisabled.has(id)) ctrlPromises.push(queueRuntimeControl('enable', id));
    for (const id of nextDisabled) if (!prevDisabled.has(id)) ctrlPromises.push(queueRuntimeControl('disable', id));
    drafts.clear();
    ((snap && snap.drafts) || []).forEach((d) => {
      if (!d || !d.id) return;
      drafts.set(d.id, { body: clone(d.body || {}), stream: d.stream ? clone(d.stream) : null, x: Math.round(Number(d.x) || 0), y: Math.round(Number(d.y) || 0) });
    });
    collapsed.clear(); ((snap && snap.collapsed) || []).forEach((id) => collapsed.add(id));
    activeId = snap && snap.activeId && (activeIds().has(snap.activeId) || drafts.has(snap.activeId)) ? snap.activeId : null;
    multiSelected = new Set(((snap && snap.multiSelected) || []).filter((id) => activeIds().has(id) || drafts.has(id)));
    Object.keys(posCache).forEach((k) => delete posCache[k]);
    syncPosCacheFrom(layout.positions || {});
    composeNodes(); renderAll(); syncLayoutControls();
    return Promise.all(ctrlPromises);
  }
  async function persistCanvasState() {
    clearTimeout(posTimer); clearTimeout(resTimer);
    return queueLayout({ layout: layout.layout, positions: positionsSnapshot(), resources: clone(layout.resources), edges: clone(layout.edges) });
  }
  async function undoLayout() {
    if (!layoutPast.length) { tip('没有可撤销的画布编辑', ''); return; }
    clearTimeout(posTimer); clearTimeout(resTimer);
    layoutFuture.push(canvasSnapshot());
    const snap = layoutPast.pop();
    await restoreCanvasSnapshot(snap);
    await persistCanvasState();
    tip('已撤销画布编辑 → ' + ({ grid: '网格', tree: '树', ring: '环形', force: '力导向', free: '自由' }[layout.layout] || layout.layout), 'ok');
  }
  async function redoLayout() {
    if (!layoutFuture.length) { tip('没有可重做的画布编辑', ''); return; }
    clearTimeout(posTimer); clearTimeout(resTimer);
    layoutPast.push(canvasSnapshot());
    const snap = layoutFuture.pop();
    await restoreCanvasSnapshot(snap);
    await persistCanvasState();
    tip('已重做画布编辑 → ' + ({ grid: '网格', tree: '树', ring: '环形', force: '力导向', free: '自由' }[layout.layout] || layout.layout), 'ok');
  }
  function applyAutoLayout(kind) {
    if (!LAYOUT_KINDS.includes(kind)) kind = 'free';
    if (!nodes.length) { layout.layout = kind; syncLayoutControls(); return; }
    pushHistory();
    layout.layout = kind;
    if (kind === 'grid') {
      const colY = Array.from({ length: PACK_COLS }, () => PACK_Y0);
      nodes.forEach((n) => {
        let best = 0; for (let c = 1; c < PACK_COLS; c++) if (colY[c] < colY[best]) best = c;
        n.x = PACK_X0 + best * PACK_GAP_X; n.y = colY[best]; colY[best] = n.y + nodeHeight(n) + PACK_GAP_Y;
        posCache[n.id] = { x: n.x, y: n.y };
      });
    } else if (kind === 'tree') {
      // BFS 分层：每个节点只访问一次，环/反馈边不再反复抬高 level 造成 x 爆炸
      const byId = new Map(nodes.map((n) => [n.id, n]));
      const adj = new Map(nodes.map((n) => [n.id, []]));
      const indeg = new Map(nodes.map((n) => [n.id, 0]));
      edges.forEach((e) => { if (e.from && e.to && byId.has(e.from) && byId.has(e.to)) { adj.get(e.from).push(e.to); indeg.set(e.to, (indeg.get(e.to) || 0) + 1); } });
      const level = new Map(), visited = new Set(), queue = [], cycleNodes = new Set();
      nodes.filter((n) => (indeg.get(n.id) || 0) === 0).forEach((n) => { level.set(n.id, 0); visited.add(n.id); queue.push(n.id); });
      for (let q = 0; q < queue.length; q++) {
        const cur = queue[q];
        for (const nb of adj.get(cur) || []) {
          if (visited.has(nb)) { if ((level.get(nb) || 0) <= (level.get(cur) || 0)) cycleNodes.add(nb); continue; }
          visited.add(nb); level.set(nb, (level.get(cur) || 0) + 1); queue.push(nb);
        }
      }
      // 仍有未访问节点：它们处于环/强连通分量，统一放到最后一层，避免进入无界松弛
      nodes.forEach((n) => { if (!visited.has(n.id)) cycleNodes.add(n.id); });
      let maxLevel = 0; level.forEach((v) => { maxLevel = Math.max(maxLevel, v); });
      const cycleLevel = Math.min(maxLevel + 1, Math.max(1, nodes.length - 1));
      cycleNodes.forEach((id) => { visited.add(id); level.set(id, cycleLevel); });
      nodes.forEach((n) => { if (!level.has(n.id)) level.set(n.id, 0); });
      const buckets = new Map();
      nodes.forEach((n) => { const d = level.get(n.id) || 0; if (!buckets.has(d)) buckets.set(d, []); buckets.get(d).push(n); });
      buckets.forEach((arr, d) => arr.forEach((n, i) => { n.x = 70 + d * 310; n.y = 80 + i * 175; posCache[n.id] = { x: n.x, y: n.y }; }));
    } else if (kind === 'ring') {
      const n = nodes.length, cx = 620, cy = 480, rad = Math.max(220, n * 48);
      nodes.forEach((nd, i) => { const a = (Math.PI * 2 * i) / n - Math.PI / 2; nd.x = Math.round(cx + Math.cos(a) * rad - NODE_W / 2); nd.y = Math.round(cy + Math.sin(a) * rad - 60); posCache[nd.id] = { x: nd.x, y: nd.y }; });
    } else if (kind === 'force') {
      const n = nodes.length, cx = 600, cy = 460, rad = 160 + n * 18;
      nodes.forEach((nd, i) => { const a = i * 2.399963; const r = rad * Math.sqrt((i + 1) / n); nd.x = Math.round(cx + Math.cos(a) * r - NODE_W / 2); nd.y = Math.round(cy + Math.sin(a) * r - 50); posCache[nd.id] = { x: nd.x, y: nd.y }; });
    } else {
      nodes.forEach((nd) => { posCache[nd.id] = { x: nd.x, y: nd.y }; });
    }
    drafts.forEach((d, k) => { const nd = nodes.find((n) => n.id === k); if (nd) { d.x = nd.x; d.y = nd.y; } });
    layout.positions = positionsSnapshot();
    renderAll();
    fit();
    syncLayoutControls();
    persistLayoutKind(kind, positionsSnapshot());
    tip('已应用布局: ' + ({ grid: '网格', tree: '树', ring: '环形', force: '力导向', free: '自由' }[kind] || kind), 'ok');
  }

  // ------------------------------------------------------------ 多选批量操作
  function selectedNodes() { return nodes.filter((n) => multiSelected.has(n.id)); }
  function batchFold(expand) {
    const sel = selectedNodes(); if (sel.length < 2) return;
    pushHistory();
    sel.forEach((n) => { if (expand) collapsed.delete(n.id); else collapsed.add(n.id); });
    renderAll();
    tip((expand ? '已批量展开 ' : '已批量折叠 ') + sel.length + ' 个统一体', 'ok');
  }
  function batchAlign() {
    const sel = selectedNodes(); if (sel.length < 2) return;
    pushHistory();
    const minX = Math.min(...sel.map((n) => n.x));
    sel.forEach((n) => { n.x = minX; posCache[n.id] = { x: n.x, y: n.y }; const d = drafts.get(n.id); if (d) d.x = n.x; });
    layout.positions = positionsSnapshot();
    renderAll(); savePositions();
    tip('已对齐 ' + sel.length + ' 个统一体到 x=' + minX, 'ok');
  }
  function batchGroup() {
    const sel = selectedNodes(); if (sel.length < 2) return;
    pushHistory();
    const x0 = Math.min(...sel.map((n) => n.x)) - 24, y0 = Math.min(...sel.map((n) => n.y)) - 32;
    const x1 = Math.max(...sel.map((n) => n.x + NODE_W)) + 24, y1 = Math.max(...sel.map((n) => n.y + nodeHeight(n))) + 24;
    const name = '分组 ' + ((layout.resources.groups || []).length + 1);
    layout.resources.groups.push({ name, x: Math.round(x0), y: Math.round(y0), w: Math.round(x1 - x0), h: Math.round(y1 - y0) });
    saveResources(); renderAll();
    tip('已将 ' + sel.length + ' 个统一体成组为「' + name + '」', 'ok');
  }
  async function applyBatchPatch() {
    const sel = selectedNodes(); if (sel.length < 2) return;
    const raw = await promptText('批量参数/订阅 JSON 补丁', '{"params":{}}', 'JSON 对象，如 {"params":{"window":10},"subscribe":[...]}');
    if (raw === null) return;
    let patch; try { patch = JSON.parse(raw); } catch (e) { tip('批量补丁不是合法 JSON：' + e.message, 'bad'); return; }
    if (!patch || typeof patch !== 'object' || Array.isArray(patch)) { tip('批量补丁必须是 JSON 对象', 'bad'); return; }
    pushHistory();
    const results = [];
    for (const n of sel) {
      if (n.draft) { Object.assign(n.body, clone(patch)); const d = drafts.get(n.id); if (d) d.body = n.body; results.push({ id: n.id, ok: true, draft: true }); continue; }
      const entry = (wbState && wbState.bodies || []).find((b) => b.id === n.id);
      if (!entry || !entry.raw) { results.push({ id: n.id, ok: false, detail: '无 raw 配置' }); continue; }
      const body = clone(entry.raw);
      Object.keys(patch).forEach((k) => {
        if (k === 'params' && patch[k] && typeof patch[k] === 'object' && !Array.isArray(patch[k])) body.params = Object.assign({}, body.params || {}, clone(patch[k]));
        else body[k] = clone(patch[k]);
      });
      const r = await postJson('/api/workbench/definitions', { action: 'updateDefinition', payload: { body, reason: '画布多选批量修改' } });
      results.push({ id: n.id, ok: !!(r && r.ok), pending_publish: !!(r && r.pending_publish), problems: (r && r.problems) || [] });
    }
    if (window.__wbRefresh) await window.__wbRefresh();
    const okCount = results.filter((x) => x.ok).length;
    const pending = results.filter((x) => x.pending_publish).length;
    if (window.__wbPrint) window.__wbPrint({ ok: okCount === results.length, results }, okCount === results.length);
    tip('批量修改完成：' + okCount + '/' + results.length + ' 成功' + (pending ? '（' + pending + ' 项为候选，待审查发布）' : '') + ' · Definition API 事件流', okCount ? 'ok' : 'bad');
  }

  async function batchWireTo(targetId, explicitSources) {
    const all = explicitSources || selectedNodes();
    const sources = all.filter((n) => n.id !== targetId);
    if (!sources.length) return 0;
    let ok = 0, tried = 0;
    for (const src of sources) {
      const outs = streamsOf(src.body, 'produce');
      if (!outs.length) continue;
      tried++;
      const done = await connectPorts(src.id, targetId, outs[0]);
      if (done) ok++;
    }
    tip('多选连线：' + ok + '/' + Math.max(1, tried) + ' 个来源 → ' + targetId, ok ? 'ok' : 'bad');
    return ok;
  }
  async function batchWire() {
    const sel = selectedNodes(); if (sel.length < 2) { tip('多选连线至少需要选中 2 个统一体', 'bad'); return 0; }
    const targetId = (activeId && multiSelected.has(activeId)) ? activeId : sel[sel.length - 1].id;
    return batchWireTo(targetId, sel);
  }

  // ------------------------------------------------------------ 指针交互
  function startWiring(sockEl, ev) {
    const from = sockEl.dataset.node, stream = sockEl.dataset.stream;
    const n = nodes.find((x) => x.id === from); if (!n) return;
    const p = portPoint(n, 'out', stream);
    wiring = { from, stream, start: p, cur: { x: p.x, y: p.y }, moved: false, sx: ev.clientX, sy: ev.clientY };
    armedOut = { from, stream };
    stage.classList.add('wiring');
    updateArmClass();
    renderEdges();
  }
  function onPointerDown(ev) {
    const t = ev.target;
    if (ev.button === 1 || (ev.button === 0 && spaceHeld)) {
      hideMenu();
      panning = { sx: ev.clientX, sy: ev.clientY, px: panX, py: panY, moved: false };
      stage.classList.add('panning');
      ev.preventDefault(); return;
    }
    if (ev.button !== 0) return;
    if (t.closest('.dw-socket')) {
      const sock = t.closest('.dw-socket');
      ev.preventDefault(); ev.stopPropagation();
      if (sock.dataset.kind === 'out') { startWiring(sock, ev); return; }
      if (sock.dataset.kind === 'in') {
        if (armedOut) {
          const from = armedOut.from, stream = armedOut.stream;
          wiring = null; armedOut = null; stage.classList.remove('wiring'); updateArmClass(); renderEdges();
          connectPorts(from, sock.dataset.node, stream || sock.dataset.stream);
        } else { tip('先按住/点击一个输出端口，再点击目标输入端口完成连线', ''); }
        return;
      }
    }
    if (t.closest('.dw-note')) {
      const el = t.closest('.dw-note'); const idx = parseInt(el.dataset.noteIndex, 10);
      const nt = layout.resources.notes[idx]; if (!nt) return;
      const w = toWorld(ev.clientX, ev.clientY);
      noteDrag = { idx, dx: w.x - (nt.x || 0), dy: w.y - (nt.y || 0), moved: false, before: canvasSnapshot() };
      ev.preventDefault(); return;
    }
    const nodeEl = t.closest('.dw-node');
    if (nodeEl) {
      const id = nodeEl.dataset.nodeId; const n = nodes.find((x) => x.id === id); if (!n) return;
      if (armedOut) {
        const from = armedOut.from, stream = armedOut.stream;
        armedOut = null; updateArmClass(); renderEdges();
        connectPorts(from, id, stream);
        return;
      }
      const additive = !!(ev.shiftKey || ev.metaKey || ev.ctrlKey);
      if (additive) {
        selectNode(id, true, true);
        ev.preventDefault();
        return;
      }
      selectNode(id, true, false);
      if (t.closest('.dw-head')) {
        const w = toWorld(ev.clientX, ev.clientY);
        const group = [...multiSelected].map((mid) => { const nn = nodes.find((x) => x.id === mid); return nn ? { id: mid, ox: nn.x, oy: nn.y } : null; }).filter(Boolean);
        if (!group.some((g) => g.id === id)) group.push({ id, ox: n.x, oy: n.y });
        dragging = { id, group, dx: w.x - n.x, dy: w.y - n.y, sx: ev.clientX, sy: ev.clientY, moved: false, before: canvasSnapshot() };
        ev.preventDefault();
      }
      return;
    }
    if (t.closest('#design-context') || t.closest('#dw-dialog') || t.closest('#dw-minimap')) return;
    hideMenu();
    const sr = stage.getBoundingClientRect();
    const mEl = $('dw-marquee');
    marquee = { sx: ev.clientX, sy: ev.clientY, moved: false, additive: !!(ev.shiftKey || ev.metaKey || ev.ctrlKey), base: new Set(multiSelected), el: mEl };
    if (mEl) { mEl.style.display = 'block'; mEl.style.left = (ev.clientX - sr.left) + 'px'; mEl.style.top = (ev.clientY - sr.top) + 'px'; mEl.style.width = '0px'; mEl.style.height = '0px'; }
    stage.classList.add('marqueeing');
    ev.preventDefault();
  }
  function onPointerMove(ev) {
    if (marquee) {
      const sr = stage.getBoundingClientRect();
      const dx = ev.clientX - marquee.sx, dy = ev.clientY - marquee.sy;
      if (Math.abs(dx) + Math.abs(dy) > 3) marquee.moved = true;
      const left = Math.min(ev.clientX, marquee.sx) - sr.left, top = Math.min(ev.clientY, marquee.sy) - sr.top;
      const w = Math.abs(dx), h = Math.abs(dy);
      if (marquee.el) { marquee.el.style.left = left + 'px'; marquee.el.style.top = top + 'px'; marquee.el.style.width = w + 'px'; marquee.el.style.height = h + 'px'; }
      if (marquee.moved) {
        const sel = new Set(marquee.additive ? marquee.base : []);
        const mx1 = left + w, my1 = top + h;
        nodes.forEach((n) => {
          const nx = panX + n.x * zoom, ny = panY + n.y * zoom, nw = NODE_W * zoom, nh = nodeHeight(n) * zoom;
          if (nx < mx1 && nx + nw > left && ny < my1 && ny + nh > top) sel.add(n.id);
        });
        multiSelected = sel;
        activeId = sel.size ? [...sel][sel.size - 1] : null;
        renderSelection();
      }
      return;
    }
    if (panning) {
      const dx = ev.clientX - panning.sx, dy = ev.clientY - panning.sy;
      if (Math.abs(dx) + Math.abs(dy) > 3) panning.moved = true;
      panX = panning.px + dx; panY = panning.py + dy; applyTransform(); return;
    }
    if (dragging) {
      const n = nodes.find((x) => x.id === dragging.id); if (!n) return;
      const w = toWorld(ev.clientX, ev.clientY);
      if (!dragging.moved && Math.abs(ev.clientX - dragging.sx) + Math.abs(ev.clientY - dragging.sy) > 3) { dragging.moved = true; recordHistory(dragging.before); }
      const nx = Math.round(w.x - dragging.dx), ny = Math.round(w.y - dragging.dy);
      const base = dragging.group.find((g) => g.id === dragging.id) || { ox: n.x, oy: n.y };
      const ddx = nx - base.ox, ddy = ny - base.oy;
      dragging.group.forEach((g) => {
        const nd = nodes.find((x) => x.id === g.id); if (!nd) return;
        nd.x = g.ox + ddx; nd.y = g.oy + ddy;
        const el = document.querySelector(`.dw-node[data-node-id="${cssEsc(nd.id)}"]`);
        if (el) { el.style.left = nd.x + 'px'; el.style.top = nd.y + 'px'; }
        const d = drafts.get(nd.id); if (d) { d.x = nd.x; d.y = nd.y; }
        posCache[nd.id] = { x: nd.x, y: nd.y };
      });
      renderEdges(); return;
    }
    if (noteDrag) {
      const nt = layout.resources.notes[noteDrag.idx]; if (!nt) return;
      const w = toWorld(ev.clientX, ev.clientY);
      if (!noteDrag.moved) { noteDrag.moved = true; recordHistory(noteDrag.before); }
      nt.x = Math.round(w.x - noteDrag.dx); nt.y = Math.round(w.y - noteDrag.dy);
      const el = document.querySelector(`.dw-note[data-note-index="${noteDrag.idx}"]`);
      if (el) { el.style.left = nt.x + 'px'; el.style.top = nt.y + 'px'; }
      return;
    }
    if (wiring) {
      const w = toWorld(ev.clientX, ev.clientY);
      wiring.cur = w;
      if (Math.abs(ev.clientX - wiring.sx) + Math.abs(ev.clientY - wiring.sy) > 4) wiring.moved = true;
      renderEdges(); return;
    }
  }
  async function onPointerUp(ev) {
    if (marquee) {
      const m = marquee; marquee = null;
      stage.classList.remove('marqueeing');
      if (m.el) m.el.style.display = 'none';
      if (!m.moved) { selectNode(null, false); }
      else { renderSelection(); tip('框选 ' + multiSelected.size + ' 个统一体' + (m.additive ? '（Shift 追加）' : ''), 'ok'); }
      return;
    }
    if (panning) {
      const moved = panning.moved; panning = null; stage.classList.remove('panning');
      if (!moved) { /* 空白点击：清空选中 */ selectNode(null, false); }
      return;
    }
    if (dragging) {
      const moved = dragging.moved, id = dragging.id; dragging = null;
      if (moved) {
        applyLocalPositions(); savePositions();
      } else {
        const el = document.querySelector(`.dw-node[data-node-id="${cssEsc(id)}"]`);
        if (el) selectNode(id, true);
      }
      return;
    }
    if (noteDrag) {
      const moved = noteDrag.moved; noteDrag = null;
      if (moved) saveResources();
      return;
    }
    if (wiring) {
      const w = wiring; wiring = null; stage.classList.remove('wiring');
      const el = document.elementFromPoint(ev.clientX, ev.clientY);
      const inSock = el && el.closest ? el.closest('.dw-socket.in') : null;
      const targetNode = el && el.closest ? el.closest('.dw-node') : null;
      if (inSock && w.moved) {
        armedOut = null; updateArmClass(); renderEdges();
        await connectPorts(w.from, inSock.dataset.node, w.stream);
      } else if (targetNode && w.moved && targetNode.dataset.nodeId !== w.from) {
        armedOut = null; updateArmClass(); renderEdges();
        if ((ev.shiftKey || ev.metaKey || ev.ctrlKey) && multiSelected.size > 1 && multiSelected.has(w.from)) {
          await batchWireTo(targetNode.dataset.nodeId, selectedNodes());
        } else {
          await connectPorts(w.from, targetNode.dataset.nodeId, w.stream);
        }
      } else {
        renderEdges(); updateArmClass();
        if (w.moved) { armedOut = null; updateArmClass(); }
        else { tip('已选中输出端口 ' + w.stream + '（' + w.from + '），点击目标输入端口完成连线', ''); }
      }
    }
  }

  // ------------------------------------------------------------ 拖放资源创建
  function onDragOver(ev) { ev.preventDefault(); stage.classList.add('drop-hot'); if (ev.dataTransfer) ev.dataTransfer.dropEffect = 'copy'; }
  function onDrop(ev) {
    ev.preventDefault(); stage.classList.remove('drop-hot');
    const pos = toWorld(ev.clientX, ev.clientY);
    let bodyId = '';
    try { bodyId = ev.dataTransfer.getData('application/x-dw-body'); } catch (e) {}
    if (bodyId && wbState) {
      const b = (wbState.bodies || []).find((x) => x.id === bodyId); if (!b) return;
      const { body, stream } = uniqueTemplateBody('copy');
      body.role = b.role || body.role; body.fn = b.fn || body.fn;
      if (b.params) body.params = clone(b.params);
      if (b.behavior) { body.behavior = clone(b.behavior); body.behavior.output_stream = stream.name; }
      if (b.subscribe) body.subscribe = clone(b.subscribe);
      body.produce = [{ stream: stream.name, payload: 'snapshot' }];
      createDraft(body, stream, { x: Math.round(pos.x - NODE_W / 2), y: Math.round(pos.y - 40) });
      return;
    }
    let res = null;
    try { const raw = ev.dataTransfer.getData('application/x-dw-res'); if (raw) res = JSON.parse(raw); } catch (e) {}
    if (!res) return;
    if (res.kind === 'template') {
      const { body, stream } = uniqueTemplateBody('op');
      createDraft(body, stream, { x: Math.round(pos.x - NODE_W / 2), y: Math.round(pos.y - 40) });
    } else if (res.kind === 'stream') {
      const { body, stream } = uniqueTemplateBody('stream');
      body.subscribe = [{ stream: res.name, filter: null, backpressure: 'block' }];
      body.role = '流消费者 · ' + res.name;
      createDraft(body, stream, { x: Math.round(pos.x - NODE_W / 2), y: Math.round(pos.y - 40) });
    } else if (res.kind === 'function') {
      const { body, stream } = uniqueTemplateBody('fn');
      body.params = Object.assign({}, body.params || {}, { expression: res.expression || '' });
      body.role = '函数统一体 · ' + res.name;
      createDraft(body, stream, { x: Math.round(pos.x - NODE_W / 2), y: Math.round(pos.y - 40) });
    } else if (res.kind === 'event') {
      layout.resources.notes.push({ text: '事件字典: ' + res.name + (res.payload ? ' ' + res.payload : ''), x: Math.round(pos.x), y: Math.round(pos.y) });
      saveResources(); renderAll();
    } else if (res.kind === 'note') {
      const obj = res.data || { text: '便签' }; layout.resources.notes.push({ text: obj.text || '便签', x: Math.round(pos.x), y: Math.round(pos.y) });
      saveResources(); renderAll();
    } else if (res.kind === 'group') {
      layout.resources.groups.push({ name: res.name || '分组', x: Math.round(pos.x), y: Math.round(pos.y), w: 340, h: 240 });
      saveResources(); renderAll();
    } else if (res.kind === 'layer') {
      tip('层在左侧资源库中管理；删除层不改语义', '');
    }
  }

  // ------------------------------------------------------------ 模式 / 观测
  function setMode(md) {
    mode = md || 'design';
    const labels = {
      design: '设计模式 · 自由画布（拖拽/连线/右键新建/右侧纯配置检查器）',
      validate: '校验模式 · 点击右侧「1 校验」查看阵法/色身/算子线问题；问题面板在底部',
      generate: '生成模式 · 点击右侧「3 保存并生成产物」或「配置期编译预览」',
      test: '测试模式 · 点击右侧「2 测试」在真实生活环境运行合成 BarEvent',
      review: '审查模式 · 点击右侧「审查同屏 diff/风险/测试」核对差异',
      publish: '发布模式 · 填写人类审批人后点击「5 审查 + 发布」；未审批不会发布',
      observe: '观测模式 · 只读观测叠加（默认关闭；仅消费引擎事件与快照）',
    };
    modeBanner.textContent = labels[mode] || labels.design;
    modeBanner.classList.add('show');
    stage.dataset.mode = mode;
    const ov = $('observe-overlay');
    if (mode === 'observe') {
      if (ov) ov.style.display = 'block';
      const t = $('observe-toggle'); if (t && !t.checked) { t.checked = true; }
      startObservePoll();
    } else {
      if (ov) ov.style.display = 'none';
      const t = $('observe-toggle'); if (t && t.checked) { t.checked = false; }
      stopObservePoll();
    }
    renderStatus();
  }
  async function refreshObserve(force) {
    if (!force && mode !== 'observe') return '';
    try {
      const r = (window.__wbRefreshEntot ? await window.__wbRefreshEntot() : await postJson('/api/debug/entot'));
      if (r && r.ok) {
        const E = r.E || {}, N = r.N || {}, U = r.U || {}, P = r.P || {}, F = r.F || {};
        const txt = `帧 ${E.frames || 0} · 事件 ${(E.events || []).length} · 引擎体 ${Object.keys(N.engine || {}).length} · 六槽 ${Object.keys(U.slots || {}).length} · 端口 ${(P.ports || []).length} · 函数 ${(F.fn_trace || []).length} · 摘要 ${String(E.last_digest || '').slice(0, 16)}`;
        const el = $('observe-data'); if (el) el.textContent = txt;
        const mini = $('dw-mini-status'); if (mini && (mode === 'observe' || force)) mini.textContent = '只读观测 · ' + txt;
        return txt;
      }
    } catch (e) {}
    return '';
  }
  window.__wbRefreshObserve = async () => { const txt = await refreshObserve(true); if (window.__uiToast) window.__uiToast('观测叠加已刷新 · ' + (txt || '无数据'), !!txt); return txt; };
  function startObservePoll() { stopObservePoll(); refreshObserve(); observeTimer = setInterval(() => refreshObserve(), 1200); }
  function stopObservePoll() { if (observeTimer) { clearInterval(observeTimer); observeTimer = null; } }

  // ------------------------------------------------------------ 事件绑定
  stage.addEventListener('pointerdown', onPointerDown);
  window.addEventListener('pointermove', onPointerMove);
  window.addEventListener('pointerup', onPointerUp);
  window.addEventListener('keyup', (ev) => { if (ev.code === 'Space') { spaceHeld = false; stage.classList.remove('space-pan'); } });
  window.addEventListener('blur', () => { spaceHeld = false; stage.classList.remove('space-pan'); });
  window.addEventListener('resize', () => applyTransform());
  initMinimap();
  stage.addEventListener('wheel', (ev) => {
    ev.preventDefault();
    const r = stage.getBoundingClientRect();
    zoomAt(ev.deltaY < 0 ? 1.12 : 1 / 1.12, ev.clientX - r.left, ev.clientY - r.top);
  }, { passive: false });
  stage.addEventListener('scroll', () => {}, { passive: true });

  stage.addEventListener('contextmenu', (ev) => {
    ev.preventDefault();
    const t = ev.target;
    const nodeEl = t.closest('.dw-node');
    if (nodeEl) { nodeMenu(nodeEl.dataset.nodeId, ev.clientX, ev.clientY); return; }
    const noteEl = t.closest('.dw-note');
    if (noteEl) {
      const idx = parseInt(noteEl.dataset.noteIndex, 10);
      showMenu([{ act: 'edit-note', label: '编辑便签' }, { sep: true }, { act: 'delete-note', label: '删除便签', danger: true }], ev.clientX, ev.clientY, { kind: 'note', idx });
      return;
    }
    blankMenu(ev.clientX, ev.clientY, toWorld(ev.clientX, ev.clientY));
  });
  menuEl.addEventListener('click', async (ev) => {
    const it = ev.target.closest('.dw-mi'); if (!it) return;
    const act = it.dataset.dwAct, target = menuEl._target, wp = menuEl._world;
    hideMenu();
    if (target && target.kind === 'note') {
      const idx = target.idx, nt = layout.resources.notes[idx]; if (!nt) return;
      if (act === 'delete-note') { pushHistory(); layout.resources.notes.splice(idx, 1); saveResources(); renderAll(); tip('便签已删除', 'ok'); }
      if (act === 'edit-note') {
        const text = await promptText('编辑便签', nt.text || '', '便签内容'); if (text === null) return;
        pushHistory(); nt.text = text; saveResources(); renderAll();
      }
      return;
    }
    handleMenuAction(act, target, wp);
  });
  document.addEventListener('pointerdown', (ev) => { if (!ev.target.closest('#design-context')) hideMenu(); }, true);

  // 双击便签编辑 / 双击卡片头折叠
  nodesEl.addEventListener('dblclick', (ev) => {
    const head = ev.target.closest('.dw-head'); if (!head) return;
    const nodeEl = head.closest('.dw-node'); if (!nodeEl) return;
    const id = nodeEl.dataset.nodeId;
    pushHistory();
    if (collapsed.has(id)) collapsed.delete(id); else collapsed.add(id);
    renderAll();
  });
  notesEl.addEventListener('dblclick', async (ev) => {
    const noteEl = ev.target.closest('.dw-note'); if (!noteEl) return;
    const idx = parseInt(noteEl.dataset.noteIndex, 10), nt = layout.resources.notes[idx]; if (!nt) return;
    const text = await promptText('编辑便签', nt.text || '', '便签内容'); if (text === null) return;
    pushHistory(); nt.text = text; saveResources(); renderAll();
  });

  // 资源库拖拽
  const side = $('wb-side');
  if (side) {
    side.addEventListener('dragstart', (ev) => {
      const t = ev.target.closest ? ev.target.closest('.dw-res') : null;
      if (t && ev.dataTransfer) {
        try { ev.dataTransfer.setData('application/x-dw-res', JSON.stringify({ kind: t.dataset.resKind, name: t.dataset.resName, data: t.dataset.resJson ? JSON.parse(decodeURIComponent(t.dataset.resJson)) : null })); } catch (e) {}
      }
      const item = ev.target.closest ? ev.target.closest('.item') : null;
      if (item && ev.dataTransfer) { try { ev.dataTransfer.setData('application/x-dw-body', item.dataset.id); } catch (e) {} }
    }, true);
    side.addEventListener('click', async (ev) => {
      const del = ev.target.closest ? ev.target.closest('.dw-del-layer') : null;
      if (del) {
        ev.preventDefault(); ev.stopPropagation();
        const name = del.dataset.layer;
        const beforeLayer = canvasSnapshot();
        const r = await postJson('/api/workbench/layout', { action: 'delete_layer', name });
        if (r && r.ok) { recordHistory(beforeLayer); layout = normLayout(r); renderAll(); if (window.__wbRefresh) window.__wbRefresh(); tip('已删除层 ' + name + '（不改语义）', 'ok'); }
        return;
      }
      const r = ev.target.closest ? ev.target.closest('.dw-res') : null;
      if (r && r.dataset.resKind !== 'layer' && r.dataset.resKind !== 'template') {
        tip('拖入右侧画布可在落点创建对应设计对象', '');
      }
    });
  }
  stage.addEventListener('dragover', onDragOver);
  stage.addEventListener('dragleave', () => stage.classList.remove('drop-hot'));
  stage.addEventListener('drop', onDrop);

  // 顶部按钮
  const announceView = (msg) => { const mini = $('dw-mini-status'); if (mini) mini.textContent = msg; tip(msg, 'ok'); if (window.__uiToast) window.__uiToast(msg, true); };
  $('dw-fit').onclick = () => { fit(); announceView('已适应自由设计画布 · ' + Math.round(zoom * 100) + '%'); };
  $('dw-zoom-in').onclick = () => { zoomAt(1.2); announceView('设计画布放大 · ' + Math.round(zoom * 100) + '%'); };
  $('dw-zoom-out').onclick = () => { zoomAt(1 / 1.2); announceView('设计画布缩小 · ' + Math.round(zoom * 100) + '%'); };
  $('dw-cmd').onclick = () => { const b = $('cmd-palette-btn'); if (b) b.click(); };
  const addAtCenter = (act) => handleMenuAction(act, { kind: 'blank' }, visibleCenterWorld());
  $('dw-add-body').onclick = () => addAtCenter('new-body');
  $('dw-add-stream').onclick = () => addAtCenter('new-stream');
  $('dw-add-event').onclick = () => addAtCenter('new-event');
  $('dw-add-fn').onclick = () => addAtCenter('new-function');
  $('dw-add-group').onclick = () => addAtCenter('new-group');
  $('dw-add-layer').onclick = () => addAtCenter('new-layer');
  $('dw-add-note').onclick = () => addAtCenter('new-note');
  const layoutSel = $('dw-layout-kind');
  if (layoutSel) layoutSel.onchange = () => applyAutoLayout(layoutSel.value);
  const layoutUndoBtn = $('dw-layout-undo'), layoutRedoBtn = $('dw-layout-redo');
  if (layoutUndoBtn) layoutUndoBtn.onclick = () => undoLayout();
  if (layoutRedoBtn) layoutRedoBtn.onclick = () => redoLayout();
  const bindBatch = (id, fn) => { const el = $(id); if (el) el.onclick = fn; };
  bindBatch('dw-batch-fold', () => batchFold(false));
  bindBatch('dw-batch-expand', () => batchFold(true));
  bindBatch('dw-batch-align', batchAlign);
  bindBatch('dw-batch-group', batchGroup);
  bindBatch('dw-batch-wire', () => batchWire());
  bindBatch('dw-batch-patch', applyBatchPatch);
  bindBatch('dw-batch-clear', () => { multiSelected = new Set(); renderSelection(); tip('已清除多选', 'ok'); });

  // 对话框按钮 / 键盘
  $('dw-dlg-ok').onclick = () => closeDialog($('dw-dlg-input').value);
  $('dw-dlg-cancel').onclick = () => closeDialog(null);
  const dlgEl = $('dw-dialog');
  if (dlgEl) dlgEl.addEventListener('pointerdown', (ev) => { if (ev.target === dlgEl) closeDialog(null); });
  $('dw-dlg-input').addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter' && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); closeDialog($('dw-dlg-input').value); }
    if (ev.key === 'Escape') { ev.preventDefault(); closeDialog(null); }
  });

  document.addEventListener('keydown', (ev) => {
    const tag = (ev.target && ev.target.tagName ? ev.target.tagName : '').toLowerCase();
    const editing = tag === 'input' || tag === 'textarea' || tag === 'select';
    if (ev.key === 'Escape' && $('dw-dialog') && $('dw-dialog').classList.contains('open')) {
      ev.preventDefault(); closeDialog(null); return;
    }
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'k') {
      ev.preventDefault(); const b = $('cmd-palette-btn'); if (b) b.click(); return;
    }
    if (editing) return;
    if (ev.code === 'Space' && !($('dw-dialog') && $('dw-dialog').classList.contains('open'))) {
      ev.preventDefault();
      if (!spaceHeld) { spaceHeld = true; stage.classList.add('space-pan'); }
      return;
    }
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'z') {
      ev.preventDefault();
      if (ev.shiftKey) redoLayout(); else undoLayout();
      return;
    }
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'y') { ev.preventDefault(); redoLayout(); return; }
    if (ev.key === 'Escape') { hideMenu(); wiring = null; armedOut = null; stage.classList.remove('wiring'); updateArmClass(); renderEdges(); return; }
    if (ev.key.toLowerCase() === 'r') {
      const md = mode === 'observe' ? 'design' : 'observe';
      const btn = document.querySelector(`#mode-bar button[data-mode="${md}"]`); if (btn) btn.click(); return;
    }
    if (['1', '2', '3', '4', '5'].includes(ev.key)) {
      const map = { '1': 'free', '2': 'grid', '3': 'tree', '4': 'ring', '5': 'force' };
      applyAutoLayout(map[ev.key]);
    }
  });

  // 表单 → JSON 后同步草稿 id（不丢画布位置）
  const buildBtn = $('wb-build');
  if (buildBtn) buildBtn.addEventListener('click', () => {
    setTimeout(() => {
      try {
        const body = JSON.parse(($('wb-body-json') || {}).value || '{}');
        if (!body || !body.id) return;
        if (drafts.has(activeId) && activeId !== body.id) {
          const d = drafts.get(activeId); const oldKey = activeId;
          drafts.delete(oldKey); delete posCache[oldKey]; collapsed.delete(oldKey);
          d.body = body; drafts.set(body.id, d); posCache[body.id] = { x: d.x, y: d.y };
          if (activeId === oldKey) activeId = body.id;
          savePositions(); renderAll();
        } else if (drafts.has(body.id)) {
          drafts.get(body.id).body = body;
        }
      } catch (e) {}
    }, 0);
  });

  // 与 workbench.js 同步
  window.addEventListener('wb:state', (ev) => {
    const d = ev.detail || {};
    wbState = d.state; wbDesigner = d.designer || {};
    layout = normLayout((wbDesigner && wbDesigner.layout) || {});
    // 保留未保存到服务端的本地设计资源
    composeNodes(); renderAll();
    if (!didFit) setTimeout(() => { fitInitial(); }, 0);
    // 新发布/新生成的统一体成为当前选中项时，自动平移视口确保卡片可见（不改变缩放与节点坐标）
    setTimeout(() => {
      const n = activeId && nodes.find((x) => x.id === activeId);
      const st = $('design-stage');
      if (!n || !st) return;
      const r = st.getBoundingClientRect();
      const sx = n.x * zoom + panX, sy = n.y * zoom + panY;
      const w = NODE_W * zoom, h = nodeHeight(n) * zoom;
      if (sx < 20 || sx + w > r.width - 20 || sy < 20 || sy + h > r.height - 20) {
        panX = Math.round(r.width / 2 - (n.x + NODE_W / 2) * zoom);
        panY = Math.round(r.height / 2 - (n.y + nodeHeight(n) / 2) * zoom);
        applyTransform();
      }
    }, 0);
  });
  window.addEventListener('wb:layout', (ev) => {
    const lay = (ev.detail && ev.detail.layout) || null;
    if (lay) { layout = normLayout(lay); renderAll(); }
  });
  window.addEventListener('wb:active', (ev) => {
    const id = (ev.detail && ev.detail.id) || null;
    activeId = id && (activeIds().has(id) || drafts.has(id)) ? id : null;
    if (activeId && !multiSelected.has(activeId)) multiSelected = new Set([activeId]);
    renderSelection();
  });
  window.addEventListener('wb:draft', (ev) => {
    const d = ev.detail || {};
    const pos = pendingCreatePos; pendingCreatePos = null;
    createDraft(d.body, d.stream || null, pos);
  });
  window.addEventListener('wb:mode', (ev) => {
    setMode((ev.detail && ev.detail.mode) || 'design');
    if (mode === 'observe') refreshObserve();
  });
  window.addEventListener('wb:opened', () => {
    if (!wbState) loadFromApi();
    if (!didFit) setTimeout(fitInitial, 30);
  });
  window.addEventListener('wb:closed', () => { hideMenu(); stopObservePoll(); });

  async function loadFromApi() {
    try {
      const st = await postJson('/api/workbench/state');
      const ds = await postJson('/api/workbench/designer');
      if (st && st.ok) { wbState = st; wbDesigner = ds || {}; layout = normLayout((ds && ds.layout) || {}); composeNodes(); renderAll(); if (!didFit) setTimeout(fitInitial, 0); }
    } catch (e) {}
  }

  // 初始：默认就是设计工作台（设计模式）；用户关闭后回协议画布
  setMode('design');
  setTimeout(async () => {
    if (window.openWorkbench) await window.openWorkbench();
    else await loadFromApi();
  }, 20);

  // 自动化 / 调试入口（真实操作，不绕过引擎）
  window.addEventListener('wb:locate-issue', (ev) => {
    const d = ev.detail || {}; const id = d.id || activeId;
    const dv = $('design-overlay'); if (dv && getComputedStyle(dv).display === 'none') dv.style.display = 'flex';
    setMode('design'); if (window.__wbSetModeBar) window.__wbSetModeBar('design');
    const n = id ? nodes.find((x) => x.id === id) : null;
    if (n) { selectNode(id, true); centerViewOn(n.x + NODE_W / 2, n.y + 40); renderAll(); }
    if (window.__wbFocusIssue) window.__wbFocusIssue(d.problem || {});
  });
  window.addEventListener('wb:live-validate', (ev) => {
    const d = ev.detail || {}; if (!d.id) return;
    liveValidation[d.id] = { ok: !!d.ok, problems: Array.isArray(d.problems) ? d.problems : [], properties: d.properties || null };
    if (d.chemistry) liveChemistry = d.chemistry;
    renderAll();
  });
  window.__designDebug = {
    tip: (t, cls) => tip(t, cls || ''),
    fitWithFeedback: () => { fit(); announceView('已适应自由设计画布 · ' + Math.round(zoom * 100) + '%'); },
    zoomWithFeedback: (factor) => { zoomAt(factor); announceView('设计画布缩放 · ' + Math.round(zoom * 100) + '%'); },
    get nodes() { return nodes.map((n) => ({ id: n.id, x: n.x, y: n.y, draft: n.draft, subscribe: streamsOf(n.body, 'subscribe'), produce: streamsOf(n.body, 'produce'), params: clone((n.body && n.body.params) || {}), timer: clone((n.body && (n.body.timer && n.body.timer.specs || n.body.timer)) || []) })); },
    get liveValidation() { return clone(liveValidation); },
    get liveChemistry() { return clone(liveChemistry); },
    get properties() { return Object.fromEntries(nodes.map((n) => [n.id, (liveValidation[n.id] && liveValidation[n.id].properties) || n.properties || null])); },
    get edges() { return edges.map((e) => ({ from: e.from, to: e.to, stream: e.stream, external: !!e.external })); },
    get layout() { return layout; },
    get view() { return { zoom, panX, panY, mode, activeId, drafts: [...drafts.keys()], selected: [...multiSelected], history: layoutPast.length, future: layoutFuture.length, spaceHeld, marquee: !!marquee, disabled: [...(layout.resources.disabled || [])], control: clone(runtimeControl), zoomLimits: { min: ZOOM_MIN, max: ZOOM_MAX } }; },
    get minimap() { const cv = $('dw-minimap-canvas'); return cv ? Object.assign({ width: cv.width, height: cv.height }, cv._mm || {}) : null; },
    fit, zoomAt, setMode, connectPorts, applyAutoLayout, undoLayout, redoLayout, selectNode: (id) => selectNode(id, true),
    toggleMultiSelect, batchFold, batchAlign, batchGroup, applyBatchPatch, batchWire, batchWireTo, pushHistory,
  };
})();