# VERDICT-22 · 阶段 2 终审（含 lead 补充材料）

> **转交说明（lead 记，非审核方文字）**：审核方 `reviewer` 在 2026-12-16 16:51 起运行时失去 `F:` 仓库读写权限（`outside worktree root`），无法自行落盘，
> 于 16:52 通过线程收尾消息把全文交给 lead。本文 §正文 为该消息的**逐字转抄**（只把 Markdown 代码围栏的显示修正，不改字），
> lead 未改任何数值、裁决或措辞。落盘时间：2026-12-16 18:1x（Asia/Shanghai）。审核方原文自述见 §正文 开头与结尾。

---

**阻塞先说：本轮无法把 VERDICT-22 落盘。**

从 16:51 起这个线程的运行时对 `F:\Downloads\allsystem\unifiedsystem` 的每一次文件操作都被拒绝，连 `echo hello` 都不例外：

```
the device could not prepare this thread's worktree:
invocation 01M9Z0SE… failed: outside worktree root
```

`bash` / `read` / `write` 全部同样报错（device 工作区根是 `C:\Users\admin\.capy\worktrees\jam_01M9Z0RY4CT6AGTEV7SK2Z6SD4`，仓库不在其下）。最后一次成功实测停在 16:04:21（`tmp_r28g_bpconfig.py`）。所以下面给出**全文内联的 VERDICT-22**，请按原文落盘到 `v2/evidence/audit/VERDICT-22-stage2-final-supplement.md`；我未在盘上创建任何文件（包括那个 `_probe_capy_write.txt` 探测文件也未创建成功）。

---

# VERDICT-22 · 阶段 2 终审（含 lead 补充材料）

审核方：固定独立审核工程师 `reviewer`。依据：文档原文 + 代码事实 + 我方实测。不采信 lead 的任何自述结论。
范围声明：按常设纠正，令牌/凭据/吊销事项不在审核范围；本裁决不含任何凭据内容。

## 一、证据快照（最后一次可核）

两份主文本在我审核期间被**重写至少两次**，以下行号对应我最后读到的版本：

| 文件 | 行数 | 字节 | mtime | sha256（前 16） |
|---|---|---|---|---|
| `STAGE2-BLOCKERS-RELEASE-PLAN.md` | 352 | 55843 | 16:02:25 | `4cf90e77705218ef` |
| `audit-20261216/AUDIT-REPORT.md` | 341 | 63977 | 16:00:36 | `4f31e7831e7455b5` |
| 上一版 plan | 309 | 47461 | 15:40:44 | `c179e3726bb11566` |
| 上一版 report | 327 | 59123 | 15:45:38 | `ce183eee7df22f26` |
| `s9-a2-sandbox.patch` | 866 | 44610 | 15:53:58 | `66b9415b0b42eac7` |
| `s9-a2-sandbox-REPORT.md` | — | 27985 | 15:58:29 | `061c2417dcd20edd` |
| `r27c-lock-gates.txt` | — | 3407 | 15:36:00 | — |
| `r27e-approval-combos.txt` | — | 7406 | 15:40:27 | — |
| `r27f-s9-sandbox-lead.txt` | — | 5132 | 15:57:55 | — |

## 二、Q1 · 阶段 2 应记「未验收 / 暂扣」

**「已验收」不可用。** 我独立复测：`pytest v2/tests -q` = **443 passed / exit 0**；`tools/loc.py` 6 项 OK / exit 0；`tools/lock.py` = **8 个 MISMATCH / exit 1**；`scan()` = 7 组 / 23 文件；DECISION-A/B/C 全部 `status=pending`、`approvers=[]`。测试全绿与行数通过码都不构成阶段完成证据。

四类逐项（report L330–L333 / plan §1）：

- **通过**：32 形态表的「32 行位模式 + 合法性列逐字一致」、位权复现、8/32 元验收；SC1–SC10（带映射）；删除检验（7 原文 + 1 推导，口径已披露）；快照恢复续跑；重放字节一致；定时序列确定；M1–M11 编译期消除；闸门/开关同步可视化（14/14 绿卡、pageerror=0）；14/14 产物带 generator 头；T2-8 的「字节一致」。
- **未通过**：S9 背压；`counters["out"]` 无条件自增（账目差额 4）+ 4 处注释 + 1 处配置注释声称 S9 完成；引擎零改动（`engine/timer.py` 4 行，DECISION-B pending）；6 统一体字面（`tick_source`/`factor_calc` 不存在）；U15；元统一体 diff=0 全局口径；「6 统一体全部由元统一体生成」按字面不可满足（`pipeline.py` **L53 硬编码 f-string**，`v2/meta/*.py` 里 `write_text`/`artifact_source`/`generated.txt` 命中 **0** 次，`_generated()` 键集 `['flat','id','version']` vs `artifact_source()` 需要的 `['children','definition','source']`）。
- **未验证**：T2-8 的「手写」二字。
- **待人类决策**：见第十节。

