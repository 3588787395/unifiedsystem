# R34 自硬化与稳定性增量（DRAFT / 非冻结层 + DECISION-M 受控冻结层）

依据用户“继续完善、不依托外物，使程序自身经得起任何考验”的要求执行；本轮不改变 second-oracle 期望或外部参照包，不伪称外部独立性/人类终审。

- **DECISION-M-r34-self-hardening（双签 approved + seal）**：engine/{timer,envelope,bus,engine,snapshot}.py、runtime/backpressure.py、evolution.py 七文件边界校验与 fail-closed 加固；文档 `v2/locks/decisions/DECISION-M-r34-self-hardening.json`。
- **新增测试**：`v2/tests/test_r34_self_hardening.py` 9 用例（先测后开发留档；非法定时参数、非法事件/流契约/订阅、投递中订阅热变更、非法快照/账目越界、非法 UTF-8/坏 JSON 审计链、随机背压守恒/恢复）。
- **回归**：全量 pytest **617 passed**、unittest **Ran 11 OK**、layers L1 12/L2 3/L3 7/L4 36/L5 3、first gate 39 pairs 0 violations、带基线 LOCK_OK、CI R1–R7 全 true；`v2/evidence/test-layers/` 与 `v2/evidence/ci/r1-r7-result.json` 已刷新。
- **托管候选**：tag `stable-candidate-r34` = commit `ea2645d`；main 推送 CI run `50560490030` success（8/8）、v2-seal run `50560490015` success（16/16）；原始件落 `v2/evidence/r34/hosted/` 9 文件 + meta（sha/bytes 一致，无 token 泄露）。tag 推送 v2-seal `50560723738` 在 new-tag zero-base 上 fail-closed 属预期（CI `50560723684` success）。
- **已知开放项不变**：P2-e G1/G2 外部独立性与身份冲突、REQ-01/11/13/15、NC-01/02、STAGE-4 稳定治理封存、稳定版人类终审未完成；最终验收仍为不通过/不合格；P1-E 按导师裁决 A 待排期（见 `v2/evidence/r33/STANDBY-RECORD.md`）。
- **复现基线**：干净克隆 `ea2645d` 经 `reproduce.sh` 通过 617 passed；规范化基线 sha256 `188c4d1104cee438bff7f40f0953871dc037c4fb6c86f3382f7a689baafdb087`（1645 B）。
