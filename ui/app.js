"use strict";

/* 统一体量化交易系统 · 工作台前端（纯原生 JS，无外部依赖） */

const HUES = [205, 186, 162, 136, 111, 86, 58, 28, 8, 340, 314];
const STATUS_TEXT = { queued: "排队", delivered: "已投递", processed: "已处理", dropped: "丢弃" };

const state = {
  graph: null,
  telemetry: null,
  paused: false,
  interval: 150,
  selectedCard: null,
  selectedBody: null,
  expanded: new Set(),
  expandedCards: new Set(),
  error: "",
  expand: null,
  grainBusy: false,
  refactorLog: [],
  // M4：linter 数据、失败标记、规则展开记忆、模式库折叠记忆与轮询计数
  linter: null,
  linterError: "",
  linterOpen: new Set(),
  linterFolds: new Set(),
  linterTick: 0,
  linterBusy: false,
  // 任务 17 缺口 2：PortInspector 体选择与端口族属性展开记忆
  portBody: null,
  portFamOpen: new Set(),
  // 任务 17 缺口 8：PortInspector 双视图（body=逐体 / registry=族注册表）与注册表过滤词
  portView: "body",
  portFamQuery: "",
  // 任务 17 缺口 8b：函数族注册表（S22/VU-22 F 半）——族行展开记忆与过滤词
  formulaOpen: new Set(),
  formulaQuery: "",
  // 任务 17 缺口 3（F 类）：FunctionTracer——族别筛选与函数名过滤词（数据 /api/graph fntrace）
  fnFamily: "ALL",
  fnQuery: "",
  // 任务 17 缺口 6（S3/VU-03）：五段流程区——各体最近五段迭代记忆（推进→五段区闪烁，复用缺口 15 flash 模式）
  fiveIter: {},
  slotBytes: {},
  // M5：可视化交互状态（全部由既有 trace/快照派生，无独立数据通道）
  tooltipCard: null,
  highlightStream: null,
  focusBody: null,
  snapPreview: null,
  snapBusy: false,
  speedTimer: null,
  poolSeen: {},
  poolGhosts: {},
  linterEliminated: new Set(),
  motion: true,
  debugViews: true, // ⓪ 0.3（任务 17 缺口 13）：开发者视图默认开、可关——生产可关调试视图
  rawBoundary: false, // VU-19/V5-7（任务 17 缺口 14）：原始边界开关——true 时画布重现被消除容器的原始虚线框＋原始进出边
  // 任务 18 单元 1（③ U2/U3/U4、① S2/S21）：六槽展开记忆＋槽变更记录缓存（GET /api/slotlog）
  slotOpen: null,
  slotlog: null,
  // M6：被追踪的事件 id（顶部事件链路动画据此绘制完整路径）
  trackEventId: null,
  // S24：风控审计（拦截记录基线记忆 / 在飞红粒子覆盖层）
  auditSeen: null,
  auditFlight: null,
  // 任务 18（P2-19 画布性能·自定工程指标，D-47 更正）：视口裁剪/虚拟化数据面——
  // cardH：挂载卡实测高缓存（裁剪估算数据源，measureCardHeights 每次渲染后刷新）；
  // cardPos：卡列内估算纵位表（scrollToCard 裁剪路径——目标卡被剔除未挂载时用）
  cardH: {},
  cardPos: {},
  // 任务 19：场动态数值层（graph.field 单源消费，无 JS 侧参数兜底——配置缺失即动态关闭）
  field: {
    mode: null,          // 当前生效策略模式（F-DYN-10）
    params: null,        // 当前模式完整动态参数（config/field.py）
    layers: null,        // 列级惯性表（§4.6）
    cards: {},           // cardId -> 场值/热点/引力/通过率/压力/惯性/振幅/周期/流出/折叠
    prev: {},            // cardId -> EMA 漂移幅（F-DYN-07 惯性约束：跨 2s 轮询记忆）
    glow: 0,             // 画布背景光晕强度（V-DYN-01，跟随最强热点卡）
    glowCard: null,
    modeOverride: null,  // 运行时模式切换（跨轮询保持，直到用户再切换）
  },
};

const $ = (id) => document.getElementById(id);

function esc(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function getJSON(url) {
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) throw new Error(url + " → HTTP " + res.status);
  return res.json();
}

async function postJSON(url, payload) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    let detail = "";
    try {
      detail = (await res.json()).error || "";
    } catch (err) {
      detail = "";
    }
    throw new Error(detail || (url + " → HTTP " + res.status));
  }
  return res.json();
}

/* ---------- 画布 ---------- */

function cardBadges(card) {
  const out = [];
  if (card.children && card.children.length) {
    out.push('<span class="badge badge-fold">' + (card.folded ? "折叠" : "展开") + "</span>");
    out.push('<span class="badge badge-kids">' + card.children.length + " 子体</span>");
  }
  // M3：池标识（count/capacity），折叠复合体徽标保持原样
  if (card.pool) {
    const count = Number(card.pool.count ?? 0);
    const capacity = Number(card.pool.capacity);
    out.push('<span class="badge badge-pool">池 ' + count + "/" +
      (isFinite(capacity) && capacity > 0 ? capacity : "—") + "</span>");
  }
  if (card.entity) {
    out.push('<span class="badge badge-entity">实体 ' + card.entity.count +
      " · v" + card.entity.version + "</span>");
  }
  // M5：容器标注（纯组织/有功能）与已消除追溯
  const container = card.container && typeof card.container === "object" ? card.container : null;
  if (container) {
    if (container.pure_organizer) {
      out.push('<span class="badge badge-pure" title="纯组织容器：无本层 state / 产出 / 定时">纯组织 · 无本层 state</span>');
    } else {
      const schema = container.local_state_schema || "无本层 state";
      out.push('<span class="badge badge-func" title="有功能容器：' + esc(container.name || "") +
        '">有功能 · ' + esc(schema) + "</span>");
    }
  } else if (card.active) {
    // 未标注容器的存量卡：直接展示真实本层 state 键名，避免编造容器属性
    const keys = Array.isArray(card.state_schema) ? card.state_schema : [];
    if (keys.length) {
      out.push('<span class="badge badge-func" title="本层 state 键：' + esc(keys.join(" · ")) +
        '">本层 state ' + esc(keys.slice(0, 3).join("/")) +
        (keys.length > 3 ? "…" : "") + "</span>");
    } else {
      out.push('<span class="badge badge-pure">纯组织 · 无本层 state</span>');
    }
  }
  if (isEliminated(card.id)) {
    out.push('<span class="badge badge-elim" title="linter 已消除纯组织容器，订阅表已重写">已消除</span>');
  }
  return out.length ? '<div class="card-badges">' + out.join("") + "</div>" : "";
}

function cardChildren(card) {
  if (!card.children || !card.children.length) return "";
  if (!state.expandedCards.has(card.id)) return "";
  return '<div class="card-kids">' +
    card.children
      .map(function (child) {
        const routes = child.routes == null ? 0 : child.routes;
        const subs = (child.subscribe || []).length ? child.subscribe.join(" · ") : "—";
        return '<div class="kid">' +
          '<div class="kid-top"><span class="kid-id">' + esc(child.id) + "</span>" +
          '<span class="kid-route">路由 ' + routes + "</span></div>" +
          '<div class="kid-sub">订阅 ' + esc(subs) + "</div>" +
          '<div class="kid-state">state ' + (child.state_bytes ?? 0) + "B</div>" +
          "</div>";
      })
      .join("") +
    "</div>";
}

/* ---------- M3 池卡片区块 ---------- */

// 实体圆点配色：segments[0]/hot 暖色、warm 中性、cold 冷色
const SEGMENT_CLASS = { hot: "seg-hot", warm: "seg-warm", cold: "seg-cold" };

function segmentClass(segment) {
  const key = String(segment == null ? "" : segment);
  return "pool-dot " + (SEGMENT_CLASS[key] || "seg-other");
}

function numText(value, digits) {
  if (value === null || value === undefined || value === "") return "—";
  const n = Number(value);
  if (!isFinite(n)) return "—";
  return digits === undefined ? String(n) : n.toFixed(digits);
}

/* ---------- M5 业务 stats / 注意力 / 流语义 ---------- */

// 单个统计值：计数保持整数，小数按量级保留 2–4 位，布尔转「是/否」
function statText(value) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? "是" : "否";
  if (typeof value === "number") {
    if (!isFinite(value)) return "—";
    if (Number.isInteger(value)) return String(value);
    return value.toFixed(Math.abs(value) < 1 ? 4 : 2);
  }
  if (Array.isArray(value)) return value.length + " 项";
  if (typeof value === "object") return Object.keys(value).length + " 项";
  return String(value);
}

/**
 * 把统一体 stats 摊平成最多 max 行键值对：
 * 先取顶层标量，再展开 last/partitions/limits 等一层嵌套，hot 仅显示标的数。
 */
function statRows(stats, max) {
  const rows = [];
  const limit = max || 5;
  try {
    if (!stats || typeof stats !== "object") return rows;
    Object.keys(stats).forEach(function (key) {
      const value = stats[key];
      if (value && typeof value === "object" && !Array.isArray(value)) {
        if (key === "hot") {
          rows.push([key, Object.keys(value).length + " 标的"]);
        } else if (key === "last") {
          Object.keys(value).forEach(function (inner) {
            const innerValue = value[inner];
            if (innerValue === null || typeof innerValue !== "object" ||
              Array.isArray(innerValue)) {
              rows.push([key + "." + inner, statText(innerValue)]);
            }
          });
        } else if (key === "partitions" || key === "limits") {
          const parts = Object.keys(value).slice(0, 3).map(function (inner) {
            return inner + ":" + statText(value[inner]);
          });
          rows.push([key, parts.join(" ")]);
        }
      } else {
        rows.push([key, statText(value)]);
      }
    });
  } catch (err) {
    return [];
  }
  return rows.slice(0, limit);
}

// 注意力 = 当前服务标的数（实体/池/因子标的/持仓），不得是预设属性
function attentionCount(card) {
  let count = 0;
  try {
    const stats = card.stats && typeof card.stats === "object" ? card.stats : {};
    if (card.entity) count = Math.max(count, Number(card.entity.count || 0));
    if (card.pool) count = Math.max(count, Number(card.pool.count || 0));
    if (stats.positions) count = Math.max(count, Number(stats.positions));
    if (stats.symbols) count = Math.max(count, Number(stats.symbols));
    if (stats.hot && typeof stats.hot === "object") {
      count = Math.max(count, Object.keys(stats.hot).length);
    }
    if (stats.points) count = Math.max(count, Number(stats.points));
    if (card.children && card.children.length) {
      count = Math.max(count, card.children.length);
    }
  } catch (err) {
    return 0;
  }
  return isFinite(count) ? Math.max(0, count) : 0;
}

function attentionFrac(card) {
  const count = attentionCount(card);
  return Math.max(0, Math.min(1, count / 8));
}

// 卡片 stats 行：优先业务 stats；技术卡（时钟/治理）退回真实调用与字节元数据
function cardStatsRows(card, max) {
  const rows = statRows(card.stats, max);
  if (rows.length) return rows;
  if (!card.active) return [];
  const fallback = [];
  fallback.push(["调用", String(card.calls.length)]);
  fallback.push(["state", card.state_bytes + "B"]);
  if (card.children && card.children.length) {
    fallback.push(["子体", card.children.length + " 个"]);
  }
  if (card.timer) fallback.push(["定时", card.timer.kind]);
  return fallback.slice(0, max || 5);
}

// 卡片业务 stats 面板：最多 5 行，缺数据时不渲染
function statsBlock(card) {
  const rows = cardStatsRows(card, 5);
  if (!rows.length) return "";
  return '<div class="card-stats">' + rows.map(function (row) {
    return '<div class="cs-row"><span class="cs-k">' + esc(row[0]) +
      "</span><span class=\"cs-v\">" + esc(row[1]) + "</span></div>";
  }).join("") + "</div>";
}

// 流颜色：以 schema（或流名）哈希到固定色相，保证同一 schema 始终同色
function streamHue(name) {
  const text = String(name || "");
  let hash = 0;
  for (let i = 0; i < text.length; i += 1) {
    hash = (hash * 31 + text.charCodeAt(i)) % 360;
  }
  return HUES[hash % HUES.length];
}

// 事件 → 流：优先 trace 记录的真实 stream，其次按 kind 匹配流名或 schema
function streamForEvent(item) {
  const graph = state.graph;
  if (!graph || !item) return null;
  const streams = graph.streams || [];
  if (item.stream && streams.some(function (spec) { return spec.name === item.stream; })) {
    return item.stream;
  }
  const kind = String(item.kind || "");
  const direct = streams.find(function (spec) { return spec.name === kind; });
  if (direct) return direct.name;
  const bySchema = streams.find(function (spec) {
    return Array.isArray(spec.schema) && spec.schema.indexOf(kind) >= 0;
  });
  return bySchema ? bySchema.name : null;
}

function isEliminated(cardId) {
  return state.linterEliminated.has(String(cardId));
}

/**
 * 渲染池卡片下半部：五段阶段分布（段内按阶段放实体圆点）、容量填充度、通过率。
 * 所有数值均来自 /api/graph 的 card.pool，字段缺失时显示「—」，异常时整块隐藏。
 */
function poolBlock(pool, poolKey) {
  try {
    if (!pool || typeof pool !== "object") return "";
    const phases = Array.isArray(pool.phases) && pool.phases.length
      ? pool.phases
      : ["Candidate", "Admitted", "Resident", "Leaving", "Terminated"];
    const counts = pool.stage_counts && typeof pool.stage_counts === "object"
      ? pool.stage_counts : {};
    const entities = Array.isArray(pool.entities) ? pool.entities : [];
    const capacity = Number(pool.capacity);
    const count = Number(pool.count ?? entities.length);
    const fillRaw = Number(pool.fill);
    const fill = isFinite(fillRaw)
      ? Math.max(0, Math.min(1, fillRaw))
      : (isFinite(capacity) && capacity > 0 ? Math.max(0, Math.min(1, count / capacity)) : 0);
    const throughput = pool.throughput && typeof pool.throughput === "object"
      ? pool.throughput : {};

    // M5 生命周期动画：对比上一帧实体集合，为离开的标的保留 2.2s 淡出幽灵圆点
    const key = String(poolKey || pool.id || "");
    const now = Date.now();
    const prev = state.poolSeen[key] || null;
    const currentIds = new Set();
    const currentPhases = {};
    entities.forEach(function (item) {
      if (!item || !item.id) return;
      currentIds.add(String(item.id));
      currentPhases[String(item.id)] = String(item.phase || "Terminated");
    });
    const keep = (state.poolGhosts[key] || []).filter(function (ghost) {
      return ghost.until > now && !currentIds.has(ghost.id);
    });
    if (prev) {
      Object.keys(prev.phases).forEach(function (id) {
        if (currentIds.has(id)) return;
        const exists = keep.some(function (ghost) { return ghost.id === id; });
        if (!exists) {
          keep.push({
            id: id,
            phase: prev.phases[id] || "Terminated",
            segment: prev.segments[id] || "warm",
            until: now + 2200,
          });
        }
      });
    }
    state.poolSeen[key] = { phases: currentPhases, segments: {} };
    entities.forEach(function (item) {
      if (item && item.id) {
        state.poolSeen[key].segments[String(item.id)] = String(item.segment || "warm");
      }
    });
    state.poolGhosts[key] = keep;

    const segments = phases.map(function (phase) {
      const dots = entities
        .filter(function (item) {
          return item && item.phase === phase;
        })
        .map(function (item) {
          const fresh = !prev || !prev.phases[String(item.id)];
          return '<i class="' + segmentClass(item.segment) + (fresh ? " fresh" : "") +
            '" title="' +
            esc(item.id + " · " + item.phase + " · score " + numText(item.score)) +
            '"></i>';
        })
        .join("");
      const ghosts = keep
        .filter(function (ghost) { return ghost.phase === phase; })
        .map(function (ghost) {
          return '<i class="' + segmentClass(ghost.segment) + ' ghost leaving" title="' +
            esc(ghost.id + " · 离开 " + ghost.phase) + '"></i>';
        })
        .join("");
      const stageCount = counts[phase] ?? (dots ? entities.filter(function (item) {
        return item && item.phase === phase;
      }).length : 0);
      return (
        '<div class="pool-phase" title="' + esc(phase) + " " + stageCount + ' 个">' +
        '<div class="pool-phase-head"><span class="pool-phase-name">' +
        esc(String(phase).slice(0, 1)) + '</span><span class="pool-phase-count">' +
        stageCount + "</span></div>" +
        '<div class="pool-dots">' + ghosts + dots + "</div></div>"
      );
    }).join("");

    const pct = capacity > 0 ? (fill * 100).toFixed(1) : "0.0";
    return (
      '<div class="pool-block">' +
      '<div class="pool-phases">' + segments + "</div>" +
      '<div class="pool-fill"><div class="pool-fill-track">' +
      '<div class="pool-fill-bar" style="width:' + pct + '%"></div></div>' +
      '<span class="pool-fill-text">' + count + "/" +
      (isFinite(capacity) && capacity > 0 ? capacity : "—") + "</span></div>" +
      '<div class="pool-stats"><span>通过 <b>' +
      numText(throughput.admitted) + "</b>/" + numText(throughput.submitted) +
      '</span><span class="pr">拒 ' + numText(throughput.rejected) + "</span></div>" +
      "</div>"
    );
  } catch (err) {
    return "";
  }
}

/* 端口标记（§15.6）：卡片顶边=输入端口、底边=输出端口；颜色=schema 色；
   TimerIn 环形、PoolWrite 收敛、PoolRead 发散、CrossProcess 跨界、badge 族徽章（缺口 7） */
// 任务 17 缺口 7：徽章型端口族＝FAMILIES visual_mark="badge"（CrossProcess 声明 badge 但按跨界 cross 渲染）
// 任务 17 缺口 10：35 代表细分标记——Filtered 漏斗、TimerTrigger 环形外箭头、Control 方形、
// PoolAlert 发散红（Alert 映射）、Backpressure 反向箭头、ProcessBoundary 徽章双线断点（VU-10/④ 六行）
const BADGE_FAMILIES = new Set(["PureOrganizerEliminated", "ProcessBoundary", "Replica", "Migration"]);
function portMark(port, side) {
  const fam = port.family || "Normal";
  let shape = "";
  if (side === "in" && (port.role === "TimerIn" || fam === "Timer")) shape = " pm-ring";
  else if (fam === "PoolWrite" || fam === "PoolCommand") shape = " pm-converge";
  else if (fam === "PoolRead") shape = " pm-diverge";
  else if (fam === "Filtered") shape = " pm-funnel";
  else if (fam === "TimerTrigger") shape = " pm-ring-arrow";
  else if (fam === "Control") shape = " pm-square";
  else if (fam === "PoolAlert") shape = " pm-diverge pm-alert";
  else if (fam === "Backpressure") shape = " pm-backpressure";
  else if (fam === "CrossProcess") shape = " pm-cross";
  else if (BADGE_FAMILIES.has(fam)) shape = " pm-badge" + (fam === "ProcessBoundary" ? " pm-boundary" : "");
  return '<i class="pmark' + shape + '" data-side="' + side + '" data-stream="' +
    esc(port.stream) + '" style="--phue:' + streamHue(port.stream) +
    '" title="' + esc(port.stream + " · " + fam) + '"></i>';
}

function portStrip(ports, side) {
  if (!ports || !ports.length) return "";
  // VU-01 卡片四区之一·边缘端口区：顶边入/底边出（VU-09 端口在边缘）
  return '<div class="card-ports card-ports-' + side + '" title="边缘端口区（VU-01 卡片四区之一）：' +
    (side === "in" ? "顶边＝输入端口" : "底边＝输出端口") + '">' +
    ports.map(function (port) { return portMark(port, side); }).join("") + "</div>";
}

/**
 * 任务 17 缺口 6（S3/VU-03 业务侧）：卡片五段流程区——五小格箭头横排（收/路/调/算/发）。
 * 数据＝run.py five 视图（可推导）：收=输入按 kind/subject 分类；路=绑定表命中本层 vs 子体；
 * 调=子体调用列表（叶子「无子体」）；算=函数名＋Σ最近调用耗时（仅此段可测——fn 调用计时，
 * formulas.* 轨迹接缺口 3 FunctionTracer 通道）；发=产出事件数＋背压。
 * 当前段＝该体最近调用迭代 % 5 高亮＋粒子流（段边界无引擎通道——core.py:146 单 fn 调用，
 * 高亮随迭代推进作节拍，非段级计时）。five 为 null（未激活占位）时渲染灰格。
 */
/**
 * 任务 17 缺口 5（⑤ 17 代表行/② VU-13）：算段函数标签 [A]-[D] 按本卡调用集族形态着色。
 * 数据＝run.py families（bodies[].families＝cards[].families 同源）：fn_trace 通道按调用栈
 * 归因到本卡的 formulas.* 族调用计数（体×族）；关态恒 {}——零标签零开销。
 * 着色与 FunctionTracer 族签同色板（.fam-A..D），卡片算段/追踪算段/面板行共用。
 */
function fnTagsHTML(families) {
  const keys = families ? Object.keys(families).sort() : [];
  if (!keys.length) return "";
  return '<span class="cf-tags">' + keys.map(function (key) {
    return '<span class="cf-tag fam-' + esc(key) + '" title="函数族 ' + esc(key) +
      " 调用 " + fmtNum(Number(families[key])) +
      ' 次（缺口 5：随缺口 3 通道采样归因）">[' + esc(key) + "×" +
      fmtNum(Number(families[key])) + "]</span>";
  }).join("") + "</span>";
}

// 任务 18 单元 5（①S5 viz，规范 L267-271）：原语五类字形（状态更新/统计/定时/产出/子体）
function primGlyph(name) {
  if (/^stat_/.test(name)) return { cls: "stat", text: "计" };
  if (/timer|schedul/.test(name)) return { cls: "timer", text: "时" };
  if (name === "emit") return { cls: "emit", text: "出" };
  if (/call_child|dispatch/.test(name)) return { cls: "child", text: "子" };
  return { cls: "state", text: "状" };
}

// 「算」段原语调用图标序列（cards[].five.compute.prims——run.py _body_recent_prims）
function primChipsHTML(prims) {
  const names = Object.keys(prims || {});
  if (!names.length) return "";
  return '<span class="prims">' + names.slice(0, 6).map(function (name) {
    const glyph = primGlyph(name);
    return '<i class="prim-chip p-' + glyph.cls + '" title="原语 ' + esc(name) +
      "×" + String(prims[name]) + '">' + glyph.text + "×" + String(prims[name]) + "</i>";
  }).join("") + "</span>";
}

function fiveCellsHTML(five, families) {
  if (!five) {
    return ["收", "路", "调", "算", "发"].map(function (key, index) {
      return '<span class="cf-cell cf-none"><i class="cf-k">' + key + "</i><b>—</b></span>" +
        (index < 4 ? '<i class="cf-arrow">→</i>' : "");
    }).join("");
  }
  const receive = five.receive || {};
  const route = five.route || {};
  const dispatch = five.dispatch || {};
  const compute = five.compute || {};
  const emit = five.emit || {};
  const current = Number(receive.iteration || 0) % 5;
  const kinds = Object.keys(receive.by_kind || {}).map(function (key) {
    return key + "×" + receive.by_kind[key];
  }).join(" ") || "无输入";
  const routeText = route.kind === "composite"
    ? "子体 " + Number(route.routed || 0) +
      (Number(route.unmatched || 0) ? "·未配 " + Number(route.unmatched) : "") +
      " vs 本层"
    : "本层直收";
  const childText = !dispatch.leaf && (dispatch.children || []).length
    ? dispatch.children.map(function (child) { return child.id + ":" + (child.routes ?? 0); }).join(" ")
    : "无子体";
  const backpressure = (emit.backpressure || []).reduce(function (sum, row) {
    return sum + Number(row.backpressure || 0);
  }, 0);
  const emitText = emit.latest_outputs === null || emit.latest_outputs === undefined
    ? "无产出"
    : "产出 " + emit.latest_outputs + (backpressure ? "·压 " + backpressure : "");
  const cells = [
    { key: "收", text: kinds, tip: "收段：输入按 kind/subject 分类（事件环近窗）" },
    { key: "路", text: routeText, tip: "路段：绑定表命中本层 vs 子体（叶子本层直收）" },
    { key: "调", text: childText, tip: "调段：子体调用列表（叶子「无子体」）" },
    { key: "算", text: (compute.fn || "fn") + " " + fmtNum(Number(compute.compute_ms || 0)) + "ms",
      tip: "算段：函数名＋Σ最近调用耗时（fn 调用计时）；[A]-[D] 标签＝本卡调用集族形态（缺口 5，随缺口 3 通道）；原语图标序列＝最近一帧原语增量（任务 18 单元 5）",
      extra: fnTagsHTML(families) + primChipsHTML(compute.prims) },
    { key: "发", text: emitText, tip: "发段：产出事件数＋产出流背压（bus stats）" },
  ];
  return cells.map(function (cell, index) {
    return '<span class="cf-cell' + (index === current ? " cf-on" : "") +
      '" title="' + esc(cell.tip) + '"><i class="cf-k">' + esc(cell.key) + "</i><b>" +
      esc(cell.text) + "</b>" + (cell.extra || "") + '<i class="cf-flow"></i></span>' +
      (index < 4 ? '<i class="cf-arrow">→</i>' : "");
  }).join("");
}

/* ---------- 任务 19：场动态数值层（F-DYN-04/06/07/08/10、V-DYN-01/02/06/07、V-OP-07、验收 #8） ---------- */
/* 数据源＝/api/graph 既有字段（stats.hot/stats.last、pool.throughput、pool.fill、
   注意力计数），配置单源＝graph.field（config/field.py）；纯表现层，同一卡片语法
   只加 CSS 变量与状态类（V-NO-17），不新增数据通道，不影响回测确定性。 */

// 热点分数采样：stats 直查＋复合体 children 一层（热点数据在复合体子体 state 内）
function fieldHotSamples(card) {
  const stats = card.stats && typeof card.stats === "object" ? card.stats : null;
  const samples = [];
  const collect = function (node) {
    if (!node || typeof node !== "object") return;
    if (node.hot && typeof node.hot === "object") {
      Object.keys(node.hot).forEach(function (sym) {
        const value = Number(node.hot[sym]);
        if (isFinite(value) && value > 0) samples.push(value);
      });
    }
    if (node.last && typeof node.last === "object" && isFinite(Number(node.last.score))) {
      samples.push(Number(node.last.score));
    }
    if (node.children && typeof node.children === "object") {
      Object.keys(node.children).forEach(function (key) { collect(node.children[key]); });
    }
  };
  collect(stats);
  return samples;
}

// 热点归一（0..1）：max×0.6＋mean×0.4 混合，除以 hot_norm（config 实测定标 ~1.4-2.1）
function fieldHotNorm(card, params) {
  const samples = fieldHotSamples(card);
  if (!samples.length) return 0;
  const max = Math.max.apply(null, samples);
  const mean = samples.reduce(function (a, b) { return a + b; }, 0) / samples.length;
  return Math.max(0, Math.min(1, (0.6 * max + 0.4 * mean) / (params.hot_norm || 3)));
}

// 通过率（V-DYN-07/F-DYN-08）＝pool.throughput.admitted/submitted（真实吞吐；未提交＝null）
function fieldPassRate(card) {
  const pool = card.pool && typeof card.pool === "object" ? card.pool : null;
  const thr = pool && pool.throughput ? pool.throughput : null;
  if (!thr) return null;
  const submitted = Number(thr.submitted || 0);
  if (submitted <= 0) return null;
  return Math.max(0, Math.min(1, Number(thr.admitted || 0) / submitted));
}

// 生效视图：modeOverride 跨 2s 轮询保持（F-DYN-10 运行时模式切换）
function fieldActiveView() {
  const field = state.graph && state.graph.field;
  if (!field || !field.params) return null;
  const override = state.field.modeOverride;
  if (override && field.mode_params && field.mode_params[override]) {
    return { mode: override, params: field.mode_params[override],
      layers: field.layer_inertia || {}, modes: field.modes || [override] };
  }
  return { mode: field.mode, params: field.params,
    layers: field.layer_inertia || {}, modes: field.modes || [field.mode] };
}

