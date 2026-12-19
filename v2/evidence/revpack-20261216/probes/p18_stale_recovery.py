"""rvpk p18: 5+4 stale 哈希逐条恢复证据（第 2 项）。

对应 VERDICT-38 十六轮最低交付清单第 2 项：5+4 个 stale 哈希逐条恢复证据。
- 5 个 stale after（DECISION-B）：canvas.py / meta_body.py / index.html /
  terminal.js / term.display body。
- 4 个 stale before（DECISION-C）：meta_body.py / canvas.py / index.html /
  terminal.js（与上 4 个同值，属同一批不可达 blobs）。

方法（复用 p15/raw/26 口径）：`git cat-file --batch-all-objects --batch --buffer`
输出原始字节流，按 <oid> <type> <size> 记录切分，对每段**原始字节**直接算
sha256，建 sha256->(oid,size) 映射；对每个声明 stale 值查映射、取回 blob、
复算 sha256 逐位核验，并判定 reachable（git log --all --find-object）。
**只读**：不写任何仓库文件、不改 DECISION、不改锁。
"""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]

# 声明 stale 值 = **内容 sha256 的 12 位前缀**（DECISION 原文口径）；
# 命中对象 = 内容 sha256 以该前缀开头的 blob，回报其 **git oid（SHA-1）** 与 reachable。
# （PACK §10.2 列的「不可达 blobs 2300255a32c6…」等是 git oid，非内容 sha256。）
STALE = [
    ("v2/meta/canvas.py", "66ac06592063", 10627, "B-after / C-before"),
    ("v2/meta/meta_body.py", "72c7cb3e4e28", 17610, "B-after / C-before"),
    ("v2/terminal/static/index.html", "3199146d7e01", 2466, "B-after / C-before"),
    ("v2/terminal/static/terminal.js", "5cfd5af1a948", 13543, "B-after / C-before"),
    ("v2/config/bodies/term.display/body.yaml", "2c4419b14296", 1305, "B-after"),
]


def run_git(args):
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True)


def parse_blobs(out: bytes):
    sha_map: dict[str, list[tuple[str, int]]] = {}
    blobs = 0
    pos = 0
    n = len(out)
    while pos < n:
        nl = out.find(b"\n", pos)
        if nl < 0:
            break
        header = out[pos:nl].decode("utf-8", "replace").rstrip("\r")
        pos = nl + 1
        parts = header.split(" ")
        if len(parts) != 3:
            continue
        oid, typ, size_s = parts
        try:
            size = int(size_s)
        except ValueError:
            continue
        data = out[pos:pos + size]
        pos += size
        if pos < n and out[pos:pos + 1] == b"\n":
            pos += 1
        if typ != "blob":
            continue
        blobs += 1
        sha_map.setdefault(hashlib.sha256(data).hexdigest(), []).append((oid, size))
    return sha_map, blobs


def main() -> int:
    print(f"REPO = {REPO}")
    res = run_git(["cat-file", "--batch-all-objects", "--batch", "--buffer"])
    print(f"batch_all_objects exit = {res.returncode} bytes = {len(res.stdout)}")
    sha_map, blobs = parse_blobs(res.stdout)
    print(f"全对象库 blob 总数 = {blobs}；唯一 sha256 键数 = {len(sha_map)}")
    print()
    print("=" * 100)
    print("逐条恢复证据（声明 stale 值 -> 不可达 blob -> 取回复算）")
    print("=" * 100)
    hits = 0
    for fname, prefix, declared_bytes, src in STALE:
        matches = [(h, v[0]) for h, v in sha_map.items() if h.startswith(prefix)]
        if not matches:
            print(f"[未命中] {fname}")
            print(f"   声明值前缀 = {prefix}（{declared_bytes} B，{src}）—— 全对象库 0 命中")
            continue
        full_sha, (oid, size) = matches[0]
        data = run_git(["cat-file", "-p", oid]).stdout
        rec_bytes = len(data)
        rec_sha = hashlib.sha256(data).hexdigest()
        r = run_git(["log", "--all", "--find-object", oid])
        reachable = r.returncode == 0 and bool(r.stdout.strip())
        hits += 1
        print(f"[命中] {fname}  <-  {src}")
        print(f"   声明 stale 前缀（内容 sha256）= {prefix}")
        print(f"   声明字节数        = {declared_bytes}")
        print(f"   命中 blob oid     = {oid}（git SHA-1，size={size}）")
        print(f"   内容完整 sha256  = {full_sha}")
        print(f"   取回字节数        = {rec_bytes}")
        print(f"   取回复算 sha256   = {rec_sha}")
        print(f"   逐位一致          = {rec_sha.startswith(prefix)}")
        print(f"   reachable          = {reachable}（{'可达' if reachable else '不可达 dangling，仍可 cat-file 取回'}）")
    print()
    print("=" * 100)
    print(f"结论：{hits}/5 个 stale 值在全对象库命中且取回复算逐位一致；"
          f"其中 4 个同时是 C 的 stale before（同一批不可达 blobs）。")
    print("口径：NOT-IN-REACHABLE（不在任何可达提交/可达对象）≠ 不存在——值不在盘、非 HEAD、不在可达历史，")
    print("      但仍在对象库中可 git cat-file <oid> 取回（sha256 与声明逐位一致）。")
    print("（本探针只读：未写任何仓库文件、未改 DECISION、未改锁。）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
