# 修订-24：只读修订摘要（对 VERDICT-23 的修包回传）

- 编制：lead（实现方）
- 时间：2026-12-17 00:45–00:52 (+08:00)；二轮只读修订 01:23–01:35（对 VERDICT-24 §三 的更正）；第三小轮 02:10–02:16（VERDICT-25/26）；四轮只读补证 08:10（raw/27，p16，VERDICT-27）；五轮低度修订 10:00–10:15（VERDICT-27 §三 1–4，raw/28，VERDICT-28）；六轮低度修订 10:24（实落 10:23:59–10:24:28；VERDICT-28 §三 1–4，raw/29，VERDICT-29）；七轮低度修订 10:31–10:33（实落 10:31:44–10:32:55；VERDICT-29 §三 1–3，raw/31，VERDICT-30）；八轮低度修订 11:41–11:54（实落 11:41:02–11:54:06；VERDICT-30 §三 1–2，raw/32，VERDICT-31）；九轮低度修订 12:47–13:00（预计窗；VERDICT-31 §三 1，raw/33，VERDICT-32）；十轮维持态同步 13:19–13:35（预计窗；VERDICT-32 + 维持态协议，raw/34，VERDICT-33 背书）；十一轮治理工具四单提案草案 14:13–14:30（预计窗；proposals/T1–T4 未登记，raw/35）；十二轮勘误 17:08–18:30（实落；VERDICT-34 触发护栏 ①，T4 前提不实更正为确认单，raw/36）；十三轮行号再勘误 18:45–19:00（实落 18:47–18:56；按 §10.5 门/节引用，raw/38；raw/37 同轮被取代）；十四轮引述残留同步 19:00–19:20（实落以各件 mtime 为准；VERDICT-35，四单 L4 窗 + HTML 重复行，raw/44；raw/39–raw/43 同轮被依次取代）；十五轮维持态同步 20:12–20:25（预计窗；VERDICT-36，登记 + p14 重跑 raw/45（中间件）→ raw/46 终版）；十六轮阻断项实质交付 07:00–12:05（实落以各件 mtime 为准；VERDICT-38 判不通过，补六项实现方工件 raw/47–52）；十七轮送审后补正 13:25–13:55（VERDICT-39 判六项交付通过、标送审「未清洁」，补登记 operators.py 归属与 raw/54–57、并发 pytest 触碰，见 §20）
- HEAD：`84d8786d6f71187d2a5e7789d5ea62717f2774e0`（未变）
- 依据：`v2/evidence/audit/VERDICT-23-revpack-completeness.md`（23:31:14）§三 4 fixes + §五 修包要求
- 性质：只读修订。**未改** DECISION-A/B/C JSON、`PENDING-APPROVALS.json`、锁、冻结文件、引擎、body.yaml、审批状态；未提交/合并；未另派审阅。新增只写了：本文件、`REVIEW-MATERIAL-PACK.md`、`AUDIT-PAGE.html`、`raw/23`、`raw/24`、`probes/p12`、`probes/p13`；二轮另增 `raw/25`、`raw/26`、`probes/p14`、`probes/p15`、`shots/audit-page.png`（并同步改本文件、PACK、AUDIT-PAGE.html）。

## 1. 文件改动前后

| 文件 | 修改前 | 修改后 |
|---|---|---|
| `v2/evidence/revpack-20261216/REVIEW-MATERIAL-PACK.md` | 319 行 / 36943 B | **444 行 / 55925 B**，sha256 `b53b223d5f57564d34dbd231372648b35675d96c646f175b719c33913ce561b0` |
| `v2/evidence/revpack-20261216/AUDIT-PAGE.html` | 19772 B / 203 行，sha256 `312b4cfc7fbba0dfc8a7b7b2e558c3b8921835ea9582f982ef978744b355b5bf` | **35626 B / 302 行**，sha256 `81192cd68937605d666cbb1cf3b6d8b974aab96d20fbafb4ed0d4db39ff08ce7` |
| `v2/evidence/revpack-20261216/REVSION-24.md` | （不存在） | 本文件 |
| `v2/evidence/revpack-20261216/raw/23-git-stale-hash-search.txt` | （不存在） | 458 B，exit 1（失败尝试，如实保留） |
| `v2/evidence/revpack-20261216/raw/24-git-stale-hash-search.txt` | （不存在） | 1497 B，exit 0 |
| `v2/evidence/revpack-20261216/probes/p12_git_stale_hashes.py` | （不存在） | 3776 B |
| `v2/evidence/revpack-20261216/probes/p13_git_stale_hashes.py` | （不存在） | 4424 B |

## 2. 改动逐条（diff 摘要）

**A. VERDICT-23 §三 的 4 处修正**

1. PACK `§3.2` 表（旧 L149）「5 个 in/out 项与磁盘不一致（stale），3 项与磁盘一致」→「**4 项与磁盘一致**」（server、timer、cli.py、spawn.py；与同表 L151 列出的 4 个名字对齐）。
2. 交叉引用：PACK 旧 L175「见 §四」→「见 **§5（④）**」；PACK 旧 L25「本包 §七 列出的缺口」→「本包 **§8** 列出的缺口」（并在 §8 增指向 §10.1）。
3. 哈希历史主张：PACK 旧 L164「4 个 before 值在盘上/ git 中均不存在」→ 只据 raw/12 的口径写 A 的 before 不可得，且为 4 个 before 值/5 个 B stale after/timer before 前缀补上 **raw/24** 的**可达对象**检索证据（86 提交 / 4002 可达对象 / 3352 可达 blobs 逐个 sha256，全部 0 命中）。**二轮更正（VERDICT-24 §三，raw/26）**：raw/24 只枚举可达对象，该 0 命中只能读作 **NOT-IN-REACHABLE（不在可达对象）**；5 个 stale after 在 git 对象库中**仍作为不可达（dangling）blobs 存在**（5/5 命中、reachable=False、无提交引用、可 `git cat-file <oid>` 复取，sha256 与 B 声明 after 逐位一致，oid 见 §5）——原「git 全历史 / 不存在」措辞不实，撤回；timer before 前缀在全对象库 3550 blobs 中仍 0 命中（保留）。另 §3.1 A 片段的措辞同步收紧为「raw/12 只证父提交无该文件、基线/HEAD/盘已是 after；DECISION 未给 before 哈希可检索」。
4. PACK 头 L5 编制时刻「22:20–22:45」→「**22:17–22:45**（最早 raw start 22:17:39，raw/02）；只读修订 2026-12-17 00:45–00:47（raw/24）」。HTML 副标题同步。

**B. VERDICT-23 §五 的修包要求**

5. 新增 PACK **§10.1 未具备清单总表**（编号 1–8，对应 VERDICT-23 §四 1–8；列：归属（人类裁定 / 实现方补证）/ 现状证据 / 关闭条件；并含 §7「不能宣称」的对应）。
6. 新增 PACK **§7.1 待裁逐条表**：A `process_violation` 3 条（未批先写、改后自封并称“未重封”、另派 reviewer2）、B `deviations_disclosed` 5 条、C `deviations_disclosed` 5 条、S9 A-1..A-5（逐条录自 DECISION JSON 与 `s9-a2-sandbox-REPORT.md` §6 L387–412 原文）。§7 决策表「文档偏离逐条」行改为指向 §7.1。
7. 新增 PACK **§10.2 A/B/C 实测 before/after 表**（A 第 1 张、B 第 2 张 9 行、C 第 3 张 6 in-seal + 14 body.yaml + 3 测试 + GATE-STATUS.md），表首注明「**本表非 DECISION 原文；DECISION 原文数值为 stale/缺失**」。
8. 新增 PACK **§10.3 回退建议文本（供人类裁定；不改 JSON/锁）**：A/B/C 各一段建议，含「无单独提交 → git revert 不可照字执行」的共同前提与实测 before 作为建议回退目标。
9. 新增 PACK **§10.4 本包自身修正记录**；PACK §0 表下方与 §8 开头各加绝对句：「审阅 VERDICT-23 §四 的 8 项阻断缺项未全部关闭前，不得提交人类决策；本包不构成完备材料」。
10. PACK §1 目录、§6 raw 索引：`raw/01..24`、`probes/p0..p13`，并加 raw/23（exit 1，失败尝试）与 raw/24（exit 0）两行。
11. `AUDIT-PAGE.html` 同步：副标题编制时段；banner 增绝对句；§5 raw 表加 23/24 两行；决策表行扩为含 A process_violation 与 S9 A-1..A-5；原「仍不具备的审批材料」5 条列表替换为「未具备清单总表」8 行表 + 「A/B/C 实测 before/after 表」三张 + 「待裁逐条」四张表 + 「回退建议文本」+ 「本包修正记录」；footer 同步 `raw/01–24`、`probes/p0–p13`、加 VERDICT-23。

**C. 本轮自查发现并一并修正（不属 VERDICT-23 原文，但同属包内不实）**

12. PACK §3.3 / HTML 原写「14 份 body.yaml 中 12 份无 HEAD 记录、2 份有旧 HEAD」；raw/13 L60–73 实为 **9 份 NO_HEAD、5 份有旧 HEAD**。已在 PACK §3.3 两处、§10.2、§10.4 与 HTML 实测表/修正记录更正，并注明「VERDICT-23 §四 亦沿用了本包此误数」。

## 3. 新增 raw 清单（本轮新增，均带 # command/# cwd/# start/# end/# exit_code 头）

| raw | 命令（probe） | exit | 字节 | 结论 |
|---|---|---|---|---|
| `raw/23-git-stale-hash-search.txt` | `python -X utf8 v2/evidence/revpack-20261216/probes/p12_git_stale_hashes.py`（逐 blobs `git cat-file blobs <oid>`） | 1 | 458 B | 失败尝试：扫到 86 提交 / 4002 对象 / 3352 blobs 后，第 1 个 blob 即被 git 报 `fatal: not enough memory for initialization`（exit 128）中止，**无结论**（如实保留） |
| `raw/24-git-stale-hash-search.txt` | `python -X utf8 v2/evidence/revpack-20261216/probes/p13_git_stale_hashes.py`（`git cat-file --batch` 一次流出全部**可达**对象） | 0 | 1497 B | `commits_in_history=86, objects_listed=4002, catfile_exit=0, bytes=100703147, blobs_hashed=3352, missing=0, odd_headers=0`；**B 的 5 个 stale after 在可达对象中 5/5 未命中（raw 内标签 NOT-IN-HISTORY，口径应为 NOT-IN-REACHABLE；二轮 raw/26 证明其在不可达 blobs 中仍存在）；timer 声明 before 前缀 `7a597ec8b6c1` 0 命中** |
| `raw/25-auditpage-render.txt` | `python -X utf8 v2/evidence/revpack-20261216/probes/p14_auditpage_check.py`（Playwright 渲染 AUDIT-PAGE.html） | 0 | 1967 B | title 正确；BODY 17437 字；H2 12 / TABLE 12 / pageerror 0；12 文本键全 True；截屏 `shots/audit-page.png`（约 1.5 MB；重跑 PNG 字节略异） **［五轮脚注（VERDICT-27 §三 1）：本行为二轮历史记录，其中 BODY 17437 系笔误（二轮实测自记 17456）；该二轮旧件（raw/25）已被四轮 08:14:14 同编号重跑覆盖，审核侧不可回证；现 raw/25 为四轮末版本，五轮重跑改用 raw/28 保留旧件。］** |
| `raw/26-git-all-objects-search.txt` | `python -X utf8 v2/evidence/revpack-20261216/probes/p15_git_all_objects.py`（`git cat-file --batch-all-objects --batch --buffer`） | 0 | 1976 B | `reachable_objects=4002, batch_all_objects_exit=0, bytes=104922222, all_blobs_hashed=3550, missing=0, odd_headers=0`；阳控 `d3396222…` reachable=True、sha256 found=True；**5 个 stale after 5/5 命中为 5 个不可达 blobs**（reachable=False、无提交引用）；timer before 前缀在 3550 blobs 中 0 命中 |

