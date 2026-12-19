# 统一体系统 · R5 审核包（按任务书规范顺序重创）

> 日期：2026-12-19　｜　触发：用户指出 r4「这不是需求，这只是实现需求的一些条目，不要颠倒因果。按规范的顺序来」，并给出《统一体系统·新会话实现任务书》。

## 为什么重创（因果纠正）

R4 把 195 条约束总表/阶段验收/H1–H25/工作台验收/审核流程统一命名为“需求矩阵”，并把 H1–H25 与工作台判为 P0 阻塞，导致阶段 2 被错误呈现为未收口。R5 按规范恢复因果层级：

1. **需求源（16 条，`requirements-source.json`）**：只来自任务书最终验收（§〇）与设计文档业务/体系目标（v0.7 业务、v7–v25 现行架构目标、v6/v2 后续人工界面目标）。
2. **规范顺序（`stage-gates.json`）**：读文档（30 份四行摘要）→ 约束总表/速查表核对 → 阶段 0 纲与结界 → 阶段 1 纵向打通 → 阶段 2 协议全空间/语义完备 → 阶段 3 业务铺开 → 阶段 4 自举收口。每阶段只报四件：六件事证据、画布截图、测试输出、下阶段计划。
3. **派生实现条目（195 条，`implementation-items.json`）**：不是需求源，仅作追溯台账；每行带 `layer`、`parent_req`、`is_requirement_source=false`。其中 39 条（H1–H25 + 工作台 14）明确标为后续设计规格（ST5，非阶段 2 门禁）。
4. **缺口/方案（11 项，`nonconformance.json`）**：NC-01/02 从“阶段 2 阻塞需求”重定位为后续设计目标；新增 NC-11 记录 r4 因果倒置纠正，待固定 reviewer 复核。
5. **规范固化**：`v2/spec.md` §12 写入需求源头/派生条目层级/阶段顺序/锁治理口径；`v2/docs/4-审核规范.md` 同步摘录。

## 复核结论（2026-12-19）

- 固定 reviewer `VERDICT-49`：**r5 层级与规范顺序复核通过，供人类终审**（独立 485 passed 96.36s、loc/cli 达标、engine 零改动、30 文档摘要核验一致、HTML 16/195/11/30/5 与数据一致、无外链、pageerror=[]）。
- VERDICT-49 增量复核（OBS-01）：NC-09 `reviewer_comment` 中 r4 旧称“需求矩阵 195 行”已改为“195 条派生实现条目台账（非需求源；r4 旧称已纠正）”；全包无把 195 条称为需求的残留（除历史错误叙述明确标注）。
- 最终包 7 个主文件 sha256（增量复核后）：
  - `AUDIT-REVIEW-R5.html` `53a6337b104338d9e6363f01b1ef6a5a7cda8edafd96827b3682a12c1dac46c5`（1,309,306 B）
  - `requirements-source.json` `441932c5ef03174a968534e961e92dc1df9f5a30ec941660289899692117c3e7`
  - `stage-gates.json` `e29fd69d12b7358818b4ab6d632986022defc5503be5d7010368bce16503ed53`
  - `implementation-items.json` `6c5b146c68bf5ae02df0946f48e7f5581a6cfe6bdd3a5d3e55ed137e1eab1e42`
  - `nonconformance.json` `e4e77f4a8d31aa2df4ece59bfeec257f8452ca3a5eaddad669091d0f603ea5d4`
  - `docs-evidence.json` `d821bab948bed2e675495c9471413f6004aa870ae6a91265c9f0c76c5c641e1c`
  - `progress.json` `f62387d45ed6e460bad3a0fa1abeca8b41427fff3b137f6ffcd61da6e3c212b5`
- 开放缺口（非本轮阻塞）：NC-03/04/07 方案验收测试/工具尚未落地；阶段 3/4 与 H1–H25/工作台 v2.0/A1–A6/B1–B6 未开始；约束总表 128 vs 99 差 29；锁重封待人类终审。

## 包内文件

- `AUDIT-REVIEW-R5.html`：自包含交互审核台（5 页签：①规范顺序0→4 ②需求源16条 ③派生条目195条 ④缺口11项 ⑤文档四行摘要30份；内嵌阶段1/2真实截图；无外链/无 `<link>`）。
- `build_r5.py`：可重建脚本；`check_r5.py` / `check_r5.log`：Playwright 自检（5 stage / 16 req / 195 derived / 11 nc / 30 docs；pageerror=[]）。
- `requirements-source.json`、`stage-gates.json`、`implementation-items.json`、`nonconformance.json`、`docs-evidence.json`、`progress.json`：结构化审核记录。
- `reviewer-progress.json`、`VERDICT-49`（在 `../audit/VERDICT-49-order-audit.md`）：固定 reviewer 复核产物（不改历史 VERDICT-42–48）。**复核结论：r5 层级与规范顺序复核通过，供人类终审**；OBS-01 已关闭（NC-09 措辞已改为“195 条派生实现条目台账（非需求源）”并增量复核）；开放缺口 OPEN-01/02、LIMIT-01 保留。
- `raw/`：自检截图；`SEALED-PROGRESS/`：复核后封存备份（只增不改 r4 历史备份）。

## 本轮关键事实（不掩盖）

- **阶段 0 锁治理**：`python3 v2/tools/lock.py status` 实测 exit 1 / `LOCK_MISMATCH`，9 项差异（meta/assemble.py、meta/canvas.py、meta/meta_body.py、formation/formation.py、terminal/server.py、terminal/static/index.html、terminal.js、design-view.css/js 新增）；`seal.lock.json` 2318 B sha256 `6c42de22…ac22890`，A–H 审批 pending、approvers=[]。按用户设计阶段口径**不作为阶段 2 复核门禁**；任务书阶段 0“上锁”列为待人类终审后重封的显式缺口，不伪造审批/不执行 seal。
- **阶段 1 命名事实**：任务书原 3 体名为 `src.bars`/`calc.ma20`/`sink.factor`；当前 config 中为等价 `tick_source`/`factor_calc`/`sink.factor`，`test_stage1_vertical.py` 18 passed 覆盖 C1–C6。旧 `stage1/REPORT.md` 是时点快照，不冒充当前证据。
- **阶段 2**：实现/规范侧复核通过，供人类终审（VERDICT-48；R5 待 VERDICT-49）。阶段 2 范围 6 体/15 语义/10 场景/T2-1..8/删除/开关/UI 同源，不含后续 ST5 完整人工界面。
- **阶段 3/4**：未开始（0/15、0/9），保留路线，不虚报。

## 审核口径

审核工程师固定 reviewer，只续作不另派；不得改生产实现、锁、审批、历史裁决；不得伪造人类审批或执行 seal。方案通过 ≠ 缺口关闭：H/WB、A1–A6、B1–B6、L9/K5/M8/T2/T3 分层报告与锁重封仍须在后续阶段实际验收。
