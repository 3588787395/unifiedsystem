# VERDICT-48 · 阶段 2 需求驱动审核包（r4）独立复核裁决

- 复核身份：固定 reviewer（独立审核工程师，AI，**非人类审批人**；不代人类签署）
- 复核日期：2026-12-19（UTC+8）
- 工作树：`/home/user/Doubao/chats/38461119290187010/unifiedsystem`
- 待复核包：`v2/evidence/audit-review-20261219/`
- reviewer 独立目录：`v2/evidence/audit/reviewer-20261219-r4/`
- 结构化复核记录：`v2/evidence/audit-review-20261219/reviewer-progress.json`

## 0. 阶段定性与门禁口径（用户 2026-12-18 / 2026-12-19 口径）

当前处于**程序设计 / 实现阶段**。冻结锁尚未正确造好、未经人类审核、未启用，未到用锁阶段；本轮复核**不以** `lock.py status / seal` 作为阶段 2 门禁。锁的启用、解锁及治理动作留待人类终审后按规范另行办理。本裁决不伪造审批人，不执行 seal，不改生产实现与历史裁决原件。

本裁决的「通过」依据是 reviewer 独立取证的实现/规范门禁、需求矩阵与封存备份校验；材料自洽与截图美观不替代「需求—实现—测试—证据」符合性审核。未达到全部设计文档要求前，不得宣布最终完成。

### 0.1 复核包清单与哈希（实测）

| 文件 | 实测 sha256 / 大小 |
|---|---|
| `AUDIT-REVIEW-R4.html` | `99b358984fe837522a02338dbf4abb4e12a574d3e258041b2e9e08f9511d3b3c`，219,683 B |
| `requirements.json` | `8fada9f1bee797bf80a1e1708a1b13cd531d02a49c1ea575030bd1c91d577a8f`，195 需求行 |
| `nonconformance.json` | `4498560f2db15f4a47e8eb26ea8c3713729bf16653dbbfe5fc312c1e952dd288`，NC-01–NC-10 |
| `progress.json` | `8e109eb6759d182681f25b4c29ca16b0072152193047b305010226d72afcc36f`，R1→R4 |
| 封存归档 `SEALED-PROGRESS/unifiedsystem-progress-r4-20261219.tar.gz` | `b91c8a537aace1c39eaf930ce7e88408f2c5731f7d0b7b15a0ecde680e20dec5`，786,916 B |

> 备注：任务口径中记录的 requirements.json 基线 sha 为 `99620d27…b9662b`，与上述实测值 `8fada9f1…577a8f` 不一致；reviewer 未在本轮修改该文件，差异疑似口径基线取自更早草稿。已按实测值记录，不作为 lead 虚报处理。

---

## A. 规范与设计文档依据、需求矩阵完整性与准确性

### A.1 依据文档已读

- `v2/spec.md §11`（L350–380，审核与复核规范，sha256 `24787b79b7b411ca18e61e254f5ac1d49275ca8997e61d1c4992950d222c7ca6`，与基线一致）
- `v2/docs/4-审核规范.md`（摘录 §11，内容与 spec §11 一致）
- `v2/docs/2-约束总表.md`、`docs/deepseek_txt_20261211_dccfef.txt`（ST2）、`docs/deepseek_txt_20261123_2962bd.txt`（H1–H25）、`docs/deepseek_txt_20261122_72340c.txt`（自由工作台 v2.0）、`v2/tasks.md`
- `raw/sources.json` 6 份来源文件 sha256 已逐一复核，与磁盘文件全部一致。

### A.2 约束总表条数独立复核（NC-10 / DOC-01）

reviewer 逐组解析 `v2/docs/2-约束总表.md` 表格行：

| 组 | 表头声称 | 实表行数 |
|---|---|---|
| S 系统构成 | 6 | 6 |
| L 层次与手写核心 | 10 | 10 |
| E 引擎 | 10 | 10 |
| U 统一体结构与协议 | 16 | 16 |
| K 键合/拓扑/容量 | 5 | 5 |
| M 元统一体与生成 | 11 | 11 |
| B 自举 | 6 | 6 |
| V 色身与可视化 | 11 | 11 |
| G 结界 | 7 | 7 |
| T 测试与环境 | 6 | 6 |
| A 演化/版本/审计 | 6 | 6 |
| C 完成与进度 | 5 | 5 |
| **合计** | **表头 99** | **99 硬约束行** |

