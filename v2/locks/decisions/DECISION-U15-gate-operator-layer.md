# DECISION-U15 · 门禁接入算子层（check 增加算子可解析性校验）

- 立单人：lead
- 状态：**pending**（审批位未签署；按 `v2/spec.md` L3–5 审批是完成后的结论事件，不是开工前置。**2026-12-18 实测：代码已实现**，见 §6）
- 依审核裁决：`v2/evidence/audit/VERDICT-15-stage2-batch1.md` §1.5
- 关联：U14（`cli.py` / `pipeline.py` 不在结界清单内，却承载门禁本身）

## 1. 要解决的问题（实测，非推断）

`v2/evidence/audit/probe_check_blind_to_operators.py` 全部为实测输出：

```
pipeline.py 中 'factory' 命中数   = 0
pipeline.py 中 'operators' 命中数 = 0

基线                                   check ok = True
把 calc.ma20 的 fn 改成
  sdk.definitely.not.registered        check ok = True     ← 放行
同一名字调用 factory                    KeyError '未注册的业务资源: sdk.definitely.not.registered'
```

事实：

1. `pipeline.check()` 全程不 import、不解析、不调用 `operators`（源码内 `operators` 出现 0 次、`import ast` 出现 0 次）。
2. 因此 `operators` 模块的任何状态 —— 整文件语法损坏、单个算子写错、`fn` 引用未注册的名字 —— **都不会反映到 `check` 的 `ok` 上**。
3. 本轮实际被咬：`stage2-material` 中断时把 `operators.py` L833 的 docstring 粘在 `def` 同一行，整文件 `IndentationError`、7 个算子全挂。**期间 `cli.py check` 返回 `ok:true, problems:[]`。**
4. `cli.py verify` 的 `ok:true` 同样不构成算子层证据 —— 它校验的是产物哈希一致性，与 `check` 同源失明。
5. 保护机制已经存在且 fail-closed（`factory()` 对未注册名抛 `KeyError`），**`check` 只是没接上它**。

## 2. 变更内容（三条，缺一不可）

审核裁决要求的三条断言。**b 是测产品，c 是测门禁本身。**

| # | 断言 | 挡住什么 |
|---|---|---|
| **a** | `import v2.resources.operators` 必须成功 | 整文件语法损坏 |
| **b** | 配置里每个 `body.fn` 都必须能被 `factory(fn, params)` 解析成功 | 引用未注册算子 / 算子被删 |
| **c** | `factory` 对**未注册名字**必须抛异常（fail-closed 自检） | 有人把 `factory` 改成返回兜底对象，使 b 永久变绿且看不出来 |

## 3. 拟改动的文件

- `v2/pipeline.py`：新增算子层校验，并入 `check()` 的 `ok` 计算
- `v2/cli.py`：`check` 子命令输出增加算子层结果
- 新增 `v2/tests/test_gate_operator_layer.py`：a/b/c 三条各自的测试（含注入式反例）

**不动**：`v2/engine/`、`v2/meta/`、`v2/locks/`、任何 `*.generated.txt`、`v2/core/protocol.py`。

## 4. 影响面

- 现有 14 个统一体的 `fn` 全部已注册（实测 `factory()` 全部可解析），因此本变更**不会让当前 `check` 从 ok 变不 ok**。
- 但会让「配置引用未注册算子」与「operators 整文件损坏」从**运行时炸**提前到**提交前拒绝**。
- 三个已有子代理曾在此盲区上踩过坑，本变更属返工防护。

## 5. 为什么要单独立 U15 而不是塞进 A/B

`cli.py` / `pipeline.py` 不在结界清单内（U14），它们承载门禁本身。塞进现有单子会让「谁改了门禁」在审计时更难追。独立立单后，`git log` 能直接指到这条变更及其审批人。

## 6. 未做的事

- ~~**未实现**：本单是提案，代码尚未写。实现须等审批，或由所有者明确指示先做后审。~~
  **已过期（2026-12-18 实测复核）**：代码**已实现** —— `v2/cli.py` 含 `_operator_layer_check(config, operators_path=None)`（L63–110，L109 接入 `check`），`v2/tests/test_gate_operator_layer.py` 4 passed，`python v2/cli.py check` 输出 `operator_layer: {ok: true, errors: [], checked: 14}`（exit 0）。
  本条原写「实现须等审批」属旧口径：按 `v2/spec.md` L3–5，审批是**完成后的结论事件**，不是开工前置。本单 `status` 仍为 `pending`、`approvers` 仍为 `[]` —— 这是**治理欠账**（未签署），不阻断实现侧工作。
- 未把 `verify` 的 `ok:true` 重新表述为算子层保障（审核 §二）；已在 `GATE-STATUS.md` 中更正表述。

## 7. 审批位

| 角色 | 姓名 | 结论 | 时间 |
|---|---|---|---|
| 审批人 1 | — | 待填 | — |
| 审批人 2 | — | 待填 | — |

`approvers: []` —— 未签署（**不是「未开工」**：代码已实现，见 §6 更正）。lead 不自批。
