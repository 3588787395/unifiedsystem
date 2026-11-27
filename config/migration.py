# -*- coding: utf-8 -*-
"""迁移回放执行器（任务 9 / P1-9：doc C §7.4:319、A11:365、A19:373）。

迁移脚本受控（doc C §7.4:319）：必须可回放、可测试、可审计——本模块只做三件事，
全部纯函数、零 I/O、不触碰引擎核心（可重入、确定性输出，同输入同结果）：

1. ``validate_steps``    —— 迁移脚本词汇表校验（结构化错误列表，不抛异常）；
2. ``apply_steps``       —— steps 作用于状态快照（深拷贝，绝不改入参）；
3. ``migration_trial``   —— 回放试算：应用一次→再应用一次→比对（幂等＝两次应用
   结果相等，实测不假定），结构化回显（通过/幂等/前后对照），永不抛异常。

== steps 词汇表（规格内自定义，最小可执行操作集；每操作幂等安全）==

- ``{"op": "add_field",    "field": "x", "value": …}``  字段缺则置 value，已在则
  no-op（重复应用恒 no-op → 幂等）；
- ``{"op": "remove_field", "field": "x"}``              有则删，无则 no-op → 幂等；
- ``{"op": "rename_field", "from": "a", "to": "b"}``    a 在 b 缺则迁（删 a 置 b）；
  a 缺则 no-op（已迁移/从未存在）；a b 并存则拒绝（歧义，结构化失败——迁移语义
  不做静默覆盖）→ 幂等；
- ``{"op": "set_default",  "field": "x", "value": …}``  无条件置 value（两次应用
  结果恒同 → 幂等）。

幂等性是回放试算实测出来的（apply 两次比对），不靠词汇表自证——若日后扩词汇
引入非幂等操作，``migration_trial`` 会如实回显 ``idempotent=False``，而非假定
通过（A19：可回放、可测试）。

== 快照来源（申报：任务 9 规格「快照重放」）==

快照＝回放所用的状态快照（JSON 对象，顶层字段为状态键）。UI 侧向导快照样本框
可编辑，默认取定义记录 ``definition.state.sample``，缺省空对象 ``{}``；本模块
不关心来源，只要求 JSON 对象（非对象 → 结构化校验失败）。

写路径纪律：本模块零写盘；迁移脚本落盘走 sys.lifecycle 管线（kind=
``write_migration`` → RegistryBody → ``DefinitionStore.write_migration``，A19
审计留痕），本模块仅供校验与回放试算。
"""

import copy

__all__ = [
    "MIGRATION_MAX_STEPS",
    "STEP_OPS",
    "validate_steps",
    "apply_steps",
    "migration_trial",
    "changed_fields",
]

# 词汇表封闭集（未知操作 → 校验失败；扩词汇须同步更新本表与文档字符串）
STEP_OPS = ("add_field", "remove_field", "rename_field", "set_default")

# steps 数量上限（防超长脚本拖垮回放；语义化上界，非硬性产品约束）
MIGRATION_MAX_STEPS = 256


def _validate_one(step, index):
    """单步校验 → 错误文案列表（空列表＝通过；不抛异常）。"""
    errors = []
    where = "步骤 %d" % index
    if not isinstance(step, dict):
        return ["%s 必须是 JSON 对象（得到 %s）" % (where, type(step).__name__)]
    op = step.get("op")
    if not isinstance(op, str) or op not in STEP_OPS:
        errors.append("%s 未知操作 %r（词汇表：%s）" % (where, op, "/".join(STEP_OPS)))
        return errors
    if op == "add_field" or op == "set_default":
        field = step.get("field")
        if not isinstance(field, str) or not field.strip():
            errors.append("%s %s 需非空字符串 field" % (where, op))
        if "value" not in step:
            errors.append("%s %s 缺 value（值可为 null，但键必须在）" % (where, op))
    elif op == "remove_field":
        field = step.get("field")
        if not isinstance(field, str) or not field.strip():
            errors.append("%s remove_field 需非空字符串 field" % where)
    elif op == "rename_field":
        src = step.get("from")
        dst = step.get("to")
        if not isinstance(src, str) or not src.strip():
            errors.append("%s rename_field 需非空字符串 from" % where)
        if not isinstance(dst, str) or not dst.strip():
            errors.append("%s rename_field 需非空字符串 to" % where)
        if isinstance(src, str) and isinstance(dst, str) and src == dst:
            errors.append("%s rename_field from 与 to 相同（无意义）" % where)
    # 词汇表内其余操作（测试注入扩展验证幂等实测时出现）：参数校验交由
    # apply 阶段兜底（未知参数结构在 _apply_one/应用层如实失败）
    return errors


