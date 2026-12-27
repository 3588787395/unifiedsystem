# R113 设计差距逐条复核与生命系统韧性（GAP-3 条款矩阵已完成逐条复核；不符合项仍未清零，不宣称符合/稳定版）

- 起始 HEAD：`a516fc7`（R112 未签署 packet，工作树 clean）。
- R113 代码 checkpoint：`30dd986`；之后补齐原子持久化修复、强化测试、逐条矩阵复核与 R113 证据（本轮 clean commit 为最终 HEAD）。
- 事实源：`docs/*.txt` 30 份；未改 docs、未改唯一 219 条清单及 `.bak`、未新建第二份逐字金句 TXT 清单。
- 真实复核：`R113-CLAUSE-MATRIX.json` 对 1293 条规范候选逐条回填为 934 PASS / 359 不符合（P0 34、P1 179、P2 146），`OPEN_REVIEW=0`；**因仍有 359 条不符合项，不宣称符合设计文档完成、不宣称稳定版**。

## 一、R113 真实代码与测试进展

1. `v2/runtime/resilience.py`（不修改冻结 `v2/engine/engine.py`，无第二数据通道）：
   - `PersistentRecovery`：真实引擎 `snapshot()` 字节快照 base64+sha256 写入 JSONL 并 fsync；新引擎实例通过引擎原生 `snapshots.put` + `restore()` 恢复，`verify_latest()` 可重开校验；恢复后调用 `switch_graph_version`。
   - `TradeLedger`：SQLite WAL + `synchronous=FULL` 的真实订单/成交/现金/持仓账本；`record_fill` 幂等防重复/超量，重开数据库持仓与成交数仍一致。
   - `ExternalEnvironmentBridge`：外部输入先做允许流集合与 payload schema 校验，拒绝非法流/非法 payload；已见事件 id 去重并 JSONL fsync 持久化，新桥重开仍去重。
   - `FaultIsolator`：包装真实引擎每个 `body.fn`，捕获单点异常并累计；达到阈值后隔离，其他订阅体继续处理；`recover(body_id, original_fn)` 后恢复调用。
   - `LifecycleSupervisor`：心跳/故障阈值退役、`reinstate`、学习提案持久化、`apply_proposal` 通过真实 `Workbench.put_body` 写回候选并持久化状态。
2. 修复全量回归中暴露的真实并发缺陷：`v2/runtime/test_registry.py::_persist` 原来使用固定 `.test-registry.jsonl.tmp`，并发/重入时 `os.replace` 出现 `FileNotFoundError`；改为同目录唯一 `mkstemp` 临时文件 + `fsync` + 原子 `os.replace` + 清理。新增并发持久化回归测试。
3. 新增 `v2/tests/test_r113_life_resilience.py` 6 条真实测试：持久恢复、SQLite 成交账本、外部桥去重/边界、真实引擎故障隔离与恢复调用、监督者退役/学习回写 `APPLIED` 候选、注册表并发原子持久化。定向 6/6 PASS。
4. 登记更新：`test-first-manifest.json` 258 entries、gate `ok=true`；L4 仍 58 文件、用例数自动增加；`v2/evidence/test-layers/*` 已重生成；`v2/tools/docs_clause_matrix.py` 支持 `--overrides` 与 PASS/GAP 统计。

## 二、架构报告 v3.0 能力项在 R113 的真实落点与边界

- **外部环境接入与真实成交账本**：`ExternalEnvironmentBridge` / `TradeLedger` 已真实代码+SQLite/JSONL 持久化测试；`v2/engine/engine.py` 断言无 `TradeLedger`/`sqlite3`，不污染冻结引擎。尚未接入真实券商/交易所网络适配与默认主流程开机自动装配。
- **单体故障隔离**：`FaultIsolator` 已对真实引擎 17+ 体包装并用 `factor_calc` 注入 `RuntimeError` 验证隔离其他体不中断、恢复后调用恢复。尚未改造冻结 `BackpressureEngine._deliver_once` 默认路径为内置隔离（保持冻结引擎约束，作为运行时增强层）。
- **持久化崩溃恢复**：`PersistentRecovery` 已真实跨新引擎实例恢复；另修复 `test_registry` 原子持久化竞态。TimerHeap 仍按既有设计通过重放/重建；未默认在 `spawn` 启动时自动恢复。
- **运行数据学习回写/死亡退役**：`LifecycleSupervisor` 已实现退役、复职、学习提案与真实 `Workbench.put_body` 候选写回并持久化。尚未接入默认 UI 自动化审批/全周期监督循环。
- **已确认冗余合并候选（8 项）**：尚未删除/合并，保留为 R114 真实代码清理与回归任务（`v2/cli.py::_operator_layer_check`、`v2/meta/canvas.py` 3 项、`v2/meta/runtime.py` 2 项、`v2/seal/formation_modules.py::_module_switches` 重复定义、`is_empty` 合并），不在 R113 伪造关闭。

