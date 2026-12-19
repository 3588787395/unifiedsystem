# VERDICT-23 · 复核 `v2/evidence/revpack-20261216/`（阶段 2 人类审批前置材料包）

- 审核员：reviewer（固定独立审核员，非作者）
- 时刻：2026-12-16 23:2x–23:4x (+08:00)
- 对象：`v2/evidence/revpack-20261216/`（`REVIEW-MATERIAL-PACK.md` 319 行 / 36943 B；`AUDIT-PAGE.html` 19772 B；`raw/01..22*`；`probes/p0..p11`；`shots/*.png` 5 张）
- 本审回答 lead 第 55 轮之问：**材料缺项 / 不实之处**，以及 **是否达到「可提交人类决策的材料完备」**。
- 本审未签 A/B/C，未评估任何签署意向；未改任何实现码/配置/锁/审批 JSON；除本文件外未写新文件。

## 一、判定（结论）

**未达到「可提交人类决策的材料完备」——暂不可提交人类决策。**（与包内 L9/L25 自述「尚未具备，暂不审签」一致。）

- 本包在**可核项上大体真实**（§二逐项复得），较此前材料有实质补证；
- 但仍存在 **8 项阻断性缺项**（§四）与 **4 处本包自身不实/错位**（§三），其中 2 处为算术不实、2 处为措辞/引用问题；
- **裁决不变**（§六）：阶段 2 未验收 / 暂扣；阶段 1 前置锁红（15 MATCH / 8 MISMATCH）；S9 已定未通过（技术缺口）；32 形态表部分通过 / 未验证；人类审批材料尚未具备，暂不审签。

## 二、独立复得（本审亲自重跑/重读，与包内数一致）

| 项 | 本审动作 | 结果 |
|---|---|---|
| 锁表 | 重跑 `probes/p4_hashes.py`（只读） | 23 锁文件：**15 MATCH / 8 MISMATCH**，8 名单与 raw/02/03、raw/13 逐字一致：engine/timer.py、meta/assemble.py、meta/canvas.py、meta/meta_body.py、seal/formation.py、terminal/server.py、terminal/static/index.html、terminal/static/terminal.js |
| DECISION A/B/C | 重读 raw/13、raw/12 | 三份 `status=pending, approvers=[]`；A changed 1；B changed 9（in-seal 6 + out 3）；C changed 12 条目 + glob 14 body.yaml；B：5 stale / 4 一致；C：7/7 after 一致、4 个 before 为 stale；A 盘=锁=HEAD=`02c3231e3b15`，`6e10c0e5d0` 取不到（exit 128），`c0d6374` 已含新位序 |
| 32 形态 | 重跑 `probes/p6_forms.py`（只读） | 文档解析 32/32；form_number 错 0、decode_bits 错 0、合法位错 0、formation 错 0；**标签不符 2**（F00 文档「纯惰性」vs 实现「无能力且无 children」；F16「纯状态」同）；FORM_NAMES 30；`form_table()` rows=32、illegal `['F00','F16']`；旧位序复现 8/32 |
| S9 反例 | 重跑 `probes/p7_s9_counter.py`（只读） | `Bus.subscribe` 签名 `['self','body_id','stream_name']`，3 参调用 TypeError；block 推 3 → `sent=3 dropped=0 buffer=1 bp=2`（静默丢 2）；drop 对照 dropped=2；`counters['prod'] {in:3,out:3}` 而成功 1 → out 计尝试；engine 无 snapshot/restore、`bus.restore_state` 空；生产配置 18 流曾触背压 0 |
| 闸门图元 | 重跑 `probes/p8_gate_text.py`（只读） | frame ops=308；gate 15（1 box + 14 row）；14 行逐字含形态号与 M1●–M11●，全部「闸门过」；尾 6 关键词命中全 0（审批/批准/approv/appro/pending/待签） |
| 锁/CLI/LOC | 重读 raw/02–07 | 锁 status/verify 均 exit 1（8 MISMATCH）；pending 3；`cli check` ok / problems []；`cli verify` ok / mismatches []；engine 332、meta 657、seed 157、formation 286、body_form 104、stub 27 |
| 全量测试 | 重读 raw/01、raw/16a/b/c | exit 1；`1 failed, 442 passed in 255.67s`；唯一失败 = `test_pipeline_e2e.py::test_config_change_updates_canvas_within_budget` L143（中位 46.36ms > 25ms 预算，样本 9.25..112.29）；单跑 3 次 0 exit（2.59/2.59/2.58s） |
| 活画布 | 重读 raw/18/19/20/21、raw/22；`vision` 看 `shots/revpack-gate.png` | 帧哈希 4 个不同值（614ca… → 285c7… → c8a86… → 4d079…）；pageerror 0；协议表面板 742 字含 R1–R16、F00–F31；p9：ticks=171、6.10s、anomaly_samples=90、prims=312（broken 10, card 246, gate 15, link 18, partical 18, progress 2）、4 红框文案逐字与包一致；截图确认可见「闸门/开关」面板、calc.ma20 F28 等门禁行与 M1–M11 开关片 |
| 清单边界 | 重读 raw/22；查三 DECISION JSON 与 PENDING-APPROVALS.json mtime | raw/22：除缓存/运行时产物（`.pytest_cache/.../lastfailed`、`v2/artifacts/factor_ma20.jsonl`、`v2/v2/artifacts/factor_ma20.jsonl`）外无新增变化；`locks/decisions/*.json` 与 `PENDING-APPROVALS.json` mtime 均早于本轮（≤12-16 03:20），本轮未改；HEAD=84d8786 未变 |

