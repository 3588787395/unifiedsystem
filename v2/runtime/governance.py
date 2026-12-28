"""R114 治理/免疫/验收闭环：AI 白名单、逃生口复审、五层互锁、运行期访问守卫、验收台账。"""
from __future__ import annotations

import ast
import hashlib
import hmac
import json
import re
import types
from typing import Any, Callable, Iterable

from ..core.six_slot import SixSlotState, StateOwnershipError


class PolicyViolation(PermissionError):
    pass


# ---------- AI 动作白名单 / 禁自由文本编辑代码 ----------
class AIWhitelist:
    """AI 只能调用白名单工作台工具；直接写产物/改注册表/绕发布/改引擎/自由文本改代码全部拦截。"""
    ALLOWED = frozenset({"workbench.state", "workbench.designer_dispatch", "workbench.validate", "workbench.test_body",
                         "workbench.definition_tests", "workbench.publish_request", "workbench.rollback_request",
                         "workbench.audit_state", "workbench.control", "test.runner", "config.form_submit"})
    DENIED_ACTIONS = {
        "code_edit": "AI 禁止自由文本编辑代码",
        "write_product": "AI 禁止直接写产物 .generated.py/.txt",
        "mutate_registry": "AI 禁止直接改注册表内部结构",
        "bypass_publish": "AI 禁止绕过校验/发布门禁",
        "edit_engine": "AI 禁止修改冻结引擎核心",
        "edit_docs": "AI 禁止修改 docs/*.txt 唯一事实源",
        "edit_checklist": "AI 禁止修改唯一219条清单或.bak",
        "edit_tests": "AI 禁止直接修改测试断言/模板 Resource",
        "edit_assertions": "AI 禁止直接修改测试断言",
    }

    def __init__(self) -> None:
        self.log: list[dict[str, Any]] = []

    def check(self, tool: str, action: str | None = None) -> dict[str, Any]:
        if action in self.DENIED_ACTIONS:
            rec = {"ok": False, "tool": tool, "action": action, "reason": self.DENIED_ACTIONS[action], "code": "AI-DENY-ACTION"}
        elif tool not in self.ALLOWED:
            rec = {"ok": False, "tool": tool, "action": action, "reason": f"工具不在白名单: {tool}", "code": "AI-DENY-TOOL"}
        else:
            rec = {"ok": True, "tool": tool, "action": action, "reason": "whitelisted"}
        self.log.append(rec)
        return rec

    @staticmethod
    def guard_code_edit(path: str, payload: Any) -> None:
        """任何把源代码文本作为自由输入写入 .py 的路径都拒绝。"""
        if str(path).endswith(".py") and isinstance(payload, str) and ("def " in payload or "import " in payload):
            raise PolicyViolation("AI 禁止自由文本编辑代码；只能经白名单配置/工作台 API")
        if "v2/artifacts/" in str(path).replace("\\", "/"):
            raise PolicyViolation("AI 禁止直接写生成产物")
        _p = str(path).replace("\\", "/")
        if (_p.endswith("tests.json") or "/tests/definition_tests" in _p or "/resources/assertions" in _p):
            raise PolicyViolation("AI 禁止直接修改模板 Resource/测试断言；断言与定义须走人工审批测试资源")