def validate_steps(steps):
    """steps 词汇表校验 → 错误文案列表（空＝通过）。

    结构约束：必须是 JSON 数组、数量 ≤ MIGRATION_MAX_STEPS、逐条词汇/参数校验。
    永不抛异常（供 UI 实时标红与 RegistryBody 写前校验共用）。
    """
    if steps is None:
        return ["steps 缺失（应为 JSON 数组）"]
    if not isinstance(steps, list):
        return ["steps 必须是 JSON 数组（得到 %s）" % type(steps).__name__]
    if not steps:
        return ["steps 为空数组（迁移脚本至少一步）"]
    if len(steps) > MIGRATION_MAX_STEPS:
        return ["steps 数量 %d 超上限 %d" % (len(steps), MIGRATION_MAX_STEPS)]
    errors = []
    for index, step in enumerate(steps):
        errors.extend(_validate_one(step, index))
    return errors


def _apply_add_field(step, snapshot):
    field = step.get("field")
    if field in snapshot:
        return None  # 已在 → no-op（幂等）
    snapshot[field] = copy.deepcopy(step.get("value"))
    return None


def _apply_remove_field(step, snapshot):
    snapshot.pop(step.get("field"), None)  # 无则 no-op（幂等）
    return None


def _apply_rename_field(step, snapshot):
    src, dst = step.get("from"), step.get("to")
    if src not in snapshot:
        return None  # 已迁移/从未存在 → no-op（幂等）
    if dst in snapshot:
        return "rename_field 歧义：%r 与 %r 并存（拒绝静默覆盖）" % (src, dst)
    snapshot[dst] = snapshot.pop(src)
    return None


def _apply_set_default(step, snapshot):
    snapshot[step.get("field")] = copy.deepcopy(step.get("value"))
    return None  # 无条件置值：两次应用结果恒同（幂等）


# 操作分派注册表（词汇表内每操作幂等安全，见模块文档；测试以注入非幂等操作
# 证明回放试算的幂等性是实测比对而非词汇表自证）
_STEP_APPLY = {
    "add_field": _apply_add_field,
    "remove_field": _apply_remove_field,
    "rename_field": _apply_rename_field,
    "set_default": _apply_set_default,
}


def _apply_one(step, snapshot):
    """单步应用（snapshot 为调用方深拷贝，就地变更）→ 错误文案或 None。

    分派经 _STEP_APPLY 注册表；未知操作兜底拒绝（调用方须先过词汇表校验）。
    """
    handler = _STEP_APPLY.get(step.get("op"))
    if handler is None:
        return "未知操作 %r" % (step.get("op"),)
    return handler(step, snapshot)


def apply_steps(steps, snapshot):
    """steps 作用于状态快照 → (新快照, 错误)。

    入参深拷贝后逐条应用，绝不修改调用方数据；任一步失败即停，错误携带步序。
    （调用方须先经 ``validate_steps``；本函数对未知操作同样兜底拒绝。）
    """
    working = copy.deepcopy(snapshot) if isinstance(snapshot, dict) else {}
    for index, step in enumerate(steps or []):
        error = _apply_one(step, working)
        if error:
            return (copy.deepcopy(snapshot), {"step": index, "error": error})
    return (working, None)


def changed_fields(before, after):
    """前后对照：顶层字段差异清单（增/删/改的字段名，排序稳定）。"""
    keys = set(before) | set(after)
    changed = []
    for key in sorted(keys):
        if before.get(key, object()) != after.get(key, object()):
            changed.append(key)
    return changed


def migration_trial(steps, snapshot):
    """回放试算（A19：可回放、可测试）→ 结构化结果，永不抛异常。

    流程：steps/快照校验 → 应用一次（after）→ 再应用一次（after_twice）→
    幂等＝实测比对两次结果 → 回显通过/幂等/前后对照。纯函数零写盘：试算不
    触碰 definitions/ 与审计流（迁移脚本落盘走 sys.lifecycle 管线）。
    """
    errors = validate_steps(steps)
    if errors:
        return {"ok": False, "stage": "validation", "error": errors[0], "errors": errors[:5]}
    if not isinstance(snapshot, dict):
        return {
            "ok": False,
            "stage": "validation",
            "error": "快照必须是 JSON 对象（得到 %s）" % type(snapshot).__name__,
        }
    after, error = apply_steps(steps, snapshot)
    if error:
        return {"ok": False, "stage": "apply", "step": error["step"], "error": error["error"]}
    after_twice, error2 = apply_steps(steps, after)
    if error2:
        # 理论上不可达（第一次通过则第二次必过——词汇表幂等安全且步序相同）；
        # 仍结构化兜底：第二轮回放失败同样如实回显，不假定通过。
        return {"ok": False, "stage": "apply", "step": error2["step"], "error": error2["error"]}
    changed = changed_fields(snapshot, after)
    return {
        "ok": True,
        "steps": len(steps),
        "idempotent": after == after_twice,  # 幂等＝两次应用实测比对
        "changed": changed,
        "before": snapshot,       # 前对照（原快照，未被修改）
        "after": after,           # 后对照（第一轮应用结果）
        "after_twice": after_twice,  # 第二轮应用结果（与 after 比对得幂等）
    }
