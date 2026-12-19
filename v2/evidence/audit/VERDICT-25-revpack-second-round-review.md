# VERDICT-25 · 二轮只读修订复核（对 VERDICT-24 §三 更正的回传）

- 审核员：reviewer（固定独立审核员，非作者）
- 时刻：2026-12-17 01:32–02:0x (+08:00)
- 对象：`v2/evidence/revpack-20261216/` 二轮修订后全包：`REVIEW-MATERIAL-PACK.md`（454 行 / 62170 B，sha256 `503c163cb199fd9ba4b88a94487c62ad502c62ff0cb98db98d68515ea6c97a99`，01:31:42）、`AUDIT-PAGE.html`（307 行 / 40298 B，sha256 `0133e512fa4df10a55d050e61c39a42c29dfc6a0135e52cbb2d76de95de6bac5`，01:31:44）、`REVSION-24.md`（89 行 / 12812 B，sha256 `0b1943814e49ff97d0f42b7c57b741e2cfbebeb3371233ae29b699457209dd2b`，01:31:59）、`raw/25`（1967 B，01:31:38 重跑）、`raw/26`（1976 B，01:24:01）、`probes/p15`（4714 B，新增）、`probes/p14`（1917 B，未变，sha16 `2fef12642ee0a9ff`）、`shots/audit-page.png`（1510589 B，01:31:27）
- 性质：只读复核。本轮未新增审计探针（复用 r56 已披露的 `tmp_r30a/30b/30c`）；另重跑 lead 的只读检查 `p11_html_check.py`（exit 0）。

## 一、裁定（结论）

**VERDICT-24 §三 指出的不实口径已全部消除；未发现残留「不存在/不在 git 历史」类不实措辞；无索引遗漏。二轮更正通过。**

- 材料完备判定**维持不变：未达到「可提交人类决策的材料完备」**（§10.1 八项阻断缺项未关闭，其中多项须人类裁定——本包自身无法关闭）；
- 裁决其余不变：阶段 2 未验收/暂扣；阶段 1 前置锁红（15 MATCH / 8 MISMATCH）；S9 已定未通过；32 形态部分通过/未验证；人类审批材料尚未具备，暂不审签；
- 本审不签任何 DECISION。

## 二、逐项复核结果（全部本审复得，非采信 lead 陈述）

### 2.1 raw/26（p15）与 VERDICT-24 §三 事实逐项一致

p15 用 `git cat-file --batch-all-objects --batch --buffer` 枚举**全对象库**（含不可达），与 r56 本审独立探针 `tmp_r30a/30b/30c` 的结果**逐位一致**：

| 项 | p15/raw/26 | 本审 tmp_r30a/30b/30c（r56） | 判定 |
|---|---|---|---|
| 可达对象 | 4002 | 4002 | 一致 |
| 全库 blobs | 3550（missing 0，odd_headers 0，104922222 B，exit 0） | 3550（missing 0） | 一致 |
| 不可达 blobs | 198 | 198（总不可达对象 1140） | 一致 |
| canvas | `2300255a32c6…` 10627 B reachable=False 无提交 | 同 | 一致 |
| meta_body | `a05b65a6fb05…` 17610 B reachable=False | 同 | 一致 |
| index.html | `44ef40f3bee2…` 2466 B reachable=False | 同 | 一致 |
| terminal.js | `f53ceaf8f814…` 13543 B reachable=False | 同 | 一致 |
| term.display body | `b6a692710bf6…` 1305 B reachable=False | 同 | 一致 |
| 阳控 core | oid `d3396222318c…` reachable=True sha256 `02c3231e3b15…` found=True | 同 | 一致 |
| timer before 前缀 `7a597ec8b6c1` | 3550 blobs（含不可达）0 命中 | 同 | 一致（该条反证成立、保留正确） |

5 个命中 blobs 的 sha256 与 DECISION-B 声明 after 逐位一致、可 `git cat-file <oid>` 复取（本审 r56 已逐条单取复算）；`git log --all --find-object` 均无提交引用。**stale 判定不变**（不在盘、非 HEAD、不在可达历史）；「可恢复」与「stale」两个事实并存，包内口径正确分开表述。

### 2.2 措辞更正：全包扫描无残留不实

本审以正则（`不在 git 历史|不在任何历史|git 中均不存在|NOT-IN-HISTORY|均不存在|历史版本中不存在…`）扫描三份材料，结果：

- **PACK**：无残留不实。原 12 处问题位置全部改写并核验：
  - L157（B after 比对）、L161（B 回退缺陷：改为「不在盘、非 HEAD，但仍存在于对象库不可达（dangling）blobs…不是『不存在的版本』（oid 见 §10.2/§10.3）」）、L170（C 声明 after：NOT-IN-REACHABLE + raw/26 5/5 命中）、L175（C 回退缺陷：同口径 + 交人类裁定）、L265（§6 raw/24 行注明「raw 内标签 NOT-IN-HISTORY，口径应为 NOT-IN-REACHABLE」）、L267（新增 raw/26 行）、L378（§10.1 行 2）、L392（§10.2 新增「stale 值的可恢复性」段：5 oid+大小+阳控+timer 0 命中+口径句）、L404/405/407/408/409/412（B 表 6 行判定列补 oid 前缀）、L419/420/422/423（C 表 4 行同）、L436/437/438（§10.3 B/C/备注）、L444/448/449（§10.4 二轮更正条 3/8 及新增 7/9）。
  - L146（A 回退方案缺陷）保留「Git 中找不到改前版本」——**口径准确**：该句明确限定「raw/12 只证父提交无该文件、基线/HEAD 已是 after；DECISION 也未给 before 哈希可检索，raw/24 仅检索了 B 的 stale 值与 timer 的 before 前缀，不含 A」。A 确无 before 哈希可检索（本审全库检索也无从检 A），措辞与事实相符，不属不实。
