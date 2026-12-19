# 统一体系统 v2 · 阶段 2 人类审批前置材料包

- 编制：lead（实现方，不是审批人）
- 工作目录：`F:\Downloads\allsystem\unifiedsystem`
- 编制时刻：2026-12-16 22:17–22:45 (+08:00)（最早 raw start 22:17:39，raw/02）；一轮只读修订：2026-12-17 00:45–00:47（raw/24，对应 VERDICT-23 复核）；二轮只读修订：2026-12-17 01:23–01:35（raw/26，对应 VERDICT-24 复核）；第三小轮只读修订：2026-12-17 02:10–02:16（REVSION-24 §6，对应 VERDICT-25/26）；四轮只读补证：2026-12-17 08:10（raw/27，p16，§10.5 锁转绿处理路径；VERDICT-27 复核通过/带低度记录）；五轮低度修订：2026-12-17 10:00–10:15（VERDICT-27 §三 1–4，raw/28；VERDICT-28 通过/带低度记录）；六轮低度修订：2026-12-17 10:24（实落 10:23:59–10:24:28；VERDICT-28 §三 1–4，raw/29；VERDICT-29 通过/带低度记录）；七轮低度修订：2026-12-17 10:31–10:33（实落 10:31:44–10:32:55；VERDICT-29 §三 1–3，raw/31；VERDICT-30 通过/带低度记录）；八轮低度修订：2026-12-17 11:41–11:54（实落 11:41:02–11:54:06；VERDICT-30 §三 1–2，raw/32；VERDICT-31 通过/带低度记录）；九轮低度修订：2026-12-17 12:47–13:00（预计窗；VERDICT-31 §三 1，raw/33；VERDICT-32 通过/带低度记录）；十轮维持态同步：2026-12-17 13:19–13:35（预计窗；VERDICT-32 + 维持态协议，raw/34；VERDICT-33 十轮通过/无新发现，协议背书 + 四护栏）；十一轮：2026-12-17 14:13–14:30（预计窗；VERDICT-33 回信观察 + 治理工具四单提案草案 proposals/T1–T4，raw/35）；十二轮：2026-12-17 17:08–18:30（实落，以各件 mtime 为准；VERDICT-34 触发护栏 ① 勘误修订，raw/36）；十三轮：2026-12-17 18:45–19:00（实落 18:47–18:56，以各件 mtime 为准；行号再勘误为按 §10.5 门/节引用，raw/38；raw/37 因时间窗措辞修正被同轮重跑取代，如实登记）；十四轮：2026-12-17 19:00–19:20（实落以各件 mtime 为准；四单 L4 时间窗同步 + HTML 重复 raw/36 行删除，raw/44；VERDICT-35 十三轮通过/带低度记录；raw/39–raw/43 因正文多次修正被同轮依次取代，如实登记）；十五轮维持态同步：2026-12-17 20:12–20:25（预计窗；VERDICT-36 十四轮通过/带低度记录，无新不实；登记 VERDICT-36 后 p14 重跑 raw/45（中间件，同轮被取代）→ raw/46（终版））；十六轮 VERDICT-38 阻断项实质交付：2026-12-18 07:00–12:05（实落以各件 mtime 为准；六项阻断交付 raw/47–52、探针 p17–p22、提案 4 份、修复版锁工具 `v2/tools/lock_fixed_staging.py`；§10.1 第 1–6 项补证，raw/53 为本轮终版页渲染）
- 包目录：`v2/evidence/revpack-20261216/`
- HEAD：`84d8786d6f71187d2a5e7789d5ea62717f2774e0`（branch `main`；基线 `c0d6374`）
- 本包性质：**只读证据 + 材料整理**。未改冻结文件、未改引擎、未改审批状态、未重封、未提交/合并。
- **状态：人类审批材料尚未具备，暂不审签。**（不是“等待人类决定”。）
- **阶段 2 结论：未验收 / 暂扣。** 不得据此包宣称阶段 2 已验收。
- 本包编制遵守 Turn-73：人类签署事项（DECISION-A/B/C、冻结层改动、S9 是否允许改引擎、文档偏离）与实现方必须先行完成的举证事项（同步可视化、完整审核包、当前锁状态、变更哈希、32 形态证据、S9 反例证据）分开；本包是后者。

> **2026-12-18 成果展示重写（本文件阅读须知）**
> `AUDIT-PAGE.html` 已从「13 节自指元话术（讲本包自身如何修订、raw/几被谁取代）」重写为「7 节成果展示（讲系统是什么、真实规模、运行截图、已证明什么、还没成立什么、下一步做什么）」，体积 79,706 B → 12,151 B（−85%）。
> 因此本文件下方 raw 索引中记的「H2 13 / TABLE 13 / BODY 2xxxx 字」是**旧版结构的历史读数**，不再描述当前页面；当前页面读数以 `raw/70`、`raw/71` 为准（H2 7 / TABLE 5 / pageerror 0）。
> 本文件保留为**历史审计档案与证据索引**，不重写、不追溯修改既往轮次记录。要快速了解成果，直接看 `AUDIT-PAGE.html`，不必通读本文件。

---

## 0. 一句话状态

| 维度 | 当前实测 | 判定 |
|---|---|---|
| 阶段 1 前置锁（7 组 23 文件） | 15 MATCH / 8 MISMATCH；`lock.py status` 与 `verify` 均 exit 1 | **红** |
| 待批事件 | DECISION-A、B、C 三份 `status=pending, approvers=[]` | 未批准（实现者不得自批） |
| 全量测试 | exit 1：**1 failed, 442 passed**（255.67s）；唯一失败为耗时预算用例，单跑 3/3 通过 | 未达“全绿” |
| 32 形态表 | 32/32 编号、解码、合法位、formation 0 错；**2 处标签不符**（F00/F16） | 部分通过 / 未验证 |
| S9（背压） | 未修补引擎存在静默丢事件 + 计数器失明；拟修 A2 补丁会令引擎 332→428 行 | 未通过（技术缺口） |
| 实时画布 | 活（图元 308、帧哈希在变）；闸门/开关/协议表/异常/运行计数同源；**审批状态不在画布** | 部分具备 |
| 人类审批前置材料 | 本包补齐大部分；仍有本包 §8 列出的缺口/矛盾待人类裁定；**审阅 VERDICT-23 判：未达到「可提交人类决策的材料完备」** | **尚未具备，暂不审签** |

> **绝对句：本包在审阅 VERDICT-23 §四 的 8 项阻断缺项未全部关闭前，不得提交人类决策；本包不构成完备材料，暂不审签。**

---

## 1. 本包目录与复核入口

```
v2/evidence/revpack-20261216/
  REVIEW-MATERIAL-PACK.md       ← 本文件
  AUDIT-PAGE.html              ← 同一材料的可视化页面（只读、离线可开）
  raw/01..68-*.txt            ← 原始输出
  proposals/T1–T4-*.md        ← 治理工具独立单提案草案（十一轮新增；草案未登记，登记/实现待人类指令；十二轮勘误：T4 改为确认单；十三轮起依据按 §10.5 门/节引用，不写绝对行号；十四轮 L4 时间窗同步为实落窗）
  probes/p0..p24, rvpk_runcmd.py, shot_revpack*.py
  shots/*.png                 ← 本轮活画布截图 + 材料页整页截屏（audit-page.png）
```

复核命令（两条已经验证可重复运行）：

```
cd F:\Downloads\allsystem\unifiedsystem
$env:PYTHONPATH="."
python -X utf8 v2/evidence/revpack-20261216/probes/p4_hashes.py
python -X utf8 v2/evidence/revpack-20261216/probes/p6_forms.py
python -X utf8 v2/evidence/revpack-20261216/probes/p7_s9_counter.py
python -X utf8 v2/evidence/revpack-20261216/probes/p8_gate_text.py
python -X utf8 v2/evidence/revpack-20261216/probes/p12_git_stale_hashes.py
python -X utf8 v2/evidence/revpack-20261216/probes/p13_git_stale_hashes.py
python -X utf8 v2/evidence/revpack-20261216/probes/p14_auditpage_check.py
python -X utf8 v2/evidence/revpack-20261216/probes/p15_git_all_objects.py
python -X utf8 v2/evidence/revpack-20261216/probes/p16_lock_green_path.py
```

（每条 probe 都是只读的；它们经 `rvpk_runcmd.py` 重定向时会把头信息写进 raw 文件。）

---

## 2. ① 实时画布（同源：闸门、模块开关、异常状态、运行数据）

### 2.1 启动与“活”的证明

- 命令：`python -X utf8 v2/cli.py run --port 8791`（cwd=仓库根）
- 服务端打印（job pwsh-d342c719e5534434 输出）：
  `显示终端: http://127.0.0.1:8791/?ws=8792  (页面 :8791 / WebSocket :8792)`
- 浏览器（本地 `playwright`）三次进入页面：
  - raw/18 22:32:17–22:32:50：HUD `图元 308 · 相机 (0, 0) ×1.00 · 帧 614ca10e7eb3` → 3 秒后 `帧 285c73e71ba6`（**帧哈希变了**）；`控制台消息：0 条（无 pageerror）`
  - raw/19 22:34:12–22:35:00：HUD1 `图元 308 · 相机 (0, 0) ×1.00 · 帧 c8a86c84b06c` → 开/关面板后 HUD2 `… 帧 4d0795971c76`；`HUD 两次采样相同 = False`；`pageerror 数 = 0`
- 截图（真实像素，不是合成图）：
  - `shots/revpack-canvas-1.png`（首采样）
  - `shots/revpack-canvas-2.png`（3 秒后）
  - `shots/revpack-gate.png`（点击工具栏「闸门 / 开关」后画布覆盖层）
  - `shots/revpack-protocol.png`（点击「协议表 R1–R16 / 32 形态」后的右侧面板）
  - `shots/revpack-after-panels.png`（关面板后的画布）

### 2.2 闸门 / 模块开关：来自元统一体 RenderFrame 图元（不是静态图）

raw/20（`p8_gate_text.py`，22:36:36–39，exit 0）直接驱动元统一体 `ConfigChange`（与 `cli.py run` L128 投递方式一致），读 `meta.canvas.primitives` 与帧 ops：

- 帧 ops = 308；前缀统计：`bubble 3, card 252, gate 15, link 18, partical 18, progress 2`
- gate 图元 15 个：`gate.box` + 14 个 `gate.row.<id>`
- 逐体行文案（逐字）：
  `calc.ma20 F28 闸门过  M1● M2● M3● M4● M5● M6● M7● M8● M9● M10● M11●`
  其余 13 行同结构，形态号分别为：dashboard_view F28、delay_feedback F30、delta.gen F30、exec.order F28、factor.perf F28、materializer F28、materializer.record F24、meta.self F30、signal_pool F31、sink.factor F24、src.bars F30、src.signal F30、term.display F24；全部「闸门过」，M1–M11 均 `●`（当前 14 份 body.yaml 的 modules 块全开）。
- 现场可切换面板按钮（`index.html` `#btn-gate`），`terminal.js` L23 `showGate`、L61 过滤 `gate.` 前缀；点击前/后截图见管。
- 「同步」（变更即更新）的图元级证据（既有）：
  - `v2/tools` 外既有探针 `v2/evidence/audit/lead_viz_probe5.py`：破损配置（ui=None）→ 14 个 gate `update` op 逐体「闸门不过」；恢复 → 14 个 update 逐体「闸门过」；EvidenceUpdate/RuntimeSample 帧不发变更 op 但画布保有 15 个 gate 图元。
  - 测试 `v2/tests/test_gate_switch_viz.py`（5 项，已跑，在全量轮次中）；其主用例改词键并加渲染层回归断言（M2○ 必须出现、M2● 不得出现）。
- **局限（如实）**：
  1. 画布只读配置与帧，不提供写操作；本轮活页只展示了全开的现配置，动态改配置的画面只在 headless 探针与测试中验过，未在活页上改过配置。
  2. M1–M11 词键映射来自 `v2/meta/canvas.py` `MODULE_LABELS`；本轮只验了全开态，关闭态（○）以测试/探针为主。

### 2.3 协议表面板（DOM 面板，读帧下发之数据）

raw/19：点击 `#btn-protocol` 后 `#panel-body` 纯文本长度 742（逐字，raw/19 L11–77）：
- 标题 `协议表（R1–R16 · 32 形态）`
- R1 `id 全局唯一`；R7 `ui 不可为空`；R12 `产物哈希 == 重新生成哈希`；R13 `字段组合 ∈ 32 形态（F00/F16 非法）`；R16 `洪特规则（同层子体槽位不重叠）` … 共 16 条逐字在 raw/19；
- `32 形态`：F00 `无能力且无 children`、F01 `纯组织`、F02 `纯定时`、F03 `定时组`、F04 `纯源` … F13 `算子组` … F16 `无能力且无 children` … F31 `复合全能力`（逐字 32 行在 raw/19 L45–77）。
- 包含标记：`R1 True, R16 True, F00 True, F16 True, F31 True, 32 True`；`控制台消息 0`、`pageerror 数 = 0`。
- 注意面板里的 F00/F16 也是同一个占位文案「无能力且无 children」（与 §4 的标签不符一致）。

### 2.4 异常状态与运行数据（同一元统一体画布）

p9（raw/21，22:38:07–15，exit 0）在无头循环里重做 `cli.py run` 的同一投递序列：`ConfigChange` → `engine.tick()+deliver()` → 每 10 tick 发 `RuntimeSample` 与每体 `BodyObservation`（其中的 `anomaly` 用 `cli._anomaly_of` 计算）→ 读同一 `meta.canvas.primitives`：

- 运行：`ticks=171 elapsed=6.10s anomally_samples=90`
- `engine.counters`：`calc.ma20 {in:5,out:0}`、`dashboard_view {in:24,out:24}`、`signal_pool {in:32,out:23}`、`term.display {in:497,out:0}` 等 13 体真值；
- `timer.running`：7 个定时器（meta.self/autovalidate、delay_feedback/flush_delay、delta.gen/gen_delta、meta.self/autosave、src.bars/pull_bars、signal_pool/expire_scan、src.signal/emit_signal）；
- 画布 prims = 312：`broken 10, bubble 3, card 246, gate 15, link 18, partical 18, progress 2`
- **四处错误红框（逐字）**（`card.<id>.anomaly.box` + `.anomaly.text`，色 `#e74c3c`）：
  - `card.calc.ma20.anomaly.text` = `✖ 错误：in=5, out=0，已持续 4.8s（阈值 3s）`
  - `card.dashboard_view.anomaly.text` = `✖ 错误：已输出 24 条，但无订阅者: dashboard.frames`
  - `card.signal_pool.anomaly.text` = `✖ 错误：已输出 23 条，但无订阅者: pool.signals`
  - `card.sink.factor.anomaly.text` = `✖ 错误：配了 state，但运行期 state 为空`
- **两处断流标记**：`✖ 断流 dashboard.frames`、`✖ 断流 pool.signals`（红 `#e74c3c`）及对应 6 根虚线短杆
- 卡片运行计数与六件事状态（例）：`card.calc.ma20.counts = 'in 5  out 0'`；`card.src.bars.counts = 'in 27  out 5'`；`card.dashboard_view.counts = 'in 24  out 24'`；`card.signal_pool.counts = 'in 32  out 23'`；`card.term.display.counts = 'in 496  out 0'`；五张抽查卡的 `six.state` 均为 `已完成（六件事全过）`（来源：`v2/evidence/stage1/evidence.json`，由 `cli.py run` L118–123 装入）。
- 结论：闸门面板、32 形态协议表、异常红框、运行计数来自同一 `meta.canvas` / RenderFrame 来源（同一个元统一体 `fn`），不是第二数据通道。

### 2.5 审批状态 —— 画布上 **没有**

- raw/20 末尾：对全部 prim 文案搜索 6 个关键词，命中数全 0：
  `'审批':0, '批准':0, 'approv':0, 'appro':0, 'pending':0, '待签':0`
- `v2/terminal` 中唯一相关的是 `terminal.js` 的 `pendingDetailFor`（详情面板用，不是工程状态）；元统一体帧不生成审批图元。
- 要把「审批状态」放上画布，必然改冻结组文件（`meta/meta_body.py`、`meta/canvas.py`、`terminal/static/terminal.js` 等），而它们当前已处于 8 个 MISMATCH 之中；本轮**不得自行修改**（Turn-73），故如实列为材料缺口。

---

## 3. ② 三项 DECISION：变更文件、哈希、影响范围、回退方案

> 全量原始输出：`raw/13-decision-hashes.txt`（p4，22:30:08–10，exit 0，8081 B）。以下 hashes 为前 12 位，完整 64 位见 raw/13 与 DECISION JSON 本身。
> 三份均 `status=pending`、`approvers=[]`、`author=lead`；本包不改它们。
> 共同哈希口径：`sha256`（小写 16 进制）。

### 3.1 DECISION-A `v2/core/protocol.py` 32 形态编号位序修复

