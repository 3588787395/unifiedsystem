# -*- coding: utf-8 -*-
"""VERDICT-56 R17 严格终审裁决书 Markdown 生成器。"""
from __future__ import annotations
import hashlib, json
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
AUD = ROOT / "v2/evidence/audit"
R17 = AUD / "reviewer-20261220-r17"
RAW = R17 / "raw"

def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()
def readj(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))

verdict = readj(R17 / "verdict.json")
reqs = readj(R17 / "requirements-ledger.json")["requirements"]
cons = readj(R17 / "constraints-ledger.json")["constraints"]
hwb = readj(R17 / "hwb-ledger.json")
ncs = readj(R17 / "nc-ledger.json")["ncs"]
stages = readj(R17 / "stage-ledger.json")["stages"]
P = verdict["p_items"]
c = verdict["counts"]

def mdes(x):
    return str(x if x is not None else "").replace("|", "\\|").replace("\n", " ")

def ev_text(ev: dict) -> str:
    if not ev:
        return "—"
    k = ev["kind"]
    ref = ev.get("ref") or ""
    ex = ev.get("excerpt") or ""
    if k == "gap":
        g = ev["gap"]
        return f"**不通过·缺口**：{mdes(g['desc'])}；影响：{mdes(g['impact'])}；复验：{mdes(g['retest'])}"
    f = ev.get("evidence_file")
    tail = f"（{mdes(f)}）" if f else ""
    return f"{mdes(ref)}：{mdes(ex)}{tail}"

BASE = [
 ("v2/spec.md", "b9ca2abfe1dc06a251db5069c452af4e76b3ac7dad020d648d27cc9db528faf5"),
 ("v2/docs/4-审核规范.md", "6db99c4c7bf995a246459927ce9c1210dd8ccabab5ff1bc162a354eb08ea113b"),
 ("v2/docs/2-约束总表.md", "110f6a245380cc2044c1df4782315a39b1425f5d110c51a7411a01725af53a5f"),
 ("v2/tasks.md", "16df2ab874a546ccb25a4ba82b7e96d8d922abf81aa9be9af1902b9837b31c6f"),
 ("requirements-source-r6.json", "eef6b7b913acc6e0fbde037433f290d9868949be926b05daef24fea75da009a6"),
 ("nonconformance-r6.json", "1b0d5504c4db1e62ff5ebabe5f2d80d6d4b10ef1d54fc06c461fd4b50cd41edb"),
 ("semantics-mapping.json", "fd68c4504e159af3683e103792033f9b60e79e0daa8e793ffbb3fdd9ded22d5a"),
 ("seal.lock.json", "6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890"),
 ("PENDING-APPROVALS.json", "3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5"),
]

req_md = "\n".join(
 f"| {r['id']} | {mdes(r['goal'])[:60]} | **{r['label']}** | {mdes('<br>'.join(ev_text(e) for e in r['evidence']))} | {mdes('<br>'.join(r['gaps']))} |"
 for r in reqs)
cons_md = "\n".join(
 f"| {x['id']} | {mdes(x['group'])} | {'通过' if x['verdict']=='pass' else '不通过'} | {mdes(ev_text(x['evidence']))} |"
 for x in cons)
hwb_md = "\n".join(
 f"| {x['id']} | {x['kind']} | {x['status']} | {'通过' if x['verdict']=='pass' else '不通过'} | {mdes(ev_text(x['evidence']))} |"
 for x in hwb["H"] + hwb["WB"])
nc_md = "\n".join(
 f"| {n['id']} | {mdes(n['title'])[:40]} | {n['severity']} | {'关闭' if n['closed'] else '未关闭'} | {mdes(n['note'])} |"
 for n in ncs)
stg_md = "\n".join(
 f"| {s['stage']} | {'通过' if s['verdict']=='pass' else '不通过'} | {mdes('；'.join(s['gaps']))} |"
 for s in stages)
base_md = "\n".join(f"| {p} | {h} |" for p, h in BASE)

p_md = "\n\n".join(
 f"### {p['id']} —— **未关闭**\n"
 f"- 事实：{p['fact']}\n"
 f"- 独立性核验：{p.get('independence','—')}\n"
 f"- 影响：{p['impact']}\n"
 f"- 复验条件：{p['reopen']}"
 for p in P)

