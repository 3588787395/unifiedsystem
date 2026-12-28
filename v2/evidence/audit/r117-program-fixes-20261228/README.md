# R117 审核可闭环缺陷修复记录（2026-12-28）

- 基线：`1054829`（R117）；工作树基于该提交修复。
- 依据：`v2/evidence/audit/VERDICT-99-program-audit/`（整体程序严格独立审核）与 `v2/evidence/audit/mentor-r117-audit-20261228/`（导师完整审核建议清单、架构工程师审核意见）。
- 边界：不改写任何历史 VERDICT 原件；不改冻结主配置 `v2/config/`、`v2/systems/trading-life/config/`；不手写核心；不伪造人类审批/锁/外部向量；未宣称阶段 2 通过或稳定版放行。

## 1. 逐文件改动与原因

| 文件 | 改了什么 | 为什么 |
|---|---|---|
| `v2/evidence/audit/README.md` | 追加 VERDICT-97/98/99 三条审核台账（目录/文件/裁决摘要，注明原件入仓、不改写） | VERDICT-99 P1-1 / M-03：README 未登记导致文档漂移审计失败 |
| `v2/tests/conftest.py` | 新增 autouse `isolate_test_registry`（默认路径与环境路径统一到每用例 tmp 文件）；新增 `_build_virtual_lock_root`/`lock_tree`（锁组复制到 `/tmp/v2-lock-sandbox-*` 并 monkeypatch `lock.ROOT`）；新增 autouse `reset_lock_scan_issues` | VERDICT-99 P1-2/P2-4：测试注册表跨用例残留、锁用例扫描真实仓库；并清理不可读模拟后的全局扫描问题残留 |
| `v2/runtime/test_registry.py` | 新增 `_resolve_default_path()`；`compact_test_registry`/`discard_test_results` 对默认/环境路径去重，避免同路径重复原子重写 | P1-2 隔离与 R56 摊销压缩计数一致性 |
| `v2/tests/test_viz_template_check.py` | 改写两个旧断言并新增跨用例残留、reset 截断两用例（校验默认与环境路径） | P1-2：默认路径在用例内为 tmp，不依赖仓库真实残留文件 |
| `v2/tools/lock.py` | 新增 `SCAN_ISSUES`、`_is_transient`（排除隐藏文件/`__pycache__`/`.pyc/.tmp/.swp`）、`_dir_files`、`_read_bytes`、`_hash_file`、`_hash_group`、`_scan_problems`；`scan()` 逐文件容错；`verify()` 开始清空并按问题返回 1；`status_report()` 在不可读时返回完整 JSON（含 `reason_class="unreadable_files"`、`diff_files`、`diffs`、`problems`、`unreadable_files`），正常报告带 `unreadable_files: []`；辅助函数置于 `if __name__` 前保证 CLI 可用；原有 R50 金句行号 614 保持不变 | VERDICT-99 P2-1：单文件 IO/FUSE 不可读不拖垮整次扫描；保留金句清单逐字一致 |
| `v2/tests/test_governance.py` | 新增：审核台账完整性、手写归属表覆盖/锁组一致/常驻内核/前端分层、规则码单一注册表、前端连线/流计数标签、meta 最小 kind 路由（ARCH-05/06）、17 体分类台账（M-07）、overview 设计期只读视图（M-04）等测试 | 把审核建议转为可回归静态/治理测试 |
| `v2/tests/test_lock_rework.py`、`v2/tests/test_lock_outside_files.py` | fixture/用例注入 `lock_tree`（保留原 CRLF 行尾），新增单文件不可读降级测试断言完整报告与 `unreadable_files` | P2-4：锁测试与真实仓库隔离；P2-1 回归 |
| `v2/tests/test_governance.py` 等旧锁测试 | `lock_tree` 注入后仍校验七组常量核心与句柄隔离 | P2-4 |
| `v2/terminal/static/design-workbench.js` | 状态栏 `流 ${edges.length}` 改为 `连线 ${edges.length}` | VERDICT-99 P2-5：设计视图连线（22）与声明流契约（18）/事件（16）口径区分 |
| `v2/docs/handwritten_ownership.json`、`v2/docs/5-手写模块归属表.md` | 新建手写模块归属表：七组常数核心（engine/core/meta/formation/body_form/test_stub/terminal）、种子配置线、资源线、生成产物、运行时支撑线、应用入口、living_system 说明书、UI、seal 校验工具、治理工具；常驻内核仅 `meta.self`/`term.display`（2）；工作台/测试服务生成体三体（`workbench.designer`/`workbench.registry`/`test.runner`）；17 体分类台账；前端分层与 terminal 锁组；ARCH-02/05/06 边界裁决；`/api/living-system/overview` 设计期只读源码视图与缓存口径；流计数口径 | ARCH-01/04/06/07/11/12、M-04/M-06/M-07、P2-5；不通过违规改核心闭环的 ARCH-02 历史耦合如实登记 |
| `v2/seal/rule_codes.json` | 新建 61 条规则码注册表（R1–R18 及 seal 源码 `E-PORT-*`/`V1–V6`/`V14-*`/`CHEM*` 等） | ARCH-09：校验规则编号来源与协议台账统一；测试扫描 seal 源码确保无未登记码 |
| `v2/tests/test_living_system.py` | 新增 overview 重复调用命中缓存不重扫、清空内存缓存冷启动 <5s 两用例 | M-04：防止端点再次超时并验证缓存 |
| `v2/living_system/manual.py` | git 仓库走 `git ls-files` 快路径（排除 `.trae` 等 `EXCLUDE_PARTS`）；`_signature` 用索引 blob sha + 脏文件 stat；新增 `/tmp/v2-living-manual-cache/<sha1>.pkl` 原子磁盘缓存与 `force` 覆盖写入；非 git 回退 os.walk | M-04：overview 冷启动约 4s、热缓存约 0.3s；防止源码树扫描把 `.trae` 脚本纳入默认边界 |
| `v2/tests/test_boundary_visual_sync.py` | 新增冷启动 `spawn(clock=...)` 后先断言无帧/无图元与 boundary ok，再 `bind_source(meta)`、投递 ConfigChange、step 后断言帧/图元/边界状态 | M-05：真实入口首屏事件驱动出帧，不以空态造假 |
| `v2/evidence/pure-config-g5-20261228/` | 新建可独立复跑探针 `probe_pure_config_g5.py`、`probe-result-g5.json`、`README.md`：覆盖 G1–G5 现行流程（validate/test→put 未发布隔离→publish→hot_sync→20 bars→snapshot/restore→ConfigChange 画布卡→delete→publish→继续计数、两次生成逐字节一致、常数核心未改） | ARCH-07：补齐现行纯配置 G5 可复跑证据（`pure_config_ready=true, blockers=[], 15/15`；探针 approvals 仅为临时副本夹具，不代表阶段 2 锁/人类终审） |
| `v2/tests/test_pure_config_workbench.py` | 新增 `test_g5_current_publish_gate_snapshot_and_delete_flow` | ARCH-07 同上 |
| `v2/tools/verify_trading_life.py`、`v2/evidence/trading-life/verify.json` | 新增 backpressure 三策略/守恒/恢复探针与 deletion 运行期删除探针，并写入 `verify --write` 报告 | ARCH-08/P1-4：运行期删体后其余体继续、会计恒等，背压有界可恢复 |
| `v2/tests/test_trading_life_system.py` | 活系统说明书阈值调整为 track-only 口径（`modules >= 800 and functions >= 6000`，本轮实测约 813/7020） | M-04 快路径排除 `.trae` 后的口径；仍验证非空覆盖 |
| `v2/spec.md`、`v2/requirements.txt`、`.github/workflows/ci.yml` | Python 口径改为 3.11+（3.11/3.12）；CI verify 增加 Python 3.11/3.12 矩阵 | P2-3：版本声明与 CI 实测环境一致 |
| `v2/tools/loc.py` | 新增 `core_aux`（six_slot/state_machine/observer/engine_ops/hash，常数）与 `terminal`（terminal/server.py，常数）两组预算 | ARCH-01：loc 分组覆盖归属表中的全部常数核心类别（现 8 组全 OK） |

