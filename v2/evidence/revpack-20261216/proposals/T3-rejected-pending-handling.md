# 提案 T3 · 若否决 A，pending 处置（治理工具独立单 c）

- 状态：**草案（draft）**——未登记入 `v2/locks/decisions/` 与 `v2/locks/PENDING-APPROVALS.json`；未实现；`v2/tools/lock.py` 未改。登记与实现均待人类指令；批准需 ≥2 名非作者人类审批（作者 = lead，不参与审批）。
- 提出时刻：2026-12-17 十一轮（14:13–14:30 预计窗）；十二轮勘误（17:08–18:30 实落，以各件 mtime 为准）与十三轮再勘误（18:45–19:00 实落 18:47–18:56）：绝对行号易漂移已改为**按 §10.5 门/节引用**。依据：PACK §10.5 G5 门（pending 非空 exit 2、`resolve_pending` 只认 approved）、H1(c)；raw/27（p16）S11；raw/04。

## 1. 问题陈述

pending 未批 → `verify()` L317–319 exit 2（「待审批」）；`resolve_pending`（L153–163）只认 approved；现无 rejected 状态。实测（raw/27）：S11 pending{A} → exit 2；raw/04 显示 pending 3。若人类**否决** DECISION-A，pending 永驻 → `verify()` 永久 exit 2，无闭合路径。

## 2. 变更提案（工具级）

`PENDING-APPROVALS.json` 条目支持 `status='rejected'`（否决记录：否决人 ≥1、理由、时刻，**仅追加不可删除**）；`verify()` 将 rejected 视为已闭合（不计入 pending 拦截）；被否决单的 `changed_files` 不参与差量判定（按无单覆盖计）。

## 3. 批准后会发生什么

否决 A 不再永久卡 exit 2；A 所涉 timer 归属缺口需另单（DECISION-U15 方向或新单）处理；登记表获得完整审批生命周期（pending → approved / rejected）。

## 4. 批准后仍不能宣称什么

- rejected ≠ 通过；相关文件回到「无单覆盖」状态，锁差量按无单计（红项按各自理由呈现）；
- 不构成对 A 内容的对错判定（否决理由属人类侧记录）；
- 不改变 U15 未批 → 不得改其列名文件的约束。

## 5. 回退

去除 rejected 分支，恢复「仅 approved 可闭合」语义；已追加的否决记录保留为审计史。

## 6. 验收标准

内存模拟 pending{A→rejected} → `verify` 不因 A exit 2（其余闸门独立呈现）；否决记录含否决人/理由/时刻且不可变；approved 路径行为与现状一致。
