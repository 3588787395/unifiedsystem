"""Read-only: verify every (file, line-range) cited in AUDIT-REPORT.md §2.2.1 contains the quoted substring."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DOCS = ROOT / "docs"

# (relpath, start_line, end_line, expected_substring)
CHECKS = [
    ("deepseek_txt_20261212_379502.txt", 138, 139, "不可无视背压"),
    ("deepseek_txt_20261212_379502.txt", 138, 139, "按流契约声明"),
    ("deepseek_txt_20261212_379502.txt", 144, 145, "结构性保证"),
    ("deepseek_txt_20261212_379502.txt", 144, 145, "事件不投递"),
    ("deepseek_txt_20261212_379502.txt", 39, 39, "backpressure?"),
    ("deepseek_text_20261107_8121c1.txt", 49, 49, "背压"),
    ("deepseek_text_20261107_8121c1.txt", 792, 792, "F-STR-02"),
    ("deepseek_text_20261107_8121c1.txt", 793, 793, "F-STR-03"),
    ("deepseek_text_20261107_8121c1.txt", 794, 794, "F-STR-04"),
    ("deepseek_text_20261107_8121c1.txt", 796, 796, "F-STR-06"),
    ("deepseek_text_20261107_8121c1.txt", 807, 807, "F-OP-06"),
    ("deepseek_text_20261107_8121c1.txt", 925, 925, "F-OBS-01"),
    ("deepseek_text_20261107_8121c1.txt", 1091, 1091, "N-04"),
    ("deepseek_text_20261107_8121c1.txt", 210, 210, "引擎只做五件事"),
    ("deepseek_text_20261107_8121c1.txt", 565, 565, "背压"),
    ("deepseek_text_20261107_8121c1.txt", 568, 568, "背压兜底"),
    ("deepseek_text_20261109_27e47a.txt", 402, 402, "背压在此传导"),
    ("deepseek_text_20261109_27e47a.txt", 621, 621, "F-STR-02/03"),
    ("deepseek_text_20261109_27e47a.txt", 623, 623, "向上游反压"),
    ("deepseek_text_20261109_27e47a.txt", 625, 625, "引擎只传递信号"),
    ("deepseek_text_20261109_27e47a.txt", 1208, 1208, "下游满则阻塞上游"),
    ("deepseek_text_20261109_27e47a.txt", 1096, 1096, "背压与容量兼容"),
    ("deepseek_text_20261107_afe26b.txt", 332, 332, "I14"),
    ("deepseek_text_20261107_12da4c.txt", 128, 128, "D0-2"),
    ("deepseek_text_20261107_12da4c.txt", 143, 143, "A0-2"),
    ("deepseek_text_20261107_12da4c.txt", 145, 145, "背压中"),
    ("deepseek_txt_20261209_549a15.txt", 208, 208, "背压传导"),
    ("deepseek_txt_20261209_549a15.txt", 233, 233, "背压在此"),
    ("deepseek_txt_20261209_59ef69.txt", 95, 95, "订阅级背压策略"),
    # ST2 exit conditions (cited as L153-207 / L205-207 in the report)
    ("deepseek_txt_20261211_dccfef.txt", 153, 153, "ST2"),
    ("deepseek_txt_20261211_dccfef.txt", 165, 180, "S1"),
    ("deepseek_txt_20261211_dccfef.txt", 182, 192, "SC1"),
    ("deepseek_txt_20261211_dccfef.txt", 205, 207, "引擎零改动"),
    ("deepseek_txt_20261211_dccfef.txt", 205, 207, "元统一体"),
    ("deepseek_txt_20261211_dccfef.txt", 150, 150, "C1"),
]

ok = bad = 0
for rel, a, b, sub in CHECKS:
    p = DOCS / rel
    if not p.exists():
        print(f"MISSING {rel}")
        bad += 1
        continue
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    chunk = "\n".join(lines[a - 1:b])
    hit = sub in chunk
    if hit:
        ok += 1
        print(f"OK   {rel}:{a}-{b}  contains {sub!r}")
    else:
        bad += 1
        print(f"BAD  {rel}:{a}-{b}  missing {sub!r}")
        print("      chunk:", chunk[:200].replace("\n", " | "))

print()
print(f"checks={len(CHECKS)}  ok={ok}  bad={bad}")