| 项 | 实测（raw/13、raw/12） |
|---|---|
| 变更文件 | 1 个：`v2/core/protocol.py`（磁盘 7970 B） |
| 声明 before | 文字描述（“原实现见 evidence 字段的 git-less 复算”），不是哈希 |
| 声明 after | `02c3231e3b15f571d4c5cd9b0b42a54a465807874a390e192d5fc3b319ee441b` |
| 磁盘 / 锁 / HEAD | `02c3231e3b15` / `02c3231e3b15` / `02c3231e3b15`（三者一致，seal IN） |
| 影响范围 | 32 形态编号位序：旧 `state=1,subscribe=2,produce=4,timer=8,children=16` → `FORM_BIT={children:1,timer:2,produce:4,subscribe:8,state:16}`；连带影响 `form_number/decode_bits/form_table()` 与所有形态号显示、R13 合法/非法位。引擎/运行时零改动。 |
| 回退方案（DECISION 原文） | “git revert <本变更提交>（v2/ 已于 c0d6374 入库，可回退）” |
| **回退方案缺陷（实测）** | raw/12（p5）：父提交 `6e10c0e5d0…` 下该文件不存在（exit 128）；`c0d6374`（基线）= HEAD = 磁盘 = `02c3231e…`，基线已含新位序。**Git 中找不到“改前”版本**（raw/12 只证父提交无该文件、基线/HEAD 已是 after；DECISION 也未给 before 哈希可检索，raw/24 仅检索了 B 的 stale 值与 timer 的 before 前缀，不含 A）；本 DECISION 也没有单独提交可 revert。→ 回退方案**不可照字执行**，需人类裁定（例如是否接受“以声明文字重赋旧顺序”或将回退定为“不回退/重写”）。 |
| 其他事实 | DECISION-A JSON 自带 `process_violation` 三条（未批先写、改后自封、曾另派 reviewer2）。 |

### 3.2 DECISION-B UI 强制可视化（六件事逐项上卡 + 详情 + 协议表 + 六条运行时异常）

| 项 | 实测（raw/13） |
|---|---|
| 变更文件 | 9 个：in-seal 6（`meta/canvas.py`、`meta/meta_body.py`、`terminal/server.py`、`terminal/static/index.html`、`terminal/static/terminal.js`、`engine/timer.py`）+ out-of-seal 3（`v2/cli.py`、`v2/runtime/spawn.py`、`config/bodies/term.display/body.yaml`） |
| 声明 before | 6 个 in-seal 有哈希（=HEAD/锁值；**timer 例外：声明 `7a597ec8b6c1` ≠ HEAD/锁 `8fdc706aec1a`**）；3 个 out-of-seal 为文字“(见 git diff 84d8786)” |
| 声明 after | 见下一行「after 比对」：**5 个 in/out 项与磁盘不一致（stale）**，4 项与磁盘一致 |
| 磁盘现状 | canvas `e5cb2da08906`、meta_body `5c3a876c239d`、server `938b72bb17ee`、index.html `9fac866abc49`、terminal.js `111d7f9b1eb5`、timer `86ea90e31522`、cli.py `c521657a96a3`、spawn.py `cca57182e03a`、term.display body `8da88a02da44` |
| after 比对 | 一致：server `938b72bb17ee`、timer `86ea90e31522`、cli.py `c521657a96a3`、spawn.py `cca57182e03a`。**不一致（stale）**：canvas 声明 `66ac06592063` vs 盘 `e5cb2da08906`；meta_body `72c7cb3e4e28` vs `5c3a876c239d`；index.html `3199146d7e01` vs `9fac866abc49`；terminal.js `5cfd5af1a948` vs `111d7f9b1eb5`；term.display body `2c4419b14296` vs `8da88a02da44`。 |
| 锁关系 | 6 个 in-seal 文件锁=HEAD（旧值）而磁盘为新值 → 构成 8 个 MISMATCH 中的 6 个（另 2 个：`meta/assemble.py`、`seal/formation.py` 属 DECISION-C）。 |
| 影响范围 | 元统一体画布：六格/色身/异常框/断流、详情面板、协议表；终端两个静态文件；`engine/timer.py` 只增 `stats()["running"]`；`cli.py` 六条异常判据与 `run` 循环；`spawn.py` 暴露 `BusinessInstance`；`term.display` 订阅。不改 I/O 语义。声明中“引擎 332 常数”在本轮 raw/07 测得 engine 332。 |
| 回退方案（原文） | “git revert 本变更提交” |
| 回退缺陷 | 与本 DECISION-C 共改同 4 个文件（canvas/meta_body/index/terminal.js），且都不是单独提交；实际回退需按两 DECISION 的 before 哈希还原交叉顺序（见 C 的处理），否则会回退到中间态（B 的旧 after = C 的 before：`66ac…`、`72c7…`、`3199…`、`5cfd…`）。另外 after 哈希已 stale：它们不在盘、非 HEAD，但**仍存在于 git 对象库的不可达（dangling）blobs**（raw/26：`git cat-file --batch-all-objects` 3550 blobs 全量 5/5 命中，reachable=False、无提交引用，可 `git cat-file <oid>` 取回且 sha256 与声明逐位一致）——若照其还原，得到的是“可恢复但非当前、不在可达历史”的内容，不是“不存在的版本”（oid 见 §10.2/§10.3）。 |
| 其他 | B 声明 `deviations_disclosed` 5 条（判据1 限定 produce 非空、判据2/6 加 3s 防抖、断流短杆为新增画法、删除自造第7条、判据5 读真实 C3）——属需人类裁定的文档偏离。 |

### 3.3 DECISION-C 模块开关 M1–M11 编译期消除 + S12 纯组织容器消除 + 闸门/开关同步可视化

| 项 | 实测（raw/13） |
|---|---|
| 变更文件 | 12 个条目：in-seal 6（`meta/assemble.py`、`meta/meta_body.py`、`meta/canvas.py`、`seal/formation.py`、`terminal/static/index.html`、`terminal/static/terminal.js`）+ 通配 14 份 `v2/config/bodies/*/body.yaml`（各增 modules 块；其中 **9 份无 HEAD 记录、5 份有旧 HEAD**——raw/13 L60–73）+ 3 份测试（`test_module_switch.py`、`test_compile_elimination.py`、`test_gate_switch_viz.py`）+ 描述项 `test_stage2_delay_feedback.py` + `evidence/stage2/GATE-STATUS.md` |
| 声明 before | assemble `5a04f3ce5c72`（=锁=HEAD）、formation `19ecfc8b0f25`（=锁=HEAD）；meta_body/canvas/index/terminal.js 的 before = **B 的 stale after**（`72c7…`、`66ac…`、`3199…`、`5cfd…`）；14 body.yaml 与 3 测试均无 before 哈希 |
| 声明 after | 7 个有声明：assemble `6810843a9952`、meta_body `5c3a876c239d`、canvas `e5cb2da08906`、formation `069722481b6f`、index.html `9fac866abc49`、terminal.js `111d7f9b1eb5`、test_gate_switch_viz `ef95f24f49d3` —— **7/7 与磁盘一致**；但 4 个 before 值（=B 的 stale after）均不在盘、不在任何可达提交/可达对象中（raw/24（p13）：86 提交、4002 个可达对象、3352 个可达 blobs，0 命中；但 raw/26（p15）枚举全对象库 3550 blobs 证明 5 个 stale after 仍作为**不可达 blobs** 存在（5/5 命中、reachable=False、无提交引用）——故 raw/24 的「NOT-IN-HISTORY」应读作 **NOT-IN-REACHABLE（不在可达对象）**，不是“不存在”；timer 声明 before 前缀 `7a597ec8b6c1` 在 3550 blobs（含不可达）中 0 命中、成立） |
| 磁盘 hash（glob 14 body.yaml） | calc.ma20 `416f0903ec23`、dashboard_view `988050321bbf`、delay_feedback `b3592c523a28`、delta.gen `75e694d1dc95`、exec.order `159c54e49007`、factor.perf `52412e523438`、materializer `86ae0bdb7d04`、materializer.record `da70d4f806b8`、meta.self `e70fb13b59a5`、signal_pool `1fd697b5785b`、sink.factor `f32d2904bf30`、src.bars `8d73ec1f9615`、src.signal `37fe747cd74b`、term.display `8da88a02da44` |
| 其他文件 | tests：test_module_switch `59e33963d335`、test_compile_elimination `46e7c6056172`、test_gate_switch_viz `ef95f24f49d3`；`evidence/stage2/GATE-STATUS.md` `2cb6e7f14567`（无 HEAD；out-of-seal） |
| 影响范围 | 配置面 modules 归一化/编译期消除、R17/R18 依赖校验、S12 容器提升、`_gate_rows`/`gate_panel_primitives` 同步闸门面板、`btn-gate` 按钮、14 份 body.yaml 加 modules 块、3 份新测试。声明“未改 engine，零改动”——本轮 raw/07 engine 332，与现盘一致。 |
| 回退方案（原文） | “git revert 本变更提交；对 6 个冻结组文件按 sha256_before 还原，并移除 14 份 body.yaml 的 modules 块与 3 份新增测试” |
| 回退缺陷 | 4 个 before 值（canvas/meta_body/index/terminal.js）为 stale 值，按字还原得到的是“不在盘、非 HEAD、但仍在对象库不可达 blobs 中可恢复”的旧内容（raw/26，oid 见 §10.2）→ **不在盘、非当前，不可照字执行**；但并非“不存在的版本”，是否以这 4 个 blobs 为回退目标由人类裁定；且没有单独提交可 revert。另 9 份 body.yaml 无任何版本记录（NO_HEAD），5 份有旧 HEAD；body.yaml 均无 DECISION 声明 before/after。 |
| 需裁定的文档偏离（C 自露 5 条） | ① oberseve/persist/control 在 v2 无对应 effect token，关闭为 no-op；② R17/R18 未写进 `core/protocol.py`（另立 DECISION 才能改）；③ `normalize_modules` 接受 `timers` 别名；④ S12 读三处 forward_only 标记；⑤ 闸门面板是增量帧同步图元。 |

### 3.4 DECISION 之外仍需人类签署的变更

- **DECISION-U15**：`v2/locks/decisions/DECISION-U15-gate-operator-layer.md` 仍是提案（未实现、untracked）。内容为 `cli.check` 操作层盲区；实现将触及 `v2/pipeline.py`、`v2/cli.py`、`v2/tests/test_gate_operator_layer.py`。**未实现，本包也不提修改。**
- **S9 引擎改动许可**：若批准 S9 路径 A2（见 §5（④）），需 ① 明确允许改 `engine/bus.py`/`engine/engine.py`（冻结层）与 `runtime/spawn.py`；② 新的 DECISION；③ 人类答复 A-1..A-5；④ 重封后重新审阅。**当前不修改**。
- **冻结层改动**（8 个 MISMATCH 文件）：在 A/B/C 未签前不得重封/不得把锁改绿；本包不改锁。
- **治理工具自身缺陷**（`tools/lock.py` 把 out-of-seal 文件计入/不算入、单 DECISION 封存等）——已有历史审查阅录，各需独立 DECISION；本包只记不修。十一轮起四单提案草案已备 `proposals/T1–T4`（未登记、未实现，登记与签批待人类）；十二轮经 VERDICT-34 勘误修订（T4 改为确认单，行号/措辞已对齐）。

---

## 4. ③ 32 形态逐项复核结果

证据：`raw/14-forms-32.txt`（p6_forms.py，22:26:44–45，exit 0，5698 B），对照文档 `docs/deepseek_txt_20261212_fd6d81.txt` L138–L169（文档 mtime 1797064233.88）。

- 文档解析出 32 行，编号 0..31 无缺；
- 实现 `FORM_BIT = {'children':1,'timer':2,'produce':4,'subscribe':8,'state':16}`；
- 逐行对表结果（30 合法行）：**form_number 错 0、decode_bits 错 0、合法位错 0、formation 结果错 0**：30 个合法形态逐个 `ok form=Fxx rules=[]`；F00、F16 两个非法形态均 `reject form=Fxx rules=[R13]`；文档/实现合法位一致（legal 30，illegal [0,16]）。
- **不一致 2 处**：F00 与 F16 的**标签**（name）：
  - 文档 F00 标签「纯惰性」，实现 `无能力且无 children`
  - 文档 F16 标签「纯状态」，实现 `无能力且无 children`
  - 原因：实现 `FORM_NAMES` 共 30 个键，无 0 与 16（`has 0/16 keys: (False, False)`），非法形态共用占位文案。
- `form_table()` 实测：rows=32；illegal=`['F00','F16']`；键集 `['children','form','legal','name','produce','state','subscribe','timer']`。
- 错位序对照（旧权重重现文档）：**8/32**（说明位序修复确为必要；非文档的列序只对 8 行）。
- 仍如既有审阅结论：`audit-20261216/AUDIT-REPORT.md` §2.1 判为「部分通过 / 未验证」——因为历史测试把 `form_number`/标签等验证范围混杂，且本 2 处标签不符尚未被人类裁定为文档偏离或实现修复项。
- 关联历史测试命令（已在本轮 raw/01 全量中重跑）：全量 `-k form` 等三个统计（133/310、66/9、68/7）见 AUIDT-REPORT；本包不以此替代验证。

---

## 5. ④ S9 失败反例、拟修复方案与「引擎零改动」冲突

### 5.1 当前（未修补）引擎的反例——本轮重新实测

证据：`raw/15-s9-counter.txt`（p7_s9_counter.py，22:29:35–36，exit 0，1898 B）：

1. `Bus.subscribe` 参数签名为 `['self','body_id','stream_name']`（2 参数订阅）；**3 参数调用抛 TypeError**：`Bus.subscribe() takes 3 positional arguments but 4 were given`（历史上报告的「按体订阅」接口不存在）。
2. `block` 策略：推 3 条 → 信号 `['ok','block','block']`；`stream.sent=3 dropped=0 buffer=1 backpressure_hits=2`；`bus.stats() = {'s': {'sent': 3, 'dropped': 0, 'backpressure': 2, 'queued': 1}}` → **静默丢 2 条**（`buffer+dropped=1`，收入/接受 1）。
3. 对照 `drop` 策略：`signals=['ok','drop','drop'] sent=3 dropped=2 buffer=1`。
4. `Engine.deliver`：被背压阻断时仍给 `counters['prod'] {'in':3,'out':3}` 全加；而输出流 `sent=3 dropped=0 buffered=1 backpressure_hits=2` → **计数器的 out 计的是尝试（3）不是成功（1）**；`publish()` 返回值被丢弃未用。trace 中 2 条 backpressure 记录；`deliveries` 计 3。
5. 入口排查（源码 grep）：`engine.py` 内 `snapshot_state: False`、`restore_state: False`、`bus.snapshot: False`、`bus.restore: False`；`bus.py` 有 docstring `流的业务缓冲不属于快照`（True）、`Bus.restore_state` 为空函数 `return None`（True）——即背压缓冲不入快照、恢复无效，是设计性缺口而非偶发。
6. 生产配置可达性（8 步 × 4 轮，0.39s）：18 条流、**曾触背压 0 条**、总背压 0、总丢弃 0、最小容量 16 → 按现生产配置背压路径**不可达**（所以它虽存在也不会在生产中触发，但作为 S9 要求仍不通过）。

### 5.2 拟修复方案（A2 沙盒成品，**不在仓库内**）

- 位置：`v2/evidence/stage2/s9-a2-sandbox.patch`（866 行、44610 B、sha `66b9415b…`）；报告：`v2/evidence/stage2/s9-a2-sandbox-REPORT.md`（523 行 / 27985 B）。
- 改动 4 个文件：`v2/engine/bus.py`（+158）、`v2/engine/engine.py`（+27）、`v2/runtime/spawn.py`（+3）、新 `v2/tests/test_backpressure_s9.py`（518 行、13 测试）；合计 693 插入 / 13 删除。
- 应用命令（沙盒中）：`git -c core.autocrlf=false apply -p1 out/s9-a2.patch`。
- 沙盒结果（REPORT）：基線 `4 failed, 439 passed (137.9s)`（4 失败为依赖 git 的治理测试）；打补丁后 `5 failed, 451 passed (166.08s)` exit 1；新增失败 1 项为预期内的 `test_dashboard_view.py::test_subscribe_backpressure_is_not_wired_into_engine`；新测试文件 13 项全过。
- 冲突（必须人类裁定）：
  1. 打补丁后 `loc.py`：**engine 428**（bus 87→173，engine 109→119），而 v2 预算与 ST2 退出条件（v12.0 L205–207）要求「引擎零改动」与 332 常数。故 **「引擎零改动」字面不可达**；需要人类明确 S9 是否允许修改引擎、以及用哪种等价表述/调整作为阶段 2 退出条件。
  2. 既有测试被写入旧行为断言：`v2/tests/test_dashboard_view.py` L824–825 断言 `subscribe` 参数恰为 `['self','body_id','stream_name']`；L864 断言 block 下 `dropped==0`（修后为 2）。修后需重写该两处断言。
  3. 背压策略语义、快照是否含缓冲、计数器口径（尝试 vs 成功）、`publish()` 返回值消费、是否需要新流接口（3 参订阅）等——REPORT §6 L389–412 列 A-1..A-5 人类裁定点。
  4. 需新的 DECISION + 重新封存 + 人类批准后方可入库；当前状态：**未通过（技术缺口）**。

### 5.3 与 DECISION-B/C 的“引擎 332”声明关系

- 当前盘上 engine LOC 实测 332（raw/07，22:17:48），与 B/C 声明一致。
- 但 B 把 `engine/timer.py` 列入 changed_files，C 写“未改 engine（引擎行数 332 常数，零改动）”。S9 的 A2 若获批并实施，引擎将变为 428 行 → B/C “引擎 332/零改动”的陈述在 S9 实施后同时失效。这属于**三份 DECISION 与 S9 之间的治理次序冲突**，必须由人类裁定（先批什么、后批什么、以哪份为准）。

---

## 6. ⑤ 当前测试、锁检查与未决事项的原始输出（索引）

全部 raw 文件均含 `# command / # cwd / # start / # end / # exit_code` 头。