// 场动态层计算：每 2s pollGraph 后、renderColumns 前调用（DOM 无关，纯数值）
function computeFieldLayer() {
  const view = fieldActiveView();
  const field = state.field;
  field.mode = view ? view.mode : null;
  field.params = view ? view.params : null;
  field.layers = view ? view.layers : null;
  if (!view || !state.graph || !state.graph.cards) {
    field.cards = {};
    field.glow = 0;
    field.glowCard = null;
    return;
  }
  const params = view.params;
  const cards = {};
  let glowBest = 0;
  let glowCard = null;
  state.graph.cards.forEach(function (card) {
    const inertiaRaw = Number(view.layers[card.column]);
    // F-DYN-06/§4.6：列级惯性（bar 0.35 … fill 0.92），未知列回退默认
    const inertia = isFinite(inertiaRaw) ? inertiaRaw : (params.layer_inertia || 0.72);
    const attn = attentionFrac(card);
    const hot = fieldHotNorm(card, params);
    // 场值＝热点＋注意力加权（真实统计；V-DYN-01 热度、F-DYN-04 服务数）
    const fieldLocal = Math.max(0, Math.min(1, params.hot_gain * hot + params.attn_gain * attn));
    const pass = fieldPassRate(card);
    const pool = card.pool && typeof card.pool === "object" ? card.pool : null;
    const fillRaw = pool ? Number(pool.fill) : NaN;
    const fill = isFinite(fillRaw) ? Math.max(0, Math.min(1, fillRaw)) : 0;
    // F-DYN-04：引力强度与当前服务数正相关（attentionFrac，真实计数→暖色辉光 --fd-g）
    const gravity = Math.max(0, Math.min(1, params.gravity_gain * attn));
    // F-DYN-08/验收 #8：折叠压力＝通过率负反馈＋池容量（真实吞吐涌现，非预设）
    const hasPressure = pass !== null || fill > 0;
    const press = hasPressure
      ? Math.max(0, Math.min(1,
          params.collapse_pass_weight * (1 - (pass === null ? 1 : pass)) +
          params.collapse_capacity_weight * fill))
      : 0;
    const fold = hasPressure && press >= params.collapse_threshold;
    // V-DYN-01：热点光晕（最终透明度已乘 halo_max_alpha）
    const halo = Math.max(0, Math.min(1, hot * params.halo_gain)) * params.halo_max_alpha;
    // F-DYN-07/V-DYN-06：漂移幅＝场值×drift_amp，EMA 按 (1-惯性) 收敛（外层快内层慢）
    const ampT = params.drift_amp * fieldLocal;
    const prev = field.prev[card.id];
    const amp = prev === undefined ? ampT * (1 - inertia) : prev + (1 - inertia) * (ampT - prev);
    field.prev[card.id] = amp;
    // V-DYN-06：层差速周期＝基准×(0.45+1.3×惯性)（外层 ~3.8s，内层 ~7s）
    const dur = params.drift_period_ms * (0.45 + 1.3 * inertia);
    // V-DYN-07：流出速率＝outflow_min+(1-outflow_min)×通过率（无池/未提交＝1）
    const outflow = pass === null ? 1 : params.outflow_min + (1 - params.outflow_min) * pass;
    cards[card.id] = {
      field: fieldLocal, hot: hot, halo: halo, gravity: gravity,
      pass: pass, fill: fill, press: press, fold: fold,
      inertia: inertia, ampX: amp, ampY: amp * params.drift_vertical_ratio,
      dur: dur, outflow: outflow,
    };
    if (hot * params.halo_gain > glowBest) {
      glowBest = hot * params.halo_gain;
      glowCard = card;
    }
  });
  field.cards = cards;
  field.glowCard = glowCard ? glowCard.id : null;
  field.glow = Math.min(1, glowBest);
}

// V-DYN-01 画布背景光晕：跟随最强热点卡片的真实 DOM 位置（非随机）
function applyFieldGlow() {
  const wrap = $("canvas-wrap");
  if (!wrap) return;
  const field = state.field;
  if (!field.glowCard || !wrap.querySelector('.card[data-card="' + field.glowCard + '"]')) {
    wrap.style.setProperty("--field-glow", "0");
    return;
  }
  const el = wrap.querySelector('.card[data-card="' + field.glowCard + '"]');
  const wrapRect = wrap.getBoundingClientRect();
  const rect = el.getBoundingClientRect();
  const x = wrapRect.width > 0
    ? ((rect.left + rect.width / 2 - wrapRect.left) / wrapRect.width) * 100 : 20;
  const y = wrapRect.height > 0
    ? ((rect.top - wrapRect.top) / wrapRect.height) * 100 : 6;
  wrap.style.setProperty("--field-glow-x", x.toFixed(1) + "%");
  wrap.style.setProperty("--field-glow-y", y.toFixed(1) + "%");
  wrap.style.setProperty("--field-glow", Math.min(1, field.glow).toFixed(3));
}

// F-DYN-10：策略模式切换控件（顶栏 .controls 内动态注入，index.html 不动）
function buildFieldModeSwitch() {
  const controls = document.querySelector(".controls");
  if (!controls) return;
  const select = document.getElementById("field-mode");
  if (!select) {
    const el = document.createElement("select");
    el.id = "field-mode";
    el.title = "场动态策略模式（F-DYN-10）：动态参数按模式切换（config/field.py FIELD_MODES）";
    el.addEventListener("change", function () { applyFieldMode(this.value); });
    controls.insertBefore(el, controls.firstChild);
  }
  syncFieldModeSwitch();
}

function syncFieldModeSwitch() {
  const select = document.getElementById("field-mode");
  if (!select) return;
  const modes = state.field.params && state.graph.field ? state.graph.field.modes || [] : [];
  const current = state.field.mode;
  const wanted = modes.map(function (mode) {
    return '<option value="' + esc(mode) + '"' + (mode === current ? " selected" : "") +
      ">" + esc(mode) + "</option>";
  }).join("");
  if (select.innerHTML !== wanted) select.innerHTML = wanted;
  if (String(current) !== "null" && select.value !== String(current)) {
    select.value = String(current);
  }
}

// 运行时切换：改 modeOverride → 重算场层 → 重渲染（粒子随 graphDirty 链路重建取新速率）
function applyFieldMode(mode) {
  const field = state.graph && state.graph.field;
  if (!field || !field.mode_params || !field.mode_params[mode]) return;
  state.field.modeOverride = mode;
  computeFieldLayer();
  // 任务 18（P2-19 自定工程指标，D-47）：场模式切换触发源并入 rAF 合帧重绘
  // （每帧一次）；场光晕随排空回调在渲染后应用（原直调序保持）
  requestCanvasRender();
  if (!$("legend").classList.contains("hidden")) renderLegend();
}

function cardHTML(card, hue, portView) {
  const classes = ["card", "shape-" + card.shape, card.active ? "active" : "inactive"];
  if (state.selectedCard === card.id) classes.push("selected");
  if (card.children && card.children.length) classes.push("has-children");
  if (state.expandedCards.has(card.id)) classes.push("expanded");
  const pool = card.pool && typeof card.pool === "object" ? card.pool : null;
  if (pool) classes.push("has-pool");
  // S23：故障隔离态（graph.cards[].health：非 healthy 统一体红框脉冲，同池告警节奏）
  const health = card.health && typeof card.health === "object" ? card.health : null;
  if (health && health.status && health.status !== "healthy") classes.push("card-failed");
  // 任务 19：场动态折叠涌现（F-DYN-08）——真实吞吐压力超阈时压缩量化区（状态类，先例 card-failed）
  const fieldInfo = state.field.cards[card.id] || null;
  if (fieldInfo && fieldInfo.fold) classes.push("field-fold");
  const subs = card.subs.length ? card.subs.join(" · ") : "—";
  const prods = card.prods.length ? card.prods.join(" · ") : "—";
  const foot = card.active
    ? "state " + card.state_bytes + "B · 调用 " + card.calls.length
    : "未激活 · 虚线占位";
  const ring = card.timer
    ? '<div class="ring countdown" data-ring="' + esc(card.id) + '" style="--hue:' + hue + '">' +
      '<div class="ring-face"><span class="ring-sec">--</span><span class="ring-kind">' +
      esc(card.timer.kind) + "</span></div></div>"
    : '<div class="ring none" data-ring="' + esc(card.id) + '">' +
      '<div class="ring-face"><span class="ring-sec">无定时</span></div></div>';
  // M3：池告警徽标（alerts>0 时右上角红色脉冲）
  const alertBadge = pool && Number(pool.alerts || 0) > 0
    ? '<span class="pool-alert" title="池告警 ' + Number(pool.alerts) + ' 条">' +
      Number(pool.alerts) + "</span>"
    : "";
  // M3：卡片尺寸/辉光随填充度略增（内联变量，transform 不参与 11 列布局）
  // M5：--attn = 服务标的数归一化（注意力），驱动尺寸/辉光，不参与布局
  let styleVars = "--hue:" + hue + ";--attn:" + attentionFrac(card).toFixed(3);
  const pview = portView && portView.bodies ? portView.bodies[card.id] : null;
  const pinPorts = pview ? pview.in || [] : [];
  const poutPorts = pview ? pview.out || [] : [];
  if (pool) {
    const capacity = Number(pool.capacity);
    const count = Number(pool.count ?? 0);
    const fillRaw = Number(pool.fill);
    const fill = isFinite(fillRaw)
      ? Math.max(0, Math.min(1, fillRaw))
      : (isFinite(capacity) && capacity > 0 ? Math.max(0, Math.min(1, count / capacity)) : 0);
    styleVars += ";--pool-fill:" + fill.toFixed(3) +
      ";--pool-scale:" + (1 + fill * 0.012).toFixed(4);
  }
  // 任务 19：场动态卡级变量（V-DYN-01/02/06/07、V-OP-07、F-DYN-04/07/08）——
  // 光晕透明度/漂移振幅/层差速周期/引力辉光/折叠过渡，全部由 computeFieldLayer 预计算
  if (fieldInfo) {
    styleVars += ";--fd-hot:" + fieldInfo.halo.toFixed(3) +
      ";--fd-ax:" + fieldInfo.ampX.toFixed(2) + "px" +
      ";--fd-ay:" + fieldInfo.ampY.toFixed(2) + "px" +
      ";--fd-dur:" + Math.round(fieldInfo.dur) + "ms" +
      ";--fd-g:" + fieldInfo.gravity.toFixed(3);
  }
  if (state.field.params) {
    styleVars += ";--fd-fold-t:" + Math.round(state.field.params.fold_transition_ms) + "ms";
  }
  return (
    '<div class="' + classes.join(" ") + '" data-card="' + esc(card.id) +
    '" style="' + styleVars + '">' +
    portStrip(pinPorts, "in") +
    alertBadge +
    // VU-01 卡片四区之一·顶部区：名/角色（+下方唯一签名——缺口 15）
    '<div class="card-top" title="顶部区（VU-01 卡片四区之一）：统一体名/角色；下方唯一签名"><span class="card-name">' + esc(card.name) +
    '</span><span class="card-role">' + esc(card.role) + "</span></div>" +
    // S4（任务 17 缺口 15）：卡片顶部显示唯一签名（2.5 只有一种函数签名）
    '<div class="card-sig" title="唯一签名（S4）：只有一种函数签名 (S_b×ℰ)→(S_b×ℰ)＝fn(state,[events])→(state,[events])">(S_b×ℰ)→(S_b×ℰ)</div>' +
    '<div class="card-id">' + esc(card.id) + "</div>" +
    // S23：进程分区徽标（graph.cards[].partition；双进程图上标出 proc_a/proc_b 归属）
    (card.partition
      ? '<div class="card-part part-' + esc(card.partition) +
        '" title="进程分区：' + esc(card.partition) + '">分区 ' +
        esc(String(card.partition).replace(/^proc_/, "")) + "</div>"
      : "") +
    cardBadges(card) +
    '<div class="flow"><span class="flow-k">订阅</span><span class="flow-v">' + esc(subs) + "</span></div>" +
    '<div class="flow"><span class="flow-k">产出</span><span class="flow-v">' + esc(prods) + "</span></div>" +
    // 任务 17 缺口 1：卡片六槽摘要区（业务 S1/S2；VU-02 与 SixSlotViewer 同源——
    // card.slots 与 bodies[].slots 为 run.py 同一 six_slot_view 产物，3×2 网格槽名+字节）
    '<div class="card-slots" title="六槽摘要 L/E/C/B/S/V（VU-02：与 SixSlotViewer 同源）">' +
      (card.slots && card.slots.slots
        ? card.slots.slots.map(function (slot) {
            return '<span class="cs-cell cs-' + esc(slot.key) + (slot.empty ? " cs-empty" : "") +
              '" title="' + esc(slot.key) + " " + esc(slot.name) + "：" + esc(slot.summary) + '">' +
              esc(slot.key) + "<b>" + (slot.empty ? "空" : String(slot.bytes) + "B") + "</b></span>";
          }).join("")
        : "") +
      "</div>" +
    // 任务 17 缺口 6（S3/VU-03）：卡片五段流程区（四区之下部五段；VU-01 四区之一）
    // 缺口 5：fiveCellsHTML 第二参＝card.families——算段 [A]-[D] 标签按本卡调用集族形态着色
    '<div class="card-five" title="五段流程 收/路/调/算/发（VU-03）：可推导数据；段边界无引擎通道——仅算段耗时可测">' +
      fiveCellsHTML(card.five, card.families) +
      "</div>" +
    cardChildren(card) +
    poolBlock(pool, card.id) +
    // M6：每卡三类动画统计（收发分布 / 频率分布 / 耗时分布），文字折叠后仍持续运动
    // 画布由 ops.js 的 CARD_VIZ 配置生成：新增一种分布只加配置，不复制卡片模板
    '<div class="card-viz">' +
    (window.CARD_VIZ || []).map(function (viz) {
      return '<div class="cv"><span class="cv-k">' + esc(viz.label) + "</span>" +
        '<canvas class="cv-c" data-viz="' + esc(viz.key) + '" data-card="' + esc(card.id) +
        '" width="120" height="22"></canvas></div>';
    }).join("") +
    "</div>" +
    statsBlock(card) +
    portStrip(poutPorts, "out") +
    '<div class="card-foot">' + esc(foot) + "</div>" +
    ring +
    "</div>"
  );
}

// ===== 任务 18（P2-19 画布性能）自定工程指标，D-47 更正 =====
// 自定性能目标（不作为文档达标判据，D-47 更正）：
// ① 视口裁剪/虚拟化——画布只渲染可视区卡片＋边：视口外卡片不挂载（剔除段
//    以等高占位块 .card-cull 保持列高），缓冲边距 CULL_BUFFER 防滚动闪现；
//    可视集以滚动视口（#canvas-wrap）为准；卡片语法不变（cardHTML 原样复用）；
//    drawLinks 的 elements 表仅含挂载卡 → 只画可视卡之间的边（可视边）；
//    估高——已实测卡用实测高（精确）；未实测卡用本列已实测卡的均值（同质
//    列——如压测 N 体同型卡——均值即精确，深滚估位零漂移；尚无实测时兜底
//    CULL_FALLBACK_H），并在 [视口顶, 视口底+前瞻] 区域内首见先挂载实测
//    （区域实测：滚动接近时即时实测，DOM 恒有界；实测高变化（展开/折叠）
//    下帧重测收敛）；
// ② rAF 合帧批量重绘——滚动/resize/数据同步等多触发源经 requestCanvasRender
//    合并为每帧一次重绘（脏位＋单飞 rAF）；window.__DS_RAF_BATCHED 为合帧
//    排空计数（测试可断言）。
const CULL_BUFFER = 260;      // 视口四周缓冲（px）：缓冲圈内卡片仍挂载，防滚动闪现
const CULL_AHEAD = 3;         // 未实测卡区域前瞻屏数：视口底下约 3 屏内的未实测卡
                               // 先挂载实测（滚动接近前完成实测，DOM 恒有界）
const CULL_FALLBACK_H = 156;  // 本列尚无任何实测高时的兜底估高＝.card min-height
                               // （首帧即被实测高取代，不进入稳态路径）
let canvasRenderQueued = false;
window.__DS_RAF_BATCHED = 0;  // 任务 18：rAF 合帧排空计数（测试可断言）

function cardEstHeight(id, avgH) {
  // 裁剪估算高：上次实测（measureCardHeights 缓存，精确值）优先；
  // 未实测卡用本列已实测卡的均值 avgH（同质列即精确值），无实测兜底
  const cached = state.cardH[id];
  if (cached && cached > 0) return cached;
  return avgH && avgH > 0 ? avgH : CULL_FALLBACK_H;
}

function measureCardHeights() {
  // 挂载卡实测高入缓存（裁剪估算数据源）；剔除卡无 DOM——保守低估兜底
  $("columns").querySelectorAll(".card[data-card]").forEach(function (el) {
    const h = el.getBoundingClientRect().height;
    if (h > 0) state.cardH[el.dataset.card] = h;
  });
}

function requestCanvasRender() {
  // 任务 18（P2-19 自定工程指标，D-47）：rAF 合帧——多触发源（滚动/resize/
  // 数据同步/场模式切换）合并为每帧一次重绘；排空回调内渲染后应用场光晕
  // （原 pollGraph/applyFieldMode 直调序保持——applyFieldGlow 仍在
  // renderColumns 之后）
  if (canvasRenderQueued) return;
  canvasRenderQueued = true;
  requestAnimationFrame(function () {
    canvasRenderQueued = false;
    if (!state.graph) return;
    window.__DS_RAF_BATCHED += 1;
    renderColumns(state.graph);
    applyFieldGlow();
  });
}

function renderColumns(graph) {
  const wrap = $("canvas-wrap");
  const cols = $("columns");
  const left = wrap.scrollLeft;
  const top = wrap.scrollTop;
  // 任务 18（P2-19 画布性能·自定工程指标，D-47 更正）：视口裁剪/虚拟化——
  // 只挂载可视区（含 CULL_BUFFER 缓冲圈）卡片，视口外卡片不挂载；剔除段以
  // 等高占位块 .card-cull 保持列高与滚动条稳定（剔除卡用其实测高——精确
  // 等高，滚动条零跳动）；估算纵位：已实测卡用实测高，未实测卡用本列已实测
  // 卡的均值（同质列即精确——深滚估位零漂移；无实测兜底 CULL_FALLBACK_H）；
  // 未实测卡在 [视口顶, 视口底+前瞻] 区域内首见先挂载实测（区域实测——滚动
  // 接近前完成实测，DOM 恒有界）；卡片语法不变（cardHTML 原样复用——剔除的
  // 是挂载不是卡片模板）；drawLinks 的 elements 表仅含挂载卡 → 只画可视卡
  // 之间的边（可视边）。
  const viewTop = top - CULL_BUFFER;
  const viewBottom = top + wrap.clientHeight + CULL_BUFFER;
  const aheadBottom = viewBottom + CULL_AHEAD * wrap.clientHeight; // 未实测卡前瞻挂载下界
  state.cardPos = {};
  cols.innerHTML = graph.columns
    .map(function (col, index) {
      const hue = HUES[index % HUES.length];
      const cards = graph.cards.filter(function (card) {
        return card.column === col.key;
      });
      // S24：绩效列头拦截徽章（风控审计入口；计数由 renderAudit 每帧刷新）
      const auditSlot = col.key === "metrics"
        ? '<span class="col-audit-badge hidden" id="col-audit-badge">0</span>'
        : "";
      let html =
        '<div class="column" style="--hue:' + hue + '">' +
        '<div class="col-head"><span class="col-index">' +
        String(index + 1).padStart(2, "0") + "</span><span>" + esc(col.title) +
        "</span>" + auditSlot + '<span class="col-count">' + cards.length + "</span></div>";
      // 任务 18：本列已实测卡的均值——未实测卡的估高（同质列即精确值）
      let sumH = 0;
      let cntH = 0;
      cards.forEach(function (card) {
        const measured = state.cardH[card.id];
        if (measured && measured > 0) { sumH += measured; cntH += 1; }
      });
      const avgH = cntH > 0 ? sumH / cntH : 0;
      let culledH = 0;        // 连续剔除段累计估高（含 18px 卡间距）
      let culledCount = 0;    // 连续剔除段卡数
      let y = 0;              // 列内估算纵位
      const flushCulled = function () {
        if (culledCount > 0) {
          html += '<div class="card-cull" data-cull="' + culledCount +
            '" style="height:' + Math.round(culledH) + 'px"></div>';
          culledH = 0;
          culledCount = 0;
        }
      };
      cards.forEach(function (card) {
        const h = cardEstHeight(card.id, avgH);
        // 所有卡（含剔除卡）记列内估算纵位——scrollToCard 剔除卡路径的估位源
        state.cardPos[card.id] = { top: y, h: h };
        // 任务 18：未实测卡首见先挂载实测（零漏挂保证：区域实测——视口内＋
        // 前瞻区内先实测；已实测卡按可视窗口裁剪）
        const unknown = !state.cardH[card.id];
        const visible = y + h >= viewTop &&
          y <= (unknown ? aheadBottom : viewBottom);
        if (visible) {
          flushCulled();
          html += cardHTML(card, hue, graph.ports);
        } else {
          culledH += h + 18;
          culledCount += 1;
        }
        y += h + 18;
      });
      flushCulled();
      return html + "</div>";
    })
    .join("");
  wrap.scrollLeft = left;
  wrap.scrollTop = top;
  // 任务 18（P2-19 自定工程指标，D-47）：挂载卡实测高入缓存——下一次裁剪
  // 估算的数据源（卡高随展开/池/统计变化，逐渲染收敛）
  measureCardHeights();
  // 任务 17 缺口 6（S3）：五段区随该体迭代推进闪一次（复用缺口 15 flash 模式：remove→reflow→add）
  graph.cards.forEach(function (card) {
    if (!card.five) return;
    const iter = Number(card.five.receive.iteration || 0);
    const prev = state.fiveIter[card.id];
    state.fiveIter[card.id] = iter;
    if (prev === undefined || prev === iter) return;
    const el = cols.querySelector('[data-card="' + card.id + '"] .card-five');
    if (el) {
      el.classList.remove("flash");
      void el.getBoundingClientRect();
      el.classList.add("flash");
      setTimeout(function () {
        el.classList.remove("flash");
      }, 620);
    }
  });
  // 任务 18 单元 5（①S5 viz，规范 L267-271）：L 槽变更高亮/S 槽累加高亮——
  // 六槽槽格字节与上一帧对比，变化槽格闪一次（复用缺口 6 flash 模式：remove→reflow→add）
  graph.cards.forEach(function (card) {
    const slots = card.slots && card.slots.slots;
    if (!slots) return;
    const prev = state.slotBytes[card.id] || {};
    const next = {};
    slots.forEach(function (slot) {
      const value = String(slot.bytes);
      next[slot.key] = value;
      if (prev[slot.key] !== undefined && prev[slot.key] !== value) {
        const el = cols.querySelector('[data-card="' + card.id + '"] .cs-' + slot.key);
        if (el) {
          el.classList.remove("slot-flash");
          void el.getBoundingClientRect();
          el.classList.add("slot-flash");
          setTimeout(function () {
            el.classList.remove("slot-flash");
          }, 620);
        }
      }
    });
    state.slotBytes[card.id] = next;
  });
  // 连线重排不另起 RAF：标记脏位，由 ops.js 的唯一渲染循环统一排空
  state.graphDirty = true;
}

window.drainGraphDirty = function drainGraphDirty() {
  if (!state.graphDirty) return;
  state.graphDirty = false;
  drawLinks();
};

// S23：三次贝塞尔 De Casteljau 取段（跨进程连线中点断开用）
function bezSplit(x1, y1, cx1, cy1, cx2, cy2, x2, y2, t) {
  const ax = x1 + (cx1 - x1) * t;
  const ay = y1 + (cy1 - y1) * t;
  const bx = cx1 + (cx2 - cx1) * t;
  const by = cy1 + (cy2 - cy1) * t;
  const cx = cx2 + (x2 - cx2) * t;
  const cy = cy2 + (y2 - cy2) * t;
  const dx = ax + (bx - ax) * t;
  const dy = ay + (by - ay) * t;
  const ex = bx + (cx - bx) * t;
  const ey = by + (cy - by) * t;
  const fx = dx + (ex - dx) * t;
  const fy = dy + (ey - dy) * t;
  return {
    left: { x1: x1, y1: y1, cx1: cx1, cy1: cy1, cx2: dx, cy2: dy, x2: fx, y2: fy },
    right: { x1: fx, y1: fy, cx1: ex, cy1: ey, cx2: cx, cy2: cy, x2: x2, y2: y2 },
    mid: { x: fx, y: fy },
  };
}

function segPath(seg) {
  return "M" + seg.x1 + "," + seg.y1 +
    " C" + seg.cx1 + "," + seg.cy1 + " " + seg.cx2 + "," + seg.cy2 +
    " " + seg.x2 + "," + seg.y2;
}

