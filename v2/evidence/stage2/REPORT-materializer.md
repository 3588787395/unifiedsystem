# 阶段 2 · 物化统一体 materializer 交付报告

覆盖：**S8 快照重放字节一致**、delta→snapshot、无 UI 可跑、S13 无时钟依赖
依据：`docs/deepseek_txt_20261211_dccfef.txt` L162（ST2 2.3 materializer）

---

## 0. 交付归属与主代理补记（必须读）

本报告的配置、实现、测试**由子代理 `stage2-material` 产出**。但该子代理**连续 5 次中断，一次都没有落盘报告**，且退出前把 `v2/resources/operators.py` 写坏（见 §5）。测试文件 `v2/tests/test_materializer.py` 已由它写完（11 个用例），是中断前的有效产物。

主代理（lead）在本环节做的是：定位并修复 `operators.py` 的语法损坏、定位并修复 `last_seq` 真实缺陷、纠正测试里一处写错的期望值、跑完全部验收、写本报告。**没有重写任何配置和算子实现。**

---

## 1. 形态号

| 体 | state16 | subscribe8 | produce4 | timer2 | children1 | 合计 | 形态 |
|---|---|---|---|---|---|---|---|
| `materializer` | ✓ 16 | ✓ 8 | ✓ 4 | — | — | **28** | F28 有状态算子 |
| `delta.gen` | ✓ 16 | ✓ 8 | ✓ 4 | ✓ 2 | — | **30** | F30 有状态定时算子 |

`cli.py check` 实测返回一致：`"materializer": "F28"`、`"delta.gen": "F30"`。

**不加定时器的理由**（配置注释原文）：物化的节律由 delta 到达决定，「没有 delta 就没有新快照」；加定时器会出现「无事发生也产出」的空转，且状态推进依赖定时边界、与「快照恢复后重放字节一致」相互纠缠。**不加 children 的理由**：实体表是本统一体自己的一份 state，不是内聚子体；加子体只增加一份要分别快照的状态，不增加能力。

`materializer` 的 fn `sdk.materializer.store` 内部**不读时钟、不用随机数、不把已产出快照放进 state** —— 这三条任何一条被破坏，「恢复后再跑」都会与「一口气跑到」分叉，S8 随即不成立。测试 `test_delta_math_is_pure_integer_and_clock_free` 与 `test_body_has_no_timer_and_no_children_so_it_needs_no_clock` 分别钉住前一条与后两条。

---

## 2. 产物哈希（两套哈希不是一回事）

`pipeline.py:70` 写在产物里的是**内容哈希** = `sha256(hash 行之前那段 source 字节)`，`verify` 校验的就是它。整文件 sha256 多含末尾 `hash:` 行，所以不同。

| 产物 | 内容哈希（内嵌 `hash:`，verify 校验对象） | 整文件 sha256 | 字节 |
|---|---|---|---|
| `materializer.generated.txt` | `93a6535f375441b0dcd51a821c80224e249ef0b740cf50b880d123290f5b78d3` | `519d621267638c0f95709bb2c45e0b60290d6c69d4780b9738b6a5184d3b1074` | 944 |
| `delta.gen.generated.txt` | `c9f651784febee73c221596b97e53f8111ee9eb12fe69c6c04aa363920eaa011` | `82c1fcff2dd909a16d315a044cabbb3f16eaa7d32cac8e660e0415f82b595868` | 1044 |

`python v2/cli.py verify` → `{"ok": true, "mismatches": []}`

---

## 3. S8 快照重放字节一致（三条独立路径，原始输出）

「相等」这句话在本报告里只有一个含义：**两个 sha256 十六进制串逐字符相同**。不是结构相等、不是字段数相等。

### 3.1 fn 层：直跑 12 条 delta  vs  跑到 6 条取快照 → 回灌 → 再跑 6 条

```
[S8] 直跑 12 条        store sha256 = ce0eab2a4215623d5d1cfc154628c8fe1987ae11d8b095d9e81d086fc8bfbf0b
[S8] 快照+重放 6+6     store sha256 = ce0eab2a4215623d5d1cfc154628c8fe1987ae11d8b095d9e81d086fc8bfbf0b
[S8] 相等 = True
```

### 3.2 真引擎：直跑 4 拍  vs  2 拍 → engine 快照 → restore → 再 2 拍

走 `v2/engine/` 的真实快照与恢复路径，不是测试自造的 state 副本。

```
[S8-引擎] 直跑 4 拍               materializer.state sha256 = 85d68908507cd51b6e8447be63454b8d9507866644281326c8bc99a8748a2b68
[S8-引擎] 2 拍→快照→restore→2 拍  materializer.state sha256 = 85d68908507cd51b6e8447be63454b8d9507866644281326c8bc99a8748a2b68
[S8-引擎] 相等 = True
```

### 3.3 记录汇：重放后被重新收到的载荷串

比对落点是**记录汇自己重新收到的载荷串**，不是测试另外攒的一副本 —— 否则比对的是测试的手艺，不是系统的回放能力。

```
[S8-引擎] 记录汇帧数 4 vs 4
[S8-引擎] 记录汇载荷串 sha256 = 10feee980c6894664ebb26d0dad9573e576dd02a16396c2f68f162f974f318ec
                              vs 10feee980c6894664ebb26d0dad9573e576dd02a16396c2f68f162f974f318ec
```

---

## 4. 确定性与手算一致

