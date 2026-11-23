"""任务 17 缺口 1：六槽 L/E/C/B/S/V 声明与六槽视图（U 类）。

设计停点裁决 (a)（2026-11-19 18:59，tasks.md :64）：需求自定义六槽——
L=滚动窗口 / E=池/持仓/订单/账户实体 / C=子体 / B=绑定表 / S=计数器/直方图/仪表 /
V=横截面；键映射按需求示例 buf/window/last_weights→L、count/acc/hist/gauge→S 等，
未命中键诚实归「未归类」，不许猜。

需求原文（refs/visualization-spec-v10-map.md）：六槽面板 :37（L87-89「点击卡片：
L/E/C/B/S/V 六槽实时状态、变更来源、快照字节大小、schema 版本、槽间跳转」）；
业务 S2 :84（L175-184「L 窗口大小/最后值/EMA 状态；E 空；C 空（叶子）；B 绑定表
条目数；S 计数器/直方图/仪表；V 空；2×3 网格、槽名+摘要+字节大小」）；开发 S2 :114
（L186-196「E 槽显示『空』并提示『池/持仓/订单/账户实体在此』；V 槽显示『空』并
提示『横截面视图在此』」）；S16 :129（L619-626「last_weights 在 L 槽、cov 在 V 槽」）。

分类约定（声明即权威，tests/test_m17_gap1_sixslot.py 锁定）：
- 两阶段匹配：先全槽精确匹配（键名==模式），再全槽子串匹配（模式⊆键名）；两阶段
  均按 L/E/C/B/S/V 槽序，首个命中即归属——「accounts」在第一阶段精确命中 E 槽，
  不会被 S 槽子串「acc」抢走；
- 两阶段皆未命中归「未归类」（诚实原则，不许猜）。

字节口径：单键 JSON 序列化 UTF-8 字节数（ensure_ascii=False, default=str）；
槽字节＝槽内键字节和，总计＝六槽＋未归类字节和。引擎 serialize 口径（state_bytes）
不受影响。引擎 state 为平铺 dict（engine/body.py:11-24），本模块只读声明＋分类，
engine/sdk/formulas 零改动（run.py/config/ui/tests 可改）。
"""

import json

SLOTS_SCHEMA_VERSION = "v1"

SLOT_ORDER: tuple[str, ...] = ("L", "E", "C", "B", "S", "V")

SLOTS: tuple[dict, ...] = (
    {
        "key": "L",
        "name": "L 滚动窗口",
        "patterns": ("buf", "window", "last_weights", "ema", "closes", "history", "returns"),
        "empty_hint": "空",
    },
    {
        "key": "E",
        "name": "E 池/持仓/订单/账户实体",
        "patterns": ("pool", "positions", "orders", "accounts"),
        "empty_hint": "空——池/持仓/订单/账户实体在此",
    },
    {
        "key": "C",
        "name": "C 子体",
        "patterns": ("children",),
        "empty_hint": "空（叶子）",
    },
    {
        "key": "B",
        "name": "B 绑定表",
        "patterns": ("bindings",),
        "empty_hint": "空",
    },
    {
        "key": "S",
        "name": "S 计数器/直方图/仪表",
        "patterns": ("count", "acc", "hist", "gauge", "ops", "revisions"),
        "empty_hint": "空",
    },
    {
        "key": "V",
        "name": "V 横截面",
        "patterns": ("cov", "ranks", "weights", "cards", "deck"),
        "empty_hint": "空——横截面视图在此",
    },
)


def classify_key(key: str) -> str | None:
    """单键归属：两阶段匹配（全槽精确→全槽子串），返回槽字母或 None（未归类）。"""
    for slot in SLOTS:
        if key in slot["patterns"]:
            return slot["key"]
    for slot in SLOTS:
        for pattern in slot["patterns"]:
            if pattern in key:
                return slot["key"]
    return None


