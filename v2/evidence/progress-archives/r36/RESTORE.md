# r36 只读进度归档恢复说明

- 归档：`unifiedsystem-r36-progress.tar.gz`（4085411 字节，2083 个文本/源码文件）
- 来源：`stable-candidate-r36` → `4109f731b0d1b845a527807ab3a9b7c8b16680ec`
- 锁哈希：归档前后 `c26955f2460de48d3cd619827187ffba4f21df4c4c3119bbe3bbaf6f55cfecda` 一致（未审批、未上锁）

## 恢复

```bash
sha256sum -c ARCHIVE.sha256
mkdir -p /tmp/r36-restore && tar xzf unifiedsystem-r36-progress.tar.gz -C /tmp/r36-restore
```

归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。
