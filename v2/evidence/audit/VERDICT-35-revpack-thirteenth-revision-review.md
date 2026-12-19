# VERDICT-35 · revpack 十三轮复核（行号映射不实之再勘误 + raw/37→raw/38 取代登记）

- 审阅人：reviewer（固定独立审核员）
- 审阅时刻：2026-12-17 19:05（+08:00）
- 对象：`v2/evidence/revpack-20261216/` 十三轮实质变更（lead 报送：承认十二轮「行号勘误」映射为**不实**并更正为按 §10.5 门/节名称引用；四单第 4 行依据改写；PACK §10.4 新增第 19 条、第 17/18 条改写保留更正记录；REVSION §15 加更正、§16 新增；HTML 同步；新编号重跑 `raw/37` 后因时间窗措辞再改重跑为 `raw/38`，`raw/37` 如实登记作废）
- 审核依据：包内文件原文逐字读取 + 我自跑只读快照 / p11 / 全仓 mtime 扫描 / git 复核 / 对照 `.github/workflows/v2-seal.yml`、`v2/tools/archive.py`、`v2/tools/lock.py`、`VERDICT-10`、`VERDICT-34` 原文；不采信任何陈述
- lead 所问：①复核十三轮修订（含 T4 现状陈述是否如实引用、行号实测、四项低度/引述是否关闭）；②是否仍有残留不实或引述残留；③出 VERDICT-35

## 一、对象快照（我实测，2026-12-17 18:56–19:05）

| 文件（`v2/evidence/revpack-20261216/` 下） | 字节 | 行 | sha256 | mtime |
|---|---|---|---|---|
| `REVIEW-MATERIAL-PACK.md` | 90334 | 546 | `c7f3de6ce7ad32b98309ccef37f4d4d1f071fae538c92e9b93508f034d21580f` | 18:55:08 |
| `AUDIT-PAGE.html` | 59476 | 351 | `8242b241d85ae7596b6bd9d46078ca6a4011a7eea7a941b852e1a6967b7f9c41` | 18:55:05 |
| `REVSION-24.md` | 52951 | 245 | `c8332c46e14c571c41f225b6f2bca2cc65ee9fd040bd607b6c74df85931527b4` | 18:56:55 |
| `raw/38-auditpage-render.txt`（终版） | 2059 | 39 | `e7d52a3018ce6f51318b9bfd03650b4ebca97573da334a16f7316c073427c811` | 18:55:28（start 18:55:17 / end 18:55:28 / exit 0） |
| `raw/37-auditpage-render.txt`（作废） | 2059 | 39 | `f5d3e9133799b098fd3bbaaf6a58894539ef6c58f640724c6a1519d5b1b72bcb` | 18:53:54（start 18:53:16 / end 18:53:54 / exit 0） |
| `raw/36-auditpage-render.txt`（十二轮，未动） | 2059 | 39 | `cfe2b0e5…` | 18:27:33 |
| `shots/audit-page.png` | 2179339 | — | `b96b317b3fc393530d8b8f37345fac0cbde47b24c4fadb7ab17481cb369fa316` | 18:55:24 |
| `proposals/T1-seal-multi-decision.md` | 2523 | 30 | `b7a0b279a48e2f58cbf3af86a868857658d932c59a39242dad87886292dea235` | 18:48:31 |
| `proposals/T2-r13-r17-out-of-scan.md` | 2451 | 31 | `20aa04b92fae98a7ae17fc551018d4b36d871e8c0555df5d8d0e6ddd5a10906c` | 18:48:31 |
| `proposals/T3-rejected-pending-handling.md` | 2226 | 30 | `343bc69e5c141e8a2a70dbe88e4b3136ed423954871626a72cee02dde8bdefa6` | 18:48:31 |
| `proposals/T4-baseline-lock-enforcement.md` | 3929 | 39 | `0170ff936d9751d0b345ddc03f8680f057270329b4c939a5788d11acd90fc350` | 18:48:31 |

所有 lead 报送数值/哈希/mtime 与我实测**全部一致**（REVSION 以 corrected 值 `c8332c46`、18:56:55 为准）。

- **全仓扫描（17:04:41 之后，非 .git）**：VERDICT-34（我，17:04:41）+ 四件提案（18:48:31）+ HTML（18:55:05）+ PACK（18:55:08）+ shots（18:55:24）+ raw/38（18:55:28）+ raw/37（18:53:54）+ raw/36（18:27:33，十二轮遗存未动）+ REVSION（18:56:55）。**未改锁/审批/decisions/解锁/工具/冻结/引擎任何工作区文件**（mtm sweep 无此类文件）。
- 未变复核：HEAD `84d8786d6f71187d2a5e7789d5ea62717f2774e0`（reflog HEAD@{0}）；`git status --short -- v2/tools/lock.py v2/locks/seal.lock.json v2/tools/archive.py .github/workflows/v2-seal.yml` = 空（干净）；PENDING-APPROVALS.json 仍 MM；decisions 仍 A/B/C + U15 md；`v2/tools/lock.py` mtime 12-13 18:08:31。
- 我自跑 `probes/p11_html_check.py`（只读）：59476 B / `8242b241…` / table-tag-open 13 / tabel-tag-open 0 / DOCTYPE 1 / utf-8 1。
- raw/38 对 raw/37：仅 3 行不同（start / end / `BODY LEN 26426` vs 26194），其余 36 行全同（12 文本键 True / TABLE 13 / H2 13 / pageerror 0 随 diff 推断一致）。
- **git 松动对象说明**：18:32 有 22 个 `.git/objects` 松动 blob/tree（实现/配置/流契约内容，非锁/审批/证据文件），`.git/index` mtime 12-15 16:57 未动，无新 commit。属 git 内化正常运行痕迹；这些对象不可达（fsck dangling），**不构成对 sealed 状态的任何写入**；本轮 18:48–18:56 工作区与这些对象均无关联。作为观察登记，不属不实。