- 文档顶部与摘要声称「总计 **128** 条」；实表硬约束 **99** 行，**差 29**，与 lead 的 NC-10/DOC-01 描述一致。
- 另有 C1–C9「文档间冲突与裁决」9 行（非硬约束，属裁决记录），未计入需求矩阵。
- 审核意见：29 条差额在补清前不得按 128 计数；矩阵只对实际列出的 99 条逐条负责，差额作为文档缺口跟踪（方案见 B 节 NC-10）。

### A.3 需求矩阵覆盖与字段完整性

- 需求行 **195**：约束总表 99 + 阶段2 44（6 体 + 15 语义 + 10 场景 + T2-1~8 + 5 退出门禁）+ H1–H25 25 + 自由工作台 14 + 文档一致性 1 + 审核流程 12。
- 字段完整：每行均含 `id/group/source/text/impl/test/evidence/status/opinion/plan`，无缺字段；无重复 id、无假 id。
- 状态分布（lead 登记）：已验证 134 / 部分 19 / 未覆盖 33 / 后续阶段 6 / 进行中 1 / 待reviewer 2；与 `summary`、`groups` 统计逐项一致（reviewer 独立复算无偏差）。
- 逐组抽检：
  - 已验证行引用的 impl / test 文件均存在；引用测试在全量 485 passed 中通过。
  - H1–H25 逐条回溯到 `20261123_2962bd.txt §6 验收清单`；WB-01–14 逐条回溯到 `20261122_72340c.txt §11 验收清单`，文本一致。
  - ST2 15 语义 / 10 场景对应 `dccfef.txt §2.3 L165 / L182` 清单。
  - 未发现把旧版静态协议表冒充新版设计界面；未发现虚报的已验证条目。
- reviewer 复核后状态调整：PROC-07、PROC-08 两项「待reviewer」经本轮 B 节方案审核与 E 节备份校验后转为已验证（见 `reviewer-progress.json` `row_updates`）。

### A.4 需 lead 跟进的矩阵项（非阻塞）

- `CON-V10` 意见为通用表述，建议点名 `test_pipeline_e2e.py` 链路中位数 `<25ms` 断言（已核实存在）。
- 约束总表 29 条文档缺口未收口前，矩阵口径保持「实表 99 条逐条负责」。

---

## B. 缺口与完善方案审核（NC-01–NC-10）

逐条审核 `nonconformance.json` 的 issue / opinion_and_plan；结论与复验意见落在 `reviewer-progress.json` `plan_reviews`。

| NC | 缺口 | 优先级 | reviewer 方案结论 | 要点 |
|---|---|---|---|---|
| NC-01 | H1–H25 人工界面未实现 | P0 | **通过** | 三批步骤 + 25/25 Playwright 走查 + 无 CLI-only 操作验收；复验留录屏/截图；不得以监控面板/只读视图冒充设计器。 |
| NC-02 | 自由工作台 v2.0 14 条未实现 | P0 | **通过** | 编辑数据模型→校验编译→只读观测/发布三段；14 条逐条验收；首批即交付流契约草稿与配置持久化。 |
| NC-03 | L9 最小自锁基线 ≤200 行缺失（lock.py 557 行） | P1 | **需修改** | 方向正确；需补：信任根 ≤200 行自动断言、独立信任根测试、锁 JSON 不变、复验命令入口。 |
| NC-04 | K5 软约束告警、M8 ResourceProtocol 未完整验证 | P1 | **需修改** | 需列明 M8 字段清单（key/kind/version/paramSchema/provides/requires/selfTest/describe）与断言点；不改引擎。 |
| NC-05 | A1–A6 演化/版本/审计未覆盖 | P1 | **通过** | 状态机/原子事务/变更记录/回滚演练/migration 拒绝测试 + UI H13–15 双路径；不得以审批 pending 代替实现。 |
| NC-06 | B1–B6 自举（后阶段路线） | P2 | **通过** | 阶段 4 路线 B1→B2→B3(N≥20 一致)→B4(schema 自校验)→B6(回滚演练)；当前不计阶段 2 失败。 |
| NC-07 | T2/T3 五层测试能力、先测后开发证据不足 | P2 | **需修改** | 需定义 L1–L5 每层覆盖判据、报告格式与先测后开发记录留存方式。 |
| NC-08 | G6 锁治理待人类终审 | P1 | **通过** | 边界事实：owner 人类，AI 不代签、不执行 seal；本轮不以锁为门禁。 |
| NC-09 | 旧包缺矩阵/进度/意见/封存 | P0 | **通过** | 本需求驱动包已替代旧版；旧包仅历史留存。 |
| NC-10 | 约束总表 128 vs 实表 99 差 29 | P1 | **通过** | 先判漏排或算术错误：补 29 行带出处，或修正标题/0-摘要计数；加「解析行数=声明值」自动计数校验测试。 |

