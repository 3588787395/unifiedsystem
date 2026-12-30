"""配置事务（P4/P5 定义即数据）：候选隔离 → 校验/编译/测试 → 原子发布 → 回滚。

唯一事务入口：所有编辑先写入隔离候选目录，不触碰活动配置；发布时重新校验并原子换目录，
失败不改变活动配置；发布生成可回滚快照。工作台/Definition API 应委托本事务。
"""
from __future__ import annotations

import copy
import shutil
import tempfile
import uuid
import weakref
from pathlib import Path
from typing import Any

import yaml

from ..core.compiler import compile_plan
from ..core.program_runtime import build_program_bodies
from ..resources.program_loader import ProgramLibrary
from .config_loader import load_config, stream_contracts
from .declarative_checks import composite_warnings

DEFAULT_PROGRAMS_DIR = Path(__file__).resolve().parent.parent / "resources" / "programs"


class ConfigTransactionError(RuntimeError):
    code = "GOV-CFG-01"


class Candidate:
    def __init__(self, txn: "ConfigTransaction", directory: Path) -> None:
        self.txn = txn
        self.dir = directory
        self._closed = False
        # 候选对象被回收时自动清理未发布的临时父目录（发布成功后该目录已被移走/清理，rmtree 忽略缺失）
        self._finalizer = weakref.finalize(self, shutil.rmtree, directory.parent, True)

    def __enter__(self) -> "Candidate":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.abort()

    def _require_open(self) -> None:
        if self._closed:
            raise ConfigTransactionError("候选事务已关闭")

    def write_body(self, body: dict[str, Any], *, children: list[dict[str, Any]] | None = None) -> Path:
        """写一个统一体配置到候选目录（children 以独立子目录落盘）。"""
        self._require_open()
        if not isinstance(body, dict) or not isinstance(body.get("id"), str) or not body["id"]:
            raise ConfigTransactionError("body 必须有非空 id")
        # 拒绝把旧行为 kind 残留静默写入
        if isinstance(body.get("behavior"), dict) and body["behavior"].get("kind"):
            raise ConfigTransactionError("配置含旧业务生成路径：请迁移为声明式 Program 资源（P4）")
        path = self.dir / "bodies" / body["id"] / "body.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = copy.deepcopy(body)
        # 内联 children 保持内联；显式传 children 列表时以独立子目录落盘
        explicit_children = children is not None
        child_rows = children if explicit_children else None
        if explicit_children:
            raw.pop("children", None)
        path.write_text(yaml.safe_dump(raw, allow_unicode=True, sort_keys=False), encoding="utf-8")
        if child_rows:
            for child in child_rows:
                if not isinstance(child, dict) or not child.get("id"):
                    raise ConfigTransactionError("子体必须有非空 id")
                cpath = path.parent / "children" / child["id"] / "body.yaml"
                cpath.parent.mkdir(parents=True, exist_ok=True)
                cpath.write_text(yaml.safe_dump(child, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return path

    def write_stream(self, contract: dict[str, Any]) -> Path:
        self._require_open()
        if not isinstance(contract, dict) or not isinstance(contract.get("name"), str):
            raise ConfigTransactionError("stream 契约必须有 name")
        path = self.dir / "streams" / f"{contract['name']}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(contract, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return path

    def validate(self) -> dict[str, Any]:
        """加载 → 编译 → 绑定资源/程序；任一失败返回 ok=False 且不触碰活动配置。"""
        self._require_open()
        try:
            cfg = load_config(self.dir)
            plan = compile_plan(cfg["bodies"], streams=stream_contracts(cfg))
            lib = ProgramLibrary(Path(self.txn.programs_dir) if self.txn.programs_dir else DEFAULT_PROGRAMS_DIR)
            bodies = build_program_bodies(plan, lib)
            return {"ok": True, "plan": plan, "plan_hash": plan.plan_hash,
                    "units": list(bodies), "cfg": cfg, "warnings": composite_warnings(cfg)}
        except Exception as exc:
            return {"ok": False, "issues": [f"{type(exc).__name__}: {exc}"], "warnings": []}

    def publish(self) -> dict[str, Any]:
        report = self.validate()
        if not report.get("ok"):
            return {"ok": False, "issues": report.get("issues") or []}
        self._closed = True
        return self.txn._commit(self, report)

    def abort(self) -> None:
        if self._closed:
            return
        self._closed = True
        shutil.rmtree(self.dir, ignore_errors=True)


class ConfigTransaction:
    def __init__(self, config_dir: str | Path, *, programs_dir: str | Path | None = None) -> None:
        self.root = Path(config_dir).resolve()
        self.programs_dir = str(programs_dir) if programs_dir else None
        self.history: list[dict[str, Any]] = []

    def begin(self) -> Candidate:
        if not self.root.is_dir():
            raise ConfigTransactionError(f"配置目录不存在: {self.root}")
        tmp = Path(tempfile.mkdtemp(prefix=f".{self.root.name}.candidate-", dir=str(self.root.parent)))
        dest = tmp / "config"
        shutil.copytree(self.root, dest)
        return Candidate(self, dest)

    def _commit(self, cand: Candidate, report: dict[str, Any]) -> dict[str, Any]:
        token = uuid.uuid4().hex[:12]
        backup = self.root.parent / f".{self.root.name}.backup-{token}"
        discard = self.root.parent / f".{self.root.name}.discard-{token}"
        if backup.exists():
            shutil.rmtree(backup)
        # 原子换目录：活动目录先备份，再把候选移动为活动目录
        self.root.rename(backup)
        try:
            cand.dir.rename(self.root)
        except Exception:
            backup.rename(self.root)
            raise
        # 清理候选临时父目录
        shutil.rmtree(cand.dir.parent, ignore_errors=True)
        row = {"token": token, "action": "publish", "plan_hash": report["plan_hash"],
               "backup": str(backup), "discard": str(discard)}
        self.history.append(row)
        return {"ok": True, "token": token, "plan_hash": report["plan_hash"]}

    def rollback(self, token: str) -> dict[str, Any]:
        row = next((r for r in reversed(self.history) if r.get("token") == token and r.get("backup")), None)
        if row is None:
            raise ConfigTransactionError(f"无发布记录可回滚: {token}")
        backup = Path(row["backup"])
        if not backup.is_dir():
            raise ConfigTransactionError(f"发布备份不存在: {backup}")
        discard = Path(row["discard"])
        if discard.exists():
            shutil.rmtree(discard)
        self.root.rename(discard)
        try:
            backup.rename(self.root)
        except Exception:
            discard.rename(self.root)
            raise
        row["action"] = "rolled_back"
        return {"ok": True, "token": token, "restored_from": str(backup)}