## 二、逐项核对

| 项 | 我读到的原文位置与内容 | 判定 |
|---|---|---|
| 十二轮「行号映射不实」之承认 | PACK §10.4 第 19 条（L474）：「reviewer 逐行实测十二轮版 PACK 指出…所称 G2/G3/H3 行号实际落在表分隔/表头/其他行；L293 是 GATE-STATUS L323 条（非 lock.py 缺陷）；仅 L185=治理工具缺陷为真。lead 复验确认 reviewer 对，十二轮「实测确认」为不实（我侧新引入，实质不实）」；REVSION §15（L216 起）+ §16 新增；HTML L343 li 同述 | **如实、准确** |
| 四单第 4 行依据改按 §10.5 门/节引用 | T1 L4「按 §10.5 结论 §(1)/§(2)…、H1」；T2 L4「PACK §10.5 G2 门」；T3 L4「G5 门…、H1(c)」；T4 L4「§10.5 G3 门」；均无 PACK 绝对行号 | **已落实；命名与主题一一对应**（G2=out-of-scan↔T2、G3=外部基线↔T4、G5=pending↔T3） |
| T4 现状陈述（确认单）如实引用 | T4 L3 状态「草案·确认单（无行为变化）…未实现任何新代码（现行实现已在案，见 §1）」；L10 CI 侧 `.github/workflows/v2-seal.yml`（92 行）L58–83：PR base sha / push before / 空基线 / `::error::` exit 1（L80）/ L83 写 `$GITHUB_ENV`；L11 本地 `archive.py` `local_baseline_env()` L27–33；L12 文档 lock.py docstring L330–338；L13 VERDICT-10 §1.2/§1.5/§2/§3 闭合 R21 | **全部属实**（逐行实测：workflow L58=步骤名、L80=`::error::…fail-closed`、L81=exit 1、L83=写 GITHUB_ENV ✓；archive L27=函数名、L27–33 ✓；lock docstring L330–338 ✓） |
| T4 §2/§3/§4/§6 确认单语义 | L17 请求人类确认/签批现行方式、无代码行为变化、不预设改法；L21 批准后无行为变化；L27「确认 ≠ 新实现」；L34–39 现状清单式验收 | **成立**；与 VERDICT-34 §三1 要求（更正 T4 前提后再登记、确认单无新实）一致 |
| T1 §6「六件」勘误 | T1 §6「重封后 8 个 MISMATCH 文件实测哈希与盘面一致」 | **已改正**（round-13 盘面读 T1 §6 ✓） |
| T2 §6 after 哈希范围勘误 | T2 §6「14 份 body.yaml 的 12 位前缀已在案（raw/13 L60–73），64 位全值待逐份登记与核验」 | **已改正且与 §4 自洽**（raw/13 L60–73 实测 12 位前缀；DECISION-C 无 body.yaml after 声明，无全值） |
| raw/37 作废登记 | PACK L280 表行「raw/37…**同轮稍后被 raw/38 取代**…已作废，读数以 raw/38 为准（见 §10.4 第 19 条）」；HTML L188 行 + L343 li 「raw/37 同轮被取代，如实登记」；REVSION L242「raw/37 与当前 HTML 不再对应」 | **如实登记，无残留把 raw/37 当终版** |
| 同步位置 | PACK L5 尾部 / L474 第 19 条；HTML L41 副标题（十八轮 18:45–19:00、raw/38）、L343 li、footer L347「raw/01–38」；REVSION L4 尾（十三轮 18:45–19:00 实落 18:47–18:56、raw/38、raw/37 同轮被取代）、§15/§16 | **全部在** |
| 十三轮实落窗 | 实落 mtime 18:48:31–18:56:55，与 lead 记录「18:47–18:56」一致 | **属实** |
| 边界陈述 | 未改锁/审批/decisions/工具/冻结/引擎；未重封/提交；LOCK 干净；PENDING 维持；HEAD 未变 | **与盘面一致** |

## 三、新发现（逐条，护栏 ②）