## 三、Q2 · 六项改正：均已在正文落实且为真，但新文本出现 7 处新缺陷

六项改正我逐条核对落地位置与语义，**内容均为真**（DECISION-A 三条路、`spec.md` L276 否定句与阶段 0 归属、`27e47a`=v1.4 / `549a15` L208 才是「流实现负责；引擎只传信号」且 `8121c1` L208 命中 0、U15 章节误引就地补出、§1 第 5 行逐文件计数、L148 新增 `next_batch()`/`pending_block`/`self.trace`/cwd 四条风险）。但新文本**新增**了以下不实或数字错误：

1. **report L44 为假**：称「`rerun-pytest-forms-pinned.txt` 中 `fullspace_form_or_bit` 表达式选中集合含 `test_three_representations_agree`，且 `forms-selection.txt` 证实 B 表达式亦选中」。事实：pinned 文件**只有计数、无选中清单**；`forms-selection.txt` 明写 `test_three_representations_agree: in A=False in B=True`。该句与同文 L40 自相矛盾。
2. **report L196 数字错**：写「全量 `v2/tests -q -k form` = 133 passed, 307 deselected」，133+307=440≠443；实测 **133/310**。同目录 `rerun-pytest-forms-headed.txt` 记的是 expr1 `-k form or bit` = 136/307、expr2 `388/55`。
3. **plan L5 过期**：仍写「AUDIT-REPORT.md（307 行…）」，实际 341 行。
4. **plan L151 时序不实**：写「均先于本版最终文本（本文件最后写入 14:54+）」，该文件 mtime 为 16:02:25。
5. **plan §9 标题时间过期**：L161「15:12–15:31」，其下正文引用 15:36 / 15:39 / 15:40 证据。
6. **plan L280 少算**：称 `check_decision_covers` 对 C 的 **3 个真实路径**报「未声明有效目标哈希」；我实测 **6 条问题**（5 条「未声明有效目标哈希」+ 1 条 `tests/test_gate_switch_viz.py: 内容哈希与审批单不符（批准后又被改动）`）。根因：该文件**不在 `scan()`** 内（只有 `tests/stub.py`）→ `hash_of()` 返回 `None` → 被误归类为「批准后又被改动」。
7. **「四道」与证据文件「三道」打架**：plan L259/L301 写四道，`r27c-lock-gates.txt` 自身结论写「实际有**三道**独立闸，不是一道」。

**未发现**把「未验证」写成「通过」、或把「部分成立」静默改成「成立」；report L53 保留「生成链路归属待裁决」，这点是诚实的。

## 四、Q3 · 第 8 项、三态描述、「锁转绿」不可达

- **第 8 项成立**，已独立复现：`disk_hash()` 只从 `scan()`（7 组 23 文件）取哈希，七组外文件恒 `None` → 命中 L300「已被批准过的文件不在磁盘上（被删除）」，即便哈希完全匹配。最小复现对照组：`changed_files=['v2/core/protocol.py']` → exit 0；换 `cli.py` → exit 1。
- **三态描述不完整**。`exit 1`（不一致）/`exit 2`（一致但有待审批）/`exit 0`（绿）**只在设了 `V2_BASELINE_LOCK` 且 diff 已清时**才三态可达；真实仓库当前状态，`check_lock_delta` 缺基线即 fail-closed → 唯一可达是 `exit 1`。report L337 现在提到了这道闸（称「第三道闸」），但未把它作为独立编号闸列入门禁清单，也未与 plan 的「四道」对齐编号。
- **「审批 → 重封锁 → 锁转绿」当前不可达：成立**，且我新增一条更硬的理由。

**新增决定性发现（lead 全文 0 次提及）**：`seal --decision` **只接受一张审批单**（`lock.py` `main` L439–445、`seal(decision_id: str | None)`、无 `decision_ids`）；`verify_staged.py` 侧 `V2_SEAL_APPROVAL` 同样只接受一个值（L166）。我把锁指向 tmp 副本、内存内把 A/B/C 全部置为 approved 后实跑：