## 三、本包自身的不实 / 错位（须改）

1. **§3.2 表 L149 算术不实**：「after 比对：**5 个 in/out 项与磁盘不一致（stale）**，**3 项**与磁盘一致」。
   实际一致项为 **4**：`terminal/server.py`、`engine/timer.py`、`cli.py`、`runtime/spawn.py`（包内 L151 自己也列了 4 项与 4 个哈希）→ 应改为「**4 项一致**」。
2. **交叉引用错位**：
   - L175「若批准 S9 路径 A2（见 **§四**）」——本包 §4 是「32 形态逐项复核」，S9 在 §5（标 ④）；无 §四 节。
   - L25「仍有本包 **§七** 列出的缺口/矛盾」——§7 是决策表；「仍未具备」清单在 §8（L299–305）。
3. **措辞超证据**：§3.3 回退缺陷与 §3.2 称 4 个 before 值「在盘上/ git 中均不存在」——raw/13 只直接证其 ≠ 盘、≠ HEAD；「git 全历史中不存在」本包无对应原始输出。应补证（如 `git cat-file -e <hash>` 或 log 检索）或缩为「盘上不存在、且非 HEAD 版本（全历史存在性未检）」。
4. **L5「编制时刻：22:20–22:45」** 与最早 raw 的 start 22:17:39 不合（raw/02 起 22:17）；轻，改区间即可。

其余数字（308/15/14 行、312/10/246/18/18/2、171/90/6.10s、497/496、742、24 行文案、8 MISMATCH、3 pending、30/2/8 形态统计、693 插入/13 删除、518 行 13 测试、332/657/286/104/157/27）本审均可复得。

## 四、阻断性缺项（为什么仍判「不可提交人类决策」）

