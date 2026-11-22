# 统一体量化交易系统（Unified System）

确定性事件驱动量化回测/交易系统：统一体（Body）＋事件总线＋确定性引擎。

## 结构

| 目录 | 内容 |
|---|---|
| engine/ | 确定性事件引擎（红线：零业务分支） |
| sdk/ | 池/统一体 SDK |
| formulas/ | 数学函数族（§13.4 四形态全量） |
| bodies/ | 业务算子统一体（100 算子库） |
| config/ | 图 DSL 配置＋端口族注册表（§16 158 族全量） |
| ui/ | 可视化（开发者视图九面板＋业务可视化；m5 行数预算 11512 钉住） |
| tests/ | 全量测试（1306 passed＋32 subtests） |
| artifacts/ | 基线工件（§19.42/19.43 bench 基线） |
| backtest/ market/ runtime/ tools/ | 回测 CLI／行情源／多进程运行时／工具脚本 |
| .trae/specs/audit-and-complete-all-plans/ | 审计档案：五矩阵全终态＋20 任务归档＋勘误链＋问题处置表 |

入口：`run.py`（服务＋调试 API，含 `/api/lag` 观测延迟视图）。

## 测试

Windows 自仓库根：

```
PYTHONUTF8=1 python -m pytest
```

（1306 passed＋32 subtests；unittest discover 双口径同绿。）

## 完成状态

六份设计文档（需求 v0.7／数学形式化 v0.2／执行计划 v0.5／实施计划 v0.2／设计规范 v1.4／统一体可视化实施规范 v1.0）全部计划项审计至终态（2026-11-22）：

- 需求矩阵 320 行全行终定（251✅/54⚠️/6❌/9🔵，勘误链 12 条）
- 可视化矩阵 162 行定案（148/7/0/7）
- 执行计划 100 算子 ✅79/⚠️21/❌0
- 数学规范 §16 端口族 158 族全量、§13.4 函数族全齐
- 实施计划 S0–S24＋里程碑 M1–M6 全数落定

逐条状态与证据见 `.trae/specs/audit-and-complete-all-plans/`（tasks.md 20/20 归档、五矩阵、refs/disposition.md 问题处置表）。
