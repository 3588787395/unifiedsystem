# r54 只读进度归档恢复说明

- 归档：`unifiedsystem-r54-progress.tar.gz`（4475764 字节，2240 个文本/源码文件）
- 来源：`stable-candidate-r54` → `65df929ff8d6aee87664992b41b15b7f1031308a`
- 锁哈希：归档前后 `b24a1ea8ccb17157ed7ba1b730aecaa0dd7004da03f68d6932c33370bfc683d6` 一致（未审批、未上锁）

## 恢复

```bash
sha256sum -c ARCHIVE.sha256
mkdir -p /tmp/r54-restore && tar xzf unifiedsystem-r54-progress.tar.gz -C /tmp/r54-restore
```

归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。