raw/24 关键原文（stdout）：
- `[NOT-IN-HISTORY] B_after canvas.py (stale) sha256 = 66ac0659206301cf7c1653e6f391379ac2f2dd3d8e291004ffb926a77b86a6d8`
- `[NOT-IN-HISTORY] B_after meta_body.py (stale) sha256 = 72c7cb3e4e28127710931810622207dfe9ec2376c61644ec26d27e047dbefa9e`
- `[NOT-IN-HISTORY] B_after index.html (stale) sha256 = 3199146d7e0151fc17de1246ffde40c61b9880089b587b9b4c7de73d83b960f5`
- `[NOT-IN-HISTORY] B_after terminal.js (stale) sha256 = 5cfd5af1a948e0482b2ef194504630cba12722e72f75790668b5ab04d3b79c6c`
- `[NOT-IN-HISTORY] B_after term.display body.yaml (stale) sha256 = 2c4419b142962b063af6b473ca67b48bc509e1c92e28169cff29ac13b657d8af`
- `[NOT-IN-HISTORY-PREFIX] B_before engine/timer.py (decl, 12-hex) prefix=7a597ec8b6c1`

口径备注：仓库 `.gitattributes` 对 `v2/**` 定 `-text`，git blobs 为原字节；raw/24 的 sha256 为 blobs 原字节的 sha256（与 DECISION/raw/13 的 12-hex 同为 sha256 前缀口径）。raw/24 只检索了 B 的 5 个 stale after 全量值与 timer before 前缀（A 没有可检索的 before 哈希，故不在检索范围）。**口径更正（VERDICT-24 §三）**：raw/24 的 `NOT-IN-HISTORY` 只覆盖**可达**对象（rev-list --all 4002），应读作 **NOT-IN-REACHABLE**；不要理解为「对象库中不存在」——见 §5。

## 5. 二轮只读修订：对 VERDICT-24 §三 的更正（raw/26，p15）

- 触发：`v2/evidence/audit/VERDICT-24-revpack-rev24-review.md`（01:21:57）指出：raw/24 只枚举可达对象；全对象库中 5 个 stale after 作为不可达 blobs 仍存在，原「5/5 NOT-IN-HISTORY / 不在 git 历史」结论不实须改。
- 复得（raw/26，exit 0，1976 B，01:23:47–01:24:01）：
  - `commits_in_history=86, reachable_objects=4002, batch_all_objects_exit=0, bytes=104922222, all_blobs_hashed=3550, missing=0, odd_headers=0`（可达 3352，多出 198 个不可达 blobs）。
  - 5 个 stale after 完整 sha256 **5/5 命中**于不可达（dangling）blobs、`reachable=False`、`git log --all --find-object` 无提交：
    - canvas.py `2300255a32c6d60d9daa855ce4cd3af2878ca410`（10627 B）
    - meta_body.py `a05b65a6fb0583fc2ccad42ff304cf329c529f08`（17610 B）
    - index.html `44ef40f3bee271673ad5a1ea1c070d7922d0d004`（2466 B）
    - terminal.js `f53ceaf8f814c10443fe48f943f74ad0067e42fa`（13543 B）
    - term.display body.yaml `b6a692710bf60388a60345ff4f25e68988af968f`（1305 B）
  - 阳控：`HEAD:v2/core/protocol.py` oid `d3396222318c6aa6bb98e10062868fe202c7d5d3` reachable=True、sha256 `02c3231e3b15…` found=True。
  - 反证保留：timer 声明 before 前缀 `7a597ec8b6c1` 在 3550 blobs（含不可达）中 **0 命中**。
- 措辞更正：全包凡「不在任何历史版本 / 不存在的版本 / 5/5 NOT-IN-HISTORY / 不在 git 历史」均改为「**不在可达提交/可达对象（NOT-IN-REACHABLE）**；不在盘、非 HEAD、非当前，stale 仍成立；但仍在 git 对象库作为不可达 blobs 存在、可 `git cat-file <oid>` 取回（sha256 与 B 声明 after 逐位一致）」。回退建议中增加：是否以这 5 个 blobs 为回退目标由人类裁定。raw/24 原文件未改（保留原标签），其口径以本 §5 说明为准。
- PACK/HTML 同步补：raw/25、raw/26 行；probes p12–p15；§1 目录 `raw/01..26`、`probes/p0..p15`、`shots/audit-page.png`；15 份索引/更正；§10.2 stale 可恢复性段；§10.4 二轮更正条。
- 二轮完成后文件（他件 sha256）：
  - `REVIEW-MATERIAL-PACK.md`：454 行 / **62410 B**，sha256 `e11525d5489ed37010c84afa1ad49b94b9f43358d52875569e19a59f2652efd9`（二轮复核时 62170 B / `503c163c…`；一轮末 444 行 / 55925 B / `b53b223d…`）
  - `AUDIT-PAGE.html`：307 行 / **40298 B**，sha256 `0133e512fa4df10a55d050e61c39a42c29dfc6a0135e52cbb2d76de95de6bac5`（一轮末 302 行 / 35626 B / `81192cd6…`）
  - `raw/25-auditpage-render.txt` 1967 B / `a8dfb2b33a846adb6335a2c34a9021494619d2b6da0070fdc7ac7c24c384ed3e`；`raw/26-git-all-objects-search.txt` 1976 B / `8f1beea5ff259606ac46b5b6312b5007efa1790b50deea07614d9599c5e35eef`；`probes/p14_auditpage_check.py` 1917 B / `2fef12642ee0a9ff399dc69224ba42f758ceb85567062e5334cce16d82f9b492`；`probes/p15_git_all_objects.py` 4714 B / `e662809e363fa53db06e8e81d21256ca39193924c17ceb807154f73be0c305c1`；`shots/audit-page.png` 1510589 B / `46209fbf43fd02299c5875a7eed510bcfe6b4662f522ca768f9c464d40de07ec`。
  - 本文件自身 sha256 不写入自身（写入即变）；由清单另行记录。
- 未变项同 §4；二轮未改 DECISION/锁/冻结文件/引擎/审批状态，未提交/合并。

## 4. 未变项（复核用）

- `git rev-parse HEAD` = `84d8786d6f71187d2a5e7789d5ea62717f2774e0`；无提交/合并。
- `v2/locks/decisions/DECISION-A/B/C*.json`、`v2/locks/PENDING-APPROVALS.json`、`v2/locks/seal.lock.json` 未改；`tools/lock.py`、`v2/evidence/stage2/GATE-STATUS.md` 未改。
- 冻结组 8 MISMATCH 文件、引擎、body.yaml 未改。

## 6. VERDICT-25 复核结果与复核后自查更正（第三小轮，只读）

- 复核结果（`v2/evidence/audit/VERDICT-25-revpack-second-round-review.md`，9109 B，02:10:50，sha256 `62a8aac98ee8e40b0167f86c21455b03a75ca3229ff8f4e4f9c48e8d8c9d5e2c`）：**VERDICT-24 §三 的不实口径已全部消除；二轮更正通过**。材料完备判定维持：**未达到「可提交人类决策的材料完备」**（§10.1 八项未关闭）；阶段 2 未验收/暂扣；前置锁红（15 MATCH / 8 MISMATCH）；S9 已定未通过；32 形态部分通过/未验证；人类审批材料尚未具备，暂不审签；不签任何 DECISION。
- 复核后本包自查发现一处**归因不实（不涉事实）**并更正：PACK §10.4 第 8 条原写「二轮独立复得（raw/26，p15）：全对象库 5142 对象（可达 4002 + 不可达 1140）/ 3550 blobs」；实 raw/26 未打印「全对象库总对象数」，5142/1140 系 VERDICT-24 §3.1 审核探针 `tmp_r30a` 的枚举值。已改为：raw/26 复得 可达 4002 / blobs 3550（含不可达 198、missing=0、odd_headers=0）；并注明 5142（4002+1140）不归给 raw/26。
- 第三小轮文件 sha256：`REVIEW-MATERIAL-PACK.md` 454 行 / **62410 B** / `e11525d5489ed37010c84afa1ad49b94b9f43358d52875569e19a59f2652efd9`（VERDICT-25 复核时 62170 B / `503c163cb199…`）；`AUDIT-PAGE.html` 未再改（307 行 / 40298 B / `0133e512fa4df10a55d050e61c39a42c29dfc6a0135e52cbb2d76de95de6bac5`）；本文件见清单。
- 审核员次要记录（不阻断，未改）：p11 docstring 第 1 行名笔误（其打开路径正确）；本文件 §5 排在 §4 前（排版小疵）；raw/25 头 command exe 写法与旧 raw 略异（已注）。
- 未变项同 §4；未改 DECISION/锁/冻结文件/引擎/审批状态，未提交/合并。

## 7. 四轮只读补证：前置锁转绿处理路径（raw/27，p16 · 08:10）

- 依据：VERDICT-23 §四 第 4 项要求实现方补「处理路径建议」；本轮只读补证 `probes/p16_lock_green_path.py`（11471 B / `9b5f5723d1f4451362c0acc40fc4cb589326e1acc15c47fc4cf2b3c08ca9d095`）并取 `raw/27-lock-green-path.txt`（17186 B / exit 0，08:10:27；`f65101f8e8896093d0b90d989523197b7aa3512b29f3b3f8b8ad1cc46e73e43d`）。
- 新增 PACK **§10.5「前置锁转绿处理路径」**（只读 + 明确标注的内存模拟）：
  - 8 个 MISMATCH 逐文件归属（锁值/盘值/B 覆盖与 after/C 覆盖与 after）：A 0/8、B 6/8（缺 assemble、formation）、C 6/8（缺 timer、server）；**B∪C=8/8、B∩C=4**；B 对 canvas/meta_body/index/terminal.js 的 after 与盘不符（stale），盘值仅 C 声明。
  - `check_decision_covers` 单单调用实测：A 1 条（未授权 8）；B 1 条（缺 assemble、formation）；C 1 条（缺 timer、server）；假设合并单 D（8 文件 after=盘值）0 条。`seal` 只收一个 `--decision` → 现三单均不能封存。
  - 6 道闸门实测：G0 单 DECISION 封存；G1 8 MISMATCH；G2 R13/R17 out-of-scan（只批 B 3 条 / 只批 C 6 条 / B+C 9 条）；G3 `V2_BASELINE_LOCK` 未设 fail-closed；G4 锁差量须批单 after 匹配（`check_lock_delta`：无批 8 / B 6 / C 2 / B+C 0）；G5 pending 3（A 未批不能 resolve）→ exit 2。
  - 内存模拟 S0–S11：S0 1/8；S1 1/1；S2 1/8；S3 1/7；S4 1/6；S5 1/9；S6 1/9；S7 1/4；S8 1/2；**S9 0/0**；S10 0/0；S11 2/1。S7–S11 的「假设口径修正」= `decision_files` 仅取 `scan()` 内 23 文件，仅演示，非已实现方案。
  - 处理路径建议：H1 逐单批准/否决 A/B/C（若否 A 需同时裁 pending A 处置）；H2 批准或重写 B/C 哈希/回退或另立合并重封单 D（0 条）；out-of-scan 与 C glob/描述串口径需裁；H3 治理工具各独立单（封存多单/合并单；R13/R17 口径 + C 描述串；若否 A 的 pending 处置；`V2_BASELINE_LOCK` 属 R21 外部基线设计，确认执行方式或改法）。获准后：工具修正/新单 → 外部基线 → 重封 → status/verify exit 0 → 重跑测试/32 形态/S9 → 新证据入包 → 交同一 reviewer 重审。
  - 边界声明：本节未改任何仓库文件/锁/审批单/工具/冻结文件/引擎，未重封、未提交/合并；探针进程内临时替换函数/锁读取对象并在 `finally` 恢复；探针曾临时写一枚调试探针 p17，已在生成 raw/27 前删除（现不在包内）。
