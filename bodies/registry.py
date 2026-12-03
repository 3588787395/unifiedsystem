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
  迁移脚本写入（9）  write_migration       write_migration(id, from, to, steps,
                                                operator)（任务 9 P1-9 迁移向导）
  审查动作（11）     review                review_definition(id, decision,
                                                comment, assignee, operator)
                                                （任务 11 11.2 P1-11 审查：
                                                批准/拒绝/要求修改/指派四决策
                                                落记录留痕，doc D §3.10:185）

契约：engine.Body 批处理（fn(state, events) -> (new_state, out_events)），
pump 安全（正常泵帧期间 sys.lifecycle 恒空，请求由 System.lifecycle_action
持锁同步排空，任务 4.5）。产出事件 definition.changed；域错误（乐观锁冲突/
非法跳转/校验失败）不抛出，改为 ok=False 变更事件——拒绝同样审计留痕
（任务 4.3），HTTP 层据此映射 409/404/400。

旁路禁令（任务 4.5）：definitions/ 无第二写者——本类全部落盘经
DefinitionStore；HTTP 层不经本类直通 store 写方法。
"""

from __future__ import annotations

from config.definition_store import (
    DefinitionError,
    DefinitionValidationError,
    SEMVER_RE,
)
from config.graph import LIFECYCLE_STREAM
from config.migration import validate_steps  # 任务 9（P1-9）：steps 词汇表校验（纯函数）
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
        self.dsl_role = "注册角色"  # 任务 12.7（③a）：DSL role 字面值（doc C §9:340）

    # ---- 批处理（engine 契约：返回 (new_state, out_events)） ----

    def _apply(self, state, events):
        new_state = dict(state)
        out = []
        for event in events:
            if event.cat == "Evt" and event.kind == "test.result":
                # 任务 10（P1-10 测试面板）：测试器结果事件承接写回（10.2）。
                # tester 体跑完只读套件产出 test.result（meta.request 同源请求
                # id）；registry 唯一经手 definitions/ 写回（apply_test_results
                # ＋tests/results-*.json 双写），产出 definition.changed（请求-
                # 结果经 meta.request 关联，同 Cmd 分支口径）。
                payload = dict(event.payload or {})
                meta = dict(event.meta or {})
                operator = str(meta.get("operator") or "")
                request_id = str(meta.get("request") or "")
                change = self._apply_test_result(payload, operator)
                out.append(new_event(
                    "Evt",
                    "definition.changed",
                    str(change.get("id") or ""),
                    change,
                    {"source": "registry", "operator": operator, "request": request_id},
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
                continue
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

    def _review(self, payload, operator):
        """审查动作（任务 11 11.2 / doc D §3.10:185）：四决策经生命周期落记录。

        批准/拒绝/要求修改/指派（REVIEW_DECISIONS；assign 必带 assignee）→
        DefinitionStore.review_definition（definitions/ 唯一写者口径不破）：
        review/reviews 留痕＋rev+1＋CHANGELOG/版本层全量快照；产出事件
        definition.changed（同源先例）→ 定义浏览器体镜像（11.1）＋审计体留痕。
        """
        return self._attempt(
            "review", payload.get("id"),
            lambda: self.store.review_definition(
                str(payload.get("id") or ""), payload.get("decision"),
                comment=str(payload.get("comment") or ""),
                assignee=payload.get("assignee"), operator=operator),
        )

    def _apply_test_result(self, payload, operator):
        """任务 10（P1-10 测试面板）：测试结果写回（10.2，_apply Evt 分支）。

        tester 体 test.result 载荷 {ok, id, results?, error?, error_kind?}：
        ok=False（测试器拒绝：状态守卫/未知套件/未装配定义库）→ 不触碰定义库，
        错误经 definition.changed(ok=False) 留痕（409/400 口径不变）；
        ok=True → apply_test_results（tests/results-*.json＋results.json 双写＋
        记录 testResults 回写＋状态推进）。套件失败不改 ok——写回成功即
        change.ok=True，testResults.passed 承载发布门禁（GateBody 4.2）。
        """
        def_id = str(payload.get("id") or "")
        if not payload.get("ok"):
            return {
                "change": "run_tests",
                "ok": False,
                "id": def_id,
                "error": str(payload.get("error") or "测试器拒绝 run_tests"),
                "error_kind": str(payload.get("error_kind") or "validation"),
            }
        return self._attempt(
            "run_tests", def_id,
            lambda: self.store.apply_test_results(
                def_id, payload.get("results") or {}, operator=operator),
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

    def _write_migration(self, payload, operator):
        """任务 9（P1-9 迁移向导）：迁移脚本写入（A19 可回放可测试可审计）。

        载荷 {id, from, to, steps}：from 须等于记录现行 version（向导绑定现行
        记录，防漂移脚本）、to 语义化且 ≠ from、steps 过词汇表校验
        （config/migration.validate_steps，UI 实时标红同源）；落盘经
        DefinitionStore.write_migration（definitions/ 唯一写者口径不破）。
        """
        def_id = str(payload.get("id") or "")
        from_version = str(payload.get("from") or "")
        to_version = str(payload.get("to") or "")
        steps = payload.get("steps")
        current = ""  # 记录现行版本（错误回显用；读入后填充）
        change = "write_migration"
        try:
            record = self.store.get(def_id)  # DefinitionNotFound → not_found(404)
            current = str(record.get("version") or "")
            if not from_version:
                raise DefinitionValidationError("write_migration 需要 from（记录现行版本）")
            if from_version != current:
                raise DefinitionValidationError(
                    "from 版本 %r 与记录现行版本 %r 不符（向导绑定现行记录，防漂移脚本）"
                    % (from_version, current))
            if not SEMVER_RE.match(to_version):
                raise DefinitionValidationError(
                    "to 必须语义化（^\\d+\\.\\d+\\.\\d+$）：%r" % (to_version,))
            if to_version == from_version:
                raise DefinitionValidationError("to 与 from 相同：%r" % (to_version,))
            errors = validate_steps(steps)
            if errors:
                raise DefinitionValidationError(
                    "迁移脚本未过词汇表校验：%s" % errors[0])
            script = self.store.write_migration(
                def_id, from_version, to_version, steps=steps, operator=operator)
        except DefinitionError as exc:
            return {
                "change": change,
                "ok": False,
                "id": def_id,
                "version": current,
                "error": "%s: %s" % (type(exc).__name__, exc),
                "error_kind": self._ERROR_KINDS.get(type(exc).__name__, "error"),
            }
        return {
            "change": change,
            "ok": True,
            "id": def_id,
            "version": to_version,
            "result": {
                "from": from_version,
                "to": to_version,
                "steps": len(steps),
                "migration": "%s__%s.json" % (from_version, to_version),
                "writtenAt": script.get("writtenAt"),
                "operator": script.get("operator", operator),
            },
        }

    def _deletion_check(self, payload, operator):
        """任务 20（P2-21 删除检验，doc C §5.1:201/§7.4:320）：删 X→其余
        仍生成/测试→恢复——无回归门。

        载荷 {id}：DefinitionStore.run_deletion_check 真删真恢复（store 级
        直调 delete_definition/restore_definition，CHANGELOG/版本层审计；
        管道级零伪事件——本 Cmd 即唯一请求，产出 definition.changed 承报告）。
        状态约定镜像 /test（run_tests 两段式）：检验完成（删+恢复闭合）即
        ok=True 200，回归与否在报告 result.passed 体内；X 缺失/已归档沿
        delete 口径 404/409；恢复失败（检验未闭合）ok=False error 详因。
        """
        def_id = str(payload.get("id") or "")
        try:
            report = self.store.run_deletion_check(def_id, operator=operator)
        except DefinitionError as exc:
            return {
                "change": "deletion_check",
                "ok": False,
                "id": def_id,
                "error": "%s: %s" % (type(exc).__name__, exc),
                "error_kind": self._ERROR_KINDS.get(type(exc).__name__, "error"),
            }
        except Exception as exc:  # 基础层异常（非域错）同样拒绝留痕（finally 已恢复 X）
            return {
                "change": "deletion_check",
                "ok": False,
                "id": def_id,
                "error": "%s: %s" % (type(exc).__name__, exc),
                "error_kind": "error",
            }
        response = {
            "change": "deletion_check",
            "ok": bool(report.get("deleted") and report.get("restored")),
            "id": str(report.get("id") or def_id),
            "version": str(report.get("version") or ""),
            "status": str(report.get("status") or ""),
            "rev": int(report.get("rev") or 0),
            "result": report,
        }
        if not response["ok"]:
            response["error"] = str(
                report.get("error") or "删除检验未闭合（删除或恢复未成功）")
            response["error_kind"] = "error"
        return response

    def _rollback(self, payload, operator):
        """v3-7 任务 5（P5/H13）定义回滚（doc D:196-196 选目标版本→回滚）。

        载荷 {id, version}：DefinitionStore.rollback_definition（发布层快照
        releases/<version>.json 回退——定义/版本回退、归 Generated、产物待
        regenerate 重锁）。落盘经 definitions/ 唯一写者；本 Cmd 即审计
        kind=rollback 一行（判据 3 恰两条之一；REST 层成功即自动接续
        regenerate）。
        """
        return self._attempt(
            "rollback", payload.get("id"),
            lambda: self.store.rollback_definition(
                str(payload.get("id") or ""), str(payload.get("version") or ""),
                operator=operator),
        )

    def _regenerate(self, payload, operator):
        """v3-7 任务 5（P5/H13）回滚末尾自动重新生成（doc D:197）。

        载荷 {id, targets?}：DefinitionStore.generate_artifacts（既有生成
        管线——逐目标确定性摘要重锁 artifacts，产物哈希更新＝判据 3 断言）。
        回滚后 status=Generated（generate 守卫允许），本 Cmd 即审计
        kind=regenerate 一行（与 rollback 恰两条，判据 3）。
        """
        return self._attempt(
            "regenerate", payload.get("id"),
            lambda: self.store.generate_artifacts(
                str(payload.get("id") or ""), payload.get("targets"),
                operator=operator),
        )

    _HANDLERS = {
        "create_definition": _create,
        "patch_definition": _update,
        "archive_definition": _delete,
        "restore_definition": _restore,
        "validate": _validate,
        # run_tests 不在 Cmd 处理器表：任务 10 两段式——Cmd 由 tester 体承接
        # （只读跑八层套件 → test.result Evt），本体 Evt 分支写回（10.2）。
        "generate": _generate,
        "migrate_designs": _migrate,
        "publish_design": _publish_design,
        "rollback_design": _rollback_design,
        "write_migration": _write_migration,
        # 任务 11（P1-11 审查）：审查动作四决策（doc D §3.10:185）——
        # 批准/拒绝/要求修改/指派；落记录留痕不改六态（批准≠发布）。
        "review": _review,
        # 任务 20（P2-21 删除检验）：真删真恢复无回归门（doc C §5.1:201）。
        "deletion_check": _deletion_check,
        # 任务 5（v3-7 P5/H13 发布向导）：定义回滚＋自动重新生成（doc
        # D:196-197；审计恰 rollback＋regenerate 两条留痕，判据 3）。
        "rollback": _rollback,
        "regenerate": _regenerate,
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
