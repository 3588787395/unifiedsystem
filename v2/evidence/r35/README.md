# R35 补正与稳定性增量（DRAFT；DECISION-N 受控冻结层）

依据 VERDICT-70 的 D1/D2 两项 P3 与用户“继续完善、不找借口、使程序自身经得起任何考验”要求执行；本轮不关闭任何外部/人类开放项，不伪称稳定版放行。

- **DECISION-N-r34-backpressure-snapshot-keys（双签 approved + seal）**：`v2/runtime/backpressure.py` 的 `restore_state` 校验 `backpressure` 每个键必须为非空已声明流名字符串，未知/非字符串/空键在任何状态写入前抛 ValueError 且不污染目标状态；省略 `backpressure` 键的旧快照兼容。D2 残余关闭。
- **D1 勘误**：不修改已 seal 的历史 DECISION-M；DECISION-N `approval_records` 由双审批人共同确认：DECISION-M `approval_note` 的 `980612ec…` 为加入 `approval_records` 前草案指纹，最终已签并受审文件有效指纹为 `a58ab59f8ad2f597b8841cd2ff0a81c64b5e981a91226b0d2485349ef27e2428`；以 VERDICT-70 D1 + DECISION-N 记录为勘误。
- **新增测试**：`v2/tests/test_r34_self_hardening.py` 增补 `test_backpressure_restore_rejects_unknown_backpressure_keys_without_mutating`（9→10 用例；先测后开发先失败再修复）。
- **回归**：全量 pytest **618 passed**、unittest **Ran 11 OK**、layers L1 12/L2 3/L3 7/L4 36/L5 3、first gate 39 pairs 0 violations、带基线 LOCK_OK、CI R1–R7 全 true、independence_check 14 decisions (6 approved) 0 issues。
- **托管候选**：tag `stable-candidate-r35` = commit `53b3e57`；main 推送 CI run `50565299113` success（8/8）、v2-seal run `50565299140` success（16/16）；原始件落 `v2/evidence/r35/hosted/` 9 文件 + meta（sha/bytes 一致，无 token 泄露）。tag 推送 CI `50565303337` success；tag 推送 v2-seal `50565303344` 在 new-tag zero-base 上 fail-closed 属预期。
- **已知开放项不变**：P2-e G1/G2 外部独立性与身份冲突、REQ-01/11/13/15、NC-01/02、STAGE-4 稳定治理封存、稳定版人类终审未完成；最终验收仍为不通过/不合格；P1-E 按导师裁决 A 待排期（见 `v2/evidence/r33/STANDBY-RECORD.md`）。
- **post-tag 同步说明**：docs/evidence 提交 `9654dfd` 仅同步测试期望 617→618、先测清单与稳定终审包/归档文档，不改变实现、审批或锁。
- **复现基线**：干净克隆 `53b3e57` 经 `reproduce.sh` 通过 618 passed；规范化基线 1645 B sha256 `3d23513860ae1f28c03ce29b121546672e6b2cd3a3056c27a2a471a84b046b91`。