# ---------- 逃生口审批：必须写清为什么不能参数化 + 定期复审 ----------
class EscapeHatchRegistry:
    def __init__(self, *, min_reason_chars: int = 20) -> None:
        self.min_reason_chars = int(min_reason_chars)
        self.records: dict[str, dict[str, Any]] = {}

    def register(self, item_id: str, *, author: str, approvers: Iterable[str], why_not_parameterizable: str,
                 review_due: float, created_at: float = 0.0, target_path: str = "") -> dict[str, Any]:
        reason = str(why_not_parameterizable or "").strip()
        if len(reason) < self.min_reason_chars:
            raise PolicyViolation("逃生口审批必须写明“为什么不能参数化”（>=20字）")
        apps = list(dict.fromkeys(str(a) for a in approvers if a))
        if len([a for a in apps if a != author]) < 2:
            raise PolicyViolation("逃生口审批需至少2名互异非作者人类审批")
        if float(review_due) <= float(created_at):
            raise PolicyViolation("逃生口必须设置未来复审日期")
        rec = {"item_id": item_id, "author": author, "approvers": apps, "why_not_parameterizable": reason,
               "created_at": float(created_at), "review_due": float(review_due), "target_path": target_path,
               "status": "approved", "reviews": []}
        self.records[str(item_id)] = rec
        return rec

    def review(self, item_id: str, now: float, *, parameterizable: bool = False, parameterized_to: str | None = None) -> dict[str, Any]:
        rec = self.records.get(str(item_id))
        if rec is None:
            return {"ok": False, "code": "ESCAPE-NOT-FOUND"}
        rec["reviews"].append({"now": float(now), "parameterizable": bool(parameterizable), "parameterized_to": parameterized_to})
        if parameterizable:
            rec["status"] = "return_to_pipeline"
            rec["parameterized_to"] = parameterized_to
            return {"ok": True, "status": rec["status"], "action": "remove_escape_and_generate", "target": parameterized_to}
        if float(now) >= float(rec["review_due"]):
            rec["status"] = "expired"
            return {"ok": False, "status": "expired", "code": "ESCAPE-EXPIRED", "action": "renew_or_parameterize"}
        rec["status"] = "approved"
        return {"ok": True, "status": "approved"}

    def due(self, now: float) -> list[str]:
        return sorted(k for k, r in self.records.items() if r["status"] == "approved" and float(now) >= float(r["review_due"]))


class ConstantCoreEscapeValidator:
    """统一体侧收敛到常数核心+参数：能参数化却写死 → 判不对称拦截。"""
    @staticmethod
    def check(body: dict[str, Any], *, parameterizable_keys: Iterable[str] = ()) -> dict[str, Any]:
        hard = [k for k in parameterizable_keys if k in body and k not in (body.get("params") or {})]
        if hard and not body.get("params"):
            return {"ok": False, "problems": [f"可参数化却硬编码: {hard}"], "code": "ASYMMETRY-HARDCODED"}
        return {"ok": True, "problems": []}