function drawLinks() {
  const graph = state.graph;
  const cols = $("columns");
  const svg = $("links");
  if (!graph) return;
  const origin = cols.getBoundingClientRect();
  const width = cols.scrollWidth;
  const height = cols.scrollHeight;
  svg.setAttribute("width", width);
  svg.setAttribute("height", height);
  svg.setAttribute("viewBox", "0 0 " + width + " " + height);

  const elements = new Map();
  cols.querySelectorAll(".card").forEach(function (el) {
    elements.set(el.dataset.card, el);
  });
  const columnIndex = new Map(
    graph.columns.map(function (col, index) {
      return [col.key, index];
    })
  );
  const semantics = new Map(
    (graph.streams || []).map(function (spec) {
      return [spec.name, spec.semantics];
    })
  );
  // §15.6：连线必须接到端口标记；匹配失败边红色虚线 + E-PORT 错误码 tooltip
  const portEls = new Map();
  cols.querySelectorAll(".pmark").forEach(function (el) {
    const host = el.closest(".card");
    if (!host) return;
    portEls.set(el.dataset.side + "|" + host.dataset.card + "|" + el.dataset.stream, el);
  });
  const dimRule = { S: "E-PORT-01", K: "E-PORT-02", M: "E-PORT-03", V: "E-PORT-04" };
  const badEdges = new Map();
  (graph.ports && graph.ports.edges ? graph.ports.edges : []).forEach(function (edge) {
    if (edge && !edge.valid) {
      badEdges.set(edge.stream + "|" + edge.from + "|" + edge.to, edge);
    }
  });

  const parts = [];
  graph.cards.forEach(function (src) {
    const srcEl = elements.get(src.id);
    if (!srcEl) return;
    src.prods.forEach(function (stream) {
      const sem = semantics.get(stream) || "Snapshot";
      const hue = streamHue(stream);
      graph.cards.forEach(function (dst) {
        if (!dst.subs.includes(stream)) return;
        if (dst.id === src.id) return;
        const srcCol = columnIndex.get(src.column);
        const dstCol = columnIndex.get(dst.column);
        const dstEl = elements.get(dst.id);
        if (!dstEl) return;
        const a = srcEl.getBoundingClientRect();
        const b = dstEl.getBoundingClientRect();
        // 连线接到端口标记：起点=源卡底边输出标记，终点=目标卡顶边输入标记（无标记退回边缘）
        const outMark = portEls.get("out|" + src.id + "|" + stream);
        const inMark = portEls.get("in|" + dst.id + "|" + stream);
        const x1 = outMark
          ? outMark.getBoundingClientRect().left + 4 - origin.left
          : a.right - origin.left;
        const y1 = outMark ? a.bottom - origin.top : a.top - origin.top + a.height / 2;
        const x2 = inMark
          ? inMark.getBoundingClientRect().left + 4 - origin.left
          : b.left - origin.left;
        const y2 = inMark ? b.top - origin.top : b.top - origin.top + b.height / 2;
        const dx = Math.max(24, Math.abs(x2 - x1) * 0.45);
        const path =
          "M" + x1 + "," + y1 +
          " C" + (x1 + dx) + "," + y1 + " " + (x2 - dx) + "," + y2 +
          " " + x2 + "," + y2;
        const bad = badEdges.get(stream + "|" + src.id + "|" + dst.id);
        // 线型按载荷语义区分：Snapshot 实线、Delta 点线、Command 虚线、旁路点线；
        // 匹配失败边红色虚线，tooltip 携带 S/K/M/V → E-PORT-01..04 错误码
        const dash = bad
          ? ' stroke-dasharray="4 4"'
          : sem === "Delta"
            ? ' stroke-dasharray="5 4"'
            : sem === "Command"
              ? ' stroke-dasharray="2 5"'
              : "";
        const bypass = stream.indexOf("ctl") === 0 || sem === "Command";
        const stroke = bad ? "#e5484d" : "hsl(" + hue + " 65% 60%)";
        const attrs = 'data-stream="' + esc(stream) + '" data-sem="' + esc(sem) +
          '" data-src="' + esc(src.id) + '" data-dst="' + esc(dst.id) +
          '" data-hue="' + hue + '" data-layer="' + (srcCol == null ? 0 : srcCol) + '"';
        const titleText = bad
          ? stream + " · 端口匹配失败 " + (dimRule[bad.dim] || "E-PORT") +
            "（" + (bad.dim || "?") + " 维） · " + src.id + " → " + dst.id
          : stream + " · " + sem + " · " + src.id + " → " + dst.id;
        // S23：跨进程连线（src/dst 分属不同 partition）→ 中点断开并标 ══╳══；
        // 两段共享全部 data-*，选中/悬停高亮与粒子轨迹不受影响
        if (src.partition && dst.partition && src.partition !== dst.partition) {
          const split = bezSplit(x1, y1, x1 + dx, y1, x2 - dx, y2, x2, y2, 0.5);
          const left = bezSplit(x1, y1, x1 + dx, y1, x2 - dx, y2, x2, y2, 0.42).left;
          const right = bezSplit(x1, y1, x1 + dx, y1, x2 - dx, y2, x2, y2, 0.58).right;
          const xtitle = esc(titleText + " · 跨进程 " + src.partition + " → " + dst.partition);
          [left, right].forEach(function (seg) {
            parts.push(
              '<path class="link link-xproc' + (bypass ? " link-bypass" : "") +
              '" ' + attrs +
              ' d="' + segPath(seg) + '" fill="none" stroke="#d29922"' +
              ' stroke-width="1.2" opacity="0.8" stroke-dasharray="6 5">' +
              "<title>" + xtitle + "</title></path>"
            );
          });
          parts.push(
            '<text class="link-xproc-mark" x="' + split.mid.x + '" y="' + split.mid.y +
            '" text-anchor="middle" dominant-baseline="middle">══╳══<title>' +
            xtitle + "</title></text>"
          );
          return;
        }
        parts.push(
          '<path class="link link-' + esc(sem.toLowerCase()) +
          (bypass ? " link-bypass" : "") + (bad ? " link-invalid" : "") +
          '" ' + attrs +
          ' d="' + path + '" fill="none" stroke="' + stroke +
          '" stroke-width="' + (bad ? "1.4" : "1") + '" opacity="' +
          (bad ? "0.85" : "0.34") + '"' + dash + ">" +
          "<title>" + esc(titleText) + "</title></path>"
        );
      });
    });
  });
  // VU-19/V5-7（任务 17 缺口 14）：原始边界开关——打开时对每条消除记录在画布重现
  // 被消除容器的原始虚线框（removed 体）与原始进出边（in_stream 生产者 → 虚线框 → rewired 下游）；
  // 上游或下游已不可追溯（级联消除等）时该记录仅由消除记录列表承载，不画虚线框
  if (state.rawBoundary) {
    (Array.isArray(state.linter && state.linter.eliminations)
      ? state.linter.eliminations
      : []
    ).forEach(function (rec) {
      if (!rec || !rec.removed) return;
      const inStream = String(rec.in_stream || "");
      const outStream = String(rec.out_stream || "");
      const rewired = asList(rec.rewired);
      const ups = [];
      if (inStream) {
        graph.cards.forEach(function (c) {
          if (!c.prods || c.prods.indexOf(inStream) < 0) return;
          const el = elements.get(c.id);
          if (!el) return;
          const r = el.getBoundingClientRect();
          ups.push({ x: r.left + r.width / 2 - origin.left, y: r.bottom - origin.top });
        });
      }
      const downs = [];
      rewired.forEach(function (row) {
        const el = elements.get(String(row.body || ""));
        if (!el) return;
        const r = el.getBoundingClientRect();
        downs.push({ x: r.left + r.width / 2 - origin.left, y: r.top - origin.top });
      });
      if (!ups.length || !downs.length) return;
      const mx = (ups[0].x + downs[0].x) / 2;
      const my = (ups[0].y + downs[0].y) / 2;
      const w = Math.max(96, String(rec.removed).length * 7 + 28);
      const h = 34;
      const title = esc("原始边界（V5-7）: " + rec.removed + " · " + inStream + " → " + outStream +
        (rec.equivalent === false ? " · 非等价消除" : " · 等价消除") +
        " · 重连 " + rewired.length + " 条");
      // 原始虚线框：被消除容器 removed 的原始边界（框内标注体名与进出流）
      parts.push(
        '<rect class="ghost-frame" x="' + (mx - w / 2) + '" y="' + (my - h / 2) +
        '" width="' + w + '" height="' + h + '" rx="6" fill="rgba(13,22,35,0.72)"' +
        ' stroke="#9db4cc" stroke-dasharray="5 4" stroke-width="1"><title>' + title + "</title></rect>" +
        '<text class="ghost-frame-label" x="' + mx + '" y="' + (my - 3) +
        '" text-anchor="middle">' + esc(rec.removed) + "<title>" + title + "</title></text>" +
        '<text class="ghost-frame-label ghost-frame-sub" x="' + mx + '" y="' + (my + 11) +
        '" text-anchor="middle">' + esc(inStream) + "→" + esc(outStream) + "<title>" + title + "</title></text>"
      );
      // 原始进边：上游 → 虚线框顶边（in_stream 原始订阅）
      ups.forEach(function (p) {
        const dx = Math.max(20, Math.abs(mx - p.x) * 0.4);
        parts.push(
          '<path class="link ghost-edge" d="M' + p.x + "," + p.y +
          " C" + (p.x + dx) + "," + p.y + " " + (mx - dx) + "," + (my - h / 2) +
          " " + mx + "," + (my - h / 2) + '" fill="none" stroke="hsl(' + streamHue(inStream) +
          ' 65% 60%)" stroke-width="1.2" stroke-dasharray="4 4" opacity="0.75"><title>' +
          title + "</title></path>"
        );
      });
      // 原始出边：虚线框底边 → 各 rewired 下游（out_stream 原始生产）
      downs.forEach(function (p) {
        const dx = Math.max(20, Math.abs(p.x - mx) * 0.4);
        parts.push(
          '<path class="link ghost-edge" d="M' + mx + "," + (my + h / 2) +
          " C" + (mx + dx) + "," + (my + h / 2) + " " + (p.x - dx) + "," + p.y +
          " " + p.x + "," + p.y + '" fill="none" stroke="hsl(' + streamHue(outStream) +
          ' 65% 60%)" stroke-width="1.2" stroke-dasharray="4 4" opacity="0.75"><title>' +
          title + "</title></path>"
        );
      });
    });
  }
  // S4（任务 17 缺口 15）：主画布「引擎」抽象框——框内标注唯一签名，箭头指向顶层激活卡片
  // （iterate 只调顶层 fn，未激活虚线占位不画箭头）；卡片顶部签名行由 cardHTML 的 .card-sig 承载；
  // 调用箭头随迭代推进闪烁（renderTopbar 检出迭代变化 → #links 加 flash 类）
  const engineTargets = [];
  graph.cards.forEach(function (c) {
    if (!c.active) return;
    const el = elements.get(c.id);
    if (!el) return;
    const r = el.getBoundingClientRect();
    engineTargets.push({ x: r.left + r.width / 2 - origin.left, y: r.top - origin.top });
  });
  if (engineTargets.length) {
    const xs = engineTargets.map(function (p) { return p.x; });
    const ex = (Math.min.apply(null, xs) + Math.max.apply(null, xs)) / 2;
    const bw = 302;
    const bh = 34;
    const by = 4;
    const etitle = "引擎抽象框（S4）: Engine.iterate 每帧按层调用顶层统一体 fn · 唯一签名 (S_b×ℰ)→(S_b×ℰ) · 顶层激活 " +
      engineTargets.length + " 统一体";
    parts.push(
      '<defs><marker id="earrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="rgba(140,180,255,0.85)"></path></marker></defs>' +
      '<rect class="ebox" x="' + (ex - bw / 2) + '" y="' + by + '" width="' + bw + '" height="' + bh + '" rx="7"><title>' + esc(etitle) + "</title></rect>" +
      '<text class="ebox-label" x="' + ex + '" y="' + (by + 14) + '" text-anchor="middle">⚡ 引擎 Engine.iterate<title>' + esc(etitle) + "</title></text>" +
      '<text class="ebox-label ebox-sub" x="' + ex + '" y="' + (by + 27) + '" text-anchor="middle">唯一签名 (S_b×ℰ)→(S_b×ℰ) · 调用顶层激活 ' + engineTargets.length + " 统一体<title>" + esc(etitle) + "</title></text>"
    );
    engineTargets.forEach(function (p) {
      const dx = Math.max(18, Math.abs(p.x - ex) * 0.35);
      parts.push(
        '<path class="ecall" d="M' + ex + "," + (by + bh) +
        " C" + (ex + dx) + "," + (by + bh + 12) + " " + (p.x - dx) + "," + (p.y - 14) +
        " " + p.x + "," + (p.y - 3) + '" fill="none" marker-end="url(#earrow)"><title>' + esc(etitle) + "</title></path>"
      );
    });
  }
  svg.innerHTML = parts.join("");
  // S24：连线重排会整体重建 SVG，在飞红粒子覆盖层随之消失：终止飞行（徽章/闪红不受影响）
  state.auditFlight = null;
  startParticles();
  applyVisualFocus();
}

/* ---------- M5 贝塞尔流动粒子 ---------- */

const particles = { items: [], last: performance.now() };

function stopParticles() {
  particles.items = [];
}

/**
 * 沿每条连线生成 2–3 个粒子：颜色 = 上游 schema，速度随层号增加（惯性差异）。
 * 暂停时粒子停止移动，但保持当前位置，交互不受影响。
 */
function startParticles() {
  stopParticles();
  const svg = $("links");
  if (!svg) return;
  const paths = Array.prototype.slice.call(svg.querySelectorAll("path.link"), 0, 60);
  if (!paths.length) return;
  const NS = "http://www.w3.org/2000/svg";
  const group = document.createElementNS(NS, "g");
  group.setAttribute("class", "particles");
  const items = [];
  paths.forEach(function (path, index) {
    let length = 0;
    try {
      length = path.getTotalLength();
    } catch (err) {
      length = 0;
    }
    if (!length) return;
    const hue = Number(path.dataset.hue || 205);
    const layer = Number(path.dataset.layer || 0);
    // 任务 19（V-DYN-02/07）：流速按场梯度×流出速率调制——路径携带 data-src/data-dst
    // （drawLinks :840 区段注入，S23 分流段共享），src/dst 查场层卡值；真实场数据非随机
    const fParams = state.field.params;
    const srcInfo = path.dataset.src ? state.field.cards[path.dataset.src] : null;
    const dstInfo = path.dataset.dst ? state.field.cards[path.dataset.dst] : null;
    const grad = (srcInfo ? srcInfo.field : 0) - (dstInfo ? dstInfo.field : 0);
    const fieldFactor = fParams
      ? (1 + grad * fParams.gradient_gain) * (srcInfo ? srcInfo.outflow : 1)
      : 1;
    const count = length > 320 ? 3 : 2;
    for (let k = 0; k < count; k += 1) {
      const dot = document.createElementNS(NS, "circle");
      dot.setAttribute("r", k === 0 ? "2.2" : "1.7");
      dot.setAttribute("class", "particle");
      dot.setAttribute("fill", "hsl(" + hue + " 80% 66%)");
      dot.dataset.stream = path.dataset.stream || "";
      group.appendChild(dot);
      items.push({
        el: dot,
        path: path,
        length: length,
        t: (index * 0.13 + k / count) % 1,
        // 越下游的层惯性越大、粒子越快（对应 spec「不同层漂移速度不同」）；
        // 任务 19：×fieldFactor——场梯度加减速（V-DYN-02）＋通过率流出减速（V-DYN-07）
        speed: (0.00016 + layer * 0.000014 + (index % 3) * 0.00002) * fieldFactor,
      });
    }
  });
  if (!items.length) return;
  svg.appendChild(group);
  particles.items = items;
  particles.last = performance.now();
}

/**
 * 唯一渲染循环由 ops.js 的 requestAnimationFrame 驱动；这里只做位置推进，
 * 不再自己起第二套 RAF，保证「单界面单渲染循环」。
 */
function drawParticles(now) {
  const dt = Math.min(120, now - particles.last);
  particles.last = now;
  const replaying = window.OPS && OPS.mode === "replay";
  if ((state.paused && !replaying) || !state.motion || document.hidden) return;
  particles.items.forEach(function (item) {
    item.t = (item.t + item.speed * dt) % 1;
    const point = item.path.getPointAtLength(item.length * item.t);
    item.el.setAttribute("cx", point.x);
    item.el.setAttribute("cy", point.y);
  });
  // S24：拦截红粒子（风控卡 → 绩效列头徽章）：同一循环推进，飞完移除覆盖层
  if (state.auditFlight) {
    let alive = 0;
    state.auditFlight.items.forEach(function (item) {
      item.t += item.speed * dt;
      if (item.t < 0) { alive += 1; return; }
      if (item.t > 1) return;
      const point = item.path.getPointAtLength(item.length * item.t);
      item.el.setAttribute("cx", point.x);
      item.el.setAttribute("cy", point.y);
      item.el.setAttribute("opacity", "1");
      alive += 1;
    });
    if (!alive) {
      const group = state.auditFlight.group;
      if (group.parentNode) group.parentNode.removeChild(group);
      state.auditFlight = null;
    }
  }
}
window.drawParticles = drawParticles;

/* ---------- M5 聚焦联动（卡片/事件/定时器/粒子） ---------- */

function relatedCards(cardId) {
  const related = new Set();
  const graph = state.graph;
  if (!graph || !cardId) return related;
  const card = graph.cards.find(function (item) { return item.id === cardId; });
  if (!card) return related;
  related.add(card.id);
  graph.cards.forEach(function (other) {
    if (other.id === card.id) return;
    const downstream = card.prods.some(function (stream) {
      return other.subs.indexOf(stream) >= 0;
    });
    const upstream = card.subs.some(function (stream) {
      return other.prods.indexOf(stream) >= 0;
    });
    if (downstream || upstream) related.add(other.id);
  });
  return related;
}

/**
 * 统一应用聚焦态：选中卡片 → 上下游卡片与连线；事件 → 流与粒子高亮；
 * 定时器 → 卡片定时环高亮。所有状态都来自用户点击，不改变引擎状态。
 */
function applyVisualFocus() {
  const graph = state.graph;
  const stream = state.highlightStream;
  const focusId = state.focusBody || state.selectedCard;
  const related = focusId ? relatedCards(focusId) : null;
  const cards = graph ? graph.cards : [];
  const byId = new Map(cards.map(function (card) { return [card.id, card]; }));

  $("columns").querySelectorAll(".card").forEach(function (el) {
    const id = el.dataset.card;
    const card = byId.get(id);
    let dim = false;
    const touchesStream = Boolean(stream && card &&
      (card.subs.indexOf(stream) >= 0 || card.prods.indexOf(stream) >= 0));
    el.classList.toggle("stream-hl", touchesStream);
    if (stream) dim = !touchesStream;
    if (related) dim = dim || !related.has(id);
    el.classList.toggle("related", Boolean(related && related.has(id) && id !== focusId));
    el.classList.toggle("focus-card", Boolean(focusId && id === focusId));
    el.classList.toggle("dim", dim);
  });

  $("links").querySelectorAll("path.link").forEach(function (path) {
    const name = path.dataset.stream || "";
    let dim = false;
    let hl = false;
    if (stream) {
      dim = name !== stream;
      hl = name === stream;
    }
    if (related) {
      const touch = related.has(path.dataset.src) || related.has(path.dataset.dst);
      if (!touch) dim = true;
      else if (!stream) hl = true;
    }
    path.classList.toggle("dim", dim);
    path.classList.toggle("hl", hl);
  });

  $("links").querySelectorAll(".particle").forEach(function (dot) {
    const dim = Boolean(stream && dot.dataset.stream !== stream);
    dot.classList.toggle("dim", dim);
  });

  $("columns").querySelectorAll("[data-ring]").forEach(function (el) {
    el.classList.toggle("hl", Boolean(state.focusBody && el.dataset.ring === state.focusBody));
  });

  $("panel-timers").querySelectorAll("tr[data-timer-body]").forEach(function (el) {
    el.classList.toggle("focus", Boolean(state.focusBody && el.dataset.timerBody === state.focusBody));
  });

  const parts = [];
  if (stream) parts.push("流 " + stream);
  if (focusId) parts.push("统一体 " + focusId);
  $("log-focus").textContent = parts.length ? "聚焦：" + parts.join(" · ") : "";
}

/* ---------- M5 图例 ---------- */

function renderLegend() {
  const panel = $("legend");
  if (!panel) return;
  const graph = state.graph;
  const streams = graph ? graph.streams || [] : [];
  const watermarks = (state.telemetry && state.telemetry.watermarks) || [];
  const marks = new Map(watermarks.map(function (row) { return [row.stream, row]; }));
  const legendDash = function (sem) {
    return sem === "Delta" ? " dotted" : sem === "Command" ? " dashed" : "";
  };
  const rows = streams.map(function (spec) {
    const hue = streamHue(spec.name);
    const mark = marks.get(spec.name) || {};
    const depth = Number(mark.depth || 0);
    const capacity = Number(mark.capacity || spec.capacity || 0);
    return '<div class="lg-row" data-stream="' + esc(spec.name) + '">' +
      '<span class="lg-swatch' + legendDash(spec.semantics) +
      '" style="--swatch:hsl(' + hue + ' 70% 62%)"></span>' +
      '<span class="lg-name">' + esc(spec.name) + "</span>" +
      '<span class="lg-sem">' + esc(spec.semantics || "—") + "</span>" +
      '<span class="lg-depth">' + depth + "/" + (capacity || "—") + " 背压 " +
      (mark.backpressure ?? 0) + "</span></div>";
  }).join("");
  panel.innerHTML =
    '<div class="overlay-head"><span>图例</span>' +
    '<button type="button" data-close="legend">关闭</button></div>' +
    '<div class="overlay-body">' +
    '<div class="lg-sec">线型语义</div>' +
    '<div class="lg-row"><span class="lg-swatch"></span><span class="lg-name">Snapshot</span>' +
    '<span class="lg-sem">实线</span><span class="lg-depth">状态快照</span></div>' +
    '<div class="lg-row"><span class="lg-swatch dotted"></span><span class="lg-name">Delta</span>' +
    '<span class="lg-sem">点线</span><span class="lg-depth">增量记录</span></div>' +
    '<div class="lg-row"><span class="lg-swatch dashed"></span><span class="lg-name">Command</span>' +
    '<span class="lg-sem">虚线</span><span class="lg-depth">控制命令</span></div>' +
    '<div class="lg-sec">流（颜色 = 上游 schema，数值 = 当前深度/容量/背压）</div>' +
    (rows || '<div class="empty">等待图数据…</div>') +
    '<div class="lg-sec">卡片语法</div>' +
    '<div class="lg-row"><span class="lg-swatch card-sq"></span><span class="lg-name">算子</span>' +
    '<span class="lg-sem">直角</span><span class="lg-depth">功能算子</span></div>' +
    '<div class="lg-row"><span class="lg-swatch card-round"></span><span class="lg-name">容器</span>' +
    '<span class="lg-sem">圆角</span><span class="lg-depth">纯组织虚线 / 有功能实线</span></div>' +
    '<div class="lg-row"><span class="lg-swatch card-circle"></span><span class="lg-name">交易要素</span>' +
    '<span class="lg-sem">圆形</span><span class="lg-depth">实体/池/标的</span></div>' +
    '<div class="lg-sec">卡片四区（任务 17 缺口 4 合并收口：顶部/中部六槽/下部五段/边缘端口——VU-01/S1/业务1）</div>' +
    '<div class="lg-row"><span class="lg-swatch card-sq"></span><span class="lg-name">顶部区</span>' +
    '<span class="lg-sem">名/角色/签名</span><span class="lg-depth">.card-top＋.card-sig（S1 名/角色；唯一签名 缺口 15）</span></div>' +
    '<div class="lg-row"><span class="lg-swatch card-sq"></span><span class="lg-name">中部六槽</span>' +
    '<span class="lg-sem">L/E/C/B/S/V</span><span class="lg-depth">.card-slots 摘要（VU-02 与 SixSlotViewer 同源——缺口 1）</span></div>' +
    '<div class="lg-row"><span class="lg-swatch card-sq"></span><span class="lg-name">下部五段</span>' +
    '<span class="lg-sem">收/路/调/算/发</span><span class="lg-depth">.card-five 流程区（VU-03——缺口 6；算段函数标签 缺口 5）</span></div>' +
    '<div class="lg-row"><span class="lg-swatch card-sq"></span><span class="lg-name">边缘端口</span>' +
    '<span class="lg-sem">顶入/底出</span><span class="lg-depth">.card-ports 顶底边端口标记（VU-09 端口在边缘）</span></div>' +
    '<div class="lg-sec">端口标记（顶边=输入 · 底边=输出 · 色=schema · 五类族标记（缺口 7）＋代表族细分（缺口 10））</div>' +
    '<div class="lg-row"><span class="lg-swatch pm-swatch"></span><span class="lg-name">dot 默认</span>' +
    '<span class="lg-sem">方点</span><span class="lg-depth">数据端口（FAMILIES 多数族 visual_mark="dot"）</span></div>' +
    '<div class="lg-row"><span class="lg-swatch pm-swatch pm-ring"></span><span class="lg-name">TimerIn</span>' +
    '<span class="lg-sem">环形</span><span class="lg-depth">唯一定时器来源</span></div>' +
    '<div class="lg-row"><span class="lg-swatch pm-swatch pm-converge"></span><span class="lg-name">PoolWrite</span>' +
    '<span class="lg-sem">收敛</span><span class="lg-depth">写接口单入口</span></div>' +
    '<div class="lg-row"><span class="lg-swatch pm-swatch pm-diverge"></span><span class="lg-name">PoolRead</span>' +
    '<span class="lg-sem">发散</span><span class="lg-depth">读接口多播</span></div>' +
    '<div class="lg-row"><span class="lg-swatch pm-swatch pm-badge"></span><span class="lg-name">badge 徽章型</span>' +
    '<span class="lg-sem">圆角框</span><span class="lg-depth">' + Array.from(BADGE_FAMILIES).join("/") + '</span></div>' +
    '<div class="lg-row"><span class="lg-swatch pm-swatch pm-funnel"></span><span class="lg-name">Filtered</span>' +
    '<span class="lg-sem">漏斗</span><span class="lg-depth">订阅过滤：圆形＋小漏斗（缺口 10）</span></div>' +
    '<div class="lg-row"><span class="lg-swatch pm-swatch pm-ring-arrow"></span><span class="lg-name">TimerTrigger</span>' +
    '<span class="lg-sem">环形外箭头</span><span class="lg-depth">定时触发产出（缺口 10）</span></div>' +
    '<div class="lg-row"><span class="lg-swatch pm-swatch pm-square"></span><span class="lg-name">Control</span>' +
    '<span class="lg-sem">方形</span><span class="lg-depth">控制面命令流（缺口 10）</span></div>' +
    '<div class="lg-row"><span class="lg-swatch pm-swatch pm-diverge pm-alert"></span><span class="lg-name">PoolAlert</span>' +
    '<span class="lg-sem">发散红</span><span class="lg-depth">池告警旁路＝Alert 映射（缺口 10）</span></div>' +
    '<div class="lg-row"><span class="lg-swatch pm-swatch pm-backpressure"></span><span class="lg-name">Backpressure</span>' +
    '<span class="lg-sem">反向箭头</span><span class="lg-depth">下游→上游反压（缺口 10）</span></div>' +
    '<div class="lg-row"><span class="lg-swatch pm-swatch pm-badge pm-boundary"></span><span class="lg-name">ProcessBoundary</span>' +
    '<span class="lg-sem">双线断点</span><span class="lg-depth">进程边界容器＝badge 细化（缺口 10）</span></div>' +
    '<div class="lg-row"><span class="lg-swatch pm-swatch pm-cross"></span><span class="lg-name">CrossProcess</span>' +
    '<span class="lg-sem">跨界</span><span class="lg-depth">进程边界流（族声明 badge，按跨界渲染）</span></div>' +
    '<div class="lg-row"><span class="lg-swatch pm-bad"></span><span class="lg-name">匹配失败边</span>' +
    '<span class="lg-sem">红色虚线</span><span class="lg-depth">悬停看 E-PORT 错误码</span></div>' +
    '<div class="lg-sec">函数族 [A]-[D]（S22 图例列全：A-D 四族 17 代表——FormulaRegistry 浏览（缺口 8b）；着色与卡片算段标签（缺口 5）/FunctionTracer 族签（缺口 3）同色板）</div>' +
    '<div class="lg-row"><span class="lg-swatch fam-A"></span><span class="lg-name">函数族 A</span>' +
    '<span class="lg-sem">形态 A 无状态纯函数</span><span class="lg-depth">winsorize/zscore/ma/max_drawdown</span></div>' +
    '<div class="lg-row"><span class="lg-swatch fam-B"></span><span class="lg-name">函数族 B</span>' +
    '<span class="lg-sem">形态 B 增量滚动</span><span class="lg-depth">rolling_var/rolling_max/ema/vwap/p2_quantile</span></div>' +
    '<div class="lg-row"><span class="lg-swatch fam-C"></span><span class="lg-name">函数族 C</span>' +
    '<span class="lg-sem">形态 C 横截面</span><span class="lg-depth">cross_rank/cross_zscore/industry_neutralize/size_neutralize</span></div>' +
    '<div class="lg-row"><span class="lg-swatch fam-D"></span><span class="lg-name">函数族 D</span>' +
    '<span class="lg-sem">形态 D 优化矩阵</span><span class="lg-depth">cov_shrinkage/risk_parity/simplex_project/min_variance</span></div>' +
    '<div class="lg-sec">场动态（任务 19：数值层由 config/field.py 单源；F-DYN-04/06/07/08/10、V-DYN-01/02/06/07、V-OP-07）</div>' +
    '<div class="lg-row"><span class="lg-swatch fd-hot-swatch"></span><span class="lg-name">热点光晕</span>' +
    '<span class="lg-sem">V-DYN-01</span><span class="lg-depth">卡面暖晕＋画布背景光晕，热点分数（stats.hot/last）驱动</span></div>' +
    '<div class="lg-row"><span class="lg-swatch fd-glow-swatch"></span><span class="lg-name">引力辉光</span>' +
    '<span class="lg-sem">F-DYN-04</span><span class="lg-depth">内缘暖晕，引力强度与当前服务数（注意力）正相关</span></div>' +
    '<div class="lg-row"><span class="lg-swatch fd-drift-swatch"></span><span class="lg-name">层差速漂移</span>' +
    '<span class="lg-sem">V-DYN-06/F-DYN-07</span><span class="lg-depth">位置随场轻微漂移；外层惯性小快、内层惯性大慢（§4.6）</span></div>' +
    '<div class="lg-row"><span class="lg-swatch fd-fold-swatch"></span><span class="lg-name">折叠涌现</span>' +
    '<span class="lg-sem">F-DYN-08</span><span class="lg-depth">通过率×池容量负反馈压力超阈压缩量化区，压力回落自展开</span></div>' +
    '<div class="lg-row"><span class="lg-swatch fd-flow-swatch"></span><span class="lg-name">梯度/流出</span>' +
    '<span class="lg-sem">V-DYN-02/07</span><span class="lg-depth">粒子流速随场梯度加减速；通过率低的统一体流出减速</span></div>' +
    "</div>";
}

/* ---------- 顶栏 ---------- */

