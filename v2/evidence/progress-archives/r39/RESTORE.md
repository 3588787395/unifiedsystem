# r39 只读进度归档恢复说明

- 归档：`unifiedsystem-r39-progress.tar.gz`（4191155 字节，2147 个文本/源码文件）
- 来源：`5b0a07e` → `5b0a07eed4b4d963b8209227f1c6c634f324e805`
- 锁哈希：归档前后 `90edc26fc994b21a0a0ca936252baf1fc1db414fd1a412c6399f9d9ab6bc6de4` 一致（未审批、未上锁）

## 恢复

```bash
sha256sum -c ARCHIVE.sha256
mkdir -p /tmp/r39-restore && tar xzf unifiedsystem-r39-progress.tar.gz -C /tmp/r39-restore
```

归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。