# ---------- 五层互锁 L1–L5 + B1–B12 + R1–R12 ----------
class FiveLayerInterlock:
    def __init__(self) -> None:
        self.results: dict[str, dict[str, Any]] = {}
        self.symbols: dict[str, dict[str, str]] = {}
        self.secret = b"r114-local-symbol-signing-key"

    # L1 类型层：和类型、必填、线性、精化
    @staticmethod
    def check_l1(value: Any, schema: dict[str, Any]) -> dict[str, Any]:
        problems: list[str] = []
        typ = schema.get("type")
        if schema.get("required") and value is None:
            problems.append("必填类型不能为 None")
        if "one_of" in schema:
            if not isinstance(value, dict) or value.get("tag") not in schema["one_of"]:
                problems.append(f"和类型 tag 非法: {value!r}")
        if typ == "int" and (not isinstance(value, int) or isinstance(value, bool)):
            problems.append("期望 int")
        if typ == "float" and not isinstance(value, (int, float)):
            problems.append("期望 float")
        if typ == "str" and not isinstance(value, str):
            problems.append("期望 str")
        if typ == "list" and not isinstance(value, list):
            problems.append("期望 list")
        if schema.get("linear"):
            # 线性类型：token 只能被消费一次（列表内元素不可复用）
            if typ == "list" and len(value) != len({id(x) if isinstance(x, (dict, list)) else x for x in value}):
                problems.append("线性类型重复复用")
        if "min" in schema and isinstance(value, (int, float)) and value < schema["min"]:
            problems.append(f"精化下界违反: {value} < {schema['min']}")
        if "max" in schema and isinstance(value, (int, float)) and value > schema["max"]:
            problems.append(f"精化上界违反: {value} > {schema['max']}")
        if "pattern" in schema and isinstance(value, str) and not re.match(schema["pattern"], value):
            problems.append(f"精化模式违反: {value!r}")
        return {"ok": not problems, "layer": "L1", "problems": problems}

    # L2 依赖白名单/符号表/签名验签
    def allow_dependencies(self, imports: Iterable[str], allowed: Iterable[str]) -> dict[str, Any]:
        bad = sorted(set(imports) - set(allowed))
        return {"ok": not bad, "layer": "L2", "forbidden_imports": bad}

    def register_symbol(self, name: str, module: str, signature: str) -> str:
        payload = f"{name}|{module}|{signature}".encode()
        sig = hmac.new(self.secret, payload, hashlib.sha256).hexdigest()
        self.symbols[name] = {"module": module, "signature": str(signature), "hmac": sig}
        return sig

    def verify_symbol(self, name: str, module: str, signature: str) -> dict[str, Any]:
        row = self.symbols.get(name)
        if not row:
            return {"ok": False, "layer": "L2", "problems": ["符号未登记"]}
        expect = hmac.new(self.secret, f"{name}|{module}|{signature}".encode(), hashlib.sha256).hexdigest()
        ok = hmac.compare_digest(expect, row["hmac"]) and row["module"] == module and row["signature"] == signature
        return {"ok": ok, "layer": "L2", "problems": [] if ok else ["符号签名/模块/签名不匹配"]}

    # L3 测试层
    def record_l3(self, pytest_ok: bool, passed: int, total: int, log: str = "") -> dict[str, Any]:
        ok = bool(pytest_ok) and total > 0 and passed == total
        self.results["L3"] = {"ok": ok, "layer": "L3", "passed": passed, "total": total, "log": log}
        return self.results["L3"]

    # L4 运行/链接层：篡改状态应被拒
    def record_l4(self, ok: bool, detail: str = "") -> dict[str, Any]:
        self.results["L4"] = {"ok": bool(ok), "layer": "L4", "detail": detail}
        return self.results["L4"]

    # L5 CI/人工审查层
    def record_l5(self, ci_results: dict[str, bool], human_diff_review: bool, risk_approved: bool) -> dict[str, Any]:
        need = {f"R{i}" for i in range(1, 13)}
        missing = sorted(need - set(ci_results))
        failed = sorted(k for k, v in ci_results.items() if not v)
        ok = not missing and not failed and bool(human_diff_review) and bool(risk_approved)
        self.results["L5"] = {"ok": ok, "layer": "L5", "missing": missing, "failed": failed,
                              "human_diff_review": bool(human_diff_review), "risk_approved": bool(risk_approved)}
        return self.results["L5"]

    def summary(self) -> dict[str, Any]:
        layers = ("L1", "L2", "L3", "L4", "L5")
        missing = [l for l in layers if l not in self.results]
        return {"ok": not missing and all(self.results[l]["ok"] for l in layers if l in self.results),
                "layers": {l: self.results.get(l, {"ok": False, "missing": True}) for l in layers}, "missing": missing}


