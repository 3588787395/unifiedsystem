"""pytest 公共夹具：把仓库根加入 sys.path，并隔离每个用例的测试注册表。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))


@pytest.fixture(autouse=True)
def isolate_test_registry(tmp_path, monkeypatch):
    """每个用例独立注册表路径：防止完整套件运行时其他用例/后台线程写脏默认路径。"""
    import v2.runtime.test_registry as regmod

    registry_path = tmp_path / "registry.jsonl"
    monkeypatch.setattr(regmod, "_DEFAULT_PATH", registry_path)
    monkeypatch.setenv("V2_TEST_REGISTRY_PATH", str(registry_path))
    regmod.reset_test_registry()
    yield
    regmod.reset_test_registry()
