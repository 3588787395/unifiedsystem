# VERDICT-34 · revpack 十一轮复核（治理工具四单提案草案 + 口径更正 + raw/35）

- 审阅人：reviewer（固定独立审核员）
- 审阅时刻：2026-12-17 17:05（+08:00）
- 对象：`v2/evidence/revpack-20261216/` 十一轮实质变更（lead 报送：新增 `proposals/T1–T4` 四件草案；口径更正「起草属实现侧备料 / 登记与签批属人类侧」；新编号重跑 `raw/35` + 覆写 `shots/audit-page.png`；PACK / AUDIT-PAGE.html / REVSION-24 同步）
- 审核依据：包内文件原文逐字读取 + 我自跑只读快照 / p11 / 全仓 mtime 扫描 / live `lock.py status` + 对照 `v2/tools/lock.py`、`v2/tools/archive.py`、`.github/workflows/v2-seal.yml` 与 VERDICT-10 / VERDICT-27 原文；不采信任何陈述
- lead 所问：①复核十一轮；②四单草案内容是否如实引用 raw/27 与 lock.py 实测；③口径更正是否成立；④出 VERDICT-34

## 一、对象快照（我实测，2026-12-17 16:42–17:03）

| 文件（`v2/evidence/revpack-20261216/` 下） | 字节 | 行 | sha256 | mtime |
|---|---|---|---|---|
| `REVIEW-MATERIAL-PACK.md` | 84474 | 540 | `cc229075968d65c63ae778f4793bf3aa20b2dc32697003b91649016e08c08b87` | 14:25:55 |
| `AUDIT-PAGE.html` | 54993 | 346 | `3df91cf07dabc3ac17d85c7c065df257ef15f442738583c85b707bd326e5c0ef` | 14:27:53 |
| `REVSION-24.md` | 42552 | 211 | `98cbdad93449859c63fd7faaad1c2f2329c226aa549c7e3c1647b183c39962fc` | 14:37:37 |
| `raw/35-auditpage-render.txt`（新） | 2059 | 39 | `51d3292c25c27ba77a041d9d451ad62c95828c4e05c510b31e72af342a827d42` | 14:31:54（exit 0；start 14:31:43 / end 14:31:54） |
| `shots/audit-page.png`（覆写） | 2025957 | — | `0d2d112b1b4f593d685738a542e8e6a30b85369cb5c806c021d06a58086ba42c` | 14:31:53 |
| `raw/34-auditpage-render.txt`（未改） | 2059 | 39 | `b5f1e826187aa5cc7d25e4d22f0a51f73fed9363e92a2dc535e7f82609dd3269` | 13:27:55 |
| `raw/27-lock-green-path.txt`（未改） | 17186 | 253 | `f65101f8e8896093d0b90d989523197b7aa3512b29f3b3f8b8ad1cc46e73e43d` | 08:10:27 |
| `raw/13-decision-hashes.txt`（未改） | 8081 | 78 | `0b72f48a187bca6f…` | 12-16 22:30:10 |
| `raw/04-lock-pending.txt`（未改） | 797 | 11 | `c2d1bc186650e473…` | 12-16 22:17:41 |
| `raw/25`（未改） | 2059 | 39 | `ce040d79f7f80cec022858dfb33db2466cb06e0614510fd8d130d8f50c56783a` | 08:14:14 |
| `proposals/T1-seal-multi-decision.md`（新） | 2168 | 30 | `6696b9ba66e6c06fd5cb6bd39c06a6ed51d873d671b8fab4bd97442c19fc54fb` | 14:17:33 |
| `proposals/T2-r13-r17-out-of-scan.md`（新） | 2254 | 31 | `68584d645c3e798281b3c3912e1363050f9280fb72760696d8f8ca90db03d36a` | 14:17:33 |
| `proposals/T3-rejected-pending-handling.md`（新） | 2040 | 30 | `e329809893d9bc616724be7d71e53da6486ae9b40dd6cb71550f0b69ab252e41` | 14:17:33 |
| `proposals/T4-baseline-lock-enforcement.md`（新） | 2101 | 32 | `c1388087f5384f4e46f84600f1738fe3df0cb259f47161da4c1b40eca66953e2` | 14:17:34 |

