# VERDICT-49 · r5 需求层级与规范顺序独立复核裁决

- 复核身份：固定 reviewer（独立审核工程师，AI，**非人类审批人**；不代人类签署）
- 复核日期：2026-12-19（UTC+8）
- 工作树：`/home/user/Doubao/chats/38461119290187010/unifiedsystem`
- 待复核包：`v2/evidence/audit-review-r5-20261219/`
- reviewer 独立目录：`v2/evidence/audit/reviewer-20261219-r5/`
- 结构化复核记录：`v2/evidence/audit-review-r5-20261219/reviewer-progress.json`

## 0. 阶段定性与门禁口径（用户 2026-12-18 / 2026-12-19 口径）

当前处于**程序设计 / 实现阶段**。冻结锁尚未正确造好、未经人类审核、未启用，未到用锁阶段；本轮复核**不以** `lock.py status / seal` 作为阶段 2 门禁。锁的启用、解锁与治理留待人类终审后按规范另行办理。本裁决不伪造审批人，不执行 seal，不改生产实现、历史裁决原件、r4 包与 r5 lead 原始 JSON/HTML。

r5 触发背景：用户否决 r4，原话「这不是需求，这只是实现需求的一些条目，不要颠倒因果。按规范的顺序来」，并给出《统一体系统·新会话实现任务书》。本裁决按规范顺序独立复核 r5 是否恢复了正确的因果层级。

### 0.1 r5 包文件哈希（独立复算，与声明一致）

| 文件 | 实测 sha256 | 大小 |
|---|---|---|
| `requirements-source.json` | `4bf42b62b4c7832b1e83f9bbe9c08f3902e144c5685e97bc9d590b9861756ddd` | 13,704 B |
| `stage-gates.json` | `8a4447c82f22053085860203a82262c202a6bafabd92a5ef6e9825654dbb8329` | 10,199 B |
| `implementation-items.json` | `1c229b8ca9569b357cf0fb9b49993f70ff46004d85035656f072866a31ca83c0` | 150,711 B |
| `nonconformance.json` | `7d748da44c3faffd6eb14b5b93e3800ef208fcaa0fc267e09e6b025afec72c5b` | 21,481 B |
| `docs-evidence.json` | `5bc6d69c7abc55a0bf27725ca435c4f2b51832d618d329db65295ec82659247b` | 41,006 B |
| `progress.json` | `9f3aa56d8ed15f8785d97fa8395f9708c26a6904824fdbf8b8e18cc188e206db` | 1,703 B |
| `AUDIT-REVIEW-R5.html` | `78f2d83f9f8bc0fc890152af95ed5c47d1240eb5098ab11466e298a80dab09f2` | 1,309,268 B |

> 任务书全文未包含在工作树内（见 F.2 局限说明）；本裁决的需求源核对以 `requirements-source.json` 内 §引用 + `docs/` 30 份设计文档为回溯依据。

---

## A. 因果层级复核（需求源 vs 派生条目）

### A.1 需求源 16 条（`requirements-source.json`）

- 共 **16** 条（REQ-01…REQ-16），每条含 `goal / text / source / acceptance / derived / stage / status / opinion`，字段完整。
- 来源归类：任务书 §〇最终验收、§一业务域、§二/§三体系与速查表、§四阶段、§五铁律、§六汇报；设计文档 v0.7/v0.5、v7.0–v25.0、v6.0/v2.0/v5.0。
- 状态分布：**已验证 7、部分 5、后续阶段 4**。
- 逐条核对：REQ-01 为最终验收总纲（经 REQ-13 阶段门禁挂靠）；REQ-11（阶段4 四入口同源）、REQ-15（阶段3 业务铺开）为后续阶段目标，当前无派生条目，与「未开始不虚报」一致；未见把纯实现条目混入需求源。

### A.2 派生实现条目 195 条（`implementation-items.json`）