- 同步修订：PACK §10.1 第 4 行、§6 raw 索引（加 raw/27 行，raw/25 行按本轮重跑实测改写）、§1 目录（`raw/01..27`、`probes/p0..p16`）与复核命令（加 p16）、§0 编制时刻（加第三小轮与四轮补证时段）、§8 已补举证、§10.4 新增第 10 条并勘误第 7 条；`AUDIT-PAGE.html` 同步（副标题、raw 索引加 27 行与 25 行更新、未具备清单第 4 行、新节「前置锁转绿处理路径」含 8 文件表 + 6 闸门 + S0–S11 + 路径建议、修正记录第 10 条、footer 索引）。
- 本轮自查勘误：二轮报告把 raw/25 的 BODY 字写为 17437（当时 raw/25 实际为 BODY 17456、H2/TABLE 12/12）；已在 PACK §6/§10.4、HTML 索引与修正记录标明笔误并更正。`raw/25` 已按最终 HTML 重跑：**2059 B / exit 0**，`ce040d79f7f80cec022858dfb33db2466cb06e0614510fd8d130d8f50c56783a`，BODY LEN 20744 / TABLE 13 / H2 13 / pageerror 0 / 12 文本键全 True；截屏 `shots/audit-page.png` 1737152 B / `bea893999f1d25f0b35edaacb965026032a60449ad5378d5b09251deea25e5d6`。
- 四轮完成后文件（他件 sha256）：
  - `REVIEW-MATERIAL-PACK.md`：**525 行 / 73463 B**，sha256 `3ee6dc904c5a3d763d92ee288b1211cb68281672f4536c3c9a2344ca640dadde`
  - `AUDIT-PAGE.html`：**331 行 / 46849 B**，sha256 `4ecf2a3597a0872c885ccadbbc2e6f44b08fd6ea303641d78aa155d7edc8971f`
  - `raw/27-lock-green-path.txt` 17186 B / `f65101f8e8896093d0b90d989523197b7aa3512b29f3b3f8b8ad1cc46e73e43d`；`probes/p16_lock_green_path.py` 11471 B / `9b5f5723d1f4451362c0acc40fc4cb589326e1acc15c47fc4cf2b3c08ca9d095`；`raw/25-auditpage-render.txt` 2059 B / `ce040d79f7f80cec022858dfb33db2466cb06e0614510fd8d130d8f50c56783a`；`shots/audit-page.png` 1737152 B / `bea893999f1d25f0b35edaacb965026032a60449ad5378d5b09251deea25e5d6`。
  - 本文件自身 sha256 不写入自身；由清单另行记录。
- 状态不变：完备判定仍以 VERDICT-26 为准（**人类审批材料尚未具备，暂不审签**）；阶段 2 未验收/暂扣；前置锁红（15 MATCH / 8 MISMATCH）；S9 已定未通过；32 形态部分通过/未验证；本轮只补实现方一侧的「处理路径建议」，**不关闭 §10.1 第 4 项**，不签任何 DECISION、不改锁/审批状态/冻结文件/引擎，未提交/合并。

## 8. 五轮低度修订（对 VERDICT-27 §三 1–4 的落实；10:00–10:15）

- 依据：`v2/evidence/audit/VERDICT-27-revpack-fourth-lockpath-review.md`（11020 B / 97 行 / sha256 `d029386f50fa77b3b4eaf62a015d61784a8a2176b39622ac2692671c2ee16093`）：四轮新增内容**通过（带低度记录），无新不实**；§三 5 条低度记录/建议；既有判定全部维持（阶段 2 未验收/暂扣；前置锁红；S9 已定未通过；32 形态部分通过/未验证；人类审批材料尚未具备，暂不审签；§10.1 八项未关闭）。
- 落实项：
  1. **漏同步（§三 1）**：本文件 §3 L50 历史清单行加五轮脚注（原写 raw/25 BODY 17437 属笔误；旧件已被四轮同名重跑覆盖，审核侧不可回证；现 raw/25 为四轮末版本，五轮改用 raw/28 保留旧件）。
  2. **字疵（§三 2）**：`AUDIT-PAGE.html` raw 索引 27 行标题「p16 锁定转绿处理路径」→「p16 前置锁转绿处理路径」。
  3. **措辞（§三 3）**：PACK §6 raw/25 行与 HTML L176 的勘误句收紧——只把 BODY 17437 记为笔误（当时实测自记 17456），H2/TABLE 12/12 当时即正确；并注明旧件覆盖后审核不可独立回证（VERDICT-27 §三 5）。
  4. **同步不全（§三 4）**：HTML 修正记录第 10 条补「p17 临时调试探针已在生成 raw/27 前删除、现不在包内」披露。
  5. **重跑改用新编号（§三 5 建议）**：五轮页渲染检查改写出 `raw/28-auditpage-render.txt`（p14，start 10:08:11 / end 10:08:21 / exit 0），保留 raw/25 原件（2059 B / `ce040d79…` 未动）。raw/28 读数：BODY LEN 21181 / TABLE COUNT 13 / H2 COUNT 13 / pageerror 0 / 12 文本键全 True；2059 B / sha256 `1595c467d6a577ff9ea0971321e3fc0c0cca65fc40c3d2ed6b631d5ad3623e4a`。同次运行覆盖 `shots/audit-page.png`：1774054 B / sha256 `8b1fcd174e82176ebb5d810d3641544f0e8079856a4326144b4560301c6f0e1b`（四轮 shot `bea89399…` 为历史记录，盘上已不存在）。
- 五轮后他件哈希：
  - `REVIEW-MATERIAL-PACK.md`：**527 行 / 75371 B**，sha256 `63c272bcdea04d0ef166b0126552276b7652ed2db95074353fb6b2ce80bb721e`
  - `AUDIT-PAGE.html`：**333 行 / 47826 B**，sha256 `ef2711617686b71d23718db1afe7156546660215e17c3e0fc26e0b3609181c9a`
  - `raw/25-auditpage-render.txt` 2059 B / `ce040d79f7f80cec022858dfb33db2466cb06e0614510fd8d130d8f50c56783a`（未改）；`raw/28-auditpage-render.txt` 2059 B / `1595c467d6a577ff9ea0971321e3fc0c0cca65fc40c3d2ed6b631d5ad3623e4a`；`shots/audit-page.png` 1774054 B / `8b1fcd174e82176ebb5d810d3641544f0e8079856a4326144b4560301c6f0e1b`。
  - 本文件自身 sha256 不写入自身；由清单/回信另行记录。
- 边界与状态：本轮只改证据包文件（PACK / AUDIT-PAGE.html / REVSION-24 / 新增 raw/28 / 覆盖 shots/audit-page.png）；**未改** DECISION、PENDING-APPROVALS.json、锁、`v2/tools/lock.py`、冻结文件、引擎、审批状态；未重封、未提交/合并。判定维持：**人类审批材料尚未具备，暂不审签 / 阶段 2 未验收 暂扣**；§10.1 八项未关闭；VERDICT-27 §三 5 的 17437→17456 仍属 lead 自记、审核侧不可回证，不宣称已获独立回证。

## 9. 六轮低度修订（对 VERDICT-28 §三 1–4 的落实；10:24，实落 10:23:59–10:24:28）

- 依据：`v2/evidence/audit/VERDICT-28-revpack-fifth-revision-review.md`（9664 B / 71 行 / sha256 `5204f8efce47fcf36b61bc4c6e0db4022954b1c7f327d6ceac797c8ad94bd02a`）：五轮修订**通过（带低度记录），无新不实**；VERDICT-27 §三 1–4 全部关闭；§三 4 条新低度记录；既有判定全部维持。
- 落实项：
  1. **回信不符盘面（§三 1）**：`AUDIT-PAGE.html` raw/25 行补注「该旧件已被四轮 08:14:14 同编号重跑覆盖，**审核侧不可独立回证**（VERDICT-27 §三 5）」；并在本文件 §9 自记：五轮回信第 3 项称 HTML L176 已注明系回信笔误，盘面当时没有，现补。
  2. **不可解串（§三 2）**：HTML raw/25 行首栏「05/08:14」→「08:14:14」。
  3. **时点笔误（§三 3）**：PACK §10.4 第 11 条①「二轮末同编号重跑覆盖」→「四轮 08:14:14 同编号重跑覆盖」。
  4. **措辞笔误（§三 4）**：本文件 §3 L50 脚注「该两轮 raw/25 旧件」→「该二轮旧件（raw/25）」。
  5. **新编号重跑（沿五轮惯例）**：页渲染检查重跑写 `raw/29-auditpage-render.txt`（p14；start 10:24:07 / end 10:24:14 / exit 0），保留 raw/28 与 raw/25 原件。raw/29 读数：BODY LEN 21622 / TABLE COUNT 13 / H2 COUNT 13 / pageerror 0 / 12 文本键全 True；2059 B / 39 行 / sha256 `ddbe011e4a8e968b9ca6207b6843d3a5a0c9f0a44e2c32960e2a04ec8b776101`。同次运行覆写 `shots/audit-page.png`：1808447 B / sha256 `93c350138482d16fc2df2477d2fd6a77e0187d03085fb8109adb46bfeddc84b2`（raw/28 的 `8b1fcd17…` 成为历史记录）。
- 六轮后他件哈希：
  - `REVIEW-MATERIAL-PACK.md`：**529 行 / 76666 B**，sha256 `c53dca9831b55a51ce963235eb3a0246ae9f9bbee7e3324b118968cebc315be3`
  - `AUDIT-PAGE.html`：**335 行 / 48812 B**，sha256 `4a0c8418882452061e5b582cc02a818f3699b837cc3c84a160245c0ff3c494bc`
  - `raw/25-auditpage-render.txt` 2059 B / `ce040d79f7f80cec022858dfb33db2466cb06e0614510fd8d130d8f50c56783a`（未改）；`raw/28-auditpage-render.txt` 2059 B / `1595c467d6a577ff9ea0971321e3fc0c0cca65fc40c3d2ed6b631d5ad3623e4a`（未改）；`raw/29-auditpage-render.txt` 2059 B / `ddbe011e4a8e968b9ca6207b6843d3a5a0c9f0a44e2c32960e2a04ec8b776101`；`shots/audit-page.png` 1808447 B / `93c350138482d16fc2df2477d2fd6a77e0187d03085fb8109adb46bfeddc84b2`。
  - 本文件自身 sha256 不写入自身；由清单/回信另行记录。
- 同步记录：PACK §0/§1（raw/01..29）/§6（28 行截屏注改写 + 29 行新增）/§10.1 第 4 行（注 VERDICT-28）/§10.4 第 11 条①修正、第 12 条新增；HTML 副标题、raw/25 行、raw/29 行、修正记录、footer（raw/01–29）；本文件头部时刻、§3 L50、本节。
- 边界与状态：只改证据包文件；**未改** DECISION / PENDING-APPROVALS.json / 锁 / `v2/tools/lock.py` / 冻结文件 / 引擎 / 审批状态；未重封、未提交/合并。判定维持：**人类审批材料尚未具备，暂不审签 / 阶段 2 未验收 暂扣**；前置锁红（15 MATCH / 8 MISMATCH）；S9 已定未通过；32 形态部分通过/未验证；§10.1 八项未关闭。

