/** terminal.js — 显示终端渲染器。写一次，永不改。
 *
 * 职责只有三件：接收渲染帧 → 应用图元操作 → 画像素。
 * 不读配置、不访问业务 state、不做任何业务计算（v24.0 §3.3/§7.2 V8/V9/V11）。
 *
 * UI 强制可视化（铁律 §四）：本终端另提供只读面板——
 *   - 六件事看板：每张卡六格逐项（由元统一体渲染帧产出，终端只画）
 *   - 协议表视图：R1–R16 与 32 形态（由元统一体以 Panel 帧下发，终端只画）
 *   - 卡片详情：点卡片显示该卡的证据明细（数据来自帧，终端不做判断）
 */
(function () {
  const cv = document.getElementById('c');
  const ctx = cv.getContext('2d');
  const hud = document.getElementById('hud');
  const panel = document.getElementById('panel');
  const panelBody = document.getElementById('panel-body');
  const designOverlay = document.getElementById('design-overlay');
  const designView = document.getElementById('design-view');

  const prims = new Map();          // id -> primitive
  const cam = { x: 0, y: 0, z: 1 }; // 世界坐标相机
  let frameDigest = '';
  let cardIndex = new Map();        // 卡片 id -> 命中的世界坐标矩形（用于点击）
  let detail = null;                // 当前点开的卡片详情（纯展示数据）
  let showGate = false;             // 闸门/开关覆盖面板开关（面板图元由元统一体下发，终端只控制显隐）
  let autoFit = true;               // 首屏自动适配视野（纯相机计算）

  function resize() {
    cv.width = Math.floor(window.innerWidth * devicePixelRatio);
    cv.height = Math.floor(window.innerHeight * devicePixelRatio);
    redraw();
  }

  function toScreen(x, y) {
    return [(x * cam.z + cam.x) * devicePixelRatio, (y * cam.z + cam.y) * devicePixelRatio];
  }

  // 只读调试快照：供真实交互走查断言画布图元与结界同步（不参与绘制/不读配置）
  window.__debugENTOT = () => fetch('/api/debug/entot').then((r) => r.json());
  const VSTYLE_KEYS = ['schema', 'schema_color', 'marker', 'bp', 'port_family', 'sem', 'event_kind', 'event_marker'];
  function applyVStyle(p) {
    if (p && p.vstyle && !p.__vstyle) {
      const parts = String(p.vstyle).split('|');
      VSTYLE_KEYS.forEach((k, i) => { if (parts[i] && p[k] === undefined) p[k] = parts[i]; });
      p.__vstyle = true;
    }
    return p;
  }
  function legendRows() {
    const sh = prims.get('bubble.legend.sheet');
    return ((sh && sh.rows) || []).map((r) => {
      const [x, y, size, weight, color, legend_kind, legend_marker, legend_sem, ...rest] = String(r).split('|');
      return { x: +x, y: +y, size: +size, weight, color, legend_kind, legend_marker, legend_sem, text: rest.join('|') };
    });
  }
window.__terminalDebug = () => ({
    count: prims.size,
    cards: [...prims.values()].filter((p) => p.id && p.id.startsWith('card.') && p.id.endsWith('.frame')).length,
    red_cards: [...prims.values()].filter((p) => p.id && p.id.startsWith('card.') && p.id.endsWith('.warn')).length,
    bubble: [...prims.values()].filter((p) => p.id && p.id.startsWith('bubble.')).map((p) => ({ id: p.id, text: p.text || p.label || '' })),
    blocked: [...prims.values()].filter((p) => p.id && p.id.startsWith('blocked.')).map((p) => ({ id: p.id, text: p.text || '' })),
    rule_chips: [...prims.values()].filter((p) => p.id && p.id.startsWith('bubble.protocol.rule.') && p.id.endsWith('.text')).length,
    particles: [...prims.values()].filter((p) => p.animate === 'flow' && p.particle_path).length,
    schema_colors: (() => { const m = {}; for (const p of prims.values()) { const sc = p.schema || (p.id && p.id.endsWith('.data.strip') ? p.id : ''); if (!sc) continue; const c = p.schema_color || p.color || ''; if (!c) continue; (m[sc] = m[sc] || { colors: [], count: 0 }); if (!m[sc].colors.includes(c)) m[sc].colors.push(c); m[sc].count += 1; } return m; })(),
    event_kinds: (() => { const m = {}; for (const p of prims.values()) { if (p.animate !== 'flow') continue; const k = p.event_kind || ''; if (!k) continue; (m[k] = m[k] || { markers: [], count: 0, colors: [] }); const mk = p.marker || p.event_marker || 'circle'; if (!m[k].markers.includes(mk)) m[k].markers.push(mk); const c = p.schema_color || p.color || ''; if (c && !m[k].colors.includes(c)) m[k].colors.push(c); m[k].count += 1; } return m; })(),
    port_families: (() => { const m = {}; for (const p of prims.values()) { if (p.animate === 'flow' || p.shape !== '圆') continue; const f = p.port_family || ''; if (!f) continue; const mk = p.marker || 'circle'; (m[f] = m[f] || { markers: [], count: 0 }); if (!m[f].markers.includes(mk)) m[f].markers.push(mk); m[f].count += 1; } return m; })(),
    port_bps: (() => { const m = {}; for (const p of prims.values()) { if (!p.bp) continue; if (p.animate === 'flow') continue; m[p.bp] = (m[p.bp] || 0) + 1; } return m; })(),
    sem_lines: (() => { const m = {}; for (const p of prims.values()) { if (p.shape !== '线段' || !p.id || (!p.id.startsWith('link.') && !p.id.startsWith('bubble.legend.'))) continue; const sem = p.sem || ''; if (!sem) continue; m[sem] = (m[sem] || 0) + 1; } return m; })(),
    legend_texts: legendRows().map((it) => it.text || ''),
    legend_marks: legendRows().filter((it) => it.legend_kind).length,
    legend_box: (() => { const p = prims.get('bubble.legend.bg'); return p ? { x: p.x * cam.z + cam.x, y: p.y * cam.z + cam.y, w: (p.w || 0) * cam.z, h: (p.h || 0) * cam.z } : null; })(),
    port_markers: [...prims.values()].filter((p) => p.id && (p.id.endsWith('.dot') || p.id.startsWith('port.')) && p.port_family).reduce((m, p) => { const k = p.port_family + ':' + (p.marker || 'circle'); m[k] = (m[k] || 0) + 1; return m; }, {}),
    state_bars: [...prims.values()].filter((p) => p.shape === '进度条' && p.id && p.id.endsWith('.state.bar')).length,
    timer_bars: [...prims.values()].filter((p) => p.shape === '进度条' && p.id && p.id.endsWith('.timer.bar')).length,
    live_counters: [...prims.values()].filter((p) => p.id && p.id.endsWith('.counts')).map((p) => ({ id: p.id, text: p.text || '' })).slice(0, 20),
    camera: { x: cam.x, y: cam.y, z: cam.z },
    card_boxes: Object.fromEntries([...cardIndex.entries()].map(([k, r]) => [k, { x: r.x * cam.z + cam.x, y: r.y * cam.z + cam.y, w: r.w * cam.z, h: r.h * cam.z }])),
    link_points: [...prims.values()].filter((p) => p.id && p.id.startsWith('link.') && p.shape === '线段').map((p) => ({ id: p.id, stream: p.stream || '', flow: p.flow, x: ((p.x + (p.x2 !== undefined ? p.x2 : p.x)) / 2) * cam.z + cam.x, y: ((p.y + (p.y2 !== undefined ? p.y2 : p.y)) / 2) * cam.z + cam.y })).slice(0, 80),
    blocked_boxes: [...prims.values()].filter((p) => p.id && p.id.startsWith('blocked.') && p.id.endsWith('.box')).map((p) => ({ id: p.id, x: p.x * cam.z + cam.x, y: p.y * cam.z + cam.y, w: (p.w || 0) * cam.z, h: (p.h || 0) * cam.z })),
    engine_frame: prims.has('runtime.engine.frame'),
    engine_title: (prims.get('runtime.engine.title') || {}).text || '',
    engine_last_op: (prims.get('runtime.engine.last_op') || {}).text || '',
    engine_heartbeat: (() => { const p = prims.get('runtime.engine.heartbeat'); return p ? { animate: p.animate || '', running: !!p.running, color: p.color || '' } : null; })(),
    engine_arrows: [...prims.values()].filter((p) => p.id && p.id.startsWith('runtime.engine.call.')).length,
    engine_details: (prims.get('runtime.engine.frame') || {}).details || [],
    timer_frame: prims.has('runtime.timer.frame'),
    timer_title: (prims.get('runtime.timer.title') || {}).text || '',
    timer_rows: [...prims.values()].filter((p) => p.id && p.id.startsWith('runtime.timer.row.')).map((p) => ({ id: p.id, text: p.text || '', y: p.y })),
    timer_earliest: (() => { const p = prims.get('runtime.timer.earliest.box'); return p ? { x: p.x * cam.z + cam.x, y: p.y * cam.z + cam.y, w: (p.w || 0) * cam.z, h: (p.h || 0) * cam.z, stroke: p.stroke || '' } : null; })(),
    timer_details: (prims.get('runtime.timer.frame') || {}).details || [],
    timer_rings: [...prims.values()].filter((p) => p.shape === '定时器环').length,
    timer_running_rings: [...prims.values()].filter((p) => p.shape === '定时器环' && p.running).length,
    timer_ring_values: [...prims.values()].filter((p) => p.shape === '定时器环').map((p) => ({ id: p.id, value: p.value, running: !!p.running, kind: p.kind || '', remaining: p.remaining })),
    engine_box: (() => { const p = prims.get('runtime.engine.frame'); return p ? { x: p.x * cam.z + cam.x, y: p.y * cam.z + cam.y, w: (p.w || 0) * cam.z, h: (p.h || 0) * cam.z } : null; })(),
    timer_box: (() => { const p = prims.get('runtime.timer.frame'); return p ? { x: p.x * cam.z + cam.x, y: p.y * cam.z + cam.y, w: (p.w || 0) * cam.z, h: (p.h || 0) * cam.z } : null; })(),
    gate_shown: !!showGate,
    gate_primitives: [...prims.values()].filter((p) => p.id && p.id.startsWith('gate.')).length,
  });

  function apply(op) {
    if (op.op === 'add' || op.op === 'update') {
      prims.set(op.primitive.id, applyVStyle(op.primitive));
    } else if (op.op === 'remove') {
      prims.delete(op.id);
    } else if (op.op === 'move') {
      const p = prims.get(op.id);
      if (p) { p.x = op.x; p.y = op.y; }
    }
  }

  function layerOrder() {
    const order = { '背景': 0, '连线': 1, '卡片': 2, '浮层': 3 };
    return [...prims.values()].sort((a, b) => (order[a.layer] || 0) - (order[b.layer] || 0));
  }

  function drawText(p, sz, color, weight, align) {
    const [sx, sy] = toScreen(p.x, p.y);
    ctx.font = `${weight || 'normal'} ${(sz || 12) * cam.z * devicePixelRatio}px "Consolas", "Microsoft YaHei", monospace`;
    ctx.fillStyle = color || '#d6deeb';
    ctx.textAlign = align || 'left';
    ctx.textBaseline = 'top';
    ctx.fillText(p.text || '', sx, sy);
  }

  function drawLegendSheet(p, z) {
    for (const it of legendRows()) {
      const [sx, sy] = toScreen(it.x, it.y);
      ctx.font = `${it.weight || 'normal'} ${(it.size || 10.6) * z * devicePixelRatio}px "Consolas", "Microsoft YaHei", monospace`;
      ctx.fillStyle = it.color || '#c8d4e6'; ctx.textAlign = 'left'; ctx.textBaseline = 'top';
      ctx.fillText(it.text || '', sx, sy);
    }
  }

  // 事件种类/端口族形状绘制：同一 kind/family 同形，不同 kind/family 不同形（ctx 已按像素坐标）
  function markerPath(ctx, marker, cx, cy, r) {
    ctx.beginPath();
    if (marker === 'diamond') {
      ctx.moveTo(cx, cy - r * 1.25); ctx.lineTo(cx + r * 1.15, cy); ctx.lineTo(cx, cy + r * 1.25); ctx.lineTo(cx - r * 1.15, cy); ctx.closePath();
    } else if (marker === 'triangle') {
      ctx.moveTo(cx, cy - r * 1.3); ctx.lineTo(cx + r * 1.18, cy + r * 0.95); ctx.lineTo(cx - r * 1.18, cy + r * 0.95); ctx.closePath();
    } else if (marker === 'square') {
      const q = r * 0.92; ctx.rect(cx - q, cy - q, q * 2, q * 2);
    } else if (marker === 'hex' || marker === 'hexring') {
      for (let i = 0; i < 6; i++) { const a = Math.PI / 6 + i * Math.PI / 3; const x = cx + Math.cos(a) * r * 1.18, y = cy + Math.sin(a) * r * 1.18; if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y); } ctx.closePath();
    } else if (marker === 'star') {
      for (let i = 0; i < 10; i++) { const rad = i % 2 ? r * 0.56 : r * 1.28; const a = -Math.PI / 2 + i * Math.PI / 5; const x = cx + Math.cos(a) * rad, y = cy + Math.sin(a) * rad; if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y); } ctx.closePath();
    } else if (marker === 'pentagon') {
      for (let i = 0; i < 5; i++) { const a = -Math.PI / 2 + i * 2 * Math.PI / 5; const x = cx + Math.cos(a) * r * 1.15, y = cy + Math.sin(a) * r * 1.15; if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y); } ctx.closePath();
    } else {
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
    }
  }

  function drawMarker(ctx, p, cx, cy, r, z) {
    const marker = p.marker || 'circle';
    const color = p.color || p.schema_color || '#6ea8ff';
    const outlineOnly = ['ring', 'hexring', 'timer_ring', 'dash_ring', 'double_ring', 'cross', 'diverge', 'converge'].includes(marker);
    const lw = Math.max(1.2, r * (p.animate === 'flow' ? 0.48 : 0.52));
    ctx.save();
    ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    // 端口背压约束边框：block 粗实框 / drop 虚框 / buffer 双环（粒子不画）
    if (p.bp && p.animate !== 'flow') {
      const rr = r + Math.max(2.2, r * 0.55);
      ctx.beginPath(); ctx.arc(cx, cy, rr, 0, Math.PI * 2);
      ctx.strokeStyle = color; ctx.lineWidth = Math.max(1.0, 1.35 * z);
      if (String(p.bp) === 'drop') ctx.setLineDash([Math.max(2, 2.4 * z), Math.max(2, 2.0 * z)]);
      else if (String(p.bp) === 'buffer') { ctx.lineWidth = Math.max(0.9, 1.1 * z); ctx.stroke(); ctx.beginPath(); ctx.arc(cx, cy, rr + Math.max(1.6, 1.7 * z), 0, Math.PI * 2); ctx.setLineDash([Math.max(1.5, 1.8 * z), Math.max(1.5, 1.8 * z)]); }
      ctx.stroke(); ctx.setLineDash([]);
    }
    if (marker === 'ring' || marker === 'hexring' || marker === 'double_ring') {
      ctx.strokeStyle = color; ctx.lineWidth = lw;
      if (marker === 'double_ring') { ctx.beginPath(); ctx.arc(cx, cy, r * 1.18, 0, Math.PI * 2); ctx.stroke(); ctx.beginPath(); ctx.arc(cx, cy, r * 0.58, 0, Math.PI * 2); ctx.fillStyle = color; ctx.fill(); }
      else { markerPath(ctx, marker, cx, cy, r); ctx.stroke(); }
    } else if (marker === 'timer_ring') {
      ctx.strokeStyle = color; ctx.lineWidth = lw; ctx.beginPath(); ctx.arc(cx, cy, r * 1.1, 0, Math.PI * 2); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(cx, cy - r * 0.72); ctx.moveTo(cx, cy); ctx.lineTo(cx + r * 0.55, cy + r * 0.2); ctx.stroke();
    } else if (marker === 'dash_ring') {
      ctx.strokeStyle = color; ctx.lineWidth = lw; ctx.setLineDash([Math.max(1.6, r * 0.55), Math.max(1.4, r * 0.42)]);
      ctx.beginPath(); ctx.arc(cx, cy, r * 1.02, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
    } else if (marker === 'cross') {
      ctx.strokeStyle = color; ctx.lineWidth = lw; const q = r * 0.82;
      ctx.beginPath(); ctx.moveTo(cx - q, cy - q); ctx.lineTo(cx + q, cy + q); ctx.moveTo(cx + q, cy - q); ctx.lineTo(cx - q, cy + q); ctx.stroke();
    } else if (marker === 'diverge') {
      ctx.strokeStyle = color; ctx.lineWidth = lw; const q = r * 0.92;
      ctx.beginPath(); ctx.moveTo(cx - q * 0.2, cy - q); ctx.lineTo(cx + q * 0.85, cy); ctx.lineTo(cx - q * 0.2, cy + q);
      ctx.moveTo(cx - q * 0.95, cy - q); ctx.lineTo(cx + q * 0.1, cy); ctx.lineTo(cx - q * 0.95, cy + q); ctx.stroke();
    } else if (marker === 'converge') {
      ctx.strokeStyle = color; ctx.lineWidth = lw; const q = r * 0.92;
      ctx.beginPath(); ctx.moveTo(cx - q * 0.85, cy - q); ctx.lineTo(cx + q * 0.2, cy); ctx.lineTo(cx - q * 0.85, cy + q);
      ctx.moveTo(cx + q * 0.1, cy - q); ctx.lineTo(cx - q * 0.68, cy); ctx.lineTo(cx + q * 0.1, cy + q); ctx.stroke();
    } else {
      markerPath(ctx, marker, cx, cy, r); ctx.fillStyle = color; ctx.fill();
    }
    if (p.stroke && marker === 'circle') { ctx.strokeStyle = p.stroke; ctx.lineWidth = (p.strokeWidth || 1) * z; ctx.stroke(); }
    ctx.restore();
  }

  function draw(p) {
    if (!showGate && p.id && p.id.startsWith('gate.')) return;  // 覆盖面板由工具栏按钮控制显隐
    const [sx, sy] = toScreen(p.x, p.y);
    const z = cam.z * devicePixelRatio;
    switch (p.shape) {
      case '圆角矩形': {
        const w = (p.w || 0) * z, h = (p.h || 0) * z, r = Math.min(8 * z, w / 2, h / 2);
        ctx.beginPath();
        ctx.moveTo(sx + r, sy);
        ctx.arcTo(sx + w, sy, sx + w, sy + h, r);
        ctx.arcTo(sx + w, sy + h, sx, sy + h, r);
        ctx.arcTo(sx, sy + h, sx, sy, r);
        ctx.arcTo(sx, sy, sx + w, sy, r);
        ctx.closePath();
        if (p.color) { ctx.fillStyle = p.color; ctx.fill(); }
        if (p.stroke) { ctx.strokeStyle = p.stroke; ctx.lineWidth = (p.strokeWidth || 1) * z; if (p.dash) ctx.setLineDash(p.dash.map(v => v * z)); ctx.stroke(); ctx.setLineDash([]); }
        if (p.label && !p.hideLabel) drawText({ x: p.x + 3, y: p.y + 3, text: p.label }, 9, p.labelColor || '#070b12', 'bold');
        break;
      }
      case '矩形': {
        const w = (p.w || 0) * z, h = (p.h || 0) * z;
        if (p.color) { ctx.fillStyle = p.color; ctx.fillRect(sx, sy, w, h); }
        if (p.stroke) { ctx.strokeStyle = p.stroke; ctx.lineWidth = (p.strokeWidth || 1) * z; ctx.strokeRect(sx, sy, w, h); }
        break;
      }
      case '圆': {
        if (p.animate === 'pulse') {
          // 引擎心跳：真实 RuntimeSample 活跃时由终端绘制的脉动环（不参与业务判断）
          const ph = (performance.now() / 1000) % 1;
          ctx.save(); ctx.strokeStyle = p.color || '#29b6f6';
          ctx.globalAlpha = 1 - ph; ctx.lineWidth = 1.6 * z;
          ctx.beginPath(); ctx.arc(sx, sy, Math.max(2, (p.r || 8) * z) * (1 + ph * 0.9), 0, Math.PI * 2); ctx.stroke();
          ctx.globalAlpha = 1; ctx.fillStyle = p.color || '#29b6f6';
          ctx.beginPath(); ctx.arc(sx, sy, Math.max(1.5, (p.r || 8) * z * 0.45), 0, Math.PI * 2); ctx.fill();
          ctx.restore(); break;
        }
        let cx = sx, cy = sy;
        if (p.animate === 'flow' && Array.isArray(p.particle_path) && p.particle_path.length > 1) {
          // 纯视觉动画：沿元统一体给出的折线路径循环流动（相位/速度均由渲染帧下发的真实流量决定）
          const pts = p.particle_path;
          const t = (((p.particle_phase || 0) + (performance.now() / 1000) * (p.particle_speed || 0.1)) % 1 + 1) % 1;
          let total = 0; const seg = [];
          for (let i = 0; i < pts.length - 1; i++) { const d = Math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]); seg.push(d); total += d; }
          let remain = t * (total || 1); let qx = pts[0][0], qy = pts[0][1];
          for (let i = 0; i < seg.length; i++) {
            if (remain <= seg[i] || i === seg.length - 1) { const u = seg[i] ? Math.min(1, remain / seg[i]) : 0; qx = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * u; qy = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * u; break; }
            remain -= seg[i];
          }
          [cx, cy] = toScreen(qx, qy);
        }
        drawMarker(ctx, p, cx, cy, Math.max(1.2, (p.r || 3) * z), z);
        break;
      }
      case '贝塞尔曲线': {
        const [, sy1] = toScreen(0, p.y);
        const [sx2, sy2] = toScreen(p.x2 || 0, p.y2 || 0);
        const [c1x, c1y] = toScreen(p.c1x || 0, p.c1y || 0);
        const [c2x, c2y] = toScreen(p.c2x || 0, p.c2y || 0);
        ctx.beginPath();
        ctx.moveTo(sx, sy1);
        ctx.bezierCurveTo(c1x, c1y, c2x, c2y, sx2, sy2);
        ctx.strokeStyle = p.stroke || '#4b6bff';
        ctx.lineWidth = (p.strokeWidth || 1.2) * z;
        if (p.dash) ctx.setLineDash(p.dash.map(v => v * z)); else ctx.setLineDash([]);
        ctx.stroke();
        ctx.setLineDash([]);
        break;
      }
      case '线段': {
        const [sx2, sy2] = toScreen(p.x2 || 0, p.y2 || 0);
        ctx.beginPath(); ctx.moveTo(sx, sy); ctx.lineTo(sx2, sy2);
        ctx.strokeStyle = p.stroke || '#495a7a'; ctx.lineWidth = (p.strokeWidth || 1) * z;
        if (p.dash) ctx.setLineDash(p.dash.map(v => v * z)); else ctx.setLineDash([]);
        ctx.stroke(); ctx.setLineDash([]);
        break;
      }
      case '箭头': {
        const [sx2, sy2] = toScreen(p.x2 || 0, p.y2 || 0);
        const dx = sx2 - sx, dy = sy2 - sy, len = Math.hypot(dx, dy) || 1, ux = dx / len, uy = dy / len, hs = 6 * z;
        ctx.save(); ctx.strokeStyle = p.stroke || '#29b6f6'; ctx.fillStyle = p.stroke || '#29b6f6'; ctx.lineWidth = (p.strokeWidth || 1.2) * z;
        if (p.dash) ctx.setLineDash(p.dash.map(v => v * z));
        ctx.beginPath(); ctx.moveTo(sx, sy); ctx.lineTo(sx2 - ux * hs * 0.8, sy2 - uy * hs * 0.8); ctx.stroke(); ctx.setLineDash([]);
        ctx.beginPath(); ctx.moveTo(sx2, sy2); ctx.lineTo(sx2 - ux * hs - uy * hs * 0.55, sy2 - uy * hs + ux * hs * 0.55); ctx.lineTo(sx2 - ux * hs + uy * hs * 0.55, sy2 - uy * hs - ux * hs * 0.55); ctx.closePath(); ctx.fill();
        ctx.restore(); break;
      }
      case '定时器环': {
        const r = Math.max(3, (p.r || 9) * z), v = Math.max(0, Math.min(1, Number(p.value) || 0));
        ctx.save(); ctx.lineCap = 'round';
        ctx.strokeStyle = '#26364d'; ctx.lineWidth = Math.max(2, 2.8 * z);
        ctx.beginPath(); ctx.arc(sx, sy, r, 0, Math.PI * 2); ctx.stroke();
        ctx.strokeStyle = p.running ? (p.color || '#e0b341') : '#7a6a3a'; ctx.lineWidth = Math.max(2.2, 3.2 * z);
        if (!p.running) ctx.setLineDash([Math.max(2, 2.4 * z), Math.max(2, 2.0 * z)]);
        ctx.beginPath(); ctx.arc(sx, sy, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * v); ctx.stroke(); ctx.setLineDash([]);
        ctx.fillStyle = p.running ? (p.color || '#e0b341') : '#8a7a4d';
        ctx.beginPath(); ctx.moveTo(sx, sy); ctx.lineTo(sx + Math.cos(-Math.PI / 2 + Math.PI * 2 * v) * r * 0.62, sy + Math.sin(-Math.PI / 2 + Math.PI * 2 * v) * r * 0.62); ctx.lineTo(sx, sy); ctx.fill();
        ctx.beginPath(); ctx.arc(sx, sy, Math.max(1.2, 1.8 * z), 0, Math.PI * 2); ctx.fill();
        ctx.restore(); break;
      }
      case '文字':
        if (p.rows) drawLegendSheet(p, z); else drawText(p, p.size, p.color, p.weight, p.align);
        break;
      case '进度条': {
        const w = (p.w || 0) * z, h = (p.h || 6) * z;
        ctx.fillStyle = '#20293a'; ctx.fillRect(sx, sy, w, h);
        ctx.fillStyle = p.color || '#2ecc71'; ctx.fillRect(sx, sy, w * Math.max(0, Math.min(1, p.value || 0)), h);
        break;
      }
      default:
        break;
    }
  }

  function rebuildCardIndex() {
    cardIndex = new Map();
    for (const p of prims.values()) {
      if (p.id && p.id.startsWith('card.') && p.id.endsWith('.frame')) {
        const bid = p.id.slice(5, -6);
        cardIndex.set(bid, { x: p.x, y: p.y, w: p.w || 0, h: p.h || 0 });
      }
    }
  }

  function fitScene() {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const p of prims.values()) {
      const xs = [p.x], ys = [p.y];
      if (p.w) xs.push(p.x + p.w); if (p.h) ys.push(p.y + p.h);
      if (p.x2 !== undefined) xs.push(p.x2); if (p.y2 !== undefined) ys.push(p.y2);
      for (const x of xs) { if (!Number.isFinite(x)) continue; for (const y of ys) { if (!Number.isFinite(y)) continue; minX = Math.min(minX, x - 10); minY = Math.min(minY, y - 10); maxX = Math.max(maxX, x + 10); maxY = Math.max(maxY, y + 10); } }
    }
    if (!Number.isFinite(minX) || maxX <= minX || maxY <= minY) return;
    // 避让左侧资源库/顶部模式栏与工具栏/底部面板，保证结界三层与汽泡外被拦配置都在可视区
    const rpEl = document.getElementById('resource-panel');
    const rpRect = rpEl ? rpEl.getBoundingClientRect() : null;
    const left = rpRect && rpRect.width > 4 ? rpRect.right + 12 : 18;
    const top = 86;
    const bottom = 58;
    const W = Math.max(320, window.innerWidth - left - 16), H = Math.max(240, window.innerHeight - top - bottom);
    cam.z = Math.max(0.05, Math.min(4.0, Math.min(1.5, Math.min(W / (maxX - minX), H / (maxY - minY)))));
    cam.x = left - minX * cam.z;
    cam.y = top - minY * cam.z;
  }

  function redraw() {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = '#070b12';
    ctx.fillRect(0, 0, cv.width, cv.height);
    // 世界坐标网格（视口裁剪，无穷画布）
    const step = 80 * cam.z * devicePixelRatio;
    if (step > 8) {
      ctx.strokeStyle = '#0d1522';
      ctx.lineWidth = 1;
      const ox = (cam.x * devicePixelRatio) % step, oy = (cam.y * devicePixelRatio) % step;
      for (let x = ox; x < cv.width; x += step) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, cv.height); ctx.stroke(); }
      for (let y = oy; y < cv.height; y += step) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(cv.width, y); ctx.stroke(); }
    }
    for (const p of layerOrder()) draw(p);
    hud.textContent = `图元 ${prims.size} · 相机 (${cam.x.toFixed(0)}, ${cam.y.toFixed(0)}) ×${cam.z.toFixed(2)} · 帧 ${frameDigest.slice(0, 12)}`;
    ensureParticleAnimation();
  }

  let animTimer = null;
  function ensureParticleAnimation() {
    if (animTimer !== null) return;
    animTimer = setInterval(() => {
      if (document.hidden) return;
      for (const p of prims.values()) {
        if ((p.animate === 'flow' && Array.isArray(p.particle_path)) || p.animate === 'pulse') { redraw(); break; }
      }
    }, 50);
  }

  // ---------------------------------------------------------------- 卡片详情（纯展示）
  function showDetail(bid) {
    if (!detail || detail.id !== bid) { detail = { id: bid, lines: null }; requestDetail(bid); }
    renderPanel();
  }

  let pendingDetailFor = null;
  function requestDetail(bid) {
    if (sock && sock.readyState === WebSocket.OPEN) {
      pendingDetailFor = bid;
      sock.send(JSON.stringify({ type: 'detail', id: bid }));
    }
  }

  function renderPanel() {
    if (!detail) { panel.style.display = 'none'; return; }
    panel.style.display = 'block';
    const rows = (detail.lines || []).map((l) => `<div class="row"><span class="k">${l.k}</span><span class="v ${l.cls || ''}">${l.v}</span></div>`).join('');
    panelBody.innerHTML = `<div class="head">${detail.id}</div>${rows || '<div class="row">加载中…</div>'}`;
  }

  function renderProtocolTable(table) {
    if (!table) return;
    if (window.ProtocolDesignView && designView && designOverlay) {
      // 协议可视化设计界面：清晰端口/正交连线/断点/规则高亮/检查器（数据全部来自元统一体）
      window.ProtocolDesignView.mount(designView, table, { onClose: () => { if (designOverlay) designOverlay.style.display = 'none'; } });
      designOverlay.style.display = 'flex';
      return;
    }
    panel.style.display = 'block';
    const rules = table.rules.map((r) => `<div class="row"><span class="k">${r.id}</span><span class="v">${r.name}</span></div>`).join('');
    const forms = table.forms.map((f) => `<span class="chip ${f.legal ? 'ok' : 'bad'}">${f.form} ${f.name}</span>`).join('');
    panelBody.innerHTML = `<div class="head">协议表（R1–R16 · 32 形态）</div>${rules}<div class="head2">32 形态</div><div class="chips">${forms}</div>`;
  }

  // ---------------------------------------------------------------- 连线 / 异常红框 点击
  // 终端只做命中检测，文字全部取自元统一体下发的图元本身（不推断、不计算）。
  // 线段图元没有 w/h，只有 x1,y1,x2,y2（断流杆、dash 都是），必须单独做点到线段距离判定，
  // 否则「点连线」永远命不中，只能命中也覆盖该处的背景气泡。
  function hitSegment(p, wx, wy, tol) {
    const x1 = p.x, y1 = p.y, x2 = p.x + (p.dx ?? (p.x2 ?? p.x)), y2 = p.y + (p.dy ?? (p.y2 ?? p.y));
    if (x1 === undefined || y1 === undefined) return false;
    const ax = p.x2 !== undefined ? p.x2 : x2, ay = p.y2 !== undefined ? p.y2 : y2;
    const vx = ax - x1, vy = ay - y1;
    const len2 = vx * vx + vy * vy;
    const t = len2 === 0 ? 0 : Math.max(0, Math.min(1, ((wx - x1) * vx + (wy - y1) * vy) / len2));
    const px = x1 + t * vx, py = y1 + t * vy;
    return Math.hypot(wx - px, wy - py) <= tol;
  }

  // 命中优先级：面积最小的最精确；但背景气泡（图层=背景）铺满全图，必须排在所有东西之后，
  // 否则点哪儿都只会弹出背景。断流杆/异常框/连线都画在背景之上。
  function hitRank(p) {
    if (p.layer === '背景') return 2;
    if (p.id.startsWith('broken.') || p.id.startsWith('link.') || p.id.endsWith('.anomaly.box')) return 0;
    return 1;
  }

  function hitPrimitive(wx, wy) {
    let best = null;
    for (const p of prims.values()) {
      if (p.shape === '文字' || p.shape === '多点折线') continue;
      const w = p.w || 0, h = p.h || 0;
      let inside;
      if (!w || !h) {
        if (p.shape === '线段') { inside = hitSegment(p, wx, wy, 7); }
        else { continue; }
        if (!inside) continue;
        const rank = hitRank(p);
        if (!best || rank < best.rank) best = { p, rank, area: 0 };
        continue;
      }
      if (wx >= p.x - 6 && wx <= p.x + w + 6 && wy >= p.y - 6 && wy <= p.y + h + 6) {
        const rank = hitRank(p);
        const area = w * h;
        if (!best || rank < best.rank || (rank === best.rank && area < best.area)) best = { p, rank, area };
      }
    }
    return best ? best.p : null;
  }

  function showPrimitive(p) {
    if (p && p.id && p.id.startsWith('link.')) {
      const eid = p.id.replace(/\.seg\.\d+$/, '');
      const merged = Object.assign({}, p);
      for (const q of [prims.get(eid), prims.get(eid + '.label')]) if (q) Object.assign(merged, q);
      p = merged;
    }
    const lines = [];
    for (const d of (p.details || [])) {
      const i = String(d).indexOf(':');
      if (i > 0) lines.push({ k: String(d).slice(0, i), v: String(d).slice(i + 1).trim() });
      else lines.push({ k: '运行事实', v: String(d) });
    }
    if (p.shape === '定时器环') {
      lines.push({ k: '定时器', v: `${p.kind || '—'} · 剩余 ${p.remaining === null || p.remaining === undefined ? '—' : Number(p.remaining).toFixed(1) + 's'} / interval ${p.interval === null || p.interval === undefined ? '—' : Number(p.interval).toFixed(1) + 's'} · ${p.running ? '运行倒计时中' : '已配置待触发'}` });
      lines.push({ k: '环填充', v: `${Math.round((Number(p.value) || 0) * 100)}%（弧形=剩余时间比例，实线=运行中，虚线=待触发）` });
    }
    if (p.stroke || p.color) lines.push({ k: '颜色', v: String(p.stroke || p.color) });
    if (p.schema) lines.push({ k: '数据类型', v: `${p.schema}（同 schema 同色；色值 ${p.schema_color || p.stroke || p.color || ''}）` });
    if (p.event_kind) lines.push({ k: '事件种类', v: `${p.event_kind}（粒子/标记形状 ${p.event_marker || p.marker || 'circle'}）` });
    if (p.port_family) lines.push({ k: '端口族', v: `${p.port_family}（标记 ${p.port_marker || p.marker || 'circle'}）` });
    if (p.sem) lines.push({ k: '流语义 sem', v: String(p.sem) });
    if (p.backpressure || p.port_bp) lines.push({ k: '背压约束', v: `${p.port_bp || p.backpressure}（端口边框：block 粗实 / drop 虚 / buffer 双环）` });
    if (p.stream) lines.push({ k: '流契约', v: String(p.stream) });
    if (p.src || p.dst) lines.push({ k: '方向', v: `${p.src || '?'} → ${p.dst || '?'}` });
    if (p.flow !== undefined) lines.push({ k: '实时流量', v: `${p.flow} 条（粒子速度 ${(p.particle_speed !== undefined ? Number(p.particle_speed) : (0.10 + Math.min(Number(p.flow) || 0, 20) * 0.012) + Math.min(Number(p.reactivity) || 0, 30) * 0.004).toFixed(2)}${p.reactivity !== undefined ? ' · 源反应性 ' + p.reactivity : ''}）` });
    if (p.payload) lines.push({ k: '载荷语义', v: String(p.payload) });
    if (p.link_kind) lines.push({ k: '连线类型', v: String(p.link_kind) });
    if (p.dash) lines.push({ k: '线型', v: `dash ${JSON.stringify(p.dash)}（sem=${p.sem || 'snapshot/断流'}）` });
    if (p.w) lines.push({ k: '尺寸', v: `${Math.round(p.w)} × ${Math.round(p.h)}` });
    if (p.text) lines.push({ k: '文字', v: p.text });
    if (p.layer) lines.push({ k: '图层', v: p.layer });
    if (p.shape) lines.push({ k: '形状', v: p.shape });
    lines.push({ k: '图元 id', v: p.id });
    detail = { id: p.id, lines };
    renderPanel();
  }

  // ---------------------------------------------------------------- WebSocket
  let sock = null;
  function connect() {
    const params = new URLSearchParams(location.search);
    const wsPort = params.get('ws') || location.port;
    const proto = location.protocol === 'https:' ? 'wss' : 'ws';
    sock = new WebSocket(`${proto}://${location.hostname}:${wsPort}/ws`);
    sock.onopen = () => { hud.textContent = '已连接'; sock.send(JSON.stringify({ type: 'hello' })); };
    sock.onmessage = (msg) => {
      const data = JSON.parse(msg.data);
      if (data.kind === 'RenderFrame') {
        for (const op of data.ops) apply(op);
        frameDigest = data.digest || frameDigest;
        rebuildCardIndex();
        if (autoFit && prims.size > 10) { fitScene(); autoFit = false; }
        redraw();
      } else if (data.kind === 'Snapshot') {
        prims.clear();
        for (const p of data.primitives) prims.set(p.id, applyVStyle(p));
        frameDigest = data.digest || '';
        rebuildCardIndex();
        if (autoFit && prims.size > 10) { fitScene(); autoFit = false; }
        redraw();
      } else if (data.kind === 'Detail') {
        if (detail && data.id === detail.id) { detail.lines = data.lines; renderPanel(); }
      } else if (data.kind === 'ProtocolTable') {
        renderProtocolTable(data.table);
      } else if (data.kind === 'Status') {
        hud.textContent = data.text;
      }
    };
    sock.onclose = () => { hud.textContent = '断开，3s 后重连'; setTimeout(connect, 3000); };
  }

  // ---------------------------------------------------------------- 相机与交互
  cv.addEventListener('wheel', (e) => {
    e.preventDefault(); autoFit = false;
    const factor = e.deltaY < 0 ? 1.1 : 1 / 1.1;
    const mx = e.clientX, my = e.clientY;
    cam.x = mx - (mx - cam.x) * factor;
    cam.y = my - (my - cam.y) * factor;
    cam.z = Math.max(0.05, Math.min(4.0, cam.z * factor));
    redraw();
  }, { passive: false });

  let dragging = null;
  let moved = false;
  cv.addEventListener('mousedown', (e) => { dragging = { x: e.clientX, y: e.clientY }; moved = false; autoFit = false; });
  window.addEventListener('mouseup', (e) => {
    if (dragging && !moved && e.target === cv) {
      // 点击（非拖拽）：检查是否点在卡片上 → 显示详情
      const wx = e.clientX / cam.z - cam.x / cam.z;
      const wy = e.clientY / cam.z - cam.y / cam.z;
      let hitCard = false;
      for (const [bid, r] of cardIndex) {
        if (wx >= r.x && wx <= r.x + r.w && wy >= r.y && wy <= r.y + r.h) { showDetail(bid); hitCard = true; break; }
      }
      // 没点在卡面上：再试异常红框 / 断流杆 / 连线（它们的文字来自图元本身）
      if (!hitCard) {
        const p = hitPrimitive(wx, wy);
        if (p) showPrimitive(p);
      }
    }
    dragging = null;
  });
  window.addEventListener('mousemove', (e) => {
    if (!dragging) return;
    if (Math.abs(e.clientX - dragging.x) + Math.abs(e.clientY - dragging.y) > 3) moved = true;
    if (!moved) return;
    cam.x += e.clientX - dragging.x;
    cam.y += e.clientY - dragging.y;
    dragging = { x: e.clientX, y: e.clientY };
    redraw();
  });

  function workbenchOpen() { return document.body.classList.contains('wb-open'); }
  function protocolOverlayOpen() { return !!(designOverlay && getComputedStyle(designOverlay).display !== 'none'); }
  function toast(msg, ok) { if (window.__uiToast) window.__uiToast(msg, ok); else { const h = document.getElementById('hud'); if (h) h.textContent = msg; } }
  function zoomAround(factor) {
    const mx = window.innerWidth / 2, my = window.innerHeight / 2;
    autoFit = false;
    cam.x = mx - (mx - cam.x) * factor;
    cam.y = my - (my - cam.y) * factor;
    cam.z = Math.max(0.05, Math.min(4.0, cam.z * factor));
    redraw();
  }
  function fitTerminal() { autoFit = false; fitScene(); redraw(); }
  document.getElementById('btn-fit-view')?.addEventListener('click', () => {
    if (protocolOverlayOpen()) { const b = document.querySelector('#design-view [data-act="fit"]'); if (b) { b.click(); toast('协议设计界面 · 已适应全部内容', true); return; } }
    if (workbenchOpen()) { const d = window.__designDebug; if (d && d.fitWithFeedback) d.fitWithFeedback(); else if (d) d.fit(); return; }
    fitTerminal(); toast('协议画布 · 已适应全部内容（缩放 ' + cam.z.toFixed(2) + '×）', true);
  });
  document.getElementById('btn-entot-panel')?.addEventListener('click', async () => {
    const btn = document.getElementById('btn-entot-panel');
    const show = !document.body.classList.contains('entot-visible');
    document.body.classList.toggle('entot-visible', show);
    if (btn) { btn.classList.toggle('tool-active', show); btn.setAttribute('aria-pressed', show ? 'true' : 'false'); btn.textContent = show ? '收起 ENOT' : '调试 ENOT'; }
    if (show && window.__wbRefreshEntot) { try { await window.__wbRefreshEntot(); } catch (e) {} }
    toast(show ? 'ENOT 调试面板已展开 · E/N/O/T/U/P/F 实时只读数据' : 'ENOT 调试面板已折叠', true);
  });
  document.getElementById('btn-zoom-in')?.addEventListener('click', () => {
    if (protocolOverlayOpen()) { const b = document.querySelector('#design-view [data-act="in"]'); if (b) { b.click(); toast('协议设计界面 · 已放大', true); return; } }
    if (workbenchOpen()) { const d = window.__designDebug; if (d && d.zoomWithFeedback) d.zoomWithFeedback(1.2); else if (d) d.zoomAt(1.2); return; }
    zoomAround(1.18); toast('协议画布 · 已放大（缩放 ' + cam.z.toFixed(2) + '×）', true);
  });
  document.getElementById('btn-zoom-out')?.addEventListener('click', () => {
    if (protocolOverlayOpen()) { const b = document.querySelector('#design-view [data-act="out"]'); if (b) { b.click(); toast('协议设计界面 · 已缩小', true); return; } }
    if (workbenchOpen()) { const d = window.__designDebug; if (d && d.zoomWithFeedback) d.zoomWithFeedback(1 / 1.2); else if (d) d.zoomAt(1 / 1.2); return; }
    zoomAround(1 / 1.18); toast('协议画布 · 已缩小（缩放 ' + cam.z.toFixed(2) + '×）', true);
  });
  document.getElementById('btn-protocol').addEventListener('click', () => {
    if (sock && sock.readyState === WebSocket.OPEN) { sock.send(JSON.stringify({ type: 'protocol-table' })); toast('已请求协议可视化（R1–R16 / 32 形态）并打开设计界面', true); }
    else toast('协议可视化数据通道尚未连接，请稍候重试', false);
  });
  const designClose = document.getElementById('btn-design-close');
  if (designClose) designClose.addEventListener('click', () => { if (designOverlay) designOverlay.style.display = 'none'; toast('已关闭协议可视化，返回协议画布', true); });
  window.addEventListener('keydown', (e) => { if (e.key === 'Escape' && designOverlay) { designOverlay.style.display = 'none'; } });
  document.getElementById('btn-gate').addEventListener('click', () => {
    if (protocolOverlayOpen() && designOverlay) designOverlay.style.display = 'none';
    if (workbenchOpen()) { const c = document.getElementById('wb-head-close'); if (c) c.click(); }
    showGate = !showGate; redraw();
    const all = [...prims.values()].filter((p) => p.id && p.id.startsWith('gate.')).length;
    const btn = document.getElementById('btn-gate'); if (btn) { btn.classList.toggle('tool-active', showGate); btn.setAttribute('aria-pressed', showGate ? 'true' : 'false'); }
    toast((showGate ? '闸门/开关覆盖：已显示' : '闸门/开关覆盖：已隐藏') + ' · gate 图元 ' + all + ' 个' + (showGate && all === 0 ? '（当前场景无 gate 图元；工作台已收起）' : ''), true);
  });
  window.__terminalView = { fit: fitTerminal, zoomIn: () => zoomAround(1.18), zoomOut: () => zoomAround(1 / 1.18), state: () => ({ camera: { ...cam }, showGate, workbenchOpen: workbenchOpen() }) };
  const wbBtn = document.getElementById('btn-workbench');
  if (wbBtn) wbBtn.addEventListener('click', async () => { if (window.openWorkbench) { await window.openWorkbench(); toast('配置工作台已打开 · 自由设计画布 / 检查器 / 资源库 / 底栏', true); } });  document.getElementById('btn-close').addEventListener('click', () => { detail = null; panel.style.display = 'none'; });

  window.addEventListener('resize', resize);
  resize();
  connect();
})();
