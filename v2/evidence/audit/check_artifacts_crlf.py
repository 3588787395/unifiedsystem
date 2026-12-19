import sys
from pathlib import Path

CRLF = b"\r\n"


def main() -> int:
    for path in sorted(Path("v2/artifacts").glob("*.generated.txt")):
        blob = path.read_bytes()
        count = blob.count(CRLF)
        print("%-34s bytes=%5d CRLF=%d" % (path.name, len(blob), count))
    return 0


if __name__ == "__main__":
    sys.exit(main())
