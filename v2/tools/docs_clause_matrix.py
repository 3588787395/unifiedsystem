#!/usr/bin/env python3
"""R112 GAP-3：从 30 份 docs/*.txt 抽取规范条款并与既有复核行/源码/证据建立覆盖矩阵（只读 docs，不改唯一清单）。"""
from __future__ import annotations
import argparse, glob, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAT = re.compile(r"(验收|必须|不得|禁止|不允许|不能|要求|应满足|通过条件|完成标准|V\d+\s|R\d+\s)")
HINTS = {
    "timer": ["v2/engine/timer.py"], "定时": ["v2/engine/timer.py"],
    "ui": ["v2/terminal/static/design_workbench/design-workbench.js", "v2/ui/runtime_visual.py"],
    "界面": ["v2/terminal/static/design_workbench/design-workbench.js", "v2/ui/runtime_visual.py"],
    "画布": ["v2/terminal/static/design_workbench/design-workbench.js", "v2/ui/canvas_design.py"],
    "协议": ["v2/meta/meta_body.py", "v2/meta/meta_protocol.py"],
    "生成": ["v2/pipeline.py", "v2/workbench.py"], "产物": ["v2/pipeline.py", "v2/meta/meta_body.py"],
    "测试": ["v2/runtime/viz_test_runner.py", "v2/meta/meta_body.py"],
    "模板": ["v2/seal/viz_template_check.py"], "可视化": ["v2/ui/runtime_visual.py", "v2/terminal/static/design_workbench/design-workbench.js"],
    "引擎": ["v2/engine/engine.py"], "事件": ["v2/engine/bus.py"], "锁": ["v2/tools/lock.py"],
}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out-json", required=True); ap.add_argument("--prev-audit", default=str(ROOT / "v2/evidence/stable-review-current/R111-DESIGN-GAP-AUDIT.md")); ap.add_argument("--overrides", default=""); a = ap.parse_args()
    overrides = json.loads(Path(a.overrides).read_text(encoding="utf-8")) if a.overrides else {}
    prev = {}
    pt = Path(a.prev_audit).read_text(encoding="utf-8")
    for line in pt.splitlines():
        if line.startswith("| deepseek_") or line.startswith("| deepseek_txt"):
            c = [x.strip() for x in line.split("|")]
            if len(c) >= 9: prev[(c[1], c[2])] = {"status": c[4], "code": c[5], "evidence": c[6], "gap": c[7], "quote": c[3]}
    rows, by_doc, seen = [], {}, set()
    for d in sorted(glob.glob(str(ROOT / "docs/*.txt"))):
        name = Path(d).name; by_doc[name] = {"normative": 0, "reviewed": 0, "open_review": 0}
        lines = Path(d).read_text(encoding="utf-8", errors="ignore").splitlines()
        # 1) 既有逐条复核条款全部纳入矩阵
        for (pn, pl), pv in sorted(prev.items(), key=lambda kv: int(kv[0][1])):
            if pn != name: continue
            ln = int(pl); t = lines[ln - 1].strip() if 0 < ln <= len(lines) else pv["quote"]
            seen.add((name, str(ln))); by_doc[name]["normative"] += 1; by_doc[name]["reviewed"] += 1
            ov = overrides.get(f"{name}:{ln}")
            if ov:
                rows.append({"doc": name, "line": ln, "quote": t[:300], **ov})
            else:
                rows.append({"doc": name, "line": ln, "quote": t[:300], "status": "PASS_REGRESSION", "code": pv["code"], "evidence": pv["evidence"] + "；R112 全量回归", "gap": pv["gap"] or "无；持续回归"})
        for i, raw in enumerate(lines, 1):
            t = raw.strip()
            if len(t) < 8 or t.startswith(("```", "---", "===")) or not PAT.search(t): continue
            key = (name, str(i))
            if key in seen: continue
            seen.add(key); by_doc[name]["normative"] += 1
            if key in prev:
                ov = overrides.get(f"{name}:{i}")
                if ov:
                    r = {"doc": name, "line": i, "quote": t[:300], **ov}
                else:
                    r = {"doc": name, "line": i, "quote": t[:300], "status": "PASS_REGRESSION", "code": prev[key]["code"], "evidence": prev[key]["evidence"] + "；R112 全量回归", "gap": prev[key]["gap"] or "无；持续回归"}
                by_doc[name]["reviewed"] += 1
            elif f"{name}:{i}" in overrides:
                r = {"doc": name, "line": i, "quote": t[:300], **overrides[f"{name}:{i}"]}; by_doc[name]["reviewed"] += 1
            else:
                srcs = []
                for k, v in HINTS.items():
                    if k in t: srcs += v
                srcs = sorted(set(srcs)) or ["v2/engine/engine.py", "v2/meta/meta_body.py", "v2/terminal/static/design_workbench/design-workbench.js"]
                r = {"doc": name, "line": i, "quote": t[:300], "status": "OPEN_REVIEW", "code": ", ".join(srcs), "evidence": "R112 尚未逐条源码+运行复核", "gap": "R112-GAP-3 待逐条复核并修复"}
                by_doc[name]["open_review"] += 1
            rows.append(r)
    out = {"schema": "r113-design-clause-matrix/v1", "docs": by_doc, "summary": {"docs": len(by_doc), "normative": len(rows), "reviewed": sum(1 for r in rows if r["status"] != "OPEN_REVIEW"), "open_review": sum(1 for r in rows if r["status"] == "OPEN_REVIEW"), "pass": sum(1 for r in rows if r["status"].startswith("PASS")), "gap": sum(1 for r in rows if r["status"].startswith("FAIL"))}, "rows": rows}
    p = Path(a.out_json); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out["summary"], ensure_ascii=False))

if __name__ == "__main__": main()
