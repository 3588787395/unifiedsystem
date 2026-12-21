# r53 只读进度归档恢复说明

- 归档：`unifiedsystem-r53-progress.tar.gz`（4466468 字节，2233 个文本/源码文件）
- 来源：`stable-candidate-r53` → `0495988998486ce0355b56284e0d2871a9995ab9`
- 锁哈希：归档前后 `bad4286ba655a44249e487a038eda9c73a37a658b06646248e6855cb4ae8cd2b` 一致（未审批、未上锁）

## 恢复

```bash
sha256sum -c ARCHIVE.sha256
mkdir -p /tmp/r53-restore && tar xzf unifiedsystem-r53-progress.tar.gz -C /tmp/r53-restore
```

归档为只读副本，不得覆盖当前工作树或 seal.lock；二进制/超大证据未打包，清单见 SEAL-MANIFEST.json。
