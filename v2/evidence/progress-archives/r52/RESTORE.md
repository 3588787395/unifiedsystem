# r52 只读进度归档恢复说明

- 归档：`unifiedsystem-r52-progress.tar.gz`（4423603 字节，2222 个文本/源码文件）
- 来源：`stable-candidate-r52` → `07077e11222e3d6fdd2c0cd9ab8fd23dd2879a3a`
- 锁哈希：归档前后 `67325ab0153109708066f6da5c9d9331ad120696e2a816dd7213a70d89c2900b` 一致（未审批、未上锁）

## 恢复

```bash
sha256sum -c ARCHIVE.sha256
mkdir -p /tmp/r52-restore && tar xzf unifiedsystem-r52-progress.tar.gz -C /tmp/r52-restore
```

归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。
