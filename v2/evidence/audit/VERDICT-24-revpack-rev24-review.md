# VERDICT-24 · 复核 `v2/evidence/revpack-20261216/` 只读修订-24

- 审核员：reviewer（固定独立审核员，非作者）
- 时刻：2026-12-17 00:51–01:5x (+08:00)
- 对象：`REVIEW-MATERIAL-PACK.md`（←444 行 / 55925 B，sha256 `b53b223d5f57564d34dbd231372648b35675d96c646f175b719c33913ce561b0`，00:49:29）、`AUDIT-PAGE.html`（35626 B，sha16 `81192cd68937605d`，00:49:29）、`REVSION-24.md`（65 行 / 7601 B，00:49:54）、`raw/23`、`raw/24`、`raw/25`、`probes/p12`、`p13`、`p14`、`shots/audit-page.png`
- 性质：只读复核。未改任何实现/配置/锁/审批 JSON。新增审计探针 3 个（见 §七）。
- 本审回答 lead 两封消息（修订-24 回传 + raw/25 补充）。

## 一、裁定（结论）

**修订-24 对 VERDICT-23 §三 的 4 项修正、§五 的修包要求均已落实并经本审复得；但修订-24 自身带出一处实质性不实（raw/24 结论），须先改。**

- 材料完备判定**维持：未达到「可提交人类决策的材料完备」**——因包内 §10.1 的 8 项阻断缺项**未关闭**（其中多项须人类裁定，本包不能自关），**不是**因本包写作质量；
- 本轮**复核结论**：修订-24 可判「**基本落实，一处新不实须改**」——不是验收/不是签认；
- 裁决维持不变：阶段 2 未验收/暂扣；阶段 1 前置锁红（15 MATCH / 8 MISMATCH）；S9 已定未通过；32 形态部分通过/未验证；人类审批材料尚未具备，暂不审签。

## 二、本轮各点复得（与 lead 所述一致）

| # | lead 所述 | 本审复得 | 判定 |
|---|---|---|---|
| 1 | §3.2「3 项一致」→「4 项一致」 | PACK L151：4 项一致；L153 逐个列 4 项 | 落实 |
| 2 | 交叉引用 → §5（④）、§8 | PACK L177「见 §5（④）」；L25「§8」；L349 指 §10.1 | 落实 |
| 3 | 编制时刻 22:17–22:45 | PACK L5 已改（含修订段 00:45–00:47） | 落实 |
| 4 | 新增 §10.1 未具备清单总表 | PACK L365–380，8 行 + 归属/证据/关闭条件，逐项对应 VERDICT-23 §四 1–8 | 落实 |
| 5 | 新增 §7.1 待裁逐条表 | PACK L299–339；本审与 DECISION JSON 逐条比对：A `process_violation` 3 条（原文吻合）、B `deviations_disclosed` 5 条（原文要点吻合）、C `deviations_disclosed` 5 条（要点吻合，C-d1 'observe' 拼写与 JSON 一致） | 落实 |
| 6 | 新增 §10.2 A/B/C 实测 before/after 表 | PACK L382–421；表首注明「非 DECISION 原文；原文 stale/缺失」；本审对 raw/13 L40–58/L60–73 抽查：canvas 锁 9b7eca…/盘 e5cb…/dec_after 66ac…、timer 锁 8fdc…/盘 86ea…/dec_before 7a59…、cli/spawn/term.display 均对 | 落实 |
| 7 | 新增 §10.3 回退建议（不改 JSON/锁） | PACK L423–430，含共同前提与 A/B/C 三段 | 落实（但措辞须按 §三 改） |
| 8 | §0/§8 绝对句 | PACK L27、L346 各有一句「…8 项阻断缺项未全部关闭前，不得提交人类决策；本包不构成完备材料」 | 落实 |
| 9 | 自查更正 14 body.yaml 的 HEAD 计数：**9 份 NO_HEAD / 5 份有旧 HEAD** | 本审直接数 raw/13 L60–73：NO_HEAD = dashboard_view、delay_feedback、delta.gen、exec.order、factor.perf、materializer、materializer.record、signal_pool、src.signal（9）；有旧 HEAD = calc.ma20、meta.self、sink.factor、src.bars、term.display（5） | **lead 正确**；同时**撤回**本审 VERDICT-23 §四 2 的「12 份 NO_HEAD」误数（沿用了旧包文本；以 9/5 为准） |
| 10 | 只读、未改审批状态/锁/冻结/引擎 | 三 DECISION JSON + PENDING-APPROVALS.json + seal.lock.json 的 mtime 全早于 00:45（A 12-13 14:36:05；B 12-15 00:37:59；C 12-16 03:20:02；PENDING 12-16 02:27:39；锁 12-13 15:05:32）；HEAD=84d8786 | 落实 |
| 11 | raw/23 如实保留失败尝试 | raw/23：exit 1，stderr「fatal: not enough memory…」；无结论 | 如实 |
| 12 | 新增 raw/25 + p14 + shot | raw/25 存在（1948 B，exit 0，00:51:12–00:51:40，标题/H2 12/TABLE 12/pageerror 0/文本键全 True）；p14 存在；`shots/audit-page.png` 存在（1352874 B，00:51:33）；HTML sha16 与 lead 给一致 | 存在且可读 |

