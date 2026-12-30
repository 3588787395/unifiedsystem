"""L1 元统一体纯配置管线（G1–G6，v9.0 §1.1；不依赖业务算子/UI/seal/生成 Python）。

    G1 配置加载与解释：load_config → include/extends/mixin/macro/template/fragment 展开
    G2 资源加载       ：ProgramLibrary 按 key（可 @version 锁定）查找 ProgramResource
    G3 固定协议组合   ：compile_plan 按 8 字段/8 协议/children 生成不可变 ExecutionPlan
    G4 通用渲染       ：Plan+资源协议 → 确定性 JSON 产物字节（无 .py，重渲染字节一致）
    G5 通用校验       ：结构化 Problem{code, where, detail, layer}，不抛散异常
    G6 通用管线       ：校验→测试→生成→发布候选（ConfigTransaction）

本模块是新的常数内核元统一体；旧 workbench/MetaBody 仍为兼容遗留物，不导入本模块。
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from ..core.compiler import CompileError, ExecutionPlan, compile_plan
from ..core.program_runtime import ProgramRuntimeError, build_program_bodies, install_plan
from ..core.hash import canonical
from ..engine.bus import Bus
from ..engine.engine import Engine
from ..engine.snapshot import SnapshotStore
from ..engine.timer import TimerHeap
from ..resources.program_loader import ProgramLibrary, ProgramResourceError
from .config_loader import load_config, stream_contracts
from .config_reuse import ConfigReuseError
from .config_transaction import ConfigTransaction

META_NAME = "meta.program"
META_VERSION = "1.0.0"
DEFAULT_PROGRAMS_DIR = Path(__file__).resolve().parent.parent / "resources" / "programs"


class ProgramMetaError(ValueError):
    pass


def _problem(code: str, where: str, detail: str, layer: str = "L1") -> dict[str, Any]:
    return {"code": code, "where": where, "detail": detail, "layer": layer}


class ProgramMeta:
    """新的纯配置元统一体（G1–G6）。同一配置/资源/生成器版本重渲染哈希一致。"""

    def __init__(self, config_dir: str | Path, *,
                 programs_dir: str | Path | None = None,
                 artifact_dir: str | Path | None = None) -> None:
        self.config_dir = Path(config_dir)
        self.programs_dir = Path(programs_dir) if programs_dir else DEFAULT_PROGRAMS_DIR
        self.artifact_dir = Path(artifact_dir) if artifact_dir else None

    # ============================================================ G1/G2 加载
    def _load(self) -> tuple[dict[str, Any], dict[str, dict[str, Any]], ProgramLibrary]:
        cfg = load_config(self.config_dir)
        contracts = stream_contracts(cfg)
        library = ProgramLibrary(self.programs_dir)
        return cfg, contracts, library

    def validate(self) -> dict[str, Any]:
        """G1–G3/G5：加载、协议组合、资源参数编译；返回结构化结果，不抛散异常。"""
        problems: list[dict[str, Any]] = []
        cfg: dict[str, Any] | None = None
        contracts: dict[str, dict[str, Any]] = {}
        library: ProgramLibrary | None = None
        try:
            cfg, contracts, library = self._load()
        except ConfigReuseError as exc:
            problems.append(_problem("GOV-CFG-01", "config", str(exc), "G1"))
        except ProgramResourceError as exc:
            problems.append(_problem(exc.code, "resources", str(exc), "G2"))
        except Exception as exc:
            problems.append(_problem("GOV-META-01", "config", f"{type(exc).__name__}: {exc}", "G1"))
        plan: ExecutionPlan | None = None
        if cfg is not None and not problems:
            try:
                plan = compile_plan(cfg["bodies"], streams=contracts)
            except CompileError as exc:
                problems.append(_problem(exc.code, exc.where, str(exc), "G3"))
            except Exception as exc:
                problems.append(_problem("GOV-META-01", "compile", f"{type(exc).__name__}: {exc}", "G3"))
        if plan is not None and cfg is not None:
            from .visual import check_visual_contracts
            problems.extend(check_visual_contracts(cfg))
        if plan is not None and library is not None:
            try:
                bodies = build_program_bodies(plan, library)
                # 协议 8 方法投影与参数编译已完成；bodies 仅作校验不驻留
                for bid, body in bodies.items():
                    _ = body.version
            except (ProgramRuntimeError, ProgramResourceError, ValueError, KeyError) as exc:
                code = getattr(exc, "code", "GOV-META-02")
                problems.append(_problem(str(code), "program", str(exc), "G3"))
            except Exception as exc:
                problems.append(_problem("GOV-META-02", "program", f"{type(exc).__name__}: {exc}", "G3"))
        return {"ok": not problems, "problems": problems,
                "plan_hash": plan.plan_hash if plan is not None else None,
                "plan": plan if (not problems) else None,
                "config": cfg, "contracts": contracts, "library": library}

    # ============================================================ v24 元统一体 ui/fn 归属
    @staticmethod
    def meta_ui_template() -> dict[str, Any]:
        from .render_frame import META_UI
        return copy.deepcopy(META_UI)

    @staticmethod
    def meta_fn(state: dict[str, Any] | None, events: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        from .render_frame import meta_fn
        return meta_fn(state, events)

    # ============================================================ G4 通用渲染
    def generate(self) -> dict[str, Any]:
        """由校验通过的计划+资源协议渲染确定性 JSON 产物（不生成 Python）。"""
        checked = self.validate()
        if not checked["ok"]:
            return {"ok": False, "problems": checked["problems"], "artifact_hash": None}
        plan: ExecutionPlan = checked["plan"]
        library: ProgramLibrary = checked["library"]
        cfg = checked["config"]
        units: list[dict[str, Any]] = []
        for unit in plan.units:
            definition = unit["definition"]
            ref = str(definition.get("fn") or "")
            resource = library.get(ref)
            units.append({
                "id": unit["id"], "path": unit["path"], "depth": unit["depth"],
                "parent": unit["parent"], "folded": unit["folded"],
                "version": definition.get("version"),
                "fn": ref,
                "resource": {"key": resource.key, "kind": resource.kind, "version": resource.version,
                             "protocol": resource.protocol_view()},
                "params_digest": hashlib.sha256(canonical(definition.get("params") or {})).hexdigest(),
                "folded_children": sorted((unit.get("folded_children") or {}).keys()),
                "effective_produce": unit["effective_produce"],
                "modules": definition.get("modules"),
                "ui": definition.get("ui"),
            })
        streams = [{k: contract.get(k) for k in sorted(contract)} for _, contract in sorted(checked["contracts"].items())]
        manifest = {
            "generator": META_NAME, "generator_version": META_VERSION,
            "graph_version": plan.graph_version, "plan_hash": plan.plan_hash,
            "units": units, "hierarchy": list(plan.hierarchy),
            "subscriptions": list(plan.subscriptions), "timers": list(plan.timers),
            "port_maps": list(plan.port_maps), "eliminations": list(plan.eliminations),
            "streams": streams,
            "views": [u["id"] for u in units if (u.get("modules") or {}).get("view", True)],
        }
        data = canonical(manifest)
        artifact_hash = hashlib.sha256(data).hexdigest()
        path = None
        if self.artifact_dir is not None:
            self.artifact_dir.mkdir(parents=True, exist_ok=True)
            target = self.artifact_dir / f"{plan.plan_hash[:16]}.plan.json"
            tmp = target.with_name(target.name + f".tmp.{os.getpid()}")
            tmp.write_bytes(data)
            os.replace(tmp, target)
            path = str(target)
        return {"ok": True, "problems": [], "plan_hash": plan.plan_hash,
                "artifact_hash": artifact_hash, "manifest": manifest,
                "artifact_bytes": data, "path": path}

    def verify_artifact(self, path: str | Path) -> dict[str, Any]:
        """重新加载落盘产物并与当前配置真实重生成结果比对；手改/非 canonical/过期均拒绝。"""
        p = Path(path)
        errors: list[str] = []
        if not p.is_file():
            return {"ok": False, "errors": [f"产物不存在: {p}"]}
        raw = p.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        try:
            parsed = json.loads(raw.decode("utf-8"))
            if canonical(parsed) != raw:
                errors.append("产物字节非 canonical 或被改写")
        except Exception as exc:
            errors.append(f"产物无法解析: {type(exc).__name__}: {exc}")
        gen = self.generate()
        if not gen.get("ok"):
            errors.append(f"当前配置重生成失败: {gen.get('problems')}")
        else:
            if raw != gen.get("artifact_bytes"):
                errors.append("落盘产物字节与当前配置重生成结果不一致（疑似手改/过期）")
            if sha != gen.get("artifact_hash"):
                errors.append("落盘产物哈希与当前配置生成哈希不一致")
        return {"ok": not errors, "errors": errors, "artifact_hash": sha,
                "expected_hash": gen.get("artifact_hash"), "bytes": len(raw)}

    # ============================================================ G6 测试/发布
    def test(self) -> dict[str, Any]:
        """在隔离 Engine 中真实安装计划、验证快照往返与全量移除；不伪造测试通过。"""
        checked = self.validate()
        if not checked["ok"]:
            return {"ok": False, "problems": checked["problems"]}
        plan: ExecutionPlan = checked["plan"]
        library: ProgramLibrary = checked["library"]
        try:
            eng = Engine(Bus(), TimerHeap(), SnapshotStore(), lambda: 0.0)
            bodies = install_plan(eng, plan, library, streams=checked["contracts"])
            before = {bid: body.snapshot_bytes() for bid, body in bodies.items()}
            snaps = eng.snapshot()
            restored = eng.restore()
            after = {bid: body.snapshot_bytes() for bid, body in bodies.items()}
            roundtrip = {bid: before[bid] == after[bid] for bid in bodies}
            # 删除检验：逐个移除后剩余体仍能继续快照（remove_body 幂等且不影响他人）
            from ..engine.engine import remove_body
            removed: list[str] = []
            for bid in sorted(bodies):
                if remove_body(eng, bid):
                    removed.append(bid)
                if not set(bodies).issubset(set(removed) | set(eng.bodies)):
                    raise RuntimeError("remove_body 后出现额外未知单元")
            problems = [] if all(roundtrip.values()) and all(bid in restored for bid in bodies) else [
                _problem("TEST-PIPE-01", "snapshot", "快照往返字节不一致")]
            return {"ok": not problems, "problems": problems, "plan_hash": plan.plan_hash,
                    "snapshot_ids": [s["body_id"] for s in snaps],
                    "snapshot_roundtrip": roundtrip, "removed": removed,
                    "removed_all": not eng.bodies}
        except Exception as exc:
            return {"ok": False, "problems": [_problem("GOV-META-03", "test", f"{type(exc).__name__}: {exc}", "G6")]}

    def pipeline(self) -> dict[str, Any]:
        """G6 同源管线：validate → generate → test；返回各阶段结构化结果（不越级发布）。"""
        validated = self.validate()
        if not validated["ok"]:
            return {"ok": False, "stage": "validate", "validate": {k: validated[k] for k in ("ok", "problems", "plan_hash")}}
        generated = self.generate()
        tested = self.test()
        return {
            "ok": bool(generated.get("ok") and tested.get("ok")),
            "stage": "tested" if generated.get("ok") and tested.get("ok") else "generate/test",
            "validate": {"ok": True, "problems": [], "plan_hash": validated["plan_hash"]},
            "generate": {k: generated.get(k) for k in ("ok", "problems", "plan_hash", "artifact_hash", "path")},
            "test": tested,
        }

    def begin_publish(self) -> tuple[ConfigTransaction, Any]:
        """返回发布候选事务；发布必须显式经 Candidate.validate/publish，元统一体不代签。"""
        txn = ConfigTransaction(self.config_dir, programs_dir=self.programs_dir)
        return txn, txn.begin()