function renderTopbar(t) {
  $("stat-iteration").textContent = t.iteration;
  // S4（任务 17 缺口 15）：迭代推进 → 引擎抽象框/调用箭头闪烁一次
  if (state.lastEngineIter !== t.iteration) {
    state.lastEngineIter = t.iteration;
    const links = $("links");
    if (links) {
      links.classList.remove("flash");
      void links.getBoundingClientRect();
      links.classList.add("flash");
      clearTimeout(state.engineFlashTimer);
      state.engineFlashTimer = setTimeout(function () {
        links.classList.remove("flash");
      }, 620);
    }
  }
  $("stat-version").textContent = t.graph_version;
  $("stat-backpressure").textContent = t.backpressure;
  // S22：四监控芯片（telemetry.monitor：队列水位/定时器堆/递归深度/快照树）
  const mon = t.monitor || {};
  $("stat-queue").textContent = mon.queue_level ?? "—";
  $("stat-heap").textContent = mon.timer_heap ?? "—";
  $("stat-recur").textContent = mon.recursion_depth ?? "—";
  $("stat-snaptree").textContent = mon.snapshot_tree ?? "—";
  // S23：进程数芯片（telemetry.processes）+ 双进程互斥态（运行中不可落盘/注入故障，R5/R8）
  const processes = Number(t.processes ?? 1);
  $("stat-processes").textContent = processes;
  const xprocOn = processes > 1;
  const xbtn = $("btn-xproc");
  if (xbtn) {
    xbtn.textContent = xprocOn ? "停止双进程" : "双进程";
    xbtn.classList.toggle("on", xprocOn);
  }
  const fbtn = $("btn-fault");
  if (fbtn) fbtn.disabled = xprocOn;
  // S24：超限单注入与故障注入同为单进程能力（双进程时 /api/inject_order 返回 400）
  const ibtn = $("btn-inject-risk");
  if (ibtn) ibtn.disabled = xprocOn;
  const pbtn = $("btn-persist");
  if (pbtn) pbtn.disabled = xprocOn;
  $("stat-timesource").textContent = t.time_source || "—";
  $("stat-timers").textContent = t.timer_entries ?? 0;
  $("stat-now").textContent = Number(t.now || 0).toFixed(3);
  $("speed").value = String(Math.round(t.interval * 1000));
  $("speed-label").textContent = Math.round(t.interval * 1000) + "ms";
  // 暂停时冻结所有 CSS 动画（池告警脉冲、定时环闪烁等）
  document.body.classList.toggle("paused", Boolean(t.paused));
  renderGrain(t.expand);
  const btn = $("btn-pause");
  if (t.paused) {
    btn.textContent = "继续";
    btn.classList.add("on");
  } else {
    btn.textContent = "暂停";
    btn.classList.remove("on");
  }
}

/* ---------- M3 粒度（折叠/展开）显示与切换 ---------- */

function renderGrain(value) {
  if (value !== undefined && value !== null) state.expand = Boolean(value);
  const label = state.expand == null ? "—" : state.expand ? "展开" : "折叠";
  $("stat-grain").textContent = label;
  const btn = $("btn-grain");
  if (state.grainBusy) return;
  btn.disabled = false;
  btn.textContent = "粒度 " + label;
  btn.title = state.expand == null
    ? "图配置粒度未知"
    : "当前「" + label + "」，点击切换为" + (state.expand ? "折叠" : "展开");
  btn.classList.toggle("on", Boolean(state.expand));
}

/* ---------- EventTracer ---------- */

/* S24：风控审计链节点标签（EventTracer 标签点击定位产出统一体卡片） */
const CHAIN_KIND_LABELS = {
  "portfolio.target": "①订单",
  "risk.rule_hit": "②规则命中",
  "order.risk_ok": "②风控通过",
  "risk.block": "③拦截",
  "risk.alert": "④告警",
};

function renderEvents(t) {
  const rows = t.events.slice().reverse().slice(0, 40);
  $("tag-events").textContent = t.events.length;
  if (!rows.length) {
    $("panel-events").innerHTML = '<div class="empty">等待事件…</div>';
    return;
  }
  $("panel-events").innerHTML = rows
    .map(function (item) {
      const open = state.expanded.has(item.id);
      const cat = " ev-cat-" + esc(item.cat);
      // S24：审计链节点标签（kind → ①订单/②规则命中/②风控通过/③拦截/④告警）
      const chainLabel = CHAIN_KIND_LABELS[String(item.kind)] || "";
      return (
        '<div class="ev' + cat + (open ? " open" : "") + '" data-evid="' + esc(item.id) + '">' +
        '<div class="ev-line">' +
        '<span class="ev-seq">#' + item.seq + "</span>" +
        '<span class="ev-ts">' + Number(item.ts).toFixed(3) + "</span>" +
        '<span class="ev-kind">' + esc(item.cat) + "." + esc(item.kind) + "</span>" +
        (chainLabel
          ? '<span class="ev-chain" title="风控审计链 ' + esc(chainLabel) +
            ' · 点击定位产出卡片">' + esc(chainLabel) + "</span>"
          : "") +
        // S23：跨进程投递徽标（envelope.meta.via == "xproc"：该事件经跨进程管道送达）
        ((item.envelope && item.envelope.meta && item.envelope.meta.via === "xproc")
          ? '<span class="ev-xproc" title="跨进程投递：来自 ' +
            esc(item.envelope.meta.from_proc || "?") + '">跨进程</span>'
          : "") +
        '<span class="ev-subj">' + esc(item.subject) + "</span>" +
        '<span class="ev-status st-' + esc(item.status) + '">' +
        esc(STATUS_TEXT[item.status] || item.status) + "</span>" +
        "</div>" +
        '<pre class="ev-json">' + esc(JSON.stringify(item.envelope, null, 2)) + "</pre>" +
        "</div>"
      );
    })
    .join("");
}

/* ---------- EngineLoop ---------- */

// 任务 17 缺口 9（S11 N-类）：EngineLoop「端口匹配」列——编译期静态结果（当前图端口边全通过＝
// "编译期通过"；有失配边＝失配数），不显示运行时匹配
function portCompileMatchText() {
  const edges = (state.graph && state.graph.ports && state.graph.ports.edges) || [];
  const bad = edges.filter(function (e) { return !e.valid; }).length;
  return bad ? "端口匹配=编译期失配 " + bad : "端口匹配=编译期通过";
}

function renderFrames(t) {
  const rows = t.frames.slice(-12).reverse();
  $("tag-frames").textContent = t.frames.length;
  if (!rows.length) {
    $("panel-frames").innerHTML = '<div class="empty">等待迭代…</div>';
    return;
  }
  $("panel-frames").innerHTML = rows
    .map(function (frame) {
      return (
        '<div class="frame"><span class="f-iter">#' + frame.iteration + "</span> " +
        "入=" + frame.events_in + " 投=" + frame.deliveries +
        " fn=" + frame.fn_ms + "ms 快照=" + frame.snapshot_bytes + "B 分配=" + (frame.alloc ?? "—") +
        " 背压=" + frame.backpressure + " 定时=" + frame.timer_fired +
        " " + esc(frame.graph_version) + " " + portCompileMatchText() + "</div>"
      );
    })
    .join("");
}

/* ---------- TimerHeap ---------- */

const TIMER_ACTION = { renew: "续订", publish: "发布", register: "注册", update: "改周期", cancel: "取消", cancel_drop: "丢弃" };
// M3：池定时项识别（body_id 以 pool. 开头，或池生命周期 kind）
const POOL_TIMER_KINDS = ["expire_tick", "alert_tick", "sector_check_tick"];

function isPoolTimer(entry) {
  if (!entry) return false;
  const body = String(entry.body || "");
  return body.indexOf("pool.") === 0 || POOL_TIMER_KINDS.indexOf(String(entry.kind)) >= 0;
}

function fmtNum(value) {
  const n = Number(value);
  if (!isFinite(n)) return "∞";
  if (n >= 1e17) return "∞";
  return n.toFixed(3);
}

function renderTimers(t) {
  const timers = t.timers || { now: t.now, entries: [], heap_size: 0, log: [] };
  const entries = (timers.entries || []).slice().sort(function (a, b) {
    return a.next - b.next || a.seq - b.seq;
  });
  const earliest = entries.length ? entries[0].seq : null;
  $("tag-timers").textContent = entries.length + "项";
  if (!entries.length) {
    $("panel-timers").innerHTML =
      '<div class="empty">暂无注册项 · now ' + fmtNum(timers.now) + "</div>";
    return;
  }
  let html =
    '<div class="timer-head">now <b>' + fmtNum(timers.now) + "</b> · 堆 " +
    (timers.heap_size ?? 0) + " · 注册 " + entries.length +
    " · 时间源 " + esc(t.time_source || "—") + "</div>" +
    '<table class="timer-table"><thead><tr>' +
    "<th>body</th><th>kind</th><th>next</th><th>interval</th><th>end_time</th>" +
    "</tr></thead><tbody>";
  entries.forEach(function (entry) {
    // 池定时项加 pool-timer 类名与「池」标签；排序与日志顺序保持原样
    const rowClasses = [];
    if (entry.seq === earliest) rowClasses.push("first");
    const poolTimer = isPoolTimer(entry);
    if (poolTimer) rowClasses.push("pool-timer");
    html +=
      "<tr" + (rowClasses.length ? ' class="' + rowClasses.join(" ") + '"' : "") +
      ' data-timer-body="' + esc(entry.body) + '" data-timer-kind="' + esc(entry.kind) + '">' +
      "<td>" + esc(entry.body) + "</td>" +
      "<td>" + (poolTimer ? '<span class="pool-tag">池</span>' : "") +
      esc(entry.kind) + "</td>" +
      "<td>" + fmtNum(entry.next) + "</td>" +
      "<td>" + fmtNum(entry.interval) + "</td>" +
      "<td>" + fmtNum(entry.end_time) + "</td></tr>";
  });
  html += "</tbody></table>";
  const log = (timers.log || []).slice(-16);
  html += '<div class="timer-log-head">续订 / 发布日志</div><div class="timer-log">';
  if (!log.length) {
    html += '<div class="empty">暂无日志</div>';
  } else {
    log.forEach(function (item) {
      const cls = item.action === "renew" ? "lg-renew"
        : item.action === "publish" ? "lg-publish" : "lg-other";
      html +=
        '<div class="lg ' + cls + '">' +
        '<span class="lg-act">' + esc(TIMER_ACTION[item.action] || item.action) + "</span>" +
        "<span>" + esc(item.body_id) + "</span>" +
        '<span class="lg-kind">' + esc(item.kind) + "</span>" +
        "<span>next=" + fmtNum(item.next_ts) + "</span>" +
        '<span class="lg-seq">seq ' + item.seq + "</span></div>";
    });
  }
  html += "</div>";
  $("panel-timers").innerHTML = html;
}

/* ---------- 卡片定时器环 ---------- */

const ringPrev = new Map();

function updateRings(t) {
  const now = Number(t.now || 0);
  const entries = (t.timers && t.timers.entries) || [];
  const byBody = new Map();
  entries.forEach(function (entry) {
    byBody.set(entry.body, entry);
  });
  $("columns").querySelectorAll("[data-ring]").forEach(function (el) {
    const id = el.dataset.ring;
    const entry = byBody.get(id);
    if (!entry) {
      el.classList.remove("countdown", "flash");
      el.classList.add("none");
      el.style.removeProperty("--frac");
      el.title = "无定时注册";
      const face = el.querySelector(".ring-face");
      if (face) face.innerHTML = '<span class="ring-sec">无定时</span>';
      ringPrev.delete(id);
      return;
    }
    const interval = Math.max(0.001, Number(entry.interval));
    const remain = Math.max(0, Number(entry.next) - now);
    const frac = Math.max(0, Math.min(1, remain / interval));
    el.classList.remove("none");
    el.classList.add("countdown");
    el.style.setProperty("--frac", frac.toFixed(3));
    el.title = entry.kind + " · next " + fmtNum(entry.next) + " · interval " + fmtNum(interval);
    const face = el.querySelector(".ring-face");
    if (face) {
      face.innerHTML =
        '<span class="ring-sec">' + remain.toFixed(1) + "s</span>" +
        '<span class="ring-kind">' + esc(entry.kind) + "</span>";
    }
    const prev = ringPrev.get(id);
    if (prev !== undefined && prev !== Number(entry.next)) {
      // 续订瞬间（上一周期归零）闪白一次
      el.classList.remove("flash");
      void el.offsetWidth;
      el.classList.add("flash");
    }
    ringPrev.set(id, Number(entry.next));
  });
}

/* ---------- SubscriptionTable ---------- */

function renderSubscriptions(t) {
  const names = Object.keys(t.subscriptions || {});
  $("tag-subs").textContent = names.length;
  if (!names.length) {
    $("panel-subs").innerHTML = '<div class="empty">暂无流</div>';
    return;
  }
  // S23：跨进程流标签（graph.partitions.routes：跨分区管道上的流，画面连线断点标 ══╳══）
  const routes = (state.graph && state.graph.partitions && state.graph.partitions.routes) || [];
  const crossStreams = new Map(
    routes.map(function (route) { return [route.stream, route]; })
  );
  $("panel-subs").innerHTML = names
    .map(function (name) {
      const ids = t.subscriptions[name] || [];
      const mark = (t.watermarks || []).find(function (item) {
        return item.stream === name;
      }) || {};
      const sem = mark.semantics || "—";
      const cross = crossStreams.get(name);
      return (
        '<div class="sub-row"><div class="sub-name">' + esc(name) +
        '<span class="sem sem-' + esc(String(sem).toLowerCase()) + '">' + esc(sem) + "</span>" +
        (cross
          ? '<span class="sem sem-xproc" title="跨进程流：' + esc(cross.from) + " → " +
            esc(cross.to) + "（" + esc(cross.mode || "pipe") + '）">跨进程</span>'
          : "") +
        '<span class="sub-arrow">→</span>' +
        (ids.length ? ids.map(esc).join(", ") : "（无订阅）") + "</div>" +
        '<div class="sub-meta">' + esc(mark.buffer || "—") +
        " · 容量 " + (mark.capacity ?? "-") +
        " · " + esc(mark.order || "—") +
        " · 水位 " + (mark.watermark ?? "-") +
        " · 深度 " + (mark.depth ?? 0) + "/" + (mark.capacity ?? "-") +
        " · 背压 " + (mark.backpressure ?? 0) +
        " · 丢弃 " + (mark.dropped ?? 0) + "</div></div>"
      );
    })
    .join("");
}

/* ---------- PortInspector（任务 17 缺口 2）：逐体/逐边端口检查 ---------- */

// 端口族形状标记（与 portMark 同一套形状语义，行内展示用；含缺口 7 徽章型＋缺口 10 细分）
function portFamilyMark(name) {
  const fam = name || "Normal";
  let shape = "";
  if (fam === "Timer") shape = " pm-ring";
  else if (fam === "PoolWrite" || fam === "PoolCommand") shape = " pm-converge";
  else if (fam === "PoolRead") shape = " pm-diverge";
  else if (fam === "Filtered") shape = " pm-funnel";
  else if (fam === "TimerTrigger") shape = " pm-ring-arrow";
  else if (fam === "Control") shape = " pm-square";
  else if (fam === "PoolAlert") shape = " pm-diverge pm-alert";
  else if (fam === "Backpressure") shape = " pm-backpressure";
  else if (fam === "CrossProcess") shape = " pm-cross";
  else if (BADGE_FAMILIES.has(fam)) shape = " pm-badge" + (fam === "ProcessBoundary" ? " pm-boundary" : "");
  return '<i class="pmark pm-inline' + shape + '" title="' + esc(fam) + '"></i>';
}

// 端口族属性块（families 视图：direction/sem/schema_domain/allowed_roles/linter_rule/visual_mark）
function portFamilyBlock(family) {
  const fam = family || {};
  return '<div class="pfam-block"><em>族属性</em> ' + esc(fam.name || "—") +
    " · 方向 " + esc(fam.direction || "—") +
    " · sem " + esc(fam.sem || "—") +
    " · 域 " + esc(fam.schema_domain || "—") +
    " · 允许角色 " + (fam.allowed_roles || []).join("/") +
    ((fam.forbidden_roles || []).length ? " · 禁用角色 " + fam.forbidden_roles.join("/") : "") +
    " · 匹配维度 " + (fam.default_match || []).join("") +
    " · linter " + (fam.linter_rule || []).join("/") +
    " · 标记 " + esc(fam.visual_mark || "—") + "</div>";
}

// InPort/OutPort 逐端口行：端口声明＋过滤面（kinds/subjects）＋版本区间＋语义＋排序（§15.2 字段全集）
function portRow(side, port, families) {
  const fam = port && families ? families[port.family] : null;
  const meta = side === "in"
    ? "kinds " + (port.kinds || []).map(esc).join(",") +
      " · subjects " + (port.subjects && port.subjects.length ? port.subjects.map(esc).join(",") : "（全订阅）") +
      " · 期望语义 " + esc(port.expect_sem || "—") +
      " · 版本区间 [" + (port.version_range || []).map(esc).join(", ") + "]" +
      " · key " + esc(port.key || "—") + " · 排序 " + esc(port.order_req || "—") +
      " · 可丢 " + (port.droppable ? "是" : "否")
    : "schema " + (port.schema || []).map(esc).join(",") +
      " · 语义 " + esc(port.sem || "—") +
      " · key " + esc(port.key || "—") + " · 顺序 " + esc(port.order || "—") +
      " · 版本 " + esc(port.version || "—") +
      (port.pri_class ? " · 优先级 " + esc(port.pri_class) : "");
  return (
    '<div class="pport">' +
      '<div class="pport-head">' + portFamilyMark(port.family) +
        "<b>" + esc(port.stream) + "</b>" +
        '<button class="chip pfam' + (state.portFamOpen.has(port.family) ? " on" : "") +
          '" data-port-fam="' + esc(port.family) + '" title="点击展开端口族属性">' +
          esc(port.family || "Normal") + "</button>" +
        '<span class="pport-role">' + esc(port.role || "—") + "</span>" +
        (fam ? '<span class="pport-dir">' + esc(fam.direction) + "</span>" : "") +
      "</div>" +
      '<div class="pport-meta">' + meta + "</div>" +
      (state.portFamOpen.has(port.family) && fam ? portFamilyBlock(fam) : "") +
    "</div>"
  );
}

// 任务 17 缺口 8：端口族注册表命中——过滤词小写子串匹配族名/schema_domain/sem/linter_rule/visual_mark
// 任务 17 缺口 10：groups（A-I 分组，graph_port_view 下发）参与分节——按组命中、未分组族收尾
function portRegistryHits(ports) {
  const families = (ports && ports.families) || {};
  const names = Object.keys(families).sort();
  const q = (state.portFamQuery || "").trim().toLowerCase();
  const rawGroups = (ports && ports.groups) || {};
  const groups = {};
  const inGroup = {};
  Object.keys(rawGroups).forEach(function (g) {
    const members = (rawGroups[g] || []).filter(function (name) {
      return Object.prototype.hasOwnProperty.call(families, name);
    });
    groups[g] = members;
    members.forEach(function (name) { inGroup[name] = true; });
  });
  const rest = names.filter(function (name) { return !inGroup[name]; });
  const hit = q
    ? names.filter(function (name) {
        const fam = families[name] || {};
        return (name + " " + (fam.schema_domain || "") + " " + (fam.sem || "") + " " +
          (fam.linter_rule || []).join(" ") + " " + (fam.visual_mark || "")).toLowerCase().indexOf(q) >= 0;
      })
    : names;
  return { families: families, hit: hit, total: names.length, q: q, groups: groups, rest: rest };
}

// 注册表族行：形状标记＋族名＋方向/sem/标记概要；展开时复用 portFamilyBlock 族属性全量
// 任务 17 缺口 10：A-I 分组可浏览（VU-10）——组头（组名＋组内命中数）＋组内行＋未分组段收尾
function portRegistryRows(reg) {
  const row = function (name) {
    const fam = reg.families[name] || {};
    return '<div class="pfreg" data-port-fam-row="' + esc(name) + '">' +
      portFamilyMark(name) +
      '<b class="pfreg-name">' + esc(name) + "</b>" +
      '<span class="pfreg-meta">' + esc(fam.direction || "—") + " · sem " +
        esc(fam.sem || "—") + " · 标记 " + esc(fam.visual_mark || "—") + "</span>" +
      (state.portFamOpen.has(name) ? portFamilyBlock(fam) : "") +
      "</div>";
  };
  const hitSet = new Set(reg.hit);
  const sections = Object.keys(reg.groups || {});
  const out = [];
  sections.forEach(function (g) {
    const members = reg.groups[g].filter(function (name) { return hitSet.has(name); });
    if (!members.length) return;
    out.push('<div class="pfreg-group">' + esc(g) + "（" + members.length + "）</div>");
    members.forEach(function (name) { out.push(row(name)); });
  });
  const restHit = (reg.rest || []).filter(function (name) { return hitSet.has(name); });
  if (restHit.length) {
    out.push('<div class="pfreg-group">未分组（' + restHit.length + "）</div>");
    restHit.forEach(function (name) { out.push(row(name)); });
  }
  if (!sections.length) return reg.hit.length ? reg.hit.map(row).join("") : '<div class="empty">无匹配端口族</div>';
  return out.length ? out.join("") : '<div class="empty">无匹配端口族</div>';
}

// 注册表计数行（ins-kv 语义：em 高亮标签）；缺口 10：附 A-I 分组概览（9 组/35 代表）
function portRegistryCountHTML(reg) {
  const groupKeys = Object.keys(reg.groups || {});
  return "<em>族注册表</em> 共 " + reg.total + " 族 · 命中 " + reg.hit.length +
    (groupKeys.length ? " · A-I 分组 " + groupKeys.length + " 组（35 代表）" : "") +
    (reg.q ? "（过滤词 " + esc(reg.q) + "）" : "（点击族行展开属性）");
}

// 任务 17 缺口 9：端口匹配矩阵——逐边重评 S/K/M/V 四维（镜像 config/ports.py match_ports 语义），
// 判定列以端口边表 valid/dim（Python match_ports 短路结果）为准；S/K/M/V → E-PORT-01..04
const portDimCode = { S: "E-PORT-01", K: "E-PORT-02", M: "E-PORT-03", V: "E-PORT-04" };

function portMatchDims(ports, edge) {
  const outPort = (((ports.bodies[edge.from] || {}).out) || [])
    .filter(function (p) { return p.stream === edge.stream; })[0];
  const inPort = (((ports.bodies[edge.to] || {}).in) || [])
    .filter(function (p) { return p.stream === edge.stream; })[0];
  if (!outPort || !inPort) return null;
  // SEM_INHERIT＝"inherit"（config/ports.py:40）：语义继承豁免 M/V 两维
  const inherit = inPort.expect_sem === "inherit" || outPort.sem === "inherit";
  return {
    S: inPort.stream === outPort.stream,
    K: !(outPort.schema.length || inPort.kinds.length) ||
      inPort.kinds.some(function (k) { return outPort.schema.indexOf(k) >= 0; }),
    M: inPort.expect_sem === outPort.sem || inherit,
    V: inherit || inPort.version_range.indexOf(outPort.version) >= 0,
  };
}

function portMatchMatrixHTML(ports) {
  const dims = ["S", "K", "M", "V"];
  // 失配边在前（分诊优先），随后按流/源/目标稳定排序
  const edges = (ports.edges || []).slice().sort(function (a, b) {
    if (!!a.valid !== !!b.valid) return a.valid ? 1 : -1;
    if (a.stream !== b.stream) return a.stream < b.stream ? -1 : 1;
    if (a.from !== b.from) return a.from < b.from ? -1 : 1;
    if (a.to !== b.to) return a.to < b.to ? -1 : 1;
    return 0;
  });
  const pass = edges.filter(function (e) { return e.valid; }).length;
  let html = '<div class="pmx-row pmx-head"><span class="pmx-edge">端口边（流 · 出→入）</span>' +
    dims.map(function (d) { return '<span class="pmx-cell">' + d + "</span>"; }).join("") +
    '<span class="pmx-cell pmx-verdict">判定</span></div>';
  html += edges.map(function (edge) {
    const m = portMatchDims(ports, edge);
    return '<div class="pmx-row">' +
      '<span class="pmx-edge">' + esc(edge.stream) + " · " + esc(edge.from) + "→" + esc(edge.to) + "</span>" +
      dims.map(function (d) {
        if (!m) return '<span class="pmx-cell pmx-na" title="端口数据缺失">—</span>';
        const ok = m[d];
        return '<span class="pmx-cell ' + (ok ? "pmx-ok" : "pmx-bad") + '" title="' +
          (ok ? "通过" : portDimCode[d] + " " + d + " 维失配") + '">' + (ok ? "✓" : "✗") + "</span>";
      }).join("") +
      (edge.valid
        ? '<span class="pmx-cell pmx-ok pmx-verdict">通过</span>'
        : '<span class="pmx-cell pmx-bad pmx-verdict" title="' + (portDimCode[edge.dim] || "E-PORT") + '">' +
          esc(edge.dim || "?") + "·" + (portDimCode[edge.dim] || "E-PORT") + "</span>") +
      "</div>";
  }).join("") || '<div class="empty">无端口边</div>';
  return {
    html: html,
    count: "<em>匹配矩阵</em> 端口边 " + edges.length + " · 通过 " + pass + " · 失配 " + (edges.length - pass),
  };
}

// 逐体/逐边端口检查：in/out 端口表＋端口边匹配状态＋E-PORT 问题（只读 /api/graph ports 视图）
// 任务 17 缺口 8：双视图——「逐体」＝原逐体检查；「族注册表」＝families 全量浏览（可过滤、可展开族属性）
function renderPortInspector() {
  const ports = state.graph ? state.graph.ports : null;
  if (!ports || !ports.bodies) {
    $("panel-ports").innerHTML = '<div class="empty">等待端口视图…</div>';
    $("tag-ports").textContent = "—";
    return;
  }
  // 任务 17 缺口 8：注册表模式下过滤框正被输入时，轮询只刷新列表/计数，不重建输入框（保焦点与输入法组合）
  const queryEl = $("port-fam-query");
  if (state.portView === "registry" && queryEl && document.activeElement === queryEl) {
    const reg = portRegistryHits(ports);
    const list = $("port-fam-list");
    if (list) list.innerHTML = portRegistryRows(reg);
    const count = $("port-fam-count");
    if (count) count.innerHTML = portRegistryCountHTML(reg);
    return;
  }
  const parts = [];
  parts.push('<div class="chips">' +
    '<button class="chip' + (state.portView === "body" ? " on" : "") + '" data-port-view="body">逐体</button>' +
    '<button class="chip' + (state.portView === "registry" ? " on" : "") + '" data-port-view="registry">族注册表</button>' +
    '<button class="chip' + (state.portView === "match" ? " on" : "") + '" data-port-view="match">匹配矩阵</button>' +
    "</div>");
  if (state.portView === "registry") {
    const reg = portRegistryHits(ports);
    parts.push('<div class="ins-kv" id="port-fam-count">' + portRegistryCountHTML(reg) + "</div>");
    parts.push('<input class="psearch" id="port-fam-query" type="text" ' +
      'placeholder="按族名/域/sem/linter 过滤…" value="' + esc(state.portFamQuery || "") + '">');
    parts.push('<div class="pfreg-list" id="port-fam-list">' + portRegistryRows(reg) + "</div>");
    $("tag-ports").textContent = String(reg.total);
    $("panel-ports").innerHTML = parts.join("");
    return;
  }
  // 任务 17 缺口 9：匹配矩阵视图——逐边 S/K/M/V 四维重评＋判定列（通过/错误码）
  if (state.portView === "match") {
    const matrix = portMatchMatrixHTML(ports);
    parts.push('<div class="ins-kv" id="port-mx-count">' + matrix.count + "</div>");
    parts.push('<div class="pmx" id="port-mx">' + matrix.html + "</div>");
    $("tag-ports").textContent = String((ports.edges || []).length);
    $("panel-ports").innerHTML = parts.join("");
    return;
  }
  const families = ports.families || {};
  const ids = Object.keys(ports.bodies).sort();
  if (!state.portBody || !Object.prototype.hasOwnProperty.call(ports.bodies, state.portBody)) {
    state.portBody = ids[0] || "";
  }
  const body = ports.bodies[state.portBody] || { in: [], out: [] };
  const summary = ports.summary || {};
  const edges = (ports.edges || []).filter(function (edge) {
    return edge.from === state.portBody || edge.to === state.portBody;
  });
  const issues = (ports.issues || []).filter(function (item) {
    return item.body === state.portBody;
  });
  parts.push('<div class="ins-kv"><em>总览</em> 端口族 ' + Number(summary.families ?? 0) +
    " · 端口边 " + Number(summary.edges ?? 0) + " · E-PORT 问题 " + Number(summary.issues ?? 0) + "</div>");
  parts.push('<div class="chips">' + ids.map(function (id) {
    return '<button class="chip' + (id === state.portBody ? " on" : "") +
      '" data-port-body="' + esc(id) + '">' + esc(id) + "</button>";
  }).join("") + "</div>");
  parts.push('<div class="ins-title">In 端口（' + body.in.length + "）</div>");
  parts.push(body.in.length
    ? body.in.map(function (port) { return portRow("in", port, families); }).join("")
    : '<div class="empty">该体无订阅端口</div>');
  parts.push('<div class="ins-title">Out 端口（' + body.out.length + "）</div>");
  parts.push(body.out.length
    ? body.out.map(function (port) { return portRow("out", port, families); }).join("")
    : '<div class="empty">该体无产出端口</div>');
  parts.push('<div class="ins-title">端口边/匹配状态（' + edges.length + "）</div>");
  parts.push(edges.length
    ? edges.map(function (edge) {
        const bad = !edge.valid;
        return '<div class="pedge' + (bad ? " bad" : "") + '" title="' +
          esc(edge.stream) + " · " + esc(edge.from) + " → " + esc(edge.to) + '">' +
          (bad ? "✗" : "✓") + " " + esc(edge.stream) + " · " +
          (edge.from === state.portBody ? "→ " + esc(edge.to) : "← " + esc(edge.from)) +
          " · " + esc(edge.family) +
          (bad && edge.dim ? " · 不匹配维度 " + esc(edge.dim) : "") + "</div>";
      }).join("")
    : '<div class="empty">该体无端口连线</div>');
  parts.push('<div class="ins-title">E-PORT 问题（' + issues.length + "）</div>");
  parts.push(issues.length
    ? issues.map(function (item) {
        return '<div class="pedge bad"><b>' + esc(item.rule) + "</b> " + esc(item.message) +
          '<div class="pport-meta">修复：' + esc(item.fix) + "</div></div>";
      }).join("")
    : '<div class="empty">该体无 E-PORT 问题</div>');
  $("tag-ports").textContent = String(edges.length);
  $("panel-ports").innerHTML = parts.join("");
}