**需修改方案共 3 项**：NC-03（L9）、NC-04（K5/M8）、NC-07（T2/T3）；均为验收标准/复验入口补全，不涉及推翻方向。

---

## C. HTML 交互审核包独立复核（Playwright/Chromium）

脚本：`reviewer-20261219-r4/check_html_reviewer.py`；结果：`html-review-r4.json`；日志：`07-html-render.log`（exit 0）。

| 核验项 | 独立实测 | check_audit.log 声称 | 一致 |
|---|---|---|---|
| title / h1 | 正常 / 1 | 正常 / 1 | 是 |
| h2 / 表格 / 页签 | 9 / 3 / 5 | 5 页签 | 是 |
| 外部 http(s) 资源（script[src]/link[href]/img[src]） | **0** | 外部 0 | 是 |
| 需求行渲染 | **195** | 195 | 是 |
| 缺口卡 | **10** | 10 | 是 |
| 进度轮次 | **4**（R1–R4） | 4 | 是 |
| 未覆盖筛选 | **33** 行 | 33 | 是 |
| 行检查器 | 含需求 ID/原文/出处/实现/测试/证据/意见/计划 | 检查器含出处 | 是 |
| 内嵌协议图 | 节点 14 / 边 20 / 规则 16 / 形态 32 / 外部 3 | 14 / 20 | 是 |
| R9 高亮 | dim 10、点亮 4 节点 | dim=10 | 是 |
| delay_feedback 检查器 | 含「◆ R9 打断点」`flush_delay@1s` | 含 R9 打断点 | 是 |
| pageerror / console error | `[]` / `[]` | pageerrors=[] | 是 |

- 内嵌数据一致性：`__PV_TABLE__` 与 `stage2/visual-review-20261218/raw/protocol-visual.json` 逐对象相等；内嵌 `REQ/PROG/NC` 与 `requirements.json`/`progress.json`/`nonconformance.json` 一致（195 / 134 / 10 核对为真），非静态占位。
- 内嵌 `design-view.js` 与生产源码逐行一致（仅嵌入时前后各补一个空行）；`design-view.css` 完整内嵌。
- 自包含：无 `<link>`；唯一 http 字符串为 SVG 命名空间标识符 `www.w3.org/2000/svg`，不发起网络请求。

---

## D. 实现 / 测试 / 门禁独立复跑

全部在 reviewer 目录留存命令、exit code 与原始输出摘要，均 exit 0。

| 命令 | 独立实测 | 日志 |
|---|---|---|
| `python3 -m pytest v2/tests -q` | **485 passed in 99.37s** | `01-pytest-full.log` |
| `python3 -m pytest v2/tests/test_stage2_delete.py v2/tests/test_backpressure_s9.py v2/tests/test_protocol_visual.py -q` | **33 passed in 8.27s** | `02-focus-tests.log` |
| `python3 v2/evidence/audit/s27-semantic-matrix.py` | 25 行（S1–S15/SC1–SC10），**S9 强=14**，缺失 0 | `03-semantic-matrix.log` |
| `python3 v2/tools/loc.py` | engine 332 / meta **573** / seed 157 / formation 286 / body_form 104 / stub 27，全 OK | `04-loc.log` |
| `python3 v2/cli.py check` | ok=true、problems=[]、`operator_layer.checked=14` | `05-cli-check.log` |
| `git diff --stat HEAD -- v2/engine` / `git status --short -- v2/engine` | 空（engine 零改动） | `06-engine-zero.log` |

