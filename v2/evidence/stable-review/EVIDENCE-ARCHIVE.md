# 证据归档清单与保留位置（DRAFT）

- 审核裁决：`v2/evidence/audit/VERDICT-68-r32-strict-final-audit.md`、`reviewer-20261219-r32/`（只读；hash 见其 MANIFEST-r32.json）；R33 审核产物将落 `v2/evidence/audit/reviewer-20261220-r33/`（reviewer 产出，lead 不改写）。
- 托管原始件：`v2/evidence/r32/hosted/`（CI 50519821057 / v2-seal 50519821060，9 文件 + meta）；`v2/evidence/r33/hosted/`（最终候选 tag `stable-candidate-r33` = head `9543048`，CI 50550717740 / v2-seal 50550717722，9 文件 + meta；sha/bytes 与 meta 全等，清单 `v2/evidence/r33/MANIFEST.json`）。
- 测试证据：`v2/evidence/test-layers/`（五层分层与先测后开发留档）、`v2/evidence/ui-e2e-r18/ui-e2e-evidence.json` 与 6 张 1440×900 截图、`v2/evidence/h-wb/V10-latency.json`、`v2/evidence/stage3/live-deploy/live-deploy-evidence.json`、`v2/evidence/stage4/independent-bootstrap-rollback.json`、`v2/evidence/p2-e/second-oracle/`、`v2/evidence/p2-e/numeric-golden/`、`v2/evidence/p2-e/external-ref/`。
- 锁与审批：`v2/locks/seal.lock.json`、`v2/locks/decisions/DECISION-I/J/K/L-*.json`、`v2/locks/PENDING-APPROVALS.json`、`v2/evidence/r24/base-lock-before-r24.json`；清单哈希见 `v2/evidence/r33/independence-check.json` 与各 MANIFEST。
- 所有归档文件随 git 历史保留；外部证据不写入本仓库，只存只读 incoming 收据与哈希（见 EXTERNAL-INPUT-SOP.md）。
