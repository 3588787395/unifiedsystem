# R116 活的生命系统说明书 — 验证汇总

基线：`b7ee4d2`（R115 活系统说明书）。本轮在云主机仓库完成，Windows 本地仓库未改。

## 本轮补全（针对“全面完成活的生命系统 / 没有零散 / 说明书 + 架构图 + 生命循环”）

1. **生命原理模型（可审计的机械抽取）**
   - 新增 `v2/living_system/extract_architecture.py`：从《系统架构优化文档 v3.0》Markdown 表格机械抽取，产出 `v2/living_system/life_architecture.json`（不改写语义）。
   - 抽取内容与数量：三界 8 维度×3 列、五蕴 5、四大 4、8 字段 8、阴阳 14 对、五行 5、相生 S1–S5、相克 K1–K5、乘侮病理 10、LC-13、LF-15、LC×LF 矩阵（15×13）、十环 10、约束组 12、关键链路 42、可完善清单 17、优化目标 20、五环 5。
   - `manual.py` 在每次扫描时把原理表格行内的反引号代码路径解析到当前真实模块/函数，附 `_files` 与 `_func_count`（如五行 木47/火101/土96/金74/水54 个真实函数）；`lc_lf_index` 把 LC-01…13、LF-01…15 自动映射到承载它们生命环。

2. **去零散（把“没有零散”做成可验证门禁）**
   - 删除 `v2/cli.py::_operator_layer_check` 薄包装，`cmd_check` 直接调用唯一实现 `v2.workbench.operator_layer_check`；更新 `test_gate_operator_layer.py`。
   - 复核 R114 已收拢的 `_module_switches` / `is_empty` 基线条目（当前各自唯一实现），在 `life_model.json` 中改为“核心流程·保留（R116 复核）”；第二条重复基线记录标“已收拢”。
   - 扫描统计新增 `duplicate_definitions`（同文件同签名重复定义，属性 getter/setter 不算）与完备性检查 `no_redundant_candidates`、`no_duplicate_definitions`。当前：冗余候选 0、重复定义 0、游离函数 0。
   - 自动归类不再落“运行体默认边界”：为根目录经典统一体系统与 R114 新模块逐文件建立职责归档（`_MODULE_HINTS`），并落回函数名/路径规则；`自动规则：运行体默认边界` 由 299 个降为 0，所有 6984 个函数都有明确归环依据。

3. **说明书界面深化**
   - 「系统架构图」页新增“生命原理”交互区（6 个子页）：三界/五蕴/四大/阴阳十四对/五行生克制化（SVG：绿实线相生、红虚线相克、点击五行切换详情）/LC-13·LF-15（带承载环联动）。每个原理表格行带“查看 N 个真实函数 →”下钻，函数表按来源文件筛选并可清除。
   - 「生命循环系统」页新增“一次完整生命循环 · 42 步真实主链”：42 步逐条绑定当前仓库真实函数（文件:行/环/存在状态），支持播放/暂停/上一步/下一步/回到第 1 步，并显示生命五环（代谢/边界/信息/调控/演化）。
   - 修复：约束分组标题由数字编码改为真实分组名（系统构成/层次与手写核心/…）；十环循环图圆内仅放环编号、环名与函数数移到环下方两行，消除重叠；验证 URL 按服务器约定带 `?ws=port+1`，控制台错误清零。
   - 顶部摘要新增指标：重复定义 / 冗余候选 0 / 0、42 步主链可解析 42/42、生命原理模型完整等 5 项新完备检查。

## 实机验证（verify.json）

- 真实仓库实时扫描：889 模块、334 类、6984 函数、全部已对应、游离 0、重复定义 0、冗余候选 0、42/42 主链步骤可解析、11 项完备检查全 true。
- 真实 Chromium + 真实 Workbench：`verify.json` 41 项检查全部 true，`console_errors_all` 0 条（含 WebSocket）。
- 产出 9 张界面截图：`01-handbook.png` … `07-improvements.png` + `08-life-process.png`（42 步主链）+ `09-life-principles.png`（五行生克制化 + 真实函数下钻）。

## 测试与门禁

- 定向：`pytest v2/tests/test_living_system.py v2/tests/test_gate_operator_layer.py` → 10 passed。
- 全量：`pytest v2/tests` → `961 passed in 775.76s`（`pytest-full.log`，EXIT:0；含新增 4 项 R116 测试）。
- `test_first_gate.py check`：274 对，`ok=true`，`violations=0`（重建 `v2/tests/test-first-manifest.json`）。
- `ci_r1_r7.py`：R1–R7 全 true，`ok=true`，写入 `ci-r1-r7.json`。
- `claims_audit.py --json` → `claims.json`：404 条，400 PASS、4 OPEN（仍为 #40/#42/#44/#69）、0 FAIL，未代签。
- 边界不变：阶段2锁未启用、人类正式审批未签核、稳定版未宣称。