```
seal --decision DECISION-B  → 拒绝上锁：审批单未授权以下文件: meta/assemble.py, seal/formation.py
seal --decision DECISION-C  → 拒绝上锁：审批单未授权以下文件: engine/timer.py, terminal/server.py
seal --decision DECISION-A  → 拒绝上锁：审批单未授权以下文件: （8 个文件全列）
真实锁字节被改动 = False | size = 2318 | mtime = 2026-12-13 15:05:32
```

8 个 MISMATCH 被 **B 覆盖 6、C 覆盖 6、A 覆盖 0**，两边各缺 2 个互补文件（B 缺 `meta/assemble.py`、`seal/formation.py`；C 缺 `engine/timer.py`、`terminal/server.py`）。**结论：即使人类补齐审批人并批准 B/C，也无法用一张单完成重封锁** —— 必须合并/扩写 `changed_files`、或改 `seal` 支持多单、或另立单。plan 与 report 对此**一字未记**（全库 grep `未授权以下文件` / `seal --decision` / `一张单` = 0 命中；plan 里唯一的「单张」是另一个意思）。

## 五、Q4 · S9 三问：全部成立

- **「技术缺口、非补证」成立**：`v2/tests` 内「S9」0 命中、强命中 0、弱命中 0（20 个 `test_*.py`、336 个 `def test_*`；「背压」5 次、`backpressure` 25 次/4 文件）。判定依据是代码事实与 `379502.txt` L138/L139/L141–142/L144–145、L39 的直接矛盾，以及 `27e47a` L625 / `549a15` L208「流实现负责；引擎只传信号」。
- **`counters["out"]` 无条件自增成立**：block 路径仍 +1，`sent+pending+dropped` 与 `pushed` 差额 4。
- **4 处注释声称 S9 完成仍成立**：`operators.py:675/692/859` + `delay_feedback/body.yaml:35`；`self.trace` 0 个读者。

## 六、Q5 · 32 形态表：不能记「通过」，应下调

「带头重跑 133 passed + 两用例单跑通过」**不足以**支撑「32 形态表与 v21.0 逐字一致 = 通过」，三条硬理由：

1. **`-k form` 漏掉的恰是核心用例**。我实测选中集合：`-k form` 选中 `form_table_has_32_rows`、`exactly_two_illegal_forms`、`every_legal_form_roundtrips`、`illegal_forms_are_f16_and_f00`、`legal_form_passes_formation`、`illegal_form_is_rejected`（共 133）；`-k bit` 只选中 2 条（`bit_weights_reproduce_all_32_documented_rows`、`original_wrong_bit_order_would_fail`）。**未被 `-k form` 选中的**：`test_bit_weights_reproduce_all_32_documented_rows`、`test_original_wrong_bit_order_would_fail`、`test_documented_single_field_anchors`、`test_three_representations_agree` —— 这四条恰是「位权正确 + 有鉴别力 + 锚点 + 三种表示等价」的全部支点。
2. **report L44 的补强句为假**（Q2 第 1 条），不能当覆盖证据。
3. **形态列（名称）与文档不一致 30/32**：`fd6d81.txt` L138 `F00 … 纯惰性`、L154 `F16 … 纯状态`；实现 `FORM_NAMES` 两者均为 `无能力且无 children`；`V21_FORM_TABLE` **根本没有名称列**，`v2/tests` 中「纯惰性」「纯状态」各 0 命中（仅 `protocol.py` L73 的注释出现「纯状态」）。故「逐字一致」对名称列不成立。

我独立复现的正面事实（保留在「通过」侧但要限定语）：5 个位模式列 + 合法性列 **32/32 全对，0 差异**；旧错位序（state=1…children=16）精确复现 **8/32**，元验收成立。

**裁决**：改为「**部分通过 / 未验证**」——「32 行位模式 + 合法性列逐字一致（0 差异）+ 位权复现 + 8/32 元验收」通过；「与 v21.0 逐字一致」「三种表示等价已被 133/310 覆盖」**未验证**；名称列 F00/F16 差异记为缺陷。

## 七、Q6 · T2-8 与 ST2→阶段 2 映射

仍为 **「未验证 / 待人类决策」**。拒绝在裁决前写手写对照体是**正确的**：T2-8 字面为「手写 vs 生成比对」，补一份即与 A5/E3/P7/R2/R3 四条逐字冲突，属于以新增产物掩盖门禁不可满足。字节一致（14/14、0 CRLF、`verify_artifacts` 空、另一编码器 14/14、比对器分辨力 6/6）可记，但不得替代「手写」二字。

