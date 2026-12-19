# 阶段 0 交付报告 · 纲与结界

依据：`v2/spec.md`（**生效**；旧文写「已批准」，按 `v2/spec.md` L3–5 改为「生效」）+ `docs/` 30 份文档（19 份现行 v7.0–v25.0）
状态：**阶段 0 门禁全部通过**（证据见 `v2/evidence/stage0/`）

> **时效声明（2026-12-18，reviewer）**：本报告是阶段 0 的时点快照。文中「结界已上锁 / `tools/lock.py` 校验通过」为当时值；
> 当前实测 `python v2/tools/lock.py status` = **exit 1 / 8 MISMATCH**（差异含 `engine/timer.py`，见 `v2/spec.md` §10 与 `v2/evidence/audit/README.md`「当前状态」）。
> 造锁（`lock.py seal`）与用锁（`lock.py` / `status`）是两件事。当前生效总裁决：VERDICT-42（阶段 2 不通过 / 未验收 / 暂扣）。

---

## 1. 启动命令

```powershell
cd F:\Downloads\allsystem\unifiedsystem
python v2/cli.py apply      # 配置 → 阵法 → 色身 → 生成（GENERATED 头 + sha256）
python v2/cli.py check      # 只跑阵法 + 色身
python v2/cli.py verify     # R12：重生成哈希 vs 现存产物
python v2/cli.py run        # 启动引擎 + 显示终端
python v2/tools/evidence.py # 采集六件事证据
python v2/tools/archive.py  # 全量归档（测试/行数/结界/阵法/哈希/六件事）
```

画布地址：`http://127.0.0.1:8787/?ws=8788`（页面 8787 / WebSocket 8788）

## 2. 画布截图

![阶段 0 画布](evidence/stage0/canvas.png)

画面事实（非截图描述，来自 WebSocket 实时帧）：
- 2 张卡片：`meta.self`、`term.display`，**边框均为绿色**（六件事全过）
- 实时计数持续增长：`meta.self in 58 / out 58`、`term.display in 113 / out 0`
- 三层结界嵌套可见：外 协议汽泡（蓝）→ 中 色身（橙）→ 内 生活环境（黑）
- 两卡片间有连线（`meta.render.frames` 流向显示端）

## 3. 测试输出

```
97 passed in 1.32s
```

覆盖：
| 文件 | 数量 | 内容 |
|---|---|---|
| test_formation_block.py | 37 | **故意违规用例全部被拦**（含任务书要求的 9 类及其余 30 项） |
| test_body_form.py | 13 | 色身验证 C1–C10 |
| test_engine.py | 13 | 引擎 5 件事硬契约 |
| test_env_rules.py | 17 | 生活环境 T1–T7 / L1–L10 |
| test_pipeline_e2e.py | 11 | 配置→生成→运行→渲染帧→终端 |
| test_terminal_contract.py | 4 | 显示终端只画像素 |

## 4. 六件事清单

| 项 | 结果 | 证据 |
|---|---|---|
| C1 产物文件存在 | ✓ | `v2/artifacts/*.generated.txt`，含 `// GENERATED - DO NOT EDIT` + `hash: sha256:` |
| C2 重新生成哈希一致 | ✓ | `cli.py verify` → `{"ok": true}`；两次 apply 哈希相同 |
| C3 测试通过 | ✓ | 97 passed；阵法 + 色身 0 问题 |
| C4 端到端跑出真实数据 | ✓ | 引擎投递计数 `meta.self in 1 out 2`、`term.display in 1`；画布计数持续增长 |
| C5 快照能恢复 | ✓ | 存→改→恢复字节一致；篡改快照被 hash 拒绝 |
| C6 删掉它别的还能跑 | ✓ | 删除检验逐个通过（下游走上游缺失的默认分支） |

进度：**2 / 2 绿卡**（系统计算，非声明）

## 5. 手写核心行数（常数门禁）

