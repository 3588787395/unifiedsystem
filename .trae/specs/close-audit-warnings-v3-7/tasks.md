# close-audit-warnings-v3-7 任务清单

> 前置：spec.md 经唯一指定审核工程师审规范**通过后**方可执行任何任务（铁律）。
> 每任务循环：实现 → lead 一手验证 → 发审 → 裁决通过 → 勾选 → 提交。勾选时点＝裁决通过后。
> 验收判据自包含于各卡；doc 锚点均为四文档逐字行号。

## Task 1（P1/H28）：CLI 定义入口（批量/脚本/CI）

- 审核行：C-10（audit :94）、C-27（audit :111）。doc 锚点：C:170–179（:175「批量/脚本/CI｜走 Definition API；无旁路」、:179「无入口可绕过管线」）、C:355、D:255–259。
- 实现面：新增 `config/cli.py`（`python -m config.cli`）；子命令 `create/update/delete/validate/test/generate/publish/rollback/lifecycle`，全部直调 `config/definition_store.py`、`bodies/gate.py`、`bodies/tester.py`、`bodies/generator.py` 既有函数（与 HTTP 处理器同一代码路径，无旁路、无平行实现）；expectedVersion 强制；审计经既有 AuditBody 落盘。不改 engine/、ui/。测试 `tests/test_task_h28_cli.py`（子进程级）。
- 验收判据：
  1. 未过四门禁定义 `publish` → 退出码 ≠ 0，stderr 含门禁阻断原因，releases/ 无新版本；
  2. 已 Tested 定义 → 退出码 0，`releases/<version>.json` 存在且审计新增 publish 一条；
  3. monkeypatch `config.definition_store` 发布函数计数器，经 CLI 调用 → 计数 +1（同一管线证明）；
  4. `rollback` → 版本回退＋审计留痕；`--help` 列全子命令；
  5. CLI 每一操作在 UI 均可达（doc D:257–258 逐项核对：测试/生成/发布/回滚/审计）。
- [x] 1.1 实现＋测试落地（含上述五判据断言）
- [x] 1.2 lead 一手验证（判据＋§3 约束复核＋受影响测试绿）
- [x] 1.3 发审通过（裁决在案：2026-12-02 通过；delete/archive UI 无入口＝如实记录非失败）

## Task 2（P2/H29）：CI 哈希校验

- 审核行：C-19（audit :103）、C-22（audit :106）、C-30（audit :114）。doc 锚点：C:258–259（「CI 校验：重新生成 → 比对哈希 → 不一致即失败」）、C:311–321、C:359–360。
- 实现面：新增 `.github/workflows/ci.yml`（push/PR：checkout → setup-python → `PYTHONUTF8=1 python -X utf8 -m unittest discover -s tests -v`（unittest 协议，与验收判据同源；不引入 pytest）→ `python -X utf8 tools/verify_artifacts.py --all`）；新增 `tools/verify_artifacts.py`（对每定义：载入→校验→测试→生成→再生成→字节级比对；对已发布版本：记录哈希 vs 重生成哈希；不一致退出码 ≠ 0）。自定工程项：UTF-8 入口断言落 `tests/__init__.py` 入口守卫或本任务新测试模块模块级断言——GBK 环境导入即显式拒跑（spec §8，非验收判据；**不落 `conftest.py`**——unittest discover 不加载 pytest 专属机制，全仓零 conftest）。测试 `tests/test_task_h29_ci_verify.py`。
- 验收判据：
  1. 干净仓库 `python -X utf8 tools/verify_artifacts.py --all` → 退出码 0；
  2. 篡改任一产物一字节 → 退出码 ≠ 0 且输出定位到定义与目标；
  3. 同一定义连续两次生成逐字节相同（确定性）；
  4. 工作流 YAML 存在且步骤含全量测试与哈希校验两条（结构断言）；
  5. 全量测试 PYTHONUTF8=1 全绿、退出码 0。
- [x] 2.1 实现＋测试落地（含 UTF-8 入口断言自定工程项）
- [x] 2.2 lead 一手验证（判据＋§3 约束复核＋受影响测试绿）
- [x] 2.3 发审通过（裁决在案：2026-12-02 通过；三方电池同判 1997 绿）

