# r49 只读进度归档恢复说明

- 归档：`unifiedsystem-r49-progress.tar.gz`（4271839 字节，2177 个文本/源码文件）
- 来源：`stable-candidate-r49` → `c35fc63c3dd869a04d8caff89fc9f8fc3403daa6`
- 锁哈希：归档前后 `c26955f2460de48d3cd619827187ffba4f21df4c4c3119bbe3bbaf6f55cfecda` 一致（未审批、未上锁）

## 恢复

```bash
sha256sum -c ARCHIVE.sha256
mkdir -p /tmp/r49-restore && tar xzf unifiedsystem-r49-progress.tar.gz -C /tmp/r49-restore
```

归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。