def classify_state(state) -> dict:
    """平铺 state → {槽字母: [键名…], "未归类": [键名…]}；非 dict 输入得全空桶。"""
    buckets: dict = {slot["key"]: [] for slot in SLOTS}
    buckets["未归类"] = []
    if not isinstance(state, dict):
        return buckets
    for key in state:
        target = classify_key(str(key))
        buckets[target or "未归类"].append(key)
    return buckets


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _bytes(value) -> int:
    return len(_dumps(value).encode("utf-8"))


def _preview_item(value, width: int = 24) -> str:
    """预览单项（网格/环形方格 tooltip/饼图图例用）：整数原样、浮点四舍五入、其余截断。"""
    if isinstance(value, bool):
        return repr(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        try:
            return repr(round(float(value), 6))
        except (ValueError, OverflowError):
            return str(value)[:width]
    text = repr(value)
    return text if len(text) <= width else text[: width - 1] + "…"


def tail_preview(value, limit: int = 12):
    """列表/元组的末尾预览（L 槽环形缓冲格子）；非序列返回 None。"""
    if isinstance(value, (list, tuple)):
        return [_preview_item(item) for item in list(value)[-limit:]]
    return None


def top_preview(value, limit: int = 12):
    """dict 按值降序的头部预览（V 槽网格/权重饼图数据源）；非可比/非 dict 返回 None。"""
    if not isinstance(value, dict) or not value:
        return None
    try:
        ranked = sorted(value.items(), key=lambda kv: kv[1], reverse=True)
    except TypeError:
        return None
    return [{"key": str(k), "value": _preview_item(v)} for k, v in ranked[:limit]]


def summarize_value(value) -> str:
    """单键摘要：列表/元组→len 与末值（L 窗口口径），dict→键数，标量→截断 repr。"""
    if isinstance(value, (list, tuple)):
        last = repr(value[-1]) if value else "—"
        return "len=%d 末=%s" % (len(value), last[:16])
    if isinstance(value, dict):
        return "dict %d 键" % len(value)
    text = repr(value)
    return text if len(text) <= 24 else text[:21] + "…"


def slot_summary(entries: list) -> str:
    """槽摘要（2×3 格子文案）：键摘要以「；」相连；空槽交由调用方用 empty_hint。"""
    return "；".join(entry["summary"] for entry in entries)


def six_slot_view(state) -> dict:
    """六槽视图（VU-02 同源唯一产物：卡片六槽摘要区与 SixSlotViewer 面板同源）。"""
    buckets = classify_state(state)
    state = state if isinstance(state, dict) else {}
    slots = []
    total = 0
    for slot in SLOTS:
        entries = []
        slot_bytes = 0
        for key in buckets[slot["key"]]:
            value = state[key]
            size = _bytes(value)
            slot_bytes += size
            entry = {"key": key, "summary": summarize_value(value), "bytes": size}
            # 任务 18 单元 3（①S14/S15、③U4/业务7）：键级加性预览——列表键带 tail 末值
            # 序列（环形格子），dict 键带 top 按值降序头（网格/权重饼图）；既有字段不动
            entry_tail = tail_preview(value)
            if entry_tail is not None:
                entry["tail"] = entry_tail
            entry_top = top_preview(value)
            if entry_top is not None:
                entry["top"] = entry_top
            entries.append(entry)
        total += slot_bytes
        slots.append({
            "key": slot["key"],
            "name": slot["name"],
            "empty_hint": slot["empty_hint"],
            "empty": not entries,
            "summary": slot_summary(entries) or slot["empty_hint"],
            "entries": entries,
            "bytes": slot_bytes,
        })
    unclassified = []
    for key in buckets["未归类"]:
        value = state[key]
        size = _bytes(value)
        total += size
        unclassified.append({"key": key, "summary": summarize_value(value), "bytes": size})
    return {
        "version": SLOTS_SCHEMA_VERSION,
        "order": list(SLOT_ORDER),
        "slots": slots,
        "unclassified": unclassified,
        "total_bytes": total,
        "state_keys": len(state),
    }
