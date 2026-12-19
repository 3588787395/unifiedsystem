# VERDICT-41 · revpack 第十七轮补正复核

- 审阅人：reviewer（独立审核员）
- 审阅时段：2026-12-18 14:40–15:05（+08:00）
- 范围：核验 lead 对 VERDICT-40 三条勘误的落地情况，以及「十七轮边界干净」主张。
- 方法：独立读取盘面；测量字节/行数/sha256/mtime；独立复跑 p24；检查登记文本与控制字符。未修改任何被审工件、锁、审批单或实现文件。

---

## 〇、总体裁决

**判定：通过（低度记录）。**

VERDICT-40 指出的三项数据错误——HEAD 版 `operators.py` 实测值、REVSION-24 的 raw/57 sha 控制字符损坏、operators 归属与引用声明过宽——已全部正确改正并如实登记于 PACK §10.4 第 24 条、REVSION §21 与本次 HTML。受保护边界不变量与 F5 路径回归经独立复跑仍成立。本轮补正未引入新的不实；仅保留 1 处不影响文件身份/哈希正确性的观察级文字问题（见 §五）。

维度判定：

1. **受保护锁/冻结/审批/HEAD/引擎边界：通过。**
2. **F5 路径修复回归（cli check/verify 绿、锁状态零变化）：独立复跑通过。**
3. **三件同步文件测量与登记一致性：通过。**
4. **勘误落地（HEAD 值、控制字符、引用声明、证据强度）：通过。**
5. **十七轮「边界干净」：通过（低度记录）**——“边界干净”指锁定/审批/冻结/引擎/HEAD/提交四轴未变、登记无数据错误、自指无残留；不涵盖「实现性自修的范围归属是否完全可逐字证明」（该点已诚实标注为间接证据，见 §四）。

维持：人类审批材料尚未具备、暂不审签；阶段 2 未验收、暂扣；前置锁红（8 MISMATCH、exit 1）；S9 未通过；32 形态部分通过/未验证；§10.1 八项未关闭。

---

## 一、三件同步文件独立测量

| 文件 | 实测字节 | 实测行 | sha256 | mtime | 自身 sha 命中 | 控制字符 |
|---|---|---:|---|---|---|---|
| REVIEW-MATERIAL-PACK.md | 116685 | 590 | `1780fadc8e2cc3ed8065a8294ec9e3527af07087a8623fd78f6e8e65212a2fec` | 14:39:28 | 0 | 0（0x08/0x0b/0x0c/0x1b 计 0） |
| REVSION-24.md | 72978 | 305 | `b9f25e3b5e278cade9d6a9e0a6a43f083970b7bec9e92c46447917f537893194` | 14:39:34 | 0 | 0 |
| AUDIT-PAGE.html | 77208 | 376 | `3aa892e04078463628ae1bacc4257b5b7cd7146c1cbe128d7d1c6678fc2b5b64` | 14:38:55 | 0 | 0（0x08/0x0b/0x0c/0x1b 计 0） |

全部与 lead 报告一致；文件自身 sha 未嵌入（自指 0 命中）；三件均无 0x08/0x0b/0x0c/0x1b 等控制字节残留（0x0d CR、0x0a LF、0x09 tab 为正常文本换行除外）。

---

## 二、勘误①：HEAD 版 `operators.py` 实测值

独立执行 `git show HEAD:v2/resources/operators.py`（原始字节流）：

- **6387 B / sha256 `65076889e7be79b7892c5634e914673b576d4e9d02a0bdd320c3de23a61a34d1`**
- **145 总行 / 121 非空 / 仅 4 个函数**（make_tick_source / make_ma20 / make_factor_sink / factory）

与 VERDICT-40 判定一致，即 lead 先前登记 `121 行 / sha256 b5203858…` 是错的：`b520…` 在整个仓库与包内 0 命中。三件现均登记正确值并注明 `b520…` 系出 `Out-File` 转码误算。121 解释为非空行数。**改正成立。**

---

## 三、勘误②：REVSION-24 的 raw/57 sha 控制字符损坏

- 先前 `REVSION-24.md` 含 2 个 form-feed（0x0c），其中 raw/57 sha 实际为 `0c 61 37 35 38…`，即 `\fa758…`，首字符被顶掉。
- lead 披露同源损坏另有 0x0b（顶掉 v，5 处）与 0x08（1 处），合计 7 处坏字节。
- 实测现三件：0x08 / 0x0b / 0x0c / 0x1b 计数均为 **0**；raw/57 sha 现三件一致为 `fa758a7c127913bc2270df4b34264899fd7d1e93013df7efa0eb154116636be6`（与 raw/57 原件一致）。HTML 已补齐 raw/54–57 行数/大小/sha256，同口径。**改正成立。**

