# -*- coding: utf-8 -*-
"""任务 4（P0-6 生命周期）：RegistryBody——定义库（definitions/）唯一写者体。

订阅内部生命周期流 sys.lifecycle，承接链路表（任务 4.5 / doc C §4.1）中的
定义库请求并调用 DefinitionStore（config/definition_store.py，定义库唯一
落盘实现）；发布请求（publish）归 GateBody：

  UI 动作            事件 kind             体函数 → store 方法（doc C §4.1 名）
  新建定义           create_definition     createDefinition(def)
  画布/检查器修改    patch_definition      updateDefinition(id, patch, expectedVersion)
  删除/归档          archive_definition    deleteDefinition(id, expectedVersion)（软删除先归档）
  恢复（扩展）       restore_definition    restoreDefinition(id, expectedVersion)
  校验请求           validate              validateDefinition(id)
  测试请求           run_tests             testDefinition(id, suites)
  生成请求           generate              generateArtifacts(id, targets)
  设计迁移（4.6）    migrate_designs       migrate_legacy_designs(legacyDir)
  设计发布（4.6）    publish_design        publish_design(dsl, note, operator)
  设计回滚（4.6）    rollback_design       rollback_design(version)

契约：engine.Body 批处理（fn(state, events) -> (new_state, out_events)），
pump 安全（正常泵帧期间 sys.lifecycle 恒空，请求由 System.lifecycle_action
持锁同步排空，任务 4.5）。产出事件 definition.changed；域错误（乐观锁冲突/
非法跳转/校验失败）不抛出，改为 ok=False 变更事件——拒绝同样审计留痕
（任务 4.3），HTTP 层据此映射 409/404/400。

旁路禁令（任务 4.5）：definitions/ 无第二写者——本类全部落盘经
DefinitionStore；HTTP 层不经本类直通 store 写方法。
"""

from __future__ import annotations

from config.definition_store import DefinitionError
from config.graph import LIFECYCLE_STREAM
from engine.body import Body
from engine.envelope import new_event


