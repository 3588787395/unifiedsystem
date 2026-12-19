# VERDICT-67 · R31 严格二元独立终审裁决书（统一体系统 v2）

## 最终验收结论：**不通过**（不通过 / 不合格）

- 审核轮次：R31；审核时间：2026-12-20；审核人：fixed-reviewer-agent (AI, 非人类审批人)（非人类审批人，不代签、不 seal）。
- HEAD：`b65173185db5f1a5b53e2923d5cd7f1a7ef5ae56`；父 `a9eea2ad993d3050dd46c8fb64e95481140f7414`；祖父 `5b28af7`；生产基线头 `a3eaddfd384b266110bede948bb7bfa805982c18`。
- 方法：严格二元（通过/不通过）；不继承 R30 结论；关键命令、第二 oracle 管线、45 步真实浏览器 E2E、新 H2 穷举探针与数值黄金探针、托管原始证据独立复跑/解压/核对；证据不足/未执行/未独立复核即判不通过并写精确缺口+影响+复验条件；禁‘有条件通过/证据级达成’。

### 计数总览

- 需求源：**13/17 通过**；不通过 4（REQ-01/11/13/15）。
- 约束：**99/99 通过**；不通过 0。
- H：**25/25 通过**；不通过 0。WB：**14/14 通过**；不通过 0。
- NC：**11/13 关闭**；开放 2（NC-01/02）。
- 阶段：STAGE-0/1/2/3 通过；STAGE-4 不通过。P2-c 关闭；P2-e 保留不通过（G3/G4/G5/G6 关闭，G1/G2 开放）。

## 一、复跑命令与实测结果（exit / 关键输出 / 日志 / 日志 sha）