## 三、本轮新发现：raw/24 的结论**不实**（阻断性，须改）

### 3.1 事实

lead 修订-24 与 PACK 多处称 5 个 B「stale after」值（= C 的 4 个 before 值 + term.display body）**「均不在任何历史版本中 / 不在盘上/git 中均不存在 / NOT-IN-HISTORY」**。

本审独立枚举 **整个 git 对象库**（不只可达对象）并逐个 blobs 算 sha256：

- `git cat-file --batch-all-objects --batch --buffer`：**objects_listed = 5142，blobs_hashed = 3550，missing = 0**（104,922,222 B 流，exit 0）；
- 其中可达（`git rev-list --objects --all`，= p13 枚举口径）：**4002 对象 / 3352 blobs**（与 raw/24 的 4002/3352 相同）；全部对象较可达多 **1140 对象 / 198 blobs**；
- **5 个 stale after 的完整 sha256 全部命中**（在不可达/dangling 的 blobs 里，各命中 1 个）：
  | 文件 | 命中 blobs oid | 大小 | sha256（= DECISION-B 声明值） |
  |---|---|---|---|
  | `meta/canvas.py` | `2300255a32c6d60d9daa855ce4cd3af2878ca410` | 10627 B | `66ac0659206301cf…` |
  | `meta/meta_body.py` | `a05b65a6fb0583fc2ccad42ff304cf329c529f08` | 17610 B | `72c7cb3e4e281277…` |
  | `terminal/static/index.html` | `44ef40f3bee271673ad5a1ea1c070d7922d0d004` | 2466 B | `3199146d7e0151fc…` |
  | `terminal/static/terminal.js` | `f53ceaf8f814c10443fe48f943f74ad0067e42fa` | 13543 B | `5cfd5af1a948e048…` |
  | `config/bodies/term.display/body.yaml` | `b6a692710bf60388a60345ff4f25e68988af968f` | 1305 B | `2c4419b142962b06…` |
- 单个复取：对每个 oid 逐条 `git cat-file --batch` 取回内容，**sha256 完整 64 位与 DECISION-B 声明值逐位相等**；
- 可达性：5 个 oid 均 `reachable_by_revlist_all=False`，`git log --all --find-object=<oid>` out 空（exit 0）→ 均无提交引用（dangling）；
- 阳控：`HEAD:v2/core/protocol.py` → oid `d3396222318c6aa6bb98e10062868fe202c7d5d3`，sha256=`02c3231e3b15…`，reachable=True → 本审哈希管线成立；
- 反证（lead 对的那一条）：**timer 的声明 before 前缀 `7a597ec8b6c1` 在 3550 个 blobs（含不可达）中 0 命中** → 该前缀确不在对象库中（比 raw/24 更强的结论，仍成立）。

### 3.2 结论与影响

- p13/raw/24 **只检索了可达对象**（`git rev-list --all` 的 4002 对象），遗漏了对象库中的 1140 个不可达对象；其 `NOT-IN-HISTORY` 标签应改为「**NOT-IN-REACHABLE**（不在任何可达提交）」，不能读作「git 中不存在」。
- 因此 **5 个 stale after 是「仍然存在、可恢复」的版本**（blob 仍在库中、可 `git cat-file <oid>` 取出）——不是「不存在的版本」。这与以下表述冲突，须逐处修改：
  - PACK L157（「会得到不存在的旧版本」）、L166（「均不在任何历史版本中」）、L171（「按字还原会得到不存在的版本」）；
  - PACK L372（§10.1 行 2「不在 git 历史 raw/24」）；
  - PACK L396、L397、L399、L400、L404（§10.2 各行「不在 git 历史 raw/24」）；
  - PACK L428、L429、L430（§10.3「不在盘/git 历史」「已无可用旧版本」）；
  - PACK L436（§10.4）；
  - `AUDIT-PAGE.html` 对应处（L119、L175、L183、L196、L215、L223、L290 等凡「git 历史/0 命中/NOT-IN-HISTORY」处）；
  - `REVSION-24.md` L27、L49–57（以及 raw/24 自身的标签，可在不重写 raw 的前提下于 PACK/HTML 说明「标签口径=可达；不可达 blobs 另有 5 个命中」）。