/* ---------- 任务 17 缺口 8b：函数族注册表（S22/VU-22 F 半） ---------- */

// 注册表命中：族名/模块/形态说明/代表函数名＋说明连接后小写子串匹配，空词＝全量（与 portRegistryHits 同构）
function formulaRegistryHits(formulas) {
  const families = (formulas && formulas.families) || [];
  const q = (state.formulaQuery || "").trim().toLowerCase();
  const hit = q
    ? families.filter(function (fam) {
        const hay = fam.name + " " + (fam.module || "") + " " + (fam.desc || "") + " " +
          (fam.functions || []).map(function (fn) {
            return fn.name + " " + (fn.desc || "");
          }).join(" ");
        return hay.toLowerCase().indexOf(q) >= 0;
      })
    : families;
  return { families: families, hit: hit, total: families.length, q: q };
}

// 族行：族名＋模块＋代表函数数；展开显示代表函数（名＋运行时反射锚＋说明）与形态说明（formulaOpen 记忆）
function formulaRegistryRows(reg) {
  if (!reg.hit.length) return '<div class="empty">无匹配函数族</div>';
  return reg.hit.map(function (fam) {
    const fns = fam.functions || [];
    const open = state.formulaOpen.has(fam.key);
    return '<div class="pfreg" data-formula-fam-row="' + esc(fam.key) + '">' +
      '<b class="pfreg-name">' + esc(fam.name) + "</b>" +
      '<span class="pfreg-meta">' + esc(fam.module || "") + " · " + fns.length + " 代表函数</span>" +
      (open
        ? '<div class="pfreg-fns">' +
            fns.map(function (fn) {
              return '<div class="pfreg-fn"><b>' + esc(fn.name) + "</b>" +
                "<code>" + esc(fn.anchor || "") + "</code>" +
                '<span class="pfreg-fndesc">' + esc(fn.desc || "") + "</span></div>";
            }).join("") +
            '<div class="pfreg-fndesc">' + esc(fam.desc || "") + "</div>" +
          "</div>"
        : "") +
      "</div>";
  }).join("");
}

// 计数行（ins-kv 语义）：命中族数＋命中族代表函数数/全量；过滤词或展开提示收尾
function formulaRegistryCountHTML(reg) {
  const hitFns = reg.hit.reduce(function (n, fam) { return n + (fam.functions || []).length; }, 0);
  const allFns = reg.families.reduce(function (n, fam) { return n + (fam.functions || []).length; }, 0);
  return "<em>函数族注册表</em> 共 " + reg.total + " 族 · 命中 " + reg.hit.length +
    " · 代表函数 " + hitFns + "/" + allFns +
    (reg.q ? "（过滤词 " + esc(reg.q) + "）" : "（点击族行展开代表函数）");
}

// 函数族注册表面板：数据 /api/graph formulas 视图（config/ports.py formula_registry_view，
// 代表函数行号运行时反射——formulas 按 §13.5 无运行时注册表，锚免漂移）；tag 显示代表函数总数
function renderFormulaRegistry() {
  const formulas = state.graph ? state.graph.formulas : null;
  if (!formulas || !formulas.families) {
    $("panel-formulas").innerHTML = '<div class="empty">等待函数族视图…</div>';
    $("tag-formulas").textContent = "—";
    return;
  }
  // 过滤框正被输入时，轮询只刷新列表/计数，不重建输入框（保焦点与输入法组合，镜像缺口 8 焦点守卫）
  const queryEl = $("formula-fam-query");
  if (queryEl && document.activeElement === queryEl) {
    const reg = formulaRegistryHits(formulas);
    const list = $("formula-fam-list");
    if (list) list.innerHTML = formulaRegistryRows(reg);
    const count = $("formula-fam-count");
    if (count) count.innerHTML = formulaRegistryCountHTML(reg);
    return;
  }
  const reg = formulaRegistryHits(formulas);
  const totalFns = ((formulas.summary && formulas.summary.functions) ??
    reg.families.reduce(function (n, fam) { return n + (fam.functions || []).length; }, 0));
  // 任务 17 合并总览收口（S22/VU-22）：P/F 全集总览同屏——端口族全集（A-I 九组，PortInspector「族注册表」分立浏览）
  // ＋函数族全集（A-D 四族，本面板下方分立浏览）；分立面板浏览之外补合并总览口径
  const portsView = state.graph ? state.graph.ports : null;
  const portFamNames = (portsView && portsView.families) ? Object.keys(portsView.families).sort() : [];
  const overview = "<em>全集总览（VU-22）</em> 端口族 " + portFamNames.length + " 族（A-I 九组）＋函数族 " +
    reg.total + " 族（A-D 四族）" + totalFns + " 代表函数";
  $("panel-formulas").innerHTML =
    '<div class="ins-kv" id="formula-overview">' + overview + "</div>" +
    '<div class="allreg-ports" id="formula-allreg">' +
      portFamNames.map(function (name) {
        return '<span class="allreg-chip" title="端口族（A-I 九组之一）——PortInspector「族注册表」分立浏览">' +
          esc(name) + "</span>";
      }).join("") + "</div>" +
    '<div class="ins-kv" id="formula-fam-count">' + formulaRegistryCountHTML(reg) + "</div>" +
    '<input class="psearch" id="formula-fam-query" type="text" ' +
      'placeholder="按族名/形态/代表函数过滤…" value="' + esc(state.formulaQuery || "") + '">' +
    '<div class="pfreg-list" id="formula-fam-list">' + formulaRegistryRows(reg) + "</div>";
  $("tag-formulas").textContent = String(totalFns);
}

/* ---------- BodyInspector ---------- */

function callsOf(body, t) {
  const fresh = t && t.calls ? t.calls[body.id] : null;
  return fresh && fresh.length ? fresh : body.calls || [];
}

/* ---------- M3 池详情（BodyInspector 扩展） ---------- */

// 选中池卡片/池统一体时取遥测池摘要（含最近转换与告警），否则回退图快照
function selectedPool(card, body) {
  const pools = (state.telemetry && state.telemetry.pools) || {};
  if (body && body.pool) return { id: body.id, pool: pools[body.id] || body.pool };
  if (card && card.pool) return { id: card.id, pool: pools[card.id] || card.pool };
  return null;
}

/**
 * 池状态、阶段分布表、最近转换（最多 10 条）与最近告警列表。
 * 数值全部来自 /api/telemetry 的 pools 摘要；缺字段显示「—」。
 */
function poolInspectorParts(pool) {
  const parts = [];
  try {
    if (!pool || typeof pool !== "object") return parts;
    const phases = Array.isArray(pool.phases) && pool.phases.length
      ? pool.phases
      : ["Candidate", "Admitted", "Resident", "Leaving", "Terminated"];
    const counts = pool.stage_counts && typeof pool.stage_counts === "object"
      ? pool.stage_counts : {};
    const throughput = pool.throughput && typeof pool.throughput === "object"
      ? pool.throughput : {};
    const capacity = Number(pool.capacity);
    const count = Number(pool.count ?? 0);
    const fill = Number(pool.fill);

    parts.push('<div class="ins-sep"></div>');
    parts.push('<div class="ins-title">池状态</div>');
    parts.push('<div class="ins-kv"><em>版本</em> v' + numText(pool.version) +
      " · <em>容量</em> " + count + "/" +
      (isFinite(capacity) && capacity > 0 ? capacity : "—") +
      " · <em>fill</em> " + (isFinite(fill) ? fill.toFixed(3) : "—") +
      " · <em>已应用</em> " + numText(pool.applied) +
      " · <em>转换</em> " + numText(pool.transitions) +
      " · <em>告警</em> " + numText(pool.alerts) + "</div>");

    parts.push(
      '<table class="ins-table ins-trans"><thead><tr>' +
      "<th>阶段</th><th>计数</th><th>占比</th></tr></thead><tbody>" +
      phases.map(function (phase) {
        const c = Number(counts[phase] ?? 0);
        const ratio = count > 0 ? ((c / count) * 100).toFixed(0) + "%" : "—";
        return "<tr><td>" + esc(phase) + "</td><td>" + c + "</td><td>" + ratio + "</td></tr>";
      }).join("") +
      "</tbody></table>"
    );
    parts.push('<div class="ins-kv"><em>throughput</em> 提交 ' +
      numText(throughput.submitted) + " · 接纳 " + numText(throughput.admitted) +
      " · 拒收 " + numText(throughput.rejected) +
      " · 到期 " + numText(throughput.expired) +
      " · 终止 " + numText(throughput.terminated) + "</div>");

    // 最近转换：最多 10 条，最新在前
    const transitions = Array.isArray(pool.recent_transitions)
      ? pool.recent_transitions.slice(-10).reverse() : [];
    parts.push('<div class="ins-title">最近转换</div>');
    if (!transitions.length) {
      parts.push('<div class="call">暂无转换记录</div>');
    } else {
      parts.push(
        '<table class="ins-table ins-trans"><thead><tr>' +
        "<th>ts</th><th>id</th><th>from → to</th><th>trigger</th></tr></thead><tbody>" +
        transitions.map(function (row) {
          return "<tr><td>" + numText(row.ts, 2) + "</td><td>" + esc(row.id) +
            "</td><td>" + esc(row.from) + " → " + esc(row.to) +
            "</td><td>" + esc(row.trigger) + "</td></tr>";
        }).join("") +
        "</tbody></table>"
      );
    }

    // 最近告警：最多 6 条，最新在前
    const alerts = Array.isArray(pool.recent_alerts)
      ? pool.recent_alerts.slice(-6).reverse() : [];
    parts.push('<div class="ins-title">最近告警</div>');
    if (!alerts.length) {
      parts.push('<div class="call">暂无告警</div>');
    } else {
      parts.push(alerts.map(function (row) {
        return '<div class="pool-alert-row"><span class="pa-ts">' + numText(row.ts, 2) +
          '</span><span class="pa-id">' + esc(row.id) +
          '</span><span class="pa-reason">' + esc(row.reason) + "</span></div>";
      }).join(""));
    }
  } catch (err) {
    return [];
  }
  return parts;
}

/**
 * 任务 17 缺口 6（S3/VU-03 O 类）：BodyInspector 五段逐段追踪。
 * 最近 10 次 fn 调用逐段展开：收段分类结果（按 kind/subject 分组）、路段路由表命中
 * （本层 vs 子体）、调段子体调用列表（叶子「无子体」）、算段函数调用列表（接缺口 3
 * FunctionTracer 通道）＋E 槽 transition/S 槽累加、发段产出事件列表/背压状态。
 * 段边界无引擎通道（engine/core.py:146 单 fn 调用）——仅算段耗时可测（fn 调用计时），其余「—」。
 * 任务 17 缺口 5（⑤ 17 代表行/VU-13）：算段函数标签 [A]-[D] 按本卡调用集族形态着色
 * （body.families 随缺口 3 通道采样归因；关态 {} 无标签）。
 */
function fiveTrackHTML(body, calls) {
  const five = body.five;
  if (!five) {
    return '<div class="ins-sep"></div><div class="ins-title">五段逐段追踪</div>' +
      '<div class="call">未激活——无五段数据</div>';
  }
  const receive = five.receive || {};
  const route = five.route || {};
  const dispatch = five.dispatch || {};
  const compute = five.compute || {};
  const emit = five.emit || {};
  const kinds = Object.keys(receive.by_kind || {}).map(function (key) {
    return key + "×" + receive.by_kind[key];
  }).join(" · ") || "—";
  const subjects = Object.keys(receive.by_subject || {}).slice(0, 8).map(function (key) {
    return key + "×" + receive.by_subject[key];
  }).join(" · ") || "—";
  const routeText = route.kind === "composite"
    ? "子体命中 " + Number(route.routed || 0) +
      (Number(route.unmatched || 0) ? " · 未匹配 " + Number(route.unmatched) : "") +
      " · 本层 vs 子体：" +
      ((route.children || []).length
        ? route.children.map(function (row) { return row.child + " " + row.count; }).join(" · ")
        : "无子体命中")
    : "本层直收（叶子无路由表）";
  const childText = !dispatch.leaf && (dispatch.children || []).length
    ? dispatch.children.map(function (child) {
        return child.id + "（路由 " + (child.routes ?? 0) + "）";
      }).join(" · ")
    : "无子体";
  const computeText = (compute.fn || "fn") + "(state,[events]) · Σ最近 " +
    Number(compute.recent_calls || 0) + " 次 " + fmtNum(Number(compute.compute_ms || 0)) +
    "ms · formulas.* 轨迹→FunctionTracer（缺口 3 通道）" +
    (compute.e_transitions !== null && compute.e_transitions !== undefined
      ? " · E 槽 transition " + compute.e_transitions : "") +
    (compute.s_summary ? " · S 槽累加 " + compute.s_summary : "");
  const backpressure = (emit.backpressure || []).map(function (row) {
    return row.stream + (Number(row.backpressure) ? "＝压 " + row.backpressure : "＝通");
  }).join(" · ");
  const emitText = (emit.latest_outputs === null || emit.latest_outputs === undefined
      ? "无产出记录"
      : "最近产出 " + emit.latest_outputs + " 事件") +
    " · 近 10 次产出 " + Number(emit.recent_outputs || 0) +
    " · 背压 " + (backpressure || "无产出流");
  const segRow = function (name, text, ms, extra) {
    // 缺口 5：extra＝算段 [A]-[D] 标签原始 HTML（fnTagsHTML 产物，不入 esc）
    return "<tr><td>" + esc(name) + "</td><td>" + esc(text) + (extra || "") +
      "</td><td>" + esc(ms) + "</td></tr>";
  };
  const dash = "—（段边界无引擎通道）";
  return '<div class="ins-sep"></div><div class="ins-title">五段逐段追踪（收/路/调/算/发）</div>' +
    '<table class="ins-table ins-five"><thead><tr>' +
    "<th>段</th><th>可推导数据</th><th>耗时</th></tr></thead><tbody>" +
    segRow("收", "kind：" + kinds + " ｜ subject：" + subjects, dash) +
    segRow("路", routeText, dash) +
    segRow("调", childText, dash) +
    segRow("算", computeText, fmtNum(Number(compute.compute_ms || 0)) + "ms",
      fnTagsHTML(body.families)) +
    segRow("发", emitText, dash) +
    "</tbody></table>" +
    // 任务 17 缺口 5（⑤/VU-13）：算段函数标签独立行——本卡调用集族形态 [A]-[D] 着色
    '<div class="ins-title">算段函数标签（本卡调用集族形态）</div>' +
    '<div class="call">' + (Object.keys(body.families || {}).length
      ? fnTagsHTML(body.families) +
        "<i>——随缺口 3 通道采样归因（体×族调用计数），[A]-[D] 与 FunctionTracer 族签同色板</i>"
      : "未采样——「调试视图」开启（缺口 3 通道门控）后，本卡 fn 调用命中的函数族标签在此着色") +
    "</div>" +
    '<div class="call">段边界无引擎通道——仅算段耗时可测（fn 调用计时），其余段标「—」</div>' +
    '<div class="ins-title">最近 10 次逐段展开</div>' +
    '<table class="ins-table ins-five"><thead><tr>' +
    "<th>#iter</th><th>收 received→inputs</th><th>算 ms</th><th>发 outputs</th></tr></thead><tbody>" +
    (calls.length
      ? calls.slice().reverse().map(function (call) {
          return "<tr><td>" + (call.iteration ?? "-") + "</td><td>" +
            Number(call.received ?? call.inputs ?? 0) + "→" + Number(call.inputs ?? 0) +
            "</td><td>" + call.ms + "</td><td>" + Number(call.outputs ?? 0) + "</td></tr>";
        }).join("")
      : '<tr><td colspan="4">暂无调用记录</td></tr>') +
    "</tbody></table>";
}

function renderInspector() {
  const graph = state.graph;
  const telemetry = state.telemetry;
  if (!graph) {
    $("panel-inspector").innerHTML =
      '<div class="empty">等待图数据…</div>';
    return;
  }
  const body = graph.bodies.find(function (item) {
    return item.id === state.selectedBody;
  });
  const card = graph.cards.find(function (item) {
    return item.id === state.selectedCard;
  });
  const parts = [];

  parts.push(
    '<div class="chips">' +
      graph.bodies
        .map(function (item) {
          return '<button class="chip' + (item.id === state.selectedBody ? " on" : "") +
            '" data-body="' + esc(item.id) + '">' + esc(item.id) + "</button>";
        })
        .join("") +
      "</div>"
  );

  if (card) {
    parts.push('<div class="ins-title">卡片 · ' + esc(card.name) + "</div>");
    parts.push('<div class="ins-kv"><em>id</em> ' + esc(card.id) +
      " · <em>列</em> " + esc(card.column) +
      " · <em>角色</em> " + esc(card.role) +
      " · <em>形状</em> " + esc(card.shape) + "</div>");
    parts.push('<div class="ins-kv"><em>订阅</em> ' +
      (card.subs.length ? card.subs.map(esc).join(", ") : "—") + "</div>");
    parts.push('<div class="ins-kv"><em>产出</em> ' +
      (card.prods.length ? card.prods.map(esc).join(", ") : "—") + "</div>");
    parts.push('<div class="ins-kv"><em>说明</em> ' + esc(card.desc) + "</div>");
    parts.push('<div class="ins-kv"><em>定时</em> ' +
      (card.timer
        ? esc(card.timer.kind) + " · next " + fmtNum(card.timer.next) +
          " · interval " + fmtNum(card.timer.interval) +
          " · end " + fmtNum(card.timer.end_time)
        : "无定时注册") + "</div>");
    parts.push('<div class="ins-kv"><em>状态</em> ' +
      (card.active ? "已激活 · state " + card.state_bytes + "B" : "未激活（M0 示例体为 demo.mapper / demo.sink）") +
      "</div>");
    if (card.container) {
      const container = card.container;
      parts.push('<div class="ins-kv"><em>容器</em> ' +
        (container.pure_organizer
          ? "纯组织 · 无本层 state（可被消除）"
          : "有功能 · 本层 state " + esc(container.local_state_schema || "—")) +
        (container.category ? " · 分类 " + esc(container.category) : "") +
        (isEliminated(card.id) ? " · 已消除（订阅表已重写）" : "") + "</div>");
    } else if (card.active) {
      const keys = Array.isArray(card.state_schema) ? card.state_schema : [];
      parts.push('<div class="ins-kv"><em>容器</em> ' +
        (keys.length
          ? "有功能 · 本层 state " + esc(keys.join(" · "))
          : "纯组织 · 无本层 state") +
        (isEliminated(card.id) ? " · 已消除（订阅表已重写）" : "") + "</div>");
    }
    const cardStats = cardStatsRows(card, 8);
    if (cardStats.length) {
      parts.push('<div class="ins-title">业务 stats</div>');
      parts.push('<div class="ins-stats">' + cardStats.map(function (row) {
        return '<div class="ins-stat"><em>' + esc(row[0]) + "</em> " + esc(row[1]) + "</div>";
      }).join("") + "</div>");
    }
  }

  if (body) {
    const calls = callsOf(body, telemetry);
    parts.push('<div class="ins-sep"></div>');
    parts.push('<div class="ins-title">统一体 · ' + esc(body.id) + "</div>");
    parts.push('<div class="ins-kv"><em>标签</em> ' + esc(body.label || "—") + "</div>");
    parts.push('<div class="ins-kv"><em>签名</em> fn(state, [events]) → (state, [events])</div>');
    parts.push('<div class="ins-kv"><em>订阅</em> ' +
      (body.subscribe.length ? body.subscribe.map(esc).join(", ") : "—") + "</div>");
    parts.push('<div class="ins-kv"><em>产出</em> ' +
      (body.produce.length ? body.produce.map(esc).join(", ") : "—") + "</div>");
    parts.push('<div class="ins-kv"><em>state 字节</em> ' + body.state_bytes + "B</div>");
    if (body.dispatch && body.dispatch.length) {
      parts.push('<div class="ins-sep"></div>');
      parts.push('<div class="ins-title">分发表</div>');
      parts.push(
        '<table class="ins-table"><thead><tr><th>规则</th><th>子体</th>' +
        "<th>kinds</th><th>subjects</th></tr></thead><tbody>" +
        body.dispatch
          .map(function (rule, index) {
            return "<tr><td>#" + (index + 1) + "</td>" +
              "<td>" + esc(rule.child) + "</td>" +
              "<td>" + esc(rule.kinds ? rule.kinds.join(", ") : "全部") + "</td>" +
              "<td>" + esc(rule.subjects ? rule.subjects.join(", ") : "全部") + "</td></tr>";
          })
          .join("") +
        "</tbody></table>"
      );
    }
    if (body.children && body.children.length) {
      parts.push('<div class="ins-title">子体状态</div>');
      body.children.forEach(function (child) {
        parts.push('<div class="kid-row"><span class="kid-id">' + esc(child.id) +
          "</span><span class=\"kid-route\">路由 " + (child.routes ?? 0) +
          "</span><span class=\"kid-state\">" + (child.state_bytes ?? 0) + "B</span></div>");
      });
    }
    // M2：BodyInspector 展示父→子最近路由记录（数据来自 trace 旁路的 recent_routes）；
    // 任务 18 单元 2（①S8 O 类，规范 L366-367）：「路」段最近 10 次路由——
    // 输入事件 → 命中的绑定条目（kind 反查 dispatch 规则；查不到＝定时/代理通道）→ 子体
    const recentRoutes = ((telemetry && telemetry.recent_routes) || []).filter(function (item) {
      return item.parent === body.id;
    });
    if (recentRoutes.length) {
      parts.push('<div class="ins-title">最近 10 次路由（输入事件 → 命中绑定条目 → 子体）</div>');
      const rules = body.dispatch || [];
      recentRoutes.slice(-10).forEach(function (item) {
        const rule = rules.find(function (candidate) {
          return candidate.child === item.child &&
            (candidate.kinds == null || candidate.kinds.indexOf(item.kind) >= 0);
        });
        const entry = rule
          ? "绑定 " + esc(rule.child) + "←kinds:" + (rule.kinds == null ? "全部" : esc(rule.kinds.join("｜"))) +
            "/subjects:" + (rule.subjects == null ? "全部" : esc(rule.subjects.join("｜")))
          : "定时/代理通道（不经 dispatch 规则表）";
        parts.push('<div class="call"><span class="ok">' + esc(item.child) + "</span> ← " +
          esc(item.kind) + ' <span class="rt-entry">[' + entry + "]</span></div>");
      });
    }
    const entity = (telemetry && telemetry.entity_stores && telemetry.entity_stores[body.id]) ||
      body.entity;
    if (entity) {
      parts.push('<div class="ins-sep"></div>');
      parts.push('<div class="ins-title">实体状态</div>');
      parts.push('<div class="ins-kv"><em>实体数</em> ' + entity.count +
        " · <em>版本</em> v" + entity.version +
        " · <em>已应用</em> " + (entity.applied ?? 0) + " 条 delta</div>");
    }
    parts.push('<div class="ins-kv"><em>定时</em> ' +
      (body.timer
        ? esc(body.timer.kind) + " · next " + fmtNum(body.timer.next) +
          " · interval " + fmtNum(body.timer.interval) +
          " · end " + fmtNum(body.timer.end_time)
        : "无定时注册") + "</div>");
    parts.push('<div class="ins-kv"><em>最近调用</em> ' + calls.length + " 次</div>");
    if (calls.length) {
      parts.push(
        calls
          .slice()
          .reverse()
          .map(function (call) {
            return '<div class="call"><span class="ok">#' + (call.iteration ?? "-") + "</span> 入=" +
              call.inputs + " " + call.in_bytes + "B→" + call.out_bytes +
              "B 出=" + call.outputs + " " + call.ms + "ms" +
              (call.received !== undefined && call.received !== call.inputs
                ? " 收=" + call.received + "→滤后" + call.inputs : "") +
              "</div>";
          })
          .join("")
      );
    } else {
      parts.push('<div class="call">暂无调用记录</div>');
    }
    // 任务 17 缺口 6（S3/VU-03 O 类）：五段逐段追踪（收/路/调/算/发可推导数据＋最近 10 次展开）
    parts.push(fiveTrackHTML(body, calls));
    $("tag-body").textContent = body.id;
  } else {
    parts.push('<div class="ins-sep"></div>');
    parts.push('<div class="empty">点击上方统一体或画布卡片查看详情</div>');
    $("tag-body").textContent = "—";
  }

  // M3：池卡片/池统一体的池状态、最近转换与告警（追加在既有区块之后）
  const activePool = selectedPool(card, body);
  if (activePool) {
    poolInspectorParts(activePool.pool).forEach(function (item) {
      parts.push(item);
    });
  }

  $("panel-inspector").innerHTML = parts.join("");
  applySelection();
}

/* ---------- 任务 17 缺口 1：SixSlotViewer（U 类）——六槽 L/E/C/B/S/V 实时状态 ---------- */
// VU-02 同源：本面板读 graph.bodies[].slots，卡片六槽摘要区（cardHTML）读 graph.cards[].slots，
// 两者＝run.py _body_view 同一 six_slot_view 产物（声明 config/slots.py）——数据层同源。
/* 任务 18 单元 1（③ U2/U3/U4、① S2/S21）：槽展开与最近 10 次变更记录渲染 */
// 数据＝GET /api/slotlog?body=…（run.py System._track_slots/slotlog_view：每帧六槽对比，
// 旧/新摘要＋来源归因 fn/事件 kind/定时/原语 formulas.* 增量；debug-views 门控，生产关态零开销）

function fmtSlotTs(ts) {
  const n = Number(ts);
  if (!isFinite(n) || n <= 0) return "—";
  const d = new Date(n * 1000);
  const p = function (v, w) { return String(v).padStart(w || 2, "0"); };
  return p(d.getHours()) + ":" + p(d.getMinutes()) + ":" + p(d.getSeconds()) + "." + p(d.getMilliseconds(), 3);
}

function slotRecordHTML(rec) {
  const prims = rec.prims && Object.keys(rec.prims).length
    ? Object.keys(rec.prims).map(function (name) { return esc(name) + "×" + rec.prims[name]; }).join("、")
    : "—";
  const kinds = rec.kinds && Object.keys(rec.kinds).length
    ? Object.keys(rec.kinds).map(function (k) { return esc(k) + "×" + rec.kinds[k]; }).join("、")
    : "—";
  const keys = (rec.keys || []).map(function (row) {
    return '<span class="sl-key sl-op-' + esc(row.op) + '">' + esc(row.op) + " " + esc(row.key) + ": " +
      esc(row.op === "增" ? row.new : row.old) + " → " + esc(row.new) + "</span>";
  }).join("");
  return (
    '<div class="sl-row">' +
    '<div class="sl-head"><b>#' + esc(rec.iter) + "</b>" +
    '<span class="sl-ts">' + esc(fmtSlotTs(rec.ts)) + "</span>" +
    '<span class="sl-src">来源：算段 ' + esc(rec.fn || "—") + (rec.timer ? " · 定时" : "") +
    (rec.ran ? "" : " · 本帧未运行") + "</span>" +
    '<span class="sl-prims">原语：' + prims + "</span>" +
    '<span class="sl-kinds">事件：' + kinds + "</span></div>" +
    '<div class="sl-diff"><i>' + esc(rec.old_summary) + "</i> → <b>" + esc(rec.new_summary) + "</b>" +
    "<em>" + String(rec.old_bytes) + "B → " + String(rec.new_bytes) + "B</em></div>" +
    (keys ? '<div class="sl-keys">' + keys + "</div>" : "") +
    "</div>"
  );
}

