# 第 6 项 · 既有 5 项审阅发现的冻结范围分析（含沙盒演示）

> VERDICT-38 十六轮最低交付清单第 6 项：5 项冻结范围分析 + 沙盒演示工件。
> 输入：PACK §10.1 第 6 项（L404）、raw/21（p9 复测）、raw/22（manifest 前后差）、raw/47（修复版 lock 仿真）、**raw/52（本轮 p22，只读性已证）**。
> 状态：实现方分析 + 沙盒演示；不含任何人类批准动作。

## 0. 本轮工件

| 工件 | 内容 | 只读性 |
| --- | --- | --- |
| `probes/p22_findings_sandbox.py` → `raw/52-findings-sandbox.txt` | 五项发现复测 + 沙盒接线/落点重定向 + 治理量化 | monkeypatch 锁落点进 TemporaryDirectory，仓库 mtime 前后一致（raw/52 L16、L24） |
| 本文档 | 冻结域归属 × 责任面 × 修复路径 | — |

## 1. 逐项分析

### F1 红框卡与断流（raw/21：4 红框 + 2 断流）

- **现象**：calc.ma20（in=5,out=0 持续超阈）、dashboard_view（24 条输出无订阅者）、signal_pool（23 条输出无订阅者）、sink.factor（配了 state 运行期为空）四张红框卡；dashboard.frames、pool.signals 两条断流标记（raw/21 L15–32）。
- **复现**：raw/52 A 段 L10–11 同样 4 卡 + 2 断流（新会话独立复现，排除偶发）。
- **冻结域**：异常判定 `v2/cli.py`（out-of-scan）；画布绘制 `v2/meta/canvas.py`、`v2/meta/meta_body.py`（**in-scan，冻结组 meta**）；接线根因 `v2/config/bodies/dashboard_view/body.yaml`、`signal_pool/body.yaml`、`sink.factor/body.yaml`（out-of-scan）。
- **责任面**：接线缺失 = **实现方可自修**——raw/52 B 段已证：仅在内存 `bus.subscribe` 给 sink.factor 补 dashboard.frames / pool.signals 两条订阅，2 条断流全部消失（L26–29），sink.factor in=50。画布侧绘制逻辑若有改动则需 DECISION。
- **修复路径**（实现方，out-of-scan）：在 `config/bodies/sink.factor/body.yaml` 的 `subscribe:` 补两条流订阅（或给 dashboard_view/signal_pool 的产物流补下游）；属 R13/R17 口径的 out-of-scan 修正，修复版 lock F2 已不判此类删除红（raw/47）。

### F2 「每卡渲染形态号」不实（form_* 命中 0）

- **现象**：帧内图元按 `form` 检索命中 **0**（raw/21、raw/52 L12）；形态号实际只出现在两处：闸门行 `gate.row.*`（raw/52 L13，14 条，`canvas.py:71`）与点开卡片后的 `detail_for` 详情（`meta_body.py:244`）。
- **复现**：raw/52 A 段 L12–13 + L19 明示。
- **冻结域**：`v2/meta/canvas.py`、`v2/meta/meta_body.py`——**in-scan，冻结组 meta**。
- **责任面**：拆两层——①文档表述不实（声称"每卡渲染"）→ 属第 8 项文档偏离，修正文档即可，无需动码；②若审阅要求"卡面真显形态号"→ 必须改冻结文件 → **需人类批准**（新 DECISION 或并入现有审批单范围）。
- **本轮处置**：只复现 + 精确化表述（"形态号在闸门行与点开详情，不在卡面帧"），**不改冻结实现**。

### F3 单 DECISION 封存缺陷

