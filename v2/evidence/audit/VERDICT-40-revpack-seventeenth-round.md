# VERDICT-40 · revpack 第十七轮边界复核

- 审阅人：reviewer（独立审核员）
- 审阅时段：2026-12-18 14:00–14:25（+08:00）
- 范围：核验 lead 对 VERDICT-39 三条缺口的补登记、补证与「十七轮边界干净」主张。
- 方法：独立读取盘面，测量字节 / 行数 / sha256 / mtime，复跑 p24；未修改任何被审工件、锁、审批单或实现文件。

---

## 一、总体裁决

**判定：边界硬闸门通过，但十七轮送审登记仍未达到“干净”标准，暂不通过（登记勘误未闭合）。**

已确认的正面结果：

- `operators.py` 确实不在 seal.lock 的 23 文件封存集合中；锁、DECISION、PENDING、正式 `lock.py`、8 个冻结文件、引擎、HEAD 和提交边界均未被本轮补正改变。
- p24 独立重跑 exit 0：`cli check` / `cli verify` 均绿；`lock.py status` 仍 exit 1、8 个 MISMATCH 且清单相同。
- raw/54–61、p23/p24、PACK、REVSION、AUDIT-PAGE 的大部分尺寸、行数、sha 与新增登记一致；终版渲染 raw/61 的 33132 / 13 / 13 / pageerror 0 可复核。
- 阶段 2 测试文件均早于 F5 时间存在，并且若干文件引用 `make_pool`、`make_delay`、`make_materializer`、`make_dashboard_view` 等函数，支持“阶段 2 实现不是 F5 当场新写入”的实质性解释。

仍未闭合的两个登记事实错误：

1. PACK §10.4 第 23 条及 REVSION §20 把 HEAD 版 `operators.py` 登记为 **121 行 / sha `b520385896a10aa9eedb46f3c6ee0f1826bc8e1e3e0640d29946f325e2f01853`**。独立执行 `git show HEAD:v2/resources/operators.py` 得到：
   - **145 行总行数**（其中 121 行非空）；
   - 6387 B；
   - **sha256 `65076889e7be79b7892c5634e914673b576d4e9d02a0bdd320c3de23a61a34d1`**。
   仓库内容和当前包中均找不到 `b5203858…`。因此 121 行只能解释为“非空行数”，而登记的 sha 仍是错误值。

2. `REVSION-24.md` 中 raw/57 的 sha 文本包含 ASCII form-feed 控制字符：实际字节为 `0c 61 37 35 38…`，即 `\fa758…`，不是正确登记的 `fa758a7c127913bc2270df4b34264899fd7d1e93013df7efa0eb154116636be6`。该文件共发现 2 个 form-feed；PACK 中 raw/57 的 sha 是正确的。故“PACK/REVSION 三件同步”目前不成立，虽不影响 raw/57 原件本身。

---

## 二、新增工件独立测量

| 工件 | 实测 | 结果 |
|---|---:|---|
| raw/54 `54-path-anchor-fix.txt` | 1652 B / 28 行 / `62d58d473e4dff7e0a8e04f098413ab66f30908d1d361c8d2ac6539e8140b3d1` | 与登记一致 |
| p23 | 4653 B / 125 行 / `8a98a3547da815857b0c9bd228573ae0aa2a0bde3a18b2414e36e930df699b05` | 与登记一致 |
| raw/55 `55-verify-after-path-anchor.txt` | 1356 B / 36 行 / `eb9805b3d9fe87d0d3d331e222eb747f78ad9dcacc541600464ae088676a3e18` | 与登记一致 |
| p24 | 3750 B / 97 行 / `66f0e330e1bea2d56e83cc72b327e9cf9e87671360efd0615c4e104c630dbbf9` | 与登记一致 |
| raw/56 | 3031 B / 49 行 / `96315dae2db0ee1dc184b0fcb07e6dfc4635721ae2c6a65519c80c9f0427cdea` | exit 1，442 passed + 1 failed |
| raw/57 | 823 B / 14 行 / `fa758a7c127913bc2270df4b34264899fd7d1e93013df7efa0eb154116636be6` | exit 0，443 passed |
| raw/58 | 2059 B / 39 行 / `980841701add8610078e3599436da7509ac78cf1f9306d0a8033761f2a7ee4ad` | 中间渲染 |
| raw/59 | 2059 B / 39 行 / `c09f826c19a51343a9c57b579df18fd6cf8e5bae4d2095dd57ffa9d38c79afeb` | 中间渲染 |
| raw/60 | 2059 B / 39 行 / `d7910d1205072bb274596166f2747e14af259ba32de38eadd22850545142609` | 中间渲染 |
| raw/61 | 2059 B / 39 行 / `5cb1aacef861e70fe0718efa1bf86ff7d775b3a3f2323626fd1ec6656704ab23` | 终版渲染 |

实际文件名为 `55-verify-after-path-anchor.txt`、`56-pytest-after-path-anchor.txt`、`57-pytest-clean-rerun.txt`；与 lead 的简称不同，但内容与登记对应。

---

## 三、p24 独立复跑

