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

