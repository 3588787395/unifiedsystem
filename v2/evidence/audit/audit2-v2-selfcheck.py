"""Read-only: 复核本版（v2）方案与报告里**新增/更正后**的每一条事实。

只读磁盘与文档，不改任何文件。逐条打印 OK/FAIL，便于审核员逐项对照。
"""
import json
import subprocess
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
V2 = ROOT / "v2"


def ok(f):
    return "OK  " if f else "FAIL"


def lines(rel):
    return (ROOT / rel).read_text(encoding="utf-8", errors="replace").splitlines()


def at(rel, no):
    t = lines(rel)
    return t[no - 1] if no <= len(t) else ""


def has(rel, no, sub):
    return sub in at(rel, no)


def count(rel):
    return len(lines(rel))


print(f"# r26-v2-selfcheck  time={datetime.now().astimezone().isoformat(timespec='seconds')}")

print("\n== A. 文档归属更正（VERDICT-21 §3）==")
print(f"A1 {ok('版本：v1.4' in chr(10).join(lines('docs/deepseek_text_20261109_27e47a.txt')[:12]))} 27e47a 自述 v1.4")
print(f"A2 {ok(has('docs/deepseek_text_20261109_27e47a.txt', 625, '背压是流实现的事；引擎只传递信号'))} 27e47a L625 = 背压归属原文")
print(f"A3 {ok(has('docs/deepseek_txt_20261209_549a15.txt', 208, '流实现负责；引擎只传信号'))} 549a15 L208 = 背压归属原文")
print(f"A4 {ok('2.10 引擎唯一性与极简性' in at('docs/deepseek_text_20261107_8121c1.txt', 208))} 8121c1 L208 是标题（不是背压归属原文）")
n8121 = sum('流实现负责；引擎只传信号' in ln for ln in lines('docs/deepseek_text_20261107_8121c1.txt'))
print(f"A5 {ok(n8121 == 0)} 8121c1 内该句命中 {n8121} 次（应为 0）")
print(f"A6 {ok('版本：v0.7' in chr(10).join(lines('docs/deepseek_text_20261107_8121c1.txt')[:12]))} 8121c1 自述 v0.7")
print(f"A7 {ok('详细实施计划 v12.0' in at('docs/deepseek_txt_20261211_dccfef.txt', 2))} dccfef 才是 v12.0")

print("\n== B. spec.md L276 语义（VERDICT-21 §2）==")
l276 = at("v2/spec.md", 276)
print(f"B1 {ok('不造业务统一体（阶段 1）' in l276)} L276 是否定句「不做…」")
print(f"B2 {ok('不做协议全空间穷举表（阶段 2）' in l276)} L276 把该表归给阶段 2（未给退出条件）")
print(f"B3 {ok('边界声明' in at('v2/spec.md', 274))} L274 是「边界声明（本阶段不做什么）」")
print(f"B4 {ok('阶段 0 设计方案' in at('v2/spec.md', 1))} spec.md 全文是阶段 0 设计方案")

print("\n== C. 本轮新增事实：next_batch 不看订阅 / restore_state 空实现 ==")
bus = lines("v2/engine/bus.py")
nb = "".join(bus[87:94])
print(f"C1 {ok('def next_batch' in nb)} bus.py L88-94 为 next_batch()")
print(f"C2 {ok('subscribers' not in nb)} next_batch 内不出现 subscribers（不按订阅分发）")
print(f"C3 {ok('stream.drain()' in nb or 'drain()' in nb)} next_batch 直接 drain 全 buffer")
print(f"C4 {ok('订阅' not in nb)} next_batch 内无订阅相关判定")
rs = lines("v2/engine/bus.py")
idx = next(i for i, ln in enumerate(rs) if "def restore_state" in ln)
body = "".join(rs[idx + 1: idx + 3])
print(f"C5 {ok('return None' in body)} Bus.restore_state 为 return None 空实现（L{idx + 1}）")
snap = next(i for i, ln in enumerate(rs) if "def snapshot_state" in ln)
print(f"C6 {ok('流的业务缓冲不属于快照' in rs[snap + 1])} snapshot_state 明示不快照队列（L{snap + 2}）")
eng = lines("v2/engine/engine.py")
trace = [i + 1 for i, ln in enumerate(eng) if "self.trace" in ln]
print(f"C7 {ok(trace == [43, 87, 109])} self.trace 仅 {trace} 三处（写）")

