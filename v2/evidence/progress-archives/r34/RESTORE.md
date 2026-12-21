# r34 只读进度归档恢复说明

- 归档：`unifiedsystem-r34-progress.tar.gz`（3875431 字节，1959 个文本/源码文件）
- 来源：`stable-candidate-r34` → `ea2645d05697a25c4f49913d95d44f8734e3a117`
- 锁哈希：归档前后 `c26955f2460de48d3cd619827187ffba4f21df4c4c3119bbe3bbaf6f55cfecda` 一致（未审批、未上锁）

## 恢复

```bash
sha256sum -c ARCHIVE.sha256
mkdir -p /tmp/r34-restore && tar xzf unifiedsystem-r34-progress.tar.gz -C /tmp/r34-restore
```

归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。
