"use strict";

/* 统一体量化交易系统 · 运行/调试/展示动画面板
 *
 * 所有图形数据只来自 /api/telemetry 的只读旁路与 /api/graph 快照，
 * 不写入引擎、不改动统一体契约；暂停/关闭动效时动画冻结，遥测照常刷新。
 */

(function () {
  const BINS = 24;          // 每张卡片 I/O 直方图的时间分箱数
  const SEQ = 48;           // 全局序列长度
  const HUES = [205, 186, 162, 136, 111, 86, 58, 28, 8, 340, 314];
  const STATUS_TEXT = { queued: "排队", delivered: "已投递", processed: "已处理", dropped: "丢弃" };

  const OPS = {
    started: false,
    telemetry: null,
    graph: null,
    hist: new Map(),        // cardId → {recv, send, kinds, ms, recvStreams, sendStreams, ...}
    frames: [],
    tput: [],
    lat: [],
    bp: [],
    snapBytes: [],
    series: {},
    eventsPerPoll: 0,
    lastSeq: -1,
    lastFrameIter: -1,
    lastTimerTs: -1,
    renewAt: new Map(),
    engineDots: [],
    flowDots: [],
    flowParticles: [],
    newPerStream: new Map(),
    trackEventId: null,
    trackEvent: null,
    nowAt: 0,
    rate: 1,
    cardCanvas: [],
    miniCanvas: [],
    lastCardDraw: 0,
    lastMiniDraw: 0,
    lastGraphDrain: 0,
    frozenDraw: false,
    deckCollapsed: false,
    pollTimer: null,
    jobTimers: {},
    shownDsl: "",
    // 单一界面 · 模式状态机：只有一份模式状态，禁止按模式复制视图
    mode: "run",
    replayFrozen: null,
    replayIndex: 0,
    replayPlaying: false,
    replayLastTick: 0,
    liveTelemetry: null,
  };
  window.OPS = OPS;

  /* ---------- 组件配置：新增视图只加配置，不复制绘制代码 ---------- */

  // 顶部六个动画单元；frame 循环只遍历这张表
  const OPS_VIEWS = [
    { canvas: "engine-canvas", draw: function (now) { drawEngine(now); } },
    { canvas: "flow-canvas", draw: function (now) { drawFlow(now); } },
    { canvas: "timer-canvas", draw: function (now) { drawTimers(now); } },
    { canvas: "global-canvas", draw: function (now) { drawGlobal(now); } },
    { canvas: "monitor-canvas", draw: function (now) { drawMonitor(now); } },
    { canvas: "equity-canvas", draw: function (now) { drawEquity(now); } },
  ];

  // 每卡三类分布：同一套分布动画组件，按 key 取数据源与绘制策略
  const CARD_VIZ = [
    { key: "io", label: "收发", draw: drawIODistribution },
    { key: "freq", label: "频率", draw: drawFreqDistribution },
    { key: "lat", label: "耗时", draw: drawLatencyDistribution },
  ];
  window.CARD_VIZ = CARD_VIZ.map(function (v) { return { key: v.key, label: v.label }; });

  // 六种模式：只控制「能编辑什么 / 显示什么 / 时间源是谁」，视图完全复用
  const MODES = {
    run: { label: "运行", pause: false, timeSource: "引擎实时" },
    design: { label: "设计", pause: true, timeSource: "引擎暂停" },
    debug: { label: "调试", pause: true, timeSource: "引擎暂停" },
    replay: { label: "回放", pause: true, timeSource: "已记录时间线" },
    simulate: { label: "仿真", pause: false, timeSource: "历史行情" },
    present: { label: "展示", pause: false, timeSource: "引擎实时" },
  };
  OPS.MODES = MODES;
  OPS.OPS_VIEWS = OPS_VIEWS;

  /* ---------- 工具 ---------- */

  function zeros(n) {
    const out = new Array(n);
    for (let i = 0; i < n; i += 1) out[i] = 0;
    return out;
  }

  function clamp(value, lo, hi) {
    return Math.max(lo, Math.min(hi, value));
  }

  function num(value, fallback) {
    const n = Number(value);
    return isFinite(n) ? n : (fallback === undefined ? 0 : fallback);
  }

  function fmtBytes(value) {
    const n = num(value, 0);
    if (n >= 1048576) return (n / 1048576).toFixed(1) + "MB";
    if (n >= 1024) return (n / 1024).toFixed(1) + "KB";
    return Math.round(n) + "B";
  }

  function fmtNum(value, digits) {
    const n = num(value, 0);
    const d = digits === undefined ? 2 : digits;
    if (Math.abs(n) >= 1e6) return (n / 1e6).toFixed(2) + "M";
    return n.toFixed(d);
  }

  function hueOf(name) {
    const text = String(name || "");
    let hash = 0;
    for (let i = 0; i < text.length; i += 1) {
      hash = (hash * 31 + text.charCodeAt(i)) % 360;
    }
    return HUES[hash % HUES.length];
  }

  function percentile(values, p) {
    if (!values.length) return 0;
    const sorted = values.slice().sort(function (a, b) { return a - b; });
    const index = clamp(Math.floor((sorted.length - 1) * p / 100), 0, sorted.length - 1);
    return sorted[index];
  }

  function canvasOf(id) {
    return document.getElementById(id);
  }

  // 按 CSS 尺寸设置画布像素尺寸（DPR 适配），返回逻辑宽高
  function fit(cv) {
    if (!cv) return null;
    const dpr = clamp(window.devicePixelRatio || 1, 1, 2);
    const w = Math.max(40, Math.round(cv.clientWidth || cv.width || 200));
    const h = Math.max(20, Math.round(cv.clientHeight || Number(cv.getAttribute("height")) || 60));
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) {
      cv.width = Math.round(w * dpr);
      cv.height = Math.round(h * dpr);
    }
    const ctx = cv.getContext("2d");
    if (!ctx) return null;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx: ctx, w: w, h: h };
  }

  function histFor(cardId) {
    let h = OPS.hist.get(cardId);
    if (!h) {
      h = {
        recv: zeros(BINS),
        send: zeros(BINS),
        dispRecv: zeros(BINS),
        dispSend: zeros(BINS),
        dispFreq: zeros(BINS),
        kinds: new Map(),
        dispKinds: new Map(),
        ms: [],
        recvStreams: new Map(),
        sendStreams: new Map(),
        lastIter: -1,
        recvTotal: 0,
        sendTotal: 0,
      };
      OPS.hist.set(cardId, h);
    }
    return h;
  }

  function decayMap(map, factor) {
    const dead = [];
    map.forEach(function (value, key) {
      const next = value * factor;
      if (next < 0.22) dead.push(key);
      else map.set(key, next);
    });
    dead.forEach(function (key) { map.delete(key); });
  }

  function topStream(map) {
    let best = "";
    let bestValue = -1;
    map.forEach(function (value, key) {
      if (value > bestValue) {
        bestValue = value;
        best = String(key);
      }
    });
    return best;
  }

  /* ---------- 遥测摄入 ---------- */

  OPS.ingest = function ingest(t) {
    if (!t || typeof t !== "object") return;
    // 回放导出遥测：同一渲染入口，只把数据源换成冻结切片
    if (t.__replay) {
      try {
        OPS.telemetry = t;
        OPS.graph = (typeof state !== "undefined" ? state.graph : null) || OPS.graph;
        const frames = Array.isArray(t.frames) ? t.frames : [];
        OPS.frames = frames.slice(-SEQ);
        OPS.tput = OPS.frames.map(function (f) { return num(f.deliveries); });
        OPS.lat = OPS.frames.map(function (f) { return num(f.fn_ms); });
        OPS.bp = OPS.frames.map(function (f) { return num(f.backpressure); });
        OPS.snapBytes = OPS.frames.map(function (f) { return num(f.snapshot_bytes); });
        // 折叠态微型图也随回放帧同步，避免显示实时残留
        OPS.series.events = OPS.frames.map(function (f) { return num(f.events); });
        OPS.series.frames = OPS.frames.map(function (f) { return num(f.deliveries); });
        OPS.series.snap = OPS.frames.map(function (f) { return num(f.snapshot_bytes); });
        OPS.series.timers = OPS.frames.map(function () { return num(t.timer_entries); });
        renderTexts(t);
      } catch (err) {
        OPS.lastError = err && err.message ? err.message : String(err);
      }
      return;
    }
    try {
      const nowWall = performance.now();
      const prev = OPS.telemetry;
      const currentNow = num(t.now, 0);
      if (prev) {
        const dt = Math.max(0.05, (nowWall - OPS.nowAt) / 1000);
        let rate = (currentNow - num(prev.now, 0)) / dt;
        if (t.paused) rate = 0;
        OPS.rate = clamp(rate, 0, 60);
      }
      OPS.nowAt = nowWall;
      OPS.telemetry = t;
      OPS.graph = (typeof state !== "undefined" ? state.graph : null) || OPS.graph;

      const frames = Array.isArray(t.frames) ? t.frames : [];
      const lastFrame = frames.length ? frames[frames.length - 1] : null;
      // 切换图/重建引擎后迭代归零：重置增量游标与分箱，避免数据串图
      if (lastFrame && OPS.lastFrameIter >= 0 && num(lastFrame.iteration) < OPS.lastFrameIter) {
        OPS.reset();
      }
      if (lastFrame) OPS.lastFrameIter = num(lastFrame.iteration);

      OPS.frames = frames.slice(-SEQ);
      OPS.tput = OPS.frames.map(function (f) { return num(f.deliveries); });
      OPS.lat = OPS.frames.map(function (f) { return num(f.fn_ms); });
      OPS.bp = OPS.frames.map(function (f) { return num(f.backpressure); });
      OPS.snapBytes = OPS.frames.map(function (f) { return num(f.snapshot_bytes); });

      /* 1) 每轮先把时间分箱右移一格，再把新事件计入最后一格 */
      OPS.hist.forEach(function (h) {
        h.recv.shift(); h.recv.push(0);
        h.send.shift(); h.send.push(0);
        decayMap(h.kinds, 0.45);
        decayMap(h.recvStreams, 0.5);
        decayMap(h.sendStreams, 0.5);
      });

      const cards = (OPS.graph && Array.isArray(OPS.graph.cards)) ? OPS.graph.cards : [];
      const prodsById = new Map();
      cards.forEach(function (card) {
        prodsById.set(card.id, Array.isArray(card.prods) ? card.prods : []);
      });

      /* 2) 事件增量：收 = 事件 bodies 含该卡；发 = 事件所在流属于该卡产出 */
      const events = Array.isArray(t.events) ? t.events : [];
      let fresh = 0;
      OPS.newPerStream = new Map();
      events.forEach(function (item) {
        const seq = num(item.seq, -1);
        if (seq <= OPS.lastSeq) return;
        fresh += 1;
        const stream = item.stream || item.kind || "—";
        OPS.newPerStream.set(stream, (OPS.newPerStream.get(stream) || 0) + 1);
        const bodies = Array.isArray(item.bodies) ? item.bodies : [];
        bodies.forEach(function (bodyId) {
          const h = histFor(bodyId);
          h.recv[BINS - 1] += 1;
          h.recvTotal += 1;
          h.recvStreams.set(stream, (h.recvStreams.get(stream) || 0) + 1);
          if (item.kind) h.kinds.set(item.kind, (h.kinds.get(item.kind) || 0) + 1);
        });
        cards.forEach(function (card) {
          const prods = prodsById.get(card.id) || [];
          if (!prods.length || prods.indexOf(stream) < 0) return;
          const h = histFor(card.id);
          h.send[BINS - 1] += 1;
          h.sendTotal += 1;
          h.sendStreams.set(stream, (h.sendStreams.get(stream) || 0) + 1);
        });
        if (seq > OPS.lastSeq) OPS.lastSeq = seq;
      });
      OPS.eventsPerPoll = fresh;

      /* 3) 每卡计算耗时（取新调用帧） */
      const calls = t.calls && typeof t.calls === "object" ? t.calls : {};
      cards.forEach(function (card) {
        const list = calls[card.id];
        if (!Array.isArray(list) || !list.length) return;
        const h = histFor(card.id);
        list.forEach(function (call) {
          const iter = num(call.iteration, -1);
          if (iter <= h.lastIter) return;
          h.ms.push(num(call.ms, 0));
          if (h.ms.length > SEQ) h.ms.shift();
        });
        h.lastIter = Math.max(h.lastIter, num(list[list.length - 1].iteration, h.lastIter));
      });

      /* 4) 定时器续订闪光 */
      const log = (t.timers && Array.isArray(t.timers.log)) ? t.timers.log : [];
      log.forEach(function (item) {
        const ts = num(item.ts, 0);
        if (ts <= OPS.lastTimerTs) return;
        OPS.lastTimerTs = ts;
        if (item.action === "renew" || item.action === "publish" || item.action === "register") {
          OPS.renewAt.set(String(item.body_id), nowWall);
        }
      });

      /* 5) 引擎节拍粒子：新帧按投递数生成（上限控制绘制量） */
      if (lastFrame && num(lastFrame.deliveries) > 0) {
        const count = Math.min(18, Math.max(2, Math.round(num(lastFrame.deliveries) / 2)));
        const hue = 190;
        for (let i = 0; i < count; i += 1) {
          OPS.engineDots.push({
            x: 8 + Math.random() * 12,
            y: 8 + Math.random() * 10,
            v: 0.9 + Math.random() * 0.7,
            hue: hue,
          });
        }
        if (OPS.engineDots.length > 220) OPS.engineDots = OPS.engineDots.slice(-220);
      }

      /* 6) 事件链路粒子：按每条流的新事件数生成 */
      OPS.newPerStream.forEach(function (count, streamName) {
        const lanes = OPS.laneNames || [];
        const lane = lanes.indexOf(streamName);
        if (lane < 0) return;
        const n = Math.min(5, count);
        const hue = hueOf(streamName);
        for (let i = 0; i < n; i += 1) {
          OPS.flowDots.push({
            x: 52 + Math.random() * 8,
            lane: lane,
            v: 0.32 + Math.random() * 0.5,
            hue: hue,
            life: 1,
          });
        }
        if (OPS.flowDots.length > 260) OPS.flowDots = OPS.flowDots.slice(-260);
      });

      /* 7) 全局/迷你序列 */
      const metrics = (t.backtest && t.backtest.metrics) || {};
      const attention = cards.reduce(function (sum, card) {
        try {
          return sum + (typeof attentionCount === "function" ? attentionCount(card) : 0);
        } catch (err) {
          return sum;
        }
      }, 0);
      const linter = (OPS.graph && OPS.graph.linter) || {};
      pushSeries("events", fresh);
      pushSeries("frames", num(lastFrame && lastFrame.deliveries));
      pushSeries("timers", num(t.timer_entries));
      pushSeries("subs", (t.watermarks || []).reduce(function (s, row) { return s + num(row.depth); }, 0));
      pushSeries("snap", num(t.store_bytes));
      pushSeries("attention", attention);
      pushSeries("refactor", (t.refactors || []).length);
      pushSeries("linter", num(linter.errors) + num(linter.warnings));
      pushSeries("equity", num(metrics.equity));
      /* 7b) S23 失败隔离序列：非健康统一体计数（telemetry.health），驱动失败隔离面板迷你火花 */
      const healthT = t.health || {};
      let healthBad = 0;
      Object.keys(healthT).forEach(function (id) {
        if (healthT[id] && healthT[id].status && healthT[id].status !== "healthy") healthBad += 1;
      });
      pushSeries("health", healthBad);

      /* 8) S22 监控三曲线：queue_level/timer_heap/recursion_depth（telemetry.monitor） */
      const monitor = t.monitor || {};
      pushSeries("monQueue", num(monitor.queue_level));
      pushSeries("monHeap", num(monitor.timer_heap));
      pushSeries("monRecur", num(monitor.recursion_depth));

      renderTexts(t);
    } catch (err) {
      // 动画摄入失败不能影响工作台轮询
      OPS.lastError = err && err.message ? err.message : String(err);
    }
  };

  function pushSeries(key, value) {
    if (!OPS.series[key]) OPS.series[key] = [];
    const list = OPS.series[key];
    list.push(num(value));
    if (list.length > SEQ) list.shift();
  }

  OPS.reset = function reset() {
    OPS.hist.clear();
    OPS.engineDots = [];
    OPS.flowDots = [];
    OPS.lastSeq = -1;
    OPS.lastFrameIter = -1;
    OPS.lastTimerTs = -1;
    OPS.renewAt.clear();
    OPS.trackEvent = null;
  };

  /* ---------- 回放：同一份遥测导出冻结时间线（不新建数据通道） ---------- */

  OPS.replayDays = [];
  OPS.replayGrain = "day";
  OPS.replayDay = 0;
  OPS.replayTimeline = [];

  function setReplayTimeline(frames, index, grain) {
    if (!OPS.replayFrozen) return;
    OPS.replayFrozen.frames = frames || [];
    OPS.replayGrain = grain;
    const range = document.getElementById("replay-range");
    if (range) {
      range.min = "0"; range.max = String(Math.max(0, (frames || []).length - 1));
      range.value = String(index);
    }
    OPS.applyReplayIndex(index);
  }

  OPS.captureReplay = async function captureReplay() {
    const live = OPS.liveTelemetry ||
      (typeof state !== "undefined" ? state.telemetry : null) || OPS.telemetry || {};
    try {
      // 优先取按日归档：198 个交易日一天一帧，仍走同一份遥测载荷
      const data = await getJSON("/api/replay");
      if (data && Array.isArray(data.frames) && data.frames.length) {
        OPS.replayDays = Array.isArray(data.days) ? data.days : [];
        OPS.replayTimeline = data.frames.slice();
        OPS.replayFrozen = Object.assign({}, live, data, { __source: "replay", __agg: true });
        OPS.replayDay = num(OPS.replayDays[OPS.replayDays.length - 1].index);
        OPS.replayPlaying = false;
        const scope = document.getElementById("replay-scope");
        if (scope) scope.textContent = "回放时间轴 · 按日下采样 " + OPS.replayDays.length +
          " 日 / " + data.frames.length + " 帧 · 可切日内细帧";
        setReplayTimeline(OPS.replayTimeline, OPS.replayTimeline.length - 1, "day");
        return true;
      }
    } catch (err) { /* 归档未就绪时退回实时遥测环形缓冲 */ }
    const frames = Array.isArray(live.frames) ? live.frames.slice() : [];
    const events = Array.isArray(live.events) ? live.events.slice() : [];
    // 事件环形缓冲只保留最近 400 条：时间轴从最早可回放事件对齐，避免前段空白帧
    let firstIter = Infinity;
    events.forEach(function (item) {
      if (item.iteration !== undefined) firstIter = Math.min(firstIter, num(item.iteration));
    });
    if (!isFinite(firstIter)) firstIter = frames.length ? num(frames[0].iteration, 0) : 0;
    const alignedFrames = frames.filter(function (frame) {
      return num(frame.iteration, 0) >= firstIter;
    });
    const alignedEvents = events.filter(function (item) {
      return num(item.iteration, 0) >= firstIter;
    });
    const calls = {};
    Object.keys(live.calls || {}).forEach(function (id) {
      calls[id] = Array.isArray(live.calls[id]) ? live.calls[id].slice() : [];
    });
    OPS.replayDays = [];
    OPS.replayTimeline = alignedFrames;
    OPS.replayFrozen = Object.assign({}, live, {
      frames: alignedFrames,
      events: alignedEvents,
      calls: calls,
      __source: "telemetry",
    });
    OPS.replayPlaying = false;
    OPS.replayGrain = "day";
    const scope = document.getElementById("replay-scope");
    if (scope) scope.textContent = "回放时间轴 · 最近帧窗口（按日归档未就绪）";
    setReplayTimeline(alignedFrames, Math.max(0, alignedFrames.length - 1), "day");
    return alignedFrames.length > 0;
  };

  OPS.loadReplayDay = async function loadReplayDay(dayIndex) {
    const data = await getJSON("/api/replay?day=" + encodeURIComponent(dayIndex));
    const frames = Array.isArray(data.frames) ? data.frames : [];
    OPS.replayDay = num(dayIndex);
    OPS.replayFrozen = Object.assign({}, OPS.replayFrozen, data);
    const btn = document.getElementById("btn-replay-grain");
    if (btn) btn.textContent = "按日全览";
    setReplayTimeline(frames, Math.max(0, frames.length - 1), "fine");
    return frames.length;
  };

  OPS.showReplayTimeline = function showReplayTimeline() {
    const btn = document.getElementById("btn-replay-grain");
    if (btn) btn.textContent = "日内细帧";
    const pos = Math.max(0, OPS.replayDays.findIndex(function (day) { return num(day.index) === num(OPS.replayDay); }));
    setReplayTimeline(OPS.replayTimeline, pos, "day");
  };

  // 按日归档只有流计数、没有事件原文：按卡片 subs/prods 重建三分布
  function rebuildAggHist(t) {
    OPS.hist.clear();
    OPS.renewAt.clear();
    const cards = (OPS.graph && Array.isArray(OPS.graph.cards)) ? OPS.graph.cards : [];
    const frames = t.frames || [];
    const currentIter = frames.length ? num(frames[frames.length - 1].iteration) : 0;
    const span = Math.max(1, Math.ceil(SEQ / BINS));
    frames.forEach(function (frame) {
      const slot = clamp(BINS - 1 - Math.floor((currentIter - num(frame.iteration, currentIter)) / span), 0, BINS - 1);
      const names = t.stream_names || [];
      const streams = {};
      (frame.streams || []).forEach(function (count, i) { if (count) streams[names[i]] = count; });
      cards.forEach(function (card) {
        (Array.isArray(card.subs) ? card.subs : []).forEach(function (stream) {
          const count = num(streams[stream]);
          if (!count) return;
          const h = histFor(card.id);
          h.recv[slot] += count;
          h.recvTotal += count;
          h.recvStreams.set(stream, (h.recvStreams.get(stream) || 0) + count);
          h.kinds.set(stream, (h.kinds.get(stream) || 0) + count);
        });
        (Array.isArray(card.prods) ? card.prods : []).forEach(function (stream) {
          const count = num(streams[stream]);
          if (!count) return;
          const h = histFor(card.id);
          h.send[slot] += count;
          h.sendTotal += count;
          h.sendStreams.set(stream, (h.sendStreams.get(stream) || 0) + count);
        });
      });
    });
    OPS.hist.forEach(function (h) {
      h.dispRecv = h.recv.slice();
      h.dispSend = h.send.slice();
      h.dispFreq = h.recv.slice();
      h.dispKinds = new Map(h.kinds);
    });
    let lastSeq = -1;
    frames.forEach(function (frame) { lastSeq = Math.max(lastSeq, num(frame.iteration, -1)); });
    OPS.lastSeq = lastSeq;
  }

  // 把冻结事件按迭代落进 24 个时间分箱，保证拖动时间轴时三分布动画同步回放
  function rebuildReplayHist(t) {
    if (t.__agg) { rebuildAggHist(t); return; }
    OPS.hist.clear();
    OPS.renewAt.clear();
    const cards = (OPS.graph && Array.isArray(OPS.graph.cards)) ? OPS.graph.cards : [];
    const prodsById = new Map();
    cards.forEach(function (card) {
      prodsById.set(card.id, Array.isArray(card.prods) ? card.prods : []);
    });
    const frames = t.frames || [];
    const currentIter = frames.length ? num(frames[frames.length - 1].iteration) : 0;
    const span = Math.max(1, Math.ceil(SEQ / BINS));
    (t.events || []).forEach(function (item) {
      const iter = num(item.iteration, currentIter);
      const slot = clamp(BINS - 1 - Math.floor((currentIter - iter) / span), 0, BINS - 1);
      const stream = item.stream || item.kind || "—";
      const bodies = Array.isArray(item.bodies) ? item.bodies : [];
      bodies.forEach(function (bodyId) {
        const h = histFor(bodyId);
        h.recv[slot] += 1;
        h.recvTotal += 1;
        h.recvStreams.set(stream, (h.recvStreams.get(stream) || 0) + 1);
        if (item.kind) h.kinds.set(item.kind, (h.kinds.get(item.kind) || 0) + 1);
      });
      cards.forEach(function (card) {
        const prods = prodsById.get(card.id) || [];
        if (!prods.length || prods.indexOf(stream) < 0) return;
        const h = histFor(card.id);
        h.send[slot] += 1;
        h.sendTotal += 1;
        h.sendStreams.set(stream, (h.sendStreams.get(stream) || 0) + 1);
      });
    });
    Object.keys(t.calls || {}).forEach(function (id) {
      const list = (t.calls[id] || []).filter(function (call) {
        return num(call.iteration, -1) <= currentIter;
      });
      const h = histFor(id);
      h.ms = list.map(function (call) { return num(call.ms, 0); }).slice(-SEQ);
      h.lastIter = currentIter;
    });
    // 拖动时不插值，直接对齐到该帧的累计分布
    OPS.hist.forEach(function (h) {
      h.dispRecv = h.recv.slice();
      h.dispSend = h.send.slice();
      h.dispFreq = h.recv.slice();
      h.dispKinds = new Map(h.kinds);
    });
    let lastSeq = -1;
    (t.events || []).forEach(function (item) { lastSeq = Math.max(lastSeq, num(item.seq, -1)); });
    OPS.lastSeq = lastSeq;
  }

  // 回放帧 → 动画粒子：不伪造事件，只用该帧已记录事件与投递数重新播撒
  function seedReplayMotion(frames, events) {
    OPS.engineDots = [];
    OPS.flowDots = [];
    const last = frames.length ? frames[frames.length - 1] : {};
    const currentIter = num(last.iteration, -1);
    const deliveries = num(last.deliveries);
    for (let i = 0; i < Math.min(14, Math.max(0, Math.round(deliveries))); i += 1) {
      OPS.engineDots.push({
        x: 8 + Math.random() * 12,
        y: 8 + Math.random() * 10,
        v: 0.9 + Math.random() * 0.7,
        hue: 190,
      });
    }
    const marks = ((OPS.replayFrozen && OPS.replayFrozen.watermarks) || []).slice()
      .sort(function (a, b) { return num(b.pushed) - num(a.pushed); });
    OPS.laneNames = marks.slice(0, 7).map(function (row) { return String(row.stream); });
    const counts = new Map();
    events.forEach(function (item) {
      if (num(item.iteration, -1) !== currentIter) return;
      const stream = item.stream || item.kind || "—";
      counts.set(stream, (counts.get(stream) || 0) + 1);
    });
    // 按日归档没有事件原文：用该帧的流计数数组播撒等量粒子
    if (!counts.size) {
      const names = (OPS.replayFrozen && OPS.replayFrozen.stream_names) || [];
      (last.streams || []).forEach(function (count, i) { if (count) counts.set(names[i], count); });
    }
    counts.forEach(function (count, streamName) {
      const lane = OPS.laneNames.indexOf(streamName);
      if (lane < 0) return;
      const hue = hueOf(streamName);
      for (let i = 0; i < Math.min(4, count); i += 1) {
        OPS.flowDots.push({
          x: 52 + Math.random() * 8,
          lane: lane,
          v: 0.32 + Math.random() * 0.5,
          hue: hue,
          life: 1,
        });
      }
    });
  }

  OPS.applyReplayIndex = function applyReplayIndex(index) {
    if (!OPS.replayFrozen) return;
    const all = OPS.replayFrozen.frames || [];
    const idx = clamp(Math.round(num(index, 0)), 0, Math.max(0, all.length - 1));
    const frames = all.slice(0, idx + 1);
    const currentIter = frames.length ? num(frames[frames.length - 1].iteration) : -1;
    const events = (OPS.replayFrozen.events || []).filter(function (item) {
      return num(item.iteration, -1) <= currentIter;
    });
    const calls = {};
    Object.keys(OPS.replayFrozen.calls || {}).forEach(function (id) {
      calls[id] = (OPS.replayFrozen.calls[id] || []).filter(function (call) {
        return num(call.iteration, -1) <= currentIter;
      });
    });
    const frame = frames.length ? frames[frames.length - 1] : {};
    const derived = Object.assign({}, OPS.replayFrozen, frame, {
      frames: frames,
      events: events,
      calls: calls,
      iteration: currentIter,
      paused: true,
      __replay: true,
    });
    OPS.replayIndex = idx;
    rebuildReplayHist(derived);
    seedReplayMotion(frames, events);
    const range = document.getElementById("replay-range");
    if (range) range.value = String(idx);
    // 回放条显式标注当前窗口属于哪一段：交易日序号/日期/迭代区间/粒度
    const days = OPS.replayDays || [];
    const day = OPS.replayGrain === "fine"
      ? days.find(function (item) { return num(item.index) === num(OPS.replayDay); }) || {}
      : days[idx] || {};
    const dayPos = day.index !== undefined ? days.findIndex(function (item) { return num(item.index) === num(day.index); }) + 1 : 0;
    const label = document.getElementById("replay-label");
    if (label) {
      label.textContent = dayPos
        ? "日 " + dayPos + "/" + days.length + (day.date ? " · " + day.date : "") +
          " · iter " + num(day.start_iter, currentIter) + "–" + num(day.end_iter, currentIter) +
          (OPS.replayGrain === "fine"
            ? " · 日内帧 " + (idx + 1) + "/" + Math.max(1, all.length) + " · iter " + currentIter
            : " · 按日下采样")
        : "帧 " + (idx + 1) + "/" + Math.max(1, all.length) +
          (frames.length ? " · iter " + currentIter : " · 空");
    }
    const digest = document.getElementById("replay-digest");
    if (digest) {
      digest.textContent = (OPS.replayFrozen.digest
        ? "digest " + String(OPS.replayFrozen.digest).slice(0, 12) + "…"
        : "digest —") + (days.length ? " · 覆盖 " + days.length + " 日" : "") +
        (OPS.replayPlaying ? " · 播放中" : " · 可拖动");
    }
    if (typeof window.applyTelemetry === "function") window.applyTelemetry(derived);
  };

  OPS.toggleReplayPlay = function toggleReplayPlay() {
    if (!OPS.replayFrozen) return;
    OPS.replayPlaying = !OPS.replayPlaying;
    OPS.replayLastTick = 0;
    if (OPS.replayPlaying && OPS.replayIndex >= (OPS.replayFrozen.frames || []).length - 1) {
      OPS.applyReplayIndex(0);
    }
    const btn = document.getElementById("btn-replay-play");
    if (btn) btn.textContent = OPS.replayPlaying ? "暂停回放" : "播放";
  };

  OPS.stepReplay = function stepReplay(delta) {
    if (!OPS.replayFrozen) return;
    OPS.replayPlaying = false;
    const btn = document.getElementById("btn-replay-play");
    if (btn) btn.textContent = "播放";
    OPS.applyReplayIndex(OPS.replayIndex + delta);
  };

  function projectedNow() {
    const t = OPS.telemetry;
    if (!t) return 0;
    if (t.paused) return num(t.now, 0);
    return num(t.now, 0) + (performance.now() - OPS.nowAt) / 1000 * OPS.rate;
  }

  /* ---------- 顶栏文本（文字只做标注） ---------- */

  function setText(id, text) {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  }

  function renderTexts(t) {
    const frames = OPS.frames;
    const last = frames.length ? frames[frames.length - 1] : {};
    setText("ops-beat", "帧 " + num(last.iteration) + " · 投 " + num(last.deliveries) +
      " · fn " + fmtNum(last.fn_ms, 3) + "ms");
    const watermarks = t.watermarks || [];
    const pushed = watermarks.reduce(function (s, row) { return s + num(row.pushed); }, 0);
    setText("ops-flow", "事件 " + pushed + " · 流 " + watermarks.length +
      (OPS.trackEventId ? " · 追踪 #" + OPS.trackEventId : ""));
    const timers = t.timers || {};
    setText("ops-timer", "堆 " + num(timers.heap_size) + " · 有效 " + (timers.entries || []).length +
      " · now " + fmtNum(projectedNow(), 1));
    const lat = OPS.lat || [];
    const p95 = percentile(lat, 95);
    const pools = t.pools || {};
    const resident = Object.keys(pools).reduce(function (s, key) {
      const counts = pools[key].stage_counts || {};
      return s + num(counts.Resident);
    }, 0);
    setText("ops-global", "p95 " + fmtNum(p95, 3) + "ms · 背压 " + num(t.backpressure) +
      " · 停留 " + resident);

    // S22：监控单元标注（四指标当前值，曲线见 drawMonitor）
    const mon = t.monitor || {};
    setText("ops-monitor", "队列 " + num(mon.queue_level) + " · 堆 " + num(mon.timer_heap) +
      " · 递归 " + num(mon.recursion_depth) + " · 快照 " + num(mon.snapshot_tree));

    const ds = t.data_source || {};
    const label = ds.source ? String(ds.source) : "—";
    const sourceText = label + (ds.start ? " · " + String(ds.start).slice(0, 10) + ".." +
      String(ds.end || "").slice(0, 10) : "") +
      (ds.days ? " · " + ds.days + "日" : "") +
      (ds.total_bars ? " · " + num(ds.bars) + "/" + num(ds.total_bars) + "Bar" :
        (ds.bars ? " · " + ds.bars + "Bar" : "")) +
      (ds.exhausted ? " · 已放完" : "");
    setText("ops-source", sourceText);

    const job = (t.jobs && t.jobs.backtest) || {};
    const metrics = (t.backtest && t.backtest.metrics) || {};
    const summary = job.summary || {};
    const events = (t.backtest && t.backtest.events) || {};
    const done = job.status === "ok" && summary.metrics;
    const m = (done ? summary.metrics : metrics) || {};
    const strategy = (done ? summary.strategy : (t.strategy || {})) || {};
    const calDs = (done ? (summary.data_source || ds) : ds) || {};
    const curve = (summary.equity_curve && summary.equity_curve.length)
      ? summary.equity_curve : (metrics.equity_curve || []);
    const parts = [];
    // 口径行：区间/标的/进度/是否完成，让实时进度与落盘结果不再看起来像两套结果
    const cal = [done ? "完整回测 · 已完成" : "实时运行 · 未完成"];
    if (calDs.source) {
      cal.push(esc(String(calDs.label || calDs.source)) +
        (calDs.start ? " " + esc(String(calDs.start).slice(0, 10)) + ".." +
          esc(String(calDs.end || "").slice(0, 10)) : ""));
    }
    if (calDs.days) cal.push(num(calDs.index) + "/" + num(calDs.days) + "日");
    if (calDs.total_bars) cal.push(num(calDs.bars) + "/" + num(calDs.total_bars) + "Bar");
    parts.push('<div class="rs-caliber ' + (done ? "done" : "live") + '">' + cal.join(" · ") + "</div>");
    const sName = String(strategy.name || "");
    if (sName || strategy.fast) {
      const syms = (strategy.symbols && strategy.symbols.length)
        ? strategy.symbols : (calDs.symbols || []);
      parts.push('<div class="rs-row"><span>策略</span><b>' + esc(sName || "—") +
        (strategy.fast ? " " + num(strategy.fast) + "/" + num(strategy.slow) : "") +
        (syms.length ? " · " + syms.length + "标的" : "") +
        (strategy.notional ? " · 名义" + fmtNum(strategy.notional, 0) : "") + "</b></div>");
    }
    if (m && (m.equity !== undefined || m.net_return !== undefined)) {
      parts.push('<div class="rs-row"><span>净值</span><b>' + fmtNum(m.equity, 2) +
        '</b><span>收益' + (done ? "" : "(至今)") + '</span><b class="' +
        (num(m.net_return) < 0 ? "neg" : "pos") + '">' +
        (num(m.net_return) * 100).toFixed(2) + "%</b></div>");
      parts.push('<div class="rs-row"><span>回撤' + (done ? "" : "(至今)") + '</span><b class="neg">' +
        (num(m.max_drawdown) * 100).toFixed(2) + '%</b><span>成交' + (done ? "" : "(事件)") + '</span><b>' +
        num(done ? summary.fills : events["fill.report"]) +
        '</b><span>净值点</span><b>' + curve.length + "</b></div>");
      if (done && summary.trading_days) {
        parts.push('<div class="rs-row"><span>交易日</span><b>' + num(summary.trading_days) +
          '</b><span>帧/日</span><b>' + num(summary.frames_per_day) +
          '</b><span>digest</span><b>' + esc(String(summary.digest || "").slice(0, 10)) + "…</b></div>");
      }
    } else {
      parts.push('<div class="rs-row"><span>回测</span><b>点击「运行回测」生成完整指标</b></div>');
    }
    const box = document.getElementById("run-summary");
    if (box) box.innerHTML = parts.join("");

    // 任务状态：回测与测试套件结果直接来自遥测 jobs
    const jobsParts = [];
    if (job.status) {
      jobsParts.push('<div class="job ' + esc(String(job.status)) + '"><span>回测</span><b>' +
        esc(String(job.status)) + "</b>" +
        (job.summary && job.summary.digest ? '<em title="digest">' + esc(String(job.summary.digest).slice(0, 10)) + "…</em>" : "") +
        (job.error ? '<em class="neg">' + esc(String(job.error).slice(0, 80)) + "</em>" : "") + "</div>");
    }
    const tests = (t.jobs && t.jobs.tests) || {};
    if (tests.status) {
      jobsParts.push('<div class="job ' + esc(String(tests.status)) + '"><span>测试</span><b>' +
        esc(String(tests.status)) + "</b>" +
        (tests.summary ? "<em>" + esc(String(tests.summary).slice(0, 90)) + "</em>" : "") + "</div>");
    }
    if (!jobsParts.length) jobsParts.push('<div class="job idle"><span>任务</span><b>空闲</b></div>');
    const jobBox = document.getElementById("jobs");
    if (jobBox && !OPS.transient) jobBox.innerHTML = jobsParts.join("");
    OPS.jobsHTML = jobsParts.join("");

    // 图选择器跟随当前图（用户正在操作时不覆盖）
    const select = document.getElementById("dsl-select");
    if (select && t.dsl_name && OPS.shownDsl !== t.dsl_name && document.activeElement !== select) {
      OPS.shownDsl = String(t.dsl_name);
      if (Array.prototype.some.call(select.options, function (o) { return o.value === t.dsl_name; })) {
        select.value = t.dsl_name;
      }
    }
    OPS.metrics = m;
    OPS.curve = curve;
    OPS.dataSource = ds;
  }

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  /* ---------- 引擎节拍动画 ---------- */

  function drawEngine(now) {
    const fitInfo = fit(canvasOf("engine-canvas"));
    if (!fitInfo) return;
    const ctx = fitInfo.ctx;
    const w = fitInfo.w;
    const h = fitInfo.h;
    ctx.clearRect(0, 0, w, h);
    const frames = OPS.frames;
    const last = frames.length ? frames[frames.length - 1] : {};
    const bp = num(last.backpressure);
    if (bp > 0) {
      ctx.strokeStyle = "rgba(255,90,90," + clamp(0.25 + bp / 40, 0.3, 0.9) + ")";
      ctx.lineWidth = 2;
      ctx.strokeRect(1, 1, w - 2, h - 2);
    }

    // 帧条带：下层入事件、上层投递，随每次迭代右移
    const n = Math.min(frames.length, 42);
    const left = 26;
    const chartW = w - 76;
    const bw = Math.max(2, chartW / Math.max(n, 1) - 1);
    const base = 58;
    for (let i = 0; i < n; i += 1) {
      const f = frames[frames.length - n + i];
      const x = left + i * (chartW / Math.max(n, 1));
      const hv = clamp(6 + num(f.events_in) * 1.6, 4, 26);
      const hd = clamp(6 + num(f.deliveries) * 2.2, 4, 34);
      ctx.fillStyle = "rgba(88,126,170,0.30)";
      ctx.fillRect(x, base - hv, bw, hv);
      const hue = 196 - clamp(num(f.deliveries), 0, 12) * 6;
      ctx.fillStyle = "hsla(" + Math.max(150, hue) + ",70%,58%,0.85)";
      ctx.fillRect(x, base - hd, bw, hd);
    }

    // 扫描线：持续运动表达"引擎在走"
    const sweep = ((now / 1600) % 1) * chartW;
    const gradient = ctx.createLinearGradient(left + sweep - 10, 0, left + sweep + 10, 0);
    gradient.addColorStop(0, "rgba(120,200,255,0)");
    gradient.addColorStop(0.5, "rgba(120,200,255,0.55)");
    gradient.addColorStop(1, "rgba(120,200,255,0)");
    ctx.fillStyle = gradient;
    ctx.fillRect(left + sweep - 10, 6, 20, base - 6);

    // 快照字节：右侧扩张环
    const snap = num(last.snapshot_bytes);
    const radius = clamp(6 + Math.log10(snap + 1) * 2.5, 5, 16);
    ctx.beginPath();
    ctx.arc(w - 24, 26, radius + Math.sin(now / 260) * 1.2, 0, Math.PI * 2);
    ctx.strokeStyle = "rgba(255,196,92,0.75)";
    ctx.lineWidth = 1.2;
    ctx.stroke();
    ctx.fillStyle = "rgba(255,196,92,0.22)";
    ctx.fill();
    ctx.font = "9px Consolas, monospace";
    ctx.fillStyle = "rgba(214,190,150,0.9)";
    ctx.fillText(fmtBytes(snap), w - 58, 50);

    // 投递传送带：粒子 = 本帧投递事件
    const beltY = 74;
    ctx.strokeStyle = "rgba(90,130,170,0.35)";
    ctx.beginPath();
    ctx.moveTo(10, beltY);
    ctx.lineTo(w - 10, beltY);
    ctx.stroke();
    OPS.engineDots.forEach(function (dot) {
      dot.x += dot.v * 0.9;
      if (dot.x > w - 12) dot.x = 10;
      ctx.beginPath();
      ctx.arc(dot.x, beltY + dot.y - 10, 1.6, 0, Math.PI * 2);
      ctx.fillStyle = "hsla(" + dot.hue + ",85%,66%,0.85)";
      ctx.fill();
    });
    ctx.font = "9px Consolas, monospace";
    ctx.fillStyle = "rgba(140,165,190,0.85)";
    ctx.fillText("投递", 8, beltY - 8);

    ctx.font = "10px Consolas, monospace";
    ctx.fillStyle = "rgba(198,216,236,0.92)";
    ctx.fillText("入 " + num(last.events_in) + " · 投 " + num(last.deliveries) +
      " · fn " + fmtNum(last.fn_ms, 3) + "ms · 背压 " + bp +
      " · 定时 " + num(last.timer_fired), 10, h - 7);
  }

  /* ---------- 事件链路动画 ---------- */

  function lanes() {
    const w = OPS.telemetry && OPS.telemetry.watermarks ? OPS.telemetry.watermarks : [];
    const list = w.slice().sort(function (a, b) { return num(b.pushed) - num(a.pushed); });
    const names = list.slice(0, 7).map(function (row) { return String(row.stream); });
    OPS.laneNames = names;
    OPS.laneStats = new Map(list.map(function (row) { return [String(row.stream), row]; }));
    return names;
  }

  function drawFlow(now) {
    const fitInfo = fit(canvasOf("flow-canvas"));
    if (!fitInfo) return;
    const ctx = fitInfo.ctx;
    const w = fitInfo.w;
    const h = fitInfo.h;
    ctx.clearRect(0, 0, w, h);
    const track = resolveTrackEvent();
    const bandH = track ? 36 : 0;
    const all = lanes();
    const maxLanes = Math.max(2, Math.floor((h - bandH - 12) / 11));
    const names = all.slice(0, maxLanes);
    OPS.laneNames = names;
    const laneH = 11;
    names.forEach(function (name, index) {
      const y = 11 + index * laneH;
      const hue = hueOf(name);
      const mark = OPS.laneStats.get(name) || {};
      ctx.strokeStyle = "hsla(" + hue + ",55%,52%,0.30)";
      ctx.beginPath();
      ctx.moveTo(64, y);
      ctx.lineTo(w - 28, y);
      ctx.stroke();
      ctx.font = "8px Consolas, monospace";
      ctx.fillStyle = "hsla(" + hue + ",60%,72%,0.95)";
      const label = name.length > 13 ? name.slice(0, 12) + "…" : name;
      ctx.fillText(label, 2, y + 2);
      ctx.fillStyle = "rgba(125,150,175,0.8)";
      ctx.fillText(num(mark.depth) + "/" + num(mark.capacity), w - 25, y + 2);
    });
    // 粒子沿各自车道流动；消亡在右端
    OPS.flowDots = OPS.flowDots.filter(function (dot) {
      const name = names[dot.lane];
      if (!name) return false;
      dot.x += dot.v;
      if (dot.x > w - 26) return false;
      const y = 11 + dot.lane * laneH;
      if (y > h - bandH - 4) return false;
      ctx.beginPath();
      ctx.arc(dot.x, y, 1.7, 0, Math.PI * 2);
      ctx.fillStyle = "hsla(" + dot.hue + ",85%,66," + clamp(dot.life, 0.2, 1) + ")";
      ctx.fill();
      return true;
    });

    if (!track) {
      ctx.font = "9px Consolas, monospace";
      ctx.fillStyle = "rgba(120,140,160,0.75)";
      ctx.fillText("点击左侧事件可追踪完整路径", 64, h - 4);
      return;
    }
    // 追踪带状区：流 → 消费体 → 完成，亮点沿路径前进
    const bodies = (track.bodies || []).slice();
    let chain = bodies;
    if (bodies.length > 6) {
      chain = bodies.slice(0, 4).concat(["…" + (bodies.length - 5) + " 跳…"]).concat(bodies.slice(-1));
    }
    const nodes = [{ label: track.stream || track.kind || "—", sub: "流" }].concat(
      chain.map(function (id) { return { label: String(id), sub: "体" }; })
    ).concat([{ label: "完成", sub: STATUS_TEXT[track.status] || track.status || "" }]);
    ctx.fillStyle = "rgba(8,14,22,0.92)";
    ctx.fillRect(0, h - bandH, w, bandH);
    ctx.strokeStyle = "rgba(255,202,98,0.35)";
    ctx.beginPath();
    ctx.moveTo(0, h - bandH);
    ctx.lineTo(w, h - bandH);
    ctx.stroke();
    const y0 = h - 9;
    const step = nodes.length > 1 ? (w - 24) / (nodes.length - 1) : 0;
    const active = Math.floor(((now / 900) % 1) * nodes.length);
    nodes.forEach(function (node, index) {
      const x = 12 + index * step;
      ctx.beginPath();
      ctx.arc(x, y0, index === active ? 3.2 : 1.9, 0, Math.PI * 2);
      ctx.fillStyle = index === active ? "rgba(255,222,140,0.98)" : "rgba(255,202,98,0.5)";
      ctx.fill();
      ctx.font = "8px Consolas, monospace";
      ctx.fillStyle = "rgba(255,218,160,0.9)";
      const text = node.label.length > 10 ? node.label.slice(0, 9) + "…" : node.label;
      ctx.fillText(text, Math.max(1, x - 8), y0 - 5);
    });
    const phase = ((now / 900) % 1) * (nodes.length - 1);
    const px = 12 + phase * step;
    ctx.beginPath();
    ctx.arc(px, y0, 2.4, 0, Math.PI * 2);
    ctx.fillStyle = "#ffe27a";
    ctx.fill();
    ctx.font = "9px Consolas, monospace";
    ctx.fillStyle = "rgba(255,226,150,0.95)";
    const title = "#" + track.seq + " " + (track.kind || "") + " · " +
      bodies.length + " 跳 · " + (STATUS_TEXT[track.status] || track.status || "");
    ctx.fillText(title, 6, h - bandH + 12);
  }

  function resolveTrackEvent() {
    const id = (typeof state !== "undefined" ? state.trackEventId : null) || null;
    if (!id) {
      OPS.trackEvent = null;
      OPS.trackEventId = null;
      return null;
    }
    if (OPS.trackEvent && OPS.trackEvent.id === id) return OPS.trackEvent;
    const t = OPS.telemetry;
    const found = t && Array.isArray(t.events)
      ? t.events.find(function (item) { return String(item.id) === String(id); })
      : null;
    OPS.trackEventId = id;
    OPS.trackEvent = found || null;
    return OPS.trackEvent;
  }

  /* ---------- 定时器堆动画：二叉堆结构 + 到期倒计时 + 续订闪光 ---------- */

  function drawTimers(now) {
    const fitInfo = fit(canvasOf("timer-canvas"));
    if (!fitInfo) return;
    const ctx = fitInfo.ctx;
    const w = fitInfo.w;
    const h = fitInfo.h;
    ctx.clearRect(0, 0, w, h);
    const t = OPS.telemetry;
    const timers = (t && t.timers) || { entries: [], heap_size: 0 };
    // 按到期时间排序后的数组本身即合法最小堆；树形布局 = 堆结构，底部条 = 到期顺序
    const entries = (timers.entries || []).slice().sort(function (a, b) {
      return num(a.next) - num(b.next) || num(a.seq) - num(b.seq);
    });
    if (!entries.length) {
      ctx.font = "10px Consolas, monospace";
      ctx.fillStyle = "rgba(120,140,160,0.8)";
      ctx.fillText("暂无注册项", 8, 18);
      return;
    }
    const nowValue = projectedNow();
    const shown = Math.min(entries.length, 15);
    const levels = Math.floor(Math.log2(shown)) + 1;
    const levelH = clamp((h - 34) / Math.max(levels, 1), 11, 17);
    const radius = clamp(w / 46, 3.2, 5.6);

    function nodePos(index) {
      const level = Math.floor(Math.log2(index + 1));
      const slots = Math.pow(2, level);
      const pos = index - (slots - 1);
      return {
        x: (pos + 0.5) * w / slots,
        y: 10 + level * levelH,
      };
    }

    // 父子连线
    ctx.strokeStyle = "rgba(110,145,180,0.35)";
    ctx.lineWidth = 1;
    for (let i = 1; i < shown; i += 1) {
      const child = nodePos(i);
      const parent = nodePos(Math.floor((i - 1) / 2));
      ctx.beginPath();
      ctx.moveTo(parent.x, parent.y);
      ctx.lineTo(child.x, child.y);
      ctx.stroke();
    }
    for (let i = 0; i < shown; i += 1) {
      const entry = entries[i];
      const p = nodePos(i);
      const interval = Math.max(0.001, num(entry.interval));
      const remain = clamp(num(entry.next) - nowValue, 0, interval);
      const frac = clamp(remain / interval, 0, 1);
      if (i === 0) {
        const glow = 0.35 + Math.sin(now / 260) * 0.15;
        ctx.beginPath();
        ctx.arc(p.x, p.y, radius + 3, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(255,206,110," + glow + ")";
        ctx.fill();
      }
      ctx.beginPath();
      ctx.arc(p.x, p.y, radius, 0, Math.PI * 2);
      ctx.fillStyle = i === 0 ? "rgba(255,206,110,0.92)" : "rgba(110,165,215,0.78)";
      ctx.fill();
      // 倒计时弧：从 12 点方向顺时针收缩
      ctx.beginPath();
      ctx.arc(p.x, p.y, radius + 1.6, -Math.PI / 2, -Math.PI / 2 + frac * Math.PI * 2);
      ctx.strokeStyle = i === 0 ? "rgba(255,238,180,0.95)" : "rgba(150,205,245,0.7)";
      ctx.lineWidth = 1.4;
      ctx.stroke();
      // 续订/发布动作闪光
      const renew = OPS.renewAt.get(String(entry.body)) || -9999;
      if (now - renew < 1500) {
        ctx.beginPath();
        ctx.arc(p.x, p.y, radius + 4, 0, Math.PI * 2);
        ctx.strokeStyle = "rgba(255,255,255," + (1 - (now - renew) / 1500) + ")";
        ctx.lineWidth = 1.2;
        ctx.stroke();
      }
      if (i === 0) {
        const label = String(entry.body).split(".").pop() || "";
        ctx.font = "8px Consolas, monospace";
        ctx.fillStyle = "rgba(255,226,150,0.95)";
        ctx.fillText(label.slice(0, 8) + " " + remain.toFixed(1) + "s",
          clamp(p.x + radius + 3, 2, w - 68), p.y + 3);
      }
    }

    // 到期顺序条：从左到右即下一次堆顶弹出顺序
    const stripY = 14 + (levels - 1) * levelH + 12;
    if (stripY < h - 6) {
      const slots = Math.min(entries.length, Math.max(4, Math.floor(w / 34)));
      const gap = 2;
      const cellW = (w - 12 - gap * (slots - 1)) / slots;
      entries.slice(0, slots).forEach(function (entry, index) {
        const interval = Math.max(0.001, num(entry.interval));
        const remain = clamp(num(entry.next) - nowValue, 0, interval);
        const frac = clamp(remain / interval, 0, 1);
        const x = 6 + index * (cellW + gap);
        ctx.fillStyle = "rgba(28,40,56,0.85)";
        ctx.fillRect(x, stripY, cellW, 10);
        ctx.fillStyle = index === 0 ? "rgba(255,206,110,0.7)" : "rgba(110,165,215,0.45)";
        ctx.fillRect(x, stripY + 10 * (1 - frac), cellW, 10 * frac);
        if (cellW > 28) {
          ctx.font = "7px Consolas, monospace";
          ctx.fillStyle = "rgba(190,210,230,0.85)";
          ctx.fillText(remain.toFixed(1), x + 1, stripY + 8);
        }
      });
      // 到期方向箭头
      ctx.strokeStyle = "rgba(255,206,110,0.55)";
      ctx.beginPath();
      ctx.moveTo(6, stripY + 14);
      ctx.lineTo(6 + cellW - 2, stripY + 14);
      ctx.stroke();
    }
    if (entries.length > shown) {
      ctx.font = "8px Consolas, monospace";
      ctx.fillStyle = "rgba(150,170,190,0.85)";
      ctx.fillText("+" + (entries.length - shown) + " 堆内项", w - 46, h - 3);
    }
  }

  /* ---------- 全局统计动画 ---------- */

  function drawGlobal(now) {
    const fitInfo = fit(canvasOf("global-canvas"));
    if (!fitInfo) return;
    const ctx = fitInfo.ctx;
    const w = fitInfo.w;
    const h = fitInfo.h;
    ctx.clearRect(0, 0, w, h);
    const labelW = 46;
    const right = w - 6;
    ctx.font = "8px Consolas, monospace";

    function label(text, y) {
      ctx.fillStyle = "rgba(140,165,190,0.85)";
      ctx.fillText(text, 2, y);
    }

    // 1) 吞吐
    const tput = OPS.tput.slice(-30);
    const maxT = Math.max(1, Math.max.apply(null, tput.concat([1])));
    label("吞吐", 14);
    tput.forEach(function (value, index) {
      const bw = (right - labelW) / Math.max(tput.length, 1);
      const bh = clamp(value / maxT * 9, 1, 9);
      ctx.fillStyle = "hsla(190,75%,58%,0.8)";
      ctx.fillRect(labelW + index * bw, 15 - bh, Math.max(1, bw - 1), bh);
    });
    ctx.fillStyle = "rgba(200,225,245,0.9)";
    ctx.fillText(num(tput[tput.length - 1]) + "/帧", right - 34, 14);

    // 2) 背压
    label("背压", 30);
    const bp = OPS.bp.slice(-30);
    const bpNow = bp.length ? bp[bp.length - 1] : 0;
    bp.forEach(function (value, index) {
      const bw = (right - labelW) / Math.max(bp.length, 1);
      const height = clamp(value * 1.2, 0.5, 8);
      ctx.fillStyle = value > 0 ? "rgba(255,120,110,0.85)" : "rgba(90,120,150,0.5)";
      ctx.fillRect(labelW + index * bw, 31 - height, Math.max(1, bw - 1), height);
    });
    ctx.fillStyle = bpNow > 0 ? "rgba(255,140,130,0.95)" : "rgba(150,175,200,0.85)";
    ctx.fillText(String(bpNow), right - 18, 30);

    // 3) 延迟分位（每帧 fn 耗时）
    label("延迟", 46);
    const lat = OPS.lat.slice(-30);
    const maxL = Math.max(0.01, Math.max.apply(null, lat.concat([0.01])));
    const p50 = percentile(lat, 50);
    const p95 = percentile(lat, 95);
    lat.forEach(function (value, index) {
      const bw = (right - labelW) / Math.max(lat.length, 1);
      const height = clamp(value / maxL * 9, 1, 9);
      ctx.fillStyle = "hsla(38,80%,60%,0.8)";
      ctx.fillRect(labelW + index * bw, 47 - height, Math.max(1, bw - 1), height);
    });
    const p95y = 47 - clamp(p95 / maxL * 9, 1, 9);
    ctx.strokeStyle = "rgba(255,120,120,0.7)";
    ctx.beginPath();
    ctx.moveTo(labelW, p95y);
    ctx.lineTo(right, p95y);
    ctx.stroke();
    ctx.fillStyle = "rgba(210,225,240,0.9)";
    ctx.fillText("p50 " + fmtNum(p50, 3) + " · p95 " + fmtNum(p95, 3), right - 96, 46);

    // 4) 池成员（五阶段计数）
    label("池", 62);
    const pools = (OPS.telemetry && OPS.telemetry.pools) || {};
    const phases = ["Candidate", "Admitted", "Resident", "Leaving", "Terminated"];
    const counts = {};
    phases.forEach(function (phase) { counts[phase] = 0; });
    Object.keys(pools).forEach(function (key) {
      const stage = pools[key].stage_counts || {};
      phases.forEach(function (phase) { counts[phase] += num(stage[phase]); });
    });
    const maxC = Math.max(1, Math.max.apply(null, phases.map(function (p) { return counts[p]; })));
    const cellW = (right - labelW - 4 * 3) / 5;
    phases.forEach(function (phase, index) {
      const x = labelW + index * (cellW + 3);
      const height = clamp(counts[phase] / maxC * 9, 1, 9);
      ctx.fillStyle = ["rgba(120,150,180,0.55)", "rgba(110,190,230,0.7)", "rgba(130,220,160,0.85)",
        "rgba(240,190,100,0.75)", "rgba(180,110,120,0.6)"][index];
      ctx.fillRect(x, 63 - height, cellW, height);
      ctx.fillStyle = "rgba(190,210,230,0.85)";
      ctx.fillText(String(counts[phase]), x, 62);
    });

    // 5) 注意力变化
    label("注意力", 78);
    const att = (OPS.series.attention || []).slice(-30);
    const maxA = Math.max(1, Math.max.apply(null, att.concat([1])));
    att.forEach(function (value, index) {
      const step = (right - labelW) / Math.max(att.length, 1);
      const x = labelW + index * step;
      const y = 79 - clamp(value / maxA * 8, 1, 8);
      ctx.fillStyle = "hsla(275,70%,68%,0.85)";
      ctx.fillRect(x, y, Math.max(1, step - 1), 1.6);
    });
    ctx.fillStyle = "rgba(215,195,240,0.9)";
    ctx.fillText(String(att.length ? att[att.length - 1] : 0), right - 16, 78);

    // 6) 底部滚动时间轴脉冲
    const sweep = ((now / 2400) % 1) * (right - labelW);
    ctx.fillStyle = "rgba(120,200,255,0.10)";
    ctx.fillRect(labelW + sweep, 4, 10, h - 10);
  }

  /* ---------- S22 监控曲线：queue_level/timer_heap/recursion_depth 三曲线 ---------- */

  function drawMonitor(now) {
    const fitInfo = fit(canvasOf("monitor-canvas"));
    if (!fitInfo) return;
    const ctx = fitInfo.ctx;
    const w = fitInfo.w;
    const h = fitInfo.h;
    ctx.clearRect(0, 0, w, h);
    const labelW = 34;
    const right = w - 6;
    ctx.font = "8px Consolas, monospace";
    const rows = [
      { key: "monQueue", label: "队列", fill: "hsla(190,75%,58%,0.8)", text: "rgba(200,225,245,0.9)" },
      { key: "monHeap", label: "堆", fill: "hsla(120,50%,55%,0.8)", text: "rgba(190,230,200,0.9)" },
      { key: "monRecur", label: "递归", fill: "hsla(275,70%,68%,0.85)", text: "rgba(215,195,240,0.9)" },
    ];
    rows.forEach(function (row, index) {
      const base = 15 + index * 17;
      ctx.fillStyle = "rgba(140,165,190,0.85)";
      ctx.fillText(row.label, 2, base - 2);
      const data = (OPS.series[row.key] || []).slice(-30);
      const maxV = Math.max(1, Math.max.apply(null, data.concat([1])));
      data.forEach(function (value, bar) {
        const bw = (right - labelW) / Math.max(data.length, 1);
        const bh = clamp(value / maxV * 11, 0.8, 11);
        ctx.fillStyle = row.fill;
        ctx.fillRect(labelW + bar * bw, base + 1 - bh, Math.max(1, bw - 1), bh);
      });
      ctx.fillStyle = row.text;
      ctx.fillText(String(data.length ? data[data.length - 1] : 0), right - 14, base - 2);
    });
    // 底部滚动时间轴脉冲（与全局统计同一节拍语言）
    const sweep = ((now / 2600) % 1) * (right - labelW);
    ctx.fillStyle = "rgba(120,200,255,0.10)";
    ctx.fillRect(labelW + sweep, 4, 8, h - 10);
  }

  /* ---------- 净值曲线 ---------- */

  function drawEquity(now) {
    const fitInfo = fit(canvasOf("equity-canvas"));
    if (!fitInfo) return;
    const ctx = fitInfo.ctx;
    const w = fitInfo.w;
    const h = fitInfo.h;
    ctx.clearRect(0, 0, w, h);
    const job = (OPS.telemetry && OPS.telemetry.jobs && OPS.telemetry.jobs.backtest) || {};
    const metrics = (OPS.telemetry && OPS.telemetry.backtest && OPS.telemetry.backtest.metrics) || {};
    let curve = (job.summary && Array.isArray(job.summary.equity_curve) && job.summary.equity_curve.length)
      ? job.summary.equity_curve
      : (Array.isArray(metrics.equity_curve) ? metrics.equity_curve : []);
    if (!curve.length) {
      ctx.font = "9px Consolas, monospace";
      ctx.fillStyle = "rgba(130,150,170,0.8)";
      ctx.fillText("等待行情/回测…", 6, h / 2);
      return;
    }
    // 降采样到 ≤ 220 点，保留末端脉冲
    const stride = Math.max(1, Math.ceil(curve.length / 220));
    const points = [];
    for (let i = 0; i < curve.length; i += stride) points.push(num(curve[i]));
    if (points.length < 2) points.push(points[0]);
    const min = Math.min.apply(null, points);
    const max = Math.max.apply(null, points);
    const span = Math.max(1e-9, max - min);
    const pad = 4;
    const toX = function (i) { return pad + i * (w - pad * 2) / Math.max(points.length - 1, 1); };
    const toY = function (v) { return h - pad - (v - min) / span * (h - pad * 2 - 8); };

    // 基准 = 首值
    const baseY = toY(points[0]);
    ctx.strokeStyle = "rgba(120,150,180,0.35)";
    ctx.setLineDash([3, 3]);
    ctx.beginPath();
    ctx.moveTo(pad, baseY);
    ctx.lineTo(w - pad, baseY);
    ctx.stroke();
    ctx.setLineDash([]);

    // 回撤阴影：峰值线以下
    ctx.fillStyle = "rgba(255,110,110,0.10)";
    let peak = points[0];
    for (let i = 0; i < points.length; i += 1) {
      peak = Math.max(peak, points[i]);
      if (points[i] < peak) {
        ctx.fillRect(toX(i), toY(points[i]), Math.max(1, (w - pad * 2) / points.length), toY(peak) - toY(points[i]));
      }
    }
    // 净值线
    ctx.beginPath();
    points.forEach(function (value, index) {
      const x = toX(index);
      const y = toY(value);
      if (index === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = "rgba(120,215,180,0.9)";
    ctx.lineWidth = 1.2;
    ctx.stroke();
    // 末端脉冲
    const lastX = toX(points.length - 1);
    const lastY = toY(points[points.length - 1]);
    const pulse = 2 + Math.sin(now / 300) * 1.2;
    ctx.beginPath();
    ctx.arc(lastX, lastY, pulse + 1.5, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(140,235,190,0.25)";
    ctx.fill();
    ctx.beginPath();
    ctx.arc(lastX, lastY, 1.6, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(170,255,210,0.95)";
    ctx.fill();
    ctx.font = "8px Consolas, monospace";
    ctx.fillStyle = "rgba(170,200,215,0.9)";
    ctx.fillText("净值 " + fmtNum(points[points.length - 1], 2) + " · 点 " + curve.length, pad, 10);
  }

  /* ---------- 卡片三分布动画 ---------- */

  function syncCardCanvases() {
    const list = document.querySelectorAll("#columns canvas.cv-c");
    if (list.length === OPS.cardCanvas.length) {
      let same = true;
      for (let i = 0; i < list.length; i += 1) {
        if (list[i] !== OPS.cardCanvas[i]) { same = false; break; }
      }
      if (same) return;
    }
    OPS.cardCanvas = Array.prototype.slice.call(list);
  }

  // 统一「分布动画」组件：三类数据走同一个绘制入口，只切换取数与视觉策略
  function drawCardViz(now) {
    if (!OPS.cardCanvas.length) return;
    OPS.cardCanvas.forEach(function (cv) {
      const cardId = cv.dataset.card || "";
      const kind = cv.dataset.viz || "io";
      const h = histFor(cardId);
      const fitInfo = fit(cv);
      if (!fitInfo) return;
      const ctx = fitInfo.ctx;
      const w = fitInfo.w;
      const ht = fitInfo.h;
      ctx.clearRect(0, 0, w, ht);
      const spec = CARD_VIZ.find(function (item) { return item.key === kind; }) || CARD_VIZ[0];
      spec.draw(cv, ctx, w, ht, h, cardId, now);
    });
  }

  function drawIODistribution(cv, ctx, w, ht, h, cardId) {
    const recvHue = hueOf(topStream(h.recvStreams) || "market.bar.clean");
    const sendHue = hueOf(topStream(h.sendStreams) || "order.intent");
    const mid = Math.round(ht / 2);
    const maxV = Math.max(1, Math.max.apply(null, h.recv.concat(h.send)));
    const bw = Math.max(1, (w - 2) / BINS - 0.6);
    const ease = OPS.frozenDraw ? 1 : 0.18;
    for (let i = 0; i < BINS; i += 1) {
      h.dispRecv[i] += (h.recv[i] - h.dispRecv[i]) * ease;
      h.dispSend[i] += (h.send[i] - h.dispSend[i]) * ease;
      const x = 1 + i * ((w - 2) / BINS);
      const rv = clamp(h.dispRecv[i] / maxV * (mid - 1), 0, mid - 1);
      const sv = clamp(h.dispSend[i] / maxV * (mid - 1), 0, mid - 1);
      ctx.fillStyle = "hsla(" + recvHue + ",70%,58%,0.75)";
      ctx.fillRect(x, mid + 0.5, bw, rv);
      ctx.fillStyle = "hsla(" + sendHue + ",75%,62%,0.75)";
      ctx.fillRect(x, mid - 0.5 - sv, bw, sv);
    }
    ctx.strokeStyle = "rgba(100,130,160,0.35)";
    ctx.beginPath();
    ctx.moveTo(0, mid);
    ctx.lineTo(w, mid);
    ctx.stroke();
    cv.title = cardId + " 收 " + h.recvTotal + "（" +
      (topStream(h.recvStreams) || "—") + "）· 发 " + h.sendTotal + "（" +
      (topStream(h.sendStreams) || "—") + "）";
  }

  function drawFreqDistribution(cv, ctx, w, ht, h, cardId, now) {
    // 频率 = 时间分箱上的滚动直方图（按主导流/类型着色），不是静态数字
    const series = h.recv;
    const maxV = Math.max(1, Math.max.apply(null, series.concat([1])));
    const bw = Math.max(1, (w - 2) / BINS - 0.5);
    const topKind = topStream(h.kinds) || "—";
    const hue = hueOf(String(topKind).split(".").pop() || "");
    for (let i = 0; i < BINS; i += 1) {
      const value = series[i];
      h.dispFreq[i] += (value - h.dispFreq[i]) * (OPS.frozenDraw ? 1 : 0.2);
      const height = clamp(h.dispFreq[i] / maxV * (ht - 2), 0.4, ht - 2);
      const alpha = 0.35 + 0.55 * (i / Math.max(1, BINS - 1));
      ctx.fillStyle = "hsla(" + hue + ",78%,62%," + alpha.toFixed(2) + ")";
      ctx.fillRect(1 + i * ((w - 2) / BINS), ht - 1 - height, bw, height);
    }
    // 滚动扫描脉冲：最新分箱处的亮线
    const scanX = 1 + (BINS - 1) * ((w - 2) / BINS);
    ctx.fillStyle = "hsla(" + hue + ",95%,78%,0.9)";
    ctx.fillRect(scanX, 1, Math.max(1, bw), ht - 2);
    const kinds = Array.from(h.kinds.entries()).sort(function (a, b) { return b[1] - a[1]; }).slice(0, 3);
    cv.title = cardId + " 频率滚动直方图 · 主导 " + topKind + " · " +
      kinds.map(function (entry) { return String(entry[0]) + " " + entry[1]; }).join(" · ");
  }

  // 计算时长：直方图 + 热力色 + p95 分位线（不是折线日志）
  function drawLatencyDistribution(cv, ctx, w, ht, h, cardId) {
    const ms = h.ms.slice(-SEQ);
    if (!ms.length) {
      ctx.strokeStyle = "rgba(100,130,160,0.30)";
      ctx.beginPath();
      ctx.moveTo(2, ht - 2);
      ctx.lineTo(w - 2, ht - 2);
      ctx.stroke();
      cv.title = cardId + " 暂无调用耗时";
      return;
    }
    const maxV = Math.max(0.001, Math.max.apply(null, ms));
    const p50 = percentile(ms, 50);
    const p95 = percentile(ms, 95);
    const bins = 14;
    const counts = zeros(bins);
    ms.forEach(function (value) {
      const slot = clamp(Math.floor(value / maxV * bins), 0, bins - 1);
      counts[slot] += 1;
    });
    const maxC = Math.max(1, Math.max.apply(null, counts));
    const bw = Math.max(1, (w - 2) / bins - 0.5);
    for (let i = 0; i < bins; i += 1) {
      const height = clamp(counts[i] / maxC * (ht - 3), 0.4, ht - 3);
      // 热力：短耗时偏青，长耗时偏橙红
      const hue = 178 - (i / bins) * 150;
      ctx.fillStyle = "hsla(" + hue + ",75%,60%,0.82)";
      ctx.fillRect(1 + i * ((w - 2) / bins), ht - 1 - height, bw, height);
    }
    const p95x = 1 + clamp(p95 / maxV, 0, 1) * (w - 2);
    ctx.strokeStyle = "rgba(255,120,120,0.85)";
    ctx.setLineDash([2, 2]);
    ctx.beginPath();
    ctx.moveTo(p95x, 1);
    ctx.lineTo(p95x, ht - 1);
    ctx.stroke();
    ctx.setLineDash([]);
    const p50x = 1 + clamp(p50 / maxV, 0, 1) * (w - 2);
    ctx.strokeStyle = "rgba(140,230,200,0.55)";
    ctx.beginPath();
    ctx.moveTo(p50x, 1);
    ctx.lineTo(p50x, ht - 1);
    ctx.stroke();
    cv.title = cardId + " 耗时直方图 p50 " + fmtNum(p50, 3) + "ms · p95 " +
      fmtNum(p95, 3) + "ms · 最大 " + fmtNum(maxV, 3) + "ms · 样本 " + ms.length;
  }

  /* ---------- 折叠面板微型动效（summary 内 sparkline） ---------- */

  function syncMiniCanvases() {
    const list = document.querySelectorAll("canvas.mini-spark");
    if (list.length === OPS.miniCanvas.length && OPS.miniCanvas.every(function (cv, i) { return list[i] === cv; })) return;
    OPS.miniCanvas = Array.prototype.slice.call(list);
  }

  function drawMiniSparks(now) {
    if (!OPS.miniCanvas.length) return;
    const map = {
      events: ["events", "hsla(196,80%,62%,0.9)"],
      frames: ["frames", "hsla(150,70%,58%,0.9)"],
      timers: ["timers", "hsla(46,85%,62%,0.9)"],
      subs: ["subs", "hsla(206,70%,64%,0.9)"],
      attention: ["attention", "hsla(275,70%,68%,0.9)"],
      snap: ["snap", "hsla(36,75%,62%,0.9)"],
      refactor: ["refactor", "hsla(320,60%,66%,0.9)"],
      linter: ["linter", "hsla(0,70%,64%,0.9)"],
      health: ["health", "hsla(8,80%,62%,0.9)"],
    };
    OPS.miniCanvas.forEach(function (cv) {
      const entry = map[cv.dataset.mini] || ["events", "hsla(196,80%,62%,0.9)"];
      const series = (OPS.series[entry[0]] || []).slice(-24);
      const fitInfo = fit(cv);
      if (!fitInfo) return;
      const ctx = fitInfo.ctx;
      const w = fitInfo.w;
      const ht = fitInfo.h;
      ctx.clearRect(0, 0, w, ht);
      if (!series.length) return;
      const max = Math.max(1, Math.max.apply(null, series.concat([1])));
      ctx.beginPath();
      series.forEach(function (value, index) {
        const x = index * w / Math.max(series.length - 1, 1);
        const y = ht - 1 - clamp(value / max * (ht - 2), 0.5, ht - 2);
        if (index === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.strokeStyle = entry[1];
      ctx.lineWidth = 1;
      ctx.stroke();
      const lastY = ht - 1 - clamp(series[series.length - 1] / max * (ht - 2), 0.5, ht - 2);
      ctx.beginPath();
      ctx.arc(w - 1.5, lastY, 1.2 + Math.sin(now / 260) * 0.6, 0, Math.PI * 2);
      ctx.fillStyle = entry[1];
      ctx.fill();
    });
  }

  /* ---------- 唯一动画主循环 ---------- */

  function frame(now) {
    try {
      const hidden = document.hidden;
      // 连线布局也并入唯一循环（120ms 排空一次脏位），不再单独 requestAnimationFrame
      if (now - OPS.lastGraphDrain > 120 && typeof window.drainGraphDirty === "function") {
        OPS.lastGraphDrain = now;
        window.drainGraphDirty();
      }
      // 回放模式虽然引擎暂停，但动画必须继续运动（拖动/播放时逐帧喂给动画）
      const replaying = OPS.mode === "replay";
      const frozen = hidden || (typeof state !== "undefined" &&
        ((state.paused && !replaying) || !state.motion));
      if (!frozen) {
        syncCardCanvases();
        syncMiniCanvases();
        // 顶部五个动画单元全部由配置表驱动，frame 内不再逐个硬编码
        OPS_VIEWS.forEach(function (view) { view.draw(now); });
        if (now - OPS.lastCardDraw > 110) {
          OPS.lastCardDraw = now;
          drawCardViz(now);
        }
        if (now - OPS.lastMiniDraw > 160) {
          OPS.lastMiniDraw = now;
          drawMiniSparks(now);
        }
        // 图上的贝塞尔粒子也由这一个循环推进（app.js 不再自起 RAF）
        if (typeof window.drawParticles === "function") window.drawParticles(now);
        // 回放播放推进：可调倍速，走同一套渲染函数
        if (replaying && OPS.replayPlaying) {
          const rate = Math.max(1, Number((document.getElementById("opt-mult") || {}).value) || 1);
          if (now - OPS.replayLastTick > 180 / rate) {
            OPS.replayLastTick = now;
            const last = (OPS.replayFrozen && OPS.replayFrozen.frames || []).length - 1;
            if (OPS.replayIndex >= last) {
              OPS.replayPlaying = false;
              const btn = document.getElementById("btn-replay-play");
              if (btn) btn.textContent = "播放";
              OPS.applyReplayIndex(OPS.replayIndex);
            } else {
              OPS.applyReplayIndex(OPS.replayIndex + 1);
            }
          }
        }
      } else {
        // 暂停/设计/调试时也保留分布动画：卡片换模板后重绘一次静态状态，不留空白
        syncCardCanvases();
        syncMiniCanvases();
        if (now - OPS.lastCardDraw > 420) {
          OPS.lastCardDraw = now;
          OPS.frozenDraw = true;
          drawCardViz(now);
          OPS.frozenDraw = false;
          drawMiniSparks(now);
        }
      }
    } catch (err) {
      OPS.lastError = err && err.message ? err.message : String(err);
    }
    requestAnimationFrame(frame);
  }

  /* ---------- 按钮与任务 ---------- */

  function status(text, cls) {
    const box = document.getElementById("jobs");
    if (!box) return;
    const line = document.createElement("div");
    line.className = "job " + (cls || "info");
    line.innerHTML = "<span>操作</span><b>" + esc(text) + "</b>";
    box.insertBefore(line, box.firstChild);
    while (box.children.length > 4) box.removeChild(box.lastChild);
  }

  function fieldValue(id) {
    const el = document.getElementById(id);
    return el ? String(el.value || "").trim() : "";
  }

  function paramsFromForm() {
    const symbols = fieldValue("imp-symbols");
    return {
      fast: Number(fieldValue("opt-fast") || 5),
      slow: Number(fieldValue("opt-slow") || 20),
      start: fieldValue("opt-start") || undefined,
      end: fieldValue("opt-end") || undefined,
      tdx_dir: fieldValue("imp-tdx") || undefined,
      csv_path: fieldValue("imp-csv") || undefined,
      symbols: symbols
        ? symbols.split(",").map(function (s) { return s.trim(); }).filter(Boolean)
        : undefined,
    };
  }

  function refresh() {
    if (typeof pollGraph === "function") pollGraph().then(function () {
      if (typeof pollTelemetry === "function") pollTelemetry();
    });
  }

  function bindButtons() {
    const apply = document.getElementById("btn-apply-dsl");
    if (apply) apply.addEventListener("click", async function () {
      const name = fieldValue("dsl-select") || "real";
      const params = paramsFromForm();
      if (name === "csv" && !fieldValue("imp-csv")) {
        status("csv 模式需要先在「导入行情」中填写文件路径", "failed");
        return;
      }
      apply.disabled = true;
      try {
        const res = await postJSON("/api/dsl", { name: name, params: params });
        status("已切换 " + name + " · 体 " + (res.bodies || 0), "ok");
        refresh();
      } catch (err) {
        status("切换失败：" + err.message, "failed");
      } finally {
        apply.disabled = false;
      }
    });

    const importBtn = document.getElementById("btn-import");
    if (importBtn) importBtn.addEventListener("click", function () {
      document.getElementById("import-panel").classList.toggle("hidden");
      document.getElementById("design-panel").classList.add("hidden");
    });

    const loadBtn = document.getElementById("btn-design-load");
    if (loadBtn) loadBtn.addEventListener("click", loadDesign);

    const designApply = document.getElementById("btn-design-apply");
    if (designApply) designApply.addEventListener("click", async function () {
      const dsl = designDsl();
      if (!dsl) return;
      designApply.disabled = true;
      try {
        await applyDesign(dsl, "已应用");
      } finally {
        designApply.disabled = false;
      }
    });

    // 点击式编排：加统一体 / 加连线 / 删（事件委托，树重绘后无需重绑）
    const addBodyBtn = document.getElementById("btn-dz-body");
    if (addBodyBtn) addBodyBtn.addEventListener("click", addDzBody);
    const addLinkBtn = document.getElementById("btn-dz-link");
    if (addLinkBtn) addLinkBtn.addEventListener("click", addDzLink);
    const tree = document.getElementById("design-tree");
    if (tree) tree.addEventListener("click", function (event) {
      const btn = event.target.closest("[data-dz-del]");
      if (btn) delDzBody(btn.dataset.dzDel);
    });
    const srcSel = document.getElementById("dz-src");
    if (srcSel) srcSel.addEventListener("change", syncDzStreams);

    const doImport = document.getElementById("btn-do-import");
    if (doImport) doImport.addEventListener("click", async function () {
      const result = document.getElementById("import-result");
      const payload = {
        tdx_dir: fieldValue("imp-tdx"),
        csv_path: fieldValue("imp-csv"),
        start: fieldValue("imp-start") || undefined,
        end: fieldValue("imp-end") || undefined,
        symbols: fieldValue("imp-symbols")
          ? fieldValue("imp-symbols").split(",").map(function (s) { return s.trim(); }).filter(Boolean)
          : undefined,
      };
      result.textContent = "导入中…";
      try {
        const res = await postJSON("/api/data/import", payload);
        const probe = res.probe || {};
        result.textContent = "已导入 " + (probe.source || "") + " · " +
          (probe.start || "") + ".." + (probe.end || "") + " · " +
          (probe.bars || 0) + " Bar，已切换工作图";
        refresh();
      } catch (err) {
        result.textContent = "导入失败：" + err.message;
      }
    });

    const probeBtn = document.getElementById("btn-probe");
    if (probeBtn) probeBtn.addEventListener("click", async function () {
      const result = document.getElementById("import-result");
      result.textContent = "探测中…";
      try {
        const info = await getJSON("/api/data/probe");
        result.textContent = "通达信 " + (info.tdx_ok ? "可用" : "不可用") + " · " +
          (info.tdx_dir || "—") + " · pyarrow " + (info.parquet ? "可用" : "缺失") +
          (info.probe ? " · " + info.probe.start + ".." + info.probe.end + " " +
            info.probe.days + "日/" + info.probe.bars + "Bar" : "") +
          (info.error ? " · " + info.error : "");
      } catch (err) {
        result.textContent = "探测失败：" + err.message;
      }
    });

    const backtest = document.getElementById("btn-backtest");
    if (backtest) backtest.addEventListener("click", async function () {
      backtest.disabled = true;
      try {
        await postJSON("/api/backtest", paramsFromForm());
        status("回测已启动（真实行情，后台运行）", "running");
        watchJob("backtest", "/api/backtest");
      } catch (err) {
        status("回测启动失败：" + err.message, "failed");
      } finally {
        backtest.disabled = false;
      }
    });

    const tests = document.getElementById("btn-tests");
    if (tests) tests.addEventListener("click", async function () {
      tests.disabled = true;
      try {
        await postJSON("/api/tests", {});
        status("测试套件已启动（后台运行）", "running");
        watchJob("tests", "/api/tests");
      } catch (err) {
        status("测试启动失败：" + err.message, "failed");
      } finally {
        tests.disabled = false;
      }
    });

    // S22：落盘快照（POST /api/persist），落盘记录列表在 SnapshotViewer 中展示
    const persist = document.getElementById("btn-persist");
    if (persist) persist.addEventListener("click", async function () {
      persist.disabled = true;
      const original = persist.textContent;
      persist.textContent = "落盘中…";
      try {
        const res = await postJSON("/api/persist", {});
        if (res && res.error) throw new Error(res.error);
        status("快照已落盘 · " + (res.records || []).length + " 片 · " +
          fmtBytes(res.total_bytes) + " · " + fmtNum(res.total_ms, 1) + "ms", "ok");
      } catch (err) {
        status("落盘失败：" + err.message, "failed");
      } finally {
        persist.disabled = false;
        persist.textContent = original;
      }
    });

    // S23：双进程分区（POST /api/xproc start/stop），按钮态由遥测 processes 驱动（renderTopbar 同步）
    const xproc = document.getElementById("btn-xproc");
    if (xproc) xproc.addEventListener("click", async function () {
      const stop = xproc.classList.contains("on");
      xproc.disabled = true;
      try {
        const res = await postJSON("/api/xproc", { action: stop ? "stop" : "start" });
        if (res && res.error) throw new Error(res.error);
        status(stop
          ? "双进程已停止，回到单进程"
          : "双进程已启动（proc_a / proc_b 锁步，跨进程流 market.bar.clean / pool.command）", "ok");
      } catch (err) {
        status("双进程切换失败：" + err.message, "failed");
      } finally {
        xproc.disabled = false;
      }
    });

    // S23：故障注入抽屉（候选来自 /api/graph 卡列表，默认选中画布当前选中卡）
    const fault = document.getElementById("btn-fault");
    const faultPanel = document.getElementById("fault-panel");
    if (fault && faultPanel) fault.addEventListener("click", function () {
      const select = document.getElementById("fault-body");
      if (select) {
        const cards = ((OPS.graph && OPS.graph.cards) || []).filter(function (card) {
          return card && card.active;
        });
        const prev = select.value;
        select.innerHTML = cards.map(function (card) {
          return '<option value="' + esc(card.id) + '">' + esc(card.id) +
            " · " + esc(card.name) + "</option>";
        }).join("");
        const preferred = prev ||
          (typeof state !== "undefined" && state.selectedCard) ||
          (cards[0] && cards[0].id) || "factor.momentum";
        if (Array.prototype.some.call(select.options, function (opt) {
          return opt.value === preferred;
        })) select.value = preferred;
      }
      faultPanel.classList.toggle("hidden");
    });

    // S23：注入故障（POST /api/fault action=inject）；健康态在「失败隔离」面板
    const faultInject = document.getElementById("btn-fault-inject");
    if (faultInject) faultInject.addEventListener("click", async function () {
      const bodyId = fieldValue("fault-body");
      const type = fieldValue("fault-type") || "raise";
      if (!bodyId) {
        status("注入失败：未选择统一体", "failed");
        return;
      }
      faultInject.disabled = true;
      const original = faultInject.textContent;
      faultInject.textContent = "注入中…";
      try {
        const payload = { action: "inject", body_id: bodyId, type: type };
        if (type === "sleep") {
          payload.seconds = Number(fieldValue("fault-seconds")) || 0.05;
          payload.deadline_ms = Number(fieldValue("fault-deadline")) || 30;
        } else {
          payload.message = fieldValue("fault-message") || "模拟故障";
        }
        const res = await postJSON("/api/fault", payload);
        if (res && res.error) throw new Error(res.error);
        status("故障已注入：" + bodyId + "（" + (type === "sleep" ? "持续超时" : "异常抛出") +
          "），连续 3 次失败自动隔离", "ok");
      } catch (err) {
        status("注入失败：" + err.message, "failed");
      } finally {
        faultInject.disabled = false;
        faultInject.textContent = original;
      }
    });

    // S23：清除全部故障（POST /api/fault action=clear → 后端重新挂载统一体）
    const faultClear = document.getElementById("btn-fault-clear");
    if (faultClear) faultClear.addEventListener("click", async function () {
      faultClear.disabled = true;
      try {
        const res = await postJSON("/api/fault", { action: "clear" });
        if (res && res.error) throw new Error(res.error);
        status("已清除全部故障，统一体重新挂载", "ok");
      } catch (err) {
        status("清除失败：" + err.message, "failed");
      } finally {
        faultClear.disabled = false;
      }
    });

    // 模式按钮：只切一份状态，不切页面
    document.querySelectorAll("#mode-bar [data-mode]").forEach(function (btn) {
      btn.addEventListener("click", function () { OPS.setMode(btn.dataset.mode); });
    });

    // 回放时间轴：拖动即重放，走同一套渲染/面板/卡片
    const range = document.getElementById("replay-range");
    if (range) range.addEventListener("input", function () {
      OPS.replayPlaying = false;
      const playBtn = document.getElementById("btn-replay-play");
      if (playBtn) playBtn.textContent = "播放";
      OPS.applyReplayIndex(Number(range.value));
    });
    const playBtn = document.getElementById("btn-replay-play");
    if (playBtn) playBtn.addEventListener("click", OPS.toggleReplayPlay);
    const liveBtn = document.getElementById("btn-replay-live");
    if (liveBtn) liveBtn.addEventListener("click", function () { OPS.setMode("run"); });

    // 粒度切换：按日全览 ↔ 当前交易日的日内细帧（同一回放链路）
    const grainBtn = document.getElementById("btn-replay-grain");
    if (grainBtn) grainBtn.addEventListener("click", async function () {
      if (!OPS.replayFrozen) return;
      try {
        if (OPS.replayGrain === "day" && OPS.replayDays.length) {
          const target = OPS.replayDays[clamp(OPS.replayIndex, 0, OPS.replayDays.length - 1)];
          await OPS.loadReplayDay(target.index);
          status("回放 · 已切到 " + (target.date || ("第 " + target.index + " 日")) + " 日内细帧", "ok");
        } else {
          OPS.showReplayTimeline();
          status("回放 · 已切回按日全览（覆盖全程）", "ok");
        }
      } catch (err) {
        status("切换回放粒度失败：" + err.message, "failed");
      }
    });

    // 仿真倍速 / 回放播放倍速共用同一个控件
    const mult = document.getElementById("opt-mult");
    if (mult) mult.addEventListener("change", async function () {
      if (OPS.mode !== "simulate") return;
      const ms = Math.max(20, Math.round(150 / Math.max(1, Number(mult.value) || 1)));
      try {
        await postJSON("/api/control", { action: "resume", interval: ms / 1000 });
        status("仿真快进 ×" + mult.value + " · " + ms + "ms/帧", "ok");
      } catch (err) {
        status("快进失败：" + err.message, "failed");
      }
    });

    const deck = document.getElementById("btn-deck");
    if (deck) deck.addEventListener("click", function () {
      OPS.deckCollapsed = !OPS.deckCollapsed;
      document.body.classList.toggle("deck-off", OPS.deckCollapsed);
      deck.textContent = OPS.deckCollapsed ? "展开动画" : "收起动画";
    });

    document.querySelectorAll("[data-drawer]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        document.getElementById(btn.dataset.drawer).classList.add("hidden");
        if (btn.dataset.drawer === "design-panel" && OPS.mode === "design") OPS.setMode("run");
      });
    });
  }

  /* ---------- 模式状态机：一份状态，六种行为，视图完全复用 ---------- */

  const MODE_CLASSES = Object.keys(MODES).map(function (name) { return "mode-" + name; });

  function paintMode(name) {
    MODE_CLASSES.forEach(function (cls) { document.body.classList.remove(cls); });
    document.body.classList.add("mode-" + name);
    document.body.classList.toggle("present", name === "present");
    document.querySelectorAll("#mode-bar [data-mode]").forEach(function (btn) {
      btn.classList.toggle("on", btn.dataset.mode === name);
    });
  }

  async function setEnginePaused(value) {
    if (typeof state !== "undefined" && Boolean(state.paused) === Boolean(value)) return;
    try {
      await postJSON("/api/control", { action: value ? "pause" : "resume" });
    } catch (err) {
      status("暂停/继续失败：" + err.message, "failed");
    }
    if (typeof pollTelemetry === "function") pollTelemetry();
  }

  async function ensureSimulateSource() {
    const current = String((OPS.telemetry && OPS.telemetry.dsl_name) || fieldValue("dsl-select") || "");
    if (current === "real" || current === "csv") return;
    const select = document.getElementById("dsl-select");
    if (select) select.value = "real";
    try {
      const res = await postJSON("/api/dsl", { name: "real", params: paramsFromForm() });
      status("仿真已切到历史行情 · 体 " + (res.bodies || 0), "ok");
      refresh();
    } catch (err) {
      status("仿真切换失败：" + err.message, "failed");
    }
  }

  // public：模式只改「能编辑什么 / 显示什么 / 时间源是谁」
  OPS.setMode = async function setMode(name) {
    if (!MODES[name]) return;
    const prev = OPS.mode;
    OPS.mode = name;
    paintMode(name);

    const designPanel = document.getElementById("design-panel");
    const importPanel = document.getElementById("import-panel");
    const replayBar = document.getElementById("replay-bar");

    if (name !== "design" && designPanel) designPanel.classList.add("hidden");
    if (name === "design") {
      if (importPanel) importPanel.classList.add("hidden");
      if (designPanel) designPanel.classList.remove("hidden");
      loadDesign();
    }
    if (name === "debug") {
      document.querySelectorAll("#sidebar details.panel").forEach(function (panel) {
        panel.open = true;
      });
    }

    if (name === "simulate") {
      await ensureSimulateSource();
      if (prev === "replay") OPS.replayFrozen = null;
    }

    if (name === "replay") {
      if (replayBar) replayBar.classList.remove("hidden");
      await setEnginePaused(true);
      if (!OPS.replayFrozen || prev !== "replay") {
        const ok = await OPS.captureReplay();
        const label = document.getElementById("replay-label");
        if (!ok && label) label.textContent = "暂无帧 · 先运行再回放";
      }
      if (OPS.replayFrozen && OPS.replayIndex >= 0) {
        OPS.applyReplayIndex(OPS.replayIndex);
      }
    } else {
      if (replayBar) replayBar.classList.add("hidden");
      OPS.replayPlaying = false;
      const playBtn = document.getElementById("btn-replay-play");
      if (playBtn) playBtn.textContent = "播放";
      if (prev === "replay") {
        OPS.replayFrozen = null;
        const live = OPS.liveTelemetry ||
          (typeof state !== "undefined" ? state.telemetry : null);
        if (live) applyTelemetry(live);
      }
    }

    if (MODES[name].pause) {
      await setEnginePaused(true);
    } else {
      await setEnginePaused(false);
    }
  };

  function togglePresent() {
    OPS.setMode(document.body.classList.contains("present") ? "run" : "present");
  }

  async function loadDesign() {
    try {
      const data = await getJSON("/api/design");
      const el = document.getElementById("design-json");
      if (el) el.value = JSON.stringify(data.dsl, null, 2);
      renderDesign(data.dsl);
      const result = document.getElementById("design-result");
      if (result) result.textContent = "当前图：" + (data.name || "—");
    } catch (err) {
      const result = document.getElementById("design-result");
      if (result) result.textContent = "载入失败：" + err.message;
    }
  }

  // 设计视图：同一份 DSL 既供点选树、也供文本框；增删只改 DSL 再走同一编译入口
  function designDsl() {
    const el = document.getElementById("design-json");
    try {
      return JSON.parse(el ? el.value : "");
    } catch (err) {
      designMsg("JSON 解析失败：" + err.message);
      return null;
    }
  }

  function designMsg(text) {
    const result = document.getElementById("design-result");
    if (result) result.textContent = text;
  }

  function fillOptions(select, values, key) {
    if (!select) return;
    const prev = select.value;
    select.innerHTML = values.map(function (item) {
      const value = typeof item === "string" ? item : item[key];
      return '<option value="' + esc(value) + '">' + esc(value) + "</option>";
    }).join("");
    if (values.length && values.some(function (item) {
      return (typeof item === "string" ? item : item[key]) === prev;
    })) select.value = prev;
  }

  function renderDesign(dsl) {
    const box = document.getElementById("design-tree");
    if (!box) return;
    OPS.designDsl = dsl || null;
    const bodies = (dsl && dsl.bodies) || [];
    const streams = ((dsl && dsl.streams) || []).map(function (s) { return String(s.name); });
    box.innerHTML = bodies.length ? bodies.map(function (b) {
      const link = String(b.type || "") === "forwarder";
      const subs = (b.subscribe || []).join(",");
      const prods = (b.produce || []).join(",");
      return '<div class="dz-row' + (link ? " link" : "") + '"><b>' + esc(String(b.id)) +
        "</b><em>" + esc(String(b.type || "")) + "</em><span>" +
        esc(link ? subs + " → " + prods : "订阅 " + (subs || "—") + " · 产出 " + (prods || "—")) +
        '</span><button type="button" class="dz-del" data-dz-del="' + esc(String(b.id)) +
        '">删</button></div>';
    }).join("") : '<div class="dz-row"><span>暂无统一体</span></div>';
    fillOptions(document.getElementById("dz-in"), streams);
    const ids = bodies.map(function (b) { return String(b.id); });
    fillOptions(document.getElementById("dz-src"), ids);
    fillOptions(document.getElementById("dz-dst"), ids);
    syncDzStreams();
  }

  function syncDzStreams() {
    const dsl = OPS.designDsl || designDsl() || {};
    const src = fieldValue("dz-src");
    const body = ((dsl.bodies || []).find(function (b) { return String(b.id) === src; }) || {});
    fillOptions(document.getElementById("dz-stream"), (body.produce || []).map(String));
  }

  async function applyDesign(dsl, note) {
    try {
      const res = await postJSON("/api/design", { dsl: dsl });
      const el = document.getElementById("design-json");
      if (el) el.value = JSON.stringify(dsl, null, 2);
      OPS.designDsl = dsl;
      renderDesign(dsl);
      // 设计模式必须保持暂停：应用新图后引擎会默认恢复，这里立即收回
      if (OPS.mode === "design") await postJSON("/api/control", { action: "pause" });
      designMsg(note + " · 体 " + (res.bodies || 0));
      refresh();
      return true;
    } catch (err) {
      designMsg("编译/应用失败：" + err.message);
      return false;
    }
  }

  function streamSpec(dsl, name) {
    const found = ((dsl.streams || []).find(function (s) { return s.name === name; })) || {};
    return {
      name: "",
      schema: (found.schema || ["custom.event"]).slice(),
      key: found.key || "subject",
      order: "FIFO",
      buffer: "Bounded",
      semantics: "Snapshot",
      capacity: found.capacity || 64,
    };
  }

  async function addDzBody() {
    const dsl = designDsl();
    if (!dsl) return;
    const id = fieldValue("dz-id").trim();
    const inStream = fieldValue("dz-in");
    if (!id) return designMsg("统一体 id 必填");
    if ((dsl.bodies || []).some(function (b) { return String(b.id) === id; })) return designMsg("id 已存在: " + id);
    if (!inStream) return designMsg("先选择输入流");
    const outStream = "wire." + id;
    const spec = streamSpec(dsl, inStream);
    spec.name = outStream;
    dsl.streams = (dsl.streams || []).concat([spec]);
    dsl.bodies = (dsl.bodies || []).concat([{
      id: id,
      type: "forwarder",
      label: fieldValue("dz-label").trim() || id,
      subscribe: [inStream],
      produce: [outStream],
      params: { in_stream: inStream, out_stream: outStream },
    }]);
    await applyDesign(dsl, "已加统一体 " + id);
  }

  async function addDzLink() {
    const dsl = designDsl();
    if (!dsl) return;
    const src = fieldValue("dz-src");
    const dst = fieldValue("dz-dst");
    const stream = fieldValue("dz-stream");
    if (!src || !dst || !stream) return designMsg("选择源、源产出流与目标");
    if (src === dst) return designMsg("源与目标不能相同");
    const outStream = "wire." + src + "." + dst;
    if ((dsl.streams || []).some(function (s) { return s.name === outStream; })) {
      return designMsg("该连线已存在");
    }
    const spec = streamSpec(dsl, stream);
    spec.name = outStream;
    dsl.streams = (dsl.streams || []).concat([spec]);
    dsl.bodies = (dsl.bodies || []).concat([{
      id: outStream,
      type: "forwarder",
      label: src + " → " + dst,
      subscribe: [stream],
      produce: [outStream],
      params: { in_stream: stream, out_stream: outStream },
    }]);
    const target = (dsl.bodies || []).find(function (b) { return String(b.id) === dst; });
    target.subscribe = (target.subscribe || []).concat([outStream]);
    await applyDesign(dsl, "已加连线 " + src + " → " + dst);
  }

  async function delDzBody(id) {
    const dsl = designDsl();
    if (!dsl) return;
    const body = (dsl.bodies || []).find(function (b) { return String(b.id) === id; });
    dsl.bodies = (dsl.bodies || []).filter(function (b) { return String(b.id) !== id; });
    if (body && String(body.type) === "forwarder") {
      (body.produce || []).forEach(function (name) {
        dsl.streams = (dsl.streams || []).filter(function (s) { return s.name !== name; });
        dsl.bodies.forEach(function (b) {
          if (b.subscribe) b.subscribe = b.subscribe.filter(function (n) { return n !== name; });
        });
      });
    }
    await applyDesign(dsl, "已删统一体 " + id);
  }

  function watchJob(kind, url) {
    if (OPS.jobTimers[kind]) clearInterval(OPS.jobTimers[kind]);
    let ticks = 0;
    OPS.jobTimers[kind] = setInterval(async function () {
      ticks += 1;
      try {
        const data = await getJSON(url);
        if (data && data.status && data.status !== "running") {
          clearInterval(OPS.jobTimers[kind]);
          OPS.jobTimers[kind] = null;
          if (data.status === "ok") {
            const summary = data.summary || {};
            const m = summary.metrics || {};
            status(kind === "backtest"
              ? "回测完成 · 收益 " + (num(m.net_return) * 100).toFixed(2) + "% · 回撤 " +
                (num(m.max_drawdown) * 100).toFixed(2) + "% · 成交 " +
                num(summary.fills) + " · 净值点 " +
                (summary.equity_curve ? summary.equity_curve.length : 0)
              : "测试完成 · " + (data.summary || "OK"), "ok");
          } else {
            status(kind + " 结束：" + (data.error || data.summary || data.status), "failed");
          }
          if (typeof pollTelemetry === "function") pollTelemetry();
        } else if (ticks > 600) {
          clearInterval(OPS.jobTimers[kind]);
          OPS.jobTimers[kind] = null;
        }
      } catch (err) {
        clearInterval(OPS.jobTimers[kind]);
        OPS.jobTimers[kind] = null;
        status(kind + " 查询失败：" + err.message, "failed");
      }
    }, 1200);
  }

  /* ---------- 启动 ---------- */

  OPS.start = function start() {
    if (OPS.started) return;
    OPS.started = true;
    paintMode(OPS.mode);
    bindButtons();
    syncCardCanvases();
    syncMiniCanvases();
    document.addEventListener("keydown", function (event) {
      if (event.key === "p" || event.key === "P") togglePresent();
    });
    requestAnimationFrame(frame);
  };

  OPS.isFrozen = function isFrozen() {
    return (typeof state !== "undefined" && (state.paused || !state.motion)) || document.hidden;
  };
})();