class MetaBoundaryScanner:
    """B1–B12 互锁检测（静态扫描元统一体源码/生成物文本）。"""
    STREAM_BUSINESS = ("factor.", "pool.", "signal.", "order.", "account.", "position.", "market.", "exec.")
    RULES = {f"B{i}": f"B{i}" for i in range(1, 13)}

    def scan(self, source: str, *, operator_names: Iterable[str] = (), template_names: Iterable[str] = (),
             schema_names: Iterable[str] = (), business_rules: Iterable[str] = ()) -> dict[str, Any]:
        hits: list[dict[str, Any]] = []
        def hit(code: str, detail: str) -> None: hits.append({"code": code, "detail": detail})
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            return {"ok": False, "hits": [{"code": "B-PARSE", "detail": str(exc)}], "codes": ["B-PARSE"]}
        for stmt in tree.body:
            if isinstance(stmt, (ast.Assign, ast.AnnAssign)) and isinstance(stmt.value, (ast.Dict, ast.List, ast.Set)):
                hits.append({"code": "B7", "detail": "元层全局可变状态"})
        for node in ast.walk(tree):
            text = ast.get_source_segment(source, node) or ""
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                if node.name in set(operator_names): hit("B1", f"算子名进入元层: {node.name}")
                if node.name in set(template_names): hit("B2", f"模板名进入元层: {node.name}")
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                v = node.value
                if any(v == n or (len(n) > 2 and n in v) for n in schema_names):
                    # 元层允许 meta/terminal schema，不允许业务 schema
                    if not v.startswith(("meta.", "terminal.", "runtime.")):
                        hit("B3", f"schema 名进入元层: {v}")
                for st in self.STREAM_BUSINESS:
                    if st in v:
                        hit("B4", f"业务流名进入元层: {st}")
                if any(br and br in v for br in business_rules):
                    hit("B8", f"业务规则进入元层: {v[:40]}")
            if isinstance(node, ast.Compare):
                parts = [node.left] + list(node.comparators)
                if any(isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id in ("isinstance", "type") for x in parts) or "type(" in text:
                    if any(st in text for st in ("market", "factor", "pool", "signal", "order")):
                        hit("B5", f"类型分支含业务内容: {text[:60]}")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("isinstance", "type"):
                # 元层按类型分支只许协议字段检查；若分支字符串涉及业务体→B5
                if any(st in text for st in ("market", "factor", "pool", "signal", "order")):
                    hit("B5", f"类型分支含业务内容: {text[:60]}")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in ("loads", "load", "safe_load") and isinstance(node.func.value, ast.Name) and node.func.value.id in ("json", "yaml"):
                    hit("B6", f"元层内容解析: {node.func.value.id}.{node.func.attr}")
            if isinstance(node, ast.Global):
                hit("B7", "元层全局可变状态")
            if isinstance(node, ast.Attribute) and node.attr in ("bodies", "bus") and isinstance(node.value, ast.Name) and node.value.id == "engine":
                hit("B9", "元层运行时遍历引擎业务对象")
            if isinstance(node, ast.Attribute) and node.attr.startswith("_") and isinstance(node.value, ast.Name) and node.value.id == "engine":
                hit("B10", f"元层直调引擎内部: {node.attr}")
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if re.search(r"(?:^/|^[A-Za-z]:\\\\|/home/|/tmp/)", node.value):
                    hit("B11", f"硬编码路径: {node.value}")
            if isinstance(node, ast.Attribute) and node.attr in ("generated", "artifacts") and isinstance(node.value, ast.Name) and node.value.id in ("loader", "resolver"):
                hit("B12", "元层直读生成产物")
        codes = sorted({h["code"] for h in hits})
        return {"ok": not hits, "hits": hits, "codes": codes}


class ConstraintDensity:
    """约束密度 = 约束语句数 / LOC；元统一体要求 >= 1.0。"""
    @staticmethod
    def measure(source: str, *, min_density: float = 1.0) -> dict[str, Any]:
        lines = [l for l in source.splitlines() if l.strip() and not l.strip().startswith("#")]
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return {"ok": False, "density": 0.0, "loc": len(lines)}
        constraints = sum(1 for n in ast.walk(tree) if isinstance(n, (ast.If, ast.Assert, ast.Raise, ast.Try, ast.ExceptHandler, ast.IfExp)))
        density = constraints / max(1, len(lines))
        return {"ok": density >= min_density, "constraints": constraints, "loc": len(lines), "density": density, "min": min_density}


class ThreePrinciples:
    """协议三原则可执行检查：0.618 黄金比例面积比（容差）、三空间嵌套、统一体单一结构。"""
    GOLDEN = 0.618

    @classmethod
    def golden_area_ratio(cls, inner_area: float, outer_area: float, tolerance: float = 0.02) -> dict[str, Any]:
        if outer_area <= 0:
            return {"ok": False, "ratio": None, "problems": ["外面积必须 >0"]}
        ratio = float(inner_area) / float(outer_area)
        return {"ok": abs(ratio - cls.GOLDEN) <= tolerance, "ratio": ratio, "golden": cls.GOLDEN, "tolerance": tolerance}

    @staticmethod
    def three_space_nested(protocol: dict[str, Any], body: dict[str, Any], life: dict[str, Any]) -> dict[str, Any]:
        ok = bool(protocol.get("rules")) and bool(body.get("fields") or body.get("derivation")) and bool(life.get("checks"))
        return {"ok": ok, "spaces": ["protocol", "body", "life"], "problems": [] if ok else ["三空间嵌套不完整"]}