- 共 **195** 条；**每条 `is_requirement_source=false`**，均带 `layer` 与 `parent_req`。
- 层级分布：派生实现约束（约束总表）99 + 阶段验收条件（阶段2）44 + 后续设计规格（ST5，非阶段2门禁）39 + 文档一致性核对 1 + 审核流程规范（派生）12 = **195**。
- 父需求挂靠：复合父需求（如 `REQ-05/06/07/08`、`REQ-13/14`）归一化后逐条可解析到 REQ-01…16，**无悬空 parent_req、无挂靠遗漏**；未发现指向派生条目的自引用。
- 后续设计规格 39 条（H1–H25 25 + 工作台 v2.0 14）全部挂 `REQ-16`，明确标注 **ST5、非阶段 2 门禁**，未再判为阶段 2 P0 阻塞。
- 派生状态：已验证 136、部分 19、未覆盖 33、后续阶段 6、进行中 1。

### A.3 残留因果倒置检查

- 检索 r5 JSON：除 NC-01/09/11 与 REQ-16 意见中**作为历史描述**引用 r4「需求矩阵」称谓外，未发现把 195 条重新命名为「需求」或混同统计；需求源与派生台账分开命名、分开计数。
- 唯一非阻塞措辞意见：NC-09 `reviewer_comment` 仍以「需求矩阵 195 行」描述 r4 旧包，建议后续改为「195 条派生实现条目台账」，以免再次误读（记入 `reviewer-progress.json` OBS-01）。

### A.4 NC-11 复核结论

NC-11 记录前版 r4 因果倒置：把 195 条派生条目/H/WB 当「需求矩阵」，并把 H/WB 判 P0 阻塞。独立复核确认 r5 **已完成纠正**：① 16 条真实需求单列；② 阶段 0→4 门禁与四件汇报单列；③ 195 条降级为派生台账并补 `layer/parent_req/is_requirement_source=false`；④ H/WB 重定位为后续设计目标；⑤ 缺口按层级重分层。纠正方向与 spec §12.1 一致，方案/意见合理。**NC-11 复核通过。**

---

## B. 规范顺序与文档证据复核

### B.1 规范固化（spec §12 / 4-审核规范.md）

- `v2/spec.md` §12 已固化：12.1 因果层级（禁止倒置）、12.2 规范施工顺序（阶段 0→1→2→3→4 与每阶段四件汇报）、12.3 设计阶段锁治理口径、12.4 审核包呈现顺序（需求源→顺序门禁→派生台账→缺口→封存→人类终审签署区）。
- `v2/docs/4-审核规范.md` 已同步摘录 §12 全文，两者一致。
- 与任务书 §四阶段顺序、§六「每阶段只报四件」口径相符。

### B.2 阶段门禁与四件汇报（`stage-gates.json`）

| 阶段 | 状态 | 四件汇报 |
|---|---|---|
| 阶段 0 · 纲与结界 | 实现/测试证据齐；「上锁」待人类终审后重封 | 六件事证据 / 画布截图 / 测试输出 / 下阶段计划 齐备 |
| 阶段 1 · 纵向打通 | 实现/测试侧通过（3 体等价命名；核心 diff=0 已核；锁/冻结判据待人类终审） | 齐备 |
| 阶段 2 · 协议全空间 + 语义完备 | 实现/规范侧复核通过，供人类终审；阶段3 未开始 | 齐备 |
| 阶段 3 · 业务铺开 | **未开始（0/15）** | 如实记为未开始，未用阶段 2 截图冒充 |
| 阶段 4 · 自举与收口 | **未开始（0/9）** | 如实记为未开始 |

- 阶段 0/1/2 每阶段四件齐全，无多报/漏报；阶段 3/4 未做未写成已做。
- 阶段 1 命名事实：任务书原 3 体名 `src.bars / calc.ma20 / sink.factor`；当前 config 为等价 `tick_source / factor_calc / sink.factor`；`test_stage1_vertical.py` 18 passed 覆盖 C1–C6；`stage1/REPORT.md` 明确标注为**时点快照**，不冒充当前证据。该处理如实。

### B.3 30 份文档四行摘要核验（`docs-evidence.json`）

