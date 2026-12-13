/** terminal.js — 显示终端渲染器。写一次，永不改。
 *
 * 职责只有三件：接收渲染帧 → 应用图元操作 → 画像素。
 * 不读配置、不访问业务 state、不做任何业务计算（v24.0 §3.3/§7.2 V8/V9/V11）。
 */
(function () {
  const cv = document.getElementById('c');
  const ctx = cv.getContext('2d');
  const hud = document.getElementById('hud');

  const prims = new Map();          // id -> primitive
  const cam = { x: 0, y: 0, z: 1 }; // 世界坐标相机
  let frameDigest = '';

  function resize() {
    cv.width = Math.floor(window.innerWidth * devicePixelRatio);
    cv.height = Math.floor(window.innerHeight * devicePixelRatio);
    redraw();
  }

  function toScreen(x, y) {
    return [(x * cam.z + cam.x) * devicePixelRatio, (y * cam.z + cam.y) * devicePixelRatio];
  }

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
    const [sx, sy] = toScreen(p.x, p.y);
    const z = cam.z * devicePixelRatio;
    switch (p.shape) {
      case '圆角矩形': {
        const w = (p.w || 0) * z, h = (p.h || 0) * z, r = Math.min(12 * z, w / 2, h / 2);
        ctx.beginPath();
        ctx.moveTo(sx + r, sy);
        ctx.arcTo(sx + w, sy, sx + w, sy + h, r);
        ctx.arcTo(sx + w, sy + h, sx, sy + h, r);
        ctx.arcTo(sx, sy + h, sx, sy, r);
        ctx.arcTo(sx, sy, sx + w, sy, r);
        ctx.closePath();
        if (p.color) { ctx.fillStyle = p.color; ctx.fill(); }
        if (p.stroke) { ctx.strokeStyle = p.stroke; ctx.lineWidth = (p.strokeWidth || 1) * z; ctx.stroke(); }
        if (p.label) drawText({ x: p.x + 10, y: p.y + 8, text: p.label }, 11, p.stroke || '#8ea2c0', 'bold');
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
        ctx.stroke();
        break;
      }
      case '线段': {
        const [sx2, sy2] = toScreen(p.x2 || 0, p.y2 || 0);
        ctx.beginPath(); ctx.moveTo(sx, sy); ctx.lineTo(sx2, sy2);
        ctx.strokeStyle = p.stroke || '#495a7a'; ctx.lineWidth = (p.strokeWidth || 1) * z; ctx.stroke();
        break;
      }
      case '文字':
        drawText(p, p.size, p.color, p.weight);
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
        redraw();
      } else if (data.kind === 'Snapshot') {
        prims.clear();
        for (const p of data.primitives) prims.set(p.id, p);
        frameDigest = data.digest || '';
        redraw();
      } else if (data.kind === 'Status') {
        hud.textContent = data.text;
      }
    };
    sock.onclose = () => { hud.textContent = '断开，3s 后重连'; setTimeout(connect, 3000); };
  }

  // ---------------------------------------------------------------- 相机（视口只改变观察，不改变数据）
  cv.addEventListener('wheel', (e) => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.1 : 1 / 1.1;
    const mx = e.clientX, my = e.clientY;
    cam.x = mx - (mx - cam.x) * factor;
    cam.y = my - (my - cam.y) * factor;
    cam.z *= factor;
    redraw();
  }, { passive: false });

  let dragging = null;
  cv.addEventListener('mousedown', (e) => { dragging = { x: e.clientX, y: e.clientY }; });
  window.addEventListener('mouseup', () => { dragging = null; });
  window.addEventListener('mousemove', (e) => {
    if (!dragging) return;
    cam.x += e.clientX - dragging.x;
    cam.y += e.clientY - dragging.y;
    dragging = { x: e.clientX, y: e.clientY };
    redraw();
  });

  window.addEventListener('resize', resize);
  resize();
  connect();
})();
