# R33 交接包与稳定性增量（DRAFT / 非冻结层）

依据 R32 后导师决策执行；本轮只新增 docs/specs/tools/tests/evidence 包，不改冻结层、不改 body.yaml/生成器、不 seal、不伪造外部向量或人类签署。

- **P0-A 外部参照接口包**：`v2/evidence/p2-e/external-ref/`（契约/schema/验证器/盲测输入与规格摘录/公式缺口/WAITING 报告/manifest）；`verify_external_vectors.py` 无外部向量时如实 `WAITING_EXTERNAL_INPUT`，自检覆盖 OK/MISMATCH/REJECTED_NOT_EXTERNAL。
- **P0-B 身份分离**：`v2/specs/independence-policy.md`、`v2/specs/reference-authors.json`、`v2/tools/independence_check.py`、`v2/evidence/r33/independence-check.json`（12 单检查、4 approved 单通过，0 issues）；记录导师对 second-oracle 相关审批回避声明。
- **P0-C 稳定版人类终审包**：`v2/evidence/stable-review/`（六段 DRAFT 终审包、已知残差、空白人类签署模板、一键复现脚本与哈希清单；不含任何预填签署或 AI 代签）。
- **P0-D 托管复跑（最终候选）**：候选 tag `stable-candidate-r33` = commit `9543048`；main 推送 CI run `50550717740` success（8/8）、v2-seal run `50550717722` success（16/16；step9 pytest 608 passed、unittest Ran 11），原始件落 `v2/evidence/r33/hosted/` 9 文件 + meta（sha/bytes 一致，无 token 泄露）。历史：R33 首轮 `f4b587c` 的 v2-seal `50548932552` 因 external-ref manifest 误含本地 pycache 失败，修复 `2b3bf1e` 后 CI `50549189626`/seal `50549189615` 成功；tag 推送触发的 run `50550725381` 在 new-tag zero-base 上 fail-closed 属预期，非候选 main run。
- **P1-E**：`signal_pool` 内联残差按导师意见列入 `KNOWN-RESIDUALS.md`，本轮不做冻结层变更。

测试：新增 `test_external_ref_bundle.py`、`test_independence_policy.py`、`test_r33_delivery_packets.py`（L1，12 文件），全量 608 passed、unittest 11 OK、layers L1 12/L2 3/L3 6/L4 36/L5 3、first gate 32 checked 0 violations、lock 带基线 LOCK_OK、冻结层 0 改动。