独立脚本 `verify_docs.py` 逐份复核 `docs/` 磁盘文件：

- 任务书称 **31** 份，磁盘实有 **30** 份（11 背景 + 19 现行）；偏差在包内与 `3-速查表核对.md` 如实记录。
- 30 份**全部存在**；sha256 全部一致、字节数全部一致、摘要字段（类别/标题/版本/失败模式/机制/约束条数/哈希）无缺；列出清单与磁盘文件双向一致（无列出不在磁盘、无磁盘未列出）。
- 约束总表：文档声称 **128** 条，12 组硬约束表实表 **99** 行（S6/L10/E10/U16/K5/M11/B6/V11/G7/T6/A6/C5），**差 29**；另 C1–C9 为文档间冲突裁决 9 行（非硬约束）。该缺口与 NC-10 一致。
- 9 个锚点（手写核心常数 / 8 字段 / R1–R16 与层容量 / 生成流 / 三结界 / 可视化 / 六件事 / 进度）在 `3-速查表核对.md` 中 **9/9 一致、冲突 0**。
- 任务书 3 处事实偏差已在速查表核对文档记录：① 文档 30 非 31；② 前 11 份版本号 v0.2–v6.0 非连续编号；③ 不存在 v0.6 执行计划文件。

---

## C. 关键事实与测试门禁复核

### C.1 锁状态独立复跑

- `python3 v2/tools/lock.py status` → **exit 1 / `LOCK_MISMATCH`**，差异 **9 项**：
  1. `meta/meta/assemble.py`
  2. `meta/meta/canvas.py`
  3. `meta/meta/meta_body.py`
  4. `formation/seal/formation.py`
  5. `terminal/terminal/server.py`
  6. `terminal/terminal/static/design-view.css`（新增）
  7. `terminal/terminal/static/design-view.js`（新增）
  8. `terminal/terminal/static/index.html`
  9. `terminal/terminal/static/terminal.js`
- `python3 v2/tools/lock.py pending` → exit 0，3 项待审批：`A-form-bit-order`、`B-ui-forced-visualization`、`C-module-switch-compile-elimination-syncviz`；`approvers=[]`、无 signer。
- `seal.lock.json` 2318 B，sha256 `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890`，未改。
- 口径说明：该 9 项差异属「阶段 0 上锁/重封待人类终审后闭环」，按用户设计阶段口径**不作为阶段 2 复核门禁**；事实如实列出，未掩盖、未伪造审批、未执行 seal。

### C.2 测试与实现门禁（独立复跑，均 exit 0）

| 命令 / 套件 | 实测 | 证据日志 |
|---|---|---|
| `python3 -m pytest v2/tests -q` | **485 passed in 96.36s** | `01-pytest-full.log` |
| `test_stage2_fullspace.py` | **75 passed**（32 形态表 / 30 合法往返 / F00+F16 被拒 / 三表示一致） | `02-test_stage2_fullspace.log` |
| `test_stage2_delete.py` | **13 passed** | `02-test_stage2_delete.log` |
| `test_backpressure_s9.py` | **13 passed** | `02-test_backpressure_s9.log` |
| `test_stage2_delay_feedback.py` | **34 passed** | `02-test_stage2_delay_feedback.log` |
| `test_stage1_vertical.py` | **18 passed**（C1–C6） | `02-test_stage1_vertical.log` |
| `test_formation_block.py` | **37 passed** | `02-test_formation_block.log` |
| `test_body_form.py` | **17 passed** | `02-test_body_form.log` |
| `test_engine.py` | **12 passed** | `02-test_engine.log` |
| `test_env_rules.py` | **18 passed** | `02-test_env_rules.log` |
| `python3 v2/tools/loc.py` | engine 332 / meta 573 / seed 157 / formation 286 / body_form 104 / stub 27，全 OK | `03-loc.log` |
| `python3 v2/cli.py check` | ok=true、problems=[]、`operator_layer.checked=14` | `04-cli.log` |
| `git diff --stat HEAD -- v2/engine` / `git status --short -- v2/engine` | **空**（engine 零改动） | `05-engine-diff.log` |
| 语义矩阵 `s27-semantic-matrix.py` | 25 行、**S9 强=14**、缺失 0 | reviewer 目录 |

