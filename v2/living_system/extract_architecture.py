#!/usr/bin/env python3
"""把《统一体交易系统架构优化文档 v3.0》的表格结构化为 life_architecture.json。

唯一事实源是架构文档原文（Markdown 表格），本脚本只做机械抽取，不增删语义：
- 三界 / 五蕴 / 四大 / 8 字段×五蕴四大 / 五蕴↔五行 / 传统框架↔LC-LF
- 阴阳 14 对 / 五行总表 / 相生 S1–S5 / 相克 K1–K5 / 乘侮病理 / 四时旺衰
- LC-01…LC-13（定义 + 指标/死亡判据 + 正向映射）
- LF-01…LF-15（定义 + 正向映射）与 LC×LF 关系矩阵
- 十环模型 / 约束组 / 42 步关键链路 / 反向索引 / 游离与冗余审计 / 可完善清单 / 优化目标
"""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path
from typing import Any

OUT_PATH = Path(__file__).resolve().parent / "life_architecture.json"
DEFAULT_DOC = Path("/home/user/Doubao/chats/38461967124903170/系统架构优化文档-三界五蕴四大与阴阳五行.md")


def _split_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    # 不拆 \| 转义
    parts = re.split(r"(?<!\\)\|", s)
    return [p.strip().replace("\\|", "|") for p in parts]


