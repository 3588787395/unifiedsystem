# r56 只读进度归档恢复说明

- 归档：`unifiedsystem-r56-progress.tar.gz`（4525079 字节，2258 个文本/源码文件）
- 来源：`stable-candidate-r56` → `6a6ad2c12fc44d60e543080b523b17a13a8f2dfb`
- 锁哈希：归档前后 `a7aeaaf93d61d0d411753c5c8b2afb41ea06b1861ecd574389a0270831574e48` 一致（未审批、未上锁）

## 恢复

```bash
sha256sum -c ARCHIVE.sha256
mkdir -p /tmp/r56-restore && tar xzf unifiedsystem-r56-progress.tar.gz -C /tmp/r56-restore
```

归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。
