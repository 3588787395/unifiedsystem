# 提案 T2 · R13/R17 out-of-scan 口径 + C 描述串处理（治理工具独立单 b）

- 状态：**草案（draft）**——未登记入 `v2/locks/decisions/` 与 `v2/locks/PENDING-APPROVALS.json`；未实现；`v2/tools/lock.py` 未改。登记与实现均待人类指令；批准需 ≥2 名非作者人类审批（作者 = lead，不参与审批）。
- 提出时刻：2026-12-17 十一轮（14:13–14:30 预计窗）；十二轮勘误（17:08–18:30 实落，以各件 mtime 为准）与十三轮再勘误（18:45–19:00 实落 18:47–18:56）：绝对行号易漂移已改为**按 §10.5 门/节引用**；§6 更正 after 哈希在案范围。依据：PACK §10.5 G2 门（R13/R17 out-of-scan，描述串）；raw/27（p16）S3/S4/S5/S6。

## 1. 问题陈述

`verify()` L291–303 的 R13/R17 闸门：approved 单 `changed_files` 中不在 `scan()`（23 冻结文件）内的路径/描述串 → `disk_hash=None` → 误报「已被批准过的文件不在磁盘上（被删除）」。实测（raw/27）：只批 B → 3 条 out-of-scan（`cli.py`、`config/bodies/term.display/body.yaml`、`runtime/spawn.py`）；只批 C → 6 条（14 份 body.yaml 的 glob 描述串、`GATE-STATUS.md`、3 个 tests、meta_keys 描述串）；B+C → **9 条**。

## 2. 变更提案（二选一，口径需人类裁定）

- **方案一（工具修正，推荐）**：R13/R17 只对 `scan()` 内冻结文件执行；DECISION-C 的 glob/描述串展开为实路径清单或按显式逐份路径登记。
- **方案二（口径裁定）**：维持现行为；要求批准单一律列实路径（B/C 需重写 changed_files 为实路径清单后重批）。

## 3. 批准后会发生什么

S5 的 9 条 out-of-scan 红项消除（配合 T1 多单并集）；R13/R17 对冻结文件的实质检查不变、不受削弱。

## 4. 批准后仍不能宣称什么

- 描述串展开 ≠ 14 份 body.yaml 已获批：其 after 哈希仍需逐份登记与核验；
- out-of-scan 口径修正 ≠ 锁转绿：仍需 T1/T3/T4 与逐文件 after 匹配；
- 不构成对 GATE-STATUS.md L323 失实陈述的处置（该件仍冻结待人类）。

## 5. 回退

恢复 R13/R17 现行全路径检查；方案一下展开逻辑回退为字面串比较。

## 6. 验收标准

批 B+C 后 `verify` 无 out-of-scan 类红项；14 份 body.yaml 的 12 位前缀已在案（raw/13 L60–73），64 位全值待逐份登记与核验；R13/R17 对 23 冻结文件的检查结果与现行为一致（不放松）。
