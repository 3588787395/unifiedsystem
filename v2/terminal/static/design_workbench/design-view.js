/** design-view.js — 协议可视化设计界面（只读交互渲染，全部数据由元统一体下发）。
 *  mount(container, table) → 清晰端口/正交连线/可见断点/规则高亮/缩放平移/检查器。
 *  不读业务配置、不做规则判断；所有节点/边/规则映射均来自 table.visual。
 */
(function () {
  const NS = 'http://www.w3.org/2000/svg';
  const COLORS = { blue: '#4b6bff', amber: '#e0b341', red: '#e74c3c', green: '#2ecc71' };
  let selectFn = null;

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function svgEl(tag, attrs) {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, v);
    return n;
  }
  function clip(s, n) { s = String(s); return s.length <= n ? s : s.slice(0, n - 1) + '…'; }

  function mount(container, table, options) {
    options = options || {};
    if (!container) return;
    const notify = (msg, ok) => { if (window.__uiToast) window.__uiToast(msg, ok !== false); };
    const vis = (table && table.visual) || null;
    if (!vis || !Array.isArray(vis.nodes)) {
      container.innerHTML = '<div class="pdv-empty">协议可视化数据未下发（table.visual 缺失）。</div>';
      return;
    }
    selectFn = select;
    container.innerHTML = '';
    const root = el('div', 'pdv-root');
    const top = el('div', 'pdv-top');
    const title = el('div');
    title.innerHTML = '<b>协议可视化 · 设计界面</b><span class="pdv-sub">R1–R16 · 32 形态 · 端口断点 / R9 延迟打断点 / 断流断口</span>';
    const stats = el('div', 'pdv-stats');
    const zoom = el('div', 'pdv-zoom');
    top.append(title, stats, zoom);
    if (options.onClose) {
      const close = el('button', 'pdv-btn pdv-close', '✕ 返回画布');
      close.onclick = () => { options.onClose(); notify('已关闭协议设计界面，返回工作台/协议画布', true); };
      top.append(close);
    }
    const body = el('div', 'pdv-body');
    const left = el('aside', 'pdv-left');
    const stage = el('section', 'pdv-stage');
    const right = el('aside', 'pdv-right');
    body.append(left, stage, right);
    root.append(top, body);
    container.append(root);

    const svg = svgEl('svg', { class: 'pdv-svg' });
    const viewport = svgEl('g', { class: 'pdv-viewport' });
    svg.append(viewport);
    stage.append(svg);
    const legend = el('div', 'pdv-legend');
    const GLYPH = { circle: '●', ring: '○', diamond: '◆', triangle: '▲', square: '■', cross: '✕', hex: '⬢', hexring: '⬡', star: '✶', pentagon: '⬟', timer_ring: '◷', dash_ring: '◌', double_ring: '◍', diverge: '»', converge: '«' };
    (vis.legend || []).forEach((it) => {
      const span = el('span');
      const dot = el('i');
      if (it.sem) { dot.style.background = 'transparent'; dot.style.width = '18px'; dot.style.height = '0'; dot.style.borderTop = '2px dashed ' + it.color; dot.style.borderRadius = '0'; }
      else { dot.style.background = 'transparent'; dot.style.width = '12px'; dot.style.color = it.color; dot.style.fontSize = '12px'; dot.style.lineHeight = '12px'; dot.textContent = GLYPH[it.marker] || '●'; }
      span.append(dot, document.createTextNode(it.label));
      legend.append(span);
    });
    stage.append(legend);
    stage.append(el('div', 'pdv-hint', '滚轮缩放 · 拖拽平移 · 点击节点/端口/连线/规则'));

    // defs markers
    const defs = svgEl('defs');
    [['arrow-blue', COLORS.blue], ['arrow-amber', COLORS.amber], ['arrow-red', COLORS.red], ['arrow-purple', '#a78bfa']].forEach(([id, color]) => {
      const m = svgEl('marker', { id, viewBox: '0 0 10 10', refX: '9', refY: '5', markerWidth: '7', markerHeight: '7', orient: 'auto-start-reverse' });
      m.append(svgEl('path', { d: 'M 0 1 L 9 5 L 0 9 z', fill: color }));
      defs.append(m);
    });
    svg.append(defs);

    const state = { selected: null, filter: 'all', query: '', rule: null, form: null, ext: null, bp: null, transform: { k: 1, tx: 0, ty: 0 } };

    // ------------- top pills
    const st = vis.stats || {};
    const pills = [
      ['统一体 ' + (st.nodes || 0), ''],
      ['流契约 ' + (st.edges || 0), ''],
      ['外部端口 ' + (st.external || 0), ''],
      ['R9 打断点 ' + (vis.breakpoints || []).filter(b => b.kind === 'r9').length, 'warn'],
      ['断流 ' + (st.broken || 0), (st.broken || 0) ? 'bad' : ''],
      ['闭环 ' + (st.loops || 0), 'warn'],
      ['协议 ' + ((vis.boundary || {}).protocol || {}).passed + '/' + ((vis.boundary || {}).protocol || {}).total, ((vis.boundary || {}).protocol || {}).ok ? '' : 'bad'],
      ['汽泡外被拦 ' + (((vis.boundary || {}).protocol || {}).outside || []).length, (((vis.boundary || {}).protocol || {}).outside || []).length ? 'bad' : ''],
    ];
    pills.forEach(([txt, cls]) => stats.append(el('span', 'pdv-pill ' + cls, txt)));
    const btnFit = el('button', '', '适应'); btnFit.dataset.act = 'fit';
    const btnMinus = el('button', '', '－'); btnMinus.dataset.act = 'out';
    const btnPlus = el('button', '', '＋'); btnPlus.dataset.act = 'in';
    zoom.append(btnMinus, btnFit, btnPlus);

    // ------------- left sidebar
    const filterBox = el('div', 'pdv-sec');
    filterBox.append(el('div', 'pdv-h', '筛选'));
    const filters = el('div', 'pdv-filters');
    [['all', '全部'], ['loop', 'R9 闭环'], ['broken', '断流'], ['green', '仅绿卡']].forEach(([k, label]) => {
      const b = el('button', 'pdv-btn' + (k === 'all' ? ' active' : ''), label);
      b.dataset.filter = k;
      b.onclick = () => { state.filter = k; filters.querySelectorAll('button').forEach(x => x.classList.toggle('active', x.dataset.filter === k)); applyHighlight(); notify('协议设计筛选：' + label + '（' + ((vis.nodes || []).length) + ' 统一体 / ' + ((vis.edges || []).length) + ' 连线）', true); };
      filters.append(b);
    });
    filterBox.append(filters);
    left.append(filterBox);
    if (vis.boundary) {
      const bdBox = el('div', 'pdv-sec pdv-bdsec');
      const bd0 = vis.boundary, bp0 = bd0.protocol || {};
      bdBox.append(el('div', 'pdv-h', '结界空间 · 协议 / 色身 / 生活环境'));
      const bdRows = [
        ['协议汽泡', `R ${bp0.passed || 0}/${bp0.total || 16}` + ((bp0.failed_rules || []).length ? ' · 失败 ' + bp0.failed_rules.join(',') : ' · 全通过'), bp0.ok ? 'ok' : 'bad'],
        ['形态', `合法 ${(bp0.forms || {}).legal_total || 0}/32 · 已用 ${Object.keys((bp0.forms || {}).used || {}).length} 种` + (((bp0.forms || {}).illegal_used || []).length ? ' · 非法 ' + bp0.forms.illegal_used.join(',') : ''), (bp0.forms || {}).illegal_used && bp0.forms.illegal_used.length ? 'bad' : 'ok'],
        ['色身', `可见 ${(bd0.body || {}).count || 0} · 被拦 ${((bd0.body || {}).blocked || []).length}`, ((bd0.body || {}).blocked || []).length ? 'bad' : 'ok'],
        ['生活环境', `绿卡 ${(bd0.life || {}).green_count || 0}/${(bd0.life || {}).total || 0}` + ((bd0.life || {}).complete ? ' · 完整' : ' · 未完成'), (bd0.life || {}).complete ? 'ok' : 'warn'],
        ['汽泡外被拦', String((bp0.outside || []).length) + ' 项', (bp0.outside || []).length ? 'bad' : 'ok'],
      ];
      bdRows.forEach(([k, v, cls]) => { const r = el('div', 'pdv-bdrow ' + cls); r.append(el('b', '', k), el('span', '', v)); bdBox.append(r); });
      (bp0.outside || []).slice(0, 5).forEach((item) => {
        const r = el('div', 'pdv-blocked-item'); r.append(el('code', '', item.id), el('span', '', `${item.gate || '协议'} · ${item.reason || ''}`.slice(0, 78)));
        r.style.cssText = 'border:1px solid #e74c3c;background:#2b0d0d;color:#ffb3b3;border-radius:4px;padding:4px 6px;margin-top:4px;font-size:10px'; bdBox.append(r);
      });
      left.append(bdBox);
    }
    const search = el('input', 'pdv-search'); search.placeholder = '搜索统一体 / 流 / 规则…';
    search.oninput = () => { state.query = search.value.trim().toLowerCase(); applyHighlight(); };
    left.append(search);

    const extBox = el('div', 'pdv-sec');
    extBox.append(el('div', 'pdv-h', '外部边界端口 · ' + (vis.external || []).length + ' 个'));
    const extList = el('div', 'pdv-ext-list');
    (vis.external || []).forEach((ext) => {
      const row = el('div', 'pdv-ext'); row.dataset.ext = ext.id;
      row.append(el('code', '', ext.stream), el('span', '', (ext.consumers || []).length + ' 消费'));
      row.onclick = () => { select({ type: 'external', id: ext.id }); notify('已选中外部边界端口：' + ext.stream + ' · ' + (ext.consumers || []).length + ' 个消费者', true); };
      extList.append(row);
    });
    extBox.append(extList); left.append(extBox);

    const ruleBox = el('div', 'pdv-sec');
    ruleBox.append(el('div', 'pdv-h', '规则 R1–R16 · 点击高亮'));
    const rulesWrap = el('div', 'pdv-rules');
    (vis.rules || []).forEach((r) => {
      const b = el('button', 'pdv-rule', r.id + ' · ' + r.name);
      b.title = r.id + ' ' + r.name; b.dataset.rule = r.id;
      b.onclick = () => { if (state.rule === r.id) { select(null); notify('已取消规则高亮：' + r.id, true); } else { select({ type: 'rule', id: r.id }); notify('已高亮规则 ' + r.id + ' · ' + r.name, true); } };
      rulesWrap.append(b);
    });
    ruleBox.append(rulesWrap); left.append(ruleBox);

    const formBox = el('div', 'pdv-sec');
    formBox.append(el('div', 'pdv-h', '32 形态 · 点击高亮'));
    const formsWrap = el('div', 'pdv-forms');
    const formCount = {};
    (vis.nodes || []).forEach(n => { formCount[n.form] = (formCount[n.form] || 0) + 1; });
    (vis.forms || []).forEach((f) => {
      const b = el('button', 'pdv-form' + (f.legal ? '' : ' illegal') + (formCount[f.form] ? ' has' : ''), f.form.replace('F', ''));
      b.title = f.form + ' ' + f.name + (f.legal ? '' : '（非法）') + ' · ' + (formCount[f.form] || 0) + ' 个体';
      b.dataset.form = f.form;
      b.onclick = () => { if (state.form === f.form) { select(null); notify('已取消形态高亮：' + f.form, true); } else { select({ type: 'form', id: f.form }); notify('已高亮协议形态 ' + f.form + ' · ' + f.name + ' · ' + (formCount[f.form] || 0) + ' 个体', true); } };
      formsWrap.append(b);
    });
    formBox.append(formsWrap); left.append(formBox);

    // ------------- SVG nodes & edges
    // ---- 结界空间：协议汽泡（最大外框）→ 色身 → 生活环境 + 汽泡外被拦配置（红）
    const boundaryLayer = svgEl('g', { class: 'pdv-boundary' });
    const bd = vis.boundary || null;
    if (bd) {
      const bb = vis.bounds || { x: 0, y: 0, w: 1500, h: 900 };
      const px = bb.x - 54, py = bb.y - 156, pw = Math.max(bb.w + 150, 900), ph = Math.max(bb.h + 220, 720);
      const bx = px + 28, by = py + 166, bw = pw - 56, bh = ph - 192;
      const lx = bx + 24, ly = by + 26, lw = bw - 48, lh = bh - 52;
      const proto = bd.protocol || {}, bodyL = bd.body || {}, life = bd.life || {};
      const mk = (x, y, w, h, fill, stroke, sw) => svgEl('rect', { x, y, width: w, height: h, rx: 16, fill, stroke, 'stroke-width': sw, 'stroke-dasharray': stroke === '#5b8def' ? '' : '8 4' });
      boundaryLayer.append(mk(px, py, pw, ph, 'rgba(7,16,31,0.55)', proto.ok ? '#5b8def' : '#e74c3c', 3));
      boundaryLayer.append(mk(bx, by, bw, bh, 'rgba(8,25,42,0.45)', (bodyL.blocked || []).length ? '#e74c3c' : '#4cc38a', 2.2));
      boundaryLayer.append(mk(lx, ly, lw, lh, 'rgba(6,20,32,0.4)', life.complete ? '#2ecc71' : '#e0b341', 1.8));
      const bt = (x, y, txt, color, size, weight) => { const t = svgEl('text', { x, y, fill: color, 'font-size': size || 11, 'font-weight': weight || 600 }); t.textContent = txt; boundaryLayer.append(t); return t; };
      bt(px + 14, py - 10, `${(bd.canvas || {}).label || '无穷画布'} · 世界坐标 · 体 ${(bd.canvas || {}).bodies || 0}`, '#8ea2c0', 12, 700);
      bt(px + 14, py + 22, `第一层 · ${proto.label || '协议汽泡'} ｜ R ${proto.passed || 0}/${proto.total || 16} 通过 ｜ 形态合法 ${((proto.forms || {}).legal_total || 0)}/32 ｜ 泡内 ${proto.inside || 0} 体 ｜ 泡外被拦 ${proto.blocked || 0}`, proto.ok ? '#9ec5ff' : '#ff7b7b', 13, 700);
      (proto.rules || []).forEach((r, i) => {
        const cx = px + 14 + (i % 8) * 91, cy = py + 34 + Math.floor(i / 8) * 22;
        const g = svgEl('g', { class: 'pdv-bd-rule ' + (r.ok ? 'ok' : 'bad'), 'data-rule': r.id });
        g.append(svgEl('rect', { x: cx, y: cy, width: 86, height: 18, rx: 4, fill: r.ok ? '#1d3b2a' : '#4a1c1c', stroke: r.ok ? '#2ecc71' : '#ff6b6b', 'stroke-width': 1 }));
        const t = svgEl('text', { x: cx + 4, y: cy + 12, fill: r.ok ? '#d7ffe7' : '#ffd0d0', 'font-size': 8.5 }); t.textContent = `${r.id} ${r.ok ? '✓' : '✗' + (r.violations || 1)} ${(r.name || '').slice(0, 5)}`;
        g.append(t); boundaryLayer.append(g);
      });
      bt(bx + 12, by + 20, `第二层 · 色身（ui 派生）｜ 可见 ${bodyL.count || 0} 体 ｜ 无色身被拦 ${(bodyL.blocked || []).length} ｜ ${(bodyL.visible || []).slice(0, 8).join(', ') || '—'}`, (bodyL.blocked || []).length ? '#ff9d9d' : '#4cc38a', 11.5, 700);
      bt(lx + 12, ly + 20, `第三层 · 生活环境（T1–T7 六件事）｜ 绿卡 ${life.green_count || 0}/${life.total || 0} ｜ 完整 ${life.complete ? '是' : '否'} ｜ ${(life.green || []).slice(0, 8).join(', ') || '—'}`, life.complete ? '#2ecc71' : '#e0b341', 11.5, 700);
      const outside = proto.outside || [];
      const ox = px - 318, oy = py + 46;
      if (outside.length) {
        bt(ox, oy - 24, `汽泡外 · 被拦下的配置（${outside.length}）`, '#ff7b7b', 12, 700);
        outside.forEach((item, i) => {
          const y = oy + i * 56;
          const g = svgEl('g', { class: 'pdv-blocked', 'data-id': item.id });
          g.append(svgEl('rect', { x: ox, y, width: 286, height: 46, rx: 6, fill: '#2b0d0d', stroke: '#e74c3c', 'stroke-width': 1.8 }));
          const t1 = svgEl('text', { x: ox + 8, y: y + 17, fill: '#ff9d9d', 'font-size': 10.5, 'font-weight': 700 }); t1.textContent = `✖ ${item.gate || '协议'}拦下: ${item.id}`;
          const t2 = svgEl('text', { x: ox + 8, y: y + 34, fill: '#ffd0d0', 'font-size': 8.5 }); t2.textContent = String(item.reason || '').slice(0, 48);
          g.append(t1, t2); boundaryLayer.append(g);
        });
      } else {
        bt(ox, oy, '汽泡外 · 无被拦配置 ✓', '#4cc38a', 10, 600);
      }
    }
    viewport.append(boundaryLayer);
    const edgeLayer = svgEl('g', { class: 'pdv-edges' });
    const nodeLayer = svgEl('g', { class: 'pdv-nodes' });
    viewport.append(edgeLayer, nodeLayer);
    const nodeEls = new Map();
    const edgeEls = new Map();
    const portEls = new Map(); // `${node}:${kind}:${stream}` -> element
    const arrowCache = new Set(['arrow-blue', 'arrow-amber', 'arrow-red', 'arrow-purple']);
    const ensureArrow = (color) => {
      const c = String(color || COLORS.blue).replace('#', '');
      const id = 'arrow-s' + c;
      if (!arrowCache.has(id)) {
        arrowCache.add(id);
        const m = svgEl('marker', { id, viewBox: '0 0 10 10', refX: '9', refY: '5', markerWidth: '7', markerHeight: '7', orient: 'auto-start-reverse' });
        m.append(svgEl('path', { d: 'M 0 1 L 9 5 L 0 9 z', fill: color }));
        defs.append(m);
      }
      return 'url(#' + id + ')';
    };
    const markerFor = (e) => e.broken ? 'url(#arrow-red)' : ensureArrow(e.schema_color || COLORS.blue);
    function svgMarker(marker, cx, cy, r, color) {
      const out = [];
      const poly = (pts, fill, stroke, sw, dash) => svgEl('polygon', { points: pts.map(p => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' '), fill: fill || 'none', stroke: stroke || 'none', 'stroke-width': sw || 1, 'stroke-dasharray': dash || '' });
      if (marker === 'square') out.push(svgEl('rect', { x: cx - r, y: cy - r, width: r * 2, height: r * 2, fill: color, stroke: color, 'stroke-width': 1 }));
      else if (marker === 'ring' || marker === 'timer_ring') {
        out.push(svgEl('circle', { cx, cy, r: r * 1.05, fill: 'none', stroke: color, 'stroke-width': 1.9 }));
        if (marker === 'timer_ring') out.push(svgEl('path', { d: `M ${cx} ${cy} L ${cx} ${cy - r * 0.7} M ${cx} ${cy} L ${cx + r * 0.5} ${cy + r * 0.25}`, stroke: color, 'stroke-width': 1.3, fill: 'none' }));
      } else if (marker === 'dash_ring') out.push(svgEl('circle', { cx, cy, r: r * 1.05, fill: 'none', stroke: color, 'stroke-width': 1.7, 'stroke-dasharray': '2 2' }));
      else if (marker === 'double_ring') { out.push(svgEl('circle', { cx, cy, r: r * 1.25, fill: 'none', stroke: color, 'stroke-width': 1.6 })); out.push(svgEl('circle', { cx, cy, r: r * 0.55, fill: color })); }
      else if (marker === 'diamond') out.push(poly([[cx, cy - r * 1.3], [cx + r * 1.2, cy], [cx, cy + r * 1.3], [cx - r * 1.2, cy]], color));
      else if (marker === 'triangle') out.push(poly([[cx, cy - r * 1.35], [cx + r * 1.2, cy + r], [cx - r * 1.2, cy + r]], color));
      else if (marker === 'hex' || marker === 'hexring') out.push(poly(Array.from({ length: 6 }, (_, i) => { const a = Math.PI / 6 + i * Math.PI / 3; return [cx + Math.cos(a) * r * 1.2, cy + Math.sin(a) * r * 1.2]; }), marker === 'hex' ? color : 'none', marker === 'hexring' ? color : 'none', 1.7));
      else if (marker === 'star') out.push(poly(Array.from({ length: 10 }, (_, i) => { const rad = i % 2 ? r * 0.55 : r * 1.35; const a = -Math.PI / 2 + i * Math.PI / 5; return [cx + Math.cos(a) * rad, cy + Math.sin(a) * rad]; }), color));
      else if (marker === 'pentagon') out.push(poly(Array.from({ length: 5 }, (_, i) => { const a = -Math.PI / 2 + i * 2 * Math.PI / 5; return [cx + Math.cos(a) * r * 1.2, cy + Math.sin(a) * r * 1.2]; }), color));
      else if (marker === 'cross') out.push(svgEl('path', { d: `M ${cx - r} ${cy - r} L ${cx + r} ${cy + r} M ${cx + r} ${cy - r} L ${cx - r} ${cy + r}`, stroke: color, 'stroke-width': 2, fill: 'none' }));
      else if (marker === 'diverge') out.push(svgEl('path', { d: `M ${cx - r * 0.9} ${cy - r * 0.9} L ${cx + r * 0.1} ${cy} L ${cx - r * 0.9} ${cy + r * 0.9} M ${cx - r * 0.15} ${cy - r * 0.9} L ${cx + r * 0.9} ${cy} L ${cx - r * 0.15} ${cy + r * 0.9}`, stroke: color, 'stroke-width': 1.8, fill: 'none', 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }));
      else if (marker === 'converge') out.push(svgEl('path', { d: `M ${cx + r * 0.9} ${cy - r * 0.9} L ${cx - r * 0.1} ${cy} L ${cx + r * 0.9} ${cy + r * 0.9} M ${cx + r * 0.15} ${cy - r * 0.9} L ${cx - r * 0.9} ${cy} L ${cx + r * 0.15} ${cy + r * 0.9}`, stroke: color, 'stroke-width': 1.8, fill: 'none', 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }));
      else out.push(svgEl('circle', { cx, cy, r, fill: color }));
      return out;
    }
    function socketEl(x, y, p, kind) {
      const g = svgEl('g', { class: 'pdv-socket ' + kind, 'data-node': p.node, 'data-stream': p.stream, 'data-kind': kind, 'data-family': p.port_family || 'Normal' });
      const color = p.schema_color || COLORS.blue;
      const r = 4.2;
      const bp = String(p.bp || p.backpressure || 'block');
      const ringR = 7.2;
      if (bp === 'drop') g.append(svgEl('circle', { cx: x, cy: y, r: ringR, fill: 'none', stroke: color, 'stroke-width': 1.2, 'stroke-dasharray': '2 2' }));
      else if (bp === 'buffer') { g.append(svgEl('circle', { cx: x, cy: y, r: ringR, fill: 'none', stroke: color, 'stroke-width': 1.1 })); g.append(svgEl('circle', { cx: x, cy: y, r: ringR + 2, fill: 'none', stroke: color, 'stroke-width': 1.0, 'stroke-dasharray': '1.6 1.8' })); }
      else g.append(svgEl('circle', { cx: x, cy: y, r: ringR, fill: 'none', stroke: color, 'stroke-width': 1.5 }));
      svgMarker(p.marker || 'circle', x, y, r, color).forEach(e => g.append(e));
      g.append(svgEl('circle', { cx: x, cy: y, r: 10, fill: 'transparent' }));
      return g;
    }
    const labelRects = [];
    function placeLabel(lx, ly, lw) {
      for (const [dx, dy] of [[0, 0], [0, -14], [0, 13], [26, 0], [-26, 0], [0, 25], [0, -26], [48, -13], [-48, -13]]) {
        const nx = lx + dx, ny = ly + dy;
        const r = [nx - 2, ny - 2, nx + lw + 2, ny + 14];
        if (labelRects.every(q => r[2] < q[0] || r[0] > q[2] || r[3] < q[1] || r[1] > q[3])) { labelRects.push(r); return [nx, ny]; }
      }
      labelRects.push([lx - 2, ly - 2, lx + lw + 2, ly + 14]);
      return [lx, ly];
    }
    (vis.edges || []).forEach((e) => {
      const g = svgEl('g', { class: 'pdv-edge' + (e.broken ? ' broken' : '') + (e.kind === 'back' || e.kind === 'self' ? ' loop' : '') + (e.kind === 'self' ? ' self' : ''), 'data-id': e.id });
      const pts = e.points || [];
      const d = pts.map((p, i) => (i ? 'L ' : 'M ') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' ');
      const hit = svgEl('path', { class: 'pdv-edge-hit', d });
      const line = svgEl('path', { class: 'pdv-edge-line', d, 'marker-end': markerFor(e) });
      const ecol = e.broken ? COLORS.red : (e.schema_color || COLORS.blue);
      line.style.stroke = ecol;
      line.style.strokeWidth = (e.broken || e.kind === 'back' || e.kind === 'self') ? '2.6px' : '1.8px';
      line.style.strokeDasharray = e.broken ? '6 4' : ((e.line_dash || []).join(' '));
      line.dataset.schema = e.schema || ''; line.dataset.eventKind = e.event_kind || ''; line.dataset.sem = e.sem || '';
      g.dataset.schema = e.schema || ''; g.dataset.eventKind = e.event_kind || ''; g.dataset.sem = e.sem || '';
      g.append(line, hit);
      // label at longest segment
      let best = 0, bestLen = -1;
      for (let i = 0; i < pts.length - 1; i++) {
        const len = Math.abs(pts[i + 1][0] - pts[i][0]) + Math.abs(pts[i + 1][1] - pts[i][1]);
        if (len > bestLen) { bestLen = len; best = i; }
      }
      if (pts.length >= 2) {
        const midx = (pts[best][0] + pts[best + 1][0]) / 2, midy = (pts[best][1] + pts[best + 1][1]) / 2;
        const stag = (e.schema_short ? e.schema_short + '·' : '') + e.stream;
        const label = e.broken ? '✕ 断流 ' + stag : (e.kind === 'back' ? 'R9 闭环[' + stag + '/' + (e.sem || 'snapshot') + ']' : (e.kind === 'self' ? '自环[' + stag + ']' : stag));
        const lw = Math.min(200, Math.max(40, label.length * 5.5 + 12));
        let [lx, ly] = placeLabel(midx - lw / 2, Math.abs(pts[best + 1][1] - pts[best][1]) < 2 ? midy - 14 : midy - 7, lw);
        const lg = svgEl('g', { class: 'pdv-edge-label' });
        const rect = svgEl('rect', { x: lx, y: ly, width: lw, height: 13, rx: 2 });
        rect.style.stroke = ecol; rect.style.fill = '#07101b';
        const txt = svgEl('text', { x: lx + 5, y: ly + 10 });
        txt.style.fill = ecol;
        txt.textContent = label;
        lg.append(rect, txt);
        lg.addEventListener('click', (ev) => { ev.stopPropagation(); select({ type: 'edge', id: e.id }); });
        g.append(lg);
      }
      g.addEventListener('click', (ev) => { ev.stopPropagation(); select({ type: 'edge', id: e.id }); });
      const tt = svgEl('title'); tt.textContent = `${e.src} → ${e.dst} · ${e.stream} · 类型=${e.schema || '?'} · 事件=${e.event_kind || '?'} · sem=${e.sem || '?'} · 背压=${e.backpressure || '?'}` + (e.broken ? '（断流）' : '');
      g.append(tt);
      edgeLayer.append(g);
      edgeEls.set(e.id, g);
    });

    (vis.nodes || []).forEach((n) => {
      const g = svgEl('g', { class: 'pdv-node ' + (n.status || 'unverified'), 'data-id': n.id });
      g.append(svgEl('rect', { class: 'pdv-card', x: n.x, y: n.y, width: n.w, height: n.h, rx: 8 }));
      const title = svgEl('text', { class: 'pdv-title', x: n.x + 12, y: n.y + 22 }); title.textContent = n.id;
      const role = svgEl('text', { class: 'pdv-role', x: n.x + 12, y: n.y + 38 }); role.textContent = (n.role || '—') + ' · ' + (n.category || '—');
      const formTag = svgEl('rect', { class: 'pdv-form-tag', x: n.x + n.w - 58, y: n.y + 10, width: 46, height: 17, rx: 3 });
      const formTxt = svgEl('text', { class: 'pdv-form-text', x: n.x + n.w - 35, y: n.y + 22 }); formTxt.textContent = n.form;
      const dot = svgEl('circle', { cx: n.x + n.w - 16, cy: n.y + 36, r: 4, fill: n.status === 'green' ? '#2ecc71' : n.status === 'red' ? '#e74c3c' : '#6b7787' });
      g.append(title, role, formTag, formTxt, dot);
      const primary = (n.out_ports || []).find(p => p.schema) || (n.in_ports || []).find(p => p.schema);
      if (primary) {
        g.append(svgEl('rect', { x: n.x + 4, y: n.y + 1.5, width: n.w - 8, height: 3, rx: 1, fill: primary.schema_color }));
        g.append(svgEl('rect', { x: n.x + n.w - 132, y: n.y + 9, width: 56, height: 15, rx: 3, fill: '#0a111b', stroke: primary.schema_color, 'stroke-width': 1 }));
        const st = svgEl('text', { x: n.x + n.w - 104, y: n.y + 20, fill: primary.schema_color, 'font-size': 8, 'text-anchor': 'middle', 'font-weight': 700 });
        st.textContent = primary.schema_short || (primary.schema || '').slice(0, 7);
        g.append(st);
      }
      // breakpoint badge
      if (n.breakpoint) {
        const bg = svgEl('rect', { class: 'pdv-bp-box', x: n.x + n.w - 96, y: n.y - 15, width: 94, height: 16, rx: 3 });
        const bt = svgEl('text', { class: 'pdv-bp-text', x: n.x + n.w - 91, y: n.y - 4 }); bt.textContent = '◆ R9 延迟打断点';
        const bp = svgEl('g'); bp.append(bg, bt);
        bp.style.cursor = 'pointer';
        bp.addEventListener('click', (ev) => { ev.stopPropagation(); const b = (vis.breakpoints || []).find(x => x.node === n.id && x.kind === 'r9'); select({ type: 'breakpoint', id: b ? b.id : n.id }); });
        g.append(bp);
      }
      // ports
      const inP = n.in_ports || [], outP = n.out_ports || [];
      const startY = n.y + 54 + 9.5;
      if (!inP.length) { const t = svgEl('text', { class: 'pdv-port-in', x: n.x + 12, y: startY + 3 }); t.textContent = '○ 无输入'; t.style.fill = '#4a5568'; g.append(t); }
      inP.slice(0, 7).forEach((p, i) => {
        const cy = startY + i * 19;
        const sock = socketEl(n.x, cy, { ...p, node: n.id }, 'in');
        sock.addEventListener('click', (ev) => { ev.stopPropagation(); select({ type: 'port', id: n.id + '|in|' + p.stream, node: n.id, stream: p.stream, kind: 'in' }); });
        const ptitle = svgEl('title'); ptitle.textContent = `输入 ${p.stream} · 类型=${p.schema || '?'} · 事件=${p.event_kind || '?'} · 族=${p.port_family || 'Normal'}(${p.marker || 'circle'}) · sem=${p.sem || '?'} · 背压=${p.bp || p.backpressure || '?'}`;
        sock.append(ptitle);
        const tx = svgEl('text', { class: 'pdv-port-in', x: n.x + 11, y: cy + 3.5 }); tx.textContent = clip(p.stream, 20); if (p.schema_color) tx.style.fill = p.schema_color;
        g.append(sock, tx);
        portEls.set(n.id + '|in|' + p.stream, sock);
      });
      if (!outP.length) { const t = svgEl('text', { class: 'pdv-port-out', x: n.x + n.w - 12, y: startY + 3 }); t.textContent = '无输出 ●'; t.style.fill = '#4a5568'; g.append(t); }
      outP.slice(0, 7).forEach((p, i) => {
        const cy = startY + i * 19;
        const sock = socketEl(n.x + n.w, cy, { ...p, node: n.id }, 'out');
        sock.addEventListener('click', (ev) => { ev.stopPropagation(); select({ type: 'port', id: n.id + '|out|' + p.stream, node: n.id, stream: p.stream, kind: 'out' }); });
        const ptitle = svgEl('title'); ptitle.textContent = `输出 ${p.stream} · 类型=${p.schema || '?'} · 事件=${p.event_kind || '?'} · 族=${p.port_family || 'Normal'}(${p.marker || 'circle'}) · sem=${p.sem || '?'} · 背压=${p.bp || p.backpressure || '?'}`;
        sock.append(ptitle);
        const tx = svgEl('text', { class: 'pdv-port-out', x: n.x + n.w - 11, y: cy + 3.5, 'text-anchor': 'end' }); tx.textContent = clip(p.stream, 20); if (p.schema_color) tx.style.fill = p.schema_color;
        g.append(sock, tx);
        portEls.set(n.id + '|out|' + p.stream, sock);
      });
      if (n.state_schema) {
        const stx = svgEl('text', { class: 'pdv-state', x: n.x + 12, y: n.y + n.h - 7 }); stx.textContent = 'state: ' + clip(n.state_schema, 36);
        g.append(stx);
        g.append(svgEl('line', { x1: n.x + 10, y1: n.y + n.h - 22, x2: n.x + n.w - 10, y2: n.y + n.h - 22, stroke: '#22314a', 'stroke-width': 1 }));
      }
      g.addEventListener('click', (ev) => { ev.stopPropagation(); select({ type: 'node', id: n.id }); });
      const tt = svgEl('title'); tt.textContent = `${n.id} · ${n.role} · ${n.form} ${n.form_label}`;
      g.append(tt);
      nodeLayer.append(g);
      nodeEls.set(n.id, g);
    });

    // ------------- viewport fit/zoom/pan
    function fit() {
      const r = stage.getBoundingClientRect();
      const bb = vis.bounds || { x: 0, y: 0, w: 1600, h: 1100 };
      let x0 = 0, y0 = 0, x1 = bb.w || 1600, y1 = bb.h || 1100;
      if (vis.boundary) {
        const outsideN = ((vis.boundary.protocol || {}).outside || []).length;
        x0 = bb.x - 54 - (outsideN ? 332 : 0);
        y0 = bb.y - 194;
        x1 = bb.x - 54 + Math.max((bb.w || 1500) + 150, 900);
        y1 = bb.y - 156 + Math.max((bb.h || 600) + 220, 720);
      }
      const w = x1 - x0, h = y1 - y0;
      const k = Math.max(0.05, Math.min(4.0, Math.min((r.width - 24) / w, (r.height - 24) / h)));
      state.transform = { k, tx: (r.width - w * k) / 2 - x0 * k, ty: (r.height - h * k) / 2 - y0 * k };
      applyTransform();
    }
    function applyTransform() {
      const { k, tx, ty } = state.transform;
      viewport.setAttribute('transform', `translate(${tx.toFixed(2)} ${ty.toFixed(2)}) scale(${k.toFixed(4)})`);
      svg.classList.toggle('show-labels', k >= 0.85);
    }
    function zoomAt(factor, cx, cy) {
      const r = svg.getBoundingClientRect();
      const x = cx === undefined ? r.width / 2 : cx, y = cy === undefined ? r.height / 2 : cy;
      const t = state.transform;
      const k2 = Math.max(0.05, Math.min(4.0, t.k * factor));
      const ratio = k2 / t.k;
      state.transform = { k: k2, tx: x - (x - t.tx) * ratio, ty: y - (y - t.ty) * ratio };
      applyTransform();
    }
    svg.addEventListener('wheel', (ev) => {
      ev.preventDefault();
      const r = svg.getBoundingClientRect();
      zoomAt(ev.deltaY < 0 ? 1.12 : 1 / 1.12, ev.clientX - r.left, ev.clientY - r.top);
    }, { passive: false });
    let drag = null;
    svg.addEventListener('pointerdown', (ev) => {
      if (ev.target.closest && ev.target.closest('.pdv-node, .pdv-edge, .pdv-edge-label')) return;
      drag = { x: ev.clientX, y: ev.clientY, tx: state.transform.tx, ty: state.transform.ty };
      svg.classList.add('dragging'); svg.setPointerCapture(ev.pointerId);
    });
    svg.addEventListener('pointermove', (ev) => {
      if (!drag) return;
      state.transform.tx = drag.tx + ev.clientX - drag.x;
      state.transform.ty = drag.ty + ev.clientY - drag.y;
      applyTransform();
    });
    svg.addEventListener('pointerup', () => { drag = null; svg.classList.remove('dragging'); });
    svg.addEventListener('click', () => select(null));
    zoom.querySelector('[data-act=in]').onclick = () => { zoomAt(1.2); notify('协议设计界面放大 · zoom ' + state.transform.k.toFixed(2) + '×', true); };
    zoom.querySelector('[data-act=out]').onclick = () => { zoomAt(1 / 1.2); notify('协议设计界面缩小 · zoom ' + state.transform.k.toFixed(2) + '×', true); };
    btnFit.onclick = () => { fit(); notify('协议设计界面已适应全部内容 · zoom ' + state.transform.k.toFixed(2) + '×', true); };

    // ------------- selection / highlight / inspector
    function connectedEdges(id) {
      return new Set((vis.edges || []).filter(e => e.src === id || e.dst === id).map(e => e.id));
    }
    function select(sel) {
      state.selected = sel;
      state.rule = sel && sel.type === 'rule' ? sel.id : null;
      state.form = sel && sel.type === 'form' ? sel.id : null;
      state.ext = sel && sel.type === 'external' ? sel.id : null;
      applyHighlight();
      renderInspector();
    }
    function matchQuery(n, e) {
      if (!state.query) return true;
      const q = state.query;
      if (n) return (n.id + ' ' + (n.role || '') + ' ' + n.form + ' ' + (n.in_ports || []).map(p => p.stream).join(' ') + ' ' + (n.out_ports || []).map(p => p.stream).join(' ')).toLowerCase().includes(q);
      if (e) return (e.id + ' ' + e.src + ' ' + e.dst + ' ' + e.stream).toLowerCase().includes(q);
      return true;
    }
    function applyHighlight() {
      let keepNodes = null, keepEdges = null, focusStream = null, activeRule = null;
      const sel = state.selected;
      if (sel) {
        if (sel.type === 'node') {
          keepNodes = new Set([sel.id]); keepEdges = connectedEdges(sel.id);
          for (const e of (vis.edges || [])) { if (e.src === sel.id) keepNodes.add(e.dst); if (e.dst === sel.id) keepNodes.add(e.src); }
        } else if (sel.type === 'edge') {
          const e = (vis.edges || []).find(x => x.id === sel.id);
          keepNodes = new Set(e ? [e.src, e.dst] : []); keepEdges = new Set([sel.id]);
        } else if (sel.type === 'port') {
          keepNodes = new Set([sel.node]); keepEdges = new Set(); focusStream = sel.stream;
          for (const e of (vis.edges || [])) if ((e.src === sel.node && e.src_port === (sel.kind === 'out' ? e.src_port : -1)) || e.stream === sel.stream) { keepEdges.add(e.id); keepNodes.add(e.src); keepNodes.add(e.dst); }
          if (!keepEdges.size) { for (const e of (vis.edges || [])) if (e.stream === sel.stream && (e.src === sel.node || e.dst === sel.node)) keepEdges.add(e.id); }
        } else if (sel.type === 'rule') {
          const t = (vis.rule_targets || {})[sel.id] || {};
          keepNodes = new Set(t.nodes || []); keepEdges = new Set(t.edges || []); activeRule = sel.id;
        } else if (sel.type === 'external') {
          const ext = (vis.external || []).find(x => x.id === sel.id);
          keepNodes = new Set((ext ? ext.consumers : []).map(c => c.node)); keepEdges = new Set(); focusStream = ext ? ext.stream : null;
        } else if (sel.type === 'form') {
          keepNodes = new Set((vis.nodes || []).filter(n => n.form === sel.id).map(n => n.id)); keepEdges = new Set();
        } else if (sel.type === 'breakpoint') {
          const b = (vis.breakpoints || []).find(x => x.id === sel.id);
          keepNodes = new Set(b ? [b.node] : []); keepEdges = new Set(b && b.edge ? [b.edge] : []);
        }
      }
      // filter restrict
      if (state.filter !== 'all') {
        let fN = new Set(), fE = new Set();
        if (state.filter === 'loop') {
          fE = new Set((vis.edges || []).filter(e => e.kind === 'back' || e.kind === 'self').map(e => e.id));
          fN = new Set((vis.nodes || []).filter(n => n.cycle || n.breakpoint).map(n => n.id));
        } else if (state.filter === 'broken') {
          fE = new Set((vis.edges || []).filter(e => e.broken).map(e => e.id));
          fN = new Set((vis.edges || []).filter(e => e.broken).flatMap(e => [e.src, e.dst]));
        } else if (state.filter === 'green') {
          fN = new Set((vis.nodes || []).filter(n => n.status === 'green').map(n => n.id));
          fE = new Set((vis.edges || []).filter(e => e.broken === false).map(e => e.id));
        }
        keepNodes = keepNodes ? new Set([...keepNodes].filter(x => fN.has(x))) : fN;
        keepEdges = keepEdges ? new Set([...keepEdges].filter(x => fE.has(x))) : fE;
      }
      // query restrict
      if (state.query) {
        const qN = new Set((vis.nodes || []).filter(n => matchQuery(n)).map(n => n.id));
        const qE = new Set((vis.edges || []).filter(e => matchQuery(null, e)).map(e => e.id));
        keepNodes = keepNodes ? new Set([...keepNodes].filter(x => qN.has(x))) : qN;
        if (!keepNodes.size) keepNodes = qN;
        keepEdges = keepEdges ? new Set([...keepEdges].filter(x => qE.has(x))) : qE;
      }
      (vis.nodes || []).forEach(n => {
        const g = nodeEls.get(n.id);
        const dim = (keepNodes && !keepNodes.has(n.id)) || (state.query && !matchQuery(n) && !(keepNodes && keepNodes.has(n.id)));
        g.classList.toggle('dim', !!dim);
        g.classList.toggle('selected', !!(sel && sel.type === 'node' && sel.id === n.id));
      });
      (vis.edges || []).forEach(e => {
        const g = edgeEls.get(e.id);
        const dim = (keepEdges && !keepEdges.has(e.id)) || (state.query && !matchQuery(null, e) && !(keepEdges && keepEdges.has(e.id)));
        g.classList.toggle('dim', !!dim);
        g.classList.toggle('selected', !!(sel && sel.type === 'edge' && sel.id === e.id));
      });
      // port sockets focus
      portEls.forEach((sock, key) => sock.classList.toggle('focus', !!focusStream && key.includes('|' + focusStream)));
      document.querySelectorAll('.pdv-rule').forEach(b => b.classList.toggle('active', b.dataset.rule === activeRule));
      document.querySelectorAll('.pdv-form').forEach(b => b.classList.toggle('active', b.dataset.form === state.form));
      document.querySelectorAll('.pdv-ext').forEach(b => b.classList.toggle('active', b.dataset.ext === state.ext));
    }

    function kv(dl, k, v) { dl.append(el('dt', '', k), el('dd', '', v)); }
    function ruleChips(box, n, e) {
      (vis.rules || []).forEach(r => {
        const t = (vis.rule_targets || {})[r.id] || {};
        const hit = (n && (t.nodes || []).includes(n.id)) || (e && (t.edges || []).includes(e.id));
        if (hit) { const c = el('span', 'pdv-chip', r.id + ' · ' + r.name); c.onclick = () => select({ type: 'rule', id: r.id }); box.append(c); }
      });
    }
    function renderInspector() {
      right.innerHTML = '';
      const sel = state.selected;
      const box = el('div');
      const h3 = el('h3'); const sub = el('div', 'sub');
      box.append(h3, sub);
      const dl = el('dl', 'pdv-kv');
      if (!sel) {
        h3.textContent = '协议设计总览';
        sub.textContent = '点击左侧规则/形态或画布节点、端口、连线查看详情';
        kv(dl, '统一体', String(st.nodes || 0));
        kv(dl, '流契约', String(st.edges || 0));
        kv(dl, '外部端口', String(st.external || 0));
        kv(dl, '断点', (vis.breakpoints || []).map(b => b.label).join('；') || '无');
        kv(dl, '规则', 'R1–R16（点击左侧逐条高亮）');
        box.append(dl);
        box.append(el('div', 'pdv-sep'));
        box.append(el('div', 'pdv-h', '断点定位'));
        (vis.breakpoints || []).forEach(b => {
          const row = el('div', 'pdv-portrow');
          row.append(el('code', '', b.label), el('span', '', b.rule));
          row.onclick = () => select({ type: 'breakpoint', id: b.id });
          box.append(row);
        });
        box.append(el('div', 'pdv-sep'));
        box.append(el('div', 'pdv-note', '操作：滚轮缩放、空白处拖拽平移；点击节点看 8 字段与端口；点击端口看该流契约；点击规则 R1–R16 或 32 形态高亮相关统一体/连线。'));
      } else if (sel.type === 'node') {
        const n = (vis.nodes || []).find(x => x.id === sel.id);
        if (!n) { right.append(box); return; }
        h3.textContent = n.id;
        sub.textContent = `${n.role} · ${n.form} ${n.form_label}`;
        const chips = el('div', 'pdv-chips');
        chips.append(el('span', 'pdv-chip ' + (n.status === 'green' ? 'ok' : n.status === 'red' ? 'bad' : ''), n.status === 'green' ? '六件事全过' : n.status === 'red' ? '未过/异常' : '未验证'));
        if (n.breakpoint) chips.append(el('span', 'pdv-chip loop', '◆ R9 打断点'));
        if (n.cycle) chips.append(el('span', 'pdv-chip loop', '闭环成员'));
        box.append(chips);
        kv(dl, 'fn', n.fn || '—');
        kv(dl, 'counters', `in ${n.counters.in} / out ${n.counters.out}`);
        kv(dl, 'state', n.state_schema || '—');
        kv(dl, 'timer', (n.timer || []).join(', ') || '—');
        kv(dl, 'children', String(n.children_count || 0));
        box.append(dl);
        box.append(el('div', 'pdv-h', '输入端口（点击流名高亮连线）'));
        const inList = el('div', 'pdv-portlist');
        (n.in_ports || []).forEach(p => {
          const row = el('div', 'pdv-portrow');
          row.append(el('code', '', `${GLYPH[p.marker] || '●'} ${p.schema_short ? p.schema_short + '·' : ''}${p.stream}`), el('span', '', `${p.event_kind || '?'} · sem=${p.sem || '?'} · 族${p.port_family || 'Normal'} · 背压${p.bp || p.backpressure || '?'}${p.external ? ' · 外部' : ''}`));
          row.onclick = () => select({ type: 'port', id: n.id + '|in|' + p.stream, node: n.id, stream: p.stream, kind: 'in' });
          inList.append(row);
        });
        if (!(n.in_ports || []).length) inList.append(el('div', 'pdv-empty', '无输入'));
        box.append(inList);
        box.append(el('div', 'pdv-h', '输出端口'));
        const outList = el('div', 'pdv-portlist');
        (n.out_ports || []).forEach(p => {
          const row = el('div', 'pdv-portrow');
          row.append(el('code', '', `${p.schema_short ? p.schema_short + '·' : ''}${p.stream} ${GLYPH[p.marker] || '●'}`), el('span', '', `${p.event_kind || '?'} · sem=${p.sem || '?'} · 族${p.port_family || 'Normal'} · 背压${p.bp || p.backpressure || '?'} · ${(p.consumers || []).length} 消费`));
          row.onclick = () => select({ type: 'port', id: n.id + '|out|' + p.stream, node: n.id, stream: p.stream, kind: 'out' });
          outList.append(row);
        });
        if (!(n.out_ports || []).length) outList.append(el('div', 'pdv-empty', '无输出'));
        box.append(outList);
        box.append(el('div', 'pdv-h', '六件事'));
        const sixWrap = el('div', 'pdv-chips');
        Object.entries(n.six || {}).forEach(([k, v]) => sixWrap.append(el('span', 'pdv-chip ' + (v ? 'ok' : 'bad'), k.split('_')[0] + (v ? ' ✓' : ' ✗'))));
        if (!Object.keys(n.six || {}).length) sixWrap.append(el('span', 'pdv-chip', '未验证'));
        box.append(sixWrap);
        box.append(el('div', 'pdv-h', '适用规则（点击高亮）'));
        const rc = el('div', 'pdv-chips'); ruleChips(rc, n, null); box.append(rc);
      } else if (sel.type === 'edge') {
        const e = (vis.edges || []).find(x => x.id === sel.id);
        if (!e) { right.append(box); return; }
        h3.textContent = e.stream;
        sub.textContent = `${e.src} → ${e.dst}`;
        const chips = el('div', 'pdv-chips');
        if (e.broken) chips.append(el('span', 'pdv-chip bad', '✕ 断流')); else chips.append(el('span', 'pdv-chip ok', '正常'));
        if (e.kind === 'back' || e.kind === 'self') chips.append(el('span', 'pdv-chip loop', 'R9 闭环'));
        box.append(chips);
        kv(dl, '来源端口', `${e.src} · #${e.src_port + 1}`);
        kv(dl, '目的端口', `${e.dst} · #${e.dst_port + 1}`);
        kv(dl, '数据类型', e.schema || '—');
        kv(dl, '事件种类', `${e.event_kind || '—'}（粒子 ${e.event_marker || 'circle'}，线色 ${e.schema_color || '—'}）`);
        kv(dl, '端口族', `${e.port_family || '—'}（标记 ${e.port_marker || 'circle'}）`);
        kv(dl, 'sem / 线型', `${e.sem || e.payload || '—'}（${JSON.stringify(e.line_dash || null)}）`);
        kv(dl, 'payload', e.payload || '—');
        kv(dl, 'backpressure', e.backpressure || '—');
        kv(dl, '路由', e.kind === 'back' ? '底部回环（延迟打断后回注）' : (e.kind === 'self' ? '自环回流' : '正交避障'));
        box.append(dl);
        box.append(el('div', 'pdv-h', '适用规则'));
        const rc = el('div', 'pdv-chips'); (e.rules || []).forEach(rid => { const r = (vis.rules || []).find(x => x.id === rid); const c = el('span', 'pdv-chip', rid + (r ? ' · ' + r.name : '')); c.onclick = () => select({ type: 'rule', id: rid }); rc.append(c); }); box.append(rc);
        if (e.kind === 'back' || e.kind === 'self') {
          box.append(el('div', 'pdv-rule-detail'));
          box.lastChild.innerHTML = '<b>R9 闭环打断点</b><br>反馈闭环经延迟统一体打断；底层回路以琥珀色虚线/实线从底部绕回源端口。';
        }
      } else if (sel.type === 'port') {
        const n = (vis.nodes || []).find(x => x.id === sel.node);
        h3.textContent = (sel.kind === 'in' ? '输入端口 · ' : '输出端口 · ') + sel.stream;
        sub.textContent = sel.node;
        const list = (sel.kind === 'in' ? (n.in_ports || []) : (n.out_ports || [])).filter(p => p.stream === sel.stream);
        const rows = el('div', 'pdv-portlist');
        list.forEach(p => {
          const row = el('div', 'pdv-portrow');
          row.append(el('code', '', `#${p.i + 1} ${p.stream}`), el('span', '', sel.kind === 'in' ? p.backpressure : (p.consumers || []).length + ' 消费'));
          rows.append(row);
        });
        box.append(rows);
        const rel = (vis.edges || []).filter(e => e.stream === sel.stream && (e.src === sel.node || e.dst === sel.node));
        box.append(el('div', 'pdv-h', '关联连线'));
        const rl = el('div', 'pdv-portlist');
        rel.forEach(e => { const row = el('div', 'pdv-portrow'); row.append(el('code', '', `${e.src} → ${e.dst}`), el('span', '', e.kind)); row.onclick = () => select({ type: 'edge', id: e.id }); rl.append(row); });
        if (!rel.length) rl.append(el('div', 'pdv-empty', '外部边界端口（无内部连线）'));
        box.append(rl);
        const ext = (vis.external || []).find(x => x.stream === sel.stream);
        if (ext) {
          box.append(el('div', 'pdv-h', '外部边界契约'));
          const d2 = el('dl', 'pdv-kv'); kv(d2, 'kind', ext.kind || '—'); kv(d2, 'consumers', (ext.consumers || []).map(c => c.node).join(', ')); box.append(d2);
        }
      } else if (sel.type === 'rule') {
        const r = (vis.rules || []).find(x => x.id === sel.id);
        const t = (vis.rule_targets || {})[sel.id] || {};
        h3.textContent = sel.id + ' · ' + (r ? r.name : '');
        sub.textContent = `目标：${(t.nodes || []).length} 个统一体 · ${(t.edges || []).length} 条连线`;
        box.append(el('div', 'pdv-rule-detail'));
        box.lastChild.innerHTML = '<b>' + sel.id + '</b> ' + (r ? r.name : '') + '<br>已高亮该规则覆盖的节点/连线；点击空白处清除。';
        box.append(el('div', 'pdv-h', '命中统一体'));
        const nl = el('div', 'pdv-portlist');
        (t.nodes || []).forEach(id => { const row = el('div', 'pdv-portrow'); row.append(el('code', '', id), el('span', '', '节点')); row.onclick = () => select({ type: 'node', id }); nl.append(row); });
        if (!(t.nodes || []).length) nl.append(el('div', 'pdv-empty', '该规则无直接节点目标'));
        box.append(nl);
        box.append(el('div', 'pdv-h', '命中连线'));
        const elist = el('div', 'pdv-portlist');
        (t.edges || []).forEach(id => { const e = (vis.edges || []).find(x => x.id === id); const row = el('div', 'pdv-portrow'); row.append(el('code', '', e ? e.stream : id), el('span', '', e ? e.src + '→' + e.dst : '')); row.onclick = () => select({ type: 'edge', id }); elist.append(row); });
        if (!(t.edges || []).length) elist.append(el('div', 'pdv-empty', '该规则无直接连线目标'));
        box.append(elist);
      } else if (sel.type === 'external') {
        const ext = (vis.external || []).find(x => x.id === sel.id);
        if (!ext) { right.append(box); return; }
        h3.textContent = ext.stream;
        sub.textContent = '外部边界端口 · ' + (ext.kind || 'external');
        const d = el('dl', 'pdv-kv'); kv(d, 'schema', ext.schema || '—'); kv(d, 'backpressure', ext.backpressure || '—'); kv(d, 'capacity', String(ext.capacity || '—')); box.append(d);
        box.append(el('div', 'pdv-h', '消费端口（点击节点定位）'));
        const list = el('div', 'pdv-portlist');
        (ext.consumers || []).forEach(c => { const row = el('div', 'pdv-portrow'); row.append(el('code', '', `#${c.port + 1} ${c.node}`), el('span', '', '输入')); row.onclick = () => select({ type: 'node', id: c.node }); list.append(row); });
        box.append(list);
        box.append(el('div', 'pdv-note', '外部端口不经过内部流连线；点击该端口会在图中高亮全部消费统一体及对应插口。'));
      } else if (sel.type === 'form') {
        const f = (vis.forms || []).find(x => x.form === sel.id);
        const ns = (vis.nodes || []).filter(n => n.form === sel.id);
        h3.textContent = sel.id + ' · ' + (f ? f.name : '');
        sub.textContent = (f && f.legal ? '合法形态' : '非法形态') + ' · 命中 ' + ns.length + ' 个统一体';
        box.append(el('div', 'pdv-rule-detail'));
        box.lastChild.innerHTML = (f && f.legal ? '<b>合法</b>' : '<b>非法</b>') + '：5 位可变字段 state/subscribe/produce/timer/children 的组合。';
        const list = el('div', 'pdv-portlist');
        ns.forEach(n => { const row = el('div', 'pdv-portrow'); row.append(el('code', '', n.id), el('span', '', n.role)); row.onclick = () => select({ type: 'node', id: n.id }); list.append(row); });
        if (!ns.length) list.append(el('div', 'pdv-empty', '当前配置无此形态统一体'));
        box.append(list);
      } else if (sel.type === 'breakpoint') {
        const b = (vis.breakpoints || []).find(x => x.id === sel.id);
        h3.textContent = b ? b.label : '断点';
        sub.textContent = b ? b.rule : '';
        box.append(el('div', 'pdv-rule-detail', b ? b.detail : ''));
        if (b) {
          const btn = el('button', 'pdv-btn', '定位节点 ' + b.node);
          btn.onclick = () => select({ type: 'node', id: b.node });
          box.append(btn);
        }
      }
      box.append(el('div', 'pdv-sep'));
      right.append(box);
      const clearBtn = el('button', 'pdv-btn', '清除选中 / 回到总览');
      clearBtn.onclick = () => select(null);
      right.append(clearBtn);
    }

    renderInspector();
    applyHighlight();
    requestAnimationFrame(fit);
    if (window.ResizeObserver) {
      let raf = 0;
      const ro = new ResizeObserver(() => { cancelAnimationFrame(raf); raf = requestAnimationFrame(fit); });
      ro.observe(stage);
    }
  }

  window.ProtocolDesignView = { mount, highlightNode: (id) => { if (!selectFn || !id) return false; selectFn({ type: 'node', id }); return true; } };
})();
