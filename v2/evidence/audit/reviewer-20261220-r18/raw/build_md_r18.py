# -*- coding: utf-8 -*-
"""VERDICT-57 R18 严格终审裁决书 Markdown 生成器。"""
from __future__ import annotations
import hashlib, json
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
AUD = ROOT / "v2/evidence/audit"
R18 = AUD / "reviewer-20261220-r18"
RAW = R18 / "raw"

def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()
def readj(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))

verdict = readj(R18 / "verdict.json")
reqs = readj(R18 / "requirements-ledger.json")["requirements"]
cons = readj(R18 / "constraints-ledger.json")["constraints"]
hwb = readj(R18 / "hwb-ledger.json")
ncs = readj(R18 / "nc-ledger.json")["ncs"]
stages = readj(R18 / "stage-ledger.json")["stages"]
P = verdict["p_items"]
c = verdict["counts"]
m = verdict["measured"]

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

md = f"""# VERDICT-57 · R18 严格终审复核（统一体系统 v2）

- 审阅轮次：R18　审阅人：fixed-reviewer-agent（AI，非人类审批人）　日期：2026-12-20
- 检出工作树 HEAD：`{verdict['head']}`（父提交 `{verdict['head_parent']}`）；整改生产提交 `{verdict['production_head']}`（父 `{verdict['production_head_parent']}`；祖父 `{verdict['head_grandparent']}`）。
- 边界：6d2f4a9..2d6de28 仅含审核台账/证据 JSON/截图与本 reviewer 构建脚本，v2/engine 零改动，未改生产 .py/锁/审批单。
- 方法：严格二元 pass/fail；不继承 R12–R17 宽松/过时结论；关键命令独立复跑；逐条直接证据，证据不足/未执行即判不通过并写缺口。

## 最终验收结论：不通过 / 不合格

**最终验收：不通过 / 不合格。**

- 需求 {c['requirements_pass']}/17 通过 / {c['requirements_fail']} 不通过；约束 {c['constraints_pass']}/99 通过 / {c['constraints_fail']} 不通过；H {c['H_pass']}/25 通过 / {c['H_fail']} 不通过；WB {c['WB_pass']}/14 通过 / {c['WB_fail']} 不通过；NC {c['nc_closed']}/13 关闭 / {c['nc_open']} 未关闭。
- 全量测试 **{m['pytest_full']}**；治理测试 23 passed；unittest discover 10 OK；T2-8 12/12 等价、变异自检 5/5、独立 oracle 通过。
- **P0-6 结界上锁闭环不通过**：lock exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]、无 signer；seal 未执行（NC-08）。
- **P2-c 未关闭**：托管最新运行仍针对 48e38b1——CI 50443001372 success；v2-seal 50443001375 第 6 步锁校验 failure（12 项锁差量），第 7–12 步 skipped；整改生产提交 6d2f4a9 及检出 HEAD 2d6de28 均未重跑托管。
- **P2-e 未关闭**：生成体与库内 legacy 基线行为等价 12/12，已补变异分辨力负向自检 5/5 与独立规范 oracle；仍缺外部第三方独立参照/黄金向量，独立性保留。
- **R18 本轮新增证据**：真实 Chromium headless E2E 10 步全 true、engine_errors=[]；新算子 probe.ui_r18 未写入 RESOURCE_SCHEMAS；codegen 已删除 operators.factory 回落分支；静态约束 S5/V6/V7/V11 测试通过。

## 1. 范围与方法
本轮按 `v2/spec.md` §9 退出判据、§10 锁门禁、§13 纯配置门禁，《2-约束总表》99 条，`v2/tasks.md` 阶段 1–4 硬门禁，以及 17 条需求源、13 条 NC、H1–H25/WB1–14 映射逐条取证。只读核验：未改生产实现/配置/锁/审批单/历史 VERDICT-42–56/既有封存四件；未执行 seal；未代签/伪造审批；未写凭据。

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
| 分层报告 | `python3 v2/tools/test_layers_report.py` | exit 0 | L1 7/L2 3/L3 6/L4 30/L5 3，unclassified=[] |
| 先测门禁 | `python3 v2/tools/test_first_gate.py check` | exit 0 | 21 对 ok，0 违规 |
| 自举探针 | `python3 v2/tools/bootstrap_probe.py` | exit 0 | l1_regen_equal=true；14/14 加载；engine_participates=false |
| 全量测试 | `python3 -m pytest v2/tests -q` | exit 0 | {m['pytest_full']} |
| 治理测试 | `python3 -m pytest v2/tests/test_governance.py -q` | exit 0 | 23 passed |
| unittest discover | `python3 -X utf8 -m unittest discover -s v2/tests -q` | exit 0 | 10 tests OK |
| T2-8 行为 | `python3 v2/tools/t28_behavior_compare.py` | exit 0 | 12/12 等价；discrimination 5/5；spec_oracle_ok=true |
| 阶段3 活部署 | `python3 v2/tools/stage3_live_deploy.py` | exit 0 | 100/100 live_effect_observed；85 event+15 sink；zero_unexpected=[] |
| 阶段4 独立自举 | `python3 v2/tools/stage4_independent.py` | exit 0 | 20 子进程哈希全等；rollback_ok=true；rollback_tree_identical=true |
| 静态约束 R18 | `pytest v2/tests/test_constraint_static_r18.py` + loader 用例 | exit 0 | 5 passed（S5/V6/V7/V11 + loader 偏好生成） |
| 浏览器 E2E | `python3 -X utf8 v2/tools/ui_e2e_browser.py` | exit 0 | 10 步全 true；probe.ui_r18 进引擎；sink 收帧；4 张 1440×900 PNG |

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
| 编号 | 标题 | 严重级 | R18 裁决 | 说明 |
|---|---|---|---|---|
{nc_md}

## 9. 未关闭项与复验条件
{p_md}

## 10. R17→R18 关闭 / 保留 / 纠正项
- 关闭/改判通过：REQ-02（生成产物加载、codegen 不回落手写注册表，loader 用例佐证）、REQ-07/REQ-16/REQ-17（真实浏览器 E2E 主流程走通）；约束 S5/V6/V7/V11（静态测试通过）。
- 保留未关闭：P0-1/NC-08 上锁治理（lock exit1/12、三单 pending、approvers=[]、无 signer、未 seal）；P2-c 托管 v2-seal；P2-e T2-8 外部独立性；NC-01/02/05/06/07/12。
- 纠正口径：REQ-02/03 不再表述为“常驻体经手写注册表”；残差仅为 signal_pool 子体 delay/drain 在父体生成代码内联、未单独注册进引擎；托管口径改为“最新运行针对 48e38b1，生产提交 6d2f4a9 及检出 2d6de28 均未重跑托管”。

## 11. 边界核对与脏工作树来源
- 只读核验：未改生产实现/配置/锁/审批单/历史裁决/既有封存四件；未执行 seal；未代签/伪造审批；未写凭据。
- 检出 HEAD `{verdict['head']}` 由 `{verdict['head_parent']}` 提交；整改生产提交 `{verdict['production_head']}`（feat: R18 browser E2E workbench, codegen no legacy fallback, static constraint tests, 574 passed）；其后两个提交为审核文档/证据。
- `git diff 48e38b1 HEAD -- v2/engine/` 与 `git diff 6d2f4a9 HEAD -- v2/engine/` 均为空，引擎零改动。工作树另存在未提交改动（非本 reviewer 编写，未 revert/未 commit，详见 raw/dirty-tree.log）：`v2/meta/codegen.py` 精简为通用壳并委托到未跟踪的 `v2/resources/codegen_templates.py`；未跟踪 R19 工具 `v2/tools/progress_board.py` 与测试 `v2/tests/test_progress_board_r19.py`；探针/报告工具重生成的 `v2/evidence/test-layers/*`、`v2/tests/test-first-manifest.json`、`v2/tests/test_constraint_static_r18.py`、`v2/tools/test_layers_report.py`、`v2/evidence/progress/progress.json`。
- verify_artifacts 引擎基线九文件 0 不一致；全量 574/0 与定向 5 passed 在当前工作树复跑。复核者未 revert/commit 他人改动；上述未提交拆分/R19 产物不计入 R18 已闭环证据。
- 凭据扫描：托管日志凭据被 GitHub 掩码 `***`，无明文 token/authorization。

## 12. 交付物
台账/矩阵/审核包见 `v2/evidence/audit/reviewer-20261220-r18/`；清单与哈希见 `MANIFEST-r18.json`。本裁决由 AI reviewer 独立复跑生成，不构成人类审批或验收结论；终审签署区留空。

**终审签署区（未签署）**：本裁决不构成人类审批或验收结论；人类书面审批与终审签署须在治理闭环后由具名责任人完成。
"""

(AUD / "VERDICT-57-r18-strict-final-audit.md").write_text(md, encoding="utf-8")
print("md written", len(md))