def _is_sep(line: str) -> bool:
    s = line.strip()
    return bool(re.match(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?$", s))


def _clean(cell: str) -> str:
    # 保留原 Markdown 行内标记（`code`、**粗体**），前端统一渲染为可读文本
    return cell.strip()


def parse_doc(text: str) -> dict[str, Any]:
    lines = text.splitlines()
    # 表格索引：按出现顺序记录 (起始行, 表头, 行列表)
    tables: list[dict[str, Any]] = []
    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith("|") and i + 1 < len(lines) and _is_sep(lines[i + 1]):
            header = [_clean(c) for c in _split_row(lines[i])]
            rows: list[list[str]] = []
            j = i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                rows.append([_clean(c) for c in _split_row(lines[j])])
                j += 1
            tables.append({"start": i + 1, "header": header, "rows": rows})
            i = j
        else:
            i += 1

    def find_table(head_contains: str, header_has: str | None = None) -> dict[str, Any] | None:
        for t in tables:
            if head_contains in t["header"][0] or any(head_contains in h for h in t["header"]):
                if header_has is None or any(header_has in h for h in t["header"]):
                    return t
        return None

    def dict_rows(t: dict[str, Any] | None) -> list[dict[str, str]]:
        if not t:
            return []
        out = []
        for r in t["rows"]:
            d: dict[str, str] = {}
            for k, v in zip(t["header"], r):
                d[k] = v
            if len(r) > len(t["header"]):
                d["_extra"] = " | ".join(r[len(t["header"]):])
            out.append(d)
        return out

    def find_tables(head_exact: str) -> list[dict[str, Any]]:
        return [t for t in tables if any(h.strip() == head_exact or h.strip().startswith(head_exact) for h in t["header"])]

    res: dict[str, Any] = {}
    res["realms"] = dict_rows(find_table("维度", "欲界"))
    res["skandhas"] = dict_rows(find_table("五蕴", "系统要素"))
    res["skandha_three"] = dict_rows(find_table("受蕴三分"))
    res["elements"] = dict_rows(find_table("四大", "本义"))
    res["element_pathology"] = dict_rows(find_table("病理", "系统表现"))
    res["fields8"] = dict_rows(find_table("8 字段", "五蕴主属"))
    res["confluence"] = dict_rows(find_table("三界", "五蕴"))
    res["skandha_phase"] = dict_rows(find_table("五行", "五蕴"))
    res["framework_life"] = dict_rows(find_table("传统框架", "概念"))
    res["yin_yang"] = dict_rows(find_table("#", "阴侧"))
    res["yin_yang_balance"] = dict_rows(find_table("指标", "阴侧计量"))
    res["five_phases"] = dict_rows(find_table("五行", "本义 / 职能"))
    res["sheng"] = dict_rows(find_table("#", "相生"))
    res["ke"] = dict_rows(find_table("#", "相克"))
    res["pathology"] = dict_rows(find_table("#", "类型"))
    res["seasons"] = dict_rows(find_table("时节"))
    # LC / LF
    res["lc"] = dict_rows(find_table("LC ID", "条件"))
    res["lc_metrics"] = dict_rows(find_table("LC ID", "直接可测指标"))
    res["lf"] = dict_rows(find_table("LF ID", "特征/能力"))
    res["lc_forward"] = dict_rows(find_table("源 ID", "条件/特征"))
    # LF 正向表与 LC 正向表表头相同，第一张是 LC，第二张是 LF
    fwd = find_tables("源 ID")
    if len(fwd) >= 2:
        res["lf_forward"] = dict_rows(fwd[1])
        res["lc_forward"] = dict_rows(fwd[0])
    # 附-1 十环模型
    res["ten_rings"] = dict_rows(find_table("编号", "生命环"))
    res["constraint_groups"] = dict_rows(find_table("约束组", "条数"))
    res["key_chain_doc"] = dict_rows(find_table("步", "阶段"))
    res["free_redundant"] = dict_rows(find_table("ID", "文件:行"))
    res["improvements"] = dict_rows(find_table("优先级", "缺口/冗余"))
    res["optimization_goals"] = dict_rows(find_table("编号", "优先级"))
    # 反向索引 附-6
    res["reverse_index"] = dict_rows(find_table("主环", "运行体模块数"))
    # LC×LF 矩阵：LF ＼ LC
    for t in tables:
        if any("LF" in h and "LC" in h for h in t["header"][:1]):
            cols = [c for c in t["header"][1:] if c.strip()]
            rows = []
            for r in t["rows"]:
                if not r:
                    continue
                label = r[0]
                m = re.match(r"(LF-\d+)\s*(.*)", label)
                fid = m.group(1) if m else label
                fname = m.group(2).strip() if m else ""
                cells = {}
                for c, v in zip(cols, r[1:]):
                    lc_id = c if c.startswith("LC-") else f"LC-{int(c):02d}" if c.isdigit() else c
                    cells[lc_id] = v
                rows.append({"id": fid, "name": fname or label, "cells": cells})
            res["lf_matrix"] = {"lc_ids": [f"LC-{int(c):02d}" if c.isdigit() else c for c in cols], "rows": rows}
            break
    # 五环（5.3.3 mermaid 文本直接给出）
    res["five_loops"] = [
        {"key": "代谢环", "lc_lf": "LC-05 / LF-01,02,03,13", "desc": "获取-转化-储存-分配-排废"},
        {"key": "边界环", "lc_lf": "LC-03,08 / LF-07", "desc": "选择通透·识别防御"},
        {"key": "信息环", "lc_lf": "LC-07,13 / LF-04,08", "desc": "感知-识别-记忆-身份"},
        {"key": "调控环", "lc_lf": "LC-06,09 / LF-05,06,12", "desc": "稳态-反馈-修复-韧性"},
        {"key": "演化环", "lc_lf": "LC-10,11,12 / LF-10,11,14,15", "desc": "构型-复制-变异-选择-退役"},
    ]
    res["counts"] = {
        "realms": len(res["realms"]), "skandhas": len(res["skandhas"]), "elements": len(res["elements"]),
        "fields8": len(res["fields8"]), "yin_yang": len(res["yin_yang"]), "five_phases": len(res["five_phases"]),
        "sheng": len(res["sheng"]), "ke": len(res["ke"]), "pathology": len(res["pathology"]),
        "lc": len(res["lc"]), "lf": len(res["lf"]), "ten_rings": len(res["ten_rings"]),
        "constraint_groups": len(res["constraint_groups"]), "key_chain": len(res["key_chain_doc"]),
        "improvements": len(res["improvements"]),
    }
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", default=str(DEFAULT_DOC))
    ap.add_argument("--out", default=str(OUT_PATH))
    args = ap.parse_args()
    doc = Path(args.doc)
    text = doc.read_text(encoding="utf-8")
    data = parse_doc(text)
    data["_meta"] = {
        "source_doc": doc.name,
        "version": "3.0",
        "extracted_at": time.time(),
        "note": "机械抽取自架构文档 Markdown 表格；未改写语义。",
    }
    Path(args.out).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"ok": True, "out": args.out, "counts": data["counts"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())