| 文件 | 命令（摘要） | exit | 关键结果 |
|---|---|---|---|
| `raw/01-pytest-full.txt` | `python -X utf8 -m pytest v2/tests -q`（cwd 根，PYTHONPATH="."） | **1** | `1 failed, 442 passed in 255.67s`；失败：`tests/test_pipeline_e2e.py::test_config_change_updates_canvas_within_budget` L143 — 链路中位数 46.36ms 超过 25ms 预算（样本 9.25..112.29） |
| `raw/16-solo-budget-{a,b,c}.txt` | 同用例单跑 3 次（cwd=v2） | 0 / 0 / 0 | 均 `1 passed in 2.59s / 2.59s / 2.58s` → 负载相关的抖动，不是确定性回归；但不能说全绿 |
| `raw/02-lock-status.txt` | `python tools/lock.py status`（cwd v2） | **1** | 8 个 MISMATCH：engine/timer.py、meta/assemble.py、meta/canvas.py、meta/meta_body.py、seal/formation.py、terminal/server.py、terminal/static/index.html、terminal/static/terminal.js → `LOCK_MISMATCH` |
| `raw/03-lock-verify.txt` | 同上默认 verify | **1** | `结界校验失败：` + 同 8 文件 |
| `raw/04-lock-pending.txt` | `python tools/lock.py pending` | 0 | 3 条 pending：A-form-bit-order（core/protocol.py）、B-ui-forced-visualization、C-module-switch-compile-elimination-syncviz |
| `raw/05-cli-check.txt` | `python v2/cli.py check` | 0 | `{"ok": true, ..., "problems": []}`；16 体形态：calc.ma20 F28, dashboard_view F28, delay_feedback F30, delta.gen F30, exec.order F28, factor.perf F28, materializer F28, materializer.record F24, meta.self F30, signal_pool F31, pool.command.feed F28, pool.drain F24, sink.factor F24, src.bars F30, src.signal F30, term.display F24 |
| `raw/06-cli-verify.txt` | `python v2/cli.py verify` | 0 | `{"ok": true, "mismatches": []}` |
| `raw/07-loc.txt` | `python tools/loc.py`（cwd v2） | 0 | engine 332（常数）、meta 657 ≤660、seed 157 ≤800、formation 286 ≤300、body_form 104 ≤200、stub 27 ≤100 |
| `raw/08-git-status.txt` | `git status --short` | 0 | 174 行；tracked 修改见文件；untracked 含新测试、新 body、新流、`v2/evidence/revpack-20261216/`、`v2/evidence/stage2/`、新 DECISION-C/U15 等；**未有提交/合并** |
| `raw/09-git-log.txt` | `git log --oneline -5` | 0 | `84d8786`、`625789f`、`0e03ddb`… |
| `raw/10-git-diffstat-stat.txt` / `raw/11-git-diffstat.txt` | `git diff --stat` / 全 diffstat | 0 | `46 files changed, 4478 insertions(+), 366 deletions(-)`；`v2/core/protocol.py` 不在 diff（盘=HEAD=锁），故其变更在基线 `c0d6374` 与更早之间，已于 §3.1 处理 |
| `raw/13-decision-hashes.txt` | p4 | 0 | 见 §3（23 锁文件 15 MATCH / 8 MISMATCH；三 DECISION 逐文件哈希） |
| `raw/12-a-before.txt` | p5 | — | A 的改前版本在 git 中找不到（父提交 128；基线已含新位序） |
| `raw/14-forms-32.txt` | p6 | 0 | 见 §4 |
| `raw/15-s9-counter.txt` | p7 | 0 | 见 §5.1 |
| `raw/17-manifest-diff.txt` | 首轮 before/after 清单对比 | — | 见 raw/22（最终版更完整） |
| `raw/18-live-canvas.txt` | 活页首探（Playwright） | 0 | HUD 帧哈希变化；图元 308；pageerror 0 |
| `raw/19-live-panels.txt` | 活页闸门按钮 + 协议表面板 | 0 | 见 §2.3 |
| `raw/20-gate-text.txt` | p8 闸门/开关图元逐字文案 | 0 | 见 §2.2、§2.5 |
| `raw/21-live-anomaly.txt` | p9 无头活循环 6.1s | 0 | 见 §2.4 |
| `raw/22-manifest-diff-final.txt` | p10 对比 `d:\Temp\rvpk-before.txt` 与 `rvpk-after2.txt` | 0 | 见下 |
| `raw/23-git-stale-hash-search.txt` | p12：逐个 blobs 调 `git cat-file blobs <oid>` | **1**（失败尝试） | 扫到 86 提交 / 4002 对象 / 3352 blobs 后，第 1 个 blob 即被 git 报 `fatal: not enough memory for initialization`（exit 128）而中止，**无结论**；改用 raw/24 的单一 `--batch` 流重做 |
| `raw/24-git-stale-hash-search.txt` | p13：`git cat-file --batch` 一次流出 4002 个**可达**对象、对 3352 blobs 算 sha256 后检索 | 0 | `commits_in_history=86, objects_listed=4002, catfile_exit=0, bytes=100703147, blobs_hashed=3352, missing=0, odd_headers=0`；**B 的 5 个 stale after 哈希在可达对象中 5/5 未命中（raw 内标签 NOT-IN-HISTORY，口径应为 NOT-IN-REACHABLE）；timer 声明 before 前缀 `7a597ec8b6c1` 0 命中**。全对象库口径见 raw/26 |
| `raw/25-auditpage-render.txt` | p14：对本包 `AUDIT-PAGE.html` 的 file URL 渲染检查（Playwright）；第三/四轮改页后已重跑（同编号覆盖；五轮起改用新编号，见 raw/28） | 0 | title 正确；BODY 20744 字；TABLE 13、H2 13、pageerror 0；12 个文本键全 True。**自查勘误（措辞按 VERDICT-27 §三 3 收紧）**：二轮报告仅把 BODY 字误写为 17437（当时 raw/25 实测为 BODY 17456——旧件已被本轮同名覆盖，审核侧不能回证，此为 lead 自记）；H2 12 / TABLE 12 当时即正确，不属笔误。截屏 `shots/audit-page.png` 现件已被五轮 raw/28 运行覆盖（约 1.7 MB；重跑 PNG 字节略异） |
| `raw/26-git-all-objects-search.txt` | p15：`git cat-file --batch-all-objects --batch --buffer` 全对象库（含不可达） | 0 | `commits_in_history=86, reachable_objects=4002, batch_all_objects_exit=0, bytes=104922222, all_blobs_hashed=3550, missing=0, odd_headers=0`；阳控 HEAD core 文件 oid `d3396222318c…` reachable=True、sha256 found=True；**5 个 stale after 在 3550 blobs 中 5/5 命中为 5 个不可达 blobs（oid 见 §10.2），reachable=False、无提交引用**；timer before 前缀 `7a597ec8b6c1` 在 3550 blobs 中 0 命中 |
| `raw/27-lock-green-path.txt` | p16：前置锁转绿处理路径（只读；`v2/tools/lock.py` 函数只读加载，假设/批准/重封/基线全部只在内存模拟，`finally` 恢复；未写仓库任何文件） | 0 | 见 §10.5；8 MISMATCH 逐文件归属（A 0、B 6、C 6；B∪C=8/8、B∩C=4）；`check_decision_covers` 单单调用：A/B/C 各 1 条未授权、假设合并单 D 0 条；6 道闸门实测；内存模拟 S0–S11（现状 exit 1/8；批 B+C 仍 exit 1/9 条 out-of-scan；假设口径修正+批 B+C+清空 pending+外部基线 → exit 0；pending A 未清 → exit 2） |
| `raw/28-auditpage-render.txt` | p14：对本包 `AUDIT-PAGE.html` 的 file URL 渲染检查（Playwright）；五轮低度修订后重跑，**改用新编号保留 raw/25 原件**（VERDICT-27 §三 5 建议） | 0 | 见 raw/28 原件（不回填本行避免自指漂移）；start 10:08:11 / end 10:08:21；读数 BODY 21181 字 / TABLE 13 / H2 13 / pageerror 0 / 12 文本键全 True；截屏 `shots/audit-page.png`（四/五/六轮各次 p14 运行均覆写同一路径；现件由最新运行即 raw/29 产生，见 §10.4 第 11/12 条） |
| `raw/29-auditpage-render.txt` | p14：对本包 `AUDIT-PAGE.html` 的 file URL 渲染检查（Playwright）；六轮低度修订后重跑；新编号，保留 raw/28 与 raw/25 原件 | 0 | 读数以 raw/29 原件为准（见 §10.4 第 12 条）；截屏同次覆盖 `shots/audit-page.png` |
| `raw/30-auditpage-render.txt` | p14：对本包 `AUDIT-PAGE.html` 的 file URL 渲染检查（Playwright）；七轮低度修订后重跑；新编号，保留 raw/25、raw/28、raw/29 原件 | 0 | 读数以 raw/30 原件为准（见 §10.4 第 13 条）；截屏同次覆盖 `shots/audit-page.png` |
| `raw/31-auditpage-render.txt` | p14：同页渲染检查；七轮时刻字面按实更正后复跑；新编号，保留 raw/30 原件 | 0 | 读数以 raw/31 原件为准（见 §10.4 第 13 条）；截屏同次覆盖 `shots/audit-page.png` |
| `raw/32-auditpage-render.txt` | p14：同页渲染检查；八轮低度修订后重跑；新编号，保留 raw/31 原件 | 0 | 读数以 raw/32 原件为准（见 §10.4 第 14 条）；截屏同次覆盖 `shots/audit-page.png` |
| `raw/33-auditpage-render.txt` | p14：同页渲染检查；九轮低度修订后重跑；新编号，保留 raw/32 原件 | 0 | 读数以 raw/33 原件为准（见 §10.4 第 15 条）；截屏同次覆盖 `shots/audit-page.png` |
| `raw/34-auditpage-render.txt` | p14：同页渲染检查；十轮维持态同步后重跑；新编号，保留 raw/33 原件 | 0 | 读数以 raw/34 原件为准（见 §10.4 第 16 条）；截屏同次覆盖 `shots/audit-page.png` |
| `raw/35-auditpage-render.txt` | p14：同页渲染检查；十一轮四单提案草案后重跑；新编号，保留 raw/34 原件 | 0 | 读数以 raw/35 原件为准（见 §10.4 第 17 条）；截屏同次覆盖 `shots/audit-page.png` |
| `raw/36-auditpage-render.txt` | p14：同页渲染检查；十二轮 VERDICT-34 勘误修订后重跑；新编号，保留 raw/35 原件 | 0 | 读数以 raw/36 原件为准（见 §10.4 第 18 条）；截屏同次覆盖 `shots/audit-page.png` |
| `raw/37-auditpage-render.txt` | p14：同页渲染检查；十三轮行号再勘误后首次重跑（**同轮稍后被 raw/38 取代**：生成后时间窗措辞又改，旧件审核侧不可独立回证） | 0 | 已作废，读数以 raw/38 为准（见 §10.4 第 19 条） |
| `raw/38-auditpage-render.txt` | p14：同页渲染检查；十三轮行号再勘误 + 时间窗措辞修正后重跑；新编号，保留 raw/25、raw/28–37 原件 | 0 | 读数以 raw/38 原件为准（见 §10.4 第 19 条）；截屏同次覆盖 `shots/audit-page.png` |
| `raw/39-auditpage-render.txt` | p14：同页渲染检查；十四轮四单时间窗同步 + HTML 重复 raw/36 行删除后首次重跑（**同轮被 raw/40、raw/41、raw/42、raw/43、raw/44 依次取代**：生成后正文又改，旧件审核侧不可独立回证） | 0 | 已作废，读数以 raw/44 为准（见 §10.4 第 20 条） |
| `raw/40-auditpage-render.txt` | p14：同页渲染检查；十四轮四单时间窗同步 + HTML 重复 raw/36 行删除 + 窗措辞修正后重跑（**同轮被 raw/41、raw/42、raw/43、raw/44 依次取代**：生成后正文又改） | 0 | 已作废，读数以 raw/44 为准（见 §10.4 第 20 条） |
| `raw/41-auditpage-render.txt` | p14：同页渲染检查；十四轮四单时间窗同步 + HTML 重复 raw/36 行删除 + 窗措辞统一后重跑（**同轮被 raw/42、raw/43、raw/44 依次取代**：生成后正文又改） | 0 | 已作废，读数以 raw/44 为准（见 §10.4 第 20 条） |
| `raw/42-auditpage-render.txt` | p14：同页渲染检查；十四轮 raw/42 行补入 + §10.4 条目顺序修正后重跑（**同轮被 raw/43、raw/44 依次取代**：raw/01.. 范围行与条目顺序补正后正文又改） | 0 | 已作废，读数以 raw/44 为准（见 §10.4 第 20 条） |
| `raw/43-auditpage-render.txt` | p14：同页渲染检查；十四轮 §0 raw 范围行补正后重跑（**同轮被 raw/44 取代**：正文终版措辞统一后重跑） | 0 | 已作废，读数以 raw/44 为准（见 §10.4 第 20 条） |
| `raw/44-auditpage-render.txt` | p14：同页渲染检查；十四轮全部正文终版（终版）；新编号，保留 raw/25、raw/28–43 原件 | 0 | 读数以 raw/44 原件为准（见 §10.4 第 20 条）；截屏同次覆盖 `shots/audit-page.png` |
| `raw/45-auditpage-render.txt` | p14：同页渲染检查；十五轮 VERDICT-36 文档登记后重跑；测的是未含 raw/45 行、页脚仍 raw/01–44 的 HTML（**同轮被 raw/46 取代**：raw/45 行补入并把页脚改 raw/01–46 后重跑） | 0 | 已作废，读数以 raw/46 为准（见 §10.4 第 21 条） |
| `raw/46-auditpage-render.txt` | p14：同页渲染检查；十五轮含 raw/45/46 行、页脚 raw/01–46 的最终 HTML；终版，新编号，保留 raw/44、raw/45 原件 | 0 | 读数以 raw/46 原件为准（见 §10.4 第 21 条）；截屏同次覆盖 `shots/audit-page.png` |
| `raw/47-lock-fixed-simulation.txt` | p17：**修复版锁工具 `v2/tools/lock_fixed_staging.py`**（十六轮第 4 项硬交付）以 p16 同款内存仿真复现转绿路径：F1 逐文件归属、F2 out-of-scan 口径、F3 多 DECISION 并集封存、F4 `V2_BASELINE_LOCK` fail-closed 全实现（out-of-scan 工具，未入锁、未重封） | 0 | S0 现状 exit 1（8 MISMATCH）；批 B+C + 口径修正 + 清 pending + 外部基线 → **exit 0**（8/8 覆盖）；p16 的 S9 结论由真实现复现 |
| `raw/48-stale-recovery.txt` | p18：§10.2 的 5 个 B stale after + 4 个 C before 从不可达 blobs 逐位恢复（第 2 项交付）；产出重写草案 `proposals/DECISION-B-rewrite-draft.md`、`DECISION-C-rewrite-draft.md`（未登记） | 0 | 9/9 恢复命中，content sha256 与声明一致；B/C 重写草案备妥待人类裁定 |
| `raw/49-test-suite-repeat.txt` | p19：全量测试 3 连跑（第 5 项交付） | 0 | 443 passed ×3（含 e2e 预算用例）；raw/01 的 1 failed 为负载抖动再证，全量绿成立 |
| `raw/50-s9-assertion-text-check.txt` | p20：S9 相关旧断言逐字核验（第 3 项交付） | 0 | 旧断言原文在案；A/B 两案提案 `proposals/S9-engine-change-A-B-options.md` 备妥（未实现） |
| `raw/51-approval-canvas-demo.txt` | p21：审批状态上卡沙盒演示（第 1 项交付） | 0 | 沙盒 UI 原型证明审批状态可与运行数据同源渲染；提案 `proposals/approval-status-on-canvas.md` 备妥 |
| `raw/52-findings-sandbox.txt` | p22：5 项既有审阅发现复测 + 沙盒（第 6 项交付；探针只读性以仓库文件 mtime 前后比对证明） | 0 | F1 4 红框 + 2 断流复现、内存接线消 2 断流；F2 form_*=0；F3/F4 单 B 6/8、单 C 6/8、B∪C 8/8、live verify exit 1；F5 沙盒落点 18 条记录、仓库零触碰；分析 `proposals/item6-five-findings-frozen-scope.md` |
| `raw/54-path-anchor-fix.txt` | p23：F5 落点锚定修复验证（第十七轮，VERDICT-39 后补）——`_anchor_out_path` 纯函数、`factory` 传参链 spy 捕获、子进程 `cwd=v2` 复现原缺陷场景 | 0 | 全部 PASS：`cwd=v2` 下解析落点=仓库根、**无双前缀 v2/v2**；绝对路径原样保留；探针不写仓库产物 |
| `raw/55-verify-after-path-anchor.txt` | p24：F5 修复后回归验收（`cli check` / `cli verify` / `lock.py status` / 封存集核对） | 0 | check exit 0 ok=true rules=0；verify exit 0 ok=true mismatches=[]；锁仍 **8 MISMATCH**（文件清单与修复前逐项相同）；operators.py 不在 23 封存文件内 |
| `raw/56-pytest-after-path-anchor.txt` | pytest 全量（后台单跑，与本人/审核侧其它进程并发） | 1 | **442 passed / 1 failed**：`test_config_change_updates_canvas_within_budget` 中位 102.27ms 超 25ms 预算——该用例 docstring 自述受负载尖峰影响会漂移（VERDICT-18 先例）；非锚定改动引入，见 raw/57 干净单跑对照 |
| `raw/57-pytest-clean-rerun.txt` | pytest 全量干净单跑（无并发负载；raw/56 的对照） | 0 | **443 passed / 245.49s**：同一补丁下全绿，证明 raw/56 的 1 failed 属负载抖动 |
| `raw/58-auditpage-render.txt` | p14 本页渲染（十七轮补正后；渲染时本表尚无 raw/58 行）**同轮被 raw/59、raw/60 取代** | 0 | BODY 32658 / TABLE 13 / H2 13 / pageerror 0（终版见 raw/60） |
| `raw/59-auditpage-render.txt` | p14 本页渲染（已含 raw/54–58 行、页脚 raw/01–58；十七轮本行措辞修正前）**同轮被 raw/60 取代** | 0 | BODY 32831 / TABLE 13 / H2 13 / pageerror 0（终版见 raw/60） |
| `raw/60-auditpage-render.txt` | p14 本页渲染（已含 raw/58/59 行；页脚与终版指针二次修正前）**同轮被 raw/61 取代** | 0 | BODY 32999 / TABLE 13 / H2 13 / pageerror 0（终版见 raw/61） |
| `raw/61-auditpage-render.txt` | p14 本页渲染（十七轮补正之一登记后；页脚 raw/01–60）**同轮被 raw/62、raw/63 取代** | 0 | BODY 33132 / TABLE 13 / H2 13 / pageerror 0（终版见 raw/63） |
| `raw/62-auditpage-render.txt` | p14 本页渲染（VERDICT-40 三处改正 + 十七轮补正之二条落盘后）**同轮被 raw/63 取代** | 0 | BODY 34903 / TABLE 13 / H2 13 / pageerror 0（终版见 raw/63） |
| `raw/62-auditpage-render.txt` | p14 本页渲染（字面修正后）**同轮被 raw/63–raw/66 取代** | 0 | BODY 34925 / TABLE 13 / H2 13 / pageerror 0 |
| `raw/63-auditpage-render.txt` | p14 本页渲染（终版指针 raw/64）**同轮被取代** | 0 | BODY 34927 / TABLE 13 / H2 13 / pageerror 0 |
| `raw/64-auditpage-render.txt` | p14 本页渲染（终版指针 raw/64）**同轮被取代** | 0 | BODY 34925 / TABLE 13 / H2 13 / pageerror 0 |
| `raw/65-auditpage-render.txt` | p14 本页渲染（终版指针 raw/65）**同轮被取代** | 0 | BODY 34932 / TABLE 13 / H2 13 / pageerror 0 |
| `raw/66-auditpage-render.txt` | p14 本页渲染（并入 VERDICT-42 前）**同轮被 raw/67 取代** | 0 | BODY 34966 / TABLE 13 / H2 13 / pageerror 0 |
| `raw/67-auditpage-render.txt` | p14 本页渲染（并入 VERDICT-42 li 后）**同轮被 raw/68 取代** | 0 | BODY 36052 / TABLE 13 / H2 13 / pageerror 0 |
| `raw/68-auditpage-render.txt` | p14 本页渲染**终版**（VERDICT-42 li + footer 更新 raw/01–67 后；终版指针指向 raw/68、表内索引至 raw/60） | 0 | **BODY 36052 / TABLE 13 / H2 13 / pageerror 0**；39 行 / 2059 B / sha256 `26f1ea56ccdef2aef476409c082b9b44b9905cf9d8915f4b0dad2ec60deda132` |

