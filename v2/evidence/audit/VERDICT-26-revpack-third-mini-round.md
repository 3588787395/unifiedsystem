# VERDICT-26 · 第三小轮复核（PACK §10.4 归因更正 + 两处名笔误，只读）

- 审核员：reviewer（固定独立审核员，非作者）
- 时刻：2026-12-17 02:12–02:2x (+08:00)
- 对象：`v2/evidence/revpack-20261216/` 第三小轮 diff：`REVIEW-MATERIAL-PACK.md`（454 行 / 62410 B，sha256 `e11525d5489ed37010c84afa1ad49b94b9f43358d52875569e19a59f2652efd9`，02:14:45）、`REVSION-24.md`（97 行 / 14669 B，sha256 `ceb81aa08b85dbbcbd2282d8d130a2e94db78a81f0825077e97f4148fc5d539c`，02:15:38）；`AUDIT-PAGE.html` 未再改（307 行 / 40298 B / `0133e512fa4df10a55d050e61c39a42c29dfc6a0135e52cbb2d76de95de6bac5`，01:31:44）
- 性质：只读复核。新增审计探针 1 个：`v2/evidence/audit/tmp/tmp_r31_third_round_check.py`（哈希/行数/mtime 快照、§10.4 第 8 条全文、raw/26 关键词反查、REVSION-24 §6 关键行）。

## 一、裁定（结论）

**第三小轮通过：归因更正准确、无新不实；三文件哈希全部对上；材料完备判定与既有裁决维持不变。**

## 二、归因更正复核（准确）

1. **原句确属归因不实**：本审反查 `raw/26-git-all-objects-search.txt` 全文——**不含「5142」也不含「1140」**（tmp_r31 实测 mentions=False/False）。raw/26（p15）只打印 `commits_in_history=86 / reachable_objects=4002 / batch_all_objects_exit=0 bytes=104922222 / all_blobs_hashed=3550 missing=0 odd_headers=0`。原 §10.4 第 8 条把「全对象库 5142 对象（可达 4002 + 不可达 1140）」归给 raw/26，与 raw/26 实际输出不符——lead 自查属实，更正有据。
2. **5142/1140 的真实来源**：系本审 r56 探针 `tmp_r30a_gitblob_sha256.py` 的枚举值（`objects_listed=5142`；5142−4002=1140 不可达对象），载于 VERDICT-24 §三/§3.1。更正后的口径注（PACK L449）如实写明「系 VERDICT-24 §三/§3.1 本审独立探针 tmp_r30a 的枚举值，不归给 raw/26」——**准确**。
3. **更正后正文与 raw/26 逐字段一致**：PACK L449 现文「可达对象 4002、全对象库 blobs 3550（含不可达 198、missing=0、odd_headers=0）」——四个数值/两个标志全部可在 raw/26 原文复得；5 个命中 blobs 的 oid 前缀与大小（2300255a 10627 / a05b65a6 17610 / 44ef40f3 2466 / f53ceaf8 13543 / b6a69271 1305）与本审 r56 独立结果逐项一致；阳控句一致；timer 反证句不在第 8 条（在第 3 条 L444，未动，仍正确）。
4. 本审确认：此归因瑕疵**不涉事实本身**（5142/3550/198 等数值全部真实），只涉出处标注；更正后无新不实。

## 三、REVSION-24 第三小轮改动复核

- §5 清单 PACK 项更新为「454 行 / **62410 B** / `e11525d5…`（二轮复核时 62170 B / `503c163c…`；一轮末 444 行 / 55925 B / `b53b223d…`）」（L79）——三个历史值均与本审存档快照一致。
- 全文不再含「AUIDIT」（tmp_r31 实测 contains=False）——L50 笔误已改正。
- 新增 §6（L91–97）：VERDICT-25 裁定摘录（文件名/大小/时刻/sha256/裁定文字）与本审原文一致；归因更正描述准确；第三小轮哈希与本审实测一致；我方三条次要记录被如实标注为「不阻断，未改」（p11 docstring 笔误——其打开路径正确；§5 排在 §4 前为排版小疵；raw/25 头 command exe 写法已注）——两处系 VERDICT-25 明示「不改亦可」项，**不改可接受**。

## 四、哈希与只读边界

- 三文件 sha256 与 lead 所报**逐位一致**：PACK `e11525d5489ed370…`（454 行 / 62410 B）、HTML `0133e512fa4df10a…`（未再改）、REVSION-24 `ceb81aa08b85dbbc…`（97 行 / 14669 B）。
- 其余未再改（哈希/时刻比对）：raw/25 `a8dfb2b3…`、raw/26 `8f1beea5…`、p14 `2fef1264…`、p15 `e662809e…`、shot `46209fbf…`。
- 全仓 mtime 扫描（02:00 后、排除 revpack 与 `.git`）：仅本审自己的 `VERDICT-25` 与 `tmp_r31`——lead 本轮未触碰包外任何文件。
- DECISION-A/B/C、PENDING-APPROVALS.json、seal.lock.json mtime 未变（12-13 14:36:05 / 12-15 00:37:59 / 12-16 03:20:02 / 12-16 02:27:39 / 12-13 15:05:32）；HEAD=84d8786 未变。

## 五、裁决（维持，不变）

- **材料完备判定：仍未达到「可提交人类决策的材料完备」**（§10.1 八项阻断缺项未关闭，多项须人类裁定）。
- **阶段 2：未验收 / 暂扣；阶段 1 前置锁：红（15 MATCH / 8 MISMATCH）；S9：已定未通过；32 形态表：部分通过 / 未验证；人类审批材料：尚未具备，暂不审签；不签任何 DECISION。**
- 本审不修改任何实现/配置/锁/审批 JSON。

## 六、审阅边界与披露

- 新增审计探针：`v2/evidence/audit/tmp/tmp_r31_third_round_check.py`（只读：哈希/行数/mtime、PACK L444/449 全文、raw/26「5142/1140」反查、REVSION-24 关键行）。
- 所读：PACK §10.4 相关行、REVSION-24 全文（97 行）、raw/26 全文、五锁/审批文件 mtime、全仓 mtime 扫描。
- 未运行 p9；未改任何实现/配置/锁/审批 JSON。

*（VERDICT-26 完）*
