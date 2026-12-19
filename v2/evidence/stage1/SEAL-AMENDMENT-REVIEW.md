# 阶段 1 结界改动 · 审核材料（**历史件；已由独立审核审结，结论见 `v2/evidence/audit/VERDICT-*` 与 `STAGE1-REVIEW-CLOSED.json`**）

被审对象：阶段 1 期间修改了 4 个结界文件，违反“引擎/元统一体/显示终端 diff=0”门禁。
本文件只列**事实与文档原文**，结论由独立审核工程师给出。
（**2026-12-18 注**：审核已结束，见 `v2/evidence/audit/STAGE1-REVIEW-CLOSED.json`；本件保留为历史材料，不再表示「待审核」。文中「diff=0」按 `v2/spec.md` §10 读作「相对冻结锁零改动」。）

## 一、改动清单（`python v2/tools/lock.py` 实测）

```
结界校验失败：
  - 改动: engine/bus.py
  - 改动: engine/engine.py
  - 改动: meta/resolver.py
  - 改动: meta/runtime.py
```

| 文件 | 阶段0 行数 | 现在 | 改动内容 |
|---|---|---|---|
| engine/engine.py | 332 | 343 | A：TimerEvent 改为直投“注册者 + engine.to_bus 订阅者”；B：step() 改为不动点循环 |
| engine/bus.py | — | — | next_batch(peek=True) 支持不动点判断 |
| meta/resolver.py | — | — | 新增 resolve() / bind_params()；**import 了 resources.operators** |
| meta/runtime.py | 429 | 464 | 新增 spawn_business()，从配置线实例化业务体；流契约改读配置线 |

## 二、文档原文（关键条款，逐字摘录）

### 2.1 TimerEvent 如何到达统一体 —— 与改动 A 直接冲突

> docs/deepseek_text_20261107_8121c1.txt:131
> 到时事件  定时器发布的 TimerEvent；**统一体按订阅接收**；是输入

> docs/deepseek_text_20261107_8121c1.txt:248
> - 消费：**统一体按订阅接收 TimerEvent**，在 fn 内处理；不参与续订，不返回 next_trigger

> docs/deepseek_text_20261107_8121c1.txt:293
> 4. 再 bus.publish(TimerEvent(body_id, kind, ts=now))

> docs/deepseek_text_20261107_8121c1.txt:447
> for body in subscribers[event.stream]:         # 订阅表是数据

**推论（供审核）**：文档规定 TimerEvent 经 `bus.publish` 后按**订阅表**投递；
“把 TimerEvent 直投给注册该定时器的统一体”是引擎新增的分派逻辑，
与“订阅表是数据 / 引擎只认识订阅表”的原文不符。

### 2.2 元统一体依赖白名单 —— 与 meta/resolver.py 的 import 冲突

> docs/deepseek_txt_20261211_e6f37a.txt:204-221
> # 元统一体的 import 白名单
> allowed_imports:
>   - invariant.fp1_identity … invariant.fp8_selftest
>   - assembler.rules
>   - event.envelope
>   - stream.contract
>   - timer.registration
>   - snapshot.slot
>   - **resource.protocol**
> # 任何不在白名单的 import → 链接失败

实测：`v2/meta/resolver.py:36,43` 为
`from ..resources.operators import RESOURCE_SCHEMAS, factory`

`resource.protocol`（资源**协议**）在名单内；`resources.operators`（具体算子库**内容**）不在名单内。

### 2.3 元统一体是否应当“扫描资源库” —— 支持性条款

> docs/deepseek_txt_20261209_23e3de.txt:175-176
> 元统一体扫描资源库 → 发现新算子 → 用户配置可引用 → 生成时渲染引用。
> 元统一体代码零改动。

### 2.4 业务体实例化放在哪 —— meta/runtime.py 的增长

> docs/deepseek_txt_20261209_23e3de.txt:463
> V14  新增业务只新增资源文件或配置，**不改元统一体、不改引擎**。

> docs/deepseek_txt_20261210/…: 无（本条无直接原文，请审核按 V14 + v14.0 B1–B4 判定）

### 2.5 结界改动的流程要求

> docs/deepseek_txt_20261212_538578.txt（v23.0 §5.1/§5.2）
> 阵法/色身/生活环境：手写常数核心，进 CI 白名单，**改动需 ≥2 人审批**；
> 预提交钩子：检测结界代码是否被改，改了直接拒绝提交。

> docs/deepseek_txt_20261211_e6f37a.txt（v14.0 §2.6）人工审查分级
> 高风险变更（8 不变量/协议/引擎）需 ≥2 人审批；中风险（元统一体实现）需 ≥1 人

## 三、实现者自评（请审核独立判断，不要采信）

| 改动 | 实现者自评 | 自评依据 |
|---|---|---|
| A 定时直投 | **不合规**（事后发现文档原文为“按订阅接收”） | §2.1 三处原文 |
| B 不动点循环 | 待定 | 引擎仍不认识事件内容，只判断“总线是否还有待投递事件” |
| resolver import | **不合规** | §2.2 白名单无 resources.operators |
| spawn_business 入 meta | **不合规（设计失误）** | V14“不改元统一体”；应移出结界 |

## 四、期望审核输出

1. 逐项定性：真缺陷 / 设计失误 / 越界；
2. 逐项结论：合规 / 不合规 / 审批后合规；
3. 阶段 1 能否过门禁；
4. 最少合规修复路径（具体到文件与职责归属）。