**清单对比（raw/22）结论（如实）**：`v2/` 下除 `v2/evidence`、`v2/v2/`（既存异常目录）、`.pytest_cache` 之外在本轮探针/运行期间**未被改动的非运行时文件**；变化的三项均为运行缓存/运行时输出，不是锁文件、不是受版本控制的产品文件：
- 新增 `v2/.pytest_cache/v/cache/lastfailed`（pytest 缓存）
- `v2/artifacts/factor_ma20.jsonl`：0 B（空文件 sha `e3b0c44…`）→ 609 B（sha `8bfd885…`，mtime 22:38:19）—— 由 p9 无头活循环（`sink.factor` 运行时产物）写入；该路径被 `.gitignore:15` 忽略（`git status` 不列，`git check-ignore` 命中）
- `v2/v2/artifacts/factor_ma20.jsonl`：现 0 B（空文件 sha `e3b0c44…`，mtime 22:29:51）—— 既存 untracked 异常路径，由早前 `cwd=v2` 的 pytest 运行触碰；`git status --short` 仅列 `?? v2/v2/artifacts/factor_ma20.jsonl`。
- 未动 15 个 MATCH 锁文件、未动 8 个 MISMATCH 锁文件内容、未动 `locks/decisions/*.json` 与 `PENDING-APPROVALS.json`、未提交。

**未决事项（原件指向）**：
- `v2/locks/PENDING-APPROVALS.json`：3 条 pending（raw/04）。
- `v2/evidence/stage2/audit-20261216/AUDIT-REPORT.md` §2.1 32 形态「部分通过/未验证」。
- `v2/evidence/stage2/STAGE2-BLOCKERS-RELEASE-PLAN.md` 406 行 / 65930 B。
- `v2/evidence/audit/VERDICT-22` + 附1 + 附2：阶段 2 未验收/暂扣；阶段 1 前置锁红；S9 未通过（技术缺口）；T2-8 未验证/待人类决策；L357 成立（限定）。
- `v2/evidence/stage2/s9-a2-sandbox-REPORT.md` §6 A-1..A-5 人类裁定点；§9 六个未闭合缺口；§0/§11「S9 路径 A2 未通过…不是阶段 2 已验收」。
- `v2/evidence/stage2/GATE-STATUS.md` L323 旧 S9 失实陈述（已登记，未改）。
- 既有审阅发现 5 项（单 DECISION 封存；`dashboard_view`/`signal_pool` 两红框卡；「每张卡渲染形态号」不实：form_* 命中 0；`check_decision_covers(C)`=6；`factor_ma20.jsonl` 触碰记录）——仍成立，未在本轮修正；十六轮已补冻结范围分析 + 沙盒复测（raw/52 + `proposals/item6-five-findings-frozen-scope.md`）：F1 接线/F5 路径/F2 文档面 3 项实现方可自修，F3/F4 补单与 F2 卡面改动 2 项需人类批准，发现本身仍未修复。
- `v2/tools/lock.py` 缺陷（out-of-seal 文件计入、C 描述字符串、`V2_BASELINE_LOCK` fail-closed、单 DECISION 封存）——各需独立单（提案草案已备 `proposals/T1–T4`，十一轮；十二轮 VERDICT-34 勘误修订：未登记、未实现）；锁转绿的 6 道实测闸门与处理路径建议见 §10.5（raw/27，p16）。十六轮已交付修复版锁工具 `v2/tools/lock_fixed_staging.py`（out-of-scan，未入锁、未重封；raw/47 仿真：批 B+C → verify exit 0）。
- 审批人不足：三 DECISION `approvers=[]`；规则要求 ≥2 名非作者人类审批人（v14.0 §2.6、v22.0 Y4）。

---

## 7. ⑥ 决策表：「批准后会改变什么、仍然不能宣称什么」

> 本表只是决策辅助，不是建议投票。签署人必须是非作者人类（≥2）。批准与否均须留痕。

| 事项（谁签） | 批准后会改变什么 | 批准后**仍然不能**宣称什么 |
|---|---|---|
| **DECISION-A**（32 形态位序） | 将 `v2/core/protocol.py` 的新位序视为**已批的冻结层变更**；`form_number` F01=纯组织…F16=纯状态位与文档对齐；8 MISMATCH 中 core 文件本来 MATCH（数不变）；形状校验可以沿用 | 不能宣称阶段 2 已验收；不能宣称“全绿”（锁仍红：8 MISMATCH 在 B/C 及 B 的单子集）；不能宣称 F00/F16 标签已对齐；不能宣称回退可执行（A 的回退方案仍无解，需另裁）；`process_violation` 三条不会因批准而消失 |
| **DECISION-B**（UI 强制可视化） | 接受 6 个冻结文件 + 3 个 out-of-seal 文件的改动为已批变更；六格/异常框/断流/详情/协议表/六条运行时异常判据的既有实现获得治理上的合法性（须同时接受 5 条文档偏离） | 不能宣称锁转绿（B 的 5 个 after 哈希已 stale，锁的 8 MISMATCH 需先处理；且 B 与 C 文件重叠）；不能宣称“阶段 2 已验收”；不能宣称“每张卡都渲染形态号”（实测 form_* 命中 0；仅闸门面板逐体行显示形态号）；不能宣称审批状态已可视化（画布无审批图元）；不能宣称 443 测试全绿（本包实测 1 failed / 442 passed，单跑 3/3 通过）；不能宣称 B 的 5 条文档偏离是文档逐字行为 |
| **DECISION-C**（模块开关 + S12 + 同步可视化） | 接受 6 个冻结文件 + 14 份 body.yaml + 3 测试的改动；M1–M11 编译期消除、R17/R18、S12、闸门/开关同步面板获治理合法性（须接受 5 条偏离）；闸门行里的形态号/开关 chip 可被引用 | 不能宣称 32 形态全项通过（2 标签不符仍在）；不能宣称“引擎零改动”对 S9 之后仍成立；不能宣称锁转绿（8 MISMATCH 仍在；C 的 4 个 before 哈希为 stale 值，回退不可照字执行）；不能宣称“已批准 = 已验收”；不能宣称活页可写配置（画布只读） |
| **S9 路径 A2（允许改引擎）** | 允许按沙盒补丁修改 `engine/bus.py`、`engine/engine.py`、`runtime/spawn.py` + 新测试；背压静默丢事件与计数失明可修；但需新 DECISION + 重封 + 重新审阅 | 批准本身不修复代码；不能宣称 S9 已通过（须实施后重新验证）；不能宣称“引擎零改动/332 常数”；不能宣称既有 `test_dashboard_view.py` L825/L864 仍成立（需重写）；不能宣称 A-1..A-5 已答（还需逐条答复）；不能宣称阶段 2 退出条件已满足（ST2 的「引擎零改动」字面不可达，需另行裁定） |
| **文档偏离逐条**（B 的 5 条、C 的 5 条） | 把列出的外推/限定/别名/新增画法/规则位置（R17/R18 不在 protocool）、判据 2/6 的 3s 等**接受为项目内约定**；逐条与 S9 A-1..A-5、A 的 process_violation 3 条见 **§7.1 待裁逐条表** | 不能宣称它们成了文档逐字行为；不能宣称其它未被列出的偏离也被接受；不能宣称“认定为规范”就等于测试通过或阶段完成 |
| **DECISION-U15**（操作层盲区） | 仅批准提案方向；真正改变要另实现 + 另单 + 重封 | 不能宣称 U15 已实现；不能宣称 `cli.check` 盲区已补；不能宣称其上文件（`pipeline.py`/`cli.py`/`test_gate_operator_layer.py`）已改动 |
| **治理工具 / 回退路径裁定**（≥2 人） | 若批准重写 A/B/C 的 before/after 与回退方案（基于实测哈希、不再以“不存在的版本”误述不可达 blobs，也不依赖不可照字执行的 git revert），则 A/B/C 的哈希/回退才“可复核” | 不能宣称“修表即修锁”（锁仍按 8 MISMATCH 红）；不能宣称本包改过 `locks/`；不能宣称 15 MATCH 的证明可替代审批程序 |
| **阶段 2 验收本身**（非本包可代） | 仅当：技术证据完整 + 必要人类决定已做 + 阶段 1 前置锁绿 + 阶段 2 锁绿，四条同时成立，才可写「阶段 2 已验收」 | 当前不满足任一条（至少锁红、材料未齐）；本包、测试通过、历史报告、以及“批准了 A/B/C”均**不能**替代验收结论 |

---

### 7.1 待裁逐条表（process_violation 3 条 · B 偏离 5 条 · C 偏离 5 条 · S9 A-1..A-5）

> 逐条录自台账原文（`v2/locks/decisions/DECISION-A/B/C*.json`、`v2/evidence/stage2/s9-a2-sandbox-REPORT.md` §6 L387–412）。**本表不是审批单，也不改任何 JSON/锁。**

**（一）DECISION-A `process_violation`（台账 A 自带 3 条）**

| # | 台账原文（要点） | 待裁问题 |
|---|---|---|
| A-v1 | 冻结层改动未附 ≥2 人审批即写入（违 v14.0 §2.6 / v23.0 §5） | 批准 A 是否追溯豁免该违规？还是另作处置记录？ |
| A-v2 | 改动后自行 seal，使锁文件含新哈希，并对外陈述“未重封”（不实陈述） | 该不实陈述如何处置（改写记录/通报/其他）？批准后能否豁免？ |
| A-v3 | 曾另行 spawn 审核代理 reviewer2，违“固定审核员”规则，结论已作废 | 是否接受“结论已作废”；是否另有后果？ |

**（二）DECISION-B `deviations_disclosed`（5 条）**

| # | 偏离（逐条要点） | 待裁问题 |
|---|---|---|
| B-d1 | 判据1 只对 produce 非空的体生效：纯汇体无输出，其上游红点承担提示；否则 term.display 永远假红 | 接受此限定为约定？ |
| B-d2 | 判据2/6 也用 3s 防抖：文档只规定判据1 的「持续 3s」，两条警告未给时长；不设防抖则定时器每轮闪黄 | 接受 3s 防抖为约定？ |
| B-d3 | 判据3「连线标红」：孤儿流本无连线可涂红，故新增 `broken.*` 红虚线短杆与「✖ 断流 <流名>」文字（VERDICT-14 已接受该外推并要留痕） | 接受该新增画法（非文档逐字行为）？ |
| B-d4 | 原自造的第 7 条「有订阅无输入」已删除（文档只有六条） | 确认接受删除？ |
| B-d5 | 判据5 读真实 C3 证据：C3 未过即红，无 C3 记录视为无数据（不是通过），非另造数据通道 | 接受此口径为约定？ |

**（三）DECISION-C `deviations_disclosed`（5 条）**

| # | 偏离（逐条要点） | 待裁问题 |
|---|---|---|
| C-d1 | `observe/persist/control` 三开关在 v2 的 `FN_EFFECTS` 无对应 effect token（仅 StateUpdate/EventProduce），对既有体关闭为 no-op；仅契约显式写出对应 token 时才从 `contract.effects` 剔除 | 接受此解释性实现？ |
| C-d2 | R17/R18 未写入 `v2/core/protocol.py` 的 RULES（core 属已封存锁组，改动须另立 DECISION）；开关校验放在 `seal/formation.py` 的 validate 内，沿用 R17/R18 编号 | 接受规则位置（或要求另单把 R17/R18 写进 protocool）？ |
| C-d3 | `normalize_modules` 接受 `timers` 作为 `timer` 的别名（兼容根 graph.py 写法），已测试覆盖 | 接受别名？ |
| C-d4 | S12 的 `forward_only` 标记读 `container.pure` / `container.pure_organizer` / `advanced.forward_only` 三处任一 | 接受三处读法？ |
| C-d5 | 闸门面板是元统一体渲染的同步可视化数据，增量帧只发变更 op，未变项靠画布持久（`lead_viz_probe5.py` 坐实） | 接受此实现方式为约定？ |

**（四）S9 A2 的 A-1..A-5（沙盒 REPORT §6 L387–412 原文要点）**

| # | 裁决点（REPORT 简述） | 待裁问题 |
|---|---|---|
| A-1 | I14 的 `Q_s` 是否包含 `pending_block`（口径）：(i) `Q_s` 只算 buffer → 现状满足 I14；(ii) 算 buffer+pending → 现状 `2·cap` 不满足 I14 字面。补丁让 pending_block 另有独立上限 `pending_capacity`（缺省=capacity） | 裁口径；是否在流契约里显式写 `pendingCapacity`？ |
| A-2 | 订阅项 `backpressure?` 的归属（文档内张力）：`379502` L39 放在 `subscribe` 条目结构里，L139 又说「按流契约声明」；补丁取「流契约权威 + 订阅项只能复述，冲突即拒绝」 | 确认该裁决？是否把 `subscribe[].backpressure` 从配置里删掉（当前保留为描述性字段，28/28 一致）？ |
| A-3 | block 溢出即拒绝：E7 说背压期间上游可选择阻塞或丢弃；补丁在 `pending_block` 满时**丢弃**（记 overflow/dropped），即 block 下也会丢件 | 这属于 E7 允许的「丢弃」范畴，还是需另外机制（真正阻塞上游；A2 限定流实现层无法阻塞）？ |
| A-4 | 是否接受 engine 行数 332 → 428：`loc.py` engine 组无硬上限，但 +96 行让 ST2「引擎零改动」字面不再成立 | 接受（或要求把改动挪到引擎之外）？ |
| A-5 | 是否批准重写 `test_subscribe_backpressure_is_not_wired_into_engine` 第 (1) 层（旧断言钉住「订阅接口不接收背压」，已被 DP2 改变；补丁未改该测试，落地时必红） | 批准改写（草案见 REPORT §4.1）或保留为 red 标记？ |

---

## 8. 当前状态与下一步（实现方视角）

- **当前状态：人类审批材料尚未具备，暂不审签。** 不是“等待人类决定”。
- **绝对句：审阅 VERDICT-23 §四 的 8 项阻断缺项未全部关闭前，不得提交人类决策；本包不构成完备材料。**
- 审阅 VERDICT-23（`v2/evidence/audit/VERDICT-23-revpack-completeness.md`，23:31:14）结论：**未达到「可提交人类决策的材料完备」——暂不可提交人类决策**；独立复得本包可核项大体真实，列 4 处本包不实/错位（已按 §10.4 修正）、8 项阻断缺项（逐条见 **§10.1 未具备清单总表**）。
- 本包已补齐的举证：活画布同源证据（闸门/开关/协议表/异常/运行计数，§2.1–2.4）；三 DECISION 逐文件哈希/影响/回退及缺陷（§3、§10.2）；32 形态逐项（§4）；S9 反例与 A2 沙盒/引擎冲突（§5）；原始输出索引与清单校验（§6）；决策表与待裁逐条（§7、§7.1）；未具备清单总表、实测哈希表、回退建议（§10）；前置锁转绿处理路径（§10.5，raw/27，p16；只读 + 内存模拟）。
- 仍未具备清单见 **§10.1**（编号 1–8；每条标归属：人类裁定 or 实现方补证，及现状证据）。
- 下一步（实现方在许可边界内可做的只读/举证）：等待审阅 `reviewer` 对本包提出缺项；收到审阅后本包只读修订。任何涉及冻结文件/引擎/审批状态/重封/提交的动作，在人类书面裁定与批准前不做。