与 r4 lead 日志（`lead-20261219-r4/01-pytest-full.log` 485 passed 111.32s、`05-focus-tests.log` 33 passed、loc 全 OK、cli ok=true）逐项一致；未发现回退。

---

## E. 封存备份独立校验与恢复测试

### E.1 归档校验

- `sha256sum -c ARCHIVE.sha256`：**OK**（日志 `08-backup-sha.log`）。
- 归档 sha256 `b91c8a53…0dec5`、786,916 B，与 `SEAL-MANIFEST.json` 的 `archive_sha256/archive_bytes` 一致。
- Manifest 清单 **153** 文件；解包到 `/tmp/restore-r4-20261219` 后逐文件 sha256 复核：**缺失 0、哈希不一致 0**。
- 归档内 **无 `v2/locks/` 条目**；`v2/seal/*` 为阵法/色身源码，非锁治理文件。备份是进度档案，不写 `seal.lock.json`、不替代审批、不构成锁启用。
- `RESTORE.md` / `backup-status.html` 记载的文件数、字节、sha 与实测一致。

### E.2 恢复测试

- 按 `RESTORE.md` 在 /tmp 恢复目录运行：`python3 -m pytest v2/tests/test_protocol_visual.py -q` → **7 passed in 1.04s**（日志 `09-restore-test.log`）；恢复副本测试文件 sha 与工作树一致。
- 备注：解包文件时间戳固定为 08:00:00，仅触发 tar future-time 警告，不影响内容与哈希。

---

## F. 进度记录与边界核对

### F.1 进度一致性

- `progress.json`：total 195、verified 134、percent 68.7；与 `requirements.json` 行统计独立复算一致；分组聚合无偏差。
- 轮次 R1→R4：R1 VERDICT-42、R2 VERDICT-44/45、R3 VERDICT-47、R4 VERDICT-48（待出）。R4 进展相对旧包为实质重建：补齐需求矩阵、进度记录、缺口意见与封存备份。
- reviewer 复核后口径：已验证 **136**、部分 19、未覆盖 33、后续阶段 6、进行中 1、待reviewer 0；进度 **136/195 = 69.7%**（见 `reviewer-progress.json` `summary`）。

### F.2 历史裁决 / 锁 / 审批未改动（实测 sha256）

| 对象 | 实测 sha256 / 状态 |
|---|---|
| VERDICT-42 | `45805ed05211beaa254c2d57623438465ba5a5723de490f0e777c7fb95c82e9c` |
| VERDICT-43 | `4f8ffee23858b544d711e908de5a227d5a509fe75e951362ed2ad861c0c5a6d1` |
| VERDICT-44 | `66a0c6f83dc29bc16a1c9cfc4c25cca9716a4afce7a735518fab871431792660` |
| VERDICT-45 | `f0a93623bd70d6e94a3c8df7121da8dbdb91b56d384a0f5c4dafee265a8441ca` |
| VERDICT-46 | `c763bc29a795e2179405bb0507ffddc12d27997d11249cacc5b42e41113445a7`（与基线一致） |
| VERDICT-47 | `113b6d3f95fba7986f8859420a77698c8a32c827b2d9ec892972619cdc96df0f`（与基线一致） |
| `v2/locks/seal.lock.json` | 2318 B，`6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890`（未改） |
| 审批 JSON | 3 项 pending，`approvers=[]`、无 signer；未执行 seal |
| 生产实现 | `v2/engine` 零改动；reviewer 仅在独立目录与本裁决/结构化记录内写入，未改生产代码、未改 lead 的 requirements/nonconformance/progress JSON、未改历史证据与 revpack。 |

---

## 结论

**阶段 2 实现/规范侧复核通过，供人类终审。**