```
[确定性] 第一次 store sha256 = 82ecc7c5f5f47ee5074db7a5c03fb1a7553c9f06e4ac61211308906828be1ef2
[确定性] 第二次 store sha256 = 82ecc7c5f5f47ee5074db7a5c03fb1a7553c9f06e4ac61211308906828be1ef2
[确定性] 倒序输入 store sha256 = 28c68f1b54533ed43182339e4abe825e4fb46b57c88d52bc83922df900c359a7
```

同输入两次同哈希；输入倒序则哈希改变 —— **结果只由输入决定**（对输入敏感，不是常数）。

手算校验（`test_delta_accumulation_matches_hand_computed_store_and_snapshot`）：

```
total_balance = 54 + 0 = 54
total_qty     = 21 + 0 = 21
mean_balance  = 54 // 2 = 27
handover      = 54*21 + 0*0 = 1134
```
全部为整数精确相等，**无任何浮点容差**。

---

## 5. 主代理在本环节修复的 3 项（附根因）

### 5.1 `operators.py` 语法损坏（阻断级）

子代理中断时把 docstring 粘在了函数签名同一行：

```
def make_materializer(...) -> Callable[..., Any]:    """统一体物化器（...
    every = max(1, int(snapshot_every))     ← IndentationError: unexpected indent
```

后果：`v2/resources/operators.py` 整文件无法 `ast.parse`，**任何算子都解析不了**。

**值得记录的缺陷**：`python v2/cli.py check` 在此期间仍返回 `ok: true` —— 因为阵法校验不导入算子模块。即**门禁对算子层损坏是盲的**。此问题不在本任务范围，已记录待审。

修复：签名与 docstring 分行。修复后 7 个算子全部可解析（`sdk.source.tick_bars` / `sdk.factor.ma20` / `sdk.sink.factor_file` / `sdk.pool.timed_delay` / `sdk.delay.feedback` / `sdk.materializer.store` / `sdk.delta.gen`）。

### 5.2 `last_seq` 永远停在 -1（真实缺陷）

同一段代码对 `op` 的来源用了两套口径：
```
L884:  op = event.get("op") or payload.get("op")    ← 读的时候两个来源都认
L888:  if event.get("op") is not None:              ← 写的时候只认信封顶层
```
`EntityDelta` 契约（`v2/config/events/entity_delta.yaml`）未把 `op` 规定为信封顶层字段，实际 delta 把 `op` 放在 payload 内 → 条件恒假 → `state["last_seq"]` 恒为 -1，与 `applied`/`emitted` 同时推进的事实矛盾。

修复：`if op is not None:`（复用 L884 已解析好的同一个 `op`）。

### 5.3 测试期望值写错（不是实现错）

原断言认为「第 3 条快照只有 A」。实际 `_store_apply` 对非 `remove` 的 op **一律「未见即建」**（L798–800，balance=0/qty=0），`touch` 只更新 `last_tag`。所以第 2 条 delta `touch B` 已使 B 入表，第 3 条 `remove C` 只删 C。

实现是对的，断言错了。已改为期望 A+B 两体，并把 `mean_balance` 期望从 `-3` 修正为 `-2`（`-3 // 2` 在 Python 里向负无穷取整）。**修改理由已写在测试注释里，不是为了让测试变绿而调参。**

---

## 6. 验收（原始输出）

```
$ python v2/cli.py check
{"ok": true, "rules": [], "problems": []}          → "materializer": "F28", "delta.gen": "F30"

$ python v2/cli.py verify
{"ok": true, "mismatches": []}

$ python -m pytest v2/tests/test_materializer.py -q
11 passed in 27.31s

$ python -m pytest v2/tests -q          （全量）
358 passed in 126.41s (0:02:06)

$ python v2/tools/loc.py
  OK  engine       332 行  常数(无死数)
  OK  meta         597 行  ≤660
  OK  seed         157 行  ≤800
  OK  formation    210 行  ≤300
  OK  body_form    104 行  ≤200
  OK  stub          27 行  ≤100
```

11 个用例，无 `skip` / `xfail` / 空断言。

---

## 7. 边界

- `v2/engine/`：本任务零写操作，`loc.py` 实测 332 行常数。
- `v2/meta/`：本任务**零写操作**。`git diff` 非空的那 248 行（`canvas.py` +94、`meta_body.py` +166）是本任务开始前就存在的他人工作（DECISION-B UI 强制可视化），不是本任务产生。故 ST2「元统一体 diff=0」只能以**归因口径**（本任务新增 0 行）成立，全局 `git diff=0` 不成立。
- 未改 `v2/locks/`、`v2/core/protocol.py`、`v2/tools/verify_staged.py`。
- 未手改任何 `*.generated.txt`（R12）；§2 两份产物由 `cli.py apply` 重新生成。
- `v2/artifacts/` 中 5 个原有产物显示为 M，原因是 CRLF→LF 的重新生成（内容哈希未变，实测 `src.bars` 前后均为 `4183cc85…`），属上一轮 `generate(newline="")` 修复生效的预期结果。实测全部 12 份产物 CRLF=0。

---

## 8. 引用约束总表条目

- **T4**「回放一致：同快照 + 同事件重放 → 字节一致」（v11.0 E17 / v12.0 R10 / v22.0 S6）→ §3 三条路径
- **S8** 快照重放 → §3
- **S15** 无 UI 可跑 → `test_runs_with_engine_none_and_no_ui_state`
- **S13** 无时钟依赖 → §1 末段、§4
- **R12** 重生成哈希相等 → §2、`test_artifacts_exist_and_verify`
- **R14** 阵法和色身 → `test_config_passes_formation_and_body_form`