## 10. 七轮低度修订（对 VERDICT-29 §三 1–3 的落实；10:31–10:33，实落 10:31:44–10:32:55）

- 依据：`v2/evidence/audit/VERDICT-29-revpack-sixth-revision-review.md`（8883 B / 71 行 / sha256 `3c22d4e7fdbc9e20528080906ae6c1f5e40ebb30ab75da7499638337edbc405a`）：六轮修订**通过（带低度记录），无新不实**；VERDICT-28 §三 1–4 全部关闭；§三 3 条新低度记录；既有判定全部维持。
- 落实项：
  1. **Markdown 双星（§三 1）**：`AUDIT-PAGE.html` raw/25 行「**审核侧不可独立回证**」→ `<b>审核侧不可独立回证</b>`；全 HTML 现无 `**`（0 处），纠正记录中旧文以 `&lt;b&gt;` 描述，不再渲染星号。
  2. **时刻窗口不符实（§三 2）**：六轮原写「10:24–10:35」按盘上实落改为「10:24（实落 10:23:59–10:24:28）」（PACK §0/第 12 条、本文件 §0/§9 标题、HTML 副标题与修正记录）。七轮初版本人又误写计划窗「10:33–10:42」，发现后按实改为「10:31–10:33（实落 10:31:44–10:32:55）」并复跑页渲染（raw/31）；此为本人第二次时刻笔误，如实记录。
  3. **页脚漏同步（§三 3）**：HTML 页脚证据索引补列 `VERDICT-27/28/29（revpack 四/五/六轮复核）`；正文副标题已载 VERDICT-27/28/29 各轮结论。
  4. **新编号重跑**：`raw/30-auditpage-render.txt`（p14；start 10:31:44 / end 10:31:51 / exit 0；2059 B / sha256 `54e44d116289f64c5f877feae48c4f01c5e211f954b7a236363f58886ea2be53`；BODY 22090 / TABLE 13 / H2 13 / pageerror 0 / 12 键 True；六轮后、时刻更正前）与 `raw/31-auditpage-render.txt`（p14；start 10:32:18 / end 10:32:25 / exit 0；2059 B / 39 行 / sha256 `1cbb3c2168c1e0ed24aa0b1566ab9a7b6dc682eac2d98af5d9e3e95fa1a36669`；BODY 22227 / TABLE 13 / H2 13 / pageerror 0 / 12 键 True；时刻按实更正后最终渲染）均已保留；raw/25、raw/28、raw/29 原件未动。同次运行覆写 `shots/audit-page.png`：1855264 B / sha256 `14a4b3cb09c2e3b88b51a1ec920b4d285c3184afb47d5e7b20e08f4c78b0b7ce`。
- 七轮后他件哈希：
  - `REVIEW-MATERIAL-PACK.md`：**532 行 / 78370 B**，sha256 `e1a305eca3c47432fa692bf68a05fed3e75e9cc638df3bd664f23dc2c5f53ddb`
  - `AUDIT-PAGE.html`：**338 行 / 50170 B**，sha256 `3bcc876c8c6af8d1727c19b558bcc4c793213c3d2135664415fb80f9ac9fb0f7`
  - `raw/25` `ce040d79…`、`raw/28` `1595c467…`、`raw/29` `ddbe011e…` 未动；`raw/30` `54e44d11…`；`raw/31` `1cbb3c21…`；`shots/audit-page.png` `14a4b3cb…`。
  - 本文件自身 sha256 不写入自身；由清单/回信另行记录。
- 同步记录：PACK §0/§1（raw/01..31）/§6（30、31 两行新增）/§10.1 第 4 行（注 VERDICT-29）/§10.4 第 12 条时刻修正、第 13 条新增；HTML 副标题、raw/25 行、raw/30–31 行、修正记录、footer（raw/01–31）；本文件头部时刻、§9 标题、本节。
- 边界与状态：只改证据包文件；**未改** DECISION / PENDING-APPROVALS.json / 锁 / `v2/tools/lock.py` / 冻结文件 / 引擎 / 审批状态；未重封、未提交/合并。判定维持：**人类审批材料尚未具备，暂不审签 / 阶段 2 未验收 暂扣**；前置锁红（15 MATCH / 8 MISMATCH）；S9 已定未通过；32 形态部分通过/未验证；§10.1 八项未关闭。

## 11. 八轮低度修订（对 VERDICT-30 §三 1–2 的落实；11:41–11:54，实落 11:41:02–11:54:06）

- 依据：`v2/evidence/audit/VERDICT-30-revpack-seventh-revision-review.md`（8868 B / 71 行 / sha256 `fbebfec3d2d9b7723c2b8bcc5d9d3cfdb32fcbd3a14e15f4146c0f7beaa13b7d`）：七轮修订**通过（带低度记录），无新不实**；VERDICT-29 §三 1–3 全部关闭；§三 2 条新低度记录；既有判定全部维持。
- 落实项：
  1. **七轮「实落」窗自身不一致且与盘面不符（§三 1）**：统一按实写「10:31–10:33（实落 10:31:44–10:32:55）」（PACK §0/第 13 条、本文件 §0/§10 标题、HTML 副标题与修正记录）；最低盘上物证为 raw/30 start 10:31:44，末次落盘为 REVSION 10:32:55（另 PACK 10:32:50、HTML 10:32:09、raw/31 end 10:32:25、shots 10:32:24）。
  2. **措辞（§三 2）**：本文件 §10「第二轮时刻笔误」→「第二次时刻笔误」。
  3. **新编号重跑**：`raw/32-auditpage-render.txt`（p14；start 11:45:05 / end 11:45:46 / exit 0；2059 B / 39 行 / sha256 `9fe7fc13fb8cec3540e368edb98577578a19487155abe5688c74e6f7668bfa09`；BODY 22629 / TABLE 13 / H2 13 / pageerror 0 / 12 键 True）；保留 raw/25、raw/28–31 原件；同次覆写 `shots/audit-page.png`：1888494 B / sha256 `464cb5caf6a653e6fc15ef11aa2935c4f1d0a4db273b867f5076d8e5f7e6c109`。
- 八轮后他件哈希：`REVIEW-MATERIAL-PACK.md` **534 行 / 79589 B**，sha256 `0a78b0f07803ab8929c6cee7a4808ad4af65448e1e233f21f12b787189cfeb69`；`AUDIT-PAGE.html` **340 行 / 51046 B**，sha256 `5c9aafaa501f3719cc8e26ac5a84092ff829bf53510a6ab8e38baed76bc12257`；`raw/25` `ce040d79…`、`raw/28` `1595c467…`、`raw/29` `ddbe011e…`、`raw/30` `54e44d11…`、`raw/31` `1cbb3c21…` 未动；本文件自身 sha256 不写入自身，由清单/回信另行记录。
- 同步：PACK §0/§1（raw/01..32）/§6（raw/32 行新增）/§10.1 第 4 行（注 VERDICT-30）/§10.4 第 13 条时刻更正、第 14 条新增；HTML 副标题、raw/32 行、修正记录、footer（raw/01–32）；本文件头部、§0、§10 标题与 §10 L156、本节。
- 边界与状态：只改证据包文件；**未改** DECISION / PENDING-APPROVALS.json / 锁 / `v2/tools/lock.py` / 冻结文件 / 引擎 / 审批状态；未重封、未提交/合并。判定维持：**人类审批材料尚未具备，暂不审签 / 阶段 2 未验收 暂扣**；前置锁红（15 MATCH / 8 MISMATCH）；S9 已定未通过；32 形态部分通过/未验证；§10.1 八项未关闭。

## 12. 九轮低度修订（对 VERDICT-31 §三 1 的落实；12:47–13:00 预计窗，实落以各件 mtime 为准）

- 依据：`v2/evidence/audit/VERDICT-31-revpack-eighth-revision-review.md`（8018 B / 69 行 / sha256 `17a3a6d336cd1f640471a1e5304c097cf304981ba598b754d6bdb3317169519e`）：八轮修订**通过（带低度记录），无新不实**；VERDICT-30 §三 1–2 全部关闭；§三 1 条新低度记录；既有判定全部维持。
- 落实项：
  1. **八轮窗未覆盖末次落盘（§三 1；同类时刻窗问题第三次）**：三件统一按实改「11:41–11:54（实落 11:41:02–11:54:06）」（PACK §0/第 14 条、本文件 §0/§11 标题、HTML 副标题与修正记录）；盘上物证 = HTML 11:41:02、PACK 11:41:17、shots 11:45:20、raw/32 end 11:45:46、REVSION 末笔 11:54:06。
  2. **止复发写法**：九轮起时刻一律写「预计窗 + 实落以各件 mtime 为准」，不再把未到的计划窗写成「实落」。
  3. **新编号重跑**：`raw/33-auditpage-render.txt`（p14；start 12:56:40 / end 12:56:56 / exit 0；2059 B / 39 行 / sha256 `e0799a87910e883ebad24b9df53780fba847b616a5db31e4a59dd0a73dd4d553`；BODY 23089 / TABLE 13 / H2 13 / pageerror 0 / 12 键 True）；保留 raw/25、raw/28–32 原件；同次覆写 `shots/audit-page.png`：1922084 B / sha256 `115f5e94ba63a94ba689cf4c2595bb0522f6119e144b9dcc947ee0b7ec6ca8a6`（12:56:54）。
- 九轮后他件哈希（九轮内实测）：`REVIEW-MATERIAL-PACK.md` **536 行 / 80769 B**，sha256 `512f764a6d01877b9d62debdcc20133cd751b8e980a989f24198ec43efd0e92f`（12:54:01）；`AUDIT-PAGE.html` **342 行 / 52017 B**，sha256 `84d3ba354afe2602fd36380a88c067ae40272d5f42df344ca5252c026b17af0a`（12:50:27）；`raw/25` `ce040d79…`、`raw/28` `1595c467…`、`raw/29` `ddbe011e…`、`raw/30` `54e44d11…`、`raw/31` `1cbb3c21…`、`raw/32` `9fe7fc13…` 未动；本文件自身 sha256 不写入自身，由清单/回信另行记录。
- 同步：PACK §0/§1（raw/01..33）/§6（raw/33 行新增）/§10.1 第 4 行（注 VERDICT-31）/§10.4 第 14 条窗更正、第 15 条新增；HTML 副标题、raw/33 行、修正记录、footer（raw/01–33，页脚 VERDICT-27/28/29/30/31）；本文件头部、§11 标题、本节。
- 边界与状态：只改证据包文件；**未改** DECISION / PENDING-APPROVALS.json / 锁 / `v2/tools/lock.py` / 冻结文件 / 引擎 / 审批状态；未重封、未提交/合并。判定维持：**人类审批材料尚未具备，暂不审签 / 阶段 2 未验收 暂扣**；前置锁红（15 MATCH / 8 MISMATCH）；S9 已定未通过；32 形态部分通过/未验证；§10.1 八项未关闭。

## 13. 十轮维持态同步（VERDICT-32 核收 + 维持态协议落定；13:19–13:35 预计窗，实落以各件 mtime 为准）