依据：需求矩阵 195 行字段完整、来源可溯、状态与分组统计自洽；全量 485 passed、focus 33 passed、矩阵 S9=14、loc 与 operator_layer 达标、engine 零改动；HTML 自包含、5 页签、195 行/10 缺口/4 轮/内嵌协议图 14/20 与 R9 高亮、断点检查器实测一致，pageerror=[]；封存备份 153 文件哈希全对、恢复测试 7 passed、未写锁；历史裁决与锁/审批未改。

**仍需继续收口的开放缺口（不构成本轮阻塞，但未完成前不得宣布最终完成）**：H1–H25 完整人工界面、自由设计工作台 v2.0、L9 信任根、K5/M8、A1–A6 演化审计、T2/T3 分层测试报告、约束总表 29 条文档缺口；NC-03/04/07 三项方案需补全验收标准与复验入口。

**边界说明**：当前为程序设计/实现阶段，锁尚未正确造好、未经人类审核、未启用；本轮不以 `lock.py status/seal` 作为门禁。人类终审通过后，锁的启用、解锁与治理按规范另行办理；本裁决由 AI 独立审核工程师出具，不构成人类签署。

### 需人类终审的最小动作

1. 打开 `AUDIT-REVIEW-R4.html`，抽查需求矩阵筛选/检查器、NC 缺口卡、进度轮次与内嵌协议设计界面。
2. 核对 reviewer 目录独立复跑记录（485/33/loc/cli/备份恢复）与本裁决 D、E 节数字。
3. 确认开放缺口与 3 项「需修改」方案的后续安排后，由人类按规范办理终审签署与后续锁治理；reviewer 不代签。

### 复核证据索引

- 独立目录：`v2/evidence/audit/reviewer-20261219-r4/`
- 日志：`01-pytest-full.log`、`02-focus-tests.log`、`03-semantic-matrix.log`、`04-loc.log`、`05-cli-check.log`、`06-engine-zero.log`、`07-html-render.log`、`08-backup-sha.log`、`09-restore-test.log`
- 结构化记录：`v2/evidence/audit-review-20261219/reviewer-progress.json`（`row_updates` 4 条、`plan_reviews` 10 条）
- 复核包：`v2/evidence/audit-review-20261219/AUDIT-REVIEW-R4.html`（sha256 `99b35898…11d3b3c`）

---

## 方案复审补充（2026-12-19 · R4-R）

> 本小节为第二轮独立复审追加，**不改动**上文第一轮结论；仅就 lead 按 reviewer 上轮「需修改」意见重建后的 3 个方案、更新包哈希与边界状态作记录。本轮复核对象为修订后的方案与审核包，不代行人类终审，不执行 seal，不修改生产实现、锁/审批 JSON、VERDICT-42–47 及 lead 的 requirements/nonconformance/progress/HTML。

### 1. 更新包哈希独立核对（实测 sha256）

| 文件 | lead 声明 | 实测 | 大小 | 一致 |
|---|---|---|---|---|
| `AUDIT-REVIEW-R4.html` | `e57eb8ecbf9c264f858e45921e0a76dec584956c6255a908b45a4eb10c5a0682` | `e57eb8ecbf9c264f858e45921e0a76dec584956c6255a908b45a4eb10c5a0682` | 264,611 B | 是 |
| `requirements.json` | `f80d997952fd654b7aa8ab510af5714d1234124cd599b0b92eb0b79d7eb9c234` | `f80d997952fd654b7aa8ab510af5714d1234124cd599b0b92eb0b79d7eb9c234` | — | 是 |
| `nonconformance.json` | `fc18ec2d4ab9779dfba7cebacd313738af8a8326f0e526ab19dd5bfa79febde4` | `fc18ec2d4ab9779dfba7cebacd313738af8a8326f0e526ab19dd5bfa79febde4` | — | 是 |
| `progress.json` | （未声明） | `8df648dad1ffe5cf3381cf2b7f57e44d8ab8f174398d9d571411e6215d474eff` | — | 记录实测 |
| 基线封存 `SEALED-PROGRESS/unifiedsystem-progress-r4-20261219.tar.gz` | `b91c8a537aace1c39eaf930ce7e88408f2c5731f7d0b7b15a0ecde680e20dec5` | `b91c8a537aace1c39eaf930ce7e88408f2c5731f7d0b7b15a0ecde680e20dec5` | 786,916 B | 未改动 |

