# R36 原子恢复自硬化与稳定性增量（DRAFT；DECISION-O 受控冻结层）

依据用户“继续完善、不找借口，使程序自身经得起任何考验”的要求执行；本轮不关闭任何外部/人类开放项，不伪称稳定版放行。

- **DECISION-O-r36-atomic-restore（双签 approved + seal）**：`v2/engine/engine.py` 新增 `_decode_body_snapshots` 先全量解码全部 body 快照（非法 UTF-8/坏 JSON 转带 body_id 的 ValueError，缺快照 KeyError），全部成功后才统一提交 `body.state`；`v2/runtime/backpressure.py` 的 `BackpressureEngine.restore` 先解码全部 body 与总线快照，再经 `bus.restore_state` 全量校验后提交 body.state，任何损坏/缺失/未知 backpressure 键失败均不部分覆盖状态。
- **新增测试**：`v2/tests/test_r34_self_hardening.py` 增补 2 用例（10→12；先测后开发先失败再修复），覆盖损坏 body 快照/缺快照/坏总线快照/未知 backpressure 键的原子失败与合法恢复；全量 pytest **620 passed**、unittest 11 OK、layers L1 12/L2 3/L3 7/L4 36/L5 3、first gate 39 pairs 0 violations、带基线 LOCK_OK、CI R1–R7 全 true、independence_check 15 decisions/7 approved/0 issues。
- **候选 tag**：`stable-candidate-r36` = commit `4109f73`；main 推送 CI run `50571429570`（8/8 success）、v2-seal run `50571429561`（16/16 success，含 pytest 620 passed、unittest Ran 11）；tag 推送 CI `50571432395` success、v2-seal `50571432379` success；原始件 9 文件 + meta 落 `v2/evidence/r36/hosted/`，sha/bytes 见 meta 与 `v2/evidence/r36/MANIFEST.json`。历史：中途候选提交 ab9971d 的 main v2-seal `50571015184` 因 stable-review 清单 seal 哈希尚未同步失败，已由同步提交 `4109f73` 修复并成为最终候选，不冒充绿证。
- **复现基线**：干净克隆 `4109f73` 经 `reproduce.sh` 通过 620 passed；规范化基线 1645 B sha256 `6b13753f121fdd33f5a8ca9e0405d279eb865f42a36f647200cc737b2b108800`。
- **已知开放项不变**：P2-e G1/G2、REQ-01/11/13/15、NC-01/02、STAGE-4 稳定治理封存、稳定版人类终审未完成；最终验收仍为不通过/不合格；P1-E 按导师裁决 A 待排期。
