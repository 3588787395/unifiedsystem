# 稳定版终审包一键复现

```bash
git clone <repo> /tmp/r36_clone && cd /tmp/r36_clone
env -i PATH=/opt/python3.12/bin:/usr/local/bin:/usr/bin:/bin HOME=/tmp/r36home PYTHONUSERBASE=/home/user/.local LANG=C.UTF-8 python3 v2/hooks/install.py
env -i PATH=/opt/python3.12/bin:/usr/local/bin:/usr/bin:/bin HOME=/tmp/r36home PYTHONUSERBASE=/home/user/.local LANG=C.UTF-8 bash v2/evidence/stable-review/reproduce.sh
```

说明：干净克隆不继承 `.git/hooks`，需先运行 `v2/hooks/install.py`；`PYTHONUSERBASE` 指向含 pytest 的站点包。脚本不改实现或锁；预期规范化输出与哈希见 `reproduce-expected.json` 与 `reproduce-baseline-normalized.txt`；环境差异时请对照规范化文件区分环境问题与事实问题（V10 25ms 门限不放宽）。
