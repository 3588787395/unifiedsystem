# R6 OBS-01 增量复核日志 · 2026-12-19

## 复核对象
- R6 包：`v2/evidence/audit-review-r6-20261219/`
- 触发：lead 按 VERDICT-50 OBS-01 修正 HTML 首页卡片计数口径（5/17 + REQ-03 注释），重新 build。

## 1. 5 文件 sha256 独立复算（与声明一致）

| 文件 | sha256 | 核对 |
|---|---|---|
| AUDIT-REVIEW-R6.html | `247e52bed805cedefc1a3bbebe449445490514a6335e0cde5ba1e6194e5db59b` | 一致 |
| requirements-source-r6.json | `eef6b7b913acc6e0fbde037433f290d9868949be926b05daef24fea75da009a6` | 一致 |
| stage-gates-r6.json | `5893703da9e5259951ad2913598903879ede64511e80aeecdd6399be3d23acef` | 一致 |
| nonconformance-r6.json | `1b0d5504c4db1e62ff5ebabe5f2d80d6d4b10ef1d54fc06c461fd4b50cd41edb` | 一致 |
| probe-result.json | `98d189b588f6d4cf8dcaafcc57e42e543e1bfa78097c05a5f712eac9acd955b2` | 一致 |

辅助文件：`build_r6.py` `500ca81ff914d3de742e01f5a2621d5d3f3d066c18220fd8b12e2a075ae5f78d`；`seal_r6.py` `6f82244b5f26fcf1037f5a09852d8cc01b225fabab85800d149c4709ea492979`；`README.md` `5d1227b2677a779a2a319559decd08d982f9df6dc5446cd902acfb41fe984edb`。`seal_r6.py` 为备份脚本，未执行（`SEALED-PROGRESS/` 未生成）。

## 2. HTML 卡片口径实测（Playwright/Chromium）
- 首页卡片渲染：「需求源·不合格/阻断 **5 / 17**」，注释「另有 REQ-03 部分（不合格）；合计 6 条受影响」。
- JSON `by_status`：部分 5、不合格 5、已验证 4、后续阶段 3；原始状态归并：部分 4 + 部分（不合格）1 = 部分 5；不合格（阻断）4 + 不合格（阶段2暂扣）1 = 不合格 5。口径自洽，OBS-01 歧义消除。
- 计数复核：需求源 17、NC 13、阶段 5，与 JSON 逐项相等；NC-12/NC-13 在列置顶。
- 自包含：外部 http 资源 0、无 `<link>`、无 http img；`pageerror=[]`、console error=[]。
- 截图：`raw/01-verdict.png … 04-gaps.png`；报告 `html-r6-report.json`。

## 3. 其余数据未变 / 无虚报回退
- 五项阻断、REQ-17 门禁、阶段 2 暂扣/不合格、阶段 3 禁止启动、NC-12/13 方案与 §五.2 审批前置均维持原判。
- 未发现新增 active 通过宣称或阻断弱化。

## 4. 边界
- VERDICT-42…49 sha 未变（49 `97942e044c7ddae1138455cd6f71450b54d2d6728df1c89dbeeb7c95c1c104ec`）；r4/r5 包未改。
- `seal.lock.json` `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890`；3 项审批 pending、approvers/signer 为空；未执行 seal。
- `v2/engine` git 状态为空；02:14 后生产代码/配置无新增或改动；build/seal 脚本仅写 R6 证据目录。

## 5. 增量结论
OBS-01 已关闭；HTML/数据/边界复核一致。**结论维持：R6 纯配置阻断判定成立：阶段 2 暂扣/不合格（完全不合格），阶段 3 禁止启动；核心修复须按任务书 §五.2 提交 diff＋理由＋影响面并经人类书面批准后实施，不得手写绕过（供人类终审）。**