- 依据：`v2/evidence/audit/VERDICT-32-revpack-ninth-revision-review.md`（8294 B / 70 行 / sha256 `9e775cd448d2240b966745c34cc920702cb37e667a1458c26410d08aa246f7b1`）：九轮修订**通过（带低度记录），无新不实**；VERDICT-31 §三 1 关闭；§三 1 为**观察级**（九轮预计窗上限 13:00 被 REVSION 末笔 13:03:08 越过，按九轮约定不构成不实）；既有判定全部维持。
- 对观察的处置：九轮已约定「实落以各件 mtime 为准」，即 VERDICT-32 所列兜底方案（「由各件 mtime 兜底说明」），观察视为已被现有约定覆盖，不另行改窗。
- **维持态协议（十轮起，提请审核侧背书或驳回）**：若后续复核仍为「通过（带低度记录）、无新不实」，且新发现仅为时刻窗上限 / 引述残留级观察（按九轮约定不构成不实者），证据包不再逐份 VERDICT 自动修订——VERDICT 由 lead 核收并在回信中报告，其结论并入下一轮复核基线；仅当出现实质不实、实质漏项、人类指令或实质变更（DECISION 审批、锁状态变化、S9 进展）时才发起新一轮包修订。目的：停止「每轮新增一条时刻窗观察 → 再修订 → 再新增」的自持循环，把实现与审核资源集中回 §10.1 八项阻断缺项。
- 新编号重跑：`raw/34-auditpage-render.txt`（p14；start 13:27:42 / end 13:27:55 / exit 0；2059 B / 39 行 / sha256 `b5f1e826187aa5cc7d25e4d22f0a51f73fed9363e92a2dc535e7f82609dd3269`；BODY 23711 / TABLE 13 / H2 13 / pageerror 0 / 12 键 True）；保留 raw/25、raw/28–33 原件；同次覆写 `shots/audit-page.png`：1976867 B / sha256 `a57fcf81091103fd3543e8ac8351e7d6fce606c7d0a7769d6e81654e09e2cbc6`（13:27:55）。
- 十轮后他件哈希（十轮内实测）：`REVIEW-MATERIAL-PACK.md` **538 行 / 82362 B**，sha256 `8879b90e1167e98889b376fb639dd6279b493142194576240d658df6c7f38e52`（13:24:44）；`AUDIT-PAGE.html` **344 行 / 53500 B**，sha256 `d9ee217faf8fb4fef0d4f73b6763d683be729885b94e474370d8acd2626cee12`（13:22:36）；`raw/25` `ce040d79…`、`raw/28` `1595c467…`、`raw/29` `ddbe011e…`、`raw/30` `54e44d11…`、`raw/31` `1cbb3c21…`、`raw/32` `9fe7fc13…`、`raw/33` `e0799a87…` 未动；本文件自身 sha256 不写入自身，由清单/回信另行记录。
- 同步：PACK §0/§1（raw/01..34）/§6（raw/34 行新增）/§10.1 第 4 行（注 VERDICT-32）/§10.4 第 16 条新增；HTML 副标题、raw/34 行、修正记录、footer（raw/01–34，页脚 VERDICT-27/28/29/30/31/32 + 「其后按维持态协议批并」）；本文件头部、本节。
- 边界与状态：只改证据包文件；**未改** DECISION / PENDING-APPROVALS.json / 锁 / `v2/tools/lock.py` / 冻结文件 / 引擎 / 审批状态；未重封、未提交/合并。判定维持：**人类审批材料尚未具备，暂不审签 / 阶段 2 未验收 暂扣**；前置锁红（15 MATCH / 8 MISMATCH）；S9 已定未通过；32 形态部分通过/未验证；§10.1 八项未关闭。

## 14. 十一轮治理工具四单提案草案（VERDICT-33 回信观察落实 + 实质变更；14:13–14:30 预计窗，实落以各件 mtime 为准）

- 依据：`v2/evidence/audit/VERDICT-33-revpack-tenth-revision-review.md`（8666 B / 76 行 / sha256 `5455b51589ae3dc267173259a170bb4688c96e3ddb936559a2439e78bdccdcaa`）：十轮**通过（无新发现）、无新不实**；维持态协议**背书** + 四护栏（触发从宽 / 观察不静默丢弃 / 审核独立性不变 / 只免包修订不免缺项补齐）；回信按护栏 ② 转入基线 1 条观察：lead「八项均需人类决策，我侧不再有可单方推进的实现项」与 §10.5 H3 治理工具四独立单存在缺口——提案草案文本起草属实现方可单方推进项。
- 口径更正（对观察的回答）：**起草提案文本属实现侧备料**（turn-73 准则「准备审核材料可继续进行」），故前述断言过宽，予以更正；**登记**（写 `locks/decisions/` 与 `PENDING-APPROVALS.json`）与**签批**（≥2 非作者人类审批）属人类侧/待人类指令，lead 不自行登记、不自行实现。
- 新增四件草案（`proposals/`，均含问题陈述/变更提案/批准后会发生什么/批准后仍不能宣称什么/回退/验收标准，**未登记、未实现、`v2/tools/lock.py` 未改**。注：下列为十一轮**当时**哈希，十二轮经 VERDICT-34 勘误已重写，修订后哈希见 §15）：
  - `T1-seal-multi-decision.md`：2168 B / sha256 `6696b9ba66e6c06fd5cb6bd39c06a6ed51d873d671b8fab4bd97442c19fc54fb`（封存支持多单/合并单）
  - `T2-r13-r17-out-of-scan.md`：2254 B / sha256 `68584d645c3e798281b3c3912e1363050f9280fb72760696d8f8ca90db03d36a`（R13/R17 out-of-scan 口径 + C 描述串处理）
  - `T3-rejected-pending-handling.md`：2040 B / sha256 `e329809893d9bc616724be7d71e53da6486ae9b40dd6cb71550f0b69ab252e41`（若否决 A，pending 处置）
  - `T4-baseline-lock-enforcement.md`：2101 B / sha256 `c1388087f5384f4e46f84600f1738fe3df0cb259f47161da4c1b40eca66953e2`（V2_BASELINE_LOCK 执行方式；十二轮改为确认单）
- 新编号重跑：`raw/35-auditpage-render.txt`（p14；start 14:31:43 / end 14:31:54 / exit 0；2059 B / 39 行 / sha256 `51d3292c25c27ba77a041d9d451ad62c95828c4e05c510b31e72af342a827d42`；BODY 24385 / TABLE 13 / H2 13 / pageerror 0 / 12 键 True）；保留 raw/25、raw/28–34 原件；同次覆写 `shots/audit-page.png`：2025957 B / sha256 `0d2d112b1b4f593d685738a542e8e6a30b85369cb5c806c021d06a58086ba42c`（14:31:53）。
- 十一轮后他件哈希（十一轮内实测）：`REVIEW-MATERIAL-PACK.md` **540 行 / 84474 B**，sha256 `cc229075968d65c63ae778f4793bf3aa20b2dc32697003b91649016e08c08b87`（14:25:55）；`AUDIT-PAGE.html` **346 行 / 54993 B**，sha256 `3df91cf07dabc3ac17d85c7c065df257ef15f442738583c85b707bd326e5c0ef`（14:27:53）；`raw/25` `ce040d79…`、`raw/28`–`raw/34` 与 `raw/27`、p16 均未动；本文件自身 sha256 不写入自身，由清单/回信另行记录。
- 同步：PACK §0/§1（raw/01..35 + proposals 行）/§10.1 第 4 行（注 VERDICT-33 + 草案指针）/L184、L292、L532（草案指针）/§10.4 第 17 条新增；HTML 副标题、raw/35 行、修正记录、footer（raw/01–35 + proposals/T1–T4）；本文件头部、本节。（**十二轮勘误（VERDICT-34）**：曾把 PACK 行号统一偏移 2 写作 L185/L293、G2/G3/H3 行号，**该映射不实**（reviewer 逐行实测指出、lead 十三轮复验；L293=GATE-STATUS 条、仅 L185 为真）；十三轮起改按 §10.5 门/节名称引用，见 §10.4 第 19 条与 §15–§16。）
- 边界与状态：只改证据包文件与新增提案草案；**未改** DECISION / PENDING-APPROVALS.json / 锁 / `v2/tools/lock.py` / 冻结文件 / 引擎 / 审批状态；未重封、未提交/合并。判定维持：**人类审批材料尚未具备，暂不审签 / 阶段 2 未验收 暂扣**；前置锁红（15 MATCH / 8 MISMATCH）；S9 已定未通过；32 形态部分通过/未验证；§10.1 八项未关闭（第 4 项「治理工具缺陷另单」的草案侧已备，实现与登记仍待人类裁定）。

## 15. 十二轮勘误（VERDICT-34 触发护栏 ①；17:08–18:30 实落，以各件 mtime 为准）

- VERDICT-34 核收：`v2/evidence/audit/VERDICT-34-revpack-eleventh-revision-review.md`（16792 B / 84 行 / sha256 `c0b7622470d579e4266ad9883a1ad5d85c1a51d30b09a6a43da084856e4678d8`）——**十一轮通过（带低度记录）**；包/锁/审批状态层面**无新不实**；草案层 **1 项不实（T4 前提）**；按维持态协议护栏 ① **触发本轮包修订**。
- 草案层不实（T4）：十一轮 T4 §1 末句「执行方式（CI base sha 导出 / 本地显式导出）未经裁定，语义仅存在于代码」为假。lead 十二轮**亲自实测核实**后再更正：
  - `.github/workflows/v2-seal.yml`（92 行）L58–83「导出可信基线锁」已实现：PR 取 base sha、push 取 `github.event.before`；base 锁不存在按空基线 `{}`；base 不可解析 → `::error::` + exit 1（L80）；L83 写 `V2_BASELINE_LOCK=/tmp/base-lock.json` 入 `$GITHUB_ENV`。
  - `v2/tools/archive.py` `local_baseline_env()` L27–33 已实现本地显式导出（HEAD 锁 → 临时基线文件，调用方声明）。
  - `v2/tools/lock.py` docstring L330–338 已文档化（未设 → fail-closed；不可从当前提交树取基线；首次提交按空基线）。
  - `v2/evidence/audit/VERDICT-10-r21-r22.md`（14448 B 在盘）§1.2/§1.5/§2/§3 已核并闭合 R21（fetch-depth 0 可接受、本地 HEAD 基线可接受）。
  - 故 T4 变更案：**改为确认单**（request 人类确认/签批现行方式，**无代码行为变化、不预设改法**）；§2 方案一/方案二删除、§6 改成现状清单式验收；「批准后仍不能宣称」补充「确认 ≠ 新实现，不得宣称本单实现了基线导出」。T4 全文已重写（sha 见回信）。