### 2. 更新包独立复跑 / Playwright 复核

独立脚本 `v2/evidence/audit/reviewer-20261219-r4/check_html_recheck.py`，结果 `html-review-r4-recheck.json`；复核日志编号 10–15。

- HTML：5 页签、外部 http 资源 **0**、无 `<link>`/img；内嵌需求 **195** 行、缺口卡 **10**、进度 **5** 轮（R1/R2/R3/R4/R4-R）；已验证筛选 **136** 行、未覆盖筛选 **33** 行；`PROC-07`、`PROC-08` 各 1 行且状态已验证；检查器含出处/实现/测试/证据。
- 内嵌数据与 `requirements.json`/`nonconformance.json`/`progress.json` 逐项相等（req / verified 136 / total 195 / nc 10 / rounds 5 全部匹配），非静态占位。
- 内嵌协议设计界面：**14 节点 / 20 边 / 16 规则 / 32 形态 / 3 外部端口**；R9 点击 dim **10**、点亮 **4**；`delay_feedback` 检查器含「◆ R9 打断点」与 `flush_delay@1s`；**pageerror=[]、console error=[]**。
- 门禁复跑：全量 **485 passed in 98.99s**；focus（delete+S9+protocol）**33 passed in 8.17s**；语义矩阵 25 行、**S9 强=14**、缺失 0；loc engine 332 / meta 573 / seed 157 / formation 286 / body_form 104 / stub 27 全 OK；`cli.py check` ok=true、problems=[]、`operator_layer.checked=14`；`v2/engine` diff/status 为空。
- 矩阵并入核对：4 条 reviewer `row_updates`（PROC-07、PROC-08 转已验证；CON-V10 点名 `test_pipeline_e2e.py` 中位数 <25ms 断言；DOC-01 记录 99/128/差 29）已并入；状态统计 已验证 136 / 部分 19 / 未覆盖 33 / 后续阶段 6 / 进行中 1 / 待reviewer 0，合计 195，进度 **69.7%**；`progress.json` groups 合计 195、verified 136 与矩阵一致。

### 3. 三个修订方案复审结论

| NC / 方案 | 上轮 | 本轮结论 | 独立核对要点 |
|---|---|---|---|
| NC-03 / PLAN-L9（信任根 ≤200 行） | 需修改 | **通过** | ①`test_lock_trust_root_budget` 自动断言信任根模块（去注释/空行）≤200 行；②独立信任根测试覆盖哈希校验、审批基本校验、拒绝篡改/缺失审批；③`seal.lock.json` sha 保持 `6c42de22…ac22890`；④复验命令 `pytest v2/tests/test_lock_trust_root.py -q` + `loc.py` + `sha256sum seal.lock.json` 已列。 |
| NC-04 / PLAN-K5 + PLAN-M8 | 需修改 | **通过** | K5：`test_k5_soft_warning.py` 断言超阈值产生告警（code/message/节点 id）且不阻断生成；M8：8 字段 `key/kind/version/paramSchema/provides/requires/selfTest/describe`，`test_resource_protocol.py` 断言五类资源 schema 8 字段齐全、`selfTest()/describe()` 每类可调用、`lookup` 仅走协议元数据，不改引擎；复验命令已列。 |
| NC-07 / PLAN-T2 + PLAN-T3 | 需修改 | **通过** | L1 黑盒 / L2 镜像 / L3 注入 / L4 白盒 / L5 时间旅行五层判据已定义；报告固定 `v2/evidence/test-layers/{round}.json`，字段 `{layer, requirement_ids[], tests[], passed, failed, evidence}`；验收 `test_layers_report.py --check` 五层各 ≥1 通过、无空层；T3 先写测试（文件头/docstring 标注需求 ID）并留存日志/时间戳，复验检查测试早于实现且记录留档。 |

