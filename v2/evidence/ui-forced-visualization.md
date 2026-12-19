# UI 强制可视化 · 交付说明（**时点文档；交付物未验收，审批单 B 未签署**）

> **口径声明（2026-12-18 reviewer 标注）**：本文件写于 2026-12-14 前后，标题原为「交付说明（待审批）」。
> 按 `v2/spec.md` L3–5，**审批是完成后的结论事件，不是开工前置**；此处记的是**治理欠账**（`DECISION-B` 的 `approvers: []`），不是停工理由。
> 当前事实：`DECISION-B` 仍 `pending`；用锁校验 `python v2/tools/lock.py status` = **exit 1 / 8 MISMATCH**（差异含 `engine/timer.py` 等，见 `v2/spec.md` §10 与 `v2/evidence/audit/README.md`「当前状态」）。
> 生效总裁决：VERDICT-42 —— 阶段 2 不通过 / 未验收 / 暂扣。造锁（`lock.py seal`）与用锁（`lock.py` / `status`）是两件事，不得混说。

用户指令：**"人类只有 UI 强制可视化达成，才可审核"**（铁律 §四）。
本文件说明 UI 强制可视化当前达成了什么、如何验证、以及为什么还不能提交。

---

## 1. 达成了什么

### 1.1 六件事逐项上卡

每张卡片下方恒有 **6 个格子**，上下标：

```
card.<id>.six.0  C1产物✓
card.<id>.six.1  C2哈希✓
card.<id>.six.2  C3测试✓
card.<id>.six.3  C4端到端✓
card.<id>.six.4  C5快照✓
card.<id>.six.5  C6删除✓
```

颜色严格映射真值（实测）：

| 证据状态 | 六格颜色 | 卡片边框 |
|---|---|---|
| 六件事全过 | 六绿 `#2ecc71` | 绿 |
| 仅 C3 未过 | **第 3 格红** `#e74c3c`，其余绿 | 红 |
| 无证据 | 六灰 `#4a5568` | 灰 |

**缺证据也画出来**（灰），不藏——这是"画布上看不到 = 不存在"的反面要求。

### 1.2 点开卡片看详情

数据源在元统一体 `MetaBody.detail_for(body_id)`，终端只转发。实测返回 13 行：

```
形态 = F30 有状态定时算子
角色 = 行情源
fn   = sdk.source.tick_bars
in / out = 270 / 173
C1产物 = ✓ 通过
C2哈希 = ✓ 通过
...
产物 / 产物哈希 / 已投递流 / 删除影响
```

### 1.3 协议表视图

右上角按钮 → `MetaBody.protocol_table()`：**R1–R16 共 16 条 + 32 形态（含 F00/F16 两个非法）**。
人可在界面上核对规范本身，不必翻文档。

### 1.4 终端不计算

`ExportSink.respond()` 只把请求交给 `bind_source` 注入的数据源，自身不做任何判断
——符合 v24.0 §7.2「显示终端只画像素」。

---

## 2. 如何自己验证（不必读代码）

```powershell
cd F:\Downloads\allsystem\unifiedsystem
python v2/cli.py run
# 打开 http://127.0.0.1:8787/?ws=8788
```

界面上应看到：
- 5 张卡片，每张下方 6 个格子
- 右上角「协议表 R1–R16 / 32 形态」按钮
- 点任意卡片 → 右侧弹出该卡详情
- 鼠标滚轮缩放、拖拽平移（世界坐标无穷画布）

自动化证据：
```powershell
python -m pytest v2/tests/test_ui_visualization.py -q   # 10 passed
python v2/evidence/audit/acceptance/run_acceptance.py A-20261214-UI .  # 19/19
```

---

## 3. 为什么还不能提交

UI 实现改了 5 个**结界文件**：

| 文件 | 组 | 行数变化 |
|---|---|---|
| `v2/meta/canvas.py` | meta | 六格渲染 |
| `v2/meta/meta_body.py` | meta | detail_for / protocol_table |
| `v2/terminal/server.py` | terminal | 请求转发 |
| `v2/terminal/static/index.html` | terminal | 面板与按钮 |
| `v2/terminal/static/terminal.js` | terminal | 点击/协议表渲染 |

按 v14.0 §2.6 / v22.0 Y4，结界改动需 **≥2 名非作者人类审批**。实现者不得自批。
（**2026-12-18 注**：这是**治理约束**，不是开工前置；审批是完成后的结论事件，见 `v2/spec.md` L3–5。）

当前门禁状态（**2026-12-14 时点实测**，非当前值；当前值见 `v2/spec.md` §10 与 `v2/evidence/audit/README.md`「当前状态」：exit 1 / 8 MISMATCH）：
```
$ python v2/tools/lock.py
结界校验失败：
  - meta/meta/canvas.py
  - meta/meta/meta_body.py
  - terminal/terminal/server.py
  - terminal/terminal/static/index.html
  - terminal/terminal/static/terminal.js
exit=1
```
（该输出是**用锁校验**：只读比对，不写锁。造锁是 `python v2/tools/lock.py seal`，两件事。）

审批单已就绪：`v2/locks/decisions/DECISION-B-ui-forced-visualization.json`
（`status: pending`、`approvers: []`、`sha256_after` 已填实际值）

**签署所需**（与事件 A 相同结构）：
- `status: "approved"`
- `approvers`: 两名互不相同、且都不是 `lead` 的人类
- 确认 `sha256_after` 五个哈希与实际文件一致

---

## 4. 已提交部分（不触结界）

`0e03ddb v2(test): UI 强制可视化测试 + 验收器场景隔离`
- `test_ui_visualization.py`（10 项）
- 验收器场景隔离修正（修复后 19/19，此前 15/18）
- 提交前验证：pytest 274 passed

---

## 5. 未签署清单（两件，同一处境；旧标题「待审批清单」）

| 单 | 内容 | 状态 |
|---|---|---|
| `A-form-bit-order` | `core/protocol.py` 形态号位序修复 | pending（审批位未签署） |
| `B-ui-forced-visualization` | UI 强制可视化 5 文件 | pending（审批位未签署） |

两单的 `approvers` 均为 `[]`（缺第二名非作者人类审批人）。**这是治理欠账，不是开工前置、也不是技术阻断**（`v2/spec.md` L3–5）；按 `v2/spec.md` §10，交付物是否达标看结果证据，当前结论见 VERDICT-42（阶段 2 不通过/未验收/暂扣）。
