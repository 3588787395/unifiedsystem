# R6 阻断审核包 · 纯配置可延伸门禁 FAIL（2026-12-19）

## 触发与结论
- 用户 2026-12-19：「完全不合格，你必须知道，后就只能配置，不再手写代码。现在的界面和功能根本无法完成后面的纯配置。」
- **R6 结论：撤回 R5「阶段2通过供人类终审」；阶段2 暂扣/不合格；阶段3 禁止启动。**固定 reviewer VERDICT-50 独立复核五项阻断全部成立。
- 本包是只读审计与整改方案：未改生产代码/配置/锁/审批/历史裁决，未手写新业务/界面代码。核心修复需按任务书 §五.2 提交 diff+理由+影响面，获人类书面批准后才可动。

## 探针实测 5 项阻断（`probe_pure_config.py` / `raw/probe.log`）
1. CLI 仅 check/apply/verify/render/run，无配置创建/编辑写命令。
2. 显示终端仅“协议可视化/闸门开关”两按钮；WS 只发 hello/detail/protocol-table；无 POST/PUT/DELETE 与保存/校验/测试/生成/应用/发布接口。
3. `meta.self` 产物 `v2/artifacts/*.generated.txt` 仅 JSON 描述符（tick_source 1,032 B，无 def/class，非可执行代码）。
4. 运行期 12 个业务体全部依赖手写 `v2/resources/operators.py`（1,277 行、15 个 RESOURCE_SCHEMAS/factory）。
5. 内存纯配置新增算子 `sdk.factor.rsi14` → `KeyError: '未注册的业务资源: sdk.factor.rsi14'`。
→ `pure_config_ready=false`。

## 包内文件
- `AUDIT-REVIEW-R6.html`：4 页签（不合格判定/探针证据、需求源 17 条重判、阶段门禁全阻断、缺口 NC-12/13 置顶）；无外链、pageerror=[]。
- `requirements-source-r6.json`：17 条需求源；新增 REQ-17 纯配置门禁；REQ-02/03/07/13/16 下调不合格/阻断；REQ-16 最小配置工作台上调阶段3前置。
- `stage-gates-r6.json`：阶段0–4 阻断/未开始；阶段2 暂扣；阶段3 禁止启动。
- `nonconformance-r6.json`：13 项；NC-12 纯配置链断裂 P0、NC-13 R5 审核失职 P0；原 11 项保留并更新定位。
- `probe_pure_config.py`、`probe-result.json`、`raw/probe.log`、`raw/r6-verdict.png`。
- `reviewer-progress.json`、`../audit/VERDICT-50-pure-config-block.md`：固定 reviewer 独立复核（独立探针 reviewer_probe.py、独立 5 阻断核实、HTML 检查、边界哈希）。
- `build_r6.py`、`seal_r6.py`、`SEALED-PROGRESS/`：封存备份（待 reviewer 增量复核后生成）。
- `../spec.md` §13、`../docs/4-审核规范.md`：纯配置门禁与审批前置已固化。

## 审核/修复前置
- 纯配置门禁通过前：不得宣布阶段2通过、不得启动阶段3、不得宣布最终完成。
- 人类终审最小动作：确认 VERDICT-50 与 R5 撤回 → 对核心/设计变更申请（可执行代码生成、运行期加载生成产物、配置工作台最小闭环、写入口唯一化）书面批准或给出指示 → 修复后探针全绿 + 纯配置新增算子端到端六件事/结界/核心 diff=0/上真实画布 → 才恢复阶段2终审、允许阶段3 T3-1。
