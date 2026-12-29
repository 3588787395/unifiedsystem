#!/usr/bin/env python3
"""H2 残余 facet：CLI 命令逐项穷举与界面/Definition API 映射证据。

只读取 cli.py 公开 --help、索引 HTML 控件 id 与 workbench.js 端点引用；
不导入/不改写引擎、终端、锁或配置。输出 JSON 证据。
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "v2/cli.py"
INDEX = ROOT / "v2/terminal/static/design_workbench/index.html"
WORKBENCH_JS = ROOT / "v2/terminal/static/design_workbench/workbench.js"
OUT = ROOT / "v2/evidence/r31/h2-cli-exhaustive.json"

EXPECTED_COMMANDS = (
    "check", "apply", "verify", "render", "run",
    "config-list", "config-put", "config-delete", "config-test", "config-apply", "config-publish",
)

# 逐项人工核对后的映射：每个 CLI 命令都显式归类，无遗漏、无“CLI-only Definition API 操作”。
MAPPING = {
    "check": {
        "kind": "system_bootstrap", "definition_api_operation": False,
        "ui_controls": ["#wb-validate"], "api": "/api/workbench/validate",
        "note": "配置期阵法+色身+算子线校验；服务端同义校验由工作台校验入口覆盖，CLI 仅用于无服务启动前自检。",
    },
    "apply": {
        "kind": "system_bootstrap", "definition_api_operation": False,
        "ui_controls": ["#wb-apply"], "api": "/api/workbench/body",
        "note": "CLI 首次/离线生成并打印证据；运行期同义保存+生成+应用由工作台应用入口覆盖。",
    },
    "verify": {
        "kind": "system_bootstrap", "definition_api_operation": False,
        "ui_controls": ["#wb-compile"], "api": "/api/workbench/compile",
        "note": "R12 重生成哈希一致性自检；界面配置期编译预览入口同源读取/编译且不改配置。",
    },
    "render": {
        "kind": "system_bootstrap", "definition_api_operation": False,
        "ui_controls": ["#wb-views"], "api": "/api/workbench/views",
        "note": "无终端打印渲染帧摘要；界面运行态只读镜像入口对应运行期视图。",
    },
    "run": {
        "kind": "system_launcher", "definition_api_operation": False,
        "ui_controls": ["#wb-overlay"], "api": "",
        "note": "引擎+终端启动器（唯一启动入口），本身打开界面；不构成 Definition API 的 CLI-only 操作。",
    },
    "config-list": {
        "kind": "definition_api", "definition_api_operation": True,
        "ui_controls": ["#wb-refresh"], "api": "/api/workbench/state",
        "note": "列统一体/加载定义；对应侧栏刷新与工作台状态读取。",
    },
    "config-put": {
        "kind": "definition_api", "definition_api_operation": True,
        "ui_controls": ["#wb-save"], "api": "/api/workbench/body",
        "note": "校验并保存定义/生成产物；对应工作台保存入口。",
    },
    "config-delete": {
        "kind": "definition_api", "definition_api_operation": True,
        "ui_controls": ["#wb-delete"], "api": "/api/workbench/definitions",
        "note": "删除定义；对应工作台删除入口（UI 走 definitions action=deleteDefinition，服务端 /api/workbench/delete 同调 wb.delete_body）。",
    },
    "config-test": {
        "kind": "definition_api", "definition_api_operation": True,
        "ui_controls": ["#wb-test"], "api": "/api/workbench/test",
        "note": "合成 BarEvent 测试；对应工作台测试入口。",
    },
    "config-apply": {
        "kind": "definition_api", "definition_api_operation": True,
        "ui_controls": ["#wb-apply"], "api": "/api/workbench/body",
        "note": "保存+生成+应用到运行期；对应工作台应用入口（payload.apply=true，服务端 apply 端点亦存在）。",
    },
    "config-publish": {
        "kind": "definition_api", "definition_api_operation": True,
        "ui_controls": ["#wb-publish"], "api": "/api/workbench/publish",
        "note": "发布已测试候选（高风险/正式放行须人类审批）；对应工作台发布入口 /api/workbench/publish。",
    },
}


def _run_help(args: list[str]) -> tuple[int, str]:
    proc = subprocess.run([sys.executable, "-X", "utf8", str(CLI), *args],
                          capture_output=True, text=True, encoding="utf-8", timeout=30)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def _subcommands(top_help: str) -> list[str]:
    m = re.search(r"\{([^}]+)\}", top_help)
    if not m:
        return []
    return [x.strip() for x in m.group(1).split(",") if x.strip()]


def build_report() -> dict:
    rc, top_help = _run_help(["--help"])
    cli_commands = sorted(_subcommands(top_help)) if rc == 0 else []
    index_text = INDEX.read_text(encoding="utf-8")
    js_text = WORKBENCH_JS.read_text(encoding="utf-8")
    mapping = {}
    missing_help, ui_missing, api_missing, cli_only = [], [], [], []
    for name in cli_commands:
        row = dict(MAPPING.get(name, {}))
        hrc, hlog = _run_help([name, "--help"])
        row["help_rc"] = hrc
        row["help_lines"] = len([l for l in hlog.splitlines() if l.strip()])
        if hrc != 0:
            missing_help.append(name)
        if not row:
            cli_only.append(name)
            mapping[name] = {"unmapped": True}
            continue
        for ctl in row.get("ui_controls") or []:
            el_id = ctl.lstrip("#")
            if f'id="{el_id}"' not in index_text or el_id not in js_text:
                ui_missing.append({"command": name, "control": ctl})
        api = row.get("api") or ""
        if api and api not in js_text:
            api_missing.append({"command": name, "api": api})
        row["covered_by_ui"] = bool(row.get("ui_controls")) and not any(
            x["command"] == name for x in ui_missing) and not any(x["command"] == name for x in api_missing)
        mapping[name] = row
    missing_mapping = sorted(set(EXPECTED_COMMANDS) - set(mapping))
    return {
        "rule": "所有 Definition API 操作都有界面入口；无 CLI-only 操作（逐项穷举 11 个 CLI 命令）",
        "ok": (rc == 0 and cli_commands == sorted(EXPECTED_COMMANDS) and not missing_mapping
               and not missing_help and not ui_missing and not api_missing and not cli_only
               and all(mapping[n].get("covered_by_ui") for n in cli_commands)),
        "top_help_rc": rc,
        "cli_commands": cli_commands,
        "expected_commands": sorted(EXPECTED_COMMANDS),
        "missing_mapping": missing_mapping,
        "missing_help": missing_help,
        "ui_control_missing": ui_missing,
        "api_reference_missing": api_missing,
        "cli_only_definition_api_ops": cli_only,
        "definition_api_commands": sorted(n for n, r in mapping.items() if r.get("definition_api_operation")),
        "system_bootstrap_or_launcher_commands": sorted(
            n for n, r in mapping.items() if r and not r.get("definition_api_operation")),
        "mapping": mapping,
        "browser_evidence": "v2/evidence/ui-e2e-r18/ui-e2e-evidence.json#39_h2_h25_ui_entries_compile_views_engine_unchanged",
    }


def main() -> int:
    rep = build_report()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": rep["ok"], "commands": len(rep["cli_commands"]), "out": str(OUT)}, ensure_ascii=False))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
