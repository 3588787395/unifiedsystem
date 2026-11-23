# -*- coding: utf-8 -*-
"""确定性产物生成器（v4.0 §5 双目标编译 / v5.0 §6 生成即产物）。

同一份定义 → 同一产物：纯函数、无时间戳、无随机、无环境依赖；
产物带 GENERATED 头与源定义摘要 sha256（哈希锁定，产物不可手改）。
所有入口（界面对话框、API、脚本）共用 generate_artifact 一条管线。

目标：
- execution-plan：编译计划包（六表＋执行计划，复用 designer.compile_view）；
- headless-script：无 UI 单文件运行脚本（同一份定义，同一引擎 run.System）。
"""

from __future__ import annotations

import hashlib
import json

from config.designer import _design_digest as _dsl_digest
from config.designer import compile_view

GENERATED_MARK = "GENERATED ARTIFACT — 生成即产物（v5.0 §4）；请勿手改"
TARGETS = ("execution-plan", "headless-script")


def _module_off(node, key: str) -> bool:
    """节点模块开关判定：值为 False 或 {"on": False} 视为关（未声明默认开）。

    与 config.graph._module_flag 同一语义的本地实现——generate 对调用方原始
    DSL 判定（designer.compile_view 内部归一不回写调用方），坏形状已在
    compile_view 配置期报错，此处只做防御性判定。
    """
    modules = node.get("modules") if isinstance(node, dict) else None
    if not isinstance(modules, dict):
        return False
    raw = modules.get(key)
    return raw is False or (isinstance(raw, dict) and raw.get("on") is False)


def _snapshot_off_ids(dsl) -> set:
    """M5（v3-6 P0-3）：snapshot=off 的体（含嵌套子体）不列入计划快照槽位。"""
    skip: set = set()

    def _visit(node):
        if not isinstance(node, dict):
            return
        if node.get("id") and _module_off(node, "snapshot"):
            skip.add(str(node["id"]))
        for child in node.get("children") or []:
            _visit(child)

    for node in (dsl.get("bodies") or []) if isinstance(dsl, dict) else []:
        _visit(node)
    return skip


def _header_lines(target: str, name: str, source_digest: str) -> str:
    """产物头：标记 + 目标 + 源定义摘要 + 再生入口（生成器唯一的头实现）。"""
    return (
        "# ============================================================\n"
        "# " + GENERATED_MARK + "\n"
        "# target   : " + target + "\n"
        "# source   : " + name + "（定义摘要 sha256: " + source_digest + "）\n"
        "# regen    : POST /api/designer/generate {\"dsl\": <同一份定义>, "
        "\"target\": \"" + target + "\"}（同一定义同哈希）\n"
        "# ============================================================\n"
    )


def _execution_plan_text(dsl: dict, name: str, source_digest: str) -> str:
    """编译计划包：六表＋执行计划（v4.0 §5 UI 包目标的计划视图）。

    M5（v3-6 P0-3）：snapshot=off 的体编译期剔除出 snapshot_slots
    （快照不落位，与 store.ids 不含该体、落盘跳过同一事实源）。
    """
    view = compile_view(dsl, expand=False, eliminate_pure=True)
    skip = _snapshot_off_ids(dsl)
    snapshot_slots = [
        item
        for item in view.get("snapshot_slots", [])
        if str(item.get("id")) not in skip
    ]
    plan = {
        "kind": "execution-plan",
        "name": name,
        "source_digest": source_digest,
        "counts": view.get("counts", {}),
        "body_table": view.get("body_table", []),
        "subscription_table": view.get("subscription_table", []),
        "timer_registry": view.get("timer_registry", []),
        "stream_contracts": view.get("stream_contracts", []),
        "snapshot_slots": snapshot_slots,
        "execution_plan": view.get("execution_plan", []),
    }
    return _header_lines("execution-plan（v4.0 §5 编译计划包）", name, source_digest) + json.dumps(
        plan, ensure_ascii=False, sort_keys=True, indent=2
    )


_HEADLESS_TEMPLATE = '''# -*- coding: utf-8 -*-
{header}"""{name} — 无 UI 单文件运行脚本：同一份定义，同一引擎（run.System）。"""

import argparse
import json
import sys
import time
from pathlib import Path

DSL = json.loads(
    {dsl_literal}
)

NAME = {name_literal}


def _find_root():
    """定位系统根（含 run.py 与 engine/）；脚本可放根目录或其子目录，运行目录兜底。"""
    here = Path(__file__).resolve()
    for cand in (here.parent, *here.parents, Path.cwd()):
        if (cand / "run.py").is_file() and (cand / "engine").is_dir():
            return cand
    sys.stderr.write("未找到统一体系统根目录：请把本脚本放进系统根目录内运行\\n")
    raise SystemExit(2)


def main():
    parser = argparse.ArgumentParser(description="无 UI 单文件运行（v4.0 §5 双目标编译）")
    parser.add_argument("--iterations", type=int, default=10, help="引擎迭代帧数（默认 10）")
    parser.add_argument("--interval", type=float, default=0.05, help="帧间睡眠秒（默认 0.05）")
    args = parser.parse_args()
    root = _find_root()
    sys.path.insert(0, str(root))
    from run import System  # 同一定义管线：compile_graph → 引擎装配（引擎零改动）

    system = System(dsl=DSL, interval=max(0.02, args.interval))
    frames = max(1, args.iterations)
    for _ in range(frames):
        system.pump()
        if args.interval > 0:
            time.sleep(args.interval)
    print(json.dumps({{
        "ok": True,
        "name": NAME,
        "iterations": frames,
        "bodies": len(system.engine.body_table),
        "streams": len(system.compiled.streams),
    }}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _headless_script_text(dsl: dict, name: str, source_digest: str) -> str:
    """无 UI 单文件脚本：内嵌定义字面量，运行期定位系统根后挂载同一引擎。"""
    dsl_json = json.dumps(dsl, ensure_ascii=False, sort_keys=True)
    return _HEADLESS_TEMPLATE.format(
        header=_header_lines("headless-script（v4.0 §5 无 UI 单文件脚本）", name, source_digest),
        name=name,
        dsl_literal=repr(dsl_json),
        name_literal=json.dumps(name, ensure_ascii=False),
    )


def generate_artifact(dsl: dict, target: str) -> dict:
    """确定性产物生成：同一 DSL + target 必得同一文本（sha256 相等）。

    返回 {target, name, sha256, bytes, text, source_digest}；未知 target 抛
    ValueError（调用方按 400 惯例降级）。sha256 = 产物全文 UTF-8 摘要。
    """
    if target not in TARGETS:
        raise ValueError(
            "未知生成目标 %r（可用: %s）" % (target, ", ".join(TARGETS))
        )
    if not isinstance(dsl, dict):
        raise ValueError("图 DSL 必须是 JSON 对象")
    name = str(dsl.get("name") or "design")
    source_digest = _dsl_digest(dsl)
    if target == "execution-plan":
        text = _execution_plan_text(dsl, name, source_digest)
    else:
        text = _headless_script_text(dsl, name, source_digest)
    return {
        "target": target,
        "name": name,
        "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "bytes": len(text.encode("utf-8")),
        "text": text,
        "source_digest": source_digest,
    }
