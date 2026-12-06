# -*- coding: utf-8 -*-
"""任务 12（P12/H30/D-12）引擎基线单一语义源：九文件 sha256 清单助手。

doc 锚：A:297「引擎代码行数为常数；设计器不修改引擎」；D:74「状态栏：
引擎不变 | 定时器唯一 | 无第二通道 | …」前三指示的「引擎不变」事实源；
audit :136（D-12 欠账条）。

口径：
- 基线文件 tools/engine_baseline.json——engine/*.py 恰九文件逐文件
  sha256 清单。基线锚 c65e4d6（lead 已实证 c65e4d6..HEAD 引擎零改动：
  0 commits touching engine/、diff 空）；基线从 HEAD 现文件生成即合规。
- 维护＝spec 修订制：引擎源任何合法修订（经审计的 spec 修订）须同步
  重生成基线（python tools/engine_baseline.py）；未同步时
  check_integrity 恒 false（fail-closed 非静默），CI 链 C 即失败。
- check_integrity(engine_root, baseline_path) → (ok, detail)：活算
  engine/*.py 文件集与基线键集全等（多/缺文件→false）＋逐文件 sha256
  全等（任一异→false），detail 定位到文件级。
- 路径参数化：测试篡改经临时副本目录注入，绝不染工作树（审计隔离令）。

共享面（零旁路纪律）：run.py status_view（引擎不变指示，/api/status
engine_integrity 字段）与 tools/verify_artifacts.py 链 C（CI 哈希校验，
判据 5）共同 import 本模块——单一语义源，无平行实现。仅 stdlib。
"""

from __future__ import annotations

import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# engine/*.py 恰九文件（实测；A:297 引擎常数口径的清单面）
ENGINE_FILES = (
    "__init__.py",
    "body.py",
    "bus.py",
    "core.py",
    "envelope.py",
    "store.py",
    "timer.py",
    "time_source.py",
    "trace.py",
)

BASELINE_SCHEMA = "dsh.engine_baseline.v1"


def load_baseline(path):
    """载入基线 JSON → {文件名: sha256}；缺失/非法 → None（fail-closed）。"""
    try:
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return None
    files = payload.get("files") if isinstance(payload, dict) else None
    if not isinstance(files, dict) or not files:
        return None
    return {str(name): str(digest) for name, digest in files.items()}


def sha256_of(path):
    """文件 sha256（分块读取；供基线生成与校验共口）。"""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def make_baseline(engine_root):
    """活算基线 dict（schema/锚点/维护注记＋files 九文件 sha256）。"""
    root = str(engine_root)
    files = {name: sha256_of(os.path.join(root, name)) for name in ENGINE_FILES}
    return {
        "schema": BASELINE_SCHEMA,
        "anchor": (
            "c65e4d6（引擎基线锚；lead 已证 c65e4d6..HEAD 引擎零改动——"
            "0 commits touching engine/、diff 空，基线从 HEAD 现文件生成即合规）"
        ),
        "maintenance": (
            "spec 修订制：引擎源任何合法修订（经审计的 spec 修订）须同步"
            "重生成本文件（python tools/engine_baseline.py）；未同步时"
            "check_integrity 恒 false（fail-closed 非静默），CI 链 C 即失败"
        ),
        "files": files,
    }


def check_integrity(engine_root, baseline_path):
    """引擎源活算 vs 基线比对 → (ok: bool, detail: str)。

    ok 当且仅当：基线可载入＋engine/*.py 文件集与基线键集全等（无多
    无缺）＋逐文件 sha256 全等。detail 定位首个差异（文件级）；
    fail-closed：基线缺失/引擎目录缺失即 false，非静默通过。
    """
    baseline = load_baseline(baseline_path)
    if baseline is None:
        return False, "基线文件缺失或非法：%s（fail-closed）" % (
            os.path.basename(str(baseline_path)))
    root = str(engine_root)
    if not os.path.isdir(root):
        return False, "引擎目录缺失：%s（fail-closed）" % root
    actual = sorted(
        name for name in os.listdir(root)
        if name.endswith(".py") and os.path.isfile(os.path.join(root, name))
    )
    expected = sorted(baseline)
    if actual != expected:
        extra = sorted(set(actual) - set(expected))
        missing = sorted(set(expected) - set(actual))
        parts = []
        if extra:
            parts.append("多出文件 %s" % ", ".join(extra))
        if missing:
            parts.append("缺失文件 %s" % ", ".join(missing))
        return False, "引擎文件集与基线不一致（%s）" % "；".join(parts)
    for name in expected:
        digest = sha256_of(os.path.join(root, name))
        if digest != baseline[name]:
            return False, (
                "引擎文件 %s 哈希与基线不一致（活算 %s… ≠ 基线 %s…）"
                % (name, digest[:12], str(baseline[name])[:12])
            )
    return True, "engine/*.py 九文件与基线逐文件 sha256 全等"


def main(argv=None):
    """基线重生成入口（spec 修订制维护口）：写 tools/engine_baseline.json。"""
    output_path = os.path.join(ROOT, "tools", "engine_baseline.json")
    baseline = make_baseline(os.path.join(ROOT, "engine"))
    with open(output_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(baseline, handle, ensure_ascii=False, sort_keys=True, indent=2)
        handle.write("\n")
    print("[engine_baseline] 重生成 %s（%d 文件）" % (
        output_path, len(baseline["files"])))
    for name in sorted(baseline["files"]):
        print("[engine_baseline]   %-14s %s" % (
            name, baseline["files"][name]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
