# 复现环境声明

- 操作系统：Linux（本轮复现环境）
- Python：3.12（`python3 -X utf8`），依赖见仓库 requirements / 既有环境说明
- 浏览器 E2E：Playwright + Chromium（由既有本地/CI 测试环境提供）
- 网络：本地 pytest / unittest / layers / first gate / independence / external-ref 校验不需要外网；GitHub Actions 托管复跑需要 GitHub 网络与仓库凭据（凭据不入库）
- 复现脚本：`reproduce.sh`（约 3 分钟，最后一步运行全量 pytest）；本机干净环境命令示例：`env -i PATH=/opt/python3.12/bin:/usr/local/bin:/usr/bin:/bin HOME=/tmp/r35home PYTHONUSERBASE=/home/user/.local LANG=C.UTF-8 bash v2/evidence/stable-review/reproduce.sh`（`PYTHONUSERBASE` 指向含 pytest 的用户 site-packages；需在含 `.git` 的克隆中运行以支持 git HEAD/基线检查，并先执行 `python3 v2/hooks/install.py` 安装钩子）；预期输出见 `reproduce-expected.json`
- 说明：不同环境 Python/Playwright/Chromium 版本差异可能在 E2E 或时延探针上产生数值差异（V10 门限 25ms 不放宽）；`reproduce-expected.json` 用于区分环境差异与事实问题。
