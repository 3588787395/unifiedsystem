# 统一体系统 v2 · 人类审核包（DRAFT / UNSIGNED）

- 绑定候选提交：`f3687701fadf4d38f3c8d047334643a6655e69ea`（`main`）
- 工作树 clean：`True`
- 生成时间：2026-12-26T16:44:53+08:00
- 状态：**DRAFT / 未签署** · 发布标签：**RC / 非稳定版**
- 稳定版放行结论：**阻塞（3 / 3 意见不同意现在直接标为稳定版）**

## 门禁事实

- 全量 pytest：`848 passed`（来源：/home/user/Doubao/chats/38461967124903170/video-work/pytest-r96-full.log）
- manifest gate：`205 pairs / 0 violations`
- claims：`400/404 pass, 4 open, 0 fail`
- oracle：`17 份, mutation=True`
- CI：`{'R1': True, 'R2': True, 'R3': True, 'R4': True, 'R5': True, 'R6': True, 'R7': True}`
- E2E：`50/50 all_ok=True`
- 冻结锁：`LOCK_MISMATCH`，失配文件 `82`
- 人类审批：最近 30 提交中 Agent 30，人类签署决策 0
- 唯一清单：共 219 行；待独立轮 60、部分 63、不符合 10
- 效果审核（实机）：`19/19 步通过`，`all_ok=True`，新实例 `effect.review_v1`，截图 13 张，被拦 0 条
- 按钮交互审计（实机）：工作台 `82/82` 有反应、dead `0`；协议 `60` 项 dead `0`；交互专项 `67/67` 通过

## 效果审核（真实配置过程 / 真实引擎运作 / 新实例重新测试）

- 证据来源：`v2/evidence/stable-review-current/effect-review/effect-review.json` (sha256 `be920e91ac785ecb814f3a06aa20aeb90c92a00206fbfa429d50bcd041d5cdd7`)
- 新实例：`effect.review_v1`；配置体 17 → 18；in/out `{'in': 5, 'out': 2}`；op_trace `5`；sink_frames `0 → 18`
- 截图：`01-fresh-canvas.png`, `01a-design-workbench.png`, `01b-design-dragged.png`, `01c-design-context-note.png`, `02-config-form.png`, `02b-config-json.png`, `03-config-validated.png`, `04-config-tested.png`, `05-config-generated.png`, `06-config-published.png`, `06b-design-published-green.png`, `08-engine-workbench-instance.png`, `07-engine-running.png`
- 说明：效果审核在隔离临时配置/产物目录执行；未修改仓库配置、未签署、未重封锁、未宣告稳定版。临时运行时发布向导中的 human:effect-reviewer 仅为隔离环境测试输入，不写入仓库，也不构成人类稳定版审批。

## 三方意见

### 导师决策代理 — 有条件：不同意现在直接转稳定版；可有条件同意进入稳定版候选（RC）

工程验证信号已较强，但稳定版不仅是测试通过，更是治理状态；LOCK_MISMATCH、无人类审批、清单/claims 未对账前只能保持 RC。

**阻断项：**
- P0-1 锁不一致：v2/locks 未由人类基于最终提交更新，LOCK_MISMATCH 未清除。
- P0-2 无人类正式审批：全部提交为 Agent 身份，缺少人类维护者正式批准记录。
- P0-3 清单/claims 对账未闭环：旧行级状态与 HEAD 不一致，4 个 open 未完成逐条定性和人工确认。

**放行条件：**
- 固定最终候选提交，由人类维护者更新并复封 v2/locks/seal.lock.json 及审批记录，使锁校验 exit 0，无 pending approval、无 LOCK_MISMATCH。
- 由指定人类维护者审查最终 diff、814 项测试结果、CI 证据、残余风险与回滚路径，形成不可代签的审批记录并绑定提交哈希、锁哈希与 RC 版本号。
- 唯一清单状态对账到最终 HEAD；4 个 open 项逐条关闭或由人类明确记录为可接受偏差及理由、责任人、复审期限。
- 从最终干净 clone 复跑并归档 814 passed、manifest gate、claims、oracle/mutation、CI R1–R7，核对产物哈希、回滚点、发布说明与 RC 基线。
- 封版前所有自动构建只产出 RC/internal-test 标记，稳定版 tag 由人类审批流程创建或批准。

### 固定独立审核代理 — 不同意当前转为稳定版

实现与测试证据较强，但稳定版要求被批准的代码 = 被锁定的代码 = 被独立审核的代码，当前治理信任链未闭合。

**阻断项：**
- P0-1 锁失配：只读核对 HEAD 返回 LOCK_MISMATCH，失配文件 70 个，v2/locks 未随实现更新。
- P0-2 无人类审批：最近 30 个提交作者全为 Agent <agent@local>。
- P1-1 唯一清单仍有 60 行旧“待第2轮独立复审”等状态未对账。
- P1-2 claims 仍有 4 项 open，未明确处置。
- P1-3 稳定版证据尚未形成绑定固定提交、可复跑、经人类签署的审核包。

**放行条件：**
- 冻结目标 commit，整理 v2/locks diff/理由/影响面并取得人类批准后重封锁，独立复核 lock.py status 通过且锁与工作树一致。
- 对 60 行旧状态逐条核对，写明 TXT 编号、最新独立复审轮次、HEAD、符合/部分符合/不符合及证据位置；唯一清单与 .bak 字节一致并记录 sha256。
- 4 个 open claims 逐项列出，能修则修复关闭；不能立即关闭的由人类书面接受并说明风险边界、责任归属、期限；最终 0 open 或已有明确人类接受记录。
- 形成包含确切 commit、clean clone/archive 记录、全量测试、manifest、claims、oracle、CI、E2E、关键产物 sha256、锁审批单、清单哈希、独立审核结论与人类签署的稳定审核包。
- 发布后从 clean clone 再次复跑并比对提交哈希与全部证据哈希，确认无漂移。

### 主代理 / 实现总控 — 不同意当前标为稳定版，建议维持稳定候选/RC

814 项测试与 E2E 证明实现质量较强，但均属 Agent 侧证据，不能替代人类审批、锁信任锚与审核台账对账。

**阻断项：**
- P0 人类审批与 v2/locks 重封未完成。
- P1 唯一清单旧行级状态未对账、claims 4 open 未显式裁决。
- 稳定版证据需绑定当前确切 commit 并形成可视化人类审核包。

**放行条件：**
- 保持 RC/非稳定版标记，不创建或覆盖稳定版 tag。
- 提交可视化人类审核包与清单对账工作表，逐项展示绿灯/红灯与证据哈希。
- 完成清单逐行对账和 open claims 处置后，由人类签署重封锁与最终放行。
- 封版后 clean clone 复跑并比对哈希。

## 人类签署区

人类审核者：____________________  日期：__________  结论：____________________

锁文件 sha256：____________________________________________________

签署意见：

____________________________________________________________________

> 本文件为 DRAFT / 未签署，禁止 AI 代签；人类签署前必须完成 P0-1、P0-2、P1-1、P1-2、P1-3。