独立执行 `v2/evidence/revpack-20261216/probes/p24_verify_after_fix.py`，结果：

- `cli check`：exit 0，`ok=True`，rules=0，forms=16；
- `cli verify`：exit 0，`ok=True`，mismatches=[]；
- `lock.py status`：exit 1，8 个 MISMATCH，逐项仍为 timer、assemble、canvas、meta_body、formation、server、index.html、terminal.js；
- `operators.py` 不在 23 文件封存集；
- 探针最终 exit 0。

因此 F5 修复的路径回归和封存边界结论可复现；它不等于阶段 2 已验收，也不改变锁红状态。

---

## 四、operators.py 归属证据的边界

工作树版实测：1277 行 / 68029 B / `36cfaff81d65e1ddc42e68b9fe30c4a61aa2cfc49d76c5435e837914c59eed36`，mtime 13:25:55；工作树 diff 为 1133 insertions / 1 deletion。HEAD/index 基线实际均为 145 行 / 6387 B / `65076889…`。

阶段 2 测试文件的 mtime 早于 F5：例如 `test_materializer.py` 12-15 08:02、`test_dashboard_view.py` 12-15 13:18、`test_signal_pool.py` 12-15 03:50、`test_stage2_delay_feedback.py` 12-16 01:48；它们分别引用阶段 2 算子函数。该证据支持“1122 行阶段 2实现早已存在于工作树”的归属说明。

但是，当前盘面没有一个 F5 前的 `operators.py` 字节快照或 hash，不能逐字证明 1122 行中的每一行在 13:25:55 前已存在。故本裁决接受其**实质性前置证据**，不把它升级为已证实的逐字时间事实。

另：lead 说阶段 2 实现被 `runtime/spawn.py` / `pipeline` 引用；本次按函数名独立搜索，确认未在这两个文件中找到这些具体函数名；确认的是阶段 2 tests 的引用。该措辞应收窄为“被阶段 2 tests 引用”，或提供直接调用证据。

---

## 五、同步文件与自指

实测三件同步文件：

- PACK：111777 B / 582 行 / `e151a467bfda0e68cb52b134d415f1db4c8f419730597a43a904718ac7f241bc`；自身 sha 未嵌入；
- REVSION-24：69549 B / 298 行 / `5810be9725a012b11bfb4095235abc54742464717e970628521b70c6a4c1d3b2`；自身 sha 未嵌入，但含 2 个 form-feed；
- AUDIT-PAGE.html：73954 B / 375 行 / `b22a8fbcd27f46302c3376408ed4aa5a27b1f8ac8f0290c1910a03074cb48edb`；自身 sha 未嵌入。

自指检查通过不代表内容无误；本轮 REVSION 的两个控制字符和 HEAD 错误 sha 仍须修正。

---

## 六、受保护边界

实测以下文件的 mtime/内容摘要在补正后未变化：

- `v2/locks/seal.lock.json`：2318 B，15:05:32；
- `v2/locks/PENDING-APPROVALS.json`：1664 B，02:27:39；
- `v2/tools/lock.py`：21266 B，18:08:31；
- 8 个冻结文件仍保持原 mtime；
- HEAD 仍为 `84d8786d6f71187d2a5e7789d5ea62717f2774e0`；
- 2026-12-18 起无新提交。

`git status` 的已有修改仍存在，包括冻结文件、PENDING、operators.py 等；本次没有把它们误判为“干净工作树”。“受保护边界未变”和“送审登记无勘误”是两个不同结论。

---

## 七、最终裁决与要求

1. **F5 路径修复及 p24 回归：通过。**
2. **raw/54–61 补登记的原件测量：通过。** raw/56 的负载失败、raw/57 的干净重跑均如实记录；不据此宣称阶段 2 已验收。
3. **受保护锁/冻结/审批边界：通过。**
4. **十七轮“边界干净”总判定：未通过。** 原因是 PACK/REVSION 新增登记包含错误 HEAD sha，且 REVSION-24 含两个 form-feed 控制字符造成 raw/57 sha 损坏；同时 operators.py 的“逐字前置存在”仍无快照证明，runtime/spawn.py/pipeline 引用说法未被复现。
5. 修正前置：
   - 用实测 HEAD 值替换错误登记：145 总行 / 121 非空行 / 6387 B / sha `65076889e7be79b7892c5634e914673b576d4e9d02a0bdd320c3de23a61a34d1`；
   - 清除 REVSION-24 中两个 form-feed，并恢复 raw/57 正确 sha；
   - 将 operators.py 归属表述限定为“阶段 2 测试等在先证据支持”，不要写成已有逐字快照证明；若要保留 runtime/spawn.py/pipeline 引用，补充实际调用位置。

在上述勘误完成并重新测量三件同步文件前，我不把十七轮标为边界干净通过。

---

## 八、审核披露

本轮只新增本 VERDICT-40 和 `v2/evidence/audit/tmp/m40a.py`–`m40f.py` 只读测量脚本；未改 PACK、REVSION、AUDIT-PAGE、raw、probe、实现、锁或审批文件。p24 复跑为只读，未写真实锁。