# ---------- 运行期访问守卫 / 免疫 ----------
class StateAccessGuard:
    """X1 状态只在 fn 内经引擎写回；外部只读，禁止外部直接改；X4 体不能主动触发快照。"""
    def __init__(self, state: SixSlotState, *, body_id: str) -> None:
        self._state = state.bind_owner(body_id)
        self._token = object()

    def read_for(self, actor: str) -> dict[str, Any]:
        self._state.require_owner(actor)
        return self._state.legacy_view()

    def external_write(self, actor: str, slot: str, key: str, value: Any) -> None:
        if actor != (self._state.owner_of() and f"engine:{self._state.owner_of()}"):
            raise StateOwnershipError("X1 禁止 fn 外直接写 state")
        self._state.bind_owner(str(self._state.owner_of()))
        self._state.raw_slot(slot)[key] = value

    def snapshot_by_body(self, actor: str) -> None:
        raise PolicyViolation("X4 快照只能由引擎指定时点触发，体侧无权触发")


def assert_event_return_only(fn: Callable[..., Any]) -> dict[str, Any]:
    """X2 事件只在 fn 返回时产出：fn 签名不得注入 bus/engine.publish 旁路。"""
    import inspect
    params = set(inspect.signature(fn).parameters)
    forbidden = params & {"bus", "publish", "streams", "timer_heap", "snapshot_store"}
    src = ""
    try:
        src = inspect.getsource(fn)
    except Exception:
        pass
    bypass = bool(re.search(r"engine\.(?:publish|bus|dispatch|snapshot)\s*\(", src))
    return {"ok": not forbidden and not bypass, "forbidden_params": sorted(forbidden), "bus_bypass_call": bypass}


def classify_danger_signal(event: dict[str, Any]) -> dict[str, Any]:
    """运行期危险信号分类/熔断/隔离（只对显式危险模式，不伪造）。"""
    kind = str(event.get("kind") or "")
    payload = event.get("payload") or {}
    reasons = []
    if kind in ("FaultInjected", "TamperDetected", "OwnershipViolation"):
        reasons.append(kind)
    if payload.get("foreign_state_access") or payload.get("direct_io"):
        reasons.append("boundary_violation")
    if int(payload.get("error_count") or 0) >= int(payload.get("threshold") or 999999):
        reasons.append("error_threshold")
    level = "critical" if len(reasons) >= 2 else ("danger" if reasons else "normal")
    action = "isolate" if level == "critical" else ("degrade" if level == "danger" else "pass")
    return {"level": level, "reasons": reasons, "action": action}


class RuntimeBoundarySupervisor:
    """身份令牌 + 危险信号分类 + 熔断/降级/隔离，全部留审计链。"""
    def __init__(self, error_threshold: int = 3) -> None:
        self.error_threshold = int(error_threshold)
        self.errors: dict[str, int] = {}
        self.isolated: set[str] = set()
        self.degraded: set[str] = set()
        self.tokens: dict[str, str] = {}
        self.audit: list[dict[str, Any]] = []

    def issue_token(self, body_id: str, generation: int = 1) -> str:
        tok = hashlib.sha256(f"{body_id}:{generation}:r114".encode()).hexdigest()[:24]
        self.tokens[body_id] = tok
        return tok

    def verify_token(self, body_id: str, token: str) -> bool:
        return bool(self.tokens.get(body_id)) and hmac.compare_digest(self.tokens[body_id], str(token))

    def observe(self, body_id: str, event: dict[str, Any], *, token: str | None = None) -> dict[str, Any]:
        payload = dict(event.get("payload") or {})
        payload.setdefault("threshold", self.error_threshold)
        if event.get("kind") in ("FaultInjected", "Fault", "Error") or payload.get("error_count"):
            self.errors[body_id] = self.errors.get(body_id, 0) + 1
            payload.setdefault("error_count", self.errors[body_id])
        if self.tokens and token is not None and not self.verify_token(body_id, token):
            payload["foreign_state_access"] = True
            event = dict(event, kind="OwnershipViolation", payload=payload)
        cls = classify_danger_signal(event)
        if cls["action"] == "isolate":
            self.isolated.add(body_id)
        elif cls["action"] == "degrade":
            self.degraded.add(body_id)
        rec = {"body": body_id, **cls, "event_kind": event.get("kind")}
        self.audit.append(rec)
        return rec

    def recover(self, body_id: str) -> dict[str, Any]:
        self.isolated.discard(body_id); self.degraded.discard(body_id); self.errors[body_id] = 0
        rec = {"body": body_id, "action": "recovered", "audit_len": len(self.audit)}
        self.audit.append(rec); return rec