## 三、30 份文档逐条条款矩阵（1293 条，OPEN_REVIEW=0，非符合 359 条）

| 文档 | 规范候选 | 已复核 | OPEN_REVIEW | PASS | 不符合 | P0 |
|---|---:|---:|---:|---:|---:|---:|
| deepseek_text_20261107_12da4c.txt | 14 | 14 | 0 | 4 | 10 | 0 |
| deepseek_text_20261107_8121c1.txt | 120 | 120 | 0 | 71 | 49 | 0 |
| deepseek_text_20261107_afe26b.txt | 48 | 48 | 0 | 47 | 1 | 0 |
| deepseek_text_20261107_f3b594.txt | 44 | 44 | 0 | 18 | 26 | 0 |
| deepseek_text_20261109_27e47a.txt | 220 | 220 | 0 | 70 | 150 | 34 |
| deepseek_text_20261111_31e20d.txt | 56 | 56 | 0 | 29 | 27 | 0 |
| deepseek_txt_20261122_72340c.txt | 25 | 25 | 0 | 22 | 3 | 0 |
| deepseek_txt_20261123_100f4f.txt | 15 | 15 | 0 | 14 | 1 | 0 |
| deepseek_txt_20261123_2962bd.txt | 29 | 29 | 0 | 27 | 2 | 0 |
| deepseek_txt_20261123_361760.txt | 6 | 6 | 0 | 5 | 1 | 0 |
| deepseek_txt_20261123_8c4c78.txt | 31 | 31 | 0 | 29 | 2 | 0 |
| deepseek_txt_20261209_23e3de.txt | 28 | 28 | 0 | 28 | 0 | 0 |
| deepseek_txt_20261209_3723b4.txt | 19 | 19 | 0 | 10 | 9 | 0 |
| deepseek_txt_20261209_549a15.txt | 54 | 54 | 0 | 50 | 4 | 0 |
| deepseek_txt_20261209_59ef69.txt | 21 | 21 | 0 | 21 | 0 | 0 |
| deepseek_txt_20261209_b4af19.txt | 32 | 32 | 0 | 27 | 5 | 0 |
| deepseek_txt_20261211_339f28.txt | 23 | 23 | 0 | 23 | 0 | 0 |
| deepseek_txt_20261211_4126f2.txt | 45 | 45 | 0 | 44 | 1 | 0 |
| deepseek_txt_20261211_5000de.txt | 25 | 25 | 0 | 24 | 1 | 0 |
| deepseek_txt_20261211_52247c.txt | 24 | 24 | 0 | 22 | 2 | 0 |
| deepseek_txt_20261211_c3c7a3.txt | 25 | 25 | 0 | 24 | 1 | 0 |
| deepseek_txt_20261211_dccfef.txt | 37 | 37 | 0 | 32 | 5 | 0 |
| deepseek_txt_20261211_e6f37a.txt | 52 | 52 | 0 | 39 | 13 | 0 |
| deepseek_txt_20261212_200115.txt | 25 | 25 | 0 | 24 | 1 | 0 |
| deepseek_txt_20261212_25e7c7.txt | 27 | 27 | 0 | 25 | 2 | 0 |
| deepseek_txt_20261212_379502.txt | 80 | 80 | 0 | 54 | 26 | 0 |
| deepseek_txt_20261212_538578.txt | 57 | 57 | 0 | 51 | 6 | 0 |
| deepseek_txt_20261212_b6a88e.txt | 19 | 19 | 0 | 17 | 2 | 0 |
| deepseek_txt_20261212_e364b5.txt | 37 | 37 | 0 | 37 | 0 | 0 |
| deepseek_txt_20261212_fd6d81.txt | 55 | 55 | 0 | 46 | 9 | 0 |

