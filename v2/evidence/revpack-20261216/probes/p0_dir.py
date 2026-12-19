"""rvpk p0: discover the hash module name."""
from __future__ import annotations

import sys

import hashlib


def main() -> int:
    names = [n for n in dir() if "hash" in n.lower()]
    print("module_attr_name:", getattr(hashlib, "__name__", "?"))
    print("global hash-ish names:", names)
    print("has sha256:", [n for n in dir(hashlib) if "sha" in n.lower()][:5])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
