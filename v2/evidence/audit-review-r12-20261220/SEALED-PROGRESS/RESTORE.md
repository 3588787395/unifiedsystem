# 恢复说明（R12 进度封存备份）

本目录是 **§11.6 进度档案备份**，不是治理审批，也不替代 `v2/locks/seal.lock.json`。

## 文件
- `unifiedsystem-r12-progress-20261220.tar.gz`：实现/规范/测试证据/审核包快照
- `SEAL-MANIFEST.json`：逐文件 sha256 清单
- `ARCHIVE.sha256`：归档包自身 sha256
- `RESTORE.md`：本文件

## 校验归档完整性
```sh
cd v2/evidence/audit-review-r12-20261220/SEALED-PROGRESS
sha256sum -c ARCHIVE.sha256
```
应输出 `unifiedsystem-r12-progress-20261220.tar.gz: OK`。

## 恢复
```sh
mkdir -p /tmp/r12-restore && tar -xzf unifiedsystem-r12-progress-20261220.tar.gz -C /tmp/r12-restore
# 逐文件核对：比对 SEAL-MANIFEST.json 中每条 path 的 sha256
```
恢复后文件相对路径以 `unifiedsystem/<v2/...>` 为前缀。

## 边界
- 本备份不写入、不替代 `v2/locks/seal.lock.json`；治理封存须人类书面审批闭环后按规范办理。
- 历史备份只增不改；本包不修改任何生产实现/配置/锁/审批单。