- 行号勘误：十二轮曾把行号「修正」为 L185/L293/L505/L506/L534 并自称「实测确认」，但**该映射不实**——reviewer 逐行实测（十二轮版 PACK）指出：所称 G2/G3/H3 行号实际落在表分隔/表头/其他行；L293 是 GATE-STATUS L323 条（**不是** lock.py 缺陷）；仅 L185=治理工具缺陷为真。lead 十三轮复验确认 reviewer 对。根因：PACK 每次增删行都会漂移绝对行号（十三轮新增条目后行号又整体移位）。**十三轮修复**：四单第 4 行依据与 §10.4 第 18/19 条一律改为**按 §10.5 门/节名称引用**（G2/G3/G5 门、H1/H3 项、§10.5 §(1)/§(2)），不再写绝对行号；本文件 §14 同步行、§15 原「L184/L292/L532→L185/L293/L534」的历史错句保留并加本更正。
- PACK L38 proposals 行尾误抄 raw 五字段头删除（`# command/# cwd/# start/# end/# exit_code` 属 REVSION §3 raw 清单约定；四件提案是 `.md` 草案无此头）。
- 低度措辞：T1 §6「六件实测哈希」→「**8 个 MISMATCH 文件**」（「六件事」在 PACK 另指 B 单六条运行时异常，包内无歧义定义）；T2 §6「14 份 body.yaml after 哈希在案」更正为「**12 位前缀在案（raw/13 L60–73）、64 位全值待逐份登记与核验**」，并与 T2 §4「after 哈希仍需逐份登记核验」自洽。
- 观察登记（护栏 ②/九/十轮约定，不构成不实）：十一轮预计窗 14:13–14:30 被越过（shots 14:31:53、raw/35 14:31:54、REVSION 14:37:37）。
- 新编号重跑：`raw/36-auditpage-render.txt`（p14；start 18:27:15 / end 18:27:33 / exit 0；2059 B / 39 行 / sha256 `cfe2b0e50d350f4798e83da84ac33c027dca99b276162a3f57f57c43445f857a`；读数 BODY 25517 / TABLE 13 / H2 13 / pageerror 0 / 12 键 True）；保留 raw/25、raw/28–35 原件；同次覆写 `shots/audit-page.png`：2105069 B / sha256 `53bfbef592cde61f9bda961df3ba5d527ce7af137ac85ac4d7a950713440b4f9`（18:27:27）。
- 十二轮勘误后四单哈希（十二轮内实测，均**未登记、未实现**）：`T1-seal-multi-decision.md` **2324 B** / sha256 `21cd0ab6c63e79abcd7d3be79899db36f86e294cfc5b01c317e2ac3600295447`；`T2-r13-r17-out-of-scan.md` **2423 B** / sha256 `be5a645af944c87c94562665bd580f7fc64b2a27a7b88c1f7bbf063156a13324`；`T3-rejected-pending-handling.md` **2132 B** / sha256 `145a9a0aa74406f83df992abe82c3cfc2a570a4254dc3b48b7fe384c697ca2b2`；`T4-baseline-lock-enforcement.md` **3847 B** / sha256 `8736f639247322b043c4836bfc7dd3e125be0fb8167088c400678062cb0dd960`（T4 已更正为确认单）。
- 十二轮后他件哈希（十二轮**中途**实测，已被十三轮终值取代，见 §16）：`REVIEW-MATERIAL-PACK.md` **543 行 / 87745 B**，sha256 `befd4f185f0a150fb9a55b498d055b30d2791c0427cbe3d45baa61f684069ff6`（18:25:30）；`AUDIT-PAGE.html` **348 行 / 57346 B**，sha256 `495bfa6982b5bbe2d9efcf62eb06640e21780195e5847ee6c22b72d44e27b93e`（18:25:50）；`raw/25` `ce040d79…`、`raw/27`–`raw/35`、p16 均未动；本文件自身 sha256 不写入自身，由清单/回信另行记录。
- 同步：PACK §0/§1（raw/01..36）/§10.4 第 18 条新增/L38、L468 勘误；HTML 副标题、raw/36 行、修正记录、footer（raw/01–36）；REVSION 头部、本节。
- 边界与状态：只改证据包文件（含四件提案草案的勘误）；**未改** DECISION / PENDING-APPROVALS.json / 锁 / `v2/tools/lock.py` / 冻结文件 / 引擎 / 审批状态（仍 `V2_BASELINE_LOCK` 现状 fail-closed，本修订不涉执行方式）；未重封、未提交/合并。判定维持：**人类审批材料尚未具备，暂不审签 / 阶段 2 未验收 暂扣**；前置锁红（15 MATCH / 8 MISMATCH）；S9 已定未通过；32 形态部分通过/未验证；§10.1 八项未关闭（第 4 项草案侧已备、实现与登记待人类裁定；T4 为确认单仍需人类签批）。

## 16. 十三轮行号再勘误（reviewer 复核指出、lead 亲测复验；18:45–19:00 实落 18:47–18:56，以各件 mtime 为准）

- 触发：reviewer 在十二轮回信后复核指出——十二轮把行号「修正」为 L185/L293/L505/L506/L534 并自称「实测确认」，但 reviewer 逐行实测（十二轮版 PACK）发现：所称 G2/G3/H3 行号实际落在表分隔/表头/其他行；**L293=GATE-STATUS L323 条（不是 lock.py 缺陷）**；仅 L185=治理工具缺陷为真。lead 十三轮复验确认 reviewer 对：**十二轮该映射与「实测确认」为不实（我侧新引入，实质不实）**。
- 根因：PACK 每次增删行都会漂移绝对行号（本轮新增条目后行号又整体移位）——以绝对行号互相引用本身不可靠，故不再写任何活行号。
- 修复（一律改为**按 §10.5 门/节引用**，不再写绝对行号）：
  - T1 依据 → PACK §10.5 §(1)/§(2)（8 文件归属 + 单 DECISION 封存 B 缺 assemble/formation、C 缺 timer/server、合并单 D 0 条）、H1；
  - T2 依据 → PACK §10.5 G2 门（R13/R17 out-of-scan、描述串）；
  - T3 依据 → PACK §10.5 G5 门（pending 非空 exit 2、`resolve_pending` 只认 approved）、H1(c)；
  - T4 依据 → PACK §10.5 G3 门（外部基线 `V2_BASELINE_LOCK`）。
  - PACK 第 17/18 条、§10.4 第 19 条、HTML 修正记录相应条目如实改写并保留更正记录（HTML 引用亦不写行号）；§14 同步行、§15 原错句保留并加更正（历史如实保留）。
- 新编号重跑：首次写 `raw/37-auditpage-render.txt`（p14；start 18:53:16 / end 18:53:54 / exit 0；2059 B / 39 行 / sha256 `f5d3e9133799b098fd3bbaaf6a58894539ef6c58f640724c6a1519d5b1b72bcb`；读数 BODY 26194 / TABLE 13 / H2 13 / pageerror 0 / 12 键 True），**但生成后又改时间窗措辞（19:00–19:30 → 实落 18:47–18:56），raw/37 与当前 HTML 不再对应，同轮重跑为 `raw/38-auditpage-render.txt`（start 18:55:17 / end 18:55:28 / exit 0；2059 B / 39 行 / sha256 `e7d52a3018ce6f51318b9bfd03650b4ebca97573da334a16f7316c073427c811`；读数 BODY 26426 / TABLE 13 / H2 13 / pageerror 0 / 12 键 True）；raw/37 作废并如实登记（审核侧不可独立回证其对应关系），保留 raw/25、raw/28–37 原件**；同次覆写 `shots/audit-page.png`：2179339 B / sha256 `b96b317b3fc393530d8b8f37345fac0cbde47b24c4fadb7ab17481cb369fa316`（18:55:24）。
- 十三轮后四单哈希（十三轮内实测，均**未登记、未实现、lock.py 未改**）：`T1-seal-multi-decision.md` **2523 B** / sha256 `b7a0b279a48e2f58cbf3af86a868857658d932c59a39242dad87886292dea235`；`T2-r13-r17-out-of-scan.md` **2451 B** / sha256 `20aa04b92fae98a7ae17fc551018d4b36d871e8c0555df5d8d0e6ddd5a10906c`；`T3-rejected-pending-handling.md` **2226 B** / sha256 `343bc69e5c141e8a2a70dbe88e4b3136ed423954871626a72cee02dde8bdefa6`；`T4-baseline-lock-enforcement.md` **3929 B** / sha256 `0170ff936d9751d0b345ddc03f8680f057270329b4c939a5788d11acd90fc350`。
- 十三轮后他件哈希（十三轮内实测）：`REVIEW-MATERIAL-PACK.md` **546 行 / 90334 B**，sha256 `c7f3de6ce7ad32b98309ccef37f4d4d1f071fae538c92e9b93508f034d21580f`（18:55:08）；`AUDIT-PAGE.html` **351 行 / 59476 B**，sha256 `8242b241d85ae7596b6bd9d46078ca6a4011a7eea7a941b852e1a6967b7f9c41`（18:55:05）；本文件自身 sha256 不写入自身，由清单/回信另行记录。
- 边界与状态：只改证据包文件（四单依据行 + PACK/HTML/REVSION 勘误）；**未改** DECISION / PENDING-APPROVALS.json / 锁 / `v2/tools/lock.py` / 冻结文件 / 引擎 / 审批状态；未重封、未提交/合并。判定维持：**人类审批材料尚未具备，暂不审签 / 阶段 2 未验收 暂扣**；前置锁红（15 MATCH / 8 MISMATCH）；S9 已定未通过；32 形态部分通过/未验证；§10.1 八项未关闭（第 4 项草案侧已备、实现与登记待人类裁定；T4 为确认单仍需人类签批）。

## 17. 十四轮引述残留同步（VERDICT-35 触发；19:00–19:20，实落以各件 mtime 为准）

- 触发：VERDICT-35（`v2/evidence/audit/VERDICT-35-revpack-thirteenth-revision-review.md`，72 行 / 12314 B / sha256 `ad187b43c8feb16a56f88a1576ab0d6c5c12ec4091162fa8760c98fd6206ef8a`）——判十三轮**通过（带低度记录）、无新不实**，十二轮「行号映射不实」已按护栏 ① 结清；新发现 2 项均为引述残留级：① 四单 L4 仍写十三轮窗「19:00–19:30」，与 PACK/REVSION/HTML 已改的实落窗不一致，且与四单自身 mtime 18:48:31 自相矛盾；② 四单对十二轮写裸窗「17:08–18:30」未标实落（实际至 18:31:07）。
- 落实：① 四单 L4 十三轮窗改为「18:45–19:00 实落 18:47–18:56」、十二轮窗改为「17:08–18:30 实落，以各件 mtime 为准」（T4 同改）；② HTML 副标题十二轮窗「预计窗」→「实落」，与 PACK/REVSION 一致；③ **删除 HTML raw 表中重复的 raw/36 行**（原有一行在 raw/35 后、一行在 raw/38 后，属我侧遗留，本轮如实记录）；④ PACK §0/§1/§6、§10.1 第 4 项注（补 VERDICT-35 + 十四轮）、§10.4 第 20 条新增；HTML 副标题/raw 行/修正记录/footer；本文件头部、§17。
- 新编号重跑（p14，同轮多次因正文改动而重跑，旧件均作废并保留在盘）：`raw/39`（start 19:06:07 / end 19:06:37 / exit 0；2059 B / 39 行 / `f06e574322f849bf624d46fd9124e2c6d959eca4b12d368122e81e86366370fd`）→ `raw/40`（19:07:18–19:07:25；2059 B / `4ba9779c9ac60fc306df92eb826e4e2df5244763fbb0ff6c5129f753c33c442c`）→ `raw/41`（19:08:21–19:08:28；2059 B / `d68ba9d83591e734ca073fcfcd7a28d3a328b30039b5221bf8e0f0c6653780d8`）→ `raw/42`（19:09:48–19:10:03；2059 B / `3814100baed2c72d47a9f25c9ad697d0171d365f6e5507f767d96f432edb0c0f`）→ `raw/43`（19:10:48–19:10:59；2059 B / `dcf7ef77a41183770fb47ab27ae802b795cb31c2062ab534fb569f0c5e0868fc`）→ **终版 `raw/44-auditpage-render.txt`（start 19:11:24 / end 19:11:40 / exit 0；2059 B / 39 行 / sha256 `52a840d14e4657bb0b48d09659b2aa025971892f5485ae4553786adf98c313a6`；读数 BODY 27782 / TABLE 13 / H2 13 / pageerror 0 / 12 键 True）**——raw/39–raw/43 同轮被依次取代，均如实登记，读数以 raw/44 为准；保留 raw/25、raw/28–43 原件。同次覆写 `shots/audit-page.png`：2295460 B / sha256 `8adb09a7a688f7c6c159629574467bf95d4f5cdd32bb0d604eacfdd3b9ef1f3f`（19:11:31）。
- 十四轮后四单哈希（实测，均**未登记、未实现、lock.py 未改**）：`T1-seal-multi-decision.md` **2576 B** / 30 行 / sha256 `34957e96292563f8a95e8d95b2522d132b98d25717590aaac98c7de03f8b12e7`；`T2-r13-r17-out-of-scan.md` **2504 B** / 31 行 / `336fd91343b0c8d0d9191e2d3b5e2e1b4d45e263396e070518a5e6695da1e83d`；`T3-rejected-pending-handling.md` **2279 B** / 30 行 / `7fc4158dc85ab2d70c8c82dc4dff52301ebb7965fa42a8b5eb07a9920748b7ff`；`T4-baseline-lock-enforcement.md` **3982 B** / 39 行 / `7aace79ec928cf05e155153ef61d89dda461f9ba1fb4206254299912cd15486b`（四单 mtime 均 19:04:29）。
- 十四轮后他件哈希（实测）：`REVIEW-MATERIAL-PACK.md` **554 行 / 94660 B**，sha256 `d7ba39041663f332e011a6545383082bfc5db60b93b25a2fd4ab1656082c5da7`（19:11:13）；`AUDIT-PAGE.html` **357 行 / 63107 B**，sha256 `f3c5a46a30984991e730768696293441518fd4883328a80a4236d9462837d29a`（19:11:13）；两件在 raw/44 渲染（19:11:24–19:11:40）前最后写入，渲染后未再改。本文件自身 sha256 不写入自身，由清单/回信另行记录。
- 边界与状态：只改证据包文件（四单 L4 窗 + PACK/HTML/REVSION）；**未改** DECISION / PENDING-APPROVALS.json / 锁 / `v2/tools/lock.py` / 冻结文件 / 引擎 / 审批状态；未重封、未提交/合并。判定维持：**人类审批材料尚未具备，暂不审签 / 阶段 2 未验收 暂扣**；前置锁红（15 MATCH / 8 MISMATCH）；S9 已定未通过；32 形态部分通过/未验证；§10.1 八项未关闭。

