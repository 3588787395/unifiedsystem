# r61 只读进度归档恢复说明

- 归档：`unifiedsystem-r61-progress.tar.gz`（6428166 字节，3109 个文本/源码文件）
- 来源：`stable-candidate-r61` → `2e731f96a454225d097c9fee2b6bf2d78b547788`
- 锁哈希：归档前后 `a7aeaaf93d61d0d411753c5c8b2afb41ea06b1861ecd574389a0270831574e48` 一致（未审批、未上锁）

## 恢复

```bash
sha256sum -c ARCHIVE.sha256
mkdir -p /tmp/r61-restore && tar xzf unifiedsystem-r61-progress.tar.gz -C /tmp/r61-restore
```

归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。