**保留意见（非阻塞，不改变本轮通过结论）**：
- 三个方案对应的验收测试与工具（`test_lock_trust_root.py`、`test_k5_soft_warning.py`、`test_resource_protocol.py`、`test_layers_report.py` 及 `v2/evidence/test-layers/`）目前**尚不在磁盘上**；`lock.py` 仍 557 行、CON-K5/M8/T2/T3 仍为部分、CON-L9 仍未覆盖。**方案通过 ≠ 缺口关闭**：须在后续轮次按方案落地实现与验收测试，并实际跑通上述复验命令、留存证据后，才能把对应需求行转为已验证并关闭 NC。
- 非阻塞建议：PLAN-T3 的复验当前依赖人工核对文件时间戳与留档，后续可补一条自动化「先测后开发」顺序检查入口。

### 4. 边界复核（未改动）

- `v2/locks/seal.lock.json`：2318 B，sha256 `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890`，未改。
- 审批 JSON：3 项（A-form-bit-order / B-ui-forced-visualization / C-module-switch-compile-elimination-syncviz）仍 pending，`approvers=[]`、无 signer；未执行 seal。
- VERDICT-42–47 sha 未变：46 `c763bc29…3445a7`、47 `113b6d3f…96df0f`（其余 42/43/44/45 见上文 F.2 表）。
- 基线封存 `b91c8a53…0dec5` 未被改动；最终版封存与说明按 lead 计划在方案复审通过之后另行办理，本轮未写锁、未伪造人类审批。

### 5. 本轮复审口径

plan_reviews 统计：**10 项通过 / 0 项需修改**（NC-01–NC-10 全覆盖）。阶段 2 实现/规范侧复核仍为「**通过，供人类终审**」；H1–H25 完整界面、自由工作台 v2.0、L9、K5/M8、A1–A6、T2/T3 分层报告、约束总表 29 条文档缺口等开放项未收口前，不得宣布项目最终完成。锁未造好、未经人类审核、未启用，本轮不以 `lock.py status/seal` 作为门禁；人类终审与后续锁启用/解锁治理另行办理。

---

## 最终包复建哈希核对（2026-12-19 · R4-F）

> lead 于 00:55:15 重建最终审核包（嵌入 R4-R 复核结果）。reviewer 对当前最终包做快速独立复核，本小节为追加记录，不改前文；仍不代行人类终审、不执行 seal、不修改生产实现、锁/审批 JSON、VERDICT-42–47 及 lead 的 requirements/nonconformance/progress/HTML。

### 1. 最终包哈希实测（声明值 vs 实测）

| 文件 | lead 声明 sha256 | 实测 sha256 | 大小 / 时间 | 一致 |
|---|---|---|---|---|
| `AUDIT-REVIEW-R4.html` | `9450fcdc0166ec4664f7aba6f7fdca0cc58bbbc9e6404b53a60ac77ca7413c5a` | `9450fcdc0166ec4664f7aba6f7fdca0cc58bbbc9e6404b53a60ac77ca7413c5a` | 281,250 B / 00:55:15 | 是 |
| `requirements.json` | `355a5856f2b1452e0750326afc1d25a16ffc1fd537ea5194c0e4d0570c081eaf` | `355a5856f2b1452e0750326afc1d25a16ffc1fd537ea5194c0e4d0570c081eaf` | — | 是 |
| `nonconformance.json` | `820cec774c5045320c8ba8bc59e159dde4147e465f6b1f6060f4cb872626cf2a` | `820cec774c5045320c8ba8bc59e159dde4147e465f6b1f6060f4cb872626cf2a` | 17,949 B | 是 |
| `progress.json` | `8df648dad1ffe5cf3381cf2b7f57e44d8ab8f174398d9d571411e6215d474eff` | `8df648dad1ffe5cf3381cf2b7f57e44d8ab8f174398d9d571411e6215d474eff` | 自 R4-R 未变 | 是 |

> 说明：上文「方案复审补充」记录的 `e57eb8ec…/f80d9979…/fc18ec2d…` 是 R4-R 复核时版本；最终包复建后由上表 `9450fcdc…/355a5856…/820cec77…` 替代，旧哈希仅作历史版本记录。

### 2. 数据与界面独立复核（Playwright / JSON）

