# r38 只读进度归档恢复说明

- 归档：`unifiedsystem-r38-progress.tar.gz`（4188049 字节，2145 个文本/源码文件）
- 来源：`9aaa2f4` → `9aaa2f4aaf221316032871b8012673fe2b11027d`
- 锁哈希：归档前后 `90edc26fc994b21a0a0ca936252baf1fc1db414fd1a412c6399f9d9ab6bc6de4` 一致（未审批、未上锁）

## 恢复

```bash
sha256sum -c ARCHIVE.sha256
mkdir -p /tmp/r38-restore && tar xzf unifiedsystem-r38-progress.tar.gz -C /tmp/r38-restore
```

归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。
