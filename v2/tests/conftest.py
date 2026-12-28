"""pytest 公共夹具：把 v2 当包引入（仓库根在 sys.path 上）。"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

from v2 import pipeline  # noqa: E402
from v2.core.hash import digest  # noqa: E402
from v2.meta.config_loader import declared_streams, load_config  # noqa: E402
from v2.runtime.spawn import spawn  # noqa: E402
from v2.seal.formation import validate  # noqa: E402

CONFIG_DIR = ROOT / "config"


@pytest.fixture()
def config() -> dict:
    return load_config(CONFIG_DIR)


@pytest.fixture()
def streams(config) -> set[str]:
    return declared_streams(config)


def base_body(streams: set[str]) -> dict:
    """一份合法的 F21（状态源组）配置：最小但全字段齐备。"""
    return {
        "id": "probe.source",
        "role": "探针源",
        "version": "1.0.0",
        "fn": "probe.produce_bar",
        "effects": ["StateUpdate", "EventProduce"],
        "state": {"schema": "probe.cursor", "version": "1.0.0"},
        "subscribe": [{"stream": "engine.to_bus"}],
        "produce": [{"stream": "probe.bars", "payload": "snapshot"}],
        "timer": [{"kind": "pull", "interval": 1, "end_time": "inf"}],
        "children": [],
        "ui": {
            "title": "title",
            "role": "role",
            "fn": "fn",
            "state": {"field": "state"},
            "in_port": {"field": "subscribe"},
            "out_port": {"field": "produce"},
            "timer": {"field": "timer"},
        },
    }


@pytest.fixture()
def cfg_factory(config, streams):
    """造一份只含单个候选统一体的配置（外部生产者登记沿用原配置）。"""

    def make(mutate=None, drop=(), external=None):
        body = base_body(streams)
        if mutate:
            mutate(body)
        for key in drop:
            body.pop(key, None)
        externals = {"engine.to_bus": "TimerEvent"} if external is None else dict(external)
        return {
            "project": config["project"],
            "events": config["events"],
            "streams": config["streams"] + [{"name": "probe.bars", "schema": "Bar", "payloadSemantics": "snapshot"}],
            "bodies": [body],
            "external_producers": externals,
        }

    return make


def run_validate(cfg: dict, streams: set[str] | None = None) -> dict:
    declared = set(streams or ()) | {s["name"] for s in cfg.get("streams", [])}
    return validate(cfg, declared, None, 0.0)


@pytest.fixture()
def spawned():
    return spawn()

# ---------------------------------------------------------------- 跨用例隔离夹具
@pytest.fixture(autouse=True)
def isolate_test_registry(tmp_path, monkeypatch):
    """每个用例独立注册表路径：默认路径与 V2_TEST_REGISTRY_PATH 都注入 tmp_path。

    防止完整套件运行时其他用例/后台线程写入仓库默认 `.test-registry.jsonl`，
    造成 reset 后仍有残留或上限用例读到脏行数（VERDICT-99 P1-2）。
    """
    import v2.runtime.test_registry as regmod

    registry_path = tmp_path / "registry.jsonl"
    monkeypatch.setattr(regmod, "_DEFAULT_PATH", registry_path)
    monkeypatch.setenv("V2_TEST_REGISTRY_PATH", str(registry_path))
    regmod.reset_test_registry()
    yield
    regmod.reset_test_registry()


_VIRTUAL_LOCK_ROOT: Path | None = None


def _build_virtual_lock_root() -> Path:
    """把锁组/追踪组文件复制到只读虚拟临时树，锁用例不再扫真实仓库（VERDICT-99 P2-4）。"""
    import shutil
    import tempfile
    from v2.tools import lock

    root = Path(tempfile.mkdtemp(prefix="v2-lock-sandbox-")) / "v2"
    entries = list(lock.SEALED.values()) + list(lock.TRACKED_FILES.values())
    for entry in entries:
        src = ROOT / entry
        if src.is_dir():
            for f in sorted(src.rglob("*")):
                rel = f.relative_to(ROOT)
                if not f.is_file() or "__pycache__" in rel.parts or any(part.startswith(".") for part in rel.parts):
                    continue
                if f.suffix in (".pyc", ".tmp", ".swp"):
                    continue
                dst = root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(f, dst)
        elif src.is_file():
            dst = root / entry
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
    return root


@pytest.fixture()
def lock_tree(monkeypatch):
    """注入只读虚拟文件树给 lock.py；测试对缺文件/不可读的变异都在 tmp 中完成。"""
    from v2.tools import lock

    global _VIRTUAL_LOCK_ROOT
    if _VIRTUAL_LOCK_ROOT is None or not _VIRTUAL_LOCK_ROOT.exists():
        _VIRTUAL_LOCK_ROOT = _build_virtual_lock_root()
    monkeypatch.setattr(lock, "ROOT", _VIRTUAL_LOCK_ROOT)
    return _VIRTUAL_LOCK_ROOT


@pytest.fixture(autouse=True)
def reset_lock_scan_issues():
    """避免某用例模拟不可读文件后，SCAN_ISSUES 残留污染后续 monkeypatch/scanner 用例。"""
    from v2.tools import lock

    lock.SCAN_ISSUES.clear()
    yield
    lock.SCAN_ISSUES.clear()