### C.3 截图真实性

- 引用截图均存在：`stage1/canvas.png`（1600×900）、`stage2/visual-review-20261218/shots/01-live-canvas.png`（1840×1160）、`04-protocol-design-overview.png`；r5 自检截图 `r5-order.png / r5-requirements.png / r5-gaps.png`（1720×1100，RGB 真实图像，非占位）。
- 独立查看 `r5-order.png`：阶段 0/1/2 证据、四件汇报、时点快照声明与 16/7/5/4 计数均为真实渲染；未发现静态伪造运行数据。

---

## D. HTML 结构自检与内嵌一致性

独立 Playwright/Chromium 打开 `AUDIT-REVIEW-R5.html`（脚本 `check_html_r5.py`，结果 `html-r5-report.json`）：

- 5 页签：①规范顺序与阶段门禁 ②需求源 16 条 ③派生条目 195 条 ④缺口 11 项 ⑤文档四行摘要 30 份。
- 渲染计数：需求 **16**、派生 **195**、缺口 **11**、文档 **30**、阶段 **5**；与 `requirements-source.json / implementation-items.json / nonconformance.json / docs-evidence.json / stage-gates.json` 及 `progress.json` 逐项相等（非静态占位）。
- 筛选：需求 已验证 7 / 部分 5 / 后续阶段 4；派生 已验证 136 / 未覆盖 33；检查器含 ID、目标、出处、验收、阶段、状态、派生（关联需求）；NC-11 在数据中且详情可展开。
- 自包含：外部 http 资源 **0**、无 `<link>`、无 http img；**`pageerror=[]`、console error=[]**。
- `check_r5.log` 声称（req 16 / derived 195 / H-WB 39 / nc 11 / doc 30 / doc 哈希 30 / 无外链 / pageerrors []）与本轮实测一致。

---

## E. 边界与历史核对（未改动）

### E.1 历史裁决 VERDICT-42–48

| 裁决 | 实测 sha256 | 核对 |
|---|---|---|
| VERDICT-42 | `45805ed05211beaa254c2d57623438465ba5a5723de490f0e777c7fb95c82e9c` | 未变 |
| VERDICT-43 | `4f8ffee23858b544d711e908de5a227d5a509fe75e951362ed2ad861c0c5a6d1` | 未变 |
| VERDICT-44 | `66a0c6f83dc29bc16a1c9cfc4c25cca9716a4afce7a735518fab871431792660` | 未变 |
| VERDICT-45 | `f0a93623bd70d6e94a3c8df7121da8dbdb91b56d384a0f5c4dafee265a8441ca` | 未变 |
| VERDICT-46 | `c763bc29a795e2179405bb0507ffddc12d27997d11249cacc5b42e41113445a7` | 与基线一致 |
| VERDICT-47 | `113b6d3f95fba7986f8859420a77698c8a32c827b2d9ec892972619cdc96df0f` | 与基线一致 |
| VERDICT-48 | `6ba03825c1e96fe485f59bed8444721615c53d549ff5ae0ea9ebf73b1d0584bd` | 未变 |

### E.2 r4 包未被改动

- r4 `requirements.json` `355a5856f2b1452e0750326afc1d25a16ffc1fd537ea5194c0e4d0570c081eaf`；`nonconformance.json` `820cec774c5045320c8ba8bc59e159dde4147e465f6b1f6060f4cb872626cf2a`；`progress.json` `8df648dad1ffe5cf3381cf2b7f57e44d8ab8f174398d9d571411e6215d474eff`；`reviewer-progress.json` `1e422be0388e76036fac321b6a66861ae3685ccbd3a6b2ea28bf0105ea3eb1fb`。
- 基线封存 `b91c8a537aace1c39eaf930ce7e88408f2c5731f7d0b7b15a0ecde680e20dec5`（786,916 B）未改动；R4-R 后追加的最终备份 `8db16e57d5db61156c20ddb3469cff8878d2932ae61f22c768952bc577b74303`（866,879 B，228 文件，**无 `v2/locks` 条目**）为进度档案，非治理审批。