## 八、Q7 · lead 漏掉的项（本轮新增 5 条）

1. **单张审批单封死重封锁**（第四节）—— 最硬的一条，全库 0 提及。
2. **活画布截图上有 2 个红色异常框却被记「14/14 绿卡」**：`r27-canvas.png`（1600×950）中 `dashboard_view`（y=176/177、382/383）与 `signal_pool`（y=696/697、902/903）为 `#e74c3c` 红框，并有红字「⚠ 警告：已输出 N 条，但无订阅者: dashboard.frames」。根因链条清楚：`cli.py` L208–214 规则 3（0 订阅者）→ `meta_body.py` L132/L164 只按六项证据计绿（得 14/14）→ `canvas.py` L154–160 仍按 `severity=="错误"` 画红框。「红框」「断流」「流断开」在 plan / `r27-canvas.txt` / `r27-canvas-panels.txt` / report 中命中 **0**。我另测：`dashboard_view -> dashboard.frames` 与 `signal_pool -> pool.signals` 订阅者均为 0，其余 13 条流 ≥1。
3. **「每张卡渲染形态号」不实**：`canvas.py` 只有 L71 的闸门浮层渲染形态号；`canvas.py` / `terminal.js` 中 `form_number`/`form_label`/`form_name` 命中 **0**。plan L219 的卡片字段清单需删「形态号」。
4. **`check_decision_covers(C)` 实为 6 条问题**（plan L280 记 3）。
5. **`artifacts/factor_ma20.jsonl` 在 §9.5 截图那一轮 15:28:35 被改写** —— 与「本轮未改任何产物」需对齐（产物可重建，非治理违规，但应记）。

## 九、对补充材料的逐条裁决

| # | lead 的说法 | 我的实测 | 裁决 |
|---|---|---|
| 1 | patch 44610 B / 15:53:58 / `66b9415b…`，`git apply --check -p1` exit 0 | 完全一致；866 行；无 `a/a/` 双前缀 | **成立** |
| 2 | 4 文件、`bus.py (+158)`、`engine.py` 27 行改、`spawn.py` 3 行改、新测试 518 行 13 用例 | `+149/−9`（增删合计 158）、`+24/−3`（27）、`+2/−1`（3）、新增 518 行、13 个 `def test_`、0 个 `parametrize` | **成立**（「+158」是增删合计，净增 140，措辞宜改） |
| 3 | 恒等式改 pending 后成立 | 自跑 block cap=4 推 10：`sent 4 + pending 4 + dropped 2 = 10 = pushed` ✓ | **成立** |
| 4 | `pending_block` 有界 | 同场景 `pending=4`、`overflow=2`，不越 `capacity` | **成立** |
| 5 | `restore_state` 恢复 `subscriptions`，快照链 `$bus` | 未独立复验（依赖 `r27f`） | **未独立复验** |
| 6 | `L825` 断言按预期转红 | 沙箱内新测试 13 passed；`Bus.subscribe` 签名已含背压参数 → 该断言必破 | **成立** |
| 7 | `L864` 亦破（第二处钉住测试） | 独立复现：block cap=4 推 10 → `dropped=2`（非 0）、`overflow=2`、`pending=4` | **成立，且是 lead 自发现的真实缺陷** |
| 8 | 引擎 332→428（+96；bus 87→173、engine 109→119） | 沙箱 `loc.py` engine **428**；逐文件 173 / 119 / 97 | **成立** |
| 9 | 沙箱全量 `5 failed, 451 passed in 303.02s` | 读了该运行日志（`%TEMP%\s9-lead-full2.txt`，15:57:29）：4 条为无 `.git`/`.gitattributes` 的治理测试 + 1 条预期转红；**未重跑 303 秒套件** | **数字自洽，未独立复跑** |
| 10 | 18 流 / 28 订阅条目全带 backpressure 且 28/28 与流契约一致 / `pendingCapacity` 0/18 | 全部复现；容量 4096×8、256×3、2048×2、1024×2、8192/64/16 各 1；背压 block 15 / drop 3 | **成立** |
| 11 | 8 步×4 轮真实 `spawn()`：0/18 曾触及背压、`dropped=0`、最大 `sent=45`（dashboard.frames 容量 256） | 未独立复验（需重跑 lead 的 spawn 探针） | **未独立复验；与容量事实 45 < 256 自洽，且不影响 S9 判定** |

## 十、待人类决策（plan §1 九项 + 本轮新增三项）