class TestRunnerHealing:
    __test__ = False
    """自愈后必须由 test.runner 跑契约/属性测试并产出 TestResultEvent；通过才标 healed。"""
    def __init__(self, runner: Callable[[str], dict[str, Any]]) -> None:
        self.runner = runner
        self.events: list[dict[str, Any]] = []

    def verify_after_heal(self, body_id: str) -> dict[str, Any]:
        res = self.runner(body_id)
        ok = bool(res.get("ok")) and all(bool(c.get("ok")) for c in (res.get("cases") or [])) and bool(res.get("cases"))
        ev = {"kind": "TestResultEvent", "body_id": body_id, "ok": ok, "cases": res.get("cases") or [], "source": "test.runner", "post_heal": True}
        self.events.append(ev)
        return {"healed": ok, "event": ev}


# ---------- 验收台账 / 产物登记 / 阶段门禁 ----------
class AcceptanceLedger:
    """任务级输入/输出/验收方法台账 + 里程碑门禁 + 分步功能/可视化验收。"""
    def __init__(self) -> None:
        self.tasks: list[dict[str, Any]] = []
        self.milestones: dict[str, dict[str, Any]] = {}
        self.artifacts: dict[str, dict[str, Any]] = {}
        self.open_questions: dict[str, dict[str, Any]] = {}

    def add_task(self, task_id: str, name: str, input_spec: str, output: str, acceptance_method: str,
                 *, feature_ref: str = "", visual_panel: str = "", visual_field: str = "", step: int = 0) -> dict[str, Any]:
        if not all([task_id, name, input_spec, output, acceptance_method]):
            raise ValueError("任务台账需输入/输出/验收方法")
        row = {"task_id": task_id, "name": name, "input": input_spec, "output": output, "acceptance_method": acceptance_method,
               "feature_ref": feature_ref, "visual": {"panel": visual_panel, "field": visual_field}, "step": int(step)}
        self.tasks.append(row); return row

    def add_milestone(self, name: str, *, enter: str, deliverable: str, acceptance: str, exit: str) -> dict[str, Any]:
        if not all([name, enter, deliverable, acceptance, exit]):
            raise ValueError("里程碑需进入条件/交付物/验收/退出条件")
        row = {"name": name, "enter": enter, "deliverable": deliverable, "acceptance": acceptance, "exit": exit, "gate_open": False}
        self.milestones[name] = row; return row

    def pass_milestone(self, name: str, checks: dict[str, bool]) -> dict[str, Any]:
        m = self.milestones[name]
        ok = bool(checks) and all(checks.values())
        m["gate_open"] = ok; m["checks"] = dict(checks)
        return {"ok": ok, "milestone": name, "checks": checks}

    def register_artifact(self, artifact_id: str, name: str, kind: str, stage: str, acceptance_standard: str,
                          *, path: str = "", content: bytes | None = None, version: str = "1.0.0") -> dict[str, Any]:
        """可视化/交付产物必须带验收标准；无验收标准不出图；版本化入包并哈希。"""
        if not acceptance_standard or not str(acceptance_standard).strip():
            raise ValueError("无验收标准不出图/不入包")
        raw = content if content is not None else (open(path, "rb").read() if path else b"")
        sha = hashlib.sha256(raw).hexdigest()
        rec = {"id": artifact_id, "name": name, "kind": kind, "stage": stage, "acceptance_standard": acceptance_standard,
               "path": path, "version": version, "bytes": len(raw), "sha256": sha, "in_packet": True}
        self.artifacts[artifact_id] = rec; return rec

    @staticmethod
    def verify_artifact_package(records: Iterable[dict[str, Any]], *, expected_ids: Iterable[str] = ()) -> dict[str, Any]:
        rows = list(records)
        problems = []
        ids = set()
        for r in rows:
            ids.add(r.get("id"))
            if not r.get("acceptance_standard"): problems.append(f"{r.get('id')} 缺验收标准")
            if not r.get("sha256") or not r.get("version"): problems.append(f"{r.get('id')} 缺版本/哈希")
        missing = set(expected_ids) - ids
        if missing: problems.append(f"验收包含缺失产物: {sorted(missing)}")
        return {"ok": not problems, "problems": problems, "count": len(rows)}

    @staticmethod
    def template_coverage_heatmap(domains: Iterable[str], templates: Iterable[str], covered: Iterable[tuple[str, str]]) -> dict[str, Any]:
        d = list(domains); t = list(templates); c = {tuple(x) for x in covered}
        cells = [{"domain": a, "template": b, "covered": (a, b) in c} for a in d for b in t]
        return {"ok": all(x["covered"] for x in cells), "cells": cells, "coverage": sum(1 for x in cells if x["covered"]) / max(1, len(cells))}

    def add_open_question(self, qid: str, question: str, *, status: str = "open", resolution: str = "", fallback: str = "") -> dict[str, Any]:
        if status == "resolved" and not resolution: raise ValueError("已收敛开放问题需结论")
        rec = {"id": qid, "question": question, "status": status, "resolution": resolution, "fallback": fallback}
        self.open_questions[qid] = rec; return rec

    def converged_before_gate(self, open_ids: Iterable[str]) -> dict[str, Any]:
        bad = [q for q in open_ids if (self.open_questions.get(q) or {}).get("status") != "resolved" and not (self.open_questions.get(q) or {}).get("fallback")]
        return {"ok": not bad, "unconverged": bad}


