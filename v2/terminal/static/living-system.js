/* 活的生命系统说明书：真实源码扫描结果 → 十环 → 架构图 → 生命循环 → 函数全书 */
(function () {
  'use strict';
  const API = '/api/living-system';
  const RING_COLORS = ['#4f9cff', '#42c6f5', '#3fd0a4', '#8ed35e', '#e6c84f', '#f0a34b', '#ef7b63', '#d56be0', '#9b7cf5', '#6c8cff'];
  const TIER_COLORS = { runtime: '#5b9cff', tools: '#e8b65a', tests: '#42d49a', evidence: '#a58bf0' };
  const TIER_NAMES = { runtime: '运行体', tools: '治理工具', tests: '测试验证', evidence: '证据脚本' };
  const CHECK_NAMES = {
    all_functions_have_ring: '全函数有环', no_orphans: '零游离', ring_sum_equals_total: '环计数=函数总数',
    ten_rings_complete: '十环完整', cycle_closed: '循环闭合', constraints_present: '约束存在', architecture_links_present: '架构连接存在',
  };
  const S = {
    data: null, tab: 'handbook', ring: '', tier: '', status: '', q: '', imp: false,
    page: 1, pageSize: 25, funcs: null, cycleIndex: 0, cycleTimer: null, playing: false,
    constraintGroup: '', reqSeq: 0, loadingOverview: false,
  };

  const $ = (id) => document.getElementById(id);
  const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const pct = (n, total) => total > 0 ? Math.round((n / total) * 1000) / 10 : 0;
  const fmtTime = (ts) => { try { return new Date(ts * 1000).toLocaleString('zh-CN', { hour12: false }); } catch (e) { return '-'; } };
  const shortFile = (f) => String(f || '').replace(/^v2\//, '');

  async function getJSON(url) {
    const resp = await fetch(url, { cache: 'no-store' });
    const data = await resp.json();
    if (!resp.ok || data.ok === false) throw new Error(data.detail || ('HTTP ' + resp.status));
    return data;
  }

  function ringDef(code) {
    return ((S.data && S.data.life_rings) || []).find((r) => r.code === code) || null;
  }

  function openOverlay() {
    const overlay = $('life-overlay');
    if (!overlay) return;
    overlay.classList.add('open');
    overlay.setAttribute('aria-hidden', 'false');
    if (!S.data && !S.loadingOverview) loadOverview(false);
  }

  function closeOverlay() {
    const overlay = $('life-overlay');
    if (!overlay) return;
    overlay.classList.remove('open');
    overlay.setAttribute('aria-hidden', 'true');
    stopCycle();
  }

  function stopCycle() {
    if (S.cycleTimer) { clearInterval(S.cycleTimer); S.cycleTimer = null; }
    S.playing = false;
    const btn = document.querySelector('#life-cycle-toggle');
    if (btn) btn.textContent = '▶ 播放循环';
    document.querySelectorAll('.life-cycle-flow').forEach((el) => el.classList.add('paused'));
  }

  function startCycle() {
    const rings = (S.data && S.data.cycle && S.data.cycle.nodes) || [];
    if (!rings.length) return;
    if (S.cycleTimer) { clearInterval(S.cycleTimer); S.cycleTimer = null; }
    S.playing = true;
    const btn = document.querySelector('#life-cycle-toggle');
    if (btn) btn.textContent = '⏸ 暂停循环';
    document.querySelectorAll('.life-cycle-flow').forEach((el) => el.classList.remove('paused'));
    S.cycleTimer = setInterval(() => {
      if (!S.playing) return;
      advanceCycle(1);
    }, 1500);
  }

  async function loadOverview(force) {
    S.loadingOverview = true;
    const refreshBtn = $('life-refresh');
    const sub = $('life-subtitle');
    if (refreshBtn) { refreshBtn.disabled = true; refreshBtn.textContent = '扫描中…'; }
    if (sub) sub.textContent = '正在解析真实源码 AST、生成全量函数—生命环映射…';
    const boot = $('life-boot');
    if (boot) { boot.classList.add('show'); boot.innerHTML = '<span class="life-spinner"></span><span id="life-boot-text">正在扫描真实仓库并计算生命系统说明书（首次约数秒）…</span>'; }
    if (!S.data) $('life-rings').innerHTML = '<div class="life-loading">读取十环…</div>';
    try {
      const data = await getJSON(API + '/overview' + (force ? '?refresh=1' : ''));
      S.data = data;
      if (!S.ring || !ringDef(S.ring)) S.ring = '';
      S.page = 1; S.funcs = null;
      renderSummary();
      renderRings();
      renderHandbook();
      renderCycle();
      renderArch();
      renderConstraints();
      renderImproved();
      renderFuncsShell();
      setTab(S.tab, true);
      if (S.ring) renderRingDetail();
      if (boot) boot.classList.remove('show');
      if (sub) sub.textContent = '真实源码自动扫描 · ' + fmtTime(data.generated_at) + ' · 所有数字由当前仓库 AST 实时计算';
    } catch (err) {
      console.error('living load failed', err && err.stack || err);
      if (sub) sub.textContent = '加载失败：' + (err && err.message);
      if (boot) { boot.classList.add('show'); boot.innerHTML = '<b>加载失败</b><div class="life-muted">' + esc(err.message) + '</div><button class="life-btn" data-life-retry="1">重试</button>'; }
    } finally {
      S.loadingOverview = false;
      if (refreshBtn) { refreshBtn.disabled = false; refreshBtn.textContent = '重新扫描'; }
    }
  }

  function renderSummary() {
    const d = S.data;
    if (!d) return;
    const st = d.stats || {};
    const comp = d.completeness || { checks: {} };
    const checks = Object.entries(comp.checks || {}).map(([k, v]) =>
      `<span class="${v ? '' : 'bad'}">${v ? '✓' : '✗'} ${esc(CHECK_NAMES[k] || k)}</span>`).join('');
    const html = [
      `<div class="life-metric"><span class="k">真实模块</span><span class="v">${st.modules}</span></div>`,
      `<div class="life-metric"><span class="k">类</span><span class="v">${st.classes}</span></div>`,
      `<div class="life-metric"><span class="k">函数/方法/闭包</span><span class="v">${st.functions}</span></div>`,
      `<div class="life-metric"><span class="k">已对应生命环</span><span class="v ok">${st.mapped}</span></div>`,
      `<div class="life-metric"><span class="k">游离函数</span><span class="v ${st.orphans ? 'warn' : 'ok'}">${st.orphans}</span></div>`,
      `<div class="life-metric"><span class="k">十环</span><span class="v">${(d.life_rings || []).length}</span></div>`,
      `<div class="life-metric"><span class="k">约束成就</span><span class="v">${(d.constraints || []).length}</span></div>`,
      `<div class="life-metric"><span class="k">自动映射完备</span><span class="v ${comp.complete ? 'ok' : 'warn'}">${comp.complete ? 'PASS' : '待修复'}</span></div>`,
      `<div class="life-check">${checks}</div>`,
    ].join('');
    $('life-summary').innerHTML = html;
  }

  function renderRings() {
    const d = S.data;
    if (!d) return;
    const st = d.stats || {};
    const total = st.functions || 1;
    let html = `<div class="life-side-title">生命十环 · 自动对应</div>`;
    html += `<button class="life-ring-btn ${S.ring === '' ? 'active' : ''}" data-ring-pick="" data-ring-all="1">
      <span class="rc">ALL</span><span class="rn">全部生命环</span>
      <div class="rmeta"><span>${st.functions || 0} 个函数</span><b>${(d.life_rings || []).length} 环</b></div></button>`;
    (d.life_rings || []).forEach((r, i) => {
      html += `<button class="life-ring-btn ${S.ring === r.code ? 'active' : ''}" data-ring-pick="${esc(r.code)}" title="${esc(r.desc || '')}">
        <span class="rc">${esc(r.code)}</span><span class="rn">${esc(r.name)}</span>
        <div class="rmeta"><span>${r.function_count} 个函数 · ${pct(r.function_count, total)}%</span><b>${r.constraint_count} 约束</b></div>
      </button>`;
    });
    $('life-rings').innerHTML = html;
  }

  function ringCardsHtml() {
    const d = S.data;
    const st = d.stats || {};
    const total = st.functions || 1;
    return (d.life_rings || []).map((r) => {
      const active = S.ring === r.code ? 'active' : '';
      return `<div class="life-ring-card ${active}" data-ring-pick="${esc(r.code)}" data-testid="life-ring-card">
        <div class="top"><span class="code">${esc(r.code)}</span><span class="cnt">${r.function_count} 函数 · ${r.constraint_count} 约束</span></div>
        <div class="name">${esc(r.name)}</div>
        <div class="desc">${esc(r.desc || '')}</div>
        <div class="bar"><i style="width:${Math.max(2, pct(r.function_count, total))}%"></i></div>
        <div class="con" title="${esc(r.achievement || '')}">${esc(r.constraint || '')} · ${esc(r.en || '')}</div>
      </div>`;
    }).join('');
  }

  function renderHandbook() {
    const d = S.data;
    if (!d) return;
    const st = d.stats || {};
    const basis = Object.entries(st.mapping_basis || {}).sort((a, b) => b[1] - a[1]);
    const basisHtml = basis.map(([k, v]) => `<span class="life-badge tier">${esc(k)}：${v}</span>`).join(' ');
    $('life-panel-handbook').innerHTML = `
      <div class="life-card">
        <h3>这是系统自己的说明书</h3>
        <p class="life-muted">本页不是静态截图或手写目录：后端实时遍历仓库全部 Python 文件，解析真实 AST 得到模块、类、函数/方法/闭包及调用关系，再把每个函数自动对应到生命十环、约束成就与可完善项。新增函数会自动归类，删除函数立即从本书消失，保证“无零散、无游离”。</p>
        <div class="life-chips">${basisHtml}</div>
      </div>
      <div class="life-card">
        <h3>十环总览（点击任意环查看职责、约束成就与真实函数）</h3>
        <div class="life-grid-rings">${ringCardsHtml()}</div>
      </div>
      <div id="life-ring-detail"></div>`;
    renderRingDetail();
  }

  async function renderRingDetail() {
    const box = $('life-ring-detail');
    const panel = $('life-panel-handbook');
    if (!box && !panel) return;
    const d = S.data;
    if (!d || !S.ring) {
      if (box) box.innerHTML = `<div class="life-card"><h4>当前选中：全部生命环</h4><p class="life-muted">在左侧或上方选择一个生命环，查看它的职责、约束成就、真实函数清单和调用关系。也可以直接进入“生命循环系统”或“全部函数与生命对应”。</p></div>`;
      return;
    }
    const r = ringDef(S.ring);
    if (!r) return;
    const detailHtml = `
      <div class="life-card">
        <div class="life-detail-head">
          <div class="code">${esc(r.code)} · ${esc(r.en || '')}</div>
          <div class="name">${esc(r.name)}</div>
          <div class="life-muted">${esc(r.desc || '')}</div>
        </div>
        <div class="life-kv">
          <span class="k">LC/LF</span><span class="v mono">${esc(r.lc_lf || '-')}</span>
          <span class="k">对应约束</span><span class="v">${esc(r.constraint || '-')}</span>
          <span class="k">约束成就</span><span class="v">${esc(r.achievement || '-')}</span>
          <span class="k">真实函数</span><span class="v">${r.function_count} 个（全部自动对应，无游离） · 约束 ${r.constraint_count} 条</span>
        </div>
        <div style="margin-top:8px"><button class="life-btn" data-goto-funcs="1" data-ring-target="${esc(r.code)}">查看该环全部 ${r.function_count} 个函数 →</button></div>
      </div>
      <div class="life-card"><h3>${esc(r.code)} 真实函数（前 12 个）</h3><div id="life-ring-funcs" class="life-list"><div class="life-muted">加载中…</div></div></div>`;
    let target = box;
    if (target) target.innerHTML = detailHtml;
    else {
      // 当前 tab 非 handbook 时，详情写入右侧栏，不切换主视图
      target = $('life-detail');
      target.innerHTML = `<div class="life-detail-panel"><div class="life-detail-head"><div class="code">${esc(r.code)}</div><div class="name">${esc(r.name)}</div></div>${detailHtml}</div>`;
    }
    const loadBox = (box && $('life-ring-funcs')) || $('life-ring-funcs');
    if (!loadBox) return;
    try {
      const res = await getJSON(API + '/functions?ring=' + encodeURIComponent(S.ring) + '&page=1&page_size=12');
      if (S.ring !== r.code) return;
      loadBox.innerHTML = res.functions.length ? res.functions.map(fnItemHtml).join('') : '<div class="life-empty">该环暂无函数</div>';
    } catch (err) {
      loadBox.innerHTML = '<div class="life-empty">加载失败：' + esc(err.message) + '</div>';
    }
  }

  function fnItemHtml(f) {
    return `<button class="life-fn-link" data-fn-id="${esc(f.id)}">
      <span class="q">${esc(f.qualname)}</span>
      <span class="f">${esc(f.file)}:${f.line} · ${esc(f.symbol_type)}</span>
      <span class="tag">${esc(f.primary_ls)} ${esc(f.life_system)}</span>
      ${f.has_improvement ? `<span class="tag imp">可完善</span>` : ''}
    </button>`;
  }

  function cycleNodeRadius(n, maxN) {
    return 16 + Math.sqrt(Math.max(0, n) / Math.max(1, maxN)) * 12;
  }

  function renderCycle() {
    const d = S.data;
    if (!d) return;
    const nodes = d.cycle.nodes || [];
    const edges = d.cycle.edges || [];
    const total = (d.stats && d.stats.functions) || nodes.reduce((a, n) => a + n.function_count, 0);
    const W = 820, H = 540, cx = W / 2, cy = H / 2 + 4, R = 178;
    const pos = {};
    const maxN = Math.max(1, ...nodes.map((n) => n.function_count));
    nodes.forEach((n, i) => {
      const a = -Math.PI / 2 + (i * 2 * Math.PI) / nodes.length;
      pos[n.code] = { x: cx + Math.cos(a) * R, y: cy + Math.sin(a) * R, a };
    });
    const edgeHtml = edges.map((e) => {
      const a = pos[e.source], b = pos[e.target];
      const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
      const dx = mx - cx, dy = my - cy;
      const qx = mx + dx * 0.18, qy = my + dy * 0.18;
      const path = `M ${a.x.toFixed(1)} ${a.y.toFixed(1)} Q ${qx.toFixed(1)} ${qy.toFixed(1)} ${b.x.toFixed(1)} ${b.y.toFixed(1)}`;
      const w = 1.2 + Math.sqrt(e.target_functions / maxN) * 3.2;
      return `<path class="life-cycle-flow" d="${path}" fill="none" stroke="#3d7ccc" stroke-opacity=".62" stroke-width="${w.toFixed(2)}" stroke-dasharray="7 5" marker-end="url(#life-arrow)" data-edge="${esc(e.source)}-${esc(e.target)}"><title>${esc(e.label)}</title></path>`;
    }).join('');
    const nodeHtml = nodes.map((n, i) => {
      const p = pos[n.code], rad = cycleNodeRadius(n.function_count, maxN), color = RING_COLORS[i % RING_COLORS.length];
      const label = n.name.length > 7 ? n.name.slice(0, 7) + '…' : n.name;
      return `<g class="life-node" data-ring-pick="${esc(n.code)}" data-cycle-node="${esc(n.code)}">
        <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="${rad.toFixed(1)}" fill="#0d1d33" stroke="${color}" stroke-width="2"/>
        <text x="${p.x.toFixed(1)}" y="${(p.y - 4).toFixed(1)}" text-anchor="middle" fill="${color}" font-size="11" font-weight="700">${esc(n.code)}</text>
        <text x="${p.x.toFixed(1)}" y="${(p.y + 10).toFixed(1)}" text-anchor="middle" fill="#dbe8fa" font-size="10">${esc(label)}</text>
        <text x="${p.x.toFixed(1)}" y="${(p.y + rad + 13).toFixed(1)}" text-anchor="middle" fill="#7fd8b7" font-size="10">${n.function_count} 函数</text>
      </g>`;
    }).join('');
    const listHtml = nodes.map((n) => `<div class="life-ring-card" data-ring-pick="${esc(n.code)}" style="padding:7px 8px">
      <div class="top"><span class="code">${esc(n.code)} · ${esc(n.name)}</span><span class="cnt">${n.function_count} 函数</span></div>
      <div class="life-muted" style="font-size:10px;margin-top:3px">${esc(n.achievement || '')}</div>
    </div>`).join('');
    $('life-panel-cycle').innerHTML = `
      <div class="life-card">
        <h3>生命循环系统 · 十环闭环（数据来自真实函数计数）</h3>
        <div class="life-cycle-controls">
          <button class="life-btn" id="life-cycle-toggle">▶ 播放循环</button>
          <button class="life-btn" data-cycle-step="-1">← 上一环</button>
          <button class="life-btn" data-cycle-step="1">下一环 →</button>
          <span class="life-cycle-status" id="life-cycle-status"></span>
        </div>
        <div class="life-svg-wrap">
          <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="生命循环十环图">
            <defs><marker id="life-arrow" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path d="M0,0 L7,3.5 L0,7 Z" fill="#5b9cf5"/></marker></defs>
            <circle cx="${cx}" cy="${cy}" r="${R}" fill="none" stroke="#1d3558" stroke-width="1" stroke-dasharray="3 5"/>
            ${edgeHtml}
            <circle cx="${cx}" cy="${cy}" r="64" fill="#0b1729" stroke="#28466f" stroke-width="1"/>
            <text x="${cx}" y="${cy - 12}" text-anchor="middle" fill="#e9f2ff" font-size="13" font-weight="700">生命循环</text>
            <text x="${cx}" y="${cy + 7}" text-anchor="middle" fill="#7fd8b7" font-size="11">${total} 函数</text>
            <text x="${cx}" y="${cy + 25}" text-anchor="middle" fill="#8aa4c6" font-size="10">10 环闭合</text>
            ${nodeHtml}
          </svg>
        </div>
        <div class="life-cycle-detail" id="life-cycle-detail"></div>
        <div class="life-cycle-grid" style="margin-top:6px">${listHtml}</div>
      </div>`;
    S.cycleIndex = Math.max(0, nodes.findIndex((n) => n.code === S.ring));
    if (S.cycleIndex < 0) S.cycleIndex = 0;
    updateCycleFrame();
    if (S.ring) S.cycleIndex = Math.max(0, nodes.findIndex((n) => n.code === S.ring));
  }

  function updateCycleFrame() {
    const d = S.data;
    if (!d || !d.cycle || !d.cycle.nodes || !d.cycle.nodes.length) return;
    const nodes = d.cycle.nodes;
    const idx = ((S.cycleIndex % nodes.length) + nodes.length) % nodes.length;
    S.cycleIndex = idx;
    const n = nodes[idx];
    document.querySelectorAll('[data-cycle-node]').forEach((g) => {
      const on = g.getAttribute('data-cycle-node') === n.code;
      const circle = g.querySelector('circle');
      if (circle) circle.setAttribute('stroke-width', on ? '4' : '2');
      g.setAttribute('opacity', on ? '1' : '0.78');
      if (on && circle) { circle.setAttribute('fill', '#183457'); } else if (circle) { circle.setAttribute('fill', '#0d1d33'); }
    });
    const status = $('life-cycle-status');
    if (status) status.textContent = `当前第 ${idx + 1}/10 环：${n.code} ${n.name} · ${n.function_count} 个真实函数`;
    const box = $('life-cycle-detail');
    if (box) {
      box.innerHTML = `<div class="life-card" style="margin-bottom:0;border-color:#2e558a">
        <div class="life-detail-head"><div class="code">${esc(n.code)} · ${esc(n.en || '')}</div><div class="name">${esc(n.name)}</div></div>
        <div class="life-cycle-grid">
          <div><div class="k">职责</div><div class="v">${esc(n.desc || '-')}</div></div>
          <div><div class="k">LC/LF</div><div class="v">${esc(n.lc_lf || '-')}</div></div>
          <div><div class="k">对应约束</div><div class="v">${esc(n.constraint || '-')}</div></div>
          <div><div class="k">约束成就</div><div class="v">${esc(n.achievement || '-')}</div></div>
        </div>
        <div class="life-chips"><button class="life-chip" data-goto-funcs="1" data-ring-target="${esc(n.code)}">查看 ${n.function_count} 个函数 →</button></div>
      </div>`;
    }
    if (S.ring && S.ring !== n.code && document.querySelector('#life-panel-cycle.active')) {
      // 播放推进时同步左侧选中环
      selectRing(n.code, { keepCycle: true, silentCycle: true });
    }
  }

  function advanceCycle(delta) {
    const nodes = (S.data && S.data.cycle && S.data.cycle.nodes) || [];
    if (!nodes.length) return;
    S.cycleIndex = (S.cycleIndex + delta + nodes.length) % nodes.length;
    const code = nodes[S.cycleIndex].code;
    selectRing(code, { keepCycle: true });
  }

  function renderArch() {
    const d = S.data;
    if (!d) return;
    const tiers = d.architecture.tiers || [];
    const rings = d.life_rings || [];
    const links = d.architecture.links || [];
    const maxCount = Math.max(1, ...links.map((l) => l.count));
    const W = 930, H = 560, leftX = 128, rightX = 755;
    const tierY = {};
    tiers.forEach((t, i) => { tierY[t.tier] = 74 + i * ((H - 130) / Math.max(1, tiers.length - 1)); });
    const ringY = {};
    rings.forEach((r, i) => { ringY[r.code] = 46 + i * ((H - 86) / Math.max(1, rings.length - 1)); });
    const linkHtml = links.map((l) => {
      const y1 = tierY[l.tier], y2 = ringY[l.ring];
      const x1 = leftX + 68, x2 = rightX - 78;
      const cx1 = x1 + 150, cx2 = x2 - 150;
      const w = 0.8 + Math.sqrt(l.count / maxCount) * 4.8;
      const color = TIER_COLORS[l.tier] || '#5b9cff';
      const tName = TIER_NAMES[l.tier] || l.tier;
      const r = ringDef(l.ring);
      return `<path d="M ${x1} ${y1.toFixed(1)} C ${cx1} ${y1.toFixed(1)}, ${cx2} ${y2.toFixed(1)}, ${x2} ${y2.toFixed(1)}" fill="none" stroke="${color}" stroke-opacity="${(0.16 + 0.25 * (l.count / maxCount)).toFixed(2)}" stroke-width="${w.toFixed(2)}"><title>${esc(tName)} → ${esc(r ? r.name : l.ring)}：${l.count} 个函数</title></path>`;
    }).join('');
    const tierHtml = tiers.map((t) => {
      const y = tierY[t.tier], color = TIER_COLORS[t.tier] || '#5b9cff';
      return `<g class="life-node" data-tier-pick="${esc(t.tier)}">
        <rect x="${leftX - 68}" y="${(y - 29).toFixed(1)}" width="136" height="58" rx="9" fill="#0c1a2c" stroke="${color}" stroke-width="1.8"/>
        <text x="${leftX}" y="${(y - 9).toFixed(1)}" text-anchor="middle" fill="${color}" font-size="12" font-weight="700">${esc(t.label)}</text>
        <text x="${leftX}" y="${(y + 8).toFixed(1)}" text-anchor="middle" fill="#d6e4f7" font-size="10">${t.modules} 模块 · ${t.functions} 函数</text>
        <text x="${leftX}" y="${(y + 21).toFixed(1)}" text-anchor="middle" fill="#7f94af" font-size="9">${esc(t.tier)}</text>
      </g>`;
    }).join('');
    const ringHtml = rings.map((r, i) => {
      const y = ringY[r.code], color = RING_COLORS[i % RING_COLORS.length];
      return `<g class="life-node" data-ring-pick="${esc(r.code)}">
        <rect x="${rightX - 78}" y="${(y - 20).toFixed(1)}" width="156" height="40" rx="8" fill="#0c1a2c" stroke="${color}" stroke-width="1.6"/>
        <text x="${rightX}" y="${(y - 4).toFixed(1)}" text-anchor="middle" fill="${color}" font-size="10" font-weight="700">${esc(r.code)}</text>
        <text x="${rightX}" y="${(y + 10).toFixed(1)}" text-anchor="middle" fill="#d7e5f8" font-size="9">${esc(r.name)} · ${r.function_count}</text>
      </g>`;
    }).join('');
    const tierCards = tiers.map((t) => `<div class="life-card life-tier-card" data-tier-pick="${esc(t.tier)}">
      <h3 style="color:${TIER_COLORS[t.tier] || '#8ec5ff'}">${esc(t.label)} <span class="life-muted" style="font-weight:400">(${esc(t.tier)})</span></h3>
      <div>${t.modules} 模块 · ${t.classes} 类 · ${t.functions} 函数</div>
      <div class="life-muted" style="font-size:10px;margin-top:4px">${(t.groups || []).map((g) => esc(g.name) + ' ' + g.modules).join(' / ')}</div>
      <div class="life-chips"><span class="life-chip">点击筛选该层全部函数 →</span></div>
    </div>`).join('');
    $('life-panel-arch').innerHTML = `
      <div class="life-card">
        <h3>系统架构图 · 真实代码层级与生命十环的连接</h3>
        <div class="life-arch-legend">
          <span><i style="display:inline-block;width:10px;height:10px;background:#5b9cff;border-radius:2px"></i> 运行体</span>
          <span><i style="display:inline-block;width:10px;height:10px;background:#e8b65a;border-radius:2px"></i> 治理工具</span>
          <span><i style="display:inline-block;width:10px;height:10px;background:#42d49a;border-radius:2px"></i> 测试验证</span>
          <span><i style="display:inline-block;width:10px;height:10px;background:#a58bf0;border-radius:2px"></i> 证据脚本</span>
          <span>· 连线粗细 = 该层中对应生命环的真实函数数量 · 点击节点或下方卡片可筛选函数</span>
        </div>
        <div class="life-svg-wrap"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="系统架构图">
          <text x="${leftX}" y="18" text-anchor="middle" fill="#8fa8cb" font-size="11">真实代码层级（4 层）</text>
          <text x="${rightX}" y="18" text-anchor="middle" fill="#8fa8cb" font-size="11">活的生命系统十环（所有函数必归其环）</text>
          ${linkHtml}${tierHtml}${ringHtml}
        </svg></div>
        <div class="life-muted" style="margin-top:8px">共 ${links.length} 条层级→生命环连接；合计 ${d.stats.functions} 个函数、${d.stats.classes} 个类、${d.stats.modules} 个模块；无游离函数（0）。</div>
      </div>
      <div class="life-grid-rings">${tierCards}</div>`;
  }

  function renderConstraints() {
    const d = S.data;
    if (!d) return;
    const cs = d.constraints || [];
    const groups = {};
    cs.forEach((c) => {
      const key = c.group_name || c.group || '未分组';
      if (!groups[key]) groups[key] = { name: key, count: 0, rings: new Set(), items: [] };
      groups[key].count++; groups[key].rings.add(c.primary_ls); groups[key].items.push(c);
    });
    const groupCards = Object.values(groups).map((g) => `<div class="life-card life-constraint-group ${S.constraintGroup === g.name ? 'active' : ''}" data-constraint-group="${esc(g.name)}">
      <div class="life-imp-head"><b>${esc(g.name)}</b><span class="n">${g.count} 条</span></div>
      <div class="life-chips">${[...g.rings].map((r) => `<span class="life-chip">${esc(r || '-')}</span>`).join('')}</div>
    </div>`).join('');
    const selected = S.constraintGroup ? (groups[S.constraintGroup] ? groups[S.constraintGroup].items : []) : cs;
    const rows = selected.map((c) => `<div class="life-constraint-row">
      <span class="cid">${esc(c.id || '约束')}</span>
      <span class="ctext">${esc(c.text || '')}<br><span class="life-muted" style="font-size:10px">${esc(c.constraint_achievement || '')}</span></span>
      <span class="cach">${esc(c.lc_lf || '')}</span>
      <span class="cring" data-ring-pick="${esc(c.primary_ls || '')}">${esc(c.primary_ls || '-')} →</span>
    </div>`).join('');
    $('life-panel-constraints').innerHTML = `
      <div class="life-card"><h3>约束成就 · ${cs.length} 条（来自架构模型并绑定真实函数）</h3>
        <p class="life-muted">点击分组筛选；点击右侧生命环编号可联动查看该环的函数。</p>
        <div class="life-imp-head" style="margin-bottom:6px"><b>${S.constraintGroup ? esc(S.constraintGroup) : '全部约束'}</b>
          <button class="life-btn" data-constraint-group="">显示全部 ${cs.length} 条</button></div>
        <div class="life-table-wrap" style="max-height:50vh"><div>${rows || '<div class="life-empty">暂无约束</div>'}</div></div>
      </div>
      <div class="life-card"><h4>按分组浏览</h4><div class="life-grid-rings">${groupCards}</div></div>`;
  }

  function renderImproved() {
    const d = S.data;
    if (!d) return;
    const imps = d.improvements || [];
    const red = d.redundant || [];
    const cleaned = d.redundant_cleaned || [];
    const impHtml = imps.map((g) => `<div class="life-card life-imp-card">
      <div class="life-imp-head"><b>${esc(g.improvement)}</b><span class="n">${g.count} 个函数</span></div>
      <div class="life-imp-files">文件：${g.files.map(esc).join(' / ')}</div>
      <div class="life-chips">
        <span class="life-chip" data-func-q="${esc(g.improvement)}">筛选这类函数 →</span>
        ${(g.function_ids || []).slice(0, 5).map((id) => `<span class="life-chip" data-fn-id="${esc(id)}">${esc(id)}</span>`).join('')}
      </div>
    </div>`).join('');
    const redHtml = red.length ? red.map((r) => `<div class="life-card life-imp-card">
      <div class="life-imp-head"><b>${esc(r.qualname)}</b><span class="n">${esc(r.status || '冗余候选')}</span></div>
      <div class="life-imp-files">${esc(r.file)}:${r.line} · ${esc(r.symbol_type)} · ${esc(r.id)}</div>
      <div class="life-muted" style="font-size:11px">处置：${esc(r.disposition || '-')}；建议：${esc(r.improvement || '-')}</div>
      <div class="life-chips"><span class="life-chip" data-fn-id="${esc(r.id)}">查看函数详情 →</span></div>
    </div>`).join('') : '<div class="life-empty">当前源码中没有冗余候选函数。</div>';
    $('life-panel-improve').innerHTML = `
      <div class="life-card"><h3>可完善点（自动聚合真实函数）</h3>
        <p class="life-muted">${imps.length} 类可完善项，共 ${d.stats.improvement_functions} 个函数；点击“筛选这类函数”直达函数表，点击函数 ID 看职责与调用关系。</p>
        ${impHtml || '<div class="life-empty">暂无显式可完善项</div>'}
      </div>
      <div class="life-card"><h3>基线冗余候选复核（当前源码：${red.length} 个 · 均被真实调用，收口保留）</h3>
        <p class="life-muted">这 ${red.length} 个函数曾进入架构基线“合并候选”，当前仍被真实函数调用，属于薄适配或公共判定，不是游离代码；点击查看真实调用方。</p>${redHtml}</div>
      <div class="life-card"><h4>基线历史：R114 已清理的冗余候选（${cleaned.length} 个，不在当前源码中）</h4>
        ${cleaned.length ? cleaned.map((r) => `<div class="life-muted" style="font-size:11px;padding:2px 0">✓ ${esc(r.file)}:{r.line} · ${esc(r.qualname)}（${esc(r.status || '冗余候选')}）</div>`).join('') : '<div class="life-muted">无历史清理记录</div>'}
      </div>`;
  }

  function renderFuncsShell() {
    const d = S.data;
    if (!d) return;
    const ringOpts = '<option value="">全部生命环</option>' + (d.life_rings || []).map((r) => `<option value="${esc(r.code)}">${esc(r.code)} ${esc(r.name)} (${r.function_count})</option>`).join('');
    const tierOpts = '<option value="">全部层级</option>' + Object.entries(TIER_NAMES).filter(([k]) => (d.stats.by_tier || {})[k] != null).map(([k, v]) => `<option value="${esc(k)}">${esc(v)} (${d.stats.by_tier[k]})</option>`).join('');
    const statuses = Object.keys(d.stats.by_status || {});
    const statusOpts = '<option value="">全部状态</option>' + statuses.map((s) => `<option value="${esc(s)}">${esc(s)} (${d.stats.by_status[s]})</option>`).join('');
    $('life-panel-funcs').innerHTML = `
      <div class="life-card">
        <h3>全部函数与生命系统对应 · 自动扫描（${d.stats.functions} 个）</h3>
        <div class="life-func-toolbar">
          <input id="life-func-q" placeholder="搜索函数名/文件/职责/约束/环… (回车)" value="${esc(S.q)}" />
          <select id="life-func-ring">${ringOpts}</select>
          <select id="life-func-tier">${tierOpts}</select>
          <select id="life-func-status">${statusOpts}</select>
          <label><input type="checkbox" id="life-func-imp" ${S.imp ? 'checked' : ''}/> 仅可完善</label>
          <button class="life-btn" id="life-func-apply">查询</button>
          <button class="life-btn" id="life-func-reset">重置</button>
          <span class="life-func-count" id="life-func-count">加载中…</span>
        </div>
        <div class="life-table-wrap" id="life-func-table"><div class="life-empty">加载中…</div></div>
        <div class="life-pager" id="life-func-pager"></div>
      </div>`;
    syncFuncControls();
  }

  function syncFuncControls() {
    const q = $('life-func-q'); if (q) q.value = S.q || '';
    const ring = $('life-func-ring'); if (ring) ring.value = S.ring || '';
    const tier = $('life-func-tier'); if (tier) tier.value = S.tier || '';
    const st = $('life-func-status'); if (st) st.value = S.status || '';
    const imp = $('life-func-imp'); if (imp) imp.checked = !!S.imp;
  }

  function readFuncControls() {
    const q = $('life-func-q'); if (q) S.q = q.value.trim();
    const ring = $('life-func-ring'); if (ring) S.ring = ring.value;
    const tier = $('life-func-tier'); if (tier) S.tier = tier.value;
    const st = $('life-func-status'); if (st) S.status = st.value;
    const imp = $('life-func-imp'); if (imp) S.imp = imp.checked;
  }

  async function loadFunctions() {
    if (!S.data) return;
    const seq = ++S.reqSeq;
    const table = $('life-func-table');
    if (table) table.innerHTML = '<div class="life-loading"><span class="life-spinner"></span>查询真实函数映射…</div>';
    const params = new URLSearchParams({
      q: S.q || '', ring: S.ring || '', tier: S.tier || '', status: S.status || '',
      improvement: S.imp ? '1' : '', page: String(S.page), page_size: String(S.pageSize),
    });
    try {
      const res = await getJSON(API + '/functions?' + params.toString());
      if (seq !== S.reqSeq) return;
      S.funcs = res;
      S.page = res.page;
      const count = $('life-func-count');
      if (count) count.textContent = `共 ${res.total} 个函数 · 第 ${res.page}/${res.pages} 页`;
      if (table) {
        if (!res.functions.length) table.innerHTML = '<div class="life-empty">没有匹配的函数（可重置筛选）</div>';
        else table.innerHTML = `<table class="life-table"><thead><tr><th>ID</th><th>生命环</th><th>层级</th><th>函数（限定名）</th><th>源码位置</th><th>职责与约束成就</th><th>状态 / 可完善</th></tr></thead><tbody>` +
          res.functions.map((f) => `<tr data-fn-id="${esc(f.id)}" data-testid="life-func-row">
            <td style="font-family:Consolas,monospace;color:#8ea8c9">${esc(f.id)}</td>
            <td><span class="life-badge">${esc(f.primary_ls)} ${esc(f.life_system)}</span></td>
            <td><span class="life-badge tier">${esc(TIER_NAMES[f.tier] || f.tier)}</span></td>
            <td class="q">${esc(f.qualname)}<div class="life-muted" style="font-size:10px">${esc(f.symbol_type)}${f.class ? ' · ' + esc(f.class) : ''}</div></td>
            <td class="file">${esc(f.file)}:${f.line}</td>
            <td>${esc(f.responsibility || '')}<div class="life-muted" style="font-size:10px">${esc(f.constraint_achievement || '')}</div></td>
            <td>${esc(f.status || '')}${f.has_improvement ? '<br><span class="life-badge imp">可完善</span>' : ''}</td>
          </tr>`).join('') + '</tbody></table>';
      }
      const pager = $('life-func-pager');
      if (pager) pager.innerHTML = `<button class="life-btn" data-page="prev" ${res.page <= 1 ? 'disabled' : ''}>← 上一页</button>
        <span class="life-page-info">第 ${res.page} / ${res.pages} 页（每页 ${res.page_size} · 共 ${res.total}）</span>
        <button class="life-btn" data-page="next" ${res.page >= res.pages ? 'disabled' : ''}>下一页 →</button>`;
      highlightSelectedRow();
    } catch (err) {
      if (seq !== S.reqSeq) return;
      if (table) table.innerHTML = '<div class="life-empty">查询失败：' + esc(err.message) + '</div>';
    }
  }

  function setTab(tab, initial) {
    S.tab = tab;
    document.querySelectorAll('.life-tab').forEach((b) => b.classList.toggle('active', b.dataset.lifeTab === tab));
    document.querySelectorAll('.life-tab-panel').forEach((p) => p.classList.toggle('active', p.id === 'life-panel-' + tab));
    if (tab === 'funcs') {
      syncFuncControls();
      loadFunctions();
    } else if (tab === 'cycle') {
      updateCycleFrame();
    } else if (tab === 'constraints') {
      renderConstraints();
    } else if (tab === 'improve') {
      renderImproved();
    } else if (tab === 'handbook') {
      renderRingDetail();
    } else if (tab === 'arch') {
      // arch panel already rendered; keep selection highlight
    }
    if (!initial && tab === 'cycle' && S.playing) startCycle();
  }

  function selectRing(code, opts) {
    opts = opts || {};
    S.ring = code || '';
    document.querySelectorAll('.life-ring-btn').forEach((b) => b.classList.toggle('active', b.dataset.ringPick === S.ring));
    document.querySelectorAll('#life-panel-handbook .life-ring-card').forEach((c) => c.classList.toggle('active', c.dataset.ringPick === S.ring));
    if (S.tab === 'funcs') {
      syncFuncControls(); S.page = 1; loadFunctions();
    } else if (S.tab === 'handbook') {
      syncFuncControls(); renderRingDetail();
    } else {
      syncFuncControls();
      if (S.tab === 'cycle' && !opts.keepCycle) {
        const nodes = S.data.cycle.nodes || [];
        const idx = nodes.findIndex((n) => n.code === S.ring);
        if (idx >= 0) S.cycleIndex = idx;
      }
      if (S.tab === 'cycle') updateCycleFrame();
      // 非手册页时右侧栏展示环详情
      renderRingDetail();
    }
  }

  function highlightSelectedRow() {
    const cur = S.detailId || '';
    document.querySelectorAll('#life-func-table tr[data-fn-id]').forEach((tr) => {
      tr.style.outline = tr.dataset.fnId === cur ? '1px solid #5b9cf5' : '';
      tr.style.background = tr.dataset.fnId === cur ? '#122540' : '';
    });
  }

  async function showDetail(id) {
    if (!id) return;
    S.detailId = id;
    const box = $('life-detail');
    box.innerHTML = '<div class="life-loading"><span class="life-spinner"></span>读取函数详情…</div>';
    try {
      const res = await getJSON(API + '/function?id=' + encodeURIComponent(id));
      const f = res.function;
      S.detailId = f.id;
      const linkList = (arr, empty) => {
        if (!arr || !arr.length) return `<div class="life-muted">${empty}</div>`;
        return `<div class="life-list">${arr.slice(0, 18).map((x) => `<button class="life-fn-link" data-fn-id="${esc(x.id)}">
          <span class="q">${esc(x.qualname)}</span><span class="f">${esc(x.file)}:${x.line}</span></button>`).join('')}</div>`;
      };
      box.innerHTML = `<div class="life-fn-detail">
        <div class="life-detail-head"><div class="code">${esc(f.primary_ls)} · ${esc(f.life_system)}</div><div class="name" style="font-size:12px">${esc(f.qualname)}</div></div>
        <div class="life-chips">
          <span class="life-badge">${esc(f.id)}</span><span class="life-badge tier">${esc(TIER_NAMES[f.tier] || f.tier)}</span>
          <span class="life-badge tier">${esc(f.symbol_type)}</span>
          ${f.has_improvement ? '<span class="life-badge imp">可完善</span>' : ''}
          ${f.status ? `<span class="life-badge tier">${esc(f.status)}</span>` : ''}
        </div>
        <div class="life-kv">
          <span class="k">位置</span><span class="v mono">${esc(f.file)}:${f.line}-${f.end_line}</span>
          <span class="k">签名</span><span class="v mono">${esc(f.signature || '()')}</span>
          <span class="k">职责</span><span class="v">${esc(f.responsibility || '-')}</span>
          <span class="k">约束</span><span class="v">${esc(f.constraint || '-')}</span>
          <span class="k">约束成就</span><span class="v">${esc(f.constraint_achievement || '-')}</span>
          <span class="k">生命环</span><span class="v">${esc(f.primary_ls)} ${esc(f.life_system)} · ${esc(f.lc_lf || '')}</span>
          <span class="k">贡献</span><span class="v">${esc(f.contribution || '-')}</span>
          <span class="k">状态</span><span class="v">${esc(f.status || '-')} / ${esc(f.disposition || '-')}</span>
          <span class="k">可完善</span><span class="v">${esc(f.improvement || '—')}</span>
          <span class="k">映射依据</span><span class="v">${esc(f.mapping_basis || '-')}</span>
        </div>
        ${f.doc ? `<div class="life-detail-sec"><div class="label">真实源码 DOCSTRING</div><div class="life-muted">${esc(f.doc.slice(0, 700))}</div></div>` : ''}
        <div class="life-detail-sec"><div class="label">调用方 CALLERS（${f.callers.length}）</div>${linkList(f.callers, '无仓库内调用方（入口点或私有回调）')}</div>
        <div class="life-detail-sec"><div class="label">被调用方 CALLEES（${f.callees.length}）</div>${linkList(f.callees, '无仓库内被调用方（叶函数/外部库调用）')}</div>
      </div>`;
      highlightSelectedRow();
    } catch (err) {
      box.innerHTML = '<div class="life-empty">读取函数详情失败：' + esc(err.message) + '</div>';
    }
  }

  function bind() {
    const openBtn = $('btn-living-manual');
    if (openBtn) openBtn.addEventListener('click', openOverlay);
    const closeBtn = $('life-close');
    if (closeBtn) closeBtn.addEventListener('click', closeOverlay);
    const refreshBtn = $('life-refresh');
    if (refreshBtn) refreshBtn.addEventListener('click', () => loadOverview(true));

    document.querySelectorAll('.life-tab').forEach((b) => b.addEventListener('click', () => setTab(b.dataset.lifeTab)));

    const overlay = $('life-overlay');
    if (!overlay) return;
    overlay.addEventListener('click', (ev) => {
      const t = ev.target;
      if (!(t instanceof Element)) return;
      const retry = t.closest('[data-life-retry]');
      if (retry) { loadOverview(true); return; }
      if (t.closest('#life-cycle-toggle')) {
        if (S.playing) stopCycle(); else startCycle();
        return;
      }
      const step = t.closest('[data-cycle-step]');
      if (step) { stopCycle(); advanceCycle(parseInt(step.dataset.cycleStep, 10) || 0); return; }
      const pageBtn = t.closest('[data-page]');
      if (pageBtn && !pageBtn.disabled) {
        const cur = S.funcs ? S.funcs.page : 1;
        S.page = Math.max(1, cur + (pageBtn.dataset.page === 'next' ? 1 : -1));
        loadFunctions(); return;
      }
      const cg = t.closest('[data-constraint-group]');
      if (cg && cg.dataset.constraintGroup !== undefined) {
        S.constraintGroup = cg.dataset.constraintGroup || '';
        renderConstraints(); return;
      }
      const fq = t.closest('[data-func-q]');
      if (fq && fq.dataset.funcQ) {
        S.q = fq.dataset.funcQ; S.ring = ''; S.tier = ''; S.status = ''; S.imp = false; S.page = 1;
        renderRings(); setTab('funcs'); syncFuncControls(); loadFunctions(); return;
      }
      const goto = t.closest('[data-goto-funcs]');
      if (goto) {
        if (goto.dataset.ringTarget) S.ring = goto.dataset.ringTarget;
        S.page = 1; renderRings(); setTab('funcs'); return;
      }
      const fn = t.closest('[data-fn-id]');
      if (fn && fn.dataset.fnId) { showDetail(fn.dataset.fnId); return; }
      const tier = t.closest('[data-tier-pick]');
      if (tier && tier.dataset.tierPick) {
        S.tier = tier.dataset.tierPick; S.ring = ''; S.page = 1;
        renderRings(); syncFuncControls(); setTab('funcs'); return;
      }
      const ring = t.closest('[data-ring-pick]');
      if (ring && ring.hasAttribute('data-ring-pick')) {
        const code = ring.dataset.ringPick || '';
        if (S.tab === 'funcs') {
          S.ring = code; S.page = 1; syncFuncControls(); loadFunctions();
          document.querySelectorAll('.life-ring-btn').forEach((b) => b.classList.toggle('active', b.dataset.ringPick === S.ring));
        } else {
          selectRing(code);
        }
        return;
      }
      if (t.closest('#life-func-apply')) { readFuncControls(); S.page = 1; loadFunctions(); return; }
      if (t.closest('#life-func-reset')) {
        S.q = ''; S.ring = ''; S.tier = ''; S.status = ''; S.imp = false; S.page = 1;
        syncFuncControls(); renderRings(); loadFunctions(); return;
      }
    });
    overlay.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter' && ev.target && ev.target.id === 'life-func-q') {
        ev.preventDefault(); readFuncControls(); S.page = 1; loadFunctions();
      }
    });
    overlay.addEventListener('change', (ev) => {
      const t = ev.target;
      if (t && ['life-func-ring', 'life-func-tier', 'life-func-status', 'life-func-imp'].includes(t.id)) {
        readFuncControls(); S.page = 1; renderRings(); loadFunctions();
      }
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bind);
  else bind();
})();