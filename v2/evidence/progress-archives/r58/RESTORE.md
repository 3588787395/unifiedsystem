# r58 只读进度归档恢复说明

- 归档：`unifiedsystem-r58-progress.tar.gz`（6037300 字节，2950 个文本/源码文件）
- 来源：`stable-candidate-r58` → `f4afc0e2b049fa401eeda42446510e1de7fe4f78`
- 锁哈希：归档前后 `a7aeaaf93d61d0d411753c5c8b2afb41ea06b1861ecd574389a0270831574e48` 一致（未审批、未上锁）

## 恢复

```bash
sha256sum -c ARCHIVE.sha256
mkdir -p /tmp/r58-restore && tar xzf unifiedsystem-r58-progress.tar.gz -C /tmp/r58-restore
```

归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。