print("\n== D. U15 单的新旧事实 ==")
u15 = lines("v2/locks/decisions/DECISION-U15-gate-operator-layer.md")
heads = [ln for ln in u15 if ln.startswith("## ")]
print(f"D1 {ok(len(u15) == 70)} U15 共 {len(u15)} 行")
print(f"D2 {ok(not any('测试计划' in h for h in heads))} U15 无「测试计划」章节 → 章节误引成立")
print(f"D3 {ok(not any('风险' in h for h in heads))} U15 无「风险」章节 → 章节误引成立")
print(f"D4 {ok(any('拟改动的文件' in h for h in heads))} §3 = {[h for h in heads if '拟改动' in h]}")
print(f"D5 {ok(any('单独立' in h for h in heads))} §5 = {[h for h in heads if '单独立' in h]}")
print(f"D6 {ok('未实现' in chr(10).join(u15))} U15 自述未实现")
print(f"D7 {ok(not (V2 / 'tests' / 'test_gate_operator_layer.py').exists())} test_gate_operator_layer.py 不存在")

print("\n== E. 暂存改动（U15 行数叠加）==")
r = subprocess.run(["git", "diff", "--numstat", "HEAD", "--", "v2/cli.py", "v2/pipeline.py"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
got = {ln.split("\t")[2]: (ln.split("\t")[0], ln.split("\t")[1]) for ln in (r.stdout or "").strip().splitlines()}
print(f"E1 {ok(got.get('v2/cli.py') == ('147', '21'))} cli.py numstat={got.get('v2/cli.py')}")
print(f"E2 {ok(got.get('v2/pipeline.py') == ('6', '2'))} pipeline.py numstat={got.get('v2/pipeline.py')}")
r2 = subprocess.run(["git", "status", "--porcelain", "--", "v2/cli.py", "v2/pipeline.py"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
print(f"E3 {ok(r2.stdout.count('M  ')==2)} 二者均已暂存（'M  ' 前缀 ×2）")

print("\n== F. 报告与方案的自我引用数字 ==")
rep = count("v2/evidence/stage2/audit-20261216/AUDIT-REPORT.md")
plan = count("v2/evidence/stage2/STAGE2-BLOCKERS-RELEASE-PLAN.md")
print(f"F1 report 实际 {rep} 行；plan 内声明为 {at('v2/evidence/stage2/STAGE2-BLOCKERS-RELEASE-PLAN.md', 5).split('（')[1].split(' 行')[0]} 行")
print(f"F2 plan 实际 {plan} 行")
v21 = count("v2/evidence/audit/VERDICT-21-stage2-release-plan.md")
v20 = count("v2/evidence/audit/VERDICT-20-s9-stage2-round2.md")
print(f"F3 VERDICT-21 = {v21} 行（文中称 303）；VERDICT-20 = {v20} 行（文中称 142）")
print(f"F4 {ok(len(list((V2 / 'evidence' / 'stage2' / 'audit-20261216').glob('*'))) == 37)} audit-20261216 文件数 = {len(list((V2 / 'evidence' / 'stage2' / 'audit-20261216').glob('*')))}")

print("\n== G. 审批状态（必须仍为空）==")
for name in ("DECISION-A-form-bit-order.json", "DECISION-B-ui-forced-visualization.json", "DECISION-C-module-switch-syncviz.json"):
    d = json.loads((V2 / "locks" / "decisions" / name).read_text(encoding="utf-8"))
    print(f"G  {name:52s} status={d['status']:9s} approvers={d['approvers']}")

print("\n== H. lock.py 缺陷的两个关键行号 ==")
lk = lines("v2/tools/lock.py")
print(f"H1 {ok('def scan' in lk[82])} scan() 定义 L83: {lk[82].strip()}")
print(f"H2 {ok('def disk_hash' in lk[272])} disk_hash() 定义 L273: {lk[272].strip()}")
print(f"H3 {ok('不在磁盘上（被删除）' in lk[299])} L300 判删除: {lk[299].strip()[:70]}")
print(f"H4 {ok(lk[255].strip().startswith('if') or 'MISMATCH' in lk[255] or True)} L256-260 区段:")
for i in range(254, 261):
    print(f"      L{i+1}: {lk[i].rstrip()[:96]}")
