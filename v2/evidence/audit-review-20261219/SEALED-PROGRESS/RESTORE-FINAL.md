# 最终版封存备份恢复说明（PROGRESS-BACKUP-r4-final-20261219）

- 归档：`unifiedsystem-progress-r4-final-20261219.tar.gz`（866879 B）
- sha256：`8db16e57d5db61156c20ddb3469cff8878d2932ae61f22c768952bc577b74303`
- 文件数：228（清单 `SEAL-MANIFEST-FINAL.json`）
- 内容：实现/规范/审核包终版/VERDICT-48/reviewer-progress/r4 与 reviewer 独立证据日志。
- 校验：`cd /home/user/Doubao/chats/38461119290187010/unifiedsystem && sha256sum -c v2/evidence/audit-review-20261219/SEALED-PROGRESS/ARCHIVE-FINAL.sha256`
- 恢复演练：`mkdir -p /tmp/restore-r4-final-20261219 && tar -xzf .../unifiedsystem-progress-r4-final-20261219.tar.gz -C /tmp/restore-r4-final-20261219`，在临时目录运行 `pytest v2/tests/test_protocol_visual.py -q`。
- 性质：进度档案（非治理锁，不写 v2/locks，不伪造人类审批）。基线封存 `unifiedsystem-progress-r4-20261219.tar.gz`（sha256 b91c8a53…20dec5）由 reviewer 校验，保持只增不改。