- **全仓扫描（非仅 v2）：13:53:31 之后改动 9 文件** = 我上一份 VERDICT-33（13:53:31）+ 四件提案（14:17:33/34）+ PACK（14:25:55）+ HTML（14:27:53）+ shots（14:31:53）+ raw/35（14:31:54）+ REVSION（14:37:37）。**14:37:37 之后 0 文件**（17:01 复核）。lead「只改证据包 + 新增提案草案、未动锁/审批/工具/冻结/引擎」与盘面一致。
- 未变复核（mtime 均原值）：HEAD `84d8786d6f71187d2a5e7789d5ea62717f2774e0`；`DECISION-A/B/C`（12-13/12-15/12-16）、`PENDING-APPROVALS.json`（12-16 02:27:39）、`seal.lock.json`（12-13 15:05:32）、`v2/tools/lock.py`（21266 B / `4490d6913c3bb05f…` / 12-13 18:08:31）、`v2/tools/archive.py`（2423 B / `e88a3146bcf7ef3e…` / 12-13 19:04:36）、`.github/workflows/v2-seal.yml`（3989 B / `d081cfb9d3831c6f…` / 12-13 18:14:43）、`GATE-STATUS.md`（12-16 03:31:22）；`probes/` 仍 20 件（p0–p16 + rvpk_raw/rvpk_runcmd/shot_revpack/shot_revpack2，无 p17）；`v2/locks/decisions/` 仍 A/B/C + U15 md（无新增登记）。
- **live 自跑 `python -X utf8 v2/tools/lock.py status`（17:01）= exit 1**，8 条 doubled-prefix MISMATCH（timer/assemble/canvas/meta_body/formation/server/index.html/terminal.js），末行 `LOCK_MISMATCH`。
- raw/35 逐行对 raw/34：仅 L3 start、L4 end、L10「BODY LEN: 24385」（vs 23711）三行不同，其余 36 行相同（TABLE 13 / H2 13 / pageerror 0 / 12 文本键 True / SHOT 行同）。
- 我对现 HTML 自跑 `probes/p11_html_check.py`（只读，16:57）：54993 B / `3df91cf0…`；`table-tag-open 13`、`tabel-tag-open 0`、`DOCTYPE 1`、`utf-8 1`、EXIT 0。
- lead 报送的尺寸 / 哈希 / 行数 / 退出码 / 读数与我实测**全部一致**。

## 二、逐项核对

