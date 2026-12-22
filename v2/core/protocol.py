"""统一体协议表（冻结）。

8 字段（v21.0 §1）+ R1–R16（v23.0 §1.2/§1.3）+ 32 形态表（v21.0 §4）
+ 层容量 K:2/L:8/M:18/N:32、深度 ≤4（v21.0 R10/R11）。
三种等价表示（v19.0 §4）：FIELD_ORDER / TABLE / BIT 位，本模块提供互转。
"""
from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------- 8 字段（U1/U2）
FIELD_ORDER: tuple[str, ...] = ("id", "fn", "state", "subscribe", "produce", "timer", "children", "ui")
REQUIRED_FIELDS: tuple[str, ...] = ("id", "fn", "ui")
OPTIONAL_FIELDS: tuple[str, ...] = ("state", "subscribe", "produce", "timer", "children")
BIT_OF_FIELD: dict[str, int] = {name: i for i, name in enumerate(FIELD_ORDER)}  # bit0..bit7
REQUIRED_MASK = sum(1 << BIT_OF_FIELD[f] for f in REQUIRED_FIELDS)  # 0b10000011

# 元数据列（不属于 8 字段，仅用于渲染；不构成第 9 字段）
DERIVED_COLUMNS: tuple[str, ...] = ("category", "pos", "role", "description")

# v19.0 §4.3 的 8-bit 解释（bit0=id … bit7=ui）仅作为“表示”存在：
# 它在 8 字段全集上唯一编码，但形态号只取 5 个可变字段（见 form_number）。
BIT_OF_ALL_FIELDS: dict[str, int] = {name: i for i, name in enumerate(FIELD_ORDER)}

# ---------------------------------------------------------------- 表驱动表示
# 行=字段，列=必填 / 类型 / 一致性规则
FIELD_TABLE: tuple[dict[str, str], ...] = (
    {"field": "id", "required": "是", "type": "string namespace.name", "rules": "R1 R13 R15"},
    {"field": "fn", "required": "是", "type": "fnRef(state,events)->(state,events)", "rules": "R2"},
    {"field": "state", "required": "否", "type": "{schema,version,migration?}", "rules": "R8"},
    {"field": "subscribe", "required": "否", "type": "[{stream,filter?,backpressure?}]", "rules": "R3 R9 R14"},
    {"field": "produce", "required": "否", "type": "[{stream,payload,deltaBaseline?}]", "rules": "R3 R14"},
    {"field": "timer", "required": "否", "type": "[{kind,interval,end_time}]", "rules": "R4"},
    {"field": "children", "required": "否", "type": "[childBody]", "rules": "R5 R10 R11 R15 R16"},
    {"field": "ui", "required": "是", "type": "object", "rules": "R6 R7 R8 R13"},
)

# ---------------------------------------------------------------- R1–R16
RULES: tuple[dict[str, Any], ...] = (
    {"id": "R1", "name": "id 全局唯一", "source": "v19.0"},
    {"id": "R2", "name": "fn 签名 + 效果只含 StateUpdate/EventProduce", "source": "v19.0"},
    {"id": "R3", "name": "subscribe/produce 引用的流必须已声明", "source": "v19.0"},
    {"id": "R4", "name": "timer 合法：interval>0 且 end_time>now 或 inf", "source": "v19.0"},
    {"id": "R5", "name": "children 子体递归符合本协议", "source": "v19.0"},
    {"id": "R6", "name": "ui 覆盖所有已填字段", "source": "v19.0"},
    {"id": "R7", "name": "ui 不可为空", "source": "v19.0"},
    {"id": "R8", "name": "有 state 则 ui 必须有 state 区", "source": "v19.0"},
    {"id": "R9", "name": "双向订阅必须有延迟统一体打断", "source": "v21.0"},
    {"id": "R10", "name": "children 深度 ≤ 4（K/L/M/N 层）", "source": "v21.0"},
    {"id": "R11", "name": "children 数 ≤ 层容量 K:2/L:8/M:18/N:32", "source": "v21.0"},
    {"id": "R12", "name": "产物哈希 == 重新生成哈希", "source": "v21.0"},
    {"id": "R13", "name": "字段组合 ∈ 32 形态（F00/F16 非法）", "source": "v23.0"},
    {"id": "R14", "name": "键合合法性（上游有 produce 且下游有 subscribe）", "source": "v23.0"},
    {"id": "R15", "name": "泡利不相容（全局 id 唯一）", "source": "v23.0"},
    {"id": "R16", "name": "洪特规则（同层子体槽位不重叠）", "source": "v23.0"},
)
RULE_IDS: tuple[str, ...] = tuple(r["id"] for r in RULES)