- **现象**：B 的 changed_files 未覆盖 `meta/assemble.py`、`seal/formation.py`；C 未覆盖 `engine/timer.py`、`terminal/server.py`（raw/52 L35–36）。
- **冻结域**：缺陷本体在治理面（locks/decisions/*.json 的 changed_files 范围 + seal/formation.py 的封存逻辑，后者 in-scan）。
- **责任面**：工具链修复已交付（raw/47：F1 逐文件归属 + F3 多 DECISION 并集封存）；补单/并签**需人类批准**。
- **量化**（raw/52 C 段）：单 B 覆盖 6/8，单 C 覆盖 6/8，**B∪C 并集 = 8/8**；实时 verify() = exit 1（三份均 pending，uncovered=8）。

### F4 C 覆盖 6/8

- 同 F3 的 C 侧：C 单独封存漏 `engine/timer.py`、`terminal/server.py` 两个 MISMATCH。
- **修复路径**：人类批准后按修复版 F3 多 DECISION 并集重封（B+C 联合即可 8/8，raw/47 §仿真 + raw/52 L37）；无需新写代码。

### F5 `factor_ma20.jsonl` 触碰 + `v2/v2/` 双前缀

- **现象**（raw/22，12-16 会话窗口）：`v2/v2/artifacts/factor_ma20.jsonl` 57b8804c…→e3b0c442…（被截断），`v2/artifacts/factor_ma20.jsonl` e3b0c442…→8bfd8857…（被写入）——一次 **cwd=v2** 的运行把内容写到正确路径、把双前缀旧文件截断。
- **根因**：`config/bodies/sink.factor/body.yaml:18` 的 `path: v2/artifacts/factor_ma20.jsonl` 是相对路径，随 CWD 漂移；`operators.py:147-149` 在装配期 `write_text("")` 截断落点。截断本身是**声明过的策略**（仓库 `.gitignore:15` 注释："每次运行清空重写，不是产物"），不实/缺陷只在**路径随 CWD 漂移**。
- **复现**（raw/52 A2 段）：沙盒落点收 18 条 FactorEvent 记录（首行 `{"fill":20,"ma20":103.328456,...}`），仓库文件 mtime 零变化（L21–24）；`v2/v2/artifacts/factor_ma20.jsonl` 在 raw/49 全量测试（cwd=v2）期间被再次重建（mtime 07:34:04）——双前缀残渣至今仍在再发。
- **冻结域**：`v2/resources/operators.py`、`v2/config/bodies/sink.factor/body.yaml`——均 **out-of-scan**。
- **责任面**：**实现方可自修**：把 path 锚定仓库根（如以 `Path(__file__)` 锚定后拼接）或 spawn 时规范化相对路径；清掉 `v2/v2/` 残渣目录并以锚定防再发。
- **诚实记录**：p22 开发期两版（08:12、11:34 各一次）因路径注入未生效触碰了仓库 `v2/artifacts/factor_ma20.jsonl`（mtime 改变、内容 8bfd8857…→空）。该文件属 `.gitignore:15` 声明的运行期输出（每次运行清空重写），非封存产物、未跟踪；无封存证据受损。最终版（raw/52，11:49–50）以 mtime 前后比对证明只读。

## 2. 汇总表

| 项 | 现象要点 | 冻结域 | 责任面 | 本轮工件 |
| --- | --- | --- | --- | --- |
| F1 | 4 红框卡 + 2 断流 | 绘制 in-scan（meta 组）/ 接线 out-of-scan | 接线**自修**；绘制改动需批准 | raw/52 A/B |
| F2 | form_* 帧内命中 0 | meta 组 in-scan | 文档修正 / 卡面改动**需批准** | raw/52 A |
| F3 | 单 DECISION 不覆盖 8 MISMATCH | formation + 治理面 | 工具已修（raw/47）；**需人类批**新 DECISION | raw/52 C |
| F4 | C 覆盖 6/8 | 治理面 | **需人类批** B+C 并集重封 | raw/52 C |
| F5 | 双前缀路径 + 装配期截断 | out-of-scan | **自修**（锚定路径 + 清残渣） | raw/52 A2 |

## 3. 与第 1–5 项交付的衔接

- **第 4 项**修复版 lock（raw/47）是 F3/F4 的工具前提：F1 逐文件归属、F3 多 DECISION 并集封存直接消化单 DECISION 覆盖缺陷。
- **第 1 项**审批画布提案（proposals/approval-status-on-canvas.md）是 F1 处置的人类可视面：接线修完后，审批状态本身的渲染走该提案。
- **第 5 项**全量绿（raw/49，443 passed ×3）证明 F5 的双前缀残渣未污染测试判定（测试自用 tmp 路径）。
- 5 项中 **3 项实现方可自修**（F1 接线、F5 路径、F2 的文档面）、**2 项需人类批准**（F3/F4 补单、F2 卡面改动若被要求）——这就是第 6 项"冻结范围分析"的结论。
