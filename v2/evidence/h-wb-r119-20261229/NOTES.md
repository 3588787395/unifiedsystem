# R100-05 Chromium H/WB/VIZ 全量走查证据（R57 / R119 适配版）

## 最终结果（2026-12-29，真实运行）

- 服务命令：`python3 v2/cli.py run --port 18970 --config-dir /tmp/hwb-walk-r119-20261229/config --artifacts-dir /tmp/hwb-walk-r119-20261229/artifacts`
- 页面：`http://127.0.0.1:18970/?ws=18971`
- 走查命令：`python3 v2/evidence/h-wb-r119-20261229/walkthrough.py > run.log 2> run.err`
- **退出码：0（exit_code.txt）；总判定 `ok=true`**
- **H：25 / 25；WB：14 / 14；VIZ：4 / 4**
- **console_errors：0；page_errors：0**
- 环境：Chromium `/usr/local/bin/chromium` 146.0.7680.31；Playwright 1.66.1；Python 3.12.11；`/usr/bin/ffmpeg` 可用。
- 录屏：`H-WB-walkthrough.webm`；截图：`H-WB-walkthrough.png`、`VIZ-boundary-blocked.png`、`VIZ-boundary-protocol.png`；逐项动作/响应/观察见 `H-WB-walkthrough.json`、`checklist.json`；服务 stdout/stderr 见 `server.log`。

## 流程适配说明（未弱化断言、未伪造通过）

1. 当前工作台为**候选隔离 + A2/A5 人类审批门禁**：保存只落隔离候选、活动态零改动；发布/回滚经 `publish_body`/`rollback_body` 并提交审批。脚本按当前流程填写测试替身 `human:r119-walkthrough`（**仅走查替身，不是正式人类审批，不代签 P0，不启用阶段 2 锁**）。
2. UI 点击使用 Playwright `expect_response`/轮询等待真实响应；重操作 30s 超时，回滚前置两版历史（v1→v2→审批回滚）。
3. 为避免服务端 stdout 管道写满阻塞事件主循环，服务端输出重定向到 `server.log`；WB6/VIZ2/VIZ3 等待按真实帧同步轮询（最长 15s）。
4. H17 采纳按钮串行 `validateDefinition → createDefinition` 响应按两条真实响应收集后发布；H3 补流声明；WB8 先发布入活动态再提删除候选并审批发布。
5. 未修改产品代码；未修改旧证据 `v2/evidence/h-wb/`；未覆盖审核原件。

## 覆盖范围

- H1–H25（含候选隔离/发布门禁/回滚/AI 采纳/命令面板/协作/定时器/布局/卡片语法/多视图/自动保存等）
- WB1–WB14（表单/JSON/校验/测试/预览/应用/发布/回滚/定时器/折叠提升/删除/容器/表达式/结构审查等）
- VIZ1–VIZ4（画布三层结界真实图元、被拦配置红框 WS 同步、候选隔离保存与审批发布强制热应用帧同步、协议覆盖层）

## R58 复验（VERDICT-101 P2-1）

- 修复：`v2/engine/envelope.py::freeze` 改为先取 C 层原子浅拷贝快照（`dict.copy` / `list.copy`，配 `RLock`）再递归冻结，避免并发线程改写同一字典时抛 `RuntimeError: dictionary changed size during iteration`；新增回归测试 `test_r34_self_hardening.py::test_r58_envelope_freeze_safe_under_concurrent_dict_mutation`（修复前用并发写线程可复现异常 5/5，修复后通过）。
- WB12 断言：由固定 300ms 改为轮询等待 DOM `#observe-overlay` 为 `block` 且 `/api/workbench/layout` 的 `observe_overlay` 为 `True`（最长 15s，100ms 间隔），取消勾选同样轮询回读；等待次数记入 `WB_12_observation` 详情。
- 隔离连续两次重跑（无并发 pytest）：`run1` 与 `run2` 均 `H 25/25、WB 14/14、VIZ 4/4、console_errors=[]、page_errors=[]、ok=true、exit_code=0`；两次原始 JSON/日志/服务器日志存于 `r58-rerun/run1/`、`r58-rerun/run2/`，根目录保留第二次最终证据（含 PNG/webm）。
- 审批仍为走查测试替身 `human:r119-walkthrough`，不是正式人类审批，不代签 P0，不启用阶段 2 锁。
