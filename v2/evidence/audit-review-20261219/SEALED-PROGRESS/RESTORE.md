# 封存备份恢复说明（PROGRESS-BACKUP-r4-20261219）

- 归档：`unifiedsystem-progress-r4-20261219.tar.gz`（786916 B）
- sha256：`b91c8a537aace1c39eaf930ce7e88408f2c5731f7d0b7b15a0ecde680e20dec5`
- 覆盖：实现/规范/测试/审核包草稿/证据日志共 153 文件（见 `SEAL-MANIFEST.json`）。

## 校验

```bash
cd /home/user/Doubao/chats/38461119290187010/unifiedsystem
sha256sum -c v2/evidence/audit-review-20261219/SEALED-PROGRESS/ARCHIVE.sha256
```

## 恢复（在临时目录演练，不覆盖当前工作树）

```bash
mkdir -p /tmp/restore-r4-20261219 && tar -xzf v2/evidence/audit-review-20261219/SEALED-PROGRESS/unifiedsystem-progress-r4-20261219.tar.gz -C /tmp/restore-r4-20261219
cd /tmp/restore-r4-20261219 && python3 -m pytest v2/tests/test_protocol_visual.py -q
```

- 本备份是**进度档案**：不修改 `v2/locks/seal.lock.json`、不写入 `PENDING-APPROVALS.json`、不代表人类审批或锁启用。
