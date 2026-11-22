"""生命周期状态机：纯函数，无实例状态；池角色统一体在 state schema 内引用它。

规范箭头（spec 第 7 节）：

Candidate --admit--> Admitted --reside--> Resident --expire--> Leaving --exit--> Terminated
Candidate --reject--> Terminated；Terminated --reset--> Candidate
Resident --alert--> Resident；Resident --sector_change--> Resident

``cycle_transitions`` 把任意五阶段循环按同样的位置规则生成转换表，
供 Pool / PositionBook / OrderBook 等 F 类容器复用。
"""

from __future__ import annotations

# 池生命周期五阶段（顺序即循环顺序）
PHASE_CANDIDATE = "Candidate"
PHASE_ADMITTED = "Admitted"
PHASE_RESIDENT = "Resident"
PHASE_LEAVING = "Leaving"
PHASE_TERMINATED = "Terminated"
PHASES = (
    PHASE_CANDIDATE,
    PHASE_ADMITTED,
    PHASE_RESIDENT,
    PHASE_LEAVING,
    PHASE_TERMINATED,
)

# 触发词全集
TRIGGERS = (
    "admit",
    "reside",
    "expire",
    "exit",
    "reset",
    "reject",
    "alert",
    "sector_change",
)

# 规范转换表：(当前阶段, 触发词) → 下一阶段
_CANONICAL = {
    (PHASE_CANDIDATE, "admit"): PHASE_ADMITTED,
    (PHASE_CANDIDATE, "reject"): PHASE_TERMINATED,
    (PHASE_ADMITTED, "reside"): PHASE_RESIDENT,
    (PHASE_RESIDENT, "expire"): PHASE_LEAVING,
    (PHASE_LEAVING, "exit"): PHASE_TERMINATED,
    (PHASE_TERMINATED, "reset"): PHASE_CANDIDATE,
    (PHASE_RESIDENT, "alert"): PHASE_RESIDENT,
    (PHASE_RESIDENT, "sector_change"): PHASE_RESIDENT,
}


def default_transitions() -> dict:
    """规范转换表的副本（调用方可安全修改）。"""
    return dict(_CANONICAL)


def cycle_transitions(phases) -> dict:
    """按位置规则把任意五阶段循环生成为完整转换表。

    索引 0: admit→1, reject→4；索引 1: reside→2；
    索引 2: expire→3, alert→2(自环), sector_change→2(自环)；
    索引 3: exit→4；索引 4: reset→0。
    """
    phases = tuple(phases)
    if len(phases) != 5:
        raise ValueError("生命周期阶段必须是五元组: %r" % (phases,))
    if len(set(phases)) != len(phases):
        raise ValueError("生命周期阶段必须唯一: %r" % (phases,))
    return {
        (phases[0], "admit"): phases[1],
        (phases[0], "reject"): phases[4],
        (phases[1], "reside"): phases[2],
        (phases[2], "expire"): phases[3],
        (phases[2], "alert"): phases[2],
        (phases[2], "sector_change"): phases[2],
        (phases[3], "exit"): phases[4],
        (phases[4], "reset"): phases[0],
    }


def can_transition(phase, trigger) -> bool:
    """该 (阶段, 触发词) 是否有定义（规范表）。"""
    return (str(phase), str(trigger)) in _CANONICAL


def transition(phase, trigger) -> str:
    """按规范表求下一阶段；未定义抛 ValueError。"""
    key = (str(phase), str(trigger))
    if key not in _CANONICAL:
        raise ValueError("未定义的生命周期转换: %s --%s-->" % key)
    return _CANONICAL[key]


def is_terminal(phase) -> bool:
    """是否为终态（规范五阶段的最后一个）。"""
    return str(phase) == PHASES[-1]


def validate_lifecycle(phases, table) -> bool:
    """校验阶段集合与转换表；存在问题抛 ValueError，通过返回 True。

    检查项：表非空、只引用已知阶段、每个非终态至少一个出边、
    终态只有 reset、阶段唯一、从首阶段沿表可达全部阶段。
    """
    phases = tuple(phases)
    issues: list[str] = []
    known = set(phases)
    if not phases:
        issues.append("生命周期阶段不得为空")
    if len(known) != len(phases):
        issues.append("生命周期阶段必须唯一: %r" % (phases,))
    if not table:
        issues.append("转换表不得为空")
    for (phase, trigger), target in (table or {}).items():
        if phase not in known:
            issues.append("转换表引用了未知阶段: %r" % (phase,))
        if target not in known:
            issues.append("转换表指向了未知阶段: %r" % (target,))
        if str(trigger) not in TRIGGERS:
            issues.append("未知触发词: %r" % (trigger,))
    if issues:
        raise ValueError("；".join(issues))

    terminal = phases[-1]
    for phase in phases:
        if phase == terminal:
            continue
        if not any(key[0] == phase for key in table):
            issues.append("阶段缺少出边: %s" % phase)
    for key in table:
        if key[0] == terminal and key[1] != "reset":
            issues.append("终态只能接受 reset: %s --%s-->" % (key[0], key[1]))
    if issues:
        raise ValueError("；".join(issues))

    reachable = {phases[0]}
    changed = True
    while changed:
        changed = False
        for (phase, _trigger), target in table.items():
            if phase in reachable and target not in reachable:
                reachable.add(target)
                changed = True
    missing = [phase for phase in phases if phase not in reachable]
    if missing:
        raise ValueError("阶段不可达: %s" % "、".join(missing))
    return True
