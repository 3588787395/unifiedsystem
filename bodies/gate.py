# -*- coding: utf-8 -*-
"""任务 4（P0-6 生命周期）：GateBody——发布四门禁（任务 4.2 / doc C §7）。

订阅内部生命周期流 sys.lifecycle 的发布请求（publish），按四门禁裁定：

  ① semver 校验：定义版本必须语义化（^\\d+\\.\\d+\\.\\d+$）；
  ② 破坏性变更检测：流契约（contract.signature inputs/outputs）/ state
     schema / modules.timers 定时变更（doc C §7.3，RegistryBody 在 update 时
     对比上次发布基线计算风险标记）→ 强制主版本提升 + 迁移脚本存在
     （migrations/ 迁移层），否则阻断；
  ③ 生成一致性：产物已锁定（record.artifacts，generate 时 sha256 锁定），
     按锁定图定义确定性重生成并比对 sha256，不一致即阻断；
  ④ 测试门禁：测试结果已回写（doc C §5.2:206，record.testResults）且全
     通过、状态 Tested。

通过 → DefinitionStore.publish_definition 落发布清单（发布层
releases/<version>.json）+ 状态 Published；阻断 → gate.result
decision=block（HTTP 409，审计留痕），发布库不落盘。发布前置：状态机
仅 Tested 可发布（非法跳转拒绝，任务 4.3）。

产出事件 gate.result（decision: pass|block，附 checks 结论）。
"""

from __future__ import annotations

from config.definition_store import (
    DefinitionError,
    SEMVER_RE,
)
from config.graph import LIFECYCLE_STREAM
from engine.body import Body
from engine.envelope import new_event


def _major(version) -> int:
    return int(str(version).split(".")[0])