// 任务 18 单元 2（①S2 槽间跳转）：相邻槽键（沿 view.order＝SLOT_ORDER 循环）
function slotNeighborKey(view, dir) {
  const order = (view && view.order) || [];
  const idx = order.indexOf(state.slotOpen);
  if (idx < 0 || !order.length) return null;
  return order[(idx + dir + order.length) % order.length];
}

// 任务 18 单元 2（①S8/②VU-08，规范 L363-374）：B 槽展开显示绑定表完整内容＋
// 构造期展开后的固定跳转表（19.11 预展开——expanded_children sdk/composite.py:242
// → child_view 查表视图；运行时查表，叶子诚实标注）
function slotBindingsHTML(body) {
  const rules = body.dispatch || [];
  const children = body.children || [];
  if (!rules.length && !children.length) {
    return '<div class="empty">叶子统一体：无绑定表/预展开跳转表（B 槽＝bindings 键位，本层直收）</div>';
  }
  const ruleRows = rules.map(function (rule) {
    return '<div class="sl-row"><div class="sl-head"><b>' + esc(rule.child) + "</b>" +
      '<span class="sl-kinds">kinds：' + (rule.kinds == null ? "全部" : esc(rule.kinds.join("｜"))) + "</span>" +
      '<span class="sl-prims">subjects：' + (rule.subjects == null ? "全部" : esc(rule.subjects.join("｜"))) + "</span></div></div>";
  }).join("");
  const jumpRows = children.map(function (child) {
    return '<div class="ss-jump-row"><b>' + esc(child.id) + "</b><span>" + esc(child.label || "") + "</span>" +
      '<span class="ss-jump-sub">订阅 ' + String((child.subscribe || []).length) +
      " · 产出 " + String((child.produce || []).length) + "</span>" +
      '<span class="ss-jump-route">路由 ' + String(child.routes ?? 0) + "</span>" +
      "<span>" + String(child.state_bytes ?? 0) + "B</span></div>";
  }).join("");
  return (
    '<div class="ss-bind"><em>绑定表完整内容</em>（dispatch 规则顺序匹配：kinds/subjects 省略＝全部）' +
    (ruleRows || '<div class="empty">无 dispatch 规则</div>') + "</div>" +
    '<div class="ss-bind"><em>预展开固定跳转表</em>（19.11 构造期展开——运行时查表视图）' +
    (jumpRows || '<div class="empty">无展开子体</div>') + "</div>"
  );
}

function slotExpandHTML(body, view) {
  const slotKey = state.slotOpen;
  if (!slotKey) return "";
  const slot = view.slots.find(function (s) { return s.key === slotKey; }) || null;
  const log = (state.slotlog && state.slotlog.body_id === body.id && state.slotlog.slots[slotKey]) || [];
  const records = log.slice(0, 10);
  // 任务 18 单元 2（①S2 槽间跳转）：展开头部 ◀/▶ 沿 view.order 循环切槽
  const prevKey = slotNeighborKey(view, -1);
  const nextKey = slotNeighborKey(view, 1);
  return (
    '<div class="ss-expand">' +
    '<div class="ss-nav">' +
    (prevKey ? '<button data-slot-nav="-1" title="槽间跳转（S2）：上一槽">◀ ' + esc(prevKey) + "</button>" : "") +
    "<b>" + esc(slotKey) + " 槽</b>" +
    (nextKey ? '<button data-slot-nav="1" title="槽间跳转（S2）：下一槽">' + esc(nextKey) + " ▶</button>" : "") +
    "</div>" +
    '<div class="ins-kv"><em>' + esc(slotKey) + " 槽 schema</em> " + esc(slot ? slot.name : "—") +
    " · <em>空提示</em> " + esc(slot ? slot.empty_hint : "—") +
    " · <em>字节</em> " + (slot && !slot.empty ? String(slot.bytes) + "B" : "0B（空）") +
    " · <em>变更记录</em> " + String(records.length) + "/10" +
    (state.slotlog && state.slotlog.enabled === false ? " · <em>采样关闭——「调试视图」开关（右上角）门控记录</em>" : "") +
    "</div>" +
    // 任务 18 单元 2（①S8/②VU-08）：B 槽展开——绑定表完整内容＋预展开固定跳转表
    (slotKey === "B" ? slotBindingsHTML(body) : "") +
    (records.length
      ? records.map(slotRecordHTML).join("")
      : '<div class="empty">本槽尚无变更记录——开启右上角「调试视图」后逐帧记录；本槽未变化或处于首帧基线</div>') +
    "</div>"
  );
}

async function fetchSlotlog(bodyId) {
  try {
    state.slotlog = await getJSON("/api/slotlog?body=" + encodeURIComponent(bodyId));
    renderSixSlotViewer();
  } catch (err) {
    state.error = err.message;
  }
}

// 任务 18 单元 3（①S14/S15、③U4/业务7）：槽格增强渲染——L 环形缓冲格子（键 tail 末值
// 序列，新值在右）、V 横截面网格（top 按值降序＋排名，权威来源＝体内横截面键）、权重
// 饼图（CSS conic-gradient——0.5 禁第二套图形语法，CSS 原生实现）
function slotRingHTML(slot) {
  var entry = null;
  slot.entries.forEach(function (item) { if (!entry && item.tail) entry = item; });
  if (!entry) return "";
  return '<div class="ss-ring" title="L 环形缓冲：' + esc(entry.key) + " 末 " +
    entry.tail.length + ' 值（新值在右，悬停看值）">' +
    entry.tail.map(function (value, index) {
      return '<span class="ss-sq' + (index === entry.tail.length - 1 ? " last" : "") +
        '" title="' + esc(value) + '"></span>';
    }).join("") + "</div>";
}

function slotVGridHTML(slot) {
  var rows = [];
  slot.entries.forEach(function (entry) {
    if (entry.top) {
      entry.top.forEach(function (row) { rows.push({ key: row.key, value: row.value, src: entry.key }); });
    }
  });
  if (!rows.length) return "";
  rows.sort(function (a, b) { return parseFloat(b.value) - parseFloat(a.value); });
  return '<div class="ss-vhead">横截面（按值降序 · 权威来源：' + esc(rows[0].src) + " 键）</div>" +
    '<div class="ss-vgrid">' + rows.map(function (row, index) {
      return '<div class="ss-vcell"><em>' + (index + 1) + "</em>" + esc(row.key) +
        "<b>" + esc(row.value) + "</b></div>";
    }).join("") + "</div>";
}

function slotPieHTML(body, slot) {
  if (!/weight/i.test(body.id)) return "";
  var rows = [];
  slot.entries.forEach(function (entry) {
    if (entry.top) entry.top.forEach(function (row) { rows.push({ key: row.key, value: row.value }); });
  });
  if (!rows.length) return "";
  var colors = ["#4a90d9", "#e6b24c", "#6bc985", "#e06a6a", "#9d7fd9", "#5cc0c0"];
  var top = rows.slice(0, 6);
  var total = 0;
  top.forEach(function (row) { total += Math.max(parseFloat(row.value) || 0, 0); });
  if (total <= 0) {
    return '<div class="ss-pie-note">饼图：权重非正数合计 0，跳过归一</div>';
  }
  var stops = [];
  var acc = 0;
  top.forEach(function (row, index) {
    var share = Math.max(parseFloat(row.value) || 0, 0) / total;
    var from = (acc * 100).toFixed(2);
    acc += share;
    var to = (acc * 100).toFixed(2);
    var color = colors[index % colors.length];
    stops.push(from + "% " + color);
    stops.push(to + "% " + color);
  });
  return '<div class="ss-pie-wrap"><div class="ss-pie" style="background:conic-gradient(' +
    stops.join(",") + ')"></div><div class="ss-pie-legend">' +
    top.map(function (row, index) {
      var share = ((Math.max(parseFloat(row.value) || 0, 0) / total) * 100).toFixed(1);
      return '<div><i style="background:' + colors[index % colors.length] + '"></i>' +
        esc(row.key) + " <b>" + esc(row.value) + "</b>（" + share + "%）</div>";
    }).join("") + "</div></div>";
}

function renderSixSlotViewer() {
  const graph = state.graph;
  if (!graph) {
    $("panel-sixslots").innerHTML = '<div class="empty">等待图数据…</div>';
    return;
  }
  const body = graph.bodies.find(function (item) {
    return item.id === state.selectedBody;
  });
  const parts = [];
  parts.push(
    '<div class="chips">' +
      graph.bodies.map(function (item) {
        return '<button class="chip' + (item.id === state.selectedBody ? " on" : "") +
          '" data-body="' + esc(item.id) + '">' + esc(item.id) + "</button>";
      }).join("") +
      "</div>"
  );
  if (!body || !body.slots) {
    $("tag-slots").textContent = "—";
    parts.push('<div class="empty">点击画布卡片或在下方选择运行中的统一体</div>');
    $("panel-sixslots").innerHTML = parts.join("");
    return;
  }
  const view = body.slots;
  parts.push('<div class="ins-title">六槽 · ' + esc(body.id) + "</div>");
  parts.push(
    '<div class="ins-kv"><em>schema</em> ' + esc(view.version) +
    " · <em>state 键</em> " + String(view.state_keys) +
    " · <em>字节</em> " + String(view.total_bytes) + "B</div>"
  );
  // 2×3 网格（业务 S2：槽名+摘要+字节大小；空槽＝需求原文 empty_hint）
  // 任务 18 单元 1（③ U2/U4）：槽格可点击展开——schema/当前值/最近 10 次变更记录
  parts.push('<div class="ss-grid">');
  view.slots.forEach(function (slot) {
    parts.push(
      '<div class="ss-cell ss-' + esc(slot.key) + (slot.empty ? " ss-empty" : "") +
        (state.slotOpen === slot.key ? " ss-open" : "") + '" data-slot="' + esc(slot.key) +
        '" title="点击展开：schema/当前值/最近 10 次变更（任务 18 单元 1）">' +
        '<div class="ss-name">' + esc(slot.key) + " " + esc(slot.name) + "</div>" +
        '<div class="ss-sum">' + esc(slot.summary) + "</div>" +
        '<div class="ss-bytes">' + (slot.empty ? "—" : String(slot.bytes) + "B") + "</div>" +
        // 任务 18 单元 3（①S14/S15、③U4/业务7）：L 环形格子 / V 横截面网格＋权重饼图
        (slot.key === "L" ? slotRingHTML(slot) : "") +
        (slot.key === "V" ? slotVGridHTML(slot) + slotPieHTML(body, slot) : "") +
        (slot.entries.length
          ? '<div class="ss-entries">' + slot.entries.map(function (entry) {
              return '<div class="ss-entry"><span>' + esc(entry.key) + "</span><b>" +
                esc(entry.summary) + "</b><i>" + String(entry.bytes) + "B</i></div>";
            }).join("") + "</div>"
          : "") +
        "</div>"
    );
  });
  parts.push("</div>");
  // 任务 18 单元 1（③ U2/U3/U4）：展开区——schema/当前值（键明细已在上）/最近 10 次变更＋来源归因
  parts.push(slotExpandHTML(body, view));
  if (view.unclassified.length) {
    parts.push('<div class="ss-unclassified"><em>未归类</em>（诚实原则，不许猜）' +
      view.unclassified.map(function (entry) {
        return '<div class="ss-entry"><span>' + esc(entry.key) + "</span><b>" +
          esc(entry.summary) + "</b><i>" + String(entry.bytes) + "B</i></div>";
      }).join("") + "</div>");
  }
  $("tag-slots").textContent = String(view.total_bytes) + "B";
  $("panel-sixslots").innerHTML = parts.join("");
}

/* ---------- FunctionTracer ---------- */
// 任务 17 缺口 3（F 类/② VU-14/15/16/③ F1-F3）：fn 调用窗口内 formulas.* 调用全字段。
// 数据 /api/graph fntrace 键＝run.py _FnSampler（sys.setprofile 采样器，CPython 专用），
// 缺口 13 debug-views 开关门控（initDebugViews 联动 POST /api/fntrace，生产关态零开销）；
// 面板按族别/函数名筛选；过滤框为 index.html 静态壳元素，重渲染不重建（焦点不中断）。
function fmtNs(ns) {
  var value = Number(ns) || 0;
  if (value >= 1e6) return (value / 1e6).toFixed(2) + "ms";
  if (value >= 1e3) return (value / 1e3).toFixed(1) + "µs";
  return value + "ns";
}

function fnFamilyChipsHTML(active) {
  return [["ALL", "全部"], ["A", "族 A"], ["B", "族 B"], ["C", "族 C"], ["D", "族 D"]]
    .map(function (item) {
      return '<button class="chip' + (active === item[0] ? " on" : "") +
        '" data-fn-family="' + item[0] + '">' + item[1] + "</button>";
    }).join("");
}

// 任务 18 单元 5（①S5 F 类 L273-278、②VU-05）：「原语调用」标签页——
// 最近 10 次原语调用：原语名、参数摘要、影响槽、耗时（来源 fn 本帧 ms，段级口径诚实标注）。
function primCallsHTML(primcalls) {
  if (!primcalls) return "";
  const rows = (primcalls.rows || []).slice().reverse();
  const body = rows.length
    ? rows.map(function (row) {
        return '<div class="pc-row">' +
          "<b>" + (row.prim ? esc(row.prim) : "（事件/定时通道）") + "</b>" +
          '<span class="pc-params">' + esc(row.params || "—") + "</span>" +
          '<span class="pc-slot">槽 ' + esc(row.slot) + " · " + esc(row.body_id) + "</span>" +
          '<span class="pc-ms">' + (row.ms == null ? "—" : String(row.ms) + "ms") + "</span>" +
          "<i>#" + esc(row.iter) + (row.timer ? " · 定时" : "") + " · " + esc(row.fn || "—") + "</i>" +
          "</div>";
      }).join("")
    : '<div class="empty">暂无原语调用记录——开启调试视图并运行后，槽变更携带的原语增量在此逐条列出</div>';
  return '<div class="ft-block"><div class="ft-block-title">原语调用（最近 10 次：原语名/参数摘要/影响槽/耗时）</div>' +
    body + '<div class="ft-note">耗时＝来源 fn 本帧 ms（段级口径——原语级无独立计时通道）；参数摘要＝键级 old→new；数据＝graph.primcalls（run.py primcalls_view）</div></div>';
}

// 任务 18 单元 4（②VU-14、①F4，13.5.2）：形态 B 交叉验证运行时面——
// 增量（生产路径＝formulas.family_b 真函数）vs 批量（研究路径重算）逐对 max|Δ|；
// 数据＝graph.accel.xvalidate（run.py config/xvalidate.py，seed=7 确定性）。
function xvalidateHTML(accel) {
  const xval = accel && accel.xvalidate;
  if (!xval) return "";
  const rows = (xval.pairs || []).map(function (row) {
    return '<div class="xv-row' + (row.pass ? "" : " bad") + '">' +
      "<b>" + esc(row.name) + "</b>" +
      '<span class="xv-diff">max|Δ| ' + String(row.error) + "</span>" +
      '<span class="xv-tol">容差 ' + String(row.tol) + (row.approx ? "（P² 近似·相对）" : "（精确）") + "</span>" +
      '<span class="xv-pass">' + (row.pass ? "通过" : "未过") + "</span>" +
      "<i>增量 " + fmtNs(row.inc_ns) + " · 批量 " + fmtNs(row.batch_ns) + " · 比对 " + String(row.compared) + " 前缀</i></div>";
  }).join("");
  return '<div class="ft-block"><div class="ft-block-title">形态 B 交叉验证（13.5.2：增量 vs 批量 · seed=' +
    String(xval.seed) + " · n=" + String(xval.n) + "）" +
    (xval.all_pass ? ' <span class="xv-all ok">全部通过</span>' : ' <span class="xv-all bad">存在未过</span>') +
    "</div>" + rows + "</div>";
}

// 任务 18 单元 4（②VU-15，形态 C 排名变化）：V 槽变更记录＝排名变化观测——
// state.slotlog（/api/slotlog，任务 18 单元 1 通道）V 槽逐记录键级 old→new。
function rankChangeHTML() {
  const log = state.slotlog;
  if (!log || !log.slots || !log.slots.V || !log.slots.V.length) return "";
  const rows = log.slots.V.slice(0, 5).map(function (rec) {
    const keys = (rec.keys || []).map(function (row) {
      return '<span class="rk-key">' + esc(row.key) + ": " + esc(row.old) + " → " + esc(row.new) + "</span>";
    }).join("");
    return '<div class="rk-row"><b>#' + esc(rec.iter) + "</b> " + esc(fmtSlotTs(rec.ts)) +
      (keys ? ' <span class="rk-keys">' + keys + "</span>" : ' <i>（摘要级变化）</i>') + "</div>";
  }).join("");
  return '<div class="ft-block"><div class="ft-block-title">形态 C 排名变化（V 槽变更记录 · ' +
    esc(log.body_id || "") + "）</div>" + rows + "</div>";
}

// 任务 18 单元 4（②VU-16、①F6）：形态 D 定时调用面板——迭代次数（dret.iterations）＋
// 收敛/降级（status：converged/max_iter/degenerate_diagonal）＋每调用分配计数。
function familyDHTML(funcs) {
  const dRows = funcs.filter(function (fn) { return fn.family === "D"; });
  if (!dRows.length) return "";
  const rows = dRows.map(function (fn) {
    const dret = fn.dret;
    const iter = dret ? String(dret.iterations ?? "—") : "—";
    const status = dret ? String(dret.status) : "—";
    const degraded = dret && dret.status !== "converged";
    const alloc = (fn.recent || []).map(function (snap) { return snap.alloc; })
      .filter(function (v) { return v != null; });
    return '<div class="fd-row">' +
      "<b>" + esc(fn.name) + "</b>" +
      '<span>迭代次数 ' + iter + "</span>" +
      '<span>调用 ×' + String(fn.count) + "</span>" +
      "<span>Σ " + fmtNs(fn.total_ns) + "</span>" +
      '<span class="' + (degraded ? "fd-degraded" : "fd-ok") + '">' +
      (degraded ? "降级/未收敛：status=" + esc(status) : "已收敛（" + esc(status) + "）") + "</span>" +
      (alloc.length ? "<i>每调用分配 " + esc(alloc.join("/")) + " 块</i>" : "") +
      "</div>";
  }).join("");
  return '<div class="ft-block"><div class="ft-block-title">形态 D 定时调用（迭代次数/超时降级 · 13.4.4）</div>' +
    rows + '<div class="ft-note">降级语义：体内优化器空输入/退化时保留 last_weights（体内语义）；' +
    "status=max_iter＝迭代上限未收敛、degenerate_diagonal＝对角退化降级等权</div></div>";
}

// 任务 18 单元 4（②VU-17、①F7/F8，13.6/13.11）：四层加速体系＋十项清单——
// 诚实裁决（未做即未做：实现层 fail、硬件层 partial 有证据）。
function accelHTML(accel) {
  if (!accel) return "";
  const verdictText = { pass: "✓", partial: "◐", fail: "✗", runtime: "⟳" };
  const layers = (accel.four_layers || []).map(function (layer) {
    return '<div class="al-layer"><b>' + esc(layer.name) + " " +
      (verdictText[layer.verdict] || layer.verdict) + "</b><span>" + esc(layer.goal) + "</span>" +
      '<div class="al-ev">' + (layer.evidence || []).map(esc).join("<br>") + "</div></div>";
  }).join("");
  const counts = accel.checklist_counts || {};
  const checks = (accel.checklist || []).map(function (item) {
    return '<div class="al-check ' + (item.verdict === "pass" ? "ok" : item.verdict === "fail" ? "bad" : "half") + '">' +
      "<b>" + esc(item.id) + " " + (verdictText[item.verdict] || item.verdict) + "</b>" +
      "<span>" + esc(item.text) + "</span><i>" + (item.evidence || []).map(esc).join("；") + "</i></div>";
  }).join("");
  return '<div class="ft-block"><div class="ft-block-title">四层加速体系（13.6：算法→实现→架构→硬件）＋' +
    "十项判定清单（13.11：" + String(counts.pass || 0) + "✓/" + String(counts.partial || 0) + "◐/" +
    String(counts.fail || 0) + "✗，诚实裁决）</div>" +
    layers + checks + "</div>";
}