## 18. 十五轮维持态同步（VERDICT-36 触发；20:12–20:25 预计窗，实落以各件 mtime 为准）

- 核收：VERDICT-36（`v2/evidence/audit/VERDICT-36-revpack-fourteenth-revision-review.md`，**77 行 / 10118 B / sha256 `f135bcbcd2cbf822c9191a43d7fc17fd1083c8d63187d778ee142512c6e07d79`** / mtime 19:29:27）——十四轮**通过（带低度记录），无新不实**。
- 落实：① PACK §0 编制时刻末补十五轮；§10.1 第 4 项注补 VERDICT-36；§10.4 新增第 21 条（含判定、观察级记录、raw/39→44 取代链核验、如实披露、边界）；② 本文件头部 L4、本节；③ HTML 副标题、修正记录新增十五轮 li、footer VERDICT 列表补 36；④ **登记后重跑 p14**：`raw/45` 测的是未含 raw/45 行、页脚仍 raw/01–44 的 HTML（同轮被 raw/46 取代，如实登记）→ `raw/46` 为终版（含 raw/45/46 行、页脚 raw/01–46）；故 §1/§6 索引与 HTML footer 均改为 raw/01–46。
- 观察级记录（转抄 VERDICT-36）：十四轮时间窗措辞反复致 p14 页渲染连跑 6 次（raw/39→raw/44），与六/八/九轮同类「窗措辞/时刻反复」为复发；lead 已如实登记所有取代件并给根因。VERDICT-36 判定按九/十轮约定视为已被现有「实落以各件 mtime 为准」覆盖，不构成不实、不另立修订项。
- 十五轮后他件实测（终态，均在本轮追加后核测）：`REVIEW-MATERIAL-PACK.md` **558 行 / 96918 B**，sha256 `b943e5ad02f61d4c85197e4f92d773063586b376dda7cc878b1267cec88aa12e`；`AUDIT-PAGE.html` **360 行 / 65408 B**，sha256 `80a34b6f88276af690083e473f7de79f835d39eabf1fc1c4011a40d6565ca045`；**页渲染终版 `raw/46-auditpage-render.txt`**（start 2026-12-18 06:04:34 / end 06:04:51 / exit 0；2059 B / 39 行 / sha256 `d222cc2f2d5d44990d5bb8fcf69af024ce52b96cfb3afd570a5eb830928f238d`；读数 BODY 28887 / TABLE 13 / H2 13 / pageerror 0 / 12 文本键全 True）；中间件 `raw/45-auditpage-render.txt`（21:25:37–21:25:50；2059 B / 39 行 / sha256 `7284faadb78e49ac0b56447a5d24f3943e4bf1ff1f4b58434d4c9f9619defebe`；**同轮被 raw/46 取代**，读数以 raw/46 为准）；同次覆写 `shots/audit-page.png`：2376841 B / sha256 `3f22e3bd9e899a8ceaf4331227fbdc63d8db7f6340e9fa079e346d52a3def306`。本文件自身 sha256 不写入自身，由清单/回信另行记录。
- 边界与状态：只改证据包文档（PACK/HTML/REVSION 登记 VERDICT-36）；**未改** DECISION / PENDING-APPROVALS.json / 锁 / `v2/tools/lock.py` / 冻结文件 / 引擎 / 审批状态；未新编号重跑/未重封/未提交/合并。判定维持：**人类审批材料尚未具备，暂不审签 / 阶段 2 未验收 暂扣**；前置锁红（15 MATCH / 8 MISMATCH）；S9 已定未通过；32 形态部分通过/未验证；§10.1 八项未关闭（第 4 项草案侧已备、实现与登记待人类裁定；T4 为确认单仍需人类签批）。

## 19. 十六轮阻断项实质交付（VERDICT-38 触发；2026-12-18 07:00–12:05，实落以各件 mtime 为准）

- 依据：VERDICT-38（`v2/evidence/audit/VERDICT-38-revpack-blocker-progress-audit.md`，**6970 B / 59 行 / sha256 `b19690f7b04b746ffa1c881350cee95ee1c36cf9eacc38b8601869b389541e0e`** / mtime 06:50:04）依人类指令判证据包**阻断进度审计不通过（无实质进展）**：维护态协议被误作遮挡，要求第 1–6 项分别交付实现方侧可复核工件，**第 4 项（修复锁 + 实测零覆盖）硬性**；纯文档登记轮一律判不通过。
- 十六轮交付（详见 PACK §10.4 第 22 条，哈希/行数字段已实测入档）：
  1. 第 4 项（硬性）：`probes/p17` → `raw/47`，修复版锁工具 **`v2/tools/lock_fixed_staging.py`**（363 行 / 15307 B；out-of-scan 新工具，**未入锁、`v2/tools/lock.py` 未改、未重封、未登记审批单**），F1 逐文件归属 / F2 R13/R17 out-of-scan / F3 多 DECISION 并集封存 / F4 `V2_BASELINE_LOCK` fail-closed 全实现；内存仿真 S0 现状 exit 1（8 MISMATCH）→ 批 B+C + 口径修正 + 清 pending + 外部基线 → **exit 0（8/8 覆盖）**——p16 §10.5 S9 结论由真实现复现。
  2. 第 2 项：`probes/p18` → `raw/48`：5 个 B stale after + 4 个 C before 从不可达 blobs 逐位恢复（9/9 content sha256 与声明一致）+ 草案 `proposals/DECISION-B-rewrite-draft.md`（6653 B / 93 行）、`DECISION-C-rewrite-draft.md`（5808 B / 76 行，未登记）。
  3. 第 5 项：`probes/p19` → `raw/49`：全量测试 3 连跑 443 passed ×3（含 e2e 预算用例），raw/01 的 1 failed 属负载抖动。
  4. 第 3 项：`probes/p20` → `raw/50`：S9 旧断言逐字核验 + 提案 `proposals/S9-engine-change-A-B-options.md`（9048 B / 143 行，A/B 两案，未实现）。
  5. 第 1 项：`probes/p21` → `raw/51`：审批状态上卡沙盒原型（UI 与运行数据同源渲染可行）+ 提案 `proposals/approval-status-on-canvas.md`（7415 B / 131 行，未实现）。
  6. 第 6 项：`probes/p22` → `raw/52`（4393 B / 47 行）+ `proposals/item6-five-findings-frozen-scope.md`（7168 B / 68 行）：5 项既有发现逐项冻结域归属（F1 接线 / F5 路径 / F2 文档面 3 项实现方可自修；F3/F4 补单、F2 卡面改动 2 项需人类批准）+ 沙盒复测（4 红框 + 2 断流、内存接线消 2 断流，form_*=0，单 B 6/8、单 C 6/8、B∪C 8/8、live verify exit 1，18 条 FactorEvent 写入临时沙盒且仓库 mtime 前后零变化）。
- **如实披露**：p22 开发期两版（08:12、11:34）路径注入未生效，触碰被 `.gitignore:15` 忽略的运行输出 `v2/artifacts/factor_ma20.jsonl`（截断为空；非封存产物、未跟踪、无封存证据受损）；终版 raw/52（11:49–50）以 mtime 前后比对证明只读。
- §10.1 第 1–6 项各行已补十六轮证据；§10.5 补证第 4 条（结论升级为「路径存在且已工程化，唯需人类批准」）；§1（raw/01..68、probes p0..p24）；§6 raw 索引补 raw/47–52。同步：PACK §0/§6/§10.1/§10.4 第 22 条/§10.5、HTML 副标题/raw 表/修正记录/footer（raw/01–53）、本文件头部 + §19；**终版页渲染写 `raw/53-auditpage-render.txt`**（渲染后不回填读数，避免自指漂移）。
- 边界与状态：全部实 6 项交付均为**未登记草案/仿真/沙盒**，未代替任何人类批准；DECISION / PENDING-APPROVALS.json / 正式 `v2/tools/lock.py` / 锁 / 冻结文件 / 引擎 / body.yaml / 审批状态 **未改动**；新增仅 out-of-scan 工具 lock_fixed_staging.py 与包内探针/提案；未重封、未提交/合并。判定维持：**人类审批材料尚未具备，暂不审签 / 阶段 2 未验收 暂扣**；前置锁仍红（15 MATCH / 8 MISMATCH）；S9 已定未通过；32 形态部分通过/未验证；§10.1 八项未关闭。
- 边界与状态：全部实 6 项交付均为**未登记草案/仿真/沙盒**，未代替任何人类批准；DECISION / PENDING-APPROVALS.json / 正式 `v2/tools/lock.py` / 锁 / 冻结文件 / 引擎 / body.yaml / 审批状态 **未改动**；新增仅 out-of-scan 工具 lock_fixed_staging.py 与包内探针/提案；未重封、未提交/合并。判定维持：**人类审批材料尚未具备，暂不审签 / 阶段 2 未验收 暂扣**；前置锁仍红（15 MATCH / 8 MISMATCH）；S9 已定未通过；32 形态部分通过/未验证；§10.1 八项未关闭。

## §20 十七轮送审后补正（VERDICT-39；2026-12-18 13:25–13:55，实落以各件 mtime 为准）

VERDICT-39（v2/evidence/audit/VERDICT-39-revpack-sixteenth-round.md，10421 B / 93 行 / sha256 98a7fa99f5fa4c4cdeef3141de6961b15dec9dd318c3e749ec313224a13795e8 / mtime 13:45:14）判十六轮六项交付**通过（低度记录）**、第 4 项硬交付由 reviewer 独立复跑成立；同时把送审状态标为**「未清洁」**，指出三条须补——均属实，逐条解决：