TERM_RULES = {
    "环": "feedback_loop", "统一体": "unified_body", "池": "pool_role", "流": "stream", "事件": "event",
}


def check_terms_consistency(text: str) -> dict[str, Any]:
    """术语一致性：禁止把环写成独立统一体、把池写成独立数据结构。"""
    problems = []
    if re.search(r"环(?:是|作为|当作)?一个?统一体", text): problems.append("术语混淆: 环表述为统一体")
    if re.search(r"池(?:是|作为|当作)?(?:一个)?独立(?:的)?数据结构", text): problems.append("术语混淆: 池表述为独立数据结构")
    return {"ok": not problems, "problems": problems, "canonical": TERM_RULES}


class SSOTGuard:
    """SSOT 反向证据：源码/env/DB/参数不含第二份业务配置。"""
    @staticmethod
    def audit_sources(sources: dict[str, str], *, config_values: Iterable[str] = (), env: dict[str, str] | None = None,
                      db_tables: dict[str, Any] | None = None) -> dict[str, Any]:
        problems = []
        for name, text in sources.items():
            if "load_config" in text and name not in ("v2/meta/config_loader.py",):
                problems.append(f"源码旁路读配置: {name}")
            if "business_config" in text:
                problems.append(f"源码第二份业务配置: {name}")
        for k, v in (env or {}).items():
            if any(str(cv) in str(v) for cv in config_values) and k not in ("UNIFIED_CONFIG_DIR",):
                problems.append(f"环境变量旁路配置: {k}")
        for k, v in (db_tables or {}).items():
            if isinstance(v, dict) and any(str(cv) in json.dumps(v, ensure_ascii=False) for cv in config_values):
                problems.append(f"DB 旁路配置: {k}")
        return {"ok": not problems, "problems": problems}


class BootstrapGate:
    """ST3 不过→不进入 ST4；自举闭合度门禁。"""
    @staticmethod
    def check(closures: dict[str, bool]) -> dict[str, Any]:
        need = ("config_to_generate", "generate_to_tests", "tests_to_publish", "publish_to_engine")
        missing = [k for k in need if k not in closures]
        failed = [k for k in need if closures.get(k) is False]
        return {"ok": not missing and not failed, "missing": missing, "failed": failed, "may_enter_st4": not missing and not failed}


class ScenarioAcceptanceGate:
    """SC1–SC10 场景与 H1–H25 界面完整度逐项验收门禁（缺项拒绝）。"""
    @staticmethod
    def check(results: dict[str, bool], required: Iterable[str]) -> dict[str, Any]:
        req = list(required)
        missing = [k for k in req if k not in results]
        failed = [k for k in req if results.get(k) is False]
        return {"ok": not missing and not failed, "passed": sum(1 for k in req if results.get(k) is True),
                "total": len(req), "missing": missing, "failed": failed}
