# VERDICT-27 · revpack 四轮只读补证（前置锁转绿处理路径）复核

- 审阅人：reviewer（固定独立审核员）
- 审阅时刻：2026-12-17 10:05（+08:00）
- 对象：`v2/evidence/revpack-20261216/` 四轮修订状态（lead 报送：新增 §10.5「前置锁转绿处理路径」、p16、raw/27；并自查勘误 raw/25 BODY 17437→17456）
- 审核依据：本文所引包内文件原文 + `v2/tools/lock.py` 源码 + 我自跑只读探针；不采信任何陈述
- lead 所问：①复核本轮新增内容与全包一致性；②是否有新不实/漏项

## 一、对象快照（我实测，2026-12-17 09:5x–10:0x）

| 文件（`v2/evidence/revpack-20261216/` 下） | 字节 | 行 | sha256 | mtime |
|---|---|---|---|---|
| `REVIEW-MATERIAL-PACK.md` | 73463 | 525 | `3ee6dc904c5a3d763d92ee288b1211cb68281672f4536c3c9a2344ca640dadde` | 08:13:51 |
| `AUDIT-PAGE.html` | 46849 | 331 | `4ecf2a3597a0872c885ccadbbc2e6f44b08fd6ea303641d78aa155d7edc8971f` | 08:13:51 |
| `REVSION-24.md` | 19548 | 116 | `29bc62f2419abbe718a0c5a244ada96467ca32a4dc549e1ab9c1ed1776d239a6` | 08:14:22 |
| `probes/p16_lock_green_path.py` | 11471 | 292 | `9b5f5723d1f4451362c0acc40fc4cb589326e1acc15c47fc4cf2b3c08ca9d095` | 08:10:21 |
| `raw/27-lock-green-path.txt` | 17186 | 253 | `f65101f8e8896093d0b90d989523197b7aa3512b29f3b3f8b8ad1cc46e73e43d` | 08:10:27（exit 0；start=end 08:10:27） |
| `raw/25-auditpage-render.txt` | 2059 | — | `ce040d79f7f80cec022858dfb33db2466cb06e0614510fd8d130d8f50c56783a` | 08:14:14（exit 0） |
| `shots/audit-page.png` | 1737152 | — | `bea893999f1d25f0b35edaacb965026032a60449ad5378d5b09251deea25e5d6` | 08:14:03 |

- 未变：`DECISION-A/B/C`、`PENDING-APPROVALS.json`、`seal.lock.json`、`v2/tools/lock.py`、`v2/engine/timer.py`、`v2/meta/canvas.py` 的 mtime 仍为 12-13 / 12-15 / 12-16 原值；HEAD `84d8786d6f71187d2a5e7789d5ea62717f2774e0`。
- 全 `v2/` 树 652 个文件扫描：无 08:20 之后改动（四轮交付后，包 / 实现 / 锁 / 审批单均未再动）。
- 包内新增/变更与 lead 报送一致；`probes/` 目录现实为 p0–p16（无 p17）。

## 二、四轮新增内容逐项复核

### 2.1 8 MISMATCH 逐文件 B/C 归属（PACK §10.5 L462–471 / raw/27 L14–33、L42–86）
我直读 raw/27 核对：8 文件 lock/disk 值、三单 cover/decl、B/C 六值与 PACK 表逐格相同：
- `engine/timer.py`：B cover=T decl=86ea90e31522 MATCH；C cover=F（只归 B）
- `meta/assemble.py`：C decl=6810843a9952 MATCH；B cover=F（只归 C）
- `meta/canvas.py`：B decl=66ac06592063 MISMATCH / C e5cb2da08906 MATCH
- `meta/meta_body.py`：B decl=72c7cb3e4e28 MISMATCH / C 5c3a876c239d MATCH
- `seal/formation.py`：C decl=069722481b6f MATCH；B cover=F（只归 C）
- `terminal/server.py`：B decl=938b72bb17ee MATCH；C cover=F（只归 B）
- `terminal/static/index.html`：B decl=3199146d7e01 MISMATCH / C 9fac866abc49 MATCH
- `terminal/static/terminal.js`：B decl=5cfd5af1a948 MISMATCH / C 111d7f9b1eb5 MATCH
- 汇总（raw L83–86）：A 覆盖 0/8；B 6/8（缺 assemble、formation）；C 6/8（缺 timer、server）；B∪C=8/8；B∩C=4 —— 与 PACK L473 一致。✓
- 三单 status=pending、approvers=[]、changed_files=1/9/12（raw L38–40）✓

