# 阶段 1 交付报告 · 纵向打通（**时点快照**；「已过门禁」为当时口径，当前状态见下）

依据：`v2/spec.md` + `docs/` 30 份文档；独立审核见 `v2/evidence/stage1/SEAL-AMENDMENT-REVIEW.md`
状态（**阶段 1 时点**）：阶段 1 门禁通过（`python v2/tools/archive.py` → 6/6 PASS）

> **时效声明（2026-12-18，reviewer）**：本报告的「6/6 PASS」「115 passed」「结界校验通过」都是阶段 1 时点结果，
> **不是当前值**。当前实测：`python v2/tools/lock.py status` → **exit 1 / 8 MISMATCH**（差异含 `engine/timer.py`），
> `python -m pytest v2/tests -q` → **447 passed**。当前生效总裁决为 VERDICT-42（阶段 2 不通过 / 未验收 / 暂扣）；
> 阶段 1 的独立审核结论见 VERDICT-10（当时唯一阻断为事件 A 审批与凭证重出，未被推翻，也未重出过阶段 1 凭证）。
> 用语：造锁（`lock.py seal`）与用锁（`lock.py` / `status`）是两件事，见 `v2/spec.md` §10。
>
> **更正记录（2026-12-16，lead）**：本报告是阶段 1 的**时点快照**。文中「115 passed」「5/5 绿」均为阶段 1 当时口径。
> 截至 2026-12-16，全量测试已扩为 `pytest v2/tests -q` → **443 passed**（含阶段 2 新增的形态全空间、删除检验、
> 背压、模块开关、编译期消除、闸门同步可视化等用例），阶段 1 的 6 统一体链路结论不变。读本文请以本条为准，
> 勿把 115 当作当前全量数。

---

## 1. 启动命令

```powershell
python v2/cli.py apply       # 配置 → 阵法 → 色身 → 生成（GENERATED 头 + sha256）
python v2/cli.py check       # 阵 + 色身
python v2/cli.py verify      # R12 重生成哈希一致
python v2/cli.py run         # 引擎 + 显示终端
python v2/tools/evidence.py  # 采集六件事
python v2/tools/archive.py   # 全量归档
```

画布：`http://127.0.0.1:8787/?ws=8788`

## 2. 画布截图

![阶段 1 画布](canvas.png)

实时帧实测（WebSocket）：
- **5 张卡片全部绿色**：`src.bars` / `calc.ma20` / `sink.factor` / `meta.self` / `term.display`
- 计数持续增长：`src.bars in 21 out 14` → `calc.ma20 in 14` → `sink.factor in 8`
- 4 条连线（`market.bars`、`factor.ma20`、`meta.render.frames`、`engine.to_bus`）

## 3. 真实业务数据

`v2/artifacts/factor_ma20.jsonl`（46+ 行）：
```json
{"fill":20,"ma20":103.328456,"seq":19,"symbol":"SH000001"}
{"fill":20,"ma20":103.723354,"seq":20,"symbol":"SH000001"}
```
独立手算校验：`seq=19` 的 20 根均价 = **103.328456**，与引擎输出**精确相等**。

**激活 ≠ 计算**已验证：前 19 根 bar 激活算子但零产出，第 20 根才产出。

## 4. 测试输出

```
115 passed
```
| 文件 | 数量 |
|---|---|
| test_formation_block.py（违规拦截） | 37 |
| test_body_form.py（色身 C1–C10） | 13 |
| test_engine.py（引擎 5 件事） | 13 |
| test_env_rules.py（生活环境 T1–T7） | 18 |
| test_stage1_vertical.py（三统一体链路） | 18 |
| test_pipeline_e2e.py（端到端） | 12 |
| test_terminal_contract.py（终端只画像素） | 4 |

## 5. 六件事（5/5 绿，系统计算）

| 统一体 | C1 产物 | C2 哈希 | C3 测试 | C4 端到端 | C5 快照 | C6 删除检验 |
|---|---|---|---|---|---|---|
| src.bars | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| calc.ma20 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| sink.factor | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| meta.self | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| term.display | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |

进度：**5 / 5**

## 6. diff = 0 门禁（关键）

| 核心 | 阶段 0 | 阶段 1 | 结果 |
|---|---|---|---|
| 引擎总计 | 332 | **332** | ✓ 行数一致 |
| `engine/engine.py` | — | — | ✓ **sha256 与阶段 0 逐字节相同** |
| `engine/bus.py` | — | — | ✓ 逐字节相同 |
| 元统一体总计 | 429 | **415** | ✓ 减少（编排已移出） |
| 显示终端 | — | — | ✓ 4 个文件哈希未变 |

**`python v2/tools/lock.py` → 结界校验通过（阶段 1 时点；当前实测 exit 1 / 8 MISMATCH，见文件头时效声明）。**

## 7. 独立审核发现的重大缺陷（已修复）

审核工程师指出我此前上报“阶段 1 打通”时存在**结界旁路**：

> 业务统一体从未经过三层结界。`meta/runtime.py` 没有任何 `pipeline`/`formation`/`body_form` 导入，
> 实测 `assemble()` 放行 `ui={}` + 未声明流订阅。

修复：新增 `v2/runtime/spawn.py`（结界外编排），**先 `gate()` 过阵+色身，再 `assemble()`**。
实测该闸门已生效——它当场拦下了我自己配置里的 R14 违规（`engine.to_bus` 未登记生产者）。

## 8. 按审核意见回退的改动（全部）

| 改动 | 审核定性 | 处置 |
|---|---|---|
| 引擎 TimerEvent 直投注册者 | 真缺陷，但处方未经批准 | **回退**；改配置：`src.bars` 订阅 `engine.to_bus` |
| 引擎不动点循环 + `peek` | 设计失误，会静默丢事件（违 v22.0 E3） | **回退**；测试侧多步推进 |
| `meta/resolver.py` import 算子库 | 越界（违 v14.0 依赖白名单） | **改为只依赖 resource.protocol** |
| `meta/runtime.py` 实例化业务体 | 越界（违 v9.0 V14） | **移出到 `runtime/spawn.py`** |

`engine/engine.py` 现与阶段 0 **逐字节相同**。

## 9. 已知限制（不掩盖）

- 行情为**确定性合成序列**（`p = 100 + 0.35n + 2.4·sin(n/3)`），非真实行情源；阶段 3 接入真实数据。
- 一次 `step()` = 一轮投递（文档规定语义）；测试侧需多次 step 走完因果链——这是**文档的行为**，不是缺陷。
- 显示端仍为双端口（页面 8787 / WebSocket 8788）。
- `src.bars` 会收到其他统一体的 TimerEvent，在 fn 内按 `body_id` 过滤（v0.7 §3.7 激活与计算分离）。

## 10. 下阶段计划（阶段 2 · 协议全空间）

1. **30 种合法形态**逐一生成并跑通（F00/F16 两种非法必须被拒），每种附产物哈希；
2. 三种表示（元驱动/表驱动/bit 位）对同一配置给出同一形态号；
3. 快照恢复后继续跑、**回放字节一致**；
4. 定时序列两次运行一致（含边界：end_time 截断、多层嵌套定时）；
5. 门禁：六件事全绿、结界上锁（用锁校验 exit 0）、**引擎/元统一体/终端相对冻结锁零改动**（判据见 `v2/spec.md` §10）。