## Task 3（P3/H33）：协作——任务/变更集/锁定

- 审核行：D-25（audit :149）、D-43（audit :167）。doc 锚点：D:206–211（:209 任务「审查意见→转任务→指派→跟踪」；:210 变更集「一组定义变更→变更集→审查→合并」；:211 锁定「编辑锁→防并发冲突→乐观锁兜底」）、D:305（H16）。
- 实现面：新增 `bodies/collab.py`（CollaborationBody——网关面体，参照 `bodies/designer.py` 手工装配，**不进平台注册表、不动九体口径与 TYPE_FACTORIES**）；状态含 comments/tasks/changesets/locks；内部流 `sys.collab`（config 层 `INTERNAL_STREAMS` 追加）；`run.py` 增 `/api/collab/tasks|changesets|locks` CRUD；`PATCH /api/definitions/{id}` 与 publish 加锁检查；审查视图「转任务」入口；`ui/ops.js` collab 页签扩三节。测试 `tests/test_task_h33_collab.py`。
- 验收判据：
  1. alice 持锁后 bob 的 PATCH → 409＋审计 lock_conflict 一条；alice PATCH → 200；
  2. 任务：由审查意见创建→指派→流转（open→assigned→done）全程审计；
  3. 变更集：登记 {def_id, from_rev, to_rev}×N → 审查流 →「合并」逐项走 Definition API 管线应用＋审计；
  4. CollaborationBody 状态经快照/恢复往返一致（体态而非网关全局变量）；
  5. 无锁且 expectedVersion 过期 → 仍 409（乐观锁兜底独立成立）。
- [x] 3.1 实现＋测试落地（含上述五判据断言）
- [x] 3.2 lead 一手验证（判据＋§3 约束复核＋受影响测试绿）
- [x] 3.3 发审通过（裁决在案：2026-12-03 通过；三跑同判 2013 绿）

## Task 4（P4/H32）：通用一键修复＋规则筛选＋字段级定位

- 审核行：D-19（audit :143）、D-36（audit :160）。doc 锚点：D:150–156（:155「问题面板：错误/警告/提示→双击定位画布→修复建议→一键修复（安全项）」；:156「规则筛选：按规则编号/类别/统一体」）、D:298（H9「错误定位字段，安全修复一键」）。
- 实现面：新增 `config/safefixes.py`（安全修复注册表：键＝问题码，值＝纯机械性修复函数；仅收录可证明无语义风险项——schemaVersion/version 缺省回填、modules 显式键补全、contract.signature 草案、流契约草案补全、环→延迟体（既有迁移）；语义类问题一律不出修复按钮）；`run.py` 增 `POST /api/definitions/{id}/safefix`（{codes[], preview:bool}——preview 返回 diff 不落盘；apply 走 PATCH 管线＋expectedVersion＋审计）；linter 输出增字段级 path；`ui/ops.js` 问题面板：规则筛选栏＋可修复项「修复」按钮（diff 预览→应用→即时重校验）＋字段标红。测试 `tests/test_task_h32_safefix.py`。
- 验收判据：
  1. 注册表内每一修复：`validate(before)` 含码 X → `apply(dsl,[X])` → `validate(after)` 不含 X，应用后全量行为测试仍绿、哈希变化被记录；
  2. preview 不落盘（rev 不变、expectedVersion 不消耗）；
  3. 语义类问题码请求修复 → 400「无安全修复」；
  4. 规则筛选三维（编号/类别/统一体）过滤结果与 linter 输出交集一致；
  5. 校验结果含字段级 path 且 UI 按其标红（string-level）；环修复旧路径迁移后原测试全绿。
- [x] 4.1 实现＋测试落地（含上述五判据断言）
- [x] 4.2 lead 一手验证（判据＋§3 约束复核＋受影响测试绿）
- [x] 4.3 发审通过（裁决在案：2026-12-03 通过；三跑同判 2038 绿）

## Task 5（P5/H13）：发布向导（六步）＋门禁逐项阻断＋回滚自动重生成

