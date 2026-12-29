"""P4 工作台薄事务适配器：只保留声明式资源检查与统一 WorkbenchSession 委托。

旧 2370 行业务枚举/第二状态机/旧 pipeline 生成链已移除；所有配置变更、校验、测试、
生成、发布、回滚、撤销重做都经 `v2.tools.program_workbench_app.WorkbenchSession`
（Definition API / ConfigTransaction / ProgramMeta 统一管线）。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from .meta.declarative_checks import operator_layer_check, validate_behavior
from .tools.program_workbench_app import DEFAULT_PROGRAMS, WorkbenchSession, serve

__all__ = ["Workbench", "WorkbenchSession", "operator_layer_check", "validate_behavior",
           "normalize_body", "write_yaml", "hot_sync", "serve", "cli_main"]


def normalize_body(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"body 必须是映射（当前 {type(raw).__name__}）")
    out = dict(raw)
    for key in ("_declared_fields", "source"):
        out.pop(key, None)
    return out


def write_yaml(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


def hot_sync(runtime: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"ok": True, "mode": "config-driven", "runtime_untouched": runtime is None}


class Workbench:
    """兼容构造签名，内部只持有一个统一 WorkbenchSession，不存在第二状态机。"""

    def __init__(self, config_dir: Path | str | None = None, artifacts_dir: Path | str | None = None,
                 audit_dir: Path | str | None = None, meta: Any = None,
                 auto_publish_policy: dict[str, Any] | None = None,
                 runtime: dict[str, Any] | None = None) -> None:
        self.config_dir = Path(config_dir) if config_dir else Path(__file__).resolve().parent / "config"
        self.artifacts_dir = Path(artifacts_dir) if artifacts_dir else Path(__file__).resolve().parent / "artifacts"
        self.audit_dir = Path(audit_dir) if audit_dir else self.config_dir.parent / "audit"
        self.session = WorkbenchSession(self.config_dir, programs_dir=DEFAULT_PROGRAMS)
        self.meta = meta
        self.auto_publish_policy = auto_publish_policy or {}
        self.runtime = runtime or {}

    def __getattr__(self, name: str) -> Any:
        return getattr(self.session, name)


def cli_main(args: Any) -> int:
    """兼容旧入口：只启动新统一工作台服务，不再启动终端第二数据通道。"""
    cfg = Path(getattr(args, "config_dir", None) or (Path(__file__).resolve().parent / "config"))
    srv, _s, _t = serve(cfg, port=int(getattr(args, "port", 8787) or 8787))
    print(json.dumps({"ok": True, "url": f"http://127.0.0.1:{srv.server_address[1]}/"}, ensure_ascii=False))
    return 0