// 任务 18 单元 4（②VU-17）：右下角加速层摘要徽章——四层裁决＋十项计数；
// 点击展开 FunctionTracer 面板（<details> open）。
function renderAccelBadge() {
  const accel = state.graph && state.graph.accel;
  let badge = $("accel-badge");
  if (!accel) {
    if (badge) badge.style.display = "none";
    return;
  }
  if (!badge) {
    badge = document.createElement("div");
    badge.id = "accel-badge";
    badge.addEventListener("click", function () {
      const panel = document.getElementById("panel-fntrace");
      if (panel) {
        const details = panel.closest("details");
        if (details) details.open = true;
        panel.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    });
    document.body.appendChild(badge);
  }
  const v = { pass: "✓", partial: "◐", fail: "✗", runtime: "⟳" };
  const counts = accel.checklist_counts || {};
  badge.style.display = "";
  badge.innerHTML = "加速：算法" + (v[(accel.four_layers[0] || {}).verdict] || "—") +
    " 实现" + (v[(accel.four_layers[1] || {}).verdict] || "—") +
    " 架构" + (v[(accel.four_layers[2] || {}).verdict] || "—") +
    " 硬件" + (v[(accel.four_layers[3] || {}).verdict] || "—") +
    " · 十项 " + String(counts.pass || 0) + "✓/" + String(counts.partial || 0) + "◐/" +
    String(counts.fail || 0) + "✗";
  badge.title = "四层加速体系（13.6）＋函数加速判定清单十项（13.11）——点击展开 FunctionTracer";
}

function renderFunctionTracer() {
  var list = $("fntrace-list");
  if (!list) return;
  var trace = (state.graph && state.graph.fntrace) || { enabled: false, funcs: [] };
  var funcs = trace.funcs || [];
  var hint = $("fntrace-hint");
  var filters = $("fntrace-filters");
  var chips = $("fntrace-family-chips");
  var countEl = $("fntrace-count");
  if (!trace.enabled) {
    hint.textContent = "采样关闭——「调试视图」开关（右上角）门控，生产关态零开销";
    filters.style.display = "none";
    // 任务 18 单元 4：交叉验证/加速层注册表为静态＋缓存数据，采样关态仍可展示（VU-14/17）
    // 任务 18 单元 5：原语调用标签页同样消费 graph.primcalls（有界 10 行，与采样开关联动）
    list.innerHTML = primCallsHTML(state.graph && state.graph.primcalls) +
      xvalidateHTML(state.graph && state.graph.accel) +
      '<div class="empty">开启调试视图并运行后，fn 调用窗口内 formulas.* 逐函数调用在此追踪</div>';
    countEl.textContent = "0 函数";
    $("tag-fntrace").textContent = "off";
    renderAccelBadge();
    return;
  }
  hint.textContent = "fn 调用窗口内 formulas.* 采样（run.py sys.setprofile，CPython 专用；快照最近 5 次）";
  filters.style.display = "";
  chips.innerHTML = fnFamilyChipsHTML(state.fnFamily);
  var query = (state.fnQuery || "").trim().toLowerCase();
  var rows = funcs.filter(function (fn) {
    if (state.fnFamily !== "ALL" && fn.family !== state.fnFamily) return false;
    if (!query) return true;
    return (fn.key || "").toLowerCase().indexOf(query) !== -1;
  });
  list.innerHTML = rows.length
    ? rows.map(function (fn) {
        var recent = (fn.recent || []).map(function (snap) {
          var locals = Object.keys(snap.locals || {}).map(function (name) {
            return "<span>" + esc(name) + "</span>=<b>" + esc(snap.locals[name]) + "</b>";
          }).join("  ");
          return '<div class="ft-snap">args f_locals：' + (locals || "—") +
            " <i>" + fmtNs(snap.ns) +
            (snap.body ? " · 体 " + esc(snap.body) : "") +
            (snap.alloc != null ? " · alloc " + String(snap.alloc) + " 块" : "") +
            "</i> → " +
            esc(snap.ret === null || snap.ret === undefined ? "…" : String(snap.ret)) + "</div>";
        }).join("");
        // 任务 17 缺口 5（⑤/VU-13）：行头体归因（bodies＝调用本函数的统一体计数，调用栈回溯）
        var bodyIds = Object.keys(fn.bodies || {});
        var bodyTag = bodyIds.length
          ? '<span class="ft-bodies" title="调用本函数的统一体（缺口 5 调用栈归因）：' +
            esc(bodyIds.join("、")) + '">体 ' + bodyIds.length + "</span>"
          : '<span class="ft-bodies none" title="未归因（回溯帧内无统一体 fn 帧）">体 —</span>';
        return '<div class="ft-row" data-fn-key="' + esc(fn.key) + '">' +
          '<div class="ft-head"><span class="ft-family fam-' + esc(fn.family) + '">' +
          esc(fn.family) + "</span>" + bodyTag + "<span class=\"ft-name\">" + esc(fn.key) + "</span>" +
          "<b>×" + String(fn.count) + "</b><i>Σ " + fmtNs(fn.total_ns) +
          " · 最近 " + fmtNs(fn.last_ns) + "</i></div>" + recent + "</div>";
      }).join("")
    : '<div class="empty">窗口内无 formulas.* 调用（当前图未触达函数库，或尚未运行）</div>';
  // 任务 18 单元 4：形态 B 交叉验证（VU-14）＋形态 C 排名变化（VU-15）＋
  // 形态 D 迭代/降级（VU-16）＋四层/十项加速层（VU-17、F7/F8）
  // 任务 18 单元 5：原语调用标签页（VU-05、S5 L273-278）
  list.innerHTML = list.innerHTML +
    primCallsHTML(state.graph && state.graph.primcalls) +
    xvalidateHTML(state.graph && state.graph.accel) +
    rankChangeHTML() +
    familyDHTML(funcs) +
    accelHTML(state.graph && state.graph.accel);
  countEl.textContent = String(rows.length) + "/" + String(funcs.length) + " 函数 · 族别/函数名筛选";
  $("tag-fntrace").textContent = String(funcs.length) + " 函数";
  renderAccelBadge();
}

function applySelection() {
  $("columns").querySelectorAll(".card").forEach(function (el) {
    el.classList.toggle("selected", el.dataset.card === state.selectedCard);
  });
}

/* ---------- SnapshotViewer ---------- */

function renderSnapshots(t) {
  const snaps = t.snapshots || {};
  const entries = Object.values(snaps);
  $("tag-snap").textContent = (t.store_bytes ?? 0) + "B";
  if (!entries.length) {
    $("panel-snapshots").innerHTML = '<div class="empty">等待快照…</div>';
    return;
  }
  // 按体树顺序排列：父体一行，子体缩进一行（快照按 body_id 独立存取）
  const graph = state.graph;
  const rows = [];
  const seen = new Set();
  (graph ? graph.bodies : []).forEach(function (body) {
    if (!seen.has(body.id)) {
      rows.push({
        id: body.id,
        depth: 0,
        role: body.children && body.children.length ? "父体" : "统一体",
      });
      seen.add(body.id);
    }
    (body.children || []).forEach(function (child) {
      if (!seen.has(child.id)) {
        rows.push({ id: child.id, depth: 1, role: "子体" });
        seen.add(child.id);
      }
    });
  });
  Object.keys(snaps).forEach(function (id) {
    if (!seen.has(id)) {
      rows.push({ id: id, depth: 0, role: "统一体" });
      seen.add(id);
    }
  });
  const preview = state.snapPreview
    ? '<div class="snap-preview" data-snap="' + esc(state.snapPreview.id) + '">' +
      '<div class="snap-preview-head"><b>' + esc(state.snapPreview.id) + "</b>" +
      '<span>' + state.snapPreview.bytes + "B · " +
      esc(String(state.snapPreview.digest || "").slice(0, 16)) + "</span>" +
      '<button type="button" data-snap-close="1">收起</button></div>' +
      (state.snapPreview.busy
        ? '<div class="empty">读取中…</div>'
        : state.snapPreview.error
          ? '<div class="snap-err">' + esc(state.snapPreview.error) + "</div>"
          : '<pre class="snap-bytes">' + esc(state.snapPreview.body) + "</pre>") +
      "</div>"
    : "";
  // S22：最近一次落盘记录（telemetry.persist，R2「最近一次」口径）——目录/逐片路径与大小耗时/合计
  const persist = t.persist || {};
  const persistBlock = persist.dir
    ? '<div class="persist-block">' +
      '<div class="persist-head"><b>最近落盘</b><span class="persist-dir">' + esc(persist.dir) +
      "</span></div>" +
      (persist.records || []).map(function (record) {
        return '<div class="persist-row"><span class="persist-path">' + esc(record.path) +
          "</span><span class=\"persist-meta\">" + record.bytes + "B · " +
          String(Number(record.ms ?? 0).toFixed(2)) + "ms</span></div>";
      }).join("") +
      '<div class="persist-foot">合计 ' + persist.total_bytes + "B · " +
      String(Number(persist.total_ms ?? 0).toFixed(2)) + "ms · 迭代 #" +
      (persist.iteration ?? "-") + "</div></div>"
    : "";
  $("panel-snapshots").innerHTML =
    rows
      .map(function (row) {
        const item = snaps[row.id];
        const bytes = item ? item.bytes : 0;
        return (
          '<div class="snap-row snap-depth-' + row.depth +
          '" data-snap-id="' + esc(row.id) + '"' +
          ' style="padding-left:' + (2 + row.depth * 16) + 'px">' +
          '<div class="snap-id"><span class="snap-role">' + esc(row.role) + "</span>" +
          esc(row.id) + "</div>" +
          '<div class="snap-meta">' + bytes + "B · " +
          (item ? esc(String(item.digest || "").slice(0, 16)) +
            " · #" + (item.iteration ?? "-") : "等待字节") + "</div></div>"
        );
      })
      .join("") +
    '<div class="hint">store 合计 ' + (t.store_bytes ?? 0) + " 字节 · 点击行查看 state 字节</div>" +
    persistBlock +
    preview;
}

/* ---------- S23 失败隔离面板（telemetry.health：连续 3 次失败自动隔离） ---------- */

const HEALTH_TEXT = {
  healthy: "健康",
  failed: "失败",
  quarantined: "隔离",
};

function renderHealthPanel(t) {
  const health = (t && t.health) || {};
  const ids = Object.keys(health);
  // 非健康体排前，同组按 body_id 稳定排序
  const rows = ids
    .map(function (id) {
      return { id: id, entry: health[id] || {} };
    })
    .sort(function (a, b) {
      const badA = a.entry.status !== "healthy" ? 0 : 1;
      const badB = b.entry.status !== "healthy" ? 0 : 1;
      return badA - badB || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
    });
  const badCount = rows.filter(function (row) {
    return row.entry.status !== "healthy";
  }).length;
  $("tag-health").textContent = badCount;
  $("panel-health").innerHTML = rows.length
    ? rows.map(function (row) {
        const status = row.entry.status || "healthy";
        const cls = "hl-status hl-" + esc(status);
        return (
          '<div class="hl-row' + (status !== "healthy" ? " hl-bad" : "") + '">' +
          '<span class="hl-id">' + esc(row.id) + "</span>" +
          '<span class="' + cls + '">' + esc(HEALTH_TEXT[status] || status) + "</span>" +
          '<span class="hl-fail">失败 ' + (row.entry.failures ?? 0) +
          " · " + String(Number(row.entry.last_ms ?? 0).toFixed(1)) + "ms</span>" +
          (row.entry.last_error
            ? '<div class="hl-err">' + esc(row.entry.last_error) + "</div>"
            : "") +
          "</div>"
        );
      }).join("") +
      '<div class="hint">连续 3 次失败自动隔离 · 在「注入故障」抽屉清除后重新挂载</div>'
    : '<div class="empty">全部统一体健康</div>';
  // 卡片同步隔离态：非健康统一体红框脉冲（与 graph.cards[].health 初值一致，遥测驱动刷新）
  document.querySelectorAll("#columns .card").forEach(function (el) {
    const entry = health[el.dataset.card];
    el.classList.toggle(
      "card-failed",
      Boolean(entry && entry.status && entry.status !== "healthy")
    );
  });
}

/* ---------- M3 Refactor 面板 ---------- */

function asList(value) {
  return Array.isArray(value) ? value : [];
}

function idList(value) {
  const list = asList(value);
  return list.length ? list.map(String).join(", ") : "—";
}

/**
 * 单条重构记录：action / version / bodies 增删 / state 迁移体数 /
 * 订阅变更条数 / 定时取消与注册数 / PortMap 六字段摘要 / semantic_diff 列表。
 */
function refactorHTML(record) {
  try {
    if (!record || typeof record !== "object") return "";
    const action = String(record.action || "");
    const actText = action === "expand" ? "展开" : action === "fold" ? "折叠" : (action || "—");
    const actClass = action === "expand" ? " expand" : action === "fold" ? " fold" : "";
    const bodies = record.bodies && typeof record.bodies === "object" ? record.bodies : {};
    const added = asList(bodies.added);
    const removed = asList(bodies.removed);
    const stateMigration = record.state_migration && typeof record.state_migration === "object"
      ? record.state_migration : {};
    const migrated = asList(stateMigration.migrated);
    const bytes = stateMigration.bytes && typeof stateMigration.bytes === "object"
      ? stateMigration.bytes : {};
    const byteTotal = Object.keys(bytes).reduce(function (sum, key) {
      const n = Number(bytes[key]);
      return sum + (isFinite(n) ? n : 0);
    }, 0);
    const subMigration = record.subscription_migration && typeof record.subscription_migration === "object"
      ? record.subscription_migration : {};
    const streams = subMigration.stream && typeof subMigration.stream === "object"
      ? Object.keys(subMigration.stream) : [];
    const timerMigration = record.timer_migration && typeof record.timer_migration === "object"
      ? record.timer_migration : {};
    const cancelled = asList(timerMigration.cancelled);
    const registered = asList(timerMigration.registered);
    // PortMap（E-PORT-11 六字段）：from/to/filter_merge/version_migration/snapshot_boundary/replay_compatibility
    const portMap = record.port_map && typeof record.port_map === "object" ? record.port_map : null;
    const diffs = asList(record.semantic_diff);

    return (
      '<div class="rf-item">' +
      '<div class="rf-head"><span class="rf-act' + actClass + '">' + esc(actText) +
      '</span><span class="rf-ver">' + esc(record.version || "—") +
      '</span><span class="rf-ts">' + numText(record.ts, 3) + "</span></div>" +
      '<div class="rf-kv"><em>bodies</em> +' + added.length + " / -" + removed.length +
      "</div>" +
      '<div class="rf-kv"><em>state 迁移</em> ' + migrated.length + " 体" +
      (byteTotal ? " · " + byteTotal + "B" : "") + "</div>" +
      '<div class="rf-kv"><em>订阅变更</em> ' + streams.length + " 条" +
      (streams.length ? " · " + esc(streams.slice(0, 4).join(", ")) : "") + "</div>" +
      '<div class="rf-kv"><em>定时</em> 取消 ' + cancelled.length +
      " · 注册 " + registered.length + "</div>" +
      (portMap
        ? '<div class="rf-kv"><em>PortMap</em> 源端口 ' + Object.keys(portMap.from || {}).length +
          " · 目标端口 " + Object.keys(portMap.to || {}).length +
          " · 版本迁移 " + Object.keys(portMap.version_migration || {}).length +
          " · 快照边界 " + (portMap.snapshot_boundary ? "有" : "—") + "</div>"
        : "") +
      (added.length || removed.length
        ? '<div class="rf-kv"><em>体增删</em> ' + esc(idList(added)) +
          (removed.length ? " ／ " + esc(idList(removed)) : "") + "</div>"
        : "") +
      (diffs.length
        ? '<ul class="rf-diff">' + diffs.map(function (line) {
          return "<li>" + esc(line) + "</li>";
        }).join("") + "</ul>"
        : "") +
      "</div>"
    );
  } catch (err) {
    return "";
  }
}

function renderRefactors(t) {
  const list = asList(t.refactors);
  $("tag-refactor").textContent = list.length ? list.length + "条" : "0";
  if (!list.length) {
    $("panel-refactor").innerHTML = '<div class="empty">暂无重构记录</div>';
    return;
  }
  // 最新记录在前，最多展示 5 条
  $("panel-refactor").innerHTML = list.slice(-5).reverse().map(refactorHTML).join("");
}

// 把 /api/graph/expand 返回的 record 追加到底部日志（最多保留 3 条）
function pushRefactorLog(record) {
  try {
    if (!record) return;
    const bodies = record.bodies && typeof record.bodies === "object" ? record.bodies : {};
    const added = asList(bodies.added).length;
    const removed = asList(bodies.removed).length;
    const migrated = asList(record.state_migration && record.state_migration.migrated).length;
    const text = "重构 " + (record.action === "expand" ? "展开" : record.action === "fold" ? "折叠" : record.action || "—") +
      " " + (record.version || "—") + " · 体 +" + added + "/-" + removed +
      " · state 迁移 " + migrated;
    state.refactorLog.push(text);
    state.refactorLog = state.refactorLog.slice(-3);
    $("log-extra").textContent = state.refactorLog.join(" ｜ ");
  } catch (err) {
    /* 日志展示失败不影响轮询 */
  }
}

/* ---------- M4 Linter 调试可视化 ---------- */

// 规则文案兜底：/api/linter 不可用或缺少 rules 时，仍按原 L1–L10 列出
const RULE_FALLBACK = [
  { id: "L1", title: "纯组织容器无本层 state", level: "error" },
  { id: "L2", title: "纯组织容器无产出事件", level: "error" },
  { id: "L3", title: "定时注册唯一", level: "error" },
  { id: "L4", title: "折叠/展开合法性", level: "warning" },
  { id: "L5", title: "schema 类型匹配", level: "error" },
  { id: "L6", title: "提升阈值提示", level: "warning" },
  { id: "L7", title: "订阅无悬空流", level: "error" },
  { id: "L8", title: "图版本切换边界", level: "warning" },
  { id: "L9", title: "池容量上限", level: "error" },
  { id: "L10", title: "载荷语义一致", level: "warning" },
];

function lintCounts(data) {
  const issues = asList(data && data.issues);
  const summary = data && data.summary && typeof data.summary === "object"
    ? data.summary : {};
  const rules = asList(data && data.rules);
  const errors = Number.isFinite(Number(summary.errors))
    ? Number(summary.errors)
    : issues.filter(function (item) { return String(item.level) === "error"; }).length;
  const warnings = Number.isFinite(Number(summary.warnings))
    ? Number(summary.warnings)
    : issues.filter(function (item) { return String(item.level) === "warning"; }).length;
  const ruleCount = Number.isFinite(Number(summary.rules))
    ? Number(summary.rules)
    : (rules.length || RULE_FALLBACK.length);
  return { errors: errors, warnings: warnings, rules: ruleCount };
}

// 侧栏 tag：实时 0E / 3W；拉取失败时用 /api/graph 的 linter 摘要兜底
function applyLinterTag(errors, warnings) {
  const tag = $("tag-linter");
  if (!tag) return;
  if (!Number.isFinite(errors) && !Number.isFinite(warnings)) {
    tag.textContent = "不可用";
    tag.className = "tag tag-error";
    return;
  }
  const e = Number.isFinite(errors) ? errors : 0;
  const w = Number.isFinite(warnings) ? warnings : 0;
  tag.textContent = e + "E / " + w + "W";
  tag.className = "tag" + (e > 0 ? " tag-error" : w > 0 ? " tag-warn" : "");
}

function linterRuleHTML(rule, issues, open) {
  const id = String(rule.id == null ? "" : rule.id);
  const level = String(rule.level || "error");
  const own = issues.filter(function (item) {
    return String(item.rule) === id;
  });
  const hits = asList(rule.hits);
  const count = hits.length || own.length;
  // 徽标配色跟随实际命中级别，命中为空时回退规则自身级别
  const hasError = own.some(function (item) { return String(item.level) === "error"; });
  const hasWarn = own.some(function (item) { return String(item.level) === "warning"; });
  const severity = hasError ? "error" : hasWarn ? "warning" : level;
  const hitClass = count > 0 ? (severity === "warning" ? "hit-warn" : "hit-error") : "hit-zero";
  const rows = own.map(function (item, index) {
    // body / stream 同值时只显示一次，避免重复
    const parts = String(item.body || "") === String(item.stream || "")
      ? [item.body]
      : [item.body, item.stream];
    const target = parts
      .filter(function (part) { return Boolean(part); })
      .map(String)
      .join(" · ");
    return '<div class="lint-issue">' +
      '<div class="lint-issue-top"><span class="lint-issue-no">#' + (index + 1) + "</span>" +
      '<span class="lint-issue-target">' + esc(target || "—") + "</span></div>" +
      '<div class="lint-msg">' + esc(item.message || "—") + "</div>" +
      '<div class="lint-fix"><em>修复</em> ' + esc(item.fix || "—") + "</div>" +
      "</div>";
  }).join("");
  const rawHits = !own.length && hits.length
    ? '<div class="lint-hitrow">命中 ' + hits.map(esc).join(" / ") + "</div>"
    : "";
  const detail = (own.length || rawHits)
    ? (rule.description ? '<div class="lint-desc">' + esc(rule.description) + "</div>" : "") +
      rawHits + rows
    : '<div class="empty">无命中</div>';
  return (
    '<div class="lint-rule' + (open ? " open" : "") + '" data-rule="' + esc(id) + '">' +
    '<div class="lint-rule-line">' +
    '<span class="lint-rule-id">' + esc(id) + "</span>" +
    '<span class="lint-rule-title">' + esc(rule.title || "未命名规则") + "</span>" +
    '<span class="lint-hit ' + hitClass + '">' + count + "</span>" +
    "</div>" +
    '<div class="lint-rule-detail">' + detail + "</div>" +
    "</div>"
  );
}

function linterRulesHTML(rules, issues) {
  const list = rules.length ? rules : RULE_FALLBACK;
  return list.map(function (rule) {
    return linterRuleHTML(rule, issues, state.linterOpen.has(String(rule.id)));
  }).join("");
}

function linterPromotionsHTML(list) {
  if (!list.length) return '<div class="empty">暂无提升建议</div>';
  return list.map(function (item) {
    const reasons = asList(item.reasons);
    const metrics = "子体 " + numText(item.children) +
      " · 订阅 " + numText(item.subscriptions) +
      " · fn " + numText(item.fn_lines) + " 行";
    return '<div class="lint-promo">' +
      '<div class="lint-promo-top"><span class="lint-target">' + esc(item.body) + "</span>" +
      '<span class="lint-metrics">' + esc(metrics) + "</span></div>" +
      (reasons.length
        ? reasons.map(function (reason) {
          return '<div class="lint-reason">' + esc(reason) + "</div>";
        }).join("")
        : '<div class="lint-reason">命中提升阈值</div>') +
      "</div>";
  }).join("");
}

function linterEliminationsHTML(list) {
  if (!list.length) return '<div class="empty">暂无消除记录</div>';
  // VU-19/V5-7（任务 17 缺口 14）：原始边界开关——消除记录区切换原始/消除视图（画布 ghost 重现见 drawLinks）
  const rawToggle =
    '<button type="button" class="lint-raw-toggle' + (state.rawBoundary ? " on" : "") +
    '" title="切换原始/消除视图（V5-7 原始边界开关）：原始视图在画布重现被消除容器的原始虚线框与原始进出边">' +
    (state.rawBoundary ? "原始视图" : "消除视图") + "</button>";
  return rawToggle + list.map(function (item) {
    const rewired = asList(item.rewired);
    const bad = item.equivalent === false;
    const title = rewired.map(function (row) {
      return String(row.body || "") + " " + String(row.from || "") +
        "→" + String(row.to || "");
    }).join("; ");
    return '<div class="lint-elim">' +
      '<div class="lint-elim-top">' +
      '<span class="lint-removed">' + esc(item.removed) + "</span>" +
      '<span class="lint-flow">' + esc(numText(item.in_stream)) +
      " → " + esc(numText(item.out_stream)) + "</span>" +
      '<span class="lint-eq' + (bad ? " bad" : "") + '">' +
      (bad ? "非等价" : "等价") + "</span></div>" +
      '<div class="lint-elim-meta" title="' + esc(title) + '">重连 ' + rewired.length + " 条" +
      (item.reason ? " · " + esc(item.reason) : "") + "</div></div>";
  }).join("");
}

// 模式库：只显示数量 + 折叠后的名称列表，避免占空间
function linterFoldHTML(key, title, list, labelOf) {
  const open = state.linterFolds.has(key);
  return '<details class="lint-fold" data-fold="' + esc(key) + '"' + (open ? " open" : "") + ">" +
    "<summary><span>" + esc(title) + "</span>" +
    '<span class="lint-fold-num">' + list.length + "</span></summary>" +
    '<div class="lint-fold-body">' +
    (list.length
      ? list.map(function (item) {
        return '<span class="lint-pat">' + labelOf(item) + "</span>";
      }).join("")
      : '<div class="empty">无数据</div>') +
    "</div></details>";
}

function linterPatternsHTML(patterns) {
  const cats = asList(patterns.categories);
  const domains = asList(patterns.domains);
  return linterFoldHTML("categories", "容器模式 A–I", cats, function (item) {
    return "<b>" + esc(item.category) + "</b> " + esc(item.name);
  }) + linterFoldHTML("domains", "功能域", domains, function (item) {
    return "<b>" + esc(item.domain) + "</b> " + esc(item.name);
  });
}

// 阈值：子体 > 5 / fn > 200 / 订阅 > 8，全部读 thresholds
function linterThresholdsHTML(thresholds) {
  const t = thresholds && typeof thresholds === "object" ? thresholds : {};
  return '<div class="lint-thr">' +
    "<span>子体 &gt; " + esc(numText(t.children)) + "</span>" +
    "<span>fn 行 &gt; " + esc(numText(t.fn_lines)) + "</span>" +
    "<span>订阅 &gt; " + esc(numText(t.subscriptions)) + "</span></div>";
}

function lintSectionHTML(id, title, count, body) {
  return '<div class="lint-sec" id="' + esc(id) + '">' +
    '<div class="lint-sec-head">' + esc(title) +
    (count === null ? "" : '<span class="lint-sec-num">' + count + "</span>") +
    "</div>" + body + "</div>";
}

function renderLinter(data) {
  const panel = $("panel-linter");
  if (!panel) return;
  if (!data) {
    // 失败降级：显示不可用提示 + 规则文案兜底，不影响其它面板
    const fallback = state.graph && state.graph.linter;
    const errors = fallback ? Number(fallback.errors) : NaN;
    const warnings = fallback ? Number(fallback.warnings) : NaN;
    applyLinterTag(errors, warnings);
    panel.innerHTML =
      '<div class="lint-unavailable">linter 不可用</div>' +
      '<div id="lint-rules">' + linterRulesHTML([], []) + "</div>";
    return;
  }
  const counts = lintCounts(data);
  const issues = asList(data.issues);
  const rules = asList(data.rules);
  const promotions = asList(data.promotions);
  const eliminations = asList(data.eliminations);
  const patterns = data.patterns && typeof data.patterns === "object" ? data.patterns : {};
  applyLinterTag(counts.errors, counts.warnings);
  panel.innerHTML =
    '<div class="lint-sum" id="lint-summary">' +
    '<span class="lint-sum-id">规则 ' + counts.rules + "（L1–L10 · E-PORT-01..17 · 设计规范负面）</span>" +
    '<span class="lint-pill err">' + counts.errors + " errors</span>" +
    '<span class="lint-pill warn">' + counts.warnings + " warnings</span></div>" +
    '<div id="lint-rules">' + linterRulesHTML(rules, issues) + "</div>" +
    lintSectionHTML("lint-promotions", "提升建议", promotions.length,
      linterPromotionsHTML(promotions)) +
    lintSectionHTML("lint-eliminations", "消除记录", eliminations.length,
      linterEliminationsHTML(eliminations)) +
    lintSectionHTML("lint-patterns", "模式库", null, linterPatternsHTML(patterns)) +
    lintSectionHTML("lint-thresholds", "阈值", null,
      linterThresholdsHTML(data.thresholds));
}

async function pollLinter() {
  if (state.linterBusy) return;
  state.linterBusy = true;
  try {
    const data = await getJSON("/api/linter");
    state.linter = data;
    state.linterEliminated = new Set(
      (Array.isArray(data.eliminations) ? data.eliminations : [])
        .map(function (row) { return String(row.removed || ""); })
        .filter(Boolean)
    );
    state.linterError = "";
    safeRender(renderLinter, data);
    // 任务 18（P2-19 自定工程指标，D-47）：数据同步触发源并入 rAF 合帧重绘
    if (state.graph) requestCanvasRender();
  } catch (err) {
    state.linterError = err.message;
    safeRender(renderLinter, null);
  } finally {
    state.linterBusy = false;
  }
}

/* ---------- 底部日志 ---------- */

function renderLog(t) {
  const latest = t.events.length ? t.events[t.events.length - 1] : null;
  $("log-latest").textContent = latest
    ? "#" + latest.seq + " " + latest.cat + "." + latest.kind + " " +
      latest.subject + " → " + (STATUS_TEXT[latest.status] || latest.status)
    : "—";
  $("log-error").textContent = state.error ? "错误：" + state.error : "";
}

/* ---------- 轮询 ---------- */

// 单个面板渲染失败只记录错误，不中断整轮轮询
function safeRender(fn, arg) {
  try {
    fn(arg);
  } catch (err) {
    state.error = err.message;
  }
}

let graphInFlight = false;

async function pollGraph() {
  // 单飞：上一次请求未返回前不再发新请求，避免慢响应时请求堆积拖垮服务
  if (graphInFlight) return;
  graphInFlight = true;
  try {
    state.graph = await getJSON("/api/graph");
    if (!state.selectedBody && state.graph.bodies.length) {
      state.selectedBody = state.graph.bodies[0].id;
    }
    // 任务 19：场动态层先算（renderColumns 的卡级 --fd-* 变量要用），模式控件随之同步
    computeFieldLayer();
    buildFieldModeSwitch();
    renderGrain(state.graph.expand);
    // 任务 18（P2-19 自定工程指标，D-47）：数据同步触发源并入 rAF 合帧批量
    // 重绘（每帧一次）；任务 19 画布背景光晕移入合帧排空回调——仍在渲染后
    // （renderColumns 之后同一回调内），跟随最强热点卡 DOM 位置的序不变
    requestCanvasRender();
    renderInspector();
    renderPortInspector();
    renderFormulaRegistry();
    renderSixSlotViewer();
    // 任务 18 单元 1（③ U2/U3/U4）：展开中的槽随轮询刷新最近 10 次变更记录
    if (state.slotOpen && state.selectedBody) fetchSlotlog(state.selectedBody);
    renderFunctionTracer(); // 任务 17 缺口 3：FunctionTracer（全局函数级，随轮询刷新；体选择不影响）
    if (!$("legend").classList.contains("hidden")) renderLegend();
    // linter 面板尚未拿到数据时，先用图接口的摘要更新侧栏 tag
    if (!state.linter && !state.linterError && state.graph.linter) {
      applyLinterTag(Number(state.graph.linter.errors), Number(state.graph.linter.warnings));
    }
  } catch (err) {
    state.error = err.message;
  } finally {
    graphInFlight = false;
  }
}

/* ---------- S24 风控审计链：徽章 / 审计抽屉 / 拦截动效 ---------- */

const AUDIT_NODE_LABELS = { 1: "①订单", 2: "②规则", 3: "③拦截", 4: "④告警" };

function fmtAuditTs(ts) {
  const n = Number(ts);
  if (!isFinite(n) || n <= 0) return "—";
  const d = new Date(n * 1000);
  const pad = function (v, w) { return String(v).padStart(w || 2, "0"); };
  return pad(d.getHours()) + ":" + pad(d.getMinutes()) + ":" + pad(d.getSeconds()) +
    "." + pad(d.getMilliseconds(), 3);
}

function auditRowHTML(rec) {
  const node = Number(rec.node) || 0;
  return (
    '<div class="audit-row" data-audit-event="' + esc(rec.event_id) +
    '" data-audit-body="' + esc(rec.body_id) + '">' +
    '<span class="audit-node n' + node + '">' +
    esc(AUDIT_NODE_LABELS[node] || ("#" + node)) + "</span>" +
    '<span class="audit-ts">' + esc(fmtAuditTs(rec.ts)) + "</span>" +
    '<span class="audit-kind">' + esc(rec.kind) + "</span>" +
    '<span class="audit-entity">' + esc(rec.entity_id) + "</span>" +
    '<span class="audit-rule">' + esc(rec.rule) + "</span>" +
    '<span class="audit-body">' + esc(rec.body_id) + "</span>" +
    "</div>"
  );
}

/**
 * S24 审计渲染：绩效列头拦截徽章 + 审计抽屉明细（订单/规则/时间三维筛选）
 * + 新拦截动效（风控卡闪红、红粒子沿旁路飞向绩效列头，复用唯一 RAF）。
 * 仅消费 telemetry.audit；缺键（xproc/旧后端）时全降级为 0/空。
 */
function renderAudit(t) {
  const audit = t.audit || {};
  const records = Array.isArray(audit.records) ? audit.records : [];
  const blocked = Number(audit.blocked ?? 0);
  const alerts = Number(audit.alerts ?? 0);
  const badge = $("col-audit-badge");
  if (badge) {
    badge.textContent = String(blocked);
    badge.classList.toggle("hidden", blocked <= 0);
    badge.title = "风控拦截 " + blocked + " 笔 · 告警 " + alerts + " 条（点击展开审计日志）";
  }
  // 新拦截检测：以审计记录 event_id 为基线，图切换/首帧重建基线不触发动效
  if (!state.auditSeen) state.auditSeen = new Set();
  const known = state.auditSeen;
  let freshBlocks = 0;
  records.forEach(function (rec) {
    const id = String(rec.event_id || "");
    if (!id || known.has(id)) return;
    known.add(id);
    if (Number(rec.node) === 3) freshBlocks += 1;
  });
  if (known.size > 800) {
    known.clear();
    records.forEach(function (rec) {
      const id = String(rec.event_id || "");
      if (id) known.add(id);
    });
  }
  if (freshBlocks > 0) triggerAuditMotion();
  const summary = $("audit-summary");
  if (summary) {
    summary.textContent = "拦截 " + blocked + " 笔 · 告警 " + alerts +
      " 条 · 记录 " + records.length + "/200";
  }
  const panel = $("audit-panel");
  if (!panel || panel.classList.contains("hidden")) return;
  const field = function (id) {
    const el = $(id);
    return el ? String(el.value || "").trim() : "";
  };
  const fEntity = field("audit-f-entity");
  const fRule = field("audit-f-rule");
  const fTime = field("audit-f-time");
  const rows = records
    .filter(function (rec) {
      if (fEntity && String(rec.entity_id || "").indexOf(fEntity) < 0) return false;
      if (fRule && String(rec.rule || "").indexOf(fRule) < 0) return false;
      if (fTime && fmtAuditTs(rec.ts).indexOf(fTime) < 0) return false;
      return true;
    })
    .slice()
    .reverse();
  $("audit-records").innerHTML = rows.length
    ? rows.map(auditRowHTML).join("")
    : '<div class="empty">无匹配审计记录</div>';
}

/**
 * S24 拦截动效：风控闸门卡闪红（card-audit-flash，CSS 有限次脉冲），
 * 红粒子沿旁路从风控卡飞向绩效列头徽章（audit-flight 覆盖层由 drawParticles 推进）。
 */
function triggerAuditMotion() {
  const cols = $("columns");
  const gate = cols ? cols.querySelector('.card[data-card="risk.gate"]') : null;
  if (gate) {
    gate.classList.remove("card-audit-flash");
    void gate.offsetWidth;
    gate.classList.add("card-audit-flash");
    setTimeout(function () { gate.classList.remove("card-audit-flash"); }, 1700);
  }
  const svg = $("links");
  const badge = $("col-audit-badge");
  if (!cols || !svg || !badge || !gate || badge.classList.contains("hidden") ||
    state.auditFlight) return;
  const origin = cols.getBoundingClientRect();
  const a = gate.getBoundingClientRect();
  const b = badge.getBoundingClientRect();
  const x1 = a.left + a.width / 2 - origin.left;
  const y1 = a.top + a.height / 2 - origin.top;
  const x2 = b.left + b.width / 2 - origin.left;
  const y2 = b.top + b.height / 2 - origin.top;
  const arc = Math.max(36, Math.abs(x2 - x1) * 0.25);
  const NS = "http://www.w3.org/2000/svg";
  const group = document.createElementNS(NS, "g");
  group.setAttribute("class", "audit-flight");
  const p = document.createElementNS(NS, "path");
  p.setAttribute("d", "M" + x1 + "," + y1 +
    " C" + (x1 + arc) + "," + (y1 - 46) + " " + (x2 + arc) + "," + (y2 - 46) +
    " " + x2 + "," + y2);
  p.setAttribute("fill", "none");
  group.appendChild(p);
  svg.appendChild(group);
  const length = p.getTotalLength();
  const items = [];
  for (let k = 0; k < 3; k += 1) {
    const dot = document.createElementNS(NS, "circle");
    dot.setAttribute("r", k === 0 ? "3" : "2.2");
    dot.setAttribute("class", "audit-particle");
    dot.setAttribute("opacity", "0");
    group.appendChild(dot);
    items.push({ el: dot, path: p, length: length, t: -k * 0.16, speed: 0.00085 });
  }
  state.auditFlight = { group: group, items: items };
}

// S24：审计抽屉三维筛选（客户端即时过滤缓存遥测，不发请求）
["audit-f-entity", "audit-f-rule", "audit-f-time"].forEach(function (id) {
  const input = $(id);
  if (input) input.addEventListener("input", function () {
    safeRender(renderAudit, state.telemetry || { events: [] });
  });
});

// S24：审计行点击 → 定位产出统一体卡片 + 展开 EventTracer 对应事件（双向定位）
const auditRecordsEl = $("audit-records");
if (auditRecordsEl) auditRecordsEl.addEventListener("click", function (event) {
  const row = event.target.closest("[data-audit-event]");
  if (!row) return;
  const bodyId = row.dataset.auditBody;
  if (bodyId) {
    state.selectedBody = bodyId;
    state.focusBody = bodyId;
    renderInspector();
    renderSixSlotViewer();
    applyVisualFocus();
    scrollToCard(bodyId);
  }
  const evid = row.dataset.auditEvent;
  const evEl = $("panel-events").querySelector('.ev[data-evid="' +
    String(evid).replace(/"/g, '\\"') + '"]');
  if (evEl) {
    state.expanded.add(evid);
    evEl.classList.add("open");
    evEl.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }
});

// S24：注入超限单（POST /api/inject_order）：真实引擎路径产出审计链；徽章见绩效列头
const injectRiskBtn = $("btn-inject-risk");
if (injectRiskBtn) injectRiskBtn.addEventListener("click", async function () {
  injectRiskBtn.disabled = true;
  try {
    await postJSON("/api/inject_order", { symbol: "600000.SH" });
    pollTelemetry();
  } catch (err) {
    state.error = err.message;
    renderLog(state.telemetry || { events: [] });
  } finally {
    injectRiskBtn.disabled = false;
  }
});

let telemetryInFlight = false;

async function pollTelemetry() {
  if (telemetryInFlight) return;
  telemetryInFlight = true;
  try {
    const t = await getJSON("/api/telemetry");
    // 回放模式：轮询只更新实时缓存，不覆盖正在拖动的冻结时间线
    if (window.OPS && OPS.mode === "replay" && OPS.replayFrozen) {
      OPS.liveTelemetry = t;
      state.error = "";
      return;
    }
    applyTelemetry(t);
  } catch (err) {
    state.error = err.message;
    renderLog(state.telemetry || { events: [] });
  } finally {
    telemetryInFlight = false;
  }
}

/**
 * 唯一渲染入口：实时遥测与回放导出遥测都走这一条路径，
 * 不因模式不同复制任何 DOM/绘制代码。
 */
function applyTelemetry(t) {
  state.telemetry = t;
  state.paused = Boolean(t.paused);
  // M6：动画面板只消费遥测快照（先摄入增量，再渲染文本与侧栏）
  if (window.OPS) OPS.ingest(t);
  renderTopbar(t);
  renderEvents(t);
  renderFrames(t);
  renderTimers(t);
  updateRings(t);
  renderSubscriptions(t);
  renderSnapshots(t);
  renderHealthPanel(t); // S23：失败隔离面板与卡片隔离态（telemetry.health）
  renderAudit(t); // S24：拦截徽章/审计抽屉/拦截动效（telemetry.audit，缺键降级）
  renderLog(t);
  state.error = "";
  safeRender(renderRefactors, t);
  renderInspector();
  // M5：聚焦态与图例深度随遥测同步（暂停/单步也保持一致）
  safeRender(applyVisualFocus);
  if (!$("legend").classList.contains("hidden")) safeRender(renderLegend);
  // M4：并入遥测节奏，每 3 次（约 1.8s）拉一次 /api/linter
  state.linterTick += 1;
  if (state.linterTick % 3 === 0) pollLinter();
}
window.applyTelemetry = applyTelemetry;

/* ---------- M5 tooltip / 快照预览 / 浮层 ---------- */

function tooltipHTML(card) {
  const rows = cardStatsRows(card, 6);
  const parts = [];
  parts.push('<div class="tt-head"><b>' + esc(card.name) + "</b><span>" +
    esc(card.role) + "</span></div>");
  parts.push('<div class="tt-id">' + esc(card.id) + "</div>");
  parts.push('<div class="tt-flow">订阅 ' + esc(card.subs.join(" · ") || "—") + "</div>");
  parts.push('<div class="tt-flow">产出 ' + esc(card.prods.join(" · ") || "—") + "</div>");
  if (card.container) {
    parts.push('<div class="tt-flow">容器 ' +
      (card.container.pure_organizer ? "纯组织（无本层 state）"
        : "有功能 · " + esc(card.container.local_state_schema || "无本层 state")) + "</div>");
  }
  if (rows.length) {
    parts.push('<div class="tt-stats">' + rows.map(function (row) {
      return "<span>" + esc(row[0]) + " <b>" + esc(row[1]) + "</b></span>";
    }).join("") + "</div>");
  }
  // 任务 19：场动态数值行（全部真实统计派生：场值/热点/引力/通过率/压力/惯性/折叠态）
  const finfo = state.field.cards[card.id];
  if (finfo) {
    parts.push('<div class="tt-field">场值 ' + finfo.field.toFixed(2) +
      " · 热点 " + finfo.hot.toFixed(2) +
      " · 引力 " + finfo.gravity.toFixed(2) +
      " · 通过率 " + (finfo.pass === null ? "—" : finfo.pass.toFixed(2)) +
      " · 压力 " + finfo.press.toFixed(2) +
      " · 惯性 " + finfo.inertia.toFixed(2) +
      (finfo.fold ? " · 折叠" : "") + "</div>");
  }
  parts.push('<div class="tt-foot">' +
    (card.active ? "state " + card.state_bytes + "B · 调用 " + card.calls.length : "未激活") +
    (card.timer ? " · 定时 " + esc(card.timer.kind) : "") +
    " · 注意力 " + attentionCount(card) + "</div>");
  return parts.join("");
}

function placeTooltip(event) {
  const tip = $("tooltip");
  if (tip.classList.contains("hidden")) return;
  const pad = 14;
  const rect = tip.getBoundingClientRect();
  let left = event.clientX + pad;
  let top = event.clientY + pad;
  if (left + rect.width > window.innerWidth - 8) left = event.clientX - rect.width - pad;
  if (top + rect.height > window.innerHeight - 8) top = event.clientY - rect.height - pad;
  tip.style.left = Math.max(8, left) + "px";
  tip.style.top = Math.max(8, top) + "px";
}

function showTooltip(event, card) {
  const tip = $("tooltip");
  if (!tip) return;
  tip.innerHTML = tooltipHTML(card);
  tip.classList.remove("hidden");
  state.tooltipCard = card.id;
  placeTooltip(event);
}

function hideTooltip() {
  const tip = $("tooltip");
  if (!tip) return;
  tip.classList.add("hidden");
  state.tooltipCard = null;
}

async function loadSnapshot(id) {
  state.snapPreview = { id: id, bytes: 0, digest: "", busy: true, error: "", body: "" };
  safeRender(renderSnapshots, state.telemetry || { snapshots: {}, store_bytes: 0 });
  try {
    const data = await getJSON("/api/snapshot?id=" + encodeURIComponent(id));
    let text = data.text;
    if (typeof text === "string" && text.length) {
      try {
        text = JSON.stringify(JSON.parse(text), null, 2);
      } catch (err) {
        // 非 JSON 文本原样展示
      }
    } else if (typeof text === "string") {
      text = data.bytes ? "（空 UTF-8 文本）" : "（空 state：0 字节）";
    } else {
      text = "（非 UTF-8 文本，十六进制前 2KB）\n" +
        String(data.hex || "").replace(/(.{32})/g, "$1\n");
    }
    state.snapPreview = {
      id: id,
      bytes: data.bytes,
      digest: data.digest,
      busy: false,
      error: "",
      body: text,
    };
  } catch (err) {
    state.snapPreview = {
      id: id,
      bytes: 0,
      digest: "",
      busy: false,
      error: err.message,
      body: "",
    };
  }
  safeRender(renderSnapshots, state.telemetry || { snapshots: {}, store_bytes: 0 });
}

function toggleOverlay(id, force) {
  const panel = $(id);
  if (!panel) return;
  const show = force === undefined ? panel.classList.contains("hidden") : Boolean(force);
  panel.classList.toggle("hidden", !show);
  if (id === "legend" && show) renderLegend();
  const btn = id === "legend" ? $("btn-legend") : $("btn-help");
  if (btn) btn.classList.toggle("on", show);
}

function scrollToCard(cardId) {
  const el = $("columns").querySelector('.card[data-card="' +
    String(cardId).replace(/"/g, '\\"') + '"]');
  if (el) {
    el.scrollIntoView({ block: "center", inline: "center", behavior: "smooth" });
    return;
  }
  // 任务 18（P2-19 自定工程指标，D-47）：目标卡被视口裁剪剔除（未挂载）——
  // 按列内估算纵位（state.cardPos——上次渲染的裁剪估算）直接滚到目标区，
  // rAF 合帧重挂后缓冲圈覆盖目标；重挂后如仍偏移，后续 scrollToCard
  // 走已挂载路径自然接管（审计/定时器/事件链路跳转不再对剔除卡静默失跳）
  const pos = state.cardPos && state.cardPos[cardId];
  if (pos) {
    const wrap = $("canvas-wrap");
    wrap.scrollTop = Math.max(0, Math.round(pos.top - wrap.clientHeight / 2));
    requestCanvasRender();
  }
}

/* ---------- 交互 ---------- */

$("columns").addEventListener("click", function (event) {
  // S24：绩效列头拦截徽章 → 展开/收起风控审计抽屉（明细/筛选见 audit-panel）
  if (event.target.closest(".col-audit-badge")) {
    $("audit-panel").classList.toggle("hidden");
    safeRender(renderAudit, state.telemetry || { events: [] });
    return;
  }
  const cardEl = event.target.closest(".card");
  if (!cardEl) return;
  const id = cardEl.dataset.card;
  state.selectedCard = id;
  state.focusBody = id;
  const card = state.graph
    ? state.graph.cards.find(function (item) { return item.id === id; })
    : null;
  if (card && card.children && card.children.length) {
    // 点击复合卡片切换卡内子体展示（不新增卡片）
    if (state.expandedCards.has(id)) state.expandedCards.delete(id);
    else state.expandedCards.add(id);
    // 任务 18（P2-19 自定工程指标，D-47）：交互触发源并入 rAF 合帧重绘——
    // 展开态变化经 CULL 缓冲内的重挂载即时呈现（每帧一次，16ms 内）
    requestCanvasRender();
  }
  if (state.graph && state.graph.bodies.some(function (b) { return b.id === id; })) {
    state.selectedBody = id;
    // 任务 17 缺口 2：PortInspector 与画布选卡联动（仅同步存在于 ports 视图的统一体）
    if (state.graph.ports && state.graph.ports.bodies &&
        Object.prototype.hasOwnProperty.call(state.graph.ports.bodies, id)) {
      state.portBody = id;
      renderPortInspector();
    }
  }
  renderInspector();
  renderSixSlotViewer();
  applyVisualFocus();
});

$("columns").addEventListener("mousemove", function (event) {
  const cardEl = event.target.closest(".card");
  if (!cardEl) {
    hideTooltip();
    return;
  }
  const id = cardEl.dataset.card;
  const card = state.graph
    ? state.graph.cards.find(function (item) { return item.id === id; })
    : null;
  if (!card) return;
  if (state.tooltipCard !== id) showTooltip(event, card);
  else placeTooltip(event);
});

$("columns").addEventListener("mouseleave", hideTooltip);

$("sidebar").addEventListener("click", function (event) {
  const chip = event.target.closest("[data-body]");
  if (chip) {
    state.selectedBody = chip.dataset.body;
    state.focusBody = chip.dataset.body;
    renderInspector();
    renderSixSlotViewer();
    applyVisualFocus();
    scrollToCard(chip.dataset.body);
    return;
  }
  // 任务 17 缺口 2：PortInspector 体选择 chips 与端口族属性展开（族标签点击切换）
  const portChip = event.target.closest("[data-port-body]");
  if (portChip) {
    state.portBody = portChip.dataset.portBody;
    renderPortInspector();
    return;
  }
  const portFam = event.target.closest("[data-port-fam]");
  if (portFam) {
    const famName = portFam.dataset.portFam;
    if (state.portFamOpen.has(famName)) state.portFamOpen.delete(famName);
    else state.portFamOpen.add(famName);
    renderPortInspector();
    return;
  }
  // 任务 17 缺口 8：PortInspector 视图切换（逐体/族注册表）与注册表族行展开（复用 portFamOpen）
  const portViewChip = event.target.closest("[data-port-view]");
  if (portViewChip) {
    // 任务 17 缺口 9：视图三态——body/registry/match，其余值回退逐体
    const nextView = portViewChip.dataset.portView;
    state.portView = nextView === "registry" || nextView === "match" ? nextView : "body";
    renderPortInspector();
    return;
  }
  const portFamRow = event.target.closest("[data-port-fam-row]");
  if (portFamRow) {
    const famName = portFamRow.dataset.portFamRow;
    if (state.portFamOpen.has(famName)) state.portFamOpen.delete(famName);
    else state.portFamOpen.add(famName);
    renderPortInspector();
    return;
  }
  // 任务 17 缺口 8b：函数族注册表族行展开（formulaOpen 记忆，镜像缺口 8 族行）
  const formulaFamRow = event.target.closest("[data-formula-fam-row]");
  if (formulaFamRow) {
    const famKey = formulaFamRow.dataset.formulaFamRow;
    if (state.formulaOpen.has(famKey)) state.formulaOpen.delete(famKey);
    else state.formulaOpen.add(famKey);
    renderFormulaRegistry();
    return;
  }
  // M5：定时项 → 定位卡片定时环
  const timerRow = event.target.closest("tr[data-timer-body]");
  if (timerRow) {
    state.focusBody = timerRow.dataset.timerBody;
    applyVisualFocus();
    scrollToCard(timerRow.dataset.timerBody);
    return;
  }
  // M5：快照行 → 按 body_id 查看 state 字节
  const snapClose = event.target.closest("[data-snap-close]");
  if (snapClose) {
    state.snapPreview = null;
    safeRender(renderSnapshots, state.telemetry || { snapshots: {}, store_bytes: 0 });
    return;
  }
  const snapRow = event.target.closest("[data-snap-id]");
  if (snapRow) {
    loadSnapshot(snapRow.dataset.snapId);
    return;
  }
  // S24：审计链节点标签 → 定位产出统一体卡片（envelope.meta.body）
  const chainTag = event.target.closest(".ev-chain");
  if (chainTag) {
    const host = chainTag.closest(".ev");
    const evid = host ? host.dataset.evid : "";
    const item = state.telemetry
      ? state.telemetry.events.find(function (row) { return String(row.id) === String(evid); })
      : null;
    const bodyId = item && item.envelope && item.envelope.meta
      ? String(item.envelope.meta.body || "")
      : "";
    if (bodyId) {
      state.selectedBody = bodyId;
      state.focusBody = bodyId;
      renderInspector();
      renderSixSlotViewer();
      applyVisualFocus();
      scrollToCard(bodyId);
    }
    return;
  }
  const ev = event.target.closest(".ev");
  if (ev) {
    const id = ev.dataset.evid;
    if (state.expanded.has(id)) state.expanded.delete(id);
    else state.expanded.add(id);
    ev.classList.toggle("open");
    // M5：按事件 kind 高亮对应流与粒子，再次点击同一事件取消
    const item = state.telemetry
      ? state.telemetry.events.find(function (row) { return String(row.id) === String(id); })
      : null;
    const stream = streamForEvent(item);
    state.highlightStream = stream && state.highlightStream !== stream ? stream : null;
    // M6：同时把该事件交给顶部链路动画追踪（只读遥测，不改变引擎状态）
    state.trackEventId = state.trackEventId === id ? null : id;
    applyVisualFocus();
    return;
  }
  // M4：展开/收起单条规则命中（按 rule id 记忆，重渲染后保持）
  const rule = event.target.closest(".lint-rule");
  if (rule) {
    const ruleId = rule.dataset.rule;
    if (state.linterOpen.has(ruleId)) state.linterOpen.delete(ruleId);
    else state.linterOpen.add(ruleId);
    rule.classList.toggle("open");
  }
});

// 任务 17 缺口 8：注册表过滤框输入 → 即时过滤（委托到 sidebar，输入框随渲染重建仍有效；
// 只刷新列表/计数，不重建输入框本身，焦点与输入法组合不中断）
$("sidebar").addEventListener("input", function (event) {
  if (event.target.id !== "port-fam-query") return;
  state.portFamQuery = event.target.value || "";
  const ports = state.graph ? state.graph.ports : null;
  if (!ports) return;
  const reg = portRegistryHits(ports);
  const list = $("port-fam-list");
  if (list) list.innerHTML = portRegistryRows(reg);
  const count = $("port-fam-count");
  if (count) count.innerHTML = portRegistryCountHTML(reg);
});

// 任务 17 缺口 8b：函数族注册表过滤框输入（独立委托到 sidebar，镜像缺口 8——
// 只刷新列表/计数，不重建输入框本身，焦点与输入法组合不中断）
$("sidebar").addEventListener("input", function (event) {
  if (event.target.id !== "formula-fam-query") return;
  state.formulaQuery = event.target.value || "";
  const formulas = state.graph ? state.graph.formulas : null;
  if (!formulas) return;
  const reg = formulaRegistryHits(formulas);
  const list = $("formula-fam-list");
  if (list) list.innerHTML = formulaRegistryRows(reg);
  const count = $("formula-fam-count");
  if (count) count.innerHTML = formulaRegistryCountHTML(reg);
});

// 任务 17 缺口 3（F 类）：FunctionTracer 过滤框输入与族别 chips——
// 过滤框为 index.html 静态元素（重渲染不重建，焦点/输入法天然不中断）；
// 输入与 chip 只重刷列表/计数/chips，不触碰输入框
$("sidebar").addEventListener("input", function (event) {
  if (event.target.id !== "fntrace-query") return;
  state.fnQuery = event.target.value || "";
  renderFunctionTracer();
});
$("sidebar").addEventListener("click", function (event) {
  const chip = event.target.closest("[data-fn-family]");
  if (!chip) return;
  state.fnFamily = chip.dataset.fnFamily || "ALL";
  renderFunctionTracer();
});

// M4：记录模式库折叠状态（toggle 不冒泡，用捕获阶段监听）
$("sidebar").addEventListener("toggle", function (event) {
  const fold = event.target.closest(".lint-fold");
  if (!fold) return;
  if (fold.open) state.linterFolds.add(fold.dataset.fold);
  else state.linterFolds.delete(fold.dataset.fold);
}, true);

// VU-19/V5-7（任务 17 缺口 14）：原始边界开关——消除记录区切换原始/消除视图；
// 打开后 drawLinks 对每条消除记录重现被消除容器的原始虚线框＋原始进出边（ghost 块见 drawLinks）
$("panel-linter").addEventListener("click", function (event) {
  if (!event.target.closest(".lint-raw-toggle")) return;
  state.rawBoundary = !state.rawBoundary;
  safeRender(renderLinter, state.linter);
  drawLinks();
});

async function togglePause() {
  try {
    await postJSON("/api/control", { action: state.paused ? "resume" : "pause" });
  } catch (err) {
    state.error = err.message;
  }
  pollTelemetry();
}

$("btn-pause").addEventListener("click", togglePause);

// M3：粒度切换按钮（防重复点击，只调用既有 POST /api/graph/expand）
async function toggleGrain() {
  if (state.grainBusy || state.expand == null) return;
  state.grainBusy = true;
  const btn = $("btn-grain");
  btn.disabled = true;
  btn.textContent = "切换中…";
  try {
    const res = await postJSON("/api/graph/expand", { expand: !state.expand });
    if (res && res.ok) {
      state.expand = Boolean(res.expand);
      pushRefactorLog(res.record);
      await pollGraph();
      await pollTelemetry();
    } else {
      state.error = "图配置切换未应用";
      renderLog(state.telemetry || { events: [] });
    }
  } catch (err) {
    state.error = err.message;
    renderLog(state.telemetry || { events: [] });
  } finally {
    state.grainBusy = false;
    renderGrain(state.expand);
  }
}

$("btn-grain").addEventListener("click", toggleGrain);

$("btn-step").addEventListener("click", async function () {
  try {
    await postJSON("/api/control", { action: "step" });
  } catch (err) {
    state.error = err.message;
  }
  pollTelemetry();
});

$("speed").addEventListener("change", async function () {
  const ms = Math.max(20, Number($("speed").value));
  $("speed-label").textContent = ms + "ms";
  try {
    await postJSON("/api/control", {
      action: state.paused ? "pause" : "resume",
      interval: ms / 1000,
    });
  } catch (err) {
    state.error = err.message;
  }
});

document.addEventListener("keydown", function (event) {
  if (event.code === "Space") {
    event.preventDefault();
    togglePause();
    return;
  }
  if (event.key === "?" || event.key === "/") {
    event.preventDefault();
    toggleOverlay("help");
    return;
  }
  if (event.key === "Escape") {
    toggleOverlay("help", false);
    toggleOverlay("legend", false);
    state.highlightStream = null;
    state.focusBody = null;
    state.trackEventId = null;
    hideTooltip();
    applyVisualFocus();
  }
});

// M5：按钮与浮层
$("btn-legend").addEventListener("click", function () { toggleOverlay("legend"); });
$("btn-help").addEventListener("click", function () { toggleOverlay("help"); });
$("btn-motion").addEventListener("click", function () {
  state.motion = !state.motion;
  document.body.classList.toggle("no-motion", !state.motion);
  $("btn-motion").classList.toggle("on", state.motion);
  $("btn-motion").textContent = state.motion ? "动效 开" : "动效 关";
});

// ⓪ 0.3（任务 17 缺口 13）：生产环境关闭调试视图开关——开发者视图默认开、可关；?debug=0/1
// 一次性设定并记忆（localStorage dsu-debug-views，存储被禁时仅本会话生效）；关闭＝隐藏开发者侧栏
// 任务 18 单元 1（③ U2/U3/U4、① S2/S21）：六槽格点击展开——schema/当前值/最近 10 次变更
// （再点同槽收起；展开记忆跨轮询保留，数据 /api/slotlog 服务端环形 10 条）
document.addEventListener("click", function (event) {
  // 任务 18 单元 2（①S2 槽间跳转）：◀/▶ 沿 view.order 切槽后重取 slotlog
  const nav = event.target.closest("[data-slot-nav]");
  if (nav) {
    const dir = Number(nav.dataset.slotNav) || 1;
    const graph = state.graph;
    const body = graph && graph.bodies.find(function (item) { return item.id === state.selectedBody; });
    const next = slotNeighborKey(body && body.slots, dir);
    if (next) {
      state.slotOpen = next;
      fetchSlotlog(state.selectedBody);
    }
    return;
  }
  const cell = event.target.closest("[data-slot]");
  if (!cell) return;
  const key = cell.dataset.slot;
  state.slotOpen = state.slotOpen === key ? null : key;
  if (state.slotOpen && state.selectedBody) fetchSlotlog(state.selectedBody);
  else renderSixSlotViewer();
});

(function initDebugViews() {
  const readStored = function () {
    try { return localStorage.getItem("dsu-debug-views"); } catch (err) { return null; }
  };
  const writeStored = function (on) {
    try { localStorage.setItem("dsu-debug-views", on ? "1" : "0"); } catch (err) { /* 隐私模式禁存储：仅本会话生效 */ }
  };
  // 任务 17 缺口 3：debug-views 开关的服务端半——联动 formulas.* 采样器（POST /api/fntrace，
  // run.py set_fn_trace；关态采样清零，生产零开销）
  const syncFnTrace = function (on) {
    postJSON("/api/fntrace", { enabled: on }).catch(function (err) { state.error = err.message; });
  };
  const urlDebug = new URLSearchParams(location.search).get("debug");
  if (urlDebug === "0" || urlDebug === "1") writeStored(urlDebug === "1");
  state.debugViews = readStored() !== "0";
  syncFnTrace(state.debugViews);
  document.body.classList.toggle("no-debug-views", !state.debugViews);
  $("btn-debugviews").classList.toggle("on", state.debugViews);
  $("btn-debugviews").textContent = state.debugViews ? "调试视图 开" : "调试视图 关";
  $("btn-debugviews").addEventListener("click", function () {
    state.debugViews = !state.debugViews;
    writeStored(state.debugViews);
    syncFnTrace(state.debugViews);
    document.body.classList.toggle("no-debug-views", !state.debugViews);
    $("btn-debugviews").classList.toggle("on", state.debugViews);
    $("btn-debugviews").textContent = state.debugViews ? "调试视图 开" : "调试视图 关";
    drawLinks(); // 侧栏隐藏/恢复后主画布立即重排（与 window resize 同路径）
  });
})();
document.addEventListener("click", function (event) {
  const closer = event.target.closest("[data-close]");
  if (closer) toggleOverlay(closer.dataset.close, false);
});

// M5：Ctrl/Alt + 滚轮调速，不改变布局；滑块与接口同步
function scheduleSpeed(ms) {
  if (state.speedTimer) clearTimeout(state.speedTimer);
  state.speedTimer = setTimeout(async function () {
    try {
      await postJSON("/api/control", {
        action: state.paused ? "pause" : "resume",
        interval: ms / 1000,
      });
    } catch (err) {
      state.error = err.message;
    }
  }, 140);
}

$("canvas-wrap").addEventListener("wheel", function (event) {
  if (!event.ctrlKey && !event.altKey) return;
  event.preventDefault();
  const slider = $("speed");
  const current = Number(slider.value);
  const next = Math.max(20, Math.min(600, current + (event.deltaY > 0 ? 20 : -20)));
  if (next === current) return;
  slider.value = String(next);
  $("speed-label").textContent = next + "ms";
  scheduleSpeed(next);
}, { passive: false });

// 任务 18（P2-19 自定工程指标，D-47）：滚动触发源——可视集以滚动视口为准，
// 滚动重裁剪经 rAF 合帧到每帧一次重绘（缓冲圈内仍挂载，滚动闪现为零）
$("canvas-wrap").addEventListener("scroll", function () {
  requestCanvasRender();
});

// 任务 18（P2-19 自定工程指标，D-47）：resize 触发源并入 rAF 合帧——视口
// 尺寸变化经重渲染（重裁剪）后由 graphDirty 链路统一重排连线（原 drawLinks
// 直调改合帧；侧栏隐藏/恢复路径的 drawLinks 直调注释保留不变）
window.addEventListener("resize", function () {
  requestCanvasRender();
});

/* ---------- 启动 ---------- */

if (window.OPS) OPS.start();
pollGraph().then(pollTelemetry);
pollLinter();
setInterval(pollTelemetry, 600);
setInterval(pollGraph, 2000);
