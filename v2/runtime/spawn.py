"""运行时编排（结界外）：把配置线装配成运行期统一体，并强制先过三层结界。

归属依据：
  - 装配/编排不属于元统一体（v10.0 §4.3 装配只有 8 个读槽，无“扫描配置/批量实例化”）
  - 业务统一体必须先过 阵法→色身 才允许实例化（v23.0 §4 / v25.0 §1：逐层必经、无旁路）
  - 本模块不在结界锁内，但它的产出必须由结界把关

顺序不可颠倒：check() 通过 → assemble() → 实例化。
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable

from ..core.hash import digest
from ..engine.engine import Engine
from ..engine.snapshot import SnapshotStore
from .backpressure import BackpressureBus, BackpressureEngine, ObservableTimerHeap
from .life_gate import LifeGateViolation, evaluate as evaluate_life_gate
from ..seeds.seed_core import load_seed, meta_seed_body, plan
from ..seal.formation import validate
from ..terminal.server import ExportSink, TerminalBody
from ..meta.assemble import BodyInstance, assemble, flatten
from ..meta.config_loader import declared_streams, load_config
from ..meta.meta_body import MetaBody
from ..meta.resolver import Resolver
from ..resources.loader import ResourceLoader

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
CONSTANT_BODIES = frozenset({"meta.self", "term.display"})



def pipeline_digest(config: dict[str, Any]) -> str:
    from ..core.hash import digest as core_digest
    clean = {"project": config.get("project"), "streams": config.get("streams"),
             "events": config.get("events"), "bodies": config.get("bodies")}
    return core_digest(clean)

class BoundaryViolation(RuntimeError):
    """配置未通过结界：系统里不存在。"""


def merged_streams(seed_streams: list[dict[str, Any]], config_dir: Path | None = None) -> list[dict[str, Any]]:
    """流契约唯一来源是配置线；种子只补引擎自身的会话流（配置线覆盖同名项）。"""
    by_name = {c["name"]: c for c in seed_streams}
    for contract in load_config(config_dir or CONFIG_DIR).get("streams", []):
        by_name[contract["name"]] = contract
    return list(by_name.values())


def build_engine(contracts: list[dict[str, Any]], clock: Callable[[], float] | None = None) -> Engine:
    bus = BackpressureBus()
    for contract in contracts:
        bus.declare(contract)
    return BackpressureEngine(bus=bus, timer=ObservableTimerHeap(), snapshots=SnapshotStore(), clock=clock or (lambda: 0.0))


def gate(config: dict[str, Any], now: float) -> None:
    """结界闸门：阵法 + 色身，任一不过就拒绝实例化。"""
    report = validate(config, declared_streams(config), None, now)
    if not report["ok"]:
        rules = ",".join(report["rules"])
        detail = "; ".join(f"{p['rule']}@{p['where']}: {p['detail']}" for p in report["problems"][:5])
        raise BoundaryViolation(f"配置未过阵法（{rules}）：{detail}")
    from ..seal.body_form import check_derivation, derive

    for body in config.get("bodies", []):
        for problem in check_derivation(body, derive(body)):
            raise BoundaryViolation(f"配置未过色身：{body.get('id')} {problem}")
    from ..seal.v14_linter import lint_v14_config
    _v14 = lint_v14_config(config)
    if not _v14["ok"]:
        raise BoundaryViolation("v1.4 负面清单门禁拒绝: " + ",".join(_v14["codes"]))


def spawn(clock: Callable[[], float] | None = None, config_dir: Path | None = None, artifacts_dir: Path | None = None) -> dict[str, Any]:
    """装配常驻两体 + 业务体（业务体先过结界）。"""
    base_dir = Path(config_dir) if config_dir else CONFIG_DIR
    art_dir = Path(artifacts_dir) if artifacts_dir else None
    seed = load_seed()
    planned = plan(seed)
    contracts = merged_streams(planned["streams"], base_dir)
    engine = build_engine(contracts, clock)
    sink = ExportSink()
    meta = MetaBody(resolver=None, declared_streams={c["name"] for c in contracts})
    terminal = TerminalBody(sink)
    loader = ResourceLoader({"meta": meta, "terminal": terminal}, artifacts_dir=art_dir)
    resolver = Resolver(loader)
    meta.resolver = resolver

    config = load_config(base_dir)
    # 候选隔离：活动配置只会在原子发布后才写入；不需要在启动路径扫描候选草稿。
    gate(config, engine.clock() or time.time())
    from ..seal.v14_linter import lint_v14_config
    _v14 = lint_v14_config(config)
    if not _v14["ok"]:
        raise BoundaryViolation("v1.4 负面清单门禁拒绝: " + ",".join(_v14["codes"]))
    from ..seal.port_linter import lint_ports
    _pl = lint_ports(config)
    if not _pl["ok"]:
        raise BoundaryViolation("端口协议 linter 拒绝: " + ", ".join(_pl["codes"]))
    from .definition_tests import load_definition_tests, execute_definition_tests, reset_definition_test_results
    from ..core.state_machine import validate_lifecycle_schema
    def _check_life(bs):
        for _x in bs or []:
            if isinstance(_x, dict):
                _ok, _why = validate_lifecycle_schema(_x.get("state"))
                if not _ok:
                    raise ValueError(f"生命周期 schema 非法 body={_x.get('id')}: {_why}")
                _check_life(_x.get("children"))
    _check_life(config.get("bodies"))
    reset_definition_test_results()
    for _b in config.get("bodies", []):
        _bid = str(_b.get("id") or "")
        if _bid:
            _ver = str(_b.get("version")) if _b.get("version") is not None else None
            _cases = load_definition_tests(base_dir, _bid, _ver)
            execute_definition_tests(base_dir, _b, _cases, _ver, keep_results=True)
    def _run_child_tests(bs):
        for _p in bs or []:
            for _ch in _p.get("children") or []:
                if isinstance(_ch, dict) and _ch.get("id"):
                    _cv = str(_ch.get("version")) if _ch.get("version") is not None else None
                    execute_definition_tests(base_dir, _ch, [{"name": f"{_ch['id']}::inline_contract", "kind": "contract"},
                                                             {"name": f"{_ch['id']}::inline_property", "kind": "property"}], _cv, keep_results=True)
                    _run_child_tests([_ch])
    _run_child_tests(config.get("bodies"))
    # R2 资源线检查：fn 必须解析到可调用资源/生成物
    missing_fns = []
    for b in config.get("bodies", []):
        if b.get("id") in CONSTANT_BODIES:
            continue
        ref = str(b.get("fn") or "")
        if not ref or ref not in loader.keys():
            missing_fns.append(f"{b.get('id')}:{ref}")
    if missing_fns:
        raise BoundaryViolation(f"配置未过资源线（R2）：未知或缺失 fn {missing_fns[:4]}")
    meta.projection = config  # 静态投影：装配时下发的同一份配置，不冒充运行期证据

    instances: list[Any] = []
    meta_definition = assemble(meta_seed_body(seed), resolver)
    for row in flatten(meta_definition):
        from ..meta.assemble import BodyInstance

        instances.append(BodyInstance(definition=row, fn=meta.fn, state=meta.state))

    term_cfg = next(b for b in config.get("bodies", []) if b.get("id") == "term.display")
    for row in flatten(assemble(term_cfg, resolver)):
        from ..meta.assemble import BodyInstance

        instances.append(BodyInstance(definition=row, fn=terminal.fn, state=terminal.state))

    loader.bind_params({
        b["fn"]: dict(b.get("params") or {})
        for b in config.get("bodies", [])
        if b.get("fn") and b.get("id") not in CONSTANT_BODIES
    })
    for body in config.get("bodies", []):
        if body.get("id") in CONSTANT_BODIES:
            continue
        fn_ref = str(body.get("fn") or "")
        if fn_ref:
            # 每个业务体绑定自身生成物与参数，避免同 fn 的不同体共用最后一个生成物/参数
            resolver.bind(fn_ref, loader.lookup_body(body))
        instances.append(BusinessInstance(assemble(body, resolver), body))

    # 第三层结界（生活环境）：在业务体注册进引擎之前同步执行 T1–T7 无副作用探针
    life_report = evaluate_life_gate(config, instances, {c["name"]: c for c in contracts})
    if not life_report["ok"]:
        failed = [k for k, v in life_report["checks"].items() if not v["ok"]]
        first = next((p for k in failed for p in life_report["checks"][k]["problems"]), "")
        raise BoundaryViolation(f"配置未过生活环境（{','.join(failed)}）：{first}")

    for instance in instances:
        engine.add_body(instance)
        for item in (instance.definition.get("subscribe") or {}).get("streams") or []:
            # 订阅项上的 backpressure 只作为**契约复述**下传校验；归属仍是流契约（E7 L139）
            engine.bus.subscribe(instance.id, item["stream"], item.get("backpressure"))
        for spec in (instance.definition.get("timer") or {}).get("specs") or []:
            end = float("inf") if spec.get("end_time") == "inf" else float(spec["end_time"])
            engine.timer.register(instance.id, spec["kind"], float(spec["interval"]), end, engine.clock())

    return {
        "seed": planned,
        "engine": engine,
        "meta": meta,
        "terminal": terminal,
        "sink": sink,
        "instances": instances,
        "seed_digest": digest(seed),
        "config": config,
        "config_dir": str(base_dir),
        "artifacts_dir": str(art_dir) if art_dir else None,
        "loader": loader,
        "life_gate": life_report,
    }


class BusinessInstance(BodyInstance):
    """业务统一体运行期实例：与元/终端统一体共用同一节点类型 BodyInstance。"""

    def __init__(self, definition: dict[str, Any], body_config: dict[str, Any] | None = None) -> None:
        from ..core.six_slot import SixSlotState
        super().__init__(definition, definition["fn"], SixSlotState(owner=str(definition.get("id") or "")))
        self._body_config = dict(body_config or {})

    def body_config(self) -> dict[str, Any]:
        """原始配置体（供色身同源复核/定义 API 使用）；未随 spawn 构造时返回空映射。"""
        return dict(self._body_config)

    @property
    def ui(self) -> Any:
        return (self.definition.get("ui") or {}).get("ui")

    @property
    def modules(self) -> dict[str, bool]:
        from ..seal.formation_modules import normalize_modules
        return dict(normalize_modules(self._body_config.get("modules"), str(self.id)))

    def snapshot(self) -> bytes:
        return self.snapshot_bytes()

    def preview_restore_bytes(self, raw: bytes) -> Any:
        import json as _json
        from ..core.six_slot import SixSlotState, SLOT_NAMES
        if not isinstance(raw, (bytes, bytearray)):
            raise TypeError("快照恢复只接受 bytes")
        data = _json.loads(bytes(raw).decode("utf-8"))
        if isinstance(data, dict) and set(data) == set(SLOT_NAMES):
            return SixSlotState(data, owner=str(self.id))
        return data

    def restore_bytes(self, raw: bytes) -> Any:
        self.state = self.preview_restore_bytes(raw)
        return self.state

    def restore(self, raw: bytes) -> Any:
        return self.restore_bytes(raw)

    def destroy(self) -> bool:
        from ..core.six_slot import SixSlotState
        self.state = SixSlotState(owner=str(self.id))
        return True

    def migrate(self, old_version: str, state: dict[str, Any]) -> dict[str, Any]:
        """状态迁移：版本未变时深拷贝返回等价状态。"""
        import copy
        return copy.deepcopy(state)