- 矩阵：**195** 行、无重复 id；状态 已验证 **136** / 部分 19 / 未覆盖 **33** / 后续阶段 6 / 进行中 1 / 待reviewer 0，进度 **69.7%**；`progress.json` groups 合计 195、verified 136，与矩阵一致；缺口卡 **10**、进度轮次 **5**（R1/R2/R3/R4/R4-R）。
- 内嵌数据与 `requirements.json`/`nonconformance.json`/`progress.json` 逐项相等（req 195 / verified 136 / total 195 / nc 10 / rounds 5 全部匹配），非静态占位。
- 独立 Chromium 打开：外部 http 资源 **0**、无 `<link>`/img；`PROC-07`、`PROC-08` 各 1 行且已验证；检查器含出处/实现/测试/证据；内嵌协议图 **14 节点 / 20 边 / 16 规则 / 32 形态 / 3 外部端口**；R9 点击 dim **10**、点亮 **4**；`delay_feedback` 含「◆ R9 打断点」与 `flush_delay@1s`；**pageerror=[]、console error=[]**。
- 门禁复跑：focus（delete+S9+protocol）**33 passed in 7.89s**；loc engine 332 / meta 573 / seed 157 / formation 286 / body_form 104 / stub 27 全 OK；`cli.py check` ok=true、problems=[]、`operator_layer.checked=14`；`v2/engine` diff/status 为空。全量 485 passed（R4-R 实测 98.99s）在 engine 零改动后无回退。

### 3. 内容保留与虚报 / 回退核对

- R4-R 复审后的 3 个修订方案仍在最终包：NC-03 PLAN-L9（≤200 行预算断言、独立信任根测试、锁 JSON 不变、复验命令）、NC-04 PLAN-K5/PLAN-M8（告警 code/message/节点 id 不阻断；8 字段清单与 selfTest/describe/lookup 断言）、NC-07 PLAN-T2/PLAN-T3（L1–L5 判据、`test-layers/{round}.json` 报告格式与字段、`--check` 验收；T3 先测后开发留痕）验收点、字段清单、报告格式与复验入口完整保留，无自相矛盾或空话。
- reviewer 的 4 条 `row_updates` 已并入：PROC-07、PROC-08 转已验证；CON-V10 点名 `test_pipeline_e2e.py` 中位数 <25ms 断言；DOC-01 记录 99/128/差 29。抽检 15 行已验证条目，引用的 impl/test 文件均存在、引用测试在通过集中；未发现新增虚报、错标或回退。
- 保留意见不变：上述验收测试/工具（`test_lock_trust_root.py`、`test_k5_soft_warning.py`、`test_resource_protocol.py`、`test_layers_report.py`、`v2/evidence/test-layers/`）尚不在磁盘；**方案通过 ≠ 缺口关闭**，须落地实现并跑通复验后才能转已验证、关闭 NC。

### 4. 边界复核（未改动）

- `v2/locks/seal.lock.json`：2318 B，sha256 `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890`，未改。
- 审批 JSON：3 项（A-form-bit-order / B-ui-forced-visualization / C-module-switch-compile-elimination-syncviz）仍 pending，`approvers=[]`、无 signer；未执行 seal。
- VERDICT-42–47 sha 未变：46 `c763bc29…3445a7`、47 `113b6d3f…96df0f`（42/43/44/45 见上文 F.2 表）。
- 基线封存 `b91c8a53…0dec5`（786,916 B）未改动；lead 未改写本裁决 `VERDICT-48-requirement-audit.md` 与 `reviewer-progress.json`（内容 sha 与上一轮记录一致）。

### 5. 最终包核对结论

最终包哈希与实测一致，数据 195 / 136（69.7%）/ 33 / 10 / 5 自洽，内嵌与 JSON 一致，界面无报错、无外链，R4-R 方案修订与 4 条 row_updates 完整保留，无新增虚报或回退，边界未改。结论维持：**阶段 2 实现/规范侧复核通过，供人类终审**；开放缺口收口前不得宣布最终完成，锁未启用、本轮不以 `lock.py status/seal` 作为门禁，人类终审与后续锁治理另行办理。