### 2.2 `check_decision_covers` 单 DECISION 封存判据（raw/27 L91–97）
- A→1 条：未授权 8 文件；B→1 条：未授权 `meta/assemble.py, seal/formation.py`；C→1 条：未授权 `engine/timer.py, terminal/server.py`；假设合并单 D（8 文件 after=盘）→0 条 —— 与 PACK L478–481 逐字相符 ✓
- 「该函数遇未授权即早退」：`lock.py` L234–237 `unauthorized` 非空即 `return problems`（在内容哈希循环之前）✓；「只批 B」时 B 的 4 个 stale after 才显形为 4 条（S7）与 raw 相符 ✓
- 「`seal` 只收一个 `--decision`」：与 `seal()` 签名一致（L412–427）✓

### 2.3 6 道闸门 G0–G5（PACK L484–493）
逐条对 `v2/tools/lock.py` 行号：verify diff L256–260 ✓；R13/R17 approved-file 检查 L291–303 ✓；`baseline_lock` fail-closed L340–353 ✓；`check_lock_delta` L378–391 ✓；pending→2 L317–319 与 `resolve_pending` 需 approved L153–163 ✓；`seal()`→`check_decision_covers` L412–427 ✓（G0–G5 共 6 道，与表列 6 行一致）。
闸门实测值：§4 环境读数 `V2_BASELINE_LOCK = None`、`verify() exit=1 问题 8 条`、pending 3（raw L102–116）；`check_lock_delta`：无批 8、只批 B 6、只批 C 2、B+C 0、A+B+C 0（raw L126–146）✓

### 2.4 S0–S11 内存模拟（PACK L497–510）
直对 raw/27 L149–252：S0 1/8；S1 1/1；S2 1/8；S3 1/7（3 out-of-scan + 4 stale）；S4 1/6；S5 1/9；S6 1/9；S7 1/4；S8 1/2；S9 0/0；S10 0/0；S11 2/1（pending A）—— 12 行 exit / 条数与说明全部相符 ✓
- S7–S11「假设口径修正」已在 raw（L122–123、L244 等）、PACK L512、HTML L225 明标「假设性 / 不是已实现/已批准方案」✓；S9/S10「0 条」仅在此假设下成立，PACK 未把它读作现状可通 ✓
- S11 pending A 未清 → exit 2：与 `verify()` pending 分支（L317–319）一致 ✓

### 2.5 处理路径 H1/H2/H3（PACK L514–521）
- 明标「供人类裁定；本轮未执行任何一步」；H1 审批/裁定三单；H2 批准或重写 B/C 或另立合并单 D；H3 治理工具修正各独立单（a–d）——均属**建议**，未自称已批准/已实现 ✓
- 本轮边界（L521）：未改锁、未改审批单、未改工具、未重封；明确「不关闭 §10.1 第 4 项」、完备判定以 VERDICT-26 为准 ✓（与 §一 未变项快照一致）

### 2.6 p16 只读性（源码级）
- 无 `open(`/`.write`/`.unlink`/`.rename`/`.mkdir`/`subprocess`；os 读取仅 `os.environ.get`；`importlib` 只读加载 `v2/tools/lock.py`。
- 进程内 monkeypatch（`diff_against_lock`、`_decisions`、`_load_pending`、`LOCK` Fake、`baseline_lock`、`decision_files`）全部在 `finally` 调用 `restore()` 复原（L193–215、225–234）。
- 运行后 mtime 快照无变化（见 §一）；raw/27 尾行「未写任何文件」自述与我快照一致。
- 临时 p17 已删（probes 目录无 p17；PACK §10.4 item 10、REVSION §7 均已披露）。

### 2.7 全包一致性（四轮同步项）
- PACK：L5 编制时刻含「四轮只读补证 08:10（raw/27，p16，§10.5）」；L37–38 目录 `raw/01..27`、`probes/p0..p16`；L55 命令块含 p16；L267 raw/25 行（20744 / 13 / 13 + 勘误）；L269 raw/27 行；L285 未决事项指 §10.5；L356 §8 已补举证含 §10.5；L382 §10.1 第 4 行；L450 item 7 勘误；L453 item 10 ✓
- HTML：L41 副标题；L176 raw/25 行；L178 raw/27 行；L201 §10.1 行 4；L208–228 新节（表 / 覆盖 / 闸门 / S / H / 边界）；L318、L322 修正记录；L327 页脚 `raw/01–27 · probes/p0–p16` —— 全部在 ✓。p11 我对现 HTML 自跑：46849 B / `4ecf2a35…` / `table-tag-open 13` / `tabel 0` / DOCTYPE 1，字节级检查无异常。
- REVSION-24：§7 L99–116 载四轮全录 ✓（含 p16/raw/27 哈希、§10.5 摘要、H、勘误、raw/25 重跑值、文件清单）。
- 全包 grep：无 `AUIDIT` 误写残留；`5142/1140` 归因保持正确（PACK 仅 §10.4 第 8 条提及并注为 `tmp_r30a`；REVSION §6 L94 同）✓；raw/25 现件读数 20744 / 13 / 13 / pageerror 0 / 12 键 True 与 PACK/HTML 一致 ✓