## 2. 门禁与测试结果（本轮实测）

- 全量 `python3 -m pytest v2/tests -q`：**986 passed, 0 failed, 0 error**（728.65s，EXIT 0，无并发）。此前全量不稳定的根因（测试注册表残留、锁扫描运行期文件/FUSE 异常、不可读模拟残留污染后续用例）已修复；测试造成的 `stage3/tpl.risk.02_test.py`、`v2/evidence/test-layers/`、`v2/evidence/ui-e2e-r18/` 副作用在提交前已用 `git restore` 还原。
- `test_first_gate.py check`：ok=true，279 pairs，0 violations（本轮新增/修改测试与实现配对按先测后开发留档刷新；manifest 与 claims map 哈希互引已稳定）。
- `claims_audit.py --json`：ok=true，404 total / 400 PASS / 4 OPEN（#40/#42/#44/#69，均属人类/外部） / 0 FAIL / 0 issues；lock.py/README 等证据 sha256 已刷新。
- `test_layers_report.py --json`：ok=true，unclassified=[]，L1=12/L2=3/L3=30/L4=62/L5=3。
- `loc.py`：8 组全 OK（engine 463、meta 599、seed 200、formation 235、body_form 132、stub 27、core_aux 656、terminal 455）。
- `ci_r1_r7.py`：ok=true，R1–R7 全 true。
- `doc_drift_audit.py`：ok=True issues=0。
- `static_audit.py`：ok=true（L2/L10/M4/M6/M7 全 true）。
- `report_consistency.py --json`：ok=true issues=[]。
- `independence_check.py`：ok=true，49 decisions checked，0 issues。
- `verify_trading_life.py --write`：all_ok=true，failed=[]；新增 backpressure/deletion 探针全通过；living_manual 约 813 模块 / 7020 函数、0 游离、0 重复。
- `verify_living_system.py`：ok=true（40 项检查全 true；截图副作用已还原）。
- `v2/evidence/pure-config-g5-20261228/probe_pure_config_g5.py`：`pure_config_ready=true, blockers=[], coverage 15/15, legacy=[]`，G5 布尔全 true；两次生成逐字节一致。