- 审核行：D-23（audit :147）、D-39（audit :163；audit 行内标「H12」系编号错位，doc 逐字为 H13——勘误在案）。doc 锚点：D:189–197（:192–193「版本号→迁移检查→门禁（校验/测试/生成一致性/删除检验）→回滚点→发布说明→确认→发布」；:194「门禁未过：红色阻断，逐项定位」；:196–197 回滚「选目标版本→回滚→自动重新生成→审计」）、D:302（H13）。
- 实现面：`run.py` 增 `POST /api/definitions/{id}/gate-check`（四门禁 dry-run：逐门 pass/block＋原因＋定位，不写状态）；回滚处理末尾接自动重新生成（既有生成管线）＋审计 rollback+regenerate；`ui/index.html` `#ds-pub` 改六步向导条（状态机在 `ui/ops.js`，门禁未过红色阻断不可下一步）；成功页展示版本标签/回滚点/审计入口。不改 engine/。测试 `tests/test_task_h13_wizard.py`＋UI string-level。
- 验收判据：
  1. 未 Tested 定义 `gate-check` → 四门禁逐项结果，至少「测试」门 block 带定位；此时 publish 仍被既有门禁拦截（双保险）；
  2. 全过定义 → 向导走完 → `releases/<version>.json`＋回滚点＋审计各就位；
  3. `rollback {version}` → 定义回退**且自动重新生成**（产物哈希更新）＋审计含 rollback 与 regenerate 两条（doc :197 逐字）；
  4. UI：六步标记与红色阻断样式存在（string-level）；不可跳步。
- [x] 5.1 实现＋测试落地（含上述四判据断言）
- [x] 5.2 lead 一手验证（判据＋§3 约束复核＋受影响测试绿）
- [x] 5.3 发审通过（裁决在案：2026-12-03 PASS；三跑同判 2052 绿）

## Task 6（P6/H15）：审计时间线筛选＋跳转

- 审核行：D-40（audit :164；audit 行内标「H13」系编号错位，doc 逐字为 H15——勘误在案）。doc 锚点：D:199–204（:202「按时间/人/AI/统一体/操作类型筛选」；:203 每条「谁/何时/改了什么/为什么/测试结果/发布状态」；:204「可跳转到对应定义版本/生成产物/快照」）、D:304（H15）。
- 实现面：`run.py` `GET /api/audit` 扩查询参数 `since/until/actor/ai/definition_id/op`（流式读 `artifacts/audit.jsonl`，保序过滤）；`ui/ops.js` 审计页签：五维过滤栏＋条目六要素渲染＋三类跳转（定义版本→检查器版本页；生成产物→生成预览；快照→快照差异页签）。测试 `tests/test_task_h15_audit.py`。
- 验收判据：
  1. 种子 20 条混合审计，每维单独过滤 → 子集保序，多维组合为交集；
  2. `ai=true` 仅返回 AI 来源条目；
  3. 每条载荷含六要素（缺失字段显式空标记，不省略行）；
  4. 跳转目标可解析（def_id+rev / artifact 路径 / snapshot id 存在时目标非空）；
  5. UI 过滤栏与三类跳转处理函数存在（string-level）。
- [x] 6.1 实现＋测试落地（含上述五判据断言）
- [x] 6.2 lead 一手验证（判据＋§3 约束复核＋受影响测试绿）
- [x] 6.3 发审通过（裁决在案：2026-12-05 PASS；含 12/3 驳回→整改→复验全绿）

## Task 7（P7/H18）：命令面板全覆盖＋全局搜索（硬序在 Task 3–6 后）