- 复核证据：6 份逐条 findings 存档于 `v2/evidence/stable-review-current/r113-clause-findings/`；人工复核的 775 条回填汇总于 `R113-CLAUSE-OVERRIDES.json`；PASS 共 412 条均绑定源码符号与可追溯测试名（自动核验 449 个 `test_*.py::test_*` 引用全部存在）。其余 4 条由 R113 韧性代码新增 `PASS_R113`，总计 PASS 934。
- 不符合项结构：**P0 34** 全部来自 `deepseek_text_20261109_27e47a.txt` 的统一体六槽/原语/状态归属/跨体隔离契约（L/E/C/B/S/V 具名槽、`put/apply_delta/remove/upsert/transition/stat_*/emit/call_child` 固定原语、O(1) 统计直方图、跨体仅事件流、禁隐式全局/跨调用缓存）；**P1 179** 主要为调试可视化面板/架构验收清单/功能算子（基本面/公司行为/另类/宏观/流动性/风控/成交回报等缺失）、重构空间门禁、版本回滚与迁移校验、独立引擎/调度门禁、端口映射/语义差异、性能零分配/向量化等；**P2 146** 为文档性/验收台账/证据缺口与次要静态规则。
- 本轮未批量把 BAD 标成 PASS，也未改 docs/唯一清单；不符合项按优先级保留在矩阵 `FAIL_R113_GAP` 行，作为 R114+ 的逐项 Red→Green 修复清单。

## 四、R113 收尾真实证据（已重跑并归档）

- **全量 pytest**：**907 passed / 26 分片 / collected 907 / EXIT:0**，最终干净串行一次通过（b00–b25，无首轮失败、无单独重跑），见 `pytest-r113-full.log`；新增 1 条并发原子持久化测试后总数由 906 增至 907。
- **真实引擎/新实例**：`verify_engine_r98.py` **6/6 PASS、errors=[]**（`engine-verify-r113.log/json`），含第二新实例 `second_fresh_spawn`、真实控制事件/热更新/禁用回放/元统一体投影。
- **真实浏览器按钮/协议/交互 probe**：按钮 **82/82 reactive、dead 0**；协议 **60/60 reactive、dead 0、PAGE_ERRORS=[]**；R93–R113 probe **134/134、page_errors=0**（R113 新探针 **6/6** 验证真实引擎 checkpoint→新实例恢复、SQLite 账本幂等/重开、外部桥边界/去重/重开持久化、真实引擎注入 `factor_calc` 异常隔离与恢复再调用、监督者退役/复职/学习提案 `Workbench.put_body` 候选 `APPLIED`、真实 Chromium 17 节点/17 体/7 生成目标无页面错误）。
- **强制可视化录屏**：`record_forced_visuals.py` **44/44 PASS、failed=[]、errors=[]**；`forced-r113.webm` 207,433,831 bytes；转码 H.264 / yuv420p / 1440×900 / 25fps、**586.88s**、约 15MB（`forced-r113.mp4`）；上传 URL：`https://aka.doubaocdn.com/s/1k3YAUzjWT`。
- **visual-grammar / interaction-audit**：`build_visual_grammar_r94.py --commit 11d298b --duration 586.88 --video-url https://aka.doubaocdn.com/s/1k3YAUzjWT` → **44/44、37 截图、绑定 URL/586.88s/`11d298b`**；`compose_interaction_evidence.py --commit 11d298b` → 按钮 **82/82**、协议 **60/60**、交互 **134/134**、R113 **6/6**、66 张截图。
- **未签署审核包**：由 `human_review_packet.py --pytest-passed 907 --pytest-log v2/evidence/stable-review-current/pytest-r113-full.log` 生成 `DRAFT_UNSIGNED / RC / 非稳定版`；本轮未取得独立审核 PASS（矩阵仍有 359 条不符合项，独立审核无法也不应 PASS）。
- **仍未关闭**：GAP-3 逐条复核已完成且 `OPEN_REVIEW=0`，但 **934 PASS / 359 不符合（P0 34/P1 179/P2 146）**，未清零；GAP-4 独立审核未 PASS；P0 人类审批未签、LOCK_MISMATCH、claims #40/#42/#44/#69 OPEN。R113 **不宣称 30 份设计文档全部符合、不宣称稳定版、不宣称完成**。
- **客观边界**：未代签 P0、未伪造 seal/证据；不改 docs、唯一 219 条清单及 `.bak`、未新建第二份逐字金句 TXT 清单；未触碰 Windows/本地 8787/本地 Edge。全部未签署包/证据仅为 R113 候选，不改变待人类审批与锁状态。