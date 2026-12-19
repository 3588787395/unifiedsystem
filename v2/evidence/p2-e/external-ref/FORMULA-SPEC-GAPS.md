# 公式规格缺口（G1 的隐藏前置，待外部/人类确认）

独立审核 VERDICT-66/67/68 与 second-oracle README §8 指出：以下行为体数值公式在原设计文档中欠规定，外部方要做 exact 复核需先有唯一确定的规格。R33 仅把现有实现语义整理成**规格草案** `v2/specs/numeric-behavior-spec.md`（不改 `body.yaml`/生成器/配置哈希），并如实保留“草案待确认”状态。

| 行为体 | 欠规定项 | 草案位置（numeric-behavior-spec.md） | 状态 |
|---|---|---|---|
| tick_source | price 公式（base/drift/wave 组合、符号与舍入） | §1 | 待外部/人类确认 |
| exec.order | side/qty/position 公式（loop 符号、qty 系数、0 单过滤） | §2 | 待外部/人类确认 |
| factor.perf | perf、perf_ratio、cum 公式与舍入 | §3 | 待外部/人类确认 |
| src.signal | 闭环反馈加权公式、value 舍入、tick 基准 0-based | §4 | 待外部/人类确认 |
| delta.gen / src.signal | n / tick 起点为 0-based 还是 1-based | §4/§6 | 待规范明文确认 |
| signal_pool | 一拍入池数量、stay 到期（t-born>=stay）、容量与候选区口径 | §7 | 待外部/人类确认 |
| dashboard_view | ledger/pads 结构、零事件格 source 占位 | §8 | 已在 R29 文档化，待确认 |
| materializer | 派生量字段集合（total_balance/total_qty/mean_balance/handover） | §5 | 待外部/人类确认 |
| test.runner | TestResult 载荷字段、results 最近一次明细语义 | §9 | 待外部/人类确认 |

**边界**：该草案由源码语义反推，作者为 lead（不得冒充外部规格）；它只解开“外部方无法精确推导”的文本障碍，不构成 G1 外部独立性，也不关闭 G2；外部参照实现/独立黄金向量仍须外部方提供后由 `verify_external_vectors.py` 核验。
