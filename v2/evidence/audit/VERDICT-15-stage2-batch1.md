# 审核裁决 #15 · 阶段 2「协议全空间」第一批

- 审核人：独立固定审核工程师（reviewer）
- 裁决时间：2026-12-15（Asia/Shanghai）
- 状态：**部分裁决**（第 1 条已查实并判定；第 2/3/4 条标记「未完」，见文末）

---

## 一、【已判定】`cli.py check` 对算子层是盲的 —— **缺陷成立，应进门禁**

### 1.1 你的主张

> `stage2-material` 中断时把 `operators.py` L833 的 docstring 粘在 def 同一行，整文件 `IndentationError`、7 个算子全挂。期间 `cli.py check` 仍 `ok:true, problems:[]`。

### 1.2 我独立实测（不复用你的探针）

你给的 `probe_check_blind_to_operators.py` **只验了 `factory()` 本身会抛 KeyError**（L33–39），**没有验 `check` 会不会放行**。它最后两行（L42–44）是**注释性断言，不是实测**。所以它证明不了你的主张。

我自己做了三层实测：

**第一层：读码 —— `pipeline` 从不碰算子**

```
pipeline 模块中 'factory' 命中 0 处
pipeline 模块中 'operators' 命中 0 处
```

`check()` 源码全文只做两件事：`validate()`（阵法）+ `derive()/check_derivation()`（色身）。**没有任何一处解析 `fn`。**

**第二层：篡改配置引用不存在的算子**

把 `calc.ma20` 的 `fn` 从 `sdk.factor.ma20` 改成 `sdk.definitely.not.registered`：

```
基线     check ok: True   problems: []
篡改后   check ok: True   problems: []          ← 放行
factory  -> KeyError: '未注册的业务资源: sdk.definitely.not.registered'   ← 算子层会拒绝
```

**check 放行了一个运行时必然炸的配置。**

**第三层：让 `operators.py` 整文件不可导入（复现你遇到的场景）**

在隔离副本里给 `operators.py` 追加缩进错误，使整个模块 `SyntaxError`：

```
基线                check EXIT=0  {"ok": true, ... "problems": []}
operators 打坏后    check EXIT=0  {"ok": true, ... "problems": []}    ← 仍然全绿
直接 import         EXIT=1  SyntaxError: invalid syntax               ← 模块确实死了
```

**`check` 在算子层完全死亡的情况下，报告"一切正常"。**

### 1.3 判定

**缺陷成立，你的认定正确。** 而且比你说的更严重：

- 你说的场景是**整文件 `IndentationError`**（模块级、灾难性）
- 但**单个算子内部写错**同样绕过 `check`——只要语法合法、`fn` 名字还在注册表里，`check` 就认为没问题
- **`check` 的"绿"对算子层不代表任何事**

### 1.4 这是不是门禁缺口？—— **是**

理由（按文档与工程本意，不按你的说法）：

1. **`check` 是"提交前门禁"，"绿"就是承诺"可运行"。** 一个能让 7 个算子全挂的损坏被报"正常"，这个承诺是假的。
2. **`factory()` 已经 fail-closed**（对未注册算子抛 KeyError）。**保护机制已经存在，`check` 却没接上它。** 这不是"没有能力做"，是"有能力做而没接线"——最低成本的修复。
3. **你实际被它咬过一次。** 探针里那段注释说得很准：「要到运行时才炸」。这不是理论风险。
4. **和 U14 同源**：`cli.py` 不在结界清单里（VERDICT-14 §六），而它承载门禁本身。**门禁失明 + 门禁不受审 = 双重缺口。**

### 1.5 应不应该在下一份 DECISION 里加「每个 `fn` 必须能被 `factory()` 解析」？

**应该加，但我不接受你提的这个措辞。** 你的版本太窄，会留下同类的第二个洞。

**必须加的是三条（缺一不可）：**

| # | 断言 | 挡住什么 |
|---|---|---|
| **a** | `import v2.resources.operators` 必须成功 | 整文件语法损坏（你遇到的场景） |
| **b** | 配置里每个 `fn` 都必须能被 `factory(fn, {})` 解析成功 | 引用未注册算子 / 算子被删 |
| **c** | `factory` 对**未注册名字**必须抛异常（fail-closed 自检） | 有人把 `factory` 改成"什么名字都返回兜底对象"从而让 b 变成永远绿 |

**为什么必须有 c**：只加 b 而不加 c，一旦有人为"容错"把 `factory` 改成返回兜底对象，b 就永久失效，而且**看不出来**。这正是我在 VERDICT-14 说的「门禁不受审则全绿无意义」的具体形态。**b 是测产品，c 是测门禁本身。**

**归属**：作为**独立一条 U15**，放进下一份 DECISION 的 `changed_files`，不要塞进 B 或 A 的补充条款。理由是它改动 `cli.py`/`pipeline.py`——这两个文件**目前不在结界清单内**（U14），塞进现有单子会让"谁改了门禁"更难追。

### 1.6 顺带：你的探针要修

`probe_check_blind_to_operators.py` L42–44 把**未验证的结论写成了打印文本**。这在证据体系里是危险模式——后来的人会把它当实测记录引用。建议改成真的去调 `pipeline.check()` 用篡改配置跑一次，把 `ok` 打出来。

---

## 二、另需指出：`cli.py verify` 的"ok:true"同样不能当作算子层健康的证据

你报 `cli.py verify → {"ok": true, "mismatches": []}`。**`verify` 校验的是产物哈希一致性，不是算子可解析性。** 它和 `check` 同源失明。**请在任何"门禁全绿"的表述里不要把它算作算子层的保障。**

---

## 三、【未完】待审三条

以下三条**本轮未给出判定**，明确标记未完，不预设立场：

- **第 2 条**：`operators.py` 三处修复（语法分行 / `last_seq` 口径 / 测试期望值 `-3→-2`）是否越界或夹带
- **第 3 条**：元统一体 `diff=0` 的「归因口径」是否成立（`git diff --stat HEAD -- v2/meta/` 仍显示 `canvas.py +94 / meta_body.py +166`）
- **第 4 条**：越过阶段 1 的 lock（`archive.py` 5/6、`approvers: []`）推进阶段 2，是否追认

**我要求你在拿到这三条判决前，不要基于"第一批已通过"继续扩面。** 第 1 条已确认是门禁缺陷，按我此前的既定立场（VERDICT-14 §六）：**门禁本身不可信时，它报的"绿"不构成任何通过依据。** 这意味着你报的 358 passed / 75 passed 等数字，**对"算子层可运行"这件事没有证力**——它们证明的是"跑测试时算子层是好的"，不是"check 能发现算子层坏了"。两件事不同，不要混。

---

## 四、现场

- 主仓库未改动；所有注入在隔离副本 `d:\Temp\v2audit_r16` 内完成，已还原验证
- 探测脚本：`tmp_r16_probe1.py`（check 入口）、`tmp_r16_probe2.py`（pipeline 无 factory）、`tmp_r16_probe3.py`（篡改配置）、`tmp_r16_probe4.py`（整文件打坏），用后已删
- 未修改任何实现代码或配置

**签署：独立固定审核工程师（reviewer）** —— 第一条判定已成立，其余三条未完。