# ---------------------------------------------------------------- 层容量（深度 → 容量）
LAYERS: tuple[dict[str, Any], ...] = (
    {"layer": "K", "depth": 1, "capacity": 2},
    {"layer": "L", "depth": 2, "capacity": 8},
    {"layer": "M", "depth": 3, "capacity": 18},
    {"layer": "N", "depth": 4, "capacity": 32},
)
MAX_DEPTH = 4
CAPACITY_BY_DEPTH: dict[int, int] = {row["depth"]: row["capacity"] for row in LAYERS}

# ---------------------------------------------------------------- 32 形态表
# 位权由 v21.0 §4 的 32 形态表反解得出（17 行逐一校验一致）：
#   F01=纯组织(children) → children=1；F02=纯定时(timer) → timer=2；
#   F04=纯源(produce)    → produce=4； F08=纯汇(subscribe) → subscribe=8；
#   F16=纯状态(state)    → state=16
# 注意：表格列标题顺序 state/subscribe/produce/timer/children 是“阅读顺序”，
# 不是位权顺序；位权从 F01/F02/F04/F08/F16 五个单字段形态唯一确定。
FORM_BIT: dict[str, int] = {"children": 1, "timer": 2, "produce": 4, "subscribe": 8, "state": 16}

LEGAL_FORMS = frozenset({f"F{i:02d}" for i in range(32)} - {"F00", "F16"})
LEGAL_FORMS_BY_NUMBER = frozenset(i for i in range(32) if i not in (0, 16))
ILLEGAL_FORM_REASONS: dict[str, str] = {"F00": "无能力且无 children", "F16": "无能力且无 children"}

FORM_NAMES: dict[int, str] = {
    1: "纯组织", 2: "纯定时", 3: "定时组", 4: "纯源", 5: "源组", 6: "定时源", 7: "定时源组",
    8: "纯汇", 9: "汇组", 10: "定时汇", 11: "定时汇组", 12: "纯算子", 13: "算子组",
    14: "定时算子", 15: "定时算子组", 17: "状态组", 18: "纯池", 19: "池组", 20: "状态源",
    21: "状态源组", 22: "状态定时源", 23: "状态定时源组", 24: "状态汇", 25: "状态汇组",
    26: "状态定时汇", 27: "状态定时汇组", 28: "有状态算子", 29: "有状态算子组",
    30: "有状态定时算子", 31: "复合全能力",
}
FORM_NUMBERS: dict[str, int] = {f"F{i:02d}": i for i in range(32)}


def form_number(body: dict[str, Any]) -> int:
    """统一体形态号 = 5 位可变字段位权之和（2⁵ = 32 形态，v20.0 §6.2 / v21.0 §4）。

    位权见 FORM_BIT（由文档 32 形态表反解）：
      children=1, timer=2, produce=4, subscribe=8, state=16
    必填 3 字段（id/fn/ui）恒为有，不参与编号。
    """
    bits = 0
    for field, weight in FORM_BIT.items():
        if body.get(field) not in (None, [], {}):
            bits |= weight
    return bits


def form_name(body: dict[str, Any]) -> str:
    return f"F{form_number(body):02d}"


def form_is_legal(n: int) -> bool:
    """合法形态号 ∈ 30 个整数；注意 True == 1，必须排除布尔值（否则 F01 会被当成 F00）。"""
    return type(n) is int and n in LEGAL_FORMS_BY_NUMBER


def form_label(n: int) -> str:
    return FORM_NAMES.get(n, ILLEGAL_FORM_REASONS.get(f"F{n:02d}", "×"))


# ---------------------------------------------------------------- 周期律纯函数（TXT-48）
PERIOD_BY_DEPTH: dict[int, str] = {1: "K", 2: "L", 3: "M", 4: "N"}


def period_of_depth(depth: int) -> int:
    """children 深度（1..4）→ 周期号（唯一、纯函数）；超界抛 ValueError。"""
    if type(depth) is not int or depth not in PERIOD_BY_DEPTH:
        raise ValueError(f"children 深度必须是 1..4 的整数: {depth!r}")
    return depth


