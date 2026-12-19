"""T2-8 逐字节比对器 + 分辨力自检（5 变异体 + 1 阴性对照）。

不 import v2.* 任何代码：独立编码器见 t28-indep-encoder.py。
用法：python v2/evidence/audit/t28-compare.py
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_encoder():
    path = Path(__file__).with_name("t28-indep-encoder.py")
    spec = importlib.util.spec_from_file_location("t28_indep", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ENC = _load_encoder()


def first_diff(a: bytes, b: bytes):
    n = min(len(a), len(b))
    for i in range(n):
        if a[i] != b[i]:
            return i
    if len(a) != len(b):
        return n
    return -1


def show(data: bytes, at: int, span: int = 40) -> str:
    lo = max(0, at - span)
    hi = min(len(data), at + span)
    return f"bytes[{lo}:{hi}] hex={data[lo:hi].hex()}  text={data[lo:hi]!r}"


def compare(expected: bytes, actual: bytes) -> dict:
    off = first_diff(expected, actual)
    return {
        "equal": off == -1,
        "offset": off,
        "len_expected": len(expected),
        "len_actual": len(actual),
    }


def main() -> int:
    bodies = ENC.load_bodies(ROOT)
    art_dir = ROOT / "artifacts"
    print("=" * 100)
    print("§3 逐字节比对：工作区实际产物  vs  独立编码器产物")
    print("=" * 100)
    print(f"{'id':<24}{'头4行':<8}{'空白':<6}{'JSON':<8}{'hash行':<8}{'字节(实/独)':<18}{'结论'}")
    results = {}
    for body in bodies:
        bid = body.get("id")
        definition = ENC.assemble_independent(body)
        src = ENC.artifact_source(body, definition)
        h = ENC.sha256_hex(src.encode("utf-8"))
        mine = f"{src}hash: sha256:{h}\n".encode("utf-8")
        path = art_dir / f"{bid}.generated.txt"
        real = path.read_bytes()
        results[bid] = (mine, real)
        r = compare(mine, real)

        head_mine = src.split("\n")[:4]
        head_real = real.split(b"\n")[:4]
        head_ok = [x.encode("utf-8") for x in head_mine] == head_real
        blank_ok = src.split("\n")[4] == "" and real.split(b"\n")[4] == b""
        body_mine = "\n".join(src.split("\n")[5:6])
        body_real = real.split(b"\n")[5].decode("utf-8")
        json_ok = body_mine == body_real
        hash_mine = f"hash: sha256:{h}".encode()
        hash_real = b"\n".join(real.split(b"\n")[6:]).strip()
        hash_ok = hash_mine == hash_real
        print(f"{bid:<24}{'OK' if head_ok else 'DIFF':<8}{'OK' if blank_ok else 'DIFF':<6}"
              f"{'OK' if json_ok else 'DIFF':<8}{'OK' if hash_ok else 'DIFF':<8}"
              f"{len(real)}/{len(mine):<12}{'一致' if r['equal'] else '不一致'}")
        if not r["equal"]:
            print(f"    首个差异 @ offset {r['offset']}")
            print(f"      实际: {show(real, r['offset'])}")
            print(f"      独立: {show(mine, r['offset'])}")

    ok = sum(1 for bid, (m, r) in results.items() if compare(m, r)["equal"])
    print(f"\n合计：{ok}/{len(results)} 逐字节一致")

    # ---------------------------------------------------------------- §4 hash 行自洽
    print("\n" + "=" * 100)
    print("§7 hash 行自洽性：声明的 hash 是否 == 该文件正文（不含 hash 行）的实际 sha256")
    print("=" * 100)
    self_ok = 0
    for bid, (mine, real) in results.items():
        cut = real.rfind(b"\nhash: sha256:")
        content = real[: cut + 1]
        declared = real[cut + 1:].decode().strip().split("sha256:")[-1]
        actual = ENC.sha256_hex(content)
        same = declared == actual
        self_ok += same
        print(f"  {bid:<24} declared={declared[:16]}…  recomputed={actual[:16]}…  {'OK' if same else 'MISMATCH'}")
    print(f"合计：{self_ok}/{len(results)} 自洽")

    # ---------------------------------------------------------------- §6 分辨力自检
    print("\n" + "=" * 100)
    print("§6 分辨力自检（比对器必须对变异体判不一致、对原样判一致）")
    print("=" * 100)
    base_bid = "calc.ma20"
    mine, real = results[base_bid]
    text = real.decode("utf-8")
    mutants = {}
    # ① 改一个字节
    m = bytearray(real)
    idx = m.find(b'"id":"calc.ma20"')
    m[idx + 6] = ord("X")
    mutants["① 改一个字节"] = bytes(m)
    # ② 换一个键序
    mutants["② 换一个键序"] = text.replace('{"children":[],"definition":', '{"definition":').replace(
        '"source":"bodies\\calc.ma20\\body.yaml"}', '"source":"bodies\\calc.ma20\\body.yaml"},"children":[]}'
    ).encode()
    # ③ null -> 字符串 None
    mutants["③ null→\"None\""] = text.replace('"filter":null', '"filter":"None"').encode()
    # ④ 换一个换行符
    mutants["④ LF→CRLF(第1行)"] = text.replace("\n", "\r\n", 1).encode()
    # ⑤ 删掉一个字段
    mutants["⑤ 删一个字段"] = text.replace('"role":"算子",', "").encode()
    # 阴性对照
    mutants["⑥ 阴性对照（原样）"] = real

    print(f"{'变异体':<24}{'判定':<12}{'期望':<10}{'结论'}")
    all_good = True
    for name, data in mutants.items():
        r = compare(mine, data)
        want_equal = name.startswith("⑥")
        verdict = "一致" if r["equal"] else "不一致"
        expect = "一致" if want_equal else "不一致"
        good = (r["equal"] == want_equal)
        all_good = all_good and good
        extra = "" if r["equal"] else f" @off {r['offset']}"
        print(f"{name:<24}{verdict + extra:<12}{expect:<10}{'OK' if good else 'FAIL'}")
    print(f"\n分辨力自检：{'6/6 全过' if all_good else '存在 FAIL'}")

    # ---------------------------------------------------------------- §5 换行符统计
    print("\n" + "=" * 100)
    print("§5 换行符统计（原始字节）")
    print("=" * 100)
    print(f"{'id':<24}{'CRLF':<8}{'LF':<8}{'总行数'}")
    for bid, (_, real) in results.items():
        crlf = real.count(b"\r\n")
        lf = real.count(b"\n") - crlf
        print(f"{bid:<24}{crlf:<8}{lf:<8}{crlf + lf}")
    return 0 if (ok == len(results) and all_good and self_ok == len(results)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