---

## 四、勘误③：归属与引用声明 + 证据强度

- 独立确认：`runtime/spawn.py`、`cli/pipeline` 对 stage-2 算子（make_pool 等）**0 命中**；唯一引用为 `v2/tests/test_dashboard_view.py`（`from v2.resources import operators`，调用 `make_dashboard_view()`/`factory`）。
- 三件均已把「被 tests/runtime/spawn.py/pipeline 引用」**收窄为「被测试引用」**，并注明原 runtime/pipeline 声明不实。
- 证据强度：三件如实标注 1122 行「送审前已存在」**仅具间接前置证据**（stage2 tests mtime 早于 13:25 且引用相关算子），**盘面无逐字字节快照，不能逐字证明**。不再宣称已证明。**改正与诚实标注成立。**

---

## 五、保留的观察级问题（不阻塞本次通过）

`AUDIT-PAGE.html` 中「补正 **후** 首渲染」有一处韩文音节 `후`，应为中文「后」；PACK / REVSION 对应用语为「后」，正确。该处不影响文件字节身份（哈希按现字节计算正确、登记无误）、不构成不实声明（控制字符已清零，声明「控制字符计数 0」成立；这是一个 Unicode 文本字符被误替换，而非字节级控制符）。为保持「三件同口径」，建议下一轮顺手将 HTML 该处 `후` 改正为「后」并重测，但**不阻塞**本次边界/数据干净判定。

---

## 六、渲染链与终版

- 独立测量 raw/58–63 均为 2059 B / 39 行：
  - raw/61 `5cb1aace…`、raw/62 `76be8b28…`、raw/63 `a24b70d5…`；
- raw/63 原件实测：BODY LEN **34927** / TABLE 13 / H2 13 / pageerror 0 / 12 text keys True / exit 0，与 lead 及 PACK/REVSION/HTML 登记一致。HTML 与 REVSION 均明确以 **raw/63 为终版**（raw/62 为同轮被取代的中间渲染）；页脚为 raw/01–62（渲染件自身不回填序号行，符合约定）。终版指针一致。

---

## 七、受保护边界不变量（复测）

| 项 | 实测 |
|---|---|
| HEAD | `84d8786d6f71187d2a5e7789d5ea62717f2774e0` 未变 |
| 今日提交 | 无（2026-12-18 00:00 起 0 提交） |
| `seal.lock.json` | 2318 B / `6c42de22…` / 12-13 15:05:32 未变 |
| `PENDING-APPROVALS.json` | 1664 B / `3acc7e6b…` / 02:27:39 未变 |
| `v2/tools/lock.py` | 21266 B / `4490d6913c3bb05f…` / 18:08:31 未变 |
| 8 个冻结文件 | mtime 与内容均未变 |
| `operators.py`（工作树） | 1277 行 / 68029 B / `36cfaff8…` / 13:25:55，未再改动 |
| 提交/重封/审批 | 未发生 |

---

## 八、p24 独立复跑

再次独立执行 `probes/p24_verify_after_fix.py` exit 0：

- `cli check` exit 0、ok=True、rules=0、forms=16；
- `cli verify` exit 0、ok=True、mismatches=[]；
- `lock.py status` exit 1、8 个 MISMATCH（timer / assemble / canvas / meta_body / formation / server / index.html / terminal.js），与修复前逐项相同；
- `operators.py` 不在 23 文件封存集（改动不新增 MISMATCH）。

结论与 PACK/REVSION 登记一致，F5 修复未破坏 check/verify、未改变锁状态。

---

## 九、对本轮应做而未做的说明

本条为审核对实现本身的限制，非对登记的错误指控：
- F5 只改 out-of-scan 的 `operators.py` 锚定与 factory 一行；其正确性已由 raw/54（路径锚定）/ raw/55（回归）验证。
- 但**完整的 F5 功能验收仍需阶段 2 认定范围内的人类裁定**；本裁决不改变阶段 2 未验收/暂扣、前置锁红、S9 未通过、人类审批材料未具备之判定。

---

## 十、审核披露

本轮只新增本 VERDICT-41 与 `v2/evidence/audit/tmp/m41a–m41e.py` 只读测量脚本；未改 PACK/REVSION/AUDIT-PAGE/raw/probe/实现/锁/审批文件。p24 复跑为只读；未写真实锁。