### E.3 锁 / 审批 / 生产实现

- `seal.lock.json` sha 与大小未变；3 项审批仍 pending、`approvers=[]`、无 signer；未执行 seal。
- `v2/engine` git diff/status 为空；reviewer 未修改生产实现、锁/审批 JSON、历史裁决与 r4 包。

---

## F. 开放缺口、局限与结论

### F.1 仍需后续收口的开放缺口（不构成本轮阻塞）

1. **NC-03/04/07 验收测试与工具尚未落地**：`test_lock_trust_root.py`、`test_k5_soft_warning.py`、`test_resource_protocol.py`、`test_layers_report.py` 与 `v2/evidence/test-layers/` 尚不在磁盘；`lock.py` 仍 557 行，CON-L9 未覆盖、K5/M8/T2/T3 仍部分。方案验收点已写入，但实现未关闭；须落地并跑通复验后才能转已验证、关闭 NC。
2. **阶段 3/4 与后续设计目标未开始**：H1–H25 完整界面、自由工作台 v2.0、A1–A6、B1–B6、100 算子/容器 A–I 属 ST5/阶段3/阶段4 目标；当前 0/15、0/9，保留路线不虚报，最终收口前必须完成。
3. **约束总表 29 条文档缺口**：128 vs 99 差 29 待按 NC-10 补行或修正计数，并加自动计数校验测试。

### F.2 复核局限说明

《统一体系统·新会话实现任务书》全文未包含在工作树内，16 条需求源的 §引用未能逐字对照任务书原文；本轮以 `docs/` 30 份设计文档与包内证据为回溯依据。若人类终审时提供任务书原文，应对 §〇/§一/…/§六 逐条补做出处核对。

### F.3 裁决结论

**r5 层级与规范顺序复核通过，供人类终审。**

依据：需求源 16 条与派生台账 195 条分离统计、因果层级恢复；阶段 0→4 门禁与四件汇报如实，阶段 3/4 未开始不虚报；30 份文档摘要逐份核验一致；全量 485 passed、focus 套件计数与 loc/cli 达标、engine 零改动；HTML 自包含、内嵌数据一致、无 pageerror；历史裁决、r4 包、锁与审批未改。

**边界说明**：当前为程序设计/实现阶段，锁尚未正确造好、未经人类审核、未启用；本轮不以 `lock.py status/seal` 作为门禁。人类终审通过后，锁的启用、解锁与治理按规范另行办理；本裁决由 AI 独立审核工程师出具，不构成人类签署。开放缺口收口前，不得宣布项目最终完成。

### 复核证据索引

- 独立目录：`v2/evidence/audit/reviewer-20261219-r5/`
- 脚本：`verify_docs.py`（文档哈希/字节/字段）、`check_html_r5.py`（HTML 渲染与内嵌一致）、`capture_shots_r5.py`（独立截图）
- 报告：`docs-evidence-report.json`、`html-r5-report.json`
- 独立截图：`raw/01-order.png`、`raw/02-requirements.png`、`raw/03-gaps.png`、`raw/pageerror.txt`（空）
- 日志：`01-pytest-full.log`、`02-*.log`、`03-loc.log`、`04-cli.log`、`05-engine-diff.log`
- 结构化记录：`v2/evidence/audit-review-r5-20261219/reviewer-progress.json`

---

## Addendum（OBS-01 修正后增量复核）· 2026-12-19

### A1. 增量背景
lead 按本裁决 OBS-01 非阻塞措辞意见修正 NC-09 `reviewer_comment`，并重建 r5 包（rebuild 更新 generated 时间戳，7 个 JSON/HTML sha 全更新）。本轮仅做增量复核，未改 lead 文件、未 seal、未伪造审批。

