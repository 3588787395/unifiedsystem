# r52 只读进度归档恢复说明

- 归档：`unifiedsystem-r52-progress.tar.gz`（4431356 字节，2225 个文本/源码文件）
- 来源：`stable-candidate-r52` → `9bccb21728f4ea81c117397fd99c100341643437`
- 锁哈希：归档前后 `c39aec8100db2d7e04f5876782b7d8405fc8fc64d84aa34447f220ee77469bd8` 一致（未审批、未上锁）

## 恢复

```bash
sha256sum -c ARCHIVE.sha256
mkdir -p /tmp/r52-restore && tar xzf unifiedsystem-r52-progress.tar.gz -C /tmp/r52-restore
```

归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。
