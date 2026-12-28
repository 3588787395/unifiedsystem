# r57 只读进度归档恢复说明

- 归档：`unifiedsystem-r57-progress.tar.gz`（5883199 字节，2897 个文本/源码文件）
- 来源：`stable-candidate-r57` → `c0892a2a22a6780c6998d2c533174d84bf47f809`
- 锁哈希：归档前后 `a7aeaaf93d61d0d411753c5c8b2afb41ea06b1861ecd574389a0270831574e48` 一致（未审批、未上锁）

## 恢复

```bash
sha256sum -c ARCHIVE.sha256
mkdir -p /tmp/r57-restore && tar xzf unifiedsystem-r57-progress.tar.gz -C /tmp/r57-restore
```

归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。