---

## 9. 本包编制中“做了什么、没做什么”的边界声明

- 只读/生成（在 `v2/evidence/revpack-20261216/` 内）：probes、raw、shots、本文件、`AUDIT-PAGE.html`。
- 运行时只读循环（p9 与 `cli.py run` 同序列）会写入 `v2/artifacts/factor_ma20.jsonl`（gitignored 运行时产物；见 §6 raw/22）；这不是产品代码/锁文件改动。
- **没做**：改冻结文件、改引擎、改配置/body.yaml、改 `locks/decisions/*.json`、改 `PENDING-APPROVALS.json`、重封、提交、合并、删除/清理工作区异常目录、自我批准、另派审核员。
- 本文件不是审阅结论；审阅由固定审核员（reviewer）给出。

---

## 10. 审阅 VERDICT-23 修正：未具备清单 / A/B/C 实测哈希表 / 回退建议 / 修正记录

### 10.1 未具备清单总表（阻断缺项；对应 VERDICT-23 §四 1–8）

> 归属说明：**人类裁定** = 必须由非作者人类签署/裁定的问题；**实现方补证** = 需实现方先补齐可复核材料（冻结层/引擎/锁/审批状态在获准前不动）。关闭条件均以“可复核输出”为准，不以声明为准。

| # | 缺项 | 归属 | 现状证据 | 关闭条件 |
|---|---|---|---|---|
| 1 | 审批状态不在画布 | 人类裁定（是否允许改冻结层）→ 实现方补证 | raw/20：六关键词（审批/批准/approv/appro/pending/待签）命中全 0；`index.html`、`terminal.js`、`meta/canvas.py`、`meta/meta_body.py`、`terminal/server.py` 属冻结组；Turn-73 禁改；十六轮 raw/51：审批状态上卡沙盒原型可行（`proposals/approval-status-on-canvas.md`，未实现） | 人类裁定允许后：实现 + 新 DECISION + 重封 + 新活画布截屏/raw（审批状态与运行数据同源） |
| 2 | A/B/C 的 before/after/回退不可复核 | 人类裁定（是否接受重写/另立单）→ 实现方补证 | raw/12、raw/13、raw/24、raw/26；§10.2 表：B 5 个 after stale（不在盘、不在可达对象 raw/24；但仍存在于不可达 blobs、可恢复，raw/26）；C 4 个 before stale（同）；timer 声明 before `7a597ec8b6c1` 不在可达对象且在全对象库 3550 blobs 0 命中（raw/26）；A 无 before 哈希且 raw/12 父提交无文件；14 份 body.yaml 9 份 NO_HEAD、5 份旧 HEAD，均无 DECISION before/after；3 份测试无 before；12-hex 声明非全量哈希；三份均无单独提交，`git revert` 不可照字执行；十六轮 raw/48：5 个 B stale after + 4 个 C before 已从不可达 blobs 逐位恢复（content sha256 与声明一致）；重写草案 `proposals/DECISION-B-rewrite-draft.md`、`DECISION-C-rewrite-draft.md`（未登记） | 人类书面裁定 +（若允许）按§10.2 实测值重写 DECISION 哈希/回退并重开审阅；回退步骤可从实测单提交照字执行，或由人类裁定是否以那 5 个不可达 blobs/4 个 before blobs 为回退目标；或人类书面接受不回退并改写条款 |
| 3 | S9 治理冲突未裁 | 人类裁定 | raw/15；`s9-a2-sandbox-REPORT.md` §6 L387–412（A-1..A-5）；engine 332→428（bus 87→173，engine 109→119）；ST2 L205–207「引擎零改动」；`test_dashboard_view.py` L824–825 / L864 旧断言 | 人类给引擎改动许可、逐条答复 A-1..A-5；对「引擎零改动」矛盾给出裁定（接受 428 + 改写退出条件，或另方案）；旧断言重写批准；新 DECISION + 重封 + 重审；十六轮 raw/50：旧断言逐字核验 + A/B 两案提案 `proposals/S9-engine-change-A-B-options.md`（未实现） |
| 4 | 前置锁仍红（8 MISMATCH；处理路径建议已补 §10.5，治理工具缺陷仍待独立单与实现；VERDICT-27 四轮复核通过/带低度记录，五轮低度修订见 §10.4 第 11 条；VERDICT-28 五轮复核通过/带低度记录，六轮低度修订见 §10.4 第 12 条；VERDICT-29 六轮复核通过/带低度记录，七轮低度修订见 §10.4 第 13 条；VERDICT-30 七轮复核通过/带低度记录，八轮低度修订见 §10.4 第 14 条；VERDICT-31 八轮复核通过/带低度记录，九轮低度修订见 §10.4 第 15 条；VERDICT-32 九轮复核通过/带低度记录，十轮维持态同步见 §10.4 第 16 条；VERDICT-33 十轮复核通过/无新发现（协议背书 + 四护栏），十一轮见 §10.4 第 17 条；VERDICT-34 十一轮复核通过带低度记录（草案层 1 项不实），十二轮勘误见 §10.4 第 18 条；VERDICT-35 十三轮复核通过/带低度记录、无新不实，十四轮引述残留同步见 §10.4 第 20 条；VERDICT-36 十四轮复核通过/带低度记录、无新不实，十五轮维持态同步见 §10.4 第 21 条；VERDICT-38 十六轮六项实质交付见 §10.4 第 22 条；VERDICT-39 十六轮复核通过/带低度记录（第 4 项硬交付 reviewer 独立复跑成立），十七轮送审边界补正见 §10.4 第 23 条） | 实现方补证（§10.5 已补，仍需人类裁定）+ 人类裁定（各单批准）；治理工具缺陷另单 | raw/02、raw/03、raw/13、raw/27（p16）：8 文件（engine/timer、meta/assemble、meta/canvas、meta/meta_body、seal/formation、terminal/server、terminal/static/index.html、terminal/static/terminal.js）；逐文件归属 B 6/C 6/A 0、B∪C=8/8、B∩C=4；单 DECISION 封存缺陷（B 缺 assemble/formation；C 缺 timer/server）；`check_decision_covers(C)` 覆盖 6/8；out-of-scan 口径红（只批 B 3 条 / 只批 C 6 条 / B+C 9 条）；`V2_BASELINE_LOCK` 未设 fail-closed；锁差量需批单 after 匹配（无批 8 / B 6 / C 2 / B+C 0）；pending 3（A 未批不能 resolve）；raw/04 显示 pending 3；十六轮 raw/47：修复版锁工具 `v2/tools/lock_fixed_staging.py` 复现「批 B+C → verify exit 0」路径（F1–F4 缺陷全实现修复，out-of-scan 未入锁） | 逐文件归属到已批 DECISION；治理工具缺陷各获独立单并实现；重封后 `lock.py status` 与 `verify` 均 exit 0 |
| 5 | 全量测试未全绿 | 人类裁定（是否接受抖动/调整预算/标记环境） | raw/01：exit 1，`1 failed, 442 passed in 255.67s`；`test_pipeline_e2e.py::test_config_change_updates_canvas_within_budget` L143，中位 46.36ms > 25ms 预算（样本 9.25..112.29）；raw/16a/b/c 单跑 3/3 过（2.59/2.59/2.58s）；十六轮 raw/49：全量 3 连跑 443 passed ×3 全绿（含 e2e 预算用例）；十七轮 raw/56（并发负载下 442 passed + 1 failed 预算用例 102.27ms）与 raw/57（干净单跑 **443 passed / 245.49s / exit 0**）对照，再证该用例为负载抖动而非实现回归 | 全量 exit 0；或人类书面裁定该用例的预算/环境处置并留痕，重验后按裁定结论记录 |
| 6 | 既有 5 项审阅发现未修 | 实现方补证（获准范围内）+ 人类裁定（若涉冻结层/引擎） | 两红框卡（raw/21：4 红框 + 2 断流）；「每卡渲染形态号」不实（form_* 命中 0，仅闸门行显示形态号）；单 DECISION 封存；C 覆盖 6；`factor_ma20.jsonl` 触碰（raw/22）；十六轮 raw/52 + `proposals/item6-five-findings-frozen-scope.md`：逐项冻结域归属（3 项自修、2 项需批）+ 沙盒复测（接线消断流、落点重定向只读）；十七轮 raw/54/55：**F5 路径锚定已在 out-of-scan 的 `operators.py` 实测修复**（`cwd=v2` 下不再产生 `v2/v2` 双前缀，check/verify 全绿、锁状态零变化） | 逐项修复或人类裁定并重验，且新证据入包 |
| 7 | 文档偏离未逐条裁定（B 5 / C 5 / A process_violation 3） | 人类裁定 | §7.1 逐条表（录自 DECISION-A/B/C JSON 原文）；VERDICT-23 §四 7 | 人类逐条书面裁定（接受为约定 / 否决 / 另处置）；A 的 3 条违规处置有结论 |
| 8 | `GATE-STATUS.md` L323「S9 成立」不实句仍在仓库 | 人类裁定 + 实现方补证（获准后改） | raw/13 L78：`evidence/stage2/GATE-STATUS.md` seal=OUT disk=`2cb6e7f14567` head=NO_HEAD；已登记但未改（不得改） | 经 DECISION/裁定后修订或加注 + 重封；或人类书面接受保留并登记 |

> §7 决策表各行的「不能宣称」与本表对应：批 A/B/C 或 A2 均不等于关闭本表；本表 1–8 全部关闭前，**不得提交人类决策**。

### 10.2 A/B/C 实测 before/after 表

> **注明：本表非 DECISION 原文；DECISION 原文数值为 stale/缺失（见各行「原文」列）。** 本表数值取自 raw/13 的 12-hex 截断口径（与 DECISION 同口径）；raw/13 输出见 `raw/13-decision-hashes.txt` L33–78。哈希全量（sha256）仅 DECISION B after 值与 raw/24/raw/26 检索值供对照。
>
> **stale 值的可恢复性（raw/26，p15，对应 VERDICT-24 §三）**：`git cat-file --batch-all-objects --batch --buffer` 枚举全对象库 = **3550 blobs**（可达 3352，多出 198 个不可达 blobs）；raw/13 的 **5 个 stale after 完整 sha256 全部命中**，各命中 1 个不可达（dangling）blobs、`reachable=False`、`git log --all --find-object` 为空：canvas.py `2300255a32c6d60d9daa855ce4cd3af2878ca410`（10627 B）、meta_body.py `a05b65a6fb0583fc2ccad42ff304cf329c529f08`（17610 B）、index.html `44ef40f3bee271673ad5a1ea1c070d7922d0d004`（2466 B）、terminal.js `f53ceaf8f814c10443fe48f943f74ad0067e42fa`（13543 B）、term.display body `b6a692710bf60388a60345ff4f25e68988af968f`（1305 B）。**口径：NOT-IN-REACHABLE（不在任何可达提交/可达对象）≠ 不存在**——这些值不在盘、不是 HEAD、不在可达历史，但仍在对象库中可 `git cat-file <oid>` 取回（sha256 与 B 声明 after 逐位一致）。阳控：HEAD core 文件 oid `d3396222318c…` reachable=True、sha256 found=True。**反证保留**：timer 声明 before 前缀 `7a597ec8b6c1` 在 3550 blobs（含不可达）中 0 命中。

**A（1 文件）**

| 文件 | 实测 before（可证） | 实测 after | 原文 before | 原文 after | 判定 |
|---|---|---|---|---|---|---|
| `v2/core/protocol.py` | 不可得：raw/12 父提交 `6e10c0e5d0…` 无此文件（exit 128）；基线 `c0d6374`=HEAD=盘 已是 after | 盘=锁=HEAD=`02c3231e3b15` | 文字「基线提交 c0d6374 之前无版本记录；原实现见 evidence 字段的 git-less 复算」 | `02c3231e3b15`（一致） | after 一致；before 无哈希、不可得（raw/12） |

**B（9 文件）**

| 文件 | 实测 before（锁/HEAD） | 实测 after（盘） | 原文 before | 原文 after | 判定 |
|---|---|---|---|---|---|---|
| `v2/meta/canvas.py` | `9b7eca2007dc` | `e5cb2da08906` | `9b7eca2007dc` | `66ac06592063` | after **STALE**（原文值不在盘、不在可达历史 raw/24；不可达 blobs 仍存在 raw/26：`2300255a32c6…`） |
| `v2/meta/meta_body.py` | `e65da6e83c13` | `5c3a876c239d` | `e65da6e83c13` | `72c7cb3e4e28` | after **STALE**（同上；不可达 blobs `a05b65a6fb05…`） |
| `v2/terminal/server.py` | `5fb7d8a738e8` | `938b72bb17ee` | `5fb7d8a738e8` | `938b72bb17ee` | 一致 |
| `v2/terminal/static/index.html` | `7fa3344e6b39` | `9fac866abc49` | `7fa3344e6b39` | `3199146d7e01` | after **STALE**（同上；不可达 blobs `44ef40f3bee2…`） |
| `v2/terminal/static/terminal.js` | `53942abffe61` | `111d7f9b1eb5` | `53942abffe61` | `5cfd5af1a948` | after **STALE**（同上；不可达 blobs `f53ceaf8f814…`） |
| `v2/engine/timer.py` | `8fdc706aec1a` | `86ea90e31522` | `7a597ec8b6c1` | `86ea90e31522` | before **STALE/anomaly**（≠锁/HEAD；不在可达对象 raw/24，且在全对象库 3550 blobs 含不可达中 0 命中 raw/26）；after 一致 |
| `v2/cli.py`（out-of-seal） | HEAD `2c74a8aba51d` | `c521657a96a3` | `(见 git diff 84d8786)`（无哈希） | `c521657a96a3` | after 一致；before 仅文字 |
| `v2/runtime/spawn.py`（out-of-seal） | HEAD `6b7de7a1abb3` | `cca57182e03a` | `(见 git diff 84d8786)`（无哈希） | `cca57182e03a` | after 一致；before 仅文字 |
| `v2/config/bodies/term.display/body.yaml`（out-of-seal） | HEAD `468f33c737de` | `8da88a02da44` | `(见 git diff 84d8786)`（无哈希） | `2c4419b14296` | after **STALE**（不在盘、不在可达历史 raw/24；不可达 blobs 仍存在 raw/26：`b6a692710bf6…`） |

**C（6 in-seal + 14 body.yaml + 3 测试 + 1 描述项 + GATE-STATUS.md）**

| 文件 | 实测 before（锁/HEAD） | 实测 after（盘） | 原文 before | 原文 after | 判定 |
|---|---|---|---|---|---|---|
| `v2/meta/assemble.py` | `5a04f3ce5c72` | `6810843a9952` | `5a04f3ce5c72` | `6810843a9952` | 一致 |
| `v2/meta/meta_body.py` | `e65da6e83c13` | `5c3a876c239d` | `72c7cb3e4e28` | `5c3a876c239d` | before **STALE**（=B stale after，不在盘、不在可达历史；不可达 blobs 仍存在 raw/26：`a05b65a6fb05…`）；after 一致 |
| `v2/meta/canvas.py` | `9b7eca2007dc` | `e5cb2da08906` | `66ac06592063` | `e5cb2da08906` | before **STALE**（同；不可达 blobs 仍存在 raw/26：`2300255a32c6…`）；after 一致 |
| `v2/seal/formation.py` | `19ecfc8b0f25` | `069722481b6f` | `19ecfc8b0f25` | `069722481b6f` | 一致 |
| `v2/terminal/static/index.html` | `7fa3344e6b39` | `9fac866abc49` | `3199146d7e01` | `9fac866abc49` | before **STALE**（同；不可达 blobs 仍存在 raw/26：`44ef40f3bee2…`）；after 一致 |
| `v2/terminal/static/terminal.js` | `53942abffe61` | `111d7f9b1eb5` | `5cfd5af1a948` | `111d7f9b1eb5` | before **STALE**（同；不可达 blobs 仍存在 raw/26：`f53ceaf8f814…`）；after 一致 |
| `v2/config/bodies/*/body.yaml` ×14（各增 modules） | 5 份有旧 HEAD：calc.ma20 `464ec440d17c`、meta.self `80637527ab26`、sink.factor `6d3fdb3501b7`、src.bars `1fbc511f56c1`、term.display `468f33c737de`；**9 份 NO_HEAD**；均不在锁组（lock=-） | 逐份盘值：calc.ma20 `416f0903ec23`、dashboard_view `988050321bbf`、delay_feedback `b3592c523a28`、delta.gen `75e694d1dc95`、exec.order `159c54e49007`、factor.perf `52412e523438`、materializer `86ae0bdb7d04`、materializer.record `da70d4f806b8`、meta.self `e70fb13b59a5`、signal_pool `1fd697b5785b`、sink.factor `f32d2904bf30`、src.bars `8d73ec1f9615`、src.signal `37fe747cd74b`、term.display `8da88a02da44` | 原文无 before/after 键 | 原文无（`decl_after=-`） | **无 DECISION 版本记录**；仅实测盘值（raw/13 L60–73） |
| `v2/tests/test_module_switch.py` | NO_HEAD | `59e33963d335` | `-` | `-` | 无 before/after |
| `v2/tests/test_compile_elimination.py` | NO_HEAD | `46e7c6056172` | `-` | `-` | 无 before/after |
| `v2/tests/test_gate_switch_viz.py` | NO_HEAD | `ef95f24f49d3` | `-` | `ef95f24f49d3`（一致） | 仅 after 有声明 |
| `tests/test_stage2_delay_feedback.py`（DESC 描述项：meta_keys 增 modules） | — | — | — | — | 描述项，无哈希 |
| `evidence/stage2/GATE-STATUS.md` | NO_HEAD | `2cb6e7f14567` | `-` | `-` | 无 before/after；seal=OUT |