## 3. 剩余仅人类/外部阻断（未伪造、未代签）

1. **阶段 2 锁与人类审批（P0/M-01）**：锁尚未由人类终审后正式重封；`lock.py status` 带基线/无基线仍为 `LOCK_MISMATCH`（这是 fail-closed 现状，非本轮缺陷）；`v2/locks/PENDING-APPROVALS.json` 为空；无人类双签终审、无批准单。
2. **外部独立参照/黄金向量与 claims OPEN**：claims #40（≥2 互异非作者人类签名 + 外部参照）、#42（外部参照/黄金向量来源）、#44（固定 reviewer + 人类终审）、#69（变更申请含 diff/理由/影响面 + 人类书面批准）仍 OPEN。
3. **固定 reviewer 独立复核**：本轮修复后需由固定独立 reviewer 对照原件复审并归档新 VERDICT，不由本实现代理代签或宣称通过。
4. **完整浏览器 H1–H25 / WB 14 / VIZ 4 走查（M-09）**：本环境未重跑全量 Chromium 走查，保留历史存档，不冒充本轮结果。
5. **架构边界裁决**：ARCH-02（formation.py 读取 `resources/operators` 名称集合）与 ARCH-05（`core/engine_ops.py::apply_transition` 在核心事务边界）属冻结核心现状，已在归属表 §4 如实登记；如需拆除该历史耦合，须人类批准修改冻结 `core`/`seal` 核心，不在本轮擅自改动。ARCH-03 运行期兼容 `operators.py` 条目与生成物加载优先口径已登记（CI R1/G4 约束产物不得 import factory）。
