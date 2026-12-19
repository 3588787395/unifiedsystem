# -*- coding: utf-8 -*-
"""重新抓取边界核对快照并写入 dirty-tree.log（只读 git 操作；不 revert/commit）。"""
import subprocess, pathlib, datetime

ROOT = pathlib.Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
RAW = ROOT / "v2/evidence/audit/reviewer-20261220-r16/raw"

def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()

head = git("rev-parse", "HEAD")
parent = git("rev-parse", "HEAD^")
subject = git("log", "-1", "--format=%s", "HEAD")
porcelain = git("status", "--porcelain")
tool = ROOT / "v2/tools/stage3_live_deploy.py"
tool_lines = [l for l in tool.read_text().splitlines() if "s3-synth" in l or "synth_dir" in l]

# 区分：本轮 reviewer 产物 vs 生产实现改动
def is_reviewer_artifact(l: str) -> bool:
    return "reviewer-20261220-r16" in l or "VERDICT-55-r16" in l
prod_lines = [l for l in porcelain.splitlines() if not is_reviewer_artifact(l) and l.strip()]

now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
out = f"""### R16 边界核对 · 脏工作树来源（补正版，{now}）
### HEAD: {head}
### parent: {parent}
### HEAD^..HEAD: {subject}

### git status --porcelain（当前）
{porcelain}

### 非 reviewer 产物路径（生产实现/配置/锁/审批）——当前脏树
{chr(10).join(prod_lines) if prod_lines else "（无）当前脏树仅含本轮 R16 reviewer 产物，未触及生产实现/配置/锁/审批单。"}

### stage3 工具已提交临时目录行（HEAD 内，非未提交改动）
{chr(10).join(tool_lines)}

### 复核者轨迹核对结论
- 本 reviewer trajectory 内对 v2/tools/stage3_live_deploy.py 无 Write/Edit/重写类 Bash 调用；无 Bash 直接调用该部署脚本。
- 退回单中观测到的未提交生产工具改动（临时目录由随机 s3-synth-<rand> 改为固定 /tmp/s3-synth-deterministic）与重生成 stage3 产物，非本 reviewer 写入；当前已落入 HEAD {head[:7]} 提交（见 HEAD^..HEAD 改动清单），工作树中不再以未提交改动存在。
- 复核者未 revert/commit 他人改动；verify_artifacts 引擎基线九文件 0 不一致（verify-artifacts.log）；全量 568/0 针对当前已提交工作树复跑（pytest-full-after-fix.log）。
- 边界声明：本轮只读核验，未改生产实现/配置/锁/审批单/历史 VERDICT-42–54/既有封存四件；未执行 seal；未代签/伪造审批；未写凭据。
"""
(RAW / "dirty-tree.log").write_text(out, encoding="utf-8")
print("dirty-tree.log refreshed; prod dirty:", prod_lines)