### 10.3 回退建议文本（供人类裁定；**不改 DECISION JSON、不改锁**）

共同前提：三份 DECISION 的 `rollback.method` 都写「git revert <本变更提交>」，但仓库里没有对应单独提交（raw/10/11：46 files changed 未提交；A/B/C 文件都在同一工作树改动中）→ **三份的 `git revert` 均不可照字执行**。以下文本只是建议，供人类选择/改写：

- **A 建议**：「A 被批后不回退；若需撤销，由新 DECISION 把 `v2/core/protocol.py` 的 `FORM_BIT` 改回旧位序（`OPTIONAL_FIELDS` 枚举位：state=1, subscribe=2, produce=4, timer=8, children=16），并重封。回退后果：形态号回到 8/32 错位；R13 结构判据不受影响。」（现在无 before 哈希可“还原”，只能按文字重赋。）
- **B 建议**：「B 无单独提交可 revert；若撤销，以 §10.2 的实测 before（锁/HEAD 值：canvas 9b7eca2007dc、meta_body e65da6e83c13、server 5fb7d8a738e8、index 7fa3344e6b39、terminal.js 53942abffe61、timer 8fdc706aec1a；out-of-seal 的 HEAD 值：cli 2c74a8aba51d、spawn 6b7de7a1abb3、term.display body 468f33c737de）为回退目标，由新 DECISION + 重封执行。DECISION 原文的 5 个 after 不在盘、非 HEAD，stale 仍成立；但它们**仍存在于 git 对象库的不可达 blobs**（raw/26；oid 全文见 §10.2），可 `git cat-file <oid>` 取回——**是否以这 5 个 blobs 为回退目标，由人类裁定**。」
- **C 建议**：「C 无单独提交可 revert；若撤销，以 §10.2 实测 before（assemble 5a04f3ce5c72、formation 19ecfc8b0f25、meta_body e65da6e83c13、canvas 9b7eca2007dc、index 7fa3344e6b39、terminal.js 53942abffe61）为 6 in-seal 回退目标；14 份 body.yaml 去掉 modules 块（无 DECISION before 值，需由人类裁定以实测盘值/重写为准）；移除 3 份新测试；由新 DECISION + 重封执行。DECISION 原文的 4 个 before 不在盘、非当前，stale 仍成立；但仍在不可达 blobs 中可复取（raw/26；oid 见 §10.2）——是否以之为回退目标由人类裁定。」
- 备注：旧版本“非当前且不在可达历史”，但仍存于对象库不可达 blobs（可恢复，raw/26），并非“不存在的版本”；本案仍无单独提交可 `git revert`。实际回退/重写属人类裁定与后续 DECISION，本轮不做。

### 10.4 本包自身修正记录（对应 VERDICT-23 §三 + 逐条修包要求）

1. §3.2 表「3 项与磁盘一致」→「**4 项与磁盘一致**」（server、timer、cli、spawn）。
2. 交叉引用：「见 §四」→「见 §5（④）」；「§七 列出的缺口」→「§8」（并新增 §10.1 总表）。
3. 「4 个 before 值在盘上 / git 中均不存在」→ 补 **raw/24**（p13，可达对象：86 提交 / 4002 对象 / 3352 blobs 逐个算 sha256，5 个 stale after 与 timer before 前缀 `7a597ec8b6c1` 0 命中）；A 的措辞按 raw/12 实测表述（只证父提交无文件、基线/HEAD/盘=after）；raw/23 失败尝试如实保留。**二轮（对应 VERDICT-24 §三）更正**：raw/24 只枚举**可达**对象，其 `NOT-IN-HISTORY` 标签应读作 **NOT-IN-REACHABLE（不在可达对象）**；补 **raw/26**（p15，`--batch-all-objects` 全对象库 3550 blobs：5 个 stale after 5/5 命中为 5 个**不可达（dangling）blobs**、reachable=False、可复取，oid 见 §10.2；阳控 core 文件可达命中；timer before 前缀 `7a597ec8b6c1` 在 3550 blobs 中 0 命中保留）；全包「不在 git 历史/不存在」类措辞改为「不在可达历史 + 不可达 blobs 中仍存在（可恢复）」，回退目标交人类裁定；原「不存在」表述不实，撤回。
4. 编制时刻 → `22:17–22:45`（最早 raw start 22:17:39，raw/02）；一轮修订 00:45–00:47（raw/24）；二轮修订 01:23–01:35（raw/26）。
5. 本轮自查并修正：§3.3 对 14 份 body.yaml 的 HEAD 计数原写「12 份无 HEAD、2 份有旧 HEAD」，raw/13 L60–73 实为 **9 份 NO_HEAD、5 份有旧 HEAD**（VERDICT-23 §四 亦沿用了本包此误数，特此更正；VERDICT-24 §二 9 已确认）。
6. 新增 §7.1 待裁逐条表（A process_violation 3 条、B 偏离 5 条、C 偏离 5 条、S9 A-1..A-5），§10.1 未具备清单总表、§10.2 实测 before/after 表、§10.3 回退建议文本、§0/§8 绝对句。
7. 新增 **raw/25**（p14：本包 `AUDIT-PAGE.html` file URL 渲染检查；二轮时为 title/H2 12/TABLE 12/pageerror 0/12 文本键 True，其中 BODY 字在本条历史报告中误写 17437（当时 raw/25 实测为 17456；旧件已被四轮同名覆盖，审核侧不能独立回证，见 VERDICT-27 §三 5）；第三/四轮改页后 raw/25 已重跑为 H2 13/TABLE 13/BODY 20744，见 §6 与第 10 条）、`probes/p14_auditpage_check.py`、`shots/audit-page.png`；§1 目录/复核命令块与 §6 raw 索引已补 p12/p13/p14/p15、raw/24/25/26。
8. 二轮（raw/26，p15）复得：可达对象 4002、全对象库 blobs 3550（含不可达 198、missing=0、odd_headers=0）；5 命中 blobs 的 oid、大小与 VERDICT-24 §三 所列逐项一致（2300255a 10627 / a05b65a6 17610 / 44ef40f3 2466 / f53ceaf8 13543 / b6a69271 1305），均 reachable=False、无提交引用；阳控 `d3396222318c…` reachable=True、sha256 found=True。**口径注（本包自查）**：raw/26 未打印「全对象库总对象数」；「5142 对象（可达 4002 + 不可达 1140）」系 VERDICT-24 §三/§3.1 本审独立探针 tmp_r30a 的枚举值，不归给 raw/26。
9. 本轮修正仍未改任何 DECISION JSON、PENDING-APPROVALS.json、锁、冻结文件、引擎、审批状态（只写了本文件、`AUDIT-PAGE.html`、REVSION-24（含 §5 二轮）、raw/24–26、probes p12–p15、`shots/audit-page.png`；另删除了一处我误建的 `v2/evidence/revpack-20261016/` 单文件临时探针，未涉实现）。
10. 四轮只读补证（raw/27，p16）：新增 **§10.5「前置锁转绿处理路径」**——8 MISMATCH 逐文件 B/C 归属表、`check_decision_covers` 单单调用实测、6 道闸门、内存模拟 S0–S11（未改任何仓库文件/锁/审批状态/工具；探针进程内临时替换并在 `finally` 恢复；本轮曾临时写一枚调试探针 p17，已在生成 raw/27 前删除，现不在包内）；同步更新 §10.1 第 4 行、§6 raw 索引、§1 目录与复核命令、§0 编制时刻；`AUDIT-PAGE.html` 与 `REVSION-24.md`（§7）同步；重跑 raw/25（p14：H2 13 / TABLE 13 / BODY 20744 / pageerror 0 / 12 键全 True；并更正二轮 BODY 17437 笔误，当时 raw/25 实为 17456）。
11. 五轮低度修订（VERDICT-27 §三 1–4；10:00–10:15）：① `REVSION-24.md` §3 L50 历史清单行补脚注（原写 raw/25 BODY 17437 / 体积 1967 B，四轮 08:14:14 同编号重跑覆盖；旧件已被覆盖，审核不可回证，属历史记录）；② `AUDIT-PAGE.html` raw 索引 27 行标题「锁定转绿」→「前置锁转绿」；③ 本文件 §6 raw/25 行与 HTML L176 勘误措辞收紧为「仅 BODY 17437 为笔误；H2/TABLE 12/12 当时即正确」；④ HTML 修正记录补 p17 已删披露；⑤ 依 VERDICT-27 §三 5 建议：本轮及今后重跑 raw 改用新编号保留旧件，本页渲染检查重跑写 `raw/28-auditpage-render.txt`（不改 raw/25 原件）；读数 BODY 21181 / TABLE 13 / H2 13 / pageerror 0 / 12 键全 True，退出 0；同次运行覆盖 `shots/audit-page.png`（1774054 B）。本轮同样未改锁/审批单/工具/冻结文件/引擎，未重封/提交。
12. 六轮低度修订（VERDICT-28 §三 1–4；实落 10:23:59–10:24:28）：① HTML raw/25 行补「旧件已被四轮 08:14:14 同编号重跑覆盖，审核侧不可独立回证」注（纠正五轮回信称 HTML L176 亦已注明之不符盘面）；② HTML raw/25 行首栏「05/08:14」→「08:14:14」；③ 本文件第 11 条①「二轮末」→「四轮 08:14:14」；④ `REVSION-24.md` §3 L50 脚注「该两轮 raw/25 旧件」→「该二轮旧件（raw/25）」；⑤ 按新编号建议重跑页渲染写 `raw/29-auditpage-render.txt`（保留 raw/28 与 raw/25 原件），§6 raw 索引与 §1 同步，HTML 同步，`REVSION-24.md` §9 新增。仍未改锁/审批单/工具/冻结文件/引擎，未重封/提交。
13. 七轮低度修订（VERDICT-29 §三 1–3；10:31–10:33，实落 10:31:44–10:32:55）：① HTML raw/25 行 Markdown 双星「**审核侧不可独立回证**」改为 `<b>` 标签（不再渲染星号）；② 六轮时刻窗口原写「10:24–10:35」按盘上实落改为「10:24（实落 10:23:59–10:24:28）」（本文件 §0/第 12 条、REVSION-24 §0/§9、HTML 副标题与修正记录）；③ HTML 页脚证据索引补列 VERDICT-27/28/29；④ 新编号重跑页渲染写 `raw/30-auditpage-render.txt`（保留 raw/25、raw/28、raw/29）；因落盘时间早于原写窗口「10:33–10:42」，按实更正为「10:31–10:33（实落 10:31:44–10:32:55）」后再复跑写 `raw/31-auditpage-render.txt`（保留 raw/30），§6 raw 索引与 §1（raw/01..31）同步，HTML 与 REVSION-24 §10 新增。仍未改锁/审批单/工具/冻结文件/引擎，未重封/提交。
14. 八轮低度修订（VERDICT-30 §三 1–2；11:41–11:54，实落 11:41:02–11:54:06）：① 七轮「实落」窗口按盘面统一改为「10:31–10:33（实落 10:31:44–10:32:55）」（PACK §0/第 13 条、REVSION §0/§10 标题、HTML 副标题与修正记录；此前各写「10:31:32–10:31:51」或「10:31:32–10:32:25」，均未覆盖末次写入 10:32:55 且起点无盘面物证）；② `REVSION-24.md` 「第二轮时刻笔误」→「第二次时刻笔误」；③ 新编号重跑页渲染写 `raw/32-auditpage-render.txt`（保留 raw/25、raw/28–31），§6 raw 索引与 §1（raw/01..32）同步，HTML 与 REVSION-24 §11 新增；页脚证据索引补列 VERDICT-30。仍未改锁/审批单/工具/冻结文件/引擎，未重封/提交。
15. 九轮低度修订（VERDICT-31 §三 1；12:47–13:00 预计窗）：① 八轮窗原写「11:41–11:48」未覆盖 REVSION 末笔 11:54:06（同类时刻窗问题第三次，VERDICT-31 §三 1）→ 三件统一按实改「11:41–11:54（实落 11:41:02–11:54:06）」；② 九轮起时刻写法改为「预计窗 + 实落以各件 mtime 为准」，以止同类复发；③ 新编号重跑页渲染写 `raw/33-auditpage-render.txt`（保留 raw/25、raw/28–32），§6 raw 索引与 §1（raw/01..33）同步，HTML 与 REVSION-24 §12 新增；页脚证据索引补列 VERDICT-31。仍未改锁/审批单/工具/冻结文件/引擎，未重封/提交。
16. 十轮维持态同步（VERDICT-32；13:19–13:35 预计窗）：VERDICT-32 判九轮**通过（带低度记录）、无新不实**，VERDICT-31 §三 1 关闭；§三 1 为观察级（九轮预计窗上限 13:00 被 REVSION 末笔 13:03:08 越过，按九轮约定不构成不实），九轮「实落以各件 mtime 为准」即其兜底方案，视为已被约定覆盖。本轮：① 同步 VERDICT-32 入三件；② 落定**维持态协议**——若后续复核仍为「通过（带低度记录）、无新不实」且新发现仅为时刻窗/引述残留级观察，证据包不再逐份 VERDICT 自动修订（VERDICT 由 lead 核收并在回信报告、结论并入下一轮复核基线；仅实质不实、实质漏项、人类指令或实质变更才触发新一轮包修订），协议提请审核侧背书或驳回；③ 新编号重跑页渲染写 `raw/34-auditpage-render.txt`（保留 raw/25、raw/28–33），§6 raw 索引与 §1（raw/01..34）同步，HTML 与 REVSION-24 §13 新增；页脚证据索引补列 VERDICT-32。仍未改锁/审批单/工具/冻结文件/引擎，未重封/提交。
17. 十一轮治理工具四单提案草案（VERDICT-33 回信观察 + 实质变更；14:13–14:30 预计窗）：VERDICT-33 判十轮**通过（无新发现）**并背书维持态协议 + 四护栏；其回信按护栏 ② 转入基线 1 条观察：lead 曾称「八项均需人类决策，我侧不再有可单方推进的实现项」，而 §10.5 H3 所列治理工具四独立单（(a) 多单/合并单封存；(b) R13/R17 out-of-scan 口径 + C 描述串；(c) rejected pending 处置；(d) `V2_BASELINE_LOCK` 执行方式）的**提案草案文本**属实现方可单方推进项。本轮落实：① 新增 `proposals/T1–T4-*.md` 四件草案（各含问题陈述/变更提案/批准后会发生什么/批准后仍不能宣称什么/回退/验收标准；**未登记**入 `locks/decisions/` 与 `PENDING-APPROVALS.json`、未实现、`v2/tools/lock.py` 未改；登记与签批待人类指令）；② 口径更正：起草提案文本属实现侧备料（turn-73 准则「准备审核材料可继续进行」），登记与签批属人类侧；③ 新编号重跑页渲染写 `raw/35-auditpage-render.txt`（保留 raw/25、raw/28–34），§1 目录树加 proposals 行，L184/L292/L532 加草案指针，HTML 副标题/修正记录/页脚/REVSION §14 同步。仍未改锁/审批单/工具/冻结文件/引擎，未重封/提交。（**十二轮勘误**：VERDICT-34（十一轮通过带低度记录、草案层 1 项不实）触发护栏 ① 修订——T4 前提不实全文更正为确认单；PACK L38 proposals 行尾误抄 raw 五字段头已删；T1 §6「六件」→「8 个 MISMATCH 文件」、T2 §6 after 哈希在案范围更正为 12 位前缀；四单第 4 行政治面一致。行号引用经十三轮再勘误改为按 §10.5 门/节引用，见 §10.4 第 19 条与 REVSION §15–§16。）
18. 十二轮修订（VERDICT-34 触发护栏 ①；17:08–18:30 实落，以各件 mtime 为准）：VERDICT-34（`c0b76224…`，十一轮**通过带低度记录**；包/锁/审批状态**无新不实**）判草案层 **1 项不实**——T4 §1 末句「当前执行方式（CI base sha 导出 / 本地显式导出）未经裁定，语义仅存在于代码」为假。实测：CI 导出已提交于 `.github/workflows/v2-seal.yml` L58–83（L83 写 `V2_BASELINE_LOCK` 入 `$GITHUB_ENV`，base 不可解析即 `::error::` exit 1）；本地导出于 `v2/tools/archive.py` `local_baseline_env()` L27–33；`v2/tools/lock.py` docstring L330–338 已文档化；VERDICT-10 §1.2/§1.5/§2/§3 已核并闭合 R21。本轮按护栏 ① 修订：① T4 **前提不实全文更正为确认单**（追加十二轮更正头；§1 改为实测现状陈述；§2 变更为请求人类确认/签批现行方式、无代码行为变化；§6 改为现状清单式验收）；② 行号勘误：**十二轮曾把草案依据里的绝对行号改为 L185/L293/L505/L506/L534 并自称实测确认，该映射不实**（reviewer 实测指出：当时 PACK 该处是表分隔/表头/其他行；L293 是 GATE-STATUS 条而非 lock.py 缺陷；只有 L185=治理工具缺陷为真）；根因是绝对行号随 PACK 增删行漂移（十三轮再次增行后行号又移）。**十三轮起一律改为按 §10.5 门/节名称引用**（G2/G3/G5 门、H1/H3 项、§10.5 §(1)/§(2)），不再写绝对行号；③ PACK L38 proposals 行尾误抄 raw 五字段头删除（该句属 REVSION §3 raw 清单约定，草案无 `# command/…/exit_code` 头）；④ 低度措辞：T1 §6「六件实测哈希」→「8 个 MISMATCH 文件」；T2 §6「14 份 body.yaml after 哈希在案」更正为「12 位前缀在案（raw/13 L60–73）、64 位全值待逐份登记与核验」；⑤ 观察登记：十一轮预计窗 14:13–14:30 被越过（shots 14:31:53、raw/35 14:31:54、REVSION 14:37:37），按九/十轮约定不构成不实，仅登记；⑥ §0/§1/§6 同步、REVSION §15、HTML 修正记录与 footer（raw/01–36）。仍未改锁/审批单/工具/冻结文件/引擎，未重封/提交。