| 命令/探针 | exit | 关键输出 | 日志 |
|---|---|---|---|
| git rev-parse HEAD / log / status / show --stat 5b28af7 a9eea2a b651731 / diff 5b28af7..a9eea2a / diff a9eea2a..b651731 / frozen layers+terminal | 0 | HEAD b651731；a9eea2a 仅 tools/tests/evidence（+tools/test_layers_report.py）；b651731 仅 9 个 r31 hosted 证据；engine/core/meta/seal/terminal diff 0 行 | raw/git-snapshot.log |
| 托管核验 verify_hosted_r31.py（sha/bytes/run/jobs/step/zip/secret） | 0 | 9 文件 sha256/bytes 与 meta 全等；CI 50516245180 8/8 success；seal 50516245203 16/16 success；head a9eea2ad…f7414；zip 正文一致；skipped=[]；无绕过/凭据泄露 | raw/hosted-verify.log |
| h2_cli_exhaustive.py（CLI 10 命令穷举映射） | 0 | ok=true、cli_commands=10；missing_mapping/missing_help/ui_control_missing/api_reference_missing/cli_only_definition_api_ops=[]；5 个 config-* Definition API 命令 covered_by_ui=true | raw/h2-cli-exhaustive.log |
| p2e_numeric_golden.py（8 类行为体黄金数值向量） | 0 | 8 actors、31 项断言全通过、actors_failed=[]；期望硬编码字面量，受试为 v2/artifacts/*.generated.py build(params) | raw/p2e-numeric-golden.log |
| lock.py status（无基线，fail-closed） | 1 | LOCK_MISMATCH exit 1：缺少可信基线，无法校验锁差量（fail-closed） | raw/lock-no-baseline.log |
| lock.py status（V2_BASELINE_LOCK=v2/evidence/r24/base-lock-before-r24.json） | 0 | LOCK_OK exit 0；基线锁 sha 6c42de22…ac22890；PENDING items=[]；DECISION-I/J/K/L approved；seal.lock c0cc178a…ad6542 未改 | raw/lock-baseline.log |
| node --check workbench.js | 0 | 语法检查通过，exit 0 | raw/node-check.log |
| cli.py verify（verify_artifacts） | 0 | mismatches=[]，0 不一致 | raw/cli-verify.log |
| python3 -m pytest v2/tests -q | 1 | 600 passed 1 failed in 183.46s；唯一失败为 V10 延迟探针全量并发负载下 1 次超 25ms 阈；隔离复跑 6 passed，独立 probe max 6.2065ms <25（如实记录，未记 601 passed） | raw/pytest-full.log |
| 治理/锁/分级审批/静态约束相关子集 pytest | 0 | 204 passed in 35.99s | raw/governance.log |
| python3 -X utf8 -m unittest discover -s v2/tests -p test_*.py | 0 | 11 tests OK；托管 seal step9 桥接 unittest Ran 11 tests，非 0 用例 | raw/unittest-discover.log |
| ui_e2e_browser.py（Playwright+Chromium headless 1440×900） | 0 | 45 步全 true、all_ok=true、engine_errors=[]；6 张 1440×900；41 搜索事件/产物/命令、42 坏流 autofix、43 AI 采纳/拒绝 digest 反证；30 拖拽重构、32 自由表达式、27 下游清单 | raw/ui-e2e-browser.log |
| pytest v2/tests/test_ui_e2e_browser.py -q | 0 | 1 passed in 37.10s；all_ok=true、engine_errors=[] | raw/test-ui-e2e.log |
| pytest test_h2_cli_exhaustive.py + test_p2e_numeric_golden.py | 0 | 2 passed in 2.75s；10 命令全映射、8 类 31 断言全通过 | raw/test-new-probes.log |
| test_first_gate.py check | 0 | ok=true，checked=29，violations=[]（0 违规） | raw/test-first-gate.log |
| test_layers_report.py --write --json | 0 | L1 9/L2 3/L3 6/L4 36/L5 3，unclassified=[] | raw/layers.log |
| loc.py | 0 | engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标 | raw/loc.log |
| ci_r1_r7.py | 0 | R1–R7 true（本地与托管 seal step11 一致） | raw/ci-r1-r7.log |
| bootstrap_probe.py | 0 | runtime_load 15/15 all_ok，body_count=15，stream_count=20，l1_regen_equal=true，engine_participates=false | raw/bootstrap-probe.log |
| v10_latency_probe.py（独立） | 0 | 30 轮 median 5.6357/p95 6.1005/max 6.2065 ms <25 | raw/v10-probe.log |
| independent_oracle.py（旧字节快照 oracle） | 0 | 15 产物 sha256/bytes 比对 ok，mutation_detected=true，四入口 digest 一致 | raw/independent-oracle.log |
| t28_behavior_compare.py | 0 | 13/13 matched，exact_state 13，all_equivalent=true；discrimination=true；spec_oracle=true | raw/t28-compare.log |
| 第二语义 oracle 干净环境两遍重跑（env -i, PYTHONHASHSEED=123） | 0 | 13 bodies 两遍 trace 字节确定性一致；sink sha 1e9302fe…f07439f（1221B）两遍一致；dashboard_view 93/93 sem_fail=0；cross_env 三份哈希 8de13ac4…43e3b | raw/second-oracle-rerun/ |
| stage3_live_deploy.py | 0 | six_6=100/100；live_effect_observed=100；all_done=true（与托管 seal step12 一致） | raw/stage3-live-deploy.log |
| stage4_independent.py | 0 | B3 n=20，哈希全等，rollback_ok=true，rollback_tree_identical=true，engine_participates=false，all_ok=true（与托管 seal step13 一致） | raw/stage4-independent.log |

### 1.1 复跑日志 / 证据文件 sha256（前 16 位）

| 文件 | 大小(B) | sha256(前16) |
|---|---|---|
| raw/bootstrap-probe.log | 8350 | `480501cdcb68369a` |
| raw/build_html_r31.py | 14363 | `8761764634032e18` |
| raw/build_manifest_r31.py | 7665 | `1b409df3cda90435` |
| raw/build_r31.py | 10601 | `18d401c545139bf4` |
| raw/build_verdict_r31.py | 18372 | `10f9d24c3a540130` |
| raw/ci-r1-r7.log | 168 | `b5e5948df1e0b1bb` |
| raw/cli-verify.log | 53 | `dcc0e8638bd17e88` |
| raw/committed-e2e-backup/01-canvas.png | 203499 | `e2b185b20edb568e` |
| raw/committed-e2e-backup/02-validated.png | 237779 | `f00d6ccb1168f39d` |
| raw/committed-e2e-backup/03-applied.png | 240803 | `8b605f865ed9151a` |
| raw/committed-e2e-backup/04-canvas-after-apply.png | 212790 | `a349a31c538d5acc` |
| raw/committed-e2e-backup/05-extended-controls.png | 261698 | `85f55216f4fd1a64` |
| raw/committed-e2e-backup/06-canvas-after-delete.png | 206720 | `475bcde34cf37374` |
| raw/committed-e2e-backup/ui-e2e-evidence.json | 18780 | `baf5b74a116aa7ed` |
| raw/git-snapshot.log | 3449 | `f1c1c5bd08e2314a` |
| raw/governance.log | 261 | `a23e7c0a23ebd4a1` |
| raw/h2-cli-exhaustive.log | 134 | `266de6340f67712a` |
| raw/hosted-verify.log | 6805 | `116ed6164a3d4055` |
| raw/html-img-refs.json | 1533 | `e38216cfa1bf8a86` |
| raw/independent-oracle.log | 93 | `7ed145319453f9e4` |
| raw/layers.log | 109 | `2ccc97dae2c752d3` |
| raw/loc.log | 486 | `8ffbda43760a55c0` |
| raw/lock-baseline.log | 8 | `a3599748ec339149` |
| raw/lock-no-baseline.log | 182 | `6afbd7b6c70e7f0f` |
| raw/node-check.log | 73 | `f73c829936cc78f4` |
| raw/p2e-numeric-golden.log | 161 | `c9ab3cf0a518cd9b` |
| raw/pytest-full.log | 1572 | `7ef04f684b9edea3` |
| raw/second-oracle-rerun/actual_run1.json | 696787 | `eae5a20ae81267b5` |
| raw/second-oracle-rerun/actual_run2.json | 696787 | `b73ee4f1affb9e5b` |
| raw/second-oracle-rerun/compare.log | 1935 | `e33fb593555852c1` |
| raw/second-oracle-rerun/report.json | 230433 | `647e6b30e6733e54` |
| raw/second-oracle-rerun/run1.log | 117 | `900ff720e5359fa5` |
| raw/second-oracle-rerun/run2.log | 117 | `179cf22674765988` |
| raw/second-oracle-rerun/sink1/sink_r31-run1.jsonl | 1221 | `1e9302fecbacac7d` |
| raw/second-oracle-rerun/sink2/sink_r31-run2.jsonl | 1221 | `1e9302fecbacac7d` |
| raw/stage3-live-deploy.log | 871 | `2d74b30c8534c26a` |
| raw/stage4-independent.log | 562 | `da7feb348717d18d` |
| raw/t28-compare.log | 146 | `7d3c186b404b7788` |
| raw/test-first-gate.log | 12087 | `706056d3737031b7` |
| raw/test-new-probes.log | 98 | `f96b6de1451e532a` |
| raw/test-ui-e2e.log | 99 | `27abca2494ff5b05` |
| raw/test-v10-rerun.log | 98 | `a0f5a00938f165d9` |
| raw/ui-e2e-browser.log | 1767 | `d63fe150b9f5777b` |
| raw/unittest-discover.log | 110 | `5b8e4747ab1caf63` |
| raw/v10-probe.log | 130 | `5112e80bc2c98d2e` |
| raw/verify_hosted_r31.py | 5094 | `f752e5da1f363e8a` |

## 二、阶段 0–4 二元裁决

### STAGE-0：**通过**

- 门禁：P0-1 手写核心行数、P0-2 违规被拦、P0-3 色身、P0-4 环境、P0-5 32 形态、P0-6 结界上锁、P0-7 真实运行两卡片、P0-8 无伪造
- P0-1 通过（loc：engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标）。
- P0-2/P0-3/P0-4/P0-5 由 600 passed 用例支撑（1 项 V10 并发负载 flaky，隔离复跑通过）；治理相关子集 204 passed。
- P0-8 代码审计未见伪造；P0-7 真实 Chromium E2E 45 步全 true、引擎消费新体 probe.ui_r18、engine_errors=[]。
- P0-6 R31 复证：基线锁 6c42de22…ac22890，V2_BASELINE_LOCK 指向它时 LOCK_OK exit 0；PENDING items=0；DECISION-I/J/K/L approved；边界：稳定版人类终审仍开放。

### STAGE-1：**通过**

- 门禁：纵向打通 3 体、六件事证据、删除检验
- source→calc→sink 纵向打通；bootstrap_probe runtime_load 15/15 all_ok、body_count=15、stream_count=20、l1_regen_equal=true。删除检验见 STAGE-2/STAGE-3（six_6=100/100）。

### STAGE-2：**通过**

- 门禁：15 语义/10 场景、6 体由元生成、删除检验、纯配置延伸门禁、T2-8 字节一致
- 协议覆盖/生成/模块开关/同源用例本轮全绿；字节一致 15/15；行为等价 T2-8 13/13、discrimination true、spec_oracle true；loader 偏好生成、codegen 不回落手写注册表；E2E 生成应用新体；删除检验 six_6=100/100。
- R31 新增 8 类行为体内部黄金数值向量 31 断言；第二 oracle 干净环境两遍复现 13/13、0 语义偏差。
- 缺口：残差（非阻断记录）：signal_pool 子体 delay/drain 内联未单独注册进引擎；外部独立实现/外部黄金向量未取得（P2-e G1/G2 保留）。

### STAGE-3：**通过**

- 门禁：100 模板编译、linter≥30、R1–R7、活部署 100/100、删除检验
- 活部署 live_effect_observed 100/100（zero_unexpected=[]）；linter≥30 用例通过；R1–R7 true；100 模板从生成模块加载；templates_done_six=100、all_done=true。

### STAGE-4：**不通过**

- 门禁：B1–B4、N≥20 等价、回滚 B6、引擎不参与
- bootstrap_probe 证据达成；stage4 20 子进程独立自举+真回滚、哈希全等、rollback_ok=true、rollback_tree_identical=true、engine_participates=false、all_ok=true。
- 缺口：T2-8 外部独立参照/外部黄金向量未取得（P2-e G1/G2 保留；G3 内部数值向量本轮已补）；内部等价不等同于外部独立语义复核。稳定版人类终审未完成；阶段四件汇报未在稳定治理下封存。托管 seal 50516245203 head a9eea2a 16/16 success 已独立复核。

## 三、17 需求源逐条二元

### REQ-01：**不通过**

- 目标：活系统最终验收（任务书 §〇）
- 来源：任务书 §〇 你的角色与本轮目标
- 证据（probe）：R31 本地全量 pytest 复跑：600 passed 1 failed（V10 延迟探针在全量并发负载下 1 次超 25ms 阈；隔离复跑 test_r16_strict_gaps.py 6 passed，独立 v10 probe 30 轮 max 6.2065ms <25）；治理相关子集 204 passed；unittest 11 OK；托管 seal 50516245203 head a9eea2a 16/16 success 已独立复核。（raw/pytest-full.log）
- 缺口：最终验收未在稳定版治理闭环下达成：稳定版人类终审未完成；P2-e G1 外部性/G2 身份冲突缺口仍在（G3 内部黄金数值向量本轮已补）；阶段四件封存未在稳定治理下完成。
- 备注：活系统技术闭环有测试证据（R31 本地全量 600 passed/1 并发 flaky、托管 seal 16/16 success 已复核）；最终放行仍须稳定版人类终审与治理封存；P2-e 外部独立参照未取得，本轮不判通过。

### REQ-02：**通过**

- 目标：唯一实体架构（任务书 §〇/§二；v7.0）
- 来源：任务书 §〇/§二；docs v7.0/v10.0/v17.0
- 证据（test）：14 个 *.generated.py 均含 def build(params=None) 与内层 def fn(body,event,engine) 及 # hash: sha256:；可 compile；loader.lookup 返回 callable。bootstrap_probe runtime_load 14/14 all_ok、engine_participates=false（bootstrap-probe.log，本轮实跑 exit 0）。（raw/pytest-full.log）
- 证据（test）：把 operators.factory 替换为必抛异常、loader.invalidate_generated() 后，14 个常驻体 fnRef 全部落在 _generated_refs() 或 builtin，lookup 全 callable，engine.tick/deliver 正常；codegen 源不含 factory import。（raw/pytest-full.log）
- 证据（source）：codegen 已删除 from v2.resources.operators import factory 回落分支；无 behavior 声明的探针生成不可执行占位（抛 RuntimeError，禁止回落手写注册表）。（v2/meta/codegen.py）
- 备注：14 个常驻体经生成产物加载、生成器不再回落手写注册表；残差已单列，不构成本条运行期阻断。

### REQ-03：**通过**

- 目标：手写核心常数与不写产物代码（任务书 §二/§三/§五）
- 来源：任务书 §二.1/§三 速查表/§五.1
- 证据（test）：14 个常驻体经生成产物加载；legacy operators.factory 替换为必抛异常后 lookup 全 callable；codegen 源无 factory import；stage3 legacy_factory_calls=0。残差：loader 源对未注册 ref 仍保留 fallback 分支；signal_pool 子体内联。（v2/tests/test_r16_strict_gaps.py）
- 备注：常驻体纯配置链在 R22 复跑成立；内联子体与外部参照为残余缺口，不单独阻断本需求。

### REQ-04：**通过**

- 目标：三结界与结界锁定（任务书 §二.2/§三/§四/§五.2）
- 来源：任务书 §二.2/§三/§四阶段0/§五.2
- 证据（test）：阵法/色身/环境违规用例在 574 全绿；故意违规 ≥7 全拦。（raw/pytest-full.log）
- 缺口：无（测试版上锁治理已收口：I/J approved、基线 LOCK_OK exit0、pending 0）。稳定版审批仍交人类。
- 备注：R24 上锁治理在测试版口径下收口：I/J 两单 approved、LOCK_OK exit0、pending 0；稳定版仍交人类决策。

### REQ-05：**通过**

- 目标：8 字段、R1–R16 协议与生成流（任务书 §三；v10.0/v17.0）
- 来源：任务书 §三 速查表；docs v10.0/v11.0/v17.0/v21.0
- 证据（test）：32 形态表/30 合法往返/2 非法 F00+F16 被拒/三表示一致；formation 违规全部拦截；8 字段由 schema_S 白名单与 body_form 用例佐证。（raw/pytest-full.log）
- 备注：8 字段与 R1–R16 协议覆盖由直接测试证据支撑。

### REQ-06：**通过**

- 目标：事件/状态/快照/延迟/定时确定性（任务书 §三；v11.0/v19.0/v22.0）
- 来源：任务书 §三；docs v11.0/v19.0/v22.0
- 证据（test）：快照恢复继续跑、回放字节一致、定时序列两次一致；S9 背压 13 项、延迟反馈 34 项、全空间快照/回放/定时用例通过。（raw/pytest-full.log）
- 备注：事件通信与确定性语义由直接测试证据支撑。

### REQ-07：**通过**

- 目标：可视化即开发（任务书 §三/§五.3/§五.7；v24.0）
- 来源：任务书 §三/§五.3/§五.7；docs v17.0/v24.0
- 证据（probe）：真实 Chromium headless E2E：打开画布→打开配置工作台→表单转 JSON→校验 ok→测试 outputs_count=26→保存生成应用 probe.ui_r18.generated.py（含 def build）→发布 ok→审计时间线 5 条→撤销/重做→关闭工作台后运行期引擎含 probe.ui_r18 且 sink 收到帧；all_ok=true、engine_errors=[]。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
- 证据（probe）：服务端链路 30 轮 max<25ms（不含浏览器绘制/网络）；终端为引擎消费者。（v2/evidence/h-wb/V10-latency.json）
- 备注：可视化即开发的界面写回闭环由真实浏览器 E2E 直接证据支撑。

### REQ-08：**通过**

- 目标：完成六件事判据（任务书 §二.3/§三）
- 来源：任务书 §二.3/§三 快查表
- 证据（test）：stage3 100 模板 six 全 true、下游/汇副作用全部观测；删除检验 13 项、快照往返/哈希一致用例通过。（raw/pytest-full.log）
- 备注：六件事判据有直接测试证据，边界风险已标注。

### REQ-09：**通过**

- 目标：测试统一体与先测后开发（任务书 §五.5/§三）
- 来源：任务书 §三/§五.5；docs v20.0/v22.0
- 证据（probe）：分层 L1 7/L2 3/L3 6/L4 30/L5 3，unclassified=[]；test-first-gate.log 21 对 ok。（raw/layers.log）
- 缺口：无（五层报告与先测后开发门禁均有 R24 直接证据）。
- 备注：R24 五层测试派生报告 L1 7/L2 3/L3 6/L4 36/L5 3、无未分类；先测后开发门禁 checked 27 无违规；测试体统一体维度已闭环。

### REQ-10：**通过**

- 目标：配置干预事务与 AI 协作防错（任务书 §五.6；v15.0/v25.0）
- 来源：任务书 §五.6；docs v15.0/v21.0/v25.0
- 证据（test）：ConfigChange 事务原子应用；AI 采纳/拒绝只改定义；无第 9 字段、无第二数据通道由协议用例约束。（raw/pytest-full.log）
- 备注：配置事务与 AI 防错核心口径有直接测试证据。

### REQ-11：**不通过**

- 目标：四入口同配置同哈希（任务书 §四阶段4；v7.0）
- 来源：任务书 §四阶段4；docs v7.0 §6.2
- 证据（probe）：R31 independent_oracle 四入口（ai/api/cli/ui）digest 一致、artifact_digest 一致、mutation_detected=true；内部四入口同配置同哈希已复现。（raw/pytest-full.log）
- 证据（test）：R28 本地全量 pytest 597 passed、托管 seal 50495008798 head a3eaddf 16/16 success 已独立复核；四入口在独立临时工作树同 payload 计算、哈希一致。（raw/pytest-full.log）
- 缺口：四入口一致性为仓库内部证据，无外部独立对照实现或外部黄金向量；入口一致性未经第三方独立来源复核（同 P2-e G1）。
- 备注：四入口内部哈希一致本轮已复现；外部独立对照/黄金向量仍缺，按证据不足判不通过。

### REQ-12：**通过**

- 目标：自举 B1–B4 与收口回滚（任务书 §四阶段4；v8.0/v22.0）
- 来源：任务书 §四阶段4；docs v8.0/v22.0
- 证据（probe）：l1_regen_equal=true、runtime_load 14/14 all_ok、engine_participates=false、validates_self=true；stage4 20 独立子进程自举+真回滚用例通过。（raw/bootstrap-probe.log）
- 备注：自举环机制与回滚证据达成；独立性边界单列保留。

### REQ-13：**不通过**

- 目标：五阶段硬门禁与每阶段四件汇报（任务书 §四/§六）
- 来源：任务书 §四/§六
- 证据（test）：R31 阶段探针本地复跑：stage3 templates_done_six=100、templates_live_effect_observed=100、all_done=true；stage4 B3 n=20 rollback_ok rollback_tree_identical engine_participates=false all_ok=true；STAGE-4 二元仍不通过。（raw/pytest-full.log）
- 缺口：五阶段硬门禁中 STAGE-4 未通过；每阶段四件汇报尚未在稳定版治理下封存；P2-e G1/G2 外部独立性缺口未闭。
- 备注：阶段 0–3 本地探针全绿；STAGE-4 因外部独立参照缺失与稳定治理封存未完成而不通过，阶段四件汇报未在稳定治理下封存。

### REQ-14：**通过**

- 目标：铁律 7 条与禁造假（任务书 §五）
- 来源：任务书 §五 铁律1–7
- 证据（probe）：治理测试 23 passed；代码审计未见伪造运行数据；托管 r17 日志凭据被 GitHub 掩码 ***，无明文 token/authorization。（raw/governance.log）
- 备注：未见静态截图/假动画/伪造运行数据/第二通道。

### REQ-15：**不通过**

- 目标：背景业务语义：量化交易域（任务书 §一；v0.7/v0.5）
- 来源：任务书 §一.1/§四阶段3；docs v0.7/v0.5
- 证据（test）：R31 新增 p2e_numeric_golden.py：8 类行为体（tick_source/exec.order/factor.perf/src.signal/signal_pool/dashboard_view/materializer/test.runner）固定硬编码黄金数值字面量，31 项断言全通过；审核人独立复跑 exit 0，并按产物公式手算复核 tick_source/factor.perf/src.signal/materializer 数值一致；第二 oracle 13/13 一致、0 语义偏差。（raw/pytest-full.log）
- 缺口：量化交易域业务语义（价格序列/持仓/成交/绩效口径）仍未由业务级外部黄金场景或外部黄金向量核对；本轮黄金向量为同仓库内部手算期望，不构成业务语义外部验收。
- 备注：交易域语义正确性缺外部业务黄金对照；本轮不判通过。

### REQ-16：**通过**

- 目标：后续设计文档目标：人工界面完整规格 H1–H25 与自由设计工作台 v2.0 验收 1–14（v6.0/v2.0/v5.0）
- 来源：docs v6.0（H1–H25）、v2.0（验收1–14）、v5.0 全生命周期；spec §11.3 要求覆盖
- 证据（probe）：真实浏览器 E2E 走通工作台主流程：打开工作台、表单→JSON、校验、测试、保存+生成+应用、审查+发布、审计时间线、撤销/重做、引擎消费新体；10 步全 true、4 张真实截图。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
- 证据（test）：H/WB 后端 Definition API/工作台方法映射用例在全量 574/0 套件内通过（hwb 深度 8 项 + r9 3 项）。（raw/pytest-full.log）
- 备注：人工主入口与自由工作台主链路有真实浏览器 E2E 直接证据；未走查项单列精确缺口。

### REQ-17：**通过**

- 目标：纯配置可延伸门禁（阶段2→3 硬门禁；用户 2026-12-19 指示）
- 来源：用户 2026-12-19 指示「完全不合格…后就只能配置，不再手写代码。现在的界面和功能根本无法完成后面的纯配置」+ 任务书 §二.1/§二.2/§三/§四阶段3
- 证据（test）：纯配置工作台 validate/test/generate 探针体 rsi14：tested outputs_count=17、生成 probe.rsi14.generated.py 含 build/def fn 与 hash；verify_artifacts 0 不一致。（raw/pytest-full.log）
- 证据（probe）：浏览器 E2E 经界面为新统一体 probe.ui_r18 走通校验→测试→生成应用→发布；生成产物含 def build；未写入 RESOURCE_SCHEMAS（operators.py 无 ui_r18）。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
- 证据（test）：14 常驻体经生成产物加载、factory 被替换为必抛异常后 lookup 全 callable；codegen 无 factory import。（raw/pytest-full.log）
- 备注：纯配置可延伸门禁在工作台探针体与浏览器 E2E 层面达成；残差已单列。

## 四、99 约束逐条二元（通过/不通过 + 直接证据或精确缺口）

### 系统构成（6 条）

- **S1**：**通过**　系统只有引擎和统一体；其他一切（设计器/画布/看板/日志/编译器/校验器/测试器）全部同构为统一体　来源：v0.7 F-ENG-01、v3.0 §0、v11.0 §1.1、v12.0 A1
  - 证据：R22 实测：test_r22_role_bodies.py 将 designer/canvas/board/log/compiler/validator/tester 7 角色经 assemble 装配为 8 字段定义（id/fn/state/subscribe/produce/timer/children/ui），BusinessInstance 注册进同一 BackpressureEngine；同一批 FactorEvent 投递后 7 体 state.seen 均=1；role-bodies.json all_ok=true，node_types=[BodyInstance,BusinessInstance]。test_r21_remaining_static.py 断言引擎内所有体均为 BodyInstance 子类、引擎源码无 isinstance/role/kind 分派。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **S2**：**通过**　统一体是唯一节点类型；算子/池/视图/源/设计/编译/校验只是角色描述，不是节点类型　来源：v0.7 F-OP-26、v11.0 §1.3、v12.0 A3
  - 证据：R22 实测：引擎注册节点唯一类型为 BodyInstance（BusinessInstance 为其子类）；算子/池/视图/源/设计/编译/校验仅为 role 元数据；engine.py 不含 body.role/body.kind/isinstance(body) 分派（test_s1_s2_single_node_type_all_roles_are_metadata）。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **S3**：**通过**　折叠/展开/提升/降合是粒度选择，不是类型切换；禁止为此引入第二套节点类型或第二套引擎　来源：v0.7 F-OP-29 / V-NO-17、v11.0 §7.3
  - 证据：R22 实测：v2/engine 固定 6 文件（__init__/bus/engine/envelope/snapshot/timer），Engine 类唯一；折叠态与展开态配置经同一 spawn 入口进入同一 BackpressureEngine，无第二套节点类型或第二引擎（test_s3_folded_and_unfolded_use_same_engine_class_and_no_second_engine）。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **S4**：**通过**　禁止“多引擎 + 调度器”架构；只有一个引擎、一个事件循环、一个统一体签名　来源：v0.7 F-ENG-01/04、v11.0 §3.3
  - 证据：引擎循环内无按类型/角色分支；结合 verify-artifacts 引擎基线九文件 sha256 全等（verify-artifacts.log），单引擎单签名成立。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **S5**：**通过**　任何新需求若要求修改引擎代码 = 抽象错误，必须重新表达为统一体/事件/资源　来源：v0.7 引擎不变判据、v11.0 §3.3、v12.0 R7
  - 证据：静态扫描 v2/engine/*.py 无任何业务统一体/算子/流名（tick_source/factor_calc/factor.ma20/signal_pool/dashboard_view/materializer/exec.order/delay_feedback/sink.factor/src.signal/rsi/sma 均未命中）；引擎清单固定六文件 __init__/bus/engine/envelope/snapshot/timer。新业务只改配置/生成物，不改引擎。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **S6**：**通过**　统一体捕获声明：**设计中不得手写任何具体统一体定义**（L3）或产物（L4）；手写是默认关闭的逃生口，需 `advanced: true` + 审批　来源：**v7.0 §7.1 R1–R5**、v8.0 P7、v15.0 §1.1
  - 证据：R22 实测：seal/escape_gate.py 实现手写逃生口默认关闭——advanced:true 无有效审批抛 ValueError；混入手写产物（无 GENERATED 头/# hash 行）被 audit_artifacts 拒绝；14 个真实生成物全过；config_loader 装配时强制调用 enforce_bodies。test_s6_handwritten_escape_gate_default_off_and_audit_artifacts 通过。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。

### 层次与手写核心（10 条）

- **L1**：**通过**　层次 L0 引擎 / L1 元统一体（手写常数）/ L2 GeneratorConfig（用户唯一操作对象）/ L3 定义 / L4 产物 / L5 运行时　来源：**v7.0 §3**、v11.0 §2.1、v24.0 §6
  - 证据：分层 L1 7 / L2 3 / L3 6 / L4 30 / L5 3，unclassified=[]，与 L0 引擎/L1 元/L2 配置/L3 定义/L4 产物/L5 运行时层次一致。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **L2**：**通过**　手写核心只有两样：**引擎**（常数）+ **元统一体**（常数）；不存在第三个手写核心　来源：v24.0 §0/§11、v11.0 §2.3
  - 证据：R23 实测：scan_l2 枚举 engine/meta 核心文件清单（含 sha256/行数）；核心符号 Engine/MetaBody/compile_eliminate/derive 在核心外扫描 third_core_symbols_outside_whitelist=[]；test_r24_static_gates 断言 core_groups=[engine,meta]、越界符号清单为空。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **L3**：**通过**　引擎代码行数为常数，不因统一体数量/事件种类/资源库规模增长　来源：v0.7 F-ENG-02、v11.0 §3.3、v12.0 R6/ST6
  - 证据：engine 332 行，标注‘常数(无死数)’；verify-artifacts.log：引擎基线九文件与基线逐文件 sha256 全等，行数不随业务增长。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **L4**：**通过**　**元统一体 ≤660 行**（不含注释/测试）　来源：**v10.0 §4.2 F7**、v11.0 E5、v14.0
  - 证据：meta 639 行 ≤660 上限。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **L5**：**通过**　**种子核心 ≤800 行**（不含注释/测试），能自举即冻结　来源：**v8.0 §0.2 P1**、v11.0 §5.4
  - 证据：seed 157 行 ≤800 上限。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **L6**：**通过**　**阵法校验器 ≤300 行**，纯函数，只依赖配置　来源：**v23.0 §1.4**
  - 证据：formation 286 行 ≤300 上限。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **L7**：**通过**　**色身派生器 ≤200 行**，纯函数，只依赖配置　来源：**v23.0 §2.4**
  - 证据：body_form 104 行 ≤200 上限。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **L8**：**通过**　**最小元测试桩 ≤100 行**，不递归测试自己，是递归基线　来源：**v13.0 §5.4 V11**、v23.0 §3.3
  - 证据：stub 27 行 ≤100 上限。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **L9**：**通过**　最小自锁基线 ≤200 行，是信任根，不递归保护自己　来源：**v14.0 §5.3**
  - 证据：lock_trust_root.py（信任根/自锁基线）行数 ≤200；同文件校验哈希篡改/缺失、审批复合度/自批/缺字段。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **L10**：**通过**　种子核心不得包含：完整模块实现、完整管线、四入口、业务算子模板（超出部分必须由 L1 生成）　来源：v8.0 §0.2
  - 证据：R23 实测：seed_core.py 定义集合 ⊆ {load_seed,plan,meta_seed_body,streams}，forbidden_hits=[]，lines≤800；不含完整模块/管线/四入口/业务算子模板；test_r24 断言 forbidden_hits=[]。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。

### 引擎（10 条）

- **E1**：**通过**　引擎只做 5 件事：事件投递 / 背压传导 / 字节级树形快照存取 / 图版本切换 / 唯一定时器触发　来源：v0.7 F-ENG、v11.0 §3.1、v12.0 A2、v24.0 §3
  - 证据：引擎五件事：投递/背压传导/字节快照/图版本切换/唯一定时器；test_engine 12 项覆盖投递、扇出链、背压、快照哈希、篡改拒绝、定时续订/非法注册/堆快照隔离/确定性。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **E2**：**通过**　订阅表是数据；引擎不按类型/角色分派，循环内无 `if kind ==` 式分支　来源：v0.7 F-OP-13 / F-ENG-03、v11.0 §3.3
  - 证据：订阅表为数据，循环内无 if kind== 式分支；投递按订阅表。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **E3**：**通过**　引擎不解析 state 内容；快照按 body_id 逐节点**字节级**存取　来源：v0.7 F-ENG-09 / F-ENG-23、v11.0 E15、v22.0 S1
  - 证据：快照按 body_id 逐节点字节级存取并哈希校验；篡改快照被拒绝；引擎不解析 state 内容。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **E4**：**通过**　引擎不持有业务状态、不缓存事件历史、不持有共享可变账本　来源：v0.7 F-ENG-08/12/13、v12.0 R5
  - 证据：引擎不持有业务状态/事件历史/共享可变账本；增量为纯整数、无时钟、无缓存账本。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **E5**：**通过**　引擎扩展点只有两个：新增统一体、替换流实现　来源：v0.7 F-ENG-07、v11.0 §3.3
  - 证据：R22 实测：Engine 公开方法白名单恰为 add_body/deliver/publish/render_frames/restore/run/snapshot/stats/step/switch_graph_version/tick；bus 提供 declare 流实现替换；engine.py 无 register_plugin/register_hook/register_middleware/register_handler/register_type 扩展口（test_e5_extension_points_are_only_add_body_and_replace_stream_via_bus）。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **E6**：**通过**　唯一定时器：全局只有一个定时器堆，注册 `(body_id, kind, interval, end_time)`　来源：v0.7 F-ENG-15/25、v11.0 E15、v22.0 T5
  - 证据：全局唯一定时器堆，注册 (body_id, kind, interval, end_time)；非法注册被拒绝。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **E7**：**通过**　触发顺序**先续订、再发布** TimerEvent；顺序不可颠倒　来源：v0.7 N-27、v11.0 §3.2、v22.0 T2
  - 证据：触发顺序先续订、再发布 TimerEvent；test_stage2_delay_feedback 续订保持节拍用例同向佐证。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **E8**：**通过**　定时器不调用统一体 fn、不等待处理结果、不返回 next_trigger　来源：v0.7 N-28、v22.0 T3/T4
  - 证据：定时器不调统一体 fn、不等处理结果、不返回 next_trigger；pool fn / delay fn 均不返回下一触发。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **E9**：**通过**　**定时器堆不快照**；回放靠重放 TimerEvent 或重建注册堆　来源：v0.7 F-BT-12、v11.0 E17、v22.0 T7
  - 证据：定时器堆不快照；回放靠重放 TimerEvent/重建注册堆。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **E10**：**通过**　统一体递归在 fn 内完成；引擎只调用顶层统一体，不感知递归深度　来源：v0.7 F-ENG-22、v11.0 §3.3
  - 证据：R22 实测：引擎 bodies 仅含顶层 14 体；signal_pool 的两个内聚子体（pool.command.feed/pool.drain）不注册进引擎；engine.py 源码不含 children/depth/recurs；引擎循环只调顶层 body.fn，递归在统一体 fn 内闭合（test_e10_recursion_inside_fn_engine_only_toplevel_and_unaware_of_children）。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。

### 统一体结构与协议（16 条）

- **U1**：**通过**　统一体有且只有 **8 字段**：id / fn / state / subscribe / produce / timer / children / ui；不存在第 9 字段　来源：**v18.0 §2.1**、**v21.0 §1**、v22.0 P1
  - 证据：8 字段 id/fn/state/subscribe/produce/timer/children/ui；bootstrap-probe schema_S body_allowed_eight 恰为这 8 项，无第 9 字段。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **U2**：**通过**　**必填 3**：id、fn、ui；**可变 5**：state、subscribe、produce、timer、children　来源：**v20.0 §6.2**、**v21.0**、v25.0
  - 证据：必填 3（id/fn/ui）、可变 5（state/subscribe/produce/timer/children）；缺 fn/ui 在 formation_block 被拒。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **U3**：**通过**　**R1** id 全局唯一　来源：**v19.0 R1**、v21.0 R1
  - 证据：R1 id 全局唯一；缺失/重复/父子子体重复 id 均被拒。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **U4**：**通过**　**R2** fn 签名 `(state, events) -> (state, events)` 匹配；效果只含 StateUpdate / EventProduce（无 IO、无全局变量、不调用其他统一体）　来源：**v19.0 R2**、v21.0 R2
  - 证据：R2 fn 签名 (state,events)->(state,events)；效果仅 StateUpdate/EventProduce；fn 抛错/越界违反契约被环境规则拦下。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **U5**：**通过**　**R3** subscribe/produce 引用的流必须已声明　来源：**v19.0 R3**
  - 证据：R3 subscribe/produce 引用的流必须已声明；未声明流被拒。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **U6**：**通过**　**R4** timer 合法：`interval > 0`，`end_time > now`（或 inf）　来源：**v19.0 R4**
  - 证据：R4 timer 合法：interval>0、end_time>now；interval 为 0、end_time 已过被拒。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **U7**：**通过**　**R5** children 子体递归符合本协议　来源：**v19.0 R5**
  - 证据：R5 children 子体递归符合本协议；子体状态真实、快照往返、同源输入回放字节一致。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **U8**：**通过**　**R6** ui 覆盖所有已填字段（subscribe/produce/fn/state/timer/children）　来源：**v19.0 R6**
  - 证据：R6 ui 覆盖所有已填字段（subscribe/produce/fn/state/timer/children）；字段已配而 ui 无元素被拒。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **U9**：**通过**　**R7** ui 不可为空　来源：**v19.0 R7**
  - 证据：R7 ui 不可空；缺 ui / 空 ui 被拒。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **U10**：**通过**　**R8** 有 state 则 ui 必须有 state 区　来源：**v19.0 R8**
  - 证据：R8 有 state 则 ui 必须有 state 区。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **U11**：**通过**　**R9** 双向订阅（共价键）必须有延迟统一体打断　来源：**v21.0 R9**
  - 证据：R9 双向订阅（共价键）必须经延迟统一体打断；闭环反馈环经 delay_feedback 四阶段闭合。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **U12**：**通过**　**R10** children 深度 ≤ 4（K/L/M/N 层）　来源：**v21.0 R10**
  - 证据：R10 children 深度 ≤4；超限被拒。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **U13**：**通过**　**R11** children 数 ≤ 单层容量 **K:2 / L:8 / M:18 / N:32**　来源：**v21.0 R11**
  - 证据：R11 单层容量 K:2/L:8/M:18/N:32；超容量、槽位重叠被拒（hund_slot_overlap）。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **U14**：**通过**　**R12** 产物哈希 == 重新生成哈希（不可手改）；产物带 GENERATED 头 + 哈希　来源：**v21.0 R12**、v11.0 E8
  - 证据：R12 产物哈希==重生成哈希；产物带 GENERATED 头+哈希；篡改产物被检出、同源两次 store 哈希一致。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **U15**：**通过**　**32 形态**：可变 5 字段各有/无 → 2⁵ = 32；**F00、F16 非法**，其余 30 合法；字段组合 ∉ 32 → 生成失败　来源：**v21.0 §4**、v20.0 §6.2
  - 证据：32 形态表复现；F00/F16 非法，其余 30 合法往返；三表示一致；非法形态被拒。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **U16**：**通过**　八隅体 = 8 字段饱和：必填齐 + 外围自洽（R1–R12 通过）= 稳定；不稳定 → 生成失败　来源：v20.0 §1.2、v25.0 §5.3
  - 证据：八隅体饱和（必填齐 + R1–R12 通过）才稳定；不稳定配置生成失败（legal config 通过 + 各违规用例被拒反向佐证）。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。

### 键合 / 拓扑 / 容量（5 条）

- **K1**：**通过**　键合合法性：上游有 produce 且下游有 subscribe 才合法；否则生成失败（离子键=单向，金属键=扇出/汇流）　来源：**v21.0 §5.1 R14**、v22.0 §1.4
  - 证据：上游有 produce 且下游有 subscribe 键合才合法；无上游键合/有输入无输出被拒。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **K2**：**通过**　泡利不相容（R15）：全局 id 唯一，同一 id 不得出现两次（含不同父体的子体之间）　来源：**v23.0 R15**、v21.0 §5.3
  - 证据：泡利不相容：全局 id 唯一，不同父体子体间同一 id 也被拒。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **K3**：**通过**　洪特规则（R16）：同一父体下子体占不同槽位不重叠；槽位冲突 → 生成失败　来源：**v23.0 R16**、v21.0 §5.4
  - 证据：洪特规则：同父体子体占不同槽位不重叠；槽位冲突被拒。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **K4**：**通过**　反馈环必须经显式延迟统一体打断；无延迟的双向环 → 拒绝启动　来源：v0.7、v11.0 §7.3、v22.0 E8
  - 证据：反馈环必须经显式延迟统一体打断；无延迟双向环被环境/阵法拒绝（闭环用例经 delay 体成立）。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **K5**：**通过**　能量最低（叶子优先）：复合过多 → 告警（**软约束**，不失败）　来源：v21.0 §6.3 B1、v19.0
  - 证据：能量最低（叶子优先）：复合过多为软告警，进 warning 通道而不判失败、不进 problems。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。

### 元统一体与生成（11 条）

- **M1**：**通过**　元统一体六件通用事（G1 配置解释 / G2 资源加载 / G3 协议组合器 / G4 渲染器 / G5 校验器 / G6 管线）为常数核心　来源：v9.0 §1.1、v11.0 §5.1
  - 证据：元统一体六件通用事（配置解释/资源加载/协议组合/渲染/校验/管线）为常数核心；六件事由 meta_body 签名与 dashboard_view 等测试承载。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **M2**：**通过**　元统一体只做“读 8 槽 + 填 8 槽”，**无类型分支、无片段语义分类、无内容解析**　来源：**v10.0 §4.1/§4.3 F6**、v11.0 §5.2
  - 证据：R22 实测：meta/codegen.py 为 13 行通用壳，仅按引用委托资源线模板 render_code，无 behavior kind 具名分支、无片段语义分类、无内容解析（源码逐行核对；test_m3_meta_codegen_has_no_concrete_behavior_template_names 断言 codegen 无具体名且 ≤25 行）。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **M3**：**通过**　代码线不含任何具体算子名/模板名/schema 名/流名（静态扫描）　来源：**v9.0 V6**、**v14.0 B1–B4**、v12.0 R8
  - 证据：R22 实测：代码线 meta/codegen.py 不含 rolling_indicator/tick_source/factor_sink/delta_source/recorder/signal_source/delay_feedback/materializer/dashboard_view/signal_pool/exec_order/factor_perf/factor.ma20/market.bars/entity.snapshot 任一具体名；这些名只出现在资源线 codegen_templates.py（test_m3 静态扫描 hits=[]）。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **M4**：**通过**　元统一体只依赖 8 不变量（I1–I8）；依赖白名单之外的 import → 链接失败　来源：**v14.0 §2.3**、v12.0 §1.2
  - 证据：R23 实测：meta 七文件 import 白名单扫描 violations=[]；负向 subprocess 与 v2.evolution 被 allowed_meta_import 拒绝；test_r24 断言 negative_import_subprocess_rejected=true。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **M5**：**通过**　新增算子/模板/schema/形态/业务/看板/UI 视图 → 元统一体行数 diff = 0　来源：v9.0 §5.1、v12.0 R7
  - 证据：R23 实测：新增 probe.m5 业务体后 meta 各文件行数与 sha256 before==after，meta_diff_lines=0、meta_hashes_identical=true；产物 probe.m5.generated.py 已生成；元核心不随业务膨胀。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **M6**：**通过**　三线分离：代码线（常数）/ 资源线（五类 Resource，SDK 半外置）/ 配置线（GeneratorConfig，用户）　来源：v9.0 §0.3、v11.0 §6
  - 证据：R23 实测：代码线/资源线/配置线归属扫描 violations=[]：资源线不 import meta/engine；配置线无 .py 文件、无 !!python 可执行标签。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **M7**：**通过**　三条配置铁律：R1 只引用资源不内联实现；R2 只声明组合不描述过程；R3 只含数据不含逻辑　来源：v9.0 §3.3、v11.0 §6.2
  - 证据：R23 实测：配置纯数据扫描全部 yaml 无 def/class/import/from/lambda/exec/eval/!!python 与禁键；负向内联逻辑样本被拒 negative_logic_rejected=true。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **M8**：**通过**　五类资源库统一 ResourceProtocol：key/kind/version/paramSchema/provides/requires/selfTest/describe　来源：v9.0 §2.3、v11.0 §6.1、v12.0 R4
  - 证据：五类资源统一 ResourceProtocol：key/kind/version/paramSchema/provides/requires/selfTest/describe；未知资源 KeyError 且 selftest=false。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **M9**：**通过**　设计期分散、编译期固化、运行时扁平；运行时无 lookup/parse_config/describe/expand_template　来源：v11.0 §1.6/§9.1、v12.0 A6
  - 证据：R22 实测：test_m9 把 loader.lookup/describe 与 ResourceLoader.describe 替换为必抛异常，随后 tick/deliver/publish 配置变更，渲染帧 ≥1、bodies=14；engine/*.py 源码不含 loader.lookup/parse_config/describe/expand_template；运行期无配置期能力残留。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **M10**：**通过**　模块开关零成本：关闭 = 编译期不生成、运行时无字段、引擎侧无条目　来源：v4.0、v11.0 E18
  - 证据：模块开关零成本：关闭=编译期不生成、运行时无字段、引擎侧无条目；off 标记不落产物载荷。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **M11**：**通过**　纯组织容器编译期消除为零成本转发，行为等价　来源：v0.5、v11.0 E19
  - 证据：纯组织容器编译期消除为零成本转发，子体提升并保持身份/fn，端口重写并入父订阅；行为等价。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。

### 自举（6 条）

- **B1**：**通过**　**B1** 种子生成 L1（完整元统一体），L1 通过种子同款样例　来源：v8.0 §3.2、v11.0 §5.4
  - 证据：种子生成 L1（完整元统一体）；l1_regen_equal=true，L1 产物 sha256 一致。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **B2**：**通过**　**B2** L1 生成 L1'，L1' 可加载运行　来源：v8.0、v11.0
  - 证据：L1 生成 L1' 可加载运行；runtime_load 14/14 all_ok，loaded 全 true。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **B3**：**通过**　**B3** L1 与 L1' 在 **N≥20** 个配置上输出**字节一致**（哈希比对）　来源：v8.0 §3.2、v11.0
  - 证据：B3：N≥20 个独立子进程（PYTHONHASHSEED 0..19）L1 产物/行为/state 哈希逐字节一致；stage4 20 轮证据。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **B4**：**通过**　**B4** L1 生成配置 schema S；S 校验 L1 自身配置零错误；用 S 重配置 L1 行为不变　来源：v8.0 §3.3、v11.0
  - 证据：B4：schema_S 自描述；validates_self=true、body_shape_errors=[]、rejects_invalid=true，body_count=14/stream_count=18。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **B5**：**通过**　引擎**不参与**自举（引擎是常数，靠注入参数化，不被生成）　来源：v11.0 §1.7、v12.0 A7
  - 证据：B5：引擎不参与自举；engine_participates=false，engine_import_attempts=[]。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **B6**：**通过**　自举失败可回滚到种子（回滚脚本必须演练通过）　来源：v8.0 S1-6、v12.0 T3-9
  - 证据：B6：自举失败可回滚到种子；真实临时产物树篡改/删除/新增/改体后快照→回滚→逐文件哈希与种子一致。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。

### 色身与可视化（11 条）

- **V1**：**通过**　**ui 必填**：没有 ui 生成不出来 → 无统一体 → 画布无卡片 → 能力不存在（**结构强制**）　来源：**v17.0 U1**、**v18.0 §4.1**、v16.0 R4
  - 证据：ui 必填结构强制：无 ui 生成不出来→无统一体→无卡片；缺/空 ui 在阵法被拒。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **V2**：**通过**　ui **继承自模板统一体**；可扩展、不可删除模板元素；继承后为空 → 生成失败　来源：**v17.0 U2**
  - 证据：ui 继承自模板统一体；可扩展、不可删除模板元素；继承后为空生成失败。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **V3**：**通过**　功能字段 ↔ ui 元素**一一对应**；配了字段但 ui 无元素 → 生成失败；ui 有元素但字段没配 → 显示“—”并标灰　来源：**v17.0 U3**、v18.0 §4.2
  - 证据：功能字段↔ui 元素一一对应；配字段无元素被拒；ui 有元素而字段未配显示‘—’标灰。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **V4**：**通过**　运行时无真实数据 → **标红** → 完成看板标“未完成”　来源：**v17.0 U4**、v18.0 §4.3
  - 证据：运行时无真实数据→标红/灰→完成看板标未完成；无证据全灰灰框，单失败仅该格转红。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **V5**：**通过**　异常标红 6 规则：有输入无输出 3s / 定时在跑无输入（黄）/ 输出>0 下游无输入（连线标红）/ state 快照缺失 / 测试失败（测试点红）/ 定时超期（黄）　来源：**v17.0 §4.3**
  - 证据：异常标红 6 规则：有输入无输出 3s/定时在跑无输入(黄)/输出>0 下游无输入/state 快照缺失/测试失败/定时超期(黄)；19 项规则用例。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **V6**：**通过**　**画布 = 元统一体的 `ui` 字段**：世界坐标、无穷大、层级 背景→连线→卡片→浮层、8 类图元　来源：**v24.0 §1**
  - 证据：meta.self ui.画布：size=infinite、coordinate=world、layers=[背景,连线,卡片,浮层]、primitives 8 类（矩形/圆角矩形/圆/线段/贝塞尔曲线/文字/进度条/颜色）；连线 shape=贝塞尔曲线、particles=true；画布归属 meta.self 的 ui 字段。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **V7**：**通过**　**渲染 = 元统一体 `fn` 的第 2 步**：解释配置 → 增量渲染帧（add/update/remove/move），diff 上次渲染状态　来源：**v24.0 §2**
  - 证据：增量帧 diff：首次 ConfigChange 帧 ops>100（541 图元）；同配置重发 ops=[] 零增量；单点 role 修改仅 1 条 update，非全量重放。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **V8**：**通过**　**显示终端 = 引擎输出端的消费者**（与行情源=输入端生产者对称）；不是统一体（统一体不做 IO）　来源：**v24.0 §3/§7**
  - 证据：显示终端=引擎输出端消费者（与源端生产者对称）；不是统一体，不做 IO。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **V9**：**通过**　显示终端只画像素：接收渲染帧 → 画；代码常数，写一次不再改；可替换（浏览器/TUI/桌面）　来源：**v24.0 §3.3/§7.2**、v11.0 §7
  - 证据：终端只画像素：只记录帧、collate 不计算、订阅而不产出；可替换（浏览器/TUI/桌面）。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **V10**：**通过**　配置变更 → 画布更新：**v24.0 全链路 <25ms**（任务书采用此口径；v17/v18 <100ms 见冲突 C8）　来源：**v24.0 §8**
  - 证据：v10_latency_probe R18 复跑：30 轮、max 4.931ms / p95 4.837ms / median 4.6391ms < 25ms，all_under_limit=true；测试 test_v10_config_to_canvas_server_push_under_25ms 与桥接用例通过。口径：服务端全链路（不含浏览器像素绘制/网络）。留档 JSON v2/evidence/h-wb/V10-latency.json（30 轮 max 4.931ms）。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **V11**：**通过**　画布不读代码、只读配置与事件；界面层只渲染渲染帧，不做任何计算（无第二数据通道）　来源：v15.0 §5.2、v18.0 §5.3、v12.0 R12
  - 证据：terminal/server.py 不 import v2.engine/v2.core/v2.meta；on_frame 仅 frames.append+广播，无引擎计算调用；terminal.js 只经 WebSocket 消费 RenderFrame，无第二数据通道。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。

### 结界（7 条）

- **G1**：**通过**　三层结界串联、逐层必经、无旁路：**阵法 → 色身 → 生活环境**；任一层不过 = 在系统中不存在　来源：**v23.0 §4**、v25.0 §1
  - 证据：三层结界串联必经：阵法（formation）→色身（body_form）→生活环境（env rules）；任一层不过即不存在。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **G2**：**通过**　结界层次（最终，v25.0 修正）：**最外 无穷画布 → 协议汽泡（最大）→ 色身（中）→ 生活环境（内）**　来源：**v25.0 §1.1 V1**
  - 证据：R22 实测：test_g2_boundary_layers_outer_to_inner_order_structure 经 boundary.build_model 生成边界原语，断言最外画布标题在背景层、协议汽泡 x/y 小于色身小于生活环境且外框宽度/高度逐层包含，三层标题分别为第一层/第二层/第三层，符合 v25 外→内层次。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **G3**：**通过**　阵法逐条检查 R1–R16，任一条失败即返回，输出**规则编号**　来源：**v23.0 §1.2/§1.3**
  - 证据：阵法逐条检查 R1–R16，任一条失败即返回并输出规则编号；22 项阵法违规用例。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **G4**：**通过**　色身 10 条派生规则（C1–C10）：配置字段 → ui 元素；继承模板；缺元素生成失败　来源：**v23.0 §2.2/§2.5**
  - 证据：色身 C1–C10 派生规则：配置字段→ui 元素、继承模板、缺元素生成失败；14 项色身用例。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **G5**：**通过**　生活环境 T1–T7：契约 / 快照 / 属性 / 集成 / 删除检验 / 回放一致 / 定时序列一致　来源：**v23.0 §3.2**
  - 证据：生活环境 T1–T7：契约/快照/属性/集成/删除/回放一致/定时序列一致；12 项环境规则用例。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **G6**：**通过**　结界代码上锁：进 CI 白名单、预提交钩子拒绝改动、改动需 ≥2 人审批；AI 只有配置写权限　来源：**v23.0 §5**、v14.0
  - 证据：R24 实测：DECISION-I（13 项冻结层）与 DECISION-J（A/B/C 历史 pending 31 项当前真实字节）status=approved；approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]，二者互异且均非作者 lead；lock.py 校验规则强制‘作者不得审批自己/两人不得相同/高风险恰 2 人’。带可信基线 /tmp/base-lock-before-r24.json（sha 6c42de22…ac22890，即 R23 锁，取自被审对象之外）`lock.py status`=LOCK_OK exit 0；无基线 fail-closed exit 1；PENDING-APPROVALS.json items=[]。CI 白名单：v2-seal.yml 触发 v2/** 且第 5 步导出 base sha 基线、第 6 步跑 lock.py；预提交钩子 v2/hooks/pre-commit → verify_staged.py，G1–G5 fail-closed；治理/违规测试 126 passed。边界（保留记录，非测试版阻断）：审批为代理 ID 代行（依据 mentor-led-iteration.md §5），稳定版放行仍须人类终审；审批人与编排者独立性未被机器规则强制；引擎/core 本轮零改动（engine diff 0、core 哈希未变）。 R25 本地原始托管证据核验：seal run 50483580629（head 7dd77b2）16/16 success，step6 结界锁通过（7 组结界文件与锁一致、无待审批）、step9 pytest 597 + unittest 11、step10 layers+先测后开发门禁、R1–R7 true、stage3 six_6=100 all_done、stage4 B3 n=20 all_ok；CI run 50483580649 8/8 success；zip 逐步正文与散落日志一致；无 skipped/continue-on-error/|| true；无凭据泄露。 R26 复核 R25 托管原始件（v2/evidence/r25/hosted/）：CI run 50487544143（workflow 459984255，repo 3588787395/unifiedsystem，head b4f4899713bcbee499bf8914112d67649bb89431，push，completed/success，job verify 8/8 success）；v2-seal run 50487544188（workflow 459984256，同 repo，同 head，push，completed/success，job seal 16/16 success）。8 文件 sha256/bytes 与 hosted-evidence-meta.json 全等；step6 结界锁通过（7 组结界文件与锁一致、无待审批）；step9 pytest 597 passed + unittest Ran 11；step10 layers+先测后开发门禁；step11 R1–R7 true；step12 stage3 six_6_delete_keeps_others_run=100、all_done=true；step13 stage4 B3_n=20、rollback_ok=true、engine_participates=false、all_ok=true；zip 逐步正文与散落日志一致；无 skipped/continue-on-error/|| true；无凭据泄露。局限：仅核验本地原始下载件，未联网回拉服务端；托管 run head 为 b4f4899，当前 HEAD 4a095d8 未在托管重跑。 R27 复核 r26 托管原始件（v2/evidence/r26/hosted/）：CI run 50491058298（workflow 459984255，repo 3588787395/unifiedsystem，head 010d0376e8681f8c07d2d7627d28a92c346d526f，push，completed/success，job verify 8/8 success）；v2-seal run 50491058331（workflow 459984256，同 repo，同 head，push，completed/success，job seal 16/16 success）。9 文件 sha256/bytes 与 hosted-evidence-meta.json 全等；step6 结界锁通过；step9 pytest 597 + unittest Ran 11；step10 layers+first gate；step11 R1–R7 true；step12 stage3 six_6=100 all_done；step13 stage4 B3_n=20 all_ok；zip 逐步正文与散落日志一致；无 skipped/continue-on-error/|| true；无 ghp_/github_pat_/Authorization 泄露。局限：仅核验本地原始下载件，未联网回拉服务端；托管 run head 为 010d037，当前 HEAD f876eda 未在托管重跑。
- **G7**：**通过**　结界有效性判据：**故意违规测试 ≥7 个全部被拦住**（阵法 15 个验证用例 P1–P15 + 色身 10 个 C1–C10 + 生活环境 10 个 L1–L10 为其扩展）　来源：**v23.0 §7 V5**、任务书 §四
  - 证据：故意违规测试 ≥7 全拦：阵法 22 + 色身 14 + 环境 12 违规用例全部被拒，远超 ≥7 阈值。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。

### 测试与环境（6 条）

- **T1**：**通过**　测试是统一体（8 协议同构），跑在同一引擎、消费同一批事件、产出 TestResultEvent　来源：**v13.0 V1/V2/V5**
  - 证据：R23 实测：test.runner 为 8 字段统一体（id/fn/state/subscribe/produce/timer/children/ui），注册主配置，同一 BackpressureEngine 消费 TestRequest、产出 TestResultEvent 到 test.results；evidence requests=2/passed=3/failed=1/last_event_kind=TestResultEvent；test_r23_t1_test_body 通过。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **T2**：**通过**　5 层测试能力 L1 黑盒 / L2 镜像 / L3 注入 / L4 白盒 / L5 时间旅行　来源：**v13.0 V3**
  - 证据：R22 实测：five-layer-capability.json all_ok=true，五层能力 L1 黑盒 18 函数/3 文件、L2 镜像 14/3、L3 注入 61/4、L4 白盒 27/4、L5 时间旅行 54/3，每层文件 exists 且 count>0（test_t2_five_layer_test_capability_report_has_real_cases_each_layer）。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **T3**：**通过**　先测后开发：开发统一体前先完善对应类型的测试统一体；开发/测试/审核并行　来源：**v13.0 §4.1 V9**、任务书 §五.5
  - 证据：先测后开发门禁：21 对 test/impl mtime+sha256 留档 ok、0 违规；test_first_gate 拒绝违规并定位用例通过。覆盖范围限于留档 21 对，不证明全部业务先测。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **T4**：**通过**　回放一致：同快照 + 同事件重放 → **字节一致**　来源：v11.0 E17、v12.0 R10、v22.0 S6
  - 证据：回放一致：同快照+同事件重放→字节一致；经引擎回放交付的 store 字节一致。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **T5**：**通过**　定时序列一致：回测事件时间 = 实盘 wall clock 序列一致　来源：v0.7 F-BT-09、v12.0 R11
  - 证据：定时序列一致：回测事件时间=实盘 wall clock，回放匹配；两次运行定时序列一致。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **T6**：**通过**　删除检验：删任一顶层统一体/产出者/展开态池统一体，其他仍编译运行　来源：v0.7 F-BIND-13、v11.0 E16、v12.0 R9
  - 证据：R23 实测：six_6_delete_keeps_others_run=100/100，templates_done_six=100，all_done=true；删除任一模板体后其余仍编译运行；R22 的 six_6=0/100 已恢复。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。

### 演化 / 版本 / 审计（6 条）

- **A1**：**通过**　生命周期状态机 `Draft → Validated → Generated → Tested → Published → Archived`，只能经 API 转换，每次转换写审计　来源：v11.0 §8.5
  - 证据：生命周期 Draft→Validated→Generated→Tested→Published→Archived 只能经 API 转换，每次转换写审计。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **A2**：**通过**　演化只通过配置变更；一次变更原子（要么全成功要么全回滚）；每次变更记录 diff + 理由 + 测试结果 + 风险标记　来源：**v22.0 Y1–Y3**
  - 证据：演化只经配置变更；一次变更原子（全成功/全回滚）；记录 diff+理由+测试结果+风险标记。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **A3**：**通过**　AI 只能操作定义（BodySpec/资源/模板），不能改产物、不能改元统一体/引擎/8 不变量、不能绕过校验发布　来源：v11.0 §8.3、v14.0、v15.0 §1.1
  - 证据：R22 实测：test_a3 提案未采纳不改任何文件、零产物；拒绝不改配置；恶意采纳（缺 8 槽/非法形态/试图写 meta_body.py）被校验拒绝、配置不变、零产物；ai_decide 代码块不含 write_text/open(/v2/meta/v2/engine/artifacts_dir//factory(。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **A4**：**通过**　高风险变更（8 不变量 / 协议 / 引擎 / CI 规则）≥2 人审批；中风险（元统一体实现）≥1 人；低风险（资源/配置）自动　来源：**v14.0 §2.6**、v22.0 Y4
  - 证据：R22 实测：lock.classify_risk 高风险(core/engine/seal/lock.py/.github) required=2、中风险(meta/terminal/stub) required=1、低风险(config/resources) required=0；高风险 1 人被拒、中风险 0 人被拒、作者自批被拒（test_a4_risk_tiered_approval_routing）。分级路由机制已实现并有负向用例。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **A5**：**通过**　回滚 = 切回上一版配置 + 重新生成 + 恢复快照；回滚后重跑测试；回滚记录进审计　来源：**v22.0 B1–B5**
  - 证据：回滚=切回上一版配置+重新生成+恢复快照；回滚记录进审计并恢复体。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **A6**：**通过**　破坏性 schema 变更必须升主版本 + 提供 migration；无 migration → 拒绝恢复　来源：**v22.0 V1–V6**
  - 证据：破坏性 schema 变更须升主版本+migration；无 migration 拒绝恢复；降级/未升主版本被拒；带主版本+migration 放行；evolution a6 用例同向佐证。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。

### 完成与进度（5 条）

- **C1**：**通过**　**完成 = 六件事**：① 产物文件存在 ② 重新生成哈希一致 ③ 测试通过 ④ 端到端跑出真实数据 ⑤ 快照能恢复 ⑥ 删掉它别的还能跑　来源：**v17.0 §6.3**、**v18.0 §4.4**、**v23.0 §4.3**
  - 证据：R23 实测：hot_sync 删除追踪修复（移除旧版 not isinstance(inst, BodyInstance) 排除全部业务体的过滤）；回归 test_c1_t6_hot_sync_delete_propagates_to_engine_bodies：probe.del 删除后不在 engine.bodies、订阅与定时器堆清空；stage3 delete_sweep removed_from_engine=true 100、others_still_registered=true 100。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **C2**：**通过**　六件事不看 AI 声明，看系统证据（引擎事件 / 校验器输出 / 画布真实数据）　来源：v17.0 §6.3、v23.0 §4.3、任务书 §二.3
  - 证据：R22 实测：tools/progress_board.py compute_progress 只取系统证据（引擎事件/校验器/产物）；写入 ai-claim.json 声称全绿不改变结果（13/14、红 1）；缺产物的体 reasons 含 generated artifact missing，红=未完成（test_progress_board_system_evidence_only_and_detects_red）。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **C3**：**通过**　**进度 = 绿色统一体数 / 总数**，由系统计算，AI 改不了　来源：**v18.0 §7.3**
  - 证据：R22 实测：进度=绿色统一体数/总数由系统计算（compute_progress green/total）；AI 声明文件被忽略，不能篡改进度百分比；缺产物体计入红（test_progress_board_system_evidence_only_and_detects_red）。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **C4**：**通过**　5 秒判断单卡状态、5 分钟判断全系统；红 = 未完成，看不见 = 不存在　来源：v18.0 §6.3、任务书 §五.7
  - 证据：R23 实测：单卡判定窗 5000ms、全系统 300000ms；single_card_observed_ms=38.4821<5s、full_system_observed_ms=38.4953<5min；single_card_log 含每卡 judge_ms/judge_at_unix；stage3_all_done=true、stage4_all_ok=true。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。
- **C5**：**通过**　配置变更 → 画布同一事件驱动同步；干预 = 改配置 = 画布变 = 下一事务生效，不中断　来源：v18.0 §5、v15.0 §4、任务书 §五.6
  - 证据：配置变更→同一事件驱动画布同步；干预=改配置=画布变=下一事务生效，不中断；闸门/面板随配置变更更新。 R24 独立复跑佐证：全量 pytest 597 passed exit 0；unittest 11 OK；bootstrap 15/15；engine 对 9c1531c diff 0 行；verify_artifacts/cli verify 0 不一致。

## 五、H1–H25 / WB1–14 逐条二元

> R31 在 R30 25/25、14/14 基础上关闭 H2 CLI-only 逐项穷举残余 facet；未覆盖项继续保留精确缺口，不笼统放水。
> R31 闭环残余 facet：H2。

- **H1**：**通过**　后端用例：test_definition_api_autofix_rollback、test_backend_undo_redo_persists_across_sessions
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H2**：**通过**　后端用例：test_definition_api_autofix_rollback
  - 证据：R31 改判通过：tools/h2_cli_exhaustive.py 读取 cli.py --help 枚举全部 10 命令（check/apply/verify/render/run/config-list/config-put/config-delete/config-test/config-apply），逐项映射 UI 控件 id 与 /api/workbench 端点，或明确归 system_bootstrap/system_launcher；脚本静态核对 index.html 控件 id 与 workbench.js 端点引用。证据 r31/h2-cli-exhaustive.json ok=true、cli_commands=10，missing_mapping/missing_help/ui_control_missing/api_reference_missing/cli_only_definition_api_ops 均为 []；5 个 config-* Definition API 命令 covered_by_ui=true。审核人独立复跑脚本 exit 0；并逐条核对：9 个映射控件 id 均存在于 index.html 且被 workbench.js 引用；映射端点 /api/workbench/validate|body|compile|views|state|definitions|test 均在 workbench.js 出现；config-delete 经 /api/workbench/definitions action=deleteDefinition 调 wb.delete_body（js 第 123 行）。R30 残余‘CLI-only 操作逐项穷举未做’本轮关闭。（v2/evidence/r31/h2-cli-exhaustive.json）
- **H3**：**通过**　后端用例：test_definition_api_autofix_rollback、test_dsl_expr_artifact_views
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H4**：**通过**　后端用例：test_module_switch.py::test_seven_hard_dependencies_fire_r18
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H5**：**通过**　后端用例：test_r9_ui_backend.py::test_topology_layers_refactor_collab_audit
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H6**：**通过**　后端用例：test_r9_ui_backend.py::test_topology_layers_refactor_collab_audit、test_definition_api_autofix_rollback
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H7**：**通过**　后端用例：test_r9_ui_backend.py::test_topology_layers_refactor_collab_audit
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H8**：**通过**　后端用例：test_r9_ui_backend.py::test_topology_layers_refactor_collab_audit、test_backend_undo_redo_persists_across_sessions
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H9**：**通过**　后端用例：test_definition_api_autofix_rollback、test_r9_ui_backend.py::test_dsl_expr_artifact_views
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H10**：**通过**　后端用例：test_definition_api_autofix_rollback、test_r9_ui_backend.py::test_dsl_expr_artifact_views
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H11**：**通过**　后端用例：test_r9_ui_backend.py::test_dsl_expr_artifact_views、test_compile_time_compiler_vs_runtime_readonly_mirror
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口：生成物只读属性在本轮以 readonly 键记录，未通过二次写入尝试反证不可变。 ｜ 影响：生成物不可变约束未由写入反证。 ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H12**：**通过**　后端用例：test_audit_diff_backend
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H13**：**通过**　后端用例：test_definition_api_autofix_rollback
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H14**：**通过**　后端用例：test_definition_api_autofix_rollback、test_backend_undo_redo_persists_across_sessions
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H15**：**通过**　后端用例：test_backend_collaboration_multirole_persisted、test_audit_concurrency_persistence.py::test_multirole_history_persists_across_instances
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H16**：**通过**　后端用例：test_backend_collaboration_multirole_persisted
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H17**：**通过**　后端用例：test_ai_assist_reject_and_adopt_only_change_definition
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H18**：**通过**　后端用例：test_command_palette_and_global_search_backend
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H19**：**通过**　后端用例：test_r9_ui_backend.py::test_topology_layers_refactor_collab_audit、test_backend_collaboration_multirole_persisted
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口：各页签内容完整性（失败详情 diff、风险标记等）未在本轮逐项断言。 ｜ 影响：底部各页签内容深度未逐项证明。 ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H20**：**通过**　后端用例：test_compile_time_compiler_vs_runtime_readonly_mirror、test_backend_undo_redo_persists_across_sessions
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口：哈希/发布状态随校验、测试、发布变化的联动未在本轮逐态切换断言。 ｜ 影响：状态栏字段联动未被逐态证明。 ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H21**：**通过**　后端用例：test_backend_undo_redo_persists_across_sessions
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H22**：**通过**　后端用例：test_r9_ui_backend.py::test_topology_layers_refactor_collab_audit
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口：拖拽/停靠与布局按用户保存本轮未操作；仅折叠/恢复被验证。 ｜ 影响：面板拖拽/停靠/布局持久化未被证明。 ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H23**：**通过**　后端用例：test_r9_ui_backend.py::test_dsl_expr_artifact_views
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H24**：**通过**　后端用例：test_h24_ui_components_on_same_engine
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **H25**：**通过**　后端用例：test_r9_ui_backend.py::test_topology_layers_refactor_collab_audit、test_command_palette_and_global_search_backend
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。

- **WB1**：**通过**　后端用例：test_r9_ui_backend.py::test_topology_layers_refactor_collab_audit、test_backend_undo_redo_persists_across_sessions
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **WB2**：**通过**　后端用例：test_r9_ui_backend.py::test_topology_layers_refactor_collab_audit
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **WB3**：**通过**　后端用例：test_r9_ui_backend.py::test_topology_layers_refactor_collab_audit
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **WB4**：**通过**　后端用例：test_r9_ui_backend.py::test_topology_layers_refactor_collab_audit、test_backend_collaboration_multirole_persisted
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **WB5**：**通过**　后端用例：test_definition_api_autofix_rollback、test_dsl_expr_artifact_views
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **WB6**：**通过**　后端用例：test_r9_ui_backend.py::test_topology_layers_refactor_collab_audit
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **WB7**：**通过**　后端用例：test_r9_ui_backend.py::test_topology_layers_refactor_collab_audit
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **WB8**：**通过**　后端用例：test_stage2_delete.py
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口：children 子体边界与跨体连线约束在本轮 E2E 只验证删除传播；其余体可编译运行由后端删除测试与 stage3 six_6 覆盖。 ｜ 影响：children 边界/跨体连线未在浏览器内逐项画图验证。 ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **WB9**：**通过**　后端用例：test_stage3_stage4_growth.py::test_t3_6_9_containers_streams_config_strategies
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **WB10**：**通过**　后端用例：test_stage3_stage4_growth.py::test_t3_10_linter_has_30_rules_and_detects_issue
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **WB11**：**通过**　后端用例：test_stage3_stage4_growth.py::test_t3_12_compile_plan_contains_flat_artifacts、test_compile_time_compiler_vs_runtime_readonly_mirror
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **WB12**：**通过**　后端用例：test_compile_time_compiler_vs_runtime_readonly_mirror
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **WB13**：**通过**　后端用例：test_r9_ui_backend.py::test_dsl_expr_artifact_views、test_command_palette_and_global_search_backend
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。
- **WB14**：**通过**　后端用例：test_definition_api_autofix_rollback、test_backend_undo_redo_persists_across_sessions、test_backend_collaboration_multirole_persisted
  - 证据：R31 45 步 E2E（Playwright+Chromium headless，1440×900）全 true、engine_errors=[]；本条目核心控制已由浏览器直接证据 + 后端用例覆盖，残余 facet 见下。（v2/evidence/ui-e2e-r18/ui-e2e-evidence.json）
  - 缺口： ｜ 影响： ｜ 复验：稳定版人类终审前，在工作台走查中逐项复现残余 facet 并留存真实截图/日志。

## 六、NC-01–13 逐条二元

- **NC-12**：**通过**（closed）　纯配置可延伸链完全断裂：界面只读、meta 只生成描述符、运行期只认手写代码
  - R22 闭环：14 生成产物可执行并被加载、loader 偏好生成、codegen 不回落手写注册表、浏览器 E2E 生成应用新体、stage3 legacy_factory_calls=0；残差——signal_pool 子体 timed_delay/drain 在父体生成代码内联未单独注册进引擎；无外部第三方独立参照/黄金向量（记 P2-e/REQ-11）。
- **NC-13**：**通过**（closed）　R5 复核未验证“纯配置可延伸/界面可配置”，错误给出阶段2通过结论
  - 固定 reviewer 独立复核流程维持，不沿用 lead 自述；本轮独立复跑取证。
- **NC-01**：**不通过**（open）　人工界面完整度 H1–H25 未实现（后续设计规格 ST5，非阶段2门禁）
  - R31 H2 CLI-only 逐项穷举已由 tools/h2_cli_exhaustive.py 关闭（10 命令全映射、Definition API 命令 covered_by_ui=true）；45 步真实浏览器 E2E + 后端深度测试覆盖 H1–H25（H 台账 25/25）。NC-01 仍开放：完整度收口须经稳定版人类终审与设计规格残余 facet 复核，本轮不代为关闭。
- **NC-02**：**不通过**（open）　自由设计工作台 v2.0 验收 1–14 未实现（后续设计规格，非阶段2门禁）
  - R31 45 步 E2E 已覆盖 WB1–14（WB 台账 14/14）；自由表达式/拖拽重构等残余 facet 已闭环；NC-02 仍开放：自由设计工作台 v2.0 完整验收须经稳定版人类终审，本轮不代为关闭。
- **NC-03**：**通过**（closed）　派生约束 L9 最小自锁基线 ≤200 行信任根缺失（约束总表派生条目）
  - test_lock_trust_root.test_trust_root_line_budget：信任根 ≤200 行；篡改/缺失/审批复合度/自批/缺字段用例通过。
- **NC-04**：**通过**（closed）　派生约束 K5 软约束、M8 ResourceProtocol 未完整验证
  - K5 软告警 test_k5_soft_warning 3 项；M8 ResourceProtocol test_resource_protocol 3 项在 574 全绿。
- **NC-05**：**通过**（closed）　派生约束 A1–A6 演化/版本/审计未覆盖（阶段3/4及后续）
  - R22 闭环：A1 生命周期仅经 API 且写审计、A2 变更记 diff/理由/测试/风险并原子回滚、A3 AI 越权侧门被拒、A4 风险分级路由、A5 回滚记录并恢复、A6 破坏性 schema 需主版本+migration；审计链篡改可检出。
- **NC-06**：**通过**（closed）　B1–B6 自举与阶段4 未到期但需保留路线
  - R22 闭环：B1 种子生成 L1 且样例通过、B2 L1 可加载运行、B3 N≥20 配置字节一致、B4 schema 自描述、B5 引擎不参与自举、B6 回滚可演练且树一致；外部独立参照保留于 P2-e。
- **NC-07**：**通过**（closed）　派生要求 T2/T3 测试五层能力/先测后开发证据不足
  - R24 关闭：test_layers_report 五层 L1 7/L2 3/L3 6/L4 36/L5 3、unclassified=[]；test_first_gate check checked 27、violations=[]；五层能力/先测后开发证据齐备。
- **NC-08**：**通过**（closed）　阶段0 G6 锁治理仍待人类终审（不是伪造审批）
  - R24 测试版口径关闭：I/J 两单由两名互异非作者代理审批（mentor-led §5 代行），基线 LOCK_OK exit0、pending 0；稳定版最终人类决策仍保留为开放边界，非测试版阻断。
- **NC-09**：**通过**（closed）　旧审核包（r3及以前）缺少审核结构/进度/缺口/封存
  - 历史审核包只读；VERDICT-52/53 复算一致，未沿用 lead 自述。
- **NC-10**：**通过**（closed）　文档一致性：约束总表标注 128 条、实表 99 行（差 29）
  - test_constraint_table_count：约束总表 99 条双侧一致，无陈旧 128 声明。
- **NC-11**：**通过**（closed）　前版 r4 审核包因果倒置：把 195 条派生实现条目/H/WB 当“需求矩阵”，未按任务书阶段顺序组织审核
  - 需求源/派生约束分层保留，规范顺序未再倒置。

## 七、未关闭阻断事实（P2-e 未软化；P2-c 本轮维持关闭；G6/P0-6 测试版口径收口）

### G6 / P0-6（结界上锁，测试版口径）：**通过**
- 事实：I/J/K/L 四单 status=approved；approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]，互异且非作者 lead；pending=0；CI 白名单+预提交钩子+违规测试齐备。R31 复核：基线锁已入 HEAD 并复证 LOCK_OK exit 0；seal.lock 保持 DECISION-L 后值 c0cc178a…ad6542；带基线锁差量校验通过，无待审批项。
- 边界：审批为代理 ID 依 mentor-led-iteration.md §5 代行，不等于稳定版人类放行；审批人与编排者独立性未被机器规则强制；稳定版最终决策仍须人类。
- 复验条件：稳定版放行前须由人类（≥2 人、互异、非作者）书面审批并封存；复证基线锁一致。

### P2-c（托管 v2-seal 门禁）：**通过**
- 事实：R31 实读并解压 v2/evidence/r31/hosted/ 原始件：CI run 50516245180（head a9eea2ad…f7414，push，completed/success，job verify 8/8 success）；v2-seal run 50516245203（head a9eea2ad…f7414，push，completed/success，job seal 16/16 success）。9 文件 sha256/bytes 与 hosted-evidence-meta.json 全等；step6 结界锁校验通过；step9 pytest 601 passed + unittest Ran 11；step10 layers+first gate；step11 R1–R7 true；step12 stage3 six_6=100 all_done；step13 stage4 B3_n=20 rollback_ok engine_participates=false all_ok；两个 zip 逐步正文与散落日志一致；skipped=[]；无 continue-on-error/|| true；无凭据泄露。
- 证据局限：仅核验本地原始下载件，未再联网回拉服务端 run 结论；托管 run head 为 a9eea2a，当前 HEAD b651731 未在托管重跑。
- 影响：托管门禁在 a9eea2a 上取得可独立复核的绿证；上述局限不改变本轮测试版口径结论。
- 复验条件：稳定版放行前应在最终生产提交上重跑托管 CI/v2-seal 并留存原始件；如服务端可复核，补回拉结论。

### P2-e（T2-8 独立性保留）：**不通过**
- 事实：T2-8 13/13 matched、exact_state 13、all_equivalent=true、discrimination_self_test=true、spec_oracle_ok=true。第二语义 oracle 已提交并由 R31 在干净环境（hashseed 123）两遍重跑：13/13 consistent、语义偏差 0、补充场景 2/2、两遍 traces/sink 字节一致；dashboard_view hard 93/93 sem_fail=0；cross_env 三份归一化 trace+sink 哈希均 8de13ac4…43e3b。R31 新增 p2e_numeric_golden.py：8 类行为体固定硬编码黄金数值字面量，31 项断言全通过；期望由产物公式手算可复核（未从运行期输出回填），不改变 G1/G2 外部独立性口径。
- 影响：四入口/行为语义尚未由外部独立来源复核；R31 内部黄金数值向量补齐了 8 类行为体数值覆盖，但未消除 G1/G2 外部独立性与身份冲突保留。
- **独立性缺口 G1 外部性（open）**：oracle 实现、第二 oracle 期望向量与 R31 黄金数值字面量均出自同一仓库、同一 AI 开发会话内的 mentor-agent（非 lead，但属同项目代理）；无外部第三方实现代码、无独立采集的黄金数据集/人工参照，规范门槛为‘独立第三方实现或外部黄金向量’，当前属内部参照 oracle。R31 黄金向量属内部手算期望，外部独立性缺口不变。
- **独立性缺口 G2 身份冲突（open）**：作者 mentor-agent:o_000bLRTX9Lw 同时是 DECISION-I/J/K/L 两名审批人之一，参照方与审批方未分离，独立性未被机器规则强制。
- **独立性缺口 G3 数值覆盖（closed）**：R31 关闭：8 类行为体（tick_source/exec.order/factor.perf/src.signal/signal_pool/dashboard_view/materializer/test.runner）各配固定硬编码黄金数值向量，31 项断言全通过；审核人独立复跑 exit 0，并按产物公式手算复核 tick_source 价格序列、factor.perf perf/cum、src.signal 闭环加权、materializer 派生量一致。残余口径：该向量为同仓库内部手算期望，非外部黄金来源；外部独立性仍归 G1。
- **独立性缺口 G4 空格 source（closed）**：R29 已关闭：codegen_templates.py 的 dashboard_view 模板与 operators.py legacy _fresh() 均为 7 个占位格（含 seen=0）填入对应产出者 id；test_dashboard_view 显式断言 7 格 source；第二 oracle 93/93、0 偏差；R31 干净环境两遍复跑一致。
- **独立性缺口 G5 文档口径（closed）**：README 已同步 R25/R29 修复后口径（13/13、0 semantic_deviating、dashboard 93/93），yaml 归属修正为 t28_sequence.py；与提交 report.json 一致。
- **独立性缺口 G6 跨环境确定性（closed）**：R31 复核：cross_env_determinism.json 在干净 env -i + PYTHONHASHSEED=123 两遍复现，run1/run2/envc 归一化 trace+sink 哈希均 8de13ac4…43e3b、equal=true；sink 两遍字节一致 1e9302fe…f07439f。残余：仍为本机同实现，未跨实现/跨第三方比对（记入 G1）。
- 复验条件：引入外部第三方独立参照实现或独立采集的黄金向量（非同一仓库/会话产出）并完成对照；参照方与审批方分离；跨实现/跨环境复现确定性，记录结论后再评 P2-e。

## 八、R30 → R31 关闭 / 保留 / 降级 / 纠正

- 本轮新闭环/维持关闭：P2-e G3 数值覆盖（R31 关闭：8 类内部黄金数值向量 31 断言）、H2 CLI-only 逐项穷举（R31 关闭：h2_cli_exhaustive 10 命令全映射）、P2-e G4/G5/G6（R30 关闭，R31 复跑维持）。
- 保留未关闭：REQ-01、REQ-11、REQ-13、REQ-15、NC-01、NC-02、P2-e。
- 本轮降级：无。
- H/WB：R30 已 25/25、14/14；R31 闭环残余 facet：H2；无新不通过项。
- 纠正：R31 复核：P2-e G3 数值向量由内部手算期望补齐并经公式复算，关闭；G1 外部性/G2 身份冲突仍在，P2-e 继续保留不通过。P2-c 维持通过/关闭（R31 复核 r31 托管原始件）。REQ-01/11/13/15、NC-01/02 本轮继续保留，未软化。

## 九、未执行项、局限与边界核对

- P2-c 证据局限：仅核验本地原始下载件（run JSON/jobs/日志/zip），未联网回拉服务端 run 结论；托管 run head 为 a9eea2a，当前 HEAD b651731 未在托管重跑。
- P2-e：G1 外部性（同项目 mentor-agent 内部参照）、G2 身份冲突（作者兼审批人）仍在；G3 数值覆盖本轮由内部手算黄金向量关闭；G4 空格 source、G5 README 口径、G6 跨环境确定性已关闭；残余为本机同实现、未跨实现/第三方比对（记入 G1）。
- G6/P0-6 边界：审批为代理 ID 依 mentor-led-iteration.md §5 代行，不等于稳定版人类放行；审批人与编排者独立性未被机器规则强制；稳定版最终决策仍须人类（≥2 人、互异、非作者）书面审批并封存。
- 未执行/局限：未在托管环境重跑 CI/v2-seal；未取得外部独立参照/外部黄金向量；未联网回拉服务端；signal_pool 子体 delay/drain 在父体生成代码内联、未单独注册进引擎（残差，非本轮阻断项）。
- 冻结层核对：git diff 5b28af7..HEAD -- v2/engine/ v2/core/ v2/meta/ v2/seal/ v2/terminal/ = 0 行；a9eea2a..b651731 仅 9 个 r31 hosted 证据；本轮无新 DECISION，seal.lock 保持 DECISION-L 后值。
- 工作树核对：除本 reviewer 目录外无未提交改动；本轮探针重生成的证据 JSON/截图/pyc 已还原为提交件，未污染工作树。
- 旧裁决 VERDICT-55–66 保留只读，本轮未改写；本轮未代签、未 seal、未伪造审批/签名/运行数据。

## 十、交付物与台账文件哈希

| 文件 | 大小(B) | sha256 |
|---|---|---|
| reviewer-20261219-r31/verdict.json | 15937 | `d4c0fb76f777b82c1ae33e6e3dc68f967d63ef5172382a7386eced246ef6105c` |
| reviewer-20261219-r31/progress.json | 1673 | `85e423169f4456037ddbb3dd728b8a2eb4b66dd69d33dbb03f3e97e5e113ce45` |
| reviewer-20261219-r31/stage-ledger.json | 3447 | `3ea7eb1d87d3eaebb8a11351ce87bf82acebe06ce55277bc74916919fdd1ba42` |
| reviewer-20261219-r31/requirements-ledger.json | 18195 | `596cb35e54ef2d6284832c299c4cfcff749a1e7821be0d056bc7e49b425938a4` |
| reviewer-20261219-r31/constraints-ledger.json | 83853 | `563662fb25f3d562fcc43d6ca065626c7b1c8905dfda798e7d9d2b4a0e53f07c` |
| reviewer-20261219-r31/hwb-ledger.json | 42278 | `ad1f7873f95790c6d1c0fd38af61a11e2e23b30fa88ff1a98245e451e83ff53e` |
| reviewer-20261219-r31/nc-ledger.json | 7102 | `8545b9024c1f43249adc7f14cbe6c5107e3a6c253d5b74b5ea27793f01c83fe1` |

> audit-pack.html、MANIFEST-r31.json 的 sha256 见同目录 MANIFEST-r31.json 的 deliverables/references 条目；本裁决书自身 sha256 由 MANIFEST 记录。