### A2. NC-09 措辞与全包残留扫描
- NC-09 `reviewer_comment` 已改为：「195 条派生实现条目台账（非需求源；r4 旧称已纠正）、进度 R1→R4、NC-01–10 意见与方案、SEALED-PROGRESS 封存备份齐备；旧包仅历史留存，不再作为主审核包。」NC-09 其余字段与 11 项缺口、16/195 数据未变。
- 全包（requirements-source / stage-gates / implementation-items / nonconformance / docs-evidence / progress / README / HTML）扫描「需求」：合法归属 16 条需求源；r4 历史错误叙述明确标注为旧版倒置；派生条目 text 内「需求」为源文档/约束原文。**未发现把 195 条派生条目当前仍称为「需求」的残留。**

### A3. 计数与挂靠复算（未变）
- 需求源 16：已验证 7 / 部分 5 / 后续阶段 4。
- 派生条目 195：`is_requirement_source=false` 全部 195；层级 约束总表 99 / 阶段2 44 / ST5 39 / 文档一致性 1 / 审核流程 12；状态 已验证 136 / 未覆盖 33 / 部分 19 / 后续阶段 6 / 进行中 1；父需求归一化后悬空 0。
- 缺口 11、文档 30、阶段 5。`check_r5.log` 与实测一致（pageerrors []、无外链/link/http img、CHECK PASS）。

### A4. 重建后 7 文件 sha256（独立复算，与 lead 声明一致）

| 文件 | 实测 sha256 | 大小 |
|---|---|---|
| `AUDIT-REVIEW-R5.html` | `53a6337b104338d9e6363f01b1ef6a5a7cda8edafd96827b3682a12c1dac46c5` | 1,309,306 B |
| `requirements-source.json` | `441932c5ef03174a968534e961e92dc1df9f5a30ec941660289899692117c3e7` | 13,704 B |
| `stage-gates.json` | `e29fd69d12b7358818b4ab6d632986022defc5503be5d7010368bce16503ed53` | 10,199 B |
| `implementation-items.json` | `6c5b146c68bf5ae02df0946f48e7f5581a6cfe6bdd3a5d3e55ed137e1eab1e42` | 150,711 B |
| `nonconformance.json` | `e4e77f4a8d31aa2df4ece59bfeec257f8452ca3a5eaddad669091d0f603ea5d4` | 21,519 B |
| `docs-evidence.json` | `d821bab948bed2e675495c9471413f6004aa870ae6a91265c9f0c76c5c641e1c` | 41,006 B |
| `progress.json` | `f62387d45ed6e460bad3a0fa1abeca8b41427fff3b137f6ffcd61da6e3c212b5` | 1,703 B |

### A5. HTML 独立渲染复核
Playwright/Chromium 重开重建 HTML：5 页签；渲染 16/195/11/30/5；内嵌 DATA 与更新后四个 JSON + progress 全部相等；筛选 需求 7/5/4、派生 136/33；NC-11 详情可展开；外部 http 资源 0、无 `<link>`、无 http img；**pageerror=[]、console error=[]**。独立截图见 `raw/01-order.png / 02-requirements.png / 03-gaps.png`。

### A6. 边界复核（未改）
- VERDICT-42…47 sha 未变；VERDICT-48 `6ba03825c1e96fe485f59bed8444721615c53d549ff5ae0ea9ebf73b1d0584bd` 未变。
- r4 包 requirements `355a5856…`、nonconformance `820cec77…`、reviewer-progress `1e422be0…` 未变。
- `seal.lock.json` sha `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890` 未改；3 项审批 pending、无 approver/sign；未执行 seal；`v2/engine` git diff/status 为空。

### A7. 增量结论
**r5 层级与规范顺序复核通过，供人类终审。** OBS-01 已关闭；OPEN-01（NC-03/04/07 验收测试与工具未落地）、OPEN-02（阶段 3/4 与后续设计目标未开始）、LIMIT-01（任务书全文不在工作树）维持原判，须在收口前关闭。设计阶段锁未启用，不作为本轮门禁；人类终审与后续锁治理另行办理。