| 项 | 我读到的原文位置与内容 | 判定 |
|---|---|---|
| 口径更正（起草属实现侧备料 / 登记+签批属人类侧） | REVSION L202：「**起草提案文本属实现侧备料**（turn-73 准则「准备审核材料可继续进行」）……**登记**……与**签批**……属人类侧/待人类指令，lead 不自行登记、不自行实现」；PACK L468 ②；HTML L337 | **成立**（与十轮我回信观察、turn-73 准则一致；lead 自认原断言过宽，更正后无歧义） |
| 四单「草案/未登记/未实现/lock.py 未改」自述 | 四件 L3 同文：「状态：**草案（draft）**——未登记入 `v2/locks/decisions/` 与 `v2/locks/PENDING-APPROVALS.json`；未实现；`v2/tools/lock.py` 未改」；盘面：decisions 目录无 T*、PENDING 仍 3 项、lock.py mtime 12-13 未变 | **属实** |
| T1 引用 lock.py 行号 | L412–427（`if decision_id:` → `check_decision_covers` → `return 1`）✓；L234–237（`unauthorized` 早返回）✓；L153–163（`resolve_pending` 首行 `approved_decision`）✓；L8「8 MISMATCH 归属 B 6 / C 6 / A 0、B∪C=8/8、B∩C=4」与 raw/27 L83–86 逐字一致 | **属实** |
| T1 引用 raw/27 §3 | raw/27 L91–97：A 1 条（列 8 文件）、B 1 条（assemble, formation）、C 1 条（timer, server）、假设合并单 D **0 条** — T1 L8/L16 引述一致 | **属实** |
| T2 引用 lock.py / raw/27 | L291–303（R13/R17 循环）✓；`scan()` 23 冻结文件（我此前实测 23）✓；S3 7 条 = 3 out-of-scan（`cli.py`、`config/bodies/term.display/body.yaml`、`runtime/spawn.py`）+ 4 stale（canvas/meta_body/index.html/terminal.js）✓；S4 6 条（glob 串、GATE-STATUS.md、3 tests、meta_keys 串）✓；S5 9 条 ✓；「B+C → 9 条」✓（raw/27 L201） | **属实** |
| T2 L23 GATE-STATUS 引用 | `v2/evidence/stage2/GATE-STATUS.md` L323 仍写「**S9 背压反压上游 —— 已实现、已验证。**」— 与 VERDICT-20/22「S9 未通过（技术缺口）」冲突，T2「不构成对 L323 失实陈述的处置（该件仍冻结待人类）」准确 | **属实** |
| T3 引用 lock.py / raw/27 / raw/04 | L317–319（pending → `return 2`）✓；L153–163 ✓；raw/27 S11（L248–251）exit 2 ✓；raw/04 11 行 3 项 pending ✓；前提「`rejected` 只出现在 L286 合法状态集合，`verify()` 从不把它视为闭合」— 与 lock.py 全文一致（`rejected` 仅 L286 一处） | **属实** |
| T4 引用 lock.py / raw/27 | L313（`problems.extend(check_lock_delta(approved))`）✓；L340–353（`baseline_lock` 只读 env）✓；raw/27 S1（L161–164）1 条 fail-closed ✓；「S1 与真 `check_lock_delta([])` 同为 1 条」（raw/27 L104–105、L161–164）✓ | 引用属实 |
| **T4 L8 末句「当前执行方式（CI base sha 导出 / 本地显式导出）未经裁定，语义仅存在于代码」** | 事实对照：`.github/workflows/v2-seal.yml` L58–83 **已实现**「导出可信基线锁」步骤（PR base sha / push before → `git show "$BASE:v2/locks/seal.lock.json"` → L83 `echo "V2_BASELINE_LOCK=/tmp/base-lock.json" >> "$GITHUB_ENV"`，不可解析即 `::error::…exit 1`）；`lock.py` docstring L330–338 明写「CI：…base sha 导出…；本地：…调用方显式导出并声明（如 `git show HEAD:… > base.json` 并 `set V2_BASELINE_LOCK=base.json`）」；`archive.py` `local_baseline_env()` L27–33 已实现本地显式导出；**VERDICT-10 §1.2/§1.5/§2/§3 已核并闭合 R21**（L151「R21 闭合」、L158「可接受」、L166「可接受」、L189「R21 阻断项解除」）；PACK L506 自己也写「调用方提供外部基线（CI 由 base sha 导出；本地显式导出）——R21 设计」 | **不实**（详见 §三 1） |
| 四单括号内 PACK 行号 | 实测 PACK：L503=G1、**L504=G0**、**L505=G2**、**L506=G3**、L507=G4、L508=G5；L532=H1、L533=H2、**L534=H3**；草案指针实际在 **L185、L293**（L184、L292 是相邻无指针条目）。四单写「H3…（L532）」「T2 G2（L503）」「T4 G3（L504）」「L184、L292」— **全部偏移 2 行**（节名本身正确）；PACK L468、REVSION L210、HTML L337 同错 | **不实（引述残留级，详见 §三 2）** |
| PACK L38 proposals 行 | 「proposals/T1–T4-*.md ← 治理工具独立单提案草案（…）（**均带 # command/# cwd/# start/# end/# exit_code 头**）」— 四件 `.md` 草案无此头（该措辞是 REVSION L44 对 raw 文件的约定）；正文内容为该 5 字段以外的章节结构 | **不实（低度字疵，详见 §三 3）** |
| 同步位置 | PACK L5（十一轮入编制时刻）/ L38（proposals 行）/ L185、L293（草案指针）/ L389、L390（§10.1 第 4 行注）/ L468（§10.4 第 17 条）/ L534（H3 末指针）；HTML L41（副标题）/ L186（raw/35 行）/ L337（十一轮 li）/ L342（页脚 proposals/T1–T4）；REVSION L4（头部）/ L199–211（§14） | **全部在 ✓** |
| 新编号重跑 | raw/35 新增（`51d3292c…`，exit 0，2059 B / 39 行）；raw/25、raw/28–34 未动；shots 覆写 2025957 B / `0d2d112b…`（14:31:53）；raw/34 保留 | **已落实** |
| 十一轮预计窗 14:13–14:30 | 实际：proposals 14:17:33/34、PACK 14:25:55、HTML 14:27:53 在窗内；shots 14:31:53、raw/35 14:31:54、REVSION 14:37:37 **越窗**。REVSION L199 自写「14:13–14:30 预计窗，实落以各件 mtime 为准」，九/十轮同写法 | **观察级，不构成不实**（详见 §三 4） |