19. 十三轮行号再勘误（reviewer 复核指出、lead 亲测复验；18:45–19:00 实落 18:47–18:56，以各件 mtime 为准）：**reviewer 指出十二轮「行号勘误」映射不实**——reviewer 逐行实测当时 PACK：所称 G2/G3/H3 行号实际落在表分隔/表头/其他行，L293 是 GATE-STATUS L323 条（不是 lock.py 缺陷），仅 L185=治理工具缺陷为真；lead 复验确认 reviewer 对，十二轮「实测确认」为**不实**（我侧新引入，实质不实）。根因：绝对行号随 PACK 增删行漂移（本轮新增本条后行号又整体移位，故不再写任何活行号）。本轮修复：① 四单第 4 行依据改为**按 §10.5 门/节名称引用**（T1 → §(1)/§(2) + H1；T2 → G2 门；T3 → G5 门 + H1(c)；T4 → G3 门），不再写绝对行号；② PACK 第 17/18 条与 HTML 修正记录如实改写并保留更正记录；③ §10.4 新增本条；④ REVSION §15 加更正、§16 新增；⑤ §0/§1/§6 同步（raw/01..38）；⑥ 新编号复跑页渲染写 `raw/37-auditpage-render.txt`（保留 raw/25、raw/28–36），HTML 副标题/raw/37 行/修正记录/footer（raw/01–37）同步；**同轮发现时间窗措辞 19:00–19:30 与实落 18:47 不符，改措辞后重跑为 `raw/38`（raw/37 被同轮取代，如实登记，不再引用其读数），§0/§1/§6/footer 改为 raw/01–38**。仍未改锁/审批单/工具/冻结文件/引擎，未重封/提交。
20. 十四轮引述残留同步（VERDICT-35 触发；19:00–19:20（实落以各件 mtime 为准））：VERDICT-35（12314 B / 72 行 / `ad187b43…`）判十三轮**通过（带低度记录）、无新不实**，十二轮「行号映射不实」已按护栏 ① 结清。其 §三 新发现 2 项均为引述残留级：① 四单 L4 仍写十三轮窗「19:00–19:30」，而 PACK/REVSION/HTML 已改实落窗，且四单自身 mtime 18:48:31 与自称窗矛盾；② 四单对十二轮写裸窗「17:08–18:30」未标实落（实际至 18:31:07）。本轮落实：① 四单 L4 十三轮窗改「18:45–19:00 实落 18:47–18:56」、十二轮窗改「17:08–18:30 实落，以各件 mtime 为准」（T4 同改）；② HTML 副标题十二轮窗「预计窗」→「实落」（与 PACK/REVSION 一致）；③ **删除 HTML raw 表中重复的 raw/36 行**（原有一行在 raw/35 后、一行在 raw/38 后，属我侧遗留，本轮如实记录）；④ §0/§1/§6 同步（raw/01..44）、REVSION §17 新增、HTML 修正记录与 footer（raw/01–44）；⑤ 新编号重跑页渲染依次写 `raw/39`、`raw/40`、`raw/41`（每次生成后窗措辞又改：19:10–19:25 预计窗 → 实落 19:05–19:06 → 统一为「实落以各件 mtime 为准」），随后依次重跑 `raw/42`、`raw/43`，最终写 `raw/44`（终版）——**raw/39–raw/43 同轮被依次取代，均如实登记，读数以 raw/44 为准**。仍未改锁/审批单/工具/冻结文件/引擎，未重封/提交；判定维持（人类审批材料尚未具备，暂不审签）。

21. 十五轮维持态同步（VERDICT-36；20:12–20:25 预计窗，实落以各件 mtime 为准）：VERDICT-36（`v2/evidence/audit/VERDICT-36-revpack-fourteenth-revision-review.md`，**10118 B / 77 行 / sha256 `f135bcbcd2cbf822c9191a43d7fc17fd1083c8d63187d778ee142512c6e07d79`** / mtime 19:29:27）判十四轮**通过（带低度记录）、无新不实**；十三轮遗留 2 项引述残留（四单 L4 时间窗 + 十二轮裸窗未标实落）**已结清**；HTML 重复 raw/36 行删除已核（现仅存 1 行，L187）；PACK §10.4 第 20 条在 19 之后顺序正确；§1/§6/§10.1 第 4 项、HTML footer raw/01–44、VERDICT-35 列表、REVSION §17 全同步；raw/39→44 取代链（各哈希/start/end/BODY）逐条登记准确；终版 raw/44（BODY 27782 / TABLE 13）与当前 HTML（p11 table 13）一致。其记录 1 项为**观察级（不阻断）**——十四轮因时间窗措辞反复，p14 页渲染连跑 6 次（raw/39→raw/44）；「实落 19:05–19:06」为修正链中间子窗，终窗「19:00–19:20（实落以各件 mtime 为准）」覆盖全部实落 mtime（19:04:29–19:12:36），按九/十轮约定视为已被覆盖，不另立修订项。如实披露：HTML 重复 raw/36 行为 lead 自查发现并删、V-35 未单独点名（属实现方侧遗留，非审核遗漏）。本轮除文档登记外，登记后重跑 p14：先 `raw/45`（测未含 raw/45 行、页脚仍 raw/01–44 的 HTML，同轮被取代）→ 终版 `raw/46`（含 raw/45/46 行、页脚 raw/01–46）；§1、§6 索引与 HTML footer 相应改为 raw/01–46；PACK §0、§10.1 第 4 项注、本条、REVSION §18、HTML 副标题/修正记录/footer VERDICT 列表同步 VERDICT-36。仍未改锁/审批单/工具/冻结文件/引擎，未重封/提交；判定维持（人类审批材料尚未具备，暂不审签）。

22. 十六轮 VERDICT-38 阻断项实质交付（2026-12-18 07:00–12:05，实落以各件 mtime 为准）：VERDICT-38（`v2/evidence/audit/VERDICT-38-revpack-blocker-progress-audit.md`，**6970 B / 59 行 / sha256 `b19690f7b04b746ffa1c881350cee95ee1c36cf9eacc38b8601869b389541e0e`** / mtime 06:50:04）依人类指令判证据包**阻断进度审计不通过（无实质进展）**，要求第 1–6 项各自交付实现方侧可复核工件（**第 4 项硬性**）。本轮交付：① **第 4 项（硬性）**：修复版锁工具 `v2/tools/lock_fixed_staging.py`（**363 行 / 15307 B** / sha256 `a1db23e290cbb4214c9a93ad562a3bd3d35bfe8be18ac7ce5213ce10ccb0a252`；out-of-scan 新工具，`v2/tools/lock.py` 未改、未入锁、未重封；实现 F1 逐文件归属、F2 R13/R17 out-of-scan 口径、F3 多 DECISION 并集封存、F4 `V2_BASELINE_LOCK` fail-closed）+ `probes/p17` → `raw/47`（**3449 B / 50 行**，exit 0）：S0 现状 exit 1（8 MISMATCH）→ 批 B+C + 口径修正 + 清 pending + 外部基线 → **exit 0（8/8 覆盖）**——p16 §10.5 的 S9 结论由真实现复现；② 第 2 项：`probes/p18` → `raw/48`（**4108 B / 64 行**，exit 0）：5 个 B stale after + 4 个 C before 从不可达 blobs 逐位恢复（content sha256 与声明一致）+ 重写草案 `proposals/DECISION-B-rewrite-draft.md`（**6653 B / 93 行**）、`proposals/DECISION-C-rewrite-draft.md`（**5808 B / 76 行**，均未登记）；③ 第 5 项：`probes/p19` → `raw/49`（**807 B / 18 行**，exit 0）：全量测试 3 连跑 443 passed ×3 全绿（含 e2e 预算用例；raw/01 的 1 failed 属负载抖动）；④ 第 3 项：`probes/p20` → `raw/50`（**1411 B / 26 行**，exit 0）：S9 旧断言逐字核验 + 提案 `proposals/S9-engine-change-A-B-options.md`（**9048 B / 143 行**，A/B 两案，未实现）；⑤ 第 1 项：`probes/p21` → `raw/51`（**2515 B / 36 行**，exit 0）：审批状态上卡沙盒原型（与运行数据同源渲染可行）+ 提案 `proposals/approval-status-on-canvas.md`（**7415 B / 131 行**，未实现）；⑥ 第 6 项：`probes/p22` → `raw/52`（**4393 B / 47 行**，exit 0）+ `proposals/item6-five-findings-frozen-scope.md`（**7168 B / 68 行**）：五项发现逐项冻结域归属（F1 接线/F5 路径/F2 文档面 **3 项实现方可自修**；F3/F4 补单、F2 卡面改动 **2 项需人类批准**）+ 沙盒复测（4 红框 + 2 断流复现、内存接线消 2 断流、form_*=0、单 B 6/8、单 C 6/8、B∪C 8/8、live verify exit 1、沙盒落点收 18 条 FactorEvent 记录且仓库 mtime 前后零变化）。**诚实披露**：p22 开发期两版（08:12、11:34 各一次）因路径注入未生效触碰 `v2/artifacts/factor_ma20.jsonl`（mtime 改变、内容 `8bfd885…`→空）——该路径为 `.gitignore:15` 声明的运行期输出（每次运行清空重写），非封存产物、未跟踪，无封存证据受损；终版 raw/52（11:49–50）以 mtime 前后比对证明只读。本轮仍未改 DECISION / PENDING-APPROVALS.json / `v2/tools/lock.py` / 锁 / 冻结文件 / 引擎 / body.yaml / 审批状态；新增仅 out-of-scan 工具 lock_fixed_staging.py 与包内探针/提案；未重封、未提交/合并；判定维持（人类审批材料尚未具备，暂不审签）——**全部交付均为未登记草案/仿真/沙盒，登记与签批待人类**。

