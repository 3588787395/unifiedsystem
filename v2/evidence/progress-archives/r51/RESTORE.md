# r51 只读进度归档恢复说明

- 归档：`unifiedsystem-r51-progress.tar.gz`（4391306 字节，2303 个文本/源码文件）
- 来源：`WORKTREE` → `WORKTREE`
- 锁哈希：归档前后 `2345484a572d3d4bfea6169f3f46ab516ff7c675e0d5adc1b687325025ad246f` 一致（未审批、未上锁）

## 恢复

```bash
sha256sum -c ARCHIVE.sha256
mkdir -p /tmp/r51-restore && tar xzf unifiedsystem-r51-progress.tar.gz -C /tmp/r51-restore
```

归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。