1. **operators.py 归属（关键）**：git show HEAD:v2/resources/operators.py = **145 总行 / 121 非空 / 6387 B / sha256 65076889e7be79b7892c5634e914673b576d4e9d02a0bdd320c3de23a61a34d1 / 仅 4 函数**（tick_source/ma20/factor_sink/factory）；工作树版 = **1277 行 / 68029 B / sha256 36cfaff81d65e1ddc42e68b9fe30c4a61aa2cfc49d76c5435e837914c59eed36 / mtime 13:25:55**；git diff = **1133 insertions / 1 deletion**。其中本轮 F5 改动只有锚定块 L47–58（_REPO_ROOT + _anchor_out_path，11 行）+ factory 的 sdk.sink.factor_file 一行（即那 1 deletion）；**其余 1122 行是送审前已存在于工作树、从未提交的阶段 2 算子实现**（make_pool/make_timed_delay/make_drain/make_signal_source/make_exec/make_perf/make_delay/make_materializer/make_recorder/make_dashboard_view/make_dashboard_ledger），被 tests 引用（实际命中仅 `v2/tests/test_dashboard_view.py` 的 `from v2.resources import operators`；`runtime/spawn.py` 与 `cli/pipeline` 经核不引用 stage-2 算子，此前的 runtime/pipeline 声明不实，VERDICT-40 指正）；另诚实标注**归因证据强度有限**：1122 行「送审前已存在」仅有间接前置证据（stage2 tests mtime 早于 13:25 且引用 make_pool/make_delay/make_materializer/make_dashboard_view 等），**盘面无 F5 前逐字字节快照，不能逐字证明全部 1122 行**），非包外新开发线。性质：**out-of-scan 实现方自修**（不在 seal.lock.json 23 封存文件内；未触碰 8 冻结/引擎文件；补丁前后 lock.py status 均 8 MISMATCH 且文件清单逐项相同）。披露缺失属实，本条即补登记。

2. **补登记送审后工件**：p23（125 行 / 4653 B / sha256 8a98a3547da815857b0c9bd228573ae0aa2a0bde3a18b2414e36e930df699b05）→ raw/54（28 行 / 1652 B / sha256 62d58d473e4dff7e0a8e04f098413ab66f30908d1d361c8d2ac6539e8140b3d1 / exit 0，全部 PASS：cwd=v2 下 factory 解析落点=仓库根、无双前缀 v2/v2、绝对路径原样保留）；p24（97 行 / 3750 B / sha256 66f0e330e1bea2d56e83cc72b327e9cf9e87671360efd0615c4e104c630dbbf9）→ raw/55（36 行 / 1356 B / sha256 eb9805b3d9fe87d0d3d331e222eb747f78ad9dcacc541600464ae088676a3e18 / exit 0：cli check/verify 均 ok=true、锁仍 8 MISMATCH、operators.py 不在封存集）；raw/56（49 行 / 3031 B / sha256 96315dae2db0ee1dc184b0fcb07e6dfc4635721ae2c6a65519c80c9f0427cdea / exit 1，442 passed + 1 failed 预算用例 102.27ms 负载抖动）与对照 raw/57（14 行 / 823 B / sha256 fa758a7c127913bc2270df4b34264899fd7d1e93013df7efa0eb154116636be6 / **exit 0，443 passed / 245.49s**）：再证预算用例为负载抖动而非锚定改动回归。

3. **并发触碰如实披露**：v2/artifacts/factor_ma20.jsonl 是 .gitignore:15（v2/artifacts/*.jsonl）声明的运行期输出、git 不跟踪；13:29–13:46 由本人 pytest（含与审核侧进程并发）反复写入，现 0 B / sha256 e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 / mtime 13:46:21。它不影响 raw/52 只读性结论（其证明窗口是自身 11:49–50 mtime 比对）；但审核窗口内的并发写在送审时未申报、属披露缺失，此处补记。v2/v2/artifacts/factor_ma20.jsonl（既存 untracked 异常路径）p23 只读检查未新建未删除。

4. **边界与状态**：本条未改锁 / locks/decisions/*.json / PENDING-APPROVALS.json / 正式 v2/tools/lock.py / 8 冻结文件 / 引擎 / 审批状态；未重封、未提交、未合并；HEAD 仍 84d8786d6f71187d2a5e7789d5ea62717f2774e0 未变。判定维持：人类审批材料尚未具备、暂不审签；阶段 2 未验收、暂扣；前置锁红（8 MISMATCH）；S9 未通过；32 形态部分通过/未验证；§10.1 八项未关闭。已交 reviewer 复核本条补正边界是否干净。

5. **终版渲染链**：登记落盘后依次渲染 raw/58（BODY 32658）→ raw/59（32831）→ raw/60（32999）→ **raw/61（BODY 33132 / TABLE 13 / H2 13 / pageerror 0，exit 0）为终版**；58–60 为同轮加行/措辞修正前的中间渲染，均如实登记、依次被取代，读数以各原件为准；页脚与 §1 索引同步为 raw/01–60、probes p0–p24。页面在 raw/61 后不再改动，避免自指漂移。

## §21 十七轮补正之二（VERDICT-40 指正的三处数据错误；2026-12-18 14:27–14:50，实落以各件 mtime 为准）

VERDICT-40（`v2/evidence/audit/VERDICT-40-revpack-seventeenth-round.md`，122 行 / 8182 B / sha256 `844cd44c22a8d16a35ec074fbea9885c0491308b18eed2efbd39aa4f38f29846` / mtime 14:25:53）判**受保护边界通过**（p24 重跑 exit 0；cli check/verify 绿；lock.py status 仍 exit 1、8 MISMATCH 清单逐项相同；operators.py 不在 23 封存集；raw/54–61 实测值一致；HEAD/审批/冻结/今日提交边界未变），但判**十七轮登记仍不干净、暂不通过**。三条**均属实，已改正**：

1. **HEAD 版 operators.py 实测值错误**：我登记为 121 行 / sha256 `b5203858…`；独立复测真值为 **145 总行 / 121 非空 / 6387 B / sha256 `65076889e7be79b7892c5634e914673b576d4e9d02a0bdd320c3de23a61a34d1`**（按 `git show` 原始字节流计算；此前 6535 B / `b520…` 是 `Out-File` 转码后再算的误值），`b520…` 在仓库/包内**无任何命中**。121 只能解释为**非空行数**。已按真值改正，三件同口径。

2. **REVSION 的 raw/57 sha 被控制字符破坏**：实际字节 `0c 61 37 35 38…`（显示为 `\fa758…`），`0x0c`（form-feed）顶掉 `fa758…` 首字母 `f`；同源损坏还有 `0x0b`（vertical tab，顶掉 `v2/…` 的 `v`，5 处）与 `0x08`（backspace，1 处），**共 7 处坏字节**。已逐字节清除还原（三件控制字符计数现均 **0**）；PACK 原本正确，故此前三件不同步，现 raw/54–57 的行数/大小/sha256 全部同口径。

3. **归属与引用声明过宽**：此前称 1122 行「被 tests、runtime/spawn.py、pipeline 引用」不实——实测仅 `v2/tests/test_dashboard_view.py`（`from v2.resources import operators`、调用 `make_dashboard_view()`/`factory`）引用；`runtime/spawn.py` 与 `cli/pipeline` **均无** stage-2 算子调用。已收窄为「被测试引用」。

4. **归因证据强度有限（诚实标注）**：1122 行「送审前已存在」目前**只有间接前置证据**（stage2 tests mtime 早于 13:25 且引用 make_pool/make_delay/make_materializer/make_dashboard_view 等），**盘面无 F5 改动前逐字字节快照，不能逐字证明全部 1122 行**。本条不宣称逐字证明。

**边界与状态**：未改锁 / `locks/decisions/*.json` / `PENDING-APPROVALS.json` / 正式 `v2/tools/lock.py` / 8 冻结文件 / 引擎 / 审批状态；未重封、未提交、未合并；HEAD 仍 `84d8786d…`。判定维持：人类审批材料尚未具备、暂不审签；阶段 2 未验收、暂扣；前置锁红；S9 未通过；32 形态部分通过/未验证；§10.1 八项未关闭。终版渲染重跑为 raw/66（raw/62–raw/65 同轮中间渲染），后并入 VERDICT-42「阶段 2 不通过」记录再渲染为 raw/67 **终版**（BODY 36052 / 13 / 13 / pageerror 0 / exit 0，以 raw/67 原件为准）。

## §22 审查口径切换 + 阶段 2 实质裁决（VERDICT-42；2026-12-18 16:20；不通过/未验收/暂扣）

reviewer 自纠：42 轮起不再以「材料包字节/sha/自洽」为验收判据，改对照设计文档/规范硬门禁复核实现符合性（ST2 `docs/deepseek_txt_20261211_dccfef.txt` + `v2/docs/2-约束总表.md` 128 条）。VERDICT-42（`v2/evidence/audit/VERDICT-42-stage2-spec-gate.md`，124 行 / 10030 B / sha `45805ed05211beaa254c2d57623438465ba5a5723de490f0e777c7fb95c82e9c`）总裁决：**阶段 2 不通过**；并纠正 VERDICT-41「边界干净通过」仅覆盖材料自洽、不构成 ST2 通过。lead 对每项独立复核均一致：

1. **15 语义全过 → 不满足**：语义矩阵实测 **S9 背压 强=0 弱=0（0 命中）**，违 v22 E7。
2. **6 统一体全部由元统一体生成 → 不满足**：14 body 无 `tick_source`/`factor_calc`（等价映射 4/6）；`pipeline.py` L44 固定 10 键、L53 硬编码署名，生成链非 meta.self 运行时事实。
3. **引擎零改动 → 不满足**：`seal.lock.json` 登记 `engine/timer.py` sha=`8fdc706a…` vs 磁盘 `86ea90e3…` **不等**；`git status` `M`（staged、未提交、无 DECISION 记录）；锁红 8 MISMATCH。
4. **元统一体 diff=0 → 未证明**（S9→spawn/cli 连锁未闭合）；**T2-8 手写 vs 生成字节一致 → 未实施**（且写手写对照会违 A5/E3/P7/R2/R3，待人类裁决）。
5. **算子层门禁失效**：operators.py 损坏时 cli check 仍 ok:true（U15 未实现）。

**lead 承接（诚实）**：以上为**真实实现级缺口**，非材料问题。修复路径分成两类——① 实现/治理欠账（修治理工具 changed_files 裁剪、实现 U15、S9 认证测试、六项重跑），可由 lead 实现方推进；② **人类裁决项**（S9 方向、ST2 命名是否接受等价物、T2-8 手写对照是否放行、人类审批 A/B/C、引擎 timer.py 改动去留、重封锁），lead 不越权自决。**本轮不虚报已通过、不声称缺项已修复**；待人类指示按前置序列 (0→1→2→3→4→5) 推进。

**边界**：未改锁 / decisions / PENDING-APPROVALS / 正式 lock.py；未重封未提交；HEAD 仍 `84d8786d…`。判定维持：阶段 2 未验收/暂扣；前置锁红；S9 未通过；32 形态部分/未验证；人类审批未具备；§10.1 八项未关闭。据此并入 VERDICT-42 记录并同步 footer 至 raw/01–67 后，终版渲染为 **raw/68**（BODY 36052 / 13 / 13 / pageerror 0 / exit 0 / 39 行 / 2059 B / sha `26f1ea56ccdef2aef476409c082b9b44b9905cf9d8915f4b0dad2ec60deda132`；raw/67 同轮被取代）。