md = f"""# VERDICT-56 · R17 严格终审复核（统一体系统 v2）

- 审阅轮次：R17　审阅人：fixed-reviewer-agent（AI，非人类审批人）　日期：2026-12-20
- HEAD：`{verdict['head']}`（父提交 `{verdict['head_parent']}`；祖父 `f5ded7620a66f9c8dadc3f43eda941ff7e8c9a57`）
- 方法：严格二元 pass/fail；不继承 R12–R16 宽松结论；关键命令独立复跑；逐条直接证据，证据不足/未执行即判不通过并写缺口。

## 最终验收结论：不通过 / 不合格

**最终验收：不通过 / 不合格。**

- 需求 {c['requirements_pass']}/17 通过 / {c['requirements_fail']} 不通过；约束 {c['constraints_pass']}/99 通过 / {c['constraints_fail']} 不通过；H {c['H_pass']}/25 通过 / {c['H_fail']} 不通过；WB {c['WB_pass']}/14 通过 / {c['WB_fail']} 不通过；NC {c['nc_closed']}/13 关闭 / {c['nc_open']} 未关闭。
- 全量测试 **568 passed / 0 failed**（122.16s）；治理测试 23 passed；unittest discover 10 OK；T2-8 12/12 等价、变异自检 5/5、独立 oracle 通过。
- **P0-6 结界上锁闭环不通过**：lock exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]、无 signer；seal 未执行（NC-08）。
- **P2-c 未关闭**：已对 HEAD {verdict['head'][:8]} 重跑——CI 50443001372 success；v2-seal 50443001375 第 6 步锁校验 failure（12 项锁差量），后续 skipped。
- **P2-e 未关闭**：生成体与库内 legacy 基线行为等价 12/12，已补变异分辨力负向自检 5/5 与独立规范 oracle；仍缺外部第三方独立参照/黄金向量，独立性保留。

## 1. 范围与方法
本轮按 `v2/spec.md` §9 退出判据、§10 锁门禁、§13 纯配置门禁，《2-约束总表》99 条，`v2/tasks.md` 阶段 1–4 硬门禁，以及 17 条需求源、13 条 NC、H1–H25/WB1–14 映射逐条取证。只读核验：未改生产实现/配置/锁/审批单/历史 VERDICT-42–55/既有封存四件；未执行 seal；未代签/伪造审批；未写凭据。

## 2. 基线文件哈希（sha256）
| 文件 | sha256 |
|---|---|
{base_md}

## 3. 独立复跑命令总表（实测）
| 门禁 | 命令 | 退出 | 实测摘录 |
|---|---|---|---|
| 锁校验 | `python3 v2/tools/lock.py status` | exit 1 | LOCK_MISMATCH 12（lock-status.log） |
| 产物校验 | `python3 tools/verify_artifacts.py --all` | exit 0 | 0 不一致；引擎基线九文件全等 |
| CI R1–R7 | `python3 v2/tools/ci_r1_r7.py` | exit 0 | R1–R7 全部 true |
| 行数常数 | `python3 v2/tools/loc.py` | exit 0 | 332/639/157/286/104/27 全达标 |
| 分层报告 | `python3 v2/tools/test_layers_report.py --write` | exit 0 | L1 6/L2 3/L3 6/L4 29/L5 3，unclassified=[] |
| 先测门禁 | `python3 v2/tools/test_first_gate.py check` | exit 0 | 19 对 ok，无违规 |
| 自举探针 | `python3 v2/tools/bootstrap_probe.py` | exit 0 | l1_regen_equal=true；14/14 加载；engine_participates=false |
| 全量测试 | `python3 -m pytest v2/tests -q` | exit 0 | 568 passed, 0 failed, 122.16s |
| 治理测试 | `python3 -m pytest v2/tests/test_governance.py -q` | exit 0 | 23 passed |
| unittest discover | `python3 -X utf8 -m unittest discover -s v2/tests -q` | exit 0 | 10 tests OK |
| T2-8 行为 | `python3 v2/tools/t28_behavior_compare.py` | exit 0 | 12/12 等价；discrimination 5/5；spec_oracle_ok=true |
| 阶段3 活部署 | `python3 v2/tools/stage3_live_deploy.py` | exit 0 | 100/100 live_effect_observed；85 event+15 sink；zero_unexpected=[] |
| 阶段4 独立自举 | `python3 v2/tools/stage4_independent.py` | exit 0 | 20 子进程哈希全等；rollback_ok=true；rollback_tree_identical=true |

## 4. 阶段裁决
| 阶段 | 裁决 | 缺口 / 未执行 |
|---|---|---|
{stg_md}

## 5. 需求逐条对照矩阵（17 条）
| 编号 | 需求 | 裁决 | 直接证据 / 日志摘录 | 缺口 |
|---|---|---|---|---|
{req_md}

## 6. 规范逐条对照矩阵（99 条；通过/不通过+证据+日志摘录）
| 编号 | 分组 | 裁决 | 直接证据 / 日志摘录（文件路径+sha256 见台账/HTML） |
|---|---|---|---|
{cons_md}

## 7. H1–H25 / WB1–14 逐条对照矩阵
| 编号 | 类 | 映射状态 | 裁决 | 证据 / 缺口 |
|---|---|---|---|---|
{hwb_md}

## 8. 不符合项 NC-01–13
| 编号 | 标题 | 严重级 | R17 裁决 | 说明 |
|---|---|---|---|---|
{nc_md}

## 9. 未关闭项与复验条件
{p_md}

## 10. 边界核对与脏工作树来源
- 只读核验：未改生产实现/配置/锁/审批单/历史裁决/既有封存四件；未执行 seal；未代签/伪造审批；未写凭据。
- HEAD 由 `{verdict['head_parent']}` 到 `{verdict['head']}`；提交 48e38b1「R17 harden V10 latency、T2-8 mutation/oracle、deterministic stage3 tests、10 unittest bridge」。
- R16 观测到的未提交生产工具改动（`v2/tools/stage3_live_deploy.py` 临时目录固定化）与重生成 stage3 产物：经轨迹核对，本 reviewer 对该工具无 Write/Edit/重写类调用、未直接调用部署脚本；该改动非本 reviewer 写入，当前已落入 HEAD 48e38b1。复核者未 revert/commit 他人改动。
- verify_artifacts 引擎基线九文件 0 不一致；全量 568/0 针对当前已提交工作树复跑。详见 `raw/dirty-tree.log`。
- 凭据扫描：托管 r17 日志凭据被 GitHub 掩码 `***`，无明文 token/authorization。

## 11. 交付物
台账/矩阵/审核包见 `v2/evidence/audit/reviewer-20261220-r17/`；清单与哈希见 `MANIFEST-r17.json`。本裁决由 AI reviewer 独立复跑生成，不构成人类审批或验收结论；终审签署区留空。

**终审签署区（未签署）**：本裁决不构成人类审批或验收结论；人类书面审批与终审签署须在治理闭环后由具名责任人完成。
"""

(AUD / "VERDICT-56-r17-strict-final-audit.md").write_text(md, encoding="utf-8")
print("md written", len(md))