def layer_of_depth(depth: int) -> str:
    return PERIOD_BY_DEPTH[period_of_depth(depth)]


def family_of_ports(ports: int) -> int:
    """对外输出端口数 → 族号（最外层价电子数，唯一、纯函数）。"""
    if type(ports) is not int or ports < 0 or ports > 8:
        raise ValueError(f"对外端口数必须是 0..8 的整数: {ports!r}")
    return ports


def body_depth(body: dict[str, Any]) -> int:
    children = body.get("children") if isinstance(body, dict) else None
    kids = children if isinstance(children, list) else []
    depth = 1
    for child in kids:
        if isinstance(child, dict):
            depth = max(depth, 1 + body_depth(child))
    return depth


def body_family_and_period(body: dict[str, Any]) -> dict[str, Any]:
    """同一统一体：端口数→族，children 深度→周期（确定性唯一映射）。"""
    depth = body_depth(body)
    ports = len(body.get("produce") or []) if isinstance(body, dict) else 0
    return {"depth": depth, "period": period_of_depth(depth), "layer": layer_of_depth(depth),
            "output_ports": ports, "family": family_of_ports(ports)}


def field_mask(body: dict[str, Any]) -> int:
    """YAML/表表示 → 8 位 bit 表示（bit0=id … bit7=ui）。"""
    mask = 0
    for field in FIELD_ORDER:
        value = body.get(field) if isinstance(body, dict) else None
        if value not in (None, [], {}):
            mask |= 1 << BIT_OF_FIELD[field]
    return mask


def fields_from_mask(mask: int) -> dict[str, bool]:
    return {field: bool(mask & (1 << BIT_OF_FIELD[field])) for field in FIELD_ORDER}


def protocol_representations(body: dict[str, Any]) -> dict[str, Any]:
    """把同一统一体投影到 YAML / 表 / bit 三种表示，并给出等价性自测结果。"""
    fields = fields_from_mask(field_mask(body))
    table = {row["field"]: {"required": row["required"] == "是", "type": row["type"], "rules": row["rules"]} for row in FIELD_TABLE}
    bits = field_mask(body)
    mandatory_ok = all(fields[f] for f in REQUIRED_FIELDS) and (bits & REQUIRED_MASK) == REQUIRED_MASK
    table_ok = all(table[row["field"]]["required"] == (row["field"] in REQUIRED_FIELDS) for row in FIELD_TABLE)
    return {"yaml": {f: fields[f] for f in FIELD_ORDER}, "table": table, "bit": {"mask": bits, "literal": f"{bits:08b}", "decoded": fields_from_mask(bits)},
            "equal": fields == fields_from_mask(bits) and mandatory_ok and table_ok and len(table) == len(FIELD_ORDER)}


def decode_bits(mask: int) -> dict[str, bool]:
    """5 位形态号 → 可变 5 字段有/无（位权见 FORM_BIT，必填 3 字段恒为有）。"""
    return {name: bool(mask & weight) for name, weight in FORM_BIT.items()}


def form_table() -> list[dict[str, Any]]:
    """32 形态表（含非法标注），供协议表视图渲染。"""
    rows: list[dict[str, Any]] = []
    for n in range(32):
        bits = decode_bits(n)
        rows.append(
            {
                "form": f"F{n:02d}",
                "state": bits["state"],
                "subscribe": bits["subscribe"],
                "produce": bits["produce"],
                "timer": bits["timer"],
                "children": bits["children"],
                "name": form_label(n),
                "legal": form_is_legal(n),
            }
        )
    return rows


# ---------------------------------------------------------------- 流契约默认
PAYLOAD_SEMANTICS: frozenset[str] = frozenset({"snapshot", "delta", "command"})
BACKPRESSURE_POLICIES: frozenset[str] = frozenset({"block", "drop", "alert"})
FN_EFFECTS: frozenset[str] = frozenset({"StateUpdate", "EventProduce"})

# ---------------------------------------------------------------- 协议事件字面量（供 meta 等通用壳引用）
# 业务事件类型由配置显式声明；此处仅保留协议层通用事件字面量，避免通用壳散落事件名字面量。
EVENT_KIND_TIMER = "TimerEvent"
EVENT_KIND_PROBLEM = "ProblemEvent"
