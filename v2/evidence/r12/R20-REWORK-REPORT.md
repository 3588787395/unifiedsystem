# R20 整改报告（继续补程序缺口，不以人类审批为理由停止技术整改）

1. A4 风险分级审批路由（`v2/tools/lock.py`）：新增 `classify_risk/required_approvers`：
   - 高风险（core/engine/seal/tools/lock.py/.github）：需恰好 2 名互异非作者审批人；
   - 中风险（meta/terminal/tests/stub.py）：需至少 1 名非作者审批人；
   - 低风险（config/resources）：自动（0 人）；
   - 未声明改动文件默认按高风险 fail-closed；既有 63 项 lock 测试全通过；新增分级测试通过。
2. S6 手写逃生口默认关闭（`v2/seal/escape_gate.py` + `v2/meta/config_loader.py`）：
   - 默认配置无 advanced:true；任何 advanced:true 定义默认拒绝，除非 ESCAPE-APPROVALS.json 有 2 名互异非作者审批记录；
   - 产物审计：14 个生成物（GENERATED 头+hash 行）全过；混入手写产物默认拒绝；证据 `v2/evidence/s6/escape-gate.json`。
3. 阶段3 手写移除对照（`v2/tools/stage3_live_deploy.py`）：
   - 阶段3 全程把 legacy `operators.factory` 替换为必抛异常并计数；实测 exit 0、`legacy_factory_blocked=true`、`legacy_factory_calls=0`、100/100 模板活效应、all_done=true。
   - `v2/meta/assemble.py` 对 behavior 父体的内聚子体不再解析 legacy fn，改为内联占位（由父体生成代码内联读写 state）；signal_pool 29 项测试通过。
4. 浏览器 E2E 扩至 18 步全 true：协作评论、表达式试算、DSL 导出、命令面板搜索/定位、布局加层、重构记录、AI 提案后拒绝。
5. G2 层次结构断言、T2 五层测试能力报告（`v2/evidence/test-layers/five-layer-capability.json`）、A3 AI 越权侧门拒绝测试、C2/C3/C4 进度板均通过。

基线：pytest 582 passed/0 failed（196.20s）；layers L1 7/L2 3/L3 6/L4 32/L5 3 unclassified=[]；test_first_gate 27 对 ok；verify_artifacts exit 0。
