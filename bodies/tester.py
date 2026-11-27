# -*- coding: utf-8 -*-
"""任务 10（P1-10）：TesterBody——测试器体（doc C §5.3:209-216）。

sys.lifecycle 上的测试角色（十类平台体之一；spec.md 九体表：测试角色）。
请求-结果两段式（任务 10 重构任务 4.5 过渡实现——run_tests 不再由
RegistryBody 直写）：

  第一段（本类）：run_tests 请求（TestRequestEvent 口径：请求即事件）→
      只读跑套件 DefinitionStore.run_test_suites（零写：tests/ 结果、
      记录 testResults、状态推进都不落盘）→ test.result 事件
      （TestResultEvent；meta.request=请求事件 id——请求-结果关联同
      registry 变更事件先例）。
  第二段（bodies/registry.py）：registry 承接 test.result → 结果写回
      DefinitionStore.apply_test_results（tests/results-*.json＋
      tests/results.json 双写、记录 testResults、状态推进 Tested/Generated，
      10.2 results.json 写回 RegistryBody 并作发布门禁输入）→
      definition.changed。registry 仍是 definitions/ 唯一写者，本类零写。

拒绝路径：DefinitionError（非法跳转/未知定义/未知套件）→ test.result
ok=False（error/error_kind，映射同 RegistryBody._ERROR_KINDS 词汇表）→
registry 透传 definition.changed ok=False（不落盘）——拒绝同样审计留痕。

装配/编译双实例（designer 六体先例）：_mount 装配实例绑定义库
（store=DefinitionStore）有行为；config/graph.py DSL 工厂实例 store=None
为结构占位（十类注册/六项骨架/角色字面值可见；run_tests 请求转发回
workbench 侧由装配实例承接——编译实例请求拒为 error_kind=validation）。

契约：engine.Body 批处理（fn(state, events) -> (new_state, out_events)），
pump 安全（正常泵帧期间 sys.lifecycle 恒空，请求由 System.lifecycle_action
持锁同步排空）。域错误不抛出，改为 ok=False 结果事件——HTTP 层据此映射
409/404/400（run.py _LIFECYCLE_STATUS）。
"""

from __future__ import annotations

from config.definition_store import DefinitionError
from config.graph import LIFECYCLE_STREAM
from engine.body import Body
from engine.envelope import new_event


class TesterBody(Body):
    """测试器体：测试角色（doc C §5.3:211-216）——run_tests 请求 → test.result 事件。"""

    # 域异常 → error_kind（与 RegistryBody._ERROR_KINDS 同词汇表：
    # run.py _LIFECYCLE_STATUS 据此映射 HTTP 状态）
    _ERROR_KINDS = {
        "DefinitionConflict": "conflict",
        "DefinitionNotFound": "not_found",
        "TransitionError": "transition",
        "DefinitionValidationError": "validation",
        "GateBlocked": "gate",
    }

    def __init__(self, store=None):
        self.store = store  # 装配实例=定义库；DSL 工厂实例 None（结构占位）
        super().__init__(
            id="tester",
            subscribe=[LIFECYCLE_STREAM],
            produce=[LIFECYCLE_STREAM],
            state={
                "received": 0,   # 承接的 run_tests 请求数
                "run": 0,        # 跑完套件的结果轮数（ok=True）
                "passed": 0,     # 全过轮数
                "failed": 0,     # 未全过轮数
                "rejected": 0,   # 拒绝（域错）轮数
            },
            fn=self._apply,
            label="测试器",
        )
        self.dsl_role = "测试角色"

    # ---- 批处理（engine 契约：返回 (new_state, out_events)） ----

    def _apply(self, state, events):
        new_state = dict(state)
        out = []
        for event in events:
            if event.cat != "Cmd" or event.kind != "run_tests":
                continue  # 本域只承接 run_tests 请求（拒绝/发布归各自体）
            new_state["received"] = int(new_state.get("received") or 0) + 1
            payload = dict(event.payload or {})
            def_id = str(payload.get("id") or "")
            operator = str((event.meta or {}).get("operator") or "")
            meta = {"source": "tester", "operator": operator, "request": event.id}
            result = self._run(def_id, payload, operator)
            out.append(new_event(
                "Evt",
                "test.result",
                def_id,
                result,
                meta,
                ts=event.ts,
            ))
            if result.get("ok"):
                new_state["run"] = int(new_state.get("run") or 0) + 1
                if (result.get("results") or {}).get("passed"):
                    new_state["passed"] = int(new_state.get("passed") or 0) + 1
                else:
                    new_state["failed"] = int(new_state.get("failed") or 0) + 1
            else:
                new_state["rejected"] = int(new_state.get("rejected") or 0) + 1
        return (new_state, out)

    # ---- 跑套件（只读）→ test.result 载荷 ----

    def _run(self, def_id, payload, operator):
        if self.store is None:
            return {
                "ok": False, "id": def_id,
                "error": "测试器未装配定义库（DSL 编译实例为结构占位；"
                         "run_tests 请求由装配侧测试器承接）",
                "error_kind": "validation",
            }
        try:
            results = self.store.run_test_suites(
                def_id, payload.get("suites"), operator=operator)
        except DefinitionError as exc:
            return {
                "ok": False, "id": def_id,
                "error": "%s: %s" % (type(exc).__name__, exc),
                "error_kind": self._ERROR_KINDS.get(type(exc).__name__, "error"),
            }
        return {"ok": True, "id": def_id, "results": results}
