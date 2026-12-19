# 审核裁决 #16 · L357 三层断言与背压

- 审核人：独立固定审核工程师（reviewer）
- 裁决时间：2026-12-15（Asia/Shanghai）
- 对应：`v2/tests/test_dashboard_view.py` L553–598、`dashboard_view/body.yaml` §背压

---

## 一、结论先行

| 问题 | 判定 |
|---|---|
| 三层断言是否**放宽**了 L357？ | **不是放宽**。覆盖面干净、无漏检，比原断言更强。 |
| 三层断言是否**足够敏感**？ | **不够**。它对视图产生的副作用不敏感，目前证不了同源。 |
| L357 这一项状态 | **未成立（未证）**。不是失败，是无证。 |
| 子代理「drop 会破坏同源、已改 block」 | **该因果链不成立**，且根因比你说的更深：**该字段是死字段**。 |

---

## 二、覆盖面：不是放宽

我实测两臂：

```
有UI 体数: 14   无UI 体数: 13   两臂共有: 13
仅无UI臂有: []        仅有UI臂有: ['dashboard_view']
断言实际覆盖 11 个业务体
被排除: ['dashboard_view', 'meta.self', 'term.display']
no_ui 有 'dashboard_view': False
对称差减去 VIEW 后: 无
```

`business = (ui_b & no_b) - {VIEW} - mirror` **没有漏检**。无 UI 臂本来就没有视图体，取交集正确；其余 11 个体全部纳入逐字节强断言。Plus ledger 反向鉴别臂。

**原断言「配置里不许出现视图」确实自相矛盾**——`meta.self`/`term.display` 是配置镜像，多一个体它们必然变。把它拆成「11 个业务体逐字节一致」+「2 个镜像差异集合精确锁死」，**比原断言更严格**，因为这些镜像的差异被从"随便变"收紧为"只能差 dashboard_view 这一项"。

**判定：这是查清后的收紧，不是放宽。**

---

## 三、敏感性：不够——这是真问题

我做了破坏性验证，而不是只看它绿。

### 3.1 全 8 处 block → drop，断言照样过

```
基线              1 passed
全部改 drop       1 passed   ← 漏过
```

### 3.2 加大事件量也分不出来

我逐级加压，直到 event 数远超容量：

```
ticks=8   事件数=92     block==drop: True
ticks=17  事件数=218    block==drop: True
ticks=32  事件数=441    block==drop: True
ticks=64  事件数=921    block==drop: True
ticks=128 事件数=1881   block==drop: True
```

**排除了你说的场景 (a)「事件量未达容量」。** 1881 远超 64，依然无差异。

### 3.3 真根因：`subscribe` 里的 `backpressure` 是**死字段**

这是你没查到的一层。逐字证据：

**`Bus.subscribe` 签名只有两个参数：**
```python
def subscribe(self, body_id: str, stream_name: str) -> None:
    if stream_name not in self.streams:
        raise KeyError(f"订阅未声明流: {stream_name}")
    self.subscriptions.setdefault(stream_name, [])
    if body_id not in self.subscriptions[stream_name]:
        self.subscriptions[stream_name].append(body_id)
```
**没有 `backpressure` 参数，也没有任何代码读它。**

**背压真正挂在流上，不在订阅者上**（`bus.py` L61–62, L30–35）：
```python
backpressure=contract.get("backpressure", "block"),
capacity=int(contract.get("capacity", 1024)),
...
if len(self.buffer) >= self.capacity:
    if self.backpressure == "drop": ...
```
`Bus.declare()` 从 **stream contract** 取 `backpressure`/`capacity`。视图 `subscribe` 条目里的 `backpressure` **全仓库无人读取**。

**所以：把视图的 8 处 block 改成 drop，改的是一个从不被读的字段，行为当然一模一样。** 这不是测试不敏感的问题——**是这个配置项根本没有接通**。

### 3.4 但「block 比 drop 安全」的依据也因此不成立

`body.yaml` §背压 那段注释（L84–95）写的因果——「视图用 drop 会抢走事件、卡住本 step 其它投递」——**在代码里找不到落点**，因为该字段不被读。子代理的说法和你的转述，都是基于一个未接通的字段编出的因果。

**注意：这不等于背压设计整体是坏的。** `Bus` 的 `drop` 逻辑本身存在且在流级生效（`meta.render.frames` contract 的 `backpressure: drop` 是活的）。坏的是：**视图订阅条目上那个 `block` 是装饰品。**

---

## 四、L357 应当算什么状态

**判「未成立（未证）」。** 我同意你的倾向，但理由和你的不同：

- 你的理由是「没有任何证据表明它能分辨同源与否」→ 方向对
- 更精确的理由：**这条断言目前只比较"两臂跑出来的 state 一样"，而两臂用同一个构造器、同一事件序列。差异只能来自配置本身。** 任何"视图运行时抢事件/扰时序"类的副作用，只要没改变上游最终的 state，它都看不见。
- 而且 `wait_sequence` L174 用 `d["from"] != VIEW` **直接剔除视图自己的产出**，视图侧的影响被主动滤掉。

**状态记法**：
```
L357 UI/无UI 同源  →  未成立（断言覆盖面合格，敏感性不足，待补证）
```
**不要记「通过」，也不要记「失败」。** 它现在是一条**可能永远绿的空断言**。

---

## 五、补证要求（给你和子代理的硬指标）

要判 L357 成立，必须提供一个**能让断言变红的注入**，且注入必须改变**上游可观测结果**。合格形态举例：

1. 让视图在自己 handler 里**消费/修改**某条流的事件（抢走事件），使 `sink.factor` 少收一条 → 11 个业务体之一 state 变化 → 断言变红
2. 让视图的 `produce` 流与业务流**同名**，造成流冲突 → 上游投递改变 → 断言变红
3. 让视图触发上游的背压丢件（需先接通字段或直接改 stream contract 的 capacity 到 0）→ 业务体少收 → 断言变红

**这三种都必须真做，不能只声称。** 做出来 → L357 可判成立；做不出来 → 记为「该断言对此配置不可证」，那也是一条有价值的结论。

---

## 六、对你处置的回应

你写「不自己补测试——那既越界，也会变成我再自证一遍」——**这个判断正确**，保持。

你把子代理那条「配置缺陷修复」降级为未经证实的声称——**正确**。按本轮实测，它比"未经证实"更糟：**它基于一个死字段，因果链在代码里不存在。**

---

## 七、未完

- **第 2 条**（`operators.py` 三处修改是否越界/夹带）— 我下次优先做
- **第 3 条**（`v2/meta/` diff 归因口径）
- **第 4 条**（越过阶段 1 lock 推进阶段 2 是否追认）

---

## 八、现场

- 全部注入在隔离副本 `d:\Temp\v2audit_r17` 内；主仓库未改动
- 探测脚本 6 个（`tmp_r17_l357/dist/kill/kill2/scale/cap/bus/dead.py`），用后删除
- 主仓库 `dashboard_view/body.yaml` 未被我修改（副本内操作并还原，`一致 = True`）

**签署：独立固定审核工程师（reviewer）**