| 核心 | 行数 | 上限 | 结果 |
|---|---|---|---|
| 引擎（5 件事） | 332 | 常数 | OK |
| 元统一体 | 429 | ≤660 | OK |
| 种子核心 | 156 | ≤800 | OK |
| 阵法校验器 | 210 | ≤300 | OK |
| 色身派生器 | 104 | ≤200 | OK |
| 最小元测试桩 | 27 | ≤100 | OK |

## 6. 结界有效性

任务书要求 ≥7 个故意违规被拦；**实际 15 类结构性违规 + 22 项补充，共 37 个用例全部被拦且规则号正确**：

无 id → R13 · id 重复 → R1 · 子体重父体 id → R15 · 缺 fn → R2 · ui 缺失 → R7 · ui 为空 → R7 ·
ui 未覆盖字段 → R6 · 引用未声明流 → R3 · interval≤0 → R4 · end_time 已过 → R4 ·
超 K 层容量 → R11 · F00 → R13 · F16 → R13 · 深度>4 → R10 · 无上游产出者 → R14 · 同层槽冲突 → R16 ·
第 9 字段 → AssemblyError · 布尔值充当字段 → R13

结界已上锁（阶段 0 时点）：`locks/seal.lock.json` 覆盖引擎/元统一体/阵法/色身/测试桩/显示终端六类文件的 sha256，`tools/lock.py` 校验通过（当前实测 exit 1 / 8 MISMATCH，见文件头时效声明）。

## 7. 阶段 0 期间发现并修复的真实缺陷

| # | 缺陷 | 影响 | 修复 |
|---|---|---|---|
| 1 | `True == 1`：布尔值被当成形态号 1（F01） | F01 被误判非法、F00/F16 判据失效 | 增加类型检查 + 布尔字段拦截 + 惰性显式判据 |
| 2 | F00/F16 判据依赖形态号 | 形态号是派生表示，不能作唯一依据 | 改为“无端口+无定时+无子体”结构性判据 |
| 3 | ui 元素名（in_port…）被当成字段名 | 合法配置被误判 R6 | 建立元素→字段映射表 |
| 4 | 阵法遇非法类型直接抛异常 | 校验器崩溃 = 结界有洞 | 全字段类型校验，永不抛异常 |
| 5 | 产物校验只比对 hash 行 | 改注释可绕过 R12 | 改为全字节前缀比对 |
| 6 | 显示端 WebSocket 端口与页面不一致 | 画布空白 | 页面带 `?ws=` 显式端口 |
| 7 | 生成器未订阅 `engine.runtime` | 画布计数恒为 0（假数据） | 配置线增加订阅（经结界校验） |
| 8 | 种子与配置线两份声明不同步 | 改了配置仍跑旧订阅 | 种子改为读配置线 `term.display` |
| 9 | 卡片颜色只有绿/红两态 | 未验证被误标为失败 | 三态：绿=全过、红=有证据未过、灰=未验证 |

## 8. 已知限制（不掩盖）

- 阶段 0 只有 2 个 meta 级统一体，**尚无业务数据流**（属阶段 1）；画布上的“数据”是配置变更与运行时样本的真实投递，不是业务行情。
- 生活环境 T4（集成）当前只覆盖 `meta ↔ terminal` 单跳。
- 显示端传输为 HTTP 页面 + 独立 WebSocket 端口（两端口），非单端口多路复用。

## 9. 下阶段计划（阶段 1 · 纵向打通）

只写配置，造 3 个统一体（源/算/汇）端到端跑通：
1. `src.bars`（F06 定时源）：定时器驱动产出 BarEvent
2. `calc.ma20`（F12 纯算子）：订阅 BarEvent，维护 20 根窗口，产出 FactorEvent
3. `sink.factor`（F08 纯汇）：订阅 FactorEvent，落盘并驱动画布

退出判据：六件事全绿、画布 3 张卡片、连线粒子、in/out 真实跳动、引擎/元统一体/终端 **diff = 0**（锁文件不变）。
