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
  window.__terminalDebug = () => ({
    count: prims.size,
    cards: [...prims.values()].filter((p) => p.id && p.id.startsWith('card.') && p.id.endsWith('.frame')).length,
    bubble: [...prims.values()].filter((p) => p.id && p.id.startsWith('bubble.')).map((p) => ({ id: p.id, text: p.text || p.label || '' })),
    blocked: [...prims.values()].filter((p) => p.id && p.id.startsWith('blocked.')).map((p) => ({ id: p.id, text: p.text || '' })),
    rule_chips: [...prims.values()].filter((p) => p.id && p.id.startsWith('bubble.protocol.rule.') && p.id.endsWith('.text')).length,
  });

  function apply(op) {
    if (op.op === 'add' || op.op === 'update') {
      prims.set(op.primitive.id, op.primitive);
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
        if (p.stroke) { ctx.strokeStyle = p.stroke; ctx.lineWidth = (p.strokeWidth || 1) * z; ctx.stroke(); }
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
        ctx.beginPath();
        ctx.arc(sx, sy, Math.max(1, (p.r || 3) * z), 0, Math.PI * 2);
        ctx.fillStyle = p.color || '#6ea8ff';
        ctx.fill();
        if (p.stroke) { ctx.strokeStyle = p.stroke; ctx.lineWidth = (p.strokeWidth || 1) * z; ctx.stroke(); }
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
      case '文字':
        drawText(p, p.size, p.color, p.weight, p.align);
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
    cam.z = Math.max(0.25, Math.min(1.5, Math.min(W / (maxX - minX), H / (maxY - minY))));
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
    const lines = [];
    if (p.stroke || p.color) lines.push({ k: '颜色', v: String(p.stroke || p.color) });
    if (p.stream) lines.push({ k: '流契约', v: String(p.stream) });
    if (p.src || p.dst) lines.push({ k: '方向', v: `${p.src || '?'} → ${p.dst || '?'}` });
    if (p.dash) lines.push({ k: '断点', v: '红色虚线 / 断口标记' });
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
        for (const p of data.primitives) prims.set(p.id, p);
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
    cam.z *= factor;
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

  document.getElementById('btn-protocol').addEventListener('click', () => {
    if (sock && sock.readyState === WebSocket.OPEN) sock.send(JSON.stringify({ type: 'protocol-table' }));
  });
  const designClose = document.getElementById('btn-design-close');
  if (designClose) designClose.addEventListener('click', () => { if (designOverlay) designOverlay.style.display = 'none'; });
  window.addEventListener('keydown', (e) => { if (e.key === 'Escape' && designOverlay) designOverlay.style.display = 'none'; });
  document.getElementById('btn-gate').addEventListener('click', () => { showGate = !showGate; redraw(); });
  const wbBtn = document.getElementById('btn-workbench');
  if (wbBtn) wbBtn.addEventListener('click', () => { if (window.openWorkbench) window.openWorkbench(); });
  document.getElementById('btn-close').addEventListener('click', () => { detail = null; panel.style.display = 'none'; });

  window.addEventListener('resize', resize);
  resize();
  connect();
})();