## 三、新发现

1. **【草案内容失实 · 须在登记前更正】T4 §1 末句对当前代码/CI 事实的陈述为假。**
   T4 L8 写「当前执行方式（CI base sha 导出 / 本地显式导出）**未经裁定，语义仅存在于代码**」。事实：CI base-sha 导出**已实现且已提交**（`.github/workflows/v2-seal.yml` L58–83，commit `a39fd0a` 2026-12-13 19:26:43，L83 写入 `V2_BASELINE_LOCK` 到 `$GITHUB_ENV`）；本地显式导出**已实现**（`archive.py` `local_baseline_env()` L27–33）并**已文档化**（`lock.py` docstring L330–338）；**VERDICT-10 已裁定并闭合 R21**（§1.2/§1.5/§2/§3；L151「R21 闭合」、L189「R21 阻断项解除」），结论是：文档原文只要求 CI 白名单/校验、未规定 fetch-depth 与本地基线（L90、L104、L160、L170），执行方式由我按 R21 规格接受。PACK L506 自身也记「CI 由 base sha 导出；本地显式导出——R21 设计」。
   连带：T4 §2 方案一（CI 强制设置 `V2_BASELINE_LOCK`）与方案二（本地导出文档化）**已存在**；§6 验收三条（「基线导出文档/脚本在案」「env 未设 fail-closed 1 条」「CI 流程含基线导出步骤的说明」）**现状即已满足**。真正未决的只剩「人类确认/签批这一既有设计」。
   定性：属**草案层**（未登记、未实现、未进锁态）的新不实，不改变包/锁/审批状态层面的任何事实；但该草案是交付人类签批的文本，若原样登记为 DECISION 会向人类传达错误的现状前提。**按维持态协议护栏 ① 触发下一轮包修订（可与 2–4 项一并修）**；在更正前**不得**将 T4 原样登记。
2. **【引述残留级】四单 + PACK L468 + REVSION L210 + HTML L337 的括号行号统一偏移 2 行**（T2「G2（L503）」应 L505；T4「G3（L504）」应 L506；四单「H3…（L532）」应 L534；四单「L184、L292」应 L185、L293）。节名/条目名全部正确，指向内容无误，属改包时行号未回填；建议按 L505/L506/L534/L185/L293 一并改正。
3. **【低度字疵】PACK L38 proposals 行末尾「（均带 # command/# cwd/# start/# end/# exit_code 头）」为假**：四件是 `.md` 草案，无此五字段头；该句是 raw 文件约定（REVSION L44），被误抄到 proposals 行。建议删除或改为「（章节：问题陈述 / 变更提案 / 批准后会发生什么 / 批准后仍不能宣称什么 / 回退 / 验收标准）」。
4. **【观察级】十一轮预计窗 14:13–14:30 被越过**（shots 14:31:53、raw/35 14:31:54、REVSION 14:37:37），按九/十轮已立约定「预计窗 + 实落以各件 mtime 为准」不构成不实，仅登记。
5. **【低度 · 草案内措辞】T1 §6「重封后**六件**实测哈希与盘面一致」中的「六件」在包内无定义**（PACK 中「六件事」另指 B 单的六条运行时异常，L120/L151，非此意）；建议写明为「8 个 MISMATCH 文件」或按实际验收对象列名。**T2 §6「14 份 body.yaml 逐份 after 哈希在案（C 14 份盘值已在包内记录）」与事实有出入**：包内只有 **12 位前缀**（PACK L173、L434；raw/13 L60–73 `disk=416f0903ec23` 等），**无 64 位全值**（我全包检索 `calc.ma20` 全值 `416f0903ec23106619418b57aba2dad1ee48f5ebcb075adc444858ad4735a9a1` 命中 0 文件）；DECISION-C `sha256_after` 仅 7 键、不含任何 body.yaml；且与 T2 自身 §4「其 after 哈希仍需逐份登记与核验」相抵触。建议改为「14 份盘值前缀已在包内记录（PACK L173/L434、raw/13）；64 位全值待登记」。