1. **审批状态不在画布**（包自认 §2.5）：改冻结层文件才能上画布 → 需人类先裁；现材料中"审批状态"仅 raw/13 文字，不在人工可视面。
2. **A/B/C 之 before/after/回退不可复核**：B 5 个 after stale、C 4 个 before stale、timer 的 before（`7a597ec8b6c1`）≠ 锁/HEAD、A 无 before 哈希（仅文字）且 git 无旧版；三份均无单独提交 → `git revert` 不可照字执行；C 的 14 body.yaml（12 份 NO_HEAD）与 3 份测试无 before/after 哈希。人类若批，批的是不可复核的数字。
3. **S9 治理冲突未裁**：引擎改动许可未给；A-1..A-5 无答复；ST2 L205–207「引擎零改动」字面不可达；A2 若做 engine 332→428，与 B/C「引擎 332 / 零改动」声明冲突；`test_dashboard_view.py` L824–825、L864 两处旧断言需重写。
4. **前置锁仍红**：8 MISMATCH 无处理方案（哪些文件由哪份 DECISION 覆盖、单 DECISION 封存缺陷、`check_decision_covers(C)`=6、`lock.py` 自身缺陷各需独立单）；「锁转绿」无路径。
5. **全量测试未全绿**：1 failed / 442 passed；耗时预算用例在重负载下失败、单跑 3/3 通过——是否接受为抖动 / 调预算 / 标记环境，需人类裁；包内只能标「未达全绿」。
6. **既有审阅发现 5 项未修**（单 DECISION 封存；`dashboard_view`/`signal_pool` 两红框卡（现场恰好又见 4 红框 + 2 断流）；「每卡渲染形态号」不实（form_* 命中 0，仅闸门行显示）；C 覆盖 6；`factor_ma20.jsonl` 触碰记录）。
7. **文档偏离未逐条裁定**：B 5 条（含判据 2/6 3s 防抖、删除自造第 7 条等）与 C 5 条（R17/R18 不在 protocool、`timers` 别名等）；且 DECISION-A 自带 `process_violation` 3 条（未批先写、改后自封、曾另派 reviewer2）——批准能否豁免、后果为何，包内未给结论。
8. **不实表述仍在仓库**：`v2/evidence/stage2/GATE-STATUS.md` L323 仍写「S9 …… 已实现、已验证……S9 成立」，与既有裁决冲突（包内已登记「未改」）。

> 另：`DECISION-U15` 仅提案（未实现、untracked），不属本轮阻断项，但需在决策表中保留其「仅方向」定位（包内 §3.4、§7 已如此写）。

## 五、给 lead 的修包要求（仅只读可做）

1. 改 §三 的 4 处：L149「3 项」→「4 项」；「§四」→「§5（④）」；L25「§七」→「§8」；编制时刻区间。给「git 全历史不存在」补 raw 证或缩措辞。
2. 在包内新增一张**「未具备清单」总表**（编号 / 项 / 归属：人类裁定 or 实现方补证 / 现状证据），把 §四 1–8 与 §7 的「不能宣称」逐项对上；避免把「未具备」散在 §2.5/§7/§8 三处。
3. 为 A/B/C 各列一张**实测 before/after 表**（注明「本表非 DECISION 原文；DECISION 原文数值为 stale/缺失」），并给「回退建议文本（供人类裁定）」——不改 JSON、不改锁。
4. 把 `process_violation` 三条、B/C 文档偏离逐条、S9 A-1..A-5 作为**待裁清单**列入决策表（现在 §7 只写「须接受」而非逐条列）。
5. 明写：**本包在 §四 未全部关闭前不得提交人类决策；本包不构成完备材料。**（现 L9/L25 已近此意，建议在 §0 与 §8 加一句绝对句。）
6. 本包修正后，只读修订 + 新 raw 头；重送我复核时只需送改动差异与新增 raw 清单。

## 六、裁决（维持，不变）

- **阶段 2：未验收 / 暂扣。**
- **阶段 1 前置锁：红**（15 MATCH / 8 MISMATCH；`lock.py status`、`verify` 均 exit 1）。
- **S9：已定未通过（技术缺口）**；A2 沙盒成品不在仓库、不构成通过。
- **32 形态表：部分通过 / 未验证**（2 处标签不符）。
- **人类审批材料：尚未具备，暂不审签。**
- 本包不改变任何既有裁决；本审不签任何 DECISION。

## 七、审阅边界

- 本轮只读：重跑包内只读探针 `p4_hashes.py`、`p6_forms.py`、`p7_s9_counter.py`、`p8_gate_text.py`（均为 lead 所附探针，执行前后 23 锁文件哈希未变，见 §二 p4 复得同表）；重读 raw/01..22；`vision` 看 `shots/revpack-gate.png`。
- 未运行 `p9_live_anomaly.py`（其会写 `v2/artifacts/factor_ma20.jsonl`，本审不重复触碰）。
- 未写新临时脚本；未修改任何实现码、配置、锁文件、审批 JSON、`GATE-STATUS.md`。
- 参考快照（本轮读时）：`REVIEW-MATERIAL-PACK.md` 319 行 / 36943 B；`AUDIT-REPORT.md` 409 行 / 78472 B；`STAGE2-BLOCKERS-RELEASE-PLAN.md` 406 行 / 65930 B。

*（VERDICT-23 完）*
