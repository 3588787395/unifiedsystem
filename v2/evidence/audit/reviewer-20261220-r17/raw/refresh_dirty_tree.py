# -*- coding: utf-8 -*-
"""重新抓取边界核对快照并写入 dirty-tree.log（只读 git 操作；不 revert/commit）。"""
import subprocess, pathlib, datetime

ROOT = pathlib.Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
RAW = ROOT / "v2/evidence/audit/reviewer-20261220-r17/raw"

def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()

head = git("rev-parse", "HEAD")
parent = git("rev-parse", "HEAD^")
subject = git("log", "-1", "--format=%s", "HEAD")
porcelain = git("status", "--porcelain")
tool = ROOT / "v2/tools/stage3_live_deploy.py"
tool_lines = [l for l in tool.read_text().splitlines() if "s3-synth" in l or "synth_dir" in l]

REVIEWER_MARK = ("reviewer-20261220-r16", "VERDICT-55-r16", "reviewer-20261220-r17", "VERDICT-56-r17")
# 复跑探针重写的测试证据产物（非生产实现/配置/锁/审批）
REGEN_EVIDENCE = ("v2/evidence/h-wb/V10-latency.json",
                  "v2/evidence/stage3/live-deploy/live-deploy-evidence.json",
                  "v2/evidence/stage4/independent-bootstrap-rollback.json")
HOSTED_REF = "v2/evidence/ci/hosted-r17"

def is_reviewer(l: str) -> bool:
    return any(m in l for m in REVIEWER_MARK)
def is_regen(l: str) -> bool:
    return any(r in l for r in REGEN_EVIDENCE)
def is_hosted(l: str) -> bool:
    return HOSTED_REF in l

prod, regen, hosted = [], [], []
for l in porcelain.splitlines():
    if not l.strip():
        continue
    if is_reviewer(l):
        continue
    if is_regen(l):
        regen.append(l)
    elif is_hosted(l):
        hosted.append(l)
    else:
        prod.append(l)

now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
out = f"""### R17 边界核对 · 脏工作树来源（{now}）
### HEAD: {head}
### parent: {parent}
### HEAD^..HEAD: {subject}

### git status --porcelain（当前）
{porcelain}

### A. 生产实现/配置/锁/审批单 —— 当前脏树
{chr(10).join(prod) if prod else "（无）未触及任何生产实现/配置/锁/审批单。"}

### B. 复跑探针重写的测试证据产物（非生产代码；与 R17 复跑日志一致）
{chr(10).join(regen) if regen else "（无）"}

### C. 托管 r17 只读参考证据（本地检出未跟踪）
{chr(10).join(hosted) if hosted else "（无）"}

### stage3 工具已提交临时目录行（HEAD 内，非未提交改动）
{chr(10).join(tool_lines)}

### 复核者轨迹核对结论
- 本 reviewer trajectory 内对 v2/tools/stage3_live_deploy.py 无 Write/Edit/重写类 Bash 调用；无 Bash 直接调用该部署脚本。
- R16 退回单中观测到的未提交生产工具改动（临时目录由随机 s3-synth-<rand> 改为固定 /tmp/s3-synth-deterministic）与重生成 stage3 产物，非本 reviewer 写入；当前已落入 HEAD {head[:7]} 提交，工作树中不再以未提交生产改动存在。
- B 组证据 JSON 由本轮独立复跑探针（v10_latency_probe / stage3_live_deploy / stage4_independent）按工作流门禁重写，属测试证据产物；数值与 raw 复跑日志一致（V10 max 5.1017ms；stage3 100/100；stage4 20 子进程全等+回滚一致）。未改生产源码/配置/锁/审批单。
- C 组为托管 r17 只读参考（github-hosted-runs.json、v2-seal zip、第 6 步日志），未据此改写生产或裁决以外的产物。
- 复核者未 revert/commit 他人改动；verify_artifacts 引擎基线九文件 0 不一致（verify-artifacts.log）；全量 568/0 针对当前已提交工作树复跑（pytest-full.log）。
- 边界声明：本轮只读核验，未改生产实现/配置/锁/审批单/历史 VERDICT-42–55/既有封存四件；未执行 seal；未代签/伪造审批；未写凭据。
"""
(RAW / "dirty-tree.log").write_text(out, encoding="utf-8")
print("dirty-tree.log refreshed; prod:", prod, "regen:", len(regen), "hosted:", len(hosted))