1. **【引述残留 · 低度】四件提案第 4 行的时间窗未同步**：四单 L4 均仍写「十三轮再勘误（**19:00–19:30**）」，而 PACK L474 / REVSION L4+§16 / HTML L41+L343 均已按 corrected 值写「**18:45–19:00（实落 18:47–18:56）**」。且四单**自身 mtime 18:48:31**（落在 18:47–18:56、早于 19:00），与其 L4 自称「19:00–19:30」自相矛盾。该「19:00–19:30」正是 web 上 lead 明确说「经过实测后改掉的原计划窗」（“已改为实落窗 18:45–19:00”），但**此改动只落到 PACK/REVSION/HTML，未落到四单第 4 行**（四单纯初始计划窗，加之 PACK/REVSION/HTML 对城乡与 proposial 的措辞一致性已关，仅四单残留）。属四单草案头部元数据引述残留，不影响锁/审批状态，非实质不实。**建议下一轮把四单 L4 的「（19:00–19:30）」同步为「（18:45–19:00 实落 18:47–18:56）」**。不阻断本轮。
2. **【观察级】十二轮窗 17:08–18:30 被越过的一处轻残留**：四单 L4 对十二轮写「(17:08–18:30)」（实测十二轮实际至 18:31:07 = REVSION 末笔，略过上限 1 分钟）。PACK/REVSION 对十二轮均标「17:08–18:30 实落，以各件 mtime 为准」，符合九/十轮约定；四单为裸窗口未标实落，属同上一处的措辞统一性小疵，并入上条一并修。
3. **【无新不实确认】**：本轮未引入任何新不实；十二轮「行号映射不实」已被如实承认并逐处修正（§10.4 第 18 条已自注「映射不实」、第 19 条专记、REVSION §15/§16、HTML L343）。四单 PACK 行号已全部移除、无残留 Lx（除 T4 对 workflow/archive/lock docstring 的**目标文件绝对行号**——这些是稳定文件行号，不随 PACK 漂移，且逐行实测属实）。raw/37→raw/38 取代已如实登记、无残留当终版。

## 四、对 lead 所问的作答

- **问 ①「复核十三轮修订」**：**通过（带低度记录）**。尺寸/哈希/行数/退出码/读数/mtime 与 lead 报送（含 REVSION corrected 值）全部一致；十二轮「行号映射不实」被如实承认、逐处修正；四单改为按 §10.5 门/节引用且命名与主题一一对应；T4 确认单现状陈述 + workflow/archive/lock docstring 绝对行号**全部逐行实测属实**；T1「8 个 MISMATCH 文件」、T2「12 位前缀/64 位全值待登记」勘误已落；raw/37 作废登记完整；同步位置（PACK/HTML/REVSION/footer raw/01–38）一致。
- **问 ②「是否仍有残留不实或引述残留」**：**无残留不实**。残留 1 项引述残留 = 四单第 4 行时间窗仍写「19:00–19:30」（未能同步到 corrected 的 18:45–19:00 实落 18:47–18:56，且与其自身 mtime 18:48:31 矛盾）；另有 1 项观察级 = 四单对十二轮裸窗口「17:08–18:30」未标实落且实际至 18:31:07。均不阻断、不构成不实。
- **问 ③**：本件即 VERDICT-35。**结论：十三轮通过（带低度记录），无新不实；四单引述残留 1 项（时间窗）+ 观察级 1 项（十二轮窗措辞），建议并入下一轮统一修（四单 L4 窗同步 + 十二轮裸窗标实落），可与后续业务修订同批。**

## 五、维持判定（逐条，均未变）

- 阶段 2：**未验收 / 暂扣**
- 阶段 1 前置锁：**红**（15 MATCH / 8 MISMATCH；`lock.py status` 我复核仍 exit 1 / 8 条）
- S9：**已定、未通过**（技术缺口）
- 32 形态表：**部分通过 / 未验证**
- 人类审批材料：**尚未具备 / 暂不审签**；**未达到「可提交人类决策的材料完备」**（§10.1 八项未关闭；第 4 项「治理工具缺陷另单」四单草案已备、十一→十三轮勘误完成，实现与登记仍待人类裁定；T4 为确认单仍需人类签批）
- 既有 VERDICT-20…34 结论不因本轮改变；本轮不签任何 DECISION。十一轮起四单**仍均未登记**（`locks/decisions/` 与 `PENDING-APPROVALS.json` 无 T*），验证与 lead 披露一致。

## 六、审核员披露

- 本轮只读：inline python 只读快照 / 逐行 diff / 全仓 mtime 扫描 / git status+reflog+fsck / 四单全文 / PACK §10.4 第 17–19 条 + §10.5 全节 / REVSION L4+§14/15/16 / HTML 副标题+li+footer / workflow L58–83 / archive L27–33 / lock docstring L330–338 / raw/36/37/38 / VERDICT-10/34 对照；另自跑包内 `probes/p11_html_check.py`（只读）一次。**未新建 tmp 探针**（`v2/evidence/audit/tmp/` 仍 88 项，本轮未增删）；未改任何实现代码、配置、锁、审批单、证据包文件。
- 本轮唯一新增文件是本 VERDICT-35。
