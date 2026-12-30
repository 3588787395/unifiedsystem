#!/usr/bin/env python3
"""四入口独立子进程工作器（新 Program 定义 API）：cli / api / ai / ui 同配置同哈希。"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from v2.meta.definition_api import ALLOWED_PATCH_KEYS, AI_FORBIDDEN_KEYS, DefinitionAPI
from v2.tools.program_workbench_app import WorkbenchSession, serve

PROGRAMS = ROOT / "v2/resources/programs"
AI_TOP_KEYS = {"body_id", "id", "patch", "reason", "publish"}


def ai_payload_violation(payload: dict) -> str | None:
    """AI 入口白名单：仅允许 BodySpec 事务载荷，拒绝旁路字段/深层禁用键。"""
    extra = sorted(set(payload) - AI_TOP_KEYS)
    if extra:
        return f"AI 白名单拒绝：顶层字段不在白名单 {extra}"
    patch = payload.get("patch") or {}
    if not isinstance(patch, dict):
        return "AI 白名单拒绝：patch 必须是对象"
    extra_patch = sorted(set(patch) - ALLOWED_PATCH_KEYS)
    if extra_patch:
        return f"AI 白名单拒绝：patch 字段不在白名单 {extra_patch}"
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    for bad in AI_FORBIDDEN_KEYS:
        if f'"{bad}"' in text:
            return f"AI 白名单拒绝：禁止触及 {bad}"
    return None


def _result(entry: str, res: dict) -> dict:
    return {"ok": bool(res.get("ok")), "entry": entry, "plan_hash": res.get("plan_hash"),
            "artifact_hash": res.get("artifact_hash"), "config_digest": res.get("config_digest"),
            "token": res.get("token"), "source": res.get("source"),
            "lifecycle": res.get("lifecycle"), "steps": res.get("steps"), "issues": res.get("issues")}


def run(entry: str, cfg: Path, payload: dict, programs_dir: Path = PROGRAMS) -> dict:
    body_id = str(payload.get("body_id") or "")
    patch = payload.get("patch") or {}
    if entry in ("cli", "ai"):
        if entry == "ai":
            err = ai_payload_violation(payload)
            if err:
                return _result(entry, {"ok": False, "source": "agent", "issues": [err]})
        session = WorkbenchSession(cfg, programs_dir=programs_dir)
        api = DefinitionAPI(session, source=("agent" if entry == "ai" else "cli"), actor=entry)
        if entry == "ai":
            session._audit_event("ai_request", {"body_id": body_id, "payload_keys": sorted(payload)})
        return _result(entry, api.runPipeline(body_id, patch))
    if entry == "api":
        server, _session, _thread = serve(cfg, programs_dir=programs_dir, port=0)
        url = f"http://127.0.0.1:{server.server_address[1]}/api/definition"
        try:
            req = urllib.request.Request(url, data=json.dumps({
                "method": "runPipeline", "body_id": body_id, "patch": patch,
                "source": "api", "actor": "api-user",
            }).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=60) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            return _result(entry, res)
        finally:
            server.shutdown(); server.server_close()
    if entry == "ui":
        from playwright.sync_api import sync_playwright
        server, _session, _thread = serve(cfg, programs_dir=programs_dir, port=0)
        url = f"http://127.0.0.1:{server.server_address[1]}/"
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True, executable_path="/usr/local/bin/chromium", args=["--no-sandbox"])
                page = browser.new_page()
                page.goto(url)
                page.wait_for_function("window.__renderPerf && window.__renderPerf.seq>=1")
                page.click('#wf-tabs button[data-wf="def"]')
                page.wait_for_selector("#def-limit")
                page.fill("#def-body", body_id)
                patches = patch.get("params") or {}
                if "limit" in patches:
                    page.fill("#def-limit", str(patches["limit"]))
                page.click("#btn-def-run")
                page.wait_for_function("window.__defResult && window.__defResult.steps")
                res = page.evaluate("window.__defResult")
                browser.close()
            return _result(entry, res)
        finally:
            server.shutdown(); server.server_close()
    raise ValueError(f"未知入口: {entry}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--entry", required=True, choices=["cli", "api", "ai", "ui"])
    ap.add_argument("--config-dir", required=True)
    ap.add_argument("--payload-file", required=True)
    args = ap.parse_args()
    payload = json.loads(Path(args.payload_file).read_text(encoding="utf-8"))
    out = run(args.entry, Path(args.config_dir), payload)
    out["pid"] = __import__("os").getpid()
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
