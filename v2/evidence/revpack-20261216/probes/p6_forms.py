"""rvpk p6: 32-form per-item review (document table parsed directly from the docs vs implementation vs formation).

Read-only. Prints 32 rows + summary.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
DOC = ROOT / "docs" / "deepseek_txt_20261212_fd6d81.txt"
sys.path.insert(0, str(ROOT / "v2" / "tests"))

from v2.core.protocol import (  # noqa: E402
    FORM_BIT,
    FORM_NAMES,
    decode_bits,
    form_is_legal,
    form_label,
    form_number,
    form_table,
)
from conftest import run_validate  # noqa: E402

FIELDS = ("state", "subscribe", "produce", "timer", "children")


def parse_doc() -> dict[int, dict]:
    text = DOC.read_text(encoding="utf-8")
    rows: dict[int, dict] = {}
    for line in text.splitlines():
        if "│ F" not in line and "| F" not in line:
            continue
        parts = [p.strip() for p in line.split("│")]
        if len(parts) < 9:
            continue
        code = parts[1]
        if len(code) != 3 or not code.startswith("F") or not code[1:].isdigit():
            continue
        n = int(code[1:])
        rows[n] = {
            "vals": parts[2:7],
            "label": parts[7],
            "legal": ("合法" in parts[8]) and not ("非法" in parts[8]),
            "raw": parts[8],
        }
    return rows


def _body_for(n: int, streams: set[str]) -> dict:
    bits = decode_bits(n)
    body: dict = {"id": f"probe.form{n:02d}", "role": "探针", "version": "1.0.0", "fn": "probe.fn"}
    if bits["state"]:
        body["state"] = {"schema": "probe.s", "version": "1.0.0"}
    if bits["subscribe"]:
        body["subscribe"] = [{"stream": sorted(streams)[0]}]
    if bits["produce"]:
        body["produce"] = [{"stream": "probe.out", "payload": "snapshot"}]
    if bits["timer"]:
        body["timer"] = [{"kind": "tick", "interval": 1, "end_time": "inf"}]
    if bits["children"]:
        body["children"] = [
            {
                "id": f"probe.form{n:02d}.c0",
                "fn": "probe.fn",
                "subscribe": [{"stream": sorted(streams)[0]}],
                "ui": {"title": "t", "fn": "f", "in_port": {"field": "subscribe"}},
            }
        ]
    ui = {"title": "t", "fn": "f"}
    if bits["state"]:
        ui["state"] = {"field": "state"}
    if bits["subscribe"]:
        ui["in_port"] = {"field": "subscribe"}
    if bits["produce"]:
        ui["out_port"] = {"field": "produce"}
    if bits["timer"]:
        ui["timer"] = {"field": "timer"}
    if bits["children"]:
        ui["children"] = {"field": "children"}
    body["ui"] = ui
    return body


def formation_probe(n: int, legal: bool) -> tuple[str, str]:
    if legal:
        streams = {"probe.in", "probe.out"}
        cfg = {
            "streams": [{"name": "probe.in"}, {"name": "probe.out"}],
            "bodies": [_body_for(n, streams)],
            "external_producers": {"probe.in": "fixture"},
        }
    else:
        streams = {"probe.in"}
        cfg = {
            "streams": [{"name": "probe.in"}],
            "bodies": [_body_for(n, streams)],
            "external_producers": {"probe.in": "fixture"},
        }
    res = run_validate(cfg, streams)
    ok = res.get("ok")
    rules = ",".join(res.get("rules", []))
    form = res.get("forms", {}).get(f"probe.form{n:02d}", "-")
    return ("ok" if ok else "reject"), f"form={form} rules=[{rules}]"


def main() -> int:
    print(f"doc = {DOC}")
    print(f"doc_mtime = {DOC.stat().st_mtime}")
    doc = parse_doc()
    print(f"doc rows parsed = {len(doc)}  numbers = {sorted(doc)}")
    print(f"FORM_BIT = {FORM_BIT}")
    print()
    legal_doc = [n for n in sorted(doc) if doc[n]["legal"]]
    illegal_doc = [n for n in sorted(doc) if not doc[n]["legal"]]
    print(f"doc legal = {len(legal_doc)}  illegal = {illegal_doc}  (labels: {[(n, doc[n]['label']) for n in illegal_doc]})")
    print()

    hdr = "form | state sub pro tim chi (doc) | form_number | decode_bits | legal: doc/impl | label: doc / impl | formation"
    print(hdr)
    print("-" * len(hdr))

    mism_number = []
    mism_bits = []
    mism_legal = []
    mism_label = []
    mism_form = []
    for n in range(32):
        row = doc.get(n)
        body = {f: ({"v": 1} if row["vals"][i] == "有" else None) for i, f in enumerate(FIELDS)}
        got_n = form_number(body)
        bits = decode_bits(n)
        dec = [("有" if bits[f] else "无") for f in FIELDS]
        implied_legal = form_is_legal(n)
        impl_label = form_label(n)
        if got_n != n:
            mism_number.append(n)
        if dec != row["vals"]:
            mism_bits.append(n)
        if implied_legal != row["legal"]:
            mism_legal.append(n)
        if impl_label != row["label"]:
            mism_label.append(n)
        fstate, finfo = formation_probe(n, row["legal"])
        expect = "ok" if row["legal"] else "reject"
        if fstate != expect:
            mism_form.append((n, fstate, finfo))
        flag = "OK " if (got_n == n and dec == row["vals"] and implied_legal == row["legal"] and impl_label == row["label"] and fstate == expect) else "DIF"
        print(
            f"F{n:02d} | {' '.join(row['vals'])} | {got_n:>2} | {' '.join(dec)} | "
            f"{'合法' if row['legal'] else '非法'}/{'合法' if implied_legal else '非法'} | "
            f"{row['label']} / {impl_label} | {fstate} {finfo} | {flag}"
        )

    print()
    print("== summary ==")
    print(f"rows parsed from doc = {len(doc)} / 32")
    print(f"form_number mismatches (impl vs doc row number): {len(mism_number)} {mism_number}")
    print(f"decode_bits mismatches (impl bits vs doc hashes): {len(mism_bits)} {mism_bits}")
    print(f"legal flag mismatches: {len(mism_legal)} {mism_legal}")
    print(f"label mismatches: {len(mism_label)} {mism_label}")
    print(f"  -> doc labels for theese: {[(n, doc[n]['label'], form_label(n)) for n in mism_label]}")
    print(f"formation mismatches: {len(mism_form)} {mism_form}")
    table = form_table()
    print(f"form_table() rows = {len(table)}; form names = {[r['form'] for r in table][:1]}..{[r['form'] for r in table][-1:]}")
    print(f"form_table() illegal = {[r['form'] for r in table if not r['legal']]}")
    print(f"form_table() name keys = {sorted(table[0].keys())}")
    print(f"FORM_NAMES count = {len(FORM_NAMES)}; has 0/16 keys: {0 in FOM_NAMES if False else (0 in FORM_NAMES, 16 in FORM_NAMES)}")
    print(f"FORM_NAMES[0]={FORM_NAMES.get(0, '<absent>')!r} FORM_NAMES[16]={FORM_NAMES.get(16, '<absent>')!r}")
    # meta: wrong bit order reprodution count
    wrong = {"state": 1, "subscribe": 2, "produce": 4, "timer": 8, "children": 16}
    repro = 0
    for n in range(32):
        row = doc[n]
        body = {f: ({"v": 1} if row["vals"][i] == "有" else None) for i, f in enumerate(FIELDS)}
        if sum(w for f, w in wrong.items() if body[f]) == n:
            repro += 1
    print(f"wrong(column-order) bit weights reproduce {repro}/32 of doc rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