23. 十七轮送审后补正（VERDICT-39 触发；2026-12-18 13:25–13:46，实落以各件 mtime 为准）：VERDICT-39（`v2/evidence/audit/VERDICT-39-revpack-sixteenth-round.md`，**10421 B / 93 行 / sha256 `98a7fa99f5fa4c4cdeef3141de6961b15dec9dd318c3e749ec313224a13795e8`** / mtime 13:45:14）判十六轮六项交付**通过（低度记录）**，第 4 项硬交付由 reviewer 独立复跑成立；同时将送审状态标为**「未清洁」**，指出三条须补：①`operators.py` 送审后有未申报改动；②`raw/54`/`p23` 属送审后补交未登记；③审核窗口内有并行 pytest 写 `factor_ma20.jsonl`。三条**均属实**，逐条补正如下。
    - **① `v2/resources/operators.py` 归属（关键，避免误读为「塞入整段阶段 2 实现」）**：`git show HEAD:` 版本仅 **145 总行 / 121 非空 / 6387 B / sha256 `65076889e7be79b7892c5634e914673b576d4e9d02a0bdd320c3de23a61a34d1`**（此 sha 按 `git show` 原始字节流计算；先前登记 `b520…` 误记，VERDICT-40 已指正），只有 4 个函数（`make_tick_source`/`make_ma20`/`make_factor_sink`/`factory`）；工作树版本 **1277 行 / 68029 B / sha256 `36cfaff81d65e1ddc42e68b9fe30c4a61aa2cfc49d76c5435e837914c59eed36`** / mtime 13:25:55，`git diff` 计 **1133 insertions / 1 deletion**。其中**本轮 F5 改动只有两处**：新增锚定块 L47–58（`_REPO_ROOT` + `_anchor_out_path`，11 行）与 `factory` 的 `sdk.sink.factor_file` 一行改为 `_anchor_out_path(...)`（即那 1 deletion）；**其余 1122 行是送审前就已存在于工作树、从未提交的阶段 2 算子实现**（`make_pool`/`make_timed_delay`/`make_drain`/`make_signal_source`/`make_exec`/`make_perf`/`make_delay`/`make_materializer`/`make_recorder`/`make_dashboard_view`/`make_dashboard_ledger`）被测试引用（`v2/tests/test_dashboard_view.py` `from v2.resources import operators` 并调用 `make_dashboard_view()`/`factory`；经核实 `runtime/spawn.py` 与 `cli/pipeline` 均**不**引用 stage-2 算子，此前的「runtime/pipeline 引用」声明不实，VERDICT-40 指正）；另须诚实标注**归因证据强度有限**：1122 行「送审前已存在」目前只有间接前置证据（stage2 tests mtime 早于 13:25 且引用 make_pool/make_delay/make_materializer/make_dashboard_view 等），**盘面无 F5 前的逐字字节快照，不能逐字证明全部 1122 行**），**不是本包之外新开的开发线，也不是送审后新增**。性质：**out-of-scan 实现方自修**（`operators.py` 不在 `seal.lock.json` 23 个封存文件内，未触碰 8 个冻结/引擎文件，改后 `lock.py status` 仍 8 MISMATCH 且文件清单逐项相同）。**披露缺失属实**：该文件的 mtime 与 diff 确实晚于送审工件（PACK 12:39 / REVSION 12:47 / raw/53 12:48）且未在送审清单与 §10.4 第 22 条登记，本条即补登记。
    - **② 补登记送审后工件**：`probes/p23_resolve_path_anchor.py`（125 行 / 4653 B / sha256 `8a98a3547da815857b0c9bd228573ae0aa2a0bde3a18b2414e36e930df699b05` / 13:26:44）→ `raw/54`（28 行 / 1652 B / sha256 `62d58d473e4dff7e0a8e04f098413ab66f30908d1d361c8d2ac6539e8140b3d1` / exit 0）；`probes/p24_verify_after_fix.py`（97 行 / 3750 B / sha256 `66f0e330e1bea2d56e83cc72b327e9cf9e87671360efd0615c4e104c630dbbf9` / 13:38:24）→ `raw/55`（36 行 / 1356 B / sha256 `eb9805b3d9fe87d0d3d331e222eb747f78ad9dcacc541600464ae088676a3e18` / exit 0）；`raw/56`（49 行 / 3031 B / sha256 `96315dae2db0ee1dc184b0fcb07e6dfc4635721ae2c6a65519c80c9f0427cdea` / exit 1，442 passed + 1 failed 预算用例）与对照 `raw/57`（14 行 / 823 B / sha256 `fa758a7c127913bc2270df4b34264899fd7d1e93013df7efa0eb154116636be6` / **exit 0，443 passed / 245.49s**）。测得的 F5 结论：`cwd=v2` 下 `factory` 解析落点=仓库根、**无双前缀 `v2/v2`**；绝对路径原样保留；`cli check`/`cli verify` 均 ok=true exit 0；锁状态零变化。
    - **③ 并发触碰的如实披露**：`v2/artifacts/factor_ma20.jsonl` 是 `.gitignore:15`（`v2/artifacts/*.jsonl`）声明的**运行期输出、git 不跟踪**；13:29–13:46 期间由本人 pytest（及与审核侧进程并发）反复写入，现 **0 B / sha256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`（空）/ mtime 13:46:21**。它**不影响** raw/52 只读性结论——raw/52 的证明窗口是其自身 11:49–50 的前后 mtime 比对；但**审核窗口内的并发写未在送审时申报，属披露缺失，此处补记**。`v2/v2/artifacts/factor_ma20.jsonl`（既存 untracked 异常路径）在修复前即存在，p23 只读检查未新建、未删除。
    - **边界**：本条仍**未改**锁 / `locks/decisions/*.json` / `PENDING-APPROVALS.json` / 正式 `v2/tools/lock.py` / 8 个冻结文件 / 引擎 / 审批状态；未重封、未提交。判定维持：人类审批材料尚未具备，暂不审签；阶段 2 未验收、暂扣；前置锁红（8 MISMATCH）；S9 未通过；32 形态部分通过/未验证；§10.1 八项未关闭。
24. 十七轮补正之二（VERDICT-40 指正后改正；2026-12-18 14:27–14:50，实落以各件 mtime 为准）：VERDICT-40（`v2/evidence/audit/VERDICT-40-revpack-seventeenth-round.md`，122 行 / 8182 B / sha256 `844cd44c22a8d16a35ec074fbea9885c0491308b18eed2efbd39aa4f38f29846` / mtime 14:25:53）判**受保护边界通过**（p24 重跑 exit 0；`cli check`/`verify` 绿；`lock.py status` 仍 exit 1、8 MISMATCH 清单逐项相同；`operators.py` 不在 23 封存集；raw/54–61 实测大小/行数/sha 与登记一致；HEAD/审批/冻结/今日提交边界未变），但判**十七轮登记仍不干净、暂不通过**，指出三处数据错误。三条**均属实，已逐条改正**：
    - **① HEAD 版 `operators.py` 实测值错误**：我此前登记 `git show HEAD:v2/resources/operators.py` = **121 行 / sha256 `b5203858…`**。独立复测真值为 **145 总行 / 121 非空 / 6387 B / sha256 `65076889e7be79b7892c5634e914673b576d4e9d02a0bdd320c3de23a61a34d1`**（该 sha 按 `git show` 的**原始字节流**计算；此前 6535 B / `b520…` 系 `Out-File` 转码后再算的误值）；`b520…` 在整个仓库与包内**无任何命中**。121 只能解释为**非空行数**。已按真值改正（PACK/REVSION/HTML 三件同口径）。
    - **② REVSION-24 的 raw/57 sha 被 ASCII 控制字符破坏**：实际字节为 `0c 61 37 35 38…`（显示成 `\fa758…`），`0x0c`（form-feed）顶掉了 `fa758…` 的首字母 `f`；同源损坏还有 `0x0b`（vertical tab，顶掉 `v2/…` 的 `v`，5 处）与 `0x08`（backspace，顶掉 `sha256 ` 后的空格后首字符，1 处），**共 7 处坏字节**。已逐字节清除并还原为正确文本（三件控制字符计数现均为 **0**）。PACK 的 raw/57 sha 本正确，故此前三件不同步，现三件 raw/54–57 的行数/大小/sha256 全部同口径。
    - **③ 归属与引用声明过宽**：我此前称那 1122 行「被 `tests`/`runtime/spawn.py`/`pipeline` 引用」不实——实测仅 `v2/tests/test_dashboard_view.py`（`from v2.resources import operators`、调用 `make_dashboard_view()`/`factory`）引用；`runtime/spawn.py` 与 `cli/pipeline` **均无** stage-2 算子调用。已收窄为「被测试引用」，三件同口径。
    - **④ 归因证据强度有限（诚实标注）**：1122 行「送审前已存在」目前**只有间接前置证据**（stage2 tests 的 mtime 早于 13:25，且引用 make_pool / make_delay / make_materializer / make_dashboard_view 等），**盘面没有 F5 改动前的逐字字节快照**，因此**不能逐字证明全部 1122 行**。本条不宣称已逐字证明，仅按间接证据归因。
    - **边界**：本条仍**未改**锁 / `locks/decisions/*.json` / `PENDING-APPROVALS.json` / 正式 `v2/tools/lock.py` / 8 冻结文件 / 引擎 / 审批状态；未重封、未提交、未合并；HEAD 仍 `84d8786d…`。判定维持：人类审批材料尚未具备、暂不审签；阶段 2 未验收、暂扣；前置锁红（8 MISMATCH）；S9 未通过；32 形态部分通过/未验证；§10.1 八项未关闭。终版渲染因本页改动重跑为 raw/62。
25. 审查口径切换后的阶段 2 实质裁决（VERDICT-42，2026-12-18 16:20 落盘；**不通过/未验收/暂扣**）：reviewer 自纠本轮起不再以「材料包字节/sha/自洽」为验收判据，改按设计文档与规范硬门禁复核实现符合性（ST2 `docs/deepseek_txt_20261211_dccfef.txt` L153–207 + `v2/docs/2-约束总表.md` 128 条）。VERDICT-42（`v2/evidence/audit/VERDICT-42-stage2-spec-gate.md`，124 行 / 10030 B / sha `45805ed05211beaa254c2d57623438465ba5a5723de490f0e777c7fb95c82e9c` / mtime 16:20）总裁决：**阶段 2 未通过 / 未验收 / 暂扣**，并明确纠正 VERDICT-41「边界干净通过」仅覆盖材料自洽、不构成 ST2 通过。独立实测缺口（以下由 lead 再次独立复核一致，均属实）：
    - **① 15 语义全过** → **不满足**：语义矩阵 `v2/evidence/stage2/r27-semantic-matrix.txt` L43/L97 实测 **S9 背压 强=0 弱=0（0 命中）**，336 测试无一声称覆盖；违 v22.0 E7「不可无视背压→流实现强制」。
    - **② 6 统一体全部由元统一体生成** → **不满足**：`v2/config/bodies/` 14 个 body 目录实测无 `tick_source`、无 `factor_calc`（0 出现），以 src.bars/src.signal、calc.ma20/factor.perf 等价映射（4/6 精确同名）；`pipeline.py` L44 仅封送固定 10 键、L53 硬编码署名 `// generator: meta.self v1.0.0`，产物署名非 meta.self 运行时事实，与 A5/E3 冲突。
    - **③ 引擎零改动** → **不满足**：实测 `seal.lock.json` 登记 `engine/timer.py`=sha `8fdc706aec1a…`，磁盘=`86ea90e315…` **不等**；`git status`=`M`（staged，未提交、无 DECISION 记录——A/B/C 与它无关）；锁层 `lock.py status` 8 MISMATCH exit 1。冻结上锁的引擎文件已被改且无审批闭环。
    - **④ 元统一体 diff=0** → **未证明**：S9→spawn/cli 接线连锁未闭合；新增 6 统一体后「meta diff=0」无对账证据。
    - **⑤ T2-8 手写 vs 生成字节一致** → **未实施**：无对照体/比对器；若按逃生口写手写对照会同时违 A5/E3/P7/R2/R3，属**待人类裁决**。
    - **⑥ 算子层门禁失效**：operators.py 整文件损坏时 `cli check` 仍 `ok:true`（U15 未实现，`test_gate_operator_layer.py` 不存在）。
    - **本条第 ① 部分之外的修复路径（reviewer 前置序列，不可跳）**：0 修治理工具七组外判删除/裁剪 changed_files → 1 裁决 S9 方向并实现认证测试 → 2 实现 U15 门禁 → 3 人类审批 A/B/C + 重封锁 → 4 裁决 ST2 命名映射与 T2-8 → 5 重跑六项回环。
    - **lead 承接声明（诚实，不虚报）**：本条所指是**真实实现级缺口**，非材料表述问题；其中绝大多数属**实现/治理欠账**，可由 lead 实现方推进；但 S9 方向裁决、ST2 命名映射是否接受等价物、T2-8 手写对照是否放行、人类审批 A/B/C、引擎 timer.py 改动去留——均属**人类裁决项**，lead 不越权自决，须待人类指示后按序推进。**本轮不虚报「已通过」、不声称缺项已修复。**
    - **边界**：本条未改锁 / `locks/decisions/*.json` / `PENDING-APPROVALS.json` / 正式 `v2/tools/lock.py`；未重封、未提交；HEAD 仍 `84d8786d…`。判定维持（依据改为规范缺口）：阶段 2 未验收/暂扣、前置锁红、S9 未通过、32 形态部分/未验证、人类审批未具备、§10.1 八项未关闭。

### 10.5 前置锁转绿处理路径（只读补证；raw/27，p16；对应 VERDICT-23 §四 4 的“处理路径建议”）

> 本节全部哈希/判据为**只读实测**或**明确标注的内存模拟**。全节未改 `locks/seal.lock.json`、未改 `locks/decisions/*.json`、未改 `PENDING-APPROVALS.json`、未改 `v2/tools/lock.py`、未重封、未写任何仓库文件。内存模拟只在探针进程内临时替换 `tools/lock.py` 的函数/锁读取对象，并在 `finally` 恢复；**不构成已实现/已批准方案**。
> 归属：**处理路径建议已由实现方给出（本节）；涉及人类裁定/审批单/工具修正的各闸门仍待人类签署，故 §10.1 第 4 项未关闭。**

**(1) 8 个 MISMATCH 逐文件归属（raw/27 §2）**

| 文件 | 锁值 12 | 盘值 12 | B 覆盖 / after | C 覆盖 / after | 判定 |
|---|---|---|---|---|---|---|
| `engine/timer.py` | 8fdc706aec1a | 86ea90e31522 | 覆盖 / MATCH | 不覆盖 | 盘值仅 B 声明；B 声明 before `7a597ec8b6c1` 在 3550 blobs 0 命中（raw/26） |
| `meta/assemble.py` | 5a04f3ce5c72 | 6810843a9952 | 不覆盖 | 覆盖 / MATCH | 仅 C |
| `meta/canvas.py` | 9b7eca2007dc | e5cb2da08906 | 覆盖 / **MISMATCH**（B after 66ac06592063） | 覆盖 / MATCH | B after stale；盘值由 C 声明 |
| `meta/meta_body.py` | e65da6e83c13 | 5c3a876c239d | 覆盖 / **MISMATCH**（72c7cb3e4e28） | 覆盖 / MATCH | 同上 |
| `seal/formation.py` | 19ecfc8b0f25 | 069722481b6f | 不覆盖 | 覆盖 / MATCH | 仅 C；seal 组 |
| `terminal/server.py` | 5fb7d8a738e8 | 938b72bb17ee | 覆盖 / MATCH | 不覆盖 | 仅 B |
| `terminal/static/index.html` | 7fa3344e6b39 | 9fac866abc49 | 覆盖 / **MISMATCH**（3199146d7e01） | 覆盖 / MATCH | B after stale；盘值由 C 声明 |
| `terminal/static/terminal.js` | 53942abffe61 | 111d7f9b1eb5 | 覆盖 / **MISMATCH**（5cfd5af1a948） | 覆盖 / MATCH | 同上 |

- A 覆盖 0/8；B 覆盖 6/8（缺 assemble、formation）；C 覆盖 6/8（缺 timer、server）；**B∪C=8/8；B∩C=4**（canvas、meta_body、index、terminal.js）。
- 结论：**没有任何一份现存审批单单独覆盖全部 8 个 MISMATCH**；B 对其中 4 个文件的 after 与盘不符（stale），盘值只由 C 的 after 声明。

**(2) 单 DECISION 封存（`seal --decision <单 id>`）判据实测（raw/27 §3，只读调用 `check_decision_covers`）**

- `check_decision_covers(A)` → 1 条：未授权 8 文件。
- `check_decision_covers(B)` → 1 条：未授权 `meta/assemble.py, seal/formation.py`（该函数遇未授权即早退；B 的 4 个 after 与盘不符在“只批 B”场景 S7 才显现为 4 条）。
- `check_decision_covers(C)` → 1 条：未授权 `engine/timer.py, terminal/server.py`（即覆盖 6/8）。
- 假设合并单 D（`changed_files=8 文件`，`sha256_after=盘值`）→ **0 条**（函数层面可行；是否允许属人类裁定）。
- 工具面：`seal` 只收一个 `--decision <id>`，按现在三份单**没有任何一份能通过封存**；即使 A/B/C 全批，单 id 封存仍不可达（S6 仍 exit 1）。

**(3) 6 道实测闸门（当前工具 / 当前状态）**

| 闸 | 触发位置（`v2/tools/lock.py`） | 现状实测（raw/27） | 需要什么才能过 |
|---|---|---|---|
| G1 8 MISMATCH | `verify()`：`diff_against_lock` 非空即回 1（L256–260） | exit 1，8 条（S0） | 先在 G0 封存 |
| G0 单 DECISION 封存 | `seal()` → `check_decision_covers(单, touched=8)`（L412–427） | A/B/C 各 1 条未授权 → 三单均不能封 | 合并重封单 D（8 文件 after=盘）**或**工具改“多单合并覆盖” |
| G2 R13/R17 out-of-scan | `verify()` L291–303：approved 单 `changed_files` 中不在 `scan()`（23 冻结文件）内的路径/描述串 → `disk_hash=None` → 「已被批准过的文件不在磁盘上（被删除）」 | 只批 B → 3 条（`cli.py`、`config/bodies/term.display/body.yaml`、`runtime/spawn.py`）；只批 C → 6 条（`config/bodies/*/body.yaml (14 份，各增 modules 块)` 描述串、`evidence/stage2/GATE-STATUS.md`、3 个 tests、`tests/test_stage2_delay_feedback.py (meta_keys 增 modules)` 描述串）；B+C → **9 条**（S3/S4/S5/S6） | 工具修正（R13/R17 只对 `scan()` 内冻结文件；C 的 glob 描述串改实路径或明确口径）**或**人类裁定口径；均需独立单 |
| G3 外部基线 | `check_lock_delta` → `baseline_lock()` 需 `V2_BASELINE_LOCK`（L340–353） | 未设 → fail-closed 1 条（S1；真 `check_lock_delta([])` 同 1 条） | 调用方提供外部基线（CI 由 base sha 导出；本地显式导出）——R21 设计，不能自行绕过 |
| G4 锁差量须批单匹配 after | `check_lock_delta` L378–391：锁中每个变化必须 ∃ approved 单 declared after == 新锁值 | 重封后锁=盘、外部基线=现锁旧值：无批准 8 条；只批 B 6 条；只批 C 2 条；**B+C 0 条**；A+B+C 0 条 | 批 B 且批 C（或合并单 D）+ 外部基线 |
| G5 pending 未清 | `verify()` L317–319：pending 非空 → exit 2；`resolve_pending` 只接受 approved 单（L153–163） | pending 3（A/B/C）；S11 批 A+B+C 但 pending A 未清 → exit 2 | 批 A（才可 resolve A）**或**人类裁定 PENDING 处置/工具改动 |

**(4) 内存模拟 S0–S11（raw/27 §5；结论：当前工具下无实现方可独行路径）**

| 场景 | 条件（S1 起 diff 已置空；S2 起“重封锁=盘扫描、外部基线=现锁旧值”） | verify exit | 红条 | 说明 |
|---|---|---|---|---|
| S0 | 现状（真 diff / 真 pending 3 / 真基线未设 / 三单全 pending） | **1** | 8 | 8 MISMATCH |
| S1 | diff={}，pending3，基线未设，无 approved | **1** | 1 | fail-closed |
| S2 | 重封/基线，无 approved，pending3 | **1** | 8 | 锁差量 8 条未经批准 |
| S3 | 只批 B，pending {A,C} | **1** | 7 | 3 条 out-of-scan + 4 条 B after stale（canvas/meta_body/index/terminal.js） |
| S4 | 只批 C，pending {A,B} | **1** | 6 | C 的 6 条 out-of-scan/描述串 |
| S5 | 批 B+C，pending {A} | **1** | 9 | out-of-scan 红仍挡 |
| S6 | 批 A+B+C，pending 空（原口径） | **1** | 9 | 三单全批+清空 pending 仍被 G2 挡 |
| S7 | 只批 B + pending 空 + 假设口径修正 | **1** | 4 | B after stale 4 条 |
| S8 | 只批 C + pending 空 + 假设口径修正 | **1** | 2 | 锁差量：timer/server 未被批单覆盖 |
| S9 | 批 B+C + pending 空 + 假设口径修正 | **0** | 0 | 口径修正+双批+清空 pending+外部基线 四条件齐 |
| S10 | 批 A+B+C + pending 空 + 假设口径修正 | **0** | 0 | 同上 |
| S11 | 批 A+B+C + pending {A} + 假设口径修正 | **2** | 1 | pending A 仍未清 |

- 注：S7–S11 的“假设口径修正”（`decision_files` 仅取 `scan()` 内 23 文件）仅用于演示剩余闸门，**不是已实现/已批准方案**；S7/S8 说明只批 B 或只批 C 都不够（B 缺 4 个盘值声明；C 缺 timer/server）；S9/S10 说明需“口径修 + B+C 双批 + 清空 pending + 外部基线已给”四条件齐才会到 0；A 是否合入不改变该结果（A 的 core 文件本来 MATCH）。

**(5) 处理路径建议（供人类裁定；本轮**未执行**任何一步）**

1. **人类审批/裁定（≥2 名非作者人类，逐项留痕）**
   - H1：DECISION-A/B/C 各自批准或否决；若否决 A，需同时给出 pending A 的处置（现工具 `pending --resolve` 只认 approved 单）。
   - H2：批准或重写 B/C 的 before/after/回退（§10.2/§10.3），或另立合并重封单 D（8 文件 after=盘值，raw/27 §3 为 0 条）；B/C 的 out-of-scan 文件与 C 的 glob/描述串如何计入，需裁口径。
   - H3：治理工具修正各独立单：(a) 封存支持多单/合并单；(b) R13/R17 out-of-scan 口径 + C 描述串处理；(c) 若否决 A，pending 处置；(d) `V2_BASELINE_LOCK` 属 R21 设计（外部基线），确认执行方式（CI base sha 导出 / 本地显式导出）或裁定改法。（四单提案草案已备 `proposals/T1–T4`，十一轮；十二轮 VERDICT-34 勘误修订：未登记、未实现，登记与签批待人类。）
2. **获准后实现方执行**：按批准单实施工具修正/写新 DECISION → 提供外部基线 → `seal --decision…` 重封 → `lock.py status` 与 `verify` 均 exit 0 → 重跑全量测试与 32 形态/S9 相关验证 → 新证据入包 → 交同一 `reviewer` 重审。
3. **本轮边界**：未改锁、未改审批单、未改工具、未重封、未提交/合并；完备判定仍以 VERDICT-26 为准（尚未达到）；本节只补实现方一侧的“处理路径建议”，**不关闭 §10.1 第 4 项**，也不改变“人类审批材料尚未具备，暂不审签 / 阶段 2 未验收 暂扣”。

4. **十六轮补证（raw/47，p17）**：修复版锁工具 `v2/tools/lock_fixed_staging.py`（out-of-scan，未入锁、未重封、未登记审批单）已把上述路径工程化——F1 逐文件归属、F2 R13/R17 out-of-scan 口径、F3 多 DECISION 并集封存、F4 `V2_BASELINE_LOCK` fail-closed 全部实现；p16 同款内存仿真在修复版工具下：现状 exit 1（8 MISMATCH）→ 批 B+C + 口径修正 + 清 pending + 外部基线 → **exit 0（8/8 覆盖）**。本节结论自 p16 的「当前工具下无实现方可独行路径」升级为「**路径存在且已工程化，唯需人类批准**」；仍不改变 §10.1 第 4 项的关闭条件（逐文件归属到已批 DECISION + 治理工具各单 + 重封后 exit 0）。

---

*（材料包结束；所有哈希/数字/文案均可在 `raw/` 对应文件或本包 probes 重跑复得。）*