class RegistryBody(Body):
    """定义库注册体：sys.lifecycle 请求 → DefinitionStore 七函数 → 变更事件。"""

    # 域异常 → error_kind（run.py _LIFECYCLE_STATUS 据此映射 HTTP 状态）
    _ERROR_KINDS = {
        "DefinitionConflict": "conflict",
        "DefinitionNotFound": "not_found",
        "TransitionError": "transition",
        "DefinitionValidationError": "validation",
        "GateBlocked": "gate",
    }

    def __init__(self, store):
        self.store = store
        super().__init__(
            id="registry",
            subscribe=[LIFECYCLE_STREAM],
            produce=[LIFECYCLE_STREAM],
            state={
                "received": 0,       # 处理过的请求数
                "mutations": 0,      # 成功变更数
                "index": {},         # 定义库索引摘要（最近一次成功变更后）
                "last_change": None, # 最近一次成功变更摘要
            },
            fn=self._apply,
            label="定义注册体",
        )

    # ---- 批处理（engine 契约：返回 (new_state, out_events)） ----

    def _apply(self, state, events):
        new_state = dict(state)
        out = []
        for event in events:
            if event.cat != "Cmd":
                continue
            handler = self._HANDLERS.get(event.kind)
            if handler is None:
                continue  # publish 归 GateBody；其余非本域 kind 忽略
            new_state["received"] = int(new_state.get("received") or 0) + 1
            payload = dict(event.payload or {})
            operator = str((event.meta or {}).get("operator") or "")
            change = handler(self, payload, operator)
            out.append(new_event(
                "Evt",
                "definition.changed",
                str(change.get("id") or ""),
                change,
                {"source": "registry", "operator": operator, "request": event.id},
                ts=event.ts,
            ))
            if change.get("ok"):
                new_state["mutations"] = int(new_state.get("mutations") or 0) + 1
                new_state["index"] = self.store.read_index()
                new_state["last_change"] = {
                    "id": change.get("id") or "",
                    "change": change.get("change") or "",
                    "version": change.get("version") or "",
                    "ts": float(event.ts or 0.0),
                }
        return (new_state, out)

    # ---- 处理器（payload → definition.changed 载荷） ----

    def _create(self, payload, operator):
        return self._attempt(
            "create_definition", None,
            lambda: self.store.create_definition(
                payload.get("definition") or {}, operator=operator),
        )

    def _update(self, payload, operator):
        return self._attempt(
            "patch_definition", payload.get("id"),
            lambda: self.store.update_definition(
                str(payload.get("id") or ""), payload.get("patch") or {},
                payload.get("expectedVersion"), operator=operator),
        )

    def _delete(self, payload, operator):
        return self._attempt(
            "archive_definition", payload.get("id"),
            lambda: self.store.delete_definition(
                str(payload.get("id") or ""), payload.get("expectedVersion"),
                operator=operator),
        )

    def _restore(self, payload, operator):
        return self._attempt(
            "restore_definition", payload.get("id"),
            lambda: self.store.restore_definition(
                str(payload.get("id") or ""), payload.get("expectedVersion"),
                operator=operator),
        )

    def _validate(self, payload, operator):
        return self._attempt(
            "validate", payload.get("id"),
            lambda: self.store.validate_definition(
                str(payload.get("id") or ""), operator=operator),
        )

    def _test(self, payload, operator):
        return self._attempt(
            "run_tests", payload.get("id"),
            lambda: self.store.test_definition(
                str(payload.get("id") or ""), payload.get("suites"),
                operator=operator),
        )

    def _generate(self, payload, operator):
        return self._attempt(
            "generate", payload.get("id"),
            lambda: self.store.generate_artifacts(
                str(payload.get("id") or ""), payload.get("targets"),
                operator=operator),
        )

    def _migrate(self, payload, operator):
        try:
            migrated = self.store.migrate_legacy_designs(
                str(payload.get("legacyDir") or ""),
                operator=operator or "system",
            )
        except DefinitionError as exc:
            return {
                "change": "migrate_designs",
                "ok": False,
                "id": "",
                "error": "%s: %s" % (type(exc).__name__, exc),
                "error_kind": self._ERROR_KINDS.get(type(exc).__name__, "error"),
            }
        return {
            "change": "migrate_designs",
            "ok": True,
            "id": "",
            "version": "",
            "result": migrated,
        }

    def _publish_design(self, payload, operator):
        """设计发布收口（4.6）：definitions/ 唯一写者口径——设计版本写入同经
        sys.lifecycle（审计留痕），落盘走 DefinitionStore.publish_design。"""
        try:
            manifest = self.store.publish_design(
                payload.get("dsl") or {},
                note=str(payload.get("note") or ""),
                operator=operator,
            )
        except DefinitionError as exc:
            return {
                "change": "publish_design",
                "ok": False,
                "id": "",
                "error": "%s: %s" % (type(exc).__name__, exc),
                "error_kind": self._ERROR_KINDS.get(type(exc).__name__, "error"),
            }
        return {
            "change": "publish_design",
            "ok": True,
            "id": str(manifest.get("id") or ""),
            "version": str(manifest.get("version") or ""),
            "result": manifest,
        }

    def _rollback_design(self, payload, operator):
        """设计回滚（4.6）：检出历史设计版本 → {"dsl", "manifest"}（digest 校验）。"""
        version = str(payload.get("version") or "")
        try:
            checkout = self.store.rollback_design(version)
        except DefinitionError as exc:
            return {
                "change": "rollback_design",
                "ok": False,
                "id": "",
                "version": version,
                "error": "%s: %s" % (type(exc).__name__, exc),
                "error_kind": self._ERROR_KINDS.get(type(exc).__name__, "error"),
            }
        return {
            "change": "rollback_design",
            "ok": True,
            "id": "",
            "version": version,
            "result": checkout,
        }

    _HANDLERS = {
        "create_definition": _create,
        "patch_definition": _update,
        "archive_definition": _delete,
        "restore_definition": _restore,
        "validate": _validate,
        "run_tests": _test,
        "generate": _generate,
        "migrate_designs": _migrate,
        "publish_design": _publish_design,
        "rollback_design": _rollback_design,
    }

    # ---- 结果/拒绝封装（拒绝留痕进审计流，任务 4.3） ----

    def _attempt(self, change, def_id, action):
        try:
            record = action()
        except DefinitionError as exc:
            return {
                "change": change,
                "ok": False,
                "id": str(def_id or ""),
                "error": "%s: %s" % (type(exc).__name__, exc),
                "error_kind": self._ERROR_KINDS.get(type(exc).__name__, "error"),
            }
        except Exception as exc:  # 图编译/生成等基础层异常（非域错）同样拒绝留痕
            return {
                "change": change,
                "ok": False,
                "id": str(def_id or ""),
                "error": "%s: %s" % (type(exc).__name__, exc),
                "error_kind": "error",
            }
        return {
            "change": change,
            "ok": True,
            "id": record.get("id") or str(def_id or ""),
            "version": record.get("version") or "",
            "status": record.get("status") or "",
            "rev": record.get("rev"),
            "record": record,
        }
