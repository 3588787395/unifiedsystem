# 提案 T1 · 封存支持多单/合并单（治理工具独立单 a）

- 状态：**草案（draft）**——未登记入 `v2/locks/decisions/` 与 `v2/locks/PENDING-APPROVALS.json`；未实现；`v2/tools/lock.py` 未改。登记与实现均待人类指令；批准需 ≥2 名非作者人类审批（作者 = lead，不参与审批）。
- 提出时刻：2026-12-17 十一轮（14:13–14:30 预计窗）；十二轮勘误（17:08–18:30 实落，以各件 mtime 为准）与十三轮再勘误（18:45–19:00 实落 18:47–18:56）：绝对行号易漂移已改为**按 §10.5 门/节引用**（内容引用不因 PACK 行号变化而失效）；§6「六件」→「8 个 MISMATCH 文件」。依据：PACK §10.5 结论 §(1)/§(2)（8 文件归属 + 单 DECISION 封存 B 缺 assemble/formation、C 缺 timer/server、合并单 D 0 条）、H1；raw/27（p16）；VERDICT-27 实测 `v2/tools/lock.py` 行号。

## 1. 问题陈述

`seal(decision_id)`（lock.py L412–427）只接受单一 decision_id；`check_decision_covers`（L234–237）按单单调用且早返回；`resolve_pending`（L153–163）只认 approved。实测（raw/27）：`check_decision_covers` 单单调用 A/B/C 各有未授权缺口、假设合并单 D 0 条；8 MISMATCH 逐文件归属 B 6 / C 6 / A 0；单 DECISION 封存缺陷 = B 缺 assemble/formation、C 缺 timer/server；B∪C=8/8、B∩C=4。

## 2. 变更提案（工具级）

`seal --decision` 接受逗号分隔多单或显式合并单 D；语义 = 已批单集合 `changed_files` 的**并集**参与差量/覆盖判定；pending 判定按集合内各单分别 resolve；R13/R17 检查按并集执行；`seal.lock.json` 记录合并来源单 id 列表（具体字段以实现单为准）。

## 3. 批准后会发生什么

锁差量按已批单并集匹配：B+C 若同批，8 文件 after=盘值 → delta 0 条（raw/27 §3 假设合并单 D 实测 0 条）。这是锁转绿路径的必要工具条件之一。

## 4. 批准后仍不能宣称什么

- 不构成对 B/C 内容正确性的判定（哈希匹配 ≠ 审批替代）；
- A 未批则 timer 归属缺口仍在；
- 锁转绿仍需全部闸门通过（T2 out-of-scan、T3 pending、T4 基线），缺一仍红。

## 5. 回退

工具回退为单单语义；`seal.lock.json` 已封条目按其记录的合并单列表可拆解复核。

## 6. 验收标准

p16 内存仿真（S9/S10）口径在真工具复现：批 B+C 后 `lock.py status` 与 `verify` 均 exit 0（配合 T2/T3/T4 落地）；重封后 8 个 MISMATCH 文件实测哈希与盘面一致。
