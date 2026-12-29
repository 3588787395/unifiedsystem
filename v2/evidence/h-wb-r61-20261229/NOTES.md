# R61 lead 侧 Chromium 完整走查证据（P2-LIM-2）

- 性质：**lead 侧最新证据重跑**，用于回应 VERDICT-104 P2-LIM-2（R60 reviewer 未独立回放 Chromium 全流程）；**不冒充固定 reviewer 独立回放**，固定 reviewer 如需独立回放应自行执行并另行落盘。
- 执行：`python3 v2/evidence/h-wb-r61-20261229/walkthrough.py > run.log 2>&1; echo $? > exit_code.txt`（2026-12-29 17:37 Asia/Shanghai）。
- 环境：本机 `/usr/local/bin/chromium` 146.0.7680.31，Playwright Python，headless 1600×1000；服务端口 18980/18981，临时配置/产物副本 `/tmp/hwb-walk-r61-20261229`（不改仓库 `v2/config`、`v2/artifacts`）。
- 结果：**H 25/25、WB 14/14、VIZ 4/4、console_errors=[]、page_errors=[]、ok=true、exit 0**（`H-WB-walkthrough.json`、`checklist.json`、`exit_code.txt`；原始 stdout `run.log` 与 `rerun/walkthrough.log`；后端日志 `server.log` 与 `rerun/server.log`）。
- 截图：`H-WB-walkthrough.png`、`VIZ-boundary-blocked.png`、`VIZ-boundary-protocol.png`。本副本未重复录制大体积 webm（既有 R119 走查录屏仍保留在 `v2/evidence/h-wb-r119-20261229/`）。
- 边界：脚本内 `human:r61-walkthrough` 仅为走查测试替身审批人，**不构成正式人类审批**；本轮未执行 `seal`、未重封 `seal.lock.json`、未修改冻结核心；稳定版仍 FAIL（人类终审/外部 G1/G2/托管 CI/冻结核心人类书面审批开放）。
