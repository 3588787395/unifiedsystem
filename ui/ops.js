"use strict";

/* 统一体量化交易系统 · 运行/调试/展示动画面板
 *
 * 图形数据来自 /api/telemetry 的只读旁路与 /api/graph 快照；观测面
 * （任务 8/P8-H24）三面板数据源改为体的视图事件输出通道：/api/lag＋
 * /api/graph（bodies[].produce 含 view.render 逐体检测 M8 开关、
 * streams[].pushed 每流推送计数差分=流速），不写入引擎、不改动统一体契约；
 * 暂停/关闭动效时动画冻结，遥测照常刷新。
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
    });

    const loadBtn = document.getElementById("btn-design-load");
    // 任务 11a：DSL 文本页签「载入运行系统」——confirm 后 GET /api/design 仅回填文本框
    // （不自动应用、不触碰画布/运行系统；应用走「编译并应用」btn-design-apply 既有链）
    if (loadBtn) loadBtn.addEventListener("click", dsBottomLoadRunDsl);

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

    // 任务 7（P1-7）：阶段条＝「工作阶段」（doc D :58 七段逐字——设计 校验 测试
    // 生成 审查 发布 观测；GET /api/status modes 同源）；点击切视觉激活态，
    // 已有工具的阶段直接落工具：生成→生成产物对话框（dsGenOpen）、发布→
    // 发布/回滚对话框（dsPubOpen）、观测→观测叠加开关（dsObserveToggle，
    // R 键同源）、测试→/api/status 状态栏四项取数（dsStatusRefresh）＋
    // 测试面板 H10（dsTestOpen，任务 10：八层表/一键跑/失败详情四项）、
    // 审查→审查视图 H12/§3.10（dsReviewOpen，任务 11：三栏 diff＋四决策；
    // 审查相位原视觉占位至此落工具）；设计/校验为视觉激活态（校验/载入走主按钮）
    document.querySelectorAll("#designer [data-ds-phase]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        document.querySelectorAll("#designer [data-ds-phase]").forEach(function (other) {
          other.classList.toggle("on", other === btn);
        });
        const phase = String(btn.dataset.dsPhase || "");
        if (phase === "generate") dsGenOpen();
        else if (phase === "publish") dsPubOpen();
        else if (phase === "observe") dsObserveToggle();
        else if (phase === "test") { dsStatusRefresh(); dsTestOpen(); }
        else if (phase === "review") dsReviewOpen();
      });
    });
    // 任务 11a：底部十五页签接线——dsBottomSetTab（同页签再点＝收起；#ds-dsl-pane 与
    // #ds-bottom-body 互斥展开，全收起时底部塌缩、画布占满剩余高度；on 类由其内部同步）
    document.querySelectorAll("#designer [data-ds-tab]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        dsBottomSetTab(String(btn.dataset.dsTab || ""));
      });
    });

    // 主操作最小接线：载入当前图回既有 loadDesign；校验走免挂载校验（摘要写状态栏）；
    // compile 已接线（任务 11a）；apply/publish/rollback/yaml 已接线（任务 12，见下方各自绑定）
    const dsLoadBtn = document.querySelector("#designer [data-ds-act='load']");
    if (dsLoadBtn) dsLoadBtn.addEventListener("click", loadDesign);
    const dsValidateBtn = document.querySelector("#designer [data-ds-act='validate']");
    if (dsValidateBtn) dsValidateBtn.addEventListener("click", dsValidate);
    // 任务 8：环横幅「一键插入延迟统一体」（dsFixCycle：首个非延迟环首边断点插 delay 并重接环内订阅）
    const fixCycleBtn = document.getElementById("ds-fix-cycle-btn");
    if (fixCycleBtn) fixCycleBtn.addEventListener("click", dsFixCycle);
    // 任务 10a：顶栏撤销/重做按钮接线（通用快照栈；与 Ctrl+Z / Ctrl+Y / Ctrl+Shift+Z 同源）
    const dsUndoBtn = document.querySelector("#designer [data-ds-act='undo']");
    if (dsUndoBtn) dsUndoBtn.addEventListener("click", dsUndoLast);
    const dsRedoBtn = document.querySelector("#designer [data-ds-act='redo']");
    if (dsRedoBtn) dsRedoBtn.addEventListener("click", dsRedo);
    // 任务 10d：命令面板接线——顶栏「命令面板」按钮开关（与 Ctrl/Cmd+K 同源 dsPaletteToggle）
    // ＋面板事件幂等绑定（搜索/↑↓/Enter/点击；Esc 关面板走模块 keydown 链序）
    const dsPaletteBtn = document.querySelector("#designer [data-ds-act='palette']");
    if (dsPaletteBtn) dsPaletteBtn.addEventListener("click", dsPaletteToggle);
    dsBindPalette();
    // 任务 7（P7/H18）：全局搜索接线——搜索框＋结果浮层动态注入（幂等 dsSearchInit；
    // 顶栏注入点 .ds-actions 之后，index.html/style.css 零改动）
    dsSearchInit();
    // 任务 11a：顶栏「编译产物」按钮启用——打开底部·编译产物页签（编译请求由页签激活
    // 触发一次；再点已展开页签＝收起，不重复发编译请求）
    const dsCompileBtn = document.querySelector("#designer [data-ds-act='compile']");
    if (dsCompileBtn) dsCompileBtn.addEventListener("click", function () {
      dsBottomSetTab("compile");
    });
    // 任务 12：顶栏「应用」按钮启用——与命令面板「应用设计（挂载运行）」同源 dsPaletteApply
    const dsApplyBtn = document.querySelector("#designer [data-ds-act='apply']");
    if (dsApplyBtn) dsApplyBtn.addEventListener("click", dsPaletteApply);
    // 任务 12：顶栏「发布/回滚」按钮启用——同打开发布/回滚对话框（发布/回滚操作在对话框内；
    // 与命令面板发布/回滚命令同开）；「YAML」按钮启用——同打开 YAML 双向对话框
    const dsPublishBtn = document.querySelector("#designer [data-ds-act='publish']");
    if (dsPublishBtn) dsPublishBtn.addEventListener("click", dsPubOpen);
    const dsRollbackBtn = document.querySelector("#designer [data-ds-act='rollback']");
    if (dsRollbackBtn) dsRollbackBtn.addEventListener("click", dsPubOpen);
    const dsYamlBtn = document.querySelector("#designer [data-ds-act='yaml']");
    if (dsYamlBtn) dsYamlBtn.addEventListener("click", dsYamlOpen);
    // v6.0 H11：顶栏「生成产物」按钮启用——同打开发布产物对话框（生成/下载在对话框内；
    // 与命令面板「生成产物（无 UI 脚本/编译计划）」命令同源）
    const dsGenBtn = document.querySelector("#designer [data-ds-act='generate']");
    if (dsGenBtn) dsGenBtn.addEventListener("click", dsGenOpen);
    dsBindDialogs(); // 任务 12：YAML/发布两对话框事件绑定（幂等：关闭/导出/导入/发布/回滚/刷新＋容器 Esc）
    dsBindBottom(); // 任务 11a：底部面板事件委托绑定（幂等：问题定位/试算/重新编译/六表折叠/历史回填）
    dsAiBind(); // 任务 12（P1-12 AI 面板）：绑定（幂等——chips 委托/表单/折叠/建议卡片采纳拒绝详情）
    dsAiLoad(); // 任务 12（12.1）：白名单枚举（GET /api/ai/tools；count 恒 11＋调用计数）
    dsPanelLayoutInit(); // 任务 19（P2-20 面板布局，doc D H22:311）：面板分隔条/折叠/停靠/布局持久化（幂等）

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

    // v2.0 任务 6：design 模式 = 打开 #designer 全屏工作台层；body.ds-on 由 CSS 隐藏
    // 监控面（ops-deck/stage/sidebar/logbar），JS 不逐个隐藏；其他模式移除层、退出走模式切换
    const designerLayer = document.getElementById("designer");
    document.body.classList.toggle("ds-on", name === "design");
    if (designerLayer) designerLayer.classList.toggle("hidden", name !== "design");
    // 任务 12：观测轮询生命周期——离开设计层即停表并清画布叠加（徽章/流速）；
    // 回设计层且观测开关仍开则续表（开关态 DS.observe 不随层切换丢失）
    if (name === "design") {
      if (DS.observe) dsObserveStart(); // 任务 12：回设计层且观测开关仍开则续表
    } else {
      dsObserveStop(); // 任务 12：离开设计层停表并清画布叠加
    }

    const importPanel = document.getElementById("import-panel");
    const replayBar = document.getElementById("replay-bar");

    if (name === "design") {
      if (importPanel) importPanel.classList.add("hidden");
      dsBindCanvas(); // 任务 7：进入设计模式即绑画布（幂等，防重复绑定）
      dsBindLib(); // 任务 9：资源库交互绑定（幂等；目录拉取由 loadDesign 触发）
      dsBindInspector(); // 任务 10a：检查器交互绑定（幂等；渲染由 dsRefreshAll/选择变化驱动）
      loadDesign();
      dsStatusRefresh(); // 任务 7（P1-7）：状态栏绑定四项进入设计层即取数（GET /api/status）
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

  // design 键合并（任务 6）：既有图（demo/business/real/csv）无画布元数据时初始化——
  // 顶层体列式铺开 design.nodes[id]={x,y}（列宽 260、行高 120、每列 4 体，起坐标 40/40）；
  // 已有 design.nodes 坐标不覆盖；design 键随 DSL 文本/校验/应用全程保留（compile_graph 忽略未知顶层键）
  // 任务 7：新增视口缺省 design.view（zoom=1、pan=0/0、grid/snap 开）＋组织容器 design.groups/design.notes
  function ensureDesignMeta(dsl) {
    if (!dsl || typeof dsl !== "object") return dsl;
    if (!dsl.design || typeof dsl.design !== "object") dsl.design = {};
    if (!dsl.design.nodes || typeof dsl.design.nodes !== "object") dsl.design.nodes = {};
    if (!dsl.design.view || typeof dsl.design.view !== "object") {
      dsl.design.view = { zoom: 1, panX: 0, panY: 0, grid: true, snap: true };
    }
    if (!Array.isArray(dsl.design.groups)) dsl.design.groups = [];
    if (!Array.isArray(dsl.design.notes)) dsl.design.notes = [];
    if (!dsl.design.events || typeof dsl.design.events !== "object") {
      dsl.design.events = {}; // 任务 9：右键「新建事件」kind 登记处（design 键 compile 忽略，设计侧备忘）
    }
    if (!dsl.design.colors || typeof dsl.design.colors !== "object") {
      dsl.design.colors = {}; // 任务 10a：检查器颜色（卡片标题条着色键 design.colors[id]）
    }
    if (!dsl.design.remarks || typeof dsl.design.remarks !== "object") {
      dsl.design.remarks = {}; // 任务 10a：检查器备注键 design.remarks[id]（画布便签另有 design.notes）
    }
    if (!dsl.design.display_fields || typeof dsl.design.display_fields !== "object") {
      dsl.design.display_fields = {}; // 任务 10b：State 页展示字段键 design.display_fields[id]（卡片 State 行优先读取）
    }
    if (!Array.isArray(dsl.design.refactors)) {
      dsl.design.refactors = []; // 任务 10c：提升/降合强制重构队列（{kind,from_dsl,to_dsl,note}；发布时 publish_with_refactors 入账）
    }
    (dsl.bodies || []).forEach(function (body, index) {
      const id = String(body && body.id);
      if (!id || dsl.design.nodes[id]) return;
      dsl.design.nodes[id] = {
        x: 40 + Math.floor(index / 4) * 260,
        y: 40 + (index % 4) * 120,
      };
    });
    return dsl;
  }

  // 任务 5.5：设计模式载入——模型真相在后端 designer 体：GET /api/designer/render
  // 引导；草稿为空（未引导）时以运行图播种（GET /api/design → 一次性 set_model：
  // ensureDesignMeta ＋补 name），再拉渲染态全量重建画布/检查器/问题面板
  async function loadDesign() {
    dsBindCanvas(); // 任务 7：画布事件绑定（幂等，防重复绑定）
    dsBindInspector(); // 任务 10a：检查器页签/字段绑定（幂等；进入设计模式即随载入兜底绑定）
    try {
      let data = await getJSON("/api/designer/render");
      if (!data || !data.model || typeof data.model !== "object") {
        const seed = await getJSON("/api/design"); // 运行中 dsl（demo/business/real/custom）
        const seeded = (seed && seed.dsl && typeof seed.dsl === "object")
          ? JSON.parse(JSON.stringify(seed.dsl)) : null;
        if (seeded) {
          ensureDesignMeta(seeded);
          if (!seeded.name && seed.name) seeded.name = String(seed.name); // 顶栏图名随播种保留
          await postJSON("/api/designer/event", {
            kind: "set_model",
            payload: { text: JSON.stringify(seeded), reason: "载入当前图" },
          });
          data = await getJSON("/api/designer/render");
        }
      }
      const model = data && data.model;
      if (!model || typeof model !== "object") throw new Error("设计器渲染态为空");
      ensureDesignMeta(model);
      OPS.designDsl = model; // 后端模型为唯一真相（本地工作副本随拉取覆盖）
      // 任务 8：首次载入即存手动排布快照（键 1 自由布局/Ctrl+Z 撤销布局的恢复基准）
      if (!DS.freeLayout && model.design && model.design.nodes) {
        DS.freeLayout = JSON.parse(JSON.stringify(model.design.nodes));
      }
      dsRestoreView(model); // 任务 7：design.view 视口状态恢复（loadDesign 时）
      const el = document.getElementById("design-json");
      if (el) el.value = JSON.stringify(model, null, 2);
      renderDesign(model);
      dsRenderLib(); // 任务 9：流契约/分组等随结构变化区块重绘
      dsRenderInspector(); // 任务 10a：检查器随渲染态重建
      dsStatusDepth(); // 任务 12：#ds-status-depth 随载入刷新
      dsDirtyFlag = !!(data && data.dirty); // rev≠saved_rev 服务端口径
      dsDirtySync();
      // v2.0 顶栏图名/版本（播种补 name；dsl.version）
      const nameEl = document.getElementById("ds-graph-name");
      if (nameEl) nameEl.textContent = String(model.name || "—");
      const versionEl = document.getElementById("ds-graph-version");
      if (versionEl) versionEl.textContent = String(model.version || "—");
      const result = document.getElementById("design-result");
      if (result) result.textContent = "当前图：" + String(model.name || "—");
      dsFetchCatalog(); // 任务 9：资源目录重拉（events/timer_kinds 随当前图变化；首次载入即首次拉取）
    } catch (err) {
      const result = document.getElementById("design-result");
      if (result) result.textContent = "载入失败：" + err.message;
    }
  }

  // 校验最小接线（任务 6）：POST /api/designer/validate（dsl 取编辑器当前 DSL，缺省回落
  // 已载入的 OPS.designDsl），ok/问题数摘要写入状态栏 #ds-status-check；不挂载、不触碰运行系统
  async function dsValidate() {
    const el = document.getElementById("ds-status-check");
    let dsl = null;
    if (fieldValue("design-json")) {
      dsl = designDsl(); // 解析失败返回 null，且已通过 designMsg 报错
      if (!dsl) {
        if (el) el.textContent = "校验中止 · DSL 文本解析失败";
        return;
      }
    } else {
      dsl = OPS.designDsl;
    }
    if (!dsl) return designMsg("先载入当前图再校验");
    if (el) el.textContent = "校验中…";
    try {
      const res = await postJSON("/api/designer/validate", { dsl: dsl });
      DS.issues = dsCountIssues(res); // 任务 7：问题角标按体计数（lint issues 的 body ＋ designer issues 的 body_ids）
      DS.validate = res; // 任务 8：环高亮数据源（cycles / lint issues 原始结果留存）
      dsApplyCycleState(res); // 任务 8：环/延迟/lint-error 边分类 ＋ #ds-fix-cycle 横幅开关
      dsRenderCards();
      const lintErrors = (res.lint && res.lint.summary && res.lint.summary.errors) || 0;
      const problems = lintErrors + (res.issues || []).length;
      if (el) el.textContent = res.ok
        ? "校验通过 · 问题 0"
        : "校验未通过 · 问题 " + problems;
      if (DS_BOTTOM.tab === "issues") dsBottomRender(); // 任务 11a：问题页签展开时随校验联动刷新
      if (DS_BOTTOM.tab === "events" || DS_BOTTOM.tab === "contracts") dsBottomRender(); // 任务 11b：编辑链校验完成后重建行内表格
    } catch (err) {
      if (el) el.textContent = "校验失败：" + err.message;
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
    dsRenderCards(); // 任务 7：OPS.designDsl 为唯一画布数据源，事件驱动重绘（无动画循环）
    dsStatusDepth(); // 任务 12：#ds-status-depth 随每次渲染刷新（loadDesign/dsRefreshAll/dsAdoptDesign 全路径）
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
    OPS.designDsl = dsl; // 任务 10a：文本框解析结果即刻成为画布唯一数据源（撤销快照以之为准）
    dsPushUndo("加统一体 " + id); // 任务 10a：变更前压撤销栈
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
    OPS.designDsl = dsl; // 任务 10a：文本框解析结果即刻成为画布唯一数据源
    dsPushUndo("加连线 " + src + " → " + dst); // 任务 10a：变更前压撤销栈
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
    OPS.designDsl = dsl; // 任务 10a：文本框解析结果即刻成为画布唯一数据源
    dsPushUndo("删统一体 " + id); // 任务 10a：变更前压撤销栈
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

  /* ---------- v2.0 任务 7：无限画布引擎（视口/网格/框选/卡片/小地图/右键菜单；纯事件驱动，无动画循环） ---------- */

  // 画布状态：DS.view（持久化进 design.view）/ DS.sel 多选 id 集 / DS.issues 问题角标计数 /
  // DS.drag 拖动单例（pan|box|card|note|mini|link）/ DS.mini 小地图换算缓存；DS.bound 防重复绑定标记
  // 任务 8 扩展：DS.links 派生连线缓存 / DS.linkSel 选中连线 / DS.edgeMenu 右键连线菜单目标 /
  // DS.validate 最近校验原始结果（环高亮数据源）/ DS.cycle 环分类状态 / DS.freeLayout 布局前手动排布快照 /
  // DS.observe 观测叠加开关（任务 12：开=setInterval 1.5s 轮询三接口＋卡片徽章/连线流速叠加）
  const DS = {
    view: { zoom: 1, panX: 0, panY: 0, grid: true, snap: true },
    sel: new Set(),
    issues: new Map(),
    space: false,
    drag: null,
    rect: null,
    mini: null,
    menuAt: null,
    bound: false,
    links: [],
    linkSel: null,
    edgeMenu: null,
    validate: null,
    cycle: null,
    freeLayout: null,
    observe: false,
    obsTimer: 0, // 任务 12：观测轮询句柄（setInterval；0=未启动；与 clearInterval 成对）
    obsSeq: 0, // 任务 12：轮询过期令牌（停表/竞态作废在途回包）
    obsBusy: false, // 任务 12：上一轮未归不叠发（慢响应防重入）
    obsPrev: null, // 任务 8（P8-H24）：上轮 graph.streams[].pushed 每流推送计数基线（差分=流速）
    obsPrevAt: 0, // 任务 12：上轮采样时刻（ms；流速按真实间隔折算）
    obsErrs: 0, // 任务 12：轮询失败计数（只读，静默重试）
    obsData: null, // 任务 12：最近一轮三源数据缓存（卡片/连线重建后按缓存重绘叠加）
    obsRates: null, // 任务 12：最近一轮连线流速缓存（流名→条/秒）
  };
  window.DS = DS;

  // 任务 5.5（UI 纯渲染化）：模型与撤销栈移驻后端 designer 体
  // （POST /api/designer/event → GET /api/designer/render）；window.DS 只留
  // 缩放/平移/网格/吸附/选区/临时层类视图键，提交簿记用这四个闭包变量——
  // dsEditLabel：最近编辑动作名（dsPushUndo 记录、随下一次 set_model 作 reason 入史）
  // dsDirtyFlag：草稿未归档标记本地镜像（真相=服务端 rev≠saved_rev，dsPullRender 对齐）
  // dsCommitBusy/dsCommitQueued：set_model 在途/尾随合并防重入（同屏连击合并一次提交）
  let dsEditLabel = "";
  let dsDirtyFlag = false;
  let dsCommitBusy = false;
  let dsCommitQueued = false;

  let dsViewTimer = 0;

  function dsCanvas() {
    return document.querySelector("#designer .ds-canvas");
  }

  // 屏幕坐标（画布内）→ 世界坐标：world = (screen - pan) / zoom
  function dsToWorld(px, py) {
    return {
      x: (px - DS.view.panX) / DS.view.zoom,
      y: (py - DS.view.panY) / DS.view.zoom,
    };
  }

  // 8px 吸附（design.view.snap 开启时拖动落点取整）
  function dsSnapValue(value) {
    return Math.round(value / 8) * 8;
  }

  function dsStatusText(id, text) {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  }

  function dsStatusZoom() {
    dsStatusText("ds-status-zoom", Math.round(DS.view.zoom * 100) + "%");
  }

  function dsStatusPos(world) {
    dsStatusText("ds-status-pos", world
      ? "x " + Math.round(world.x) + " · y " + Math.round(world.y)
      : "x — · y —");
  }

  function dsStatusSel() {
    if (DS.linkSel) { // 任务 8：选中连线 → 状态栏显示流名
      dsStatusText("ds-status-sel", "连线 " + String(DS.linkSel.stream));
      return;
    }
    const n = DS.sel.size;
    dsStatusText("ds-status-sel", n === 0 ? "未选中" : (n === 1 ? String(Array.from(DS.sel)[0]) : n + " 体"));
  }

  // 节点/边数（任务 8）：边数 = 派生连线数（dsDerivedLinks——每条流上「产出体 × 订阅体」逐对成边）；
  // 无 producer 的订阅（timer.ticks 等外部源）只画端口圆点不成边
  function dsStatusCount() {
    const dsl = OPS.designDsl || {};
    const bodies = dsl.bodies || [];
    dsStatusText("ds-status-count", "节点 " + bodies.length + " · 边 " + dsDerivedLinks().length);
  }

  // 任务 12 → 5.5：#ds-status-dirty——dsDirtyFlag（dsPushUndo 置位；服务端 rev≠saved_rev
  // 经 dsPullRender 回填；发布收口后归零）→「● 未保存」/「已保存」
  function dsDirtySync() {
    const el = document.getElementById("ds-status-dirty");
    if (!el) return;
    el.textContent = dsDirtyFlag ? "● 未保存" : "已保存";
    el.classList.toggle("ds-dirty", !!dsDirtyFlag);
  }

  // 任务 12：DSL 复合体最大嵌套深度——顶层体=1、子体=父+1、空=0（不递归非对象子项）
  function dsDesignDepth(dsl) {
    const bodies = (dsl && Array.isArray(dsl.bodies)) ? dsl.bodies : [];
    let max = 0;
    const walk = function (body, depth) {
      max = Math.max(max, depth);
      const kids = (body && Array.isArray(body.children)) ? body.children : [];
      kids.forEach(function (kid) {
        if (kid && typeof kid === "object") walk(kid, depth + 1); // 子体=父+1
      });
    };
    bodies.forEach(function (body) {
      if (body && typeof body === "object") walk(body, 1); // 顶层体=1
    });
    return max; // 空 DSL=0
  }

  // 任务 12：#ds-status-depth——嵌套深度实时（renderDesign/dsRefreshAll 更新）
  function dsStatusDepth() {
    dsStatusText("ds-status-depth", "深度 " + dsDesignDepth(OPS.designDsl));
  }

  // 任务 7（P1-7）：状态栏绑定四项刷新（doc D H20:309——校验/测试/生成哈希/发布
  // 状态）——GET /api/status（四项各读后端唯一真实源）→ 渲染每项 text 字段；
  // 事件驱动：进入设计层（setMode）/dsPullRender（每次提交后校验链落定）/
  // dsGenRun 成功（生成哈希落定）/阶段条「测试」点击时调用；拉取失败保留
  // 上次文本不打断编辑链（与 dsStatusText/dsDirtySync 同风格，纯渲染无本地态）
  async function dsStatusRefresh() {
    try {
      const res = await getJSON("/api/status");
      // 任务 12（P12/H30/D-12，doc D:74）：状态栏前三指示——引擎不变（engine_integrity
      // 基线活算 sha256 九文件对照）/定时器唯一（timer_heap_count 活定时器堆数，唯一定时器
      // 机制口径 A:306）/无第二通道（telemetry_single_channel 遥测自检，A:300）；序遵
      // D:74 居任务 7 四项之前；标量直映射（非 text 字段，三顶键为标量），警示文案显式。
      dsStatusText("ds-status-engine",
        res && res.engine_integrity === true ? "引擎一致"
          : res && res.engine_integrity === false ? "引擎改动！" : "引擎 —");
      dsStatusText("ds-status-timer",
        res && Number.isInteger(res.timer_heap_count)
          ? "定时器 ×" + res.timer_heap_count : "定时器 —");
      dsStatusText("ds-status-channel",
        res && res.telemetry_single_channel === true ? "单通道"
          : res && res.telemetry_single_channel === false ? "通道异常！" : "通道 —");
      [
        ["ds-status-validation", res && res.validation],
        ["ds-status-tests", res && res.tests],
        ["ds-status-genhash", res && res.genhash],
        ["ds-status-publish", res && res.publish],
      ].forEach(function (pair) {
        const item = pair[1];
        dsStatusText(pair[0], item && item.text ? String(item.text) : "—");
      });
    } catch (err) { /* /api/status 拉取失败：保留上次文本，不打断编辑链 */ }
  }

  // 视口应用：.ds-nodes 容器 CSS transform 与 svg.ds-links 内层 g 同参 translate(pan)+scale(zoom)；
  // 网格背景世界对齐（background-size 随 zoom、background-position 随 pan）；状态栏/小地图联动
  function dsApplyView() {
    const canvas = dsCanvas();
    if (!canvas) return;
    const nodes = canvas.querySelector(".ds-nodes");
    if (nodes) {
      nodes.style.transform = "translate(" + DS.view.panX + "px," + DS.view.panY + "px) scale(" + DS.view.zoom + ")";
    }
    const links = canvas.querySelector(".ds-links");
    if (links) {
      let g = links.querySelector("g");
      if (!g) {
        g = document.createElementNS("http://www.w3.org/2000/svg", "g");
        links.appendChild(g);
      }
      g.setAttribute("transform", "translate(" + DS.view.panX + " " + DS.view.panY + ") scale(" + DS.view.zoom + ")");
    }
    const step = Math.max(6, 24 * DS.view.zoom);
    canvas.style.backgroundSize = step + "px " + step + "px";
    canvas.style.backgroundPosition = DS.view.panX + "px " + DS.view.panY + "px";
    canvas.classList.toggle("ds-grid-off", !DS.view.grid);
    canvas.classList.toggle("ds-space", DS.space);
    dsStatusZoom();
    dsDrawMinimap();
  }

  // 视口写回 design.view（仅内存 DSL，不刷文本框；高频交互尾部/防抖调用）
  function dsCommitView() {
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return;
    if (!dsl.design || typeof dsl.design !== "object") dsl.design = {};
    dsl.design.view = {
      zoom: DS.view.zoom,
      panX: Math.round(DS.view.panX),
      panY: Math.round(DS.view.panY),
      grid: !!DS.view.grid,
      snap: !!DS.view.snap,
    };
  }

  function dsViewCommitSoon() {
    if (dsViewTimer) return;
    dsViewTimer = setTimeout(function () {
      dsViewTimer = 0;
      dsCommitView();
    }, 350);
  }

  // 任务 5.5：结构变化提交——模型权威在后端 designer 体；本地工作副本打包 set_model
  // 事件 POST /api/designer/event（reason=最近编辑动作名入史）；在途提交尾随合并
  // （同屏连击合一次提交）；提交成功后 dsPullRender 全量重建（界面只认渲染态，改动
  // 不先行落 DOM——提交失败即界面无该改动）；提交失败回拉服务端权威态不留幽灵改动
  async function dsCommitModel(reason) {
    if (dsCommitBusy) { // 在途提交未归：排队一次尾随提交（提交时取最新 OPS.designDsl）
      dsCommitQueued = true;
      // P10-2b 修复（任务11）：排队即同步对齐 #design-json——调用方变异（如参数
      // 提交 body.params[key]=value）此刻已先落 OPS.designDsl。探针实证：窗口内
      // 编辑恰落在本轮提交 busy 期，旧实现排队后文本框仍为旧 pretty，后续窗口内
      // 再编辑时 dsSyncFromText 守卫失守，旧文本整包回灌吞掉已排队变异。
      const qDraft = OPS.designDsl;
      if (qDraft && typeof qDraft === "object") {
        const qEl = document.getElementById("design-json");
        if (qEl) qEl.value = JSON.stringify(qDraft, null, 2);
      }
      return true;
    }
    dsCommitBusy = true;
    try {
      while (true) {
        dsCommitQueued = false;
        const draft = OPS.designDsl;
        if (!draft || typeof draft !== "object") return true; // 无本地草稿：无结构可提交
        let text = "{}";
        try {
          text = JSON.stringify(draft);
        } catch (err) {
          designMsg("提交失败：本地 DSL 序列化失败：" + err.message);
          return false;
        }
        // P10-2 修复（任务11，b06 缺陷#2 竞态）：序列化后、POST 前同步把
        // pretty 文本写回 #design-json。缺陷机制：新卡片经 dsValidate→渲染
        // 内存先于提交链回拉出现（#design-json 更新晚 ~1.8s）——窗口内的编辑
        // 先经 change 处理器 dsSyncFromText，其早退守卫
        // （el.value===JSON.stringify(OPS.designDsl,null,2)）因旧文本≠内存
        // pretty 而失守，旧文本整包回灌 OPS.designDsl 覆盖内存，窗口内编辑
        // 连同新体一并丢失。此处同步对齐后守卫即刻成立，竞态窗口 1.8s→~0。
        const djEl = document.getElementById("design-json");
        if (djEl) djEl.value = JSON.stringify(draft, null, 2);
        try {
          await postJSON("/api/designer/event", {
            kind: "set_model",
            payload: { text: text, reason: String(reason || dsEditLabel || "") },
          });
        } catch (err) {
          designMsg("提交失败：" + err.message);
          await dsPullRender(); // 回拉服务端权威态：界面与模型一致，不留幽灵改动
          return false;
        }
        await dsPullRender(true); // P10-2b：尾随提交在队时保留本地已变异副本，由尾随轮落定
        if (!dsCommitQueued) {
          dsValidate(); // 提交落定即复验：#ds-status-check 与渲染态一致（沿用旧刷新链自动校验）
          return true;
        }
      }
    } finally {
      dsCommitBusy = false;
    }
  }

  // 任务 5.5：渲染态拉取——GET /api/designer/render（designer/renderer 体只读镜像）→
  // ensureDesignMeta → OPS.designDsl 工作副本/#design-json 文本/树/卡片/检查器/小地图
  // 全量重建＋深度与未归档标记同步；不恢复视口与选中（本地纯视图态，不随拉取跳变）
  // P10-2b 修复（任务11）：skipIfQueued——尾随提交在队时跳过内存整包替换。旧实现
  // 无条件 OPS.designDsl=model，而服务端模型不含已排队的窗口内变异（其 POST 尚未
  // 发出），探针实证窗口内 frames 1→3 的变异经此替换被丢弃、尾随提交序列化替换后
  // 对象回写 frames=1，违反 L2734 设计注释「提交时取最新 OPS.designDsl」。跳过后
  // 尾随提交按设计序列化内存（含变异）→POST→自身回拉落定，最终轮仍整包替换服务
  // 端真相；独立调用方不传参，行为不变。
  async function dsPullRender(skipIfQueued) {
    try {
      const data = await getJSON("/api/designer/render");
      const model = data && data.model;
      if (model && typeof model === "object") {
        const keepLocal = skipIfQueued && dsCommitQueued;
        if (keepLocal) {
          renderDesign(OPS.designDsl && typeof OPS.designDsl === "object"
            ? OPS.designDsl : model); // 保本地已变异副本：尾随提交将以其为准提交
        } else {
          ensureDesignMeta(model);
          OPS.designDsl = model; // 后端模型为唯一真相（本地工作副本随拉取覆盖）
          const el = document.getElementById("design-json");
          if (el) el.value = JSON.stringify(model, null, 2);
          renderDesign(model);
        }
        dsRenderLib(); // 任务 9：流契约/分组等随结构变化区块重绘（事件驱动全量重建）
        dsRenderInspector(); // 任务 10a：检查器随结构变化重绘（事件驱动；输入聚焦中自动跳过）
        dsStatusDepth(); // 任务 12：#ds-status-depth 复合体最大嵌套深度随结构变化刷新
      }
      dsDirtyFlag = !!(data && data.dirty); // rev≠saved_rev 服务端口径
      dsDirtySync();
      dsStatusRefresh(); // 任务 7（P1-7）：每次提交后校验链落定——状态栏四项随渲染态取数
    } catch (err) {
      designMsg("渲染态拉取失败：" + err.message);
    }
  }

  // 文本框 → 内存：画布操作前以 #design-json 当前文本为基准（用户手改优先），保持单一数据源
  function dsSyncFromText() {
    const el = document.getElementById("design-json");
    if (!el || !el.value.trim()) return;
    if (OPS.designDsl && el.value === JSON.stringify(OPS.designDsl, null, 2)) return;
    try {
      const parsed = JSON.parse(el.value);
      if (parsed && typeof parsed === "object") {
        OPS.designDsl = parsed;
        ensureDesignMeta(parsed);
      }
    } catch (err) { /* 文本框手改未完成：保持内存版 */ }
  }

  // 任务 5.5：结构变化后的统一刷新——视口写回本地工作副本（随 set_model 一并入后端），
  // 画布/检查器/问题面板全部由 dsPullRender（GET /api/designer/render）重建，不在本地渲染改动
  async function dsRefreshAll() {
    dsCommitView();
    await dsCommitModel(dsEditLabel);
  }

  // 视口恢复：design.view → DS.view（缺省 zoom=1、pan=0/0、grid/snap 开）＋开关组按钮态
  function dsRestoreView(dsl) {
    const view = (dsl && dsl.design && dsl.design.view) || {};
    DS.view = {
      zoom: clamp(num(view.zoom, 1), 0.05, 4),
      panX: num(view.panX, 0),
      panY: num(view.panY, 0),
      grid: view.grid === undefined ? true : !!view.grid,
      snap: view.snap === undefined ? true : !!view.snap,
    };
    const gridBtn = document.getElementById("ds-grid-t");
    if (gridBtn) gridBtn.classList.toggle("on", DS.view.grid);
    const snapBtn = document.getElementById("ds-snap-t");
    if (snapBtn) snapBtn.classList.toggle("on", DS.view.snap);
    dsApplyView();
  }

  // 子体区折叠态：design.nodes[id].fold 优先，缺省回落 DSL body.folded
  function dsCardFold(body, node) {
    if (node && node.fold !== undefined) return !!node.fold;
    return !!(((body && body.children) || []).length && body.folded);
  }

  // State 摘要行：design.display_fields[id] 优先（任务 10b：State 页展示字段复选写入，
  // 非空时只列所列字段）→ local_state 键摘要 → params.seed → 「—」
  function dsStateSummary(body) {
    const id = String((body && body.id) || "");
    const listed = id && OPS.designDsl && OPS.designDsl.design &&
      OPS.designDsl.design.display_fields ? OPS.designDsl.design.display_fields[id] : null;
    if (Array.isArray(listed) && listed.length) {
      return "state: " + listed.map(String).join(",");
    }
    const local = body && body.local_state;
    if (local && typeof local === "object" && Object.keys(local).length) {
      return "state: " + Object.keys(local).slice(0, 3).join(",");
    }
    const params = (body && body.params) || {};
    if (params.seed !== undefined) return "seed " + String(params.seed);
    return "—";
  }

  // 问题角标计数：lint issues（body 字段）＋ designer issues（body_ids 字段）；无法映射体的忽略
  function dsCountIssues(res) {
    const counts = new Map();
    (((res && res.lint && res.lint.issues) || [])).forEach(function (item) {
      const id = String((item && item.body) || "");
      if (id) counts.set(id, (counts.get(id) || 0) + 1);
    });
    (((res && res.issues) || [])).forEach(function (item) {
      ((((item && item.body_ids) || []))).forEach(function (id) {
        id = String(id);
        if (id) counts.set(id, (counts.get(id) || 0) + 1);
      });
    });
    return counts;
  }

  function dsGroupHtml(shape) {
    const lane = String(shape.kind) === "lane";
    return '<div class="' + (lane ? "ds-lane" : "ds-group") +
      '" style="left:' + num(shape.x, 0) + "px;top:" + num(shape.y, 0) +
      "px;width:" + num(shape.w, lane ? 1280 : 280) + "px;height:" + num(shape.h, lane ? 160 : 180) +
      'px"><span>' + esc(shape.name || "") + "</span></div>";
  }

  function dsNoteHtml(note) {
    return '<div class="ds-note" data-id="' + esc(note.id) + '" style="left:' +
      num(note.x, 0) + "px;top:" + num(note.y, 0) + 'px"><b>便签</b><span>' +
      esc(note.text || "") + "</span></div>";
  }

  // 卡片：标题条（id/类型徽章/角色标签/问题角标/定时 T）＋端口行（订阅左列、产出入右列）＋
  // 子体区（折叠「N 子体」摘要行 / 展开子体行，design.nodes[id].fold）＋State 摘要行
  function dsCardHtml(body, meta) {
    const id = String(body && body.id || "");
    if (!id) return "";
    const node = meta[id] || {};
    const kids = (body && body.children) || [];
    const subs = ((body && body.subscribe) || []).map(String);
    const prods = ((body && body.produce) || []).map(String);
    const issues = DS.issues.get(id) || 0;
    const timers = (body && body.timers) || [];
    let html = '<div class="ds-card' + (DS.sel.has(id) ? " ds-sel" : "") +
      (DS.cycle && DS.cycle.bodies.has(id) ? " ds-card-cycle" : "") + // 任务 8：非延迟环成员卡描边
      '" data-id="' + esc(id) + '" style="left:' + num(node.x, 0) + "px;top:" + num(node.y, 0) + 'px">';
    const cardColor = dsInspHex( // 任务 10a：design.colors[id] 卡片标题条着色（仅 #hex 形状防注入）
      ((OPS.designDsl && OPS.designDsl.design && OPS.designDsl.design.colors) || {})[id]);
    html += '<div class="ds-head" title="' + esc(String((body && body.label) || id)) + '"' +
      (cardColor ? ' style="border-left:3px solid ' + esc(cardColor) + '"' : "") + ">";
    html += '<b class="ds-id">' + esc(id) + "</b>";
    html += '<i class="ds-type">' + esc(String((body && body.type) || "")) + "</i>";
    if (body && body.role) html += '<em class="ds-role">' + esc(String(body.role)) + "</em>";
    if (issues) html += '<u class="ds-issue" title="问题 ' + issues + ' 个">' + issues + "</u>";
    if (timers.length) html += '<span class="ds-timer" title="timers ×' + timers.length + '">T</span>';
    html += "</div>";
    // 端口行：title=流契约摘要（任务 8）；out 列尾「＋」新流端口（拖到目标卡片建草稿流）
    html += '<div class="ds-ports"><div class="ds-port-in">' +
      (subs.length ? subs.map(function (name) {
        return '<i data-port="in" data-stream="' + esc(name) + '" title="' + esc(dsStreamTitle(name, "in")) +
          '"><u>●</u><em>' + esc(name) + "</em></i>";
      }).join("") : "<em>—</em>") +
      '</div><div class="ds-port-out">' +
      prods.map(function (name) {
        return '<i data-port="out" data-stream="' + esc(name) + '" title="' + esc(dsStreamTitle(name, "out")) +
          '"><u>●</u><em>' + esc(name) + "</em></i>";
      }).join("") +
      '<i data-port="new" title="拖到目标卡片：新建草稿流（ds.draft 前缀）并连线"><u>＋</u><em>新流</em></i>' +
      "</div></div>";
    if (kids.length) {
      html += '<div class="ds-kids">';
      if (dsCardFold(body, node)) {
        html += '<div class="ds-kids-fold">▸ ' + kids.length + " 子体（双击展开）</div>";
      } else {
        html += kids.map(function (kid) {
          return '<div class="ds-kid"><b>' + esc(String(kid.id || "")) + "</b><i>" +
            esc(String(kid.type || "")) + "</i></div>";
        }).join("");
      }
      html += "</div>";
    }
    html += '<div class="ds-state">' + esc(dsStateSummary(body)) + "</div>";
    return html + "</div>";
  }

  function dsPaintSel() {
    const canvas = dsCanvas();
    if (!canvas) return;
    canvas.querySelectorAll(".ds-card").forEach(function (card) {
      card.classList.toggle("ds-sel", DS.sel.has(String(card.dataset.id)));
    });
    dsStatusSel();
    dsRenderInspector(); // 任务 10a：选择变化联动检查器（点选/框选/清选/Esc 均收口于此）
  }

  // 卡片全量重建（性能基线 BUSINESS 91 卡可接受；简单优先），分组/层/便签一并渲染
  function dsRenderCards() {
    const canvas = dsCanvas();
    const nodes = canvas && canvas.querySelector(".ds-nodes");
    if (!nodes) return;
    const dsl = OPS.designDsl || {};
    if (dsl && typeof dsl === "object") ensureDesignMeta(dsl);
    const design = dsl.design || {};
    const meta = design.nodes || {};
    const ids = new Set((dsl.bodies || []).map(function (b) { return String(b.id); }));
    Array.from(DS.sel).forEach(function (id) {
      if (!ids.has(id)) DS.sel.delete(id); // 已删体清出选择集
    });
    let html = "";
    (design.groups || []).forEach(function (shape) { html += dsGroupHtml(shape); });
    (design.notes || []).forEach(function (note) { html += dsNoteHtml(note); });
    (dsl.bodies || []).forEach(function (body) { html += dsCardHtml(body, meta); });
    nodes.innerHTML = html;
    const empty = canvas.querySelector(".ds-empty");
    if (empty) empty.classList.toggle("hidden", (dsl.bodies || []).length > 0);
    dsPaintSel();
    dsStatusCount();
    dsDrawLinks(); // 任务 8：派生连线全量重绘（选中/环/延迟/lint-error 着色与流名标签）
    dsDrawMinimap();
    if (DS.observe && DS.obsData) { // 任务 12：观测开着时卡片重建后按缓存重绘徽章（下一轮 tick 刷新数值）
      dsObserveBadges(DS.obsData.graph, DS.obsData.lag);
    }
  }

  // 小地图：design.nodes 坐标（含卡默认尺寸）∪ 分组/便签 ∪ 当前视口 → 160×110 等比缩放；
  // 体点位 + 当前视口矩形；点击/拖拽视口居中跳转（换算缓存 DS.mini）
  function dsDrawMinimap() {
    const mini = document.getElementById("ds-minimap");
    const svg = mini && mini.querySelector("svg");
    if (!svg) return;
    const canvas = dsCanvas();
    const cw = (canvas && canvas.clientWidth) || 800;
    const ch = (canvas && canvas.clientHeight) || 480;
    const dsl = OPS.designDsl || {};
    const design = dsl.design || {};
    const meta = design.nodes || {};
    const PAD = 10;
    const view = {
      x: -DS.view.panX / DS.view.zoom,
      y: -DS.view.panY / DS.view.zoom,
      w: cw / DS.view.zoom,
      h: ch / DS.view.zoom,
    };
    let minX = view.x;
    let minY = view.y;
    let maxX = view.x + view.w;
    let maxY = view.y + view.h;
    const grow = function (x0, y0, w, h) {
      minX = Math.min(minX, x0);
      minY = Math.min(minY, y0);
      maxX = Math.max(maxX, x0 + w);
      maxY = Math.max(maxY, y0 + h);
    };
    Object.keys(meta).forEach(function (id) {
      grow(num(meta[id] && meta[id].x, 0), num(meta[id] && meta[id].y, 0), 170, 70);
    });
    (design.groups || []).forEach(function (shape) {
      grow(num(shape.x, 0), num(shape.y, 0), num(shape.w, 100), num(shape.h, 60));
    });
    (design.notes || []).forEach(function (note) {
      grow(num(note.x, 0), num(note.y, 0), 150, 60);
    });
    const scale = Math.min(140 / Math.max(60, maxX - minX), 90 / Math.max(60, maxY - minY));
    DS.mini = { minX: minX, minY: minY, scale: scale, pad: PAD };
    const mx = function (x) { return PAD + (x - minX) * scale; };
    const my = function (y) { return PAD + (y - minY) * scale; };
    let html = "";
    Object.keys(meta).forEach(function (id) {
      html += '<circle class="ds-mini-dot" cx="' + mx(num(meta[id] && meta[id].x, 0)) +
        '" cy="' + my(num(meta[id] && meta[id].y, 0)) + '" r="2"></circle>';
    });
    html += '<rect class="ds-mini-view" x="' + mx(view.x) + '" y="' + my(view.y) +
      '" width="' + Math.max(2, view.w * scale) + '" height="' + Math.max(2, view.h * scale) +
      '"></rect>';
    svg.innerHTML = html;
  }

  // 小地图点击 → 视口居中跳转（minimap 坐标 → 世界坐标）
  function dsMiniJump(event) {
    const mini = DS.mini;
    const svg = document.querySelector("#ds-minimap svg");
    if (!mini || !svg) return;
    const rect = svg.getBoundingClientRect();
    const px = (event.clientX - rect.left) * (160 / Math.max(1, rect.width));
    const py = (event.clientY - rect.top) * (110 / Math.max(1, rect.height));
    const wx = (px - mini.pad) / mini.scale + mini.minX;
    const wy = (py - mini.pad) / mini.scale + mini.minY;
    const canvas = dsCanvas();
    const cw = (canvas && canvas.clientWidth) || 800;
    const ch = (canvas && canvas.clientHeight) || 480;
    DS.view.panX = cw / 2 - wx * DS.view.zoom;
    DS.view.panY = ch / 2 - wy * DS.view.zoom;
    dsApplyView();
  }

  // 点选：点卡片单选（Shift 加选/切选）；任务 8：点卡片时清除连线选中（两类选中互斥）；
  // 任务 8（P1-8）：任何画布点选退出定义记录模式（两域入口互斥）
  function dsSelectAt(id, shift) {
    DS.linkSel = null;
    dsInspRecordLeave();
    if (shift) {
      if (DS.sel.has(id)) DS.sel.delete(id);
      else DS.sel.add(id);
    } else if (!DS.sel.has(id)) {
      DS.sel = new Set([id]);
    }
    dsPaintSel();
    dsDrawLinks();
  }

  // 右键菜单新建：分组/层入 design.groups，便签入 design.notes（落点=右键世界坐标，8px 吸附）
  function dsAddShape(kind) {
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return designMsg("先载入当前图再新建");
    ensureDesignMeta(dsl);
    const at = DS.menuAt || { x: 40, y: 40 };
    const x = dsSnapValue(num(at.x, 40));
    const y = dsSnapValue(num(at.y, 40));
    if (kind === "note") {
      const notes = dsl.design.notes;
      notes.push({ id: "note." + (notes.length + 1), text: "便签 " + (notes.length + 1), x: x, y: y });
    } else {
      const groups = dsl.design.groups;
      const lane = kind === "lane";
      groups.push({
        id: (lane ? "lane." : "grp.") + (groups.length + 1),
        name: (lane ? "层 " : "分组 ") + (groups.length + 1),
        x: x,
        y: y,
        w: lane ? 1280 : 280,
        h: lane ? 160 : 180,
        kind: lane ? "lane" : "group",
      });
    }
    dsRefreshAll();
  }

  // 拖动分发：pan 平移 / box 框选 / card·note 拖卡 / mini 小地图（统一 pointermove）
  function dsDragMove(event) {
    const drag = DS.drag;
    const canvas = dsCanvas();
    if (!drag || !canvas) return;
    if (drag.mode === "pan") {
      DS.view.panX = drag.panX + (event.clientX - drag.cx);
      DS.view.panY = drag.panY + (event.clientY - drag.cy);
      dsApplyView();
      return;
    }
    if (drag.mode === "mini") {
      dsMiniJump(event);
      return;
    }
    const rect = DS.rect || canvas.getBoundingClientRect();
    const px = event.clientX - rect.left;
    const py = event.clientY - rect.top;
    const world = dsToWorld(px, py);
    dsStatusPos(world);
    if (drag.mode === "box") {
      const box = canvas.querySelector(".ds-box");
      if (box) {
        box.style.left = Math.min(drag.sx, px) + "px";
        box.style.top = Math.min(drag.sy, py) + "px";
        box.style.width = Math.abs(px - drag.sx) + "px";
        box.style.height = Math.abs(py - drag.sy) + "px";
      }
      return;
    }
    if (drag.mode === "link") { // 任务 8：端口拖线预览（虚线路径跟随指针世界坐标）
      const preview = canvas.querySelector(".ds-link-preview");
      if (preview) preview.setAttribute("d", dsLinkPath(drag.from0, world, 0, false));
      return;
    }
    // 卡片/便签拖动：live 更新 left/top；落点 8px 吸附与 design.nodes 写回在 pointerup
    const dx = world.x - drag.world.x;
    const dy = world.y - drag.world.y;
    drag.start.forEach(function (item) {
      if (item.el) {
        item.el.style.left = (item.x + dx) + "px";
        item.el.style.top = (item.y + dy) + "px";
      }
    });
  }

  function dsDragEnd(event) {
    const drag = DS.drag;
    DS.drag = null;
    DS.rect = null;
    const canvas = dsCanvas();
    if (!drag || !canvas) return;
    canvas.classList.remove("ds-grabbing");
    if (drag.mode === "pan" || drag.mode === "mini") {
      dsCommitView();
      return;
    }
    const rect = canvas.getBoundingClientRect();
    const px = event.clientX - rect.left;
    const py = event.clientY - rect.top;
    if (drag.mode === "box") {
      const box = canvas.querySelector(".ds-box");
      if (box) box.parentNode.removeChild(box);
      // 微动 ≤4px 视为点空白：清空选择（按住 Shift 保留）
      if (Math.abs(px - drag.sx) < 4 && Math.abs(py - drag.sy) < 4) {
        if (!drag.shift) {
          DS.sel.clear();
          DS.linkSel = null; // 任务 8：点空白一并清连线选中
          dsInspRecordLeave(); // 任务 8（P1-8）：点空白退出记录模式
          dsPaintSel();
          dsDrawLinks();
        }
        return;
      }
      const a = dsToWorld(Math.min(drag.sx, px), Math.min(drag.sy, py));
      const b = dsToWorld(Math.max(drag.sx, px), Math.max(drag.sy, py));
      const hits = [];
      canvas.querySelectorAll(".ds-card").forEach(function (card) {
        const x0 = card.offsetLeft;
        const y0 = card.offsetTop;
        if (x0 + card.offsetWidth >= a.x && x0 <= b.x &&
            y0 + card.offsetHeight >= a.y && y0 <= b.y) {
          hits.push(String(card.dataset.id));
        }
      });
      if (drag.shift) {
        hits.forEach(function (id) {
          if (DS.sel.has(id)) DS.sel.delete(id);
          else DS.sel.add(id);
        });
      } else {
        DS.sel = new Set(hits);
      }
      DS.linkSel = null; // 任务 8：框选卡片时清除连线选中
      dsInspRecordLeave(); // 任务 8（P1-8）：框选退出记录模式
      dsPaintSel();
      dsDrawLinks();
      return;
    }
    if (drag.mode === "link") { // 任务 8：拖线落点——命中目标卡片建流（out 既有产出流 / ＋ 草稿流），空白取消
      const preview = canvas.querySelector(".ds-link-preview");
      if (preview && preview.parentNode) preview.parentNode.removeChild(preview);
      const drop = document.elementFromPoint(event.clientX, event.clientY);
      const card = drop && drop.closest ? drop.closest(".ds-card") : null;
      if (card) dsConnectLink(String(drag.from), String(card.dataset.id || ""), drag);
      return;
    }
    if (drag.mode === "card" || drag.mode === "note") {
      const world = dsToWorld(px, py);
      const moved = Math.abs(world.x - drag.world.x) > 0.5 || Math.abs(world.y - drag.world.y) > 0.5;
      if (!moved) return; // 点按非拖动：不动 DSL，保留元素供双击
      const dsl = OPS.designDsl;
      if (!dsl || !dsl.design) return;
      const dx = world.x - drag.world.x;
      const dy = world.y - drag.world.y;
      const snap = !!DS.view.snap;
      const uiLedger = drag.mode === "card" ? {} : null; // 界面统一体：落点入引擎账本
      dsPushUndo("拖动写回"); // 任务 10a：一次拖动结束写回前压一条快照（多卡多便签合并为一条）
      drag.start.forEach(function (item) {
        let nx = item.x + dx;
        let ny = item.y + dy;
        if (snap) {
          nx = dsSnapValue(nx);
          ny = dsSnapValue(ny);
        }
        if (drag.mode === "card") {
          const meta = dsl.design.nodes; // 拖动落点写回 design.nodes[id].x/y
          if (!meta[item.id]) meta[item.id] = { x: Math.round(nx), y: Math.round(ny) };
          else {
            meta[item.id].x = Math.round(nx);
            meta[item.id].y = Math.round(ny);
          }
          uiLedger[item.id] = { x: Math.round(nx), y: Math.round(ny) }; // 界面统一体：同源落点入账
        } else {
          const note = (dsl.design.notes || []).find(function (n) { return String(n.id) === item.id; });
          if (note) {
            note.x = Math.round(nx);
            note.y = Math.round(ny);
          }
        }
      });
      if (uiLedger && Object.keys(uiLedger).length) { // view.layout → ui.command（无该流/无界面体静默）
        postJSON("/api/event", {
          stream: "ui.command",
          kind: "view.layout",
          payload: { cards: uiLedger },
        }).catch(function () {});
      }
      dsRefreshAll(); // 结构变化 → 刷新 #design-json 文本＋树/卡片/小地图重绘
    }
  }

  // 画布事件绑定：集中一处，loadDesign/setMode 后幂等调用（DS.bound 标记防重复绑定）
  function dsBindCanvas() {
    if (DS.bound) return;
    const canvas = dsCanvas();
    const nodes = canvas && canvas.querySelector(".ds-nodes");
    if (!canvas || !nodes) return;
    DS.bound = true;

    // 滚轮缩放：指针为锚、钳制 5%–400%（0.05/4）；pan' = mouse - world × zoom'
    canvas.addEventListener("wheel", function (event) {
      if (!event.deltaY) return;
      event.preventDefault();
      const rect = canvas.getBoundingClientRect();
      const sx = event.clientX - rect.left;
      const sy = event.clientY - rect.top;
      const oldZoom = DS.view.zoom;
      const zoom = clamp(oldZoom * Math.exp(-event.deltaY * 0.0016), 0.05, 4);
      if (zoom === oldZoom) return;
      const world = dsToWorld(sx, sy);
      DS.view.zoom = zoom;
      DS.view.panX = sx - world.x * zoom;
      DS.view.panY = sy - world.y * zoom;
      dsApplyView();
      dsViewCommitSoon();
    }, { passive: false });

    // 任务 8：连线层事件——点击 .ds-link-hit 透明命中层选中连线（状态栏显示流名）；
    // 右键命中层弹 #ds-edge-menu 删除菜单。两处均先于画布 pointerdown/contextmenu 冒泡拦截
    // （不落入框选/空白菜单）；连线与卡片选中互斥（dsSelectAt 反向清除 DS.linkSel）
    const linksSvg = canvas.querySelector(".ds-links");
    if (linksSvg) {
      linksSvg.addEventListener("pointerdown", function (event) {
        if (event.button !== 0) return;
        const hit = event.target.closest ? event.target.closest(".ds-link-hit") : null;
        if (!hit) return;
        event.preventDefault();
        event.stopPropagation();
        DS.sel.clear();
        DS.linkSel = {
          from: String(hit.dataset.from),
          to: String(hit.dataset.to),
          stream: String(hit.dataset.stream),
        };
        dsPaintSel();
        dsDrawLinks();
      });
      linksSvg.addEventListener("contextmenu", function (event) {
        const hit = event.target.closest ? event.target.closest(".ds-link-hit") : null;
        if (!hit) return;
        event.preventDefault();
        event.stopPropagation();
        DS.edgeMenu = {
          from: String(hit.dataset.from),
          to: String(hit.dataset.to),
          stream: String(hit.dataset.stream),
        };
        const rect = canvas.getBoundingClientRect();
        const edgeMenu = document.getElementById("ds-edge-menu");
        if (!edgeMenu) return;
        edgeMenu.style.left = Math.max(4, Math.min(event.clientX - rect.left, canvas.clientWidth - 140)) + "px";
        edgeMenu.style.top = Math.max(4, Math.min(event.clientY - rect.top, canvas.clientHeight - 60)) + "px";
        edgeMenu.classList.remove("hidden");
      });
    }

    // 画布点按：中键或空格平移（优先）、点卡片体单选、空白左键框选
    canvas.addEventListener("pointerdown", function (event) {
      if (event.button === 1 || (DS.space && event.button === 0)) {
        event.preventDefault();
        canvas.classList.add("ds-grabbing");
        DS.drag = { mode: "pan", cx: event.clientX, cy: event.clientY, panX: DS.view.panX, panY: DS.view.panY };
        return;
      }
      if (event.button !== 0) return;
      const target = event.target;
      const card = target.closest ? target.closest(".ds-card") : null;
      if (card) {
        if (!target.closest(".ds-head")) dsSelectAt(String(card.dataset.id), event.shiftKey);
        return;
      }
      if (target.closest && (target.closest(".ds-note") || target.closest(".ds-tools") ||
          target.closest("#ds-minimap") || target.closest("#ds-menu") ||
          target.closest("#ds-edge-menu") || target.closest("#ds-lib-menu") ||
          target.closest(".ds-fix-cycle"))) return; // 任务 8/9：边菜单/类型弹层/环横幅不落入框选
      DS.rect = canvas.getBoundingClientRect();
      const sx = event.clientX - DS.rect.left;
      const sy = event.clientY - DS.rect.top;
      dsStatusPos(dsToWorld(sx, sy));
      DS.drag = { mode: "box", sx: sx, sy: sy, shift: event.shiftKey };
      let box = canvas.querySelector(".ds-box");
      if (!box) {
        box = document.createElement("div");
        box.className = "ds-box";
        canvas.appendChild(box);
      }
      box.style.left = sx + "px";
      box.style.top = sy + "px";
      box.style.width = "0px";
      box.style.height = "0px";
    });

    // 卡片标题条拖动（多选=整组平移）＋便签拖动；截断冒泡不落入画布框选；空格平移优先放行
    nodes.addEventListener("pointerdown", function (event) {
      if (event.button !== 0 || DS.space) return;
      const target = event.target;
      // 任务 8：out 既有产出端口/「＋」新流端口按下 → 拖线建流（截断冒泡不落入点选/框选；
      // in 端口不拦截，保留原点选行为）
      const port = target.closest ? target.closest("[data-port]") : null;
      if (port && (port.dataset.port === "out" || port.dataset.port === "new")) {
        event.stopPropagation();
        dsStartLink(port, event);
        return;
      }
      const head = target.closest ? target.closest(".ds-head") : null;
      const note = target.closest ? target.closest(".ds-note") : null;
      if (!head && !note) return;
      event.stopPropagation();
      dsSyncFromText();
      DS.rect = canvas.getBoundingClientRect();
      const world = dsToWorld(event.clientX - DS.rect.left, event.clientY - DS.rect.top);
      if (head) {
        const card = head.closest(".ds-card");
        const id = String(card && card.dataset.id || "");
        if (!id) return;
        dsSelectAt(id, event.shiftKey);
        if (!DS.sel.has(id)) return;
        const meta = (OPS.designDsl && OPS.designDsl.design && OPS.designDsl.design.nodes) || {};
        DS.drag = {
          mode: "card",
          world: world,
          start: Array.from(DS.sel).map(function (selId) {
            return {
              id: selId,
              el: nodes.querySelector('.ds-card[data-id="' + selId + '"]'),
              x: num(meta[selId] && meta[selId].x, 0),
              y: num(meta[selId] && meta[selId].y, 0),
            };
          }),
        };
        return;
      }
      const noteId = String(note.dataset.id || "");
      const notes = (OPS.designDsl && OPS.designDsl.design && OPS.designDsl.design.notes) || [];
      const noteItem = notes.find(function (n) { return String(n.id) === noteId; }) || {};
      DS.drag = {
        mode: "note",
        world: world,
        start: [{ id: noteId, el: note, x: num(noteItem.x, 0), y: num(noteItem.y, 0) }],
      };
    });

    // 双击：卡片折叠/展开子体区（design.nodes[id].fold 翻转写回）；便签编辑文本（prompt）
    canvas.addEventListener("dblclick", function (event) {
      const target = event.target;
      const card = target.closest ? target.closest(".ds-card") : null;
      const note = target.closest ? target.closest(".ds-note") : null;
      if (!card && !note) return;
      dsSyncFromText();
      const dsl = OPS.designDsl;
      if (!dsl || typeof dsl !== "object") return;
      if (card) {
        ensureDesignMeta(dsl);
        const id = String(card.dataset.id || "");
        const body = (dsl.bodies || []).find(function (b) { return String(b.id) === id; });
        const meta = dsl.design.nodes;
        if (!meta[id]) meta[id] = { x: 0, y: 0 };
        dsPushUndo("折叠切换 " + id); // 任务 10a：折叠态变更前压撤销栈
        meta[id].fold = !dsCardFold(body, meta[id]);
        dsRefreshAll();
        return;
      }
      const id = String(note.dataset.id || "");
      const item = ((dsl.design && dsl.design.notes) || []).find(function (n) { return String(n.id) === id; });
      if (!item) return;
      const text = window.prompt("编辑便签文本", item.text || "");
      if (text === null) return;
      dsPushUndo("便签编辑 " + id); // 任务 10a：便签文本变更前压撤销栈
      item.text = text;
      dsRefreshAll();
    });

    // 空白右键菜单（#ds-menu）：新建统一体/事件/流/函数/分组/层/便签
    canvas.addEventListener("contextmenu", function (event) {
      const target = event.target;
      if (target.closest && (target.closest(".ds-card") || target.closest(".ds-note") ||
          target.closest("#ds-minimap") || target.closest(".ds-tools") ||
          target.closest("#ds-edge-menu") || target.closest("#ds-lib-menu") ||
          target.closest(".ds-fix-cycle"))) return; // 任务 8/9：边菜单/类型弹层/环横幅不弹空白菜单
      event.preventDefault();
      const rect = canvas.getBoundingClientRect();
      const sx = event.clientX - rect.left;
      const sy = event.clientY - rect.top;
      DS.menuAt = dsToWorld(sx, sy);
      const menu = document.getElementById("ds-menu");
      if (!menu) return;
      menu.style.left = Math.max(4, Math.min(sx, canvas.clientWidth - 150)) + "px";
      menu.style.top = Math.max(4, Math.min(sy, canvas.clientHeight - 220)) + "px";
      menu.classList.remove("hidden");
    });

    // 悬停状态栏：指针世界坐标实时
    canvas.addEventListener("pointermove", function (event) {
      if (DS.drag) return;
      const rect = canvas.getBoundingClientRect();
      dsStatusPos(dsToWorld(event.clientX - rect.left, event.clientY - rect.top));
    });
    canvas.addEventListener("pointerleave", function () {
      if (!DS.drag) dsStatusPos(null);
    });

    // 网格/吸附开关（design.view.grid / design.view.snap；任务 5.5：本地纯视图写回，
    // design.view 随下一次 set_model 提交落账，不单独触发渲染态拉取）
    const gridBtn = document.getElementById("ds-grid-t");
    if (gridBtn) gridBtn.addEventListener("click", function () {
      dsSyncFromText();
      DS.view.grid = !DS.view.grid;
      gridBtn.classList.toggle("on", DS.view.grid);
      dsApplyView();
      dsCommitView(); // 任务 5.5：纯视图变更只写本地工作副本（随下次提交持久化）
    });
    const snapBtn = document.getElementById("ds-snap-t");
    if (snapBtn) snapBtn.addEventListener("click", function () {
      dsSyncFromText();
      DS.view.snap = !DS.view.snap;
      snapBtn.classList.toggle("on", DS.view.snap);
      dsCommitView(); // 任务 5.5：纯视图变更只写本地工作副本（随下次提交持久化）
    });

    // 小地图：点击/拖拽移动视口（视口居中跳转）
    const miniSvg = document.querySelector("#ds-minimap svg");
    if (miniSvg) miniSvg.addEventListener("pointerdown", function (event) {
      event.preventDefault();
      event.stopPropagation();
      DS.drag = { mode: "mini" };
      dsMiniJump(event);
    });

    // 右键菜单点击（任务 9 全接线）：分组/层/便签=右键落点新建；统一体=类型选择弹层
    // （#ds-lib-menu，落点=右键世界坐标）；事件=design.events 登记；流=草稿契约；函数=只读提示
    const menu = document.getElementById("ds-menu");
    if (menu) menu.addEventListener("click", function (event) {
      const btn = event.target.closest ? event.target.closest("[data-ds-new]") : null;
      if (!btn) return;
      menu.classList.add("hidden");
      const kind = String(btn.dataset.dsNew);
      if (kind === "group" || kind === "lane" || kind === "note") {
        dsSyncFromText();
        dsAddShape(kind);
      } else if (kind === "body") { // 任务 9：类型选择弹层（搜索＋目录列表；选中建体）
        dsOpenTypePicker();
      } else if (kind === "event") { // 任务 9：design.events[kind] 登记
        dsAddEventKind();
      } else if (kind === "stream") { // 任务 9：流契约草稿（key=subject/FIFO/Bounded/Snapshot/64）
        dsAddStreamContract();
      } else if (kind === "fn") { // 任务 9：函数区只读——展开＋提示（formulas/ 封存）
        dsExpandFormulas();
      }
    });

    // 任务 8：连线右键菜单——删除连线（to 体 subscribe 移除该流引用；无订阅草稿连带清契约与产出）
    const edgeMenuEl = document.getElementById("ds-edge-menu");
    if (edgeMenuEl) edgeMenuEl.addEventListener("click", function (event) {
      const btn = event.target.closest ? event.target.closest("[data-ds-edge-del]") : null;
      if (!btn) return;
      edgeMenuEl.classList.add("hidden");
      dsDeleteLink(DS.edgeMenu);
      DS.edgeMenu = null;
    });

    // 全局拖动分发（pointermove/up/cancel）＋菜单外点按收起＋视口变化联动
    document.addEventListener("pointermove", dsDragMove);
    document.addEventListener("pointerup", dsDragEnd);
    document.addEventListener("pointercancel", dsDragEnd);
    document.addEventListener("pointerdown", function (event) {
      // 任务 8/9：#ds-edge-menu/#ds-menu/#ds-lib-menu 一并外点收起
      ["ds-menu", "ds-edge-menu", "ds-lib-menu"].forEach(function (menuId) {
        const menuEl = document.getElementById(menuId);
        if (menuEl && !menuEl.classList.contains("hidden") &&
            !(event.target.closest && event.target.closest("#" + menuId))) {
          menuEl.classList.add("hidden");
        }
      });
    });
    window.addEventListener("resize", dsDrawMinimap);
  }

  // 空格平移（按住 → cursor:grab）：本文件先于 app.js 加载，此监听先行注册——
  // 设计层内拦截空格（stopImmediatePropagation），不再触发 app.js 的空格暂停切换；
  // 输入框聚焦时不劫持；其他模式照旧放行。中键平移无键盘参与，不受影响。
  document.addEventListener("keydown", function (event) {
    if ((event.key !== " " && event.code !== "Space") || !DS.bound) return;
    if (!document.body.classList.contains("ds-on")) return;
    const target = event.target;
    if (target && target.closest && target.closest("input, textarea, select, [contenteditable]")) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    DS.space = true;
    dsApplyView();
  });
  document.addEventListener("keyup", function (event) {
    if (event.key !== " " && event.code !== "Space") return;
    DS.space = false;
    dsApplyView();
  });

  /* ---------- v2.0 任务 8：连线系统 + 环高亮 + 布局（派生连线渲染/拖线建流/一键插延迟/布局 1–5/快捷键；纯事件驱动） ---------- */

  const DS_SVG = "http://www.w3.org/2000/svg"; // SVG 命名空间（连线 path/text 创建）
  const DS_DRAFT = "ds.draft."; // 草稿流名前缀（删除连线连带清契约/产出仅限此前缀，保守清理）

  // 派生连线模型（唯一真相 = OPS.designDsl 的 produce/subscribe 声明）：
  // 每条流 s 上 producers × subscribers 逐对成边 {from,to,stream}（同体自环允许）；
  // 无 producer 的订阅（timer.ticks 等外部源）只画端口圆点不成边；composite 只按其声明记边
  function dsDerivedLinks() {
    const dsl = OPS.designDsl || {};
    const bodies = (dsl.bodies || []).filter(function (b) { return b && b.id; });
    const links = [];
    bodies.forEach(function (from) {
      ((from.produce) || []).forEach(function (stream) {
        const name = String(stream);
        bodies.forEach(function (to) {
          if (((to.subscribe) || []).indexOf(name) >= 0) {
            links.push({ from: String(from.id), to: String(to.id), stream: name });
          }
        });
      });
    });
    return links;
  }

  // 流契约查询（streams[] 按名匹配）
  function dsStreamSpec(name) {
    const dsl = OPS.designDsl || {};
    return (((dsl.streams) || []).find(function (s) {
      return s && String(s.name) === String(name);
    })) || null;
  }

  // 流契约摘要（端口 title）：订阅/产出 + 流名 + 契约（order/buffer/semantics/capacity/schema）；
  // 未声明契约的流提示「未声明流契约」
  function dsStreamTitle(name, dir) {
    const spec = dsStreamSpec(name);
    const head = (dir === "in" ? "订阅 " : "产出 ") + String(name);
    if (!spec) return head + "（未声明流契约）";
    return head + " · " + String(spec.order || "FIFO") + " / " + String(spec.buffer || "Bounded") +
      " · " + String(spec.semantics || "Snapshot") + " · cap " + String(spec.capacity || 64) +
      " · schema: " + ((((spec.schema) || []).join(", ")) || "—");
  }

  // 连线默认色板（固定 10 色）；确定性分配：semantics/schema 长度哈希；
  // design.links[流名] 预留颜色覆盖键位（本批只留键位，可后配）
  const DS_LINK_PALETTE = ["#4da3ff", "#39c5a3", "#e8b93e", "#c58af9", "#ff8a5c",
    "#5cd6ff", "#a3e05c", "#ff6b81", "#9aa7ff", "#ffd166"];

  function dsLinkColor(stream) {
    const dsl = OPS.designDsl || {};
    const overrides = (dsl.design && dsl.design.links) || {};
    if (overrides[stream]) return String(overrides[stream]); // design.links 颜色覆盖键位（预留）
    const spec = dsStreamSpec(stream) || {};
    const idx = (String(spec.semantics || "Snapshot").length * 3 +
      ((spec.schema || []).length * 7 + String(stream).length)) % DS_LINK_PALETTE.length;
    return DS_LINK_PALETTE[idx];
  }

  // CSS 属性选择器转义（id/流名含引号反斜杠时）
  function dsCssEsc(value) {
    return String(value).replace(/(["\\])/g, "\\$1");
  }

  // 端口圆点世界坐标：卡片右缘（out）/左缘（in）；y 取端口行 DOM offsetTop（相对卡片），
  // 端口未渲染或隐藏时回落卡片垂直中线
  function dsPortWorld(id, side, stream) {
    const dsl = OPS.designDsl || {};
    const nodes = (dsl.design && dsl.design.nodes) || {};
    const base = nodes[id] || {};
    const canvas = dsCanvas();
    const card = canvas && canvas.querySelector('.ds-nodes .ds-card[data-id="' + dsCssEsc(id) + '"]');
    let y = num(base.y, 0) + 24;
    if (card) {
      const port = card.querySelector((side === "out" ? ".ds-port-out" : ".ds-port-in") +
        ' i[data-stream="' + dsCssEsc(stream) + '"]');
      y = num(base.y, 0) + (port ? port.offsetTop + 7 : Math.round(card.offsetHeight / 2));
    }
    const x = side === "out"
      ? num(base.x, 0) + ((card && card.offsetWidth) || 170)
      : num(base.x, 0);
    return { x: x, y: y };
  }

  // 三次贝塞尔连线：起点=from 卡右侧端口、终点=to 卡左侧端口；控制点水平外伸
  // dx=max(40,|Δx|×0.45)；同对卡片多边控制点垂直错开（stagger ±16/边）；自环边控制点右凸成回环
  function dsLinkPath(p1, p2, stagger, selfLoop) {
    const r = function (v) { return Math.round(v); };
    if (selfLoop) {
      const bulge = Math.max(90, 40 + stagger);
      return "M " + r(p1.x) + " " + r(p1.y) + " C " + r(p1.x + bulge) + " " + r(p1.y - 40) +
        ", " + r(p2.x + bulge) + " " + r(p2.y + 40) + ", " + r(p2.x) + " " + r(p2.y);
    }
    const dx = Math.max(40, Math.abs(p2.x - p1.x) * 0.45);
    return "M " + r(p1.x) + " " + r(p1.y) + " C " + r(p1.x + dx) + " " + r(p1.y + stagger) +
      ", " + r(p2.x - dx) + " " + r(p2.y + stagger) + ", " + r(p2.x) + " " + r(p2.y);
  }

  // 贝塞尔 t=0.5 中点（流名标签定位）：B(0.5) = (p1 + 3·c1 + 3·c2 + p2) / 8
  function dsLinkMid(p1, p2, stagger, selfLoop) {
    if (selfLoop) {
      const bulge = Math.max(90, 40 + stagger);
      return { x: (p1.x + p2.x) / 2 + bulge * 0.75, y: (p1.y + p2.y) / 2 };
    }
    const dx = Math.max(40, Math.abs(p2.x - p1.x) * 0.45);
    const c1x = p1.x + dx;
    const c1y = p1.y + stagger;
    const c2x = p2.x - dx;
    const c2y = p2.y + stagger;
    return {
      x: (p1.x + 3 * c1x + 3 * c2x + p2.x) / 8,
      y: (p1.y + 3 * c1y + 3 * c2y + p2.y) / 8,
    };
  }

  // validate 结果 → 环分类状态（DS.cycle）：非延迟环成员边集（.ds-link-cycle 红虚线）＋
  // 成员体集（.ds-card-cycle 描边）、延迟环成员边集（.ds-link-delayed 琥珀虚线）、
  // lint error 涉流边（.ds-link-bad 红实线，title=规则原因）；
  // 非延迟环 N>0 时显示画布顶部 #ds-fix-cycle 横幅（「检测到反馈环（N）」）
  function dsApplyCycleState(res) {
    const edgeKey = function (edge) {
      return String(edge && edge.from) + "|" + String(edge && edge.to) + "|" + String(edge && edge.stream);
    };
    const edges = new Set();
    const delayed = new Set();
    const bodies = new Set();
    let pending = 0;
    ((((res && res.cycles) || []))).forEach(function (cycle) {
      (((cycle && cycle.edges) || [])).forEach(function (edge) {
        (cycle && cycle.delayed ? delayed : edges).add(edgeKey(edge));
      });
      (((cycle && cycle.bodies) || [])).forEach(function (id) { bodies.add(String(id)); });
      if (cycle && !cycle.delayed) pending += 1;
    });
    const bad = new Map(); // 流 → lint error 原因（首条）
    ((((res && res.lint && res.lint.issues) || []))).forEach(function (item) {
      const stream = String((item && item.stream) || "");
      if (!item || !stream || String(item.level) !== "error" || bad.has(stream)) return;
      bad.set(stream, String(item.message || item.rule || "lint error"));
    });
    DS.cycle = { edges: edges, delayed: delayed, bodies: bodies, bad: bad, pending: pending };
    const banner = document.getElementById("ds-fix-cycle");
    if (banner) {
      banner.classList.toggle("hidden", pending === 0);
      const n = document.getElementById("ds-cycle-n");
      if (n) n.textContent = "检测到反馈环（" + pending + "）";
    }
  }

  // 连线渲染（全量重建，性能基线 91 卡可接受；简单优先）：svg.ds-links 内层 g 沿用任务 7
  // translate(pan)+scale(zoom) 变换约定；每边三层——.ds-link-hit 透明宽描边命中层
  // （pointer-events:stroke，title=连线摘要）＋可见 .ds-link 路径（pointer-events:none，
  // 环/延迟/lint-error/选中类叠加，CSS 覆盖行内 stroke 着色）＋流名 <text> 标签（贝塞尔中点）
  function dsDrawLinks() {
    const canvas = dsCanvas();
    const svg = canvas && canvas.querySelector(".ds-links");
    if (!svg) return;
    let g = svg.querySelector("g");
    if (!g) {
      g = document.createElementNS(DS_SVG, "g");
      svg.appendChild(g);
    }
    const links = dsDerivedLinks();
    DS.links = links;
    while (g.firstChild) g.removeChild(g.firstChild);
    const cycle = DS.cycle || { edges: new Set(), delayed: new Set(), bodies: new Set(), bad: new Map(), pending: 0 };
    const pairTotal = new Map();
    links.forEach(function (edge) {
      const pair = edge.from + "→" + edge.to;
      pairTotal.set(pair, (pairTotal.get(pair) || 0) + 1);
    });
    const pairSeen = new Map();
    links.forEach(function (edge) {
      const pair = edge.from + "→" + edge.to;
      const idx = pairSeen.get(pair) || 0;
      pairSeen.set(pair, idx + 1);
      const stagger = (idx - ((pairTotal.get(pair) || 1) - 1) / 2) * 16; // 同对卡片多边垂直错开
      const selfLoop = edge.from === edge.to;
      const p1 = dsPortWorld(edge.from, "out", edge.stream);
      const p2 = dsPortWorld(edge.to, "in", edge.stream);
      const d = dsLinkPath(p1, p2, stagger, selfLoop);
      const key = edge.from + "|" + edge.to + "|" + edge.stream;
      const badReason = cycle.bad.get(edge.stream) || "";
      const selected = !!DS.linkSel && DS.linkSel.from === edge.from &&
        DS.linkSel.to === edge.to && DS.linkSel.stream === edge.stream;
      let cls = "ds-link";
      if (cycle.edges.has(key)) cls += " ds-link-cycle"; // 非延迟环成员边：红虚线
      if (cycle.delayed.has(key)) cls += " ds-link-delayed"; // 延迟环成员边：琥珀虚线
      if (badReason) cls += " ds-link-bad"; // 涉流 lint error：红实线加粗
      if (selected) cls += " ds-link-sel"; // 选中：描边加粗
      const hit = document.createElementNS(DS_SVG, "path");
      hit.setAttribute("d", d);
      hit.setAttribute("class", "ds-link-hit");
      hit.dataset.from = edge.from;
      hit.dataset.to = edge.to;
      hit.dataset.stream = edge.stream;
      const tip = document.createElementNS(DS_SVG, "title");
      tip.textContent = (badReason ? "lint error：" + badReason + " · " : "") +
        "流 " + edge.stream + "：" + edge.from + " → " + edge.to;
      hit.appendChild(tip);
      const path = document.createElementNS(DS_SVG, "path");
      path.setAttribute("d", d);
      path.setAttribute("class", cls);
      path.setAttribute("stroke", dsLinkColor(edge.stream)); // 默认色板/design.links 覆盖（环/选中类可覆盖）
      const mid = dsLinkMid(p1, p2, stagger, selfLoop);
      const label = document.createElementNS(DS_SVG, "text");
      label.setAttribute("x", Math.round(mid.x));
      label.setAttribute("y", Math.round(mid.y));
      label.setAttribute("class", "ds-link-label");
      label.textContent = edge.stream;
      g.appendChild(hit);
      g.appendChild(path);
      g.appendChild(label);
    });
    if (DS.observe && DS.obsRates) { // 任务 12：观测开着时连线重绘后按缓存流速补画 .ds-link-rate 标签
      dsObservePaintRates(DS.obsRates);
    }
  }

  // 端口拖线启动：同步文本框 → 捕获源端口世界坐标（from0）→ 建虚线预览 .ds-link-preview
  // （pointer-events:none 不挡落点命中）；kind=out 既有产出流 / new 草稿流；DS.drag.mode="link"
  function dsStartLink(port) {
    const card = port.closest(".ds-card");
    const id = String(card && card.dataset.id || "");
    const kind = String(port.dataset.port || "");
    if (!id || (kind !== "out" && kind !== "new")) return;
    dsSyncFromText();
    const canvas = dsCanvas();
    const svg = canvas && canvas.querySelector(".ds-links");
    if (!svg) return;
    const nodes = ((OPS.designDsl || {}).design || {}).nodes || {};
    const base = nodes[id] || {};
    let from0;
    if (kind === "out") {
      from0 = dsPortWorld(id, "out", String(port.dataset.stream || ""));
    } else { // ＋ 新流端口：卡片右缘、端口行高度
      from0 = {
        x: num(base.x, 0) + ((card.offsetWidth) || 170),
        y: num(base.y, 0) + ((port.offsetTop) || 24) + 7,
      };
    }
    DS.rect = canvas.getBoundingClientRect();
    DS.drag = {
      mode: "link",
      from: id,
      kind: kind,
      stream: kind === "out" ? String(port.dataset.stream || "") : null,
      from0: from0,
    };
    let g = svg.querySelector("g");
    if (!g) {
      g = document.createElementNS(DS_SVG, "g");
      svg.appendChild(g);
    }
    let preview = g.querySelector(".ds-link-preview");
    if (!preview) {
      preview = document.createElementNS(DS_SVG, "path");
      preview.setAttribute("class", "ds-link-preview");
      g.appendChild(preview);
    }
    preview.setAttribute("d", dsLinkPath(from0, from0, 0, false));
  }

  // 流名占用检查：streams 契约名 ∪ 各体 produce/subscribe 引用（草稿流名/延迟流名去重）
  function dsStreamTaken(dsl, name) {
    if (((dsl.streams) || []).some(function (s) { return s && String(s.name) === String(name); })) return true;
    return (dsl.bodies || []).some(function (b) {
      return b && (((b.produce) || []).indexOf(name) >= 0 || ((b.subscribe) || []).indexOf(name) >= 0);
    });
  }

  // 拖线落点建流：源=out 既有产出流 → 目标体 subscribe += 该流；源=「＋」新流端口 →
  // 草稿流名（DS_DRAFT 前缀 + "<from>.out<n>" 去重）＋ from.produce += 流 ＋ to.subscribe += 流 ＋
  // streams 草稿契约 {schema:[], key:"subject", order:"FIFO", buffer:"Bounded",
  // semantics:"Snapshot", capacity:64}（字段名照 config/graph.py 流契约解析；schema 并集留待资源库
  // 任务按两端体推导，本批空 schema 可后改）；建流后 dsRefreshAll ＋ 自动 dsValidate（画布即时反馈）；
  // 目标已订阅该流则提示不重复添加
  function dsConnectLink(fromId, toId, drag) {
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return designMsg("先载入当前图再连线");
    if (String(fromId) === String(toId)) return; // 拖回自身卡片：取消
    const bodies = dsl.bodies || [];
    const from = bodies.find(function (b) { return b && String(b.id) === String(fromId); });
    const to = bodies.find(function (b) { return b && String(b.id) === String(toId); });
    if (!from || !to) return designMsg("连线目标不是顶层统一体");
    let stream = drag.kind === "out" ? String(drag.stream || "") : "";
    let pushed = false; // 任务 10a：草稿流分支先压栈、out 既有流分支后压栈（恰一条快照/次连线）
    if (!stream) { // ＋ 新流端口：生成草稿流名＋草稿契约（schema 可后改）
      let n = 1;
      do {
        stream = DS_DRAFT + fromId + ".out" + n;
        n += 1;
      } while (dsStreamTaken(dsl, stream));
      dsPushUndo("连线 " + fromId + " → " + toId); // 任务 10a：草稿流契约与产出前压撤销栈
      pushed = true;
      from.produce = (from.produce || []).concat([stream]);
      (dsl.streams = dsl.streams || []).push({
        name: stream,
        schema: [],
        key: "subject",
        order: "FIFO",
        buffer: "Bounded",
        semantics: "Snapshot",
        capacity: 64,
      });
    }
    if (((to.subscribe) || []).indexOf(stream) >= 0) {
      designMsg("目标已订阅该流：" + stream + "（" + fromId + " → " + toId + "）");
      return;
    }
    if (!pushed) dsPushUndo("连线 " + fromId + " → " + toId); // 任务 10a：out 既有流连线前压撤销栈
    to.subscribe = (to.subscribe || []).concat([stream]);
    designMsg("已建连线：" + fromId + " → " + toId + "（流 " + stream + "）");
    dsRefreshAll();
    dsValidate(); // 自动校验：画布即时反馈（连线/环/lint 着色）
  }

  // 删除连线（#ds-edge-menu 右键菜单）：移除 to 体 subscribe 中该流引用；若该流因此已无任何
  // 订阅者且为草稿前缀流（保守：仅当流名以 DS_DRAFT 开头，本会话拖线所建），连带删 streams 契约
  // 与各体产出引用（防悬空 produce 编译失败）；非草稿流只删订阅引用不动契约
  function dsDeleteLink(edge) {
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object" || !edge) return;
    dsSyncFromText();
    const stream = String(edge.stream || "");
    dsPushUndo("删除连线 " + edge.from + " → " + edge.to); // 任务 10a：订阅引用/草稿契约清理前压撤销栈
    const to = (dsl.bodies || []).find(function (b) { return b && String(b.id) === String(edge.to); });
    if (to && ((to.subscribe) || []).indexOf(stream) >= 0) {
      to.subscribe = (to.subscribe || []).filter(function (name) { return String(name) !== stream; });
    }
    const stillSubscribed = (dsl.bodies || []).some(function (b) {
      return b && ((b.subscribe) || []).some(function (name) { return String(name) === stream; });
    });
    if (!stillSubscribed && stream.indexOf(DS_DRAFT) === 0) { // 草稿流无订阅者：契约与产出引用一并清理
      dsl.streams = (dsl.streams || []).filter(function (s) { return !(s && String(s.name) === stream); });
      (dsl.bodies || []).forEach(function (b) {
        if (b && ((b.produce) || []).indexOf(stream) >= 0) {
          b.produce = (b.produce || []).filter(function (name) { return String(name) !== stream; });
        }
      });
      designMsg("已删除连线 " + edge.from + " → " + edge.to + "（草稿流 " + stream + " 无订阅者，契约与产出引用一并清理）");
    } else {
      designMsg("已删除连线 " + edge.from + " → " + edge.to + "（流 " + stream + "）");
    }
    if (DS.linkSel && DS.linkSel.from === String(edge.from) && DS.linkSel.to === String(edge.to) &&
        DS.linkSel.stream === stream) DS.linkSel = null;
    dsRefreshAll();
    dsValidate(); // 自动校验：画布即时反馈
  }

  // 一键插入延迟统一体（#ds-fix-cycle 横幅按钮）：取首个非延迟环的首条边（确定性——
  // 环按 bodies 字典序由后端排定，此处再按 from 排边），边 from=A、to=B、stream=s：
  // 新建 delay 体 {id:"<A>.delay<去重n>", type:"delay", label:"环延迟", subscribe:[s],
  // produce:[s2], params:{frames:1}}（s2 = "<s>.delay<去重m>" 草稿流名，streams += s2 契约
  // =抄 s 契约改名）；把环内订阅 s 的体（至少 B）的 subscribe 中 s 替换为 s2——
  // 只替换环成员，非环订阅者保持 s 不受影响；新卡坐标=AB 中点向下偏移；
  // dsRefreshAll ＋ 自动 dsValidate 复验（环转延迟=琥珀虚线、横幅消失）
  function dsFixCycle() {
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return designMsg("先载入当前图再修复");
    dsSyncFromText();
    const cycles = (((DS.validate && DS.validate.cycles) || [])).filter(function (c) { return c && !c.delayed; });
    if (!cycles.length) return designMsg("当前校验结果中没有非延迟反馈环（先校验）");
    const cycle = cycles[0]; // 首个非延迟环
    const edges = ((cycle.edges) || []).slice().sort(function (a, b) {
      return String(a.from) < String(b.from) ? -1 : (String(a.from) > String(b.from) ? 1 :
        (String(a.to) < String(b.to) ? -1 : 1));
    });
    const edge = edges[0]; // 环上首边（确定性）
    if (!edge) return designMsg("环上无边可断");
    const A = String(edge.from);
    const B = String(edge.to);
    const s = String(edge.stream);
    dsPushUndo("环插延迟 " + A + " → " + B); // 任务 10a：延迟体/流契约/订阅重接改造前压撤销栈
    const bodies = dsl.bodies = dsl.bodies || [];
    let n = 1;
    while (bodies.some(function (b) { return b && String(b.id) === A + ".delay" + n; })) n += 1;
    const delayId = A + ".delay" + n;
    let m = 0;
    let s2 = s + ".delay";
    while (dsStreamTaken(dsl, s2)) {
      m += 1;
      s2 = s + ".delay" + m;
    }
    const spec = dsStreamSpec(s) || {};
    (dsl.streams = dsl.streams || []).push({ // s2 契约 = 抄 s 契约改名（未声明回落缺省）
      name: s2,
      schema: ((spec.schema) || []).slice(),
      key: spec.key || "subject",
      order: spec.order || "FIFO",
      buffer: spec.buffer || "Bounded",
      semantics: spec.semantics || "Snapshot",
      capacity: spec.capacity || 64,
    });
    bodies.push({
      id: delayId,
      type: "delay",
      label: "环延迟",
      subscribe: [s],
      produce: [s2],
      params: { frames: 1 },
    });
    const members = new Set(((cycle.bodies) || []).map(String));
    bodies.forEach(function (body) { // 只重接环内订阅者；非环订阅者保持 s
      if (!body || !members.has(String(body.id))) return;
      if (((body.subscribe) || []).indexOf(s) >= 0) {
        body.subscribe = (body.subscribe || []).map(function (name) {
          return String(name) === s ? s2 : name;
        });
      }
    });
    ensureDesignMeta(dsl);
    const nodes = dsl.design.nodes;
    const na = nodes[A] || {};
    const nb = nodes[B] || {};
    nodes[delayId] = { // 新卡坐标 = AB 中点向下偏移
      x: Math.round((num(na.x, 0) + num(nb.x, 0)) / 2),
      y: Math.round((num(na.y, 0) + num(nb.y, 0)) / 2) + 120,
    };
    designMsg("已在 " + A + " → " + B + "（" + s + "）插入延迟统一体 " + delayId +
      "，环内订阅改接 " + s2 + "（非环订阅者保持 " + s + "）");
    dsRefreshAll();
    dsValidate(); // 自动复验：环转延迟（琥珀虚线）、横幅消失
  }

  // 布局前快照：当前 design.nodes 深拷贝存 DS.freeLayout（键 1 自由/Ctrl+Z 单级撤销的恢复基准；
  // 首次载入时 loadDesign 亦存）
  function dsLayoutBackup() {
    const dsl = OPS.designDsl;
    const nodes = dsl && dsl.design && dsl.design.nodes;
    if (!nodes) return null;
    DS.freeLayout = JSON.parse(JSON.stringify(nodes));
    return DS.freeLayout;
  }

  // 自由布局（键 1）＝恢复 DS.freeLayout 手动排布快照；恢复不重拍快照（保持最早手动基准）
  function dsRestoreFreeLayout() {
    dsSyncFromText();
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return designMsg("先载入当前图再撤销布局");
    if (!DS.freeLayout) return designMsg("暂无可恢复的手动排布快照");
    dsPushUndo("自由布局"); // 任务 10a：恢复手动排布前压撤销栈（键 1 可再 Ctrl+Z 回来）
    dsl.design.nodes = JSON.parse(JSON.stringify(DS.freeLayout));
    ensureDesignMeta(dsl); // 快照后新增体补默认坐标
    DS.linkSel = null;
    dsRefreshAll();
    designMsg("已恢复手动排布（布局前快照）");
  }

  function dsLayoutFree() {
    dsRestoreFreeLayout();
  }

  /* ---------- v2.0 任务 10a → 任务 5.5：撤销/重做后端化——模型与历史栈驻后端
       designer 体（POST /api/designer/event {kind:"undo"|"redo"}；变更自动入史
       ≤100、rev 递增、空栈服务端报错）；前端 dsPushUndo 只登记动作名（随
       set_model 作 reason 入史）与未归档标记，不再本地拍快照 ---------- */

  // 变更前登记：编辑动作名（入史 reason）＋未归档标记（#ds-status-dirty →「● 未保存」）；
  // 历史去重/上限（≤100）/重做栈作废全部由后端 designer 体维护
  function dsPushUndo(label) {
    dsEditLabel = String(label || "");
    dsDirtyFlag = true; // 任务 12 → 5.5：进入变更即未归档（服务端 rev≠saved_rev 镜像）
    dsDirtySync(); // #ds-status-dirty → 「● 未保存」
  }

  // 通用撤销（Ctrl/Cmd+Z、顶栏撤销）：POST undo 事件 → 后端弹史回退（rev 递增、
  // 当前态入重做栈）→ 渲染态拉取全量重建＋复验；空栈由服务端 last_error 回告
  async function dsUndoLast() {
    dsSyncFromText();
    try {
      const res = await postJSON("/api/designer/event", { kind: "undo", payload: {} });
      if (res && res.last_error) return designMsg(res.last_error); // 撤销栈为空等服务端口径
      await dsPullRender();
      dsValidate(); // 回退后自动复验：环/连线/lint/校验态即时回显
      designMsg("已撤销（历史余 " + ((res && res.history) || 0) + " · Ctrl+Y 重做）");
    } catch (err) {
      designMsg("撤销失败：" + err.message);
    }
  }

  // 通用重做（Ctrl/Cmd+Y、Ctrl/Cmd+Shift+Z、顶栏重做）：POST redo 事件 → 后端
  // 重做栈恢复 → 渲染态拉取全量重建＋复验；空栈由服务端 last_error 回告
  async function dsRedo() {
    dsSyncFromText();
    try {
      const res = await postJSON("/api/designer/event", { kind: "redo", payload: {} });
      if (res && res.last_error) return designMsg(res.last_error); // 重做栈为空等服务端口径
      await dsPullRender();
      dsValidate(); // 恢复后自动复验
      designMsg("已重做（重做余 " + ((res && res.future) || 0) + "）");
    } catch (err) {
      designMsg("重做失败：" + err.message);
    }
  }

  // 布局入口守卫：先同步文本框（用户手改优先）→ 校验 DSL 就绪 → 存布局前快照 → 清连线选中；
  // 布局只重排坐标写回 design.nodes（不改结构/语义）
  function dsLayoutReady() {
    dsSyncFromText();
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") {
      designMsg("先载入当前图再布局");
      return null;
    }
    ensureDesignMeta(dsl);
    dsPushUndo("布局重排"); // 任务 10a：布局 2–5 应用前压撤销栈（布局 1 自由恢复已单独压栈）
    dsLayoutBackup();
    DS.linkSel = null;
    return dsl;
  }

  // lane 归属判定：design.groups 显式 members 优先；否则体坐标落在 lane 矩形 (x,y,w,h) 内；
  // 均无 → null（TYPE_META 域前端未知时归默认带/默认簇）
  function dsLaneOf(body, lanes, nodes) {
    const id = String(body && body.id || "");
    for (let i = 0; i < lanes.length; i++) {
      if (((lanes[i].members) || []).some(function (mem) { return String(mem) === id; })) return lanes[i];
    }
    const node = nodes[id] || {};
    const x = num(node.x, 0);
    const y = num(node.y, 0);
    for (let j = 0; j < lanes.length; j++) {
      const lane = lanes[j];
      if (x >= num(lane.x, 0) && x <= num(lane.x, 0) + num(lane.w, 0) &&
          y >= num(lane.y, 0) && y <= num(lane.y, 0) + num(lane.h, 0)) return lane;
    }
    return null;
  }

  // 布局 2 层（按泳道）：lane 成员各占一带（显式 members 优先，其次坐标落在 lane 矩形内），
  // 带内 x 顺序排开（每 6 体换行、行高 110）；无 lane 归属的体归默认带（TYPE_META 域前端未知时
  // 归默认带）；每带间距 220（带内多行按行数扩展）；只写 design.nodes，不动 lane 矩形本身
  function dsLayoutLayer() {
    const dsl = dsLayoutReady();
    if (!dsl) return;
    const nodes = dsl.design.nodes;
    const lanes = (dsl.design.groups || []).filter(function (g) {
      return g && String(g.kind) === "lane";
    }).slice().sort(function (a, b) {
      return (num(a.y, 0) - num(b.y, 0)) || (num(a.x, 0) - num(b.x, 0));
    });
    const bands = lanes.map(function (lane) { return { lane: lane, members: [] }; });
    const rest = [];
    (dsl.bodies || []).forEach(function (body) {
      const lane = dsLaneOf(body, lanes, nodes);
      if (lane) bands[lanes.indexOf(lane)].members.push(body);
      else rest.push(body);
    });
    if (rest.length) bands.push({ lane: null, members: rest });
    let y = 40;
    bands.forEach(function (band) {
      if (!band.members.length) return;
      band.members.forEach(function (body, i) {
        const id = String(body.id);
        if (!nodes[id]) nodes[id] = { x: 0, y: 0 };
        nodes[id].x = 40 + (i % 6) * 220; // 带内顺序排开，每 6 体换行
        nodes[id].y = y + Math.floor(i / 6) * 110;
      });
      y += Math.max(220, Math.ceil(band.members.length / 6) * 110 + 110); // 每带间距 220（多行按行高扩展）
    });
    dsRefreshAll();
    designMsg("层布局：按泳道分带排开（lane " + lanes.length + " · 默认带 " + (rest.length ? 1 : 0) + "）");
  }

  // 布局 3 树（按父子递归）：composite 包含树（bodies[].children 内联子体）——
  // 根节点（含子体的顶层体）列左侧 x=40、子体向右缩进 280、DFS 序同层纵向堆叠
  // （每成员一行、行高 110；子体虽无独立卡片也写 design.nodes 占树位）；
  // 非树成员（无 children 的简单顶层体）按序铺底部（每 8 体换行）
  function dsLayoutTree() {
    const dsl = dsLayoutReady();
    if (!dsl) return;
    const nodes = dsl.design.nodes;
    const bodies = (dsl.bodies || []).filter(function (b) { return b && b.id; });
    const roots = bodies.filter(function (b) { return ((b.children) || []).length; });
    const rest = bodies.filter(function (b) { return !((b.children) || []).length; });
    let y = 40;
    const place = function (body, depth) {
      const id = String(body && body.id || "");
      if (!id) return;
      if (!nodes[id]) nodes[id] = { x: 0, y: 0 };
      nodes[id].x = 40 + depth * 280; // 子体向右缩进 280
      nodes[id].y = y; // DFS 序纵向堆叠（每成员一行）
      y += 110;
      ((body.children) || []).forEach(function (kid) { place(kid, depth + 1); });
    };
    roots.forEach(function (body) { place(body, 0); });
    if (rest.length) {
      y += 40; // 非树成员与树区间隔
      rest.forEach(function (body, i) {
        const id = String(body.id);
        if (!nodes[id]) nodes[id] = { x: 0, y: 0 };
        nodes[id].x = 40 + (i % 8) * 220; // 按序铺底部，每 8 体换行
        nodes[id].y = y + Math.floor(i / 8) * 110;
      });
    }
    dsRefreshAll();
    designMsg("树布局：包含树根左列、子体右缩进 280（根 " + roots.length + " · 非树成员 " + rest.length + "）");
  }

  // 布局 4 力导向（按连线密度）：固定 60 轮迭代——体对间库仑斥力 REP/d²、连线上弹簧
  // （自然长 260、刚度 0.02），初值取当前坐标、无随机（确定性）；单轮位移限幅 50 防爆；
  // 迭代后平移回原包围盒左上角；自环边不参与弹簧
  function dsLayoutForce() {
    const dsl = dsLayoutReady();
    if (!dsl) return;
    const nodes = dsl.design.nodes;
    const bodies = (dsl.bodies || []).filter(function (b) { return b && b.id; });
    const ids = bodies.map(function (b) { return String(b.id); });
    if (!ids.length) return designMsg("当前图没有可排布的统一体");
    if (ids.length > 1) {
      const pos = {};
      ids.forEach(function (id) {
        pos[id] = { x: num(nodes[id] && nodes[id].x, 40), y: num(nodes[id] && nodes[id].y, 40) };
      });
      let minX0 = Infinity;
      let minY0 = Infinity;
      ids.forEach(function (id) {
        minX0 = Math.min(minX0, pos[id].x);
        minY0 = Math.min(minY0, pos[id].y);
      });
      const links = dsDerivedLinks().filter(function (e) { return e.from !== e.to; }); // 自环不参与弹簧
      const REP = 1200000; // 库仑斥力系数
      const STIFF = 0.02; // 弹簧刚度
      const REST = 260; // 弹簧自然长
      const ITER = 60; // 固定迭代轮数（确定性，无随机）
      for (let it = 0; it < ITER; it++) {
        const disp = {};
        ids.forEach(function (id) { disp[id] = { x: 0, y: 0 }; });
        for (let i = 0; i < ids.length; i++) {
          for (let j = i + 1; j < ids.length; j++) {
            const a = ids[i];
            const b = ids[j];
            let dx = pos[a].x - pos[b].x;
            let dy = pos[a].y - pos[b].y;
            let d2 = dx * dx + dy * dy;
            if (d2 < 1) { // 重合防零除：微错位
              d2 = 1;
              if (!dx && !dy) dx = 0.5;
            }
            const d = Math.sqrt(d2);
            const f = REP / d2; // 库仑斥力 k/d²
            const fx = (dx / d) * f;
            const fy = (dy / d) * f;
            disp[a].x += fx;
            disp[a].y += fy;
            disp[b].x -= fx;
            disp[b].y -= fy;
          }
        }
        links.forEach(function (e) { // 连线弹簧：拉拢超长、推离过近
          const a = pos[e.from];
          const b = pos[e.to];
          if (!a || !b) return;
          const dx = b.x - a.x;
          const dy = b.y - a.y;
          const d = Math.max(1, Math.sqrt(dx * dx + dy * dy));
          const f = STIFF * (d - REST);
          const fx = (dx / d) * f;
          const fy = (dy / d) * f;
          disp[e.from].x += fx;
          disp[e.from].y += fy;
          disp[e.to].x -= fx;
          disp[e.to].y -= fy;
        });
        ids.forEach(function (id) {
          let dx = disp[id].x * 0.05; // 阻尼步长（固定）
          let dy = disp[id].y * 0.05;
          const mag = Math.sqrt(dx * dx + dy * dy);
          if (mag > 50) { // 单轮位移限幅
            dx = (dx / mag) * 50;
            dy = (dy / mag) * 50;
          }
          pos[id].x += dx;
          pos[id].y += dy;
        });
      }
      let minX1 = Infinity;
      let minY1 = Infinity;
      ids.forEach(function (id) {
        minX1 = Math.min(minX1, pos[id].x);
        minY1 = Math.min(minY1, pos[id].y);
      });
      const ox = minX0 - minX1; // 平移回原包围盒左上角
      const oy = minY0 - minY1;
      ids.forEach(function (id) {
        nodes[id] = { x: Math.round(pos[id].x + ox), y: Math.round(pos[id].y + oy) };
      });
    }
    dsRefreshAll();
    designMsg("力导向布局：60 轮斥力-弹簧迭代（按连线密度聚拢，确定性）");
  }

  // 布局 5 环形（按分组）：每个 lane 一簇（无 lane 归属的体归默认簇——TYPE_META 域前端未知时
  // 归默认簇）；簇心按簇序环形分布（半径 = max(400, 簇数×160)，中心固定 700/520）；
  // 簇内体绕簇心圆形均布（单成员落簇心）；只写 design.nodes
  function dsLayoutRing() {
    const dsl = dsLayoutReady();
    if (!dsl) return;
    const nodes = dsl.design.nodes;
    const lanes = (dsl.design.groups || []).filter(function (g) {
      return g && String(g.kind) === "lane";
    }).slice().sort(function (a, b) {
      return (num(a.y, 0) - num(b.y, 0)) || (num(a.x, 0) - num(b.x, 0));
    });
    const clusters = lanes.map(function (lane) { return { lane: lane, members: [] }; });
    const rest = [];
    (dsl.bodies || []).forEach(function (body) {
      const lane = dsLaneOf(body, lanes, nodes);
      if (lane) clusters[lanes.indexOf(lane)].members.push(body);
      else rest.push(body);
    });
    if (rest.length) clusters.push({ lane: null, members: rest });
    const live = clusters.filter(function (c) { return c.members.length; });
    if (!live.length) return designMsg("当前图没有可排布的统一体");
    const K = live.length;
    const R = Math.max(400, K * 160); // 簇心环半径
    live.forEach(function (cluster, k) {
      const angle = (2 * Math.PI * k) / K;
      const cx = 700 + R * Math.cos(angle);
      const cy = 520 + R * Math.sin(angle);
      const n = cluster.members.length;
      if (n === 1) { // 单成员落簇心
        const id = String(cluster.members[0].id);
        if (!nodes[id]) nodes[id] = { x: 0, y: 0 };
        nodes[id].x = Math.round(cx);
        nodes[id].y = Math.round(cy);
        return;
      }
      const r = Math.max(140, n * 26); // 簇内圆半径
      cluster.members.forEach(function (body, i) {
        const id = String(body.id);
        const a = (2 * Math.PI * i) / n;
        if (!nodes[id]) nodes[id] = { x: 0, y: 0 };
        nodes[id].x = Math.round(cx + r * Math.cos(a));
        nodes[id].y = Math.round(cy + r * Math.sin(a));
      });
    });
    dsRefreshAll();
    designMsg("环形布局：lane/默认簇环形分布（簇 " + K + " · 簇心环半径 " + R + "）");
  }

  // 键 1–5 布局分派表：1 自由（恢复手动排布快照）/ 2 层（泳道带）/ 3 树（包含树递归）/
  // 4 力导向（连线密度）/ 5 环形（分组簇）
  const DS_LAYOUTS = {
    "1": dsLayoutFree,
    "2": dsLayoutLayer,
    "3": dsLayoutTree,
    "4": dsLayoutForce,
    "5": dsLayoutRing,
  };

  function dsDispatchLayout(key) {
    const fn = DS_LAYOUTS[String(key)];
    if (fn) fn();
  }

  // 任务 8 快捷键（仅设计模式 DS.bound + body.ds-on 且非输入框；无修饰键）：
  // 1–5=布局分派（1 自由恢复）、R=观测叠加开关（任务 12：1.5s 轮询＋卡片徽章/连线流速叠加）、
  // Ctrl/Cmd+Z=dsUndoLast 单级撤销布局、Esc=清选/收菜单——沿用任务 7 空格拦截的先注册惯例
  // （本文件先于 app.js 加载，stopImmediatePropagation 抢先接管；Esc 无可清时放行 app.js 关浮层）
  document.addEventListener("keydown", function (event) {
    if (!DS.bound || !document.body.classList.contains("ds-on")) return;
    const target = event.target;
    if (target && target.closest && target.closest("input, textarea, select, [contenteditable]")) return;
    const key = event.key;
    const plain = !event.ctrlKey && !event.metaKey && !event.altKey;
    if (plain && key.length === 1 && key >= "1" && key <= "5") { // 键 1–5：布局分派
      event.preventDefault();
      event.stopImmediatePropagation();
      dsDispatchLayout(key);
      return;
    }
    if (plain && (key === "r" || key === "R")) { // R：观测叠加开关（与命令面板同源 dsObserveToggle）
      event.preventDefault();
      event.stopImmediatePropagation();
      dsObserveToggle();
      return;
    }
    if ((event.ctrlKey || event.metaKey) && !event.altKey &&
        (key === "z" || key === "Z")) { // Ctrl/Cmd+Z：通用撤销；Ctrl/Cmd+Shift+Z：重做（任务 10a）
      event.preventDefault();
      event.stopImmediatePropagation();
      if (event.shiftKey) dsRedo(); // Shift+Z = 重做（与 Ctrl+Y 等价）
      else dsUndoLast();
      return;
    }
    if ((event.ctrlKey || event.metaKey) && !event.shiftKey && !event.altKey &&
        (key === "y" || key === "Y")) { // Ctrl/Cmd+Y：通用重做（任务 10a）
      event.preventDefault();
      event.stopImmediatePropagation();
      dsRedo();
      return;
    }
    if ((event.ctrlKey || event.metaKey) && !event.shiftKey && !event.altKey &&
        (key === "k" || key === "K")) { // 任务 10d：Ctrl/Cmd+K 命令面板开关（画布焦点路径；
      // 搜索框聚焦路径在 #ds-palette 容器键处理——本分支之上输入框事件已被守卫放行）
      event.preventDefault();
      event.stopImmediatePropagation();
      dsPaletteToggle();
      return;
    }
    if (plain && key === "/") { // 任务 7（P7/H18）：/ 全局搜索浮层开关（doc D:307 右半句
      // 「全局搜索可定位统一体/流/事件/问题/产物」；浮层常态 display:none 动态注入
      // document.body，零布局影响；搜索输入框聚焦路径已被上方守卫放行不误触发）
      event.preventDefault();
      event.stopImmediatePropagation();
      if (DS_SEARCH.open) dsSearchClose();
      else dsSearchOpen();
      return;
    }
    if (DS_SEARCH.open && key === "Escape") { // 任务 7（P7/H18）：搜索浮层 Esc 优先关闭
      // （独立分支置于审查/测试面板分支之前——浮层内输入框聚焦路径由 #ds-top-search
      // 键处理拦截，本分支承接画布/顶栏焦点路径）
      event.preventDefault();
      event.stopImmediatePropagation();
      dsSearchClose();
      return;
    }
    if (DS_REVIEW.open && key === "Escape") { // 任务 11 H12/§3.10：审查视图 Esc 优先关闭
      // （独立分支置于测试面板分支之前——审查视图常叠开测试结果引用；链内条件串不动（t9 探锚））
      event.preventDefault();
      event.stopImmediatePropagation();
      dsReviewClose();
      return;
    }
    if (DS_TEST.open && key === "Escape") { // 任务 10 H10：测试面板 Esc 优先关闭
      // （独立分支置于四对话框链之前——链串行序与链内条件串不动（t9/t12 探锚）；
      // 面板内控件聚焦路径由 #ds-test-dialog 容器键处理拦截，本分支承接画布/顶栏焦点）
      event.preventDefault();
      event.stopImmediatePropagation();
      dsTestClose();
      return;
    }
    if (DS_PUBWIZ.open && key === "Escape") { // v3-7 任务 5（P5/H13）：发布向导 Esc 优先关闭
      // （独立分支置于四对话框链之前——链序表达式与链内条件串锚定不动（t9/t12 探锚）；
      // 向导内 textarea/按钮聚焦路径由 #ds-pub-wizard 容器键处理拦截，本分支承接画布/顶栏焦点）
      event.preventDefault();
      event.stopImmediatePropagation();
      dsPubWizClose();
      return;
    }
    if ((DS_YAML.open || DS_PUB.open || DS_GEN.open || DS_MIG.open) && key === "Escape") { // 对话框 Esc 优先关闭
      // （链序先于面板 Esc 与既有清选/收菜单链；对话框内输入框聚焦路径由各自容器键处理拦截，
      // 本分支承接画布/顶栏焦点路径；四对话框不同时开，一并收敛关闭；任务 9 增迁移向导）
      event.preventDefault();
      event.stopImmediatePropagation();
      dsYamlClose();
      dsPubClose();
      dsGenClose();
      dsMigClose();
      return;
    }
    if (DS_PALETTE.open && key === "Escape") { // 任务 10d：面板打开时 Esc 优先关面板
      // （关面板的 Esc 不清选择；面板收起后下次 Esc 再走下方既有清选/收菜单链）
      event.preventDefault();
      event.stopImmediatePropagation();
      dsPaletteClose();
      return;
    }
    if (key === "Escape") { // Esc：清选/收菜单（有可清才拦截，无则放行 app.js 关浮层）
      const shapeMenu = document.getElementById("ds-menu");
      const edgeMenu = document.getElementById("ds-edge-menu");
      const typeMenu = document.getElementById("ds-lib-menu"); // 任务 9：类型选择弹层一并收起
      const busy = DS.sel.size || DS.linkSel ||
        (shapeMenu && !shapeMenu.classList.contains("hidden")) ||
        (edgeMenu && !edgeMenu.classList.contains("hidden")) ||
        (typeMenu && !typeMenu.classList.contains("hidden"));
      if (!busy) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      DS.sel.clear();
      DS.linkSel = null;
      if (shapeMenu) shapeMenu.classList.add("hidden");
      if (edgeMenu) edgeMenu.classList.add("hidden");
      if (typeMenu) typeMenu.classList.add("hidden");
      dsPaintSel();
      dsDrawLinks();
    }
  });

  /* ---------- v2.0 任务 9：左侧资源库（目录缓存/搜索/最近收藏/我的统一体/事件字典/流契约/函数/
       定时 kind/模板库/分组管理；拖拽建体·双击插入·类型弹层·模板与空白设计链；纯事件驱动，无新增动画循环 ---------- */

  // 资源库状态（独立于 DS 画布状态；目录缓存一次，loadDesign 后重拉）
  const DS_LIB = {
    catalog: null, // /api/designer/catalog 缓存（events/timer_kinds 随当前图变化）
    typeMap: null, // type → 目录条目扁平索引（label/role/params/订阅产出提示/desc）
    fetching: false,
    error: "",
    query: "", // #ds-lib-search 搜索词（类型/标签/描述/角色；空串恢复全部）
    sec: { tree: true, recent: true, types: true, events: false, streams: false,
      formulas: false, timers: false, templates: false, groups: false, defs: true }, // 区块折叠态（重建保持）
    defs: null, // 任务 8（P1-8）：GET /api/definitions 索引缓存（定义库区数据源；null=未加载）
    defsBusy: false, // 定义库索引拉取在途标记（防重入）
    dom: {}, // 「我的统一体」域分组折叠态（域 key → bool；默认收起）
    bound: false, // 事件绑定幂等标记
    drag: null, // 拖拽建体单例 {type, sx, sy, ghost, overCanvas}
  };

  // localStorage 最近/收藏（ds.recent ≤8 / ds.fav ≤20；JSON 数组，损坏回落空）
  function dsLibStore(key, cap) {
    let list = [];
    try {
      const raw = window.localStorage.getItem(key);
      const parsed = raw ? JSON.parse(raw) : [];
      if (Array.isArray(parsed)) {
        list = parsed.filter(function (item) { return typeof item === "string"; }).slice(0, cap);
      }
    } catch (err) { /* 损坏/不可用：回落空列表 */ }
    return list;
  }

  function dsLibSave(key, list) {
    try {
      window.localStorage.setItem(key, JSON.stringify(list));
    } catch (err) { /* 隐私模式等写入失败：仅本次会话内不持久 */ }
  }

  // 最近使用：去重置顶、≤8（ds.recent）
  function dsLibPushRecent(type) {
    const list = dsLibStore("ds.recent", 8).filter(function (item) { return item !== type; });
    list.unshift(type);
    dsLibSave("ds.recent", list.slice(0, 8));
  }

  // ★ 收藏切换：ds.fav ≤20；重复类型不重复添加
  function dsLibToggleFav(type) {
    const fav = dsLibStore("ds.fav", 20);
    const at = fav.indexOf(type);
    if (at >= 0) fav.splice(at, 1);
    else {
      if (fav.length >= 20) return designMsg("收藏已达上限 20：先取消其他类型再收藏");
      fav.push(type);
    }
    dsLibSave("ds.fav", fav);
    dsRenderLib();
  }

  // 搜索匹配：类型名/标签/描述/角色/订阅产出提示（小写包含；空词全部命中）
  function dsLibTypeMatch(meta, query) {
    if (!query) return true;
    const q = query.toLowerCase();
    return [meta.type, meta.label, meta.desc, meta.role,
      (meta.subscribe_hint || []).join(" "), (meta.produce_hint || []).join(" ")
    ].some(function (part) {
      return String(part || "").toLowerCase().indexOf(q) >= 0;
    });
  }

  // 目录条目 tooltip：描述＋角色＋订阅/产出提示＋交互说明
  function dsLibTypeTitle(meta) {
    return [String(meta.label || meta.type) + "（" + String(meta.type) + "）",
      String(meta.desc || ""), "角色：" + String(meta.role || "—"),
      "订阅提示：" + ((meta.subscribe_hint || []).join("、") || "—"),
      "产出提示：" + ((meta.produce_hint || []).join("、") || "—"),
      "拖入画布建体 · 双击插入（选中复合体＝子体，否则画布中心）"
    ].join("\n");
  }

  // 类型条目 HTML（最近/收藏与「我的统一体」共用；★ 按钮 data-star）
  function dsLibTypeItem(meta, fav) {
    const type = String(meta.type);
    const on = fav.indexOf(type) >= 0;
    return '<div class="ds-lib-item" data-type="' + esc(type) + '" title="' + esc(dsLibTypeTitle(meta)) + '">' +
      "<b>" + esc(String(meta.label || type)) + "</b><i>" + esc(type) + "</i>" +
      '<button type="button" class="ds-lib-star' + (on ? " on" : "") + '" data-star="' + esc(type) +
      '" title="收藏/取消收藏（≤20）" aria-label="收藏切换">' + (on ? "★" : "☆") + "</button></div>";
  }

  // 目录拉取：/api/designer/catalog——loadDesign 后必拉（events/timer_kinds 随图变化）；
  // 失败 → #ds-lib-err 横幅＋重试按钮，不阻塞画布其余交互
  async function dsFetchCatalog() {
    const banner = document.getElementById("ds-lib-err");
    if (DS_LIB.fetching) return;
    DS_LIB.fetching = true;
    if (banner) banner.classList.add("hidden");
    try {
      const data = await getJSON("/api/designer/catalog");
      DS_LIB.catalog = data || null;
      DS_LIB.error = "";
      const map = {};
      Object.keys((data && data.types) || {}).forEach(function (domain) {
        (data.types[domain] || []).forEach(function (meta) {
          if (meta && meta.type) map[String(meta.type)] = meta;
        });
      });
      DS_LIB.typeMap = map;
    } catch (err) {
      DS_LIB.catalog = null;
      DS_LIB.typeMap = null;
      DS_LIB.error = (err && err.message) ? err.message : String(err);
      if (banner) {
        banner.classList.remove("hidden");
        const msg = banner.querySelector("span");
        if (msg) msg.textContent = "资源目录加载失败：" + DS_LIB.error;
      }
    }
    DS_LIB.fetching = false;
    dsRenderLib();
  }

  // 区块计数徽标（.ds-lib-n）
  function dsLibCount(key, text) {
    const el = document.querySelector('#ds-lib-body [data-lib-count="' + key + '"]');
    if (el) el.textContent = String(text);
  }

  // 全量渲染：折叠态套用＋各区块重绘（目录到达/搜索/收藏/结构刷新触发；量级小可全量重建）
  function dsRenderLib() {
    const body = document.getElementById("ds-lib-body");
    if (!body) return;
    body.querySelectorAll(".ds-lib-sec").forEach(function (sec) {
      const key = sec.dataset ? String(sec.dataset.libSec) : "";
      if (key) sec.classList.toggle("open", !!DS_LIB.sec[key]);
    });
    const fav = dsLibStore("ds.fav", 20);
    dsRenderLibRecent(fav);
    dsRenderLibTypes(fav);
    dsRenderLibEvents();
    dsRenderLibStreams();
    dsRenderLibFormulas();
    dsRenderLibTimers();
    dsRenderLibTemplates();
    dsRenderLibGroups();
    dsRenderLibDefs();
  }

  /* ---------- 任务 8（P1-8）：定义库区（第十区，H2 定义记录表单入口）——
       GET /api/definitions 索引渲染＋点行打开检查器记录模式＋新建定义 ---------- */

  // 定义库索引拉取（在途防重入；失败缓存错误信息——区渲染红字提示，不阻塞其他区）
  async function dsLibDefsFetch() {
    if (DS_LIB.defsBusy) return;
    DS_LIB.defsBusy = true;
    try {
      DS_LIB.defs = await getJSON("/api/definitions");
    } catch (err) {
      DS_LIB.defs = { count: 0, records: [], error: String((err && err.message) || err) };
    }
    DS_LIB.defsBusy = false;
    dsRenderLibDefs();
  }

  // 定义库索引失效重拉（记录新建/PATCH 成功后调用——rev/状态随行刷新）
  function dsLibDefsRefresh() {
    DS_LIB.defs = null;
    dsLibDefsFetch();
  }

  // 定义库区渲染：索引行（id·状态·rev·版本）＋错误/空态提示＋计数徽标；
  // 未加载首拉（到达后重绘），加载中占位
  function dsRenderLibDefs() {
    const box = document.getElementById("ds-lib-defs");
    if (!box) return;
    if (!DS_LIB.defs) {
      dsLibDefsFetch();
      box.innerHTML = '<div class="ds-lib-hint">定义库索引加载中…</div>';
      dsLibCount("defs", "—");
      return;
    }
    const rows = Array.isArray(DS_LIB.defs.records) ? DS_LIB.defs.records : [];
    let html = "";
    if (DS_LIB.defs.error) {
      html = '<div class="ds-lib-hint">定义库加载失败：' + esc(String(DS_LIB.defs.error)) + "</div>";
    } else if (!rows.length) {
      html = '<div class="ds-lib-hint">定义库为空：点下方「新建定义」建首条记录（Draft rev 1）。</div>';
    } else {
      rows.forEach(function (row) {
        html += '<div class="ds-lib-def" data-def-id="' + esc(String(row.id || "")) +
          '" title="点开定义记录（检查器切记录模式，表单编辑走 PATCH）">' +
          "<b>" + esc(String(row.id || "")) + "</b><i>" + esc(String(row.status || "")) +
          " · rev " + num(row.rev, 0) + " · v" + esc(String(row.version || "")) + "</i></div>";
      });
    }
    box.innerHTML = html;
    dsLibCount("defs", rows.length);
  }

  // 新建定义 id：def.N 去重（对索引既有 id 顺次避让；索引未载时先拉一次防撞名）
  function dsLibDefNextId() {
    const rows = (DS_LIB.defs && Array.isArray(DS_LIB.defs.records)) ? DS_LIB.defs.records : [];
    const taken = {};
    rows.forEach(function (row) { taken[String(row.id || "")] = true; });
    let n = 1;
    while (taken["def." + n]) n += 1;
    return "def." + n;
  }

  // 新建定义（#ds-lib-def-new）：最小骨架（id/role=source/version=0.1.0 满足必填＋
  // 语义版本缺省）POST /api/definitions → Draft rev 1 → 检查器直接切定义记录模式；
  // 全程表单链，无弹层输入
  async function dsLibDefNew() {
    if (!DS_LIB.defs) await dsLibDefsFetch(); // 首拉索引（防 id 撞名）
    const id = dsLibDefNextId();
    try {
      const data = await postJSON("/api/definitions", {
        definition: { id: id, role: "source", version: "0.1.0", name: id },
        operator: "inspector",
      });
      const record = data && data.record ? data.record : data;
      if (!record || !record.id) throw new Error("应答缺 record.id");
      dsInspSetRecord(record);
      DS_INSP.recErr = "";
      DS_INSP.tab = "identity";
      dsRenderInspector();
      dsLibDefsRefresh();
      designMsg("已新建定义：" + id + "（Draft rev 1）——检查器已切定义记录模式");
    } catch (err) {
      designMsg("新建定义失败：" + String((err && err.message) || err));
    }
  }

  // 最近/收藏区：两组列表（收藏 ≤20 → 最近 ≤8）；条目同「我的统一体」可拖拽/双击/★
  function dsRenderLibRecent(fav) {
    const box = document.getElementById("ds-lib-recent");
    if (!box) return;
    const recent = dsLibStore("ds.recent", 8);
    const map = DS_LIB.typeMap || {};
    const html = [];
    if (fav.length) {
      html.push('<div class="ds-lib-sub">收藏（' + fav.length + "/20）</div>");
      fav.forEach(function (type) {
        html.push(dsLibTypeItem(map[type] || { type: type, label: type }, fav));
      });
    }
    if (recent.length) {
      html.push('<div class="ds-lib-sub">最近（' + recent.length + "/8）</div>");
      recent.forEach(function (type) {
        html.push(dsLibTypeItem(map[type] || { type: type, label: type }, fav));
      });
    }
    box.innerHTML = html.length ? html.join("") :
      '<div class="ds-lib-hint">拖拽/双击「我的统一体」条目建体后在此显示最近；★ 收藏常用类型。</div>';
    dsLibCount("recent", fav.length + recent.length);
  }

  // 我的统一体：按 12 域分组（域头＝名称＋计数；默认收起，点击展开；搜索命中强制展开）
  function dsRenderLibTypes(fav) {
    const box = document.getElementById("ds-lib-types");
    if (!box) return;
    const data = DS_LIB.catalog;
    if (!data) {
      box.innerHTML = '<div class="ds-lib-hint">' +
        (DS_LIB.error ? "目录加载失败：点上方「重试」" : "资源目录加载中…") + "</div>";
      dsLibCount("types", "—");
      return;
    }
    const titles = {};
    (data.domains || []).forEach(function (dom) { titles[String(dom.key)] = String(dom.title || dom.key); });
    const query = DS_LIB.query;
    const html = [];
    let matched = 0;
    (data.domains || []).forEach(function (dom) {
      const key = String(dom.key);
      const metas = ((data.types || {})[key] || []).filter(function (meta) {
        return meta && meta.type && dsLibTypeMatch(meta, query);
      });
      matched += metas.length;
      if (!metas.length) return;
      const open = query ? true : !!DS_LIB.dom[key]; // 搜索时命中域强制展开
      html.push('<div class="ds-lib-dom' + (open ? " open" : "") + '">' +
        '<button type="button" class="ds-lib-dom-head" data-lib-dom="' + esc(key) +
        '" title="' + esc(titles[key]) + ' 域（点击展开/收起）">' +
        "<b>" + esc(titles[key]) + "</b><span>" + metas.length + "</span></button>" +
        '<div class="ds-lib-dom-fold">' +
        metas.map(function (meta) { return dsLibTypeItem(meta, fav); }).join("") +
        "</div></div>");
    });
    box.innerHTML = html.length ? html.join("") :
      '<div class="ds-lib-hint">' + (query ? "无匹配类型：清除搜索恢复全部。" : "目录为空。") + "</div>";
    dsLibCount("types", query ? matched + "/" + (data.type_count || matched) : (data.type_count || matched));
  }

  // 事件字典（只读）：catalog.events＝当前图流 schema 的 kind 并集（kind/所属流/分类）
  function dsRenderLibEvents() {
    const box = document.getElementById("ds-lib-events");
    if (!box) return;
    const data = DS_LIB.catalog;
    if (!data) {
      box.innerHTML = '<div class="ds-lib-hint">' + (DS_LIB.error ? "目录加载失败" : "加载中…") + "</div>";
      dsLibCount("events", "—");
      return;
    }
    const html = (data.events || []).map(function (ev) {
      const streams = ev.streams || [];
      return '<div class="ds-lib-row" title="事件 kind：' + esc(ev.kind) + " · 分类：" + esc(ev.category || "—") +
        " · 声明流：" + esc(streams.join("、") || "—") + '">' +
        "<b>" + esc(ev.kind) + "</b><i>" + esc(ev.category || "—") + "</i><span>" + streams.length + " 流</span></div>";
    });
    box.innerHTML = html.length ? html.join("") :
      '<div class="ds-lib-hint">当前图暂无事件 kind（右键「新建事件」登记）。</div>';
    dsLibCount("events", (data.events || []).length);
  }

  // 流契约（只读）：当前设计 dsl.streams；与检查器/任务 8 拖线草稿同源
  function dsRenderLibStreams() {
    const box = document.getElementById("ds-lib-streams");
    if (!box) return;
    const dsl = OPS.designDsl;
    const streams = (dsl && Array.isArray(dsl.streams)) ? dsl.streams : [];
    const html = streams.map(function (spec) {
      const name = String((spec && spec.name) || "");
      return '<div class="ds-lib-row" title="' + esc(name) + " · " + esc(String(spec && spec.key || "subject")) +
        " / " + esc(String(spec && spec.order || "FIFO")) + " / " + esc(String(spec && spec.buffer || "Bounded")) +
        " / 容量 " + num(spec && spec.capacity, 64) + '">' +
        "<b>" + esc(name) + "</b><i>" + esc(String(spec && spec.semantics || "Snapshot")) + "</i><span>" +
        num(spec && spec.capacity, 64) + "</span></div>";
    });
    box.innerHTML = html.length ? html.join("") :
      '<div class="ds-lib-hint">当前设计暂无流契约（右键「新建流」或端口拖线）。</div>';
    dsLibCount("streams", streams.length);
  }

  // 函数（只读）：catalog.formulas 函数族注册表；formulas/ 封存，仅可引用，界面不可增删改
  function dsRenderLibFormulas() {
    const box = document.getElementById("ds-lib-formulas");
    if (!box) return;
    const data = DS_LIB.catalog;
    if (!data) {
      box.innerHTML = '<div class="ds-lib-hint">' + (DS_LIB.error ? "目录加载失败" : "加载中…") + "</div>";
      dsLibCount("formulas", "—");
      return;
    }
    const formulas = data.formulas || {};
    const html = ['<div class="ds-lib-hint">formulas/ 封存，仅可引用——函数签名见族条目，界面不可增删改。</div>'];
    (formulas.families || []).forEach(function (fam) {
      const fns = (fam.functions || []).map(function (fn) { return String(fn.name); });
      html.push('<div class="ds-lib-row" title="函数族 ' + esc(String(fam.name)) + "（" + esc(String(fam.key)) +
        "）· 模块 " + esc(String(fam.module)) + "\n" + esc(String(fam.desc || "")) +
        "\n函数：" + esc(fns.join("、")) + '">' +
        "<b>" + esc(String(fam.name)) + "</b><i>" + esc(String(fam.key)) + "</i><span>" + fns.length + " 函数</span></div>");
    });
    box.innerHTML = html.join("");
    dsLibCount("formulas", (formulas.summary && formulas.summary.functions) || 0);
  }

  // 定时 kind（只读）：catalog.timer_kinds＝当前图全部节点 timers 声明并集
  function dsRenderLibTimers() {
    const box = document.getElementById("ds-lib-timers");
    if (!box) return;
    const data = DS_LIB.catalog;
    if (!data) {
      box.innerHTML = '<div class="ds-lib-hint">' + (DS_LIB.error ? "目录加载失败" : "加载中…") + "</div>";
      dsLibCount("timers", "—");
      return;
    }
    const kinds = data.timer_kinds || [];
    const html = kinds.map(function (kind) {
      return '<div class="ds-lib-row" title="定时 kind：' + esc(String(kind)) + '"><b>' +
        esc(String(kind)) + "</b><i>timer</i></div>";
    });
    box.innerHTML = html.length ? html.join("") : '<div class="ds-lib-hint">当前图无定时 kind 声明。</div>';
    dsLibCount("timers", kinds.length);
  }

  // 模板库：catalog.templates（点击确认后载入为当前编辑设计）；「新建空白设计」独立按钮
  function dsRenderLibTemplates() {
    const list = document.getElementById("ds-lib-tpl-list");
    if (!list) return;
    const data = DS_LIB.catalog;
    if (!data) {
      list.innerHTML = '<div class="ds-lib-hint">' + (DS_LIB.error ? "目录加载失败" : "加载中…") + "</div>";
      dsLibCount("templates", "—");
      return;
    }
    const html = (data.templates || []).map(function (tpl) {
      const requires = (tpl.requires || []).join("；");
      return '<button type="button" class="ds-lib-tpl" data-lib-tpl="' + esc(String(tpl.name)) + '" title="' +
        esc(String(tpl.title) + "（" + String(tpl.name) + "）\n" + String(tpl.desc || "") +
        (requires ? "\n依赖：" + requires : "") + "\n点击确认后载入为当前编辑设计") + '">' +
        "<b>" + esc(String(tpl.title || tpl.name)) + "</b><span>" + esc(String(tpl.name)) + "</span><i>" +
        num(tpl.bodies, 0) + " 体 · " + num(tpl.streams, 0) + " 流</i></button>";
    });
    list.innerHTML = html.length ? html.join("") : '<div class="ds-lib-hint">目录暂无模板。</div>';
    dsLibCount("templates", (data.templates || []).length);
  }

  // 分组/层/泳道（design.groups 管理：成员计数/改名/删除/新建；删除仅删分组框）
  function dsRenderLibGroups() {
    const box = document.getElementById("ds-lib-groups");
    if (!box) return;
    const dsl = OPS.designDsl;
    const groups = (dsl && dsl.design && Array.isArray(dsl.design.groups)) ? dsl.design.groups : [];
    const html = groups.map(function (shape, idx) {
      const lane = String(shape && shape.kind) === "lane";
      const members = (shape && shape.members) || [];
      return '<div class="ds-lib-grp">' +
        "<b>" + esc(String((shape && shape.name) || "—")) + "</b><i>" + (lane ? "层" : "分组") + "</i>" +
        "<span>" + members.length + " 成员</span>" +
        '<span class="ds-lib-grp-ops">' +
        '<button type="button" data-lib-grp="rename" data-lib-grp-idx="' + idx + '" title="重命名">改名</button>' +
        '<button type="button" data-lib-grp="del" data-lib-grp-idx="' + idx +
        '" title="仅删除分组框，统一体保留（回落默认带）">删除</button>' +
        "</span></div>";
    });
    box.innerHTML = html.length ? html.join("") :
      '<div class="ds-lib-hint">暂无分组/层：画布右键「新建分组/层」或下方新建。</div>';
    dsLibCount("groups", groups.length);
  }

  // 分组改名（prompt；取消/空串不动）
  function dsLibRenameGroup(idx) {
    dsSyncFromText();
    const dsl = OPS.designDsl;
    const shape = dsl && dsl.design && dsl.design.groups && dsl.design.groups[idx];
    if (!shape) return;
    const name = window.prompt("分组名称", String(shape.name || ""));
    if (name === null || !name.trim()) return;
    dsPushUndo("分组改名 " + String(shape.id || idx)); // 任务 10a：分组改名前压撤销栈
    shape.name = name.trim();
    dsRefreshAll();
  }

  // 分组删除（confirm；仅删 design.groups 条目：bodies 不动，卡片回落默认带）
  function dsLibDeleteGroup(idx) {
    dsSyncFromText();
    const dsl = OPS.designDsl;
    const groups = dsl && dsl.design && dsl.design.groups;
    const shape = groups && groups[idx];
    if (!shape) return;
    if (!window.confirm("删除分组「" + String(shape.name || "—") + "」？仅删除分组框，统一体保留（回落默认带）。")) return;
    dsPushUndo("删除分组 " + String(shape.id || idx)); // 任务 10a：删分组前压撤销栈
    groups.splice(idx, 1);
    dsRefreshAll();
  }

  // 新建分组/层（下拉 kind＋prompt 名称）：id grp.N/lane.N 去重；错位落点避免重叠；
  // 几何 group 280×180 / lane 1280×160（与 dsAddShape 同规格）
  function dsLibNewGroup() {
    dsSyncFromText();
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return designMsg("先载入当前图再新建分组");
    ensureDesignMeta(dsl);
    const kindSel = document.getElementById("ds-lib-grp-kind");
    const lane = String(kindSel && kindSel.value) === "lane";
    const name = window.prompt(lane ? "层名称" : "分组名称", lane ? "新层" : "新分组");
    if (name === null || !name.trim()) return;
    const groups = dsl.design.groups;
    let n = 1;
    let id = (lane ? "lane." : "grp.") + n;
    while (groups.some(function (shape) { return String(shape && shape.id) === id; })) {
      n += 1;
      id = (lane ? "lane." : "grp.") + n;
    }
    const offset = groups.length * 24; // 错位落点避免完全重叠
    dsPushUndo("新建分组 " + id); // 任务 10a：新建分组/层前压撤销栈
    groups.push({
      id: id,
      name: name.trim(),
      x: 40 + offset,
      y: 40 + offset,
      w: lane ? 1280 : 280,
      h: lane ? 160 : 180,
      kind: lane ? "lane" : "group",
    });
    dsRefreshAll();
  }

  // 全部体 id 集（含复合子体递归）——建体/插子体 id 去重公共基准
  function dsAllBodyIds(dsl) {
    const taken = new Set();
    const walk = function (nodes) {
      (nodes || []).forEach(function (node) {
        if (node && node.id) taken.add(String(node.id));
        if (node && node.children) walk(node.children);
      });
    };
    walk(dsl.bodies);
    return taken;
  }

  // 订阅/产出预填＝提示 ∩ 当前已声明流（dsl.streams）——只填真实存在的流，悬空引用留给显式接线
  function dsLibPrefill(hints, dsl) {
    const names = new Set((dsl.streams || []).map(function (spec) {
      return String(spec && spec.name);
    }));
    return (hints || []).filter(function (name) { return names.has(String(name)); });
  }

  // 建体核心：目录条目 → DSL body——id=<type>.<n> 从 1 起避开全部现有体 id（含复合子体）；
  // label/role 取目录；params 深拷贝（与目录默认值互不影响）；subscribe/produce＝提示 ∩ 当前流；
  // 落点 8px 吸附写 design.nodes[id]；写最近；刷新＋自动校验（不挂载运行系统）
  function dsCreateBody(type, world) {
    dsSyncFromText();
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return designMsg("先载入当前图再新建统一体");
    ensureDesignMeta(dsl);
    const meta = (DS_LIB.typeMap && DS_LIB.typeMap[String(type)]) || null;
    if (!meta) return designMsg("资源目录未提供类型 " + type + "（目录未加载或类型不存在）");
    if (!Array.isArray(dsl.bodies)) dsl.bodies = [];
    const taken = dsAllBodyIds(dsl);
    let n = 1;
    let id = type + "." + n;
    while (taken.has(id)) { // id 去重：<type>.<n> 从 1 递增避开现有体 id（含复合子体）
      n += 1;
      id = type + "." + n;
    }
    const x = dsSnapValue(num(world && world.x, 40)); // 落点 8px 吸附
    const y = dsSnapValue(num(world && world.y, 40));
    dsPushUndo("新建统一体 " + id); // 任务 10a：建体前压撤销栈（含元数据/最近收藏前的结构态）
    dsl.bodies.push({
      id: id,
      type: String(meta.type),
      label: String(meta.label || meta.type),
      role: String(meta.role || ""), // 角色徽章：graph.py _apply_common 读 node.role → dsl_role
      subscribe: dsLibPrefill(meta.subscribe_hint, dsl),
      produce: dsLibPrefill(meta.produce_hint, dsl),
      params: JSON.parse(JSON.stringify(meta.params || {})),
    });
    dsl.design.nodes[id] = { x: Math.round(x), y: Math.round(y) };
    dsLibPushRecent(String(meta.type));
    dsRefreshAll();
    dsValidate();
    designMsg("新建统一体 " + id + "（" + String(meta.label || meta.type) + "）");
  }

  // 双击目录条目：单选且选中复合体 → 追加为其子体（id=父id.类型.n 去重；子体＝目录条目同结构）；
  // 否则顶层新建于当前视口中心（同建体规则）
  function dsInsertType(type) {
    dsSyncFromText();
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return designMsg("先载入当前图再新建统一体");
    ensureDesignMeta(dsl);
    const meta = (DS_LIB.typeMap && DS_LIB.typeMap[String(type)]) || null;
    if (!meta) return designMsg("资源目录未提供类型 " + type);
    let parent = null;
    if (DS.sel.size === 1) { // 单选且复合体 → 插入为子体
      const selId = Array.from(DS.sel)[0];
      parent = (dsl.bodies || []).find(function (body) {
        return body && String(body.id) === selId && String(body.type) === "composite";
      }) || null;
    }
    if (!parent) { // 顶层：当前视口中心世界坐标
      const canvas = dsCanvas();
      const rect = canvas && canvas.getBoundingClientRect();
      const width = rect ? rect.width : 800;
      const height = rect ? rect.height : 600;
      dsCreateBody(type, dsToWorld(width / 2, height / 2));
      return;
    }
    if (!Array.isArray(parent.children)) parent.children = [];
    const taken = dsAllBodyIds(dsl);
    let n = 1;
    let id = parent.id + "." + type + "." + n;
    while (taken.has(id)) { // 子体 id 去重：父id.类型.n 递增
      n += 1;
      id = parent.id + "." + type + "." + n;
    }
    dsPushUndo("插入子体 " + id); // 任务 10a：复合子体插入前压撤销栈
    parent.children.push({
      id: id,
      type: String(meta.type),
      label: String(meta.label || meta.type),
      role: String(meta.role || ""),
      subscribe: dsLibPrefill(meta.subscribe_hint, dsl),
      produce: dsLibPrefill(meta.produce_hint, dsl),
      params: JSON.parse(JSON.stringify(meta.params || {})),
    });
    dsLibPushRecent(String(meta.type));
    dsRefreshAll();
    dsValidate();
    designMsg("子体 " + id + " 已插入复合体 " + String(parent.id) + "（双击目录条目）");
  }

  // 类型拖拽建体：阈值 5px 启动 ghost（半透明类型名）；进入画布切「松开创建」态；
  // 画布内松手→世界坐标建体；画布外松手＝取消；与画布 DS.drag 互不干扰
  function dsLibDragMove(event) {
    const drag = DS_LIB.drag;
    if (!drag) return;
    if (!drag.ghost) {
      if (Math.abs(event.clientX - drag.sx) < 5 && Math.abs(event.clientY - drag.sy) < 5) return;
      const ghost = document.createElement("div");
      ghost.className = "ds-lib-ghost";
      ghost.textContent = drag.type;
      document.body.appendChild(ghost);
      drag.ghost = ghost;
      document.body.classList.add("ds-lib-dragging"); // 拖拽中禁文本选择
    }
    drag.ghost.style.left = (event.clientX + 12) + "px";
    drag.ghost.style.top = (event.clientY + 14) + "px";
    const canvas = dsCanvas();
    const rect = canvas && canvas.getBoundingClientRect();
    const inside = !!rect && event.clientX >= rect.left && event.clientX <= rect.right &&
      event.clientY >= rect.top && event.clientY <= rect.bottom;
    if (inside !== drag.overCanvas) { // 进入画布：ghost 切「松开创建」态
      drag.overCanvas = inside;
      drag.ghost.classList.toggle("over", inside);
      drag.ghost.textContent = inside ? "松开创建：" + drag.type : drag.type;
    }
  }

  function dsLibDragEnd(event) {
    const drag = DS_LIB.drag;
    if (!drag) return;
    DS_LIB.drag = null;
    document.body.classList.remove("ds-lib-dragging");
    if (drag.ghost && drag.ghost.parentNode) drag.ghost.parentNode.removeChild(drag.ghost);
    if (!drag.ghost) return; // 未过阈值＝普通点按（提示走 click 委托）
    const canvas = dsCanvas();
    const rect = canvas && canvas.getBoundingClientRect();
    if (!rect || event.clientX < rect.left || event.clientX > rect.right ||
        event.clientY < rect.top || event.clientY > rect.bottom) {
      return; // 画布外松手＝取消
    }
    dsCreateBody(drag.type, dsToWorld(event.clientX - rect.left, event.clientY - rect.top));
  }

  // 右键「新建统一体」类型选择弹层（#ds-lib-menu：搜索＋类型列表；落点=DS.menuAt 右键世界坐标）
  function dsOpenTypePicker() {
    const menu = document.getElementById("ds-lib-menu");
    if (!menu) return;
    if (!DS_LIB.catalog) {
      dsStatusText("ds-status-check", DS_LIB.error ?
        "资源目录加载失败，无法选择类型（点资源库「重试」）" : "资源目录加载中，稍后再试");
      return;
    }
    const search = document.getElementById("ds-lib-menu-search");
    if (search) search.value = "";
    dsRenderTypePicker("");
    const canvas = dsCanvas();
    const at = DS.menuAt || { x: 40, y: 40 };
    menu.style.left = clamp(at.x * DS.view.zoom + DS.view.panX, 4,
      Math.max(4, (canvas ? canvas.clientWidth : 800) - 230)) + "px";
    menu.style.top = clamp(at.y * DS.view.zoom + DS.view.panY, 4,
      Math.max(4, (canvas ? canvas.clientHeight : 600) - 280)) + "px";
    menu.classList.remove("hidden");
    if (search) search.focus();
  }

  // 类型弹层列表（全部目录类型平铺；复用搜索匹配；点选即建体）
  function dsRenderTypePicker(query) {
    const list = document.getElementById("ds-lib-menu-list");
    if (!list) return;
    const data = DS_LIB.catalog || {};
    const html = [];
    (data.domains || []).forEach(function (dom) {
      (((data.types || {})[dom.key]) || []).forEach(function (meta) {
        if (!meta || !meta.type || !dsLibTypeMatch(meta, query)) return;
        html.push('<button type="button" class="ds-lib-menu-item" data-lib-menu-type="' + esc(String(meta.type)) +
          '" title="' + esc(dsLibTypeTitle(meta)) + '">' + esc(String(meta.label || meta.type)) +
          "<i>" + esc(String(meta.type)) + "</i></button>");
      });
    });
    list.innerHTML = html.length ? html.join("") :
      '<div class="ds-lib-hint">无匹配类型：清除搜索恢复全部。</div>';
  }

  // 右键「新建事件」：kind 登记 design.events[kind]（category/schema/version 骨架；compile 忽略 design 键）
  function dsAddEventKind() {
    dsSyncFromText();
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return designMsg("先载入当前图再新建事件");
    ensureDesignMeta(dsl);
    const kind = window.prompt("事件 kind（如 trade.tick）", "");
    if (kind === null || !kind.trim()) return;
    const key = kind.trim();
    if (dsl.design.events[key]) return designMsg("事件 kind 已存在：" + key);
    dsPushUndo("新建事件 " + key); // 任务 10a：事件 kind 登记前压撤销栈
    dsl.design.events[key] = { category: "", schema: [], version: 1 };
    dsRefreshAll();
    designMsg("事件 kind 已登记 design.events：" + key + "（category/schema 待补）");
  }

  // 右键「新建流」：流契约草稿——与任务 8 拖线草稿同字段（key=subject/FIFO/Bounded/Snapshot/64）
  function dsAddStreamContract() {
    dsSyncFromText();
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return designMsg("先载入当前图再新建流");
    const name = window.prompt("流名称", "");
    if (name === null || !name.trim()) return;
    const key = name.trim();
    if (dsStreamTaken(dsl, key)) return designMsg("流名已占用：" + key);
    if (!Array.isArray(dsl.streams)) dsl.streams = [];
    dsPushUndo("新建流 " + key); // 任务 10a：流契约草稿创建前压撤销栈
    dsl.streams.push({
      name: key,
      schema: [],
      key: "subject",
      order: "FIFO",
      buffer: "Bounded",
      semantics: "Snapshot",
      capacity: 64,
    });
    dsRefreshAll();
    designMsg("流契约已新建：" + key + "（草稿：subject/FIFO/Bounded/Snapshot/64）");
  }

  // 右键「新建函数」：函数区只读——展开＋提示（formulas/ 封存，仅可引用）
  function dsExpandFormulas() {
    DS_LIB.sec.formulas = true;
    const sec = document.querySelector('#ds-lib-body [data-lib-sec="formulas"]');
    if (sec) sec.classList.add("open");
    dsStatusText("ds-status-check", "函数库只读引用（formulas/ 封存，仅可引用）");
  }

  // 设计换装公共链（模板/空白共用）：深拷贝 → ensureDesignMeta（坐标/视口/分组/便签缺省）→
  // 视口恢复 → 文本框/树/卡片/小地图刷新 → 手动排布快照重置 → 自动校验；不动运行系统
  function dsAdoptDesign(dsl, message) {
    const next = (dsl && typeof dsl === "object") ? JSON.parse(JSON.stringify(dsl)) : null;
    if (!next) return designMsg("返回的 DSL 不合法，未载入");
    ensureDesignMeta(next);
    dsPushUndo("设计换装"); // 任务 10a：模板/空白换装前压撤销栈（Ctrl+Z 可整体回到旧设计）
    OPS.designDsl = next; // 唯一画布数据源切换（后续 dsCommitText/renderDesign 均以此为准）
    DS.sel = new Set();
    DS.linkSel = null;
    DS.issues = new Map();
    DS.freeLayout = JSON.parse(JSON.stringify(next.design.nodes)); // 手动排布快照重置为缺省布局
    dsRestoreView(next);
    const el = document.getElementById("design-json");
    if (el) el.value = JSON.stringify(next, null, 2);
    renderDesign(next);
    const nameEl = document.getElementById("ds-graph-name");
    if (nameEl) nameEl.textContent = String(next.name || "未命名设计");
    const versionEl = document.getElementById("ds-graph-version");
    if (versionEl) versionEl.textContent = String(next.version || "—");
    dsRefreshAll();
    dsValidate();
    designMsg(message);
  }

  // 模板载入链：确认 → GET /api/designer/template?name=（csv 模板先补 csv_path）→ 深拷贝为
  // OPS.designDsl → ensureDesignMeta → 视口/坐标初始化 → dsRefreshAll＋dsValidate
  async function dsLoadTemplate(name) {
    if (!name) return;
    const meta = ((DS_LIB.catalog && DS_LIB.catalog.templates) || []).find(function (tpl) {
      return tpl && String(tpl.name) === String(name);
    });
    const title = meta ? String(meta.title || name) : name;
    let query = "name=" + encodeURIComponent(name);
    if (String(name) === "csv") { // csv 模板必填 csv_path（后端 build_real_dsl）
      const path = window.prompt("CSV 行情文件路径（csv 模板必填）", "");
      if (path === null) return;
      if (!path.trim()) return designMsg("csv 模板需要 csv_path：已取消载入");
      query += "&csv_path=" + encodeURIComponent(path.trim());
    }
    if (!window.confirm("载入模板「" + title + "」将替换当前编辑中的设计（含未保存修改），确认继续？")) return;
    try {
      const dsl = await getJSON("/api/designer/template?" + query);
      dsAdoptDesign(dsl, "模板已载入：" + title + "（未挂载运行系统；校验/编译/应用走检查器）");
    } catch (err) {
      designMsg("模板载入失败：" + ((err && err.message) ? err.message : String(err)));
    }
  }

  // 新建空白设计：最小 DSL（name=未命名设计、version="1"、streams/bodies 空数组）→ 同换装链；
  // 空 streams 编译被后端拒绝（图必须声明 streams 列表）——validate 优雅降级为提示
  function dsBlankDesign() {
    if (!window.confirm("新建空白设计将替换当前编辑中的设计（含未保存修改），确认继续？")) return;
    dsAdoptDesign({
      version: "1",
      name: "未命名设计",
      streams: [], // 空 streams：compile 要求非空，校验提示引导先建流
      bodies: [],
    }, "空白设计已创建（未命名设计）：拖入统一体、右键新建流后再校验/编译");
  }

  // 资源库交互绑定（幂等 DS_LIB.bound）：搜索/折叠/★/拖拽/双击/模板/空白/分组/弹层/重试
  function dsBindLib() {
    if (DS_LIB.bound) return;
    const body = document.getElementById("ds-lib-body");
    if (!body) return;
    DS_LIB.bound = true;

    // 搜索：过滤「我的统一体」（类型/标签/描述/角色；空串恢复全部）
    const search = document.getElementById("ds-lib-search");
    if (search) search.addEventListener("input", function () {
      DS_LIB.query = String(search.value || "").trim();
      dsRenderLibTypes(dsLibStore("ds.fav", 20));
    });

    // 目录加载失败重试
    const retry = document.getElementById("ds-lib-retry");
    if (retry) retry.addEventListener("click", function () { dsFetchCatalog(); });

    // 条目事件委托：★ 切换 / 域分组折叠 / 区块折叠 / 分组行操作 / 新建分组 / 空白设计 /
    // 模板载入 / 条目点按提示
    body.addEventListener("click", function (event) {
      const target = event.target;
      if (!target || !target.closest) return;
      const star = target.closest(".ds-lib-star");
      if (star) { // ★ 收藏切换（≤20）
        event.stopPropagation();
        dsLibToggleFav(String(star.dataset.star || ""));
        return;
      }
      const domHead = target.closest(".ds-lib-dom-head");
      if (domHead) { // 「我的统一体」域分组展开/收起
        const key = String(domHead.dataset.libDom || "");
        DS_LIB.dom[key] = !DS_LIB.dom[key];
        dsRenderLibTypes(dsLibStore("ds.fav", 20));
        return;
      }
      const head = target.closest(".ds-lib-head");
      if (head) { // 区块折叠（DS_LIB.sec 记忆，重建保持）
        const sec = head.closest(".ds-lib-sec");
        const key = sec && sec.dataset ? String(sec.dataset.libSec) : "";
        if (key) {
          DS_LIB.sec[key] = !DS_LIB.sec[key];
          sec.classList.toggle("open", DS_LIB.sec[key]);
        }
        return;
      }
      const grpBtn = target.closest("[data-lib-grp]");
      if (grpBtn) { // 分组行：改名（prompt）/删除（confirm，仅删分组框）
        const idx = Number(grpBtn.dataset.libGrpIdx);
        if (String(grpBtn.dataset.libGrp) === "rename") dsLibRenameGroup(idx);
        else dsLibDeleteGroup(idx);
        return;
      }
      if (target.closest("#ds-lib-grp-new")) { // 新建分组/层（下拉 kind＋prompt 名称）
        dsLibNewGroup();
        return;
      }
      if (target.closest("#ds-lib-blank")) { // 新建空白设计（confirm）
        dsBlankDesign();
        return;
      }
      if (target.closest("#ds-lib-def-new")) { // 任务 8（P1-8）：新建定义（最小骨架 Draft → 记录模式）
        dsLibDefNew();
        return;
      }
      const defRow = target.closest(".ds-lib-def");
      if (defRow && defRow.dataset.defId) { // 任务 8（P1-8）：定义记录行 → 检查器记录模式（H2 表单入口）
        dsInspOpenRecord(String(defRow.dataset.defId));
        return;
      }
      const tpl = target.closest(".ds-lib-tpl");
      if (tpl) { // 模板载入（confirm → GET /api/designer/template）
        dsLoadTemplate(String(tpl.dataset.libTpl || ""));
        return;
      }
      const item = target.closest(".ds-lib-item");
      if (item && item.dataset.type) { // 点按提示（建体走拖拽/双击/右键弹层）
        const meta = (DS_LIB.typeMap && DS_LIB.typeMap[String(item.dataset.type)]) || null;
        dsStatusText("ds-status-check", meta ?
          "「" + String(meta.label || meta.type) + "」拖入画布建体 · 双击插入（复合体＝子体）" : "");
      }
    });

    // 双击条目：插入（选中复合体＝子体；否则顶层画布中心）
    body.addEventListener("dblclick", function (event) {
      const item = event.target.closest ? event.target.closest(".ds-lib-item[data-type]") : null;
      if (!item) return;
      event.preventDefault();
      dsInsertType(String(item.dataset.type || ""));
    });

    // 拖拽建体：pointerdown 记起点（过阈值才建 ghost）；move/up/cancel 全局收口
    body.addEventListener("pointerdown", function (event) {
      if (event.button !== 0) return;
      const target = event.target;
      const item = target.closest ? target.closest(".ds-lib-item[data-type]") : null;
      if (!item || !item.dataset.type) return;
      if (target.closest(".ds-lib-star")) return; // ★ 按钮不启动拖拽
      DS_LIB.drag = {
        type: String(item.dataset.type),
        sx: event.clientX,
        sy: event.clientY,
        ghost: null,
        overCanvas: false,
      };
    });
    document.addEventListener("pointermove", dsLibDragMove);
    document.addEventListener("pointerup", dsLibDragEnd);
    document.addEventListener("pointercancel", function () {
      const drag = DS_LIB.drag;
      DS_LIB.drag = null;
      document.body.classList.remove("ds-lib-dragging");
      if (drag && drag.ghost && drag.ghost.parentNode) drag.ghost.parentNode.removeChild(drag.ghost);
    });

    // 右键「新建统一体」类型选择弹层：搜索过滤＋点选建体（落点=DS.menuAt）
    const typeMenu = document.getElementById("ds-lib-menu");
    if (typeMenu) {
      const typeSearch = document.getElementById("ds-lib-menu-search");
      if (typeSearch) {
        typeSearch.addEventListener("input", function () {
          dsRenderTypePicker(String(typeSearch.value || "").trim());
        });
        typeSearch.addEventListener("keydown", function (event) { // Esc 收弹层（输入框内键盘拦截不冒泡）
          if (event.key !== "Escape") return;
          event.stopPropagation();
          typeMenu.classList.add("hidden");
        });
      }
      typeMenu.addEventListener("click", function (event) {
        const btn = event.target.closest ? event.target.closest("[data-lib-menu-type]") : null;
        if (!btn) return;
        typeMenu.classList.add("hidden");
        dsCreateBody(String(btn.dataset.libMenuType || ""), DS.menuAt || { x: 40, y: 40 });
      });
    }
  }

  /* ---------- v2.0 任务 10a：检查器——六页签框架（identity/state/io/fn/timer/fold）＋
       身份/角色页（id 重命名全图引用同步/label/类型角色只读/容器与纯组织徽章/父统一体/
       折叠/颜色 design.colors/备注 design.remarks/删除统一体）＋函数/参数/表达式页
       （TYPE_META params 形状逐键表单/表达式键试算/固定签名行/公式四族只读引用）；
       无选中=项目级设置（图名/版本/视图镜像/统计）、单选=六页签、多选=批量占位、
       连线选中=信息提示；事件驱动渲染（输入聚焦中跳过整体重绘，编辑提交=change） ---------- */

  // 检查器状态：激活页签键（与 index.html data-ds-insp 六值一一对应）、绑定幂等标记、
  // 一次性红字错误槽（重名/JSON 解析失败等）、试算回显、next_trigger 拉取序号（过期丢弃）
  const DS_INSP = {
    tab: "identity", // identity | state | io | modules | fn | timer | fold
    bound: false,
    error: "",
    trigSeq: 0, // 任务 10b：timer 页 /api/telemetry 拉取令牌（渲染翻页/换体后旧响应作废）
    batchMsg: "", // 任务 10d：批量面板反馈行（动作计数写入，重绘保留；换选择集清空）
    batchSig: "", // 任务 10d：批量面板选择集签名（换组清 batchMsg）
    record: null, // 任务 8（P1-8）：定义记录模式快照（{id,status,rev,version,definition,…}；null=画布模式）
    recErr: "", // 任务 8：记录模式内联红字（409 冲突/校验失败；成功提交后清）
    fixtures: null, // 任务 8：GET /api/designer/fixtures 缓存（fn.ref 下拉数据源）
    fnSample: "{}", // 任务 8：fn.expr 试跑样本 state（会话记忆，不进模型/记录）
    fnCheckTimer: 0, // 任务 8：fn.expr 语法即时校验防抖句柄（400ms）
  };

  // 颜色值净化：仅接受 #rgb/#rrggbb/#rrggbbaa 形状（防 style 注入；其余忽略）
  function dsInspHex(value) {
    return /^#[0-9a-fA-F]{3,8}$/.test(String(value || "")) ? String(value) : "";
  }

  // 表达式型参数键判定：键名含 expr/expression/lambda/formula → 表达式文本域＋试算
  function dsInspExprKey(key) {
    return /expr|expression|lambda|formula/i.test(String(key || ""));
  }

  // 页签按钮激活态同步（index.html 六个 data-ds-insp 按钮与 DS_INSP.tab 单一真源）
  function dsInspTabsSync() {
    document.querySelectorAll("#designer [data-ds-insp]").forEach(function (btn) {
      btn.classList.toggle("on", String(btn.dataset.dsInsp) === DS_INSP.tab);
    });
  }

  // 选中体解析（含复合子体递归）：返回 {body, parent} 或 null——身份/函数页数据入口
  function dsInspFindBody(dsl, id) {
    let found = null;
    const walk = function (nodes, parent) {
      (nodes || []).forEach(function (node) {
        if (found || !node) return;
        if (String(node.id) === id) {
          found = { body: node, parent: parent || null };
          return;
        }
        if (node.children) walk(node.children, node);
      });
    };
    walk((dsl || {}).bodies, null);
    return found;
  }

  // 定时注册计数（bodies[].timers ＋复合子体递归）——项目级统计行数据
  function dsInspTimerCount(dsl) {
    let n = 0;
    const walk = function (nodes) {
      (nodes || []).forEach(function (node) {
        if (node && Array.isArray(node.timers)) n += node.timers.length;
        if (node && node.children) walk(node.children);
      });
    };
    walk((dsl || {}).bodies);
    return n;
  }

  // 检查器渲染总入口：dsRefreshAll/dsPaintSel 事件驱动调用；输入聚焦中跳过整体重绘
  // （提交走 change/blur 链路局部生效）；渲染规则——无选中=项目级、单选=六页签、
  // 多选（≥2）=批量占位、连线选中=信息提示（切换目标见各提示行）
  function dsRenderInspector() {
    const box = document.getElementById("ds-insp-body");
    if (!box) return;
    const active = document.activeElement;
    if (active && box.contains(active) && active !== box &&
        active.closest && active.closest("input, textarea, select")) {
      return; // 输入聚焦中不整体重绘（防打断输入；失焦/提交后自然恢复同步）
    }
    dsInspTabsSync();
    const dsl = OPS.designDsl;
    let html = "";
    if (DS_INSP.record) { // 任务 8（P1-8）：定义记录模式——三页绑定记录，其余页签提示
      const rec = DS_INSP.record;
      if (DS_INSP.tab === "identity") html = dsInspRecIdentityHtml(rec);
      else if (DS_INSP.tab === "fn") html = dsInspRecFnHtml(rec);
      else if (DS_INSP.tab === "modules") html = dsInspRecModulesHtml(rec);
      else html = dsInspRecHintHtml();
      html = dsInspRecBarHtml(rec) + html;
    } else if (DS.linkSel) {
      html = '<div class="ds-insp-hint">已选中连线：流 <b>' + esc(String(DS.linkSel.stream)) +
        "</b>（右键连线可删除；编辑订阅关系走各体检查器）</div>";
    } else if (DS.sel.size === 0) {
      html = dsInspProjectHtml(dsl);
    } else if (DS.sel.size === 1) {
      const id = Array.from(DS.sel)[0];
      const hit = dsInspFindBody(dsl, id);
      if (!hit) {
        html = '<div class="ds-insp-hint">选中的统一体不在当前图中：' + esc(id) + "</div>";
      } else if (DS_INSP.tab === "identity") {
        html = dsInspIdentityHtml(dsl, hit);
      } else if (DS_INSP.tab === "fn") {
        html = dsInspFnHtml(dsl, hit);
      } else if (DS_INSP.tab === "state") {
        html = dsInspStateHtml(dsl, hit); // 任务 10b：State Schema 页（六槽/local_state/展示字段/快照 slot）
      } else if (DS_INSP.tab === "io") {
        html = dsInspIoHtml(dsl, hit); // 任务 10b：订阅/产出页（流引用/过滤注/背压/缺契约草稿）
      } else if (DS_INSP.tab === "modules") {
        html = dsInspModulesHtml(hit.body, String(hit.body.type || "") === "composite"); // 任务 8（P1-8）：模块开关页
      } else if (DS_INSP.tab === "timer") {
        html = dsInspTimerHtml(dsl, hit); // 任务 10b：定时注册页（timers 编辑/拆分预览/next_trigger）
      } else {
        html = dsInspFoldHtml(dsl, hit); // 任务 10c：折叠/版本/快照页（提升降合/版本只读/快照视图/删除检验）
      }
    } else {
      html = dsInspBatchHtml(dsl); // 任务 10d：多选批量面板（仅顶层作用；嵌套子体跳过「仅顶层」）
    }
    if (DS_INSP.error) {
      html += '<div class="ds-insp-err">' + esc(DS_INSP.error) + "</div>";
      DS_INSP.error = ""; // 一次性红字槽：显示后即清
    }
    box.innerHTML = html;
    if (DS_INSP.tab === "timer" && !DS.linkSel && DS.sel.size === 1 && !DS_INSP.record) {
      dsInspNextTrigger(); // 任务 10b：timer 页 next_trigger 只读拉取（/api/telemetry；拿不到回落任务 11 提示，不造运行时数据）
    }
  }

  // 一次性红字提示（重命名冲突/参数 JSON 解析失败）：写槽＋强制重绘显示（渲染后自动清槽）
  function dsInspError(message) {
    DS_INSP.error = String(message);
    dsRenderInspector();
  }

  // 项目级设置（无选中）：图名/版本（dsl.name/version，与顶栏显示同步）＋视图镜像开关
  // （与画布工具组 #ds-grid-t/#ds-snap-t 同源 DS.view）＋统计行（体/流契约/定时注册）
  function dsInspProjectHtml(dsl) {
    if (!dsl || typeof dsl !== "object") {
      return '<div class="ds-insp-hint">尚未载入设计：进入设计模式自动载入当前图。</div>';
    }
    let html = '<div class="ds-insp-field"><label>图名</label>' +
      '<input data-ds-insp-field="graph-name" value="' + esc(String(dsl.name || "")) + '" spellcheck="false"></div>';
    html += '<div class="ds-insp-field"><label>版本</label>' +
      '<input data-ds-insp-field="graph-version" value="' + esc(String(dsl.version || "")) + '" spellcheck="false"></div>';
    html += '<div class="ds-insp-field"><label>视图</label><span class="ds-insp-ops">' +
      '<button type="button" data-ds-insp-btn="grid"' + (DS.view.grid ? ' class="on"' : "") + '>网格</button>' +
      '<button type="button" data-ds-insp-btn="snap"' + (DS.view.snap ? ' class="on"' : "") + '>吸附</button>' +
      "</span></div>";
    html += '<div class="ds-insp-stats">统一体 ' + (dsl.bodies || []).length +
      " · 流契约 " + (dsl.streams || []).length +
      " · 定时注册 " + dsInspTimerCount(dsl) + "</div>";
    html += '<div class="ds-insp-hint">未选中统一体＝项目级设置；点选卡片进入六页签详情；' +
      "Ctrl+Z 撤销 / Ctrl+Y 重做（快照栈上限 100）。</div>";
    return html;
  }

  // 身份/角色页：id（重命名全图引用同步＋重名红字拒绝）/label/类型只读（目录 role/desc＋
  // 容器/纯组织徽章）/父统一体只读（顶层「—」）/折叠开关/颜色/备注/删除统一体
  function dsInspIdentityHtml(dsl, hit) {
    const body = hit.body;
    const id = String(body.id);
    const type = String(body.type || "");
    const meta = (DS_LIB.typeMap && DS_LIB.typeMap[type]) || null;
    const role = String((meta && meta.role) || body.role || "");
    const desc = String((meta && meta.desc) || "");
    const kids = (body.children || []).length;
    const node = ((dsl.design || {}).nodes || {})[id] || {};
    const color = String((((dsl.design || {}).colors) || {})[id] || "");
    const remarks = String((((dsl.design || {}).remarks) || {})[id] || "");
    const folded = dsCardFold(body, node);
    let html = '<div class="ds-insp-field"><label>id</label>' +
      '<input data-ds-insp-field="id" value="' + esc(id) + '" spellcheck="false"></div>';
    html += '<div class="ds-insp-field"><label>名称</label>' +
      '<input data-ds-insp-field="label" value="' + esc(String(body.label || "")) + '"></div>';
    html += '<div class="ds-insp-field"><label>类型</label><span class="ds-insp-ro"><b>' + esc(type) + "</b>";
    if (type === "composite") html += '<em class="ds-insp-badge">容器</em>';
    if (type === "forwarder") html += '<em class="ds-insp-badge pure">纯组织</em>';
    html += "</span></div>";
    if (role) html += '<div class="ds-insp-field"><label>角色</label><span class="ds-insp-ro">' +
      esc(role) + "</span></div>";
    html += '<div class="ds-insp-field"><label>version</label>' + // 任务 8（P1-8）：语义版本（缺省=编译期 ensure_skeleton 0.1.0）
      '<input data-ds-insp-field="version" value="' + esc(String(body.version || "")) +
      '" spellcheck="false" placeholder="0.1.0"></div>';
    html += '<div class="ds-insp-field"><label>schemaVersion</label>' + // 任务 8（P1-8）：元模型版本（缺省=store SCHEMA_VERSION）
      '<input data-ds-insp-field="schemaVersion" value="' + esc(String(body.schemaVersion || "")) +
      '" spellcheck="false" placeholder="按定义库口径"></div>';
    if (desc) html += '<div class="ds-insp-desc">' + esc(desc) + "</div>";
    if (hit.parent) {
      html += '<div class="ds-insp-field"><label>父统一体</label><span class="ds-insp-ro">' +
        esc(String(hit.parent.label || hit.parent.id)) + "（" + esc(String(hit.parent.id)) + "）</span></div>";
    } else {
      html += '<div class="ds-insp-field"><label>父统一体</label><span class="ds-insp-ro">—</span></div>';
    }
    html += '<div class="ds-insp-field"><label>折叠</label><span class="ds-insp-ops">' +
      (kids
        ? '<button type="button" data-ds-insp-btn="fold"' + (folded ? ' class="on"' : "") + '>' +
          (folded ? "已折叠" : "展开中") + "</button>"
        : '<span class="ds-insp-ro">—（无子体）</span>') +
      "</span></div>";
    html += '<div class="ds-insp-field"><label>颜色</label>' +
      '<input type="color" data-ds-insp-field="color" value="' +
      (dsInspHex(color) || "#1b2634") + '"><span class="ds-insp-ro">标题条</span></div>';
    html += '<div class="ds-insp-field"><label>备注</label>' +
      '<textarea data-ds-insp-field="remarks" rows="2">' + esc(remarks) + "</textarea></div>";
    html += '<div class="ds-insp-ops"><button type="button" class="ds-insp-danger" data-ds-insp-btn="delete">' +
      "删除统一体</button></div>";
    return html;
  }

  // 函数/参数/表达式页：fn 节置顶（任务 8：fn.ref 下拉/fn.expr 试跑）＋TYPE_META params
  // 形状逐键表单（布尔=勾选、数字=数字框、数组/对象=JSON 文本域、表达式键=表达式文本
  // 域＋试算）＋固定签名行＋公式四族只读引用
  function dsInspFnHtml(dsl, hit) {
    const body = hit.body;
    const type = String(body.type || "");
    const meta = (DS_LIB.typeMap && DS_LIB.typeMap[type]) || null;
    const params = (body.params && typeof body.params === "object") ? body.params : {};
    const defaults = (meta && meta.params && typeof meta.params === "object") ? meta.params : {};
    const keys = Object.keys(defaults); // 目录默认键先列（显示顺序稳定）
    Object.keys(params).forEach(function (key) {
      if (keys.indexOf(key) < 0) keys.push(key); // 体上已有而目录没有的键随后列
    });
    let html = dsInspFnSectionHtml(body); // 任务 8（P1-8）：fn 节（ref 下拉取 fixtures＋expr 即时校验＋试跑）
    if (meta) {
      html += '<div class="ds-insp-field"><label>类型参数</label><span class="ds-insp-ro">' +
        esc(String(meta.label || type)) + "（" + keys.length + " 键）</span></div>";
    }
    keys.forEach(function (key) {
      const has = Object.prototype.hasOwnProperty.call(params, key);
      const value = has ? params[key] : defaults[key];
      html += '<div class="ds-insp-field"><label>' + esc(key) + '</label><span class="ds-insp-stack">';
      if (dsInspExprKey(key)) { // 表达式键：文本域＋语法提示＋试算（POST /api/designer/expression）
        html += '<textarea data-ds-insp-param="' + esc(key) + '" rows="2" spellcheck="false">' +
          esc(String(value === undefined || value === null ? "" : value)) + "</textarea>" +
          '<button type="button" class="ds-insp-eval-btn" data-ds-insp-btn="eval" data-ds-key="' + esc(key) +
          '">试算</button>' +
          '<span class="ds-insp-eval-out" data-ds-eval-out="' + esc(key) +
          '">AST 白名单安全求值（完整控制台见底部·表达式页签）</span>';
      } else if (typeof value === "boolean") {
        html += '<input type="checkbox" data-ds-insp-param="' + esc(key) + '"' + (value ? " checked" : "") + ">";
      } else if (typeof value === "number") {
        html += '<input type="number" step="any" data-ds-insp-param="' + esc(key) + '" value="' + String(value) + '">';
      } else if (Array.isArray(value) || (value && typeof value === "object")) {
        html += '<textarea data-ds-insp-param="' + esc(key) + '" rows="2" spellcheck="false">' +
          esc(JSON.stringify(value)) + "</textarea>";
      } else {
        html += '<input data-ds-insp-param="' + esc(key) + '" value="' +
          esc(String(value === undefined || value === null ? "" : value)) + '" spellcheck="false">';
      }
      html += "</span></div>";
    });
    if (!keys.length) {
      html += '<div class="ds-insp-hint">该类型（' + esc(type) + "）无 params 可编辑。</div>";
    }
    html += dsInspFormulasHtml(); // 固定签名行已随上方 fn 节（任务 8）渲染，此处不再重复
    return html;
  }

  // 公式四族只读引用（catalog.formulas.families）：族名＋函数计数＋title 函数清单；
  // 目录未加载时提示（进入设计模式自动拉取 /api/designer/catalog）
  function dsInspFormulasHtml() {
    const formulas = (DS_LIB.catalog && DS_LIB.catalog.formulas) || null;
    if (!formulas || !Array.isArray(formulas.families)) {
      return '<div class="ds-insp-hint">函数目录未加载（formulas/ 封存，仅可引用）。</div>';
    }
    let html = '<div class="ds-insp-sub">公式引用（只读 · formulas/ 封存，仅可引用）</div>';
    formulas.families.forEach(function (fam) {
      const names = (fam.functions || []).map(function (fn) { return String(fn.name); });
      html += '<div class="ds-insp-ro ds-insp-fam" title="' + esc(names.join(" · ")) + '">' +
        esc(String(fam.name || fam.key || "")) + "<i>" + names.length + " 函数 · " +
        esc(String(fam.key || "")) + "</i></div>";
    });
    return html;
  }

  /* ---------- v2.0 任务 10b：检查器三页签填充——
       State Schema 页：六槽摘要（composite local_state 键按 L/E/C/B/S/V 分组，键
       归类镜像 config/slots.py 两阶段（精确→子串）；每键一行键名＋默认值摘要；简单
       体提示状态由类型定义）；展示字段自定义（design.display_fields[id] 复选，候选＝
       local_state 键或类型 params 键，卡片 State 行 dsStateSummary 优先读取）；composite
       local_state 键值编辑（增键/删键/改默认值——值按 JSON 解析、失败回落字符串并提
       示）；快照 slot 只读（graph.py DSL 体节点无快照槽键——六槽为编译产物，视图见底
       部面板）。订阅/产出页：流引用两列（行删✕＋datalist 加行允许新名）；订阅过滤只
       读注（DSL subscribe 为纯字符串列表，无对象订阅形态——过滤由路由体 dispatch
       kinds/subjects 在图内实现）；背压参数（引用流契约行 semantics/key/order 只读、
       buffer/capacity 可编辑写 dsl.streams——契约影响全部引用方）；缺契约一键草稿
       （subject/FIFO/Bounded/Snapshot/64，补齐后按钮组消失）。定时注册页：timers 条
       目编辑（kind 下拉源＝目录 timer_kinds、interval 引擎时间单位秒、end_time 空＝
       无限期、child＝children 选项；DSL 仅 composite 工厂消费 timers，叶子只读）；
       子体拆分预览（只读：折叠态代理 <child>::<kind> 挂父体名下、展开态按 child 拆
       timer_specs；目标不在 children 标警示——折叠到时路由失败、展开静默跳过）；
       next_trigger 只读（/api/telemetry timers.entries/log，拿不到提示应用后于底部
       定时器堆页签查看）。所有编辑统一 dsPushUndo → 写回 → dsRefreshAll → 自动
       dsValidate ---------- */

  // 六槽键归类（镜像 config/slots.py SLOTS patterns：先精确匹配、再子串匹配，未命中＝未归类）
  const DS_SLOTS = [
    ["L", ["buf", "window", "last_weights", "ema", "closes", "history", "returns"]],
    ["E", ["pool", "positions", "orders", "accounts"]],
    ["C", ["children"]],
    ["B", ["bindings"]],
    ["S", ["count", "acc", "hist", "gauge"]],
    ["V", ["cov", "ranks", "weights"]],
  ];

  function dsSlotOf(key) {
    const text = String(key || "");
    for (let s = 0; s < DS_SLOTS.length; s += 1) {
      if (DS_SLOTS[s][1].indexOf(text) >= 0) return DS_SLOTS[s][0]; // 阶段 1：精确命中
    }
    for (let s = 0; s < DS_SLOTS.length; s += 1) {
      for (let p = 0; p < DS_SLOTS[s][1].length; p += 1) {
        if (text.indexOf(DS_SLOTS[s][1][p]) >= 0) return DS_SLOTS[s][0]; // 阶段 2：子串命中
      }
    }
    return "";
  }

  // 键默认值摘要（紧凑 JSON；undefined→「—」）：六槽分组行/state_schema 只读展示用
  function dsInspValueText(value) {
    if (value === undefined) return "—";
    try {
      return JSON.stringify(value);
    } catch (err) {
      return String(value);
    }
  }

  // State Schema 页：六槽摘要＋composite local_state 键值编辑＋展示字段复选＋快照 slot 只读
  function dsInspStateHtml(dsl, hit) {
    const body = hit.body;
    const id = String(body.id);
    const type = String(body.type || "");
    const isComposite = type === "composite";
    const local = (body.local_state && typeof body.local_state === "object" && !Array.isArray(body.local_state))
      ? body.local_state : {};
    const keys = Object.keys(local);
    let html = '<div class="ds-insp-desc">状态 Schema：' + esc(type) + "（" +
      (isComposite ? "composite local_state 深拷贝入 state" : "状态由类型定义") + "）</div>";
    // 六槽摘要（L/E/C/B/S/V）：composite local_state 键分组；简单体状态由类型定义提示
    html += '<div class="ds-insp-sub">六槽摘要（L/E/C/B/S/V · 键归类镜像 slots.py）</div>';
    if (!isComposite) {
      html += '<div class="ds-insp-hint">状态由类型定义，应用后六槽（L/E/C/B/S/V）可见。</div>';
    } else if (!keys.length) {
      html += '<div class="ds-insp-hint">local_state 为空（仅 routed/unmatched/children 内建键）。</div>';
    } else {
      const buckets = { L: [], E: [], C: [], B: [], S: [], V: [], U: [] };
      keys.forEach(function (key) {
        buckets[dsSlotOf(key) || "U"].push(key);
      });
      DS_SLOTS.forEach(function (slot) {
        const rows = buckets[slot[0]];
        if (!rows.length) return;
        html += '<div class="ds-insp-slot"><b>' + slot[0] + " 槽</b>";
        rows.forEach(function (key) {
          html += '<i>' + esc(key) + " = " + esc(dsInspValueText(local[key])) + "</i>";
        });
        html += "</div>";
      });
      if (buckets.U.length) { // 未归类键单列（与 slots.py classify_key 未命中一致，不硬塞）
        html += '<div class="ds-insp-slot"><b>未归类</b>';
        buckets.U.forEach(function (key) {
          html += '<i>' + esc(key) + " = " + esc(dsInspValueText(local[key])) + "</i>";
        });
        html += "</div>";
      }
    }
    if (body.state_schema !== undefined) { // DSL 体节点既有 state_schema 键：只读展示（T4 纯组织禁声明由校验把关）
      html += '<div class="ds-insp-ro">state_schema（只读）：<b>' + esc(dsInspValueText(body.state_schema)) + "</b></div>";
    }
    if (body.container && typeof body.container === "object" &&
        body.container.local_state_schema !== undefined) { // 容器注解键（graph.py _container_view 口径）
      html += '<div class="ds-insp-ro">container.local_state_schema（只读）：<b>' +
        esc(dsInspValueText(body.container.local_state_schema)) + "</b></div>";
    }
    // composite local_state 键值编辑：增键（名称＋默认值）/删键✕/改默认值
    if (isComposite) {
      html += '<div class="ds-insp-sub">local_state 编辑（写 body.local_state）</div>';
      keys.forEach(function (key) {
        html += '<div class="ds-insp-row"><b title="键名">' + esc(key) + "</b>" +
          '<input data-ds-insp-ls="' + esc(key) + '" value="' + esc(dsInspValueText(local[key])) +
          '" spellcheck="false" title="默认值：按 JSON 解析，失败回落字符串">' +
          '<button type="button" class="ds-insp-x" data-ds-insp-btn="ls-del" data-ds-key="' + esc(key) +
          '" title="删除键">✕</button></div>';
      });
      if (!keys.length) html += '<div class="ds-insp-hint">（尚无键）</div>';
      html += '<div class="ds-insp-row"><input data-ds-insp-ls="@@new-key" placeholder="新键名" spellcheck="false">' +
        '<input data-ds-insp-ls="@@new-value" placeholder="默认值（JSON 或字符串）" spellcheck="false">' +
        '<button type="button" class="ds-insp-x" data-ds-insp-btn="ls-add" title="新增键">＋</button></div>';
      html += '<div class="ds-insp-hint">值按 JSON 解析、失败回落字符串并提示；改默认值即写 body.local_state。</div>';
    }
    // 展示字段自定义（design.display_fields[id] 复选）：候选＝local_state 键或类型 params 键 ∪ 既有勾选
    ensureDesignMeta(dsl);
    const fields = Array.isArray(dsl.design.display_fields[id]) ? dsl.design.display_fields[id].map(String) : [];
    let cand = isComposite ? keys.slice() : [];
    if (!isComposite) {
      const meta = (DS_LIB.typeMap && DS_LIB.typeMap[type]) || null;
      const defaults = (meta && meta.params && typeof meta.params === "object") ? meta.params : {};
      cand = Object.keys(defaults);
      Object.keys((body.params && typeof body.params === "object") ? body.params : {}).forEach(function (key) {
        if (cand.indexOf(key) < 0) cand.push(key);
      });
    }
    fields.forEach(function (key) {
      if (cand.indexOf(key) < 0) cand.push(key); // 既有勾选键（候选外）也列出，可取消勾选
    });
    html += '<div class="ds-insp-sub">展示字段自定义（design.display_fields[' + esc(id) + "]）</div>";
    if (!cand.length) {
      html += '<div class="ds-insp-hint">无可选字段（' + (isComposite ? "先给 local_state 增键" : "该类型无 params") + "）。</div>";
    } else {
      cand.forEach(function (key) {
        html += '<label class="ds-insp-row ds-insp-check"><input type="checkbox" data-ds-insp-field="display" data-ds-key="' +
          esc(key) + '"' + (fields.indexOf(key) >= 0 ? " checked" : "") + "><b>" + esc(key) + "</b></label>";
      });
      html += '<div class="ds-insp-hint">勾选字段只影响卡片 State 摘要行（非空时只显示所列字段）；状态结构不变。</div>';
    }
    // 快照 slot（只读）：graph.py DSL 体节点无快照槽键——六槽为编译产物（slots.six_slot_view
    // 在 compile_view.snapshot_slots），设计侧仅指向底部面板
    html += '<div class="ds-insp-sub">快照 slot（只读）</div>';
    html += '<div class="ds-insp-ro">—（DSL 体节点无快照槽键；六槽为编译产物，视图见底部面板）</div>';
    return html;
  }

  // 订阅/产出页：流引用两列（行删✕＋datalist 加行允许新名——新名无契约进缺契约草稿组）、
  // 订阅过滤只读注、复合体并集派生注、背压参数（buffer/capacity 写 dsl.streams 契约）、
  // 缺契约一键草稿（subject/FIFO/Bounded/Snapshot/64，补齐后按钮组消失）
  function dsInspIoHtml(dsl, hit) {
    const body = hit.body;
    const isComposite = String(body.type || "") === "composite";
    const subs = ((body.subscribe) || []).map(String);
    const prods = ((body.produce) || []).map(String);
    const streamList = (Array.isArray(dsl.streams) ? dsl.streams : []).filter(function (spec) {
      return spec && typeof spec === "object";
    });
    const colHtml = function (names, side) { // 单列渲染：既有行（✕ 删）＋加行（datalist＝既有流名）
      let html = names.map(function (name) {
        return '<div class="ds-insp-row"><b title="' + esc(name) + '">' + esc(name) + "</b>" +
          '<button type="button" class="ds-insp-x" data-ds-insp-btn="ref-del" data-ds-side="' + side +
          '" data-ds-key="' + esc(name) + '" title="移除引用">✕</button></div>';
      }).join("");
      if (!names.length) html += '<div class="ds-insp-hint">（空）</div>';
      html += '<div class="ds-insp-row"><input data-ds-insp-ref="' + side +
        '" list="ds-insp-streams" placeholder="流名（可新名）" spellcheck="false">' +
        '<button type="button" class="ds-insp-x" data-ds-insp-btn="ref-add" data-ds-side="' + side +
        '" title="新增引用">＋</button></div>';
      return html;
    };
    let html = '<datalist id="ds-insp-streams">' + streamList.map(function (spec) {
      return '<option value="' + esc(String(spec.name)) + '"></option>';
    }).join("") + "</datalist>";
    html += '<div class="ds-insp-cols"><div class="ds-insp-col"><div class="ds-insp-sub">订阅</div>' +
      colHtml(subs, "subscribe") + '</div><div class="ds-insp-col"><div class="ds-insp-sub">产出</div>' +
      colHtml(prods, "produce") + "</div></div>";
    if (isComposite) { // graph.py _apply_common 不覆盖复合体端口：编译端口由子体并集派生
      html += '<div class="ds-insp-hint">复合统一体编译端口由子体并集派生（本层 subscribe/produce 为设计侧声明）。</div>';
    }
    // 订阅过滤（只读）：DSL subscribe 为纯字符串列表（typesystem _string_list），无对象过滤形态
    html += '<div class="ds-insp-sub">订阅过滤（只读）</div>';
    html += '<div class="ds-insp-hint">DSL 订阅为纯流名列表（无对象订阅/过滤字段）；订阅过滤由路由体（composite dispatch kinds/subjects）在图内实现。</div>';
    // 背压参数：引用流契约行（semantics/key/order 只读；buffer/capacity 可编辑写 dsl.streams）
    const refs = [];
    subs.concat(prods).forEach(function (name) {
      if (refs.indexOf(name) < 0) refs.push(name);
    });
    html += '<div class="ds-insp-sub">背压参数（引用流契约）</div>';
    const missing = [];
    refs.forEach(function (name) {
      const spec = streamList.find(function (item) { return String(item.name) === name; });
      if (!spec) {
        missing.push(name); // 无契约引用 → 缺契约草稿组
        return;
      }
      html += '<div class="ds-insp-contract" title="契约影响全部引用方"><b>' + esc(name) + "</b>" +
        '<span class="ds-insp-ro"><i>' + esc(String(spec.semantics || "—")) + " · " +
        esc(String(spec.order || "—")) + " · key " + esc(String(spec.key || "—")) + "</i></span>" +
        '<select data-ds-insp-contract="buffer" data-ds-key="' + esc(name) + '" title="buffer（写 dsl.streams）">' +
        ["Bounded", "Latest"].map(function (opt) {
          return '<option value="' + opt + '"' + (String(spec.buffer) === opt ? " selected" : "") + ">" + opt + "</option>";
        }).join("") + "</select>" +
        '<input type="number" min="1" step="1" data-ds-insp-contract="capacity" data-ds-key="' + esc(name) +
        '" value="' + esc(String(num(spec.capacity, 64))) + '" title="capacity（写 dsl.streams）"></div>';
    });
    if (refs.length) {
      html += '<div class="ds-insp-hint">buffer/capacity 写 dsl.streams 契约（契约影响全部引用方）；semantics/key/order 只读。</div>';
    } else {
      html += '<div class="ds-insp-hint">（无引用流）</div>';
    }
    // 缺流契约：一键草稿（与任务 8 拖线/右键新建流同字段；补齐后本组消失）
    if (missing.length) {
      html += '<div class="ds-insp-sub">缺流契约（一键草稿）</div>';
      missing.forEach(function (name) {
        html += '<div class="ds-insp-row"><b>' + esc(name) + '</b><i>未声明</i>' +
          '<button type="button" data-ds-insp-btn="stream-draft" data-ds-key="' + esc(name) +
          '" title="补契约草稿：subject/FIFO/Bounded/Snapshot/64">生成草稿</button></div>';
      });
    }
    return html;
  }

  // 定时注册页：timers 条目编辑（composite 专属——DSL 仅 _factory_composite 消费 timers；
  // 叶子只读展示）＋子体拆分预览（只读）＋next_trigger 只读（异步拉取回落任务 11 提示）
  function dsInspTimerHtml(dsl, hit) {
    const body = hit.body;
    const id = String(body.id);
    const isComposite = String(body.type || "") === "composite";
    const timers = Array.isArray(body.timers) ? body.timers : [];
    const kids = ((body.children) || []).map(function (kid) {
      return kid ? String(kid.id) : "";
    }).filter(Boolean);
    const catalogKinds = (DS_LIB.catalog && Array.isArray(DS_LIB.catalog.timer_kinds))
      ? DS_LIB.catalog.timer_kinds.map(String) : [];
    let html = '<datalist id="ds-insp-kinds">' + catalogKinds.map(function (kind) {
      return '<option value="' + esc(kind) + '"></option>';
    }).join("") + "</datalist>";
    html += '<div class="ds-insp-desc">timers 声明（' + timers.length +
      " 条）——interval 为引擎时间单位（秒）；DSL 仅 composite 编译消费。</div>";
    if (!isComposite) {
      timers.forEach(function (spec) { // 叶子体：只读展示（计入注册表视图，不产生运行时注册）
        spec = (spec && typeof spec === "object") ? spec : {};
        html += '<div class="ds-insp-ro">kind <b>' + esc(String(spec.kind || "—")) + "</b> · interval " +
          esc(dsInspValueText(spec.interval === undefined ? 1.0 : spec.interval)) + " · end_time " +
          esc(dsInspValueText(spec.end_time === undefined ? null : spec.end_time)) + "</div>";
      });
      if (!timers.length) html += '<div class="ds-insp-hint">（无定时声明）</div>';
      html += '<div class="ds-insp-hint">非复合体的 DSL timers 仅计入注册表视图（designer._timer_registry），不产生运行时注册；运行时定时由类型自身实现。</div>';
    } else {
      timers.forEach(function (spec, idx) {
        spec = (spec && typeof spec === "object") ? spec : {};
        const kind = String(spec.kind || "");
        const interval = spec.interval === undefined ? 1.0 : spec.interval;
        const endTime = (spec.end_time === undefined || spec.end_time === null) ? "" : spec.end_time;
        const child = spec.child !== undefined ? String(spec.child)
          : (spec.body_id !== undefined ? String(spec.body_id) : ""); // graph.py 派发目标口径
        const badTarget = kids.indexOf(child) < 0; // 目标不在 children（含空＝派发本体）
        let childOptions = '<option value="">—派发本体—</option>';
        kids.forEach(function (kid) {
          childOptions += '<option value="' + esc(kid) + '"' + (child === kid ? " selected" : "") + ">" + esc(kid) + "</option>";
        });
        if (child && badTarget) {
          childOptions += '<option value="' + esc(child) + '" selected>' + esc(child) + "（不在 children）</option>";
        }
        html += '<div class="ds-insp-timer-row' + (badTarget ? " ds-insp-bad" : "") + '">' +
          '<div class="ds-insp-row"><b>#' + (idx + 1) + "</b>" +
          '<input data-ds-insp-timer="kind" data-ds-idx="' + idx + '" list="ds-insp-kinds" value="' + esc(kind) +
          '" spellcheck="false" title="kind（下拉源＝目录 timer_kinds，可自填新 kind）">' +
          '<button type="button" class="ds-insp-x" data-ds-insp-btn="timer-del" data-ds-idx="' + idx +
          '" title="删除该条">✕</button></div>' +
          '<div class="ds-insp-row">' +
          '<label class="ds-insp-mini">interval<input type="number" step="any" min="0.0001" data-ds-insp-timer="interval" data-ds-idx="' + idx +
          '" value="' + esc(String(interval)) + '" title="引擎时间单位（秒）"></label>' +
          '<label class="ds-insp-mini">end_time<input type="number" step="any" data-ds-insp-timer="end_time" data-ds-idx="' + idx +
          '" value="' + esc(String(endTime)) + '" placeholder="空＝无限期"></label>' +
          '<label class="ds-insp-mini">child<select data-ds-insp-timer="child" data-ds-idx="' + idx + '">' +
          childOptions + "</select></label></div>";
        if (badTarget) {
          html += '<div class="ds-insp-bad-txt">派发目标「' + esc(child || "（本体）") +
            "」不在 children：折叠态到时路由失败（child_table 缺）、展开态不注册（_expand_body 静默跳过）。</div>";
        }
        html += "</div>";
      });
      if (!timers.length) html += '<div class="ds-insp-hint">（无定时声明）</div>';
      html += '<div class="ds-insp-row"><input data-ds-insp-timer="new-kind" list="ds-insp-kinds" placeholder="新 kind（如 score.tick）" spellcheck="false">' +
        '<button type="button" class="ds-insp-x" data-ds-insp-btn="timer-add" title="新增定时声明（interval 1.0）">＋</button></div>';
    }
    // 子体拆分预览（只读）：折叠态＝父体名下代理 <child>::<kind>；展开态＝按 child 拆 timer_specs
    if (isComposite && timers.length) {
      html += '<div class="ds-insp-sub">子体拆分预览（只读）</div>';
      const node = (dsl.design && dsl.design.nodes && dsl.design.nodes[id]) || null;
      const folded = dsCardFold(body, node); // 当前设计折叠态（design.nodes[id].fold 优先）
      timers.forEach(function (spec) {
        spec = (spec && typeof spec === "object") ? spec : {};
        const kind = String(spec.kind || "");
        const childId = String(spec.child || spec.body_id || id); // graph.py/sdk 派发目标口径
        const inKids = kids.indexOf(childId) >= 0;
        html += '<div class="ds-insp-ro"><b>' + esc(kind) + "</b> → " + esc(childId) + "：" +
          "折叠态＝父体名下代理 kind " + esc(childId + "::" + kind) + "；" +
          (inKids ? "展开态＝拆至子体 timer_specs（" + esc(childId) + "）"
            : "展开态＝不注册（目标不在 child_table）") +
          "（当前态：" + (folded ? "折叠" : "展开") + "）</div>";
      });
    }
    // next_trigger 只读（/api/telemetry 异步拉取；拿不到回落任务 11 提示，不造运行时数据）
    html += '<div class="ds-insp-sub">next_trigger（只读 · /api/telemetry）</div>';
    html += '<div class="ds-insp-ro" data-ds-insp-nexttrig data-ds-id="' + esc(id) + '">读取中…</div>';
    return html;
  }

  // 体后代 id 集（含自身）：next_trigger 匹配 /api/telemetry 注册体（折叠＝父体代理、展开＝子体直挂）
  function dsInspSelfAndKidsIds(body) {
    const ids = [String((body && body.id) || "")];
    const walk = function (nodes) {
      (nodes || []).forEach(function (node) {
        if (!node) return;
        ids.push(String(node.id));
        if (node.children) walk(node.children);
      });
    };
    walk((body && body.children) || []);
    return ids;
  }

  // next_trigger 只读拉取（timer 页）：读 /api/telemetry 既有结构（run.py telemetry 的
  // timers={now,entries,log}）——按体（自身＋后代）匹配 entries，展示 kind/next/最近
  // publish 日志时刻；无匹配/请求失败/渲染已翻页 → 过期丢弃或回落「应用后于底部定时器
  // 堆页签查看（任务 11）」；不轮询、不造运行时数据
  async function dsInspNextTrigger() {
    const box = document.getElementById("ds-insp-body");
    const slot = box && box.querySelector("[data-ds-insp-nexttrig]");
    if (!slot) return;
    const dsl = OPS.designDsl;
    const hit = (dsl && DS.sel.size === 1) ? dsInspFindBody(dsl, Array.from(DS.sel)[0]) : null;
    if (!hit) return;
    const ids = dsInspSelfAndKidsIds(hit.body);
    const token = (DS_INSP.trigSeq = DS_INSP.trigSeq + 1);
    try {
      const tel = await getJSON("/api/telemetry");
      if (token !== DS_INSP.trigSeq || !slot.isConnected) return; // 渲染已翻页/换体：丢弃过期响应
      const timers = (tel && tel.timers && typeof tel.timers === "object") ? tel.timers : {};
      const entries = Array.isArray(timers.entries) ? timers.entries : [];
      const logs = Array.isArray(timers.log) ? timers.log : [];
      const now = num(timers.now, num(tel && tel.now, 0));
      const rows = entries.filter(function (entry) {
        return entry && ids.indexOf(String(entry.body)) >= 0;
      });
      if (!rows.length) {
        slot.textContent = "—（运行态无该体（含子体）定时注册；应用后于底部定时器堆页签查看，任务 11）";
        return;
      }
      slot.innerHTML = rows.map(function (entry) {
        const bodyId = String(entry.body);
        const kind = String(entry.kind || "");
        let last = null;
        for (let i = logs.length - 1; i >= 0; i -= 1) { // 最近一次 publish（到时触发）日志时刻
          const item = logs[i];
          if (item && String(item.action) === "publish" && String(item.body_id) === bodyId &&
              String(item.kind) === kind) {
            last = num(item.ts, 0);
            break;
          }
        }
        return "<i>" + esc(bodyId) + " :: " + esc(kind) + " → next " + num(entry.next, 0).toFixed(3) +
          "（now " + now.toFixed(3) + "）" + (last === null ? "" : " · 最近触发 " + last.toFixed(3)) + "</i>";
      }).join("");
    } catch (err) {
      if (token === DS_INSP.trigSeq && slot.isConnected) {
        slot.textContent = "—（telemetry 不可用：" + err.message + "；应用后于底部定时器堆页签查看，任务 11）";
      }
    }
  }

  // State 页 local_state 默认值提交（change）：JSON 解析优先、失败回落字符串并在提示区
  // 标注（@@ 前缀＝新增行输入，不随 change 提交——「＋」按钮统一提交）
  function dsInspLsCommit(input, dsl) {
    const key = String(input.dataset.dsInspLs || "");
    if (key.indexOf("@@") === 0) return;
    if (DS.sel.size !== 1) return;
    const hit = dsInspFindBody(dsl, Array.from(DS.sel)[0]);
    const body = hit && hit.body;
    const local = (body && body.local_state && typeof body.local_state === "object" &&
      !Array.isArray(body.local_state)) ? body.local_state : null;
    if (!local || !Object.prototype.hasOwnProperty.call(local, key)) return;
    let value;
    try {
      value = JSON.parse(String(input.value));
    } catch (err) {
      value = String(input.value); // 解析失败回落字符串（提示区标注）
      designMsg("local_state." + key + " 值非 JSON，已按字符串写入");
    }
    dsPushUndo("local_state 值 " + key); // 任务 10b：local_state 默认值变更前压撤销栈
    local[key] = value;
    dsRefreshAll();
    dsValidate();
  }

  // State 页 local_state 新增键（「＋」读新增行两输入：键名＋默认值）
  function dsInspLsAdd(dsl, hit) {
    const body = hit.body;
    const box = document.getElementById("ds-insp-body");
    const nameInput = box && box.querySelector('[data-ds-insp-ls="@@new-key"]');
    const valueInput = box && box.querySelector('[data-ds-insp-ls="@@new-value"]');
    const key = nameInput ? String(nameInput.value || "").trim() : "";
    if (!key) return dsInspError("新键名不能为空");
    const local = (body.local_state && typeof body.local_state === "object" &&
      !Array.isArray(body.local_state)) ? body.local_state : {};
    if (Object.prototype.hasOwnProperty.call(local, key)) return dsInspError("local_state 键已存在：" + key);
    let value = "";
    const raw = valueInput ? String(valueInput.value || "") : "";
    if (raw) {
      try {
        value = JSON.parse(raw);
      } catch (err) {
        value = raw; // 解析失败回落字符串（提示区标注）
        designMsg("local_state." + key + " 默认值非 JSON，已按字符串写入");
      }
    }
    dsPushUndo("local_state 增 " + key); // 任务 10b：local_state 增键前压撤销栈
    body.local_state = local;
    local[key] = value;
    dsRefreshAll();
    dsValidate();
    designMsg("已增 local_state 键：" + key);
  }

  // State 页 local_state 删键（行✕）
  function dsInspLsDel(dsl, hit, btn) {
    const key = String(btn.dataset.dsKey || "");
    const body = hit.body;
    const local = (body.local_state && typeof body.local_state === "object" &&
      !Array.isArray(body.local_state)) ? body.local_state : null;
    if (!local || !Object.prototype.hasOwnProperty.call(local, key)) return;
    dsPushUndo("local_state 删 " + key); // 任务 10b：local_state 删键前压撤销栈
    delete local[key];
    dsRefreshAll();
    dsValidate();
    designMsg("已删 local_state 键：" + key);
  }

  // io 页流引用新增（「＋」读同行输入；datalist＝既有流名，允许新名——新名无契约进缺契约草稿组）
  function dsInspRefAdd(dsl, hit, btn) {
    const side = String(btn.dataset.dsSide || "") === "produce" ? "produce" : "subscribe";
    const body = hit.body;
    const box = document.getElementById("ds-insp-body");
    const input = box && box.querySelector('[data-ds-insp-ref="' + side + '"]');
    const name = input ? String(input.value || "").trim() : "";
    if (!name) return dsInspError("流名不能为空");
    const list = ((body[side]) || []).map(String);
    if (list.indexOf(name) >= 0) return dsInspError((side === "produce" ? "产出" : "订阅") + "已引用该流：" + name);
    dsPushUndo("新增" + (side === "produce" ? "产出" : "订阅") + " " + name); // 任务 10b：流引用新增前压撤销栈
    body[side] = list.concat([name]);
    dsRefreshAll();
    dsValidate();
    designMsg("已写 " + String(body.id) + "." + side + "：" + name);
  }

  // io 页流引用删除（行✕）
  function dsInspRefDel(dsl, hit, btn) {
    const side = String(btn.dataset.dsSide || "") === "produce" ? "produce" : "subscribe";
    const name = String(btn.dataset.dsKey || "");
    const body = hit.body;
    const list = ((body[side]) || []).map(String);
    if (list.indexOf(name) < 0) return;
    dsPushUndo("移除" + (side === "produce" ? "产出" : "订阅") + " " + name); // 任务 10b：流引用删除前压撤销栈
    body[side] = list.filter(function (item) { return item !== name; });
    dsRefreshAll();
    dsValidate();
    designMsg("已移除 " + String(body.id) + "." + side + "：" + name);
  }

  // io 页背压参数提交（change）：buffer（Bounded/Latest）/capacity（正整数）写 dsl.streams
  // 契约（契约影响全部引用方）；解析失败不写回＋红字
  function dsInspContractCommit(input, dsl) {
    const field = String(input.dataset.dsInspContract || "");
    const name = String(input.dataset.dsKey || "");
    const spec = (Array.isArray(dsl.streams) ? dsl.streams : []).find(function (item) {
      return item && typeof item === "object" && String(item.name) === name;
    });
    if (!spec) return dsInspError("流契约不存在：" + name);
    if (field === "buffer") {
      const value = String(input.value) === "Latest" ? "Latest" : "Bounded";
      if (String(spec.buffer) === value) return;
      dsPushUndo("缓冲 " + name); // 任务 10b：stream.buffer 变更前压撤销栈
      spec.buffer = value;
    } else if (field === "capacity") {
      const parsed = parseInt(String(input.value), 10);
      if (!isFinite(parsed) || parsed < 1) {
        return dsInspError("capacity 必须为正整数（当前 " + String(input.value) + "，未写回）");
      }
      if (num(spec.capacity, 64) === parsed) return;
      dsPushUndo("容量 " + name); // 任务 10b：stream.capacity 变更前压撤销栈
      spec.capacity = parsed;
    } else {
      return;
    }
    dsRefreshAll();
    dsValidate();
    designMsg("流契约已更新：" + name + "（契约影响全部引用方）");
  }

  // io 页缺契约一键草稿（subject/FIFO/Bounded/Snapshot/64——与任务 8 拖线/右键新建流同字段）
  function dsInspStreamDraft(dsl, btn) {
    const name = String(btn.dataset.dsKey || "");
    if (!name) return;
    if ((Array.isArray(dsl.streams) ? dsl.streams : []).some(function (spec) {
      return spec && String(spec.name) === name;
    })) {
      return dsInspError("流契约已存在：" + name);
    }
    dsPushUndo("补流契约 " + name); // 任务 10b：缺契约草稿创建前压撤销栈
    if (!Array.isArray(dsl.streams)) dsl.streams = [];
    dsl.streams.push({
      name: name,
      schema: [],
      key: "subject",
      order: "FIFO",
      buffer: "Bounded",
      semantics: "Snapshot",
      capacity: 64,
    });
    dsRefreshAll();
    dsValidate();
    designMsg("流契约草稿已补：" + name + "（subject/FIFO/Bounded/Snapshot/64）");
  }

  // timer 页条目字段提交（change）：kind（非空）/interval（正数·引擎时间秒）/end_time
  // （空＝None 无限期）/child（children 选项，空＝派发本体）；解析失败不写回＋红字
  function dsInspTimerCommit(input, dsl) {
    const field = String(input.dataset.dsInspTimer || "");
    if (field.indexOf("new-") === 0) return; // 新增行输入不随 change 提交（「＋」按钮统一提交）
    const idx = parseInt(String(input.dataset.dsIdx), 10);
    if (DS.sel.size !== 1) return;
    const hit = dsInspFindBody(dsl, Array.from(DS.sel)[0]);
    const body = hit && hit.body;
    const timers = (body && Array.isArray(body.timers)) ? body.timers : null;
    if (!timers || !isFinite(idx) || idx < 0 || idx >= timers.length) return;
    const spec = timers[idx];
    if (!spec || typeof spec !== "object") return;
    if (field === "kind") {
      const kind = String(input.value || "").trim();
      if (!kind) return dsInspError("定时 kind 不能为空（未写回）");
      if (String(spec.kind || "") === kind) return;
      dsPushUndo("定时 kind " + kind); // 任务 10b：timers.kind 变更前压撤销栈
      spec.kind = kind;
    } else if (field === "interval") {
      const parsed = parseFloat(String(input.value));
      if (!isFinite(parsed) || parsed <= 0) {
        return dsInspError("interval 必须为正数（引擎时间单位秒；未写回）");
      }
      if (num(spec.interval, 1.0) === parsed) return;
      dsPushUndo("定时周期 " + String(body.id)); // 任务 10b：timers.interval 变更前压撤销栈
      spec.interval = parsed;
    } else if (field === "end_time") {
      const raw = String(input.value || "").trim();
      let value = null;
      if (raw) {
        const parsed = parseFloat(raw);
        if (!isFinite(parsed)) return dsInspError("end_time 必须为数字或留空（未写回）");
        value = parsed;
      }
      const current = (spec.end_time === undefined || spec.end_time === null) ? null : num(spec.end_time, 0);
      if (current === value) return;
      dsPushUndo("定时 end_time " + String(body.id)); // 任务 10b：timers.end_time 变更前压撤销栈
      spec.end_time = value;
    } else if (field === "child") {
      const value = String(input.value || "");
      const effective = spec.child !== undefined ? String(spec.child)
        : (spec.body_id !== undefined ? String(spec.body_id) : "");
      if (effective === value) return;
      dsPushUndo("定时派发 " + String(body.id)); // 任务 10b：timers.child 变更前压撤销栈
      if (value) spec.child = value;
      else delete spec.child; // 空＝派发本体（graph.py 口径 child||body_id||体id）
      delete spec.body_id; // 旧别名键归一：以 child 单键为准
    } else {
      return;
    }
    dsRefreshAll();
    dsValidate();
    designMsg("timers 已更新：" + String(body.id));
  }

  // timer 页新增条目（「＋」读新增行 kind；interval 缺省 1.0＝graph.py 口径、child 缺省第一子体）
  function dsInspTimerAdd(dsl, hit) {
    const body = hit.body;
    const box = document.getElementById("ds-insp-body");
    const input = box && box.querySelector('[data-ds-insp-timer="new-kind"]');
    const kind = input ? String(input.value || "").trim() : "";
    if (!kind) return dsInspError("定时 kind 不能为空（下拉选目录 timer_kinds 或自填）");
    const timers = Array.isArray(body.timers) ? body.timers : [];
    const kid = (((body.children) || []).map(function (c) { return c ? String(c.id) : ""; })
      .filter(Boolean))[0] || "";
    dsPushUndo("增定时 " + kind); // 任务 10b：timers 增条目前压撤销栈
    const spec = { kind: kind, interval: 1.0 };
    if (kid) spec.child = kid;
    timers.push(spec);
    body.timers = timers;
    dsRefreshAll();
    dsValidate();
    designMsg("已增定时声明：" + kind + "（interval 1.0" + (kid ? " · child " + kid : "") + "）");
  }

  // timer 页删除条目（行✕）
  function dsInspTimerDel(dsl, hit, btn) {
    const body = hit.body;
    const idx = parseInt(String(btn.dataset.dsIdx), 10);
    const timers = Array.isArray(body.timers) ? body.timers : null;
    if (!timers || !isFinite(idx) || idx < 0 || idx >= timers.length) return;
    dsPushUndo("删定时 " + String(body.id) + "#" + (idx + 1)); // 任务 10b：timers 删条目前压撤销栈
    timers.splice(idx, 1);
    if (!timers.length) delete body.timers; // 空列表不落键（T4 纯组织检查按真值判断）
    dsRefreshAll();
    dsValidate();
    designMsg("已删定时条目 #" + (idx + 1));
  }

  /* ---------- v2.0 任务 10c：折叠/版本/快照页（fold 页签单选填充）——
       折叠展开（与画布双击/身份页同键 design.nodes[id].fold、同链 dsInspFoldToggle）；
       提升复合体（顶层简单体 → 包一层 composite：id=<体id>.grp（dsAllBodyIds 去重）、
       label 继承原体、role=container、folded=true（折叠容器编译口径，与 clean.hotspot 典范
       同构；画布展开走视图折叠键）、children=[原体原样（id 不变）]、
       dispatch 由子体订阅流 schema kinds 自动派生 [{child,kinds}]（未声明流回落流名）、
       timers 迁为 [{child,kind,
       interval,end_time?}]、local_state={}；design.nodes 新复合体=原坐标偏移（-20/-40），
       原体节点保坐标）；降合（composite → 子体逐个升顶层：id/订阅/产出/params 原样、
       timers 迁回对应子体 timers +=（附叶体编译不注册运行时警示）、dispatch/local_state
       随复合体移除（前后快照入重构记录留证）、design.nodes 子体=复合体坐标＋级联偏移
       ＋复合体四键元数据清理、DS.sel 切首个升顶层子体）；双向强制重构记录
       design.refactors.push({kind,from_dsl,to_dsl,note})（前后快照 JSON 深拷贝；发布时
       publish_with_refactors 逐条 record_refactor 入账）；版本只读行（发布/回滚操作
       走顶栏/命令面板打开发布对话框，任务 12）；快照视图（composite=local_state 键值只读清单＋编译产物快照
       视图见底部面板；简单体=只读提示）；删除检验（复用身份页删除公共函数
       dsInspDeleteBody 同键分发，删后自动 dsValidate 一行摘要）。提交链统一：确认框 →
       ensureDesignMeta → from_dsl 深拷贝 → dsPushUndo → 变换 → refactors.push →
       dsRefreshAll → dsValidate。多选时 dsRenderInspector 走批量占位，不进本页。 ---------- */
  function dsInspFoldHtml(dsl, hit) {
    const body = hit.body;
    const id = String(body.id);
    const isComposite = String(body.type || "") === "composite";
    const kids = ((body.children) || []).length;
    const node = ((((dsl.design || {}).nodes) || {})[id]) || {};
    const folded = dsCardFold(body, node);
    let html = '<div class="ds-insp-desc">折叠/版本/快照 · ' + esc(id) +
      "（" + esc(String(body.type || "—")) + "）</div>";
    // 折叠展开：与画布双击/身份页同键同链（design.nodes[id].fold；dsCardFold 读体 folded）
    html += '<div class="ds-insp-field"><label>折叠</label><span class="ds-insp-ops">' +
      (kids
        ? '<button type="button" data-ds-insp-btn="fold"' + (folded ? ' class="on"' : "") + ">" +
          (folded ? "已折叠" : "展开中") + "</button>"
        : '<span class="ds-insp-ro">—（无子体）</span>') +
      "</span></div>";
    // 提升复合体（仅顶层简单体）／降合（仅复合体）：DSL 级 composite 化/子体展开＋强制重构记录
    if (isComposite) {
      html += '<div class="ds-insp-field"><label>降合</label><span class="ds-insp-ops">' +
        '<button type="button" data-ds-insp-btn="demote">降合：子体展开升顶层</button></span></div>';
      html += '<div class="ds-insp-hint">' + kids + " 个子体展开为顶层统一体（id/订阅/产出/params 原样）；" +
        "timers 迁回对应子体——叶体 timers 仅计入注册表视图、编译不注册运行时，如需运行时定时请保持复合体；" +
        "dispatch/local_state 随复合体移除（前后快照入重构记录留证）。</div>";
    } else if (!hit.parent) {
      html += '<div class="ds-insp-field"><label>提升</label><span class="ds-insp-ops">' +
        '<button type="button" data-ds-insp-btn="promote">提升为复合体</button></span></div>';
      html += '<div class="ds-insp-hint">包一层 composite（' + esc(id) + ".grp）原体降为子体（id 不变）；" +
        "dispatch 由子体订阅流 schema 自动派生；重构记录入队（发布时入账）。</div>";
    } else {
      html += '<div class="ds-insp-field"><label>提升/降合</label>' +
        '<span class="ds-insp-ro">—（复合子体不支持提升）</span></div>';
    }
    // 版本只读行：dsl.version（发布/回滚走顶栏与命令面板打开的发布对话框，任务 12）
    html += '<div class="ds-insp-field"><label>版本</label><span class="ds-insp-ro">' +
      esc(String(dsl.version || "—")) + "（只读；发布/回滚走顶栏与命令面板的发布对话框）</span></div>";
    // 快照视图（只读）：composite=local_state 键值清单；简单体=只读提示
    html += '<div class="ds-insp-sub">快照视图（只读）</div>';
    if (isComposite) {
      const local = (body.local_state && typeof body.local_state === "object" &&
        !Array.isArray(body.local_state)) ? body.local_state : {};
      const lsKeys = Object.keys(local);
      if (!lsKeys.length) {
        html += '<div class="ds-insp-hint">local_state 为空（内建仅 children/routed/unmatched）。</div>';
      } else {
        lsKeys.forEach(function (key) {
          html += '<div class="ds-insp-ro">' + esc(key) + " = " +
            esc(dsInspValueText(local[key])) + "</div>";
        });
      }
      html += '<div class="ds-insp-hint">键值只读（编辑走 State Schema 页）；编译产物快照视图见底部面板。</div>';
    } else {
      html += '<div class="ds-insp-hint">简单体无 local_state 快照段；编译产物快照视图见底部面板。</div>';
    }
    // 删除检验（删后自动 validate）：与身份页删除同键 data-ds-insp-btn="delete"（公共函数 dsInspDeleteBody）
    html += '<div class="ds-insp-ops"><button type="button" class="ds-insp-danger" ' +
      'data-ds-insp-btn="delete">删除检验（删后自动校验）</button></div>';
    return html;
  }

  // 提升复合体（顶层简单体 → 包一层 composite）：新 composite={id:<体id>.grp（dsAllBodyIds
  // 去重）、type:"composite"、label 继承原体、role:"container"、folded:true（折叠容器编译
  // 口径，与 clean.hotspot 典范同构——validate 无 L4 展开警告；画布展开走视图折叠键）、
  // children:[原体原样（id 不变）]、dispatch:[{child:原体id,kinds:订阅流 schema kinds}]
  // （由子体 subscribe×dsl.streams schema 自动派生，未声明流回落流名；folded 路由按 kind
  // 命中，E-PORT-09 可达）、timers:[{child,kind,interval,end_time?}]（原体 timers 迁移，
  // 迁毕清叶键）、local_state:{}}；design.nodes 新复合体=原坐标偏移（-20/-40）、原体节点
  // 保坐标；强制重构记录 refactors.push({kind:"promote",from_dsl,to_dsl,note})（前后深拷贝快照）
  function dsInspPromote(dsl, hit) {
    const body = hit.body;
    const id = String(body.id);
    if (String(body.type || "") === "composite") return dsInspError("复合体不支持二次提升：" + id);
    if (hit.parent) return dsInspError("提升仅支持顶层简单体（复合子体：" + id + "）");
    if (!window.confirm("提升统一体「" + String(body.label || id) + "」为复合体？（包一层 composite：" +
      id + ".grp；原体降为子体；重构记录入队，发布时入账）")) return;
    ensureDesignMeta(dsl); // 元数据/重构队列缺省补齐（design 可能被手改 JSON 蚕食）
    const fromDsl = JSON.parse(JSON.stringify(dsl)); // 重构前快照（from_dsl 深拷贝）
    dsPushUndo("提升 " + id + " 为复合体"); // 任务 10c：变换前压撤销栈（变换整体可回退）
    const taken = dsAllBodyIds(dsl);
    let newId = id + ".grp";
    while (taken.has(newId)) newId += ".grp"; // <体id>.grp 命名去重（撞全体 id 集即追加后缀）
    const schemaKinds = {}; // 流名 → schema kinds（未声明流回落流名本身）
    ((dsl.streams) || []).forEach(function (stream) {
      if (!stream || !stream.name) return;
      schemaKinds[String(stream.name)] = ((Array.isArray(stream.schema) && stream.schema.length)
        ? stream.schema : [stream.name]).map(function (kind) { return String(kind); });
    });
    const kinds = []; // dispatch kinds＝子体订阅流的 schema kinds（folded 路由按 kind 命中）
    (((body.subscribe) || []).forEach(function (name) {
      (schemaKinds[String(name)] || [String(name)]).forEach(function (kind) {
        if (kinds.indexOf(kind) < 0) kinds.push(kind);
      });
    }));
    const composite = {
      id: newId,
      type: "composite",
      label: String(body.label || id),
      role: "container",
      folded: true, // 折叠容器编译口径（与 clean.hotspot 典范同构；画布展开走视图折叠键）
      children: [body], // 原体节点原样降为子体（id/订阅/产出/params 不变）
      dispatch: [{ child: id, kinds: kinds }], // 由子体订阅流 schema kinds 自动派生
      local_state: {},
    };
    if (Array.isArray(body.timers) && body.timers.length) {
      composite.timers = body.timers.map(function (spec) { // 迁为复合体注册：{child,kind,interval,end_time?}
        const timer = { child: id, kind: String(spec && spec.kind), interval: num(spec && spec.interval, 1.0) };
        if (spec && spec.end_time !== undefined && spec.end_time !== null) timer.end_time = spec.end_time;
        return timer;
      });
      delete body.timers; // 迁毕清叶键（叶 timers 仅注册表视图，composite 编译才消费）
    }
    const at = (dsl.bodies || []).indexOf(body);
    if (at >= 0) dsl.bodies[at] = composite; // 原位替换（保持 bodies 顺序）
    else dsl.bodies.push(composite);
    const node = dsl.design.nodes[id] || { x: 0, y: 0 }; // 原体节点保坐标（ensureDesignMeta 已铺开）
    dsl.design.nodes[newId] = { x: num(node.x, 0) - 20, y: num(node.y, 0) - 40 }; // 新复合体=原坐标偏移
    dsl.design.refactors.push({
      kind: "promote",
      from_dsl: fromDsl,
      to_dsl: JSON.parse(JSON.stringify(dsl)), // 重构后快照（to_dsl 深拷贝）
      note: "提升 " + id + " 为复合体",
    });
    DS.sel.delete(id);
    DS.sel.add(newId); // 选择切至新复合体（检查器/画布跟随）
    dsRefreshAll();
    dsValidate(); // 变换后自动校验（一行摘要入状态栏）
    designMsg("已提升 " + id + " 为复合体：" + newId + "（重构记录入队，发布时入账）");
  }

  // 降合（composite → 子体逐个升顶层，confirm）：children 原样提升（id/订阅/产出/params 不变）、
  // timers [{child,kind,interval,end_time?}] 迁回对应子体 timers +=（kind/interval/end_time；
  // 目标不在 children 的坏目标跳过）、dispatch/local_state 随复合体移除（前后快照入重构记录
  // 留证）、design.nodes 子体=复合体坐标＋级联偏移（与 ensureDesignMeta 铺开网格同距）、
  // 复合体 design.nodes/colors/remarks/display_fields 四键清理、嵌套降合外层悬空
  // dispatch/timers 引用清理、DS.sel 切首个升顶层子体；
  // 强制重构记录 refactors.push({kind:"demote",from_dsl,to_dsl,note})
  function dsInspDemote(dsl, hit) {
    const body = hit.body;
    const id = String(body.id);
    if (String(body.type || "") !== "composite") return dsInspError("降合仅支持复合体：" + id);
    const kids = (body.children) || [];
    if (!kids.length) return dsInspError("复合体无子体可降合：" + id);
    const container = (hit.parent && Array.isArray(hit.parent.children))
      ? hit.parent.children : dsl.bodies; // 顶层 bodies／嵌套复合体 children 同路径原位展开
    const at = container.indexOf(body);
    if (at < 0) return dsInspError("降合失败：未在容器内找到复合体 " + id);
    if (!window.confirm("降合复合体「" + String(body.label || id) + "」？（" + kids.length +
      " 个子体展开升顶层；timers 迁回子体（叶体仅注册表视图）；dispatch/local_state 移除；重构记录入队）")) return;
    ensureDesignMeta(dsl); // 元数据/重构队列缺省补齐（design 可能被手改 JSON 蚕食）
    const fromDsl = JSON.parse(JSON.stringify(dsl)); // 重构前快照（from_dsl 深拷贝）
    dsPushUndo("降合 " + id + "，展开 " + kids.length + " 子体"); // 任务 10c：变换前压撤销栈
    const node = dsl.design.nodes[id] || {};
    const baseX = num(node.x, 0);
    const baseY = num(node.y, 0);
    const timers = Array.isArray(body.timers) ? body.timers : [];
    let migrated = 0;
    kids.forEach(function (kid) { // timers 迁回对应子体：{child,kind,interval,end_time?} → 子体 timers +=
      if (!kid || typeof kid !== "object") return;
      const kidId = String(kid.id || "");
      if (!kidId) return;
      timers.forEach(function (spec) {
        if (!spec || typeof spec !== "object") return;
        const target = String(spec.child || spec.body_id || ""); // 迁移目标（坏目标＝不在 children：跳过）
        if (target !== kidId) return;
        const list = Array.isArray(kid.timers) ? kid.timers : [];
        const timer = { kind: String(spec.kind), interval: num(spec.interval, 1.0) };
        if (spec.end_time !== undefined && spec.end_time !== null) timer.end_time = spec.end_time;
        list.push(timer);
        kid.timers = list;
        migrated += 1;
      });
    });
    const promoted = kids.slice(); // 升顶层子体清单（原节点原样：id/订阅/产出/params 不变）
    container.splice.apply(container, [at, 1].concat(promoted)); // 原位展开（保持顺序）
    if (hit.parent && Array.isArray(hit.parent.dispatch)) {
      hit.parent.dispatch = hit.parent.dispatch.filter(function (rule) { // 嵌套降合：外层悬空引用清理
        return !(rule && String(rule.child) === id);
      });
    }
    if (hit.parent && Array.isArray(hit.parent.timers)) {
      hit.parent.timers = hit.parent.timers.filter(function (spec) { // 嵌套降合：外层定时悬空引用清理
        return !(spec && String(spec.child || spec.body_id || "") === id);
      });
    }
    promoted.forEach(function (kid, i) {
      const kidId = String((kid && kid.id) || "");
      if (!kidId) return;
      dsl.design.nodes[kidId] = { // 子体=复合体坐标＋级联偏移（与 ensureDesignMeta 铺开网格同距）
        x: baseX + Math.floor(i / 4) * 260,
        y: baseY + (i % 4) * 120,
      };
    });
    ["nodes", "colors", "remarks", "display_fields"].forEach(function (key) { // 复合体四键元数据清理
      if (dsl.design[key] && typeof dsl.design[key] === "object") delete dsl.design[key][id];
    });
    dsl.design.refactors.push({
      kind: "demote",
      from_dsl: fromDsl,
      to_dsl: JSON.parse(JSON.stringify(dsl)), // 重构后快照（to_dsl 深拷贝）
      note: "降合 " + id + "，展开 " + promoted.length + " 子体",
    });
    DS.sel.delete(id);
    if (promoted.length && promoted[0] && promoted[0].id) {
      DS.sel.add(String(promoted[0].id)); // 选择切至首个升顶层子体
    }
    dsRefreshAll();
    dsValidate(); // 变换后自动校验（一行摘要入状态栏）
    const skipped = timers.length - migrated;
    designMsg("已降合 " + id + "：" + promoted.length + " 子体升顶层" +
      (timers.length
        ? "（timers 迁回 " + migrated + " 条" + (skipped ? "、坏目标跳过 " + skipped + " 条" : "") +
          "；叶体仅注册表视图，编译不注册运行时）"
        : "") +
      "（重构记录入队，发布时入账）");
  }

  // id 重命名：全图引用同步——bodies/children id、composite dispatch[].child、
  // design.nodes/colors/remarks/display_fields 元数据键、DS.sel 选择集；重名/空白红字拒绝
  function dsInspRename(dsl, hit, input) {
    const fromId = String(hit.body.id);
    const toId = String(input.value || "").trim();
    if (!toId) return dsInspError("id 不能为空（原名 " + fromId + "）");
    if (toId === fromId) return;
    if (/\s/.test(toId)) return dsInspError("id 不能含空白字符：" + toId);
    if (dsAllBodyIds(dsl).has(toId)) return dsInspError("id 已存在：" + toId);
    ensureDesignMeta(dsl); // 元数据键同步前补缺省（design 可能被手改 JSON 蚕食）
    dsPushUndo("重命名 " + fromId + " → " + toId); // 任务 10a：重命名前压撤销栈（引用同步整体可回退）
    const walkIds = function (nodes) {
      (nodes || []).forEach(function (node) {
        if (node && String(node.id) === fromId) node.id = toId; // 顶层与复合子体 id
        if (node && node.children) walkIds(node.children);
      });
    };
    walkIds(dsl.bodies);
    const walkDispatch = function (nodes) {
      (nodes || []).forEach(function (node) {
        if (node && Array.isArray(node.dispatch)) {
          node.dispatch.forEach(function (rule) {
            if (rule && String(rule.child) === fromId) rule.child = toId; // 转发规则引用同步
          });
        }
        if (node && node.children) walkDispatch(node.children);
      });
    };
    walkDispatch(dsl.bodies);
    ["nodes", "colors", "remarks", "display_fields"].forEach(function (key) { // 元数据键同步
      const bag = dsl.design[key];
      if (bag && typeof bag === "object" && Object.prototype.hasOwnProperty.call(bag, fromId)) {
        bag[toId] = bag[fromId];
        delete bag[fromId];
      }
    });
    if (DS.sel.has(fromId)) { // 选择集跟随（重命名后检查器保持选中态）
      DS.sel.delete(fromId);
      DS.sel.add(toId);
    }
    dsRefreshAll();
    dsValidate();
    designMsg("已重命名 " + fromId + " → " + toId + "（引用与元数据键已同步）");
  }

  // 折叠开关（身份页按钮）：design.nodes[id].fold 翻转写回（与画布双击折叠同键）
  function dsInspFoldToggle(dsl, hit) {
    const id = String(hit.body.id);
    ensureDesignMeta(dsl);
    const node = dsl.design.nodes[id] || (dsl.design.nodes[id] = { x: 0, y: 0 });
    dsPushUndo("折叠切换 " + id); // 任务 10a：折叠态变更前压撤销栈
    node.fold = !dsCardFold(hit.body, node);
    dsRefreshAll();
  }

  // 删除统一体公共函数（身份页删除/任务 10c 折叠页删除检验共用，confirm）：顶层/复合
  // children 摘除＋草稿前缀产出流无引用级联清契约（任务 8 保守规则）＋元数据键清理＋
  // 选择集退出 → 刷新＋自动校验（一行摘要入状态栏）
  function dsInspDeleteBody(dsl, hit) {
    const body = hit.body;
    const id = String(body.id);
    if (!window.confirm("删除统一体「" + String(body.label || id) + "」？其草稿流契约将按无引用规则级联清理。")) return;
    ensureDesignMeta(dsl); // 元数据键清理前补缺省（design 可能被手改 JSON 蚕食）
    dsPushUndo("删除统一体 " + id); // 任务 10a：删除前压撤销栈（含引用清理整体可回退）
    if (hit.parent && Array.isArray(hit.parent.children)) {
      hit.parent.children = hit.parent.children.filter(function (kid) {
        return !(kid && String(kid.id) === id);
      });
    } else {
      dsl.bodies = (dsl.bodies || []).filter(function (node) {
        return !(node && String(node.id) === id);
      });
    }
    ((body.produce) || []).forEach(function (name) { // 草稿前缀产出流：无订阅/产出引用级联清契约
      const stream = String(name);
      if (stream.indexOf(DS_DRAFT) !== 0) return;
      const stillUsed = (dsl.bodies || []).some(function (node) {
        return node && ((((node.subscribe) || []).indexOf(stream) >= 0) ||
          (((node.produce) || []).indexOf(stream) >= 0));
      });
      if (stillUsed) return;
      dsl.streams = (dsl.streams || []).filter(function (spec) {
        return !(spec && String(spec.name) === stream);
      });
    });
    ["nodes", "colors", "remarks", "display_fields"].forEach(function (key) { // 元数据键清理
      if (dsl.design[key] && typeof dsl.design[key] === "object") delete dsl.design[key][id];
    });
    DS.sel.delete(id);
    DS.linkSel = null;
    dsRefreshAll();
    dsValidate();
    designMsg("已删除统一体 " + id + "（元数据与草稿流引用已清理）");
  }

  // 参数提交（change 冒泡委托）：按当前值形状解析——布尔=勾选态、数字=parseFloat、
  // 数组/对象=JSON.parse、其余=字符串 → dsPushUndo → body.params[key] → 刷新＋自动校验
  function dsInspParamCommit(input, body) {
    const key = String(input.dataset.dsInspParam);
    const current = (body.params || {})[key];
    let value = input.type === "checkbox" ? input.checked : input.value;
    if (typeof current === "number" && input.type !== "checkbox") {
      const parsed = parseFloat(String(value));
      if (isNaN(parsed)) return dsInspError("参数 " + key + " 需要数字（当前值 " + String(current) + "）");
      value = parsed;
    } else if (Array.isArray(current) || (current && typeof current === "object")) {
      try {
        value = JSON.parse(String(value));
      } catch (err) {
        return dsInspError("参数 " + key + " JSON 解析失败：" + err.message);
      }
    } else if (current === undefined) {
      try {
        value = JSON.parse(String(value)); // 目录默认形状未知的新键：先按 JSON，失败回落字符串
      } catch (err) {
        value = String(value);
      }
    } else {
      value = String(value);
    }
    dsPushUndo("参数 " + key); // 任务 10a：参数变更前压撤销栈
    if (!body.params || typeof body.params !== "object") body.params = {};
    body.params[key] = value;
    dsRefreshAll();
    dsValidate();
    designMsg("参数已写入 " + String(body.id) + ".params." + key);
  }

  // 表达式试算（fn 页「试算」）：POST /api/designer/expression {expr, sample:{}}（本页空样本；
  // 完整控制台见底部·表达式页签）→ 结果/错误内联回显（{ok,value}/{ok,error}）
  async function dsInspEvalExpr(btn) {
    const key = String(btn.dataset.dsKey || "");
    const box = document.getElementById("ds-insp-body");
    const input = box && box.querySelector('[data-ds-insp-param="' + key + '"]');
    const out = box && box.querySelector('[data-ds-eval-out="' + key + '"]');
    if (!input || !out) return;
    const expr = String(input.value || "").trim();
    if (!expr) {
      out.classList.add("bad");
      out.textContent = "先填写表达式再试算";
      return;
    }
    out.classList.remove("bad");
    out.textContent = "试算中…";
    try {
      const res = await postJSON("/api/designer/expression", { expr: expr, sample: {} });
      if (res && res.ok) {
        out.textContent = "= " + JSON.stringify(res.value);
      } else {
        out.classList.add("bad");
        out.textContent = "✕ " + String((res && res.error) || "求值失败");
      }
    } catch (err) {
      out.classList.add("bad");
      out.textContent = "✕ " + err.message;
    }
  }

  // 检查器字段提交（change 冒泡委托）：graph-name/graph-version（项目级，与顶栏显示同步）、
  // id/label/color/remarks（身份页）——每字段一次 dsPushUndo；id 走 dsInspRename 引用同步链
  function dsInspFieldCommit(input) {
    const field = String(input.dataset.dsInspField || "");
    dsSyncFromText(); // 文本框手改优先（检查器编辑以最新文本为准）
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return;
    if (field === "graph-name" || field === "graph-version") {
      const value = String(input.value || "").trim();
      dsPushUndo(field === "graph-name" ? "图名" : "版本"); // 任务 10a：项目级字段变更前压撤销栈
      if (field === "graph-name") {
        dsl.name = value || "未命名设计";
        const el = document.getElementById("ds-graph-name");
        if (el) el.textContent = String(dsl.name);
      } else {
        dsl.version = value || "1";
        const el = document.getElementById("ds-graph-version");
        if (el) el.textContent = String(dsl.version);
      }
      dsRefreshAll();
      return;
    }
    if (DS.sel.size !== 1) return;
    const hit = dsInspFindBody(dsl, Array.from(DS.sel)[0]);
    if (!hit) return;
    const body = hit.body;
    const id = String(body.id);
    if (field === "id") return dsInspRename(dsl, hit, input);
    if (field === "display") { // 任务 10b：State 页展示字段复选（design.display_fields[id]）
      const key = String(input.dataset.dsKey || "");
      ensureDesignMeta(dsl);
      const list = Array.isArray(dsl.design.display_fields[id]) ? dsl.design.display_fields[id].map(String) : [];
      let next = list.slice();
      if (input.checked) {
        if (next.indexOf(key) < 0) next.push(key);
      } else {
        next = next.filter(function (item) { return item !== key; });
      }
      if (next.join("\u0000") === list.join("\u0000")) return; // 勾选态未变不压栈
      dsPushUndo("展示字段 " + id); // 任务 10b：design.display_fields 变更前压撤销栈
      if (next.length) dsl.design.display_fields[id] = next;
      else delete dsl.design.display_fields[id]; // 空列表回落既有 State 摘要逻辑
      dsRefreshAll();
      return;
    }
    if (field === "label") {
      dsPushUndo("名称 " + id); // 任务 10a：label 变更前压撤销栈
      body.label = String(input.value || "").trim();
      dsRefreshAll();
      return;
    }
    if (field === "version" || field === "schemaVersion") { // 任务 8（P1-8）：语义版本/元模型版本（清空回落编译期缺省）
      const value = String(input.value || "").trim();
      if (value === String(body[field] || "")) return; // 未变不压栈
      dsPushUndo((field === "version" ? "版本 " : "元模型版本 ") + id);
      if (value) body[field] = value;
      else delete body[field]; // 清空=回落 ensure_skeleton/SCHEMA_VERSION 缺省
      dsRefreshAll();
      return;
    }
    if (field === "color") {
      ensureDesignMeta(dsl);
      dsPushUndo("颜色 " + id); // 任务 10a：design.colors[id] 变更前压撤销栈
      dsl.design.colors[id] = dsInspHex(input.value) || input.value; // color 输入恒 #rrggbb
      dsRefreshAll();
      return;
    }
    if (field === "remarks") {
      ensureDesignMeta(dsl);
      dsPushUndo("备注 " + id); // 任务 10a：design.remarks[id] 变更前压撤销栈
      dsl.design.remarks[id] = String(input.value || "");
      dsRefreshAll();
    }
  }

  /* ---------- 任务 8（P1-8）：检查器+3 页——身份/函数/模块三页双绑定＋模块开关页
       （M1-M11）＋定义记录模式（H2 定义记录表单入口）。双绑定分流：画布模式=既有
       set_model 管线（一切模型写路径都是 designer 事件——本地变更 → dsPushUndo →
       dsRefreshAll → POST kind=set_model → dsPullRender）；记录模式=PATCH
       /api/definitions/{id}（传输别名 ≡ kind=patch_definition，同 expectedVersion
       乐观锁/同审计）；两域写路径不互窜（记录模式不触碰画布 DSL，画布提交不动记录） ---------- */

  // fn.ref 下拉数据源：GET /api/designer/fixtures（root/fixtures.py 公开可调用枚举）；
  // 会话缓存一次；失败回落空目录＋原因文本（下拉仍可渲染，fn.ref 提交仍可用）
  async function dsInspEnsureFixtures() {
    if (DS_INSP.fixtures) return DS_INSP.fixtures;
    try {
      DS_INSP.fixtures = await getJSON("/api/designer/fixtures");
    } catch (err) {
      DS_INSP.fixtures = { module: "fixtures", refs: [], error: String((err && err.message) || err) };
    }
    return DS_INSP.fixtures;
  }

  // fn 声明读取：{ref, expr} 形态（DSL body.fn / 记录 definition.fn 同源；
  // 非对象形态＝无声明）
  function dsInspFnDecl(source) {
    const fn = (source && source.fn && typeof source.fn === "object" &&
      !Array.isArray(source.fn)) ? source.fn : null;
    if (!fn) return { ref: "", expr: "" };
    return {
      ref: typeof fn.ref === "string" ? fn.ref : "",
      expr: typeof fn.expr === "string" ? fn.expr : "",
    };
  }

  // fn 节（画布 fn 页与记录 fn 页共用）：fn.ref 下拉（fixtures 数据源，空项=不声明）
  // ＋fn.expr 文本域（选 ref 时禁用——编译期 ref 优先）＋语法即时校验徽标＋试跑按钮
  // ＋试跑样本 state 文本域＋固定签名行；提交按 DS_INSP.record 分流（data-ds-insp-fn）
  function dsInspFnSectionHtml(source) {
    if (!DS_INSP.fixtures) { // 首渲染异步拉取（到达后重绘补全下拉）
      dsInspEnsureFixtures().then(function () { dsRenderInspector(); });
    }
    const decl = dsInspFnDecl(source);
    const fixtures = DS_INSP.fixtures;
    const refs = (fixtures && Array.isArray(fixtures.refs)) ? fixtures.refs : [];
    let html = '<div class="ds-insp-sub">运行函数 fn（编译期解析：ref 优先于 expr）</div>';
    html += '<div class="ds-insp-field"><label>fn.ref</label><span class="ds-insp-stack">';
    if (!fixtures) {
      html += '<span class="ds-insp-ro">fixtures 加载中…</span>';
    } else {
      html += '<select data-ds-insp-fn="ref" class="ds-insp-fnref">' +
        '<option value="">—（不声明 fn.ref）</option>';
      refs.forEach(function (item) {
        const ref = String((item && item.ref) || "");
        if (!ref) return;
        html += '<option value="' + esc(ref) + '"' + (ref === decl.ref ? " selected" : "") +
          ">" + esc(ref) + (item && item.doc ? " · " + esc(String(item.doc)) : "") + "</option>";
      });
      html += "</select>";
      if (fixtures.error) {
        html += '<span class="ds-insp-ro">fixtures 加载失败：' + esc(String(fixtures.error)) + "</span>";
      } else if (!refs.length) {
        html += '<span class="ds-insp-ro">fixtures 目录为空</span>';
      }
    }
    html += "</span></div>";
    html += '<div class="ds-insp-field"><label>fn.expr</label><span class="ds-insp-stack">' +
      '<textarea data-ds-insp-fn="expr" rows="3" spellcheck="false"' +
      ' placeholder="例如：dict(state, count=len(events))"' +
      (decl.ref ? " disabled" : "") + ">" + esc(decl.expr) + "</textarea>";
    if (decl.ref) {
      html += '<span class="ds-insp-ro">已声明 fn.ref（编译期 ref 优先，expr 暂存不生效——选「不声明 fn.ref」可编辑）</span>';
    }
    html += '<span class="ds-insp-fn-check" data-ds-fn-check></span>' +
      '<button type="button" class="ds-insp-eval-btn" data-ds-insp-btn="fn-try">试跑</button>' +
      '<span class="ds-insp-eval-out" data-ds-fn-out></span>';
    html += "</span></div>";
    html += '<div class="ds-insp-field"><label>试跑样本 state</label>' +
      '<textarea data-ds-insp-fn="sample" rows="2" spellcheck="false">' +
      esc(String(DS_INSP.fnSample || "{}")) + "</textarea></div>";
    html += '<div class="ds-insp-sig">fn(state,events)->(state,events)</div>';
    return html;
  }

  // fn.expr 语法即时校验：input 防抖 400ms → POST /api/designer/fn-expr；
  // 徽标写入 data-ds-fn-check（聚焦守卫下局部更新，不整体重绘）
  function dsInspFnCheckDebounced() {
    if (DS_INSP.fnCheckTimer) window.clearTimeout(DS_INSP.fnCheckTimer);
    DS_INSP.fnCheckTimer = window.setTimeout(dsInspFnCheck, 400);
  }

  async function dsInspFnCheck() {
    DS_INSP.fnCheckTimer = 0;
    const box = document.querySelector("#ds-insp-body [data-ds-fn-check]");
    const area = document.querySelector("#ds-insp-body [data-ds-insp-fn='expr']");
    if (!box || !area) return;
    const expr = String(area.value || "");
    if (!expr.trim()) { // 空=清徽标（无声明时编译期回落缺省行为）
      box.textContent = "";
      box.className = "ds-insp-fn-check";
      return;
    }
    const note = await dsInspFnTrialRequest(expr, box);
    if (note) box.textContent = "语法 OK · 试跑 " + note;
  }

  // 试跑请求（POST /api/designer/fn-expr；样本 state=DS_INSP.fnSample JSON 解析、
  // 失败按 {}，events=[]）——徽标三态（busy/ok/bad）；返回结果摘要或 null
  async function dsInspFnTrialRequest(expr, box) {
    box.textContent = "校验中…";
    box.className = "ds-insp-fn-check busy";
    let state = {};
    try {
      state = JSON.parse(String(DS_INSP.fnSample || "{}"));
      if (!state || typeof state !== "object" || Array.isArray(state)) state = {};
    } catch (err) {
      state = {};
    }
    try {
      const data = await postJSON("/api/designer/fn-expr", { expr: expr, state: state, events: [] });
      if (data && data.ok) {
        box.className = "ds-insp-fn-check ok";
        const raw = JSON.stringify(data.value);
        return (raw === undefined ? "undefined" : raw) +
          (data.note ? "（" + String(data.note) + "）" : "");
      }
      box.className = "ds-insp-fn-check bad";
      box.textContent = String((data && data.error) || "校验失败");
      return null;
    } catch (err) {
      box.className = "ds-insp-fn-check bad";
      box.textContent = "请求失败：" + String((err && err.message) || err);
      return null;
    }
  }

  // 试跑按钮（fn-try）：显式跑一次并写结果行 data-ds-fn-out（同步徽标三态）
  async function dsInspFnTry(btn) {
    const area = document.querySelector("#ds-insp-body [data-ds-insp-fn='expr']");
    const box = document.querySelector("#ds-insp-body [data-ds-fn-check]");
    const out = document.querySelector("#ds-insp-body [data-ds-fn-out]");
    if (!area || !out) return;
    const expr = String(area.value || "");
    if (!expr.trim()) {
      out.textContent = "fn.expr 为空：无可试跑。";
      return;
    }
    out.textContent = "试跑中…";
    const note = box ? await dsInspFnTrialRequest(expr, box) : null;
    out.textContent = note ? "→ " + note : "✗ 试跑失败（见上方校验徽标）";
  }

  // fn 节提交（change 链，data-ds-insp-fn=ref|expr|sample）：样本仅会话记忆；
  // ref/expr 按 DS_INSP.record 分流——记录=PATCH {patch:{fn:…}}；画布=DSL body.fn
  // 变更 → set_model 管线（ref/expr 同存 body.fn，编译期 ref 优先）
  async function dsInspFnCommit(input) {
    const key = String(input.dataset.dsInspFn || "");
    if (key === "sample") { // 试跑样本：仅本地记忆（不进模型/记录）
      DS_INSP.fnSample = String(input.value || "{}");
      return;
    }
    const value = String(input.value || "");
    if (DS_INSP.record) { // 记录模式：definition.fn 全量补丁（PATCH 顶层键 fn 整体覆盖）
      const defn = DS_INSP.record.definition = (DS_INSP.record.definition && typeof DS_INSP.record.definition === "object") ? DS_INSP.record.definition : {};
      const decl = dsInspFnDecl({ fn: defn.fn });
      if (key === "ref") decl.ref = value.trim();
      else decl.expr = value;
      const fn = {};
      if (decl.ref) fn.ref = decl.ref;
      if (decl.expr) fn.expr = decl.expr;
      await dsInspRecPatch({ fn: fn }, "fn." + key);
      dsInspFnCheck();
      return;
    }
    dsSyncFromText(); // 文本框手改优先（画布模式与既有检查器链一致）
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object" || DS.sel.size !== 1) return;
    const hit = dsInspFindBody(dsl, Array.from(DS.sel)[0]);
    if (!hit) return;
    const body = hit.body;
    const decl = dsInspFnDecl(body);
    if (key === "ref") decl.ref = value.trim();
    else decl.expr = value;
    const fn = {};
    if (decl.ref) fn.ref = decl.ref;
    if (decl.expr) fn.expr = decl.expr;
    const before = JSON.stringify(dsInspFnDecl(body));
    if (!decl.ref && !decl.expr) delete body.fn;
    else body.fn = fn;
    if (JSON.stringify(dsInspFnDecl(body)) === before) return; // 态未变不压栈
    dsPushUndo("fn." + key + " " + String(body.id));
    dsRefreshAll();
    dsValidate();
    dsInspFnCheck();
  }

  // 模块开关键序（MODULE_KEYS M1-M11：config/graph.py 同源；编译生效五项
  // subscribe/produce/timers/snapshot/view，余为声明面；复合体拒绝 subscribe/produce 关）
  const DS_MODULE_KEYS = ["subscribe", "produce", "timers", "children", "snapshot",
    "migration", "observe", "view", "ui", "persist", "control"];
  const DS_MODULE_LABELS = {
    subscribe: "M1 订阅", produce: "M2 产出", timers: "M3 定时", children: "M4 子体",
    snapshot: "M5 快照", migration: "M6 迁移", observe: "M7 观测", view: "M8 视图",
    ui: "M9 UI", persist: "M10 持久化", control: "M11 控制",
  };

  // 模块开关现行值：modules[key] 缺省=True（_node_module_flags/ensure_skeleton 缺省全开）
  function dsInspModCurrent(source, key) {
    const mods = (source && source.modules && typeof source.modules === "object" &&
      !Array.isArray(source.modules)) ? source.modules : null;
    if (mods && Object.prototype.hasOwnProperty.call(mods, key)) return !!mods[key];
    return true;
  }

  // 模块开关页（8.3）：M1-M11 勾选网格（data-ds-insp-mod=<key>）＋复合体约束提示
  function dsInspModulesHtml(source, isComposite) {
    let html = '<div class="ds-insp-sub">模块开关 M1-M11（编译生效：订阅/产出/定时/快照/视图；余为声明面）</div>';
    html += '<div class="ds-insp-mods">';
    DS_MODULE_KEYS.forEach(function (key) {
      html += '<label class="ds-insp-mod"><input type="checkbox" data-ds-insp-mod="' + esc(key) +
        '"' + (dsInspModCurrent(source, key) ? " checked" : "") + ">" +
        esc(DS_MODULE_LABELS[key] || key) + "</label>";
    });
    html += "</div>";
    if (isComposite) {
      html += '<div class="ds-insp-hint">复合体（composite）编译期拒绝关闭 M1 订阅 / M2 产出（ConfigError）：关掉将无法通过校验/应用。</div>';
    }
    return html;
  }

  // 模块开关提交（change 链，data-ds-insp-mod=<key>）：记录=PATCH 全量 modules（顶层
  // 键整体覆盖——客户端先合成全 11 键快照）；画布=DSL body.modules[key] → set_model 管线
  async function dsInspModCommit(input) {
    const key = String(input.dataset.dsInspMod || "");
    if (DS_MODULE_KEYS.indexOf(key) < 0) return;
    const checked = !!input.checked;
    if (DS_INSP.record) { // 记录模式：全量 modules 快照补丁
      const defn = DS_INSP.record.definition;
      const mods = {};
      DS_MODULE_KEYS.forEach(function (item) { mods[item] = dsInspModCurrent(defn, item); });
      if (mods[key] === checked) return; // 态未变不提交
      mods[key] = checked;
      await dsInspRecPatch({ modules: mods }, "modules." + key);
      return;
    }
    dsSyncFromText(); // 文本框手改优先（画布模式与既有检查器链一致）
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object" || DS.sel.size !== 1) return;
    const hit = dsInspFindBody(dsl, Array.from(DS.sel)[0]);
    if (!hit) return;
    const body = hit.body;
    if (dsInspModCurrent(body, key) === checked) return; // 态未变不压栈
    body.modules = (body.modules && typeof body.modules === "object" &&
      !Array.isArray(body.modules)) ? body.modules : {};
    body.modules[key] = checked;
    dsPushUndo("模块 " + key + " " + String(body.id));
    dsRefreshAll();
    dsValidate();
  }

  // 记录模式快照写入（应答 record 为扁平全字段：id/namespace/name/role/version/
  // schemaVersion/definition/status/rev/updatedAt/…）
  function dsInspSetRecord(record) {
    DS_INSP.record = {
      id: String(record.id || ""),
      status: String(record.status || ""),
      rev: num(record.rev, 0),
      version: String(record.version || ""),
      schemaVersion: String(record.schemaVersion || ""),
      updatedAt: num(record.updatedAt, 0),
      definition: (record.definition && typeof record.definition === "object" &&
        !Array.isArray(record.definition)) ? record.definition : {},
    };
  }

  // 打开定义记录（GET /api/definitions/{id}）→ 检查器切记录模式；三页外页签保持但
  // 渲染提示；keepTab=重同步（409 冲突后）保持现行页
  async function dsInspOpenRecord(id, keepTab) {
    try {
      const record = await getJSON("/api/definitions/" + encodeURIComponent(id));
      if (!record || !record.id) throw new Error("应答缺 id");
      dsInspSetRecord(record);
      if (!keepTab || ["identity", "fn", "modules"].indexOf(DS_INSP.tab) < 0) {
        DS_INSP.tab = "identity";
      }
      dsInspTabsSync();
      dsRenderInspector();
      DS_BOTTOM.safefix = null; // v3-7 任务 4（H32）：切换/重同步记录 → 修复候选缓存失效
      if (DS_BOTTOM.tab === "issues") dsBottomSafefixRun(); // 问题页签激活即重拉（GET /{id}/safefix）
    } catch (err) {
      designMsg("打开定义记录失败：" + String((err && err.message) || err));
    }
  }

  // 关闭记录模式（banner ✕）回画布检查
  function dsInspRecClose() {
    DS_INSP.record = null;
    DS_INSP.recErr = "";
    dsRenderInspector();
  }

  // 画布任意点选退出记录模式（点卡片/框选/点空白——两域互斥入口）
  function dsInspRecordLeave() {
    if (!DS_INSP.record) return;
    DS_INSP.record = null;
    DS_INSP.recErr = "";
    dsRenderInspector();
  }

  // 记录模式横幅（id·状态·rev·✕ 关闭）＋内联红字（409/校验失败）＋管线注记
  function dsInspRecBarHtml(rec) {
    let html = '<div class="ds-insp-recbar"><b>定义记录</b> ' + esc(rec.id) +
      ' <em class="ds-insp-badge">' + esc(rec.status) + "</em> rev " + num(rec.rev, 0) +
      ' <button type="button" class="ds-insp-recbar-mig" data-ds-insp-btn="mig-open"' +
      ' title="迁移向导（任务 9）：三栏 旧 schema → 迁移脚本 → 新 schema；回放测试用快照重放验证迁移幂等；迁移脚本经生命周期管线落库">迁移向导</button>' +
      ' <button type="button" class="ds-insp-recbar-mig" data-ds-insp-btn="pubwiz-open"' +
      ' title="发布向导（v3-7 任务 5）：六步＝版本号→迁移检查→门禁（四门逐项，红色阻断不可下一步）→回滚点→发布说明→确认发布；成功页含版本标签/回滚点/审计入口">发布向导</button>' +
      ' <button type="button" class="ds-insp-recbar-x" data-ds-insp-btn="rec-close"' +
      ' title="关闭记录模式，回到画布检查">✕</button></div>';
    if (DS_INSP.recErr) html += '<div class="ds-insp-err">' + esc(DS_INSP.recErr) + "</div>";
    html += '<div class="ds-insp-hint">记录模式：提交走 PATCH /api/definitions/{id}（≡ designer 事件 kind=patch_definition，同 expectedVersion/同审计）；画布编辑域互不干涉。</div>';
    return html;
  }

  // 记录模式其余页签提示（state/io/timer/fold）
  function dsInspRecHintHtml() {
    return '<div class="ds-insp-hint">定义记录模式：本页签仅画布模式可用——请切「身份/角色」「函数/参数/表达式」或「模块开关」页编辑定义记录。</div>';
  }

  // 记录 contract 现行值浅拷贝（PATCH 顶层键 contract 整体覆盖——先取现行再改，防误删兄弟键）
  function dsInspRecContract(defn) {
    const src = (defn && defn.contract && typeof defn.contract === "object" &&
      !Array.isArray(defn.contract)) ? defn.contract : {};
    const out = {};
    Object.keys(src).forEach(function (key) { out[key] = src[key]; });
    return out;
  }

  // 记录身份页（8.1）：id 只读（store 强约束不可 patch）/role/version/schemaVersion/
  // contract.signature（inputs/outputs 端口列表 JSON）/contract.lifecycle 可编辑；
  // 签名空输入=不改（防误清；显式清签名走 API 域）
  function dsInspRecIdentityHtml(rec) {
    const defn = rec.definition || {};
    const contract = dsInspRecContract(defn);
    const signature = (contract.signature && typeof contract.signature === "object" &&
      !Array.isArray(contract.signature)) ? contract.signature : {};
    const sigIn = Array.isArray(signature.inputs) ? JSON.stringify(signature.inputs) : "";
    const sigOut = Array.isArray(signature.outputs) ? JSON.stringify(signature.outputs) : "";
    const lifecycle = typeof contract.lifecycle === "string" ? contract.lifecycle : "";
    let html = '<div class="ds-insp-field"><label>id</label><span class="ds-insp-ro"><b>' +
      esc(rec.id) + "</b>（记录 id 只读：定义库强约束不可改）</span></div>";
    html += '<div class="ds-insp-field"><label>role</label>' +
      '<input data-ds-insp-rec="role" value="' + esc(String(defn.role || "")) + '" spellcheck="false"></div>';
    html += '<div class="ds-insp-field"><label>version</label>' +
      '<input data-ds-insp-rec="version" value="' + esc(String(defn.version || rec.version || "")) +
      '" spellcheck="false" placeholder="0.1.0"></div>';
    html += '<div class="ds-insp-field"><label>schemaVersion</label>' +
      '<input data-ds-insp-rec="schemaVersion" value="' + esc(String(defn.schemaVersion || rec.schemaVersion || "")) +
      '" spellcheck="false"></div>';
    html += '<div class="ds-insp-field"><label>签名 inputs</label>' +
      '<textarea data-ds-insp-rec="sig-in" rows="2" spellcheck="false" placeholder="端口列表 JSON 数组">' +
      esc(sigIn) + "</textarea></div>";
    html += '<div class="ds-insp-field"><label>签名 outputs</label>' +
      '<textarea data-ds-insp-rec="sig-out" rows="2" spellcheck="false" placeholder="端口列表 JSON 数组">' +
      esc(sigOut) + "</textarea></div>";
    html += '<div class="ds-insp-field"><label>contract.lifecycle</label>' +
      '<input data-ds-insp-rec="lifecycle" value="' + esc(lifecycle) + '" spellcheck="false"></div>';
    html += '<div class="ds-insp-stats">状态 ' + esc(rec.status) + " · rev " + num(rec.rev, 0) +
      " · 定义语义版本 " + esc(rec.version) + "</div>";
    return html;
  }

  // 记录函数页（8.2）：fn 节（ref 下拉/expr 校验＋试跑）绑定 definition.fn
  function dsInspRecFnHtml(rec) {
    return dsInspFnSectionHtml(rec.definition || {});
  }

  // 记录模块页（8.3）：M1-M11 开关绑定 definition.modules
  function dsInspRecModulesHtml(rec) {
    return dsInspModulesHtml(rec.definition || {}, false);
  }

  // 记录字段提交（change 链，data-ds-insp-rec）：role/version/schemaVersion/lifecycle
  // /sig-in/sig-out → PATCH {patch:{…}}（contract 整键覆盖前现行合并；签名 JSON 数组校验）
  async function dsInspRecFieldCommit(input) {
    const rec = DS_INSP.record;
    if (!rec) return;
    const field = String(input.dataset.dsInspRec || "");
    const defn = rec.definition || {};
    if (field === "role" || field === "version" || field === "schemaVersion") {
      const value = String(input.value || "").trim();
      if (value === String(defn[field] || "")) return; // 未变不提交
      const patch = {};
      patch[field] = value;
      await dsInspRecPatch(patch, field);
      return;
    }
    if (field === "lifecycle") {
      const contract = dsInspRecContract(defn);
      const value = String(input.value || "");
      if (value === String(contract.lifecycle || "")) return; // 未变不提交
      contract.lifecycle = value;
      await dsInspRecPatch({ contract: contract }, "contract.lifecycle");
      return;
    }
    if (field === "sig-in" || field === "sig-out") {
      const raw = String(input.value || "").trim();
      if (!raw) return; // 签名空输入=不改（防误清）
      let ports = null;
      try {
        ports = JSON.parse(raw);
      } catch (err) {
        DS_INSP.recErr = "签名 " + (field === "sig-in" ? "inputs" : "outputs") +
          " 非合法 JSON：" + String((err && err.message) || err);
        dsRenderInspector();
        return;
      }
      if (!Array.isArray(ports)) {
        DS_INSP.recErr = "签名 " + (field === "sig-in" ? "inputs" : "outputs") +
          " 必须是端口列表（JSON 数组）";
        dsRenderInspector();
        return;
      }
      const contract = dsInspRecContract(defn);
      const signature = (contract.signature && typeof contract.signature === "object" &&
        !Array.isArray(contract.signature)) ? contract.signature : {};
      if (field === "sig-in") signature.inputs = ports;
      else signature.outputs = ports;
      contract.signature = signature;
      await dsInspRecPatch({ contract: contract }, "contract.signature");
      return;
    }
  }

  // 记录模式统一提交：PATCH /api/definitions/{id}（传输别名 ≡ kind=patch_definition）
  // {patch, expectedVersion=rev, operator=inspector}；200→快照随应答 record 更新＋
  // 定义库索引刷新；409→内联红字＋GET 重同步（不静默覆盖他端改动）；400/其他→内联红字
  async function dsInspRecPatch(patch, label) {
    const rec = DS_INSP.record;
    if (!rec) return false;
    try {
      const res = await fetch("/api/definitions/" + encodeURIComponent(rec.id), {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          patch: patch,
          expectedVersion: rec.rev,
          operator: "inspector",
        }),
      });
      const data = await res.json().catch(function () { return null; });
      if (res.status === 200 && data && data.ok && data.record) {
        dsInspSetRecord(data.record);
        DS_INSP.recErr = "";
        dsRenderInspector();
        dsLibDefsRefresh();
        designMsg("已提交 " + (label || "定义修改") + "：" + rec.id + " → rev " + num(data.rev, 0));
        return true;
      }
      if (res.status === 409) { // 乐观锁冲突：重同步最新记录（保留现行页），改动不静默覆盖
        DS_INSP.recErr = "版本冲突（他端已并发修改）：" + String((data && data.error) || "") + "——已重同步最新记录，请基于新 rev 重试";
        await dsInspOpenRecord(rec.id, true);
        return false;
      }
      DS_INSP.recErr = String((data && data.error) || ("HTTP " + res.status));
      dsRenderInspector();
      return false;
    } catch (err) {
      DS_INSP.recErr = "请求失败：" + String((err && err.message) || err);
      dsRenderInspector();
      return false;
    }
  }

  /* ---------- v2.0 任务 10d：多选批量面板＋命令面板（Ctrl/Cmd+K）——纯事件驱动，
       无新增动画循环（rAF 调用仍恰 2 处） ---------- */

  // 批量作用域：顶层选中体集合（DS.sel 可能含嵌套子体 id——批量操作仅作用顶层，子体跳过）
  function dsBatchTops(dsl) {
    if (!dsl || typeof dsl !== "object") return [];
    const ids = new Set(Array.from(DS.sel).map(String));
    const tops = [];
    (dsl.bodies || []).forEach(function (body) {
      const id = String((body && body.id) || "");
      if (id && ids.has(id)) tops.push({ id: id, body: body });
    });
    return tops;
  }

  // 多选批量面板（DS.sel ≥2）：标题「已选 N 体」（顶层计数）＋「含 M 子体」（嵌套子体另计）；
  // 批量操作仅作用顶层选中体（嵌套子体跳过「仅顶层」注记）；动作计数写 DS_INSP.batchMsg
  // 反馈行（重绘保留：输入值预读回填，换选择集清空）
  function dsInspBatchHtml(dsl) {
    const sig = Array.from(DS.sel).sort().join("|"); // 选择集签名：换组清上一条批量反馈
    if (sig !== DS_INSP.batchSig) {
      DS_INSP.batchSig = sig;
      DS_INSP.batchMsg = "";
    }
    const tops = dsBatchTops(dsl);
    const kids = Math.max(0, DS.sel.size - tops.length); // 嵌套子体另计
    let html = '<div class="ds-insp-desc">批量编辑 · 已选 ' + tops.length + " 体" +
      (kids ? " · 含 " + kids + " 子体" : "") + "</div>";
    html += '<div class="ds-insp-hint">仅顶层：批量操作作用于顶层选中体' +
      (kids ? "，嵌套子体跳过（" + kids + " 个）" : "") + "。</div>";
    if (DS_INSP.batchMsg) html += '<div class="ds-insp-field"><label>反馈</label>' +
      '<span class="ds-insp-ro">' + esc(DS_INSP.batchMsg) + "</span></div>";
    if (!dsl || typeof dsl !== "object") {
      return html + '<div class="ds-insp-hint">尚未载入设计：进入设计模式自动载入当前图。</div>';
    }
    if (!tops.length) return html + '<div class="ds-insp-hint">选中项均非顶层统一体。</div>';
    const prevKey = document.getElementById("ds-batch-param-key");
    const keyNow = prevKey ? String(prevKey.value || "") : "";
    const prevVal = document.getElementById("ds-batch-param-value");
    const valNow = prevVal ? String(prevVal.value || "") : "";
    const prevStream = document.getElementById("ds-batch-stream-name");
    const streamNow = prevStream ? String(prevStream.value || "") : "";
    // 批量参数：键下拉＝各体（目录默认键 ∪ 体已有键）交集（空交集提示）＋值输入＋应用到 N 体
    const keySets = tops.map(function (item) {
      const meta = (DS_LIB.typeMap && DS_LIB.typeMap[String(item.body.type || "")]) || null;
      const keys = Object.keys((meta && meta.params && typeof meta.params === "object") ? meta.params : {});
      Object.keys((item.body.params && typeof item.body.params === "object") ? item.body.params : {})
        .forEach(function (key) {
          if (keys.indexOf(key) < 0) keys.push(key); // 体上已有而目录没有的键随后列
        });
      return keys;
    });
    const shared = (keySets[0] || []).filter(function (key) { // 逐体交集
      return keySets.every(function (keys) { return keys.indexOf(key) >= 0; });
    });
    html += '<div class="ds-insp-sub">批量参数</div>';
    if (shared.length) {
      html += '<div class="ds-insp-row"><b>参数键</b><select id="ds-batch-param-key">' +
        shared.map(function (key) {
          return '<option value="' + esc(key) + '"' + (key === keyNow ? " selected" : "") + ">" +
            esc(key) + "</option>";
        }).join("") + "</select></div>";
      html += '<div class="ds-insp-row"><b>值</b><input id="ds-batch-param-value" value="' +
        esc(valNow) + '" placeholder="JSON 或字符串" spellcheck="false"></div>';
      html += '<div class="ds-insp-ops"><button type="button" data-ds-insp-btn="batch-param">' +
        "应用到 " + tops.length + " 体</button></div>";
      html += '<div class="ds-insp-hint">只写已含该键的体（缺键跳过）；值按 JSON 解析、失败回落字符串。</div>';
    } else {
      html += '<div class="ds-insp-hint">所选体无公共参数键（目录默认键 ∪ 体已有键交集为空）。</div>';
    }
    // 批量订阅/产出：流名输入（datalist＝当前图既有流）＋四钮（加＝跳过已含、移除＝跳过未含）
    html += '<div class="ds-insp-sub">批量订阅/产出</div>';
    html += '<div class="ds-insp-row"><b>流名</b><input id="ds-batch-stream-name" value="' +
      esc(streamNow) + '" list="ds-batch-streams" spellcheck="false"></div>';
    html += '<datalist id="ds-batch-streams">' + ((dsl.streams || []).map(function (s) {
      return '<option value="' + esc(String(s.name)) + '"></option>';
    }).join("")) + "</datalist>";
    html += '<div class="ds-insp-ops">' +
      '<button type="button" data-ds-insp-btn="batch-sub-add">订阅加到全部</button>' +
      '<button type="button" data-ds-insp-btn="batch-sub-del">从全部移除订阅</button>' +
      '<button type="button" data-ds-insp-btn="batch-prod-add">产出加到全部</button>' +
      '<button type="button" data-ds-insp-btn="batch-prod-del">从全部移除产出</button>' +
      "</div>";
    // 批量折叠：design.nodes[id].fold = true/false 两钮（与画布双击/身份页折叠同键）
    html += '<div class="ds-insp-sub">批量折叠（design.nodes[id].fold）</div>';
    html += '<div class="ds-insp-ops">' +
      '<button type="button" data-ds-insp-btn="batch-fold" data-fold="1">批量折叠</button>' +
      '<button type="button" data-ds-insp-btn="batch-fold" data-fold="0">批量展开</button></div>';
    // 对齐六钮：按 design.nodes 坐标极值（尺寸取卡片实际 DOM，未渲染回落 170/120）
    html += '<div class="ds-insp-sub">对齐（design.nodes 坐标极值）</div>';
    html += '<div class="ds-insp-ops">' +
      '<button type="button" data-ds-insp-btn="batch-align" data-mode="left">左</button>' +
      '<button type="button" data-ds-insp-btn="batch-align" data-mode="right">右</button>' +
      '<button type="button" data-ds-insp-btn="batch-align" data-mode="top">上</button>' +
      '<button type="button" data-ds-insp-btn="batch-align" data-mode="bottom">下</button>' +
      '<button type="button" data-ds-insp-btn="batch-align" data-mode="hcenter">水平居中</button>' +
      '<button type="button" data-ds-insp-btn="batch-align" data-mode="vcenter">垂直居中</button></div>';
    // 分布两钮：等距线性插值（按 x/y 排序、首尾不动）
    html += '<div class="ds-insp-sub">分布（等距线性插值）</div>';
    html += '<div class="ds-insp-ops">' +
      '<button type="button" data-ds-insp-btn="batch-distribute" data-axis="x">水平分布</button>' +
      '<button type="button" data-ds-insp-btn="batch-distribute" data-axis="y">垂直分布</button></div>';
    html += '<div class="ds-insp-hint">分布需 ≥3 顶层体：按 x/y 排序首尾不动、中间等距。</div>';
    return html;
  }

  // 批量参数应用：值按 JSON 解析（失败回落字符串并注记）；只写已含该键的体（缺键跳过、计数反馈）
  function dsInspBatchParamApply(dsl) {
    const keyEl = document.getElementById("ds-batch-param-key");
    const valEl = document.getElementById("ds-batch-param-value");
    const key = keyEl ? String(keyEl.value || "") : "";
    const raw = valEl ? String(valEl.value || "") : "";
    if (!key) return dsInspError("批量参数：请选择参数键");
    if (!raw) return dsInspError("批量参数：请填写值");
    let value;
    let asText = false;
    try {
      value = JSON.parse(raw);
    } catch (err) {
      value = raw; // JSON 解析失败回落字符串
      asText = true;
    }
    const tops = dsBatchTops(dsl);
    ensureDesignMeta(dsl);
    dsPushUndo("批量参数 " + key); // 变更前压撤销栈：整组一次快照
    let done = 0;
    tops.forEach(function (item) {
      const params = (item.body.params && typeof item.body.params === "object") ? item.body.params : null;
      if (!params || !Object.prototype.hasOwnProperty.call(params, key)) return; // 只写已含该键的体
      params[key] = value;
      done += 1;
    });
    DS_INSP.batchMsg = "批量参数 " + key + "：已应用 " + done + "/" + tops.length + " 体" +
      (asText ? "（值非 JSON，按字符串写入）" : "") + (done < tops.length ? "（缺键跳过）" : "");
    dsRefreshAll();
    dsValidate();
  }

  // 批量流引用加（subscribe/produce）：加＝跳过已含该流的体（缺数组补建）、计数反馈
  function dsInspBatchStreamAdd(dsl, dir) {
    const el = document.getElementById("ds-batch-stream-name");
    const name = el ? String(el.value || "").trim() : "";
    if (!name) return dsInspError("批量" + (dir === "subscribe" ? "订阅" : "产出") + "：请填写流名");
    const tops = dsBatchTops(dsl);
    dsPushUndo("批量" + (dir === "subscribe" ? "订阅" : "产出") + "加 " + name);
    let done = 0;
    tops.forEach(function (item) {
      if (!Array.isArray(item.body[dir])) item.body[dir] = []; // 缺数组补建
      if (item.body[dir].map(String).indexOf(name) >= 0) return; // 已含该流的体跳过
      item.body[dir].push(name);
      done += 1;
    });
    DS_INSP.batchMsg = (dir === "subscribe" ? "订阅" : "产出") + "加 " + name + "：已加 " +
      done + "/" + tops.length + " 体" + (done < tops.length ? "（已含跳过）" : "");
    dsRefreshAll();
    dsValidate();
  }

  // 批量流引用移除（subscribe/produce）：移除＝跳过未含该流的体、计数反馈
  function dsInspBatchStreamDel(dsl, dir) {
    const el = document.getElementById("ds-batch-stream-name");
    const name = el ? String(el.value || "").trim() : "";
    if (!name) return dsInspError("批量移除" + (dir === "subscribe" ? "订阅" : "产出") + "：请填写流名");
    const tops = dsBatchTops(dsl);
    dsPushUndo("批量移除" + (dir === "subscribe" ? "订阅" : "产出") + " " + name);
    let done = 0;
    tops.forEach(function (item) {
      if (!Array.isArray(item.body[dir])) return; // 未含该流的体跳过
      const before = item.body[dir].length;
      item.body[dir] = item.body[dir].filter(function (one) { return String(one) !== name; });
      if (item.body[dir].length !== before) done += 1;
    });
    DS_INSP.batchMsg = (dir === "subscribe" ? "订阅" : "产出") + "减 " + name + "：已移除 " +
      done + "/" + tops.length + " 体" + (done < tops.length ? "（未含跳过）" : "");
    dsRefreshAll();
    dsValidate();
  }

  // 批量折叠：design.nodes[id].fold = true/false（嵌套子体跳过；每动作恰一次 dsPushUndo）
  function dsInspBatchFold(dsl, fold) {
    const tops = dsBatchTops(dsl);
    ensureDesignMeta(dsl);
    dsPushUndo(fold ? "批量折叠" : "批量展开");
    tops.forEach(function (item) {
      dsl.design.nodes[item.id].fold = !!fold; // 与画布双击/身份页折叠同键
    });
    DS_INSP.batchMsg = (fold ? "批量折叠" : "批量展开") + "：已应用 " + tops.length +
      " 体（design.nodes[id].fold）";
    dsRefreshAll();
    dsValidate();
  }

  // 批量对齐：按 design.nodes 坐标极值（左/右/上/下/水平居中/垂直居中；尺寸取卡片 DOM 回落 170/120）
  function dsInspBatchAlign(dsl, mode) {
    const tops = dsBatchTops(dsl);
    if (tops.length < 2) return dsInspError("对齐需要至少 2 个顶层体");
    ensureDesignMeta(dsl);
    const canvas = document.getElementById("ds-canvas");
    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;
    tops.forEach(function (item) { // 先读后压：读坐标/尺寸不触 DSL 变更
      const node = dsl.design.nodes[item.id] || {};
      const card = canvas && canvas.querySelector('.ds-nodes .ds-card[data-id="' + dsCssEsc(item.id) + '"]');
      item.w = (card && card.offsetWidth) || 170;
      item.h = (card && card.offsetHeight) || 120;
      item.x = typeof node.x === "number" ? node.x : 0;
      item.y = typeof node.y === "number" ? node.y : 0;
      minX = Math.min(minX, item.x);
      minY = Math.min(minY, item.y);
      maxX = Math.max(maxX, item.x + item.w);
      maxY = Math.max(maxY, item.y + item.h);
    });
    dsPushUndo("批量对齐 " + mode);
    tops.forEach(function (item) {
      let x = item.x;
      let y = item.y;
      if (mode === "left") x = minX;
      else if (mode === "right") x = maxX - item.w;
      else if (mode === "top") y = minY;
      else if (mode === "bottom") y = maxY - item.h;
      else if (mode === "hcenter") x = (minX + maxX) / 2 - item.w / 2;
      else if (mode === "vcenter") y = (minY + maxY) / 2 - item.h / 2;
      dsl.design.nodes[item.id].x = Math.round(x);
      dsl.design.nodes[item.id].y = Math.round(y);
    });
    DS_INSP.batchMsg = "对齐（" + mode + "）：已应用 " + tops.length + " 体（design.nodes 坐标极值）";
    dsRefreshAll();
    dsValidate();
  }

  // 批量分布：等距线性插值（按 x/y 排序、首尾不动、中间等距；需 ≥3 顶层体）
  function dsInspBatchDistribute(dsl, axis) {
    const tops = dsBatchTops(dsl);
    if (tops.length < 3) return dsInspError("分布需要至少 3 个顶层体");
    ensureDesignMeta(dsl);
    tops.forEach(function (item) { // 先读后压：读坐标不触 DSL 变更
      const node = dsl.design.nodes[item.id] || {};
      const pos = axis === "x" ? node.x : node.y;
      item.pos = typeof pos === "number" ? pos : 0;
    });
    tops.sort(function (a, b) { return a.pos - b.pos; }); // 按 x/y 排序
    const first = tops[0].pos;
    const last = tops[tops.length - 1].pos;
    dsPushUndo(axis === "x" ? "水平分布" : "垂直分布");
    tops.forEach(function (item, idx) {
      const value = Math.round(first + (last - first) * (idx / (tops.length - 1))); // 等距线性插值
      if (axis === "x") dsl.design.nodes[item.id].x = value;
      else dsl.design.nodes[item.id].y = value;
    });
    DS_INSP.batchMsg = (axis === "x" ? "水平分布" : "垂直分布") + "：已应用 " + tops.length +
      " 体（首尾不动、中间等距）";
    dsRefreshAll();
    dsValidate();
  }

  // 命令面板状态：open=开关、bound=事件绑定幂等标记（bindButtons 启动绑定一次）、
  // hi=过滤结果内高亮序号、items=当前过滤结果（DS_PALETTE_CMDS 子集）
  const DS_PALETTE = {
    open: false,
    bound: false,
    hi: 0,
    items: [],
  };

  // 命令注册表（任务 7 P7/H18 全覆盖，恰 22 条，清单外无命令）：设计/版本/布局/观测/
  // 测试/生成/审查/发布向导/审计/协作十组——palette 渲染遍历本表（无第二份命令清单；
  // H18 判据 5：注册表条数＝面板登记数）。
  // 防回退条款（任务 7 起）：任何新增操作落地必须同步登记本注册表命令一条
  // （id/名称/分组/run 唯一引用既有处理器——不另写第二入口），palette 随遍历自动
  // 覆盖；行级带参操作（审计三类跳转、协作行内操作、修复逐项预览/应用）不属全局
  // 无参命令面，不入本表（其入口在所属页签/行内，H18 覆盖口径＝全局操作面）。
  const DS_PALETTE_CMDS = [
    { id: "validate", name: "校验设计", group: "设计", run: function () { dsValidate(); } },
    { id: "compile", name: "编译设计（体/流轻摘要）", group: "设计", run: dsPaletteCompile },
    { id: "apply", name: "应用设计（挂载运行）", group: "设计", run: dsPaletteApply },
    { id: "publish", name: "发布版本", group: "版本", run: function () { dsPubOpen(); } },
    { id: "rollback", name: "回滚版本", group: "版本", run: function () { dsPubOpen(); } },
    { id: "generate", name: "生成产物（无 UI 脚本/编译计划）", group: "版本", run: function () { dsGenOpen(); } },
    { id: "yaml", name: "YAML 导入导出", group: "版本", run: function () { dsYamlOpen(); } },
    { id: "layout-free", name: "布局：自由恢复", group: "布局", run: function () { dsDispatchLayout("1"); } },
    { id: "layout-layer", name: "布局：层", group: "布局", run: function () { dsDispatchLayout("2"); } },
    { id: "layout-tree", name: "布局：树", group: "布局", run: function () { dsDispatchLayout("3"); } },
    { id: "layout-force", name: "布局：力导向", group: "布局", run: function () { dsDispatchLayout("4"); } },
    { id: "layout-ring", name: "布局：环形", group: "布局", run: function () { dsDispatchLayout("5"); } },
    { id: "observe", name: "观测叠加开关", group: "观测", run: function () {
      dsObserveToggle(); // 与 R 键同源开关＋同文案（任务 12：轮询/徽章/流速生命周期归一）
    } },
    { id: "save", name: "保存工作台", group: "设计", run: dsPaletteSave },
    // 任务 7（P7/H18）补齐六组：测试/生成/审查/发布向导/审计/协作——run 唯一引用既有
    // 处理器（页签切换走 dsBottomSetTab 同页签收起语义；筛选/向导/审查走同源函数）
    { id: "test-tab", name: "测试结果页签", group: "测试", run: function () { dsBottomSetTab("tests"); } },
    { id: "gen-tab", name: "生成产物页签", group: "生成", run: function () { dsBottomSetTab("artifacts"); } },
    { id: "review-open", name: "打开审查视图", group: "审查", run: function () { dsReviewOpen(); } },
    { id: "pubwiz-open", name: "发布向导（四门禁＋回滚点）", group: "发布向导", run: function () { dsPubWizOpen(); } },
    { id: "audit-tab", name: "审计时间线页签", group: "审计", run: function () { dsBottomSetTab("audit"); } },
    { id: "audit-filter-apply", name: "审计筛选：应用", group: "审计", run: function () { dsAuditFilterApply(); } },
    { id: "audit-filter-clear", name: "审计筛选：清除", group: "审计", run: function () { dsAuditFilterClear(); } },
    { id: "collab-tab", name: "协作页签（任务/变更集/锁定）", group: "协作", run: function () { dsBottomSetTab("collab"); } },
  ];

  // 编译命令：POST /api/designer/compile（请求键 dsl）→ 成功状态栏轻摘要（counts.bodies/
  // counts.streams），失败原样错误（不挂载；完整产物视图由底部「编译产物」页签承接）
  async function dsPaletteCompile() {
    dsSyncFromText(); // 文本框手改优先
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return designMsg("先载入当前图再编译");
    dsStatusText("ds-status-check", "编译中…");
    try {
      const res = await postJSON("/api/designer/compile", { dsl: dsl });
      const counts = (res && res.counts) || {};
      dsStatusText("ds-status-check", "编译通过 · 体 " + (counts.bodies || 0) +
        " · 流 " + (counts.streams || 0));
    } catch (err) {
      dsStatusText("ds-status-check", "编译失败：" + err.message);
    }
  }

  // 应用命令（任务 12 起顶栏「应用」按钮同源调用）：confirm「将挂载运行当前设计」→
  // POST /api/designer/apply（请求键 dsl；后端编译通过后挂载 custom 图）→ 成功状态栏
  // 结果（name/bodies），失败原样错误（任务 5.5：未归档标记=服务端 rev≠saved_rev，
  // 应用不改变归档口径——只有发布收口归零）
  async function dsPaletteApply() {
    dsSyncFromText(); // 文本框手改优先
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return designMsg("先载入当前图再应用");
    if (!window.confirm("将挂载运行当前设计？（编译通过后以 custom 名挂载运行系统）")) return;
    dsStatusText("ds-status-check", "应用中…");
    try {
      const res = await postJSON("/api/designer/apply", { dsl: dsl });
      dsStatusText("ds-status-check", "已应用：" + String((res && res.name) || "custom") +
        " · 体 " + ((res && res.bodies) || 0));
    } catch (err) {
      dsStatusText("ds-status-check", "应用失败：" + err.message);
    }
  }

  // 保存命令（任务 5.5）：本地工作副本打包 set_model 提交后端 designer 体（保存=权威
  // 草稿后置；reason 取最近编辑动作名）＋自动校验＋状态栏确认；未归档标记由服务端
  // rev≠saved_rev 决定（发布收口才归零），不再本地清位
  async function dsPaletteSave() {
    dsSyncFromText(); // 文本框手改优先
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return designMsg("先载入当前图再保存");
    const ok = await dsCommitModel(dsEditLabel || "保存"); // 工作副本 → 后端设计器草稿
    if (!ok) return;
    await dsValidate(); // 保存即自动校验（校验摘要先落状态栏）
    dsStatusText("ds-status-check", "已同步保存工作台（后端设计器草稿）");
  }

  // 面板打开：清搜索词重渲并聚焦搜索框；关闭仅收起（焦点留在原地）
  function dsPaletteOpen() {
    const box = document.getElementById("ds-palette");
    if (!box) return;
    DS_PALETTE.open = true;
    box.classList.remove("hidden");
    const q = document.getElementById("ds-palette-q");
    if (q) {
      q.value = "";
      q.focus();
    }
    dsPaletteRender();
  }

  function dsPaletteClose() {
    DS_PALETTE.open = false;
    const box = document.getElementById("ds-palette");
    if (box) box.classList.add("hidden");
  }

  function dsPaletteToggle() {
    if (DS_PALETTE.open) dsPaletteClose();
    else dsPaletteOpen();
  }

  // 面板列表渲染：搜索词过滤命令名/分组（不分大小写 toLowerCase）＋高亮序号钳制＋空结果提示
  function dsPaletteRender() {
    const list = document.getElementById("ds-palette-list");
    if (!list) return;
    const q = document.getElementById("ds-palette-q");
    const word = String((q && q.value) || "").trim().toLowerCase(); // 不分大小写过滤
    DS_PALETTE.items = DS_PALETTE_CMDS.filter(function (cmd) {
      return !word || String(cmd.name).toLowerCase().indexOf(word) >= 0 ||
        String(cmd.group).toLowerCase().indexOf(word) >= 0;
    });
    if (DS_PALETTE.hi >= DS_PALETTE.items.length) DS_PALETTE.hi = 0;
    let html = "";
    DS_PALETTE.items.forEach(function (cmd, idx) {
      html += '<div class="ds-palette-item' + (idx === DS_PALETTE.hi ? " on" : "") +
        '" data-ds-cmd="' + esc(cmd.id) + '" role="option">' +
        "<b>" + esc(cmd.name) + "</b><i>" + esc(cmd.group) + "</i></div>";
    });
    if (!DS_PALETTE.items.length) html = '<div class="ds-insp-hint">无匹配命令</div>';
    list.innerHTML = html;
  }

  // 面板执行：Enter/点击按当前高亮执行命令，执行后自动关闭面板
  function dsPaletteRun(idx) {
    const cmd = DS_PALETTE.items[idx];
    if (!cmd) return;
    cmd.run();
    dsPaletteClose(); // 执行后自动关闭
  }

  // 面板事件绑定（幂等 DS_PALETTE.bound）：搜索框 input 重渲、容器 keydown（输入框聚焦
  // 路径：Ctrl/Cmd+K 开关、Esc 关面板不清选择、↑↓ 移动高亮、Enter 执行——画布焦点路径
  // 的 Ctrl+K/Esc 走模块 keydown 分支）、列表点击执行、顶栏「命令面板」按钮开关
  function dsBindPalette() {
    if (DS_PALETTE.bound) return;
    const box = document.getElementById("ds-palette");
    const q = document.getElementById("ds-palette-q");
    const list = document.getElementById("ds-palette-list");
    if (!box || !q || !list) return;
    DS_PALETTE.bound = true;
    q.addEventListener("input", dsPaletteRender); // 搜索词变化即重渲（过滤不分大小写）
    box.addEventListener("keydown", function (event) {
      const key = event.key;
      if ((event.ctrlKey || event.metaKey) && !event.shiftKey && !event.altKey &&
          (key === "k" || key === "K")) { // Ctrl/Cmd+K 开关（输入框聚焦路径）
        event.preventDefault();
        event.stopPropagation();
        dsPaletteToggle();
        return;
      }
      if (key === "Escape") { // Esc 优先关面板（不清选择；stopPropagation 不走画布清除链）
        event.preventDefault();
        event.stopPropagation();
        dsPaletteClose();
        return;
      }
      if (key === "ArrowDown" || key === "ArrowUp") { // ↑↓ 移动高亮（循环）
        event.preventDefault();
        if (!DS_PALETTE.items.length) return;
        DS_PALETTE.hi = (DS_PALETTE.hi + (key === "ArrowDown" ? 1 : -1) +
          DS_PALETTE.items.length) % DS_PALETTE.items.length;
        dsPaletteRender();
        return;
      }
      if (key === "Enter") { // Enter 执行高亮项（执行后自动关闭）
        event.preventDefault();
        dsPaletteRun(DS_PALETTE.hi);
      }
    });
    list.addEventListener("click", function (event) { // 点击条目执行（执行后自动关闭）
      const item = event.target.closest ? event.target.closest("[data-ds-cmd]") : null;
      if (!item) return;
      let idx = -1;
      DS_PALETTE.items.forEach(function (cmd, i) {
        if (idx < 0 && String(cmd.id) === String(item.dataset.dsCmd)) idx = i;
      });
      if (idx >= 0) dsPaletteRun(idx);
    });
    const btn = document.querySelector("#designer [data-ds-act='palette']");
    if (btn) btn.addEventListener("click", dsPaletteToggle); // 顶栏「命令面板」按钮
  }

  /* ----- 任务 7（P7/H18）全局搜索：五类聚合＋跳转（doc D:307「全局搜索可定位
  统一体/流/事件/问题/产物」）。GET /api/search?q= 只读零写；搜索浮层动态注入
  document.body（index.html/style.css 零改动——样式全行内；常态 display:none
  不参与布局流——顶栏/检查器几何零影响，/ 键开关；结果复用 ds-palette-item/
  ds-insp-hint 既有类）；跳转复用检查器记录页签与生成产物页签既有函数（与审计
  跳转同源）。 ----- */

  const DS_SEARCH = { // 状态：bound=注入绑定幂等、open=浮层开关、timer=防抖句柄、seq=请求令牌防旧覆盖新
    bound: false,
    open: false,
    timer: 0,
    seq: 0,
  };

  // 全局搜索浮层动态注入（document.body 末尾——常态 display:none 零布局影响）；
  // input 防抖 300ms 拉取、Esc（输入框路径）/点幕布收浮层、结果点击经
  // data-ds-search-jump 委托跳转（mousedown 拦截防夺焦点令点击先于收起）
  function dsSearchInit() {
    if (DS_SEARCH.bound) return;
    if (document.getElementById("ds-search-layer")) return;
    DS_SEARCH.bound = true;
    const layer = document.createElement("div");
    layer.id = "ds-search-layer";
    layer.style.display = "none"; // 常态隐藏：不参与任何布局（修复顶栏注入撑宽致检查器右移出视口）
    layer.style.position = "fixed";
    layer.style.inset = "0";
    layer.style.zIndex = "70";
    layer.style.background = "rgba(8,14,22,.46)";
    layer.innerHTML =
      '<div role="dialog" aria-label="全局搜索" style="position:absolute;top:12vh;left:50%;' +
      'transform:translateX(-50%);width:540px;max-width:92vw;background:#fff;' +
      'border-radius:8px;box-shadow:0 10px 32px rgba(15,35,70,.28);overflow:hidden">' +
      '<input id="ds-top-search" type="text" autocomplete="off" spellcheck="false" ' +
      'placeholder="全局搜索：统一体/流/事件/问题/产物" aria-label="全局搜索（统一体/流/事件/问题/产物）" ' +
      'style="display:block;width:100%;box-sizing:border-box;padding:10px 14px;font-size:13px;' +
      'border:0;border-bottom:1px solid #b9c4d0;outline:none">' +
      '<div id="ds-search-drop" style="max-height:56vh;overflow:auto;background:#fff"></div></div>';
    document.body.appendChild(layer);
    const input = document.getElementById("ds-top-search");
    const drop = document.getElementById("ds-search-drop");
    if (!input || !drop) return;
    input.addEventListener("input", function () {
      if (DS_SEARCH.timer) clearTimeout(DS_SEARCH.timer);
      DS_SEARCH.timer = setTimeout(dsSearchRun, 300); // 防抖 300ms（连续输入只发末次）
    });
    input.addEventListener("keydown", function (event) {
      if (event.key === "Escape") dsSearchClose(); // Esc 收浮层（不清词；输入框聚焦路径）
    });
    layer.addEventListener("mousedown", function (event) { // 点幕布收浮层
      if (event.target === layer) dsSearchClose();
    });
    drop.addEventListener("mousedown", function (event) { event.preventDefault(); });
    drop.addEventListener("click", function (event) { // 跳转委托（kind=definition|artifact）
      const hit = event.target.closest ? event.target.closest("[data-ds-search-jump]") : null;
      if (hit) dsSearchJump(String(hit.dataset.dsSearchJump || ""), String(hit.dataset.dsSearchKey || ""));
    });
  }

  // / 键开：显示浮层＋聚焦输入框（已有词即跑一次搜索）
  function dsSearchOpen() {
    const layer = document.getElementById("ds-search-layer");
    const input = document.getElementById("ds-top-search");
    if (!layer || !input) return;
    layer.style.display = "block";
    DS_SEARCH.open = true;
    input.focus();
    if (String(input.value || "").trim()) dsSearchRun();
  }

  // 关：隐藏浮层＋收结果（DS_SEARCH.open 复位于层显隐之后）
  function dsSearchClose() {
    const layer = document.getElementById("ds-search-layer");
    if (layer) layer.style.display = "none";
    DS_SEARCH.open = false;
    dsSearchHide();
  }

  function dsSearchHide(drop) {
    const box = drop || document.getElementById("ds-search-drop");
    if (box) box.innerHTML = "";
  }

  // 拉取：空词收浮层不请求（判据 3）；非空 GET /api/search?q=（encodeURIComponent 编码）
  async function dsSearchRun() {
    const input = document.getElementById("ds-top-search");
    const drop = document.getElementById("ds-search-drop");
    if (!input || !drop) return;
    const q = String(input.value || "").trim();
    if (!q) { dsSearchHide(drop); return; }
    const token = DS_SEARCH.seq = DS_SEARCH.seq + 1;
    drop.classList.remove("hidden");
    drop.innerHTML = '<div class="ds-insp-hint">搜索中…（' + esc(q) + "）</div>";
    let data;
    try {
      data = await getJSON("/api/search?q=" + encodeURIComponent(q));
    } catch (err) {
      if (token !== DS_SEARCH.seq) return;
      drop.innerHTML = '<div class="ds-insp-hint">搜索失败：' +
        esc(String((err && err.message) || err)) + "</div>";
      return;
    }
    if (token !== DS_SEARCH.seq) return;
    dsSearchRender(drop, (data && data.groups) || {}, q);
  }

  // 五组渲染（统命中>0 恒显五类组标题＋计数；全空显「无匹配」；条目 data-ds-search-jump）
  function dsSearchRender(drop, groups, q) {
    const cats = [ // 五类：键 / 展示名 / 跳转类别（definition=定义记录；artifact=产物页签）
      ["definitions", "统一体（定义）", "definition"],
      ["streams", "流（契约）", "definition"],
      ["events", "事件（字典）", "definition"],
      ["issues", "问题（当前校验）", "definition"],
      ["artifacts", "产物（生成索引）", "artifact"],
    ];
    let total = 0;
    cats.forEach(function (cat) {
      total += Array.isArray(groups[cat[0]]) ? groups[cat[0]].length : 0;
    });
    if (!total) {
      drop.innerHTML = '<div class="ds-insp-hint">无匹配（' + esc(q) + "）</div>";
      return;
    }
    let html = "";
    cats.forEach(function (cat) {
      const rows = Array.isArray(groups[cat[0]]) ? groups[cat[0]] : [];
      html += '<div class="ds-insp-hint"><b>' + cat[1] + "</b> · " + rows.length + "</div>";
      rows.forEach(function (row) {
        html += '<div class="ds-palette-item" data-ds-search-jump="' + esc(cat[2]) +
          '" data-ds-search-key="' + esc(String((row && row.id) || "")) + '" role="link" tabindex="0">' +
          "<b>" + esc(String((row && row.label) || "")) + "</b><i>" +
          esc(String((row && row.sub) || "")) + "</i></div>";
      });
    });
    drop.innerHTML = html;
  }

  // 跳转委托：artifact → 生成产物页签（dsAuditJumpArtifact 同源）；其余四类 →
  // 检查器记录页签（dsInspOpenRecord 同源——定义/流/事件/问题均落所属定义记录）
  function dsSearchJump(kind, key) {
    if (!key) return;
    if (kind === "artifact") dsAuditJumpArtifact(key);
    else dsInspOpenRecord(key);
    dsSearchClose(); // 跳转即关浮层（浮层为 fixed 全屏薄幕，不关会盖住跳转目标）
  }

  // 检查器事件绑定（幂等 DS_INSP.bound）：页签条点击切换＋内容容器 change/click 冒泡委托
  // （#ds-insp-body innerHTML 全量重建下事件不丢）
  function dsBindInspector() {
    if (DS_INSP.bound) return;
    const bar = document.querySelector("#designer .ds-insp-tabs");
    const box = document.getElementById("ds-insp-body");
    if (!bar || !box) return;
    DS_INSP.bound = true;
    bar.addEventListener("click", function (event) {
      const btn = event.target.closest ? event.target.closest("[data-ds-insp]") : null;
      if (!btn) return;
      DS_INSP.tab = String(btn.dataset.dsInsp);
      dsInspTabsSync();
      dsRenderInspector();
    });
    box.addEventListener("change", function (event) {
      const input = event.target.closest ?
        event.target.closest("[data-ds-insp-field], [data-ds-insp-param], [data-ds-insp-ls], [data-ds-insp-contract], [data-ds-insp-timer], [data-ds-insp-fn], [data-ds-insp-rec], [data-ds-insp-mod]") : null;
      if (!input) return;
      if (input.dataset.dsInspFn !== undefined) { // 任务 8（P1-8）：fn 节（ref/expr/样本）——记录/画布分流提交
        dsInspFnCommit(input);
        return;
      }
      if (input.dataset.dsInspRec !== undefined) { // 任务 8（P1-8）：记录身份页字段 → PATCH（不触碰画布 DSL）
        dsInspRecFieldCommit(input);
        return;
      }
      if (input.dataset.dsInspMod !== undefined) { // 任务 8（P1-8）：模块开关（画布 set_model / 记录 PATCH）
        dsInspModCommit(input);
        return;
      }
      dsSyncFromText(); // 文本框手改优先
      const dsl = OPS.designDsl;
      if (input.dataset.dsInspLs !== undefined) { // 任务 10b：State 页 local_state 默认值提交
        if (dsl && typeof dsl === "object") dsInspLsCommit(input, dsl);
        return;
      }
      if (input.dataset.dsInspContract !== undefined) { // 任务 10b：io 页背压参数提交（写 dsl.streams）
        if (dsl && typeof dsl === "object") dsInspContractCommit(input, dsl);
        return;
      }
      if (input.dataset.dsInspTimer !== undefined) { // 任务 10b：timer 页条目字段提交（kind/interval/end_time/child）
        if (dsl && typeof dsl === "object") dsInspTimerCommit(input, dsl);
        return;
      }
      if (input.dataset.dsInspParam !== undefined) { // fn 页参数提交
        const hit = (dsl && DS.sel.size === 1) ? dsInspFindBody(dsl, Array.from(DS.sel)[0]) : null;
        if (hit) dsInspParamCommit(input, hit.body);
        return;
      }
      dsInspFieldCommit(input); // 项目级/身份页/State 展示字段提交
    });
    box.addEventListener("click", function (event) {
      const btn = event.target.closest ? event.target.closest("[data-ds-insp-btn]") : null;
      if (!btn) return;
      const act = String(btn.dataset.dsInspBtn);
      if (act === "rec-close") { // 任务 8（P1-8）：记录模式横幅 ✕ 关闭（回画布检查）
        dsInspRecClose();
        return;
      }
      if (act === "mig-open") { // 任务 9（P1-9）：记录横幅「迁移向导」开三栏向导（绑 DS_INSP.record，无画布 DSL 依赖）
        dsMigOpen();
        return;
      }
      if (act === "pubwiz-open") { // v3-7 任务 5（P5/H13）：记录横幅「发布向导」开六步向导（绑 DS_INSP.record 真实定义记录）
        dsPubWizOpen();
        return;
      }
      if (act === "fn-try") { // 任务 8（P1-8）：fn.expr 试跑（记录/画布同入口；不依赖画布选中）
        dsInspFnTry(btn);
        return;
      }
      if (act === "eval") { // fn 页试算（异步不阻塞编辑）
        dsInspEvalExpr(btn);
        return;
      }
      dsSyncFromText();
      const dsl = OPS.designDsl;
      if (act === "grid" || act === "snap") { // 项目级视图镜像开关（与画布工具组同源 DS.view）
        DS.view[act] = !DS.view[act];
        const el = document.getElementById(act === "grid" ? "ds-grid-t" : "ds-snap-t");
        if (el) el.classList.toggle("on", DS.view[act]);
        btn.classList.toggle("on", DS.view[act]);
        if (act === "grid") dsApplyView();
        dsCommitView(); // 任务 5.5：纯视图变更只写本地工作副本（随下次提交持久化）
        return;
      }
      if (DS.sel.size > 1 && dsl && typeof dsl === "object") { // 任务 10d：多选批量面板分发（先于单选守卫）
        if (act === "batch-param") return dsInspBatchParamApply(dsl);
        if (act === "batch-sub-add" || act === "batch-prod-add") {
          return dsInspBatchStreamAdd(dsl, act === "batch-sub-add" ? "subscribe" : "produce");
        }
        if (act === "batch-sub-del" || act === "batch-prod-del") {
          return dsInspBatchStreamDel(dsl, act === "batch-sub-del" ? "subscribe" : "produce");
        }
        if (act === "batch-fold") return dsInspBatchFold(dsl, btn.dataset.fold !== "0");
        if (act === "batch-align") return dsInspBatchAlign(dsl, String(btn.dataset.mode || "left"));
        if (act === "batch-distribute") return dsInspBatchDistribute(dsl, String(btn.dataset.axis || "x"));
        return;
      }
      if (!dsl || typeof dsl !== "object" || DS.sel.size !== 1) return;
      const hit = dsInspFindBody(dsl, Array.from(DS.sel)[0]);
      if (!hit) return;
      if (act === "ref-del") return dsInspRefDel(dsl, hit, btn); // 任务 10b：io 页流引用删除
      if (act === "ref-add") return dsInspRefAdd(dsl, hit, btn); // 任务 10b：io 页流引用新增
      if (act === "ls-del") return dsInspLsDel(dsl, hit, btn); // 任务 10b：State 页 local_state 删键
      if (act === "ls-add") return dsInspLsAdd(dsl, hit); // 任务 10b：State 页 local_state 增键
      if (act === "stream-draft") return dsInspStreamDraft(dsl, btn); // 任务 10b：io 页缺契约一键草稿
      if (act === "timer-del") return dsInspTimerDel(dsl, hit, btn); // 任务 10b：timer 页删条目
      if (act === "timer-add") return dsInspTimerAdd(dsl, hit); // 任务 10b：timer 页增条目
      if (act === "promote") return dsInspPromote(dsl, hit); // 任务 10c：fold 页提升复合体（DSL 级 composite 化＋重构记录）
      if (act === "demote") return dsInspDemote(dsl, hit); // 任务 10c：fold 页降合展开子体＋重构记录
      if (act === "fold") dsInspFoldToggle(dsl, hit);
      else if (act === "delete") dsInspDeleteBody(dsl, hit); // 身份页/折叠页删除检验共用（删后自动 dsValidate）
    });
    box.addEventListener("input", function (event) { // 任务 8（P1-8）：fn.expr 语法即时校验（防抖 400ms）
      const area = event.target.closest ? event.target.closest('[data-ds-insp-fn="expr"]') : null;
      if (area) dsInspFnCheckDebounced();
    });
  }

  /* ---------- v2.0 任务 11a：底部面板——四页签接线（问题/表达式控制台/DSL 文本/编译产物） ----------
     十页签基座 dsBottomSetTab：同页签再点＝收起；#ds-dsl-pane（DSL 文本常驻容器，#design-json
     自检查器迁入，收起隐藏不销毁——未应用文本不丢失）与 #ds-bottom-body（innerHTML 渲染容器）
     互斥展开，全收起时底部塌缩、画布占满剩余高度。问题页签渲染 DS.validate 原始缓存：lint
     issues（rule/level/body/stream/message/fix）＋designer issues（code/level/body_ids/
     message）＋编译失败行（compile_error/type_errors），error/warning/info 分级着色，行点击
     dsFocusBody 画布定位（单选＋连线重绘＋视口居中＋卡片一次性闪烁）；表达式控制台 POST
     /api/designer/expression 独立试算（样例 JSON 解析失败即拒发请求；历史会话内 ≤12 条点击
     回填；纯安全求值不进运行态）；编译产物页签 POST /api/designer/compile 渲染 counts 行＋
     六表折叠（体表/订阅表/定时注册表/流契约表/六槽快照/执行计划；前两表首次默认展开，展开态
     会话记忆；过期令牌防旧响应覆盖；请求失败红色横幅＋重新编译）。事件字典/流契约/定时器堆/
     快照差异/重构日志/观测六页签接线（任务 11b 落地——详注见下方 11b 段）。 */
  /* ---------- v2.0 任务 11b：底部面板后六页签接线 ----------
     事件字典：dsl.design.events 行内表格（kind/类别/schema 字段/版本/兼容性推导列——版本>1
     「需兼容性检查」琥珀徽标、v1「初始」）；新增 kind 查重、行内编辑、升版 v+1、删除 confirm；
     每条编辑链 dsPushUndo→写回→dsRefreshAll→dsValidate。流契约：dsl.streams 每流折叠卡片
     （schema/key/order/buffer/semantics/capacity 行内编辑；buffer 仅 Bounded/Latest、capacity
     正整数校验；新建草稿 subject/FIFO/Bounded/Snapshot/64；删除 confirm 提示产/订引用方；
     DSL 无「过滤」「delta 基线」契约字段——只读注如实标注不臆造）。定时器堆：「只读：不可
     编辑堆」双段——DSL 注册对照 POST /api/designer/compile timer_registry＋运行堆 GET
     /api/telemetry timers（now/entries/log），零编辑控件（编辑走检查器「定时注册」页签）。
     快照差异：草稿（#design-json）↔运行（GET /api/design）体级 diff（新增/移除/变更——
     params/subscribe/produce/timers/children 逐字段行；空态「草稿与运行系统一致」）＋六槽
     snapshot_slots 两次编译比对（编译失败红字不阻断体级对比；「刷新对比」；独立过期令牌）。
     重构日志：GET /api/designer/refactor（ts 降序）渲染 kind 徽标/时间/说明/语义差异/前后
     摘要前 8 位/回放兼容标记（equivalence 字段存在才渲染）；空态「暂无重构记录」＋刷新。
     观测：DS.observe 关＝「按 R 开启观测后显示」占位＋当前开关态；开＝单次 GET
     /api/lag＋/api/graph 只读汇总（任务 8/P8-H24：数据源改体的视图事件输出通道——
     bodies[].produce 含 view.render 逐体检测 M8 开关＋view.render 流推送/在队、
     滞后统计、图体流计数，不再拉取/拼装 /api/telemetry）＋「画布徽章/流速由观测叠加轮询刷新」注记（任务 12：R/命令面板开关同源
     dsObserveToggle、1.5s 轮询）；R 键/命令面板开关联动重渲染（本页不轮询，
     重进页签或重开观测重新拉取；叠加每轮联动本页 dsBottomObserveRefresh）。 */

  const DS_BOTTOM = { // 底部面板会话状态（tab＝当前展开页签；null＝全收起）
    tab: null,
    bound: false,
    exprView: null, // 任务 9（H25）：表达式控制台体输出缓存（console_view state——GET /api/designer/view/console_view；历史 ≤12 条后端化，跨会话持久）
    exprSeq: 0, // 任务 9（H25）：表达式控制台体输出拉取令牌（旧响应不覆盖新请求）
    compileSeq: 0, // 编译请求过期令牌（旧响应不覆盖新请求）
    compileOpen: {}, // 编译六表展开态记忆（key→bool）
    contractOpen: {}, // 任务 11b：流契约卡片展开态记忆（流名→bool）
    timerSeq: 0, // 任务 11b：定时器堆页拉取令牌（与 compileSeq 独立；旧响应不覆盖新请求）
    snapSeq: 0, // 任务 11b：快照差异页拉取令牌（旧响应不覆盖新请求）
    refactorSeq: 0, // 任务 11b：重构日志页拉取令牌（旧响应不覆盖新请求）
    observeSeq: 0, // 任务 11b：观测页拉取令牌（旧响应不覆盖新请求）
    testsSeq: 0, // 任务 11（P1-11 H19）：测试页拉取令牌（旧响应不覆盖新请求）
    defdiffSeq: 0, // 任务 11（P1-11 H19）：定义diff页拉取令牌（旧响应不覆盖新请求）
    artifactsSeq: 0, // 任务 11（P1-11 H19）：生成产物页拉取令牌（旧响应不覆盖新请求）
    auditSeq: 0, // 任务 11（P1-11 H19）：审计页拉取令牌（旧响应不覆盖新请求）
    collabSeq: 0, // 任务 11（P1-11 H19）：协作页拉取令牌（旧响应不覆盖新请求）
    issueFilter: { rule: "", category: "", body: "" }, // v3-7 任务 4（H32）：问题三维筛选（编号/类别/统一体；空＝不过滤）
    safefixSeq: 0, // 任务 4（H32）：安全修复候选拉取令牌（旧响应不覆盖新请求）
    safefix: null, // 任务 4（H32）：GET /{id}/safefix 候选缓存（null=未拉取；记录模式数据源）
    safefixConfirm: null, // 任务 4（H32）：修复预览确认盒（{code, diff, patch}；null=无确认）
    auditFilter: { since: "", until: "", actor: "", ai: false, definition_id: "", op: "" }, // v3-7 任务 6（H15）：审计五维筛选（时间窗两字段＋人＋AI 开关＋统一体＋操作类型；空＝不过滤）
    snapTarget: "", // v3-7 任务 6（H15）：审计跳转快照目标 id（dsAuditJumpSnapshot 记；快照差异页签注记行数据源）
  };

  // 任务 14（P14/H34/D-53 极简性收敛）：五流程页签名→常驻面板 id 映射——发布/发布向导/
  // 设计生成/测试面板/审查（原 #designer 层浮动 .ds-dialog 对话框整体迁 nav.ds-bottom
  // 内嵌面板；doc D:238「一屏可见（标签切换）」认可机制；hidden 切换不销毁＝状态保留，
  // 形制同 #ds-dsl-pane 先例；.ds-dialog 记账域余 #ds-yaml-dialog＋#ds-mig-dialog）
  const DS_PANES = {
    publish: "ds-pub-dialog",
    pubwiz: "ds-pub-wizard",
    gen: "ds-gen-dialog",
    testpanel: "ds-test-dialog",
    review: "ds-review-dialog",
  };

  function dsBottomApplyTab() { // 任务 14：DS_BOTTOM.tab 权威派生——五常驻面板/DSL 面板/body 互斥显隐
    const tab = DS_BOTTOM.tab;
    const isPaneTab = Object.prototype.hasOwnProperty.call(DS_PANES, String(tab || ""));
    const pane = document.getElementById("ds-dsl-pane");
    const body = document.getElementById("ds-bottom-body");
    if (pane) pane.classList.toggle("hidden", tab !== "dsl");
    if (body) body.classList.toggle("hidden", !tab || tab === "dsl" || isPaneTab);
    Object.keys(DS_PANES).forEach(function (name) {
      const box = document.getElementById(DS_PANES[name]);
      if (box) box.classList.toggle("hidden", tab !== name);
    });
  }

  function dsBottomShowTab(name) { // 任务 14：页签直开（非 toggle——相位/顶栏/记录横幅入口用）
    DS_BOTTOM.tab = String(name || "") || null;
    dsBottomApplyTab();
  }

  function dsBottomHideTab(name) { // 任务 14：条件收起（当前页签＝name 才收——关闭钮/Esc 用）
    if (DS_BOTTOM.tab === String(name || "")) {
      DS_BOTTOM.tab = null;
      dsBottomApplyTab();
    }
  }

  function dsBottomTabsSync() { // 页签 on 类＝DS_BOTTOM.tab（HTML 静态 on 为占位；运行时以此为准）
    document.querySelectorAll("#designer [data-ds-tab]").forEach(function (btn) {
      btn.classList.toggle("on", String(btn.dataset.dsTab) === DS_BOTTOM.tab);
    });
  }

  function dsBottomSetTab(name) {
    name = String(name || "");
    DS_BOTTOM.tab = DS_BOTTOM.tab === name ? null : name; // 同页签再点＝收起
    const pane = document.getElementById("ds-dsl-pane");
    const body = document.getElementById("ds-bottom-body");
    if (pane) pane.classList.toggle("hidden", DS_BOTTOM.tab !== "dsl");
    if (body) body.classList.toggle("hidden", !DS_BOTTOM.tab || DS_BOTTOM.tab === "dsl");
    dsBottomApplyTab(); // 任务 14：五常驻面板互斥派生（body/dsl-pane 同步收敛于此）
    dsBottomTabsSync();
    if (DS_BOTTOM.tab === "compile") dsBottomCompileRun(); // 激活即编译（只读不挂载）
    else if (DS_BOTTOM.tab === "tests") { // 任务 11（P1-11 H19）：测试——激活即拉面板＋结果
      dsBottomRender();
      dsBottomTestsRun();
    } else if (DS_BOTTOM.tab === "defdiff") { // 任务 11（P1-11 H19）：定义diff——激活即拉审查 diff
      dsBottomRender();
      dsBottomDefdiffRun();
    } else if (DS_BOTTOM.tab === "artifacts") { // 任务 11（P1-11 H19）：生成产物——激活即拉产物表
      dsBottomRender();
      dsBottomArtifactsRun();
    } else if (DS_BOTTOM.tab === "audit") { // 任务 11（P1-11 H19）：审计——激活即拉审计时间线
      dsBottomRender();
      dsBottomAuditRun();
    } else if (DS_BOTTOM.tab === "collab") { // 任务 11（P1-11 H19）：协作——激活即拉审查态
      dsBottomRender();
      dsBottomCollabRun();
    } else if (DS_BOTTOM.tab === "timers") { // 任务 11b：定时器堆——激活即拉双段只读视图
      dsBottomRender();
      dsBottomTimersRun();
    } else if (DS_BOTTOM.tab === "snapshots") { // 任务 11b：快照差异——激活即对比草稿↔运行
      dsBottomRender();
      dsBottomSnapshotsRun();
    } else if (DS_BOTTOM.tab === "refactor") { // 任务 11b：重构日志——激活即拉列表
      dsBottomRender();
      dsBottomRefactorRun();
    } else if (DS_BOTTOM.tab === "expression") { // 任务 9（H25）：表达式控制台——激活即拉体输出历史（console_view）
      dsBottomRender();
      dsBottomExprViewRun();
    } else if (DS_BOTTOM.tab === "observe") { // 任务 11b：观测——开才拉指标（关＝占位）
      dsBottomRender();
      if (DS.observe) dsBottomObserveRun();
    } else if (DS_BOTTOM.tab === "publish") { // 任务 14（H34）：发布页签——首次开走完整入口
      // （版本列表刷新）；已开再切回＝显示常驻面板保留态（hidden 切换不销毁）
      if (!DS_PUB.open) dsPubOpen();
    } else if (DS_BOTTOM.tab === "pubwiz") { // 任务 14（H34）：发布向导页签——首次开走完整
      // 入口（记录检查＋状态机重置＋取数）；已开再切回＝保留向导态
      if (!DS_PUBWIZ.open) dsPubWizOpen();
    } else if (DS_BOTTOM.tab === "gen") { // 任务 14（H34）：设计生成页签——首次开走完整入口
      if (!DS_GEN.open) dsGenOpen();
    } else if (DS_BOTTOM.tab === "testpanel") { // 任务 14（H34）：测试面板页签——首次开走完整
      // 入口（八层表取数）；已开再切回＝保留面板态
      if (!DS_TEST.open) dsTestOpen();
    } else if (DS_BOTTOM.tab === "review") { // 任务 14（H34）：审查页签——首次开走完整入口
      // （定义下拉＋diff 取数）；已开再切回＝保留审查态
      if (!DS_REVIEW.open) dsReviewOpen();
    } else if (DS_BOTTOM.tab === "issues") { // v3-7 任务 4（H32）：问题页签——记录模式激活即拉安全修复候选
      dsBottomRender();
      if (DS_INSP.record && DS_INSP.record.id) dsBottomSafefixRun();
    } else if (DS_BOTTOM.tab && DS_BOTTOM.tab !== "dsl") dsBottomRender();
  }

  function dsBottomRender() {
    const body = document.getElementById("ds-bottom-body");
    if (!body || !DS_BOTTOM.tab || DS_BOTTOM.tab === "dsl") return;
    if (DS_BOTTOM.tab === "issues") body.innerHTML = dsBottomIssuesHtml();
    else if (DS_BOTTOM.tab === "tests") body.innerHTML = dsBottomTestsHtml(); // 任务 11（P1-11 H19）：测试
    else if (DS_BOTTOM.tab === "defdiff") body.innerHTML = dsBottomDefdiffHtml(); // 任务 11（P1-11 H19）：定义diff
    else if (DS_BOTTOM.tab === "artifacts") body.innerHTML = dsBottomArtifactsHtml(); // 任务 11（P1-11 H19）：生成产物
    else if (DS_BOTTOM.tab === "expression") body.innerHTML = dsBottomExprHtml();
    else if (DS_BOTTOM.tab === "events") body.innerHTML = dsBottomEventsHtml(); // 任务 11b：事件字典
    else if (DS_BOTTOM.tab === "contracts") body.innerHTML = dsBottomContractsHtml(); // 任务 11b：流契约
    else if (DS_BOTTOM.tab === "timers") body.innerHTML = dsBottomTimersHtml(); // 任务 11b：定时器堆（只读）
    else if (DS_BOTTOM.tab === "snapshots") body.innerHTML = dsBottomSnapshotsHtml(); // 任务 11b：快照差异
    else if (DS_BOTTOM.tab === "audit") body.innerHTML = dsBottomAuditHtml(); // 任务 11（P1-11 H19）：审计
    else if (DS_BOTTOM.tab === "collab") body.innerHTML = dsBottomCollabHtml(); // 任务 11（P1-11 H19）：协作
    else if (DS_BOTTOM.tab === "refactor") body.innerHTML = dsBottomRefactorHtml(); // 任务 11b：重构日志
    else if (DS_BOTTOM.tab === "observe") body.innerHTML = dsBottomObserveHtml(); // 任务 11b：观测
  }

  /* ---------- 问题页签：DS.validate 原始缓存渲染（分级着色/规则编号/点击定位/修复建议） ---------- */

  function dsBottomLevelKey(level) { // level 归一（lint 用 warning；designer 兼容 warn/info）
    if (level === "error") return "error";
    if (level === "warning" || level === "warn") return "warning";
    return "info";
  }

  /* ---------- v3-7 任务 4（P4/H32）：问题三维筛选（判据 4）＋字段级路径标红（判据 5）＋一键安全修复 ---------- */

  function dsIssueCategory(code) { // 问题码类别（与后端 config.safefixes.rule_category 同构）
    code = String(code || "");
    if (code.indexOf("E-PORT") === 0) return "端口契约";
    if (code === "DS-CYCLE-01" || code === "DS-COMPILE-01") return "设计";
    if (code.indexOf("SF-") === 0) return "补全";
    if (/^(L([1-9]|10)|17\.3|13\.5\.2|17\.6|17\.10|17\.43|4\.4)$/.test(code)) return "结构";
    return "其他";
  }

  function dsIssueItem(level, code, body, stream, message, fix, path, bodyIds) { // 问题行统一形态
    return {
      level: String(level || "info"), code: String(code || ""), body: String(body || ""),
      stream: String(stream || ""), message: String(message || ""), fix: String(fix || ""),
      path: String(path || ""), bodyIds: Array.isArray(bodyIds) ? bodyIds : [],
    };
  }

  function dsFilterIssues(items) { // H32 判据 4：三维筛选（编号/类别/统一体）交集——与后端 filter_issues 同构
    const filter = DS_BOTTOM.issueFilter;
    return (items || []).filter(function (item) {
      if (filter.rule && item.code !== filter.rule) return false;
      if (filter.category && dsIssueCategory(item.code) !== filter.category) return false;
      if (filter.body) {
        const bodies = String(item.body || "").split(",");
        if (filter.body !== item.body && item.bodyIds.indexOf(filter.body) < 0 &&
            bodies.indexOf(filter.body) < 0) return false;
      }
      return true;
    });
  }

  function dsBottomFilterBarHtml(items) { // H32：规则筛选栏（三维选项从未过滤全集提取；值挂 DS_BOTTOM.issueFilter）
    const rules = [], cats = [], bodies = [];
    (items || []).forEach(function (item) {
      if (item.code && rules.indexOf(item.code) < 0) rules.push(item.code);
      const cat = dsIssueCategory(item.code);
      if (cat && cats.indexOf(cat) < 0) cats.push(cat);
      (item.bodyIds.length ? item.bodyIds : String(item.body || "").split(",")).forEach(function (name) {
        name = String(name || "").trim();
        if (name && bodies.indexOf(name) < 0) bodies.push(name);
      });
    });
    const filter = DS_BOTTOM.issueFilter;
    function sel(kind, label, values, cur) {
      values = values.slice().sort();
      let html = '<label style="margin-right:12px;font-size:12px;color:#8892a6">' + label +
        ' <select data-ds-issue-filter="' + kind + '" style="font-size:12px">' +
        '<option value="">全部</option>';
      values.forEach(function (value) {
        html += '<option value="' + esc(value) + '"' + (value === cur ? " selected" : "") +
          ">" + esc(value) + "</option>";
      });
      return html + "</select></label>";
    }
    return '<div style="padding:4px 12px;border-bottom:1px solid #262c3a;display:flex;flex-wrap:wrap;align-items:center">规则筛选：' +
      sel("rule", "编号", rules, filter.rule) +
      sel("category", "类别", cats, filter.category) +
      sel("body", "统一体", bodies, filter.body) +
      "</div>";
  }

  function dsMarkFieldError(path) { // H32 判据 5：字段级标红——path 末段映射检查器字段/参数控件（内联红框 2.5s，零 CSS 改动）
    path = String(path || "");
    if (!path) return;
    const field = path.split(".").pop();
    const input = document.querySelector('[data-ds-insp-field="' + dsCssEsc(field) + '"]') ||
      document.querySelector('[data-ds-insp-param="' + dsCssEsc(field) + '"]');
    if (!input || input.classList.contains("ds-field-error")) return;
    input.classList.add("ds-field-error");
    input.style.boxShadow = "0 0 0 2px #d9534f";
    setTimeout(function () {
      input.classList.remove("ds-field-error");
      input.style.boxShadow = "";
    }, 2500);
  }

  function dsBottomSafefixHtml() { // H32：一键安全修复区（记录模式＝定义域候选；经 PATCH 管线＋乐观锁＋审计）
    const rec = DS_INSP.record;
    let html = '<div class="ds-bottom-head" style="margin-top:8px"><b>安全修复</b>' +
      '<span>白名单纯机械修复（预览→应用→即时重校验）· 经 PATCH 管线＋expectedVersion＋审计</span></div>';
    if (!rec || !rec.id) {
      return html + '<div class="ds-bottom-note">打开定义记录（资源库点行进入记录模式）后可预览/一键安全修复；语义类问题一律不出修复按钮。</div>';
    }
    const hits = Array.isArray(DS_BOTTOM.safefix) ? DS_BOTTOM.safefix : null;
    if (hits === null) {
      return html + '<div class="ds-bottom-note">正在拉取 ' + esc(rec.id) + " 的修复候选（GET /api/definitions/{id}/safefix）…</div>";
    }
    if (!hits.length) {
      return html + '<div class="ds-bottom-note">' + esc(rec.id) + " 暂无可安全修复项（白名单五码零命中）。</div>";
    }
    html += hits.map(function (hit) {
      return '<div class="ds-issue-row ds-lv-' + dsBottomLevelKey(hit.level) + '">' +
        '<i class="ds-issue-badge">' + esc(String(hit.code || "")) + "</i>" +
        '<div class="ds-issue-main"><b>' + esc(String(hit.message || "")) + "</b>" +
        '<div class="ds-issue-meta">' + esc([hit.category, hit.body].filter(Boolean).join(" · ")) + "</div>" +
        '<code class="ds-issue-path" style="display:inline-block;padding:1px 6px;margin:2px 0;background:#333a4d;color:#c9d4e8;border-radius:4px;font-size:11px">' +
          esc(String(hit.path || "")) + "</code>" +
        '<div class="ds-issue-fix">修复：' + esc(String(hit.fix || "")) + "</div>" +
        '<div style="margin-top:4px"><button type="button" class="ds-bottom-btn" data-ds-bottom-btn="safefix-preview" data-ds-key="' +
          esc(String(hit.code || "")) + '">修复</button></div>' +
        "</div></div>";
    }).join("");
    const confirm = DS_BOTTOM.safefixConfirm;
    if (confirm && confirm.code) { // 修复预览确认盒（diff：改动顶层键＋定义摘要前后）
      const diff = confirm.diff || {};
      html += '<div style="margin:6px 12px;padding:8px 10px;border:1px solid #4a5570;border-radius:6px;background:#1d2230">' +
        "<b>修复预览 · " + esc(confirm.code) + "</b>" +
        '<div style="font-size:12px;color:#8892a6;margin:4px 0">改动顶层键：' +
          esc((diff.changed || []).join(", ") || "—") + "</div>" +
        '<div style="font-size:12px;color:#8892a6;margin:4px 0">定义摘要：' +
          esc(String(diff.before || "").slice(0, 12)) + " → " + esc(String(diff.after || "").slice(0, 12)) + "</div>" +
        '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="safefix-apply" data-ds-key="' +
          esc(confirm.code) + '">应用修复（PATCH 管线）</button> ' +
        '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="safefix-cancel">取消</button></div>';
    }
    return html;
  }

  function dsBottomSafefixRun() { // H32：拉取安全修复候选（只读扫描；拉取令牌防旧覆盖新）
    const rec = DS_INSP.record;
    if (!rec || !rec.id) return;
    const seq = ++DS_BOTTOM.safefixSeq;
    getJSON("/api/definitions/" + encodeURIComponent(rec.id) + "/safefix").then(function (data) {
      if (seq !== DS_BOTTOM.safefixSeq || !data || !data.ok) return;
      DS_BOTTOM.safefix = Array.isArray(data.hits) ? data.hits : [];
      if (DS_BOTTOM.tab === "issues") dsBottomRender();
    }).catch(function () {
      if (seq !== DS_BOTTOM.safefixSeq) return;
      DS_BOTTOM.safefix = [];
      if (DS_BOTTOM.tab === "issues") dsBottomRender();
    });
  }

  const DS_SAFEFIX_OPERATOR = "inspector"; // H32：修复操作身份（常量形式——检查器既有 operator 字面锚点计数不动）

  function dsSafefixPreview(code) { // H32：修复预览（preview=true 纯算 diff：零落盘、rev 不动、expectedVersion 不消耗）
    const rec = DS_INSP.record;
    if (!rec || !rec.id) return designMsg("打开定义记录（资源库点行）后才能安全修复");
    postJSON("/api/definitions/" + encodeURIComponent(rec.id) + "/safefix", {
      codes: [code], preview: true, expectedVersion: rec.rev, operator: DS_SAFEFIX_OPERATOR,
    }).then(function (data) {
      if (!data || !data.ok || !data.diff) {
        designMsg("修复预览失败：" + String((data && data.error) || "应答异常"));
        return;
      }
      const applied = data.applied || [];
      if (!applied.length) {
        designMsg("该项当前无预览改动（非命中态）——重扫候选");
        dsBottomSafefixRun();
        return;
      }
      DS_BOTTOM.safefixConfirm = { code: code, diff: data.diff };
      dsBottomRender();
    }).catch(function (err) {
      designMsg("修复预览失败：" + String((err && err.message) || err) + "（语义类/未知码一律 400 无安全修复）");
    });
  }

  function dsSafefixApply(code) { // H32：应用修复（preview=false 经 PATCH 管线；409 重同步；成功即时重扫候选＝即时重校验）
    const rec = DS_INSP.record;
    if (!rec || !rec.id) return designMsg("打开定义记录（资源库点行）后才能安全修复");
    fetch("/api/definitions/" + encodeURIComponent(rec.id) + "/safefix", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        codes: [code], preview: false, expectedVersion: rec.rev, operator: DS_SAFEFIX_OPERATOR,
      }),
    }).then(function (res) {
      return res.json().then(function (data) { return { status: res.status, data: data }; });
    }).then(function (out) {
      const data = out.data || {};
      if (out.status === 200 && data.ok) {
        DS_BOTTOM.safefixConfirm = null;
        designMsg("已应用安全修复 " + code + "（经 PATCH 管线，审计留痕）——重扫候选/重同步记录");
        dsInspOpenRecord(rec.id, true); // 重同步记录（新 rev）＋检查器重渲染
        dsBottomSafefixRun();           // 即时重校验：重扫候选（已修码不再命中）
        dsLibDefsRefresh();
        return;
      }
      if (out.status === 409) {
        DS_BOTTOM.safefixConfirm = null;
        designMsg("修复遇到 409（记录已被并发修改）——已重同步记录，请重试");
        dsInspOpenRecord(rec.id, true);
        dsBottomSafefixRun();
        return;
      }
      designMsg("应用修复失败：" + String(data.error || ("HTTP " + out.status)));
    }).catch(function (err) {
      designMsg("应用修复失败：" + String((err && err.message) || err));
    });
  }

  function dsBottomIssuesHtml() {
    const res = DS.validate;
    if (!res) {
      return '<div class="ds-bottom-head"><b>问题</b><span>尚未校验</span>' +
        '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="revalidate">重新校验</button></div>' +
        '<div class="ds-bottom-note">尚无校验结果（免挂载 POST /api/designer/validate）。点「重新校验」或顶栏「校验」。</div>' +
        dsBottomSafefixHtml();
    }
    const lint = res.lint || {};
    const lintIssues = Array.isArray(lint.issues) ? lint.issues : [];
    const designer = Array.isArray(res.issues) ? res.issues : [];
    // H32：问题行统一形态（供三维筛选；lint 行带后端 enrich_issue_paths 富化的
    // 字段级 path——判据 5；raw/src 保留原始行——渲染走下方原调用形态）
    const all = lintIssues.map(function (item) {
      const norm = dsIssueItem(item && item.level, item && item.rule, (item && item.body) || "",
        (item && item.stream) || "", (item && item.message) || "", (item && item.fix) || "",
        (item && item.path) || "", []);
      norm.raw = item;
      norm.src = "lint";
      return norm;
    }).concat(designer.map(function (item) {
      const ids = (Array.isArray(item && item.body_ids) ? item.body_ids : []).join(",");
      const norm = dsIssueItem(item && item.level, item && item.code, ids, "",
        (item && item.message) || "", "", "", (Array.isArray(item && item.body_ids) ? item.body_ids : []).map(String));
      norm.raw = item;
      norm.src = "designer";
      return norm;
    }));
    const filtered = dsFilterIssues(all); // H32 判据 4：三维筛选交集
    const counts = { error: 0, warning: 0, info: 0 };
    filtered.forEach(function (item) { counts[dsBottomLevelKey(item.level)] += 1; });
    let html = '<div class="ds-bottom-head"><b>问题</b><span>' + counts.error + " 错误 · " +
      counts.warning + " 警告 · " + counts.info +
      " 提示（" + filtered.length + "/" + all.length + ' 项）</span>' +
      '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="revalidate">重新校验</button></div>';
    html += dsBottomFilterBarHtml(all);
    let rows = "";
    if (res.compile_error) { // 编译失败行（validate 失败降级：compile_error＋type_errors）
      rows += '<div class="ds-issue-row ds-lv-error"><i class="ds-issue-badge">编译失败</i>' +
        '<div class="ds-issue-main"><b>' + esc(String(res.compile_error)) + "</b>";
      (Array.isArray(res.type_errors) ? res.type_errors : []).forEach(function (item) {
        rows += '<div class="ds-issue-sub">' + esc(typeof item === "string" ? item : JSON.stringify(item)) + "</div>";
      });
      rows += "</div></div>";
    }
    filtered.forEach(function (norm) {
      const item = norm.raw;
      if (norm.src === "designer") { // designer issues：code/level/body_ids/message
        rows += dsBottomIssueRowHtml(item && item.level, item && item.code,
          (Array.isArray(item && item.body_ids) ? item.body_ids : []).join(","), "", (item && item.message) || "", "");
        return;
      }
      rows += dsIssuePathWrap(norm.path, // lint：rule/level/body/stream/message/fix＋path 外包装（判据 5）
        dsBottomIssueRowHtml(item && item.level, item && item.rule, (item && item.body) || "",
          (item && item.stream) || "", (item && item.message) || "", (item && item.fix) || ""));
    });
    if (!rows) {
      rows = '<div class="ds-bottom-note">无问题' + (res.ok ? "（校验通过）" : "") +
        (filtered.length < all.length ? "（当前筛选 " + filtered.length + "/" + all.length + " 项）" : "") +
        "。</div>";
    }
    return html + rows + dsBottomSafefixHtml();
  }

  function dsBottomIssueRowHtml(level, code, body, stream, message, fix) {
    const key = dsBottomLevelKey(level);
    const text = { error: "错误", warning: "警告", info: "提示" }[key];
    const first = String(body || "").split(",")[0] || "";
    const meta = [code, body, stream ? "流 " + stream : ""].filter(Boolean);
    let html = '<div class="ds-issue-row ds-lv-' + key + '"' +
      (first ? ' data-ds-issue-body="' + esc(first) + '" title="点击定位画布节点"' : "") + ">" +
      '<i class="ds-issue-badge">' + text + "</i>" +
      '<div class="ds-issue-main"><b>' + esc(String(message || "")) + "</b>";
    if (meta.length) html += '<div class="ds-issue-meta">' + esc(meta.join(" · ")) + "</div>";
    if (fix) html += '<div class="ds-issue-fix">修复建议：' + esc(String(fix)) + "</div>";
    return html + "</div></div>";
  }

  // H32 判据 5：字段级路径外包装（data 属性＋徽标 chip——row 函数六参原形不动；
  // 内联样式零 CSS 文件改动）
  function dsIssuePathWrap(path, rowHtml) {
    path = String(path || "");
    if (!path) return rowHtml;
    return '<div class="ds-issue-path-wrap" data-ds-issue-path="' + esc(path) + '">' + rowHtml +
      '<code class="ds-issue-path" style="display:inline-block;padding:1px 6px;margin:2px 0 6px;background:#333a4d;color:#c9d4e8;border-radius:4px;font-size:11px">' +
      esc(path) + "</code></div>";
  }

  // 问题行点击 → 画布定位：单选该体（选中态/状态栏/检查器联动）＋视口居中（与 dsMiniJump
  // 同一 pan 数学，卡片半宽高修正）＋视口写回防抖＋卡片一次性高亮闪烁（.ds-flash 900ms 移除）
  function dsFocusBody(id) {
    id = String(id || "");
    if (!id) return;
    const dsl = OPS.designDsl || {};
    const node = (dsl.design && dsl.design.nodes && dsl.design.nodes[id]) || null;
    DS.linkSel = null; // 两类选中互斥（与点选卡片同规则）
    DS.sel = new Set([id]);
    dsPaintSel();
    dsDrawLinks();
    if (!node) return; // 无坐标元数据（如编译失败行）：仅选中不定位
    const canvas = dsCanvas();
    const card = canvas ? canvas.querySelector('.ds-card[data-id="' + dsCssEsc(id) + '"]') : null;
    const cw = (canvas && canvas.clientWidth) || 800;
    const ch = (canvas && canvas.clientHeight) || 480;
    DS.view.panX = cw / 2 - (num(node.x, 0) + (card ? card.offsetWidth / 2 : 0)) * DS.view.zoom;
    DS.view.panY = ch / 2 - (num(node.y, 0) + (card ? card.offsetHeight / 2 : 0)) * DS.view.zoom;
    dsApplyView();
    dsViewCommitSoon(); // 视口写回 design.view（350ms 防抖，与拖动平移同链）
    if (card) {
      card.classList.remove("ds-flash");
      void card.offsetWidth; // 重排触发：重复定位同一卡时重启闪烁动画
      card.classList.add("ds-flash");
      setTimeout(function () { card.classList.remove("ds-flash"); }, 900);
    }
  }

  /* ---------- 表达式控制台页签：独立试算（纯安全求值，不进运行态） ---------- */

  function dsBottomExprHtml() {
    let html = '<div class="ds-bottom-head"><b>表达式控制台</b><span>纯安全求值（AST 白名单），不进运行态</span></div>';
    html += '<div class="ds-expr-grid">' +
      '<label for="ds-expr-expr">表达式</label>' +
      '<textarea id="ds-expr-expr" rows="2" spellcheck="false" placeholder="state.close > ema(state.closes, 20)"></textarea>' +
      '<label for="ds-expr-sample">样例 JSON</label>' +
      '<textarea id="ds-expr-sample" rows="4" spellcheck="false">{}</textarea></div>';
    html += '<div class="ds-expr-ops"><button type="button" class="ds-bottom-btn" data-ds-bottom-btn="expr-run">试算</button>' +
      '<span id="ds-expr-out"></span></div>';
    html += '<div class="ds-expr-hist">' + dsBottomExprHistHtml() + "</div>";
    return html;
  }

  function dsBottomExprHistHtml() { // 历史（新→旧，≤12 条；console_view 体输出——点击回填表达式＋样例）
    const history = (DS_BOTTOM.exprView && DS_BOTTOM.exprView.history) || [];
    if (!history.length) {
      return '<div class="ds-bottom-note">暂无历史（console_view 体输出最近 12 条，点击条目回填表达式与样例）。</div>';
    }
    return history.map(function (item, index) {
      const out = item.ok ? "= " + JSON.stringify(item.value) : "✕ " + item.error;
      return '<div class="ds-expr-hi' + (item.ok ? "" : " bad") + '" data-ds-expr-hi="' + index + '" title="点击回填">' +
        "<code>" + esc(item.expr) + "</code><span>" + esc(out) + "</span></div>";
    }).join("");
  }

  async function dsBottomExprViewRun() { // 任务 9（H25）：拉表达式控制台体输出（console_view 历史区数据源）
    const box = document.getElementById("ds-bottom-body");
    if (!box || DS_BOTTOM.tab !== "expression") return;
    const token = DS_BOTTOM.exprSeq = DS_BOTTOM.exprSeq + 1; // 过期令牌
    try {
      const res = await getJSON("/api/designer/view/console_view");
      if (token !== DS_BOTTOM.exprSeq || !box.isConnected) return; // 过期响应丢弃
      DS_BOTTOM.exprView = res && res.state ? res.state : { history: [] }; // 体输出缓存（历史 ≤12 条后端化）
      const hist = box.querySelector(".ds-expr-hist");
      if (hist) hist.innerHTML = dsBottomExprHistHtml(); // 只刷新历史区：不清空已输入表达式/样例
    } catch (err) { /* 历史拉取失败：保留现缓存（求值应答不受影响） */ }
  }

  async function dsBottomExprRun() {
    const box = document.getElementById("ds-bottom-body");
    const exprEl = box && box.querySelector("#ds-expr-expr");
    const sampleEl = box && box.querySelector("#ds-expr-sample");
    const out = box && box.querySelector("#ds-expr-out");
    if (!exprEl || !sampleEl || !out) return;
    const expr = String(exprEl.value || "").trim();
    if (!expr) {
      out.className = "bad";
      out.textContent = "先填写表达式再试算";
      return;
    }
    const sampleText = String(sampleEl.value || "").trim() || "{}";
    let sample = {};
    try {
      sample = JSON.parse(sampleText);
    } catch (err) { // 样例 JSON 解析失败：不发请求
      out.className = "bad";
      out.textContent = "样例 JSON 无效：" + err.message;
      return;
    }
    out.className = "";
    out.textContent = "试算中…";
    try {
      const res = await postJSON("/api/designer/expression", { expr: expr, sample: sample });
      if (res.ok) {
        out.className = "ok";
        out.textContent = "= " + JSON.stringify(res.value);
      } else {
        out.className = "bad";
        out.textContent = "✕ " + String(res.error || "求值失败");
      }
      await dsBottomExprViewRun(); // 任务 9（H25）：历史入体（后端 console_eval_record 物化 console_view）——拉体输出刷新历史区
    } catch (err) {
      out.className = "bad";
      out.textContent = "✕ " + err.message;
    }
  }

  /* ---------- DSL 文本页签：常驻 #ds-dsl-pane（载入运行系统仅回填文本，不自动应用） ---------- */

  async function dsBottomLoadRunDsl() {
    if (!window.confirm("用运行系统当前 DSL 覆盖文本框？（不自动应用；应用走「编译并应用」）")) return;
    try {
      const data = await getJSON("/api/design");
      if (!data || !data.dsl) {
        designMsg("载入失败：响应缺少 dsl");
        return;
      }
      ensureDesignMeta(data.dsl); // 与 loadDesign 同口径：回填文本含画布元数据缺省键
      const el = document.getElementById("design-json");
      if (el) el.value = JSON.stringify(data.dsl, null, 2);
      designMsg("已载入运行系统 DSL，点击应用更新工作台");
    } catch (err) {
      designMsg("载入失败：" + err.message);
    }
  }

  /* ---------- 编译产物页签：counts 行＋六表折叠（compile_view 实际返回键；SDK 骨架后端无键位不臆造） ---------- */

  const DS_COMPILE_SECTIONS = [
    { key: "body_table", title: "体表", cols: ["id", "type", "role", "label", "subscribe", "produce", "params"] },
    { key: "subscription_table", title: "订阅表",
      cols: ["stream", "producers", "subscribers", "kinds", "semantics", "capacity", "key", "order", "buffer"] },
    { key: "timer_registry", title: "定时注册表", cols: ["body", "kind", "interval", "end_time", "child"] },
    { key: "stream_contracts", title: "流契约表",
      cols: ["name", "schema", "key", "order", "buffer", "semantics", "capacity"] },
    { key: "snapshot_slots", title: "六槽快照", cols: ["id", "slots"] },
    { key: "execution_plan", title: "执行计划", cols: ["order", "timers", "streams", "expanded", "eliminated"] },
  ];

  async function dsBottomCompileRun() {
    const box = document.getElementById("ds-bottom-body");
    if (!box) return;
    const dsl = designDsl(); // #design-json 当前文本为权威源（解析失败已提示）
    if (!dsl) {
      box.innerHTML = '<div class="ds-bottom-err">先载入当前图再编译（文本框无有效 DSL）。</div>';
      return;
    }
    const token = DS_BOTTOM.compileSeq = DS_BOTTOM.compileSeq + 1; // 过期令牌
    box.innerHTML = '<div class="ds-bottom-note">编译中…（POST /api/designer/compile，只读不挂载）</div>';
    try {
      const res = await postJSON("/api/designer/compile", { dsl: dsl });
      if (token !== DS_BOTTOM.compileSeq || !box.isConnected) return; // 过期响应丢弃
      if (!Object.keys(DS_BOTTOM.compileOpen).length) {
        DS_BOTTOM.compileOpen = { body_table: true, subscription_table: true }; // 首次编译前两表默认展开
      }
      box.innerHTML = dsBottomCompileHtml(res);
    } catch (err) { // 400 编译错误经 postJSON 抛 Error(.error)：红色横幅＋重新编译
      if (token !== DS_BOTTOM.compileSeq || !box.isConnected) return;
      box.innerHTML = '<div class="ds-bottom-err">编译失败：' + esc(String(err.message || err)) + "</div>" +
        '<div class="ds-bottom-ops"><button type="button" class="ds-bottom-btn" data-ds-bottom-btn="compile-run">重新编译</button></div>';
    }
  }

  function dsBottomCompileHtml(res) {
    const counts = (res && res.counts) || {};
    let html = '<div class="ds-bottom-head"><b>编译产物</b><span>体 ' + (Number(counts.bodies) || 0) +
      " · 流 " + (Number(counts.streams) || 0) + " · 定时 " + (Number(counts.timers) || 0) +
      '</span><button type="button" class="ds-bottom-btn" data-ds-bottom-btn="compile-run">重新编译</button></div>';
    DS_COMPILE_SECTIONS.forEach(function (sec) {
      const value = res ? res[sec.key] : null;
      const rows = Array.isArray(value) ? value : (value && typeof value === "object" ? [value] : []);
      html += '<div class="ds-compile-sec' + (DS_BOTTOM.compileOpen[sec.key] ? " open" : "") +
        '" data-ds-compile-sec="' + sec.key + '">' +
        '<button type="button" class="ds-compile-head" data-ds-compile-head="' + sec.key + '">' + esc(sec.title) +
        "<i>" + (Array.isArray(value) ? rows.length + " 行" : "1 组") + "</i></button>" +
        '<div class="ds-compile-body">' + dsBottomCompileTableHtml(sec, rows) + "</div></div>";
    });
    return html;
  }

  function dsBottomCompileTableHtml(sec, rows) {
    if (!rows.length) return '<div class="ds-bottom-note">空表。</div>';
    let html = '<table class="ds-compile-table"><thead><tr>';
    sec.cols.forEach(function (col) { html += "<th>" + esc(col) + "</th>"; });
    html += "</tr></thead><tbody>";
    rows.forEach(function (row) {
      html += "<tr>";
      sec.cols.forEach(function (col) {
        const text = dsBottomCellText(row ? row[col] : null);
        html += '<td title="' + esc(text) + '">' + esc(text) + "</td>";
      });
      html += "</tr>";
    });
    return html + "</tbody></table>";
  }

  function dsBottomCellText(value) { // 数组逗号并接、对象 JSON、空值 —
    if (value === null || value === undefined) return "—";
    if (Array.isArray(value)) return value.map(dsBottomCellText).join(",");
    if (typeof value === "object") return JSON.stringify(value);
    return String(value);
  }

  /* ---------- 任务 11b·事件字典页签：dsl.design.events 行内表格（kind/类别/schema 字段/版本/兼容性） ---------- */

  function dsBottomEventsHtml() {
    const dsl = OPS.designDsl;
    let html = '<div class="ds-bottom-head"><b>事件字典</b><span>design.events · kind/类别/schema 字段/版本/兼容性</span>' +
      '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="event-add">新增 kind</button></div>';
    const events = (dsl && dsl.design && dsl.design.events && typeof dsl.design.events === "object" &&
      !Array.isArray(dsl.design.events)) ? dsl.design.events : null;
    if (!events) return html + '<div class="ds-bottom-note">先载入当前图再编辑事件字典（design.events 缺失）。</div>';
    html += '<div class="ds-bottom-note">登记 kind 后行内补类别与 schema 字段（逗号分隔）；「升版」＝版本＋1 标记破坏性变更，需做兼容性检查。</div>';
    const kinds = Object.keys(events).sort();
    if (!kinds.length) return html + '<div class="ds-bottom-note">暂无登记 kind（design.events 为空）。</div>';
    html += '<table class="ds-compile-table ds-dic-table"><thead><tr><th>kind</th><th>类别</th>' +
      "<th>schema 字段</th><th>版本</th><th>兼容性</th><th>操作</th></tr></thead><tbody>";
    kinds.forEach(function (kind) {
      const rec = (events[kind] && typeof events[kind] === "object") ? events[kind] : {};
      const version = Math.max(1, Math.floor(num(rec.version, 1)));
      const schema = Array.isArray(rec.schema) ? rec.schema : [];
      html += "<tr><td>" + esc(kind) + "</td>" +
        '<td><input class="ds-dic-input" data-ds-event="category" data-ds-key="' + esc(kind) +
        '" value="' + esc(String(rec.category || "")) + '" placeholder="—"></td>' +
        '<td><input class="ds-dic-input ds-dic-wide" data-ds-event="schema" data-ds-key="' + esc(kind) +
        '" value="' + esc(schema.join(", ")) + '" placeholder="逗号分隔"></td>' +
        "<td>v" + version + "</td>" +
        "<td>" + (version > 1
          ? '<i class="ds-badge ds-badge-warn">需兼容性检查</i>'
          : '<i class="ds-badge ds-badge-init">初始</i>') + "</td>" +
        '<td><button type="button" class="ds-bottom-btn ds-dic-btn" data-ds-bottom-btn="event-bump" data-ds-key="' +
        esc(kind) + '">升版</button><button type="button" class="ds-bottom-btn ds-dic-btn" data-ds-bottom-btn="event-del" data-ds-key="' +
        esc(kind) + '">删除</button></td></tr>';
    });
    return html + "</tbody></table>";
  }

  function dsBottomEventAdd(dsl) { // 新增 kind（查重）→ 登记骨架 {category:"",schema:[],version:1}
    const kind = window.prompt("事件 kind（如 trade.tick）", "");
    if (kind === null || !kind.trim()) return;
    const key = kind.trim();
    if (dsl.design.events[key]) return designMsg("事件 kind 已存在：" + key);
    dsPushUndo("事件字典新增 " + key); // 任务 11b：登记前压撤销栈
    dsl.design.events[key] = { category: "", schema: [], version: 1 };
    dsRefreshAll();
    dsValidate(); // 编辑链统一校验（结果经 dsValidate 钩子回刷）
    designMsg("事件 kind 已登记：" + key + "（v1 · 初始）");
    dsBottomRender();
  }

  function dsBottomEventCommit(input, dsl) { // 行内编辑提交（change＝失焦/回车）：类别/schema 字段
    const field = String(input.dataset.dsEvent || "");
    const kind = String(input.dataset.dsKey || "");
    const rec = (dsl.design.events[kind] && typeof dsl.design.events[kind] === "object")
      ? dsl.design.events[kind] : null;
    if (!rec) return designMsg("事件 kind 不存在：" + kind);
    if (field === "category") {
      const value = String(input.value || "").trim();
      if (String(rec.category || "") === value) return; // 未变不压栈不写回
      dsPushUndo("事件字典类别 " + kind); // 任务 11b：类别变更前压撤销栈
      rec.category = value;
    } else if (field === "schema") {
      const seen = {};
      const value = String(input.value || "").split(/[\s,，]+/).map(function (item) {
        return item.trim();
      }).filter(Boolean).filter(function (item) { // 保序去重
        if (seen[item]) return false;
        seen[item] = true;
        return true;
      });
      if (JSON.stringify(Array.isArray(rec.schema) ? rec.schema : []) === JSON.stringify(value)) return; // 未变
      dsPushUndo("事件字典 schema " + kind); // 任务 11b：schema 变更前压撤销栈
      rec.schema = value;
    } else {
      return;
    }
    dsRefreshAll();
    dsValidate(); // 编辑链统一校验
    designMsg("事件字典已更新：" + kind + "（" + field + "）");
    dsBottomRender();
  }

  function dsBottomEventBump(dsl, btn) { // 升版：版本＋1（破坏性变更 → 徽标转「需兼容性检查」）
    const kind = String(btn.dataset.dsKey || "");
    const rec = (dsl.design.events[kind] && typeof dsl.design.events[kind] === "object")
      ? dsl.design.events[kind] : null;
    if (!rec) return designMsg("事件 kind 不存在：" + kind);
    const from = Math.max(1, Math.floor(num(rec.version, 1)));
    const to = from + 1;
    if (!window.confirm("将 " + kind + " 升版 v" + from + " → v" + to + "？（升版视为破坏性变更，标记需兼容性检查）")) return;
    dsPushUndo("事件升版 " + kind + " v" + from + "→v" + to); // 任务 11b：升版前压撤销栈
    rec.version = to;
    dsRefreshAll();
    dsValidate(); // 编辑链统一校验
    designMsg("事件已升版：" + kind + " v" + from + " → v" + to + "（需兼容性检查）");
    dsBottomRender();
  }

  function dsBottomEventDel(dsl, btn) { // 删除登记（confirm；流 schema 引用不动，悬空由校验页签提示）
    const kind = String(btn.dataset.dsKey || "");
    if (!dsl.design.events[kind]) return designMsg("事件 kind 不存在：" + kind);
    if (!window.confirm("删除事件 kind " + kind + "？（design.events 登记一并移除，流 schema 不动）")) return;
    dsPushUndo("事件字典删除 " + kind); // 任务 11b：删除前压撤销栈
    delete dsl.design.events[kind];
    dsRefreshAll();
    dsValidate(); // 编辑链统一校验
    designMsg("事件 kind 已删除：" + kind);
    dsBottomRender();
  }

  /* ---------- 任务 11b·流契约页签：dsl.streams 每流折叠卡片（schema/key/order/buffer/semantics/capacity） ---------- */

  function dsBottomStreamRefs(dsl, name) { // 流引用方（produce/subscribe；复合子体递归含入）
    const refs = { producers: [], subscribers: [] };
    const walk = function (node) {
      if (!node || typeof node !== "object") return;
      (Array.isArray(node.produce) ? node.produce : []).forEach(function (item) {
        if (String(item) === name) refs.producers.push(String(node.id || ""));
      });
      (Array.isArray(node.subscribe) ? node.subscribe : []).forEach(function (item) {
        if (String(item) === name) refs.subscribers.push(String(node.id || ""));
      });
      (Array.isArray(node.children) ? node.children : []).forEach(walk);
    };
    (Array.isArray(dsl && dsl.bodies) ? dsl.bodies : []).forEach(walk);
    return refs;
  }

  function dsBottomContractsHtml() {
    const dsl = OPS.designDsl;
    let html = '<div class="ds-bottom-head"><b>流契约</b><span>dsl.streams · schema/key/order/buffer/semantics/capacity</span>' +
      '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="stream-add">新建流草稿</button></div>';
    const streams = (dsl && Array.isArray(dsl.streams)) ? dsl.streams : null;
    if (!streams) return html + '<div class="ds-bottom-note">先载入当前图再编辑流契约（dsl.streams 缺失）。</div>';
    if (!streams.length) html += '<div class="ds-bottom-note">暂无流契约（dsl.streams 为空）。</div>';
    streams.forEach(function (spec) {
      if (!spec || typeof spec !== "object" || !spec.name) return; // 坏行跳过（校验页签会报）
      const name = String(spec.name);
      const refs = dsBottomStreamRefs(dsl, name);
      const open = !!DS_BOTTOM.contractOpen[name];
      html += '<div class="ds-compile-sec' + (open ? " open" : "") + '" data-ds-ctr-sec="' + esc(name) + '">' +
        '<button type="button" class="ds-compile-head" data-ds-ctr-head="' + esc(name) + '">' + esc(name) +
        "<i>" + refs.producers.length + " 产 / " + refs.subscribers.length + " 订</i></button>" +
        '<div class="ds-compile-body">' + dsBottomContractCardHtml(spec, refs) + "</div></div>";
    });
    return html + '<div class="ds-bottom-note">DSL 无「过滤」「delta 基线」契约字段——如实标注不臆造：过滤由路由体（composite dispatch 的 kinds/subjects）在图内实现；delta 基线由 materializer 体在图内实现。</div>';
  }

  function dsBottomContractCardHtml(spec, refs) { // 单流契约卡片（DSL 实有六字段行内编辑＋引用方＋删除）
    const name = String(spec.name);
    const schema = Array.isArray(spec.schema) ? spec.schema : [];
    const order = String(spec.order || "FIFO") === "Causal" ? "Causal" : "FIFO";
    const buffer = String(spec.buffer || "Bounded") === "Latest" ? "Latest" : "Bounded";
    const semanticsRaw = String(spec.semantics || "Snapshot");
    const semantics = ["Snapshot", "Delta", "Command"].indexOf(semanticsRaw) >= 0 ? semanticsRaw : "Snapshot";
    let html = '<div class="ds-ctr-grid">' +
      '<label>schema（kind，逗号分隔）<input class="ds-dic-input ds-dic-wide" data-ds-ctr="schema" data-ds-key="' +
      esc(name) + '" value="' + esc(schema.join(", ")) + '" placeholder="如 order.filled"></label>' +
      '<label>key（分区键）<input class="ds-dic-input" data-ds-ctr="key" data-ds-key="' + esc(name) +
      '" value="' + esc(String(spec.key || "subject")) + '"></label>' +
      '<label>order（顺序）<select class="ds-ctr-select" data-ds-ctr="order" data-ds-key="' + esc(name) + '">' +
      dsBottomOptions(["FIFO", "Causal"], order) + "</select></label>" +
      '<label>buffer（背压缓冲）<select class="ds-ctr-select" data-ds-ctr="buffer" data-ds-key="' + esc(name) + '">' +
      dsBottomOptions(["Bounded", "Latest"], buffer) + "</select></label>" +
      '<label>semantics（载荷语义）<select class="ds-ctr-select" data-ds-ctr="semantics" data-ds-key="' + esc(name) + '">' +
      dsBottomOptions(["Snapshot", "Delta", "Command"], semantics) + "</select></label>" +
      '<label>capacity（背压容量，正整数）<input type="number" min="1" step="1" class="ds-dic-input" data-ds-ctr="capacity" data-ds-key="' +
      esc(name) + '" value="' + num(spec.capacity, 64) + '"></label></div>';
    html += '<div class="ds-ctr-refs">引用方：产出 ' + (refs.producers.length ? refs.producers.map(esc).join(", ") : "无") +
      " · 订阅 " + (refs.subscribers.length ? refs.subscribers.map(esc).join(", ") : "无") +
      ' <button type="button" class="ds-bottom-btn ds-dic-btn" data-ds-bottom-btn="stream-del" data-ds-key="' +
      esc(name) + '">删除流契约</button></div>';
    return html;
  }

  function dsBottomOptions(values, current) { // select 选项（当前值选中）
    return values.map(function (value) {
      return '<option value="' + esc(value) + '"' + (value === current ? " selected" : "") + ">" + esc(value) + "</option>";
    }).join("");
  }

  function dsBottomContractCommit(input, dsl) { // 契约字段提交（change）：逐字段校验写回
    const field = String(input.dataset.dsCtr || "");
    const name = String(input.dataset.dsKey || "");
    const spec = (Array.isArray(dsl.streams) ? dsl.streams : []).find(function (item) {
      return item && typeof item === "object" && String(item.name) === name;
    });
    if (!spec) return designMsg("流契约不存在：" + name);
    if (field === "schema") {
      const seen = {};
      const value = String(input.value || "").split(/[\s,，]+/).map(function (item) {
        return item.trim();
      }).filter(Boolean).filter(function (item) { // 保序去重
        if (seen[item]) return false;
        seen[item] = true;
        return true;
      });
      if (JSON.stringify(Array.isArray(spec.schema) ? spec.schema : []) === JSON.stringify(value)) return; // 未变
      dsPushUndo("流 schema " + name); // 任务 11b：schema 变更前压撤销栈
      spec.schema = value;
    } else if (field === "key") {
      const value = String(input.value || "").trim() || "subject"; // 空键回退缺省 subject
      if (String(spec.key || "subject") === value) return;
      dsPushUndo("流 key " + name); // 任务 11b：分区键变更前压撤销栈
      spec.key = value;
    } else if (field === "order") {
      const value = String(input.value) === "Causal" ? "Causal" : "FIFO";
      if (String(spec.order || "FIFO") === value) return;
      dsPushUndo("流 order " + name); // 任务 11b：顺序变更前压撤销栈
      spec.order = value;
    } else if (field === "buffer") {
      const value = String(input.value) === "Latest" ? "Latest" : "Bounded";
      if (String(spec.buffer || "Bounded") === value) return;
      dsPushUndo("流 buffer " + name); // 任务 11b：缓冲变更前压撤销栈
      spec.buffer = value;
    } else if (field === "semantics") {
      const raw = String(input.value);
      const value = ["Snapshot", "Delta", "Command"].indexOf(raw) >= 0 ? raw : "Snapshot";
      if (String(spec.semantics || "Snapshot") === value) return;
      dsPushUndo("流 semantics " + name); // 任务 11b：载荷语义变更前压撤销栈
      spec.semantics = value;
    } else if (field === "capacity") {
      const parsed = parseInt(String(input.value), 10);
      if (!isFinite(parsed) || parsed < 1) {
        return designMsg("capacity 必须为正整数（当前 " + String(input.value) + "，未写回）");
      }
      if (num(spec.capacity, 64) === parsed) return;
      dsPushUndo("流 capacity " + name); // 任务 11b：容量变更前压撤销栈
      spec.capacity = parsed;
    } else {
      return;
    }
    dsRefreshAll();
    dsValidate(); // 编辑链统一校验
    designMsg("流契约已更新：" + name + "（" + field + "，契约影响全部引用方）");
    dsBottomRender();
  }

  function dsBottomStreamAdd(dsl) { // 新建流草稿（查重；与拖线/右键草稿同字段缺省）
    const raw = window.prompt("流名称", "");
    if (raw === null || !raw.trim()) return;
    const name = raw.trim();
    if (dsStreamTaken(dsl, name)) return designMsg("流名已占用：" + name);
    if (!Array.isArray(dsl.streams)) dsl.streams = [];
    dsPushUndo("流契约新增 " + name); // 任务 11b：草稿创建前压撤销栈
    dsl.streams.push({
      name: name,
      schema: [],
      key: "subject",
      order: "FIFO",
      buffer: "Bounded",
      semantics: "Snapshot",
      capacity: 64,
    });
    DS_BOTTOM.contractOpen[name] = true; // 新建即展开
    dsRefreshAll();
    dsValidate(); // 编辑链统一校验
    designMsg("流草稿已建：" + name + "（subject/FIFO/Bounded/Snapshot/64）");
    dsBottomRender();
  }

  function dsBottomStreamDel(dsl, btn) { // 删流契约（confirm 提示引用方；悬空引用由校验页签提示）
    const name = String(btn.dataset.dsKey || "");
    const idx = (Array.isArray(dsl.streams) ? dsl.streams : []).findIndex(function (item) {
      return item && typeof item === "object" && String(item.name) === name;
    });
    if (idx < 0) return designMsg("流契约不存在：" + name);
    const refs = dsBottomStreamRefs(dsl, name);
    if (!window.confirm("删除流契约 " + name + "？（引用方：产出 " + refs.producers.length + " · 订阅 " +
      refs.subscribers.length + "，删除后引用悬空，校验页签会提示）")) return;
    dsPushUndo("流契约删除 " + name); // 任务 11b：删除前压撤销栈
    dsl.streams.splice(idx, 1);
    delete DS_BOTTOM.contractOpen[name];
    dsRefreshAll();
    dsValidate(); // 编辑链统一校验
    designMsg("流契约已删除：" + name);
    dsBottomRender();
  }

  /* ---------- 任务 11b·定时器堆页签：只读双段（DSL 注册对照＋运行堆摘要），零编辑控件 ---------- */

  function dsBottomTimersHtml() { // 「只读：不可编辑堆」——编辑走右侧检查器「定时注册」页签
    return '<div class="ds-bottom-head"><b>定时器堆</b><span>只读：不可编辑堆</span></div>' +
      '<div class="ds-bottom-note">双段只读：草稿定时注册＝timer_view 体输出（GET /api/designer/view/timer_view，设计器状态物化）；' +
      "运行堆摘要＝GET /api/telemetry 的 timers 段（now/entries/log）。编辑定时注册走右侧检查器「定时注册」页签。</div>" +
      '<div class="ds-ctr-block"><b>草稿定时注册</b><div data-ds-timer-dsl class="ds-bottom-note">读取中…</div></div>' +
      '<div class="ds-ctr-block"><b>运行堆摘要</b><div data-ds-timer-run class="ds-bottom-note">读取中…</div></div>';
  }

  async function dsBottomTimersRun() { // 激活即拉双段（独立过期令牌；无轮询）
    const box = document.getElementById("ds-bottom-body");
    if (!box || DS_BOTTOM.tab !== "timers") return;
    const token = DS_BOTTOM.timerSeq = DS_BOTTOM.timerSeq + 1; // 过期令牌
    const dslSlot = box.querySelector("[data-ds-timer-dsl]");
    if (dslSlot) {
      try {
        const res = await getJSON("/api/designer/view/timer_view"); // 任务 9（H25）：timer_view 体输出（草稿定时注册物化）
        if (token !== DS_BOTTOM.timerSeq || !dslSlot.isConnected) return; // 过期响应丢弃
        dslSlot.innerHTML = dsBottomTimerRegistryHtml(res && res.state ? res.state : {});
      } catch (err) {
        if (token !== DS_BOTTOM.timerSeq || !dslSlot.isConnected) return;
        dslSlot.innerHTML = '<span class="ds-bottom-err">草稿定时注册读取失败：' + esc(String(err.message || err)) + "</span>";
      }
    }
    const runSlot = box.querySelector("[data-ds-timer-run]");
    if (runSlot) {
      try {
        const tel = await getJSON("/api/telemetry");
        if (token !== DS_BOTTOM.timerSeq || !runSlot.isConnected) return; // 过期响应丢弃
        runSlot.innerHTML = dsBottomTimerRunHtml(tel);
      } catch (err) {
        if (token !== DS_BOTTOM.timerSeq || !runSlot.isConnected) return;
        runSlot.innerHTML = '<span class="ds-bottom-err">运行遥测读取失败：' + esc(String(err.message || err)) + "</span>";
      }
    }
  }

  function dsBottomTimerRegistryHtml(res) { // timer_view registrations 表（body/kind/interval/end_time/child）
    const rows = (res && Array.isArray(res.registrations)) ? res.registrations : [];
    if (!rows.length) return '<span class="ds-bottom-note">当前草稿无定时注册条目。</span>';
    let html = '<table class="ds-compile-table"><thead><tr><th>body</th><th>kind</th>' +
      "<th>interval</th><th>end_time</th><th>child</th></tr></thead><tbody>";
    rows.forEach(function (row) {
      html += "<tr><td>" + esc(dsBottomCellText(row && row.body)) + "</td><td>" +
        esc(dsBottomCellText(row && row.kind)) + "</td><td>" + esc(dsBottomCellText(row && row.interval)) +
        "</td><td>" + esc(dsBottomCellText(row && row.end_time)) + "</td><td>" +
        esc(dsBottomCellText(row && row.child)) + "</td></tr>";
    });
    return html + "</tbody></table>";
  }

  function dsBottomTimerRunHtml(tel) { // 运行堆：timers.now/entries/log 只读摘要
    const timers = (tel && tel.timers && typeof tel.timers === "object") ? tel.timers : {};
    const entries = Array.isArray(timers.entries) ? timers.entries : [];
    const logs = Array.isArray(timers.log) ? timers.log : [];
    let html = '<div class="ds-bottom-note">now ' + num(timers.now, num(tel && tel.now, 0)).toFixed(3) +
      " · 有效注册 " + entries.length + " 条 · 日志 " + logs.length + " 行</div>";
    if (entries.length) {
      html += '<table class="ds-compile-table"><thead><tr><th>body</th><th>kind</th><th>next</th>' +
        "<th>interval</th><th>end_time</th><th>seq</th></tr></thead><tbody>";
      entries.forEach(function (entry) {
        html += "<tr><td>" + esc(String(entry && entry.body || "—")) + "</td><td>" +
          esc(String(entry && entry.kind || "—")) + "</td><td>" + num(entry && entry.next, 0).toFixed(3) +
          "</td><td>" + esc(dsBottomCellText(entry && entry.interval)) + "</td><td>" +
          esc(dsBottomCellText(entry && entry.end_time)) + "</td><td>" +
          esc(String(entry && entry.seq !== undefined ? entry.seq : "—")) + "</td></tr>";
      });
      html += "</tbody></table>";
    } else {
      html += '<div class="ds-bottom-note">运行堆当前无有效注册（未挂载设计或无定时器）。</div>';
    }
    if (logs.length) { // 日志尾行（新→旧，≤8 行）
      html += '<div class="ds-bottom-note">最近日志（新→旧，≤8 行）：</div>';
      logs.slice(-8).reverse().forEach(function (item) {
        html += '<div class="ds-ctr-logline"><i>' + num(item && item.ts, 0).toFixed(3) + "</i> " +
          esc(String(item && item.action || "")) + " · " + esc(String(item && item.body_id || "")) +
          " :: " + esc(String(item && item.kind || "")) + " → next " + num(item && item.next_ts, 0).toFixed(3) + "</div>";
      });
    }
    return html;
  }

  /* ---------- 任务 11b·快照差异页签＋任务 17（P2-18 快照树）：草稿↔运行按父子路径子树 diff＋运行快照树（GET /api/snapshot/tree）＋六槽 snapshot_slots 两次编译比对 ---------- */

  function dsBottomSnapshotsHtml() { // 同步骨架（激活即跑 dsBottomSnapshotsRun 填充）
    return dsBottomSnapHeadHtml() + '<div class="ds-bottom-note">对比中：草稿（#design-json）↔ 运行系统（GET /api/design）。</div>';
  }

  function dsBottomSnapHeadHtml() { // 头行（「刷新对比」；v3-7 任务 6 H15：审计跳转目标快照 id 注记行）
    return '<div class="ds-bottom-head"><b>快照差异</b><span>草稿 ↔ 运行系统</span>' +
      '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="snap-run">刷新对比</button></div>' +
      (DS_BOTTOM.snapTarget
        ? '<div class="ds-bottom-note">审计跳转目标快照：' + esc(DS_BOTTOM.snapTarget) + '</div>'
        : "");
  }

  async function dsBottomSnapshotsRun() { // 草稿＝文本框；运行＝GET /api/design；六槽＝两次编译
    const box = document.getElementById("ds-bottom-body");
    if (!box || DS_BOTTOM.tab !== "snapshots") return;
    const token = DS_BOTTOM.snapSeq = DS_BOTTOM.snapSeq + 1; // 过期令牌
    box.innerHTML = dsBottomSnapshotsHtml();
    const draft = designDsl(); // 草稿＝#design-json 当前文本（解析失败已提示）
    let runErr = "";
    let run = null;
    try {
      const data = await getJSON("/api/design");
      run = (data && data.dsl && typeof data.dsl === "object") ? data.dsl : null;
      if (!run) runErr = "响应缺少 dsl 字段";
    } catch (err) {
      runErr = String(err.message || err);
    }
    if (token !== DS_BOTTOM.snapSeq || !box.isConnected) return; // 过期响应丢弃
    if (!draft) {
      box.innerHTML = dsBottomSnapHeadHtml() +
        '<div class="ds-bottom-err">草稿不可用：DSL 文本解析失败（先修正文本再「刷新对比」）。</div>';
      return;
    }
    if (runErr) {
      box.innerHTML = dsBottomSnapHeadHtml() +
        '<div class="ds-bottom-err">运行 DSL 载入失败：' + esc(runErr) + "（体级/六槽对比均不可用；「刷新对比」重试）</div>";
      return;
    }
    const diff = dsBottomBodyDiff(draft, run); // 体级差异（纯前端比对，先渲染不等编译）
    // 任务 17（P2-18）：体级差异按父子路径子树对比＋运行快照树区块（GET /api/snapshot/tree）
    // 任务 9（H25）：草稿快照差异区块（snapshot_diff_view 体输出——草稿逐版差异，非草稿↔运行对比）
    box.innerHTML = dsBottomSnapHeadHtml() + dsBottomSnapBodyHtml(diff) +
      '<div class="ds-ctr-block"><b>草稿快照差异（snapshot_diff_view）</b>' +
      '<div data-ds-snap-diff><div class="ds-bottom-note">读取中…（GET /api/designer/view/snapshot_diff_view，草稿逐版差异物化）</div></div></div>' +
      '<div class="ds-ctr-block"><b>运行快照树（GET /api/snapshot/tree）</b>' +
      '<div data-ds-snap-tree><div class="ds-bottom-note">快照树载入中…（GET /api/snapshot/tree 只读；父子路径＋分片 sha256 均取后端值，前端零自算）</div></div></div>' +
      '<div class="ds-ctr-block"><b>六槽快照对比（snapshot_slots·两次编译）</b>' +
      '<div data-ds-snap-slots><div class="ds-bottom-note">编译比对中…（草稿与运行各 POST /api/designer/compile 一次，只读不挂载）</div></div></div>';
    const diffEl = box.querySelector("[data-ds-snap-diff]");
    dsBottomSnapDiffLoad(diffEl, token); // 草稿逐版差异（独立拉取；过期令牌同 snapSeq）
    const treeEl = box.querySelector("[data-ds-snap-tree]");
    dsBottomSnapTreeLoad(treeEl, token); // 运行快照树（独立拉取；过期令牌同 snapSeq）
    const slotEl = box.querySelector("[data-ds-snap-slots]");
    const pair = await Promise.all([dsBottomSnapCompile(draft), dsBottomSnapCompile(run)]);
    if (token !== DS_BOTTOM.snapSeq || !slotEl || !slotEl.isConnected) return; // 过期响应丢弃
    slotEl.innerHTML = dsBottomSnapSlotsHtml(pair[0], pair[1]);
  }

  async function dsBottomSnapDiffLoad(el, token) { // 任务 9（H25）：草稿逐版差异（snapshot_diff_view 体输出）
    if (!el) return;
    try {
      const res = await getJSON("/api/designer/view/snapshot_diff_view");
      if (token !== DS_BOTTOM.snapSeq || !el.isConnected) return; // 过期响应丢弃
      el.innerHTML = dsBottomSnapDiffSectionHtml(res && res.state ? res.state : {});
    } catch (err) {
      if (token !== DS_BOTTOM.snapSeq || !el.isConnected) return;
      el.innerHTML = '<span class="ds-bottom-err">草稿逐版差异读取失败：' + esc(String(err.message || err)) + "</span>";
    }
  }

  function dsBottomSnapDiffSectionHtml(state) { // 草稿逐版差异摘要（体输出：updates/last_diff）
    const diff = (state && state.last_diff) ? state.last_diff : null;
    if (!diff) return '<div class="ds-bottom-note">尚无草稿版本差异（首次提交后逐版记录）。</div>';
    const rows = function (title, list) {
      return (list && list.length)
        ? '<div class="ds-bottom-note">' + title + " " + list.length + "：" + esc(list.join(", ")) + "</div>"
        : "";
    };
    let html = '<div class="ds-bottom-note">逐版物化 ' + num(state.updates, 0) + " 次 · 最近差异 " +
      "新增 " + (diff.added || []).length + " · 删除 " + (diff.removed || []).length +
      " · 变更 " + (diff.changed || []).length + " · 未变 " + num(diff.same, 0) + "</div>";
    html += rows("新增", diff.added) + rows("删除", diff.removed) + rows("变更", diff.changed);
    return html;
  }

  async function dsBottomSnapCompile(dsl) { // 六槽对比的一次编译（失败不抛错：红字注记，不阻断体级对比）
    try {
      return { ok: true, res: await postJSON("/api/designer/compile", { dsl: dsl }) };
    } catch (err) {
      return { ok: false, err: String(err.message || err) };
    }
  }

  async function dsBottomSnapTreeLoad(el, token) { // 任务 17：运行快照树拉取（GET /api/snapshot/tree；失败红字不阻断体级/六槽对比）
    if (!el) return;
    try {
      const data = await getJSON("/api/snapshot/tree");
      if (token !== DS_BOTTOM.snapSeq || !el.isConnected) return; // 过期响应丢弃
      el.innerHTML = dsBottomSnapTreeHtml(data);
    } catch (err) {
      if (token !== DS_BOTTOM.snapSeq || !el.isConnected) return; // 过期响应丢弃
      el.innerHTML = '<div class="ds-bottom-err">快照树载入失败：' +
        esc(String(err.message || err)) + "（「刷新对比」重试）</div>";
    }
  }

  function dsBottomSnapTreeHtml(data) { // roots→节点行（父子路径＋分片 sha256 前 8 位——均取后端值）
    if (!data || !Array.isArray(data.roots)) {
      return '<div class="ds-bottom-err">快照树响应缺 roots 字段。</div>';
    }
    if (!data.total) return '<div class="ds-bottom-note">运行系统暂无快照树节点。</div>';
    return '<div class="ds-bottom-note">共 ' + num(data.total) +
      ' 节点（含内置体——快照全景）；行带父子路径 data-ds-path；分片 sha256 显前 8 位（后端值，前端零自算）。</div>' +
      data.roots.map(dsBottomSnapTreeNodeHtml).join("");
  }

  function dsBottomSnapTreeNodeHtml(node) { // 单节点行＋子节点递归（子行嵌套父行 .ds-tree-kids 容器——DOM 结构可断言非扁平）
    const sha = node && node.part_sha256 ? String(node.part_sha256) : "";
    let html = '<div class="ds-tree-row" data-ds-path="' + esc(node.path) + '"><b>' +
      esc(node.id) + '</b><span class="ds-tree-path">' + esc(node.path) + '</span>' +
      (sha ? '<i class="ds-tree-sha">' + esc(sha.slice(0, 8)) + '</i>'
           : '<i class="ds-tree-sha ds-tree-noshard">无分片</i>') +
      '<span class="ds-tree-bytes">' + num(node.bytes) + ' B</span>';
    const kids = Array.isArray(node.children) ? node.children : [];
    if (kids.length) {
      html += '<div class="ds-tree-kids">' + kids.map(dsBottomSnapTreeNodeHtml).join("") + "</div>";
    }
    return html + "</div>";
  }

  function dsBottomSnapBodyHtml(diff) { // 体级差异三段（新增/移除/变更）；全空＝草稿与运行系统一致
    if (!diff.added.length && !diff.removed.length && !diff.changed.length) {
      return '<div class="ds-bottom-note">草稿与运行系统一致（体级对比无差异）。</div>';
    }
    let html = "";
    if (diff.added.length) {
      html += '<div class="ds-diff-sec"><b>新增（仅草稿）</b>' +
        dsBottomDiffSectionHtml(diff.added.map(function (path) {
          return { path: path };
        }), "ds-diff-add", "＋", null) + "</div>";
    }
    if (diff.removed.length) {
      html += '<div class="ds-diff-sec"><b>移除（仅运行）</b>' +
        dsBottomDiffSectionHtml(diff.removed.map(function (path) {
          return { path: path };
        }), "ds-diff-del", "−", null) + "</div>";
    }
    if (diff.changed.length) {
      html += '<div class="ds-diff-sec"><b>变更</b>' +
        dsBottomDiffSectionHtml(diff.changed, "ds-diff-chg", "", function (item) {
          return item.fields;
        }) + "</div>";
    }
    return html;
  }

  function dsBottomDiffSectionHtml(entries, cls, marker, fieldsOf) { // 任务 17：差异行按父子路径子树分组——行带 data-ds-path；子行嵌套父行 .ds-diff-kids 容器内（DOM 可断言非扁平）
    const byPath = {};
    entries.forEach(function (entry) { byPath[entry.path] = entry; });
    const kidsOf = {};
    const roots = [];
    entries.forEach(function (entry) {
      const slash = String(entry.path).lastIndexOf("/");
      const parent = slash < 0 ? "" : String(entry.path).slice(0, slash);
      if (parent && byPath[parent]) (kidsOf[parent] = kidsOf[parent] || []).push(entry);
      else roots.push(entry);
    });
    const render = function (entry) {
      let html = '<div class="ds-diff-row ' + cls + '" data-ds-path="' + esc(entry.path) + '">' +
        (marker ? marker + " " : "") +
        (fieldsOf ? "<b>" + esc(entry.path) + "</b>" : esc(entry.path));
      if (fieldsOf) {
        fieldsOf(entry).forEach(function (line) {
          html += '<i class="ds-diff-field">' + esc(line) + "</i>";
        });
      }
      const kids = kidsOf[entry.path] || [];
      if (kids.length) {
        html += '<div class="ds-diff-kids">' + kids.map(render).join("") + "</div>";
      }
      return html + "</div>";
    };
    return roots.map(render).join("");
  }

  function dsBottomSnapSlotsHtml(draftRes, runRes) { // 六槽对比：共有体逐 slot 摘要比对
    if (!draftRes.ok || !runRes.ok) {
      return '<div class="ds-bottom-err">六槽对比不可用：' + esc(!draftRes.ok ? draftRes.err : runRes.err) +
        "（编译失败红字注记；体级对比不受影响）</div>";
    }
    const rows = dsBottomSlotDiff(draftRes.res, runRes.res);
    if (!rows.length) return '<div class="ds-bottom-note">六槽快照一致（共有体 slot 摘要无差异）。</div>';
    return rows.map(function (row) {
      return '<div class="ds-diff-row ds-diff-chg">' + esc(row.id) + "：<b>" +
        row.keys.map(esc).join("、") + "</b> 槽摘要变更</div>";
    }).join("");
  }

  function dsBottomBodyPathMap(dsl) { // 任务 17：体路径表（顶层＋复合子体递归）——父子路径 → 节点（"/" 连接；顶层即 id）
    const map = {};
    const walk = function (node, parentPath) {
      if (!node || typeof node !== "object") return;
      const id = String(node.id || "");
      const path = id ? (parentPath ? parentPath + "/" + id : id) : "";
      if (path && !map[path]) map[path] = node;
      (Array.isArray(node.children) ? node.children : []).forEach(function (child) {
        walk(child, path);
      });
    };
    (Array.isArray(dsl && dsl.bodies) ? dsl.bodies : []).forEach(function (body) {
      walk(body, "");
    });
    return map;
  }

  function dsBottomBodyDiff(draft, run) { // 任务 17：子树差异（按父子路径键）——新增（仅草稿）/移除（仅运行）/变更
    const a = dsBottomBodyPathMap(draft);
    const b = dsBottomBodyPathMap(run);
    const diff = { added: [], removed: [], changed: [] };
    Object.keys(a).sort().forEach(function (path) {
      if (!b[path]) { diff.added.push(path); return; }
      const fields = dsBottomBodyFieldDiff(a[path], b[path]);
      if (fields.length) diff.changed.push({ path: path, fields: fields });
    });
    Object.keys(b).sort().forEach(function (path) {
      if (!a[path]) diff.removed.push(path);
    });
    return diff;
  }

  function dsBottomBodyFieldDiff(draftNode, runNode) { // 变更体逐字段行（type/订阅/产出/params/timers/children）
    const fields = [];
    if (String(draftNode.type || "") !== String(runNode.type || "")) {
      fields.push("type：" + String(runNode.type || "—") + " → " + String(draftNode.type || "—"));
    }
    ["subscribe", "produce"].forEach(function (key) { // 订阅/产出增减行
      const la = dsBottomNameList(draftNode[key]);
      const lb = dsBottomNameList(runNode[key]);
      const added = la.filter(function (x) { return lb.indexOf(x) < 0; });
      const removed = lb.filter(function (x) { return la.indexOf(x) < 0; });
      const parts = [];
      if (added.length) parts.push("＋" + added.join(","));
      if (removed.length) parts.push("−" + removed.join(","));
      if (parts.length) fields.push(key + "：" + parts.join(" / "));
    });
    if (dsBottomJson(draftNode.params) !== dsBottomJson(runNode.params)) {
      fields.push("params：" + dsBottomParamKeys(draftNode.params, runNode.params));
    }
    if (dsBottomJson(draftNode.timers) !== dsBottomJson(runNode.timers)) {
      fields.push("timers：注册内容变更（条数 " + dsBottomCount(runNode.timers) + " → " + dsBottomCount(draftNode.timers) + "）");
    }
    if (dsBottomJson(draftNode.children) !== dsBottomJson(runNode.children)) {
      fields.push("children：子体变更（" + dsBottomCount(runNode.children) + " → " + dsBottomCount(draftNode.children) + "）");
    }
    return fields;
  }

  function dsBottomSlotMap(res) { // snapshot_slots → {体 id: slots 表}
    const map = {};
    ((res && Array.isArray(res.snapshot_slots)) ? res.snapshot_slots : []).forEach(function (row) {
      if (row && typeof row === "object" && row.id) {
        map[String(row.id)] = (row.slots && typeof row.slots === "object") ? row.slots : {};
      }
    });
    return map;
  }

  function dsBottomSlotDiff(draftRes, runRes) { // 共有体逐槽摘要比对（仅单侧的体由体级差异承接）
    const a = dsBottomSlotMap(draftRes);
    const b = dsBottomSlotMap(runRes);
    const rows = [];
    Object.keys(a).sort().forEach(function (id) {
      if (!b[id]) return;
      const sa = a[id];
      const sb = b[id];
      const keys = {};
      Object.keys(sa).forEach(function (key) { keys[key] = true; });
      Object.keys(sb).forEach(function (key) { keys[key] = true; });
      const changed = Object.keys(keys).sort().filter(function (key) {
        return dsBottomJson(sa[key]) !== dsBottomJson(sb[key]);
      });
      if (changed.length) rows.push({ id: id, keys: changed });
    });
    return rows;
  }

  function dsBottomJson(value) { // 规范化比对串（undefined→null；键序差异如实呈现）
    return JSON.stringify(value === undefined ? null : value);
  }

  function dsBottomNameList(value) { // 引用数组 → 字符串表
    return (Array.isArray(value) ? value : []).map(String);
  }

  function dsBottomCount(value) { // 数组条数（非数组 0）
    return Array.isArray(value) ? value.length : 0;
  }

  function dsBottomParamKeys(a, b) { // params 变更键清单（全同值＝键序不同）
    const oa = (a && typeof a === "object" && !Array.isArray(a)) ? a : {};
    const ob = (b && typeof b === "object" && !Array.isArray(b)) ? b : {};
    const keys = {};
    Object.keys(oa).forEach(function (key) { keys[key] = true; });
    Object.keys(ob).forEach(function (key) { keys[key] = true; });
    const changed = Object.keys(keys).filter(function (key) {
      return dsBottomJson(oa[key]) !== dsBottomJson(ob[key]);
    });
    return changed.length ? changed.join("、") + " 值变更" : "键序不同";
  }

  /* ---------- 任务 11b·重构日志页签：GET /api/designer/refactor（ts 降序）只读列表 ---------- */

  function dsBottomRefactorHtml() { // 同步骨架（激活即跑 dsBottomRefactorRun 拉双段）
    return dsBottomRefactorHeadHtml() +
      '<div class="ds-ctr-block"><b>草稿待入账（refactor_log_view）</b><div data-ds-rf-pending class="ds-bottom-note">读取中…（GET /api/designer/view/refactor_log_view）</div></div>' +
      '<div data-ds-rf-list class="ds-bottom-note">读取中…（GET /api/designer/refactor）</div>';
  }

  function dsBottomRefactorHeadHtml() { // 头行（刷新按钮）
    return '<div class="ds-bottom-head"><b>重构日志</b><span>GET /api/designer/refactor · 按 ts 降序</span>' +
      '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="refactor-run">刷新</button></div>';
  }

  async function dsBottomRefactorRun() { // 重构日志拉取（独立过期令牌；最新在前；任务 9 增草稿待入账段）
    const box = document.getElementById("ds-bottom-body");
    if (!box || DS_BOTTOM.tab !== "refactor") return;
    const token = DS_BOTTOM.refactorSeq = DS_BOTTOM.refactorSeq + 1; // 过期令牌
    box.innerHTML = dsBottomRefactorHtml();
    const pendEl = box.querySelector("[data-ds-rf-pending]");
    if (pendEl) { // 任务 9（H25）：草稿待入账（refactor_log_view 体输出）
      try {
        const res = await getJSON("/api/designer/view/refactor_log_view");
        if (token !== DS_BOTTOM.refactorSeq || !pendEl.isConnected) return; // 过期响应丢弃
        pendEl.innerHTML = dsBottomRefactorPendingHtml(res && res.state ? res.state : {});
      } catch (err) {
        if (token !== DS_BOTTOM.refactorSeq || !pendEl.isConnected) return;
        pendEl.innerHTML = '<span class="ds-bottom-err">草稿待入账读取失败：' + esc(String(err.message || err)) + "</span>";
      }
    }
    const listEl = box.querySelector("[data-ds-rf-list]");
    if (!listEl) return;
    try {
      const records = await getJSON("/api/designer/refactor");
      if (token !== DS_BOTTOM.refactorSeq || !listEl.isConnected) return; // 过期响应丢弃
      listEl.innerHTML = dsBottomRefactorListHtml(Array.isArray(records) ? records : []);
    } catch (err) {
      if (token !== DS_BOTTOM.refactorSeq || !listEl.isConnected) return;
      listEl.innerHTML = '<div class="ds-bottom-err">重构日志读取失败：' + esc(String(err.message || err)) + "（刷新重试）</div>";
    }
  }

  function dsBottomRefactorPendingHtml(state) { // 任务 9（H25）：草稿待入账（refactor_log_view 体输出）
    const pending = (state && Array.isArray(state.pending)) ? state.pending : [];
    if (!pending.length) {
      return '<div class="ds-bottom-note">草稿无待入账重构（发布时经 /api/designer/publish 入账）。</div>';
    }
    let html = '<div class="ds-bottom-note">待入账 ' + pending.length + " 条（发布入账后清账）：</div>";
    pending.forEach(function (item) {
      html += '<div class="ds-rf-note">' + esc(String(item && item.kind || "refactor")) +
        (item && item.note ? " · " + esc(String(item.note)) : "") + "</div>";
    });
    return html;
  }

  function dsBottomRefactorListHtml(records) { // 记录卡片：kind/时间/说明/语义差异/摘要/回放兼容标记
    if (!records.length) {
      return '<div class="ds-bottom-note">暂无重构记录（提升/降合/DSL 级重构入账后显示）。</div>';
    }
    let html = '<div class="ds-bottom-note">共 ' + records.length + " 条（按 ts 降序）。</div>";
    records.forEach(function (rec) {
      const kind = String(rec && rec.kind || "refactor");
      const note = String(rec && rec.note || "");
      const semantic = (Array.isArray(rec && rec.semantic_diff) ? rec.semantic_diff : []).map(String);
      const equiv = (rec && rec.equivalence !== undefined && rec.equivalence !== null && rec.equivalence !== "")
        ? String(rec.equivalence) : ""; // 回放兼容标记（字段存在才渲染）
      const summary = (rec && rec.summary && typeof rec.summary === "object") ? rec.summary : null;
      html += '<div class="ds-rf-row"><div class="ds-rf-head"><i class="ds-rf-kind">' + esc(kind) + "</i>" +
        '<span class="ds-rf-ts">' + esc(dsBottomTsText(rec && rec.ts)) + "</span>" +
        (equiv ? '<i class="ds-rf-equiv">回放兼容：' + esc(equiv) + "</i>" : "") + "</div>";
      if (note) html += '<div class="ds-rf-note">' + esc(note) + "</div>";
      if (semantic.length) html += '<div class="ds-rf-diff">语义差异：' + semantic.map(esc).join("；") + "</div>";
      html += '<div class="ds-rf-digest">摘要 ' + esc(dsBottomDigest(rec && rec.from_digest)) + " → " +
        esc(dsBottomDigest(rec && rec.to_digest)) + "</div>";
      if (summary) { // 体/流增减计数（bodies/streams 各 added/removed 名单）
        const bodies = (summary.bodies && typeof summary.bodies === "object") ? summary.bodies : {};
        const streams = (summary.streams && typeof summary.streams === "object") ? summary.streams : {};
        html += '<div class="ds-rf-note">体 +' + dsBottomCount(bodies.added) + " −" + dsBottomCount(bodies.removed) +
          " · 流 +" + dsBottomCount(streams.added) + " −" + dsBottomCount(streams.removed) + "</div>";
      }
      html += "</div>";
    });
    return html;
  }

  function dsBottomDigest(value) { // 摘要前 8 位（缺省 —）
    const text = String(value || "");
    return text ? text.slice(0, 8) + "…" : "—";
  }

  function dsBottomTsText(ts) { // epoch 秒 → UTC ISO（可读定位）
    const date = new Date(num(ts, 0) * 1000);
    return isNaN(date.getTime()) ? String(ts) : date.toISOString().replace("T", " ").slice(0, 19) + "Z";
  }

  /* ---------- 任务 11b·观测页签：DS.observe 开＝单次三接口只读汇总；关＝占位 ----------
     任务 10（P10/H26/A-18）：第三接口 GET /api/status——渲染快照（RenderSnapshot
     字面 kind 的外露面，status.render 八键摘要，doc A:187/:288 观测语义）并入
     观测汇总；无新通道（spec §4-2 终局裁定）。 */

  function dsBottomObserveHtml() { // 关＝占位（含当前开关态）；开＝骨架（run 填充）
    let html = '<div class="ds-bottom-head"><b>观测</b><span>运行指标只读汇总</span></div>';
    if (!DS.observe) {
      return html + '<div class="ds-bottom-note">按 R 开启观测后显示（当前：观测叠加关）。开启后画布叠加 1.5s 轮询徽章/流速；本页签为三接口单次拉取只读汇总。</div>';
    }
    return html + '<div class="ds-bottom-note">拉取中…（GET /api/lag ＋ /api/graph ＋ /api/status）</div>';
  }

  function dsBottomObserveHeadHtml() { // 头行（无按钮——重进页签或按 R 关再开重新拉取）
    return '<div class="ds-bottom-head"><b>观测</b><span>运行指标只读汇总</span></div>';
  }

  async function dsBottomObserveRun() { // 单次三接口并发拉取（独立过期令牌；不轮询）
    const box = document.getElementById("ds-bottom-body");
    if (!box || DS_BOTTOM.tab !== "observe" || !DS.observe) return;
    const token = DS_BOTTOM.observeSeq = DS_BOTTOM.observeSeq + 1; // 过期令牌
    box.innerHTML = dsBottomObserveHtml();
    try {
      // 任务 8（P8-H24）：数据源改体的视图事件输出通道（/api/lag＋/api/graph），
      // 不再拉取/拼装 /api/telemetry。
      // 任务 10（P10/H26/A-18）：第三接口 /api/status——渲染快照（RenderSnapshot）
      // 外露面并入观测汇总（status.render 八键；无新通道）。
      const fetched = await Promise.all([getJSON("/api/lag"), getJSON("/api/graph"), getJSON("/api/status")]);
      if (token !== DS_BOTTOM.observeSeq || !box.isConnected) return; // 过期响应丢弃
      box.innerHTML = dsBottomObserveSummaryHtml(fetched[0], fetched[1], fetched[2]);
    } catch (err) {
      if (token !== DS_BOTTOM.observeSeq || !box.isConnected) return;
      box.innerHTML = dsBottomObserveHeadHtml() +
        '<div class="ds-bottom-err">观测指标读取失败：' + esc(String(err.message || err)) + "</div>" +
        '<div class="ds-bottom-note">按 R 关再开可重试；画布叠加轮询独立继续，下轮自动重试。</div>';
    }
  }

  // 任务 8（P8-H24）：三视图体检测——bodies[].produce 含 view.render 即该体视图事件
  // 输出开（M8=modules.view 逐体生效：模块关→编译期 produce 移除 view.render→逐体显示关）；
  // 返回 [{id, label, on, outputs}]（outputs=trace 调用记录发段计数和＝视图事件产出数）。
  function dsObserveViewBodies(graph) {
    const rows = [];
    ((graph && Array.isArray(graph.bodies)) ? graph.bodies : []).forEach(function (body) {
      if (!body || String(body.id || "").indexOf("view.") !== 0) return; // 视图体 id 前缀
      const produce = Array.isArray(body.produce) ? body.produce : [];
      const on = produce.indexOf("view.render") >= 0; // M8 开关逐体检测（编译期归一）
      let outputs = 0;
      (Array.isArray(body.calls) ? body.calls : []).forEach(function (row) {
        outputs += Number(row && row.outputs) || 0; // 发段计数（trace record_call）
      });
      rows.push({ id: String(body.id), label: String(body.label || body.id), on: on, outputs: outputs });
    });
    return rows;
  }

  function dsBottomObserveSummaryHtml(lag, graph, status) { // 三源真实字段只读汇总（不轮询）
    const bodies = (graph && Array.isArray(graph.bodies)) ? graph.bodies.length : 0;
    const streams = (graph && Array.isArray(graph.streams)) ? graph.streams.length : 0;
    const windows = (lag && Array.isArray(lag.windows)) ? lag.windows.length : 0;
    const tl = (lag && lag.timer_trigger_lag && typeof lag.timer_trigger_lag === "object") ? lag.timer_trigger_lag : {};
    const viewBodies = dsObserveViewBodies(graph); // 三视图体（M8 逐体）
    let viewOutputs = 0;
    viewBodies.forEach(function (row) { if (row.on) viewOutputs += row.outputs; });
    const renderRow = {};
    ((graph && Array.isArray(graph.streams)) ? graph.streams : []).some(function (row) {
      if (row && row.name === "view.render") { renderRow.pushed = Number(row.pushed) || 0; renderRow.depth = Number(row.depth) || 0; return true; }
      return false;
    });
    // 任务 10（P10/H26/A-18）：渲染快照（RenderSnapshot 外露面——status.render
    // 八键全字段：v/rev/体/流/选区/问题/编译/计划流；doc A:288 观测语义）。
    const rs = (status && status.render && typeof status.render === "object") ? status.render : {};
    let html = '<div class="ds-obs-grid">' +
      '<div class="ds-obs-cell"><b>视图事件</b><span>视图体 ' + viewBodies.length + " · 开 " +
      viewBodies.filter(function (row) { return row.on; }).length + " · 事件产出 " + viewOutputs +
      (renderRow.pushed !== undefined ? " · view.render 推送 " + renderRow.pushed + " · 在队 " + renderRow.depth : "") +
      "</span></div>" +
      '<div class="ds-obs-cell"><b>图</b><span>体 ' + bodies + " · 流 " + streams + " · 图版本 " +
      esc(String(graph && graph.graph_version !== undefined ? graph.graph_version : "—")) + "</span></div>" +
      '<div class="ds-obs-cell"><b>滞后</b><span>窗口 ' + windows + " · 定时触发样本 " + num(tl.count, 0) +
      (num(tl.count, 0) > 0
        ? " · 最大 " + num(tl.max, 0).toFixed(3) + " · 均值 " + num(tl.mean, 0).toFixed(3) +
          " · 最近 " + num(tl.last, 0).toFixed(3)
        : " · 暂无样本") + "</span></div>" +
      '<div class="ds-obs-cell"><b>渲染快照</b><span>RenderSnapshot v' + num(rs.version, 0) +
      " · rev " + num(rs.rev, 0) + " · 体 " + num(rs.bodies, 0) + " · 流 " + num(rs.streams, 0) +
      " · 选区 " + num(rs.selection, 0) + " · 问题 " + num(rs.issues, 0) +
      (rs.compiled ? " · 已编译" : " · 未编译") + " · 计划流 " + num(rs.planned_streams, 0) +
      "</span></div>" +
      "</div>";
    if (viewBodies.length) { // 三视图体明细（M8 开关逐体；体的视图事件输出计数）
      html += '<div class="ds-bottom-note">视图体明细（体 → view.render 事件输出，M8 逐体）：</div>';
      viewBodies.forEach(function (row) {
        html += '<div class="ds-ctr-logline"><i>' + esc(row.id) + "</i> " + esc(row.label) + " · " +
          (row.on ? "输出开 · 事件产出 " + row.outputs : "输出关（M8）") + "</div>";
      });
    } else {
      html += '<div class="ds-bottom-note">无视图体（BUSINESS_DSL 未挂 view.* 体）。</div>';
    }
    return html + '<div class="ds-bottom-note">画布徽章/连线流速由观测叠加轮询刷新（R 开关，1.5s）；本页单次拉取，重进页签或按 R 关再开重新汇总。</div>';
  }

  function dsBottomObserveRefresh() { // R 键/命令面板开关后联动：观测页展开时重渲染（开→拉取，关→占位）
    if (DS_BOTTOM.tab !== "observe") return;
    dsBottomRender();
    if (DS.observe) dsBottomObserveRun();
  }

  /* ---------- 任务 11（P1-11 H19:308）·五新页签：测试/定义diff/生成产物/审计/协作 ----------
     数据面（全部真实取数零摆设）：测试＝/api/test/panel 八层表＋所选定义 testResults
     （GET /api/definitions/{id}）；定义diff＝GET /api/definitions/{id}/diff（字段级
     added/removed/changed＋风险标记）；生成产物＝record.artifacts.targets（哈希/字节数）；
     审计＝GET /api/audit（count＋records 时间线）；协作＝record.review/reviews（四决策
     批注/指派留痕）。页签激活即拉（token 防过期），下拉切换重拉（change 委托），刷新
     按钮走 data-ds-bottom-btn 既有委托。 */

  function dsBottomDefselHtml(key, records) { // 定义下拉（五页签共用；空库占位与测试面板同文案）
    const rows = Array.isArray(records) ? records : [];
    let html = '<select class="ds-bottom-defsel" data-ds-bottom-defsel="' + esc(key) + '" aria-label="选择定义">';
    rows.forEach(function (row) {
      const id = String((row && row.id) || "");
      html += '<option value="' + esc(id) + '">' + esc(id + " · " + String((row && row.status) || "") +
        " · rev " + num(row && row.rev, 0)) + "</option>";
    });
    if (!rows.length) html += '<option value="">（定义库为空：先在库面板新建定义）</option>';
    return html + "</select>";
  }

  function dsBottomDiffValueText(value) { // diff 值紧凑呈现（对象→JSON 截断 96 字符；深对象不整屏）
    let text;
    if (value === null || value === undefined) text = "null";
    else if (typeof value === "string") text = value;
    else { try { text = JSON.stringify(value); } catch (err) { text = String(value); } }
    if (text.length > 96) text = text.slice(0, 96) + "…";
    return text;
  }

  function dsBottomAuditTime(ts) { // 审计/留痕时间戳呈现（秒→UTC 秒精度；异常原样）
    const value = num(ts, 0);
    if (!value) return "—";
    const date = new Date(value * 1000);
    return isNaN(date.getTime()) ? String(ts) : date.toISOString().replace("T", " ").slice(0, 19) + "Z";
  }

  /* ----- 测试页签：八层表＋所选定义测试态（H19:308「测试」；面板深操作走阶段条·测试 H10） ----- */

  function dsBottomTestsHtml() {
    return '<div class="ds-bottom-head"><b>测试</b><span>八层表＋定义测试态（只读）</span></div>' +
      '<div class="ds-bottom-note">拉取中…（GET /api/test/panel ＋ /api/definitions）</div>';
  }

  async function dsBottomTestsRun() {
    const box = document.getElementById("ds-bottom-body");
    if (!box || DS_BOTTOM.tab !== "tests") return;
    const token = DS_BOTTOM.testsSeq = DS_BOTTOM.testsSeq + 1;
    box.innerHTML = dsBottomTestsHtml();
    let panel, defs;
    try {
      const fetched = await Promise.all([getJSON("/api/test/panel"), getJSON("/api/definitions")]);
      panel = fetched[0];
      defs = fetched[1];
    } catch (err) {
      if (token !== DS_BOTTOM.testsSeq || !box.isConnected) return;
      box.innerHTML = '<div class="ds-bottom-head"><b>测试</b><span>八层表＋定义测试态（只读）</span></div>' +
        '<div class="ds-bottom-err">取数失败：' + esc(String((err && err.message) || err)) + "</div>";
      return;
    }
    const rows = (defs && Array.isArray(defs.records)) ? defs.records : [];
    if (!DS_BOTTOM.testsDef || !rows.some(function (row) { return String((row && row.id) || "") === DS_BOTTOM.testsDef; })) {
      DS_BOTTOM.testsDef = rows.length ? String(rows[0].id || "") : "";
    }
    let html = '<div class="ds-bottom-head"><b>测试</b><span>八层表（/api/test/panel）</span>' +
      '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="tests-run">刷新</button></div>';
    (Array.isArray(panel && panel.layers) ? panel.layers : []).forEach(function (layer) {
      const item = (layer && typeof layer === "object") ? layer : {};
      const runnable = item.runnable === true;
      html += '<div class="ds-test-layer' + (runnable ? "" : " ds-test-layer-pending") + '" style="margin:2px 0;">' +
        "<b>" + esc(String(item.name || item.id || "")) + "</b>" +
        '<span class="ds-test-layer-desc">' + esc(String(item.content || "")) + "</span>" +
        '<span class="ds-test-layer-stamp">' + esc(runnable ? "可跑" : "任务 " + num(item.union_task, 0)) + "</span></div>";
    });
    html += '<div class="ds-bottom-note">定义测试态（record.testResults；一键跑走阶段条·测试 H10 面板）：</div>' +
      '<div class="ds-bottom-note">' + dsBottomDefselHtml("tests", rows) + "</div>" +
      '<div id="ds-bottom-tests-result"></div>';
    if (token !== DS_BOTTOM.testsSeq || !box.isConnected) return;
    box.innerHTML = html;
    dsBottomTestsLoadResult(token);
  }

  async function dsBottomTestsLoadResult(token) { // 所选定义测试态（下拉切换重拉；空库即空态）
    const box = document.getElementById("ds-bottom-tests-result");
    if (!box) return;
    if (!DS_BOTTOM.testsDef) { box.innerHTML = '<div class="ds-bottom-note">（定义库为空）</div>'; return; }
    box.innerHTML = '<div class="ds-bottom-note">读取中…</div>';
    try {
      const record = await getJSON("/api/definitions/" + encodeURIComponent(DS_BOTTOM.testsDef));
      if (token !== DS_BOTTOM.testsSeq || !box.isConnected) return;
      box.innerHTML = dsBottomTestResultsHtml(record && record.testResults,
        record && record.status, record && record.rev);
    } catch (err) {
      if (token !== DS_BOTTOM.testsSeq || !box.isConnected) return;
      box.innerHTML = '<div class="ds-bottom-err">读取失败：' + esc(String((err && err.message) || err)) + "</div>";
    }
  }

  function dsBottomTestResultsHtml(results, status, rev) { // 测试态呈现（总括＋逐套件；与 H10 面板同源字段）
    if (!results || typeof results !== "object") {
      return '<div class="ds-bottom-note">尚无测试结果（状态 ' + esc(String(status || "")) + " · rev " +
        num(rev, 0) + "；跑测后回填）</div>";
    }
    const suites = (results.suites && typeof results.suites === "object") ? results.suites : {};
    const counts = (results.counts && typeof results.counts === "object") ? results.counts : {};
    const total = num(counts.passed, 0) + num(counts.failed, 0);
    let html = '<div class="ds-bottom-note"><b>' + (results.passed ? "✓ 全部通过" : "✗ 存在失败") +
      "</b> · 套件 " + num(counts.passed, 0) + "/" + total + " 通过 · 状态 " + esc(String(status || "")) +
      " · rev " + num(rev, 0) + "</div>";
    Object.keys(suites).forEach(function (name) {
      const suite = suites[name] || {};
      html += '<div class="ds-test-suite' + (suite.passed ? " ok" : " bad") + '" style="margin:2px 0;">' +
        (suite.passed ? "✓ " : "✗ ") + esc(String(name)) +
        (suite.passed ? "" : ' <span class="ds-test-suite-err">' + esc(String(suite.error || "")) + "</span>") +
        "</div>";
    });
    return html;
  }

  /* ----- 定义diff页签：字段级 diff＋风险标记（H19:308「定义diff」；审查深操作走阶段条·审查 H12） ----- */

  function dsBottomDefdiffHtml() {
    return '<div class="ds-bottom-head"><b>定义diff</b><span>字段级变更＋风险标记（只读）</span></div>' +
      '<div class="ds-bottom-note">拉取中…（GET /api/definitions/{id}/diff）</div>';
  }

  async function dsBottomDefdiffRun() {
    const box = document.getElementById("ds-bottom-body");
    if (!box || DS_BOTTOM.tab !== "defdiff") return;
    const token = DS_BOTTOM.defdiffSeq = DS_BOTTOM.defdiffSeq + 1;
    box.innerHTML = dsBottomDefdiffHtml();
    let defs;
    try {
      defs = await getJSON("/api/definitions");
    } catch (err) {
      if (token !== DS_BOTTOM.defdiffSeq || !box.isConnected) return;
      box.innerHTML = '<div class="ds-bottom-head"><b>定义diff</b><span>字段级变更＋风险标记（只读）</span></div>' +
        '<div class="ds-bottom-err">取数失败：' + esc(String((err && err.message) || err)) + "</div>";
      return;
    }
    const rows = (defs && Array.isArray(defs.records)) ? defs.records : [];
    if (!DS_BOTTOM.defdiffDef || !rows.some(function (row) { return String((row && row.id) || "") === DS_BOTTOM.defdiffDef; })) {
      DS_BOTTOM.defdiffDef = rows.length ? String(rows[0].id || "") : "";
    }
    if (!DS_BOTTOM.defdiffDef) {
      if (token !== DS_BOTTOM.defdiffSeq || !box.isConnected) return;
      box.innerHTML = '<div class="ds-bottom-head"><b>定义diff</b><span>字段级变更＋风险标记（只读）</span></div>' +
        '<div class="ds-bottom-note">（定义库为空）</div>';
      return;
    }
    try {
      const diff = await getJSON("/api/definitions/" + encodeURIComponent(DS_BOTTOM.defdiffDef) + "/diff");
      if (token !== DS_BOTTOM.defdiffSeq || !box.isConnected) return;
      box.innerHTML = dsBottomDefdiffSummaryHtml(diff, rows);
    } catch (err) {
      if (token !== DS_BOTTOM.defdiffSeq || !box.isConnected) return;
      box.innerHTML = '<div class="ds-bottom-head"><b>定义diff</b><span>字段级变更＋风险标记（只读）</span></div>' +
        '<div class="ds-bottom-err">diff 读取失败：' + esc(String((err && err.message) || err)) + "</div>";
    }
  }

  function dsBottomDefdiffSummaryHtml(diff, rows) { // base/head 摘要行＋字段级行＋风险标记行（H12:301 同屏口径）
    const item = (diff && typeof diff === "object") ? diff : {};
    const base = (item.base && typeof item.base === "object") ? item.base : null;
    const head = (item.head && typeof item.head === "object") ? item.head : null;
    const fields = Array.isArray(item.fields) ? item.fields : [];
    const risks = Array.isArray(item.risks) ? item.risks : [];
    let html = '<div class="ds-bottom-head"><b>定义diff</b><span>字段级变更＋风险标记（只读）</span>' +
      '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="defdiff-run">刷新</button></div>' +
      '<div class="ds-bottom-note">定义 ' + dsBottomDefselHtml("defdiff", rows) +
      " · base " + (base ? ("rev " + num(base.rev, 0) + " · " + esc(String(base.version || ""))) : "—（首修订，对空基线）") +
      " → head rev " + num(head && head.rev, 0) + " · " + esc(String((head && head.version) || "")) + "</div>";
    html += '<div class="ds-bottom-note">定义 diff（字段级，' + fields.length + " 项）：</div>";
    if (!fields.length) html += '<div class="ds-bottom-note">（无字段变更）</div>';
    fields.forEach(function (field) {
      const entry = (field && typeof field === "object") ? field : {};
      const kind = String(entry.kind || "");
      const badge = kind === "added" ? "新增" : kind === "removed" ? "删除" : "变更";
      html += '<div class="ds-diff-row"><span class="ds-diff-badge ' + esc(kind) + '">' + badge + "</span>" +
        "<b>" + esc(String(entry.field || "")) + "</b>" +
        (kind === "added" ? "" : '<span class="ds-diff-old">' + esc(dsBottomDiffValueText(entry.base)) + "</span>") +
        (kind === "removed" ? "" : '<span class="ds-diff-new">' + esc(dsBottomDiffValueText(entry.head)) + "</span>") +
        "</div>";
    });
    html += '<div class="ds-bottom-note">风险标记（' + risks.length + " 项，四类：state 迁移/流契约/定时/模块开关）：</div>";
    if (!risks.length) html += '<div class="ds-bottom-note">（无风险标记）</div>';
    risks.forEach(function (risk) {
      const entry = (risk && typeof risk === "object") ? risk : {};
      html += '<div class="ds-diff-risk"><b>⚠ ' + esc(String(entry.kind || "")) + "</b>" +
        esc(String(entry.detail || entry.reason || "")) +
        (entry.path ? " · " + esc(String(entry.path)) : "") + "</div>";
    });
    return html;
  }

  /* ----- 生成产物页签：产物哈希表（H19:308「生成产物」；生成深操作走阶段条·生成） ----- */

  function dsBottomArtifactsHtml() {
    return '<div class="ds-bottom-head"><b>生成产物</b><span>产物哈希与字节数（只读）</span></div>' +
      '<div class="ds-bottom-note">拉取中…（GET /api/definitions/{id}）</div>';
  }

  async function dsBottomArtifactsRun() {
    const box = document.getElementById("ds-bottom-body");
    if (!box || DS_BOTTOM.tab !== "artifacts") return;
    const token = DS_BOTTOM.artifactsSeq = DS_BOTTOM.artifactsSeq + 1;
    box.innerHTML = dsBottomArtifactsHtml();
    let defs;
    try {
      defs = await getJSON("/api/definitions");
    } catch (err) {
      if (token !== DS_BOTTOM.artifactsSeq || !box.isConnected) return;
      box.innerHTML = '<div class="ds-bottom-head"><b>生成产物</b><span>产物哈希与字节数（只读）</span></div>' +
        '<div class="ds-bottom-err">取数失败：' + esc(String((err && err.message) || err)) + "</div>";
      return;
    }
    const rows = (defs && Array.isArray(defs.records)) ? defs.records : [];
    if (!DS_BOTTOM.artifactsDef || !rows.some(function (row) { return String((row && row.id) || "") === DS_BOTTOM.artifactsDef; })) {
      DS_BOTTOM.artifactsDef = rows.length ? String(rows[0].id || "") : "";
    }
    if (!DS_BOTTOM.artifactsDef) {
      if (token !== DS_BOTTOM.artifactsSeq || !box.isConnected) return;
      box.innerHTML = '<div class="ds-bottom-head"><b>生成产物</b><span>产物哈希与字节数（只读）</span></div>' +
        '<div class="ds-bottom-note">（定义库为空）</div>';
      return;
    }
    try {
      const record = await getJSON("/api/definitions/" + encodeURIComponent(DS_BOTTOM.artifactsDef));
      if (token !== DS_BOTTOM.artifactsSeq || !box.isConnected) return;
      box.innerHTML = dsBottomArtifactsSummaryHtml(record, rows);
    } catch (err) {
      if (token !== DS_BOTTOM.artifactsSeq || !box.isConnected) return;
      box.innerHTML = '<div class="ds-bottom-head"><b>生成产物</b><span>产物哈希与字节数（只读）</span></div>' +
        '<div class="ds-bottom-err">读取失败：' + esc(String((err && err.message) || err)) + "</div>";
    }
  }

  function dsBottomArtifactsSummaryHtml(record, rows) { // 产物表（targets 哈希/字节数/生成时间；空态指路）
    const item = (record && typeof record === "object") ? record : {};
    const artifacts = (item.artifacts && typeof item.artifacts === "object") ? item.artifacts : {};
    const targets = (artifacts.targets && typeof artifacts.targets === "object") ? artifacts.targets : {};
    const names = Object.keys(targets);
    let html = '<div class="ds-bottom-head"><b>生成产物</b><span>产物哈希与字节数（只读）</span>' +
      '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="artifacts-run">刷新</button></div>' +
      '<div class="ds-bottom-note">定义 ' + dsBottomDefselHtml("artifacts", rows) + "</div>";
    if (!names.length) {
      return html + '<div class="ds-bottom-note">（尚未生成产物——阶段条·生成 或 POST /api/definitions/{id}/generate）</div>';
    }
    html += '<div class="ds-bottom-note">产物 ' + names.length + " 项（record.artifacts.targets）：</div>";
    names.forEach(function (name) {
      const entry = (targets[name] && typeof targets[name] === "object") ? targets[name] : {};
      html += '<div class="ds-diff-row"><b>' + esc(String(name)) + "</b>" +
        '<span class="ds-diff-new">sha256 ' + esc(String(entry.sha256 || "").slice(0, 16)) + "…</span>" +
        '<span class="ds-diff-old">' + num(entry.bytes, 0) + " B · " + esc(dsBottomAuditTime(entry.generatedAt)) + "</span></div>";
    });
    return html;
  }

  /* ----- 审计页签：审计时间线（H19:308「审计」；GET /api/audit——count＋records） ----- */

  function dsBottomAuditHtml() {
    return '<div class="ds-bottom-head"><b>审计</b><span>审计时间线（只读）</span></div>' +
      '<div class="ds-bottom-note">拉取中…（GET /api/audit）</div>';
  }

  async function dsBottomAuditRun() {
    const box = document.getElementById("ds-bottom-body");
    if (!box || DS_BOTTOM.tab !== "audit") return;
    const token = DS_BOTTOM.auditSeq = DS_BOTTOM.auditSeq + 1;
    box.innerHTML = dsBottomAuditHtml();
    const f = DS_BOTTOM.auditFilter; // v3-7 任务 6（H15）：五维筛选参数（非空才拼——无参＝既有 audit_view 全量应答）
    let qs = "/api/audit?limit=100";
    if (f.since) qs += "&since=" + encodeURIComponent(f.since);
    if (f.until) qs += "&until=" + encodeURIComponent(f.until);
    if (f.actor) qs += "&actor=" + encodeURIComponent(f.actor);
    if (f.ai) qs += "&ai=true";
    if (f.definition_id) qs += "&definition_id=" + encodeURIComponent(f.definition_id);
    if (f.op) qs += "&op=" + encodeURIComponent(f.op);
    let audit;
    try {
      audit = await getJSON(qs);
    } catch (err) {
      if (token !== DS_BOTTOM.auditSeq || !box.isConnected) return;
      box.innerHTML = '<div class="ds-bottom-head"><b>审计</b><span>审计时间线（只读）</span></div>' +
        '<div class="ds-bottom-err">取数失败：' + esc(String((err && err.message) || err)) + "</div>";
      return;
    }
    if (token !== DS_BOTTOM.auditSeq || !box.isConnected) return;
    box.innerHTML = dsBottomAuditSummaryHtml(audit);
  }

  function dsBottomAuditSummaryHtml(audit) {
    // v3-7 任务 6（H15）：count 总行＋五维筛选栏（doc D:202 时间/人/AI/统一体/操作类型）
    // ＋records 时间线（doc D:203 六要素：谁/何时/改了什么/为什么/测试结果/发布状态）
    // ＋三类跳转按钮（doc D:204 定义版本/生成产物/快照——jump 目标非空才出）。
    const item = (audit && typeof audit === "object") ? audit : {};
    const records = Array.isArray(item.records) ? item.records : [];
    const filters = (item.filters && typeof item.filters === "object") ? item.filters : null;
    const f = DS_BOTTOM.auditFilter;
    let html = '<div class="ds-bottom-head"><b>审计</b><span>审计时间线（只读）</span>' +
      '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="audit-run">刷新</button></div>';
    html += '<div class="ds-bottom-note ds-audit-filter">' +
      '时间窗 <input type="text" class="ds-bottom-input" data-ds-audit-filter="since" placeholder="起始 unix 秒/ISO" value="' + esc(f.since) + '">～' +
      '<input type="text" class="ds-bottom-input" data-ds-audit-filter="until" placeholder="截止" value="' + esc(f.until) + '">' +
      ' 人 <input type="text" class="ds-bottom-input" data-ds-audit-filter="actor" placeholder="操作者" value="' + esc(f.actor) + '">' +
      ' <label><input type="checkbox" data-ds-audit-filter="ai"' + (f.ai ? " checked" : "") + '>仅 AI</label>' +
      ' 统一体 <input type="text" class="ds-bottom-input" data-ds-audit-filter="definition_id" placeholder="如 strategies.alpha" value="' + esc(f.definition_id) + '">' +
      ' 操作 <input type="text" class="ds-bottom-input" data-ds-audit-filter="op" placeholder="如 publish" value="' + esc(f.op) + '">' +
      ' <button type="button" class="ds-bottom-btn" data-ds-bottom-btn="audit-filter-apply">筛选</button>' +
      ' <button type="button" class="ds-bottom-btn" data-ds-bottom-btn="audit-filter-clear">清除</button></div>';
    if (filters) { // 过滤应答（六参流式路径）：命中 X / 共 Y 行
      html += '<div class="ds-bottom-note">命中 ' + num(item.count, 0) + " / 共 " + num(item.total, 0) +
        " 行（GET /api/audit 流式过滤；下方最近 " + records.length + " 条按写入序）：</div>";
    } else {
      html += '<div class="ds-bottom-note">audit.jsonl 共 ' + num(item.count, 0) + " 条（AuditBody 唯一写者）；" +
        "下方最近 " + records.length + " 条（GET /api/audit）：</div>";
    }
    if (!records.length) html += '<div class="ds-bottom-note">（尚无审计记录）</div>';
    records.slice().reverse().forEach(function (rec) { // 新→旧展示（应答序仍写入序）
      const entry = (rec && typeof rec === "object") ? rec : {};
      const jump = (entry.jump && typeof entry.jump === "object") ? entry.jump : {};
      html += '<div class="ds-audit-row"><i>' + esc(dsBottomAuditTime(entry.when || entry.ts)) + "</i>" +
        "<b>" + esc(String(entry.what || entry.kind || "")) + "</b>" +
        "<span>" + esc(String(entry.subject || "")) + "</span>" +
        "<span>谁 " + esc(String(entry.who || entry.operator || "—")) + "</span>" +
        "<span>为什么 " + esc(String(entry.why || "—")) + "</span>" +
        "<span>测试结果 " + esc((entry.test && typeof entry.test === "object")
          ? (entry.test.passed ? "通过" : "未过") : "—") + "</span>" +
        "<span>发布状态 " + esc((entry.publish && typeof entry.publish === "object")
          ? String(entry.publish.version || "—") : "—") + "</span>";
      const defId = ((jump.definition && typeof jump.definition === "object")
        ? String(jump.definition.id || "") : "");
      if (defId) html += '<button type="button" class="ds-bottom-btn" data-ds-audit-jump="definition" data-ds-def-id="' + esc(defId) + '">定义版本</button>';
      if (defId) html += '<button type="button" class="ds-bottom-btn" data-ds-audit-jump="artifact" data-ds-def-id="' + esc(defId) + '">生成产物</button>';
      if (jump.snapshot) html += '<button type="button" class="ds-bottom-btn" data-ds-audit-jump="snapshot" data-ds-snap="' + esc(String(jump.snapshot)) + '">快照</button>';
      html += "</div>";
    });
    return html;
  }

  function dsAuditFilterHarvest() { // 渲染销毁前抢救筛选栏控件值（v3-7 任务 6 H15；重渲染后回填）
    ["since", "until", "actor", "definition_id", "op"].forEach(function (key) {
      const el = document.querySelector('#ds-bottom-body [data-ds-audit-filter="' + key + '"]');
      if (el) DS_BOTTOM.auditFilter[key] = String(el.value || "").trim();
    });
    const aiEl = document.querySelector('#ds-bottom-body [data-ds-audit-filter="ai"]');
    if (aiEl) DS_BOTTOM.auditFilter.ai = !!aiEl.checked;
  }

  function dsAuditFilterApply() { dsAuditFilterHarvest(); dsBottomAuditRun(); }

  function dsAuditFilterClear() {
    DS_BOTTOM.auditFilter = { since: "", until: "", actor: "", ai: false, definition_id: "", op: "" };
    dsBottomAuditRun();
  }

  // 三类跳转（doc D:204 可跳转到对应定义版本/生成产物/快照——目标存在才出按钮）
  function dsAuditJumpDefinition(defId) { // 定义版本 → 检查器记录模式版本页（identity：version/rev）
    if (!defId) return;
    dsInspOpenRecord(defId);
  }

  function dsAuditJumpArtifact(defId) { // 生成产物 → 生成产物页签（生成预览；预设定义选择器）
    if (!defId) return;
    DS_BOTTOM.artifactsDef = defId;
    if (DS_BOTTOM.tab !== "artifacts") dsBottomSetTab("artifacts");
    else dsBottomArtifactsRun();
  }

  function dsAuditJumpSnapshot(snapId) { // 快照 → 快照差异页签（目标 id 记会话供页签注记）
    DS_BOTTOM.snapTarget = String(snapId || "");
    if (DS_BOTTOM.tab !== "snapshots") dsBottomSetTab("snapshots");
    else dsBottomSnapshotsRun();
  }

  /* ----- 协作页签：任务/变更集/锁定＋审查留痕（H19:308「协作」→ H33 扩三节；GET /api/collab/state 镜像） ----- */

  function dsBottomCollabHtml() {
    return '<div class="ds-bottom-head"><b>协作</b><span>任务/变更集/锁定 · 审查留痕（H33）</span></div>' +
      '<div class="ds-bottom-note">拉取中…（GET /api/definitions ＋ /api/collab/state）</div>';
  }

  async function dsBottomCollabRun() {
    const box = document.getElementById("ds-bottom-body");
    if (!box || DS_BOTTOM.tab !== "collab") return;
    const token = DS_BOTTOM.collabSeq = DS_BOTTOM.collabSeq + 1;
    box.innerHTML = dsBottomCollabHtml();
    let defs, view;
    try { // 任务 3（H33）：协作体只读投影＋定义索引并行拉取
      const fetched = await Promise.all([getJSON("/api/definitions"), getJSON("/api/collab/state")]);
      defs = fetched[0];
      view = fetched[1];
    } catch (err) {
      if (token !== DS_BOTTOM.collabSeq || !box.isConnected) return;
      box.innerHTML = '<div class="ds-bottom-head"><b>协作</b><span>任务/变更集/锁定 · 审查留痕（H33）</span></div>' +
        '<div class="ds-bottom-err">取数失败：' + esc(String((err && err.message) || err)) + "</div>";
      return;
    }
    const rows = (defs && Array.isArray(defs.records)) ? defs.records : [];
    if (!DS_BOTTOM.collabDef || !rows.some(function (row) { return String((row && row.id) || "") === DS_BOTTOM.collabDef; })) {
      DS_BOTTOM.collabDef = rows.length ? String(rows[0].id || "") : "";
    }
    let record = null;
    if (DS_BOTTOM.collabDef) { // 审查留痕仍取定义记录（review/reviews 四决策）
      try {
        record = await getJSON("/api/definitions/" + encodeURIComponent(DS_BOTTOM.collabDef));
      } catch (err) { record = null; }
    }
    if (token !== DS_BOTTOM.collabSeq || !box.isConnected) return;
    box.innerHTML = dsBottomCollabViewHtml(view, rows, record);
  }

  function dsBottomCollabViewHtml(view, rows, record) { // 三节（任务/变更集/锁定）＋审查留痕；操作经 data-ds-bottom-btn="collab-*" 委托
    const item = (view && typeof view === "object") ? view : {};
    const tasks = (item.tasks && typeof item.tasks === "object") ? item.tasks : {};
    const changesets = (item.changesets && typeof item.changesets === "object") ? item.changesets : {};
    const locks = (item.locks && typeof item.locks === "object") ? item.locks : {};
    const taskIds = Object.keys(tasks).sort();
    const csIds = Object.keys(changesets).sort();
    const lockIds = Object.keys(locks).sort();
    let html = '<div class="ds-bottom-head"><b>协作</b><span>任务/变更集/锁定 · 审查留痕（H33）</span>' +
      '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="collab-run">刷新</button></div>';
    html += '<div class="ds-bottom-note">操作者 <input id="ds-collab-operator" style="width:110px" value="workbench" aria-label="协作操作者">' +
      ' · 定义 ' + dsBottomDefselHtml("collab", rows) + ' · <span id="ds-collab-msg"></span></div>';
    // 任务节（POST /api/collab/tasks → assign → transition）
    html += '<div class="ds-bottom-note"><b>任务 ' + taskIds.length + '</b>（POST /api/collab/tasks；审查视图「转任务」亦入列，source=review）</div>';
    html += '<div class="ds-bottom-note">标题 <input id="ds-collab-task-title" style="width:200px" placeholder="新任务标题" aria-label="任务标题">' +
      '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="collab-task-create">建任务</button>' +
      ' · 指派对象 <input id="ds-collab-assignee" style="width:110px" placeholder="bob" aria-label="指派对象"></div>';
    if (!taskIds.length) html += '<div class="ds-bottom-note">（无任务——建任务或审查视图「转任务」）</div>';
    taskIds.forEach(function (tid) {
      const task = (tasks[tid] && typeof tasks[tid] === "object") ? tasks[tid] : {};
      html += '<div class="ds-audit-row"><i>' + esc(String(tid)) + "</i>" +
        "<b>" + esc(String(task.status || "")) + "</b>" +
        "<span>" + esc(String(task.def_id || "")) + " · " + esc(String(task.title || "")) + "</span>" +
        (task.assignee ? "<span>指派 " + esc(String(task.assignee)) + "</span>" : "") +
        "<span>来源 " + esc(String(task.source || "workbench")) + " · 操作者 " + esc(String(task.created_by || "—")) + "</span>" +
        (task.status === "open"
          ? '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="collab-task-assign" data-ds-key="' + esc(tid) + '">指派</button>'
          : "") +
        (task.status === "assigned"
          ? '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="collab-task-transition" data-ds-key="' + esc(tid) + '">推进完成</button>'
          : "") +
        "</div>";
    });
    // 变更集节（register → review approve/reject → merge 经 Definition API 管道）
    html += '<div class="ds-bottom-note"><b>变更集 ' + csIds.length + '</b>（POST /api/collab/changesets；合并逐项走 PATCH 管道＋审计）</div>';
    html += '<div class="ds-bottom-note">rev <input id="ds-collab-from" style="width:60px" placeholder="from" aria-label="起始 rev">' +
      ' → <input id="ds-collab-to" style="width:60px" placeholder="to" aria-label="目标 rev">' +
      '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="collab-cs-register">注册变更集</button>（对上方所选定义）</div>';
    if (!csIds.length) html += '<div class="ds-bottom-note">（无变更集）</div>';
    csIds.forEach(function (cid) {
      const cs = (changesets[cid] && typeof changesets[cid] === "object") ? changesets[cid] : {};
      const items = Array.isArray(cs.items) ? cs.items : [];
      html += '<div class="ds-audit-row"><i>' + esc(String(cid)) + "</i>" +
        "<b>" + esc(String(cs.status || "")) + "</b>" +
        "<span>" + items.length + " 项（" + items.map(function (it) {
          return esc(String((it && it.def_id) || "")) + " r" + num(it && it.from_rev, 0) + "→r" + num(it && it.to_rev, 0);
        }).join("；") + "）</span>" +
        (cs.reviewer ? "<span>审查 " + esc(String(cs.reviewer)) + "</span>" : "") +
        (String(cs.status || "") === "registered"
          ? '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="collab-cs-approve" data-ds-key="' + esc(cid) + '">批准</button>' +
            '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="collab-cs-reject" data-ds-key="' + esc(cid) + '">拒绝</button>'
          : "") +
        (String(cs.status || "") === "approved"
          ? '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="collab-cs-merge" data-ds-key="' + esc(cid) + '">合并</button>'
          : "") +
        "</div>";
    });
    // 锁定节（编辑锁：他人持锁 PATCH/publish 409＋lock_conflict 审计一行）
    html += '<div class="ds-bottom-note"><b>锁定 ' + lockIds.length + '</b>（POST /api/collab/locks——patch/publish 前置编辑锁，H33）</div>';
    html += '<div class="ds-bottom-note"><button type="button" class="ds-bottom-btn" data-ds-bottom-btn="collab-lock">锁定所选</button>' +
      '<button type="button" class="ds-bottom-btn" data-ds-bottom-btn="collab-unlock">解锁所选</button>（按上方所选定义；持锁人可改，他人 409）</div>';
    if (!lockIds.length) html += '<div class="ds-bottom-note">（无锁——未持锁写走既有乐观锁 expectedVersion）</div>';
    lockIds.forEach(function (id) {
      const lk = (locks[id] && typeof locks[id] === "object") ? locks[id] : {};
      html += '<div class="ds-audit-row"><i>' + esc(String(id)) + "</i>" +
        "<b>" + esc(String(lk.holder || "")) + "</b>" +
        "<span>获锁 " + esc(dsBottomAuditTime(lk.acquired_at)) + "</span></div>";
    });
    // 审查留痕节（既有保留：最新审查态＋历史）
    html += dsCollabReviewHtml(record);
    return html;
  }

  function dsCollabReviewHtml(record) { // 审查留痕（决策/操作者/批注/指派；review/reviews）
    const item = (record && typeof record === "object") ? record : {};
    const review = (item.review && typeof item.review === "object") ? item.review : null;
    const reviews = Array.isArray(item.reviews) ? item.reviews : [];
    let html = '<div class="ds-bottom-note"><b>审查留痕 ' + reviews.length + '</b>（record.reviews；阶段条·审查 发起四决策）</div>';
    html += '<div class="ds-bottom-note">最新审查：' +
      (review
        ? "<b>" + esc(String(review.decision || "")) + "</b> · 操作者 " + esc(String(review.operator || "—")) +
          (review.assignee ? " · 指派 " + esc(String(review.assignee)) : "") +
          " · " + esc(dsBottomAuditTime(review.reviewedAt)) +
          (review.comment ? " · 批注 " + esc(String(review.comment)) : "")
        : "（尚未审查）") + "</div>";
    if (!reviews.length) html += '<div class="ds-bottom-note">（无历史记录）</div>';
    reviews.slice().reverse().forEach(function (rec) {
      const entry = (rec && typeof rec === "object") ? rec : {};
      html += '<div class="ds-audit-row"><i>' + esc(dsBottomAuditTime(entry.reviewedAt)) + "</i>" +
        "<b>" + esc(String(entry.decision || "")) + "</b>" +
        "<span>操作者 " + esc(String(entry.operator || "—")) + "</span>" +
        (entry.assignee ? "<span>指派 " + esc(String(entry.assignee)) + "</span>" : "") +
        (entry.comment ? "<span>批注 " + esc(String(entry.comment)) + "</span>" : "") +
        "<span>rev " + num(entry.rev, 0) + "</span></div>";
    });
    return html;
  }

  async function dsCollabAct(act, btn) { // 协作操作分发（collab-* 按钮 → POST /api/collab/*；成功后整页签重拉）
    const box = document.getElementById("ds-bottom-body");
    const msgEl = box ? box.querySelector("#ds-collab-msg") : null;
    const say = function (text) { if (msgEl) msgEl.textContent = text; };
    const value = function (id) {
      const el = box ? box.querySelector("#" + id) : null;
      return el ? String(el.value || "").trim() : "";
    };
    const operatorEl = box ? box.querySelector("#ds-collab-operator") : null;
    const operator = operatorEl ? String(operatorEl.value || "").trim() || "workbench" : "workbench";
    const key = String(btn.dataset.dsKey || "");
    const defId = String(DS_BOTTOM.collabDef || "");
    try {
      if (act === "collab-lock") {
        if (!defId) { say("先选择定义"); return; }
        await postJSON("/api/collab/locks", { id: defId, action: "lock", operator: operator });
        say("已锁定 " + defId);
      } else if (act === "collab-unlock") {
        if (!defId) { say("先选择定义"); return; }
        await postJSON("/api/collab/locks", { id: defId, action: "unlock", operator: operator });
        say("已解锁 " + defId);
      } else if (act === "collab-task-create") {
        if (!defId) { say("先选择定义"); return; }
        const title = value("ds-collab-task-title");
        if (!title) { say("任务标题不能为空"); return; }
        const res = await postJSON("/api/collab/tasks", { def_id: defId, title: title, operator: operator });
        say("已建任务 " + esc(String(res && res.task_id || "")));
      } else if (act === "collab-task-assign") {
        const assignee = value("ds-collab-assignee");
        if (!assignee) { say("指派对象不能为空"); return; }
        await postJSON("/api/collab/tasks/" + encodeURIComponent(key) + "/assign", { assignee: assignee, operator: operator });
        say("已指派 " + key + " → " + assignee);
      } else if (act === "collab-task-transition") {
        await postJSON("/api/collab/tasks/" + encodeURIComponent(key) + "/transition", { operator: operator });
        say("已推进 " + key);
      } else if (act === "collab-cs-register") {
        if (!defId) { say("先选择定义"); return; }
        const fromRev = Number(value("ds-collab-from"));
        const toRev = Number(value("ds-collab-to"));
        if (!isFinite(fromRev) || !isFinite(toRev) || fromRev < 0 || toRev <= fromRev) { say("rev 须 0 ≤ from < to"); return; }
        const res = await postJSON("/api/collab/changesets", {
          items: [{ def_id: defId, from_rev: fromRev, to_rev: toRev }], operator: operator,
        });
        say("已注册 " + esc(String(res && res.changeset_id || "")));
      } else if (act === "collab-cs-approve" || act === "collab-cs-reject") {
        const approve = act === "collab-cs-approve";
        await postJSON("/api/collab/changesets/" + encodeURIComponent(key) + "/review", {
          decision: approve ? "approve" : "reject", operator: operator,
        });
        say((approve ? "已批准 " : "已拒绝 ") + key);
      } else if (act === "collab-cs-merge") {
        const res = await postJSON("/api/collab/changesets/" + encodeURIComponent(key) + "/merge", { operator: operator });
        say("已合并 " + key + "（" + (res && Array.isArray(res.applied) ? res.applied.length : 0) + " 项走 PATCH 管道）");
      } else return;
      dsBottomCollabRun(); // 成功→整页签重拉（三节＋留痕同步）
    } catch (err) {
      say("操作失败：" + String((err && err.message) || err));
    }
  }

  /* ---------- v2.0 任务 12：观测覆盖层——R 键/命令面板同源开关＋setInterval 1.5s 单点轮询
       GET /api/lag＋/api/graph 并发（过期令牌＋防重入），卡片徽章按体 id
       只更新文本不整卡重渲，连线流速=graph.streams[].pushed 每流推送计数差分÷真实间隔；
       离开设计层停表清叠加、回层开关仍开续表；只读（零写操作，无 postJSON）。
       任务 8（P8-H24）：数据源改体的视图事件输出通道（bodies[].produce 含
       view.render 逐体检测 M8 开关），不再拼装 /api/telemetry ---------- */

  // 观测开关（R 键与命令面板同源）：开=启动 1.5s 轮询（立即首轮）；关=停表清画布叠加
  function dsObserveToggle() {
    DS.observe = !DS.observe;
    if (DS.observe) dsObserveStart();
    else dsObserveStop();
    dsStatusText("ds-status-check", DS.observe ? "观测叠加开 · 1.5s 轮询" : "观测叠加关");
    dsBottomObserveRefresh(); // 任务 11b：观测页签展开时随开关联动重渲染（开→拉取，关→占位）
  }

  // 启动轮询（幂等：句柄在则不重复起表）；重开重置差分基线（停表期间增量不折算流速）
  function dsObserveStart() {
    if (DS.obsTimer) return;
    DS.obsPrev = null; // graph.streams[].pushed 每流推送计数差分基线重置
    DS.obsPrevAt = 0;
    dsObserveTick(); // 立即首轮（不等首个 1.5s 周期）
    DS.obsTimer = setInterval(dsObserveTick, 1500); // 唯一轮询点：setInterval（红线禁 rAF 轮询）
  }

  // 停表并清画布叠加（观测关/离开设计层共用；幂等；作废在途回包）
  function dsObserveStop() {
    DS.obsSeq += 1; // 作废在途回包（停表后旧响应不再入画）
    if (DS.obsTimer) {
      clearInterval(DS.obsTimer); // 与 setInterval 成对清表（红线：禁 rAF 轮询）
      DS.obsTimer = 0;
    }
    dsObserveClear();
  }

  // 单轮拉取：两接口并发＋过期令牌＋防重入（上一轮未归不叠发；慢响应不阻塞下一轮）
  async function dsObserveTick() {
    if (!DS.observe || DS.obsBusy) return;
    DS.obsBusy = true;
    const token = ++DS.obsSeq; // 过期令牌（停表/竞态丢弃旧响应）
    try {
      // 任务 8（P8-H24）：观测面数据源改体的视图事件输出通道——
      // /api/lag（滞后）＋/api/graph（bodies[].produce 含 view.render 逐体
      // 检测 M8 开关；streams[].pushed 每流累计推送）＋/api/status（任务 10
      // P10/H26：status.render 渲染快照八键——RenderSnapshot 外露面），不再
      // 拼装 /api/telemetry。
      const fetched = await Promise.all([
        getJSON("/api/lag"),
        getJSON("/api/graph"),
        getJSON("/api/status"), // 任务 10：渲染快照（观测页签复用本轮数据）
      ]);
      if (token !== DS.obsSeq || !DS.observe) return; // 过期响应丢弃
      const lag = fetched[0];
      const graph = fetched[1];
      const status = fetched[2]; // 任务 10：status.render 八键摘要
      const at = Date.now();
      const events = {}; // graph.streams 每流累计推送数（体→流→观测面单一通道）
      ((graph && Array.isArray(graph.streams)) ? graph.streams : []).forEach(function (row) {
        if (row && row.name !== undefined) events[String(row.name)] = Number(row.pushed) || 0;
      });
      const dtMs = DS.obsPrevAt ? at - DS.obsPrevAt : 0; // 与上轮的真实间隔
      DS.obsData = { lag: lag, graph: graph, status: status }; // 缓存（卡片/连线重建后按缓存重绘叠加）
      dsObserveBadges(graph, lag); // 卡片徽章（按体 id 只更新文本，不整卡重渲）
      const rates = {}; // 连线流速：graph.streams[].pushed 每流推送计数差分÷真实间隔
      if (DS.obsPrev && dtMs > 0) {
        Object.keys(events).forEach(function (name) {
          const prev = Number(DS.obsPrev[name]);
          const cur = Number(events[name]);
          if (!isNaN(prev) && !isNaN(cur) && cur >= prev) {
            rates[name] = (cur - prev) * 1000 / dtMs; // 条/秒
          }
        });
      }
      DS.obsRates = rates; // 缓存（dsDrawLinks 重绘后补画）
      dsObservePaintRates(rates);
      DS.obsPrev = events;
      DS.obsPrevAt = at;
      if (DS_BOTTOM.tab === "observe" && DS.observe) { // 观测页签展开：复用本轮数据刷新（零重拉）
        DS_BOTTOM.observeSeq += 1; // 作废页签在途单次拉取（tick 数据更新鲜）
        const box = document.getElementById("ds-bottom-body");
        if (box) box.innerHTML = dsBottomObserveSummaryHtml(lag, graph, status);
      }
    } catch (err) {
      if (token === DS.obsSeq) DS.obsErrs += 1; // 只读轮询失败：静默计数下轮重试
    } finally {
      DS.obsBusy = false;
    }
  }

  // 卡片徽章叠加（数据映射诚实——runtime 图卡按体 id 匹配，三响应真实字段才有徽章）：
  // 事件计数=graph cards[].calls 逐条 received/outputs 求和；滞后=lag pool_transition_lag.
  // pools[].timer_lag（池体，pool=体 id 匹配）或 timer_trigger_lag.by_kind[cards[].timer.kind]
  // （定时体；_lag_stats count/max/mean/last，count>0 才渲染）；健康隔离=cards[].health
  // （status/failures；仅非 healthy 渲染「健康：状态 ×失败数」）；无数据源的体不渲染徽章
  function dsObserveBadges(graph, lag) {
    const canvas = dsCanvas();
    if (!canvas) return;
    const cardsById = new Map();
    ((graph && graph.cards) || []).forEach(function (card) {
      if (card && card.id !== undefined) cardsById.set(String(card.id), card);
    });
    const poolsByBody = new Map();
    ((lag && lag.pool_transition_lag && Array.isArray(lag.pool_transition_lag.pools))
      ? lag.pool_transition_lag.pools : []).forEach(function (row) {
      if (row && row.pool !== undefined) poolsByBody.set(String(row.pool), row);
    });
    const timerByKind = (lag && lag.timer_trigger_lag && lag.timer_trigger_lag.by_kind &&
      typeof lag.timer_trigger_lag.by_kind === "object") ? lag.timer_trigger_lag.by_kind : {};
    canvas.querySelectorAll(".ds-card[data-id]").forEach(function (cardEl) {
      const id = String(cardEl.dataset.id || "");
      const rt = cardsById.get(id);
      const items = [];
      if (rt) {
        const calls = Array.isArray(rt.calls) ? rt.calls : [];
        if (calls.length) {
          let received = 0;
          let outputs = 0;
          calls.forEach(function (row) {
            received += Number(row && row.received) || 0; // 收段计数（trace record_call）
            outputs += Number(row && row.outputs) || 0; // 发段计数（trace record_call）
          });
          items.push({ cls: "ds-cbadge-evt", text: "收 " + received + " · 发 " + outputs });
        }
        const poolRow = poolsByBody.get(id);
        const poolLag = poolRow && poolRow.timer_lag;
        const kindStat = (rt.timer && rt.timer.kind && timerByKind[rt.timer.kind]) || null;
        const lagStat = (poolLag && Number(poolLag.count) > 0) ? poolLag :
          ((kindStat && Number(kindStat.count) > 0) ? kindStat : null); // count=0 不渲染滞后徽章
        if (lagStat) {
          items.push({ cls: "ds-cbadge-lag", text: "滞后 " + num(lagStat.last, 0).toFixed(3) + "s ×" + num(lagStat.count, 0) });
        }
        const health = (rt.health && typeof rt.health === "object") ? rt.health : null;
        if (health && String(health.status || "healthy") !== "healthy") { // healthy=无徽章（无事可警）
          items.push({ cls: "ds-cbadge-hp", text: "健康：" + String(health.status) + " ×" + (Number(health.failures) || 0) });
        }
      }
      let strip = cardEl.querySelector(":scope > .ds-badges");
      if (!items.length) { // 该体无真实数据：不渲染徽章（诚实原则）
        if (strip) strip.remove();
        return;
      }
      const sig = items.map(function (item) { return item.cls + "|" + item.text; }).join(";");
      if (!strip) {
        strip = document.createElement("div");
        strip.className = "ds-badges";
        cardEl.appendChild(strip); // 只追加徽章条，不动卡片既有骨架
      }
      if (strip.dataset.sig !== sig) { // 文本未变不触碰 DOM（每 1.5s 一轮零扰动）
        strip.dataset.sig = sig;
        strip.innerHTML = items.map(function (item) {
          return '<span class="ds-cbadge ' + item.cls + '">' + esc(item.text) + "</span>";
        }).join("");
      }
    });
  }

  // 连线流速标签（每边 .ds-link-rate，流名标签下方错开 14px）：rates={流名: 条/秒}；
  // 无差分数据（首轮/停表后首轮）或该流无推送计数 → 不渲染该边流速（诚实原则）
  function dsObservePaintRates(rates) {
    const canvas = dsCanvas();
    const svg = canvas && canvas.querySelector(".ds-links");
    const g = svg && svg.querySelector("g");
    if (!g) return;
    g.querySelectorAll(".ds-link-rate").forEach(function (node) { node.remove(); });
    const pairTotal = new Map();
    (DS.links || []).forEach(function (edge) {
      const pair = edge.from + "→" + edge.to;
      pairTotal.set(pair, (pairTotal.get(pair) || 0) + 1);
    });
    const pairSeen = new Map();
    (DS.links || []).forEach(function (edge) {
      const pair = edge.from + "→" + edge.to;
      const idx = pairSeen.get(pair) || 0;
      pairSeen.set(pair, idx + 1);
      const rate = rates && rates[edge.stream];
      if (rate === undefined) return; // 该流无每流推送计数：不渲染流速
      const stagger = (idx - ((pairTotal.get(pair) || 1) - 1) / 2) * 16; // 与 dsDrawLinks 同对错开
      const selfLoop = edge.from === edge.to;
      const p1 = dsPortWorld(edge.from, "out", edge.stream);
      const p2 = dsPortWorld(edge.to, "in", edge.stream);
      const mid = dsLinkMid(p1, p2, stagger, selfLoop);
      const label = document.createElementNS(DS_SVG, "text");
      label.setAttribute("x", Math.round(mid.x));
      label.setAttribute("y", Math.round(mid.y) + 14); // 流名标签下方错开
      label.setAttribute("class", "ds-link-rate");
      label.textContent = rate >= 10 ? Math.round(rate) + "/s" : rate.toFixed(1) + "/s";
      g.appendChild(label);
    });
  }

  // 清画布叠加：徽章条与流速标签全移除（观测关/离开设计层；幂等）
  function dsObserveClear() {
    const canvas = dsCanvas();
    if (!canvas) return;
    canvas.querySelectorAll(".ds-card .ds-badges").forEach(function (strip) { strip.remove(); });
    const svg = canvas.querySelector(".ds-links");
    const g = svg && svg.querySelector("g");
    if (g) g.querySelectorAll(".ds-link-rate").forEach(function (node) { node.remove(); });
  }

  /* ---------- v2.0 任务 12：YAML 双向对话框（导出回填文本域 / 导入覆盖草稿可撤销） ---------- */

  const DS_YAML = { open: false, busy: false };

  function dsYamlOpen() {
    const box = document.getElementById("ds-yaml-dialog");
    if (!box) return;
    DS_YAML.open = true;
    box.classList.remove("hidden");
    const text = document.getElementById("ds-yaml-text");
    if (text) text.focus();
  }

  function dsYamlClose() {
    DS_YAML.open = false;
    const box = document.getElementById("ds-yaml-dialog");
    if (box) box.classList.add("hidden");
  }

  function dsYamlMsg(text) {
    dsStatusText("ds-yaml-msg", text);
  }

  // 导出：POST /api/designer/yaml {direction:"to_yaml", dsl} → res.yaml 回填 #ds-yaml-text
  async function dsYamlExport() {
    if (DS_YAML.busy) return;
    dsSyncFromText(); // 文本框手改优先
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return dsYamlMsg("先载入当前图再导出");
    DS_YAML.busy = true;
    dsYamlMsg("导出中…");
    try {
      const res = await postJSON("/api/designer/yaml", { direction: "to_yaml", dsl: dsl });
      const yaml = String((res && res.yaml) || "");
      const text = document.getElementById("ds-yaml-text");
      if (text) text.value = yaml;
      dsYamlMsg("已导出 YAML（" + (yaml ? yaml.split("\n").length : 0) + " 行）");
    } catch (err) {
      dsYamlMsg("导出失败：" + String(err.message || err));
    } finally {
      DS_YAML.busy = false;
    }
  }

  // 导入：confirm「将用 YAML 解析出的 DSL 覆盖当前草稿」→ POST {direction:"from_yaml", yaml}
  // → 取响应 dsl → dsAdoptDesign（可撤销：压「设计换装」快照）→ 自动 dsValidate
  async function dsYamlImport() {
    if (DS_YAML.busy) return;
    const text = document.getElementById("ds-yaml-text");
    const yaml = String((text && text.value) || "").trim();
    if (!yaml) return dsYamlMsg("先粘贴 YAML 再导入");
    if (!window.confirm("将用 YAML 解析出的 DSL 覆盖当前草稿？（可撤销）")) return;
    DS_YAML.busy = true;
    dsYamlMsg("导入中…");
    try {
      const res = await postJSON("/api/designer/yaml", { direction: "from_yaml", yaml: yaml });
      const dsl = res && res.dsl;
      if (!dsl || typeof dsl !== "object") throw new Error("响应缺少 dsl");
      dsAdoptDesign(dsl, "已从 YAML 导入"); // 深拷贝换装：压撤销栈→全量刷新→自动校验→designMsg
      dsYamlMsg("已导入草稿（可撤销）");
    } catch (err) {
      dsYamlMsg("导入失败：" + String(err.message || err));
    } finally {
      DS_YAML.busy = false;
    }
  }

  /* ---------- v2.0 任务 12：发布/回滚对话框（版本库只读列表＋发布入账＋回滚载草稿） ---------- */

  const DS_PUB = { open: false, busy: false };

  function dsPubOpen() {
    const box = document.getElementById("ds-pub-dialog");
    if (!box) return;
    DS_PUB.open = true;
    dsBottomShowTab("publish"); // 任务 14（H34）：发布内嵌面板页签直开（nav.ds-bottom 常驻、零弹窗）
    const note = document.getElementById("ds-pub-note");
    if (note) note.focus();
    dsPubRefreshList(); // 打开即刷新版本列表
  }

  function dsPubClose() {
    DS_PUB.open = false;
    dsBottomHideTab("publish"); // 任务 14：收起发布页签（面板常驻 DOM 保留，不销毁）
  }

  function dsPubMsg(text) {
    dsStatusText("ds-pub-msg", text);
  }

  // 版本列表：GET /api/designer/designs → manifests（version/created/digest/parent/note/
  // operator），新版本在前；digest 取前 8 位；每行「回滚」按钮（data-ds-pub-ver=version）
  async function dsPubRefreshList() {
    const list = document.getElementById("ds-pub-list");
    if (!list) return;
    dsPubMsg("版本列表刷新中…");
    try {
      const versions = await getJSON("/api/designer/designs");
      const rows = (Array.isArray(versions) ? versions : []).slice().reverse(); // 升序存储 → 新→旧展示
      if (!rows.length) {
        list.innerHTML = '<div class="ds-bottom-note">暂无已发布版本</div>';
        dsPubMsg("暂无已发布版本");
        return;
      }
      list.innerHTML = rows.map(function (item) {
        const version = String(item.version || "");
        const digest = String(item.digest || "");
        return '<div class="ds-pub-row">' +
          "<b>v" + esc(version) + "</b>" +
          '<span class="ds-pub-meta">' + esc(String(item.created || "—")) + " · " +
          esc(digest.slice(0, 8) || "—") + "</span>" +
          '<span class="ds-pub-op">' + esc(String(item.operator || "")) + "</span>" +
          '<span class="ds-pub-note">' + esc(String(item.note || "")) + "</span>" +
          '<button type="button" data-ds-pub-ver="' + esc(version) + '">回滚</button>' +
          "</div>";
      }).join("");
      dsPubMsg("共 " + rows.length + " 个版本（新→旧）");
    } catch (err) {
      list.innerHTML = "";
      dsPubMsg("版本列表读取失败：" + String(err.message || err));
    }
  }

  // 发布：POST /api/designer/publish {dsl, note, operator} → manifest；后端发布成功
  // 即收口（任务 5.5：designer_publish_finalize——已入账草稿重构队列清账＋saved_rev
  // 对齐，dirty 归 False），前端只需拉取渲染态同步工作副本与未归档标记 → 刷新列表
  async function dsPubPublish() {
    if (DS_PUB.busy) return;
    dsSyncFromText(); // 文本框手改优先
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return dsPubMsg("先载入当前图再发布");
    const noteEl = document.getElementById("ds-pub-note");
    const opEl = document.getElementById("ds-pub-operator");
    DS_PUB.busy = true;
    dsPubMsg("发布中…");
    try {
      const res = await postJSON("/api/designer/publish", {
        dsl: dsl,
        note: String((noteEl && noteEl.value) || "").trim(),
        operator: String((opEl && opEl.value) || "").trim(),
      });
      const queue = (dsl.design && Array.isArray(dsl.design.refactors)) ? dsl.design.refactors.length : 0;
      await dsPullRender(); // 任务 5.5：服务端收口（清账＋归档）→ 渲染态/未归档标记同步
      const version = String((res && res.version) || "");
      designMsg("已发布 v" + version + " · 重构队列 " + queue + " 条已入账");
      dsPubMsg("已发布 v" + version + "（点版本行「回滚」可载入为草稿）");
      if (noteEl) noteEl.value = "";
      dsPubRefreshList();
    } catch (err) {
      dsPubMsg("发布失败：" + String(err.message || err));
    } finally {
      DS_PUB.busy = false;
    }
  }

  // 回滚：confirm「将回滚到版本 vX 并把该版本 DSL 载入为草稿（不自动挂载运行）」→
  // POST /api/designer/rollback {version} → 响应 {dsl, manifest}（按实际结构取 dsl）→
  // dsAdoptDesign（可撤销）→ 自动 dsValidate → designMsg「已回滚到版本 vX」
  async function dsPubRollback(version) {
    if (DS_PUB.busy) return;
    const ver = String(version || "");
    if (!ver) return;
    if (!window.confirm("将回滚到版本 v" + ver + " 并把该版本 DSL 载入为草稿（不自动挂载运行）？")) return;
    DS_PUB.busy = true;
    dsPubMsg("回滚中…");
    try {
      const res = await postJSON("/api/designer/rollback", { version: ver });
      const dsl = res && res.dsl;
      if (!dsl || typeof dsl !== "object") throw new Error("响应缺少 dsl");
      dsAdoptDesign(dsl, "已回滚到版本 v" + ver); // 深拷贝换装：压撤销栈→全量刷新→自动校验
      dsPubMsg("已回滚到版本 v" + ver + "（草稿已载入，未挂载运行）");
    } catch (err) {
      dsPubMsg("回滚失败：" + String(err.message || err));
    } finally {
      DS_PUB.busy = false;
    }
  }

  /* ---------- v3-7 任务 5（P5/H13）发布向导：六步状态机 DS_PUBWIZ（记录模式入口） ----------
     doc D:189-197：① 版本号 → ② 迁移检查 → ③ 门禁（四门逐项：校验/测试/生成
     一致性/删除检验——POST /{id}/gate-check dry-run；任一 block 红色阻断不可下
     一步，doc D:194 逐项定位）→ ④ 回滚点（GET /{id}/releases 清单；POST /{id}/
     rollback 回滚＋自动重新生成）→ ⑤ 发布说明（releaseMeta.note 草稿）→
     ⑥ 确认发布（POST /{id}/publish {releaseMeta:{note}}）→ 成功页三件：
     版本标签 v<version>／回滚点 releases/<version>.json／审计入口（切底部审计
     页签刷新时间线）；状态机线性 ±1 不可跳步（next/prev 唯一推进面）；
     publish 既有 GateBody 四门禁独立成立＝双保险（判据 1）。 */
  const DS_PUBWIZ = {
    open: false,
    step: 0, // 0-5 六步（doc D:192-193 序；线性 ±1 不可跳步）
    busy: false,
    record: null, // GET /{id} 全量记录缓存（含 breaking/status——步①②数据源）
    releases: null, // GET /{id}/releases 清单缓存（null=未拉取）
    gate: null, // 步③门禁报告（gate-check 应答；null=未跑；.passed 全过才可下一步）
    note: "", // 步⑤发布说明草稿（releaseMeta.note——推进前自 #ds-pubwiz-note 抢救）
    operator: "wizard", // 管线操作者（审计留痕；与 inspector/workbench 域可区分）
    published: null, // 步⑥成功页数据（{version}——null=未发布；发布后「下一步→完成」收口）
  };

  function dsPubWizMsg(text) {
    dsStatusText("ds-pubwiz-msg", text);
  }

  // 推进/重渲前抢救发布说明输入（textarea 销毁前——步⑤→⑥/回退不丢草稿）
  function dsPubWizNoteHarvest() {
    const noteEl = document.getElementById("ds-pubwiz-note");
    if (noteEl) DS_PUBWIZ.note = String(noteEl.value || "");
  }

  // 向导打开（记录横幅「发布向导」入口）：重置状态机 → 拉全量记录＋回滚点清单
  // （GET /{id} / GET /{id}/releases 只读）→ 步①；无记录（非记录模式）明确提示
  async function dsPubWizOpen() {
    const rec = DS_INSP.record;
    if (!rec || !rec.id) {
      designMsg("发布向导需先打开定义记录（记录模式：检查器 GET /api/definitions/{id}）");
      return;
    }
    DS_PUBWIZ.open = true;
    DS_PUBWIZ.step = 0;
    DS_PUBWIZ.busy = false;
    DS_PUBWIZ.record = null;
    DS_PUBWIZ.releases = null;
    DS_PUBWIZ.gate = null;
    DS_PUBWIZ.note = "";
    DS_PUBWIZ.published = null;
    dsBottomShowTab("pubwiz"); // 任务 14（H34）：发布向导内嵌面板页签直开（六步流保留）
    dsPubWizRender();
    try {
      DS_PUBWIZ.record = await getJSON("/api/definitions/" + encodeURIComponent(rec.id));
      DS_PUBWIZ.releases = await getJSON("/api/definitions/" + encodeURIComponent(rec.id) + "/releases");
    } catch (err) {
      dsPubWizMsg("记录/回滚点读取失败：" + String((err && err.message) || err));
    }
    dsPubWizRender();
  }

  function dsPubWizClose() {
    DS_PUBWIZ.open = false;
    dsBottomHideTab("pubwiz"); // 任务 14：收起发布向导页签（向导态保留，重开走状态机重置）
  }

  // 状态机推进唯一面：线性 ±1（|目标-当前|=1——跳步拒绝）＋门禁步全过才可向前
  // （gate.passed≠true 时 next 不可用——红色阻断不放行，doc D:194）；进步③自动
  // 首跑 gate-check（未跑过时）
  function dsPubWizGoto(step) {
    dsPubWizNoteHarvest();
    const target = num(step, -1);
    if (Math.abs(target - DS_PUBWIZ.step) !== 1) return; // 线性 ±1：不可跳步
    if (target > DS_PUBWIZ.step && DS_PUBWIZ.step === 2 &&
        (!DS_PUBWIZ.gate || !DS_PUBWIZ.gate.passed)) return; // 门禁未过不可下一步
    if (target < DS_PUBWIZ.step) DS_PUBWIZ.published = null; // 回退清成功页（重走须重新发布）
    DS_PUBWIZ.step = target;
    dsPubWizRender();
    if (DS_PUBWIZ.step === 2 && !DS_PUBWIZ.gate && !DS_PUBWIZ.busy) dsPubWizGateCheck();
  }

  // 步③门禁：POST /{id}/gate-check（四门逐项 dry-run——只读零写零审计预检；
  // 与 publish 既有 GateBody 四门禁独立成立＝双保险，判据 1）
  async function dsPubWizGateCheck() {
    const rec = DS_PUBWIZ.record || DS_INSP.record;
    if (!rec || !rec.id) return;
    if (DS_PUBWIZ.busy) return;
    DS_PUBWIZ.busy = true;
    dsPubWizMsg("门禁预检中…（四门 dry-run：校验/测试/生成一致性/删除检验）");
    try {
      const gate = await postJSON(
        "/api/definitions/" + encodeURIComponent(rec.id) + "/gate-check",
        { operator: DS_PUBWIZ.operator }
      );
      DS_PUBWIZ.gate = gate;
      dsPubWizMsg(gate.passed
        ? "四门全过：可下一步"
        : "门禁未过（红色阻断）：逐项定位见下——不可下一步");
    } catch (err) {
      dsPubWizMsg("门禁预检失败：" + String((err && err.message) || err));
    } finally {
      DS_PUBWIZ.busy = false;
      dsPubWizRender();
    }
  }

  // 步④回滚：POST /{id}/rollback {version}（后端成功即自动 regenerate——应答
  // regenerate.ok；失败如实回显）；完成即刷新全量记录＋清单＋记录模式横幅
  async function dsPubWizRollback(version) {
    const rec = DS_PUBWIZ.record || DS_INSP.record;
    if (!rec || !rec.id) return;
    const ver = String(version || "");
    if (!ver) return;
    if (!window.confirm("回滚到 v" + ver + "？（定义回退并自动重新生成——审计 rollback＋regenerate 两条；状态回 Generated 须重新测试后才可再发布）")) return;
    if (DS_PUBWIZ.busy) return;
    DS_PUBWIZ.busy = true;
    dsPubWizMsg("回滚中…");
    try {
      const res = await postJSON(
        "/api/definitions/" + encodeURIComponent(rec.id) + "/rollback",
        { version: ver, operator: DS_PUBWIZ.operator }
      );
      const regen = (res && res.regenerate) || {};
      if (!regen.ok) throw new Error("自动重新生成失败：" + String(regen.error || "—"));
      DS_PUBWIZ.gate = null; // 回滚后门禁报告失效（须重跑——测试门必 block 到重测）
      await dsPubWizRefreshData();
      dsPubWizMsg("已回滚到 v" + ver + "（自动重新生成完成）——回步③重跑门禁预检");
    } catch (err) {
      dsPubWizMsg("回滚失败：" + String((err && err.message) || err));
    } finally {
      DS_PUBWIZ.busy = false;
      dsPubWizRender();
    }
  }

  // 步⑥发布：POST /{id}/publish {releaseMeta:{note}}（既有 GateBody 四门禁独立
  // 拦截＝双保险；成功 → 成功页：版本标签/回滚点 releases/<version>.json/审计入口）
  async function dsPubWizPublish() {
    const rec = DS_PUBWIZ.record || DS_INSP.record;
    if (!rec || !rec.id) return;
    dsPubWizNoteHarvest();
    if (DS_PUBWIZ.busy) return;
    DS_PUBWIZ.busy = true;
    dsPubWizMsg("发布中…（既有 GateBody 四门禁独立校验）");
    try {
      const res = await postJSON(
        "/api/definitions/" + encodeURIComponent(rec.id) + "/publish",
        {
          operator: DS_PUBWIZ.operator,
          releaseMeta: { note: String(DS_PUBWIZ.note || "").trim() },
        }
      );
      const version = String((res && res.version) || (rec.version || ""));
      DS_PUBWIZ.published = { version: version };
      await dsPubWizRefreshData();
      dsPubWizMsg("已发布 v" + version + "（回滚点 releases/" + version + ".json）");
    } catch (err) {
      dsPubWizMsg("发布失败：" + String((err && err.message) || err));
    } finally {
      DS_PUBWIZ.busy = false;
      dsPubWizRender();
    }
  }

  // 发布/回滚后同步：全量记录＋回滚点清单＋记录模式横幅（dsInspOpenRecord
  // keepTab 重同步口径——横幅 status/rev 与向导一致）
  async function dsPubWizRefreshData() {
    const rec = DS_PUBWIZ.record || DS_INSP.record;
    if (!rec || !rec.id) return;
    DS_PUBWIZ.record = await getJSON("/api/definitions/" + encodeURIComponent(rec.id));
    DS_PUBWIZ.releases = await getJSON(
      "/api/definitions/" + encodeURIComponent(rec.id) + "/releases");
    await dsInspOpenRecord(rec.id, true);
  }

  // 成功页审计入口：关向导＋切底部审计页签刷新时间线（dsBottomSetTab 是 toggle
  // 语义——已激活时不重复切换防收起，直接重拉）
  function dsPubWizAuditOpen() {
    dsPubWizClose();
    if (DS_BOTTOM.tab !== "audit") dsBottomSetTab("audit");
    else dsBottomAuditRun();
    designMsg("审计时间线已刷新（发布留痕：publish/definition.changed）");
  }

  // 步骤条＋步骤体＋foot 按钮态重渲（门禁未过 next 禁用＝红色阻断不可推进）
  function dsPubWizRender() {
    const box = document.getElementById("ds-pub-wizard");
    if (!box || !DS_PUBWIZ.open) return;
    const rec = DS_PUBWIZ.record || DS_INSP.record || { id: "", status: "", version: "" };
    box.querySelectorAll("[data-ds-pubwiz-step]").forEach(function (node) {
      node.classList.toggle("on", num(node.dataset.dsPubwizStep, -1) === DS_PUBWIZ.step);
    });
    const body = document.getElementById("ds-pubwiz-body");
    if (body) body.innerHTML = dsPubWizBodyHtml(rec);
    const prevBtn = box.querySelector('[data-ds-pubwiz-act="prev"]');
    const nextBtn = box.querySelector('[data-ds-pubwiz-act="next"]');
    if (prevBtn) prevBtn.disabled = DS_PUBWIZ.step === 0 || DS_PUBWIZ.busy;
    if (nextBtn) { // 步⑥「下一步→完成」：发布成功前禁用（须先「确认发布」）
      nextBtn.textContent = DS_PUBWIZ.step === 5 ? "完成" : "下一步";
      if (DS_PUBWIZ.step === 5) nextBtn.disabled = !DS_PUBWIZ.published;
      else if (DS_PUBWIZ.step === 2) nextBtn.disabled = !DS_PUBWIZ.gate || !DS_PUBWIZ.gate.passed || DS_PUBWIZ.busy; // 门禁未过红色阻断（判据 4）
      else nextBtn.disabled = DS_PUBWIZ.busy;
    }
  }

  function dsPubWizBodyHtml(rec) {
    if (DS_PUBWIZ.step === 0) return dsPubWizStepVersionHtml(rec);
    if (DS_PUBWIZ.step === 1) return dsPubWizStepMigrationHtml(rec);
    if (DS_PUBWIZ.step === 2) return dsPubWizStepGateHtml(rec);
    if (DS_PUBWIZ.step === 3) return dsPubWizStepRollbackHtml(rec);
    if (DS_PUBWIZ.step === 4) return dsPubWizStepNoteHtml(rec);
    return dsPubWizStepConfirmHtml(rec);
  }

  // 步① 版本号：record.version 语义化确认（^\d+\.\d+\.\d+$）＋已发布同版本 409 预警
  function dsPubWizStepVersionHtml(rec) {
    const version = String(rec.version || "");
    const semverOk = /^\d+\.\d+\.\d+$/.test(version);
    const releases = Array.isArray(DS_PUBWIZ.releases) ? DS_PUBWIZ.releases : [];
    let html = '<div class="ds-pubwiz-row"><b>定义</b> ' + esc(rec.id || "") + "</div>" +
      '<div class="ds-pubwiz-row"><b>当前版本</b> <em class="ds-insp-badge">v' + esc(version) +
      '</em> <em class="ds-insp-badge">' + esc(rec.status || "") + "</em></div>";
    if (!semverOk) {
      html += '<div class="ds-pubwiz-blocked">版本号非语义化（^\d+\.\d+\.\d+$）：v' +
        esc(version) + "（发布将 400 拒绝——先在「身份页」修正 version）</div>";
    } else if (releases.indexOf(version) >= 0) {
      html += '<div class="ds-pubwiz-blocked">v' + esc(version) +
        " 已发布过（同版本再发布将 409 冲突）：先提升版本号（patch→minor→major）</div>";
    } else {
      html += '<div class="ds-bottom-note">版本号 v' + esc(version) +
        " 语义化合法且未发布过——可下一步。</div>";
    }
    return html;
  }

  // 步② 迁移检查：破坏性变更清单（record.breaking）＋迁移脚本建议（风险如实
  // 展示不锁步——破坏性变更应先经「迁移向导」写 write_migration 留痕）
  function dsPubWizStepMigrationHtml(rec) {
    const breaking = (rec && Array.isArray(rec.breaking)) ? rec.breaking : [];
    let html = '<div class="ds-pubwiz-row"><b>破坏性变更</b> ' + String(breaking.length) + " 项</div>";
    if (breaking.length) {
      html += breaking.slice(0, 5).map(function (item) {
        return '<div class="ds-pubwiz-blocked">⚠ ' + esc(String(item || "")) + "</div>";
      }).join("");
      html += '<div class="ds-bottom-note">破坏性变更非空：建议先经「迁移向导」写迁移脚本（write_migration 管线留痕）再发布。</div>';
    } else {
      html += '<div class="ds-bottom-note">零破坏性变更（对比已发布基线）——迁移检查通过。</div>';
    }
    return html;
  }

  // 步③ 门禁：四门逐项（校验/测试/生成一致性/删除检验）——pass 绿 ds-pubwiz-pass
  // ／block 红色阻断 ds-pubwiz-blocked＋原因＋定位（doc D:194 逐项定位）
  function dsPubWizStepGateHtml(rec) {
    const gate = DS_PUBWIZ.gate;
    let html = '<div class="ds-pubwiz-row"><b>四门预检</b>（dry-run 只读零审计）' +
      (gate ? (gate.passed
        ? '<em class="ds-insp-badge">全过</em>'
        : '<em class="ds-insp-badge">未过</em>') : "") + "</div>";
    if (!gate) {
      return html + '<div class="ds-bottom-note">门禁预检未跑——点「重跑预检」。</div>' +
        '<button type="button" data-ds-pubwiz-act="gate">重跑预检</button>';
    }
    html += (Array.isArray(gate.gates) ? gate.gates : []).map(function (item) {
      const passed = !!item.passed;
      const loc = String(item.location || "");
      return '<div class="' + (passed ? "ds-pubwiz-pass" : "ds-pubwiz-blocked") + '">' +
        (passed ? "✔" : "✖") + " " + esc(String(item.label || item.gate || "")) + "：" +
        esc(String(item.reason || "")) +
        (loc ? "（定位：<code>" + esc(loc) + "</code>）" : "") + "</div>";
    }).join("");
    if (!gate.passed) {
      html += '<div class="ds-pubwiz-blocked">门禁未过：红色阻断，逐项定位如上——不可下一步（doc D:194；publish 既有 GateBody 四门禁独立拦截＝双保险）。</div>';
    }
    return html + '<button type="button" data-ds-pubwiz-act="gate">重跑预检</button>';
  }

  // 步④ 回滚点：GET /{id}/releases 清单（新→旧；每行 releases/<version>.json＋
  // 「回滚」→ POST /{id}/rollback 成功自动重新生成）
  function dsPubWizStepRollbackHtml(rec) {
    const releases = DS_PUBWIZ.releases;
    if (releases === null) return '<div class="ds-bottom-note">回滚点清单读取中…</div>';
    if (!releases.length) {
      return '<div class="ds-bottom-note">暂无已发布版本（releases/ 空）——首次发布后此步可回滚。</div>';
    }
    return '<div class="ds-pubwiz-row"><b>回滚点</b> ' + String(releases.length) + " 个（新→旧）</div>" +
      releases.map(function (version) {
        return '<div class="ds-pubwiz-row"><em class="ds-insp-badge">v' + esc(version) +
          '</em> <code>releases/' + esc(version) + '.json</code>' +
          '<button type="button" data-ds-pubwiz-ver="' + esc(version) + '">回滚</button></div>';
      }).join("") +
      '<div class="ds-bottom-note">回滚＝定义回退到该版本并自动重新生成（审计 rollback＋regenerate 两条）；状态回 Generated 须重新测试后才可再发布。</div>';
  }

  // 步⑤ 发布说明：releaseMeta.note 草稿（textarea——推进前抢救不丢；随
  // releaseMeta 落 releases/<version>.json）
  function dsPubWizStepNoteHtml(rec) {
    return '<div class="ds-pubwiz-row"><b>发布说明</b>（releaseMeta.note，可空）</div>' +
      '<textarea id="ds-pubwiz-note" rows="3">' + esc(String(DS_PUBWIZ.note || "")) + "</textarea>" +
      '<div class="ds-bottom-note">操作者（审计留痕）：<code>' + esc(DS_PUBWIZ.operator) +
      "</code>；说明随 releaseMeta 落 releases/&lt;version&gt;.json。</div>";
  }

  // 步⑥ 确认发布：汇总（定义/版本/说明）→「确认发布」POST /{id}/publish；成功页
  // 三件：版本标签 v<version>／回滚点 releases/<version>.json／审计入口
  function dsPubWizStepConfirmHtml(rec) {
    if (DS_PUBWIZ.published) { // 成功页（doc D:196：版本标签/回滚点/审计入口）
      const pub = DS_PUBWIZ.published;
      return '<div class="ds-pubwiz-pass">✔ 已发布</div>' +
        '<div class="ds-pubwiz-row"><b>版本标签</b> <em class="ds-insp-badge">v' + esc(pub.version) + "</em></div>" +
        '<div class="ds-pubwiz-row"><b>回滚点</b> <code>releases/' + esc(pub.version) + '.json</code></div>' +
        '<button type="button" data-ds-pubwiz-act="audit">查看审计（发布留痕）</button>' +
        '<div class="ds-bottom-note">「完成」关闭向导；记录模式横幅已同步（status=Published）。</div>';
    }
    if (!(DS_PUBWIZ.gate && DS_PUBWIZ.gate.passed)) {
      return '<div class="ds-pubwiz-blocked">门禁未过（回步③重跑预检）——不可发布。</div>';
    }
    return '<div class="ds-pubwiz-row"><b>定义</b> ' + esc(rec.id || "") + "</div>" +
      '<div class="ds-pubwiz-row"><b>版本</b> <em class="ds-insp-badge">v' +
      esc(String(rec.version || "")) + '</em>（<em class="ds-insp-badge">' + esc(rec.status || "") + "</em>）</div>" +
      '<div class="ds-pubwiz-row"><b>发布说明</b> ' +
      esc(String(DS_PUBWIZ.note || "").trim() || "—") + "</div>" +
      '<button type="button" data-ds-pubwiz-act="publish">确认发布</button>' +
      '<div class="ds-bottom-note">发布走既有 GateBody 四门禁（Tested-only／semver／生成一致性／测试）＝双保险；成功即落 releases/&lt;version&gt;.json＋审计留痕。</div>';
  }

  /* ---------- v6.0 H11 生成面板：确定性产物对话框（同一定义同哈希；双目标） ---------- */

  const DS_GEN = { open: false, busy: false, artifact: null, bad: "" };

  function dsGenOpen() {
    const box = document.getElementById("ds-gen-dialog");
    if (!box) return;
    DS_GEN.open = true;
    dsBottomShowTab("gen"); // 任务 14（H34）：设计生成内嵌面板页签直开（零弹窗）
    const sel = document.getElementById("ds-gen-target");
    if (sel) sel.focus();
    dsGenMsg(DS_GEN.bad ? "上次比对未过（可重新生成或换目标）：" + DS_GEN.bad
      : (DS_GEN.artifact ? "上次产物仍在（可下载或重新生成）" : "选择目标后点「生成」"));
  }

  function dsGenClose() {
    DS_GEN.open = false;
    dsBottomHideTab("gen"); // 任务 14：收起设计生成页签（产物态保留）
  }

  function dsGenMsg(text) {
    dsStatusText("ds-gen-msg", text);
  }

  // // hash: 行值解析（任务 15 P2-16 MF-22：生成面板展示的哈希只能取
  // /api/designer/generate 响应文本中该行之值——后端计算、含 // hash: 行；
  // 前端禁自算任何摘要，这里只做纯字符串行提取）
  function dsGenHashLine(text) {
    const lines = String(text || "").split("\n");
    for (let i = 0; i < lines.length; i++) {
      if (lines[i].indexOf("// hash: ") === 0) return lines[i].slice(9).trim();
    }
    return "";
  }

  // 生成：POST /api/designer/generate {dsl, target}（目标二选一：headless-script 无 UI
  // 单文件脚本 / execution-plan 编译计划包）→ 成功记 DS_GEN.artifact、消息行显示
  // // hash: 行值前 16 位＋字节数（任务 15 MF-22：哈希只取响应，前端禁自算）、
  // 预览只读回填（超长截断，下载取全文）；失败原样错误
  async function dsGenRun() {
    if (DS_GEN.busy) return;
    dsSyncFromText(); // 文本框手改优先
    const dsl = OPS.designDsl;
    if (!dsl || typeof dsl !== "object") return dsGenMsg("先载入当前图再生成");
    const sel = document.getElementById("ds-gen-target");
    const target = String((sel && sel.value) || "headless-script");
    DS_GEN.busy = true;
    dsGenMsg("生成中…");
    try {
      const res = await postJSON("/api/designer/generate", { dsl: dsl, target: target });
      DS_GEN.artifact = res || null;
      DS_GEN.bad = ""; // 新产物重置比对红态（旧比对结论不跨产物）
      const genMsgEl = document.getElementById("ds-gen-msg");
      if (genMsgEl) genMsgEl.classList.remove("ds-msg-bad");
      const pre = document.getElementById("ds-gen-pre");
      const text = String((res && res.text) || "");
      if (pre) {
        pre.textContent = text.length > 20000
          ? text.slice(0, 20000) + "\n…（预览截断，全文以「下载」为准）"
          : text;
      }
      const saveBtn = document.querySelector("#ds-gen-dialog [data-ds-gen-act='save']");
      const verifyBtn = document.querySelector("#ds-gen-dialog [data-ds-gen-act='verify']");
      if (saveBtn) saveBtn.disabled = !DS_GEN.artifact;
      if (verifyBtn) verifyBtn.disabled = !DS_GEN.artifact;
      dsGenMsg("已生成 · hash " + dsGenHashLine(text).slice(0, 16) +
        " · " + ((res && res.bytes) || 0) + " 字节（同一定义同哈希）");
      dsStatusRefresh(); // 任务 7（P1-7）：生成哈希项随产物落定即取数（GET /api/status）
    } catch (err) {
      dsGenMsg("生成失败：" + String(err.message || err));
    } finally {
      DS_GEN.busy = false;
    }
  }

  // 比对（任务 15 P2-16 MF-22）：产物文本整文交后端核验（POST
  // /api/designer/verify-artifact——config.generate.verify_artifact 同一语义），前端零
  // 自算；不一致消息行标红（篡改末字节即红），红态随开面板提示与重新生成持续/重置
  async function dsGenVerify() {
    const art = DS_GEN.artifact;
    if (!art || !art.text) return dsGenMsg("尚未生成产物");
    const msgEl = document.getElementById("ds-gen-msg");
    dsGenMsg("比对中…");
    try {
      const res = await postJSON("/api/designer/verify-artifact", { text: art.text });
      if (res && res.ok) {
        DS_GEN.bad = "";
        if (msgEl) msgEl.classList.remove("ds-msg-bad");
        dsGenMsg("比对一致 · 头四行齐整且 // hash: 行与内容摘要相符");
      } else {
        DS_GEN.bad = String((res && res.reason) || "未知原因");
        if (msgEl) msgEl.classList.add("ds-msg-bad");
        dsGenMsg("比对不一致：" + DS_GEN.bad);
      }
    } catch (err) {
      DS_GEN.bad = String(err.message || err);
      if (msgEl) msgEl.classList.add("ds-msg-bad");
      dsGenMsg("比对失败：" + DS_GEN.bad);
    }
  }

  // 下载：DS_GEN.artifact 全文落 Blob → <name>-<target>.<json|py>（a[download] 点击流）
  function dsGenSave() {
    const art = DS_GEN.artifact;
    if (!art || !art.text) return dsGenMsg("尚未生成产物");
    const ext = art.target === "execution-plan" ? "json" : "py";
    const safeName = String(art.name || "design").replace(/[\\/:*?"<>|\s]+/g, "_");
    const blob = new Blob([art.text], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = safeName + "-" + art.target + "." + ext;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    dsGenMsg("已下载 " + a.download + "（hash " + dsGenHashLine(art.text).slice(0, 16) + "）");
  }

  /* ---------- 任务 9（P1-9）迁移向导：三栏 旧 schema → 迁移脚本 → 新 schema（MF-11）
       ＋ 回放测试（POST /api/designer/migration-trial 快照重放实测两次应用验幂等，A19；
       纯试算不落盘，fn-expr 先例）＋ 应用迁移（迁移脚本走 POST /api/definitions/{id}/
       migrations 生命周期管线落库＋A19 审计；PATCH 推进记录 version/state.schema）。
       入口＝记录模式横幅「迁移向导」（绑 DS_INSP.record 真实定义记录：version/
       state.schema/state.sample 预填——编辑真实记录非装饰）；非法 JSON/版本实时标红
       （doc D :133），Esc 链序同生成对话框 ---------- */

  const DS_MIG = { open: false, busy: false };

  // 三 JSON 框 kind → 元素 id（steps 脚本 / schema 新 schema / snap 快照样本）
  const DS_MIG_FIELDS = { steps: "ds-mig-steps", schema: "ds-mig-new", snap: "ds-mig-snap" };

  function dsMigMsg(text) {
    dsStatusText("ds-mig-msg", text);
  }

  function dsMigErrSpan(kind) {
    return document.querySelector('#ds-mig-dialog [data-ds-mig-err="' + kind + '"]');
  }

  // state.schema 规范化：缺省→null；字符串→JSON.parse（失败原样文本）；对象→原样
  function dsMigSchemaValue(state) {
    const raw = state ? state.schema : null;
    if (raw === null || raw === undefined || raw === "") return null;
    if (typeof raw === "string") {
      try {
        return JSON.parse(raw);
      } catch (err) {
        return raw; // 非 JSON 自由文本：原样展示（validate_body_definition 允许）
      }
    }
    return raw;
  }

  function dsMigPretty(value) {
    try {
      return JSON.stringify(value, null, 2);
    } catch (err) {
      return String(value);
    }
  }

  // 目标版本建议：现行 X.Y.Z → (X+1).0.0（破坏性变更升主版本口径，doc A11）
  function dsMigSuggestTo(version) {
    const m = /^(\d+)\.(\d+)\.(\d+)$/.exec(String(version || "").trim());
    return m ? (Number(m[1]) + 1) + ".0.0" : "";
  }

  // 实时校验（doc D :133 非法立即标红）：data-ds-mig-json 三框 JSON.parse 失败→
  // .ds-mig-bad＋错误行；#ds-mig-to 非空且非语义化（^\d+.\d+.\d+$）→标红（空＝未填不标）
  function dsMigCheckField(el) {
    if (!el) return;
    const kind = String(el.dataset.dsMigJson || "");
    if (kind) {
      let errText = "";
      try {
        JSON.parse(String(el.value || ""));
      } catch (err) {
        errText = "JSON 语法错误：" + String(err.message || err);
      }
      el.classList.toggle("ds-mig-bad", Boolean(errText));
      const span = dsMigErrSpan(kind);
      if (span) span.textContent = errText;
      return;
    }
    if (el.id === "ds-mig-to") {
      const value = String(el.value || "").trim();
      const bad = Boolean(value) && !/^\d+\.\d+\.\d+$/.test(value);
      el.classList.toggle("ds-mig-bad", bad);
      const span = dsMigErrSpan("to");
      if (span) span.textContent = bad ? "版本须语义化 X.Y.Z（数字.数字.数字）" : "";
    }
  }

  // 读取并校验一框 → {ok, value}（非法→红标补标后 ok:false——粘贴/程序填值未经
  // input 事件的兜底）
  function dsMigReadJson(kind) {
    const el = document.getElementById(DS_MIG_FIELDS[kind] || "");
    if (!el) return { ok: false, value: null };
    dsMigCheckField(el);
    try {
      return { ok: true, value: JSON.parse(String(el.value || "")) };
    } catch (err) {
      return { ok: false, value: null };
    }
  }

  function dsMigClearMarks() {
    ["steps", "schema", "snap", "to"].forEach(function (kind) {
      const span = dsMigErrSpan(kind);
      if (span) span.textContent = "";
    });
    ["ds-mig-steps", "ds-mig-new", "ds-mig-snap", "ds-mig-to"].forEach(function (id) {
      const el = document.getElementById(id);
      if (el) el.classList.remove("ds-mig-bad");
    });
    dsMigMsg("");
  }

  // 开向导：预填现行记录（from=version；旧 schema=state.schema 只读；新 schema＝
  // 旧 schema 起编；steps 空；快照样本=state.sample 缺省 {}；to=升主版本建议）
  function dsMigOpen() {
    const rec = DS_INSP.record;
    if (!rec) {
      designMsg("迁移向导需先打开定义记录（库面板点定义行进入记录模式）");
      return;
    }
    const box = document.getElementById("ds-mig-dialog");
    if (!box) return;
    const defn = rec.definition || {};
    const state = (defn.state && typeof defn.state === "object" &&
      !Array.isArray(defn.state)) ? defn.state : {};
    const schemaText = dsMigPretty(dsMigSchemaValue(state));
    const set = function (id, text) {
      const el = document.getElementById(id);
      if (el) el.value = text;
    };
    const text = function (id, value) {
      const el = document.getElementById(id);
      if (el) el.textContent = value;
    };
    text("ds-mig-id", rec.id);
    text("ds-mig-from", rec.version || "—");
    set("ds-mig-old", schemaText);
    set("ds-mig-steps", "[]");
    set("ds-mig-new", schemaText);
    set("ds-mig-snap", dsMigPretty(state.sample !== undefined ? state.sample : {}));
    set("ds-mig-to", dsMigSuggestTo(rec.version));
    const resultEl = document.getElementById("ds-mig-result");
    if (resultEl) {
      resultEl.textContent =
        "尚未回放：编写迁移脚本后点「回放测试」（快照重放验证迁移幂等）";
    }
    dsMigClearMarks();
    DS_MIG.open = true;
    box.classList.remove("hidden");
    const stepsEl = document.getElementById("ds-mig-steps");
    if (stepsEl) stepsEl.focus();
  }

  function dsMigClose() {
    DS_MIG.open = false;
    DS_MIG.busy = false;
    const box = document.getElementById("ds-mig-dialog");
    if (box) box.classList.add("hidden");
  }

  // 回放测试：POST /api/designer/migration-trial {steps, snapshot}——快照重放实测
  // 两次应用比对验幂等（服务端 config/migration.migration_trial 纯试算，不落盘）；
  // 结果区渲染 通过/幂等/前后对照（失败含 validation/apply 阶段与步序，如实回显）
  async function dsMigReplay() {
    if (DS_MIG.busy) return;
    const steps = dsMigReadJson("steps");
    const snap = dsMigReadJson("snap");
    if (!steps.ok) { dsMigMsg("迁移脚本 JSON 非法，先修正红标"); return; }
    if (!snap.ok) { dsMigMsg("快照样本 JSON 非法，先修正红标"); return; }
    DS_MIG.busy = true;
    dsMigMsg("回放中…");
    try {
      const res = await postJSON("/api/designer/migration-trial", {
        steps: steps.value,
        snapshot: snap.value,
      });
      const resultEl = document.getElementById("ds-mig-result");
      if (!res || res.ok !== true) {
        const stage = res && res.stage ? "（" + res.stage + " 阶段）" : "";
        const step = (res && typeof res.step === "number") ? "步骤 " + res.step + "：" : "";
        if (resultEl) {
          resultEl.textContent = "回放失败" + stage + "：" + step +
            String((res && res.error) || "未知错误");
        }
        dsMigMsg("回放失败（详见结果区）");
        return;
      }
      if (resultEl) {
        resultEl.textContent =
          "回放通过 · " + (res.idempotent ? "幂等 ✓（两次应用结果一致）"
            : "⚠ 幂等失败（两次应用结果不一致）") + "\n" +
          "步数 " + res.steps + " · 变更字段 " + JSON.stringify(res.changed || []) + "\n" +
          "── 前后对照 ──\n" +
          "前（快照）：\n" + dsMigPretty(res.before) + "\n" +
          "后（第一轮应用）：\n" + dsMigPretty(res.after) + "\n" +
          "第二轮应用：\n" + dsMigPretty(res.after_twice);
      }
      dsMigMsg(res.idempotent ? "回放通过：迁移幂等" : "⚠ 幂等失败：请检查迁移脚本");
    } catch (err) {
      dsMigMsg("回放请求失败：" + String(err.message || err));
    } finally {
      DS_MIG.busy = false;
    }
  }

  // 应用迁移（两步非原子，申报）：①迁移脚本走生命周期管线落库（from 绑现行记录
  // 版本，防漂移脚本）；②PATCH 记录 version=to/state.schema=新 schema（乐观锁）。
  // 正序失败残留＝孤儿脚本（无害：has_migration 按 to 后缀查询，重试覆盖写）；
  // 反序失败残留＝记录已推进而迁移脚本缺（门禁②可拒发布）——重于前者，故正序。
  async function dsMigApply() {
    if (DS_MIG.busy) return;
    const rec = DS_INSP.record;
    if (!rec) { dsMigMsg("记录已关闭，请重新打开定义记录"); return; }
    const steps = dsMigReadJson("steps");
    const schema = dsMigReadJson("schema");
    if (!steps.ok) { dsMigMsg("迁移脚本 JSON 非法，先修正红标"); return; }
    if (!schema.ok) { dsMigMsg("新 schema JSON 非法，先修正红标"); return; }
    const toEl = document.getElementById("ds-mig-to");
    dsMigCheckField(toEl);
    const to = String((toEl && toEl.value) || "").trim();
    if (!to) {
      dsMigMsg("目标版本未填（语义化 X.Y.Z；升主版本建议 " + dsMigSuggestTo(rec.version) + "）");
      return;
    }
    if (to === rec.version) { dsMigMsg("目标版本与现行版本相同：" + to); return; }
    if (!window.confirm("将写入迁移脚本 " + rec.version + " → " + to +
      "（生命周期管线落库＋审计）并把记录推进到新版本/新 schema？")) return;
    DS_MIG.busy = true;
    dsMigMsg("应用中（写入迁移脚本…）");
    try {
      // ① 迁移脚本落库：POST /api/definitions/{id}/migrations ≡ kind=write_migration
      await postJSON("/api/definitions/" + encodeURIComponent(rec.id) + "/migrations", {
        from: rec.version,
        to: to,
        steps: steps.value,
        operator: "inspector",
      });
      // ② 记录推进：state 顶层键整键覆盖前现行合并（保留 sample 等兄弟键），
      //    schema 置为新 schema（registry update_definition 顶层键替换语义）
      const defn = rec.definition || {};
      const state = (defn.state && typeof defn.state === "object" &&
        !Array.isArray(defn.state)) ? defn.state : {};
      const newState = {};
      Object.keys(state).forEach(function (key) { newState[key] = state[key]; });
      newState.schema = schema.value;
      dsMigMsg("迁移脚本已落库，推进记录版本…");
      const res = await fetch("/api/definitions/" + encodeURIComponent(rec.id), {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          patch: { version: to, state: newState },
          expectedVersion: rec.rev,
          operator: "inspector",
        }),
      });
      const data = await res.json().catch(function () { return null; });
      if (res.status === 200 && data && data.ok) {
        dsMigClose();
        await dsInspOpenRecord(rec.id, true); // 重同步记录（新 rev/新版本）
        dsLibDefsRefresh();
        designMsg("已应用迁移 " + rec.version + " → " + to + "（迁移脚本＋新 schema 已落库）");
        return;
      }
      if (res.status === 409) { // 乐观锁冲突：重同步最新记录，向导保留供重试
        dsMigMsg("版本冲突（他端已并发修改）——已重同步记录，请基于新版本重试（迁移脚本已落库，重试覆盖写）");
        await dsInspOpenRecord(rec.id, true);
        return;
      }
      dsMigMsg("记录推进失败：" + String((data && data.error) || ("HTTP " + res.status)) +
        "（迁移脚本已落库，可重试）");
    } catch (err) {
      dsMigMsg("应用迁移失败：" + String(err.message || err));
    } finally {
      DS_MIG.busy = false;
    }
  }

  /* ---------- 任务 10（P1-10）测试面板 H10：doc D :299「测试分层显示；一键跑；
       失败详情含输入/期望/实际/diff」。八层表（GET /api/test/panel layers——契约/
       快照/属性/模块/集成/回放/生成一致性/删除检验，任务 20 交付删除检验执行面
       ——runnable=true，union_task=20 交付出处保留机器可读）＋定义选择（GET
       /api/definitions records，优先复用资源库缓存）＋一键跑（POST
       /api/definitions/{id}/test——sys.lifecycle 两段式：tester 体只读跑八层套件
       →registry 体写回 results.json；HTTP 200 即写回成功，套件失败照实列 failures
       不算请求失败）＋任务 20 同场第 8 行（POST /api/definitions/{id}/
       deletion-check——真删真恢复零回归门，报告入「删除检验」行）＋失败详情
       四项（suites[].failures[] 逐行 输入/期望/实际/diff，config.testing.
       FAILURE_FIELDS 同源）；Esc 独立分支先于四对话框链（链序探锚不破） ---------- */

  const DS_TEST = { open: false, busy: false, panel: null, defs: null, defId: "" };

  function dsTestMsg(text) {
    dsStatusText("ds-test-msg", text);
  }

  function dsTestOpen() {
    const box = document.getElementById("ds-test-dialog");
    if (!box) return;
    DS_TEST.open = true;
    dsBottomShowTab("testpanel"); // 任务 14（H34）：测试面板内嵌页签直开（八层表零弹窗）
    dsTestLoad();
  }

  function dsTestClose() {
    DS_TEST.open = false;
    DS_TEST.busy = false;
    dsBottomHideTab("testpanel"); // 任务 14：收起测试面板页签（面板态保留）
  }

  // 面板取数：八层表＋套件词汇表（/api/test/panel）＋定义下拉（/api/definitions；
  // 资源库缓存非空即复用免二次拉取——下拉仅列 id，测试态以跑测回包为准）
  async function dsTestLoad() {
    try {
      DS_TEST.panel = await getJSON("/api/test/panel");
    } catch (err) {
      DS_TEST.panel = null;
      dsTestMsg("面板取数失败：" + String((err && err.message) || err));
      return;
    }
    dsTestRenderLayers();
    if (DS_LIB.defs && Array.isArray(DS_LIB.defs.records)) {
      DS_TEST.defs = DS_LIB.defs;
      dsTestRenderDefs();
    } else {
      try {
        DS_TEST.defs = await getJSON("/api/definitions");
      } catch (err) {
        DS_TEST.defs = { count: 0, records: [] };
      }
      dsTestRenderDefs();
    }
    dsTestMsg("选定义后点「一键跑」（run_tests 两段式：tester 跑→registry 写回）");
  }

  // 八层表渲染：层名＋内容＋徽标（runnable=true →「可跑」，含删除检验层——
  // 任务 20 交付执行面；非可跑层回落「任务 N」徽标，union_task 保留出处）
  function dsTestRenderLayers() {
    const box = document.getElementById("ds-test-layers");
    if (!box) return;
    const layers = (DS_TEST.panel && Array.isArray(DS_TEST.panel.layers)) ? DS_TEST.panel.layers : [];
    let html = "";
    layers.forEach(function (layer) {
      const item = (layer && typeof layer === "object") ? layer : {};
      const runnable = item.runnable === true;
      const stamp = runnable ? "可跑" : "任务 " + num(item.union_task, 0);
      html += '<div class="ds-test-layer' + (runnable ? "" : " ds-test-layer-pending") + '">' +
        "<b>" + esc(String(item.name || item.id || "")) + "</b>" +
        '<span class="ds-test-layer-desc">' + esc(String(item.content || "")) + "</span>" +
        '<span class="ds-test-layer-stamp">' + esc(stamp) + "</span></div>";
    });
    box.innerHTML = html || '<div class="ds-test-hint">八层表为空（面板取数异常）</div>';
  }

  // 定义下拉渲染：records → option（id · status · rev）；保留已选 id
  function dsTestRenderDefs() {
    const sel = document.getElementById("ds-test-defs");
    if (!sel) return;
    const rows = (DS_TEST.defs && Array.isArray(DS_TEST.defs.records)) ? DS_TEST.defs.records : [];
    const current = DS_TEST.defId || String(sel.value || "");
    let html = "";
    rows.forEach(function (row) {
      const id = String((row && row.id) || "");
      html += '<option value="' + esc(id) + '">' + esc(id + " · " + String((row && row.status) || "") +
        " · rev " + num(row && row.rev, 0)) + "</option>";
    });
    sel.innerHTML = html || '<option value="">（定义库为空：先在库面板新建定义）</option>';
    if (current && rows.some(function (row) { return String((row && row.id) || "") === current; })) {
      sel.value = current;
    }
    DS_TEST.defId = String(sel.value || "");
  }

  // 一键跑：POST /api/definitions/{id}/test（≡ kind=run_tests；两段式写回）。
  // 成功（HTTP 200）即写回成功——testResults.passed False 时如实提示门禁拦截。
  // 任务 20（P2-21 删除检验）同场第 8 行：POST /{id}/deletion-check（真删
  // X→其余仍生成/测试→恢复——零回归门；检验完成即 200，passed 在报告体内，
  // 镜像 /test 状态约定；X 已归档等拒绝→postJSON 抛错入错误行如实呈现）
  async function dsTestRun() {
    if (DS_TEST.busy) return;
    const sel = document.getElementById("ds-test-defs");
    const id = String((sel && sel.value) || "");
    if (!id) { dsTestMsg("先选择定义（定义库为空时先在库面板新建）"); return; }
    DS_TEST.busy = true;
    DS_TEST.defId = id;
    dsTestMsg("测试运行中……");
    try {
      const res = await postJSON("/api/definitions/" + encodeURIComponent(id) + "/test",
        { operator: "tester" });
      const record = (res && res.record) ? res.record : null;
      let deletion = null;
      try {
        const del = await postJSON("/api/definitions/" + encodeURIComponent(id) +
          "/deletion-check", { operator: "tester" });
        deletion = (del && del.result) ? del.result : null;
      } catch (delErr) {
        deletion = { passed: false, error: String((delErr && delErr.message) || delErr) };
      }
      dsTestRenderResults(record ? record.testResults : null, deletion);
      const delOk = !!(deletion && deletion.passed);
      if (record && record.testResults && record.testResults.passed && delOk) {
        dsTestMsg("八层通过（状态 " + String(record.status || "") + "，发布门禁输入已更新）");
      } else {
        dsTestMsg("有失败层（详见下方失败详情；状态 " + String((record && record.status) || "") +
          "，发布被门禁拦截）");
      }
      dsStatusRefresh(); // 状态栏测试项取数（GET /api/status）
      dsLibDefsRefresh(); // 定义库索引失效重拉（status/rev 随写回刷新）
    } catch (err) {
      dsTestMsg("测试请求失败：" + String((err && err.message) || err));
    } finally {
      DS_TEST.busy = false;
    }
  }

  // 结果区渲染：总括行＋逐套件 ✓/✗ 行（失败行带套件级 error）；失败套件展开
  // failures 逐行四项（输入/期望/实际/diff——H10:299；缺项如实留 —）；任务 20
  // 套件行后第 8 行「删除检验」（真删 X→其余仍生成/测试→恢复，沿 ✓/✗ 渲染）
  function dsTestRenderResults(results, deletion) {
    const box = document.getElementById("ds-test-results");
    if (!box) return;
    if (!results || typeof results !== "object") {
      box.innerHTML = '<div class="ds-test-hint">尚无结果：选定义后点「一键跑」</div>';
      return;
    }
    const suites = (results.suites && typeof results.suites === "object") ? results.suites : {};
    const counts = (results.counts && typeof results.counts === "object") ? results.counts : {};
    const total = num(counts.passed, 0) + num(counts.failed, 0);
    let html = '<div class="ds-test-summary">' +
      (results.passed ? "✓ 全部通过" : "✗ 存在失败") +
      " · 套件 " + num(counts.passed, 0) + "/" + total + " 通过</div>";
    Object.keys(suites).forEach(function (name) {
      const suite = suites[name] || {};
      const failures = Array.isArray(suite.failures) ? suite.failures : [];
      html += '<div class="ds-test-suite' + (suite.passed ? " ok" : " bad") + '">' +
        (suite.passed ? "✓ " : "✗ ") + esc(String(name)) +
        (suite.passed ? "" : ' <span class="ds-test-suite-err">' + esc(String(suite.error || "")) + "</span>") +
        "</div>";
      failures.forEach(function (failure, index) {
        const item = (failure && typeof failure === "object") ? failure : {};
        html += '<div class="ds-test-failure">' +
          '<span class="ds-test-failure-no">#' + (index + 1) + "</span>" +
          '<span class="ds-test-failure-item"><i>输入</i>' + esc(dsTestText(item.input)) + "</span>" +
          '<span class="ds-test-failure-item"><i>期望</i>' + esc(dsTestText(item.expected)) + "</span>" +
          '<span class="ds-test-failure-item"><i>实际</i>' + esc(dsTestText(item.actual)) + "</span>" +
          '<span class="ds-test-failure-item"><i>diff</i>' + esc(dsTestText(item.diff)) + "</span>" +
          "</div>";
      });
    });
    // 任务 20 第 8 行：删除检验报告（run_deletion_check——检验完成即报告，
    // passed 在体内；失败文案＝error 或「回归 M/N 项」；deletion 缺省跳行——
    // 旧调用点与空库如实不渲染，不造占位假数据）
    if (deletion && typeof deletion === "object") {
      const delCounts = (deletion.counts && typeof deletion.counts === "object") ? deletion.counts : {};
      const delErr = String(deletion.error ||
        ("回归 " + num(delCounts.regressed, 0) + "/" + num(delCounts.checked, 0) + " 项"));
      html += '<div class="ds-test-suite' + (deletion.passed ? " ok" : " bad") + '">' +
        (deletion.passed ? "✓ " : "✗ ") + "删除检验" +
        (deletion.passed ? "" : ' <span class="ds-test-suite-err">' + esc(delErr) + "</span>") +
        "</div>";
    }
    box.innerHTML = html;
  }

  // 失败详情字段文本化：对象/数组 → 紧凑 JSON，空值 → —（四格恒渲染）
  function dsTestText(value) {
    if (value === null || value === undefined || value === "") return "—";
    if (typeof value === "object") {
      try { return JSON.stringify(value); } catch (err) { return String(value); }
    }
    return String(value);
  }

  /* ---------- 任务 11（P1-11）审查视图 H12:301 / §3.10:179-187：三栏数据面（定义 diff
       字段级可评论 / 生成 diff 产物哈希只读 / 风险标记四类高亮——state 迁移/流契约变更/
       定时变更/模块开关变更）＋测试结果同屏（H12:301「测试分层显示」）＋操作行四决策
       （§3.10:185 批准/拒绝/要求修改/指派）。写路径唯一：POST /api/definitions/{id}/review
       →sys.lifecycle→registry→store.review_definition（落记录留痕 rev+1；批准≠发布，
       不改六态）；operator 固定 reviewer（单机审查口径）；@通知/变更集/锁定不在本任务；
       阶段条·审查 / Esc（画布与容器两路径）关闭 ---------- */
  const DS_REVIEW = { open: false, busy: false, defId: "", diff: null, record: null };

  function dsReviewOpen() {
    const box = document.getElementById("ds-review-dialog");
    if (!box) return;
    dsBottomShowTab("review"); // 任务 14（H34）：审查视图内嵌页签直开（三栏数据面零弹窗）
    DS_REVIEW.open = true;
    dsReviewLoad();
  }

  function dsReviewClose() {
    dsBottomHideTab("review"); // 任务 14：收起审查页签（审查态保留）
    DS_REVIEW.open = false;
  }

  function dsReviewMsg(text) {
    const span = document.getElementById("ds-review-msg");
    if (span) span.textContent = String(text || "");
  }

  // 取数：定义下拉（/api/definitions；DS_LIB 缓存复用同 dsTestLoad）→ 选中定义 diff＋记录
  async function dsReviewLoad() {
    let defs;
    if (DS_LIB.defs && Array.isArray(DS_LIB.defs.records)) {
      defs = DS_LIB.defs;
    } else {
      try {
        defs = await getJSON("/api/definitions");
      } catch (err) {
        defs = { count: 0, records: [] };
      }
    }
    const rows = (defs && Array.isArray(defs.records)) ? defs.records : [];
    const sel = document.getElementById("ds-review-defs");
    if (sel) {
      let html = "";
      rows.forEach(function (row) {
        const id = String((row && row.id) || "");
        html += '<option value="' + esc(id) + '">' + esc(id + " · " + String((row && row.status) || "") +
          " · rev " + num(row && row.rev, 0)) + "</option>";
      });
      sel.innerHTML = html || '<option value="">（定义库为空：先在库面板新建定义）</option>';
      if (DS_REVIEW.defId && rows.some(function (row) { return String((row && row.id) || "") === DS_REVIEW.defId; })) {
        sel.value = DS_REVIEW.defId;
      }
      DS_REVIEW.defId = String(sel.value || "");
    }
    if (!DS_REVIEW.defId) {
      dsReviewMsg("定义库为空：先在库面板新建定义");
      return;
    }
    dsReviewLoadDef();
  }

  // 选中定义取数：diff（GET /api/definitions/{id}/diff）＋现行记录（GET /api/definitions/{id}）
  async function dsReviewLoadDef() {
    if (!DS_REVIEW.defId) return;
    dsReviewMsg("取数中…（diff ＋现行记录）");
    let diff, record;
    try {
      const fetched = await Promise.all([
        getJSON("/api/definitions/" + encodeURIComponent(DS_REVIEW.defId) + "/diff"),
        getJSON("/api/definitions/" + encodeURIComponent(DS_REVIEW.defId)),
      ]);
      diff = fetched[0];
      record = fetched[1];
    } catch (err) {
      dsReviewMsg("取数失败：" + String((err && err.message) || err));
      return;
    }
    DS_REVIEW.diff = diff;
    DS_REVIEW.record = record;
    dsReviewRender();
  }

  function dsReviewKindBadge(kind) { // diff 徽标（三栏同色语义：added/removed/changed）
    const key = String(kind || "");
    const text = key === "added" ? "新增" : key === "removed" ? "删除" : "变更";
    return '<span class="ds-review-badge ' + esc(key) + '">' + text + "</span>";
  }

  function dsReviewRender() { // 三栏＋测试＋历史（数据缺失如实空态，不摆设）
    const diff = (DS_REVIEW.diff && typeof DS_REVIEW.diff === "object") ? DS_REVIEW.diff : {};
    const record = (DS_REVIEW.record && typeof DS_REVIEW.record === "object") ? DS_REVIEW.record : {};
    const base = (diff.base && typeof diff.base === "object") ? diff.base : null;
    const head = (diff.head && typeof diff.head === "object") ? diff.head : {};
    const headSpan = document.getElementById("ds-review-head");
    if (headSpan) {
      headSpan.textContent = "rev " + num(head.rev, 0) + " · " + String(head.version || "") +
        " · " + String(head.status || "") +
        (base ? " · base rev " + num(base.rev, 0) : " · base —（首修订，对空基线）");
    }
    const defdiffBox = document.getElementById("ds-review-defdiff");
    if (defdiffBox) defdiffBox.innerHTML = dsReviewDefdiffHtml(diff);
    const artifactsBox = document.getElementById("ds-review-artifacts");
    if (artifactsBox) artifactsBox.innerHTML = dsReviewArtifactsHtml(diff);
    const risksBox = document.getElementById("ds-review-risks");
    if (risksBox) risksBox.innerHTML = dsReviewRisksHtml(diff);
    const testsBox = document.getElementById("ds-review-tests");
    if (testsBox) testsBox.innerHTML = dsReviewTestsHtml(record);
    const historyBox = document.getElementById("ds-review-history");
    if (historyBox) historyBox.innerHTML = dsReviewHistoryHtml(record);
    dsReviewMsg("");
  }

  // 第一栏·定义 diff（字段级，可评论——批注走操作行 §3.10:185）
  function dsReviewDefdiffHtml(diff) {
    const fields = Array.isArray(diff.fields) ? diff.fields : [];
    let html = "<b>定义 diff</b><span>字段级（" + fields.length + " 项）</span>";
    if (!fields.length) html += '<div class="ds-review-empty">（无字段变更）</div>';
    fields.forEach(function (field) {
      const item = (field && typeof field === "object") ? field : {};
      html += '<div class="ds-review-row">' + dsReviewKindBadge(item.kind) +
        "<b>" + esc(String(item.field || "")) + "</b>" +
        (item.kind === "added" ? "" : '<span class="ds-review-old">' + esc(dsBottomDiffValueText(item.base)) + "</span>") +
        (item.kind === "removed" ? "" : '<span class="ds-review-new">' + esc(dsBottomDiffValueText(item.head)) + "</span>") +
        "</div>";
    });
    return html;
  }

  // 第二栏·生成 diff（产物哈希/字节数，只读）
  function dsReviewArtifactsHtml(diff) {
    const artifacts = Array.isArray(diff.artifacts) ? diff.artifacts : [];
    let html = "<b>生成 diff</b><span>产物哈希（" + artifacts.length + " 项，只读）</span>";
    if (!artifacts.length) html += '<div class="ds-review-empty">（无产物变更——首修订或未生成）</div>';
    artifacts.forEach(function (entry) {
      const item = (entry && typeof entry === "object") ? entry : {};
      const digest = (item.head && typeof item.head === "object") ? item.head : (item.base || {});
      html += '<div class="ds-review-row">' + dsReviewKindBadge(item.kind) +
        "<b>" + esc(String(item.target || "")) + "</b>" +
        '<span class="ds-review-new">sha256 ' + esc(String(digest.sha256 || "").slice(0, 16)) + "…</span>" +
        '<span class="ds-review-old">' + num(digest.bytes, 0) + " B</span></div>";
    });
    return html;
  }

  // 第三栏·风险标记（四类高亮：§3.10:181 state 迁移/流契约变更/定时变更/模块开关变更）
  function dsReviewRisksHtml(diff) {
    const risks = Array.isArray(diff.risks) ? diff.risks : [];
    const breaking = Array.isArray(diff.breaking) ? diff.breaking : [];
    let html = "<b>风险标记</b><span>四类（" + risks.length + " 项）</span>";
    if (!risks.length && !breaking.length) {
      html += '<div class="ds-review-empty">（无风险标记——首修订或纯非破坏变更）</div>';
    }
    risks.forEach(function (risk) {
      const item = (risk && typeof risk === "object") ? risk : {};
      html += '<div class="ds-review-risk"><b>⚠ ' + esc(String(item.kind || "")) + "</b>" +
        '<span>' + esc(String(item.detail || "")) + "</span></div>";
    });
    breaking.forEach(function (item) {
      const entry = (item && typeof item === "object") ? item : {};
      html += '<div class="ds-review-risk"><b>⚠ 破坏性</b><span>' +
        esc(String(entry.kind || entry.reason || "")) +
        (entry.detail ? " · " + esc(String(entry.detail)) : "") + "</span></div>";
    });
    return html;
  }

  // 测试结果同屏（H12:301「测试分层显示」；复用底部测试页渲染字段口径）
  function dsReviewTestsHtml(record) {
    const results = record && record.testResults;
    if (!results || typeof results !== "object") {
      return '<b>测试结果</b><span>同屏（H12:301）</span><div class="ds-review-empty">尚无测试结果（跑测走阶段条·测试）</div>';
    }
    const suites = (results.suites && typeof results.suites === "object") ? results.suites : {};
    const counts = (results.counts && typeof results.counts === "object") ? results.counts : {};
    const total = num(counts.passed, 0) + num(counts.failed, 0);
    let html = "<b>测试结果</b><span>同屏（H12:301）· <b>" + (results.passed ? "✓ 全部通过" : "✗ 存在失败") +
      "</b> · 套件 " + num(counts.passed, 0) + "/" + total + "</span>";
    Object.keys(suites).forEach(function (name) {
      const suite = suites[name] || {};
      html += '<div class="ds-review-row"><b>' + (suite.passed ? "✓" : "✗") + " " + esc(String(name)) + "</b>" +
        (suite.passed ? "" : '<span class="ds-review-old">' + esc(String(suite.error || "")) + "</span>") + "</div>";
    });
    return html;
  }

  // 审查留痕（record.review 最新＋reviews 历史——落记录只读回显）
  function dsReviewHistoryHtml(record) {
    const review = (record && record.review && typeof record.review === "object") ? record.review : null;
    const reviews = Array.isArray(record && record.reviews) ? record.reviews : [];
    let html = "<b>审查留痕</b><span>最新：" +
      (review
        ? esc(String(review.decision || "")) + " · 操作者 " + esc(String(review.operator || "—")) +
          (review.assignee ? " · 指派 " + esc(String(review.assignee)) : "") +
          " · rev " + num(review.rev, 0)
        : "尚未审查") + "（历史 " + reviews.length + " 条）</span>";
    reviews.slice().reverse().forEach(function (rec) {
      const entry = (rec && typeof rec === "object") ? rec : {};
      html += '<div class="ds-review-row"><b>' + esc(String(entry.decision || "")) + "</b>" +
        "<span>操作者 " + esc(String(entry.operator || "—")) + "</span>" +
        (entry.assignee ? "<span>指派 " + esc(String(entry.assignee)) + "</span>" : "") +
        (entry.comment ? "<span>批注 " + esc(String(entry.comment)) + "</span>" : "") +
        "<span>rev " + num(entry.rev, 0) + "</span></div>";
    });
    return html;
  }

  // 四决策（§3.10:185）：POST /api/definitions/{id}/review——批准/拒绝/要求修改/指派；
  // 指派须填对象（后端 DefinitionValidationError→400 如实提示）；成功后刷新三栏与留痕
  async function dsReviewRun(decision) {
    if (DS_REVIEW.busy) return;
    decision = String(decision || "");
    const id = DS_REVIEW.defId;
    if (!id) { dsReviewMsg("先选择定义（定义库为空时先在库面板新建）"); return; }
    const commentEl = document.getElementById("ds-review-comment");
    const assigneeEl = document.getElementById("ds-review-assignee");
    const payload = {
      decision: decision,
      comment: String((commentEl && commentEl.value) || ""),
      operator: "reviewer", // 单机审查口径：操作者固定（§3.10:185 留痕字段）
    };
    const assignee = String((assigneeEl && assigneeEl.value) || "").trim();
    if (decision === "assign") payload.assignee = assignee;
    DS_REVIEW.busy = true;
    dsReviewMsg("审查提交中…（" + decision + "）");
    try {
      const res = await postJSON("/api/definitions/" + encodeURIComponent(id) + "/review", payload);
      dsReviewMsg("已落记录（rev " + num(res && res.rev, 0) + "，留痕 rev+1；批准≠发布——发布走阶段条·发布）");
      if (commentEl) commentEl.value = "";
      if (assigneeEl) assigneeEl.value = "";
      dsLibDefsRefresh(); // 定义库索引失效重拉（rev 随审查递增）
      await dsReviewLoadDef(); // 三栏＋留痕刷新（diff base 指针随 rev 前移）
    } catch (err) {
      dsReviewMsg("审查失败：" + String((err && err.message) || err) + "（指派须填对象）");
    } finally {
      DS_REVIEW.busy = false;
    }
  }

  // 任务 3（v3-7 P3/H33）：审查「转任务」——批注非空先入协作批注池
  // （source_comment_id 关联），再建协作任务（source=review）；操作者固定
  // reviewer（单机审查口径，§3.10:185 同源）；协作页签开着即刷新。
  async function dsReviewToTask() {
    if (DS_REVIEW.busy) return;
    const id = DS_REVIEW.defId;
    if (!id) { dsReviewMsg("先选择定义（定义库为空时先在库面板新建）"); return; }
    const commentEl = document.getElementById("ds-review-comment");
    const comment = String((commentEl && commentEl.value) || "").trim();
    DS_REVIEW.busy = true;
    dsReviewMsg("转任务提交中…（POST /api/collab/tasks）");
    try {
      let sourceCommentId = "";
      if (comment) { // 批注先落协作批注，任务经 source_comment_id 关联（评论→任务溯源）
        const res = await postJSON("/api/collab/comments", { id: id, text: comment, operator: "reviewer" });
        sourceCommentId = String((res && res.comment_id) || "");
      }
      const payload = {
        def_id: id,
        title: comment || "跟进定义 " + id, // 无批注兜底标题
        source: "review",
        operator: "reviewer",
      };
      if (sourceCommentId) payload.source_comment_id = sourceCommentId;
      const res = await postJSON("/api/collab/tasks", payload);
      dsReviewMsg("已转任务 " + String((res && res.task_id) || "") + "（协作页签跟踪：指派→推进）");
      if (commentEl) commentEl.value = "";
      if (DS_BOTTOM.tab === "collab") dsBottomCollabRun();
    } catch (err) {
      dsReviewMsg("转任务失败：" + String((err && err.message) || err));
    } finally {
      DS_REVIEW.busy = false;
    }
  }

  /* ---------- 任务 12（P1-12 AI 面板，doc D §3.14:213-223 / H17:306）：DS_AI——
       左栏常驻可折叠（折叠仅收窄；面板常驻不卸载）。诚实口径：本系统无 LLM——
       无自由文本自然语言输入框（不伪造理解；面板为确定性结构化工具面，任务报告
       披露）。白名单 11 工具（doc C §7.1:267-278；GET /api/ai/tools 枚举＋调用
       计数）chips＋下拉同源；工具参数模板预填（表单驱动）；运行＝POST
       /api/ai/tools/{name}（raw fetch——404/409/400 错误体如实呈现：白名单外
       名字 404＝五禁①无第 12 工具）。提案回执 → 建议卡片浮层（#ds-ai-suggest：
       理由 rationale/影响范围 definitionDiff 摘要/风险标记；一键采纳/拒绝/
       查看详情）：采纳＝人经 PATCH /api/definitions/{id}（adopt.body——
       expectedVersion=baseRev 乐观锁 §7.3③；operator=ai_gateway 审计留痕
       §7.3⑨）→成功后审查视图联动 dsReviewOpen（人只审 diff 与结果）；
       拒绝＝弃案（清卡零写）。 ---------- */

  const DS_AI = { bound: false, busy: false, tools: [], view: null, proposal: null, folded: false };

  // 十一工具参数模板（选中即预填；键名与 doc C §7.1:267-278 签名逐字一致）
  const DS_AI_TEMPLATES = {
    readDefinition: { id: "" },
    searchDefinitions: { query: "" },
    proposeDefinition: { action: "update", id: "", patch: {}, rationale: "理由（必填，随提案留痕）" },
    validateDefinition: { id: "" },
    testDefinition: { id: "", suites: null },
    generatePreview: { id: "", targets: [] },
    diffDefinitions: { a: "", b: "" },
    explainProblem: { problemId: "" },
    suggestFix: { problemId: "" },
    createTestCase: { id: "", case: { name: "", input: {}, expected: {} } },
    proposeMigration: { id: "", from: "", to: "" },
  };

  function dsAiMsg(text) {
    const span = document.getElementById("ds-ai-msg");
    if (span) span.textContent = String(text || "");
  }

  // 白名单枚举（GET /api/ai/tools：count 恒 11＋调用计数）——chips/下拉/计数同源
  async function dsAiLoad() {
    let view;
    try {
      view = await getJSON("/api/ai/tools");
    } catch (err) {
      dsAiMsg("白名单拉取失败：" + String((err && err.message) || err));
      return;
    }
    DS_AI.view = view;
    DS_AI.tools = Array.isArray(view.tools) ? view.tools.map(String) : [];
    const countEl = document.getElementById("ds-ai-count");
    if (countEl) {
      countEl.textContent = num(view.count, 0) + " 工具 · 调用 " +
        num(view.calls && view.calls.tool_calls, 0) + " · 提案 " +
        num(view.calls && view.calls.proposals, 0);
    }
    const chips = document.getElementById("ds-ai-tools");
    if (chips) {
      chips.innerHTML = DS_AI.tools.map(function (tool) {
        return '<button type="button" class="ds-ai-chip" data-ds-ai-tool="' + esc(tool) +
          '" title="选中工具并预填参数模板（doc C §7.1 白名单）">' + esc(tool) + "</button>";
      }).join("");
    }
    const sel = document.getElementById("ds-ai-tool");
    if (sel) {
      const keep = String(sel.value || "");
      sel.innerHTML = DS_AI.tools.map(function (tool) {
        return '<option value="' + esc(tool) + '">' + esc(tool) + "</option>";
      }).join("");
      if (DS_AI.tools.indexOf(keep) >= 0) sel.value = keep;
      dsAiSyncTemplate();
    }
  }

  // 工具切换 → 参数模板预填（结构化表单口径；白名单签名逐字）
  function dsAiSyncTemplate() {
    const sel = document.getElementById("ds-ai-tool");
    const box = document.getElementById("ds-ai-payload");
    if (!sel || !box) return;
    const chips = document.getElementById("ds-ai-tools");
    if (chips) {
      Array.prototype.forEach.call(chips.children, function (chip) {
        chip.classList.toggle("on", chip.getAttribute("data-ds-ai-tool") === sel.value);
      });
    }
    const template = DS_AI_TEMPLATES[sel.value];
    if (template === undefined) return;
    box.value = JSON.stringify(template, null, 2);
    dsAiMsg("");
  }

  // 运行工具：POST /api/ai/tools/{name}（白名单外名字后端 404——前端不拦截，
  // 错误体如实呈现；调用计数随之刷新）
  async function dsAiRun() {
    if (DS_AI.busy) return;
    const sel = document.getElementById("ds-ai-tool");
    const box = document.getElementById("ds-ai-payload");
    const name = String((sel && sel.value) || "");
    if (!name) { dsAiMsg("先选择工具"); return; }
    let payload = {};
    const raw = String((box && box.value) || "").trim();
    if (raw) {
      try {
        payload = JSON.parse(raw);
      } catch (err) {
        dsAiMsg("参数不是合法 JSON：" + String((err && err.message) || err));
        return;
      }
      if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
        dsAiMsg("参数必须是 JSON 对象 {}");
        return;
      }
    }
    DS_AI.busy = true;
    dsAiMsg("运行中…（" + name + "）");
    try {
      const res = await fetch("/api/ai/tools/" + encodeURIComponent(name), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ payload: payload, operator: "ai_gateway" }),
      });
      const data = await res.json().catch(function () { return null; });
      if (res.status === 200 && data && data.ok) {
        DS_AI.proposal = null;
        dsAiRenderResult(data);
        dsAiMsg("已回执（" + name + "）");
        dsAiLoad(); // 调用计数刷新（chips 不重建选择）
        return;
      }
      const message = String((data && data.error) || ("HTTP " + res.status));
      dsAiMsg("工具失败：" + message +
        (res.status === 404 ? "（白名单外即无第 12 工具——五禁①）" : ""));
    } catch (err) {
      dsAiMsg("请求失败：" + String((err && err.message) || err));
    } finally {
      DS_AI.busy = false;
    }
  }

  // 工具回执渲染：proposeDefinition → 修改报告四项（§7.2:293）＋建议卡片浮层；
  // 其余工具 → 结果 JSON 只读回显（结构化，非自由文本）
  function dsAiRenderResult(data) {
    const box = document.getElementById("ds-ai-report");
    if (!box) return;
    const result = (data && typeof data.result === "object" && data.result) ? data.result : {};
    if (data.tool === "proposeDefinition") {
      DS_AI.proposal = result;
      box.innerHTML = dsAiReportHtml(result);
      dsAiSuggestShow(result);
      return;
    }
    DS_AI.proposal = null;
    dsAiSuggestHide();
    box.innerHTML = '<div class="ds-ai-empty">回执（' + esc(String(data.tool || "")) +
      "；operator " + esc(String(data.operator || "ai_gateway")) + "）：</div>" +
      '<pre style="margin:4px 0 0;white-space:pre-wrap;">' +
      esc(JSON.stringify(result, null, 2)) + "</pre>";
  }

  // 修改报告四项（doc C §7.2:293）：定义 diff＋生成 diff＋测试结果＋风险标记
  function dsAiReportHtml(proposal) {
    const report = (proposal && proposal.report && typeof proposal.report === "object") ? proposal.report : {};
    const fields = Array.isArray(report.definitionDiff) ? report.definitionDiff : [];
    const generation = Array.isArray(report.generationDiff) ? report.generationDiff : [];
    const risks = Array.isArray(report.risks) ? report.risks : [];
    const tests = (report.testResults && typeof report.testResults === "object") ? report.testResults : null;
    const schemaErrors = Array.isArray(proposal.schemaErrors) ? proposal.schemaErrors : [];
    let html = '<b>修改报告（doc C §7.2:293 四项）</b>' +
      '<div class="ds-ai-row"><span>提案 ' + esc(String(proposal.action || "")) + " · " +
      esc(String(proposal.id || "")) + " · baseRev " + num(proposal.baseRev, 0) +
      " · applied " + esc(String(proposal.applied)) + "（不落盘）</span></div>";
    html += '<div class="ds-ai-row"><b>① 定义 diff</b><span>（' + fields.length + " 项）</span></div>";
    if (!fields.length) html += '<div class="ds-ai-empty">（无字段变更）</div>';
    fields.forEach(function (item) {
      const entry = (item && typeof item === "object") ? item : {};
      html += '<div class="ds-ai-row"><span>' + esc(String(entry.kind || "")) + "</span><b>" +
        esc(String(entry.field || "")) + "</b>" +
        (entry.kind === "added" ? "" : '<span class="ds-ai-old">' + esc(JSON.stringify(entry.base)) + "</span>") +
        (entry.kind === "removed" ? "" : '<span class="ds-ai-new">' + esc(JSON.stringify(entry.head)) + "</span>") +
        "</div>";
    });
    html += '<div class="ds-ai-row"><b>② 生成 diff</b><span>（' + generation.length +
      " 项，纯算零落盘）</span></div>";
    if (!generation.length) {
      html += '<div class="ds-ai-empty">（' + esc(String(proposal.generationNote || "无生成比对")) + "）</div>";
    }
    generation.forEach(function (item) {
      const entry = (item && typeof item === "object") ? item : {};
      const head = (entry.head && typeof entry.head === "object") ? entry.head : {};
      html += '<div class="ds-ai-row"><b>' + esc(String(entry.target || entry.kind || "")) + "</b>" +
        '<span class="ds-ai-new">sha256 ' + esc(String(head.sha256 || "").slice(0, 12)) + "…</span>" +
        "<span>" + num(head.bytes, 0) + " B</span></div>";
    });
    html += '<div class="ds-ai-row"><b>③ 测试结果</b><span>（提案不重跑——§7.3⑥ 门禁仍走 testDefinition）</span></div>';
    if (tests && typeof tests === "object" && (tests.counts || tests.suites)) {
      const counts = (tests.counts && typeof tests.counts === "object") ? tests.counts : {};
      html += '<div class="ds-ai-row"><b>' + (tests.passed ? "✓ 基线通过" : "✗ 基线存在失败") +
        "</b><span>套件 " + num(counts.passed, 0) + "/" +
        (num(counts.passed, 0) + num(counts.failed, 0)) + "</span></div>";
    } else {
      html += '<div class="ds-ai-empty">（尚无基线测试结果）</div>';
    }
    html += '<div class="ds-ai-row"><b>④ 风险标记</b><span>（' + risks.length + " 项，§7.3⑦）</span></div>";
    if (!risks.length) html += '<div class="ds-ai-empty">（无风险标记——纯非破坏变更）</div>';
    risks.forEach(function (risk) {
      const entry = (risk && typeof risk === "object") ? risk : {};
      html += '<div class="ds-ai-risk">⚠ ' + esc(String(entry.kind || entry.reason || "")) +
        (entry.detail ? " · " + esc(String(entry.detail)) : "") + "</div>";
    });
    if (schemaErrors.length) {
      html += '<div class="ds-ai-row"><b>schema 预检</b><span>（' + schemaErrors.length + " 项未过，采纳前须修正）</span></div>";
      schemaErrors.forEach(function (err) {
        html += '<div class="ds-ai-risk">✗ ' + esc(String(err)) + "</div>";
      });
    }
    return html;
  }

  // 建议卡片浮层（H17:306 画布浮层）：理由/影响范围/风险标记＋采纳/拒绝/查看详情
  function dsAiSuggestShow(proposal) {
    const card = document.getElementById("ds-ai-suggest");
    if (!card) return;
    const fields = (proposal.report && Array.isArray(proposal.report.definitionDiff))
      ? proposal.report.definitionDiff : [];
    const risks = (proposal.report && Array.isArray(proposal.report.risks))
      ? proposal.report.risks : [];
    const schemaErrors = Array.isArray(proposal.schemaErrors) ? proposal.schemaErrors : [];
    let html = '<div class="ds-ai-sug-head">AI 建议：proposeDefinition ' +
      esc(String(proposal.action || "")) + " · " + esc(String(proposal.id || "")) + "</div>";
    html += '<div class="ds-ai-sug-meta">baseRev ' + num(proposal.baseRev, 0) +
      " · applied " + esc(String(proposal.applied)) + "（提案不落盘）</div>";
    html += '<div class="ds-ai-sug-row"><b>理由：</b>' + esc(String(proposal.rationale || "")) + "</div>";
    html += '<div class="ds-ai-sug-row"><b>影响范围：</b>定义 diff ' + fields.length + " 项</div>";
    if (!risks.length) html += '<div class="ds-ai-sug-row">风险标记：无</div>';
    risks.forEach(function (risk) {
      const entry = (risk && typeof risk === "object") ? risk : {};
      html += '<div class="ds-ai-sug-risk">⚠ ' + esc(String(entry.kind || entry.reason || "")) +
        (entry.detail ? " · " + esc(String(entry.detail)) : "") + "</div>";
    });
    if (schemaErrors.length) {
      html += '<div class="ds-ai-sug-risk">✗ schema 预检未过 ' + schemaErrors.length +
        " 项（修正后方可采纳）</div>";
    }
    const adoptable = proposal.adopt && typeof proposal.adopt === "object" && !schemaErrors.length;
    html += '<div class="ds-ai-sug-btns">' +
      (adoptable
        ? '<button type="button" class="ds-ai-sug-adopt" data-ds-ai-adopt="1" title="PATCH /api/definitions/{id}（expectedVersion=baseRev 乐观锁；operator=ai_gateway 审计留痕）→审查视图联动">采纳</button>'
        : "") +
      '<button type="button" class="ds-ai-sug-reject" data-ds-ai-reject="1">拒绝</button>' +
      '<button type="button" class="ds-ai-sug-detail" data-ds-ai-detail="1" title="审查视图：人只审 diff 与结果（doc D §3.14 审查联动）">查看详情</button>' +
      "</div>";
    card.innerHTML = html;
    card.classList.remove("hidden");
  }

  function dsAiSuggestHide() {
    const card = document.getElementById("ds-ai-suggest");
    if (card) {
      card.classList.add("hidden");
      card.innerHTML = "";
    }
  }

  // 采纳：人经唯一写路径 PATCH /api/definitions/{id}（adopt.body；乐观锁＋审计
  // operator=ai_gateway）→成功后审查视图联动（人只审 diff 与结果）；拒绝：弃案零写
  async function dsAiAdopt() {
    const proposal = DS_AI.proposal;
    if (!proposal || !proposal.adopt || DS_AI.busy) return;
    const adopt = proposal.adopt;
    const id = String(proposal.id || "");
    if (!id) return;
    DS_AI.busy = true;
    dsAiMsg("采纳提交中…（PATCH " + id + "）");
    try {
      const res = await fetch("/api/definitions/" + encodeURIComponent(id), {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(adopt.body),
      });
      const data = await res.json().catch(function () { return null; });
      if (res.status === 200 && data && data.ok && data.record) {
        dsAiMsg("已采纳：rev " + num(data.rev, 0) + "（operator=ai_gateway 审计留痕；批准≠发布）");
        dsAiSuggestHide();
        DS_AI.proposal = null;
        dsLibDefsRefresh(); // 定义库索引失效重拉（rev 随采纳递增）
        dsReviewOpen(); // 审查联动：人只审 diff 与结果（doc D §3.14）
        return;
      }
      const message = String((data && data.error) || ("HTTP " + res.status));
      dsAiMsg("采纳失败：" + message +
        (res.status === 409 ? "（版本冲突：他端已并发修改，重跑提案取新 baseRev）" : ""));
    } catch (err) {
      dsAiMsg("请求失败：" + String((err && err.message) || err));
    } finally {
      DS_AI.busy = false;
    }
  }

  function dsAiReject() {
    if (!DS_AI.proposal) return;
    DS_AI.proposal = null;
    dsAiSuggestHide();
    dsAiMsg("已拒绝（弃案零写——原记录不动）");
  }

  function dsAiDetail() {
    const proposal = DS_AI.proposal;
    dsReviewOpen(); // 审查视图（diff 三栏＋测试＋留痕）；有提案时先选同一定义
    if (proposal && proposal.id && DS_REVIEW) {
      DS_REVIEW.defId = String(proposal.id);
      const sel = document.getElementById("ds-review-defs");
      if (sel) sel.value = DS_REVIEW.defId;
      dsReviewLoadDef();
    }
  }

  // 折叠：.ds-main.ds-ai-folded（24px 竖轨；面板常驻不卸载，仅收窄——H22 口径）
  function dsAiFold() {
    DS_AI.folded = !DS_AI.folded;
    const main = document.querySelector(".ds-main");
    const btn = document.getElementById("ds-ai-fold");
    if (main) main.classList.toggle("ds-ai-folded", DS_AI.folded);
    if (btn) btn.textContent = DS_AI.folded ? "展开" : "折叠";
  }

  // 绑定（幂等）：chips 委托＋下拉/运行/折叠＋建议卡片采纳/拒绝/详情委托
  function dsAiBind() {
    if (DS_AI.bound) return;
    DS_AI.bound = true;
    const chips = document.getElementById("ds-ai-tools");
    if (chips) {
      chips.addEventListener("click", function (event) {
        const chip = event.target.closest("[data-ds-ai-tool]");
        if (!chip) return;
        const sel = document.getElementById("ds-ai-tool");
        if (sel) sel.value = String(chip.getAttribute("data-ds-ai-tool") || "");
        dsAiSyncTemplate();
      });
    }
    const sel = document.getElementById("ds-ai-tool");
    if (sel) sel.addEventListener("change", dsAiSyncTemplate);
    const run = document.getElementById("ds-ai-run");
    if (run) run.addEventListener("click", dsAiRun);
    const fold = document.getElementById("ds-ai-fold");
    if (fold) fold.addEventListener("click", dsAiFold);
    const card = document.getElementById("ds-ai-suggest");
    if (card) {
      card.addEventListener("click", function (event) {
        if (event.target.closest("[data-ds-ai-adopt]")) dsAiAdopt();
        else if (event.target.closest("[data-ds-ai-reject]")) dsAiReject();
        else if (event.target.closest("[data-ds-ai-detail]")) dsAiDetail();
      });
    }
  }

  // 两对话框事件绑定（幂等）：关闭/导出/导入/发布/回滚/刷新＋容器 Esc（输入框聚焦路径；
  // 画布/顶栏焦点路径走模块 keydown 的对话框 Esc 分支，链序先于命令面板 Esc）
  const DS_DIALOGS = { bound: false };

  function dsBindDialogs() {
    if (DS_DIALOGS.bound) return;
    const yamlBox = document.getElementById("ds-yaml-dialog");
    const pubBox = document.getElementById("ds-pub-dialog");
    const genBox = document.getElementById("ds-gen-dialog");
    const migBox = document.getElementById("ds-mig-dialog");
    if (!yamlBox || !pubBox) return;
    DS_DIALOGS.bound = true;
    yamlBox.addEventListener("click", function (event) {
      if (event.target.closest("[data-ds-yaml-close]")) {
        dsYamlClose();
        return;
      }
      const act = event.target.closest("[data-ds-yaml-act]");
      if (!act) return;
      const mode = String(act.dataset.dsYamlAct || "");
      if (mode === "to") dsYamlExport();
      else if (mode === "from") dsYamlImport();
    });
    yamlBox.addEventListener("keydown", function (event) { // 文本域聚焦路径 Esc 关对话框
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      dsYamlClose();
    });
    pubBox.addEventListener("click", function (event) {
      if (event.target.closest("[data-ds-pub-close]")) {
        dsPubClose();
        return;
      }
      const verBtn = event.target.closest("[data-ds-pub-ver]");
      if (verBtn) {
        dsPubRollback(String(verBtn.dataset.dsPubVer || ""));
        return;
      }
      const act = event.target.closest("[data-ds-pub-act]");
      if (!act) return;
      const mode = String(act.dataset.dsPubAct || "");
      if (mode === "publish") dsPubPublish();
      else if (mode === "refresh") dsPubRefreshList();
    });
    pubBox.addEventListener("keydown", function (event) { // 输入框聚焦路径 Esc 关对话框
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      dsPubClose();
    });
    const pubwizBox = document.getElementById("ds-pub-wizard");
    if (pubwizBox) { // v3-7 任务 5（P5/H13）：发布向导（六步；关闭/上一步/下一步/门禁重跑/发布/审计/回滚行）
      pubwizBox.addEventListener("click", function (event) {
        if (event.target.closest("[data-ds-pubwiz-close]")) {
          dsPubWizClose();
          return;
        }
        const verBtn = event.target.closest("[data-ds-pubwiz-ver]");
        if (verBtn) {
          dsPubWizRollback(String(verBtn.dataset.dsPubwizVer || ""));
          return;
        }
        const act = event.target.closest("[data-ds-pubwiz-act]");
        if (!act) return;
        const mode = String(act.dataset.dsPubwizAct || "");
        if (mode === "prev") dsPubWizGoto(DS_PUBWIZ.step - 1);
        else if (mode === "next") {
          if (DS_PUBWIZ.step === 5) { // 步⑥「下一步→完成」：发布成功后收口（成功前禁用）
            if (DS_PUBWIZ.published) dsPubWizClose();
            return;
          }
          dsPubWizGoto(DS_PUBWIZ.step + 1);
        } else if (mode === "gate") dsPubWizGateCheck();
        else if (mode === "publish") dsPubWizPublish();
        else if (mode === "audit") dsPubWizAuditOpen();
      });
      pubwizBox.addEventListener("keydown", function (event) { // textarea 聚焦路径 Esc 关向导
        if (event.key !== "Escape") return;
        event.preventDefault();
        event.stopPropagation();
        dsPubWizClose();
      });
    }
    if (genBox) { // v6.0 H11：生成对话框（关闭/生成/下载＋容器 Esc）
      genBox.addEventListener("click", function (event) {
        if (event.target.closest("[data-ds-gen-close]")) {
          dsGenClose();
          return;
        }
        const act = event.target.closest("[data-ds-gen-act]");
        if (!act) return;
        const mode = String(act.dataset.dsGenAct || "");
        if (mode === "run") dsGenRun();
        else if (mode === "save") dsGenSave();
        else if (mode === "verify") dsGenVerify(); // 任务 15（P2-16 MF-22）：比对核验
      });
      genBox.addEventListener("keydown", function (event) { // 下拉框聚焦路径 Esc 关对话框
        if (event.key !== "Escape") return;
        event.preventDefault();
        event.stopPropagation();
        dsGenClose();
      });
    }
    if (migBox) { // 任务 9（P1-9）：迁移向导（关闭/回放/应用＋容器 Esc＋实时标红）
      migBox.addEventListener("click", function (event) {
        if (event.target.closest("[data-ds-mig-close]")) {
          dsMigClose();
          return;
        }
        const act = event.target.closest("[data-ds-mig-act]");
        if (!act) return;
        const mode = String(act.dataset.dsMigAct || "");
        if (mode === "replay") dsMigReplay();
        else if (mode === "apply") dsMigApply();
      });
      migBox.addEventListener("input", function (event) { // 实时校验（doc D :133 非法立即标红）
        dsMigCheckField(event.target);
      });
      migBox.addEventListener("keydown", function (event) { // 文本域/输入框聚焦路径 Esc 关对话框
        if (event.key !== "Escape") return;
        event.preventDefault();
        event.stopPropagation();
        dsMigClose();
      });
    }
    const testBox = document.getElementById("ds-test-dialog");
    if (testBox) { // 任务 10 H10：测试面板（关闭/一键跑/切定义＋容器 Esc）
      testBox.addEventListener("click", function (event) {
        if (event.target.closest("[data-ds-test-close]")) {
          dsTestClose();
          return;
        }
        if (event.target.closest("[data-ds-test-run]")) dsTestRun();
      });
      testBox.addEventListener("change", function (event) { // 切定义即清结果区（旧结果与新选不匹配）
        if (event.target && event.target.id === "ds-test-defs") {
          DS_TEST.defId = String(event.target.value || "");
          dsTestRenderResults(null);
        }
      });
      testBox.addEventListener("keydown", function (event) { // 下拉聚焦路径 Esc 关面板
        if (event.key !== "Escape") return;
        event.preventDefault();
        event.stopPropagation();
        dsTestClose();
      });
    }
    const reviewBox = document.getElementById("ds-review-dialog");
    if (reviewBox) { // 任务 11 H12/§3.10：审查视图（关闭/四决策/切定义＋容器 Esc）
      reviewBox.addEventListener("click", function (event) {
        if (event.target.closest("[data-ds-review-close]")) {
          dsReviewClose();
          return;
        }
        const act = event.target.closest("[data-ds-review-act]");
        if (act) dsReviewRun(String(act.dataset.dsReviewAct || ""));
        const toTask = event.target.closest("[data-ds-review-task]"); // 任务 3（H33）：审查批注→协作任务
        if (toTask) dsReviewToTask();
      });
      reviewBox.addEventListener("change", function (event) { // 切定义即重拉三栏＋留痕
        if (event.target && event.target.id === "ds-review-defs") {
          DS_REVIEW.defId = String(event.target.value || "");
          dsReviewLoadDef();
        }
      });
      reviewBox.addEventListener("keydown", function (event) { // 输入框聚焦路径 Esc 关视图
        if (event.key !== "Escape") return;
        event.preventDefault();
        event.stopPropagation();
        dsReviewClose();
      });
    }
  }

  /* ---------- 绑定（幂等；#ds-bottom-body 静态容器事件委托，重渲染无需重绑） ---------- */

  function dsBindBottom() {
    if (DS_BOTTOM.bound) return;
    DS_BOTTOM.bound = true;
    const body = document.getElementById("ds-bottom-body");
    if (body) {
      body.addEventListener("click", function (event) {
        const auditJump = event.target.closest("[data-ds-audit-jump]");
        if (auditJump) { // v3-7 任务 6（H15）：审计条目三类跳转（doc D:204 定义版本/生成产物/快照）
          const jact = String(auditJump.dataset.dsAuditJump);
          if (jact === "definition") dsAuditJumpDefinition(String(auditJump.dataset.dsDefId || ""));
          else if (jact === "artifact") dsAuditJumpArtifact(String(auditJump.dataset.dsDefId || ""));
          else if (jact === "snapshot") dsAuditJumpSnapshot(String(auditJump.dataset.dsSnap || ""));
          return;
        }
        const issueRow = event.target.closest("[data-ds-issue-body]");
        if (issueRow) {
          dsFocusBody(String(issueRow.dataset.dsIssueBody)); // 问题行点击 → 画布定位
          const pathWrap = issueRow.closest("[data-ds-issue-path]"); // H32 判据 5：path 挂 dsIssuePathWrap 外包装层
          dsMarkFieldError(String((pathWrap && pathWrap.dataset.dsIssuePath) || "")); // 字段级路径 → 检查器字段标红
          return;
        }
        const head = event.target.closest("[data-ds-compile-head]");
        if (head) { // 六表折叠展开：类切换（表 DOM 常驻，不重渲染）
          const key = String(head.dataset.dsCompileHead);
          DS_BOTTOM.compileOpen[key] = !DS_BOTTOM.compileOpen[key];
          const sec = head.closest("[data-ds-compile-sec]");
          if (sec) sec.classList.toggle("open", !!DS_BOTTOM.compileOpen[key]);
          return;
        }
        const ctrHead = event.target.closest("[data-ds-ctr-head]");
        if (ctrHead) { // 任务 11b：流契约卡片折叠展开（展开态会话记忆 contractOpen）
          const name = String(ctrHead.dataset.dsCtrHead);
          DS_BOTTOM.contractOpen[name] = !DS_BOTTOM.contractOpen[name];
          const sec = ctrHead.closest("[data-ds-ctr-sec]");
          if (sec) sec.classList.toggle("open", !!DS_BOTTOM.contractOpen[name]);
          return;
        }
        const hist = event.target.closest("[data-ds-expr-hi]");
        if (hist) { // 历史点击回填（不自动试算；任务 9 体输出缓存）
          const item = ((DS_BOTTOM.exprView && DS_BOTTOM.exprView.history) || [])[Number(hist.dataset.dsExprHi)];
          if (!item) return;
          const exprEl = body.querySelector("#ds-expr-expr");
          const sampleEl = body.querySelector("#ds-expr-sample");
          if (exprEl) exprEl.value = item.expr;
          if (sampleEl) sampleEl.value = item.sample;
          return;
        }
        const btn = event.target.closest("[data-ds-bottom-btn]");
        if (!btn) return;
        const act = String(btn.dataset.dsBottomBtn);
        if (act === "revalidate") dsValidate(); // 重新校验（结果经 dsValidate 钩子回刷问题页签）
        else if (act === "expr-run") dsBottomExprRun();
        else if (act === "compile-run") dsBottomCompileRun();
        else if (act === "snap-run") dsBottomSnapshotsRun(); // 任务 11b：快照差异「刷新对比」
        else if (act === "refactor-run") dsBottomRefactorRun(); // 任务 11b：重构日志「刷新」
        else if (act === "tests-run") dsBottomTestsRun(); // 任务 11（P1-11 H19）：测试页「刷新」
        else if (act === "defdiff-run") dsBottomDefdiffRun(); // 任务 11（P1-11 H19）：定义diff页「刷新」
        else if (act === "artifacts-run") dsBottomArtifactsRun(); // 任务 11（P1-11 H19）：生成产物页「刷新」
        else if (act === "audit-run") dsBottomAuditRun(); // 任务 11（P1-11 H19）：审计页「刷新」
        else if (act === "audit-filter-apply") dsAuditFilterApply(); // v3-7 任务 6（H15）：五维筛选（先抢救控件值再拉取）
        else if (act === "audit-filter-clear") dsAuditFilterClear(); // v3-7 任务 6（H15）：清除筛选（重置五维后全量拉取）
        else if (act === "collab-run") dsBottomCollabRun(); // 任务 11（P1-11 H19）：协作页「刷新」
        else if (act === "safefix-preview") dsSafefixPreview(String(btn.dataset.dsKey || "")); // v3-7 任务 4（H32）：修复预览（纯算 diff 零落盘）
        else if (act === "safefix-apply") dsSafefixApply(String(btn.dataset.dsKey || "")); // H32：应用修复（PATCH 管线＋乐观锁＋审计）
        else if (act === "safefix-cancel") { DS_BOTTOM.safefixConfirm = null; dsBottomRender(); } // H32：取消确认盒
        else if (act.indexOf("collab-") === 0 && act !== "collab-run") dsCollabAct(act, btn); // 任务 3（H33）：协作操作族（锁/解锁/任务/变更集）
        else { // 任务 11b：事件字典/流契约编辑按钮（文本框手改优先 → 权威 DSL）
          dsSyncFromText();
          const dsl = OPS.designDsl;
          if (!dsl || typeof dsl !== "object") { designMsg("先载入当前图再编辑底部面板内容"); return; }
          ensureDesignMeta(dsl);
          if (act === "event-add") dsBottomEventAdd(dsl);
          else if (act === "event-bump") dsBottomEventBump(dsl, btn);
          else if (act === "event-del") dsBottomEventDel(dsl, btn);
          else if (act === "stream-add") dsBottomStreamAdd(dsl);
          else if (act === "stream-del") dsBottomStreamDel(dsl, btn);
        }
      });
      body.addEventListener("change", function (event) { // 任务 11b：事件字典/流契约行内编辑提交（change＝失焦/回车）
        const defsel = event.target.closest ? event.target.closest("[data-ds-bottom-defsel]") : null;
        if (defsel) { // 任务 11（P1-11 H19）：五新页签定义下拉切换 → 记忆选择并重拉该页数据
          const key = String(defsel.dataset.dsBottomDefsel || "");
          const val = String(defsel.value || "");
          if (key === "tests") { DS_BOTTOM.testsDef = val; dsBottomTestsLoadResult(DS_BOTTOM.testsSeq); }
          else if (key === "defdiff") { DS_BOTTOM.defdiffDef = val; dsBottomDefdiffRun(); }
          else if (key === "artifacts") { DS_BOTTOM.artifactsDef = val; dsBottomArtifactsRun(); }
          else if (key === "collab") { DS_BOTTOM.collabDef = val; dsBottomCollabRun(); }
          return;
        }
        const filterSel = event.target.closest ? event.target.closest("[data-ds-issue-filter]") : null;
        if (filterSel) { // v3-7 任务 4（H32 判据 4）：三维筛选（编号/类别/统一体）→ 会话记忆＋重渲染
          const kind = String(filterSel.dataset.dsIssueFilter || "");
          if (kind === "rule" || kind === "category" || kind === "body") {
            DS_BOTTOM.issueFilter[kind] = String(filterSel.value || "");
            dsBottomRender();
          }
          return;
        }
        const input = event.target.closest ? event.target.closest("[data-ds-event], [data-ds-ctr]") : null;
        if (!input) return;
        dsSyncFromText(); // 文本框手改优先 → 权威 DSL
        const dsl = OPS.designDsl;
        if (!dsl || typeof dsl !== "object") { designMsg("先载入当前图再编辑底部面板内容"); return; }
        ensureDesignMeta(dsl);
        if (input.dataset.dsEvent !== undefined) dsBottomEventCommit(input, dsl);
        else if (input.dataset.dsCtr !== undefined) dsBottomContractCommit(input, dsl);
      });
    }
    dsBottomTabsSync(); // 初始 on 清理：HTML 静态 on 为占位，运行时以 DS_BOTTOM.tab（初始 null）为准
  }

  /* ---------- 任务 19（P2-20 面板布局，doc D H22:311）：分隔条拖拽＋折叠竖轨＋左右停靠＋布局持久化 ---------- */

  // 命名口径（审核项 20）：一切新控件以「面板」前缀命名——面板分隔条/面板折叠/
  // 面板停靠/重置面板布局，与命令注册表既有 5 条「布局：…」图布局命令
  // （layout-free/layer/tree/force/ring，键 1-5，dsDispatchLayout）严格区分；
  // 注册表 14 条闭集零改动。H25：只增视图层（本文件注入 DOM＋style.css 样式
  // ＋run.py 只读/持久化路由），不改引擎、不改骨架（index.html 零改动）、不改契约。
  const DS_PANEL_LAYOUT = {
    bound: false,   // 注入＋绑定幂等标记（bindButtons 启动调一次）
    ready: false,   // 载入链（GET /api/layout → localStorage → 缺省）完成
    layout: null,   // 当前布局（八键：三尺寸＋三折叠＋两停靠）
    timer: 0,       // 防抖句柄（变更后 400ms 双写 localStorage＋服务端）
    drag: null,     // 拖拽单例 {side, target, startX, startY, origin}
  };

  // 缺省布局＝既有 CSS 真值（.ds-main 列宽 280/320、#ds-bottom-body 高 240、
  // lib 左停靠/insp 右停靠、全展开）——全新状态零视觉变化（H25 只增不改）。
  const DS_PANEL_DEFAULTS = {
    libW: 280, inspW: 320, bottomH: 240,
    libCollapsed: false, inspCollapsed: false, bottomCollapsed: false,
    libDock: "left", inspDock: "right",
  };

  // 数值夹紧界（与服务端 PANEL_LAYOUT_BOUNDS 同口径；客户端镜像防拖出界）
  const DS_PANEL_BOUNDS = { libW: [180, 520], inspW: [200, 560], bottomH: [100, 520] };
  const DS_PANEL_RAIL = 24; // 折叠竖轨宽（ds-ai-folded 24px 竖轨同口径；面板常驻不卸载）

  // 布局净化：缺省打底，识别键按类合并（数值夹紧/布尔严格/停靠枚举）；
  // 未知键宽松跳过（T16 口径，与服务端 save/load 同规则）。
  function dsPanelSanitize(raw) {
    const layout = {};
    Object.keys(DS_PANEL_DEFAULTS).forEach(function (key) { layout[key] = DS_PANEL_DEFAULTS[key]; });
    if (!raw || typeof raw !== "object") return layout;
    ["libW", "inspW", "bottomH"].forEach(function (key) {
      const value = raw[key];
      if (typeof value === "number" && isFinite(value)) {
        const bounds = DS_PANEL_BOUNDS[key];
        layout[key] = Math.min(bounds[1], Math.max(bounds[0], Math.round(value)));
      }
    });
    ["libCollapsed", "inspCollapsed", "bottomCollapsed"].forEach(function (key) {
      if (typeof raw[key] === "boolean") layout[key] = raw[key];
    });
    ["libDock", "inspDock"].forEach(function (key) {
      if (raw[key] === "left" || raw[key] === "right") layout[key] = raw[key];
    });
    return layout;
  }

  // DOM 注入（幂等；骨架 index.html 零改动——H22 面板控件全部运行时注入）：
  // 三根「面板分隔条」＋资源库/检查器面板头（折叠/停靠钮）＋底栏页签尾（折叠/重置钮）。
  function dsPanelEnsureDom() {
    const main = document.querySelector(".ds-main");
    const designer = document.getElementById("designer");
    const bottom = document.querySelector(".ds-bottom");
    if (!main || !designer || !bottom) return false;
    if (document.getElementById("ds-panel-split-lib")) return true; // 已注入
    const canvas = main.querySelector(".ds-canvas");
    const lib = main.querySelector(".ds-lib");
    const insp = main.querySelector(".ds-inspector");
    if (!canvas || !lib || !insp) return false;

    const mkSplit = function (id, orientation, label, title) { // 面板分隔条（可拖＋键盘微调）
      const el = document.createElement("div");
      el.id = id;
      el.className = "ds-split" + (orientation === "vertical" ? " ds-split-v" : " ds-split-h");
      el.setAttribute("role", "separator");
      el.setAttribute("aria-orientation", orientation);
      el.setAttribute("aria-label", label);
      el.title = title;
      el.tabIndex = 0;
      return el;
    };
    const splitLib = mkSplit("ds-panel-split-lib", "vertical", "面板分隔条：左栏",
      "拖动调整左栏面板宽（面板布局 H22；←/→ 键盘微调 16px）");
    const splitInsp = mkSplit("ds-panel-split-insp", "vertical", "面板分隔条：右栏",
      "拖动调整右栏面板宽（面板布局 H22；←/→ 键盘微调 16px）");
    const splitBottom = mkSplit("ds-panel-split-bottom", "horizontal", "面板分隔条：底栏",
      "拖动调整底栏面板高（面板布局 H22；↑/↓ 键盘微调 16px）");
    main.insertBefore(splitLib, canvas);          // 左栏｜画布（纵向）
    main.insertBefore(splitInsp, insp);           // 画布｜右栏（纵向）
    designer.insertBefore(splitBottom, bottom);   // 主区｜底栏（横向；#designer 直辖）
    designer.classList.add("ds-panel-on");        // CSS 激活标记（splitB 行＋变量接管）

    const mkBtn = function (id, text, label, title) { // 面板按钮（「面板」前缀命名）
      const el = document.createElement("button");
      el.type = "button";
      el.id = id;
      el.textContent = text;
      el.setAttribute("aria-label", label);
      el.title = title;
      return el;
    };
    const wrapHead = function (pane, foldId, dockId, name) { // 面板头：标题＋折叠＋停靠钮
      const title = pane.querySelector(".ds-pane-title");
      const head = document.createElement("div");
      head.className = "ds-pane-head";
      const fold = mkBtn(foldId, "折叠", "面板折叠：" + name,
        "面板折叠：" + name + "（H22 折叠口径；面板常驻不卸载，仅收窄为竖轨）");
      const dock = mkBtn(dockId, "停靠右", "面板停靠：" + name,
        "面板停靠：" + name + "（H22 停靠口径；左/右两停靠区切换）");
      if (title) head.appendChild(title);
      head.appendChild(fold);
      head.appendChild(dock);
      pane.insertBefore(head, pane.firstChild);
    };
    wrapHead(lib, "ds-panel-fold-lib", "ds-panel-dock-lib", "资源库");
    wrapHead(insp, "ds-panel-fold-insp", "ds-panel-dock-insp", "检查器");

    const tabs = bottom.querySelector(".ds-tabs");
    if (tabs) { // 底栏页签尾：折叠（收薄为页签条常驻）＋重置面板布局（恢复缺省并持久化）
      const foldBottom = mkBtn("ds-panel-fold-bottom", "折叠", "面板折叠：底栏",
        "面板折叠：底栏（H22 折叠口径；收薄为页签条常驻，内容区卸给主区）");
      const reset = mkBtn("ds-panel-reset", "重置面板布局", "重置面板布局",
        "重置面板布局：恢复缺省（280/320/240、全展开、左/右停靠）并持久化（localStorage＋服务端 layout.json）");
      tabs.appendChild(foldBottom);
      tabs.appendChild(reset);
    }
    return true;
  }

  // 尺寸写入（拖动/键盘共用）：夹紧取整 → 状态 → CSS 变量上屏；commit 才排持久化。
  function dsPanelSetSize(target, value, commit) {
    const sizeKey = target === "bottom" ? "bottomH" : target + "W";
    const bounds = DS_PANEL_BOUNDS[sizeKey];
    DS_PANEL_LAYOUT.layout[sizeKey] = Math.min(bounds[1], Math.max(bounds[0], Math.round(value)));
    dsPanelApplyVars();
    if (commit) dsPanelScheduleSave();
  }

  // CSS 变量上屏（三尺寸；折叠态收窄为竖轨 24px／底栏 0——用户宽保留在状态不丢）
  function dsPanelApplyVars() {
    const designer = document.getElementById("designer");
    const layout = DS_PANEL_LAYOUT.layout;
    if (!designer || !layout) return;
    designer.style.setProperty("--ds-lib-w", (layout.libCollapsed ? DS_PANEL_RAIL : layout.libW) + "px");
    designer.style.setProperty("--ds-insp-w", (layout.inspCollapsed ? DS_PANEL_RAIL : layout.inspW) + "px");
    designer.style.setProperty("--ds-bottom-h", (layout.bottomCollapsed ? 0 : layout.bottomH) + "px");
  }

  // 停靠重排（H22 面板可停靠）：按 libDock/inspDock 重组 .ds-main 内联网格——
  // 列序「ai｜左停靠面板… splitL canvas splitR｜…右停靠面板」，分隔条随区走（区名
  // 逐字沿用基础 CSS 的 grid-area 名 ai/lib/canvas/inspector；基础 CSS 零改动）。
  function dsPanelApplyGrid() {
    const main = document.querySelector(".ds-main");
    const layout = DS_PANEL_LAYOUT.layout;
    if (!main || !layout) return;
    const widths = {
      ai: "var(--ds-ai-col, 236px)",
      lib: "var(--ds-lib-w, 280px)",
      inspector: "var(--ds-insp-w, 320px)",
      splitL: "var(--ds-split-w, 6px)",
      splitR: "var(--ds-split-w, 6px)",
      canvas: "minmax(0, 1fr)",
    };
    const left = [], right = [];
    (layout.libDock === "left" ? left : right).push("lib");
    (layout.inspDock === "left" ? left : right).push("inspector");
    const areas = ["ai"].concat(left, ["splitL", "canvas", "splitR"], right);
    main.style.gridTemplateColumns = areas.map(function (name) { return widths[name]; }).join(" ");
    main.style.gridTemplateAreas = '"' + areas.join(" ") + '"';
  }

  // 分隔条拖拽目标解析：该侧停靠区中最近画布的面板（两栏同侧取内侧）；
  // 底栏分隔条恒拖底栏。空侧返回 null（分隔条隐藏，无死区假拖）。
  function dsPanelDragTarget(side) {
    const layout = DS_PANEL_LAYOUT.layout;
    if (!layout) return null;
    if (side === "bottom") return "bottom";
    if (side === "left") {
      if (layout.inspDock === "left") return "insp";
      if (layout.libDock === "left") return "lib";
      return null;
    }
    if (layout.libDock === "right") return "lib";
    if (layout.inspDock === "right") return "insp";
    return null;
  }

  // 按钮文案/可见性同步（折叠↔展开、停靠目标侧、空侧分隔条隐藏）
  function dsPanelSyncButtons() {
    const layout = DS_PANEL_LAYOUT.layout;
    const byId = function (id) { return document.getElementById(id); };
    const set = function (id, text) { const el = byId(id); if (el) el.textContent = text; };
    set("ds-panel-fold-lib", layout.libCollapsed ? "展开" : "折叠");
    set("ds-panel-fold-insp", layout.inspCollapsed ? "展开" : "折叠");
    set("ds-panel-fold-bottom", layout.bottomCollapsed ? "展开" : "折叠");
    set("ds-panel-dock-lib", layout.libDock === "left" ? "停靠右" : "停靠左");
    set("ds-panel-dock-insp", layout.inspDock === "left" ? "停靠右" : "停靠左");
    const splitL = byId("ds-panel-split-lib");
    if (splitL) splitL.style.display = dsPanelDragTarget("left") ? "" : "none";
    const splitR = byId("ds-panel-split-insp");
    if (splitR) splitR.style.display = dsPanelDragTarget("right") ? "" : "none";
  }

  // 全量上屏：CSS 变量＋data-dock/data-collapsed＋网格重排＋按钮同步
  function dsPanelApply() {
    const layout = DS_PANEL_LAYOUT.layout;
    const main = document.querySelector(".ds-main");
    const designer = document.getElementById("designer");
    const lib = main ? main.querySelector(".ds-lib") : null;
    const insp = main ? main.querySelector(".ds-inspector") : null;
    const bottom = document.querySelector(".ds-bottom");
    if (!layout || !main || !designer || !lib || !insp || !bottom) return;
    dsPanelApplyVars();
    lib.setAttribute("data-dock", layout.libDock);
    lib.setAttribute("data-collapsed", layout.libCollapsed ? "1" : "0");
    insp.setAttribute("data-dock", layout.inspDock);
    insp.setAttribute("data-collapsed", layout.inspCollapsed ? "1" : "0");
    bottom.setAttribute("data-collapsed", layout.bottomCollapsed ? "1" : "0");
    dsPanelApplyGrid();
    dsPanelSyncButtons();
  }

  // 分隔条拖拽＋键盘微调绑定（pointer 事件＋捕获；拖动中禁文本选择）
  function dsPanelBindDrag(el, side) {
    el.addEventListener("pointerdown", function (event) {
      if (event.button !== 0) return;
      const target = dsPanelDragTarget(side);
      if (!target) return;
      event.preventDefault();
      el.setPointerCapture(event.pointerId);
      document.body.classList.add("ds-panel-dragging");
      DS_PANEL_LAYOUT.drag = {
        side: side, target: target,
        startX: event.clientX, startY: event.clientY,
        origin: DS_PANEL_LAYOUT.layout[target === "bottom" ? "bottomH" : target + "W"],
      };
    });
    el.addEventListener("pointermove", function (event) {
      const drag = DS_PANEL_LAYOUT.drag;
      if (!drag || drag.side !== side) return;
      const delta = side === "bottom"
        ? (drag.startY - event.clientY)
        : (side === "left" ? (event.clientX - drag.startX) : (drag.startX - event.clientX));
      dsPanelSetSize(drag.target, drag.origin + delta, false); // 拖动中只上屏，pointerup 落盘
    });
    const finish = function () {
      const drag = DS_PANEL_LAYOUT.drag;
      if (!drag || drag.side !== side) return;
      DS_PANEL_LAYOUT.drag = null;
      document.body.classList.remove("ds-panel-dragging");
      dsPanelScheduleSave(); // 拖完防抖落盘（400ms 双写）
    };
    el.addEventListener("pointerup", finish);
    el.addEventListener("pointercancel", finish);
    el.addEventListener("keydown", function (event) { // 键盘微调 ±16px（无修饰键）
      const target = dsPanelDragTarget(side);
      if (!target) return;
      let delta = 0;
      if (side === "bottom") {
        if (event.key === "ArrowUp") delta = 16;
        else if (event.key === "ArrowDown") delta = -16;
      } else if (side === "left") {
        if (event.key === "ArrowRight") delta = 16;
        else if (event.key === "ArrowLeft") delta = -16;
      } else {
        if (event.key === "ArrowLeft") delta = 16;
        else if (event.key === "ArrowRight") delta = -16;
      }
      if (!delta) return;
      event.preventDefault();
      const sizeKey = target === "bottom" ? "bottomH" : target + "W";
      dsPanelSetSize(target, DS_PANEL_LAYOUT.layout[sizeKey] + delta, true);
    });
  }

  // 折叠切换（H22 折叠口径：收窄为竖轨常驻不卸载；用户宽保留在状态）
  function dsPanelFold(key) {
    DS_PANEL_LAYOUT.layout[key + "Collapsed"] = !DS_PANEL_LAYOUT.layout[key + "Collapsed"];
    dsPanelApply();
    dsPanelScheduleSave();
  }

  // 停靠切换（H22 面板可停靠：左/右两区；data-dock 数据属性驱动网格重排）
  function dsPanelDock(key) {
    const prop = key + "Dock";
    DS_PANEL_LAYOUT.layout[prop] = DS_PANEL_LAYOUT.layout[prop] === "left" ? "right" : "left";
    dsPanelApply();
    dsPanelScheduleSave();
  }

  // 持久化双写：localStorage（键 ds.panelLayout）＋POST /api/layout（服务端
  // artifacts/layout.json）；变更防抖 400ms（拖动/连续点击不逐拍写盘）。
  function dsPanelScheduleSave() {
    if (DS_PANEL_LAYOUT.timer) clearTimeout(DS_PANEL_LAYOUT.timer);
    DS_PANEL_LAYOUT.timer = setTimeout(dsPanelSaveNow, 400);
  }

  function dsPanelSaveNow() {
    DS_PANEL_LAYOUT.timer = 0;
    const layout = DS_PANEL_LAYOUT.layout;
    if (!layout) return;
    try { // localStorage 层（损坏/隐私模式容错——ds.recent 先例；JSON 对象）
      window.localStorage.setItem("ds.panelLayout", JSON.stringify(layout));
    } catch (err) { /* 写失败：本次会话内不持久 */ }
    postJSON("/api/layout", { layout: layout }).catch(function () {
      // 服务端不可达/拒绝：localStorage 兜底已写；下次变更再试
    });
  }

  // 重置面板布局：恢复缺省（＝既有 CSS 真值）并立即持久化双写
  function dsPanelReset() {
    DS_PANEL_LAYOUT.layout = dsPanelSanitize(null);
    dsPanelApply();
    dsPanelSaveNow();
  }

  // 载入链（审核项 20/H22「布局按用户保存」）：GET /api/layout 优先 →
  // localStorage（键 ds.panelLayout，损坏回落缺省）→ 缺省（启动时已上屏）。
  async function dsPanelLoadLayout() {
    try {
      const data = await getJSON("/api/layout");
      if (data && data.layout && typeof data.layout === "object") {
        DS_PANEL_LAYOUT.layout = dsPanelSanitize(data.layout);
        dsPanelApply();
        DS_PANEL_LAYOUT.ready = true;
        return;
      }
    } catch (err) { /* 无存档/不可达：回落 localStorage */ }
    try {
      const raw = window.localStorage.getItem("ds.panelLayout");
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed === "object") {
          DS_PANEL_LAYOUT.layout = dsPanelSanitize(parsed);
          dsPanelApply();
        }
      }
    } catch (err) { /* 损坏回落缺省（启动时已上屏） */ }
    DS_PANEL_LAYOUT.ready = true;
  }

  // 面板布局初始化（bindButtons 启动调用一次；幂等）：注入＋绑定＋缺省上屏
  // ＋异步载入链。设计器 DOM 静态常驻（隐藏态注入结构可用；拖拽仅可视时可达）。
  function dsPanelLayoutInit() {
    if (DS_PANEL_LAYOUT.bound) return;
    if (!dsPanelEnsureDom()) return;
    DS_PANEL_LAYOUT.bound = true;
    const byId = function (id) { return document.getElementById(id); };
    dsPanelBindDrag(byId("ds-panel-split-lib"), "left");
    dsPanelBindDrag(byId("ds-panel-split-insp"), "right");
    dsPanelBindDrag(byId("ds-panel-split-bottom"), "bottom");
    byId("ds-panel-fold-lib").addEventListener("click", function () { dsPanelFold("lib"); });
    byId("ds-panel-fold-insp").addEventListener("click", function () { dsPanelFold("insp"); });
    byId("ds-panel-fold-bottom").addEventListener("click", function () { dsPanelFold("bottom"); });
    byId("ds-panel-dock-lib").addEventListener("click", function () { dsPanelDock("lib"); });
    byId("ds-panel-dock-insp").addEventListener("click", function () { dsPanelDock("insp"); });
    byId("ds-panel-reset").addEventListener("click", dsPanelReset);
    DS_PANEL_LAYOUT.layout = dsPanelSanitize(null); // 先缺省上屏（分隔条即刻可拖）
    dsPanelApply();
    dsPanelLoadLayout(); // 异步载入链（server → localStorage → 缺省已置）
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
