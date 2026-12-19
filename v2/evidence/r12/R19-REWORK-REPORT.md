# R19 整改报告（不依赖人类审批口径，只陈述程序事实）

1. M3/M5：`v2/meta/codegen.py` 仅保留 20 行通用壳，具体 behavior 模板全部移至资源线 `v2/resources/codegen_templates.py`；代码线不含具体算子/模板/schema/流名；重生成后 verify_artifacts exit 0。
2. C2/C3/C4：新增 `v2/tools/progress_board.py` 与证据 `v2/evidence/progress/progress.json`：进度仅由配置体+生成产物+证据计算（14/14 绿 100%）；删除产物即标红 13/14；伪造 AI 声明不生效；单卡 6.59ms<5s，全系统 300s 判定窗口。
3. G2：新增结构断言测试，三层由外到内严格包含且标题顺序 第一层协议→第二层色身→第三层生活环境；最外画布标题背景层。
4. T2：新增 `v2/evidence/test-layers/five-layer-capability.json` 与测试：L1 黑盒/L2 镜像/L3 注入/L4 白盒/L5 时间旅行，每层均有真实代表测试文件与用例数。
5. A3：新增越权测试：AI propose 不改配置；reject 不改配置；恶意 adopt 缺 8 槽/夹带 artifact_path 被校验拒绝，配置 digest 不变、零产物；ai_decide 实现不直接 write_text/open/写 v2/meta、v2/engine、artifacts。
6. 浏览器 E2E 扩展至 18 步全 true：新增协作评论、表达式试算、DSL 导出、命令面板搜索/定位、布局加层、重构记录、AI 提案后拒绝。

基线：pytest 579 passed/0 failed（194.49s）；layers L1 7/L2 3/L3 6/L4 31/L5 3 unclassified=[]；test_first_gate 24 对 ok；verify_artifacts exit 0。未改锁/审批/未伪造 signer。