- **AUDIT-PAGE.html**：L41 副标题二轮时刻、L117/119（C 行）、L175/176/177（raw 24/25/26 行）、L185（决策表 C 行）、L198（未具备行 2）、L209（可恢复性段）、L218–223/226/232/233/235/236（before/after 表判定列）、L284–286（回退建议 B/C/备注）、L294–296（修正记录）全部同步；p11 字节级检查 exit 0（`tabel`=0、mangled=0、`<table>`=12、DOCTYPE/utf-8 在）。
- **REVSION-24.md**：L27（二轮更正并入）、L49（raw/24 行改「可达」）、L61（口径备注）、§5（L63–83：触发、复得、5 oid、阳控、timer 0 命中、措辞更正说明、他件 sha256 清单——与本审快照逐项一致）。L54–59 保留 raw/24 原始 `[NOT-IN-HISTORY]` 行属**逐字引用原文**并附口径备注，合规。
- **raw/24 原文件未改**（保留原标签 + 全包注解口径）——处理正确，历史记录不应重写。

### 2.3 索引与时刻

- §1 目录树：`raw/01..26`、`probes/p0..p15, rvpk_runcmd.py, shot_revpack*.py`、`shots/*.png`（L33–40）；复核命令块补 p12/p13/p14/p15（L44–55）。**无索引遗漏**（VERDICT-24 §四 1 关闭）。
- L5 三段时刻：编制 22:17–22:45 / 一轮 00:45–00:47 / 二轮 01:23–01:35；HTML L41 与 REVSION-24 L4 同步。
- raw/25（1967 B）为 p14 重跑：title 正确、BODY 17437 字、TABLE 12、H2 12、pageerror 0、12 文本键全 True；截屏重跑字节略异（1510589 B），包内按「约 1.5 MB；重跑 PNG 字节略异」如实标注。

### 2.4 只读边界核验

- DECISION-A/B/C JSON、PENDING-APPROVALS.json、seal.lock.json mtime 均未变（12-13 14:36:05 / 12-15 00:37:59 / 12-16 03:20:02 / 12-16 02:27:39 / 12-13 15:05:32）。
- `git rev-parse HEAD` = `84d8786d6f71187d2a5e7789d5ea62717f2774e0`（未变）。
- 全仓 mtime 扫描（00:40 后、排除 revpack 与 `.git`）：仅本审自己的 `tmp_r30a/30b/30c` 与 `VERDICT-24` —— lead 二轮未触碰包外任何文件。
- `v2/evidence/revpack-20261016/`（lead 误建的临时探针目录）已不存在；该删除已在 PACK §10.4 第 9 条披露，属证据目录内 lead 自建误件，不涉实现，**接受**。
- p11（页面完整性字节检查，只读）本审重跑 exit 0，HTML sha256 与 lead 所报一致。

## 三、次要记录（不阻断，不要求必改）

1. **lead 本轮消息中的文件名笔误**：消息称「实际文件名 AUIDIT-PAGE.html」——**盘上实际文件名为 `AUDIT-PAGE.html`（正确）**，sha256 与所报一致。该笔误源自 `p11_html_check.py` 的 docstring（第 1 行写「AUIDIT-PAGE.html」，而其实际打开路径 L8 是正确的 `AUDIT-PAGE.html`）。包内所有引用均为正确拼写，**无包缺陷**；如顺手可改 p11 docstring（探针文件，非包体），不改亦可。
2. `REVSION-24.md` 章节顺序为 §5 在 §4 前（L63 先于 L85）——排版小疵，不影响内容。
3. raw/25 头 `command` 为 `D:\Python\python.exe -X utf8 …`，其余 raw 多为 `python -X utf8 …`：口径注记即可，无碍。

## 四、裁决（维持，不变）

- **阶段 2：未验收 / 暂扣。**
- **阶段 1 前置锁：红**（15 MATCH / 8 MISMATCH）。
- **S9：已定未通过（技术缺口）**。
- **32 形态表：部分通过 / 未验证**（2 处标签不符）。
- **人类审批材料：尚未具备，暂不审签**；本包**仍未达到「可提交人类决策的材料完备」**（§10.1 八项未关闭）。二轮更正使包内不再有不实陈述，但**更正不等于关闭**——八项缺项仍需人类裁定/实现方补证。
- 本审不签任何 DECISION；不修改任何实现/配置/锁/审批 JSON。

## 五、审阅边界与披露

- 本轮**未新增**审计探针；复用 r56 已披露的 `tmp_r30a_gitblob_sha256.py`、`tmp_r30b_stale_blob_detail.py`、`tmp_r30c_control_and_recover.py`（均在 `v2/evidence/audit/tmp/`）。
- 另重跑 lead 的只读检查 `probes/p11_html_check.py`（exit 0）。
- 所读材料：PACK 全文（454 行）、AUDIT-PAGE.html 关键行、REVSION-24 全文（89 行）、raw/25、raw/26、p15 源码、p11 源码、三 DECISION JSON（mtime 核验）、全仓 mtime 扫描。
- 未运行 p9（会写 `factor_ma20.jsonl`）；未改任何实现/配置/锁/审批 JSON。

*（VERDICT-25 完）*