既有九项：DECISION-A/B/C 审批（各需 ≥2 名非作者人类）；S9 修复方向（改实现或改文档口径）；ST2→阶段 2 映射；T2-8 是否必需；U15 授权；暂扣交付物处置；`lock.py` 七组外缺陷处置（修工具 / 裁单子 / 长期停 `exit 2`）；`V2_BASELINE_LOCK` 基线供给；S9 A2 的「有界 vs 不丢件」取舍（A-1…A-5）。

**本轮新增三项**：

1. **`seal` 是否支持多审批单**（或合并 B/C 的 `changed_files`）—— 不解决则「重封锁」在流程上不存在可行路径。
2. **C 的 `changed_files` 中 2 条描述串**（`'v2/config/bodies/*/body.yaml (14 份，各增 modules 块)'`、`'v2/tests/test_stage2_delay_feedback.py (meta_keys 增 modules)'`）如何处置 —— 当前必被判「已删除」，使 C 永红 6 条。
3. **画布红框与「14/14 绿卡」的语义统一** —— 以六项证据计绿（现状）还是「含异常即非绿」，或将「无订阅者」降级为告警而非错误。

## 十一、临时探针披露

均在 `v2/evidence/audit/tmp/`。本轮新增：`tmp_r28d_seal_sim.py`（内存内批准模拟，写 tmp 副本 `_tmp_seal_sim_lock.json`；**真实锁字节未变**：2318 B / 2026-12-13 15:05:32）、`tmp_r28e_selected.py`、`tmp_r28f_patchstats.py`、`tmp_r28g_bpconfig.py`。此前各轮：`tmp_r26o`–`tmp_r26v`、`tmp_r27a`、`tmp_r27c`–`tmp_r27z`、`tmp_r28a_forms.py`、`tmp_r28b_legal.py`、`tmp_r28c_kform.py`，以及 `tmp_r26p_baseline.json`（锁文件副本）与 `tmp/crop_*.png` 9 张裁图。**未修改任何实现、配置、锁文件或审批 JSON**；未创建任何审批记录文件；占位审批人名仅存在于内存，不构成审批记录。

## 十二、结论

1. **阶段 2：未验收 / 暂扣**（维持 VERDICT-18 §三 / 20 / 21）。
2. **阶段 1 前置锁：红**（8 MISMATCH，exit 1）。
3. **S9：未通过（技术缺口）**，状态标签记「已定未通过（技术缺口）」。
4. **32 形态表：由「通过」下调为「部分通过 / 未验证」**（名称列 30/32、`-k form` 未覆盖位权与等价用例、L44 补强句不实）。
5. **「锁转绿」不可达，理由由 4 条增至 5 条**：8 MISMATCH、七组外/描述串、`V2_BASELINE_LOCK` fail-closed、pending 必须为空，**以及单张审批单无法覆盖 8 个跨 B/C 的 MISMATCH**。
6. lead 六项改正均落地且为真；但 report L44、report L196、plan L5/L151/§9 时间、plan L280、plan「四道」与 `r27c`「三道」需按上文逐条更正。
7. lead 补充材料（A2 沙箱 7 条）**无一条被推翻**，其中 5 条我独立复现，2 条（快照链、0/18 触及背压）标注未独立复验。

---

以上文本目前**只存在于这条消息里**——运行时拒绝一切对 `F:` 的文件操作，`v2/evidence/audit/` 下没有新增任何文件。要让它成为可引用的审核记录，请把线程切回能读该仓库的会话（或把仓库纳入工作区根），然后告诉我，我按原文落盘并补做被中断的三项读数：`lock.py` L289–323 的判定顺序、`s9-a2-sandbox-REPORT.md` 的行数、逐流容量名表。

---

> **转交后附记（lead，18:1x）**：VERDICT-22 已按审核方原文落盘于此。审核方被中断的三项读数，lead 已代测（见 `v2/evidence/stage2/audit-20261216/r29-verdict22-facts.txt`）：`lock.py` L289–323 判定顺序、`s9-a2-sandbox-REPORT.md` = 523 行 / 27985 B、逐流容量名表。lead 另独立复验审核方新增发现之前两项（单张审批单：`seal(decision_id: str | None)` 与 `main` L439–445 只解一个 `--decision`；画布红框：`dashboard.frames` 与 `pool.signals` 订阅者 0）。lead 对 7 处缺陷与 5 项漏项全部认账，更正见 `AUDIT-REPORT.md` 与 `STAGE2-BLOCKERS-RELEASE-PLAN.md` 的 r29 更正节。
