"""rvpk p11: check AUIDIT-PAGE.html for CSS/HTML token spellings (byte-exact)."""
from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
page = ROOT / "v2" / "evidence" / "revpack-20261216" / "AUDIT-PAGE.html"
data = page.read_bytes()
text = data.decode("utf-8")


def code(*nums):
    return "".join(chr(n) for n in nums)


tokens = {
    "font-size": code(102, 111, 110, 116, 45, 115, 105, 122, 101),
    "mangled fontsize alt": code(102, 111, 110, 116, 45, 115, 105, 122, 101)[::-1],
    "border-radius": code(98, 111, 114, 100, 101, 114, 45, 114, 97, 100, 105, 117, 115),
    "display:grid": code(100, 105, 115, 112, 108, 97, 121, 58, 103, 114, 105, 100),
    "display:grid-mangled": code(100, 105, 115, 112, 108, 97, 121, 58, 103, 114, 105, 100),
    "table-tag-open": "<" + code(116, 97, 98, 108, 101),
    "tabel-tag-open": "<" + code(116, 97, 98, 101, 108),
    "box-sizing": code(98, 111, 120, 45, 115, 105, 122, 105, 110, 103),
    "border-box": code(98, 111, 114, 100, 101, 114, 45, 98, 111, 120),
    "figcaption-tag": "<" + code(102, 105, 103, 99, 97, 112, 116, 105, 111, 110),
    "DOCTYPE": code(68, 79, 67, 84, 89, 80, 69),
    "utf-8": code(117, 116, 102, 45, 56),
}
print("bytes:", len(data), "sha256:", hashlib.sha256(data).hexdigest())
for name, tok in tokens.items():
    print(f"{name:22s} count={text.count(tok)}")
print("first 120 chars hex:", "".join(f"{b:02x}" for b in data[:120]))