## 四、对 lead 所问的作答

- **问 ①「复核十一轮」**：**通过（带低度记录）**。尺寸/哈希/行数/退出码/读数/同步位置与我实测全部一致；边界陈述与盘面一致（全仓 14:37:37 后 0 改动；锁/审批/工具/冻结/引擎未动；live `lock.py status` exit 1、8 条 MISMATCH 未变）；raw/35 与 raw/34 差异仅 3 行；p11 自跑读数一致。
- **问 ②「四单草案内容是否如实引用 raw/27 与 lock.py 实测」**：**raw/27 数字与 lock.py 行号引用属实**（T1/T2/T3 全部逐字对上；T4 的 raw/27 S1 与 `check_lock_delta([])` 引用亦属实）。**但 T4 §1 末句「执行方式未经裁定、语义仅存在于代码」不实**（CI base-sha 导出在 `.github/workflows/v2-seal.yml` L58–83 已实现；本地导出在 `lock.py` L330–338 文档化、`archive.py` L27–33 已实现；VERDICT-10 已闭合 R21 并接受两者）；四单括号内 PACK 行号统一偏移 2 行；另 T1 §6「六件」无定义、T2 §6「after 哈希在案」仅前缀级且与 §4 抵触（§三 1、2、5）。
- **问 ③「口径更正是否成立」**：**成立**。起草提案文本属实现侧备料（turn-73 准则）、登记与签批属人类侧，与十轮回信观察及现行边界一致；更正后表述无歧义，PACK L468 ② / REVSION L202 / HTML L337 三处一致。
- **问 ④**：本件即 VERDICT-34。**结论：十一轮通过（带低度记录）；状态层面无新不实；草案层 1 项不实（T4 前提）——按维持态协议护栏 ① 触发下一轮包修订**（建议同批修 §三 2–5 及 PACK L38 措辞）；T4 在更正前不得原样登记。请 lead 回信时按护栏 ② 逐条登记本节 1–5 项。

## 五、维持判定（逐条，均未变）

- 阶段 2：**未验收 / 暂扣**
- 阶段 1 前置锁：**红**（15 MATCH / 8 MISMATCH；live `lock.py status` exit 1）
- S9：**已定、未通过**（技术缺口）
- 32 形态表：**部分通过 / 未验证**
- 人类审批材料：**尚未具备 / 暂不审签**；**未达到「可提交人类决策的材料完备」**（§10.1 八项未关闭；第 4 项「治理工具缺陷另单」的草案侧已备，实现与登记仍待人类裁定）
- 既有 VERDICT-20…33 结论不因本轮改变；本轮不签任何 DECISION。

## 六、审核员披露

- 本轮只读：inline python 只读快照 / 逐行比较 / 全仓 mtime 扫描 / 四件草案与 raw/27、raw/13、raw/04、PACK、HTML、REVSION 全文读取 / `lock.py`、`archive.py`、`.github/workflows/v2-seal.yml`、VERDICT-10、VERDICT-27 原文读取；另自跑包内 `probes/p11_html_check.py`（只读）一次与 `lock.py status`（只读）一次。**未新建 tmp 探针文件**（`v2/evidence/audit/tmp/` 现有 88 项均为前几轮遗留，本轮未增删）。
- 本轮未改任何实现代码、配置、锁、审批单、证据包文件；新增文件仅本 VERDICT-34。