class GateBody(Body):
    """发布门禁体：publish 请求 → 四门禁 → 通过落发布 / 阻断留痕。"""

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
            id="gate",
            subscribe=[LIFECYCLE_STREAM],
            produce=[LIFECYCLE_STREAM],
            state={
                "received": 0,    # 收到的发布请求数
                "decisions": 0,   # 裁定总数
                "passed": 0,      # 放行数
                "blocked": 0,     # 阻断数
                "last": None,     # 最近一次裁定摘要
            },
            fn=self._apply,
            label="发布门禁体",
        )
        self.dsl_role = "控制角色"  # 任务 12.7（③a）：DSL role 字面值（doc C §9:344）

    # ---- 批处理（engine 契约：返回 (new_state, out_events)） ----

    def _apply(self, state, events):
        new_state = dict(state)
        out = []
        for event in events:
            if event.cat != "Cmd" or event.kind != "publish":
                continue
            new_state["received"] = int(new_state.get("received") or 0) + 1
            payload = dict(event.payload or {})
            operator = str((event.meta or {}).get("operator") or "")
            decision, result = self._decide(payload, operator)
            new_state["decisions"] = int(new_state.get("decisions") or 0) + 1
            if decision == "pass":
                new_state["passed"] = int(new_state.get("passed") or 0) + 1
            else:
                new_state["blocked"] = int(new_state.get("blocked") or 0) + 1
            new_state["last"] = {
                "id": result.get("id") or "",
                "decision": decision,
                "version": result.get("version") or "",
                "ts": float(event.ts or 0.0),
            }
            out.append(new_event(
                "Evt",
                "gate.result",
                str(payload.get("id") or ""),
                result,
                {"source": "gate", "operator": operator, "request": event.id},
                ts=event.ts,
            ))
        return (new_state, out)

    # ---- 裁定（四门禁） ----

    def _decide(self, payload, operator):
        """publish 载荷 → (decision, gate.result 载荷)。"""
        try:
            context, checks = self._run_checks(payload)
        except DefinitionError as exc:
            return ("block", {
                "decision": "block",
                "ok": False,
                "id": str(payload.get("id") or ""),
                "checks": [{"name": "context", "passed": False, "detail": str(exc)}],
                "reasons": ["%s: %s" % (type(exc).__name__, exc)],
                "error_kind": self._ERROR_KINDS.get(type(exc).__name__, "error"),
            })
        except Exception as exc:  # 门禁上下文异常不吞：记为阻断（审计留痕）
            return ("block", {
                "decision": "block",
                "ok": False,
                "id": str(payload.get("id") or ""),
                "checks": [{"name": "context", "passed": False,
                            "detail": "%s: %s" % (type(exc).__name__, exc)}],
                "reasons": ["%s: %s" % (type(exc).__name__, exc)],
                "error_kind": "error",
            })
        record = context["record"]
        reasons = [check["detail"] for check in checks if not check["passed"]]
        if reasons:
            return ("block", {
                "decision": "block",
                "ok": False,
                "id": record.get("id") or "",
                "version": record.get("version") or "",
                "checks": checks,
                "reasons": reasons,
                "error_kind": "gate",
            })
        published = self.store.publish_definition(
            record.get("id") or "",
            dict(payload.get("releaseMeta") or {}),
            operator=operator,
            checks=checks,
        )
        return ("pass", {
            "decision": "pass",
            "ok": True,
            "id": published.get("id") or "",
            "version": published.get("version") or "",
            "checks": checks,
            "record": published,
        })

    def _run_checks(self, payload):
        """四门禁材料收集与裁定 → (gate_context, checks)。

        任一门禁不通过即整体阻断（reasons 汇总 detail）；全部通过才落发布。
        """
        def_id = str(payload.get("id") or "")
        context = self.store.gate_context(def_id)  # 定义不存在 → DefinitionError
        record = context["record"]
        checks = []

        # 前置：六态机——仅 Tested 可发布（非法跳转拒绝，任务 4.3）
        status = record.get("status") or ""
        checks.append({
            "name": "transition",
            "passed": status == "Tested",
            "detail": ("状态 Tested 可发布" if status == "Tested"
                       else "publish 仅允许 Tested（当前 %s，非法跳转拒绝，任务 4.3）" % status),
        })

        # 门禁①：semver 校验（任务 4.2）
        version = str(record.get("version") or "")
        semver_ok = bool(SEMVER_RE.match(version))
        checks.append({
            "name": "semver",
            "passed": semver_ok,
            "detail": ("版本语义化：%s" % version) if semver_ok
            else "版本必须语义化（^\\d+\\.\\d+\\.\\d+$，任务 4.2 门禁①）：%r" % (version,),
        })

        # 门禁②：破坏性变更 → 强制主版本 + 迁移脚本（任务 4.2 / doc C §7.3）
        breaking = context.get("breaking") or []
        last_release = context.get("lastRelease") or {}
        last_version = str(last_release.get("version") or "")
        if breaking:
            kinds = "/".join(sorted({str(flag.get("kind") or "?") for flag in breaking}))
            major_ok = (not last_version) or _major(version) > _major(last_version)
            migration_ok = self.store.has_migration(def_id, version)
            passed = bool(major_ok and migration_ok)
            detail = (
                "破坏性变更（%s，任务 4.2 门禁②）：主版本%s、迁移脚本%s（上次发布 %s → 本次 %s）"
                % (kinds,
                   "已提升" if major_ok else "未提升（须 major > %s）" % _major(last_version),
                   "已存在" if migration_ok else "缺失（migrations/ 迁移层）",
                   last_version or "无", version)
            )
            checks.append({"name": "breaking", "passed": passed, "detail": detail})
        else:
            checks.append({
                "name": "breaking",
                "passed": True,
                "detail": "无破坏性变更标记（流契约/state schema/定时均未变）",
            })

        # 门禁③：生成一致性（锁定产物 sha256 重生成比对，任务 4.2）
        artifacts = record.get("artifacts") or {}
        locked = artifacts.get("targets") or {}
        if not locked:
            checks.append({
                "name": "artifacts",
                "passed": False,
                "detail": "产物未锁定（须先 generate 锁定 sha256，任务 4.2 门禁③）",
            })
        else:
            regen_ok, detail = self._regenerate_matches(record, locked)
            checks.append({"name": "artifacts", "passed": regen_ok, "detail": detail})

        # 门禁④：测试门禁（结果回写 + 全通过，任务 4.2 / doc C §5.2:206）
        test_results = record.get("testResults")
        tests_ok = isinstance(test_results, dict) and bool(test_results.get("passed"))
        checks.append({
            "name": "tests",
            "passed": tests_ok,
            "detail": ("测试结果已回写且全通过（%s 套件）"
                       % "/".join((test_results or {}).get("suitesRun") or []))
            if tests_ok else
            "测试门禁未过：testResults 未回写或未全通过（doc C §5.2:206 回写要求）",
        })
        return context, checks

    @staticmethod
    def _regenerate_matches(record, locked):
        """按锁定图定义确定性重生成各目标并比对 sha256（生成一致性）。"""
        from config.generate import generate_artifact  # 惰性导入（GeneratorBody 属任务 12）
        definition = record.get("definition") or {}
        graph = definition.get("graph")
        if not isinstance(graph, dict) or not graph:
            return (False, "锁定产物无对应 graph（生成一致性无法复核，任务 4.2 门禁③）")
        for target in sorted(locked):
            try:
                artifact = generate_artifact(graph, str(target))
            except Exception as exc:
                return (False, "目标 %s 重生成失败：%s: %s" % (target, type(exc).__name__, exc))
            locked_sha = str((locked.get(target) or {}).get("sha256") or "")
            regen_sha = str(artifact.get("sha256") or "")
            if locked_sha != regen_sha:
                return (False, "目标 %s 摘要不一致（锁定 %s ≠ 重生成 %s，任务 4.2 门禁③）"
                        % (target, locked_sha, regen_sha))
        return (True, "锁定产物 %d 目标重生成摘要一致（%s）"
                % (len(locked), "/".join(sorted(locked))))