- 修正后口径应为：「不在任何可达提交/可达对象中（rev-list --all 4002）；但仍存在于 git 对象库作为不可达 blobs（5 个 oid 如上，可 `git cat-file <oid>` 取回，sha256 与 B 声明 after 一致）」；回退建议处：是否以这 5 个 blobs 为回退目标，改由人类裁定（**stale 仍成立**——它们不在盘、不是 HEAD；只是「可恢复」而不是「不存在」）。
- 该错误不改变 8 MISMATCH、锁红、审批状态、阶段 2 未验收等任一条既有裁决。

## 四、次要缺漏（建议本轮一并补）

1. PACK 目录/索引未含 `raw/25`、`probes/p14`、`shots/audit-page.png`：L37「raw/01..24」、L38「probes/p0..p13」、§6 raw 索引（到 24 行止）。lead 已说明是补充批（未改已报字节），请在下一版 PACK/HTML 里补上三行，并在 PACK L42–51 的「复核命令」块加上 `p12/p13/p14`。
2. PACK §10.2 表首说「12-hex 截断口径」——表中「实测 before/after」列是 12-hex；建议同时给 14 份 body.yaml 的盘值（列在 L416）保持 12-hex 口径一致（已一致，无需改）。仅提示口径不混。
3. raw/24 头内 `command` 写 `python -X utf8 …` 而 raw/25 写 `D:\Python\python.exe -X utf8 …`：不影响结论，如求统一可注一句。

## 五、给 lead 的修正要求（只读可做）

1. 按 §三 逐处改「不在 git/历史」类措辞（PACK 12 处左右 + HTML 对应 + REVSION-24 3 处），并把 5 个 blobs oid 与「不可达但可恢复」写入 §10.2/§10.3；timer before 前缀 0 命中保留（成立）。
2. 在 §3.2/§3.3/§10.2/§10.3 用「不可达 blobs（dangling）仍在对象库」统一口径，不要再用「不存在」。
3. 补 raw/25、p14、audit-page.png 到 PACK §1/§6 与 HTML 索引；复核命令块加 p12/p13/p14。
4. 上述改完后回传 diff 即可；**8 项阻断缺项仍须人类裁定/实现方补证，材料完备判定不变**。

## 六、裁决（维持，不变）

- **阶段 2：未验收 / 暂扣。**
- **阶段 1 前置锁：红**（15 MATCH / 8 MISMATCH，`lock.py status/verify` exit 1）。
- **S9：已定未通过（技术缺口）**。
- **32 形态表：部分通过 / 未验证**（2 处标签不符）。
- **人类审批材料：尚未具备，暂不审签**；本修订包**未达到「可提交人类决策的材料完备」**（§10.1 8 项未关）。
- 本审不签任何 DECISION；修订-24 的修正不改变任何既有裁决。

## 七、审阅边界与披露

- 本轮新增审计探针（只读，均在本目录 `v2/evidence/audit/tmp/` 下）：
  - `tmp_r30a_gitblob_sha256.py` —— 全对象库（5142 对象 / 3550 blobs）逐一 sha256，含 5 个 B after、timer before 前缀、阳控 core/protocol；
  - `tmp_r30b_stale_blob_detail.py` —— 命中 blobs 的 oid/大小/前 160 字节/`log --all --find-object` 可达性；
  - `tmp_r30c_control_and_recover.py` —— 逐 oid 单条 `git cat-file --batch` 复取并复算 sha256；阳控可达性。
- 还读：PACK、HTML、REVSION-24、raw/13、raw/23、raw/24、raw/25、probes p12/p13/p14、三 DECISION JSON、锁/审批 mtime；`vision` 看 `shots/audit-page.png`（整页截图可读；仅作辅助，不作证据）。
- 未运行 p9（会写 `factor_ma20.jsonl`）；未改任何实现/配置/锁/审批 JSON。
- 参考快照：PACK 444 行/55925 B；HTML 35626 B；REVSION-24 65 行/7601 B；三 DECISION JSON/PENDING/锁 mtime 均早于 00:45；HEAD=84d8786。

*（VERDICT-24 完）*
