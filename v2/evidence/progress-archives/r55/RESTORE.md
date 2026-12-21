# r55 只读进度归档恢复说明

- 归档：`unifiedsystem-r55-progress.tar.gz`（4498545 字节，2246 个文本/源码文件）
- 来源：`stable-candidate-r55` → `4ce555b8f309232d7e44b39ba33c0668ab4370a7`
- 锁哈希：归档前后 `51d69be8803e0b199859eb65a8099a73a0f84fa3bcd51c1e71b84a0f268adf77` 一致（未审批、未上锁）

## 恢复

```bash
sha256sum -c ARCHIVE.sha256
mkdir -p /tmp/r55-restore && tar xzf unifiedsystem-r55-progress.tar.gz -C /tmp/r55-restore
```

归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。
