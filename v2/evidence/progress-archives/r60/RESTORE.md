# r60 只读进度归档恢复说明

- 归档：`unifiedsystem-r60-progress.tar.gz`（6346367 字节，3068 个文本/源码文件）
- 来源：`stable-candidate-r60` → `1a4ac234b7fa08aeb9aa1af42e6adfc3b5a604b5`
- 锁哈希：归档前后 `a7aeaaf93d61d0d411753c5c8b2afb41ea06b1861ecd574389a0270831574e48` 一致（未审批、未上锁）

## 恢复

```bash
sha256sum -c ARCHIVE.sha256
mkdir -p /tmp/r60-restore && tar xzf unifiedsystem-r60-progress.tar.gz -C /tmp/r60-restore
```

归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。
