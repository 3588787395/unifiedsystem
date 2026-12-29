"""声明式 Program 启动入口（P2/P3 新管线）：配置目录 → load_config → compile_plan → Engine。

与旧 `runtime/spawn.py` 并行存在的是同一仓库新架构管线，不是新项目；
不生成/不加载业务 Python，不依赖 operators.factory/codegen_templates。
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable

from ..core.compiler import compile_plan
from ..core.program_runtime import install_plan
from ..engine.bus import Bus
from ..engine.engine import Engine, dispatch
from ..engine.snapshot import SnapshotStore
from ..engine.timer import TimerHeap
from ..meta.config_loader import load_config, stream_contracts
from ..resources.program_loader import ProgramLibrary

DEFAULT_PROGRAMS_DIR = Path(__file__).resolve().parent.parent / "resources" / "programs"


def spawn_program(*, clock: Callable[[], float] | None = None,
                  config_dir: str | Path,
                  artifacts_dir: str | Path | None = None,
                  programs_dir: str | Path | None = None,
                  initial_states: dict[str, Any] | None = None) -> dict[str, Any]:
    """按声明式配置目录构建可运行引擎；校验/编译/安装失败整次抛出，不产生半启动状态。"""
    if clock is None:
        clock = time.time
    if not callable(clock):
        raise TypeError("clock 必须是可调用时间源")
    cfg_root = Path(config_dir)
    cfg = load_config(cfg_root)
    contracts = stream_contracts(cfg)
    plan = compile_plan(cfg["bodies"], streams=contracts)
    library = ProgramLibrary(Path(programs_dir) if programs_dir else DEFAULT_PROGRAMS_DIR)
    engine = Engine(Bus(), TimerHeap(), SnapshotStore(), clock)
    bodies = install_plan(engine, plan, library, streams=contracts, initial_states=initial_states)
    return {"engine": engine, "plan": plan, "config": cfg, "contracts": contracts,
            "library": library, "bodies": bodies, "config_dir": str(cfg_root)}


def run_until_idle(runtime: dict[str, Any], *, max_rounds: int = 64, tick: bool = True) -> int:
    return dispatch(runtime["engine"], max_rounds=max_rounds, tick=tick)
