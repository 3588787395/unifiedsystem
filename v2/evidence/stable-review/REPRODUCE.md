# 稳定版终审包一键复现

```bash
git clone <repo> /tmp/r50_clone && cd /tmp/r50_clone
env -i PATH=/opt/python3.12/bin:/usr/local/bin:/usr/bin:/bin HOME=/tmp/r50home PYTHONUSERBASE=/home/user/.local LANG=C.UTF-8 python3 v2/hooks/install.py
env -i PATH=/opt/python3.12/bin:/usr/local/bin:/usr/bin:/bin HOME=/tmp/r50home PYTHONUSERBASE=/home/user/.local LANG=C.UTF-8 bash v2/evidence/stable-review/reproduce.sh
```

说明：干净克隆不继承 `.git/hooks`，需先运行 `v2/hooks/install.py`；`PYTHONUSERBASE` 指向含 pytest 的站点包。脚本不改实现或锁；预期规范化输出与哈希见 `reproduce-expected.json` 与 `reproduce-baseline-normalized.txt`；环境差异时请对照规范化文件区分环境问题与事实问题（V10 25ms 门限不放宽）。


## 复现副作用提示（R56 P2-3）

`reproduce.sh` 必须在隔离 clean clone 中运行：全量 pytest 会改写 tracked 的 `V10-latency.json`、`static-audit.json`、`test-layers/report.*`、`test-first.json`、`ui-e2e-evidence.json` 并在 clone 内生成 `v2/v2/`。不得在主工作树运行全量 pytest；若在 clone 内运行后需保留 clean 状态，请先恢复上述 tracked 副作用文件。