- 审核行：D-44（audit :168；行内标「H17」系编号错位，doc 逐字为 H18——勘误在案）、D-45（audit :169）。doc 锚点：D:307（H18「命令面板覆盖所有操作；全局搜索可定位统一体/流/事件/问题/产物」）。
- 实现面：`ui/ops.js` 命令注册表化（每操作登记 {id/标题/快捷键/分组}，palette 列全量，含 Task 3–6 新增操作）；`run.py` 增 `GET /api/search?q=`（五类聚合：定义 id/名/标签、流契约、事件字典、当前校验问题、生成产物索引——各带跳转目标）；顶栏搜索框→五类结果→跳转。**防回退条款**：任何新增操作落地必须同步登记命令（写入本 spec 纪律，Task 7 后适用）。测试 `tests/test_task_h18_search.py`＋命令清单快照测试。
- 验收判据：
  1. 命令覆盖核对表全项（设计/版本/布局/观测/**测试/生成/审查/发布向导/审计/协作**——后五项本次补齐）；
  2. `GET /api/search?q=<种子>` 五类各有命中且载荷含可解析跳转目标；
  3. 空查询/无命中 → 空结果不报错；
  4. 快捷键与 palette 同 id 双入口触发同一处理器（doc D:263 一致性）；
  5. string-level：palette 注册数＝命令注册表长度（无遗漏）。
- [x] 7.1 实现＋测试落地（含上述五判据断言；新文件 618 行 LF 实计，旧数 479/597 皆作废——勘误在案）
- [x] 7.2 lead 一手验证（判据＋§3 约束复核＋受影响测试绿：模块 42 OK＋全量电池 2120 OK＋行帽 25896 恰等）
- [x] 7.3 发审通过（裁决在案：2026-12-05 PASS；含中途 layout 缺陷如实披露→几何根因→body 浮层修复→三跑全绿）

## Task 8（P8/H24）：Dashboard/Log/DynamicGraph 三视图体实例化

- 审核行：A-6（audit :28）、A-19（audit :41）。doc 锚点：A:238–271（§7.1–7.3 逐字契约：DashboardBody :242–247 订阅 Metric/Pool/Fill 产 RenderSnapshotEvent；LogBody :253–258 订阅审计流产 LogRecordEvent；DynamicGraphBody :264–269 订阅 Field/Attention/Pool/Timer 产 RenderSnapshotEvent）、A:299、A:304、D:314。
- 实现面：`config/business_graph.py` `BUSINESS_DSL` 增三枚 `view` 类型实例（**TYPE_FACTORIES 不动、115 计数不变**）；订阅/产出按 doc A §7.1–7.3 逐字；`ui/ops.js` 观测面三面板改消费体的视图事件输出（M8 开关逐体生效）；`ui/app.js` 旧面板保留（§3-4 冻结）。测试 `tests/test_task_h24_view_bodies.py`。
- 验收判据：
  1. BUSINESS_DSL 含三枚 view 体，subscribe/produce 与 doc A :242–269 逐字段一致；
  2. 注入 Metric 事件帧 → DashboardBody 产 RenderSnapshotEvent；审计事件 → LogBody 产 LogRecordEvent；Field/Timer 事件 → DynamicGraphBody 更新视觉状态并产快照；**无事件输入时状态不变**（doc A:271「不随机动画，消费真实事件」逐字断言）；
  3. M8=false → 三体 change_stream 关闭、快照部件往返一致；
  4. 删除检验/全量测试对新 DSL 绿；
  5. UI 三面板数据源来自体输出（string-level：不再直读 /api/telemetry 拼装）。
- [x] 8.1 实现＋测试落地（含上述五判据断言；新文件 432 行 LF 实计 20 测；体 91→94、DSL 流 99→100 恰 view.render）
- [x] 8.2 lead 一手验证（判据＋§3 约束复核＋受影响测试绿：电池 2140 OK；TYPE_FACTORIES 115 不动；行帽 25931 恰等）
- [x] 8.3 发审通过（裁决在案：2026-12-05 PASS；三方电池（lead/实现者两绿＋审计方 2138/2140 两项争用墙钟超时已定量归因）；两勘误（golden 分隔符声明、五类计数）；基线整体再生披露补全）

## Task 9（P9/H25）：doc A §4 树六 view 体补足（设计面）

- 审核行：A-17（audit :39）。doc 锚点：A:160–176（:167 renderer、:171–175 problem_view/timer_view/snapshot_diff_view/refactor_log_view/console_view）、A:236（「独立视图。它们都是统一体卡片，只是角色描述和 state 摘要不同」）。
- 实现面：timer_view/snapshot_diff_view/refactor_log_view/console_view 四枚按 `bodies/designer.py` 手工装配模式落位（**设计面体，不进平台注册表**——九体口径与计数测试不动）；各体订阅设计器既有内部流，产视图事件；`ui/ops.js` 对应页签改消费体输出。测试 `tests/test_task_h25_view_bodies.py`。
- 验收判据：
  1. 四体存在，与 problem_view、renderer 合计满足 §4 树六枚视图类统一体清点；
  2. 每体 state 摘要与角色描述符合 :236（卡片同构，仅角色与摘要不同）；
  3. 触发对应源事件（定时器注册/快照 diff/重构操作/控制台求值）→ 各体产视图事件且页签渲染自体输出（string-level）；
  4. 快照/恢复往返后四体状态一致；
  5. `tests/test_platform_bodies.py` 文件级不改一字仍全绿（6 测试类 9 方法，含链测试；注册表未动的证明）。
- [x] 9.1 实现＋测试落地（含上述五判据断言；新文件 537 行 LF 实计 22 测；DESIGNER_KINDS 9→14 恰 +5——console.eval＋view.timer/snapshot/refactor/console；四体连排 problem_view 后；页签数据源 GET /api/designer/view/<id> 白名单只读路由）
- [x] 9.2 lead 一手验证（判据＋§3 约束复核＋受影响测试绿：电池 2162 in 848.114s OK；TYPE_FACTORIES 115/台账 94 体·100 流·CARDS 94 不动；行帽 25998 恰等＝25931＋ops.js 67）
- [x] 9.3 发审通过（裁决在案：2026-12-06 PASS 零勘误；三方电池 2162×3 全绿；审计方加做真服务器 HTTP 实测（四白名单路由 200/renderer 404 分域/求值入史最新在前）；申报①–⑥ 全采纳）

## Task 10（P10/H26）：字面 RenderSnapshotEvent 事件 kind（硬序在 Task 8/9 后）

- 审核行：A-18（audit :40）。doc 锚点：A:183–187（:187「renderer ──RenderSnapshot──▶ 界面层（外部物化）」）、A:246/:268、A:288（§8.9「观测 = renderer 统一体订阅运行事件，产出渲染快照」）。
- 实现面：`bodies/designer.py` RendererBody（及 Task 8 三视图体产出）落字面 kind `RenderSnapshot`/`RenderSnapshotEvent`（**体层产出，引擎零涉**——kind 是流载荷数据）；外露路径按 spec §4-2 裁定（推荐并入 `/api/status` status_view 聚合）；`ui/ops.js` 消费渲染快照驱动物化。测试 `tests/test_task_h26_render_snapshot.py`。
- 验收判据：
  1. 运行含模型变更的帧 → 总线出现 kind 字面 `RenderSnapshot`（renderer）与 `RenderSnapshotEvent`（视图体）事件，载荷含快照摘要；
  2. 所选外露路径暴露最新渲染快照，浏览器侧消费渲染（string-level 绑定存在）；
  3. **引擎 diff 零**：`git diff HEAD -- engine/ | grep -c '^@@'` → 0（§3-3 复核）；
  4. 无第二通道复核：外露仅经既有只读端点（§3-2 复核）；
  5. 快照事件确定性：同输入两次帧载荷一致。
- [x] 10.1 实现＋测试落地（含上述五判据断言；新文件 249 行 LF 实计 11 测；RenderSnapshot 字面替换 render.snapshot——基线残面 11 处全更、唯一保留 config/graph.py:231 替换史注释；DESIGNER_KINDS 成员替换 14 不变；载荷八键 doc A:119 对齐）
- [x] 10.2 lead 一手验证（判据＋§3 约束复核＋受影响测试绿：电池 2173 in 910.818s OK；引擎 diff hunk 0；TYPE_FACTORIES 115/台账 94 体·100 流·CARDS 94 不动；行帽 26015 恰等＝25998＋ops.js 17）
- [x] 10.3 发审通过（裁决在案：2026-12-06 PASS 零实质勘误；三方电池 2173 全绿（实现方＋lead 910.818s＋审计 1178.941s）＋两墙钟 under load 显式复绿；披露①–⑤ 采纳＋⑥ 记申报勘误 1（行数 339→249））

## Task 11（P11/H27）：体级 init/destroy 钩子（按 spec §4-1 裁定）

- 审核行：B-2（audit :49）。doc 锚点：B:63–95（:73 `lifecycle: init | step | snapshot | restore | destroy（可选实现）`）、B:35（「自描述生命周期…由自身声明」）。
- 实现面：按裁定。方案 b（推荐）：init 于 `config/graph.py` `ensure_skeleton` 装配每体后（契约声明 lifecycle.init 且定义含 init fn → 调用一次）；destroy 于 `run.py` shutdown 遍历体表逐体调用；engine/ 零改动——「引擎持有的体表」仍为调度权威，调用点在装配/关闭层。两案共通：声明 lifecycle.init 缺 fn → 装配期 ConfigError＋定位；未声明者不受影响。测试 `tests/test_task_h27_lifecycle.py`。
- 验收判据：
  1. 声明 init 的体：装配后、首次 fn 前被调用恰一次（时序断言）；
  2. 关闭路径：声明 destroy 的体被调用恰一次，未声明者零调用；
  3. 声明 init 缺 fn → ConfigError＋定位；
  4. 方案 b 附加：`git diff HEAD -- engine/ | grep -c '^@@'` → 0；
  5. 全量测试回归绿。
- [x] 11.1 实现＋测试落地（含上述五判据断言；新文件 284 行 10 测；ensure_skeleton 尾部 init/destroy 两钩＋System.shutdown() 关闭层＋main() finally 接线；BUSINESS_DSL 94 体零声明门控回归；D4 超卡面强化——destroy 对称装配期检查）
- [x] 11.2 lead 一手验证（判据＋§3 约束复核＋受影响测试绿（电池 2183 in 1329.632s OK；引擎 0 hunk；台账 TYPE_FACTORIES 115/94 体 100 流/94 卡/DESIGNER_KINDS 14 不动；行帽 26015 不变））
- [x] 11.3 发审通过（裁决在案：2026-12-06 PASS 五判据全 PASS；三方电池 2183×2（lead 1329.632s＋审计 1031.507s）全绿＋两墙钟显式复绿；披露①–⑦⑨⑩ 采纳＋⑧ 记勘误根因确诊（count('\n')+1 口径系统性 +1，产物权威）；判据 3「钩子」措辞裁定采纳；D4 超卡面强化采纳在案）

## Task 12（P12/H30）：状态栏前三指示（序在 Task 11 后）

- 审核行：D-12（audit :136）。doc 锚点：D:74（「状态栏：引擎不变 | 定时器唯一 | 无第二通道 | 校验状态 | 测试状态 | 生成哈希 | 发布状态」——前三项即本欠账，后四项已交付）、A:297、A:300、A:306。
- 实现面：新增 `tools/engine_baseline.json`（**`engine/*.py` 全 9 文件逐文件 sha256 清单**：body.py/bus.py/core.py/envelope.py/store.py/timer.py/time_source.py/trace.py/__init__.py；基线 c65e4d6 时点；维护＝spec 修订制）；`run.py` `/api/status` 增三字段**真算**：`engine_integrity`（逐文件现算 sha256 vs 基线清单）、`timer_heap_count`（活系统定时器堆数）、`telemetry_single_channel`（遥测源自 MonitorBody 状态＋`INTERNAL_STREAMS` 白名单完好性自检）；`ui/index.html` :518–523 区增三徽标。测试 `tests/test_task_h30_indicators.py`。
- 验收判据：
  1. 干净仓库 `/api/status` 三字段为 true/12/true（「1」原系预勘误断——恰一复合体 timers 声明被误作堆条目计数、漏 body-class `timer_registrations()`＋固定心跳＋designer 双拍三注册源；审计预清一手复核钉 12：BUSINESS_DSL 装配 `TimerHeap.size` 恒 12，构造参数无关性双证，「正整数」弱锁否决）；
  2. 测试内篡改 engine/core.py 与 engine/store.py 副本各一 → integrity 计算均为 false（真算＋全 9 文件清单生效证明）；
  3. 定时器堆数取自活 System 实例（非字面量；负证：再注册一 timer → 12→13；测试构造须显式 `dsl=BUSINESS_DSL` 镜像工作台缺省——`System.__init__` dsl 缺省为 DEMO_DSL 陷阱在案）；
  4. 三徽标 DOM 存在并绑定同名字段（string-level）；
  5. 基线文件进 Task 2 CI 哈希校验清单（异常变更 → CI 失败）。
- [x] 12.1 实现＋测试落地（含上述五判据断言；h30 新文件 273 行 15 测 6 组＋h29 纯加链 C 5 测；共享单一语义源 tools/engine_baseline.py（147 行仅 stdlib，run.py status_view 与 verify_artifacts 链 C 同 import 零旁路）＋基线 json 九文件 sha256；status_view 三顶键——timer_heap_count 锁内活读（:2625-2636）＋基线盘 I/O 锁外（:2732）；UI footer 三徽标＋ops.js 三绑定（D:74 序居任务 7 四项之前）；帽 26015→26035）
- [x] 12.2 lead 一手验证（判据＋§3 约束复核＋受影响测试绿（电池 2203 in 785.727s OK；九哈希独立复算全等 YES×9＋check_integrity True；三字段 True/12/True 活测＋12 条活堆分解＋12→13 负证；telemetry 聚合点＋漂移负证；链 C --all exit 0；HEAD/工作树行数双口径对账闭合（run 6485+40=6525 等）；引擎/冻结面零 hunk；台账 115/94-100-94/14 不动）
- [x] 12.3 发审通过（裁决在案：2026-12-06 PASS 五判据全 PASS；三方电池 2203×3 全绿（实现方 973.8s／lead 785.727s／审计 1561.382s）＋审计焦点组 164 绿＋两墙钟显式复绿；flaky 判定＝test_task19 高负载非本任务回归（五点论定在案，域内备忘）；勘误脚注①帽注记 ops.js 分解「五行注释」实四行注释＋9 行代码（总数不失实）、②h30 两 open() 未 with 块 ResourceWarning——均记录不阻，后继触碰时改；卡面判据 1/3 修订（审计预清钉 12）随本提交；提交信息 `task 12: 状态栏前三指示`）

## Task 13（P13/H31）：簿记卡（勘误已裁定采纳；分支乙不启用）

- 审核行：D-18（audit :142）。doc 锚点：D:144–149（§3.6 逐字；**四文档无「合并两个统一体」逐字条款**）。裁定（d06a7440 首轮审规范，终局）：D-18 重评 ✅；H31 作废保留行；⚠️ 23→22；分支甲。
- **簿记（纯记录，零仓库 diff）**：D-18 重评随终局复审落档（Task 15）；⚠️ 计数 23→22 落 `_evidence/` 裁决记录（仓库外）。deferred spec H31 处置列「作废」标注**按 spec §10 于 Task 15 收口时执行**（本任务不触碰 deferred spec）。无新实现、无新测试。
- 分支乙（独立合并操作）已裁定不启用；业主显式要求超出四文档基线的合并功能时另行立项，不入本 spec。
- [x] 13.1 簿记完成（D-18 重评记录＋⚠️ 23→22 在案；零仓库 diff——记录 `_evidence/t13_d18_rerating_warning_23to22.md` 163 行十节全引文审计逐字核符＋docs 11 文件 grep「合并两个」零命中双证（lead＋审计）；23→22 算术在案（17+5+1；D-18 居 17 条组 t22:299 第 9 条；23−1=22；D-1 不受影响）；双编号口径注记（spec.md:9「H13/H15/H18」与 t22:27「D-23/D-39/D-40/D-44/D-45」同集两口径非矛盾）；deferred spec 零触碰（H31 作废标注按 §10 于 T15 执行）；porcelain 空零仓库 diff）
- [x] 13.2 lead 一手验证（全链独立重验：23 出处 spec.md:1/:8/:9＋t22:18/:25/:27/:195/:299／audit:4+:142／doc D:144-149 §3.6／docs 11 grep 零命中／旧文档 8121c1:122／deferred:25 逐字全符；终局裁定 spec.md:51-52 与记录 §6 一致；porcelain 空复证；无电池（无代码变更））
- [x] 13.3 发审通过（裁决在案：2026-12-06 PASS 簿记三项全在案零勘误；记录十节引文逐字全符；T15 终局复审可直引本记录；提交信息 `task 13: 簿记卡`）

## Task 14（P14/H34）：极简性收敛（排最后）

- 审核行：D-53（audit :177）。doc 锚点：D:225–272（§4.1–4.7 逐字）。本欠账聚焦：六模态对话框（yaml/publish/generate/migration/test/review）与「零弹窗零跳转」理想态的距离；页签分层为 doc D:238「一屏可见（标签切换）」认可机制，非欠账本体。
- 实现面：`ui/index.html`＋`ui/ops.js`：`#ds-pub`/`#ds-gen`/测试对话框/审查对话框四处转**内嵌面板**（右轨或底部面板化，无模态遮罩）；保留 `#ds-yaml`（doc D:250–253 明文允许）与迁移向导（步骤流）；**`ui/app.js` 零改动（§3-4）**；操作路径零跳转核对表。测试 `tests/test_task_h34_minimal.py`＋全量 string-level 回归。
- 验收判据：
  1. 模态对话框数 6 → 2（YAML 高级视图＋迁移向导）；其余操作全程无模态遮罩（DOM 断言）；
     勘误注记（T14 发审预裁 2026-12-06，偏差入账非静默）：卡面『6』系流程计数；元素域基线 7（T5 pub-wizard 双载体，卡面漏记）；终态元素域 2＝#ds-yaml-dialog＋#ds-mig-dialog、流程域 2，双域收敛；『四处』＝四流程，转出五元素（pub/pubwiz/gen/test/review）；
  2. 发布/生成/测试/审查全流程零弹窗路径核对表逐项过（操作→面板内完成）；
  3. doc §4.1–4.7 逐项复核不回退（三步创建/键盘/即时反馈/可撤销原测试全绿）；
  4. 全量套件回归绿（string-level 断言修订清单随本卡发审）；
  5. `ui/app.js` 零改动（git diff 断言）。
- [x] 14.1 实现＋测试落地（含上述五判据断言）（2026-12-06：五流程对话框→nav.ds-bottom 内嵌 .ds-pane 面板 id 全保留；.ds-dialog 计数域 7→2 恰留 #ds-yaml-dialog＋#ds-mig-dialog；h34 22 测＋修订面七路径落地）
- [x] 14.2 lead 一手验证（判据＋§3 约束复核＋全量回归绿）（2026-12-06：splitlines 808/12582/4534/8200＝26124 恰帽；app.js/style.css 零 diff 双锁；锁域四要件㊠㊡㊢㊣对表；lead 电池轮 2225 OK 1350.9s——轮 1 task21:513 负载 flaky 定性存证 [轮载 +48%/空载 ×3 绿/非触面]）
- [x] 14.3 发审通过（裁决在案：2026-12-06 PASS 五判据＋锁域四要件＋约束全一手验讫；三轮电池全绿 run7 1900.7s/lead 1350.9s/审计 1867.5s；卡面勘误注记随判据 1 落档；提交信息 `task 14: 极简性收敛`）

## Task 15：收口——141 条全 ✅ 重评＋约束复核＋登记册收口＋终局发审

- D-1 聚合行（audit :125）：20 行完备性矩阵**逐行重评**（显式检查项），D-1 随其余闭合自动 ✅。
- 终局独立复审：141/141 全 ✅ 硬门槛（spec §9）；无新增 🎭（对照 t22 复审报告 §5 十六项核销清单）；九体 9/9；全量测试 PYTHONUTF8=1 绿；deferred spec §2 四约束逐条复核（引擎 diff＝0、`ui/app.js` diff＝0、单一数据通道、九体口径）。
- deferred spec 处置列一次性收口（spec §10）：H13/H15/H18 与 H24–H34 →「已交付（Task N，D-xx）」；H31 按裁定。
- [x] 15.1 全部任务完成后启动终局复审（独立、只读、证据仓库外）
- [x] 15.2 D-1 二十行矩阵逐行重评＋141 条全 ✅ 判定（含 D-18 按裁定）
- [x] 15.3 deferred spec 处置列收口＋四约束复核在案
- [x] 15.4 终局发审通过（裁决在案：2026-12-06 PASS spec §9 七项全过＋结项判定 141/141 全 ✅ 成立（15/15）；三轮电池全绿 实现者 2225/1850.3s＋lead 2225/1489.8s＋审计 2225/597.8s；A-6 转录勘误闭环入档；提交信息 `task 15: 收口`）