## 三、新发现（全部低度，不改变既有判定）

1. **漏同步（低度）**：`REVSION-24.md` §3 L50（四轮未改的历史清单行）仍写 raw/25「1967 B … **BODY 17437 字**；H2 12 / TABLE 12 …」，与 §7 L110「当时 raw/25 实际为 BODY 17456 … 已更正」相抵，却未加脚注。按 lead 自己的口径该行亦为误值，应在此行补注（或说明其属未改历史记录）。
2. **字疵（低度）**：`AUDIT-PAGE.html` L178（raw 索引 27 行标题）写「p16 **锁定转绿**处理路径」——应为「**前置锁转绿**处理路径」（PACK L269 正确；「锁定转绿」可读为歧义）。
3. **措辞（低度）**：PACK L267 与 HTML L176 的勘误句把「H2/TABLE 写为 12/12」与 BODY 17437 并列为「笔误」；但 12/12 当时与现在均为真（lead 自述亦为「当时 … 12/12」），宜只列 BODY。
4. **同步不全（无碍）**：p17 临时探针删除已披露于 PACK §10.4 item 10 与 REVSION §7；HTML 修正记录第 10 条未提（HTML 无涉事实问题）。
5. **自查勘误 `17437 → 17456` 在审核侧不可独立核验**：旧 raw/25（1967 B，`a8dfb2b33a846adb6335a2c34a9021494619d2b6da0070fdc7ac7c24c384ed3e`，见 REVSION-24 §5 L81 历史值）已被本轮同名覆盖（现 2059 B / `ce040d79…`），旧文本不在任何我读到的位置，故「当时 raw/25 实为 17456」我无法回证。该数只属页面渲染度量（`len(inner_text("body"))`），不涉系统事实与任何判定，**不认定为不实**，只作记录。建议：今后重跑 raw 输出改用新编号（保留旧件）——本轮 raw/25 的同名覆盖即例，否则「自查勘误」在审核侧即断链。

## 四、对 lead 两问的作答

- **问 ①「复核本轮新增内容与全包一致性」**：新增内容（§10.5 / p16 / raw/27 / HTML 新节 / REVSION §7 / 各索引同步）逐项自核通过，**无新不实**；全包一致性有一处漏同步（§三 1：REVSION L50 旧 17437 未注），另有低度字疵 / 措辞各一处（§三 2、3）。**四轮新增：通过（带低度记录）**。
- **问 ②「是否有新不实/漏项」**：**无新不实**；漏项 = REVSION-24 §3 L50 勘误未同步（低度，不阻断）；HTML 修正记录未提 p17 删除（无碍，披露已在 PACK/REVSION 在案）。
- 性质重申：§10.5 处理路径 H1/H2/H3 是**建议**，我不读作批准、不读作已实现；§10.1 第 4 项（前置锁转绿）**仍未关闭**；本轮不关闭任何项。

## 五、维持判定（逐条，均未变）

- 阶段 2：**未验收 / 暂扣**
- 阶段 1 前置锁：**红**（15 MATCH / 8 MISMATCH；`verify()` exit 1）
- S9：**已定、未通过**（技术缺口）
- 32 形态表：**部分通过 / 未验证**
- 人类审批材料：**尚未具备 / 暂不审签**；**未达到「可提交人类决策的材料完备」**（§10.1 八项未关闭，其中第 4 项本轮只补实现方建议，仍未关闭）
- 既有 VERDICT-20…26 结论不因本轮改变；本轮不签任何 DECISION。

## 六、审核员披露

- 本轮新增只读探针：`v2/evidence/audit/tmp/tmp_r32_round4_snapshot.py`（2692 B，12-17 08:16:15，只读快照 + 摘要）。
- 我在 57 轮 `VERDICT-25` §2.3 写的「BODY 17437 字」与 REVSION-24 §3 L50 同值同语序；本轮无法回证 57 轮是否直读过 raw/25 原件（旧件已覆盖）——如实自记，避免以包内记录充当「实测」。
- 本轮只读；未改任何实现代码、配置、锁、审批单；新增文件仅本 VERDICT-27（及上列 tmp 探针）。
